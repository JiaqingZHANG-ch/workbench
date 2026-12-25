"""前沿雷达：往回翻某一天、有内容的日期、新的讲解结构、种子数据。"""
import json
import tempfile
from datetime import datetime
from pathlib import Path

import pytest
from test_radar import _client, _gh_item, _x_item
from test_seed_radar import _mock_item, seed_mod

from workbench import radar

D1, D2, D3 = "2026-12-18", "2026-12-19", "2026-12-20"
NEW_SECTIONS = [{"key": k, "title": k, "md": f"{k} 的正文。"} for k in ("basics", "how", "example", "value")]


def _entry(item, score=80):
    return {**item, "score": score, "group": None, "estimated": False}


def _day(db, domain, day, *items):
    radar.save_domain_day(db, domain, day, [_entry(i) for i in items], started_at=f"{day}T08:30:00+01:00")


def _history(tmp_path, monkeypatch):
    client, db_path, cfg_path = _client(tmp_path, monkeypatch)
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw["radar_domains"] = {d: {"github": ["topic:x"]} for d, _ in radar.DOMAINS}
    cfg_path.write_text(json.dumps(raw), encoding="utf-8")
    db = radar.connect(db_path)
    _day(db, "ai_product", D1, _gh_item("o/a"), _x_item("1", "帖子一"))
    _day(db, "ai_product", D2, _gh_item("o/a"), _gh_item("o/b"))
    _day(db, "ai_product", D3, _gh_item("o/c"))
    _day(db, "quant", D2, _gh_item("q/q"))
    db.close()
    return client, db_path


def _items(body, domain="ai_product"):
    return [i["id"] for d in body["domains"] if d["id"] == domain for i in d["items"]]


def test_day_returns_that_days_shown_items_in_the_same_shape(tmp_path, monkeypatch):
    client, _ = _history(tmp_path, monkeypatch)
    latest = client.get("/api/radar/domains").json()
    old = client.get(f"/api/radar/domains?day={D1}")
    assert old.status_code == 200
    old = old.json()
    assert _items(old) == ["gh:o/a", "x:1"]
    assert _items(latest) == ["gh:o/c"]
    assert set(old) == set(latest) and old["date"] == D1
    assert [set(d) for d in old["domains"]] == [set(d) for d in latest["domains"]]
    assert set(old["domains"][0]["items"][0]) == set(latest["domains"][0]["items"][0])
    assert old["top"]["id"] in _items(old)


