// 界面固定中文：不管以前选过什么语言、浏览器是什么语言，每一页的界面字都是中文；法语练习、编码课里的法语照旧是法语。
// 自带静态服务和编的数据；一条测试走完全部页面，顺带记下请求了哪些地址。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';
import { homeApi } from './cs2_fake.mjs';
import { start as startGym } from './gym_coach_fake.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
const has = f => fs.existsSync(path.join(WEB, f)); // 公开版没有量化、CS2 这两页

const home = homeApi(), week = home['/api/week'].days.map(x => ({ date: x.date, done: false }));
const step = { kind: 'code', id: '1-01', week: 1, note: '编的一步', min: 20, tag: '', href: '#/code?id=1-01', ready: true, title: '编的第一课', done: false };
const lesson = { id: '1-01', title: '编的第一课', level: '第 1 级', about: '编的说明', status: 'new', n_exp: 0, n_done: 0, redo: false };
const api = {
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
};
// 地址 → 这一页一定看得到的中文、一定还在的法语
const PAGES = [
  ['#/', '今天', ''], ['#/week', '本周计划', ''], ['#/review', '课程', ''], ['#/gym', '健身', ''], ['#/gym/train', '今天的训练', 'Tirage'], ['#/learn', '学习', ''], ['#/radar', '前沿', ''],
  ['#/french', '法语', 'Tu fais encore beaucoup de séries ?'], ['#/code', '编码课', ''], ['#/code?id=1-01', '法语关键词', 'une variable'],
  ...(has('pages/quant.js') ? [['#/quant', '量化', '']] : []), ...(has('pages/cs2.js') ? [['#/cs2', 'CS2 每日信号', '']] : []),
];

const LOCAL = ['quant', 'cs2'].filter(x => has(`${x}-shell.html`)).map(x => fs.readFileSync(path.join(WEB, `${x}-shell.html`), 'utf8').split(/\r?\n/));
const shell = html => LOCAL.reduce((s, [button, head]) => s.replace('      <a class="rl-btn rl-radar"', m => `${button}\n${m}`).replace('<script type="module" src="/app.js">', m => `${head}\n${m}`), html);

// 在页面里找不是中文的界面字：看得见的字、读屏名、悬停提示、输入框提示。标了 lang="fr" 的是法语内容，代码和图里的字不算
const foreign = () => {
  const FR = /[àâçéèêëîïôùûœ]|\b(le|la|les|des|du|une?|et|jours?|semaine|fait|cours|today|week|done|reps|not yet|aujourd'hui|fran[cç]ais|english)\b/i, HAN = /[\u4e00-\u9fff]/, out = [];
  const content = e => e.closest('[lang=fr],code,pre,svg,script,style,textarea,.kc-words');
  const say = (e, t) => { if (t?.trim() && FR.test(t) && !HAN.test(t) && !content(e)) out.push(t.trim().slice(0, 60)); };
  const it = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (it.nextNode()) if (it.currentNode.parentElement.checkVisibility()) say(it.currentNode.parentElement, it.currentNode.data);
  for (const e of document.querySelectorAll('[title],[aria-label],[placeholder]')) for (const k of ['title', 'aria-label', 'placeholder']) say(e, e.getAttribute(k));
  return [...new Set(out)];
};

for (const saved of ['fr', null]) test(`每一页都是中文界面（以前存的语言：${saved ?? '没存过'}，浏览器是法语）`, { timeout: 120_000 }, async t => {
  const asked = [], gym = await startGym();
  gym.use('A');
  t.after(() => gym.close());
  const server = http.createServer(async (q, r) => {
    const p = new URL(q.url, 'http://x').pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
    asked.push(p);
    if (p === '/api/events') return r.writeHead(200, { 'Content-Type': 'text/event-stream' }).write('retry: 60000\n\n');
    if (p === '/api/body' || p.startsWith('/api/gym/')) { const x = await fetch(gym.base + q.url); return r.writeHead(x.status, { 'Content-Type': 'application/json' }).end(await x.text()); }
    if (p in api) return r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(api[p]));
    if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(p === '/' ? shell(fs.readFileSync(f, 'utf8')) : fs.readFileSync(f));
  });
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  t.after(() => { server.close(); server.closeAllConnections(); });
  const base = `http://127.0.0.1:${server.address().port}`, br = await launchHeadlessBrowser('zh-only-');
  t.after(() => br.close());
  const ev = async e => {
    const r = await br.cdp.send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const posts = [];
  await installReadOnlyFetchGuard(br.cdp, { expectedOrigin: base, allowedFontOrigins: getAllowedFontOrigins(), onBlocked: m => posts.push(m) });
  await br.cdp.send('Emulation.setLocaleOverride', { locale: 'fr-FR' });
  await br.cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: `try{${saved ? `localStorage.setItem('wb-lang','${saved}')` : `localStorage.removeItem('wb-lang')`}}catch{};Object.defineProperty(navigator,'language',{get:()=>'fr-FR'});Object.defineProperty(navigator,'languages',{get:()=>['fr-FR','fr']})` });
  const bad = [];
  for (const [hash, zh, fr] of PAGES) {
    await br.cdp.send('Page.navigate', { url: 'about:blank' });
    await br.cdp.send('Page.navigate', { url: `${base}/${hash}` });
    for (let i = 0; i < 120 && !await ev(`document.body?.classList.contains('settled')`).catch(() => false); i++) await sleep(50);
    const m = await ev(`({ lang: document.documentElement.lang, btn: document.querySelectorAll('.tr-btn,.tr-menu,.i18n').length, title: document.title, text: document.body.textContent, foreign: (${foreign})() })`);
    if (!/^zh/.test(m.lang)) bad.push(`${hash}：<html lang> 是 ${m.lang}`);
    if (m.btn) bad.push(`${hash}：还有 ${m.btn} 个翻译按钮或双语字`);
    if (!/工作台$/.test(m.title)) bad.push(`${hash}：标签页标题是「${m.title}」`);
    if (!m.text.includes(zh)) bad.push(`${hash}：没看到「${zh}」`);
    if (!m.text.includes(fr)) bad.push(`${hash}：法语内容「${fr}」不见了`);
    if (m.foreign.length) bad.push(`${hash}：不是中文的界面字 ${m.foreign.slice(0, 8).join('｜')}`);
    if (hash === '#/week') { // 快速输入认得中文写法
      const chips = await ev(`(async()=>{document.querySelector('.wks-planbtn').click();const i=document.querySelector('#wksNlpIn');i.value='周四 下午3点半 复习算法 1.5 小时';i.dispatchEvent(new Event('input',{bubbles:true}));await new Promise(r=>setTimeout(r,50));return document.querySelector('#wksNlpChips').textContent})()`);
      if (!/周四/.test(chips) || !/15:30/.test(chips) || !/1\.5 h/.test(chips)) bad.push(`#/week：快速输入认成了「${chips.trim()}」`);
    }
  }
  // 「问 Claude」每页都在：点开看
  await ev(`document.querySelector('.rl-chat,.chat-fab,.chat-btn')?.click()`);
  await sleep(300);
  bad.push(...(await ev(`(${foreign})()`)).map(x => `问 Claude：${x}`));
  bad.push(...asked.filter(p => p.startsWith('/api/i18n/') || p.startsWith('/i18n')).map(p => `还在请求 ${p}`), ...posts.filter(x => x.includes('/api/i18n/')));
  assert.deepEqual([...new Set(bad)], []);
});
