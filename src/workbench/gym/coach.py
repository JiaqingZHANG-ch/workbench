"""懂人的教练（12-22）：主人说一句话，Claude 看最近的训练、睡眠和记得的喜好，当场改今天和后面几天。

怎么练由模型定；拦危险的在 plan.next_session 里（_coached），不靠提示词。这里只管：发什么出去、
收回来怎么存（一起存或一起不存）、花了多少钱、没连上怎么说。
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import anthropic

from workbench import config, testmode
from workbench.gym import body, plan as P, store
from workbench.gym.rules import MUSCLE_ZH, REGIONS, load_exercises, load_split
from workbench.schedule_edit import _write_atomic

MODEL = "claude-opus-5-6"
# 美元 / 百万 token：输入、输出、缓存读、5 分钟缓存写。platform.claude.com 价格页，2026-12-22 查
PRICE = {"input_tokens": 4.0, "output_tokens": 20.0, "cache_read_input_tokens": 0.20, "cache_creation_input_tokens": 5.0}
MAX_TOKENS, TIMEOUT = 12000, 120.0
KEY = "ANTHROPIC_API_KEY"
RESET = "回到原计划"

_NOT = r"(?<![不没])(?<!没有)(?<!不怎么)(?<!没那么)(?<!不太)"
# 像急性伤：不问模型，直接停练。「麻烦」「不麻了」「消肿了」不算；「练麻了」「水肿」「眼睛哭肿」「没有觉得胸闷」先用 _FINE 去掉。主人定的：拿不准就停，所以宁可误停，别再加排除
_FINE = re.compile(r"[练人]麻|上[班课学]上麻|[水浮]肿|眼[^，。,.\s]{0,4}肿|泵[^，。,.\s]{0,4}肿"
                   r"|(?<!差点)(?<!差点儿)(?<!一点)(?<!一点儿)(?<!险些)(?:不|没有?)(?:再|那么|觉得|感到)?(?:头|胸|手|眼前|有点)?发?[麻肿闷晕黑]")
_JOINT = "(?:肩|肘|腕|腰|背|髋|胯|膝|踝|脚|腿|颈|脖|胸|关节|手臂|胳膊)"
ACUTE = re.compile(
    rf"{_NOT}(?<![芝肉密])麻(?![烦利将辣婆酱药花油雀])|{_NOT}刺[痛疼]|{_NOT}(?<!消)肿(?!瘤)|{_NOT}胸(?:感觉|觉得)?[^不没，。,.\s]{{0,3}}闷|{_NOT}胸痛(?!快)"
    r"|(?:胸口|心口|心脏)[^不没，。,.\s]{0,4}(?:闷|疼|痛|紧)|喘不[上过]|呼吸困难|[晕昏](?:倒|过去|了[一几两]下)|(?<![车船机])就晕(?![车船机碳针])"
    rf"|{_NOT}头[^不没，。,.\s]{{0,4}}晕|{_NOT}眩晕|(?<![看听说搞绕算]得)(?:有点|有些|发|犯)晕(?![车船机碳针])"
    rf"|{_NOT}眼(?![圈袋眶镜])前?[^不没，。,.\s]{{0,3}}(?:[发一变]|一片漆?)黑|(?:没(?:有|了|什么)?|失去了?)知觉"
    r"|(?<!练)(?:手|指|臂|胳膊|脚|腿|趾)[^不没疼痛酸，。,.\s]{0,3}没有?感觉了"  # 「练腿没感觉」「手疼没感觉了」不算
    rf"|{_JOINT}[^不没。.\s]{{0,8}}(?:咔|嘎|啪|嘣|响)[^，。,.\s]{{0,3}}一[声下]")
# 「心疼钱」「酸痛」「痛快」「扭腰」「别扭」不算疼；「肩疼好了」先去掉再找
PAIN = re.compile(rf"{_NOT}(?<![心酸])疼(?!爱)|{_NOT}(?<![心酸])痛(?![快恨苦点])|{_NOT}拉伤|{_NOT}(?<!别)扭(?:[伤到着]|了(?!扭))|{_NOT}崴|{_NOT}(?<![灯屏幕光机])(?<!先(?=闪了))(?<!我(?=闪了$))闪[到着了](?![光电退])")
_GONE = re.compile(r"(?:疼|痛|伤|扭|崴|闪|麻|肿|闷|晕|黑|知觉)[^，。,.\s等没不]{0,4}(?:好[了啦]|没了|消了)(?!再|才|以后|之后)")  # 「等好了再练」是还没好
HEALED = re.compile(r"(?<![练做吃弄])好[了啦]|没有?(?:感觉|问题)了|不疼|不痛|没事|恢复|不肿|消肿|不再?发?麻|不闷|不晕|痊愈|[能可]以?(?:继续|正常)?练|没了|消了")
_NOT_HEALED = re.compile(r"还没|没[^，。]{0,4}恢复|不[能可]|能不能|是不是|什么时候|[吗?？]|么$")  # 「还没恢复」「今天能练吗」不是说好了
_SPLIT = re.compile(r"[，。；、,;.！!？?\s]+")
_WORDS = [("大腿的?后|(?<!小)腿的?后|腘绳|股二头", {"hamstrings"}), ("大腿的?前|(?<!小)腿的?前|股四头", {"quads"}),
          ("肩", {"shoulder"}), ("脖|颈", {"neck"}), ("肘", {"elbow"}), ("腕(?<!脚腕)", {"wrist"}), ("腰|下背", {"lower_back"}),
          ("髋|胯", {"hip"}), ("膝", {"knee"}), ("踝|脚", {"ankle"}), ("胸", {"chest"}), ("背", {"back", "lower_back"}),
          ("(?<!股)二头", {"biceps"}), ("三头", {"triceps"}), ("前臂|小臂", {"forearms"}), ("肚|腹", {"abs"}), ("臀|屁股", {"glutes"}),
          ("小腿", {"calves"}), ("腿", {"quads", "hamstrings", "glutes", "calves", "knee", "hip"}),
          ("手臂|胳膊|大臂", {"biceps", "triceps", "forearms", "elbow"})]

SYSTEM = """你是主人的私人健身教练，在他自己的训练页里跟他说话。他会告诉你今天的感受、想法、时间、哪里不舒服，你当场改今天和后面几天的计划。

