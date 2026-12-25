"""前沿雷达按 7 个领域推荐（卡 I）：来源配置、打分排序、抓取、接口、挑选、队列、健康检查。

全部离线：GitHub 搜索是注入的假函数，RSSHub 用 test_radar_x_rsshub 里的假进程和假 HTTP。
"""
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from test_radar_x_rsshub import (  # noqa: F401 -- _offline 是 autouse 夹具，导进来就生效
    FakeRSSHub, _install, _offline, _rsshub_dir)

from workbench import api, config, extras, health, radar

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests" / "fixtures" / "github_search_repos_sample.json"
IDS = ["ai_product", "creator", "learning", "pkm", "workbench", "ui_design", "quant"]
NAMES = ["AI 产品", "自媒体短视频", "学习方法", "知识管理", "个人工作台与工程", "UI 设计", "量化交易"]
ACCOUNT_NAMES = ["AI产品", "自媒体", "学习方法", "知识管理", "工作台", "设计", "量化", "法语"]
NOW = datetime.now().astimezone().replace(microsecond=0)
DAY = NOW.date().isoformat()
V14_KEYS = {
    "id", "source", "title", "author_name", "handle", "avatar_url", "url", "one_liner", "desc", "tags", "lang",
    "metric", "spark", "rank", "rank_prev", "streak_days", "posted_at", "is_new", "is_read", "saved_to_topic",
    "queued_for_deep_dive", "has_deep_dive", "cover_url", "cover_kind", "cover_w", "cover_h",
}
REASON = "把评测做成产品功能的完整案例，有上线数据"


# ---- 造数据 ----

def repo(name, stars=5000, *, age_days=50, desc="A useful tool"):
    created = (NOW - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"full_name": name, "description": desc, "html_url": f"https://github.com/{name}", "stargazers_count": stars,
            "language": "Python", "created_at": created, "topics": []}


def found(*repos, total=None):
    return {"total_count": len(repos) if total is None else total, "items": list(repos)}


class Search:
    """假的 GitHub 搜索：按查询里包含的词返回结果或抛异常，记下每次的完整查询。"""

    def __init__(self, **by_word):
        self.by_word = by_word
        self.queries = []

    def __call__(self, q):
        self.queries.append(q)
        for word, res in self.by_word.items():
            if word in q:
                if isinstance(res, BaseException):
                    raise res
                return res
        return found()


def feed(handle, *posts):
    """posts：(id 尾数, 点赞, 几小时前, 正文)"""
    return {"items": [{
        "title": f"[{likes}] {text}", "url": f"https://x.com/{handle}/status/19900000000000{n:05d}",
        "content_html": text, "date_published": (NOW - timedelta(hours=h)).isoformat(),
        "authors": [{"name": handle, "avatar": f"https://pbs.twimg.com/profile_images/1/{handle}_normal.jpg"}],
    } for n, likes, h, text in posts]}


TEXT = "A long enough post about something worth reading today"


