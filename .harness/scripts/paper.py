"""CLI thống nhất `paper` cho vault Obsidian Academic."""

import argparse
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import lab_check
import lab_gates
import lint_harness
import paper_home
import paper_nb
import paper_paths
import paper_project
import paper_research
import paper_sync
import paper_workflow
import paper_ws
import paper_zotero
from sources_common import SourcesError


def _root() -> Path:
    return paper_paths.harness_root().parent


def _cmd_new(argv: list[str]) -> int:
    code = paper_ws.main(["new", *argv])
    if code != 0:
        return code
    slug = argv[0]
    root = _root()
    ws = paper_ws.workspace_path(root, slug)
    paper_sync.sync_workspace(ws)
    paper_home.write_home(root)
    return 0


def _status_lines(ws: Path) -> list[str]:
    meta = paper_ws.load(ws)
    issues = paper_ws.workspace_issues(ws, meta)
    selected = meta.get("selected_results") or []
    sel = ", ".join(str(x) for x in selected) if isinstance(selected, list) and selected else "-"
    lines = [
        f"[{ws.name}] {meta.get('title', '-')}",
        f"  stage={meta.get('stage', '-')}  lane={paper_ws.lane_of(meta)}  "
        f"zotero={paper_ws.collection_of(meta) or '-'}  nb={meta.get('notebook_id') or '-'}",
        f"  project_root={meta.get('project_root') or '-'}  selected_results={sel}",
        f"  next_action={meta.get('next_action', '-')}",
    ]
    if issues:
        lines.append("  issues: " + "; ".join(issues))
    return lines


def _cmd_status(argv: list[str]) -> int:
    root = _root()
    if argv:
        ws = paper_ws.workspace_path(root, argv[0])
        for line in _status_lines(ws):
            print(line)
        return 0
    spaces = paper_ws.list_workspaces(root)
    if not spaces:
        print("Chưa có workspace nào.")
        return 0
    for ws in spaces:
        for line in _status_lines(ws):
            print(line)
    return 0


def _cmd_home(argv: list[str]) -> int:
    if not argv:
        return paper_home.main(["write"])
    return paper_home.main(argv)


def _cmd_zotero(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="paper zotero")
    sub = parser.add_subparsers(dest="sub", required=True)
    pull = sub.add_parser("pull")
    pull.add_argument("slug")
    add = sub.add_parser("add")
    add.add_argument("slug")
    add.add_argument("doi")
    add.add_argument("--apply", action="store_true")
    exp = sub.add_parser("export")
    exp.add_argument("slug")
    exp.add_argument("--apply", action="store_true")
    cite = sub.add_parser("citecheck")
    cite.add_argument("slug")
    cite.add_argument("claims_csv", type=Path)
    args = parser.parse_args(argv)
    ws = paper_ws.workspace_path(_root(), args.slug)
    meta = paper_ws.load(ws)
    coll = paper_ws.collection_of(meta)
    if not coll:
        print(f"paper zotero: workspace {args.slug} chưa có zotero_collection hợp lệ.", file=sys.stderr)
        return 1
    if args.sub == "pull":
        for item in paper_zotero.list_items(coll):
            print(f"{item.key}\t{item.doi or '-'}\t{item.title}")
        return 0
    if args.sub == "add":
        if not args.apply:
            print(f"Chạy thử: sẽ thêm DOI {args.doi} vào collection {coll}. Thêm --apply để ghi.")
            return 0
        print(paper_zotero.add_doi(args.doi, coll, args.slug))
        return 0
    if args.sub == "export":
        dest = ws / "sources" / "refs.bib"
        if not args.apply:
            print(f"Chạy thử: sẽ xuất BibTeX collection {coll} vào {dest}. Thêm --apply để ghi.")
            return 0
        print(f"Đã xuất {paper_zotero.export_bib(coll, dest)} mục vào {dest}.")
        return 0
    problems = paper_zotero.citecheck(args.claims_csv, coll)
    for problem in problems:
        print(problem)
    return int(bool(problems))


