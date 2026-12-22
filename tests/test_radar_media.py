"""雷达卡 H：封面图和头像下载到本地、按顺序取图、接口只读本地、过期清理。全部假数据，不联网。"""
import base64
import io
import json
import os
import socket
import ssl
import struct
import threading
import time
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from workbench import api, config, extras, health, radar, radar_media

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_HTML = ROOT / "tests" / "fixtures" / "github_trending_daily.html"
FIXTURE_FEED = ROOT / "tests" / "fixtures" / "x_rsshub_feed_sample.json"
TZ = timezone(timedelta(hours=1))
DAY = "2026-12-20"


def png(w: int = 800, h: int = 400, pad: int = 0) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x02\x00\x00\x00" + b"\x00" * (4 + pad)


def jpg(w: int = 640, h: int = 480) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def gif(w: int = 320, h: int = 200) -> bytes:
    return b"GIF89a" + struct.pack("<HH", w, h) + b"\x00" * 7


def webp(w: int = 500, h: int = 300) -> bytes:
    body = b"WEBP" + b"VP8X" + struct.pack("<I", 10) + b"\x00" * 4 + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    return b"RIFF" + struct.pack("<I", len(body)) + body


class FakeNet:
    """假外网：url -> bytes 或异常；没登记的地址当 404。记下访问顺序。"""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str, **kw) -> bytes:
        self.calls.append(url)
        got = self.routes.get(url)
        if got is None:
            raise radar_media.MediaError("HTTP 404")
        if isinstance(got, BaseException):
            raise got
        return got


def readme_api(md: str, branch: str = "main", repo: str = "acme/agent") -> bytes:
    return json.dumps({
        "content": base64.b64encode(md.encode()).decode(),
        "download_url": f"https://raw.githubusercontent.com/{repo}/{branch}/README.md",
    }).encode()


def gh_raw(repo: str = "acme/agent") -> dict:
    return {"id": f"gh:{repo}", "source": "github", "title": repo, "owner_repo": repo, "author_name": None,
            "handle": None, "avatar_url": None, "url": f"https://github.com/{repo}", "desc": "AI agent",
            "lang": "Python", "ai_related": True, "posted_at": None, "metric_value": 10, "metric_total": 100}


API_README = "https://api.github.com/repos/acme/agent/readme"
REPO_PAGE = "https://github.com/acme/agent"
AVATAR = "https://github.com/acme.png?size=200"


def _db_with(tmp_path, items, board="github_daily", day=DAY):
    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, board, day, items, started_at=f"{day}T08:30:00+01:00")
    return db


def _row(db, item_id):
    return db.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()


# ---- 1. README 取图：跳过徽章和 SVG，相对路径按默认分支拼 raw ----

def test_readme_skips_badges_and_svg_and_resolves_relative_by_branch():
    md = """
[![CI](https://img.shields.io/badge/ci-passing-green)](x)
![cov](https://codecov.io/gh/acme/agent/branch/main/graph/badge.png)
![b](https://badgen.net/npm/v/x) ![t](https://travis-ci.org/acme/agent.png)
![p](https://example.com/assets/badge/ok.png)
![logo](docs/logo.svg)
<img src="./docs/shot.png" width="600">
![abs](/assets/demo.gif "demo")
![blob](https://github.com/acme/agent/blob/dev/x.png)
![http](http://example.com/plain.png)
"""
    urls = radar_media.readme_image_urls(md, "https://raw.githubusercontent.com/acme/agent/dev/README.md")
    assert urls == [
        "https://raw.githubusercontent.com/acme/agent/dev/docs/shot.png",
        "https://raw.githubusercontent.com/acme/agent/dev/assets/demo.gif",
        "https://github.com/acme/agent/raw/dev/x.png",
    ]


RAW = "https://raw.githubusercontent.com/acme/agent/main/"


@pytest.mark.parametrize("md", [
    "## \u2764\ufe0f Sponsors\n![a](ad.png)\n### Gold\n![b](gold.png)\n## Demo\n![ok](ok.png)",
    "### Our Backers\n![a](ad.png)\n# Demo\n![ok](ok.png)",
    "## 赞助支持\n<img src='ad.png'>\n<h2 align='center'>界面</h2>\n![ok](ok.png)",
    "<h2 align='center'>Sponsors</h2>\n![a](ad.png)\n\nDemo\n----\n![ok](ok.png)",
    "## Sponsors\n```bash\n# install\n```\n![a](ad.png)\n## Demo\n![ok](ok.png)",
    "![a](docs/Sponsors/ad.png)\n![ok](ok.png)",
    "<a href='https://ad.example' rel='noopener sponsored'>\n  <img src='ad.png'>\n</a>\n![ok](ok.png)",
    '<a href="https://ad.example/?a=1&amp;utm_medium=sponsorship"><img src="ad.png"></a> <img src="ok.png">',
    "[![a](ad.png)](https://ad.example/?utm_medium=sponsorship&x=1)\n![ok](ok.png)",
], ids=["section", "backers", "chinese", "html-and-setext", "code-comment-inside", "path", "rel", "utm-html", "utm-md"])
def test_readme_skips_sponsor_images(md):
    assert radar_media.readme_image_urls(md, RAW + "README.md") == [RAW + "ok.png"]


@pytest.mark.parametrize("md", [
    "[![hero](ok.png)](https://agent.example/?utm_source=github&utm_medium=readme)",  # 头图链到项目自己的官网
    '<a href="https://agent.example"><img src="ok.png"></a>',
    "# Agent [![Sponsor](https://img.shields.io/badge/s-x)](https://github.com/sponsors/acme)\n![ok](ok.png)",
    "- [Sponsors](#sponsors)\n\n```bash\n# sponsor setup\n```\n<!--\n## Sponsors\n-->\n![ok](ok.png)",
    "<a rel='sponsored' href='https://ad.example'>ad</a>\n![ok](ok.png)",
], ids=["own-site-md", "own-site-html", "badge-in-title", "not-headings", "text-ad-before"])
def test_readme_keeps_images_that_only_look_sponsored(md):
    assert radar_media.readme_image_urls(md, RAW + "README.md") == [RAW + "ok.png"]


def test_huge_heading_in_a_hostile_readme_is_fast():
    start = time.monotonic()
    radar_media._sponsor_spans("# " + "![" * 100_000, "agent")
    assert time.monotonic() - start < 1


def test_repo_named_sponsor_something_keeps_its_images():
    base = "https://raw.githubusercontent.com/acme/SponsorTool/main/"
    md = "# SponsorTool\n![ok](ok.png)\n![abs](https://github.com/acme/SponsorTool/blob/main/b.png)\n## Sponsors\n![a](ad.png)"
    assert radar_media.readme_image_urls(md, base + "README.md") == [
        base + "ok.png", "https://github.com/acme/SponsorTool/raw/main/b.png"]