def setup(tmp_path, *, github=None, accounts=None, handles=None, accounts_file="auto", rsshub=True, **extra):
    """在 tmp_path 写最小 config.json（和 radar.db 同目录）与账号文件。"""
    (tmp_path / "courses").mkdir(exist_ok=True)
    (tmp_path / "s.json").write_text('{"days": {}, "updated": "2026-12-20T00:00:00"}', encoding="utf-8")
    raw = {"schedule_json": str(tmp_path / "s.json"), "courses_dir": str(tmp_path / "courses"),
           "db_path": str(tmp_path / "wb.db"), "vault_name": "TestVault", **extra}
    if github is not None:
        raw["radar_domains"] = {d: {"github": qs} for d, qs in github.items()}
    if accounts_file == "auto" and accounts is not None:
        f = tmp_path / "accounts.json"
        f.write_text(json.dumps({"说明": "占位", **accounts}, ensure_ascii=False), encoding="utf-8")
        raw["radar_x_accounts_file"] = str(f)
    elif accounts_file not in ("auto", None):
        raw["radar_x_accounts_file"] = str(accounts_file)
    if handles is not None:
        raw["radar_x_handles"] = handles
    if rsshub:
        if not (tmp_path / "rsshub").exists():
            _rsshub_dir(tmp_path)
        raw["radar_rsshub_dir"] = str(tmp_path / "rsshub")
    (tmp_path / "config.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def all_accounts(**over):
    return {n: over.get(n, []) for n in ACCOUNT_NAMES}


def client(tmp_path, monkeypatch):
    cfg = config.load_config(tmp_path / "config.json")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    monkeypatch.setattr(health, "CONFIG", tmp_path / "config.json")
    monkeypatch.setattr(extras, "local", None)
    return TestClient(api.app)


def no_media(url, **kw):
    raise OSError("测试里不下图")


def fetch(data, search=None, *, board="domains", now=NOW, **kw):
    import tools.radar_fetch as rf
    return rf.run_fetch(board=board, data_dir=data, now=now, repo_searcher=search or Search(),
                        media_getter=kw.pop("media_getter", no_media), **kw)


def domains(c, path="/api/radar/domains"):
    r = c.get(path)
    assert r.status_code == 200, r.text
    return {d["id"]: d for d in r.json()["domains"]}, r.json()


def ids(domain):
    return [it["id"] for it in domain["items"]]


# ---- 接口外形、没配置 ----

def test_no_config_returns_seven_empty_domains_with_note(tmp_path, monkeypatch):
    c = client(setup(tmp_path), monkeypatch)
    by_id, body = domains(c)
    assert [d["id"] for d in body["domains"]] == IDS
    assert [d["name"] for d in body["domains"]] == NAMES
    assert all(d["items"] == [] and d["note"] == "这个领域还没配来源" and d["picked"] is False for d in by_id.values())
    assert body["top"] is None and body["as_of"] is None and body["stale"] is True and body["date"] is None


def test_health_has_one_domains_warn_without_touching_boards_status(tmp_path, monkeypatch):
    c = client(setup(tmp_path), monkeypatch)
    dom = c.get("/api/health").json()["radar"]["domains"]
    assert dom["status"] == "warn" and "还没配来源" in dom["detail"]


def test_wrong_shape_config_is_not_500(tmp_path, monkeypatch):
    setup(tmp_path, radar_domains={"quant": {"github": "topic:x"}, "pkm": ["x"]})
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert len(by_id) == 7
    assert "radar_domains" in by_id["quant"]["note"] and "radar_domains" in by_id["pkm"]["note"]
    setup(tmp_path, radar_domains=["quant"])
    assert len(domains(client(tmp_path, monkeypatch))[0]) == 7


def test_domain_with_sources_but_nothing_good(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:backtesting"]})
    assert fetch(tmp_path, Search(backtesting=found(repo("a/tiny", 3, age_days=900)))) == 0
    by_id, body = domains(client(tmp_path, monkeypatch))
    assert by_id["quant"]["items"] == [] and by_id["quant"]["note"] == "今天没有够格的"
    assert body["as_of"] and body["stale"] is False and body["date"] == DAY


# ---- 抓取：GitHub ----

def test_github_domain_items_have_all_fields_and_order(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:backtesting"]})
    repos = [repo(f"o/r{i}", 1000 * (i + 1)) for i in range(20)]
    assert fetch(tmp_path, Search(backtesting=found(*repos))) == 0
    c = client(tmp_path, monkeypatch)
    by_id, body = domains(c)
    q = by_id["quant"]
    assert ids(q) == ["gh:o/r19", "gh:o/r18", "gh:o/r17"]
    assert [it["rank"] for it in q["items"]] == [1, 2, 3]
    assert q["picked"] is False and q["note"] is None
    for it in q["items"]:
        assert V14_KEYS | {"domain", "score", "pick_reason", "group"} <= set(it)
        assert type(it["score"]) is int and 0 <= it["score"] <= 100
        assert it["domain"] == "quant" and it["pick_reason"] is None and it["group"] is None
        assert it["metric"]["kind"] == "stars_week" and it["metric"]["estimated"] is True
    assert body["top"] == {"domain": "quant", "id": "gh:o/r19"}
    cands, _ = domains(c, "/api/radar/domains/candidates")
    assert len(cands["quant"]["items"]) == 15 and [it["rank"] for it in cands["quant"]["items"]] == list(range(1, 16))


def test_search_query_limits_to_recently_pushed_and_looks_for_new_repos_when_crowded(tmp_path):
    setup(tmp_path, github={"quant": ["topic:small"], "pkm": ["topic:crowded stars:>100"]})
    s = Search(small=found(repo("a/a")), crowded=found(repo("b/b"), total=5000))
    fetch(tmp_path, s)
    week_ago = (NOW.date() - timedelta(days=7)).isoformat()
    assert all(f"pushed:>={week_ago}" in q and "archived:false" in q for q in s.queries)
    assert sum("small" in q for q in s.queries) == 1
    assert ["created:>=" in q for q in s.queries if "crowded" in q] == [False, True]


def test_recorded_github_response_is_parsed(tmp_path, monkeypatch):
    setup(tmp_path, github={"learning": ["topic:spaced-repetition"]})
    fetch(tmp_path, Search(spaced=json.loads(SAMPLE.read_text(encoding="utf-8"))))
    items = domains(client(tmp_path, monkeypatch), "/api/radar/domains/candidates")[0]["learning"]["items"]
    first = next(it for it in items if it["id"] == "gh:mengxi-ream/read-frog")
    assert first["metric"]["total"] == 10767 and first["url"] == "https://github.com/mengxi-ream/read-frog"
    assert first["desc"].startswith("🐸 Read Frog")


def test_repo_without_description_is_skipped(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:x"]})
    fetch(tmp_path, Search(**{"topic:x": found(repo("a/none", desc=None), repo("a/ok"))}))
    assert ids(domains(client(tmp_path, monkeypatch))[0]["quant"]) == ["gh:a/ok"]


@pytest.mark.parametrize("prep, stars, age, want", [
    ("weekly_board", 9000, 500, (777, False)),      # 本周榜上 GitHub 自己给的数
    ("snapshot_7d", 9000, 500, (600, False)),       # 正好 7 天前的快照
    ("snapshot_2d", 9000, 500, (700, True)),        # 2 天涨 200，折成 7 天
    (None, 300, 3, (300, False)),                   # 建库不到 7 天，总星数就是涨星
    (None, 7000, 70, (700, True)),                  # 什么都没有：按建库以来的平均速度估
])
def test_weekly_gain_sources(tmp_path, prep, stars, age, want):
    db = radar.connect(tmp_path / "radar.db")
    if prep == "weekly_board":
        radar.save_board_snapshot(db, "github_weekly", DAY, [{
            "id": "gh:a/b", "source": "github", "title": "a/b", "url": "u", "metric_value": 777, "metric_total": 9000}])
    elif prep:
        days, was = (7, 8400) if prep == "snapshot_7d" else (2, 8800)
        radar.record_star_snapshot(db, "gh:a/b", (NOW.date() - timedelta(days=days)).isoformat(), was)
    created = (NOW - timedelta(days=age)).replace(hour=12).isoformat()  # 取当天中午：NOW 的偏移是固定的，跨夏令时的深夜换成本地日期会差一天
    assert radar.weekly_gain(db, "gh:a/b", stars, created, day=DAY) == want
    db.close()


def test_searched_repos_get_daily_star_snapshot(tmp_path):
    setup(tmp_path, github={"quant": ["topic:x"]})
    fetch(tmp_path, Search(**{"topic:x": found(repo("a/b", 1234), repo("a/tiny", 2, age_days=900))}))
    db = radar.connect(tmp_path / "radar.db")
    assert dict(db.execute("SELECT item_id, stars FROM star_snapshots").fetchall()) == {"gh:a/b": 1234, "gh:a/tiny": 2}
    db.close()


@pytest.mark.parametrize("code", [403, 429])
def test_rate_limit_keeps_last_candidates_and_other_domains_continue(tmp_path, monkeypatch, capsys, code):
    import tools.radar_fetch as rf
    setup(tmp_path, github={"quant": ["topic:q"], "pkm": ["topic:p"]})
    yesterday = NOW - timedelta(days=1)
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/old")), "topic:p": found(repo("p/old"))}), now=yesterday)
    limited = rf.GitHubError(f"GitHub 限流（HTTP {code}）")
    rc = fetch(tmp_path, Search(**{"topic:q": limited, "topic:p": found(repo("p/new"))}))
    assert rc == 1 and str(code) in capsys.readouterr().err
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert ids(by_id["quant"]) == ["gh:q/old"] and "上次" in by_id["quant"]["note"]
    assert ids(by_id["pkm"]) == ["gh:p/new"] and by_id["pkm"]["note"] == "今天够格的只有 1 条"


def test_malformed_search_result_only_hurts_its_own_domain(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"], "pkm": ["topic:p"]})
    assert fetch(tmp_path, Search(**{"topic:q": found({"full_name": "q/broken"}), "topic:p": found(repo("p/a"))})) == 1
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert ids(by_id["pkm"]) == ["gh:p/a"] and "抓取失败" in by_id["quant"]["note"]


def test_gh_cli_errors_become_short_chinese_reasons(monkeypatch):
    import tools.radar_fetch as rf
    monkeypatch.setattr(rf, "GH_SEARCH_PAUSE", 0)
    monkeypatch.setattr(rf.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 1, stdout="", stderr="gh: API rate limit exceeded for user ID 42. (HTTP 403)"))
    with pytest.raises(rf.GitHubError, match=r"限流（HTTP 403）") as e:
        rf.search_repos_gh("topic:x")
    assert "42" not in str(e.value)

    def slow(*a, **k):
        raise subprocess.TimeoutExpired("gh", 20)
    monkeypatch.setattr(rf.subprocess, "run", slow)
    with pytest.raises(rf.GitHubError, match="超时"):
        rf.search_repos_gh("topic:x")


def test_github_time_budget_stops_searching(tmp_path, monkeypatch):
    import tools.radar_fetch as rf
    setup(tmp_path, github={"quant": ["topic:q"]})
    monkeypatch.setattr(rf, "DOMAIN_GITHUB_SECONDS", 0)
    s = Search(**{"topic:q": found(repo("q/a"))})
    assert fetch(tmp_path, s) == 1 and s.queries == []


def test_item_in_two_domains_is_kept_only_where_it_ranks_best(tmp_path, monkeypatch):
    setup(tmp_path, github={"ai_product": ["topic:aa"], "workbench": ["topic:bb"]})
    shared = repo("s/shared", 5000)
    fetch(tmp_path, Search(aa=found(repo("a/big", 90000), shared), bb=found(shared, repo("b/small", 2000))))
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert ids(by_id["ai_product"]) == ["gh:a/big"]
    assert ids(by_id["workbench"]) == ["gh:s/shared", "gh:b/small"]


# ---- 抓取：X 和账号文件 ----

def test_french_candidate_is_never_crowded_out(tmp_path, monkeypatch):
    setup(tmp_path, github={"learning": ["topic:srs"]}, accounts=all_accounts(法语=["fr_acct"], 学习方法=["study"]))
    _install(monkeypatch, FakeRSSHub(feeds={
        "fr_acct": feed("fr_acct", (1, 0, 40, "Une leçon de français assez longue pour compter"), (2, 9, 180, TEXT), (3, 9, 1, "https://t.co/x")),
        "study": feed("study", (11, 900, 2, TEXT))}))
    assert fetch(tmp_path, Search(srs=found(*[repo(f"o/r{i}", 9000 + i) for i in range(30)]))) == 0
    c = client(tmp_path, monkeypatch)
    shown = domains(c)[0]["learning"]["items"]
    cands = domains(c, "/api/radar/domains/candidates")[0]["learning"]["items"]
    assert [it["source"] for it in shown] == ["github"] * 3 + ["x"] * 2 and len(cands) == 15
    for items in (shown, cands):  # 7 天外的、只有链接的不算合格
        assert [it["id"] for it in items if it["group"] == "法语"] == ["x:1990000000000000001"]
    assert [it["rank"] for it in shown] == [1, 2, 3, 1, 2]


def test_each_source_keeps_five_candidate_places_if_good_enough(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["a1", "a2", "a3", "a4"]))
    feeds = {f"a{n}": feed(f"a{n}", (n, 900 + n, 2, TEXT), (n + 4, 900 + n, 3, TEXT)) for n in (1, 2, 3)}
    _install(monkeypatch, FakeRSSHub(feeds={**feeds, "a4": feed("a4", (9, 0, 47, TEXT))}))  # 6 条够格，1 条不到最低分
    fetch(tmp_path, Search(**{"topic:q": found(*[repo(f"o/r{i}", 90000 + i) for i in range(30)])}))
    items = domains(client(tmp_path, monkeypatch), "/api/radar/domains/candidates")[0]["quant"]["items"]
    assert [it["source"] for it in items] == ["github"] * 10 + ["x"] * 5
    assert "x:1990000000000000009" not in [it["id"] for it in items]


def test_one_account_takes_at_most_two_places(tmp_path, monkeypatch):
    setup(tmp_path, accounts=all_accounts(量化=["loud", "quiet"]))
    _install(monkeypatch, FakeRSSHub(feeds={"loud": feed("loud", *[(n, 900 + n, 2, TEXT) for n in range(1, 6)]),
                                            "quiet": feed("quiet", (8, 300, 20, TEXT))}))
    fetch(tmp_path)
    items = domains(client(tmp_path, monkeypatch), "/api/radar/domains/candidates")[0]["quant"]["items"]
    assert [it["handle"] for it in items] == ["@loud", "@loud", "@quiet"]


def test_very_hot_repos_do_not_all_score_100():
    scores = [radar.github_score(g, t) for g, t in ((19558, 202232), (7913, 100604), (4355, 163629), (0, 0))]
    assert scores == sorted(set(scores), reverse=True) and scores[0] <= 100 and scores[-1] == 0


def test_no_qualified_french_is_not_forced(tmp_path, monkeypatch):
    setup(tmp_path, github={"learning": ["topic:srs"]}, accounts=all_accounts(法语=["fr_acct"]))
    _install(monkeypatch, FakeRSSHub(feeds={"fr_acct": feed("fr_acct", (1, 500, 180, TEXT))}))
    fetch(tmp_path, Search(srs=found(repo("o/r"))))
    learning = domains(client(tmp_path, monkeypatch))[0]["learning"]
    assert ids(learning) == ["gh:o/r"] and learning["note"] == "今天够格的只有 1 条"


@pytest.mark.parametrize("kind", ["missing", "broken", "not_object"])
def test_accounts_file_unreadable_keeps_seven_domains(tmp_path, monkeypatch, kind):
    f = tmp_path / "acc.json"
    if kind != "missing":
        f.write_text("{oops" if kind == "broken" else "[1]", encoding="utf-8")
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts_file=f)
    fake = _install(monkeypatch, FakeRSSHub())
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/a"))}))
    c = client(tmp_path, monkeypatch)
    by_id, _ = domains(c)
    assert len(by_id) == 7 and ids(by_id["quant"]) == ["gh:q/a"]
    assert all("X 账号文件" in d["note"] for d in by_id.values())
    assert fake.spawned == []
    dom = c.get("/api/health").json()["radar"]["domains"]
    assert dom["status"] == "warn" and "X 账号文件" in dom["detail"]
    assert str(tmp_path) not in json.dumps(dom) + json.dumps(list(by_id.values()))


def test_accounts_file_without_one_domain_only_affects_that_one(tmp_path, monkeypatch):
    acc = all_accounts(量化=["q_acct"])
    del acc["知识管理"]
    setup(tmp_path, github={"pkm": ["topic:p"]}, accounts=acc)
    _install(monkeypatch, FakeRSSHub(feeds={"q_acct": feed("q_acct", (1, 900, 2, TEXT))}))
    assert fetch(tmp_path, Search(**{"topic:p": found(repo("p/a"))})) == 0
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert "知识管理" in by_id["pkm"]["note"] and ids(by_id["pkm"]) == ["gh:p/a"]
    assert by_id["quant"]["note"] == "今天够格的只有 1 条" and len(by_id["quant"]["items"]) == 1


def test_domain_accounts_stay_out_of_x_hot_and_each_account_is_read_once(tmp_path, monkeypatch):
    setup(tmp_path, handles=["ai_star"], accounts=all_accounts(量化=["q_acct", "AI_Star"], 设计=["@q_acct"]))
    fake = _install(monkeypatch, FakeRSSHub(feeds={
        "ai_star": feed("ai_star", (1, 900, 2, TEXT)), "q_acct": feed("q_acct", (2, 9000, 2, TEXT))}))
    fetch(tmp_path, board="all", html_fetcher=lambda u: "", repo_meta_fetcher=lambda r: None)
    read = [u.split("/")[5].lower() for u in fake.urls if "/twitter/user/" in u]
    assert sorted(read) == ["ai_star", "q_acct"]
    assert len(fake.spawned) == 1 and len(fake.killed) == 1  # 只起一次，抓完关掉
    c = client(tmp_path, monkeypatch)
    hot = c.get("/api/radar?board=x_hot&all=1").json()
    assert [it["handle"] for it in hot["items"]] == ["@ai_star"] and hot["error"] is None
    by_id, _ = domains(c)  # 两个领域都写了 q_acct：同一条帖子只出现一次
    assert sorted(it["handle"] for d in by_id.values() for it in d["items"]) == ["@ai_star", "@q_acct"]


def test_x_read_order_is_x_hot_first_then_one_per_domain(tmp_path):
    import tools.radar_fetch as rf
    setup(tmp_path, handles=["hot1", "hot2"], accounts=all_accounts(AI产品=["a1", "Hot1", "a2"], 量化=["q1"], 法语=["f1"]))
    sources = radar.load_domain_sources(tmp_path)
    assert rf._x_read_order(tmp_path, sources, with_x_hot=True) == ["hot1", "hot2", "a1", "f1", "q1", "a2"]


def test_one_account_fails_others_continue(tmp_path, monkeypatch, capsys):
    setup(tmp_path, accounts=all_accounts(量化=["good", "gone"]))
    _install(monkeypatch, FakeRSSHub(feeds={"good": feed("good", (1, 900, 2, TEXT))}))
    assert fetch(tmp_path) == 0
    quant_d = domains(client(tmp_path, monkeypatch))[0]["quant"]
    assert ids(quant_d) == ["x:1990000000000000001"] and quant_d["note"] == "今天够格的只有 1 条"
    assert "@gone" in capsys.readouterr().err


def test_x_time_budget_uses_what_it_has_and_closes_rsshub(tmp_path, monkeypatch):
    setup(tmp_path, accounts=all_accounts(量化=["first", "second"]))
    fake = FakeRSSHub(feeds={"first": feed("first", (1, 900, 2, TEXT)), "second": feed("second", (2, 900, 2, TEXT))})
    _install(monkeypatch, fake)
    real, clock = fake.open, {"extra": 0}

    def slow_open(url, timeout):
        out = real(url, timeout)
        if "/twitter/user/" in url:
            clock["extra"] += radar.X_BUDGET_SECONDS + 1
        return out
    monkeypatch.setattr(radar, "_rsshub_open", slow_open)
    mono = radar.time.monotonic
    monkeypatch.setattr(radar.time, "monotonic", lambda: mono() + clock["extra"])
    fetch(tmp_path)
    assert [u for u in fake.urls if "second" in u] == [] and len(fake.killed) == 1
    assert ids(domains(client(tmp_path, monkeypatch))[0]["quant"]) == ["x:1990000000000000001"]


def test_rsshub_down_only_costs_the_x_part(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["acct"], 设计=["ui_acct"]))
    _install(monkeypatch, FakeRSSHub(feeds={"acct": feed("acct", (1, 900, 2, TEXT)), "ui_acct": feed("ui_acct", (2, 9000, 30, TEXT))}))
    s = Search(**{"topic:q": found(repo("q/a"))})
    fetch(tmp_path, s, now=NOW)
    _install(monkeypatch, FakeRSSHub(exit_code=1))
    grown = Search(**{"topic:q": found(repo("q/a", 5300))})
    assert fetch(tmp_path, grown, now=NOW + timedelta(days=1)) == 1
    by_id, _ = domains(client(tmp_path, monkeypatch))
    # 上次的 X 帖还在 7 天内的接着用
    assert set(ids(by_id["quant"])) == {"gh:q/a", "x:1990000000000000001"} and "X" in by_id["quant"]["note"]
    # 只有 X 来源的领域：整个抓取失败，显示上次的
    assert ids(by_id["ui_design"]) == ["x:1990000000000000002"] and "抓取失败" in by_id["ui_design"]["note"]


def test_domain_fetch_does_not_flip_ai_flag_of_board_items(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]})
    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, "github_daily", DAY, [{
        "id": "gh:q/a", "source": "github", "title": "q/a", "url": "u", "desc": "plain", "ai_related": True,
        "metric_value": 5, "metric_total": 5000}])
    db.close()
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/a", desc="plain"))}))
    c = client(tmp_path, monkeypatch)
    assert [it["id"] for it in c.get("/api/radar?board=github_daily").json()["items"]] == ["gh:q/a"]


