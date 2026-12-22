// 主页六种小图的坐标：只算数，不碰页面（today.js 拿去画，tests/home_art.test.mjs 单独测）。

// ===== AI 路线：一周一站，每行 3 站，一行往右、下一行往左，弯成一条线 =====
export const ROUTE = { w: 340, h: 136 };
const COLS = [57, 170, 283], BEND = 72; // BEND：拐弯处的控制点伸出多远
const spot = (i, rows) => { const r = Math.floor(i / 3), c = i % 3; return [COLS[r % 2 ? 2 - c : c], +(ROUTE.h * (r + 0.5) / rows).toFixed(1)]; };

// pc：每站学完的比例；cur：「下一步」在第几站，-1 = 没有；opt：哪几站是选学。一站都没学时没有实线
export function route(pc, cur, opt = []) {
  const rows = Math.ceil(pc.length / 3), at = pc.map((_, i) => spot(i, rows)), light = i => !!opt[i] && pc[i] < 1;
  let n = cur;
  if (n < 0) { n = pc.findIndex(p => p < 1); n = n < 0 ? pc.length - 1 : Math.max(0, n - 1); }
  if (!pc.some(p => p > 0)) n = 0;
  return {
    stops: at.map(([x, y], i) => ({ x, y, state: i === cur ? 'cur' : pc[i] >= 1 ? 'done' : 'todo', opt: light(i) })),
    legs: at.slice(1).map(([x, y], i) => { // 第 i 段：第 i 站到第 i+1 站
      const [x0, y0] = at[i], turn = x === x0, k = turn ? (x > ROUTE.w / 2 ? BEND : -BEND) : (x - x0) / 2;
      return { d: `M${x0} ${y0} C${x0 + k} ${y0},${turn ? x + k : x - k} ${y},${x} ${y}`, on: i < n, thin: light(i + 1) };
    }),
  };
}

// 一行里几个标签各自想站在 xs（中心）、宽 ws：离边至少 pad、彼此至少隔 gap，只挪刚好够的几像素。返回每个要挪多少；怎么都放不下返回 null
export function spread(xs, ws, w, gap = 6, pad = 2) {
  if (ws.reduce((s, x) => s + x + gap, -gap) > w - 2 * pad) return null;
  const l = xs.map((x, i) => x - ws[i] / 2);
  for (let i = 0, min = pad; i < l.length; i++) { l[i] = Math.max(l[i], min); min = l[i] + ws[i] + gap; }
  for (let i = l.length - 1, max = w - pad; i >= 0; i--) { l[i] = Math.min(l[i], max - ws[i]); max = l[i] - gap; }
  return l.map((a, i) => a + ws[i] / 2 - xs[i]);
}

// ===== 课程书架：两层，一本 = 复习清单里的一项 =====
export const SHELF = { w: 340, h: 86 };
const TALL = [31, 27, 34, 29, 32, 26, 33, 30]; // 高低错落只为像书，不代表数据
export function shelf(list) {
  const boards = [39.5, 81.5], L = 14, R = SHELF.w - 14;
  for (let bw = 11.5; ; bw *= 0.96) { // 放不下就整排变窄，直到两层装得下
    const books = [];
    let x = L, row = 0;
    list.forEach((c, ci) => {
      if (books.length && x > L) x += bw * 0.6; // 课和课之间空一点
      for (let i = 0; i < c.total; i++) {
        if (x + bw > R) { row++; x = L; }
        const h = TALL[(ci * 3 + i) % TALL.length];
        books.push({ x, y: boards[row] - h, w: bw * 0.88, h, c: ci, on: i < c.done, row });
        x += bw;
      }
    });
    if (row < 2) return { books, boards };
  }
}

// ===== 法语声柱：最近 7 天每天错几个，越高错越多 =====
export const VOICE = { w: 248, h: 64 };
export function voice(daily) {
  const xs = (daily || []).slice(-7), mx = Math.max(1, ...xs.map(d => d.fautes)), step = VOICE.w / (xs.length || 1);
  return xs.map((d, i) => ({ date: d.date, n: d.fautes, on: i === xs.length - 1, x: step * (i + 0.5), h: d.fautes ? Math.max(4, 56 * d.fautes / mx) : 3 }));
}

// ===== 日弧：左脚 06:30、右脚 22:30；手机上压扁 =====
export const DAY = [390, 1350];
export const DIAL = { w: 560, h: 228, cx: 280, cy: 204, rx: 166, ry: 166 };
export const DIAL_M = { w: 344, h: 112, cx: 172, cy: 92, rx: 146, ry: 74 };
export const dayPos = m => Math.min(1, Math.max(0, (m - DAY[0]) / (DAY[1] - DAY[0])));
export const arcAt = (t, g) => { const a = Math.PI * (1 + t); return [+(g.cx + g.rx * Math.cos(a)).toFixed(1), +(g.cy + g.ry * Math.sin(a)).toFixed(1)]; };
export const arcD = (a, b, g) => (b > a ? `M${arcAt(a, g).join(' ')} A${g.rx} ${g.ry} 0 0 1 ${arcAt(b, g).join(' ')}` : '');
