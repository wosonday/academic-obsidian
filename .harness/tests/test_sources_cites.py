"""Quét citekey trong bản thảo. Dữ liệu giả."""
import sys
import unittest

from lab_fixture import ROOT, can_symlink, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

from sources_cites import scan_files, scan_text
from sources_common import SourcesError

CASES = [("[@k]", ["k"]), ("@k", ["k"]), ("[-@k, p. 12]", ["k"]), ("xem @k.", ["k"]), ("@k, @k:", ["k", "k"]),
         ("(@k)", ["k"]), ("@a.b @a-b", ["a.b", "a-b"]), ("[@a; @b]", ["a", "b"]), ("[[@k]]", ["k"]),
         ("[[@k|nhãn]]", ["k"]), ("[[@k#mục]]", ["k"]), ("[[workspace/x/literature/papers/@k|n]]", ["k"]),
         ("@ka", ["ka"]), ("a@k.org", []), ("\\@k", []), ("`@k`", []), ("```\n@k\n```", []),
         ("[[papers/@k|@k]]", ["k"]), ("[[@k.md|x]]", ["k"]), ("``@k``", []), ("nguyễn@uni.edu.vn", []), ("hà@uni.edu.vn", []),
         ("https://medium.com/@author", []), ("<!-- @old -->", []), ("[x](papers/@k.md)", [])]


class CiteTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.ws = self.root / "ws"
        for rel, text in (("draft/a.md", "một\n@x\n"), ("literature/SOURCES.md", "@y\n"),
                          ("sources/n.md", "@z\n"), ("draft/b.txt", "@w\n")):
            (self.ws / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.ws / rel).write_text(text, encoding="utf-8")

    def test_scan_table(self):
        for text, keys in CASES:
            with self.subTest(text=text):
                self.assertEqual([k for k, _ in scan_text(text)], keys)

    def test_frontmatter_skipped_and_lines(self):
        self.assertEqual(scan_text('---\nx: "@a"\n---\n\nmột\n@b\n'), [("b", 6)])

    def test_scan_files_scope(self):
        cites = scan_files(self.ws, {"manuscript_path": "."})
        self.assertEqual([(c.citekey, c.path.name, c.line) for c in cites], [("x", "a.md", 2)])

    def test_manuscript_file_and_project_root(self):
        project = self.root / "du-an"
        project.mkdir()
        (project / "main.md").write_text("@p\n", encoding="utf-8")
        cites = scan_files(self.ws, {"manuscript_path": str(project / "main.md"), "project_root": str(project)})
        self.assertEqual(sorted(c.citekey for c in cites), ["p", "x"])

    def test_manuscript_outside_rejected(self):
        with self.assertRaises(SourcesError):
            scan_files(self.ws, {"manuscript_path": str(self.root)})


    def test_fix_relative_project_root_rejected(self):
        with self.assertRaises(SourcesError):
            scan_files(self.ws, {"manuscript_path": "../x.md", "project_root": ".."})

    def test_fix_manuscript_inside_literature_rejected(self):
        with self.assertRaises(SourcesError):
            scan_files(self.ws, {"manuscript_path": "literature/SOURCES.md"})

    def test_fix_draft_symlink_outside_rejected(self):
        if not can_symlink(directory=False):
            self.skipTest("Không tạo được liên kết.")
        outside = self.root / "ngoai.md"
        outside.write_text("@q\n", encoding="utf-8")
        (self.ws / "draft" / "link.md").symlink_to(outside)
        with self.assertRaises(SourcesError):
            scan_files(self.ws, {})

if __name__ == "__main__":
    unittest.main()
