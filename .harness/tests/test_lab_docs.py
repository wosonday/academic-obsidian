# Nguồn academic/tests/test_lab_docs.py · 2026-12-19
"""Lab documents: role and result-output contracts, and docs that list every code lab_check emits."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lint_harness import CONTRACTS, LAB_ROLES, RESULT_OUTPUT, check_contracts  # noqa: E402
from lint_harness import REQUIRED  # noqa: E402

LAB_CHECK = "".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "scripts").glob("lab_*.py")))
EMITTED = set(re.findall(r'"((?:HTML|GATE|LAB|CODE|G)\d{3}W?)"', LAB_CHECK))


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def contract_issues(path: str, old: str, new: str) -> set[str]:
    documents = {name: read(name) for name in REQUIRED}
    documents[path] = read(path).replace(old, new, 1)
    issues = check_contracts(documents)
    return {issue.code for issue in issues}


class LabDocTests(unittest.TestCase):
    def test_public_vault_guidance(self):
        rules = read("rules/LAB-RULES.md")
        for term in ("GitHub công khai", "git add -f", "git add .", "GIT001", "GIT004"):
            self.assertIn(term, rules)
        workspace = read("docs/WORKSPACE.md")
        for term in ("/workspace/*", "/HOME.md", "/HOME-GHI-CHU.md", "HOME-sample.md",
                     "app.json", "appearance.json", "core-plugins.json", "community-plugins.json"):
            self.assertIn(term, workspace)
        self.assertNotIn("ngoài kho mã và kho viết", read("docs/LAB-VAULT.md"))

    def test_local_bibtex_guidance(self):
        for name in ("docs/WORKSPACE.md", "templates/workspace/PAPER.md",
                     "docs/ZOTERO-CITATIONS.md", "skills/zotero-cli/SKILL.md"):
            with self.subTest(name=name):
                text = read(name)
                self.assertIn("zotero-cli export --format bibtex", text)
                self.assertIn("export_bib", text)
                self.assertIn("API cục bộ", text)

    def test_contracts_registered(self):
        self.assertEqual(CONTRACTS["rules/LAB-RULES.md"], {
            "lab-roles": LAB_ROLES,
            "security-policy": {"captcha-human-boundary": "enforced"},
        })
        self.assertEqual(CONTRACTS["docs/HTML-REPORT.md"], {"result-output": RESULT_OUTPUT})
        self.assertEqual(LAB_ROLES["pi"], "user")
        self.assertEqual(RESULT_OUTPUT["result-output"], "html-required")

    def test_live_contracts_pass(self):
        self.assertEqual(contract_issues("rules/LAB-RULES.md", "", ""), set())

    def test_contract_rejects_non_rows_and_missing_backticks(self):
        marker = "<!-- harness:lab-roles:end -->"
        for extra in ("Chỉ là gợi ý.", "| pi | `user` | PI |", "| `pi` | user | PI |",
                      "| `pi` | `user` |", "| a | b | c | d |"):
            with self.subTest(extra=extra):
                self.assertIn("POLICY002", contract_issues("rules/LAB-RULES.md", marker, extra + "\n" + marker))

    def test_weakened_result_output_rejected(self):
        old = "| `result-output` | `html-required` |"
        self.assertIn(old, read("docs/HTML-REPORT.md"))
        self.assertIn("POLICY004", contract_issues("docs/HTML-REPORT.md", old, "| `result-output` | `optional` |"))

    def test_lab_head_cannot_become_pi(self):
        old = "| `pi` | `user` |"
        self.assertIn(old, read("rules/LAB-RULES.md"))
        self.assertIn("POLICY004", contract_issues("rules/LAB-RULES.md", old, "| `pi` | `claude-code` |"))

    def test_lab_head_and_writing_limits(self):
        rules = read("rules/LAB-RULES.md")
        for phrase in ("Trưởng lab không được tự làm lại phân tích", "xóa hay làm mờ bất đồng",
                       "kết luận thay PI", "hết hạn mức", "`agy` trên Windows thay vai Trưởng lab",
                       "Không tự vượt CAPTCHA, 2FA", "không sửa trong gói",
                       "Logic tính toán để lỗi nổ sớm", "test không dùng `try/except`"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, rules)

    def test_captcha_requires_human(self):
        old = "`captcha-human-boundary` | `enforced`"
        self.assertIn("POLICY004", contract_issues("rules/LAB-RULES.md", old, old.replace("enforced", "optional")))

    def test_notebook_backend_and_visibility(self):
        for before, after in (("nlm", "google-mcp"), ("google-mcp", "disabled"),
                              ("published-only", "all"), ("forbidden", "allowed")):
            with self.subTest(before=before):
                self.assertIn("POLICY004", contract_issues("docs/ZOTERO-NOTEBOOK.md", f"`{before}`", f"`{after}`"))

    def test_unpublished_read_only(self):
        self.assertIn("POLICY004", contract_issues("docs/DATA-BOUNDARIES.md", "triad-read-only", "any-tier"))

    def test_manual_citations_forbidden(self):
        self.assertIn("POLICY004", contract_issues("docs/ZOTERO-CITATIONS.md", "forbidden", "allowed"))

    def test_free_tier_unpublished_forbidden(self):
        self.assertIn("POLICY004", contract_issues("docs/ZOTERO-NOTEBOOK.md",
                                                 "`free-tier-unpublished` | `forbidden`",
                                                 "`free-tier-unpublished` | `allowed`"))

    def test_lab_documents_required(self):
        for path in ("rules/LAB-RULES.md", "ACADEMIC.md", "docs/LAB-VAULT.md", "docs/GATES.md", "docs/HTML-REPORT.md"):
            with self.subTest(path=path):
                self.assertIn(path, REQUIRED)

    def test_lab_md_is_short(self):
        self.assertLessEqual(len(read("rules/LAB-RULES.md").splitlines()), 150)

    def test_html_report_lists_html_codes(self):
        text = read("docs/HTML-REPORT.md")
        for code in sorted(code for code in EMITTED if code.startswith("HTML")):
            with self.subTest(code=code):
                self.assertIn(f"`{code}`", text)

    def test_gates_doc_lists_every_other_code(self):
        self.assertTrue({"G101", "G403", "GATE001", "LAB001", "CODE000", "CODE004"} <= EMITTED)
        text = read("docs/GATES.md")
        for code in sorted(code for code in EMITTED if not code.startswith("HTML")):
            with self.subTest(code=code):
                self.assertIn(f"`{code}`", text)


if __name__ == "__main__":
    unittest.main()
