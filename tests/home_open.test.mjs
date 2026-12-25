// 首页打开：三栏轮廓先同时出来，内容同一帧露；有上次的内容先显示上次的，新的到了原地换、不跳；一个接口慢或坏只影响它自己那格。
// 自带静态服务和编的数据。页面里每一帧记一次各卡的位置、标题和内容看不看得见，只在变了时记
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, localExtra, sleep } from '../tools/browser_helper.mjs';
import { start as startGym } from './gym_coach_fake.mjs';
import { PAGES, homeApi, local, pagesApi, shell } from './home_fake.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };

// 卡 → 一定要看得见的那块内容
const CARDS = { '.dp-day': '.dl-r', '.dp-ai': '.st', '.dw-news': '.nw-top', '.dw-gym': '.hg-main', '.dw-fr': '.fr-k', '.dw-course': '.cr', '.dw-radar': '.rd-h-top', ...local.CARDS };
const ALL = Object.keys(CARDS), SIZES = [[1440, 900], [390, 844]];
const OWNER = { '/api/today': '.dp-day', '/api/log': '.dp-day', '/api/route': '.dp-ai', '/api/weekly': '.dw-news', '/api/progress': '.dw-gym', '/api/gym/volume': '.dw-gym', '/api/french/stats': '.dw-fr', '/api/review': '.dw-course', '/api/radar/domains': '.dw-radar', ...local.OWNER, '/api/week': '.dw-gym' };
const MINE = Object.keys(local.CARDS); // 可选的本机卡：旧数字不显示

function fake(v = 0) { // v 变了 = 数字变了、行数没变
  const home = homeApi(), day = home['/api/week'].days[0].date;
  const step = (w, k) => ({ kind: ['code', 'ai', 'wf', 'iv'][k % 4], id: `${w}-${k}`, week: w, note: '编', min: 20, tag: '', href: '#/learn', ready: true, title: `编的第 ${w} 周第 ${k} 课`, done: w < 3 || w === 3 && k < 1 + v });
  const weeks = [1, 2, 3, 4, 5, 6, 7].map(n => ({ n, title: '编', start: day, goal: '编的目标，写成一行', short: `编站${n}`, optional: n === 7, steps: [], done: n < 3 ? 4 : n === 3 ? 1 + v : 0, total: 4 })), steps = weeks.flatMap(w => [0, 1, 2, 3].map(k => step(w.n, k)));
  return {
    ...home, '/api/version': { web: 'test' },
    '/api/route': { weeks, steps, stray: [], done: 9 + v, total: 28, next: steps[9 + v], core_done: 9 + v, core_total: 24, week: 3, stuck: false, code: { passed: 3 + v, total: 9 }, feedback: { passed: 3 + v, peeked: 1, hard: [] } },
    '/api/body': { goal: { start_kg: 333, target_lo: 323, target_hi: 325 }, lost: 1.5 + v, progress: 0.2, rings: { water: { value: 1500, target: 2500 } } },
    '/api/review': home['/api/review'].map((x, i) => ({ ...x, done: x.done + (i ? 0 : v) })), '/api/review/weights': [{ name: '课程甲', weight: 2 }],
    '/api/log': [{ kind: 'done', day, start: '08:00', title: v ? '' : '法语' }],
    ...local.api(),
  };
}

let api = fake(), lagAll = 0, slow = {}, broken = new Set(), base, br, clock = 10.5, streams = new Set(), hung = new Set(), held = new Set(), posts = [], gym = null;
const reset = () => { api = fake(); lagAll = 0; slow = {}; broken = new Set(); clock = 10.5; hung = new Set(); held.forEach(r => r.destroy()); held.clear(); posts = []; gym = null; };
// 两个写接口：和真的一样，写完之后再读就是新的
const POST = {
  '/api/body/water': () => { const b = api['/api/body'] = structuredClone(api['/api/body']); return { ok: true, ml: b.rings.water.value += 500 }; },
  '/api/log/done': b => { api['/api/log'] = [...api['/api/log'].filter(x => x.start !== b.start || x.title !== b.title), ...(b.done ? [{ kind: 'done', day: b.day, start: b.start, title: b.title }] : [])]; return { ok: true }; },
  '/api/schedule/edit': () => ({ ok: true }),
};
const server = http.createServer(async (q, r) => {
  const at = new URL(q.url, 'http://x'), p = at.pathname, post = at.searchParams.get('post'), f = path.join(WEB, p === '/' ? 'index.html' : p);
  if (p === '/api/events') { streams.add(r); r.on('close', () => streams.delete(r)); return r.writeHead(200, { 'Content-Type': 'text/event-stream' }).write('retry: 60000\n\n'); }
  if (hung.has(p)) return held.add(r); // 一直不回
  if (gym && (p === '/api/body' || p.startsWith('/api/gym/'))) { const x = await fetch(gym.base + q.url); return r.writeHead(x.status, { 'Content-Type': 'application/json' }).end(await x.text()); }
  if (p.startsWith('/api/')) {
    r.setHeader('X-Lag', slow[p] ?? lagAll);
    if (post != null) posts.push([p, JSON.parse(post)]);
    if (post != null && !broken.has(p)) return r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(POST[p](JSON.parse(post))));
    if (broken.has(p) || !(p in api)) return r.writeHead(broken.has(p) ? 500 : 404).end();
    return r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(api[p]));
  }
  if (!fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(p === '/' ? shell(fs.readFileSync(f, 'utf8')) : fs.readFileSync(f));
});
const ev = async e => {
  const r = await br.cdp.send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const until = async (e, what = e, ms = 6000) => { for (const end = Date.now() + ms; Date.now() < end; await sleep(25)) if (await ev(e).catch(() => false)) return; assert.fail(`等不到：${what}`); };

// 页面最前面跑：接口照 X-Lag 慢慢给（不在服务器上等：同站最多 6 条连接，会排成几批）；钟拨到固定的钟点（手机计划卡几行随钟点变），记每一帧、每个接口回来的时刻、报错；__at 加一点就是时间往前走。
// 写接口在页面里改成 GET ?post=：浏览器那道「不许发 POST」的闸照旧开着
const spy = (hour, more) => `(()=>{
  if(location.protocol==='about:')return;
  ${more}
  const D=Date,n=new D();window.__at=new D(n.getFullYear(),n.getMonth(),n.getDate(),0,0,0).getTime()+${hour}*36e5-n.getTime();
  window.Date=class extends D{constructor(...a){a.length?super(...a):super(D.now()+__at)}static now(){return D.now()+__at}};
  window.__log=[];window.__api=[];window.__errs=[];window.__anim=0;
  addEventListener('error',e=>e.message&&__errs.push(e.message));addEventListener('unhandledrejection',e=>__errs.push(String(e.reason)));
  const ce=console.error;console.error=(...a)=>{__errs.push(a.map(String).join(' '));ce(...a)};
  const f=window.fetch;window.fetch=(a,o)=>(o?.method==='POST'?f(a+'?post='+encodeURIComponent(o.body??'null'),{signal:o.signal}):f(a,o)).then(async r=>{await new Promise(k=>setTimeout(k,+r.headers.get('X-Lag')||0));__api.push([new URL(a.url||a,location.href).pathname,performance.now()]);return r});
  const C=${JSON.stringify(CARDS)},vis=e=>!!e&&e.checkVisibility({visibilityProperty:true})&&e.offsetHeight>0;let last='';
  const step=()=>{const H=document.querySelector('.dash');if(H){
    const s={title:[],body:[],box:{}};
    for(const [c,b] of Object.entries(C)){const x=H.querySelector(c);if(!x)continue;const o=c==='.dw-gym'?x.parentNode:x;
      if(vis(c==='.dp-day'&&innerWidth<821?x:x.querySelector('.dw-t')))s.title.push(c);if([...x.querySelectorAll(b)].some(vis))s.body.push(c);s.box[c]=[o.offsetLeft,o.offsetTop,o.offsetWidth,o.offsetHeight]}
    const k=JSON.stringify(s);if(k!==last){last=k;__log.push({t:performance.now(),...s})}
    for(const a of document.getAnimations()){const t=a.effect.getComputedTiming();if(t.endTime!==Infinity&&a.effect.target?.closest('.dash'))__anim=Math.max(__anim,t.endTime)}
  }requestAnimationFrame(step)};requestAnimationFrame(step)})()`;
let injected;
async function open([w, h], { keep = false, more = '', hash = '' } = {}) {
  if (!keep) await ev('try{localStorage.clear();sessionStorage.clear()}catch{}');
  if (injected) await br.cdp.send('Page.removeScriptToEvaluateOnNewDocument', { identifier: injected });
  injected = (await br.cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: spy(clock, more) })).identifier;
  await br.cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 821 });
  await br.cdp.send('Page.navigate', { url: 'about:blank' });
  await until("location.href==='about:blank'", '空白页'); // 没落地就再跳，后一次偶尔会被吞掉，一直等
  await br.cdp.send('Page.navigate', { url: `${base}/${hash}` });
  await until(`!!document.querySelector('${hash ? '#app>*' : '.dash'}')`, '首页');
}
const done = async () => { await until("document.body.classList.contains('settled')", '全部画完', 9000); await ev('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))'); }; // 再等两帧，最后那帧也记下
const read = () => ev('({log:__log,api:__api,errs:__errs,anim:__anim})');
const ms = x => `${Math.round(x)} 毫秒`;
// 从露出内容那帧起，各卡（except 除外）最多挪了多少
const moved = (log, except) => { const from = log.find(x => x.body.length), out = []; for (const x of log.slice(log.indexOf(from) + 1)) for (const c of ALL) if (c !== except && x.box[c]) { const d = Math.max(...x.box[c].map((n, i) => Math.abs(n - (from.box[c]?.[i] ?? -999)))); if (d > 1) out.push(`${c} 挪了 ${d}px`); } return [...new Set(out)]; };

