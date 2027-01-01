"""Vai `lit-researcher` (`gemini-api`) tìm nguồn công khai theo nguyên tắc đóng mặc định."""

import argparse
from collections.abc import Callable
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import paper_paths
import paper_ws

DEFAULT_CAPS = {"scout": 5, "ask": 20}
MAX_QUERY_LEN = 600
MAX_ERROR_LEN = 400
TIMEOUT = 600
FAILED_STATES = frozenset({"failed", "cancelled", "canceled", "incomplete", "expired"})
TOPIC_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MODELS_START = "<!-- harness:lab-models:start -->"
MODELS_END = "<!-- harness:lab-models:end -->"
USAGE_HEADER = (
    "# Sổ sử dụng `gemini-api` (`lit-researcher`)\n\n"
    "Mỗi dòng ghi một lượt gọi thật (kể cả `pending` và `failed` để tránh vượt hạn mức khi thử lại).\n\n"
    "| Ngày UTC | Loại | Run ID | Trạng thái | Đích | Truy vấn công khai |\n"
    "|---|---|---|---|---|---|\n"
)
PRIVATE_TOKENS = (
    "draft/", "draft\\", "lab/", "lab\\", "results/", "results\\",
    "literature/", "literature\\", "sources/", "sources\\",
    "refs.bib", "citekeys.json", "sources-map.json", "numbers.csv", "claims.csv",
    "pi-reading.md", "handoff.md", "workspace.md", "paper.md", "workflow.md", "session.md",
    "project_root", "results_bundle", "code_repo",
    "unpublished", "restricted", "confidential", ".env", "secret", "credential", "api_key",
)
_PATH_RE = re.compile(r"(?:[a-z]:[\\/]|/(?:mnt/[a-z]|home/[^/\s]+|users/[^/\s]+)/|\\\\|\.\.)", re.I)
_AT_FILE_RE = re.compile(r"(?:^|\s)@(?:[-./\\~]|\w+[./\\])")
_SECRET_ENVS = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
_AUTH_RE = re.compile(
    r"(?i)((?:set-)?cookie|authorization|bearer|basic|token|api[_-]?key|access_token)"
    r"(\s*[=:]\s*|\s+)(?:bearer\s+|basic\s+)?[^\s,;]+"
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]{24,}")
_SCOUT_PREFIX = "deep" + "-research-"

Runner = Callable[[list[str]], subprocess.CompletedProcess]


def _redact(text: str) -> str:
    result = str(text)
    for name in _SECRET_ENVS:
        secret = os.environ.get(name, "")
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = _AUTH_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", result)
    result = _EMAIL_RE.sub("[REDACTED]", result)
    result = _LONG_TOKEN_RE.sub("[REDACTED]", result)
    return result[:MAX_ERROR_LEN - 3] + "..." if len(result) > MAX_ERROR_LEN else result


class ResearchError(Exception):
    """Lỗi hoặc từ chối bảo mật ở vai `lit-researcher`."""

    def __init__(self, message: str) -> None:
        super().__init__(_redact(message))


def _today_utc(today: str | None) -> str:
    return today if today else datetime.now(timezone.utc).date().isoformat()


def load_research_models(readme_path: Path | None = None) -> tuple[str, str]:
    """Đọc model `scout` và `ask` của `gemini-api` từ bảng duy nhất trong `docs/README.md`."""
    path = readme_path or (Path(__file__).resolve().parents[1] / "docs" / "README.md")
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    if lines.count(MODELS_START) != 1 or lines.count(MODELS_END) != 1:
        raise ResearchError("Không tìm thấy bảng model hợp lệ trong docs/README.md.")
    scout_model = ""
    ask_model = ""
    for line in lines[lines.index(MODELS_START) + 1:lines.index(MODELS_END)]:
        if not (line.startswith("|") and line.endswith("|")):
            continue
        cols = [cell.strip() for cell in line[1:-1].split("|")]
        if len(cols) != 3 or cols[0].lower() != "gemini-api":
            continue
        model = cols[1].strip("`").strip()
        if model.startswith(_SCOUT_PREFIX) and not scout_model:
            scout_model = model
        elif model and not model.startswith(_SCOUT_PREFIX) and not ask_model:
            ask_model = model
    if not scout_model or not ask_model:
        raise ResearchError("Thiếu dòng model gemini-api (scout/ask) trong docs/README.md.")
    return scout_model, ask_model


def validate_topic_slug(topic_slug: object) -> str:
    if not isinstance(topic_slug, str) or len(topic_slug) > 60 or not TOPIC_SLUG_RE.fullmatch(topic_slug):
        raise ResearchError(f"topic_slug không hợp lệ: {topic_slug!r} (chỉ dùng a-z, 0-9 và '-', tối đa 60 ký tự).")
    return topic_slug


