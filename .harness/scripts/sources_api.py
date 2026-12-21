"""Đọc cây collection và citekey qua API cục bộ chỉ đọc của Zotero và Better BibTeX."""

from collections.abc import Callable
from dataclasses import dataclass, replace
import json
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from paper_zotero import CONTROL_RE, FETCH_TIMEOUT, KEY_RE, _DELETED_KEYS, _item_layers, _truthy, normalize_tag
from sources_common import ITEM_BATCH, MAX_DEPTH, PAGE_LIMIT, ROOT_CHAPTER, SLASH_SUB, SourceItem, SourcesError

HOST = "127.0.0.1:23119"
API = f"http://{HOST}/api/users/0"
RPC = f"http://{HOST}/better-bibtex/json-rpc"
MAX_PAGES = 500
SKIP_TYPES = ("note", "attachment")
JOURNAL_FIELDS = ("publicationTitle", "proceedingsTitle", "bookTitle", "websiteTitle")
_COLL = r"/api/users/0/collections/[A-Z0-9]{8}"
RPC_METHOD = "item.citationkey"
_ALLOWED = (
    ("GET", re.compile(_COLL), frozenset()),
    ("GET", re.compile(_COLL + "/collections"), frozenset({"limit", "start"})),
    ("GET", re.compile(_COLL + "/items/top"), frozenset({"include", "limit", "start"})),
    ("GET", re.compile(r"/api/users/0/items"), frozenset({"itemKey", "include", "limit"})),
    ("POST", re.compile(r"/better-bibtex/json-rpc"), frozenset()),
)

JsonFetcher = Callable[[str, str, bytes | None], tuple[object, str | None]]


@dataclass(frozen=True)
class Tree:
    items: dict[str, SourceItem]
    skipped: dict[str, int]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourcesError(f"API cục bộ chuyển hướng tới {newurl}, bị từ chối.")


def _check_body(body: bytes | None) -> None:
    """JSON-RPC chỉ được gọi phương thức đọc `item.citationkey`."""
    try:  # boundary: io
        request = json.loads(body.decode("utf-8")) if body is not None else None
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SourcesError("Thân yêu cầu JSON-RPC không phải JSON.") from error
    if not isinstance(request, dict) or request.get("method") != RPC_METHOD:
        raise SourcesError(f"Chỉ được gọi JSON-RPC {RPC_METHOD}.")


def _check_url(method: str, url: str, body: bytes | None = None) -> None:
    if not isinstance(url, str) or CONTROL_RE.search(url) or any(ch.isspace() for ch in url):
        raise SourcesError("URL API cục bộ không được phép.")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "http" or parts.netloc != HOST or parts.fragment:
        raise SourcesError("URL API cục bộ không được phép.")
    for allowed_method, pattern, params in _ALLOWED:
        if allowed_method == method and pattern.fullmatch(parts.path):
            pairs = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
            names = [name for name, _ in pairs]
            if len(names) != len(set(names)) or not set(names) <= params:
                raise SourcesError(f"Tham số truy vấn không được phép: {parts.query}")
            if "itemKey" in params:
                keys = dict(pairs).get("itemKey", "").split(",")
                if not (len(keys) <= ITEM_BATCH and all(KEY_RE.fullmatch(k) for k in keys)):
                    raise SourcesError("Đọc lại mục cần itemKey hợp lệ, tối đa 50 khóa.")
            if method == "POST":
                _check_body(body)
            return
    raise SourcesError(f"URL API cục bộ không được phép: {method} {parts.path}")