test.before(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${server.address().port}`;
  br = await launchHeadlessBrowser('home-open-');
  await installReadOnlyFetchGuard(br.cdp, { expectedOrigin: base, allowedFontOrigins: getAllowedFontOrigins(), onBlocked() {} });
}, { timeout: 60_000 });
test.after(async () => { server.close(); server.closeAllConnections(); await br?.close(); }, { timeout: 15_000 });

for (const size of SIZES) test(`接口全慢 3 秒：轮廓先一起出来，内容同一帧露；再开先看到上次的，新的到了不挪（${size.join('×')}）`, { timeout: 60_000 }, async () => {
  reset();
  lagAll = 3000;
  await open(size);
  await done();
  let r = await read(), first = Math.min(...r.api.map(x => x[1]));
  const outline = r.log.find(x => x.title.length === ALL.length), body = r.log.filter(x => x.body.length);
  assert.ok(outline && outline.t < first, `轮廓该在接口回来（${ms(first)}）前同时出现，实际 ${outline ? ms(outline.t) : '没有'}`);
  assert.deepEqual(r.log[0].title, ALL, '轮廓一出来就是全的');
  assert.deepEqual(body[0].body, ALL, '内容同一帧露出');
  assert.deepEqual(r.errs, []);
  api = fake(1); // 数字变了，行数没变
  await open(size, { keep: true });
  if (local.BTN && size[0] > 820) assert.equal(await ev(`document.querySelector('${local.BTN}').checkVisibility()`), true, '可选的入口一开始就在，不等读到了再把别的按钮推开');
  await done();
  r = await read(); first = Math.min(...r.api.map(x => x[1]));
  const want = ALL.filter(c => !MINE.includes(c)), old = r.log.find(x => want.every(c => x.body.includes(c)));
  assert.ok(old && old.t < first, `上次的内容该在接口回来（${ms(first)}）前同时出现，实际 ${old ? ms(old.t) : '没有'}`);
  assert.equal(r.log.find(x => x.body.length), old, '上次的内容同一帧露出');
  assert.deepEqual(MINE.filter(c => old.body.includes(c)), [], '本机卡的金额不显示旧的');
  assert.deepEqual(moved(r.log), []);
  assert.match(await ev("document.querySelector('.dw-course .dw-m').textContent"), /^7\/19$/, '新数据换上了');
  assert.equal(await ev("document.querySelector('.dash').hasAttribute('aria-busy')"), false);
  const all = await ev('JSON.stringify({...localStorage})+JSON.stringify({...sessionStorage})');
  assert.deepEqual(local.SECRET.filter(x => all.includes(x)), [], '金额和户名不进本机存储');
});

for (const size of SIZES) test(`只有一个接口慢：别的卡同一帧露、不等它也不被它推动（${size.join('×')}）`, { timeout: 90_000 }, async () => {
  const bad = [];
  for (const [p, card, at = 10.5] of [...Object.entries(OWNER), ['/api/today', '.dp-day', 14.5]]) { // 14:30 有过期没勾的，手机计划卡多一行
    reset();
    clock = at;
    slow = { [p]: 1800 };
    await open(size);
    await done();
    const { log, api: got, errs } = await read(), back = got.find(x => x[0] === p)[1], body = log.filter(x => x.body.length), rest = ALL.filter(c => c !== card);
    const f = body[0];
    if (JSON.stringify(f.body) !== JSON.stringify(rest)) bad.push(`${p}：先露出来的是 ${f.body.join(' ')}`);
    if (f.t > back - 600) bad.push(`${p}：别的卡等了它，${ms(f.t)} 才露，它 ${ms(back)} 回来`);
    if (card && !f.title.includes(card)) bad.push(`${p}：${card} 连占位都没有`);
    if (body.at(-1).body.length !== ALL.length) bad.push(`${p}：${card} 最后没画出来`);
    bad.push(...moved(log, card).map(x => `${p}：${x}`), ...errs.map(x => `${p}：${x}`));
  }
  assert.deepEqual(bad, []);
});

test('一个接口坏了：只有它那格写没读到，别的卡照常', { timeout: 60_000 }, async () => {
  const bad = [];
  for (const [p, card] of Object.entries(OWNER)) {
    if (['/api/log', '/api/gym/volume', '/api/week'].includes(p) || p in local.OWNER) continue; // 这几个有别的样子：勾先空着、写「—」、从没配过就不出现、少一个钟点
    reset();
    broken = new Set([p]);
    await open(SIZES[0]);
    await done();
    const says = await ev(`${JSON.stringify(ALL)}.filter(c=>/读不到/.test(document.querySelector('.dash '+c)?.textContent||''))`), { log } = await read();
    if (JSON.stringify(says) !== JSON.stringify([card])) bad.push(`${p}：写「读不到」的是 ${says.join(' ') || '没有'}`);
    if (log.at(-1).body.length !== ALL.length - 1) bad.push(`${p}：露出内容的只有 ${log.at(-1).body.join(' ')}`);
  }
  assert.deepEqual(bad, []);
});

test('隔了一天：计划、打卡、喝水不拿昨天的来显示，别的卡先看到上次的', { timeout: 60_000 }, async () => {
  reset();
  clock = TUE; // 固定在一周中间，别跨到下一周
  await open(SIZES[0]);
  await done();
  assert.equal(await ev("document.querySelector('.hg-water').checkVisibility()"), true);
  clock += 24;
  lagAll = 2000;
  await open(SIZES[0], { keep: true });
  await sleep(300);
  const now = await ev("({day:document.querySelector('.dp-day .dw-b').innerText,done:document.querySelectorAll('.dl-ck[aria-pressed=true]').length,now:document.querySelector('.hd-now').textContent,water:document.querySelector('.hg-water').checkVisibility()})"), { log } = await read();
  assert.deepEqual(now, { day: '', done: 0, now: '', water: false });
  assert.deepEqual(log.find(x => x.body.length).body, ALL.filter(c => !['.dp-day', '.dw-radar', ...MINE].includes(c)));
  await done();
  assert.equal((await read()).log.at(-1).body.length, ALL.length);
});

test('存的内容坏了、放不下：当没有，不报错', { timeout: 60_000 }, async () => {
  const day = 'new Date(Date.now()-new Date().getTimezoneOffset()*6e4).toISOString().slice(0,10)';
  const junk = {
    不是JSON: k => `localStorage.setItem(k,'{坏')`, 是数字: () => `localStorage.setItem(k,'7')`, 是空: () => `localStorage.setItem(k,'null')`, 内容不对: () => `localStorage.setItem(k,JSON.stringify({at:1,day:DAY,data:{}}))`, 内容是数字: () => `localStorage.setItem(k,JSON.stringify({at:1,day:DAY,data:7}))`,
  };
  for (const [name, set] of Object.entries(junk)) {
    reset();
    await open(SIZES[0]);
    await done();
    const n = await ev(`(()=>{const DAY=${day};let n=0;for(const k of Object.keys(localStorage))if(k.startsWith('wb_last:')){n++;${set()}}return n})()`);
    assert.ok(n >= 7, `按接口分开存，实际 ${n} 份`);
    await open(SIZES[0], { keep: true });
    await done();
    const { log, errs } = await read();
    assert.deepEqual(errs, [], name);
    assert.deepEqual(log.at(-1).body, ALL, name);
  }
  reset();
  await open(SIZES[0], { more: "Storage.prototype.setItem=()=>{throw new DOMException('满了','QuotaExceededError')};" });
  await done();
  const { log, errs } = await read();
  assert.deepEqual(errs, []);
  assert.deepEqual(log.at(-1).body, ALL);
});

test('入场动画不超过 300 毫秒；系统要求减少动效就不放', { timeout: 60_000 }, async () => {
  for (const calm of [false, true]) {
    await br.cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: calm ? 'reduce' : 'no-preference' }] });
    for (const keep of [false, true]) {
      reset();
      await open(SIZES[0], { keep });
      await done();
      const { anim } = await read();
      assert.ok(calm ? anim <= 1 : anim > 100 && anim <= 300, `${calm ? '减少动效' : '平时'}、${keep ? '再开' : '首次'}：最长 ${anim} 毫秒`);
    }
  }
  await br.cdp.send('Emulation.setEmulatedMedia', { features: [] });
});

test('切到别页再回来、断线重连、实时更新都还换得上新的', { timeout: 60_000 }, async () => {
  const count = "document.querySelector('.dw-course .dw-m').textContent";
  reset();
  await open(SIZES[0]);
  await done();
  assert.equal(await ev(count), '6/19');
  api = fake(1);
  for (const s of streams) s.write('data: {"kind":"review"}\n\n');
  await until(`${count}==='7/19'`, '实时更新');
  api = fake(2);
  for (const s of streams) s.destroy();
  await until(`${count}==='8/19'`, '断线重连后补读');
  await ev("location.hash='#/radar'");
  await until("!document.querySelector('.dash')", '离开首页');
  api = fake(1);
  lagAll = 800;
  await ev("window.__log.length=0;location.hash='#/'");
  await until("!!document.querySelector('.dash')");
  await until(`${count}==='8/19'`, '回来先看到上次的', 500);
  await until(`${count}==='7/19'`, '再换成新的');
  assert.deepEqual(moved((await read()).log), []);
  assert.deepEqual((await read()).errs, []);
});

test('窄电脑（900、860 宽）：可选的入口在不在，哪一页的顶栏都不撑宽', { timeout: 90_000 }, async t => {
  const bad = [], coach = await startGym();
  coach.use('A');
  t.after(() => coach.close());
  for (const on of [true, false]) {
    reset();
    Object.assign(api, pagesApi());
    if (!on) Object.assign(api, local.OFF);
    gym = coach;
    for (const w of [900, 860]) {
      await open([w, 800]);
      await done();
      if (local.BTN) assert.equal(await ev(`document.querySelector('${local.BTN}').checkVisibility()`), on, '可选的入口');
      for (const to of ['', 'week', 'review', 'gym', 'gym/train', 'learn', 'code', 'french', 'radar', ...(localExtra.ROUTES ?? [])]) {
        const says = PAGES.find(x => x[0] === `#/${to}`)?.[1];
        assert.ok(says, `#/${to} 在 PAGES 里没写画好了看得到什么`);
        await ev(`location.hash='#/${to}'`);
        await until(`document.body.classList.contains('settled')&&document.getElementById('app').innerText.includes(${JSON.stringify(on || !local.OFF || !local.OFF['/api/' + to] ? says : '')})`, `${w} #/${to} 画出「${says}」`, 8000);
        const over = await ev('document.documentElement.scrollWidth-innerWidth'), gone = await ev("[...document.querySelectorAll('header :is(a,button)')].filter(e=>e.checkVisibility()).filter(e=>{const r=e.getBoundingClientRect();return r.left<0||r.right>innerWidth}).map(e=>e.className)");
        if (over > 0 || gone.length) bad.push(`${on ? '有' : '没有'}可选入口 ${w} #/${to}：多出 ${over}px ${gone}`);
      }
    }
  }
  assert.deepEqual(bad, []);
});