def validate_public_query(query: object, *, ws_meta: dict | None = None) -> str:
    """Chặn mọi dấu hiệu tệp đính kèm, đường dẫn máy hoặc nội dung chưa công bố."""
    if not isinstance(query, str) or re.search(r"[\x00-\x1f\x7f\x85\u2028\u2029]", query):
        raise ResearchError("Truy vấn công khai phải là chuỗi trên một dòng, không chứa ký tự điều khiển.")
    cleaned = query.strip()
    if not cleaned:
        raise ResearchError("Truy vấn công khai không được để trống.")
    if len(cleaned) > MAX_QUERY_LEN:
        raise ResearchError(f"Truy vấn vượt quá {MAX_QUERY_LEN} ký tự.")
    if _AT_FILE_RE.search(cleaned):
        raise ResearchError("Từ chối cú pháp đọc tệp/stdin (@file hoặc @-).")
    if _PATH_RE.search(cleaned):
        raise ResearchError("Từ chối truy vấn chứa đường dẫn cục bộ hoặc '..'.")
    lowered = cleaned.lower()
    for token in PRIVATE_TOKENS:
        if token in lowered:
            raise ResearchError(f"Từ chối truy vấn chứa dấu hiệu dữ liệu nội bộ: {token!r}.")
    if ws_meta:
        for key in ("project_root", "manuscript_path", "code_repo", "results_bundle"):
            raw = ws_meta.get(key)
            if isinstance(raw, str) and len(raw.strip()) >= 4 and raw.strip().lower() in lowered:
                raise ResearchError(f"Từ chối truy vấn chứa giá trị của trường nội bộ {key}.")
    return cleaned


def _lab_dir(ws: Path) -> Path:
    return paper_ws.lab_dir(ws, paper_ws.load(ws))


def _usage_path(ws: Path) -> Path:
    target = _lab_dir(ws) / "gemini-usage.md"
    if paper_paths.is_link_like(target):
        raise ResearchError("lab/gemini-usage.md không được là liên kết tượng trưng.")
    return target


def _escape_cell(text: str) -> str:
    return " ".join(text.replace("|", "/").split())[:120]


def usage_count_today(ws: Path, kind: str, day: str) -> int:
    path = _usage_path(ws)
    if not path.is_file():
        return 0
    prefix = f"| {day} | {kind} |"
    return sum(1 for line in path.read_text(encoding="utf-8-sig").splitlines() if line.startswith(prefix))


def _reserve_slot(ws: Path, kind: str, target: str, query: str, day: str, cap: int) -> str:
    path = _usage_path(ws)
    path.parent.mkdir(parents=True, exist_ok=True)
    paper_paths.check_drive(path)
    used = usage_count_today(ws, kind, day)
    if used >= cap:
        raise ResearchError(f"Đã đạt hạn mức ngày cho {kind}: {used}/{cap} ({day}).")
    run_id = os.urandom(6).hex()
    row = f"| {day} | {kind} | {run_id} | pending | {_escape_cell(target)} | {_escape_cell(query)} |\n"
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else USAGE_HEADER
    if text and not text.endswith("\n"):
        text += "\n"
    paper_paths.write_atomic(path, (text + row).encode("utf-8"))
    return run_id


def _settle_slot(ws: Path, run_id: str, status: str) -> None:
    path = _usage_path(ws)
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8-sig")
    updated = text.replace(f"| {run_id} | pending |", f"| {run_id} | {status} |", 1)
    paper_paths.write_atomic(path, updated.encode("utf-8"))


