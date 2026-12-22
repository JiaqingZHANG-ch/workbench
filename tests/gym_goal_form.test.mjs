// 「设个减脂目标」表单：没存过目标时身体数据全空、性别不预选（公开仓库里不放任何人的真数）；存过的原样显示。
// 自带静态服务和现编的数据，不用开测试服
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { launchHeadlessBrowser } from '../tools/browser_helper.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml' };
const LIMIT = { timeout: 60_000 };

const today = new Date().toLocaleDateString('sv');
const SAVED = { height_cm: 168, age: 41, sex: 'female', start_day: '2026-10-05', start_kg: 71.5, target_lo: 62, target_hi: 64, end_day: '2027-04-12', bottle_ml: 750 };
const NEW = { height_cm: 175, age: 30, start_kg: 85, target_lo: 69, target_hi: 72, end_day: '2099-06-06' };

let goal = null, puts = [], base, br, dead = false;
const body = () => ({ goal, weights: [], plan: goal && { rate: 0.3, mid: 63, expected_today: 70, points: [] }, status: goal && { state: 'nodata' }, trend: null, adjusts: [], lost: goal && 0, progress: goal && 0, week: [],
  targets: goal && { kcal: 1800, protein_g: 130, water_ml: 2500, tdee: 2300, basis: '', adjust_total: 0, reasons: [] },
  rings: goal && Object.fromEntries(['training', 'activity', 'sleep', 'water'].map(k => [k, { value: 1, target: 2, done: false, state: 'todo' }])) });
const server = http.createServer((q, r) => {
  const p = new URL(q.url, 'http://x').pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
  const json = x => r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(x));
  if (p === '/api/body') return json(body());
  if (p === '/api/body/goal') { let t = ''; q.on('data', c => { t += c; }).on('end', () => { puts.push(JSON.parse(t)); json({ ok: true }); }); return; }
  if (p === '/api/gym/next') return json({ day: null, pairs: [], days: [], week: { n: 7, done: 0, days: [] }, warmup: [], stopped_muscles: [], rotation: {} });
  if (p === '/api/gym/volume' || p === '/api/i18n/content') return json({});
  if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
});
const ev = async e => {
  const r = await br.cdp.send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
// 打开健身页，点开表单，读每个框的值；sex 是选中的那个，没选是 null
const openForm = async (g, btn) => {
  goal = g; puts = [];
  await br.cdp.send('Page.navigate', { url: 'about:blank' });
  await br.cdp.send('Page.navigate', { url: `${base}/?#/gym` });
  return ev(`(async()=>{const until=async f=>{for(let i=0;i<200;i++){const x=f();if(x)return x;await new Promise(r=>setTimeout(r,50))}throw new Error('没等到 '+f)};
    (await until(()=>document.querySelector('${btn}'))).click();
    const f=await until(()=>document.querySelector('.gy-gform'));
    const o=Object.fromEntries([...f.querySelectorAll('input:not([type=radio])')].map(i=>[i.name,i.value]));
    o.sex=f.querySelector('[name=sex]:checked')?.value??null; o.required=[...f.querySelectorAll('input')].every(i=>i.required); return o})()`);
};

// 收尾规矩同 gym_narrow.test.mjs：每条浏览器命令限时，只杀自己起的浏览器，吊着不退就报红
const killOwn = () => {
  for (const h of process._getActiveHandles()) {
    if (!h.pid || !h.spawnargs?.some(a => a.includes('gym-goal-'))) continue;
    if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(h.pid), '/T', '/F'], { stdio: 'ignore', timeout: 5000 });
    else h.kill('SIGKILL');
  }
};
test.before(async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  base = `http://127.0.0.1:${server.address().port}`;
  br = await launchHeadlessBrowser('gym-goal-');
  const send = br.cdp.send;
  br.cdp.send = (method, params) => {
    let t;
    const late = new Promise((_, no) => { t = setTimeout(() => no(new Error(`浏览器没回话：${method}`)), method === 'Browser.close' ? 4000 : 20_000); });
    return Promise.race([send(method, params), late]).finally(() => clearTimeout(t));
  };
}, LIMIT);
test.beforeEach(async () => { // 上一条把浏览器弄崩了：后面的马上红，不用一条条等满
  if (dead) throw new Error('浏览器已经没了');
  dead = true; await ev('1'); dead = false;
}, { timeout: 5000 });
test.after(async () => {
  server.close(); server.closeAllConnections();
  if (dead) killOwn();
  try { await br?.close(); } finally {
    killOwn();
    // 放在关完之后才计时：删临时目录会同步重试十来秒，先计时会把正常收尾误报成红
    setTimeout(() => process.exit(1), 10_000).unref(); // 收完尾还有东西吊着进程才会走到这里：报红退出
  }
}, { timeout: 15_000 });

test('没存过目标：身体数据全空、性别没预选，起点日期是今天，一瓶水 500', LIMIT, async () => {
  const f = await openForm(null, '.gy-wtl .gy-tool');
  // 只报字段名，不打印值
  assert.deepEqual(Object.keys(NEW).filter(k => f[k] !== ''), [], '这些框不是空的');
  assert.ok(f.sex === null, '性别被预选了');
  assert.deepEqual([f.start_day, f.bottle_ml, f.required], [today, '500', true]);
});

test('没选性别存不了，选了才发出去', LIMIT, async () => {
  await openForm(null, '.gy-wtl .gy-tool');
  const save = `document.querySelector('.gy-gform .gy-save').click()`;
  await ev(`for(const [k,v] of Object.entries(${JSON.stringify(NEW)}))document.querySelector('.gy-gform [name='+k+']').value=v`);
  await ev(save);
  await new Promise(r => setTimeout(r, 300)); // 要证明「没发」，只能等一会儿再看
  assert.equal(puts.length, 0, '没选性别也发出去了');
  assert.equal(await ev(`document.activeElement.name`), 'sex', '焦点没落到性别上');
  await ev(`document.querySelector('.gy-gform [name=sex][value=female]').click()`);
  await ev(save);
  for (let i = 0; i < 200 && !puts.length; i++) await new Promise(r => setTimeout(r, 50)); // 等到收到为止
  assert.deepEqual(puts, [{ ...NEW, sex: 'female', start_day: today, bottle_ml: 500 }]);
});

test('存过目标：改目标里原样显示存的数', LIMIT, async () => {
  const { required, ...f } = await openForm(SAVED, '.gy-wtl .gy-hb');
  assert.deepEqual(f, Object.fromEntries(Object.entries(SAVED).map(([k, v]) => [k, String(v)])));
});
