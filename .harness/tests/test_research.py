"""Kiểm thử vai `lit-researcher` (`paper_research.py`) đóng mặc định và hạn mức ngày."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

import paper
import paper_paths
import paper_research
import paper_ws


def _cp(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess(args=["gemini-api"], returncode=code, stdout=stdout, stderr=stderr)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.harness = self.root / ".harness"
        self.harness.mkdir()
        self.enterContext(patch.object(paper_paths, "harness_root", return_value=self.harness))
        self.ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử nghiên cứu", "TEST0001")

    def run_cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = paper.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_load_research_models_from_readme(self):
        scout_model, ask_model = paper_research.load_research_models()
        self.assertTrue(scout_model.startswith("deep" + "-research-"))
        self.assertTrue(ask_model)
        self.assertNotEqual(scout_model, ask_model)

    def test_validate_public_query_blocks_private_inputs(self):
        ext_proj = self.root / "my-secret-project"
        ext_proj.mkdir()
        paper_ws.update_meta(self.ws, {"project_root": str(ext_proj)})
        meta = paper_ws.load(self.ws)
        bad_queries = [
            "",
            "x" * (paper_research.MAX_QUERY_LEN + 1),
            "check @notes.md for trends",
            "read @- please",
            "compare with D:\\data\\obs.csv",
            "check /mnt/d/study/file.csv",
            "path ../secret.txt",
            "summarize draft/v1.md",
            "review lab/gates/G1",
            "check results/run1/metrics.csv",
            "read literature/papers/a.md",
            "this is unpublished data",
            "restricted dataset details",
            "load .env key",
            f"analyze {ext_proj}",
            "line1\nline2",
        ]
        for query in bad_queries:
            with self.subTest(query=query[:40]):
                with self.assertRaises(paper_research.ResearchError):
                    paper_research.validate_public_query(query, ws_meta=meta)
        ok = paper_research.validate_public_query(
            "hydrological impacts of stratospheric aerosol injection in tropical basins", ws_meta=meta
        )
        self.assertIn("hydrological", ok)

    def test_scout_dry_run_makes_no_call_and_no_ledger(self):
        called = []
        result = paper_research.scout(
            self.ws, "sai-tropics", "stratospheric aerosol injection tropical monsoon",
            angle="streamflow extremes", apply=False, today="2027-01-01",
            run=lambda args: called.append(args) or _cp(),
        )
        self.assertEqual(result["mode"], "dry-run")
        self.assertEqual(called, [])
        self.assertFalse((self.ws / "lab" / "gemini-usage.md").exists())

    def test_scout_apply_reserves_ledger_and_enforces_cap(self):
        calls = []

        def fake_run(args):
            ledger = (self.ws / "lab" / "gemini-usage.md").read_text(encoding="utf-8")
            self.assertIn("| pending |", ledger)
            calls.append(args)
            return _cp(0, stdout=json.dumps({"id": "v1_abc123"}))

        res = paper_research.scout(
            self.ws, "sai-tropics", "bias correction daily precipitation GCM",
            apply=True, cap=2, today="2027-01-01", run=fake_run,
        )
        self.assertEqual(res["id"], "v1_abc123")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("-i", calls[0])
        self.assertNotIn("--input", calls[0])
        self.assertNotIn("--body", calls[0])
        with self.assertRaises(paper_research.ResearchError):
            paper_research.scout(
                self.ws, "sai-fail", "climate model evaluation metrics",
                apply=True, cap=2, today="2027-01-01", run=lambda args: _cp(1, stderr="boom"),
            )
        ledger_text = (self.ws / "lab" / "gemini-usage.md").read_text(encoding="utf-8")
        self.assertIn("| ok |", ledger_text)
        self.assertIn("| failed |", ledger_text)
        self.assertEqual(paper_research.usage_count_today(self.ws, "scout", "2027-01-01"), 2)
        with self.assertRaises(paper_research.ResearchError):
            paper_research.scout(
                self.ws, "sai-blocked", "another public query",
                apply=True, cap=2, today="2027-01-01", run=fake_run,
            )

    def test_collect_handles_running_failed_and_completed(self):
        paper_research.scout(
            self.ws, "sai-tropics", "tropical monsoon drought indices",
            apply=True, today="2027-01-01", run=lambda args: _cp(0, stdout='{"id":"v1_run99"}'),
        )
        code, msg = paper_research.collect(
            self.ws, "sai-tropics", today="2027-01-01",
            run=lambda args: _cp(0, stdout=json.dumps({"status": "in_progress"})),
        )
        self.assertEqual(code, 4)
        self.assertIn("in_progress", msg)
        with self.assertRaises(paper_research.ResearchError):
            paper_research.collect(
                self.ws, "sai-tropics", today="2027-01-01",
                run=lambda args: _cp(0, stdout=json.dumps({"status": "failed"})),
            )
        payload = {
            "status": "completed",
            "steps": [
                {"type": "thought", "text": "internal thought ignored"},
                {"type": "model_output", "text": "- Paper A (2024) DOI: 10.1000/test"},
            ],
        }
        code, out_path = paper_research.collect(
            self.ws, "sai-tropics", today="2027-01-01",
            run=lambda args: _cp(0, stdout=json.dumps(payload)),
        )
        self.assertEqual(code, 0)
        text = Path(out_path).read_text(encoding="utf-8")
        self.assertIn("v1_run99", text)
        self.assertIn("Không tự nạp Zotero hay NotebookLM", text)
        self.assertIn("Paper A (2024)", text)
        self.assertNotIn("internal thought ignored", text)

    def test_ask_dry_run_and_apply(self):
        preview = paper_research.ask(self.ws, "What is Kling-Gupta efficiency?", apply=False, today="2027-01-01")
        self.assertEqual(preview["mode"], "dry-run")
        self.assertFalse((self.ws / "lab" / "gemini-usage.md").exists())
        res = paper_research.ask(
            self.ws, "What is Kling-Gupta efficiency?", apply=True, today="2027-01-01",
            run=lambda args: _cp(0, stdout="KGE decomposes correlation, bias, and variability."),
        )
        self.assertEqual(res["mode"], "applied")
        self.assertIn("KGE decomposes", res["answer"])
        self.assertEqual(paper_research.usage_count_today(self.ws, "ask", "2027-01-01"), 1)

    def test_drive_conflict_refused(self):
        (self.ws / "lab" / "gemini-usage (1).md").write_text("conflict\n", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            paper_research.ask(
                self.ws, "What is NSE in hydrology?", apply=True, today="2027-01-01",
                run=lambda args: _cp(0, stdout="ok"),
            )

    def test_cli_research_end_to_end(self):
        code, out, err = self.run_cli(
            "research", "scout", "bai-mau", "kge-review", "--query", "Kling-Gupta efficiency hydrology review"
        )
        self.assertEqual(code, 0, err)
        self.assertIn("Chạy thử", out)
        code, out, err = self.run_cli("research", "usage", "bai-mau")
        self.assertEqual(code, 0, err)
        self.assertIn("scout: 0/5", out)
        code, _, err = self.run_cli(
            "research", "ask", "bai-mau", "--question", "summarize draft/v1.md"
        )
        self.assertEqual(code, 1)
        self.assertIn("draft/", err)


if __name__ == "__main__":
    unittest.main()