def test_social_preview_ignores_auto_generated_card():
    custom = '<head><meta property="og:image" content="https://repository-images.githubusercontent.com/1/abc" /></head>'
    auto = '<meta content="https://opengraph.githubassets.com/abc/acme/agent" property="og:image">'
    assert radar_media.og_image(custom) == "https://repository-images.githubusercontent.com/1/abc"
    assert radar_media.og_image(auto) is None
    assert radar_media.og_image("<html></html>") is None


# ---- 2. 按魔数认类型，不信后缀；不收 SVG ----

@pytest.mark.parametrize("data,ext,w,h", [
    (png(800, 400), "png", 800, 400), (jpg(640, 480), "jpg", 640, 480),
    (gif(320, 200), "gif", 320, 200), (webp(500, 300), "webp", 500, 300),
])
def test_sniff_reads_type_and_size_from_magic(data, ext, w, h):
    assert radar_media.sniff(data) == (ext, w, h)


@pytest.mark.parametrize("data", [
    b"<svg xmlns='http://www.w3.org/2000/svg' width='900' height='400'></svg>",
    b"<?xml version='1.0'?><svg/>",
    b"<html><body>not an image</body></html>",
    b"MZ\x90\x00 executable pretending to be png",
    b"",
    b"\x89PNG\r\n\x1a\n",  # 只有头，读不出尺寸
])
def test_sniff_rejects_disguised_files(data):
    with pytest.raises(radar_media.MediaError):
        radar_media.sniff(data)


def test_store_names_by_content_hash_and_rejects_disguise(tmp_path):
    m = radar_media.store(png(), tmp_path)
    assert radar_media.NAME_RE.fullmatch(m["name"]) and m["name"].endswith(".png")
    assert (tmp_path / m["name"]).read_bytes() == png()
    assert radar_media.store(png(), tmp_path)["name"] == m["name"]
    with pytest.raises(radar_media.MediaError):
        radar_media.store(b"<svg></svg>", tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == [m["name"]]


# ---- 3. 3MB 上限 ----

class FakeResp:
    def __init__(self, body: bytes, length: str | None = None):
        self._f = io.BytesIO(body)
        self.headers = {} if length is None else {"Content-Length": length}

    def read(self, n=-1):
        return self._f.read(n)

    read1 = read


def test_over_3mb_rejected_by_header_stream_and_store(tmp_path):
    big = png(pad=radar_media.MAX_BYTES)
    with pytest.raises(radar_media.MediaError):
        radar_media.read_capped(FakeResp(b"x", length=str(radar_media.MAX_BYTES + 1)), radar_media.MAX_BYTES, 1e18)
    with pytest.raises(radar_media.MediaError):
        radar_media.read_capped(FakeResp(big), radar_media.MAX_BYTES, 1e18)
    assert radar_media.read_capped(FakeResp(png()), radar_media.MAX_BYTES, 1e18) == png()
    with pytest.raises(radar_media.MediaError):
        radar_media.store(big, tmp_path)


def test_read_capped_gives_up_after_deadline():
    with pytest.raises(radar_media.MediaError):
        radar_media.read_capped(FakeResp(png()), radar_media.MAX_BYTES, 0)


def test_https_only_and_at_most_3_redirects():
    with pytest.raises(radar_media.MediaError):
        radar_media.http_get("http://example.com/a.png")
    # 跳转次数、跳到 http、跳到内网：见下面「7. 下载层」本地假服务用例


# ---- 4. 按顺序取，取到即止；单张失败取下一张；抓榜不失败 ----

def test_github_chain_skips_failed_big_small_images_then_uses_readme(tmp_path):
    md = "![a](a.png) ![b](b.png) ![c](c.png) ![d](d.jpg)"
    base = "https://raw.githubusercontent.com/acme/agent/main/"
    net = FakeNet({
        API_README: readme_api(md),
        base + "a.png": TimeoutError("timed out"),
        base + "b.png": png(pad=radar_media.MAX_BYTES),  # 超 3MB
        base + "c.png": png(120, 40),  # 太窄，当 logo
        base + "d.jpg": jpg(1200, 600),
        AVATAR: png(200, 200),
    })
    db = _db_with(tmp_path, [gh_raw()])
    errors = radar_media.attach(db, [gh_raw()], tmp_path / "radar_media", day=DAY, get=net)
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "readme" and (row["cover_w"], row["cover_h"]) == (1200, 600)
    assert row["cover_file"].endswith(".jpg") and (tmp_path / "radar_media" / row["cover_file"]).is_file()
    assert row["avatar_file"].endswith(".png")
    assert REPO_PAGE not in net.calls  # 取到即止，不再看社交预览图
    assert any("a.png" in e or "超时" in e or "Timeout" in e for e in errors)
    db.close()


def test_github_chain_falls_back_social_then_avatar_then_none(tmp_path):
    page = '<meta property="og:image" content="https://repository-images.githubusercontent.com/9/x">'
    social = "https://repository-images.githubusercontent.com/9/x"
    db = _db_with(tmp_path, [gh_raw()])
    media = tmp_path / "radar_media"

    radar_media.attach(db, [gh_raw()], media, day=DAY, get=FakeNet({REPO_PAGE: page.encode(), social: webp(1280, 640), AVATAR: png(200, 200)}))
    assert _row(db, "gh:acme/agent")["cover_kind"] == "social"

    db.execute("UPDATE items SET cover_file=NULL, cover_kind=NULL, avatar_file=NULL")
    radar_media.attach(db, [gh_raw()], media, day=DAY, get=FakeNet({AVATAR: png(200, 200)}))
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "avatar" and row["cover_file"] == row["avatar_file"]

    db.execute("UPDATE items SET cover_file=NULL, cover_kind=NULL, avatar_file=NULL")
    errors = radar_media.attach(db, [gh_raw()], media, day=DAY, get=FakeNet({}))
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "none" and row["cover_file"] is None and row["avatar_file"] is None
    assert errors
    db.close()


def test_x_chain_tweet_media_then_avatar(tmp_path):
    posts = radar.parse_rsshub_feed(json.loads(FIXTURE_FEED.read_text(encoding="utf-8")))
    by_id = {p["id"]: p for p in posts}
    with_pic, no_pic = by_id["x:1990000000000000104"], by_id["x:1990000000000000101"]
    assert with_pic["media_url"] == "https://pbs.twimg.com/media/fixture.jpg"
    assert no_pic["media_url"] is None
    avatar_big = "https://pbs.twimg.com/profile_images/1000000001/fixture_400x400.jpg"
    net = FakeNet({"https://pbs.twimg.com/media/fixture.jpg": jpg(1200, 675), avatar_big: jpg(400, 400)})
    db = _db_with(tmp_path, [with_pic, no_pic], board="x_hot")
    radar_media.attach(db, [with_pic, no_pic], tmp_path / "radar_media", day=DAY, get=net)
    assert _row(db, with_pic["id"])["cover_kind"] == "tweet_media"
    assert _row(db, no_pic["id"])["cover_kind"] == "avatar"
    assert net.calls.count(avatar_big) == 1  # 同一个作者头像这一轮只下一次
    db.close()


def test_x_media_url_prefers_tweet_photo_over_avatar_img():
    feed = json.loads(FIXTURE_FEED.read_text(encoding="utf-8"))
    feed["items"] = feed["items"][:1]
    feed["items"][0]["content_html"] = (
        "<img width='48' src='https://pbs.twimg.com/profile_images/1/a_normal.jpg'>text"
        "<img src=\"https://pbs.twimg.com/media/Abc?format=jpg&amp;name=orig\"><img src='https://pbs.twimg.com/media/Second.jpg'>"
    )
    (p,) = radar.parse_rsshub_feed(feed)
    assert p["media_url"] == "https://pbs.twimg.com/media/Abc?format=jpg&name=orig"


def test_x_video_post_uses_poster_not_first_frame_img():
    feed = json.loads(FIXTURE_FEED.read_text(encoding="utf-8"))
    feed["items"] = feed["items"][:1]
    # RSSHub 对视频帖输出 <video poster=...>；视频帖优先用缩略图
    feed["items"][0]["content_html"] = (
        "<img src='https://pbs.twimg.com/media/Frame.jpg'>"
        "<video width=\"1280\" height=\"720\" src='https://video.twimg.com/a.mp4' controls='controls' "
        "poster='https://pbs.twimg.com/ext_tw_video_thumb/1/pu/img/Thumb.jpg'></video>"
    )
    (p,) = radar.parse_rsshub_feed(feed)
    assert p["media_url"] == "https://pbs.twimg.com/ext_tw_video_thumb/1/pu/img/Thumb.jpg"


def test_run_fetch_succeeds_when_every_image_download_fails(tmp_path):
    import tools.radar_fetch as rf

    def boom(url, **kw):
        raise TimeoutError("timed out")

    rc = rf.run_fetch(board="github_daily", data_dir=tmp_path, html_fetcher=lambda url: FIXTURE_HTML.read_text(encoding="utf-8"),
                      repo_meta_fetcher=lambda repo: None, media_getter=boom, now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ))
    assert rc == 0
    db = radar.connect(tmp_path / "radar.db")
    board = radar.get_board(db, "github_daily", include_all=True, now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))
    db.close()
    assert board["error"] is None and len(board["items"]) >= 10
    assert {it["cover_kind"] for it in board["items"]} == {"none"}
    assert all(it["avatar_url"] is None and it["cover_url"] is None for it in board["items"])


