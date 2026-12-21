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
            radar.record_fetch_run(db, "x_hot", ok=False, error=radar.X_NOT_SELECTED_ERROR, started_at=ts)

        # 写深拆解（含带 how_steps 与 how_steps=null 两种，均含表格与代码块）
        bob_detail = copy.deepcopy(data["details"]["gh:Bndrwe/bob"])
        bob_item = daily_items[0]
        radar.save_analysis(
            db,
            "gh:Bndrwe/bob",
            {
                "one_liner": bob_item["one_liner"],
                "tags": bob_item["tags"],
                "deep_dive": {
                    "tldr": bob_detail["tldr"],
                    "sections": bob_detail["sections"],
                    "how_steps": bob_detail["how_steps"],
                    "links": bob_detail["links"],
                },
            },
            now=ref_dt,
        )

        # 第 2 名：how_steps 为 null，同样带表格与代码块
        ff_item = daily_items[1]
        radar.save_analysis(
            db,
            "gh:walidboulanouar/freefall",
            {
                "one_liner": ff_item["one_liner"],
                "tags": ff_item["tags"],
                "deep_dive": {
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
            },
            now=ref_dt,
        )

        if x_populated:
            x0 = data["boards"]["x_hot"]["items"][0]
            radar.save_analysis(
                db,
                x0["id"],
                {
                    "one_liner": x0["one_liner"],
                    "tags": x0["tags"],
                    "deep_dive": {
                        "tldr": "40 条 Coding Agent 工程习惯压成可复用 Skill，核心是改代码前先对齐参考图。",
                        "sections": [
                            {"key": "pain", "title": "解决什么痛点", "md": "**事实**：盲改代码返工成本极高。"},
                            {"key": "how", "title": "底层怎么运转", "md": "把习惯写成按阶段触发的指令卡，按需注入上下文。"},
                        ],
                        "how_steps": None,
                        "links": [{"label": "查看原帖", "url": x0["url"]}],
                    },
                },
                now=ref_dt,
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
