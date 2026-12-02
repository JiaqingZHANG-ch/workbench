"""主页卡片的排法（用户 11-24 定：顺序和大小自己调，电脑和手机看到的一样）。
存在 data/ 里，和数据库放一起（个人数据，不进 git）。没排过或读不到就是空的，页面用默认顺序。"""
import json
import re
from pathlib import Path

SIZES = ("s", "m", "l")  # 小卡 = 1/3 宽，中卡 = 2/3，整行
_ID = re.compile(r"^[a-z][a-z0-9-]{0,39}$")


def path_for(cfg) -> Path:
    return Path(cfg.db_path).parent / "home_layout.json"


def valid(body) -> bool:
    cards = body.get("cards") if isinstance(body, dict) else None
    if not isinstance(cards, list) or len(cards) > 40:
        return False
    ok = all(isinstance(c, dict) and set(c) == {"id", "size", "hidden"} and isinstance(c["id"], str) and _ID.match(c["id"])
             and c["size"] in SIZES and isinstance(c["hidden"], bool) for c in cards)
    return ok and len({c["id"] for c in cards}) == len(cards)


def read(cfg) -> dict:
    try:
        data = json.loads(path_for(cfg).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"cards": []}
    return data if valid(data) else {"cards": []}


def write(cfg, body: dict) -> dict:
    p = path_for(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"cards": body["cards"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)  # 先写临时文件再换，写到一半断电也不会留下半个文件
    return {"cards": body["cards"]}
