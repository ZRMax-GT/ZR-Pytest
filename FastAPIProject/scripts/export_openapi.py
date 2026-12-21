"""把当前应用的 OpenAPI 规范导出成 docs/openapi.json。

不启动服务也能导出，方便丢给 Apifox / Postman / 代码生成器用：

    .\\.venv\\Scripts\\python.exe scripts\\export_openapi.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> None:
    out_path = ROOT / "docs" / "openapi.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    app = create_app(get_settings())
    spec = app.openapi()
    out_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    operations = sum(len(item) for item in spec["paths"].values())
    print(f"路径 {len(spec['paths'])} 条 / 操作 {operations} 个 -> {out_path}")


if __name__ == "__main__":
    main()
