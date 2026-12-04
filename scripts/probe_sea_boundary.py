"""Evidence for the sea-cell decision (option a -> fallback c, 2026-12-04).

Tests whether any layer in the primary package separates Gulf of Carpentaria (sea) cells from land:
 1. AusLAMP S6/P4 (land-only MT acquisition) - is the sea zero/distinct?
 2. AusREM D3/P3 zeros - do they trace the coast?
 3. Union of solid-geology-derived proxies - does mapped geology stop at the coast only?
Sample points are fixed, unambiguous locations (deep Gulf vs well-known inland towns).
Outputs: reports/sea_boundary_probe.md, reports/figures/sea_boundary_probe.png
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from osgeo import gdal  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.utils.config import REPO_ROOT, REPORTS_DIR, load_yaml  # noqa: E402

gdal.UseExceptions()
GDB = REPO_ROOT / "data/raw/130587_00_1/TISA_IOCG_Prospectivity/IOCG_Input_Data.gdb"
SEA = {"gulf_central": (138.5, -15.5), "gulf_south": (139.5, -16.5), "gulf_west": (137.0, -15.0)}
LAND = {"tennant_creek": (134.19, -19.65), "mount_isa": (139.4938, -20.7261), "cloncurry": (140.50, -20.70)}
SOLID_GEOLOGY = [
    "S1b",
    "S2",
    "S3a",
    "S3b",
    "S4",
    "S5",
    "D1a",
    "D1b",
    "D1c",
    "D2a",
    "D2b",
    "D2c",
    "D2d",
    "P1",
    "T1a",
    "T3",
]


def read(layer: str, decim: tuple[int, int] | None = None):
    ds = gdal.Open(f'OpenFileGDB:"{GDB}":{layer}_norm_int')
    b = ds.GetRasterBand(1)
    arr = b.ReadAsArray(buf_xsize=decim[0], buf_ysize=decim[1]) if decim else None
    return ds, b, arr


def sample(layer: str, pts: dict) -> dict:
    ds, b, _ = read(layer)
    gt = ds.GetGeoTransform()
    return {
        k: int(b.ReadAsArray(int((x - gt[0]) / gt[1]), int((y - gt[3]) / gt[5]), 1, 1)[0, 0])
        for k, (x, y) in pts.items()
    }


def main() -> int:
    fp = load_yaml("grid")["footprint"]
    ext = [fp["lon_min"], fp["lon_max"], fp["lat_min"], fp["lat_max"]]
    lines = [
        "# Sea-cell boundary probe",
        "",
        "Question: does any layer in the two primary files reliably separate Gulf of Carpentaria (sea) "
        "cells from land? Values at fixed sample points (0..1000 GA-normalised):",
        "",
        "| layer | " + " | ".join(list(SEA) + list(LAND)) + " |",
        "|---" * (1 + len(SEA) + len(LAND)) + "|",
    ]
    for layer in ["S6", "P4", "D3", "P3", "P1", "S2"]:
        v = {**sample(layer, SEA), **sample(layer, LAND)}
        lines.append(f"| {layer} | " + " | ".join(str(v[k]) for k in list(SEA) + list(LAND)) + " |")

    decim = (1046, 900)
    union = None
    for n in SOLID_GEOLOGY:
        _, _, a = read(n, decim)
        union = (a > 0) if union is None else (union | (a > 0))
    fig, axs = plt.subplots(1, 3, figsize=(18, 5))
    for ax, n in zip(axs[:2], ["S6", "D3"], strict=True):
        _, _, a = read(n, decim)
        ax.imshow(a, extent=ext, interpolation="nearest")
        ax.set_title(f"{n}_norm_int")
    axs[2].imshow(union, extent=ext, interpolation="nearest")
    axs[2].set_title("any solid-geology proxy > 0")
    for ax in axs:
        for _k, (x, y) in SEA.items():
            ax.plot(x, y, "rx")
        for _k, (x, y) in LAND.items():
            ax.plot(x, y, "w+")
    (REPORTS_DIR / "figures").mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "figures" / "sea_boundary_probe.png", dpi=70)

    lines += [
        "",
        f"Union of {len(SOLID_GEOLOGY)} solid-geology proxies > 0 covers {union.mean():.1%} of the "
        "footprint; its empty areas include the Gulf AND large covered land areas.",
        "",
        "![probe](figures/sea_boundary_probe.png)",
        "",
        "## Conclusion",
        "",
        "- AusLAMP S6/P4: smooth long-wavelength fields continue across the Gulf; sea samples are at the "
        "class *maximum* (likely conductive seawater/sediments), so they are not a land mask and will "
        "*raise* sea-cell values for these layers.",
        "- AusREM D3/P3: coarse blocks continuous over the sea; zeros are one isolated block per layer, "
        "not the coast.",
        "- Solid-geology union: absent over the sea but also over extensive covered land - not a coastline.",
        "",
        "**No reliable data-derived sea boundary exists in the primary files. Sea cells are kept and "
        "documented as a known limitation** (configs/grid.yaml `sea_mask: null`). Phase 2+ must state that "
        "Gulf cells inherit AusLAMP-high values; targets in the Gulf must be read with that caveat.",
    ]
    (REPORTS_DIR / "sea_boundary_probe.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
