# Nguồn Learning/.harness/scripts/lint_harness.py và academic/scripts/lint_harness.py · 2026-12-19
"""Kiểm tra ngoại tuyến tính độc lập, mã Python và tài liệu Academic."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
from harness_markdown import Issue, cells, check_links, parse_document
from lab_code import lint_python_file
from lab_gates import policy_git

MODEL_DOC = "docs/README.md"
MODEL = re.compile(r"\b(?:gemini-\d|claude-(?:opus|sonnet|haiku|fable)-\d|gpt-\d|deep-research-)[\w.-]*\b", re.I)
START, END = "<!-- harness:lab-models:start -->", "<!-- harness:lab-models:end -->"
LAB_ROLES = {"pi": "user", "lab-head": "claude-code", "method-researcher": "codex",
             "check-researcher": "agy", "lit-researcher": "gemini-api",
             "deterministic-audit": "script/lab-check"}
RESULT_OUTPUT = {"result-output": "html-required", "html-self-contained": "enforced",
                 "number-provenance": "enforced", "publish-online": "forbidden"}
CONTRACTS = {
    "rules/LAB-RULES.md": {"lab-roles": LAB_ROLES,
                           "security-policy": {"captcha-human-boundary": "enforced"}},
    "docs/HTML-REPORT.md": {"result-output": RESULT_OUTPUT},
    "docs/DATA-BOUNDARIES.md": {"data-classes": {
        "public": "any-tier", "restricted": "triad-only", "unpublished": "triad-read-only"}},
    "docs/ZOTERO-CITATIONS.md": {"citation-policy": {
        "citation-source": "zotero", "new-source-intake": "zotero-cli-add", "bibliography": "zotero-cli-export",
        "cite-check": "zotero-keys", "manual-reference-entry": "forbidden"}},
    "docs/ZOTERO-NOTEBOOK.md": {"notebook": {
        "ingestion": "nlm", "when-available": "google-mcp", "sources": "published-only",
        "unpublished": "forbidden", "free-tier-unpublished": "forbidden"}},
}
# Khóa cả điều kiện trong phần diễn giải, ngoài hai cột đầu của bảng.
LANE_RULES = (
    "`lane: unpublished` là chế độ chặt nhất. Notebook chỉ nhận bài đã công bố của người khác qua danh sách tin cậy.",
    "Không bao giờ gửi nội dung của bài này, kể cả `draft/`, `lab/`, `results_bundle`, `code_repo`, "
    "`project_root`, prompt hay dữ liệu chưa công bố.",
    "`lane: public` nghĩa là bài của workspace đã công bố. Vẫn áp dụng cùng danh sách tin cậy.",
    "Nếu `lane` thiếu, sai giá trị, trùng khóa hoặc có dòng mơ hồ liên quan đến `lane`, trạng thái là `invalid`. "
    "Chặn mọi lệnh `nb` đến khi sửa metadata.",
)
SOURCES_RULE = (
    "Không gửi `literature/`, `sources/refs.bib`, `sources/citekeys.json` hay `sources/sources-map.json` "
    "lên Notebook, kể cả trích đoạn trong câu hỏi."
)
TEXT_CONTRACTS = {
    "rules/LAB-RULES.md": (
        "Không chạy `nlm chat start`.",
        "Nạp nguồn Notebook bằng liên kết DOI/URL trước. Chỉ dùng PDF bài đã công bố khi PI duyệt từng trường hợp.",
        "`zotero-cli add` luôn dùng `--attach-mode none` trừ khi PI duyệt ngoại lệ.",
        "Mọi thao tác xóa hoặc ghi đè tệp, mục Zotero, notebook hay nguồn cần PI đồng ý riêng. "
        "Agent chỉ báo, không tự xóa.",
    ),
    "docs/ZOTERO-NOTEBOOK.md": (
        *LANE_RULES, SOURCES_RULE,
        "Nguồn cần DOI hợp lệ hoặc nhãn `verified-public` do PI gắn.",
        "Các nhãn `unpublished`, `draft`, `private`, `confidential`, `retracted` luôn chặn.",
        "Chỉ bài đã công bố, ưu tiên DOI hoặc URL. PDF cần PI duyệt từng lần.",
        "Danh sách nguồn tin cậy loại mục đã xóa, nhãn lạ và preprint chưa được PI gắn `verified-public` cho đúng mục.",
        "Cầu `nlm` chỉ cho phép `login --check`, `notebook create`, `source add --url`, `source list` và `notebook query`.",
        "Mỗi `query` luôn gọi `nlm source list` trước `nlm notebook query`.",
    ),
    "skills/nlm-cli/SKILL.md": (
        *LANE_RULES, SOURCES_RULE, "Cấm `nlm chat start`.", "Chỉ PI gắn `verified-public`.",
        "Luôn chặn nhãn `unpublished`, `draft`, `private`, `confidential`, `retracted`.",
    ),
    "templates/workspace/PAPER.md": (
        *LANE_RULES, SOURCES_RULE,
        "Cả hai chế độ đều yêu cầu DOI hợp lệ hoặc nhãn `verified-public` do PI gắn và không có nhãn cấm.",
        "Loại nguồn có nhãn `unpublished`, `draft`, `private`, `confidential` hoặc `retracted`.",
    ),
    "docs/WORKSPACE.md": (*LANE_RULES, SOURCES_RULE),
}
REQUIRED = {
    *CONTRACTS, *TEXT_CONTRACTS, "templates/workspace/WORKSPACE.md", MODEL_DOC, "ACADEMIC.md", "docs/GATES.md", "docs/LAB-VAULT.md",
    "docs/ARCHITECTURE.md",
    "docs/EXPERIMENTS-CODE.md", "docs/REVISION.md", "docs/HYPERRESEARCH-OPTIONAL.md",
    "docs/WORKFLOW.md",
    "skills/zotero-cli/SKILL.md", "skills/zotero-cli/reference.md",
}
# Chỉ giữ nguyên tiền tố nhật ký Task 0 đã xác minh. Các dòng nối thêm vẫn chịu mọi kiểm tra.
TASK0_BYTES = 5305
TASK0_SHA256 = "56a4081a4e8b37ca53a3ced2db6e4904443f4303e21fb7b535eafdf7ad274e1a"
IGNORED = {"__pycache__", ".git", ".venv"}
# PLINT003 chỉ miễn tests/ và tiền tố Task 0 khớp SHA ở trên. Kiểm cả lib/ và chính tệp lint.
EXTERNAL_PATH = re.compile(r"[.]harnessing|\b[a-z]:[\\/]|/(?:mnt/[a-z]|home/[^/\s]+)/", re.I)
# Nguồn academic/scripts/harness_routing.py · 2026-12-19
SECRET = re.compile(r"\b(?:nvapi-[A-Za-z0-9_-]{20,}|sk-(?:ant-api|proj-)[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35})")
DISALLOWED_MODEL_OR_WORKER = re.compile(
    r"opencode-go/[\w.-]+|opencode/deepseek-[\w.*-]+|nvidia-[a-z0-9_-]+/[\w.*/-]+|"
    r"\b(?:owner:\s*|TPL=)worker-(?:fast|mid|strong)\b", re.I,
)


def contract_rows(name: str, key: str, lines: list[str], start: int, end: int,
                  issues: list[Issue]) -> list[tuple[str, str]]:
    rows = []
    for index in range(start + 1, end):
        line = lines[index]
        columns = [cell.strip() for cell in cells(line)]
        valid = line.startswith("|") and line.endswith("|") and len(columns) == 3
        if index == start + 1:
            valid = valid and columns[0] in {"Vai", "Loại", "Quy tắc"} and all(columns)
        elif index == start + 2:
            valid = valid and all(re.fullmatch(r":?-{3,}:?", cell) for cell in columns)
        else:
            valid = valid and all(re.fullmatch(r"`[^`]+`", cell) for cell in columns[:2])
            if valid:
                rows.append((columns[0][1:-1], columns[1][1:-1]))
        if not valid:
            issues.append(Issue(name, index + 1, "POLICY002", f"Hàng sai định dạng trong bảng {key}."))
    return rows


def check_contracts(texts: dict[str, str]) -> list[Issue]:
    issues = []
    for name, clauses in TEXT_CONTRACTS.items():
        visible = re.sub(r"<!--.*?-->", "", texts.get(name, ""), flags=re.S)
        normalized = " ".join(visible.split())
        for clause in clauses:
            if clause not in normalized:
                issues.append(Issue(name, 1, "POLICY004", f"Thiếu quy tắc: {clause}"))
    for name, tables in CONTRACTS.items():
        lines = [line.strip() for line in texts.get(name, "").splitlines()]
        for key, expected in tables.items():
            start, end = f"<!-- harness:{key}:start -->", f"<!-- harness:{key}:end -->"
            if lines.count(start) != 1 or lines.count(end) != 1 or lines.index(start) >= lines.index(end):
                issues.append(Issue(name, 1, "POLICY004", f"Sai cặp mốc của bảng {key}."))
                continue
            first = lines.index(start)
            rows = contract_rows(name, key, lines, first, lines.index(end), issues)
            if sorted(rows) != sorted(expected.items()):
                issues.append(Issue(name, first + 1, "POLICY004", f"Sai bảng quy tắc {key}."))
    return issues


def check_content(name: str, text: str) -> list[Issue]:
    issues = [Issue(name, number, "SEC001", "Có thể có khóa API viết trực tiếp.")
              for number, line in enumerate(text.splitlines(), 1) if SECRET.search(line)]
    if name == "BUILD-LOG.md":
        raw = text.encode()
        prefix = raw[:TASK0_BYTES]
        if hashlib.sha256(prefix).hexdigest() == TASK0_SHA256:
            text = "\n" * prefix.count(b"\n") + raw[TASK0_BYTES:].decode()
        else:
            issues.append(Issue(name, 1, "PLINT003", "SHA-256 của tiền tố Task 0 không khớp."))
    lines = text.splitlines()
    model_rows = set()
    if name == MODEL_DOC:
        if lines.count(START) == lines.count(END) == 1:
            for index in range(lines.index(START) + 1, lines.index(END)):
                if lines[index].startswith("|") and MODEL.search(lines[index]):
                    model_rows.add(index)
        names = [model for index in model_rows for model in MODEL.findall(lines[index])]
        if len(model_rows) != 7 or len(names) != 7 or len(set(names)) != 7:
            issues.append(Issue(name, 1, "PLINT001", "Cần một bảng gồm bảy dòng model."))
    for index, line in enumerate(lines):
        if not name.startswith("tests/") and EXTERNAL_PATH.search(line):
            issues.append(Issue(name, index + 1, "PLINT003", "Phụ thuộc đường dẫn kho ngoài."))
        if DISALLOWED_MODEL_OR_WORKER.search(line):
            issues.append(Issue(name, index + 1, "TRIAD001", "Không dùng worker hoặc model ngoài nhóm lab."))
        if index not in model_rows and MODEL.search(line):
            issues.append(Issue(name, index + 1, "PLINT001", "Tên model nằm ngoài bảng ở docs/README.md."))
    return issues


def _git_line(line: str) -> str:
    # Git giữ khoảng trắng đầu và dấu cách cuối được escape bằng số lẻ dấu gạch chéo.
    line = line.removesuffix("\r")
    trimmed = line.rstrip(" ")
    escapes = len(trimmed) - len(trimmed.rstrip("\\"))
    return trimmed + " " if trimmed != line and escapes % 2 else trimmed


def git_lines(path: Path) -> list[str]:
    try:  # boundary: io
        return [_git_line(line) for line in path.read_bytes().decode("utf-8-sig").split("\n")]
    except (OSError, UnicodeError):
        return []  # Không đọc được tệp cũng là thiếu các quy tắc bắt buộc.


def _keeps_lf(attributes: list[str]) -> bool:
    valid = False
    for line in attributes:
        fields = line.split()
        if line.lstrip() in ("* text=auto eol=lf", "* text eol=lf"):
            valid = True
        elif fields[:1] == ["*"]:
            for attr in fields[1:]:
                if attr in {"eol", "-eol", "!eol"} or attr.startswith("eol="):
                    valid = valid and attr == "eol=lf"
    return valid


def _git_probes(git: str, vault: Path) -> set[str]:
    failed = set()
    for code, paths in (("GIT001", ("workspace/_lint_probe/x.md", "workspace/_lint_probe.md")),
                        ("GIT004", ("HOME.md", "HOME-GHI-CHU.md"))):
        for path in paths:
            try:  # boundary: process
                result = policy_git(git, vault, "check-ignore", "-q", "--no-index", "--", path)
                if result.returncode:
                    failed.add(code)
            except (OSError, subprocess.SubprocessError):
                failed.add(code)
    return failed


def _index_issue(git: str, vault: Path) -> Issue | None:
    try:  # boundary: process
        result = policy_git(git, vault, "ls-files", "-z")
        if result.returncode == 0:
            if any(re.match(rb"(?i)^workspace/|^home(-ghi-chu)?\.md\Z", path)
                   for path in result.stdout.split(b"\0")):
                return Issue("../.git", 1, "GIT003", "Git đang theo dõi tệp riêng trong workspace/ hoặc HOME.")
            return None
    except (OSError, subprocess.SubprocessError):
        return Issue("../.git", 1, "GIT003", "Không chạy được git ls-files để kiểm tra tệp riêng.")
    return Issue("../.git", 1, "GIT003", "Không đọc được chỉ mục Git để kiểm tra tệp riêng.")


def check_git_policy(vault: Path) -> list[Issue]:
    if not (vault / ".git").exists():
        return []
    issues = []
    git = shutil.which("git")
    failed = _git_probes(git, vault) if git else set()
    ignored = git_lines(vault / ".gitignore")
    if ("GIT001" in failed or "/workspace/*" not in ignored or
            any(line.startswith(("!/workspace", "!workspace", "!*"))
                for line in ignored[ignored.index("/workspace/*") + 1:])):
        issues.append(Issue("../.gitignore", 1, "GIT001", "Cần dòng /workspace/* có hiệu lực và không bị phủ định phía sau."))
    if not _keeps_lf(git_lines(vault / ".gitattributes")):
        issues.append(Issue("../.gitattributes", 1, "GIT002", "Cần dòng * text=auto eol=lf và không ghi đè eol cho *."))
    if git and (issue := _index_issue(git, vault)):
        issues.append(issue)
    if "GIT004" in failed or "/HOME.md" not in ignored or "/HOME-GHI-CHU.md" not in ignored:
        issues.append(Issue("../.gitignore", 1, "GIT004", "Cần hai dòng /HOME.md và /HOME-GHI-CHU.md có hiệu lực."))
    return issues


def lint(root: Path) -> list[Issue]:
    root = root.resolve()
    documents = {}
    issues = check_git_policy(root.parent)

    def on_error(error: OSError) -> None:
        issues.append(Issue(".", 1, "IO001", "Không duyệt được cây tệp."))

    for directory, folders, files in os.walk(root, onerror=on_error):
        folders[:] = [folder for folder in folders if folder not in IGNORED]
        for entry in folders + files:
            path = Path(directory) / entry
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                issues.append(Issue(name, 1, "IO002", "Không kiểm được liên kết tượng trưng."))
                continue
            if entry in folders or path.suffix in {".pyc", ".pyo"}:
                continue
            try:  # boundary: io
                text = path.read_bytes().decode("utf-8")
                if path.suffix.lower() == ".py":
                    for line, finding in lint_python_file(path, Path(name)):
                        if not finding.warning:
                            issues.append(Issue(name, line, finding.code, finding.message))
            except (OSError, UnicodeError):
                issues.append(Issue(name, 1, "IO001", "Không đọc được UTF-8."))
                continue
            issues.extend(check_content(name, text))
            if path.suffix.lower() == ".md":
                documents[name] = parse_document(name, text)
    for name in REQUIRED - documents.keys():
        issues.append(Issue(name, 1, "PLINT002", "Thiếu tài liệu bắt buộc."))
    issues.extend(check_contracts({name: doc.text for name, doc in documents.items()}))
    for doc in documents.values():
        try:  # boundary: io
            check_links(root, doc, documents)
        except (OSError, ValueError):
            doc.error(1, "IO003", "Không kiểm được liên kết.")
        issues.extend(doc.issues)
    return sorted(issues)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    issues = lint(parser.parse_args(argv).root)
    for issue in issues:
        print(SECRET.sub("[đã ẩn]", f"{issue.path}:{issue.line}: {issue.code} {issue.message}"))
    print(f"Harness lint: {len(issues)} lỗi.")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
