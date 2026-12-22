"""一屏检查（tools/check_one_screen.mjs）的浏览器测试：假页面跑真脚本。"""
import pytest

from test_check import _run_one_screen, _serve_dynamic, requires_browser

PAGE = """<!doctype html><title>工作台</title><meta name="viewport" content="width=device-width">
<div id="side"></div><main id="app"></main><script>document.querySelector('#app').innerHTML = '<p>好</p>';%s</script>"""


def _check(page, *extra):
    srv, url, _ = _serve_dynamic(lambda _path, _idx: (200, page.encode(), {}))
    try:
        return _run_one_screen(url, settle_ms=200, extra_args=list(extra))
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.browser
@requires_browser
def test_i18n_missing_post_is_not_a_failure():
    """页面定时上报缺词的 POST 照样被拦（浏览器里失败），但不算页面不过。"""
    r = _check(PAGE % "fetch('/api/i18n/missing', {method: 'POST'}).then(() => document.body.style.height = '9000px', () => {})")
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.mark.browser
@requires_browser
def test_other_posts_still_fail():
    paths = ["/api/plan", "/api/i18n/missing/x"]
    r = _check(PAGE % "".join(f"fetch('{p}', {{method: 'POST'}}).catch(() => {{}});" for p in paths))
    assert r.returncode == 1, r.stdout + r.stderr
    assert all(f"{p}\n" in r.stdout for p in paths), r.stdout
    assert "拦截非 GET 请求 POST" in r.stdout


def test_radar_domains_redirect_is_not_followed(monkeypatch):
    """测试服把接口跳转到别处（可能是正式工作台）时不跟过去读。不给浏览器：问完接口就因为找不到浏览器停下。"""
    monkeypatch.setenv("ONE_SCREEN_BROWSER", "")
    other, other_url, other_hits = _serve_dynamic(lambda _path, _idx: (200, b'{"domains": []}', {}))
    asked = []

    def handler(path, _idx):
        asked.append(path)
        return (302, b"", {"Location": other_url + path}) if path.startswith("/api/") else (200, PAGE.encode(), {})

    srv, url, _ = _serve_dynamic(handler)
    try:
        r = _run_one_screen(url, extra_args=["--extra", "#/radar"])
        assert "/api/radar/domains" in asked, r.stdout + r.stderr
        assert other_hits["count"] == 0
    finally:
        for s in (srv, other):
            s.shutdown()
            s.server_close()
