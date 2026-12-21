"""Kiểm chính sách Git trên dự án tạm, không chạy Git trên vault thật."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from lab_fixture import ROOT, init_test_repo

sys.path.insert(0, str(ROOT / "scripts"))

import lab_gates
import paper_ws
from paper_paths import write_atomic


class GitPolicyTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(TemporaryDirectory(dir=ROOT))).resolve()
        self.project = self.repo / "workspace" / "bài mẫu"
        self.project.mkdir(parents=True)
        self.lab = self.project / "lab"

    def test_nearest_repo_with_file_or_directory(self):
        (self.repo / ".git").mkdir()
        (self.repo / ".harness" / ".git").mkdir(parents=True)
        self.assertEqual(lab_gates.git_repo_of(self.lab), self.repo)
        (self.project / ".git").touch()
        self.assertEqual(lab_gates.git_repo_of(self.lab), self.project)

    def test_no_repo_needs_no_git(self):
        with patch.object(lab_gates, "git_repo_of", return_value=None), \
                patch.object(lab_gates, "is_git_ignored") as ignored:
            self.assertEqual(lab_gates.init_vault(self.project), self.lab)
            ignored.assert_not_called()

    def test_both_directories_required(self):
        (self.repo / ".git").mkdir()
        for exposed in (self.project, self.lab):
            with self.subTest(exposed=exposed), patch.object(
                    lab_gates, "is_git_ignored", side_effect=lambda repo, path, **kw: path != exposed):
                with self.assertRaisesRegex(lab_gates.LabError, r"\.gitignore"):
                    lab_gates.init_vault(self.project)
                self.assertFalse(self.lab.exists())

    def test_command_and_exit_status(self):
        write_atomic(self.repo / ".gitignore", b"*\n")
        path = "workspace/bài mẫu/lab".encode()
        for status, expected in ((0, True), (1, False)):
            record = b".gitignore\0" + b"1\0*\0" + path + b"\0"
            run = Mock(side_effect=[subprocess.CompletedProcess([], status, record if not status else b""),
                                    subprocess.CompletedProcess([], 0, b"")])
            result = lab_gates.is_git_ignored(self.repo, self.lab, _exec=run, _which=lambda name: name)
            self.assertIs(result, expected)
            first = run.call_args_list[0]
            self.assertEqual(first.args[0][-5:], ["check-ignore", "-v", "-z", "--no-index", "--stdin"])
            self.assertEqual(first.kwargs["input"], path + b"\0")
            for call in run.call_args_list:
                self.assertIn("core.excludesFile=" + os.devnull, call.args[0])
                env = call.kwargs["env"]
                self.assertEqual(env["GIT_CONFIG_GLOBAL"], os.devnull)
                self.assertEqual(env["GIT_CONFIG_SYSTEM"], os.devnull)
                self.assertEqual(env["GIT_CONFIG_NOSYSTEM"], "1")
                self.assertEqual(call.kwargs["timeout"], 20)

    def test_ignore_requires_valid_source_pattern_and_clean_index(self):
        write_atomic(self.repo / ".gitignore", b"*\n")
        path = "workspace/bài mẫu/lab".encode()
        for src, pattern, tracked in ((b".git/info/exclude", b"*", b""), (b"../.gitignore", b"*", b""),
                                      (b".gitignore", b"!lab", b""), (b".gitignore", b"*", b"file\0")):
            with self.subTest(src=src, pattern=pattern, tracked=tracked):
                record = b"\0".join([src, b"1", pattern, path, b""])
                run = Mock(side_effect=[subprocess.CompletedProcess([], 0, record),
                                        subprocess.CompletedProcess([], 0, tracked)])
                self.assertFalse(lab_gates.is_git_ignored(self.repo, self.lab, _exec=run, _which=str))

    def test_missing_git_or_outside_repo(self):
        run = Mock()
        for path, git in ((self.lab, None), (self.repo / ".." / "khac", "git")):
            with self.subTest(path=path), self.assertRaisesRegex(lab_gates.LabError, r"\.gitignore"):
                lab_gates.is_git_ignored(self.repo, path, _exec=run, _which=lambda name: git)
        run.assert_not_called()

    def test_process_errors(self):
        for failure in (128, -1, PermissionError(), subprocess.TimeoutExpired("git", 20)):
            run = (Mock(return_value=subprocess.CompletedProcess([], failure))
                   if isinstance(failure, int) else Mock(side_effect=failure))
            with self.subTest(failure=failure), self.assertRaisesRegex(lab_gates.LabError, r"\.gitignore"):
                lab_gates.is_git_ignored(self.repo, self.lab, _exec=run, _which=lambda name: name)

    def real_repo(self):
        return init_test_repo(self, self.repo)

    def test_info_exclude_alone_is_insufficient(self):
        self.real_repo()
        write_atomic(self.repo / ".git/info/exclude", b"/workspace/*\n")
        self.assertFalse(lab_gates.is_git_ignored(self.repo, self.project))

    def test_global_excludes_alone_are_insufficient(self):
        git = self.real_repo()
        excludes = self.repo / "global-ignore"
        write_atomic(excludes, b"/workspace/*\n")
        config = self.repo / "global-config"
        git("config", "--file", str(config), "core.excludesFile", excludes.as_posix())
        with patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(config)):
            git("check-ignore", "-q", "workspace/bài mẫu")
            self.assertFalse(lab_gates.is_git_ignored(self.repo, self.project))

    def test_future_directory_and_negation(self):
        self.real_repo()
        write_atomic(self.project / ".gitignore", b"lab/\n")
        self.assertFalse(self.lab.exists())
        self.assertTrue(lab_gates.is_git_ignored(self.repo, self.lab, expect_dir=True))
        write_atomic(self.project / ".gitignore", b"*\n!lab/\n")
        with self.assertRaises(lab_gates.LabError):
            lab_gates.init_vault(self.project)
        self.assertFalse(self.lab.exists())

    def test_tracked_descendant_blocks_init(self):
        git = self.real_repo()
        note = self.project / "draft" / "note.md"
        note.parent.mkdir()
        note.touch()
        git("add", "--", note.relative_to(self.repo).as_posix())
        write_atomic(self.repo / ".gitignore", b"/workspace/*\n")
        with self.assertRaises(lab_gates.LabError):
            lab_gates.init_vault(self.project)
        self.assertFalse(self.lab.exists())

    def test_linked_worktree(self):
        git = self.real_repo()
        write_atomic(self.repo / ".gitignore", b"/workspace/*\n")
        git("add", "--", ".gitignore")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "test")
        linked = self.repo / "linked"
        result = git("worktree", "add", "--detach", str(linked), check=False)
        if result.returncode:
            self.skipTest(result.stderr.decode(errors="replace"))
        self.assertTrue((linked / ".git").is_file())
        project = linked / "workspace" / "bai"
        project.mkdir(parents=True)
        self.assertTrue(lab_gates.init_vault(project).is_dir())
        write_atomic(linked / ".gitignore", b"")
        write_atomic(self.repo / ".git/info/exclude", b"workspace/*\n")
        self.assertFalse(lab_gates.is_git_ignored(linked, project))

    def test_inherited_git_paths_do_not_redirect_check(self):
        self.real_repo()
        # Một hook có thể truyền biến môi trường trỏ sang cây khác.
        other = self.repo / "khac"
        other.mkdir()
        write_atomic(other / ".gitignore", b"*\n")
        with patch.dict(os.environ, GIT_DIR=str(self.repo / ".git"), GIT_WORK_TREE=str(other)):
            self.assertFalse(lab_gates.is_git_ignored(self.repo, self.lab))

    def test_real_git_local_ignore(self):
        self.real_repo()
        write_atomic(self.project / ".gitignore", b"*\n")
        self.assertTrue(lab_gates.init_vault(self.project).is_dir())

    def test_real_git_root_ignore(self):
        self.real_repo()
        write_atomic(self.repo / ".gitignore", b"/workspace/*/\n")
        self.assertTrue(lab_gates.init_vault(self.project).is_dir())

    def test_real_git_missing_or_partial_ignore(self):
        self.real_repo()
        for rule in (b"", b"lab\n", b"*\n!lab\n"):
            with self.subTest(rule=rule):
                write_atomic(self.project / ".gitignore", rule)
                with self.assertRaisesRegex(lab_gates.LabError, r"\.gitignore"):
                    lab_gates.init_vault(self.project)
                self.assertFalse(self.lab.exists())

    def test_real_git_new_workspace_without_root_ignore(self):
        self.real_repo()
        ws = paper_ws.new_workspace(self.repo, "bai-mau", "Bài mẫu")
        for name in ("lab/HANDOFF.md", "WORKSPACE.md", ".gitignore"):
            self.assertTrue((ws / name).is_file())
            self.assertTrue(lab_gates.is_git_ignored(self.repo, ws / name))
