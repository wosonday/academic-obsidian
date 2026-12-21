"""Cầu Zotero qua zotero-cli --json và API cục bộ chỉ-đọc cho vault Academic."""

from collections.abc import Callable, Sequence
import csv
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import paper_front
import paper_paths

KEY_RE = re.compile(r"[A-Z0-9]{8}", re.ASCII)
SLUG_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?", re.ASCII)
_WIN_DEVICE_RE = re.compile(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", re.ASCII)
DOI_RE = re.compile(r"10\.[0-9]{4,9}/[\x21-\x7e]+", re.ASCII)
_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:[ \t]*)", re.ASCII | re.IGNORECASE)
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029]")
COLLECTION_KEY_RE = re.compile(r"^Collection key: `([A-Z0-9]{8})`[ \t]*$", re.ASCII | re.MULTILINE)
ITEM_KEY_RE = re.compile(r"^Item key: `([A-Z0-9]{8})`[ \t]*$", re.ASCII | re.MULTILINE)
_COLL_HEADER_RE = re.compile(r"^##\s+[0-9]+\.\s+(.+?)[ \t]*$")
_COLL_SEARCH_KEY_RE = re.compile(r"^\*\*Key:\*\*\s*`([A-Z0-9]{8})`[ \t]*$", re.ASCII)
BIB_ENTRY_RE = re.compile(r"^\s*@[A-Za-z]+\s*\{", re.ASCII)
_COPERNICUS_DISCUSSION_RE = re.compile(r"10\.5194/[a-z]+-[0-9]{4}-[0-9]+", re.ASCII)
_SECRET_KV_RE = re.compile(
    r"(?i)(api[_-]?key|authorization|bearer|token|secret)(\s*[=:]\s*|\s+)(?:bearer\s+)?\S+"
)
_LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{24,}", re.ASCII)

PAGE_LIMIT = 100
MAX_PAGES = 500
DEFAULT_TIMEOUT = 120
FETCH_TIMEOUT = 60
BIB_BATCH_SIZE = 50
MAX_ERROR_LEN = 400
MAX_CSV_ROWS = 100_000
MAX_COLLECTION_NAME_LEN = 80
LOCAL_API_ITEMS_PREFIX = "http://127.0.0.1:23119/api/users/0/items?"

_INVISIBLE_CHARS = frozenset({
    "\u00ad", "\u200b", "\u200c", "\u200d", "\u200e", "\u200f", "\u2060", "\ufeff",
})
_PREPRINT_DOI_PREFIXES = (
    "10.1101/",
    "10.48550/",
    "10.31223/",
    "10.31234/",
    "10.31219/",
    "10.21203/",
    "10.2139/",
    "10.20944/",
)
_DELETED_KEYS = ("deleted", "inTrash", "trashed")

_WRITE_HINTS = (
    "local-only", "read-only", "readonly", "cannot write", "write mode",
    "not authorized", "authorize-local", "permission", "forbidden", "unauthorized",
)
_WRITE_CODES = {"write_disabled", "unauthorized", "forbidden", "permission_denied"}
_CONNECT_HINTS = (
    "not running", "connection refused", "cannot connect", "failed to connect",
    "connect error", "unable to connect", "econnrefused", "unreachable", "local api",
)
_CONNECT_CODES = {"connection_error", "unavailable"}


def _redact(text: str) -> str:
    """Che khóa bí mật/token trong thông điệp lỗi và cắt còn tối đa MAX_ERROR_LEN ký tự."""
    result = str(text)
    for env_name in ("ZOTERO_API_KEY", "ZOTERO_LIBRARY_ID"):
        secret = os.environ.get(env_name, "")
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = _SECRET_KV_RE.sub(r"\1\2[REDACTED]", result)
    result = _LONG_TOKEN_RE.sub("[REDACTED]", result)
    if len(result) > MAX_ERROR_LEN:
        result = result[:MAX_ERROR_LEN - 3] + "..."
    return result


