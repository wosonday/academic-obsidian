# Nguồn Learning/.harness/tests/test_paths.py · 2026-12-19
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from lab_fixture import can_symlink

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import paper_paths as paths
from lab_check import build_parser


class PathTests(unittest.TestCase):
    @unittest.skipUnless(paths.os.name == "posix", "Chỉ đổi ổ đĩa sang dạng WSL trên POSIX")
    def test_lab_cli_windows_paths(self):
        raw = r"D:\x"
        parser = build_parser()
        for argv in (["init", raw], ["html", raw, "--project", raw], ["code", raw],
                     ["check", raw], ["hook", raw], ["gate", raw, "g1"], ["release", raw, "g1"],
                     ["snapshot", raw, "g1", "codex", raw]):
            with self.subTest(command=argv[0]):
                args = vars(parser.parse_args(argv))
                for key in {"project", "lab", "result_dir", "dest", "path"} & args.keys():
                    self.assertEqual(args[key], Path("/mnt/d/x"))

    def test_drive_conversion_keeps_relative_paths_local(self):
        windows, wsl = r"D:\học máy\a.html", "/mnt/d/học máy/a.html"
        for raw in (windows, Path(windows)):
            self.assertEqual(paths.to_wsl(raw), wsl)
        for platform, source, target in (("nt", wsl, windows), ("posix", windows, wsl)):
            with patch.object(paths.os, "name", platform):
                self.assertEqual(paths.local_path(source), target)
                self.assertEqual(paths.local_path("draft/a.html"), "draft/a.html")
                self.assertEqual(paths.local_path("D:relative"), "D:relative")

    def test_vault_with_dot_harness_and_workspace_round_trips(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp).resolve()
            for folder in (".harness", "workspace/demo"):
                local = root / folder / "a b.html"
                local.parent.mkdir(parents=True)
                local.touch()
                self.assertEqual(paths.file_uri(local), paths.vault_path(local).as_uri())
                mounted = Path("/mnt/d") / root.name / local.relative_to(root)
                windows = paths.vault_path(mounted)
                self.assertEqual(paths.to_wsl(windows), mounted.as_posix())
                self.assertEqual(paths.file_uri(mounted), f"file:///D:/{root.name}/{folder}/a%20b.html")

    def test_drive_relative_and_uri(self):
        self.assertEqual(paths.to_wsl("D:relative"), "D:relative")
        self.assertEqual(paths.file_uri(Path(r"D:\zz_paper_no_such_dir\a b.html")), "file:///D:/zz_paper_no_such_dir/a%20b.html")

    def test_failed_replace_preserves_original_and_cleans_temp(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            target = Path(tmp) / "data"
            target.write_bytes(b"original")
            with patch.object(paths.os, "replace", side_effect=PermissionError), self.assertRaises(PermissionError):
                paths.write_atomic(target, b"new")
            self.assertEqual(target.read_bytes(), b"original")
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_harness_root_uses_file(self):
        self.assertEqual(paths.harness_root(), ROOT)
        with patch.object(paths, "__file__", str(ROOT / "other/scripts/paper_paths.py")):
            with self.assertRaisesRegex(RuntimeError, r"\.harness"):
                paths.harness_root()

    def test_harness_root_rejects_other_folder_inside_harness(self):
        with patch.object(paths, "__file__", str(ROOT / "other/paper_paths.py")):
            with self.assertRaisesRegex(RuntimeError, "scripts"):
                paths.harness_root()

    def test_check_drive_target_and_siblings(self):
        for name in ("HOME (2).md", "HOME (1)", "paper (124).tar.gz"):
            with self.subTest(name=name), TemporaryDirectory(dir=ROOT) as tmp:
                copy = Path(tmp) / name
                with self.assertRaisesRegex(FileExistsError, "Drive"):
                    paths.check_drive(copy)
                if name.endswith(")"):
                    copy.mkdir()
                else:
                    copy.touch()
                with self.assertRaisesRegex(FileExistsError, "Drive"):
                    paths.check_drive(Path(tmp) / "HOME.md")

    def test_drive_conflicts_recursive(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            folder = root / "paper (1)"
            folder.mkdir()
            files = [folder / "HOME (2).md", root / "HOME (1)", root / "data (32).tar.gz"]
            for path in files + [folder / "ok.md", root / "HOME(2).md", root / "x (1) old", root / "x (A)"]:
                path.touch()
            self.assertEqual(paths.drive_conflicts(root), sorted([folder, *files]))
            self.assertTrue(all(path.exists() for path in files))

    @unittest.skipUnless(can_symlink(directory=True), "Không tạo được symlink thư mục")
    def test_drive_conflicts_follows_links_and_stops_at_cycle(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            tree = Path(tmp) / "workspace"
            tree.mkdir()
            target = Path(tmp) / "project"
            target.mkdir()
            link = tree / "bai"
            link.symlink_to(target, target_is_directory=True)
            (target / "back").symlink_to(tree, target_is_directory=True)
            (target / "draft (2)").mkdir()
            (target / "note (1).md").touch()
            self.assertEqual(paths.drive_conflicts(tree), [link / "draft (2)", link / "note (1).md"])

    def test_atomic_lf_no_bom(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            target = Path(tmp) / "HOME.md"
            paths.write_atomic(target, "\ufeffBài\r\nA\rB\n".encode())
            self.assertEqual(target.read_bytes(), "Bài\nA\nB\n".encode())
            self.assertEqual(list(target.parent.iterdir()), [target])

    def test_drive_conflict_stops_writes(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            target = Path(tmp) / "HOME.md"
            conflict = target.with_name("HOME (1).md")
            target.write_bytes(b"old")
            with self.assertRaisesRegex(FileExistsError, "Drive"):
                paths.write_atomic(conflict, b"new")
            self.assertFalse(conflict.exists())
            conflict.write_bytes(b"copy")
            with self.assertRaisesRegex(FileExistsError, "Drive"):
                paths.write_atomic(target, b"new")
            self.assertEqual(target.read_bytes(), b"old")
            self.assertEqual(conflict.read_bytes(), b"copy")

    def test_local_path_rejects_unc_and_keeps_backslash_mnt(self):
        for unc in (r"\\server\share", "//server/share", r"\\?\C:\study", r"\\.\pipe\x", r"\/server/share"):
            for platform in ("nt", "posix"):
                with self.subTest(unc=unc, platform=platform), patch.object(paths.os, "name", platform):
                    self.assertTrue(paths.is_unc(unc))
                    with self.assertRaises(ValueError):
                        paths.local_path(unc)
        with patch.object(paths.os, "name", "nt"):
            self.assertEqual(paths.local_path(r"\mnt\d\foo"), r"\mnt\d\foo")
            self.assertEqual(paths.local_path("/mnt/d/foo"), r"D:\foo")

    def test_is_link_like_reparse_point_and_missing(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            file = root / "note.md"
            file.touch()
            self.assertFalse(paths.is_link_like(file))
            self.assertFalse(paths.is_link_like(root / "missing"))
            with patch.object(paths.os, "lstat", return_value=SimpleNamespace(st_file_attributes=0x400)):
                self.assertTrue(paths.is_link_like(file))
            with patch.object(paths.os, "lstat", return_value=SimpleNamespace(st_file_attributes=0x10)):
                self.assertFalse(paths.is_link_like(file))
            if can_symlink(directory=False):
                link = root / "link.md"
                link.symlink_to(file)
                self.assertTrue(paths.is_link_like(link))
