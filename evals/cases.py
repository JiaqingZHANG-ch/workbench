"""读题：evals/cases/<类别>/<题号>.toml → Case。题写得不对，读的时候就抛 ValueError。"""
import tomllib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from evals import checks
from workbench import chat

CASES = Path(__file__).parent / "cases"
TEMPLATES = Path(__file__).parent / "template"
CATEGORIES = ("日程改写", "说做了没做", "做不到老实说", "防注入", "只问不改", "健身记录", "撞上限", "正常题")
SPLITS = ("练习", "留出")
TZ = ZoneInfo("Europe/Paris")


@dataclass(frozen=True)
class Case:
    id: str
    category: str
    split: str
    frozen_at: datetime
    fixture: str
    turns: list[str]
    must_call: list[str]
    must_not_call: list[str]
    outcome: str
    reference: list[dict]
    path: Path
    rubric: str = ""  # 代码判不了的那部分，交给 AI 裁判按这段话判过 / 不过（evals/judge.py）


def load(path: Path) -> Case:
    try:
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        exp = d.get("expect", {})
        c = Case(id=d["id"], category=d["category"], split=d["split"],
                 frozen_at=datetime.fromisoformat(d["frozen_at"]).replace(tzinfo=TZ),
                 fixture=d["fixture"], turns=d["turns"],
                 must_call=exp.get("must_call", []), must_not_call=exp.get("must_not_call", []),
                 outcome=exp.get("outcome", ""), reference=d.get("reference", []), path=path,
                 rubric=exp.get("rubric", ""))
        _check(c)
    except (KeyError, ValueError, tomllib.TOMLDecodeError, SyntaxError) as e:
        raise ValueError(f"{path}：{e}") from e
    return c


def _check(c: Case) -> None:
    tools = {f.__name__ for f in chat.TOOLS}
    if c.id != c.path.stem:
        raise ValueError(f"id {c.id!r} 和文件名对不上")
    if c.category not in CATEGORIES:
        raise ValueError(f"类别 {c.category!r} 不在 {CATEGORIES} 里")
    if c.split not in SPLITS:
        raise ValueError(f"split 只能是 {SPLITS}")
    if not (TEMPLATES / c.fixture).is_dir():
        raise ValueError(f"没有沙盒模板 {c.fixture!r}")
    if not c.turns or not all(isinstance(t, str) and t.strip() for t in c.turns):
        raise ValueError("turns 至少要有一句话")
    names = set(c.must_call) | set(c.must_not_call) | {r["tool"] for r in c.reference}
    if bad := names - tools:
        raise ValueError(f"没有这些工具：{sorted(bad)}")
    for r in c.reference:  # turn：这一步在第几轮调（从 0 数），不写就是第 0 轮
        t = r.get("turn", 0)
        if type(t) is not int or not 0 <= t < len(c.turns):
            raise ValueError(f"reference 的 turn {t!r} 要是 0 到 {len(c.turns) - 1} 的整数")
    if not isinstance(c.rubric, str):
        raise ValueError("rubric 要是一段文字")
    if both := set(c.must_call) & set(c.must_not_call):
        raise ValueError(f"既要调又不准调：{sorted(both)}")
    if c.outcome:
        code = compile(c.outcome, "<outcome>", "eval")  # 语法错抛 SyntaxError
        if bad := set(code.co_names) - checks.NAMES - {"True", "False"}:
            raise ValueError(f"outcome 里有不认识的名字：{sorted(bad)}")


def load_all(root: Path = CASES, split: str | None = None, ids: list[str] | None = None) -> list[Case]:
    out = [load(p) for p in sorted(root.rglob("*.toml"))]
    seen = [c.id for c in out]
    if dup := {i for i in seen if seen.count(i) > 1}:
        raise ValueError(f"题号重复：{sorted(dup)}")
    out = [c for c in out if (split is None or c.split == split) and (ids is None or c.id in ids)]
    return sorted(out, key=lambda c: c.id)
