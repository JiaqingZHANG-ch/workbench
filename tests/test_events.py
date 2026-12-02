import asyncio
import os
import threading

from workbench import api, events
from workbench.config import Config


def cfg(tmp_path):
    return Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "courses",
                  tmp_path / "w.db", "V", map_progress_json=tmp_path / "map.json")


def bump(p, text):
    p.write_text(text, encoding="utf-8")
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))  # 同一秒内改两次也要看得出来


def test_snapshot_detects_review_edit(tmp_path):
    c = cfg(tmp_path)
    f = c.courses_dir / "PPD" / "复习进度.md"
    f.parent.mkdir(parents=True)
    f.write_text("- [ ] a\n", encoding="utf-8")
    old = events.snapshot(c)
    bump(f, "- [x] a\n")
    assert events.changed(old, events.snapshot(c)) == {"review"}


def test_snapshot_detects_new_course_file(tmp_path):
    c = cfg(tmp_path)
    c.courses_dir.mkdir()
    old = events.snapshot(c)
    (c.courses_dir / "EGG").mkdir()
    (c.courses_dir / "EGG" / "复习进度.md").write_text("- [ ] b\n", encoding="utf-8")
    assert events.changed(old, events.snapshot(c)) == {"review"}


def test_snapshot_missing_files_ok(tmp_path):
    c = cfg(tmp_path)
    s = events.snapshot(c)
    assert set(s) == {"schedule", "review", "gym", "map", "log", "web"}
    assert events.changed(s, events.snapshot(c)) == set()
    bump(c.map_progress_json, "{}")
    assert events.changed(s, events.snapshot(c)) == {"map"}
    s = events.snapshot(c)
    from workbench import route
    bump(route.path(c), "# 路线")
    assert events.changed(s, events.snapshot(c)) == {"map"}


def test_publish_reaches_subscriber():
    async def go():
        q = events.subscribe()
        try:
            await asyncio.to_thread(events.publish, "gym")  # 写接口在线程池里调
            return await asyncio.wait_for(q.get(), 1)
        finally:
            events.unsubscribe(q)
    assert asyncio.run(go()) == "gym"


def test_watch_survives_stuck_snapshot(tmp_path, monkeypatch):
    c, gate, calls, real = cfg(tmp_path), threading.Event(), [], events.snapshot

    def slow(x):
        calls.append(1)
        if len(calls) == 1:
            gate.wait(5)  # 第一次卡住，像 U: 盘一时没响应
        return real(x)
    monkeypatch.setattr(events, "snapshot", slow)

    async def go():
        task = asyncio.create_task(events.watch(lambda: c, every=0.01, timeout=0.05))
        await asyncio.sleep(0.3)
        stuck = len(calls)  # 卡着的时候不另开线程
        gate.set()
        await asyncio.sleep(0.2)
        task.cancel()
        return stuck, len(calls)
    stuck, after = asyncio.run(go())
    assert stuck == 1 and after > 1


def test_stream_sends_event_and_stops_on_disconnect():
    async def go():
        out, gone = [], asyncio.Event()

        async def receive():
            await gone.wait()
            return {"type": "http.disconnect"}

        async def send(m):
            out.append(m)
            body = m.get("body", b"")
            if body.startswith(b":"):  # 开头那行注释：已经订阅上了
                events.publish("review")
            elif b"review" in body:
                gone.set()

        scope = {"type": "http", "asgi": {"version": "3.0", "spec_version": "2.3"}, "http_version": "1.1",
                 "method": "GET", "path": "/api/events", "raw_path": b"/api/events", "query_string": b"",
                 "headers": [], "scheme": "http", "server": ("t", 80), "client": ("t", 1), "root_path": ""}
        await asyncio.wait_for(api.app(scope, receive, send), 2)
        return out
    out = asyncio.run(go())
    assert dict(out[0]["headers"])[b"content-type"].startswith(b"text/event-stream")
    assert b'data: {"kind": "review"}\n\n' in b"".join(m.get("body", b"") for m in out)
    assert not events._subs  # 断开后不再占着订阅


def test_web_version_changes_with_page_code_but_not_mock(tmp_path):
    (tmp_path / "_mock").mkdir()
    (tmp_path / "app.js").write_text("a")
    v1 = events.web_version(tmp_path)
    (tmp_path / "_mock" / "x.json").write_text("{}")
    assert events.web_version(tmp_path) == v1
    (tmp_path / "app.js").write_text("ab")
    assert events.web_version(tmp_path) != v1


def test_version_api_answers(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    r = TestClient(api.app).get("/api/version")
    assert r.status_code == 200 and len(r.json()["web"]) == 12