class ZoteroError(Exception):
    """Lỗi khi gọi hoặc đọc kết quả từ zotero-cli hoặc API cục bộ."""

    def __init__(self, message: str) -> None:
        super().__init__(_redact(str(message)))


@dataclass(frozen=True)
class Item:
    key: str
    doi: str
    title: str
    date: str
    url: str
    tags: tuple[str, ...]
    deleted: bool
    item_type: str = ""


Runner = Callable[[list[str]], dict]
Fetcher = Callable[[str], str]


def normalize_tag(tag: str) -> str:
    """Chuẩn hóa tag: NFKC, bỏ ký tự vô hình/Cf, casefold, gộp khoảng trắng."""
    if not isinstance(tag, str):
        raise ValueError("Tag phải là chuỗi.")
    text = unicodedata.normalize("NFKC", tag)
    cleaned = "".join(
        ch for ch in text
        if ch not in _INVISIBLE_CHARS and unicodedata.category(ch) != "Cf"
    )
    return " ".join(cleaned.casefold().split())


def has_unusual_tag(item: Item) -> bool:
    """True nếu mục có tag chứa ký tự ngoài ASCII in được sau chuẩn hóa."""
    for raw_tag in item.tags:
        tag = normalize_tag(raw_tag)
        if any(not (0x20 <= ord(ch) <= 0x7E) for ch in tag):
            return True
    return False


def normalize_doi(text: str) -> str:
    """Cắt khoảng trắng, bỏ tiền tố URL/doi: và kiểm cú pháp DOI ASCII."""
    if not isinstance(text, str):
        raise ValueError(f"DOI không hợp lệ: {text!r}")
    cleaned = _DOI_PREFIX_RE.sub("", text.strip(" \t")).strip(" \t")
    if DOI_RE.fullmatch(cleaned) is None:
        raise ValueError(f"DOI không hợp lệ: {text!r}")
    return cleaned


def is_preprint(item: Item) -> bool:
    """True nếu mục là preprint theo itemType hoặc tiền tố DOI preprint/thảo luận Copernicus."""
    if item.item_type.strip().lower() == "preprint":
        return True
    raw_doi = item.doi.strip(" \t")
    if not raw_doi:
        return False
    doi = _DOI_PREFIX_RE.sub("", raw_doi).strip(" \t").lower()
    if any(doi.startswith(prefix) for prefix in _PREPRINT_DOI_PREFIXES):
        return True
    return _COPERNICUS_DISCUSSION_RE.fullmatch(doi) is not None


def _format_error(message: str, code: str = "") -> str:
    raw = message.strip() or "Lỗi gọi zotero-cli."
    lowered = raw.lower()
    norm_code = code.strip().lower()
    hint = ""
    if norm_code in _WRITE_CODES or any(token in lowered for token in _WRITE_HINTS):
        hint = (
            "Khắc phục: mở Zotero, chạy `zotero-mcp authorize-local`, "
            'chọn "Always Allow" và kiểm tra bằng `zotero-mcp authorize-local --status`.'
        )
    elif norm_code in _CONNECT_CODES or any(token in lowered for token in _CONNECT_HINTS):
        hint = "Khắc phục: mở Zotero và bật API cục bộ trong Settings -> Advanced."
    detail = _redact(raw)
    if not hint:
        return detail
    budget = MAX_ERROR_LEN - len(hint) - 1
    if len(detail) > budget:
        detail = detail[:max(budget - 3, 0)] + "..."
    return f"{detail} {hint}"


def _parse_json_stdout(raw: str) -> dict | None:
    if not raw.strip():
        return None
    try:  # boundary: process
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _error_from_payload(payload: dict, fallback: str) -> ZoteroError:
    error = payload.get("error")
    if isinstance(error, dict):
        message = error.get("message")
        code = error.get("code")
        text = str(message) if message else fallback
        return ZoteroError(_format_error(text, str(code) if code else ""))
    return ZoteroError(_format_error(fallback))


