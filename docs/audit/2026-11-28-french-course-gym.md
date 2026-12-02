# 2026-11-28 审查：法语 / 复习清单 / 学习路线 / 编码课 / AI 课 / 健身

范围：`french.py` `review.py` `route.py` `code_course.py` `lessons.py` `course_maps.py` `map_sync.py` `ai_graph.py` `i18n_content.py` `gym/*.py`，以及 `api.py` 里调它们的路由。只读，没改代码。
跑过：`pytest -q` 454 过、8 个 xfail（xfail 就是下面第 1 条）。另外用真实的库文件跑了解析器（纠错本 419 行、学习路线 158 步、7 份复习进度），都没有读漏的行。

---

## 必须修

### 1. 健身永远不会建议加重（gym/progress.py:27-30, 49）
**这是什么**：双重渐进的 D1 规则是“上次每组都做满上限就加重”。判断它的 `should_add_weight` 还是个空壳，固定返回 `False`（`TODO(human)`，测试里标了 `xfail(strict=True)` 等你自己写）。
**问题**：上次哑铃卧推 40 kg 做了 12/12/12（上限 12）→ 下次还是 40 kg，理由写“同重量，争取比上次多做 1 次”。所有器械动作都卡在原重量，只会因为 D5、A1 往下减，不会往上加。D4（一档超过 10% 先放宽次数）也跟着失效。
**最小修法**：`return bool(last_sets) and all(s.reps >= rep_high for s in last_sets)`，再把 tests/test_gym_progress.py 第 7 行的 `HELPER` xfail 去掉。
**不修会怎样**：渐进超负荷这个功能等于没有，计划越练越轻。

### 2. 减量周会被误触发：次数下限用错了，还算进很久没练的动作（gym/plan.py:24-30）
**这是什么**：D5 规则是“上周有 ≥3 个动作最近两次都有组没到次数下限 → 下周减量”。`_d5_count` 用的下限是动作类别的默认值 `REPS[e.kind][0]`（复合动作 8），而计划 split.json 里真正给的下限不一样。
**问题（实测过）**：
- 上斜哑铃推 [6,10]、引体 [6,10]、史密斯深蹲 [6,10] 两周都做 3×7：每组都在计划范围里，`next_load` 也说没问题；但 `_d5_count` 拿 8 比，算出 3 → `deload_next_week` 返回 True → 下周减量。反过来腿举 [10,15] 做 9 次是真没到下限，它却不算。
- 它遍历全部动作，`history(..., before=monday)` 没有时间范围。器械被占时换过两次的替代动作，两次都没做到下限，之后再也没练——这条记录会一直算进去。攒够 3 个，就变成“减量一周、正常一周、又减量”。
**最小修法**：只数上周（`monday-7` 到 `monday-1`、非减量）真练过的动作；下限优先用 split 里这个动作的 `reps[0]`，查不到再用类别默认值。和 `next_load` 的 D5 用同一个下限。
**不修会怎样**：大重量复合动作按计划做 6–7 次就会被当成失败，平白多出减量周。

### 3. 自重动作 0 kg，休息两周后反而建议挂 1 kg（gym/progress.py:23-24, 59-60）
**这是什么**：A1 规则是“超过两周没练，重量减 10%”，用 `_down(w*0.9, step)` 往下取整，但 `_down` 最小只到 `step`。
**问题（实测过）**：引体（自重，step 1 kg）上次 0 kg 附加、做了 4×8，隔 15 天 → `next_load` 返回 `weight=1.0`，理由写“休息超过两周，再减 10%”，实际是让你多挂 1 kg。同理，挂 1 kg 时触发 D5 也减不到 0。
**最小修法**：自重动作向下取整的最小值改成 0，比如 `_down(x, step, floor=0 if bodyweight else step)`；或者 A1 前加 `w > 0` 的判断。补一条测试：自重 0 kg、隔 15 天 → 还是 0。
**不修会怎样**：刚休息完、最该减量的时候反而加重。

---

## 应该修

### 4. 路线打勾：读不到或读坏就当空，再整份覆盖；写也不是原子的（route.py:30-35, 62-76）
**这是什么**：wf/iv 步的勾存在 `data/route-checks.json`。`toggle` 先 `_checks()`（读不了、JSON 坏了都返回 `{}`），加一条，再用 `write_text` 直接覆盖。
**问题**：
- 点勾那一刻文件被杀毒或同步软件占着 → `PermissionError` 被吞成 `{}` → 写回去只剩这一条，之前打的勾全没了。
- `write_text` 写到一半断电或进程被杀 → 留下半截 JSON → 下次点勾又按“坏文件 = 空”整份覆盖。
- `test_bad_checks_file_reads_as_empty` 现在测的就是这种“坏了就清空”。
**最小修法**：`toggle` 里读的时候不吞错误（坏 JSON 抛 ValueError，api 层转 503；OSError api 已经转 503 了），`status` 只读，可以照旧当空。写改用 `schedule_edit._write_atomic(checks_path(cfg), json.dumps(...), False)`。把上面那条测试改成“坏文件时 toggle 报错、原文件不动”。
**不修会怎样**：一次偶发的读失败，就把整条路线手动打的勾全部抹掉，而且没有备份。