def test_all_skips_domains_when_not_configured(tmp_path, monkeypatch):
    setup(tmp_path, rsshub=False)
    s = Search()
    fetch(tmp_path, s, board="all", html_fetcher=lambda u: "", repo_meta_fetcher=lambda r: None)
    assert s.queries == []
    assert fetch(tmp_path, s) == 1  # 单独点名要抓领域却没配，算失败


# ---- 封面 ----

def test_candidates_get_cover_and_avatar(tmp_path, monkeypatch):
    from test_radar_media import gif
    setup(tmp_path, github={"quant": ["topic:q"]})
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/a"))}),
          media_getter=lambda url, **kw: gif(200, 200) if url.endswith(".png?size=200") else no_media(url))
    it = domains(client(tmp_path, monkeypatch))[0]["quant"]["items"][0]
    assert it["avatar_url"].startswith("/api/radar/media/") and it["cover_url"] == it["avatar_url"]
    assert (it["cover_kind"], it["cover_w"], it["cover_h"]) == ("avatar", 200, 200)


def test_readme_goes_through_logged_in_gh(monkeypatch):
    """README 走 gh（登录后每小时 5000 次），不占免登录那 60 次；其他地址照旧走 http_get。"""
    import tools.radar_fetch as rf
    calls = []
    monkeypatch.setattr(rf.subprocess, "run", lambda cmd, **k: calls.append(cmd) or subprocess.CompletedProcess(cmd, 0, stdout=b"{}", stderr=b""))
    monkeypatch.setattr(rf.radar_media, "http_get", lambda url, **kw: b"direct")
    assert rf.media_get_gh("https://api.github.com/repos/a/b/readme", max_bytes=10) == b"{}"
    assert calls == [["gh", "api", "repos/a/b/readme"]]
    assert rf.media_get_gh("https://github.com/a.png?size=200") == b"direct"