def default_run(
    argv: list[str],
    *,
    _exec: Callable[..., subprocess.CompletedProcess] = subprocess.run,
    _which: Callable[[str], str | None] = shutil.which,
) -> dict:
    """Chạy `zotero-cli --json` kèm tham số, trả đối tượng JSON đã kiểm tra."""
    exe = _which("zotero-cli")
    if exe is None:
        if _exec is subprocess.run:
            raise ZoteroError(
                "Không tìm thấy `zotero-cli` trong PATH. "
                "Khắc phục: cài `zotero-cli` hoặc kiểm tra biến môi trường PATH."
            )
        exe = "zotero-cli"
    cmd = [exe, "--json", *argv]
    try:  # boundary: process
        proc = _exec(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=DEFAULT_TIMEOUT,
        )
    except subprocess.TimeoutExpired as error:
        raise ZoteroError(
            f"zotero-cli quá thời gian ({DEFAULT_TIMEOUT}s). "
            "Khắc phục: kiểm tra Zotero có đang mở, không bị treo và API cục bộ đã bật."
        ) from error
    except OSError as error:
        raise ZoteroError(_format_error(f"Không chạy được zotero-cli: {error}")) from error

    raw_stdout = proc.stdout
    if raw_stdout is None:
        stdout = ""
    elif isinstance(raw_stdout, bytes):
        try:  # boundary: process
            stdout = raw_stdout.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ZoteroError("Đầu ra stdout của zotero-cli không phải UTF-8 hợp lệ.") from error
    else:
        stdout = str(raw_stdout)

    raw_stderr = proc.stderr
    if raw_stderr is None:
        stderr = ""
    elif isinstance(raw_stderr, bytes):
        stderr = raw_stderr.decode("utf-8", errors="replace")
    else:
        stderr = str(raw_stderr)

    payload = _parse_json_stdout(stdout)
    if payload is None:
        if proc.returncode != 0:
            detail = stderr.strip() or stdout.strip() or f"zotero-cli thoát mã {proc.returncode}."
            raise ZoteroError(_format_error(detail))
        raise ZoteroError("zotero-cli trả về JSON không hợp lệ.")
    if proc.returncode != 0 or payload.get("ok") is not True:
        default_msg = (
            "zotero-cli trả về trạng thái không thành công."
            if proc.returncode == 0
            else f"zotero-cli thoát mã {proc.returncode}."
        )
        fallback = stderr.strip() or default_msg
        raise _error_from_payload(payload, fallback)
    return payload


def default_fetch(url: str) -> str:
    """Đọc BibTeX chỉ-đọc từ API cục bộ Zotero tại 127.0.0.1:23119."""
    if (
        not isinstance(url, str)
        or not url.startswith(LOCAL_API_ITEMS_PREFIX)
        or CONTROL_RE.search(url)
        or any(ch.isspace() for ch in url)
    ):
        raise ZoteroError("URL API cục bộ Zotero không được phép.")
    parts = urllib.parse.urlsplit(url)
    if (
        parts.scheme != "http"
        or parts.netloc != "127.0.0.1:23119"
        or parts.path != "/api/users/0/items"
    ):
        raise ZoteroError("URL API cục bộ Zotero không được phép.")
    request = urllib.request.Request(url, headers={"Zotero-Allowed-Request": "1"})
    try:  # boundary: io
        with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
            raw = response.read()
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise ZoteroError(
            f"Zotero chưa chạy hoặc API cục bộ chưa bật ({error})."
        ) from error
    try:  # boundary: io
        return raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ZoteroError("Phản hồi BibTeX từ API cục bộ không phải UTF-8 hợp lệ.") from error


def _run_ok(run: Runner, argv: list[str]) -> dict:
    payload = run(argv)
    if not isinstance(payload, dict):
        raise ZoteroError("Phản hồi zotero-cli không phải đối tượng JSON.")
    if payload.get("ok") is not True:
        raise _error_from_payload(payload, "zotero-cli báo lỗi.")
    return payload


