"""体检：工作台从知识库读的每个文件在不在、用工作台自己的读法能不能读出东西。只读，不改任何文件。

  uv run python -m workbench.doctor     每项一行 ✓ / ✗，有 ✗ 退出码 1
"""
import re
import sys
from datetime import date
from pathlib import Path

from workbench import code_course, french, lessons, map_sync, memory, practice, review, route, schedule, weekly
from workbench.config import Config, load_config


class Bad(Exception):
    pass


def _need(p) -> Path:
    if not p:
        raise Bad("config 里没配")
    if not Path(p).exists():
        raise Bad(f"找不到 {p}")
    return Path(p)


def _bad_list(what: str, xs: list[str]) -> None:
    if xs:
        raise Bad(f"{what} {len(xs)} 个：" + "；".join(xs[:5]) + ("……" if len(xs) > 5 else ""))


def _vault(cfg):
    return str(_need(cfg.vault_dir))


def _schedule(cfg):
    _need(cfg.schedule_json)
    data, problem = schedule.schedule_data(cfg)
    if problem:
        raise Bad(problem)
    day, _ = schedule.load_day(cfg, date.today())
    return f"{len(data['days'])} 天，今天 {len(day.rows) if day else 0} 行"


def _planner(cfg):
    return f"{len(list(_need(cfg.planner_out_dir).glob('*.json')))} 份"


def _courses(cfg):
    files = list(_need(cfg.courses_dir).glob(f"*/{review.FILENAME}"))
    cs = review.load_courses(cfg.courses_dir)
    if not files:
        raise Bad(f"没有一门课有 {review.FILENAME}")
    # load_courses 读不了的那门会悄悄跳过，页面上只是少一门课
    _bad_list("读不出来的课", sorted({p.parent.name for p in files} - {c.name for c in cs}))
    # 新开的课还没写条目是正常的；写了勾选框却一条都认不出才是格式坏了
    by_name = {p.parent.name: p for p in files}
    _bad_list("写了勾选框却一条 - [ ] 也认不出的课", [
        c.name for c in cs
        if not c.items and re.search(r"\[[ xX]\]", by_name[c.name].read_text(encoding="utf-8-sig", errors="replace"))
    ])
    return f"{len(cs)} 门课，{sum(len(c.items) for c in cs)} 项"


def _weights(cfg):
    _need(Path(cfg.courses_dir) / review.WEIGHTS)
    ws = review.load_weights(cfg.courses_dir)
    if not ws:
        raise Bad("表格一行也认不出（| 课程 | 代码 | 权重 | 资料在哪 |）")
    return f"{len(ws)} 门"


def _map(cfg):
    _need(cfg.map_progress_json)
    d = map_sync.read(cfg.map_progress_json)
    if d is None:
        raise Bad("JSON 读不出来，或顶层不是对象")
    return f"过关 {len(d['progress']['done'])} 课"


def _route(cfg):
    _need(route.path(cfg))
    s = route.status(cfg, practice.exps(cfg))
    if s.get("error"):
        raise Bad(s["error"])
    _bad_list("重复写的课", s["dup"])
    _bad_list("写在周头前面的课", s["stray"])
    return f"{len(s['weeks'])} 周 {s['total']} 步，还没备的课 {len(s['missing'])} 个"


def _ai_lessons(cfg):
    files = [p for p in sorted(_need(lessons.notes_dir(cfg)).glob("*/*.md")) if not p.name.startswith("_")]
    bad = []
    for p in files:
        try:
            lessons.get(p.stem, cfg)
        except Exception as e:
            bad.append(f"{p.parent.name}/{p.stem}（{e}）")
    _bad_list("打不开的课", bad)
    return f"{len(lessons.catalog(cfg))} 组 {len(files)} 课"


def _code(cfg):
    _need(code_course.root(cfg))
    files, bad = code_course._files(cfg), []
    for p in files:
        try:
            code_course.get(p.stem, cfg, [])
        except Exception as e:
            bad.append(f"{p.parent.name}/{p.stem}（{e}）")
    lv = code_course.levels(cfg, [])
    bad += [f"{l['id']}/_级.md（没有 title）" for l in lv if not l["title"]]
    _bad_list("读不出来的", bad)
    return f"{len(lv)} 级 {len(files)} 课"


def _french_note(cfg):
    _need(Path(cfg.vault_dir) / french.NOTE)
    days = french._read(cfg)
    if not days:
        raise Bad("一条也认不出（- **错句** → **改法**：原因 #règle/xxx，写在 ## YYYY-MM-DD 下面）")
    return f"{len(days)} 天 {sum(map(len, days.values()))} 条"


def _french_rules(cfg):
    _need(Path(cfg.vault_dir) / french.RULES)
    rules = french.rule_names(cfg)
    if not rules:
        raise Bad("一条也认不出（- #règle/<slug>：法语名 ｜ 中文名 ｜ English）")
    return f"{len(rules)} 条规则"


def _memory(cfg):
    d = _need(cfg.memory_dir)
    for name in memory.FILES.values():
        _need(d / name)
    text, _ = memory.context(cfg), memory.recent(cfg)
    return f"{len(memory.FILES)} 份，开场读 {len(text)} 字，{len(memory.unseen(cfg))} 条改动待看"


def _weekly(cfg):
    s = weekly.state(cfg)
    return f"本周 {s['week']}：{s['state']}"


CHECKS = [
    ("知识库", _vault),
    ("日程", _schedule),
    ("排程器输出", _planner),
    ("复习进度", _courses),
    ("课程权重", _weights),
    ("训练地图进度", _map),
    ("学习路线", _route),
    ("AI 学习课", _ai_lessons),
    ("编码课", _code),
    ("法语纠错本", _french_note),
    ("法语规则表", _french_rules),
    ("AI 记忆", _memory),
    ("每周 AI 动态", _weekly),
]


def run(cfg: Config) -> int:
    ok = True
    for name, fn in CHECKS:
        try:
            print(f"✓ {name}：{fn(cfg)}")
        except Exception as e:
            ok = False
            print(f"✗ {name}：{e if isinstance(e, Bad) else f'{type(e).__name__}: {e}'}")
    return 0 if ok else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(run(load_config()))
