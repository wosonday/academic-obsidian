# Nguồn academic/scripts/lab_html.py · 2026-12-19
"""HTML results: static, self-contained, visual pages whose numbers match their data."""

import csv
from dataclasses import dataclass
from decimal import Decimal
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re


SECTIONS = ("question", "reading", "certainty", "disagreement", "literature", "concepts", "pi-questions")

# Figures a model evaluation needs, marked as <figure data-figure="...">; metrics is a table, the others are drawn.
MODEL_FIGURES = ("hydrograph", "residuals", "scatter", "flow-duration", "metrics")

DRAWINGS = {"path", "rect", "circle", "line", "polyline", "polygon"}

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

HREF_LOADS = {"link", "use", "image", "feimage"}
SMIL_TAGS = {"set", "animate", "animatetransform", "animatemotion"}
FORBIDDEN_LOAD_ATTRS = {"poster", "srcset", "imagesrcset", "background"}

IMAGE_DATA = re.compile(r"data:image/(?:png|jpeg|jpg|gif|webp|avif)[;,]", re.I)
CSS_ESCAPE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})(?:\r\n|[ \t\r\n\f])?|(\r\n|[\r\n\f])|(.))")
CSS_SAFE_DATA = r"(?:#|data:(?:image/(?:png|jpeg|jpg|gif|webp|avif)|font/[a-z0-9.+_-]+)[;,])"
CSS_REMOTE = re.compile(
    rf"""@import|image-set\s*\(|(?<![a-z0-9_-])(?:url|src)\s*\((?!\s*['"]?{CSS_SAFE_DATA})""",
    re.I,
)


def _normalize_url(value: str) -> str:
    """Chuẩn hóa URL như trình duyệt: bỏ tab/xuống dòng và C0/khoảng trắng hai đầu."""
    cleaned = re.sub(r"[\t\n\r]", "", value)
    return re.sub(r"^[\x00-\x20]+|[\x00-\x20]+$", "", cleaned).lower()


def _decode_css_escape(match: re.Match[str]) -> str:
    hex_part, newline, char = match.groups()
    if hex_part:
        code = int(hex_part, 16)
        if code == 0 or code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
            return "\ufffd"
        return chr(code)
    if newline:
        return ""
    return char or ""


def _normalize_css(css: str) -> str:
    """Giải escape CSS (\\hex và \\char) và bỏ chú thích trước khi kiểm tài nguyên ngoài."""
    no_comments = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return CSS_ESCAPE.sub(_decode_css_escape, no_comments)

NUMBER = re.compile(r"-?\d+(\.\d+)?")

CELL = re.compile(r"\s*[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?\s*")

BARE_DECIMAL = re.compile(r"(?<![\w.,])\d+[.,]\d+(?![\w]|[.,]\d)")


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    warning: bool = False


