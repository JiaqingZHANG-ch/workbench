# 2026-11-28 审查｜后端核心（api、日程、提醒、记录）

范围：`src/workbench/` 里的 api.py、config.py、events.py、log.py、vault_log.py、schedule.py、schedule_edit.py、dayflow.py、remind.py、gcal.py、layout.py、progress.py、twisto.py、practice.py，还有它们的测试。只读，没改代码。相关的 14 个测试文件跑过一遍：107 个全过。

一共 8 条：必须修 1、应该修 3、可以改 4。

---

## 必须修

### 1. 推后时把「收拾、准备睡觉」当成了睡觉时间（dayflow.py:57、64-65）

**这是什么**：`shift()` 推后今天剩下的事时，用 `sleep` 当最晚能排到哪儿。它取的是**第一行**标题里带「睡觉」的那一行。

**问题**：真实日程里每个周末都有 `21:05–21:30 收拾、准备睡觉`，后面才是 `21:30 睡觉`。于是 sleep 变成 21:05，不是 21:30。拿今天（11-28）的真日程在内存里试过：
- 说「看书晚 10 分钟」→ `shift(rows, "20:35", "看书 30 分钟", 10)` → 看书**直接被移出今天**（overflow = ["看书 30 分钟"]），其实挪到 20:45–21:15 完全放得下。
- 工作日的日程没有这一行，所以只在周末出错，测试里也没有这种行。

**最小修法**：取最后一行睡觉，一行改动：
```python
sleep = max((_m(r[0]) for r in rows if "睡觉" in r[2]), default=24 * 60)
```
在内存里试过，改完同一个例子得到 20:45–21:15，不再被删。再补一个带「收拾、准备睡觉」的测试。

**不修会怎样**：周末一说「晚了」，看书、练字这类必做的事会被悄悄挪出今天，用户得自己发现再加回来。

---

## 应该修

### 2. 日程其实已经改好了，却报「写不了」（schedule_edit.py:147-150；dayflow.py:114-121、163-165）

**这是什么**：`edit()` 先原子写 日程.json，再调 `_note()` 往「给日程助手的话.md」追加一行。`replan()` 先写日程，再写 undo.json。

**问题**：
- `edit()` 没有像 dayflow 的 `_save` 那样护住 `_note`。要是笔记那一步出错（Windows 上 `os.replace` 碰到被别的程序占着的文件会抛 PermissionError；笔记里有非 UTF-8 字节会抛 UnicodeDecodeError），这时日程已经写进去了，但 api.py:200 返回 503「日程文件暂时写不了」（MCP 那边在 mcp_server.py:322 也一样），也不推 `schedule` 事件、不记 change。用户以为没加上再点一次「加一件」→ **同一行加了两遍**（add 不查重）；挪时间就再点一次 → 409「日程刚被改过」，看不懂。
- `_save` 只吞 OSError，不吞 ValueError（UnicodeDecodeError 属于 ValueError），所以 replan 遇到同样的情况也会在日程改完之后报错。
- replan 写完日程后再用 `write_text` 写 undo.json（不是原子写）。这一步失败 → 报错，日程却已经改了，撤销也撤不了；写到一半断电 → undo.json 是坏的 JSON → `undo()` 抛 JSONDecodeError，mcp_server.py:364 只接 Conflict 和 OSError → `/api/replan/undo` 直接 500，要等下一次重排才恢复。

**最小修法**：
- `edit()` 里：`try: _note(p, line, today) except (OSError, ValueError): pass`，和 `_save` 一样。
- `_save` 的 except 改成 `(OSError, ValueError)`。
- undo.json 改用 `_write_atomic`，外面包 `try/except OSError: pass`（旧的 undo.json 留着也没关系：它的 after 对不上今天的行，`undo` 会自己报 Conflict）。
- `undo_replan` 再多接一个 `ValueError`。
- 补一个测试：把 `_note` 换成会抛 OSError 的假函数，确认 `edit()` 照样返回 note。

**不修会怎样**：很少遇到，可一旦遇到就会出现两行一样的日程，或者明明已经重排却显示失败、也没法撤销。

