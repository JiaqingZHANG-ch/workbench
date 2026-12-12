"""真实生活法语口语引擎（2026-12-04 重构）：
用「5 秒听觉接话反应 + 真场景多轮乒乓对聊 + 3 分钟个人生活语岛」取代枯燥的单句翻译与单向独白。
- 5 秒反应练（REACTIONS）：纯本机即可跑，涵盖健身房、同学日常、生活随聊；练听到法语直接脱口接话 + 反问。
- 真场景对聊（SCENARIOS）：AI 扮真实法国年轻人连续对聊 6–8 轮，对话中不打断纠错（每句附中文翻译放在法语上面），聊完一键生成极简复盘卡（最多 3 处关键改法 + 3 句可复用词块）。
- 个人语岛（ISLANDS）：每天讲 1–2 分钟真实生活小事，AI 先像朋友一样接茬，再生成 30 秒地道口语版供影子跟读。
练习记录存入 data/french.db 的 life_log 表，与每周进度带打通。"""
import json
import random
import threading
import time
import uuid
from contextlib import closing
from datetime import date, timedelta

from workbench import chat, french, french_coach, french_daily, log

CHAT_TITLE = "法语：场景对聊"
ISLAND_TITLE = "法语：生活语岛"

PACKS = [
    {"id": "gym", "icon": "🏋️", "zh": "健身房", "fr": "Salle de sport", "desc": "轮器械、聊训练、饮食和熟人闲聊"},
    {"id": "campus", "icon": "🎓", "zh": "同学日常", "fr": "Camarades & Fac", "desc": "课间吐槽、周末、项目、午饭和生活闲聊"},
    {"id": "daily", "icon": "☕", "zh": "生活随聊", "fr": "Vie quotidienne", "desc": "修车、超市、朋友聚会和日常偶遇"},
]

