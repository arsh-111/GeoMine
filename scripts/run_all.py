"""Single pipeline entry point (CLAUDE.md §2, §5 step 1): raw downloads -> reports + artefacts.

Runs each step as a subprocess so every step keeps its own exit code and log; the pipeline stops at the
first failing step (never silently skips). Steps completed so far (Phases 1-2):

  download -> smoke -> inventory -> layer_audit -> grid -> labels -> features -> baseline

Usage (inside the pipeline container, repo mounted at /app):
  python scripts/run_all.py                       # everything (inventory ~20 min, layer_audit ~6 min)
  python scripts/run_all.py --skip inventory layer_audit
  python scripts/run_all.py --only features baseline
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
STEPS: list[tuple[str, list[str]]] = [
    ("download", ["scripts/download_data.py"]),
    ("smoke", ["scripts/smoke_test_gdal.py"]),
    ("inventory", ["scripts/inventory.py"]),
    ("layer_audit", ["scripts/layer_audit.py"]),
    ("grid", ["scripts/build_grid.py"]),
    ("labels", ["scripts/build_labels.py"]),
    ("features", ["scripts/build_features.py"]),
    ("baseline", ["scripts/build_baseline.py"]),
    ("ga_reference", ["scripts/build_ga_reference.py"]),
    ("train_evaluate", ["scripts/train_evaluate.py"]),
    ("failure_analysis", ["scripts/failure_analysis.py"]),
    ("stretch", ["scripts/stretch_uncertainty_ablation.py"]),
    ("baseline_sensitivity", ["scripts/baseline_sensitivity.py"]),
    ("explanations", ["scripts/build_explanations.py"]),
    ("layers", ["scripts/render_layers.py"]),
]
log = logging.getLogger("run_all")


def select_steps(only: list[str] | None, skip: list[str] | None) -> list[tuple[str, list[str]]]:
    names = [n for n, _ in STEPS]
    unknown = [s for s in (only or []) + (skip or []) if s not in names]
    if unknown:
        raise SystemExit(f"unknown step(s) {unknown}; valid: {names}")
    return [(n, a) for n, a in STEPS if (not only or n in only) and n not in (skip or [])]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", metavar="STEP")
    ap.add_argument("--skip", nargs="+", metavar="STEP")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    timings = []
    for name, cmd in select_steps(args.only, args.skip):
        log.info("=== step %s: %s", name, " ".join(cmd))
        t0 = time.time()
        rc = subprocess.call([sys.executable, *cmd], cwd=REPO_ROOT)
        timings.append((name, rc, time.time() - t0))
        if rc != 0:
            log.error("step %s FAILED (exit %d) - pipeline stopped", name, rc)
            break
    for name, rc, dt in timings:
        log.info("%-12s %-7s %7.1f s", name, "ok" if rc == 0 else f"FAIL({rc})", dt)
    return 0 if timings and all(rc == 0 for _, rc, _ in timings) else 1


if __name__ == "__main__":
    sys.exit(main())