def _call(run: Runner, argv: list[str]) -> dict:
    payload = _run_ok(run, argv)
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ZoteroError("Phản hồi zotero-cli thiếu trường data hợp lệ.")
    return data


def _require_collection(collection: str) -> None:
    if not isinstance(collection, str) or KEY_RE.fullmatch(collection) is None:
        raise ValueError("Khóa collection Zotero phải gồm 8 chữ cái viết hoa hoặc chữ số.")


def _require_slug(slug: str) -> None:
    if (
        not isinstance(slug, str)
        or SLUG_RE.fullmatch(slug) is None
        or _WIN_DEVICE_RE.fullmatch(slug) is not None
    ):
        raise ValueError(f"Slug không hợp lệ: {slug!r}")


def _snippet(text: str, limit: int = 200) -> str:
    return text.strip()[:limit]


def _first_str(*values: object) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _truthy(value: object) -> bool:
    """Đánh giá cờ boolean fail-closed cho deleted/inTrash/trashed."""
    if value is None or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "false", "no")
    return bool(value)


def _item_layers(raw_item: dict) -> tuple[dict, dict, dict, dict]:
    item_data = raw_item.get("data")
    item_data_dict = item_data if isinstance(item_data, dict) else {}
    raw = raw_item.get("raw")
    raw_dict = raw if isinstance(raw, dict) else {}
    raw_data = raw_dict.get("data")
    raw_data_dict = raw_data if isinstance(raw_data, dict) else {}
    return raw_item, item_data_dict, raw_dict, raw_data_dict


def _collect_tags(key: str, layers: tuple[dict, ...]) -> tuple[str, ...]:
    tags: set[str] = set()
    for layer in layers:
        if "tags" not in layer:
            continue
        source = layer["tags"]
        if not isinstance(source, (list, tuple)):
            raise ZoteroError(f"Không đọc được tag của mục {key}")
        for entry in source:
            if isinstance(entry, str):
                raw_tag = entry
            elif isinstance(entry, dict) and isinstance(entry.get("tag"), str):
                raw_tag = entry["tag"]
            else:
                raise ZoteroError(f"Không đọc được tag của mục {key}")
            norm = normalize_tag(raw_tag)
            if norm:
                tags.add(norm)
    return tuple(sorted(tags))


def parse_item(raw_item: dict) -> Item:
    """Ánh xạ mục từ đầu ra JSON của zotero-cli sang Item (chuẩn hóa tag fail-closed)."""
    if not isinstance(raw_item, dict):
        raise ValueError("Mục Zotero phải là dict.")
    layers = _item_layers(raw_item)
    raw_top, item_data, raw_dict, raw_data = layers

    key = _first_str(
        raw_top.get("key"), item_data.get("key"), raw_dict.get("key"), raw_data.get("key"),
    ).strip()
    if not key:
        raise ZoteroError("Mục Zotero thiếu khóa (key rỗng).")

    doi = _first_str(
        raw_top.get("doi"), raw_top.get("DOI"),
        item_data.get("DOI"), item_data.get("doi"),
        raw_dict.get("DOI"), raw_dict.get("doi"),
        raw_data.get("DOI"), raw_data.get("doi"),
    )
    title = _first_str(*(layer.get("title") for layer in layers))
    date = _first_str(*(layer.get("date") for layer in layers))
    url = _first_str(*(layer.get("url") for layer in layers))
    item_type = _first_str(*(layer.get("itemType") for layer in layers)).strip()
    tags = _collect_tags(key, layers)
    deleted = any(
        _truthy(layer.get(field))
        for layer in layers
        for field in _DELETED_KEYS
    )
    return Item(
        key=key,
        doi=doi,
        title=title,
        date=date,
        url=url,
        tags=tags,
        deleted=deleted,
        item_type=item_type,
    )


