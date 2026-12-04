"""The committed frontend/openapi.json (source of the typed TS client) must match the live API schema."""

import importlib.util

from src.utils.config import REPO_ROOT

spec = importlib.util.spec_from_file_location("export_openapi", REPO_ROOT / "scripts/export_openapi.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_openapi_snapshot_is_current():
    committed = (REPO_ROOT / "frontend/openapi.json").read_text(encoding="utf-8")
    assert committed == mod.render(), "API schema changed: run scripts/export_openapi.py and npm run gen:api"
