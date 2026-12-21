"""Cô lập dự án thử trong cây ghi được, kể cả khi môi trường gắn .git ở gốc."""
from contextlib import suppress
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def init_test_repo(case, directory):
    """Chỉ khởi tạo Git bên trong thư mục tạm của kiểm thử."""
    if not shutil.which("git"):
        case.skipTest("Không có Git để kiểm tra kho tạm.")
    directory = directory.resolve()
    case.assertTrue(directory.is_relative_to(ROOT) and directory != ROOT)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    case.enterContext(patch.dict(os.environ, env, clear=True))

    def git(*args, check=True):
        return subprocess.run(["git", "-C", str(directory), *args], check=check, capture_output=True)

    git("init", "-q")
    case.assertTrue((directory / ".git").is_dir())
    return git


def can_symlink(*, directory):
    """Thử quyền tạo liên kết trên chính ổ đĩa chạy kiểm thử."""
    with TemporaryDirectory(dir=ROOT) as tmp:
        target = Path(tmp) / "target"
        if directory:
            target.mkdir()
        else:
            target.touch()
        link = Path(tmp) / "link"
        with suppress(OSError, NotImplementedError):
            link.symlink_to(target, target_is_directory=directory)
        return link.is_symlink() and link.exists()


def temporary_project(case):
    temp = TemporaryDirectory(dir=ROOT)
    case.addCleanup(temp.cleanup)
    # Các ca kiểm Git thật dùng kho tạm riêng trong test_git_policy.
    case.enterContext(patch("lab_gates.git_repo_of", return_value=None))
    return Path(temp.name).resolve()
