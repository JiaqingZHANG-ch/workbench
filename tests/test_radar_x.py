"""前沿雷达 X 采集器（X 官方 API v2，app-only Bearer token）离线测试。

HTTP 全部用假的 urlopen（monkeypatch），不联网、不花钱；token 都是编的假值。
"""
import email.message
import io
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from workbench import radar

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_POSTS = ROOT / "tests" / "fixtures" / "x_api_user_posts_sample.json"
FIXTURE_USERS = ROOT / "tests" / "fixtures" / "x_api_users_by_sample.json"
FIXTURE_HTML = ROOT / "tests" / "fixtures" / "github_trending_daily.html"
TZ = timezone(timedelta(hours=1))
FAKE_TOKEN = "FAKE-BEARER-0000%2Bfake%3Dvalue"
FAKE_ENV_TOKEN = "FAKE-BEARER-FROM-ENV-1111"
NOW_X = datetime(2026, 12, 20, 10, 30, tzinfo=TZ)  # = 09:30Z；样本帖子都在这之前 48 小时内

ITEM_KEYS = {
    "id", "source", "title", "author_name", "handle", "avatar_url", "url", "one_liner", "desc",
    "tags", "lang", "metric", "spark", "rank", "rank_prev", "streak_days", "posted_at", "is_new",
    "is_read", "saved_to_topic", "queued_for_deep_dive", "has_deep_dive",
    "cover_url", "cover_kind", "cover_w", "cover_h",
}
# 编的公开大 V 账号 id（假值），不在这里的 handle 一律当「不存在」
KNOWN_USERS = {"karpathy": "1000000001", "sama": "1000000002", "openai": "1000000003",
               "ylecun": "1000000004", "anthropicai": "1000000005"}


def _posts_fixture() -> dict:
    return json.loads(FIXTURE_POSTS.read_text(encoding="utf-8"))


def _user_obj(handle: str) -> dict:
    uid = KNOWN_USERS[handle.lower()]
    return {"id": uid, "name": f"{handle} (fixture)", "username": handle,
            "profile_image_url": f"https://pbs.twimg.com/profile_images/{uid}/fixture_normal.jpg"}


def _posts_for(handle: str, *, like_offset: int = 0) -> dict:
    """把样本改成某个账号的帖子（改 id、author_id、点赞），用来测多账号合并排序。"""
    payload = _posts_fixture()
    uid = KNOWN_USERS[handle.lower()]
    for tw in payload["data"]:
        tw["id"] = uid[-2:] + tw["id"][2:]
        tw["author_id"] = uid
        tw["public_metrics"]["like_count"] += like_offset
    return payload


def _problem(status: int, type_: str, **extra) -> dict:
    return {"title": "fixture problem", "detail": f"echo {FAKE_TOKEN}", "status": status,
            "type": f"https://api.x.com/2/problems/{type_}" if type_ != "about:blank" else type_, **extra}


class HTTP:
    """假接口要返回的一个 HTTP 错误。"""

    def __init__(self, status: int, body: dict | None = None):
        self.status = status
        self.body = body or {}


