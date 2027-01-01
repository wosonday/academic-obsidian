# Nguồn academic/scripts/lab_gates.py · 2026-12-19
"""The lab vault and its gates: checks, the pass rule, blind release and per-researcher snapshots."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata

from paper_paths import check_drive, is_link_like, is_unc, local_path, resolve_inside, write_atomic
from lab_html import Finding, compare_number, lint_html, read_json, read_rows, read_text


VAULT_FOLDERS = ("decisions", "gates", "notes/codex", "notes/agy", "reports", "learning")

GATE_TEMPLATES = Path(__file__).resolve().parents[1] / "templates/gates"

RESEARCHERS = ("codex", "agy")

GATE_KINDS = ("G1", "G2", "G3", "G4")

PLACEHOLDER = re.compile(r"(?i)^(?:todo|tbd|n/a|none|null|placeholder|chưa điền|trống)$")

DESIGN_HEADINGS = (
    "Câu hỏi", "Giả thuyết", "Dữ liệu", "Baseline", "Chia giai đoạn",
    "Chỉ số", "Phép kiểm thống kê", "Tiêu chí bác bỏ", "Phương án thay thế",
)

QA_CHECKS = ("missing", "sentinels", "units", "calendar", "ranges", "duplicates", "leakage")

DISCUSSION_HEADINGS = ("Câu hỏi đã làm rõ", "Cách làm và vì sao", "Phương án đã bỏ", "Điểm còn mở", "Thống nhất")

CLAIM_COLUMNS = ["claim", "paper", "zotero_key", "location", "verdict"]

NUMBER_COLUMNS = ["manuscript_location", "value", "src", "row", "col"]


class LabError(Exception):
    """A command was refused; the message says why."""


def git_repo_of(path: Path) -> Path | None:
    """Tìm kho gần nhất từ dự án, kể cả worktree có tệp .git."""
    try:  # boundary: io
        path = path.resolve()
        for folder in (path, *path.parents):
            if (folder / ".git").exists():
                return folder
    except (OSError, RuntimeError) as error:
        raise LabError("Không xác định được kho Git. Kiểm tra quyền đọc và .gitignore.") from error
    return None


def policy_git(git: str, repo: Path, *args: str, data: bytes | None = None,
               _exec=subprocess.run) -> subprocess.CompletedProcess:
    """Cô lập cây làm việc, chỉ mục và cấu hình Git khỏi môi trường gọi."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    return _exec([git, "-C", str(repo), "-c", f"core.excludesFile={os.devnull}", *args],
                 input=data, stdin=subprocess.DEVNULL if data is None else None,
                 capture_output=True, timeout=20, env=env)


def _worktree_rule(repo: Path, path: Path, probe: bytes, output: bytes) -> bool:
    # -v -z trả nguồn, dòng, mẫu và đường dẫn. Git bỏ qua truy vấn không khớp.
    fields = output.split(b"\0")
    if len(fields) not in (5, 9) or fields[-1] or fields[3] != probe:
        return False
    if any(not pattern or pattern.startswith(b"!") for pattern in fields[2::4]):
        return False
    source = repo / os.fsdecode(fields[0])
    if source.name != ".gitignore" or is_link_like(source) or not source.is_file():
        return False
    resolved = source.resolve()
    if not resolved.is_relative_to(repo) or ".git" in resolved.relative_to(repo).parts:
        return False
    # Với thư mục chưa tạo, Git có thể trả * cho cả hai dạng dù sau * có !lab/.
    if probe.endswith(b"/") and not path.exists() and fields[1].isdigit():
        relative = path.relative_to(resolved.parent).as_posix()
        negated = {f"!{path.name}/", f"!{relative}/", f"!/{relative}/"}
        later = resolved.read_bytes().splitlines()[int(fields[1]):]
        if any(os.fsdecode(line.rstrip(b" ")) in negated for line in later):
            return False
    return True


