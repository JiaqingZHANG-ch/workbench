"""可选的本机模块：放一个 workbench/local_extra.py 就挂上，没有就跳过。

它可以提供：start() / stop()（跟服务一起起停）、router（自己的接口）、page(html)（往首页里加自己的入口）、
check()（自己的配置检查，格式同 health._item）。用的地方写 `if local: …`。
"""
from importlib import import_module
from importlib.util import find_spec

# 先看文件在不在：在但写坏了要照常报错，不能当成没有
local = import_module("workbench.local_extra") if find_spec("workbench.local_extra") else None
