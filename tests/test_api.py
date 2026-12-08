"""API tests (CLAUDE.md §12): every endpoint, 422 validation, 404 off-grid, 503 missing artefacts.

Real-data tests use the built artefacts (skipped when absent); 503 / strict-startup tests use an empty
temporary data directory. No mocks.
"""

from __future__ import annotations

import io
import json
import re

import matplotlib.image as mimage
import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.api.main import create_app
from src.models.baseline import COMPONENTS
from src.utils.config import REPO_ROOT, load_yaml

BUILT = (REPO_ROOT / "data/outputs/cell_table.parquet").exists() and (
    REPO_ROOT / "data/outputs/layers/layers.json"
).exists()
needs_data = pytest.mark.skipif(not BUILT, reason="artefacts not built")
PLACES = load_yaml("places")["places"]
FORBIDDEN = re.compile(r"probability of|likelihood|chance of|% chance", re.I)


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(strict=False)) as c:
        yield c


# ---------------------------------------------------------------- missing artefacts -----------------------
def test_missing_artefacts_give_503_and_degraded_health(tmp_path):
    with TestClient(create_app(data_dir=tmp_path, strict=False)) as c:
        h = c.get("/health")
        assert h.status_code == 200 and h.json()["status"] == "degraded" and h.json()["missing_artefacts"]
        for url in (
            "/meta",
            "/cell?lat=-20.7&lon=140.5",
            "/explain?lat=-20.7&lon=140.5",
            "/targets",
            "/layers",
            "/layers/score.png",
            "/layers/deposits.geojson",
            "/models",
        ):
            r = c.get(url)
            assert r.status_code == 503, url
            assert "run_all" in r.json()["detail"]


def test_strict_startup_fails_fast(tmp_path):
    with pytest.raises(RuntimeError, match="run_all"):
        with TestClient(create_app(data_dir=tmp_path, strict=True)):
            pass


# ---------------------------------------------------------------- endpoints --------------------------------
@needs_data
def test_health_and_meta(client):
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["llm_provider"] in ("deterministic", "ollama")
    assert set(h["model_versions"]) == {"baseline", "model_A", "model_B", "model_PUBAG"}
    m = client.get("/meta").json()
    assert m["primary_score"] == "baseline"
    assert m["validation"]["n_positive_cells_tested"] == 25 and m["validation"]["n_deposits_tested"] == 28
    assert "CC BY 4.0" in m["attribution"] and m["crs"]["grid"] == "EPSG:3577"


@needs_data
def test_cell_at_cloncurry(client):
    p = PLACES["cloncurry"]
    r = client.get("/cell", params={"lat": p["lat"], "lon": p["lon"]})
    assert r.status_code == 200
    j = r.json()
    assert re.fullmatch(r"c_\d+_\d+", j["cell_id"]) and 0 <= j["score"] <= 100 and 0 <= j["percentile"] <= 100
    assert abs(j["lat"] - p["lat"]) < 0.03 and abs(j["lon"] - p["lon"]) < 0.03  # 2 km cell centre
    assert set(j["components"]) == set(COMPONENTS)


@needs_data
@pytest.mark.parametrize("place", ["cloncurry", "tennant_creek", "mount_isa"])
def test_explain_contract_and_exact_sums(client, place):
    p = PLACES[place]
    j = client.get("/explain", params={"lat": p["lat"], "lon": p["lon"]}).json()
    assert len(j["top_drivers"]) == 3 and len(j["drivers"]) == 3
    for d in j["drivers"]:
        assert d["component"] in COMPONENTS
    dec = j["decomposition"]
    assert sum(dec["deductions"].values()) == pytest.approx(100 - j["score"], abs=1e-6)
    assert sum(dec["layer_points"].values()) == pytest.approx(j["score"] - dec["floor_score"], abs=1e-3)
    for k in ("model_A", "model_B"):
        mlx = j["ml"][k]
        assert sum(mlx["component_contributions"].values()) + mlx["intercept"] == pytest.approx(
            mlx["log_odds"], abs=1e-6
        )
    ga = j["reference"]["ga_potential"]
    assert set(ga) == {"comprehensive", "consistently_mapped"} and 0 <= ga["comprehensive"]["final"] <= 1
    assert j["coverage"]["confidence"] in ("high", "medium", "low") and j["model_version"].startswith(
        "baseline"
    )
    assert "not a probability" in j["interpretation"]


@needs_data
def test_q8_cell_reports_missing_or_thin(client):
    import pandas as pd

    t = pd.read_parquet(
        REPO_ROOT / "data/outputs/cell_table.parquet",
        columns=["lat", "lon", "percentile", "confidence", "offshore", "flag_missing"],
    )
    c = t[(t.percentile >= 90) & (t.confidence == "low") & ~t.offshore & t.flag_missing].iloc[0]
    j = client.get("/explain", params={"lat": c.lat, "lon": c.lon}).json()
    assert j["coverage"]["confidence"] == "low" and j["coverage"]["missing_layers"]
    assert any("missing" in r for r in j["coverage"]["reasons"])


@needs_data
@pytest.mark.parametrize(
    "params",
    [
        {"lat": -10.0, "lon": 140.0},
        {"lat": -20.0, "lon": 150.0},
        {"lat": "x", "lon": 140.0},
        {"lat": -20.0},
    ],
)
def test_bad_coordinates_422(client, params):
    assert client.get("/cell", params=params).status_code == 422
    assert client.get("/explain", params=params).status_code == 422


