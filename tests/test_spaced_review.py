from datetime import date

from workbench import spaced_review
from workbench.config import Config


def test_spaced_review_extracts_interleaves_and_grades(tmp_path):
    ai = tmp_path / "04-AI学习"
    (ai / "AI学习课").mkdir(parents=True)
    rec = ai / "AI学习课" / "学习记录.md"
    rec.write_text(
        "# AI 学习记录\n\n"
        "<!-- code:py17 -->\n"
        "### 2026-11-28 · 编码课 · append\n"
        "- 先猜后看第一次猜错：\n"
        "  - a = [1]; print(a.append(2)) 印出什么？ —— 我选了「[1, 2]」，对的是「None」\n"
        "  - b = [3]; b.append(4) 后 len(b)？ —— 我选了「1」，对的是「2」\n\n"
        "<!-- lesson:p11 -->\n"
        "### 2026-11-30 · AI 原理 · 温度\n"
        "- 第一次答错：\n"
        "  - 温度 0 一定不出错吗？ —— 我选了「对」，对的是「不对」\n",
        encoding="utf-8",
    )
    cfg = Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=ai / "p.json")
    today = date(2026, 12, 2)
    q = spaced_review.due_queue(cfg, limit=6, today=today)
    assert q["due_total"] == 3 and len(q["cards"]) == 3
    # Interleaving: two py17 cards should not be adjacent when p11 is present
    srcs = [c["source_id"] for c in q["cards"]]
    assert not (srcs[0] == srcs[1] == "py17") and not (srcs[1] == srcs[2] == "py17")

    first = q["cards"][0]["id"]
    g1 = spaced_review.grade(first, True, cfg, today=today)
    assert g1["days"] == 1 and g1["next_due"] == "2026-12-03"
    assert spaced_review.due_queue(cfg, limit=6, today=today)["due_total"] == 2

    # Next day passes again -> advances to D+3
    g2 = spaced_review.grade(first, True, cfg, today=date(2026, 12, 3))
    assert g2["days"] == 3 and g2["next_due"] == "2026-12-06"
    # Fail resets to D+1
    g3 = spaced_review.grade(first, False, cfg, today=date(2026, 12, 6))
    assert g3["days"] == 1 and g3["stage"] == 0 and g3["next_due"] == "2026-12-07"


def test_passed_lesson_without_mistakes_enters_feynman_review(tmp_path):
    ai = tmp_path / "04-AI学习"
    topic = ai / "AI学习课" / "AI原理与编排"
    topic.mkdir(parents=True)
    (topic / "_topic.md").write_text("---\nline: ai\nname: AI原理与编排\n---\n", encoding="utf-8")
    (topic / "p1.md").write_text(
        "---\nid: p1\ntitle: 测试课\nvideo: 7xTGNNLPyMI\nvideo_t: 0\nvideo_title: Deep Dive\nvideo_ch: Karpathy\nvideo_seg: 看前 20 分钟\n---\n"
        "## 讲给十岁的你\n核心内容\n"
        "## 流程图\n```mermaid\nflowchart TD\nA-->B\n```\n"
        "## AI 替你做了什么\n推理\n"
        "## AI 常在哪跑偏\n- 幻觉\n"
        "## 你要做的判断\n- 核查\n"
        "## 过关题\n```json\n"
        '[{"q":"q1","c":["a","b","c"],"a":0,"e":"e1"},{"q":"q2","c":["a","b","c"],"a":0,"e":"e2"},'
        '{"q":"q3","c":["a","b","c"],"a":0,"e":"e3"},{"q":"q4","c":["a","b","c"],"a":0,"e":"e4"}]\n```\n'
        "## 费曼反诘\n```json\n"
        '{"q":"为什么大模型会一本正经胡说？","rubric":["参数有损压缩","缺乏知识边界校准"],"ref":"权重压缩了高频知识但没有精确事实指针。"}\n```\n',
        encoding="utf-8",
    )
    rec = ai / "AI学习课" / "学习记录.md"
    rec.write_text("<!-- lesson:p1 -->\n### 2026-12-01 · AI原理与编排 · 测试课\n- 第一次就全对。\n", encoding="utf-8")
    cfg = Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=ai / "p.json")
    q = spaced_review.due_queue(cfg, limit=6, today=date(2026, 12, 2))
    assert q["due_total"] == 1
    card = q["cards"][0]
    assert card["kind"] == "feynman" and card["source_id"] == "p1"
    assert "为什么大模型会一本正经胡说" in card["q"]
    assert "参数有损压缩" in card["explain"]



def test_peeked_lab_card_links_to_that_lab_and_its_files(tmp_path):
    """回测卡说「去空白重写」，就得给出直达那个实验的链接和要改的文件（12-12）"""
    lab = tmp_path / "练习场" / "py02-3"
    lab.mkdir(parents=True)
    (lab / "任务.md").write_text("# 从空白写一个函数\n课：py02\n难度：3\n1. 写出来\n", encoding="utf-8")
    (lab / "main.py").write_text("", encoding="utf-8")
    (lab / "test_check.py").write_text("", encoding="utf-8")
    (tmp_path / "practice-peek.json").write_text('{"py02-3": "2026-11-28"}', encoding="utf-8")
    cfg = Config(tmp_path / "s.json", tmp_path / "out", tmp_path / "m.html", tmp_path / "c", tmp_path / "w.db", "V", map_progress_json=tmp_path / "04-AI学习" / "p.json", practice_dir=tmp_path / "练习场")
    [c] = [x for x in spaced_review.due_queue(cfg, limit=6, today=date(2026, 12, 2))["cards"] if x["mode"] == "lab"]
    assert c["href"] == "#/code?id=py02&ex=py02-3" and c["lab"] == "py02-3" and c["files"] == ["main.py"]
