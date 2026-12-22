"""健身教练：在页面上填 key。先试再存，只许在这台电脑上填，key 不从任何地方漏出去。全用编的 key。"""
import json

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient
from gym_fake_claude import FakeClaude

from workbench import api, config, testmode
from workbench.config import Config
from workbench.gym import body, coach

OLD, NEW = "sk-ant-old-1111111111", "sk-ant-new-2222222222"  # 编的
HERE = {"base_url": "http://127.0.0.1:8790", "client": ("127.0.0.1", 5000)}
URL = "/api/gym/coach/key"


@pytest.fixture
def pc(tmp_path, monkeypatch):
    cfg = Config(tmp_path / "s.json", tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V")
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    env = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", env)
    return TestClient(api.app, **HERE), env, body.connect(cfg.db_path)


@pytest.fixture
def claude(monkeypatch):
    def use(*answers):
        f = FakeClaude(*answers)
        monkeypatch.setattr(coach, "_client", f.client)
        return f
    return use


@pytest.fixture(autouse=True)
def nothing_leaks(pc, capfd, caplog, tmp_path):
    """每条测试跑完都查一遍：输出、日志、库、.env 以外的文件里都没有填进去的 key。"""
    caplog.set_level(0)
    yield
    pc[2].close()
    seen = "".join(capfd.readouterr()) + caplog.text
    files = b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file() and f.name != ".env")
    for k in (OLD, NEW):
        assert k not in seen and k.encode() not in files


def fill(c, key, **kw):
    r = c.post(URL, json={"key": key}, **kw)
    assert NEW not in r.text and OLD not in r.text and "2222" not in r.text
    return r


@pytest.mark.parametrize("bom,nl", [(b"", b"\n"), (b"\xef\xbb\xbf", b"\r\n")])
def test_good_key_is_saved_and_only_its_line_changes(pc, claude, bom, nl):
    c, env, _ = pc
    lines = ["# 注释 = 不动".encode(), b"OTHER = 'a=b' ", b"", b"ANTHROPIC_API_KEY=" + OLD.encode(), b"LAST=z"]
    env.write_bytes(bom + nl.join(lines))
    f = claude({})
    out = fill(c, f"  {NEW}\n").json()  # 首尾空白是粘贴带进来的
    assert out == {"ok": True, "shadowed": False, "text": "已存好、能用"}
    lines[3] = b"ANTHROPIC_API_KEY=" + NEW.encode()
    assert env.read_bytes() == bom + nl.join(lines)
    assert f.paths == ["/v1/models"]  # 只用列模型的接口试，不发训练记录
    key = c.get("/api/gym/coach").json()["key"]
    assert key == {"saved": True, "ok": True, "here": True}  # 马上生效，也不返回 key 的任何一段


@pytest.mark.parametrize("old", [None, b"OTHER=1", b"#ANTHROPIC_API_KEY=x\n"])
def test_first_key_is_appended(pc, claude, old):
    c, env, _ = pc
    if old is not None:
        env.write_bytes(old)
    claude({})
    assert fill(c, NEW).json()["ok"]
    head = b"" if old is None else old.rstrip(b"\n") + b"\n"
    assert env.read_bytes() == head + b"ANTHROPIC_API_KEY=" + NEW.encode() + b"\n"


DOWN = [
    ((401, "authentication_error"), "bad_key", "这个 key 不对，检查一下有没有少粘一截"),
    (httpx2.ConnectError("no net"), "offline", "没连上，没法试，所以还没存"),
    (httpx2.ReadTimeout("slow"), "offline", "没连上，没法试，所以还没存"),
    ((500, "api_error"), "offline", "没连上，没法试，所以还没存"),
    ((402, "billing_error"), "no_credit", "key 是对的，但没有额度了"),
]


@pytest.mark.parametrize("fail,state,text", DOWN)
def test_failed_try_keeps_the_old_key(pc, claude, fail, state, text):
    c, env, _ = pc
    was = f"A=1\nANTHROPIC_API_KEY={OLD}\n".encode()
    env.write_bytes(was)
    claude(fail)
    assert fill(c, NEW).json() == {"ok": False, "state": state, "text": text}
    assert env.read_bytes() == was
    assert c.get("/api/gym/coach").json()["key"]["ok"] is not False  # 试坏的是新的，不能说旧的坏了


@pytest.mark.parametrize("bad", ["", "   ", f"{NEW}\nOTHER=evil", f"{NEW}\r{NEW}", f"{NEW} x", f'"{NEW}"', NEW + "\u2028A=1", "短"])
def test_bad_shape_is_refused_before_any_request(pc, claude, bad):
    c, env, _ = pc
    env.write_bytes(b"A=1\n")
    f = claude()
    assert fill(c, bad).json()["state"] == "bad_key"
    assert env.read_bytes() == b"A=1\n" and f.paths == []


