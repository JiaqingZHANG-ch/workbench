// 主页六张小图的坐标：只测算出来的数，不开浏览器。
// 样图第一版的曲线漏过 3 站、虚线倒着走，截图检查没看出来，所以路线这几条必须有。
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { ROUTE, SHELF, VOICE, DIAL, DIAL_M, route, shelf, voice, dayPos, arcAt, arcD, spread } from '../web/home-art.js';

// 自己把 path 走一遍，不信模块报的站点位置：M x y 后面全是 C
function walk(d) {
  if (!d) return [];
  const n = d.match(/-?\d+(\.\d+)?/g).map(Number), out = [];
  let [x0, y0] = n;
  for (let i = 2; i < n.length; i += 6) {
    const [x1, y1, x2, y2, x3, y3] = n.slice(i, i + 6);
    for (let k = 0; k <= 200; k++) {
      const t = k / 200, u = 1 - t;
      out.push([u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3, u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3]);
    }
    [x0, y0] = [x3, y3];
  }
  return out;
}
const near = (pts, s) => pts.reduce((b, p, i) => { const d = Math.hypot(p[0] - s.x, p[1] - s.y); return d < b.d ? { d, i } : b; }, { d: Infinity, i: -1 });
const pcs = (n, of) => Array.from({ length: of }, (_, i) => (i < n ? 1 : 0));
const line = legs => legs.flatMap(l => walk(l.d));
const same = (p, q) => Math.hypot(p[0] - q.x, p[1] - q.y) <= 3;

test('站名：放得下就不动；挤了只挪刚好够的几像素，不出框、不相碰、不换次序；放不下返回 null', () => {
  assert.deepEqual(spread([52, 154, 257], [80, 58, 76], 309), [0, 0, 0]);
  for (const ws of [[86, 59, 60], [59, 86, 60], [59, 60, 86], [79, 90, 41]]) {
    const xs = [38, 113.5, 189], d = spread(xs, ws, 227), l = xs.map((x, i) => x + d[i] - ws[i] / 2);
    assert.ok(l[0] >= 1.99 && l[2] + ws[2] <= 225.01, `${ws} 出框：${l}`);
    for (const i of [1, 2]) assert.ok(l[i] - (l[i - 1] + ws[i - 1]) >= 5.99, `${ws} 第 ${i} 个碰到前一个：${l}`);
  }
  assert.equal(spread([26, 76, 127], [59, 59, 60], 153), null);
});

for (const N of [8, 10, 12]) test(`路线 ${N} 站：都在曲线上（≤3px），沿线顺序就是学习顺序，都在画框里，每行 3 站来回弯`, () => {
  const r = route(pcs(N, N), -1), pts = line(r.legs);
  assert.equal(r.stops.length, N);
  const at = r.stops.map(s => near(pts, s));
  at.forEach((a, i) => assert.ok(a.d <= 3, `第 ${i + 1} 站离曲线 ${a.d.toFixed(1)}px`));
  at.slice(1).forEach((a, i) => assert.ok(a.i > at[i].i, `第 ${i + 2} 站排到第 ${i + 1} 站前面去了`));
  for (const [x, y] of pts) assert.ok(x >= 0 && x <= ROUTE.w && y >= 0 && y <= ROUTE.h);
  for (let i = 0; i < N; i += 3) { // 单数行从左往右，双数行从右往左
    const xs = r.stops.slice(i, i + 3).map(s => s.x), dir = i / 3 % 2 ? -1 : 1;
    xs.slice(1).forEach((x, k) => assert.ok((x - xs[k]) * dir > 80, `第 ${i / 3 + 1} 行方向或间距不对`));
  }
  r.stops.forEach((s, i) => assert.ok(i < 3 || s.y - r.stops[i - 3].y > 25, `第 ${i + 1} 站和上一行太近`));
});

for (const N of [8, 10, 12]) test(`路线 ${N} 站：实线从第一站走到「下一步」那站，虚线从那站接着往后走`, () => {
  for (let cur = 1; cur < N - 1; cur++) {
    const r = route(pcs(cur, N), cur), a = line(r.legs.filter(l => l.on)), b = line(r.legs.filter(l => !l.on)), s = r.stops;
    assert.ok(same(a[0], s[0]) && same(a.at(-1), s[cur]), `实线两头不对：cur=${cur}`);
    assert.ok(same(b[0], s[cur]) && same(b.at(-1), s[N - 1]), `虚线两头不对：cur=${cur}`);
    s.forEach((p, i) => assert.ok(near(i <= cur ? a : b, p).d <= 3));
    assert.equal(s.findIndex(p => p.state === 'cur'), cur);
  }
});

test('路线：全学完全是实线；一站没学不画假进度；没有下一步时停在连着学完的最后一站', () => {
  assert.ok(route(pcs(12, 12), -1).legs.every(l => l.on));
  for (const cur of [-1, 0, 4]) {
    const r = route(pcs(0, 12), cur);
    assert.ok(r.legs.length === 11 && r.legs.every(l => !l.on));
  }
  const r = route(pcs(4, 12), -1);
  assert.ok(same(line(r.legs.filter(l => l.on)).at(-1), r.stops[3]));
  assert.deepEqual(route([], -1), { stops: [], legs: [] });
});