REACTIONS = [
    # ---- 健身房（gym）----
    {
        "id": "gym-r1", "pack": "gym", "ctx": "你正在用龙门架，旁边有人走过来问",
        "prompt_fr": "Excuse-moi, il te reste combien de séries sur la poulie ?",
        "prompt_zh": "不好意思，你在这个龙门架上还剩几组？",
        "replies": [
            {"zh": "还剩两组，你要的话咱们可以轮着做！", "fr": "Il m'en reste deux, mais si tu veux on peut tourner dessus !"},
            {"zh": "我就差最后一组了，两分钟就好。", "fr": "C'est ma dernière série, j'en ai pour deux minutes max."},
        ],
        "chunks": [{"fr": "Il m'en reste deux", "zh": "我还剩两组"}, {"fr": "On peut tourner ?", "zh": "我们可以轮流用吗？"}],
    },
    {
        "id": "gym-r2", "pack": "gym", "ctx": "你在健身房遇到眼熟的法国小哥，他顺口打招呼",
        "prompt_fr": "Salut ! Ça va ? Tu fais quoi comme séance aujourd'hui ?",
        "prompt_zh": "嗨！最近咋样？你今天练哪儿啊？",
        "replies": [
            {"zh": "挺好的！今天练背和二头，你呢？", "fr": "Ça va nickel ! Aujourd'hui je fais dos et biceps, et toi ?"},
            {"zh": "还行，今天主要练肩和三头，待会儿再爬半小时坡。", "fr": "Tranquille ! Je bosse les épaules et les triceps, puis un peu de cardio."},
        ],
        "chunks": [{"fr": "Tu fais quoi comme séance ?", "zh": "你今天练什么？"}, {"fr": "Ça va nickel / Tranquille", "zh": "挺好的 / 还行"}],
    },
    {
        "id": "gym-r3", "pack": "gym", "ctx": "你想用旁边凳子上的哑铃，对方先开口问你",
        "prompt_fr": "Tu utilises ces haltères ou je peux te les piquer deux minutes ?",
        "prompt_zh": "这副哑铃你在用吗，还是我能借用两分钟？",
        "replies": [
            {"zh": "你拿去用吧，我刚练完这组。", "fr": "Vas-y prends-les, je viens juste de finir avec."},
            {"zh": "我正在用呢，不过咱们可以交替着来。", "fr": "Je suis dessus là, mais on peut alterner si tu veux."},
        ],
        "chunks": [{"fr": "Vas-y, prends-les", "zh": "去吧，拿去用"}, {"fr": "Je suis dessus", "zh": "我正在用这个"}],
    },
    {
        "id": "gym-r4", "pack": "gym", "ctx": "练完一组累趴了，旁边的法国人笑着搭话",
        "prompt_fr": "Purée, t'envoies du lourd ! Tu t'entraînes combien de fois par semaine ?",
        "prompt_zh": "哇，你推得挺重啊！你一周练几次呀？",
        "replies": [
            {"zh": "哈哈谢啦！我大概一周练五次，你平时都几点来？", "fr": "Haha merci ! Je viens environ cinq fois par semaine. Et toi, tu viens souvent ?"},
            {"zh": "还好啦，最近在减脂，尽量天天来动一动。", "fr": "Ça va, j'essaie surtout de sécher en ce moment, donc je viens presque tous les jours."},
        ],
        "chunks": [{"fr": "sécher / en sèche", "zh": "减脂 / 刷脂期"}, {"fr": "Et toi, tu viens souvent ?", "zh": "你平时常来吗？"}],
    },
    {
        "id": "gym-r5", "pack": "gym", "ctx": "你在跑步机爬坡，熟人路过聊起饮食",
        "prompt_fr": "T'as l'air sérieux sur la diète ! Tu manges quoi après la séance en général ?",
        "prompt_zh": "看你饮食控得挺严啊！你练完一般吃啥？",
        "replies": [
            {"zh": "基本就是鸡胸肉配米饭，或者喝杯蛋白粉，简单省事。你呢？", "fr": "Classique : poulet-riz ou un shaker de whey, c'est rapide. Et toi ?"},
            {"zh": "尽量多吃点蛋白质，晚上别吃太油，但周末偶尔也会放纵一下。", "fr": "J'essaie de manger pas mal de protéines, même si je craque un peu le week-end."},
        ],
        "chunks": [{"fr": "Classique : poulet-riz", "zh": "经典鸡胸配米饭"}, {"fr": "craquer le week-end", "zh": "周末破戒/放纵"}],
    },
    {
        "id": "gym-r6", "pack": "gym", "ctx": "今天你特别累，熟人看出来顺嘴问一句",
        "prompt_fr": "T'as l'air crevé aujourd'hui, grosse journée à la fac ?",
        "prompt_zh": "你今天看着好累啊，学校课很多吗？",
        "replies": [
            {"zh": "别提了，今天满课，差点懒得来了，但还是硬着头皮过来了。", "fr": "M'en parle pas, journée chargée… j'ai failli avoir la flemme, mais je suis venu quand même."},
            {"zh": "昨晚睡太晚了，今天稍微练轻点，走个坡就回去了。", "fr": "J'ai mal dormi hier soir, donc je fais une séance légère aujourd'hui."},
        ],
        "chunks": [{"fr": "M'en parle pas", "zh": "别提了"}, {"fr": "j'ai eu la flemme", "zh": "我懒得动了"}],
    },
    # ---- 同学日常（campus）----
    {
        "id": "cam-r1", "pack": "campus", "ctx": "周一早上进教室，法国同学打招呼",
        "prompt_fr": "Salut ! Bien passé ton week-end ? T'as fait quoi de beau ?",
        "prompt_zh": "嗨！周末过得咋样？干啥好玩的了？",
        "replies": [
            {"zh": "挺充实的，去修了自行车，还写了点项目代码。你呢？", "fr": "Pas mal ! J'ai fait réparer mon vélo et j'ai avancé sur le projet. Et toi ?"},
            {"zh": "啥也没干，主要歇着顺便去健了身。你周末出门了吗？", "fr": "Rien de fou, je me suis reposé et je suis allé à la salle. T'es sorti toi ?"},
        ],
        "chunks": [{"fr": "Rien de fou", "zh": "没啥特别的"}, {"fr": "j'ai avancé sur…", "zh": "我推进了一点……"}],
    },
    {
        "id": "cam-r2", "pack": "campus", "ctx": "刚下课，同学一脸懵地转向你吐槽",
        "prompt_fr": "Franchement, j'ai rien capté au cours d'aujourd'hui… toi t'as tout suivi ?",
        "prompt_zh": "说实话，今天的课我完全没听懂……你全听明白了吗？",
        "replies": [
            {"zh": "我也一半靠猜！前半段还行，后面太快了。要不晚上一起对对笔记？", "fr": "Pareil, j'ai décroché à la fin, ça allait trop vite ! Tu veux qu'on regarde les notes ensemble ?"},
            {"zh": "哈哈别慌，我也没全懂，回去打算看个视频补一下。", "fr": "T'inquiète, t'es pas tout seul ! Je vais revoir ça tranquille ce soir."},
        ],
        "chunks": [{"fr": "j'ai rien capté / j'ai décroché", "zh": "我没听懂 / 我跟丢了"}, {"fr": "T'inquiète, t'es pas tout seul", "zh": "别慌，不止你一个"}],
    },
    {
        "id": "cam-r3", "pack": "campus", "ctx": "课间休息，同学约你去买咖啡",
        "prompt_fr": "On va prendre un café à la machine, tu nous suis ?",
        "prompt_zh": "我们去自动贩卖机买杯咖啡，你跟我们一起去吗？",
        "replies": [
            {"zh": "走啊，正犯困呢，我拿个手机就来！", "fr": "Carrément, j'en ai bien besoin ! Je prends mon téléphone et j'arrive."},
            {"zh": "我不喝咖啡了，不过我跟你们过去透透气。", "fr": "Je prends pas de café, mais je viens avec vous prendre l'air."},
        ],
        "chunks": [{"fr": "Carrément !", "zh": "必须的 / 走啊！"}, {"fr": "prendre l'air", "zh": "透透气"}],
    },
    {
        "id": "cam-r4", "pack": "campus", "ctx": "中午下课，同学问你中午怎么解决",
        "prompt_fr": "Tu manges au RU ce midi ou t'as ramené ton truc ?",
        "prompt_zh": "你今天中午去食堂吃，还是自己带饭了？",
        "replies": [
            {"zh": "我自己带了饭，待会儿去微波炉热一下，你要一起吃吗？", "fr": "J'ai ramené ma gamelle, je vais la réchauffer. On mange ensemble ?"},
            {"zh": "去食堂吃吧，今天懒得做饭了，你知道今天食堂有啥吗？", "fr": "Je vais au RU, j'avais la flemme de cuisiner. Tu sais ce qu'il y a aujourd'hui ?"},
        ],
        "chunks": [{"fr": "ramener sa gamelle", "zh": "自己带饭盒"}, {"fr": "On mange ensemble ?", "zh": "一起吃吗？"}],
    },
    {
        "id": "cam-r5", "pack": "campus", "ctx": "聊起实习进度，同学随口问你",
        "prompt_fr": "Et du coup, t'en es où pour ton stage ? T'as eu des réponses ?",
        "prompt_zh": "对了，你实习找得怎么样了？有回复了吗？",
        "replies": [
            {"zh": "投了好几家，还在等消息，不过系里有个老师可能有个机会。你呢？", "fr": "J'ai envoyé plusieurs candidatures, j'attends encore, mais un prof a peut-être une piste. Et toi ?"},
            {"zh": "还在疯狂投呢，有点难找，你主要在哪个网站上看啊？", "fr": "Je cherche encore, c'est pas évident ! Tu regardes sur quels sites toi ?"},
        ],
        "chunks": [{"fr": "T'en es où pour… ?", "zh": "你……进展到哪一步了？"}, {"fr": "c'est pas évident", "zh": "不太容易"}],
    },
    {
        "id": "cam-r6", "pack": "campus", "ctx": "等车的时候，同学聊起最近看什么剧/动漫",
        "prompt_fr": "T'as regardé une bonne série ou un animé dernièrement ? Je cherche un truc à mater.",
        "prompt_zh": "你最近有没有看什么好看的剧或者动漫？我正剧荒呢。",
        "replies": [
            {"zh": "最近在追一部挺有意思的，你平时喜欢动作类的还是轻松点的？", "fr": "Ouais, j'en regarde un super cool en ce moment ! Tu préfères l'action ou un truc plutôt détente ?"},
            {"zh": "最近太忙了没怎么看剧，主要刷刷 YouTube，你有推荐的吗？", "fr": "En ce moment je regarde surtout YouTube, j'ai pas trop le temps. T'as des recos ?"},
        ],
        "chunks": [{"fr": "un truc à mater", "zh": "想看的东西（口语）"}, {"fr": "T'as des recos ?", "zh": "你有推荐的吗？"}],
    },
    # ---- 生活随聊（daily）----
    {
        "id": "day-r1", "pack": "daily", "ctx": "你推着坏车进了修车工坊，志愿者笑着问你",
        "prompt_fr": "Salut ! Qu'est-ce qui lui est arrivé à ton vélo ?",
        "prompt_zh": "嗨！你这辆自行车怎么了？",
        "replies": [
            {"zh": "刹车不太灵了/轮胎瘪了，我不太会修，想来这儿学着修一下。", "fr": "J'ai un souci avec le frein / le pneu est crevé, et je sais pas trop comment le réparer."},
            {"zh": "骑着骑着链条掉了，想借点工具顺便请您帮我看一眼。", "fr": "La chaîne a sauté en roulant, je voulais voir si on peut regarder ça ensemble."},
        ],
        "chunks": [{"fr": "J'ai un souci avec…", "zh": "我……出了点毛病"}, {"fr": "le pneu est crevé", "zh": "车胎扎了/瘪了"}],
    },
    {
        "id": "day-r2", "pack": "daily", "ctx": "外面又下起诺曼底的小雨，邻居或同学吐槽天气",
        "prompt_fr": "Encore de la pluie aujourd'hui… t'arrives à t'y habituer au temps normand ?",
        "prompt_zh": "今天又下雨……你习惯诺曼底这天气了吗？",
        "replies": [
            {"zh": "哈哈哈还没完全习惯，出门永远得带伞，不过雨停得也快！", "fr": "Haha pas encore totalement, je sors toujours avec un parapluie, mais ça passe vite !"},
            {"zh": "还好啦，只要不刮大风就没事，骑车顶风才是最崩溃的。", "fr": "Ça va tant qu'il y a pas trop de vent, c'est surtout en vélo que c'est galère."},
        ],
        "chunks": [{"fr": "tant qu'il y a pas…", "zh": "只要没有……"}, {"fr": "c'est galère", "zh": "太麻烦/太折磨了"}],
    },
    {
        "id": "day-r3", "pack": "daily", "ctx": "在面包店或咖啡店，老板很热情地跟你闲聊",
        "prompt_fr": "Bonjour ! Je vous mets quoi aujourd'hui ? Un petit croissant avec ça ?",
        "prompt_zh": "你好！今天要来点什么？要不要顺便带个可颂？",
        "replies": [
            {"zh": "来一根传统法棍就行，今天就不吃可颂啦，谢谢！", "fr": "Juste une baguette tradition, pas de croissant aujourd'hui, merci !"},
            {"zh": "好呀，给我来一个可颂加一杯美式，在这儿喝。", "fr": "Allez, je vais prendre un croissant et un allongé, sur place s'il vous plaît."},
        ],
        "chunks": [{"fr": "Une baguette tradition", "zh": "一根传统法棍"}, {"fr": "sur place / à emporter", "zh": "堂食 / 带走"}],
    },
    {
        "id": "day-r4", "pack": "daily", "ctx": "很久没聊的法国朋友路上偶遇你",
        "prompt_fr": "Eh mais ça fait un bail ! Qu'est-ce que tu deviens ?",
        "prompt_zh": "哎呀好久不见！你最近混得怎么样啊？",
        "replies": [
            {"zh": "可不是嘛！最近在忙研二项目和找实习，累但还挺充实的。你呢？", "fr": "Grave ! Je suis à fond sur mes projets de M2 et la recherche de stage. Et toi alors ?"},
            {"zh": "挺好的！每天上课、健身、折腾点 AI 小项目，咱们改天约杯咖啡啊！", "fr": "Ça va super ! Entre la fac, le sport et mes projets IA… faudrait qu'on se prenne un café un de ces quatre !"},
        ],
        "chunks": [{"fr": "ça fait un bail !", "zh": "好久不见！"}, {"fr": "un de ces quatre", "zh": "改天 / 有空的时候"}],
    },
]

