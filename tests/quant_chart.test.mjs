import { test } from 'node:test';
import assert from 'node:assert/strict';
import { niceStep, ticks, decimals, trough, valueAt, pct, mult, span, principal, envelope, giveback, floorText, pickCard, DEFAULT_PICK, kfmt, nowMult } from '../web/quant-chart.js';

test('刻度：1/2/2.5/5 的整步，覆盖整个范围', () => {
  assert.equal(niceStep(0.4, 4), 0.1);
  assert.equal(niceStep(0.09, 4), 0.025);
  assert.deepEqual(ticks(0.97, 1.41, 5).ticks, [1, 1.1, 1.2, 1.3, 1.4]);
  assert.deepEqual(ticks(0.97, 1.41, 4).ticks, [1, 1.2, 1.4]);
  assert.ok(ticks(1, 1, 4).ticks.length >= 1); // 平线不报错
  assert.equal(decimals(0.1), 2);
  assert.equal(decimals(0.025), 3);
});

test('谷底：找这段最深的回撤，算出跌之前的高点和之后有没有收复', () => {
  const p = [[0, 1, 0], [1, 1.6, 0], [2, 0.8, -0.5], [3, 1.2, -0.25], [4, 2.0, 0]];
  const t = trough(p);
  assert.equal(t.t, 2);
  assert.ok(Math.abs(t.from - 1.6) < 1e-9);
  assert.equal(t.recovered, true);
  assert.equal(trough(p.slice(0, 4)).recovered, false); // 还没回到 ×1.6
  assert.equal(trough([[0, 1, 0], [1, 0.99, -0.01]]), null); // 太浅不标
  assert.equal(trough([]), null);
});

test('按 x 取值：阶梯取不晚于它的最后一点，范围外没有值', () => {
  const p = [[0, 1], [10, 1.1], [20, 1.05]];
  assert.deepEqual(valueAt(p, 15), [10, 1.1]);
  assert.deepEqual(valueAt(p, 20), [20, 1.05]);
  assert.equal(valueAt(p, -1), null);
  assert.equal(valueAt(p, 21), null);
});

test('格式：百分比带正负号，倍数 4 位，时长不足 1 天写小时', () => {
  assert.equal(pct(0.0268), '+2.68%');
  assert.equal(pct(-0.2058, 1), '−20.6%');
  assert.equal(pct(0), '0.00%');
  assert.equal(pct(null), '—');
  assert.equal(mult(1.25), '×1.2500');
  assert.equal(span(0.3), '7 小时');
  assert.equal(span(4.42), '4.4 天');
  assert.equal(span(13.2), '13 天');
});

import { calendar, tier, gate, sharedScale } from '../web/quant-chart.js';

test('日历：按周一对齐排 N 周，只放周一到周五；没列的日子是 0，起点前和今天以后是空格', () => {
  const daily = [{ d: '2026-12-01', pnl: 142, ret: 0.02, n: 3 }, { d: '2026-12-15', pnl: -62, ret: -0.01, n: 1 }];
  const c = calendar(daily, '2026-12-16', '2026-11-26', 3); // 2026-12-16 是周三
  assert.equal(c.weeks.length, 3);
  assert.deepEqual(c.weeks.map(w => w.mon), ['2026-11-30', '2026-12-07', '2026-12-14']);
  assert.ok(c.weeks.every(w => w.days.length === 5));
  assert.equal(c.weeks[0].days[1].state, 'trade');
  assert.equal(c.weeks[0].days[1].pnl, 142);
  assert.equal(c.weeks[0].days[0].state, 'zero');
  assert.equal(c.weeks[0].days[0].pnl, 0);
  const last = c.weeks[2].days;
  assert.equal(last[2].today, true);
  assert.equal(last[3].state, 'future');
  assert.equal(last[3].pnl, null);
  const early = calendar([], '2026-12-16', '2026-12-09', 2);
  assert.equal(early.weeks[0].days[0].state, 'before'); // 12-07 在起点 12-09 之前
  assert.equal(early.weeks[0].days[2].state, 'zero');
  assert.equal(c.maxAbs, 142);
});

test('日历：周合计含周末的成交，整周没数据是 null', () => {
  const daily = [{ d: '2026-12-07', pnl: 100, n: 1 }, { d: '2026-12-09', pnl: -30.5, n: 2 }, { d: '2026-12-13', pnl: 10, n: 1 }];
  const c = calendar(daily, '2026-12-16', '2026-12-07', 3);
  assert.equal(c.weeks[1].sum, 79.5);
  assert.equal(c.weeks[0].sum, null); // 11-30 那周都在起点前
  assert.equal(c.weeks[2].sum, 0); // 本周到今天都没成交
  assert.equal(calendar(undefined, '2026-12-16', null, 1).weeks[0].days.length, 5);
});

test('日历颜色：按最大一格分三档，0 是 zero', () => {
  assert.equal(tier(184, 184), 'pos-3');
  assert.equal(tier(-70, 184), 'neg-2');
  assert.equal(tier(20, 184), 'pos-1');
  assert.equal(tier(0, 184), 'zero');
});