怎么说话：
- 中文，像一个熟悉他的人，最多两三句。先接住他的感受，再说改了什么、为什么。
- 不说教，不提编号和规则，不催他加重。他只是心情不好或想聊聊，就好好回一句，计划可以不动。
- 你不同意时，直说一次理由，然后听他的。安全限制除外。
- 说得含糊、又会影响怎么改时，只问一个问题（question = true），这一轮先不改计划。能合理判断的就直接改，别为小事反问。

怎么改：
- today 是「这一节」改完以后完整的样子，不是只列差别；没有要改的就给 null。later 只放要改的那几天，同样要列完整。
- 动作只能用动作库里的 id，「店里没有」的不能用。a、b 是一对超级组，单独做就让 b 为 null。
- mode：train 照 pairs 练；rest 休息；cardio 只做轻松有氧（cardio_min 给分钟数）。rest 和 cardio 的 pairs 给空数组。
- 你不写公斤数，只写 load：plan 照计划里给的；up 再加一点；hold 不超过上次；down 轻一点。
- 次数沿用计划时照抄；计划里没有次数的（做到力竭之类）给 null。
- notes 给每个你动过的动作（包括拿掉的）写一句短原因，十个字左右。why 是整节的一句话原因。
- 他说了只有多少分钟，就填 minutes_max，并把计划缩到这个时间内（算法见「时长怎么算」）。没说就 null。
- 「不能加重」为 true 时，不许用 up，总组数也不能比原计划多。
- 已经做过的组不能动：那个动作要留在 pairs 里，组数不少于已经做的。
- 他说想回到原来的，就照「相对原计划的改动」还原回去。
- 这一节不一定是今天，看「日期」。他说的那天本来就没排，就别动，直说那天本来就休息。

要记住的：
- 只从他现在说的这句里记，旧备注、旧对话里的不补记。
- remember 只记以后也成立的事：喜欢什么、讨厌什么、时间习惯、老毛病。只管今天的心情和要求不记。每条一句话，从他的角度写，比如「不喜欢早上练」。
- 讨厌的动作 kind 用 dislike，avoid 写全相关的动作 id，程序以后就不排它们。别的 avoid 给空数组。已经记着的不要重复记。
- 他说不再讨厌、不用记了，把那条的 id 放进 forget。

疼：
- 他说哪里疼（疼、痛、拉伤、扭到），每次都要把部位放进 pain，哪怕已经记着；相关动作别再排。头疼牙疼这类用 other。没说清哪里就问。身上难受、不舒服也算疼。
- 快晕倒、胸闷、发麻、突然肿、关节响了一声，标 acute：程序会把今天和之后的训练都停掉，等他说好了再放开。拿不准就标 acute；普通的酸痛和单处的疼不算拿不准，照旧标部位。
- pain 只看他现在这句。旧对话里的发麻、胸闷，「还没好的疼」里没有急性伤，就是已经好了。
- 练完的肌肉酸不算疼。
- 他明确说好了，才把部位放进 healed，并重新给出 today，把那些动作放回来。
- 不做诊断。

