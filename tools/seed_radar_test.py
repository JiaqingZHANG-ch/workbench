"""仅供测试：往临时目录下的测试库灌 AI 前沿雷达最坏情况假数据（只调 radar.py 函数，绝不碰正式库）。

用法：
  uv run python tools/seed_radar_test.py --db <临时目录下非 radar.db 路径> --mock <json路径> [--stale] [--x-populated] [--force]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from workbench import radar  # noqa: E402


def _guard_db_path(db_path: Path, *, force: bool = False) -> Path:
    temp_root = Path(tempfile.gettempdir()).resolve()
    resolved = Path(db_path).resolve()
    try:
        rel = resolved.relative_to(temp_root)
    except ValueError:
        raise SystemExit(f"拒绝写入非临时目录的路径：{resolved}（只允许落在 {temp_root} 下）")
    if not rel.parts:
        raise SystemExit(f"拒绝写入临时目录本身：{resolved}")
    if resolved.name.lower() == "radar.db":
        raise SystemExit(f"拒绝使用文件名 radar.db：{resolved}（请改用测试专用文件名，如 radar_test.db）")
    if resolved.exists() and not force:
        raise SystemExit(f"目标测试库已存在，拒绝覆盖：{resolved}（如需重写请显式传 --force）")
    return resolved


def _to_raw(item: dict) -> dict:
    m = item.get("metric") or {}
    return {
        "id": item["id"],
        "source": item["source"],
        "title": item["title"],
        "author_name": item.get("author_name"),
        "handle": item.get("handle"),
        "avatar_url": item.get("avatar_url"),
        "url": item["url"],
        "desc": item.get("desc"),
        "lang": item.get("lang"),
        "ai_related": True,
        "posted_at": item.get("posted_at"),
        "metric_value": int(m.get("value", 0)),
        "metric_total": int(m.get("total", 0)),
    }


def _expand_github(base_items: list[dict], board: str, count: int = 11) -> list[dict]:
    out = [copy.deepcopy(x) for x in base_items]
    extra_names = [
        ("open-harness/trace-studio", "TypeScript"),
        ("agent-lab/skill-forge", "Python"),
        ("mesh-ai/shader-pilot", "Rust"),
        ("ctx-eng/memory-graph", "Python"),
        ("bench-ai/eval-runner", "TypeScript"),
        ("code-ops/sandbox-kit", "Go"),
        ("paper-ai/fig-engine", "Python"),
        ("voice-ai/local-whisper-ctl", "Swift"),
        ("extra-eleventh/should-not-display", "Python"),
    ]
    idx = 0
    while len(out) < count:
        rank = len(out) + 1
        tpl = copy.deepcopy(base_items[idx % len(base_items)])
        name, lang = extra_names[idx % len(extra_names)]
        tpl["id"] = f"gh:{name}"
        tpl["title"] = name
        tpl["url"] = f"https://github.com/{name}"
        tpl["lang"] = lang
        val = max(60, 420 - idx * 35)
        if board == "github_weekly":
            val = val * 4
        tpl["metric"] = {
            "kind": "stars_week" if board == "github_weekly" else "stars_today",
            "value": val,
            "total": val * 3 + 500,
        }
        tpl["rank"] = rank
        tpl["rank_prev"] = None if rank % 3 == 0 else rank + (2 if rank % 2 == 0 else -1)
        tpl["streak_days"] = 1 if tpl["rank_prev"] is None else (rank % 4) + 1
        tpl["is_read"] = rank in (6, 9)
        tpl["saved_to_topic"] = rank == 5
        tpl["queued_for_deep_dive"] = rank == 7
        tpl["has_deep_dive"] = rank == 5
        tpl["spark"] = [int(val * 0.4), int(val * 0.6), int(val * 0.8), val]
        out.append(tpl)
        idx += 1
    return out


def _save_old_dive(db, item_id: str, one_liner: str, tags: list, dd: dict, now: datetime) -> None:
    """四段结构之前存下的深拆解：接口现在不收，直接写库。"""
    with db:
        db.execute("UPDATE items SET one_liner=?, tags=?, deep_dive=?, deep_dive_at=?, queued_for_deep_dive=0, queued_at=NULL "
                   "WHERE id=?", (one_liner, json.dumps(tags, ensure_ascii=False),
                                  json.dumps({**dd, "generated_at": now.isoformat(timespec="seconds")}, ensure_ascii=False),
                                  now.isoformat(timespec="seconds"), item_id))


def _repo(name: str, desc: str, stars: int) -> dict:
    return {"id": f"gh:{name}", "source": "github", "title": name, "url": f"https://github.com/{name}", "desc": desc,
            "lang": "Python", "ai_related": True, "metric_value": stars, "metric_total": stars * 3}


def _post(n: int, who: str, text: str, likes: int) -> dict:
    return {"id": f"x:99{n}", "source": "x", "title": text, "desc": text, "author_name": who, "handle": f"@{who}",
            "url": f"https://x.com/{who}/status/99{n}", "lang": None, "ai_related": True,
            "metric_value": likes, "metric_total": likes}


NEW_DIVE = {
    "tldr": "它让 AI 改代码之前先把要改什么写成清单，你点头了才动手。",
    "sections": [
        {"key": "basics", "title": "从头讲起", "md": "大语言模型是一个接话的程序：你给它一段字，它猜下一段字。它看不见你电脑里的文件，只看得见你递给它的那段字。\n\n让它改代码时，问题就来了：它没看过的地方，只能靠猜。猜错了，改出来的东西能跑起来，却不是你要的。"},
        {"key": "how", "title": "它怎么做到的", "md": "它在模型和你的代码之间加了一道手续：先读、再列清单、等你同意、最后才写。清单用的是普通文字，你看得懂，也改得动。\n\n```text\n读：login.py、users.py\n改：登录失败时多记一行日志\n不改：数据库结构\n```"},
        {"key": "example", "title": "走一遍例子", "md": "你说「登录失败要能查到是谁」。它先打开登录的那个文件，回你一张清单：要在失败分支写一行日志，内容是账号和时间，不写密码。\n\n你发现还想要来源地址，在清单上加一行。它照着改后的清单写，写完对一遍清单，逐条打勾。"},
        {"key": "why_now", "title": "为什么现在", "md": "模型能一次改很多个文件了，改错的代价跟着变大。先对清单，是把返工挪到动手之前。"},
        {"key": "vs", "title": "和别的比", "md": "| 做法 | 什么时候发现理解错了 | 代价 |\n|---|---|---|\n| 直接改 | 跑起来以后 | 回头重改 |\n| 先列清单 | **动手之前** | 多读一遍清单 |"},
        {"key": "value", "title": "对你有什么用", "md": "- 让 AI 改工作台时，先要清单，再放它动手。\n- 清单留下来，下次能对照。"},
    ],
    "how_steps": [{"title": "读", "text": "打开相关文件，只看不改。"}, {"title": "列", "text": "写出要改和不改的地方。"},
                  {"title": "写", "text": "你点头后照清单改，改完对一遍。"}],
    "terms": [{"word": "上下文", "plain": "这一次递给模型看的全部文字。它只知道这里面写了的事。"},
              {"word": "日志", "plain": "程序自己记的流水账，出了事回头查。"}],
    "links": [{"label": "设计说明", "url": "https://example.com/design"}],
}

OLD_DIVE = {
    "tldr": "把浏览器变成 AI 能读的文字页面。",
    "sections": [
        {"key": "pain", "title": "解决什么痛点", "md": "网页给人看，模型读起来全是标签噪音。"},
        {"key": "how", "title": "底层怎么运转", "md": "抓下页面，只留正文、链接和按钮，按顺序写成 Markdown。"},
        {"key": "why_now", "title": "为什么突然爆火", "md": "让模型替人上网的工具多起来了。"},
    ],
    "how_steps": None,
    "links": [],
}

# (领域, 几天前, 条目)；同一个仓库连着两天上页
_DOMAIN_SEED = [
    ("ai_product", 2, [_repo("demo/plan-first", "Write the plan before the code", 900), _repo("demo/eval-board", "Evals as a product", 500),
                       _post(1, "demo_alice", "我们把评测做成了产品里的一页，用户自己能看到分数。", 820)]),
    ("learning", 2, [_repo("demo/recall-cards", "Spaced recall from notes", 420)]),
    ("ai_product", 1, [_repo("demo/eval-board", "Evals as a product", 640), _repo("demo/page-reader", "Web pages as markdown", 1200),
                       _post(2, "demo_bob", "先让模型复述需求，再让它写代码，返工少了一半。", 560)]),
    ("pkm", 1, [_repo("demo/link-garden", "Notes that link themselves", 380)]),
    ("workbench", 1, [_repo("demo/check-queue", "Queue heavy checks", 310)]),
    ("ai_product", 0, [_repo("demo/plan-first", "Write the plan before the code", 1500), _repo("demo/page-reader", "Web pages as markdown", 980),
                       _repo("demo/voice-desk", "Voice control for the desktop", 760),
                       _post(3, "demo_carol", "一个小习惯：让 AI 先说它打算改哪几个文件。", 1340),
                       _post(4, "demo_dave", "长任务里最值钱的是一份能回头看的进度笔记。", 610)]),
    ("creator", 0, [_repo("demo/cut-helper", "Cut videos from a transcript", 690),
                    _post(5, "demo_erin", "开头三秒讲结果，再倒回去讲过程。", 2100)]),
    ("learning", 0, [_repo("demo/recall-cards", "Spaced recall from notes", 530)]),
    ("ui_design", 0, [_repo("demo/type-scale", "Readable type scales", 450)]),
]
_ONE_LINERS = {
    "gh:demo/plan-first": "改代码前先列清单，点头了才动手", "gh:demo/eval-board": "把模型评测做成产品里的一页",
    "gh:demo/page-reader": "把网页变成 AI 读得懂的文字", "gh:demo/recall-cards": "从笔记自动出复习卡片",
    "gh:demo/voice-desk": "用说话控制电脑桌面", "gh:demo/link-garden": "会自己串起来的笔记",
    "gh:demo/check-queue": "重的检查排队跑，电脑不卡", "gh:demo/cut-helper": "照着字幕稿剪视频",
    "gh:demo/type-scale": "让长文好读的字号阶梯",
}


def _seed_domains(db, today_date, ref_dt: datetime) -> None:
    """按领域的三天数据：前天全看过、昨天看了一部分、今天刚上；今天有一条新结构讲解、一条旧结构讲解。"""
    for domain, ago, items in _DOMAIN_SEED:
        day = (today_date - timedelta(days=ago)).isoformat()
        day_ts = (ref_dt - timedelta(days=ago)).isoformat(timespec="seconds")
        radar.save_domain_day(db, domain, day, [{**it, "score": 90 - n, "group": None, "estimated": False}
                                                for n, it in enumerate(items)], started_at=day_ts)
        radar.save_picks(db, domain, {"picks": [{"id": it["id"], "pick_reason": "做法具体、今天就能照着试一遍"} for it in items]},
                         now=ref_dt)
    for item_id, one_liner in _ONE_LINERS.items():
        radar.save_analysis(db, item_id, {"one_liner": one_liner, "tags": []})
    radar.save_analysis(db, "gh:demo/plan-first", {"one_liner": _ONE_LINERS["gh:demo/plan-first"], "tags": ["Agent"],
                                                   "deep_dive": NEW_DIVE}, now=ref_dt)
    _save_old_dive(db, "gh:demo/page-reader", _ONE_LINERS["gh:demo/page-reader"], [], OLD_DIVE, ref_dt)
    for _, ago, items in _DOMAIN_SEED:
        for it in items:
            if ago == 2 or it["id"] in ("gh:demo/link-garden", "x:992", "gh:demo/voice-desk"):
                radar.update_state(db, it["id"], {"is_read": True})


def seed(db_path: Path, mock_path: Path, *, stale: bool = False, x_populated: bool = False, force: bool = False) -> None:
    resolved = _guard_db_path(db_path, force=force)
    if resolved.exists():
        # 已在 _guard_db_path 确认路径落在临时目录且非 radar.db、且调用方显式传了 --force；清空内容而不删文件
        resolved.write_bytes(b"")
    data = json.loads(mock_path.read_text(encoding="utf-8"))

    now = datetime.now().astimezone()
    ref_dt = (now - timedelta(hours=48)) if stale else now.replace(hour=8, minute=30, second=0, microsecond=0)
    if not stale and ref_dt > now:
        ref_dt = now - timedelta(minutes=15)
    today_date = ref_dt.date()
    ts = ref_dt.isoformat(timespec="seconds")

    db = radar.connect(resolved)
    try:
        daily_items = _expand_github(data["boards"]["github_daily"]["items"], "github_daily", 11)
        weekly_base = copy.deepcopy(data["boards"]["github_weekly"]["items"])
        # 本周榜第 1 名设 6 位数涨星以覆盖最大数字边界
        weekly_base[0]["metric"]["value"] = 128406
        weekly_base[0]["metric"]["total"] = 185952
        weekly_items = _expand_github(weekly_base, "github_weekly", 11)

        # 写历史几天的快照，让后端自己算出 streak_days 与 rank_prev
        for board_name, items in (("github_daily", daily_items), ("github_weekly", weekly_items)):
            max_streak = max(int(it.get("streak_days") or 1) for it in items)
            for offset in range(max_streak - 1, 0, -1):
                day_str = (today_date - timedelta(days=offset)).isoformat()
                day_ts = (ref_dt - timedelta(days=offset)).isoformat(timespec="seconds")
                day_list = []
                for it in items:
                    st = int(it.get("streak_days") or 1)
                    if offset < st:
                        day_list.append(it)
                if offset == 1:
                    # 昨天顺序按 rank_prev 排，使 rank_prev 与预期一致
                    with_prev = [it for it in day_list if it.get("rank_prev") is not None]
                    with_prev.sort(key=lambda x: x["rank_prev"])
                    if with_prev:
                        # 补占位让 rank_prev 准确（只用实际 rank_prev 的相对顺序）
                        ordered = []
                        by_rp = {it["rank_prev"]: it for it in with_prev}
                        max_rp = max(by_rp)
                        filler_i = 0
                        for r in range(1, max_rp + 1):
                            if r in by_rp:
                                ordered.append(_to_raw(by_rp[r]))
                            else:
                                filler_i += 1
                                ordered.append({
                                    "id": f"gh:prev-only/{board_name}-{filler_i}",
                                    "source": "github",
                                    "title": f"prev-only/{board_name}-{filler_i}",
                                    "url": f"https://github.com/prev-only/{board_name}-{filler_i}",
                                    "desc": "AI agent helper",
                                    "ai_related": True,
                                    "metric_value": 50,
                                    "metric_total": 200,
                                })
                        radar.save_board_snapshot(db, board_name, day_str, ordered, started_at=day_ts)
                elif day_list:
                    radar.save_board_snapshot(db, board_name, day_str, [_to_raw(it) for it in day_list], started_at=day_ts)

            radar.save_board_snapshot(db, board_name, today_date.isoformat(), [_to_raw(it) for it in items], started_at=ts)

            # 写 star_snapshots 让后端自己算出 spark（spark=null 的不写快照）
            for it in items:
                sp = it.get("spark")
                if not sp:
                    continue
                total = int(it["metric"]["total"])
                # 从 today_date 倒推每天总星数
                stars = total
                radar.record_star_snapshot(db, it["id"], today_date.isoformat(), stars)
                for idx, delta in enumerate(reversed(sp)):
                    stars = max(0, stars - int(delta))
                    d = (today_date - timedelta(days=idx + 1)).isoformat()
                    radar.record_star_snapshot(db, it["id"], d, stars)

        # X 榜：默认模拟卡 A 空态 + error；加 --x-populated 时灌 X 假数据
        if x_populated:
            x_items = data["boards"]["x_hot"]["items"]
            radar.save_board_snapshot(db, "x_hot", today_date.isoformat(), [_to_raw(it) for it in x_items], started_at=ts)
        else:
            radar.record_fetch_run(db, "x_hot", ok=False, error="没配置 radar_x_handles", started_at=ts)

        # 写深拆解（含带 how_steps 与 how_steps=null 两种，均含表格与代码块）
        bob_detail = copy.deepcopy(data["details"]["gh:Bndrwe/bob"])
        bob_item = daily_items[0]
        _save_old_dive(db, "gh:Bndrwe/bob", bob_item["one_liner"], bob_item["tags"],
                       {k: bob_detail[k] for k in ("tldr", "sections", "how_steps", "links")}, ref_dt)

        # 第 2 名：how_steps 为 null，同样带表格与代码块
        ff_item = daily_items[1]
        _save_old_dive(
            db,
            "gh:walidboulanouar/freefall",
            ff_item["one_liner"],
            ff_item["tags"],
            {
                    "tldr": "语音 + 屏幕控件树接管桌面操作，兼容任意本地或云端大模型，单日暴涨 +12,480 星。",
                    "sections": [
                        {"key": "pain", "title": "解决什么痛点", "md": "**事实**：纯视觉点坐标延迟高、易点偏。\n\n直接读系统无障碍控件树，再配语音指令，定位稳得多。"},
                        {"key": "how", "title": "底层怎么运转", "md": "原生捕获窗口树与增量截图，转成结构化动作：\n\n```swift\nlet tree = AXCapture.frontmostWindow()\nlet plan = try await llm.nextAction(voice: transcript, tree: tree)\ntry executor.run(plan)\n```"},
                        {"key": "why_now", "title": "为什么突然爆火", "md": "**事实**：连续多天霸榜 GitHub Trending，单日新增 12,480 星。\n\n**推测**：不锁闭源模型、权限清晰，踩中开源桌面控制潮。"},
                        {"key": "vs", "title": "和同类比强在哪", "md": "| 维度 | freefall | 纯视觉方案 |\n|---|---|---|\n| 定位精度 | **控件树 + 视觉** | 纯像素坐标 |\n| 模型选择 | **任意模型** | 单一厂商 |"},
                        {"key": "value", "title": "对主人的价值", "md": "- 适合对照自媒体桌面 Agent 实测选题，演示本地无障碍控制。"},
                    ],
                    "how_steps": None,
                    "links": [{"label": "GitHub 原仓库", "url": "https://github.com/walidboulanouar/freefall"}],
            },
            ref_dt,
        )

        if x_populated:
            x0 = data["boards"]["x_hot"]["items"][0]
            _save_old_dive(
                db,
                x0["id"],
                x0["one_liner"],
                x0["tags"],
                {
                        "tldr": "40 条 Coding Agent 工程习惯压成可复用 Skill，核心是改代码前先对齐参考图。",
                        "sections": [
                            {"key": "pain", "title": "解决什么痛点", "md": "**事实**：盲改代码返工成本极高。"},
                            {"key": "how", "title": "底层怎么运转", "md": "把习惯写成按阶段触发的指令卡，按需注入上下文。"},
                        ],
                        "how_steps": None,
                        "links": [{"label": "查看原帖", "url": x0["url"]}],
                },
                ref_dt,
            )

        # 写用户状态（已读、收藏、排队）
        for it in daily_items + weekly_items:
            patch = {}
            if it.get("is_read"):
                patch["is_read"] = True
            if it.get("saved_to_topic"):
                patch["saved_to_topic"] = True
            if it.get("queued_for_deep_dive") and not it.get("has_deep_dive"):
                patch["queued_for_deep_dive"] = True
            if patch:
                radar.update_state(db, it["id"], patch, now=ref_dt)

        _seed_domains(db, today_date, ref_dt)
    finally:
        db.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="仅供测试：向临时目录测试库灌 AI 前沿雷达假数据")
    ap.add_argument("--db", required=True, help="临时目录下的测试库路径（文件名不许是 radar.db）")
    ap.add_argument("--mock", required=True, help="假数据 JSON 路径（如 radar-mock-worst-case.json）")
    ap.add_argument("--stale", action="store_true", help="将抓取时间设为 48 小时前以触发 stale=true")
    ap.add_argument("--x-populated", action="store_true", help="灌 X 热点假数据（默认保留 X 空态与 error）")
    ap.add_argument("--force", action="store_true", help="允许清空重写临时目录下已存在的非 radar.db 测试库")
    args = ap.parse_args()
    seed(Path(args.db), Path(args.mock), stale=args.stale, x_populated=args.x_populated, force=args.force)
    print(f"seeded test radar db: {args.db} (stale={args.stale}, x_populated={args.x_populated})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
