"""Draw the model evaluation report from data/series.csv.

series.csv has the columns date (YYYY-MM-DD, ascending), period, observed, simulated; blank means missing.
Each run rewrites metrics.csv, manifest.json, every <!-- draw:NAME --> block and every marked number in
report.html. Text written by hand stays as it is, so read the conclusions again after new data.
"""

import csv
from datetime import date
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import median


UNIT = "m³/s"
NAMES = {"calibration": "Hiệu chỉnh", "validation": "Kiểm định"}
METRICS = ("days", "nse", "kge", "pbias", "peak_observed", "peak_simulated", "low_observed", "low_simulated")
LABELS = ("Số giá trị có đủ cặp", "NSE", "KGE", "PBIAS (%)", f"Đỉnh quan trắc ({UNIT})", f"Đỉnh mô phỏng ({UNIT})",
          f"Q95 quan trắc ({UNIT})", f"Q95 mô phỏng ({UNIT})")
WIDTH, LEFT, RIGHT = 760, 50, 750


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def low_flow(flows: list[float]) -> float:
    """Flow reached or exceeded 95% of the time."""
    return sorted(flows, reverse=True)[math.ceil(0.95 * len(flows)) - 1]


def evaluate(observed: list[float], simulated: list[float]) -> dict[str, float]:
    """NSE, KGE (Gupta et al. 2009) and PBIAS (positive means the model is too low)."""
    mean_o, mean_s = mean(observed), mean(simulated)
    spread_o = math.sqrt(sum((o - mean_o) ** 2 for o in observed))
    spread_s = math.sqrt(sum((s - mean_s) ** 2 for s in simulated))
    r = sum((o - mean_o) * (s - mean_s) for o, s in zip(observed, simulated)) / (spread_o * spread_s)
    error = sum((o - s) ** 2 for o, s in zip(observed, simulated))
    return {
        "days": len(observed),
        "nse": 1 - error / spread_o ** 2,
        "kge": 1 - math.sqrt((r - 1) ** 2 + (spread_s / spread_o - 1) ** 2 + (mean_s / mean_o - 1) ** 2),
        "pbias": 100 * (sum(observed) - sum(simulated)) / sum(observed),
        "peak_observed": max(observed), "peak_simulated": max(simulated),
        "low_observed": low_flow(observed), "low_simulated": low_flow(simulated),
    }


def read_series(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [{"date": row["date"], "day": date.fromisoformat(row["date"]).toordinal(), "period": row["period"],
                 "observed": float(row["observed"]) if row["observed"].strip() else None,
                 "simulated": float(row["simulated"]) if row["simulated"].strip() else None}
                for row in csv.DictReader(handle)]
    for before, after in zip(rows, rows[1:]):
        if after["day"] <= before["day"]:
            raise ValueError(f"series.csv: {after['date']} must come after {before['date']}")
    return rows


def complete(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["observed"] is not None and row["simulated"] is not None]


def nice_step(span: float) -> float:
    power = 10 ** math.floor(math.log10(span / 4))
    return next(power * factor for factor in (1, 2, 5, 10) if power * factor >= span / 4)


def text(x: float, y: float, words: str, anchor: str = "middle") -> str:
    return f'<text x="{x:.0f}" y="{y:.0f}" text-anchor="{anchor}">{words}</text>'


def line(points: list, name: str) -> str:
    """One path; None in the points leaves a gap instead of joining across missing days."""
    parts, start = [], True
    for point in points:
        if point is not None:
            parts.append(f"M{point[0]:.1f},{point[1]:.1f}h0" if start else f"L{point[0]:.1f},{point[1]:.1f}")
        start = point is None
    return f'<path class="{name}" d="{"".join(parts)}"/>'


def rule(x1: float, y1: float, x2: float, y2: float, name: str = "grid") -> str:
    return f'<path class="{name}" d="M{x1:.1f},{y1:.1f}L{x2:.1f},{y2:.1f}"/>'


def svg(height: int, label: str, body: list[str], width: int = WIDTH) -> str:
    return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}">\n' + "\n".join(body) + "\n</svg>"


def time_x(rows: list[dict], row: dict) -> float:
    return LEFT + (RIGHT - LEFT) * (row["day"] - rows[0]["day"]) / (rows[-1]["day"] - rows[0]["day"])


def time_points(rows: list[dict], values: list, y) -> list:
    """Points placed by date; a blank value, or dates absent from the file, becomes None."""
    usual = median(after["day"] - before["day"] for before, after in zip(rows, rows[1:]))
    points = []
    for index, (row, value) in enumerate(zip(rows, values)):
        if index and row["day"] - rows[index - 1]["day"] > 1.5 * usual:
            points.append(None)
        points.append(None if value is None else (time_x(rows, row), y(value)))
    return points