SCENARIOS = [
    {
        "id": "gym-tourner", "pack": "gym",
        "title_zh": "健身房 · 一起轮器械顺便聊训练",
        "title_fr": "Tourner sur la poulie à la salle",
        "partner": "Lucas（健身房常见面的法国小哥，24 岁，爱练背和手臂，性格自来熟）",
        "opener_fr": "Salut ! Excuse-moi, il te reste beaucoup de séries sur la poulie ? On peut tourner dessus si ça te dérange pas ?",
        "opener_zh": "嗨！不好意思，你在这个龙门架上还剩很多组吗？如果你不介意的话，咱们能轮着练吗？",
        "goal_zh": "答应轮器械，顺势聊今天练什么部位、聊减脂或训练频率，记得反问对方！",
        "chunks": ["Il m'en reste deux", "Ouais carrément, on tourne", "Tu fais quoi comme séance ?", "Je suis en sèche en ce moment"],
    },
    {
        "id": "gym-pote", "pack": "gym",
        "title_zh": "健身房 · 练完碰见熟人聊饮食和日常",
        "title_fr": "Discuter diète et fatigue après la séance",
        "partner": "Théo（同健身房的法国学生，23 岁，也爱聊吃喝和吐槽早起）",
        "opener_fr": "Oh ça va mec ? T'as fini ta séance ? Purée moi j'ai failli pas venir aujourd'hui, j'avais trop la flemme !",
        "opener_zh": "哟哥们咋样？你练完啦？天哪我今天差点没来，太犯懒了！",
        "goal_zh": "接住他的吐槽，聊聊自己今天练了啥、平时怎么吃、周末有什么打算。",
        "chunks": ["Je te comprends trop", "J'ai failli avoir la flemme aussi", "Tu manges quoi ce soir ?", "Bonne récup !"],
    },
    {
        "id": "campus-pause", "pack": "campus",
        "title_zh": "同学课间 · 吐槽考试、项目和找实习",
        "title_fr": "Pause café entre deux cours de M2",
        "partner": "Camille（你同系的法国研二同学，23 岁，也在焦虑 1 月考试和找实习，说话很随意）",
        "opener_fr": "Pfiou, ce cours était interminable… Tu viens prendre un café ? Au fait, t'as commencé à réviser pour janvier ?",
        "opener_zh": "呼，这节课简直没完没了……你去喝杯咖啡吗？对了，你开始复习一月份考试了吗？",
        "goal_zh": "自然接话、吐槽课程难度、聊聊自己的项目或实习进展，顺便关心对方。",
        "chunks": ["Grave, c'était trop long", "J'ai à peine commencé", "Et toi, t'en es où pour ton stage ?", "Ça va le faire !"],
    },
    {
        "id": "campus-weekend", "pack": "campus",
        "title_zh": "同学日常 · 聊周末、修车和生活趣事",
        "title_fr": "Raconter son week-end et parler de tout",
        "partner": "Maxime（你的法国同学/搭档，爱骑车、看剧、吐槽诺曼底天气）",
        "opener_fr": "Salut ! Alors, t'as fait quoi de beau ce week-end ? T'as réussi à te reposer un peu ?",
        "opener_zh": "嗨！周末干啥好玩的了？有好好歇歇吗？",
        "goal_zh": "随便聊聊周末真干了什么（修车、做项目、健身、看动漫/剧），把话题自然聊开。",
        "chunks": ["Franchement c'était cool", "Tu vas pas me croire…", "Et toi t'as fait quoi ?", "On devrait faire ça un de ces quatre"],
    },
    {
        "id": "daily-velo", "pack": "daily",
        "title_zh": "修车工坊 · 聊车坏了怎么修",
        "title_fr": "À l'atelier vélo pour réparer son vélo",
        "partner": "Julien（自助修车工坊的热心法国志愿者，30 岁，说话亲切慢一点）",
        "opener_fr": "Bonjour ! Bienvenue à l'atelier. C'est ta première fois ici ? Qu'est-ce qui ne va pas avec ton vélo ?",
        "opener_zh": "你好！欢迎来修车工坊。你是第一次来这儿吗？你车子哪儿出毛病了？",
        "goal_zh": "说明自己是学生想办 10 欧会员、描述自行车哪里坏了，顺便聊两句平时骑车通勤。",
        "chunks": ["C'est ma première fois", "Je suis étudiant", "J'ai un souci avec…", "Vous pouvez me montrer comment faire ?"],
    },
    {
        "id": "daily-cafe", "pack": "daily",
        "title_zh": "日常偶遇 · 和法国朋友喝咖啡聊近况",
        "title_fr": "Prendre un café avec un ami français",
        "partner": "Léo（你认识的法国朋友，24 岁，好奇中国生活、美食和你的 AI 小产品）",
        "opener_fr": "Ça fait trop plaisir de te voir ! Alors raconte, quoi de neuf dans ta vie en ce moment ?",
        "opener_zh": "见到你太开心了！快讲讲，你最近生活里有什么新鲜事？",
        "goal_zh": "像真朋友一样聊近况（健身、做自己的产品、在法国生活的感受），轻松来回聊 6 轮。",
        "chunks": ["Quoi de neuf ?", "En ce moment je suis à fond sur…", "Franchement j'adore / j'avoue que…", "Et toi de ton côté ?"],
    },
]