def default_run(args: list[str]) -> subprocess.CompletedProcess:
    exe = shutil.which("gemini-api")
    if not exe:
        raise ResearchError("Không tìm thấy lệnh gemini-api trên máy.")
    try:  # boundary: process
        return subprocess.run(
            [exe, *args], stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ResearchError(f"Lỗi khi gọi gemini-api: {error}") from error


def build_scout_prompt(query: str, angle: str = "") -> str:
    focus = f" Góc tìm kiếm: {angle}." if angle else ""
    return (
        f"Tìm 5–10 nghiên cứu công khai đã bình duyệt liên quan tới chủ đề: '{query}'.{focus} "
        "Chỉ dùng nguồn công khai, bỏ qua trang cần đăng nhập hoặc trả phí. "
        "Trả về danh sách Markdown gồm: tiêu đề, tác giả/năm, DOI hoặc URL, phương pháp chính, "
        "phát hiện định lượng kèm phạm vi/giới hạn và lý do liên quan."
    )


def _extract_interaction_id(stdout: str) -> str:
    match = re.search(r'"id"\s*:\s*"([^"]+)"', stdout) or re.search(r"\b(v1_[\w-]+)", stdout)
    if not match:
        raise ResearchError("Không tìm thấy interaction ID trong phản hồi gemini-api.")
    return match.group(1)


def _parse_interaction(stdout: str) -> tuple[str | None, str]:
    try:  # boundary: io
        data = json.loads(stdout)
    except ValueError:
        return None, stdout
    if not isinstance(data, dict):
        return None, stdout
    texts: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            if isinstance(node.get("text"), str):
                texts.append(node["text"])
            for key, value in node.items():
                if key != "input":
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    steps = data.get("steps")
    if isinstance(steps, list):
        walk([item for item in steps if isinstance(item, dict) and item.get("type") == "model_output"])
    else:
        walk(data.get("outputs", data))
    status = data.get("status")
    return (status if isinstance(status, str) else None), "\n\n".join(texts) or stdout


def scout(ws: Path, topic_slug: str, query: str, *, angle: str = "",
          apply: bool = False, cap: int | None = None, today: str | None = None,
          run: Runner | None = None) -> dict:
    """Chạy thử hoặc khởi chạy Deep Research công khai cho một góc chủ đề."""
    slug = validate_topic_slug(topic_slug)
    meta = paper_ws.load(ws)
    clean_query = validate_public_query(query, ws_meta=meta)
    clean_angle = validate_public_query(angle, ws_meta=meta) if angle.strip() else ""
    scout_model, _ = load_research_models()
    day = _today_utc(today)
    daily_cap = cap if cap is not None else DEFAULT_CAPS["scout"]
    prompt = build_scout_prompt(clean_query, clean_angle)
    cmd = ["agent", "run", prompt, "--agent", scout_model, "--background",
           "--stream=false", "--no-interactive", "--output-format", "json"]
    if not apply:
        return {"mode": "dry-run", "model": scout_model, "prompt": prompt,
                "used_today": usage_count_today(ws, "scout", day), "cap": daily_cap, "command": cmd}
    run_id = _reserve_slot(ws, "scout", slug, clean_query, day, daily_cap)
    done = (run or default_run)(cmd)
    if done.returncode != 0:
        _settle_slot(ws, run_id, "failed")
        raise ResearchError(f"gemini-api thoát mã {done.returncode}: {done.stderr}")
    interaction_id = _extract_interaction_id(done.stdout)
    _settle_slot(ws, run_id, "ok")
    meta_path = _lab_dir(ws) / "research" / f"scout-{slug}.json"
    if paper_paths.is_link_like(meta_path):
        raise ResearchError("Tệp provenance không được là liên kết tượng trưng.")
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    paper_paths.check_drive(meta_path)
    record = {"topic_slug": slug, "interaction_id": interaction_id, "date_utc": day,
              "model": scout_model, "query": clean_query, "angle": clean_angle}
    paper_paths.write_atomic(meta_path, (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    return {"mode": "applied", "id": interaction_id, "model": scout_model, "meta_path": str(meta_path)}


def collect(ws: Path, topic_slug: str, *, dry_run: bool = False,
            today: str | None = None, run: Runner | None = None) -> tuple[int, str]:
    """Lấy kết quả Deep Research về `sources/scout-<slug>.md` (không tự nạp Zotero/Notebook)."""
    slug = validate_topic_slug(topic_slug)
    meta_path = _lab_dir(ws) / "research" / f"scout-{slug}.json"
    if not meta_path.is_file():
        raise ResearchError(f"Chưa có lượt scout cho '{slug}' (thiếu {meta_path.name}).")
    record = json.loads(meta_path.read_text(encoding="utf-8-sig"))
    interaction_id = str(record["interaction_id"])
    cmd = ["agent", "status", interaction_id, "--no-interactive", "--output-format", "json"]
    if dry_run:
        return 0, f"Chạy thử: sẽ gọi gemini-api {' '.join(cmd)}"
    done = (run or default_run)(cmd)
    if done.returncode != 0:
        raise ResearchError(f"gemini-api thoát mã {done.returncode}: {done.stderr}")
    status, text = _parse_interaction(done.stdout)
    if status in FAILED_STATES:
        raise ResearchError(f"Lượt scout {interaction_id} kết thúc lỗi ({status}).")
    if status not in (None, "completed"):
        return 4, f"Lượt scout {interaction_id} đang chạy ({status}); thử collect lại sau."
    out_path = ws / "sources" / f"scout-{slug}.md"
    if paper_paths.is_link_like(out_path):
        raise ResearchError("Tệp ứng viên không được là liên kết tượng trưng.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    paper_paths.check_drive(out_path)
    header = "\n".join([
        f"# Ứng viên tài liệu: {slug}", "",
        f"- **interaction_id:** `{interaction_id}`",
        f"- **date_utc:** `{_today_utc(today)}`",
        f"- **model:** `{record.get('model', '-')}`",
        f"- **query:** {record.get('query', '-')}", "",
        "> Ứng viên do `lit-researcher` thu thập từ nguồn công khai, chưa xác minh. "
        "Không tự nạp Zotero hay NotebookLM; hãy kiểm bài gốc rồi nhập qua `zotero-cli add --attach-mode none`.",
        "", text.strip(), "",
    ])
    paper_paths.write_atomic(out_path, header.encode("utf-8"))
    return 0, str(out_path)


def ask(ws: Path, query: str, *, apply: bool = False, cap: int | None = None,
        today: str | None = None, run: Runner | None = None) -> dict:
    """Chạy thử hoặc hỏi nhanh một câu hỏi công khai qua `gemini-api`."""
    meta = paper_ws.load(ws)
    clean_query = validate_public_query(query, ws_meta=meta)
    _, ask_model = load_research_models()
    day = _today_utc(today)
    daily_cap = cap if cap is not None else DEFAULT_CAPS["ask"]
    cmd = ["generate", clean_query, "--model", ask_model, "--no-interactive"]
    if not apply:
        return {"mode": "dry-run", "model": ask_model, "query": clean_query,
                "used_today": usage_count_today(ws, "ask", day), "cap": daily_cap, "command": cmd}
    run_id = _reserve_slot(ws, "ask", "public-ask", clean_query, day, daily_cap)
    done = (run or default_run)(cmd)
    if done.returncode != 0:
        _settle_slot(ws, run_id, "failed")
        raise ResearchError(f"gemini-api thoát mã {done.returncode}: {done.stderr}")
    _settle_slot(ws, run_id, "ok")
    return {"mode": "applied", "model": ask_model, "answer": done.stdout.strip()}


def format_usage(ws: Path, *, today: str | None = None) -> str:
    day = _today_utc(today)
    lines = [
        f"Hạn mức gemini-api ngày {day} (UTC):",
        f"  scout: {usage_count_today(ws, 'scout', day)}/{DEFAULT_CAPS['scout']}",
        f"  ask:   {usage_count_today(ws, 'ask', day)}/{DEFAULT_CAPS['ask']}",
    ]
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="paper research")
    sub = parser.add_subparsers(dest="sub", required=True)
    p_scout = sub.add_parser("scout")
    p_scout.add_argument("slug")
    p_scout.add_argument("topic_slug")
    p_scout.add_argument("--query", required=True)
    p_scout.add_argument("--angle", default="")
    p_scout.add_argument("--apply", action="store_true")
    p_collect = sub.add_parser("collect")
    p_collect.add_argument("slug")
    p_collect.add_argument("topic_slug")
    p_collect.add_argument("--dry-run", action="store_true")
    p_ask = sub.add_parser("ask")
    p_ask.add_argument("slug")
    p_ask.add_argument("--question", required=True)
    p_ask.add_argument("--apply", action="store_true")
    p_usage = sub.add_parser("usage")
    p_usage.add_argument("slug")
    return parser


def main(argv: list[str]) -> int:
    args = _build_parser().parse_args(argv)
    ws = paper_ws.workspace_path(paper_paths.harness_root().parent, args.slug)
    if args.sub == "usage":
        print(format_usage(ws))
        return 0
    if args.sub == "collect":
        code, message = collect(ws, args.topic_slug, dry_run=args.dry_run)
        print(message)
        return code
    if args.sub == "scout":
        result = scout(ws, args.topic_slug, args.query, angle=args.angle, apply=args.apply)
        if result["mode"] == "dry-run":
            print(f"Chạy thử (chưa gửi): model={result['model']} ({result['used_today']}/{result['cap']})")
            print(result["prompt"])
            print("Thêm --apply sau khi PI duyệt câu truy vấn công khai này.")
            return 0
        print(f"Đã khởi chạy scout: {result['id']} -> {result['meta_path']}")
        return 0
    result = ask(ws, args.question, apply=args.apply)
    if result["mode"] == "dry-run":
        print(f"Chạy thử (chưa gửi): model={result['model']} ({result['used_today']}/{result['cap']})")
        print(result["query"])
        print("Thêm --apply sau khi PI duyệt câu hỏi công khai này.")
        return 0
    print(result["answer"])
    return 0
