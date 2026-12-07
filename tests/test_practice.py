from workbench import practice


def make(root, slug="01-改一句", body="def f():\n    return 1\n", test="from m import f\n\ndef test_f():\n    assert f() == 2\n"):
    d = root / slug
    (d / ".原样").mkdir(parents=True)
    (d / "任务.md").write_text("# 改一句\n课: w3d1\n难度: 1\n\n1. 打开 m.py\n2. 把 1 改成 2\n", encoding="utf-8")
    for p in (d / "m.py", d / ".原样" / "m.py"):
        p.write_text(body, encoding="utf-8")
    (d / "test_check.py").write_text(test, encoding="utf-8")
    return d


def test_list_reads_task_and_files(tmp_path):
    make(tmp_path)
    (tmp_path / "不是练习.txt").write_text("x", encoding="utf-8")
    [x] = practice.list_all(tmp_path, {})
    assert x["id"] == "01-改一句" and x["title"] == "改一句" and x["lesson"] == "w3d1" and x["level"] == 1
    assert x["steps"] == ["打开 m.py", "把 1 改成 2"]
    assert x["files"] == ["m.py"] and x["done"] is None


def test_check_fails_then_passes_and_reset_restores(tmp_path):
    d = make(tmp_path)
    r = practice.check(tmp_path, "01-改一句")
    assert r["ok"] is False and "assert" in r["out"] and r["why"].startswith("assert 1 == 2")
    (d / "m.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    assert practice.check(tmp_path, "01-改一句")["ok"] is True
    assert not (d / "__pycache__").exists() and not (d / ".pytest_cache").exists()
    practice.reset(tmp_path, "01-改一句")
    assert (d / "m.py").read_text(encoding="utf-8") == "def f():\n    return 1\n"


def test_unknown_or_escaping_id_rejected(tmp_path):
    make(tmp_path)
    for bad in ("../x", "nope", ".原样"):
        try:
            practice.check(tmp_path, bad)
        except KeyError:
            continue
        raise AssertionError(bad)


def test_api_records_done_only_when_green(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    from workbench.config import Config
    d = make(tmp_path / "场")
    c = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", practice_dir=tmp_path / "场", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: c)
    t = TestClient(api.app)
    assert t.post("/api/practice/01-改一句/check").json()["ok"] is False
    assert t.get("/api/practice").json()[0]["done"] is None
    (d / "m.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    assert t.post("/api/practice/01-改一句/check").json()["ok"] is True
    assert t.get("/api/practice").json()[0]["done"]
    assert t.post("/api/practice/..%2Fx/check").status_code != 200
    assert t.post("/api/practice/01-改一句/open/nope.py").status_code == 404
    assert t.post("/api/practice/01-改一句/open/test_check.py").status_code == 404


def test_explain_section_is_separate_from_steps(tmp_path):
    d = make(tmp_path)
    (d / "任务.md").write_text("# 改一句\n课: m1\n\n1. 打开\n2. 改\n\n## 讲给我听\n1. 为什么要改\n2. 改成什么\n", encoding="utf-8")
    [x] = practice.list_all(tmp_path, {})
    assert x["steps"] == ["打开", "改"] and x["explain"] == ["为什么要改", "改成什么"] and x["lesson"] == "m1"


def test_text_files_are_listed_too(tmp_path):
    d = make(tmp_path)
    (d / "对话.md").write_text("x", encoding="utf-8")
    (d / ".原样" / "对话.md").write_text("x", encoding="utf-8")
    assert practice.list_all(tmp_path, {})[0]["files"] == ["m.py", "对话.md"]
    assert practice.path_of(tmp_path, "01-改一句", "对话.md").name == "对话.md"
    try:
        practice.path_of(tmp_path, "01-改一句", "任务.md")
    except KeyError:
        pass
    else:
        raise AssertionError("任务.md 不是要改的文件")


def test_list_sorts_by_week_number_not_text(tmp_path):
    for s in ("w10d1-x", "w3d2-x", "w3d10-x", "m1-x", "01-x"):
        make(tmp_path, s)
    assert [x["id"] for x in practice.list_all(tmp_path, {})] == ["01-x", "m1-x", "w3d2-x", "w3d10-x", "w10d1-x"]


def test_help_sections_keep_indent(tmp_path):
    d = make(tmp_path)
    (d / "任务.md").write_text("# 加总\n难度: 1\n\n1. 写 total_minutes\n\n## 提示\n1. 先设 total = 0\n\n"
                               "## 半截代码\n1. for m in minutes:\n2.     total = ___\n\n## 答案\n1. total = 0\n2. for m in minutes:\n"
                               "3.     total = total + m\n4. return total\n", encoding="utf-8")
    [x] = practice.list_all(tmp_path, {})
    assert x["steps"] == ["写 total_minutes"] and x["explain"] == []
    assert x["hints"] == ["先设 total = 0"]
    assert x["half"] == ["for m in minutes:", "    total = ___"]
    assert x["answer"][2] == "    total = total + m"


def test_redo_after_three_days(tmp_path):
    from datetime import date
    make(tmp_path, "x")
    pick = lambda peek, d: practice.list_all(tmp_path, {}, peek, date(2026, 11, d))[0]
    assert pick({"x": "2026-11-24"}, 27)["redo"] is True
    assert pick({"x": "2026-11-24"}, 26)["redo"] is False
    x = pick({}, 27)
    assert x["peeked"] is None and x["redo"] is False


def _client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    from workbench.config import Config
    d = make(tmp_path / "场")
    c = Config(tmp_path / "s.json", tmp_path, tmp_path / "m.html", tmp_path, tmp_path / "w.db", "V", practice_dir=tmp_path / "场", map_progress_json=tmp_path / "mp.json")
    monkeypatch.setattr(api, "load_config", lambda: c)
    return TestClient(api.app), d, tmp_path / "practice-peek.json"


def test_api_peek_rules(tmp_path, monkeypatch):
    import json
    from datetime import date
    t, d, pf = _client(tmp_path, monkeypatch)
    today = date.today().isoformat()
    assert t.post("/api/practice/01-改一句/peek").json()["peeked"] == today  # 没做对过：记
    pf.write_text(json.dumps({"01-改一句": "2026-01-01"}), encoding="utf-8")
    t.post("/api/practice/01-改一句/peek")
    assert json.loads(pf.read_text(encoding="utf-8"))["01-改一句"] == today  # 重写期间又看：重新计时
    pf.unlink()
    (d / "m.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    assert t.post("/api/practice/01-改一句/check").json()["ok"] is True
    assert t.post("/api/practice/01-改一句/peek").json()["peeked"] is None  # 自己做对后对照答案：不记
    assert not pf.exists()
    pf.write_text("{坏的", encoding="utf-8")
    assert t.get("/api/practice").status_code == 200
    assert t.post("/api/practice/nope/peek").status_code == 404


def test_api_check_clears_peek_only_when_due(tmp_path, monkeypatch):
    import json
    from datetime import date
    t, d, pf = _client(tmp_path, monkeypatch)
    (d / "m.py").write_text("def f():\n    return 2\n", encoding="utf-8")
    pf.write_text(json.dumps({"01-改一句": date.today().isoformat()}), encoding="utf-8")
    assert t.post("/api/practice/01-改一句/check").json()["ok"] is True
    assert "01-改一句" in json.loads(pf.read_text(encoding="utf-8"))  # 当天看完马上写对：不算
    assert t.get("/api/practice").json()[0]["redo"] is False
    pf.write_text(json.dumps({"01-改一句": "2026-01-01"}), encoding="utf-8")
    assert t.get("/api/practice").json()[0]["redo"] is True
    assert t.post("/api/practice/01-改一句/check").json()["ok"] is True
    assert json.loads(pf.read_text(encoding="utf-8")) == {}  # 满 3 天又写对：清掉


def test_why_survives_forced_color(tmp_path, monkeypatch):
    # 有的终端 / 预览环境会设 FORCE_COLOR，pytest 就在 E 行前面加颜色码，「报错说」会变空
    monkeypatch.setenv("FORCE_COLOR", "1")
    make(tmp_path)
    assert practice.check(tmp_path, "01-改一句")["why"].startswith("assert 1 == 2")


def test_open_file_uses_vscode_for_py_and_falls_back_for_txt(tmp_path, monkeypatch):
    d = make(tmp_path)
    (d / "note.txt").write_text("hi", encoding="utf-8")
    calls = []
    monkeypatch.setattr(practice, "_find_vscode", lambda: r"C:\VSCode\Code.exe")
    monkeypatch.setattr(practice, "_desktop_name", lambda: "Default")
    monkeypatch.setattr(practice.subprocess, "Popen", lambda args: calls.append(("popen", args)))
    monkeypatch.setattr(practice.os, "startfile", lambda p: calls.append(("startfile", str(p))), raising=False)
    r = practice.open_file(d / "m.py")
    assert r["via"] == "vscode" and r["vscode_url"].startswith("vscode://file/")
    assert calls == [("popen", [r"C:\VSCode\Code.exe", "-r", str(d / "m.py")])]
    calls.clear()
    monkeypatch.setattr(practice, "_desktop_name", lambda: "exebox-hidden")
    r2 = practice.open_file(d / "m.py")
    assert r2["via"] == "url" and r2["vscode_url"].startswith("vscode://file/")
    assert calls == []
    assert practice.open_file(d / "note.txt") == {"via": "default"}
    assert calls == [("startfile", str(d / "note.txt"))]
    calls.clear()
    monkeypatch.setattr(practice, "_find_vscode", lambda: None)
    assert practice.open_file(d / "m.py") == {"via": "default"}
    assert calls == [("startfile", str(d / "m.py"))]