ISLANDS = [
    {"id": "sport", "icon": "🏋️", "zh": "健身与状态", "fr": "Ma séance & ma forme", "prompt": "用 1 分钟随口讲讲今天练了什么、重不重、累不累，或者吃得怎么样。"},
    {"id": "daily", "icon": "😅", "zh": "今日小插曲", "fr": "Un truc qui m'est arrivé", "prompt": "讲一件今天真实发生的小事（修车、赶电车、天气、遇到的有趣或无语的事）。"},
    {"id": "study", "icon": "💻", "zh": "课程与 AI 项目", "fr": "La fac & mes projets IA", "prompt": "像跟同学闲聊一样，说说今天折腾了什么项目、老师或搭档说了什么。"},
    {"id": "food", "icon": "🍜", "zh": "吃喝与生活", "fr": "Bouffe & quotidien", "prompt": "讲讲今天吃了什么、自己做了什么菜，或者最近想吃什么好东西。"},
    {"id": "weekend", "icon": "🗓️", "zh": "周末与计划", "fr": "Mes plans à venir", "prompt": "聊聊这周末或下周打算干嘛、最期待或者最头疼的一件事。"},
]

CHAT_SYS = """你扮演一个真实的法国年轻人，在和一位住在法国、法语 B2 的中国男生轻松聊天。

严格规则：
1. 你是他的真实聊天对象，**绝对不要在回复里纠错、点评语法或说教**！哪怕他说错语法，只要你能猜懂意思，就完全像真朋友一样顺着聊下去。
2. 口语要极其自然、接地气（用 tu，适度用日常口语：du coup、franchement、carrément、t'as、ouais、grave），每次回复 **1–2 句短话**，不要长篇大论。
3. 每次回复末尾尽量自然地抛回一个小问题或接话点（relance），帮他轻松接下去。
4. reply_zh 是你这句 reply_fr 的地道中文翻译（用来显示在法语上方帮助理解）。
5. hint_reply_fr 和 hint_reply_zh 是给他的一句「万一卡壳可以这么接」的极短口语参考（1 句话）。
6. 旁白教练字段（显示在用户气泡下方的小条里，绝不写进 reply_fr）：
   - fix_fr：把用户刚才那句改成法国年轻人最自然地道的口语说法；如果用户那句已经地道且无真实语法错误，返回空字符串 ""（明显同音听写小误差或口语省 ne 不算错）。
   - fix_why：一句极短中文说明最关键的 1–2 个改法原因（无错返回 ""）。
   - pron_tip：挑他刚说或改法里最值得留意的 1 个发音/连诵点（带 IPA 音标，如 "vas-y /va.zi/ 要连诵"）；没有明显难点返回 ""。
7. 如果给了【他这几天在练的表达】：顺着聊的时候，自然地制造能让他用上这些表达的话头（问到相关的事、给出相关的情境）。绝不提示、不点名、不让他「试试用某句」，他用不用都照常聊。"""

CHAT_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["reply_fr", "reply_zh", "hint_reply_fr", "hint_reply_zh", "fix_fr", "fix_why", "pron_tip"],
    "properties": {k: {"type": "string"} for k in ("reply_fr", "reply_zh", "hint_reply_fr", "hint_reply_zh", "fix_fr", "fix_why", "pron_tip")},
}

RECAP_SYS = """你是法语口语教练。学生刚用口语法语完成了一段真实生活场景的多轮对聊（通过浏览器听写，可能有标点缺失或个别同音误识别，同音误识别不算错）。

请输出一份**极简、实战、不打击信心**的复盘卡：
- bravo：1–2 句中文，真诚肯定他这次聊得顺的地方（比如成功接话、主动反问、敢开口）。
- fautes：只挑本次对话里**最值得改的 1–3 个真实语法/搭配问题**（千万别超过 3 条！优先挑最影响自然度的）。每条给 faux（他说错的那几个词）、correct（自然改法）、pourquoi（一句简短中文原因）、regle（优先从规则表挑 slug，没有就自拟小写连字符 slug）。如果几乎没错，可返回空数组。
- chunks：挑 **3 句法国年轻人在刚才这个场景里最高频、最地道、明天就能直接甩出来用的口语句块**（fr、zh、when 一句中文说明什么时候用）。"""

