"""Result hygiene lint (RES001-RES006) for research bundles and point-data outputs."""

from __future__ import annotations

import json
from pathlib import Path
import re

from lab_html import Finding

MANIFEST_REQUIRED = ("params", "command", "files", "report_inputs")
TEMP_SUFFIXES = (".tmp", ".bak", ".orig")
TEMP_NAMES = frozenset({".bcflow-writing"})
RUN_DIR_PATTERN = re.compile(r"^run_\d{8}_\d{6}(_\d+)?$")
DIAGNOSTIC_FILES = frozenset({"adj.nc", "evaluation.csv", "change_signal.csv"})
FUTURE_SCENARIOS = frozenset({
    "ssp126", "ssp245", "ssp370", "ssp585",
    "g6sulfur", "g6solar", "rcp26", "rcp45", "rcp60", "rcp85",
})
CONFIG_SUFFIXES = frozenset({".yaml", ".yml", ".json"})


def _load_manifest_dict(bundle: Path, prefix: str) -> tuple[dict | None, list[tuple[str, Finding]]]:
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        return None, [(prefix, Finding("RES001", "missing manifest.json"))]
    try:  # boundary: io
        data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return None, [(f"{prefix}/manifest.json", Finding("RES001", f"unreadable manifest.json: {error}"))]
    if not isinstance(data, dict):
        return None, [(f"{prefix}/manifest.json", Finding("RES001", "manifest.json must be a JSON object"))]
    missing = [key for key in MANIFEST_REQUIRED if key not in data]
    if "exp_id" not in data and "bundle_id" not in data:
        missing.append("exp_id|bundle_id")
    if missing:
        return data, [(f"{prefix}/manifest.json", Finding("RES001", f"missing keys: {', '.join(missing)}"))]
    return data, []


def _extract_declared_paths(manifest: dict) -> list[str]:
    found: list[str] = []
    files = manifest.get("files")
    if isinstance(files, list):
        found.extend(item for item in files if isinstance(item, str))
    elif isinstance(files, dict):
        found.extend(key for key in files if isinstance(key, str))
    report_inputs = manifest.get("report_inputs")
    if isinstance(report_inputs, dict):
        found.extend(key for key in report_inputs if isinstance(key, str))
    elif isinstance(report_inputs, list):
        found.extend(item for item in report_inputs if isinstance(item, str))
    return sorted(set(found))


def _is_safe_relative(raw: str, bundle: Path) -> Path | None:
    if not raw or "\x00" in raw:
        return None
    normalized = raw.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        return None
    rel = Path(normalized)
    if ".." in rel.parts:
        return None
    base = bundle.resolve()
    target = (base / rel).resolve()
    if not target.is_relative_to(base):
        return None
    return target


def _check_declared_files(bundle: Path, manifest: dict, prefix: str) -> tuple[set[str], list[tuple[str, Finding]]]:
    findings: list[tuple[str, Finding]] = []
    declared_norm: set[str] = set()
    for raw in _extract_declared_paths(manifest):
        target = _is_safe_relative(raw, bundle)
        if target is None:
            findings.append((f"{prefix}/manifest.json", Finding("RES002", f"unsafe declared path: {raw!r}")))
            continue
        if not target.is_file():
            findings.append((f"{prefix}/manifest.json", Finding("RES002", f"declared file missing: {raw}")))
            continue
        declared_norm.add(target.relative_to(bundle.resolve()).as_posix())
    return declared_norm, findings


def _check_orphan_data(bundle: Path, declared_norm: set[str], prefix: str) -> list[tuple[str, Finding]]:
    data_dir = bundle / "data"
    if not data_dir.is_dir():
        return []
    base = bundle.resolve()
    findings: list[tuple[str, Finding]] = []
    for path in sorted(data_dir.rglob("*")):
        if not path.is_file():
            continue
        rel_posix = path.resolve().relative_to(base).as_posix()
        if rel_posix not in declared_norm:
            findings.append((f"{prefix}/{rel_posix}", Finding("RES004", "orphan file in data/ not declared in manifest.json")))
    return findings


