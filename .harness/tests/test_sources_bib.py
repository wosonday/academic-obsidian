"""Kiểm và đổi khóa khối BibTeX. Dữ liệu giả."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from sources_bib import rekey_entry, render_bib
from sources_common import SourcesError

BLOCK = "@article{nguyen_model_2020,\n\ttitle = {So với nguyen_model_2020},\n\tnote = {a \\{ b}\n}\n"


class BibTests(unittest.TestCase):
    def test_rekey_replaces_only_entry_key(self):
        out = rekey_entry("\ufeff" + BLOCK, "NguyenModel2020", "ITEM0001")
        self.assertTrue(out.startswith("@article{NguyenModel2020,\n"))
        self.assertIn("So với nguyen_model_2020", out)
        self.assertTrue(out.endswith("}\n"))

    def test_rejects_unsupported(self):
        for bad in ("@string{a = {b}}\n" + BLOCK, "@comment{x}\n", "@preamble{x}\n",
                    "@article(k, title={a})\n", BLOCK.replace("note", "crossref"), BLOCK + BLOCK,
                    "@article{, title={a}}\n", "@article{k, title={a}\n", BLOCK + "rác", "", "rác"):
            with self.subTest(bad=bad), self.assertRaisesRegex(SourcesError, "ITEM0001"):
                rekey_entry(bad, "K", "ITEM0001")

    def test_render_sorted(self):
        raw = render_bib([("b", "@misc{b,\n}\n"), ("a", "@misc{a,\n}\n")])
        self.assertEqual(raw, b"@misc{a,\n}\n\n@misc{b,\n}\n")


if __name__ == "__main__":
    unittest.main()
