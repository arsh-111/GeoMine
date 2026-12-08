"""Download + verify all sources in configs/data_sources.yaml; extract the GA geodatabase ZIP.

Writes reports/download_manifest.json and reports/download_manifest.md.
Exit code 1 if a *primary* source fails; reference-file failures are logged loudly but
do not stop the run (labels read configs/deposit_classes.yaml, not Appendix C).

Usage: python scripts/download_data.py [--force]
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.ingestion.download import download_one, safe_extract  # noqa: E402
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402

log = logging.getLogger("download")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-download even if file exists")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    cfg = load_yaml("data_sources")
    results = []
    for key, spec in cfg["sources"].items():
        res = download_one(key, spec, REPO_ROOT, force=args.force)
        if res.status == "ok" and spec.get("extract_to"):
            out = REPO_ROOT / spec["extract_to"]
            try:
                if out.exists() and any(out.iterdir()) and not args.force:
                    res.readability_detail += f"; already extracted to {spec['extract_to']}"
                else:
                    names = safe_extract(REPO_ROOT / spec["dest"], out)
                    res.readability_detail += f"; extracted {len(names)} members to {spec['extract_to']}"
            except Exception as exc:
                res.errors.append(f"extract failed: {type(exc).__name__}: {exc}")
                res.status = "failed"
                log.error("[%s] extraction failed: %s", key, exc)
        results.append(res.to_dict())

    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "download_manifest.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    lines = [
        "# Download manifest",
        "",
        f"Licence: {cfg['licence']}. {cfg['attribution']}",
        "",
        "| key | role | HTTP | bytes | sha256 (first 16) | checksum | readable | status | detail / errors |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        detail = "; ".join(r["errors"]) if r["errors"] else r["readability_detail"]
        sha = (r["sha256"] or "")[:16]
        lines.append(
            f"| {r['key']} | {r['role']} | {r['http_status']} | {r['bytes']} | {sha} | "
            f"{r['checksum_status']} | {r['readable']} | {r['status']} | {detail} |"
        )
    (REPORTS_DIR / "download_manifest.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    primary_failed = [r["key"] for r in results if r["role"] == "primary" and r["status"] != "ok"]
    ref_failed = [r["key"] for r in results if r["role"] != "primary" and r["status"] != "ok"]
    if ref_failed:
        log.error("REFERENCE FILES FAILED (continuing; note in REPORT.md): %s", ref_failed)
    if primary_failed:
        log.error("PRIMARY SOURCES FAILED: %s", primary_failed)
        return 1
    log.info("All primary sources OK.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