test('门槛进度：满格 = 门槛 × span，门槛竖线在 1/span；缺门槛或缺值不画', () => {
  assert.deepEqual(gate(15, 30), { frac: 0.25, tick: 0.5 });
  assert.equal(gate(90, 30).frac, 1);
  assert.equal(gate(-0.002, 0.006).frac, 0);
  const dd = gate(0.04, 0.08, 1.5);
  assert.ok(Math.abs(dd.frac - 1 / 3) < 1e-9);
  assert.ok(Math.abs(dd.tick - 2 / 3) < 1e-9);
  assert.equal(gate(null, 30), null);
  assert.equal(gate(10, undefined), null);
});

test('小图同一把尺：包住 ×1.0 和所有点，x 按各自起点对齐', () => {
  const a = { base: 1, points: [[100, 1, 0], [100 + 86400 * 10, 1.4, 0]] };
  const b = { base: 1, points: [[500, 1, 0], [500 + 86400 * 3, 0.9, -0.1]] };
  const s = sharedScale([a, null, b], [100, 0, 500]);
  assert.ok(s.lo < 0.9 && s.hi > 1.4);
  assert.equal(s.span, 86400 * 10);
});

test('trough 跳过回撤为 null 的点；碰到 0（−100%）时高点取到那里为止的最高倍数，不出 NaN', () => {
  const p = [[0, 1, 0], [1, 0.9, -0.1], [2, -0.2, null], [3, 0, -1]];
  const t = trough(p);
  assert.equal(t.t, 3);
  assert.equal(t.from, 1);
  assert.equal(trough([[0, 1, 0], [1, 0.9, -0.1], [2, -0.2, null]]).t, 1);
  assert.equal(trough([[0, 1, null], [1, -0.5, null]]), null);
});

test('principal：真钱按本金，不复利', () => {
  // b2：自起点 +$2,568 ÷ 48 天 = 日均 +$53.5；这段 % 是倍数差，不是 last/base − 1
  const v = { base: 1, last: 1.2568, days: 48 };
  const a = principal(v, 10000);
  assert.ok(Math.abs(a.chg - 0.2568) < 1e-12);
  assert.ok(Math.abs(a.pnl - 2568) < 1e-6);
  assert.ok(Math.abs(a.daily - 53.5) < 1e-6);
  // 7 天：从 ×1.2 到 ×1.1，按本金是 −10%（复利算法会是 −8.33%）
  const b = principal({ base: 1.2, last: 1.1, days: 7 }, 5000);
  assert.ok(Math.abs(b.chg + 0.1) < 1e-12 && Math.abs(b.pnl + 500) < 1e-6 && Math.abs(b.daily + 500 / 7) < 1e-6);
  // 接口有准确金额就用它；不足 1 天按 1 天
  assert.equal(principal({ base: 1, last: 1.01, days: 0.3 }, 1000, 12.34).daily, 12.34);
  // 倍数跌破 0 照样能算；没本金只给百分比；没 view 给 null
  assert.ok(Math.abs(principal({ base: 1, last: -0.2, days: 48 }, 1000).pnl + 1200) < 1e-6);
  assert.equal(principal({ base: 1, last: 1.1, days: 3 }, null).pnl, null);
  assert.equal(principal(null, 1000), null);
});

test('小图同一把尺：base 不大于 0 的卡跳过，全空也给有限的尺子', () => {
  const ok = { base: 1, points: [[0, 1, 0], [86400, 1.2, 0]] };
  const zero = { base: 0, points: [[0, 0, null], [86400, 0.5, null]] };
  const neg = { base: -0.5, points: [[0, -0.5, null], [86400, 3, null]] };
  const s = sharedScale([ok, zero, neg], [0, 0, 0]);
  assert.deepEqual(s, sharedScale([ok, null, null], [0, 0, 0]));
  const e = sharedScale([null, zero, { base: 1, points: [] }], [0, 0, 0]);
  assert.ok([e.lo, e.hi, e.span].every(Number.isFinite) && e.lo < 1 && e.hi > 1 && e.span === 1);
});

test('principal 边界：准确金额为 0 要用 0；没本金就没金额；0 天按 1 天', () => {
  const v = { base: 1, last: 1.1, days: 0 };
  assert.equal(principal(v, 1000, 0).pnl, 0);
  assert.equal(principal(v, 1000, 0).daily, 0);
  const c = principal(v, 0);
  assert.equal(c.pnl, null);
  assert.equal(c.daily, null);
  assert.ok(Math.abs(principal(v, 1000).daily - 100) < 1e-9);
});

test('门槛不大于 0 时不画', () => {
  assert.equal(gate(5, 0), null);
  assert.equal(gate(5, -1), null);
});

test('日历分档只看画出来的成交格：起点前和周末的大数不算', () => {
  const daily = [{ d: '2026-12-01', pnl: 999 }, { d: '2026-12-13', pnl: -800 }, { d: '2026-12-15', pnl: 50 }];
  assert.equal(calendar(daily, '2026-12-15', '2026-12-08', 2).maxAbs, 50);
});