// ===== 点过之后、换了天、一直不回：旧的回答和旧的日子都不能冒充新的 =====
const later = "document.querySelector('.dl-ck[aria-label$=\"阅读\"]')", water = "document.querySelector('.hg-water').textContent.replace('+','')";
// 每一帧记一次喝水的数和「阅读」的勾，中间闪过一下旧的也算
const watch = () => ev(`(()=>{const S=window.__seq={water:[],read:[]},put=(a,v)=>{if(a.at(-1)!==v)a.push(v)};const f=()=>{put(S.water,${water});put(S.read,${later}?.getAttribute('aria-pressed')??null);requestAnimationFrame(f)};f()})()`);
const stored = u => ev(`JSON.parse(Object.entries({...localStorage}).find(([k])=>k.startsWith('wb_last:')&&k.endsWith('${u}'))?.[1]??'null')?.data??null`);
const back = (u, n = 1) => until(`__api.filter(x=>x[0]==='${u}').length>=${n}`, `${u} 第 ${n} 次回来`);
const text = s => ev(`document.querySelector('.dash ${s}')?.innerText??''`);

for (const keep of [true, false]) test(`首批还没回就点喝水、点打勾：回答晚到也不退回去、不存旧的（${keep ? '再开' : '首次打开'}）`, { timeout: 60_000 }, async () => {
  reset();
  if (keep) { await open(SIZES[0]); await done(); }
  slow = { '/api/week': 2500, '/api/log': 2500 }; // 健身卡、计划卡各有一个最慢的，点之前那份 2.5 秒后才齐
  await open(SIZES[0], { keep });
  if (keep) {
    await until(`${later}&&!document.querySelector('.hg-water').hidden`, '上次的内容');
    slow = {}; // 点之后发的很快就回
    await watch();
    await ev(`document.querySelector('.hg-water').click();${later}.click()`);
    await until(`${water}==='2 / 2.5 L'&&${later}.getAttribute('aria-pressed')==='true'`, '点了就变', 2000);
  } else { // 没有上次的：第一批到齐才有按钮，点了立刻又来一次实时更新，它比写的先发、比写的晚回
    await until(`${later}&&!document.querySelector('.hg-water').hidden`, '画出来');
    slow = { '/api/week': 1500, '/api/log': 1500 };
    await watch();
    for (const s of streams) s.write('data: {"kind":"log"}\n\n');
    await sleep(200);
    slow = {};
    await ev(`document.querySelector('.hg-water').click();${later}.click()`);
  }
  await back('/api/week', keep ? 2 : 3);
  await back('/api/log', keep ? 2 : 3);
  await done();
  assert.deepEqual(await ev('__seq'), { water: ['1.5 / 2.5 L', '2 / 2.5 L'], read: ['false', 'true'] });
  assert.equal((await stored('/api/body')).rings.water.value, 2000);
  assert.deepEqual((await stored('/api/log')).map(x => x.title), ['法语', '阅读']);
  assert.deepEqual(posts.map(x => x[0]).sort(), ['/api/body/water', '/api/log/done']);
  assert.deepEqual((await read()).errs, []);
});

