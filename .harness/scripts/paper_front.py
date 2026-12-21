# Nguồn Learning/.harness/scripts/learn_front.py · 2026-12-19
"""Tiny front-matter reader/writer for academic workspaces (standard library only).

Supported subset of YAML, enough for WORKSPACE.md:
`key: value`, one level of nesting by indentation (flattened to `parent.child`),
inline lists `[a, b]`, block lists (`- item` lines under a key, as Obsidian Properties writes them),
`true`/`false`, integers, and quoted strings. CRLF and a UTF-8 BOM are accepted.
"""

from collections import Counter
from collections.abc import Iterator
import json
import re

RAW_LINE_BREAK = re.compile(r"\r\n|\n|\r")
BAD_LINE_BREAK = re.compile(r"[\x0b\x0c\x1c-\x1e\x85\u2028\u2029]")
LINE_BREAK = re.compile(r"[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]")
VALID_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
KEY = re.compile(r"(?P<indent>[ \t]*)(?P<key>[A-Za-z_][A-Za-z0-9_-]*):[ \t]*(?P<value>.*?)[ \t]*")
# YAML chỉ coi `:` là dấu khóa khi theo sau là khoảng trắng hoặc hết dòng; `doi:10.1/x` là một giá trị.
MAPPING_COLON = re.compile(r":(?:[ \t]|$)")
# Khối chữ nhiều dòng, kể cả chỉ thị cắt dòng cuối Obsidian hay ghi (`|-`, `>+`).
BLOCK_SCALAR = re.compile(r"[|>][+-]?")


def _split_lines(text: str) -> list[str]:
    """Tách dòng chỉ theo CRLF, LF hoặc CR (không tách theo \\x0b, \\u2028, ...)."""
    if not text:
        return []
    lines = RAW_LINE_BREAK.split(text)
    if text.endswith(("\r\n", "\n", "\r")):
        lines.pop()
    return lines


SEQ_ITEM = re.compile(r"(?P<indent> *)- (?P<value>.*?)[ \t]*")
FrontValue = str | bool | list[str]


def _split_inline(inner: str) -> list[str]:
    """Tách `a, "b, c"` theo dấu phẩy nằm ngoài cặp nháy."""
    items, current, quote = [], [], ""
    index = 0
    while index < len(inner):
        char = inner[index]
        if quote:
            current.append(char)
            if char == "\\" and quote == '"' and index + 1 < len(inner):
                current.append(inner[index + 1])
                index += 1
            elif char == quote:
                quote = ""
        elif char in "\"'":
            quote = char
            current.append(char)
        elif char == ",":
            items.append("".join(current).strip())
            current = []
        else:
            current.append(char)
        index += 1
    items.append("".join(current).strip())
    return items


def _value(raw: str) -> object:
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_unquote(item) for item in _split_inline(inner)] if inner else []
    if raw in ("true", "false"):
        return raw == "true"
    if len(raw) <= 18 and raw.isascii() and raw.isdecimal():
        return int(raw)
    return _unquote(raw)


_JSON_STRING = re.compile(r'"(?:[^"\\\x00-\x1f]|\\["\\/bfnrt]|\\u[0-9a-fA-F]{4})*"')


def _quoted_scalar(raw: str) -> bool:
    """Một chuỗi trọn vẹn trong nháy kép kiểu JSON hoặc nháy đơn kiểu YAML (`''` là nháy thoát)."""
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return "'" not in raw[1:-1].replace("''", "")
    return _JSON_STRING.fullmatch(raw) is not None


def _sequences(lines: list[str], end: int) -> dict[str, list[str]]:
    """Khóa cấp đầu không giá trị mà mọi dòng con đều là `- giá trị` thành danh sách."""
    found: dict[str, list[str]] = {}
    index = 1
    while index < end:
        match = KEY.fullmatch(lines[index])
        index += 1
        if not match or match["indent"] or match["value"]:
            continue
        items: list[str] = []
        while index < end and (lines[index].startswith((" ", "- ")) or not lines[index].strip()):
            item = SEQ_ITEM.fullmatch(lines[index])
            if lines[index].strip() and not item:
                items = []
                break
            if item:
                items.append(_unquote(item["value"]))
            index += 1
        if items:
            found[match["key"]] = items
    return found