def is_git_ignored(repo: Path, path: Path, expect_dir: bool = False,
                   _exec=subprocess.run, _which=shutil.which) -> bool:
    """Chỉ chấp nhận quy tắc trong cây làm việc và đường dẫn chưa được theo dõi."""
    try:  # boundary: io
        repo = repo.resolve()
        path = path.resolve()
        relative = path.relative_to(repo).as_posix()
        probe = os.fsencode(relative + "/" if expect_dir or path.is_dir() else relative)
    except (OSError, RuntimeError, ValueError) as error:
        raise LabError("Cần đường dẫn trong kho Git. Kiểm tra đường dẫn và thêm quy tắc vào .gitignore.") from error

    try:  # boundary: process
        git = _which("git")
        if not git:
            raise LabError("Không tìm thấy Git. Cài Git và thêm quy tắc bỏ qua dự án vào .gitignore.")
        # Mẫu * có thể che !lab khi chỉ hỏi lab/. Kiểm thêm tên không có dấu / cuối.
        data = probe + b"\0"
        if probe.endswith(b"/"):
            data += probe[:-1] + b"\0"
        result = policy_git(git, repo, "check-ignore", "-v", "-z", "--no-index", "--stdin",
                            data=data, _exec=_exec)
        if result.returncode not in (0, 1):
            raise LabError(f"git check-ignore trả mã {result.returncode}. Kiểm tra kho và .gitignore.")
        if result.returncode or not _worktree_rule(repo, path, probe, result.stdout):
            return False
        tracked = policy_git(git, repo, "--literal-pathspecs", "ls-files", "-z", "--", relative, _exec=_exec)
        if tracked.returncode:
            raise LabError(f"git ls-files trả mã {tracked.returncode}. Kiểm tra kho và .gitignore.")
        return not tracked.stdout
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise LabError("Không kiểm tra được Git. Kiểm tra kho và .gitignore.") from error


def init_vault(project: Path, results: str | None = None, code: str | None = None) -> Path:
    project = project.resolve()
    lab = project / "lab"
    if lab.exists() or is_link_like(lab):
        raise LabError(f"{lab} đã tồn tại. Không ghi đè.")
    repo = git_repo_of(project)
    if repo is not None:
        for path in (project, lab):
            if not is_git_ignored(repo, path, expect_dir=True):
                raise LabError(f"Git chưa bỏ qua {path} hoặc đã theo dõi tệp bên trong. Kiểm tra chỉ mục và .gitignore.")
    for folder in VAULT_FOLDERS:
        (lab / folder).mkdir(parents=True)
    write_atomic(lab / "HANDOFF.md", "# HANDOFF\n\nTrạng thái dở dang, tối đa 30 dòng.\n".encode())
    config = {
        "result_roots": ["gates", "reports"] + ([results] if results else []),
        "code_roots": [code] if code else [],
        "exempt": [],
    }
    write_atomic(lab / "lab.json", (json.dumps(config, indent=2) + "\n").encode())
    return lab


def load_config(lab: Path) -> dict | None:
    """Return lab.json, or None when it is missing or not the expected shape."""
    config = read_json(lab / "lab.json")
    if config is None or "result_roots" not in config:
        return None
    for key in ("result_roots", "code_roots", "external_roots", "exempt"):
        values = config.get(key, [])
        if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
            return None
    return config


def external_roots_of(lab: Path) -> list[Path]:
    """Trả danh sách thư mục ngoài được khai báo tường minh trong lab.json."""
    config = load_config(lab)
    if not config:
        return []
    roots: list[Path] = []
    for raw in config.get("external_roots", []):
        if not raw.strip() or "\x00" in raw or is_unc(raw):
            continue
        candidate = Path(local_path(raw))
        if candidate.is_absolute() and not is_link_like(candidate) and candidate.is_dir():
            roots.append(candidate.resolve())
    return roots


def _resolve_input(raw_item: str, project: Path, external_roots: list[Path]) -> tuple[Path, Path] | None:
    if not raw_item or "\x00" in raw_item or is_unc(raw_item):
        return None
    candidate = Path(local_path(raw_item))
    if candidate.is_absolute():
        if is_link_like(candidate):
            return None
        resolved = candidate.resolve()
        for root in external_roots:
            if resolved.is_relative_to(root) and resolved.is_file():
                rel = Path("external") / root.name / resolved.relative_to(root)
                return resolved, rel
        return None
    try:  # boundary: io
        resolved = resolve_inside(project, project / raw_item)
    except ValueError:
        return None
    if _relative_parts_ci(resolved, project) is None or not resolved.is_file():
        return None
    return resolved, resolved.relative_to(project)


def read_gate_kind(gate_dir: Path) -> str | None:
    kind = (read_json(gate_dir / "gate.json") or {}).get("gate")
    return kind if kind in GATE_KINDS else None


