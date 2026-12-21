# Nguồn academic/tests/test_lab_code.py · 2026-12-19
"""Research code lint: try/except only at named boundaries, never silent, never in tests."""

from pathlib import Path
import sys
from lab_fixture import temporary_project
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lab_check import lint_code  # noqa: E402

MARKED = "def load(p):\n    try:  # boundary: io\n        return open(p).read()\n    except OSError:\n        return None\n"


class CodeLintTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)

    def codes(self, source: str, name: str = "analysis.py") -> list[str]:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf-8")
        return [finding.code for _, _, finding in lint_code(self.root)]

    def test_unmarked_try_flagged(self):
        self.assertEqual(self.codes(MARKED.replace("  # boundary: io", "")), ["CODE001"])

    def test_marked_boundary_passes(self):
        for name in ("io", "orchestration", "process", "ui"):
            with self.subTest(name=name):
                self.assertEqual(self.codes(MARKED.replace("boundary: io", f"boundary: {name}")), [])

    def test_unknown_boundary_name_flagged(self):
        self.assertEqual(self.codes(MARKED.replace("boundary: io", "boundary: math")), ["CODE001"])

    def test_bare_except_flagged(self):
        self.assertEqual(self.codes(MARKED.replace("except OSError:", "except:")), ["CODE002"])

    def test_silent_handler_flagged_even_with_marker(self):
        for body in ("pass", "...", "continue"):
            with self.subTest(body=body):
                source = MARKED.replace("return None", body)
                if body == "continue":
                    source = "def load(ps):\n    for p in ps:\n" + "".join("    " + line + "\n" for line in source.splitlines()[1:])
                self.assertEqual(self.codes(source), ["CODE002"])

    def test_try_in_test_file_flagged(self):
        for name in ("test_model.py", "model_test.py", "tests/helpers.py"):
            with self.subTest(name=name):
                self.assertIn("CODE003", self.codes(MARKED, name=name))
                (self.root / name).unlink()

    def test_try_finally_allowed(self):
        source = "def run(f):\n    try:\n        return f.read()\n    finally:\n        f.close()\n"
        self.assertEqual(self.codes(source), [])

    def test_long_function_warns(self):
        source = "def long():\n" + "    x = 1\n" * 51
        findings = [finding for _, _, finding in lint_code(self.write(source))]
        self.assertEqual([(f.code, f.warning) for f in findings], [("CODE004", True)])

    def test_syntax_error_reported(self):
        self.assertEqual(self.codes("def broken(:\n"), ["CODE000"])

    def test_skips_virtualenv(self):
        self.assertEqual(self.codes(MARKED.replace("  # boundary: io", ""), name=".venv/lib/x.py"), [])

    def test_reports_file_and_line(self):
        self.codes(MARKED.replace("  # boundary: io", ""))
        self.assertEqual([(name, line) for name, line, _ in lint_code(self.root)], [("analysis.py", 2)])

    def test_lab_check_passes_own_rules(self):
        errors = [item for item in lint_code(ROOT / "scripts/lab_check.py") if not item[2].warning]
        self.assertEqual(errors, [])

    def write(self, source: str) -> Path:
        path = self.root / "analysis.py"
        path.write_text(source, encoding="utf-8")
        return path


if __name__ == "__main__":
    unittest.main()
