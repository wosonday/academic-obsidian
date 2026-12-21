"""Lập kế hoạch và ghi nguồn của workspace. Zotero giả, đồng hồ giả."""
import shutil
import sys
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, can_symlink, temporary_project
from test_sources_api import ROOT_KEY, FakeZotero, raw

sys.path.insert(0, str(ROOT / "scripts"))

import paper_front
import paper_paths
import paper_sources
import paper_ws
from paper_paths import write_atomic
from paper_sources import apply_plan, build_plan, move_no_overwrite, sync
from sources_common import SourcesError
from sources_keys import load_snapshot

TODAY = "2026-12-21"


def item(key, citekey, **data):
    return raw(key, citekey=False, citationKey=citekey, **data)


def tree_bytes(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def failing_fetch(method, url, body=None):
    raise SourcesError("Zotero chưa chạy hoặc API cục bộ chưa bật (giả lập).")


class SourcesTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.ws = paper_ws.new_workspace(self.root, "bai-mau", "Bài mẫu", ROOT_KEY)
        self.fetch = FakeZotero({"COLL0001": ("A", ROOT_KEY)},
                                {ROOT_KEY: [item("ITEM0001", "moriasi2007", DOI="10.1000/a")],
                                 "COLL0001": [item("ITEM0002", "arnold1998")]})
        self.papers = self.ws / "literature" / "papers"

    def run_sync(self, **kwargs):
        return sync(self.ws, today=kwargs.pop("today", TODAY), fetch=kwargs.pop("fetch", self.fetch), **kwargs)

    def draft(self, text):
        write_atomic(self.ws / "draft" / "a.md", text.encode())

    def note(self, citekey):
        return self.papers / f"@{citekey}.md"

    def test_dry_run_writes_nothing(self):
        before = tree_bytes(self.ws)
        plan = self.run_sync()
        self.assertEqual(tree_bytes(self.ws), before)
        self.assertFalse((self.ws / "literature").exists())
        self.assertTrue(plan.messages)

    def test_apply_creates_all_and_second_run_is_noop(self):
        self.run_sync(apply=True)
        for rel in ("sources/refs.bib", "sources/citekeys.json", "literature/SOURCES.md", "literature/papers.base",
                    "literature/papers/@moriasi2007.md", "literature/papers/@arnold1998.md"):
            self.assertTrue((self.ws / rel).is_file(), rel)
        self.assertIn("@article{moriasi2007,", (self.ws / "sources" / "refs.bib").read_text(encoding="utf-8"))
        first = tree_bytes(self.ws)
        self.run_sync(apply=True, today="2027-01-01")
        self.assertEqual(tree_bytes(self.ws), first)

    def test_sync_id_matches(self):
        self.run_sync(apply=True)
        snap = load_snapshot(self.ws / "sources" / "citekeys.json")
        self.assertTrue(snap.sync_id)
        self.assertIn(f"sync_id: {snap.sync_id}", (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"))

    def test_no_collection(self):
        paper_ws.update_meta(self.ws, {"zotero_collection": ""})
        with self.assertRaisesRegex(SourcesError, "zotero_collection"):
            self.run_sync()
        self.assertEqual(self.fetch.calls, [])

    def test_zotero_down_writes_nothing(self):
        before = tree_bytes(self.ws)
        with self.assertRaises(SourcesError):
            self.run_sync(apply=True, fetch=failing_fetch)
        self.assertEqual(tree_bytes(self.ws), before)

    def rekey(self):
        self.fetch.items[ROOT_KEY] = [item("ITEM0001", "moriasiNew2007", DOI="10.1000/a")]

    def test_rekey_stops_then_renames_keeping_body(self):
        self.run_sync(apply=True)
        write_atomic(self.note("moriasi2007"), self.note("moriasi2007").read_bytes() + "Chữ của PI.\n".encode())
        self.draft("Xem [@moriasi2007].\n")
        self.rekey()
        with self.assertRaisesRegex(SourcesError, r"moriasi2007.*moriasiNew2007[\s\S]*a\.md:1"):
            self.run_sync(apply=True)
        self.run_sync(apply=True, accept_rekey=frozenset({"ITEM0001"}))
        self.assertFalse(self.note("moriasi2007").exists())
        new = self.note("moriasiNew2007").read_text(encoding="utf-8")
        self.assertTrue(new.endswith("Chữ của PI.\n"))
        self.assertEqual(paper_front.parse_front(new)[0]["citekey"], "moriasiNew2007")
        self.assertIn("@moriasi2007", (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"))

    def test_interrupted_rename_recovers(self):
        self.run_sync(apply=True)
        self.rekey()
        with patch("paper_sources.move_no_overwrite", side_effect=OSError("ngắt")), self.assertRaises(OSError):
            self.run_sync(apply=True, accept_rekey=frozenset({"ITEM0001"}))
        self.assertTrue(self.note("moriasi2007").exists())
        self.run_sync(apply=True)
        self.assertEqual((self.note("moriasi2007").exists(), self.note("moriasiNew2007").exists()), (False, True))
        snap = load_snapshot(self.ws / "sources" / "citekeys.json")
        self.assertIn(f"sync_id: {snap.sync_id}", (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"))

    def test_resume_states(self):
        self.run_sync(apply=True)
        shutil.copy(self.note("moriasi2007"), self.papers / "@copy.md")
        with self.assertRaisesRegex(SourcesError, "@copy.md"):
            self.run_sync()
        (self.papers / "@copy.md").unlink()
        self.note("moriasi2007").unlink()
        self.run_sync(apply=True)
        self.assertTrue(self.note("moriasi2007").exists())

    def test_pi_edit_during_apply_stops(self):
        self.run_sync(apply=True)
        self.fetch.items[ROOT_KEY] = [item("ITEM0001", "moriasi2007", DOI="10.1000/a", title="Mới")]
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        write_atomic(self.note("moriasi2007"), self.note("moriasi2007").read_bytes() + b"PI\n")
        before = {rel: data for rel, data in tree_bytes(self.ws).items() if not rel.startswith("literature/papers")}
        with self.assertRaisesRegex(SourcesError, "@moriasi2007.md"):
            apply_plan(self.ws, plan)
        after = tree_bytes(self.ws)
        for rel in ("sources/refs.bib", "literature/SOURCES.md"):
            self.assertEqual(after[rel], before[rel])

    def test_left_tree_states(self):
        self.run_sync(apply=True)
        self.fetch.items["COLL0001"] = []
        self.run_sync(apply=True)
        refs = (self.ws / "sources" / "refs.bib").read_text(encoding="utf-8")
        self.assertNotIn("arnold1998", refs)
        self.assertIs(paper_front.parse_front(self.note("arnold1998").read_text(encoding="utf-8"))[0]["in_collection"],
                      False)
        self.draft("[@arnold1998]\n")
        self.fetch.library["ITEM0002"] = item("ITEM0002", "arnold1998")
        self.run_sync(apply=True)
        self.assertIn("@article{arnold1998,", (self.ws / "sources" / "refs.bib").read_text(encoding="utf-8"))
        self.assertIn("G4", (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"))
        del self.fetch.library["ITEM0002"]
        with self.assertRaisesRegex(SourcesError, "ITEM0002"):
            self.run_sync()

    def test_existing_refs_needs_adopt(self):
        write_atomic(self.ws / "sources" / "refs.bib", b"@misc{old,\n}\n")
        with self.assertRaisesRegex(SourcesError, "adopt-refs"):
            self.run_sync()
        self.run_sync(apply=True, adopt_refs=True)
        self.assertIn("moriasi2007", (self.ws / "sources" / "refs.bib").read_text(encoding="utf-8"))

    def test_snapshot_missing_with_notes_stops(self):
        self.run_sync(apply=True)
        (self.ws / "sources" / "citekeys.json").unlink()
        with self.assertRaisesRegex(SourcesError, "citekeys.json"):
            self.run_sync()

    def test_rebind(self):
        self.run_sync(apply=True)
        self.fetch.colls["EFGH5678"] = ("khác", None)
        self.fetch.items["EFGH5678"] = [item("ITEM0003", "chen2023")]
        paper_ws.update_meta(self.ws, {"zotero_collection": "EFGH5678"})
        with self.assertRaisesRegex(SourcesError, "rebind"):
            self.run_sync()
        self.run_sync(apply=True, rebind=True)
        snap = load_snapshot(self.ws / "sources" / "citekeys.json")
        self.assertEqual((snap.collection_key, sorted(snap.items)), ("EFGH5678", ["ITEM0001", "ITEM0002", "ITEM0003"]))
        self.assertIs(paper_front.parse_front(self.note("moriasi2007").read_text(encoding="utf-8"))[0]["in_collection"],
                      False)

    def test_papers_base_kept(self):
        (self.ws / "literature").mkdir()
        write_atomic(self.ws / "literature" / "papers.base", b"views: []\n")
        self.run_sync(apply=True)
        self.assertEqual((self.ws / "literature" / "papers.base").read_bytes(), b"views: []\n")
        (self.ws / "literature" / "papers.base").unlink()
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        write_atomic(self.ws / "literature" / "papers.base", b"x: 1\n")
        with self.assertRaisesRegex(SourcesError, "papers.base"):
            apply_plan(self.ws, plan)
        self.assertEqual((self.ws / "literature" / "papers.base").read_bytes(), b"x: 1\n")

    def test_sources_md_marker(self):
        (self.ws / "literature").mkdir()
        write_atomic(self.ws / "literature" / "SOURCES.md", "# Của PI\n<!-- generated by paper sources -->\n".encode())
        with self.assertRaisesRegex(SourcesError, "SOURCES.md"):
            self.run_sync()

    def test_sources_md_sections(self):
        self.fetch.items["COLL0001"] = [item("ITEM0002", "arnold1998", tags=[{"tag": "Retracted"}]),
                                        item("ITEM0003", "dup2020", DOI="https://doi.org/10.1000/A")]
        self.draft("Một\n[@moriasi2007; @unknown2000] và @arnold1998.\n")
        self.run_sync(apply=True)
        text = (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8")
        for needle in ("a.md:2", "unknown2000", "retracted", "10.1000/a", "dup2020", "## A", "## (gốc)",
                       "Chưa trích", "draft/**/*.md"):
            self.assertIn(needle, text)

    def test_boundaries(self):
        write_atomic(self.ws / "sources" / "sources-map.json", b'{"giu": 1}')
        self.run_sync(apply=True)
        self.assertEqual((self.ws / "sources" / "sources-map.json").read_bytes(), b'{"giu": 1}')
        (self.papers / "x (1).md").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(SourcesError, "Drive"):
            self.run_sync()
        (self.papers / "x (1).md").unlink()
        (self.ws / ".gitignore").unlink()
        with self.assertRaisesRegex(SourcesError, ".gitignore"):
            self.run_sync()

    def test_link_literature_refused(self):
        if not can_symlink(directory=True):
            self.skipTest("Không tạo được liên kết thư mục.")
        target = self.root / "ngoai"
        target.mkdir()
        (self.ws / "literature").symlink_to(target, target_is_directory=True)
        with self.assertRaises(SourcesError):
            self.run_sync()

    def test_fix_leftover_rename_tmp_stops(self):
        self.run_sync(apply=True)
        (self.papers / ".@moriasi2007.md.rename.tmp").write_text("PI", encoding="utf-8")
        with self.assertRaisesRegex(SourcesError, "rename.tmp"):
            self.run_sync()

    def test_fix_refs_appearing_after_plan_kept(self):
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        write_atomic(self.ws / "sources" / "refs.bib", b"@misc{pi,\n}\n")
        with self.assertRaisesRegex(SourcesError, "refs.bib"):
            apply_plan(self.ws, plan)
        self.assertEqual((self.ws / "sources" / "refs.bib").read_bytes(), b"@misc{pi,\n}\n")

    def test_fix_pi_save_inside_write_window(self):
        self.run_sync(apply=True)
        self.fetch.items[ROOT_KEY] = [item("ITEM0001", "moriasi2007", DOI="10.1000/a", title="Mới")]
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        note = self.note("moriasi2007")
        real_mkstemp = paper_paths.tempfile.mkstemp

        def pi_saves(*args, **kwargs):
            if kwargs.get("prefix", "").startswith(".@moriasi2007.md."):
                note.write_bytes(note.read_bytes() + b"PI\n")
            return real_mkstemp(*args, **kwargs)

        with patch("paper_paths.tempfile.mkstemp", side_effect=pi_saves), self.assertRaises(SourcesError):
            apply_plan(self.ws, plan)
        self.assertTrue(note.read_bytes().endswith(b"PI\n"))

    def test_fix_note_symlink_refused(self):
        if not can_symlink(directory=False):
            self.skipTest("Không tạo được liên kết.")
        self.run_sync(apply=True)
        outside = self.root / "ngoai.md"
        outside.write_bytes(self.note("arnold1998").read_bytes())
        self.note("arnold1998").unlink()
        self.note("arnold1998").symlink_to(outside)
        with self.assertRaisesRegex(SourcesError, "@arnold1998.md"):
            self.run_sync()

    def left_rekey_setup(self):
        self.run_sync(apply=True)
        self.draft("[@arnold1998]\n")
        self.fetch.items["COLL0001"] = []
        self.fetch.library["ITEM0002"] = item("ITEM0002", "arnoldNew1998")
        with self.assertRaisesRegex(SourcesError, "arnoldNew1998"):
            self.run_sync()

    def test_fix_left_tree_rekey_is_stable(self):
        self.left_rekey_setup()
        self.run_sync(apply=True, accept_rekey=frozenset({"ITEM0002"}))
        first = tree_bytes(self.ws)
        self.run_sync(apply=True)
        self.assertEqual(tree_bytes(self.ws), first)
        self.assertIn("arnold1998", first["literature/SOURCES.md"].decode())

    def test_fix_left_tree_rekey_recovers_note_citekey(self):
        self.left_rekey_setup()
        with patch("paper_sources._apply_note", side_effect=OSError("ngắt")), self.assertRaises(OSError):
            self.run_sync(apply=True, accept_rekey=frozenset({"ITEM0002"}))
        self.run_sync(apply=True)
        fields = paper_front.parse_front(self.note("arnoldNew1998").read_text(encoding="utf-8"))[0]
        self.assertEqual(fields["citekey"], "arnoldNew1998")

    def test_fix_sync_id_covers_index(self):
        first = build_plan(self.ws, today=TODAY, fetch=self.fetch).sync_id
        self.draft("@unknown2000\n")
        self.assertNotEqual(build_plan(self.ws, today=TODAY, fetch=self.fetch).sync_id, first)

    def test_fix_rebind_warns_sources_map(self):
        self.run_sync(apply=True)
        write_atomic(self.ws / "sources" / "sources-map.json", b"{}")
        self.fetch.colls["EFGH5678"] = ("khác", None)
        self.fetch.items["EFGH5678"] = [item("ITEM0003", "chen2023")]
        paper_ws.update_meta(self.ws, {"zotero_collection": "EFGH5678"})
        plan = self.run_sync(rebind=True)
        self.assertTrue(any("sources-map.json" in m for m in plan.messages))

    def test_fix_duplicate_zotero_key_anywhere_stops(self):
        self.papers.mkdir(parents=True)
        for name in ("@x.md", "@y.md"):
            (self.papers / name).write_text("---\nzotero_key: ZZZZ0001\n---\n", encoding="utf-8")
        with self.assertRaisesRegex(SourcesError, "ZZZZ0001"):
            self.run_sync()

    def test_fix_crlf_bibtex_second_run_writes_nothing(self):
        crlf = item("ITEM0001", "moriasi2007")
        crlf["bibtex"] = "@article{zITEM0001,\r\n  title = {T}\r\n}\r\n"
        self.fetch.items = {ROOT_KEY: [crlf]}
        self.run_sync(apply=True)
        with patch("paper_paths.write_atomic") as writes:
            self.run_sync(apply=True)
        self.assertEqual(writes.call_count, 0)

    def test_fix_messages_cover_every_write(self):
        self.run_sync(apply=True)
        (self.ws / "literature" / "papers.base").unlink()
        plan = self.run_sync()
        self.assertTrue(any("papers.base" in m for m in plan.messages))
        self.assertFalse(any(m == "Không có thay đổi." for m in plan.messages))
        self.assertTrue(plan.messages[0].startswith("2 bài"))

    def test_fix_vault_drive_copy_during_write(self):
        self.run_sync(apply=True)
        self.fetch.items[ROOT_KEY] = [item("ITEM0001", "moriasi2007", DOI="10.1000/a", title="Mới")]
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        before = self.note("moriasi2007").read_bytes()
        real_mkstemp = paper_paths.tempfile.mkstemp

        def drive_copy(*args, **kwargs):
            if kwargs.get("prefix", "").startswith(".@moriasi2007.md."):
                (self.root / "HOME (1).md").write_text("x", encoding="utf-8")
            return real_mkstemp(*args, **kwargs)

        with patch("paper_paths.tempfile.mkstemp", side_effect=drive_copy), self.assertRaises(SourcesError):
            apply_plan(self.ws, plan)
        self.assertEqual(self.note("moriasi2007").read_bytes(), before)

    def test_fix_sources_md_bom_crlf_marker_accepted(self):
        self.run_sync(apply=True)
        index = self.ws / "literature" / "SOURCES.md"
        index.write_bytes(b"\xef\xbb\xbf" + index.read_bytes().replace(b"\n", b"\r\n"))
        self.run_sync(apply=True)
        self.assertTrue(index.read_bytes().startswith(b"<!-- generated"))

    def test_fix2_marker_rechecked_when_index_appears_during_planning(self):
        real_walk = paper_sources.sources_api.walk_tree

        def pi_writes_index(*args, **kwargs):
            (self.ws / "literature").mkdir(exist_ok=True)
            (self.ws / "literature" / "SOURCES.md").write_text("# Của PI\n", encoding="utf-8")
            return real_walk(*args, **kwargs)

        with patch("paper_sources.sources_api.walk_tree", side_effect=pi_writes_index), \
                self.assertRaisesRegex(SourcesError, "SOURCES.md"):
            self.run_sync(apply=True)
        self.assertEqual((self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"), "# Của PI\n")

    def test_fix2_rebind_second_run_writes_nothing(self):
        self.run_sync(apply=True)
        write_atomic(self.ws / "sources" / "sources-map.json", b"{}")
        self.fetch.colls["EFGH5678"] = ("khác", None)
        self.fetch.items["EFGH5678"] = [item("ITEM0003", "chen2023")]
        paper_ws.update_meta(self.ws, {"zotero_collection": "EFGH5678"})
        self.run_sync(apply=True, rebind=True)
        with patch("paper_paths.write_atomic") as writes:
            self.run_sync(apply=True)
        self.assertEqual(writes.call_count, 0)

    def test_fix2_sync_slot_only_in_header(self):
        self.fetch.items = {ROOT_KEY: [item("ITEM0001", "moriasi2007", title="Bàn về {{sync_id}}")]}
        self.run_sync(apply=True)
        self.assertIn("Bàn về {{sync_id}}", (self.ws / "literature" / "SOURCES.md").read_text(encoding="utf-8"))

    def test_fix2_note_replaced_by_link_before_apply(self):
        if not can_symlink(directory=False):
            self.skipTest("Không tạo được liên kết.")
        self.run_sync(apply=True)
        self.fetch.items[ROOT_KEY] = [item("ITEM0001", "moriasi2007", DOI="10.1000/a", title="Mới")]
        plan = build_plan(self.ws, today=TODAY, fetch=self.fetch)
        outside = self.root / "ngoai.md"
        outside.write_bytes(self.note("moriasi2007").read_bytes())
        self.note("moriasi2007").unlink()
        self.note("moriasi2007").symlink_to(outside)
        with self.assertRaises(SourcesError):
            apply_plan(self.ws, plan)
        self.assertTrue(self.note("moriasi2007").is_symlink())

    def test_move_no_overwrite(self):
        self.papers.mkdir(parents=True)
        src, dst = self.papers / "@a.md", self.papers / "@b.md"
        src.write_text("a", encoding="utf-8")
        dst.write_text("b", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            move_no_overwrite(src, dst)
        self.assertEqual((src.read_text(encoding="utf-8"), dst.read_text(encoding="utf-8")), ("a", "b"))
        move_no_overwrite(src, self.papers / "@A.md")
        self.assertEqual([p.name for p in self.papers.iterdir() if p.name.casefold() == "@a.md"], ["@A.md"])
        move_no_overwrite(self.papers / "@A.md", self.papers / "@c.md")
        self.assertEqual(sorted(p.name for p in self.papers.iterdir()), ["@b.md", "@c.md"])


if __name__ == "__main__":
    unittest.main()
