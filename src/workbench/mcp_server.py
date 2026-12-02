"""工作台的 MCP 服务（stdio）：给 Claude 读日程、健身、地图进度、复习清单；能写的只有复习清单（追加、打勾）、完成记录 / 问题、日程。"""
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import UnexpectedToolError

from workbench import bus, dayflow, french, gcal, i18n_content, log, memory, schedule_edit, vault_log
from workbench.config import load_config
from workbench.gym import body, plan, store
from workbench.gym.rules import load_exercises
from workbench.review import Conflict, add_items, load_courses, toggle
from workbench.schedule import today_view, week_view

ROOT = Path(__file__).resolve().parents[2]
STARTED = time.time()


def _stale() -> bool:
    """进程起来之后代码或配置又改过：Claude Code 不会自己重启 MCP，内存里还是旧代码。"""
    files = [*Path(__file__).parent.rglob("*.py"), ROOT / "data/config.json"]
    return any(f.stat().st_mtime > STARTED for f in files if f.exists())


class _Server(MCPServer):
    """MCP 库默认把工具崩溃的原文藏起来，客户端只看到「Error executing tool <名字>」。
    这里只有用户自己的 Claude 在调，藏着只会让人查不出原因（11-29：旧进程读新配置 KeyError 一天多没人知道），所以把异常带回去。"""

    async def call_tool(self, name, arguments, context=None):
        try:
            return await super().call_tool(name, arguments, context)
        except UnexpectedToolError as e:
            cause = e.__cause__ or e
            hint = "；workbench 的 MCP 进程比代码旧，在 Claude Code 里重连 workbench（/mcp）再试" if _stale() else ""
            raise UnexpectedToolError(f"{e}: {type(cause).__name__}: {cause}{hint}") from cause


mcp = _Server("workbench")


def _db():
    # 只读打开：写库的只有网页服务，两个进程不抢
    return closing(sqlite3.connect(Path(load_config().db_path).resolve().as_uri() + "?mode=ro", uri=True))


@mcp.tool()
def today() -> dict:
    """今天的安排。rows 是全部行 [开始, 结束, 文字, 类型]；now 是现在正在做的行，next 是接下来那一行，past 是已经过去的行。
    source 是数据来源（schedule 日程表 / timetable 学校课表）；error 不为空表示今天还没排。"""
    now = datetime.now().astimezone()
    v = today_view(load_config(), now)
    t = now.strftime("%H:%M")
    def end(r):  # 没写结束（睡觉行）和网页一样按 30 分钟算；过午夜的行（23:00–00:30）当作做到今天结束
        if not r[1]:
            return "%02d:%02d" % divmod(int(r[0][:2]) * 60 + int(r[0][3:5]) + 30, 60)
        return r[1] if r[1] > r[0] else "24:00"
    return {**v, "now": [r for r in v["rows"] if r[0] <= t < end(r)], "past": [r for r in v["rows"] if end(r) <= t]}


@mcp.tool()
def week() -> dict:
    """从今天起 7 天的日程。days 里每天有 date、head（当天标题）、note、rows（[开始, 结束, 文字, 类型]），没排的日子 rows 为空。"""
    return week_view(load_config(), date.today())


def _body(db, today: date) -> dict | None:
    try:
        b = body.summary(db, load_config(), today)
    except sqlite3.OperationalError:  # 还没建过身体数据表
        return None
    keys = ("goal", "status", "trend", "targets", "rings", "lost", "progress")
    return {**{k: b[k] for k in keys}, "adjust": b["adjusts"][-1] if b["adjusts"] else None}


