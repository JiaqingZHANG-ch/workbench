import asyncio
import json
import logging
import math
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from typing import Literal

import anthropic
from pydantic import BaseModel, Field

import threading

from workbench import backup, chat, events, french, french_daily, freereps, health, i18n_content, judgment, layout, log, map_sync, mcp_server, memory, notes, practice, progress, quant, remind, vault_log, weekly
from workbench.config import load_config
from workbench.gym import body, plan, store
from workbench.gym.rules import MUSCLES, load_exercises
from workbench.review import Conflict, load_courses, load_weights, toggle
from workbench.schedule import today_view, week_view
from workbench.schedule_edit import _write_atomic
from workbench import schedule_edit


def _warm_route():
    """启动时后台先读一遍路线（U 盘冷读约 600ms，之后编码课和练习场各自的缓存让它 ~12ms）。"""
    try:
        api_route()
    except Exception:
        pass


@asynccontextmanager
async def lifespan(app):
    events.release_on_exit()
    health.log_startup()  # 配置问题写进 data/autostart.log，不再悄悄走样
    try:
        quant.start()  # 配了 data/quant-live.json 才起后台刷新线程
    except Exception:  # noqa: BLE001 -- 量化配置再怎么坏也不能让整个工作台起不来
        logging.getLogger(__name__).exception("量化后台没起来")
    task = asyncio.create_task(events.watch(load_config))
    nag = asyncio.create_task(remind.loop(load_config))  # 到点经 Bark 推提醒；没设 BARK_KEY 就空转
    bak = asyncio.create_task(backup.loop(load_config))  # 每天备一份 data/ 到 C 盘
    init = asyncio.create_task(asyncio.to_thread(_mirror))  # 启动时重写一次编码课副本和技能清单底账，不卡启动
    warm = asyncio.create_task(asyncio.to_thread(_warm_route))
    yield
    quant.stop()
    warm.cancel()
    init.cancel()
    task.cancel()
    nag.cancel()
    bak.cancel()


app = FastAPI(lifespan=lifespan)
# 手机走 Tailscale 连回来：JS/CSS 约 1MB 不压太慢。Starlette 默认不压 text/event-stream，SSE 不受影响
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def same_site_writes_only(request, call_next):
    """别的网页能悄悄往 localhost 发 POST（撤销重排、重置练习、花钱刷周报）：浏览器标了跨站的写请求一律不收。
    自己的页面是 same-origin；MCP 和测试不走浏览器，不带这些头，照常。
    另外只认本机和 Tailscale 的主机名：DNS rebinding（恶意域名解析到 127.0.0.1）时 Host 是对方的域名，读写都不给。"""
    h = request.headers.get("host", "")
    name = h if h.endswith("]") else h.rsplit(":", 1)[0]  # 去掉端口；[::1] 本身带冒号
    # 空的：不走浏览器的客户端（浏览器一定带 Host，rebinding 只能从浏览器来）
    if name not in ("", "localhost", "127.0.0.1", "[::1]", "testserver") and not name.endswith(".ts.net"):
        return JSONResponse({"detail": "只接受本机或 Tailscale 地址"}, status_code=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        site, origin = request.headers.get("sec-fetch-site"), request.headers.get("origin")
        host = request.headers.get("host", "")
        if site in ("cross-site", "same-site") or (origin and origin != "null" and origin.split("://", 1)[-1] != host):
            return JSONResponse({"detail": "只接受工作台自己页面发来的修改"}, status_code=403)
    return await call_next(request)


@app.get("/api/events")
async def api_events():
    async def stream():
        q = events.subscribe()
        try:
            yield ": live\n\n"
            while True:
                try:
                    kind = await asyncio.wait_for(q.get(), 15)
                except TimeoutError:
                    yield "event: ping\ndata: 1\n\n"  # 心跳：浏览器 40 秒收不到就当断了（注释行到不了页面，所以用具名事件）
                    continue
                if kind is None:  # 服务要停了
                    return
                yield f"data: {json.dumps({'kind': kind})}\n\n"
        finally:  # 浏览器断开时 Starlette 会取消这里
            events.unsubscribe(q)
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
async def api_health():
    """自启脚本和看门狗用：真去查一下库、日程和配置。卡死时这里根本回不来，脚本等 5 秒就重启。"""
    return await health.report()


@app.get("/api/version")
def api_version():
    return {"web": events.web_version()}


@app.get("/api/today")
def api_today():
    return today_view(load_config(), datetime.now().astimezone())


@app.get("/api/review")
def api_review():
    cfg = load_config()
    today = date.today()

    out = []
    for c in load_courses(cfg.courses_dir):
        nxt = next((i for i in c.items if not i.done), None)
        out.append({
            "name": c.name,
            "exam": c.exam.isoformat() if c.exam else None,
            "days_left": (c.exam - today).days if c.exam else None,
            "exam_note": c.exam_note,
            "status": c.status, "next_step": c.next_step, "line": c.line, "notes": c.notes,
            "done": sum(i.done for i in c.items),
            "total": len(c.items),
            "next": {"text": nxt.text, "link": nxt.link} if nxt else None,
            "items": [{"line_no": i.line_no, "done": i.done, "text": i.text,
                       "link": i.link} for i in c.items],
            "path": str(c.path),
        })
    return out


@app.get("/api/note")
def api_note(n: str):
    """在工作台里读一篇笔记（复习不跳 Obsidian，用户 11-30）：按笔记名找，返回原文，页面自己排版。"""
    try:
        out = notes.read_note(load_config(), n)
    except (OSError, UnicodeDecodeError):
        raise HTTPException(503, "这篇笔记暂时读不了（可能 Obsidian 正占着），等一下再试")
    if not out:
        raise HTTPException(404, f"没找到笔记「{n}」")
    return out


class NoteTrainBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=240)
    action: Literal["generate", "grade"] = "generate"
    mode: Literal["faded", "exam", "interleave"] = "faded"
    problem: dict | None = None
    answer: str = Field("", max_length=4000)
    history: list[dict] = Field(default_factory=list)


