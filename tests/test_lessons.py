import json

import pytest

from workbench import lessons, map_sync
from workbench.config import Config

QUIZ = [{"q": f"题{i}", "c": ["甲", "乙", "丙"], "a": i % 3, "e": "因为"} for i in range(4)]


def note(lid="w2d1", quiz=QUIZ, fm_id=None, drop=None):
    parts = {
        "讲给十岁的你": "就像搭积木。",
        "流程图": "```mermaid\nflowchart TD\n  A[看报错] --> B[找行号]\n```",
        "AI 替你做了什么": "它读完整段报错。",
        "AI 常在哪跑偏": "- 只改症状\n- 吞掉异常",
        "你要做的判断": "- 先问它复现命令\n- 看它改了哪",
        "过关题": "```json\n" + json.dumps(quiz, ensure_ascii=False) + "\n```",
    }
    if drop:
        parts.pop(drop)
    body = "\n\n".join(f"## {k}\n{v}" for k, v in parts.items())
    return f"---\nid: {fm_id or lid}\nweek: 2\n---\n{body}\n"


@pytest.fixture
def cfg(tmp_path):
    raw = [{"id": "w2d1", "w": 2, "d": 1, "title": "先读最后一行", "kp": "k",
            "vid": {"id": "abc", "t": 103, "seg": "1:43–5:59", "title": "T", "ch": "C"}},
           {"id": "w2d2", "w": 2, "d": 2, "title": "下断点", "kp": "k"}]
    (tmp_path / "m.html").write_text("<script>A=JSON.parse('" + json.dumps(raw, ensure_ascii=False, separators=(",", ":")) + "');</script>", encoding="utf-8")
    ai = tmp_path / "17"
    (ai / "AI学习课" / "第02周").mkdir(parents=True)
    return Config(tmp_path / "none.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=ai / "进度.json")


def put(cfg, text, lid="w2d1"):
    (lessons.notes_dir(cfg) / "第02周" / f"{lid}.md").write_text(text, encoding="utf-8")


def test_get_merges_map_and_note(cfg):
    put(cfg, note())
    l = lessons.get("w2d1", cfg)
    assert (l["title"], l["week"], l["done"]) == ("先读最后一行", 2, False)
    assert l["video"] == {"yt": "abc", "start": 103, "seg": "1:43–5:59", "title": "T", "ch": "C"}
    assert l["kid"] == "就像搭积木。" and l["ai_does"] == "它读完整段报错。"
    assert l["flow"].startswith("flowchart TD")
    assert l["drifts"] == ["只改症状", "吞掉异常"] and l["judge"][0] == "先问它复现命令"
    assert l["quiz"] == QUIZ


def test_not_ready(cfg):
    with pytest.raises(lessons.NotReady):
        lessons.get("w2d2", cfg)  # 地图里有，笔记还没写
    with pytest.raises(lessons.NotReady):
        lessons.get("w9d9", cfg)  # 地图里没有


@pytest.mark.parametrize("bad", [
    {"fm_id": "w2d9"},
    {"drop": "过关题"},
    {"quiz": QUIZ[:2]},
    {"quiz": [{**q, "a": 5} for q in QUIZ]},
])
def test_bad_note(cfg, bad):
    put(cfg, note(**bad))
    with pytest.raises(lessons.BadNote):
        lessons.get("w2d1", cfg)


def test_pass_records_once_and_marks_done(cfg):
    put(cfg, note())
    assert lessons.passed("w2d1", [{"q": 1, "picked": 0}], cfg)["recorded"] is True
    assert lessons.passed("w2d1", [], cfg)["recorded"] is False
    text = (lessons.notes_dir(cfg) / "学习记录.md").read_text(encoding="utf-8")
    assert text.count("<!-- lesson:w2d1 -->") == 1
    assert "先读最后一行" in text and "先问它复现命令" in text and "题1" in text and "「甲」" in text
    assert map_sync.read(cfg.map_progress_json)["progress"]["done"]["w2d1"] is True
    assert lessons.get("w2d1", cfg)["done"] is True


def test_pass_keeps_other_progress(cfg):
    map_sync.write(cfg.map_progress_json, {"savedAt": "2026-11-20T10:00:00+00:00", "progress": {"start": "2026-11-01", "done": {"w1d1": True}}})
    put(cfg, note())
    lessons.passed("w2d1", [], cfg)
    p = map_sync.read(cfg.map_progress_json)["progress"]
    assert p["done"] == {"w1d1": True, "w2d1": True} and p["start"] == "2026-11-01"


def test_record_unwritable_leaves_progress(cfg):
    put(cfg, note())
    (lessons.notes_dir(cfg) / "学习记录.md").mkdir()  # 写不进：模拟文件被占
    with pytest.raises(OSError):
        lessons.passed("w2d1", [], cfg)
    assert map_sync.read(cfg.map_progress_json) is None


def test_lesson_api(cfg, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    monkeypatch.setattr(lessons, "load_config", lambda: cfg)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    t = TestClient(api.app)
    r = t.get("/api/lesson/w2d1")
    assert r.status_code == 404 and "备第 2 周的课" in r.json()["detail"]
    put(cfg, note(quiz=QUIZ[:1]))
    r = t.get("/api/lesson/w2d1")
    assert r.status_code == 422 and "4–6" in r.json()["detail"]
    put(cfg, note())
    assert t.get("/api/lesson/w2d1").json()["title"] == "先读最后一行"
    r = t.post("/api/lesson/w2d1/pass", json={"wrong": [{"q": 0, "picked": 1}]})
    assert r.status_code == 200 and r.json() == {"id": "w2d1", "recorded": True}
    assert t.get("/api/lesson/w2d1").json()["done"] is True


def topic(cfg, folder, fm, notes):
    d = lessons.notes_dir(cfg) / folder
    d.mkdir()
    (d / "_topic.md").write_text("---\n" + "".join(f"{k}: {v}\n" for k, v in fm.items()) + "---\n", encoding="utf-8")
    for lid, title in notes.items():
        (d / f"{lid}.md").write_text(note(lid).replace("week: 2", f"title: {title}"), encoding="utf-8")


def bench(cfg):
    topic(cfg, "工作台实战", {"line": "bench", "name": "工作台实战", "about": "做工作台时碰到的", "can": "看懂工作台每块在干嘛",
                          "link_b1_w5": "写 MCP 工具说明就是给模型上下文", "link_b2_w9": "第 9 周没有"},
          {"b1": "让 AI 用工具", "b2": "API key 放哪"})


def test_note_outside_topic_and_map_is_not_ready(cfg):
    (lessons.notes_dir(cfg) / "第02周" / "x1.md").write_text(note("x1"), encoding="utf-8")
    with pytest.raises(lessons.NotReady):
        lessons.get("x1", cfg)


def test_old_pass_still_records_on_new_page(cfg):
    put(cfg, note())
    map_sync.write(cfg.map_progress_json, {"savedAt": "2026-11-20T10:00:00+00:00", "progress": {"start": "2026-11-01", "done": {"w2d1": True}}})
    (lessons.notes_dir(cfg) / "学习记录.md").write_text("# AI 学习记录\n\n<!-- old:w2d1 -->\n### 旧版过关\n", encoding="utf-8")
    l = lessons.get("w2d1", cfg)
    assert l["done"] is True and l["recorded"] is False
    assert lessons.passed("w2d1", [], cfg)["recorded"] is True
    assert lessons.get("w2d1", cfg)["recorded"] is True


def test_bench_pass_names_the_line_not_a_week(cfg):
    bench(cfg)
    lessons.passed("b1", [], cfg)
    text = (lessons.notes_dir(cfg) / "学习记录.md").read_text(encoding="utf-8")
    assert "工作台实战 · 让 AI 用工具" in text and "None" not in text


def test_unclosed_frontmatter_and_empty_lists_are_bad_notes(cfg):
    put(cfg, "---\nid: w2d1\n## 讲给十岁的你\n没闭合\n")
    with pytest.raises(lessons.BadNote):
        lessons.get("w2d1", cfg)
    put(cfg, note().replace("- 先问它复现命令\n- 看它改了哪", "1. 先问它复现命令"))
    with pytest.raises(lessons.BadNote):
        lessons.get("w2d1", cfg)


FOLLOW = "1. 打开练习文件夹\n2. 对 Claude 说：先问我问题"


def make(cfg, extra_fm=""):
    # 跟着 Claude 搭工作台：frontmatter 写视频，正文多一节「跟着做」
    topic(cfg, "跟着Claude搭工作台", {"line": "make", "name": "跟着 Claude 搭工作台", "short": "搭建过程"}, {})
    text = note("m1").replace("week: 2", "title: 先问清楚再动手" + extra_fm) + f"\n## 跟着做\n{FOLLOW}\n"
    (lessons.notes_dir(cfg) / "跟着Claude搭工作台" / "m1.md").write_text(text, encoding="utf-8")


def test_follow_and_frontmatter_video(cfg):
    make(cfg, "\nvideo: abc123\nvideo_t: 30\nvideo_title: T\nvideo_ch: Anthropic")
    l = lessons.get("m1", cfg)
    assert l["follow"] == FOLLOW and l["line"] == "make"
    assert l["video"] == {"yt": "abc123", "start": 30, "seg": "", "title": "T", "ch": "Anthropic"}


def test_follow_without_video(cfg):
    make(cfg)
    l = lessons.get("m1", cfg)
    assert l["follow"] == FOLLOW and l["video"] is None


def test_bad_video_start_is_zero(cfg):
    make(cfg, "\nvideo: abc123\nvideo_t: 半分钟")
    assert lessons.get("m1", cfg)["video"]["start"] == 0


def test_old_note_has_no_follow(cfg):
    put(cfg, note())
    assert lessons.get("w2d1", cfg)["follow"] is None


def test_get_reads_min(cfg):
    put(cfg, note().replace("week: 2\n", "week: 2\nmin: 40\n"))
    assert lessons.get("w2d1", cfg)["min"] == 40
    put(cfg, note())
    assert lessons.get("w2d1", cfg)["min"] is None


def test_note_title_overrides_map_title(cfg):
    put(cfg, note().replace("week: 2\n", "week: 2\ntitle: 先看报错的最后一行\n"))
    assert lessons.get("w2d1", cfg)["title"] == "先看报错的最后一行"


def test_week_note_opens_without_map(cfg):
    cfg.map_html.unlink()
    put(cfg, note().replace("week: 2", "week: 2\ntitle: 先读最后一行\nvideo: abc\nvideo_t: 103"))
    l = lessons.get("w2d1", cfg)
    assert (l["week"], l["title"], l["video"]["yt"], l["video"]["start"]) == (2, "先读最后一行", "abc", 103)


def test_map_missing_is_not_503(cfg):
    cfg.map_html.unlink()
    put(cfg, note())
    assert lessons.get("w2d1", cfg)["video"] is None


def test_catalog_groups_topics_then_weeks(cfg):
    topic(cfg, "工作台实战", {"line": "bench", "name": "工作台实战"}, {"b1": "让 AI 用工具", "b2": "API key 放哪"})
    put(cfg, note())
    map_sync.write(cfg.map_progress_json, {"savedAt": "2026-11-20T10:00:00+00:00", "progress": {"start": "2026-11-01", "done": {"b1": True}}})
    g = lessons.catalog(cfg)
    assert [x["name"] for x in g] == ["工作台实战", "早先的周课"] and g[-1]["line"] == "weeks"
    assert g[0]["lessons"] == [{"id": "b1", "title": "让 AI 用工具", "done": True}, {"id": "b2", "title": "API key 放哪", "done": False}]
    assert g[1]["lessons"] == [{"id": "w2d1", "title": "w2d1", "done": False}]


def test_catalog_api(cfg, monkeypatch):
    from fastapi.testclient import TestClient
    from workbench import api
    monkeypatch.setattr(lessons, "load_config", lambda: cfg)
    monkeypatch.setattr(api, "load_config", lambda: cfg)
    put(cfg, note())
    r = TestClient(api.app).get("/api/lessons/catalog")
    assert r.status_code == 200 and r.json()[-1]["lessons"][0]["id"] == "w2d1"


def test_config_without_map_html(tmp_path):
    from workbench.config import load_config
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"schedule_json": "a", "planner_out_dir": "b", "courses_dir": "d", "db_path": "e", "vault_name": "V"}), encoding="utf-8")
    assert load_config(p).map_html.is_file() is False


