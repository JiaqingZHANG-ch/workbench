"""前沿雷达 X 采集器（本机 RSSHub，免费、不登录）离线测试。

RSSHub 的 HTTP 和进程都是假的（monkeypatch radar._rsshub_open / _rsshub_spawn / _kill_tree），不联网、不起进程。
"""
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from workbench import radar

ROOT = Path(__file__).resolve().parents[1]
REAL_KILL_TREE = radar._kill_tree  # 夹具会把它换成假的，这里先留住真的
FIXTURE_FEED = ROOT / "tests" / "fixtures" / "x_rsshub_feed_sample.json"
FIXTURE_HTML = ROOT / "tests" / "fixtures" / "github_trending_daily.html"
TZ = timezone(timedelta(hours=1))
NOW_X = datetime(2026, 12, 20, 10, 30, tzinfo=TZ)  # = 09:30Z；48 小时窗口从 12-18 09:30Z 起
ITEM_KEYS = {
    "id", "source", "title", "author_name", "handle", "avatar_url", "url", "one_liner", "desc",
    "tags", "lang", "metric", "spark", "rank", "rank_prev", "streak_days", "posted_at", "is_new",
    "is_read", "saved_to_topic", "queued_for_deep_dive", "has_deep_dive",
    "cover_url", "cover_kind", "cover_w", "cover_h",
}
BROKEN = "X 源今天断了（RSSHub 起不来或 X 改版了，不是没人发帖），旧数据先留着"
NO_NEW = "X 账号都正常，只是 48 小时内没人发新帖（不是账号坏了，旧数据先留着）"


def _feed(handle: str = "fixture_acct", *, likes=None, dates=None, idbase: int = 101) -> dict:
    """把样本 feed 改成某个账号的（改链接、id、点赞、时间）。"""
    feed = json.loads(FIXTURE_FEED.read_text(encoding="utf-8").replace("fixture_acct", handle))
    for i, it in enumerate(feed["items"]):
        tid = f"19900000000000{idbase + i:05d}"
        it["id"] = f"https://twitter.com/{handle}/status/{tid}"
        it["url"] = f"https://x.com/{handle}/status/{tid}"
        if likes is not None:
            it["title"] = f"[{likes[i]}]" + it["title"].split("]", 1)[1]
        if dates is not None:
            it["date_published"] = dates[i]
    return feed


class FakeProc:
    def __init__(self, pid=4242, exit_code=None):
        self.pid = pid
        self.exit_code = exit_code

    def poll(self):
        return self.exit_code


class FakeRSSHub:
    """假的 RSSHub：`state` 为 'free'（端口空着）、'rsshub'（已在跑）、'other'（别的程序占着）。

    spawn 之后：ready_after=n 表示第 n 次健康检查起就绪；None 表示一直不就绪；exit_code 表示进程马上退出。
    feeds：小写 handle -> feed dict 或要抛的异常。
    """

    def __init__(self, *, state="free", feeds=None, ready_after=1, exit_code=None):
        self.state = state
        self.feeds = feeds or {}
        self.ready_after = ready_after
        self.exit_code = exit_code
        self.spawned: list[dict] = []
        self.killed: list[FakeProc] = []
        self.urls: list[str] = []
        self._health_polls = 0

    def open(self, url, timeout):
        self.urls.append(url)
        assert url.startswith("http://127.0.0.1:1200/"), url
        path = url[len("http://127.0.0.1:1200"):]
        if self.state == "other":
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        if self.state == "free":
            if self.spawned and self.exit_code is None and self.ready_after is not None:
                self._health_polls += 1
                if self._health_polls >= self.ready_after:
                    self.state = "rsshub"
            if self.state == "free":
                raise urllib.error.URLError(ConnectionRefusedError(10061, "refused"))
        if path == "/healthz":
            return b"ok"
        assert path.startswith("/twitter/user/") and path.endswith("/showLikesCountInTitle=1?format=json"), path
        handle = path.split("/")[3].lower()
        f = self.feeds.get(handle)
        if f is None:
            raise urllib.error.HTTPError(url, 503, "Service Unavailable", None, None)
        if isinstance(f, BaseException):
            raise f
        return json.dumps(f).encode("utf-8")  # 和 JS 一样，半个 emoji 写成 \\ud83d 这种转义

    def spawn(self, cmd, *, cwd, env, log_path):
        proc = FakeProc(exit_code=self.exit_code)
        self.spawned.append({"cmd": cmd, "cwd": cwd, "env": env, "log_path": log_path, "proc": proc})
        return proc

    def kill(self, proc):
        self.killed.append(proc)
        self.state = "free"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    """默认任何联网、起进程都直接失败。"""
    def _no(*a, **kw):
        raise AssertionError("测试里不许联网或起进程")

    monkeypatch.setattr(urllib.request, "urlopen", _no)
    monkeypatch.setattr(radar, "_rsshub_open", _no)
    monkeypatch.setattr(radar, "_rsshub_spawn", _no)
    monkeypatch.setattr(radar, "_kill_tree", _no)
    monkeypatch.setattr(radar, "RSSHUB_READY_TIMEOUT", 0.3)
    monkeypatch.setattr(radar, "RSSHUB_POLL_SECONDS", 0.01)
    monkeypatch.delenv("X_BEARER_TOKEN", raising=False)