@app.post("/api/note/train")
def api_note_train(body: NoteTrainBody):
    """M2 课程笔记 S-F-R-I-D 互动实训：出渐隐推演/法语考官抽查/跨章混考题，并严格按 rubric 批改。"""
    from workbench import note_trainer
    try:
        if body.action == "generate":
            return note_trainer.generate(body.name, body.mode)
        if not body.problem:
            raise HTTPException(400, "缺少题目内容")
        return note_trainer.grade(body.name, body.mode, body.problem, body.answer, body.history)
    except FileNotFoundError:
        raise HTTPException(404, f"没找到笔记「{body.name}」")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, UnicodeDecodeError):
        raise HTTPException(503, "这篇笔记暂时读不了，等一下再试")


@app.get("/api/note/file")
def api_note_file(p: str):
    """笔记里 ![[图片]] 嵌的图。只给图片；svg 里的脚本不让跑。"""
    f = notes.find_file(load_config(), p)
    if not f:
        raise HTTPException(404)
    return FileResponse(f, headers={"Content-Security-Policy": "script-src 'none'"})


@app.get("/api/review/weights")
def api_review_weights():
    return load_weights(load_config().courses_dir)


@app.get("/api/week")
def api_week():
    return week_view(load_config(), date.today())


class ToggleBody(BaseModel):
    path: str
    line_no: int
    text: str
    done: bool


@app.post("/api/review/toggle")
def api_review_toggle(b: ToggleBody):
    try:
        toggle(load_config().courses_dir, Path(b.path), b.line_no, b.text, b.done)
    except UnicodeDecodeError:  # 是 ValueError 的子类，要先接
        raise HTTPException(422, "这份复习进度不是 UTF-8 编码（可能被记事本另存过），在 Obsidian 里重新存一下")
    except ValueError:
        raise HTTPException(400, "路径不在课程目录下")
    except OSError:
        raise HTTPException(503, "复习进度暂时写不了（可能 Obsidian 正占着），等一下再点")
    except Conflict as e:
        raise HTTPException(409, str(e))
    _mirror(include_code=False)
    events.publish("review")
    return {"ok": True}


@app.get("/api/config/public")
def api_config_public():
    cfg = load_config()
    return {"vault_name": cfg.vault_name, "map_storage_key": cfg.map_storage_key}


@app.get("/api/map/progress")
def api_map_progress_get():
    try:
        data = map_sync.read(load_config().map_progress_json)
    except OSError:
        raise HTTPException(503, "进度文件暂时读不了，稍后再试")
    if data is None:
        raise HTTPException(404, "还没有保存过地图进度")
    return data


def _log_db():
    return log.connect(log.path_for(load_config()))


@app.get("/api/log")
def api_log(start: date, end: date):
    return log.between(_log_db(), start, end)


class DoneBody(BaseModel):
    day: date
    start: str | None = None
    title: str
    done: bool = True
    note: str | None = None


@app.post("/api/log/done")
def api_log_done(b: DoneBody):
    db = _log_db()
    try:
        log.add(db, "done", b.title, b.day, start=b.start, note=(b.note or '').strip() or None) if b.done else log.undo_done(db, b.day, b.title, b.start)
    except ValueError as e:
        raise HTTPException(400, str(e))
    events.publish("log")
    return {"ok": True}


def _bg(fn) -> None:
    threading.Thread(target=fn, daemon=True).start()


@app.post("/api/schedule/edit")
def api_schedule_edit(op: dict):
    cfg = load_config()
    try:
        out = schedule_edit.edit(cfg.schedule_json, op)
    except schedule_edit.Conflict as e:
        raise HTTPException(409, str(e))
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e))
    except OSError:
        raise HTTPException(503, "日程文件暂时写不了，稍后再试")
    events.publish("schedule")
    for d, pair in mcp_server.edit_pairs(op, out):  # 记一笔改动；今天的同步手机日历，放后台不拖慢页面
        _bg(lambda d=d, pair=pair: mcp_server.record_change(cfg, d, [pair], out["note"], None, "web"))
    return out


