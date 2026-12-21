"""Đọc cây collection qua API cục bộ giả lập. Không gọi Zotero thật."""
import json
import re
import sys
import unittest
from unittest.mock import patch
import urllib.error
from urllib.parse import parse_qs, urlsplit

from lab_fixture import ROOT

sys.path.insert(0, str(ROOT / "scripts"))

from sources_api import default_json_fetch, fetch_pages, read_items, walk_tree
from sources_common import SourcesError

BASE = "http://127.0.0.1:23119/api/users/0"
ROOT_KEY = "ABCD1234"


def raw(key, title="T", citekey=True, **data):
    body = {"key": key, "itemType": "journalArticle", "title": title, "date": "2020", "creators": [],
            "tags": [], **data}
    if citekey:
        body["citationKey"] = "k" + key
    return {"key": key, "data": body, "bibtex": f"@article{{z{key},\n  title = {{{title}}}\n}}\n"}


class FakeZotero:
    """colls: {khóa: (tên, cha)}; items: {khóa collection: [mục thô]}; rpc: kết quả JSON-RPC."""

    def __init__(self, colls=None, items=None, rpc=None, root_exists=True, library=None):
        self.colls, self.items, self.rpc = colls or {}, items or {}, rpc
        self.root_exists, self.library, self.calls = root_exists, library or {}, []

    def _page(self, rows, query):
        start, limit = int(query["start"][0]), int(query["limit"][0])
        return rows[start:start + limit], str(len(rows))

    def __call__(self, method, url, body=None):
        self.calls.append((method, url))
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        if method == "POST":
            return ({"jsonrpc": "2.0", "id": 1, "result": self.rpc} if self.rpc is not None
                    else {"jsonrpc": "2.0", "id": 1, "error": {"message": "no"}}), None
        if parts.path == "/api/users/0/items":
            keys = query["itemKey"][0].split(",")
            return [self.library[k] for k in keys if k in self.library], str(len(keys))
        match = re.fullmatch(r"/api/users/0/collections/(\w+)(/collections|/items/top)?", parts.path)
        key, tail = match.groups()
        if tail is None:
            exists = key in self.colls or (key == ROOT_KEY and self.root_exists)
            return ({"key": key, "data": {"key": key, "name": "gốc"}} if exists else []), None
        if tail == "/collections":
            kids = [{"key": k, "data": {"key": k, "name": n, "parentCollection": p}}
                    for k, (n, p) in self.colls.items() if p == key]
            return self._page(kids, query)
        return self._page(self.items.get(key, []), query)


def fake_tree(items=2):
    colls = {"COLL0001": ("A", ROOT_KEY), "COLL0002": ("B", "COLL0001")}
    first = raw("ITEM0001", date="2007-05", publicationTitle="Trans. ASABE",
                creators=[{"creatorType": "author", "lastName": "Moriasi", "firstName": "D. N."},
                          {"creatorType": "author", "lastName": "Arnold", "firstName": "J. G."},
                          {"creatorType": "editor", "name": "Ban biên tập"}],
                tags=[{"tag": "swat"}, {"tag": "auto", "type": 1}])
    stock = {"COLL0001": [first], "COLL0002": [first], ROOT_KEY: [raw("ITEM0002")]}
    return FakeZotero(colls, stock if items else {})


def fake_chain(depth):
    colls = {f"COLL{i:04d}": (f"c{i}", ROOT_KEY if i == 1 else f"COLL{i - 1:04d}") for i in range(1, depth + 1)}
    return FakeZotero(colls, {f"COLL{depth:04d}": [raw("ITEM0001")]})


class PageFetch:
    def __init__(self, total, sizes):
        self.total, self.sizes, self.index = total, sizes, 0

    def __call__(self, method, url, body=None):
        size = self.sizes[min(self.index, len(self.sizes) - 1)]
        start = sum(self.sizes[:self.index])
        self.index += 1
        return [{"key": f"I{start + n:07d}"} for n in range(size)], self.total


