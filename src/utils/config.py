"""Config loading helpers. All paths in configs are relative to the repo root."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "configs"
REPORTS_DIR = REPO_ROOT / "reports"


def load_yaml(name: str) -> dict[str, Any]:
    """Load ``configs/<name>`` (with or without the .yaml suffix)."""
    path = CONFIG_DIR / (name if name.endswith(".yaml") else f"{name}.yaml")
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def repo_path(rel: str | Path) -> Path:
    """Resolve a repo-relative path from a config file."""
    return REPO_ROOT / rel
