"""Kiểm thử CLI thống nhất `paper` và đồng bộ CLAUDE.md/AGENTS.md."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

import paper
import paper_paths
import paper_sync
import paper_ws


class CliTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.harness = self.root / ".harness"
        self.harness.mkdir()
        self.enterContext(patch.object(paper_paths, "harness_root", return_value=self.harness))

    def run_cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = paper.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_new_syncs_agents_and_home_lists_paper(self):
        code, _, err = self.run_cli("new", "bai-mau", "--title", "Bài thử", "--collection", "TEST0001")
        self.assertEqual(code, 0, err)
        ws = self.root / "workspace" / "bai-mau"
        for name in ("CLAUDE.md", "AGENTS.md"):
            content = (ws / name).read_text(encoding="utf-8")
            self.assertTrue(content.startswith(paper_sync.WS_HEADER))
            self.assertIn("bai-mau", content)
        home = (self.root / "HOME.md").read_text(encoding="utf-8")
        self.assertIn("Bài thử", home)
        self.assertIn("TEST0001", home)

    def test_sync_preserves_handwritten_file_without_force(self):
        ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử", "TEST0001")
        target = ws / "CLAUDE.md"
        paper_paths.write_atomic(target, b"# Ghi chu tay\n")
        written = paper_sync.sync_workspace(ws)
        self.assertEqual(written, [ws / "AGENTS.md"])
        self.assertEqual(target.read_text(encoding="utf-8"), "# Ghi chu tay\n")
        written_force = paper_sync.sync_workspace(ws, force=True)
        self.assertEqual(written_force, [ws / "CLAUDE.md", ws / "AGENTS.md"])
        self.assertTrue(target.read_text(encoding="utf-8").startswith(paper_sync.WS_HEADER))

    def test_sync_root_writes_root_files(self):
        code, _, err = self.run_cli("sync", "--root")
        self.assertEqual(code, 0, err)
        for name in ("CLAUDE.md", "AGENTS.md"):
            text = (self.root / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith(paper_sync.ROOT_HEADER))
            self.assertIn("HOME.md", text)

    def test_status_is_read_only(self):
        ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử", "TEST0001")
        before = {p: p.read_bytes() for p in ws.rglob("*") if p.is_file()}
        code, out, err = self.run_cli("status", "bai-mau")
        self.assertEqual(code, 0, err)
        self.assertIn("[bai-mau]", out)
        self.assertIn("TEST0001", out)
        after = {p: p.read_bytes() for p in ws.rglob("*") if p.is_file()}
        self.assertEqual(before, after)

    def test_nb_sync_dry_run_and_blocked_exit_code(self):
        ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử", "TEST0001")
        with patch("paper_zotero.list_items", return_value=[]):
            code, out, err = self.run_cli("nb", "sync", "bai-mau")
            self.assertEqual(code, 0, err)
            self.assertIn("Chạy thử", out)
        page = ws / "WORKSPACE.md"
        paper_paths.write_atomic(page, page.read_bytes().replace(b"lane: unpublished", b"lane: bad"))
        with patch("paper_zotero.list_items", return_value=[]):
            code, _, err = self.run_cli("nb", "sync", "bai-mau")
            self.assertEqual(code, 1)
            self.assertIn("lane", err)

    def test_gate_wraps_lab_check(self):
        ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử", "TEST0001")
        code, out, _ = self.run_cli("gate", "check", "bai-mau")
        self.assertEqual(code, 0, out)
        self.assertIn("0 errors", out)
        self.assertTrue((ws / "lab" / "lab.json").is_file())

    def test_sync_all_with_projects_updates_project_checker(self):
        import paper_project
        ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử", "TEST0001")
        project = self.root / "ext-proj"
        project.mkdir()
        with patch.object(paper_paths, "harness_root", return_value=ROOT):
            paper_project.init_project(ws, project)
            checker = project / "scripts" / "check_project.py"
            checker.write_text(paper_project.SCRIPT_HEADER + "\n# old\n", encoding="utf-8")
            with patch.object(paper_ws.paper_paths, "harness_root", return_value=self.harness):
                pass
        code, out, err = self.run_cli("sync", "--all", "--projects")
        self.assertEqual(code, 0, err)
        self.assertIn("check_project.py", out)
        self.assertIn("def check_results", checker.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
