"""Write FastAPI's OpenAPI schema to frontend/openapi.json (source for the typed TypeScript client).

No server and no artefacts needed: the schema comes from the route/schema definitions alone.
Usage: python scripts/export_openapi.py   then (in frontend/) npm run gen:api
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.api.main import create_app  # noqa: E402
from src.utils.config import REPO_ROOT  # noqa: E402

OUT = REPO_ROOT / "frontend/openapi.json"


def render() -> str:
    return json.dumps(create_app(strict=False).openapi(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