RECAP_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["bravo", "fautes", "chunks"],
    "properties": {
        "bravo": {"type": "string"},
        "fautes": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["faux", "correct", "pourquoi", "regle"],
                "properties": {k: {"type": "string"} for k in ("faux", "correct", "pourquoi", "regle")},
            },
        },
        "chunks": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["fr", "zh", "when"],
                "properties": {k: {"type": "string"} for k in ("fr", "zh", "when")},
            },
        },
    },
}

ISLAND_SYS = """你是法语口语伙伴兼教练。学生刚用口语法语讲了一件他今天真实发生的生活小事（个人「语岛」练习，通过浏览器语音听写，明显同音听写错不算他的错）。

请输出：
- react_fr / react_zh：先像真正的法国朋友一样，用 1–2 句自然口语回应他的故事（react_zh 是中文翻译）。
- story_fr / story_zh：把他刚讲的内容改写成一段 **30 秒就能顺畅读完的地道法国年轻人口语讲述**（3–5 句，节奏轻快，方便他明天直接讲给同学或健身房朋友听，也方便现在跟着影子跟读）；story_zh 是对应中文。
- fautes：最多 3 条最关键的真实语法/搭配改法（faux, correct, pourquoi, regle）。
- chunks：2–3 个这段故事里最值得记住的口语句块（fr, zh）。"""

ISLAND_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["react_fr", "react_zh", "story_fr", "story_zh", "fautes", "chunks"],
    "properties": {
        "react_fr": {"type": "string"},
        "react_zh": {"type": "string"},
        "story_fr": {"type": "string"},
        "story_zh": {"type": "string"},
        "fautes": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["faux", "correct", "pourquoi", "regle"],
                "properties": {k: {"type": "string"} for k in ("faux", "correct", "pourquoi", "regle")},
            },
        },
        "chunks": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["fr", "zh"],
                "properties": {"fr": {"type": "string"}, "zh": {"type": "string"}},
            },
        },
    },
}

REACTION_COACH_SYS = """你是实战法语口语与语音教练。学生正在做「5 秒听觉接话」：法国人刚问了他一句话，他立刻开口用浏览器听写（ASR）回了一句法语。

请输出极简、实用、直接能跟读的反馈：
1. verdict：1 句简短中文，先肯定他能接上话的地方，再点出 1 个最关键的改进点。
2. pronunciation：挑 **1–3 个**他刚才这句话（或正确改法里）最容易读错的法语词/短语，给出纠偏标准：
   - word：词或短语（如 "je m'entraîne"、"diète"、"régulier"）
   - ipa：标准法语国际音标（如 "/ʒə mɑ̃.tʁɛn/"）
   - issue：如果浏览器听写出现了明显误听（例如把 "je m'entraîne" 听成 "on m'entraîne"、吞音、词尾不清），优先指出发音偏差；否则指出中国学生在这个词上最易错的音（鼻化元音 /ɑ̃/ /ɛ̃/ /ɔ̃/、小舌音 /ʁ/、闭口 /y/ vs /u/、连诵或词尾辅音）。
   - tip：一句具体的口型/节奏/连诵标准，方便他点喇叭慢速跟读。
3. fautes：最多 **3 条**真实语法/搭配/用词改错（faux, correct, pourquoi, regle；优先用规则表 slug；口语正常省 ne、用 on 不算错）。几乎没错可返回空数组。
4. native_examples：严格给 **2 句**「顺着他刚才想表达的真实意思，法国年轻人正常会怎么回答」的地道范例（每句自然简短，最好顺手带一句反问如 Et toi ?）：
   - style：2–4 字风格标签（如「随口日常」「自然进阶」）
   - zh：地道中文意思
   - fr：法国人最自然的口语原句"""

REACTION_COACH_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["verdict", "pronunciation", "fautes", "native_examples"],
    "properties": {
        "verdict": {"type": "string"},
        "pronunciation": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["word", "ipa", "issue", "tip"],
                "properties": {k: {"type": "string"} for k in ("word", "ipa", "issue", "tip")},
            },
        },
        "fautes": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["faux", "correct", "pourquoi", "regle"],
                "properties": {k: {"type": "string"} for k in ("faux", "correct", "pourquoi", "regle")},
            },
        },
        "native_examples": {
            "type": "array",
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["style", "zh", "fr"],
                "properties": {k: {"type": "string"} for k in ("style", "zh", "fr")},
            },
        },
    },
}


NEW_PACKS = {"gym": "健身房", "campus": "同学日常（学校里和法国同学）", "daily": "生活随聊（超市、修车、邻居、朋友聚会等）", "custom": "自由生活（任何法国年轻人日常场景）"}
SC_KEYS = ("title_zh", "title_fr", "partner", "opener_fr", "opener_zh", "goal_zh")

NEW_SCENARIO_SYS = """你为一位在法国读研、法语 B2 的中国留学生设计「真场景乒乓对聊」的口语练习场景。
场景要是法国年轻人真实会遇到的日常对话，接地气、具体、有画面感，能自然来回聊 6–8 轮。
- title_zh：「地点/关系 · 具体在聊什么」格式的中文标题；title_fr：对应的简短法语标题。
- partner：法国对话角色（虚构法语名、年龄、身份、性格一句话），不要用真实人物。
- opener_fr：这个角色开口的第一句，地道口语（用 tu，1–2 句，结尾带一个能接的问题）；opener_zh：它的中文翻译。
- goal_zh：一句中文对话目标，提示学生该接什么、怎么把话题聊开、记得反问。
- chunks：4 句这个场景里最实用的法语口语救命句块（短句，学生卡壳时能直接用）。
不要写真实姓名、具体学校或城市名、任何个人隐私。"""

NEW_SCENARIO_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": [*SC_KEYS, "chunks"],
    "properties": {**{k: {"type": "string"} for k in SC_KEYS}, "chunks": {"type": "array", "items": {"type": "string"}}},
}

RECENT_CUSTOM = 12

