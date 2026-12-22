"""tools/check_slot.py：全机的检查排队跑。名额目录都用临时的，不碰真的；内存读数用假的，机器忙的时候也能测。"""
import importlib.util
import os
import re
import runpy
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="只在 Windows 上排队")

TOOLS = Path(__file__).resolve().parents[1] / "tools"
PY = getattr(sys, "_base_executable", sys.executable)  # .venv 的 python 是个外壳，会再起一层；要对 PID、要强杀，得直接起本体
FAKE_MEMORY = "import sys; sys.path.insert(0, sys.argv.pop(1)); import check_slot; check_slot.memory_gb = lambda: (99, 99); "
SLOT = [PY, "-c", FAKE_MEMORY + "sys.exit(check_slot.main())", str(TOOLS)]
HOLD = [PY, "-c", "import os; print('在跑', os.getpid(), flush=True); input()"]  # 跑到有人往 stdin 写一行为止


def entry(script):
    """在工作区里跑 tools/ 下的检查，走真的命令行入口，只有内存读数是假的：真的不够时会靠内存闸得到 75，测不到排队。"""
    return [PY, "-c", FAKE_MEMORY + f"import runpy; runpy.run_path('tools/{script}', run_name='__main__')", "tools"]


def assert_gave_up(line, at_least):
    """最后一行一字不差；秒数不能少于上限，忙的时候可以多一点。"""
    m = re.fullmatch(r"没轮到，这次没查（退出码 75）：等了 (\d+) 秒。不算通过，也不算没过", line)
    assert m and at_least <= int(m[1]) <= at_least + 20, line


@pytest.fixture
def env(tmp_path):
    clean = {k: v for k, v in os.environ.items() if k != "WORKBENCH_CHECK_SLOT"}  # 这份测试自己可能就在 check.py 里跑
    return {**clean, "WORKBENCH_CHECK_DIR": str(tmp_path / "slots"), "PYTHONUTF8": "1"}


@pytest.fixture
def start(tmp_path, env):
    """在名叫「甲区」的工作区里起一份，测完全部收掉。"""
    (tmp_path / "甲区" / ".git").mkdir(parents=True)
    started = []

    def go(*args, cmd=HOLD):
        started.append(subprocess.Popen([*SLOT, *args, "--", *cmd], cwd=tmp_path / "甲区", env=env, encoding="utf-8",
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        # 从正常优先级起：在 check.py 里跑时外层已经低了，不写这个，不降也测不出来
                                        creationflags=subprocess.NORMAL_PRIORITY_CLASS))
        return started[-1]

    yield go
    for p in started:
        p.kill()  # 名额先放
        p.stdin.close()  # 里面那条命令读到头，自己退
        p.stdout.close()
        p.wait()