def test_reuses_existing_files_instead_of_downloading_again(tmp_path):
    db = _db_with(tmp_path, [gh_raw()])
    media = tmp_path / "radar_media"
    radar_media.attach(db, [gh_raw()], media, day=DAY, get=FakeNet({AVATAR: png(200, 200)}))
    net = FakeNet({})
    radar_media.attach(db, [gh_raw()], media, day="2026-12-21", get=net)
    assert net.calls == []
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "avatar" and row["media_at"] == "2026-12-21"
    db.close()


# ---- 5. 接口：字段齐全、只读本地、拒绝路径穿越 ----

def _client(tmp_path, monkeypatch):
    (tmp_path / "courses").mkdir(exist_ok=True)
    sched = tmp_path / "s.json"
    sched.write_text('{"days": {}, "updated": "2026-12-20T00:00:00"}', encoding="utf-8")
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({"schedule_json": str(sched), "courses_dir": str(tmp_path / "courses"),
                                    "db_path": str(tmp_path / "wb.db"), "vault_name": "TestVault"}), encoding="utf-8")
    cfg = config.load_config(cfg_path)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    monkeypatch.setattr(health, "CONFIG", cfg_path)
    monkeypatch.setattr(extras, "local", None)
    return TestClient(api.app)


def test_board_items_carry_local_cover_and_avatar_fields(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    x = {**gh_raw("acme/other"), "id": "x:1", "source": "x", "url": "https://x.com/a/status/1",
         "avatar_url": "https://pbs.twimg.com/profile_images/1/a_normal.jpg"}
    db = _db_with(tmp_path, [gh_raw()])
    radar.save_board_snapshot(db, "x_hot", DAY, [x], started_at=f"{DAY}T08:30:00+01:00")
    radar_media.attach(db, [gh_raw()], tmp_path / "radar_media", day=DAY,
                       get=FakeNet({API_README: readme_api("![s](s.png)"),
                                    "https://raw.githubusercontent.com/acme/agent/main/s.png": png(900, 500),
                                    AVATAR: gif(200, 200)}))
    db.close()

    gh = client.get("/api/radar?board=github_daily").json()["items"][0]
    assert gh["cover_kind"] == "readme" and (gh["cover_w"], gh["cover_h"]) == (900, 500)
    assert gh["cover_url"].startswith("/api/radar/media/") and gh["cover_url"].endswith(".png")
    assert gh["avatar_url"].startswith("/api/radar/media/") and gh["avatar_url"].endswith(".gif")
    xi = client.get("/api/radar?board=x_hot").json()["items"][0]
    # 没下载过的外链头像不再给前端
    assert (xi["avatar_url"], xi["cover_url"], xi["cover_kind"], xi["cover_w"], xi["cover_h"]) == (None, None, "none", None, None)
    detail = client.get("/api/radar/items/gh:acme/agent").json()
    assert {"cover_url", "cover_kind", "cover_w", "cover_h"} <= set(detail)

    r = client.get(gh["cover_url"])
    assert r.status_code == 200 and r.content == png(900, 500)
    assert r.headers["content-type"] == "image/png" and r.headers["x-content-type-options"] == "nosniff"
    assert client.get(gh["avatar_url"]).headers["content-type"] == "image/gif"


def test_media_route_rejects_traversal_and_bad_names(tmp_path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    (tmp_path / "secret.png").write_bytes(png())
    (tmp_path / "radar_media").mkdir()
    (tmp_path / "radar_media" / "ABC.png").write_bytes(png())
    (tmp_path / "radar_media" / "abc.svg").write_bytes(b"<svg/>")
    for bad in ("..%2Fsecret.png", "%2e%2e%2fsecret.png", "..%5Csecret.png", "ABC.png", "abc.svg",
                "abc.png.exe", "abc", ".png", "abc.PNG", "abc%00.png", "radar.db"):
        r = client.get(f"/api/radar/media/{bad}")
        assert r.status_code == 404, (bad, r.status_code)
    assert client.get("/api/radar/media/../secret.png").status_code == 404
    assert client.get("/api/radar/media/" + "a" * 64 + ".png").status_code == 404  # 名字合规但没有这个文件


# ---- 6. 清理：只删过期且不在任何榜最新快照上的、由数据库指向的文件 ----

def test_cleanup_only_removes_expired_off_board_referenced_files(tmp_path):
    media = tmp_path / "radar_media"
    db = radar.connect(tmp_path / "radar.db")
    old, new = "2026-11-01", DAY
    radar.save_board_snapshot(db, "github_daily", old, [gh_raw("old/gone"), gh_raw("old/still")], started_at=f"{old}T08:00:00+01:00")
    radar.save_board_snapshot(db, "github_daily", new, [gh_raw("old/still"), gh_raw("new/fresh")], started_at=f"{new}T08:00:00+01:00")
    radar.save_board_snapshot(db, "github_weekly", "2026-12-10", [gh_raw("recent/offboard")], started_at="2026-12-10T08:00:00+01:00")
    radar.save_board_snapshot(db, "github_weekly", new, [gh_raw("new/fresh")], started_at=f"{new}T08:00:00+01:00")

    files = {}
    for i, repo in enumerate(("old/gone", "old/still", "new/fresh", "recent/offboard")):
        cover = radar_media.store(png(400 + i, 300), media)["name"]
        avatar = radar_media.store(gif(100 + i, 100), media)["name"]
        files[repo] = (cover, avatar)
        db.execute("UPDATE items SET cover_file=?, cover_kind='readme', cover_w=1, cover_h=1, avatar_file=?, media_at=? WHERE id=?",
                   (cover, avatar, "2026-12-10" if repo == "recent/offboard" else old, f"gh:{repo}"))
    # old/gone 和 new/fresh 共用一张头像：new/fresh 还在榜上，这张头像不能删
    shared = files["new/fresh"][1]
    db.execute("UPDATE items SET avatar_file=? WHERE id='gh:old/gone'", (shared,))
    db.commit()
    stray = media / ("f" * 64 + ".png")
    stray.write_bytes(png())  # 数据库没指向的文件不碰
    other = tmp_path / "keep.png"
    other.write_bytes(png())

    deleted = radar_media.cleanup(db, media, today=date(2026, 12, 20))

    assert deleted == [files["old/gone"][0]]
    assert not (media / files["old/gone"][0]).exists()
    for repo in ("old/still", "new/fresh", "recent/offboard"):
        assert all((media / n).exists() for n in files[repo]), repo
    assert (media / shared).exists() and stray.exists() and other.exists()
    gone = _row(db, "gh:old/gone")
    assert gone["cover_file"] is None and gone["cover_kind"] == "none" and gone["avatar_file"] == shared
    db.close()


# ---- 7. 下载层（复审 #1–#3）：本地假服务 + 假解析，不联网 ----
# 假解析把 img.test 指到一个公网地址，假连接记下「要连的 IP」再接到本机假服务；
# 这样能断言：只连检查通过的 IP、每跳都重新解析、内网地址在连接前就被拒。

PUBLIC_IP = "93.184.216.34"
REAL_ADDRESSES = getattr(radar_media, "_addresses", None)  # conftest 打桩之前的真解析
REAL_CONNECT = getattr(radar_media, "_connect", None)


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _ok(self, body: bytes):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _go(self, where: str):
        self.send_response(302)
        self.send_header("Location", where)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.server.hosts.append(self.headers.get("Host"))
        self.server.paths.append(self.path)
        port, p = self.server.server_address[1], self.path
        try:
            if p.startswith("/hop/"):
                n = int(p.rsplit("/", 1)[1])
                return self._ok(png()) if n == 0 else self._go(f"/hop/{n - 1}")
            if p.startswith("/slow/"):  # 每跳都不到 1 秒，加起来超过 1 秒
                time.sleep(0.6)
                n = int(p.rsplit("/", 1)[1])
                return self._ok(png()) if n == 0 else self._go(f"/slow/{n - 1}")
            if p.startswith(("/pic/", "/acme/")):
                return self._ok(png())
            if p == "/to-chinese":  # 不转码的 UTF-8 字节，真有服务器这么写
                return self._go("/pic/截图 1.png?名=值".encode().decode("latin-1"))
            if p == "/loop":
                return self._go("/loop")
            if p in ("/ping", "/pong"):  # A -> B -> A ...
                return self._go("/pong" if p == "/ping" else "/ping")

            targets = {"/to-evil": f"https://evil.test:{port}/hop/0", "/to-loopback": f"https://127.0.0.1:{port}/hop/0",
                       "/to-mapped": f"https://[::ffff:127.0.0.1]:{port}/hop/0", "/to-localhost": f"https://localhost:{port}/hop/0",
                       "/to-http": f"http://img.test:{port}/hop/0"}
            if p in targets:
                return self._go(targets[p])
            if p == "/drip-body":  # 头很快，正文每 0.1 秒一个字节
                self.send_response(200)
                self.send_header("Content-Length", "100000")
                self.end_headers()
                for _ in range(150):
                    self.wfile.write(b"\0")
                    time.sleep(0.1)
            if p == "/late-stall":  # 0.6 秒后才给头，给几个字节就不动了
                time.sleep(0.6)
                self.send_response(200)
                self.send_header("Content-Length", "100000")
                self.end_headers()
                self.wfile.write(b"\0" * 10)
                self.wfile.flush()
                time.sleep(3)
            if p == "/drip-head":  # 响应头本身一点点挤
                self.wfile.write(b"HTTP/1.1 200 OK\r\n")
                for _ in range(150):
                    self.wfile.write(b"X-Slow: 1\r\n")
                    time.sleep(0.1)
        except OSError:
            pass


@pytest.fixture
def local_net(monkeypatch):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.hosts, srv.paths = [], []
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    port = srv.server_address[1]
    dns = {"img.test": [PUBLIC_IP], "evil.test": ["127.0.0.1"]}
    resolved, connected = [], []
    local_net_refuse = set()

    def fake_addresses(host, port_):
        resolved.append(host)
        got = dns.get(host)
        if got is None:  # IP 字面量和 localhost 走真解析（不出本机）；别的名字不许解析
            assert host == "localhost" or ":" in host or host.replace(".", "").isdigit(), host
            return REAL_ADDRESSES(host, port_)
        return next(got) if hasattr(got, "__next__") else list(got)

    def fake_connect(ip, port_, host, *rest):  # 新签名 (deadline, guard)；旧签名 (timeout)
        connected.append((ip, host))
        if ip in local_net_refuse:
            raise ConnectionRefusedError("假：这个地址连不上")
        if len(rest) == 2:
            deadline, guard = rest
            s = socket.create_connection(("127.0.0.1", port_), timeout=max(0.01, deadline - time.monotonic()))
            guard.hold(s)
            return s
        return socket.create_connection(("127.0.0.1", port_), timeout=rest[0])

    monkeypatch.setattr(radar_media, "_addresses", fake_addresses, raising=False)
    monkeypatch.setattr(radar_media, "_connect", fake_connect, raising=False)
    yield SimpleNamespace(base=f"https://img.test:{port}", port=port, dns=dns, resolved=resolved,
                          connected=connected, hosts=srv.hosts, paths=srv.paths, refuse=local_net_refuse)
    srv.shutdown()
    srv.server_close()


def test_redirects_counted_in_total_3_ok_4_and_loop_rejected(local_net):
    assert radar_media.http_get(local_net.base + "/hop/3") == png()
    for path in ("/hop/4", "/loop", "/ping"):
        local_net.hosts.clear()
        with pytest.raises(radar_media.MediaError, match="跳转"):
            radar_media.http_get(local_net.base + path)
        if path != "/hop/4":
            assert len(local_net.hosts) == 4, path  # 第一次 + 3 次跳转，第 4 次跳转不再发请求


def test_redirect_to_http_rejected(local_net):
    with pytest.raises(radar_media.MediaError, match="https"):
        radar_media.http_get(local_net.base + "/to-http")


@pytest.mark.parametrize("path", ["/to-evil", "/to-loopback", "/to-mapped", "/to-localhost"])
def test_redirect_to_internal_address_rejected_before_connecting(local_net, path):
    with pytest.raises(radar_media.MediaError, match="内网"):
        radar_media.http_get(local_net.base + path)
    assert local_net.connected and all(ip == PUBLIC_IP for ip, _ in local_net.connected)  # 内网地址一次都没连


@pytest.mark.parametrize("bad", [
    "127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0", "100.64.0.1",
    "224.0.0.1", "240.0.0.1", "255.255.255.255", "::1", "::", "fe80::1", "fc00::1", "ff02::1",
    "::ffff:127.0.0.1", "::ffff:169.254.169.254", "::ffff:10.0.0.1", "64:ff9b::7f00:1", "2002:7f00:1::",
])
def test_any_non_public_resolved_address_is_rejected(monkeypatch, bad):
    monkeypatch.setattr(radar_media, "_addresses", lambda h, p: [PUBLIC_IP, bad], raising=False)
    with pytest.raises(radar_media.MediaError, match="内网"):
        radar_media.http_get("https://img.test/a.png")


@pytest.mark.parametrize("url", ["https://localhost/a.png", "https://127.0.0.1/a.png", "https://[::1]/a.png",
                                 "https://[::ffff:7f00:1]/a.png", "https://169.254.169.254/latest/meta-data"])
def test_localhost_and_ip_literals_judged_by_real_resolver(monkeypatch, url):
    monkeypatch.setattr(radar_media, "_addresses", REAL_ADDRESSES, raising=False)
    with pytest.raises(radar_media.MediaError, match="内网"):
        radar_media.http_get(url)


def test_every_hop_resolved_and_checked_again(local_net):
    local_net.dns["rebind.test"] = iter([[PUBLIC_IP], ["127.0.0.1"]])  # 第一跳公网，跳回同名主机时变内网
    with pytest.raises(radar_media.MediaError, match="内网"):
        radar_media.http_get(f"https://rebind.test:{local_net.port}/hop/1")
    assert local_net.resolved.count("rebind.test") == 2
    assert local_net.connected == [(PUBLIC_IP, "rebind.test")]


def test_connects_to_the_checked_ip_even_if_dns_changes(local_net):
    local_net.dns["rebind.test"] = iter([[PUBLIC_IP], ["127.0.0.1"]])
    assert radar_media.http_get(f"https://rebind.test:{local_net.port}/hop/0") == png()
    assert local_net.resolved.count("rebind.test") == 1 and local_net.connected == [(PUBLIC_IP, "rebind.test")]
    assert local_net.hosts == [f"rebind.test:{local_net.port}"]  # Host 头是原主机名，不是 IP


TLS_DIR = ROOT / "tests" / "fixtures" / "tls"  # 仅测试用的自签证书（CN/SAN=img.test），不是任何真实站点的


@pytest.fixture
def tls_server(monkeypatch):
    """真 TLS 服务（自签证书），真 _connect；只把拨号目标换到本机，并记下 _connect 要拨的 IP。"""
    sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    sctx.load_cert_chain(TLS_DIR / "selfsigned_cert.pem", TLS_DIR / "selfsigned_key.pem")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.hosts, srv.paths = [], []
    srv.socket = sctx.wrap_socket(srv.socket, server_side=True)
    srv.handle_error = lambda *a: None  # 客户端拒证书时服务端握手报错，不打印
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    port = srv.server_address[1]
    dialed = []
    real_create = socket.create_connection

    def create_connection(addr, timeout=None, *a, **kw):
        dialed.append(addr[0])
        return real_create(("127.0.0.1", addr[1]), timeout)

    monkeypatch.setattr(radar_media.socket, "create_connection", create_connection)
    monkeypatch.setattr(radar_media, "_connect", REAL_CONNECT)
    monkeypatch.setattr(radar_media, "_addresses", lambda h, p: [PUBLIC_IP])
    yield SimpleNamespace(port=port, dialed=dialed, hosts=srv.hosts)
    srv.shutdown()
    srv.server_close()


def _trust_test_cert(monkeypatch):
    real = ssl.create_default_context

    def ctx(*a, **kw):
        c = real(*a, **kw)
        c.load_verify_locations(TLS_DIR / "selfsigned_cert.pem")
        return c

    monkeypatch.setattr(radar_media.ssl, "create_default_context", ctx)


def test_tls_checks_certificate_against_original_hostname(tls_server, monkeypatch):
    # 不可信的证书：拒
    with pytest.raises(ssl.SSLCertVerificationError, match="self.signed"):
        radar_media.http_get(f"https://img.test:{tls_server.port}/hop/0")
    _trust_test_cert(monkeypatch)
    # 证书可信但域名不符：拒（证书只写了 img.test）
    with pytest.raises(ssl.SSLCertVerificationError, match="[Hh]ostname"):
        radar_media.http_get(f"https://other.test:{tls_server.port}/hop/0")
    # 可信且域名对：收；拨的是检查过的 IP，Host 头是原主机名
    assert radar_media.http_get(f"https://img.test:{tls_server.port}/hop/0") == png()
    assert set(tls_server.dialed) == {PUBLIC_IP}
    assert tls_server.hosts[-1] == f"img.test:{tls_server.port}"


@pytest.mark.parametrize("watchdog", [True, False])
def test_slow_tls_handshake_cut_at_the_one_deadline(monkeypatch, watchdog):
    """对方接受 TCP 后，TLS 握手阶段每 0.1 秒挤一个字节；TCP 连接本身也慢 0.8 秒。整张图仍在 1 秒截止时间附近结束。"""
    lsn = socket.create_server(("127.0.0.1", 0))
    port = lsn.getsockname()[1]

    def drip():
        c, _ = lsn.accept()
        try:
            c.sendall(b"\x16\x03\x03\x40\x00")  # 一个声称 16KB 的握手记录头，后面慢慢挤
            for _ in range(40):
                c.sendall(b"\x00")
                time.sleep(0.1)
        except OSError:
            pass
        finally:
            c.close()

    threading.Thread(target=drip, daemon=True).start()
    real_create = socket.create_connection

    def slow_create(addr, timeout=None, *a, **kw):
        time.sleep(0.8)
        return real_create(("127.0.0.1", port), timeout)

    if not watchdog:  # 看门狗切不动时，握手的读超时也得是扣掉 TCP 用时后的剩余时间
        monkeypatch.setattr(radar_media, "_shutdown", lambda sock: None)
    monkeypatch.setattr(radar_media, "TIMEOUT", 1.0)
    monkeypatch.setattr(radar_media.socket, "create_connection", slow_create)
    monkeypatch.setattr(radar_media, "_connect", REAL_CONNECT)
    monkeypatch.setattr(radar_media, "_addresses", lambda h, p: [PUBLIC_IP])
    t0 = time.monotonic()
    try:
        with pytest.raises(radar_media.MediaError, match="超时"):
            radar_media.http_get(f"https://img.test:{port}/a.png")
        assert time.monotonic() - t0 < 1.5
    finally:
        lsn.close()


@pytest.mark.parametrize("path", ["/drip-body", "/drip-head", "/slow/1"])
def test_one_shared_deadline_cuts_drip_and_slow_redirect_chain(local_net, monkeypatch, path):
    monkeypatch.setattr(radar_media, "TIMEOUT", 1.0)
    assert radar_media.http_get(local_net.base + "/slow/0") == png()  # 单跳 0.6 秒照收
    t0 = time.monotonic()
    with pytest.raises(radar_media.MediaError, match="超时"):
        radar_media.http_get(local_net.base + path)
    assert time.monotonic() - t0 < 1.6


@pytest.mark.parametrize("path", ["/drip-body", "/late-stall"])
def test_slow_body_cut_by_read_loop_alone_without_watchdog(local_net, monkeypatch, path):
    """看门狗切不动时，读取循环自己也要按剩余时间收：挤字节靠每圈查截止时间，卡住不动靠把读超时设成剩余时间。"""
    monkeypatch.setattr(radar_media, "_shutdown", lambda sock: None, raising=False)
    monkeypatch.setattr(radar_media, "TIMEOUT", 1.0)
    t0 = time.monotonic()
    with pytest.raises(radar_media.MediaError, match="超时"):
        radar_media.http_get(local_net.base + path)
    assert time.monotonic() - t0 < 1.35


def test_content_length_lying_small_still_rejected_over_3mb():
    with pytest.raises(radar_media.MediaError, match="3MB|太大|超过"):
        radar_media.read_capped(FakeResp(png(pad=radar_media.MAX_BYTES), length="100"), radar_media.MAX_BYTES, 1e18)


def test_tries_each_checked_address_in_turn(local_net):
    other = "93.184.216.35"
    local_net.dns["dual.test"] = [PUBLIC_IP, other]
    local_net.refuse.add(PUBLIC_IP)  # 第一个地址连不上，换下一个
    assert radar_media.http_get(f"https://dual.test:{local_net.port}/hop/0") == png()
    assert [ip for ip, _ in local_net.connected] == [PUBLIC_IP, other]


def test_timeout_error_at_the_edge_becomes_media_error(monkeypatch):
    monkeypatch.setattr(radar_media, "_addresses", lambda h, p: [PUBLIC_IP])

    def timeout(*a, **kw):
        raise TimeoutError("timed out")

    monkeypatch.setattr(radar_media, "_connect", timeout)
    with pytest.raises(radar_media.MediaError, match="超时"):
        radar_media.http_get("https://img.test/a.png")


# ---- 看门狗：切断和关闭互斥（复审 r1 #2），用事件卡在临界点 ----

class _RecSock:
    def __init__(self, log):
        self.log = log

    def close(self):
        self.log.append("close")


def test_guard_late_cut_after_close_touches_nothing(monkeypatch):
    log = []
    monkeypatch.setattr(radar_media, "_shutdown", lambda sock: log.append("cut"), raising=False)
    g = radar_media._Guard(time.monotonic() + 60)
    g.hold(_RecSock(log))
    g.close()
    g._cut()  # cancel() 时回调已经触发、晚到了
    assert log == ["close"]


def test_guard_close_waits_for_cut_in_progress(monkeypatch):
    log, entered, release = [], threading.Event(), threading.Event()

    def slow_shutdown(sock):
        log.append("cut-start")
        entered.set()
        release.wait(5)
        log.append("cut-end")

    monkeypatch.setattr(radar_media, "_shutdown", slow_shutdown, raising=False)
    g = radar_media._Guard(time.monotonic() + 60)
    g.hold(_RecSock(log))
    cutter = threading.Thread(target=g._cut)
    cutter.start()
    assert entered.wait(5)
    closer = threading.Thread(target=g.close)
    closer.start()
    closer.join(0.3)
    assert closer.is_alive()  # 正在切：关闭必须等着
    release.set()
    cutter.join(5)
    closer.join(5)
    assert log == ["cut-start", "cut-end", "close"]


def test_guard_already_fired_refuses_new_socket():
    log = []
    g = radar_media._Guard(time.monotonic() - 1)
    g._timer.join(5)
    with pytest.raises(radar_media.MediaError, match="超时"):
        g.hold(_RecSock(log))
    assert log == ["close"]
    g.close()


# ---- 8. 抓榜总预算、逐条落库（复审 #4） ----

def test_attach_past_budget_downloads_nothing_and_still_writes(tmp_path):
    db = _db_with(tmp_path, [gh_raw()])
    net = FakeNet({AVATAR: png(200, 200)})
    radar_media.attach(db, [gh_raw()], tmp_path / "radar_media", day=DAY, get=net, deadline=time.monotonic() - 1)
    assert net.calls == []
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "none" and row["media_at"] == DAY
    db.close()


def test_run_fetch_image_budget_caps_total_time(tmp_path, monkeypatch):
    import tools.radar_fetch as rf
    monkeypatch.setattr(radar_media, "MEDIA_BUDGET_SECONDS", 0.5, raising=False)

    def slow(url, **kw):
        time.sleep(0.3)
        if url.endswith(".png?size=200"):
            return png(200, 200)
        raise radar_media.MediaError("HTTP 404")

    t0 = time.monotonic()
    rc = rf.run_fetch(board="github_daily", data_dir=tmp_path, html_fetcher=lambda url: FIXTURE_HTML.read_text(encoding="utf-8"),
                      repo_meta_fetcher=lambda repo: None, media_getter=slow, now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ))
    elapsed = time.monotonic() - t0
    assert rc == 0 and elapsed < 3, elapsed
    db = radar.connect(tmp_path / "radar.db")
    board = radar.get_board(db, "github_daily", include_all=True, now=datetime(2026, 12, 20, 9, 0, tzinfo=TZ))
    db.close()
    kinds = [it["cover_kind"] for it in board["items"]]
    assert set(kinds) <= {"none", "avatar"} and "none" in kinds


def test_items_written_one_by_one_so_a_kill_keeps_finished_ones(tmp_path, monkeypatch):
    monkeypatch.setattr(radar_media, "WORKERS", 1)
    a, b = gh_raw("acme/agent"), gh_raw("beta/tool")
    real_db = _db_with(tmp_path, [a, b])
    committed = threading.Event()

    class NotifyDB:  # 第一条提交完才让第二条失败，结果不看线程调度
        def execute(self, *args):
            return real_db.execute(*args)

        def __enter__(self):
            return real_db.__enter__()

        def __exit__(self, *exc):
            out = real_db.__exit__(*exc)
            committed.set()
            return out

        def close(self):
            real_db.close()

    db = NotifyDB()

    def net(url, **kw):
        if "beta" in url:
            assert committed.wait(5)
            raise KeyboardInterrupt  # 模拟抓到一半被杀
        if url == AVATAR:
            return png(200, 200)
        raise radar_media.MediaError("HTTP 404")

    with pytest.raises(KeyboardInterrupt):
        radar_media.attach(db, [a, b], tmp_path / "radar_media", day=DAY, get=net)
    db.close()
    db = radar.connect(tmp_path / "radar.db")
    assert _row(db, "gh:acme/agent")["cover_kind"] == "avatar"
    db.close()


# ---- 9. README 小图不留盘（#5）、清理逐个删（#6）、临时文件（#7） ----

def test_small_readme_image_not_left_on_disk(tmp_path):
    base = "https://raw.githubusercontent.com/acme/agent/main/"
    net = FakeNet({API_README: readme_api("![c](c.png)"), base + "c.png": png(120, 40), AVATAR: png(200, 200)})
    db = _db_with(tmp_path, [gh_raw()])
    media = tmp_path / "radar_media"
    radar_media.attach(db, [gh_raw()], media, day=DAY, get=net)
    row = _row(db, "gh:acme/agent")
    assert row["cover_kind"] == "avatar"
    assert sorted(p.name for p in media.iterdir()) == [row["avatar_file"]]
    db.close()


def test_cleanup_skips_a_file_it_cannot_delete(tmp_path, monkeypatch, caplog):
    media = tmp_path / "radar_media"
    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, "github_daily", "2026-11-01", [gh_raw("old/a"), gh_raw("old/b")], started_at="2026-11-01T08:00:00+01:00")
    radar.save_board_snapshot(db, "github_daily", DAY, [gh_raw("new/c")], started_at=f"{DAY}T08:00:00+01:00")
    names = {}
    for i, repo in enumerate(("old/a", "old/b")):
        names[repo] = radar_media.store(png(400 + i, 300), media)["name"]
        db.execute("UPDATE items SET cover_file=?, cover_kind='readme', cover_w=1, cover_h=1, media_at='2026-11-01' WHERE id=?",
                   (names[repo], f"gh:{repo}"))
    db.commit()
    locked = names["old/a"]
    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == locked:
            raise PermissionError("文件被占用")
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    deleted = radar_media.cleanup(db, media, today=date(2026, 12, 20))
    assert deleted == [names["old/b"]]
    assert (media / locked).exists() and not (media / names["old/b"]).exists()
    assert _row(db, "gh:old/a")["cover_file"] == locked  # 没删掉的不清数据库
    assert _row(db, "gh:old/b")["cover_file"] is None
    assert locked in caplog.text
    db.close()


