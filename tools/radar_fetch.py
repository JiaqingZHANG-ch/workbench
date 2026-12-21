"""AI 前沿雷达抓取脚本：抓 GitHub Trending（今日/本周）与 X 关注名单热帖（默认本机 RSSHub，可切 X 官方 API），写入 <data-dir>/radar.db。

用法：
    python tools/radar_fetch.py --board github_daily|github_weekly|x_hot|all [--data-dir data]

设计约束：
- 只用 Python 标准库（urllib + html.parser + subprocess 调用本机 gh api），不新增依赖；X 也走 urllib。
- 不在工作台 HTTP 请求链路里联网，只由定时任务或手动命令行跑。
- 解析出 0 条或少于 10 条视为失败（GitHub 改版信号），写进 fetch_runs.error、保留旧数据、退出码 1。
- X 只从 data/config.json 读 radar_x_source（"rsshub" 默认 / "api"）、radar_x_handles、radar_x_filter_handles、
  radar_rsshub_dir、radar_x_max_per_handle、radar_x_max_reads_per_run；X token 由 radar.fetch_x 自己读，这里不碰、不打印、不写日志。
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from workbench import radar  # noqa: E402

GITHUB_TRENDING_URLS = {
    "github_daily": ("daily", "https://github.com/trending?since=daily"),
    "github_weekly": ("weekly", "https://github.com/trending?since=weekly"),
}
MIN_GITHUB_ITEMS = 10
RECENT_SNAPSHOT_DAYS = 8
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


def _fetch_x_board(db, *, day: str, started_at: str, data_dir: Path, now: datetime) -> bool:
    """X 失败只记进 fetch_runs.error、保留旧数据，不影响 GitHub 两个榜。

    部分成功（有账号不存在、为了省钱跳过了账号）：读到的照常写入，再记一条失败说明原因，退出码 1。
    """
    try:
        cfg = load_x_config(data_dir)
        handles, source, rsshub_dir = cfg.pop("handles"), cfg.pop("source"), cfg.pop("rsshub_dir")
        if source == "rsshub":
            raw_items = radar.fetch_x_rsshub(handles, rsshub_dir=rsshub_dir, data_dir=data_dir, now=now,
                                             filter_handles=cfg["filter_handles"])
        elif source == "api":
            raw_items = radar.fetch_x(handles, data_dir=data_dir, now=now, **cfg)
        else:
            raise radar.XFetchError('radar_x_source 只能填 "rsshub"（默认）或 "api"')
        radar.save_board_snapshot(db, "x_hot", day, raw_items, started_at=started_at)
    except radar.XPartialFetch as e:
        radar.save_board_snapshot(db, "x_hot", day, e.items, started_at=started_at)
        radar.record_fetch_run(db, "x_hot", ok=False, error=str(e), started_at=started_at)
        return False
    except radar.XFetchError as e:
        radar.record_fetch_run(db, "x_hot", ok=False, error=str(e), started_at=started_at)
        return False
    except Exception as e:  # noqa: BLE001 -- 只记异常类型名，异常文本可能带接口原始响应
        radar.record_fetch_run(db, "x_hot", ok=False, error=f"X 抓取失败：{type(e).__name__}", started_at=started_at)
        return False
    return True


def run_fetch(
    *,
    board: str,
    data_dir: Path | str = Path("data"),
    html_fetcher=fetch_html,
    repo_meta_fetcher=fetch_repo_meta_gh,
    now: datetime | None = None,
) -> int:
    """执行指定榜单抓取。网络/解析失败返回 1；成功返回 0。"""
    ref = now if now is not None else datetime.now().astimezone()
    day = ref.date().isoformat()
    started_at = radar.now_iso(ref)

    targets = list(radar.BOARDS) if board == "all" else [board]
    for b in targets:
        if b not in radar.BOARDS:
            print(f"非法 board：{b}", file=sys.stderr)
            return 1

    db = radar.connect(Path(data_dir) / "radar.db")
    failed = False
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
                ok = _fetch_x_board(db, day=day, started_at=started_at, data_dir=Path(data_dir), now=ref)
                data = radar.get_board(db, b, now=ref)
                if ok:
                    all_data = radar.get_board(db, b, include_all=True, now=ref)
                    print(f"[ok] x_hot: 总计 {len(all_data['items'])} 条，AI 相关 {len(data['items'])} 条")
                else:
                    print(f"[fail] x_hot: {data['error']}", file=sys.stderr)
                    failed = True
    finally:
        db.close()

    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="抓取 AI 前沿雷达榜单并写入 radar.db")
    ap.add_argument(
        "--board",
        required=True,
        choices=[*radar.BOARDS, "all"],
        help="要抓取的榜单：github_daily / github_weekly / x_hot / all",
    )
    ap.add_argument(
        "--data-dir",
        default="data",
        help="存放 radar.db 的目录（默认 data）",
    )
    args = ap.parse_args(argv)
    return run_fetch(board=args.board, data_dir=Path(args.data_dir))


if __name__ == "__main__":
    sys.exit(main())
