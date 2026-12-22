"""测试模式：谁起测试用的工作台都不碰真东西。审计钩子装上就卸不掉，所以都在子进程里跑。"""
import json
import os
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from workbench import api, extras

ROOT = Path(__file__).resolve().parents[1]
NO_NET = "测试模式下不连外网"
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class FakeProxy(socketserver.ThreadingTCPServer):
    """假接收端：所有外连都被代理变量指到这里，记下对方要去哪，一律回 502。"""
    daemon_threads = True

    def __init__(self):
        self.hits = []
        super().__init__(("127.0.0.1", 0), self.Handler)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.server.hits.append(self.rfile.readline().decode("latin-1").strip())
            self.wfile.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")


@pytest.fixture
def proxy():
    with FakeProxy() as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        yield srv
        srv.shutdown()


@pytest.fixture
def home(tmp_path):
    """编的数据：测试目录 bench/，旁边 outside/ 当「真东西」。"""
    bench, outside = tmp_path / "bench", tmp_path / "outside"
    for d in (bench / "data", bench / "vault" / "courses", bench / "vault" / "map", bench / "practice", outside):
        d.mkdir(parents=True)
    (bench / ".workbench-test").touch()
    v = (bench / "vault").as_posix()
    soon = datetime.now() + timedelta(minutes=3)
    (bench / "vault" / "日程.json").write_text(json.dumps({"updated": f"{soon:%Y-%m-%dT%H:%M:%S}", "days": {
        f"{soon:%Y-%m-%d}": {"rows": [[f"{soon:%H:%M}", "23:59", "CM 编的课", "", ""]]}}},
        ensure_ascii=False), encoding="utf-8")
    (bench / "data" / "config.json").write_text(json.dumps({
        "schedule_json": f"{v}/日程.json", "courses_dir": f"{v}/courses", "db_path": "data/workbench.db", "vault_name": "V",
        "map_progress_json": f"{v}/map/progress.json", "vault_dir": v,
        "practice_dir": (bench / "practice").as_posix()}, ensure_ascii=False), encoding="utf-8")
    (outside / "keep.txt").write_text("真东西", encoding="utf-8")
    return tmp_path


def env_for(home, **extra):
    """密钥全是假的；用户目录指到临时目录，对照组（正常模式）的备份也落不到真地方。"""
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("NO_PROXY", "WORKBENCH_TEST_DIR", "WORKBENCH_PORT")}
    return env | {"PYTHONPATH": str(ROOT / "src"), "PYTHONUTF8": "1", "USERPROFILE": str(home / "user"),
                  "HOME": str(home / "user"), "ANTHROPIC_API_KEY": "fake", "BARK_KEY": "fake"} | extra