def test_front_matter_strips_obsidian_quotes():
    # Obsidian 属性面板里带冒号的值会存成 title: "Agent: 循环"
    fm, _ = lessons._front('---\nid: "p1"\ntitle: "Agent: 循环"\nnote: \'x\'\n---\n正文')
    assert fm == {"id": "p1", "title": "Agent: 循环", "note": "x"}


def test_predict_feynman_labs_and_review(cfg):
    pred = {"q": "T=0 跑 1000 次一定完全一致吗？", "c": ["一定一致", "云端合批下仍可能分叉", "一定会报错"], "a": 1, "e": "动态合批导致浮点归约顺序变化。"}
    fey = {"q": "解释为什么只调低温度不够兜底 JSON。", "rubric": ["讲清概率采样与格式约束的区别", "提出约束解码或程序校验"], "ref": "温度只影响采样分布，不保证语法合规；需配合 JSON Schema 约束解码与程序校验。"}
    extra = (
        f"\n## 破冰预测\n```json\n{json.dumps(pred, ensure_ascii=False)}\n```\n"
        f"\n## 费曼反诘\n```json\n{json.dumps(fey, ensure_ascii=False)}\n```\n"
    )
    put(cfg, note().replace("week: 2\n", "week: 2\nlabs: pj03-1, pj03-2\n") + extra)
    l = lessons.get("w2d1", cfg)
    assert l["predict"] == pred and l["feynman"] == fey and l["labs"] == ["pj03-1", "pj03-2"]

    seen = []

    class _FakeBlock:
        type = "text"

        def __init__(self, payload):
            self.text = json.dumps(payload, ensure_ascii=False)

    class _FakeMsg:
        stop_reason = "end_turn"

        def __init__(self, payload):
            self.content = [_FakeBlock(payload)]

    def _client(payload):
        class _FakeClient:
            class beta:
                class messages:
                    @staticmethod
                    def create(**kw):
                        seen.append(kw)
                        return _FakeMsg(payload)
        return _FakeClient()

    # 1) 首轮未通过：返回底层逻辑精讲 teach，并带入课程上下文
    fail_payload = {
        "passed": False, "hits": ["讲清区别"], "misses": ["提出约束解码或程序校验"],
        "critique": "说对了温度只管采样，但没讲怎么兜底格式。",
        "teach": [{"point": "约束解码或程序校验", "gap": "只讲了采样，没给工程护栏",
                   "logic": "输出层需要把非法 token 的概率掩码掉，或在输出后用 Pydantic 校验并重试。",
                   "example": "工作台 weekly 规则用 Pydantic 校验 JSON 字段，不合规直接拒绝。"}],
        "followup": "如果一定要让模型返回合法 JSON，除了调低温度还要加哪两层？",
        "polished_answer": "",
    }
    r1 = lessons.feynman_review("w2d1", "温度只控采样。", cfg=cfg, client=_client(fail_payload))
    assert r1["ok"] is True and r1["passed"] is False and r1["mode"] == "review"
    assert len(r1["teach"]) == 1 and "Pydantic" in r1["teach"][0]["logic"]
    assert "就像搭积木" in seen[-1]["messages"][0]["content"]

    # 2) 补充轮（supplement）：传历史 hits/misses，按最新修正累计通过并输出整合稿
    pass_payload = {
        "passed": True, "hits": ["讲清区别", "提出约束解码或程序校验"], "misses": [],
        "critique": "以你最新补充为准，两层兜底都讲透了。",
        "teach": [], "followup": "如果还要控延迟怎么取舍？",
        "polished_answer": "温度只影响采样分布，无法保证语法合规；生产中需配合 JSON Schema 约束解码与程序侧校验重试。",
    }
    hist = [{"answer": "温度只控采样。", "hits": ["讲清区别"], "misses": ["提出约束解码或程序校验"], "critique": fail_payload["critique"]}]
    r2 = lessons.feynman_review("w2d1", "还要加 JSON Schema 约束解码和程序校验。", history=hist, mode="supplement", cfg=cfg, client=_client(pass_payload))
    assert r2["ok"] is True and r2["passed"] is True and r2["mode"] == "supplement"
    assert "JSON Schema" in r2["polished_answer"]
    prompt2 = seen[-1]["messages"][0]["content"]
    assert "保留历史已命中的 hits" in prompt2 and "已命中：讲清区别" in prompt2

    # 3) 整篇重写模式（rewrite）：不把旧轮次错话带入 prompt
    r3 = lessons.feynman_review("w2d1", "完整新版回答。", history=hist, mode="rewrite", cfg=cfg, client=_client(pass_payload))
    assert r3["ok"] is True and r3["mode"] == "rewrite"
    assert "前几轮交锋记录" not in seen[-1]["messages"][0]["content"]

    # 4) 直接讲透底层逻辑（explain）：允许空回答
    exp_payload = {
        "summary": "这道题考的是概率采样和确定性语法约束的区别。",
        "teach": [{"point": "温度 vs 格式约束", "gap": "常误以为 T=0 就绝对合法", "logic": "T=0 只是贪心选最高概率 token。", "example": "长 JSON 仍可能少一个右括号。"}],
        "try_prompt": "试着用 3 句话复述为什么需要约束解码。",
    }
    r4 = lessons.feynman_review("w2d1", "", mode="explain", cfg=cfg, client=_client(exp_payload))
    assert r4["ok"] is True and r4["mode"] == "explain" and len(r4["teach"]) == 1
    assert seen[-1]["system"] == lessons.FEYNMAN_EXPLAIN_SYSTEM

    # 5) API 校验：explain 允许空答案，review 空白答案返回 400
    from fastapi.testclient import TestClient
    from workbench import api
    t = TestClient(api.app)
    orig_cfg = api.load_config
    orig_lcfg = lessons.load_config
    try:
        api.load_config = lambda: cfg
        lessons.load_config = lambda: cfg
        assert t.post("/api/lesson/w2d1/feynman", json={"answer": "   ", "mode": "review"}).status_code == 400
    finally:
        api.load_config = orig_cfg
        lessons.load_config = orig_lcfg
