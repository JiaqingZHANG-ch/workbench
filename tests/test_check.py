from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest


def _load_check_module():
    path = Path(__file__).resolve().parents[1] / "tools" / "check.py"
    spec = importlib.util.spec_from_file_location("workbench_tools_check", path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def _find_browser() -> str | None:
    if "ONE_SCREEN_BROWSER" in os.environ:
        p = os.environ["ONE_SCREEN_BROWSER"].strip()
        return p if p and os.path.exists(p) else None
    for p in (
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "C:/Program Files/Google/Chrome/Application/chrome.exe",
    ):
        if os.path.exists(p):
            return p
    return None


HAS_BROWSER = _find_browser() is not None
requires_browser = pytest.mark.skipif(
    not HAS_BROWSER,
    reason="本机未找到 Edge/Chrome 浏览器，跳过浏览器测试",
)

check = _load_check_module()
REPO_ROOT = Path(__file__).resolve().parents[1]
WB_HEAD = '<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>工作台</title><nav id="side"></nav>'


def _make_git_repo(tmp_path: Path, branch: str = "french-rules"):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-b", branch)
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.com")
    (tmp_path / "web").mkdir()
    (tmp_path / "src").mkdir()
    (tmp_path / "web" / "index.html").write_text("<h1>hi</h1>\n", encoding="utf-8")
    (tmp_path / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-m", "init")
    return git


def _serve_dynamic(handler_fn, *, content_type: str = "text/html; charset=utf-8"):
    """Start a local ephemeral-port HTTP server driven by handler_fn(path, call_index) -> (status, body, headers)."""
    lock = threading.Lock()
    state = {"count": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            with lock:
                state["count"] += 1
                idx = state["count"]
            status, body, headers = handler_fn(self.path, idx)
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if "Content-Type" not in (headers or {}):
                self.send_header("Content-Type", content_type)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", state


def _serve_once(status: int, body: bytes, headers: dict[str, str] | None = None, *, content_type: str = "text/html; charset=utf-8"):
    srv, url, _state = _serve_dynamic(lambda _path, _idx: (status, body, headers or {}), content_type=content_type)
    return srv, url


def _run_one_screen(
    url: str,
    *,
    render_wait_ms: int = 2500,
    settle_ms: int = 100,
    font_origins: str = "",
    extra_args: list[str] | None = None,
):
    env = {
        **os.environ,
        "ONE_SCREEN_SETTLE_MS": str(settle_ms),
        "ONE_SCREEN_RENDER_WAIT_MS": str(render_wait_ms),
        "ONE_SCREEN_FONT_ORIGINS": font_origins,
    }
    return subprocess.run(
        ["node", str(REPO_ROOT / "tools" / "check_one_screen.mjs"), url, "--only", "", *(extra_args or [])],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=60,
    )


# --- Verdict & formatting ---


def test_evaluate_all_pass():
    results = [
        check.CheckResult("pytest", "pass", required=True),
        check.CheckResult("node a.test.mjs", "pass", required=True),
        check.CheckResult("doctor", "pass", required=True),
    ]
    code, summary = check.evaluate(results)
    assert code == check.EXIT_OK == 0
    assert summary == "结论：通过"


def test_evaluate_optional_skip_still_passes():
    results = [
        check.CheckResult("pytest", "pass", required=True),
        check.CheckResult("doctor", "skip", required=False, reason="没有 data/config.json"),
    ]
    code, summary = check.evaluate(results)
    assert code == check.EXIT_OK == 0
    assert summary.startswith("结论：通过")
    assert "doctor" in summary


def test_evaluate_required_skip_fails_with_distinct_code():
    results = [
        check.CheckResult("pytest", "pass", required=True),
        check.CheckResult("doctor", "skip", required=False, reason="没有 data/config.json"),
        check.CheckResult("一屏检查", "skip", required=True, reason="测试服没开"),
    ]
    code, summary = check.evaluate(results)
    assert code == check.EXIT_REQUIRED_SKIP
    assert code != 0
    assert code != check.EXIT_FAIL
    assert "未通过" in summary
    assert "一屏检查" in summary


def test_evaluate_failure_takes_precedence():
    results = [
        check.CheckResult("pytest", "fail", required=True, detail="1 failed"),
        check.CheckResult("一屏检查", "skip", required=True, reason="测试服没开"),
    ]
    code, summary = check.evaluate(results)
    assert code == check.EXIT_FAIL
    assert code != 0
    assert "未通过" in summary
    assert "pytest" in summary
    assert "一屏检查" in summary


def test_format_result_lines():
    assert check.format_result(check.CheckResult("pytest", "pass")) == "✓ pytest"
    assert (
        check.format_result(check.CheckResult("一屏检查", "skip", required=True, reason="测试服没开"))
        == "SKIP 一屏检查：测试服没开"
    )
    assert check.format_result(check.CheckResult("pytest", "fail", detail="boom")) == "✗ pytest\nboom"


# --- URL normalization, 8790, credentials redaction, spaces/Chinese, only-when-web-changed ---


def test_normalize_test_url_accepts_and_normalizes():
    url, err = check.normalize_test_url("  HTTP://LOCALHOST:8791/  ")
    assert err == ""
    assert url == "http://localhost:8791"

    url2, err2 = check.normalize_test_url("http://127.0.0.1:8791/")
    assert err2 == ""
    assert url2 == "http://127.0.0.1:8791"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8790",
        "  HTTP://LOCALHOST:8790/  ",
        "http://example.com:8791",
        "http://192.168.1.10:8791",
        "ftp://127.0.0.1:8791",
        "http://127.0.0.1:8791/a b",
        "http://127.0.0.1:8791/中文",
        "",
        "   ",
    ],
)
def test_normalize_test_url_rejects_8790_and_invalid(bad_url):
    url, err = check.normalize_test_url(bad_url)
    assert url is None
    assert err != ""


def test_credentials_rejected_without_leaking_password(tmp_path):
    (tmp_path / "tests").mkdir()
    secret = "SuperSecretPwd99"
    for raw in (
        f"http://alice:{secret}@127.0.0.1:8791",
        f"ftp://alice:{secret}@evil.example:8791",
        f"http://alice:{secret}@127.0.0.1:8790",
    ):
        url, err = check.normalize_test_url(raw)
        assert url is None
        assert err == "地址含账号密码，已拒绝"
        assert secret not in err
        assert "alice" not in err

    results, code, summary, _notes = check.run_checks(
        str(tmp_path),
        test_url=f"http://alice:{secret}@127.0.0.1:8791",
        runner=lambda cmd, root, env, timeout=None: (0, ""),
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
    )
    rendered = "\n".join([*(check.format_result(r) for r in results), summary])
    assert code == check.EXIT_FAIL
    assert "地址含账号密码，已拒绝" in rendered
    assert secret not in rendered
    assert "alice" not in rendered

    r = subprocess.run(
        ["node", str(REPO_ROOT / "tools" / "check_one_screen.mjs"), f"http://alice:{secret}@127.0.0.1:8791"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r.returncode == 2
    assert secret not in (r.stdout + r.stderr)
    assert "地址含账号密码" in (r.stdout + r.stderr)


def test_chinese_and_space_url_never_crashes_and_keeps_summary(tmp_path):
    (tmp_path / "tests").mkdir()
    for bad in ("http://127.0.0.1:8791/中文路径", "http://127.0.0.1:8791/a b"):
        assert check.server_reachable(bad) is False
        results, code, summary, _notes = check.run_checks(
            str(tmp_path),
            test_url=bad,
            runner=lambda cmd, root, env, timeout=None: (0, ""),
            has_config=lambda: False,
            is_web_changed=lambda _root: True,
        )
        assert code == check.EXIT_FAIL
        assert any(r.name == "一屏检查" and r.status == "fail" for r in results)
        assert summary.startswith("结论：未通过")


def test_invalid_url_ignored_when_web_not_changed(tmp_path):
    (tmp_path / "tests").mkdir()
    results, code, summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8790",
        runner=lambda cmd, root, env, timeout=None: (0, ""),
        has_config=lambda: False,
        is_web_changed=lambda _root: False,
    )
    assert code == check.EXIT_OK
    assert not any(r.name == "一屏检查" for r in results)
    assert summary.startswith("结论：通过")


def test_run_checks_rejects_8790_without_connecting(tmp_path):
    (tmp_path / "tests").mkdir()
    probed = []
    cmds = []

    def runner(cmd, root, env, timeout=None):
        cmds.append(cmd)
        return 0, ""

    results, code, summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="  HTTP://127.0.0.1:8790/ ",
        runner=runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda u: probed.append(u) or True,
    )
    assert code == check.EXIT_FAIL
    assert probed == []
    assert not any("check_one_screen.mjs" in " ".join(c) for c in cmds)
    one_screen = next(r for r in results if r.name == "一屏检查")
    assert one_screen.status == "fail"
    assert "8790" in one_screen.detail
    assert "未通过" in summary


def test_run_checks_uses_single_normalized_url(tmp_path):
    (tmp_path / "tests").mkdir()
    probed = []
    one_screen_cmds = []

    def runner(cmd, root, env, timeout=None):
        if any("check_one_screen.mjs" in c for c in cmd):
            one_screen_cmds.append((cmd, timeout))
        return 0, ""

    results, code, _summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="  HTTP://LOCALHOST:8791/  ",
        runner=runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda u: probed.append(u) or True,
        one_screen_timeout=123,
    )
    assert code == check.EXIT_OK
    assert probed == ["http://localhost:8791"]
    assert len(one_screen_cmds) == 1
    assert one_screen_cmds[0][0][-1] == "http://localhost:8791"
    assert one_screen_cmds[0][1] == 123
    assert any(r.name == "一屏检查" and r.status == "pass" for r in results)

    # 默认一屏检查超时应为 120 秒（适配 done-check 钩子超时预算）
    assert check.ONE_SCREEN_TIMEOUT == 120
    default_cmds = []

    def default_runner(cmd, root, env, timeout=None):
        if any("check_one_screen.mjs" in c for c in cmd):
            default_cmds.append(timeout)
        return 0, ""

    _r2, code2, _s2, _n2 = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8791",
        runner=default_runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
    )
    assert code2 == check.EXIT_OK
    assert default_cmds == [120]