def test_past_day_says_nothing_about_todays_fetch(tmp_path, monkeypatch):
    client, db_path = _history(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    radar.record_domain_failure(db, "ai_product", "断网", started_at="2026-12-25T08:30:00+01:00")
    db.close()
    assert "抓取失败" in client.get("/api/radar/domains").json()["domains"][0]["note"]
    old = client.get(f"/api/radar/domains?day={D2}").json()
    assert old["stale"] is False and old["as_of"] is None
    assert [d["note"] for d in old["domains"]] == [None] * 7


def test_day_without_content_is_empty_not_an_error(tmp_path, monkeypatch):
    client, _ = _history(tmp_path, monkeypatch)
    r = client.get("/api/radar/domains?day=2025-01-01")
    assert r.status_code == 200
    assert len(r.json()["domains"]) == 7 and not any(d["items"] for d in r.json()["domains"])


@pytest.mark.parametrize("bad", ["", "abc", "20261220", "2026-13-01", "2026-02-30", "2026-12-20x", "2026-W51-7"])
def test_bad_day_is_422(tmp_path, monkeypatch, bad):
    client, _ = _history(tmp_path, monkeypatch)
    assert client.get("/api/radar/domains", params={"day": bad}).status_code == 422


def test_days_newest_first_with_totals_and_read_once_counts_everywhere(tmp_path, monkeypatch):
    client, _ = _history(tmp_path, monkeypatch)
    body = client.get("/api/radar/days").json()
    assert body["today"] == datetime.now().astimezone().date().isoformat()
    assert body["days"] == [{"day": D3, "total": 1, "unread": 1}, {"day": D2, "total": 3, "unread": 3},
                            {"day": D1, "total": 2, "unread": 2}]
    assert client.post("/api/radar/items/gh:o/a/state", json={"is_read": True}).status_code == 200
    assert [d["unread"] for d in client.get("/api/radar/days").json()["days"]] == [1, 2, 1]
    assert client.get(f"/api/radar/domains?day={D1}").json()["domains"][0]["items"][0]["is_read"] is True


def _post(client, **dd):
    base = {"tldr": "一句话。", "sections": NEW_SECTIONS, "links": []}
    return client.post("/api/radar/items/gh:o/a/analysis", json={"one_liner": "好", "tags": [], "deep_dive": {**base, **dd}})


@pytest.mark.parametrize("missing", ["basics", "how", "example", "value"])
def test_new_deep_dive_needs_four_sections_and_names_the_missing_one(tmp_path, monkeypatch, missing):
    client, _ = _history(tmp_path, monkeypatch)
    for sections in ([s for s in NEW_SECTIONS if s["key"] != missing],
                     [{**s, "md": " \n "} if s["key"] == missing else s for s in NEW_SECTIONS]):
        r = _post(client, sections=sections)
        assert r.status_code == 422 and missing in r.json()["detail"], r.text
        assert [k for k in ("basics", "how", "example", "value") if k in r.json()["detail"]] == [missing]
    assert _post(client).status_code == 200


def test_title_only_dive_is_the_one_exception(tmp_path, monkeypatch):
    client, _ = _history(tmp_path, monkeypatch)
    only = [{"key": "value", "title": "用处", "md": "先记下。"}]
    assert _post(client, tldr="只看到标题和简介：大概是个工具。", sections=only).status_code == 200
    assert _post(client, tldr="大概是个工具，只看到标题和简介。", sections=only).status_code == 422


def test_terms_are_optional_capped_and_non_empty(tmp_path, monkeypatch):
    client, _ = _history(tmp_path, monkeypatch)
    term = {"word": "令牌", "plain": "模型一次读的一小段字"}
    assert "terms" not in _post(client).json()["deep_dive"]
    ok = _post(client, terms=[term] * 8)
    assert ok.status_code == 200 and ok.json()["deep_dive"]["terms"] == [term] * 8
    for bad in ([term] * 9, [{"word": " ", "plain": "x"}], [{"word": "x", "plain": ""}], [{"word": "x"}], ["x"], "x"):
        r = _post(client, terms=bad)
        assert r.status_code == 422 and "terms" in r.json()["detail"], bad


def test_old_stored_deep_dive_still_reads(tmp_path, monkeypatch):
    client, db_path = _history(tmp_path, monkeypatch)
    old = {"tldr": "旧的", "sections": [{"key": "pain", "title": "痛点", "md": "旧"}], "how_steps": None, "links": []}
    db = radar.connect(db_path)
    with db:
        db.execute("UPDATE items SET deep_dive=? WHERE id='gh:o/a'", (json.dumps(old),))
    db.close()
    got = client.get("/api/radar/items/gh:o/a").json()
    assert got["has_deep_dive"] is True and got["deep_dive"] == old


def test_seed_has_three_days_read_unread_and_both_dive_kinds(tmp_path):
    github = [_mock_item(f"gh:{n}", "github", f"https://github.com/{n}") for n in ("Bndrwe/bob", "walidboulanouar/freefall")]
    mock = tmp_path / "mock.json"
    mock.write_text(json.dumps({
        "boards": {b: {"items": github} for b in ("github_daily", "github_weekly", "x_hot")},
        "details": {"gh:Bndrwe/bob": {"tldr": "测试", "sections": [{"key": "pain", "title": "痛点", "md": "测试"}],
                                      "how_steps": None, "links": []}},
    }), encoding="utf-8")
    db_path = Path(tempfile.mkdtemp(dir=tmp_path)) / "radar_test.db"
    seed_mod.seed(db_path, mock)
    db = radar.connect(db_path)
    try:
        days = radar.get_days(db)["days"]
        assert len(days) >= 3
        assert any(d["unread"] == 0 for d in days) and any(0 < d["unread"] < d["total"] for d in days)
        dives = [json.loads(r[0]) for r in db.execute(
            "SELECT i.deep_dive FROM items i JOIN domain_entries e ON e.item_id=i.id "
            "WHERE e.shown_rank IS NOT NULL AND i.deep_dive IS NOT NULL")]
    finally:
        db.close()
    keys = [{s["key"] for s in d["sections"]} for d in dives]
    assert any({"basics", "how", "example", "value"} <= k for k in keys) and any("basics" not in k for k in keys)


def test_latest_is_the_default_pages_date_even_with_nothing_shown(tmp_path, monkeypatch):
    client, db_path = _history(tmp_path, monkeypatch)
    db = radar.connect(db_path)
    _day(db, "ai_product", "2026-12-21")  # 抓了，一条没上页
    db.close()
    body = client.get("/api/radar/days").json()
    assert body["latest"] == client.get("/api/radar/domains").json()["date"] == "2026-12-21"
    assert body["days"][0]["day"] == D3