@pytest.mark.parametrize("body", [f'{{"key": ["{NEW}"]}}', f'{{"kye": "{NEW}"}}', f'"{NEW}"', f'{{"key": "{NEW}', NEW, b"\xff" + NEW.encode()])
def test_malformed_body_is_not_echoed(pc, claude, body):
    c, env, _ = pc
    f = claude()
    r = c.post(URL, content=body, headers={"content-type": "application/json"})
    assert r.status_code == 400 and r.json() == {"detail": "没收到 key"}
    assert not env.exists() and f.paths == []


@pytest.mark.parametrize("host,peer,headers", [
    ("127.0.0.1:8790", "127.0.0.1", {"X-Forwarded-Host": "pc.example.ts.net"}),  # 伪造 Host，但带着转发头
    ("localhost:8790", "127.0.0.1", {"X-Forwarded-For": "100.64.0.9"}),
    ("127.0.0.1:8790", "127.0.0.1", {"X-Forwarded-Proto": "https"}),
    ("127.0.0.1:8790", "127.0.0.1", {"Tailscale-User-Login": "x"}),
    ("127.0.0.1:8790", "127.0.0.1", {"Forwarded": "for=100.64.0.9"}),
    ("pc.example.ts.net", "127.0.0.1", {}),
    ("127.0.0.1.evil.example", "127.0.0.1", {}),
    ("127.0.0.1:8790", "100.64.0.9", {}),  # 直接从别的机器连进来
])
def test_only_this_pc_can_fill(pc, claude, host, peer, headers):
    _, env, _ = pc
    f = claude()
    c = TestClient(api.app, base_url="http://127.0.0.1:8790", client=(peer, 5000), headers={"Host": host, **headers})
    r = c.post(URL, json={"key": NEW})
    assert r.status_code in (400, 403) and NEW not in r.text
    assert not env.exists() and f.paths == []
    got = c.get("/api/gym/coach")
    assert got.status_code != 200 or got.json()["key"]["here"] is False


def test_other_site_in_the_browser_cannot_fill(pc, claude):
    c, env, _ = pc
    f = claude()
    r = c.post(URL, content=json.dumps({"key": NEW}), headers={"Origin": "https://evil.example", "Content-Type": "text/plain"})
    assert r.status_code == 403 and not env.exists() and f.paths == []


def test_env_var_wins_and_we_say_so(pc, claude, monkeypatch):
    c, env, _ = pc
    monkeypatch.setenv(coach.KEY, OLD)
    monkeypatch.setattr(coach, "_key", lambda: config.env(coach.KEY))
    claude({})
    out = fill(c, NEW).json()
    assert out["ok"] and out["shadowed"] and "旧 key" in out["text"] and "已存好、能用" not in out["text"]


def test_test_mode_neither_tries_nor_writes(pc, claude, monkeypatch):
    c, env, _ = pc
    monkeypatch.setattr(testmode, "on", lambda: True)
    f = claude()
    assert fill(c, NEW).json()["ok"] is False
    assert not env.exists() and f.paths == []


def test_write_failure_keeps_old_and_says_so(pc, claude, monkeypatch):
    c, env, _ = pc
    env.write_bytes(b"A=1\n")
    claude({})

    def full(*a):
        raise OSError(f"disk full {NEW}")
    monkeypatch.setattr(coach, "_write_atomic", full)
    out = fill(c, NEW).json()
    assert not out["ok"] and "没写进" in out["text"] and env.read_bytes() == b"A=1\n"


def test_key_error_later_is_not_logged_with_the_key(pc, claude):
    """SDK 报错的正文里就算带着 key，也只记错误类型。"""
    c, env, _ = pc
    env.write_text(f"{coach.KEY}={NEW}\n", encoding="utf-8")
    claude(anthropic.APIConnectionError(message=f"bad header {NEW}", request=httpx2.Request("POST", "https://x")))
    r = c.post("/api/gym/coach", json={"text": "今天有点累"})
    assert r.json()["status"] == "offline" and NEW not in r.text


def test_env_is_on_disk_before_it_replaces_the_old_one(pc, claude, monkeypatch):
    """.env 里还有别的密钥：先落盘再换名，拔盘断电也不会换上一个空文件。"""
    import os
    c, env, _ = pc
    env.write_bytes(b"OTHER=1\n")
    calls, fsync, replace = [], os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (calls.append(("fsync", os.fstat(fd).st_size)), fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (calls.append(("replace", os.stat(a).st_size)), replace(a, b))[1])
    claude({})
    assert fill(c, NEW).json()["ok"]
    size = env.stat().st_size
    assert calls == [("fsync", size), ("replace", size)]