def _strip_comments(text: str) -> str:
    """Chuẩn hóa NFC, bỏ chú thích HTML (kể cả chưa đóng) và ký tự định dạng Unicode."""
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"<!--.*$", "", text, flags=re.S)
    return "".join(
        " " if unicodedata.category(ch) == "Zs" else ch
        for ch in text
        if unicodedata.category(ch) != "Cf"
    )


def _norm_ws(text: str) -> str:
    return " ".join(text.split())


def valid_reading(text: str) -> bool:
    """Bài phải có nội dung thật, không tính chú thích, ký tự vô hình, tiêu đề mẫu hay nhãn trống."""
    for raw_line in _strip_comments(text).splitlines():
        line = _norm_ws(raw_line)
        if not line or line.startswith("#"):
            continue
        line = re.sub(r"(?i)^Khuyến nghị\s*:?\s*", "", line).strip()
        if not line or PLACEHOLDER.fullmatch(line):
            continue
        if any(unicodedata.category(ch)[0] in ("L", "N") for ch in line):
            return True
    return False


def read_views(gate_dir: Path) -> set[str]:
    """Names of the researchers whose independent reading is in the gate folder."""
    return {name for name in RESEARCHERS if valid_reading(read_text(gate_dir / "independent" / f"{name}.md"))}


def read_sections(text: str) -> dict[str, str]:
    """Map each '## heading' to the text below it, up to the next H1 or H2."""
    sections: dict[str, str] = {}
    current = None
    for line in unicodedata.normalize("NFC", text).splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            sections[current] = ""
        elif re.match(r"#\s", line):
            current = None
        elif current is not None:
            sections[current] += line + "\n"
    return sections


def check_design(gate_dir: Path) -> list[Finding]:
    sections = read_sections(read_text(gate_dir / "design.md"))
    return [
        Finding("G101", f"design.md has no content under '## {heading}'")
        for heading in DESIGN_HEADINGS if not sections.get(heading, "").strip()
    ]


def check_readings(gate_dir: Path, independent_code: str, cross_code: str) -> list[Finding]:
    """Two independent readings and two cross-reviews, unless single-view.md gives a reason for one view."""
    views = read_views(gate_dir)
    single = gate_dir / "single-view.md"
    if single.exists():
        findings = [] if valid_reading(read_text(single)) else [Finding(independent_code, "single-view.md gives no reason")]
        if not views:
            findings.append(Finding(independent_code, "no independent reading in independent/"))
        return findings
    findings = [
        Finding(independent_code, f"independent/{name}.md is missing or empty")
        for name in RESEARCHERS if name not in views
    ]
    for name in ("codex-on-agy", "agy-on-codex"):
        if not read_text(gate_dir / "cross" / f"{name}.md").strip():
            findings.append(Finding(cross_code, f"cross/{name}.md is missing or empty"))
    return findings


def read_named_lines(text: str) -> dict[str, str]:
    """Map '- name: text' lines to {name: text}; names are claude, codex or agy."""
    matches = re.finditer(r"^\s*-\s*(claude|codex|agy)\s*:(.*)$", text, re.I | re.M)
    return {match.group(1).lower(): match.group(2).strip() for match in matches}


def check_discussion(gate_dir: Path) -> list[Finding]:
    """G1 and G3: the record of the discussion with the PI; dissent is kept and answered, never required away."""
    text = unicodedata.normalize("NFC", read_text(gate_dir / "discussion.md"))
    sections = read_sections(re.sub(r"<!--.*?-->", "", text, flags=re.S))
    findings = [
        Finding("DISC01", f"discussion.md has no content under '## {heading}'")
        for heading in DISCUSSION_HEADINGS if not sections.get(heading, "").strip()
    ]
    opinions = read_named_lines(sections.get("Ý kiến", ""))
    rejections = read_named_lines(sections.get("PI bác", ""))
    views = read_views(gate_dir) if (gate_dir / "single-view.md").exists() else set(RESEARCHERS)
    for name in ("claude", *sorted(views)):
        opinion = re.match(r"(không đồng ý|đồng ý)\b[\s—:,.-]*(.*)", opinions.get(name, ""), re.I)
        if not opinion:
            findings.append(Finding("DISC02", f"'## Ý kiến' needs '- {name}: đồng ý' or '- {name}: không đồng ý — lý do'"))
        elif opinion.group(1).lower() == "không đồng ý":
            if not opinion.group(2).strip():
                findings.append(Finding("DISC02", f"{name} disagrees without giving a reason"))
            if not rejections.get(name):
                findings.append(Finding("DISC03", f"'## PI bác' needs the PI's reason for overruling {name}"))
    return findings


