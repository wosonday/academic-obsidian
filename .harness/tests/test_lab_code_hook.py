# Nguồn academic/tests/test_lab_code_hook.py · 2026-12-19
"""try/except limits are enforced by check and the Stop hook, not only when someone remembers to run them."""

import json
from pathlib import Path
import subprocess
import sys
from lab_fixture import temporary_project
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lab_check.py"
sys.path.insert(0, str(ROOT / "scripts"))

from lab_check import check_all, init_vault, lint_code  # noqa: E402

BAD = "def load(x):\n    try:\n        return int(x)\n    except ValueError:\n        return 0\n"


class CodeRootTests(unittest.TestCase):
    def setUp(self):
        self.project = temporary_project(self) / "study"
        (self.project / "code/src").mkdir(parents=True)
        self.lab = init_vault(self.project, code="../code")

    def codes(self) -> dict[str, list[str]]:
        return {name: [f.code for f in found] for name, found in check_all(self.lab).items() if found}

    def test_init_records_code_root(self):
        config = json.loads((self.lab / "lab.json").read_text(encoding="utf-8"))
        self.assertEqual(config["code_roots"], ["../code"])

    def test_check_flags_unmarked_try(self):
        (self.project / "code/src/a.py").write_text(BAD, encoding="utf-8")
        self.assertEqual(self.codes(), {"../code/src/a.py:2": ["CODE001"]})

    def test_missing_code_root_is_error(self):
        config = {"result_roots": ["gates"], "code_roots": ["../nowhere"]}
        (self.lab / "lab.json").write_text(json.dumps(config), encoding="utf-8")
        self.assertEqual(self.codes(), {"lab.json": ["LAB001"]})

    def test_hook_blocks_on_unmarked_try(self):
        (self.project / "code/src/a.py").write_text(BAD, encoding="utf-8")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "hook", str(self.lab)],
            input="{}", capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("CODE001", result.stderr)

    def test_harness_scripts_follow_their_own_rule(self):
        errors = [(file, line, f.code) for file, line, f in lint_code(ROOT / "scripts") if not f.warning]
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