class Page(HTMLParser):
    """Collect what the rules need from one HTML page."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, dict]] = []
        self.remote: list[str] = []
        self.sections: dict[str, str] = {}
        self.figures: list[str] = []
        self.visuals: list[int | None] = []
        self.kinds: dict[int, str] = {}
        self.tables: set[int | None] = set()
        self.numbers: list[dict] = []
        self.bare: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        values = {}
        for name, value in attrs:
            if name in values:
                self.remote.append(f"<{tag}> lặp thuộc tính {name}")
            values[name] = value or ""
        self.check_resources(tag, values)
        if tag == "figure":
            values["figure"] = len(self.figures)
            self.kinds[values["figure"]] = values.get("data-figure", "")
            self.figures.append("")
        if tag == "table":
            self.tables.add(self.nearest("figure"))
        if "data-src" in values:
            values["number"] = len(self.numbers)
            self.numbers.append({**values, "text": ""})
        if tag == "img" and IMAGE_DATA.match(_normalize_url(values.get("src", ""))):
            self.visuals.append(self.nearest("figure"))
        svg = next((frame for name, frame in reversed(self.stack) if name == "svg"), None)
        if tag in DRAWINGS and svg is not None and not svg.get("drawn"):
            svg["drawn"] = True
            self.visuals.append(self.nearest("figure"))
        if tag not in VOID:
            self.stack.append((tag, values))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data: str) -> None:
        tags = {name for name, _ in self.stack}
        if "style" in tags and CSS_REMOTE.search(_normalize_css(data)):
            self.remote.append("CSS loads an external resource")
        if tags & {"style", "script", "title"}:
            return
        for _, frame in self.stack:
            section = frame.get("id")
            if section:
                self.sections[section] = self.sections.get(section, "") + data
        if "figcaption" in tags and self.nearest("figure") is not None:
            self.figures[self.nearest("figure")] += data
        number = self.nearest("number")
        if number is not None:
            self.numbers[number]["text"] += data
        elif "svg" not in tags:
            self.bare += [match.group() for match in BARE_DECIMAL.finditer(data)]

    def nearest(self, key: str) -> int | None:
        return next((frame[key] for _, frame in reversed(self.stack) if key in frame), None)

    def find_active(self, tag: str, values: dict) -> list[str]:
        """Reports are static: no script, event handler, redirect, form or tracking attribute."""
        found = [name for name in values if name.startswith("on") or name in ("ping", "action", "formaction")]
        if tag in ("script", "base", "iframe", "frame", "object", "embed"):
            found.append("element")
        if tag == "meta" and values.get("http-equiv", "").strip().lower() == "refresh":
            found.append("http-equiv=refresh")
        if tag in SMIL_TAGS:
            attr = re.sub(r"[\x00-\x20]+", "", values.get("attributename", "")).lower()
            if attr in ("href", "xlink:href"):
                found.append(f"attributeName={attr}")
        return found

    def check_resources(self, tag: str, values: dict) -> None:
        self.remote += [f"<{tag} {name}> can act when the page is opened or clicked"
                        for name in self.find_active(tag, values)]
        for name, value in values.items():
            url = _normalize_url(value)
            if tag == "img" and name == "src" and IMAGE_DATA.match(url):
                continue
            if name in FORBIDDEN_LOAD_ATTRS:
                self.remote.append(f"<{tag} {name}> uses a forbidden resource")
                continue
            loads = name in ("src", "xlink:href") or (tag in HREF_LOADS and name == "href")
            if url.startswith(("data:", "javascript:", "vbscript:")) or (loads and not url.startswith("#")):
                self.remote.append(f"<{tag} {name}> uses a forbidden resource")
        if CSS_REMOTE.search(_normalize_css(values.get("style", ""))):
            self.remote.append(f"<{tag}> style loads an external resource")


def read_json(path: Path) -> dict | None:
    """Return the JSON object in the file, or None when it is missing, unreadable or not an object."""
    try:  # boundary: io
        content = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return content if isinstance(content, dict) else None


def read_manifest(result_dir: Path) -> dict | None:
    return read_json(result_dir / "manifest.json")


def read_rows(path: Path) -> list[dict] | None:
    try:  # boundary: io
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    except (OSError, UnicodeError, csv.Error):
        return None


def read_text(path: Path) -> str:
    """Return the file's text, or an empty string when it does not exist."""
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.is_file() else ""


def normalize_number(text: str) -> str:
    value = text.strip().replace("−", "-").removesuffix("%").strip()
    if re.fullmatch(r"-?\d+,\d+", value):
        value = value.replace(",", ".")
    return value


def compare_number(shown: str, path: Path, row: str, column: str) -> str | None:
    """Return why the shown number does not match the CSV cell, or None when it does."""
    return compare_cell(shown, path, row, column, read_rows(path))


def compare_cell(shown: str, path: Path, row: str, column: str, rows: list[dict] | None) -> str | None:
    value = normalize_number(shown)
    if not NUMBER.fullmatch(value):
        return "not a plain number"
    if rows is None:
        return f"{path.name} is not readable UTF-8 CSV"
    if not (len(row) <= 18 and row.isascii() and row.isdecimal() and 1 <= int(row) <= len(rows)):
        return f"{path.name} has no data row '{row}'"
    cell = rows[int(row) - 1].get(column)
    number = normalize_number(cell or "")
    if not CELL.fullmatch(number):
        return f"{path.name} row {row} column '{column}' holds no number"
    step = Decimal(1).scaleb(-len(value.partition(".")[2]))
    # an exact tie may round either way, so accept anything within half a step
    if abs(Decimal(number) - Decimal(value)) > step / 2:
        return f"value differs from {path.name} row {row} column '{column}'"
    return None


