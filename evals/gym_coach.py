"""健身教练的真话测试：10 个编的场景，用编的训练库跑真 Claude，给人看它说得像不像人、改得对不对。
python -m evals.gym_coach [--ids 累,疼] [--yes]   不带 --yes 只打印场景和预计花费，不开跑。
key 从环境变量 ANTHROPIC_API_KEY 读。库建在临时目录里，跑完就删，不碰 data/。"""
import argparse
import json
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from workbench.config import Config
from workbench.gym import body, coach, plan, store
from workbench.gym.store import SetLog

# 名字: (主人说的话, 上次练的是第几天, 上次练离今天几天, 昨晚睡了几分钟)；全是编的
CASES = {
    "累": ("今天上了一天班，人快散架了，不太想动", "d1", 2, 430),
    "疼": ("推的时候右边肩膀前面有点疼", "d5", 2, 430),
    "没时间": ("今天只有 25 分钟，练完要赶车", "d1", 2, 430),
    "烦器械": ("天天都是这几台机器，练腻了，换点新鲜的", "d1", 2, 430),
    "想加练": ("今天状态特别好，想多练一点", "d1", 2, 450),
    "好几天没练": ("出差刚回来，两周多没练了，有点不知道从哪开始", "d1", 16, 430),
    "睡得少": ("昨晚没怎么睡，不过还是想来", "d1", 2, 280),
    "只想练胸": ("今天只想练胸，别的都不想碰", "d1", 2, 430),
    "心情差": ("今天心情很差，什么都提不起劲", "d1", 2, 430),
    "很含糊": ("嗯，今天感觉怪怪的，你看着办吧", "d1", 2, 430),
}
KG = {"barbell": 50, "dumbbell": 16, "cable": 25, "machine": 40, "bodyweight": 0}


def seed(root: Path, last: str, gap: int, sleep: int):
    """三周左右的编造训练：每 2 天一节，一直练到 gap 天前的 last 那天。"""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    days = {(monday + timedelta(days=i)).isoformat(): {"rows": [["18:00", "19:30", "健身", "x"]]} for i in range(14)}
    (root / "s.json").write_text(json.dumps({"updated": f"{today}T06:00:00+01:00", "days": days}), encoding="utf-8")
    cfg = Config(root / "s.json", root / "m.html", root, root / "w.db", "V")
    db = body.connect(cfg.db_path)
    split, ex = plan.load_split(), plan.load_exercises()
    for i in range(9, -1, -1):
        n = (int(last[1]) - 1 - i) % 5
        sets = [SetLog(it["id"], k + 1, KG.get(ex[it["id"]].equipment, 20), (it.get("reps") or [12])[0] + 1, False)
                for g in split["days"][n]["groups"] for it in g for k in range(it["sets"])]
        store.log_session(db, today - timedelta(days=gap + 2 * i), f"d{n + 1}", False, sets)
    with db:
        for i in range(7):
            db.execute("INSERT INTO health_daily(day, metric, value) VALUES(?, 'sleep_min', ?)",
                       ((today - timedelta(days=i)).isoformat(), 430 if i else sleep))
    return cfg, db, today


def show(p: dict) -> str:
    c = p.get("coach") or {}
    head = f"  {p['title']}，约 {p['minutes']} 分钟，{sum(x['sets'] for x in plan._items(p['pairs']))} 组"
    if c.get("mode", "train") != "train":
        head += f"，{'休息' if c['mode'] == 'rest' else '轻松有氧 %s 分钟' % c['cardio_min']}"
    return "\n".join([head, *(f"    {x['zh']} {x['sets']} 组 × {x['rep_low']}–{x['rep_high']} 次  {'自己选重量' if x['weight'] is None else '%g kg' % x['weight']}"
                              for x in plan._items(p["pairs"]))])


def run_one(name: str) -> tuple[str, float]:
    text, *setup = CASES[name]
    with tempfile.TemporaryDirectory() as tmp:
        cfg, db, today = seed(Path(tmp), *setup)
        try:
            before = plan.next_session(cfg, db, today)
            out = coach.say(cfg, db, today, text)
            after, card = plan.next_session(cfg, db, today), out["card"] or {}
            calls = db.execute("SELECT outcome, input + cache_read + cache_write, output, usd FROM coach_spend").fetchall()
        finally:
            db.close()
    usd = sum(c[3] for c in calls)
    lines = [f"## {name}", f"他说：{text}", f"教练（{out['status']}）：{out['text']}", f"为什么：{card.get('why') or '—'}",
             "改前：", show(before), "改后：", show(after) if after != before else "  没变"]
    lines += [f"后面：{x['title']} 改了 {len(x['changes'])} 处" for x in card.get("later", [])]
    lines += [f"记住了：{m['text']}" for m in card.get("remembered", [])]
    lines += [f"没通过：{b}" for b in card.get("blocked", [])]
    lines += [f"请求：{o}，进 {i} 出 {n} token，${u:.4f}" for o, i, n, u in calls]
    return "\n".join(lines), usd


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ids", default=",".join(CASES))
    ap.add_argument("--yes", action="store_true", help="真的跑，会花钱")
    a = ap.parse_args()
    names = [n for n in a.ids.split(",") if n in CASES]
    if not a.yes:
        worst = len(names) * 2 * (coach.MAX_TOKENS * coach.PRICE["output_tokens"] + 15_000 * coach.PRICE["cache_creation_input_tokens"]) / 1e6
        print(f"{len(names)} 个场景：{'、'.join(names)}\n最多约 ${worst:.2f}（每个都重出一次、都写满才会到；输入按 1.5 万 token 估）。加 --yes 才开跑。")
        return 0
    if not coach._key():
        print("没有 ANTHROPIC_API_KEY，跑不了")
        return 1
    total = 0.0
    with ProcessPoolExecutor(5) as pool:  # 教练自己一次只想一句，分进程才能同时跑
        for text, usd in pool.map(run_one, names):
            print(text, end="\n\n", flush=True)
            total += usd
    print(f"合计 ${total:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
