"""Các lỗi metadata, giới hạn ghi và bản sao Drive sau rà soát."""
from pathlib import Path
import os
import sys
import unittest
from unittest.mock import patch

from lab_fixture import ROOT, can_symlink, temporary_project

sys.path.insert(0, str(ROOT / "scripts"))
import paper_front
import paper_home
import paper_paths
import paper_ws


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)
        self.ws = self.root / "workspace" / "bai"
        self.ws.mkdir(parents=True)
        self.page = self.ws / "WORKSPACE.md"

    def metadata(self, lines):
        text = f"---\ntitle: Bài\n{lines}\n---\nlane : body\n"
        self.page.write_text(text, encoding="utf-8")
        return paper_ws.load(self.ws)

    def codes(self):
        return {line.split()[0] for line in paper_ws.check_workspace(self.ws)}

    def test_lane_states(self):
        for value in ("public", "unpublished"):
            meta = self.metadata(f"lane: {value}")
            self.assertEqual(paper_ws.lane_state(meta), value)
            self.assertEqual(paper_ws.lane_state({"lane": value}), "invalid")
        for meta in ({}, {"lane": "PUBLIC"}, {"lane": ["public"]}, {"lane": None}):
            self.assertEqual(paper_ws.lane_state(meta), "invalid")
        clean = self.metadata("lane: public")
        self.assertEqual(paper_ws.lane_state(clean, ["bất kỳ lỗi nào"]), "invalid")
        self.assertEqual(paper_ws.lane_state(self.metadata("lane: 'public'")), "public")
        self.assertEqual(paper_ws.lane_state(self.metadata("lane: public # x")), "invalid")
        for last in ("unpublished", "public"):
            meta = self.metadata("lane: public\nlane: " + last)
            self.assertEqual(paper_ws.lane_state(meta), "invalid")
            self.assertEqual(paper_ws.lane_of(meta), "unpublished")
            self.assertIn("WS011", self.codes())
        dup_other = self.metadata("lane: public\nstage: idea\nstage: G1")
        self.assertEqual(paper_ws.lane_state(dup_other), "invalid")

    def test_ambiguous_lane(self):
        for bad in ('"lane": public', "lane : public", " lane: public", "lane : unpublished",
                    "\tlane: public", "lane:\tpublic", "l\u0430ne: unpublished",
                    "la\u200bne: unpublished", '"l\\u0061ne": unpublished',
                    '{"l\\u0061ne": unpublished}'):
            with self.subTest(bad=bad):
                meta = self.metadata(f"lane: public\n{bad}")
                self.assertEqual(meta["title"], "Bài")
                errors = [s for s in paper_ws.check_workspace(self.ws) if s.startswith("WS013 ")]
                self.assertEqual(len(errors), 1)
                self.assertIn("4", errors[0])
                self.assertEqual(paper_ws.lane_state(meta), "invalid")
                self.assertEqual(paper_ws.lane_of(meta), "unpublished")
                problems = paper_front.front_problems(self.page.read_text(encoding="utf-8"))
                self.assertEqual(paper_ws.lane_state(meta, problems), "invalid")

    def test_only_malformed_front_lines(self):
        meta = self.metadata("lane: public\n# lane : x\n\ntags:\n  - x\n  - y\nbox:\n  a: b\n  tiếp\nbad key: a\n?\n")
        problems = paper_front.front_problems(self.page.read_text(encoding="utf-8"))
        self.assertEqual(len(problems), 2)
        self.assertEqual(paper_ws.lane_state(meta, problems), "invalid")
        self.assertEqual(sum(s.startswith("WS013") for s in paper_ws.check_workspace(self.ws)), 2)

    def test_lane_bypass_payloads_fail_closed(self):
        payloads = [
            "---\ntitle: Bài\nlane: public\nbox:\n lane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\nnote: |\n  lane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\nnote: >\n  lane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\n- a\n lane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\ntags:\n  - a\n  lane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\nmeta:\n  {lane: unpublished}\n---\n",
            '---\ntitle: Bài\nlane: public\nmeta:\n  {"l\\u0061ne": unpublished}\n---\n',
            "---\ntitle: Bài\nlane: public\nbox:\n  title: Khác\n---\n",
            "---\ntitle: Bài\nlane: public\n\t---\nlane: unpublished\n---\n",
            "---\ntitle: Bài\nlane: public\n  ---\n# Thân\n",
            "  ---\ntitle: Bài\nlane: public\n---\n",
            "\t---\ntitle: Bài\nlane: public\n---\n",
            "---\ntitle: Bài\nlane: public\nNội dung thân bài.\n---\n",
            "---\ntitle: Bài\nNội dung thân bài.\nlane: public\n---\n",
            "---\ntitle: Bài\n# ghi chú\x0blane: public\n---\n",
            "---\ntitle: Bài\nnote: ok\x0blane: public\n---\n",
            "---\ntitle: Bài\nlane: public\nnote: ok\u2028x\n---\n",
        ]
        for text in payloads:
            with self.subTest(text=repr(text)):
                self.page.write_text(text, encoding="utf-8")
                meta = paper_ws.load(self.ws)
                self.assertEqual(paper_ws.lane_state(meta), "invalid")
                self.assertEqual(paper_ws.lane_of(meta), "unpublished")
                self.assertTrue(paper_front.front_problems(text))
                with self.assertRaises(ValueError):
                    paper_ws.update_meta(self.ws, {"stage": "G1"})
                self.assertEqual(self.page.read_text(encoding="utf-8"), text)

    def test_bounded_integer(self):
        for raw in ("²", "١", "9" * 19, "9" * 5000):
            self.assertEqual(paper_front.parse_front(f"---\nn: {raw}\n---")[0]["n"], raw)
        self.assertEqual(paper_front.parse_front("---\nn: " + "9" * 18 + "\n---")[0]["n"], 10**18 - 1)

    def test_lab_dir_rejects_invalid_project(self):
        for value in (None, "", "  ", [], 1, ".", "relative", "D:relative",
                      r"\\server\share", "//server/share", r"\\?\C:\study", r"\mnt\d\foo"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "^project_root không hợp lệ$"):
                paper_ws.lab_dir(self.ws, {"project_root": value})
        with patch.object(paper_paths.os, "name", "nt"):
            for value in (r"\\server\share", "//server/share", r"\\?\C:\study", r"\mnt\d\foo"):
                with self.subTest(nt_value=value):
                    self.assertFalse(paper_ws._valid_project(value))
                    with self.assertRaisesRegex(ValueError, "^project_root không hợp lệ$"):
                        paper_ws.lab_dir(self.ws, {"project_root": value})
        for raw in ('""', '"   "', '[]', '1', r'"\\\\server\\share"', '"//server/share"', r'"\\\\?\\C:\\study"'):
            self.metadata("project_root: " + raw)
            self.assertIn("WS006", self.codes())
        self.assertEqual(paper_ws.lab_dir(self.ws, {}), self.ws / "lab")

    def test_deadline_and_backend(self):
        for deadline in ("2026-02-29", "2024-2-01", "0000-01-01", "20260201", '""', "[x]"):
            with self.subTest(deadline=deadline):
                self.metadata("deadline: " + deadline + "\nnotebook_backend: wrong")
                self.assertTrue({"WS007", "WS008"} <= self.codes())
        for backend in ("nlm", "google-mcp"):
            self.metadata(f'deadline: " 2024-02-29 "\nnotebook_backend: {backend}')
            self.assertFalse({"WS007", "WS008"} & self.codes())

    def test_home_one_read_and_visible_warning(self):
        self.metadata("lane: public")
        notes = self.root / "HOME-GHI-CHU.md"
        notes.write_bytes(b"ghi rieng\r\n")
        with patch.object(paper_ws, "_read_meta", wraps=paper_ws._read_meta) as read:
            self.assertTrue(paper_home.write_home(self.root))
            self.assertEqual(read.call_count, 1)
        lines = (self.root / "HOME.md").read_text(encoding="utf-8").splitlines()
        warning = lines[lines.index("# Theo dõi bài viết") + 1]
        self.assertTrue(warning.startswith("> "))
        for word in ("tự sinh", "mất", "paper home", "HOME-GHI-CHU.md"):
            self.assertIn(word, warning)
        self.assertTrue(paper_home.write_home(self.root))
        self.assertEqual(notes.read_bytes(), b"ghi rieng\r\n")


class PathFixTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)

    def test_root_drive_names(self):
        for name in ("HOME (1).md", "HOME.md (1)", "CLAUDE.md (1)", "AGENTS.md (1)",
                     ".harness (1)", "workspace (1)"):
            with self.subTest(name=name):
                self.assertTrue(paper_home._root_copy(name))
                copy = self.root / name
                copy.touch()
                with self.assertRaisesRegex(FileExistsError, "Drive"):
                    paper_ws.new_workspace(self.root, "bai", "Bài")
                copy.unlink()
        for name in ("HOME (1) ghi chu.md", "workspace (x)", "HOME-GHI-CHU.md", "bai (1).md"):
            self.assertFalse(paper_home._root_copy(name))

    def test_inside_checks_components(self):
        base = self.root / "lab"
        self.assertEqual(paper_paths.resolve_inside(base, base / "file"), base / "file")
        for path in (base / ".." / "x", self.root / "lab2"):
            with self.assertRaises(ValueError):
                paper_paths.resolve_inside(base, path)

    @unittest.skipUnless(can_symlink(directory=True), "Không tạo được symlink")
    def test_workspace_link_escape(self):
        outside = self.root / "outside"
        outside.mkdir()
        page = outside / "WORKSPACE.md"
        page.write_bytes(b"---\nstage: idea\n---\n")
        base = self.root / "workspace"
        base.mkdir()
        ws = base / "bai"
        ws.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            paper_paths.resolve_inside(base, ws)
        with self.assertRaises(ValueError):
            paper_ws.workspace_path(self.root, "bai")
        with self.assertRaises(ValueError):
            paper_ws.update_meta(ws, {"stage": "G1"})
        self.assertIn(b"idea", page.read_bytes())
        ws.unlink()
        base.rmdir()
        base.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            paper_ws.new_workspace(self.root, "moi", "Bài")
        self.assertFalse((outside / "moi").exists())

    @unittest.skipUnless(can_symlink(directory=False), "Không tạo được symlink")
    def test_page_link_escape_and_broken_link(self):
        ws = self.root / "workspace" / "bai"
        ws.mkdir(parents=True)
        outside = self.root / "note"
        outside.write_bytes(b"---\nstage: idea\n---\n")
        page = ws / "WORKSPACE.md"
        page.symlink_to(outside)
        with self.assertRaises(ValueError):
            paper_ws.update_meta(ws, {"stage": "G1"})
        self.assertTrue(page.is_symlink())
        outside.unlink()
        self.assertEqual(paper_paths.drive_conflicts(ws), [])

    def test_drive_walk_reports_read_failure(self):
        with patch.object(os, "scandir", side_effect=PermissionError("denied")):
            with self.assertRaisesRegex(RuntimeError, "Drive"):
                paper_paths.drive_conflicts(self.root)

    def test_atomic_fsync_before_replace(self):
        events = []
        replace = os.replace

        def synced(fd):
            events.append(os.fstat(fd).st_size)

        def replaced(source, target):
            events.append("replace")
            replace(source, target)

        with patch.object(os, "fsync", synced), patch.object(os, "replace", replaced):
            paper_paths.write_atomic(self.root / "file", b"abc")
        self.assertEqual(events, [3, "replace"])

    @unittest.skipUnless(can_symlink(directory=False), "Không tạo được symlink")
    def test_internal_page_symlink_rejected_for_read_and_write(self):
        ws = self.root / "workspace" / "bai"
        ws.mkdir(parents=True)
        paper = ws / "PAPER.md"
        paper.write_bytes(b"---\nlane: public\nstage: idea\n---\n# PAPER\n")
        (ws / "WORKSPACE.md").symlink_to(paper)
        self.assertEqual(paper_ws.load(ws), {})
        self.assertEqual(paper_ws.list_workspaces(self.root), [])
        self.assertEqual(paper_ws.check_workspace(ws), ["WS012 Không có WORKSPACE.md."])
        with self.assertRaises(ValueError):
            paper_ws.update_meta(ws, {"stage": "G1"})
        self.assertIn(b"idea", paper.read_bytes())

    def test_junction_like_links_blocked_across_workspace_and_home(self):
        ws = paper_ws.new_workspace(self.root, "bai", "Bài", "AB0123XY")
        report = ws / "lab/reports/r1/report.html"
        report.parent.mkdir(parents=True)
        report.write_text("ok", encoding="utf-8")
        with patch.object(paper_paths, "is_link_like", lambda p: p == ws):
            with self.assertRaises(ValueError):
                paper_ws.workspace_path(self.root, "bai")
            with self.assertRaises(ValueError):
                paper_ws.update_meta(ws, {"stage": "G1"})
            self.assertEqual(paper_ws.load(ws), {})
            self.assertEqual(paper_ws.list_workspaces(self.root), [])
        with patch.object(paper_paths, "is_link_like", lambda p: p == ws / "lab"):
            with self.assertRaises(ValueError):
                paper_ws.lab_dir(ws, {})
            self.assertEqual(paper_home._latest_html(ws, paper_ws.load(ws), []), "-")
        with patch.object(paper_paths, "is_link_like", lambda p: p == report):
            self.assertEqual(paper_home._latest_html(ws, paper_ws.load(ws), []), "-")
        with patch.object(paper_paths, "is_link_like", lambda p: p == ws / "WORKSPACE.md"):
            with self.assertRaises(ValueError):
                paper_ws.update_meta(ws, {"stage": "G1"})
            self.assertEqual(paper_ws.load(ws), {})

    def test_dict_copy_of_load_never_grants_public_lane(self):
        ws = paper_ws.new_workspace(self.root, "bai", "Bài", "AB0123XY")
        paper_ws.update_meta(ws, {"lane": "public"})
        meta = paper_ws.load(ws)
        self.assertEqual(paper_ws.lane_state(meta), "public")
        self.assertEqual(paper_ws.lane_of(meta), "public")
        copied = dict(meta)
        self.assertEqual(paper_ws.lane_state(copied), "invalid")
        self.assertEqual(paper_ws.lane_of(copied), "unpublished")
        page = ws / "WORKSPACE.md"
        page.write_text(page.read_text(encoding="utf-8").replace("lane: \"public\"", "lane: unpublished\nlane: public"),
                        encoding="utf-8")
        broken = paper_ws.load(ws)
        self.assertEqual(paper_ws.lane_state(broken), "invalid")
        self.assertEqual(paper_ws.lane_state(dict(broken)), "invalid")
        self.assertEqual(paper_ws.lane_of(dict(broken)), "unpublished")

    def test_update_meta_checks_parent_drive_copies_and_preserves_second_hr(self):
        ws = paper_ws.new_workspace(self.root, "bai", "Bài", "AB0123XY")
        page = ws / "WORKSPACE.md"
        extra = "\n---\nPhần sau đường kẻ ngang.\n"
        page.write_text(page.read_text(encoding="utf-8") + extra, encoding="utf-8")
        paper_ws.update_meta(ws, {"stage": "G1"})
        self.assertTrue(page.read_text(encoding="utf-8").endswith(extra))
        before = page.read_bytes()
        for conflict in (ws.parent / "bai (1)", self.root / "workspace (1)"):
            with self.subTest(conflict=conflict):
                conflict.mkdir()
                with self.assertRaisesRegex(FileExistsError, "Drive"):
                    paper_ws.update_meta(ws, {"stage": "G2"})
                self.assertEqual(page.read_bytes(), before)
                conflict.rmdir()
