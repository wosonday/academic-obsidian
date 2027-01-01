# Nguồn academic/scripts/lab_check.py · 2026-12-19
"""Command line and Stop hook for the academic lab checks (lab_html, lab_gates, lab_code)."""

import argparse
import json
from pathlib import Path
import sys

from lab_html import Finding, compare_number, lint_html, read_text
from lab_gates import (
    DESIGN_HEADINGS,
    LabError,
    QA_CHECKS,
    RESEARCHERS,
    check_design,
    check_gate,
    check_manuscript_numbers,
    check_qa,
    gate_passed,
    init_vault,
    load_config,
    read_gate_kind,
    gate_path,
    release,
    snapshot,
)
from lab_code import lint_code
from lab_results import lint_results
from paper_paths import local_path


def _root_path(lab: Path, raw: str) -> tuple[Path, Path]:
    candidate = Path(local_path(raw))
    if candidate.is_absolute():
        return candidate, candidate
    return lab / raw, lab.parent


def check_all(lab: Path) -> dict[str, list[Finding]]:
    """Lint every result folder under the configured roots; keys are paths relative to the lab."""
    config = load_config(lab)
    if config is None:
        return {"lab.json": [Finding("LAB001", "Cần lab.json hợp lệ với result_roots và các danh sách đường dẫn dạng chuỗi.")]}
    exempt = set(config.get("exempt", []))
    results: dict[str, list[Finding]] = {}
    for root in config["result_roots"]:
        root_dir, html_base = _root_path(lab, root)
        if not root_dir.is_dir():
            results.setdefault("lab.json", []).append(Finding("LAB001", f"result root '{root}' does not exist"))
            continue
        for folder in sorted(path for path in root_dir.iterdir() if path.is_dir() and not path.name.startswith(("_", "."))):
            name = f"{root}/{folder.name}"
            if name not in exempt:
                results[name] = lint_html(folder, html_base)
    for root in config.get("code_roots", []):
        code_dir, _ = _root_path(lab, root)
        if not code_dir.is_dir():
            results.setdefault("lab.json", []).append(Finding("LAB001", f"code root '{root}' does not exist"))
            continue
        for file, line, finding in lint_code(code_dir):
            results.setdefault(f"{root}/{file}:{line}", []).append(finding)
    return results


def count_errors(results: dict[str, list[Finding]]) -> int:
    return sum(not finding.warning for findings in results.values() for finding in findings)


def describe(results: dict[str, list[Finding]]) -> str:
    lines = [
        f"{name}: {finding.code} {finding.message}"
        for name, findings in results.items() for finding in findings if not finding.warning
    ]
    if len(lines) == 1 and lines[0].startswith("lab.json: LAB001"):
        return lines[0]
    return "lab_check failed (HTML results, research code):\n" + "\n".join(lines)


def run_hook(lab: Path, event_text: str) -> int:
    """Claude Code Stop hook: block once with exit 2, then only report, so the agent never loops."""
    results = check_all(lab)
    if not count_errors(results):
        return 0
    try:  # boundary: io
        event = json.loads(event_text or "{}")
    except json.JSONDecodeError:
        event = {}
    if isinstance(event, dict) and event.get("stop_hook_active"):
        print(json.dumps({"systemMessage": describe(results)}, ensure_ascii=False))
        return 0
    print(describe(results), file=sys.stderr)
    return 2


def print_code_findings(results: list[tuple[str, int, Finding]]) -> int:
    for name, line, finding in results:
        print(f"{name}:{line}: {finding.code} {'warning: ' if finding.warning else ''}{finding.message}")
    errors = sum(not finding.warning for _, _, finding in results)
    print(f"lab_check code: {errors} errors, {len(results) - errors} warnings.")
    return 1 if errors else 0


def print_result_findings(results: list[tuple[str, Finding]]) -> int:
    for name, finding in results:
        print(f"{name}: {finding.code} {'warning: ' if finding.warning else ''}{finding.message}")
    errors = sum(not finding.warning for _, finding in results)
    print(f"lab_check results: {errors} errors, {len(results) - errors} warnings.")
    return 1 if errors else 0


