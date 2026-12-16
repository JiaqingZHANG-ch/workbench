// 英文界面文字：键和 i18n.js 的 EXACT / TEMPLATES 的中文一模一样，值是英文（用户 11-26：翻译按钮可选中文或 English）

export const EN = {
  // 12-01 审核：法语入口、自评按钮
  "法语": "French", "量化": "Quant", "这轮再来": "Again this round", 
  // 12-01 审核：主页手机清单、法语卡、单数
  "全部": "All", "后面没有要做的了": "Nothing left after this", "法语每日练习": "Daily French", "张卡片要练": "cards to do", "还没开口说法语": "No French spoken yet", "先填做了几次": "Enter the reps first", "今天说了 1 个法语词": "1 French word spoken today", "今天说了 1 个词": "1 word spoken today", 
  // 12-01 审核：训练页
  "示范是相近动作": "Demo: similar exercise", "公斤/只": "kg each", "先填重量（自重动作填 0）": "Enter a weight (0 for bodyweight)", "次数要在 0–100 之间": "Reps must be 0–100", "回到健身页": "Back to workouts", "撤销结束": "Undo finish", "没撤销成，再点一次": "Not undone, tap again", "比上次重了": "Heavier than last time", "公斤总量": "kg lifted", "今天练到：": "Worked today:", "还剩 1 组，确定结束？": "1 set left, finish anyway?", 
  // 导航和页面名
  '今天': 'Today', '本周计划': 'Weekly plan', '周计划': 'Week', '课程': 'Courses', '课程地图': 'Course map',
  '健身记录': 'Workouts', '开始训练': 'Start workout', 'AI 学习': 'Learn AI', '编码课': 'Coding course', '上课': 'Lesson',
  '主页': 'Home', '← 主页': '← Home', '工作台': 'Workbench', '这一页': 'This page', '功能': 'Menu', '工具': 'Tools', '详情': 'Details',
  // 弹窗和日程编辑
  '哪一天': 'Which day', '这一天的时间线': "The day's timeline", '类型': 'Type', '关闭': 'Close', '步骤': 'Steps', '当天': 'That day',
  '为什么这样排': 'Why this plan', '没改成，稍后再试': 'Not changed, try again later',
  '✓ 已完成 · 点这里撤销': '✓ Done · tap to undo', '做了什么、做到哪了（可不写）': 'What you did, where you got to (optional)',
  '备注': 'Note', '标记完成': 'Mark as done', '没做 → 挪到明天同一时间': 'Not done → tomorrow, same time',
  '改时间、改文字、删掉': 'Change time, edit text, delete', '开始': 'Start', '结束': 'End', '做什么': 'What',
  '保存': 'Save', '删掉这件': 'Delete', '做什么，比如：R Markdown 练习 TP2': 'What? e.g. R Markdown exercise TP2',
  '加进日程': 'Add to plan', '没加上': 'Not added', '加一件事': 'Add something', '还没排': 'Not planned yet',
  '· 已完成': '· done', '往下拖改结束时间': 'Drag down to change the end', '没挪成': 'Not moved', '已完成': 'Done',
  // 对话框
  '问 Claude': 'Ask Claude', '清空': 'Clear', '比如：TP1 做完了 / 把健身挪到明天': 'e.g. I finished TP1 / move the workout to tomorrow',
  '说点什么': 'Say something', '语音输入': 'Dictate', '发送': 'Send', '没记上：': 'Not saved:', '记了完成：': 'Logged as done:',
  '记了问题：': 'Question logged:', '没改成：': 'Not changed:', '改了日程：': 'Plan changed:', '没标上：': 'Not marked:',
  '问题标成已解决': 'Question marked as solved', '没打上勾：': 'Not checked:', '复习打勾：': 'Review checked:',
  '取消打勾：': 'Unchecked:', '记了健身：': 'Workout logged:', '重排了：': 'Replanned:', '没有要挪的': 'Nothing to move',
  '今天放不下：': 'No room today:', '没撤销成：': 'Not undone:', '撤销了刚才的重排': 'Undid the last replan',
  '连不上工作台，稍后再试': "Can't reach the workbench, try again later", '稍后再试': 'Try again later',
  '撤销好了。': 'Undone.', '撤销': 'Undo', '这周我注意到': 'This week I noticed', '好': 'OK', '不用': 'No thanks',
  '没记上，稍后再试': 'Not saved, try again later', '我记住了': 'Got it', '这条已经不在了': 'This one is gone',
  '不对': "No, that's wrong", '没删掉，稍后再试': 'Not deleted, try again later', '原来：': 'Before:', '知道了': 'Got it',
  '说说今天做了什么、哪里没懂，或者要挪哪件事。': "Tell me what you did today, what you didn't get, or what to move.",
  '想一下……': 'Thinking…', '没回上，稍后再试': 'No reply, try again later', '等太久了，稍后再试': 'Took too long, try again later',
  '麦克风被拦了。Claude 应用里的浏览器不让用麦克风，请在 Edge 里打开 http://127.0.0.1:8790 再试；已经在 Edge 里的话，点地址栏左边的图标，把「麦克风」改成「允许」，再刷新。':
    "The mic is blocked. The browser inside the Claude app doesn't allow the mic: open http://127.0.0.1:8790 in Edge. If you're already in Edge, click the icon left of the address bar, set \"Microphone\" to \"Allow\", then reload.",
  '这个浏览器不提供语音识别，请换 Edge 打开 http://127.0.0.1:8790。': "This browser doesn't do speech recognition, open http://127.0.0.1:8790 in Edge.",
  '语音识别要联网，现在连不上它的服务。Edge 最稳；Chrome 有时也连不上。': "Speech recognition needs internet and its service isn't responding. Edge is the most reliable; Chrome doesn't always work.",
  '没找到麦克风，看看耳机或麦克风有没有插好、Windows 设置里有没有关掉。': "No mic found: check it's plugged in and not turned off in Windows settings.",
  '没听到声音，再点一次话筒，靠近一点说。': "I didn't hear anything, tap the mic again and speak closer.",
  '这个浏览器不支持中文语音识别，请换 Edge。': "This browser can't recognize spoken Chinese, switch to Edge.",
  // 主页卡片和跳转
  '最长的一块': 'Longest block', '最长的空闲': 'Longest free time', '胸': 'Chest', '背': 'Back', '肩': 'Shoulders', '手臂': 'Arms', '腹': 'Abs', '腿': 'Legs', '最近 8 周': 'Last 8 weeks', '下一次': 'Next', '考试日期还没填': 'Exam dates not filled in yet', '先复习': 'Start with',
  '健身': 'Workout', '开始训练 →': 'Start workout →', '去 AI 学习 →': 'Go to Learn AI →', '去学习 →': 'Go learn →', '这周还要做': 'Still to do this week', '整条路线': 'Whole route', '刷题': 'Algorithms', '底层视频': 'Videos', '项目实战': 'Projects', '未勾': 'To do', '力竭': 'to failure', '每边 12 次': '12 / side', '理论': 'Theory', '第一次猜错多的课': 'Most first-guess misses', '知识网': 'Concept map', 'AI 学习路线': 'AI learning route', '后面的课还没写好': 'The next lessons are not written yet',
  '日程': 'Plan', '现在': 'Now', '今天的计划': "Today's plan", '本周计划 →': 'Weekly plan →',
  '今天还没排，早上的定时任务跑完就有': 'Not planned yet, it shows up after the morning task runs',
  '读不到今天的日程，稍后会自动再试': "Can't read today's plan, retrying automatically soon",
  '今天的都做完了': 'All done for today', '还剩': 'Left', '撤销完成：': 'Uncheck:', '标记完成：': 'Marked done:',
  '进行中 · 还剩': 'In progress · left', '后开始': 'until start', '没打勾': 'Not checked',
  '刚做完什么？记一笔，回车保存': 'Just finished something? Note it, Enter to save', '记一笔': 'Note',
  '今天做了什么': 'What I did today', '没弄懂': "Didn't get it", '完成': 'Done', '今天几点记的': 'Noted at',
  '还没记。点开记一笔': 'Nothing noted. Open to add one', 'Claude 记的': 'Noted by Claude',
  '今天还没记。上面点一件的圆圈打勾，或者在这里随手记一笔。': 'Nothing noted today. Tick the circle of a task above, or jot something here.',
  '← 返回列表': '← Back to list', '发生了什么': 'What happened', '为什么重要': 'Why it matters',
  '对学 AI 的人意味着什么': 'What it means for AI learners', '来源': 'Source', '拿来干嘛': "What it's for", '适合谁': "Who it's for",
  '为什么这周火': "Why it's hot this week", '怎么上手': 'How to get started', '在 GitHub 上看 →': 'View on GitHub →',
  '本周大事': "This week's news", 'GitHub AI 前十': 'Top 10 AI on GitHub',
  '读不到本周 AI 动态，稍后会自动再试': "Can't read the AI news, retrying automatically soon",
  '本周的还在整理，约 1 分钟。': "This week's are on the way, about 1 min.", '本周的没整理出来：': "This week's couldn't be prepared:",
  '没整理出来：': "Couldn't prepare:", '还没有': 'Nothing yet', '重新整理': 'Redo',
  '重新整理会再花一次 API 额度（几美分），确定吗？': 'Redoing costs a bit more API (a few cents), are you sure?',
  '最近 7 天': 'Last 7 days', '本周': 'This week', '这 7 天每天几件': 'Tasks per day over 7 days',
  '没整理出来，点开看原因': "Couldn't prepare, open to see why",
  // 同步状态
  '已断开': 'disconnected', '读取': 'Read', '读取失败': 'read failed', '实时': 'live', '已读取': 'Read',
  '读取中': 'reading…', '上次读取成功：': 'Last successful read:', '还没读到过': 'Never read',
  '课': 'Course', '习惯': 'Habit', '项目': 'Project', '可选': 'Optional', '生活': 'Life', '其他': 'Other',
  '读不到': "Can't read", '，稍后会自动再试': ', retrying automatically soon',
  '没保存成功，请稍后再试': 'Not saved, try again later',
  '保存没有回音，可能已经存上了。先刷新页面看看，再决定要不要重记': 'No response, it may already be saved. Reload the page to check before trying again',
  // 健身
  '胸大肌': 'Chest', '背部（背阔肌等）': 'Back (lats…)', '三角肌前束': 'Front delts', '三角肌中束': 'Side delts',
  '三角肌后束': 'Rear delts', '肱二头肌': 'Biceps', '肱肌': 'Brachialis', '前臂（肱桡肌）': 'Forearms', '肱三头肌': 'Triceps',
  '腹直肌': 'Abs', '腹斜肌': 'Obliques', '股四头肌': 'Quads', '腘绳肌（大腿后侧）': 'Hamstrings', '臀大肌': 'Glutes',
  '小腿（腓肠肌）': 'Calves', '背面': 'Back view', '正面': 'Front view',
  '动作单没读到，点「开始训练」看': 'Program not loaded, tap "Start workout"',
  '这天的动作单到时候再排（看前面几次练没练），点「开始训练」看当天的': 'This day\'s program is made when the day comes; tap "Start workout" to see that day\'s',
  '· 第一次先试出重量': '· 1st time: find the weight first', '热身：': 'Warm-up:', '怎么算做完': "It's done when",
  '健身数据': 'Workout data', '这周没有排健身': 'No workouts planned this week', '减量周': 'Deload week',
  '本周第': 'This week, session #', '个动作': 'exercises', '块主练肌肉': 'main muscles',
  '第一次做的动作：选一个能做到目标次数、还留 2 次力气的重量': 'New exercise: pick a weight that lets you hit the target reps with 2 reps left in the tank',
  '已好了，恢复': "It's healed, resume", '先不练：': 'On pause:', '（连续两次痛）': '(pain twice in a row)',
  '▶ 看示范': '▶ Watch demo', '主练': 'Main', '辅助': 'Secondary', '确定，店里没有': "Yes, the gym doesn't have it", '算了': 'Never mind',
  '之后会自动换成别的动作，这个动作不再排进来。': "It'll be swapped automatically and won't be scheduled again.",
  '组 ×': 'sets ×', '找重量': 'To test', '自重': 'Bodyweight', '店里没有': 'Not at the gym', '近似动作': 'Similar exercise',
  '已经练完了 · 补记一次': 'Already done · log it after', '记录这次训练 ·': 'Log this workout ·', '次数': 'Reps', '疼': 'Pain',
  '保存这次训练': 'Save workout', '先不记': 'Not now', '放弃': 'Discard', '继续填': 'Keep going',
  '重量（自重动作填 0）': 'Weight (0 for bodyweight)', '正在保存…': 'Saving…',
  '最近 4 周每肌群组数（连带 0.5 组）': 'Sets per muscle over 4 weeks (secondary = 0.5)', '近 4 周每肌群组数': 'Sets per muscle · 4 wks', '还没有记录': 'Nothing logged yet',
  '这不是医疗建议。哪里刺痛或关节痛就停，连续两次同一处痛请看医生或理疗师。': "This isn't medical advice. Stop if you feel sharp or joint pain; if the same spot hurts twice in a row, see a doctor or physio.",
  '今天的训练': "Today's workout", '组间休息': 'Rest between sets', '结束姿势': 'End position', '起始姿势': 'Start position',
  '休息': 'Rest', '+30 秒': '+30 s', '跳过休息': 'Skip rest', '下一组：': 'Next set:', '▶ 看视频': '▶ Watch video',
  '示范方式': 'Demo type', '视频': 'Video', '照片': 'Photo', '目标': 'Target', '· 第一次：先试出重量': '· 1st time: find the weight first',
  '公斤': 'kg', '次': 'reps', '做完了': 'Done', '这组有刺痛': 'Sharp pain this set', '这个动作做完了': 'Exercise done',
  '完成这一组': 'Finish set', '还没有记任何一组': 'No sets logged yet',
  '保存没有回音，可能已经存上了。先去「健身记录」看看，再决定要不要重存': 'No response, it may already be saved. Check "Workouts" first before trying again',
  '组做完': 'sets done', '动作进度': 'Progress', '今天的动作单': "Today's program",
  '全部做完 · 保存这次训练': 'All done · save workout', '提前结束 · 保存已做的组': 'Finish early · save completed sets',
  // AI 学习
  '流程图没画出来（可能没联网），先看文字版：': "The diagram didn't load (no internet?), here's the text version:",
  '← 回网状图': '← Back to graph', '工作台实战': 'Workbench in practice', 'AI 原理与编排': 'AI principles and orchestration', '· 已过关': '· passed',
  '去训练地图打怪 →': 'Go fight on the training map →', '你要做的判断': 'What you need to judge',
  '讲给十岁的你': 'Explained like you\'re 10', '流程图': 'Diagram', 'AI 替你做了什么': 'What AI does for you',
  'AI 常在哪跑偏': 'Where AI often goes wrong', '有空再看视频': 'Video, if you have time', '跟着做': 'Your turn', '跟着 Claude 搭工作台': 'Build the workbench with Claude', '搭建过程': 'Build process', '视频片段': 'Video clip',
  '没时间就跳过，上面的讲解已经够过关。': 'No time? Skip it, the explanation above is enough to pass.', '过关题': 'Quiz',
  '上一步': 'Previous step', '这一课的几块': 'Parts of this lesson',
  '· 再答一次': '· try again', '下一题': 'Next question', '看结果': 'See result', '对。': 'Right.', '不对。': 'Wrong.',
  '全对了。这课已经记进学习记录，这次不再记。': 'All right. This lesson is already in your log, not logged twice.',
  '在记……': 'Saving…', '没记上，等一下再试': 'Not saved, try again in a moment', '过关了，已记进学习记录。': 'Passed, saved to your log.',
  '第一次就全对。': 'All right on the first try.', '再点一次过关': 'Tap again to pass', '知识网状图 · 讲解 →': 'Concept graph · explanations →',
  '训练地图': 'Training map', '刷新': 'Refresh', '进度在别处更新了 ·': 'Progress updated elsewhere ·',
  '打开训练地图': 'Open training map', '网状图读不出来：': "Can't read the graph:", '学完能干嘛': "What it's for",
  'AI 学习网状图': 'AI learning graph', '◆ 里程碑 · 实线＝先学 · 点线＝学完还会用到': '◆ Milestone · solid = learn first · dotted = used again later',
  '点一个点，看它是什么、先学什么、学完能干嘛、和哪些连着。': "Tap a dot to see what it is, what comes first, what it's for and what it connects to.",
  '里程碑': 'Milestone', '已点亮': 'Unlocked', '这一组学完了': 'This group is done', '还没点亮': 'Not unlocked yet', '是什么': 'What it is',
  '学完能做什么': "What you'll be able to do", '先要学': 'Learn first', '从这里开始，不用先学别的': 'Start here, nothing needed before',
  '学完接着': 'Next', '这是终点': 'This is the end', '还会用到它的地方': "Where it's used again", '包含哪几课': 'Lessons inside',
  'AI 技能': 'AI skills', '原理编排': 'Principles', '已经会了': 'Already know', '还没有学完的一组': 'No group finished yet', '正在学': 'Learning', '再动手改一个现成的小文件：文件已经是这一课该有的样子，不用先做完上一课。': 'Then edit a small ready-made file: it’s already at the right stage for this lesson, no need to finish the previous one.', '选做：自己从零搭一个': 'Optional: build it yourself from scratch', '卡住了？讲给我听': 'Stuck? Explain it to me', '做对过': 'passed', '动手练习': 'Practice', '每个练习只改一两行：先照步骤改文件，保存，再点「检查我改对了没」。改乱了就点「恢复原样」重来。': 'Each exercise changes only a line or two: edit the file following the steps, save, then click “Check”. If you get lost, click “Reset”.', '练习场文件夹还是空的': 'The practice folder is still empty', '打开': 'Open', '检查我改对了没': 'Check', '正在检查…': 'Checking…', '检查没跑起来，稍后再试': 'The check could not run, try again later', '改对了，这一关过了': 'Correct, level passed', '看完整输出': 'Show full output', '报错说：': 'The error says:', '（没有单独的报错行，看下面完整输出）': '(no separate error line, see the full output)', '恢复原样': 'Reset', '再点一次，改过的会被换回原样': 'Click again: your edits will be undone', '已经换回原样，编辑器里重新打开一下文件': 'Reset done, reopen the file in your editor', '没恢复成，稍后再试': 'Could not reset, try again later', '这个练习对应的那一课 →': 'The lesson for this exercise →', '没打开：只有在电脑上能直接打开文件': 'Not opened: files can only be opened on the computer', '动手练习 →': 'Hands-on practice →', '器械被占？换一个动作': 'Machine taken? Swap the exercise', '换回原来的': 'back to the original', '第一次，先试重量': 'first time, try a weight', '没有同部位的替代动作': 'No substitute for this muscle', '拖动转一转，指到点上看名字': 'Drag to spin, hover a dot to see its name',
  // 主页表盘（11-28）
  '学完': 'Done', '学了一部分': 'Started', '还没开始': 'Not started', '次训练': 'workouts', '条规则要练': 'rules to review', '圆环': 'Rings', '新闻': 'News', 'GitHub 榜': 'GitHub top', '条新闻': 'stories', '必做': 'Must-dos',
  '读不到网状图，稍后会自动再试': "Can't read the graph, retrying automatically soon",
  '学习路线 · 下一步': 'Route · next step', '路线走完了': 'Route finished', '去上这一课 →': 'Do this lesson →', '去做这个项目 →': 'Do this project →',
  '下一课：': 'Next lesson:', '都学完了，可以回去复习': 'All done, you can go back and review', '去学这一课': 'Do this lesson',
  '回看第一课': 'Rewatch lesson 1', '先看这一课的讲解': 'Read the explanation first',
  // 课程
  '已考完': 'Exam done', '今天考试': 'Exam today', '还有': 'Still', '天': 'days', '复习进度': 'Review progress',
  '打开笔记 ↗': 'Open note ↗', '已写入笔记 ✓': 'Written to note ✓', '刚才那一勾没存上，请再勾一次': "That check wasn't saved, check it again",
  '没保存成功，已撤回这一勾': 'Not saved, check undone', '没保存成功，已按文件里的内容恢复': 'Not saved, restored from the file',
  '文件刚被改过': 'The file just changed', '文件刚被改过，已按最新内容刷新。': 'The file just changed, reloaded the latest version.',
  '收起': 'Collapse', '在学的课': 'Current courses', '门课': 'courses', '章': 'chapters', '复习清单': 'Review checklist',
  '还没有复习清单': 'No review checklist yet', '关': 'levels', '学习地图': 'Learning map', '最近的考试': 'Upcoming exams',
  '天后': 'days', '考试日期还没填，填进复习清单就会倒计时': 'Exam date not set; add it to the review checklist for a countdown',
  '没写权重': 'No weight', '今天考': 'Exam today', '复习': 'Review', '学习地图待课件': 'Map coming soon',
  '清单全部做完': 'Checklist done', '项目没有复习清单，也不做学习地图': 'Projects have no checklist or map',
  '进学习地图 →': 'Open the map →', '学习地图：': 'Map:', '没读到 课程权重.md，先按有清单的课列出来': "课程权重.md not found, listing courses that have a checklist",
  '这门还没有复习清单': "This course doesn't have a review checklist yet", '考试日期还没填，填好后这里会倒计时': 'Exam date not set; the countdown will show here once it is',
  '进入': 'Enter', '还没弄懂的问题': 'Questions not understood yet',
  '在知识库里问 AI 时，没弄懂的会记到这里。': "What you didn't get when talking to the AI is noted here.", '弄懂了': 'Got it',
  // 法语纠错复习
  '法语纠错复习': 'My mistakes to review', '法语错题': 'My mistakes', '最近一次': 'Latest', '第 1、3、7 天': 'D+1 · D+3 · D+7',
  '纠错本里还没有': 'Nothing in the notebook yet', '读不到纠错本，稍后会自动再试': "Can't read the notebook, retrying automatically soon",
  '先自己改一遍，再点开看答案，看完点「复习过了」': 'Fix it in your head first, tap to see the answer, then "Reviewed"',
  '这几天没有要复习的，先看看今天的。先自己改一遍，再点开看答案，看完点「复习过了」': 'Nothing to review these days, here are today\'s. Fix it in your head first, tap to see the answer, then "Reviewed"',
  '复习过了': 'Reviewed', '已复习': 'Reviewed', '没记上，再点一次': 'Not saved, tap again',
  // 本周计划
  '本周完成': 'Done this week', '件做完': 'done', '这周的都做完了': 'All done this week', '时间花在哪': 'Where the time goes',
  '小时排了事': 'h planned', '件': 'tasks', '条': 'notes', '句': 'mistakes', '调整布局': 'Rearrange', '好了': 'Done', '恢复默认': 'Default', '小卡': 'Small', '中卡': 'Medium', '整行': 'Full', '藏起来': 'Hide', '显示': 'Show', '往前挪': 'Move up', '往后挪': 'Move down', '拖动换位置': 'Drag to move', '没存上，稍后再试': 'Not saved, try again later', '拖动或用箭头换位置，选大小，不用的可以藏起来': "Drag or use the arrows, pick a size, hide what you don't need", '组': 'sets', '每天排了多少': 'Planned time per day', '本周概览': 'Week overview', '+ 加一件': '+ Add', '按天': 'Day',
  '拖动挪时间 · 拖底边改长短 · 双击空白加一件': 'Drag to move · drag the bottom to resize · double-click empty space to add',
  // 11-26：按规则复习、整段话窗口、进步页
  "今天要练的规则": "Due today", "条规则": "rules", "说 « on révise » 就开始复习": "Say « on révise » to start", "今天没有要练的规则": "Nothing due today", "看进步 →": "See my progress →", "错在哪": "Your mistakes", "年轻法国人会这么说": "A young French person would say", "这段复习完了": "Message reviewed", "已看完": "Reviewed", "以前的单句": "Older mistakes", "先自己想怎么改，再点开看答案": "Think of the fix first, then tap to see the answer", "这几天没有要重看的，先看看今天的。先自己想怎么改，再点开看答案": "Nothing to reread lately, here are today's. Think of the fix first, then tap to see the answer", "现在没有要重看的": "Nothing to reread right now", "昨天": "Yesterday", "法语进步": "My French progress", "错误率": "Error rate", "个错 / 100 词": "mistakes / 100 words", "和前 7 天一样": "Same as the 7 days before", "还没有字数，从今天开始记": "No word count yet, it starts today", "每天每 100 词错几个": "Mistakes per 100 words, by day", "最近 30 天": "Last 30 days", "没有柱子的日子：那天还没记字数或者没说法语": "No bar: no word count that day, or no French", "规则": "Rule", "总次数": "Total", "最近 4 周": "Last 4 weeks", "状态": "Status", "下次复习": "Next review", "还没有学会的规则，继续练": "No rule mastered yet, keep going", "读不到法语数据，稍后会自动再试": "Can't read your French data, retrying soon", "点开一条看你说错的句子": "Tap a rule to see your sentences", "全部规则": "All rules", "近 4 周": "4 weeks", "课的时间是老师定的，不能挪": "Class time is set by the teacher: it can't be moved", "课的时间是老师定的，不能挪也不能删": "Class time is set by the teacher: it can't be moved or deleted",
  // 学习页（11-28）
  '学习': 'Learn', '小时': 'h', '分': 'min', '分钟': 'min', '级': 'levels', '先猜输出再看讲解': 'Guess, then check why', '没有视频就跳过': 'No video: skip ahead', '视频片段': 'Video clip', '讲给十岁的你 + 流程图': 'Explained simply + diagram', '练习场里做': 'In the playground', '这周没有安排': 'Nothing planned this week', '← 学习': '← Learn', '可选：动手练': 'Optional: hands-on practice', '做不做都不影响过关，做对了算进编码能力': "Doing it or not doesn't affect passing; correct runs count toward coding skills", '编码': 'Coding', '原理': 'Theory', '面试': 'Interview', '看视频': 'Watch the video', '先猜后看': 'Guess, then check', '做实验': 'Do the labs', '读讲解': 'Read the explanation', '还没写好': 'Not written yet', '全部课': 'All lessons', '不在 8 周路线里的课也从这里进': 'Lessons outside the 8-week path are here too', '读不到课程目录，稍后会自动再试': "Can't read the lesson list, retrying automatically soon", '读不到学习路线，稍后会自动再试': "Can't read the learning path, retrying automatically soon", '下一步': 'Next step', '剩下的课还没写好': "The next lessons aren't written yet", '还没写好的：': 'Not written yet:', '8 周走完了': 'All 8 weeks done', '开始 →': 'Start →', '做完了 ✓': 'Done ✓', '这周': 'This week', '这周要做的': 'To do this week', '8 周': '8 weeks', '到': 'until', '下周': 'Next week', '编码能力': 'Coding skills', '看编码课全部各级': 'See all coding levels', 'Wayfinder 这周要长出的': 'What Wayfinder gains this week', '这周没有 Wayfinder 的步': 'No Wayfinder step this week', '没打上勾，稍后再试': 'Not checked, try again later', '面试题型': 'Interview question', '工作台这周要做的': "This week's workbench work", '这周没有项目的步': 'No project step this week', '这一步的实验还没写好，写好了会自动出现在学习页。': "This step's exercise isn't written yet; it will show up in Learn by itself.", '点「打开」在电脑上改文件，保存后点「检查」。检查用的是假模型，不联网、不花钱；没过的话 AI 老师会一步步带你改。做对了，学习页上这一步自动打勾。': "Click Open to edit the file on your computer, save, then Check. The check uses a fake model: no network, nothing to pay. If it fails, the AI tutor guides you step by step. Once it passes, the step is ticked in Learn.", '这一步做完了，学习页上已经打勾。': 'Step done, it is ticked in Learn.',
  // 编码课路线页（11-28 体检）
  '往下走 ↓': 'Keep going ↓',
  '三段路线': 'Three stages', '这个项目': 'This project', '动手做': 'Your turn', '该重写的实验': 'Labs to redo',
  'Python 编码路线': 'Python path', '级学完': 'levels done', '课过关': 'lessons passed', '接着学': 'Keep going',
  '股市项目线': 'Stock project', 'AI 岗位线': 'AI jobs', '没开始': 'Not started', '先猜后看过了': 'Quiz done', '过关': 'Passed',
  '前五级练的是股市项目里真用到的代码，接着是实习笔试题型，最后按 AI 岗位往上爬。一级学完再开下一级。':
    'The first five levels are real code from the stock project; then internship test exercises, then up towards AI jobs. Finish one level to open the next.',

  // 11-29 健身能改计划、法语「复习了」
  "还是想练？选一天，就今天练": "Still want to train? Pick a day, it’ll be today", "调整": "Adjust", "换一个动作": "Swap exercise", "没有同部位的替代": "No other exercise for this muscle", "不跳过了": "Don’t skip", "放回今天的计划": "Put it back in today’s plan", "这次跳过": "Skip this time", "计划不变，只是这次不做": "Plan stays the same, just not today", "加一组": "One more set", "少一组": "One set fewer", "至少 1 组": "At least 1 set", "确定？再点一次": "Sure? Tap again", "记下了：下次起换成别的动作": "Noted: another exercise will be planned instead", "原计划": "Planned", "换回原来的": "Back to the planned one", "没练过：先用轻一点的重量试": "Never done: start lighter", "只改这一次，计划本身不变；记录里会写「计划 → 实际」": "Just this once, the plan stays; the log will note “planned → done”", "今天练哪一天": "Which day to train today", "已经记了组：先保存这次，再换别的一天": "Sets already logged: save first, then switch day", "只改今天；下次接着从你练的这天往后轮": "Today only; the rotation continues from the day you do", "不限时间": "No time limit", "今天有多少时间": "How much time today", "换一天练": "Switch day", "时间不够": "Short on time", "时间不够，这次不做": "Short on time, skipped", "撤销上一组": "Undo last set", "−15 秒": "−15 s", "+15 秒": "+15 s", "哑铃": "Dumbbells", "龙门架": "Cable", "史密斯架": "Smith machine", "哪一项这次没做，次数空着就行；换了动作在名字旁边选": "Skipped an exercise? Leave its reps empty; swapped one, pick it next to the name", "照计划": "As planned", "法语复习": "French review", "先看中文，自己想法语怎么说，再点开看": "Read the Chinese, think how to say it in French, then open", "今天的都复习完了": "All reviewed for today", "复习了": "Reviewed", "已复习": "Reviewed ✓", "我用中文说的": "What I said in Chinese", "想好了，看法语怎么说": "Ready, show the French",
  // 11-29 健身两页重做
  '本周加练': 'Extra session', '项': 'blocks', '块肌肉': 'muscles', '已经练完了？补记一次': 'Already done? Log it afterwards', '今天要练': "Today's plan",
  '热身': 'Warm-up', '看示范': 'Watch the demo', '本周练完了': 'Week done', '还想练？': 'Want more?', '选一天，就今天练': 'pick a day, do it today',
  '每块肌肉每周几组': 'Sets per muscle per week', '近 4 周平均': '4-week average', '要补练': 'to pick up again',
  '每肌群组数': 'Sets/muscle', '补记': 'Log after', // 11-29 night: gym page one-screen
  '状态好': 'Felt good', '一般': 'OK', '累': 'Tired', '用力程度': 'Effort', '一句话，可不填': 'A note, optional', '上次练得怎么样': 'How did the session go', '没记上，请稍后再试': 'Not saved, try again later', '状态差 → 每项少一组': 'Not recovered → one set less each', '上次练完说累，今天每项少做一组，重量不加': 'Tired after last session: one set less per exercise today, no weight increase', // 12-12 post-workout feedback
  '调整这个动作': 'Adjust this exercise', '第一次：先试出重量': 'First time: find the weight first', '原计划：': 'Planned:', '← 调整': '← Adjust',
  '现在 1 组': '1 set now', '记录这次训练': 'Log this session', '已做的 1 组照样记': 'The set done stays logged',
  // 11-29 减脂目标
  '起点体重要比目标中间值重': 'The starting weight must be above the middle of the target', '不能记以后的体重': 'Cannot log a weight for a future date', '睡得少：重量不加': 'Short on sleep: no weight increase', '还没设目标，不知道一瓶多少毫升': 'No goal yet, so the bottle size is unknown', '在计划线上': 'On track', '比计划快': 'Ahead of plan', '比计划慢': 'Behind plan', '数据还不够': 'Not enough data yet', '已减': 'Lost', '多了': 'Gained', '男': 'Male', '女': 'Female', '性别': 'Sex', '起点体重': 'Starting weight', '起点日期': 'Start date', '目标下限': 'Target low', '目标上限': 'Target high', '期限': 'Deadline', '身高': 'Height', '年龄': 'Age', '岁': 'yrs', '一瓶水': 'One bottle', '保存目标': 'Save goal', '目标下限不能比上限大': 'The low target cannot be above the high one', '期限要在起点之后': 'The deadline must be after the start', '目标存好了': 'Goal saved', '计划': 'Plan', '称重': 'Weigh-in', '再称一次就能连成线': 'One more weigh-in and the line appears', '还没称过体重：称一次，点就落在计划线旁边': 'No weigh-in yet: weigh yourself once and the dot lands next to the plan line', '该称体重了': 'Time to weigh in', '记体重': 'Log weight', '记下': 'Log', '记下了': 'Logged', '体重 kg': 'Weight in kg', '称的日期': 'Weigh-in date', '设个减脂目标': 'Set a fat-loss goal', '填好起点和目标，之后每周称一次体重，点会画在计划线上。下面是你给过的数字，点保存才记下。': 'Fill in the start and the goal, then weigh in once a week: each dot goes on the plan line. These are the numbers you gave; nothing is saved until you tap Save.', '改目标': 'Edit goal', '体重：还没称过': 'Weight: no weigh-in yet', '还没称': 'No weigh-in', '训练': 'Workout', '活动': 'Activity', '睡眠': 'Sleep', '喝水': 'Water', '休息日': 'Rest day', '练完了': 'Done', '今天要练': 'Due today', '还没有数据': 'No data', '今天离目标又近了一步': 'One step closer to the goal today', '还没有 Apple Watch 数据': 'No Apple Watch data yet', '+1 瓶': '+1 bottle', '热量': 'Calories', '蛋白质': 'Protein', '按一周练三次估每天消耗（估算）': 'Daily burn estimated from 3 workouts a week (estimate)', '今天练，多喝 500 ml': 'Workout today: 500 ml more water', '喝了一瓶水': 'Drank a bottle', '没记上': 'Not saved',
  "满了": "Closed", "四个环": "The 4 rings", "个环满了": "rings closed", "日程里排了健身的日子，练完一次就满；没排就是休息日，直接算满": "Gym day in the schedule: one workout closes it. Nothing planned = rest day, closed by default", "Apple Watch 记的活动消耗，目标跟手表上的活动目标走": "Active calories from the Apple Watch; the goal follows the watch's move goal", "昨晚睡了多久，从 Apple Watch 读": "Last night's sleep, read from the Apple Watch", "点「+1 瓶」记一瓶；练的日子多喝 500 ml": "Tap \"+1 bottle\" to log one; 500 ml more on gym days", "今天的四个环": "Today's 4 rings", "吃多少、喝多少": "Eat and drink", "动作单": "Exercises", "还想练就在下面选一天": "Want more? Pick a day below", "+ 称重": "+ Weigh-in", "历次称重": "All weigh-ins", "还没称过体重": "No weigh-in yet", "体重目标": "Weight goal", "设目标": "Set goal", "先定个目标": "Set a goal first", "定了目标，这里每天有四个环（训练、活动、睡眠、喝水）和热量、蛋白质目标；每周称一次体重，画在计划线上。": "With a goal you get your 4 daily rings (workout, activity, sleep, water) and calorie and protein targets here; weigh in once a week and it lands on the plan line.", "读不到健身数据，稍后会自动再试": "Can't read workout data, retrying automatically soon", "读不到体重和今天的环，稍后会自动再试": "Can't read weight and rings, retrying automatically soon", // 11-29 健身页第二版
  '换一天': "Other day", '选一天': "Pick a day", '选一天练': "Pick a day to train", '称第 2 次后出曲线': "Curve from the 2nd weigh-in", '上次称重': "Last weigh-in", '离目标还差': "Still to lose", '本周练了几次': "Sessions this week", '胸 + 腹': "Chest + abs", '少胸 + 肩 + 三头': "Light chest + shoulders + triceps", '背 + 二头': "Back + biceps", '肩 + 三头 + 腹': "Shoulders + triceps + abs", '上肢泵感日': "Upper body pump", '背 + 二头 + 肩强化': "Back + biceps + shoulders", '推（胸 + 三头）': "Push (chest + triceps)", '拉（背 + 二头）': "Pull (back + biceps)", '手臂 + 核心': "Arms + core", // 11-29 审查 & 12-04 背肩手臂专项 & 通用模板
  // 11-30 审查
  '每周组数': 'Volume', '地图': 'Maps', '考试': 'Exam', '另有 1 个项目': 'plus 1 project', '训练地图练习': 'Training map exercises',
  '读不到这一页，稍后会自动再试': "Can't read this page, retrying automatically soon",
  '按 Apple Watch 近 7 天活动估每天消耗': 'Daily burn estimated from Apple Watch activity over the last 7 days',
  '每题自己写一个小函数（fonction）：照步骤写，保存，再点「检查我改对了没」。卡住了就点「卡住了」，一次多给一层帮助。': "For each exercise, write a small function: follow the steps, save, then click Check. Stuck? Click « I'm stuck » for one more hint each time.",
  // 11-30 健身页画廊液态玻璃
  '体重': 'Weight', '肌肉': 'Muscles', '还差': 'still', '计划起点': 'Plan start', '到目标了': 'Goal reached', '该补了': 'to pick up again',
  '胸肌': 'Chest', '二头肌': 'Biceps', '三头肌': 'Triceps', '腘绳肌': 'Hamstrings', '臀肌': 'Glutes', '小腿': 'Calves', '腹肌': 'Abs', '前臂': 'Forearms',
  '肩前束': 'Front delts', '肩中束': 'Side delts', '肩后束': 'Rear delts', '有 1 组填了还没保存，确定放弃？': '1 set filled but not saved, discard it?',
  '每周几组': 'sets per week', '近 4 周没练到': 'Not trained in the last 4 weeks', '恢复练这块': 'Resume this muscle', '还没练': 'Planned',
  '下一次训练': 'Next session', '明天': 'Tomorrow', '开练': 'Start', '还没设目标': 'No goal yet', '稍后会自动再试': 'Will retry automatically soon',
  // 11-30 健身页 D2
  "身体": "Body", "颜色 = 近 4 周每周几组": "Colour = sets per week (4-week avg.)", "昨晚": "Last night", "下次练": "next", "黑线 = 下次要练": "Black outline = next workout", "少": "Few", "组/周": "sets/wk", "近 7 晚": "Last 7 nights", "近 7 天": "Last 7 days", "平均": "average", "今": "today", "步数": "Steps", "该称了": "Weigh in", "上次": "Last", "没数据": "No data", "撤销一瓶": "Undo one bottle", "撤销了一瓶": "One bottle undone", "点「+」记一瓶；练的日子多喝 500 ml": "Tap “+” to log a bottle; 500 ml more on training days", "从 Apple Watch 读；手表没戴的那晚是空的，不算进平均": "Read from Apple Watch; a night without the watch stays empty and is not averaged", "从 iPhone / Apple Watch 读": "Read from iPhone / Apple Watch", "定了目标，这里每天有活动、喝水、睡眠三格和热量目标": "Set a goal to get activity, water, sleep and a calorie target here every day", "读不到今天的活动、喝水、睡眠，稍后会自动再试": "Can’t read activity, water and sleep, retrying soon", "读不到体重，稍后会自动再试": "Can’t read weight, retrying soon", "练完了才想起来记：一次填完": "Log a finished workout in one go",
  // 12-01 法语页
  "练完了": "Finished", "第一遍：1 句有错": "First try: 1 wrong sentence", "第二遍还有 1 处": "Second try: 1 mistake left", "改法记进纠错本了 · 1 条": "1 correction saved to the notebook", "/ 5 天": "/ 5 days", "7 天里练 5 天就满，漏一天不清零": "5 days out of 7 fills it; a missed day resets nothing", "练满 5 天，这几颗会连成一条": "Reach 5 days and these dots join into one line", "这周满了，多练的都是赚的": "Week complete, the rest is bonus", "今天这颗分两半：左半是开口卡片，右半是今日一说": "Today's dot has two halves: cards on the left, daily talk on the right", "开口卡片": "Speaking cards", "今日一说": "Daily talk", "进步": "Progress", "看中文说法语，或者把你自己说错的句子说对": "Say it in French, or fix your own wrong sentences", "今天做完了": "Done for today", "中 → 法": "Chinese → French", "说出来": "out loud", "新": "new", "再来一次": "once more", "把这句改对": "Fix this sentence", "翻面": "Flip", "空格": "Space", "又错了": "Missed", "差一点": "Almost", "会了": "Got it", "明天会有到期的和新挑的句子": "Tomorrow: due cards and new sentences", "今天没有要练的卡": "No cards today", "明天再来": "See you tomorrow", "累了只做卡片也算今天练过": "Tired? Cards alone count for today", "开始练": "Start", "就在这页说，AI 老师听着": "Speak here, the AI teacher listens", "再说一次": "Once more", "开始说": "Speak", "说 1 分钟": "Talk for 1 minute", "AI 只告诉你哪句错，你再说一遍，最后才看改法": "The AI only flags wrong sentences; you say it again, then see the fix", "本周重点": "This week's focus", "还没有纠错记录": "No corrections yet", "每 100 词错几个": "Mistakes per 100 words", "越低越好": "lower is better", "最近 6 周": "Last 6 weeks", "第一次就说对": "Right first time", "卡片回来时算": "counted when cards come back", "卡片过几天回来，才知道第一次说对了几张": "Cards come back in a few days; then you'll see how many were right first time", "拿下的规则": "Rules mastered", "复习到 30 天档、两周没再犯才算拿下": "Mastered: at the 30-day step and no slip for two weeks", "法语页": "French page", "回到法语页（Esc）": "Back (Esc)", "先出声说一遍，再翻面": "Say it out loud first, then flip", "划线这句是你以前说错的，说出对的": "The underlined sentence is one of your past mistakes: say it right", "录下我说的": "Record me", "重录": "Re-record", "停": "Stop", "听我的": "Play mine", "听标准读音": "Listen", "这台电脑没装法语语音，会用默认声音读": "No French voice on this computer; the default voice will read", "换一句": "Swap sentence", "收下": "Keep", "已收下": "Kept", "没收下，再点": "Not kept, retry", "下一句 →": "Next →", "听": "Listen", "张做完了": "cards done", "接着今日一说": "Next: daily talk", "回到法语页": "Back to the page", "今天那颗的左半边已经亮了。再说 1 分钟，右半边也亮。": "Today's left half is lit. Talk for a minute to light the right one.", "没拿到话筒：在浏览器地址栏左边允许使用麦克风": "No microphone: allow it left of the address bar", "第一遍说": "First try", "再说一遍": "Say it again", "看改法": "See the fix", "点一下开始，说完再点一下。说 1 分钟左右就行。": "Tap to start, tap again when you're done. About a minute is enough.", "这个浏览器不能听写，在右边打字也行。": "This browser can't dictate; you can type on the right.", "你说的": "What you said", "交给 AI 老师": "Send to the AI teacher", "说的话会出现在这里": "Your words will appear here", "在听…": "Listening…", "说完了": "Done", "在听……说完点一下话筒。": "Listening… tap the mic when you're done.", "浏览器不让听写：允许麦克风后再试。": "The browser blocks dictation: allow the mic and try again.", "听写服务连不上，检查一下网络。": "Dictation service unreachable: check the network.", "没拿到话筒：在浏览器地址栏左边允许使用麦克风，再点一次。": "No microphone: allow it left of the address bar, then try again.", "没听到内容，再说一次试试。": "Didn't catch anything, try again.", "AI 老师在看……": "The AI teacher is reading…", "第一遍：没挑出错": "First try: no mistakes found", "第二遍": "Second try", "先别看答案：想想标出来的那几句哪里不对，整段再说一遍。": "No answers yet: work out what's wrong in the marked sentences, then say it all again.", "很好。整段再说一遍，试着说得更自然一点。": "Good. Say it all again, a bit more naturally.", "地道的说法": "Natural version", "第二遍没挑出错。": "Second try: no mistakes.", "今天的法语练完了": "Today's French: done", "这次没记进纠错本": "Not saved to the notebook this time", "今天那颗的右半边亮了。": "Today's right half is lit.", "开始今日一说": "Start the daily talk", "法语页的三张卡": "The page's three cards",
  // 12-01 健身「结束训练」
  "今天在练": "In progress today", "结束训练": "End session", "接着练": "Keep going", "提前结束训练": "End early", "全部做完 · 结束训练": "All done · end session", "保存 · 结束训练": "Save · end session", "只保存": "Just save", "已记 1 组": "1 set logged", "这天还没记任何一组": "No sets logged that day", "要领": "Tips",
};

