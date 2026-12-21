"""Kiểm tra workspace trong vault tạm, không gọi dịch vụ ngoài."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from lab_fixture import temporary_project

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import lab_gates
import paper_paths
import paper_ws
from paper_front import parse_front, set_front
from paper_paths import write_atomic
from sources_keys import Snapshot, dump_snapshot
from test_sources import failing_fetch
from test_sources_api import ROOT_KEY, FakeZotero, raw


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.ws = self.root / "workspace" / "thu-1"
        self.page = self.ws / "WORKSPACE.md"

    def create(self):
        return paper_ws.new_workspace(self.root, self.ws.name, "Thử nghiệm", "AB0123XY")

    def update(self, **fields):
        text = self.page.read_text(encoding="utf-8")
        write_atomic(self.page, set_front(text, fields).encode())

    def codes(self, strict=False):
        return [line.split()[0] for line in paper_ws.check_workspace(self.ws, strict=strict)]

    def test_new_creates_tree(self):
        self.assertEqual(self.create(), self.ws)
        self.check_ignore_file()
        for folder in ("draft", "sources", "lab"):
            self.assertTrue((self.ws / folder).is_dir(), folder)
        for name in ("WORKSPACE.md", "PAPER.md"):
            raw = (self.ws / name).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", raw)
            self.assertNotIn(b"{{", raw)
            self.assertEqual(sum(line.startswith(b"# ") for line in raw.splitlines()), 1)
        self.assertEqual(list((self.ws / "sources").iterdir()), [])
        meta = paper_ws.load(self.ws)
        self.assertEqual(meta["title"], "Thử nghiệm")
        self.assertEqual(meta["stage"], "idea")
        self.assertEqual(meta["lane"], "unpublished")
        self.assertTrue(meta["next_action"])
        self.assertEqual(meta["zotero_collection"], "AB0123XY")
        self.assertEqual(paper_ws.check_workspace(self.ws, strict=True), [])

    def check_ignore_file(self):
        self.assertEqual((self.ws / ".gitignore").read_bytes(),
                         "# Tự sinh: mọi thứ trong bài này không đưa lên git.\n*\n".encode())

    def test_ignore_written_before_lab(self):
        def check_before_init(project):
            self.assertEqual(project, self.ws)
            self.check_ignore_file()

        with patch.object(lab_gates, "init_vault", side_effect=check_before_init) as init:
            self.create()
        init.assert_called_once_with(self.ws)

    def test_slug_matches_paper_id(self):
        for slug in ("thu-1", "001", "a", "a--b", "a" * 40):
            with self.subTest(slug=slug):
                ws = paper_ws.new_workspace(self.root, slug, "Bài số 1", "00123456")
                self.assertEqual(paper_ws.load(ws)["paper_id"], slug)
                self.assertEqual(paper_ws.load(ws)["zotero_collection"], "00123456")
                self.assertEqual(paper_ws.check_workspace(ws), [])

    def test_missing_page_reports_only_WS012(self):
        self.assertEqual(paper_ws.load(self.ws), {})
        self.assertEqual(self.codes(), ["WS012"])
        self.ws.mkdir(parents=True)
        self.assertEqual(self.codes(strict=True), ["WS012"])
        self.assertEqual(self.cli("check", self.ws.name), (1, "WS012 Không có WORKSPACE.md.\n"))

    def test_missing_required_reports_WS001(self):
        self.create()
        self.update(next_action='"  "')
        self.assertEqual(self.codes(), ["WS001"])

    def test_required_text_must_be_a_string(self):
        self.create()
        for key in ("title", "next_action"):
            for raw in ("123", "[a]"):
                with self.subTest(key=key, raw=raw):
                    self.update(**{key: raw})
                    self.assertEqual(self.codes(), ["WS001"])
            self.update(**{key: '"Bài"'})

    def test_missing_collection_warning_and_strict_error(self):
        self.create()
        lines = self.page.read_text(encoding="utf-8").splitlines(keepends=True)
        write_atomic(self.page, "".join(line for line in lines if not line.startswith("zotero_collection:")).encode())
        self.assertNotIn("zotero_collection", paper_ws.load(self.ws))
        self.assertEqual(self.codes(), ["WS010"])
        self.assertEqual(self.codes(strict=True), ["WS001"])

    def test_duplicate_lane_blocks_public_and_reports_WS011(self):
        self.create()
        text = self.page.read_text(encoding="utf-8")
        text = text.replace("lane: unpublished\n", "lane: unpublished\nlane: public\n")
        write_atomic(self.page, text.encode())
        self.assertEqual(paper_ws.lane_of(paper_ws.load(self.ws)), "unpublished")
        self.assertEqual(self.codes(), ["WS011"])
        with self.assertRaisesRegex(ValueError, "lane"):
            paper_ws.update_meta(self.ws, {"stage": "G1"})
        self.assertEqual(self.page.read_text(encoding="utf-8"), text)

    def test_duplicate_other_key_reports_WS011(self):
        self.create()
        text = self.page.read_text(encoding="utf-8")
        write_atomic(self.page, text.replace("stage: idea", "stage: idea\nstage: G1").encode())
        self.assertEqual(self.codes(), ["WS011"])

    def test_bad_stage_reports_WS002(self):
        self.create()
        self.update(stage="G5")
        self.assertEqual(self.codes(), ["WS002"])

    def test_lane_missing_defaults_unpublished(self):
        self.create()
        original = self.page.read_text(encoding="utf-8")
        for raw in (None, '"Public "', '"public "', "PUBLIC", "true", "1", "", "[public]"):
            with self.subTest(lane=raw):
                if raw is None:
                    text = original.replace("lane: unpublished\n", "")
                else:
                    text = set_front(original, {"lane": raw})
                write_atomic(self.page, text.encode())
                self.assertEqual(paper_ws.lane_of(paper_ws.load(self.ws)), "unpublished")
                expected = ["WS001", "WS003"] if raw in (None, "") else ["WS003"]
                self.assertEqual(self.codes(), expected)
        self.update(lane="public")
        self.assertEqual(paper_ws.lane_of(paper_ws.load(self.ws)), "public")
        self.assertEqual(self.codes(), [])

    def test_unclosed_front_and_non_string_lane_block_public(self):
        self.ws.mkdir(parents=True)
        write_atomic(self.page, b"---\nlane: public\n")
        for meta in (paper_ws.load(self.ws), None, True, {"lane": True}, {"lane": ["public"]}):
            with self.subTest(meta=meta):
                self.assertEqual(paper_ws.lane_of(meta), "unpublished")

    def test_yaml_round_trip(self):
        project = self.root / "O'Brien"
        project.mkdir()
        location = str(paper_paths.vault_path(project))
        title = 'Mô hình "SWAT": #1 tại O\'Brien \\ nhánh \\"mưa"\\'
        paper_ws.new_workspace(self.root, self.ws.name, title, "00123456", location)
        text = self.page.read_text(encoding="utf-8")
        meta, _ = parse_front(text)
        self.assertEqual(meta["title"], title)
        self.assertEqual(meta["project_root"], location)
        self.assertEqual(meta["zotero_collection"], "00123456")
        for key, value in (("title", title), ("project_root", location)):
            raw = next(line.split(": ", 1)[1] for line in text.splitlines() if line.startswith(key + ": "))
            self.assertEqual(json.loads(raw), value)

    def check_project_location(self, location):
        paper_ws.new_workspace(self.root, self.ws.name, "Bài", "AB0123XY", location)
        self.check_ignore_file()
        meta = paper_ws.load(self.ws)
        self.assertEqual(meta["project_root"], location)
        self.assertEqual(self.codes(), [])
        self.assertFalse((self.ws / "lab").exists())

    @unittest.skipUnless(paper_paths.os.name == "posix", "Đường dẫn POSIX trên WSL")
    def test_posix_project_root(self):
        self.check_project_location(self.root.as_posix())

    @unittest.skipUnless(paper_paths.os.name == "nt", "Đường dẫn gốc trên Windows")
    def test_windows_project_root(self):
        self.check_project_location(str(self.root))

    def test_project_root_is_stored(self):
        project = self.root / "dự án"
        project.mkdir()
        location = str(paper_paths.vault_path(project))
        self.check_project_location(location)
        self.assertEqual(paper_ws.lab_dir(self.ws, paper_ws.load(self.ws)), project / "lab")
        self.assertEqual(list(project.iterdir()), [])

    def test_invalid_project_root_WS006(self):
        self.create()
        for value in ("", "1", "[a]", ".", "scripts", "D:relative", f"'{self.page}'", f"'{self.root / 'missing'}'"):
            with self.subTest(value=value):
                self.update(project_root=value)
                self.assertEqual(self.codes(), ["WS006"])

    def test_no_project_root_creates_lab(self):
        self.create()
        self.assertNotIn("project_root", paper_ws.load(self.ws))
        for name in ("lab/HANDOFF.md", "lab/lab.json"):
            self.assertTrue((self.ws / name).is_file(), name)
        self.assertTrue((self.ws / "lab/gates").is_dir())

    def test_conflict_copy_stops(self):
        self.create()
        # Mô phỏng tệp Drive bằng cách đổi tên sau khi ghi.
        clean = self.ws / "draft/x.md"
        write_atomic(clean, b"# X\n")
        clean.rename(clean.with_name("x (1).md"))
        self.assertEqual(self.codes(), ["WS009"])
        (self.ws / "sources (2)").mkdir()
        self.assertEqual(self.codes(), ["WS009", "WS009"])

    def test_sibling_conflict_WS009(self):
        self.create()
        (self.ws.parent / "thu-1 (1)").mkdir()
        other = self.ws.parent / "other"
        other.mkdir()
        (other / "draft (1)").mkdir()
        self.assertEqual(self.codes(), ["WS009"])

    def test_bad_slug_rejected(self):
        for slug in ("", "A", "a_b", "-a", "a-", "a/b", "..", "a\\b", "-", "bài", "a" * 41,
                     "con", "prn", "aux", "nul", "com1", "com9", "lpt1", "lpt9"):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                paper_ws.new_workspace(self.root, slug, "Bài")
        self.assertFalse((self.root / "workspace").exists())

    def test_reject_bad_inputs_before_mkdir(self):
        file = self.root / "file"
        write_atomic(file, b"test")
        cases = {"title": ("", "  "), "collection": ("ABC", "abcdefgh", "AB12-345", "012345678"),
                 "project_root": ("", " ", ".", "scripts", "D:relative", str(file), str(self.root / "missing"))}
        for key, values in cases.items():
            for index, value in enumerate(values):
                with self.subTest(key=key, value=value):
                    args = {"title": "Bài", key: value}
                    root = self.root / f"{key}-{index}"
                    with self.assertRaises(ValueError):
                        paper_ws.new_workspace(root, self.ws.name, **args)
                    self.assertFalse(root.exists())

    def test_failed_lab_removes_only_new_workspace(self):
        self.ws.parent.mkdir()
        marker = self.ws.parent / ".git"
        marker.mkdir()
        with patch.object(lab_gates, "init_vault", side_effect=lab_gates.LabError("Git")), \
                self.assertRaises(lab_gates.LabError):
            self.create()
        self.assertEqual(list(self.ws.parent.iterdir()), [marker])

    def test_failed_final_write_cleans_tree_and_allows_retry(self):
        with patch.object(paper_paths, "write_atomic", side_effect=[None, None, PermissionError("ghi")]):
            with self.assertRaisesRegex(PermissionError, "ghi"):
                self.create()
        self.assertFalse(self.ws.exists())
        self.assertEqual(self.create(), self.ws)

    def test_existing_workspace_not_overwritten(self):
        self.create()
        write_atomic(self.page, b"# Ghi tay\n")
        with self.assertRaises(FileExistsError):
            self.create()
        self.assertEqual(self.page.read_bytes(), b"# Ghi tay\n")
        empty = self.ws.parent / "empty"
        empty.mkdir()
        with self.assertRaises(FileExistsError):
            paper_ws.new_workspace(self.root, "empty", "Bài")
        self.assertEqual(list(empty.iterdir()), [])

    def test_paper_id_must_match_folder(self):
        self.create()
        self.update(paper_id="other")
        self.assertEqual(self.codes(), ["WS004"])

    def test_bad_collection_key_WS005(self):
        self.create()
        for raw in ("ABCD123", "ABCD12345", "abcd1234", "ABC-1234", "12345678", "[ABCD1234]"):
            with self.subTest(raw=raw):
                self.update(zotero_collection=raw)
                self.assertEqual(self.codes(), ["WS005"])

    def test_empty_collection_warning_and_strict_error(self):
        paper_ws.new_workspace(self.root, self.ws.name, "Bài")
        self.assertIn('zotero_collection: ""', self.page.read_text(encoding="utf-8"))
        self.assertEqual(self.codes(), ["WS010"])
        self.assertEqual(self.codes(strict=True), ["WS001"])

    def test_reject_multiline_fields_before_creation(self):
        for field in ("title", "collection", "project_root"):
            for separator in ("\n", "\r", "\x0b", "\x0c", "\x85", "\u2028", "\u2029"):
                args = {"title": "Bài", field: "a" + separator + "lane: public"}
                with self.subTest(field=field, separator=separator), self.assertRaises(ValueError):
                    paper_ws.new_workspace(self.root, self.ws.name, **args)
                self.assertFalse(self.ws.exists())

    def test_workspace_path_validates_slug(self):
        self.assertEqual(paper_ws.workspace_path(self.root, self.ws.name), self.ws)
        for slug in ("..", "con", "a" * 41):
            with self.subTest(slug=slug), self.assertRaises(ValueError):
                paper_ws.workspace_path(self.root, slug)

    def test_list_workspaces_sorted_without_drive_copies(self):
        self.assertEqual(paper_ws.list_workspaces(self.root), [])
        self.create()
        first = paper_ws.new_workspace(self.root, "abc", "Bài")
        (self.ws.parent / "empty").mkdir()
        copy = self.ws.parent / "thu-1 (1)"
        copy.mkdir()
        write_atomic(copy / "WORKSPACE.md", self.page.read_bytes())
        self.assertEqual(paper_ws.list_workspaces(self.root), [first, self.ws])

    def test_local_lab_dir(self):
        self.create()
        self.assertEqual(paper_ws.lab_dir(self.ws, paper_ws.load(self.ws)), self.ws / "lab")

    def test_collection_of(self):
        self.assertEqual(paper_ws.collection_of({}), "")
        for value in (None, 12345678, ["ABCD1234"], "abcd1234", "ABCD123", "ABCD12345", "ABCD123!"):
            with self.subTest(value=value):
                self.assertEqual(paper_ws.collection_of({"zotero_collection": value}), "")
        self.assertEqual(paper_ws.collection_of({"zotero_collection": "0123456A"}), "0123456A")

    def test_update_meta_quotes_and_preserves_body(self):
        self.create()
        body = self.page.read_bytes().split(b"\n---\n", 1)[1]
        updates = {"notebook_id": "000123", "zotero_collection": "00123456",
                   "next_action": 'Đọc "Bài": #1 \\ O\'Brien'}
        self.assertIsNone(paper_ws.update_meta(self.ws, updates))
        meta = paper_ws.load(self.ws)
        self.assertEqual({key: meta[key] for key in updates}, updates)
        self.assertEqual(self.page.read_bytes().split(b"\n---\n", 1)[1], body)
        self.assertEqual(self.codes(), [])

    def test_update_meta_stops_at_drive_conflict(self):
        self.create()
        before = self.page.read_bytes()
        (self.ws / "draft (1)").mkdir()
        with self.assertRaises(FileExistsError):
            paper_ws.update_meta(self.ws, {"stage": "G2"})
        self.assertEqual(self.page.read_bytes(), before)

    def test_sources_cli_dry_run_and_errors(self):
        self.create()
        self.update(zotero_collection=f'"{ROOT_KEY}"')
        with patch("sources_api.default_json_fetch", failing_fetch):
            status, output = self.cli("sources", self.ws.name)
        self.assertEqual(status, 1)
        self.assertIn("Zotero", output)
        self.assertFalse((self.ws / "literature").exists())
        fake = FakeZotero(items={ROOT_KEY: [raw("ITEM0001")]})
        with patch("sources_api.default_json_fetch", fake):
            status, output = self.cli("sources", self.ws.name)
            self.assertEqual((status, (self.ws / "literature").exists()), (0, False))
            self.assertIn("@kITEM0001.md", output)
            self.assertEqual(self.cli("sources", self.ws.name, "--apply")[0], 0)
        self.assertTrue((self.ws / "literature" / "SOURCES.md").is_file())
        self.assertEqual(self.codes(), [])

    def test_new_keeps_sources_empty(self):
        self.create()
        self.assertEqual(list((self.ws / "sources").iterdir()), [])

    def test_check_source_codes(self):
        self.create()
        snapshot = self.ws / "sources" / "citekeys.json"
        write_atomic(snapshot, b"{")
        self.assertIn("WS014", self.codes())
        write_atomic(snapshot, dump_snapshot(Snapshot("ZZZZ9999", "abc", {})))
        self.assertEqual([c for c in self.codes() if c.startswith("WS01") and c != "WS010"], ["WS015", "WS016"])
        write_atomic(snapshot, dump_snapshot(Snapshot("AB0123XY", "abc", {})))
        (self.ws / "literature").mkdir()
        write_atomic(self.ws / "literature" / "SOURCES.md", b"<!-- generated by paper sources -->\nsync_id: abc\n")
        self.assertEqual(self.codes(), [])

    def cli(self, *argv):
        output = StringIO()
        with patch.object(paper_paths, "harness_root", return_value=self.root / ".harness"):
            with redirect_stdout(output), redirect_stderr(output):
                status = paper_ws.main(list(argv))
        return status, output.getvalue()

    def test_cli_check_exit_codes(self):
        self.assertEqual(self.cli("new", self.ws.name, "--title", "Bài")[0], 0)
        status, output = self.cli("check", self.ws.name)
        self.assertEqual(status, 0)
        self.assertEqual(output.splitlines(), ["WS010 Cảnh báo, chưa có khóa zotero_collection."])
        self.update(zotero_collection='"ABCD1234"')
        self.assertEqual(self.cli("check", self.ws.name), (0, ""))
        self.update(lane="PUBLIC")
        status, output = self.cli("check", self.ws.name)
        self.assertEqual(status, 1)
        self.assertEqual(output.splitlines(), ["WS003 lane thiếu hoặc sai, chặn mọi lệnh nb."])
        self.assertEqual(self.cli("check", "..")[0], 1)
        self.assertEqual(self.cli("new", self.ws.name, "--title", "Khác")[0], 1)


if __name__ == "__main__":
    unittest.main()
