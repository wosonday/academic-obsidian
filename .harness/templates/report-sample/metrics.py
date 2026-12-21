# Nguồn academic/templates/report-sample/metrics.py · 2026-12-19
"""Compute NSE and PBIAS for each period from data/discharge.csv into data/metrics.csv."""

import csv
import io
from pathlib import Path


def calculate_nse(observed: list[float], simulated: list[float]) -> float:
    mean = sum(observed) / len(observed)
    error = sum((o - s) ** 2 for o, s in zip(observed, simulated))
    spread = sum((o - mean) ** 2 for o in observed)
    return 1 - error / spread


def calculate_pbias(observed: list[float], simulated: list[float]) -> float:
    """Positive means the model underestimates (Moriasi et al. convention)."""
    return 100 * sum(o - s for o, s in zip(observed, simulated)) / sum(observed)


def main() -> None:
    folder = Path(__file__).parent / "data"
    with (folder / "discharge.csv").open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    handle = io.StringIO()
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(["period", "months", "nse", "pbias", "peak_observed", "peak_simulated"])
    for period in ("calibration", "validation"):
        observed = [float(r["observed"]) for r in rows if r["period"] == period]
        simulated = [float(r["simulated"]) for r in rows if r["period"] == period]
        writer.writerow([period, len(observed), f"{calculate_nse(observed, simulated):.4f}",
                         f"{calculate_pbias(observed, simulated):.2f}", max(observed), max(simulated)])
    (folder / "metrics.csv").write_bytes(handle.getvalue().encode())


if __name__ == "__main__":
    main()