# ---- 挑选 ----

@pytest.fixture
def picked_setup(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"], "pkm": ["topic:p"]})
    fetch(tmp_path, Search(**{"topic:q": found(*[repo(f"q/r{i}", 1000 * (i + 1)) for i in range(8)]),
                              "topic:p": found(repo("p/a"))}))
    return tmp_path, client(tmp_path, monkeypatch)


def picks(*names, reason=REASON):
    return {"picks": [{"id": f"gh:{n}", "pick_reason": reason} for n in names]}


def test_picks_are_saved_in_order_and_enter_queue(picked_setup):
    _, c = picked_setup
    assert c.get("/api/radar/queue").json() == {"items": [], "needs_one_liner": []}  # 没挑之前不排
    r = c.post("/api/radar/domains/quant/picks", json=picks("q/r0", "q/r5"))
    assert r.status_code == 200, r.text
    assert r.json()["id"] == "quant" and r.json()["picked"] is True
    by_id, body = domains(c)
    q = by_id["quant"]
    assert q["picked"] is True and ids(q) == ["gh:q/r0", "gh:q/r5"]
    assert [(it["rank"], it["pick_reason"]) for it in q["items"]] == [(1, REASON), (2, REASON)]
    assert by_id["pkm"]["picked"] is False
    assert body["top"]["id"] == "gh:p/a"  # 各领域第 1 名里分最高的
    queue = c.get("/api/radar/queue").json()
    assert [it["id"] for it in queue["items"]] == ["gh:q/r0", "gh:q/r5"]
    assert [it["id"] for it in queue["needs_one_liner"]] == ["gh:q/r0", "gh:q/r5"]
    detail = c.get("/api/radar/items/gh:q/r5").json()
    assert detail["rank"] == 2 and detail["domain"] == "quant" and detail["metric"]["total"] == 6000
    cands = domains(c, "/api/radar/domains/candidates")[0]["quant"]
    assert len(cands["items"]) == 8 and cands["picked"] is True
    # 重挑：整批替换
    c.post("/api/radar/domains/quant/picks", json=picks("q/r7"))
    assert ids(domains(c)[0]["quant"]) == ["gh:q/r7"]


def test_item_with_deep_dive_leaves_queue(picked_setup):
    _, c = picked_setup
    c.post("/api/radar/domains/pkm/picks", json=picks("p/a"))
    dd = {"tldr": "一句", "sections": [{"key": k, "title": "怎么做", "md": "说明"} for k in ("basics", "how", "example", "value")],
          "links": []}
    assert c.post("/api/radar/items/gh:p/a/analysis", json={"one_liner": "好用", "tags": [], "deep_dive": dd}).status_code == 200
    assert c.get("/api/radar/queue").json() == {"items": [], "needs_one_liner": []}
    it = domains(c)[0]["pkm"]["items"][0]
    assert it["one_liner"] == "好用" and it["has_deep_dive"] is True


def test_empty_picks_means_nothing_good_today(picked_setup):
    _, c = picked_setup
    assert c.post("/api/radar/domains/quant/picks", json={"picks": []}).status_code == 200
    q = domains(c)[0]["quant"]
    assert q["picked"] is True and q["items"] == [] and q["note"] == "今天没有够格的"


@pytest.mark.parametrize("body, word", [
    (picks("p/a"), "候选"),                                              # 别的领域的
    (picks(*[f"q/r{i}" for i in range(6)]), "GitHub 最多 3 条"),
    (picks("q/r1", "q/r1"), "重复"),
    (picks("q/r1", reason="太短"), "10"),
    (picks("q/r1", reason="长" * 61), "60"),
    (picks("q/r1", reason=None), "pick_reason"),
    ({"picks": [{"id": 5, "pick_reason": REASON}]}, "id"),
    ({"picks": [{"id": "gh:q/r1", "pick_reason": REASON, "rank": 1}]}, "字段"),
    ({"picks": "x"}, "picks"),
    ({"picks": [], "more": 1}, "picks"),
    ([], "对象"),
])
def test_bad_picks_reject_whole_batch_with_422(picked_setup, body, word):
    _, c = picked_setup
    if isinstance(body, dict) and isinstance(body.get("picks"), list) and body["picks"]:
        body = {**body, "picks": [*picks("q/r2")["picks"], *body["picks"]][-6:]}  # 混一条合规的，整批也得拒
    r = c.post("/api/radar/domains/quant/picks", json=body)
    assert r.status_code == 422 and word in r.json()["detail"], r.text
    assert domains(c)[0]["quant"]["picked"] is False


def test_unknown_domain_404_and_bad_json_422(picked_setup):
    _, c = picked_setup
    assert c.post("/api/radar/domains/nope/picks", json={"picks": []}).status_code == 404
    assert c.post("/api/radar/domains/quant/picks", content=b"{oops").status_code == 422


def test_refetch_same_day_keeps_picks_next_day_starts_over(picked_setup):
    data, c = picked_setup
    c.post("/api/radar/domains/quant/picks", json=picks("q/r0", "q/r5"))
    s = Search(**{"topic:q": found(*[repo(f"n/r{i}", 50000 + i) for i in range(20)])})
    fetch(data, s)
    assert ids(domains(c)[0]["quant"]) == ["gh:q/r0", "gh:q/r5"]
    assert len(domains(c, "/api/radar/domains/candidates")[0]["quant"]["items"]) == 15
    grown = Search(**{"topic:q": found(*[repo(f"n/r{i}", 50300 + i) for i in range(20)])})
    fetch(data, grown, now=NOW + timedelta(days=1))
    q = domains(c)[0]["quant"]
    assert q["picked"] is False and ids(q)[0] == "gh:n/r19"


def test_rank_prev_and_streak_follow_shown_list(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]})
    def day(grown):
        return Search(**{"topic:q": found(*[repo(f"q/r{i}", 1000 * (i + 1) + grown) for i in range(8)])})
    fetch(tmp_path, day(0), now=NOW - timedelta(days=1))
    c = client(tmp_path, monkeypatch)
    c.post("/api/radar/domains/quant/picks", json=picks("q/r7", "q/r6"))
    fetch(tmp_path, day(100))
    got = {it["id"]: (it["rank_prev"], it["streak_days"]) for it in domains(c)[0]["quant"]["items"]}
    assert got["gh:q/r7"] == (1, 2) and got["gh:q/r6"] == (2, 2) and got["gh:q/r5"] == (None, 1)


