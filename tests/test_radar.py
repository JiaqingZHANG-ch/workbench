"""AI 前沿雷达后端接口、数据模型、抓取解析与健康检查测试。"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench import api, config, extras, health

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_HTML = ROOT / "tests" / "fixtures" / "github_trending_daily.html"

BOARD_KEYS = {"board", "as_of", "stale", "error", "items"}
ITEM_KEYS = {
    "id",
    "source",
    "title",
    "author_name",
    "handle",
    "avatar_url",
    "url",
    "one_liner",
    "desc",
    "tags",
    "lang",
    "metric",
    "spark",
    "rank",
    "rank_prev",
    "streak_days",
    "posted_at",
    "is_new",
    "is_read",
    "saved_to_topic",
    "queued_for_deep_dive",
    "has_deep_dive",
    "cover_url",
    "cover_kind",
    "cover_w",
    "cover_h",
}
TZ = timezone(timedelta(hours=1))


def _make_cfg(tmp_path: Path) -> tuple[config.Config, Path]:
    (tmp_path / "courses").mkdir(exist_ok=True)
    sched = tmp_path / "s.json"
    sched.write_text('{"days": {}, "updated": "2026-12-20T00:00:00"}', encoding="utf-8")
    raw = {
        "schedule_json": str(sched),
        "courses_dir": str(tmp_path / "courses"),
        "db_path": str(tmp_path / "wb.db"),
        "vault_name": "TestVault",
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(raw), encoding="utf-8")
    return config.load_config(cfg_path), cfg_path


def _client(tmp_path: Path, monkeypatch) -> tuple[TestClient, Path, Path]:
    cfg, cfg_path = _make_cfg(tmp_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    monkeypatch.setattr(health, "CONFIG", cfg_path)
    monkeypatch.setattr(extras, "local", None)
    return TestClient(api.app), tmp_path / "radar.db", cfg_path


def _gh_item(owner_repo: str, *, desc: str = "AI coding agent harness", lang: str = "Python",
             value: int = 100, total: int = 1000, ai_related: bool = True) -> dict:
    return {
        "id": f"gh:{owner_repo}",
        "source": "github",
        "title": owner_repo,
        "author_name": None,
        "handle": None,
        "avatar_url": None,
        "url": f"https://github.com/{owner_repo}",
        "desc": desc,
        "lang": lang,
        "ai_related": ai_related,
        "posted_at": None,
        "metric_value": value,
        "metric_total": total,
    }


def _x_item(tweet_id: str, title: str, *, author_name: str = "Alice AI", handle: str = "@alice",
            likes: int = 500, posted_at: str = "2026-12-20T07:00:00+00:00", ai_related: bool = True) -> dict:
    return {
        "id": f"x:{tweet_id}",
        "source": "x",
        "title": title,
        "author_name": author_name,
        "handle": handle,
        "avatar_url": None,
        "url": f"https://x.com/{handle.lstrip('@')}/status/{tweet_id}",
        "desc": title,
        "lang": None,
        "ai_related": ai_related,
        "posted_at": posted_at,
        "metric_value": likes,
        "metric_total": likes,
    }


def _valid_analysis(**overrides) -> dict:
    payload = {
        "one_liner": "轻量开源智能体工具，零依赖开箱即用。",
        "tags": ["Agent", "Harness"],
        "deep_dive": {
            "tldr": "面向编程智能体的极简测试与执行外壳。",
            "sections": [
                {"key": "pain", "title": "解决什么痛点", "md": "痛点说明。"},
                {"key": "how", "title": "底层怎么运转", "md": "原理说明。"},
                {"key": "basics", "title": "从头讲起", "md": "背景说明。"},
                {"key": "example", "title": "走一遍例子", "md": "例子。"},
                {"key": "value", "title": "对你有什么用", "md": "用处。"},
            ],
            "how_steps": [{"title": "第一步", "text": "安装并运行。"}],
            "links": [{"label": "GitHub", "url": "https://github.com/owner/repo"}],
        },
    }
    payload.update(overrides)
    return payload


def test_boards_contract_keys_and_invalid_board_422(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    now = datetime(2026, 12, 20, 9, 0, tzinfo=TZ)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("acme/agent-a", value=320, total=1500), _gh_item("acme/non-ai", desc="plain css", ai_related=False)],
        started_at=now.isoformat(),
    )
    radar.save_board_snapshot(
        db, "github_weekly", "2026-12-20",
        [_gh_item("acme/agent-a", value=1200, total=1500)],
        started_at=now.isoformat(),
    )
    radar.save_board_snapshot(
        db, "x_hot", "2026-12-20",
        [_x_item("1001", "New coding agent habits")],
        started_at=now.isoformat(),
    )
    db.close()

    for board, expected_kind in (
        ("github_daily", "stars_today"),
        ("github_weekly", "stars_week"),
        ("x_hot", "likes"),
    ):
        r = client.get(f"/api/radar?board={board}")
        assert r.status_code == 200, r.text
        data = r.json()
        assert set(data.keys()) == BOARD_KEYS
        assert data["board"] == board
        assert data["as_of"] == now.isoformat()
        assert data["error"] is None
        assert len(data["items"]) == 1
        item = data["items"][0]
        assert set(item.keys()) == ITEM_KEYS
        assert item["metric"]["kind"] == expected_kind

    # all=1 returns non-AI items as well
    r_all = client.get("/api/radar?board=github_daily&all=1")
    assert r_all.status_code == 200
    assert len(r_all.json()["items"]) == 2

    # Missing or invalid board -> 422
    assert client.get("/api/radar").status_code == 422
    r_bad = client.get("/api/radar?board=hackernews")
    assert r_bad.status_code == 422
    assert "detail" in r_bad.json()


def test_item_id_with_slash_routes_detail_state_and_analysis(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    ts = datetime(2026, 12, 20, 8, 30, tzinfo=TZ).isoformat()
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("owner/repo", value=420, total=2317)],
        started_at=ts,
    )
    db.close()

    item_id = "gh:owner/repo"
    # GET detail
    r = client.get(f"/api/radar/items/{item_id}")
    assert r.status_code == 200, r.text
    detail = r.json()
    assert set(detail.keys()) == ITEM_KEYS | {"deep_dive"}
    assert detail["id"] == item_id
    assert detail["deep_dive"] is None
    assert detail["has_deep_dive"] is False

    # POST /state partial update
    r_state = client.post(f"/api/radar/items/{item_id}/state", json={"is_read": True, "queued_for_deep_dive": True})
    assert r_state.status_code == 200, r_state.text
    s_data = r_state.json()
    assert s_data["is_read"] is True
    assert s_data["saved_to_topic"] is False
    assert s_data["queued_for_deep_dive"] is True

    # POST /state with extra key -> 422
    r_extra = client.post(f"/api/radar/items/{item_id}/state", json={"is_read": True, "hack": True})
    assert r_extra.status_code == 422
    assert "detail" in r_extra.json()

    # POST /analysis clears queued_for_deep_dive and sets server generated_at
    payload = _valid_analysis()
    payload["deep_dive"]["generated_at"] = "1999-01-01T00:00:00+00:00"
    r_ana = client.post(f"/api/radar/items/{item_id}/analysis", json=payload)
    assert r_ana.status_code == 200, r_ana.text
    a_data = r_ana.json()
    assert a_data["has_deep_dive"] is True
    assert a_data["queued_for_deep_dive"] is False
    assert a_data["one_liner"] == payload["one_liner"]
    assert a_data["tags"] == ["Agent", "Harness"]
    gen_at = a_data["deep_dive"]["generated_at"]
    assert gen_at != "1999-01-01T00:00:00+00:00"
    parsed_gen = datetime.fromisoformat(gen_at)
    assert parsed_gen.tzinfo is not None

    # Re-queuing an already deep-dived item is allowed (rewrite)
    r_requeue = client.post(f"/api/radar/items/{item_id}/state", json={"queued_for_deep_dive": True})
    assert r_requeue.status_code == 200
    assert r_requeue.json()["queued_for_deep_dive"] is True
    assert r_requeue.json()["has_deep_dive"] is True

    # Missing item -> 404
    assert client.get("/api/radar/items/gh:missing/repo").status_code == 404
    assert client.post("/api/radar/items/gh:missing/repo/state", json={"is_read": True}).status_code == 404
    assert client.post("/api/radar/items/gh:missing/repo/analysis", json=_valid_analysis()).status_code == 404


def test_analysis_validation_errors(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("owner/repo")],
        started_at=datetime(2026, 12, 20, 8, 30, tzinfo=TZ).isoformat(),
    )
    db.close()

    url = "/api/radar/items/gh:owner/repo/analysis"

    # 1. one_liner = 41 chars -> 422 (40 chars -> 200)
    r_41 = client.post(url, json=_valid_analysis(one_liner="字" * 41))
    assert r_41.status_code == 422
    assert "one_liner" in r_41.json()["detail"]

    r_40 = client.post(url, json=_valid_analysis(one_liner="字" * 40))
    assert r_40.status_code == 200

    # 2. tag not in vocabulary -> 422
    r_tag = client.post(url, json=_valid_analysis(tags=["不存在的标签"]))
    assert r_tag.status_code == 422
    assert "tags" in r_tag.json()["detail"]

    # 3. > 3 tags -> 422
    r_too_many = client.post(url, json=_valid_analysis(tags=["Agent", "Harness", "Skill", "科研工具"]))
    assert r_too_many.status_code == 422

    # 4. duplicate section key -> 422
    dup_dd = _valid_analysis()["deep_dive"]
    dup_dd["sections"] = [
        {"key": "pain", "title": "痛点1", "md": "a"},
        {"key": "pain", "title": "痛点2", "md": "b"},
    ]
    r_dup = client.post(url, json=_valid_analysis(deep_dive=dup_dd))
    assert r_dup.status_code == 422
    assert "sections" in r_dup.json()["detail"] or "key" in r_dup.json()["detail"]

    # 5. non-http link -> 422
    bad_link_dd = _valid_analysis()["deep_dive"]
    bad_link_dd["links"] = [{"label": "bad", "url": "javascript:alert(1)"}]
    r_link = client.post(url, json=_valid_analysis(deep_dive=bad_link_dd))
    assert r_link.status_code == 422

    # 6. md > 6000 chars -> 422
    long_dd = _valid_analysis()["deep_dive"]
    long_dd["sections"][0]["md"] = "x" * 6001
    r_long = client.post(url, json=_valid_analysis(deep_dive=long_dd))
    assert r_long.status_code == 422


def test_stale_flag_threshold_36_hours(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    now = datetime.now().astimezone()
    old_ts = (now - timedelta(hours=37)).isoformat(timespec="seconds")
    fresh_ts = (now - timedelta(hours=10)).isoformat(timespec="seconds")
    radar.save_board_snapshot(db, "github_daily", (now - timedelta(days=2)).date().isoformat(),
                              [_gh_item("acme/old-agent")], started_at=old_ts)
    radar.save_board_snapshot(db, "github_weekly", now.date().isoformat(),
                              [_gh_item("acme/fresh-agent")], started_at=fresh_ts)
    db.close()

    r_old = client.get("/api/radar?board=github_daily").json()
    assert r_old["stale"] is True
    assert r_old["as_of"] == old_ts

    r_fresh = client.get("/api/radar?board=github_weekly").json()
    assert r_fresh["stale"] is False
    assert r_fresh["as_of"] == fresh_ts


def test_three_day_rank_prev_streak_spark_and_is_new(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)

    # Day 1: 2026-12-18
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-18",
        [
            _gh_item("org/gap-repo", value=300, total=500),       # rank 1
            _gh_item("org/dropped", value=200, total=400),        # rank 2
            _gh_item("org/steady-agent", value=100, total=1000),  # rank 3
        ],
        started_at="2026-12-18T08:30:00+01:00",
    )
    radar.record_star_snapshot(db, "gh:org/steady-agent", "2026-12-18", 1000)

    # Day 2: 2026-12-19
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-19",
        [
            _gh_item("org/other", value=400, total=900),          # rank 1
            _gh_item("org/steady-agent", value=200, total=1200),  # rank 2
            _gh_item("org/two-day", value=150, total=600),        # rank 3
        ],
        started_at="2026-12-19T08:30:00+01:00",
    )
    radar.record_star_snapshot(db, "gh:org/steady-agent", "2026-12-19", 1200)
    radar.record_star_snapshot(db, "gh:org/two-day", "2026-12-19", 600)

    # Day 3: 2026-12-20
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [
            _gh_item("org/steady-agent", value=350, total=1550),  # rank 1 (was 2, streak 3)
            _gh_item("org/gap-repo", value=250, total=900),       # rank 2 (absent day 2 -> rank_prev None, streak 1)
            _gh_item("org/two-day", value=180, total=780),        # rank 3 (was 3, streak 2)
            _gh_item("org/brand-new", value=120, total=120),      # rank 4 (new today)
        ],
        started_at="2026-12-20T08:30:00+01:00",
    )
    radar.record_star_snapshot(db, "gh:org/steady-agent", "2026-12-20", 1550)
    radar.record_star_snapshot(db, "gh:org/two-day", "2026-12-20", 780)
    radar.record_star_snapshot(db, "gh:org/brand-new", "2026-12-20", 120)
    db.close()

    res = client.get("/api/radar?board=github_daily").json()
    by_id = {it["id"]: it for it in res["items"]}

    assert [it["id"] for it in res["items"]] == [
        "gh:org/steady-agent",
        "gh:org/gap-repo",
        "gh:org/two-day",
        "gh:org/brand-new",
    ]

    steady = by_id["gh:org/steady-agent"]
    assert steady["rank"] == 1
    assert steady["rank_prev"] == 2
    assert steady["streak_days"] == 3
    assert steady["spark"] == [200, 350]
    assert steady["is_new"] is False

    gap = by_id["gh:org/gap-repo"]
    assert gap["rank"] == 2
    assert gap["rank_prev"] is None
    assert gap["streak_days"] == 1
    assert gap["is_new"] is False

    two_day = by_id["gh:org/two-day"]
    assert two_day["rank"] == 3
    assert two_day["rank_prev"] == 3
    assert two_day["streak_days"] == 2
    assert two_day["spark"] == [180]
    assert two_day["is_new"] is False

    brand_new = by_id["gh:org/brand-new"]
    assert brand_new["rank"] == 4
    assert brand_new["rank_prev"] is None
    assert brand_new["streak_days"] == 1
    assert brand_new["spark"] is None
    assert brand_new["is_new"] is True


def test_fetch_failure_preserves_previous_data_and_sets_error(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    ts1 = "2026-12-19T08:30:00+01:00"
    ts2 = "2026-12-20T08:30:00+01:00"
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-19",
        [_gh_item("org/keep-me", value=500, total=2000)],
        started_at=ts1,
    )
    radar.record_fetch_run(db, "github_daily", ok=False, error="网络超时", started_at=ts2)
    db.close()

    res = client.get("/api/radar?board=github_daily").json()
    assert res["as_of"] == ts1
    assert res["error"] == "网络超时"
    assert len(res["items"]) == 1
    assert res["items"][0]["id"] == "gh:org/keep-me"


def test_queue_order_and_deduplication(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    ts_old = "2026-12-19T08:30:00+01:00"
    ts_now = "2026-12-20T08:30:00+01:00"

    # Yesterday item (not is_new today, will be queued first)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-19",
        [_gh_item("org/old-queued")],
        started_at=ts_old,
    )
    # Today daily: 5 items (old-queued + d1..d4; d2 already has deep dive)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [
            _gh_item("org/old-queued"),
            _gh_item("org/d1"),
            _gh_item("org/d2"),
            _gh_item("org/d3"),
            _gh_item("org/d4"),
            _gh_item("org/d5"),
        ],
        started_at=ts_now,
    )
    # Today weekly: overlaps with d1, plus w1, w2, w3
    radar.save_board_snapshot(
        db, "github_weekly", "2026-12-20",
        [
            _gh_item("org/d1"),
            _gh_item("org/w1"),
            _gh_item("org/w2"),
            _gh_item("org/w3"),
        ],
        started_at=ts_now,
    )
    # Today x_hot: x1, x2
    radar.save_board_snapshot(
        db, "x_hot", "2026-12-20",
        [_x_item("1", "Agent thread 1"), _x_item("2", "Agent thread 2")],
        started_at=ts_now,
    )

    # Give d2 a deep dive (so it should NOT appear in auto new items)
    radar.save_analysis(db, "gh:org/d2", _valid_analysis(), now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))
    # Queue old-queued at 09:05, then w3 at 09:10
    radar.update_state(db, "gh:org/old-queued", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 5, tzinfo=TZ))
    radar.update_state(db, "gh:org/w3", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 10, tzinfo=TZ))
    db.close()

    q = client.get("/api/radar/queue").json()
    ids = [it["id"] for it in q["items"]]
    # Manual queue first (earliest queued_at -> latest): old-queued, w3
    # Daily without deep dive: d1, d3, d4, d5 (d2 has deep dive; old-queued already in manual queue)
    # Weekly without deep dive: d1 (dedup), w1, w2 (w3 already in manual queue)
    # X without deep dive: x:1, x:2
    assert ids == [
        "gh:org/old-queued",
        "gh:org/w3",
        "gh:org/d1",
        "gh:org/d3",
        "gh:org/d4",
        "gh:org/d5",
        "gh:org/w1",
        "gh:org/w2",
        "x:1",
        "x:2",
    ]


def test_health_radar_field_states(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    # Create workbench.db so main db check passes
    wb = sqlite3.connect(tmp_path / "wb.db")
    wb.execute("create table t(x)")
    wb.close()

    # 1. Never fetched -> radar.status == warn with "还没抓过", top-level status still ok
    r0 = client.get("/api/health").json()
    assert r0["status"] == "ok"
    assert "radar" in r0
    assert r0["radar"]["status"] == "warn"
    assert "还没抓过" in r0["radar"]["detail"]

    # 2. Only two boards fresh, x_hot missing -> warn naming x_hot
    db = radar.connect(db_path)
    now = datetime.now().astimezone()
    fresh = now.isoformat(timespec="seconds")
    today = now.date().isoformat()
    radar.save_board_snapshot(db, "github_daily", today, [_gh_item("a/b")], started_at=fresh)
    radar.save_board_snapshot(db, "github_weekly", today, [_gh_item("a/b")], started_at=fresh)
    radar.record_fetch_run(db, "x_hot", ok=False, error="没配置 X token", started_at=fresh)
    db.close()

    r1 = client.get("/api/health").json()
    assert r1["radar"]["status"] == "warn"
    assert "x_hot" in r1["radar"]["detail"]

    # 3. All three boards within 36h -> ok
    db = radar.connect(db_path)
    radar.save_board_snapshot(db, "x_hot", today, [_x_item("99", "AI news")], started_at=fresh)
    db.close()

    r2 = client.get("/api/health").json()
    assert r2["radar"]["status"] == "ok"

    # 4. One board stale (>36h) -> warn naming that board and its last success time
    stale_ts = (now - timedelta(hours=40)).isoformat(timespec="seconds")
    db = radar.connect(db_path)
    db.execute("UPDATE fetch_runs SET started_at=? WHERE board='github_daily'", (stale_ts,))
    db.commit()
    db.close()

    r3 = client.get("/api/health").json()
    assert r3["radar"]["status"] == "warn"
    assert "github_daily" in r3["radar"]["detail"]
    assert stale_ts in r3["radar"]["detail"]


def test_parse_github_trending_fixture_and_min_items_failure(tmp_path):
    import tools.radar_fetch as rf
    from workbench import radar

    assert FIXTURE_HTML.is_file(), "缺少公开网页存档 tests/fixtures/github_trending_daily.html"
    html = FIXTURE_HTML.read_text(encoding="utf-8")
    parsed = rf.parse_github_trending(html, since="daily")
    assert len(parsed) >= 20, f"期望至少 20 条，实际 {len(parsed)} 条"
    for entry in parsed:
        assert "/" in entry["owner_repo"]
        assert len(entry["owner_repo"].split("/")) == 2
        assert isinstance(entry["stars_today"], int) and entry["stars_today"] >= 0
        assert entry["url"] == f"https://github.com/{entry['owner_repo']}"

    # Fewer than 10 items -> failure, exit code 1, old data preserved
    db_path = tmp_path / "radar.db"
    db = radar.connect(db_path)
    ts_prev = "2026-12-19T08:30:00+01:00"
    radar.save_board_snapshot(db, "github_daily", "2026-12-19", [_gh_item("keep/repo")], started_at=ts_prev)
    db.close()

    tiny_html = """
    <html><body>
      <article class="Box-row">
        <h2><a href="/only/one">only / one</a></h2>
        <p>Only one repo</p>
        <a href="/only/one/stargazers">123</a>
        <span class="d-inline-block float-sm-right">45 stars today</span>
      </article>
    </body></html>
    """
    rc = rf.run_fetch(
        board="github_daily",
        data_dir=tmp_path,
        html_fetcher=lambda url: tiny_html,
        repo_meta_fetcher=lambda repo: None,
    )
    assert rc == 1

    db = radar.connect(db_path)
    board_data = radar.get_board(db, "github_daily")
    db.close()
    assert board_data["as_of"] == ts_prev
    assert board_data["error"] is not None
    assert len(board_data["items"]) == 1
    assert board_data["items"][0]["id"] == "gh:keep/repo"


def test_x_hot_without_handles_reports_not_configured(tmp_path, monkeypatch):
    import tools.radar_fetch as rf

    client, _, _ = _client(tmp_path, monkeypatch)
    rf.run_fetch(board="x_hot", data_dir=tmp_path)
    res = client.get("/api/radar?board=x_hot")
    assert res.status_code == 200
    data = res.json()
    assert data["board"] == "x_hot"
    assert data["as_of"] is None
    assert data["stale"] is True
    assert data["error"] == "没配置 radar_x_handles"
    assert data["items"] == []


def test_fetch_incomplete_read_records_error_and_continues_other_boards(tmp_path):
    import http.client
    import tools.radar_fetch as rf
    from workbench import radar

    db_path = tmp_path / "radar.db"
    db = radar.connect(db_path)
    ts_prev = "2026-12-19T08:30:00+01:00"
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-19",
        [_gh_item("keep/daily-agent", value=200, total=1000)],
        started_at=ts_prev,
    )
    db.close()

    fixture_html = FIXTURE_HTML.read_text(encoding="utf-8")

    def flaky_fetcher(url: str) -> str:
        if "since=daily" in url:
            raise http.client.IncompleteRead(b"partial", 100)
        return fixture_html

    rc = rf.run_fetch(
        board="all",
        data_dir=tmp_path,
        html_fetcher=flaky_fetcher,
        repo_meta_fetcher=lambda repo: None,
        now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ),
    )
    assert rc == 1

    db = radar.connect(db_path)
    daily = radar.get_board(db, "github_daily")
    weekly = radar.get_board(db, "github_weekly")
    db.close()

    assert daily["as_of"] == ts_prev
    assert isinstance(daily["error"], str) and daily["error"]
    assert [it["id"] for it in daily["items"]] == ["gh:keep/daily-agent"]

    assert weekly["error"] is None
    assert weekly["as_of"] == "2026-12-20T08:30:00+01:00"
    assert len(weekly["items"]) >= 1


def test_spark_adjacent_days_window_and_negative_delta(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    anchor = datetime(2026, 12, 20, 8, 30, tzinfo=TZ)
    day0 = anchor.date()

    radar.save_board_snapshot(
        db, "github_daily", day0.isoformat(),
        [
            _gh_item("org/gap-6310", value=10, total=440),
            _gh_item("org/gap-5210", value=10, total=440),
            _gh_item("org/consec-210", value=40, total=170),
        ],
        started_at=anchor.isoformat(),
    )

    # (6, 3, 1, 0) -> 100, 400, 450, 440, plus out-of-window (10, 9) -> should give [-10]
    for offset, stars in ((10, 10), (9, 99), (6, 100), (3, 400), (1, 450), (0, 440)):
        radar.record_star_snapshot(db, "gh:org/gap-6310", (day0 - timedelta(days=offset)).isoformat(), stars)

    # (5, 2, 1, 0) -> 100, 400, 450, 440 -> should give [50, -10]
    for offset, stars in ((5, 100), (2, 400), (1, 450), (0, 440)):
        radar.record_star_snapshot(db, "gh:org/gap-5210", (day0 - timedelta(days=offset)).isoformat(), stars)

    # (2, 1, 0) -> 100, 130, 170 -> should give [30, 40]
    for offset, stars in ((2, 100), (1, 130), (0, 170)):
        radar.record_star_snapshot(db, "gh:org/consec-210", (day0 - timedelta(days=offset)).isoformat(), stars)
    db.close()

    res = client.get("/api/radar?board=github_daily").json()
    by_id = {it["id"]: it for it in res["items"]}
    assert by_id["gh:org/gap-6310"]["spark"] == [-10]
    assert by_id["gh:org/gap-5210"]["spark"] == [50, -10]
    assert by_id["gh:org/consec-210"]["spark"] == [30, 40]


def test_star_snapshot_only_queries_recent_8_day_repos(tmp_path):
    import tools.radar_fetch as rf
    from workbench import radar

    db_path = tmp_path / "radar.db"
    db = radar.connect(db_path)
    anchor = datetime(2026, 12, 20, 8, 30, tzinfo=TZ)
    day_10_ago = (anchor.date() - timedelta(days=10)).isoformat()
    day_2_ago = (anchor.date() - timedelta(days=2)).isoformat()

    radar.save_board_snapshot(
        db, "github_daily", day_10_ago,
        [_gh_item("org/old-10d", value=100, total=500)],
        started_at=f"{day_10_ago}T08:30:00+01:00",
    )
    radar.save_board_snapshot(
        db, "github_weekly", day_2_ago,
        [_gh_item("org/recent-2d", value=200, total=800)],
        started_at=f"{day_2_ago}T08:30:00+01:00",
    )
    db.close()

    fixture_html = FIXTURE_HTML.read_text(encoding="utf-8")
    queried: list[str] = []

    def tracking_meta(repo: str) -> dict | None:
        queried.append(repo)
        return {"stars": 999, "topics": ["ai"]}

    rc = rf.run_fetch(
        board="github_daily",
        data_dir=tmp_path,
        html_fetcher=lambda url: fixture_html,
        repo_meta_fetcher=tracking_meta,
        now=anchor,
    )
    assert rc == 0
    assert "org/recent-2d" in queried
    assert "org/old-10d" not in queried


def test_radar_422_detail_is_chinese_string(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("owner/repo")],
        started_at="2026-12-20T08:30:00+01:00",
    )
    db.close()

    r_state = client.post("/api/radar/items/gh:owner/repo/state", json=[1])
    assert r_state.status_code == 422
    assert isinstance(r_state.json()["detail"], str) and r_state.json()["detail"]

    r_ana = client.post("/api/radar/items/gh:owner/repo/analysis", json=[1])
    assert r_ana.status_code == 422
    assert isinstance(r_ana.json()["detail"], str) and r_ana.json()["detail"]

    r_all = client.get("/api/radar?board=github_daily&all=abc")
    assert r_all.status_code == 422
    assert isinstance(r_all.json()["detail"], str) and r_all.json()["detail"]


def test_write_route_does_not_block_event_loop_while_waiting_on_sqlite_lock(tmp_path, monkeypatch):
    import asyncio
    import threading
    import time

    import httpx
    from workbench import radar

    _, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("owner/repo")],
        started_at="2026-12-20T08:30:00+01:00",
    )
    db.close()

    locked = threading.Event()
    release_lock = threading.Event()

    def hold_exclusive_lock():
        conn = sqlite3.connect(db_path, timeout=5, isolation_level=None)
        try:
            conn.execute("BEGIN EXCLUSIVE")
            locked.set()
            release_lock.wait(timeout=2.2)
            conn.execute("ROLLBACK")
        finally:
            conn.close()

    t = threading.Thread(target=hold_exclusive_lock, daemon=True)
    t.start()
    assert locked.wait(timeout=2.0), "未能拿到 SQLite 排他锁"

    async def exercise():
        transport = httpx.ASGITransport(app=api.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            t0 = time.perf_counter()
            post_task = asyncio.create_task(
                ac.post("/api/radar/items/gh:owner/repo/state", json={"is_read": True})
            )
            await asyncio.sleep(0.15)
            r_other = await ac.get("/api/version")
            elapsed = time.perf_counter() - t0
            release_lock.set()
            r_post = await post_task
            return r_other, elapsed, r_post

    try:
        r_other, elapsed, r_post = asyncio.run(exercise())
    finally:
        release_lock.set()
        t.join(timeout=5.0)

    assert r_other.status_code == 200
    assert elapsed < 0.8, f"GET /api/version 被 radar 写路由阻塞了 {elapsed:.2f}s"
    assert r_post.status_code == 200
    assert r_post.json()["is_read"] is True


def test_not_found_404_detail_has_no_extra_quotes(tmp_path, monkeypatch):
    client, _, _ = _client(tmp_path, monkeypatch)

    r_state = client.post("/api/radar/items/gh:no/pe/state", json={"is_read": True})
    assert r_state.status_code == 404
    assert r_state.json()["detail"] == "找不到条目 gh:no/pe"

    r_ana = client.post("/api/radar/items/gh:no/pe/analysis", json=_valid_analysis())
    assert r_ana.status_code == 404
    assert r_ana.json()["detail"] == "找不到条目 gh:no/pe"

    r_get = client.get("/api/radar/items/gh:no/pe")
    assert r_get.status_code == 404
    assert r_get.json()["detail"] == "找不到条目 gh:no/pe"


# ---- 卡 E：只写 one_liner（不带 deep_dive）与 needs_one_liner ----

def _seed_three_boards(db):
    from workbench import radar

    ts = datetime(2026, 12, 20, 8, 30, tzinfo=TZ).isoformat()
    radar.save_board_snapshot(db, "github_daily", "2026-12-19", [_gh_item("org/yesterday")], started_at=ts)
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [_gh_item("org/d1"), _gh_item("org/shared"), _gh_item("org/d3"), _gh_item("org/plain", ai_related=False)],
        started_at=ts,
    )
    radar.save_board_snapshot(db, "github_weekly", "2026-12-20", [_gh_item("org/shared"), _gh_item("org/w1")], started_at=ts)
    radar.save_board_snapshot(db, "x_hot", "2026-12-20", [_x_item("1", "Agent thread 1"), _x_item("2", "Agent thread 2")], started_at=ts)


def test_analysis_one_liner_only_keeps_deep_dive_and_flags(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    _seed_three_boards(db)
    radar.save_analysis(db, "gh:org/d1", _valid_analysis(), now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))
    radar.update_state(db, "gh:org/d1", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 5, tzinfo=TZ))
    radar.update_state(db, "gh:org/d3", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 5, tzinfo=TZ))
    db.close()

    before = client.get("/api/radar/items/gh:org/d1").json()

    # 已有深拆解 + 在队列里：只改 one_liner、tags，deep_dive 和 queued 都不动
    r = client.post("/api/radar/items/gh:org/d1/analysis", json={"one_liner": "新的中文一句话。", "tags": ["Agent"]})
    assert r.status_code == 200, r.text
    after = r.json()
    assert after["one_liner"] == "新的中文一句话。"
    assert after["tags"] == ["Agent"]
    assert after["has_deep_dive"] is True
    assert after["queued_for_deep_dive"] is True
    assert after["deep_dive"] == before["deep_dive"]

    # 没有深拆解：deep_dive 显式为 null 也算只写一句话，has_deep_dive 仍为假
    r2 = client.post("/api/radar/items/gh:org/d3/analysis", json={"one_liner": "一句话。", "tags": [], "deep_dive": None})
    assert r2.status_code == 200, r2.text
    assert r2.json()["has_deep_dive"] is False
    assert r2.json()["deep_dive"] is None
    assert r2.json()["queued_for_deep_dive"] is True

    # 校验照旧：41 字 422，40 字 200；词表外标签 422
    url = "/api/radar/items/gh:org/w1/analysis"
    r_41 = client.post(url, json={"one_liner": "字" * 41, "tags": []})
    assert r_41.status_code == 422
    assert "one_liner" in r_41.json()["detail"]
    assert client.post(url, json={"one_liner": "字" * 40, "tags": []}).status_code == 200
    assert client.post(url, json={"one_liner": "好", "tags": ["不存在的标签"]}).status_code == 422
    # deep_dive 给了但不是对象，照旧 422
    assert client.post(url, json={"one_liner": "好", "tags": [], "deep_dive": "x"}).status_code == 422
    assert client.post("/api/radar/items/gh:org/nope/analysis", json={"one_liner": "好", "tags": []}).status_code == 404


def test_queue_needs_one_liner_three_boards_dedup_and_disappears(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    _seed_three_boards(db)
    radar.save_analysis(db, "gh:org/d3", _valid_analysis(), now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))
    db.close()

    q = client.get("/api/radar/queue").json()
    old_items = [it["id"] for it in q["items"]]
    needs = [it["id"] for it in q["needs_one_liner"]]
    # 按榜（daily → weekly → x）内名次排，跨榜去重；d3 已有一句话；非 AI 条目不在榜单页上，不算
    assert needs == ["gh:org/d1", "gh:org/shared", "gh:org/w1", "x:1", "x:2"]
    assert set(q["needs_one_liner"][0].keys()) == ITEM_KEYS

    client.post("/api/radar/items/gh:org/shared/analysis", json={"one_liner": "共享仓库一句话。", "tags": []})
    client.post("/api/radar/items/x:2/analysis", json={"one_liner": "帖子一句话。", "tags": []})
    q2 = client.get("/api/radar/queue").json()
    assert [it["id"] for it in q2["needs_one_liner"]] == ["gh:org/d1", "gh:org/w1", "x:1"]
    # 只写一句话不碰深拆解，原 items 不变
    assert [it["id"] for it in q2["items"]] == old_items


# ---- 卡 G：每条 AI 相关条目都进深拆解队列 ----

def test_queue_includes_all_undived_ai_items_across_boards(tmp_path, monkeypatch):
    from workbench import radar

    client, db_path, _ = _client(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    ts_old = "2026-12-19T08:30:00+01:00"
    ts_now = "2026-12-20T08:30:00+01:00"

    # 昨天出现过的条目，今天 is_new 为假（每榜留 4 条新 + 1 条旧，同时卡住 [:3] 与 is_new 两个旧限制）
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-19",
        [_gh_item("org/d2")],
        started_at=ts_old,
    )
    radar.save_board_snapshot(
        db, "github_weekly", "2026-12-19",
        [_gh_item("org/w1")],
        started_at=ts_old,
    )
    radar.save_board_snapshot(
        db, "x_hot", "2026-12-19",
        [_x_item("102", "Agent post 102")],
        started_at=ts_old,
    )

    # 今天三个榜各放 5 条未拆解 AI 条目（含 is_new 为假的）+ 1 条已拆解 + 1 条非 AI，weekly 另含跨榜重复 d1
    radar.save_board_snapshot(
        db, "github_daily", "2026-12-20",
        [
            _gh_item("org/d1"),
            _gh_item("org/d2"),
            _gh_item("org/d_done"),
            _gh_item("org/d3"),
            _gh_item("org/d4"),
            _gh_item("org/d_non_ai", desc="plain css", ai_related=False),
            _gh_item("org/d5"),
        ],
        started_at=ts_now,
    )
    radar.save_board_snapshot(
        db, "github_weekly", "2026-12-20",
        [
            _gh_item("org/d1"),
            _gh_item("org/w1"),
            _gh_item("org/w2"),
            _gh_item("org/w_done"),
            _gh_item("org/w3"),
            _gh_item("org/w4"),
            _gh_item("org/w_non_ai", desc="plain css", ai_related=False),
            _gh_item("org/w5"),
        ],
        started_at=ts_now,
    )
    radar.save_board_snapshot(
        db, "x_hot", "2026-12-20",
        [
            _x_item("101", "Agent post 101"),
            _x_item("102", "Agent post 102"),
            _x_item("199", "Agent post done"),
            _x_item("103", "Agent post 103"),
            _x_item("104", "Agent post 104"),
            _x_item("198", "Lunch photo", ai_related=False),
            _x_item("105", "Agent post 105"),
        ],
        started_at=ts_now,
    )

    # 已深拆解的条目不应进队列
    for done_id in ("gh:org/d_done", "gh:org/w_done", "x:199"):
        radar.save_analysis(db, done_id, _valid_analysis(), now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))

    # 手动标记两条（x:105 更早，w4 稍晚），应排最前面且按 queued_at 排序
    radar.update_state(db, "x:105", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 1, tzinfo=TZ))
    radar.update_state(db, "gh:org/w4", {"queued_for_deep_dive": True}, now=datetime(2026, 12, 20, 9, 2, tzinfo=TZ))
    db.close()

    q = client.get("/api/radar/queue").json()
    by_id = {it["id"]: it for it in q["items"]}
    ids = [it["id"] for it in q["items"]]

    assert ids == [
        # 手动标记（按 queued_at）
        "x:105",
        "gh:org/w4",
        # github_daily 全部 5 条未拆解 AI 条目（含 is_new=False 的 d2，以及超过前 3 条的 d5）
        "gh:org/d1",
        "gh:org/d2",
        "gh:org/d3",
        "gh:org/d4",
        "gh:org/d5",
        # github_weekly 其余未拆解 AI 条目（d1 跨榜去重，w4 已在手动队列，含 is_new=False 的 w1 及超过前 3 条的 w5）
        "gh:org/w1",
        "gh:org/w2",
        "gh:org/w3",
        "gh:org/w5",
        # x_hot 其余未拆解 AI 条目（x:105 已在手动队列，含 is_new=False 的 x:102 及超过前 3 条的 x:104）
        "x:101",
        "x:102",
        "x:103",
        "x:104",
    ]
    # 确认非新条目确实以 is_new=False 进了队列
    for old_id in ("gh:org/d2", "gh:org/w1", "x:102"):
        assert by_id[old_id]["is_new"] is False

