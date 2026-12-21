# Nguồn Learning/.harness/tests/test_front.py · 2026-12-19
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import paper_front
from paper_front import parse_front, set_front

NESTED = "---\ntopic: Demo\npractice:\n  env: wsl\n  requires: [python3, pytest]\nbudget:\n  soft: 2000\n---\n# Body\n"


class FrontTests(unittest.TestCase):
    def test_parse_nested_and_list(self):
        fields, body = parse_front(NESTED)
        self.assertEqual(fields["practice.env"], "wsl")
        self.assertEqual(fields["practice.requires"], ["python3", "pytest"])
        self.assertEqual(fields["budget.soft"], 2000)
        self.assertEqual(fields["topic"], "Demo")
        self.assertEqual(NESTED.splitlines()[body], "# Body")

    def test_parse_crlf_bom(self):
        fields, _ = parse_front("﻿" + NESTED.replace("\n", "\r\n"))
        self.assertEqual(fields["practice.env"], "wsl")
        self.assertEqual(fields["practice.requires"], ["python3", "pytest"])

    def test_quoted_value_and_empty_list(self):
        fields, _ = parse_front('---\ntitle: "a: b"\nskills: []\n---\n')
        self.assertEqual(fields["title"], "a: b")
        self.assertEqual(fields["skills"], [])

    def test_no_front(self):
        self.assertEqual(parse_front("# x\n"), ({}, 0))

    def test_duplicate_keys_once_per_full_name_only_in_front(self):
        text = "---\na:\n  id: x\n  id: y\nb:\n  id: z\nlane: a\nlane: b\nlane: c\n---\nb: body\n"
        self.assertEqual(paper_front.duplicate_keys(text), ["a.id", "lane"])
        self.assertEqual(paper_front.duplicate_keys(NESTED), [])
        self.assertEqual(paper_front.duplicate_keys("---\nx: a\nx: b\n"), [])

    def test_yaml_quotes(self):
        text = r"""---
title: 'O''Brien'
path: "O'Brien\\nhánh\\\"mưa\""
---
"""
        self.assertEqual(parse_front(text)[0], {"title": "O'Brien", "path": "O'Brien\\nhánh\\\"mưa\""})

    def test_unclosed_front_is_none(self):
        self.assertEqual(parse_front("---\na: 1\n# never closed\n"), ({}, 0))

    def test_set_front_preserves(self):
        text = "---\nnode: a\nbox: 1\nnext_review: 2026-12-10\n---\n# A\nbody\n"
        out = set_front(text, {"box": "2"})
        self.assertEqual(out, text.replace("box: 1", "box: 2"))

    def test_set_front_keeps_crlf_and_adds_key(self):
        text = "---\r\nnode: a\r\n---\r\n# A\r\n"
        out = set_front(text, {"box": "1"})
        self.assertEqual(out, "---\r\nnode: a\r\nbox: 1\r\n---\r\n# A\r\n")

    def test_quoted_numeric_ids_keep_leading_zeroes(self):
        text = """---
paper_id: "0012"
zotero_collection: '0042'
count: 007
---
"""
        fields, _ = parse_front(text)
        self.assertEqual(fields, {"paper_id": "0012", "zotero_collection": "0042", "count": 7})

    def test_set_front_strips_bom_and_preserves_body(self):
        text = "---\r\nid: old\r\n---\r\n# A\r\nid: old"
        self.assertEqual(set_front("\ufeff" + text, {"id": "new"}), text.replace("old", "new", 1))

    def test_set_front_rejects_multiline_values(self):
        for key in ("topic", "new"):
            for newline in ("\n", "\r", "\r\n", "\x0b", "\x0c", "\x85", "\u2028", "\u2029"):
                with self.subTest(key=key, newline=newline), self.assertRaisesRegex(ValueError, key):
                    set_front(NESTED, {key: "a" + newline + "lane: public"})

    def test_set_front_rejects_multiline_keys(self):
        for separator in ("\n", "\r", "\x0b", "\x0c", "\x85", "\u2028", "\u2029"):
            with self.subTest(separator=separator), self.assertRaises(ValueError):
                set_front(NESTED, {"note" + separator + "lane": "public"})

    def test_set_front_rejects_duplicate_keys(self):
        for block, key in (("id: first\nid: second", "id"), ("a:\n  id: x\n  id: y", "a.id")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                set_front("---\n" + block + "\n---\n", {"id": "new"})

    def test_set_front_allows_same_child_under_different_parents(self):
        text = "---\na:\n  id: x\nb:\n  id: y\n---\n"
        self.assertEqual(set_front(text, {"id": "new"}), text.replace("y\n", "y\nid: new\n"))

    def test_set_front_without_front_raises(self):
        with self.assertRaises(ValueError):
            set_front("# no front\n", {"box": "1"})

    def test_front_problems_rejects_bad_line_breaks_and_delimiters(self):
        for sep in ("\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"):
            for text in (f"---\n# ghi chú{sep}lane: public\n---\n",
                         f"---\nnote: ok{sep}lane: public\n---\n",
                         f"---\nlane: public\nnote: ok{sep}x\n---\n"):
                with self.subTest(sep=repr(sep), text=repr(text)):
                    self.assertTrue(paper_front.front_problems(text))
                    fields, _, _, problems = paper_front.inspect_front(text)
                    self.assertTrue(problems)
                    if "# ghi chú" in text or "note: ok" + sep + "lane" in text:
                        self.assertNotIn("lane", fields)
        for bad in ("  ---\nlane: public\n---\n", "\t---\nlane: public\n---\n",
                    "--- \nlane: public\n---\n", "---\nlane: public\n  ---\n# body\n",
                    "---\nlane: public\n\t---\nlane: unpublished\n---\n",
                    "---\nlane: public\n# chưa đóng\n"):
            with self.subTest(bad=repr(bad)):
                self.assertTrue(paper_front.front_problems(bad))

    def test_set_front_rejects_invalid_keys_and_problems(self):
        for key in ("", "bad key", "a:b", "a.b", "---", "l\u0430ne", "la\u200bne"):
            with self.subTest(key=repr(key)), self.assertRaises(ValueError):
                set_front(NESTED, {key: "val"})
        unclosed_with_hr = "---\ntitle: Bài\nlane: public\nĐoạn thân bài.\n---\n"
        self.assertTrue(paper_front.front_problems(unclosed_with_hr))
        for broken in (unclosed_with_hr, "---\nlane: public\nbad key: 1\n---\n",
                       "---\nlane: public\nnote: a\x0bb\n---\n"):
            with self.subTest(broken=repr(broken)), self.assertRaises(ValueError):
                set_front(broken, {"stage": "G1"})

    def test_set_front_replaces_multiline_block_and_removes_children(self):
        for block in ("next_action:\n  - a\n  - b\n", "next_action: |\n  dòng 1\n  dòng 2\n",
                      "next_action: >\n  dòng 1\n\n  dòng 2\n", "next_action:\n  sub: 1\n  other: 2\n"):
            with self.subTest(block=block):
                text = f"---\ntitle: Bài\n{block}stage: idea\n---\n# Thân\n---\n"
                out = set_front(text, {"next_action": '"Mới"'})
                self.assertEqual(out, '---\ntitle: Bài\nnext_action: "Mới"\nstage: idea\n---\n# Thân\n---\n')
                self.assertEqual(paper_front.front_problems(out), [])

    def test_key_must_start_with_letter_or_underscore(self):
        for bad in ("---", "-a", "1a"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                set_front(NESTED, {bad: "val"})
        for good in ("a", "_a", "a-b", "a_1"):
            with self.subTest(good=good):
                out = set_front("---\ntopic: Demo\n---\n", {good: "val"})
                self.assertEqual(out, f"---\ntopic: Demo\n{good}: val\n---\n")
                self.assertEqual(parse_front(out)[0][good], "val")
                self.assertEqual(paper_front.front_problems(out), [])

    def test_block_list_round_trip(self):
        text = set_front("---\na: 1\n---\nthân\n",
                         {"chapters": ["Vietnam, North", "1: Intro"], "in_collection": True})
        self.assertIn('chapters:\n  - "Vietnam, North"\n  - "1: Intro"\n', text)
        self.assertEqual(parse_front(text)[0]["chapters"], ["Vietnam, North", "1: Intro"])
        self.assertIs(parse_front(text)[0]["in_collection"], True)
        self.assertTrue(text.endswith("---\nthân\n"))
        self.assertEqual(paper_front.front_problems(text), [])

    def test_obsidian_block_list_and_quoted_inline(self):
        text = '---\ntags:\n  - a\n  - "b: c"\nx: ["p, q", r]\ny: "true"\nz: []\n---\n'
        fields = parse_front(text)[0]
        self.assertEqual((fields["tags"], fields["x"], fields["y"], fields["z"]),
                         (["a", "b: c"], ["p, q", "r"], "true", []))
        self.assertEqual(paper_front.front_problems(text), [])

    def test_list_rejects_line_break_and_replaces_whole_block(self):
        with self.assertRaises(ValueError):
            set_front("---\na: 1\n---\n", {"c": ["x\ny"]})
        text = set_front('---\nc:\n  - "old"\n  - "old2"\nd: 1\n---\n', {"c": ["new"], "e": []})
        self.assertEqual(parse_front(text)[0], {"c": ["new"], "d": 1, "e": []})


    def test_fix_quoted_lane_key_in_list_is_problem(self):
        for line in ('  - "lane": "unpublished"', "  - 'lane': 'public'"):
            with self.subTest(line=line):
                problems = paper_front.inspect_front(f"---\ntags:\n{line}\n---\n")[3]
                self.assertTrue(problems)
        self.assertEqual(paper_front.inspect_front('---\ntags:\n  - "a: b"\n  - \'it\'\'s\'\n---\n')[3], [])
    def test_fix_obsidian_plain_scalars_in_lists(self):
        text = "---\nzotero_tags:\n  - doi:10.1000/x\n  - 1_Intro:A\n  - https://x.org\nread_status: unread\n---\n"
        self.assertEqual(paper_front.inspect_front(text)[3], [])
        self.assertEqual(parse_front(text)[0]["zotero_tags"], ["doi:10.1000/x", "1_Intro:A", "https://x.org"])
        self.assertTrue(paper_front.inspect_front("---\ntags:\n  - lane: public\n---\n")[3])

    def test_fix_chomped_block_scalar(self):
        text = "---\nmy_note: |-\n  dòng 1\n  dòng 2\nread_status: unread\n---\n"
        fields, _, _, problems = paper_front.inspect_front(text)
        self.assertEqual((problems, fields["read_status"]), ([], "unread"))

    def test_fix2_lane_mapping_without_space_is_problem(self):
        for item in ('"lane":"public"', "'lane':'public'", '"lane":public', '["lane":"public"]',
                     '[{"lane":"unpublished"}]', "lane:public"):
            with self.subTest(item=item):
                text = f"---\nlane: unpublished\ntags:\n  - {item}\n---\n"
                self.assertTrue(paper_front.inspect_front(text)[3])


if __name__ == "__main__":
    unittest.main()
