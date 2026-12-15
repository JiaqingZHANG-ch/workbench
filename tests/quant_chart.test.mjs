import { test } from 'node:test';
import assert from 'node:assert/strict';
import { niceStep, ticks, decimals, trough, valueAt, pct, mult, span } from '../web/quant-chart.js';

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
