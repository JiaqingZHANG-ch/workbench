"""快速检查：收工时拦住明显的错，平时一分钟左右跑完。合并前仍要跑完整的 tools/check.py。

步骤都从 tools/check.py 拿，这里只管挑和分份：
  跑    Python 和网页脚本的语法、不开浏览器的 node 测试、普通 pytest（分 3 份同时跑）、doctor（有 data/config.json 才跑）
  挑着跑  慢测试 SLOW：这次改动牵涉到才跑
  不跑   浏览器测试（pytest 标了 browser 的、node 里用到 findBrowser 的）、端到端测试、一屏检查、功能清单检查
跳过的、认不出对应测试的，都打印出来。

退出码：0 跑了的全过；1 至少一步没过（含超时）；64 参数不对，没查；75 排队等到上限也没轮到，没查，不算过也不算没过（见 tools/check_slot.py）。
"""
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import glob
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check  # noqa: E402
import check_slot  # noqa: E402

SLOW = ("tests/test_autostart.py", "tests/test_testmode.py")  # 各要一分钟上下
END_TO_END = "tests/test_evals.py::test_run_reference_end_to_end_in_subprocesses"
WORKERS = 5  # 16 核的电脑只占一小部分，别的会话还在用
TIME_LIMIT = 240  # 整体时限，不含排队。收工钩子最多等 270 秒：自己先停下说清楚，也不留下没人管的子进程

PY_SYNTAX = "import sys; [compile(open(f, 'rb').read(), f, 'exec') for f in sys.argv[1:]]"
# 不能直接 node --check 文件：.js 里写了 import/export 时，语法错它也返回 0
JS_SYNTAX = """
for (const f of process.argv.slice(1)) {
  const r = require('child_process').spawnSync(process.execPath, ['--input-type=module', '--check'],
    {input: require('fs').readFileSync(f), encoding: 'utf8'});
  if (r.status !== 0) { process.exitCode = 1; console.log('✗ ' + f + '\\n' + r.stderr); }
}"""


def _git_lines(root: str, *args: str) -> list[str]:
    r = check._git(root, "-c", "core.quotePath=false", *args)
    r.check_returncode()  # git 用不了就直接报错退出，不能当成「没有改动」
    return r.stdout.splitlines()


def syntax_steps(root: str) -> list[tuple[str, list[str]]]:
    def files(*patterns):
        listed = _git_lines(root, "ls-files", "-co", "--exclude-standard", "--", *patterns)
        return [f for f in listed if os.path.exists(os.path.join(root, f))]

    return [
        ("Python 语法", ["uv", "run", "python", "-c", PY_SYNTAX, *files("*.py")]),
        ("网页脚本语法", ["node", "-e", JS_SYNTAX, *files("web/*.js", "*.mjs")]),
    ]


def changed_files(root: str) -> tuple[set[str], str]:
    """没提交的改动，加上相对基线已提交的（基线和完整检查用同一个）。第二个值是看不全的原因。"""
    changed = {*_git_lines(root, "diff", "--name-only", "HEAD"), *_git_lines(root, "ls-files", "-o", "--exclude-standard")}
    base, _, reason = check._git_base_ref(root)
    if base:  # 三个点：基线那边别人新加的提交不算这次的改动
        changed |= {*_git_lines(root, "diff", "--name-only", f"{base}...HEAD")}
    return changed, reason


def _imports(text: str) -> set[str]:
    try:
        nodes = list(ast.walk(ast.parse(text)))
    except SyntaxError:
        return set()  # 语法那一步会报
    names = [a.name for n in nodes if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names]
    names += [n.module or "" for n in nodes if isinstance(n, ast.ImportFrom)]
    return {part for name in names for part in name.split(".")}


def match_tests(root: str, changed: set[str]) -> tuple[set[str], list[str]]:
    """(牵涉到的测试文件, 没认出对应测试的改动)。
    shortcut: 只认测试自己、同名（x.py 对 test_x*.py）、测试里写了的文件名、直接 import 的模块；隔一层的牵涉看不出来，漏多了再换成按覆盖率对应。"""
    tests = {}
    for f in glob.glob("tests/**/*", root_dir=root, recursive=True):
        if re.search(r"(^|[\\/])test_[^\\/]*\.py$|\.test\.mjs$", f):
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                text = fh.read()
            tests[f.replace("\\", "/")] = (text, _imports(text) if f.endswith(".py") else set())
    hit, unknown = set(), []
    for path in sorted(changed):
        name = os.path.basename(path)
        stem, ext = os.path.splitext(name)
        word = re.compile(rf"(?<![\w.-]){re.escape(name)}(?![\w-])")
        found = {t for t, (text, imports) in tests.items()
                 if t == path or word.search(text) or (ext == ".py" and (stem in imports or t.startswith(f"tests/test_{stem}")))}
        hit |= found
        if not found:
            unknown.append(path)
    return hit, unknown


