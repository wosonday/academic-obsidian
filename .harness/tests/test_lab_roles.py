# Nguồn academic/tests/test_lab_roles.py · 2026-12-19
"""Kiểm tra vai trò và tên model đã ngừng dùng trong tài liệu Academic."""

import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lint_harness import IGNORED


class LabRoleTests(unittest.TestCase):
    def test_no_ceo_role_or_retired_models(self):
        self.assertFalse((ROOT / "BOT-CEO.md").exists())
        self.assertFalse((ROOT / "docs/CLAUDE-PI-CEO.md").exists())
        for directory, folders, files in os.walk(ROOT):
            folders[:] = [folder for folder in folders if folder not in IGNORED]
            for name in files:
                path = Path(directory) / name
                if path.suffix.lower() != ".md":
                    continue
                text = path.read_bytes().decode()
                for word in ("CEO", "3.8-flash", "gemini-" + "4-argon"):
                    with self.subTest(document=path.relative_to(ROOT), word=word):
                        self.assertNotIn(word, text)
