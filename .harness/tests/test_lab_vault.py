# Nguồn academic/tests/test_lab_vault.py · 2026-12-19
"""Lab vault: init, result discovery and the Stop hook that blocks a turn ending without HTML."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from lab_fixture import temporary_project
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lab_check.py"
SAMPLE = ROOT / "templates/report-sample"
sys.path.insert(0, str(ROOT / "scripts"))

from lab_check import LabError, check_all, init_vault  # noqa: E402


def run_hook(lab: Path, stop_hook_active: bool) -> subprocess.CompletedProcess:
    payload = json.dumps({"hook_event_name": "Stop", "stop_hook_active": stop_hook_active})
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "hook", str(lab)],
        input=payload, capture_output=True, text=True, encoding="utf-8",
    )


class VaultTests(unittest.TestCase):
    def setUp(self):
        self.project = temporary_project(self) / "study"
        self.project.mkdir()

    def test_init_creates_tree(self):
        lab = init_vault(self.project)
        self.assertEqual(lab, self.project / "lab")
        for folder in ("decisions", "gates", "notes/codex", "notes/agy", "reports", "learning"):
            self.assertTrue((lab / folder).is_dir(), folder)
        self.assertTrue((lab / "HANDOFF.md").is_file())
        config = json.loads((lab / "lab.json").read_text(encoding="utf-8"))
        self.assertEqual(config, {"result_roots": ["gates", "reports"], "code_roots": [], "exempt": []})

    def test_init_with_results_folder(self):
        lab = init_vault(self.project, results="../code/results")
        config = json.loads((lab / "lab.json").read_text(encoding="utf-8"))
        self.assertEqual(config["result_roots"], ["gates", "reports", "../code/results"])

    def test_init_refuses_unignored_project(self):
        with patch("lab_gates.git_repo_of", return_value=self.project.parent), \
                patch("lab_gates.is_git_ignored", return_value=False), self.assertRaisesRegex(LabError, r"\.gitignore"):
            init_vault(self.project)
        self.assertFalse((self.project / "lab").exists())

    def test_init_refuses_existing(self):
        (self.project / "lab").mkdir()
        with self.assertRaises(LabError):
            init_vault(self.project)

    def test_check_all_flags_result_without_html(self):
        lab = init_vault(self.project)
        (lab / "reports/r1").mkdir()
        shutil.copytree(SAMPLE, lab / "reports/good")
        found = {name: {f.code for f in findings} for name, findings in check_all(lab).items()}
        self.assertEqual(found, {"reports/r1": {"HTML001"}, "reports/good": set()})

    def test_exempt_is_skipped(self):
        lab = init_vault(self.project)
        (lab / "reports/old").mkdir()
        (lab / "lab.json").write_text(json.dumps({"result_roots": ["reports"], "exempt": ["reports/old"]}), encoding="utf-8")
        self.assertEqual(check_all(lab), {})

    def test_missing_root_is_error(self):
        lab = init_vault(self.project, results="../code/results")
        self.assertEqual([f.code for f in check_all(lab)["lab.json"]], ["LAB001"])

    def test_hook_blocks_first_time(self):
        lab = init_vault(self.project)
        (lab / "reports/r1").mkdir()
        result = run_hook(lab, stop_hook_active=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("HTML001", result.stderr)

    def test_hook_warns_second_time(self):
        lab = init_vault(self.project)
        (lab / "reports/r1").mkdir()
        result = run_hook(lab, stop_hook_active=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("HTML001", json.loads(result.stdout)["systemMessage"])

    def test_hook_corrupt_config_blocks(self):
        lab = init_vault(self.project)
        (lab / "lab.json").write_text("{", encoding="utf-8")
        result = run_hook(lab, stop_hook_active=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("LAB001", result.stderr)

    def test_hook_no_results_silent(self):
        lab = init_vault(self.project)
        result = run_hook(lab, stop_hook_active=False)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_check_command_exit_codes(self):
        lab = init_vault(self.project)
        command = [sys.executable, "-B", str(SCRIPT), "check", str(lab)]
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 0)
        (lab / "reports/r1").mkdir()
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