def check_approval(gate_dir: Path, code: str) -> list[Finding]:
    if (gate_dir / "approval.md").is_file():
        return []
    return [Finding(code, "approval.md is missing; only the PI writes it")]


def check_qa(gate_dir: Path) -> list[Finding]:
    checks = (read_json(gate_dir / "qa.json") or {}).get("checks")
    if not isinstance(checks, list):
        return [Finding("G201", "qa.json is missing, unreadable or has no 'checks' list")]
    entries = [check for check in checks if isinstance(check, dict)]
    names = [str(check.get("name")) for check in entries]
    findings = [Finding("G201", f"qa.json has no check '{name}'") for name in QA_CHECKS if name not in names]
    findings += [Finding("G201", f"qa.json lists '{name}' twice") for name in sorted(set(names)) if names.count(name) > 1]
    for name, check in zip(names, entries):
        status = check.get("status")
        note = check.get("note")
        if status == "accepted" and not (isinstance(note, str) and note.strip()):
            findings.append(Finding("G203", f"check '{name}' is accepted without a note"))
        elif status not in ("pass", "accepted"):
            findings.append(Finding("G202", f"check '{name}' has status '{status}'"))
    return findings


def check_table(path: Path, columns: list[str], code: str) -> tuple[list[dict], list[Finding]]:
    """Read a CSV that must have exactly these columns, at least one row and no empty cell."""
    rows = read_rows(path) if path.is_file() else None
    if not rows:
        return [], [Finding(code, f"{path.name} is missing, unreadable or has no rows")]
    if list(rows[0]) != columns:
        return [], [Finding(code, f"{path.name} columns must be {','.join(columns)}")]
    complete = [row for row in rows if all((row.get(name) or "").strip() for name in columns)]
    findings = [
        Finding(code, f"{path.name} row {number} has an empty cell")
        for number, row in enumerate(rows, 1) if row not in complete
    ]
    return complete, findings


def check_manuscript_numbers(gate_dir: Path, project: Path) -> list[Finding]:
    rows, findings = check_table(gate_dir / "numbers.csv", NUMBER_COLUMNS, "G402")
    lab = gate_dir.parents[1] if len(gate_dir.parents) >= 2 and gate_dir.parent.name == "gates" else None
    ext_roots = external_roots_of(lab) if lab is not None else []
    proj_resolved = project.resolve()
    for row in rows:
        src = row["src"]
        matched = _resolve_input(src, proj_resolved, ext_roots)
        if matched is None:
            findings.append(Finding("G403", f"{row['manuscript_location']}: '{src}' is not a file inside the project"))
            continue
        problem = compare_number(row["value"], matched[0], row["row"], row["col"])
        if problem:
            findings.append(Finding("G403", f"{row['manuscript_location']}: {problem}"))
    return findings


def find_pi_reading_problem(gate_dir: Path) -> str | None:
    cleaned = _strip_comments(read_text(gate_dir / "pi-reading.md"))
    if not valid_reading(cleaned):
        return "pi-reading.md is missing or empty"
    template = _strip_comments(read_text(GATE_TEMPLATES / "G3/pi-reading.md"))
    if _norm_ws(cleaned) == _norm_ws(template):
        return "pi-reading.md is still the untouched template"
    template_lines = {_norm_ws(line) for line in template.splitlines() if line.strip()}
    sections = read_sections(cleaned)
    if sections:
        template_sections = read_sections(template)
        for heading, body in sections.items():
            norm_body = _norm_ws(body)
            tmpl_body = _norm_ws(template_sections.get(heading, ""))
            if not valid_reading(body) or norm_body in template_lines or (tmpl_body and norm_body == tmpl_body):
                return f"pi-reading.md has no real content under '## {heading}'"
        return None
    if not any(_norm_ws(line) not in template_lines and valid_reading(line) for line in cleaned.splitlines()):
        return "pi-reading.md is still the untouched template"
    return None


