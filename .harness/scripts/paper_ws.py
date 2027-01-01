"""Tạo và kiểm tra workspace của một bài trong vault Academic."""

import argparse
from calendar import monthrange
import json
from pathlib import Path
import re
import shutil
import sys

import lab_gates
import paper_front
import paper_paths
from paper_zotero import ZoteroError
import sources_keys
from sources_common import MARKER, SourcesError

REQUIRED = ("paper_id", "title", "lane", "stage", "next_action", "zotero_collection")
STAGES = ("idea", "explore", "G1", "G2", "G3", "G4", "submitted", "revision")
LANES = ("unpublished", "public")
TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "workspace"


class _Metadata(dict):
    """Giữ chẩn đoán bên cạnh các trường, không thêm khóa giả vào metadata."""
    def __init__(self, text: str):
        fields, _, self.duplicates, self.problems = paper_front.inspect_front(text)
        super().__init__(fields)


def _read_meta(page: Path) -> _Metadata:
    return _Metadata(page.read_text(encoding="utf-8-sig"))


def _valid_page(ws: Path) -> Path | None:
    if paper_paths.is_link_like(ws):
        return None
    page = ws / "WORKSPACE.md"
    if paper_paths.is_link_like(page) or not page.is_file():
        return None
    try:  # boundary: io
        return paper_paths.resolve_inside(ws, page)
    except ValueError:
        return None


def load(ws: Path) -> dict[str, object]:
    page = _valid_page(ws)
    return _read_meta(page) if page is not None else {}


def lane_state(meta: dict, text_problems: list[str] | None = None) -> str:
    """Trạng thái dùng trước mọi lệnh nb. Chỉ invalid chặn toàn bộ lệnh."""
    if not isinstance(meta, _Metadata):
        return "invalid"
    lane = meta.get("lane")
    if lane not in LANES or meta.duplicates or meta.problems or text_problems:
        return "invalid"
    return lane


def lane_of(meta: dict) -> str:
    """Dùng để hiển thị, mặc định an toàn là unpublished. Kiểm quyền nb bằng lane_state."""
    return "public" if lane_state(meta) == "public" else "unpublished"