test('连点两次喝水记两次，最后是两次后的量；喝水成功后重读一次健身卡', { timeout: 60_000 }, async () => {
  reset();
  await open(SIZES[0]);
  await done();
  slow = { '/api/body/water': 300 };
  const n = await ev("__api.filter(x=>x[0]==='/api/body').length");
  await watch();
  await ev("const b=document.querySelector('.hg-water');b.click();b.click()");
  await until(`${water}==='2.5 / 2.5 L'`, '两次后的量');
  await back('/api/body', n + 1);
  await sleep(300);
  assert.equal(posts.length, 2);
  assert.deepEqual((await ev('__seq')).water.at(-1), '2.5 / 2.5 L');
  assert.equal((await stored('/api/body')).rings.water.value, 2500);
});

test('点喝水只作废身体那份存货，健身卡另外四份还在', { timeout: 60_000 }, async () => {
  reset();
  await open(SIZES[0]);
  await done();
  slow = { '/api/body/water': 1500 };
  await ev("document.querySelector('.hg-water').click()");
  await sleep(100);
  const has = {};
  for (const u of ['/api/progress', '/api/gym/next', '/api/gym/volume', '/api/week', '/api/body']) has[u] = await stored(u) != null;
  assert.deepEqual(has, { '/api/progress': true, '/api/gym/next': true, '/api/gym/volume': true, '/api/week': true, '/api/body': false });
  await until(`${water}==='2 / 2.5 L'`, '记上了');
});

test('喝水、打勾没记上：说一声，数字和勾回到原样，还能再点', { timeout: 60_000 }, async () => {
  reset();
  await open(SIZES[0], { more: 'window.__said=[];window.alert=m=>__said.push(m);' });
  await done();
  broken = new Set(['/api/body/water', '/api/log/done']);
  await ev(`document.querySelector('.hg-water').click();${later}.click()`);
  await until("/没记上/.test(document.querySelector('.hg-water').textContent)&&__said.length===1", '说一声');
  await until(`${water}==='1.5 / 2.5 L'`, '回到原样');
  broken = new Set();
  await ev(`document.querySelector('.hg-water').click();${later}.click()`);
  await until(`${water}==='2 / 2.5 L'&&${later}.getAttribute('aria-pressed')==='true'`, '再点记上了');
});

// 定时器快 50 倍、超时短到十分之一，记下要的是多少毫秒；__frozen = 手机在后台，定时器不走
const FAST = '{const si=window.setInterval,to=AbortSignal.timeout.bind(AbortSignal);window.__to=[];window.setInterval=(f,ms,...a)=>si(()=>window.__frozen||f(...a),ms>=15000?ms/50:ms);AbortSignal.timeout=ms=>{__to.push(ms);return to(ms/10)}}';
const MAIN = Object.keys(OWNER).filter(p => !(p in local.OWNER));
const TUE = 10.5 + 24 * ((2 - new Date().getDay() + 7) % 7), SUN = 10.5 + 24 * ((7 - new Date().getDay()) % 7);
// 今天都做完了、喝了水、法语练完了；明天是另一份
function eve() { reset(); clock = 23.8; api['/api/french/today'] = { cards: [], minutes: 0, done: 5, spoke: 12 }; }
function morrow() {
  api = fake(1);
  api['/api/today'] = { rows: [['08:00', '09:00', '第二天的早课', 'class'], ['20:00', '21:00', '第二天的晚课', 'flex']] };
  api['/api/log'] = [];
  api['/api/body'].rings.water.value = 0;
  api['/api/french/today'] = { cards: [1, 2], minutes: 4, done: 0, spoke: 0 };
}
const nextDay = async () => {
  await until("/第二天的早课/.test(document.querySelector('.dp-day').innerText)", '第二天的日程');
  await until(`${water}==='0 / 2.5 L'`, '第二天的喝水');
  await until("/^2/.test(document.querySelector('.fr-k').innerText)", '第二天的法语');
  assert.doesNotMatch(await text('.dw-fr'), /今天做完了|练完了/);
};
for (const how of ['一直开着', '手机从后台回来']) test(`过了零点（${how}）：首页所有卡都重读，换成第二天的`, { timeout: 60_000 }, async () => {
  eve();
  await open(how === '一直开着' ? SIZES[0] : SIZES[1], { more: FAST });
  await done();
  assert.match(await text('.dw-fr'), /今天做完了/);
  morrow();
  await ev(`window.__frozen=${how !== '一直开着'};window.__n=__api.length;window.__at+=12e5`);
  if (how !== '一直开着') { await sleep(150); await ev("document.dispatchEvent(new Event('visibilitychange'))"); }
  if (how === '一直开着') await nextDay();
  else await until("/第二天的/.test(document.querySelector('.dp-day').innerText)&&/^2/.test(document.querySelector('.fr-k').innerText)&&/^0/.test(document.querySelector('.hg-water').textContent)", '回来就换，不等定时器', 3000);
  const asked = await ev('[...new Set(__api.slice(__n).map(x=>x[0]))]');
  assert.deepEqual(MAIN.filter(p => !asked.includes(p)), [], '这些没重读');
  assert.deepEqual((await read()).errs, []);
});

