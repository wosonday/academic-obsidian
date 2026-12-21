"""Tài liệu và hợp đồng lint của nguồn workspace."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import lint_harness as lint  # noqa: E402

LOCKED = ("docs/ZOTERO-NOTEBOOK.md", "skills/nlm-cli/SKILL.md", "templates/workspace/PAPER.md", "docs/WORKSPACE.md")


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class SourcesDocsTests(unittest.TestCase):
    def test_sources_rule_locked(self):
        for name in LOCKED:
            with self.subTest(name=name):
                self.assertIn(lint.SOURCES_RULE, lint.TEXT_CONTRACTS[name])
                self.assertIn(lint.SOURCES_RULE, read(name))

    def test_docs_mention_paper_sources(self):
        for name in ("docs/WORKSPACE.md", "docs/ZOTERO-CITATIONS.md", "templates/workspace/PAPER.md",
                     "skills/zotero-cli/SKILL.md"):
            with self.subTest(name=name):
                self.assertIn("paper_ws.py sources", read(name))
        self.assertIn("literature/", read("docs/DATA-BOUNDARIES.md"))

    def test_workspace_doc_lists_codes(self):
        text = read("docs/WORKSPACE.md")
        for code in ("WS014", "WS015", "WS016", "--apply", "--accept-rekey", "--rebind", "--adopt-refs"):
            with self.subTest(code=code):
                self.assertIn(code, text)

    def test_fix_literature_named_in_notebook_rules(self):
        self.assertIn("`draft/`, `lab/`, `literature/`", read("docs/ZOTERO-NOTEBOOK.md"))
        for name in ("skills/nlm-cli/SKILL.md", "templates/workspace/PAPER.md"):
            with self.subTest(name=name):
                self.assertIn("ghi chú `literature/`", read(name))


if __name__ == "__main__":
    unittest.main()
