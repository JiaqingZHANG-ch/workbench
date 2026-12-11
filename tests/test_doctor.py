import json
from datetime import date, datetime

import pytest

from workbench import doctor
from workbench.config import Config


@pytest.fixture
def cfg(tmp_path):
    """最小的一套知识库：每个被读的文件都有一份，格式照工作台认的写。"""
    v = tmp_path / "V"
    files = {
        "01-每日/日程.json": json.dumps({"updated": datetime.now().isoformat(),
                                        "days": {date.today().isoformat(): {"rows": [["08:00", "09:00", "复习", "study"]]}}}),
        "02-课程/数学/复习进度.md": "- [ ] 第一章\n- [x] 第二章\n",
        "02-课程/课程权重.md": "| 课程 | 代码 | 权重 | 资料在哪 |\n|---|---|---|---|\n| 数学 | M1 | 3 | Moodle |\n",
        "04-AI学习/前线训练地图进度.json": json.dumps({"progress": {"done": {}}}),
        "04-AI学习/学习路线.md": "## 第1周 ｜ 起步 ｜ 2026-12-07\n- wf:v01 看一段视频（20）\n",
        "07-个人档案/法语/法语纠错本.md": "## 2026-12-10\n- **il a allé** → **il est allé**：助动词 #règle/etre\n",
        "07-个人档案/法语/法语规则表.md": "- #règle/etre：Auxiliaire être ｜ 助动词 être ｜ Auxiliary être\n",
        **{f"07-个人档案/AI记忆/{n}": "# 示例\n- 一条\n" for n in ("SOUL.md", "USER.md", "MEMORY.md", "我的规则.md")},
    }
    for rel, text in files.items():
        (v / rel).parent.mkdir(parents=True, exist_ok=True)
        (v / rel).write_text(text, encoding="utf-8")
    for d in ("04-AI学习/AI学习课/第02周", "04-AI学习/编码课", "../out", "../练习场"):
        (v / d).mkdir(parents=True, exist_ok=True)
    return Config(v / "01-每日/日程.json", tmp_path / "out", tmp_path / "m.html", v / "02-课程", tmp_path / "data/w.db", "V",
                  map_progress_json=v / "04-AI学习/前线训练地图进度.json", memory_dir=v / "07-个人档案/AI记忆",
                  vault_dir=v, practice_dir=tmp_path / "练习场")


def test_all_pass(cfg, capsys):
    assert doctor.run(cfg) == 0
    out = capsys.readouterr().out
    assert "✗" not in out
    assert "✓ 日程：1 天，今天 1 行" in out
    assert "✓ 法语纠错本：1 天 1 条" in out


def test_new_course_without_items_is_ok(cfg, capsys):
    # 新开一门课、还没写条目，不算坏
    (cfg.vault_dir / "02-课程/数学/复习进度.md").write_text("# 数学\n", encoding="utf-8")
    assert doctor.run(cfg) == 0


@pytest.mark.parametrize("name, breaks", [
    ("法语规则表", lambda v: (v / "07-个人档案/法语/法语规则表.md").unlink()),
    ("日程", lambda v: (v / "01-每日/日程.json").write_text("{坏了", encoding="utf-8")),
    ("AI 学习课", lambda v: (v / "04-AI学习/AI学习课/第02周/w2d1.md").write_text("没有属性区", encoding="utf-8")),
    ("复习进度", lambda v: (v / "02-课程/数学/复习进度.md").write_text("[ ] 前面少了短横\n", encoding="utf-8")),
])
def test_broken_reports_cross(cfg, capsys, name, breaks):
    breaks(cfg.vault_dir)
    assert doctor.run(cfg) == 1
    lines = capsys.readouterr().out.splitlines()
    assert [l for l in lines if l.startswith("✗")] == [next(l for l in lines if l.startswith(f"✗ {name}："))]
