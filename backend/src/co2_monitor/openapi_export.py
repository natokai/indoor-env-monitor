"""API仕様（OpenAPI）を JSON ファイルに書き出す。

画面側はこのファイルから TypeScript の型を生成する（`npm run generate:api`）。
DB や端末には接続しない。

    python -m co2_monitor.openapi_export [出力先]   # 既定: frontend/openapi.json
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from co2_monitor.app import create_app
from co2_monitor.config import PROJECT_DIR

DEFAULT_OUTPUT = PROJECT_DIR / "frontend" / "openapi.json"


def export_openapi(output: Path) -> None:
    spec = create_app().openapi()
    output.write_text(
        json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def main() -> None:
    logging.basicConfig(level=logging.ERROR)
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    export_openapi(output)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