def _merge_items(first: Item, second: Item) -> Item:
    return Item(
        key=first.key,
        doi=_first_str(first.doi, second.doi),
        title=_first_str(first.title, second.title),
        date=_first_str(first.date, second.date),
        url=_first_str(first.url, second.url),
        tags=tuple(sorted(set(first.tags) | set(second.tags))),
        deleted=first.deleted or second.deleted,
        item_type=_first_str(first.item_type, second.item_type),
    )


def _fetch_collection_raw(collection: str, run: Runner) -> list[dict]:
    """Đọc toàn bộ mục thô của collection tới khi trang trống; chặn phân trang lặp/vô hạn."""
    offset = 0
    collected: list[dict] = []
    seen_keys: set[str] = set()
    for _ in range(MAX_PAGES):
        data = _call(run, [
            "get", "collection-items", collection,
            "--detail", "full",
            "--limit", str(PAGE_LIMIT),
            "--offset", str(offset),
        ])
        raw_items = data.get("items")
        if not isinstance(raw_items, list):
            raise ZoteroError("Đầu ra collection-items thiếu danh sách items.")
        raw_count = len(raw_items)
        count = data.get("count")
        if isinstance(count, bool) or count != raw_count:
            raise ZoteroError(
                f"Phân trang collection-items lệch count ({count!r} != {raw_count})."
            )
        if "offset" in data:
            returned_offset = data["offset"]
            if isinstance(returned_offset, bool) or returned_offset != offset:
                raise ZoteroError(
                    f"Phân trang collection-items lệch offset ({returned_offset!r} != {offset})."
                )
        if raw_count == 0:
            return collected
        page_keys: set[str] = set()
        for raw_item in raw_items:
            if not isinstance(raw_item, dict):
                raise ZoteroError("Phần tử trong items không phải đối tượng JSON.")
            page_keys.add(parse_item(raw_item).key)
        if not (page_keys - seen_keys):
            raise ZoteroError("phân trang lặp: trang mới không thêm khóa nào.")
        seen_keys.update(page_keys)
        collected.extend(raw_items)
        offset += raw_count
    raise ZoteroError(f"Phân trang collection-items vượt trần {MAX_PAGES} trang.")


def list_items(collection: str, run: Runner = default_run) -> list[Item]:
    """Liệt kê mục trong collection, phân trang tới hết, gộp trùng khóa và bỏ mục đã xóa."""
    _require_collection(collection)
    merged: dict[str, Item] = {}
    for raw_item in _fetch_collection_raw(collection, run):
        item = parse_item(raw_item)
        existing = merged.get(item.key)
        merged[item.key] = item if existing is None else _merge_items(existing, item)
    return [item for item in merged.values() if not item.deleted]


def find_collection(name: str, run: Runner = default_run) -> str | None:
    """Tìm collection khớp tên chính xác (không phân biệt NFC); trả khóa hoặc None."""
    if not isinstance(name, str) or not name.strip() or CONTROL_RE.search(name):
        raise ValueError("Tên collection phải không rỗng và không chứa ký tự điều khiển.")
    cleaned = name.strip()
    if cleaned.startswith("-"):
        raise ValueError("Tên collection không được bắt đầu bằng `-`.")
    target = unicodedata.normalize("NFC", cleaned)
    data = _call(run, ["collections", "search", cleaned])
    text = data.get("text")
    if not isinstance(text, str):
        raise ZoteroError("Đầu ra collections search thiếu trường text.")
    norm_text = text.replace("\r\n", "\n").replace("\r", "\n")
    matched_keys: list[str] = []
    current_name: str | None = None
    for line in norm_text.splitlines():
        header = _COLL_HEADER_RE.match(line)
        if header is not None:
            current_name = unicodedata.normalize("NFC", header.group(1).strip())
            continue
        key_match = _COLL_SEARCH_KEY_RE.match(line)
        if key_match is not None and current_name is not None:
            if current_name == target:
                matched_keys.append(key_match.group(1))
            current_name = None
    if len(matched_keys) > 1:
        raise ZoteroError(
            f"tên collection trùng nhau: {cleaned!r} ({', '.join(matched_keys)})."
        )
    return matched_keys[0] if matched_keys else None


