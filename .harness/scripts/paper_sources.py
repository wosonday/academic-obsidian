"""Đồng bộ nguồn của workspace: lập kế hoạch đầy đủ trong bộ nhớ rồi mới ghi.

Ghi `sources/citekeys.json`, `literature/papers/@<citekey>.md`, `literature/papers.base`,
`sources/refs.bib` và `literature/SOURCES.md` theo đúng thứ tự đó. Ghi chú nhận diện theo `zotero_key`.
"""

from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
import hashlib
import json
import os
from pathlib import Path

import lab_gates
import paper_paths
import paper_ws
import sources_api
from paper_zotero import DOI_RE, _DOI_PREFIX_RE
from sources_bib import rekey_entry, render_bib
from sources_cites import Cite, scan_files
from sources_common import MARKER, SourceItem, SourcesError
from sources_keys import Snapshot, dump_snapshot, load_snapshot, plan_keys
from sources_notes import NoteFields, index_notes, machine_fields, render_note, update_note

PAPERS_BASE = """filters:
  and:
    - file.inFolder(this.file.folder + "/papers")
views:
  - type: table
    name: Theo chương
    groupBy:
      property: chapters
      direction: ASC
    order:
      - file.name
      - year
      - title
      - read_status
      - in_collection
  - type: table
    name: Chưa đọc
    filters:
      and:
        - read_status == "unread"
        - in_collection == true
  - type: table
    name: Đã rời collection
    filters:
      and:
        - in_collection == false
"""


@dataclass(frozen=True)
class NoteWrite:
    src: Path | None
    dst: Path
    before: bytes | None
    after: bytes


@dataclass(frozen=True)
class Plan:
    sync_id: str
    snapshot: bytes
    notes: list[NoteWrite]
    bib: bytes
    sources_md: bytes
    create_base: bool
    messages: list[str]


@dataclass(frozen=True)
class _Paths:
    ws: Path
    sources: Path
    literature: Path
    papers: Path
    snapshot: Path
    refs: Path
    index: Path
    base: Path


def _paths(ws: Path) -> _Paths:
    lit = ws / "literature"
    return _Paths(ws, ws / "sources", lit, lit / "papers", ws / "sources" / "citekeys.json",
                  ws / "sources" / "refs.bib", lit / "SOURCES.md", lit / "papers.base")


def _check_safe(p: _Paths) -> None:
    """Từ chối liên kết, đích thoát khỏi workspace, thiếu quy tắc Git và bản sao Drive."""
    if not (p.ws / ".gitignore").is_file():
        raise SourcesError("Workspace thiếu .gitignore riêng; không ghi để tránh lọt lên kho công khai.")
    root = Path(os.path.realpath(p.ws))
    for folder in (p.ws, p.sources, p.literature, p.papers):
        if paper_paths.is_link_like(folder):
            raise SourcesError(f"{folder.name} là liên kết hoặc junction; không ghi qua liên kết.")
        if not Path(os.path.realpath(folder)).is_relative_to(root):
            raise SourcesError(f"{folder} nằm ngoài workspace.")
    repo = lab_gates.git_repo_of(p.ws)
    if repo is not None:
        for folder in (p.sources, p.literature):
            if not lab_gates.is_git_ignored(repo, folder, expect_dir=True):
                raise SourcesError(f"Git chưa bỏ qua {folder.name}/; không ghi.")
    vault = p.ws.parent.parent
    if any(paper_paths.root_copy(e.name) for e in vault.iterdir()) \
            or any(paper_paths.DRIVE_COPY.search(e.name) for e in p.ws.parent.iterdir()) \
            or paper_paths.drive_conflicts(p.ws):
        raise SourcesError("Drive có bản sao trong vault hoặc workspace. Hãy xử lý xung đột trước khi ghi.")


def _read(path: Path) -> bytes:
    try:  # boundary: io
        return path.read_bytes()
    except OSError as error:
        raise SourcesError(f"Không đọc được {path.name}: {error}") from error


def _where(ws: Path, cite: Cite) -> str:
    path = Path(os.path.realpath(cite.path))
    root = Path(os.path.realpath(ws))
    shown = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
    return f"{shown}:{cite.line}"