# ---- 健康检查、配置登记、旧库 ----

def test_health_domains_ok_then_stale(tmp_path, monkeypatch):
    setup(tmp_path, github={d: ["topic:q"] for d in IDS}, accounts=all_accounts())
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/a"))}))
    c = client(tmp_path, monkeypatch)
    assert c.get("/api/health").json()["radar"]["domains"]["status"] == "ok"
    db = radar.connect(tmp_path / "radar.db")
    with db:
        db.execute("UPDATE fetch_runs SET started_at=? WHERE board='domain:quant'", ((NOW - timedelta(hours=40)).isoformat(),))
    db.close()
    dom = c.get("/api/health").json()["radar"]["domains"]
    assert dom["status"] == "warn" and "量化交易" in dom["detail"] and "UI 设计" not in dom["detail"]


def test_new_config_keys_registered_and_example_has_placeholders():
    raw = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
    assert set(raw["radar_domains"]) == set(IDS) and raw["radar_x_accounts_file"].startswith("C:/path/to/")
    assert {"radar_domains", "radar_x_accounts_file"} <= health.CONFIG_KEYS


def test_old_database_keeps_board_entries_and_gets_domain_table(tmp_path):
    import sqlite3
    old = sqlite3.connect(tmp_path / "radar.db")
    old.execute("CREATE TABLE board_entries (board TEXT NOT NULL, day TEXT NOT NULL, item_id TEXT NOT NULL, rank INTEGER NOT NULL, "
                "metric_value INTEGER NOT NULL, metric_total INTEGER NOT NULL, PRIMARY KEY (board, day, item_id))")
    old.execute("INSERT INTO board_entries VALUES('x_hot','2026-12-20','x:1',1,2,3)")
    old.commit()
    old.close()
    db = radar.connect(tmp_path / "radar.db")
    assert [dict(r) for r in db.execute("SELECT * FROM board_entries")] == [
        {"board": "x_hot", "day": "2026-12-20", "item_id": "x:1", "rank": 1, "metric_value": 2, "metric_total": 3}]
    assert db.execute("SELECT COUNT(*) FROM domain_entries").fetchone()[0] == 0
    db.close()


# ---- 独立复审后的修复 ----

GOOD = [repo("g/a", 50000), repo("g/b", 40000)]  # 都过 55 分


def test_domain_rows_never_enter_board_entries(picked_setup):
    """主分支旧代码读到榜单以外的 board 会 KeyError：领域候选必须只在自己的表里。"""
    data, c = picked_setup
    assert c.post("/api/radar/domains/quant/picks", json=picks("q/r1")).status_code == 200
    db = radar.connect(data / "radar.db")
    boards = {r[0] for r in db.execute("SELECT board FROM board_entries")}
    db.close()
    assert boards <= set(radar.BOARDS)


