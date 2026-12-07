"""沙盒：每道题复制一份模板到临时文件夹；开跑前确认配置里每条路径都落在沙盒里面。"""
import json
import shutil
import tempfile
from dataclasses import fields
from pathlib import Path

from evals.cases import TEMPLATES
from workbench.config import load_config

REQUIRED = ("practice_dir", "memory_dir", "vault_dir")  # 没配就会落到真实文件夹（practice.py 默认用仓库旁边的 练习场/）


def make(fixture: str) -> Path:
    root = Path(tempfile.mkdtemp(prefix="wb-eval-"))
    shutil.copytree(TEMPLATES / fixture, root, dirs_exist_ok=True)
    return root


def check(root: Path) -> None:
    """有一条不对就抛 RuntimeError。相对路径按 root 解析（worker 会 chdir 到 root）。"""
    raw = json.loads((root / "data" / "config.json").read_text(encoding="utf-8-sig"))
    if raw.get("gcal_dir"):
        raise RuntimeError("沙盒里不准配 gcal_dir：配了会去同步真实手机日历")
    if missing := [k for k in REQUIRED if not raw.get(k)]:
        raise RuntimeError(f"沙盒必须配这些路径：{missing}")
    cfg = load_config(root / "data" / "config.json")
    base = root.resolve()
    for f in fields(cfg):
        p = getattr(cfg, f.name)
        if not isinstance(p, Path) or p == Path(""):  # map_html 没配就是 Path("")，什么也不读
            continue
        if not (base / p).resolve().is_relative_to(base):
            raise RuntimeError(f"{f.name} = {p} 落在沙盒 {base} 外面")
