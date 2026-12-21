"""应用启动入口（供 uvicorn 与 CLI 脚本调用）。"""

from __future__ import annotations

import uvicorn

from family_doctor.app import create_app
from family_doctor.config import load_config

app = create_app()


def run() -> None:
    cfg = load_config()
    uvicorn.run(
        "family_doctor.main:app",
        host=cfg.host,
        port=cfg.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