def check_inputs(result_dir: Path, project_root: Path, recorded: object, sources: dict) -> list[Finding]:
    """HTML007: every recorded input, marked source and data/*.csv must match its recorded hash."""
    if not isinstance(recorded, dict):
        return [Finding("HTML007", "report_inputs must be an object of path to sha256")]
    hashes = {(result_dir / name).resolve(): digest for name, digest in recorded.items()}
    used = set(hashes) | set(sources.values()) | {path.resolve() for path in result_dir.glob("data/**/*.csv")}
    findings = []
    for path in sorted(used):
        inside = path.is_relative_to(project_root.resolve()) and path.is_file()
        if not inside or hashes.get(path) != hashlib.sha256(path.read_bytes()).hexdigest():
            findings.append(Finding("HTML007", f"'{path.name}' changed after the page was built, is gone or is not recorded"))
    return findings


def check_numbers(page: Page, result_dir: Path, project_root: Path, manifest: dict | None) -> list[Finding]:
    findings: list[Finding] = []
    sources: dict[str, Path] = {}
    tables = {}
    root = project_root.resolve()
    for number in page.numbers:
        source = number["data-src"]
        if source not in sources:
            path = (result_dir / source).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                findings.append(Finding("HTML006", "data-src is not a file inside the project"))
                continue
            sources[source] = path
            tables[source] = read_rows(path)
        problem = compare_cell(number["text"], sources[source], number.get("data-row", ""),
                               number.get("data-col", ""), tables[source])
        if problem:
            findings.append(Finding("HTML006", problem))
    if manifest is None:
        return findings + [Finding("HTML007", "manifest.json is missing or not a JSON object")]
    return findings + check_inputs(result_dir, project_root, manifest.get("report_inputs", {}), sources)


def check_model_figures(page: Page, manifest: dict | None) -> list[Finding]:
    """HTML008W: a report declared as a model evaluation should show the five agreed views."""
    report_type = (manifest or {}).get("report_type")
    if report_type is None:
        return []
    if report_type != "model-evaluation":
        return [Finding("HTML008W", "report_type is not 'model-evaluation', so no figure rule applies", warning=True)]
    shown = {kind for index, kind in page.kinds.items() if index in (page.tables if kind == "metrics" else page.visuals)}
    missing = [name for name in MODEL_FIGURES if name not in shown]
    return [Finding("HTML008W", f"model evaluation without: {', '.join(missing)}", warning=True)] if missing else []


def lint_html(result_dir: Path, project_root: Path) -> list[Finding]:
    report = result_dir / "report.html"
    if not report.is_file():
        return [Finding("HTML001", f"{result_dir.name} has no report.html")]
    page = Page()
    page.feed(report.read_text(encoding="utf-8-sig", errors="replace"))
    page.close()
    manifest = read_manifest(result_dir)
    findings = [Finding("HTML002", message) for message in page.remote]
    if not page.visuals:
        findings.append(Finding("HTML003", "no embedded chart or image (inline SVG or data: image)"))
    required = SECTIONS + (("code",) if manifest and manifest.get("script") else ())
    for name in required:
        if not page.sections.get(name, "").strip():
            findings.append(Finding("HTML004", f"section id='{name}' is missing or empty"))
    if any(figure is None or not page.figures[figure].strip() for figure in page.visuals):
        findings.append(Finding("HTML005", "a visual has no <figure> with a <figcaption> explaining how to read it"))
    findings += check_numbers(page, result_dir, project_root, manifest)
    findings += check_model_figures(page, manifest)
    if page.bare:
        findings.append(Finding("HTML006W", f"numbers without a data source: {len(page.bare)}", warning=True))
    return findings
