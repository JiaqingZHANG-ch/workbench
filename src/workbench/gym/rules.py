"""健身确定性规则（A–E，见 docs/gym-rules-research.md）和五分化计划（split.json）。无随机、无大模型。"""
import json
import re
from dataclasses import dataclass
from datetime import date
from importlib import resources
from pathlib import Path

USER_SPLIT = Path("data/gym-split.json")  # 个人训练计划（相对仓库根，不进 git）；存在时优先读它

MUSCLES = ["chest", "back", "front_delts", "side_delts", "rear_delts", "biceps", "brachialis", "forearms",
           "triceps", "abs", "obliques", "quads", "hamstrings", "glutes", "calves"]
MUSCLE_ZH = dict(zip(MUSCLES, ["胸", "背", "肩前束", "肩中束", "肩后束", "二头", "肱肌", "前臂",
                               "三头", "腹", "侧腹", "大腿前侧", "大腿后侧", "臀", "小腿"]))
REPS = {"compound": (8, 12, 2), "isolation": (10, 15, 1), "small": (12, 20, 1)}

# 教练：说哪里疼 → 牵涉哪些肌群。以这些肌群为主练或连带的动作都不排。关节按「用到它的动作」往宽里算。
REGIONS = {
    "shoulder": ("肩", ["front_delts", "side_delts", "rear_delts"]),
    "neck": ("脖子", ["front_delts", "side_delts", "rear_delts", "back"]),
    "elbow": ("手肘", ["biceps", "brachialis", "forearms", "triceps"]),
    "wrist": ("手腕", ["biceps", "brachialis", "forearms", "triceps", "chest", "front_delts", "side_delts"]),
    "lower_back": ("腰", ["back", "glutes", "hamstrings", "abs", "obliques"]),
    "hip": ("髋", ["glutes", "quads", "hamstrings", "abs"]),
    "knee": ("膝盖", ["quads", "hamstrings", "calves"]),
    "ankle": ("脚踝", ["calves", "quads"]),
    "chest": ("胸", ["chest"]), "back": ("背", ["back"]), "biceps": ("二头", ["biceps", "brachialis"]),
    "forearms": ("前臂", ["forearms"]), "triceps": ("三头", ["triceps"]), "abs": ("肚子", ["abs", "obliques"]),
    "quads": ("大腿前侧", ["quads"]), "hamstrings": ("大腿后侧", ["hamstrings"]), "glutes": ("屁股", ["glutes"]),
    "calves": ("小腿", ["calves"]),
    "other": ("别处", []),  # 头疼、牙疼这类：没有动作可避开，但当天不加重不加组
}


@dataclass
class Exercise:
    id: str
    zh: str
    fr: str
    primary: str
    secondary: list[str]
    pattern: str
    equipment: str
    kind: str
    lower: bool
    step_kg: float
    alt: str


@dataclass
class Prescription:
    exercise_id: str
    sets: int
    rep_low: int
    rep_high: int
    rir: int


def load_exercises() -> dict[str, Exercise]:
    text = resources.files("workbench.gym").joinpath("exercises.json").read_text("utf-8")
    return {d["id"]: Exercise(**d) for d in json.loads(text)}


def load_demos() -> dict[str, dict]:
    """每个动作的示范要领：{id: {"src", "art", "approx", "cues", "video"?}}；示意图在 web/img/ex/<id>.svg（Open-Exercise-Art）。"""
    text = resources.files("workbench.gym").joinpath("demos.json").read_text("utf-8")
    return {k: v for k, v in json.loads(text).items() if not k.startswith("_")}


def load_split() -> dict:
    """优先读本机 data/gym-split.json；没有才用仓库自带的通用模板。JSON 坏了直接报错，不悄悄退回模板。"""
    if USER_SPLIT.exists():
        try:
            data = json.loads(USER_SPLIT.read_text("utf-8"))
        except json.JSONDecodeError as e:
            raise ValueError(f"训练计划文件 {USER_SPLIT} JSON 格式错误（第 {e.lineno} 行第 {e.colno} 列）：{e.msg}") from e
        if not isinstance(data, dict):
            raise ValueError(f"训练计划文件 {USER_SPLIT} 顶层必须是 JSON 对象")
        return data
    return json.loads(resources.files("workbench.gym").joinpath("split.json").read_text("utf-8"))


def stalest(seen: dict[str, date], last_kind: str | None) -> dict:
    """轮到练哪天：最久没练的那天（12-02 用户：只看上一次往后轮，会把两天前刚练的肩又排上）。
    一样久的（比如都没练过）按上次之后的顺序，所以照顺序练时和原来「第 5 天之后回到第 1 天」一样。"""
    m = re.fullmatch(r"d([1-5])", last_kind or "")
    after = int(m[1]) if m else 0
    return min(load_split()["days"], key=lambda d: (seen.get(f"d{d['n']}", date.min), (d["n"] - after - 1) % 5))


def pick_day(text: str, last_kind: str | None, seen: dict[str, date] | None = None) -> dict:
    """日程里健身那一格练哪天：写了「第 N 天」或部位（「肩 + 三头 + 腹」）就照它；
    没写（「健身（下午有空，必去）」）就排最久没练的那天（seen：每天最后一次练的日期），见 stalest。"""
    days = load_split()["days"]
    flat = re.sub(r"\s", "", text)
    m = re.search(r"第([1-5])天", flat)
    if m:
        return days[int(m[1]) - 1]
    for d in sorted(days, key=lambda d: -len(d["name"])):  # 长的先比，免得「腿」抢了别的
        if re.sub(r"\s", "", d["name"]) in flat:
            return d
    return stalest(seen or {}, last_kind)