### 3. 健身课重新保存一次，Obsidian 的健身记录就多一节（api.py:611-614；vault_log.py:34-46）

**这是什么**：网页保存的是**整节课**。`store.save_session` 碰到同一天同一计划的旧记录会整节换掉，然后 api 把**全部组**交给 `vault_log.gym`，`vault_log.gym` 每次都在月度笔记末尾**追加**一节。

**问题**：存完一次，发现有个重量填错了，改了再存 → 数据库里是对的（换掉了），可 `2026-11` 那份笔记里会有两节 `## 2026-11-28 · …`，第一节是错的，组数也翻倍了。另一种情况：先在对话框里用 `log_gym` 记了 3 组（笔记写一节），回网页把整节存一次 → 笔记里这 3 组出现两次。`vault_log.gym` 的说明写的是「这一次新记的组」，api 传进去的却是整节。这条没有测试。

**最小修法**：在 api 里，`save_session` 换掉旧节的时候（数据库里原来就有这一节、这次又有变化），别再追加，改成在笔记里把同一天同一计划的那一节换掉：读笔记，找到 `## {day} · {名字}` 这一节一直到下一个 `## `，换成新内容，再用 `_write_atomic` 写回（和 `vault_log.resolve` 一样，写之前再读一遍对比）。再补一个「存两次只剩一节」的测试。

**不修会怎样**：每日整理记忆和人看笔记时，看到的训练量是重复的、还有错的；而笔记本来就是给 AI 和人看的副本。

### 4. 「推后」能把课挪走（dayflow.py:59-66；对比 schedule_edit.py:75-77）

**这是什么**：11-26 的硬规则是课的时间和老师的课表一模一样，不能挪。`apply()` 里有 `fixed()` 挡着，`shift()` 推后的那一行却不查。

**问题**：`shift([["08:00","10:00","TP1 Logiciels","class"], …], "08:00", "TP1 Logiciels", 15)` 得到 `08:15–10:15`，课被挪了，后面的自由时间也跟着被压。对话框里只要说一句「TP1 晚了一刻钟」，AI 就可能调 `replan_today(push_start="08:00", …)`，结果这样。

**最小修法**：`shift()` 里找到 `r = rows[i]` 之后加 `if r[3] == "class": raise ValueError("课的时间是老师定的，不能挪也不能删")`，再补一个测试。

**不修会怎样**：日程里课的时间和课表对不上，第二天清晨的排程也会照着这句改动去改。

---

## 可以改

### 5. 日程.json 里有一行时间格式不对，今天页就 500、提醒全停（schedule.py:44-53、81；remind.py:28）

**这是什么**：日程.json 是清晨的 AI 定时任务写的。`_from_schedule` 只查每行能不能取到 4 个字段，不查时间是不是 `HH:MM`。

**问题**：
- 有一行开始时间写成 `"9:00"` → `today_view` 用字符串比较，`"9:00" > "10:30"` 成立 → 10:30 时页面把 9:00 那件当成「下一件」。
- 写成 `null` → `r[0] > t` 抛 TypeError → `/api/today` 500。
- 写成 `"20h00"` → `remind.due` 里 `map(int, start.split(":"))` 抛错，整次 `tick` 都停掉 → **这一天所有提醒都不发**（错误只记一次日志）。

现在的真实数据是干净的（7 天里没有格式不对的行），所以排在「可以改」。

**最小修法**：在共用的入口 `_from_schedule` 里只留开始时间合格的行：`rows = [... for r in entry["rows"] if isinstance(r[0], str) and HM.fullmatch(r[0])]`（`HM` 用 schedule_edit 里那个）。今天页、一周、提醒、健身日这四处一起修好。

**不修会怎样**：清晨任务哪天写错一个字，当天主页和提醒就会一起出问题。

### 6. 「完成」连点两下可能记成两笔（log.py:34-43）

**这是什么**：`add()` 先 SELECT 看有没有记过，再在另一个事务里 INSERT。表上没有唯一约束。

