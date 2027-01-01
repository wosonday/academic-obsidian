"""Unit tests for RES001-RES006 result hygiene lint and lab_check results CLI."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lab_results import lint_results


def _write_clean_project(root: Path) -> Path:
    bundle = root / "results" / "bias_correct"
    (bundle / "data").mkdir(parents=True)
    (bundle / "report.html").write_text("<html></html>\n", encoding="utf-8")
    (bundle / "data" / "metrics.csv").write_text("k,v\na,1\n", encoding="utf-8")
    manifest = {
        "exp_id": "bias_correct",
        "bundle_id": "bias_correct",
        "params": {},
        "command": "run()",
        "files": ["report.html", "data/metrics.csv"],
        "report_inputs": {"data/metrics.csv": "abc123"},
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    hist_dir = root / "data" / "processed" / "GCM" / "r1" / "historical"
    hist_dir.mkdir(parents=True)
    (hist_dir / "precip.csv").write_text("time,A\n", encoding="utf-8")
    (hist_dir / "precip_hist_eval.csv").write_text("time,station\n", encoding="utf-8")
    raw_dir = root / "data" / "raw" / "GCM" / "r1" / "ssp585"
    raw_dir.mkdir(parents=True)
    (raw_dir / "precip.csv").write_text("time,A\n", encoding="utf-8")
    return bundle


def _codes(project: Path) -> set[str]:
    return {finding.code for _, finding in lint_results(project)}


class LabResultsTests(unittest.TestCase):
    def test_empty_and_clean_projects_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(lint_results(root), [])
            _write_clean_project(root)
            self.assertEqual(lint_results(root), [])

    def test_res001_missing_manifest_and_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = _write_clean_project(root)
            (bundle / "manifest.json").write_text('{"params": {}}', encoding="utf-8")
            self.assertIn("RES001", _codes(root))
            (bundle / "manifest.json").unlink()
            self.assertIn("RES001", _codes(root))

    def test_res002_missing_and_escaping_declared_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = _write_clean_project(root)
            mf = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
            mf["files"].append("data/missing.csv")
            mf["report_inputs"]["../escape.csv"] = "deadbeef"
            (bundle / "manifest.json").write_text(json.dumps(mf), encoding="utf-8")
            hits = [f for _, f in lint_results(root) if f.code == "RES002"]
            self.assertEqual(len(hits), 2)

    def test_res003_stray_temp_files_and_run_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_project(root)
            (root / "results" / "bias_correct" / "notes.tmp").write_text("x", encoding="utf-8")
            (root / "data" / "processed" / ".bcflow-writing").write_text("", encoding="utf-8")
            (root / "data" / "processed" / "run_20261231_120000").mkdir(parents=True)
            (root / "results" / "_archive" / "old.tmp").parent.mkdir(parents=True, exist_ok=True)
            (root / "results" / "_archive" / "old.tmp").write_text("ok", encoding="utf-8")
            hits = [f for _, f in lint_results(root) if f.code == "RES003"]
            self.assertEqual(len(hits), 3)

    def test_res004_orphan_data_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = _write_clean_project(root)
            (bundle / "data" / "orphan.csv").write_text("a,b\n", encoding="utf-8")
            self.assertIn("RES004", _codes(root))

    def test_res005_processed_bias_junk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_project(root)
            fut = root / "data" / "processed" / "GCM" / "r1" / "G6sulfur"
            fut.mkdir(parents=True)
            (fut / "precip.csv").write_text("time,A\n", encoding="utf-8")
            (fut / "precip.nc").write_bytes(b"")
            (fut / "adj.nc").write_bytes(b"")
            (fut / "precip_hist_eval.csv").write_text("time,station\n", encoding="utf-8")
            hits = [f for _, f in lint_results(root) if f.code == "RES005"]
            self.assertEqual(len(hits), 3)

    def test_res006_generated_configs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_project(root)
            gen = root / "configs" / "generated"
            gen.mkdir(parents=True)
            (gen / "run1.yaml").write_text("a: 1\n", encoding="utf-8")
            self.assertIn("RES006", _codes(root))

    def test_lab_check_results_cli_exit_codes(self) -> None:
        script = str(ROOT / "scripts" / "lab_check.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_clean_project(root)
            ok = subprocess.run([sys.executable, "-B", script, "results", str(root)], capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            (root / "data" / "processed" / "adj.nc").write_bytes(b"")
            bad = subprocess.run([sys.executable, "-B", script, "results", str(root)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
            self.assertIn("RES005", bad.stdout)


if __name__ == "__main__":
    unittest.main()
