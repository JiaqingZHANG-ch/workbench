// 健身页在窄电脑窗口里：按钮不伸出卡片、「今天」那格不切字、动作没显示全要写明还有几个。
// 自带静态服务和现编的数据，不用开测试服；想拿测试服的数据量一遍：GYM_TEST_URL=http://127.0.0.1:<端口> node --test tests/gym_narrow.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { execFile, spawnSync } from 'node:child_process';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildSettleExpr, getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, parseTestUrl } from '../tools/browser_helper.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const WIDTHS = [1180, 1024, 900, 860], HEIGHTS = [800, 768];
const ymd = d => d.toLocaleDateString('sv');
const plus = n => ymd(new Date(Date.now() + n * 864e5));

// 部位名要用「腿」这种会被翻译的字：带译文时卡头才和真的一样是两行
// 现编的数据：n 个动作，今天该练；fb = 昨天的反馈没填，open = 练到一半
function fake({ n, fb, open, tired, stop }) {
  const ex = i => ({ id: `x${i}`, zh: '高位下拉', fr: 'Tirage vertical', equipment: 'cable', sets: 3, rep_low: 10, rep_high: 12, target: null, note: '', weight: i ? 20 : null, /* 第一个还在找重量：那行字会带译文 */ reason: '', step_kg: 1, primary: 'back', secondary: [], cues: [], approx: false, video: null, alts: [], last: [] });
  const monday = -((new Date().getDay() + 6) % 7);
  return {
    '/api/gym/next': {
      day: plus(0), kind: 'd3', title: 'Jambes', about: '', deload: false, warmup: [], minutes: 50, stopped_muscles: stop ? ['chest'] : [],
      pairs: Array.from({ length: n }, (_, i) => ({ a: ex(i), b: null, min: 5 })),
      week: { n: 7, done: 1, days: Array.from({ length: 7 }, (_, i) => ({ day: plus(monday + i), kind: `d${i % 5 + 1}`, state: monday + i < 0 ? 'done' : 'planned' })) },
      open: open ? { n: 4, logged: [] } : null, rotation: {}, days: [1, 2, 3, 4, 5].map(i => ({ kind: `d${i}`, name: '腿' })),
      ...(tired ? { tired: { sleep_min: 300, reason: '昨晚只睡了 5 小时 0 分，今天每项少做一组，重量不加' } } : {}),
      feedback_due: fb ? { day: plus(-1), kind: 'd1' } : null,
    },
    '/api/gym/volume': { back: 40, chest: 32, quads: 24, biceps: 20, triceps: 16, abs: 12, calves: 8 },
    '/api/body': {
      goal: { height_cm: 170, age: 30, sex: 'male', start_day: plus(-30), start_kg: 80, target_lo: 70, target_hi: 70, end_day: plus(90), bottle_ml: 500 },
      weights: [], plan: { rate: 0.5, mid: 70, expected_today: 78, points: [] }, status: { state: 'nodata' }, trend: null, adjusts: [], lost: 0, progress: 0,
      targets: { kcal: 2000, protein_g: 100, water_ml: 2000, tdee: 2400, basis: '', adjust_total: 0, reasons: [] },
      rings: Object.fromEntries(['training', 'activity', 'sleep', 'water'].map(k => [k, { value: 100, target: 400, done: false, state: '' }])),
      week: Array.from({ length: 7 }, (_, i) => ({ day: plus(i - 6), sleep_min: 400, steps: 5000, active_kcal: 300 })),
    },
    '/api/week': { days: [{ date: plus(0), rows: [['14:00', '15:00', '健身', '习惯']] }] },
    '/api/i18n/content': {}, '/api/version': { web: 'test' },
  };
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
let data = {};
const server = http.createServer((q, r) => {
  const p = new URL(q.url, 'http://x').pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
  if (p in data) return r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(data[p]));
  if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
});