def test_store_temp_files_unique_and_never_left_behind(tmp_path, monkeypatch):
    real_replace = os.replace
    srcs = []

    def recording(src, dst):
        srcs.append(Path(src).name)
        real_replace(src, dst)

    monkeypatch.setattr(radar_media.os, "replace", recording)
    name = radar_media.store(png(), tmp_path)["name"]
    (tmp_path / name).unlink()
    radar_media.store(png(), tmp_path)
    assert len(srcs) == 2 and srcs[0] != srcs[1]

    def fail(src, dst):
        raise PermissionError("改名失败")

    (tmp_path / name).unlink()
    monkeypatch.setattr(radar_media.os, "replace", fail)
    with pytest.raises(OSError):
        radar_media.store(png(), tmp_path)
    assert list(tmp_path.iterdir()) == []

    def lost_race(src, dst):  # 另一个线程刚写好同一张（同哈希）
        Path(dst).write_bytes(png())
        raise PermissionError("目标已存在")

    monkeypatch.setattr(radar_media.os, "replace", lost_race)
    assert radar_media.store(png(), tmp_path)["name"] == name
    assert [p.name for p in tmp_path.iterdir()] == [name]


# ---- 10. X：只取主帖的图，头像 400x400 取不到退回原图（#8） ----

def test_x_media_from_main_post_not_quoted_tweet():
    feed = json.loads(FIXTURE_FEED.read_text(encoding="utf-8"))
    feed["items"] = feed["items"][:1]
    quote = ("<hr style='border:0;height:1px'><div class=\"rsshub-quote\">"
             "<img width='24' src='https://pbs.twimg.com/profile_images/2/q_normal.jpg'>Q:&ensp;quoted"
             "<video src='https://video.twimg.com/q.mp4' poster='https://pbs.twimg.com/ext_tw_video_thumb/2/pu/img/Quoted.jpg'></video>"
             "<img src='https://pbs.twimg.com/media/QuotedPhoto.jpg'></div>")
    feed["items"][0]["content_html"] = "main<img src='https://pbs.twimg.com/media/Main.jpg'>" + quote
    (p,) = radar.parse_rsshub_feed(feed)
    assert p["media_url"] == "https://pbs.twimg.com/media/Main.jpg"
    feed["items"][0]["content_html"] = "main text only" + quote
    (p,) = radar.parse_rsshub_feed(feed)
    assert p["media_url"] is None


