"""Cầu NotebookLM (`nlm`) có cổng an toàn hai lớp và kiểm sai lệch cho vault Academic."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import paper_paths
import paper_ws
from paper_zotero import Item, has_unusual_tag, is_preprint, meta_hash, normalize_doi, normalize_tag

FORBIDDEN_TAGS = ("unpublished", "draft", "private", "confidential", "retracted")
MAP_SCHEMA = 1
MAP_KEYS = frozenset({"schema", "backend", "collection_key", "notebook_id", "last_checked", "items"})
ENTRY_KEYS = frozenset({"doi", "url", "source_id", "source_state", "meta_hash", "synced_at"})
SOURCE_STATES = frozenset({"pending", "active", "failed"})
INTERNAL_TLDS = frozenset({"localhost", "local", "internal", "lan", "home", "arpa", "invalid", "test", "example"})
CLOUD_HOSTS = (
    "docs.google.com", "drive.google.com", "overleaf.com", "dropbox.com",
    "dl.dropboxusercontent.com", "onedrive.live.com", "1drv.ms", "sharepoint.com",
    "notion.so", "notion.site", "box.com", "icloud.com",
)
REPO_HOSTS = ("github.com", "gitlab.com", "osf.io", "zenodo.org")
TRACKING_PARAMS = frozenset({"fbclid", "gclid"})
FORBIDDEN_FLAGS = frozenset({"--file", "--text", "--drive", "-f", "-t"})
PROTECTED_DIRS = frozenset({"draft", "lab", "literature"})
PROTECTED_SOURCES = frozenset({"refs.bib", "citekeys.json", "sources-map.json"})
EXTERNAL_META_KEYS = ("project_root", "results_bundle", "code_repo", "manuscript_path")
PRIVATE_QUESTION_TOKENS = (
    "nlm chat start", "draft/", "draft\\", "lab/", "lab\\", "literature/", "literature\\",
    "papers/@", "sources.md", "papers.base", "citekeys.json", "refs.bib", "sources-map.json",
    "numbers.csv", "claims.csv", "pi-reading.md", "handoff.md", "workspace.md", "paper.md",
    "results_bundle", "code_repo", "project_root", "..", "\\\\",
)
_DOI_BAD_RE = re.compile(r"(?:\.\.|[?#\\]|%(?:2e|2f|3f|23|5c))", re.I)
_NB_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", re.ASCII)
_DRIVE_PATH_RE = re.compile(r"[a-z]:[\\/]|/mnt/[a-z]/", re.I)
_VALID_LOGIN_RE = re.compile(r"(?m)^(?:✓\s*)?Authentication valid\s*$")
_NUM_LABEL_RE = re.compile(r"(?:0x[0-9a-f]+|[0-9]+)", re.I)
_SECRET_ENVS = ("NOTEBOOKLM_COOKIES", "NLM_COOKIE", "GOOGLE_API_KEY", "GEMINI_API_KEY")
_AUTH_RE = re.compile(
    r"(?i)((?:set-)?cookie|authorization|bearer|basic|__secure-[\w-]+|sapisid|hsid|ssid|sid|snlm0e|at|token|api[_-]?key|access_token)"
    r"(\s*[=:]\s*|\s+)(?:bearer\s+|basic\s+)?[^\s,;]+"
)
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PROFILE_RE = re.compile(r"(?:/" + r"home/[^/\s]+|[A-Za-z]:\\Users\\[^\\\s]+)", re.I)
_LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_.-]{24,}")
MAX_ERROR_LEN = 400
MAX_URL_LEN = 2000
MAX_QUESTION_LEN = 1200
DEFAULT_TIMEOUT = 120
CATEGORIES = ("NEW", "CHANGED", "REMOVED", "BLOCKED", "NOW_BLOCKED", "ORPHAN", "REMOTE_MISSING", "REMOTE_FAILED")

Runner = Callable[[list[str]], object]


def _redact(text: str) -> str:
    result = str(text)
    for name in _SECRET_ENVS:
        secret = os.environ.get(name, "")
        if secret:
            result = result.replace(secret, "[REDACTED]")
    result = _AUTH_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", result)
    result = re.sub(r"(?i)\b(bearer|basic)\s+\S+", r"\1 [REDACTED]", result)
    result = _PROFILE_RE.sub("[REDACTED]", result)
    result = _EMAIL_RE.sub("[REDACTED]", result)
    result = _LONG_TOKEN_RE.sub("[REDACTED]", result)
    return result[:MAX_ERROR_LEN - 3] + "..." if len(result) > MAX_ERROR_LEN else result


class Blocked(Exception):
    """Cổng an toàn từ chối thao tác Notebook."""


class NotebookError(Exception):
    """Lỗi khi gọi hoặc đồng bộ NotebookLM."""

    def __init__(self, message: str) -> None:
        super().__init__(_redact(message))


@dataclass(frozen=True)
class RemoteSource:
    id: str
    url: str
    status: int


def _checked_doi(raw: str) -> str:
    cleaned = raw.strip()
    if _DOI_BAD_RE.search(cleaned):
        raise Blocked("DOI chứa ký tự điều hướng hoặc truy vấn bị cấm.")
    try:  # boundary: orchestration
        doi = normalize_doi(cleaned)
    except ValueError as error:
        raise Blocked("DOI không hợp lệ.") from error
    if _DOI_BAD_RE.search(doi):
        raise Blocked("DOI không hợp lệ.")
    return doi


def _is_ip_or_numeric_host(host: str) -> bool:
    if "[" in host or "]" in host:
        return True
    try:  # boundary: orchestration
        ipaddress.ip_address(host)
    except ValueError:
        return all(_NUM_LABEL_RE.fullmatch(label) for label in host.split("."))
    return True


def _matches_domain(host: str, domains: tuple[str, ...]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def validate_public_url(url: str, *, allow_repo_hosts: bool = False) -> str:
    """Chỉ chấp nhận URL HTTPS công khai, không IP nội bộ, không cloud cá nhân."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_LEN:
        raise Blocked("URL không hợp lệ hoặc quá dài.")
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F or ch == "\\" for ch in url):
        raise Blocked("URL chứa khoảng trắng, ký tự điều khiển hoặc dấu gạch chéo ngược.")
    try:  # boundary: orchestration
        parts = urlsplit(url)
    except ValueError as error:
        raise Blocked("URL không hợp lệ.") from error
    if parts.scheme.lower() != "https" or not parts.netloc:
        raise Blocked("Chỉ cho phép URL HTTPS công khai.")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise Blocked("URL không được chứa thông tin xác thực.")
    try:  # boundary: orchestration
        port = parts.port
    except ValueError as error:
        raise Blocked("Cổng URL không hợp lệ.") from error
    if port is not None and not (1 <= port <= 65535):
        raise Blocked("Cổng URL ngoài phạm vi cho phép.")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host or "." not in host or _is_ip_or_numeric_host(host):
        raise Blocked("Từ chối địa chỉ IP hoặc tên miền nội bộ.")
    if host.rsplit(".", 1)[-1] in INTERNAL_TLDS:
        raise Blocked("Từ chối tên miền nội bộ hoặc thử nghiệm.")
    if _matches_domain(host, CLOUD_HOSTS):
        raise Blocked("Từ chối kho lưu trữ đám mây cá nhân.")
    if not allow_repo_hosts and _matches_domain(host, REPO_HOSTS):
        raise Blocked("Nguồn kho mã cần PI xác nhận riêng.")
    return url