@mcp.tool()
def gym_overview() -> dict:
    """健身总览。next：下一次练什么（day 日期、kind 五分化第几天 d1–d5、title、warmup 热身步骤、pairs 每项 a/b 动作带建议重量 weight、次数范围或 target、技巧 note、主练 primary / 辅助 secondary 肌肉、理由 reason；
    week.done/week.n 是本周已练几次/共几次；stopped_muscles 是因为疼暂停的肌群；deload 是否减量周）。
    next.tired 只在今天要练且昨晚睡不到 6 小时时才有（sleep_min 睡了多少分钟、reason 一句话理由）：这时每项已少一组、重量不加。
    next.coach 只在教练插过手（或有动作因为疼、讨厌被拿掉）时才有：mode train 照 pairs 练 / rest 休息 / cardio 轻松有氧 cardio_min 分钟；why 原因；
    edited 是不是教练改过；changes 和原计划比改了哪些；acute 为 true 是像急性伤，别劝练。next.pains 是还没好的疼的部位。排训练和回答练什么都以 next 里现在这份为准。
    body：体重目标和每日营养，没设目标或没数据时 goal 为 null、其余为 null。goal 目标（start_kg、target_lo–target_hi、end_day）；
    status 现在比计划线 on 在线上/ahead 快/behind 慢/nodata（diff 差几 kg）；trend 最近每周变化 kg；lost 已减几 kg、progress 0–1；
    targets 今天的三个目标（热量 kcal、蛋白质 g、喝水 ml）及各自理由，排日程写一句话理由时用它；rings 今天四个环的进度；
    adjust 本周热量调整（delta kcal、reason），没有就是 null。volume_4w：最近 4 周每个肌群的组数。recent：最近几次训练（日期、计划名、是否减量）。"""
    today = date.today()
    try:
        with _db() as db:
            recent = store.sessions_between(db, today - timedelta(days=27), today)[-5:]
            return {"next": plan.next_session(load_config(), db, today), "volume_4w": plan.volume(db, today),
                    "recent": [{"day": d.isoformat(), "kind": k, "deload": dl} for d, k, dl in recent], "body": _body(db, today)}
    except sqlite3.Error as e:
        return {"error": f"健身数据库读不了：{e}"}


@mcp.tool()
def gym_history(exercise_id: str | None = None, days: int = 28) -> dict:
    """最近 days 天（含今天）的训练记录，新的在前。sessions 里每次有 day、kind、deload 和 sets（动作 id、中文名、第几组、重量 kg、次数、pain 是否疼）。
    exercise_id 只看某个动作（id 见 gym_overview 里的 pairs）。days 限在 1–3650。"""
    days = min(max(days, 1), 3650)
    ex = load_exercises()
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    try:
        with _db() as db:
            rows = db.execute(
                "SELECT s.id, s.day, s.kind, s.deload, t.exercise_id, t.set_no, t.weight, t.reps, t.pain "
                "FROM sessions s JOIN sets t ON t.session_id = s.id WHERE s.day >= ? AND (? IS NULL OR t.exercise_id = ?) "
                "ORDER BY s.day DESC, s.id DESC, t.exercise_id, t.set_no", (since, exercise_id, exercise_id)).fetchall()
    except sqlite3.Error as e:
        return {"error": f"健身数据库读不了：{e}"}
    out: dict[int, dict] = {}
    for sid, day, kind, deload, eid, n, w, reps, pain in rows:
        s = out.setdefault(sid, {"day": day, "kind": kind, "deload": bool(deload), "sets": []})
        s["sets"].append({"exercise_id": eid, "zh": ex[eid].zh if eid in ex else eid, "set_no": n,
                          "weight": w, "reps": reps, "pain": bool(pain)})
    return {"sessions": list(out.values())}


def _route() -> dict:
    """读学习路线；实验列表读不到就当空的，工具照样回答。"""
    from workbench import practice, route
    cfg = load_config()
    try:
        exps = practice.exps(cfg)
    except Exception:
        exps = []
    return route.status(cfg, exps)


def _week(out: dict) -> dict | None:
    return next((w for w in out.get("weeks", []) if w["n"] == out.get("week")), None)


@mcp.tool()
def learning_progress() -> dict:
    """8 周大模型学习路线的进度：week 现在第几周、goal 这周目标、done/total 路线上做完几步/一共几步、code 是编码课通过数（passed/total/labs/levels）。"""
    try:
        out = _route()
    except OSError:
        return {"error": "路线笔记暂时读不了，过一会再试"}
    w = _week(out)
    return {**({"error": out["error"]} if "error" in out else {}), "week": out.get("week"), "goal": w["goal"] if w else None,
            "done": out["done"], "total": out["total"], "code": out.get("code")}