@needs_data
def test_inside_study_area_but_off_grid_404(client):
    r = client.get("/cell", params={"lat": -15.0, "lon": 131.0})  # study area starts 130.25 E; grid 132.79 E
    assert r.status_code == 404 and "grid" in r.json()["detail"]


@needs_data
def test_targets_rules(client):
    r = client.get("/targets", params={"n": 5, "min_km_from_known": 10})
    assert r.status_code == 200
    j = r.json()
    assert j["n_returned"] == 5
    ts = j["targets"]
    assert [t["rank"] for t in ts] == [1, 2, 3, 4, 5]
    assert all(t["dist_any_deposit_km"] >= 10 for t in ts) and all(t["reason"] for t in ts)
    from src.preprocessing.grid import build_grid_spec

    spec = build_grid_spec(load_yaml("grid"))
    x, y = spec.lonlat_to_xy([t["lon"] for t in ts], [t["lat"] for t in ts])
    d = np.hypot(np.subtract.outer(x, x), np.subtract.outer(y, y)) + np.eye(5) * 1e9
    assert d.min() >= 20_000 - 1
    assert client.get("/targets", params={"n": 5, "min_km_from_known": 10}).json() == j  # deterministic
    # tie-break keys are returned and the list is ordered by (score desc, Model A pct desc, refit spread asc)
    keys = [(-t["score"], -t["tiebreak_model_A_percentile"], t["tiebreak_refit_pct_std"]) for t in ts]
    assert keys == sorted(keys)
    from src.explanations.coverage import offshore_mask

    assert not offshore_mask(
        np.array([t["lon"] for t in ts]), np.array([t["lat"] for t in ts]), load_yaml("places")
    ).any()


@needs_data
def test_targets_bbox_and_validation(client):
    bbox = load_yaml("places")["zones"]["around_mount_isa"]["bbox"]
    ts = client.get("/targets", params={"n": 3, "bbox": ",".join(map(str, bbox))}).json()["targets"]
    assert ts and all(bbox[0] <= t["lon"] <= bbox[2] and bbox[1] <= t["lat"] <= bbox[3] for t in ts)
    for bad in ("140,-20,139,-21", "a,b,c,d", "139,-21,140"):
        assert client.get("/targets", params={"bbox": bad}).status_code == 422
    for n in (0, 51):
        assert client.get("/targets", params={"n": n}).status_code == 422
    assert client.get("/targets", params={"min_km_from_known": -1}).status_code == 422


@needs_data
def test_models_and_pubag_targets(client):
    m = client.get("/models").json()
    roles = {x["name"]: x["role"] for x in m["models"]}
    assert m["served_model"] == "baseline" and roles["baseline"] == "served"
    assert roles["model_PUBAG"] == "experimental" and roles["model_A"] == "comparison"
    pu = next(x for x in m["models"] if x["name"] == "model_PUBAG")
    assert 0.5 < pu["validation"]["mean_fold_auc"] <= 1 and "integrated gradients" in pu["attribution"]
    j = client.get("/targets", params={"n": 5, "min_km_from_known": 10, "model": "model_PUBAG"}).json()
    ts = j["targets"]
    assert j["model"] == "model_PUBAG" and len(ts) == 5
    pcts = [t["model_percentile"] for t in ts]
    assert pcts == sorted(pcts, reverse=True) and all(t["dist_any_deposit_km"] >= 10 for t in ts)
    assert client.get("/targets", params={"model": "model_X"}).status_code == 422
    e = client.get("/explain", params={"lat": -20.70, "lon": 140.50}).json()["ml"]["model_PUBAG"]
    assert len(e["top_drivers"]) == 3 and e["ensemble_disagreement"]["member_percentile_std"] >= 0
    # integrated gradients reconstruct this cell's ensemble log-odds from the reference
    assert sum(e["feature_contributions"].values()) + e["intercept"] == pytest.approx(e["log_odds"], abs=1e-3)


@needs_data
def test_layers_endpoints(client):
    lst = client.get("/layers").json()
    names = {d["name"] for d in lst}
    assert {
        "score",
        "confidence",
        "uncertainty",
        "model_A",
        "model_B",
        *[f"component_{c}" for c in COMPONENTS],
    } <= names
    m = client.get("/layers/score/meta").json()
    w, s, e, n = m["bounds"]
    assert w < e and s < n and len(m["coordinates"]) == 4
    png = client.get("/layers/score.png")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    img = mimage.imread(io.BytesIO(png.content), format="png")
    assert img.shape[:2] == (m["height"], m["width"])
    assert client.get("/layers/nope.png").status_code == 404
    assert client.get("/layers/nope/meta").status_code == 404
    dep = client.get("/layers/deposits.geojson").json()
    assert dep["type"] == "FeatureCollection" and len(dep["features"]) == 113
    tg = client.get("/layers/targets.geojson", params={"n": 4}).json()
    assert len(tg["features"]) == 4 and tg["features"][0]["properties"]["rank"] == 1


@needs_data
def test_openapi_and_wording(client):
    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    text = json.dumps(spec.json())
    assert not FORBIDDEN.search(text)
    p = PLACES["tennant_creek"]
    body = client.get("/explain", params={"lat": p["lat"], "lon": p["lon"]}).text
    assert not FORBIDDEN.search(body)
    assert not FORBIDDEN.search(client.get("/targets").text)