def default_json_fetch(method: str, url: str, body: bytes | None = None) -> tuple[object, str | None]:
    """Gọi API cục bộ trong danh sách cho phép, trả JSON và header Total-Results."""
    _check_url(method, url, body)
    headers = {"Zotero-Allowed-Request": "1"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = urllib.request.build_opener(_NoRedirect)
    try:  # boundary: io
        with opener.open(request, timeout=FETCH_TIMEOUT) as response:
            raw, total = response.read(), response.headers.get("Total-Results")
        return json.loads(raw.decode("utf-8")), total
    except urllib.error.HTTPError as error:
        if method == "POST" and error.code == 404:
            raise SourcesError(f"Better BibTeX chưa cài hoặc chưa bật trong Zotero (HTTP {error.code}). "
                               "Cài Better BibTeX, khởi động lại Zotero rồi chạy lại.") from error
        raise SourcesError(f"API cục bộ trả HTTP {error.code} cho {urllib.parse.urlsplit(url).path}.") from error
    except (urllib.error.URLError, OSError, TimeoutError) as error:
        raise SourcesError(f"Zotero chưa chạy hoặc API cục bộ chưa bật ({error}). "
                           "Khắc phục: mở Zotero và bật API cục bộ trong Settings -> Advanced.") from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SourcesError(f"API cục bộ trả dữ liệu không phải JSON: {error}") from error


def _total(raw: str | None) -> int | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
        raise SourcesError(f"Header Total-Results sai: {raw!r}")
    return int(raw)


def fetch_pages(url: str, fetch: JsonFetcher) -> list[dict]:
    """Đọc mọi trang `limit=100`; đối chiếu Total-Results, chặn trang lặp và trang thiếu."""
    sep = "&" if "?" in url else "?"
    rows: list[dict] = []
    seen: set[str] = set()
    expected: int | None = None
    for page in range(MAX_PAGES):
        data, raw_total = fetch("GET", f"{url}{sep}limit={PAGE_LIMIT}&start={len(rows)}", None)
        total = _total(raw_total)
        if page == 0:
            expected = total
        elif total != expected:
            raise SourcesError("Total-Results đổi hoặc mất giữa các trang.")
        if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
            raise SourcesError("API cục bộ trả trang không phải danh sách đối tượng.")
        if not data:
            if expected is not None and len(rows) < expected:
                raise SourcesError("Trang rỗng trước khi đủ Total-Results.")
            return rows
        keys = {str(row.get("key")) for row in data}
        if keys <= seen:
            raise SourcesError("Phân trang lặp: trang mới không thêm khóa nào.")
        seen |= keys
        rows.extend(data)
        if expected is not None and len(rows) > expected:
            raise SourcesError("Số mục nhận được vượt Total-Results.")
        if expected is not None and len(rows) == expected:
            return rows
    raise SourcesError(f"Phân trang vượt {MAX_PAGES} trang.")


def _author(creator: dict) -> str:
    last, first = str(creator.get("lastName") or "").strip(), str(creator.get("firstName") or "").strip()
    if last:
        return f"{last}, {first}" if first else last
    return str(creator.get("name") or "").strip()


def _authors(creators: object) -> tuple[str, ...]:
    rows = [c for c in creators if isinstance(c, dict)] if isinstance(creators, list) else []
    chosen = [c for c in rows if c.get("creatorType") == "author"] or rows
    return tuple(name for name in map(_author, chosen) if name)


def _tags(tags: object) -> tuple[tuple[str, ...], tuple[str, ...]]:
    rows = [t for t in tags if isinstance(t, dict) and isinstance(t.get("tag"), str)] if isinstance(tags, list) else []
    manual = {unicodedata.normalize("NFC", t["tag"]).strip() for t in rows if t.get("type") != 1}
    every = {normalize_tag(t["tag"]) for t in rows}
    return tuple(sorted(manual - {""})), tuple(sorted(every - {""}))


def _first(data: dict, fields: tuple[str, ...]) -> str:
    return next((str(data[f]).strip() for f in fields if str(data.get(f) or "").strip()), "")


def _kind(raw: dict) -> str:
    """`note`, `attachment`, `deleted` hoặc chuỗi rỗng cho bài dùng được."""
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    if data.get("itemType") in SKIP_TYPES:
        return data["itemType"]
    layers = _item_layers(raw)
    return "deleted" if any(_truthy(layer.get(f)) for layer in layers for f in _DELETED_KEYS) else ""


def _key_of(raw: dict) -> str:
    """Khóa mục từ `key` hoặc `data.key`; hai giá trị khác nhau hay sai dạng gây SourcesError."""
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    outer, inner = raw.get("key"), data.get("key")
    if outer is not None and inner is not None and outer != inner:
        raise SourcesError(f"Mục Zotero có hai khóa khác nhau: {outer!r} và {inner!r}")
    key = outer if outer is not None else inner
    if not isinstance(key, str) or not KEY_RE.fullmatch(key):
        raise SourcesError(f"Mục Zotero có khóa sai: {key!r}")
    return key


def _item(raw: dict, chapter: str | None) -> SourceItem:
    data = raw.get("data") if isinstance(raw.get("data"), dict) else {}
    key = _key_of(raw)
    if not isinstance(raw.get("bibtex"), str) or not raw["bibtex"].strip():
        raise SourcesError(f"Mục {key} không có khối BibTeX.")
    manual, every = _tags(data.get("tags"))
    year = re.search(r"\d{4}", str(data.get("date") or ""))
    return SourceItem(
        key=key, citekey=str(data.get("citationKey") or "").strip(), title=str(data.get("title") or ""),
        authors=_authors(data.get("creators")), year=year.group() if year else "",
        journal=_first(data, JOURNAL_FIELDS), doi=str(data.get("DOI") or "").strip(),
        url=str(data.get("url") or "").strip(), item_type=str(data.get("itemType") or ""),
        manual_tags=manual, all_tags=every, bibtex=raw["bibtex"], chapters=(chapter,) if chapter else (),
    )


def _object(fetch: JsonFetcher, collection: str) -> None:
    data, _ = fetch("GET", f"{API}/collections/{collection}", None)
    if not isinstance(data, dict) or data.get("key") != collection:
        raise SourcesError(f"Collection {collection} không tồn tại trong Zotero.")


def _children(fetch: JsonFetcher, collection: str) -> list[tuple[str, str]]:
    rows = fetch_pages(f"{API}/collections/{collection}/collections", fetch)
    named = [(str(r.get("key")), " ".join(CONTROL_RE.sub(" ", str((r.get("data") or {}).get("name") or ""))
                                          .replace("/", SLASH_SUB).split())) for r in rows]
    counts: dict[str, int] = {}
    for _, name in named:
        counts[name] = counts.get(name, 0) + 1
    return [(key, f"{name} [{key}]" if counts[name] > 1 else name) for key, name in named]


def _walk(fetch: JsonFetcher, collection: str) -> list[tuple[str, dict]]:
    """(chương, mục thô) cho mọi collection trong cây; dừng khi gặp chu trình hoặc quá sâu."""
    found: list[tuple[str, dict]] = []
    visited = {collection}
    stack = [(collection, (), 0)]
    while stack:
        key, path, depth = stack.pop()
        chapter = "/".join(path) or ROOT_CHAPTER
        found += [(chapter, row) for row in fetch_pages(f"{API}/collections/{key}/items/top?include=data,bibtex", fetch)]
        for child, name in _children(fetch, key):
            if child in visited:
                raise SourcesError(f"Cây collection có chu trình tại {child}.")
            if depth + 1 > MAX_DEPTH:
                raise SourcesError(f"Cây collection sâu quá {MAX_DEPTH} tầng.")
            visited.add(child)
            stack.append((child, (*path, name), depth + 1))
    return found


def _merge(rows: list[tuple[str, dict]]) -> Tree:
    skipped: dict[str, int] = {}
    grouped: dict[str, list[tuple[str, dict]]] = {}
    for chapter, row in rows:
        grouped.setdefault(_key_of(row), []).append((chapter, row))
    items: dict[str, SourceItem] = {}
    for key, entries in grouped.items():
        kinds = {_kind(row) for _, row in entries}
        kind = next((k for k in ("deleted", *SKIP_TYPES) if k in kinds), "")
        if kind:
            skipped[kind] = skipped.get(kind, 0) + 1
            continue
        parsed = [_item(row, chapter) for chapter, row in entries]
        if len({replace(item, chapters=()) for item in parsed}) > 1:
            raise SourcesError(f"Mục {key} có metadata khác nhau giữa các collection.")
        chapters = tuple(sorted({c for item in parsed for c in item.chapters}))
        items[key] = replace(parsed[0], chapters=chapters)
    return Tree(dict(sorted(items.items())), skipped)


def _rpc_citekeys(fetch: JsonFetcher, keys: list[str]) -> dict[str, str]:
    body = json.dumps({"jsonrpc": "2.0", "method": "item.citationkey", "params": [keys], "id": 1}).encode()
    data, _ = fetch("POST", RPC, body)
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, dict):
        raise SourcesError("Chưa đọc được citekey: Zotero không có data.citationKey và Better BibTeX không trả lời. "
                           "Cài Better BibTeX, khởi động lại Zotero rồi chạy lại.")
    return {k: v for k, v in result.items() if isinstance(v, str)}