def _cmd_nb(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="paper nb")
    sub = parser.add_subparsers(dest="sub", required=True)
    for name in ("plan", "sync", "drift"):
        cmd = sub.add_parser(name)
        cmd.add_argument("slug")
        if name == "sync":
            cmd.add_argument("--apply", action="store_true")
        if name == "drift":
            cmd.add_argument("--remote", action="store_true")
    qry = sub.add_parser("query")
    qry.add_argument("slug")
    qry.add_argument("question")
    args = parser.parse_args(argv)
    ws = paper_ws.workspace_path(_root(), args.slug)
    meta = paper_ws.load(ws)
    coll = paper_ws.collection_of(meta)
    items = paper_zotero.list_items(coll) if coll else []
    if args.sub == "plan":
        report = paper_nb.plan(ws, items)
        for kind, ids in report.items():
            if ids:
                print(f"{kind}: {', '.join(ids)}")
        return 0
    if args.sub == "sync":
        for line in paper_nb.sync(ws, items, apply=args.apply):
            print(line)
        if not args.apply:
            print("Chạy thử: chưa ghi gì. Thêm --apply để nạp nguồn.")
        return 0
    if args.sub == "drift":
        report = paper_nb.drift(ws, items, remote=args.remote)
        for kind, ids in report.items():
            if ids:
                print(f"{kind}: {', '.join(ids)}")
        return 0
    print(paper_nb.query(ws, args.question, items))
    return 0


def _resolve_lab_arg(target: str) -> str:
    root = _root()
    candidate = Path(target)
    if candidate.exists() or "/" in target or "\\" in target or ":" in target:
        return target
    ws = paper_ws.workspace_path(root, target)
    return str(paper_ws.lab_dir(ws, paper_ws.load(ws)))


def _cmd_gate(argv: list[str]) -> int:
    if not argv:
        print("Cách dùng: paper gate <init|snapshot|release|check|gate|html|code> ...", file=sys.stderr)
        return 2
    sub, *rest = argv
    if sub in ("check", "gate", "release", "snapshot", "hook") and rest:
        rest = [_resolve_lab_arg(rest[0]), *rest[1:]]
    return lab_check.main([sub, *rest])


def _cmd_test(argv: list[str]) -> int:
    if argv:
        print("Cách dùng: paper test", file=sys.stderr)
        return 2
    lint_code = lint_harness.main([])
    tests_dir = HERE.parent / "tests"
    try:  # boundary: process
        test_code = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(tests_dir)]
        ).returncode
    except OSError as error:
        print(f"paper test: {error}", file=sys.stderr)
        return 1
    return 1 if (lint_code or test_code) else 0


def _usage() -> str:
    return "\n".join([
        "Cách dùng: paper <lệnh> [tham số...]",
        "",
        "Lệnh:",
        "  new <slug> --title T [--collection K] [--project-root P]",
        "  check <slug>",
        "  status [<slug>]",
        "  sync <slug> | --all | --root [--force] [--projects]",
        "  home [write|sample]",
        "  sources <slug> [--apply] [--accept-rekey ...] [--rebind] [--adopt-refs]",
        "  zotero <pull|add|export|citecheck> ...",
        "  nb <plan|sync|drift|query> ...",
        "  gate <init|snapshot|release|check|gate|html|code> ...",
        "  project <init|attach|sync|check|select> ...",
        "  workflow <presets|init|show|step|set|revise> ...",
        "  session <slug> --step ID --covered TEXT --next TEXT [--decisions TEXT] [--open TEXT]",
        "  research <scout|collect|ask|usage> ...",
        "  lint",
        "  test",
    ])


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(_usage())
        return 0
    cmd, rest = args[0], args[1:]
    handlers = {
        "new": _cmd_new,
        "check": lambda a: paper_ws.main(["check", *a]),
        "status": _cmd_status,
        "sync": paper_sync.main,
        "home": _cmd_home,
        "sources": lambda a: paper_ws.main(["sources", *a]),
        "zotero": _cmd_zotero,
        "nb": _cmd_nb,
        "gate": _cmd_gate,
        "project": paper_project.main,
        "workflow": paper_workflow.main,
        "session": paper_workflow.session_main,
        "research": paper_research.main,
        "lint": lint_harness.main,
        "test": _cmd_test,
    }
    handler = handlers.get(cmd)
    if handler is None:
        print(f"paper: lệnh không hợp lệ: {cmd}\n\n{_usage()}", file=sys.stderr)
        return 2
    try:  # boundary: ui
        return int(handler(rest) or 0)
    except (OSError, RuntimeError, ValueError, lab_gates.LabError,
            paper_nb.Blocked, paper_nb.NotebookError, paper_research.ResearchError,
            paper_zotero.ZoteroError, SourcesError) as error:
        print(f"paper {cmd}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
