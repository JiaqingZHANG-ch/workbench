"""雷达封面挑图：README 里先选像样的横图，超大动图切第一帧，旧封面按新规则补取一次。图全用代码生成，不联网。"""
import random
import sqlite3
import struct
import threading
import time
import tracemalloc
from functools import lru_cache

import pytest

from test_radar_media import (  # noqa: F401 -- local_net 是夹具
    API_README, AVATAR, DAY, RAW, REPO_PAGE, FakeNet, _db_with, _row, gh_raw, jpg, local_net, png, readme_api)
from workbench import radar, radar_media

ID = "gh:acme/agent"
SOCIAL = "https://repository-images.githubusercontent.com/9/x"
SOCIAL_PAGE = f'<meta property="og:image" content="{SOCIAL}">'.encode()


class Net(FakeNet):
    """假外网，大小上限和截断跟 http_get 一样；sent 记下每个请求和它是不是只读开头。"""

    def __init__(self, routes):
        super().__init__({AVATAR: png(200, 200), **routes})
        self.sent = []

    def __call__(self, url, *, max_bytes=radar_media.MAX_BYTES, truncate=False):
        self.sent.append((url.removeprefix(RAW), truncate))
        body = super().__call__(url)
        if len(body) > max_bytes and not truncate:
            raise getattr(radar_media, "TooBig", lambda n, head: radar_media.MediaError("超过 3MB"))(max_bytes, body[:6])
        return body[:max_bytes]


def lzw(pixels: bytes, bits: int = 8, *, reset: bool = True) -> bytes:
    """GIF 的 LZW 压缩；reset=False：码表满了也不清，一直用 12 位。"""
    clear, out, acc, n = 1 << bits, bytearray(), 0, 0
    table, width = {bytes([i]): i for i in range(clear)}, bits + 1

    def put(code):
        nonlocal acc, n
        acc |= code << n
        n += width
        while n >= 8:
            out.append(acc & 255)
            acc >>= 8
            n -= 8

    put(clear)
    size, cur = clear + 2, b""
    for i in range(len(pixels)):
        more = cur + pixels[i:i + 1]
        if more in table:
            cur = more
            continue
        put(table[cur])
        if size < 4096:
            table[more] = size
            size += 1
            if size > 1 << width and width < 12:
                width += 1
        elif reset:
            put(clear)
            table, width, size = {bytes([i]): i for i in range(clear)}, bits + 1, clear + 2
        cur = pixels[i:i + 1]
    put(table[cur])
    if size < 4096 and size + 1 > 1 << width and width < 12:
        width += 1  # 解码那边每个码都进表，比这边早一步
    put(clear + 1)
    return bytes(out) + (bytes([acc]) if n else b"")


def blocks(data: bytes) -> bytes:
    return b"".join(bytes([len(data[i:i + 255])]) + data[i:i + 255] for i in range(0, len(data), 255)) + b"\0"


def frame(w, h, data, *, x=0, y=0, bits=8) -> bytes:
    return b"\x21\xf9\x04\x00\x0a\x00\x00\x00" + b"," + struct.pack("<4HB", x, y, w, h, 0) + bytes([bits]) + blocks(data)


def gif_head(w, h) -> bytes:
    loop = b"\x21\xff\x0bNETSCAPE2.0\x03\x01\x00\x00\x00"
    return b"GIF89a" + struct.pack("<HH", w, h) + b"\xf7\0\0" + bytes(range(256)) * 3 + loop


@lru_cache
def noise_lzw(w, h, reset=True):
    return lzw(random.Random(w * h).randbytes(w * h), reset=reset)