def test_writing_domain_candidates_leaves_board_entries_alone(tmp_path):
    setup(tmp_path, github={"quant": ["topic:q"]})
    db = radar.connect(tmp_path / "radar.db")
    with db:
        db.execute("INSERT INTO board_entries VALUES('x_hot','2026-12-20','x:1',1,2,3)")
    assert fetch(tmp_path, Search(**{"topic:q": found(*GOOD)})) == 0
    assert db.execute("SELECT COUNT(*) FROM domain_entries").fetchone()[0] == 2
    assert db.execute("SELECT COUNT(*) FROM board_entries").fetchone()[0] == 1
    db.close()


def test_cleanup_keeps_images_of_latest_domain_candidates(picked_setup):
    data, _ = picked_setup
    from workbench import radar_media
    db = radar.connect(data / "radar.db")
    (data / "m").mkdir()
    old = (NOW - timedelta(days=60)).date().isoformat()
    names = {"gh:p/a": "a" * 64 + ".png", "gh:gone/x": "b" * 64 + ".png"}
    with db:
        db.execute("INSERT INTO items(id, source, title, url, first_seen) VALUES('gh:gone/x','github','gone/x','u',?)", (old,))
        for item_id, name in names.items():
            assert radar_media.NAME_RE.fullmatch(name)
            (data / "m" / name).write_bytes(b"x")
            db.execute("UPDATE items SET cover_file=?, media_at=? WHERE id=?", (name, old, item_id))
    assert radar_media.cleanup(db, data / "m", today=NOW.date()) == [names["gh:gone/x"]]
    db.close()


def test_slow_x_does_not_eat_github_time(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["acct"]))
    fake = FakeRSSHub(feeds={"acct": feed("acct", (1, 900, 2, TEXT))})
    _install(monkeypatch, fake)
    real, mono, clock = fake.open, radar.time.monotonic, {"extra": 0}

    def slow_open(url, timeout):
        clock["extra"] += 800 if "/twitter/user/" in url else 0
        return real(url, timeout)
    monkeypatch.setattr(radar, "_rsshub_open", slow_open)
    monkeypatch.setattr(radar.time, "monotonic", lambda: mono() + clock["extra"])
    assert fetch(tmp_path, Search(**{"topic:q": found(*GOOD)})) == 0
    assert clock["extra"] == 800
    assert set(ids(domains(client(tmp_path, monkeypatch))[0]["quant"])) == {"gh:g/a", "gh:g/b", "x:1990000000000000001"}


@pytest.mark.parametrize("bad", [{"id": "gh:q/r1", "pick_reason": REASON + "\ud83d"}, {"id": "gh:q/r1\ud83d", "pick_reason": REASON}])
def test_half_emoji_in_picks_is_422_and_writes_nothing(picked_setup, bad):
    _, c = picked_setup
    body = json.dumps({"picks": [*picks("q/r2")["picks"], bad]})  # 转义成 \\ud83d 发出去
    r = c.post("/api/radar/domains/quant/picks", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "字符" in r.json()["detail"]
    assert domains(c)[0]["quant"]["picked"] is False


def old_low(handle, n, likes, hours=1):
    """一条新帖，外加两条很冷的老帖（让它显得比平时热）。"""
    return feed(handle, (n, likes, hours, TEXT), (n + 50, 1, 100, TEXT), (n + 51, 1, 120, TEXT))


def test_rule_list_needs_55_points_and_50_likes_but_candidates_need_40(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["cold", "warm"]))
    _install(monkeypatch, FakeRSSHub(feeds={"cold": old_low("cold", 1, 49), "warm": old_low("warm", 2, 50)}))
    fetch(tmp_path, Search(**{"topic:q": found(repo("g/a", 50000), repo("g/low", 1200))}))
    c = client(tmp_path, monkeypatch)
    cands = domains(c, "/api/radar/domains/candidates")[0]["quant"]
    score = {it["id"]: it["score"] for it in cands["items"]}
    assert set(score) == {"gh:g/a", "gh:g/low", "x:1990000000000000001", "x:1990000000000000002"}
    assert 40 <= score["gh:g/low"] < 55 <= score["x:1990000000000000001"]
    q = domains(c)[0]["quant"]
    assert ids(q) == ["gh:g/a", "x:1990000000000000002"] and [it["rank"] for it in q["items"]] == [1, 1]
    assert q["note"] == cands["note"] == "今天够格的只有 2 条"
    c.post("/api/radar/domains/quant/picks", json=picks("g/low"))  # 模型可以挑门槛以下的候选，挑完就不再说明
    q = domains(c)[0]["quant"]
    assert ids(q) == ["gh:g/low"] and q["note"] is None


def test_short_note_follows_failure_note_and_stops_once_picked(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q", "topic:bad"]})
    fetch(tmp_path, Search(**{"topic:q": found(*GOOD), "topic:bad": OSError("x")}))
    c = client(tmp_path, monkeypatch)
    failed, short = domains(c)[0]["quant"]["note"].split("；")
    assert "上次" in failed and short == "今天够格的只有 2 条"
    c.post("/api/radar/domains/quant/picks", json=picks("g/b", "g/a"))
    assert domains(c)[0]["quant"]["note"] == failed
    fetch(tmp_path, Search(**{"topic:q": found(*GOOD)}))
    q = domains(c)[0]["quant"]
    assert q["picked"] is True and len(q["items"]) == 2 and q["note"] is None


def test_candidates_below_the_bar_only_say_nothing_qualified(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]})
    fetch(tmp_path, Search(**{"topic:q": found(repo("g/low", 1200))}))
    c = client(tmp_path, monkeypatch)
    q, cands = domains(c)[0]["quant"], domains(c, "/api/radar/domains/candidates")[0]["quant"]
    assert ids(q) == [] and ids(cands) == ["gh:g/low"]
    assert q["note"] == cands["note"] == "今天没有够格的"


def test_french_is_exempt_from_the_rule_bar(tmp_path, monkeypatch):
    setup(tmp_path, github={"learning": ["topic:srs"]}, accounts=all_accounts(法语=["fr_acct"]))
    _install(monkeypatch, FakeRSSHub(feeds={"fr_acct": feed("fr_acct", (1, 0, 40, TEXT))}))
    fetch(tmp_path, Search(srs=found(repo("g/a", 50000), repo("g/low", 1200))))
    assert ids(domains(client(tmp_path, monkeypatch))[0]["learning"]) == ["gh:g/a", "x:1990000000000000001"]


