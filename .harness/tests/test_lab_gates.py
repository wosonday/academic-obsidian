# Nguồn academic/tests/test_lab_gates.py · 2026-12-19
"""Gates: machine checks per gate, blind release of independent readings, and per-researcher snapshots."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from lab_fixture import temporary_project
import unicodedata
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lab_check.py"
SAMPLE = ROOT / "templates/report-sample"
TEMPLATES = ROOT / "templates/gates"
sys.path.insert(0, str(ROOT / "scripts"))

from lab_check import Finding, LabError, check_gate, gate_passed, init_vault, release, snapshot  # noqa: E402

DESIGN_HEADINGS = (
    "Câu hỏi", "Giả thuyết", "Dữ liệu", "Baseline", "Chia giai đoạn",
    "Chỉ số", "Phép kiểm thống kê", "Tiêu chí bác bỏ", "Phương án thay thế",
)
DISCUSSION_HEADINGS = ("Câu hỏi đã làm rõ", "Cách làm và vì sao", "Phương án đã bỏ", "Điểm còn mở", "Thống nhất")
AGREE = ("claude: đồng ý", "codex: đồng ý", "agy: đồng ý")


def discussion(opinions=AGREE, rejections=(), empty: str = "") -> str:
    body = "".join(f"## {h}\n\n{'' if h == empty else 'Nội dung.'}\n\n" for h in DISCUSSION_HEADINGS)
    body += "## Ý kiến\n\n" + "".join(f"- {line}\n" for line in opinions)
    return body + "\n## PI bác\n\n" + "".join(f"- {line}\n" for line in rejections)


QA_NAMES = ("missing", "sentinels", "units", "calendar", "ranges", "duplicates", "leakage")


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.project = temporary_project(self) / "study"
        self.project.mkdir()
        self.lab = init_vault(self.project)

    def make_gate(self, kind: str, name: str | None = None) -> Path:
        """A complete gate of the given kind; each test breaks one thing."""
        name = name or kind
        gate = self.lab / "gates" / name
        shutil.copytree(SAMPLE, gate)
        write(gate / "gate.json", json.dumps({"gate": kind}))
        write(gate / "brief.md", "# Brief\n\n## Inputs\n\n- data/flow.csv\n")
        write(gate / "approval.md", "PI duyệt 2026-12-07.\n")
        if kind in ("G1", "G3"):
            for agent in ("codex", "agy"):
                write(gate / f"independent/{agent}.md", f"Bài của {agent}.\n")
            write(gate / "cross/codex-on-agy.md", "Phản biện.\n")
            write(gate / "cross/agy-on-codex.md", "Phản biện.\n")
            write(gate / "discussion.md", discussion())
        if kind == "G1":
            write(gate / "design.md", "".join(f"## {h}\n\nNội dung.\n\n" for h in DESIGN_HEADINGS))
        if kind == "G2":
            checks = [{"name": n, "status": "pass", "note": ""} for n in QA_NAMES]
            write(gate / "qa.json", json.dumps({"checks": checks}))
        if kind == "G3":
            write(gate / "pi-reading.md", "PI đọc hình này như sau.\n")
        if kind == "G4":
            write(gate / "claims.csv", "claim,paper,zotero_key,location,verdict\nNSE cao,Smith 2020,ABCD1234,p. 5 Table 2,agrees\n")
            write(gate / "numbers.csv", f"manuscript_location,value,src,row,col\nsec 3.1,0.83,lab/gates/{name}/data/metrics.csv,2,nse\n")
        return gate

    def codes(self, gate: Path) -> set[str]:
        return {f.code for f in check_gate(gate, self.project) if not f.warning}

    def test_complete_gates_pass(self):
        for kind in ("G1", "G2", "G3", "G4"):
            with self.subTest(kind=kind):
                self.assertEqual(self.codes(self.make_gate(kind, name=kind.lower())), set())

    def test_g1_complete_passes(self):
        self.assertEqual(self.codes(self.make_gate("G1")), set())

    def test_broken_gate_json(self):
        gate = self.make_gate("G1")
        write(gate / "gate.json", '{"gate": "G9"}')
        self.assertIn("GATE001", self.codes(gate))

    def test_missing_report_is_html_error(self):
        gate = self.make_gate("G2")
        (gate / "report.html").unlink()
        self.assertIn("HTML001", self.codes(gate))

    def test_g1_empty_heading(self):
        gate = self.make_gate("G1")
        text = (gate / "design.md").read_text(encoding="utf-8").replace("## Baseline\n\nNội dung.", "## Baseline\n")
        write(gate / "design.md", text)
        self.assertEqual(self.codes(gate), {"G101"})

    def test_g1_missing_cross_review(self):
        gate = self.make_gate("G1")
        (gate / "cross/agy-on-codex.md").unlink()
        self.assertEqual(self.codes(gate), {"G103"})

    def test_g1_missing_approval(self):
        gate = self.make_gate("G1")
        (gate / "approval.md").unlink()
        self.assertEqual(self.codes(gate), {"G104"})

    def test_single_view_allows_one(self):
        gate = self.make_gate("G1")
        (gate / "independent/agy.md").unlink()
        shutil.rmtree(gate / "cross")
        self.assertEqual(self.codes(gate), {"G102", "G103"})
        write(gate / "single-view.md", "agy hết hạn mức tuần này.\n")
        self.assertEqual(self.codes(gate), set())

    def test_single_view_needs_reason(self):
        gate = self.make_gate("G1")
        (gate / "independent/agy.md").unlink()
        write(gate / "single-view.md", " \n")
        self.assertIn("G102", self.codes(gate))

    def with_discussion(self, text: str, kind: str = "G1") -> set[str]:
        gate = self.make_gate(kind)
        write(gate / "discussion.md", text)
        return self.codes(gate)

    def test_discussion_required_at_g1_and_g3(self):
        for kind in ("G1", "G3"):
            with self.subTest(kind=kind):
                gate = self.make_gate(kind, name=kind.lower())
                (gate / "discussion.md").unlink()
                self.assertEqual(self.codes(gate), {"DISC01", "DISC02"})

    def test_discussion_empty_section(self):
        self.assertEqual(self.with_discussion(discussion(empty="Điểm còn mở")), {"DISC01"})

    def test_discussion_missing_opinion(self):
        self.assertEqual(self.with_discussion(discussion(opinions=AGREE[:2])), {"DISC02"})

    def test_dissent_needs_agent_reason(self):
        opinions = (*AGREE[:2], "agy: không đồng ý")
        codes = self.with_discussion(discussion(opinions=opinions, rejections=("agy: PI giữ thiết kế.",)))
        self.assertEqual(codes, {"DISC02"})

    def test_dissent_needs_pi_rejection(self):
        opinions = (*AGREE[:2], "agy: không đồng ý — chuỗi quá ngắn")
        self.assertEqual(self.with_discussion(discussion(opinions=opinions), "G3"), {"DISC03"})

    def test_dissent_with_pi_rejection_passes(self):
        opinions = (*AGREE[:2], "Agy: Không đồng ý — chuỗi quá ngắn")
        text = discussion(opinions=opinions, rejections=("agy: không có thêm số liệu; ghi vào hạn chế.",))
        self.assertEqual(self.with_discussion(text), set())

    def test_decomposed_vietnamese_is_read(self):
        self.assertEqual(self.with_discussion(unicodedata.normalize("NFD", discussion())), set())

    def test_untouched_discussion_template_fails(self):
        text = (TEMPLATES / "G1/discussion.md").read_text(encoding="utf-8")
        self.assertEqual(self.with_discussion(text), {"DISC01", "DISC02"})

    def test_single_view_needs_only_present_opinions(self):
        gate = self.make_gate("G1")
        shutil.rmtree(gate / "cross")
        (gate / "independent/agy.md").unlink()
        write(gate / "single-view.md", "agy hết hạn mức.\n")
        write(gate / "discussion.md", discussion(opinions=AGREE[:2]))
        self.assertEqual(self.codes(gate), set())

    def test_g2_missing_check(self):
        gate = self.make_gate("G2")
        checks = [{"name": n, "status": "pass", "note": ""} for n in QA_NAMES if n != "leakage"]
        write(gate / "qa.json", json.dumps({"checks": checks}))
        self.assertEqual(self.codes(gate), {"G201"})

    def test_g2_fail_status(self):
        gate = self.make_gate("G2")
        checks = [{"name": n, "status": "fail" if n == "units" else "pass", "note": ""} for n in QA_NAMES]
        write(gate / "qa.json", json.dumps({"checks": checks}))
        self.assertEqual(self.codes(gate), {"G202"})

    def test_g2_accepted_needs_note(self):
        gate = self.make_gate("G2")
        checks = [{"name": n, "status": "accepted" if n == "ranges" else "pass", "note": ""} for n in QA_NAMES]
        write(gate / "qa.json", json.dumps({"checks": checks}))
        self.assertEqual(self.codes(gate), {"G203"})

    def test_g2_broken_qa_json_is_error_not_crash(self):
        gate = self.make_gate("G2")
        write(gate / "qa.json", "{")
        self.assertEqual(self.codes(gate), {"G201"})

    def test_g3_untouched_pi_reading(self):
        gate = self.make_gate("G3")
        shutil.copy(TEMPLATES / "G3/pi-reading.md", gate / "pi-reading.md")
        self.assertEqual(self.codes(gate), {"G301"})

    def test_g3_release_refused_without_pi_reading(self):
        gate = self.make_gate("G3")
        (gate / "pi-reading.md").unlink()
        shutil.rmtree(gate / "independent")
        write(self.lab / "notes/codex/G3.md", "Bài codex.\n")
        with self.assertRaises(LabError):
            release(self.lab, "G3")
        self.assertFalse((gate / "independent/codex.md").exists())

    def test_g3_release_refused_on_untouched_template(self):
        gate = self.make_gate("G3")
        shutil.copy(TEMPLATES / "G3/pi-reading.md", gate / "pi-reading.md")
        shutil.rmtree(gate / "independent")
        write(self.lab / "notes/codex/G3.md", "Bài codex.\n")
        with self.assertRaises(LabError):
            release(self.lab, "G3")

    def test_release_copies_notes(self):
        gate = self.make_gate("G3")
        shutil.rmtree(gate / "independent")
        write(self.lab / "notes/codex/G3.md", "Bài codex.\n")
        write(self.lab / "notes/agy/G3.md", "Bài agy.\n")
        release(self.lab, "G3")
        self.assertEqual((gate / "independent/agy.md").read_text(encoding="utf-8"), "Bài agy.\n")

    def test_release_never_overwrites(self):
        gate = self.make_gate("G1")
        write(self.lab / "notes/codex/G1.md", "Bản mới.\n")
        write(self.lab / "notes/agy/G1.md", "Bản mới.\n")
        release(self.lab, "G1")
        self.assertEqual((gate / "independent/codex.md").read_text(encoding="utf-8"), "Bài của codex.\n")

    def test_g4_empty_location(self):
        gate = self.make_gate("G4")
        write(gate / "claims.csv", "claim,paper,zotero_key,location,verdict\nNSE cao,Smith 2020,ABCD1234,,agrees\n")
        self.assertEqual(self.codes(gate), {"G401"})

    def test_g4_no_claims(self):
        gate = self.make_gate("G4")
        write(gate / "claims.csv", "claim,paper,zotero_key,location,verdict\n")
        self.assertEqual(self.codes(gate), {"G401"})

    def test_g4_numbers_wrong_columns(self):
        gate = self.make_gate("G4")
        write(gate / "numbers.csv", "where,value\nsec 3.1,0.84\n")
        self.assertEqual(self.codes(gate), {"G402"})

    def test_g4_manuscript_number_mismatch(self):
        gate = self.make_gate("G4")
        write(gate / "numbers.csv", "manuscript_location,value,src,row,col\nsec 3.1,0.91,lab/gates/G4/data/metrics.csv,2,nse\n")
        self.assertEqual(self.codes(gate), {"G403"})

    def test_g4_number_outside_project(self):
        gate = self.make_gate("G4")
        write(gate / "numbers.csv", "manuscript_location,value,src,row,col\nsec 3.1,0.83,../../x.csv,2,nse\n")
        self.assertEqual(self.codes(gate), {"G403"})

    def test_snapshot_excludes_other_notes(self):
        gate = self.make_gate("G1")
        shutil.rmtree(gate / "independent")
        shutil.rmtree(gate / "cross")
        write(self.project / "data/flow.csv", "date,q\n2020-01-01,3.2\n")
        write(self.lab / "notes/agy/G1.md", "Bài agy.\n")
        dest = self.project.parent / "snap-codex"
        snapshot(self.lab, "G1", "codex", dest)
        files = sorted(p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file())
        self.assertEqual(files, ["BRIEF.md", "design.md", "gate.json", "inputs/data/flow.csv"])

    def test_snapshot_for_cross_review_adds_other_reading(self):
        self.make_gate("G1")
        write(self.project / "data/flow.csv", "date,q\n")
        dest = self.project.parent / "snap-codex"
        snapshot(self.lab, "G1", "codex", dest)
        self.assertEqual((dest / "cross/agy.md").read_text(encoding="utf-8"), "Bài của agy.\n")

    def test_snapshot_refuses_input_in_notes(self):
        gate = self.make_gate("G1")
        write(self.lab / "notes/agy/draft.md", "Bài agy.\n")
        for listed in ("lab/notes/agy/draft.md", "lab/gates/G1/independent/agy.md", "../outside.csv"):
            with self.subTest(listed=listed):
                write(gate / "brief.md", f"# Brief\n\n## Inputs\n\n- {listed}\n")
                with self.assertRaises(LabError):
                    snapshot(self.lab, "G1", "codex", self.project.parent / "snap")

    def test_snapshot_rejects_existing_input_outside_project(self):
        gate = self.make_gate("G1")
        outside = self.project.parent / "outside.csv"
        write(outside, "value\n1\n")
        dest = self.project.parent / "snapshot"
        for item in ("../outside.csv", str(outside)):
            with self.subTest(item=item):
                write(gate / "brief.md", f"# Brief\n\n## Inputs\n\n- {item}\n")
                with self.assertRaisesRegex(LabError, "inside the project"):
                    snapshot(self.lab, "G1", "codex", dest)
                self.assertFalse(dest.exists())

    def test_snapshot_refuses_gate_outside_project(self):
        outside = self.project.parent / "other-gate"
        write(outside / "brief.md", "# Brief\n")
        dest = self.project.parent / "snapshot"
        with self.assertRaisesRegex(LabError, "inside the project"):
            snapshot(self.lab, "../../../other-gate", "codex", dest)
        self.assertFalse(dest.exists())

    def test_snapshot_refuses_non_empty_dest(self):
        self.make_gate("G1")
        write(self.project / "data/flow.csv", "date,q\n")
        dest = self.project.parent / "snap"
        write(dest / "old.txt", "x")
        with self.assertRaises(LabError):
            snapshot(self.lab, "G1", "codex", dest)

    def test_gate_command_reports_findings(self):
        gate = self.make_gate("G1")
        (gate / "approval.md").unlink()
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "gate", str(self.lab), "G1"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("G104", result.stdout)

    def test_gate_command_passes_complete_gate(self):
        self.make_gate("G1")
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "gate", str(self.lab), "G1"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("gate: passed.", result.stdout)

    def test_g1_and_g3_need_pi_approval_line(self):
        for approval, expected in (
            ("PI duyệt 2026-12-07", True),
            ("# Duyệt\n\npi duyệt thiết kế này", True),
            (unicodedata.normalize("NFD", "PI duyệt"), True),
            ("", False),
            ("Chưa PI duyệt, còn phải bàn.", False),
            ("Bản nháp lời duyệt", False),
        ):
            for kind in ("G1", "G3"):
                with self.subTest(kind=kind, approval=approval):
                    self.assertEqual(gate_passed(kind, [], approval), expected)

    def test_g2_and_g4_need_no_approval(self):
        for kind in ("G2", "G4"):
            self.assertTrue(gate_passed(kind, [], ""))

    def test_warnings_do_not_block(self):
        warning = Finding("HTML006W", "numbers without a data source", warning=True)
        self.assertTrue(gate_passed("G1", [warning], "PI duyệt"))

    def test_errors_block(self):
        self.assertFalse(gate_passed("G2", [Finding("G202", "fail")], "PI duyệt"))

    def test_templates_are_gate_skeletons(self):
        for kind in ("G1", "G2", "G3", "G4"):
            with self.subTest(kind=kind):
                config = json.loads((TEMPLATES / kind / "gate.json").read_text(encoding="utf-8"))
                self.assertEqual(config, {"gate": kind})
                self.assertIn("## Inputs", (TEMPLATES / kind / "brief.md").read_text(encoding="utf-8"))
                self.assertFalse((TEMPLATES / kind / "approval.md").exists())


if __name__ == "__main__":
    unittest.main()
