# Nguồn academic/tests/test_lab_html.py · 2026-12-19
"""HTML result lint: every result is returned as a visual, self-contained, traceable page."""

import hashlib
import json
from pathlib import Path
import sys
from lab_fixture import temporary_project
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lab_check import lint_html  # noqa: E402

CSV = "period,nse,pbias\ncal,0.7345,-0.12\n"
SECTIONS = ("question", "reading", "certainty", "disagreement", "literature", "concepts", "pi-questions")
FIGURE = '<figure><svg viewBox="0 0 10 10"><rect width="5" height="5"/></svg><figcaption>Cách đọc.</figcaption></figure>'


def span(text: str, col: str = "nse", row: str = "1", src: str = "data/m.csv") -> str:
    return f'<span data-src="{src}" data-row="{row}" data-col="{col}">{text}</span>'


def page(extra: str = "", figure: str = FIGURE, number: str = span("0.73"), skip: str = "", empty: str = "") -> str:
    sections = "".join(
        f'<section id="{name}">{"" if name == empty else "Nội dung"}</section>'
        for name in SECTIONS if name != skip
    )
    return f"<!doctype html><html><body>{sections}{figure}<p>NSE {number}</p>{extra}</body></html>"


class HtmlLintTests(unittest.TestCase):
    def setUp(self):
        self.root = temporary_project(self)

    def make(self, html: str | None = None, csv_text: str = CSV, manifest: dict | None = None) -> Path:
        (self.root / "data").mkdir(exist_ok=True)
        data = self.root / "data/m.csv"
        data.write_bytes(csv_text.encode("utf-8"))
        digest = hashlib.sha256(data.read_bytes()).hexdigest()
        content = {"report_inputs": {"data/m.csv": digest}, **(manifest or {})}
        (self.root / "manifest.json").write_text(json.dumps(content), encoding="utf-8")
        (self.root / "report.html").write_text(page() if html is None else html, encoding="utf-8")
        return self.root

    def codes(self, **kwargs) -> set[str]:
        root = self.make(**kwargs)
        return {f.code for f in lint_html(root, root) if not f.warning}

    def test_valid_result_passes(self):
        self.assertEqual(self.codes(), set())

    def test_missing_report(self):
        root = self.make()
        (root / "report.html").unlink()
        self.assertEqual({f.code for f in lint_html(root, root)}, {"HTML001"})

    def test_remote_resources_rejected(self):
        for extra in (
            '<script src="https://x/y.js"></script>',
            '<link rel="stylesheet" href="https://x/y.css">',
            "<style>@import 'https://x/y.css';</style>",
            "<style>body{background:url(https://x/y.png)}</style>",
            '<script>fetch("https://x/data")</script>',
        ):
            with self.subTest(extra=extra):
                self.assertIn("HTML002", self.codes(html=page(extra=extra)))

    def test_html002_embeds_and_data(self):
        for extra in (
            '<iframe srcdoc="test"></iframe>', '<IFRAME/>', '<frame>', '<object></object>', '<embed>',
            '<base>', '<meta http-equiv=" ReFreSh ">', '<script src="data:text/javascript,x"></script>',
            '<link href="data:text/css,x">', '<a href=" DATA:text/html,x">x</a>',
            '<a href="da&#10;ta:text/html,x">x</a>', '<form action="data:text/html,x">',
            '<img src="data:text/html,x">', '<img srcset="data:image/png,x">',
            '<svg><image href="data:image/png,x"/></svg>', '<video poster="data:image/png,x">',
            '<style>p{background:url(data:text/html,x)}</style>', '<p style="src:url(data:audio/ogg,x)">',
            '<a href="data:text/html,x" href="#ok">x</a>',
        ):
            with self.subTest(extra=extra):
                self.assertIn("HTML002", self.codes(html=page(extra=extra)))

    def test_safe_inline_media(self):
        extra = ('<style>@font-face{src:url(data:font/woff2;base64,AA==)}</style>'
                 '<p style="background:url(data:image/png;base64,AA==)">'
                 '<figure><img src="data:image/png;base64,AA=="><figcaption>Ảnh</figcaption></figure>')
        self.assertEqual(self.codes(html=page(extra=extra)), set())

    def test_html002_url_c0_css_escapes_smil_and_svg_data(self):
        payloads = (
            '<a href="&#x01;javascript:alert(1)">x</a>',
            '<a href="&#x01;data:text/html,<script>alert(1)</script>">x</a>',
            '<a href="\x00vbscript:msgbox(1)">x</a>',
            '<a href="&#x01;vbscript:msgbox(1)">x</a>',
            '<a href="&#x0b;javascript:alert(1)">x</a>',
            '<a href="&#x1f;javascript:alert(1)">x</a>',
            '<style>@\\69mport "https://evil.example/x.css";</style>',
            '<style>@\\000069 mport "https://evil.example/x.css";</style>',
            '<style>@\\i\\m\\p\\o\\r\\t "https://evil.example/x.css";</style>',
            '<style>body{background:\\75rl(https://evil.example/a.png)}</style>',
            '<style>body{background:u\\72 l(https://evil.example/a.png)}</style>',
            '<p style="background:\\75rl(https://evil.example/a.png)">x</p>',
            '<style>body{background:image-set("https://evil.example/a.png" 1x)}</style>',
            '<style>body{background:-webkit-image-set("https://evil.example/a.png" 1x)}</style>',
            '<style>body{background:\\69mage-set(url(data:image/png;base64,AA==) 1x)}</style>',
            '<p style="background:image-set(\'https://evil.example/a.png\' 1x)">x</p>',
            '<style>@font-face{src:src("https://evil.example/f.woff2")}</style>',
            '<style>@font-face{src:\\73rc("https://evil.example/f.woff2")}</style>',
            '<svg><image href="#ok"><set attributeName="href" to="https://evil.example/a.png" begin="0s"/></image></svg>',
            '<svg><a href="#ok"><set attributeName="href" to="&#x01;javascript:alert(1)" begin="0s"/><rect width="5" height="5"/></a></svg>',
            '<svg><use href="#ok"><animate attributeName="xlink:href" values="https://evil.example/a.svg#x"/></use></svg>',
            '<svg><animateTransform attributeName="href" to="https://evil.example/a.svg#x"/></svg>',
            '<svg><animateMotion attributeName="xlink:href" to="https://evil.example/a.svg#x"/></svg>',
            '<svg><use href="https://evil.example/a.svg#x"/></svg>',
            '<svg><use href="local.svg#x"/></svg>',
            '<link rel="preload" as="image" imagesrcset="https://evil.example/a.png 1x">',
            '<link rel="icon" href="https://evil.example/fav.ico">',
            '<link rel="preconnect" href="https://evil.example">',
            '<body background="https://evil.example/a.png">',
            '<video poster="https://evil.example/a.png"></video>',
            '<img srcset="#a, https://evil.example/a.png 2x">',
            '<img src="data:image/svg+xml,<svg onload=alert(1)></svg>">',
            '<img src="data:image/svg+xml;base64,PHN2Zy8+">',
            '<style>body{background:url("data:image/svg+xml,<svg/>")}</style>',
            '<p style="background:url(data:image/svg+xml;base64,PHN2Zy8+)">x</p>',
            '<iframe/srcdoc="x"></iframe>',
            '<p ONCLICK="alert(1)">x</p>',
        )
        for extra in payloads:
            with self.subTest(extra=extra):
                self.assertIn("HTML002", self.codes(html=page(extra=extra)))
        self.assertEqual(self.codes(html=page(extra='<link rel="canonical">')), set())
        for ext in ("png", "jpeg", "jpg", "gif", "webp", "avif"):
            with self.subTest(ext=ext):
                img = f'<figure><img src="data:image/{ext};base64,AA=="><figcaption>Ảnh</figcaption></figure>'
                self.assertEqual(self.codes(html=page(extra=img)), set())

    def test_invalid_row_digits(self):
        for row in ("²", "١", "0" * 18 + "1", "9" * 5000):
            with self.subTest(length=len(row)):
                self.assertIn("HTML006", self.codes(html=page(number=span("0.73", row=row))))

    def test_local_image_file_rejected(self):
        self.assertIn("HTML002", self.codes(html=page(extra='<img src="fig.png">')))

    def test_doi_link_allowed(self):
        self.assertEqual(self.codes(html=page(extra='<a href="https://doi.org/10.1000/x">DOI</a>')), set())

    def test_matplotlib_svg_refs_allowed(self):
        figure = (
            '<figure><svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<metadata><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></metadata>'
            '<defs><path id="m1" d="M0 0L1 1"/></defs><use xlink:href="#m1" style="fill:url(#g)"/></svg>'
            "<figcaption>Đọc.</figcaption></figure>"
        )
        self.assertEqual(self.codes(html=page(figure=figure)), set())

    def test_text_and_table_only(self):
        self.assertIn("HTML003", self.codes(html=page(figure="<table><tr><td>a</td></tr></table>")))

    def test_empty_svg_is_not_a_visual(self):
        figure = "<figure><svg></svg><figcaption>Đọc.</figcaption></figure>"
        self.assertIn("HTML003", self.codes(html=page(figure=figure)))

    def test_missing_or_empty_section(self):
        self.assertIn("HTML004", self.codes(html=page(skip="literature")))
        self.assertIn("HTML004", self.codes(html=page(empty="certainty")))

    def test_script_result_needs_code_section(self):
        manifest = {"script": "src/run.py"}
        self.assertIn("HTML004", self.codes(manifest=manifest))
        self.assertEqual(self.codes(html=page(extra='<section id="code">run.py</section>'), manifest=manifest), set())

    def test_figure_without_caption(self):
        figure = '<figure><svg><rect width="1" height="1"/></svg><figcaption> </figcaption></figure>'
        self.assertIn("HTML005", self.codes(html=page(figure=figure)))

    def test_number_mismatch(self):
        self.assertIn("HTML006", self.codes(html=page(number=span("0.75"))))

    def test_rounded_number_matches(self):
        self.assertEqual(self.codes(html=page(number=span("0.735"))), set())

    def test_tie_accepts_either_rounding(self):
        csv_text = "period,nse" + chr(10) + "cal,0.15" + chr(10)
        for shown, expected in (("0.1", set()), ("0.2", set()), ("0.3", {"HTML006"})):
            with self.subTest(shown=shown):
                self.assertEqual(self.codes(html=page(number=span(shown)), csv_text=csv_text), expected)

    def test_comma_decimal_and_unicode_minus(self):
        number = span("0,73") + span("−0.12", col="pbias")
        self.assertEqual(self.codes(html=page(number=number)), set())

    def test_bom_csv_first_column(self):
        html = page(number=span("0.73") + '<span data-src="data/m.csv" data-row="1" data-col="nse">0.73</span>')
        self.assertEqual(self.codes(html=html, csv_text="﻿nse,period\n0.7345,cal\n"), set())

    def test_bad_reference_is_error_not_crash(self):
        cases = {
            "row": span("0.73", row="99"),
            "column": span("0.73", col="zzz"),
            "outside": span("0.73", src="../../x.csv"),
            "text": span("khoảng 0.7"),
        }
        for name, number in cases.items():
            with self.subTest(name=name):
                self.assertIn("HTML006", self.codes(html=page(number=number)))
        with self.subTest("empty cell"):
            self.assertIn("HTML006", self.codes(csv_text="period,nse\ncal,\n"))

    def test_stale_csv(self):
        root = self.make()
        (root / "data/m.csv").write_text(CSV + "val,0.5,0\n", encoding="utf-8")
        self.assertIn("HTML007", {f.code for f in lint_html(root, root)})

    def test_broken_manifest_is_error_not_crash(self):
        root = self.make()
        (root / "manifest.json").write_text("{", encoding="utf-8")
        self.assertIn("HTML007", {f.code for f in lint_html(root, root)})

    def test_template_sample_passes(self):
        sample = ROOT / "templates/report-sample"
        self.assertEqual(lint_html(sample, sample), [])

    def test_bare_number_warns_only(self):
        root = self.make(html=page(extra="<p>NSE là 0.81</p>"))
        findings = lint_html(root, root)
        self.assertEqual([(f.code, f.warning) for f in findings], [("HTML006W", True)])


if __name__ == "__main__":
    unittest.main()
