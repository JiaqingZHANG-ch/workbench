// 界面固定中文：不管以前选过什么语言、浏览器是什么语言，每一页的界面字都是中文；法语练习、编码课里的法语照旧是法语。
// 自带静态服务和编的数据；一条测试走完全部页面，顺带记下请求了哪些地址。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';
import { start as startGym } from './gym_coach_fake.mjs';
import { PAGES, pagesApi, shell } from './home_fake.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };

const api = pagesApi();

// 去掉翻译之前页面上出现过的界面词（那时的 i18n.js、i18n-en.js 里挑的，专名不算）：不带重音也认得出
const OLD = 'Abandonner|Accueil|Actualiser|Actus|Ajouter|Annuler|Apprendre|Avancement|Cartes|Choisir|Close|Coach|Commencer|Connecter|Continuer|Corps|Course|Courses|Delete|Demain|Details|Dictate|Dicter|Effacer|Encore|Enregistrer|Ensuite|Entretien|Envoyer|Exam|Exercices|Exercises|Facultatif|Fermer|Finish|Finished|Gym|Habitude|Hier|Home|Interview|Learn|Learning|Lesson|Menu|Mesurer|Muscles|News|Next|Objectif|Open|Optional|Outils|Ouvrir|Parcours|Parler|Plan|Planifier|Planning|Poids|Practice|Pratique|Prochaine|Progress|Project|Projects|Projet|Quant|Quiz|Quoi|Radar|Refresh|Remaining|Repos|Retour|Retry|Review|Revoir|Save|Saved|Send|Settings|Sport|Start|Steps|Supprimer|Target|Terminer|Tomorrow|Tools|Volume|Weight|Workbench|Workout|Workouts|Yesterday';

// 在页面里找不是中文的界面字：看得见的字、读屏名、悬停提示、输入框提示。标了 lang="fr" 的是法语内容，代码和图里的字不算
const foreign = words => {
  const FR = /[àâçéèêëîïôùûœ]|\b(le|la|les|des|du|une?|et|jours?|semaine|fait|cours|today|week|done|reps|not yet|aujourd'hui|fran[cç]ais|english)\b/i, WORDS = new RegExp(`\\b(${words})\\b`, 'i'), HAN = /[\u4e00-\u9fff]/, out = [];
  const content = e => e.closest('[lang=fr],code,pre,svg,script,style,textarea,.kc-words');
  const say = (e, t) => { if (t?.trim() && (FR.test(t) || WORDS.test(t)) && !HAN.test(t) && !content(e)) out.push(t.trim().slice(0, 60)); };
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
    let ok = false;
    for (const end = Date.now() + 8000; !ok && Date.now() < end; await sleep(50)) ok = await ev(`document.body?.classList.contains('settled') && document.getElementById('app').innerText.includes(${JSON.stringify(zh)})`).catch(() => false);
    if (!ok) { bad.push(`${hash}：等了 8 秒没画出「${zh}」，页面上是「${await ev(`document.getElementById('app').innerText.replace(/\\s+/g,' ').slice(0,80)`)}」`); continue; }
    const m = await ev(`({ lang: document.documentElement.lang, btn: document.querySelectorAll('.tr-btn,.tr-menu,.i18n').length, title: document.title, text: document.body.textContent, foreign: (${foreign})('${OLD}') })`);
    if (!/^zh/.test(m.lang)) bad.push(`${hash}：<html lang> 是 ${m.lang}`);
    if (m.btn) bad.push(`${hash}：还有 ${m.btn} 个翻译按钮或双语字`);
    if (!/工作台$/.test(m.title)) bad.push(`${hash}：标签页标题是「${m.title}」`);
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
  bad.push(...(await ev(`(${foreign})('${OLD}')`)).map(x => `问 Claude：${x}`));
  bad.push(...asked.filter(p => p.startsWith('/api/i18n/') || p.startsWith('/i18n')).map(p => `还在请求 ${p}`), ...posts.filter(x => x.includes('/api/i18n/')));
  assert.deepEqual([...new Set(bad)], []);
  // 这把尺子自己灵不灵：放几个以前的词进去要找得出，中文和标了 lang=fr 的不算
  assert.deepEqual(await ev(`(()=>{const p=document.createElement('p');p.innerHTML='<b>Planifier</b><b>Sport</b><b>Next workout</b><b title="Outils">AI 学习</b><b lang="fr">Sport</b><b>Python</b>';document.body.append(p);return (${foreign})('${OLD}')})()`), ['Planifier', 'Sport', 'Next workout', 'Outils']);
});
