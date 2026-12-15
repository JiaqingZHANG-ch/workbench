"""完成检查：改完代码算不算「做完」，就看这一个脚本的退出码。

Claude 的 Stop 钩子、Codex 裁判、人手动验收都跑它：python tools/check.py
先同时跑不开浏览器的（pytest 分几份、node 测试），跑完再一个一个跑开浏览器的、doctor、一屏检查、功能清单检查。

退出码：
  0  全部通过（允许非必查项 SKIP，例如无 data/config.json 时跳过 doctor）
  1  至少有一项检查失败（✗）
  2  没有失败项，但至少有一项必查项被跳过（SKIP），整体不算通过
  64 参数不对，没查
  75 排队等到上限也没轮到，没查：不算通过，也不算没过（全机同时只跑一份，见 tools/check_slot.py；--wait 秒 定最多等多久）

环境变量：
  WORKBENCH_TEST_URL  一屏检查使用的独立测试服地址，默认 http://127.0.0.1:8791（绝不碰 8790）
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import glob
import http.client
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_TEST_URL = "http://127.0.0.1:8791"
ONE_SCREEN_TIMEOUT = 120
WORKBENCH_MARKERS = ("<title>工作台</title>", 'id="side"', '<main id="app"></main>')

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_REQUIRED_SKIP = 2
FEATURE_INVENTORY_SKIP_CODE = 3

# 步骤只在这个文件里定义，tools/check_quick.py 也从这里拿；加步骤时它要么跟着跑、要么写明跳过（test_check_quick.py 会查）
DOCTOR_STEP = ("doctor", ["uv", "run", "python", "-m", "workbench.doctor"])
ONE_SCREEN_NAME = "一屏检查"
INVENTORY_NAME = "功能清单检查"
BROWSER_NAME = "pytest 浏览器测试"

SLOW = ("tests/test_autostart.py", "tests/test_testmode.py")  # 各要半分钟到一分钟
END_TO_END = "tests/test_evals.py::test_run_reference_end_to_end_in_subprocesses"
WORKERS = 4  # 不开浏览器的步骤同时跑几个。2026-12-22 实测：2 个 202 秒，3 个 113，4 个 98，5 个 108 而且 CPU 四成时间占满


@dataclass
class CheckResult:
    name: str
    status: str  # "pass" | "fail" | "skip"
    required: bool = True
    reason: str = ""
    detail: str = ""
    seconds: float | None = None


@dataclass
class WebChangeInfo:
    changed: bool
    reason: str = ""  # 无法判断而按改动处理时的原因
    git_error: str = ""  # git 命令无法启动（如缺失）时的错误


def normalize_test_url(raw: str | None) -> tuple[str | None, str]:
    """规范化并校验测试服地址（唯一真值）：去掉首尾空格、协议/主机转小写；严禁 8790、非本机主机与凭据泄漏。"""
    text = (DEFAULT_TEST_URL if raw is None else raw).strip()
    if not text:
        return None, "测试服地址为空"
    try:
        p = urllib.parse.urlsplit(text)
    except ValueError:
        return None, "测试服地址解析失败"
    # 优先拦账号密码，且绝不在报错里回显原始地址
    if p.username is not None or p.password is not None or "@" in p.netloc:
        return None, "地址含账号密码，已拒绝"
    if any(ch.isspace() for ch in text):
        return None, "测试服地址包含非法空格，已拒绝"
    if not text.isascii():
        return None, "测试服地址包含非 ASCII 字符（如中文），已拒绝"
    scheme = p.scheme.lower()
    if scheme not in ("http", "https"):
        return None, "测试服协议非法（仅允许 http/https）"
    host = (p.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost"):
        return None, f"测试服主机必须是 127.0.0.1 或 localhost，当前为：{host or '(空)'}"
    try:
        port = p.port
    except ValueError:
        return None, "测试服端口非法"
    if port == 8790:
        return None, "禁止连接 8790（运行中真库服务），请使用独立测试服（默认 8791）"
    netloc = f"{host}:{port}" if port is not None else host
    path = p.path.rstrip("/")
    return urllib.parse.urlunsplit((scheme, netloc, path, "", "")), ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _git(root: str, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", root, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _has_upstream_config(root: str, branch: str) -> bool:
    for key in (f"branch.{branch}.remote", f"branch.{branch}.merge"):
        r = _git(root, "config", "--get", key)
        if r.returncode == 0 and r.stdout.strip():
            return True
    return False


def _git_base_ref(root: str) -> tuple[str | None, str, str]:
    """只用一个确定的基线：优先 @{upstream}，没有上游才用 french-rules。
    返回 (base, diff_mode, reason)：
      - diff_mode 为 "triple"（base...HEAD）、"endpoints"（base HEAD）、"worktree_only"（仅看未提交改动）
      - 无法可靠比较时返回 (None, "", reason)，上层一律按「改了 web/」处理。
    """
    head_proc = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    if head_proc.returncode != 0 or not head_proc.stdout.strip():
        return None, "", "无法解析 HEAD 提交"
    head_sha = head_proc.stdout.strip()

    branch_proc = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD")
    cur_branch = branch_proc.stdout.strip() if branch_proc.returncode == 0 else None

    if cur_branch is not None and _has_upstream_config(root, cur_branch):
        up = _git(root, "rev-parse", "--verify", "--quiet", "@{upstream}")
        if up.returncode != 0 or not up.stdout.strip():
            return None, "", f"当前分支 {cur_branch} 已配置上游，但 @{{upstream}} 引用解析失败"
        base = "@{upstream}"
        base_sha = up.stdout.strip()
    else:
        # 没配上游：当前就在 french-rules 上时，把它当作本地基线，只看未提交的 web/ 改动
        if cur_branch == "french-rules":
            return "french-rules", "worktree_only", ""
        fr = _git(root, "rev-parse", "--verify", "--quiet", "french-rules")
        if fr.returncode != 0 or not fr.stdout.strip():
            if cur_branch is None:
                return None, "", "当前为 detached HEAD，无上游且找不到基线 french-rules"
            return None, "", f"当前分支 {cur_branch} 无上游且找不到基线 french-rules"
        base = "french-rules"
        base_sha = fr.stdout.strip()

    mb_proc = _git(root, "merge-base", base, "HEAD")
    if mb_proc.returncode != 0 or not mb_proc.stdout.strip():
        return None, "", f"基线 {base} 与 HEAD 无法计算 merge-base"
    mb_sha = mb_proc.stdout.strip()

    if mb_sha == head_sha:
        if cur_branch is None:
            return None, "", f"当前为 detached HEAD，且与基线 {base} 的 merge-base 等于 HEAD"
        if base_sha != head_sha:
            # HEAD 落后于基线：只比较 HEAD 和基线两端在 web/ 下的差异，不无条件判改了 web/
            return base, "endpoints", ""

    return base, "triple", ""


def detect_web_change(root: str = ROOT) -> WebChangeInfo:
    """检查改动是否涉及 web/（未提交改动含 -uall 未跟踪文件 + 相对唯一基线的已提交改动）。
    任何无法判断的情况一律按「改了 web/」处理并给出原因。
    """
    try:
        st = _git(root, "status", "-uall", "--porcelain", "--", "web/")
    except OSError as e:
        return WebChangeInfo(
            changed=True,
            reason=f"无法判断 web/ 改动（git 不可用：{e}），按改动 web/ 处理",
            git_error=f"找不到或无法启动 git：{e}",
        )

    if st.returncode != 0:
        err = (st.stderr or st.stdout).strip().splitlines()[:1]
        detail = err[0] if err else f"exit {st.returncode}"
        return WebChangeInfo(changed=True, reason=f"无法判断 web/ 改动（git status 失败：{detail}），按改动 web/ 处理")
    if st.stdout.strip():
        return WebChangeInfo(changed=True)

    try:
        base, diff_mode, base_reason = _git_base_ref(root)
    except OSError as e:
        return WebChangeInfo(
            changed=True,
            reason=f"无法判断 web/ 改动（git 不可用：{e}），按改动 web/ 处理",
            git_error=f"找不到或无法启动 git：{e}",
        )

    if not base:
        return WebChangeInfo(changed=True, reason=f"无法判断 web/ 改动（{base_reason}），按改动 web/ 处理")

    if diff_mode == "worktree_only":
        return WebChangeInfo(changed=False)

    diff_args = (
        ("diff", "--name-only", base, "HEAD", "--", "web/")
        if diff_mode == "endpoints"
        else ("diff", "--name-only", f"{base}...HEAD", "--", "web/")
    )
    try:
        diff = _git(root, *diff_args)
    except OSError as e:
        return WebChangeInfo(
            changed=True,
            reason=f"无法判断 web/ 改动（git 不可用：{e}），按改动 web/ 处理",
            git_error=f"找不到或无法启动 git：{e}",
        )

    if diff.returncode != 0:
        err = (diff.stderr or diff.stdout).strip().splitlines()[:1]
        detail = err[0] if err else f"exit {diff.returncode}"
        return WebChangeInfo(changed=True, reason=f"无法判断 web/ 改动（git diff 失败：{detail}），按改动 web/ 处理")
    if diff.stdout.strip():
        return WebChangeInfo(changed=True)
    return WebChangeInfo(changed=False)


def web_changed(root: str = ROOT) -> bool:
    return detect_web_change(root).changed


def server_reachable(url: str, timeout: float = 2.0) -> bool:
    """严格探测独立测试服：不跟随重定向、绕过系统代理，仅 HTTP 200 且页面包含工作台特有标记才算开启。"""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    probe_url = url.rstrip("/") + "/"
    try:
        with opener.open(probe_url, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = resp.read(65536).decode("utf-8", errors="replace")
            return all(marker in body for marker in WORKBENCH_MARKERS)
    except (urllib.error.HTTPError, urllib.error.URLError, http.client.InvalidURL, UnicodeEncodeError, OSError):
        return False


def _failure_tail(output: str, limit: int = 30, min_tail_with_cross: int = 20) -> str:
    lines = output.strip().splitlines()
    if len(lines) <= limit:
        return "\n".join(lines)

    bad_indices: list[int] = []
    in_bad = False
    for idx, line in enumerate(lines):
        if line.startswith("✗"):
            in_bad = True
            bad_indices.append(idx)
        elif in_bad and (line.startswith(" ") or line.startswith("\t")):
            bad_indices.append(idx)
        else:
            in_bad = False

    # 不含 ✗ 的普通日志（如 pytest / node）恢复保留末 30 行
    if not bad_indices:
        return "\n".join(lines[-limit:])

    # 含 ✗ 的日志：保留开头的 ✗ 段，同时尾部至少留 20 行诊断
    tail_n = min(len(lines), min_tail_with_cross)
    tail_start = len(lines) - tail_n
    head_idxs = [i for i in bad_indices if i < tail_start][:limit]
    if not head_idxs:
        return "\n".join(lines[-max(limit, tail_n):])
    head_lines = [lines[i] for i in head_idxs]
    tail_lines = lines[tail_start:]
    return "\n".join([*head_lines, "……（中间省略）……", *tail_lines])


def _kill_process_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def _run_cmd(
    cmd: list[str],
    root: str,
    env: dict[str, str],
    timeout: float | None = None,
) -> tuple[int, str]:
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=root,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except FileNotFoundError as e:
        return 1, f"找不到命令 {cmd[0]}：{e}"
    except OSError as e:
        return 1, f"无法启动命令 {cmd[0]}：{e}"
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc.pid)
        try:
            proc.communicate(timeout=5)
        except Exception:
            pass
        return 1, f"命令执行超时（超过 {timeout} 秒）"
    return proc.returncode, _failure_tail((stdout or "") + (stderr or ""))


def format_result(r: CheckResult) -> str:
    took = "" if r.seconds is None else f"（{r.seconds:.1f} 秒）"
    if r.status == "pass":
        return f"✓ {r.name}{took}"
    if r.status == "skip":
        return f"SKIP {r.name}：{r.reason}"
    if r.detail:
        return f"✗ {r.name}{took}\n{r.detail}"
    return f"✗ {r.name}{took}"


def evaluate(results: list[CheckResult]) -> tuple[int, str]:
    failed = [r.name for r in results if r.status == "fail"]
    req_skipped = [r.name for r in results if r.status == "skip" and r.required]
    opt_skipped = [r.name for r in results if r.status == "skip" and not r.required]

    if failed:
        parts = [f"失败：{'、'.join(failed)}"]
        if req_skipped:
            parts.append(f"必查项被跳过：{'、'.join(req_skipped)}")
        return EXIT_FAIL, f"结论：未通过（{'；'.join(parts)}）"

    if req_skipped:
        return EXIT_REQUIRED_SKIP, f"结论：未通过（必查项被跳过：{'、'.join(req_skipped)}）"

    if opt_skipped:
        return EXIT_OK, f"结论：通过（跳过非必查项：{'、'.join(opt_skipped)}）"

    return EXIT_OK, "结论：通过"


def has_local_config(root: str) -> bool:
    return os.path.exists(os.path.join(root, "data", "config.json"))


def build_base_steps(root: str = ROOT) -> list[tuple[str, list[str]]]:
    return [
        ("pytest", ["uv", "run", "python", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"]),
        *[
            (f"node {os.path.basename(f)}", ["node", "--test", f])
            for f in sorted(glob.glob(os.path.join(root, "tests", "*.test.mjs")))
        ],
    ]


def split_pytest(root: str) -> tuple[list[str], list[str], list[tuple[str, list[str]]]]:
    """(慢测试文件, 普通测试文件, 普通测试分成的几份：名字和 pytest 参数)，check_quick.py 也用。
    前两份点名跑，第 3 份跑「其余全部」：以后加的测试不会两边都漏。"""
    slow = [f for f in SLOW if os.path.exists(os.path.join(root, f))]
    normal = sorted({f.replace("\\", "/") for f in glob.glob("tests/**/test_*.py", root_dir=root, recursive=True)} - {*slow})
    one, two = normal[::3], normal[1::3]
    parts = [(f"pytest（第 {i} 份）", args) for i, args in enumerate([one, two], 1) if args]  # 空的不能跑：不带文件名就是全部
    parts.append(("pytest（第 3 份）", [f"--ignore={f}" for f in [*one, *two, *slow]]))
    return slow, normal, [(name, ["-m", "not browser", "--deselect", END_TO_END, *args]) for name, args in parts]


def opens_browser(test_file: str) -> bool:
    with open(test_file, encoding="utf-8") as fh:
        return bool(re.search(r"browser_helper|findBrowser|msedge|chrome\.exe", fh.read()))


def split_steps(root: str) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    """(可以同时跑的, 开浏览器、要一个一个跑的)。合起来就是 build_base_steps 的全部，一条不多一条不少。"""
    steps = dict(build_base_steps(root))
    pytest_cmd = steps.pop("pytest")
    slow, normal, parts = split_pytest(root)
    together = [(name, cmd) for name, cmd in steps.items() if not opens_browser(cmd[-1])]
    together += [(name, [*pytest_cmd, *args]) for name, args in parts]
    together += [(f, [*pytest_cmd, "-m", "not browser", f]) for f in slow]
    if END_TO_END.split("::")[0] in normal:
        together.append((f"端到端测试 {END_TO_END}", [*pytest_cmd, END_TO_END]))
    alone = [(BROWSER_NAME, [*pytest_cmd, "-m", "browser"])]
    alone += [(name, cmd) for name, cmd in steps.items() if opens_browser(cmd[-1])]
    return together, alone


def _call_runner(runner, cmd: list[str], root: str, env: dict[str, str], timeout: float | None = None) -> tuple[int, str]:
    if timeout is None:
        return runner(cmd, root, env)
    try:
        return runner(cmd, root, env, timeout=timeout)
    except TypeError:
        return runner(cmd, root, env)


def run_checks(
    root: str = ROOT,
    *,
    test_url: str | None = None,
    runner=_run_cmd,
    has_config=None,
    is_web_changed=None,
    is_server_up=server_reachable,
    one_screen_timeout: float = ONE_SCREEN_TIMEOUT,
) -> tuple[list[CheckResult], int, str, list[str]]:
    env = {**os.environ, "PYTHONUTF8": "1"}
    config_exists = (
        has_config()
        if has_config is not None
        else has_local_config(root)
    )

    results: list[CheckResult] = []
    notes: list[str] = []

    def timed(name: str, cmd: list[str], env: dict[str, str] = env, timeout: float | None = None) -> tuple[int, CheckResult]:
        start = time.monotonic()
        rc, tail = _call_runner(runner, cmd, root, env, timeout=timeout)
        return rc, CheckResult(name, "pass" if rc == 0 else "fail", detail=tail, seconds=time.monotonic() - start)

    together, alone = split_steps(root)
    with ThreadPoolExecutor(WORKERS) as pool:
        results += [r for _, r in pool.map(lambda step: timed(*step), together)]
    results += [timed(*step)[1] for step in alone]  # 上面的全跑完才开浏览器

    # doctor 检查本机真实知识库，依赖不进 git 的 data/config.json；
    # 无配置时（如 Orca worktree / CI / 公开仓库新克隆）按非必查项跳过，有配置时运行且失败算 ✗。
    if config_exists:
        results.append(timed(*DOCTOR_STEP)[1])
    else:
        results.append(CheckResult(DOCTOR_STEP[0], "skip", required=False, reason="没有 data/config.json"))

    if is_web_changed is None:
        web_info = detect_web_change(root)
    else:
        raw_changed = is_web_changed(root)
        web_info = raw_changed if isinstance(raw_changed, WebChangeInfo) else WebChangeInfo(changed=bool(raw_changed))

    if web_info.git_error:
        results.append(CheckResult("git（web/ 改动检测）", "fail", required=True, detail=web_info.git_error))
    if web_info.reason:
        notes.append(f"说明：{web_info.reason}")

    # 只在需要跑前端页面检查时才校验测试服地址
    if web_info.changed:
        raw_url = test_url if test_url is not None else os.environ.get("WORKBENCH_TEST_URL")
        normalized_url, url_error = normalize_test_url(raw_url)
        if url_error:
            results.append(CheckResult(ONE_SCREEN_NAME, "fail", required=True, detail=url_error))
            results.append(CheckResult(INVENTORY_NAME, "fail", required=True, detail=url_error))
        else:
            assert normalized_url is not None
            try:
                server_ok = is_server_up(normalized_url)
            except (http.client.InvalidURL, UnicodeEncodeError, ValueError) as e:
                err_detail = f"测试服地址异常：{type(e).__name__}: {e}"
                results.append(CheckResult(ONE_SCREEN_NAME, "fail", required=True, detail=err_detail))
                results.append(CheckResult(INVENTORY_NAME, "fail", required=True, detail=err_detail))
            else:
                if server_ok:
                    # ONE_SCREEN_FONT_ORIGINS 仅供测试使用，check.py 不透传，运行时只用默认 Google Fonts 白名单
                    browser_env = {k: v for k, v in env.items() if k.upper() != "ONE_SCREEN_FONT_ORIGINS"}
                    cmd = ["node", os.path.join(root, "tools", "check_one_screen.mjs"), normalized_url]
                    results.append(timed(ONE_SCREEN_NAME, cmd, browser_env, one_screen_timeout)[1])

                    inv_cmd = ["node", os.path.join(root, "tools", "feature_inventory.mjs"), normalized_url]
                    rc, inv = timed(INVENTORY_NAME, inv_cmd, browser_env, one_screen_timeout)
                    if rc == FEATURE_INVENTORY_SKIP_CODE:
                        inv.status, inv.reason = "skip", "有可选页没配置，没验证"
                    results.append(inv)
                else:
                    results.append(CheckResult(ONE_SCREEN_NAME, "skip", required=True, reason="测试服没开"))
                    results.append(CheckResult(INVENTORY_NAME, "skip", required=True, reason="测试服没开"))

    code, summary = evaluate(results)
    return results, code, summary, notes


def main() -> int:
    # 本机默认 GBK：不设的话被管道接走时打印 ✓ 就崩，子进程的中文也会乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    results, code, summary, notes = run_checks(ROOT)
    for note in notes:
        print(note)
    for r in results:
        print(format_result(r))
    print(summary)
    return code


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import check_slot
    if hasattr(sys.stdout, "reconfigure"):  # 排队那几句在 main() 之前打印
        sys.stdout.reconfigure(encoding="utf-8")
    parser = check_slot.Parser()
    # 收工钩子读这个文件里有没有带引号的 --wait 来认会不会排队，别挪进 check_slot.py
    parser.add_argument("--wait", type=check_slot.seconds, default=check_slot.WAIT["full"], metavar="秒", help="最多排队多久，默认 %(default)s；0 是不等")
    check_slot.enter("full", ROOT, parser.parse_args().wait)
    sys.exit(main())