class Answer(BaseModel):
    ok: bool


@app.get("/api/suggestions")
def api_suggestions():
    return judgment.auto(load_config())


@app.post("/api/suggestions/{sid}")
def api_suggestion_answer(sid: str, b: Answer):
    try:
        out = judgment.answer(load_config(), sid, b.ok)
    except KeyError:
        raise HTTPException(404, "没有这条建议")
    if out.get("ok") is False:  # 网页只看状态码：没存上要让它知道
        raise HTTPException(409, out.get("error") or "没记上")
    return out


@app.get("/api/memory/changes")
def api_memory_changes():
    return {"items": memory.unseen(load_config())}


@app.post("/api/memory/changes/{cid}")
def api_memory_answer(cid: int, b: Answer):
    try:
        out = memory.answer(load_config(), cid, b.ok)
    except KeyError:
        raise HTTPException(404, "没有这条记忆改动")
    if "error" in out:
        raise HTTPException(409, out["error"])  # 前端看的是状态码，200 带 error 会被当成成功
    events.publish("log")
    return out


@app.post("/api/replan/undo")
def api_replan_undo():
    out = mcp_server.undo_replan()
    if "error" not in out:
        events.publish("schedule")
    return out


class ChatMsg(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatBody(BaseModel):
    messages: list[ChatMsg] = Field(min_length=1, max_length=40)


@app.post("/api/chat")
def api_chat(b: ChatBody):
    if b.messages[-1].role != "user":
        raise HTTPException(400, "最后一条要是用户的话")
    try:
        out = chat.reply([x.model_dump() for x in b.messages])
    except chat.NoKey:
        raise HTTPException(503, "还没设置 API key：照说明在 PowerShell 里存一次 ANTHROPIC_API_KEY")
    except anthropic.AuthenticationError:
        raise HTTPException(503, "API key 不对，重新存一次")
    except anthropic.RateLimitError:
        raise HTTPException(503, "请求太频繁或额度用完了，过一会再试")
    except (anthropic.APIConnectionError, anthropic.APIStatusError) as e:
        if chat.local() and type(e) is anthropic.APIConnectionError:  # 超时也是它的子类，那是模型太慢，不是没启动
            raise HTTPException(503, "连不上本机助手（Ollama 没启动？运行 工具与运行环境/Ollama-启动.ps1 即可）")
        raise HTTPException(503, f"连不上{'本机助手' if chat.local() else ' Claude'}：{getattr(e, 'message', e)}")
    memory.save_turn(load_config(), b.messages[-1].content, out["reply"], out["actions"], datetime.now())
    pages = {"edit_schedule": "schedule", "replan_today": "schedule", "undo_replan": "schedule", "log_gym": "gym",
             "check_review_item": "review"}  # 其余写的都是完成记录 / 问题 / 记忆
    for kind in {pages.get(a["tool"], "log") for a in out["actions"]}:
        events.publish(kind)
    return {"reply": out["reply"], "actions": out["actions"]}  # calls/usage 只给评测，不给前端


@app.get("/api/weekly")
def api_weekly():
    return weekly.auto(load_config())


@app.post("/api/weekly/refresh")
def api_weekly_refresh():
    cfg = load_config()
    weekly.start(cfg)
    return weekly.state(cfg)


@app.get("/api/quant")
def api_quant(range: str = "all"):  # noqa: A002 -- 查询参数就叫 range
    """量化页：5 个在跑的 MT5 账户（只读）。直接返回后台线程缓存的结果，不在请求里连 MT5；没配 data/quant-live.json 返回 configured=false。
    range = today / 7d / all：曲线和增长率按这个时间范围裁，别的值当 all。"""
    return quant.snapshot(range)


@app.get("/api/home/layout")
def api_home_layout_get():
    return layout.read(load_config())


@app.put("/api/home/layout")
def api_home_layout_put(body: dict):
    if not layout.valid(body):
        raise HTTPException(400, "主页排法的格式不对")
    try:
        return layout.write(load_config(), body)
    except OSError:
        raise HTTPException(503, "排法暂时存不了，稍后再试")


# 11-26：按规则计数、进步页、整段话复习、复习技能的后备记录路径
# 11-26：内容翻译记忆（页面默认法语，按钮切中文 / English）
class Missing(BaseModel):
    texts: list[str] = Field(max_length=500)


@app.get("/api/i18n/content")
def api_i18n_content():
    return i18n_content.load(load_config())


@app.post("/api/i18n/missing")
def api_i18n_missing(b: Missing):
    try:
        return {"added": i18n_content.note_missing(load_config(), b.texts)}
    except (OSError, ValueError) as e:
        raise HTTPException(503, str(e))


# 动手练习场：文件夹和记录的读法都在 practice.py
def _practice():
    cfg = load_config()
    return practice.root(cfg), Path(cfg.db_path).with_name("practice.json")


def _rec(name: str = "practice.json") -> tuple[Path, dict]:
    cfg = load_config()
    try:
        return Path(cfg.db_path).with_name(name), practice.record(cfg, name)
    except (OSError, ValueError) as e:  # 读坏了不能当空的再写回，那会盖掉所有做对记录
        raise HTTPException(503, f"练习记录 {name} 暂时读不了，没动它：{e}")


@app.get("/api/practice")
def api_practice_list():
    return practice.exps(load_config())  # 只读展示：记录读坏了也照样列出来


def _known(pid: str, fn, *a):
    try:
        return fn(_practice()[0], pid, *a)
    except KeyError:
        raise HTTPException(404, "没有这个练习")


@app.post("/api/practice/{pid}/check")
def api_practice_check(pid: str):
    r = _known(pid, practice.check)
    if r["ok"]:
        rec, done = _rec()
        done[pid] = date.today().isoformat()
        _write_atomic(rec, json.dumps(done, ensure_ascii=False), False)
        pf, peek = _rec("practice-peek.json")
        if practice.redo_due(peek.get(pid), date.today()):  # 看过答案满 3 天又自己写对了：这题过了
            del peek[pid]
            _write_atomic(pf, json.dumps(peek, ensure_ascii=False), False)
        _mirror()
    return r


@app.post("/api/practice/{pid}/peek")
def api_practice_peek(pid: str):
    """点开了答案。自己做对过、又没看过答案的不记（只是对照）；重写期间又看，重新计 3 天（用户 11-27）。"""
    _known(pid, practice._dir)
    pf, peek = _rec("practice-peek.json")
    if pid not in peek and pid in _rec()[1]:
        return {"ok": True, "peeked": None}
    peek[pid] = date.today().isoformat()
    _write_atomic(pf, json.dumps(peek, ensure_ascii=False), False)
    _mirror()
    return {"ok": True, "peeked": peek[pid]}


class TutorBody(BaseModel):
    round: int = Field(1, ge=1, le=20)


@app.post("/api/practice/{pid}/tutor")
def api_practice_tutor(pid: str, body: TutorBody):
    """编码课实验检查红了：请 AI 老师看一眼（11-27 用户：知道我为什么错，一点点引导我改，不直接给答案）。"""
    from workbench import tutor
    root = _practice()[0]
    _known(pid, practice._dir)
    return tutor.ask(root, pid, body.round, load_config())


# 编码课（11-27）：左侧栏单独一页；实验就是练习场里 课: pyNN 的练习
def _exps():
    return practice.exps(load_config())


def _mirror(include_code: bool = True):
    """编码课进度和技能清单底账抄一份进 Obsidian；读写不了就算了，下次有变化再抄。"""
    from workbench import code_course, skills
    try:
        cfg, exps = load_config(), _exps()
        if include_code:
            code_course.mirror(cfg, exps)
        skills.mirror(cfg, exps)
    except (OSError, ValueError):
        pass


def _code(fn):
    from workbench import code_course, lessons
    try:
        return fn(code_course)
    except lessons.NotReady as e:
        raise HTTPException(404, f"{e}：在 Claude 里说「备编码课」")
    except lessons.BadNote as e:
        raise HTTPException(422, f"这课的笔记有误：{e}")
    except OSError:
        raise HTTPException(503, "课的文件暂时读写不了（可能 Obsidian 正占着），等一下再试")
    except ValueError:
        raise HTTPException(503, "编码课进度文件 data/code-course.json 坏了，没动它；修好再点")


@app.get("/api/code")
def code_list():
    return _code(lambda C: C.list_all(load_config(), _exps()))


@app.get("/api/code/levels")   # 要排在 /api/code/{lid} 前面，不然 levels 会被当成课号
def code_levels():
    return _code(lambda C: C.levels(load_config(), _exps()))


@app.get("/api/code/{lid}")
def code_get(lid: str):
    return _code(lambda C: C.get(lid, load_config(), _exps()))


class Miss(BaseModel):  # 先猜后看答错的那道：编码课和 AI 学习课共用
    q: int
    picked: int


class CodeProgress(BaseModel):
    quiz: bool = False
    wrong: list[Miss] = Field(default_factory=list, max_length=20)


@app.post("/api/code/{lid}/progress")
def code_progress(lid: str, body: CodeProgress):
    out = _code(lambda C: C.progress(lid, load_config(), _exps(), body.quiz, [m.model_dump() for m in body.wrong]))
    _mirror()
    events.publish("map")  # 编码课也在网状图和学习路线里，主页 AI 卡跟着刷新
    return out


@app.get("/api/route")
def api_route():
    """交错学习路线（用户 11-28）：每一步完成没有、下一步是哪一步。路线笔记在库里 04-AI学习/学习路线.md"""
    from workbench import route
    try:
        return route.status(load_config(), _exps())
    except OSError:
        raise HTTPException(503, "路线笔记暂时读不了（可能 Obsidian 正占着），等一下再试")


@app.post("/api/route/check/{sid}")
def api_route_check(sid: str):
    """路线里 wf/iv 这类没有别处记录的步骤，手动打勾/取消"""
    from workbench import route
    try:
        done = route.toggle(load_config(), sid, date.today())
    except KeyError:
        raise HTTPException(404, "路线里没有这一步")
    except OSError:
        raise HTTPException(503, "路线笔记暂时读写不了，等一下再试")
    except ValueError:
        raise HTTPException(503, "打勾记录 data/route-checks.json 坏了，没动它；修好再点")
    _mirror(include_code=False)
    events.publish("map")
    return {"id": sid, "done": done}


@app.post("/api/practice/{pid}/reset")
def api_practice_reset(pid: str):
    _known(pid, practice.reset)
    return {"ok": True}


@app.post("/api/practice/{pid}/open/{name}")
def api_practice_open(pid: str, name: str):
    f = _known(pid, practice.path_of, name)
    try:
        info = practice.open_file(f)
    except NotImplementedError as e:
        raise HTTPException(501, str(e)) from e
    except OSError as e:
        raise HTTPException(500, f"打开失败：{e}") from e
    return {"ok": True, **info}


@app.get("/api/french/stats")
def api_french_stats():
    c, t = load_config(), date.today()
    s = french.stats(c, t)
    return {"stats": s, "daily": french.daily(c, t), "due": [r["regle"] for r in s["rules"] if r["next"] <= t.isoformat()]}


@app.get("/api/french/messages")
def api_french_messages():
    return french.messages(load_config(), date.today())


class FrMsgSeen(BaseModel):
    id: str = Field(min_length=1, max_length=200)


@app.get("/api/french/expressions")
def api_french_expressions():
    return french.expressions(load_config(), date.today())


@app.post("/api/french/msg-seen")
def api_french_msg_seen(b: FrMsgSeen):
    try:
        french.msg_seen(load_config(), b.id, date.today())
    except sqlite3.Error:
        raise HTTPException(503, "没记上，稍后再试")
    return {"ok": True}


@app.get("/api/french/today")
def api_french_today():
    try:
        return french_daily.today(load_config(), date.today())
    except sqlite3.Error:
        raise HTTPException(503, "读不到法语卡片，稍后再试")


class FrGrade(BaseModel):
    id: str = Field(min_length=1, max_length=400)
    grade: Literal["again", "hard", "good"]


@app.post("/api/french/grade")
def api_french_grade(b: FrGrade):
    try:
        return french_daily.grade(load_config(), b.id, b.grade, date.today())
    except KeyError:
        raise HTTPException(404, "这张卡的句子在笔记里找不到了")
    except sqlite3.Error:
        raise HTTPException(503, "没记上，稍后再试")


class FrSwap(BaseModel):
    id: str = Field(min_length=1, max_length=400)


@app.post("/api/french/swap")
def api_french_swap(b: FrSwap):
    try:
        french_daily.swap(load_config(), b.id, date.today())
    except KeyError:
        raise HTTPException(404, "只能换今天新挑、还没练过的句子")
    except sqlite3.Error:
        raise HTTPException(503, "没换成，稍后再试")
    return {"ok": True}


class FrFirst(BaseModel):
    text: str = Field(max_length=6000)
    sentences: list[dict] = Field(default_factory=list, max_length=80)


class FrSpeak(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    round: Literal[1, 2]
    first: FrFirst | None = None


@app.post("/api/french/speak")
def api_french_speak(b: FrSpeak):
    """今日一说：浏览器听写的文字交给 AI 教练。第 1 遍只指哪句错，第 2 遍完整纠错并记下。场景和重点规则由这边算，不信前端。"""
    from workbench import french_coach
    c, t = load_config(), date.today()
    try:
        fo = french_daily.focus(c, t)
        scene = dict(zip(("fr", "zh"), french_daily.SCENES[t.toordinal() % len(french_daily.SCENES)]))
        return french_coach.coach(c, t, b.text, b.round, scene, fo, b.first.model_dump() if b.first else None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没记上，稍后再试")


@app.get("/api/french/packs")
def api_french_packs():
    """真实生活法语口语：5 秒听觉接话反应包、真场景乒乓对聊、5 座个人生活语岛与本周进度。"""
    from workbench import french_life
    try:
        return french_life.overview(load_config(), date.today())
    except sqlite3.Error:
        raise HTTPException(503, "读不到法语场景，稍后再试")


class FrReactionDone(BaseModel):
    id: str = Field(min_length=1, max_length=80)
    said: str = Field(default="", max_length=2000)


@app.post("/api/french/reaction/done")
def api_french_reaction_done(b: FrReactionDone):
    from workbench import french_life
    try:
        return french_life.record_reaction(load_config(), date.today(), b.id, b.said)
    except KeyError:
        raise HTTPException(404, "没找到这条接话练习")
    except sqlite3.Error:
        raise HTTPException(503, "没记上，稍后再试")


class FrChunk(BaseModel):
    fr: str = Field(min_length=1, max_length=300)
    zh: str = Field(min_length=1, max_length=300)
    ctx: str = Field(default="", max_length=300)


@app.post("/api/french/chunk")
def api_french_chunk(b: FrChunk):
    """「收下」：练习里看到的好说法进卡组，过几天在「我的句子」里回来。"""
    from workbench import french_daily
    try:
        return french_daily.keep(load_config(), b.fr, b.zh, b.ctx, date.today())
    except ValueError as e:
        raise HTTPException(400, str(e))
    except sqlite3.Error:
        raise HTTPException(503, "没收下，稍后再试")


@app.post("/api/french/reaction/coach")
def api_french_reaction_coach(b: FrReactionDone):
    from workbench import french_life
    try:
        return french_life.reaction_coach(load_config(), date.today(), b.id, b.said)
    except KeyError:
        raise HTTPException(404, "没找到这条接话练习")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没记上，稍后再试")


class FrChatMsg(BaseModel):
    role: Literal["ai", "user"]
    text: str = Field(max_length=2000)


class FrChatTurn(BaseModel):
    scenario_id: str = Field(min_length=1, max_length=80)
    history: list[FrChatMsg] = Field(default_factory=list, max_length=32)
    user_text: str = Field(min_length=1, max_length=3000)


@app.post("/api/french/chat/turn")
def api_french_chat_turn(b: FrChatTurn):
    from workbench import french_life
    try:
        return french_life.chat_turn(
            load_config(), date.today(), b.scenario_id,
            [m.model_dump() for m in b.history], b.user_text,
        )
    except KeyError:
        raise HTTPException(404, "没找到这个对话场景")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没记上，稍后再试")


class FrChatRecap(BaseModel):
    scenario_id: str = Field(min_length=1, max_length=80)
    history: list[FrChatMsg] = Field(default_factory=list, max_length=32)


@app.post("/api/french/chat/recap")
def api_french_chat_recap(b: FrChatRecap):
    from workbench import french_life
    try:
        return french_life.chat_recap(
            load_config(), date.today(), b.scenario_id,
            [m.model_dump() for m in b.history],
        )
    except KeyError:
        raise HTTPException(404, "没找到这个对话场景")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没记上，稍后再试")


class FrNewScenario(BaseModel):
    pack: Literal["gym", "campus", "daily", "custom"] = "gym"
    topic: str = Field(default="", max_length=200)


@app.post("/api/french/chat/new-scenario")
def api_french_new_scenario(b: FrNewScenario):
    from workbench import french_life
    try:
        return french_life.new_scenario(load_config(), date.today(), b.pack, b.topic)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没存上新话题，稍后再试")


class FrIsland(BaseModel):
    island_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=4000)


@app.post("/api/french/island")
def api_french_island(b: FrIsland):
    from workbench import french_life
    try:
        return french_life.island_story(load_config(), date.today(), b.island_id, b.text)
    except KeyError:
        raise HTTPException(404, "没找到这座生活语岛")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, sqlite3.Error):
        raise HTTPException(503, "没记上，稍后再试")


@app.get("/api/log/questions")
def api_log_questions(course: str | None = None):
    return log.open_questions(_log_db(), course)


@app.post("/api/log/questions/{qid}/resolve")
def api_log_resolve(qid: int):
    db = _log_db()
    if not log.resolve(db, qid):
        raise HTTPException(404, "没有这条问题")
    vault_log.resolve(load_config(), qid, log.course_of(db, qid) or "")
    events.publish("log")
    return {"ok": True}


def _gym_db():
    return store.connect(load_config().db_path)


@app.get("/api/gym/next")
def api_gym_next(kind: str | None = None):
    if kind is not None and kind not in ("d1", "d2", "d3", "d4", "d5"):
        raise HTTPException(400, "kind 只能是 d1–d5")
    return plan.next_session(load_config(), _gym_db(), date.today(), kind)


@app.get("/api/gym/volume")
def api_gym_volume():
    return plan.volume(_gym_db(), date.today())


@app.get("/api/progress")
def api_progress():
    t = date.today()
    return {"streak": progress.streak(_log_db(), t), "gym": progress.gym_weeks(_gym_db(), t)}


class SetBody(BaseModel):
    exercise_id: str
    set_no: int
    weight: float
    reps: int
    pain: bool = False


class SwapBody(BaseModel):
    planned: str
    actual: str


class LogBody(BaseModel):
    day: date
    kind: str = Field(pattern=r"^d[1-5]$")  # 别的值会让轮转和页面读到不存在的一天
    deload: bool = False
    sets: list[SetBody]
    swaps: list[SwapBody] = []  # 11-29 计划和实际不一样：换了的动作、这次跳过的动作，只写进 Obsidian 记录
    skipped: list[str] = []
    finish: bool = False  # 12-01：存的同时算练完（训练页「全部做完」）；不带就只是存组，今天这次还开着


@app.post("/api/gym/log")
def api_gym_log(b: LogBody):
    known = load_exercises()
    if not b.sets:
        raise HTTPException(400, "没有任何一组记录")
    for s in b.sets:
        ok_w = math.isfinite(s.weight) and (s.weight > 0 or (
            s.weight == 0 and s.exercise_id in known and known[s.exercise_id].equipment == "bodyweight"))
        if s.exercise_id not in known or not ok_w or not 0 <= s.reps <= 100:
            raise HTTPException(400, "记录里有不合法的重量、次数或动作")
    if any(i not in known for i in [*b.skipped, *(x for w in b.swaps for x in (w.planned, w.actual))]):
        raise HTTPException(400, "换掉或跳过的动作不认得")
    db = _gym_db()
    if b.day == date.today():  # 12-12：今天第一次存之前留一份当时的处方（DPO 的「计划 vs 实际」）；出错不挡记录
        try:
            plan.snapshot(load_config(), db, b.day, b.kind)
        except Exception as e:
            print(f"[gym] 处方快照没存上：{e}")
    sid, changed = store.save_session(db, b.day, b.kind, b.deload, [store.SetLog(**s.model_dump()) for s in b.sets], b.finish)
    if not changed:  # 超时后又点了一次保存：已经存过了
        return {"ok": True}
    whole = store.session_sets(db, sid)  # 笔记里抄整节（含对话框另记的动作），不只是网页这次交的
    notes = [f"计划：{known[w.planned].zh} → 实际：{known[w.actual].zh}" for w in b.swaps] + [f"跳过：{known[i].zh}" for i in b.skipped]
    vault_log.gym(load_config(), b.day, b.kind, [(s.exercise_id, s.weight, s.reps, s.pain) for s in whole], b.deload, whole=True,
                  notes=notes)
    events.publish("gym")
    return {"ok": True}


class FeedbackBody(BaseModel):
    day: date
    rpe: int | None = Field(None, ge=1, le=10)
    state: Literal["good", "ok", "tired"]
    note: str = Field("", max_length=200)


@app.post("/api/gym/feedback")
def api_gym_feedback(b: FeedbackBody):
    """练完 10 秒反馈：挂到那天最后一节上，再交一次就覆盖。"""
    db = _gym_db()
    sid = store.last_session_id(db, b.day)
    if sid is None:
        raise HTTPException(404, "那天没有训练记录")
    store.save_feedback(db, sid, b.rpe, b.state, b.note.strip())
    events.publish("gym")
    return {"ok": True}


class FinishBody(BaseModel):
    day: date
    done: bool = True  # False = 撤销（点错了结束）


@app.post("/api/gym/finish")
def api_gym_finish(b: FinishBody):
    """「结束训练」（用户 12-01）：这一天才算练完，轮换往下一天走、训练环打勾。"""
    if not store.finish(_gym_db(), b.day, b.done):
        raise HTTPException(404, "这天还没记任何一组")
    events.publish("gym")
    return {"ok": True}


class UnavailableBody(BaseModel):
    exercise_id: str


@app.post("/api/gym/unavailable")
def api_gym_unavailable(b: UnavailableBody):
    if b.exercise_id not in load_exercises():
        raise HTTPException(400, "未知动作")
    store.mark_unavailable(_gym_db(), b.exercise_id)
    events.publish("gym")
    return {"ok": True}


class ResumeBody(BaseModel):
    muscle: str


@app.post("/api/gym/resume")
def api_gym_resume(b: ResumeBody):
    if b.muscle not in MUSCLES:
        raise HTTPException(400, "未知肌群")
    store.resume(_gym_db(), b.muscle, date.today())
    events.publish("gym")
    return {"ok": True}


def _body_db():
    return body.connect(load_config().db_path)


@app.get("/api/body")
def api_body():
    return body.summary(_body_db(), load_config(), date.today())


class GoalBody(BaseModel):
    height_cm: float = Field(ge=120, le=230)
    age: int = Field(ge=10, le=100)
    sex: Literal["male", "female"]
    start_day: date
    start_kg: float = Field(ge=30, le=250)
    target_lo: float = Field(ge=30, le=250)
    target_hi: float = Field(ge=30, le=250)
    end_day: date
    bottle_ml: int = Field(ge=100, le=2000)


@app.put("/api/body/goal")
def api_body_goal(b: GoalBody):
    if b.target_lo > b.target_hi:
        raise HTTPException(400, "目标下限不能比上限大")
    if b.end_day <= b.start_day:
        raise HTTPException(400, "期限要在起点之后")
    if b.start_kg <= (b.target_lo + b.target_hi) / 2:  # 等于中间值：进度除以 0；更轻：计划是反的
        raise HTTPException(400, "起点体重要比目标中间值重")
    body.set_goal(_body_db(), b.model_dump())
    events.publish("gym")
    return {"ok": True}


class WeightBody(BaseModel):
    day: date = Field(default_factory=date.today)
    kg: float = Field(ge=30, le=250)


@app.post("/api/body/weight")
def api_body_weight(b: WeightBody):
    if b.day > date.today():  # 记了以后的日子，「最近体重」会一直是它，真称的反而不算
        raise HTTPException(400, "不能记以后的体重")
    db, kg = _body_db(), round(b.kg, 1)
    changed = body.log_weight(db, b.day, kg)
    if not changed:
        return {"ok": True, "changed": False, "adjust": None}
    adjust = body.maybe_adjust(db, date.today())
    vault_log.weight(load_config(), b.day, kg)  # 抄笔记失败不影响数据库那一笔
    events.publish("gym")
    return {"ok": True, "changed": True, "adjust": adjust}


@app.post("/api/body/water")
def api_body_water():
    db = _body_db()
    goal = body.get_goal(db)
    if not goal:
        raise HTTPException(400, "还没设目标，不知道一瓶多少毫升")
    ml = body.add_water(db, date.today(), goal["bottle_ml"])
    events.publish("gym")
    return {"ok": True, "ml": ml}


@app.post("/api/body/water/undo")
def api_body_water_undo():
    ml = body.undo_water(_body_db(), date.today())
    events.publish("gym")
    return {"ok": True, "ml": ml}


app.include_router(freereps.router)  # FreeReps iOS App 发 Apple 健康数据过来；要在 mount("/") 之前


NO_CACHE = {"Cache-Control": "no-cache"}  # 重启后浏览器每次先问一下，免得新旧模块混用


def _lesson(lid, fn):
    from workbench import ai_graph, lessons
    try:
        return fn(lessons)
    except lessons.NotReady as e:
        wk = re.match(r"w(\d+)d", lid)
        raise HTTPException(404, f"{e}：在 Claude 里说「备第 {wk[1]} 周的课」" if wk else f"{e}：在 Claude 里说「备工作台实战的课」")
    except lessons.BadNote as e:
        raise HTTPException(422, f"这课的笔记有误：{e}")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except (OSError, ai_graph.GraphError):
        raise HTTPException(503, "课的文件暂时读写不了（可能 Obsidian 正占着），等一下再试")


@app.get("/api/lessons/catalog")
def lessons_catalog():
    return _lesson("", lambda L: L.catalog())


@app.get("/api/lesson/{lid}")
def lesson_get(lid: str):
    return _lesson(lid, lambda L: L.get(lid))


class PassBody(BaseModel):
    wrong: list[Miss] = Field(default_factory=list, max_length=20)


@app.post("/api/lesson/{lid}/pass")
def lesson_pass(lid: str, body: PassBody):
    out = _lesson(lid, lambda L: L.passed(lid, [m.model_dump() for m in body.wrong]))
    _mirror(include_code=False)
    events.publish("map")
    return out


class FeynmanBody(BaseModel):
    answer: str = Field(default="", max_length=4000)
    history: list[dict] = Field(default_factory=list)
    mode: Literal["review", "supplement", "rewrite", "explain"] = "review"


@app.post("/api/lesson/{lid}/feynman")
def lesson_feynman(lid: str, body: FeynmanBody):
    return _lesson(lid, lambda L: L.feynman_review(lid, body.answer, body.history, mode=body.mode))


@app.get("/api/learn/due")
def api_learn_due(limit: int = 6):
    """每日 10 分钟跨章间隔回测队列（自动抽学习记录错题 + 看过答案的实验）。"""
    from workbench import spaced_review
    return spaced_review.due_queue(load_config(), limit=max(1, min(limit, 20)))


class DueGradeBody(BaseModel):
    id: str = Field(..., min_length=4, max_length=120)
    ok: bool


@app.post("/api/learn/due/grade")
def api_learn_due_grade(body: DueGradeBody):
    from workbench import spaced_review
    try:
        out = spaced_review.grade(body.id, body.ok, load_config())
    except ValueError as e:
        raise HTTPException(400, str(e))
    events.publish("map")
    return out


class NoCacheStatic(StaticFiles):
    async def get_response(self, path, scope):
        if path.replace("\\", "/").split("/", 1)[0] == "_mock":  # 设计稿和假数据不对外
            raise HTTPException(404)
        r = await super().get_response(path, scope)
        r.headers.update(NO_CACHE)
        return r


WEB = Path(__file__).resolve().parents[2] / "web"
app.mount("/", NoCacheStatic(directory=WEB, html=True), name="web")