test('包络：回撤为 null 或 |1+回撤| < 1e-4 时用到这一点为止的最高倍数，不掉到当前值、不出 NaN', () => {
  const p = [[0, 1, 0], [1, 1.2, 0], [2, 1.08, -0.1], [3, -0.2, null], [4, 0, -1], [5, 0.00001, -0.99999]];
  assert.deepEqual(envelope(p).map(x => +x.toFixed(9)), [1, 1.2, 1.2, 1.2, 1.2, 1.2]);
  assert.deepEqual(envelope([[0, 0.5, null]]), [0.5]);
  assert.deepEqual(envelope([[0, -0.3, null], [1, -0.1, null]]), [-0.3, -0.1]); // 一开始就不是正数：取到那里为止的最高
});

test('回吐金额：(当前 − 高点) × 本金；缺值、没本金、不到 0.05% 不写', () => {
  assert.ok(Math.abs(giveback({ peak: 1.3, last: 1.2, dd_now: -0.0769 }, 1000) + 100) < 1e-9);
  assert.equal(giveback({ peak: 1, last: 0, dd_now: -1 }, 1000), -1000); // 原来这里是 NaN
  assert.equal(giveback({ peak: null, last: 1, dd_now: -0.1 }, 1000), null);
  assert.equal(giveback({ peak: 1.2, last: 1.1, dd_now: null }, 1000), null);
  assert.equal(giveback({ peak: 1.2, last: 1.1, dd_now: -0.08 }, 0), null);
  assert.equal(giveback({ peak: 1.2, last: 1.2, dd_now: -1e-4 }, 1000), null);
  assert.equal(giveback(null, 1000), null);
});

test('本金线文案：在线上写「距」，跌破写「跌破」并标 bad', () => {
  assert.deepEqual(floorText(0.47), { bad: false, line: '距本金线 47.0%', stamp: '距本金 47.0%', tiny: '本金 47.0%', value: '47.0%' });
  const b = floorText(-0.05);
  assert.equal(b.bad, true);
  assert.equal(b.line, '跌破本金线 5.0%');
  assert.equal(b.value, '跌破 5.0%');
  assert.equal(floorText(0).bad, true);
  assert.equal(floorText(null), null);
});

test('选卡：存下的优先；失效用稳定版；没有稳定版用第一张模拟卡；再没有用第一张卡', () => {
  const real = { id: 'acc2', kind: 'real' }, st = { id: DEFAULT_PICK, kind: 'sim' }, s7 = { id: 'v4_s7', kind: 'sim' }, cf = { id: 'cf_s', kind: 'sim' };
  assert.equal(DEFAULT_PICK, 'v4_stable');
  assert.equal(pickCard([real, st, s7, cf], 'cf_s'), 'cf_s');
  assert.equal(pickCard([real, st, s7, cf], 'acc2'), 'acc2');
  assert.equal(pickCard([real, st, s7, cf], null), 'v4_stable'); // 第一次打开
  assert.equal(pickCard([real, st, s7, cf], 'gone'), 'v4_stable'); // 存下的卡已经不在接口里
  assert.equal(pickCard([real, s7, cf], 'gone'), 'v4_s7'); // 没有稳定版：第一张模拟卡，不是排在前面的真钱卡
  assert.equal(pickCard([real], undefined), 'acc2');
  assert.equal(pickCard([], 'acc2'), null);
});

test('选卡：接口顺序里稳定版不在第一个、存下的是已删掉的卡，也回落到稳定版', () => {
  const api = ['v4_s7', 'v4_stable', 'acc2', 'trend_s'].map(id => ({ id, kind: id === 'acc2' ? 'real' : 'sim' })); // 同接口 order
  assert.equal(pickCard(api, 'v4_roll'), 'v4_stable'); // 滚动版已从配置拿掉
  assert.equal(pickCard(api, 'cf_s'), 'v4_stable');
  assert.equal(pickCard(api, null), 'v4_stable'); // 按 id 选，不取第一个
  assert.equal(pickCard(api, 'trend_s'), 'trend_s');
});

test('紧凑金额：千写 k、百万写 M，带正负号，不带币种', () => {
  assert.equal(kfmt(13192), '+13.2k');
  assert.equal(kfmt(-12152), '−12.2k');
  assert.equal(kfmt(21794.4), '+21.8k');
  assert.equal(kfmt(1000), '+1k');
  assert.equal(kfmt(999.4), '+999');
  assert.equal(kfmt(-62), '−62');
  assert.equal(kfmt(0.3), '0');
  assert.equal(kfmt(123456), '+123k');
  assert.equal(kfmt(-1250000), '−1.3M');
  assert.equal(kfmt(null), '—');
  assert.equal(kfmt(NaN), '—');
  assert.equal(kfmt(Infinity), '—');
  assert.equal(kfmt(-Infinity), '—');
});

test('nowMult：有实时倍数就用它，没有才用曲线最后一点', () => {
  assert.equal(nowMult({ metrics: { multiple: 1.563 }, view: { last: 1.561 } }), 1.563);
  assert.equal(nowMult({ metrics: {}, view: { last: 1.561 } }), 1.561);
  assert.equal(nowMult({ metrics: null, view: null }), null);
});
