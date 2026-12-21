# Nguồn Learning/.harness/scripts/learn_paths.py · 2026-12-19
"""Windows and WSL paths and atomic file replacement."""

from collections.abc import Callable
from contextlib import suppress
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile

DRIVE_COPY = re.compile(r" \(\d+\)(?:\.|$)")
MOUNT = re.compile(r"/mnt/([a-zA-Z])(?:/(.*))?")
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def is_unc(raw: str) -> bool:
    """True nếu chuỗi bắt đầu bằng đường dẫn UNC hoặc tiền tố thiết bị Windows."""
    return len(raw) >= 2 and raw[0] in "\\/" and raw[1] in "\\/"


def is_link_like(path: Path) -> bool:
    """True nếu đường dẫn là symlink hoặc Windows junction/reparse point."""
    if path.is_symlink():
        return True
    is_junction = getattr(path, "is_junction", None)
    if callable(is_junction) and is_junction():
        return True
    try:  # boundary: io
        info = os.lstat(path)
    except OSError:
        return False
    return bool(getattr(info, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT)


def to_wsl(path) -> str:
    p = str(path).replace("\\", "/")
    return f"/mnt/{p[0].lower()}{p[2:]}" if re.match(r"^[A-Za-z]:/", p) else p


def resolve_inside(base: Path, target: Path) -> Path:
    """Kiểm tra theo thành phần đường dẫn thực, kể cả khi đích chưa tồn tại."""
    root = Path(os.path.realpath(base))
    resolved = Path(os.path.realpath(target))
    if not resolved.is_relative_to(root):
        raise ValueError(f"Đường dẫn nằm ngoài {root}: {target}")
    return resolved


def root_copy(name: str) -> bool:
    """Nhận diện cả hai vị trí hậu tố Drive của tệp ở gốc vault."""
    match = DRIVE_COPY.search(name)
    if not match:
        return False
    stem = name[:match.start()].casefold()
    suffix = name[match.end() - 1:].casefold()
    if stem == "home":
        return True
    if stem in {"claude", "agents"}:
        return suffix == ".md"
    return stem in {"home.md", "claude.md", "agents.md", "workspace", ".harness"} and suffix == ")"


def local_path(raw: str) -> str:
    if is_unc(raw):
        raise ValueError("Từ chối đường dẫn UNC hoặc thiết bị.")
    if os.name == "nt":
        if raw.startswith("/mnt/"):
            mounted = MOUNT.fullmatch(raw)
            if mounted:
                rest = (mounted[2] or "").replace("/", "\\")
                return f"{mounted[1].upper()}:\\{rest}"
    elif re.fullmatch(r"[a-zA-Z]:[\\/].*", raw):
        return to_wsl(raw)
    return raw


def vault_path(path: Path) -> Path | PureWindowsPath:
    """Represent a WSL drive mount as the Windows path seen by Obsidian."""
    mounted = MOUNT.fullmatch(path.as_posix())
    if mounted:
        return PureWindowsPath(mounted[1].upper() + ":/", mounted[2] or "")
    return path


def file_uri(path: Path) -> str:
    if os.name == "nt":
        return Path(vault_path(path)).resolve().as_uri()
    return vault_path(Path(local_path(str(path))).resolve()).as_uri()


def harness_root() -> Path:
    folder = Path(__file__).resolve().parent
    root = folder.parent
    if root.name != ".harness" or folder.name != "scripts":
        raise RuntimeError("paper_paths.py phải nằm trong .harness/scripts/")
    return root


def drive_conflicts(folder: Path) -> list[Path]:
    """Liệt kê đệ quy các tệp và thư mục có hậu tố bản sao Drive."""
    def on_error(error: OSError) -> None:
        raise RuntimeError(f"Không thể kiểm tra xung đột Drive: {error}") from error

    seen = set()
    copies = []
    for directory, folders, files in os.walk(folder, followlinks=True, onerror=on_error):
        if os.name == "nt":
            key = os.path.normcase(os.path.realpath(directory))
        else:
            try:  # boundary: io
                info = os.stat(directory)
            except OSError as error:
                on_error(error)
            key = (info.st_dev, info.st_ino)
        if key in seen:
            folders.clear()
            continue
        seen.add(key)
        copies.extend(Path(directory) / name for name in folders + files if DRIVE_COPY.search(name))
    return sorted(copies)


def check_drive(path: Path) -> None:
    """Dừng ghi nếu đích hoặc một mục cùng thư mục có hậu tố bản sao Drive."""
    if DRIVE_COPY.search(path.name) or any(DRIVE_COPY.search(p.name) for p in path.parent.iterdir()):
        raise FileExistsError("Drive có bản sao. Hãy xử lý xung đột trước khi ghi.")


def write_atomic(path: Path, raw: bytes, *, check: Callable[[Path], None] = check_drive) -> None:
    """Ghi UTF-8 với LF, bỏ BOM. Kiểm tra trước khi tạo tệp tạm và ngay trước khi thay đích."""
    check(path)
    raw = raw.removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:  # boundary: io
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        check(path)
        os.replace(tmp_name, path)
    except BaseException:
        with suppress(OSError):
            Path(tmp_name).unlink(missing_ok=True)
        raise
