"""Kiểm citekey Better BibTeX và giữ ảnh chụp `sources/citekeys.json`."""

from dataclasses import dataclass
import calendar
import json
from pathlib import Path
import re

from paper_zotero import KEY_RE, _WIN_DEVICE_RE
from sources_common import CITEKEY_RE, MAX_PATH, SourcesError

SCHEMA = 1
DAY_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})", re.ASCII)
TEMP_MARGIN = 40


@dataclass(frozen=True)
class SnapEntry:
    citekey: str
    first_seen: str


@dataclass(frozen=True)
class Snapshot:
    collection_key: str
    sync_id: str
    items: dict[str, SnapEntry]


@dataclass(frozen=True)
class KeyPlan:
    items: dict[str, SnapEntry]
    rekeys: list[tuple[str, str, str]]
    pending: list[tuple[str, str, str]]
    errors: list[str]


def key_problem(key: str) -> str | None:
    """Lý do citekey không dùng được làm tên tệp và khóa trích dẫn, hoặc None."""
    if not isinstance(key, str) or not CITEKEY_RE.fullmatch(key):
        return f"citekey {key!r} có ký tự ngoài [A-Za-z0-9_.+-], quá dài hoặc kết thúc sai"
    if _WIN_DEVICE_RE.fullmatch(key.split(".")[0].casefold()):
        return f"citekey {key!r} trùng tên thiết bị Windows"
    return None


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict:
    keys = [key for key, _ in pairs]
    duplicated = {key for key in keys if keys.count(key) > 1}
    if duplicated:
        raise SourcesError(f"citekeys.json có khóa JSON trùng: {sorted(duplicated)}")
    return dict(pairs)


def _valid_day(value: object) -> bool:
    match = DAY_RE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return False
    year, month, day = (int(part) for part in match.groups())
    return 1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1]


def _entry(item: str, raw: object) -> SnapEntry:
    if not KEY_RE.fullmatch(item) or not isinstance(raw, dict) or set(raw) != {"citekey", "first_seen"}:
        raise SourcesError(f"citekeys.json có mục sai dạng: {item!r}")
    if key_problem(raw["citekey"]) or not _valid_day(raw["first_seen"]):
        raise SourcesError(f"citekeys.json có citekey hoặc ngày sai ở mục {item}")
    return SnapEntry(raw["citekey"], raw["first_seen"])


def load_snapshot(path: Path) -> Snapshot | None:
    """Đọc ảnh chụp; thiếu tệp trả None, mọi sai lệch gây SourcesError."""
    if not path.exists():
        return None
    try:  # boundary: io
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicates)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SourcesError(f"Không đọc được {path.name}: {error}") from error
    if not isinstance(data, dict) or set(data) != {"schema", "collection_key", "sync_id", "items"}:
        raise SourcesError(f"{path.name} sai cấu trúc.")
    if data["schema"] != SCHEMA or not isinstance(data["collection_key"], str) \
            or not KEY_RE.fullmatch(data["collection_key"]) or not isinstance(data["sync_id"], str) \
            or not isinstance(data["items"], dict):
        raise SourcesError(f"{path.name} sai schema hoặc kiểu.")
    items = {item: _entry(item, raw) for item, raw in data["items"].items()}
    folded = [entry.citekey.casefold() for entry in items.values()]
    if len(folded) != len(set(folded)):
        raise SourcesError(f"{path.name} có hai mục trùng citekey (không phân biệt hoa thường).")
    return Snapshot(data["collection_key"], data["sync_id"], items)


def dump_snapshot(snapshot: Snapshot) -> bytes:
    data = {
        "schema": SCHEMA,
        "collection_key": snapshot.collection_key,
        "sync_id": snapshot.sync_id,
        "items": {item: {"citekey": e.citekey, "first_seen": e.first_seen} for item, e in snapshot.items.items()},
    }
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _foreign_files(note_dir: Path, old_keys: set[str]) -> set[str]:
    """Tên ghi chú đang có (casefold) không thuộc citekey nào trong ảnh chụp cũ."""
    if not note_dir.is_dir():
        return set()
    names = {path.stem.removeprefix("@").casefold() for path in note_dir.glob("@*.md")}
    return names - old_keys


def plan_keys(old: Snapshot | None, current: dict[str, str], accept: frozenset[str], today: str,
              note_dir: Path) -> KeyPlan:
    """Lập ảnh chụp mới từ citekey hiện hành; gom mọi lỗi thay vì dừng ở lỗi đầu."""
    old_items = dict(old.items) if old else {}
    errors = [f"Mục {item}: {problem}" for item, key in sorted(current.items())
              if (problem := key_problem(key))]
    items = dict(old_items)
    rekeys: list[tuple[str, str, str]] = []
    pending: list[tuple[str, str, str]] = []
    for item, key in sorted(current.items()):
        previous = old_items.get(item)
        if previous is None:
            items[item] = SnapEntry(key, today)
        elif previous.citekey != key:
            change = (item, previous.citekey, key)
            if item in accept:
                rekeys.append(change)
                items[item] = SnapEntry(key, previous.first_seen)
            else:
                pending.append(change)
    owners: dict[str, str] = {}
    for item, entry in sorted(items.items()):
        folded = entry.citekey.casefold()
        if folded in owners:
            errors.append(f"Mục {item} và {owners[folded]} trùng citekey {entry.citekey!r} (không phân biệt hoa thường).")
        owners[folded] = item
    foreign = _foreign_files(note_dir, {e.citekey.casefold() for e in old_items.values()})
    for item, key in sorted(current.items()):
        if item not in old_items and key.casefold() in foreign:
            errors.append(f"Mục {item}: đã có tệp ghi chú khác tên @{key}.md.")
        if len(str(note_dir / f"@{key}.md")) + TEMP_MARGIN > MAX_PATH:
            errors.append(f"Mục {item}: đường dẫn ghi chú @{key}.md quá dài.")
    return KeyPlan(items, rekeys, pending, errors)