def test_check_one_screen_mjs_rejects_8790():
    r = subprocess.run(
        ["node", str(REPO_ROOT / "tools" / "check_one_screen.mjs"), "HTTP://127.0.0.1:8790/"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r.returncode == 2
    assert "8790" in (r.stderr + r.stdout)


# --- Browser tests (@pytest.mark.browser, local-only mock fonts, skip when browser missing) ---


@pytest.mark.browser
@requires_browser
def test_browser_origin_policy_local_fonts_allowed_external_and_8790_blocked():
    # 1a) 本地可控字体服务放行（不连外网 fonts.googleapis.com），请求确实到达且返回 200 -> 通过
    font_srv, font_url, font_state = _serve_dynamic(
        lambda _p, _i: (200, b"body { font-family: sans-serif; }", {"Content-Type": "text/css"}),
        content_type="text/css",
    )
    html_fonts = (
        f"<!doctype html><html><head>{WB_HEAD}"
        f'<link rel="stylesheet" href="{font_url}/font.css">'
        '</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<div>ok</div>';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_fonts, url_fonts = _serve_once(200, html_fonts)
    try:
        r = _run_one_screen(url_fonts, font_origins=font_url)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "全部一屏" in r.stdout
        assert font_state["count"] > 0
    finally:
        srv_fonts.shutdown()
        srv_fonts.server_close()
        font_srv.shutdown()
        font_srv.server_close()

    # 1b) 慢/失败字体不卡住 APP_READY 也不记 ✗
    slow_font_srv, slow_font_url, _ = _serve_dynamic(
        lambda _p, _i: (time.sleep(1.2), (500, b"", {}))[1],
        content_type="text/css",
    )
    html_slow_font = (
        f"<!doctype html><html><head>{WB_HEAD}"
        f'<link rel="stylesheet" href="{slow_font_url}/slow.css" media="print">'
        '</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<div>ok</div>';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_slow, url_slow = _serve_once(200, html_slow_font)
    try:
        r = _run_one_screen(url_slow, render_wait_ms=800, settle_ms=50, font_origins=slow_font_url)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "全部一屏" in r.stdout
    finally:
        srv_slow.shutdown()
        srv_slow.server_close()
        slow_font_srv.shutdown()
        slow_font_srv.server_close()

    # 2) 其他非放行外源域名被拦截并判 ✗
    html_ext = (
        f"<!doctype html><html><head>{WB_HEAD}</head><body><main id=\"app\"></main>"
        "<script>document.getElementById('app').innerHTML = '<img src=\"https://evil.example/a.png\">';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_ext, url_ext = _serve_once(200, html_ext)
    try:
        r = _run_one_screen(url_ext)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "拦截非测试服请求 https://evil.example" in r.stdout
    finally:
        srv_ext.shutdown()
        srv_ext.server_close()

    # 3) 8790 被拦截并判 ✗（绝不连向 8790）
    html_8790 = (
        f"<!doctype html><html><head>{WB_HEAD}</head><body><main id=\"app\"></main>"
        "<script>document.getElementById('app').innerHTML = '<img src=\"http://127.0.0.1:8790/api/version\">';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_8790, url_8790 = _serve_once(200, html_8790)
    try:
        r = _run_one_screen(url_8790)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "拦截非测试服请求 http://127.0.0.1:8790" in r.stdout
    finally:
        srv_8790.shutdown()
        srv_8790.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_late_external_request_during_measure_is_still_failed():
    # 测量开始时才触发的外源请求，仍需在全部测量结束后的汇总阶段判 ✗
    html_late = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>"
        "document.getElementById('app').innerHTML = '<div>ok</div>';"
        "setTimeout(() => { fetch('https://late-during-measure.example/ping').catch(() => {}); }, 120);"
        "</script></body></html>"
    ).encode("utf-8")
    srv, url = _serve_once(200, html_late)
    try:
        r = _run_one_screen(url, render_wait_ms=1500, settle_ms=80)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "拦截非测试服请求 https://late-during-measure.example" in r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_fail_note_and_wrong_hash_fail():
    # 1) web/ui.js:242 failNote（<p class="note">读不到...，稍后会自动再试</p>）判 ✗
    html_failnote = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<p class=\"note\">读不到日程，稍后会自动再试</p>';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_fn, url_fn = _serve_once(200, html_failnote)
    try:
        r = _run_one_screen(url_fn, render_wait_ms=1500, settle_ms=50)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "错误提示" in r.stdout
    finally:
        srv_fn.shutdown()
        srv_fn.server_close()

    # 2) 多元素页面中嵌入法语 failNote 也判 ✗
    html_fr_fn = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<div>card</div><p class=\"note\">Impossible de lire cette page, nouvel essai bientôt</p>';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_fr, url_fr = _serve_once(200, html_fr_fn)
    try:
        r = _run_one_screen(url_fr, render_wait_ms=1500, settle_ms=50)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "failNote" in r.stdout
    finally:
        srv_fr.shutdown()
        srv_fr.server_close()

    # 3) location.hash 偏离目标路由判 ✗
    html_wrong_hash = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<div>ok</div>'; location.hash = '#/wrong';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_wh, url_wh = _serve_once(200, html_wrong_hash)
    try:
        r = _run_one_screen(url_wh, render_wait_ms=1500, settle_ms=50)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "路由不符" in r.stdout
    finally:
        srv_wh.shutdown()
        srv_wh.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_empty_page_nav_error_and_pageerror_fail():
    # 1) 空页（#app 始终无子元素）-> 超时判 ✗
    html_empty = f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main></body></html>'.encode("utf-8")
    srv_empty, url_empty = _serve_once(200, html_empty)
    try:
        r = _run_one_screen(url_empty, render_wait_ms=700, settle_ms=50)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "等待应用渲染超时" in r.stdout
    finally:
        srv_empty.shutdown()
        srv_empty.server_close()

    # 2) 探测返回 200，导航时服务返回 500 -> 判 ✗
    def probe_ok_then_500(_path, idx):
        if idx == 1:
            return 200, html_empty, {}
        return 500, b"Internal Server Error", {}

    srv_500, url_500, _ = _serve_dynamic(probe_ok_then_500)
    try:
        r = _run_one_screen(url_500, render_wait_ms=700, settle_ms=50)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "HTTP 500" in r.stdout
    finally:
        srv_500.shutdown()
        srv_500.server_close()

    # 3) 页面抛出 pageerror -> 判 ✗
    html_err = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML='<div>ok</div>'; throw new Error('boom-pageerror');</script>"
        "</body></html>"
    ).encode("utf-8")
    srv_err, url_err = _serve_once(200, html_err)
    try:
        r = _run_one_screen(url_err, render_wait_ms=1500, settle_ms=100)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "pageerror" in r.stdout
    finally:
        srv_err.shutdown()
        srv_err.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_clipped_bottom_border_fails_transparent_and_borderless_pass():
    # 卡片 overflow:hidden 高 100px，里面的块下边超出 2px：在 4px 字形宽限之内，只有「看得见的下边框」被裁才判 ✗
    def page(inner_style: str) -> bytes:
        card = (
            '<div style="width:300px;height:100px;overflow:hidden;background:#fff">'
            f'<div style="box-sizing:border-box;height:100px;margin-top:2px;{inner_style}">卡片内容</div></div>'
        )
        return (
            f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
            f"<script>document.getElementById('app').innerHTML = '{card}';</script>"
            "</body></html>"
        ).encode("utf-8")

    cases = [
        ("border-bottom:1px solid #1C1917", 1),  # 可见下边框被裁 2px
        ("border-bottom:1px solid transparent", 0),  # 透明占位边框：仍给 4px 宽限
        ("", 0),  # 没有边框
    ]
    for style, want in cases:
        srv, url = _serve_once(200, page(style))
        try:
            r = _run_one_screen(url, render_wait_ms=1500, settle_ms=50)
            assert r.returncode == want, f"{style!r}: " + r.stdout + r.stderr
            assert ("卡片里被裁掉" in r.stdout) == bool(want), f"{style!r}: " + r.stdout
        finally:
            srv.shutdown()
            srv.server_close()


def test_font_origins_rejects_8790_and_non_local_and_check_py_strips_env(monkeypatch, tmp_path):
    # 1) 环境变量 ONE_SCREEN_FONT_ORIGINS 含 8790 或非本机 origin 时，check_one_screen.mjs 直接判 ✗ 并退出
    for bad_origin in ("http://127.0.0.1:8790", "http://localhost:8790", "https://evil.example"):
        r = subprocess.run(
            ["node", str(REPO_ROOT / "tools" / "check_one_screen.mjs"), "http://127.0.0.1:8791", "--only", ""],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "ONE_SCREEN_FONT_ORIGINS": bad_origin},
            timeout=15,
        )
        assert r.returncode != 0
        assert "✗" in (r.stdout + r.stderr)

    # 2) check.py 不会把 ONE_SCREEN_FONT_ORIGINS 透传给 check_one_screen.mjs
    (tmp_path / "tests").mkdir()
    monkeypatch.setenv("ONE_SCREEN_FONT_ORIGINS", "http://127.0.0.1:8790")
    seen_env = {}

    def capture_runner(cmd, root, env, timeout=None):
        if any("check_one_screen.mjs" in c for c in cmd):
            seen_env.update(env)
        return 0, ""

    _results, code, _summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8791",
        runner=capture_runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
    )
    assert code == check.EXIT_OK
    assert not any(k.upper() == "ONE_SCREEN_FONT_ORIGINS" for k in seen_env)


@pytest.mark.browser
@requires_browser
def test_browser_chinese_route_hash_passes():
    html_ok = (
        f'<!doctype html><html><head>{WB_HEAD}</head><body><main id="app"></main>'
        "<script>document.getElementById('app').innerHTML = '<div>课程页正常</div>';</script>"
        "</body></html>"
    ).encode("utf-8")
    srv, url = _serve_once(200, html_ok)
    try:
        r = _run_one_screen(url, extra_args=["--extra", "#/course?c=高等数学"])
        assert r.returncode == 0, r.stdout + r.stderr
        assert "✓ 电脑 1440×900  #/course?c=高等数学" in r.stdout
        assert "全部一屏" in r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


def _one_screen_page(body: str) -> bytes:
    return (
        f'<!doctype html><html><head>{WB_HEAD}</head><body style="margin:0"><main id="app"></main>'
        f"<script>document.getElementById('app').innerHTML = {json.dumps(body)};</script></body></html>"
    ).encode("utf-8")


@pytest.mark.browser
@requires_browser
def test_browser_clipped_squashed_and_overlapping_fail():
    # 首页 12-15 的三种问题：卡片底部被 overflow 裁掉、块被挤成 0 高、顶栏导航压住旁边的按钮
    body = (
        '<section class="card" style="height:80px;overflow:hidden"><p style="height:40px;margin:0">进度</p>'
        '<button class="next" style="display:block;height:60px">下一步</button></section>'
        '<div style="display:flex;flex-direction:column;height:60px"><div style="height:60px;flex:none">图</div>'
        '<ul class="fb" style="flex:1 1 0;min-height:0;margin:0;overflow:hidden"><li>反馈</li></ul></div>'
        '<div style="display:flex;width:200px"><nav class="nav" style="width:120px;height:30px"></nav>'
        '<button class="lang" style="width:80px;height:30px;margin-left:-30px">Français</button></div>'
        # 法语页 12-15：被挤矮的 flex:1 居中框，里面的气泡溢出框外压住上面的标签行（框本身没碰到）
        '<div style="display:flex;flex-direction:column;height:100px;width:200px"><div class="pills" style="height:30px;flex:none"></div>'
        '<div class="chat" style="flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center">'
        '<p style="height:90px;margin:0;flex:none">气泡</p></div></div>'
    )
    srv, url = _serve_once(200, _one_screen_page(body))
    try:
        r = _run_one_screen(url)
        assert r.returncode == 1, r.stdout + r.stderr
        assert "✗ 窄电脑 900×800  #/" in r.stdout
        assert "卡片里被裁掉 section.card 超出可见区 20px：button.next" in r.stdout
        assert "被挤成 0 高 ul.fb（里面 1 个元素看不见）" in r.stdout
        assert "互相压住 nav.nav 和 button.lang 重叠 30×30px" in r.stdout
        assert "互相压住 div.pills 和 div.chat 重叠 200×10px" in r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_short_laptop_and_text_line_clips_fail():
    # 12-15 漏报：1366×768 路线卡反馈第三行被裁半行，那时只量 1440×900 和 1280×800；
    # 另外框里只有文字（没有整块子元素）被裁掉一行也该报
    items = "".join(f'<li style="height:20px">反馈{i}</li>' for i in range(3))
    body = (
        "<style>@media (max-height:780px){.fb{height:50px}}</style>"
        f'<ul class="fb" style="overflow:hidden;margin:0;padding:0;list-style:none">{items}</ul>'
        f'<p class="goal" style="width:100px;height:30px;overflow:hidden;margin:0;font:16px/20px sans-serif">{"很长的一段目标文字" * 4}</p>'
        # 法语页 12-15：两行省略号的原句被 flex 挤到只剩一行高，第二行没了也没有省略号
        '<div style="display:flex;flex-direction:column;height:30px;overflow:hidden"><p class="fr" style="margin:0;width:100px;'
        f'font:16px/20px sans-serif;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden">{"phrase française " * 6}</p></div>'
    )
    srv, url = _serve_once(200, _one_screen_page(body))
    try:
        r = _run_one_screen(url)
        assert r.returncode == 1, r.stdout + r.stderr
        out = r.stdout
        short = out[out.index("✗ 电脑 1366×768  #/"):].split("\n✗ ")[0]
        assert "卡片里被裁掉 ul.fb 超出可见区 10px：li" in short
        assert "卡片里被裁掉 p.goal 超出可见区" in short and "p.goal 里的文字" in short
        assert "多行省略号被挤矮 p.fr：该露 2 行，只露 1 行" in short
        tall = out[out.index("电脑 1280×800  #/"):].split("\n✗ ")[0]
        assert "ul.fb" not in tall and "p.goal 里的文字" in tall
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_review_misses_fail():
    # 复审 12-15 指出的漏报：一边只剩 1–3.9px 的裁切框、带边框但内高为 0 的块、display:contents 里的兄弟重叠、
    # 被挤成 0 高的滚动框
    body = (
        '<div style="display:flex;flex-direction:column;height:42px"><div style="height:40px;flex:none">头</div>'
        '<ul class="thin" style="flex:1 1 0;min-height:0;overflow:hidden;margin:0"><li>第一条</li></ul></div>'
        '<div style="display:flex;flex-direction:column;height:20px"><div style="height:20px;flex:none">头</div>'
        '<div class="bord" style="flex:1 1 0;min-height:0;border-top:2px solid #000;overflow:hidden"><span>内容</span></div></div>'
        '<div style="display:flex;width:200px"><nav class="nv2" style="width:120px;height:30px"></nav>'
        '<div style="display:contents"><button class="b2" style="width:80px;height:30px;margin-left:-30px">X</button></div></div>'
        '<div style="display:flex;flex-direction:column;height:20px"><div style="height:20px;flex:none">头</div>'
        '<div class="log" style="flex:1 1 0;min-height:0;overflow-y:auto"><p>记录</p></div></div>'
    )
    srv, url = _serve_once(200, _one_screen_page(body))
    try:
        r = _run_one_screen(url)
        assert r.returncode == 1, r.stdout + r.stderr
        out = r.stdout
        assert "卡片里被裁掉 ul.thin 超出可见区" in out
        assert "被挤成 0 高 div.bord（里面 1 个元素看不见）" in out
        assert "互相压住 nav.nv2 和 button.b2 重叠 30×30px" in out
        assert "被挤成 0 高的滚动框 div.log 多出" in out
        # 新加的两种窄电脑都量到了
        assert "✗ 窄电脑 1180×800  #/" in out and "✗ 窄电脑 1024×768  #/" in out
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_review_false_alarms_pass():
    # 复审 12-15 指出的误报：空壳套空壳、只装着看不见 / 装饰 / 绝对定位东西的 0 高块，aria-hidden 装饰被裁或压住，
    # 局部滚动框里的内容超出外框，sticky 贴边盖住兄弟，入场动画还没走完，sr-only 顶栏；学习页手机档不量
    body = (
        "<style>@media (prefers-reduced-motion:no-preference){.slide{animation:sl 100s}}"
        "@keyframes sl{from{transform:translateX(-60px)}}</style>"
        '<div style="display:flex;flex-direction:column;height:20px"><div style="height:20px;flex:none">头</div>'
        '<div style="flex:1 1 0;min-height:0"><div><span></span></div></div>'
        '<div style="flex:1 1 0;min-height:0"><span style="visibility:hidden">藏</span></div>'
        '<div style="flex:1 1 0;min-height:0"><i aria-hidden="true">✦</i></div>'
        '<div style="flex:1 1 0;min-height:0;position:relative"><span style="position:absolute;top:0">浮层</span></div></div>'
        '<div style="height:60px;overflow:hidden"><div data-scroll-ok style="height:50px;overflow-y:auto">'
        '<p style="height:200px;margin:0">对话记录</p></div><i aria-hidden="true" style="display:block;height:30px">✦</i></div>'
        '<div style="display:flex;width:200px;margin-top:30px"><b style="width:120px">标题</b>'
        '<i aria-hidden="true" style="display:block;width:80px;margin-left:-40px">✦</i></div>'
        '<div style="height:80px;overflow-y:auto;width:200px"><div style="display:flex;flex-direction:column;height:80px">'
        '<div style="height:50px;flex:none">内容</div><button style="position:sticky;bottom:20px;height:30px;flex:none">完成这组</button></div></div>'
        '<div style="display:flex;width:200px"><b style="width:100px">左</b><b class="slide" style="width:100px">右</b></div>'
        # 电脑档顶栏的 sr-only 写法：1px 宽但 min-height 撑到 44px，标题被挤成竖排超出，读屏专用、看不见
        '<header style="display:flex;align-items:center;position:absolute;width:1px;height:1px;min-height:44px;'
        'overflow:hidden;clip-path:inset(50%)"><h1 style="margin:0;font-size:30px">本周计划</h1></header>'
    )
    srv, url = _serve_once(200, _one_screen_page(body))
    try:
        r = _run_one_screen(url, extra_args=["--extra", "#/learn"])
        assert r.returncode == 0, r.stdout + r.stderr
        assert "全部一屏" in r.stdout
        assert "✓ 窄电脑 1180×800  #/learn" in r.stdout and "✓ 窄电脑 1024×768  #/learn" in r.stdout
        assert "- 手机 390×844  #/learn  电脑专用页，手机不量" in r.stdout
        assert "- 矮手机 375×667  #/learn  电脑专用页，手机不量" in r.stdout
        assert "✓ 手机 390×844  #/" in r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_browser_intentional_clip_scroll_and_collapse_pass():
    # 不该报的：单行省略号、多行省略号、声明过的局部滚动、读屏专用 1px 框、display:none 收起、
    # 大字号行高 1 的字形多出几像素、空进度条、grid 里故意叠在同一格
    long = "很长很长的一段文字" * 8
    body = (
        f'<p style="width:120px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{long}</p>'
        f'<p style="width:120px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">{long}<b>结尾</b></p>'
        '<div data-scroll-ok style="height:40px;overflow-y:auto"><div style="height:200px">对话记录</div></div>'
        f'<span style="position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)">{long}</span>'
        '<div style="display:none"><p>收起的</p></div>'
        '<div style="overflow:hidden;font:800 40px/1 sans-serif">32</div>'
        '<i style="display:block;width:50px;height:0"></i>'
        '<div style="display:grid"><span style="grid-area:1/1">底</span><span style="grid-area:1/1">面</span></div>'
        # 多行省略号贴着裁切框底：被省略的行归它自己管，不算外框裁掉文字
        '<ul style="height:40px;overflow:hidden;margin:0;padding:0;list-style:none"><li><span style="display:-webkit-box;'
        f'-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;width:80px;font:14px/20px sans-serif">{long}</span></li></ul>'
        # 放不下的整条折到看不见的第二列（首页反馈列表的做法）
        '<ul style="display:flex;flex-flow:column wrap;height:50px;width:100px;overflow:hidden;margin:0;padding:0;list-style:none">'
        + "".join(f'<li style="width:100%;height:20px">第{i}条</li>' for i in range(3)) + "</ul>"
    )
    srv, url = _serve_once(200, _one_screen_page(body))
    try:
        r = _run_one_screen(url)
        assert r.returncode == 0, r.stdout + r.stderr
        assert "全部一屏" in r.stdout
    finally:
        srv.shutdown()
        srv.server_close()


# --- Blocker 4 & Blocker 5: upstream config distinction, french-rules local base, HEAD behind base ---


def test_detect_web_change_configured_upstream_unresolvable_does_not_fallback(tmp_path):
    # 存在 french-rules，分支也没改 web/，但显式配了指向不存在引用的上游 -> 不回退到 french-rules，判为改了 web/
    git = _make_git_repo(tmp_path, branch="french-rules")
    git("checkout", "-b", "feat/broken-up")
    (tmp_path / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")
    git("add", "src/app.py")
    git("commit", "-m", "src only")
    git("config", "branch.feat/broken-up.remote", "origin")
    git("config", "branch.feat/broken-up.merge", "refs/heads/does-not-exist")

    info = check.detect_web_change(str(tmp_path))
    assert info.changed is True
    assert "已配置上游" in info.reason
    assert "解析失败" in info.reason


def test_detect_web_change_upstream_merge_base_failure_does_not_fallback(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote)], check=True, capture_output=True)

    repo = tmp_path / "repo"
    repo.mkdir()
    git = _make_git_repo(repo, branch="french-rules")

    git("checkout", "--orphan", "orphan-up")
    (repo / "orphan.txt").write_text("hi\n", encoding="utf-8")
    git("add", "orphan.txt")
    git("commit", "-m", "orphan")
    git("remote", "add", "origin", str(remote))
    git("push", "-u", "origin", "orphan-up")

    git("checkout", "-b", "feat/work", "french-rules")
    (repo / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")
    git("add", "src/app.py")
    git("commit", "-m", "touch src")
    git("branch", "--set-upstream-to=origin/orphan-up", "feat/work")

    info = check.detect_web_change(str(repo))
    assert info.changed is True
    assert "@{upstream}" in info.reason
    assert "merge-base" in info.reason


def test_detect_web_change_detached_head_at_french_rules_treats_as_changed(tmp_path):
    git = _make_git_repo(tmp_path, branch="french-rules")
    git("checkout", "--detach", "french-rules")
    info = check.detect_web_change(str(tmp_path))
    assert info.changed is True
    assert "detached HEAD" in info.reason


def test_detect_web_change_head_behind_base_diffs_web_endpoints_only(tmp_path):
    # 1) HEAD 落后于 french-rules，但基线只在 src/ 前进，web/ 两端无差异 -> False
    r1 = tmp_path / "r1"
    r1.mkdir()
    git1 = _make_git_repo(r1, branch="french-rules")
    git1("checkout", "-b", "feat/behind-src", "french-rules")
    git1("checkout", "french-rules")
    (r1 / "src" / "app.py").write_text("x = 99\n", encoding="utf-8")
    git1("add", "src/app.py")
    git1("commit", "-m", "advance src only")
    git1("checkout", "feat/behind-src")
    info1 = check.detect_web_change(str(r1))
    assert info1.changed is False
    assert info1.reason == ""

    # 2) HEAD 落后于 french-rules，且基线在 web/ 前进，web/ 两端有差异 -> True
    r2 = tmp_path / "r2"
    r2.mkdir()
    git2 = _make_git_repo(r2, branch="french-rules")
    git2("checkout", "-b", "feat/behind-web", "french-rules")
    git2("checkout", "french-rules")
    (r2 / "web" / "index.html").write_text("<h1>v2</h1>\n", encoding="utf-8")
    git2("add", "web/index.html")
    git2("commit", "-m", "advance web")
    git2("checkout", "feat/behind-web")
    info2 = check.detect_web_change(str(r2))
    assert info2.changed is True


def test_detect_web_change_french_rules_no_upstream_checks_worktree_only(tmp_path):
    # 没有上游、当前就在 french-rules 上：干净工作区 -> False；有未提交 web/ 改动 -> True
    r1 = tmp_path / "r1"
    r1.mkdir()
    _make_git_repo(r1, branch="french-rules")
    info_clean = check.detect_web_change(str(r1))
    assert info_clean.changed is False
    assert info_clean.reason == ""

    (r1 / "web" / "index.html").write_text("<h1>dirty</h1>\n", encoding="utf-8")
    info_dirty = check.detect_web_change(str(r1))
    assert info_dirty.changed is True

    # 仅有 main、无 french-rules、无上游 -> 不悄悄改用 main，判为改了 web/
    r2 = tmp_path / "r2"
    r2.mkdir()
    git2 = _make_git_repo(r2, branch="main")
    git2("checkout", "-b", "feat/x")
    info2 = check.detect_web_change(str(r2))
    assert info2.changed is True
    assert "french-rules" in info2.reason


def test_detect_web_change_git_status_and_diff_failure_treats_as_changed(monkeypatch, tmp_path):
    def fail_status(_root, *args):
        if args and args[0] == "status":
            return subprocess.CompletedProcess(["git", *args], 128, "", "fatal: not a git repository")
        raise AssertionError(f"unexpected git call: {args}")

    monkeypatch.setattr(check, "_git", fail_status)
    info = check.detect_web_change(str(tmp_path))
    assert info.changed is True
    assert "git status 失败" in info.reason

    def fail_diff(_root, *args):
        if args[0] == "status":
            return subprocess.CompletedProcess(["git", *args], 0, "", "")
        if args[0] == "config":
            return subprocess.CompletedProcess(["git", *args], 1, "", "")
        if args[0] == "rev-parse" and args[-1] == "HEAD":
            return subprocess.CompletedProcess(["git", *args], 0, "headsha\n", "")
        if args[0] == "symbolic-ref":
            return subprocess.CompletedProcess(["git", *args], 0, "feat/x\n", "")
        if args[0] == "rev-parse":
            return subprocess.CompletedProcess(["git", *args], 0, "basesha\n", "")
        if args[0] == "merge-base":
            return subprocess.CompletedProcess(["git", *args], 0, "basesha\n", "")
        if args[0] == "diff":
            return subprocess.CompletedProcess(["git", *args], 128, "", "fatal: bad revision")
        return subprocess.CompletedProcess(["git", *args], 0, "", "")

    monkeypatch.setattr(check, "_git", fail_diff)
    info2 = check.detect_web_change(str(tmp_path))
    assert info2.changed is True
    assert "git diff 失败" in info2.reason


def test_detect_web_change_feature_branch_off_french_rules_and_uall(tmp_path):
    git = _make_git_repo(tmp_path, branch="french-rules")
    git("checkout", "-b", "feat/ui")
    (tmp_path / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")
    git("add", "src/app.py")
    git("commit", "-m", "src only")

    info = check.detect_web_change(str(tmp_path))
    assert info.changed is False
    assert info.reason == ""

    git("config", "status.showUntrackedFiles", "no")
    (tmp_path / "web" / "brand_new.js").write_text("export const x = 1;\n", encoding="utf-8")
    assert check.detect_web_change(str(tmp_path)).changed is True

    git("add", "web/brand_new.js")
    git("commit", "-m", "add web file")
    assert check.detect_web_change(str(tmp_path)).changed is True


# --- Strict probe (200 + workbench markers, no redirects) ---


def test_server_reachable_strict_probe_and_no_redirect():
    srv404, url404 = _serve_once(404, b"Not Found")
    try:
        assert check.server_reachable(url404) is False
        r = subprocess.run(
            ["node", str(REPO_ROOT / "tools" / "check_one_screen.mjs"), url404],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        assert r.returncode == 2
    finally:
        srv404.shutdown()
        srv404.server_close()

    srv_other, url_other = _serve_once(200, b"<html><title>Other</title><body>hi</body></html>")
    try:
        assert check.server_reachable(url_other) is False
    finally:
        srv_other.shutdown()
        srv_other.server_close()

    wb_html = '<title>工作台</title><nav id="side"></nav><main id="app"></main>'.encode("utf-8")
    srv_ok, url_ok = _serve_once(200, wb_html)
    try:
        assert check.server_reachable(url_ok) is True
        srv_redir, url_redir = _serve_once(302, b"", headers={"Location": url_ok})
        try:
            assert check.server_reachable(url_redir) is False
        finally:
            srv_redir.shutdown()
            srv_redir.server_close()
    finally:
        srv_ok.shutdown()
        srv_ok.server_close()


def test_run_checks_404_treated_as_server_down_skip_exit_2(tmp_path):
    (tmp_path / "tests").mkdir()
    srv404, url404 = _serve_once(404, b"Not Found")
    try:
        results, code, summary, _notes = check.run_checks(
            str(tmp_path),
            test_url=url404,
            runner=lambda cmd, root, env, timeout=None: (0, ""),
            has_config=lambda: False,
            is_web_changed=lambda _root: True,
        )
        assert code == check.EXIT_REQUIRED_SKIP == 2
        assert "SKIP 一屏检查：测试服没开" in [check.format_result(r) for r in results]
        assert "未通过" in summary
    finally:
        srv404.shutdown()
        srv404.server_close()


# --- Missing git/node & timeout process-tree cleanup ---


def test_run_checks_missing_node_marks_fail_and_keeps_summary(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "sample.test.mjs").write_text("", encoding="utf-8")

    def runner_with_missing_node(cmd, root, env, timeout=None):
        if cmd[0] == "node":
            return check._run_cmd(["definitely_missing_node_binary_xyz", *cmd[1:]], root, env, timeout=timeout)
        return 0, ""

    results, code, summary, _notes = check.run_checks(
        str(tmp_path),
        runner=runner_with_missing_node,
        has_config=lambda: False,
        is_web_changed=lambda _root: False,
    )
    assert code == check.EXIT_FAIL == 1
    assert any(r.name.startswith("pytest") and r.status == "pass" for r in results)
    node_res = next(r for r in results if r.name == "node sample.test.mjs")
    assert node_res.status == "fail"
    assert "找不到命令" in node_res.detail
    assert any(r.name == "doctor" and r.status == "skip" for r in results)
    assert summary.startswith("结论：未通过")


def test_run_checks_missing_git_marks_fail_and_keeps_summary(monkeypatch, tmp_path):
    (tmp_path / "tests").mkdir()

    def missing_git(*_args, **_kwargs):
        raise FileNotFoundError("git not found")

    monkeypatch.setattr(check, "_git", missing_git)
    results, code, summary, notes = check.run_checks(
        str(tmp_path),
        runner=lambda cmd, root, env, timeout=None: (0, ""),
        has_config=lambda: False,
        is_server_up=lambda _u: False,
    )
    assert code == check.EXIT_FAIL == 1
    assert any(r.name.startswith("pytest") and r.status == "pass" for r in results)
    git_res = next(r for r in results if r.name == "git（web/ 改动检测）")
    assert git_res.status == "fail"
    assert "git" in git_res.detail
    assert any("按改动 web/ 处理" in n for n in notes)
    assert any(r.name == "一屏检查" and r.status == "skip" for r in results)
    assert summary.startswith("结论：未通过")


def test_run_cmd_timeout_kills_process_tree(monkeypatch, tmp_path):
    killed = []
    real_kill = check._kill_process_tree

    def spy_kill(pid):
        killed.append(pid)
        real_kill(pid)

    monkeypatch.setattr(check, "_kill_process_tree", spy_kill)
    rc, detail = check._run_cmd(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        str(tmp_path),
        {},
        timeout=0.2,
    )
    assert rc == 1
    assert "超时" in detail
    assert len(killed) == 1 and isinstance(killed[0], int)


# --- Log truncation (normal keeps last 30; with ✗ keeps head ✗ + at least last 20) ---


def test_failure_tail_without_cross_keeps_last_30():
    lines = [f"line {i}" for i in range(50)]
    out = check._failure_tail("\n".join(lines))
    out_lines = out.splitlines()
    assert len(out_lines) == 30
    assert out_lines[0] == "line 20"
    assert out_lines[-1] == "line 49"


def test_failure_tail_with_cross_keeps_head_cross_and_at_least_20_tail_lines():
    lines = (
        ["✓ ok 0", "✗ 电脑 1440×900  #/learn", "    整页要往下滑 12px"]
        + [f"✓ ok {i}" for i in range(1, 50)]
        + [f"diag {i}" for i in range(20)]
    )
    out = check._failure_tail("\n".join(lines))
    out_lines = out.splitlines()
    assert "✗ 电脑 1440×900  #/learn" in out_lines
    assert "    整页要往下滑 12px" in out_lines
    assert "……（中间省略）……" in out_lines
    sep_idx = out_lines.index("……（中间省略）……")
    tail_part = out_lines[sep_idx + 1 :]
    assert len(tail_part) == 20
    assert tail_part[0] == "diag 0"
    assert tail_part[-1] == "diag 19"


# --- AGENTS.md constraints ---


def test_agents_md_constraints():
    p = REPO_ROOT / "AGENTS.md"
    raw = p.read_bytes()
    text = raw.decode("utf-8")
    lines = text.splitlines()
    assert len(lines) <= 30
    assert len(raw) <= 1536
    assert "PRODUCT.md" in text
    assert "DESIGN.md" in text
    assert "一屏例外" in text


# --- Feature inventory check integration & URL safety ---


def test_run_checks_invokes_feature_inventory_when_web_changed(monkeypatch, tmp_path):
    (tmp_path / "tests").mkdir()
    monkeypatch.setenv("ONE_SCREEN_FONT_ORIGINS", "http://127.0.0.1:8790")
    inv_cmds = []
    seen_env = {}

    def capture_runner(cmd, root, env, timeout=None):
        if any("feature_inventory.mjs" in c for c in cmd):
            inv_cmds.append((cmd, timeout))
            seen_env.update(env)
        return 0, ""

    results, code, _summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="  HTTP://LOCALHOST:8791/  ",
        runner=capture_runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
        one_screen_timeout=99,
    )
    assert code == check.EXIT_OK
    assert len(inv_cmds) == 1
    assert inv_cmds[0][0][-1] == "http://localhost:8791"
    assert inv_cmds[0][1] == 99
    assert not any(k.upper() == "ONE_SCREEN_FONT_ORIGINS" for k in seen_env)
    assert any(r.name == "功能清单检查" and r.status == "pass" for r in results)


def test_run_checks_feature_inventory_skipped_or_blocked_consistently(tmp_path):
    (tmp_path / "tests").mkdir()
    cmds = []

    def runner(cmd, root, env, timeout=None):
        cmds.append(cmd)
        return 0, ""

    # 1) web 未改 -> 不跑功能清单检查
    results_no_web, code_no_web, _, _ = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8790",
        runner=runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: False,
    )
    assert code_no_web == check.EXIT_OK
    assert not any(r.name == "功能清单检查" for r in results_no_web)

    # 2) 8790 -> 拒绝且不执行 feature_inventory.mjs
    results_8790, code_8790, _, _ = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8790",
        runner=runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
    )
    assert code_8790 == check.EXIT_FAIL
    assert not any("feature_inventory.mjs" in " ".join(c) for c in cmds)
    assert any(r.name == "功能清单检查" and r.status == "fail" and "8790" in r.detail for r in results_8790)

    # 3) 测试服未开 -> 必查 SKIP（退出码 2）
    results_down, code_down, _, _ = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8791",
        runner=runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: False,
    )
    assert code_down == check.EXIT_REQUIRED_SKIP
    assert any(r.name == "功能清单检查" and r.status == "skip" and r.required for r in results_down)


