"""Layer inventory of the GA File Geodatabase (CLAUDE.md §4 'Inventory').

Per layer: name, kind (raster/vector), geometry type, feature count, fields, CRS, extent,
raster dims / resolution / dtype / bands, NoData, processing status, errors.
A layer that fails to open is recorded with its error; it is never silently dropped.
"""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions()
# Never write .aux.xml sidecars next to raw data (raw data stays unchanged).
gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")

_DECIMATE_MAX = 1000  # max pixels per side for the approximate valid-fraction / unique-count read


def _band_stats(band, nodata, w: int, h: int) -> str:
    """Exact min/max/mean (streamed by GDAL) + approximate valid fraction / n_unique from a decimated read."""
    parts = []
    try:
        mn, mx, mean, std = band.ComputeStatistics(False)
        parts.append(f"min={mn:.6g} max={mx:.6g} mean={mean:.6g} std={std:.6g}")
    except Exception as exc:
        parts.append(f"stats_failed={type(exc).__name__}")
    scale = max(w, h) / _DECIMATE_MAX
    bw, bh = (max(1, int(w / scale)), max(1, int(h / scale))) if scale > 1 else (w, h)
    arr = band.ReadAsArray(buf_xsize=bw, buf_ysize=bh).astype("float64")
    valid = np.isfinite(arr) if nodata is None else (np.isfinite(arr) & (arr != nodata))
    nuniq = int(np.unique(arr[valid]).size) if valid.any() else 0
    approx = "" if scale <= 1 else "~"
    parts.append(f"valid_frac={approx}{valid.mean():.4f} n_unique={approx}{nuniq}")
    return " ".join(parts)


log = logging.getLogger(__name__)


@dataclass
class LayerRecord:
    name: str
    kind: str  # raster | vector | table
    status: str = "ok"  # ok | failed
    geometry_type: str | None = None
    feature_count: int | None = None
    fields: list[str] = field(default_factory=list)
    crs_name: str | None = None
    crs_epsg: str | None = None
    extent: list[float] | None = None  # [xmin, ymin, xmax, ymax] in layer CRS
    width: int | None = None
    height: int | None = None
    bands: int | None = None
    res_x: float | None = None
    res_y: float | None = None
    dtype: str | None = None
    nodata: str | None = None
    raster_stats: str | None = None  # min/max/mean/valid fraction (band 1, overview-free exact)
    source: str = ""
    errors: list[str] = field(default_factory=list)

    def to_row(self) -> dict:
        d = asdict(self)
        d["fields"] = ";".join(self.fields)
        d["errors"] = " | ".join(self.errors)
        d["extent"] = None if self.extent is None else ",".join(f"{v:.6f}" for v in self.extent)
        return d


def _crs(wkt_or_srs) -> tuple[str | None, str | None]:
    if wkt_or_srs is None:
        return None, None
    srs = wkt_or_srs if isinstance(wkt_or_srs, osr.SpatialReference) else osr.SpatialReference(wkt=wkt_or_srs)
    if srs is None or not srs.ExportToWkt():
        return None, None
    srs.AutoIdentifyEPSG()
    code = srs.GetAuthorityCode(None)
    return srs.GetName(), (f"EPSG:{code}" if code else None)


def inventory_vectors(gdb: Path) -> list[LayerRecord]:
    """Inventory every vector/attribute-table layer in the geodatabase."""
    out: list[LayerRecord] = []
    msgs: list[str] = []
    gdal.PushErrorHandler(lambda _cls, _no, msg: msgs.append(msg))
    try:
        ds = gdal.OpenEx(str(gdb), gdal.OF_VECTOR)
    except RuntimeError as exc:
        ds = None
        open_err = str(exc)
    finally:
        gdal.PopErrorHandler()
    # Layers the open-source OpenFileGDB driver names as unreadable (e.g. CDF-compressed tables).
    # These are real layers that FAILED to open - recorded, never silently dropped (rule 11).
    for m in msgs:
        log.warning("%s: %s", gdb.name, m)
        if " layer has " in m and "Compressed Data Format" in m:
            out.append(
                LayerRecord(
                    name=m.split(" layer has ")[0].strip(),
                    kind="vector",
                    status="unreadable",
                    source=str(gdb.name),
                    errors=[
                        "Esri Compressed Data Format (CDF) table: unsupported by GDAL OpenFileGDB "
                        "(needs proprietary FileGDB SDK driver)"
                    ],
                )
            )
    if ds is None:
        if not out:
            out.append(
                LayerRecord(
                    name="<no vector layers>",
                    kind="note",
                    status="ok",
                    errors=[f"OpenEx(OF_VECTOR) failed: {open_err}"],
                )
            )
        return out
    for i in range(ds.GetLayerCount()):
        lyr = ds.GetLayerByIndex(i)
        name = lyr.GetName()
        rec = LayerRecord(name=name, kind="vector", source=f"OpenFileGDB vector layer {i}")
        try:
            gt = lyr.GetGeomType()
            rec.geometry_type = ogr.GeometryTypeToName(gt)
            if gt == ogr.wkbNone:
                rec.kind = "table"
            rec.feature_count = lyr.GetFeatureCount()
            defn = lyr.GetLayerDefn()
            rec.fields = [
                f"{defn.GetFieldDefn(j).GetName()}:{defn.GetFieldDefn(j).GetTypeName()}"
                for j in range(defn.GetFieldCount())
            ]
            if rec.kind == "vector":
                rec.crs_name, rec.crs_epsg = _crs(lyr.GetSpatialRef())
                xmin, xmax, ymin, ymax = lyr.GetExtent()
                rec.extent = [xmin, ymin, xmax, ymax]
        except Exception as exc:
            rec.status = "failed"
            rec.errors.append(f"{type(exc).__name__}: {exc}")
            log.error("vector layer %s failed: %s", name, exc)
        out.append(rec)
    return out