def residual_ticks(reach: float) -> list[float]:
    step = nice_step(1.6 * reach)
    count = int(reach / step + 1e-9)
    return [step * k for k in range(-count, count + 1)]


def log_ticks(low: float, high: float) -> list[float]:
    """1, 2, 5 steps; a range too narrow for those gets evenly spaced values."""
    powers = range(math.floor(math.log10(low)), math.ceil(math.log10(high)) + 1)
    ticks = [tick for power in powers for tick in (10.0 ** power * factor for factor in (1, 2, 5)) if low <= tick <= high]
    if len(ticks) >= 2 or low == high:
        return ticks
    step = nice_step(high - low)
    return [step * k for k in range(math.ceil(low / step), int(high / step) + 1)]


def time_frame(rows: list[dict], bottom: float) -> list[str]:
    """Year labels under the axis and a dashed line where the period changes."""
    body = [text(LEFT, 12, NAMES.get(rows[0]["period"], rows[0]["period"]), "start")]
    for index in range(1, len(rows)):
        if rows[index]["period"] != rows[index - 1]["period"]:
            x = time_x(rows, rows[index])
            body += [rule(x, 0, x, bottom, "split"),
                     text(x + 6, 12, NAMES.get(rows[index]["period"], rows[index]["period"]), "start")]
    starts = {}
    for row in rows:
        starts.setdefault(row["date"][:4], time_x(rows, row))
    every = math.ceil(len(starts) / 14)
    return body + [text(x, bottom + 16, year, "start") for year, x in list(starts.items())[::every] if x < RIGHT - 30]


def draw_hydrograph(rows: list[dict]) -> str:
    top = max(row[key] for row in rows for key in ("observed", "simulated") if row[key] is not None)
    y = lambda value: 220 - 200 * value / top
    step = nice_step(top)
    ticks = [step * k for k in range(int(top / step) + 1)]
    body = [rule(LEFT, y(t), RIGHT, y(t)) + text(LEFT - 6, y(t) + 4, f"{t:g}", "end") for t in ticks]
    for name in ("observed", "simulated"):
        body.append(line(time_points(rows, [row[name] for row in rows], y), name))
    return svg(240, "Lưu lượng quan trắc và mô phỏng theo ngày", body + time_frame(rows, 220))


def draw_residuals(rows: list[dict]) -> str:
    errors = [None if None in (row["observed"], row["simulated"]) else row["observed"] - row["simulated"] for row in rows]
    reach = max(abs(error) for error in errors if error is not None) or 1
    y = lambda value: 90 - 68 * value / reach
    body = [rule(LEFT, y(t), RIGHT, y(t)) + text(LEFT - 6, y(t) + 4, f"{t:g}", "end") for t in residual_ticks(reach)]
    body.append(line(time_points(rows, errors, y), "error"))
    return svg(182, "Phần dư theo ngày", body + time_frame(rows, 162))


def draw_scatter(rows: list[dict]) -> str:
    pairs = complete(rows)
    top = max(max(row["observed"], row["simulated"]) for row in pairs)
    x = lambda value: LEFT + 300 * value / top
    y = lambda value: 310 - 300 * value / top
    step = nice_step(top)
    body = []
    for t in [step * k for k in range(int(top / step) + 1)]:
        body.append(rule(LEFT, y(t), 350, y(t)) + text(LEFT - 6, y(t) + 4, f"{t:g}", "end") + text(x(t), 326, f"{t:g}"))
    last = rows[-1]["period"]
    for name, is_last in (("before", False), ("latest", True)):
        # zero-length strokes with round caps draw every dot in one path
        dots = [f"M{x(row['observed']):.0f},{y(row['simulated']):.0f}h0" for row in pairs if (row["period"] == last) == is_last]
        body.append(f'<path class="{name}" d="{"".join(dots)}"/>')
    body += [rule(x(0), y(0), x(top), y(top), "split"), text(350, 344, f"quan trắc ({UNIT})", "end"),
             text(LEFT + 6, 14, f"mô phỏng ({UNIT})", "start")]
    return svg(350, "Mô phỏng so với quan trắc, kèm đường 1:1", body, 360)