@pytest.mark.parametrize("when", ["searching", "before_write"])
def test_picks_made_during_a_fetch_are_kept(picked_setup, monkeypatch, when):
    data, c = picked_setup

    def pick():
        assert c.post("/api/radar/domains/quant/picks", json=picks("q/r0", "q/r5", "q/r2")).status_code == 200
    new = found(*[repo(f"n/r{i}", 50000 + i) for i in range(20)])  # 新候选里没有挑中的那几条

    class PickingSearch(Search):
        def __call__(self, q):
            if when == "searching" and "topic:q" in q:
                pick()
            return super().__call__(q)
    if when == "before_write":
        real = radar.rank_domains
        done = []

        def rank_then_pick(*a):
            out = real(*a)
            if not done:
                done.append(1)
                pick()
            return out
        monkeypatch.setattr(radar, "rank_domains", rank_then_pick)
    fetch(data, PickingSearch(**{"topic:q": new}))
    q = domains(c)[0]["quant"]
    assert ids(q) == ["gh:q/r0", "gh:q/r5", "gh:q/r2"] and [it["rank"] for it in q["items"]] == [1, 2, 3]
    assert q["picked"] is True and all(it["pick_reason"] == REASON for it in q["items"])
    cands = domains(c, "/api/radar/domains/candidates")[0]["quant"]["items"]
    assert len(cands) == 15 and [it["rank"] for it in cands] == list(range(1, 16))


def test_long_x_post_is_cut_to_2000_chars_after_ai_check():
    text = "x" * 2500 + " LLM agent"
    raw = feed("acct", (1, 9, 1, text))
    raw["items"][0]["title"] = "[9] x"
    got, = radar.parse_rsshub_feed(raw)
    assert len(got["desc"]) == 2000 and got["ai_related"] is True


def test_line_breaks_do_not_help_a_post_reach_the_minimum_length():
    posts = radar.parse_rsshub_feed(feed("acct", (1, 900, 1, "abcd<br><br>efgh"), (2, 900, 1, "abcd<br><br>efghi")))
    assert [p["desc"] for p in posts] == ["abcd\n\nefgh", "abcd\n\nefghi"]
    assert [it["id"] for it in radar.x_domain_items(posts, None, now=NOW)] == ["x:1990000000000000002"]  # 压成一行 9 字、10 字


def test_half_emoji_post_does_not_stop_its_domain_or_the_next_ones(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(**{"AI产品": ["bad"], "自媒体": ["good"]}))
    _install(monkeypatch, FakeRSSHub(feeds={"bad": feed("bad", (1, 900, 1, TEXT + " \ud83d")), "good": feed("good", (2, 900, 1, TEXT))}))
    assert fetch(tmp_path, Search(**{"topic:q": found(repo("q/a"))})) == 0
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert by_id["ai_product"]["items"][0]["desc"] == TEXT
    assert len(by_id["creator"]["items"]) == 1 and ids(by_id["quant"]) == ["gh:q/a"]


def test_domain_that_cannot_be_written_is_a_failure_and_the_rest_go_on(tmp_path, monkeypatch, capsys):
    setup(tmp_path, github={"ai_product": ["topic:bad"], "quant": ["topic:q"]})
    fetch(tmp_path, Search(**{"topic:bad": found(repo("b/old"))}), now=NOW - timedelta(days=1))
    asked = []

    def media(url, **kw):
        asked.append(url)
        raise OSError("测试里不下图")
    rc = fetch(tmp_path, Search(**{"topic:bad": found(repo("b/new", desc="tool \ud83d")), "topic:q": found(repo("q/a"))}),
               media_getter=media)
    assert rc == 1 and "[fail] ai_product: 写库失败" in capsys.readouterr().err
    by_id, _ = domains(client(tmp_path, monkeypatch))
    assert ids(by_id["quant"]) == ["gh:q/a"]
    assert ids(by_id["ai_product"]) == ["gh:b/old"] and "抓取失败" in by_id["ai_product"]["note"]
    assert any("q/a" in u for u in asked) and not any("b/new" in u for u in asked)


# ---- GitHub 和 X 分开推荐 ----

def xid(n):
    return f"x:19900000000000{n:05d}"


def mixed_picks(gh=0, x=0):
    return {"picks": [{"id": i, "pick_reason": REASON} for i in
                      [*(f"gh:m/r{n}" for n in range(gh)), *(xid(n) for n in range(1, x + 1))]]}


@pytest.fixture
def mixed_setup(tmp_path, monkeypatch):
    """量化：GitHub 5 个、X 3 个账号各 1 条，全都过推荐门槛。"""
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["a1", "a2", "a3"]))
    fake = FakeRSSHub(feeds={f"a{n}": feed(f"a{n}", (n, 9000 - n, 2, TEXT)) for n in (1, 2, 3)})
    _install(monkeypatch, fake)

    def search(grown=0):  # 隔天再抓要涨星，不然周涨星是 0、分数掉到门槛下
        return Search(**{"topic:q": found(*[repo(f"m/r{i}", 90000 - i * 1000 + grown) for i in range(5)])})
    assert fetch(tmp_path, search()) == 0
    return tmp_path, client(tmp_path, monkeypatch), search


@pytest.mark.parametrize("gh, x, words, absent", [
    (4, 0, ["GitHub 最多 3 条，这次给了 4 条"], "X 最多"),
    (0, 3, ["X 最多 2 条，这次给了 3 条"], "GitHub 最多"),
    (2, 3, ["X 最多 2 条，这次给了 3 条"], "GitHub 最多"),  # 总数没超 5，X 那边超了也不行
    (4, 3, ["GitHub 最多 3 条，这次给了 4 条", "X 最多 2 条，这次给了 3 条"], "候选"),
])
def test_picks_over_one_sources_quota_are_422_and_say_which(mixed_setup, gh, x, words, absent):
    _, c, _ = mixed_setup
    r = c.post("/api/radar/domains/quant/picks", json=mixed_picks(gh, x))
    assert r.status_code == 422, r.text
    assert all(w in r.json()["detail"] for w in words) and absent not in r.json()["detail"]
    assert domains(c)[0]["quant"]["picked"] is False


def test_full_quota_is_accepted_and_ranks_count_inside_each_source(mixed_setup):
    _, c, _ = mixed_setup
    body = mixed_picks(3, 2)
    body["picks"] = [body["picks"][i] for i in (3, 0, 4, 1, 2)]  # 两边混着给
    assert c.post("/api/radar/domains/quant/picks", json=body).status_code == 200
    q = domains(c)[0]["quant"]
    assert [(it["id"], it["rank"]) for it in q["items"]] == [
        ("gh:m/r0", 1), ("gh:m/r1", 2), ("gh:m/r2", 3), (xid(1), 1), (xid(2), 2)]
    assert c.get(f"/api/radar/items/{xid(2)}").json()["rank"] == 2


def test_rule_list_uses_the_same_quota(mixed_setup):
    _, c, _ = mixed_setup
    q = domains(c)[0]["quant"]
    assert ids(q) == ["gh:m/r0", "gh:m/r1", "gh:m/r2", xid(1), xid(2)] and q["note"] is None


def test_rank_prev_is_the_place_inside_its_own_source(mixed_setup):
    data, c, search = mixed_setup
    fetch(data, search(3000), now=NOW + timedelta(days=1))
    got = {it["id"]: (it["rank"], it["rank_prev"]) for it in domains(c)[0]["quant"]["items"]}
    assert got == {"gh:m/r0": (1, 1), "gh:m/r1": (2, 2), "gh:m/r2": (3, 3), xid(3): (1, None)}
    body = mixed_picks(1, 0)
    body["picks"].insert(0, {"id": xid(3), "pick_reason": REASON})  # 库里 X 在前，GitHub 那条仍是 GitHub 第 1
    assert c.post("/api/radar/domains/quant/picks", json=body).status_code == 200
    got = {it["id"]: (it["rank"], it["rank_prev"]) for it in domains(c)[0]["quant"]["items"]}
    assert got == {"gh:m/r0": (1, 1), xid(3): (1, None)}


