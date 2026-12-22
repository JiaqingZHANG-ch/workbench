"""AI 前沿雷达抓取脚本：抓 GitHub Trending（今日/本周）与 X 关注名单热帖（默认本机 RSSHub，可切 X 官方 API），写入 <data-dir>/radar.db。

用法：
    python tools/radar_fetch.py --board github_daily|github_weekly|x_hot|domains|all [--data-dir data]
    python tools/radar_fetch.py --refetch-covers [--data-dir data]   # 旧封面按现在的挑图规则补取一次

设计约束：
- 只用 Python 标准库（urllib + html.parser + subprocess 调用本机 gh api），不新增依赖；X 也走 urllib。
- 不在工作台 HTTP 请求链路里联网，只由定时任务或手动命令行跑。
- 解析出 0 条或少于 10 条视为失败（GitHub 改版信号），写进 fetch_runs.error、保留旧数据、退出码 1。
- 每期快照写完后给条目取封面图和头像存到 <data-dir>/radar_media/（radar_media.attach），取图失败不影响榜单成败；
  抓完再清理不在任何榜最新快照上、30 天没用到的图。
- X 只从 data/config.json 读 radar_x_source（"rsshub" 默认 / "api"）、radar_x_handles、radar_x_filter_handles、
  radar_rsshub_dir、radar_x_max_per_handle、radar_x_max_reads_per_run；X token 由 radar.fetch_x 自己读，这里不碰、不打印、不写日志。
- domains 是 7 个领域的候选：GitHub 用 `gh api search/repositories`，X 和 x_hot 共用一次 RSSHub 读取（同一账号只读一次）。
  来源配置由 radar.load_domain_sources 读；没配置时 all 跳过它。
- 时长上限：X 部分 radar.X_BUDGET_SECONDS，领域搜 GitHub DOMAIN_GITHUB_SECONDS，取图 MEDIA_BUDGET_SECONDS，
  这几段还共用 RUN_BUDGET_SECONDS；到点就停，用已拿到的。
"""
import argparse
import contextlib
import json
import re
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from itertools import count, zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from workbench import radar, radar_media  # noqa: E402

GITHUB_TRENDING_URLS = {
    "github_daily": ("daily", "https://github.com/trending?since=daily"),
    "github_weekly": ("weekly", "https://github.com/trending?since=weekly"),
}
MIN_GITHUB_ITEMS = 10
RECENT_SNAPSHOT_DAYS = 8
RUN_BUDGET_SECONDS = 1800  # 整次抓取：过了就不再发新的 X、GitHub 搜索和取图请求
DOMAIN_GITHUB_SECONDS = 300
GH_SEARCH_PAUSE = 2.0  # 搜索接口登录后每分钟 30 次
NEW_REPO_DAYS = 90
USER_AGENT = "workbench-radar/1.0 (+https://github.com)"
_NUM_RE = re.compile(r"([\d,]+)")
_STARS_PERIOD_RE = re.compile(r"([\d,]+)\s+stars?", re.IGNORECASE)