def canonical_url(url: str) -> str:
    """Chuẩn hóa URL để chống trùng nguồn sau timeout hoặc chuyển hướng."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").rstrip(".").lower().removeprefix("www.")
    port = parts.port
    if port in (80, 443):
        port = None
    netloc = f"{host}:{port}" if port else host
    path = parts.path.rstrip("/") or "/"
    params = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
              if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS]
    params.sort()
    return urlunsplit(("https", netloc, path, urlencode(params), ""))


def resolve_source_url(item: Item) -> str:
    """Lấy URL công khai duy nhất để nạp: ưu tiên DOI hợp lệ, không thì URL đã kiểm."""
    if item.doi.strip():
        return "https://doi.org/" + _checked_doi(item.doi)
    return validate_public_url(item.url, allow_repo_hosts=True)


def _non_delete_block_reason(item: Item) -> str | None:
    if has_unusual_tag(item):
        return "Mục có nhãn chứa ký tự bất thường ngoài ASCII."
    tags = {normalize_tag(tag) for tag in item.tags}
    forbidden = sorted(tags & set(FORBIDDEN_TAGS))
    if forbidden:
        return f"Mục có nhãn cấm: {', '.join(forbidden)}."
    verified = "verified-public" in tags
    if is_preprint(item) and not verified:
        return "Preprint chưa được PI gắn nhãn verified-public."
    if item.doi.strip():
        try:  # boundary: orchestration
            _checked_doi(item.doi)
            return None
        except Blocked as error:
            return str(error)
    if not verified:
        return "Thiếu DOI hợp lệ và chưa có nhãn verified-public do PI gắn."
    try:  # boundary: orchestration
        validate_public_url(item.url, allow_repo_hosts=True)
    except Blocked as error:
        return str(error)
    return None


def block_reason(item: Item) -> str | None:
    """Trả lý do chặn mục Zotero hoặc None nếu mục đạt danh sách nguồn tin cậy."""
    if item.deleted:
        return "Mục đã bị xóa trong Zotero."
    return _non_delete_block_reason(item)


def _is_abs_raw(raw: str) -> bool:
    return raw.startswith("/") or bool(re.match(r"^[A-Za-z]:[\\/]", raw))


def _norm_ci(raw: str) -> str:
    text = raw.replace("\\", "/")
    match = re.match(r"^([A-Za-z]):/(.*)", text)
    if match:
        text = f"/mnt/{match.group(1).lower()}/{match.group(2)}"
    return re.sub(r"/+", "/", text).rstrip("/").casefold()


def _has_ancestor_link(path: Path) -> bool:
    current = path
    while True:
        if paper_paths.is_link_like(current):
            return True
        if current.parent == current:
            return False
        current = current.parent


def _external_paths(meta: dict) -> list[str]:
    values = []
    for key in EXTERNAL_META_KEYS:
        if key not in meta:
            continue
        raw = meta[key]
        if (not isinstance(raw, str) or not raw.strip() or "\x00" in raw
                or paper_paths.is_unc(raw) or not _is_abs_raw(raw)
                or ".." in re.split(r"[\\/]+", raw)):
            raise Blocked(f"Đường dẫn {key} trong WORKSPACE.md không hợp lệ.")
        values.append(raw)
    return values


def _check_drive_all(ws: Path) -> None:
    if paper_paths.drive_conflicts(ws):
        raise Blocked("Có bản sao xung đột Drive trong workspace.")
    if ws.parent.is_dir() and any(paper_paths.DRIVE_COPY.search(p.name) for p in ws.parent.iterdir()):
        raise Blocked("Có bản sao xung đột Drive trong thư mục workspace/.")
    root = ws.parent.parent
    if root.is_dir() and any(paper_paths.root_copy(p.name) for p in root.iterdir()):
        raise Blocked("Có bản sao xung đột Drive ở gốc vault.")


def _map_path(ws: Path) -> Path:
    return ws / "sources" / "sources-map.json"


def _gate_workspace(ws: Path, *, require_notebook_id: bool = False) -> dict:
    if paper_paths.is_link_like(ws) or paper_paths.is_link_like(ws.parent):
        raise Blocked("Thư mục workspace không được là liên kết tượng trưng.")
    page = ws / "WORKSPACE.md"
    mpath = _map_path(ws)
    if paper_paths.is_link_like(page) or paper_paths.is_link_like(mpath.parent) or paper_paths.is_link_like(mpath):
        raise Blocked("Tệp metadata hoặc sources-map.json không được là liên kết tượng trưng.")
    _check_drive_all(ws)
    meta = paper_ws.load(ws)
    if paper_ws.lane_state(meta) == "invalid":
        raise Blocked("lane thiếu, sai hoặc frontmatter lỗi; chặn mọi lệnh nb.")
    backend = meta.get("notebook_backend", "nlm")
    if backend != "nlm":
        raise Blocked("notebook_backend chưa được hỗ trợ; chỉ cho phép nlm.")
    nb_id = meta.get("notebook_id", "")
    if not isinstance(nb_id, str) or (nb_id and _NB_ID_RE.fullmatch(nb_id) is None):
        raise Blocked("notebook_id không hợp lệ.")
    if require_notebook_id and not nb_id:
        raise Blocked("Workspace chưa có notebook_id.")
    return meta


def guard_path(ws: Path, path: Path) -> None:
    """Chặn mọi đường dẫn thuộc vùng riêng tư, chưa công bố hoặc liên kết tượng trưng."""
    raw = os.fspath(path)
    if not isinstance(raw, str) or not raw or "\x00" in raw or paper_paths.is_unc(raw):
        raise Blocked("Đường dẫn bị từ chối.")
    if not _is_abs_raw(raw) or ".." in re.split(r"[\\/]+", raw):
        raise Blocked("Chỉ chấp nhận đường dẫn tuyệt đối không chứa '..'.")
    if _has_ancestor_link(ws) or _has_ancestor_link(path):
        raise Blocked("Từ chối liên kết tượng trưng trên đường dẫn.")
    meta = paper_ws.load(ws)
    ext_paths = _external_paths(meta)
    ws_norm = _norm_ci(str(ws))
    ws_real = _norm_ci(os.path.realpath(ws))
    cand_norm = _norm_ci(raw)
    cand_real = _norm_ci(os.path.realpath(paper_paths.local_path(raw)))
    blocked = [f"{base}/{d}" for base in (ws_norm, ws_real) for d in PROTECTED_DIRS]
    blocked += [f"{base}/sources/{f}" for base in (ws_norm, ws_real) for f in PROTECTED_SOURCES]
    for ext in ext_paths:
        blocked.append(_norm_ci(ext))
        blocked.append(_norm_ci(os.path.realpath(paper_paths.local_path(ext))))
    for target in blocked:
        for cand in (cand_norm, cand_real):
            if cand == target or cand.startswith(target + "/"):
                raise Blocked("Đường dẫn nằm trong vùng chưa công bố, cấm nạp lên Notebook.")


def _guard_question(meta: dict, question: str) -> None:
    if not isinstance(question, str):
        raise Blocked("Câu hỏi phải là chuỗi văn bản.")
    stripped = question.strip()
    if not stripped or len(question) > MAX_QUESTION_LEN or stripped.startswith("-"):
        raise Blocked("Câu hỏi không hợp lệ hoặc vượt giới hạn.")
    if any(ch in question for ch in ("\x00", "\r", "\x1b")) or any(
        unicodedata.category(ch) == "Cf" for ch in question
    ):
        raise Blocked("Câu hỏi chứa ký tự điều khiển hoặc vô hình.")
    lines = question.splitlines()
    if len(lines) > 3 or any(line.lstrip().startswith("#") for line in lines):
        raise Blocked("Câu hỏi quá nhiều dòng hoặc có dạng bảng/tiêu đề.")
    if len(lines) >= 2 and (all("," in line for line in lines) or all("\t" in line for line in lines)):
        raise Blocked("Không gửi dữ liệu dạng bảng CSV/TSV lên Notebook.")
    lowered = question.casefold()
    tokens = list(PRIVATE_QUESTION_TOKENS)
    for key in EXTERNAL_META_KEYS:
        value = meta.get(key)
        if isinstance(value, str) and value.strip():
            base = Path(value.replace("\\", "/")).name.casefold()
            if len(base) >= 2:
                tokens.append(base)
    if any(tok in lowered for tok in tokens) or _DRIVE_PATH_RE.search(question):
        raise Blocked("Câu hỏi tham chiếu tới tệp hoặc đường dẫn nội bộ bị cấm.")


def _no_dup_pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise NotebookError("sources-map.json có khóa JSON trùng.")
        result[key] = value
    return result


def validate_map(data: object, meta: dict) -> dict:
    """Kiểm tra chặt lược đồ, kiểu và khớp collection/notebook của sources-map.json."""
    if not isinstance(data, dict) or set(data) != MAP_KEYS:
        raise NotebookError("sources-map.json sai cấu trúc khóa.")
    if type(data["schema"]) is not int or data["schema"] != MAP_SCHEMA:
        raise NotebookError("sources-map.json sai phiên bản schema.")
    if data["backend"] != "nlm" or not isinstance(data["last_checked"], str):
        raise NotebookError("sources-map.json sai backend hoặc last_checked.")
    if not isinstance(data["collection_key"], str) or data["collection_key"] != meta.get("zotero_collection", ""):
        raise NotebookError("collection_key trong sources-map.json không khớp WORKSPACE.md.")
    nb_id = data["notebook_id"]
    if not isinstance(nb_id, str) or nb_id != meta.get("notebook_id", ""):
        raise NotebookError("notebook_id trong sources-map.json không khớp WORKSPACE.md.")
    if not isinstance(data["items"], dict):
        raise NotebookError("Trường items trong sources-map.json phải là đối tượng.")
    for key, row in data["items"].items():
        if not isinstance(key, str) or not isinstance(row, dict) or set(row) != ENTRY_KEYS:
            raise NotebookError("Bản ghi trong sources-map.json sai cấu trúc.")
        state = row["source_state"]
        if not isinstance(state, str) or state not in SOURCE_STATES:
            raise NotebookError("source_state trong sources-map.json không hợp lệ.")
        sid = row["source_id"]
        if not isinstance(sid, str) or (state != "pending" and not sid.strip()):
            raise NotebookError("source_id trong sources-map.json không hợp lệ.")
        if not all(isinstance(row[k], str) for k in ("doi", "url", "meta_hash", "synced_at")):
            raise NotebookError("Trường chuỗi trong sources-map.json sai kiểu.")
    return data


def read_map(ws: Path) -> dict | None:
    path = _map_path(ws)
    if paper_paths.is_link_like(path):
        raise Blocked("sources-map.json không được là liên kết tượng trưng.")
    if not path.exists():
        return None
    try:  # boundary: io
        raw = path.read_bytes().decode("utf-8")
        if not raw.strip():
            raise NotebookError("sources-map.json rỗng.")
        data = json.loads(raw, object_pairs_hook=_no_dup_pairs)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise NotebookError(f"Không đọc được sources-map.json: {error}") from error
    return validate_map(data, paper_ws.load(ws))


def write_map(ws: Path, smap: dict) -> None:
    validate_map(smap, paper_ws.load(ws))
    path = _map_path(ws)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(smap, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    try:  # boundary: io
        paper_paths.write_atomic(path, raw)
    except (OSError, FileExistsError) as error:
        raise NotebookError(f"Không ghi được sources-map.json: {error}") from error


def _validate_nlm_args(args: list[str]) -> None:
    if not isinstance(args, list) or not args or not all(isinstance(a, str) and a and "\x00" not in a for a in args):
        raise NotebookError("Lệnh nlm không hợp lệ.")
    if args == ["login", "--check"]:
        return
    if len(args) == 4 and args[:2] == ["notebook", "create"] and args[3] == "-j" and not args[2].startswith("-"):
        return
    if len(args) == 4 and args[:2] == ["source", "list"] and args[3] == "-j" and not args[2].startswith("-"):
        return
    if _valid_add_args(args) or _valid_query_args(args):
        return
    raise NotebookError("Lệnh nlm nằm ngoài danh sách cho phép.")


def _valid_add_args(args: list[str]) -> bool:
    if len(args) not in (7, 9) or args[:2] != ["source", "add"] or args[-1] != "-j":
        return False
    if args[2].startswith("-") or args[3] != "--url" or args[5] != "--wait":
        return False
    if any(tok in FORBIDDEN_FLAGS for tok in args) or args[4].startswith("-"):
        return False
    if len(args) == 9 and (args[6] != "--title" or args[7].startswith("-")):
        return False
    try:  # boundary: orchestration
        validate_public_url(args[4], allow_repo_hosts=True)
    except Blocked:
        return False
    return True


def _valid_query_args(args: list[str]) -> bool:
    if args[:2] != ["notebook", "query"] or len(args) not in (4, 5, 7):
        return False
    if args[2].startswith("-") or args[3].startswith("-"):
        return False
    rest = args[4:]
    if not rest or rest == ["-j"]:
        return True
    return len(rest) == 3 and rest[0] == "-t" and rest[1].isascii() and rest[1].isdigit() and rest[2] == "-j"


def default_run(args: list[str], *, _exec=subprocess.run, _which=shutil.which) -> object:
    """Chạy đúng danh sách lệnh nlm cho phép với bộ lọc che bí mật."""
    _validate_nlm_args(args)
    exe = _which("nlm")
    if not exe:
        raise NotebookError("Không tìm thấy nlm trên PATH.")
    try:  # boundary: process
        result = _exec([exe, *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=DEFAULT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as error:
        raise NotebookError(f"Lỗi chạy nlm: {error}") from error
    if result.returncode != 0:
        err_text = result.stderr.decode("utf-8", errors="replace") if isinstance(result.stderr, bytes) else str(result.stderr)
        raise NotebookError(f"nlm thất bại: {err_text}")
    try:  # boundary: io
        out_text = result.stdout.decode("utf-8") if isinstance(result.stdout, bytes) else str(result.stdout)
    except UnicodeDecodeError as error:
        raise NotebookError("Đầu ra nlm không phải UTF-8 hợp lệ.") from error
    if "-j" not in args:
        return out_text
    try:  # boundary: io
        return json.loads(out_text)
    except json.JSONDecodeError as error:
        raise NotebookError("Đầu ra JSON của nlm không hợp lệ.") from error


def check_login(ws: Path, run: Runner = default_run) -> bool:
    _gate_workspace(ws)
    output = run(["login", "--check"])
    if not isinstance(output, str) or _VALID_LOGIN_RE.search(output) is None:
        raise NotebookError("Phiên đăng nhập chưa hợp lệ. Hãy chạy: nlm login")
    return True


def parse_source_list(raw: object) -> list[RemoteSource]:
    if not isinstance(raw, list):
        raise NotebookError("Danh sách nguồn từ Notebook phải là mảng.")
    sources = []
    for row in raw:
        if not isinstance(row, dict) or not {"id", "url", "status"}.issubset(row):
            raise NotebookError("Bản ghi nguồn từ Notebook thiếu trường bắt buộc.")
        sid, url, status = row["id"], row["url"], row["status"]
        if not isinstance(sid, str) or not sid.strip() or not isinstance(url, str) or type(status) is not int:
            raise NotebookError("Bản ghi nguồn từ Notebook sai kiểu dữ liệu.")
        sources.append(RemoteSource(sid, url, status))
    return sources


def classify(items: list[Item], smap: dict | None, remote: list[RemoteSource] | None = None) -> dict[str, list[str]]:
    mapped = smap["items"] if smap else {}
    buckets: dict[str, set[str]] = {name: set() for name in CATEGORIES}
    present_keys = set()
    for item in items:
        present_keys.add(item.key)
        reason = block_reason(item)
        if item.key in mapped:
            if item.deleted and _non_delete_block_reason(item) is None:
                buckets["REMOVED"].add(item.key)
            elif reason is not None:
                buckets["NOW_BLOCKED"].add(item.key)
            elif meta_hash(item) != mapped[item.key]["meta_hash"]:
                buckets["CHANGED"].add(item.key)
        elif reason is not None:
            buckets["BLOCKED"].add(item.key)
        else:
            buckets["NEW"].add(item.key)
    for key in set(mapped) - present_keys:
        buckets["REMOVED"].add(key)
    if remote is not None:
        remote_by_id = {src.id: src for src in remote}
        mapped_ids = {row["source_id"] for row in mapped.values() if row["source_id"]}
        for src in remote:
            if src.id not in mapped_ids:
                buckets["ORPHAN"].add(src.id)
        for key, row in mapped.items():
            sid = row["source_id"]
            if not sid:
                continue
            if sid not in remote_by_id:
                buckets["REMOTE_MISSING"].add(key)
            elif remote_by_id[sid].status != 2:
                buckets["REMOTE_FAILED"].add(key)
    return {name: sorted(buckets[name]) for name in CATEGORIES}


def plan(ws: Path, items: list[Item], remote: list[RemoteSource] | None = None) -> dict[str, list[str]]:
    _gate_workspace(ws)
    return classify(items, read_map(ws), remote)


def drift(ws: Path, items: list[Item], remote: bool = False, run: Runner = default_run) -> dict[str, list[str]]:
    meta = _gate_workspace(ws)
    smap = read_map(ws)
    remote_list = None
    if remote:
        nb_id = meta.get("notebook_id", "")
        if not nb_id:
            raise Blocked("Workspace chưa có notebook_id để kiểm từ xa.")
        remote_list = parse_source_list(run(["source", "list", nb_id, "-j"]))
    return classify(items, smap, remote_list)


def _find_match(item: Item, url: str, remote: list[RemoteSource], *, is_pending: bool) -> RemoteSource | None:
    target = canonical_url(url)
    matches = [src for src in remote if _safe_canon(src.url) == target]
    if len(matches) > 1:
        raise NotebookError("Phát hiện nhiều nguồn trùng URL trên Notebook; dừng chờ PI xử lý.")
    if matches:
        return matches[0]
    if is_pending and item.doi.strip():
        doi = _checked_doi(item.doi).casefold()
        doi_matches = [src for src in remote if doi in src.url.casefold()]
        if len(doi_matches) > 1:
            raise NotebookError("Phát hiện nhiều nguồn khớp DOI chuyển hướng; dừng chờ PI xử lý.")
        if doi_matches:
            return doi_matches[0]
    return None


def _safe_canon(url: str) -> str:
    try:  # boundary: orchestration
        return canonical_url(url)
    except ValueError:
        return ""


def _status_to_state(status: int) -> str:
    if status == 2:
        return "active"
    if status == 3:
        return "failed"
    return "pending"


def _ensure_map(ws: Path, meta: dict, run: Runner) -> tuple[dict, str, list[str]]:
    smap = read_map(ws)
    nb_id = meta.get("notebook_id", "")
    actions: list[str] = []
    created_nb = False
    if not nb_id:
        created = run(["notebook", "create", f"paper-{ws.name}", "-j"])
        if not isinstance(created, dict) or not isinstance(created.get("notebook_id"), str) or not created["notebook_id"]:
            raise NotebookError("Không tạo được notebook mới.")
        nb_id = created["notebook_id"]
        if _NB_ID_RE.fullmatch(nb_id) is None:
            raise NotebookError("notebook_id mới không hợp lệ.")
        paper_ws.update_meta(ws, {"notebook_id": nb_id})
        actions.append(f"CREATE {nb_id}")
        created_nb = True
    if smap is None:
        smap = {
            "schema": MAP_SCHEMA, "backend": "nlm",
            "collection_key": meta.get("zotero_collection", ""),
            "notebook_id": nb_id, "last_checked": "", "items": {},
        }
        if created_nb:
            write_map(ws, smap)
    return smap, nb_id, actions


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _reconcile_pending(ws: Path, smap: dict, by_key: dict[str, Item], remote: list[RemoteSource], actions: list[str]) -> None:
    for key, row in list(smap["items"].items()):
        if row["source_state"] != "pending" or key not in by_key:
            continue
        match = _find_match(by_key[key], row["url"], remote, is_pending=True)
        if match is None:
            raise NotebookError(f"Nguồn pending {key} chưa xác định được trên Notebook; dừng chờ PI xử lý.")
        row["source_id"] = match.id
        row["source_state"] = _status_to_state(match.status)
        row["meta_hash"] = meta_hash(by_key[key])
        write_map(ws, smap)
        actions.append(f"RECONCILE {key} -> {match.id} ({row['source_state']})")


def _ingest_new(ws: Path, smap: dict, nb_id: str, item: Item, remote: list[RemoteSource], run: Runner, actions: list[str]) -> None:
    url = resolve_source_url(item)
    existing = _find_match(item, url, remote, is_pending=False)
    if existing is not None:
        state = _status_to_state(existing.status)
        smap["items"][item.key] = {
            "doi": item.doi.strip(), "url": url, "source_id": existing.id,
            "source_state": state, "meta_hash": meta_hash(item), "synced_at": _now_iso(),
        }
        write_map(ws, smap)
        actions.append(f"ADOPT {item.key} -> {existing.id} ({state})")
        return
    smap["items"][item.key] = {
        "doi": item.doi.strip(), "url": url, "source_id": "",
        "source_state": "pending", "meta_hash": meta_hash(item), "synced_at": "",
    }
    write_map(ws, smap)
    try:  # boundary: process
        added = run(["source", "add", nb_id, "--url", url, "--wait", "-j"])
    except (OSError, subprocess.SubprocessError) as error:
        raise NotebookError(f"source add bị gián đoạn cho {item.key}; chạy lại sync để đối chiếu: {error}") from error
    if not isinstance(added, dict) or not isinstance(added.get("source_id"), str) or not added["source_id"]:
        raise NotebookError(f"source add không trả source_id hợp lệ cho {item.key}.")
    sid = added["source_id"]
    after = parse_source_list(run(["source", "list", nb_id, "-j"]))
    matched = next((src for src in after if src.id == sid), None)
    state = _status_to_state(matched.status) if matched is not None else "pending"
    smap["items"][item.key].update(source_id=sid, source_state=state, synced_at=_now_iso())
    write_map(ws, smap)
    remote[:] = after
    actions.append(f"ADD {item.key} -> {sid} ({state})")


def sync(ws: Path, items: list[Item], apply: bool = False, run: Runner = default_run) -> list[str]:
    meta = _gate_workspace(ws)
    smap = read_map(ws)
    report = classify(items, smap)
    if not apply:
        return [f"{kind}: {', '.join(ids)}" for kind, ids in report.items() if ids]
    if not meta.get("notebook_id") and smap is None and not report["NEW"]:
        return [f"BLOCKED: {', '.join(report['BLOCKED'])}"] if report["BLOCKED"] else []
    check_login(ws, run)
    smap, nb_id, actions = _ensure_map(ws, meta, run)
    remote = parse_source_list(run(["source", "list", nb_id, "-j"]))
    if not _map_path(ws).exists():
        write_map(ws, smap)
    by_key = {item.key: item for item in items}
    _reconcile_pending(ws, smap, by_key, remote, actions)
    full = classify(items, smap, remote)
    for kind in ("NOW_BLOCKED", "REMOVED", "ORPHAN", "REMOTE_MISSING", "REMOTE_FAILED"):
        if full[kind]:
            actions.append(f"{kind}: {', '.join(full[kind])}")
    for key in full["CHANGED"]:
        smap["items"][key]["meta_hash"] = meta_hash(by_key[key])
        write_map(ws, smap)
        actions.append(f"CHANGED: {key}")
    for key in full["NEW"]:
        _ingest_new(ws, smap, nb_id, by_key[key], remote, run, actions)
    return actions


def query(ws: Path, question: str, items: list[Item], run: Runner = default_run) -> str:
    meta = _gate_workspace(ws, require_notebook_id=True)
    _guard_question(meta, question)
    try:  # boundary: orchestration
        smap = read_map(ws)
    except NotebookError as error:
        raise Blocked(f"sources-map.json không hợp lệ; dừng truy vấn: {error}") from error
    nb_id = meta["notebook_id"]
    remote = parse_source_list(run(["source", "list", nb_id, "-j"]))
    if smap is None:
        raise Blocked("Chưa có sources-map.json hợp lệ để xác minh nguồn.")
    active = [row for row in smap["items"].values() if row["source_state"] == "active"]
    if not active or len(active) != len(smap["items"]):
        raise Blocked("Có nguồn chưa ở trạng thái active; dừng truy vấn.")
    report = classify(items, smap, remote)
    for kind in ("NOW_BLOCKED", "REMOVED", "ORPHAN", "REMOTE_MISSING", "REMOTE_FAILED"):
        if report[kind]:
            raise Blocked(f"Phát hiện {kind}; dừng truy vấn để bảo đảm an toàn nguồn.")
    payload = run(["notebook", "query", nb_id, question, "-j"])
    if not isinstance(payload, dict) or not isinstance(payload.get("answer"), str):
        raise NotebookError("Phản hồi truy vấn Notebook không hợp lệ.")
    return (
        "Gợi ý từ Notebook — xác minh lại trong bài gốc bằng zotero-cli read trước khi trích dẫn:\n\n"
        + payload["answer"]
    )