def _rsshub_dir(tmp_path: Path, *, built=True) -> Path:
    d = tmp_path / "rsshub"
    (d / ".local" / "node").mkdir(parents=True)
    (d / ".local" / "node" / "node.exe").write_bytes(b"")
    (d / ".local" / "node" / "node").write_bytes(b"")
    if built:
        (d / "dist").mkdir()
        (d / "dist" / "index.mjs").write_text("// fixture", encoding="utf-8")
    return d


def _setup(tmp_path: Path, *, handles=("fixture_acct",), rsshub_dir="auto", **extra) -> Path:
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg: dict = {} if handles is None else {"radar_x_handles": list(handles)}
    if rsshub_dir == "auto":
        cfg["radar_rsshub_dir"] = str(_rsshub_dir(tmp_path))
    elif rsshub_dir is not None:
        cfg["radar_rsshub_dir"] = str(rsshub_dir)
    cfg.update(extra)
    (data / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return data


def _install(monkeypatch, fake: FakeRSSHub) -> FakeRSSHub:
    monkeypatch.setattr(radar, "_rsshub_open", fake.open)
    monkeypatch.setattr(radar, "_rsshub_spawn", fake.spawn)
    monkeypatch.setattr(radar, "_kill_tree", fake.kill)
    return fake


def _run(data, monkeypatch, capsys, fake, now=NOW_X):
    import tools.radar_fetch as rf

    if fake is not None:
        _install(monkeypatch, fake)
    rc = rf.run_fetch(board="x_hot", data_dir=data, now=now)
    db = radar.connect(data / "radar.db")
    board = radar.get_board(db, "x_hot", include_all=True, now=now + timedelta(minutes=5))
    db.close()
    capsys.readouterr()
    return rc, board


# ---- 解析 ----

def test_feed_parses_likes_dates_and_title_only_likes():
    posts = radar.parse_rsshub_feed(_feed())
    assert [p["likes"] for p in posts] == [18000, 7000, 26000, 24000, 900]
    by_id = {p["tweet_id"]: p for p in posts}
    p1 = by_id["1990000000000000101"]
    assert p1["id"] == "x:1990000000000000101" and p1["source"] == "x"
    assert p1["handle"] == "@fixture_acct" and p1["author_name"] == "Fixture Account"
    assert p1["avatar_url"] == "https://pbs.twimg.com/profile_images/1000000001/fixture_normal.jpg"
    assert p1["url"] == "https://x.com/fixture_acct/status/1990000000000000101"
    assert p1["title"].startswith("[fixture] We just open-sourced") and len(p1["title"]) <= 80
    assert "[18000]" not in p1["title"] and "<br>" not in (p1["desc"] or "")
    assert datetime.fromisoformat(p1["posted_at"]).tzinfo is not None
    assert p1["ai_related"] and not by_id["1990000000000000102"]["ai_related"]
    p3 = by_id["1990000000000000103"]
    assert "&amp;" not in p3["title"] and "<b>" not in p3["desc"] and "context engineering" in p3["desc"]
    only = by_id["1990000000000000104"]  # 标题只有 [24000]、正文只有图片
    assert only["likes"] == 24000 and only["metric_value"] == 24000
    assert only["title"] and "[24000]" not in only["title"]


def test_title_without_trailing_space_after_likes():
    feed = _feed()
    feed["items"] = feed["items"][:1]
    feed["items"][0]["title"] = "[12345]"
    feed["items"][0]["content_html"] = ""
    (p,) = radar.parse_rsshub_feed(feed)
    assert p["likes"] == 12345 and p["title"]


# ---- 成功 ----

def test_success_sorted_by_likes_over_account_median(tmp_path, monkeypatch, capsys):
    big = _feed("bigacct", likes=[18000, 7000, 26000, 24000, 900], idbase=101)  # 中位数 18000（含老帖）
    small = _feed("smallacct", likes=[700, 100, 120, 90, 110], idbase=201)  # 中位数 110
    data = _setup(tmp_path, handles=["bigacct", "smallacct"])
    fake = FakeRSSHub(feeds={"bigacct": big, "smallacct": small})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 0 and board["error"] is None
    ids = [it["id"] for it in board["items"]]
    # 700/110=6.36 > 26000/18000=1.44 > 24000/18000=1.33 > 120/110=1.09 > 18000/18000=1.0 > ...
    assert ids[:5] == ["x:1990000000000000201", "x:1990000000000000103", "x:1990000000000000104",
                       "x:1990000000000000203", "x:1990000000000000101"]
    assert "x:1990000000000000105" not in ids and "x:1990000000000000205" not in ids  # 老帖（置顶）去掉
    assert len(ids) == 8
    for it in board["items"]:
        assert set(it) == ITEM_KEYS
        assert it["metric"]["kind"] == "likes"
    assert board["items"][0]["metric"]["value"] == 700  # metric 照合同放点赞数，排序分只决定 rank
    assert [it["rank"] for it in board["items"]] == list(range(1, 9))


def test_score_attached_and_median_zero_counts_as_one(tmp_path, monkeypatch):
    feed = _feed("zeroacct", likes=[3, 0, 0, 0, 0])
    data = _setup(tmp_path, handles=["zeroacct"])
    fake = _install(monkeypatch, FakeRSSHub(feeds={"zeroacct": feed}))
    items = radar.fetch_x_rsshub(["zeroacct"], rsshub_dir=json.loads((data / "config.json").read_text())["radar_rsshub_dir"],
                                 data_dir=data, now=NOW_X)
    assert [it["likes"] for it in items] == [3, 0, 0, 0]
    assert [it["score"] for it in items] == [3.0, 0.0, 0.0, 0.0]
    assert fake.killed


def test_reuses_running_rsshub_and_does_not_stop_it(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path)
    fake = FakeRSSHub(state="rsshub", feeds={"fixture_acct": _feed()})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 0 and len(board["items"]) == 4
    assert fake.spawned == [] and fake.killed == []


def test_own_rsshub_started_on_localhost_without_twitter_env_and_stopped(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TWITTER_AUTH_TOKEN", "FAKE-SHOULD-NOT-PASS")
    monkeypatch.setenv("twitter_cookie", "FAKE-SHOULD-NOT-PASS")
    monkeypatch.setenv("LISTEN_INADDR_ANY", "1")
    data = _setup(tmp_path)
    rdir = Path(json.loads((data / "config.json").read_text())["radar_rsshub_dir"])
    fake = FakeRSSHub(feeds={"fixture_acct": _feed()}, ready_after=3)
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 0 and len(board["items"]) == 4
    (sp,) = fake.spawned
    env = sp["env"]
    assert not any(k.upper().startswith("TWITTER_") for k in env)
    assert env["LISTEN_INADDR_ANY"] == "0" and env["PORT"] == "1200" and env["NODE_ENV"] == "production"
    assert Path(sp["cmd"][0]).parent == rdir / ".local" / "node"
    assert Path(sp["cmd"][1]) == rdir / "dist" / "index.mjs" and Path(sp["cwd"]) == rdir
    assert str(rdir / ".local" / "node") in env["PATH"].split(radar.os.pathsep)[0]
    assert fake.killed == [sp["proc"]]


def test_child_env_is_whitelist_without_secrets_socket_or_cluster(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("X_BEARER_TOKEN", "FAKE-BEARER-SHOULD-NOT-PASS")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "FAKE-KEY-SHOULD-NOT-PASS")
    monkeypatch.setenv("SOCKET", "/tmp/fake-rsshub.sock")
    monkeypatch.setenv("ENABLE_CLUSTER", "1")
    monkeypatch.setenv("SOME_RANDOM_SECRET", "FAKE-SHOULD-NOT-PASS")
    data = _setup(tmp_path)
    fake = FakeRSSHub(feeds={"fixture_acct": _feed()})
    rc, _ = _run(data, monkeypatch, capsys, fake)
    assert rc == 0
    env = fake.spawned[0]["env"]
    upper = {k.upper() for k in env}
    for k in ("X_BEARER_TOKEN", "ANTHROPIC_API_KEY", "SOCKET", "SOME_RANDOM_SECRET"):
        assert k not in upper, k
    assert not any("SHOULD-NOT-PASS" in v for v in env.values())
    assert env["ENABLE_CLUSTER"] == "0" and env["LISTEN_INADDR_ANY"] == "0"
    assert env["PORT"] == "1200" and env["NODE_ENV"] == "production" and env["PATH"]
    for k in ("SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "HOME", "APPDATA", "LOCALAPPDATA"):
        if radar.os.environ.get(k):
            assert env[k] == radar.os.environ[k], k


@pytest.mark.skipif(radar.os.name != "nt", reason="taskkill 只在 Windows 上用")
@pytest.mark.parametrize("err", [OSError("taskkill missing"), "timeout"])
def test_kill_tree_falls_back_to_proc_kill_when_taskkill_fails(monkeypatch, err):
    import subprocess

    calls = {}

    def fake_run(cmd, **kw):
        calls["timeout"] = kw.get("timeout")
        if err == "timeout":
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout") or 0)
        raise err

    class Proc:
        pid = 4242
        killed = 0

        def wait(self, timeout=None):
            if not self.killed:
                raise subprocess.TimeoutExpired("node", timeout)
            return 1

        def kill(self):
            self.killed += 1

    monkeypatch.setattr(radar.subprocess, "run", fake_run)
    proc = Proc()
    REAL_KILL_TREE(proc)
    assert proc.killed >= 1 and calls["timeout"]


def test_own_rsshub_stopped_even_when_every_handle_fails(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, handles=["a1", "b2"])
    fake = FakeRSSHub(feeds={})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and board["error"].startswith(BROKEN)
    assert len(fake.spawned) == 1 and fake.killed == [fake.spawned[0]["proc"]]


def test_own_rsshub_stopped_on_unexpected_error(tmp_path, monkeypatch):
    data = _setup(tmp_path)
    fake = _install(monkeypatch, FakeRSSHub(feeds={"fixture_acct": _feed()}))
    monkeypatch.setattr(radar, "parse_rsshub_feed", lambda feed: 1 / 0)
    rdir = json.loads((data / "config.json").read_text())["radar_rsshub_dir"]
    with pytest.raises(Exception):
        radar.fetch_x_rsshub(["fixture_acct"], rsshub_dir=rdir, data_dir=data, now=NOW_X)
    assert fake.killed == [fake.spawned[0]["proc"]]


# ---- 起不来 ----

@pytest.mark.parametrize("kind, fake_kw, words", [
    ("exits", {"exit_code": 1}, "进程退出了"),
    ("timeout", {"ready_after": None}, "启动超时"),
    ("port_taken", {"state": "other"}, "端口 1200 被别的程序占着"),
])
def test_rsshub_cannot_start_keeps_old_data(tmp_path, monkeypatch, capsys, kind, fake_kw, words):
    data = _setup(tmp_path)
    rc, board = _run(data, monkeypatch, capsys, FakeRSSHub(feeds={"fixture_acct": _feed()}))
    assert rc == 0 and len(board["items"]) == 4
    old_ids = [it["id"] for it in board["items"]]
    fake = FakeRSSHub(feeds={"fixture_acct": _feed()}, **fake_kw)
    rc, board = _run(data, monkeypatch, capsys, fake, now=NOW_X + timedelta(days=1))
    assert rc == 1
    assert board["error"].startswith(BROKEN) and words in board["error"], board["error"]
    assert [it["id"] for it in board["items"]] == old_ids  # 不覆盖上次的 x_hot
    if kind == "port_taken":
        assert fake.spawned == [] and fake.killed == []  # 别人的程序不碰
    else:
        assert fake.killed == [fake.spawned[0]["proc"]]


def test_start_errors_are_all_different(tmp_path, monkeypatch, capsys):
    msgs = []
    for i, kw in enumerate([{"exit_code": 1}, {"ready_after": None}, {"state": "other"}]):
        data = _setup(tmp_path / str(i))
        _, board = _run(data, monkeypatch, capsys, FakeRSSHub(**kw))
        msgs.append(board["error"])
    assert len(set(msgs)) == 3, msgs


def test_no_rsshub_dir_configured(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, rsshub_dir=None)
    fake = FakeRSSHub()
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and board["error"] == "没配置 radar_rsshub_dir"
    assert fake.spawned == [] and fake.urls == []


def test_rsshub_dir_not_built(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, rsshub_dir=_rsshub_dir(tmp_path, built=False))
    fake = FakeRSSHub()
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and "dist/index.mjs" in board["error"] and "radar_rsshub_dir" in board["error"]
    assert fake.spawned == []


def test_no_handles_with_rsshub_source(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, handles=None)
    fake = FakeRSSHub()
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and board["error"] == "没配置 radar_x_handles"
    assert fake.spawned == [] and fake.urls == []


def test_invalid_source_value(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, radar_x_source="nitter")
    rc, board = _run(data, monkeypatch, capsys, FakeRSSHub())
    assert rc == 1 and "radar_x_source" in board["error"]


# ---- 部分失败、全部失败、没新帖 ----

def test_one_handle_fails_others_continue(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, handles=["goodacct", "badacct", "slowacct"])
    fake = FakeRSSHub(feeds={"goodacct": _feed("goodacct"), "slowacct": TimeoutError("timed out")})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1  # 部分成功：读到的照写，同时记一条报错提醒
    assert len(board["items"]) == 4 and all(it["handle"] == "@goodacct" for it in board["items"])
    assert "@badacct" in board["error"] and "@slowacct" in board["error"]
    assert "@goodacct" not in board["error"] and not board["error"].startswith(BROKEN)


def test_partial_failure_and_rest_no_posts_message_not_contradictory(tmp_path, monkeypatch, capsys):
    old = ["2026-12-01T00:00:00.000Z"] * 5
    data = _setup(tmp_path, handles=["a1", "badacct"])
    fake = FakeRSSHub(feeds={"a1": _feed("a1", dates=old)})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and board["items"] == []
    assert "账号都正常" not in board["error"] and not board["error"].startswith(BROKEN)
    assert "其余账号" in board["error"] and "48 小时内" in board["error"] and "@badacct" in board["error"]


def test_all_handles_fail_keeps_old_data(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, handles=["fixture_acct", "other_acct"])
    rc, board = _run(data, monkeypatch, capsys, FakeRSSHub(feeds={"fixture_acct": _feed()}))
    assert rc == 1 and len(board["items"]) == 4  # 第一次 other_acct 失败，部分成功
    old_ids = [it["id"] for it in board["items"]]
    broken_feed = {"version": "https://jsonfeed.org/version/1.1", "items": [{"title": "no likes", "url": "x"}]}
    fake = FakeRSSHub(feeds={"fixture_acct": broken_feed})
    rc, board = _run(data, monkeypatch, capsys, fake, now=NOW_X + timedelta(days=1))
    assert rc == 1 and board["error"].startswith(BROKEN)
    assert [it["id"] for it in board["items"]] == old_ids


def test_only_old_posts_says_nobody_posted_in_48h(tmp_path, monkeypatch, capsys):
    old = ["2026-12-01T00:00:00.000Z"] * 4 + ["2020-07-10T00:00:00.000Z"]
    data = _setup(tmp_path, handles=["a1", "b2"])
    fake = FakeRSSHub(feeds={"a1": _feed("a1", dates=old), "b2": _feed("b2", dates=old, idbase=201)})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and board["error"] == NO_NEW and board["items"] == []


def test_48h_window_with_mixed_timezones_and_naive_now(tmp_path, monkeypatch):
    dates = ["2026-12-18T09:31:00+00:00", "2026-12-18T10:29:00+01:00",  # 窗口内 / 窗口外（= 09:29Z）
             "2026-12-20T09:00:00.000Z", "not-a-date", "2026-12-19T00:00:00"]  # 最后两条没时区，去掉
    data = _setup(tmp_path)
    rdir = json.loads((data / "config.json").read_text())["radar_rsshub_dir"]
    _install(monkeypatch, FakeRSSHub(state="rsshub", feeds={"fixture_acct": _feed(dates=dates)}))
    items = radar.fetch_x_rsshub(["fixture_acct"], rsshub_dir=rdir, data_dir=data, now=NOW_X)
    assert sorted(it["tweet_id"][-3:] for it in items) == ["101", "103"]
    naive = radar.fetch_x_rsshub(["fixture_acct"], rsshub_dir=rdir, data_dir=data, now=datetime(2026, 12, 20, 10, 30))
    assert naive  # naive now 当本机时区，不抛错


def test_handles_validated_and_deduplicated(tmp_path, monkeypatch):
    data = _setup(tmp_path)
    rdir = json.loads((data / "config.json").read_text())["radar_rsshub_dir"]
    fake = _install(monkeypatch, FakeRSSHub(state="rsshub", feeds={"fixture_acct": _feed()}))
    radar.fetch_x_rsshub(["fixture_acct", "@Fixture_Acct"], rsshub_dir=rdir, data_dir=data, now=NOW_X)
    assert sum("/twitter/user/" in u for u in fake.urls) == 1
    with pytest.raises(radar.XFetchError, match="非法账号名"):
        radar.fetch_x_rsshub(["../etc"], rsshub_dir=rdir, data_dir=data, now=NOW_X)


# ---- 开关、和 GitHub 榜隔离 ----

def test_source_api_uses_card_c_code(tmp_path, monkeypatch, capsys):
    import tools.radar_fetch as rf

    data = _setup(tmp_path, radar_x_source="api")
    called = {}

    def fake_api(handles, **kw):
        called["handles"] = handles
        called["kw"] = kw
        raise radar.XFetchError("没配置 X token（环境变量 X_BEARER_TOKEN 或 data/x_api.env）")

    monkeypatch.setattr(radar, "fetch_x", fake_api)
    fake = _install(monkeypatch, FakeRSSHub())
    rc = rf.run_fetch(board="x_hot", data_dir=data, now=NOW_X)
    assert rc == 1 and called["handles"] == ["fixture_acct"]
    assert "rsshub_dir" not in called["kw"]
    assert fake.urls == [] and fake.spawned == []


def test_default_source_is_rsshub(tmp_path):
    import tools.radar_fetch as rf

    data = _setup(tmp_path)
    assert rf.load_x_config(data)["source"] == "rsshub"


def test_rsshub_failure_does_not_block_github_boards(tmp_path, monkeypatch, capsys):
    import tools.radar_fetch as rf

    data = _setup(tmp_path)
    _install(monkeypatch, FakeRSSHub(exit_code=1))
    fixture_html = FIXTURE_HTML.read_text(encoding="utf-8")
    rc = rf.run_fetch(board="all", data_dir=data, html_fetcher=lambda url: fixture_html,
                      repo_meta_fetcher=lambda repo: None, now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ))
    assert rc == 1
    db = radar.connect(data / "radar.db")
    daily = radar.get_board(db, "github_daily", include_all=True)
    weekly = radar.get_board(db, "github_weekly", include_all=True)
    x_hot = radar.get_board(db, "x_hot")
    db.close()
    assert daily["error"] is None and len(daily["items"]) >= 10
    assert weekly["error"] is None and len(weekly["items"]) >= 10
    assert x_hot["error"].startswith(BROKEN) and x_hot["items"] == []


# ---- 卡 F：关注名单里的帖子默认算 AI 相关，只有 radar_x_filter_handles 里的账号再过关键词表 ----

HIKING_ID = "1990000000000000102"  # 样本里不含任何 AI 关键词的那条
AGENT_ID = "1990000000000000101"  # 含 agent


def _rsshub_by_id(tmp_path, monkeypatch, handle, **kw) -> dict:
    _install(monkeypatch, FakeRSSHub(feeds={handle.lower(): _feed(handle)}))
    items = radar.fetch_x_rsshub([handle], rsshub_dir=_rsshub_dir(tmp_path), data_dir=tmp_path, now=NOW_X, **kw)
    return {it["tweet_id"]: it for it in items}


def test_listed_account_non_ai_text_counts_as_ai(tmp_path, monkeypatch):
    by_id = _rsshub_by_id(tmp_path, monkeypatch, "gdb")
    assert radar.is_ai_related(by_id[HIKING_ID]["desc"]) is False
    assert by_id[HIKING_ID]["ai_related"] is True


@pytest.mark.parametrize("filt", [["thedankoe"], ["@TheDanKoe"]])
def test_filter_handle_posts_still_go_through_keywords(tmp_path, monkeypatch, filt):
    by_id = _rsshub_by_id(tmp_path, monkeypatch, "thedankoe", filter_handles=filt)
    assert by_id[HIKING_ID]["ai_related"] is False
    assert by_id[AGENT_ID]["ai_related"] is True


def test_filter_handles_from_config_reach_rsshub_route(tmp_path, monkeypatch, capsys):
    data = _setup(tmp_path, handles=["gdb", "thedankoe"], radar_x_filter_handles=["@TheDanKoe"])
    fake = FakeRSSHub(feeds={"gdb": _feed("gdb", idbase=101), "thedankoe": _feed("thedankoe", idbase=201)})
    rc, _ = _run(data, monkeypatch, capsys, fake)
    db = radar.connect(data / "radar.db")
    flags = {r["id"]: r["ai_related"] for r in db.execute("SELECT id, ai_related FROM items")}
    db.close()
    assert rc == 0
    assert flags["x:1990000000000000102"] == 1  # gdb 不在 filter 列表：不含关键词也算
    assert flags["x:1990000000000000202"] == 0  # thedankoe 在 filter 列表：不含关键词不算
    assert flags["x:1990000000000000201"] == 1


@pytest.mark.parametrize("bad", ["thedankoe", {"a": 1}, ["the dankoe"], [123], ["a" * 16], [""]])
def test_invalid_filter_handles_is_config_error(tmp_path, monkeypatch, capsys, bad):
    data = _setup(tmp_path, radar_x_filter_handles=bad)
    fake = FakeRSSHub(feeds={"fixture_acct": _feed()})
    rc, board = _run(data, monkeypatch, capsys, fake)
    assert rc == 1 and "radar_x_filter_handles" in board["error"]
    assert fake.urls == []  # 配置错了不去抓


def test_feed_text_keeps_line_breaks_but_title_and_ai_check_use_one_line():
    feed = _feed()
    feed["items"] = feed["items"][:1]
    feed["items"][0]["content_html"] = (
        "Three  <b>picks</b>:<br><br/><br>\n<br><ul><li>one</li><li>two &amp; a\nhalf</li></ul>"
        "<p>context</p><div>engineering</div>")
    post, = radar.parse_rsshub_feed(feed)
    assert post["desc"] == "Three picks :\n\none\ntwo & a half\ncontext\nengineering"
    assert post["title"] == "Three picks : one two & a half context engineering" and post["ai_related"] is True


@pytest.mark.parametrize("html_text, want", [
    ('cost < 100 lines of agent<br>第二段<br>第三段<br><img src="https://pbs.twimg.com/media/A.jpg">',
     "cost < 100 lines of agent\n第二段\n第三段"),
    ("a < 40B-parameter model, I <3 it, 5 <= 6 <br>x <y and more<br>z > w", "a < 40B-parameter model, I <3 it, 5 <= 6\nx <y and more\nz > w"),
    ("&lt;datasette-lite&gt; is <b>out</b>", "<datasette-lite> is out"),
], ids=["less-than", "not-tags", "escaped"])
def test_bare_less_than_does_not_swallow_the_rest(html_text, want):
    feed = _feed()
    feed["items"] = feed["items"][:1]
    feed["items"][0]["content_html"] = html_text
    post, = radar.parse_rsshub_feed(feed)
    assert post["desc"] == want and post["title"] == " ".join(want.split())


def test_half_emoji_in_a_post_does_not_break_the_x_board(tmp_path, monkeypatch, capsys):
    feed = _feed()
    first = feed["items"][0]
    first["content_html"] = "LLM agent \ud83d news \U0001f600"
    first["authors"] = [{"name": "Ann \ude00", "avatar": "https://pbs.twimg.com/a\ud83d.jpg"}]
    rc, board = _run(_setup(tmp_path), monkeypatch, capsys, FakeRSSHub(feeds={"fixture_acct": feed}))
    assert rc == 0 and board["error"] is None
    first["content_html"], first["title"] = "", "[7] only \ud83d title"
    post = radar.parse_rsshub_feed(feed)[0]
    assert post["desc"] == "only title" and post["author_name"] == "Ann " and post["avatar_url"] == "https://pbs.twimg.com/a.jpg"