@mcp.tool()
def learning_route() -> dict:
    """8 周学习路线今天要走的几步。清晨排程用：日程里写「学习路线：<today 第一步标题>（<课号>）（2 小时）」，弹窗会链到这一课；
    周六日 budget 是 240（4 小时），可拆成两段；都放在早上 8:00 以后。today 每步有 kind、id、title、min（分钟）。
    next 为 None 且 stuck 为 false 才是走完了；stuck 为 true 是剩下的课都还没写（看 missing），先排别的。"""
    try:
        out = _route()
    except OSError:
        return {"error": "路线笔记暂时读不了，过一会再试"}
    n, w = out["next"], _week(out)
    return {**({"error": out["error"]} if "error" in out else {}),
            "week": {k: w[k] for k in ("n", "title", "goal", "start")} if w else None,
            "today": [{k: t[k] for k in ("kind", "id", "title", "min")} for t in out.get("today", [])], "budget": out.get("budget"),
            "next": {k: n[k] for k in ("kind", "id", "title")} if n else None,
            "done": out["done"], "total": out["total"], "stuck": out.get("stuck", False), "missing": out["missing"]}


@mcp.tool()
def review_status(course: str | None = None) -> dict:
    """每门课的复习进度：name、exam 考试日期、days_left 还剩几天、exam_note、done/total 完成数、todo 还没完成的章节。
    course 只看这一门（名字就是课程文件夹名）。"""
    today = date.today()
    return {"courses": [{
        "name": c.name,
        "exam": c.exam.isoformat() if c.exam else None,
        "days_left": (c.exam - today).days if c.exam else None,
        "exam_note": c.exam_note,
        "done": sum(i.done for i in c.items),
        "total": len(c.items),
        "todo": [i.text for i in c.items if not i.done],
    } for c in load_courses(load_config().courses_dir) if course in (None, c.name)]}


@mcp.tool()
def write_review_checklist(course: str, items: list[str], exam: str | None = None) -> dict:
    """给一门课写复习清单（工作台复习页 2 秒内自己刷新）。course 必须是已有的课程文件夹名，不会新建课程。
    items 每条是一行章节文字，可以带 [[笔记链接]]；已有的章节（去掉空白后文字相同）跳过，只在清单末尾追加，已有的行（包括打过勾的）绝不改动。
    exam 是考试日期 YYYY-MM-DD，只在文件里还没写考试日期时补上（已有日期、写的不是日期、或者「考试」写了两遍，都不动）。
    返回 added 新增几条、skipped 跳过几条、exam_written 这次有没有写进考试日期；出错时返回 error。"""
    try:
        d = date.fromisoformat(exam) if exam and re.fullmatch(r"\d{4}-\d{2}-\d{2}", exam) else None
    except ValueError:
        d = None
    if exam and d is None:
        return {"error": "exam 要写成 YYYY-MM-DD"}
    try:
        added, skipped, written = add_items(load_config().courses_dir, course, items, d)
    except (ValueError, Conflict) as e:
        return {"error": str(e)}
    except OSError:
        return {"error": "复习清单文件暂时写不了（可能被别的程序占着），稍后再试"}
    return {"added": added, "skipped": skipped, "exam_written": written}


@mcp.tool()
def check_review_item(course: str, item: str, done: bool = True) -> dict:
    """在一门课的复习清单里给一章打勾（done=False 取消打勾），工作台复习页马上看到。
    course 是课程文件夹名；item 是章节文字，照 review_status 里 todo 的写法，写其中一段能唯一认出那一章也行。
    认不出或认出好几章时返回 error 和 candidates，问清用户再调。"""
    cfg = load_config()
    c = next((c for c in load_courses(cfg.courses_dir) if c.name == course), None)
    if c is None:
        return {"error": f"没有这门课：{course}"}
    want = " ".join(item.split())
    hits = [i for i in c.items if " ".join(i.text.split()) == want] or [i for i in c.items if want and want in i.text]
    if len(hits) != 1:
        return {"error": "没认出是哪一章" if not hits else "有好几章都对得上", "candidates": [i.text for i in (hits or c.items)][:20]}
    try:
        toggle(cfg.courses_dir, c.path, hits[0].line_no, hits[0].text, done)
    except (ValueError, Conflict) as e:
        return {"error": str(e)}
    except OSError:
        return {"error": "复习清单文件暂时写不了（可能被别的程序占着），稍后再试"}
    return {"item": hits[0].text, "done": done}