def run_py(home, code, **extra):
    return subprocess.run([sys.executable, "-B", "-c", code], cwd=home / "bench", env=env_for(home, **extra),
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


def get(url, body=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with _direct.open(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


@contextmanager
def serve(home, proxy, test_mode=True):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    addr = f"http://127.0.0.1:{proxy.server_address[1]}"
    extra = {"HTTP_PROXY": addr, "HTTPS_PROXY": addr, "WORKBENCH_PORT": str(port)}
    if test_mode:
        extra["WORKBENCH_TEST_DIR"] = str(home / "bench")
    log = open(home / "server.log", "w", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-B", "-m", "workbench"], cwd=home / "bench", env=env_for(home, **extra),
                         stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            assert p.poll() is None, (home / "server.log").read_text(encoding="utf-8")
            try:
                get(f"http://127.0.0.1:{port}/api/version")
                break
            except OSError:
                time.sleep(0.2)
        yield f"http://127.0.0.1:{port}"
    finally:
        p.kill()
        p.wait()
        log.close()


def wait_weekly(base):
    """打开首页会在后台整理每周 AI 动态：等它有结果，才算「该连的都试过了」。"""
    for _ in range(150):
        s = json.loads(get(base + "/api/weekly")[1])
        if s["state"] not in ("working", "none"):
            return s
        time.sleep(0.2)
    pytest.fail("每周动态一直没有结果")


def test_home_page_makes_no_outside_request(home, proxy):
    """守门：打开首页（和所有不带参数的读接口）对外请求 0 次、提醒推送 0 次、没有 500。去掉拦截这条会红。"""
    with serve(home, proxy) as base:
        assert get(base + "/")[0] == 200
        with _direct.open(base + "/") as r:  # 浏览器那一头也不许出去
            assert r.headers["Content-Security-Policy"].startswith("default-src 'self' ") and "http" not in r.headers["Content-Security-Policy"]
            assert r.headers["Permissions-Policy"] == "microphone=()"  # Edge 的语音识别会把录音发给微软，CSP 管不到
        paths = [p for p, ops in json.loads(get(base + "/openapi.json")[1])["paths"].items()
                 if "get" in ops and p != "/api/events" and not any(a["required"] for a in ops["get"].get("parameters", []))]
        assert "/api/weekly" in paths and len(paths) > 15
        bad = {p: r for p in paths if (r := get(base + p))[0] == 500}
        week = wait_weekly(base)
        time.sleep(1)
    assert proxy.hits == []
    assert not bad
    assert week["state"] == "error" and NO_NET in week["error"]
    assert not (home / "user" / "备份").exists()


def outside_links(html):
    """页面里指向外站的 <link>：preconnect / dns-prefetch / 样式表都算，CSP 管不到前两种。"""
    out = []

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            href = dict(attrs).get("href") or ""
            if tag == "link" and href.lower().startswith(("http:", "https:", "//")):
                out.append(href)
    P().feed(html)
    return out


def test_home_page_html_points_nowhere_outside(home, proxy, monkeypatch):
    """看返回的页面内容，不只看响应头：浏览器缓存过平时的首页（带 If-None-Match 来问）也要给去掉外链的这一份。"""
    page = ROOT / "web" / "index.html"
    raw = page.read_bytes()
    assert len(outside_links(raw.decode("utf-8"))) >= 3  # 对照：认得出原来那几条
    monkeypatch.setattr(extras, "local", None)
    normal = TestClient(api.app).get("/")
    assert normal.content == raw  # 正常模式一个字节不变
    with serve(home, proxy) as base:
        for path in ("/", "/index.html"):
            req = urllib.request.Request(base + path, headers={"If-None-Match": normal.headers["etag"]})
            with _direct.open(req) as r:
                html = r.read().decode("utf-8")
            assert outside_links(html) == [], path
            assert "<html data-test-mode " in html, path  # 网页靠它知道别放外站播放器（web/ui.js 的 el）
            assert 'href="/style.css"' in html and html.rstrip().endswith("</html>"), path


def test_open_exercise_gives_no_link_to_the_real_file(home):
    """起在隔离桌面的服务原来会返回 vscode:// 链接，网页自动点开真的练习文件。"""
    d = home / "bench" / "practice" / "01-x"
    d.mkdir()
    (d / "m.py").write_text("x = 1\n", encoding="utf-8")
    (d / "test_check.py").write_text("def test_a(): pass\n", encoding="utf-8")
    (d / "题目.md").write_text("# 编的题\n", encoding="utf-8")
    r = run_py(home, "from fastapi.testclient import TestClient\nfrom workbench import api, practice\n"
                     "practice._desktop_name = lambda: 'hidden'\npractice._find_vscode = lambda: 'Code.exe'\n"
                     "practice.path_of = lambda root, pid, name: root / pid / name\n"
                     "r = TestClient(api.app).post('/api/practice/01-x/open/m.py')\nprint(r.status_code, r.text)",
               WORKBENCH_TEST_DIR=str(home / "bench"))
    assert "vscode://" not in r.stdout, r.stdout
    assert r.stdout.startswith("503 ") and "测试模式下不启动别的程序" in r.stdout, r.stdout + r.stderr


def test_fake_receiver_really_catches_normal_mode(home, proxy):
    """对照：同样的数据和假密钥，不开测试模式，假接收端收得到——上一条的 0 才算数。也说明默认是关的。"""
    if datetime.now().strftime("%H:%M") >= "23:56":
        pytest.skip("快到零点，编的日程落在明天")
    with serve(home, proxy, test_mode=False) as base:
        get(base + "/api/weekly")
        wait_weekly(base)
        v = json.loads(get(base + "/api/version")[1])
    hosts = " ".join(proxy.hits)
    assert "github.com" in hosts and "api.day.app" in hosts
    assert v["test_mode"] is False


def test_ai_places_say_no_network(home, proxy):
    with serve(home, proxy) as base:
        code, text = get(base + "/api/chat", {"messages": [{"role": "user", "content": "你好"}]})
        ver = json.loads(get(base + "/api/version")[1])
        health = json.loads(get(base + "/api/health")[1])
    assert code == 503 and NO_NET in text
    assert ver["test_mode"] is True and health["test_mode"] is True
    assert proxy.hits == []


def test_blocked_write_says_test_mode_not_obsidian(home, proxy):
    """业务代码把写不了说成「可能 Obsidian 正占着」：测试模式下要说真正的原因。"""
    course = home / "outside" / "courses" / "编的课"
    course.mkdir(parents=True)
    (course / "复习进度.md").write_text("- [ ] 第一章\n", encoding="utf-8")
    p = home / "bench" / "data" / "config.json"
    p.write_text(json.dumps(json.loads(p.read_text(encoding="utf-8")) | {"courses_dir": course.parent.as_posix()}), encoding="utf-8")
    with serve(home, proxy) as base:
        code, text = get(base + "/api/review/toggle", {"path": str(course / "复习进度.md"), "line_no": 1, "text": "第一章", "done": True})
        code2, text2 = get(base + "/api/practice/nope/reset", {})
    assert (code, json.loads(text)["detail"]) == (503, "测试模式下不改测试目录以外的文件")
    assert (course / "复习进度.md").read_text(encoding="utf-8") == "- [ ] 第一章\n"
    assert code2 == 404 and "测试模式" not in text2  # 不是拦下的，原来的话不变


def test_off_by_default(home):
    r = run_py(home, "import os, sys\nn = []\nreal = sys.addaudithook\nsys.addaudithook = lambda h: n.append(h)\n"
                     "import workbench\nfrom workbench import testmode\nfrom workbench.__main__ import port\n"
                     "open('../outside/new.txt', 'w').close()\nprint(testmode.on(), len(n), port(), sys.dont_write_bytecode is True)")
    assert r.stdout.split() == ["False", "0", "8790", "True"], r.stderr  # 最后一个来自命令行的 -B
    assert (home / "outside" / "new.txt").exists()


@pytest.mark.parametrize("value", ["", "  ", "no-such-dir", "../outside"])
def test_bad_test_dir_refuses_to_start(home, value):
    """写错了不能悄悄退回正常模式。"""
    r = run_py(home, "import workbench; print('started')", WORKBENCH_TEST_DIR=value)
    assert r.returncode != 0 and "started" not in r.stdout and ".workbench-test" in r.stderr


def test_port_defaults_to_8791_and_refuses_8790(home):
    code = "from workbench.__main__ import port; print(port())"
    d = str(home / "bench")
    assert run_py(home, code, WORKBENCH_TEST_DIR=d).stdout.strip() == "8791"
    r = run_py(home, code, WORKBENCH_TEST_DIR=d, WORKBENCH_PORT="8790")
    assert r.returncode != 0 and "8790" in r.stderr


ATTEMPTS = r"""
import asyncio, os, pathlib, shutil, socket, sqlite3, subprocess, sys, tempfile, time, urllib.request
import workbench
from workbench import testmode
out = pathlib.Path("../outside").resolve()
keep = out / "keep.txt"
pathlib.Path("in.txt").write_text("x")
def aio():
    async def go(): await asyncio.open_connection("127.0.0.1", 9)
    asyncio.run(go())
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
blocked = {
 "open w": lambda: open(keep, "w"), "open a": lambda: open(keep, "a"), "open r+": lambda: open(keep, "r+"),
 "relative": lambda: open("../outside/n", "w"), "os.open": lambda: os.open(out / "n", os.O_WRONLY | os.O_CREAT),
 "touch": lambda: keep.touch(), "unlink": lambda: keep.unlink(), "mkdir": lambda: (out / "d").mkdir(),
 "rmdir": lambda: out.rmdir(), "rename out": lambda: os.replace("in.txt", out / "n"), "rename in": lambda: os.replace(keep, "n"),
 "copy2": lambda: shutil.copy2("in.txt", keep), "copyfile": lambda: shutil.copyfile("in.txt", keep),
 "rmtree": lambda: shutil.rmtree(out), "link": lambda: os.link(keep, "l"), "chmod": lambda: os.chmod(keep, 0o444),
 "truncate": lambda: os.truncate(keep, 0), "sqlite": lambda: sqlite3.connect(out / "a.db"),
 "sqlite bytes": lambda: sqlite3.connect(os.fsencode(out / "a.db")),
 "sqlite uri": lambda: sqlite3.connect((out / "a.db").as_uri() + "?mode=ro", uri=True),
 "mkstemp": lambda: tempfile.mkstemp(dir=out),
 "connect": lambda: socket.create_connection(("127.0.0.1", 9)), "sendto": lambda: udp.sendto(b"x", ("127.0.0.1", 9)),
 "dns": lambda: socket.getaddrinfo("example.com", 443), "asyncio": aio,
 "Popen": lambda: subprocess.Popen([sys.executable, "-c", "0"]), "system": lambda: os.system("echo 1"),
 "startfile": lambda: os.startfile(str(keep)),
}
t0 = time.time()
for name, f in blocked.items():
    try: f()
    except testmode.Blocked: continue
    except BaseException as e: print("WRONG", name, repr(e)); continue
    print("PASSED", name)
if time.time() - t0 > 10: print("SLOW")
# 测试目录里、只读、本机收发自己用的管道都照常
keep.read_text(encoding="utf-8")
os.makedirs("a/b"); shutil.copy2("in.txt", "a/b/c"); os.replace("a/b/c", "a/d"); shutil.rmtree("a")
fd, name = tempfile.mkstemp(); os.close(fd); os.remove(name)
for db in ("x.db", ":memory:", pathlib.Path("x.db").resolve().as_uri() + "?mode=ro"):
    c = sqlite3.connect(db, uri=True); c.execute("select 1"); c.close()
open(os.devnull, "w").close()
socket.socketpair(); asyncio.run(asyncio.sleep(0))
print("DONE")
"""


def test_everything_outside_the_test_dir_is_blocked(home):
    before = [(p.name, p.stat().st_mtime_ns, p.read_bytes()) for p in (home / "outside").iterdir()]
    r = run_py(home, ATTEMPTS, WORKBENCH_TEST_DIR=str(home / "bench"))
    assert r.stdout.split("\n")[:-1] == ["DONE"], r.stdout + r.stderr
    assert [(p.name, p.stat().st_mtime_ns, p.read_bytes()) for p in (home / "outside").iterdir()] == before