// 在页面里量：返回问题列表和动作单的情况
const measure = tr => {
  const bad = [], seen = e => e.getClientRects().length > 0, R = e => e.getBoundingClientRect();
  const wo = document.querySelector('.gy-wo'), box = R(wo), pad = parseFloat(getComputedStyle(wo).paddingRight);
  for (const b of wo.querySelectorAll('button,a')) {
    if (!seen(b) || b.matches('.gy-xt')) continue;
    const over = R(b).right - (box.right - pad), low = R(b).bottom - box.bottom;
    if (over > 0.5) bad.push(`按钮「${b.innerText.trim()}」超出卡片内边 ${over.toFixed(1)}px`);
    if (low > 0) bad.push(`按钮「${b.innerText.trim()}」超出卡片底边 ${low.toFixed(1)}px`);
  }
  // 开着译文：译文真的显示出来了才算量过；「找重量」和译文排在同一行，中间要隔开
  if (tr && ![...wo.querySelectorAll(`.gy-lb .i18n>.${tr}`)].some(e => seen(e) && e.innerText.trim())) bad.push('译文没出现，量了不算');
  const ink = e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); };
  let gaps = 0;
  if (tr) for (const s of wo.querySelectorAll('.gy-xt small .i18n')) {
    if (!seen(s)) continue;
    const [a, b] = [s.querySelector('.fr'), s.querySelector(`.${tr}`)].map(ink).sort((x, y) => x.left - y.left), gap = b.left - a.right;
    gaps++;
    if (gap < 3) bad.push(`动作格子里「${s.innerText.trim()}」两段字只隔 ${gap.toFixed(1)}px`);
  }
  const foot = [...wo.querySelector('.gy-lb').children].filter(seen);
  foot.slice(1).forEach((b, i) => { if (R(b).left < R(foot[i]).right - 0.5) bad.push('训练卡底下一排互相压住'); });
  const now = document.querySelector('.gy-body .gy-wk>.now'), c = R(now), range = document.createRange();
  range.selectNodeContents(now);
  const t = range.getBoundingClientRect(); // 两头各留 4px：格子是圆角的，贴边的字会被弧线切掉
  if (t.left < c.left + 4 || t.right > c.right - 4 || t.top < c.top || t.bottom > c.bottom) bad.push(`「今天」那格的字被切：字宽 ${t.width.toFixed(1)}，格宽 ${c.width.toFixed(1)}`);
  for (const s of now.querySelectorAll('span')) if (seen(s) && s.scrollWidth > s.clientWidth + 1 && getComputedStyle(s).display !== 'inline') bad.push(`「今天」那格的字被省略：${s.textContent}`);
  const xl = wo.querySelector('.gy-xl'), xb = R(xl), tiles = [...xl.children];
  const full = tiles.filter(e => seen(e) && R(e).bottom <= xb.bottom + 1 && R(e).height >= 30 && e.lastChild.offsetHeight <= e.offsetHeight).length;
  const more = wo.querySelector('.gy-more'), said = more && seen(more) ? +(more.textContent.match(/\d+/)?.[0] ?? -1) : 0;
  // 手机上动作列表换成一排缩略图：一个不少就算显示全
  const shown = seen(xl) ? full : [...wo.querySelectorAll('.gy-strip>img')].filter(seen).length;
  if (said !== tiles.length - shown) bad.push(`${tiles.length} 个动作显示了 ${shown} 个，却${said ? `写还有 ${said} 个` : '没写还有几个'}`);
  // 藏了动作：把下一个也算进来，每行还装得下格子里的字，就是放得下还藏。行会自己撑满列表，少露一行也看不见空位，所以按字高算，不按行现在的高度算
  let room = '';
  if (seen(xl) && shown < tiles.length) {
    const foot = wo.querySelector('.gy-lb'), px = (e, k) => parseFloat(getComputedStyle(e)[k]) || 0, gap = px(xl, 'rowGap');
    const cols = getComputedStyle(xl).gridTemplateColumns.split(' ').length, next = tiles[shown], was = next.style.cssText;
    next.style.setProperty('display', 'flex', 'important'); // 收起的格子量不到字高：露一下，量完马上收回
    const need = Math.max(30, ...tiles.slice(0, shown + 1).map(e => e.lastChild.offsetHeight));
    next.style.cssText = was;
    // 列表能用到底下那排按钮为止；下一个就是最后一个时，「还有 N 个」那行也不用留
    const more1 = shown + 1 < tiles.length && more && seen(more) ? R(more).height + px(more, 'marginTop') : 0;
    const high = R(foot).top - px(foot, 'marginTop') - more1 - xb.top, rows = Math.ceil((shown + 1) / cols), row = (high + gap) / rows - gap;
    if (row >= need + 1) room = `${tiles.length} 个动作只露了 ${shown} 个，再露一个是 ${rows} 行，每行能有 ${row.toFixed(1)}px，字只要 ${need}px`;
  }
  return { bad, total: tiles.length, shown, said, gaps, room };
};