# ---- 每天 AI 出的新接话句（用户 12-11 定）：三个包各 2 句新的；再把今天该复习的自己的句子（开口卡组，1/3/7/14/30 天）改写成接话题，放进「我的句子」包 ----
MINE = {"id": "mine", "icon": "🔁", "zh": "我的句子", "fr": "Mes phrases", "desc": "你自己说过的表达和错句，按 1/3/7/14/30 天回来"}
FRESH_PER_PACK, MINE_MAX = 2, 4
DAILY_SYS = """你给一位在法国读研、法语 B2 的中国留学生出「5 秒听觉接话」练习：法国年轻人对他说一句话，他要 5 秒内用法语接上。
每道题：
- ctx：一句中文，交代在哪、谁在跟他说话（具体、有画面）。
- prompt_fr：法国人说的那句话，地道口语（用 tu，1–2 句，最好带一个问题，好接）；prompt_zh：中文翻译。
- replies：2 个自然的接法，每个 fr（地道口语，短）+ zh（中文意思）。
- chunks：2 个这道题最好用的短句块，fr + zh。
fresh：给 gym（健身房）、campus（学校里和法国同学）、daily（超市、邻居、朋友、办事）每个包各出 2 道，pack 写包名。要新鲜、具体，别和避重列表里的像。
mine：给你的每一句「学生自己的句子」各出 1 道，card 写那句的编号。设计法国人的那句话，让学生最自然的回答正好要用上这句表达（或这条改法）；replies 的第 1 个就是用上它的那句。
不要写真实姓名、具体学校或城市名、任何个人隐私。"""
_QA = {"ctx": {"type": "string"}, "prompt_fr": {"type": "string"}, "prompt_zh": {"type": "string"},
       **{k: {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["fr", "zh"],
                                          "properties": {"fr": {"type": "string"}, "zh": {"type": "string"}}}} for k in ("replies", "chunks")}}
DAILY_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["fresh", "mine"], "properties": {
    "fresh": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["pack", *_QA],
                                          "properties": {"pack": {"type": "string", "enum": [p["id"] for p in PACKS]}, **_QA}}},
    "mine": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["card", *_QA],
                                         "properties": {"card": {"type": "integer"}, **_QA}}}}}
_gen_lock, _gen_tried = threading.Lock(), {}


def _db(cfg):
    db = french_daily._db(cfg)
    db.execute(
        "CREATE TABLE IF NOT EXISTS life_log("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL, words INTEGER NOT NULL)"
    )
    db.execute("CREATE TABLE IF NOT EXISTS custom_scenarios(id TEXT PRIMARY KEY, pack TEXT NOT NULL, day TEXT NOT NULL, data TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS daily_reactions(day TEXT PRIMARY KEY, data TEXT NOT NULL)")
    return db


def _daily(db, day: str) -> list[dict]:
    row = db.execute("SELECT data FROM daily_reactions WHERE day = ?", (day,)).fetchone()
    return json.loads(row[0]) if row else []


def _find_reaction(cfg, rid: str) -> dict | None:
    item = next((r for r in REACTIONS if r["id"] == rid), None)
    if item or not rid.startswith("ai-"):
        return item
    with closing(_db(cfg)) as db:  # id 是 ai-YYYY-MM-DD-n，旧日子的题也认（前端可能开着昨天的页面）
        return next((r for r in _daily(db, rid[3:13]) if r["id"] == rid), None)


def _clean_qa(x: dict) -> dict | None:
    pairs = lambda k: [{"fr": p["fr"].strip(), "zh": p["zh"].strip()} for p in x.get(k) or [] if p.get("fr", "").strip()][:2]
    out = {"ctx": x.get("ctx", "").strip(), "prompt_fr": x.get("prompt_fr", "").strip(), "prompt_zh": x.get("prompt_zh", "").strip(),
           "replies": pairs("replies"), "chunks": pairs("chunks")}
    return out if out["ctx"] and out["prompt_fr"] and out["replies"] else None


def generate_daily(cfg, today: date, client=None) -> list[dict]:
    """调一次 AI 出今天的题，存进 daily_reactions；已经有了就直接返回。失败返回 []，页面照用内置的题。"""
    t = today.isoformat()
    with closing(_db(cfg)) as db:
        have = _daily(db, t)
        if have:
            return have
        seen = [r["prompt_fr"] for (d,) in db.execute("SELECT data FROM daily_reactions ORDER BY day DESC LIMIT 7") for r in json.loads(d)]
    cards = french_daily.today(cfg, today)["cards"][:MINE_MAX]
    lines = ["【避重列表：最近出过的，别重复也别太像】", *(f"- {s}" for s in seen + [r["prompt_fr"] for r in REACTIONS])]
    if cards:
        lines.append("【学生自己的句子】")
        lines += [f"{i}. 表达：「{c['front']}」→ {c['back']}" if c["kind"] != "f" else f"{i}. 他说错过：{c['front']} → 改成 {c['back']}"
                  for i, c in enumerate(cards)]
    out, _ = chat.structured(DAILY_SYS, "\n".join(lines), DAILY_SCHEMA, "AI 伙伴", client=client, max_tokens=6000)
    if out is None:
        return []
    items, n = [], 0
    for x in out.get("fresh") or []:
        qa = _clean_qa(x)
        if qa and x.get("pack") in {p["id"] for p in PACKS} and sum(i["pack"] == x["pack"] for i in items) < FRESH_PER_PACK:
            items.append({"id": f"ai-{t}-{(n := n + 1)}", "pack": x["pack"], "fresh": True, **qa})
    used = set()
    for x in out.get("mine") or []:
        qa, k = _clean_qa(x), x.get("card")
        if qa and isinstance(k, int) and 0 <= k < len(cards) and k not in used:
            used.add(k)
            items.append({"id": f"ai-{t}-{(n := n + 1)}", "pack": MINE["id"], "card": cards[k]["id"], **qa})
    if items:
        with closing(_db(cfg)) as db, db:
            db.execute("INSERT OR IGNORE INTO daily_reactions(day, data) VALUES(?,?)", (t, json.dumps(items, ensure_ascii=False)))
    return items


def _kick(cfg, today: date) -> bool:
    """后台出今天的题（AI 要十几秒，不能卡住页面）。失败了 10 分钟后才再试。返回是不是正在出。"""
    t = today.isoformat()
    with _gen_lock:
        if time.time() - _gen_tried.get(t, 0) < 600:
            return _gen_tried.get(t + "#run", False)
        _gen_tried[t], _gen_tried[t + "#run"] = time.time(), True

    def run():
        try:
            generate_daily(cfg, today)
        finally:
            _gen_tried[t + "#run"] = False
    threading.Thread(target=run, daemon=True).start()
    return True


