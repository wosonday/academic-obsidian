"""Citekey và ảnh chụp citekeys.json. Dữ liệu giả."""
import sys
import unittest

from lab_fixture import ROOT, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))

from paper_paths import write_atomic
from sources_common import SourcesError
from sources_keys import SnapEntry, Snapshot, dump_snapshot, key_problem, load_snapshot, plan_keys

TODAY = "2026-12-21"


class KeyTests(unittest.TestCase):
    def setUp(self):
        root = temporary_project(self)
        self.notes = root / "literature" / "papers"
        self.path = root / "citekeys.json"

    def test_key_rules(self):
        self.assertIsNone(key_problem("moriasiModel2007"))
        self.assertIsNone(key_problem("a.b-c+d_e"))
        for bad in ("Nguyen:2024", "k.", "nguyễn2020", "con.2020", "Aux", "", "a" * 101, "a b"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(key_problem(bad))

    def test_snapshot_round_trip(self):
        snap = Snapshot("ABCD1234", "abc", {"ITEM0001": SnapEntry("k1", "2026-01-01")})
        raw = dump_snapshot(snap)
        self.assertTrue(raw.endswith(b"\n"))
        write_atomic(self.path, raw)
        self.assertEqual(load_snapshot(self.path), snap)
        self.assertIsNone(load_snapshot(self.path.with_name("none.json")))

    def test_snapshot_rejects_bad_json(self):
        good = '"collection_key":"ABCD1234","sync_id":"","items":{}'
        for raw in ('{"schema":1,"schema":1,' + good + '}', '{"schema":2,' + good + '}', "{",
                    '{"schema":1,"collection_key":"ABCD1234","sync_id":"","items":'
                    '{"bad":{"citekey":"a","first_seen":"2026-01-01"}}}',
                    '{"schema":1,"collection_key":"ABCD1234","sync_id":"","items":'
                    '{"ITEM0001":{"citekey":"a","first_seen":"2026-02-30"}}}',
                    '{"schema":1,"collection_key":"ABCD1234","sync_id":"","items":'
                    '{"ITEM0001":{"citekey":"a","first_seen":"2026-01-01"},'
                    '"ITEM0002":{"citekey":"A","first_seen":"2026-01-01"}}}'):
            with self.subTest(raw=raw):
                write_atomic(self.path, raw.encode())
                with self.assertRaises(SourcesError):
                    load_snapshot(self.path)

    def test_all_bad_keys_reported_at_once(self):
        plan = plan_keys(None, {"ITEM0001": "Nguyễn2020", "ITEM0002": "a:b", "ITEM0003": "ok"},
                         frozenset(), TODAY, self.notes)
        self.assertEqual(len(plan.errors), 2)

    def test_new_items_get_first_seen(self):
        plan = plan_keys(None, {"ITEM0001": "k1"}, frozenset(), TODAY, self.notes)
        self.assertEqual((plan.errors, plan.items), ([], {"ITEM0001": SnapEntry("k1", TODAY)}))

    def test_casefold_collision_with_old_and_files(self):
        old = Snapshot("ABCD1234", "", {"ITEM0001": SnapEntry("Smith2020", "2026-01-01")})
        self.assertTrue(plan_keys(old, {"ITEM0002": "smith2020"}, frozenset(), TODAY, self.notes).errors)
        self.notes.mkdir(parents=True)
        (self.notes / "@Jones2021.md").write_text("x", encoding="utf-8")
        self.assertTrue(plan_keys(None, {"ITEM0003": "jones2021"}, frozenset(), TODAY, self.notes).errors)

    def test_rekey_needs_accept_and_first_seen_kept(self):
        old = Snapshot("ABCD1234", "", {"ITEM0001": SnapEntry("old2020", "2026-01-01")})
        plan = plan_keys(old, {"ITEM0001": "new2020"}, frozenset(), TODAY, self.notes)
        self.assertEqual(plan.pending, [("ITEM0001", "old2020", "new2020")])
        plan = plan_keys(old, {"ITEM0001": "new2020"}, frozenset({"ITEM0001"}), TODAY, self.notes)
        self.assertEqual(plan.items["ITEM0001"], SnapEntry("new2020", "2026-01-01"))
        self.assertEqual(plan.rekeys, [("ITEM0001", "old2020", "new2020")])

    def test_swap_keys_allowed_and_left_items_kept(self):
        old = Snapshot("ABCD1234", "", {"ITEM0001": SnapEntry("a", "2026-01-01"),
                                        "ITEM0002": SnapEntry("b", "2026-01-01"),
                                        "ITEM0003": SnapEntry("c", "2026-01-01")})
        plan = plan_keys(old, {"ITEM0001": "b", "ITEM0002": "a"}, frozenset({"ITEM0001", "ITEM0002"}),
                         TODAY, self.notes)
        self.assertEqual((plan.errors, plan.items["ITEM0003"].citekey), ([], "c"))

    def test_path_too_long(self):
        plan = plan_keys(None, {"ITEM0001": "a" * 100}, frozenset(), TODAY, self.notes / ("x" * 150))
        self.assertTrue(plan.errors)


if __name__ == "__main__":
    unittest.main()
