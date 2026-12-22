"""公交实时到站：读公交公司在 Opendatasoft 上的公开数据（网址在 config.json 的 bus_url，没填就不查）。换一家公司要改下面的字段名。
只把站名和线路发出去，不带用户的任何信息。"""
import json
import urllib.parse
import urllib.request
from datetime import datetime

from workbench.config import load_config

NO_SOURCE = "没配公交数据源：在 data/config.json 的 bus_url 里填公交公司开放数据的网址（https:// 开头），填好前查不了实时到站"


def _sec(hms: str) -> int:
    h, m, *s = (int(x) for x in hms.split(":"))
    return h * 3600 + m * 60 + (s[0] if s else 0)


def upcoming(rows: list[dict], now: datetime, limit: int = 5) -> list[dict]:
    """接口原始行 → 还没开走的车，按实际出发时间排。没有实时数据的车按时刻表算。"""
    # shortcut: 过午夜的班次（24:xx）只在午夜前算对，深夜要用再改
    t, out = now.hour * 3600 + now.minute * 60, []
    for r in rows:
        planned = r.get("horaire_depart_theorique")
        if not planned:
            continue
        real = r.get("horaire_de_depart_reel") or planned
        if _sec(real) < t:  # 同一分钟内的还算，可能正在进站
            continue
        out.append({"line": r.get("ligne"), "to": r.get("destination_stop_headsign"), "stop": r.get("nom_de_l_arret_stop_name"),
                    "planned": planned[:5], "expected": real[:5],
                    "late_min": round((_sec(real) - _sec(planned)) / 60), "in_min": (_sec(real) - t) // 60,
                    "cancelled": r.get("etat_de_la_course") == "Non desservi"})
    return sorted(out, key=lambda b: b["expected"])[:limit]


def next_bus(stop: str, line: str | None = None, limit: int = 5) -> dict:
    """查 stop 站接下来几班车（实时）。stop 是站名里的词，不分大小写和重音，比如「Gare」「Université」；
    line 是线路，比如「12」，不填就是这站所有线路。返回 buses：line、to（终点）、stop、planned（时刻表）、
    expected（实时预计）、late_min（晚几分钟）、in_min（还有几分钟）、cancelled（这班不停）。"""
    clean = lambda s: (s or "").replace('"', "").replace("\\", "").strip()
    stop, line = clean(stop), clean(line)
    if not stop:
        return {"error": "要给站名，比如「Gare」"}
    url = load_config().bus_url
    if not (isinstance(url, str) and url.startswith("https://")):
        return {"error": NO_SOURCE}
    where = f'search(nom_de_l_arret_stop_name, "{stop}")' + (f' and ligne="{line}"' if line else "")
    q = urllib.parse.urlencode({"where": where})
    try:
        with urllib.request.urlopen(f"{url}?{q}", timeout=10) as r:  # nosec B310 -- 上面只放行 https
            rows = json.load(r)
    except (OSError, ValueError) as e:
        return {"error": f"连不上公交实时数据：{e}"}
    buses = upcoming(rows if isinstance(rows, list) else [], datetime.now(), max(1, min(limit, 20)))
    out = {"stop": stop, "line": line or None, "buses": buses}
    if not buses:
        out["note"] = "接下来 3 小时这站没有车，或者站名不对（站名用公交公司网站上的写法）"
    return out