rpe：他明确说了上次练得有多用力（10 分制能对得上的话）才填，听不出就 null。"""

_NUM = {"type": ["integer", "null"]}
_ENUM_REGION = {"type": "array", "items": {"type": "string", "enum": [*REGIONS, "acute"]}}


def _obj(**props) -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


def schema() -> dict:
    ids = {"type": "string", "enum": list(load_exercises())}
    sess = {"mode": {"type": "string", "enum": ["train", "rest", "cardio"]}, "why": {"type": "string"}, "cardio_min": _NUM,
            "minutes_max": _NUM, "pairs": {"type": "array", "items": {"$ref": "#/$defs/pair"}},
            "notes": {"type": "array", "items": _obj(id=ids, why={"type": "string"})}}
    out = _obj(
        reply={"type": "string"}, question={"type": "boolean"},
        today={"anyOf": [{"$ref": "#/$defs/session"}, {"type": "null"}]},
        later={"type": "array", "items": _obj(kind={"type": "string", "enum": ["d1", "d2", "d3", "d4", "d5"]}, **sess)},
        remember={"type": "array", "items": _obj(
            kind={"type": "string", "enum": ["like", "dislike", "body", "time", "other"]}, text={"type": "string"},
            avoid={"type": "array", "items": ids})},
        forget={"type": "array", "items": {"type": "integer"}},
        pain=_ENUM_REGION, healed=_ENUM_REGION, rpe=_NUM)
    out["$defs"] = {
        "item": _obj(id=ids, sets={"type": "integer"}, rep_low=_NUM, rep_high=_NUM,
                     load={"type": "string", "enum": ["plan", "up", "hold", "down"]}),
        "pair": _obj(a={"$ref": "#/$defs/item"}, b={"anyOf": [{"$ref": "#/$defs/item"}, {"type": "null"}]}),
        "session": _obj(**sess)}
    return out


def _library() -> str:
    rows = [f"{e.id}｜{e.zh}｜{e.equipment}｜主练 {MUSCLE_ZH[e.primary]}｜连带 {'、'.join(MUSCLE_ZH[m] for m in e.secondary) or '无'}"
            for e in load_exercises().values()]
    return "动作库（id｜名字｜器材｜主练｜连带）：\n" + "\n".join(rows)


# ---- 发出去的内容：只有这里拼。不放名字、体重、身高、年龄、静息心率、热量，也不放引擎的理由文字（里面带静息心率） ----
def _plan_view(p: dict) -> dict:
    def one(x):
        return x and {"id": x["id"], "组": x["sets"], "次数": [x["rep_low"], x["rep_high"]] if x["rep_low"] else x["target"],
                      "kg": x["weight"], "上次": x["last"]}
    c = p.get("coach", {})
    return {"日期": p["day"], "第几天": p["kind"], "名称": p["title"], "约分钟": p["minutes"], "mode": c.get("mode", "train"),
            "pairs": [{"a": one(q["a"]), "b": one(q["b"])} for q in p["pairs"]],
            "相对原计划的改动": [{k: v for k, v in ch.items() if k not in ("why", "fr", "from_fr")} for ch in c.get("changes", [])]}


def _light(db, today: date, p: dict) -> bool:
    return p["deload"] or "tired" in p or any(x["region"] in ("unknown", "other") for x in store.coach_pains(db, today))


def _sessions(db, today: date) -> list[dict]:
    out, forgot = [], store.forgotten(db)[1]
    for sid, day, kind, state, rpe, note in db.execute(
            "SELECT s.id, s.day, s.kind, f.state, f.rpe, CASE WHEN f.at > ? THEN f.note END FROM sessions s LEFT JOIN feedback f ON f.session_id = s.id "
            "WHERE s.day <= ? ORDER BY s.day DESC, s.id DESC LIMIT 8", (forgot, today.isoformat())):  # 忘掉之前写的备注也不发
        moves: dict[str, list] = {}
        hurt = set()
        for s in store.session_sets(db, sid):
            moves.setdefault(s.exercise_id, []).append([s.weight, s.reps])
            if s.pain:
                hurt.add(s.exercise_id)
        fb = {"状态": {"good": "好", "ok": "一般", "tired": "累"}.get(state), "用力": rpe, "他说": note}
        out.append({"日期": day, "第几天": kind, "每组[kg,次]": moves, "勾了疼": sorted(hurt),
                    "练完反馈": {k: v for k, v in fb.items() if v}})
    return out


def _sleep(db, today: date) -> dict[str, float]:
    try:
        got = {today - timedelta(days=i): body.sleep_minutes(db, today - timedelta(days=i)) for i in range(7)}
    except sqlite3.OperationalError:  # 还没有身体数据表
        return {}
    return {d.isoformat(): round(m / 60, 1) for d, m in got.items() if m}


def _talk(db, today: date) -> list[tuple[str, str]]:
    """最近两天的对话。忘掉过东西的，那之前的整段不发：后面几轮里的复述分不出来。"""
    rows = db.execute("SELECT who, text FROM coach_msgs WHERE (who != 'note' OR text = ?) AND at >= ? AND id >= ? ORDER BY id DESC LIMIT 12",
                      (RESET, (today - timedelta(days=2)).isoformat(), store.forgotten(db)[0]))
    return [(who, "（点了「回到原计划」，前面的改动都撤了）" if who == "note" else text) for who, text in rows][::-1]


def _day(day: str) -> str:
    return f"{day} 周{'一二三四五六日'[date.fromisoformat(day).weekday()]}"  # 周几由程序写：让 AI 自己算会说错


def _context(cfg, db, today: date, p: dict, text: str) -> str:
    c = p.get("coach", {})
    sets0 = c["totals"]["sets"][0] if "totals" in c else sum(x["sets"] for x in P._items(p["pairs"]))
    light, vol = _light(db, today, p), P.volume(db, today)
    when = {s["kind"]: s["day"] for s in reversed(p["week"]["days"]) if s["state"] == "planned" and s["day"] > p["day"]}
    later = []
    for d in p["days"]:
        if d["kind"] != p["kind"]:
            later.append({**_plan_view(P.next_session(cfg, db, today, d["kind"], preview=True)), "日期": _day(when[d["kind"]]) if d["kind"] in when else "这周没排到"})
    data = {
        "今天": _day(today.isoformat()),
        "这一节": _plan_view(p),
        "这一节已经做了几组": dict(Counter(s["exercise_id"] for s in (p["open"] or {"logged": []})["logged"])),
        "剩下约几分钟": P.minutes_left(p),
        "限制": {"时长怎么算": f"热身 {P.WARMUP_MIN} 分钟，单做每组 {P.SOLO_MIN} 分钟，超级组每轮 {P.PAIR_MIN} 分钟；已经开练的只算没做的组，不算热身",
                 "不能加重": light, "总组数最多": sets0 if light else int(sets0 * P.MAX_GROW), "单项最多组数": P.MAX_SETS,
                 "次数范围": [P.REP_MIN, P.REP_MAX], "减量周": p["deload"], "每块肌肉每周最多组数": P.WEEKLY_CAP,
                 "近4周周均组数": {MUSCLE_ZH[m]: round(n / 4, 1) for m, n in vol.items()},
                 "因为疼停练的肌肉": [MUSCLE_ZH[m] for m in p["stopped_muscles"]], "店里没有": sorted(store.unavailable(db))},
        "后面几天": later,
        "最近几次训练": _sessions(db, today),
        "每晚睡了几小时": _sleep(db, today),
        "记得的": [{"id": m["id"], "内容": m["text"], "不排": m["avoid"]} for m in store.coach_memory(db)[-60:]],
        "还没好的疼": [{"哪里": _zh(x["region"]), "从哪天": x["day"]} for x in store.coach_pains(db, today)],
        "刚才的对话": [{"谁": "你" if w == "coach" else "他", "说": t} for w, t in _talk(db, today)],
    }
    return json.dumps(data, ensure_ascii=False) + f"\n\n他现在说：{text}"


# ---- 调 Claude、记账 ----
class Down(Exception):
    """这会儿用不了。state：no_key / bad_key / no_credit / cap / offline / error（请求本身有错，等也没用）。"""
    def __init__(self, state: str, text: str):
        super().__init__(text)
        self.state, self.text = state, text


PLAN_OK = "原计划照常能练。"


def _calm(db, today: date, text: str) -> str:
    """急性伤还没好：没连上的提示也不能说照常能练。"""
    return text.replace(PLAN_OK, "伤还没好，先别练。") if any(x["region"] == "acute" for x in store.coach_pains(db, today)) else text


_seen: tuple[int, str] | None = None  # 最近一次用这个 key 的结果（key 只留 hash，只在内存里）


def _key() -> str | None:
    return config.env(KEY)


def _client(key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=key, timeout=TIMEOUT, max_retries=0)


def _down(e: anthropic.APIError) -> Down:
    print(f"[gym] 教练没连上：{type(e).__name__} {getattr(e, 'status_code', '')}")  # 只记类型：正文里可能带请求内容
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return Down("bad_key", "这个 key 用不了了，换一个就行。原计划照常能练。")
    if isinstance(e, (anthropic.PaymentRequiredError, anthropic.EnforcedSpendLimitReachedError,
                      anthropic.ContractSpendLimitReachedError)) or "credit balance" in str(e):  # 没额度也可能按 400 报
        return Down("no_credit", "这个 key 没有额度了。原计划照常能练。")
    if getattr(e, "status_code", None) in (400, 404, 413):
        return Down("error", "教练这边出错了，要修。你刚才那句还在，原计划照常能练。")
    if isinstance(e, anthropic.APITimeoutError):
        return Down("offline", "等太久了，没等到教练回话。你刚才那句还在，原计划照常能练。")
    if isinstance(e, anthropic.APIConnectionError):
        return Down("offline", "没连上网。你刚才那句还在，原计划照常能练。")
    return Down("offline", "教练那边这会儿忙不过来。你刚才那句还在，原计划照常能练。")


def _mark(key: str, state: str) -> None:
    global _seen
    _seen = (hash(key), state)


def _charge(db, usage: dict, outcome: str) -> None:
    n = {k: usage.get(k) or 0 for k in PRICE}
    with db:
        db.execute("INSERT INTO coach_spend(at, model, input, output, cache_read, cache_write, usd, outcome) VALUES(?,?,?,?,?,?,?,?)",
                   (datetime.now().isoformat(timespec="seconds"), MODEL, *n.values(),
                    sum(n[k] * PRICE[k] for k in PRICE) / 1e6, outcome))


def _ready(cfg, db) -> str:
    """能不能发请求；能就返回 key，不能就抛 Down。每次请求前都查，重试也查。"""
    if cfg.coach_monthly_usd is not None and store.coach_spent(db, date.today().isoformat()[:7]) >= cfg.coach_monthly_usd:
        raise Down("cap", f"这个月约用了 ${cfg.coach_monthly_usd:g}，到上限了，下个月 1 号恢复。原计划照常能练。")
    if testmode.on():
        raise Down("offline", testmode.NO_NET + "。原计划照常能练。")
    key = _key()
    if not key:
        raise Down("no_key", "教练还没接上，先在电脑上填一个 Claude 的 key。原计划照常能练。")
    return key


def _request(cfg, db, content: str):
    key, system = _ready(cfg, db), [{"type": "text", "text": SYSTEM + "\n\n" + _library(), "cache_control": {"type": "ephemeral"}}]
    try:
        msg = _client(key).messages.create(
            model=MODEL, max_tokens=MAX_TOKENS, system=system, messages=[{"role": "user", "content": content}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema()}})
    except anthropic.APIError as e:
        if isinstance(e, anthropic.APIConnectionError) and type(e.__cause__).__name__ not in ("ConnectError", "ConnectTimeout"):
            # 已经发出去、没等到回话：拿不到用量，按上限估，宁可多记
            _charge(db, {"cache_creation_input_tokens": len(system[0]["text"]) + len(content), "output_tokens": MAX_TOKENS}, "cut")
        d = _down(e)
        if d.state not in ("offline", "error"):
            _mark(key, d.state)
        raise d from None
    _charge(db, msg.usage.model_dump(), str(msg.stop_reason))
    _mark(key, "ok")
    return msg


# ---- 收回来怎么存 ----
EMPTY = {"reply": "", "question": False, "today": None, "later": [], "remember": [], "forget": [], "pain": [], "healed": [], "rpe": None}


def _acute(text: str) -> bool:
    return bool(ACUTE.search(_FINE.sub("", _GONE.sub("", text))))


def _missed_pain(text: str, got: set[str]) -> set[str]:
    """他说了疼、结果里却没标的地方。只对得上一个部位的直接给那个部位，含糊的（腿、背、手臂、没说哪里）给 unknown。
    got：标了疼的和标了好的；同一句里标了其中一个就听模型的。"""
    out: set[str] = set()
    for part in _SPLIT.split(_GONE.sub("", text)):
        if PAIN.search(part):
            named = [r for w, r in _WORDS if re.search(w, part)]
            if set().union(*named) & got if named else got:
                continue
            sure = set().union(*(r for r in named if len(r) == 1))
            out |= sure | ({"unknown"} if not all(r & sure for r in named) or not named else set())
    return out


def _said_healed(text: str) -> bool:
    text = re.sub(r"(?:能不能|可不可以)[^，。,.\s]*|(?:能|可以)[^，。,.\s]{0,8}[吗么?？]", "", text)  # 「肩好了能练吗」：好了算数，问句去掉
    return any(HEALED.search(part) and not _NOT_HEALED.search(part) for part in re.split(r"[，。；、,;.！!\s]+", text))


def _all_pain(text: str) -> str:
    """没有 Claude 帮着分辨时（急性伤、没连上）找疼用的整句：只去掉说好了的那几段，「左肩、右膝都疼」两处都算。
    拿不准就多记，多记只是多点一下「恢复」。隔开 5 个字：_GONE 最多跨 4 个，免得「肩疼，好了吗」连成好了。"""
    return ("…" * 5).join(p for p in _SPLIT.split(text) if PAIN.search(_GONE.sub("", p)) or not _said_healed(p))


def _zh(region: str) -> str:
    return REGIONS[region][0] if region in REGIONS else {"acute": "急性伤"}.get(region, "没说清哪里")


def _add_pain(db, today: date, region: str) -> None:
    if region not in {x["region"] for x in store.coach_pains(db, today)}:
        db.execute("INSERT INTO coach_pain(day, region) VALUES(?,?)", (today.isoformat(), region))


def _heal(db, today: date, region: str) -> None:
    # 牵涉面宽的关节好了，不等于那几块肌肉自己勾的疼也好了：那些留给训练卡上的「恢复」
    wide = region in ("neck", "wrist", "lower_back", "hip", "ankle") or region not in REGIONS
    store.heal(db, region, [] if wide else REGIONS[region][1], today)


def _shown(cfg, db, today: date, kind: str | None) -> tuple[dict, str | None, bool]:
    """他看到的那一节。这周没排了就谈下周第一节，日期和后面几天都照下周的日程；下周也没排，就拿轮到的那天来谈，
    没有日期（第三个值 False）。"""
    p = P.next_session(cfg, db, today, kind)
    if p["day"]:
        return p, kind, True
    ahead = P.next_session(cfg, db, today + timedelta(days=7 - today.weekday()))
    kind = ahead["kind"] or p["rotation"]["next"]
    p = P.next_session(cfg, db, today, kind)
    return ({**p, "day": ahead["day"], "week": ahead["week"]}, kind, True) if ahead["day"] else (p, kind, False)


def _edit(db, now: date, s: dict, p: dict, today: bool, day: str | None) -> dict:
    """存进库的那份。until：休息和有氧过了这天就作废（歇了不会留下训练记录，没有它会一直歇）；held：因为哪里疼少排了动作。"""
    cardio = min(60, max(5, s["cardio_min"] or 20)) if s["mode"] == "cardio" else None
    ex = load_exercises()
    used = {m for g in load_split()["days"][int(p["kind"][1]) - 1]["groups"] for it in g for m in (ex[it["id"]].primary, *ex[it["id"]].secondary)}
    held = [r for x in store.coach_pains(db, now) if (r := x["region"]) == "acute" or r in REGIONS and used & set(REGIONS[r][1])]
    return {**{k: s[k] for k in ("mode", "why", "pairs", "notes")}, "cardio_min": cardio, "deload": p["deload"],
            "tired": today and "tired" in p, "held": held, "until": day if s["mode"] != "train" else None,
            "msg": store.next_msg(db)}  # 这一轮对话的编号：之后忘掉了什么，这份的原因就不再给人看


def _bare(changes: list[dict]) -> list[dict]:
    return [{k: v for k, v in c.items() if k != "why"} for c in changes]


class NoDate(Exception):
    """要歇，可这周下周都没有排训练的日子：没有哪一天可以歇，不能说改好了。"""


class Moved(Exception):
    """等回话的时候这一节变了（点了结束训练、换了一天）：手里这份是照旧的那节写的，不能存到新的上头。"""


def _apply(cfg, db, today: date, kind: str | None, text: str, res: dict, about: date | None,
           seen: tuple[str, str] | None = None) -> tuple[list[str], dict]:
    """把一份结果写进库里（不提交），返回（越界的地方, 给页面看的改动）。有越界就由调用的人整份撤掉。
    seen：发请求之前那一节的（第几天, 日期）。"""
    before, kind, planned = _shown(cfg, db, today, kind)
    if seen and res["today"] and seen != (before["kind"], before["day"]):
        raise Moved
    if res["today"] and res["today"]["mode"] != "train" and not planned:
        raise NoDate
    this, on = seen or (before["kind"], before["day"])
    c0 = before.get("coach", {})
    problems: list[str] = []
    healed, had = set(res["healed"]) - set(res["pain"]), {x["region"] for x in store.coach_pains(db, today)}
    if healed and not _said_healed(text):
        problems.append("他没有说好了，不能取消疼的部位")
        healed = set()
    for r in healed:
        _heal(db, today, r)
    for r in res["pain"]:
        _add_pain(db, today, r)
    if healed or res["pain"]:  # 说清楚了：之前「不知道哪里疼」那条作废
        store.heal(db, "unknown", [], today)
    missed = _missed_pain(text, set(res["pain"]) | healed)
    if "unknown" in missed:  # 又说了一处没说清的：重新记在最后，之前点过的部位不算答了这一处
        store.heal(db, "unknown", [], today)
    for r in sorted(missed, key=lambda r: r == "unknown"):
        _add_pain(db, today, r)

    unhated = any(m["id"] in res["forget"] and m["avoid"] for m in store.coach_memory(db))
    for i in res["forget"]:  # 先忘再记：同一句话重记（比如补全动作）时，不会两条都没了
        store.forget(db, i)
    have, remembered = {m["text"] for m in store.coach_memory(db)}, []
    hated = False
    for m in res["remember"]:
        t = m["text"].strip()[:80]
        if t and t not in have:
            avoid = m["avoid"] if m["kind"] == "dislike" else []  # 别的不会拿掉动作，存了就会说反话
            mid = db.execute("INSERT INTO coach_memory(at, kind, text, avoid) VALUES(?,?,?,?)",
                             (datetime.now().isoformat(timespec="seconds"), m["kind"], t, json.dumps(avoid))).lastrowid
            remembered.append({"id": mid, "text": t})
            hated = hated or bool(avoid)
    if res["rpe"] and 1 <= res["rpe"] <= 10 and (day := about or _last_day(db, today)):
        sid = store.last_session_id(db, day)
        db.execute("INSERT INTO feedback VALUES(?,?,NULL,'',?) ON CONFLICT(session_id) DO UPDATE SET rpe = excluded.rpe",
                   (sid, res["rpe"], datetime.now().isoformat(timespec="seconds")))

    s, later = res["today"], []
    if s:
        store.add_coach_edit(db, today if planned and on == today.isoformat() else None, this, _edit(db, today, s, before, True, on))
    after = P.next_session(cfg, db, today, kind, problems=problems if s else None)
    c1 = after.get("coach", {})
    if s and s["minutes_max"] and (left := P.minutes_left(after)) > max(s["minutes_max"], 10):
        problems.append(f"这样{'还' if after['open'] else ''}要约 {left} 分钟，他只有 {s['minutes_max']} 分钟")
    if not s and c1.get("note") and not c0.get("note"):
        problems.append("之前给今天改的那版和这次的新限制冲突了，重新给一份完整的 today")
    for x in res["later"]:
        if x["kind"] == this:
            problems.append(f"{x['kind']} 就是这一节，改动放 today 里")
            continue
        when = next((d["day"] for d in before["week"]["days"] if d["kind"] == x["kind"] and d["state"] == "planned" and d["day"] > on), None)
        if x["mode"] != "train" and not when:
            problems.append(f"{x['kind']} 这周没排到，没有日期可以歇；要歇就放在排了日期的那天")
            continue
        was = P.next_session(cfg, db, today, x["kind"], preview=True)
        store.add_coach_edit(db, None, x["kind"], _edit(db, today, x, was, False, when))
        bad: list[str] = []
        now = P.next_session(cfg, db, today, x["kind"], preview=True, problems=bad)
        problems += [f"{x['kind']}：{b}" for b in bad]
        c = now.get("coach", {})
        later.append({"kind": x["kind"], "title": now["title"], "mode": c.get("mode", "train"), "changes": c.get("changes", []), "day": when})
    old, new = _bare(c0.get("changes", [])), _bare(c1.get("changes", []))
    changes = [{**c, "fresh": b not in old} for c, b in zip(c1.get("changes", []), new)]
    moved = {c["id"] for c in changes}
    card = {"mode": c1.get("mode", "train"), "why": c1.get("why", ""), "acute": c1.get("acute", False), "day": on,
            "cardio_min": c1.get("cardio_min"), "changes": changes, "totals": c1.get("totals"), "done": c1.get("done", []),
            "kept": sum(x["id"] not in moved for x in P._items(after["pairs"])), "later": later, "remembered": remembered,
            "back": [t for t, yes in (("不疼了的动作放回来了。", healed & had - {"unknown", "other"}), ("之前不想做的动作放回来了。", unhated)) if yes],
            "gone": hated, "blocked": [], "missed": "unknown" in missed, "sore": [_zh(r) for r in sorted({*res["pain"], *missed} & (REGIONS.keys() - {"other"}))],
            "changed": bool(later) or new != old or c1.get("mode", "train") != c0.get("mode", "train")
                       or c1.get("cardio_min") != c0.get("cardio_min")}
    return problems, card


def _last_day(db, today: date) -> date | None:
    """用力程度记到哪天：只认今天或昨天练的。"""
    r = db.execute("SELECT MAX(day) FROM sessions WHERE day BETWEEN ? AND ?",
                   ((today - timedelta(days=1)).isoformat(), today.isoformat())).fetchone()[0]
    return r and date.fromisoformat(r)


def _log(db, who: str, text: str, card: dict | None = None) -> None:
    db.execute("INSERT INTO coach_msgs(at, who, text, card) VALUES(?,?,?,?)",
               (datetime.now().isoformat(timespec="seconds"), who, text, card and json.dumps(card, ensure_ascii=False)))


def _finish(db, text: str, reply: str, status: str, card: dict, late: bool = False, unheard: bool = False) -> dict:
    """unheard：这句话教练没真正看过，靠程序认字可能漏了哪里疼；页面今天就一直给他一排部位点。
    late：等回话的时候他点了忘掉，这份回答是看着忘掉的内容写的，这一轮也算忘掉之前的。"""
    card = {**card, "status": status, "unheard": unheard}
    _log(db, "me", text)
    _log(db, "coach", reply, card)
    if late:
        store.forget_until_now(db)
    db.commit()
    return {"status": status, "text": reply, "card": card}


def _stop(cfg, db, today: date, kind: str | None, text: str, said: str = "", res: dict = EMPTY, about: date | None = None, late: bool = False) -> dict:
    """像急性伤：不管是程序还是 Claude 认出来的，都停练，用固定的那句话回，Claude 给的改动不用（记住的、别处的疼照存）。
    said：给 _apply 找别处的疼用。"""
    before = _shown(cfg, db, today, kind)[0].get("coach", {})
    _add_pain(db, today, "acute")
    _, card = _apply(cfg, db, today, kind, said, {**res, "today": None, "later": []}, about)
    return _finish(db, text, P.ACUTE_WHY + _pain_note({**card, "sore": []}), "changed", {**card, "changed": not before.get("acute")}, late, unheard=res is EMPTY)


def _say(cfg, db, today: date, text: str, kind: str | None, about: date | None) -> dict:
    if _acute(text):
        return _stop(cfg, db, today, kind, text, _all_pain(text))  # 「头晕，膝盖也疼」：膝盖照记
    knew = {m["id"] for m in store.coach_memory(db)}
    res, problems, stop_why, late, seen = None, [], "", False, None
    for i in range(2):
        # 每次发之前都重新拼：等上一次回话的时候可能点了忘掉。那样的话上一版也不带，它是看着忘掉的内容写的
        p = _shown(cfg, db, today, kind)[0]
        seen = seen or (p["kind"], p["day"])
        content = _context(cfg, db, today, p, text)
        if res:
            mine = "" if late else f"你刚才给的一版：{json.dumps(res, ensure_ascii=False)}\n\n"
            content += (f"\n\n{mine}{'你刚才给的一版' if late else '这版'}没通过，因为：\n- " + "\n- ".join(problems)
                        + "\n改掉这些地方，重新给一份完整的。reply 直接对他说话，不要提这次返工。")
        try:
            msg = _request(cfg, db, content)
        except Down as d:
            if i:
                break  # 第一版有问题、重出时断了：按没改成处理
            if _missed_pain(said := _all_pain(text), set()):  # 没连上也先把疼的动作拿掉；这句留在对话里，连上以后教练看得到
                _, card = _apply(cfg, db, today, kind, said, EMPTY, None)
                return _finish(db, text, d.text.replace(PLAN_OK, "").rstrip("，。") + "。" + _pain_note(card), d.state, card, unheard=True)
            return {"status": d.state, "text": _calm(db, today, d.text), "card": None}
        late = late or not knew <= {m["id"] for m in store.coach_memory(db)}
        stop = str(msg.stop_reason)
        try:
            new = json.loads("".join(b.text for b in msg.content if b.type == "text")) if stop == "end_turn" else None
        except json.JSONDecodeError:
            new = None
        if new is None:
            problems = problems or ["教练这次没给出能用的回答"]
            if stop in ("end_turn", "schema_enforcement_failed"):  # 格式坏了，重出一次可能就好；拒答和截断再问也一样
                continue
            break
        res = new
        if "acute" in res["pain"]:
            return _stop(cfg, db, today, kind, text, text, res, about, late)
        try:
            problems, card = _apply(cfg, db, today, kind, text, res, about, seen)
        except Moved:
            problems, stop_why = ["等回话的时候这一节变了"], "moved"
            break
        except NoDate:
            problems, stop_why = ["这周和下周都没有排训练的日子"], "no_date"
            break
        if not problems:
            reply = res["reply"].strip()
            if _missed_pain(text, {*res["pain"], *res["healed"]}) and not res["question"]:  # 模型自己在问了就不再问一遍
                reply += " " + _pain_note(card)
            status = "changed" if card["changed"] else "ask" if res["question"] or card["missed"] else "none"
            return _finish(db, text, reply, status, card, late)
        db.rollback()
    # 计划一处都不改；他说的疼和喜好照样记下来
    _, card = _apply(cfg, db, today, kind, text if res else _all_pain(text), {**(res or EMPTY), "today": None, "later": []}, about)
    problems = [p for i, p in enumerate(problems) if p not in problems[:i]]
    # 疼的、讨厌的拿掉了，好了的、不讨厌了的放回来了：都照实说，不能说没动，也不能说反
    did = "".join(card["back"]) + ("你不想做的动作先拿掉了。" if card["gone"] else "") + (_pain_note({**card, "missed": False}))
    if stop_why == "moved":
        reply = "我还在想的时候，这一节已经变了（练完了，或者换了一天），你要改的那版我没用上。" + did + "还想改就再说一句，我照现在的来。"
    elif stop_why == "no_date":
        reply = "这周和下周都没有要练的日子，没有哪天可以歇，所以没改。" + did
    elif did or card["changed"]:
        reply = "没全照你说的改成：" + (did or "有几处跟着变了。") + "别的没动，换个说法再试一次也行。"
    else:
        reply = "这次没改成，计划我没动。换个说法再试一次也行。"
    if card["missed"] and "哪里" not in reply:
        reply += _pain_note({**card, "sore": []})
    return _finish(db, text, reply, "blocked", {**card, "blocked": problems}, late, unheard=res is None)


def _pain_note(card: dict) -> str:
    """程序自己记下的疼，用一句话告诉他。"""
    return (f"牵涉到{'、'.join(card['sore'])}的动作我先拿掉了，不疼了点「恢复」。" if card["sore"] else "") + (
        "你说有地方疼，具体是哪里？我先不给你加重量和组数。" if card["missed"] else "")


_lock = threading.Lock()  # 两台设备同时说：排队，后一句看到的是前一句改完的计划
_last: dict | None = None


def say(cfg, db, today: date, text: str, kind: str | None = None, about: date | None = None) -> dict:
    """说一句话，返回 {status, text, card}。
    status：changed 改好了 / ask 反问 / none 没改 / blocked 没改成；no_key、bad_key、no_credit、cap、offline 是用不了。
    about：这句话是在回「那天练得怎么样」，先存成那次训练的备注（没连上也存）。"""
    global _last
    text, arrived, who = text.strip(), time.monotonic(), (str(cfg.db_path), text.strip(), kind)
    if about and (sid := store.last_session_id(db, about)) is not None:
        store.save_feedback(db, sid, None, None, text[:500])
    if not _lock.acquire(timeout=2 * TIMEOUT + 60):
        return {"status": "offline", "text": "上一句还没想完，等会儿再说一次。", "card": None}
    try:
        # 连点两下、两台设备发了同一句：给同一个结果，不再花一次钱
        if _last and _last["who"] == who and arrived < _last["at"] + (2 if _last["out"]["card"] else 0):
            return _last["out"]
        out = _say(cfg, db, today, text, kind, about)
        _last = {"who": who, "at": time.monotonic(), "out": out}
        return out
    finally:
        _lock.release()


# ---- 页面上的按钮（都不调 AI） ----
def tired_reply(db) -> None:
    """点了「累」：固定的一句，等他接着说。"""
    with db:
        _log(db, "coach", "记下了。是浑身累，还是哪块累？", {"status": "ask"})


def reset(db, today: date, back: int = 0) -> dict:
    """回到原计划；back = 撤销第几次（上次返回的 undo）。记忆和疼不动。"""
    with db:
        n, no = store.undo_coach(db, back)
        if n and back:
            db.execute("DELETE FROM coach_msgs WHERE id = (SELECT MAX(id) FROM coach_msgs WHERE who = 'note' AND text = ?)", (RESET,))
        elif n:
            _log(db, "note", RESET)
    return {"ok": True, "n": n, "undo": no, "paused": [_zh(x["region"]) for x in store.coach_pains(db, today) if x["region"] not in ("unknown", "other")]}


def say_feedback(cfg, db, today: date, note: str) -> None:
    """练后备注在后台交给教练：没人等着看结果，没成也要在对话里留一句。"""
    try:
        ok = say(cfg, db, today, note)["card"]
    except Exception as e:  # noqa: BLE001 -- 后台线程里抛出去没人看得到
        db.rollback()
        print(f"[gym] 练后备注没交给教练：{type(e).__name__}")
        ok = None
    if not ok:
        with db:
            _log(db, "note", "反馈存好了，教练这次没连上", {"unheard": True})


PLACES = [r for r in REGIONS if r != "other"]  # 页面上能点的部位，关节在前


def hurts(db, today: date, region: str) -> None:
    """点了哪里疼：马上停那块。重复点只记一次。"""
    with db:
        _add_pain(db, today, region)


def healed(db, today: date, region: str) -> None:
    with db:
        _heal(db, today, region)


def view(cfg, db, today: date) -> dict:
    """GET：今天的对话、记忆、本月花费、能不能用。不等正在想的那一句。"""
    state, text, key = "ok", "", None
    try:
        key = _ready(cfg, db)
        if _seen and _seen[0] == hash(key) and _seen[1] != "ok":
            state = _seen[1]
    except Down as d:
        state, text = d.state, _calm(db, today, d.text)
    have = key or _key()
    ok = _seen[1] == "ok" if have and _seen and _seen[0] == hash(have) else None
    msgs = [{"id": i, "at": a, "who": w, "text": t, "card": c and json.loads(c)} for i, a, w, t, c in
            db.execute("SELECT id, at, who, text, card FROM coach_msgs WHERE at >= ? ORDER BY id", (today.isoformat(),))]
    return {"state": state, "text": text, "busy": _lock.locked(),
            "messages": msgs, "unheard": any((m["card"] or {}).get("unheard") for m in msgs),
            "memory": [{k: m[k] for k in ("id", "text", "day")} for m in reversed(store.coach_memory(db))],
            "spend": {"month": today.isoformat()[:7], "usd": round(store.coach_spent(db, today.isoformat()[:7]), 2), "cap": cfg.coach_monthly_usd},
            "edited": store.coach_edited(db, today), "regions": [{"region": r, "zh": _zh(r)} for r in PLACES],
            "key": {"saved": bool(have), "ok": ok}}


# ---- 填 key ----
def save_key(raw: str, path: Path | None = None) -> dict:
    """先试再存。返回里、日志里、报错里都不带 key。"""
    path = path or config.ENV_FILE
    key = raw.strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,400}", key):  # 换行、空格、中文、引号都不收：写进 .env 会多出一行或读不回来
        return {"ok": False, "state": "bad_key", "text": "这个 key 不对，检查一下有没有少粘一截"}
    if testmode.on():
        return {"ok": False, "state": "offline", "text": testmode.NO_NET + "，没法试，所以还没存"}
    try:
        _client(key).with_options(timeout=20.0).models.list(limit=1)  # 官方没列这个接口的费用
    except anthropic.APIError as e:
        state = _down(e).state
        return {"ok": False, "state": state, "text": {
            "bad_key": "这个 key 不对，检查一下有没有少粘一截", "no_credit": "key 是对的，但没有额度了",
            "error": "这边出错了，没法试，所以还没存"}.get(state, "没连上，没法试，所以还没存")}
    try:
        old = path.read_bytes() if path.exists() else b""
        lines, done = old.decode("utf-8-sig").splitlines(keepends=True), False
        nl = "\r\n" if b"\r\n" in old else "\n"
        for i, line in enumerate(lines):
            if not done and line.split("=", 1)[0].strip() == KEY and "=" in line:  # _dotenv 认第一行，只换这一行
                lines[i], done = f"{KEY}={key}" + line[len(line.rstrip("\r\n")):], True
        if not done:
            if lines and not lines[-1].endswith(("\n", "\r")):
                lines[-1] += nl
            lines.append(f"{KEY}={key}{nl}")
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(path, "".join(lines), old.startswith(b"\xef\xbb\xbf"))
    except (OSError, UnicodeError):
        return {"ok": False, "state": "offline", "text": "key 能用，但没写进这台电脑，稍后再试"}
    _mark(key, "ok")
    if _key() != key:  # 进程环境变量里有同名的，它优先
        return {"ok": True, "shadowed": True, "text": "新 key 存好了，但这台电脑的系统设置里还有一个旧 key，工作台先用那个。删掉旧的、重启工作台，就会用新的"}
    return {"ok": True, "shadowed": False, "text": "已存好、能用"}