def test_feature_inventory_mjs_rejects_8790_credentials_and_404():
    r8790 = subprocess.run(
        ["node", str(REPO_ROOT / "tools" / "feature_inventory.mjs"), "HTTP://127.0.0.1:8790/"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert r8790.returncode == 2
    assert "8790" in (r8790.stderr + r8790.stdout)

    secret = "SecretInvPwd88"
    rcred = subprocess.run(
        ["node", str(REPO_ROOT / "tools" / "feature_inventory.mjs"), f"http://bob:{secret}@127.0.0.1:8791"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    assert rcred.returncode == 2
    assert secret not in (rcred.stdout + rcred.stderr)
    assert "地址含账号密码" in (rcred.stdout + rcred.stderr)

    srv404, url404 = _serve_once(404, b"Not Found")
    try:
        r404 = subprocess.run(
            ["node", str(REPO_ROOT / "tools" / "feature_inventory.mjs"), url404],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
        )
        assert r404.returncode == 2
    finally:
        srv404.shutdown()
        srv404.server_close()


def test_run_checks_feature_inventory_exit_3_is_required_skip(tmp_path):
    (tmp_path / "tests").mkdir()

    def skip_runner(cmd, root, env, timeout=None):
        if any("feature_inventory.mjs" in c for c in cmd):
            return 3, "SKIP 可选页：没配置，没验证"
        return 0, ""

    results, code, summary, _notes = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8791",
        runner=skip_runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
    )
    assert code == check.EXIT_REQUIRED_SKIP == 2
    inv = next(r for r in results if r.name == "功能清单检查")
    assert inv.status == "skip"
    assert inv.required is True
    assert inv.reason and f"SKIP 功能清单检查：{inv.reason}" in [check.format_result(r) for r in results]
    assert "未通过" in summary

    # 有没验证的 + 另一项失败时，失败优先（退出码 1）
    def fail_and_skip_runner(cmd, root, env, timeout=None):
        if any("check_one_screen.mjs" in c for c in cmd):
            return 1, "✗ 电脑 1440×900 #/"
        if any("feature_inventory.mjs" in c for c in cmd):
            return 3, "SKIP 可选页：没配置，没验证"
        return 0, ""

    _r2, code2, summary2, _n2 = check.run_checks(
        str(tmp_path),
        test_url="http://127.0.0.1:8791",
        runner=fail_and_skip_runner,
        has_config=lambda: False,
        is_web_changed=lambda _root: True,
        is_server_up=lambda _u: True,
    )
    assert code2 == check.EXIT_FAIL == 1
    assert "未通过" in summary2


# --- 分份：不开浏览器的同时跑，开浏览器的一个一个跑 ---


def _test_repo(tmp_path: Path, files: dict[str, str]) -> str:
    for name, text in files.items():
        p = tmp_path / "tests" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return str(tmp_path)


def _here(cmd: list[str]) -> list[str]:
    """uv run python → 当前解释器：临时目录里没有项目。"""
    return [sys.executable, *cmd[3:]] if cmd[:3] == ["uv", "run", "python"] else cmd


def test_steps_run_together_but_browser_steps_run_alone(tmp_path):
    root = _test_repo(tmp_path, {"x.test.mjs": "", "y.test.mjs": "",
                                 "z.test.mjs": "import { launchHeadlessBrowser } from '../tools/browser_helper.mjs'"})
    spans = {}

    def runner(cmd, root, env, timeout=None):
        start = time.monotonic()
        time.sleep(2 if cmd[-1].endswith(("x.test.mjs", "y.test.mjs")) else 0.1)
        spans[" ".join(cmd)] = (start, time.monotonic())
        return 0, ""

    start = time.monotonic()
    results, code, *_ = check.run_checks(root, runner=runner, has_config=lambda: True, is_web_changed=lambda _r: True,
                                         is_server_up=lambda _u: True)
    took = time.monotonic() - start
    assert took < 3.5, took
    assert code == 0 and len(spans) == len(results) == 8
    browser = [c for c in spans if c.endswith("-m browser") or any(n in c for n in ("z.test", "check_one_screen", "feature_inventory"))]
    assert len(browser) == 4
    for b in browser:
        for other in spans.keys() - {b}:
            assert spans[b][0] >= spans[other][1] or spans[b][1] <= spans[other][0], (b, other)
    assert all("秒）" in check.format_result(r) for r in results)


def test_every_test_lands_in_exactly_one_step(tmp_path):
    """真收集一遍比名单：新加的文件（子目录里的、别的命名）一定有一份跑到，也不会跑两遍。"""
    ok, web = "def test_x(): pass\n", "import pytest\n@pytest.mark.browser\ndef test_web(): pass\n"
    e2e = check.END_TO_END.split("::")[1]
    root = _test_repo(tmp_path, {
        **{f"test_{c}.py": ok for c in "abcdefg"}, "test_c.py": ok + web, "test_testmode.py": ok + web, "test_autostart.py": ok,
        "test_evals.py": ok + f"def {e2e}(): pass\n", "sub/test_deep.py": ok, "odd_test.py": ok,
        "n.test.mjs": "", "o.test.mjs": "", "p.test.mjs": "import '../tools/browser_helper.mjs'"})
    together, alone = check.split_steps(root)
    node = [cmd[-1] for _, cmd in together + alone if "--test" in cmd]
    assert sorted(map(os.path.basename, node)) == ["n.test.mjs", "o.test.mjs", "p.test.mjs"]

    def collect(cmd):
        out = subprocess.run([*_here(cmd), "--collect-only"], cwd=root, capture_output=True, text=True, encoding="utf-8", timeout=60).stdout
        return [line for line in out.splitlines() if "::" in line]

    everything = dict(check.build_base_steps(root))["pytest"]
    with ThreadPoolExecutor(4) as pool:
        full, *parts = pool.map(collect, [everything, *(cmd for _, cmd in together + alone if "pytest" in cmd)])
    assert len(full) == 15
    assert Counter(t for part in parts for t in part) == Counter(full)


def test_two_red_parts_are_both_reported_with_the_test_name(tmp_path):
    root = _test_repo(tmp_path, {"test_a.py": "def test_bad_a(): assert 0\n", "test_b.py": "def test_bad_b(): assert 0\n",
                                 "test_c.py": "import pytest\ndef test_ok(): pass\n@pytest.mark.browser\ndef test_web(): pass\n"})
    results, code, summary, _notes = check.run_checks(
        root, runner=lambda cmd, root, env, timeout=None: check._run_cmd(_here(cmd), root, env, timeout),
        has_config=lambda: False, is_web_changed=lambda _r: False)
    out = "\n".join(map(check.format_result, results))
    assert code == check.EXIT_FAIL
    assert "FAILED tests/test_a.py::test_bad_a" in out and "FAILED tests/test_b.py::test_bad_b" in out
    assert [r.name for r in results if r.status == "fail"] == ["pytest（第 1 份）", "pytest（第 2 份）"]
    assert "第 1 份" in summary and "第 2 份" in summary