class FakeResp:
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")
        self.status = 200

    def read(self, *a):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeX:
    """假的 urlopen：模拟 GET /2/users/by 和 GET /2/users/:id/tweets，记下每次请求。

    `posts`：小写 handle -> 帖子响应（默认用样本改出来的）；`fail`：'users_by' 或小写 handle ->
    要抛的异常或 HTTP(...)。服务器端照文档处理 max_results 和 start_time。
    """

    def __init__(self, posts: dict | None = None, fail: dict | None = None):
        self.posts = posts or {}
        self.fail = fail or {}
        self.calls: list[dict] = []

    def _raise(self, req, f):
        if isinstance(f, HTTP):
            raise urllib.error.HTTPError(req.full_url, f.status, "fixture", email.message.Message(),
                                         io.BytesIO(json.dumps(f.body).encode("utf-8")))
        raise f

    def __call__(self, req, timeout=None, **kw):
        parts = urlsplit(req.full_url)
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.calls.append({"method": req.get_method(), "host": parts.netloc, "path": parts.path,
                           "query": q, "url": req.full_url, "timeout": timeout, "req": req,
                           "auth": req.get_header("Authorization")})
        if parts.path == "/2/users/by":
            if "users_by" in self.fail:
                self._raise(req, self.fail["users_by"])
            names = q["usernames"].split(",")
            found = [_user_obj(n) for n in names if n.lower() in KNOWN_USERS]
            missing = [n for n in names if n.lower() not in KNOWN_USERS]
            body: dict = {"data": found} if found else {}
            if missing:
                body["errors"] = [{"value": n, "detail": f"Could not find user with usernames: [{n}].",
                                   "title": "Not Found Error", "resource_type": "user",
                                   "parameter": "usernames", "resource_id": n,
                                   "type": "https://api.x.com/2/problems/resource-not-found"} for n in missing]
            return FakeResp(body)
        m = re.fullmatch(r"/2/users/(\d+)/tweets", parts.path)
        assert m, parts.path
        handle = next(h for h, uid in KNOWN_USERS.items() if uid == m.group(1))
        if handle in self.fail:
            self._raise(req, self.fail[handle])
        payload = self.posts.get(handle) or _posts_for(handle, like_offset=int(m.group(1)[-1]))
        start = datetime.fromisoformat(q["start_time"]) if "start_time" in q else None
        data = [tw for tw in payload.get("data", [])
                if start is None or datetime.fromisoformat(tw["created_at"]) >= start]
        data = data[: int(q.get("max_results", 10))]
        out = {"meta": {"result_count": len(data)}}
        if data:
            out["data"] = data
        return FakeResp(out)

    def paths(self, kind: str) -> list[dict]:
        return [c for c in self.calls if (c["path"] == "/2/users/by") == (kind == "users_by")]


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """默认任何联网都直接失败；也不让本机真实的 X_BEARER_TOKEN 混进测试。"""
    monkeypatch.delenv("X_BEARER_TOKEN", raising=False)

    def _no_network(*a, **kw):
        raise AssertionError("测试里不许联网")

    monkeypatch.setattr(urllib.request, "urlopen", _no_network)


def _setup_data(tmp_path: Path, *, handles=("karpathy",), token: str | None = FAKE_TOKEN, **cfg_extra) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg = {"radar_x_source": "api"}  # 卡 D 起默认走 RSSHub；这个文件测的是卡 C 的官方 API
    if handles is not None:
        cfg["radar_x_handles"] = list(handles)
    cfg.update(cfg_extra)
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    if token is not None:
        (tmp_path / radar.X_API_ENV_FILE).write_text(f"X_BEARER_TOKEN={token}\n", encoding="utf-8")
    return tmp_path


def _patch(monkeypatch, fake):
    monkeypatch.setattr(urllib.request, "urlopen", fake)
    return fake


def _no_secret(text: str) -> None:
    assert FAKE_TOKEN not in text and "FAKE-BEARER" not in text and "Bearer FAKE" not in text


def _run_x_board(tmp_path, monkeypatch, capsys, fake):
    import tools.radar_fetch as rf

    _patch(monkeypatch, fake)
    rc = rf.run_fetch(board="x_hot", data_dir=tmp_path, now=NOW_X)
    db = radar.connect(tmp_path / "radar.db")
    board = radar.get_board(db, "x_hot", include_all=True, now=NOW_X + timedelta(minutes=5))
    runs = [dict(r) for r in db.execute("SELECT ok, error FROM fetch_runs WHERE board='x_hot' ORDER BY id")]
    db.close()
    out = capsys.readouterr()
    _no_secret(out.out + out.err)
    for r in runs:
        _no_secret(r["error"] or "")
    return rc, board


# ---- 映射 ----

def test_fixture_maps_to_22_contract_keys(tmp_path):
    raw = radar.parse_x_api_posts(_posts_fixture(), json.loads(FIXTURE_USERS.read_text(encoding="utf-8"))["data"][0])
    assert len(raw) >= 10
    for it in raw:
        assert it["tweet_id"].isdigit() and it["id"] == f"x:{it['tweet_id']}"
        assert it["source"] == "x" and it["handle"] == "@karpathy"
        assert it["author_name"] == "Andrej Karpathy (fixture)"
        assert it["avatar_url"].startswith("https://pbs.twimg.com/")
        assert it["url"] == f"https://x.com/karpathy/status/{it['tweet_id']}"
        assert isinstance(it["likes"], int) and it["metric_value"] == it["likes"]
        assert datetime.fromisoformat(it["posted_at"]).tzinfo is not None
        assert len(it["title"]) <= 80
    assert {it["likes"] for it in raw} >= {12400, 5200}  # 取的是 public_metrics.like_count
    assert any(it["ai_related"] for it in raw) and not all(it["ai_related"] for it in raw)

    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, "x_hot", "2026-12-20", raw, started_at="2026-12-20T10:30:00+01:00")
    board = radar.get_board(db, "x_hot", include_all=True, now=NOW_X)
    db.close()
    assert len(board["items"]) == len(raw)
    for item in board["items"]:
        assert set(item) == ITEM_KEYS
        assert item["metric"]["kind"] == "likes"