def create_collection(
    name: str,
    run: Runner = default_run,
    *,
    allowed_names: Sequence[str],
) -> str:
    """Tạo collection thuộc allowed_names (hoặc trả khóa sẵn có nếu đã tồn tại)."""
    if not isinstance(name, str) or not name.strip() or CONTROL_RE.search(name):
        raise ValueError("Tên collection phải không rỗng và không chứa ký tự điều khiển.")
    cleaned = name.strip()
    if cleaned.startswith("-"):
        raise ValueError("Tên collection không được bắt đầu bằng `-`.")
    if len(cleaned) > MAX_COLLECTION_NAME_LEN:
        raise ValueError(f"Tên collection vượt quá {MAX_COLLECTION_NAME_LEN} ký tự.")
    allowed_nfc = {
        unicodedata.normalize("NFC", entry.strip())
        for entry in allowed_names
        if isinstance(entry, str) and entry.strip()
    }
    if unicodedata.normalize("NFC", cleaned) not in allowed_nfc:
        raise ValueError(f"Tên collection {cleaned!r} không nằm trong danh sách cho phép.")
    existing = find_collection(cleaned, run=run)
    if existing is not None:
        return existing
    data = _call(run, ["collections", "create", cleaned])
    text = data.get("text")
    if not isinstance(text, str):
        raise ZoteroError("Đầu ra collections create thiếu trường text.")
    norm_text = text.replace("\r\n", "\n").replace("\r", "\n")
    matches = COLLECTION_KEY_RE.findall(norm_text)
    if not matches:
        raise ZoteroError(f"Không tách được khóa collection: {_snippet(text)}")
    return matches[-1]


def _raw_collections(raw_item: dict) -> list[str] | None:
    for layer in _item_layers(raw_item):
        candidate = layer.get("collections")
        if isinstance(candidate, list):
            return [entry for entry in candidate if isinstance(entry, str)]
    return None


def _verify_in_collection(item_key: str, collection: str, run: Runner) -> None:
    found = False
    deleted = False
    in_target = False
    for raw_item in _fetch_collection_raw(collection, run):
        item = parse_item(raw_item)
        if item.key != item_key:
            continue
        found = True
        if item.deleted:
            deleted = True
        collections = _raw_collections(raw_item)
        if collections is None or collection in collections:
            in_target = True
    if found and not deleted and in_target:
        return
    raise ZoteroError(
        f"Mục `{item_key}` không thuộc collection `{collection}` "
        "(có thể đã tồn tại ở collection khác khi dùng --if-exists skip). "
        "Agent không tự đổi collection; hãy báo PI xử lý trong Zotero."
    )


def add_doi(doi: str, collection: str, slug: str, run: Runner = default_run) -> str:
    """Thêm bài theo DOI với --if-exists skip và --attach-mode none, rồi xác minh collection."""
    norm_doi = normalize_doi(doi)
    _require_collection(collection)
    _require_slug(slug)
    argv = [
        "add", "doi", norm_doi,
        "-c", collection,
        "--tags", f"paper:{slug}",
        "--if-exists", "skip",
        "--attach-mode", "none",
    ]
    data = _call(run, argv)
    text = data.get("text")
    if not isinstance(text, str):
        raise ZoteroError("Đầu ra add doi thiếu trường text.")
    if not text.startswith(("Successfully added", "Already in library")):
        raise ZoteroError(f"add doi không thành công: {_snippet(text)}")
    norm_text = text.replace("\r\n", "\n").replace("\r", "\n")
    matches = ITEM_KEY_RE.findall(norm_text)
    if not matches:
        raise ZoteroError(f"Không tách được khóa mục từ add doi: {_snippet(text)}")
    item_key = matches[-1]
    _verify_in_collection(item_key, collection, run)
    return item_key