test('手机的钟快几秒：零点那次拿到的还是昨天的，过几秒自己再读一次', { timeout: 60_000 }, async () => {
  eve();
  await open(SIZES[0]); // 不加快定时器：这次读到了，每分钟那次不会再读
  await done();
  const n = await ev("__api.filter(x=>x[0]==='/api/today').length");
  await ev('window.__at+=12e5');
  await back('/api/today', n + 1);
  await sleep(300);
  morrow();
  await until("/第二天的早课/.test(document.querySelector('.dp-day').innerText)", '第二天的日程', 9000);
  await nextDay();
});

test('零点那次没读到：昨天的日程、喝水、「今天做完了」不挂在今天下面；过一会儿自己读到', { timeout: 60_000 }, async () => {
  eve();
  await open(SIZES[0], { more: FAST });
  await done();
  morrow();
  broken = new Set(MAIN);
  await ev('window.__at+=12e5');
  await until("!/今天做完了|练完了/.test(document.querySelector('.dw-fr').innerText)", '法语不写昨天的「今天做完了」');
  await until("/读不到今天的日程/.test(document.querySelector('.dp-day').innerText)", '日程写读不到');
  assert.doesNotMatch(await text('.dp-day'), /阅读|项目/);
  assert.equal(await ev("document.querySelector('.hg-water').checkVisibility()"), false, '昨天喝的水');
  assert.doesNotMatch(await text('.hd-now'), /阅读|项目|安排都过了|都做完了/);
  assert.equal(await stored('/api/today').then(x => x && x.rows[0][2]), '法语', '存着的还是昨天那份，带着昨天的日期');
  broken = new Set();
  await nextDay();
});

test('接口一直不回：15 秒算没读到，写「读不到」、撤掉 aria-busy；有上次的就留着，标一句「没更新到」', { timeout: 60_000 }, async () => {
  reset();
  hung = new Set(['/api/route', '/api/french/stats']);
  await open(SIZES[0], { more: FAST });
  await done();
  assert.match(await text('.dp-ai'), /读不到学习路线/);
  assert.match(await text('.dw-fr'), /读不到纠错本/);
  assert.equal(await ev("document.querySelector('.dash').hasAttribute('aria-busy')"), false);
  assert.deepEqual(await ev('[...new Set(__to)]'), [15000]);
  hung = new Set();
  await until("!/读不到/.test(document.querySelector('.dash').innerText)", '通了自己好');
  for (const size of SIZES) {
    reset();
    await open(size);
    await done();
    hung = new Set(MAIN);
    await open(size, { keep: true, more: FAST });
    await done();
    const stale = `[...document.querySelectorAll('.dash .dw-old')].filter(e=>e.checkVisibility()).map(e=>'.'+[...e.closest('.dp,.dw').classList].find(c=>c.includes('-')))`, want = ALL.filter(c => !MINE.includes(c));
    assert.deepEqual((await ev(stale)).sort(), want.sort(), `${size}：标着「没更新到」的`);
    assert.deepEqual((await read()).log.at(-1).body.filter(c => !MINE.includes(c)).sort(), want.sort(), `${size}：上次的内容还在`);
    assert.deepEqual(moved((await read()).log), [], '多这句不推动别的卡');
    assert.deepEqual(await ev("[...document.querySelectorAll('.dash .dw-old')].filter(e=>e.checkVisibility()).filter(e=>{const r=e.getBoundingClientRect();return !e.closest('.dp,.dw').contains(document.elementFromPoint(r.right-2,r.top+r.height/2))}).map(e=>e.closest('.dp,.dw').className)"), [], `${size}：这句没被别的压住`);
    hung = new Set();
    await until(`!${stale}.length`, '读到了就撤掉');
  }
});

test('手机上标着「没更新到」时喝水的数还看得见，点「+」看得到变，和那句、标题都不叠', { timeout: 60_000 }, async () => {
  const geo = `(()=>{const q=s=>document.querySelector('.dash .gy '+s),r=q('.hg-water').getBoundingClientRect(),n=q('.hg-water>span'),t=q('.dw-old').getBoundingClientRect(),h=[...q('.dw-t').childNodes].at(-1),R=document.createRange();R.selectNodeContents(q('.dw-t'));const w=document.createRange();w.selectNodeContents(n);return {shown:parseFloat(getComputedStyle(n).fontSize)>=11&&w.getBoundingClientRect().width>4,num:n.textContent,old:q('.dw-old').checkVisibility(),gap:Math.round(r.left-t.right),gap2:Math.round(t.left-R.getBoundingClientRect().right),tall:q('.dw-h').offsetHeight,out:document.documentElement.scrollWidth-innerWidth}})()`;
  const bad = [];
  for (const size of [[390, 844], [375, 667], [360, 740], [320, 568]]) {
    reset();
    await open(size);
    await done();
    const tall = await ev("document.querySelector('.dash .gy .dw-h').offsetHeight");
    hung = new Set(MAIN);
    await open(size, { keep: true, more: FAST });
    await done();
    for (const num of ['1.5', '2']) {
      const g = await ev(geo);
      if (!(g.shown && g.old && g.num === num && g.gap >= 0 && g.gap2 >= 0 && g.tall === tall && g.out <= 0)) bad.push(`${size.join('×')} ${JSON.stringify(g)}`);
      if (num === '1.5') { await ev("document.querySelector('.hg-water').click()"); await until("document.querySelector('.hg-water>span').textContent==='2'", '点了就变'); }
    }
  }
  assert.deepEqual(bad, []);
});

test('/api/week 第一次没读到：过一会儿自己再试，几点练补上', { timeout: 60_000 }, async () => {
  reset();
  broken = new Set(['/api/week']);
  await open(SIZES[0], { more: FAST });
  await done();
  assert.doesNotMatch(await text('.hg-next'), /13:00/);
  broken = new Set();
  await until("/13:00/.test(document.querySelector('.hg-next').innerText)", '几点练');
});

