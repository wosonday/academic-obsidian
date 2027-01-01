# Nguồn Learning/.harness/tests/test_lint.py · 2026-12-19
from contextlib import redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab_fixture import init_test_repo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lint_harness import REQUIRED, check_content, lint, main
from paper_paths import write_atomic


class LintTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.issues = lint(ROOT)

    def test_harness_clean(self):
        self.assertEqual(self.issues, [])

    def git_tree(self):
        vault = Path(self.enterContext(TemporaryDirectory(dir=ROOT)))
        root = vault / ".harness"
        root.mkdir()
        return root

    def git_issues(self, root):
        return [issue for issue in lint(root) if issue.code.startswith("GIT")]

    def test_git_rules_required_only_in_parent_repo(self):
        root = self.git_tree()
        (root / ".git").mkdir()
        self.assertEqual(self.git_issues(root), [])
        (root.parent / ".git").mkdir()
        with patch("shutil.which", return_value=None):
            issues = self.git_issues(root)
        self.assertEqual({issue.code for issue in issues}, {"GIT001", "GIT002", "GIT004"})
        for code, rule in (("GIT001", "/workspace/*"), ("GIT002", "* text=auto eol=lf"),
                           ("GIT004", "/HOME.md"), ("GIT004", "/HOME-GHI-CHU.md")):
            self.assertTrue(any(i.code == code and rule in i.message for i in issues))

    home_rules = b"/HOME.md\n/HOME-GHI-CHU.md\n"

    def policy_tree(self):
        root = self.git_tree()
        (root.parent / ".git").touch()
        self.enterContext(patch("shutil.which", return_value=None))
        write_atomic(root.parent / ".gitattributes", b"* text=auto eol=lf\n")
        write_atomic(root.parent / ".gitignore", b"/workspace/*\n" + self.home_rules)
        return root

    def test_git_exact_lines_and_whitespace(self):
        root = self.policy_tree()
        ignore = root.parent / ".gitignore"
        for good in (b"/workspace/*  \r\n", b"/workspace/*\n/workspace/*/\n", b"!*\n/workspace/*\n"):
            write_atomic(ignore, good + self.home_rules)
            self.assertEqual(self.git_issues(root), [])
        for bad in (b" /workspace/*\n", b"/workspace/*/\n", b"/workspace/*\\ \n", b"# /workspace/*\n"):
            with self.subTest(rule=bad):
                write_atomic(ignore, bad + self.home_rules)
                self.assertEqual([i.code for i in self.git_issues(root)], ["GIT001"])

    def test_git_later_negations(self):
        root = self.policy_tree()
        for rule in (b"!/workspace/a", b"!workspace/x", b"!*.pdf"):
            with self.subTest(rule=rule):
                write_atomic(root.parent / ".gitignore", self.home_rules + b"/workspace/*\n/workspace/*/\n" + rule)
                self.assertEqual([i.code for i in self.git_issues(root)], ["GIT001"])

    def test_git_both_home_rules_required(self):
        root = self.policy_tree()
        for rule in self.home_rules.splitlines():
            write_atomic(root.parent / ".gitignore", b"/workspace/*\n/workspace/*/\n" + rule)
            self.assertEqual([i.code for i in self.git_issues(root)], ["GIT004"])

    def test_git_lf_variants_and_override(self):
        root = self.policy_tree()
        attrs = root.parent / ".gitattributes"
        for line in (b"* text=auto eol=lf", b"* text eol=lf"):
            write_atomic(attrs, b"* eol=crlf\n  " + line + b" \r\n*.zip binary\n")
            self.assertEqual(self.git_issues(root), [])
        for bad in (b"* text eol=lf extra", b"* text eol=lf\n* eol=crlf",
                    b"* text eol=lf\n* -eol", b"* text=auto eol=lf\n*\t!eol"):
            with self.subTest(rule=bad):
                write_atomic(attrs, bad)
                self.assertEqual([i.code for i in self.git_issues(root)], ["GIT002"])

    def test_git_index_private_paths(self):
        for name in ("workspace/x/draft.md", "WorkSpace/a.md", "home.MD", "Home-Ghi-Chu.md"):
            with self.subTest(name=name):
                root = self.git_tree()
                vault = root.parent
                git = init_test_repo(self, vault)
                path = vault / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
                git("add", "--", name)
                write_atomic(vault / ".gitignore", b"/workspace/*\n/workspace/*/\n" + self.home_rules)
                write_atomic(vault / ".gitattributes", b"* text=auto eol=lf\n")
                with patch.dict(os.environ, GIT_INDEX_FILE=str(vault / "other-index")):
                    self.assertEqual([i.code for i in self.git_issues(root)], ["GIT003"])

    def test_git_checks_effective_rules(self):
        root = self.git_tree()
        vault = root.parent
        init_test_repo(self, vault)
        write_atomic(vault / ".gitattributes", b"* text=auto eol=lf\n")
        rules = b"/workspace/*\n/workspace/*/\n" + self.home_rules
        write_atomic(vault / ".gitignore", rules)
        self.assertEqual(self.git_issues(root), [])
        for rule, code in ((b"!/HOME.md", "GIT004"), (b"!HOME-GHI-CHU.md", "GIT004"),
                           (b"!_lint_probe.md", "GIT001"), (b"!_lint_probe/\n!x.md", "GIT001")):
            with self.subTest(rule=rule):
                write_atomic(vault / ".gitignore", rules + rule + b"\n")
                self.assertEqual([i.code for i in self.git_issues(root)], [code])

    def test_secret_in_verified_history(self):
        prefix = "# Journal\n" + "sk-proj-" + "x" * 35 + "\n"
        with patch("lint_harness.TASK0_BYTES", len(prefix.encode())), \
                patch("lint_harness.TASK0_SHA256", hashlib.sha256(prefix.encode()).hexdigest()):
            issues = check_content("BUILD-LOG.md", prefix + "\nSuite\n")
        self.assertEqual([(i.code, i.line) for i in issues], [("SEC001", 2)])

    def test_public_task_zero(self):
        prefix = (ROOT / "BUILD-LOG.md").read_bytes().split(b"\n\n## Task 1")[0].decode()
        self.assertEqual(check_content("docs/history.md", prefix), [])
        for label in ("<notebook-thử>", "<nguồn-thử>", "TEST0001", "ITEM9999"):
            self.assertIn(label, prefix)

    def bad_file(self, name, text, code, *, replace=False):
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp) / ".harness"
            for rel in REQUIRED | {"BUILD-LOG.md"}:
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / rel, root / rel)
            self.assertEqual(lint(root), [])
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                path.unlink()
            elif replace:
                path.write_bytes(text.encode())
            else:
                with path.open("ab") as stream:
                    stream.write(text.encode())
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(main(["--root", str(root)]), 1)
            self.assertIn(name + ":", output.getvalue())
            self.assertIn(code, output.getvalue())
            return output.getvalue()

    def test_absolute_paths(self):
        for name, path in (("rules/new.md", r"D:\data"), ("scripts/config.py", "C:/data"),
                           ("hooks/session", "/mnt/d/data"), ("lib/other.sh", "/home/nguyen/data"),
                           ("scripts/lint_harness.py", "/mnt/z/example")):
            with self.subTest(name=name):
                self.assertIn("PLINT003", {i.code for i in check_content(name, "# " + path)})
        self.assertEqual(check_content("tests/test_demo.py", r"D:\data"), [])
        self.assertEqual(check_content("scripts/demo.py", "https://example.org /usr/bin:/bin"), [])

    def test_skip_generated_directories(self):
        with TemporaryDirectory(dir=ROOT) as tmp:
            root = Path(tmp)
            for folder in ("__pycache__", ".git", ".venv"):
                path = root / "sub" / folder / "binary"
                path.parent.mkdir(parents=True)
                path.write_bytes(b"\xff")
            self.assertFalse([i for i in lint(root) if i.code == "IO001"])

    def test_secrets_and_worker_routes(self):
        for prefix in ("nvapi-", "sk-ant-api", "sk-proj-", "AIza"):
            with self.subTest(prefix=prefix):
                secret = prefix + "x" * 35
                issues = check_content("scripts/new.py", f'key = "{secret}"')
                self.assertEqual([i.code for i in issues], ["SEC001"])
                self.assertNotIn(secret, issues[0].message)
        for route in ("opencode-go/" + "demo", "opencode/" + "deepseek-test",
                      "nvidia-demo/" + "test", "owner: " + "worker-fast", "TPL=" + "worker-mid"):
            with self.subTest(route=route):
                self.assertIn("TRIAD001", {i.code for i in check_content("rules/new.md", route)})

    def test_secret_redacted_in_link_error(self):
        secret = "sk-proj-" + "x" * 30
        output = self.bad_file("docs/link.md", f"# Link\n\n[x](missing.md#{secret})\n", "SEC001")
        self.assertNotIn(secret, output)
        self.assertIn("missing.md#", output)

    def test_no_absolute_harnessing_path(self):
        self.assertFalse([i for i in self.issues if i.code == "PLINT003"])
        self.bad_file("hooks/session", "# .harnessing/academic\n", "PLINT003")

    def test_single_model_table(self):
        self.assertFalse([i for i in self.issues if i.code == "PLINT001"])
        self.bad_file("scripts/config.py", "model = 'gpt-" + "9-test'\n", "PLINT001")
        self.bad_file("scripts/config.py", "agent = 'deep-" + "research-demo'\n", "PLINT001")

    def test_model_outside_table_in_readme(self):
        self.bad_file("docs/README.md", "gemini-" + "9-demo-high\n", "PLINT001")

    def test_changed_history_sha(self):
        history = (ROOT / "BUILD-LOG.md").read_bytes().decode()
        output = self.bad_file("BUILD-LOG.md", "!" + history[1:], "PLINT003", replace=True)
        self.assertIn("SHA-256", output)

    def test_missing_required_document(self):
        self.bad_file("docs/GATES.md", None, "PLINT002")

    def test_changed_contract(self):
        name = "rules/LAB-RULES.md"
        rules = (ROOT / name).read_bytes().decode()
        self.bad_file(name, rules.replace("`pi` | `user`", "`pi` | `codex`"), "POLICY004", replace=True)

    def test_silent_handler_fails(self):
        self.bad_file("scripts/silent.py", "try:  # boundary: io\n    run()\nexcept OSError:\n    pass\n", "CODE002")

    def test_marked_handler_in_tests_fails(self):
        self.bad_file("tests/test_new.py", "try:  # boundary: io\n    run()\nexcept OSError:\n    raise\n", "CODE003")

    def test_history_is_not_a_blanket_exemption(self):
        self.bad_file("BUILD-LOG.md", "claude-" + "opus-9-high\n", "PLINT001")

    def test_relative_links_resolve(self):
        self.assertFalse([i for i in self.issues if i.code.startswith("LINK")])
        output = self.bad_file("docs/note.md", "# Tài liệu\n\n[X](../missing.md#abc)\n", "LINK007")
        self.assertIn("../missing.md#abc", output)

    def test_unmarked_try_fails(self):
        self.bad_file("scripts/new.py", "try:\n    run()\nexcept ValueError:\n    raise\n", "CODE001")

    def test_wrong_boundary_fails(self):
        self.bad_file("lib/new.py", "try:  # boundary: math\n    run()\nexcept* ValueError:\n    raise\n", "CODE001")

    def test_protected_rules_cannot_be_removed(self):
        root = self.git_tree()
        for rel in REQUIRED:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, root / rel)
        self.assertEqual(lint(root), [])
        for name, clauses in {
            "rules/LAB-RULES.md": ("Không chạy `nlm chat start`", "DOI/URL", "PDF", "--attach-mode none",
                                   "xóa hoặc ghi đè", "PI đồng ý riêng", "không tự xóa"),
            "docs/ZOTERO-NOTEBOOK.md": ("Các nhãn `unpublished`", "`draft`", "`private`", "`confidential`",
                                        "`retracted`", "`verified-public` do PI gắn",
                                        "Danh sách nguồn tin cậy loại mục đã xóa, nhãn lạ và preprint chưa được PI gắn `verified-public` cho đúng mục.",
                                        "Cầu `nlm` chỉ cho phép `login --check`, `notebook create`, `source add --url`, `source list` và `notebook query`.",
                                        "Mỗi `query` luôn gọi `nlm source list` trước `nlm notebook query`."),
            "skills/nlm-cli/SKILL.md": ("Cấm `nlm chat start`", "Chỉ PI gắn `verified-public`"),
            "templates/workspace/PAPER.md": ("lane: unpublished", "bài đã công bố của người khác",
                                             "lane: public", "bài của workspace đã công bố",
                                             "`invalid`", "mọi lệnh `nb`", "project_root", "DOI hợp lệ"),
        }.items():
            text = (ROOT / name).read_text(encoding="utf-8")
            for clause in clauses:
                with self.subTest(name=name, clause=clause):
                    self.assertIn(clause, text)
                    (root / name).write_text(text.replace(clause, ""), encoding="utf-8")
                    self.assertIn((name, "POLICY004"), {(i.path, i.code) for i in lint(root)})
            (root / name).write_text(text, encoding="utf-8")
