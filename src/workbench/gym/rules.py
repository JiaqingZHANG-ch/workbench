"""健身确定性规则（A–E，见 docs/gym-rules-research.md）和五分化计划（split.json）。无随机、无大模型。"""
import json
import re
from dataclasses import dataclass
from importlib import resources

MUSCLES = ["chest", "back", "front_delts", "side_delts", "rear_delts", "biceps", "brachialis", "forearms",
           "triceps", "abs", "obliques", "quads", "hamstrings", "glutes", "calves"]
REPS = {"compound": (8, 12, 2), "isolation": (10, 15, 1), "small": (12, 20, 1)}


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
    return json.loads(resources.files("workbench.gym").joinpath("split.json").read_text("utf-8"))


def pick_day(text: str, last_kind: str | None) -> dict:
    """日程里健身那一格练哪天：写了「第 N 天」或部位（「肩 + 三头 + 腹」）就照它；
    没写（「健身（下午有空，必去）」）就接着上次记下的那天往后轮，第 5 天之后回到第 1 天。"""
    days = load_split()["days"]
    flat = re.sub(r"\s", "", text)
    m = re.search(r"第([1-5])天", flat)
    if m:
        return days[int(m[1]) - 1]
    for d in sorted(days, key=lambda d: -len(d["name"])):  # 长的先比，免得「腿」抢了别的
        if re.sub(r"\s", "", d["name"]) in flat:
            return d
    m = re.fullmatch(r"d([1-5])", last_kind or "")
    return days[int(m[1]) % 5] if m else days[0]