test('路线：选学站没学完是淡的、通向它的线细一档；学完了和别的站一样', () => {
  const opt = pcs(0, 12).map((_, i) => i >= 10);
  const r = route(pcs(10, 12), 10, opt);
  assert.deepEqual(r.stops.map(s => s.opt), opt);
  assert.deepEqual(r.legs.map(l => l.thin), opt.slice(1));
  assert.equal(r.stops[10].state, 'cur');
  const d = route(pcs(11, 12), 11, opt);
  assert.deepEqual([d.stops[10].opt, d.stops[10].state, d.legs[9].thin, d.stops[11].opt], [false, 'done', false, true]);
});

test('路线：主页一周一站，站名、站数都从接口来，不再写死', () => {
  const src = readFileSync(new URL('../web/pages/today.js', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /NODES|EVAL|LORA|路线 10 站|8 周走完了/);
  assert.match(src, /w\.short \|\| `第 \$\{w\.n\} 周`/); // 旧接口没有 short 也有名字
});

const COURSES = {
  '0 门': [], '1 门 1 项': [[1, 0]],
  '5 门 47 项': [[11, 7], [9, 3], [13, 9], [6, 6], [8, 2]],
  '7 门 70 项': [[14, 14], [9, 0], [13, 9], [6, 6], [8, 2], [12, 5], [8, 8]],
  '12 门 240 项': Array.from({ length: 12 }, () => [20, 7]),
};
for (const [name, cs] of Object.entries(COURSES)) test(`书架：${name}，本数和上色数对，每本都完整在书架里`, () => {
  const list = cs.map(([total, done]) => ({ total, done })), { books, boards } = shelf(list);
  assert.equal(books.length, list.reduce((s, c) => s + c.total, 0));
  assert.equal(books.filter(b => b.on).length, list.reduce((s, c) => s + c.done, 0));
  list.forEach((c, i) => assert.equal(books.filter(b => b.c === i).length, c.total));
  for (const b of books) {
    assert.ok(b.w > 0 && b.h > 0 && b.x >= 0 && b.x + b.w <= SHELF.w && b.y >= 0, JSON.stringify(b));
    assert.ok(boards.some(y => Math.abs(b.y + b.h - y) < 0.01), '书没站在隔板上');
  }
  for (const y of boards) { // 同一层两本不重叠
    const row = books.filter(b => Math.abs(b.y + b.h - y) < 0.01).sort((p, q) => p.x - q.x);
    row.slice(1).forEach((b, i) => assert.ok(b.x >= row[i].x + row[i].w - 0.01));
  }
});

test('声柱：正好最近 7 天，高和错数成正比，0 错是最矮的一小截', () => {
  const daily = Array.from({ length: 14 }, (_, i) => ({ date: `2030-01-${String(i + 1).padStart(2, '0')}`, fautes: i < 7 ? 99 : [12, 0, 6, 3, 1, 0, 9][i - 7] }));
  const v = voice(daily);
  assert.deepEqual(v.map(x => x.date), daily.slice(-7).map(x => x.date));
  assert.deepEqual(v.map(x => x.n), [12, 0, 6, 3, 1, 0, 9]);
  const full = v[0].h;
  assert.ok(full <= VOICE.h);
  v.forEach(x => { if (x.n) assert.ok(Math.abs(x.h - full * x.n / 12) < 0.05 || x.n === 1, `${x.n} 错画成 ${x.h}`); });
  const low = Math.min(...v.filter(x => x.n).map(x => x.h));
  v.filter(x => !x.n).forEach(x => assert.ok(x.h > 0 && x.h < low, '0 错应该比 1 错矮'));
  assert.deepEqual(v.map(x => x.on), [false, false, false, false, false, false, true]);
  v.forEach(x => assert.ok(x.x > 0 && x.x < VOICE.w));
});

test('声柱：七天全 0 一样矮；只有 3 天就画 3 根；没有就不画', () => {
  const z = voice(Array.from({ length: 7 }, () => ({ date: '2030-01-01', fautes: 0 })));
  assert.equal(new Set(z.map(x => x.h)).size, 1);
  assert.ok(z[0].h <= 4);
  assert.equal(voice(z.slice(0, 3).map(x => ({ date: x.date, fautes: 1 }))).length, 3);
  assert.deepEqual(voice(undefined), []);
});

test('日弧：06:30–22:30 换算成 0–1，早了晚了停在端点', () => {
  assert.equal(dayPos(390), 0);
  assert.equal(dayPos(1350), 1);
  assert.equal(dayPos(870), 0.5);
  assert.equal(dayPos(0), 0);
  assert.equal(dayPos(1439), 1);
  for (const g of [DIAL, DIAL_M]) {
    const [x0, y0] = arcAt(0, g), [x1, y1] = arcAt(1, g), [xm, ym] = arcAt(0.5, g);
    assert.ok(Math.abs(x0 - (g.cx - g.rx)) < 0.1 && Math.abs(y0 - g.cy) < 0.1);
    assert.ok(Math.abs(x1 - (g.cx + g.rx)) < 0.1 && Math.abs(y1 - g.cy) < 0.1);
    assert.ok(Math.abs(xm - g.cx) < 0.1 && Math.abs(ym - (g.cy - g.ry)) < 0.1);
    assert.match(arcD(0.2, 0.4, g), /^M[\d.]+ [\d.]+ A/);
    assert.equal(arcD(0.4, 0.4, g), '');
  }
});