**问题**：手机上连点两下「完成」，网页 plan.js:38 不锁按钮，两个 POST 在线程池里同时跑 → 两个都查到「没有」→ 插了两行。之后「坚持格子」（progress.streak 用 COUNT(*)）这天会多算一件，recent_log 也会出现两遍。取消时 `undo_done` 两行一起删，所以只是计数不对。

**最小修法**：把查和插放进同一个 `BEGIN IMMEDIATE` 事务里（或者 `with db:` 包住 SELECT+INSERT，再先执行一句 `db.execute("BEGIN IMMEDIATE")`）。

**不修会怎样**：偶尔多算一件，影响很小。

### 7. 写请求的保护没查 Host，DNS rebinding 能绕过去（api.py:45-54）

**这是什么**：中间件靠 `Sec-Fetch-Site` 加「Origin 和 Host 一致」来挡别的网页发来的写请求；读请求完全不查。

**问题**：恶意网页用 DNS rebinding 把自己的域名解析到 127.0.0.1，这时浏览器发的是 `Host: evil.com:8790`、`Origin: http://evil.com:8790`、`Sec-Fetch-Site: same-origin`，能通过检查 → 能读 `/api/memory/changes`、`/api/log`，也能 POST `/api/chat`、`/api/weekly/refresh` 花 API 的钱。新版 Chrome / Edge 访问本机地址会先弹权限框，挡掉一部分；Firefox 不会。前提是对方得知道端口 8790，所以可能性低。

**最小修法**：中间件开头对所有请求加一条：Host 去掉端口以后必须是 `localhost`、`127.0.0.1`、`[::1]`，或者以 `.ts.net` 结尾（手机走的是 Tailscale serve），否则返回 403。测试里 TestClient 的 Host 是 `testserver`，要一起放行。

**不修会怎样**：大概率什么事也没有；可一旦被利用，泄露的是个人档案和 AI 记忆。

### 8. 练习记录的读法和默认路径写了两份（api.py:352-367、424-425、464-467；practice.py:14-25）

**这是什么**：`PRACTICE_DEFAULT` 在 api.py 和 practice.py 里各定义了一次（值一样）；api 的 `_rec()` 和 `practice.exps()` 里的 `rec()` 是同一段读 practice.json / practice-peek.json 的代码；`CodeMiss` 和 `Miss` 是同一个类。

**问题**：以后改其中一份（比如练习场挪位置、记录文件改名），另一份不会跟着改。现在 test_code_course.py:113 只 monkeypatch 了 `api.PRACTICE_DEFAULT`，`practice.exps` 的默认参数在定义时就定下来了，所以测试能过全靠 api 把它显式传进去，很容易踩坑。

**最小修法**：api 里删掉自己的 `PRACTICE_DEFAULT`，用 `practice.PRACTICE_DEFAULT`；把 `practice.exps` 里的 `rec` 提成模块级的 `practice.record(cfg, name)`，api 的 `_rec` 改成调它；删掉 `CodeMiss`，用 `Miss`（把 `Miss` 挪到前面）。测试的 monkeypatch 跟着改。

**不修会怎样**：现在不出错，只是以后改的时候容易漏掉一份。

---

## 没查的部分

- 范围外的模块只顺着写数据的路线看了一眼，没有细查：review.toggle、route.toggle（`write_text` 不是原子写）、code_course.mirror、memory、french、i18n_content、judgment、weekly、chat、tutor、course_maps、gym/plan、gym/store。
- 清晨定时任务 `morning-replan` 本身不在代码里：它是 AI 用 Write/Edit 工具写 日程.json 的，一次要跑好几分钟。要是这期间用户在网页上改了日程，改动会被清晨任务那次写入盖掉（「给日程助手的话.md」里的那一行还在）。这个只能在任务的提示词里处理，代码挡不住。
- gcal.sync 现在实际上不会跑（config.json 里没配 `gcal_dir`），所以只读了，没去找边角情况（比如推后会生成 `24:00` 这种 Google 不认的结束时间）。
- twisto 过午夜的班次：代码里已经有 `shortcut:` 注释写明了，这里不重复。
- 没启动服务、没在浏览器里点，也没用多个进程真的同时写文件，并发问题都是看代码推出来的。
- web/ 前端只用来查调用方，没审。
