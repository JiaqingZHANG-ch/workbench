import logging
import os

import uvicorn

from workbench import testmode
from workbench.api import app


def port() -> int:
    """测试端口由 autostart.ps1 -Port 经 WORKBENCH_PORT 传进来；空的、不是整数就退回 8790。
    测试模式默认 8791，也不许占 8790（那是正式服务的）。"""
    default = 8791 if testmode.on() else 8790
    v = os.environ.get("WORKBENCH_PORT")
    if v is None:
        return default
    try:
        n = int(v)
    except ValueError:
        logging.warning("WORKBENCH_PORT 不是整数，用 %s", default)
        return default
    if n == 8790 and testmode.on():
        raise SystemExit("测试模式不能用 8790，那是正式服务的端口")
    return n


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=port())