test('只存首页用到的字段：体重记录、睡眠步数、教练的话、停练部位、备注、练习句子都不进本机；旧格式的存货清掉', { timeout: 60_000 }, async () => {
  const PRIV = '编的私事';
  reset();
  Object.assign(api['/api/body'], { weights: [{ day: '2026-01-01', kg: 77.7, note: PRIV }], adjusts: [PRIV], week: [{ sleep: 444, steps: 5555 }], plan: PRIV });
  Object.assign(api['/api/body'].goal, { note: PRIV });
  Object.assign(api['/api/body'].rings, { sleep: { value: 444 }, steps: { value: 5555 } });
  Object.assign(api['/api/gym/next'], { pains: [{ region: 'x', zh: PRIV }], stopped_muscles: [PRIV], pairs: [{ a: { zh: PRIV } }], tired: { why: PRIV }, coach: { mode: 'train', why: PRIV, note: PRIV, changes: [PRIV], acute: false, cardio_min: null } });
  api['/api/log'] = [...api['/api/log'].map(x => ({ ...x, note: PRIV })), { kind: 'ask', day: api['/api/log'][0].day, title: PRIV }];
  api['/api/french/today'] = { cards: [{ front: PRIV }, { front: PRIV }], minutes: 5, done: 0, spoke: 12, scene: PRIV };
  api['/api/review'].forEach(x => { x.items = [{ text: PRIV }]; x.next_step = PRIV; });
  api['/api/week'].days.forEach(x => { x.note = PRIV; });
  api['/api/review/weights'].forEach(x => { x.code = 'X1'; }); // 点开弹窗要用
  await open(SIZES[0]);
  await ev(`localStorage.setItem('wb_last:/api/body',JSON.stringify({at:1,day:'2026-01-01',data:{weights:[{kg:77.7}],goal:{start_kg:99}}}));localStorage.setItem('wb_last:/api/old',JSON.stringify({at:1,day:'2026-01-01',data:'${PRIV}'}))`);
  await open(SIZES[0], { keep: true });
  await done();
  const all = await ev("Object.fromEntries(Object.entries({...localStorage}).filter(([k])=>k.startsWith('wb_last:')))"), dump = JSON.stringify(all).replace(/\\*"at\\*":\d+/g, ''); // 去掉存的时刻：那串数字里碰巧会有「333」
  assert.deepEqual(Object.keys(all).filter(k => !k.startsWith('wb_last:2:')), [], '旧格式的');
  for (const x of [PRIV, '77.7', '444', '5555', '333', '99']) assert.ok(!dump.includes(x), `本机里有 ${x}`);
  const keys = async u => Object.keys(await stored(u)).sort();
  assert.deepEqual([await keys('/api/body'), Object.keys((await stored('/api/body')).rings), Object.keys((await stored('/api/body')).goal).sort()], [['goal', 'lost', 'progress', 'rings'], ['water'], ['hi', 'lo']]);
  assert.deepEqual(await keys('/api/gym/next'), ['coach', 'day', 'days', 'kind', 'title', 'week']);
  assert.deepEqual(Object.keys((await stored('/api/gym/next')).coach).sort(), ['acute', 'cardio_min', 'mode']);
  assert.deepEqual((await stored('/api/log')).map(x => Object.keys(x).sort()), [['day', 'kind', 'start', 'title']]);
  assert.deepEqual(await stored('/api/french/today'), { cards: { length: 2 }, minutes: 5, done: 0, spoke: 12 });
  assert.match(await text('.hg-goal'), /已减 1\.5 \/ 8–10 kg/, '画出来的和以前一样');
  await ev("document.querySelector('.dl-r button:not(.dl-ck)').click()");
  const why = await ev('new Promise(r=>setTimeout(()=>r(document.querySelector("#modal").innerText),300))');
  assert.match(why, new RegExp('为什么这样排[^]*' + PRIV), '备注不存，点开照样看得到');
});

test('隔天再开不显示旧的「还有 N 天考试」和旧头条；跨了周，第 N 周和旧新闻也不显示', { timeout: 60_000 }, async () => {
  for (const [from, week] of [[TUE, true], [SUN, false]]) {
    reset();
    clock = from;
    api['/api/review'][0].days_left = 9;
    await open(SIZES[0]);
    await done();
    assert.match(await text('.cr-foot'), /课程甲 还有 9 天考试/);
    assert.match(await text('.dp-ai'), /第 3 周/);
    clock += 24;
    lagAll = 2000;
    await open(SIZES[0], { keep: true });
    await sleep(300);
    const inDom = s => ev(`document.querySelector('.dash ${s}')?.textContent??''`); // 旧的一半以上不作数时整页先等着，藏着的也不许有旧的
    assert.doesNotMatch(await inDom('.dw-course'), /天考试|考试日期还没填/);
    assert.match(await inDom('.dw-course'), /课程甲[\s\S]*先复习/, '做了几项照旧');
    assert.equal(await inDom('.dw-radar .dw-b'), '');
    assert.equal(/第 3 周/.test(await inDom('.dp-ai')), week, '第 N 周');
    assert.equal(/编的新闻一/.test(await inDom('.dw-news')), week, '本周大事');
    await done();
    assert.match(await text('.cr-foot'), /还有 9 天考试/);
  }
});

test('新闻还没到就点开：写「正在读」，到了自己换上', { timeout: 60_000 }, async () => {
  reset();
  slow = { '/api/weekly': 2500 };
  await open(SIZES[0]);
  await until("!document.querySelector('.dash').classList.contains('wait')", '先露出来');
  await ev("document.querySelector('.dw-news').click()");
  const box = "document.querySelector('#modal').innerText";
  assert.match(await ev(box), /正在读/);
  assert.doesNotMatch(await ev(box), /读不到|还没有/);
  await until(`/编的新闻一/.test(${box})&&!/正在读/.test(${box})`, '到了换上');
});

