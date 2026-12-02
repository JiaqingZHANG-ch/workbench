"""首页「我的进步」要的几组数：每天打勾几件（坚持格子）、每周练了几次。全是数据库里已有的记录，不编数。"""
from datetime import date, timedelta
from workbench.gym import store


def streak(log_db, today: date, weeks: int = 12) -> dict:
    start = today - timedelta(days=today.weekday() + 7 * (weeks - 1))  # 从周一开始，格子按周排成列
    per = dict(log_db.execute("SELECT day, COUNT(*) FROM log WHERE kind='done' AND day BETWEEN ? AND ? GROUP BY day",
                              (start.isoformat(), today.isoformat())).fetchall())
    days = [(start + timedelta(days=i)).isoformat() for i in range((today - start).days + 1)]
    run = best = 0
    for d in days:
        run = run + 1 if per.get(d) else 0
        best = max(best, run)
    # 今天还没打勾不算断：从昨天往回数
    cur, d = 0, today if per.get(today.isoformat()) else today - timedelta(days=1)
    while d >= start and per.get(d.isoformat()):
        cur, d = cur + 1, d - timedelta(days=1)
    mon = today - timedelta(days=today.weekday())

    def span(a, b):
        return sum(per.get((a + timedelta(days=i)).isoformat(), 0) for i in range((b - a).days + 1))
    return {"days": [{"date": d, "n": per.get(d, 0)} for d in days], "current": cur, "best": best,
            "this_week": span(mon, today), "last_week": span(mon - timedelta(days=7), today - timedelta(days=7))}


def gym_weeks(gym_db, today: date, weeks: int = 8) -> list[dict]:
    mon = today - timedelta(days=today.weekday())
    ws = [mon - timedelta(days=7 * i) for i in range(weeks - 1, -1, -1)]
    per = {}
    for d, _, _ in store.done_between(gym_db, ws[0], today, today):  # 今天还没点结束的不算
        d = d.isoformat()
        k = date.fromisoformat(d)
        k = (k - timedelta(days=k.weekday())).isoformat()
        per[k] = per.get(k, 0) + 1
    return [{"week": w.isoformat(), "n": per.get(w.isoformat(), 0)} for w in ws]
