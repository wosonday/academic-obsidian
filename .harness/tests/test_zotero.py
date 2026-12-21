"""Kiểm tra cầu Zotero bằng runner/fetcher giả, không gọi zotero-cli hay mạng thật."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unicodedata
import unittest
from unittest.mock import Mock, patch
import urllib.error

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import paper_paths
import paper_zotero as zotero

COLL = "TEST0001"
DOI = "10.5194/hess-27-917-2023"


def make_key(index: int) -> str:
    return f"ITEM{index:04d}"


def make_raw_item(
    key: str,
    *,
    doi: str = DOI,
    title: str = "Hydrology study",
    date: str = "2023",
    url: str = "https://example.org/paper",
    item_type: str = "journalArticle",
    tags: list | None = None,
    collections: list[str] | None = None,
    raw: dict | None = None,
    deleted: object = False,
) -> dict:
    item = {
        "key": key,
        "itemType": item_type,
        "title": title,
        "date": date,
        "doi": doi,
        "url": url,
        "tags": list(tags) if tags is not None else [],
        "collections": list(collections) if collections is not None else [COLL],
        "raw": raw if raw is not None else {"key": key, "tags": []},
    }
    if deleted is not False:
        item["deleted"] = deleted
    return item


def ok_page(items: list[dict], offset: int = 0, collection: str = COLL) -> dict:
    return {
        "ok": True,
        "command": "get collection-items",
        "schema": 1,
        "data": {
            "collection_key": collection,
            "offset": offset,
            "count": len(items),
            "items": items,
        },
    }


def make_pages_run(all_items: list[dict], collection: str = COLL):
    """Tạo runner giả phân trang chuẩn tới trang trống."""
    def fake_run(argv):
        limit = int(argv[argv.index("--limit") + 1])
        offset = int(argv[argv.index("--offset") + 1])
        return ok_page(all_items[offset:offset + limit], offset=offset, collection=collection)

    return fake_run


def ok_text(command: str, text: str) -> dict:
    return {"ok": True, "command": command, "schema": 1, "data": {"text": text}}


def make_bib_block(key: str, title: str = "Hydrology") -> str:
    return f"@article{{{key},\n  title = {{{title}}}\n}}"


class ZoteroTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    # --- Phân trang và list_items ---

    def test_list_items_paginates_until_empty(self):
        all_items = [make_raw_item(make_key(i), title=f"Bài {i}") for i in range(250)]
        offsets = []

        def fake_run(argv):
            self.assertEqual(argv[:5], ["get", "collection-items", COLL, "--detail", "full"])
            limit = int(argv[argv.index("--limit") + 1])
            offset = int(argv[argv.index("--offset") + 1])
            offsets.append(offset)
            return ok_page(all_items[offset:offset + limit], offset=offset)

        result = zotero.list_items(COLL, run=fake_run)
        self.assertEqual(len(result), 250)
        self.assertEqual([item.key for item in result], [make_key(i) for i in range(250)])
        self.assertEqual(offsets, [0, 100, 200, 250])

    def test_list_items_exact_page_boundary_stops_on_empty_page(self):
        all_items = [make_raw_item(make_key(i)) for i in range(200)]
        offsets = []

        def fake_run(argv):
            limit = int(argv[argv.index("--limit") + 1])
            offset = int(argv[argv.index("--offset") + 1])
            offsets.append(offset)
            return ok_page(all_items[offset:offset + limit], offset=offset)

        result = zotero.list_items(COLL, run=fake_run)
        self.assertEqual(len(result), 200)
        self.assertEqual(offsets, [0, 100, 200])

    def test_pagination_advances_by_raw_count_not_filtered(self):
        page1 = [
            make_raw_item(make_key(i), deleted=(i < 30))
            for i in range(100)
        ]
        page2 = [make_raw_item(make_key(100 + i)) for i in range(20)]
        offsets = []

        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            offsets.append(offset)
            if offset == 0:
                return ok_page(page1, offset=0)
            if offset == 100:
                return ok_page(page2, offset=100)
            return ok_page([], offset=offset)

        result = zotero.list_items(COLL, run=fake_run)
        self.assertEqual(offsets, [0, 100, 120])
        self.assertEqual(len(result), 90)
        self.assertEqual(result[0].key, make_key(30))
        self.assertEqual(result[-1].key, make_key(119))

    def test_pagination_continues_past_short_nonempty_page(self):
        page1 = [make_raw_item(make_key(i)) for i in range(95)]
        page2 = [make_raw_item(make_key(95 + i)) for i in range(10)]
        offsets = []

        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            offsets.append(offset)
            if offset == 0:
                return ok_page(page1, offset=0)
            if offset == 95:
                return ok_page(page2, offset=95)
            return ok_page([], offset=offset)

        result = zotero.list_items(COLL, run=fake_run)
        self.assertEqual(offsets, [0, 95, 105])
        self.assertEqual(len(result), 105)

    def test_pagination_count_mismatch_raises(self):
        bad_payloads = [
            {
                "ok": True,
                "data": {"offset": 0, "count": 0, "items": [make_raw_item("ITEM0001")]},
            },
            {
                "ok": True,
                "data": {"offset": 0, "count": 2, "items": [make_raw_item("ITEM0001")]},
            },
            {
                "ok": True,
                "data": {"offset": 0, "count": True, "items": [make_raw_item("ITEM0001")]},
            },
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload), self.assertRaisesRegex(zotero.ZoteroError, "count"):
                zotero.list_items(COLL, run=lambda argv, p=payload: p)

    def test_pagination_offset_mismatch_raises(self):
        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            if offset == 0:
                return ok_page([make_raw_item("ITEM0001")], offset=0)
            return ok_page([make_raw_item("ITEM0002")], offset=0)

        with self.assertRaisesRegex(zotero.ZoteroError, "offset"):
            zotero.list_items(COLL, run=fake_run)

    def test_pagination_repeating_page_raises(self):
        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            return ok_page([make_raw_item("SAME0001")], offset=offset)

        with self.assertRaisesRegex(zotero.ZoteroError, "phân trang lặp"):
            zotero.list_items(COLL, run=fake_run)

    def test_pagination_exceeds_max_pages_raises(self):
        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            return ok_page([make_raw_item(make_key(offset))], offset=offset)

        with patch.object(zotero, "MAX_PAGES", 3):
            with self.assertRaisesRegex(zotero.ZoteroError, "vượt trần"):
                zotero.list_items(COLL, run=fake_run)

    def test_empty_collection_returns_empty(self):
        calls = []

        def fake_run(argv):
            calls.append(argv)
            return ok_page([], offset=0)

        self.assertEqual(zotero.list_items(COLL, run=fake_run), [])
        self.assertEqual(len(calls), 1)

    def test_bad_collection_key_rejected_without_run(self):
        calls = []
        for bad in ("", "abc12345", "SHORT", "TOOLONG12", "BAD-KEY1", "TEST000 "):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                zotero.list_items(bad, run=calls.append)
        self.assertEqual(calls, [])

    def test_not_found_collection_raises(self):
        def fake_run(argv):
            return {
                "ok": False,
                "command": "get collection-items",
                "schema": 1,
                "error": {"message": "Collection not found", "code": "not_found"},
            }

        with self.assertRaisesRegex(zotero.ZoteroError, "Collection not found"):
            zotero.list_items(COLL, run=fake_run)

    # --- Trùng khóa và key rỗng ---

    def test_duplicate_keys_merge_forbidden_tags_and_fields(self):
        page1 = [make_raw_item(make_key(i)) for i in range(99)] + [
            make_raw_item("DUP00001", doi="", title="First", tags=["alpha"]),
        ]
        page2 = [
            make_raw_item("DUP00001", doi=DOI, title="Second", tags=["UNPUBLISHED", "beta"]),
            make_raw_item("UNIQ0002", title="Tail", tags=["ok"]),
            make_raw_item("UNIQ0002", title="Tail dup", tags=["retracted"]),
        ]

        def fake_run(argv):
            offset = int(argv[argv.index("--offset") + 1])
            if offset == 0:
                return ok_page(page1, offset=0)
            if offset == 100:
                return ok_page(page2, offset=100)
            return ok_page([], offset=offset)

        result = zotero.list_items(COLL, run=fake_run)
        keys = [item.key for item in result]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(keys[-2:], ["DUP00001", "UNIQ0002"])
        dup_item = next(item for item in result if item.key == "DUP00001")
        self.assertEqual(dup_item.title, "First")
        self.assertEqual(dup_item.doi, DOI)
        self.assertEqual(dup_item.tags, ("alpha", "beta", "unpublished"))
        uniq_item = next(item for item in result if item.key == "UNIQ0002")
        self.assertEqual(uniq_item.tags, ("ok", "retracted"))

    def test_duplicate_keys_merge_deleted_or(self):
        items = [
            make_raw_item("DELA0001", deleted=False),
            make_raw_item("DELA0001", deleted=True),
            make_raw_item("DELB0002", deleted=True),
            make_raw_item("DELB0002", deleted=False),
            make_raw_item("KEEP0003", deleted=False),
        ]
        result = zotero.list_items(COLL, run=make_pages_run(items))
        self.assertEqual([item.key for item in result], ["KEEP0003"])

    def test_empty_or_whitespace_key_raises_zotero_error(self):
        for bad in ({"key": ""}, {"key": "   "}, {"key": "   ", "raw": {"key": "  "}}):
            with self.subTest(bad=bad), self.assertRaises(zotero.ZoteroError):
                zotero.parse_item(bad)
        with self.assertRaises(zotero.ZoteroError):
            zotero.list_items(COLL, run=make_pages_run([{"key": "   "}]))
        fallback = zotero.parse_item({"key": "   ", "raw": {"key": "REAL1234"}})
        self.assertEqual(fallback.key, "REAL1234")

    # --- Tag chuẩn hóa, fail-closed, has_unusual_tag ---

    def test_tags_merged_from_all_layers_and_forms(self):
        raw_item = {
            "key": "ITEM9999",
            "tags": ["beta", "alpha"],
            "data": {"tags": [{"tag": "zeta", "type": 1}]},
            "raw": {
                "key": "ITEM9999",
                "tags": [{"tag": "gamma"}, "alpha", {"tag": "delta", "type": 0}],
                "data": {"tags": [{"tag": "epsilon"}, "beta"]},
            },
        }
        item = zotero.parse_item(raw_item)
        self.assertEqual(item.key, "ITEM9999")
        self.assertEqual((item.doi, item.title, item.date, item.url), ("", "", "", ""))
        self.assertEqual(item.tags, ("alpha", "beta", "delta", "epsilon", "gamma", "zeta"))
        self.assertFalse(item.deleted)

    def test_normalize_tag_case_invisible_and_nfkc(self):
        self.assertEqual(zotero.normalize_tag("UNPUBLISHED"), "unpublished")
        self.assertEqual(zotero.normalize_tag("un\u200bpublished"), "unpublished")
        self.assertEqual(zotero.normalize_tag("un\ufeffpub\u00adlished"), "unpublished")
        self.assertEqual(zotero.normalize_tag("\uff44\uff52\uff41\uff46\uff54"), "draft")
        self.assertEqual(zotero.normalize_tag("  Verified\t\n Public  "), "verified public")

        raw_item = make_raw_item(
            "TAGNORM1",
            tags=["UNPUBLISHED", "un\u200bpublished", "\uff44\uff52\uff41\uff46\uff54"],
        )
        item = zotero.parse_item(raw_item)
        self.assertEqual(item.tags, ("draft", "unpublished"))
        self.assertFalse(zotero.has_unusual_tag(item))

    def test_has_unusual_tag_detects_cyrillic_homoglyph(self):
        cyrillic_draft = "dr\u0430ft"  # Cyrillic 'а' (U+0430)
        item = zotero.parse_item(make_raw_item("HOMO0001", tags=[cyrillic_draft]))
        self.assertEqual(item.tags, (cyrillic_draft,))
        self.assertTrue(zotero.has_unusual_tag(item))

        clean = zotero.parse_item(make_raw_item("CLEAN001", tags=["draft", "paper:bai-mau"]))
        self.assertFalse(zotero.has_unusual_tag(clean))

    def test_malformed_tags_raise_zotero_error(self):
        bad_items = [
            {"key": "BADTAG01", "tags": "unpublished"},
            {"key": "BADTAG02", "tags": {"tag": "unpublished"}},
            {"key": "BADTAG03", "tags": None},
            {"key": "BADTAG04", "tags": [{"name": "unpublished"}]},
            {"key": "BADTAG05", "tags": [123]},
            {"key": "BADTAG06", "raw": {"data": {"tags": [{"tag": 99}]}}},
            {"key": "BADTAG07", "data": {"tags": "draft"}},
        ]
        for raw_item in bad_items:
            with self.subTest(key=raw_item["key"]):
                with self.assertRaisesRegex(zotero.ZoteroError, raw_item["key"]):
                    zotero.parse_item(raw_item)

    # --- deleted / _truthy ---

    def test_deleted_items_skipped_and_truthy_variants(self):
        deleted_raws = [
            make_raw_item("DEL00001", deleted=True),
            make_raw_item("DEL00002", raw={"key": "DEL00002", "deleted": 1}),
            make_raw_item("DEL00003", raw={"key": "DEL00003", "data": {"deleted": "true"}}),
            make_raw_item("DEL00004", deleted="yes"),
            make_raw_item("DEL00005", deleted="unexpected-string"),
            {"key": "DEL00006", "inTrash": True},
            {"key": "DEL00007", "raw": {"trashed": "1"}},
            {"key": "DEL00008", "raw": {"data": {"inTrash": "true"}}},
            {"key": "DEL00009", "data": {"deleted": True}},
        ]
        kept_raws = [
            make_raw_item("KEEP0001", raw={"key": "KEEP0001", "deleted": 0, "data": {"deleted": False}}),
            make_raw_item("KEEP0002", deleted="false"),
            make_raw_item("KEEP0003", deleted="0"),
            make_raw_item("KEEP0004", deleted="NO"),
            make_raw_item("KEEP0005", deleted=""),
            {"key": "KEEP0006", "deleted": None, "inTrash": "0"},
        ]
        for raw_item in deleted_raws:
            with self.subTest(key=raw_item["key"]):
                self.assertTrue(zotero.parse_item(raw_item).deleted)
        for raw_item in kept_raws:
            with self.subTest(key=raw_item["key"]):
                self.assertFalse(zotero.parse_item(raw_item).deleted)

        result = zotero.list_items(COLL, run=make_pages_run(deleted_raws + kept_raws))
        self.assertEqual([item.key for item in result], [r["key"] for r in kept_raws])

    # --- item_type và is_preprint ---

    def test_is_preprint_variants(self):
        preprint_cases = [
            zotero.Item("P0000001", "10.1101/2023.01.01.123456", "", "", "", (), False, "journalArticle"),
            zotero.Item("P0000002", "10.48550/arXiv.2305.00001", "", "", "", (), False, "journalArticle"),
            zotero.Item("P0000003", "https://doi.org/10.31223/X5AA11", "", "", "", (), False, ""),
            zotero.Item("P0000004", "10.31234/osf.io/abcde", "", "", "", (), False, ""),
            zotero.Item("P0000005", "10.31219/osf.io/abcde", "", "", "", (), False, ""),
            zotero.Item("P0000006", "10.21203/rs.3.rs-12345/v1", "", "", "", (), False, ""),
            zotero.Item("P0000007", "10.2139/ssrn.1234567", "", "", "", (), False, ""),
            zotero.Item("P0000008", "10.20944/preprints202301.0001.v1", "", "", "", (), False, ""),
            zotero.Item("P0000009", "10.5194/hess-2020-56", "", "", "", (), False, "journalArticle"),
            zotero.parse_item(make_raw_item("P0000010", doi=DOI, item_type="preprint")),
        ]
        for item in preprint_cases:
            with self.subTest(key=item.key, doi=item.doi, item_type=item.item_type):
                self.assertTrue(zotero.is_preprint(item))

        published_cases = [
            zotero.Item("J0000001", "10.5194/hess-24-3603-2020", "", "", "", (), False, "journalArticle"),
            zotero.Item("J0000002", "10.5194/hess-27-917-2023", "", "", "", (), False, "journalArticle"),
            zotero.Item("J0000003", "", "", "", "", (), False, "journalArticle"),
        ]
        for item in published_cases:
            with self.subTest(key=item.key, doi=item.doi):
                self.assertFalse(zotero.is_preprint(item))

    # --- normalize_doi và add_doi ---

    def test_normalize_doi_valid_and_invalid(self):
        cases = {
            DOI: DOI,
            f"  {DOI}  ": DOI,
            f"https://doi.org/{DOI}": DOI,
            f"http://dx.doi.org/{DOI}": DOI,
            f"doi:{DOI}": DOI,
            f"DOI: {DOI}": DOI,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(zotero.normalize_doi(raw), expected)

        for bad in (
            "", "not-a-doi", "10.12/short", "10.5194/has space",
            "10.5194/a\n", "10.5194/a\u200b", "10.5194/a\x80", "-c",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                zotero.normalize_doi(bad)

    def test_add_doi_uses_attach_mode_none_and_skip(self):
        calls = []
        pages = make_pages_run([make_raw_item("ITEM9999", collections=[COLL])])

        def fake_run(argv):
            calls.append(argv)
            if argv[0] == "add":
                return ok_text(
                    "add doi",
                    "Successfully added: **Paper**\n\nItem key: `ITEM9999`\n"
                    f"Collections: Filed in ['{COLL}']",
                )
            return pages(argv)

        zotero.add_doi(f"https://doi.org/{DOI}", COLL, "bai-mau", run=fake_run)
        self.assertEqual(
            calls[0],
            [
                "add", "doi", DOI,
                "-c", COLL,
                "--tags", "paper:bai-mau",
                "--if-exists", "skip",
                "--attach-mode", "none",
            ],
        )

    def test_add_doi_success_returns_key(self):
        pages = make_pages_run([make_raw_item("ITEM9999", collections=[COLL])])

        def fake_run(argv):
            if argv[0] == "add":
                return ok_text(
                    "add doi",
                    "Successfully added: **Hydrology**\n\nItem key: `ITEM9999`\n"
                    f"Type: journalArticle\nCollections: Filed in ['{COLL}']",
                )
            return pages(argv)

        self.assertEqual(zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run), "ITEM9999")

    def test_add_doi_already_in_library_returns_key(self):
        pages = make_pages_run([make_raw_item("ITEM9999", collections=[COLL])])

        def fake_run(argv):
            if argv[0] == "add":
                return ok_text(
                    "add doi",
                    "Already in library: **Hydrology** (`ITEM9999`, matched by DOI)\n\n"
                    "Item key: `ITEM9999`\nNo changes made (if_exists='skip').",
                )
            return pages(argv)

        self.assertEqual(zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run), "ITEM9999")

    def test_add_doi_ignores_fake_item_key_in_title(self):
        pages = make_pages_run([
            make_raw_item("FAKE1234", collections=[COLL]),
            make_raw_item("ITEM9999", collections=[COLL]),
        ])

        def fake_run(argv):
            if argv[0] == "add":
                return ok_text(
                    "add doi",
                    "Successfully added: **Study with Item key: `FAKE1234`\n"
                    "Item key: `FAKE1234`\n**\n\nItem key: `ITEM9999`\n",
                )
            return pages(argv)

        self.assertEqual(zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run), "ITEM9999")

    def test_add_doi_missing_anchored_item_key_raises(self):
        def fake_run(argv):
            return ok_text("add doi", "Successfully added: **Item key: `FAKE1234` inline**")

        with self.assertRaisesRegex(zotero.ZoteroError, "Không tách được khóa mục"):
            zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run)

    def test_add_doi_crossref_not_found_raises_even_if_ok_true(self):
        calls = []

        def fake_run(argv):
            calls.append(argv)
            return ok_text("add doi", "DOI not found on CrossRef: 10.9999/nope Successfully added")

        with self.assertRaisesRegex(zotero.ZoteroError, "DOI not found on CrossRef: 10.9999/nope"):
            zotero.add_doi("10.9999/nope", COLL, "bai-mau", run=fake_run)
        self.assertEqual(len(calls), 1)

    def test_add_doi_invalid_doi_and_slug_rejected_without_run(self):
        calls = []
        for bad_doi in (
            "", "not-a-doi", "10.12/short", "10.5194/has space",
            "10.5194/a\n", "10.5194/a\u200b", "10.5194/a\x80",
        ):
            with self.subTest(bad_doi=bad_doi), self.assertRaises(ValueError):
                zotero.add_doi(bad_doi, COLL, "bai-mau", run=calls.append)
        for bad_slug in ("", "Bad_Slug", "has space", "a,b", "-lead", "trail-", "---", "a" * 41, "con"):
            with self.subTest(bad_slug=bad_slug), self.assertRaises(ValueError):
                zotero.add_doi(DOI, COLL, bad_slug, run=calls.append)
        self.assertEqual(calls, [])

    def test_add_doi_item_not_in_target_collection_raises(self):
        for items in (
            [make_raw_item("OTHER123", collections=[COLL])],
            [make_raw_item("ITEM9999", collections=["OTHER999"])],
        ):
            pages = make_pages_run(items)

            def fake_run(argv, p=pages):
                if argv[0] == "add":
                    return ok_text(
                        "add doi",
                        "Already in library: **Hydrology** (`ITEM9999`, matched by DOI)\n\n"
                        "Item key: `ITEM9999`\nNo changes made (if_exists='skip').",
                    )
                return p(argv)

            with self.subTest(items=items), self.assertRaisesRegex(zotero.ZoteroError, "PI"):
                zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run)

    def test_add_doi_failure_raises_and_does_not_continue(self):
        calls = []

        def fake_run(argv):
            calls.append(argv)
            return {
                "ok": False,
                "command": "add doi",
                "schema": 1,
                "error": {"message": "Local-only mode: cannot write", "code": "write_disabled"},
            }

        with self.assertRaisesRegex(zotero.ZoteroError, "zotero-mcp authorize-local"):
            zotero.add_doi(DOI, COLL, "bai-mau", run=fake_run)
        self.assertEqual(len(calls), 1)

    # --- find_collection và create_collection ---

    def test_find_collection_exact_nfc_none_and_duplicate(self):
        exact_text = (
            "# Collections matching 'BAI-MAU'\n\n"
            "## 1. BAI-MAU-2026\n**Key:** `AAAA1111`\n\n"
            "## 2. BAI-MAU\n**Key:** `TEST0001`\n"
        )
        calls = []

        def fake_exact(argv):
            calls.append(argv)
            return ok_text("collections search", exact_text)

        self.assertEqual(zotero.find_collection("BAI-MAU", run=fake_exact), "TEST0001")
        self.assertEqual(calls, [["collections", "search", "BAI-MAU"]])

        nfc_name = unicodedata.normalize("NFC", "Nghiên cứu")
        nfd_name = unicodedata.normalize("NFD", "Nghiên cứu")
        nfc_text = f"# Collections matching '{nfc_name}'\n\n## 1. {nfc_name}\n**Key:** `BBBB2222`\n"
        self.assertEqual(
            zotero.find_collection(nfd_name, run=lambda argv: ok_text("collections search", nfc_text)),
            "BBBB2222",
        )

        self.assertIsNone(
            zotero.find_collection(
                "MISSING",
                run=lambda argv: ok_text("collections search", "No collections found"),
            )
        )

        dup_text = (
            "# Collections matching 'BAI-MAU'\n\n"
            "## 1. BAI-MAU\n**Key:** `AAAA1111`\n\n"
            "## 2. BAI-MAU\n**Key:** `BBBB2222`\n"
        )
        with self.assertRaisesRegex(zotero.ZoteroError, "tên collection trùng nhau"):
            zotero.find_collection("BAI-MAU", run=lambda argv: ok_text("collections search", dup_text))

    def test_create_collection_parses_key_and_takes_last_anchored(self):
        calls = []

        def fake_run(argv):
            calls.append(argv)
            if argv[:2] == ["collections", "search"]:
                return ok_text("collections search", "No collections found")
            return ok_text(
                "collections create",
                'Successfully created collection "BAI-MAU"\n'
                "Note: Collection key: `FAKE0000`\n"
                "Collection key: `TEST0001`",
            )

        key = zotero.create_collection("BAI-MAU", run=fake_run, allowed_names=("BAI-MAU",))
        self.assertEqual(key, "TEST0001")
        self.assertEqual(calls, [
            ["collections", "search", "BAI-MAU"],
            ["collections", "create", "BAI-MAU"],
        ])

    def test_create_collection_existing_returns_key_without_create(self):
        calls = []

        def fake_run(argv):
            calls.append(argv)
            return ok_text(
                "collections search",
                "# Collections matching 'BAI-MAU'\n\n## 1. BAI-MAU\n**Key:** `TEST0001`\n",
            )

        key = zotero.create_collection("BAI-MAU", run=fake_run, allowed_names=("BAI-MAU",))
        self.assertEqual(key, "TEST0001")
        self.assertEqual(calls, [["collections", "search", "BAI-MAU"]])

    def test_create_collection_missing_key_raises(self):
        def fake_run(argv):
            if argv[:2] == ["collections", "search"]:
                return ok_text("collections search", "No collections found")
            return ok_text("collections create", "Done")

        with self.assertRaises(zotero.ZoteroError):
            zotero.create_collection("BAI-MAU", run=fake_run, allowed_names=("BAI-MAU",))

    def test_create_collection_validation_and_allowlist(self):
        calls = []
        with self.assertRaises(TypeError):
            zotero.create_collection("BAI-MAU", run=calls.append)  # type: ignore[call-arg]
        for bad in ("", "   ", "Line1\nLine2", "Line1\rLine2", "--parent X", "-dash", "A" * 81):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                zotero.create_collection(bad, run=calls.append, allowed_names=(bad, "BAI-MAU"))
        with self.assertRaises(ValueError):
            zotero.create_collection("OTHER", run=calls.append, allowed_names=("BAI-MAU",))
        self.assertEqual(calls, [])

    # --- meta_hash ---

    def test_meta_hash_changes_when_title_changes(self):
        first = zotero.Item("AAAAAAAA", DOI, "Title A", "2023", "https://example.org", (), False)
        second = zotero.Item("AAAAAAAA", DOI, "Title B", "2023", "https://example.org", (), False)
        self.assertNotEqual(zotero.meta_hash(first), zotero.meta_hash(second))

    def test_meta_hash_ignores_tags_and_key(self):
        first = zotero.Item("AAAAAAAA", DOI, "Same", "2023", "https://example.org", ("a",), False)
        second = zotero.Item("BBBBBBBB", DOI, "Same", "2023", "https://example.org", ("b", "c"), True)
        self.assertEqual(zotero.meta_hash(first), zotero.meta_hash(second))

    def test_meta_hash_normalizes_unicode_and_doi_case(self):
        nfc_title = unicodedata.normalize("NFC", "Nghiên cứu lũ")
        nfd_title = unicodedata.normalize("NFD", "Nghiên cứu lũ")
        first = zotero.Item(
            "AAAAAAAA", "10.5194/HESS-27-917-2023", f"  {nfd_title}  ",
            " 2023 ", " https://example.org ", (), False,
        )
        second = zotero.Item(
            "AAAAAAAA", "10.5194/hess-27-917-2023", nfc_title,
            "2023", "https://example.org", (), False,
        )
        self.assertEqual(zotero.meta_hash(first), zotero.meta_hash(second))

    # --- export_bib và default_fetch ---

    def test_default_fetch_url_restriction_and_mocked_request(self):
        for bad_url in (
            "https://example.com/api/users/0/items?format=bibtex",
            "http://127.0.0.1:23119/api/users/0/collections/TEST0001/items?format=bibtex",
            "http://localhost:23119/api/users/0/items?format=bibtex",
            "http://127.0.0.1:23119/api/users/0/items?format=bibtex\nX-Bad: 1",
        ):
            with self.subTest(bad_url=bad_url), self.assertRaises(zotero.ZoteroError):
                zotero.default_fetch(bad_url)

        seen = {}

        class FakeResponse(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        def fake_urlopen(req, timeout=None):
            seen["url"] = req.full_url
            seen["header"] = req.get_header("Zotero-allowed-request")
            seen["timeout"] = timeout
            return FakeResponse(b"@article{k1,\n  title={ok}\n}\n")

        valid_url = f"{zotero.LOCAL_API_ITEMS_PREFIX}format=bibtex&itemKey=ITEM0001"
        with patch.object(zotero.urllib.request, "urlopen", side_effect=fake_urlopen):
            text = zotero.default_fetch(valid_url)
        self.assertIn("@article{k1", text)
        self.assertEqual(seen, {"url": valid_url, "header": "1", "timeout": 60})

        with patch.object(
            zotero.urllib.request, "urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ):
            with self.assertRaisesRegex(zotero.ZoteroError, "Zotero chưa chạy"):
                zotero.default_fetch(valid_url)

    def test_export_writes_lf_atomic_no_bom_with_comments_and_returns_count(self):
        dest = self.root / "refs.bib"
        fetched_urls = []
        raw_items = [make_raw_item("ITEM9999")]

        def fake_fetch(url):
            fetched_urls.append(url)
            return "\ufeff\r\n% Exported by Zotero\r\n\r\n@article{k2023,\r\n  title={Lũ lụt}\r\n}\r\n"

        with patch.object(paper_paths.os, "replace", wraps=paper_paths.os.replace) as replace:
            count = zotero.export_bib(COLL, dest, run=make_pages_run(raw_items), fetch=fake_fetch)
            replace.assert_called_once()
            self.assertEqual(replace.call_args.args[1], dest)

        self.assertEqual(count, 1)
        self.assertEqual(
            fetched_urls,
            [f"{zotero.LOCAL_API_ITEMS_PREFIX}format=bibtex&itemKey=ITEM9999"],
        )
        raw = dest.read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(raw.decode("utf-8"), "% Exported by Zotero\n\n@article{k2023,\n  title={Lũ lụt}\n}\n")

    def test_export_batches_by_50_keys(self):
        dest = self.root / "refs.bib"
        raw_items = [make_raw_item(make_key(i)) for i in range(120)]
        batch_sizes = []

        def fake_fetch(url):
            self.assertTrue(url.startswith(f"{zotero.LOCAL_API_ITEMS_PREFIX}format=bibtex&itemKey="))
            keys = url.split("itemKey=", 1)[1].split(",")
            batch_sizes.append(len(keys))
            return "\n\n".join(make_bib_block(k) for k in keys)

        count = zotero.export_bib(COLL, dest, run=make_pages_run(raw_items), fetch=fake_fetch)
        self.assertEqual(count, 120)
        self.assertEqual(batch_sizes, [50, 50, 20])
        self.assertEqual(dest.read_text(encoding="utf-8").count("@article{"), 120)

    def test_export_empty_collection_preserves_existing_file(self):
        dest = self.root / "refs.bib"
        dest.write_text("@article{old,\n  title={Old}\n}\n", encoding="utf-8")
        fetch_calls = []

        with self.assertRaisesRegex(zotero.ZoteroError, "collection rỗng"):
            zotero.export_bib(COLL, dest, run=make_pages_run([]), fetch=fetch_calls.append)
        self.assertEqual(fetch_calls, [])
        self.assertEqual(dest.read_text(encoding="utf-8"), "@article{old,\n  title={Old}\n}\n")

    def test_export_errors_preserve_existing_refs_bib(self):
        dest = self.root / "refs.bib"
        original = "@article{old,\n  title={Keep me}\n}\n"
        dest.write_text(original, encoding="utf-8")
        raw_items = [make_raw_item("ITEM0001"), make_raw_item("ITEM0002")]

        bad_outputs = [
            make_bib_block("ITEM0001"),  # thiếu 1 khối
            "@error: failed\n@error: failed",
            "@article{ITEM0001,\n  title={a}\n}\n@article{ITEM0002,\n  title={cut",  # thiếu '}'
        ]
        for body in bad_outputs:
            with self.subTest(body=body):
                with self.assertRaises(zotero.ZoteroError):
                    zotero.export_bib(
                        COLL, dest, run=make_pages_run(raw_items), fetch=lambda url, b=body: b,
                    )
                self.assertEqual(dest.read_text(encoding="utf-8"), original)

        (self.root / "refs (1).bib").write_text("drive conflict", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            zotero.export_bib(
                COLL,
                dest,
                run=make_pages_run(raw_items),
                fetch=lambda url: "\n\n".join(make_bib_block(k) for k in ("ITEM0001", "ITEM0002")),
            )
        self.assertEqual(dest.read_text(encoding="utf-8"), original)

    # --- citecheck ---

    def test_citecheck_flags_unknown_missing_and_malformed_keys(self):
        claims = self.root / "claims.csv"
        claims.write_text(
            "claim,paper,zotero_key,location,verdict\n"
            "c1,p1,ITEM9999,p.1,ok\n"
            "c2,p2,,p.2,ok\n"
            "c3,p3,bad-key,p.3,ok\n"
            "c4,p4,ZZZZ9999,p.4,ok\n",
            encoding="utf-8",
        )
        errors = zotero.citecheck(
            claims, COLL, run=make_pages_run([make_raw_item("ITEM9999")]),
        )
        self.assertEqual(len(errors), 3)
        self.assertIn("rỗng", errors[0])
        self.assertIn("bad-key", errors[1])
        self.assertIn("ZZZZ9999", errors[2])

    def test_citecheck_missing_column_and_semicolon_hint(self):
        claims = self.root / "claims.csv"
        claims.write_text("claim,paper,location\nc1,p1,p.1\n", encoding="utf-8")
        calls = []
        errors = zotero.citecheck(claims, COLL, run=calls.append)
        self.assertEqual(len(errors), 1)
        self.assertIn("zotero_key", errors[0])
        self.assertEqual(calls, [])

        semi = self.root / "semi.csv"
        semi.write_text("claim;zotero_key;paper\nc1;ITEM9999;p1\n", encoding="utf-8")
        semi_errors = zotero.citecheck(semi, COLL, run=calls.append)
        self.assertEqual(len(semi_errors), 1)
        self.assertIn("dùng dấu phẩy", semi_errors[0])
        self.assertEqual(calls, [])

    def test_citecheck_duplicate_column_and_mismatched_rows(self):
        dup = self.root / "dup.csv"
        dup.write_text(
            "claim,zotero_key,paper, zotero_key \n"
            "c1,FAKE9999,p1,ITEM9999\n",
            encoding="utf-8",
        )
        calls = []
        dup_errors = zotero.citecheck(dup, COLL, run=calls.append)
        self.assertEqual(len(dup_errors), 1)
        self.assertIn("trùng", dup_errors[0])
        self.assertEqual(calls, [])

        ragged = self.root / "ragged.csv"
        ragged.write_text(
            "claim,zotero_key,paper\n"
            "c1,ITEM9999,p1,extra\n"
            "c2,ITEM9999\n",
            encoding="utf-8",
        )
        rag_errors = zotero.citecheck(ragged, COLL, run=calls.append)
        self.assertEqual(len(rag_errors), 2)
        self.assertIn("Dòng 2", rag_errors[0])
        self.assertIn("Dòng 3", rag_errors[1])
        self.assertEqual(calls, [])

    def test_citecheck_io_csv_and_row_limit_errors(self):
        calls = []
        missing = zotero.citecheck(self.root / "missing.csv", COLL, run=calls.append)
        self.assertEqual(len(missing), 1)
        self.assertIn("Không tìm thấy", missing[0])

        is_dir = zotero.citecheck(self.root, COLL, run=calls.append)
        self.assertEqual(len(is_dir), 1)
        self.assertIn("thư mục", is_dir[0])

        bad_utf8 = self.root / "bad.csv"
        bad_utf8.write_bytes(b"\xff\xfezotero_key\n")
        utf_err = zotero.citecheck(bad_utf8, COLL, run=calls.append)
        self.assertEqual(len(utf_err), 1)
        self.assertIn("UTF-8", utf_err[0])

        nul_csv = self.root / "nul.csv"
        nul_csv.write_bytes(b"claim,zotero_key\nc1\x00,ITEM9999\n")
        csv_err = zotero.citecheck(nul_csv, COLL, run=calls.append)
        self.assertEqual(len(csv_err), 1)
        self.assertIn("NUL", csv_err[0])
        self.assertIn("CSV", csv_err[0])

        big = self.root / "big.csv"
        big.write_text("zotero_key\nITEM9999\nITEM9999\nITEM9999\nITEM9999\n", encoding="utf-8")
        with patch.object(zotero, "MAX_CSV_ROWS", 3):
            lim_err = zotero.citecheck(big, COLL, run=calls.append)
        self.assertEqual(len(lim_err), 1)
        self.assertIn("vượt quá", lim_err[0])
        self.assertEqual(calls, [])

    def test_citecheck_header_only_bom_crlf_lowercase_and_deleted(self):
        header_only = self.root / "empty_rows.csv"
        header_only.write_text("claim,zotero_key\n", encoding="utf-8")
        calls = []
        self.assertEqual(zotero.citecheck(header_only, COLL, run=calls.append), [])
        self.assertEqual(calls, [])

        claims = self.root / "bom_crlf.csv"
        claims.write_bytes(
            "\ufeffclaim,zotero_key\r\n"
            "c1,ITEM9999\r\n"
            "c2,item9999\r\n"
            "c3,DEL00001\r\n".encode("utf-8")
        )
        items = [make_raw_item("ITEM9999"), make_raw_item("DEL00001", deleted=True)]
        errors = zotero.citecheck(claims, COLL, run=make_pages_run(items))
        self.assertEqual(len(errors), 2)
        self.assertIn("item9999", errors[0])
        self.assertIn("DEL00001", errors[1])

    def test_citecheck_clean_returns_empty(self):
        claims = self.root / "claims.csv"
        claims.write_text(
            "claim,paper,zotero_key,location,verdict\nc1,p1,ITEM9999,p.1,ok\n",
            encoding="utf-8",
        )
        errors = zotero.citecheck(
            claims, COLL, run=make_pages_run([make_raw_item("ITEM9999")]),
        )
        self.assertEqual(errors, [])

    def test_export_bib_refuses_managed_workspace(self):
        never = Mock(side_effect=AssertionError)
        for name, rel, data in (("snapshot_ok", "sources/citekeys.json", b'{"schema": 1}'),
                                ("snapshot_broken", "sources/citekeys.json", b"{"),
                                ("note_only", "literature/papers/@x.md", b"---\nzotero_key: ITEM0001\n---\n")):
            with self.subTest(setup=name):
                ws = self.root / name
                (ws / rel).parent.mkdir(parents=True)
                (ws / "sources").mkdir(exist_ok=True)
                (ws / rel).write_bytes(data)
                with self.assertRaises(zotero.ZoteroError):
                    zotero.export_bib(COLL, ws / "sources" / "refs.bib", run=never, fetch=never)
                self.assertFalse((ws / "sources" / "refs.bib").exists())

    def test_export_bib_rechecks_before_replace(self):
        ws = self.root / "ws"
        (ws / "sources").mkdir(parents=True)
        key = make_key(0)

        def fetch(url):
            (ws / "sources" / "citekeys.json").write_bytes(b"{")
            return make_bib_block(key)

        with self.assertRaises(zotero.ZoteroError):
            zotero.export_bib(COLL, ws / "sources" / "refs.bib", run=make_pages_run([make_raw_item(key)]), fetch=fetch)
        self.assertFalse((ws / "sources" / "refs.bib").exists())

    def test_citecheck_uses_tree_for_managed_workspace(self):
        from sources_keys import Snapshot, dump_snapshot
        from test_sources_api import ROOT_KEY, FakeZotero, raw
        ws = self.root / "ws"
        (ws / "sources").mkdir(parents=True)
        (ws / "sources" / "citekeys.json").write_bytes(dump_snapshot(Snapshot(ROOT_KEY, "", {})))
        claims = self.root / "claims.csv"
        claims.write_text("claim,zotero_key\nc1,ITEM0001\n", encoding="utf-8")
        tree = FakeZotero({"COLL0001": ("Con", ROOT_KEY)}, {"COLL0001": [raw("ITEM0001")]})
        never = Mock(side_effect=AssertionError)
        self.assertEqual(zotero.citecheck(claims, ROOT_KEY, run=never, ws=ws, fetch=tree), [])
        flat = zotero.citecheck(claims, ROOT_KEY, run=make_pages_run([], collection=ROOT_KEY))
        self.assertEqual(len(flat), 1)
        self.assertEqual(zotero.citecheck(claims, ROOT_KEY, run=make_pages_run([], collection=ROOT_KEY),
                                          ws=self.root / "khong-quan-ly"), flat)

    # --- _redact và default_run ---

    def test_redact_masks_secrets_and_truncates(self):
        with patch.dict(os.environ, {"ZOTERO_API_KEY": "mySecretKey99", "ZOTERO_LIBRARY_ID": "987654321"}):
            raw = (
                "Fail mySecretKey99 lib=987654321 Authorization: Bearer shorttok "
                "api_key=abc123 long=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123"
            )
            redacted = zotero._redact(raw)
            self.assertNotIn("mySecretKey99", redacted)
            self.assertNotIn("987654321", redacted)
            self.assertNotIn("shorttok", redacted)
            self.assertNotIn("abc123", redacted)
            self.assertNotIn("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123", redacted)
            err = zotero.ZoteroError(raw)
            self.assertNotIn("mySecretKey99", str(err))

        long_msg = "x " * 300
        self.assertLessEqual(len(zotero._redact(long_msg)), 400)

    def test_default_run_stdin_devnull_and_nonzero_exit(self):
        seen_cmd = []

        def fake_exec(cmd, **kwargs):
            seen_cmd.extend(cmd)
            self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
            self.assertTrue(kwargs["capture_output"])
            self.assertNotIn("text", kwargs)
            self.assertEqual(kwargs["timeout"], 120)
            return subprocess.CompletedProcess(
                cmd, 1, stdout=b"", stderr=b"Zotero is not running api_key=leak123",
            )

        with self.assertRaises(zotero.ZoteroError) as ctx:
            zotero.default_run(["get", "recent"], _exec=fake_exec, _which=lambda _: "zotero-cli")
        self.assertIn("mở Zotero", str(ctx.exception))
        self.assertNotIn("leak123", str(ctx.exception))
        self.assertEqual(seen_cmd, ["zotero-cli", "--json", "get", "recent"])

    def test_default_run_local_only_hint(self):
        body = json.dumps({
            "ok": False,
            "error": {"message": "Local-only mode: write not allowed", "code": "write_disabled"},
        }).encode("utf-8")

        def fake_exec(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 1, stdout=body, stderr=b"")

        with self.assertRaisesRegex(
            zotero.ZoteroError, "zotero-mcp authorize-local.*Always Allow.*--status",
        ):
            zotero.default_run(
                ["collections", "create", "X"], _exec=fake_exec, _which=lambda _: "zotero-cli",
            )

    def test_default_run_timeout_and_non_utf8_streams(self):
        def fake_timeout(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

        with self.assertRaisesRegex(zotero.ZoteroError, "quá thời gian.*Zotero"):
            zotero.default_run(["get", "recent"], _exec=fake_timeout, _which=lambda _: "zotero-cli")

        ok_bytes = json.dumps({"ok": True, "data": {"items": []}}).encode("utf-8")
        result = zotero.default_run(
            ["get", "recent"],
            _exec=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=ok_bytes, stderr=b"\xff\xfe"),
            _which=lambda _: "zotero-cli",
        )
        self.assertTrue(result["ok"])

        with self.assertRaisesRegex(zotero.ZoteroError, "UTF-8"):
            zotero.default_run(
                ["get", "recent"],
                _exec=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout=b"\xff\xfe", stderr=b""),
                _which=lambda _: "zotero-cli",
            )

    def test_default_run_invalid_json_non_dict_and_ok_not_true(self):
        for stdout in (b"{broken json", b"[1, 2, 3]"):
            with self.subTest(stdout=stdout), self.assertRaisesRegex(zotero.ZoteroError, "JSON"):
                zotero.default_run(
                    ["get", "recent"],
                    _exec=lambda cmd, s=stdout, **kw: subprocess.CompletedProcess(cmd, 0, stdout=s, stderr=b""),
                    _which=lambda _: "zotero-cli",
                )

        for payload in ({"ok": False}, {"ok": 1}, {}):
            raw = json.dumps(payload).encode("utf-8")
            with self.subTest(payload=payload), self.assertRaises(zotero.ZoteroError):
                zotero.default_run(
                    ["get", "recent"],
                    _exec=lambda cmd, s=raw, **kw: subprocess.CompletedProcess(cmd, 0, stdout=s, stderr=b""),
                    _which=lambda _: "zotero-cli",
                )

    def test_default_run_missing_binary_raises(self):
        with self.assertRaisesRegex(zotero.ZoteroError, "zotero-cli.*PATH"):
            zotero.default_run(["get", "recent"], _which=lambda _: None)


if __name__ == "__main__":
    unittest.main()