def run_gate(lab: Path, gate_id: str) -> int:
    gate = gate_path(lab, gate_id)
    findings = check_gate(gate, lab.parent)
    status = print_findings(findings)
    passed = gate_passed(read_gate_kind(gate) or "", findings, read_text(gate / "approval.md"))
    print("gate: passed." if passed and status == 0 else "gate: not passed.")
    return 0 if passed and status == 0 else 1


def print_findings(findings: list[Finding]) -> int:
    for finding in findings:
        print(f"{finding.code} {'warning: ' if finding.warning else ''}{finding.message}")
    errors = sum(not finding.warning for finding in findings)
    print(f"lab_check: {errors} errors, {len(findings) - errors} warnings.")
    return 1 if errors else 0


def print_results(results: dict[str, list[Finding]]) -> int:
    if set(results) == {"lab.json"} and len(results["lab.json"]) == 1:
        print(describe(results))
        return 1
    for name, findings in results.items():
        for finding in findings:
            print(f"{name}: {finding.code} {'warning: ' if finding.warning else ''}{finding.message}")
    errors = count_errors(results)
    print(f"lab_check: {len(results)} results, {errors} errors.")
    return 1 if errors else 0


def cli_path(raw: str) -> Path:
    return Path(local_path(raw))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    html = commands.add_parser("html", help="check one result folder")
    html.add_argument("result_dir", type=cli_path)
    html.add_argument("--project", type=cli_path, help="folder that data-src paths must stay inside")
    init = commands.add_parser("init", help="create the lab/ vault inside a project folder")
    init.add_argument("project", type=cli_path)
    init.add_argument("--results", help="code repo results folder, relative to lab/")
    init.add_argument("--code", help="code folder whose Python is linted by check and hook, relative to lab/")
    for name, text in (("check", "check every result in the vault"), ("hook", "Stop hook: JSON event on stdin")):
        commands.add_parser(name, help=text).add_argument("lab", type=cli_path)
    for name, text in (("gate", "check one gate"), ("release", "copy notes into independent/ of a gate")):
        command = commands.add_parser(name, help=text)
        command.add_argument("lab", type=cli_path)
        command.add_argument("gate_id")
    shot = commands.add_parser("snapshot", help="build the folder one researcher may read for a gate")
    shot.add_argument("lab", type=cli_path)
    shot.add_argument("gate_id")
    shot.add_argument("agent", choices=RESEARCHERS)
    shot.add_argument("dest", type=cli_path)
    code = commands.add_parser("code", help="lint research Python code (CODE001-CODE004)")
    code.add_argument("path", type=cli_path)
    results_cmd = commands.add_parser("results", help="lint result hygiene (RES001-RES006)")
    results_cmd.add_argument("path", type=cli_path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "html":
        result_dir = args.result_dir.resolve()
        return print_findings(lint_html(result_dir, args.project or result_dir))
    if args.command == "code":
        return print_code_findings(lint_code(args.path.resolve()))
    if args.command == "results":
        return print_result_findings(lint_results(args.path.resolve()))
    try:  # boundary: orchestration
        if args.command == "check":
            return print_results(check_all(args.lab.resolve()))
        if args.command == "hook":
            return run_hook(args.lab.resolve(), sys.stdin.read())
        if args.command == "gate":
            return run_gate(args.lab.resolve(), args.gate_id)
        if args.command == "init":
            print(f"created {init_vault(args.project, args.results, args.code)}")
        if args.command == "release":
            print(f"released: {', '.join(release(args.lab.resolve(), args.gate_id)) or 'nothing new'}")
        if args.command == "snapshot":
            snapshot(args.lab, args.gate_id, args.agent, args.dest)
            print(f"snapshot for {args.agent} in {args.dest}")
    except (LabError, OSError, ValueError) as refusal:
        print(f"refused: {refusal}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.exit(main())