def test_x_avatar_falls_back_to_original_when_400x400_missing(tmp_path):
    small = "https://pbs.twimg.com/profile_images/9/a_normal.jpg"
    item = {**gh_raw(), "id": "x:9", "source": "x", "url": "https://x.com/a/status/9", "avatar_url": small, "media_url": None}
    net = FakeNet({small: jpg(48, 48)})
    db = _db_with(tmp_path, [item], board="x_hot")
    radar_media.attach(db, [item], tmp_path / "radar_media", day=DAY, get=net)
    row = _row(db, "x:9")
    assert row["cover_kind"] == "avatar" and row["avatar_file"] and row["cover_file"] == row["avatar_file"]
    assert net.calls == ["https://pbs.twimg.com/profile_images/9/a_400x400.jpg", small]
    db.close()


# ---- 两个抓榜进程（复审 r1 #3） ----

def test_second_fetch_refused_while_another_process_holds_lock(tmp_path, capsys):
    import subprocess
    import sys
    import tools.radar_fetch as rf
    db = _db_with(tmp_path, [gh_raw()])
    db.close()
    before = (tmp_path / "radar.db").read_bytes()
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import tools.radar_fetch as rf; "
            "f = rf._try_lock(sys.argv[2]); print('locked' if f else 'busy', flush=True); sys.stdin.readline()")
    child = subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(tmp_path)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    kw = dict(board="github_daily", data_dir=tmp_path, html_fetcher=lambda url: FIXTURE_HTML.read_text(encoding="utf-8"),
              repo_meta_fetcher=lambda repo: None, media_getter=FakeNet({}), now=datetime(2026, 12, 21, 8, 30, tzinfo=TZ))
    try:
        assert child.stdout.readline().strip() == "locked"
        assert rf.run_fetch(**kw) != 0
        assert "另一次抓榜正在进行" in capsys.readouterr().err
        assert (tmp_path / "radar.db").read_bytes() == before  # 没动已有数据
    finally:
        child.kill()  # 进程被杀，系统文件锁自动释放
        child.wait(10)
    for _ in range(50):  # Windows 在进程退出后稍晚一点才释放锁
        f = rf._try_lock(tmp_path)
        if f:
            f.close()
            break
        time.sleep(0.1)
    assert rf.run_fetch(**kw) == 0