def check_gate(gate_dir: Path, project: Path) -> list[Finding]:
    """Machine checks for one gate folder lab/gates/<id>/; project is the folder that holds lab/."""
    kind = read_gate_kind(gate_dir)
    if kind is None:
        return [Finding("GATE001", f"{gate_dir.name}/gate.json is missing or does not name G1, G2, G3 or G4")]
    findings = lint_html(gate_dir, project)
    if not (gate_dir / "brief.md").is_file():
        findings.append(Finding("GATE002", "brief.md is missing"))
    if kind == "G1":
        findings += check_design(gate_dir) + check_readings(gate_dir, "G102", "G103") + check_approval(gate_dir, "G104")
        findings += check_discussion(gate_dir)
    if kind == "G2":
        findings += check_qa(gate_dir)
    if kind == "G3":
        problem = find_pi_reading_problem(gate_dir)
        findings += [Finding("G301", problem)] if problem else []
        findings += check_readings(gate_dir, "G302", "G302") + check_approval(gate_dir, "G303")
        findings += check_discussion(gate_dir)
    if kind == "G4":
        findings += check_table(gate_dir / "claims.csv", CLAIM_COLUMNS, "G401")[1]
        findings += check_manuscript_numbers(gate_dir, project)
    return findings


def gate_passed(gate: str, findings: list[Finding], approval: str) -> bool:
    """Decide whether a gate counts as passed. The PI chose this rule on 2026-12-07:
    G1/G3 need a line starting "PI duyệt"; warnings and a single view do not block.

    gate: the gate kind from gate.json, "G1", "G2", "G3" or "G4".
    findings: everything check_gate returned for the folder, errors and warnings
        (a Finding with warning=True is a warning, e.g. HTML006W).
    approval: the text of approval.md, "" when the file does not exist.

    Return True when the PI accepts the gate as passed. The `gate` command exits 1 on any error
    finding whatever this returns, so True only matters when there are no errors.
    """
    if any(not finding.warning for finding in findings):
        return False
    if gate not in ("G1", "G3"):
        return True
    text = unicodedata.normalize("NFC", approval)
    return re.search(r"^PI duyệt\b", text, re.I | re.M) is not None


def _lab_path(lab: Path, path: Path) -> Path:
    if is_link_like(path):
        raise LabError(f"Từ chối liên kết tượng trưng trong lab: {path.name}")
    try:  # boundary: io
        return resolve_inside(lab, path)
    except ValueError as error:
        raise LabError(str(error)) from error


def gate_path(lab: Path, gate_id: str) -> Path:
    """Xác minh các đường dẫn chung trước khi đọc cổng hoặc mở bài."""
    if not isinstance(gate_id, str) or gate_id not in GATE_KINDS:
        raise LabError("gate must stay inside the project under lab/gates (G1–G4)")
    gates = _lab_path(lab, lab / "gates")
    gate = _lab_path(lab, gates / gate_id)
    notes = _lab_path(lab, lab / "notes")
    independent = _lab_path(lab, gate / "independent")
    cross = _lab_path(lab, gate / "cross")
    for name in RESEARCHERS:
        folder = _lab_path(lab, notes / name)
        _lab_path(lab, folder / f"{gate_id}.md")
        _lab_path(lab, independent / f"{name}.md")
    for folder in (gate, cross):
        if folder.is_dir():
            for item in folder.iterdir():
                _lab_path(lab, item)
    return gate


def release(lab: Path, gate_id: str) -> list[str]:
    """Kiểm đủ bài trước khi mở bài đầu tiên, giữ nguyên bài đã nộp."""
    lab = lab.resolve()
    gate = gate_path(lab, gate_id)
    kind = read_gate_kind(gate)
    if kind is None:
        raise LabError(f"{gate} has no valid gate.json")
    problem = find_pi_reading_problem(gate) if kind == "G3" else None
    if problem:
        raise LabError(f"{problem}; the PI writes it before the readings are released")
    notes = {}
    for name in RESEARCHERS:
        note = lab / "notes" / name / f"{gate_id}.md"
        if note.is_file():
            text = note.read_text(encoding="utf-8-sig")
            if not valid_reading(text):
                raise LabError(f"Bài của {name} chưa có nội dung.")
            notes[name] = text
    if not notes:
        raise LabError(f"no lab/notes/<codex|agy>/{gate_id}.md to release")
    if len(notes) < len(RESEARCHERS) and not valid_reading(read_text(gate / "single-view.md")):
        raise LabError("only one reading is in; wait for the other, or give a reason in single-view.md")
    released = []
    for name, text in notes.items():
        target = _lab_path(lab, gate / "independent" / f"{name}.md")
        if not target.exists():
            target.parent.mkdir(exist_ok=True)
            write_atomic(target, text.encode())
            released.append(name)
    return released


