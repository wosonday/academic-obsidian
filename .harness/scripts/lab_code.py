# Nguồn academic/scripts/lab_code.py · 2026-12-19
"""Research code lint: try/except only at marked boundaries, never silent, never in tests."""

import ast
from pathlib import Path
import re

from lab_html import Finding, read_text


BOUNDARY = re.compile(r"^\s*try:\s*# boundary: (io|orchestration|process|ui)\s*$")

SKIPPED_FOLDERS = {".venv", "node_modules", "__pycache__", ".git"}

MAX_FUNCTION_LINES = 50


def is_test_file(relative: Path) -> bool:
    return relative.name.startswith("test_") or relative.name.endswith("_test.py") or "tests" in relative.parts[:-1]


def is_silent(handler: ast.ExceptHandler) -> bool:
    return all(
        isinstance(statement, (ast.Pass, ast.Continue))
        or (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and statement.value.value is ...)
        for statement in handler.body
    )


def lint_python_file(path: Path, relative: Path) -> list[tuple[int, Finding]]:
    source = read_text(path)
    try:  # boundary: io
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        return [(error.lineno or 1, Finding("CODE000", f"cannot parse: {error.msg}"))]
    lines = source.splitlines()
    findings: list[tuple[int, Finding]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno - node.lineno + 1 > MAX_FUNCTION_LINES:
            length = node.end_lineno - node.lineno + 1
            findings.append((node.lineno, Finding("CODE004", f"{node.name} is {length} lines long", warning=True)))
        if not isinstance(node, (ast.Try, ast.TryStar)) or not node.handlers:
            continue
        if is_test_file(relative):
            findings.append((node.lineno, Finding("CODE003", "try/except in a test; let the test fail instead")))
        elif not BOUNDARY.search(lines[node.lineno - 1]):
            findings.append((node.lineno, Finding("CODE001", "try without '# boundary: io|orchestration|process|ui'")))
        for handler in node.handlers:
            if handler.type is None:
                findings.append((handler.lineno, Finding("CODE002", "bare 'except:' hides every error")))
            elif is_silent(handler):
                findings.append((handler.lineno, Finding("CODE002", "except block swallows the error silently")))
    return findings


def lint_code(path: Path) -> list[tuple[str, int, Finding]]:
    """Lint one Python file, or every .py file under a folder; returns (file, line, finding)."""
    if not path.exists():
        return [(path.as_posix(), 1, Finding("CODE000", "path does not exist"))]
    base = path.parent if path.is_file() else path
    files = [path] if path.is_file() else sorted(path.rglob("*.py"))
    results = []
    for file in files:
        relative = file.relative_to(base)
        if SKIPPED_FOLDERS & set(relative.parts[:-1]):
            continue
        for line, finding in sorted(lint_python_file(file, path if path.is_file() else relative), key=lambda item: item[0]):
            results.append((relative.as_posix(), line, finding))
    return results
