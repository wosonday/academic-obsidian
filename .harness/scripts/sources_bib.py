"""Kiểm một khối BibTeX từ Zotero và thay khóa entry bằng citekey."""

import re

from sources_common import SourcesError

_HEAD = re.compile(r"@(?P<type>[A-Za-z]+)[ \t]*\{(?P<key>[^,{}\s]*)[ \t]*,", re.ASCII)
_UNSUPPORTED = ("string", "preamble", "comment")
_CROSSREF = re.compile(r"(?i)(?:^|[,{\s])crossref\s*=")


def _entry_end(text: str, start: int, item_key: str) -> int:
    """Vị trí ngay sau `}` đóng entry; bỏ qua ký tự sau `\\`."""
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    raise SourcesError(f"Khối BibTeX của {item_key} thiếu ngoặc đóng.")


def rekey_entry(block: str, citekey: str, item_key: str) -> str:
    """Trả khối với khóa entry thay bằng `citekey`; mọi cú pháp ngoài tập hỗ trợ gây SourcesError."""
    text = block.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    head = _HEAD.match(text)
    if not text.startswith("@") or head is None:
        raise SourcesError(f"Khối BibTeX của {item_key} không bắt đầu bằng @type{{khóa, hợp lệ.")
    if head["type"].lower() in _UNSUPPORTED:
        raise SourcesError(f"Khối BibTeX của {item_key} có @{head['type']}, chưa hỗ trợ.")
    if not head["key"]:
        raise SourcesError(f"Khối BibTeX của {item_key} có khóa rỗng.")
    end = _entry_end(text, text.index("{"), item_key)
    if text[end:].strip():
        raise SourcesError(f"Khối BibTeX của {item_key} có dữ liệu thừa sau entry.")
    if _CROSSREF.search(text):
        raise SourcesError(f"Khối BibTeX của {item_key} dùng crossref, chưa hỗ trợ.")
    return text[:head.start("key")] + citekey + text[head.end("key"):end] + "\n"


def render_bib(entries: list[tuple[str, str]]) -> bytes:
    """Nối các khối đã đổi khóa, sắp theo citekey, cách nhau một dòng trống."""
    blocks = [block.strip("\n") + "\n" for _, block in sorted(entries, key=lambda pair: pair[0])]
    return "\n".join(blocks).encode("utf-8")