def test_top_is_the_best_first_place_of_either_source(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]}, accounts=all_accounts(量化=["a1"]))
    _install(monkeypatch, FakeRSSHub(feeds={"a1": old_low("a1", 1, 9000)}))
    fetch(tmp_path, Search(**{"topic:q": found(repo("g/a", 50000))}))
    _, body = domains(client(tmp_path, monkeypatch))
    assert body["top"] == {"domain": "quant", "id": xid(1)}


def test_french_place_does_not_push_x_over_its_quota(tmp_path, monkeypatch):
    setup(tmp_path, github={"learning": ["topic:srs"]}, accounts=all_accounts(法语=["fr"], 学习方法=["s1", "s2"]))
    _install(monkeypatch, FakeRSSHub(feeds={
        "fr": feed("fr", (1, 0, 40, TEXT)), "s1": feed("s1", (2, 9000, 2, TEXT)), "s2": feed("s2", (3, 8000, 2, TEXT))}))
    fetch(tmp_path, Search(srs=found(*[repo(f"g/r{i}", 90000 - i) for i in range(5)])))
    learning = domains(client(tmp_path, monkeypatch))[0]["learning"]
    assert ids(learning) == ["gh:g/r0", "gh:g/r1", "gh:g/r2", xid(2), xid(1)]  # 顶掉的是 X 的第 2 条，不占 GitHub 的


def test_domain_x_window_is_seven_days_and_x_hot_stays_48_hours(tmp_path, monkeypatch):
    setup(tmp_path, handles=["acct"], accounts=all_accounts(量化=["acct"]))
    _install(monkeypatch, FakeRSSHub(feeds={"acct": feed(
        "acct", (1, 9000, 24, TEXT + " AI"), (2, 9000, 5 * 24, TEXT + " AI"), (3, 9000, 8 * 24, TEXT + " AI"))}))
    fetch(tmp_path, board="all", html_fetcher=lambda u: "", repo_meta_fetcher=lambda r: None)
    c = client(tmp_path, monkeypatch)
    assert ids(domains(c, "/api/radar/domains/candidates")[0]["quant"]) == [xid(1), xid(2)]
    assert [it["id"] for it in c.get("/api/radar?board=x_hot&all=1").json()["items"]] == [xid(1)]
    assert radar.X_WINDOW_HOURS == 48


def test_x_freshness_runs_out_after_seven_days():
    fresh = [radar.x_score(0, 0, h) for h in (0, 84, 168, 200)]
    assert fresh == [25, 12, 0, 0]


def test_x_post_shown_on_an_earlier_day_is_no_longer_a_candidate_anywhere(tmp_path, monkeypatch):
    setup(tmp_path, accounts=all_accounts(量化=["a1", "a2"]))
    feeds = {"a1": feed("a1", (1, 9000, 2, TEXT)), "a2": feed("a2", (2, 40, 2, TEXT))}
    _install(monkeypatch, FakeRSSHub(feeds=feeds))
    fetch(tmp_path)
    c = client(tmp_path, monkeypatch)
    quant_d = domains(c)[0]["quant"]
    cands = domains(c, "/api/radar/domains/candidates")[0]["quant"]
    assert ids(quant_d) == [xid(1)] and ids(cands) == [xid(1), xid(2)]  # 第 2 条只是候选，没上过页面
    setup(tmp_path, accounts=all_accounts(量化=["a2"], AI产品=["a1"]))  # 换到别的领域也算推荐过
    fetch(tmp_path, now=NOW + timedelta(hours=24))
    by_id = domains(c, "/api/radar/domains/candidates")[0]
    assert ids(by_id["ai_product"]) == [] and ids(by_id["quant"]) == [xid(2)]


def test_x_post_that_was_only_a_candidate_can_come_back(tmp_path, monkeypatch):
    setup(tmp_path, accounts=all_accounts(量化=["a1", "a2", "a3"]))
    _install(monkeypatch, FakeRSSHub(feeds={f"a{n}": feed(f"a{n}", (n, 9000 - n, 2, TEXT)) for n in (1, 2, 3)}))
    fetch(tmp_path)
    c = client(tmp_path, monkeypatch)
    assert ids(domains(c)[0]["quant"]) == [xid(1), xid(2)]
    fetch(tmp_path, now=NOW + timedelta(days=1))
    assert ids(domains(c)[0]["quant"]) == [xid(3)]


def test_same_day_refetch_keeps_shown_and_picked_x_posts(mixed_setup):
    data, c, search = mixed_setup
    before = ids(domains(c)[0]["quant"])
    fetch(data, search())
    assert ids(domains(c)[0]["quant"]) == before  # 没挑过：今天已经在页面上的不算推荐过
    c.post("/api/radar/domains/quant/picks", json=mixed_picks(1, 2))
    fetch(data, search())
    q = domains(c)[0]["quant"]
    assert ids(q) == ["gh:m/r0", xid(1), xid(2)] and q["picked"] is True


def test_picked_today_survives_even_if_it_was_shown_yesterday(mixed_setup, monkeypatch):
    """X 断了用昨天的补，今天又挑中了它；之后 X 恢复重抓，已挑中的不能因为去重丢掉。"""
    data, c, search = mixed_setup
    ok = radar.read_x_feeds
    monkeypatch.setattr(radar, "read_x_feeds", lambda *a, **k: (_ for _ in ()).throw(radar.XFetchError("X 断了")))
    tomorrow = NOW + timedelta(days=1)
    assert fetch(data, search(3000), now=tomorrow) == 1
    assert c.post("/api/radar/domains/quant/picks", json=mixed_picks(1, 1)).status_code == 200
    monkeypatch.setattr(radar, "read_x_feeds", ok)
    fetch(data, search(3000), now=tomorrow)
    assert ids(domains(c)[0]["quant"]) == ["gh:m/r0", xid(1)]
    assert xid(2) not in ids(domains(c, "/api/radar/domains/candidates")[0]["quant"])  # 没挑中的照样去掉


def test_x_down_does_not_empty_the_page_because_of_dedup(mixed_setup, monkeypatch):
    data, c, search = mixed_setup
    _install(monkeypatch, FakeRSSHub(exit_code=1))
    assert fetch(data, search(9000), now=NOW + timedelta(days=5)) == 1  # 补的帖子也按 7 天算
    q = domains(c)[0]["quant"]
    assert ids(q)[3:] == [xid(1), xid(2)] and "X 这次没抓全，用上次的补了" in q["note"]
    fetch(data, search(15000), now=NOW + timedelta(days=8))
    assert all(i.startswith("gh:") for i in ids(domains(c)[0]["quant"]))


def test_short_note_counts_only_sources_the_domain_has(tmp_path, monkeypatch):
    setup(tmp_path, github={"quant": ["topic:q"]})
    fetch(tmp_path, Search(**{"topic:q": found(*[repo(f"g/r{i}", 90000 - i) for i in range(3)])}))
    q = domains(client(tmp_path, monkeypatch))[0]["quant"]
    assert len(q["items"]) == 3 and q["note"] is None  # 只配了 GitHub，3 条就是满的