def _validate_bibtex(text: str, expected_count: int) -> None:
    first_content_line: str | None = None
    last_content_line: str | None = None
    block_count = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("%"):
            continue
        if first_content_line is None:
            first_content_line = line
        last_content_line = line
        if BIB_ENTRY_RE.match(line):
            block_count += 1
    if first_content_line is None or not BIB_ENTRY_RE.match(first_content_line):
        raise ZoteroError("Đầu ra BibTeX không hợp lệ (không bắt đầu bằng mục `@type{`).")
    if block_count != expected_count:
        if block_count < expected_count:
            missing = expected_count - block_count
            raise ZoteroError(
                f"BibTeX thiếu {missing} mục (nhận {block_count}/{expected_count} khối)."
            )
        extra = block_count - expected_count
        raise ZoteroError(
            f"BibTeX lệch số mục (thiếu 0, thừa {extra}; nhận {block_count}/{expected_count} khối)."
        )
    if last_content_line is None or not last_content_line.rstrip().endswith("}"):
        raise ZoteroError("Đầu ra BibTeX bị cắt cụt (không kết thúc bằng `}`).")


def _note_has_item(note: Path) -> bool:
    try:  # boundary: io
        text = note.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise ZoteroError(f"Không đọc được ghi chú {note.name}; dừng xuất refs.bib: {error}") from error
    return bool(paper_front.inspect_front(text)[0].get("zotero_key"))


def _refuse_managed(dest: Path) -> None:
    """Workspace đã do `paper_ws.py sources` quản lý thì không xuất refs.bib theo cách cũ."""
    if (dest.parent / "citekeys.json").exists():
        raise ZoteroError("Workspace đã quản lý nguồn (có citekeys.json); dùng paper_ws.py sources để cập nhật refs.bib.")
    papers = dest.parent.parent / "literature" / "papers"
    if papers.is_dir() and any(_note_has_item(note) for note in sorted(papers.glob("*.md"))):
        raise ZoteroError("Workspace đã có ghi chú bài báo mang zotero_key; dùng paper_ws.py sources để cập nhật refs.bib.")


def export_bib(
    collection: str,
    dest: Path,
    run: Runner = default_run,
    fetch: Fetcher = default_fetch,
) -> int:
    """Xuất BibTeX của collection qua API cục bộ theo lô 50 khóa và ghi nguyên tử."""
    _refuse_managed(Path(dest))
    items = list_items(collection, run=run)
    if not items:
        raise ZoteroError("collection rỗng; không ghi refs.bib")
    keys: list[str] = []
    for item in items:
        if KEY_RE.fullmatch(item.key) is None:
            raise ZoteroError(f"Khóa mục không hợp lệ khi xuất BibTeX: {item.key!r}")
        keys.append(item.key)

    chunks: list[str] = []
    for start in range(0, len(keys), BIB_BATCH_SIZE):
        batch = keys[start:start + BIB_BATCH_SIZE]
        url = f"{LOCAL_API_ITEMS_PREFIX}format=bibtex&itemKey={','.join(batch)}"
        chunk = fetch(url)
        if not isinstance(chunk, str):
            raise ZoteroError("Phản hồi BibTeX không phải chuỗi văn bản.")
        cleaned = chunk.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        if cleaned:
            chunks.append(cleaned)

    combined = "\n\n".join(chunks)
    _validate_bibtex(combined, len(keys))
    output = combined + "\n"
    _refuse_managed(Path(dest))
    paper_paths.write_atomic(Path(dest), output.encode("utf-8"))
    return len(keys)


def _norm_meta(value: str, *, lower: bool = False) -> str:
    text = unicodedata.normalize("NFC", value).strip()
    return text.lower() if lower else text


def meta_hash(item: Item) -> str:
    """SHA-256 hex của doi, title, date, url (NFC, cắt khoảng trắng, DOI chữ thường)."""
    parts = (
        _norm_meta(item.doi, lower=True),
        _norm_meta(item.title),
        _norm_meta(item.date),
        _norm_meta(item.url),
    )
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def _tree_keys(collection: str, fetch) -> set[str]:
    import sources_api
    from sources_common import SourcesError
    try:  # boundary: io
        return set(sources_api.walk_tree(collection, fetch).items)
    except SourcesError as error:
        raise ZoteroError(str(error)) from error