def _locations(ws: Path, cites: list[Cite]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for cite in cites:
        found.setdefault(cite.citekey, []).append(_where(ws, cite))
    return found


def _guard_inputs(p: _Paths, collection: str, old: Snapshot | None, has_notes: bool, rebind: bool,
                  adopt_refs: bool) -> None:
    if old is None and has_notes:
        raise SourcesError("Mất citekeys.json trong khi đã có ghi chú; khôi phục tệp trước khi đồng bộ.")
    if old is not None and old.collection_key != collection and not rebind:
        raise SourcesError(f"citekeys.json gắn với {old.collection_key}, khác zotero_collection {collection}. "
                           "Dùng --rebind nếu muốn đổi collection.")
    if old is None and p.refs.exists() and not adopt_refs:
        raise SourcesError("Đã có sources/refs.bib từ cách xuất cũ. Dùng --adopt-refs để đồng ý thay tệp này.")
    if p.index.exists() and _read(p.index).decode("utf-8", "replace").split("\n", 1)[0] != MARKER:
        raise SourcesError("literature/SOURCES.md không do paper_ws.py sources sinh; không ghi đè.")


def _left_cited(old: Snapshot | None, tree_keys: set[str], cited: set[str]) -> list[str]:
    if old is None:
        return []
    return sorted(k for k, e in old.items.items() if k not in tree_keys and e.citekey in cited)


def _read_left(keys: list[str], fetch) -> dict[str, SourceItem]:
    found = sources_api.read_items(keys, fetch) if keys else {}
    gone = sorted(k for k, item in found.items() if item is None)
    if gone:
        raise SourcesError(f"Bài đang được trích nhưng đã vào thùng rác hoặc bị xóa khỏi Zotero: {', '.join(gone)}")
    return {k: item for k, item in found.items() if item is not None}


def _pending_error(pending: list[tuple[str, str, str]], where: dict[str, list[str]]) -> SourcesError:
    lines = [f"Mục {item} đổi citekey {old} → {new}; đang trích ở: {', '.join(where.get(old, [])) or 'không có'}. "
             f"Ghim lại khóa cũ trong Better BibTeX hoặc chạy lại với --accept-rekey {item}."
             for item, old, new in pending]
    return SourcesError("\n".join(lines))


def _note_fields(key: str, tree: dict[str, SourceItem], left: dict[str, SourceItem]) -> NoteFields:
    if key in tree:
        return machine_fields(tree[key], True)
    if key in left:
        fields = machine_fields(left[key], False)
        del fields["chapters"]
        return fields
    return {"in_collection": False}


def _plan_note(p: _Paths, key: str, citekey: str, files: list[Path], fields: NoteFields,
               taken: set[str]) -> NoteWrite | None:
    target = p.papers / f"@{citekey}.md"
    if len(files) > 1:
        raise SourcesError(f"Hai ghi chú cùng zotero_key {key}: {', '.join(f.name for f in files)}")
    if not files:
        if "zotero_key" not in fields:
            return None
        if target.name.casefold() in taken:
            raise SourcesError(f"Đã có tệp {target.name} không thuộc mục {key}; không ghi đè.")
        return NoteWrite(None, target, None, render_note(fields).encode("utf-8"))
    src = files[0]
    if src.name != target.name and target.name.casefold() in taken - {src.name.casefold()}:
        raise SourcesError(f"Không đổi tên {src.name} vì đã có {target.name}.")
    before = _read(src)
    after = update_note(before.decode("utf-8-sig"), fields).encode("utf-8")
    if src == target and after == before.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n"):
        return None
    return NoteWrite(src, target, before, after)


def _doi_key(doi: str) -> str | None:
    cleaned = _DOI_PREFIX_RE.sub("", doi.strip()).strip()
    return cleaned.casefold() if DOI_RE.fullmatch(cleaned) else None


def _warnings(items: dict[str, SourceItem], left: dict[str, SourceItem], where: dict[str, list[str]],
              unknown: list[str], skipped: dict[str, int]) -> list[str]:
    out = []
    for item in sorted(items.values(), key=lambda i: i.citekey):
        if "retracted" in item.all_tags:
            strong = "⚠ ĐANG ĐƯỢC TRÍCH: " if item.citekey in where else ""
            out.append(f"{strong}bài retracted `@{item.citekey}`")
        if item.doi and _doi_key(item.doi) is None:
            out.append(f"DOI sai dạng ở `@{item.citekey}`: {item.doi}")
    groups: dict[str, list[str]] = {}
    for item in items.values():
        if item.doi and (norm := _doi_key(item.doi)):
            groups.setdefault(norm, []).append(item.citekey)
    out += [f"DOI trùng {doi}: {', '.join(f'`@{k}`' for k in sorted(keys))}"
            for doi, keys in sorted(groups.items()) if len(keys) > 1]
    out += [f"`@{item.citekey}` đã rời collection nhưng còn được trích; giữ trong refs.bib để biên dịch, sẽ không đạt G4"
            for item in left.values()]
    out += [f"Khóa lạ trong bản thảo `@{key}`: {', '.join(where[key])}" for key in unknown]
    out += [f"Bỏ qua {count} mục loại {kind}" for kind, count in sorted(skipped.items())]
    return out


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _row(item: SourceItem, where: dict[str, list[str]]) -> str:
    cited = ", ".join(where.get(item.citekey, [])) or "-"
    return f"| [[papers/@{item.citekey}\\|@{item.citekey}]] | {item.year} | {_cell(item.title)} | {_cell(cited)} |"


def _render_sources(slug: str, sync_id: str, scope: str, items: dict[str, SourceItem],
                    where: dict[str, list[str]], warnings: list[str]) -> bytes:
    lines = [MARKER, f"# Nguồn của {slug}", "",
             "> Tệp tự sinh bởi `paper_ws.py sources`. Chỉnh tay sẽ mất.", "", f"sync_id: {sync_id}", "",
             f"Phạm vi quét trích dẫn: {scope}. Không đọc `.docx` hay `.tex`.", "", "## Cảnh báo", ""]
    lines += [f"- {w}" for w in warnings] or ["- Không có."]
    header = ["", "| Bài | Năm | Tiêu đề | Trích ở |", "|---|---|---|---|"]
    chapters = sorted({c for item in items.values() for c in item.chapters})
    for chapter in chapters:
        rows = [_row(i, where) for i in sorted(items.values(), key=lambda i: i.citekey) if chapter in i.chapters]
        lines += ["", f"## {chapter}", *header, *rows]
    uncited = [_row(i, where) for i in sorted(items.values(), key=lambda i: i.citekey) if i.citekey not in where]
    lines += ["", "## Chưa trích", *(header + uncited if uncited else ["", "Mọi bài đều đã được trích."])]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _sync_id(snapshot: Snapshot, notes: dict[str, NoteFields], bib: bytes) -> str:
    payload = {
        "collection": snapshot.collection_key,
        "items": {k: [e.citekey, e.first_seen] for k, e in sorted(snapshot.items.items())},
        "notes": {k: json.dumps(v, ensure_ascii=False, sort_keys=True) for k, v in sorted(notes.items())},
        "bib": hashlib.sha256(bib).hexdigest(),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def _messages(p: _Paths, notes: list[NoteWrite], bib: bytes, sources_md: bytes, warnings: list[str]) -> list[str]:
    out = []
    for w in notes:
        if w.src is None:
            out.append(f"Tạo ghi chú {w.dst.name}")
        elif w.src != w.dst:
            out.append(f"Đổi tên {w.src.name} → {w.dst.name}")
        else:
            out.append(f"Cập nhật {w.dst.name}")
    if not p.refs.exists() or _read(p.refs) != bib:
        out.append("Ghi sources/refs.bib")
    if not p.index.exists() or _read(p.index) != sources_md:
        out.append("Ghi literature/SOURCES.md")
    return (out or ["Không có thay đổi."]) + [f"Cảnh báo: {w}" for w in warnings]


def build_plan(ws: Path, *, today: str, fetch: sources_api.JsonFetcher | None = None,
               accept_rekey: frozenset[str] = frozenset(), rebind: bool = False, adopt_refs: bool = False) -> Plan:
    """Đọc Zotero, ghi chú và bản thảo; trả kế hoạch ghi hoặc SourcesError trước khi ghi gì."""
    fetch = fetch or sources_api.default_json_fetch
    p = _paths(ws)
    meta = paper_ws.load(ws)
    collection = paper_ws.collection_of(meta)
    if not collection:
        raise SourcesError("Chưa khai báo zotero_collection hợp lệ trong WORKSPACE.md.")
    _check_safe(p)
    old = load_snapshot(p.snapshot)
    index = index_notes(p.papers)
    if index.errors:
        raise SourcesError("Ghi chú hỏng:\n" + "\n".join(index.errors))
    _guard_inputs(p, collection, old, bool(index.by_item), rebind, adopt_refs)
    tree = sources_api.walk_tree(collection, fetch)
    cites = scan_files(ws, meta)
    where = _locations(ws, cites)
    left = _read_left(_left_cited(old, set(tree.items), set(where)), fetch)
    current = {k: i.citekey for k, i in {**tree.items, **left}.items()}
    keys = plan_keys(old, current, accept_rekey, today, p.papers)
    if keys.errors:
        raise SourcesError("Citekey không dùng được:\n" + "\n".join(keys.errors))
    if keys.pending:
        raise _pending_error(keys.pending, where)
    fields = {k: _note_fields(k, tree.items, left) for k in keys.items}
    taken = {path.name.casefold() for path in p.papers.glob("*.md")} if p.papers.is_dir() else set()
    notes = [w for k in sorted(keys.items) if (w := _plan_note(p, k, keys.items[k].citekey,
                                                              index.by_item.get(k, []), fields[k], taken))]
    live = {k: replace(i, citekey=keys.items[k].citekey) for k, i in {**tree.items, **left}.items()}
    bib = render_bib([(i.citekey, rekey_entry(i.bibtex, i.citekey, k)) for k, i in live.items()])
    snapshot = Snapshot(collection, "", keys.items)
    sync_id = _sync_id(snapshot, fields, bib)
    known = {e.citekey for e in keys.items.values()}
    left_live = {k: live[k] for k in left}
    warnings = _warnings(live, left_live, where, sorted(set(where) - known), tree.skipped)
    scope = "`draft/**/*.md`" + (", `manuscript_path`" if meta.get("manuscript_path") else "")
    sources_md = _render_sources(ws.name, sync_id, scope, {k: live[k] for k in tree.items}, where, warnings)
    return Plan(sync_id, dump_snapshot(replace(snapshot, sync_id=sync_id)), notes, bib, sources_md,
                not p.base.exists(), _messages(p, notes, bib, sources_md, warnings))


def move_no_overwrite(src: Path, dst: Path) -> None:
    """Đổi tên không bao giờ ghi đè; đổi chỉ khác hoa thường đi qua tên tạm."""
    if src.parent == dst.parent and src.name.casefold() == dst.name.casefold():
        if dst.exists() and not os.path.samefile(src, dst):
            raise FileExistsError(f"Đã có {dst.name}.")
        temp = src.with_name(f".{src.name}.rename.tmp")
        if temp.exists():
            raise FileExistsError(f"Đã có tệp tạm {temp.name}.")
        os.rename(src, temp)
        os.rename(temp, dst)
        return
    if any(entry.name.casefold() == dst.name.casefold() for entry in dst.parent.iterdir()):
        raise FileExistsError(f"Đã có {dst.name}.")
    try:  # boundary: io
        os.link(src, dst)
    except OSError:
        with open(dst, "xb") as handle:
            handle.write(src.read_bytes())
            handle.flush()
            os.fsync(handle.fileno())
    os.unlink(src)


def _write_if_changed(path: Path, raw: bytes) -> None:
    if not path.exists() or _read(path) != raw:
        paper_paths.write_atomic(path, raw)


def _apply_note(w: NoteWrite) -> None:
    if w.src is None:
        if w.dst.exists():
            raise SourcesError(f"{w.dst.name} vừa xuất hiện; không ghi đè.")
        paper_paths.write_atomic(w.dst, w.after)
        return
    if _read(w.src) != w.before:
        raise SourcesError(f"{w.src.name} vừa bị sửa trong lúc đồng bộ; dừng, hãy chạy lại.")
    if w.after != w.before:
        paper_paths.write_atomic(w.src, w.after)
    if w.dst != w.src:
        move_no_overwrite(w.src, w.dst)


def _create_base(path: Path) -> None:
    try:  # boundary: io
        with open(path, "xb") as handle:
            handle.write(PAPERS_BASE.encode("utf-8"))
    except FileExistsError as error:
        raise SourcesError("literature/papers.base vừa xuất hiện; giữ nguyên tệp của PI.") from error


def apply_plan(ws: Path, plan: Plan) -> None:
    """Ghi theo thứ tự citekeys.json, ghi chú, papers.base, refs.bib, SOURCES.md; bỏ qua tệp không đổi."""
    p = _paths(ws)
    _check_safe(p)
    p.papers.mkdir(parents=True, exist_ok=True)
    _write_if_changed(p.snapshot, plan.snapshot)
    for w in plan.notes:
        _apply_note(w)
    if plan.create_base:
        _create_base(p.base)
    _write_if_changed(p.refs, plan.bib)
    if p.index.exists() and _read(p.index).decode("utf-8", "replace").split("\n", 1)[0] != MARKER:
        raise SourcesError("literature/SOURCES.md không do paper_ws.py sources sinh; không ghi đè.")
    _write_if_changed(p.index, plan.sources_md)


def sync(ws: Path, *, apply: bool = False, today: str | None = None, fetch: sources_api.JsonFetcher | None = None,
         accept_rekey: frozenset[str] = frozenset(), rebind: bool = False, adopt_refs: bool = False) -> Plan:
    """Lập kế hoạch; chỉ ghi khi `apply=True`."""
    plan = build_plan(ws, today=today or date.today().isoformat(), fetch=fetch,
                      accept_rekey=accept_rekey, rebind=rebind, adopt_refs=adopt_refs)
    if apply:
        apply_plan(ws, plan)
    return plan
