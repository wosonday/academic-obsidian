"""Ghi chú bài báo `literature/papers/@<citekey>.md`, nhận diện theo `zotero_key`."""

from dataclasses import dataclass
import json
from pathlib import Path
import re

import paper_front
import paper_paths
from sources_common import SourceItem, SourcesError

TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "sources" / "PAPER-NOTE.md"
MACHINE_KEYS = ("citekey", "zotero_key", "title", "authors", "year", "journal", "doi", "url", "item_type",
                "zotero_tags", "chapters", "in_collection", "zotero")
_CONTROL = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029]+")

NoteFields = dict[str, str | bool | list[str]]


@dataclass(frozen=True)
class NoteIndex:
    by_item: dict[str, list[Path]]
    handwritten: dict[str, Path]
    errors: list[str]


def _clean(value: str) -> str:
    return " ".join(_CONTROL.sub(" ", value).split())


def _quoted(value: str) -> str:
    return json.dumps(_clean(value), ensure_ascii=False)


def machine_fields(item: SourceItem, in_collection: bool) -> NoteFields:
    """Giá trị khóa máy đã định dạng cho `paper_front.set_front`."""
    return {
        "citekey": _quoted(item.citekey),
        "zotero_key": _quoted(item.key),
        "title": _quoted(item.title),
        "authors": [_clean(name) for name in item.authors],
        "year": _quoted(item.year),
        "journal": _quoted(item.journal),
        "doi": _quoted(item.doi),
        "url": _quoted(item.url),
        "item_type": _quoted(item.item_type),
        "zotero_tags": [_clean(tag) for tag in item.manual_tags],
        "chapters": [_clean(chapter) for chapter in item.chapters],
        "in_collection": in_collection,
        "zotero": _quoted(f"zotero://select/library/items/{item.key}"),
    }


def render_note(fields: NoteFields) -> str:
    """Ghi chú mới từ mẫu, thêm `read_status: unread` do PI sở hữu."""
    citekey = json.loads(fields["citekey"])
    template = TEMPLATE.read_text(encoding="utf-8").replace("{{citekey}}", "@" + citekey)
    return paper_front.set_front(template, {**fields, "read_status": "unread"})


def update_note(text: str, fields: NoteFields) -> str:
    """Thay khóa máy, giữ thân và khóa PI; phần đầu hỏng hay có khóa trùng gây SourcesError."""
    _, _, duplicates, problems = paper_front.inspect_front(text)
    if duplicates or problems:
        raise SourcesError(f"Phần đầu ghi chú hỏng hoặc có khóa trùng: {duplicates or problems[0]}")
    return paper_front.set_front(text, fields)


def _read(path: Path) -> str:
    try:  # boundary: io
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise SourcesError(f"Không đọc được ghi chú {path.name}: {error}") from error


def index_notes(papers: Path) -> NoteIndex:
    """Lập bảng `zotero_key -> tệp`, ghi chú viết tay và ghi chú hỏng trong `papers/`."""
    by_item: dict[str, list[Path]] = {}
    handwritten: dict[str, Path] = {}
    errors: list[str] = []
    paths = sorted(papers.glob("*.md")) if papers.is_dir() else []
    for path in paths:
        if paper_paths.is_link_like(path):
            errors.append(f"{path.name}: là liên kết hoặc junction; thay bằng tệp thật trước khi đồng bộ")
            continue
        fields, _, duplicates, problems = paper_front.inspect_front(_read(path))
        if duplicates or problems:
            errors.append(f"{path.name}: phần đầu hỏng hoặc có khóa trùng ({duplicates or problems[0]})")
            continue
        key = fields.get("zotero_key")
        if isinstance(key, int) and not isinstance(key, bool):
            key = str(key).zfill(8)
        if isinstance(key, str) and key:
            by_item.setdefault(key, []).append(path)
        else:
            handwritten[path.name.casefold()] = path
    return NoteIndex(by_item, handwritten, errors)