def _unquote(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == raw[-1]:
        if raw[0] == '"':
            return re.sub(r'\\(["\\])', r'\1', raw[1:-1])
        if raw[0] == "'":
            return raw[1:-1].replace("''", "'")
    return raw


def _opening_bad(first: str) -> bool:
    if first == "---":
        return False
    if first.strip() == "---":
        return True
    return bool(BAD_LINE_BREAK.search(first) and re.match(r"^[ \t]*---", first))


def _bounds(lines: list[str]) -> tuple[int | None, list[str]]:
    """Vị trí dòng đóng `---` đúng cột 0 và lỗi ranh giới nếu frontmatter sai hoặc chưa đóng."""
    if not lines:
        return None, []
    first = lines[0].lstrip("\ufeff")
    if _opening_bad(first):
        return None, [f"Dòng 1 không đúng cú pháp dấu mở ---: {lines[0]!r}"]
    if first != "---":
        return None, []
    for index in range(1, len(lines)):
        if lines[index] == "---":
            return index, []
    extra = [
        f"Dòng {i + 1} không đúng cú pháp dấu đóng ---: {line!r}"
        for i, line in enumerate(lines[1:], 1)
        if line.strip() == "---" or (BAD_LINE_BREAK.search(line) and re.match(r"^[ \t]*---", line))
    ]
    return None, ["Frontmatter thiếu dòng đóng ---.", *extra]


def _entries(lines: list[str], end: int) -> Iterator[tuple[int, str, str]]:
    """Trả về vị trí, khóa đầy đủ và giá trị gốc cho cả đọc lẫn cập nhật."""
    parent = ""
    for index in range(1, end):
        match = KEY.fullmatch(lines[index])
        if not match:
            continue
        key, raw = match["key"], match["value"]
        if match["indent"]:
            if parent:
                yield index, f"{parent}.{key}", raw
        else:
            parent = key if not raw else ""
            yield index, key, raw


def _indented_problem(line: str, block: str | None, top_keys: set[str]) -> tuple[bool, str | None]:
    """Kiểm tra dòng thụt lề; trả về (hợp_lệ, trạng_thái_khối_mới)."""
    if not block:
        return False, None
    stripped = line.lstrip(" ")
    if stripped.startswith("{"):
        return False, block
    if stripped.startswith("- ") and block != "scalar":
        rest = stripped[2:].lstrip(" ")
        if rest.startswith("{"):
            return False, block
        if _quoted_scalar(rest):
            return True, "seq"
        # Chỉ giá trị trơn mới được miễn kiểm khóa; mở bằng nháy, `[`, `{` hay bắt đầu bằng `lane:` thì kiểm như cũ.
        plain = not rest.startswith(('"', "'", "[", "{")) and not rest.casefold().startswith("lane:")
        if plain and not MAPPING_COLON.search(rest):
            return True, "seq"
        rest_match = KEY.fullmatch(rest)
        if rest_match and (rest_match["key"].lower() == "lane" or rest_match["key"].lower() in top_keys):
            return False, block
        if ":" in rest and not rest_match:
            return False, block
        return True, "seq"
    match = KEY.fullmatch(line)
    if match:
        key = match["key"].lower()
        if key == "lane" or key in top_keys:
            return False, block
        return True, block
    if ":" in stripped:
        return False, block
    return True, block


def _problems(lines: list[str], end: int) -> list[str]:
    problems = []
    top_keys = {
        match["key"].lower()
        for index in range(1, end)
        if not BAD_LINE_BREAK.search(lines[index]) and "\t" not in lines[index]
        and (match := KEY.fullmatch(lines[index])) and not match["indent"]
    }
    block: str | None = None
    for index in range(1, end):
        line = lines[index]
        if BAD_LINE_BREAK.search(line) or "\t" in line or line.strip() == "---":
            block = None
            problems.append(f"Dòng {index + 1} không đúng cú pháp: {line}")
            continue
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        if line.startswith(" "):
            ok, block = _indented_problem(line, block, top_keys)
            if not ok:
                problems.append(f"Dòng {index + 1} không đúng cú pháp: {line}")
            continue
        if line.startswith("- ") and block in ("block", "seq"):
            ok, block = _indented_problem(" " + line, block, top_keys)
            if not ok:
                problems.append(f"Dòng {index + 1} không đúng cú pháp: {line}")
            continue
        match = KEY.fullmatch(line)
        if match and not match["indent"]:
            block = "scalar" if BLOCK_SCALAR.fullmatch(match["value"]) else ("block" if match["value"] == "" else None)
            continue
        block = None
        problems.append(f"Dòng {index + 1} không đúng cú pháp: {line}")
    return problems


def front_problems(text: str) -> list[str]:
    """Báo từng dòng mơ hồ hoặc lỗi ranh giới trong phần đầu frontmatter."""
    lines = _split_lines(text)
    end, bound_problems = _bounds(lines)
    if end is None:
        return bound_problems
    return _problems(lines, end)


def inspect_front(text: str) -> tuple[dict[str, object], int, list[str], list[str]]:
    """Đọc trường, vị trí thân bài, khóa trùng và lỗi cú pháp từ cùng văn bản."""
    lines = _split_lines(text)
    end, bound_problems = _bounds(lines)
    if end is None:
        return {}, 0, [], bound_problems
    fields = {}
    counts = Counter()
    for _, key, raw in _entries(lines, end):
        fields[key] = _value(raw)
        counts[key] += 1
    for key in [k for k in fields if fields[k] == "" and any(o.startswith(k + ".") for o in fields)]:
        del fields[key]
    fields.update(_sequences(lines, end))
    duplicates = [key for key, count in counts.items() if count > 1]
    return fields, end + 1, duplicates, _problems(lines, end)


def duplicate_keys(text: str) -> list[str]:
    """Liệt kê mỗi khóa trùng một lần theo thứ tự xuất hiện trong frontmatter."""
    return inspect_front(text)[2]


def parse_front(text: str) -> tuple[dict[str, object], int]:
    """Bọc định danh trong dấu nháy để giữ số 0 ở đầu."""
    fields, body, _, _ = inspect_front(text)
    return fields, body


def _render(key: str, value: FrontValue) -> list[str]:
    if isinstance(value, bool):
        return [f"{key}: {'true' if value else 'false'}"]
    if isinstance(value, list):
        if not value:
            return [f"{key}: []"]
        return [f"{key}:", *(f"  - {json.dumps(item, ensure_ascii=False)}" for item in value)]
    return [f"{key}: {value}"]


def _replace_front(lines: list[str], end: int, updates: dict[str, FrontValue]) -> list[str]:
    pending = dict(updates)
    dropping = False
    new_front: list[str] = []
    for index in range(1, end):
        line = lines[index]
        if dropping:
            if line.startswith((" ", "- ")):
                continue
            if not line.strip():
                look = index + 1
                while look < end and not lines[look].strip():
                    look += 1
                if look < end and lines[look].startswith((" ", "- ")):
                    continue
            dropping = False
        match = KEY.fullmatch(line)
        if match and not match["indent"] and match["key"] in pending:
            key = match["key"]
            new_front.extend(_render(key, pending.pop(key)))
            dropping = match["value"] == "" or BLOCK_SCALAR.fullmatch(match["value"]) is not None
        else:
            new_front.append(line)
    for key, value in pending.items():
        new_front.extend(_render(key, value))
    return new_front


def _check_value(key: str, value: object) -> None:
    if isinstance(value, bool):
        return
    items = value if isinstance(value, list) else [value]
    for item in items:
        if not isinstance(item, str) or LINE_BREAK.search(item):
            raise ValueError(f"Giá trị của {key} không được chứa ký tự xuống dòng.")


def set_front(text: str, updates: dict[str, FrontValue]) -> str:
    """Cập nhật các khóa cấp đầu, giữ kiểu xuống dòng và bỏ BOM.

    `str` là giá trị đã định dạng, `bool` ghi true/false, `list[str]` ghi dạng khối `  - "..."`.
    """
    for key, value in updates.items():
        if not isinstance(key, str) or not VALID_KEY.fullmatch(key):
            raise ValueError(f"Tên khóa không hợp lệ: {key!r}")
        _check_value(key, value)
    text = text.removeprefix("\ufeff")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = _split_lines(text)
    end, bound_problems = _bounds(lines)
    if end is None:
        raise ValueError(bound_problems[0] if bound_problems else "no front matter")
    seen = set()
    for _, key, _ in _entries(lines, end):
        if key in seen:
            raise ValueError(f"Khóa trùng trong frontmatter: {key}")
        seen.add(key)
    problems = _problems(lines, end)
    if problems:
        raise ValueError(f"Frontmatter không hợp lệ: {problems[0]}")
    lines[1:end] = _replace_front(lines, end, updates)
    tail = newline if text.endswith(("\n", "\r")) else ""
    return newline.join(lines) + tail