def test_cleanup_rechecks_each_file_inside_its_transaction(tmp_path, monkeypatch):
    media = tmp_path / "radar_media"
    db = radar.connect(tmp_path / "radar.db")
    radar.save_board_snapshot(db, "github_daily", "2026-11-01", [gh_raw("old/a"), gh_raw("old/b")], started_at="2026-11-01T08:00:00+01:00")
    radar.save_board_snapshot(db, "github_daily", DAY, [gh_raw("new/c")], started_at=f"{DAY}T08:00:00+01:00")
    names = {}
    for i, repo in enumerate(("old/a", "old/b")):
        names[repo] = radar_media.store(png(400 + i, 300), media)["name"]
        db.execute("UPDATE items SET cover_file=?, cover_kind='readme', cover_w=1, cover_h=1, media_at='2026-11-01' WHERE id=?",
                   (names[repo], f"gh:{repo}"))
    db.commit()
    first, second = sorted(names.values())
    real_unlink = Path.unlink

    def unlink(self, missing_ok=False):
        if self.name == first:  # 删第一张的当口，另一次写入刚把第二张重新用上
            db.execute("UPDATE items SET media_at=? WHERE cover_file=?", (DAY, second))
        return real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    assert radar_media.cleanup(db, media, today=date(2026, 12, 20)) == [first]
    assert (media / second).exists()
    assert db.execute("SELECT cover_file FROM items WHERE cover_file=?", (second,)).fetchone() is not None
    db.close()