# ---- 成功路径和请求形状 ----

def test_fetch_x_success_read_only_requests(tmp_path, monkeypatch):
    _setup_data(tmp_path, handles=("@karpathy", "sama"))
    fake = _patch(monkeypatch, FakeX())

    items = radar.fetch_x(["@karpathy", "sama"], data_dir=tmp_path, now=NOW_X)

    assert len(items) == 10  # 默认每个账号 5 条
    likes = [it["likes"] for it in items]
    assert likes == sorted(likes, reverse=True)
    assert {it["handle"] for it in items} == {"@karpathy", "@sama"}

    assert len(fake.paths("users_by")) == 1
    assert fake.paths("users_by")[0]["query"]["usernames"] == "karpathy,sama"
    tweets_calls = fake.paths("tweets")
    assert len(tweets_calls) == 2
    for c in fake.calls:
        assert c["method"] == "GET" and c["host"] == "api.x.com"  # 只读
        assert c["auth"] == f"Bearer {FAKE_TOKEN}"
        assert FAKE_TOKEN not in c["url"]
        # 接口重定向到别的域名时不带上 token
        assert "Authorization" in c["req"].unredirected_hdrs and "Authorization" not in c["req"].headers
        assert c["timeout"] and c["timeout"] > 0
    for c in tweets_calls:
        q = c["query"]
        assert q["max_results"] == "5"
        assert set(q["exclude"].split(",")) == {"retweets", "replies"}
        assert {"created_at", "public_metrics"} <= set(q["tweet.fields"].split(","))
        assert q["start_time"] == "2026-12-18T09:30:00Z"  # 48 小时前，UTC
        assert "expansions" not in q  # 不顺带拉用户对象（User: Read 另收钱）


def test_x_hot_success_via_run_fetch(tmp_path, monkeypatch, capsys):
    _setup_data(tmp_path)
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, FakeX())
    assert rc == 0
    assert board["error"] is None
    assert board["as_of"] == "2026-12-20T10:30:00+01:00"
    assert len(board["items"]) == 5
    assert all(it["source"] == "x" for it in board["items"])


# ---- 报错 ----

ERROR_CASES = {
    "no_handles": "没配置 radar_x_handles",
    "no_token": "没配置 X token",
    "token_401": "X token 无效",
    "credits_402": "额度用完或没充值",
    "spend_cap": "花费上限",
    "rate_429": "限流",
    "timeout": "超时",
}


def _fake_for(case: str) -> FakeX:
    return FakeX(fail={
        "token_401": {"users_by": HTTP(401, _problem(401, "about:blank"))},
        "credits_402": {"karpathy": HTTP(402, _problem(402, "credits-depleted", billing_url="https://console.x.com"))},
        "spend_cap": {"karpathy": HTTP(429, _problem(429, "usage-capped", used=3000000, cap=3000000))},
        "rate_429": {"karpathy": HTTP(429, _problem(429, "rate-limit-exceeded"))},
        "timeout": {"karpathy": TimeoutError("timed out")},
    }.get(case, {}))


@pytest.mark.parametrize("case", sorted(ERROR_CASES))
def test_x_hot_errors_are_distinct_chinese_and_keep_old_data(tmp_path, monkeypatch, capsys, case):
    _setup_data(tmp_path, handles=None if case == "no_handles" else ("karpathy",),
                token=None if case == "no_token" else FAKE_TOKEN)
    prev = radar.parse_x_api_posts(_posts_fixture(), _user_obj("karpathy"))[:2]
    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, "x_hot", "2026-12-19", prev, started_at="2026-12-19T10:30:00+01:00")
    db.close()

    fake = _fake_for(case)
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, fake)

    assert rc == 1
    assert ERROR_CASES[case] in board["error"]
    assert board["as_of"] == "2026-12-19T10:30:00+01:00"  # 不覆盖上一次的数据
    assert [it["id"] for it in board["items"]] == [it["id"] for it in prev]
    if case in ("no_handles", "no_token"):
        assert fake.calls == []  # 前置条件不满足时根本不发请求