class ApiTests(unittest.TestCase):
    def setUp(self):
        network = patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("gọi mạng thật"))
        self.network = network.start()
        self.addCleanup(network.stop)

    def test_allowlist(self):
        for method, url in (("GET", "http://127.0.0.1:23119/api/users/0/groups"),
                            ("POST", f"{BASE}/collections/{ROOT_KEY}"),
                            ("GET", f"http://localhost:23119/api/users/0/collections/{ROOT_KEY}"),
                            ("GET", f"{BASE}/collections/abcd1234/collections"),
                            ("GET", f"{BASE}/items?include=data"),
                            ("GET", f"{BASE}/collections/{ROOT_KEY}/items/top?x=1 2"),
                            ("GET", "http://127.0.0.1:23119/better-bibtex/json-rpc"),
                            ("GET", f"https://127.0.0.1:23119/api/users/0/collections/{ROOT_KEY}")):
            with self.subTest(method=method, url=url), self.assertRaises(SourcesError):
                default_json_fetch(method, url)
        self.network.assert_not_called()

    def test_missing_collection_is_error(self):
        with self.assertRaisesRegex(SourcesError, "không tồn tại"):
            walk_tree(ROOT_KEY, FakeZotero(root_exists=False))

    def test_tree_chapters_and_merge(self):
        tree = walk_tree(ROOT_KEY, fake_tree())
        self.assertEqual(tree.items["ITEM0001"].chapters, ("A", "A/B"))
        self.assertEqual(tree.items["ITEM0002"].chapters, ("(gốc)",))
        self.assertEqual(tree.items["ITEM0001"].citekey, "kITEM0001")

    def test_sibling_names_collide_after_slash(self):
        fake = FakeZotero({"COLL0001": ("a/b", ROOT_KEY), "COLL0002": ("a∕b", ROOT_KEY)},
                          {"COLL0001": [raw("ITEM0001")], "COLL0002": [raw("ITEM0002")]})
        tree = walk_tree(ROOT_KEY, fake)
        self.assertEqual(sorted(c for i in tree.items.values() for c in i.chapters),
                         ["a∕b [COLL0001]", "a∕b [COLL0002]"])

    def test_depth_and_cycle(self):
        self.assertEqual(len(walk_tree(ROOT_KEY, fake_chain(8)).items), 1)
        cycle = FakeZotero({"COLL0001": ("a", ROOT_KEY), ROOT_KEY: ("vòng", "COLL0001")}, {ROOT_KEY: [raw("ITEM0001")]})
        for fetch in (fake_chain(9), cycle):
            with self.assertRaises(SourcesError):
                walk_tree(ROOT_KEY, fetch)

    def test_pagination(self):
        url = f"{BASE}/collections/{ROOT_KEY}/items/top?include=data,bibtex"
        self.assertEqual(len(fetch_pages(url, PageFetch("200", (100, 100, 0)))), 200)
        self.assertEqual(len(fetch_pages(url, PageFetch(None, (100, 3, 0)))), 103)
        for total, sizes in (("abc", (1,)), ("-1", (1,)), ("5", (2, 0)), ("1", (2,))):
            with self.subTest(total=total), self.assertRaises(SourcesError):
                fetch_pages(url, PageFetch(total, sizes))

    def test_skips_trash_notes_and_conflicts(self):
        stock = [raw("ITEM0001"), raw("ITEM0002", itemType="note"), raw("ITEM0003", itemType="attachment"),
                 raw("ITEM0004", deleted=1)]
        tree = walk_tree(ROOT_KEY, FakeZotero(items={ROOT_KEY: stock}))
        self.assertEqual((list(tree.items), tree.skipped), (["ITEM0001"], {"note": 1, "attachment": 1, "deleted": 1}))
        conflict = FakeZotero({"COLL0001": ("A", ROOT_KEY)},
                              {ROOT_KEY: [raw("ITEM0001", "x")], "COLL0001": [raw("ITEM0001", "y")]})
        with self.assertRaises(SourcesError):
            walk_tree(ROOT_KEY, conflict)

    def test_empty_tree_is_error(self):
        with self.assertRaisesRegex(SourcesError, "rỗng"):
            walk_tree(ROOT_KEY, fake_tree(items=0))

    def test_item_fields(self):
        item = walk_tree(ROOT_KEY, fake_tree()).items["ITEM0001"]
        self.assertEqual((item.year, item.journal, item.authors, item.manual_tags, item.all_tags),
                         ("2007", "Trans. ASABE", ("Moriasi, D. N.", "Arnold, J. G."), ("swat",), ("auto", "swat")))
        self.assertTrue(item.bibtex.startswith("@article{zITEM0001,"))

    def test_citekey_from_better_bibtex_rpc(self):
        fake = FakeZotero(items={ROOT_KEY: [raw("ITEM0001", citekey=False)]}, rpc={"ITEM0001": "fromRpc2020"})
        self.assertEqual(walk_tree(ROOT_KEY, fake).items["ITEM0001"].citekey, "fromRpc2020")
        post = [body for method, body in fake.calls if method == "POST"]
        self.assertEqual(len(post), 1)
        with self.assertRaisesRegex(SourcesError, "Better BibTeX"):
            walk_tree(ROOT_KEY, FakeZotero(items={ROOT_KEY: [raw("ITEM0001", citekey=False)]}))

    def test_fix_identity_from_data_key_and_mismatch(self):
        row = raw("ITEM0001")
        del row["key"]
        self.assertEqual(list(walk_tree(ROOT_KEY, FakeZotero(items={ROOT_KEY: [row]})).items), ["ITEM0001"])
        bad = raw("ITEM0001")
        bad["data"]["key"] = "ITEM0002"
        with self.assertRaises(SourcesError):
            walk_tree(ROOT_KEY, FakeZotero(items={ROOT_KEY: [bad]}))

    def test_fix_allowlist_body_and_query(self):
        rpc = "http://127.0.0.1:23119/better-bibtex/json-rpc"
        for method, url, body in (
                ("POST", rpc, b'{"jsonrpc": "2.0", "method": "item.setcitekey", "params": [], "id": 1}'),
                ("POST", rpc, b"not json"),
                ("GET", f"{BASE}/collections/{ROOT_KEY}/items/top?foo=1", None),
                ("GET", f"{BASE}/items?itemKey=ITEM0001&itemKey=ITEM0002", None)):
            with self.subTest(url=url, body=body), self.assertRaises(SourcesError):
                default_json_fetch(method, url, body)
        self.network.assert_not_called()

    def test_fix_http_error_names_better_bibtex(self):
        def http_404(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

        body = b'{"jsonrpc": "2.0", "method": "item.citationkey", "params": [[]], "id": 1}'
        with patch("urllib.request.OpenerDirector.open", side_effect=http_404):
            with self.assertRaisesRegex(SourcesError, "Better BibTeX"):
                default_json_fetch("POST", "http://127.0.0.1:23119/better-bibtex/json-rpc", body)
            with self.assertRaisesRegex(SourcesError, "HTTP 404"):
                default_json_fetch("GET", f"{BASE}/collections/{ROOT_KEY}")

        def http_500(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 500, "Server Error", {}, None)

        with patch("urllib.request.OpenerDirector.open", side_effect=http_500):
            with self.assertRaisesRegex(SourcesError, "^API cục bộ trả HTTP 500"):
                default_json_fetch("POST", "http://127.0.0.1:23119/better-bibtex/json-rpc", body)

    def test_fix_control_chars_in_collection_name(self):
        fake = FakeZotero({"COLL0001": ("A\rB", ROOT_KEY)}, {"COLL0001": [raw("ITEM0001")]})
        self.assertEqual(walk_tree(ROOT_KEY, fake).items["ITEM0001"].chapters, ("A B",))

    def test_read_items(self):
        fake = FakeZotero(library={"ITEM0001": raw("ITEM0001"), "ITEM0002": raw("ITEM0002", deleted=True)})
        found = read_items(["ITEM0001", "ITEM0002", "ITEM0009"], fake)
        self.assertEqual((found["ITEM0001"].chapters, found["ITEM0002"], found["ITEM0009"]), ((), None, None))
        self.assertTrue(all("itemKey=" in url and "limit=50" in url for _, url in fake.calls if "/items?" in url))


if __name__ == "__main__":
    unittest.main()