def _valid_collection(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch("[A-Z0-9]{8}", value) is not None


def collection_of(meta: dict) -> str:
    value = meta.get("zotero_collection")
    return value if _valid_collection(value) else ""


def _valid_project(value: object) -> bool:
    if (not isinstance(value, str) or "\x00" in value or paper_paths.is_unc(value)
            or not (value.startswith("/") or re.match(r"[A-Za-z]:[\\/]", value))):
        return False
    path = Path(paper_paths.local_path(value))
    return path.is_absolute() and path.is_dir()


def lab_dir(ws: Path, meta: dict) -> Path:
    local_lab = ws / "lab"
    if local_lab.exists() or paper_paths.is_link_like(local_lab):
        if paper_paths.is_link_like(ws) or paper_paths.is_link_like(local_lab):
            raise ValueError("Thư mục lab không được là liên kết.")
        return paper_paths.resolve_inside(ws, local_lab)
    if "project_root" not in meta:
        if paper_paths.is_link_like(ws):
            raise ValueError("Thư mục lab không được là liên kết.")
        return paper_paths.resolve_inside(ws, local_lab)
    project = meta["project_root"]
    if (not isinstance(project, str) or not project.strip() or "\x00" in project
            or paper_paths.is_unc(project)):
        raise ValueError("project_root không hợp lệ")
    path = Path(paper_paths.local_path(project))
    if not path.is_absolute():
        raise ValueError("project_root không hợp lệ")
    return path / "lab"


def valid_deadline(value: object) -> str:
    """Trả ngày chuẩn để HOME sắp xếp hoặc chuỗi rỗng khi thiếu hay sai."""
    deadline = value.strip() if isinstance(value, str) else ""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", deadline):
        year, month, day = map(int, deadline.split("-"))
        if year and 1 <= month <= 12 and 1 <= day <= monthrange(year, month)[1]:
            return deadline
    return ""


def check_workspace(ws: Path, strict: bool = False) -> list[str]:
    page = _valid_page(ws)
    if page is None:
        return ["WS012 Không có WORKSPACE.md."]
    return workspace_issues(ws, _read_meta(page), strict)


def workspace_issues(ws: Path, meta: dict, strict: bool = False) -> list[str]:
    """Kiểm tra đúng bản metadata vừa đọc, kể cả khi dựng HOME."""
    issues = []
    for key in REQUIRED:
        value = meta.get(key)
        if key == "zotero_collection" and value in (None, "") and not strict:
            issues.append("WS010 Cảnh báo, chưa có khóa zotero_collection.")
        elif key in ("title", "next_action") and not isinstance(value, str):
            issues.append(f"WS001 {key} phải là chuỗi không rỗng.")
        elif value is None or (isinstance(value, str) and not value.strip()) or value == []:
            issues.append(f"WS001 Thiếu giá trị bắt buộc cho {key}.")

    if "stage" in meta and meta["stage"] not in STAGES:
        issues.append("WS002 stage không hợp lệ.")
    if meta.get("lane") not in LANES:
        issues.append("WS003 lane thiếu hoặc sai, chặn mọi lệnh nb.")
    if "paper_id" in meta and meta["paper_id"] != ws.name:
        issues.append("WS004 paper_id khác tên thư mục workspace.")

    collection = meta.get("zotero_collection", "")
    if collection != "" and not _valid_collection(collection):
        issues.append("WS005 zotero_collection phải là chuỗi gồm 8 chữ cái viết hoa hoặc chữ số.")
    if "project_root" in meta and not _valid_project(meta["project_root"]):
        issues.append("WS006 project_root phải là đường dẫn tuyệt đối tới thư mục hiện có.")

    if "deadline" in meta and not valid_deadline(meta["deadline"]):
        issues.append("WS007 deadline phải là ngày hợp lệ dạng YYYY-MM-DD.")
    if "notebook_backend" in meta and meta["notebook_backend"] not in ("nlm", "google-mcp"):
        issues.append("WS008 notebook_backend phải là nlm hoặc google-mcp.")

    for path in paper_paths.drive_conflicts(ws):
        issues.append(f"WS009 Xung đột Drive tại {path.relative_to(ws).as_posix()}.")
    for path in sorted(ws.parent.iterdir()):
        if paper_paths.DRIVE_COPY.search(path.name):
            issues.append(f"WS009 Xung đột Drive tại ../{path.name}.")
    for key in getattr(meta, "duplicates", ()):
        issues.append(f"WS011 Khóa trùng trong frontmatter: {key}.")
    issues.extend(f"WS013 {problem}" for problem in getattr(meta, "problems", ()))
    issues.extend(_selected_results_issues(meta))
    issues.extend(_sources_issues(ws, collection))
    return issues


def _valid_exp_id(item: object) -> bool:
    return (isinstance(item, str) and bool(item.strip()) and item == item.strip()
            and "/" not in item and "\\" not in item and ".." not in item
            and not re.search(r"[\x00-\x1f\x7f]", item))


def _selected_results_issues(meta: dict) -> list[str]:
    if "selected_results" not in meta:
        return []
    values = meta["selected_results"]
    if not isinstance(values, list) or not all(_valid_exp_id(v) for v in values):
        return ["WS017 selected_results phải là danh sách mã thí nghiệm hợp lệ."]
    return []


def _sync_id_of(index: Path) -> str | None:
    if not index.is_file():
        return None
    try:  # boundary: io
        lines = index.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0] != MARKER:
        return None
    return next((line.removeprefix("sync_id: ").strip() for line in lines if line.startswith("sync_id: ")), None)