def _with_citekeys(fetch: JsonFetcher, items: dict[str, SourceItem]) -> dict[str, SourceItem]:
    missing = [key for key, item in items.items() if not item.citekey]
    found = _rpc_citekeys(fetch, missing) if missing else {}
    items = {key: replace(item, citekey=item.citekey or found.get(key, "").strip()) for key, item in items.items()}
    lost = [key for key, item in items.items() if not item.citekey]
    if lost:
        raise SourcesError(f"Chưa có citekey Better BibTeX cho: {', '.join(lost)}")
    return items


def walk_tree(collection: str, fetch: JsonFetcher | None = None) -> Tree:
    """Mọi bài trong collection và collection con, kèm chương, citekey và BibTeX."""
    fetch = fetch or default_json_fetch
    if not isinstance(collection, str) or not KEY_RE.fullmatch(collection):
        raise SourcesError("zotero_collection phải là khóa 8 ký tự A–Z, 0–9.")
    _object(fetch, collection)
    tree = _merge(_walk(fetch, collection))
    if not tree.items:
        raise SourcesError("Cây collection rỗng: không có bài nào để đồng bộ.")
    return Tree(_with_citekeys(fetch, tree.items), tree.skipped)


def read_items(keys: list[str], fetch: JsonFetcher | None = None) -> dict[str, SourceItem | None]:
    """Đọc lại mục theo item key; mục trong thùng rác hoặc không còn trả None."""
    fetch = fetch or default_json_fetch
    found: dict[str, SourceItem | None] = {key: None for key in keys}
    for start in range(0, len(keys), ITEM_BATCH):
        batch = keys[start:start + ITEM_BATCH]
        data, _ = fetch("GET", f"{API}/items?itemKey={','.join(batch)}&include=data,bibtex&limit={ITEM_BATCH}", None)
        if not isinstance(data, list):
            raise SourcesError("API cục bộ trả danh sách mục sai kiểu.")
        live = {_key_of(row): _item(row, None) for row in data if isinstance(row, dict) and not _kind(row)}
        found.update({key: item for key, item in live.items() if key in found})
    live_items = {key: item for key, item in found.items() if item is not None}
    found.update(_with_citekeys(fetch, live_items) if live_items else {})
    return found
