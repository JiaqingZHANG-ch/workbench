// 界面只显示法语（用户 11-26：下面一排中文小字不好看；项目的原始语言是法语）。
// 页面照旧写中文；这里在画出来以后把认得的界面文字换成一个块：法语、中文、英文三段，平时只露法语。
// 顶栏语言按钮三选一：Français / 中文 / English，选中文或 English 时译文以小字出现在法语上方；选择不记住，每次打开都从纯法语开始。
// 日程、新闻这些内容的译文在工作台的内容翻译记忆里（/api/i18n/content），没译过的先原样显示、报进待译清单。换回纯中文：控制台跑 localStorage.setItem('wb-lang', 'zh') 再刷新。
import { EN, EN_TPL } from './i18n-en.js';

const WD = { 日: 'dim.', 一: 'lun.', 二: 'mar.', 三: 'mer.', 四: 'jeu.', 五: 'ven.', 六: 'sam.' };
const WDL = { 日: 'dimanche', 一: 'lundi', 二: 'mardi', 三: 'mercredi', 四: 'jeudi', 五: 'vendredi', 六: 'samedi' };
const MON = ['', 'janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
const MONL = ['', 'janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

export const EXACT = {
  // 12-22 主页合并版（词条都放这一处）
  // 路线图 12 站的站名：要短，长了放不下
  '模型与格式': 'LLM et JSON', '上下文': 'Contexte', '检索 RAG': 'RAG', 'Agent 入门': 'Agents', '护栏与评委': 'Garde-fous', '选型与微调': 'RAG/LoRA', '服务上线': 'Déploiement', '拆解 Agent': "Dans l'agent", '用数字证明': 'Mesurer', '作品与求职': 'Démo, CV', '怎么选模型': 'Quel LLM ?', '模型怎么来': 'Origines',
  'AI 路线': 'Parcours IA', '下一件': 'Ensuite', '现在空着': 'Rien de prévu maintenant', '今天的安排都过了': 'La journée prévue est passée',
  '今天没有要勾的事': "Rien à cocher aujourd'hui", '未勾 · 已过': 'Passé, non coché', '实战': 'Projets', '头条': 'À la une',
  '点回现在': 'clic : maintenant', '学习路线读不懂：': 'Parcours illisible :', '最近 8 周：': '8 dernières semaines :',
  '没整理出来': 'Pas préparées', '还在整理': 'En préparation', '次训练 · 本周': 'séances · semaine', '大事': 'À retenir', '1 件过期没勾': '1 en retard', '错/100 词': 'fautes/100', '1 条新闻': '1 actu', '读不到近 4 周训练量': 'Volume des 4 dernières semaines illisible', '读不到健身记录，稍后会自动再试': 'Impossible de lire le sport, nouvel essai automatique bientôt', '读不到复习清单，稍后会自动再试': 'Impossible de lire la liste de révision, nouvel essai automatique bientôt',
  // 12-01 审核：法语入口、自评按钮
  "法语": "Français", "前沿": "Radar", "AI 前沿雷达": "Radar IA", "前沿雷达": "Radar IA", "读不到前沿雷达，稍后会自动再试": "Radar IA indisponible, nouvel essai automatique bientôt", "今天各领域都没有够格的": "Rien d'assez bon aujourd'hui", "过期": "Expiré", "这轮再来": "Encore ce tour-ci", 
  // 12-01 审核：主页手机清单、法语卡、单数
  "全部": "Tout", "后面没有要做的了": "Plus rien à faire ensuite", "法语每日练习": "Français du jour", "张卡片要练": "cartes à faire", "还没开口说法语": "Pas encore parlé français", "还没有练习卡片": "Pas encore de cartes", "今天没有要练的卡片": "Pas de carte aujourd'hui", "先填做了几次": "Indique d'abord le nombre de reps", "今天说了 1 个法语词": "1 mot français dit aujourd'hui", "今天说了 1 个词": "1 mot dit aujourd'hui", 
  // 12-01 审核：训练页
  "示范是相近动作": "Démo : exercice proche", "公斤/只": "kg/main", "先填重量（自重动作填 0）": "Indique la charge (0 au poids du corps)", "次数要在 0–100 之间": "Reps entre 0 et 100", "回到健身页": "Retour au sport", "撤销结束": "Annuler la fin", "没撤销成，再点一次": "Pas annulé, touche encore", "比上次重了": "Plus lourd que la dernière fois", "公斤总量": "kg soulevés", "今天练到：": "Travaillé aujourd'hui :", "还剩 1 组，确定结束？": "Encore 1 série, terminer quand même ?", 
  // 导航和页面名
  '今天': "Aujourd'hui", '本周计划': 'Planning de la semaine', '周计划': 'Semaine', '课程': 'Cours', '课程地图': 'Carte du cours',
  '健身记录': 'Sport', '开始训练': 'Commencer la séance', 'AI 学习': "Apprendre l'IA", '编码课': 'Cours de code', '上课': 'Leçon',
  '主页': 'Accueil', '← 主页': '← Accueil', '工作台': 'Workbench', '这一页': 'Cette page', '功能': 'Menu', '工具': 'Outils', '详情': 'Détails',
  // 弹窗和日程编辑
  '哪一天': 'Quel jour', '这一天的时间线': 'Chronologie du jour', '类型': 'Type', '关闭': 'Fermer', '步骤': 'Étapes', '当天': 'Ce jour-là',
  '为什么这样排': 'Pourquoi ce planning', '没改成，稍后再试': 'Pas modifié, réessaie plus tard',
  '✓ 已完成 · 点这里撤销': '✓ Fait · touche pour annuler', '做了什么、做到哪了（可不写）': "Ce que tu as fait, où tu en es (facultatif)",
  '备注': 'Note', '标记完成': 'Marquer comme fait', '没做 → 挪到明天同一时间': 'Pas fait → demain à la même heure',
  '改时间、改文字、删掉': "Changer l'heure, le texte, supprimer", '开始': 'Début', '结束': 'Fin', '做什么': 'Quoi',
  '保存': 'Enregistrer', '删掉这件': 'Supprimer', '做什么，比如：做完 TP2 的练习': 'Quoi ? ex. : finir les exercices du TP2',
  '加进日程': 'Ajouter au planning', '没加上': 'Pas ajouté', '加一件事': 'Ajouter un truc', '还没排': 'Pas encore planifié',
  '· 已完成': '· fait', '往下拖改结束时间': 'Tire vers le bas pour changer la fin', '没挪成': 'Pas déplacé', '已完成': 'Fait',
  // 对话框
  '问 Claude': 'Demander à Claude', '清空': 'Effacer', '比如：TP1 做完了 / 把健身挪到明天': "Ex. : j'ai fini le TP1 / mets le sport à demain",
  '说点什么': 'Dis quelque chose', '语音输入': 'Dicter', '发送': 'Envoyer', '没记上：': 'Pas noté :', '记了完成：': 'Noté comme fait :',
  '记了问题：': 'Question notée :', '没改成：': 'Pas modifié :', '改了日程：': 'Planning modifié :', '没标上：': 'Pas marqué :',
  '问题标成已解决': 'Question marquée comme résolue', '没打上勾：': 'Pas coché :', '复习打勾：': 'Révision cochée :',
  '取消打勾：': 'Décoché :', '记了健身：': 'Séance notée :', '重排了：': 'Replanifié :', '没有要挪的': 'Rien à déplacer',
  '今天放不下：': "Pas de place aujourd'hui :", '没撤销成：': 'Pas annulé :', '撤销了刚才的重排': "J'ai annulé le dernier replanning",
  '连不上工作台，稍后再试': 'Impossible de joindre le workbench, réessaie plus tard', '稍后再试': 'Réessaie plus tard',
  '撤销好了。': "C'est annulé.", '撤销': 'Annuler', '这周我注意到': "Cette semaine, j'ai remarqué", '好': 'OK', '不用': 'Non merci',
  '没记上，稍后再试': 'Pas noté, réessaie plus tard', '我记住了': "C'est noté", '这条已经不在了': "Ce point n'existe plus",
  '不对': "Non, c'est faux", '没删掉，稍后再试': 'Pas supprimé, réessaie plus tard', '原来：': 'Avant :', '知道了': 'Compris',
  '说说今天做了什么、哪里没懂，或者要挪哪件事。': "Dis-moi ce que tu as fait aujourd'hui, ce que tu n'as pas compris, ou ce qu'il faut déplacer.",
  '想一下……': 'Je réfléchis…', '没回上，稍后再试': 'Pas de réponse, réessaie plus tard', '等太久了，稍后再试': 'Trop long, réessaie plus tard',
  '麦克风被拦了。Claude 应用里的浏览器不让用麦克风，请在 Edge 里打开 http://127.0.0.1:8790 再试；已经在 Edge 里的话，点地址栏左边的图标，把「麦克风」改成「允许」，再刷新。':
    "Le micro est bloqué. Le navigateur de l'appli Claude n'autorise pas le micro : ouvre http://127.0.0.1:8790 dans Edge. Si tu es déjà dans Edge, clique sur l'icône à gauche de l'adresse, mets « Microphone » sur « Autoriser », puis recharge.",
  '这个浏览器不提供语音识别，请换 Edge 打开 http://127.0.0.1:8790。': 'Ce navigateur ne fait pas la reconnaissance vocale, ouvre http://127.0.0.1:8790 dans Edge.',
  '语音识别要联网，现在连不上它的服务。Edge 最稳；Chrome 有时也连不上。': "La reconnaissance vocale a besoin d'internet et son service ne répond pas. Edge est le plus fiable ; Chrome ne marche pas toujours.",
  '没找到麦克风，看看耳机或麦克风有没有插好、Windows 设置里有没有关掉。': "Pas de micro trouvé : vérifie qu'il est bien branché et pas coupé dans les paramètres Windows.",
  '没听到声音，再点一次话筒，靠近一点说。': "Je n'ai rien entendu, touche encore le micro et parle plus près.",
  '这个浏览器不支持中文语音识别，请换 Edge。': 'Ce navigateur ne reconnaît pas le chinois à l\'oral, passe sur Edge.',
  // 主页卡片和跳转
  '最长的一块': 'Plus gros bloc', '最长的空闲': 'Plus long temps libre', '胸': 'Pecs', '背': 'Dos', '肩': 'Épaules', '手臂': 'Bras', '腹': 'Abdos', '腿': 'Jambes', '最近 8 周': '8 dernières semaines', '下一次': 'Prochaine', '考试日期还没填': "Dates d'examen pas encore remplies", '先复习': 'Commencer par',
  '健身': 'Sport', '开始训练 →': 'Commencer la séance →', '去 AI 学习 →': "Aller à Apprendre l'IA →", '去学习 →': 'Aller apprendre →', '这周还要做': 'Reste à faire cette semaine', '整条路线': 'Parcours', '刷题': 'Algo', '底层视频': 'Vidéos', '项目实战': 'Projets', '未勾': 'À faire', '理论': 'Théorie', '第一次猜错多的课': 'Erreurs au 1er essai', '知识网': 'Réseau de notions', 'AI 学习路线': "Parcours d'apprentissage IA", '后面的课还没写好': 'Les leçons suivantes ne sont pas encore écrites',
  '日程': 'Planning', '现在': 'Maintenant', '今天的计划': 'Le plan du jour', '本周计划 →': 'Planning de la semaine →',
  '今天还没排，早上的定时任务跑完就有': "Pas encore planifié, ça arrive après la tâche du matin",
  '读不到今天的日程，稍后会自动再试': 'Impossible de lire le planning du jour, nouvel essai automatique bientôt',
  '今天的都做完了': "Tout est fait pour aujourd'hui", '还剩': 'Reste', '撤销完成：': 'Décocher :', '标记完成：': 'Marqué fait :',
  '进行中 · 还剩': 'En cours · reste', '后开始': 'avant le début', '没打勾': 'Pas coché',
  '刚做完什么？记一笔，回车保存': 'Tu viens de finir quoi ? Note-le, Entrée pour enregistrer', '记一笔': 'Noter',
  '今天做了什么': "Ce que j'ai fait aujourd'hui", '没弄懂': 'Pas compris', '完成': 'Fait', '今天几点记的': 'Noté à quelle heure',
  '还没记。点开记一笔': 'Rien de noté. Ouvre pour noter', 'Claude 记的': 'Noté par Claude',
  '今天还没记。上面点一件的圆圈打勾，或者在这里随手记一笔。': "Rien de noté aujourd'hui. Coche le rond d'une tâche au-dessus, ou note un truc ici.",
  '← 返回列表': '← Retour à la liste', '发生了什么': "Ce qui s'est passé", '为什么重要': "Pourquoi c'est important",
  '对学 AI 的人意味着什么': "Ce que ça change pour qui apprend l'IA", '来源': 'Source',
  '本周大事': 'Les news de la semaine',
  '读不到本周 AI 动态，稍后会自动再试': 'Impossible de lire les news IA, nouvel essai automatique bientôt',
  '本周的还在整理，约 1 分钟。': 'Celles de cette semaine arrivent, environ 1 min.', '本周的没整理出来：': "Celles de cette semaine n'ont pas pu être préparées :",
  '没整理出来：': 'Pas pu préparer :', '还没有': "Rien pour l'instant", '重新整理': 'Refaire',
  '重新整理会再花一次 API 额度（几美分），确定吗？': "Refaire coûte encore un peu d'API (quelques centimes), tu es sûr ?",
  '最近 7 天': '7 derniers jours', '本周': 'Cette semaine', '这 7 天每天几件': 'Tâches par jour sur 7 jours',
  '没整理出来，点开看原因': 'Pas pu préparer, ouvre pour voir pourquoi',
  // 测试模式和版本
  '测试模式': 'Mode test', '已合并、还没重启': 'Fusionné, pas encore redémarré', '后端代码改了、还没重启': 'Code modifié, pas encore redémarré',
  '测试模式下不连外网': "Mode test : pas d'accès à internet", '测试模式下不改测试目录以外的文件': 'Mode test : aucun fichier modifié hors du dossier de test', '测试模式下不启动别的程序': 'Mode test : aucun autre programme lancé',
  // 同步状态
  '已断开': 'déconnecté', '读取': 'Lecture', '读取失败': 'échec de lecture', '实时': 'en direct', '已读取': 'Lu',
  '读取中': 'lecture…', '上次读取成功：': 'Dernière lecture réussie :', '还没读到过': 'Jamais lu',
  '课': 'Cours', '习惯': 'Habitude', '项目': 'Projet', '可选': 'Facultatif', '生活': 'Vie', '其他': 'Autre',
  '读不到': 'Impossible de lire', '，稍后会自动再试': ', nouvel essai automatique bientôt',
  '没保存成功，请稍后再试': 'Pas enregistré, réessaie plus tard',
  '保存没有回音，可能已经存上了。先刷新页面看看，再决定要不要重记': "Pas de réponse, c'est peut-être déjà enregistré. Recharge la page pour vérifier avant de recommencer",
  // 健身
  '胸大肌': 'Pectoraux', '背部（背阔肌等）': 'Dos (grand dorsal…)', '三角肌前束': 'Deltoïde antérieur', '三角肌中束': 'Deltoïde moyen',
  '三角肌后束': 'Deltoïde postérieur', '肱二头肌': 'Biceps', '肱肌': 'Brachial', '前臂（肱桡肌）': 'Avant-bras', '肱三头肌': 'Triceps',
  '腹直肌': 'Abdos', '腹斜肌': 'Obliques', '股四头肌': 'Quadriceps', '腘绳肌（大腿后侧）': 'Ischio-jambiers', '臀大肌': 'Fessiers',
  '小腿（腓肠肌）': 'Mollets', '背面': 'Vue de dos', '正面': 'Vue de face',
  '动作单没读到，点「开始训练」看': 'Programme non lu, touche « Commencer la séance »',
  '这天的动作单到时候再排（看前面几次练没练），点「开始训练」看当天的': "Le programme de ce jour sera fait le moment venu ; touche « Commencer la séance » pour voir celui du jour",
  '· 第一次先试出重量': "· 1re fois : trouve d'abord la charge", '热身：': 'Échauffement :', '怎么算做完': "C'est fini quand",
  '健身数据': 'Données sport', '这周没有排健身': 'Pas de sport prévu cette semaine', '减量周': 'Semaine allégée',
  '本周第': 'Cette semaine, séance n°', '个动作': 'exercices', '还有 1 个动作': 'Encore 1 exercice', '块主练肌肉': 'muscles principaux',
  '第一次做的动作：选一个能做到目标次数、还留 2 次力气的重量': 'Nouvel exercice : choisis une charge qui permet les reps visées en gardant 2 reps en réserve',
  '已好了，恢复': "C'est guéri, je reprends", '先不练：': 'En pause :', '（连续两次痛）': '(douleur deux fois de suite)',
  '▶ 看示范': '▶ Voir la démo', '主练': 'Principal', '辅助': 'Secondaire', '确定，店里没有': "Oui, la salle n'en a pas", '算了': 'Laisse tomber',
  '之后会自动换成别的动作，这个动作不再排进来。': 'Il sera remplacé automatiquement et ne sera plus programmé.',
  '组 ×': 'séries ×', '力竭': "à l'échec", '每边 12 次': '12 / côté', '找重量': 'À tester', '自重': 'Poids du corps', '店里没有': 'Pas à la salle', '近似动作': 'Exercice proche',
  '已经练完了 · 补记一次': 'Déjà fait · noter après coup', '记录这次训练 ·': 'Noter cette séance ·', '次数': 'Reps', '疼': 'Douleur',
  '保存这次训练': 'Enregistrer la séance', '先不记': 'Pas maintenant', '放弃': 'Abandonner', '继续填': 'Continuer',
  '重量（自重动作填 0）': 'Charge (0 pour le poids du corps)', '正在保存…': 'Enregistrement…',
  '最近 4 周每肌群组数（连带 0.5 组）': 'Séries par muscle sur 4 semaines (secondaire = 0,5)', '近 4 周每肌群组数': 'Séries par muscle · 4 sem.', '还没有记录': "Rien de noté pour l'instant",
  '这不是医疗建议。哪里刺痛或关节痛就停，连续两次同一处痛请看医生或理疗师。': "Ce n'est pas un avis médical. Arrête en cas de douleur vive ou aux articulations ; si ça fait mal au même endroit deux fois de suite, va voir un médecin ou un kiné.",
  '今天的训练': 'La séance du jour', '组间休息': 'Repos entre séries', '结束姿势': 'Position finale', '起始姿势': 'Position de départ',
  '休息': 'Repos', '+30 秒': '+30 s', '跳过休息': 'Passer le repos', '下一组：': 'Série suivante :', '▶ 看视频': '▶ Voir la vidéo',
  '示范方式': 'Type de démo', '视频': 'Vidéo', '照片': 'Photo', '目标': 'Objectif', '· 第一次：先试出重量': "· 1re fois : trouve d'abord la charge",
  '公斤': 'kg', '次': 'reps', '做完了': 'Fini', '这组有刺痛': 'Douleur vive sur cette série', '这个动作做完了': 'Exercice terminé',
  '完成这一组': 'Valider la série', '还没有记任何一组': 'Aucune série notée',
  '保存没有回音，可能已经存上了。先去「健身记录」看看，再决定要不要重存': "Pas de réponse, c'est peut-être déjà enregistré. Regarde d'abord dans « Sport » avant de recommencer",
  '组做完': 'séries faites', '动作进度': 'Avancement', '今天的动作单': 'Programme du jour',
  '全部做完 · 保存这次训练': 'Tout est fait · enregistrer la séance', '提前结束 · 保存已做的组': 'Finir plus tôt · enregistrer les séries faites',
  // AI 学习
  '流程图没画出来（可能没联网），先看文字版：': "Le schéma ne s'affiche pas (pas d'internet ?), voici la version texte :",
  '← 回网状图': '← Retour au graphe', '工作台实战': 'Workbench en pratique', 'AI 原理与编排': "Principes et orchestration de l'IA", '· 已过关': '· réussi',
  '去训练地图打怪 →': "Aller combattre sur la carte d'entraînement →", '你要做的判断': 'Ce que tu dois juger',
  '图文讲解': 'Explication en images', '② 图文讲解': '② Explication en images', '展开看文字版': 'Voir la version texte', '展开看流程图': 'Voir le schéma',
  '讲给十岁的你': 'Expliqué comme à tes 10 ans', '流程图': 'Schéma', 'AI 替你做了什么': "Ce que l'IA fait pour toi",
  'AI 常在哪跑偏': "Où l'IA se trompe souvent", '有空再看视频': 'Vidéo, si tu as le temps', '跟着做': 'À toi de faire', '跟着 Claude 搭工作台': 'Construire le workbench avec Claude', '搭建过程': 'Construction', '视频片段': 'Extrait vidéo',
  '没时间就跳过，上面的讲解已经够过关。': "Pas le temps ? Saute, l'explication au-dessus suffit.", '过关题': 'Quiz',
  '上一步': 'Étape précédente', '这一课的几块': 'Les parties de la leçon',
  '· 再答一次': '· réessaie', '下一题': 'Question suivante', '看结果': 'Voir le résultat', '对。': 'Juste.', '不对。': 'Faux.',
  '全对了。这课已经记进学习记录，这次不再记。': 'Tout juste. Leçon déjà dans ton suivi, pas notée une 2e fois.',
  '在记……': "J'enregistre…", '没记上，等一下再试': 'Pas noté, réessaie dans un instant', '过关了，已记进学习记录。': 'Réussi, noté dans ton suivi.',
  '第一次就全对。': 'Tout juste du premier coup.', '再点一次过关': 'Touche encore pour valider', '知识网状图 · 讲解 →': 'Graphe des notions · explications →',
  '训练地图': "Carte d'entraînement", '刷新': 'Actualiser', '进度在别处更新了 ·': 'Progression mise à jour ailleurs ·',
  '打开训练地图': "Ouvrir la carte d'entraînement", '网状图读不出来：': 'Impossible de lire le graphe :', '学完能干嘛': 'À quoi ça sert',
  'AI 学习网状图': "Graphe d'apprentissage de l'IA", '◆ 里程碑 · 实线＝先学 · 点线＝学完还会用到': '◆ Étape · trait plein = avant · pointillé = resservira',
  '点一个点，看它是什么、先学什么、学完能干嘛、和哪些连着。': "Touche un point pour voir ce que c'est, ce qu'il faut avant, à quoi ça sert et à quoi c'est relié.",
  '里程碑': 'Étape', '已点亮': 'Allumée', '这一组学完了': 'Ce groupe est fini', '还没点亮': 'Pas encore allumée', '是什么': "C'est quoi",
  '学完能做什么': 'Ce que tu sauras faire', '先要学': 'À apprendre avant', '从这里开始，不用先学别的': 'On commence ici, rien avant',
  '学完接着': 'Ensuite', '这是终点': "C'est la fin du parcours", '还会用到它的地方': 'Où ça resservira', '包含哪几课': 'Les leçons dedans',
  '原理编排': 'Principes', '已经会了': 'Déjà acquis', '还没有学完的一组': 'Aucun groupe terminé pour l’instant', '正在学': 'En cours', '再动手改一个现成的小文件：文件已经是这一课该有的样子，不用先做完上一课。': 'Ensuite, modifie un petit fichier tout prêt : il est déjà au bon stade pour cette leçon, pas besoin d’avoir fini la précédente.', '选做：自己从零搭一个': 'En option : tout construire toi-même', '卡住了？讲给我听': 'Bloqué ? Explique-moi', '做对过': 'réussi', '动手练习': 'Pratique', '每个练习只改一两行：先照步骤改文件，保存，再点「检查我改对了没」。改乱了就点「恢复原样」重来。': 'Chaque exercice ne change qu’une ou deux lignes : modifie le fichier en suivant les étapes, enregistre, puis clique sur « Vérifier ». Si tu t’es perdu, clique sur « Remettre à l’original ».', '练习场文件夹还是空的': 'Le dossier d’exercices est encore vide', '打开': 'Ouvrir', '检查我改对了没': 'Vérifier', '正在检查…': 'Vérification…', '检查没跑起来，稍后再试': 'La vérification n’a pas pu tourner, réessaie plus tard', '改对了，这一关过了': 'C’est juste, niveau réussi', '看完整输出': 'Voir la sortie complète', '报错说：': 'L’erreur dit :', '（没有单独的报错行，看下面完整输出）': '(pas de ligne d’erreur à part, regarde la sortie complète)', '恢复原样': 'Remettre à l’original', '再点一次，改过的会被换回原样': 'Clique encore : tes modifications seront annulées', '已经换回原样，编辑器里重新打开一下文件': 'Remis à l’original, rouvre le fichier dans l’éditeur', '没恢复成，稍后再试': 'Pas pu remettre à l’original, réessaie plus tard', '这个练习对应的那一课 →': 'La leçon liée à cet exercice →', '没打开：只有在电脑上能直接打开文件': 'Pas ouvert : on ne peut ouvrir le fichier que sur l’ordinateur', '动手练习 →': 'Exercices pratiques →', '器械被占？换一个动作': 'Machine prise ? Changer d’exercice', '换回原来的': 'revenir à l’original', '第一次，先试重量': 'première fois, teste la charge', '没有同部位的替代动作': 'Pas d’exercice de remplacement pour ce muscle', '拖动转一转，指到点上看名字': 'Fais tourner, survole un point pour voir son nom',
  // 主页表盘（11-28）
  '学完': 'Maîtrisé', '学了一部分': 'Entamé', '还没开始': 'Pas commencé', '次训练': 'séances', '条规则要练': 'règles à revoir', '圆环': 'Anneaux', '新闻': 'Actus', '条新闻': 'actus', '必做': 'Nécessaires',
  '读不到网状图，稍后会自动再试': 'Graphe illisible, nouvel essai automatique bientôt',
  '学习路线 · 下一步': 'Parcours · étape suivante', '路线走完了': 'Parcours terminé', '去上这一课 →': 'Faire cette leçon →', '去做这个项目 →': 'Faire ce projet →',
  '下一课：': 'Leçon suivante :', '都学完了，可以回去复习': 'Tout est fait, tu peux réviser', '去学这一课': 'Faire cette leçon',
  '回看第一课': 'Revoir la 1re leçon', '先看这一课的讲解': "Lis d'abord l'explication",
  // 课程
  '已考完': 'Examen passé', '今天考试': 'Examen aujourd\'hui', '还有': 'Encore', '天': 'jours', '复习进度': 'Progression des révisions',
  '打开笔记 ↗': 'Ouvrir la note ↗', '已写入笔记 ✓': 'Écrit dans la note ✓', '刚才那一勾没存上，请再勾一次': "Cette case n'a pas été enregistrée, coche-la encore",
  '没保存成功，已撤回这一勾': 'Pas enregistré, case décochée', '没保存成功，已按文件里的内容恢复': 'Pas enregistré, remis comme dans le fichier',
  '文件刚被改过': 'Le fichier vient de changer', '文件刚被改过，已按最新内容刷新。': "Le fichier vient de changer, j'ai rechargé la dernière version.",
  '收起': 'Réduire', '在学的课': 'Cours en cours', '门课': 'cours', '章': 'chapitres', '复习清单': 'Liste de révision',
  '还没有复习清单': 'Pas encore de liste de révision', '关': 'niveaux', '学习地图': "Carte d'apprentissage", '最近的考试': 'Prochains examens',
  '天后': 'jours', '考试日期还没填，填进复习清单就会倒计时': "Date d'examen pas remplie ; mets-la dans la liste de révision pour le compte à rebours",
  '没写权重': 'Pas de poids', '今天考': "Examen aujourd'hui", '复习': 'Révision', '学习地图待课件': 'Carte à venir',
  '清单全部做完': 'Liste terminée', '项目没有复习清单，也不做学习地图': 'Les projets n’ont ni liste ni carte',
  '进学习地图 →': 'Voir la carte →', '学习地图：': 'Carte :', '没读到 课程权重.md，先按有清单的课列出来': '课程权重.md introuvable, je liste les cours qui ont une liste',
  '这门还没有复习清单': "Ce cours n'a pas encore de liste de révision", '考试日期还没填，填好后这里会倒计时': "Date d'examen pas remplie ; le compte à rebours s'affichera ici",
  '进入': 'Entrer', '还没弄懂的问题': 'Questions pas encore comprises',
  '在知识库里问 AI 时，没弄懂的会记到这里。': "Ce que tu n'as pas compris en parlant à l'IA est noté ici.", '弄懂了': 'Compris',
  // 法语纠错复习
  '法语纠错复习': 'Mes fautes à revoir', '法语错题': 'Mes fautes', '最近一次': 'Les dernières', '第 1、3、7 天': 'J+1 · J+3 · J+7',
  '纠错本里还没有': "Rien dans le carnet pour l'instant", '读不到纠错本，稍后会自动再试': 'Impossible de lire le carnet, nouvel essai automatique bientôt',
  '先自己改一遍，再点开看答案，看完点「复习过了」': "Corrige d'abord dans ta tête, touche pour voir la réponse, puis « Revu »",
  '这几天没有要复习的，先看看今天的。先自己改一遍，再点开看答案，看完点「复习过了」': "Rien à revoir ces jours-ci, voici celles d'aujourd'hui. Corrige d'abord dans ta tête, touche pour voir la réponse, puis « Revu »",
  '复习过了': 'Revu', '已复习': 'Revu', '没记上，再点一次': 'Pas noté, réessaie',
  // 11-26：按规则复习、整段话窗口、进步页
  "今天要练的规则": "À revoir aujourd'hui", "条规则": "règles", "说 « on révise » 就开始复习": "Dis « on révise » pour commencer", "今天没有要练的规则": "Rien à revoir aujourd'hui", "看进步 →": "Voir mes progrès →", "错在哪": "Tes fautes", "年轻法国人会这么说": "Un jeune Français dirait", "这段复习完了": "Ce message est revu", "已看完": "Revu", "以前的单句": "Anciennes fautes", "先自己想怎么改，再点开看答案": "Cherche d'abord la correction, puis touche pour voir la réponse", "这几天没有要重看的，先看看今天的。先自己想怎么改，再点开看答案": "Rien à relire ces jours-ci, voici ceux d'aujourd'hui. Cherche d'abord la correction, puis touche pour voir la réponse", "现在没有要重看的": "Rien à relire pour le moment", "昨天": "Hier", "法语进步": "Mes progrès en français", "错误率": "Taux de fautes", "个错 / 100 词": "fautes / 100 mots", "和前 7 天一样": "Pareil que les 7 jours d'avant", "还没有字数，从今天开始记": "Pas encore de comptage de mots, ça commence aujourd'hui", "每天每 100 词错几个": "Fautes pour 100 mots, par jour", "最近 30 天": "30 derniers jours", "没有柱子的日子：那天还没记字数或者没说法语": "Pas de barre : pas de comptage de mots ce jour-là, ou pas de français", "规则": "Règle", "总次数": "Total", "最近 4 周": "4 dernières semaines", "状态": "État", "下次复习": "Prochaine révision", "还没有学会的规则，继续练": "Aucune règle acquise pour l'instant, continue", "读不到法语数据，稍后会自动再试": "Impossible de lire tes données de français, nouvel essai automatique bientôt", "点开一条看你说错的句子": "Touche une règle pour voir tes phrases", "全部规则": "Toutes les règles", "近 4 周": "4 semaines", "课的时间是老师定的，不能挪": "Horaire fixé par le prof : on ne le déplace pas", "课的时间是老师定的，不能挪也不能删": "Horaire fixé par le prof : impossible de le déplacer ou de le supprimer",
  // 本周计划
  '本周完成': 'Fait cette semaine', '件做完': 'faites', '这周的都做完了': 'Tout est fait cette semaine', '时间花在哪': 'Où passe le temps',
  '小时排了事': 'h planifiées', '件': 'tâches', '条': 'notes', '句': 'fautes', '调整布局': 'Réorganiser', '好了': 'Terminé', '恢复默认': 'Par défaut', '小卡': 'Petite', '中卡': 'Moyenne', '整行': 'Pleine', '藏起来': 'Masquer', '显示': 'Afficher', '往前挪': 'Avancer', '往后挪': 'Reculer', '拖动换位置': 'Glisser pour déplacer', '没存上，稍后再试': 'Pas enregistré, réessaie plus tard', '拖动或用箭头换位置，选大小，不用的可以藏起来': 'Glisse ou utilise les flèches, choisis la taille, masque ce qui ne sert pas', '组': 'séries', '每天排了多少': 'Temps planifié par jour', '本周概览': 'Aperçu de la semaine', '+ 加一件': '+ Ajouter', '按天': 'Jour',
  '拖动挪时间 · 拖底边改长短 · 双击空白加一件': 'Glisse pour déplacer · tire le bas pour la durée · double-clic sur le vide pour ajouter',
  // 学习页（11-28）
  '学习': 'Apprendre', '小时': 'h', '分': 'min', '分钟': 'min', '级': 'niveaux', '先猜输出再看讲解': 'Deviner, puis vérifier', '没有视频就跳过': 'Pas de vidéo, on saute', '视频片段': 'Extrait vidéo', '讲给十岁的你 + 流程图': 'Expliqué simplement + schéma', '练习场里做': 'Dans le bac à sable', '这周没有安排': 'Rien de prévu cette semaine', '← 学习': '← Apprendre', '可选：动手练': 'Facultatif : pratiquer', '做不做都不影响过关，做对了算进编码能力': 'Facultatif pour valider la leçon ; une réussite compte dans le niveau en code', '编码': 'Code', '原理': 'Théorie', '面试': 'Entretien', '看视频': 'Regarder la vidéo', '先猜后看': 'Deviner puis voir', '做实验': 'Faire les exercices', '读讲解': "Lire l'explication", '还没写好': 'Pas encore écrite', '全部课': 'Toutes les leçons', '读不到课程目录，稍后会自动再试': 'Impossible de lire la liste des leçons, nouvel essai automatique bientôt', '读不到学习路线，稍后会自动再试': 'Impossible de lire le parcours, nouvel essai automatique bientôt', '下一步': 'Prochaine étape', '剩下的课还没写好': 'Les leçons suivantes ne sont pas encore écrites', '还没写好的：': 'Pas encore écrites :', '开始 →': 'Commencer →', '做完了 ✓': "C'est fait ✓", '这周': 'Cette semaine', '这周要做的': 'À faire cette semaine', '8 周': '8 semaines', '到': "jusqu'au", '下周': 'Semaine prochaine', '编码能力': 'Niveau en code', '看编码课全部各级': 'Voir tous les niveaux de code', 'Wayfinder 这周要长出的': 'Au programme de Wayfinder cette semaine', '这周没有 Wayfinder 的步': "Pas d'étape Wayfinder cette semaine", '没打上勾，稍后再试': 'Pas coché, réessaie plus tard', '面试题型': "Question d'entretien", '工作台这周要做的': 'Au programme du workbench cette semaine', '这周没有项目的步': "Pas d'étape projet cette semaine", '这一步的实验还没写好，写好了会自动出现在学习页。': "L'exercice de cette étape n'est pas encore écrit ; il apparaîtra tout seul dans Apprendre.", '点「打开」在电脑上改文件，保存后点「检查」。检查用的是假模型，不联网、不花钱；没过的话 AI 老师会一步步带你改。做对了，学习页上这一步自动打勾。': "Clique « Ouvrir » pour modifier le fichier sur l'ordi, enregistre, puis « Vérifier ». La vérification utilise un faux modèle : pas de réseau, rien à payer. Si ça ne passe pas, le prof IA te guide pas à pas. Une fois réussi, l'étape se coche toute seule dans Apprendre.", '这一步做完了，学习页上已经打勾。': "Étape terminée, elle est cochée dans Apprendre.",
  // 编码课路线页（11-28 体检）
  '往下走 ↓': 'On continue ↓',
  '三段路线': 'Trois étapes', '这个项目': 'Ce projet', '动手做': 'À toi de faire', '该重写的实验': 'Exos à refaire',
  'Python 编码路线': 'Parcours Python', '级学完': 'niveaux finis', '课过关': 'leçons validées', '接着学': 'On continue',
  'AI 岗位线': 'Métiers de l’IA', '没开始': 'Pas commencé', '先猜后看过了': 'Quiz fait', '过关': 'Validé',

  // 11-29 健身能改计划、法语「复习了」
  "还是想练？选一天，就今天练": "Tu veux quand même t’entraîner ? Choisis un jour, ce sera aujourd’hui", "调整": "Ajuster", "换一个动作": "Changer d’exercice", "没有同部位的替代": "Pas d’autre exercice pour ce muscle", "不跳过了": "Ne plus sauter", "放回今天的计划": "Le remettre dans la séance", "这次跳过": "Sauter cette fois", "计划不变，只是这次不做": "Le programme ne change pas, juste pas aujourd’hui", "加一组": "Une série de plus", "少一组": "Une série de moins", "至少 1 组": "Au moins 1 série", "确定？再点一次": "Sûr ? Touche encore une fois", "记下了：下次起换成别的动作": "Noté : un autre exercice sera prévu à la place", "原计划": "Prévu", "换回原来的": "Revenir à l’exercice prévu", "没练过：先用轻一点的重量试": "Jamais fait : commence plus léger", "只改这一次，计划本身不变；记录里会写「计划 → 实际」": "Seulement cette fois, le programme reste le même ; le journal notera « prévu → fait »", "今天练哪一天": "Quel jour du programme aujourd’hui", "已经记了组：先保存这次，再换别的一天": "Des séries sont déjà notées : enregistre d’abord, puis change de jour", "只改今天；下次接着从你练的这天往后轮": "Seulement aujourd’hui ; la suite repart du jour que tu fais", "不限时间": "Pas de limite", "今天有多少时间": "Combien de temps aujourd’hui", "换一天练": "Changer de jour", "时间不够": "Pas le temps", "时间不够，这次不做": "Pas le temps, sauté cette fois", "撤销上一组": "Annuler la dernière série", "−15 秒": "−15 s", "+15 秒": "+15 s", "哑铃": "Haltères", "龙门架": "Poulie", "史密斯架": "Smith machine", "哪一项这次没做，次数空着就行；换了动作在名字旁边选": "Un exercice pas fait ? Laisse les reps vides ; un exercice changé, choisis-le à côté du nom", "照计划": "Comme prévu", "法语复习": "Révision de français", "先看中文，自己想法语怎么说，再点开看": "Lis le chinois, cherche comment le dire en français, puis ouvre", "今天的都复习完了": "Tout est révisé pour aujourd’hui", "复习了": "Révisé", "已复习": "Révisé ✓", "我用中文说的": "Ce que j’ai dit en chinois", "想好了，看法语怎么说": "Prêt, voir en français",
  // 11-29 健身两页重做（样稿方案 1）：一组 A/B 叫「项 / bloc」，动作叫 exercice
  '本周加练': 'Séance en plus', '项': 'blocs', '块肌肉': 'muscles', '已经练完了？补记一次': 'Déjà fait ? Noter après coup', '今天要练': 'Au programme',
  '热身': 'Échauffement', '看示范': 'Voir la démo', '本周练完了': 'Semaine bouclée', '还想练？': 'Encore envie ?', '选一天，就今天练': 'choisis un jour, ce sera aujourd’hui',
  // 11-29 减脂目标（健身页目标卡、今天四个环、主页健身格）
  '起点体重要比目标中间值重': 'Le poids de départ doit être au-dessus du milieu de l\'objectif', '不能记以后的体重': 'Impossible de noter un poids à une date future', '睡得少：重量不加': 'Peu dormi : on n\'augmente pas la charge', '还没设目标，不知道一瓶多少毫升': 'Pas encore d\'objectif : taille de la bouteille inconnue', '在计划线上': 'Sur la courbe prévue', '比计划快': 'En avance sur le plan', '比计划慢': 'En retard sur le plan', '数据还不够': 'Pas encore assez de données', '已减': 'Perdu', '多了': 'Pris', '男': 'Homme', '女': 'Femme', '性别': 'Sexe', '起点体重': 'Poids de départ', '起点日期': 'Date de départ', '目标下限': 'Objectif bas', '目标上限': 'Objectif haut', '期限': 'Échéance', '身高': 'Taille', '年龄': 'Âge', '岁': 'ans', '一瓶水': 'Une bouteille', '保存目标': 'Enregistrer l\'objectif', '目标下限不能比上限大': 'L\'objectif bas ne peut pas dépasser l\'objectif haut', '期限要在起点之后': 'L\'échéance doit être après le départ', '目标存好了': 'Objectif enregistré', '计划': 'Plan', '称重': 'Pesée', '再称一次就能连成线': 'Encore une pesée et la courbe se trace', '还没称过体重：称一次，点就落在计划线旁边': 'Pas encore de pesée : pèse-toi une fois, le point se place à côté de la courbe prévue', '该称体重了': 'C\'est l\'heure de la pesée', '记体重': 'Noter le poids', '记下': 'Noter', '记下了': 'Noté', '体重 kg': 'Poids en kg', '称的日期': 'Date de la pesée', '设个减脂目标': 'Fixer un objectif de perte de poids', '填好起点和目标，之后每周称一次体重，点会画在计划线上。点保存才记下。': 'Remplis le départ et l\'objectif, puis pèse-toi une fois par semaine : chaque point se place sur la courbe prévue. Rien n\'est noté avant « Enregistrer ».', '改目标': 'Modifier l\'objectif', '体重：还没称过': 'Poids : aucune pesée', '还没称': 'Pas de pesée', '训练': 'Séance', '活动': 'Activité', '睡眠': 'Sommeil', '喝水': 'Eau', '休息日': 'Jour de repos', '练完了': 'Faite', '今天要练': 'Prévue aujourd\'hui', '还没有数据': 'Pas de données', '今天离目标又近了一步': 'Un pas de plus vers l\'objectif aujourd\'hui', '还没有 Apple Watch 数据': 'Pas encore de données de l\'Apple Watch', '+1 瓶': '+1 bouteille', '热量': 'Calories', '蛋白质': 'Protéines', '按一周练三次估每天消耗（估算）': 'Dépense estimée sur 3 séances par semaine (estimation)', '今天练，多喝 500 ml': 'Séance aujourd\'hui : 500 ml d\'eau en plus', '喝了一瓶水': 'J\'ai bu une bouteille', '没记上': 'Pas noté',
  '每块肌肉每周几组': 'Séries par muscle et par semaine', '近 4 周平均': 'moy. sur 4 semaines', '要补练': 'à reprendre',
  '每肌群组数': 'Séries/muscle', '补记': 'Noter après', // 11-29 晚 健身页一屏：训练卡底下那排小入口
  '状态好': 'En forme', '一般': 'Moyen', '累': 'Fatigué', '上次练完说累，今天每项少做一组，重量不加': "Fatigué après la dernière séance : une série de moins par exercice aujourd'hui, sans monter les charges", // 12-12 练完反馈
  '调整这个动作': 'Ajuster cet exercice', '第一次：先试出重量': "1re fois : trouve d'abord la charge", '原计划：': 'Prévu :', '← 调整': '← Ajuster',
  '现在 1 组': '1 série pour l’instant', '记录这次训练': 'Noter cette séance', '已做的 1 组照样记': 'La série faite reste notée', // 单数单独写，模板只会写复数
  "满了": "Bouclé", "四个环": "Les 4 anneaux", "个环满了": "anneaux bouclés", "日程里排了健身的日子，练完一次就满；没排就是休息日，直接算满": "Sport au planning : une séance et c'est bouclé. Rien de prévu = jour de repos, bouclé d'office", "Apple Watch 记的活动消耗，目标跟手表上的活动目标走": "Calories actives de l'Apple Watch ; l'objectif suit celui de la montre", "昨晚睡了多久，从 Apple Watch 读": "Ta nuit, lue sur l'Apple Watch", "点「+1 瓶」记一瓶；练的日子多喝 500 ml": "Touche « +1 bouteille » pour en noter une ; les jours de sport, 500 ml en plus", "今天的四个环": "Tes 4 anneaux du jour", "吃多少、喝多少": "Manger et boire", "动作单": "Exos", "还想练就在下面选一天": "Encore envie ? Choisis un jour en bas", "+ 称重": "+ Pesée", "历次称重": "Toutes les pesées", "还没称过体重": "Pas encore de pesée", "体重目标": "Objectif poids", "设目标": "Fixer l'objectif", "先定个目标": "D'abord, un objectif", "定了目标，这里每天有四个环（训练、活动、睡眠、喝水）和热量、蛋白质目标；每周称一次体重，画在计划线上。": "Avec un objectif, tu as ici tes 4 anneaux du jour (séance, activité, sommeil, eau) et tes cibles calories et protéines ; pèse-toi une fois par semaine, ça se place sur la courbe prévue.", "读不到健身数据，稍后会自动再试": "Impossible de lire tes données de sport, nouvel essai automatique bientôt", "读不到体重和今天的环，稍后会自动再试": "Impossible de lire le poids et les anneaux, nouvel essai automatique bientôt", // 11-29 健身页第二版：表盘、体重目标卡、五分化
  '换一天': "Autre jour", '选一天': "Choisir", '选一天练': "Choisis ton jour", '称第 2 次后出曲线': "Courbe dès la 2e pesée", '上次称重': "Dernière pesée", '离目标还差': "Encore à perdre", '本周练了几次': "Séances cette semaine", '胸 + 腹': "Pecs + abdos", '少胸 + 肩 + 三头': "Pecs léger + épaules + triceps", '背 + 二头': "Dos + biceps", '肩 + 三头 + 腹': "Épaules + triceps + abdos", '上肢泵感日': "Haut du corps, pump", '背 + 二头 + 肩强化': "Dos + biceps + épaules", '推（胸 + 三头）': "Poussée (pecs + triceps)", '拉（背 + 二头）': "Tirage (dos + biceps)", '手臂 + 核心': "Bras + gainage", // 11-29 审查 & 12-04 背肩手臂专项 & 通用模板
  // 11-30 审查：手机短标题、待译清单里刷到的界面字
  '每周组数': 'Volume', '地图': 'Cartes', '考试': 'Exam', '另有 1 个项目': 'plus 1 projet', '训练地图练习': "Exos de la carte d'entraînement",
  '读不到这一页，稍后会自动再试': 'Impossible de lire cette page, nouvel essai automatique bientôt',
  '按 Apple Watch 近 7 天活动估每天消耗': "Dépense estimée d'après l'activité Apple Watch des 7 derniers jours",
  '每题自己写一个小函数（fonction）：照步骤写，保存，再点「检查我改对了没」。卡住了就点「卡住了」，一次多给一层帮助。': "Pour chaque exo, écris une petite fonction : suis les étapes, enregistre, puis clique « Vérifier ». Bloqué ? Clique « Je bloque », tu auras un indice de plus à chaque fois.",
  // 11-30 健身页画廊液态玻璃：黑色行动卡、今天卡、手机标题行
  // 11-30 健身页体重卡、肌肉卡
  '体重': 'Poids', '肌肉': 'Muscles', '还差': 'encore', '计划起点': 'Départ du plan', '到目标了': 'Objectif atteint', '该补了': 'à reprendre',
  '胸肌': 'Pectoraux', '二头肌': 'Biceps', '三头肌': 'Triceps', '腘绳肌': 'Ischios', '臀肌': 'Fessiers', '小腿': 'Mollets', '腹肌': 'Abdos', '前臂': 'Avant-bras',
  '肩前束': 'Épaules ant.', '肩中束': 'Épaules moy.', '肩后束': 'Épaules post.', '有 1 组填了还没保存，确定放弃？': '1 série remplie mais pas enregistrée, tu abandonnes ?', // 单数单独写
  '每周几组': 'séries par semaine', '近 4 周没练到': 'Pas travaillé ces 4 dernières semaines', '恢复练这块': 'Reprendre ce muscle', '还没练': 'Prévue',
  '下一次训练': 'Prochaine séance', '明天': 'Demain', '开练': 'Démarrer', '还没设目标': 'Pas encore d’objectif', '稍后会自动再试': 'Nouvel essai automatique bientôt',
  // 11-30 健身页 D2（身体卡、睡眠步数小卡、体重条）
  "身体": "Corps", "颜色 = 近 4 周每周几组": "Couleur = séries par semaine (moy. 4 sem.)", "昨晚": "Cette nuit", "下次练": "prochaine", "黑线 = 下次要练": "Trait noir = prochaine séance", "少": "Peu", "组/周": "séries/sem.", "近 7 晚": "7 dernières nuits", "近 7 天": "7 derniers jours", "平均": "moyenne", "今": "auj.", "步数": "Pas", "该称了": "À peser", "上次": "Dernière", "没数据": "Pas de données", "撤销一瓶": "Annuler une bouteille", "撤销了一瓶": "Une bouteille annulée", "点「+」记一瓶；练的日子多喝 500 ml": "Touche « + » pour noter une bouteille ; 500 ml de plus les jours d’entraînement", "从 Apple Watch 读；手表没戴的那晚是空的，不算进平均": "Lu depuis l’Apple Watch ; une nuit sans montre reste vide et ne compte pas dans la moyenne", "从 iPhone / Apple Watch 读": "Lu depuis l’iPhone / l’Apple Watch", "定了目标，这里每天有活动、喝水、睡眠三格和热量目标": "Fixe un objectif : tu auras ici l’activité, l’eau, le sommeil et un objectif de calories", "读不到今天的活动、喝水、睡眠，稍后会自动再试": "Impossible de lire l’activité, l’eau et le sommeil, nouvel essai bientôt", "读不到体重，稍后会自动再试": "Impossible de lire le poids, nouvel essai bientôt", "练完了才想起来记：一次填完": "Noter une séance déjà faite, en une fois",
  // 12-01 法语页（一周小路）
  "练完了": "Terminé", "第一遍：1 句有错": "1re fois : 1 phrase fausse", "第二遍还有 1 处": "2e fois : encore 1 faute", "改法记进纠错本了 · 1 条": "1 correction notée dans le carnet", "/ 5 天": "/ 5 jours", "7 天里练 5 天就满，漏一天不清零": "5 jours sur 7 suffisent, un jour raté ne remet rien à zéro", "练满 5 天，这几颗会连成一条": "À 5 jours, ces points se relient en une ligne", "这周满了，多练的都是赚的": "Semaine remplie, le reste est du bonus", "今天这颗分两半：左半是开口卡片，右半是今日一说": "Le point du jour a deux moitiés : à gauche les cartes, à droite « on parle »", "开口卡片": "Cartes à dire", "今日一说": "On parle", "进步": "Progrès", "看中文说法语，或者把你自己说错的句子说对": "Dis-le en français, ou corrige tes propres phrases fautives", "今天做完了": "Fini pour aujourd'hui", "中 → 法": "Chinois → français", "说出来": "à voix haute", "新": "nouvelle", "再来一次": "encore une fois", "把这句改对": "Corrige cette phrase", "翻面": "Retourner", "空格": "Espace", "又错了": "Raté", "差一点": "Presque", "会了": "Su", "明天会有到期的和新挑的句子": "Demain : cartes à revoir et nouvelles phrases", "今天没有要练的卡": "Pas de cartes aujourd'hui", "明天再来": "À demain", "累了只做卡片也算今天练过": "Fatigué ? Les cartes seules comptent pour la journée", "开始练": "Commencer", "就在这页说，AI 老师听着": "Parle ici, le prof IA écoute", "再说一次": "Encore une fois", "开始说": "Parler", "说 1 分钟": "Parle 1 minute", "AI 只告诉你哪句错，你再说一遍，最后才看改法": "L'IA signale seulement les phrases fausses, tu redis tout, puis tu vois la correction", "本周重点": "Focus de la semaine", "还没有纠错记录": "Pas encore de corrections", "每 100 词错几个": "Fautes pour 100 mots", "越低越好": "plus bas = mieux", "最近 6 周": "6 dernières semaines", "第一次就说对": "Juste du premier coup", "卡片回来时算": "compté au retour des cartes", "卡片过几天回来，才知道第一次说对了几张": "Les cartes reviennent dans quelques jours : on saura alors combien sont justes du premier coup", "拿下的规则": "Règles acquises", "复习到 30 天档、两周没再犯才算拿下": "Acquise : palier de 30 jours et aucune faute depuis deux semaines", "法语页": "Français", "回到法语页（Esc）": "Retour (Échap)", "先出声说一遍，再翻面": "Dis-le d'abord à voix haute, puis retourne", "划线这句是你以前说错的，说出对的": "Cette phrase soulignée est une de tes fautes : dis la bonne version", "录下我说的": "M'enregistrer", "重录": "Réenregistrer", "停": "Stop", "听我的": "M'écouter", "听标准读音": "Écouter", "这台电脑没装法语语音，会用默认声音读": "Pas de voix française sur cet ordinateur : la voix par défaut lira", "换一句": "Changer de phrase", "收下": "Garder", "已收下": "Gardé", "没收下，再点": "Pas gardé, réessaie", "下一句 →": "Suivante →", "听": "Écouter", "张做完了": "cartes faites", "接着今日一说": "Enchaîner : on parle", "回到法语页": "Retour à la page", "今天那颗的左半边已经亮了。再说 1 分钟，右半边也亮。": "La moitié gauche du point du jour est allumée. Parle 1 minute pour allumer l'autre.", "没拿到话筒：在浏览器地址栏左边允许使用麦克风": "Micro indisponible : autorise-le à gauche de la barre d'adresse", "第一遍说": "1re fois", "再说一遍": "Redis-le", "看改法": "Correction", "点一下开始，说完再点一下。说 1 分钟左右就行。": "Touche pour commencer, touche encore quand tu as fini. Environ 1 minute suffit.", "这个浏览器不能听写，在右边打字也行。": "Ce navigateur ne sait pas dicter : tu peux écrire à droite.", "你说的": "Ce que tu as dit", "交给 AI 老师": "Envoyer au prof IA", "说的话会出现在这里": "Tes phrases apparaîtront ici", "在听…": "J'écoute…", "说完了": "J'ai fini", "在听……说完点一下话筒。": "J'écoute… touche le micro quand tu as fini.", "浏览器不让听写：允许麦克风后再试。": "Le navigateur bloque la dictée : autorise le micro et réessaie.", "听写服务连不上，检查一下网络。": "Service de dictée injoignable : vérifie le réseau.", "没拿到话筒：在浏览器地址栏左边允许使用麦克风，再点一次。": "Micro indisponible : autorise-le à gauche de la barre d'adresse, puis réessaie.", "没听到内容，再说一次试试。": "Je n'ai rien entendu, réessaie.", "AI 老师在看……": "Le prof IA lit…", "第一遍：没挑出错": "1re fois : aucune faute repérée", "第二遍": "2e fois", "先别看答案：想想标出来的那几句哪里不对，整段再说一遍。": "Pas de réponse pour l'instant : cherche ce qui cloche dans les phrases marquées, puis redis tout.", "很好。整段再说一遍，试着说得更自然一点。": "Bien. Redis tout, un peu plus naturellement.", "地道的说法": "Version naturelle", "第二遍没挑出错。": "2e fois : aucune faute.", "今天的法语练完了": "Français du jour : terminé", "这次没记进纠错本": "Pas noté dans le carnet cette fois", "今天那颗的右半边亮了。": "La moitié droite du point du jour est allumée.", "开始今日一说": "Commencer « on parle »", "法语页的三张卡": "Les trois cartes de la page",
  // 12-01 健身「结束训练」：记了组不算练完
  "今天在练": "En cours aujourd'hui", "结束训练": "Terminer", "接着练": "Continuer", "提前结束训练": "Terminer plus tôt", "全部做完 · 结束训练": "Tout est fait · terminer la séance", "保存 · 结束训练": "Enregistrer · terminer la séance", "只保存": "Enregistrer seulement", "已记 1 组": "1 série notée", "这天还没记任何一组": "Aucune série notée ce jour-là", "要领": "Conseils",
  // 12-22 健身页的教练
  "你说的情况可能是急性伤：今天别练了，先休息；没缓解或者加重就去看医生。好了以后告诉我，再接着排。": "Ça ressemble à une blessure aiguë : pas de séance aujourd'hui, repose-toi. Si ça ne passe pas ou si ça empire, va voir un médecin. Dis-moi quand ça va mieux et on reprend.",
  "这一节的动作都牵涉到疼的地方，或者是你不想做的，没有能练的了。休息，或者轻松走 20 分钟。": "Tous les exercices de cette séance touchent une zone douloureuse ou ne te plaisent pas : il ne reste rien à faire. Repos, ou 20 min de marche tranquille.",
  "记下了。是浑身累，还是哪块累？": "C'est noté. Fatigué partout, ou à un endroit précis ?",
  "你说有地方疼，具体是哪里？我先不给你加重量和组数。": "Tu as mal quelque part : où exactement ? En attendant, je n'ajoute ni poids ni séries.",
  "不疼了的动作放回来了。": "Les exercices qui ne font plus mal sont revenus.",
  "之前不想做的动作放回来了。": "Les exercices que tu évitais sont revenus.",
  "你不想做的动作先拿掉了。": "J'ai retiré les exercices dont tu ne veux pas.",
  "我还在想的时候，这一节已经变了（练完了，或者换了一天），你要改的那版我没用上。": "Pendant que je réfléchissais, la séance a changé (terminée, ou autre jour) : je n'ai pas appliqué ta demande.",
  "还想改就再说一句，我照现在的来。": "Si tu veux encore changer, redis-le, je pars du plan actuel.",
  "这周和下周都没有要练的日子，没有哪天可以歇，所以没改。": "Aucune séance prévue cette semaine ni la suivante, donc aucun jour à libérer : rien n'a changé.",
  "没全照你说的改成：": "Je n'ai pas pu tout faire comme tu voulais :",
  "有几处跟着变了。": "quelques points ont changé.",
  "别的没动，换个说法再试一次也行。": "Le reste n'a pas bougé, tu peux reformuler.",
  "这次没改成，计划我没动。换个说法再试一次也行。": "Ça n'a pas marché, le plan n'a pas bougé. Tu peux reformuler.",
  "这个 key 用不了了，换一个就行。": "Cette clé ne marche plus, il suffit d'en mettre une autre.",
  "这个 key 没有额度了。": "Cette clé n'a plus de crédit.",
  "教练还没接上，先在电脑上填一个 Claude 的 key。": "Le coach n'est pas encore connecté : saisis d'abord une clé Claude sur l'ordinateur.",
  "教练这边出错了，要修。": "Erreur côté coach, à réparer.",
  "等太久了，没等到教练回话。": "Trop long : le coach n'a pas répondu.",
  "没连上网。": "Pas de connexion internet.",
  "教练那边这会儿忙不过来。": "Le coach est débordé pour le moment.",
  "你刚才那句还在。": "Ta phrase est toujours là.",
  "新 key 存好了，但这台电脑的系统设置里还有一个旧 key，工作台先用那个。删掉旧的、重启工作台，就会用新的": "La nouvelle clé est enregistrée, mais une ancienne clé reste dans les réglages système de cet ordinateur et passe avant. Supprime-la et redémarre le Workbench pour utiliser la nouvelle",
  "key 用不了了，照原计划练": "Clé hors service, garde le plan prévu",
  "哪里疼可以直接说，会先停掉那块": "Une douleur ? Dis où, on met cette zone en pause",
  "教练": "Coach", "返回": "Retour", "关于教练": "À propos du coach", "就这样": "OK, on fait ça", "回到原计划": "Revenir au plan prévu", "看改动": "Voir", "接上": "Connecter", "换 key": "Changer de clé",
  "再试一次": "Réessayer", "没保存成功": "Pas enregistré", "有一组没填重量": "Une série sans charge", "补上重量": "Ajouter la charge", "重量": "Charge", "删掉这一组": "Supprimer la série", "先填重量，不能是 0": "Indique la charge, pas 0", "刚才那句已经收到了，这句还没发": "Le message d'avant est bien arrivé ; celui-ci n'est pas encore envoyé", "教练在想今天怎么改…": "Le coach réfléchit à la séance…", "教练改过今天的计划": "Le coach a modifié la séance du jour", "教练改过下一次的计划": "Le coach a modifié la prochaine séance", "教练改过": "modifié par le coach",
  "教练在等你回一句": "Le coach attend ta réponse", "后面几天改过了": "Les prochains jours ont changé", "之前改的那版现在不合适了，先按原计划。": "L'ancienne modification ne convient plus : retour au plan prévu.", "今天怎么样？累、疼、赶时间，直接说": "Fatigué, mal, pressé ? Dis-le",
  "今天每项少一组。还累就说": "Une série de moins par exercice aujourd'hui. Encore fatigué ? Dis-le", "教练还没接上，照原计划练": "Coach pas encore connecté, garde le plan prévu",
  "教练的额度用完了，照原计划练": "Crédit du coach épuisé, garde le plan prévu", "这个月聊到上限了，下月 1 号恢复": "Plafond du mois atteint, reprise le 1er", "没连上，照原计划练": "Connexion impossible, garde le plan prévu",
  "教练这边出错了，照原计划练": "Erreur côté coach, garde le plan prévu", "教练还没接上": "Le coach n'est pas encore connecté", "这个 key 用不了了": "Cette clé ne marche plus", "这个 key 没有额度了": "Cette clé n'a plus de crédit",
  "没连上": "Connexion impossible", "教练这边出错了，要修": "Erreur côté coach, à réparer", "你刚才那句还在": "Ta phrase est toujours là", "请在电脑上填 key": "Saisis la clé sur l'ordinateur", "跟教练说一句": "Dire un mot au coach",
  "教练改过今天的计划，点开看": "Le coach a modifié la séance du jour, ouvrir", "今天先别练": "Pas de séance aujourd'hui", "今天休息": "Repos aujourd'hui", "下一次休息": "Repos la prochaine fois", "轻松有氧": "Cardio léger",
  "不练了": "retiré", "先停": "en pause", "新加的": "ajouté", "换掉了": "remplace", "原来": "avant", "原来是": "à la place de", "刚改": "nouveau", "今天改成这样": "La séance du jour devient", "下一次改成这样": "La prochaine séance devient",
  "已经练了，没动": "déjà fait, inchangé", "下次": "Prochaine fois", "照原计划": "comme prévu", "不排": "sans", "加上": "avec", "改好了。": "C'est modifié. ", "今天的计划没变": "La séance du jour n'a pas changé",
  "哪里疼？点一下就先停": "Où as-tu mal ? Touche, c'est mis en pause", "已停": "en pause", "没停成，再点一次": "La pause n'a pas été enregistrée, touche encore une fois", "还没说清哪里疼：先去健身页的教练那里点一下哪里疼，再点恢复": "On ne sait pas encore où tu as mal : va d'abord l'indiquer au coach sur la page Sport, puis reprends", "点过的部位先停着；头晕、胸闷这些都好了，再点恢复": "Les zones touchées restent en pause ; reprends quand vertiges, oppression et le reste ont disparu",
  "这条没照做：": "Non appliqué : ", "记住了：": "Retenu : ", "忘掉了：": "Oublié : ", "忘掉：": "Oublier : ", "别记": "Ne pas retenir", "还停着，不疼了在训练卡点「恢复」": "encore en pause ; quand ça va mieux, touche « Reprendre » sur la carte",
  "反馈存好了，教练这次没连上": "Ressenti enregistré, le coach n'était pas joignable", "在看你最近几次训练…": "Je regarde tes dernières séances…", "还在想。可以先关掉，改好了会写在训练卡上": "Encore un instant. Tu peux fermer, le résultat s'affichera sur la carte",
  "今天怎么样？": "Comment ça va aujourd'hui ?", "很累": "Très fatigué", "有点疼": "Un peu mal", "只有 30 分钟": "Seulement 30 min", "不想碰绳索": "Pas de poulie", "回一句": "Ta réponse", "哪里不合适？接着说": "Quelque chose ne va pas ? Dis-le",
  "累、疼、赶时间，直接说": "Fatigue, douleur, peu de temps : dis-le", "今天和后面几天都回到原计划了": "Aujourd'hui et les prochains jours : retour au plan prévu", "恢复了": "C'est repris", "好了，恢复": "Ça va mieux, reprendre",
  "还没记住什么。你说过的喜好会写在这里": "Rien de retenu pour l'instant. Tes préférences s'afficheront ici", "估算": "estimation", "Claude 的 key": "Clé Claude", "已存好、能用": "Enregistrée, elle marche", "已存好": "Enregistrée",
  "把 Claude 的 key 粘在这里": "Colle ta clé Claude ici", "只存在你这台电脑上，存完就不再显示": "Reste sur cet ordinateur, n'est plus affichée ensuite", "正在试…": "Test en cours…", "原来那个还在用": "l'ancienne reste active",
  "这个 key 不对，检查一下有没有少粘一截": "Clé incorrecte : vérifie qu'elle est collée en entier", "key 是对的，但没有额度了": "La clé est bonne, mais il n'y a plus de crédit", "没连上，没法试，所以还没存": "Connexion impossible : clé non testée, donc pas enregistrée",
  "这边出错了，没法试，所以还没存": "Erreur de notre côté : clé non testée, donc pas enregistrée", "key 能用，但没写进这台电脑，稍后再试": "La clé marche, mais n'a pas pu être enregistrée ici, réessaie plus tard",
  "脖子": "cou", "手肘": "coude", "手腕": "poignet", "腰": "bas du dos", "髋": "hanche", "膝盖": "genou", "脚踝": "cheville", "二头": "biceps", "三头": "triceps", "肚子": "ventre", "大腿前侧": "avant de la cuisse",
  "大腿后侧": "arrière de la cuisse", "屁股": "fessiers", "别处": "ailleurs",
  "训练页已在另一个标签页开着": "La séance est déjà ouverte dans un autre onglet", "去那边接着记。那边关掉或离开训练页，这里会自己接上": "Continue là-bas. Dès que la séance y est fermée, elle reprend ici.",
  "先练今天的": "Faire d'abord la séance du jour", "已换成今天的计划。刚才这一组还没记上：": "Programme du jour affiché. Cette série n'est pas encore notée : ",
};

// 带数字的句子：{} 是可变部分，原样搬过去（是中文词的再查一次 EXACT）。越具体的放越前面。
export const TEMPLATES = [
  // 12-22 主页合并版（词条都放这一处）
  ['路线 {} 站，学完 {} 站，下一步在 {}', 'Parcours en {} étapes, {} terminées, la suite : {}'], ['路线 {} 站，学完 {} 站', 'Parcours en {} étapes, {} terminées'],
  ['{} 周走完了', 'Les {} semaines sont bouclées'], ['{} 周都走完了', 'Les {} semaines sont bouclées'], ['{} 周路线全部走完了', 'Parcours de {} semaines terminé'], ['不在 {} 周路线里的课也从这里进', 'Les leçons hors du parcours de {} semaines sont aussi ici'], ['复习清单 {} 项，做完 {} 项', 'Révisions : {} éléments, {} faits'], ['已完成 {}%', 'Fait {} %'],
  ['必学已点亮 {} / {} 步', 'Obligatoire : {} / {} étapes'], ['知识球：全部 {} 步（必学加选学），已点亮 {} 步。拖动可以转，点一个点看是哪一课', 'Sphère : {} étapes en tout, obligatoires et facultatives, {} allumées. Glisse pour tourner, touche un point pour voir la leçon'],
  ['{} 件过期没勾', '{} en retard'], ['今说 {} 词', '{} mots'], ['已过 {}%', '{} % passés'], ['还有 {} 件', '{} autres'], ['{} 条新闻', '{} actus'],
  ['更新于 {}', 'Mis à jour : {}'],
  ['正在跑 {}，硬盘上 {}', 'en cours {}, sur disque {}'], ['正在跑 {}', 'en cours {}'],
  ['↩ 回到第 {} 步', '↩ retour à l’étape {}'], ['↪ 接第 {} 步', '↪ suite à l’étape {}'], // 12-12 流程图步骤线（要排在「{} 步」前面）
  // 12-01 审核：自重动作的额外重量
  ["负重 {} kg", "Lest {} kg"], 
  // 12-01 审核：主页手机清单、法语卡、单数
  ["今天说了 {} 个法语词", "{} mots dits aujourd'hui"], 
  // 12-01 审核：训练页
  ["还剩 {} 组，确定结束？", "Encore {} séries, terminer quand même ?"], ["上次做了 {}", "La dernière fois : {}"], 
  // 12-01 健身「结束训练」
  ["A→B 交替，一轮休息 {} 秒 · 也可以先做完一个", "A puis B sans pause, {} s de repos par tour · ou finis l'un d'abord"], ["一个一个做，组间休息 {} 秒 · 点另一张卡就回到交替", "L'un après l'autre, {} s de repos entre séries · touche l'autre carte pour revenir en alterné"],
  ["练完了 · {} · {} 组", "Séance terminée · {} · {} séries"], ["练完了 · {}", "Séance terminée · {}"], ["已记 {} 组", "{} séries notées"], ["已保存 {} 组 · 今天这次还没结束", "{} séries enregistrées · la séance reste ouverte"], ["已经记的 {} 组带出来了，接着往下填；没做的项次数空着", "Les {} séries déjà notées sont reprises : continue, laisse vides les reps pas faites"],
  // 12-01 法语页
  ["今天 {} 张都练过了", "Les {} cartes du jour sont faites"], ["{} 张 · 约 {} 分钟", "{} cartes · environ {} min"], ["{} 句中译法，{} 句改你自己说错的", "{} à traduire du chinois, {} de tes propres fautes"], ["已做 {} / {}", "Fait {} / {}"], ["今天说了 {} 个词", "{} mots dits aujourd'hui"], ["上一周 {}", "semaine d'avant {}"], ["{} 周没数据（斜纹）", "{} semaines sans données (hachures)"], ["{} / {} 张 · 最近 30 天", "{} / {} cartes · 30 derniers jours"], ["本周在练：{}", "En travail cette semaine : {}"], ["{} 天后", "dans {} j"], ["第一遍：{} 句有错", "1re fois : {} phrases fausses"], ["第二遍还有 {} 处", "2e fois : encore {} fautes"], ["改法记进纠错本了 · {} 条", "{} corrections notées dans le carnet"],
  ['喝了一瓶 · {} L', 'Une bouteille · {} L'], // 11-30 健身页喝水
  ['今天改练第 {} 天', "Aujourd'hui : jour {}"], // 11-29 审查
  ['静息心率 {}，比前 7 天平均高 {}，今天每项少做一组，重量不加', "Pouls au repos {}, {} au-dessus de la moyenne des 7 derniers jours : une série de moins par exercice aujourd'hui, sans monter les charges"], ['上次练完用力程度 {}/10，今天每项少做一组，重量不加', "Effort {}/10 la dernière fois : une série de moins par exercice aujourd'hui, sans monter les charges"], // 12-12 准备度；几条一起触发的长句没收（shortcut: 组合句不翻，常见了再加）
  // 11-29 减脂目标（后端 body.py 的理由、plan.py 的 tired）
  ['本周 {} kcal：近 4 周每周掉 {} kg，比计划慢', 'Cette semaine {} kcal : {} kg perdus par semaine sur 4 semaines, plus lent que prévu'], ['本周 {} kcal：近 4 周每周掉 {} kg，掉得太快，容易掉肌肉', 'Cette semaine {} kcal : {} kg perdus par semaine sur 4 semaines, trop vite, risque de perdre du muscle'], ['按 Apple Watch 近 7 天活动（只有 {} 天有数据）估每天消耗', 'Dépense estimée d\'après l\'activité Apple Watch des 7 derniers jours ({} j de données)'], ['累计调整 {} kcal', 'Ajustement cumulé {} kcal'], ['昨晚只睡了 {} 小时 {} 分，今天每项少做一组，重量不加', 'Seulement {} h {} de sommeil cette nuit : une série de moins par exercice aujourd\'hui, sans monter les charges'], ['体重：称了 {} 次，最近 {} kg', 'Poids : {} pesées, dernière {} kg'], ['近 4 周每周掉 {} kg · 计划 {} kg', '{} kg perdus par semaine sur 4 semaines · plan {} kg'], ['计划每周掉 {} kg', 'Plan : {} kg de moins par semaine'], ['计划 {} kg', 'Plan {} kg'], ['上次 {}', 'Dernière pesée {}'], ['目标 {}', 'Objectif {}'],
  ["第 {} 天", "Jour {}"], ["同部位还有 {} 个", "{} autres pour ce muscle"], ["已做的 {} 组照样记", "Les {} séries faites restent notées"], ["现在 {} 组", "{} séries pour l’instant"], ["计划 {} 组，现在 {} 组，做完 {} 组", "Prévu {} séries, maintenant {}, faites {}"], ["器械被占：先做第 {} 项，空了再回来", "Machine prise : fais d’abord le bloc {}, puis reviens"], ["店里没有「{}」，以后别排", "Pas de « {} » à la salle, ne plus le prévoir"], ["建议 {} kg", "Conseillé {} kg"], ["把「{}」换成…", "Remplacer « {} » par…"], ["全部做完约 {} 分钟（含热身 {} 分钟）", "Tout faire : environ {} min (dont {} min d’échauffement)"], ["做 {} / {} 项", "{} / {} blocs"], ["{} 分钟内", "En {} min"], ["约 {} 分钟", "environ {} min"], ["{} 分钟", "{} min"], ["换成 {}", "Remplacé par {}"], ["要复习 {} 段 · {} 句", "À revoir : {} messages · {} phrases"], // 11-29
  ['要做的 {} 件都做完了', 'Les {} choses prévues sont faites'], ['还有 {} 件没打勾', 'Encore {} à cocher'], ['共 {} 条规则', 'sur {} règles'], ['{} 还有 {} 天考试', '{} : examen dans {} j'],
  ['第 {} 周 / 8', 'Semaine {} / 8'], ['开课前已经做了 {} 步', 'Déjà {} étapes faites avant le début'], ['这周做了 {} / {} 步', 'Semaine : {} / {} étapes'], ['过关 {} 课，看过答案的 {} 课', '{} validés, {} solutions vues'], ['今天 {} 小时', 'Aujourd’hui {} h'], ['还有 {} 项 →', '{} de plus →'], ['下一步：{} →', 'Prochaine étape : {} →'],
  ['语音出错了（{}），再点一次话筒试试', 'Erreur vocale ({}), touche encore le micro'],
  ['去「{}」复习 →', 'Réviser « {} » →'], ['在 Obsidian 打开「{}」→', 'Ouvrir « {} » dans Obsidian →'],
  ['{} {} 组 × {}–{} 次 · 留 {} 次力气', '{} {} séries × {}–{} reps · garde {} reps en réserve'],
  ['超级组 {}：{}；{}', 'Superset {} : {} ; {}'], ['第 {} 组：{}', 'Bloc {} : {}'],
  ['动作单 · {} · 减量周', 'Programme · {} · semaine allégée'], ['动作单 · {}', 'Programme · {}'],
  ['{} 组动作每组都在「开始训练」页记下重量和次数并保存', 'Les {} blocs ont charges et reps notées dans « Commencer la séance »'],
  ['本周练完了 · {}/{} 次', 'Semaine terminée · {}/{} séances'], ['本周第 {} / {} 次', 'Séance {} / {} de la semaine'],
  ['第 {} 天 · {}', 'Jour {} · {}'], ['热身 · {} 步', 'Échauffement · {} étapes'],
  ['视频：{} · {}', 'Vidéo : {} · {}'], ['有 {} 组填了还没保存，确定放弃？', '{} séries remplies mais pas enregistrées, tu abandonnes ?'],
  ['{} 第 {} 组还没填', '{} : série {} pas encore remplie'], ['已保存 · {} · {} 组', 'Enregistré · {} · {} séries'],
  ['▶ 先看这段视频 · 从 {} 秒开始', "▶ Regarde d'abord cette vidéo · à partir de {} s"], ['▶ 先看这段视频 · {}', "▶ Regarde d'abord cette vidéo · {}"], ['▶ 看片段 · 从 {} 秒开始', "▶ Voir l'extrait · à partir de {} s"], ['▶ 看片段 · {}', "▶ Voir l'extrait · {}"],
  ['第 {} / {} 题', 'Question {} / {}'], ['第一次答错 {} 道，也记下了。', '{} erreur(s) au premier essai, notée(s) aussi.'],
  ['已学 {} / {} 课 · 点亮 {} / {} 个里程碑', '{} / {} leçons · {} / {} étapes allumées'], ['已学 {} / {} 课', '{} / {} leçons faites'],
  ['· 第 {} 周', '· semaine {}'], ['第 {} 周', 'Semaine {}'],
  ['/ {} 章', '/ {} chapitres'], ['已完成 {} 章', '{} chapitres faits'], ['展开全部 {} 章', 'Voir les {} chapitres'],
  ['{} 个阶段 · 阅读、练习、测验打怪', '{} étapes · lecture, exercices, quiz'], ['{} 个阶段 · {} 关', '{} étapes · {} niveaux'],
  ['· 已过 {} 关', '· {} niveaux réussis'], ['另有 {} 个项目', 'plus {} projets'],
  ['{} 门有清单，还剩 {} 章', '{} cours avec liste, encore {} chapitres'], ['{} 门课有地图', '{} cours ont une carte'],
  ['权重 {}', 'Poids {}'], ['{} 天后考', 'Examen dans {} jours'], ['。资料在：{}', '. Les docs : {}'],
  ['今天过了 {}%', '{} % de la journée passée'], ['最近 7 天学了 {} 句新说法', '{} nouvelles expressions en 7 jours'], ['完成 {} / {}', 'Fait {} / {}'], ['全部 {} 项', '{} au total'],
  ['还有 {} 件没做完', 'Encore {} à faire'], ['本周 +{} ★ · {}', 'Cette semaine +{} ★ · {}'], ['本周 +{} ★', 'Cette semaine +{} ★'],
  ['先看上一周（{}）的。', "En attendant, celles d'avant ({})."],
  ['先填「{}」这组的重量（自重动作填 0）', "Remplis d'abord la charge de « {} » (0 pour le poids du corps)"],
  ['「{}」的次数要在 0–100 之间', 'Les reps de « {} » : entre 0 et 100'],
  ['{} 组 × {}–{} 次', '{} séries × {}–{} reps'], ['{} 组 × {}', '{} séries × {}'],
  ['第 {} / {} 组', 'Série {} / {}'], ['先做 {}', 'Commence par {}'],
  ['{} · 减量周 · 第 {} / {} 项', '{} · semaine allégée · bloc {} / {}'], ['{} · 第 {} / {} 项', '{} · bloc {} / {}'],
  ['第 {} 项', 'Bloc {}'], ['{}/{} 项做完', '{}/{} blocs faits'],
  ['A 做完不休息（≤{} 秒）直接做 B；一轮做完休息 {} 秒', 'Après A, enchaîne B (≤ {} s) · {} s de repos par tour'],
  ['组间休息 {} 秒', '{} s de repos entre séries'], ['今天起还有 {} 件', "Encore {} à partir d'aujourd'hui"],
  ['先做第 {} 项，器械空了再回来', 'Faire d’abord le bloc {}, revenir quand la machine est libre'],
  ['{} / {} 做对过', '{} / {} réussis'],
  ['已经在电脑上打开 {}，改完记得保存', '{} est ouvert sur l’ordinateur, pense à enregistrer'],
  ['难度 {} / 3', 'Difficulté {} / 3'],
  ['已走 {} / {} 步', '{} / {} étapes faites'], ['{} 步', '{} étapes'],
  ['最近 12 周有 {} 天打过勾', '{} jours cochés sur les 12 dernières semaines'], ['最长连续 {} 天', 'Record : {} jours d’affilée'],
  ['本周打勾 {} 件 · 上周同期 {} 件', '{} cochées cette semaine · {} à la même date la semaine dernière'],
  ['最近 8 周一共练了 {} 次', '{} séances sur les 8 dernières semaines'], ['最近 8 周一共 {} 次', '{} séances en 8 semaines'],
  ['{} 次', '{} fois'], ['7 天平均 · 前 7 天 {}', 'Moyenne 7 j · avant : {}'],
  ['学完 {} 组 · 共 {} 组', '{} groupes terminés sur {}'], ['知识网络：学完 {} 组，共 {} 组', 'Réseau de connaissances : {} groupes terminés sur {}'], ['{}% · 下一课：{}', '{} % · suivante : {}'],
  ['{} 分钟后', 'dans {} min'], /* 「x 小时 y 分钟后」在 DATES 里（分钟补零），要先于这条 */ ['连续 {} 天有记录 · 最长 {} 天', 'Série de {} j · record {} j'], // 主页表盘（11-28）
  ['{} / {} 课 · 下一课：{}', '{} / {} leçons · suivante : {}'], ['{} / {} 课', '{} / {} leçons'],
  ['还有 {} 组，点开网状图看全部', 'Encore {} groupe(s), ouvre le graphe pour tout voir'],
  ['{} 小时 · {}%', '{} h · {} %'], ['{} 小时，已做完 {} 小时', '{} h, dont {} h faites'],
  ["{} 段话要重看", "{} messages à relire"], ["共 {} 次", "{} fois en tout"], ["{} 天前", "Il y a {} jours"], ["比前 7 天少 {}", "{} de moins que les 7 j d'avant"], ["比前 7 天多 {}", "{} de plus que les 7 j d'avant"], ["发音被听错 {} 次", "Prononciation mal comprise {} fois"], ["共 {} 条规则", "{} règles"], ["最近 4 周：{}", "4 dernières semaines : {}"], ["{} 个错 · {} 词", "{} fautes · {} mots"], ["{} 个错 · 没记字数", "{} fautes · pas de comptage de mots"], ["今天要练 {} 条规则 · 说 « on révise » 开始", "{} règles à revoir · dis « on révise »"],
  // 学习页（11-28）：分、分钟、级这类单位在页面上和数字分开放（见上面 EXACT），不加「{} 分钟」这种会吞掉别的文字的宽模板
  ['今天这 {} 小时', "Les {} h d'aujourd'hui"], ['{} / {} 小时', '{} / {} h'], ['共 {} 小时', '{} h en tout'], ['这周还有 {} 项 →', 'Encore {} cette semaine →'], ['{} 个实验', '{} exercices'], ['{} 道点选题', '{} questions à choix'], ['第 {} 级', 'Niveau {}'], ['/ {} 课', '/ {} leçons'], ['实验做对 {} 个', '{} exercices réussis'],
  ['{} 级，从第一行代码到手写 attention', '{} niveaux, de la première ligne de code à l’attention écrite à la main'], ['{}/{} 课过关', '{}/{} leçons validées'], ['{} 课 · 还没开课', '{} leçons · pas encore ouvert'],
  ['还有 {} 个动作', 'Encore {} exercices'], ['{} 个动作', '{} exercices'], ['排的 {} 次都练完了', 'Les {} séances prévues sont faites'], ['要领 · {}', 'Conseils · {}'], ['第 {} 组', 'Série {}'], // 11-29 健身重做；「第 {} 组」放最后，免得吞掉「第 {} / {} 组」
  // 11-30 待译清单被这几条刷屏（倒计时每秒一条）：最宽的放最后
  ['{} 后开始', 'Début dans {}'], ['比前 7 天 {}', "{} vs les 7 jours d'avant"], ['共 {}', '{} au total'],
  // 11-30 健身页：今天卡的平均和图例说明、手机副标题；「目标 {}」上面已有
  ['每周 {} kg', '{} kg / sem.'], // 11-30 体重卡
  ['{} 个环的平均', 'moyenne de {} anneaux'], ['目标的 {}%', "{} % de l'objectif"], ['还差 {} L', 'encore {} L'], ['本周 {}/{}', 'cette semaine {}/{}'],
  ["今天 J{} 练得怎么样？", "J{} du jour, bien ?"], ["昨天 J{} 练得怎么样？", "J{} d'hier, bien ?"], ["昨晚睡了 {}，今天每项少一组。还累就说", "Nuit de {} : une série de moins par exercice. Encore fatigué ? Dis-le"], // 12-22 教练
];

// 日期：星期和月份要换成法语的写法
// 英文的星期和月份（翻译按钮选 English 时用）
const WD_EN = { 日: 'Sun', 一: 'Mon', 二: 'Tue', 三: 'Wed', 四: 'Thu', 五: 'Fri', 六: 'Sat' };
const WDL_EN = { 日: 'Sunday', 一: 'Monday', 二: 'Tuesday', 三: 'Wednesday', 四: 'Thursday', 五: 'Friday', 六: 'Saturday' };
const MON_EN = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONL_EN = ['', 'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const CN_MON = m => '一二三四五六七八九十'.indexOf(m) + 1 || 10 + '一二'.indexOf(m[1]) + 1;
const KINDS = /(课|习惯|项目|可选|生活|其他)/.source;

// [匹配, 法语, 英文]；第二、三项拿到的是匹配出来的几段
const DATES = [
  [/^(\d+)月(\d+)日 · 周(.)$/, (m, d, w) => `${WD[w]} ${d} ${MON[m]}`, (m, d, w) => `${WD_EN[w]} ${d} ${MON_EN[m]}`],
  [/^周(.) · (\d+)月(\d+)日$/, (w, m, d) => `${WD[w]} ${d} ${MON[m]}`, (w, m, d) => `${WD_EN[w]} ${d} ${MON_EN[m]}`],
  [/^(\d+) 年 (\d+) 月 (\d+) 日 · 星期(.)$/, (y, m, d, w) => `${WDL[w]} ${d} ${MONL[m]} ${y}`, (y, m, d, w) => `${WDL_EN[w]} ${d} ${MONL_EN[m]} ${y}`],
  [/^(\d+)\/(\d+) 区 ·$/, (a, b) => `${a}/${b} dom. ·`, (a, b) => `${a}/${b} areas ·`], // 前沿雷达小格
  [/^(\d+) 条$/, n => `${n} infos`, n => `${n} items`],
  [/^(\d+) 月 (\d+) 日 · (\d+) 件$/, (m, d, n) => `${d} ${MON[m]} · ${n} tâches`, (m, d, n) => `${d} ${MON_EN[m]} · ${n} tasks`],
  [/^(\d+) 月 (\d+) 日 那周 · (\d+) 次$/, (m, d, n) => `Semaine du ${d} ${MON[m]} · ${n} fois`, (m, d, n) => `Week of ${MON_EN[m]} ${d} · ${n} times`],
  [/^(\d+) 月 (\d+) 日 那周$/, (m, d) => `Semaine du ${d} ${MON[m]}`, (m, d) => `Week of ${MON_EN[m]} ${d}`],
  [/^到 (\d+) 月 (\d+) 日$/, (m, d) => `jusqu’au ${d} ${MONL[m]}`, (m, d) => `until ${MONL_EN[m]} ${d}`], // 健身目标卡的期限
  [/^(\d+) 年 (\d+) 月 (\d+) 日$/, (y, m, d) => `${d} ${MON[m]} ${y}`, (y, m, d) => `${d} ${MON_EN[m]} ${y}`], // 健身目标期限
  [/^(\d+) 月 (\d+) 日以来$/, (m, d) => `depuis le ${d} ${MON[m]}`, (m, d) => `since ${MON_EN[m]} ${d}`], // 体重卡：比第一次称重
  [/^上次称重是 (\d+) 月 (\d+) 日$/, (m, d) => `Pas de pesée depuis le ${d} ${MON[m]}`, (m, d) => `No weigh-in since ${MON_EN[m]} ${d}`],
  [/^(\d+) ?月 ?(\d+) ?日$/, (m, d) => `${d} ${MON[m]}`, (m, d) => `${d} ${MON_EN[m]}`],
  [/^周(.) (\d+)日?$/, (w, d) => `${WD[w]} ${d}`, (w, d) => `${WD_EN[w]} ${d}`],
  [/^周([日一二三四五六])$/, w => WD[w], w => WD_EN[w]],
  [/^([日一二三四五六])$/, w => WD[w], w => WD_EN[w]], // 周条上单独一个字的星期
  [/^(一|二|三|四|五|六|七|八|九|十|十一|十二)月$/, m => MONL[CN_MON(m)], m => MONL_EN[CN_MON(m)]],
  [/^周$/, () => 'Semaine', () => 'Week'], // 日历的「日 / 周」切换
  // 跨月的日期范围「26 十一月 – 2 十二月」；同月的「22 – 28 十一月」
  [/^(\d+) (十一|十二|[一二三四五六七八九十])月 – (\d+) (十一|十二|[一二三四五六七八九十])月$/,
    (a, m, b, n) => `${a} ${MONL[CN_MON(m)]} – ${b} ${MONL[CN_MON(n)]}`, (a, m, b, n) => `${MONL_EN[CN_MON(m)]} ${a} – ${MONL_EN[CN_MON(n)]} ${b}`],
  [/^(\d+) – (\d+) (十一|十二|[一二三四五六七八九十])月$/,
    (a, b, m) => `${a} – ${b} ${MONL[CN_MON(m)]}`, (a, b, m) => `${MONL_EN[CN_MON(m)]} ${a} – ${b}`],
  [/^今天 · (\d+) 月 (\d+) 日$/, (m, d) => `Aujourd'hui · ${d} ${MON[m]}`, (m, d) => `Today · ${d} ${MON_EN[m]}`],
  [/^(\d+) 天前 · (\d+) 月 (\d+) 日$/, (n, m, d) => `${{ 0: "Aujourd'hui", 1: 'Hier' }[n] || `Il y a ${n} jours`} · ${d} ${MON[m]}`,
    (n, m, d) => `${{ 0: 'Today', 1: 'Yesterday' }[n] || `${n} days ago`} · ${d} ${MON_EN[m]}`],
  [/^(\d+) 月 (\d+) 日 · ([\w.-]+)$/, (m, d, src) => `${d} ${MON[m]} · ${src}`, (m, d, src) => `${d} ${MON_EN[m]} · ${src}`], // 新闻：日期 · 来源网站
  // 日程行下面那行「18:15 – 18:45 · 习惯」：只换类型，时间不动
  [new RegExp(`^(\\d\\d:\\d\\d – \\d\\d:\\d\\d) · ${KINDS}$`), (t, k) => `${t} · ${EXACT[k]}`, (t, k) => `${t} · ${EN[k]}`],
  [new RegExp(`^${KINDS} ([\\d.,]+) 小时$`), (k, h) => `${EXACT[k]} ${h} h`, (k, h) => `${EN[k]} ${h} h`],
  [/^进行中 · 还剩 ([\d:]+)$/, t => 'En cours · reste ' + t, t => `In progress · ${t} left`],
  [/^第 (\d+)–(\d+) 级 · (\d+)\/(\d+) 级学完$/, (a, b, d, n) => `Niveaux ${a}–${b} · ${d}/${n} finis`, (a, b, d, n) => `Levels ${a}–${b} · ${d}/${n} done`], // 编码路线右栏
  [/^约 (\d+) 分钟$/, m => `~${m} min`, m => `~${m} min`], // 项目步右栏
  [/^还剩 ([\d:]+)$/, t => 'Reste ' + t, t => `${t} left`],
  [/^(\d+) 小时 (\d+) 分钟后$/, (h, m) => `dans ${h} h ${m.padStart(2, '0')}`, (h, m) => `in ${h} h ${m.padStart(2, '0')}`], // 4 h 09，不写 4 h 9
];

const esc = s => s.replace(/[.*+?^$()|[\]\\]/g, '\\$&');
const compile = (zh, fr, en) => [new RegExp('^' + zh.split('{}').map(esc).join('(.+?)') + '$'), fr, en];
const COMPILED = TEMPLATES.map(([zh, fr]) => compile(zh, fr, EN_TPL[zh]));

// 「没记上：xxx」这类：冒号前是界面文字，后面是内容，内容原样留着
const PREFIXES = Object.keys(EXACT).filter(k => /[：:]$/.test(k));

// 认不得的中文内容记在这里，网页里每隔几秒报给工作台进待译清单（用户 11-26：内容也要能切法语 / 中文 / English）
export const MISSING = new Set();
const CJK = /[一-鿿]/;
// 工作台的内容翻译记忆（日程、新闻、课名、健身动作……），开页面时读进来，和界面文字一样查
export function addContent(map) {
  for (const [zh, v] of Object.entries(map || {})) if (Array.isArray(v) && v[0]) { EXACT[zh] = v[0]; EN[zh] = v[1] || v[0]; }
}
// 带 {} 的：{ '共 {} 条': [法, 英] }。插在最前面，先认它
export function addTemplates(map) {
  COMPILED.unshift(...Object.entries(map).map(([zh, [fr, en]]) => compile(zh, fr, en)));
}
// 编码课路线页的两条：法语、英文写在一处
addContent({
  '数据项目线': ['Projet données', 'Data project'],
  '前五级练的是数据分析项目里真用到的代码，接着是笔试题型，最后按 AI 岗位往上爬。一级学完再开下一级。': [
    'Les cinq premiers niveaux, c’est le vrai code d’un projet d’analyse de données ; ensuite les exercices de tests techniques, puis on monte vers les métiers de l’IA. Un niveau fini, on ouvre le suivant.',
    'The first five levels are real code from a data-analysis project, then coding-test questions, then up towards AI jobs. Finish a level to open the next.',
  ],
});

// 浏览器标签页的标题不在页面里，翻译走不到：单独换成法语（关了翻译就原样）
export const pageTitle = zh => (on && tr(zh)) || zh;

// zh → 法语（lang 'fr'）或英文（'en'）；认不得返回 null。导出给测试用。
export function tr(zh, lang = 'fr') {
  const en = lang === 'en', dict = en ? EN : EXACT;
  const s = zh.trim();
  if (!/[一-鿿]/.test(s)) return null;
  if (dict[s]) return dict[s];
  for (const [re, f, g] of DATES) {
    const m = s.match(re);
    if (m && m.slice(1).every(x => x != null)) { const out = (en ? g : f)(...m.slice(1)); if (!out.includes('undefined')) return out; }
  }
  for (const [re, fr, eng] of COMPILED) {
    const m = s.match(re), out = en ? eng : fr;
    if (m && out) { let i = 1; return out.replace(/\{\}/g, () => { const c = m[i++], k = c.trim(); if (!en && !dict[k] && CJK.test(k)) MISSING.add(k);
      return dict[k] || (!en && /^[+−-]?\d+\.\d+$/.test(k) ? c.replace('.', ',') : c); }); } // 后端写的小数（0.5 kg）法语里换成逗号
  }
  for (const p of PREFIXES) if (s.startsWith(p) && s.length > p.length && dict[p]) {
    const rest = s.slice(p.length).trim();
    if (dict[rest]) return dict[p] + ' ' + dict[rest];
    if (!en && CJK.test(rest)) MISSING.add(rest);
    return dict[p] + ' ' + rest;
  }
  // 「三角肌前束、肱三头肌」这种并列：每一项都认得才换
  const parts = s.split('、');
  if (parts.length > 1 && parts.every(x => dict[x])) return parts.map(x => dict[x]).join(', ');
  // 「编程基础 · 14」「+5,302 ★ · 一句介绍」「· 一句介绍」：按「 · 」拆开逐段换，数字和符号照抄，免得每个数字都算一条新内容
  if (s.startsWith('· ') || s.startsWith('← ')) { const r = tr(s.slice(2), lang); return r && s.slice(0, 2) + r; } // 「← AI 学习」这种返回按钮同理
  // 「06:15–06:35 练字」「1. 转肩」：时间、编号照抄，后面那段照常换
  const lead = s.match(/^(\d\d:\d\d(?:\s?[–-]\s?\d\d:\d\d)? |\d+\. )(.+)$/);
  if (lead) { const r = tr(lead[2], lang); return r && lead[1] + r; }
  const segs = s.split(' · ');
  if (segs.length > 1) {
    const outs = segs.map(x => (CJK.test(x) ? tr(x, lang) : x));
    return outs.every(Boolean) ? outs.join(' · ') : null;
  }
  if (!en && !/\d:\d\d/.test(s)) MISSING.add(s); // 带钟点的是倒计时这类每秒在变的界面字，不进待译清单
  return null;
}

// 自己画的法语内容（纠错窗口的地道说法、原因）也要跟翻译按钮走：给法语和两种译文，拼成和界面文字一样的块
export function bi(fr, zh, en) {
  const box = document.createElement('span');
  box.className = 'i18n';
  box.lang = 'fr';
  for (const [k, t, l] of [['fr', fr, 'fr'], ['zh', zh, 'zh'], ['en', en, 'en']]) {
    if (!t) continue;
    const s = document.createElement('span'); s.className = k; s.lang = l; s.textContent = t;
    box.append(s);
  }
  return box;
}

// ---- 下面是网页里才跑的部分 ----
let on = true;
try { on = localStorage.getItem('wb-lang') !== 'zh'; } catch { /* 隐私模式读不了就照常翻 */ }

const SKIP = 'script,style,textarea,input,select,option,svg,code,pre,.i18n,[data-no-i18n],[contenteditable]';

function swapText(t) {
  const p = t.parentElement;
  if (!p || p.closest(SKIP)) return;
  const fr = tr(t.data);
  if (!fr) return;
  const lead = t.data.match(/^\s*/)[0], tail = t.data.match(/\s*$/)[0];
  const box = bi(fr, t.data.trim(), tr(t.data, 'en'));
  t.replaceWith(...[lead && document.createTextNode(lead), box, tail && document.createTextNode(tail)].filter(Boolean));
}

// 输入框提示只放法语（一直看得见）；悬停提示（title）里附上中文，要看时才出来
function swapAttrs(e) {
  for (const k of ['placeholder', 'title', 'aria-label']) {
    const v = e.getAttribute(k);
    if (v && v.includes('\n')) continue; // 已经换过（「法语」换行「中文」）
    const fr = v && tr(v);
    if (fr) e.setAttribute(k, k === 'title' ? `${fr}\n${v}` : fr);
  }
}

// 顶栏右边的翻译按钮（玻璃，11-30）：点开选中文 / English，再点一次收起来
function translateButton() {
  const host = document.getElementById('tools');
  if (!host || host.querySelector('.tr-btn')) return;
  const wrap = document.createElement('span');
  wrap.className = 'tr-wrap';
  wrap.dataset.noI18n = '';
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'tr-btn';
  btn.setAttribute('aria-haspopup', 'true');
  btn.setAttribute('aria-expanded', 'false');
  btn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h9M8.5 3v2M6 5c.6 3.4 2.6 6 6 7.5M11 5c-.7 3.6-3 6.4-6.5 8M13 21l4.5-10L22 21M14.5 18h6"/></svg><span>Français</span>';
  // popover：放在最上层不被别的卡片盖住，点外面 / 按 Esc 浏览器自己收起来
  const menu = document.createElement('span');
  menu.className = 'tr-menu';
  menu.popover = 'auto';
  btn.popoverTargetElement = menu;
  menu.addEventListener('toggle', e => btn.setAttribute('aria-expanded', String(e.newState === 'open')));
  // 老浏览器没有 position-area：打开前按按钮的位置摆一次
  if (!CSS.supports('position-area: bottom')) menu.addEventListener('beforetoggle', e => {
    if (e.newState !== 'open') return;
    const r = btn.getBoundingClientRect();
    Object.assign(menu.style, { top: r.bottom + 6 + 'px', right: innerWidth - r.right + 'px' });
  });
  const root = document.documentElement;
  const set = lang => {
    if (lang) root.dataset.tr = lang; else delete root.dataset.tr;
    btn.classList.toggle('on', !!lang);
    btn.lastChild.textContent = lang === 'zh' ? 'Fr + 中文' : lang === 'en' ? 'Fr + EN' : 'Français';
    if (menu.matches(':popover-open')) menu.hidePopover();
  };
  // 三选一（用户 11-26）：Français 只显示法语；另两个把中文 / English 注释放在法语上面，名字照实写（12-01 审核：叫「中文」像整页换成中文）
  for (const [lang, label] of [['', 'Français'], ['zh', 'Français + 中文'], ['en', 'Français + English']]) {
    const o = document.createElement('button');
    o.type = 'button';
    o.textContent = label;
    o.lang = lang || 'fr';
    o.onclick = () => { set(lang); menu.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === o))); };
    o.setAttribute('aria-pressed', String(!lang));
    menu.append(o);
  }
  wrap.append(btn, menu);
  host.append(wrap);
}