def run(root: str = check.ROOT, runner=check._run_cmd) -> int:
    def say(text):
        print(text, flush=True)

    def read(f):
        with open(os.path.join(root, f), encoding="utf-8") as fh:
            return fh.read()

    deadline = time.monotonic() + TIME_LIMIT
    env = {**os.environ, "PYTHONUTF8": "1"}
    changed, unclear = changed_files(root)
    hit, unknown = match_tests(root, changed)
    say(f"改动 {len(changed)} 个文件，牵涉到的测试：{'、'.join(sorted(hit)) or '无'}")
    if unclear:
        say(f"没认出全部改动（{unclear}），慢测试都跑")
    if unknown:
        say(f"没认出对应测试的改动：{'、'.join(unknown)}")

    steps = dict(check.build_base_steps(root))
    pytest_cmd = steps.pop("pytest")
    browser = [name for name, cmd in steps.items() if "findBrowser" in read(cmd[-1])]
    slow = [f for f in SLOW if os.path.exists(os.path.join(root, f))]
    run_slow = [f for f in slow if unclear or f in hit]
    # 前两份点名跑，第 3 份跑「其余全部」：以后加的测试不会两边都漏
    normal = sorted({f.replace("\\", "/") for f in glob.glob("tests/**/test_*.py", root_dir=root, recursive=True)} - {*slow})
    one, two = normal[::3], normal[1::3]
    fast = [*pytest_cmd, "-m", "not browser", "--deselect", END_TO_END]
    todo = [  # 快的放前面，明显的错几秒就能看到
        *syntax_steps(root),
        *((name, cmd) for name, cmd in steps.items() if name not in browser),
        *((f"pytest {f}", [*pytest_cmd, f]) for f in run_slow),
        ("pytest（第 1 份）", [*fast, *one]),
        ("pytest（第 2 份）", [*fast, *two]),
        ("pytest（第 3 份）", [*fast, *(f"--ignore={f}" for f in [*one, *two, *slow])]),
    ]

    def note(label, f):
        return f"{label}（这次改动牵涉到）" if f in hit else label

    skipped = [f"{f}（慢，没认出牵涉，没跑）" for f in slow if f not in run_slow]
    for f in normal:
        n = len(re.findall(r"^(?:@|pytestmark\s*=.*)pytest\.mark\.browser\b", read(f), re.M))
        if n:
            skipped.append(note(f"{n} 个浏览器测试 {f}", f))
    skipped += [note(f"浏览器测试 {name}", name.replace("node ", "tests/")) for name in browser]
    skipped += [note(f"端到端测试 {END_TO_END}", END_TO_END.split("::")[0]), check.ONE_SCREEN_NAME, check.INVENTORY_NAME]
    if check.has_local_config(root):
        todo.append(check.DOCTOR_STEP)
    else:
        skipped.append(f"{check.DOCTOR_STEP[0]}（没有 data/config.json）")

    def timed(cmd):
        return runner(cmd, root, env, timeout=max(1, deadline - time.monotonic()))

    results = []
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = {pool.submit(timed, cmd): name for name, cmd in todo}
        for job in as_completed(jobs):
            rc, tail = job.result()
            results.append(check.CheckResult(jobs[job], "pass" if rc == 0 else "fail", detail=tail))
            say(check.format_result(results[-1]))  # 收工钩子认格式：从第一条结果起只能有 ✓、✗ 和报错、结论：、跳过：
    code, summary = check.evaluate(results)
    say(summary)
    say(f"跳过：{'、'.join(skipped)}。合并前仍要跑完整的 tools/check.py")
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # 本机默认 GBK，打印 ✓ 会崩
    parser = check_slot.Parser()
    # 收工钩子读这个文件里有没有带引号的 --wait 来认会不会排队，别挪进 check_slot.py
    parser.add_argument("--wait", type=check_slot.seconds, default=check_slot.WAIT["quick"], metavar="秒", help="最多排队多久，默认 %(default)s；0 是不等")
    check_slot.enter("quick", check.ROOT, parser.parse_args().wait)
    sys.exit(run())
