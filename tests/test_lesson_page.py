"""课程页里的图文讲解页：接口、响应头、字体跨源，以及真浏览器里的隔离和高度。课文全是编的。"""
import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from test_check import requires_browser
from test_lessons import QUIZ, cfg, note, put  # noqa: F401 -- cfg 是夹具
from test_testmode import home, proxy, serve  # noqa: F401 -- home、proxy 是夹具
from workbench import api, lessons, testmode

ROOT = Path(__file__).resolve().parents[1]
HTML = "<!doctype html><p>编的图文页</p>"
STRICT = ["sandbox allow-scripts", "default-src 'none'", "connect-src 'none'", "form-action 'none'", "base-uri 'none'",
          "script-src 'self' 'unsafe-inline'", "style-src 'self' 'unsafe-inline'", "font-src 'self'", "img-src 'self' data:"]


def put_page(c, lid="w2d1", html=HTML):
    d = lessons.notes_dir(c) / "图解"
    d.mkdir(exist_ok=True)
    (d / f"{lid}.html").write_text(html, encoding="utf-8")


@pytest.fixture
def client(cfg, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lessons, "load_config", lambda: cfg)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    return TestClient(api.app)


def test_page_served_with_own_csp(cfg, client):  # noqa: F811
    put_page(cfg)
    r = client.get("/api/lesson/w2d1/page")
    assert r.status_code == 200 and r.text == HTML
    assert r.headers["content-type"].startswith("text/html")
    assert [x.strip() for x in r.headers["content-security-policy"].split(";")] == STRICT


def test_test_mode_never_loosens_a_response_own_csp(cfg, client, monkeypatch):  # noqa: F811
    put_page(cfg)
    monkeypatch.setattr(testmode, "on", lambda: True)
    own, *rest = client.get("/api/lesson/w2d1/page").headers["content-security-policy"].split(", ")
    assert [x.strip() for x in own.split(";")] == STRICT
    assert client.get("/api/version").headers["content-security-policy"] == rest[0]  # 别的响应照旧，只有测试模式那一份
    assert rest[0].startswith("default-src 'self' ")


@pytest.mark.parametrize("lid", ["w2d2", "..", "%2e%2e", "..%2Fw2d1", "a%2Fw2d1", "a/w2d1", "*", "w2d*", "?2d1", "%3F2d1", "..%5Cw2d1",
                                 "W2D1", "w2d1.html", "w2d1%0A", "w2d1%00", "课", "nul"])
def test_page_404(cfg, client, lid):  # noqa: F811
    put_page(cfg)
    (lessons.notes_dir(cfg) / "w2d1.html").write_text("图解外面的", encoding="utf-8")
    assert client.get(f"/api/lesson/{lid}/page").status_code == 404


def test_page_must_stay_inside_folder(cfg, client, monkeypatch):  # noqa: F811
    put_page(cfg)
    put_page(cfg, "w2d3")
    real = Path.resolve  # Windows 普通账号建不了符号链接：假装 w2d3.html 是个指到外面的链接
    monkeypatch.setattr(Path, "resolve", lambda p, *a, **k: cfg.map_progress_json.parent / "outside.html" if p.name == "w2d3.html" else real(p, *a, **k))
    assert client.get("/api/lesson/w2d1/page").status_code == 200
    assert client.get("/api/lesson/w2d3/page").status_code == 404


def test_lesson_says_whether_it_has_page(cfg, client):  # noqa: F811
    put(cfg, note())
    assert client.get("/api/lesson/w2d1").json()["page"] is False
    put_page(cfg)
    assert client.get("/api/lesson/w2d1").json()["page"] is True


def test_only_fonts_are_cross_origin(client):
    acao = "access-control-allow-origin"
    assert client.get("/fonts/noto-serif-sc/4.woff2").headers[acao] == "*"
    for path in ("/api/version", "/fonts/noto-serif-sc.css", "/fonts/noto-serif-sc/OFL.txt", "/app.js", "/"):
        assert acao not in client.get(path).headers, path


# 图文页里的脚本：三样越权都试一遍，字体加载一遍，结果发给父页面（测试在父页面里收着）；收到 grow / raw 就变高或乱报高度
PROBE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<link rel="stylesheet" href="/fonts/noto-serif-sc.css"><link rel="stylesheet" href="/lesson-page.css"></head>
<body><h2>编的标题</h2><div id="box" style="height:300px"></div><div style="height:20vw"></div><button id="b">按一下</button>
<script>
const say = (k, v) => parent.postMessage({ probe: k, v }, '*');
const attempt = async (k, f) => { try { await f(); say(k, 'ok'); } catch (e) { say(k, 'blocked:' + e.name); } };
attempt('fetch', () => fetch('/api/route'));
attempt('parent', () => parent.document.body);
attempt('storage', () => localStorage.length);
attempt('font', async () => { const f = await document.fonts.load("700 20px 'Noto Serif SC'", '编'); if (!f.length || f.some(x => x.status !== 'loaded')) throw Error(); });
document.getElementById('b').onclick = () => say('click', 1);
addEventListener('message', e => {
  if ('grow' in e.data) document.getElementById('box').style.height = e.data.grow + 'px';
  if ('raw' in e.data) parent.postMessage({ lessonHeight: e.data.raw }, '*');
});
</script><script src="/lesson-page.js"></script></body></html>"""
# 照课文件的样子只引两个公共文件。行高用 normal：换了字体高度一定变。问一声就报正文多高、字体到了几片
SLOW = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><link rel="stylesheet" href="/lesson-page.css"></head>
<body><p style="font:40px/normal 'LXGW WenKai',monospace">编的纸条<br>编的纸条<br>编的纸条<br>编的纸条</p>
<script>
addEventListener('message', () => parent.postMessage({ probe: 'body', v: [Math.ceil(document.body.getBoundingClientRect().height),
  [...document.fonts].filter(f => f.status === 'loaded').length] }, '*'));
</script><script src="/lesson-page.js"></script></body></html>"""


@pytest.mark.browser
@requires_browser
def test_browser_isolation_height_and_fallback(home, proxy):  # noqa: F811
    root = home / "bench" / "vault" / "map" / "AI学习课"
    d = root / "专题"
    d.mkdir(parents=True)
    (d / "_topic.md").write_text("---\nline: t\nname: 编的专题\n---\n", encoding="utf-8")
    j = lambda x: "```json\n" + json.dumps(x, ensure_ascii=False) + "\n```"  # noqa: E731
    upgraded = f"\n## 破冰预测\n{j(QUIZ[0])}\n\n## 费曼反诘\n{j({'q': '讲讲', 'rubric': ['甲', '乙'], 'ref': '参考'})}\n"
    for lid in ("good", "silent", "plain", "slow"):
        (d / f"{lid}.md").write_text(note(lid) + upgraded, encoding="utf-8")
    for lid in ("old", "old-silent"):
        (d / f"{lid}.md").write_text(note(lid), encoding="utf-8")
    pages = root / "图解"
    pages.mkdir()
    for lid in ("good", "old"):
        (pages / f"{lid}.html").write_text(PROBE, encoding="utf-8")
    for lid in ("silent", "old-silent"):
        (pages / f"{lid}.html").write_text(HTML, encoding="utf-8")  # 不报高度
    (pages / "slow.html").write_text(SLOW, encoding="utf-8")
    with serve(home, proxy) as base:
        p = subprocess.run(["node", str(ROOT / "tests" / "lesson_page_browser.mjs"), base], capture_output=True, text=True,
                           encoding="utf-8", timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