def _sources_issues(ws: Path, collection: object) -> list[str]:
    """WS014–WS016 cho workspace đã quản lý nguồn bằng `paper_ws.py sources`."""
    path = ws / "sources" / "citekeys.json"
    if not path.exists():
        return []
    try:  # boundary: io
        snapshot = sources_keys.load_snapshot(path)
    except SourcesError as error:
        return [f"WS014 sources/citekeys.json hỏng: {error}"]
    issues = []
    if snapshot is not None and _valid_collection(collection) and snapshot.collection_key != collection:
        issues.append(f"WS015 citekeys.json gắn với {snapshot.collection_key}, khác zotero_collection {collection}.")
    if snapshot is not None and _sync_id_of(ws / "literature" / "SOURCES.md") != snapshot.sync_id:
        issues.append(f"WS016 sync_id của literature/SOURCES.md lệch citekeys.json; chạy lại "
                      f"paper_ws.py sources {ws.name} --apply.")
    return issues


def workspace_path(root: Path, slug: str) -> Path:
    if (not isinstance(slug, str) or not re.fullmatch("[a-z0-9-]{1,40}", slug)
            or slug.startswith("-") or slug.endswith("-")):
        raise ValueError("Slug dài 1–40 ký tự, chỉ gồm a-z, 0-9 và dấu gạch ngang ở giữa.")
    if re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", slug):
        raise ValueError("Slug trùng tên thiết bị Windows.")
    return _workspace_inside(root / "workspace" / slug)


def _workspace_inside(ws: Path) -> Path:
    base = ws.parent
    paper_paths.resolve_inside(base.parent, base)
    if paper_paths.is_link_like(base) or paper_paths.is_link_like(ws):
        raise ValueError("Thư mục workspace không được là liên kết tượng trưng.")
    return paper_paths.resolve_inside(base, ws)


def list_workspaces(root: Path) -> list[Path]:
    base = root / "workspace"
    if paper_paths.is_link_like(base):
        raise ValueError("Thư mục workspace không được là liên kết tượng trưng.")
    paper_paths.resolve_inside(root, base)
    folders = base.glob("*")
    return [ws for ws in sorted(folders, key=lambda path: path.name)
            if not paper_paths.DRIVE_COPY.search(ws.name) and _valid_page(ws) is not None]


def _quoted(value: str) -> str:
    if re.search(r"[\x00-\x1f\x7f\x85\u2028\u2029]", value):
        raise ValueError("Mỗi giá trị phải nằm trên một dòng và không chứa ký tự điều khiển.")
    return json.dumps(value, ensure_ascii=False)


def _check_update_drive(ws: Path, page: Path) -> None:
    paper_paths.check_drive(page)
    paper_paths.check_drive(ws)
    root = ws.parent.parent
    if root.is_dir() and any(paper_paths.root_copy(entry.name) for entry in root.iterdir()):
        raise FileExistsError("Drive có bản sao ở gốc vault. Hãy xử lý xung đột trước khi ghi.")


def update_meta(ws: Path, updates: dict[str, str]) -> None:
    ws = _workspace_inside(ws)
    raw_page = ws / "WORKSPACE.md"
    if paper_paths.is_link_like(raw_page):
        raise ValueError("WORKSPACE.md không được là liên kết tượng trưng.")
    page = paper_paths.resolve_inside(ws, raw_page)
    text = page.read_text(encoding="utf-8-sig")
    quoted = {key: _quoted(value) for key, value in updates.items()}
    updated = paper_front.set_front(text, quoted)
    paper_paths.write_atomic(page, updated.encode(), check=lambda target: _check_update_drive(ws, target))


def _render(name: str, fields: dict[str, str]) -> str:
    template = (TEMPLATES / name).read_text(encoding="utf-8")
    return re.sub(r"{{(\w+)}}", lambda match: fields[match[1]], template)


