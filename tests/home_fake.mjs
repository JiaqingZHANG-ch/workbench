// 不是测试：首页各接口编的数据；可选的本机页（web/*-shell.html，公开版没有）照服务器的样子把入口插进 index.html。
import fs from 'node:fs';

const WEB = new URL('../web/', import.meta.url), LOCAL = new URL('./local_home.mjs', import.meta.url);
// 可选页自己的假数据、卡片和页面；公开版没有这个文件
export const local = fs.existsSync(LOCAL) ? await import(LOCAL) : { api: () => ({}), CARDS: {}, OWNER: {}, PAGES: [], SECRET: [] };
const shells = fs.readdirSync(WEB).filter(f => f.endsWith('-shell.html')).sort().reverse().map(f => fs.readFileSync(new URL(f, WEB), 'utf8').split(/\r?\n/));
export const shell = html => shells.reduce((s, [button, head]) => s.replace('      <a class="rl-btn rl-radar"', m => `${button}\n${m}`).replace('<script type="module" src="/app.js">', m => `${head}\n${m}`), String(html));

export function homeApi() {
  const day = k => { const t = new Date(Date.now() + k * 864e5); return new Date(t - t.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
  const rows = [['08:00', '09:00', '法语', 'class'], ['13:00', '14:00', '健身', 'must'], ['15:00', '16:00', '项目', 'proj'], ['18:00', '19:00', '阅读', 'flex']];
  const item = (id, k) => ({ id: `${id}-${k}`, title: `编的头条 ${id} ${k}`, one_liner: '编的一句话说明，用来占一行', source: 'github', score: 90 - k, metric: { kind: 'stars', value: 1200 } });
  return {
    '/api/today': { rows }, '/api/week': { days: [0, 1, 2, 3, 4, 5, 6].map(k => ({ date: day(k), rows })) }, '/api/log': [],
    '/api/review': [['课程甲', 3, 8], ['课程乙', 2, 6], ['课程丙', 1, 5]].map(([name, done, total]) => ({ name, done, total, days_left: null })),
    '/api/progress': { gym: [1, 2, 3, 2, 3, 1, 2, 3].map(n => ({ n })) }, '/api/gym/volume': { chest: 8 },
    '/api/gym/next': { day: day(1), kind: 'J2', title: '背', days: [{ kind: 'J2', name: '背' }], week: { done: 1, n: 4 } },
    '/api/french/stats': { stats: { rate7: 3.2, rate7_prev: 4, rules: [{ regle: 'x', fr: 'Exemple', zh: '例子', en: 'Example', total: 3 }] }, daily: [-6, -5, -4, -3, -2, -1, 0].map(k => ({ date: day(k), fautes: 4 + k % 3 })) },
    '/api/french/today': { cards: [1, 2, 3], minutes: 5, done: 0, spoke: 12 },
    '/api/weekly': { state: 'ready', data: { week: '2026-W10', news: { items: ['编的新闻一', '编的新闻二', '编的新闻三'].map(title => ({ title })) } } },
    '/api/radar/domains': { top: null, domains: ['ai_product', 'creator', 'learning', 'pkm', 'workbench', 'ui_design', 'quant'].map((id, n) => ({ id, items: [1, 2, 3].slice(n % 3).map(k => item(id, k)) })) },
  };
}

// 每一页都画得出来要的接口（健身的另有 gym_coach_fake.mjs）
export function pagesApi() {
  const home = homeApi(), week = home['/api/week'].days.map(x => ({ date: x.date, done: false }));
  const step = { kind: 'code', id: '1-01', week: 1, note: '编的一步', min: 20, tag: '', href: '#/code?id=1-01', ready: true, title: '编的第一课', done: false };
  const lesson = { id: '1-01', title: '编的第一课', level: '第 1 级', about: '编的说明', status: 'new', n_exp: 0, n_done: 0, redo: false };
  return {
    ...home,
    '/api/version': { web: 'test' },
    '/api/review': home['/api/review'].map(x => ({ ...x, exam: '', exam_note: '', status: '', next_step: '', line: '', notes: [], next: null, path: x.name, items: [{ line_no: 1, done: false, text: '编的一条复习', link: '' }] })),
    '/api/review/weights': [{ name: '课程甲', code: 'XX1', weight: 1, where: '', project: false }], '/api/lessons/catalog': [],
    '/api/route': { weeks: [{ n: 1, title: '编的一周', start: week[0].date, goal: '编的目标', short: '编', optional: false, steps: [step], done: 0, total: 1, min_plan: 20, min_done: 0, by_kind: { code: [0, 1] } }], steps: [step], stray: [], done: 0, total: 1, next: step, core_done: 0, core_total: 1, week: 1, stuck: false, missing: [], dup: [], today: [step], budget: 60, code: { passed: 0, total: 1, labs: 0, levels: [] } },
    '/api/learn/due': { due_total: 0, cards: [] },
    '/api/code/levels': [{ id: 'l1', n: 1, title: '编的一级', about: '编的说明', goal: '编', project: '', planned: [], lessons: [lesson], n_passed: 0 }],
    '/api/code/1-01': { ...lesson, video: null, teach: '编的讲解', trace: '编的步骤', errors: ['编的错'], words: ['变量（une variable）'], exps: [], quiz: [], show: '', code: '' },
    '/api/french/today': { cards: [{ id: 'c1', kind: 'faute', front: 'Je suis allé au marché hier', back: 'Je suis allée au marché hier', mots: [], new: false, good: 0 }], minutes: 5, done: 0, picks: [], focus: [], scene: { fr: 'Tu commandes un café', zh: '编的场景' }, spoke: 12, week, progress: { rate: [{ week: 'a', taux: 3.2 }], first_try: { ok: 1, n: 2 }, acquired: 2, rules: 10 } },
    '/api/french/packs': { packs: [{ id: 'gym', icon: '', zh: '健身房', fr: 'À la salle', desc: '编的说明' }], start_pack: 'gym', generating: false, reactions: [{ id: 'r1', pack: 'gym', ctx: '在健身房', prompt_fr: 'Tu fais encore beaucoup de séries ?', prompt_zh: '编的译文', replies: [], chunks: [{ fr: 'Plus que deux', zh: '还剩两组' }], done: false }],
      scenarios: [{ id: 's1', pack: 'gym', title_zh: '编的场景', title_fr: 'On tourne ?', partner: '', opener_zh: '编的开场', opener_fr: 'On peut tourner ?', goal_zh: '', chunks: ['Bien sûr'] }], recent_chat_ids: [], islands: [{ id: 'i1', icon: '', zh: '咖啡', fr: 'Le café', prompt: '编的题目' }], today: { reactions_done: 0, chat_turns: 0, islands_done: 0 }, week },
    ...local.pages?.(),
  };
}

// 地址 → 只有这一页画好了才看得到的中文（不拿导航、标题里的字）、一定还在的法语
export const PAGES = [
  ['#/', '编的新闻一', ''], ['#/week', '阅读', ''], ['#/review', '编的一条复习', ''], ['#/gym', '下一次训练', ''], ['#/gym/train', '高位下拉', 'Tirage'], ['#/learn', '编的第一课', ''], ['#/radar', '编的头条', ''],
  ['#/french', '在健身房', 'Tu fais encore beaucoup de séries ?'], ['#/code', '编的第一课', ''], ['#/code?id=1-01', '编的讲解', 'une variable'],
  ...local.PAGES,
];