test('快速输入：晚上、今晚、中午、凌晨、早上、下午都认得对，晚上 12 点是第二天 0 点', { timeout: 90_000 }, async () => {
  const day = k => { const t = new Date(Date.now() + k * 864e5); return new Date(t - t.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); }, last = '日一二三四五六'[new Date(Date.now() + 6 * 864e5).getDay()], two = '日一二三四五六'[new Date(Date.now() + 2 * 864e5).getDay()];
  const WANT = [['今晚8点 看书', 0, '20:00', '看书'], ['晚上8点 看书', 0, '20:00', '看书'], ['晚上8:30 看书', 0, '20:30', '看书'], ['晚上11点半 看书', 0, '23:30', '看书'], ['晚上12点 看书', 1, '00:00', '看书'], ['今晚12点 看书', 1, '00:00', '看书'], [`周${two} 晚上12点 看书`, 3, '00:00', '看书'],
    ['下午3点 看书', 0, '15:00', '看书'], ['早上8点 看书', 0, '08:00', '看书'], ['中午12点 看书', 0, '12:00', '看书'], ['凌晨1点 看书', 0, '01:00', '看书'], [`周${two} 下午3点半 看书 1.5 小时`, 2, '15:30', '看书'],
    ['晚上11点50 看书', 0, '23:50', '看书'], ['明晚8点 看书', 1, '20:00', '看书'], ['明天晚上8点 看书', 1, '20:00', '看书'], ['明晚12点 看书', 2, '00:00', '看书'], ['8：30 看书', 0, '08:30', '看书'], ['晚上8：30 看书', 0, '20:30', '看书']];
  const min = t => +t.slice(0, 2) * 60 + +t.slice(3), hm = m => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; // 没说多久就是 1 小时
  const bad = [];
  reset();
  api['/api/log'] = [];
  for (const [size, plus, box, sel, at, save] of [[SIZES[0], '.wks-planbtn', '#wksNlpIn', '#wksNDay', '#wksNTime', '#wksNSave'], [SIZES[1], '.wks-mplus', '#wksMaIn', '#wksMaDay', '#wksMaTime', '#wksMaSave']]) {
    await open(size, { hash: '#/week' });
    await until(`document.querySelector('${plus}')&&document.body.classList.contains('settled')`, '周计划');
    for (const [say, d, time, title] of WANT) {
      posts = [];
      await ev("document.querySelector('[data-mdi=\"0\"]')?.click()"); // 手机存完会翻到那一天，默认就是那天；翻回今天
      await ev(`document.querySelector('${plus}').click()`);
      await until(`document.querySelector('${box}')`);
      // 一个字一个字打：每打一个字都重认一遍，不能一遍遍往后加一天
      const seen = await ev(`(()=>{const i=document.querySelector('${box}');for(const c of ${JSON.stringify(say)}){i.value+=c;i.dispatchEvent(new Event('input',{bubbles:true}))}const r=[document.querySelector('${sel}').value,document.querySelector('${at}').value],B=i.closest('.wks-drawer,.wks-msheet')??document.body;r.see=B.querySelector('.wks-nlpchips')?.textContent.replace(/\\s+/g,' ')??'';r.say=B.querySelector('.wks-nlpsay')?.textContent??'';document.querySelector('${save}').click();return {f:[...r],see:r.see,say:r.say}})()`), got = seen.f;
      await until(`!document.querySelector('${box}')?.checkVisibility()`, `${size[0]} 宽「${say}」存完收起`).catch(() => {}); // 没存上下面会说；没收起就打下一条会接在后面
      const p = posts[0]?.[1];
      if (got.join() !== [d, time].join() || p?.day !== day(d) || p?.start !== time || p?.title !== title) bad.push(`${size[0]} 宽「${say}」：框里是第 ${got[0]} 天 ${got[1]}，存的是 ${p ? `${p.day === day(d) ? '对的那天' : p.day} ${p.start}「${p.title}」` : '没存'}`);
      const end = hm(Math.min(23 * 60 + 59, min(time) + (say.includes('1.5 小时') ? 90 : 60)));
      if (p?.end !== end || !seen.see.includes(`${p?.start}–${p?.end}`)) bad.push(`${size[0]} 宽「${say}」：该到 ${end}，存的到 ${p?.end}，预览写「${seen.see}」`);
      if (/当天最晚排到 23:59/.test(seen.say) !== (end === '23:59') || /6 点前的不在周计划/.test(seen.say) !== time < '06:00') bad.push(`${size[0]} 宽「${say}」：说的是「${seen.say}」`);
    }
    posts = [];
    await ev(`document.querySelector('${plus}').click()`);
    await until(`document.querySelector('${box}')`);
    const err = await ev(`(async()=>{const i=document.querySelector('${box}');i.value='周${last} 晚上12点 看书';i.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('${save}').click();await new Promise(r=>setTimeout(r,60));return [...document.querySelectorAll('.wks-err')].map(e=>e.textContent).join('')})()`);
    if (posts.length || !/第二天 0 点/.test(err)) bad.push(`${size[0]} 宽，最后一天的晚上 12 点：${posts.length ? '存成了 ' + posts[0][1].day + ' ' + posts[0][1].start : '没存'}，说的是「${err}」`);
  }
  assert.deepEqual(bad, []);
});

const WEEKS = [[SIZES[0], '.wks-planbtn', '#wksNlpIn', '#wksNSave', '#wksNErr'], [SIZES[1], '.wks-mplus', '#wksMaIn', '#wksMaSave', '#wksMaErr']];

// 详情里改时间（电脑抽屉、手机弹窗）。旧安排：到 23:59 的、不是整刻钟的、跨零点的、不到 15 分钟的
const LATE = [['20:05', '20:52', '编乙', 'flex'], ['21:00', '21:10', '编丁', 'flex'], ['22:00', '23:59', '编甲', 'flex'], ['23:00', '00:30', '编丙', 'flex']];
const EDIT = [[SIZES[0], '.wks-spill', '.wks-drawer', '#wksEd'], [SIZES[1], '.wks-mschip', '.wks-msheet', '#wksMs']];
const lateWeek = async size => { reset(); api['/api/week'].days = api['/api/week'].days.map(d => ({ ...d, rows: LATE })); api['/api/review/weights'].forEach(x => { x.code = 'X1'; }); api['/api/log'] = []; await open(size, { hash: '#/week' }); await until("document.querySelector('.wks-planbtn')&&document.body.classList.contains('settled')", '周计划'); };
const openRow = async (chip, id, title) => { posts = []; await ev("document.querySelector('[data-mdi=\"0\"]')?.click()"); await ev(`[...document.querySelectorAll('${chip}')].find(x=>x.textContent.includes('${title}')).click()`); await until(`document.querySelector('${id}Save')`, '详情'); };
const set = (sel, v) => ev(`{const i=document.querySelector('${sel}');i.value='${v}';for(const t of ['input','change'])i.dispatchEvent(new Event(t,{bubbles:true}))}`);
const sent = async save => { await ev(`document.querySelector('${save}').click()`); await sleep(200); return posts.map(x => x[1]); };
for (const [size, chip, , id] of EDIT) test(`周计划详情：没动时间就不改时间，旧安排的结束原样留着（${size[0]} 宽）`, { timeout: 60_000 }, async () => {
  await lateWeek(size);
  const bad = [], day = api['/api/week'].days[0].date;
  for (const [a, b, title] of LATE) {
    const tries = size[0] > 820 ? [['改标题', () => set('#wksEdTitle', '编的新名'), { new_title: '编的新名', kind: 'flex' }], ['改类型', () => ev("document.querySelector('[data-ecat=ai]').click()"), { new_title: title, kind: 'proj' }]] : [['什么都没动', () => {}, null]];
    for (const [what, act, want] of [...tries, ['时间改了又改回来', async () => { await set(`${id}Time`, '20:30'); await set(`${id}Time`, a); }, null]]) {
      await openRow(chip, id, title);
      await act();
      const got = await sent(`${id}Save`);
      if (JSON.stringify(got) !== JSON.stringify(want ? [{ op: 'update', day, start: a, title, ...want }] : [])) bad.push(`${a}–${b} ${what}：发了 ${got.map(x => `${x.op} ${x.to_start ?? ''}–${x.to_end ?? ''}`).join('、') || '空'}`);
    }
  }
  assert.deepEqual(bad, []);
});
for (const [size, chip, box, id] of EDIT) test(`周计划详情：改了时间，最晚截到 23:59 并说明白，23:59 开始的不发（${size[0]} 宽）`, { timeout: 60_000 }, async () => {
  await lateWeek(size);
  const bad = [], days = api['/api/week'].days.map(d => d.date);
  for (const [title, changes, want, cut] of [
    ['编乙', { Time: '23:30' }, [0, '23:30', '23:59'], true], ['编乙', { Time: '23:30', Dur: '20' }, [0, '23:30', '23:50'], false], ['编乙', { Time: '23:50' }, [0, '23:50', '23:59'], true], ['编乙', { Time: '20:30' }, [0, '20:30', '21:17'], false],
    ['编甲', { Dur: '60' }, [0, '22:00', '23:00'], false], ['编甲', { Day: '1' }, [1, '22:00', '23:59'], false], ['编丁', { Day: '1' }, [1, '21:00', '21:10'], false], ['编丙', { Day: '1' }, [1, '23:00', '23:59'], true], ['编乙', { Time: '23:59' }, null, true]]) {
    await openRow(chip, id, title);
    for (const [k, v] of Object.entries(changes)) await set(id + k, v);
    const say = await ev(`document.querySelector('${box} .wks-nlpsay')?.textContent??''`), got = (await sent(`${id}Save`)).map(x => [days.indexOf(x.to_day), x.to_start, x.to_end]), err = await ev(`document.querySelector('${id}Err')?.textContent??''`), what = `${title} ${JSON.stringify(changes)}`;
    if (JSON.stringify(got) !== JSON.stringify(want ? [want] : [])) bad.push(`${what}：该是 ${want ?? '不发'}，发了 ${got.join('；') || '空'}`);
    if (/当天最晚排到 23:59/.test(say) !== cut) bad.push(`${what}：说的是「${say}」`);
    if (!want && !/23:59 开始排不下/.test(err)) bad.push(`${what}：报的是「${err}」`);
  }
  // 新建也一样
  const [, plus, inp, save, errAt] = WEEKS.find(x => x[0] === size);
  await ev("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))");
  posts = [];
  await ev(`document.querySelector('${plus}').click()`);
  await until(`document.querySelector('${inp}')`);
  await set(inp, '23:59 看书');
  const got = await sent(save), err = await ev(`document.querySelector('${errAt}')?.textContent??''`);
  if (got.length || !/23:59 开始排不下/.test(err)) bad.push(`新建 23:59：发了 ${got.length} 条，报的是「${err}」`);
  assert.deepEqual(bad, []);
});