def citecheck(claims: Path, collection: str, run: Runner = default_run, *, ws: Path | None = None,
              fetch=None) -> list[str]:
    """Đối chiếu cột zotero_key trong claims.csv với collection; rỗng là sạch.

    Workspace có `sources/citekeys.json` dùng cả cây collection thay cho collection phẳng.
    """
    _require_collection(collection)
    claims_path = Path(claims)
    row_errors: list[tuple[int, str]] = []
    keys_to_check: list[tuple[int, str]] = []
    try:  # boundary: io
        if claims_path.is_dir():
            return [f"Đường dẫn claims.csv là thư mục, không phải tệp: {claims_path}."]
        with claims_path.open("r", encoding="utf-8-sig", newline="") as handle:
            content = handle.read()
        if "\x00" in content:
            return ["claims.csv chứa ký tự NUL, không phải CSV văn bản."]
        reader = csv.reader(io.StringIO(content, newline=""))
        header = next(reader, None)
        if header is None:
            return ["Tệp claims.csv rỗng (thiếu dòng tiêu đề)."]
        columns = [col.strip() for col in header]
        key_indices = [idx for idx, col in enumerate(columns) if col == "zotero_key"]
        if not key_indices:
            if any(";" in col for col in header):
                return [
                    "Thiếu cột `zotero_key` trong claims.csv "
                    "(phát hiện dấu `;`; hãy dùng dấu phẩy `,`)."
                ]
            return ["Thiếu cột `zotero_key` trong claims.csv."]
        if len(key_indices) > 1:
            return ["Tiêu đề claims.csv có cột `zotero_key` bị trùng."]
        key_index = key_indices[0]
        expected_cols = len(columns)

        data_rows = 0
        for lineno, row in enumerate(reader, start=2):
            data_rows += 1
            if data_rows > MAX_CSV_ROWS:
                return [f"Tệp claims.csv vượt quá giới hạn {MAX_CSV_ROWS} dòng."]
            if len(row) != expected_cols:
                row_errors.append((
                    lineno,
                    f"Dòng {lineno}: số cột không khớp tiêu đề ({len(row)} != {expected_cols}).",
                ))
                continue
            key = row[key_index].strip()
            if not key:
                row_errors.append((lineno, f"Dòng {lineno}: ô `zotero_key` rỗng."))
            elif KEY_RE.fullmatch(key) is None:
                row_errors.append((
                    lineno,
                    f"Dòng {lineno}: khóa `{key}` không hợp lệ (cần 8 ký tự A-Z, 0-9).",
                ))
            else:
                keys_to_check.append((lineno, key))
    except FileNotFoundError:
        return [f"Không tìm thấy tệp claims.csv: {claims_path}."]
    except IsADirectoryError:
        return [f"Đường dẫn claims.csv là thư mục, không phải tệp: {claims_path}."]
    except UnicodeError:
        return [f"Tệp claims.csv không phải UTF-8 hợp lệ: {claims_path}."]
    except csv.Error as error:
        return [f"Lỗi đọc định dạng CSV trong claims.csv: {error}."]
    except OSError as error:
        return [f"Không đọc được tệp claims.csv: {error}."]

    if not keys_to_check:
        return [msg for _, msg in row_errors]

    if ws is not None and (Path(ws) / "sources" / "citekeys.json").exists():
        valid_keys = _tree_keys(collection, fetch)
    else:
        valid_keys = {item.key for item in list_items(collection, run=run)}
    all_errors = list(row_errors)
    for lineno, key in keys_to_check:
        if key not in valid_keys:
            all_errors.append((
                lineno,
                f"Dòng {lineno}: khóa `{key}` không thuộc collection `{collection}`.",
            ))
    all_errors.sort(key=lambda entry: entry[0])
    return [msg for _, msg in all_errors]
