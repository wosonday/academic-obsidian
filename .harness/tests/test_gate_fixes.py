"""Kiểm tra giới hạn cổng, bản chụp và cấu hình lab."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import shutil
import sys
import unicodedata
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, can_symlink, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))
import lab_check
import lab_gates


class GateFixTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.lab = lab_gates.init_vault(self.root / "study")
        self.gate = self.lab / "gates/G1"
        self.gate.mkdir()
        self.dest = self.root / "snap"
        (self.gate / "gate.json").write_bytes(b'{"gate":"G1"}')
        (self.gate / "brief.md").write_bytes(b"# Test\n")
        for name in lab_gates.RESEARCHERS:
            (self.lab / f"notes/{name}/G1.md").write_text("Khuyến nghị: sửa mục 1.", encoding="utf-8")

    def refused(self, kind="G1"):
        for command, args in ((lab_check.run_gate, ()), (lab_gates.release, ()),
                              (lab_gates.snapshot, ("codex", self.dest))):
            with self.subTest(command=command.__name__, kind=kind), redirect_stdout(StringIO()):
                with self.assertRaises(lab_gates.LabError):
                    command(self.lab, kind, *args)

    def test_bad_ids(self):
        for kind in ("", "..", "../G1", "G1/", "G1\\", "G0", "G5", "G6", "G1\n", "other"):
            self.refused(kind)

    @unittest.skipUnless(can_symlink(directory=True), "Không tạo được symlink")
    def test_linked_gate_or_independent(self):
        outside = self.root / "outside"
        outside.mkdir()
        for path in (self.gate / "independent", self.lab / "gates/G2"):
            path.symlink_to(outside, target_is_directory=True)
            self.refused("G1" if path.name == "independent" else "G2")
            path.unlink()
        self.assertFalse(list(outside.iterdir()))

    @unittest.skipUnless(can_symlink(directory=False), "Không tạo được symlink")
    def test_symlink_note_and_reading(self):
        (self.gate / "independent").mkdir()
        for path in (self.lab / "notes/agy/G1.md", self.gate / "independent/codex.md"):
            path.unlink(missing_ok=True)
            path.symlink_to(self.lab / "notes/codex/G1.md")
            self.refused()
            path.unlink()

    def test_empty_note_never_releases(self):
        (self.lab / "notes/agy/G1.md").write_bytes(b" \n")
        with self.assertRaises(lab_gates.LabError):
            lab_gates.release(self.lab, "G1")
        self.assertFalse((self.gate / "independent").exists())

    def test_no_cross_for_empty_own_reading(self):
        lab_gates.release(self.lab, "G1")
        (self.gate / "independent/codex.md").write_bytes(b"\n")
        lab_gates.snapshot(self.lab, "G1", "codex", self.dest)
        self.assertFalse((self.dest / "cross").exists())

    def test_no_cross_before_pi_reading(self):
        lab_gates.release(self.lab, "G1")
        gate = self.gate.rename(self.gate.with_name("G3"))
        (gate / "gate.json").write_bytes(b'{"gate":"G3"}')
        lab_gates.snapshot(self.lab, "G3", "codex", self.dest)
        self.assertFalse((self.dest / "cross").exists())

    def test_snapshot_cleans_partial_copy(self):
        before = set(self.root.iterdir())
        with patch.object(shutil, "copyfile", side_effect=[None, OSError("copy")]):
            with self.assertRaisesRegex(OSError, "copy"):
                lab_gates.snapshot(self.lab, "G1", "codex", self.dest)
        self.assertEqual(set(self.root.iterdir()), before)

    def test_snapshot_binary_and_brief(self):
        self.dest.mkdir()
        data = self.lab.parent / "input.bin"
        data.write_bytes(b"\xff\r\n")
        (self.gate / "brief.md").write_bytes(b"## Inputs\n- input.bin\n")
        lab_gates.snapshot(self.lab, "G1", "codex", self.dest)
        self.assertIn("BRIEF.md", [p.name for p in self.dest.iterdir()])
        self.assertEqual((self.dest / "inputs/input.bin").read_bytes(), data.read_bytes())

    def test_config_types_and_cli(self):
        for key in ("exempt", "code_roots", "result_roots"):
            for value in (None, 2, [3], "folder"):
                with self.subTest(key=key, value=value):
                    config = {"result_roots": [], key: value}
                    (self.lab / "lab.json").write_text(json.dumps(config), encoding="utf-8")
                    self.assertIsNone(lab_gates.load_config(self.lab))
                    out = StringIO()
                    with redirect_stderr(out), redirect_stdout(out):
                        self.assertEqual(lab_check.main(["check", str(self.lab)]), 1)
                    self.assertIn("LAB001", out.getvalue())
                    self.assertEqual(len(out.getvalue().splitlines()), 1)

    def test_case_insensitive_private_paths_blocked_in_snapshot(self):
        lab_gates.release(self.lab, "G1")
        (self.gate / "pi-reading.md").write_text("PI viết.\n", encoding="utf-8")
        real_is_file = Path.is_file
        cases = (
            "LAB/notes/agy/G1.md",
            "lab/gates/G1/INDEPENDENT/agy.md",
            "lab/gates/G1/PI-READING.md",
            "LAB/GATES/g1/CROSS/codex-on-agy.md",
        )
        for listed in cases:
            with self.subTest(listed=listed):
                self.assertTrue(lab_gates.is_private_to_a_researcher(self.lab.parent / listed, self.lab))
                (self.gate / "brief.md").write_text(f"## Inputs\n- {listed}\n", encoding="utf-8")
                with patch.object(Path, "is_file", lambda p, item=listed: real_is_file(p) or p.as_posix().endswith(item)):
                    with self.assertRaisesRegex(lab_gates.LabError, "shareable"):
                        lab_gates.snapshot(self.lab, "G1", "codex", self.dest)
                self.assertFalse(self.dest.exists())

    def test_junction_like_independent_and_dest_inside_lab_refused(self):
        (self.gate / "independent").mkdir()
        with patch.object(lab_gates, "is_link_like", lambda p: p == self.gate / "independent"):
            self.refused("G1")
        for bad_dest in (self.lab, self.lab / "snap", self.lab / "gates/G1/snap", self.lab.parent / "LAB/snap"):
            with self.subTest(bad_dest=bad_dest), self.assertRaises(lab_gates.LabError):
                lab_gates.snapshot(self.lab, "G1", "codex", bad_dest)

    def test_valid_reading_and_single_view_reject_fake_content(self):
        fake_payloads = (
            "", " \n", "\u200b", "\u200c\u200d\u2060", "\u00a0\u2003\u3000", ".", "...",
            "# G1", "# G1\n## Tóm tắt\n", "Khuyến nghị:", "Khuyến nghị: TODO", "Khuyến nghị: TBD",
            "<!-- chưa điền -->", "<!-- chưa đóng", "<!-- chưa đóng\nKhuyến nghị: sửa mục 1.",
        )
        for payload in fake_payloads:
            with self.subTest(payload=repr(payload)):
                self.assertFalse(lab_gates.valid_reading(payload))
                (self.lab / "notes/agy/G1.md").write_text(payload, encoding="utf-8")
                with self.assertRaises(lab_gates.LabError):
                    lab_gates.release(self.lab, "G1")
        (self.lab / "notes/agy/G1.md").unlink()
        for payload in ("<!-- chưa điền -->", "\u200b", "<!--", "Khuyến nghị: TODO", "# G1"):
            with self.subTest(single=repr(payload)):
                (self.gate / "single-view.md").write_text(payload, encoding="utf-8")
                with self.assertRaises(lab_gates.LabError):
                    lab_gates.release(self.lab, "G1")
                findings = lab_gates.check_readings(self.gate, "G102", "G103")
                self.assertTrue(any(f.code == "G102" for f in findings))

    def test_g3_pi_reading_rejects_template_variants_and_empty_sections(self):
        gate = self.gate.rename(self.gate.with_name("G3"))
        (gate / "gate.json").write_bytes(b'{"gate":"G3"}')
        for name in lab_gates.RESEARCHERS:
            (self.lab / f"notes/{name}/G3.md").write_text("Khuyến nghị: giữ phương án.", encoding="utf-8")
        tmpl = (ROOT / "templates/gates/G3/pi-reading.md").read_text(encoding="utf-8")
        bad_readings = (
            tmpl,
            tmpl + "   \n\n",
            tmpl + "\n<!-- ghi chú -->\n",
            tmpl + "\n<!-- chưa đóng",
            unicodedata.normalize("NFD", tmpl),
            tmpl.replace("## Tôi nghĩ vì sao\n", "## Tôi nghĩ vì sao\n\u200b\n"),
            tmpl.replace("## Tôi thấy gì trong kết quả\n", "## Tôi thấy gì trong kết quả\nĐỉnh lũ thấp hơn.\n"),
            "\n".join(line for line in tmpl.splitlines() if not line.startswith("## ")),
        )
        for text in bad_readings:
            with self.subTest(text=repr(text[:60])):
                (gate / "pi-reading.md").write_text(text, encoding="utf-8")
                self.assertIsNotNone(lab_gates.find_pi_reading_problem(gate))
                with self.assertRaises(lab_gates.LabError):
                    lab_gates.release(self.lab, "G3")
        filled = (
            "# Cách đọc của PI\n\n"
            "## Tôi thấy gì trong kết quả\nĐỉnh lũ kiểm định giảm.\n\n"
            "## Tôi nghĩ vì sao\nDo mưa trạm thiếu cực trị.\n\n"
            "## Điều tôi chưa chắc\nChưa rõ lỗi tham số hay dữ liệu.\n"
        )
        (gate / "pi-reading.md").write_text(unicodedata.normalize("NFD", filled), encoding="utf-8")
        self.assertIsNone(lab_gates.find_pi_reading_problem(gate))
        self.assertEqual(lab_gates.release(self.lab, "G3"), ["codex", "agy"])
