"""Kiểm thử quản lý lộ trình WORKFLOW.md, biên bản 4 chặng và nhật ký phiên."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

import paper
import paper_paths
import paper_project
import paper_sync
import paper_workflow
import paper_ws


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.harness = self.root / ".harness"
        self.harness.mkdir()
        self.enterContext(patch.object(paper_paths, "harness_root", return_value=self.harness))
        self.ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài thử workflow", "TEST0001")

    def run_cli(self, *args):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = paper.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def _prepare_passing_g2(self):
        gate = self.ws / "lab" / "gates" / "G2"
        gate.mkdir(parents=True)
        shutil.copyfile(ROOT / "templates" / "gates" / "G2" / "gate.json", gate / "gate.json")
        shutil.copyfile(ROOT / "templates" / "gates" / "G2" / "brief.md", gate / "brief.md")
        qa = {
            "checks": [
                {"name": name, "status": "pass", "note": "ok"}
                for name in ("missing", "sentinels", "units", "calendar", "ranges", "duplicates", "leakage")
            ]
        }
        paper_paths.write_atomic(gate / "qa.json", (json.dumps(qa) + "\n").encode("utf-8"))
        sample_html = (
            "<!doctype html><html lang='vi'><body>"
            "<section id='question'>q</section>"
            "<section id='reading'><figure><svg width='10' height='10'><rect width='8' height='8'/></svg><figcaption>c</figcaption></figure></section>"
            "<section id='certainty'>c</section><section id='disagreement'>d</section>"
            "<section id='literature'>l</section><section id='concepts'>x</section>"
            "<section id='pi-questions'>p</section></body></html>\n"
        )
        paper_paths.write_atomic(gate / "report.html", sample_html.encode("utf-8"))
        manifest = {"files": {}, "report_inputs": {}}
        paper_paths.write_atomic(gate / "manifest.json", (json.dumps(manifest) + "\n").encode("utf-8"))

    def test_presets_and_init_roundtrip(self):
        presets = paper_workflow.list_presets()
        self.assertEqual(set(presets), {"modeling-hydro-climate", "empirical-analysis", "systematic-review"})
        for name in presets:
            target = paper_workflow.init_workflow(self.ws, name, force=True, today="2027-01-01")
            text = target.read_text(encoding="utf-8")
            self.assertIn("```mermaid", text)
            self.assertIn("flowchart TD", text)
            self.assertIn("## Lịch sử điều chỉnh", text)
            wf = paper_workflow.load_workflow(self.ws)
            self.assertEqual(wf.preset, name)
            self.assertEqual(len(wf.steps), len(presets[name]["steps"]))
        with self.assertRaises(ValueError):
            paper_workflow.init_workflow(self.ws, "empirical-analysis", force=False)

    def test_set_state_machine_and_dependencies(self):
        paper_workflow.init_workflow(self.ws, "empirical-analysis", today="2027-01-01")
        stage_before = paper_ws.load(self.ws)["stage"]
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "lit-baseline", "coding")
        paper_workflow.set_step(self.ws, "problem-design", "discussing")
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "problem-design", "skipped")
        paper_workflow.set_step(self.ws, "problem-design", "skipped", note="Đã duyệt riêng ngoài bước này.")
        step = paper_workflow.set_step(self.ws, "lit-baseline", "coding")
        self.assertEqual(step.status, "coding")
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "lit-baseline", "approved", note="ok")
        done = paper_workflow.set_step(
            self.ws, "lit-baseline", "approved", approved_by="PI", note="Chốt chuẩn đối chiếu", today="2027-01-02"
        )
        self.assertEqual(done.status, "approved")
        self.assertIn("PI duyệt (2027-01-02)", done.note)
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "lit-baseline", "discussing")
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "data-qa", "superseded")
        self.assertEqual(paper_ws.load(self.ws)["stage"], stage_before)

    def test_set_approved_checks_linked_gate(self):
        paper_workflow.init_workflow(self.ws, "empirical-analysis", today="2027-01-01")
        paper_workflow.set_step(self.ws, "problem-design", "skipped", note="Đủ điều kiện thử.")
        paper_workflow.set_step(self.ws, "lit-baseline", "skipped", note="Đủ điều kiện thử.")
        with self.assertRaises(ValueError):
            paper_workflow.set_step(self.ws, "data-qa", "approved", approved_by="PI", note="Chưa có G2.")
        self._prepare_passing_g2()
        done = paper_workflow.set_step(
            self.ws, "data-qa", "approved", approved_by="PI", note="G2 đạt QA.", today="2027-01-03"
        )
        self.assertEqual(done.status, "approved")

    def test_revise_immutability_supersede_and_cycle_rejection(self):
        paper_workflow.init_workflow(self.ws, "systematic-review", today="2027-01-01")
        paper_workflow.set_step(
            self.ws, "scope-protocol", "skipped", note="Tạm qua để duyệt bước sau."
        )
        paper_workflow.set_step(self.ws, "search-screening", "skipped", note="Tạm qua.")
        paper_workflow.set_step(
            self.ws, "evidence-extraction", "approved", approved_by="PI", note="Xong lần 1.", today="2027-01-02"
        )
        with self.assertRaises(ValueError):
            paper_workflow.revise_workflow(
                self.ws, "", approved_by="PI", add=[{"id": "extra", "title": "Thêm bước"}]
            )
        with self.assertRaises(ValueError):
            paper_workflow.revise_workflow(
                self.ws, "Thử sửa bước đã chốt", approved_by="PI",
                update=[{"id": "evidence-extraction", "title": "Đổi tên"}],
            )
        with self.assertRaises(ValueError):
            paper_workflow.revise_workflow(
                self.ws, "Thử xóa bước đã chốt", approved_by="PI", remove=["evidence-extraction"]
            )
        with self.assertRaises(ValueError):
            paper_workflow.revise_workflow(
                self.ws, "Tạo chu trình", approved_by="PI",
                update=[{"id": "synthesis-critique", "depends_on": ["final-report-package"]}],
            )
        wf = paper_workflow.revise_workflow(
            self.ws, "Đổi tiêu chí trích xuất", approved_by="PI",
            supersede=("evidence-extraction", {"id": "evidence-extraction-v2", "title": "Trích xuất v2"}),
            add=[{"id": "extra-check", "title": "Kiểm chéo bổ sung", "depends_on": ["evidence-extraction-v2"]}],
            today="2027-01-04",
        )
        by_id = {s.id: s for s in wf.steps}
        self.assertEqual(by_id["evidence-extraction"].status, "superseded")
        self.assertIn("evidence-extraction-v2", by_id["synthesis-critique"].depends_on)
        self.assertNotIn("evidence-extraction", by_id["synthesis-critique"].depends_on)
        self.assertIn("extra-check", by_id)
        self.assertTrue(any("Đổi tiêu chí trích xuất" in line for line in wf.history))

    def test_step_note_and_session_cap(self):
        paper_workflow.init_workflow(self.ws, "empirical-analysis", today="2027-01-01")
        note = paper_workflow.ensure_step_note(self.ws, "data-qa")
        self.assertTrue(note.is_file())
        content = note.read_text(encoding="utf-8")
        self.assertIn("## 1. Thiết kế bước", content)
        self.assertIn("## 3. Ý nghĩa khoa học", content)
        paper_paths.write_atomic(note, (content + "\nGhi chú riêng của PI\n").encode("utf-8"))
        paper_workflow.ensure_step_note(self.ws, "data-qa")
        self.assertIn("Ghi chú riêng của PI", note.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            paper_workflow.record_session(self.ws, step_id="khong-ton-tai", covered="x", next_step="y")
        for idx in range(paper_workflow.MAX_SESSIONS + 3):
            target = paper_workflow.record_session(
                self.ws, step_id="data-qa", covered=f"Phiên {idx}", next_step="Tiếp tục", today=f"2027-01-{idx + 1:02d}"
            )
        text = target.read_text(encoding="utf-8")
        self.assertEqual(text.count("\n## "), paper_workflow.MAX_SESSIONS)
        self.assertIn(f"Phiên {paper_workflow.MAX_SESSIONS + 2}", text)
        self.assertNotIn("Phiên 0\n", text)

    def test_sync_and_project_show_workflow_step(self):
        paper_sync.sync_workspace(self.ws)
        self.assertIn("(chưa khởi tạo WORKFLOW.md)", (self.ws / "CLAUDE.md").read_text(encoding="utf-8"))
        paper_workflow.init_workflow(self.ws, "empirical-analysis", today="2027-01-01")
        paper_sync.sync_workspace(self.ws)
        self.assertIn("problem-design (pending)", (self.ws / "CLAUDE.md").read_text(encoding="utf-8"))
        project = self.root / "ext-proj"
        project.mkdir()
        with patch.object(paper_paths, "harness_root", return_value=ROOT):
            paper_project.init_project(self.ws, project)
        self.assertIn("problem-design (pending)", (project / "AGENTS.md").read_text(encoding="utf-8"))

    def test_drive_conflict_refused_on_workflow_write(self):
        paper_workflow.init_workflow(self.ws, "empirical-analysis", today="2027-01-01")
        (self.ws / "WORKFLOW (1).md").write_text("conflict\n", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            paper_workflow.set_step(self.ws, "problem-design", "discussing")

    def test_cli_workflow_and_session(self):
        code, out, err = self.run_cli("workflow", "presets")
        self.assertEqual(code, 0, err)
        self.assertIn("modeling-hydro-climate", out)
        code, _, err = self.run_cli("workflow", "init", "bai-mau", "--preset", "empirical-analysis")
        self.assertEqual(code, 0, err)
        code, out, err = self.run_cli("workflow", "show", "bai-mau")
        self.assertEqual(code, 0, err)
        self.assertIn("problem-design", out)
        code, out, err = self.run_cli("workflow", "step", "bai-mau", "problem-design")
        self.assertEqual(code, 0, err)
        self.assertTrue(Path(out.strip()).is_file())
        code, out, err = self.run_cli(
            "workflow", "set", "bai-mau", "problem-design", "--status", "discussing", "--note", "Mở thảo luận"
        )
        self.assertEqual(code, 0, err)
        self.assertIn("discussing", out)
        code, out, err = self.run_cli(
            "session", "bai-mau", "--step", "problem-design",
            "--covered", "Chốt câu hỏi đầu", "--decisions", "Chờ duyệt G1", "--next", "Hoàn tất design.md",
        )
        self.assertEqual(code, 0, err)
        self.assertTrue(Path(out.strip()).is_file())


if __name__ == "__main__":
    unittest.main()