@mcp.tool()
def open_questions(course: str | None = None) -> dict:
    """还没弄懂的问题（id、course、title 问题、note、at 记下的时间）。course 只看这一门。"""
    with closing(log.connect(log.path_for(load_config()))) as db:
        return {"questions": log.open_questions(db, course)}


@mcp.tool()
def resolve_question(id: int) -> dict:
    """把一个没弄懂的问题标成已解决（id 见 open_questions）。用户说这个问题弄懂了时调用。"""
    cfg = load_config()
    with closing(log.connect(log.path_for(cfg))) as db:
        if not log.resolve(db, id):
            return {"error": "没有这条问题，或者它不是问题"}
        vault_log.resolve(cfg, id, log.course_of(db, id) or "")  # 笔记副本打勾，失败不影响
        return {"resolved": id}


def _day(s: str | None) -> date:
    return date.fromisoformat(s) if s else date.today()


@mcp.tool()
def log_done(title: str, day: str | None = None, start: str | None = None, course: str | None = None,
             note: str | None = None) -> dict:
    """记一件做完的事（工作台主页会打勾）。在知识库里和用户一起做完一件事（复习完一章、写完作业、练完一组题）时调用。
    title 写做了什么；对应日程里的某一行时，title 照抄那一行的文字、start 写它的开始时间 HH:MM，主页上那一格就会显示已完成。
    day 是 YYYY-MM-DD，默认今天；course 是课程文件夹名（可选）；note 一两句补充（可选）。同一件重复记只算一次。"""
    try:
        with closing(log.connect(log.path_for(load_config()))) as db:
            return {"id": log.add(db, "done", title, _day(day), start=start, course=course, note=note, source="claude")}
    except (ValueError, sqlite3.Error) as e:
        return {"error": str(e)}


@mcp.tool()
def french_due() -> dict:
    """法语复习技能（revision-francais）开场调：今天到期的规则（最多 5 条，错得多的在前），每条带名字、总次数、
    用户自己最近说错的 3 句（examples）、当前间隔天数。有到期的才放下「复习进行中」标记，法语老师钩子这时只给很短的提示。
    没有到期的：rules 为空，top 是错得最多的那 1 条（问用户要不要加练）。"""
    c, t = load_config(), date.today()
    try:
        rules = french.due(c, t)
        top = next(iter(french.stats(c, t)["rules"]), None)
    except (OSError, sqlite3.Error) as e:
        return {"error": str(e)}
    return {"rules": rules, "top": None if rules else top}


@mcp.tool()
def french_record(results: list[dict], extra: bool = False) -> dict:
    """复习做完时调：results 是 [{"regle": slug, "ok": true/false}]。做对升一档（1→3→7→14→30 天），做错回到 1 天；
    extra=true 是没到期时的加练，做对不改档位。会删掉「复习进行中」标记；用户中途停了也要调，一条没判就传 []。返回每条的下次复习日期。"""
    try:
        return {"results": french.record(load_config(), results, date.today(), extra)}
    except (ValueError, sqlite3.Error) as e:
        return {"error": str(e)}


@mcp.tool()
def translations_todo(limit: int = 200) -> dict:
    """工作台页面上出现过、还没有法语 / 英语译文的中文内容（日程、新闻、课名、健身动作……）。
    翻好用 add_translations 写回。界面默认法语（用户 11-26），清晨排程顺手清一批。"""
    return {"texts": i18n_content.todo(load_config(), limit)}


@mcp.tool()
def add_translations(items: list[dict]) -> dict:
    """写回译文：items = [{"zh": 原文一字不改, "fr": 自然的法语, "en": 自然的英语}]。课名、人名、地名、代码照抄原样。
    要像年轻法国人平时说的，不要逐字翻；时间、数字、符号（· — ：）保持原样。返回收了几条。"""
    try:
        return {"saved": i18n_content.add(load_config(), items)}
    except (OSError, ValueError) as e:
        return {"error": str(e)}