def _is_temp_file(name: str) -> bool:
    return name in TEMP_NAMES or name.startswith("~$") or name.lower().endswith(TEMP_SUFFIXES)


def _walk_stray(root: Path, project: Path, *, skip_hidden: bool) -> list[tuple[str, Finding]]:
    findings: list[tuple[str, Finding]] = []
    if not root.is_dir():
        return findings
    stack = [root]
    while stack:
        current = stack.pop()
        for entry in sorted(current.iterdir(), key=lambda p: p.name):
            rel = entry.relative_to(project).as_posix()
            if entry.is_dir():
                if skip_hidden and entry.name.startswith(("_", ".")):
                    continue
                if RUN_DIR_PATTERN.match(entry.name):
                    findings.append((rel, Finding("RES003", "leftover timestamped run_* directory")))
                    continue
                stack.append(entry)
            elif entry.is_file() and _is_temp_file(entry.name):
                findings.append((rel, Finding("RES003", "temporary or stray marker file")))
    return findings


def _check_processed_bias_outputs(project: Path) -> list[tuple[str, Finding]]:
    findings: list[tuple[str, Finding]] = []
    for rel_root in ("data/processed", "data/raw"):
        root = project / rel_root
        if not root.is_dir():
            continue
        dirs_seen: set[Path] = {root}
        for path in sorted(root.rglob("*")):
            if path.is_dir():
                dirs_seen.add(path)
                continue
            rel = path.relative_to(project).as_posix()
            low_name = path.name.lower()
            if low_name in DIAGNOSTIC_FILES:
                findings.append((rel, Finding("RES005", f"redundant diagnostic output '{path.name}' in {rel_root}/")))
            elif low_name.endswith(("hist_eval.csv", "hist_eval.nc")):
                parts_lower = {part.lower() for part in path.relative_to(root).parts[:-1]}
                if parts_lower & FUTURE_SCENARIOS:
                    findings.append((rel, Finding("RES005", "hist_eval duplicated under a future scenario folder")))
        for folder in sorted(dirs_seen):
            csv_stems = {p.stem for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".csv"}
            for p in sorted(folder.iterdir()):
                if p.is_file() and p.suffix.lower() == ".nc" and p.stem in csv_stems:
                    rel = p.relative_to(project).as_posix()
                    findings.append((rel, Finding("RES005", f"duplicate NetCDF paired with '{p.stem}.csv'")))
    return findings


def _check_generated_configs(project: Path) -> list[tuple[str, Finding]]:
    gen_dir = project / "configs" / "generated"
    if not gen_dir.is_dir():
        return []
    hits = [
        p for p in sorted(gen_dir.rglob("*"))
        if p.is_file() and p.suffix.lower() in CONFIG_SUFFIXES
    ]
    if not hits:
        return []
    return [(
        "configs/generated",
        Finding("RES006", f"found {len(hits)} auto-generated config file(s); pass config dicts via Python API"),
    )]


def lint_results(project: Path) -> list[tuple[str, Finding]]:
    """Run RES001-RES006 hygiene checks on results/, data/processed/, data/raw/, and configs/generated/."""
    base = project.resolve()
    findings: list[tuple[str, Finding]] = []
    results_dir = base / "results"
    if results_dir.is_dir():
        bundles = sorted(p for p in results_dir.iterdir() if p.is_dir() and not p.name.startswith(("_", ".")))
        for bundle in bundles:
            prefix = f"results/{bundle.name}"
            manifest, schema_findings = _load_manifest_dict(bundle, prefix)
            findings.extend(schema_findings)
            if manifest is not None:
                declared, file_findings = _check_declared_files(bundle, manifest, prefix)
                findings.extend(file_findings)
                findings.extend(_check_orphan_data(bundle, declared, prefix))
        findings.extend(_walk_stray(results_dir, base, skip_hidden=True))
    findings.extend(_walk_stray(base / "data" / "processed", base, skip_hidden=False))
    findings.extend(_walk_stray(base / "data" / "raw", base, skip_hidden=False))
    findings.extend(_check_processed_bias_outputs(base))
    findings.extend(_check_generated_configs(base))
    return findings
