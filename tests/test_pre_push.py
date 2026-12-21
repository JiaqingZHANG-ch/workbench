"""pre-push 钩子和 publish.sh 共用的检查：个人数据扫描（tools/scan_private.sh）和公开版过滤（tools/public_tree.sh）。

在 tmp 里建临时仓库 + 临时 bare 远端，只在临时仓库里设 core.hooksPath。
「个人信息」全是假字符串，不碰真的 data/publish-blocklist.txt。
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FAKE = "ZyxFakePerson"
LIST = "tools/publish-exclude.txt"
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _bash() -> str | None:
    # Windows 上 PATH 里的 bash 可能是 WSL；优先用 git 自带的那个
    prefix = Path(subprocess.check_output(["git", "--exec-path"], text=True).strip()).parents[2]
    for c in (prefix / "bin" / "bash.exe", prefix / "usr" / "bin" / "bash.exe"):
        if c.exists():
            return str(c)
    return shutil.which("bash")


BASH = _bash()
pytestmark = pytest.mark.skipif(not BASH, reason="要 bash")


def git(repo, *args, check=True):
    return subprocess.run(["git", *args], cwd=repo, env=ENV, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=check)


def write(repo: Path, rel: str, text: str):
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8", newline="\n")


def commit(repo, rel, text, *, force=False):
    write(repo, rel, text)
    git(repo, "add", *(["-f"] if force else []), rel)
    git(repo, "commit", "-q", "-m", f"add {rel}")


@pytest.fixture
def repo(tmp_path):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(tmp_path, "init", "-q", "-b", "main", str(work))
    for k, v in [("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                 ("core.autocrlf", "false"), ("core.hooksPath", "tools/hooks")]:
        git(work, "config", k, v)
    for rel in ("tools/publish.sh", "tools/public_tree.sh", "tools/scan_private.sh", "tools/hooks/pre-push"):
        if (ROOT / rel).exists():
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            (work / rel).write_bytes((ROOT / rel).read_bytes().replace(b"\r\n", b"\n"))
            os.chmod(work / rel, 0o755)
    write(work, ".gitignore", "data/\n")
    write(work, "data/publish-blocklist.txt", f"# 假名单\n\n{FAKE}\n")
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "init")
    git(work, "remote", "add", "origin", str(remote))
    git(work, "push", "-q", "origin", "main")
    return work


def push(repo):
    return git(repo, "push", "origin", "main", check=False)


def remote_head(repo):
    return git(repo, "ls-remote", "origin", "refs/heads/main").stdout.split()[0]


def test_hit_refused_and_not_echoed(repo):
    commit(repo, "notes.md", "第一行\n这里写了 zyxfakeperson 的名字\n")
    before = remote_head(repo)
    r = push(repo)
    out = r.stdout + r.stderr
    assert r.returncode != 0
    assert "notes.md:2" in out
    assert FAKE.lower() not in out.lower()  # 只报文件和行号，不回显原文
    assert remote_head(repo) == before


def test_clean_push_ok(repo):
    commit(repo, "notes.md", "nothing personal\n")
    r = push(repo)
    assert r.returncode == 0, r.stderr
    assert remote_head(repo) == git(repo, "rev-parse", "HEAD").stdout.strip()


def test_missing_blocklist_refused(repo):
    (repo / "data/publish-blocklist.txt").unlink()
    commit(repo, "notes.md", "nothing personal\n")
    assert push(repo).returncode != 0


def test_data_dir_refused(repo):
    commit(repo, "data/x.json", "{}\n", force=True)
    r = push(repo)
    assert r.returncode != 0
    assert "data/x.json" in r.stdout + r.stderr


def test_hit_in_middle_commit_refused(repo):
    # 后一个提交删掉了也不行：历史照样推上去
    commit(repo, "notes.md", f"{FAKE}\n")
    commit(repo, "notes.md", "fixed\n")
    assert push(repo).returncode != 0


def test_crlf_blocklist_still_matches(repo):
    (repo / "data/publish-blocklist.txt").write_bytes(f"# 假名单\r\n{FAKE}\r\n".encode())
    commit(repo, "notes.md", f"{FAKE}\n")
    assert push(repo).returncode != 0


def publish(repo):
    return subprocess.run([BASH, "tools/publish.sh", "测试"], cwd=repo, env=ENV, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def test_publish_refuses_hit(repo):
    commit(repo, LIST, f"{LIST}\n")
    commit(repo, "notes.md", f"{FAKE}\n")
    r = publish(repo)
    assert r.returncode == 1
    assert "notes.md:1" in r.stdout


def test_publish_refuses_data_and_missing_blocklist(repo):
    commit(repo, LIST, f"{LIST}\n")
    commit(repo, "data/x.json", "{}\n", force=True)
    r = publish(repo)
    assert r.returncode == 1 and "data/x.json" in r.stdout
    git(repo, "rm", "-q", "--cached", "data/x.json")
    git(repo, "commit", "-q", "-m", "rm")
    (repo / "data/publish-blocklist.txt").unlink()
    r = publish(repo)
    assert r.returncode == 1
    assert "缺个人信息名单" in r.stdout


def test_publish_pushes_clean_snapshot(repo):
    commit(repo, "notes.md", "nothing personal\n")
    commit(repo, "local/page.js", "只在本机用\n")
    commit(repo, LIST, f"{LIST}\nlocal/\n")
    r = publish(repo)
    assert r.returncode == 0, r.stdout + r.stderr
    assert files(repo, remote_head(repo)) == files(repo, "HEAD") - {LIST, "local/page.js"}
    assert git(repo, "show", f"{remote_head(repo)}:notes.md").stdout == "nothing personal\n"
    head = remote_head(repo)
    assert "已经是这一版" in publish(repo).stdout and remote_head(repo) == head


# ---- 公开版：按清单去掉只在本机用的文件 ----
def files(repo, rev):
    return set(git(repo, "-c", "core.quotePath=false", "ls-tree", "-r", "--name-only", rev).stdout.splitlines())


def public_tree(repo, *args):
    return subprocess.run([BASH, "tools/public_tree.sh", *args], cwd=repo, env=ENV, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


@pytest.fixture
def listed(repo):
    """有清单的仓库：目录、中文名、带通配符的名字、已经不在的路径各一条。没推过。"""
    for rel in ("local/a.py", "local/deep/b.py", "docs/本机.md", "x[1].txt", "x1.txt", "localx.py"):
        write(repo, rel, rel)
    write(repo, LIST, f"# 注释\r\n\r\n{LIST}\r\nlocal/\r\ndocs/本机.md\r\nx[1].txt\r\ngone.py\r\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "加只在本机用的文件")
    return repo


def test_public_tree_drops_listed_files_only(listed):
    write(listed, "staged.txt", "只在暂存区")
    git(listed, "add", "staged.txt")
    write(listed, "x1.txt", "工作区改了没提交")
    before = git(listed, "status", "--porcelain").stdout, git(listed, "ls-files", "-s").stdout
    r = public_tree(listed, "HEAD")
    assert r.returncode == 0, r.stderr
    gone = {LIST, "local/a.py", "local/deep/b.py", "docs/本机.md", "x[1].txt"}
    assert gone < files(listed, "HEAD")
    assert files(listed, r.stdout.strip()) == files(listed, "HEAD") - gone  # x1.txt、localx.py 名字像也不去掉
    assert git(listed, "show", f"{r.stdout.strip()}:x1.txt").stdout == "x1.txt"
    assert (git(listed, "status", "--porcelain").stdout, git(listed, "ls-files", "-s").stdout) == before


@pytest.mark.parametrize("text", [None, "# 只有注释\n"])
def test_no_list_no_tree_no_publish(listed, text):
    git(listed, "rm", "-q", LIST)
    if text:
        write(listed, LIST, text)
        git(listed, "add", LIST)
    git(listed, "commit", "-q", "-m", "清单没了")
    before = remote_head(listed)
    r = public_tree(listed, "HEAD")
    assert r.returncode == 1 and not r.stdout and "publish-exclude.txt" in r.stderr
    assert publish(listed).returncode == 1 and remote_head(listed) == before


def test_direct_push_of_unfiltered_tree_refused(listed):
    before = remote_head(listed)
    r = push(listed)
    out = r.stdout + r.stderr
    assert r.returncode != 0 and remote_head(listed) == before
    assert "local/a.py" in out and LIST in out and "localx.py" not in out


def test_unfiltered_commit_hidden_under_a_clean_one_refused(listed):
    # 后一个提交把它们删了也不行：历史照样推上去
    git(listed, "rm", "-rq", "--", "local", LIST)
    git(listed, "commit", "-q", "-m", "删掉")
    before = remote_head(listed)
    r = push(listed)
    assert r.returncode != 0 and LIST in r.stdout + r.stderr and remote_head(listed) == before


def test_publish_goes_through_the_hook_and_scans_the_filtered_tree(listed):
    # 去掉的文件里有名单上的词不挡推送（它不会出去）；留下的文件里有就挡
    commit(listed, "local/a.py", f"{FAKE}\n")
    r = publish(listed)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "local/a.py" not in files(listed, remote_head(listed))
    commit(listed, "localx.py", f"{FAKE}\n")
    r = publish(listed)
    assert r.returncode == 1 and "localx.py:1" in r.stdout


def test_leftover_quant_file_stops_publish(listed):
    commit(listed, "web/Quant-new.js", "忘了写进清单\n")  # 名字前缀不分大小写
    before = remote_head(listed)
    r = publish(listed)
    assert r.returncode == 1 and "web/Quant-new.js" in r.stdout and remote_head(listed) == before