const LIMIT = 60_000; // 浏览器崩了 CDP 不会再回话：到点报红，不一直挂着
const own = !process.env.GYM_TEST_URL;
let base, br, ev;
const T0 = Date.now(), secs = from => ((Date.now() - from) / 1000).toFixed(1);
let began = T0; // 这一条测试什么时候开始的
// 等到训练卡画出来为止。一次次短问：一条长命令会先撞上「20 秒没回话」。从这条测试开始算 limit 毫秒，赶在单条时限前报清楚
const go = async (lang, opts, limit = LIMIT - 10_000) => {
  data = opts ? fake(opts) : {};
  // 先停在同一个网站的样式文件上把语言定好再开页面：空白页写不了 localStorage，上一条断在纯中文时会带到这一条
  await br.cdp.send('Page.navigate', { url: `${base}/gym.css` });
  await ev(`localStorage.setItem('wb-lang',${JSON.stringify(lang === '纯中文' ? 'zh' : 'fr')})`);
  await br.cdp.send('Page.navigate', { url: `${base}/?${lang}#/gym` });
  const t = Date.now();
  while (!await ev(`!!document.querySelector('.gy-wo .gy-lb')`)) {
    if (Date.now() - began > limit) {
      const at = secs(t), page = await ev(`location.href+' 页面开头：'+((document.querySelector('#app')?.innerText.trim()||document.body?.innerText.trim()||'（空白）').replace(/\\s+/g,' ').slice(0,120))`);
      throw new Error(`页面 ${at} 秒没画出来（这条测试已跑 ${secs(began)} 秒）：${page}`);
    }
    await new Promise(r => setTimeout(r, 50));
  }
};
// 这台机器上开着几个无头浏览器（含自己这个；只数主进程）
const headless = () => new Promise(ok => {
  const [cmd, args] = process.platform === 'win32'
    ? ['powershell', ['-NoProfile', '-Command', `Get-CimInstance Win32_Process -Filter "Name='msedge.exe' or Name='chrome.exe'" | % CommandLine`]]
    : ['ps', ['-eo', 'args']];
  execFile(cmd, args, { timeout: 10_000, maxBuffer: 1e8 }, (e, out) => ok(e ? '没数出来' : `${out.split('\n').filter(l => /edge|chrom/i.test(l) && l.includes('--headless') && !l.includes('--type=')).length} 个`));
});
const frame = () => ev('new Promise(r=>{requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)));setTimeout(()=>r(false),2000)})');
const size = (width, height) => br.cdp.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });

test.before(async () => {
  if (own) { await new Promise(r => server.listen(0, '127.0.0.1', r)); base = `http://127.0.0.1:${server.address().port}`; }
  else base = parseTestUrl(process.env.GYM_TEST_URL).base;
  br = await launchHeadlessBrowser('gym-narrow-');
  const LATE = Symbol('没回话');
  // 浏览器退出或卡死后 CDP 不回话：每条命令都限时
  const send = br.cdp.send;
  br.cdp.send = async (method, params) => {
    // 放行请求的结果没人看，不限时：浏览器一关它们永远等不到回话，定时器会把跑完的进程再吊 20 秒
    if (/^Fetch\.(continue|fail)Request$/.test(method)) return send(method, params);
    let t;
    const at = Date.now(), late = new Promise(r => { t = setTimeout(r, 20_000, LATE); });
    const r = await Promise.race([send(method, params), late]).finally(() => clearTimeout(t));
    if (r !== LATE) return r;
    const what = (params?.url || params?.expression || '').replace(/\s+/g, ' ').slice(0, 80), waited = secs(at), one = secs(began), all = secs(T0);
    throw new Error(`浏览器没回话：${method} ${what}｜等了 ${waited} 秒｜这台机器上无头浏览器 ${await headless()}｜这条测试开始 ${one} 秒、整份测试开始 ${all} 秒`);
  };
  await installReadOnlyFetchGuard(br.cdp, { expectedOrigin: base, allowedFontOrigins: getAllowedFontOrigins(), onBlocked() {} });
  ev = async e => {
    const r = await br.cdp.send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
}, { timeout: LIMIT });
let dead = false;
test.beforeEach(async () => { // 上一条把浏览器弄崩了：后面的马上红，不用一条条等满
  began = Date.now();
  if (dead) throw new Error('浏览器已经没了');
  dead = true; await ev('1'); dead = false;
}, { timeout: 5000 });
// 只结束这次测试自己起的浏览器：从本进程的子进程里按临时目录名认，不按程序名
const killOwn = () => {
  for (const h of process._getActiveHandles()) {
    if (!h.pid || !h.spawnargs?.some(a => a.includes('gym-narrow-'))) continue;
    if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(h.pid), '/T', '/F'], { stdio: 'ignore', timeout: 5000 });
    else h.kill('SIGKILL');
  }
};
test.after(async () => {
  server.close(); server.closeAllConnections();
  killOwn(); // 先结束再删临时目录：等 Edge 自己慢慢退，文件锁着，机器忙时光删目录就能卡十来秒
  if (br) br.cdp.send = async () => {};
  try { await br?.close(); } finally { setTimeout(() => process.exit(1), 10_000).unref(); } // 收完尾还有东西吊着进程才会走到这里：报红退出
}, { timeout: 30_000 }); // 删目录最多自己等 11 秒，再加结束浏览器