# ---- 修复 2：地址转码；恶意 README 不拖住抓榜 ----

@pytest.mark.parametrize("path, sent", [
    ("/pic/截图.png?名=值", "/pic/%E6%88%AA%E5%9B%BE.png?%E5%90%8D=%E5%80%BC"),
    ("/pic/%E6%88%AA%e5%9b%be-图.png", "/pic/%E6%88%AA%e5%9b%be-%E5%9B%BE.png"),  # 已转码的不重复转
    ("/pic/my shot.png", "/pic/my%20shot.png"),
    ("/pic/a-b_c~d(1)+@2x,;=!$&'*[x]|.png?name=large&u=https%3A%2F%2Fa&x=100%",) * 2,  # 普通地址一字不差
    ("/to-chinese", "/pic/%E6%88%AA%E5%9B%BE%201.png?%E5%90%8D=%E5%80%BC"),
], ids=["chinese", "already-encoded", "space", "ascii", "redirect"])
def test_http_get_percent_encodes_only_what_http_cannot_carry(local_net, path, sent):
    assert radar_media.http_get(local_net.base + path) == png()
    assert local_net.paths[-1] == sent


def test_chinese_named_readme_image_is_really_downloaded(local_net):
    base = local_net.base + "/acme/agent/main/"
    url, = radar_media.readme_image_urls('<img src="docs/截图 一.png">', base + "README.md")
    assert radar_media.http_get(url) == png()
    assert local_net.paths == ["/acme/agent/main/docs/%E6%88%AA%E5%9B%BE%20%E4%B8%80.png"]