@mcp.tool()
def log_question(course: str, question: str, note: str | None = None) -> dict:
    """记一个用户还没弄懂的问题（会出现在工作台「课程复习」那门课下面，等他回头再看）。
    course 是课程文件夹名；question 用一句话写清问题；note 写目前卡在哪、相关课件页码（可选）。"""
    cfg = load_config()
    try:
        with closing(log.connect(log.path_for(cfg))) as db:
            qid = log.add(db, "question", question, date.today(), course=course, note=note, source="claude")
        vault_log.question(cfg, qid, course, question, note, date.today())  # 抄进那门课的「没懂的问题」，失败不影响
        return {"id": qid}
    except (ValueError, sqlite3.Error) as e:
        return {"error": str(e)}


def _undo_path(cfg) -> Path:
    return Path(cfg.db_path).with_name("undo.json")


def record_change(cfg, day: str, pairs: list, note: str, reason: str | None, source: str,
                  descriptions: dict | None = None) -> dict | None:
    """改完日程以后：记一笔 change（记录失败不影响改动），改的是今天就同步手机日历，返回同步结果（不是今天返回 None）。"""
    first = next((r for pair in pairs for r in pair if r), None)
    try:
        with closing(log.connect(log.path_for(cfg))) as db:
            log.add(db, "change", note, date.fromisoformat(day), start=first[0] if first else None,
                    note=(reason or "").strip() or None, source=source)
    except (ValueError, sqlite3.Error):
        pass
    if day != date.today().isoformat() or not pairs or not getattr(cfg, "gcal_dir", None):
        return None  # 没配手机日历（11-24 起提醒改走 Bark）就不同步
    return gcal.sync(day, pairs, descriptions, cfg=cfg, tz=cfg.timezone, words=cfg.day_words)


def edit_pairs(op: dict, out: dict) -> list[tuple[str, list]]:
    """schedule_edit.edit 的一次改动拆成 [(哪天, (改前, 改后))]：挪到别的日子 = 原来那天删、新那天加。"""
    day, to = op.get("day"), op.get("to_day") or op.get("day")
    old, new = out.get("old"), out.get("new")
    if "note" not in out:
        return []
    if op.get("op") == "move" and to != day:
        return [(day, (old, None)), (to, (None, new))]
    return [(day, (old, new))]


@mcp.tool()
def edit_schedule(op: str, day: str, start: str, title: str | None = None, end: str | None = None,
                  to_day: str | None = None, to_start: str | None = None, to_end: str | None = None,
                  new_title: str | None = None, kind: str | None = None) -> dict:
    """改日程的一行（工作台页面马上看到，并给第二天清晨的排程留一句话，它照着改两周日程表）。今天的变化（晚了、超时、不做了）用 replan_today。
    op：move 挪时间（to_day 默认原日期、to_start、to_end）/ update 改文字或类型（new_title、kind）/ add 加一件（start、end、title、kind）/ delete 删一件。
    move/update/delete 用 day（YYYY-MM-DD）+ start（HH:MM）+ title 找那一行，title 照抄 today/week 里那一行的文字。
    kind 是 class 课 / must 习惯 / proj 项目 / flex 可选 / life 生活，加一件默认 flex。返回 note（留给排程的那句话）、calendar（今天的手机日历同步结果）或 error。"""
    a = {k: v for k, v in locals().items() if v is not None}
    cfg = load_config()
    try:
        out = schedule_edit.edit(cfg.schedule_json, a)
    except (schedule_edit.Conflict, ValueError, KeyError, TypeError) as e:
        return {"error": str(e)}
    except OSError:
        return {"error": "日程文件暂时写不了，稍后再试"}
    res = {"note": out.get("note", "没有变化")}
    for d, pair in edit_pairs(a, out):
        cal = record_change(cfg, d, [pair], out["note"], None, "chat")
        if cal is not None:
            res["calendar"] = cal
    return res