// 周计划开着过零点：说「今晚」「明晚」时的今天是现在的今天，不是打开那会儿的
const later7 = k => { const t = new Date(); t.setHours(12); t.setDate(t.getDate() + k); return new Date(t - t.getTimezoneOffset() * 6e4).toISOString().slice(0, 10); };
const weekFrom = k => { api['/api/week'] = { ...api['/api/week'], days: api['/api/week'].days.map((d, i) => ({ ...d, date: later7(k + i) })) }; };
for (const [size, plus, box, save, err] of WEEKS) test(`周计划开着过零点，「今晚」「明晚」排到现在的今天、明天，找不到今天就不存（${size[0]} 宽）`, { timeout: 90_000 }, async () => {
  const start = async () => { reset(); clock = 23.8; api['/api/log'] = []; await open(size, { hash: '#/week' }); await until(`document.querySelector('${plus}')&&document.body.classList.contains('settled')`, '周计划'); };
  const pop = () => ev(`document.querySelector('${plus}').click()`), type = t => ev(`{const i=document.querySelector('${box}');i.value='${t}';i.dispatchEvent(new Event('input',{bubbles:true}))}`);
  const press = async () => { await ev(`document.querySelector('${save}').click()`); await sleep(150); return ev(`document.querySelector('${err}')?.textContent??''`); }, saved = () => posts.map(x => [x[1].day, x[1].start]);
  const pass = days => ev(`window.__at+=${days}*864e5+12e5`);
  // 过了零点才打字
  for (const [say, day] of [['今晚8点 看书', 1], ['明晚8点 看书', 2]]) {
    await start();
    await pass(0);
    await pop();
    await type(say);
    await press();
    assert.deepEqual(saved(), [[later7(day), '20:00']], `${say}：过了零点才打`);
  }
  // 打完字才过零点：先不存、说一声、预览换成新的一天，再点一次才存
  await start();
  await pop();
  await type('今晚8点 看书');
  await pass(0);
  assert.match(await press(), /过零点/);
  assert.deepEqual(saved(), [], '先不存');
  await press();
  assert.deepEqual(saved(), [[later7(1), '20:00']], '看过再点');
  // 弹窗开着时这 7 天往后挪了一天（别处改了日程就会重读）：存到屏幕上写的那天
  await start();
  await pop();
  await pass(0);
  weekFrom(1);
  for (const s of streams) s.write('data: {"kind":"schedule"}\n\n');
  await until(`__api.filter(x=>x[0]==='/api/week').length>=2`, '重读');
  await sleep(200);
  await type('明晚8点 看书');
  await press();
  assert.deepEqual(saved(), [[later7(2), '20:00']], '重读之后');
  // 开了好几天没读到新的：明晚、今晚超出这 7 天就不存，说明白
  for (const [days, say, why] of [[5, '明晚8点 看书', /不在这 7 天里/], [6, '今晚8点 看书', /没有今天/]]) {
    await start();
    await pass(days);
    await pop();
    await type(say);
    assert.match(await press(), why, say);
    assert.deepEqual(saved(), [], say);
  }
});

test('周计划一直开着过零点：自己重读，换成从新的今天起的 7 天', { timeout: 60_000 }, async () => {
  reset();
  clock = 23.8;
  await open(SIZES[0], { hash: '#/week', more: FAST });
  await until("document.querySelector('.wks-planbtn')&&document.body.classList.contains('settled')", '周计划');
  weekFrom(1);
  await ev('window.__at+=12e5');
  await until("__api.filter(x=>x[0]==='/api/week').length>1&&document.querySelector('.wks-col')?.classList.contains('today')", '第一列是新的今天');
});

local.more?.({ test, assert, SIZES, FAST, open, done, ev, until, text, reset, state: { get api() { return api; }, hang: p => { hung.add(p); }, free: () => { hung = new Set(); }, fail: p => { broken = new Set(p); } } });

test('index.html 预先取的脚本 = 外壳和首页真正用到的那些，一个不多一个不少', () => {
  const html = fs.readFileSync(path.join(WEB, 'index.html'), 'utf8'), listed = [...html.matchAll(/<link rel="modulepreload" href="([^"]+)">/g)].map(m => m[1]), used = new Set();
  const walk = p => { if (used.has(p)) return; used.add(p); for (const [, q] of fs.readFileSync(path.join(WEB, p), 'utf8').matchAll(/^(?:import|export)\b[^'"\n]*(?:\bfrom )?'(\.[^']+)'/gm)) walk(path.posix.join(path.posix.dirname(p), q)); };
  walk('/app.js');
  walk('/pages/today.js');
  used.delete('/app.js'); // 它自己有 <script>
  assert.deepEqual([...listed].sort(), [...used].sort());
});
