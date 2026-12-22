// 主页健身卡的「下一次」：给一份 /api/gym/next 和本周日程，要和健身页说的一样。数据全是编的。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { nextGym } from '../web/gym-home.js';
import { tr } from '../web/i18n.js';

const TODAY = '2027-01-05', LATER = '2027-01-07';
const days = [{ date: TODAY, rows: [['09:00', '10:00', '线性代数', 'class'], ['18:30', '19:30', '健身：腿', 'must']] }, { date: LATER, rows: [['14:00', '15:00', '健身', 'must']] }];
const nx = x => ({ day: LATER, kind: 'd1', title: '第 1 天 · 推', days: [{ kind: 'd1', name: '推' }, { kind: 'd3', name: '腿' }], open: null, ...x });
const go = x => nextGym(nx(x), days, TODAY);

test('练哪天听接口的，不听日程文字；钟点从日程取', () => {
  assert.deepEqual(go(), { tag: '下一次', j: 'J1', what: '推', when: '07/01 14:00' });
  assert.deepEqual(go({ day: TODAY }), { tag: '下一次', j: 'J1', what: '推', when: '05/01 18:30' }); // 日程写的是腿，教练换成了推
  assert.equal(go({ day: '2027-01-09' }).when, '09/01'); // 那天日程里没写健身：只写日期
});

test('教练改成休息、有氧、先别练：照说，不写练什么和钟点', () => {
  const c = x => ({ coach: { mode: 'rest', acute: false, cardio_min: null, ...x } });
  assert.deepEqual(go({ day: TODAY, ...c() }), { tag: '', j: '', what: '今天休息', when: '05/01' });
  assert.equal(go(c()).what, '下一次休息');
  assert.equal(go({ day: TODAY, ...c({ acute: true }) }).what, '今天先别练');
  assert.deepEqual([go(c({ mode: 'cardio', cardio_min: 25 })).what, go(c({ mode: 'cardio', cardio_min: 25 })).min], ['轻松有氧', 25]);
  assert.equal(go(c({ mode: 'train' })).what, '推'); // 只改了动作：还是练
});

test('练到一半：写「今天在练」，不写已经过了的钟点', () => {
  assert.deepEqual(go({ day: TODAY, open: { n: 3, logged: [] } }), { tag: '今天在练', j: 'J1', what: '推', when: '' });
});

test('这周练完了、没排、读不到：没有这一行；没给名字就用标题', () => {
  assert.equal(go({ day: null }), null);
  assert.equal(nextGym(null, days, TODAY), null);
  assert.equal(go({ days: undefined }).what, '第 1 天 · 推');
  assert.equal(nextGym(nx(), undefined, TODAY).when, '07/01');
});

test('这几句法语、英语都有', () => {
  for (const s of ['下一次', '今天在练', '今天休息', '下一次休息', '今天先别练', '轻松有氧', '25 分钟']) for (const l of ['fr', 'en']) assert.ok(tr(s, l), `${s} ${l}`);
});