class _TrendingParser(HTMLParser):
    """用标准库 html.parser 解析 GitHub Trending 的 <article class="Box-row"> 列表。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._in_article = False
        self._article_depth = 0
        self._cur: dict | None = None

        self._in_h2 = False
        self._in_p = False
        self._p_depth = 0
        self._p_chunks: list[str] = []

        self._in_lang = False
        self._lang_chunks: list[str] = []

        self._in_stars_total = False
        self._stars_total_chunks: list[str] = []

        self._in_stars_period = False
        self._stars_period_depth = 0
        self._stars_period_chunks: list[str] = []

    @staticmethod
    def _classes(attrs: list[tuple[str, str | None]]) -> set[str]:
        for k, v in attrs:
            if k == "class" and v:
                return set(v.split())
        return set()

    @staticmethod
    def _attr(attrs: list[tuple[str, str | None]], name: str) -> str | None:
        for k, v in attrs:
            if k == name:
                return v
        return None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        classes = self._classes(attrs)
        if not self._in_article:
            if tag == "article" and "Box-row" in classes:
                self._in_article = True
                self._article_depth = 1
                self._cur = {
                    "owner_repo": None,
                    "desc": None,
                    "lang": None,
                    "stars_total": 0,
                    "stars_period": 0,
                }
            return

        if tag == "article":
            self._article_depth += 1

        assert self._cur is not None

        if tag == "h2":
            self._in_h2 = True
        elif self._in_h2 and tag == "a" and self._cur["owner_repo"] is None:
            href = (self._attr(attrs, "href") or "").strip().strip("/")
            parts = [p for p in href.split("/") if p]
            if len(parts) == 2:
                self._cur["owner_repo"] = f"{parts[0]}/{parts[1]}"
        elif tag == "p" and not self._in_p and self._cur["desc"] is None:
            self._in_p = True
            self._p_depth = 1
            self._p_chunks = []
        elif self._in_p and tag == "p":
            self._p_depth += 1
        elif tag == "span" and self._attr(attrs, "itemprop") == "programmingLanguage":
            self._in_lang = True
            self._lang_chunks = []
        elif tag == "a":
            href = (self._attr(attrs, "href") or "").strip()
            if href.endswith("/stargazers"):
                self._in_stars_total = True
                self._stars_total_chunks = []
        elif tag == "span" and "float-sm-right" in classes and not self._in_stars_period:
            self._in_stars_period = True
            self._stars_period_depth = 1
            self._stars_period_chunks = []
        elif self._in_stars_period and tag == "span":
            self._stars_period_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if not self._in_article:
            return

        assert self._cur is not None

        if tag == "h2" and self._in_h2:
            self._in_h2 = False
        elif tag == "p" and self._in_p:
            self._p_depth -= 1
            if self._p_depth <= 0:
                self._in_p = False
                text = " ".join("".join(self._p_chunks).split())
                self._cur["desc"] = text or None
        elif tag == "span" and self._in_lang:
            self._in_lang = False
            text = " ".join("".join(self._lang_chunks).split())
            self._cur["lang"] = text or None
        elif tag == "a" and self._in_stars_total:
            self._in_stars_total = False
            text = "".join(self._stars_total_chunks)
            m = _NUM_RE.search(text)
            if m:
                self._cur["stars_total"] = int(m.group(1).replace(",", ""))
        elif tag == "span" and self._in_stars_period:
            self._stars_period_depth -= 1
            if self._stars_period_depth <= 0:
                self._in_stars_period = False
                text = " ".join("".join(self._stars_period_chunks).split())
                m = _STARS_PERIOD_RE.search(text) or _NUM_RE.search(text)
                if m:
                    self._cur["stars_period"] = int(m.group(1).replace(",", ""))
        elif tag == "article":
            self._article_depth -= 1
            if self._article_depth <= 0:
                if self._cur.get("owner_repo"):
                    self.items.append(self._cur)
                self._cur = None
                self._in_article = False
                self._in_h2 = False
                self._in_p = False
                self._in_lang = False
                self._in_stars_total = False
                self._in_stars_period = False

    def handle_data(self, data: str) -> None:
        if not self._in_article:
            return
        if self._in_p:
            self._p_chunks.append(data)
        if self._in_lang:
            self._lang_chunks.append(data)
        if self._in_stars_total:
            self._stars_total_chunks.append(data)
        if self._in_stars_period:
            self._stars_period_chunks.append(data)


def parse_github_trending(html: str, *, since: str = "daily") -> list[dict]:
    """解析 GitHub Trending HTML，返回标准化仓库条目列表。"""
    parser = _TrendingParser()
    parser.feed(html)
    parser.close()

    period_key = "stars_today" if since == "daily" else "stars_week"
    out: list[dict] = []
    for raw in parser.items:
        owner_repo = raw["owner_repo"]
        period_val = int(raw["stars_period"])
        total_val = int(raw["stars_total"])
        out.append(
            {
                "id": f"gh:{owner_repo}",
                "source": "github",
                "title": owner_repo,
                "owner_repo": owner_repo,
                "author_name": None,
                "handle": None,
                "avatar_url": None,
                "url": f"https://github.com/{owner_repo}",
                "desc": raw["desc"],
                "lang": raw["lang"],
                "posted_at": None,
                "stars_total": total_val,
                "stars_period": period_val,
                period_key: period_val,
                "metric_value": period_val,
                "metric_total": total_val,
            }
        )
    return out


def fetch_html(url: str, *, timeout: float = 20.0) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_repo_meta_gh(owner_repo: str, *, timeout: float = 15.0) -> dict | None:
    """调用本机 `gh api repos/<o>/<r>` 获取实时总星数与 topics；失败返回 None。"""
    try:
        proc = subprocess.run(
            ["gh", "api", f"repos/{owner_repo}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0 or not proc.stdout.strip():
        return None
    try:
        data = json.loads(proc.stdout)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    stars = data.get("stargazers_count")
    topics = data.get("topics")
    return {
        "stars": int(stars) if isinstance(stars, int) else None,
        "topics": [str(t) for t in topics] if isinstance(topics, list) else [],
    }


class GitHubError(RuntimeError):
    """GitHub 搜索失败；消息是中文原因，不带 gh 的原始输出（里面有用户 id）。"""


def search_repos_gh(q: str, *, timeout: float = 20.0) -> dict:
    """调本机 `gh api search/repositories`（星数从高到低，最多 100 个），返回 GitHub 的原始 JSON。"""
    time.sleep(GH_SEARCH_PAUSE)
    try:
        proc = subprocess.run(
            ["gh", "api", "-X", "GET", "search/repositories", "-f", f"q={q}", "-f", "sort=stars", "-f", "order=desc",
             "-F", "per_page=100"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise GitHubError("GitHub 搜索超时") from None
    except OSError:
        raise GitHubError("gh 启动不了（没装或不在 PATH 里）") from None
    if proc.returncode != 0:
        m = re.search(r"HTTP (\d{3})", proc.stderr or "")
        code = m.group(1) if m else None
        if code in ("403", "429"):
            raise GitHubError(f"GitHub 限流（HTTP {code}）")
        raise GitHubError(f"GitHub 搜索失败（{'HTTP ' + code if code else f'gh 退出码 {proc.returncode}'}）")
    try:
        data = json.loads(proc.stdout)
        if not isinstance(data["items"], list):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        raise GitHubError("GitHub 搜索返回的格式不对") from None
    return data


def media_get_gh(url: str, **kw) -> bytes:
    """领域取图用：README 走登录的 gh（每小时 5000 次），免得 100 多条候选用光免登录的 60 次；别的照旧直接下。"""
    api = "https://api.github.com/"
    if not url.startswith(api):
        return radar_media.http_get(url, **kw)
    try:
        proc = subprocess.run(["gh", "api", url.removeprefix(api)], capture_output=True, timeout=radar_media.TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        raise radar_media.Unreachable("gh 取不到") from None
    if b"HTTP 404" in proc.stderr:
        raise radar_media.MediaError("HTTP 404")  # 没有 README，再试也没有
    if proc.returncode != 0:
        raise radar_media.Unreachable("gh 取不到")
    if len(proc.stdout) > kw.get("max_bytes", radar_media.MAX_BYTES):
        raise radar_media.MediaError("README 太大")
    return proc.stdout


def load_x_config(data_dir: Path | str) -> dict:
    """只取 <data-dir>/config.json 里 X 的几个键；文件缺失或格式不对都当没配置（数值由 radar 校验）。

    radar_x_filter_handles 写错直接抛 XFetchError（中文配置错误），不去抓。
    """
    try:
        cfg = json.loads((Path(data_dir) / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    cfg = cfg if isinstance(cfg, dict) else {}
    handles = cfg.get("radar_x_handles")
    out = {"handles": handles if isinstance(handles, list) else [],
           "source": cfg.get("radar_x_source", "rsshub"), "rsshub_dir": cfg.get("radar_rsshub_dir")}
    for key, arg in (("radar_x_max_per_handle", "max_per_handle"), ("radar_x_max_reads_per_run", "max_reads_per_run")):
        if key in cfg:
            out[arg] = cfg[key]
    filt = cfg.get("radar_x_filter_handles", [])
    if not isinstance(filt, list):
        raise radar.XFetchError('配置 radar_x_filter_handles 要写成账号名列表，比如 ["thedankoe"]')
    filt = [h.strip().lstrip("@") if isinstance(h, str) else None for h in filt]
    if not all(h and radar.X_HANDLE_RE.fullmatch(h) for h in filt):
        raise radar.XFetchError("配置 radar_x_filter_handles 里有非法账号名（只能是字母、数字、下划线，最多 15 位）")
    out["filter_handles"] = filt
    return out


def _fetch_github_board(
    db,
    board: str,
    *,
    day: str,
    started_at: str,
    html_fetcher,
    repo_meta_fetcher,
    media,
) -> bool:
    since, url = GITHUB_TRENDING_URLS[board]
    try:
        html = html_fetcher(url)
        parsed = parse_github_trending(html, since=since)
        if len(parsed) < MIN_GITHUB_ITEMS:
            radar.record_fetch_run(
                db,
                board,
                ok=False,
                error=f"解析条目不足（仅 {len(parsed)} 条，少于 {MIN_GITHUB_ITEMS} 条，可能 GitHub 改版）",
                started_at=started_at,
            )
            return False

        repos = [it["owner_repo"] for it in parsed]
        meta_map: dict[str, dict | None] = {}
        if repo_meta_fetcher is not None:
            with ThreadPoolExecutor(max_workers=4) as pool:
                for repo, meta in zip(repos, pool.map(repo_meta_fetcher, repos)):
                    meta_map[repo] = meta

        for it in parsed:
            meta = meta_map.get(it["owner_repo"])
            topics = meta.get("topics", []) if meta else []
            if meta and isinstance(meta.get("stars"), int):
                it["stars_total"] = meta["stars"]
                it["metric_total"] = meta["stars"]
            it["ai_related"] = radar.is_ai_related(it["title"], it["desc"], topics)

        radar.save_board_snapshot(db, board, day, parsed, started_at=started_at)
        media(parsed)

        # 给今天入库的仓库记下总星数快照
        for it in parsed:
            radar.record_star_snapshot(db, it["id"], day, it["metric_total"])

        # 只对最近 8 天在任一榜上出现过的 GitHub 仓库补记今日总星数（避免全库无限增长撞限流）
        if repo_meta_fetcher is not None:
            cutoff = (date.fromisoformat(day) - timedelta(days=RECENT_SNAPSHOT_DAYS - 1)).isoformat()
            old_rows = db.execute(
                """
                SELECT DISTINCT i.id, i.title
                FROM items i
                JOIN board_entries e ON e.item_id = i.id
                WHERE i.source = 'github'
                  AND e.day >= ?
                  AND i.id NOT IN (SELECT item_id FROM star_snapshots WHERE day = ?)
                """,
                (cutoff, day),
            ).fetchall()
            missing = [(r["id"], r["title"]) for r in old_rows]
            if missing:
                with ThreadPoolExecutor(max_workers=4) as pool:
                    metas = list(pool.map(lambda pair: repo_meta_fetcher(pair[1]), missing))
                for (item_id, _), meta in zip(missing, metas):
                    if meta and isinstance(meta.get("stars"), int):
                        radar.record_star_snapshot(db, item_id, day, meta["stars"])
    except Exception as e:  # noqa: BLE001 -- 任何抓取/解析异常都记进 fetch_runs.error，不拖垮其他榜
        radar.record_fetch_run(db, board, ok=False, error=f"抓取失败：{type(e).__name__}", started_at=started_at)
        return False

    return True


def _attach_media(db, items: list[dict], *, data_dir: Path, day: str, getter, deadline: float, refetch: bool = False) -> None:
    """取图失败绝不拖垮抓榜：单张失败 radar_media 已记下，这里打到 stderr；整体出错也只打一行。"""
    try:
        errors = radar_media.attach(db, items, Path(data_dir) / radar_media.MEDIA_DIR, day=day, get=getter,
                                    deadline=deadline, refetch=refetch)
    except Exception as e:  # noqa: BLE001
        errors = [f"取图整体失败：{type(e).__name__}"]
    for msg in errors[:30]:
        print(f"[media] {msg}", file=sys.stderr)
    if len(errors) > 30:
        print(f"[media] 另有 {len(errors) - 30} 张没取到", file=sys.stderr)


def _fetch_x_board(db, *, day: str, started_at: str, data_dir: Path, now: datetime, media, feeds=None) -> bool:
    """X 失败只记进 fetch_runs.error、保留旧数据，不影响 GitHub 两个榜。

    部分成功（有账号不存在、为了省钱跳过了账号）：读到的照常写入，再记一条失败说明原因，退出码 1。
    feeds：和领域共用读取时，返回已读结果的函数（只有 rsshub 这条路用）。
    """
    try:
        cfg = load_x_config(data_dir)
        handles, source, rsshub_dir = cfg.pop("handles"), cfg.pop("source"), cfg.pop("rsshub_dir")
        if source == "rsshub":
            raw_items = radar.fetch_x_rsshub(handles, rsshub_dir=rsshub_dir, data_dir=data_dir, now=now,
                                             filter_handles=cfg["filter_handles"], feeds=feeds() if feeds else None)
        elif source == "api":
            raw_items = radar.fetch_x(handles, data_dir=data_dir, now=now, **cfg)
        else:
            raise radar.XFetchError('radar_x_source 只能填 "rsshub"（默认）或 "api"')
        radar.save_board_snapshot(db, "x_hot", day, raw_items, started_at=started_at)
        media(raw_items)
    except radar.XPartialFetch as e:
        radar.save_board_snapshot(db, "x_hot", day, e.items, started_at=started_at)
        media(e.items)
        radar.record_fetch_run(db, "x_hot", ok=False, error=str(e), started_at=started_at)
        return False
    except radar.XFetchError as e:
        radar.record_fetch_run(db, "x_hot", ok=False, error=str(e), started_at=started_at)
        return False
    except Exception as e:  # noqa: BLE001 -- 只记异常类型名，异常文本可能带接口原始响应
        radar.record_fetch_run(db, "x_hot", ok=False, error=f"X 抓取失败：{type(e).__name__}", started_at=started_at)
        return False
    return True


def _x_read_order(data_dir: Path, sources: dict, *, with_x_hot: bool) -> list[str]:
    """这次要读的全部 X 账号，不分大小写去重。x_hot 名单在前；领域的一个领域轮一个，到时间上限时不会整个领域都没读到。"""
    names: list[str] = []
    if with_x_hot:
        try:
            cfg = load_x_config(data_dir)
            if cfg["source"] == "rsshub":
                names = radar._x_clean_handles(cfg["handles"])
        except radar.XFetchError:
            pass  # 名单写错由 x_hot 自己报
    groups: dict[tuple, list[str]] = {}
    for d, src in sources.items():
        for name, group in src["accounts"].items():
            groups.setdefault((d, group), []).append(name)
    names += [n for row in zip_longest(*groups.values()) for n in row if n]
    unique: dict[str, str] = {}
    for n in names:
        unique.setdefault(n.lower(), n)
    return list(unique.values())


def _search_domain(db, queries: list[str], *, day: str, searcher, deadline: float) -> tuple[list[dict], dict, list[str]]:
    """一个领域的全部 GitHub 搜索式 → (候选, 搜到的仓库总星数, 失败原因)。一条搜索式失败不影响其他的。"""
    today = date.fromisoformat(day)
    active = f"pushed:>={(today - timedelta(days=7)).isoformat()} archived:false"
    fresh = f"created:>={(today - timedelta(days=NEW_REPO_DAYS)).isoformat()}"
    repos: dict[str, dict] = {}
    errors: list[str] = []
    for q in queries:
        try:
            # 一次只给星数最多的 100 个：结果更多时再单搜一次新建的，不然刚火的小仓库永远排不进来
            for extra in ("", f"{fresh} "):
                if time.monotonic() >= deadline:
                    raise GitHubError("到时间上限了，没搜完")
                data = searcher(f"{q} {extra}{active}")
                repos.update({r["full_name"]: {**r, "stargazers_count": int(r["stargazers_count"])} for r in data["items"]})
                if data["total_count"] <= 100:
                    break
        except GitHubError as e:
            errors.append(str(e))
        except Exception as e:  # noqa: BLE001 -- 返回里缺字段之类的：这条搜索式算失败，别的照常
            errors.append(f"GitHub 搜索出错：{type(e).__name__}")
    items, stars = [], {}
    for name, r in repos.items():
        total = r["stargazers_count"]
        stars[f"gh:{name}"] = total
        desc = " ".join(str(r.get("description") or "").split())
        if not desc:
            continue
        gain, estimated = radar.weekly_gain(db, f"gh:{name}", total, r.get("created_at"), day=day)
        items.append({
            "id": f"gh:{name}", "source": "github", "title": name, "url": f"https://github.com/{name}", "desc": desc,
            "lang": r.get("language"), "ai_related": radar.is_ai_related(name, desc, r.get("topics")),
            "metric_value": gain, "metric_total": total, "estimated": estimated, "score": radar.github_score(gain, total),
        })
    return items, stars, errors


def _fetch_domains(db, sources: dict, *, day: str, started_at: str, now: datetime, feeds, searcher, deadline: float,
                   media) -> bool:
    """抓 7 个领域的候选。全部领域都有完整来源返回 True；有来源整个失败（或 GitHub 没搜全）返回 False。

    失败的来源用上次的候选补（X 只补 7 天内的）；一个领域的来源全失败就不写新的一天，旧的接着显示。
    以前推荐过的 X 帖不再进候选；X 断了拿上次的补时不去重，不然页面上的 X 会被清空，等 X 恢复那次再去掉。
    """
    ok = True
    found: dict[str, list[dict]] = {}
    picked: dict[str, set] = {}
    notes: dict[str, list[str]] = {}
    errors: dict[str, list[str]] = {}
    stars: dict[str, int] = {}
    missed: dict[str, str] = {}
    x = feeds() if any(src["accounts"] for src in sources.values()) else {}
    deadline = min(deadline, time.monotonic() + DOMAIN_GITHUB_SECONDS)  # 读完 X 再开始算，X 慢不占 GitHub 的时间
    cutoff = now - timedelta(hours=radar.X_DOMAIN_WINDOW_HOURS)
    shown_before = radar.x_shown_before(db, day)
    for d, src in sources.items():
        if not radar.has_sources(src):
            continue
        items, failed, got_any = [], {}, False
        if src["github"]:
            items, seen, errs = _search_domain(db, src["github"], day=day, searcher=searcher, deadline=deadline)
            stars.update(seen)
            got_any = len(errs) < len(src["github"])
            if errs:
                failed["github"] = "；".join(dict.fromkeys(errs))
        if src["accounts"]:
            if isinstance(x, radar.XFetchError):
                failed["x"] = str(x)
            else:
                bad = {n: x[n.lower()] for n in src["accounts"] if isinstance(x[n.lower()], str)}
                missed.update(bad)
                if len(bad) == len(src["accounts"]):
                    failed["x"] = "X 账号全部没读到"
                else:
                    got_any = True
                for name, group in src["accounts"].items():
                    if name not in bad:
                        items += [it for it in radar.x_domain_items(x[name.lower()], group, now=now)
                                  if it["id"] not in shown_before]
        errors[d] = list(failed.values())
        if not got_any:
            radar.record_domain_failure(db, d, "；".join(errors[d]), started_at=started_at)
            print(f"[fail] {d}: {'；'.join(errors[d])}", file=sys.stderr)
            ok = False
            continue
        by_id = {it["id"]: it for it in items}
        old, old_day, old_picked = radar.stored_domain_items(db, d)
        picked[d] = old_picked if old_day == day else set()
        notes[d] = []
        for source, label in radar.SOURCE_LABELS.items():
            if source in failed:
                ok = False
                notes[d].append(f"{label} 这次没抓全，用上次的补了")
                print(f"[fail] {d}: {failed[source]}", file=sys.stderr)
        for it in old:
            expired = it["source"] == "x" and (not it["posted_at"] or datetime.fromisoformat(it["posted_at"]) < cutoff)
            if it["id"] in picked[d] or (it["source"] in failed and not expired):
                by_id.setdefault(it["id"], it)
        found[d] = list(by_id.values())
    for name, why in missed.items():
        print(f"[domains] @{name} 没读到：{why}", file=sys.stderr)

    ranked = radar.rank_domains(found, picked)
    for d, items in list(ranked.items()):
        try:
            radar.save_domain_day(db, d, day, items, started_at=started_at, note="；".join(notes[d]) or None,
                                  error="；".join(errors[d]) or None)
        except Exception as e:  # noqa: BLE001 -- 一个领域写不进去不影响别的
            ok = False
            del ranked[d]  # 没写进去的不取图
            why = f"写库失败：{type(e).__name__}"
            print(f"[fail] {d}: {why}", file=sys.stderr)
            with contextlib.suppress(sqlite3.Error):  # 库被锁住时连失败也记不进去
                radar.record_domain_failure(db, d, "；".join([*errors[d], why]), started_at=started_at)
            continue
        n_x, k_x = (sum(it["source"] == "x" for it in its) for its in (found[d], items))
        print(f"[ok] {d}: 找到 {len(found[d])} 条（X {n_x}），留下候选 {len(items)} 条（X {k_x}）")
    radar.save_star_snapshots(db, day, stars)
    # 按名次轮着取图：预算不够时每个领域排前面的先有图
    media([it for row in zip_longest(*ranked.values()) for it in row if it])
    return ok


LOCK_NAME = "radar_fetch.lock"


def _try_lock(data_dir) -> object | None:
    """整次抓榜拿一把跨进程的系统文件锁（进程被杀由系统自动释放），拿不到返回 None。返回的文件关掉即释放。"""
    path = Path(data_dir) / LOCK_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def run_fetch(
    *,
    board: str,
    data_dir: Path | str = Path("data"),
    html_fetcher=fetch_html,
    repo_meta_fetcher=fetch_repo_meta_gh,
    media_getter=None,
    repo_searcher=search_repos_gh,
    now: datetime | None = None,
) -> int:
    """执行指定榜单抓取。网络/解析失败返回 1；成功返回 0（取图失败不算）；另一次抓榜正在跑返回 3、什么都不动。
    media_getter 默认 radar_media.http_get（领域取图默认 media_get_gh）。"""
    ref = now if now is not None else datetime.now().astimezone()
    day = ref.date().isoformat()
    started_at = radar.now_iso(ref)

    targets = [*radar.BOARDS, "domains"] if board == "all" else [board]
    for b in targets:
        if b not in (*radar.BOARDS, "domains"):
            print(f"非法 board：{b}", file=sys.stderr)
            return 1
    sources = radar.load_domain_sources(data_dir) if "domains" in targets else {}
    if sources and not any(radar.has_sources(src) for src in sources.values()):
        targets.remove("domains")
        print("[skip] domains: 7 个领域都还没配来源", file=sys.stderr)
        if not targets:
            return 1

    lock = _try_lock(data_dir)  # 两次抓榜同时跑，清理和取图会互相踩：直接不让第二次跑
    if lock is None:
        print("另一次抓榜正在进行，这次不抓", file=sys.stderr)
        return 3
    db = radar.connect(Path(data_dir) / "radar.db")
    failed = False

    run_end = time.monotonic() + RUN_BUDGET_SECONDS
    media_spent = 0.0  # 各榜取图共用 radar_media.MEDIA_BUDGET_SECONDS；只算取图本身的时间

    def media(items, getter=media_getter):
        nonlocal media_spent
        t0 = time.monotonic()
        _attach_media(db, items, data_dir=Path(data_dir), day=day, getter=getter,
                      deadline=min(t0 + radar_media.MEDIA_BUDGET_SECONDS - media_spent, run_end))
        media_spent += time.monotonic() - t0

    x_read = None  # x_hot 和领域共用的一次 X 读取：谁先要谁触发，失败也记住，不再起第二次

    def x_feeds():
        nonlocal x_read
        if x_read is None:
            try:
                x_read = radar.read_x_feeds(
                    _x_read_order(Path(data_dir), sources, with_x_hot="x_hot" in targets),
                    rsshub_dir=load_x_config(data_dir)["rsshub_dir"], data_dir=data_dir, deadline=run_end)
            except radar.XFetchError as e:
                x_read = e
            except Exception as e:  # noqa: BLE001 -- 只记异常类型名，领域的 GitHub 部分照常
                x_read = radar.XFetchError(f"X 抓取失败：{type(e).__name__}")
        return x_read

    try:
        for b in targets:
            if b in GITHUB_TRENDING_URLS:
                ok = _fetch_github_board(
                    db,
                    b,
                    day=day,
                    started_at=started_at,
                    html_fetcher=html_fetcher,
                    repo_meta_fetcher=repo_meta_fetcher,
                    media=media,
                )
                if ok:
                    data = radar.get_board(db, b, now=ref)
                    all_data = radar.get_board(db, b, include_all=True, now=ref)
                    print(f"[ok] {b}: 总计 {len(all_data['items'])} 条，AI 相关 {len(data['items'])} 条")
                else:
                    data = radar.get_board(db, b, now=ref)
                    print(f"[fail] {b}: {data['error']}", file=sys.stderr)
                    failed = True
            elif b == "x_hot":
                ok = _fetch_x_board(db, day=day, started_at=started_at, data_dir=Path(data_dir), now=ref, media=media,
                                    feeds=x_feeds if "domains" in targets else None)
                data = radar.get_board(db, b, now=ref)
                if ok:
                    all_data = radar.get_board(db, b, include_all=True, now=ref)
                    print(f"[ok] x_hot: 总计 {len(all_data['items'])} 条，AI 相关 {len(data['items'])} 条")
                else:
                    print(f"[fail] x_hot: {data['error']}", file=sys.stderr)
                    failed = True
            else:
                try:
                    ok = _fetch_domains(db, sources, day=day, started_at=started_at, now=ref, feeds=x_feeds,
                                        searcher=repo_searcher, deadline=run_end,
                                        media=lambda items: media(items, media_getter or media_get_gh))
                except Exception as e:  # noqa: BLE001 -- 领域部分整个出错也不拖垮三个榜和清理
                    print(f"[fail] domains: {type(e).__name__}", file=sys.stderr)
                    ok = False
                failed = failed or not ok
        print(f"[media] 取图共用 {media_spent:.1f} 秒（预算 {radar_media.MEDIA_BUDGET_SECONDS} 秒）")
        try:
            gone = radar_media.cleanup(db, Path(data_dir) / radar_media.MEDIA_DIR, today=ref.date())
            if gone:
                print(f"[media] 清理了 {len(gone)} 张过期图")
        except Exception as e:  # noqa: BLE001 -- 清理失败下次再清
            print(f"[media] 清理失败：{type(e).__name__}", file=sys.stderr)
    finally:
        db.close()
        lock.close()

    return 1 if failed else 0


def refetch_covers(data_dir: Path | str, *, media_getter=media_get_gh, now: datetime | None = None) -> int:
    """旧封面（头像、方图、细长条）按现在的规则补取一次，取不到更好的就留着旧的。没试完的下次再跑会接着试。
    全部试完返回 0，还有没试完的返回 1，另一次抓榜正在跑返回 3。"""
    path = Path(data_dir) / "radar.db"
    if not path.is_file():
        print(f"没有 {path}", file=sys.stderr)
        return 1
    lock = _try_lock(data_dir)
    if lock is None:
        print("另一次抓榜正在进行，这次不补", file=sys.stderr)
        return 3
    sent = count()

    def getter(url, **kw):
        next(sent)
        return media_getter(url, **kw)

    db = radar.connect(path)
    try:
        items = radar_media.old_covers(db)
        print(f"[covers] 要补取 {len(items)} 条，最多发 {len(items) * radar_media.MAX_REQUESTS} 个请求", flush=True)
        _attach_media(db, items, data_dir=Path(data_dir), day=(now or datetime.now().astimezone()).date().isoformat(),
                      getter=getter, deadline=time.monotonic() + radar_media.MEDIA_BUDGET_SECONDS, refetch=True)
        left = len(radar_media.old_covers(db))
        new = sum(db.execute("SELECT cover_file FROM items WHERE id=?", (it["id"],)).fetchone()[0] != it["cover_file"]
                  for it in items)
    finally:
        db.close()
        lock.close()
    print(f"[covers] 换了 {new} 张，没有更好的 {len(items) - new - left} 条，没试完 {left} 条；发了 {next(sent)} 个请求")
    return 1 if left else 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="抓取 AI 前沿雷达榜单并写入 radar.db")
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument(
        "--board",
        choices=[*radar.BOARDS, "domains", "all"],
        help="要抓取的榜单：github_daily / github_weekly / x_hot / domains（7 个领域）/ all",
    )
    what.add_argument(
        "--refetch-covers",
        action="store_true",
        help="不抓榜，只把存成头像、方图、细长条的旧封面按现在的规则补取一次",
    )
    ap.add_argument(
        "--data-dir",
        default="data",
        help="存放 radar.db 的目录（默认 data）",
    )
    args = ap.parse_args(argv)
    if args.refetch_covers:
        return refetch_covers(args.data_dir)
    return run_fetch(board=args.board, data_dir=Path(args.data_dir))


if __name__ == "__main__":
    sys.exit(main())