const CASES = own
  ? [['9 个动作', { n: 9 }], ['9 个动作、反馈没填', { n: 9, fb: true }], ['9 个动作、反馈没记上', { n: 9, fb: true, miss: true }], ['9 个动作、反馈没填、睡得少', { n: 9, fb: true, tired: true }], ['9 个动作、反馈没记上、睡得少', { n: 9, fb: true, tired: true, miss: true }], ['9 个动作、反馈没填、有停练', { n: 9, fb: true, stop: true }], ['9 个动作、反馈没填、有停练、睡得少', { n: 9, fb: true, stop: true, tired: true }], ['9 个动作、反馈没记上、有停练、睡得少', { n: 9, fb: true, stop: true, tired: true, miss: true }], ['9 个动作、练到一半', { n: 9, open: true }], ['4 个动作', { n: 4 }]]
  : [['测试服的数据', {}]];
for (const [name, opts] of CASES) test(`窄电脑窗口：${name}`, { timeout: LIMIT }, async () => {
  const bad = [];
  let gaps = 0;
  for (const lang of ['法语', '中文', '英语', '纯中文']) {
    // 纯中文界面是另一个开关（localStorage），要在打开前定好
    if (lang === '法语' || lang === '纯中文') await go(lang, opts);
    // 自带的服务不收 POST：点了是「没记上，再点一次」，那一行字变长
    if (opts.miss) await ev(`(async()=>{const t=document.querySelector('.gy-fb .t');if(t.role!=='alert')document.querySelector('.gy-fb-c').click();for(let i=0;i<200&&t.role!=='alert';i++)await new Promise(r=>setTimeout(r,25));if(t.role!=='alert')throw new Error('没等到「没记上」')})()`);
    await ev(`(()=>{const d=document.documentElement.dataset;${lang === '中文' ? "d.tr='zh'" : lang === '英语' ? "d.tr='en'" : 'delete d.tr'}})()`);
    for (const w of opts.fb ? [1366, ...WIDTHS] : WIDTHS) for (const h of HEIGHTS) {
      await size(w, h);
      await ev(buildSettleExpr(1500, 60));
      // 等 ResizeObserver 跑完一帧；机器忙时无头浏览器偶尔不出帧，截张图逼它画
      if (!await frame()) { await br.cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 1 }); await frame(); }
      const r = await ev(`(${measure})(${lang === '中文' ? "'zh'" : lang === '英语' ? "'en'" : 'null'})`);
      gaps += r.gaps;
      bad.push(...r.bad.map(b => `${lang} ${w}×${h}：${b}`));
      if (r.room) bad.push(`${lang} ${w}×${h}：放得下还把动作藏了：${r.room}`);
      if (opts.n === 4 && /法语|纯中文/.test(lang) && r.said) bad.push(`${lang} ${w}×${h}：全显示了还写「还有」`);
    }
  }
  assert.deepEqual(bad, []);
  if (own && !opts.fb) assert.ok(gaps, '一处「找重量」的译文都没量到');
});

test('「还有 N 个动作」：键盘选得中，回车打开完整动作单', { skip: !own && '只用自带数据', timeout: LIMIT }, async () => {
  await go('法语', { n: 9 });
  await size(1024, 768);
  await ev(buildSettleExpr(1500, 60));
  const press = async (key, code) => { for (const type of ['keyDown', 'keyUp']) await br.cdp.send('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: code, text: type === 'keyDown' && key === 'Enter' ? '\r' : undefined }); };
  await ev(`document.querySelector('.gy-log').focus()`);
  let on = false;
  for (let i = 0; i < 10 && !on; i++) { await press('Tab', 9); on = await ev(`document.activeElement.matches('.gy-more')`); }
  assert.ok(on, 'Tab 走不到「还有 N 个动作」');
  await press('Enter', 13);
  assert.equal(await ev(`document.querySelector('#scrim').open && document.querySelectorAll('#modal .gy-ex').length`), 9);
});

test('页面一直不出来：报「没画出来」，带上地址', { skip: !own && '只用自带数据', timeout: LIMIT }, async () => {
  await assert.rejects(go('法语', null, 1000), /页面 [\d.]+ 秒没画出来.*#\/gym 页面开头：/);
});
