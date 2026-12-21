"""Quét citekey trong bản thảo Markdown, giữ tệp và số dòng của từng lần trích."""

from dataclasses import dataclass
import os
from pathlib import Path
import re

import paper_front
import paper_paths
from sources_common import SourcesError

_FENCE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE = re.compile(r"(`+)[^\n]*?\1")
_COMMENT = re.compile(r"<!--.*?-->")
_WIKI = re.compile(r"\[\[(?:[^\]|#\n]*/)?@([A-Za-z0-9_.+-]+?)(?:\.md)?(?=[\]|#])[^\]\n]*\]\]")
# Bỏ `@` đứng sau chữ (kể cả chữ tiếng Việt), `\` hay `/` (email, URL, đường dẫn tới ghi chú).
_BARE = re.compile(r"(?<![\w\\/])@([A-Za-z0-9_.+-]+)")
_TAIL = ".+-"
_SKIP_DIRS = ("literature", "sources")


@dataclass(frozen=True)
class Cite:
    citekey: str
    path: Path
    line: int


def _blank(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def _masked_lines(text: str) -> list[str]:
    """Thay phần đầu tệp, khối rào và mã trong dòng bằng khoảng trắng, giữ số dòng."""
    lines = text.splitlines()
    body = paper_front.inspect_front(text)[1]
    fenced = False
    out = []
    for index, line in enumerate(lines):
        if index < body:
            out.append("")
        elif _FENCE.match(line):
            fenced = not fenced
            out.append("")
        else:
            masked = _INLINE_CODE.sub(lambda m: _blank(m.group()), line)
            out.append("" if fenced else _COMMENT.sub(lambda m: _blank(m.group()), masked))
    return out


def scan_text(text: str) -> list[tuple[str, int]]:
    """Citekey theo thứ tự xuất hiện, kèm số dòng tính từ 1."""
    found: list[tuple[str, int]] = []
    for number, line in enumerate(_masked_lines(text), 1):
        hits = [(m.start(), m.group(1).rstrip(_TAIL)) for m in _WIKI.finditer(line)]
        line = _WIKI.sub(lambda m: _blank(m.group()), line)
        hits += [(m.start(), m.group(1).rstrip(_TAIL)) for m in _BARE.finditer(line)]
        found += [(key, number) for _, key in sorted(hits) if key]
    return found


def _allowed_roots(ws: Path, meta: dict) -> list[Path]:
    roots = [ws]
    project = meta.get("project_root")
    if isinstance(project, str) and project.strip():
        root = Path(paper_paths.local_path(project))
        if not root.is_absolute():
            raise SourcesError(f"project_root phải là đường dẫn tuyệt đối: {project}")
        roots.append(root)
    return roots


def _inside_any(path: Path, roots: list[Path]) -> Path:
    resolved = Path(os.path.realpath(path))
    if any(resolved.is_relative_to(Path(os.path.realpath(root))) for root in roots):
        return resolved
    raise SourcesError(f"manuscript_path nằm ngoài workspace và project_root: {path}")


def _markdown_under(folder: Path, ws: Path) -> list[Path]:
    skipped = [Path(ws / name).resolve() for name in _SKIP_DIRS]
    return [path for path in sorted(folder.rglob("*.md"))
            if not any(path.resolve().is_relative_to(skip) for skip in skipped)]


def _targets(ws: Path, meta: dict) -> list[Path]:
    targets = _markdown_under(ws / "draft", ws) if (ws / "draft").is_dir() else []
    raw = meta.get("manuscript_path")
    if isinstance(raw, str) and raw.strip():
        given = Path(paper_paths.local_path(raw))
        path = _inside_any(given if given.is_absolute() else ws / given, _allowed_roots(ws, meta))
        if path.is_dir():
            targets += _markdown_under(path, ws)
        elif path.suffix.lower() == ".md" and path.is_file():
            targets.append(path)
    roots = _allowed_roots(ws, meta)
    skipped = [Path(os.path.realpath(ws / name)) for name in _SKIP_DIRS]
    for path in targets:
        resolved = _inside_any(path, roots)
        if any(resolved.is_relative_to(skip) for skip in skipped):
            raise SourcesError(f"Bản thảo không được nằm trong literature/ hay sources/: {path}")
    unique: dict[Path, Path] = {}
    for path in targets:
        unique.setdefault(path.resolve(), path)
    return sorted(unique.values())


def scan_files(ws: Path, meta: dict) -> list[Cite]:
    """Quét `draft/**/*.md` và `manuscript_path`; bỏ `literature/`, `sources/` và tệp trùng."""
    cites: list[Cite] = []
    for path in _targets(ws, meta):
        try:  # boundary: io
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            raise SourcesError(f"Không đọc được bản thảo {path}: {error}") from error
        cites += [Cite(key, path, line) for key, line in scan_text(text)]
    return cites
