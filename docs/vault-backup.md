# 知识库每日本地备份

把整个知识库（Obsidian vault）每天备份到本机 C 盘，和放知识库的 U 盘是两块物理盘。只存本机，不上云。
和 `backup.py` 无关：那个只备份 `data/`，而且工作台开着才跑；这个由 Windows 计划任务触发，工作台死了也照跑。

## 备份什么、放哪里

目标目录：`~/备份/知识库/`（`vault_backup.DEST`，和 `backup.DEST` 同级）。知识库路径读 `data/config.json` 的 `vault_dir`，代码里不写死。

| 层 | 内容 | 频率 | 保留 |
|---|---|---|---|
| `文字/<日期>.zip` | `.md .json .canvas .base .html` | 每天 | 最近 14 份 + 最近 8 个周日的 |
| `全量/<日期>.zip` | 文字层 + PDF、图片等所有没被排除的文件 | 隔 7 天 | 最近 4 份 |

按「份数」留，不按日历：电脑关机几天再开机，不会把旧备份清掉。

不备：`.obsidian/workspace*.json`、`.obsidian/cache`、`.trash`、`.claude`、`node_modules`、`__pycache__`、`.venv`、音视频（mp4 mov avi mkv webm m4v wmv wav mp3 m4a flac aac ogg）、单个超过 100 MB 的文件。
超大文件只在日志里记「跳过 N 个、合计多大」。日志 `备份日志.log` 只有数量和大小，没有文件名。

知识库路径不存在（U 盘没插）：记一条「跳过」，退出码 0。

手动跑：`python -m workbench.vault_backup`（在项目目录里；也可以跟一个配置文件路径）。

## 每天自动跑

计划任务不检查程序路径，所以先 `cd` 到项目目录，再用绝对路径调用 `.venv` 里的 python（`<项目目录>` 换成工作台所在目录）：

```
schtasks /create /tn "知识库每日备份" /sc daily /st 21:00 /tr "cmd /c cd /d \"<项目目录>\" && \"<项目目录>\.venv\Scripts\python.exe\" -m workbench.vault_backup"
```

查看上次结果：`schtasks /query /tn "知识库每日备份" /v /fo list`；删除：`schtasks /delete /tn "知识库每日备份" /f`。
注意：项目目录和知识库都在 U 盘时，U 盘没插则 `cd` 就失败，Python 根本没启动，日志里不会有「跳过」那一行，只在计划任务的「上次结果」里看到非 0。

## 怎么恢复

1. 先看 `~/备份/知识库/备份日志.log` 和两个文件夹，选一份。要最新的文字改动选 `文字/` 里最新的；要图片、PDF 也回来选 `全量/` 里最新的。
2. 解压到一个**新的空文件夹**（别直接盖在现有知识库上）：
   ```
   powershell -Command "Expand-Archive -LiteralPath '<备份>\全量\2026-01-01.zip' -DestinationPath '<新文件夹>'"
   ```
   或在资源管理器里右键 zip →「全部解压缩」。
3. 对一下文件数，再把需要的文件拷回知识库。zip 里的路径就是知识库内的相对路径。
4. 只想找回某个文件：用 `全量/` 里的 zip 打开，拖出来即可；`.obsidian/workspace*.json` 和回收站不在备份里，Obsidian 会自己重新生成。

恢复是否可靠由 `tests/test_vault_backup.py::test_restore_matches_original` 覆盖：还原到临时目录，文件数和内容都与原库比对。