function walk(root) {
  if (root.nodeType === 3) return swapText(root);
  if (root.nodeType !== 1 || root.closest?.('.i18n,[data-no-i18n]')) return;
  swapAttrs(root);
  root.querySelectorAll('[placeholder],[title],[aria-label]').forEach(swapAttrs);
  const it = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (it.nextNode()) texts.push(it.currentNode);
  texts.forEach(swapText);
}

if (on && typeof document !== 'undefined') {
  document.documentElement.classList.add('bi');
  document.documentElement.lang = 'fr';
  // 异步拉内容翻译记忆，绝不阻塞 app.js 首屏路由与数据请求；到了以后补刷一遍页面文字
  fetch('/api/i18n/content', { signal: AbortSignal.timeout(3000) })
    .then(r => (r.ok ? r.json() : null))
    .then(d => { if (d) { addContent(d); walk(document.body); } })
    .catch(() => { /* 工作台没开：照常 */ });
  setInterval(() => {
    if (!MISSING.size) return;
    const texts = [...MISSING].slice(0, 500);
    MISSING.clear();
    fetch('/api/i18n/missing', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texts }) }).catch(() => {});
  }, 4000);
  let queue = new Set(), planned = false;
  const flush = () => { planned = false; const q = queue; queue = new Set(); q.forEach(n => n.isConnected && walk(n)); };
  new MutationObserver(ms => {
    for (const m of ms) {
      if (m.type === 'characterData') queue.add(m.target);
      else m.addedNodes.forEach(n => queue.add(n));
    }
    if (!planned) { planned = true; queueMicrotask(flush); }
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
  walk(document.body);
  translateButton();
  // 确认框不是网页元素，单独换：只给法语；翻译打开时再附上译文
  const both = f => m => {
    const s = String(m), fr = tr(s), lang = document.documentElement.dataset.tr;
    if (!fr) return f(m);
    const t = lang === 'zh' ? s : lang === 'en' ? tr(s, 'en') : '';
    return f(t ? `${fr}\n\n${t}` : fr);
  };
  window.confirm = both(window.confirm.bind(window));
  window.alert = both(window.alert.bind(window));
}