@pytest.mark.parametrize("head, unit, tail", [
    ("<a ", "rel=", ">"),
    ("<a rel=", " ", ">"),
    ("", "<img src='a.png'>", ""),
    ("", "![](a)", ""),
    ("", "<img/src='a.png'>](", ""),
    ("", "<img ", ""),
    ("", "<img src=\"a", ""),
    ("", "![", ""),
    ("", "![](a", ""),
    ("![](", "a", ""),
    ("", "![](a \"t", ""),
    ("", "<a rel='sponsored'>", ""),
    ("", "<a rel='sponsored'>", "</a>"),
    ("", "<a rel='sponsored'><img src='b.png'></a>", ""),
    ("<!--", " x", ""),
    ("```\n", "# x\n", ""),
    ("# ", "![", ""),
    ("# ", "sponsor", ""),
    ("", "<h1>", ""),
    ("", "# a\n", ""),
], ids=["rel", "rel-spaces", "img-same-line", "most-images", "img-link-open", "img-open", "img-src-open", "md-img-open", "md-url-open", "md-long-url",
        "md-title-open", "a-open", "a-closed-at-end", "many-ads", "comment-open", "fence-open", "long-title",
        "long-title-text", "h1-open", "many-titles"])
def test_any_1mb_readme_is_handled_in_2_seconds(head, unit, tail):
    room = radar_media.TEXT_MAX_BYTES - len("![ok](ok.png)\n\n" + head + tail)
    md = "![ok](ok.png)\n\n" + head + (unit * (room // len(unit) + 1))[:room] + tail
    start = time.monotonic()
    urls = radar_media.readme_image_urls(md, RAW + "README.md")
    assert time.monotonic() - start < 2
    assert urls[0] == RAW + "ok.png"


@pytest.mark.parametrize("bad", ["https://[your-domain]/a.png", "a.png&#" + "9" * 5000 + ";"], ids=["host", "charref"])
def test_unparsable_image_address_does_not_cost_the_other_images(bad):
    assert radar_media.readme_image_urls(f"![x]({bad})\n![ok](ok.png)", RAW + "README.md") == [RAW + "ok.png"]
