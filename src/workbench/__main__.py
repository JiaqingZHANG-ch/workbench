import logging
import os

import uvicorn

from workbench.api import app


def port() -> int:
    """测试端口由 autostart.ps1 -Port 经 WORKBENCH_PORT 传进来；空的、不是整数就退回 8790。"""
    v = os.environ.get("WORKBENCH_PORT")
    if v is None:
        return 8790
    try:
        return int(v)
    except ValueError:
        logging.warning("WORKBENCH_PORT 不是整数，用 8790")
        return 8790


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=port())