def inventory_rasters(gdb: Path, compute_stats: bool = True) -> list[LayerRecord]:
    """Inventory every raster in the geodatabase (requires GDAL >= 3.7)."""
    try:
        ds = gdal.OpenEx(str(gdb), gdal.OF_RASTER)
    except Exception as exc:
        rec = LayerRecord(
            name="<all rasters>",
            kind="raster",
            status="failed",
            errors=[f"could not open gdb as raster: {exc}"],
        )
        return [rec]
    subs = ds.GetSubDatasets() or [(str(gdb), "single raster")]
    return [raster_record(path, path.split(":")[-1], compute_stats) for path, _desc in subs]


def raster_record(path: str, name: str, compute_stats: bool = True) -> LayerRecord:
    """Inventory one raster given any GDAL-openable path (gdb subdataset, /vsizip/ GeoTIFF, ...)."""
    rec = LayerRecord(name=name, kind="raster", source=path)
    try:
        r = gdal.Open(path)
        rec.width, rec.height, rec.bands = r.RasterXSize, r.RasterYSize, r.RasterCount
        gt = r.GetGeoTransform()
        rec.res_x, rec.res_y = gt[1], abs(gt[5])
        rec.extent = [gt[0], gt[3] + gt[5] * r.RasterYSize, gt[0] + gt[1] * r.RasterXSize, gt[3]]
        rec.crs_name, rec.crs_epsg = _crs(r.GetProjection())
        b = r.GetRasterBand(1)
        rec.dtype = gdal.GetDataTypeName(b.DataType)
        nd = b.GetNoDataValue()
        rec.nodata = None if nd is None else repr(nd)
        if compute_stats:
            rec.raster_stats = _band_stats(b, nd, r.RasterXSize, r.RasterYSize)
    except Exception as exc:
        rec.status = "failed"
        rec.errors.append(f"{type(exc).__name__}: {exc}")
        log.error("raster %s failed: %s", name, exc)
    return rec


def vector_records(path: str, label: str) -> list[LayerRecord]:
    """Inventory every layer of any OGR-openable vector source (e.g. a /vsizip/ shapefile)."""
    try:
        ds = gdal.OpenEx(path, gdal.OF_VECTOR)
    except Exception as exc:
        return [
            LayerRecord(
                name=label,
                kind="vector",
                status="failed",
                source=path,
                errors=[f"{type(exc).__name__}: {exc}"],
            )
        ]
    out = []
    for i in range(ds.GetLayerCount()):
        lyr = ds.GetLayerByIndex(i)
        rec = LayerRecord(name=lyr.GetName(), kind="vector", source=path)
        try:
            rec.geometry_type = ogr.GeometryTypeToName(lyr.GetGeomType())
            rec.feature_count = lyr.GetFeatureCount()
            defn = lyr.GetLayerDefn()
            rec.fields = [
                f"{defn.GetFieldDefn(j).GetName()}:{defn.GetFieldDefn(j).GetTypeName()}"
                for j in range(defn.GetFieldCount())
            ]
            rec.crs_name, rec.crs_epsg = _crs(lyr.GetSpatialRef())
            xmin, xmax, ymin, ymax = lyr.GetExtent()
            rec.extent = [xmin, ymin, xmax, ymax]
        except Exception as exc:
            rec.status = "failed"
            rec.errors.append(f"{type(exc).__name__}: {exc}")
        out.append(rec)
    return out


def inventory_nested_zip(zip_path: Path) -> list[LayerRecord]:
    """Inventory GeoTIFFs and shapefiles inside a nested ZIP via /vsizip/ (nothing is extracted).

    Raster stats are skipped here: these GeoTIFFs are expected to duplicate the gdb rasters;
    metadata (size/CRS/extent/dtype/nodata) is recorded so the duplication can be checked.
    """
    import zipfile

    names = zipfile.ZipFile(zip_path).namelist()
    out: list[LayerRecord] = []
    for n in names:
        vpath = f"/vsizip/{zip_path.as_posix()}/{n}"
        stem = n.rsplit("/", 1)[-1]
        if n.lower().endswith(".tif"):
            out.append(raster_record(vpath, stem.rsplit(".", 1)[0], compute_stats=False))
        elif n.lower().endswith(".shp"):
            out.extend(vector_records(vpath, stem))
    return out
