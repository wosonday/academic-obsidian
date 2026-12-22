"""Model evaluation template: right metrics, real gaps handled, prose kept, five views required."""

import json
from pathlib import Path
import shutil
import sys
from lab_fixture import temporary_project
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates/report-model"
sys.path[:0] = [str(ROOT / "scripts"), str(TEMPLATE)]

import build_report  # noqa: E402
from lab_html import lint_html  # noqa: E402

HEAD = "date,period,observed,simulated\n"


class ReportModelTests(unittest.TestCase):
    def setUp(self):
        self.folder = temporary_project(self) / "report"
        shutil.copytree(TEMPLATE, self.folder, ignore=shutil.ignore_patterns("__pycache__"))
        self.report = self.folder / "report.html"

    def codes(self):
        return [(f.code, f.warning) for f in lint_html(self.folder, self.folder)]

    def manifest(self, **changes):
        path = self.folder / "manifest.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), **changes}), encoding="utf-8")

    def test_metrics_by_hand(self):
        same = build_report.evaluate([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
        self.assertEqual([round(same[name], 12) for name in ("nse", "kge", "pbias")], [1, 1, 0])
        # doubled flow: r = 1, alpha = 2, beta = 2, so KGE = 1 - sqrt(2); NSE = 1 - 14/2
        double = build_report.evaluate([1.0, 2.0, 3.0], [2.0, 4.0, 6.0])
        self.assertAlmostEqual(double["kge"], 1 - 2 ** 0.5)
        self.assertAlmostEqual(double["nse"], -6)
        self.assertAlmostEqual(double["pbias"], -100)
        self.assertEqual(build_report.low_flow([float(n) for n in range(1, 101)]), 6)

    def test_template_passes_and_rebuilds_identically(self):
        self.assertEqual(self.codes(), [])
        names = ("report.html", "manifest.json", "data/metrics.csv")
        before = [(self.folder / name).read_bytes() for name in names]
        build_report.build(self.folder)
        self.assertEqual([(self.folder / name).read_bytes() for name in names], before)

    def test_new_data_updates_numbers_and_keeps_prose(self):
        self.report.write_text(self.report.read_text(encoding="utf-8").replace("Thiếu nước ở cả lũ lẫn kiệt", "Lời tự viết"), encoding="utf-8")
        rows = ["2001-01-01,calibration,1,2", "2001-01-02,calibration,,5", "2001-01-03,calibration,3,", "2001-01-04,calibration,4,4",
                "2001-01-05,validation,0,1", "2001-01-06,validation,6,0", "2001-01-07,validation,3,3"]
        (self.folder / "data/series.csv").write_text(HEAD + "\n".join(rows) + "\n", encoding="utf-8")
        build_report.build(self.folder)
        self.assertEqual(self.codes(), [])
        self.assertIn("Lời tự viết", self.report.read_text(encoding="utf-8"))
        self.assertIn("calibration,2,", (self.folder / "data/metrics.csv").read_text(encoding="utf-8"))

    def test_missing_days_break_the_line(self):
        # h0 keeps a single day between two gaps visible
        self.assertEqual(build_report.line([(0, 0), (1, 1), None, (3, 3)], "a"),
                         '<path class="a" d="M0.0,0.0h0L1.0,1.0M3.0,3.0h0"/>')

    def series(self, *rows):
        path = self.folder / "data/series.csv"
        path.write_text(HEAD + "\n".join(rows) + "\n", encoding="utf-8")
        return build_report.read_series(path)

    def test_absent_dates_keep_their_width_and_break_the_line(self):
        rows = self.series("2001-01-01,a,1,1", "2001-01-02,a,2,2", "2001-01-03,a,2,2", "2001-01-11,a,3,3")
        points = build_report.time_points(rows, [1, 2, 2, 3], lambda value: value)
        self.assertEqual([None if p is None else p[0] for p in points], [50, 120, 190, None, 750])
        months = self.series("2001-01-01,a,1,1", "2001-02-01,a,2,2", "2001-03-01,a,2,2")
        self.assertNotIn(None, build_report.time_points(months, [1, 2, 2], lambda value: value))

    def test_dates_out_of_order_are_refused(self):
        with self.assertRaisesRegex(ValueError, "2001-01-01"):
            self.series("2001-01-02,a,1,1", "2001-01-01,a,2,2")

    def test_axes_always_have_enough_labels(self):
        for reach in (1, 4.1, 41, 49, 99, 260):
            with self.subTest(reach=reach):
                self.assertGreaterEqual(len(build_report.residual_ticks(reach)), 3)
        for low, high in ((12, 18), (1.1, 1.9), (0.02, 900), (5, 300)):
            with self.subTest(low=low, high=high):
                self.assertGreaterEqual(len(build_report.log_ticks(low, high)), 2)

    def test_zero_flow_is_reported_in_the_figure(self):
        rows = self.series("2001-01-01,a,0,1", "2001-01-02,a,2,0", "2001-01-03,a,5,4")
        self.assertIn("không vẽ 2 giá trị bằng 0", build_report.draw_flow_duration(rows))

    def test_missing_view_warns_only_for_declared_reports(self):
        for name in ("scatter", "metrics"):
            with self.subTest(name=name):
                original = self.report.read_text(encoding="utf-8")
                self.report.write_text(original.replace(f'data-figure="{name}"', ""), encoding="utf-8")
                self.assertEqual(self.codes(), [("HTML008W", True)])
                self.report.write_text(original, encoding="utf-8")
        self.report.write_text(original.replace('data-figure="scatter"', ""), encoding="utf-8")
        self.manifest(report_type=None)
        self.assertEqual(self.codes(), [])

    def test_unknown_report_type_warns(self):
        self.manifest(report_type="model_evaluation")
        self.assertEqual(self.codes(), [("HTML008W", True)])


if __name__ == "__main__":
    unittest.main()