def test_error_messages_are_all_different(tmp_path, monkeypatch):
    seen = set()
    for case in ERROR_CASES:
        sub = _setup_data(tmp_path / case, token=None if case == "no_token" else FAKE_TOKEN)
        _patch(monkeypatch, _fake_for(case))
        with pytest.raises(radar.XFetchError) as ei:
            radar.fetch_x([] if case == "no_handles" else ["karpathy"], data_dir=sub, now=NOW_X)
        # 不把 HTTPError（带响应体）挂在异常链上
        assert ei.value.__cause__ is None and (ei.value.__context__ is None or ei.value.__suppress_context__)
        _no_secret(str(ei.value))
        seen.add(str(ei.value))
    assert len(seen) == len(ERROR_CASES)


@pytest.mark.parametrize("exc", [urllib.error.URLError(TimeoutError("timed out")), TimeoutError("timed out")])
def test_connect_and_read_timeouts_both_say_timeout(tmp_path, monkeypatch, exc):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX(fail={"users_by": exc}))
    with pytest.raises(radar.XFetchError, match="超时"):
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)


def test_credits_depleted_by_type_even_without_402(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX(fail={"karpathy": HTTP(403, _problem(403, "credits-depleted"))}))
    with pytest.raises(radar.XFetchError, match="额度用完或没充值"):
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)


def test_spend_cap_reached_problem_says_spend_cap(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX(fail={"karpathy": HTTP(402, _problem(402, "spend-cap-reached"))}))
    with pytest.raises(radar.XFetchError, match="花费上限"):
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)


def test_bad_token_chars_rejected_before_request(tmp_path, monkeypatch):
    _setup_data(tmp_path, token="FAKE-BEARER bad\tvalue")
    fake = _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError, match="X token 格式不对") as ei:
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)
    _no_secret(str(ei.value))
    assert fake.calls == []


def test_invalid_handle_rejected_before_request(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    fake = _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError, match="radar_x_handles"):
        radar.fetch_x(["../2/tweets"], data_dir=tmp_path, now=NOW_X)
    assert fake.calls == []


# ---- token 来源 ----

def test_env_token_takes_priority_over_data_file(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    monkeypatch.setenv("X_BEARER_TOKEN", FAKE_ENV_TOKEN)
    fake = _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)
    assert {c["auth"] for c in fake.calls} == {f"Bearer {FAKE_ENV_TOKEN}"}


def test_token_file_with_bom_comments_and_quotes(tmp_path, monkeypatch):
    _setup_data(tmp_path, token=None)
    (tmp_path / radar.X_API_ENV_FILE).write_text(
        f"\ufeff# X 官方 API\n\nX_BEARER_TOKEN=\"{FAKE_TOKEN}\"\n", encoding="utf-8")
    fake = _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)
    assert {c["auth"] for c in fake.calls} == {f"Bearer {FAKE_TOKEN}"}


def test_undecodable_token_file_raises_chinese_error_without_raw_bytes(tmp_path, monkeypatch):
    _setup_data(tmp_path, token=None)
    (tmp_path / radar.X_API_ENV_FILE).write_bytes(b"X_BEARER_TOKEN=\xff\xfeFAKE-BEARER")
    _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError, match="data/x_api.env") as ei:
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)
    assert ei.value.__cause__ is None and ei.value.__suppress_context__
    _no_secret(str(ei.value))


def test_token_file_is_env_and_skipped_by_daily_backup(tmp_path):
    from datetime import date

    from workbench import backup

    assert radar.X_API_ENV_FILE.endswith(".env")  # backup.py 不备份 .env
    data_dir = _setup_data(tmp_path / "data")
    target = backup.run(data_dir, dest=tmp_path / "bk", today=date(2026, 12, 21))
    assert (target / "config.json").exists()  # 备份确实跑了
    assert not (target / radar.X_API_ENV_FILE).exists()
    for f in target.rglob("*"):
        if f.is_file():
            assert b"FAKE-BEARER" not in f.read_bytes(), f


# ---- 省钱 ----