@lru_cache
def big_gif(w=752, h=423) -> bytes:
    """超过 3MB 的动图：同一帧噪点重复。"""
    one = frame(w, h, noise_lzw(w, h))
    out = gif_head(w, h) + one * (radar_media.MAX_BYTES // len(one) + 2) + b";"
    assert len(out) > radar_media.MAX_BYTES
    return out


def pick(tmp_path, md, routes):
    """按 README 抓一次图，返回 (那一行, 假外网)。"""
    db = _db_with(tmp_path, [gh_raw()])
    net = Net({API_README: readme_api(md), **{RAW + k if "://" not in k else k: v for k, v in routes.items()}})
    net.errors = radar_media.attach(db, [gh_raw()], tmp_path / "radar_media", day=DAY, get=net)
    row = dict(_row(db, ID))
    db.close()
    return row, net


def size(row):
    return row["cover_kind"], row["cover_w"], row["cover_h"]


def test_orca_wide_shot_after_a_square_icon_wins(tmp_path):
    row, _ = pick(tmp_path, "![icon](icon.png)\n![shot](shot.png)", {"icon.png": png(1024, 1024), "shot.png": png(1920, 1298)})
    assert size(row) == ("readme", 1920, 1298)


def test_cinetic_oversized_gif_becomes_a_still_first_frame(tmp_path):
    row, _ = pick(tmp_path, "![demo](demo.gif)", {"demo.gif": big_gif()})
    assert size(row) == ("readme", 752, 423)
    saved = (tmp_path / "radar_media" / row["cover_file"]).read_bytes()
    assert saved == gif_head(752, 423) + frame(752, 423, noise_lzw(752, 423)) + b";"


# ---- 挑图 ----

def test_rea_third_picture_wins_with_an_svg_in_between(tmp_path):
    md = "![a](mark.png)\n![b](tall.png)\n![c](logo.svg)\n![d](wide.png)\n![e](later.png)"
    row, net = pick(tmp_path, md, {"mark.png": png(400, 400), "tall.png": png(700, 1400), "wide.png": png(1600, 900),
                                   "later.png": png(1800, 900)})
    assert size(row) == ("readme", 1600, 900)
    # 量到第一张像样的就停；量尺寸只读开头，选中的才整张下
    assert [s for s in net.sent if s[0].endswith(".png")] == [
        ("mark.png", True), ("tall.png", True), ("wide.png", True), ("wide.png", False)]


def test_logo_wall_costs_a_fixed_number_of_requests(tmp_path):
    names = [f"logo{i}.png" for i in range(40)]
    row, net = pick(tmp_path, "\n".join(f"![l]({n})" for n in names),
                    {**{n: png(160, 60) for n in names}, REPO_PAGE: SOCIAL_PAGE, SOCIAL: png(1280, 640)})
    assert size(row) == ("social", 1280, 640)
    assert [s[0] for s in net.sent if s[0] in names] == names[:radar_media.README_TRIES]


@pytest.mark.parametrize("w, h", [(454, 86), (1145, 196), (1000, 180), (1912, 454)])
def test_thin_title_strip_loses_to_a_real_picture(tmp_path, w, h):
    row, _ = pick(tmp_path, "![t](title.png)\n![s](shot.png)", {"title.png": png(w, h), "shot.png": png(1200, 800)})
    assert size(row) == ("readme", 1200, 800)


@pytest.mark.parametrize("routes, want", [
    ({"a.png": png(120, 120), "b.png": png(512, 512), "c.png": png(1145, 196)}, ("readme", 512, 512)),  # 没有像样的：第一张宽过 300 的
    ({"a.png": png(120, 120)}, ("avatar", 200, 200)),
    ({"a.png": png(599, 300), "b.png": png(600, 300)}, ("readme", 600, 300)),
    ({"a.png": png(1290, 1000), "b.png": png(1300, 1000)}, ("readme", 1300, 1000)),
    ({"a.png": png(3010, 1000), "b.png": png(3000, 1000)}, ("readme", 3000, 1000)),
], ids=["only-square", "only-tiny", "width-edge", "ratio-low-edge", "ratio-high-edge"])
def test_order_of_preference(tmp_path, routes, want):
    row, _ = pick(tmp_path, "![a](a.png)\n![b](b.png)\n![c](c.png)", routes)
    assert size(row) == want


def test_readme_without_pictures_uses_social_then_avatar(tmp_path):
    (tmp_path / "1").mkdir(), (tmp_path / "2").mkdir()
    assert size(pick(tmp_path / "1", "# hi", {REPO_PAGE: SOCIAL_PAGE, SOCIAL: png(1280, 640)})[0]) == ("social", 1280, 640)
    assert size(pick(tmp_path / "2", "# hi", {})[0]) == ("avatar", 200, 200)


def test_star_and_contributor_charts_are_skipped():
    md = """![a](https://reporoster.com/stargazers/acme/agent)
<img src="https://contrib.rocks/image?repo=acme/agent">
![b](https://api.star-history.com/chart?repos=acme/agent)
![c](docs/Contributors.png)
![ok](ok.png)"""
    assert radar_media.readme_image_urls(md, RAW + "README.md") == [RAW + "ok.png"]
    own = "https://raw.githubusercontent.com/acme/contrib-tools/main/"
    assert radar_media.readme_image_urls("![ok](ok.png)", own + "README.md") == [own + "ok.png"]


def test_jpg_whose_size_sits_behind_long_metadata_is_still_usable(tmp_path):
    whole = jpg(1200, 800)
    long = whole[:2] + (b"\xff\xe1\xff\xff" + b"x" * 65533) * 2 + whole[2:]
    assert size(pick(tmp_path, "![a](a.jpg)", {"a.jpg": long})[0]) == ("readme", 1200, 800)


def test_worst_item_stays_within_the_request_limit(tmp_path):
    """每张都量得出尺寸、每张都下不成，预览图也是坏的超大动图：请求数正好到上限，不会更多。"""
    bad = gif_head(500, 500) + b"\xff" * radar_media.MAX_BYTES  # 方的：6 张都量完才轮到它们
    names = [f"g{i}.gif" for i in range(12)]
    row, net = pick(tmp_path, "\n".join(f"![g]({n})" for n in names),
                    {**{n: bad for n in names}, REPO_PAGE: SOCIAL_PAGE, SOCIAL: bad})
    assert size(row) == ("avatar", 200, 200)
    assert len(net.sent) - 1 == radar_media.MAX_REQUESTS == 16  # 减掉头像那个


# ---- 动图 ----

def small_gif(w=640, h=320, body=None, **kw):
    return gif_head(w, h) + frame(w, h, lzw(bytes(w * h)) if body is None else body, **kw) + b";"


@pytest.mark.parametrize("reset", [True, False], ids=["table-cleared", "table-kept-full"])
def test_first_frame_of_noise_is_accepted_whole(reset):
    one = gif_head(300, 200) + frame(300, 200, noise_lzw(300, 200, reset))
    assert radar_media.gif_still(one + frame(300, 200, noise_lzw(300, 200, reset))[:500]) == one + b";"


def _lzw_broken():
    d = bytearray(noise_lzw(640, 320))
    d[5000:5010] = b"\xff" * 10
    return bytes(d)


def _at(d, i, new):
    return d[:i] + new + d[i + len(new):]


BAD_GIFS = {
    "truncated": lambda: small_gif(body=noise_lzw(640, 320))[:100_000],
    "header-only": lambda: gif_head(640, 320),
    "no-palette": lambda: b"GIF89a" + struct.pack("<HH", 640, 320) + b"\0\0\0" + frame(640, 320, lzw(bytes(640 * 320))) + b";",
    "frame-size-zero": lambda: gif_head(640, 320) + frame(0, 0, lzw(b"\0")) + b";",
    "frame-size-huge": lambda: gif_head(640, 320) + frame(65535, 65535, lzw(bytes(5000))) + b";",
    "lzw-broken": lambda: small_gif(body=_lzw_broken()),
    "lzw-too-short": lambda: small_gif(body=lzw(bytes(1000))),
    "lzw-bits-wild": lambda: small_gif(bits=200),
    "block-lengths-wild": lambda: gif_head(640, 320) + frame(640, 320, b"")[:-1] + bytes([255, 1, 2, 3]),
    "extension-never-ends": lambda: gif_head(640, 320) + b"\x21\xfe" + b"\x01x" * 1000,
    "random-1mb": lambda: gif_head(640, 320) + random.Random(7).randbytes(1024 * 1024),
    "random-lzw-1mb": lambda: small_gif(body=random.Random(8).randbytes(1024 * 1024)),
}


@pytest.mark.parametrize("oversized", [False, True], ids=["under-3mb", "over-3mb"])
@pytest.mark.parametrize("name", BAD_GIFS)
def test_broken_gif_costs_only_itself(tmp_path, name, oversized):
    bad = BAD_GIFS[name]()
    if oversized:
        bad += b"\xff" * radar_media.MAX_BYTES  # 截断的动图后面接的是垃圾，一样解不开
    t0 = time.monotonic()
    row, net = pick(tmp_path, "![x](x.gif)\n![ok](ok.png)", {"x.gif": bad, "ok.png": png(900, 500)})
    assert time.monotonic() - t0 < 2
    assert size(row) == ("readme", 900, 500)
    assert any("gif" in e for e in net.errors), net.errors


@pytest.mark.parametrize("head", [
    gif_head(0, 0), gif_head(640, 0), gif_head(65535, 65535), png(0, 400), png(0xFFFFFFFF, 0xFFFFFFFF), png(60000, 30000),
    random.Random(9).randbytes(1024 * 1024),
], ids=["gif-0x0", "gif-h0", "gif-huge", "png-0", "png-huge", "png-big", "random-1mb"])
def test_absurd_sizes_and_random_bytes_cost_only_themselves(tmp_path, head):
    t0 = time.monotonic()
    row, _ = pick(tmp_path, "![x](x.bin)\n![ok](ok.png)", {"x.bin": head, "ok.png": png(900, 500)})
    assert time.monotonic() - t0 < 2
    assert size(row) == ("readme", 900, 500)


def _pack(codes, width):
    acc = n = 0
    for c in codes:
        acc |= c << n
        n += width
    return acc.to_bytes((n + 7) // 8, "little")


@pytest.mark.parametrize("bits, codes, width", [(2, [4] * 8, 3), (2, [4, 1] * 4, 3), (8, [256] + [1] * 199, 9)],
                         ids=["only-clears", "clear-literal", "literals"])
def test_1mb_of_slow_lzw_ends_in_2_seconds_without_memory_for_the_picture(bits, codes, width):
    unit = _pack(codes, width)
    body = (unit * (1024 * 1024 // len(unit)))[:1_030_000]
    bad = gif_head(7000, 7000) + frame(7000, 7000, body, bits=bits)  # 声明 4900 万像素
    t0 = time.monotonic()
    with pytest.raises(radar_media.MediaError):
        radar_media.gif_still(bad)
    assert time.monotonic() - t0 < 2
    tracemalloc.start()
    try:
        with pytest.raises(radar_media.MediaError):
            radar_media.gif_still(gif_head(7000, 7000) + frame(7000, 7000, body[:200_000], bits=bits))
        assert tracemalloc.get_traced_memory()[1] < 2 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_first_frame_smaller_than_the_canvas_is_not_cut_out(tmp_path):
    patch = gif_head(752, 423) + frame(10, 10, lzw(bytes(100)), x=5, y=5)
    assert size(pick(tmp_path, "![x](x.gif)", {"x.gif": patch + big_gif()[800:]})[0]) == ("avatar", 200, 200)


def test_small_animation_is_kept_moving(tmp_path):
    moving = small_gif()[:-1] + frame(640, 320, lzw(b"\1" * 640 * 320)) + b";"
    row, _ = pick(tmp_path, "![x](x.gif)", {"x.gif": moving})
    assert (tmp_path / "radar_media" / row["cover_file"]).read_bytes() == moving


def test_oversized_gif_over_a_real_connection(local_net, monkeypatch):
    """走真的 http_get：先被 3MB 上限拒，拒的时候认出是动图，再只读开头。"""
    import test_radar_media
    monkeypatch.setattr(test_radar_media, "png", big_gif)  # 本机假服务器 /pic/ 返回的内容
    url = local_net.base + "/pic/demo"
    with pytest.raises(radar_media.TooBig) as e:
        radar_media.http_get(url)
    assert e.value.head == b"GIF89a"
    head = radar_media.http_get(url, max_bytes=radar_media.GIF_HEAD_BYTES, truncate=True)
    assert len(head) == radar_media.GIF_HEAD_BYTES
    assert radar_media.sniff(radar_media.gif_still(head)) == ("gif", 752, 423)


# ---- 三个榜和 7 个领域走同一条规则 ----

def orca_everywhere(url, **kw):
    if url.startswith("https://api.github.com/"):
        return readme_api("![i](i.png)\n![s](s.png)", repo=url.split("/repos/")[1].removesuffix("/readme"))
    return png(1024, 1024) if url.endswith("/i.png") else png(1920, 1298) if url.endswith("/s.png") else png(200, 200)


def test_board_fetch_uses_the_rule(tmp_path):
    import tools.radar_fetch as rf
    from test_radar_media import FIXTURE_HTML, TZ, datetime
    assert rf.run_fetch(board="github_daily", data_dir=tmp_path, html_fetcher=lambda u: FIXTURE_HTML.read_text(encoding="utf-8"),
                        repo_meta_fetcher=lambda r: None, media_getter=orca_everywhere,
                        now=datetime(2026, 12, 20, 8, 30, tzinfo=TZ)) == 0
    db = radar.connect(tmp_path / "radar.db")
    assert {tuple(r) for r in db.execute("SELECT cover_kind, cover_w, cover_h, cover_rule FROM items")} == {("readme", 1920, 1298, 1)}
    db.close()


def test_domain_fetch_uses_the_rule(tmp_path):
    from test_radar_domains import Search, fetch, found, repo, setup
    setup(tmp_path, github={"quant": ["topic:q"]})
    fetch(tmp_path, Search(**{"topic:q": found(repo("q/a"))}), media_getter=orca_everywhere)
    db = radar.connect(tmp_path / "radar.db")
    assert size(_row(db, "gh:q/a")) == ("readme", 1920, 1298)
    db.close()


# ---- 旧封面补取一次 ----

def old_db(tmp_path, **covers):
    """老规则存下的条目：名字 -> (kind, w, h)，cover_rule 是空的。返回 {名字: 旧文件名}。"""
    items = [gh_raw(f"acme/{n}") for n in covers]
    db, files = _db_with(tmp_path, items), {}
    for n, (kind, w, h) in covers.items():
        files[n] = radar_media.store(png(w, h, pad=len(files)), tmp_path / "radar_media")["name"]
        db.execute("UPDATE items SET cover_file=?, avatar_file=?, cover_kind=?, cover_w=?, cover_h=?, media_at='2026-12-19' WHERE id=?",
                   (files[n], files[n] if kind == "avatar" else None, kind, w, h, f"gh:acme/{n}"))
    db.commit()
    db.close()
    return files


def readme_of(name, md):
    return {f"https://api.github.com/repos/acme/{name}/readme": readme_api(md, repo=f"acme/{name}")}


def raw_of(name, pic="s.png"):
    return f"https://raw.githubusercontent.com/acme/{name}/main/{pic}"


def refetch(tmp_path, net):
    import tools.radar_fetch as rf
    return rf.refetch_covers(tmp_path, media_getter=net)


def covers(tmp_path):
    db = radar.connect(tmp_path / "radar.db")
    out = {r["title"].split("/")[1]: dict(r) for r in db.execute("SELECT * FROM items")}
    db.close()
    return out


def test_refetch_replaces_bad_old_covers_once_and_leaves_good_ones(tmp_path, capsys):
    files = old_db(tmp_path, head=("avatar", 200, 200), icon=("readme", 1024, 1024), strip=("readme", 1145, 196),
                   fine=("readme", 1216, 776), nothing=("avatar", 200, 201))
    net = Net({**readme_of("head", "![s](s.png)"), **readme_of("icon", "![s](s.png)"), **readme_of("strip", "![s](s.png)"),
               **{raw_of(n): png(1600, 900) for n in ("head", "icon", "strip")}, **readme_of("nothing", "# hi")})
    assert refetch(tmp_path, net) == 0
    got = covers(tmp_path)
    assert {n: size(r) for n, r in got.items()} == {
        "head": ("readme", 1600, 900), "icon": ("readme", 1600, 900), "strip": ("readme", 1600, 900),
        "fine": ("readme", 1216, 776), "nothing": ("avatar", 200, 201)}
    assert got["head"]["avatar_file"] == files["head"]  # 头像不动
    assert got["nothing"]["cover_file"] == files["nothing"] and got["nothing"]["cover_rule"] == 1
    assert all((tmp_path / "radar_media" / f).is_file() for f in files.values())
    out = capsys.readouterr().out
    assert f"要补取 4 条，最多发 {4 * radar_media.MAX_REQUESTS} 个请求" in out
    assert f"换了 3 张，没有更好的 1 条，没试完 0 条；发了 {len(net.sent)} 个请求" in out
    # 再跑一次：试过的不再试，一个请求都不发
    again = Net({})
    assert refetch(tmp_path, again) == 0 and again.sent == []


def test_failed_refetch_keeps_the_old_cover_and_can_be_rerun(tmp_path):
    files = old_db(tmp_path, a=("avatar", 200, 200), b=("readme", 1024, 1024))
    before = covers(tmp_path)

    def down(url, **kw):
        raise OSError("连不上")

    assert refetch(tmp_path, down) == 1
    assert covers(tmp_path) == before
    # README 读到了、好图超时、只剩方图：不拿方图顶，也不算试完
    shaky = Net({**readme_of("a", "![s](s.png)\n![q](q.png)"), raw_of("a"): radar_media.Unreachable("超时"), raw_of("a", "q.png"): png(500, 500),
                 "https://api.github.com/repos/acme/b/readme": radar_media.Unreachable("HTTP 403")})
    assert refetch(tmp_path, shaky) == 1
    assert covers(tmp_path) == before
    ok = Net({**readme_of("a", "![s](s.png)"), raw_of("a"): png(1600, 900), **readme_of("b", "![s](s.png)")})  # b 的图是 404
    assert refetch(tmp_path, ok) == 0
    assert size(covers(tmp_path)["a"]) == ("readme", 1600, 900)
    assert covers(tmp_path)["b"]["cover_file"] == files["b"]


def test_interrupted_refetch_keeps_finished_ones_and_continues(tmp_path, monkeypatch):
    monkeypatch.setattr(radar_media, "WORKERS", 1)
    files = old_db(tmp_path, a=("avatar", 200, 200), b=("avatar", 200, 201), c=("avatar", 200, 202))
    routes = {}
    for n in "abc":
        routes |= {**readme_of(n, "![s](s.png)"), raw_of(n): png(1600, 900)}
    good, real_attach, saved = Net(routes), radar_media.attach, threading.Event()

    class Watched:  # a 提交完才断，结果不看线程调度
        def __init__(self, db):
            self.db, self.execute = db, db.execute

        def __enter__(self):
            return self.db.__enter__()

        def __exit__(self, *exc):
            out = self.db.__exit__(*exc)
            saved.set()
            return out

    monkeypatch.setattr(radar_media, "attach", lambda db, *a, **kw: real_attach(Watched(db), *a, **kw))

    def cut(url, **kw):
        if "/b/" in url:
            assert saved.wait(5)
            raise KeyboardInterrupt
        return good(url, **kw)

    with pytest.raises(KeyboardInterrupt):
        refetch(tmp_path, cut)
    mid = covers(tmp_path)
    assert size(mid["a"]) == ("readme", 1600, 900)
    assert mid["b"]["cover_file"] == files["b"] and mid["b"]["cover_rule"] is None
    assert refetch(tmp_path, good) == 0
    assert {size(r) for r in covers(tmp_path).values()} == {("readme", 1600, 900)}


def test_refetch_stops_at_the_time_budget(tmp_path, monkeypatch):
    old_db(tmp_path, a=("avatar", 200, 200))
    monkeypatch.setattr(radar_media, "MEDIA_BUDGET_SECONDS", 0)
    net = Net({})
    assert refetch(tmp_path, net) == 1 and net.sent == []
    assert covers(tmp_path)["a"]["cover_rule"] is None


def test_refetch_refuses_while_a_fetch_is_running(tmp_path):
    import tools.radar_fetch as rf
    old_db(tmp_path, a=("avatar", 200, 200))
    lock, net = rf._try_lock(tmp_path), Net({})
    try:
        assert refetch(tmp_path, net) == 3 and net.sent == []
    finally:
        lock.close()


def test_daily_fetch_does_not_retry_old_covers(tmp_path):
    old_db(tmp_path, agent=("avatar", 200, 200))
    db, net = radar.connect(tmp_path / "radar.db"), Net({})
    radar_media.attach(db, [gh_raw()], tmp_path / "radar_media", day=DAY, get=net)
    db.close()
    assert net.sent == []


def test_new_item_cut_short_is_left_for_a_later_refetch(tmp_path):
    row, _ = pick(tmp_path, "![s](s.png)", {"s.png": TimeoutError("timed out")})
    assert size(row) == ("avatar", 200, 200) and row["cover_rule"] is None
    assert refetch(tmp_path, Net({API_README: readme_api("![s](s.png)"), RAW + "s.png": png(1600, 900)})) == 0
    assert size(covers(tmp_path)["agent"]) == ("readme", 1600, 900)


def test_command_line_takes_exactly_one_job(tmp_path):
    import tools.radar_fetch as rf
    assert rf.main(["--refetch-covers", "--data-dir", str(tmp_path)]) == 1  # 没有库：报错，不新建
    assert not (tmp_path / "radar.db").exists()
    for argv in ([], ["--refetch-covers", "--board", "all"]):
        with pytest.raises(SystemExit):
            rf.main(argv)


def test_gh_tells_no_readme_from_no_connection(monkeypatch):
    import subprocess
    import tools.radar_fetch as rf
    url = "https://api.github.com/repos/a/b/readme"

    def gh(stderr):
        monkeypatch.setattr(rf.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=stderr))
        with pytest.raises(radar_media.MediaError) as e:
            rf.media_get_gh(url)
        return isinstance(e.value, radar_media.Unreachable)

    assert not gh(b"gh: Not Found (HTTP 404)")
    assert gh(b"gh: API rate limit exceeded (HTTP 403)") and gh(b"error connecting to api.github.com")


def test_database_from_before_opens_and_gains_the_column(tmp_path):
    path = tmp_path / "radar.db"
    db = sqlite3.connect(path)
    db.executescript(radar.SCHEMA)
    for col, typ in radar.MEDIA_COLUMNS:
        if col != "cover_rule":
            db.execute(f"ALTER TABLE items ADD COLUMN {col} {typ}")
    db.execute("INSERT INTO items(id, source, title, url, first_seen, cover_file) VALUES('gh:a/b', 'github', 'a/b', 'u', ?, 'x.png')", (DAY,))
    db.commit()
    db.close()
    for _ in range(2):
        db = radar.connect(path)
        assert (_row(db, "gh:a/b")["cover_file"], _row(db, "gh:a/b")["cover_rule"]) == ("x.png", None)
        db.close()