@mcp.tool()
def replan_today(reason: str | None = None, push_start: str | None = None, push_title: str | None = None,
                 minutes: int | None = None, ops: list[dict] | None = None, descriptions: dict | None = None) -> dict:
    """用户今天变了（晚了、超时了、做完了、不想做了）就用它改今天剩下的，直接改、不用先问（能撤销）。
    两种用法给且只给一种：
    · 推后：push_start + push_title（照抄 today 里那一行）+ minutes。从那一行起往后推，课、通勤、睡觉不动，先压自由时间，放不下的在 overflow 里。
    · 改几件：ops = [{"op": "move"|"update"|"add"|"delete", "start", "title", ...}]（字段同 edit_schedule，不用写 day，只能改今天；删之前要先问过用户）。
    reason 填用户原话里的原因，没说就不填。新加的行在 descriptions 里按标题写两三句（做什么、做完的标志），会写进手机日历。
    返回 note、moved（改后的「HH:MM 标题」）、overflow（今天放不下的）、calendar（手机日历同步结果，有 error 要照实告诉用户）或 error。"""
    cfg = load_config()
    day = date.today().isoformat()
    push = {"start": push_start, "title": push_title, "minutes": minutes} if push_start or push_title else None
    if push and (not push_start or not push_title or not isinstance(minutes, int)):
        return {"error": "推后要同时给 push_start、push_title 和 minutes（推后几分钟，整数）"}
    try:
        out = dayflow.replan(cfg.schedule_json, day=day, push=push, ops=ops, reason=reason, undo_path=_undo_path(cfg),
                             words=cfg.day_words)
    except (schedule_edit.Conflict, ValueError, KeyError, TypeError) as e:
        return {"error": str(e)}
    except OSError:
        return {"error": "日程文件暂时写不了，稍后再试"}
    cal = record_change(cfg, day, out["pairs"], out["note"], reason, "chat", descriptions)
    return {"note": out["note"], "moved": [f"{n[0]} {n[2]}" for _, n in out["pairs"] if n],
            "overflow": out["overflow"], "calendar": cal}


@mcp.tool()
def undo_replan() -> dict:
    """撤销最近一次 replan_today（今天又被改过就撤不了）。返回 note、calendar 或 error。"""
    cfg = load_config()
    try:
        out = dayflow.undo(cfg.schedule_json, _undo_path(cfg))
    except schedule_edit.Conflict as e:
        return {"error": str(e)}
    except OSError:
        return {"error": "日程文件暂时写不了，稍后再试"}
    except ValueError:  # undo.json 写到一半坏了
        return {"error": "撤销记录坏了，这次撤不了；直接说要改回什么"}
    return {"note": out["note"], "calendar": record_change(cfg, out["day"], out["pairs"], out["note"], None, "chat")}


@mcp.tool()
def recent_changes(days: int = 28) -> dict:
    """最近 days 天日程被改的记录（title 是改了什么，note 是用户说的原因，source 是对话框 chat / 页面 web）。
    想知道用户平时怎么调整、有什么习惯时看它。"""
    end = date.today()
    with closing(log.connect(log.path_for(load_config()))) as db:
        return {"changes": log.changes(db, end - timedelta(days=max(days, 1) - 1), end)}


@mcp.tool()
def remember(file: str, text: str, section: str | None = None, replaces: str | None = None) -> dict:
    """把用户说的长期的事记进 AI 记忆（知识库 07-个人档案/AI记忆/）。file 是 USER（用户是谁）、MEMORY（长期记住的事）、
    规则（排程、健身、学习的长期规则，要给 section，如 作息 / 通勤 / 健身 / 学习与项目）。text 一行一条。
    和已有条目矛盾时先读那个文件，把旧条目的原文给 replaces，旧的会挪进同目录的 _历史归档.md。只是今天的事不要记，用 replan_today。
    SOUL 只有用户能改。返回改了什么，或 error。"""
    return memory.remember(load_config(), file, text, section=section, replaces=replaces, source="Claude Code")


@mcp.tool()
def undo_remember() -> dict:
    """撤销最近一次 remember（文件之后又被改过就撤不了）。"""
    return memory.undo_remember(load_config())


@mcp.tool()
def recent_log(days: int = 7) -> dict:
    """最近 days 天的完成记录和问题（kind = done / question，resolved=1 表示问题已解决），按日期排。"""
    end = date.today()
    with closing(log.connect(log.path_for(load_config()))) as db:
        return {"entries": log.between(db, end - timedelta(days=max(days, 1) - 1), end)}


next_bus = mcp.tool()(bus.next_bus)  # 公交实时到站，说明写在 bus.next_bus 里


def main():
    os.chdir(ROOT)  # data/config.json 和配置里的相对路径（比如 db_path）都按仓库根目录找
    mcp.run()


if __name__ == "__main__":
    main()