def test_user_id_cache_hit_skips_user_lookup(tmp_path, monkeypatch):
    _setup_data(tmp_path, handles=("karpathy", "sama"))
    first = _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy", "sama"], data_dir=tmp_path, now=NOW_X)
    assert len(first.paths("users_by")) == 1
    cache = json.loads((tmp_path / radar.X_USER_CACHE_FILE).read_text(encoding="utf-8"))
    assert cache["karpathy"]["id"] == KNOWN_USERS["karpathy"]

    second = _patch(monkeypatch, FakeX())
    radar.fetch_x(["Karpathy", "sama"], data_dir=tmp_path, now=NOW_X)  # 大小写不同也算命中
    assert second.paths("users_by") == []
    assert len(second.paths("tweets")) == 2

    third = _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy", "sama", "ylecun"], data_dir=tmp_path, now=NOW_X)
    assert [c["query"]["usernames"] for c in third.paths("users_by")] == ["ylecun"]  # 只查新加的


def test_max_per_handle_default_and_clamped_to_api_limits(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    for given, expected in ((None, "5"), (1, "5"), (7, "7"), (500, "100"), ("abc", "5"), (True, "5")):
        fake = _patch(monkeypatch, FakeX())
        kw = {} if given is None else {"max_per_handle": given}
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X, **kw)
        assert fake.paths("tweets")[0]["query"]["max_results"] == expected, given


def test_reads_per_run_cap_skips_remaining_handles_and_keeps_what_was_read(tmp_path, monkeypatch, capsys):
    _setup_data(tmp_path, handles=("karpathy", "sama", "ylecun"), radar_x_max_reads_per_run=12)
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, fake := FakeX())
    assert len(fake.paths("tweets")) == 2  # 5 + 5 = 10，再读 5 条会超过 12
    assert rc == 1
    assert "为了控制花费，跳过了 1 个账号" in board["error"]
    assert "@ylecun" in board["error"]
    assert board["as_of"] == "2026-12-20T10:30:00+01:00"  # 已读到的照常写入
    assert {it["handle"] for it in board["items"]} == {"@karpathy", "@sama"}
    assert len(board["items"]) == 10


def test_reads_cap_smaller_than_one_handle_reads_nothing(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    fake = _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError, match="为了控制花费，跳过了 1 个账号"):
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X, max_reads_per_run=3)
    assert fake.paths("tweets") == []


def test_config_keys_reach_fetch_x_via_run_fetch(tmp_path, monkeypatch, capsys):
    _setup_data(tmp_path, radar_x_max_per_handle=8)
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, fake := FakeX())
    assert rc == 0
    assert fake.paths("tweets")[0]["query"]["max_results"] == "8"
    assert len(board["items"]) == 8


# ---- 账号不存在、没新帖 ----

def test_one_handle_not_found_others_continue(tmp_path, monkeypatch, capsys):
    _setup_data(tmp_path, handles=("karpathy", "ghost_account_x"))
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, fake := FakeX())
    assert len(fake.paths("tweets")) == 1
    assert {it["handle"] for it in board["items"]} == {"@karpathy"}
    assert board["as_of"] == "2026-12-20T10:30:00+01:00"
    assert "@ghost_account_x" in board["error"] and "不存在" in board["error"]
    assert rc == 1
    cache = json.loads((tmp_path / radar.X_USER_CACHE_FILE).read_text(encoding="utf-8"))
    assert "ghost_account_x" not in cache


def test_cached_user_gone_later_is_skipped_and_uncached(tmp_path, monkeypatch):
    _setup_data(tmp_path, handles=("karpathy", "sama"))
    _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy", "sama"], data_dir=tmp_path, now=NOW_X)
    _patch(monkeypatch, FakeX(fail={"sama": HTTP(404, _problem(404, "resource-not-found"))}))
    with pytest.raises(radar.XPartialFetch) as ei:
        radar.fetch_x(["karpathy", "sama"], data_dir=tmp_path, now=NOW_X)
    assert {it["handle"] for it in ei.value.items} == {"@karpathy"}
    assert "@sama" in str(ei.value)
    cache = json.loads((tmp_path / radar.X_USER_CACHE_FILE).read_text(encoding="utf-8"))
    assert "sama" not in cache and "karpathy" in cache


def test_all_handles_not_found_reports_nothing_fetched(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError, match="一条帖子都没抓到") as ei:
        radar.fetch_x(["ghost_account_x", "ghost_account_y"], data_dir=tmp_path, now=NOW_X)
    assert not isinstance(ei.value, radar.XPartialFetch)


