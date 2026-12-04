"""The locked places/zones in configs/places.yaml must match CLAUDE.md §11 exactly."""

from src.utils.config import load_yaml


def test_locked_places():
    cfg = load_yaml("places")
    assert cfg["places"]["cloncurry"] == {"lat": -20.70, "lon": 140.50}
    assert cfg["places"]["tennant_creek"] == {"lat": -19.65, "lon": 134.19}
    assert cfg["places"]["mount_isa"] == {"lat": -20.7261, "lon": 139.4938}
    assert cfg["zones"]["east_of_tennant_creek"]["bbox"] == [134.50, -20.50, 137.50, -18.50]
    assert cfg["zones"]["around_mount_isa"]["bbox"] == [138.80, -21.40, 140.20, -20.00]


def test_places_inside_study_area():
    sa = load_yaml("data_sources")["study_area"]
    cfg = load_yaml("places")
    for name, p in cfg["places"].items():
        assert sa["lon_min"] <= p["lon"] <= sa["lon_max"], name
        assert sa["lat_min"] <= p["lat"] <= sa["lat_max"], name
    for name, z in cfg["zones"].items():
        x0, y0, x1, y1 = z["bbox"]
        assert x0 < x1 and y0 < y1, name
        assert sa["lon_min"] <= x0 and x1 <= sa["lon_max"], name
        assert sa["lat_min"] <= y0 and y1 <= sa["lat_max"], name