def new_workspace(root: Path, slug: str, title: str, collection: str = "",
                  project_root: str | None = None) -> Path:
    ws = workspace_path(root, slug)
    if not isinstance(title, str) or not title.strip():
        raise ValueError("Tiêu đề phải là chuỗi không rỗng.")
    if collection != "" and not _valid_collection(collection):
        raise ValueError("Khóa Zotero phải gồm 8 chữ cái viết hoa hoặc chữ số.")
    if project_root is not None and not _valid_project(project_root):
        raise ValueError("project_root phải là đường dẫn tuyệt đối tới thư mục hiện có.")
    if ws.exists():
        raise FileExistsError(f"Workspace {slug} đã tồn tại.")
    fields = {"slug": slug, "title": title, "quoted_title": _quoted(title),
              "collection": _quoted(collection)}
    workspace = _render("WORKSPACE.md", fields)
    if project_root is not None:
        workspace = paper_front.set_front(workspace, {"project_root": _quoted(project_root)})
    paper = _render("PAPER.md", fields)

    if root.is_dir() and any(paper_paths.root_copy(entry.name) for entry in root.iterdir()):
        raise FileExistsError("Drive có bản sao ở gốc vault. Hãy xử lý trước khi tạo bài.")
    ws.parent.mkdir(parents=True, exist_ok=True)
    ws = _workspace_inside(ws)
    paper_paths.check_drive(ws)
    ws.mkdir()
    try:  # boundary: io
        paper_paths.write_atomic(ws / ".gitignore", "# Tự sinh: mọi thứ trong bài này không đưa lên git.\n*\n".encode())
        if project_root is None:
            lab_gates.init_vault(ws)
        (ws / "sources").mkdir()
        (ws / "draft").mkdir()
        paper_paths.write_atomic(ws / "PAPER.md", paper.encode())
        paper_paths.write_atomic(ws / "WORKSPACE.md", workspace.encode())
    except BaseException:
        shutil.rmtree(ws)
        raise
    return ws


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    new = commands.add_parser("new", help="Tạo workspace cho bài mới.")
    new.add_argument("slug")
    new.add_argument("--title", required=True)
    new.add_argument("--collection", default="")
    new.add_argument("--project-root")
    check = commands.add_parser("check", help="Kiểm tra workspace.")
    check.add_argument("slug")
    sources = commands.add_parser("sources", help="Đồng bộ nguồn và ghi chú bài báo từ Zotero (mặc định chạy thử).")
    sources.add_argument("slug")
    sources.add_argument("--apply", action="store_true", help="Ghi thật thay vì chỉ in kế hoạch.")
    sources.add_argument("--accept-rekey", nargs="+", default=[], metavar="ITEM", help="Chấp nhận đổi citekey của mục.")
    sources.add_argument("--rebind", action="store_true", help="Đổi sang zotero_collection mới.")
    sources.add_argument("--adopt-refs", action="store_true", help="Thay refs.bib xuất theo cách cũ.")
    args = parser.parse_args(argv)
    root = paper_paths.harness_root().parent
    try:  # boundary: ui
        if args.command == "new":
            print(new_workspace(root, args.slug, args.title, args.collection, args.project_root))
            return 0
        if args.command == "sources":
            return _sources(workspace_path(root, args.slug), args)
        issues = check_workspace(workspace_path(root, args.slug))
        for issue in issues:
            print(issue)
        return int(any(not issue.startswith("WS010 ") for issue in issues))
    except (OSError, RuntimeError, ValueError, lab_gates.LabError, SourcesError, ZoteroError) as error:
        print(f"paper_ws: {error}", file=sys.stderr)
        return 1


def _sources(ws: Path, args: argparse.Namespace) -> int:
    import paper_sources
    plan = paper_sources.sync(ws, apply=args.apply, accept_rekey=frozenset(args.accept_rekey),
                              rebind=args.rebind, adopt_refs=args.adopt_refs)
    for message in plan.messages:
        print(message)
    if not args.apply:
        print("Chạy thử: chưa ghi gì. Thêm --apply để ghi.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
