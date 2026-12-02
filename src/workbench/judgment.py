"""越用越懂你：每周日从近 4 周的改动记录（log.db 里的 change，带用户说的原因）找出重复的做法，
最多提 3 条「以后默认这样？」。用户点「好」才写进规则书 07-个人档案/AI记忆/我的规则.md（没配记忆文件夹时写 日程规则.md），点「不用」就记住、不再提。
建议存在 data/suggestions.json：{"week", "items": [{"id", "text", "evidence", "status": new|ok|no}], "rejected": [...]}。"""
import json
import threading
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

import anthropic
from pydantic import BaseModel

from workbench import chat, log, memory
from workbench.weekly import week_id

RULES = "日程规则.md"
MIN_DAYS = 3   # 同一类做法至少出现在几天，才值得提
MAX_ITEMS = 3
PROMPT = """下面是用户近 4 周改日程的记录（每行：日期 开始时间 改了什么｜用户说的原因），和同期的完成记录。
找出用户反复做的同一类调整，最多 3 条，每条写成一句问句，以「以后默认这样？」或类似的问法结尾，例如「有课的早上你 4 次都坐 7:33，以后默认坐 7:33？」。
规则：
· 只根据下面的记录，不猜；同一类调整至少出现在 3 个不同的日子才提，evidence 写那几天的日期（YYYY-MM-DD，照抄记录里的）。
· 不提新任务，不提要用户更努力、更早起这类要求；不责备，不说「落后」「没完成」。
· 已经是规则的、用户拒绝过的不要再提（列在最后）。
· rule 写成用户点「好」以后要记进规则的陈述句，例如「有课的早上默认坐 7:33 的 6B，迟到几分钟也行。」
· section 写这条属于 作息 / 通勤 / 三餐 / 每天的习惯 / 精力 / 健身 / 学习与项目 / 社交 里的哪一节。
· 没有值得提的就返回空列表。"""


class Suggestion(BaseModel):
    text: str             # 问用户的那句
    evidence: list[str]
    rule: str = ""        # 用户点「好」以后写进规则的陈述句
    section: str = "其他"  # 写进规则书的哪一节


class Suggestions(BaseModel):
    items: list[Suggestion]


def _store(cfg) -> Path:
    return Path(cfg.db_path).with_name("suggestions.json")


def _rules(cfg) -> Path:
    return Path(cfg.schedule_json).parent / RULES


def _load(cfg) -> dict:
    p = _store(cfg)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"week": None, "items": [], "rejected": []}


def _save(cfg, data: dict) -> None:
    p = _store(cfg)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def generate(cfg, client=None, today: date | None = None) -> dict:
    today = today or date.today()
    with closing(log.connect(log.path_for(cfg))) as db:
        changes = log.changes(db, today - timedelta(days=27), today)
        done = log.between(db, today - timedelta(days=27), today)
    data = _load(cfg)
    rules = memory.context(cfg) if getattr(cfg, "memory_dir", None) else (
        _rules(cfg).read_text(encoding="utf-8-sig") if _rules(cfg).exists() else "")
    week, items = week_id(today), []
    if len(changes) >= MIN_DAYS:
        if client is None:
            key = chat._key()
            if not key:
                raise chat.NoKey("还没设置 ANTHROPIC_API_KEY")
            client = anthropic.Anthropic(api_key=key)
        lines = [f"{c['day']} {c['start'] or ''} {c['title']}｜{c['note'] or ''}" for c in changes]
        dones = [f"{d['day']} {d['start'] or ''} {d['title']}" for d in done if d["kind"] == "done"]
        old = "\n".join(["已有规则：", rules or "（无）", "拒绝过的：", *data["rejected"]])
        msg = client.messages.parse(
            model=chat.MODEL, max_tokens=4000, output_format=Suggestions,
            messages=[{"role": "user", "content": PROMPT + "\n\n改动：\n" + "\n".join(lines) +
                       "\n\n完成：\n" + ("\n".join(dones) or "（无）") + "\n\n" + old}])
        seen = {c["day"] for c in changes}
        for s in msg.parsed_output.items:
            ev = sorted(set(s.evidence) & seen)  # 只认记录里真有的日子
            text = s.text.strip()
            known = text in data["rejected"] or text in rules or (s.rule.strip() and s.rule.strip() in rules)
            if len(ev) >= MIN_DAYS and text and not known:
                items.append({"id": f"{week}-{len(items) + 1}", "text": text, "rule": s.rule.strip() or text,
                              "evidence": ev, "status": "new", "section": s.section.strip() or "其他"})
            if len(items) == MAX_ITEMS:
                break
    data = _load(cfg)  # 调模型要几十秒：重新读，别盖掉这期间点的「不用」（12-01 审计）
    data.update(week=week, items=items)
    _save(cfg, data)
    return data


def answer(cfg, sid: str, ok: bool, today: date | None = None) -> dict:
    """ok：写进 日程规则.md；否则记进 rejected。找不到 id 抛 KeyError。"""
    data = _load(cfg)
    item = next((i for i in data["items"] if i["id"] == sid), None)
    if item is None:
        raise KeyError(sid)
    if item["status"] != "new":  # 答过了（比如点了两下）
        return {"ok": True}
    if ok and getattr(cfg, "memory_dir", None):
        one = lambda s: " ".join(s.split())  # 模型给的句子可能带换行，记忆一条只能一行
        out = memory.remember(cfg, "规则", one(item.get("rule") or item["text"]), section=one(item.get("section") or "其他"),
                              source="工作台", today=today)
        if "error" in out:
            return {"ok": False, "error": out["error"]}
    elif ok:
        p = _rules(cfg)
        text = p.read_text(encoding="utf-8-sig") if p.exists() else (
            "# 日程规则（用户批准过的）\n\n工作台每周提的建议，用户点了「好」的记在这里。"
            "排程时优先级在学校日历和「给日程助手的话」之后、默认规则之前。\n\n")
        if not text.endswith("\n"):
            text += "\n"
        tmp = p.with_suffix(".tmp")
        tmp.write_text(text + f"- {(today or date.today()).isoformat()}：{item.get('rule') or item['text']}\n",
                       encoding="utf-8")
        tmp.replace(p)
    else:
        data["rejected"].append(item["text"])
    item["status"] = "ok" if ok else "no"
    _save(cfg, data)
    return {"ok": True}


_lock = threading.Lock()
_thread: threading.Thread | None = None
_tried: set[tuple[str, str]] = set()  # （存放位置，周）：这个进程已经自动开始过的


def start(cfg, today: date | None = None) -> bool:
    global _thread
    with _lock:
        if _thread and _thread.is_alive():
            return False

        def run():
            try:
                generate(cfg, today=today)
            except Exception:  # nosec B110 -- 没 key、断网：这周就不提，下次进程重启再试
                pass

        _thread = threading.Thread(target=run, daemon=True)
        _thread.start()
        return True


def auto(cfg, today: date | None = None) -> dict:
    """对话框打开时来要：周日、这周还没生成、这个进程也没试过，就在后台生成。返回还没答的建议。"""
    today = today or date.today()
    week, data = week_id(today), _load(cfg)
    k = (str(_store(cfg)), week)
    if today.weekday() == 6 and data["week"] != week and k not in _tried:
        _tried.add(k)
        start(cfg, today=today)
    if _thread and _thread.is_alive():
        return {"state": "working", "items": []}
    return {"state": "ready" if data["week"] else "none", "items": [i for i in data["items"] if i["status"] == "new"]}