def test_no_posts_in_48h_says_accounts_fine(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError) as ei:
        radar.fetch_x(["karpathy", "sama"], data_dir=tmp_path,
                      now=datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc))
    msg = str(ei.value)
    assert "48 小时内" in msg and "账号都正常" in msg and "不存在" not in msg
    assert not isinstance(ei.value, radar.XPartialFetch)


def test_partial_missing_and_rest_no_posts_message_not_contradictory(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX())
    with pytest.raises(radar.XFetchError) as ei:
        radar.fetch_x(["karpathy", "ghost_account_x"], data_dir=tmp_path,
                      now=datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc))
    msg = str(ei.value)
    assert "账号都正常" not in msg and "其余账号" in msg and "48 小时内" in msg
    assert "@ghost_account_x" in msg


def test_http_protocol_error_becomes_chinese_error(tmp_path, monkeypatch):
    import http.client

    _setup_data(tmp_path)

    def broken(req, timeout=None, **kw):
        raise http.client.IncompleteRead(b"partial")

    _patch(monkeypatch, broken)
    with pytest.raises(radar.XFetchError, match="连不上 X 接口") as ei:
        radar.fetch_x(["karpathy"], data_dir=tmp_path, now=NOW_X)
    _no_secret(str(ei.value))


def test_start_time_uses_48h_window_with_mixed_timezones(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    payload = _posts_fixture()
    payload["data"] = payload["data"][:2]
    payload["data"][0]["created_at"] = "2026-12-19T08:31:00.000Z"  # 边界内 1 分钟
    payload["data"][1]["created_at"] = "2026-12-19T08:29:00.000Z"  # 边界外 1 分钟
    payload["data"][1]["public_metrics"]["like_count"] = 99999
    fake = _patch(monkeypatch, FakeX(posts={"karpathy": payload}))
    items = radar.fetch_x(["karpathy"], data_dir=tmp_path, now=datetime(2026, 12, 21, 9, 30, tzinfo=TZ))
    assert fake.paths("tweets")[0]["query"]["start_time"] == "2026-12-19T08:30:00Z"
    assert [it["tweet_id"] for it in items] == [payload["data"][0]["id"]]


def test_naive_now_does_not_raise(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    fake = _patch(monkeypatch, FakeX())
    assert radar.fetch_x(["karpathy"], data_dir=tmp_path, now=datetime(2026, 12, 20, 10, 0))
    assert fake.paths("tweets")[0]["query"]["start_time"].endswith("Z")


def test_handles_deduplicated_case_insensitively(tmp_path, monkeypatch):
    _setup_data(tmp_path)
    fake = _patch(monkeypatch, FakeX())
    radar.fetch_x(["karpathy", "@Karpathy", "KARPATHY"], data_dir=tmp_path, now=NOW_X)
    assert len(fake.paths("tweets")) == 1


# ---- 不影响 GitHub 榜 ----

def test_x_failure_does_not_block_github_boards(tmp_path, monkeypatch, capsys):
    import tools.radar_fetch as rf

    _setup_data(tmp_path)
    _patch(monkeypatch, FakeX(fail={"users_by": HTTP(401, _problem(401, "about:blank"))}))
    fixture_html = FIXTURE_HTML.read_text(encoding="utf-8")
    rc = rf.run_fetch(board="all", data_dir=tmp_path, html_fetcher=lambda url: fixture_html,
                      repo_meta_fetcher=lambda repo: None, now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ))
    assert rc == 1
    db = radar.connect(tmp_path / "radar.db")
    daily = radar.get_board(db, "github_daily", include_all=True)
    weekly = radar.get_board(db, "github_weekly", include_all=True)
    x_hot = radar.get_board(db, "x_hot")
    db.close()
    assert daily["error"] is None and len(daily["items"]) >= 10
    assert weekly["error"] is None and len(weekly["items"]) >= 10
    assert "X token 无效" in x_hot["error"] and x_hot["items"] == []
    out = capsys.readouterr()
    _no_secret(out.out + out.err)


def test_x_hot_never_fetched_error_is_none_like_github(tmp_path):
    db = radar.connect(tmp_path / "radar.db")
    boards = {b: radar.get_board(db, b) for b in radar.BOARDS}
    db.close()
    for b, data in boards.items():
        assert data["error"] is None, b  # 合同：error 只写最近一次抓取失败的原因
        assert data["as_of"] is None and data["items"] == []


# ---- 卡 F：关注名单里的帖子默认算 AI 相关，只有 radar_x_filter_handles 里的账号再过关键词表 ----

def _api_flags(tmp_path, monkeypatch, handle, **kw) -> dict:
    """返回 {"hiking": ai_related, "ai": ai_related}：样本里不含关键词的远足帖和含 LLM 的帖子。"""
    _setup_data(tmp_path, handles=(handle,))
    _patch(monkeypatch, FakeX())
    items = radar.fetch_x([handle], data_dir=tmp_path, now=NOW_X, **kw)
    hiking = [it for it in items if "hiking" in it["desc"]]
    ai = [it for it in items if "LLM" in it["desc"]]
    assert hiking and ai
    assert radar.is_ai_related(hiking[0]["desc"]) is False
    return {"hiking": hiking[0]["ai_related"], "ai": ai[0]["ai_related"]}


def test_listed_account_non_ai_text_counts_as_ai(tmp_path, monkeypatch):
    assert _api_flags(tmp_path, monkeypatch, "karpathy")["hiking"] is True


@pytest.mark.parametrize("filt", [["thedankoe"], ["@TheDanKoe"]])
def test_filter_handle_posts_still_go_through_keywords(tmp_path, monkeypatch, filt):
    monkeypatch.setitem(KNOWN_USERS, "thedankoe", "1000000006")
    flags = _api_flags(tmp_path, monkeypatch, "thedankoe", filter_handles=filt)
    assert flags["hiking"] is False
    assert flags["ai"] is True


def test_filter_handles_from_config_reach_api_route(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(KNOWN_USERS, "thedankoe", "1000000006")
    _setup_data(tmp_path, handles=("karpathy", "thedankoe"), radar_x_filter_handles=["@TheDanKoe"])
    rc, _ = _run_x_board(tmp_path, monkeypatch, capsys, FakeX())
    db = radar.connect(tmp_path / "radar.db")
    rows = [dict(r) for r in db.execute("SELECT handle, desc, ai_related FROM items")]
    db.close()
    assert rc == 0
    hiking = {r["handle"]: r["ai_related"] for r in rows if "hiking" in r["desc"]}
    assert hiking == {"@karpathy": 1, "@thedankoe": 0}
    assert all(r["ai_related"] == 1 for r in rows if "LLM" in r["desc"])


@pytest.mark.parametrize("bad", ["thedankoe", ["the dankoe"], [None], ["a" * 16]])
def test_invalid_filter_handles_is_config_error(tmp_path, monkeypatch, capsys, bad):
    _setup_data(tmp_path, radar_x_filter_handles=bad)
    fake = FakeX()
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, fake)
    assert rc == 1 and "radar_x_filter_handles" in board["error"]
    assert fake.calls == []  # 配置错了不去调接口


def test_post_text_keeps_line_breaks_but_title_and_ai_check_use_one_line():
    payload = _posts_fixture()
    payload["data"] = payload["data"][:1]
    payload["data"][0]["text"] = "Three  picks:\n\n\n\n- one\n-   two\n  context\nengineering  "
    post, = radar.parse_x_api_posts(payload, _user_obj("karpathy"))
    assert post["desc"] == "Three picks:\n\n- one\n- two\ncontext\nengineering"
    assert post["title"] == "Three picks: - one - two context engineering" and post["ai_related"] is True


def test_api_post_drops_half_emoji_and_is_cut_to_2000_chars_after_ai_check():
    payload = _posts_fixture()
    payload["data"] = payload["data"][:1]
    payload["data"][0]["text"] = "ok \ud83d\U0001f600 " + "x" * 2500 + " LLM agent"
    post, = radar.parse_x_api_posts(payload, {**_user_obj("karpathy"), "name": "Ann\ude00"})
    assert post["desc"].startswith("ok \U0001f600 xxx") and post["author_name"] == "Ann"
    assert len(post["desc"]) == radar.X_DESC_MAX == 2000 and post["ai_related"] is True


def test_half_emoji_in_a_user_name_does_not_break_the_api_route(tmp_path, monkeypatch, capsys):
    _setup_data(tmp_path)
    monkeypatch.setitem(globals(), "_user_obj", lambda h, real=_user_obj: {**real(h), "name": "Ann\ud83d"})
    rc, board = _run_x_board(tmp_path, monkeypatch, capsys, FakeX())
    assert rc == 0 and board["items"][0]["author_name"] == "Ann"