### 5. 编码课进度也是“读不到就当空再写回”（code_course.py:24-29, 136-152）
**这是什么**：`progress()` 用 `_state()` 读 `data/code-course.json`，读不了或 JSON 坏了返回 `{}`，改完这一课用 `_write_atomic` 整份写回。
**问题**：`/api/code/py12/progress` 那一刻文件被占着，或者手改坏了 → `st = {}` → 写回去只有 py12。其它课的 passed、quiz、wrong 全丢：路线和编码课页都显示“没开始”，路线卡的“第一次猜错”反馈也没了。学习记录.md 里的 `<!-- code:… -->` 标记还在，所以重新过关也不会再记一次，记录和状态从此对不上。
**最小修法**：`_state(cfg, strict=False)`，`progress()` 里用 `strict=True`，读不了就抛 OSError/ValueError（`_code` 已经把 OSError 转成 503），不写。其它只读的地方照旧。
**不修会怎样**：编码课全部过关状态可能一次清零，`data/` 下面也没有 .bak。

---

## 可以改

### 6. 网页打勾的报错不对，有一份坏文件整个复习页就打不开（api.py:130-139, review.py:330-332, 354-372）
**问题**：
- Windows 上 `os.replace` 那一刻 Obsidian 或杀毒软件开着文件 → `PermissionError`。MCP 的 `check_review_item` 接住了，提示“稍后再试”；网页的 `/api/review/toggle` 没接，返回 500。
- 某份复习进度.md 被记事本存成 GBK → `UnicodeDecodeError` 是 `ValueError` 的子类，打勾时提示“路径不在课程目录下”；`GET /api/review` 里 `load_courses` 没人接，七门课一起 500。
**最小修法**：toggle 路由加 `except OSError: raise HTTPException(503, …)`，并在 `except ValueError` 前先接 `UnicodeDecodeError`。`load_courses` 里单个文件读不出来就跳过那一门。
**不修会怎样**：偶尔点勾只看到一个笼统的失败提示；一份坏文件让整个复习页空白。

### 7. 属性区解析器不去引号（lessons.py:54-62，code_course 也用它）
**问题**：在 Obsidian 属性面板里把标题改成 `Agent: 循环`，Obsidian 会存成 `title: "Agent: 循环"`，工作台就把引号一起显示出来。要是 `id` 被存成带引号（比如 `id: "py01"`），`fm["id"] != lid` → BadNote，整课打不开。现在库里还没有带引号的值，是潜在问题。
**最小修法**：`_front` 里 `v.strip()` 之后，去掉成对的首尾 `"` 或 `'`。
**不修会怎样**：在 Obsidian 里正常改一个属性，课页就会显示异常或打不开。

### 8. 死代码：AI 网状图和 map_sync.valid（ai_graph.py:17-54, 97-161；map_sync.py:17-24）
**问题**：全仓库搜过（src、web、tests）。`ai_graph.parse`、`ai_graph.load`、`CAN`、`RELATE`、`_cache` 只有 tests/test_ai_graph.py 在调，已经没有路由用（web/app.js:34 写着“网状图合进了学习页”）。lessons.py 只用到 `raw_lessons` 和 `_default_line`。`map_sync.valid` 一个调用方都没有。
**最小修法**：删掉 ai_graph.py 里这些函数和 test_ai_graph.py 对应的测试（大约 110 行），只留 `raw_lessons`、`_js_string`、`_default_line`、`GraphError`；删掉 `map_sync.valid`。web/i18n.js 和 i18n-en.js 里“网状图”那几条译文可以顺手清掉。
**不修会怎样**：不影响运行，只是以后改地图格式时会多维护一段没人用的解析器。

### 9. AI 课和编码课各写了一份“题目校验 + 记学习记录”（lessons.py:88-91, 158-183；code_course.py:58-62, 118-147）
**问题**：两边的选项数校验（3–4 个）、`_entry` 格式、往学习记录.md 追加加标记，几乎逐行重复。比如要允许 5 个选项、或者改学习记录的格式，只改一边的话，另一边的课就会报 BadNote，或者写出两种格式的记录。
**最小修法**：把题目校验和“标记不在就追加”抽成 lessons.py 里的两个小函数，code_course 直接调。
**不修会怎样**：现在没 bug，以后改格式容易漏一处。

---

## 没查的部分
- 查过、没问题的：复习清单打勾会核对行号和这一行的文字，文件被改过就返回 409，不会勾错行；BOM 和 CRLF 原样保留（有测试）。`add_items` 写之前会再比一次文件。`course_maps.v5_file` 防住了 `../`。`map_sync.write` 有锁、.bak 和原子写。法语那边是钩子单独写纠错本，工作台只读，没有两个写的人。几个接口实测 0.2–0.3 秒，没有真慢的地方。
- 没查：fr-log.cjs、fr-tutor-hook.cjs 钩子本身（只看了它写出来的格式）；`schedule.gym_days`、`vault_log.gym`、`practice` 模块；web/ 里的健身和法语页面只看了保存那一段；MCP 工具只看了 `check_review_item`。
- 有一处没细查：`lessons._note_path` 用 `rglob(f"{lid}.md")`，lid 来自 URL，可以带 `*`、`[`、`\` 这类通配符，但后面会校验属性区的 id 和 lid 一致，只会读到 .md 文件，我判断风险很低，没深挖。
- 没测多个进程同时写（网页 + MCP + Obsidian 在同一毫秒写同一份文件），map_sync 的注释里也写了只防单进程。
