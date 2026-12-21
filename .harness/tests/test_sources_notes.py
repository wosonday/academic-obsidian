"""Ghi chú bài báo nhận diện theo zotero_key. Dữ liệu giả."""
from dataclasses import replace
import sys
import unittest

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

from paper_front import parse_front
from sources_common import SourceItem, SourcesError
from sources_notes import index_notes, machine_fields, render_note, update_note

ITEM = SourceItem(key="ITEM0001", citekey="moriasi2007", title="Model evaluation", authors=("Moriasi, D. N.",),
                  year="2007", journal="Trans. ASABE", doi="10.1000/x", url="https://example.org/x",
                  item_type="journalArticle", manual_tags=("swat",), all_tags=("swat",), bibtex="@misc{x,\n}\n",
                  chapters=("A", "A/B"))


class NoteTests(unittest.TestCase):
    def setUp(self):
        self.papers = temporary_project(self) / "papers"
        self.papers.mkdir()

    def test_new_note_fields(self):
        text = render_note(machine_fields(ITEM, True))
        fields = parse_front(text)[0]
        self.assertEqual((fields["citekey"], fields["in_collection"], fields["read_status"], fields["chapters"]),
                         ("moriasi2007", True, "unread", ["A", "A/B"]))
        self.assertEqual(fields["zotero"], "zotero://select/library/items/ITEM0001")
        self.assertEqual(fields["zotero_tags"], ["swat"])
        self.assertNotIn("tags", fields)
        for heading in ("## Tóm tắt", "## Phương pháp", "## Khu vực nghiên cứu", "## Dữ liệu",
                        "## Kết quả chính", "## Dùng trong bài"):
            self.assertIn(heading, text)

    def test_sparse_item(self):
        sparse = replace(ITEM, title="", authors=(), year="", journal="", doi="", url="", manual_tags=())
        fields = parse_front(render_note(machine_fields(sparse, True)))[0]
        self.assertEqual((fields["authors"], fields["title"], fields["zotero_tags"]), ([], "", []))

    def test_quotes_and_line_breaks(self):
        odd = replace(ITEM, title='Mô hình "SWAT": #1\nphần 2')
        self.assertEqual(parse_front(render_note(machine_fields(odd, True)))[0]["title"], 'Mô hình "SWAT": #1 phần 2')

    def test_update_keeps_body_and_pi_keys(self):
        old = render_note(machine_fields(ITEM, True)).replace("read_status: unread", "read_status: done\nmy_key: x")
        old += "\nGhi chú của PI.\n"
        new = update_note(old, machine_fields(replace(ITEM, title="Mới", chapters=("C",)), False))
        fields = parse_front(new)[0]
        self.assertEqual((fields["title"], fields["in_collection"], fields["read_status"], fields["my_key"],
                          fields["chapters"]), ("Mới", False, "done", "x", ["C"]))
        self.assertTrue(new.endswith("Ghi chú của PI.\n"))

    def test_index(self):
        note = render_note(machine_fields(ITEM, True))
        for name, text in (("@a.md", note), ("@b.md", note), ("@tay.md", "# viết tay\n"),
                           ("@hong.md", "---\ncitekey: a\n"), ("@trung.md", "---\nzotero_key: X\nzotero_key: Y\n---\n")):
            (self.papers / name).write_text(text, encoding="utf-8")
        index = index_notes(self.papers)
        self.assertEqual(sorted(p.name for p in index.by_item["ITEM0001"]), ["@a.md", "@b.md"])
        self.assertIn("@tay.md", index.handwritten)
        self.assertTrue(any("@hong.md" in e for e in index.errors))
        self.assertTrue(any("@trung.md" in e for e in index.errors))

    def test_fix_numeric_zotero_key(self):
        (self.papers / "@so.md").write_text("---\nzotero_key: 23456789\n---\n", encoding="utf-8")
        self.assertIn("23456789", index_notes(self.papers).by_item)

    def test_fix2_numeric_zotero_key_keeps_width(self):
        (self.papers / "@so.md").write_text("---\nzotero_key: 00234567\n---\n", encoding="utf-8")
        self.assertIn("00234567", index_notes(self.papers).by_item)

    def test_update_rejects_duplicate_machine_key(self):
        with self.assertRaises(SourcesError):
            update_note("---\ncitekey: a\ncitekey: b\n---\n", machine_fields(ITEM, True))


if __name__ == "__main__":
    unittest.main()
