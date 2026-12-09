import json
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    schedule_json: Path
    planner_out_dir: Path
    map_html: Path
    courses_dir: Path
    db_path: Path
    vault_name: str
    session_minutes: int = 90
    map_storage_key: str = ""
    map_progress_json: Path | None = None  # 只从 data/config.json 来；以前默认指向真库，测试里漏配就把「过关 0 / 113」写进了 Obsidian
    gcal_dir: Path | None = None   # 放 Google 日历 credentials.json / token.json 的文件夹（不进 git）；没有就不同步
    timezone: str = "Europe/Paris"
    day_words: dict | None = None  # 覆盖 dayflow.WORDS：哪些标题算通勤 / 自由时间 / 吃饭
    memory_dir: Path | None = None  # AI 记忆文件夹（SOUL / USER / MEMORY / 我的规则）；没有就不读不写
    vault_dir: Path | None = None   # 知识库根目录：健身记录、没懂的问题抄进这里；没有就不抄（测试默认不配，碰不到真库）
    practice_dir: Path | None = None  # 动手练习场文件夹；没配就用工作台仓库旁边的 练习场/


def load_config(path: Path = Path("data/config.json")) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    raw.setdefault("map_html", "")  # 训练地图已归档：没配就是 Path("")，lessons 用 is_file() 判断，得 False
    for k in ("schedule_json", "planner_out_dir", "map_html", "courses_dir", "db_path"):
        raw[k] = Path(raw[k])
    for k in ("map_progress_json", "gcal_dir", "memory_dir", "vault_dir", "practice_dir"):
        if raw.get(k):
            raw[k] = Path(raw[k])
    return Config(**raw)


ENV_FILE = Path(__file__).resolve().parents[2] / "data" / ".env"


def _dotenv(name: str, path: Path | None = None) -> str | None:
    """工作台私有的本地密钥文件 data/.env（不进 git，避免污染全局环境变量）。"""
    try:
        text = (ENV_FILE if path is None else path).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == name:
            v = v.strip().strip('"').strip("'")
            return v or None
    return None


def env(name: str) -> str | None:
    """环境变量：先看进程环境，再看工作台私有 data/.env，最后读 Windows 用户注册表。"""
    v = os.environ.get(name) or _dotenv(name)
    if v or os.name != "nt":
        return v
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
            return winreg.QueryValueEx(h, name)[0] or None
    except OSError:
        return None