def _custom_scenarios(db, limit: int = RECENT_CUSTOM) -> list[dict]:
    rows = db.execute("SELECT id, pack, data FROM custom_scenarios ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()
    return [{**json.loads(d), "id": i, "pack": p, "custom": True} for i, p, d in rows]


def _find_scenario(cfg, scenario_id: str) -> dict | None:
    sc = next((s for s in SCENARIOS if s["id"] == scenario_id), None)
    if sc:
        return sc
    with closing(_db(cfg)) as db:
        row = db.execute("SELECT pack, data FROM custom_scenarios WHERE id = ?", (scenario_id,)).fetchone()
    return {**json.loads(row[1]), "id": scenario_id, "pack": row[0], "custom": True} if row else None


def _log_life(cfg, today: date, kind: str, ref: str, words: int) -> None:
    with closing(_db(cfg)) as db, db:
        db.execute("INSERT INTO life_log(day, kind, ref, words) VALUES(?,?,?,?)", (today.isoformat(), kind, ref, max(0, words)))
    if words > 0:
        french_coach._record(cfg, today, words)


def overview(cfg, today: date, auto: bool = True) -> dict:
    t = today.isoformat()
    mon = today - timedelta(days=today.weekday())
    with closing(_db(cfg)) as db:
        rows = db.execute("SELECT day, kind, ref, words FROM life_log WHERE day >= ?", (mon.isoformat(),)).fetchall()
        rev_days = {r[0] for r in db.execute("SELECT DISTINCT day FROM reviews WHERE day >= ?", (mon.isoformat(),))}
        customs = _custom_scenarios(db)
        recent = [r[0] for r in db.execute(
            "SELECT ref FROM life_log WHERE kind = 'chat' GROUP BY ref ORDER BY MAX(id) DESC LIMIT 20")]
        last = dict(db.execute("SELECT ref, MAX(day) FROM life_log WHERE kind = 'reaction' GROUP BY ref"))
        daily = _daily(db, t)
    generating = not daily and auto and _kick(cfg, today)
    life_days = {r[0] for r in rows}
    done_days = rev_days | life_days
    today_rows = [r for r in rows if r[0] == t]
    done_reactions = {r[2] for r in today_rows if r[1] == "reaction"}
    chat_turns = sum(1 for r in today_rows if r[1] == "chat")
    islands_done = sum(1 for r in today_rows if r[1] == "island")
    # 今天 AI 出的排最前，内置的按最久没练的在前：每天打开不再是同一句
    reactions = daily + sorted(REACTIONS, key=lambda r: last.get(r["id"], ""))
    packs = ([MINE] if any(r["pack"] == MINE["id"] for r in daily) else []) + PACKS
    # 默认打开：「我的句子」还有没练的就先它，否则最久没练的那个包
    todo = [p for p in packs if any(r["pack"] == p["id"] and r["id"] not in done_reactions for r in reactions)] or packs
    start = min(todo, key=lambda p: max((last.get(r["id"], "") for r in reactions if r["pack"] == p["id"]), default="") if p is not MINE else "")
    return {
        "packs": packs,
        "start_pack": start["id"],
        "generating": bool(generating),
        "reactions": [{**r, "done": r["id"] in done_reactions} for r in reactions],
        "scenarios": customs + SCENARIOS,
        "recent_chat_ids": recent,
        "islands": ISLANDS,
        "today": {
            "reactions_done": len(done_reactions),
            "chat_turns": chat_turns,
            "islands_done": islands_done,
        },
        "week": [{"date": (d := (mon + timedelta(days=k)).isoformat()), "done": d in done_days} for k in range(7)],
    }


def record_reaction(cfg, today: date, reaction_id: str, said: str = "") -> dict:
    item = _find_reaction(cfg, reaction_id)
    if not item:
        raise KeyError(reaction_id)
    words = len(" ".join(said.split()).split()) if said.strip() else 0
    _log_life(cfg, today, "reaction", reaction_id, words)
    out = {"ok": True, "id": reaction_id, "words": words}
    card = french_daily._sources(cfg).get(item.get("card") or "")
    if card:  # 「我的句子」：真用上了那句才算会（升一档），没用上明天再来（检索练习：只看一遍不算记住）
        # shortcut: 只比文字里有没有那句的实词，不看用得对不对；要更准再拿 reaction_coach 的 fautes 判「又错了」
        g = "good" if french_daily.used(said, card["back"]) else "hard"
        due = date.fromisoformat(french_daily.grade(cfg, item["card"], g, today)["due"])
        out.update(grade=g, days=(due - today).days, target=card["back"])
    return out


def _practicing(cfg, today: date) -> list[dict]:
    """这几天在练的表达：今天卡组里到期的前 3 张表达卡和收下的句块（错句卡是改法，不往对聊里塞）。"""
    return [c for c in french_daily.today(cfg, today)["cards"] if c["kind"] != "f"][:3]


def reaction_coach(cfg, today: date, reaction_id: str, said: str, client=None) -> dict:
    """5 秒听觉接话即时纠偏：基于听写反推发音标准 + 表达改错 + 按学生原意生成 2 句法国人正常回答范例。"""
    item = _find_reaction(cfg, reaction_id)
    if not item:
        raise KeyError(reaction_id)
    clean = " ".join(said.split())
    if not clean:
        raise ValueError("没听到内容")
    rules = french.rule_names(cfg)
    lines = [
        f"【场景】{item['ctx']}",
        f"【法国人问的话】{item['prompt_fr']}（{item['prompt_zh']}）",
        f"【学生脱口回答的听写】{clean}",
    ]
    if rules:
        lines.append("【规则表 slug】" + "、".join(rules))
    out, err = chat.structured(REACTION_COACH_SYS, "\n".join(lines), REACTION_COACH_SCHEMA, "AI 伙伴", client=client)
    if err:
        return {"ok": False, "why": err}
    out["pronunciation"] = (out.get("pronunciation") or [])[:3]
    out["fautes"] = (out.get("fautes") or [])[:3]
    out["native_examples"] = (out.get("native_examples") or [])[:2]
    nat = " / ".join(e["fr"] for e in out["native_examples"]) or clean
    logged = french_coach._log_fautes(cfg, clean, {"naturel": nat, "fautes": out["fautes"]})
    return {"ok": True, "id": reaction_id, "said": clean, "logged": logged, **out}


def chat_turn(cfg, today: date, scenario_id: str, history: list[dict], user_text: str, client=None) -> dict:
    sc = _find_scenario(cfg, scenario_id)
    if not sc:
        raise KeyError(scenario_id)
    text = " ".join(user_text.split())
    if not text:
        raise ValueError("没听到内容")
    lines = [
        f"【你的角色】{sc['partner']}",
        f"【场景】{sc['title_fr']}（{sc['title_zh']}）",
        f"【开场白】{sc['opener_fr']}",
    ]
    if pr := _practicing(cfg, today):
        lines += ["【他这几天在练的表达】", *(f"- {c['back']}（{c['front']}）" for c in pr)]
    lines.append("【此前对话】")
    for m in history[-16:]:
        who = "你（法国朋友）" if m.get("role") == "ai" else "对方（学生）"
        lines.append(f"- {who}：{m.get('text', '')}")
    lines.append(f"【对方刚说的话】{text}")
    out, err = chat.structured(CHAT_SYS, "\n".join(lines), CHAT_SCHEMA, "AI 伙伴", client=client)
    if err:
        return {"ok": False, "why": err}
    words = len(text.split())
    _log_life(cfg, today, "chat", scenario_id, words)
    return {"ok": True, "words": words, **out}


def chat_recap(cfg, today: date, scenario_id: str, history: list[dict], client=None) -> dict:
    sc = _find_scenario(cfg, scenario_id)
    if not sc:
        raise KeyError(scenario_id)
    user_utts = [m.get("text", "").strip() for m in history if m.get("role") == "user" and m.get("text", "").strip()]
    if not user_utts:
        raise ValueError("还没开始聊，至少说一句再复盘")
    rules = french.rule_names(cfg)
    lines = [f"【场景】{sc['title_fr']}（{sc['title_zh']}）"]
    if rules:
        lines.append("【规则表 slug】" + "、".join(rules))
    lines.append("【完整对话】")
    for m in history[-24:]:
        who = "法国朋友" if m.get("role") == "ai" else "学生"
        lines.append(f"- {who}：{m.get('text', '')}")
    out, err = chat.structured(RECAP_SYS, "\n".join(lines), RECAP_SCHEMA, "AI 伙伴", client=client)
    if err:
        return {"ok": False, "why": err}
    out["fautes"] = (out.get("fautes") or [])[:3]
    # 在练的表达这次聊天里用上了：算复习过一次（没用上不扣分）
    hit = [c for c in _practicing(cfg, today) if any(french_daily.used(u, c["back"]) for u in user_utts)]
    for c in hit:
        french_daily.grade(cfg, c["id"], "good", today)
    out["used"] = [{"fr": c["back"], "zh": c["front"]} for c in hit]
    joined = " ".join(user_utts)
    logged = french_coach._log_fautes(cfg, joined, {"naturel": " / ".join(c["fr"] for c in out.get("chunks") or []), "fautes": out["fautes"]})
    with closing(log.connect(log.path_for(cfg))) as db:
        log.add(db, "done", CHAT_TITLE, today, note=f"{sc['title_zh']} · {len(user_utts)} 轮对聊")
    return {"ok": True, "logged": logged, **out}


def new_scenario(cfg, today: date, pack: str = "gym", topic: str = "", client=None) -> dict:
    """现场生成一个新对聊场景并存进 custom_scenarios；topic 为空就按 pack 随机出个没聊过的。"""
    if pack not in NEW_PACKS:
        raise ValueError(f"不认识的场景包：{pack}")
    topic = " ".join(topic.split())
    with closing(_db(cfg)) as db:
        seen = [s["title_zh"] for s in _custom_scenarios(db) + SCENARIOS]
    if topic:
        prompt = f"【用户想聊的话题】{topic}\n严格围绕这个话题设计场景、法国人角色、开场白、对话目标和 4 个救命句块。"
    else:
        prompt = (f"【场景类型】{NEW_PACKS[pack]}\n随机想一个新鲜、具体、接地气的法国年轻人日常对话场景（随机种子 {random.randint(1, 10**6)}）。\n"
                  "【避重列表：下面这些已经练过，别重复也别太像】\n" + "\n".join(f"- {t}" for t in seen))
    out, err = chat.structured(NEW_SCENARIO_SYS, prompt, NEW_SCENARIO_SCHEMA, "AI 伙伴", client=client, max_tokens=1500)
    if err:
        return {"ok": False, "why": err}
    data = {k: str(out.get(k) or "").strip() for k in SC_KEYS}
    data["chunks"] = [c.strip() for c in out.get("chunks") or [] if isinstance(c, str) and c.strip()][:4]
    if not data["opener_fr"] or len(data["chunks"]) < 3:
        return {"ok": False, "why": "AI 伙伴没答上来"}
    sid = f"dyn-{uuid.uuid4().hex[:8]}"
    with closing(_db(cfg)) as db, db:
        db.execute("INSERT INTO custom_scenarios(id, pack, day, data) VALUES(?,?,?,?)",
                   (sid, pack, today.isoformat(), json.dumps(data, ensure_ascii=False)))
    return {"ok": True, "scenario": {"id": sid, "pack": pack, "custom": True, **data}}


def island_story(cfg, today: date, island_id: str, text: str, client=None) -> dict:
    isl = next((i for i in ISLANDS if i["id"] == island_id), None)
    if not isl:
        raise KeyError(island_id)
    clean = " ".join(text.split())
    if not clean:
        raise ValueError("没听到内容")
    rules = french.rule_names(cfg)
    lines = [f"【语岛主题】{isl['fr']}（{isl['zh']}）"]
    if rules:
        lines.append("【规则表 slug】" + "、".join(rules))
    lines.append(f"【学生讲的真实小事】{clean}")
    out, err = chat.structured(ISLAND_SYS, "\n".join(lines), ISLAND_SCHEMA, "AI 伙伴", client=client)
    if err:
        return {"ok": False, "why": err}
    out["fautes"] = (out.get("fautes") or [])[:3]
    words = len(clean.split())
    _log_life(cfg, today, "island", island_id, words)
    logged = french_coach._log_fautes(cfg, clean, {"naturel": out["story_fr"], "fautes": out["fautes"]})
    with closing(log.connect(log.path_for(cfg))) as db:
        log.add(db, "done", ISLAND_TITLE, today, note=f"{isl['zh']} · {words} 词")
    return {"ok": True, "words": words, "logged": logged, **out}