// 带数字的句子：{} 是可变部分
export const EN_TPL = {
  '↩ 回到第 {} 步': '↩ back to step {}', '↪ 接第 {} 步': '↪ joins step {}',
  // 12-01 审核：自重动作的额外重量
  "负重 {} kg": "{} kg added", 
  // 12-01 审核：主页手机清单、法语卡、单数
  "今天说了 {} 个法语词": "{} French words spoken today", 
  // 12-01 审核：训练页
  "还剩 {} 组，确定结束？": "{} sets left, finish anyway?", "上次做了 {}": "Last time: {}", 
  '喝了一瓶 · {} L': 'One bottle · {} L', // 11-30 健身页喝水
  '睡眠 {} → 每项少一组': 'Sleep {} → one set less each', '今天改练第 {} 天': 'Today: day {}', // 11-29 审查
  '今天练的 J{} 感觉怎么样？': "How did today's J{} go?", '昨天练的 J{} 感觉怎么样？': "How did yesterday's J{} go?", '静息心率 {}，比前 7 天平均高 {}，今天每项少做一组，重量不加': 'Resting HR {}, {} above the 7-day average: one set less per exercise today, no weight increase', '上次练完用力程度 {}/10，今天每项少做一组，重量不加': 'Effort {}/10 last time: one set less per exercise today, no weight increase', // 12-12 readiness
  // 11-29 减脂目标
  '本周 {} kcal：近 4 周每周掉 {} kg，比计划慢': 'This week {} kcal: losing {} kg a week over 4 weeks, slower than planned', '本周 {} kcal：近 4 周每周掉 {} kg，掉得太快，容易掉肌肉': 'This week {} kcal: losing {} kg a week over 4 weeks, too fast, risk of losing muscle', '按 Apple Watch 近 7 天活动（只有 {} 天有数据）估每天消耗': 'Daily burn estimated from Apple Watch activity over the last 7 days (only {} days of data)', '累计调整 {} kcal': 'Total adjustment {} kcal', '昨晚只睡了 {} 小时 {} 分，今天每项少做一组，重量不加': 'Only {} h {} min of sleep last night: one set less per exercise today, no weight increase', '体重：称了 {} 次，最近 {} kg': 'Weight: {} weigh-ins, latest {} kg', '近 4 周每周掉 {} kg · 计划 {} kg': 'Losing {} kg a week over 4 weeks · plan {} kg', '计划每周掉 {} kg': 'Plan: {} kg less per week', '计划 {} kg': 'Plan {} kg', '上次 {}': 'Last weigh-in {}', '目标 {}': 'Goal {}',
  '语音出错了（{}），再点一次话筒试试': 'Voice error ({}), tap the mic again',
  '去「{}」复习 →': 'Review "{}" →', '在 Obsidian 打开「{}」→': 'Open "{}" in Obsidian →',
  '{} {} 组 × {}–{} 次 · 留 {} 次力气': '{} {} sets × {}–{} reps · keep {} reps in the tank',
  '超级组 {}：{}；{}': 'Superset {}: {}; {}', '第 {} 组：{}': 'Block {}: {}',
  '动作单 · {} · 减量周': 'Program · {} · deload week', '动作单 · {}': 'Program · {}',
  '{} 组动作每组都在「开始训练」页记下重量和次数并保存': 'All {} blocks have weights and reps saved in "Start workout"',
  '本周练完了 · {}/{} 次': 'Week done · {}/{} sessions', '本周第 {} / {} 次': 'Session {} / {} this week',
  '第 {} 天 · {}': 'Day {} · {}', '热身 · {} 步': 'Warm-up · {} steps',
  '视频：{} · {}': 'Video: {} · {}', '有 {} 组填了还没保存，确定放弃？': '{} sets filled but not saved, discard them?',
  '{} 第 {} 组还没填': '{}: set {} not filled yet', '已保存 · {} · {} 组': 'Saved · {} · {} sets',
  '▶ 先看这段视频 · 从 {} 秒开始': '▶ Watch this video first · from {} s', '▶ 先看这段视频 · {}': '▶ Watch this video first · {}', '▶ 看片段 · 从 {} 秒开始': '▶ Watch clip · from {} s', '▶ 看片段 · {}': '▶ Watch clip · {}',
  '第 {} / {} 题': 'Question {} / {}', '第一次答错 {} 道，也记下了。': '{} wrong on the first try, logged too.',
  '已学 {} / {} 课 · 点亮 {} / {} 个里程碑': '{} / {} lessons · {} / {} milestones unlocked', '已学 {} / {} 课': '{} / {} lessons done',
  '· 第 {} 周': '· week {}', '第 {} 周': 'Week {}',
  '/ {} 章': '/ {} chapters', '已完成 {} 章': '{} chapters done', '展开全部 {} 章': 'Show all {} chapters',
  '{} 个阶段 · 阅读、练习、测验打怪': '{} stages · reading, exercises, quizzes', '{} 个阶段 · {} 关': '{} stages · {} levels',
  '· 已过 {} 关': '· {} levels passed', '另有 {} 个项目': 'plus {} projects',
  '{} 门有清单，还剩 {} 章': '{} courses with a checklist, {} chapters left', '{} 门课有地图': '{} courses have a map',
  '权重 {}': 'Weight {}', '{} 天后考': 'Exam in {} days', '。资料在：{}': '. Materials: {}',
  '今天过了 {}%': '{}% of the day gone', '最近 7 天学了 {} 句新说法': '{} new expressions in 7 days', '完成 {} / {}': 'Done {} / {}', '全部 {} 项': '{} total',
  '最近 12 周有 {} 天打过勾': '{} days checked in the last 12 weeks', '最长连续 {} 天': 'Best: {} days in a row',
  '本周打勾 {} 件 · 上周同期 {} 件': '{} checked this week · {} by this point last week',
  '最近 8 周一共练了 {} 次': '{} workouts in the last 8 weeks', '最近 8 周一共 {} 次': '{} workouts in 8 weeks',
  '{} 次': '{} times', '7 天平均 · 前 7 天 {}': '7-day avg · before: {}',
  '还有 {} 件没做完': '{} still to do', '本周 +{} ★ · {}': 'This week +{} ★ · {}', '本周 +{} ★': 'This week +{} ★',
  '先看上一周（{}）的。': 'Meanwhile, last week\'s ({}).',
  '先填「{}」这组的重量（自重动作填 0）': 'Fill in the weight for "{}" first (0 for bodyweight)',
  '「{}」的次数要在 0–100 之间': 'Reps for "{}" must be between 0 and 100',
  '{} 组 × {}–{} 次': '{} sets × {}–{} reps', '{} 组 × {}': '{} sets × {}',
  '第 {} / {} 组': 'Set {} / {}', '先做 {}': 'Start with {}',
  '{} · 减量周 · 第 {} / {} 项': '{} · deload week · exercise {} / {}', '{} · 第 {} / {} 项': '{} · exercise {} / {}',
  '第 {} 项': 'Exercise {}', '{}/{} 项做完': '{}/{} exercises done',
  'A 做完不休息（≤{} 秒）直接做 B；一轮做完休息 {} 秒': 'After A, go straight to B (≤ {} s rest); {} s rest per round',
  '组间休息 {} 秒': '{} s rest between sets', '今天起还有 {} 件': '{} left from today on',
  '先做第 {} 项，器械空了再回来': 'Do exercise {} first, come back when the machine is free',
  '{} / {} 做对过': '{} / {} passed',
  '已经在电脑上打开 {}，改完记得保存': '{} is open on the computer, remember to save',
  '难度 {} / 3': 'Difficulty {} / 3',
  '{} 步': '{} steps',
  '学完 {} 组 · 共 {} 组': '{} of {} groups done', '知识网络：学完 {} 组，共 {} 组': 'Knowledge network: {} of {} groups done', '{}% · 下一课：{}': '{}% · next: {}',
  '{} 分钟后': 'in {} min', '连续 {} 天有记录 · 最长 {} 天': '{}-day streak · best {}', // 主页表盘（11-28）
  '要做的 {} 件都做完了': 'All {} planned items done', '还有 {} 件没打勾': '{} still to tick', '共 {} 条规则': 'of {} rules', '{} 还有 {} 天考试': '{}: exam in {} days',
  '第 {} 周 / 8': 'Week {} / 8', '开课前已经做了 {} 步': '{} steps done before the start', '这周做了 {} / {} 步': 'This week: {} / {} steps', '过关 {} 课，看过答案的 {} 课': '{} lessons passed, answer viewed in {}', '今天 {} 小时': 'Today {} h', '还有 {} 项 →': '{} more →', '下一步：{} →': 'Next: {} →', '{} / {} 课 · 下一课：{}': '{} / {} lessons · next: {}', '{} / {} 课': '{} / {} lessons', '已走 {} / {} 步': '{} / {} steps done',
  '还有 {} 组，点开网状图看全部': '{} more group(s), open the graph to see all',
  '{} 小时 · {}%': '{} h · {}%', '{} 小时，已做完 {} 小时': '{} h, {} h done',
  "{} 段话要重看": "{} messages to reread", "共 {} 次": "{} times in all", "{} 天前": "{} days ago", "比前 7 天少 {}": "{} fewer than the 7 days before", "比前 7 天多 {}": "{} more than the 7 days before", "发音被听错 {} 次": "Pronunciation misheard {} times", "共 {} 条规则": "{} rules", "最近 4 周：{}": "Last 4 weeks: {}", "{} 个错 · {} 词": "{} mistakes · {} words", "{} 个错 · 没记字数": "{} mistakes · no word count", "今天要练 {} 条规则 · 说 « on révise » 开始": "{} rules due · say « on révise »",
  '约 {} 分钟': 'about {} min', '今天这 {} 小时': "Today's {} h", '{} / {} 小时': '{} / {} h', '共 {} 小时': '{} h in total', '这周还有 {} 项 →': '{} more this week →', '{} 个实验': '{} labs', '{} 道点选题': '{} multiple-choice questions', '第 {} 级': 'Level {}', '/ {} 课': '/ {} lessons', '实验做对 {} 个': '{} labs passed',
  '{} 级，从第一行代码到手写 attention': '{} levels, from your first line of code to hand-written attention', '{}/{} 课过关': '{}/{} lessons passed', '{} 课 · 还没开课': '{} lessons · not open yet',
  "第 {} 天": "Day {}", "同部位还有 {} 个": "{} more for this muscle", "已做的 {} 组照样记": "The {} sets done stay logged", "现在 {} 组": "{} sets now", "计划 {} 组，现在 {} 组，做完 {} 组": "Planned {} sets, now {}, done {}", "器械被占：先做第 {} 项，空了再回来": "Machine busy: do exercise {} first, then come back", "店里没有「{}」，以后别排": "No “{}” at the gym, stop planning it", "建议 {} kg": "Suggested {} kg", "把「{}」换成…": "Replace “{}” with…", "全部做完约 {} 分钟（含热身 {} 分钟）": "Whole session: about {} min ({} min warm-up)", "做 {} / {} 项": "{} / {} exercises", "{} 分钟内": "Within {} min", "{} 分钟": "{} min", "换成 {}": "Swapped for {}", "要复习 {} 段 · {} 句": "To review: {} messages · {} phrases", // 11-29
  '{} 个动作': '{} exercises', '排的 {} 次都练完了': 'All {} planned sessions done', '要领 · {}': 'Tips · {}', '第 {} 组': 'Set {}', // 11-29 健身重做
  '{} 后开始': 'Starts in {}', '比前 7 天 {}': '{} vs the previous 7 days', '共 {}': '{} in total', // 11-30 待译清单刷屏的几条
  // 11-30 健身页
  '每周 {} kg': '{} kg / wk', '{} 个环的平均': 'average of {} rings', '目标的 {}%': '{}% of goal', '还差 {} L': '{} L to go', '本周 {}/{}': 'this week {}/{}',
  // 12-01 法语页
  "今天 {} 张都练过了": "All {} cards done today", "{} 张 · 约 {} 分钟": "{} cards · about {} min", "{} 句中译法，{} 句改你自己说错的": "{} from Chinese, {} of your own mistakes", "已做 {} / {}": "Done {} / {}", "今天说了 {} 个词": "{} words spoken today", "上一周 {}": "week before {}", "{} 周没数据（斜纹）": "{} weeks without data (hatched)", "{} / {} 张 · 最近 30 天": "{} / {} cards · last 30 days", "本周在练：{}": "Working on this week: {}", "{} 天后": "in {} d", "第一遍：{} 句有错": "First try: {} wrong sentences", "第二遍还有 {} 处": "Second try: {} mistakes left", "改法记进纠错本了 · {} 条": "{} corrections saved to the notebook",
  // 12-01 健身「结束训练」
  "A→B 交替，一轮休息 {} 秒 · 也可以先做完一个": "A then B, {} s rest per round · or finish one first", "一个一个做，组间休息 {} 秒 · 点另一张卡就回到交替": "One at a time, {} s rest between sets · tap the other card to alternate again",
  "练完了 · {} · {} 组": "Session done · {} · {} sets", "练完了 · {}": "Session done · {}", "已记 {} 组": "{} sets logged", "已保存 {} 组 · 今天这次还没结束": "{} sets saved · session still open", "已经记的 {} 组带出来了，接着往下填；没做的项次数空着": "The {} sets already logged are filled in: carry on, leave reps empty for what you skipped",
};