@pytest.fixture
def slot(monkeypatch, env):
    monkeypatch.setenv("WORKBENCH_CHECK_DIR", env["WORKBENCH_CHECK_DIR"])
    monkeypatch.delenv("WORKBENCH_CHECK_SLOT", raising=False)
    spec = importlib.util.spec_from_file_location("check_slot", TOOLS / "check_slot.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def running(p):
    """等到它里面的命令跑起来。"""
    line = p.stdout.readline()
    if not line.startswith("在跑"):
        p.kill()
        p.stdin.close()  # 里面的命令在等输入，不收掉下面就读不到头：该红的变成挂住
        pytest.fail(line + p.stdout.read())
    return int(line.split()[1])


def test_second_full_waits_says_who_is_ahead_then_starts_right_after(start):
    first = start("full")
    running(first)
    second = start("full", "--wait", "50")
    line = second.stdout.readline()
    assert re.search(rf"甲区（PID {first.pid}，\d\d:\d\d:\d\d 开始）.*已等 \d+ 秒", line), line
    time.sleep(1.5)
    assert second.poll() is None
    t = time.monotonic()
    first.communicate("\n")
    running(second)  # 中间没有再刷一行，不然这里读到的是排队那句
    assert time.monotonic() - t < 20


def test_two_quick_together_third_waits_and_full_is_counted_apart(start):
    a, b = start("quick"), start("quick")
    running(a), running(b)
    third = start("quick", "--wait", "0")
    out = third.communicate()[0].splitlines()
    assert third.returncode == 75
    assert len(out) == 2 and f"PID {a.pid}，" in out[0] and f"PID {b.pid}，" in out[0]
    assert_gave_up(out[1], 0)
    running(start("full", "--wait", "0"))


def test_killed_holder_frees_the_slot_even_if_its_child_lives_on(start):
    first = start("full")
    child = running(first)
    first.kill()
    first.wait()
    running(start("full", "--wait", "10"))
    os.kill(child, signal.SIGTERM)  # 还活着才杀得到，不然这里报错


def test_gives_up_with_75_after_the_wait_limit(start):
    running(start("full"))
    p = start("full", "--wait", "2")
    out = p.communicate()[0].splitlines()
    assert p.returncode == 75
    assert "甲区" in out[-2]
    assert_gave_up(out[-1], 2)


def test_child_of_a_holder_does_not_queue_again(start):
    """check.py 跑 pytest、pytest 里又起一份检查：再领就是自己等自己。"""
    p = start("full", cmd=[*SLOT, "full", "--wait", "0", "--", PY, "-c", "print('里面那份跑了')"])
    assert p.communicate()[0] == "里面那份跑了\n"
    assert p.returncode == 0


@pytest.mark.parametrize("code", [0, 1, 3, 75, 0xC0000005])
def test_wrapped_exit_code_comes_back_unchanged(start, code):
    p = start("quick", cmd=[PY, "-c", f"import ctypes; ctypes.windll.kernel32.ExitProcess(ctypes.c_uint({code}))"])
    assert p.communicate()[0] == ""
    assert p.returncode == code


def test_holder_and_its_children_run_below_normal(start):
    show = "import ctypes; k = ctypes.windll.kernel32; print(k.GetPriorityClass(ctypes.c_void_p(-1)))"
    assert start("quick", cmd=[PY, "-c", show]).communicate()[0].strip() == str(subprocess.BELOW_NORMAL_PRIORITY_CLASS)


def test_low_memory_waits_and_enough_memory_runs(slot, monkeypatch, capsys):
    phys, commit = slot.MEMORY
    readings = [(phys - 0.1, commit), (phys, commit - 0.1), (phys, commit)]
    monkeypatch.setattr(slot, "memory_gb", lambda: readings.pop(0))
    monkeypatch.setattr(slot.time, "sleep", lambda _s: None)
    os.close(slot.claim("full", "甲区", 60))
    assert readings == []
    assert "内存不够" in capsys.readouterr().out


def test_needs_4g_of_free_physical_memory(slot, monkeypatch, capsys):
    monkeypatch.setattr(slot, "memory_gb", lambda: (3.5, 99))
    with pytest.raises(SystemExit) as e:
        os.close(slot.claim("full", "甲区", 0))
    assert e.value.code == 75
    assert "空闲 3.5G（要 4G）" in capsys.readouterr().out
    monkeypatch.setattr(slot, "memory_gb", lambda: (4, 99))
    os.close(slot.claim("full", "甲区", 0))


def test_low_memory_until_the_limit_is_also_75_with_the_reason(slot, monkeypatch, capsys):
    monkeypatch.setattr(slot, "memory_gb", lambda: (0.5, 0.5))
    with pytest.raises(SystemExit) as e:
        slot.claim("quick", "甲区", 0)
    assert e.value.code == 75
    out = capsys.readouterr().out.splitlines()
    assert "内存不够" in out[-2]
    assert_gave_up(out[-1], 0)


def test_repeats_the_waiting_line_once_a_minute(slot, monkeypatch, capsys):
    now = [0.0]
    monkeypatch.setattr(slot.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(slot.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr(slot, "memory_gb", lambda: (0, 0))
    with pytest.raises(SystemExit):
        slot.claim("full", "甲区", 150)
    waited = re.findall(r"已等 (\d+) 秒", capsys.readouterr().out)
    assert waited == ["0", "60", "120", "150"]


def _raise(*_a):
    raise OSError("坏了")


@pytest.mark.parametrize("broken", ["目录建不了", "没有 LOCALAPPDATA", "锁文件打不开", "锁文件写不进", "读内存失败"])
def test_queue_errors_are_one_line_and_the_check_goes_on(slot, monkeypatch, capsys, tmp_path, broken):
    lowered = []
    monkeypatch.setattr(slot, "memory_gb", _raise if broken == "读内存失败" else lambda: (99, 99))
    monkeypatch.setattr(slot, "lower_priority", lambda: lowered.append(1))
    if broken == "目录建不了":
        (tmp_path / "slots").write_text("", encoding="utf-8")
    elif broken == "没有 LOCALAPPDATA":
        monkeypatch.delenv("WORKBENCH_CHECK_DIR")
        monkeypatch.delenv("LOCALAPPDATA")
    elif broken == "锁文件打不开":  # 也是 PermissionError，不能当成被别人锁着
        (tmp_path / "slots" / "full-0.lock").mkdir(parents=True)
    elif broken == "锁文件写不进":
        monkeypatch.setattr(slot.os, "write", _raise)
    monkeypatch.setenv("WORKBENCH_CHECK_SLOT", "")  # enter 会改它，测完还原
    slot.enter("full", str(tmp_path), 0)
    out = capsys.readouterr().out.splitlines()
    assert len(out) == 1 and out[0].startswith("排队出错，这次不排队"), out
    assert lowered == [1] and os.environ["WORKBENCH_CHECK_SLOT"] == "1"


def test_real_memory_reading_is_sane(slot):
    phys, commit = slot.memory_gb()
    assert 0 < phys < 4096 and 0 < commit < 4096


# --- 两个检查的命令行入口 ---


@pytest.fixture
def fake_repo(tmp_path):
    """假工作区：脚本是真的，里面没有要跑的东西。没拦住也不会把整套检查跑起来。"""
    root = tmp_path / "乙区"
    (root / "tools").mkdir(parents=True)
    for f in TOOLS.glob("check*.py"):
        shutil.copy(f, root / "tools")
    return root


@pytest.mark.parametrize("script, kind", [("check.py", "full"), ("check_quick.py", "quick")])
def test_both_checks_queue_at_the_command_line(start, env, fake_repo, script, kind):
    holders = [start(kind) for _ in range(2 if kind == "quick" else 1)]
    for h in holders:
        running(h)
    r = subprocess.run([*entry(script), "--wait", "0"], cwd=fake_repo, env=env, capture_output=True, encoding="utf-8")
    assert r.returncode == 75, r.stdout + r.stderr
    out = r.stdout.splitlines()
    assert "前面是 甲区" in out[-2]
    assert_gave_up(out[-1], 0)


@pytest.mark.parametrize("script", ["check.py", "check_quick.py"])
def test_broken_queue_does_not_stop_the_check(env, git_repo, fake_repo, script):
    (git_repo / "slots").write_text("", encoding="utf-8")  # 名额目录的位置被一个文件占了
    r = subprocess.run(entry(script), cwd=fake_repo, env=env, capture_output=True, encoding="utf-8")
    out = r.stdout.splitlines()
    assert out[0].startswith("排队出错，这次不排队"), r.stdout + r.stderr
    summary = next(line for line in out if line.startswith("结论："))
    assert r.returncode == (0 if summary.startswith("结论：通过") else 1), r.stdout
    assert "Traceback" not in r.stderr


@pytest.mark.parametrize("script", ["check.py", "check_quick.py"])
def test_each_script_spells_out_the_wait_option(script):
    """收工钩子读脚本文本，靠带引号的 --wait 认它会不会排队；挪进 check_slot.py 就认不出，75 会被当成没过。"""
    assert '"--wait"' in (TOOLS / script).read_text(encoding="utf-8")


def test_check_killed_mid_run_frees_the_slot_while_its_child_lives(start, env, fake_repo):
    """收工钩子到点直接强杀 check.py，来不及收尾，它起的测试还活着：下一份也要马上领到。"""
    (fake_repo / "tests").mkdir()
    (fake_repo / "tests" / "slow.test.mjs").write_text(
        "import fs from 'node:fs'; fs.writeFileSync('pid.tmp', `${process.pid} ${process.ppid}`); fs.renameSync('pid.tmp', 'pid.txt');\n"
        "await new Promise((r) => setTimeout(r, 60000));\n", encoding="utf-8")
    p = subprocess.Popen(entry("check.py"), cwd=fake_repo, env=env, stdout=subprocess.DEVNULL)
    pid_file = fake_repo / "pid.txt"
    try:
        while not pid_file.exists():
            assert p.poll() is None
            time.sleep(0.1)
        busy = start("full", "--wait", "0")
        assert f"乙区（PID {p.pid}，" in busy.communicate()[0]
        p.kill()  # Windows 上就是 TerminateProcess，finally 不会走
        p.wait()
        running(start("full", "--wait", "10"))
    finally:
        p.kill()
        pids = pid_file.read_text().split() if pid_file.exists() else []
        killed = [subprocess.run(["taskkill", "/F", "/PID", pid], capture_output=True).returncode for pid in pids]
    assert killed and killed[0] == 0  # 杀到了：上面领名额的时候它还活着（它的父进程这时可能已经自己退了）


@pytest.mark.parametrize("script", ["check.py", "check_quick.py"])
@pytest.mark.parametrize("args", [["--wiat", "5"], ["--wai", "5"], ["--wait"], ["--wait", "-1"], ["--wait", "abc"], ["5"]])
def test_unknown_arguments_are_an_error(env, fake_repo, script, args):
    r = subprocess.run([PY, f"tools/{script}", *args], cwd=fake_repo, env=env, capture_output=True, encoding="utf-8")
    assert r.returncode == 64, r.stdout + r.stderr  # 0/1/2/3/75 都有别的意思
    assert "结论" not in r.stdout


@pytest.fixture
def git_repo(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=T", "-c", "user.email=t@example.com",
                    "commit", "--allow-empty", "-m", "init"], check=True, capture_output=True)
    return tmp_path


def test_quick_prints_only_known_lines_after_the_first_result(env, git_repo):
    """收工钩子靠这几种行分清「没跑完」和「真没过」：排队的话只能在所有步骤结果之前。"""
    (git_repo / "tests").mkdir()
    for name in ("test_a.py", "test_b.py"):  # 没有测试文件就分不出前两份
        (git_repo / "tests" / name).touch()
    code = """import runpy, sys; sys.path.insert(0, sys.argv[1]); import check, check_slot
readings = [(0, 0), (99, 99)]
check_slot.memory_gb = lambda: readings.pop(0)  # 先等一次再领到
check.ROOT = sys.argv[2]
check._run_cmd = lambda cmd, root, env, timeout=None: (1, "报错第一行\\n报错第二行") if cmd[0] == "node" else (0, "")
script = sys.argv[1] + "/check_quick.py"
sys.argv = [script]
runpy.run_path(script, run_name="__main__")"""
    r = subprocess.run([PY, "-c", code, str(TOOLS), str(git_repo)], env=env, capture_output=True, encoding="utf-8")
    assert r.returncode == 1, r.stderr
    lines = r.stdout.replace("\n报错第一行\n报错第二行\n", "\n").splitlines()
    first = next(i for i, line in enumerate(lines) if line[0] in "✓✗")
    assert any(line.startswith("排队：") for line in lines[:first])
    assert [line for line in lines[first:] if not re.match("[✓✗] |结论：|跳过：", line)] == []
    assert len(lines[first:]) == 7  # 五步、结论、跳过


def test_quick_time_limit_starts_after_the_slot(monkeypatch, git_repo):
    monkeypatch.syspath_prepend(str(TOOLS))
    for name in ("check", "check_slot"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    import check
    import check_slot
    monkeypatch.setattr(sys, "argv", ["check_quick.py"])
    queued, real, limits = [0], time.monotonic, []
    monkeypatch.setattr(time, "monotonic", lambda: real() + queued[0])
    monkeypatch.setattr(check_slot, "enter", lambda *a: queued.__setitem__(0, 500))  # 排了 500 秒才轮到
    monkeypatch.setattr(check, "ROOT", str(git_repo))
    monkeypatch.setattr(check, "_run_cmd", lambda cmd, root, env, timeout=None: limits.append(timeout) or (0, ""))
    with pytest.raises(SystemExit) as e:
        runpy.run_path(str(TOOLS / "check_quick.py"), run_name="__main__")
    assert e.value.code == 0
    assert queued == [500] and limits and min(limits) > 200


def test_other_systems_import_and_skip_the_queue(env):
    code = ("import subprocess, sys, os; sys.modules['msvcrt'] = None; sys.path.insert(0, sys.argv[1]); os.name = 'posix'; "
            "import check_slot; check_slot.enter('full', '.', 0); print('没排队')")
    r = subprocess.run([PY, "-c", code, str(TOOLS)], env=env, capture_output=True, encoding="utf-8")
    assert r.stdout == "没排队\n", r.stderr
    assert not Path(env["WORKBENCH_CHECK_DIR"]).exists()