def draw_flow_duration(rows: list[dict]) -> str:
    """Sorted flows of the last period on a log axis; zero flow has no logarithm, so the figure says how many were left out."""
    pairs = complete([row for row in rows if row["period"] == rows[-1]["period"]])
    curves = {name: sorted((row[name] for row in pairs), reverse=True) for name in ("observed", "simulated")}
    flows_drawn = [flow for flows in curves.values() for flow in flows if flow > 0]
    zeros = 2 * len(pairs) - len(flows_drawn)
    low, high = math.log10(min(flows_drawn)), math.log10(max(flows_drawn))
    x = lambda share: LEFT + 300 * share
    y = lambda flow: 310 - 290 * (math.log10(flow) - low) / (high - low)
    body = [text(x(share / 100), 326, f"{share}") for share in (0, 25, 50, 75, 100)]
    for tick in log_ticks(min(flows_drawn), max(flows_drawn)):
        body.append(rule(LEFT, y(tick), 350, y(tick)) + text(LEFT - 6, y(tick) + 4, f"{tick:g}", "end"))
    for name, flows in curves.items():
        body.append(line([(x((i + 1) / (len(flows) + 1)), y(flow)) for i, flow in enumerate(flows) if flow > 0], name))
    body += [text(350, 344, "% thời gian bằng hoặc vượt", "end"), text(350, 14, f"{NAMES.get(rows[-1]['period'], rows[-1]['period'])} ({UNIT}, thang log)", "end")]
    if zeros:
        body.append(text(LEFT + 6, 304, f"không vẽ {zeros} giá trị bằng 0", "start"))
    return svg(350, "Đường duy trì lưu lượng của giai đoạn cuối", body, 360)


def marked(row: int, column: str, shown: str) -> str:
    return f'<span data-src="data/metrics.csv" data-row="{row}" data-col="{column}">{shown}</span>'


def draw_metrics(table: list[dict]) -> str:
    head = "".join(f"<th>{NAMES.get(row['period'], row['period'])}</th>" for row in table)
    lines = [f"<table><tr><th></th>{head}</tr>"]
    for column, label in zip(METRICS, LABELS):
        cells = "".join(f"<td>{marked(i, column, row[column].replace('.', ','))}</td>" for i, row in enumerate(table, 1))
        lines.append(f"<tr><td>{label}</td>{cells}</tr>")
    return "\n".join(lines) + "</table>"


def write_metrics(rows: list[dict], path: Path) -> list[dict]:
    decimals = {"days": 0, "nse": 3, "kge": 3}
    table = []
    for period in dict.fromkeys(row["period"] for row in rows):
        pairs = complete([row for row in rows if row["period"] == period])
        values = evaluate([row["observed"] for row in pairs], [row["simulated"] for row in pairs])
        table.append({"period": period, **{name: f"{values[name]:.{decimals.get(name, 1)}f}" for name in METRICS}})
    lines = [",".join(("period", *METRICS))] + [",".join(row.values()) for row in table]
    path.write_bytes(("\n".join(lines) + "\n").encode())
    return table


def refresh_numbers(page: str, table: list[dict]) -> str:
    """Rewrite every marked number, keeping the number of decimals already shown."""
    def replace(match: re.Match) -> str:
        digits = len(match["shown"].partition(",")[2])
        value = float(table[int(match["row"]) - 1][match["column"]])
        return marked(int(match["row"]), match["column"], f"{value:.{digits}f}".replace(".", ","))
    pattern = r'<span data-src="data/metrics\.csv" data-row="(?P<row>\d+)" data-col="(?P<column>\w+)">(?P<shown>[^<]*)</span>'
    return re.sub(pattern, replace, page)


def build(folder: Path) -> None:
    rows = read_series(folder / "data/series.csv")
    table = write_metrics(rows, folder / "data/metrics.csv")
    report = folder / "report.html"
    page = refresh_numbers(report.read_text(encoding="utf-8"), table)
    blocks = {"hydrograph": draw_hydrograph(rows), "residuals": draw_residuals(rows), "scatter": draw_scatter(rows),
              "flow-duration": draw_flow_duration(rows), "metrics": draw_metrics(table)}
    for name, block in blocks.items():
        pattern = rf"(<!-- draw:{name} -->).*?(<!-- /draw -->)"
        page = re.sub(pattern, lambda match: f"{match[1]}\n{block}\n{match[2]}", page, flags=re.S)
    report.write_bytes(page.encode())
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in ("data/series.csv", "data/metrics.csv")}
    manifest = {"report_type": "model-evaluation", "script": "build_report.py", "report_inputs": hashes}
    (folder / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())


if __name__ == "__main__":
    build(Path(__file__).parent)
