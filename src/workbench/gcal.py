"""把今天的改动同步到手机上的 Google 日历。只碰描述里带〔日程助手〕的事件（清晨排程写的），用户自己建的不碰。
pairs 是 dayflow / schedule_edit 给的 [(改前行, 改后行)]，行是 [开始, 结束, 文字, 类型]。从不抛异常：出错返回 {"error": 中文原因}。"""
import threading
from datetime import date, timedelta
from pathlib import Path

from workbench.dayflow import classify

TAG = "〔日程助手〕"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
SKIP = ("起床", "洗漱", "睡觉", "休息", "歇")  # 纯休息不进日历（morning-replan 第 9 步）
SETUP = "docs/setup-phone.md"
_lock = threading.Lock()  # 一次只同步一批：两批同时找事件，会各自找不到、各建一条


def service(cfg):
    """用 gcal_dir/token.json 建日历客户端；没授权返回 None。令牌刷新后写回去。"""
    if not getattr(cfg, "gcal_dir", None) or not (Path(cfg.gcal_dir) / "token.json").exists():
        return None
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = Path(cfg.gcal_dir) / "token.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        tmp = token.with_suffix(".tmp")
        tmp.write_text(creds.to_json(), encoding="utf-8")
        tmp.replace(token)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _title(row) -> str:
    return ("项目：" if row[3] == "proj" else "") + row[2]


def _look(row, words) -> tuple[str, list[int]]:
    """（colorId，提前几分钟提醒）。颜色和提醒照 morning-replan 第 9 步。"""
    k = classify(row, words)
    if row[3] == "class":
        return "9", [15]
    if k == "fixed" or k == "meal":  # 通勤和吃饭
        return "8", [10] if k == "fixed" else []
    return {"free": ("2", []), "flex": ("5", []), "proj": ("10", [5])}.get(k, ("7", [5]))


def sync(day: str, pairs: list, descriptions: dict | None = None, svc=None, cfg=None,
         tz: str = "Europe/Paris", words: dict | None = None) -> dict:
    def ok(r):  # 有结束时间、不跨午夜、不是纯休息
        return r[1] and r[1] > r[0] and not any(k in r[2] for k in SKIP)
    pairs = [(o if o and ok(o) else None, n if n and ok(n) else None) for o, n in pairs]
    pairs = [(o, n) for o, n in pairs if o or n]
    if not pairs:
        return {"updated": 0, "created": 0, "deleted": 0}
    with _lock:
        return _sync(day, pairs, descriptions, svc, cfg, tz, words)


def _sync(day, pairs, descriptions, svc, cfg, tz, words) -> dict:
    n_up = n_new = n_del = 0
    try:
        if svc is None:
            if cfg is None:
                from workbench.config import load_config
                cfg = load_config()
            tz = getattr(cfg, "timezone", tz)
            svc = service(cfg)
            if svc is None:
                return {"error": f"手机日历还没授权，照 {SETUP} 授权一次"}
        ev = svc.events()
        prev = (date.fromisoformat(day) - timedelta(days=1)).isoformat()
        items = ev.list(calendarId="primary", timeMin=f"{prev}T12:00:00Z", timeMax=f"{day}T23:59:59Z",  # 宽一点，再按本地日期筛
                        timeZone=tz, singleEvents=True, maxResults=250).execute().get("items", [])
        mine = [e for e in items if TAG in (e.get("description") or "")
                and e.get("start", {}).get("dateTime", "")[:10] == day]

        def find(row):
            names = {" ".join(row[2].split()), " ".join(_title(row).split())}
            return next((e for e in mine if e["start"]["dateTime"][11:16] == row[0]
                         and " ".join(e.get("summary", "").split()) in names), None)

        def when(hm):
            return {"dateTime": f"{day}T{hm}:00", "timeZone": tz}

        for old, new in pairs:
            e = find(old) if old else None
            if e and new:
                ev.patch(calendarId="primary", eventId=e["id"],
                         body={"summary": _title(new), "start": when(new[0]), "end": when(new[1])}).execute()
                mine.remove(e)
                n_up += 1
            elif e:
                ev.delete(calendarId="primary", eventId=e["id"]).execute()
                mine.remove(e)
                n_del += 1
            elif new:
                color, early = _look(new, words)
                desc = ((descriptions or {}).get(new[2]) or "").strip()
                ev.insert(calendarId="primary", body={
                    "summary": _title(new), "start": when(new[0]), "end": when(new[1]), "colorId": color,
                    "description": (desc + "\n" if desc else "") + TAG,
                    "reminders": {"useDefault": False,
                                  "overrides": [{"method": "popup", "minutes": m} for m in [0, *early]]}}).execute()
                n_new += 1
    except Exception as e:  # 日历出错不能拖累日程：照实说一句
        from google.auth.exceptions import RefreshError
        if isinstance(e, RefreshError):
            return {"error": f"手机日历授权过期，照 {SETUP} 重新授权"}
        return {"error": f"手机日历没同步上：{type(e).__name__} {e}"[:200]}
    return {"updated": n_up, "created": n_new, "deleted": n_del}