def list_inputs(brief: str) -> list[str]:
    lines = read_sections(brief).get("Inputs", "").splitlines()
    return [line.strip()[2:].strip().strip("`") for line in lines if line.strip().startswith("- ")]


def _relative_parts_ci(path: Path, base: Path) -> tuple[str, ...] | None:
    """So khớp tiền tố đường dẫn không phân biệt hoa/thường theo từng thành phần."""
    path_parts = tuple(part.casefold() for part in path.parts)
    base_parts = tuple(part.casefold() for part in base.parts)
    if len(path_parts) < len(base_parts) or path_parts[:len(base_parts)] != base_parts:
        return None
    return path_parts[len(base_parts):]


def is_private_to_a_researcher(path: Path, lab: Path) -> bool:
    """Notes, independent readings, cross-reviews and the PI's reading never go into a snapshot."""
    for candidate, root in ((path, lab), (Path(os.path.realpath(path)), Path(os.path.realpath(lab)))):
        parts = _relative_parts_ci(candidate, root)
        if not parts:
            continue
        if parts[0] == "notes":
            return True
        if parts[0] == "gates" and any(part in {"independent", "cross", "pi-reading.md"} for part in parts[1:]):
            return True
    return False


def _snapshot_files(lab: Path, gate: Path, agent: str) -> list[tuple[Path, Path]]:
    project = lab.parent
    files = []
    for name in ("gate.json", "brief.md", "design.md"):
        path = _lab_path(lab, gate / name)
        if path.is_file():
            files.append((path, Path("BRIEF.md" if name == "brief.md" else name)))
    ext_roots = external_roots_of(lab)
    for item in list_inputs(read_text(gate / "brief.md")):
        if not Path(local_path(item)).is_absolute():
            raw_target = project / item
            if is_private_to_a_researcher(raw_target, lab):
                raise LabError("input is not a shareable file inside the project")
        matched = _resolve_input(item, project.resolve(), ext_roots)
        if matched is None:
            raise LabError("input must stay inside the project or configured external_roots")
        path, rel = matched
        if is_private_to_a_researcher(path, lab):
            raise LabError("input is not a shareable file inside the project")
        files.append((path, Path("inputs") / rel))
    kind = read_gate_kind(gate)
    if kind and (kind != "G3" or not find_pi_reading_problem(gate)) and read_views(gate) == set(RESEARCHERS):
        other = next(name for name in RESEARCHERS if name != agent)
        reading = _lab_path(lab, gate / "independent" / f"{other}.md")
        files.append((reading, Path("cross") / reading.name))
    return files


def snapshot(lab: Path, gate_id: str, agent: str, dest: Path) -> None:
    """Chỉ công bố thư mục đã chép đủ tệp, giữ nguyên byte dữ liệu."""
    lab = lab.resolve()
    gate = gate_path(lab, gate_id)
    if agent not in RESEARCHERS or not gate.is_dir():
        raise LabError(f"need an existing gate and one of {RESEARCHERS}")
    lab_real = Path(os.path.realpath(lab))
    for candidate in (dest, Path(os.path.realpath(dest))):
        if _relative_parts_ci(candidate, lab) is not None or _relative_parts_ci(candidate, lab_real) is not None:
            raise LabError("snapshot destination must stay outside lab/")
    if is_link_like(dest) or (dest.exists() and (not dest.is_dir() or any(dest.iterdir()))):
        raise LabError(f"{dest} is not empty")
    files = _snapshot_files(lab, gate, agent)
    dest.parent.mkdir(parents=True, exist_ok=True)
    check_drive(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=f".{dest.name}.") as staging:
        for source, relative in files:
            target = resolve_inside(Path(staging), Path(staging) / relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        check_drive(dest)
        if dest.exists():
            dest.rmdir()
        for attempt in range(5):
            try:  # boundary: io
                Path(staging).rename(dest)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 4:
                    raise
                time.sleep(0.05)
