"""Kiểm thử cầu nối Project (Cách 1), giai đoạn explore, selected_results và external_roots."""

import json
from pathlib import Path
import subprocess
import sys
import unittest

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

import lab_check
import lab_gates
import paper_paths
import paper_project
import paper_ws


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.project = self.root / "ext-project"
        self.project.mkdir()
        self.ws = paper_ws.new_workspace(self.root, "demo-2026", "Bài thử", "TEST0001")

    def test_explore_stage_and_selected_results_validation(self):
        paper_ws.update_meta(self.ws, {"stage": "explore"})
        self.assertEqual(paper_ws.check_workspace(self.ws), [])
        chosen = paper_project.select_results(self.ws, ["exp-001", "exp-002", "exp-001"])
        self.assertEqual(chosen, ["exp-001", "exp-002"])
        self.assertEqual(paper_ws.load(self.ws)["selected_results"], ["exp-001", "exp-002"])
        self.assertEqual(paper_ws.check_workspace(self.ws), [])
        page = self.ws / "WORKSPACE.md"
        bad = page.read_text(encoding="utf-8").replace('["exp-001", "exp-002"]', '["../bad"]')
        paper_paths.write_atomic(page, bad.encode("utf-8"))
        self.assertTrue(any(i.startswith("WS017 ") for i in paper_ws.check_workspace(self.ws)))

    def test_init_project_creates_bridge_and_keeps_lab_in_obsidian(self):
        written = paper_project.init_project(self.ws, self.project)
        self.assertIn(self.project / "docs" / "EXPERIMENTS.md", written)
        self.assertIn(self.project / "docs" / "DATA.md", written)
        self.assertIn(self.project / "AGENTS.md", written)
        self.assertIn(self.project / "CLAUDE.md", written)
        self.assertTrue((self.project / "results").is_dir())
        self.assertFalse((self.project / "lab").exists())
        meta = paper_ws.load(self.ws)
        self.assertEqual(paper_ws.lab_dir(self.ws, meta), self.ws / "lab")
        cfg = lab_gates.load_config(self.ws / "lab")
        self.assertIn(str(paper_paths.vault_path(self.project / "results")), cfg["external_roots"])
        self.assertIn(str(paper_paths.vault_path(self.project / "results")), cfg["result_roots"])

    def test_attach_preserves_handwritten_docs_and_agents(self):
        docs = self.project / "docs"
        docs.mkdir()
        exp_doc = docs / "EXPERIMENTS.md"
        exp_doc.write_text("# Ghi chu tay\n", encoding="utf-8")
        agents = self.project / "AGENTS.md"
        agents.write_text("# Luat rieng\n", encoding="utf-8")
        paper_project.attach_project(self.ws, self.project)
        self.assertEqual(exp_doc.read_text(encoding="utf-8"), "# Ghi chu tay\n")
        self.assertEqual(agents.read_text(encoding="utf-8"), "# Luat rieng\n")
        self.assertTrue((docs / "DATA.md").is_file())
        self.assertTrue((self.project / "CLAUDE.md").read_text(encoding="utf-8").startswith(paper_project.PROJECT_HEADER))

    def test_select_results_checks_existing_bundle(self):
        paper_project.init_project(self.ws, self.project)
        (self.project / "results" / "exp-01").mkdir()
        self.assertEqual(paper_project.select_results(self.ws, ["exp-01"]), ["exp-01"])
        with self.assertRaises(ValueError):
            paper_project.select_results(self.ws, ["missing-exp"])

    def test_external_root_allowed_for_g4_and_snapshot_unconfigured_blocked(self):
        paper_project.init_project(self.ws, self.project)
        bundle = self.project / "results" / "exp-01"
        bundle.mkdir()
        csv_file = bundle / "metrics.csv"
        csv_file.write_text("metric,val\nNSE,0.75\n", encoding="utf-8")
        outside = self.root / "unconfigured.csv"
        outside.write_text("metric,val\nNSE,0.75\n", encoding="utf-8")

        gate = self.ws / "lab" / "gates" / "G4"
        gate.mkdir(parents=True)
        (gate / "gate.json").write_text('{"gate":"G4"}\n', encoding="utf-8")
        (gate / "numbers.csv").write_text(
            f"manuscript_location,value,src,row,col\nSec 3,0.75,{csv_file},1,val\n", encoding="utf-8"
        )
        findings = lab_gates.check_manuscript_numbers(gate, self.ws)
        self.assertEqual(findings, [])

        (gate / "numbers.csv").write_text(
            f"manuscript_location,value,src,row,col\nSec 3,0.75,{outside},1,val\n", encoding="utf-8"
        )
        bad_findings = lab_gates.check_manuscript_numbers(gate, self.ws)
        self.assertEqual([f.code for f in bad_findings], ["G403"])

        (gate / "brief.md").write_text(f"## Inputs\n- {csv_file}\n", encoding="utf-8")
        dest = self.root / "snap-out"
        lab_gates.snapshot(self.ws / "lab", "G4", "codex", dest)
        self.assertTrue((dest / "inputs" / "external" / "results" / "exp-01" / "metrics.csv").is_file())

    def test_lab_check_supports_external_result_root(self):
        paper_project.init_project(self.ws, self.project)
        res = lab_check.check_all(self.ws / "lab")
        self.assertFalse(any(f.code == "LAB001" for flist in res.values() for f in flist))

    def test_init_project_syncs_check_script_smoke_test_and_gitignore(self):
        written = paper_project.init_project(self.ws, self.project)
        checker = self.project / "scripts" / "check_project.py"
        smoke = self.project / "tests" / "test_smoke.py"
        gitignore = self.project / ".gitignore"
        self.assertIn(checker, written)
        self.assertIn(smoke, written)
        self.assertIn(gitignore, written)
        self.assertTrue(checker.read_text(encoding="utf-8").startswith(paper_project.SCRIPT_HEADER))
        self.assertIn("results/", gitignore.read_text(encoding="utf-8").splitlines())
        res = subprocess.run([sys.executable, "-B", str(checker)], cwd=self.project, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_attach_keeps_existing_tests_and_handwritten_checker(self):
        tests_dir = self.project / "tests"
        tests_dir.mkdir()
        custom_test = tests_dir / "test_custom.py"
        custom_test.write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n", encoding="utf-8")
        scripts_dir = self.project / "scripts"
        scripts_dir.mkdir()
        checker = scripts_dir / "check_project.py"
        checker.write_text("# custom checker\n", encoding="utf-8")
        gitignore = self.project / ".gitignore"
        gitignore.write_text("*.tmp\n", encoding="utf-8")
        paper_project.attach_project(self.ws, self.project)
        self.assertFalse((tests_dir / "test_smoke.py").exists())
        self.assertEqual(checker.read_text(encoding="utf-8"), "# custom checker\n")
        gi_lines = gitignore.read_text(encoding="utf-8").splitlines()
        self.assertEqual(gi_lines, ["*.tmp", "results/"])

    def test_sync_and_check_project_end_to_end(self):
        paper_project.init_project(self.ws, self.project)
        checker = self.project / "scripts" / "check_project.py"
        checker.write_text(paper_project.SCRIPT_HEADER + "\n# stale\n", encoding="utf-8")
        refreshed = paper_project.sync_project(self.ws)
        self.assertIn(checker, refreshed)
        self.assertIn("def check_results", checker.read_text(encoding="utf-8"))
        self.assertEqual(paper_project.check_project(self.ws), 0)
        bad_bundle = self.project / "results" / "exp-bad"
        bad_bundle.mkdir()
        (bad_bundle / "manifest.json").write_text('{"exp_id": "exp-bad"}\n', encoding="utf-8")
        self.assertEqual(paper_project.check_project(self.ws), 1)


if __name__ == "__main__":
    unittest.main()
