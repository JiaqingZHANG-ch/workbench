"""每周 AI 动态：GitHub 本周热榜里 AI 相关前十 + 本周 AI 大事。一周生成一次，存进 Obsidian。"""
import html as htmllib
import json
import re
import threading
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import anthropic
from pydantic import BaseModel

from workbench import chat, events, testmode

TRENDING = "https://github.com/trending?since=weekly"
READER = "读者是在学 AI 应用开发的学生。用十岁孩子能听懂的中文写，术语第一次出现要顺手解释。"


class Failed(Exception):
    pass


class Pick(BaseModel):
    repo: str
    summary: str   # 一句话：拿来干嘛
    what: str
    who: str
    why_hot: str
    start: str


class Picks(BaseModel):
    items: list[Pick]


class Event(BaseModel):
    title: str
    date: str      # YYYY-MM-DD
    what: str
    why: str
    meaning: str
    sources: list[str]


class Events(BaseModel):
    items: list[Event]


def week_id(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def week_dir(cfg) -> Path:
    return Path(cfg.map_progress_json).parent / "每周AI动态"


def _text(s: str) -> str:
    return " ".join(htmllib.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def parse_trending(page: str) -> list[dict]:
    rows = []
    for art in re.findall(r'<article class="Box-row">(.*?)</article>', page, re.S):
        m = re.search(r'<h2.*?href="/([^"/]+/[^"/]+)"', art, re.S)
        if not m:
            continue
        desc = re.search(r"<p(?:\s[^>]*)?>(.*?)</p>", art, re.S)  # 别把 <path> 当成 <p>
        lang = re.search(r'itemprop="programmingLanguage">(.*?)<', art)
        stars = re.search(r"([\d,]+) stars this week", art)
        rows.append({"repo": m.group(1), "desc": _text(desc.group(1)) if desc else "",
                     "lang": lang.group(1).strip() if lang else "",
                     "stars_week": int(stars.group(1).replace(",", "")) if stars else 0})
    return rows


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (workbench)"})
    with urllib.request.urlopen(req, timeout=20) as r:  # nosec B310 -- 调用处只传 github.com / raw.githubusercontent.com 的 https 地址
        return r.read().decode("utf-8", "replace")


def _github(client, fetch) -> list[dict]:
    rows = parse_trending(fetch(TRENDING))[:25]
    if not rows:
        raise Failed("GitHub 热榜页面没解析出项目")
    lines = []
    for r in rows:
        try:
            readme = fetch(f"https://raw.githubusercontent.com/{r['repo']}/HEAD/README.md")[:2500]
        except OSError:
            readme = ""
        lines.append(f"## {r['repo']}（{r['lang']}，本周 +{r['stars_week']}★）\n简介：{r['desc']}\nREADME 开头：\n{readme}")
    msg = client.messages.parse(
        model=chat.MODEL, max_tokens=16000, output_format=Picks,
        messages=[{"role": "user", "content":
                   "下面是 GitHub 本周热榜。挑出和 AI 相关的（模型、智能体、Claude skills、AI 编程工具等），按本周星数从高到低最多 10 个，"
                   "repo 原样照抄。每个写：summary 一句话拿来干嘛；what 拿来干嘛（别只翻译简介，说清解决什么问题）；who 适合谁；"
                   "why_hot 为什么这周火；start 怎么上手（一两句，不是教程）。" + READER + "\n\n" + "\n\n".join(lines)}])
    by = {r["repo"]: r for r in rows}
    out = []
    for p in msg.parsed_output.items:
        if p.repo in by and len(out) < 10:
            out.append({**by[p.repo], **p.model_dump(), "url": f"https://github.com/{p.repo}"})
    return out


def _news(client, today: date) -> list[dict]:
    since = today - timedelta(days=6)  # 过去 7 天（含今天）：周一整理也有一整周的事
    msgs = [{"role": "user", "content":
             f"今天是 {today}。用网页搜索找 {since} 到 {today} 这 7 天 AI 和科技圈最重要的 5–8 件事（新模型、重要产品、公司大动作、政策）。"
             "只要这几天发生的，每件写清日期、发生了什么，并给出来源网址。"}]
    for _ in range(5):
        r = client.messages.create(model=chat.MODEL, max_tokens=16000, messages=msgs,
                                   tools=[{"type": "web_search_20260209", "name": "web_search"}])
        if r.stop_reason != "pause_turn":
            break
        msgs.append({"role": "assistant", "content": r.content})
    found = []
    for b in r.content:
        if b.type == "text":
            urls = [c.url for c in (getattr(b, "citations", None) or []) if getattr(c, "url", None)]
            found.append(b.text + (f"（来源：{' '.join(urls)}）" if urls else ""))
    msg = client.messages.parse(
        model=chat.MODEL, max_tokens=16000, output_format=Events,
        messages=[{"role": "user", "content":
                   "把下面的搜索结果整理成本周大事。每件：title 标题；date 日期 YYYY-MM-DD；what 发生了什么；why 为什么重要；"
                   "meaning 对学 AI 的人意味着什么；sources 来源网址（只用下文出现过的）。" + READER + "\n\n" + "\n".join(found)}])
    out = []
    for e in msg.parsed_output.items:
        try:
            ok = since <= date.fromisoformat(e.date) <= today
        except ValueError:
            ok = False
        if ok and e.sources:
            out.append(e.model_dump())
    return out


def _md(data: dict) -> str:
    L = [f"# 每周 AI 动态 {data['week']}", "", f"生成于 {data['generated_at']}", "", "## 本周大事", ""]
    for n in data["news"].get("items", []):
        L += [f"### {n['title']}（{n['date']}）", "", f"- 发生了什么：{n['what']}", f"- 为什么重要：{n['why']}",
              f"- 对学 AI 的人：{n['meaning']}", f"- 来源：{' '.join(n['sources'])}", ""]
    if "error" in data["news"]:
        L += [f"（没整理出来：{data['news']['error']}）", ""]
    L += ["## GitHub AI 前十", ""]
    for i, g in enumerate(data["github"].get("items", []), 1):
        L += [f"### {i}. [{g['repo']}]({g['url']}) · 本周 +{g['stars_week']}★", "", f"- 拿来干嘛：{g['what']}",
              f"- 适合谁：{g['who']}", f"- 为什么这周火：{g['why_hot']}", f"- 怎么上手：{g['start']}", ""]
    if "error" in data["github"]:
        L += [f"（没整理出来：{data['github']['error']}）", ""]
    return "\n".join(L)


def generate(cfg, client=None, fetch=None, today: date | None = None) -> dict:
    today = today or date.today()
    if client is None:
        key = chat._key()
        if not key:
            raise chat.NoKey("还没设置 ANTHROPIC_API_KEY")
        client = anthropic.Anthropic(api_key=key)
    fetch = fetch or _fetch
    data = {"week": week_id(today), "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for name, job in (("github", lambda: _github(client, fetch)), ("news", lambda: _news(client, today))):
        try:
            data[name] = {"items": job()}
        except Exception as e:  # 一栏坏了另一栏照常
            data[name] = {"error": f"{type(e).__name__}: {e}"[:300]}
    if "error" in data["github"] and "error" in data["news"]:
        raise Failed(f"GitHub：{data['github']['error']}；大事：{data['news']['error']}")
    d = week_dir(cfg)
    d.mkdir(parents=True, exist_ok=True)
    for ext, body in (("md", _md(data)), ("json", json.dumps(data, ensure_ascii=False, indent=1))):
        tmp = d / f".{data['week']}.{ext}.tmp"
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(d / f"{data['week']}.{ext}")  # json 最后落盘，它在就说明整周写完了
    return data


_lock = threading.Lock()
_thread: threading.Thread | None = None
_error: tuple[str, str] | None = None   # (周, 原因)
_tried: str | None = None               # 这个进程已经自动开始过的周


def state(cfg, today: date | None = None) -> dict:
    week = week_id(today or date.today())
    d = week_dir(cfg)
    olds = sorted(p for p in d.glob("*-W*.json") if p.stem != week) if d.exists() else []
    s = {"week": week, "previous": json.loads(olds[-1].read_text(encoding="utf-8")) if olds else None,
         "data": None, "error": None}
    if _thread and _thread.is_alive():
        s["state"] = "working"
    elif (d / f"{week}.json").exists():
        s["state"], s["data"] = "ready", json.loads((d / f"{week}.json").read_text(encoding="utf-8"))
    elif _error and _error[0] == week:
        s["state"], s["error"] = "error", _error[1]
    else:
        s["state"] = "none"
    return s


def start(cfg, today: date | None = None) -> bool:
    """后台生成这一周（已有的会被覆盖，花一次额度）。已经在跑就返回 False。"""
    global _thread
    week = week_id(today or date.today())
    with _lock:
        if _thread and _thread.is_alive():
            return False

        def run():
            global _error
            try:
                generate(cfg, today=today)
                _error = None
            except Exception as e:
                _error = (week, testmode.NO_NET if testmode.on() else str(e) or type(e).__name__)
            events.publish("weekly")

        _thread = threading.Thread(target=run, daemon=True)
        _thread.start()
        return True


def auto(cfg, today: date | None = None) -> dict:
    """主页来要数据：本周还没有、这个进程也没试过，就在后台开始整理。"""
    global _tried
    s = state(cfg, today)
    if s["state"] == "none" and _tried != s["week"]:
        _tried = s["week"]
        start(cfg, today=today)
        s = state(cfg, today)
    return s
