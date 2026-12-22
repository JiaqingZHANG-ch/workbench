// 健身页教练里不用开浏览器就能查的：哪天第几练、断线认不认得出、训练记录交得全不全、固定文案有没有译文
import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { FIXED, allSets, blank, fill, kgOk, laterDay, logBody, pieces, received, swapsById, sync, unsaved, unsay } from '../web/gym-logic.js';
import { tr } from '../web/i18n.js';
import { plus, scene, start } from './gym_coach_fake.mjs';

const week = kinds => kinds.map((kind, i) => ({ day: `2026-11-${30 + i}`.replace(/11-3([1-6])/, (_, n) => `12-0${n}`), kind, state: 'planned', coached: false }));
const T = '2026-11-30', x = { kind: 'd4', mode: 'train', day: '2026-12-02' };

test('换一天练以后日历条挪了：照日历条说，不用存着的日期', () => {
  assert.deepEqual(laterDay(week(['d2', 'd3', 'd4', 'd5']), x, T), { day: '2026-12-02' });
  assert.deepEqual(laterDay(week(['d3', 'd4', 'd5', 'd2']), x, T), { day: '2026-12-01' });
  assert.deepEqual(laterDay(week(['d4', 'd5', 'd1', 'd2']), x, T), { day: T });
  assert.deepEqual(laterDay(week(['d5', 'd1', 'd2', 'd3']), x, T), { day: null }); // 这周没排到
});

test('休息认日期：挪走以后不管用了就不写，还管用才写', () => {
  const days = week(['d5', 'd2', 'd3', 'd4']), rest = { ...x, mode: 'rest' };
  assert.equal(laterDay(days, rest, T), null);
  days[3].coached = true;
  assert.deepEqual(laterDay(days, rest, T), { day: '2026-12-03' });
});

test('假数据：每个场景、一周里哪天跑，几处写的日期和 J 号都对得上日历条', () => {
  for (let i = 0; i < 7; i++) {
    mock.timers.enable({ apis: ['Date'], now: new Date(2026, 10, 30 + i, 12) });
    try {
      for (const name of ['A', 'B', 'D', 'E', 'G', 'later', 'long', 'one', 'rest', 'cardio', 'acute']) {
        const { next, talk } = scene(name), on = day => next.week.days.find(s => s.day === day);
        assert.equal(on(next.day).kind, next.kind, `${name} 今天`);
        const due = next.feedback_due;
        if (due && on(due.day)) assert.equal(on(due.day).kind, due.kind, `${name} 昨天`);
        for (const l of talk.messages.flatMap(m => m.card?.later || [])) assert.equal(laterDay(next.week.days, l, plus(0)).day, l.day, `${name} ${l.day} ${l.kind}`);
      }
    } finally { mock.timers.reset(); }
  }
});

test('假数据：写的「几个动作、几组」等于列出来的加起来', () => {
  for (const name of ['A', 'D', 'E']) {
    const { next, talk } = scene(name), xs = next.pairs.map(p => p.a), sum = xs.reduce((n, x) => n + x.sets, 0);
    for (const t of [next.coach?.totals, ...talk.messages.map(m => m.card?.totals)].filter(Boolean)) assert.deepEqual([t.items[1], t.sets[1]], [xs.length, sum], name);
  }
});

// ---- 断在半路的那句话 ----
test('连接断了但后端其实收到了：认得出来，输入框里只拿掉那一句', () => {
  const down = { text: '今天很累', last: 4 }, me = (id, text) => ({ id, who: 'me', text });
  assert.equal(received(down, [me(3, '今天很累'), me(5, '今天很累')]), true);
  assert.equal(received(down, [me(3, '今天很累')]), false, '以前说过一样的话不算');
  assert.equal(received(down, [me(5, '肩疼'), { id: 6, who: 'coach', text: '今天很累' }]), false);
  assert.equal(received({ ...down, last: Infinity }, [me(5, '今天很累')]), false, '那次根本没发出去');
  assert.equal(received(null, [me(5, '今天很累')]), false);
  assert.equal(unsay('今天很累', '今天很累'), '');
  assert.equal(unsay('今天很累\n肩也疼', '今天很累'), '肩也疼');
  assert.equal(unsay('今天很累了', '今天很累'), '今天很累了');
});

// ---- 主人的训练记录一组都不能丢 ----
const set = n => ({ set_no: n, weight: 20, reps: 10, pain: false });
test('断网时记的组，动作后来被教练拿掉：结束时照样交', () => {
  const s = { day: T, kind: 'd2', sets: { lat_pulldown: [set(1), set(2)], face_pull: [set(1)], db_curl: [] }, swap: {} }; // face_pull 已经不在计划里
  const body = logBody(s, false, true, ['db_curl']);
  assert.deepEqual(body.sets, [{ exercise_id: 'lat_pulldown', ...set(1) }, { exercise_id: 'lat_pulldown', ...set(2) }, { exercise_id: 'face_pull', ...set(1) }]);
  assert.deepEqual([body.day, body.kind, body.finish, body.skipped], [T, 'd2', true, ['db_curl']]);
  assert.deepEqual(allSets(undefined), []);
});

test('换动作按原动作记：计划挪了位置也不写错；本机的旧格式还读得出', () => {
  const x = (id, ...alts) => ({ id, alts: alts.map(id => ({ id })) });
  const pairs = [{ a: x('lat_pulldown', 'pullup'), b: x('db_curl', 'cable_curl') }, { a: x('face_pull', 'reverse_fly'), b: null }];
  const swap = swapsById({ '0b': 'cable_curl', '1a': 'pullup', '7a': 'x', lat_pulldown: 'pullup' }, pairs);
  assert.deepEqual(swap, { db_curl: 'cable_curl', lat_pulldown: 'pullup' }, '旧格式对得上才换，对不上的丢掉');
  const s = { day: T, kind: 'd2', sets: { cable_curl: [set(1)], pullup: [] }, swap: { ...swap, '1a': 'cable_curl' } };
  assert.deepEqual(logBody(s, false).swaps, [{ planned: 'db_curl', actual: 'cable_curl' }], '没做的、还没换成新格式的不写');
});

// 两台设备轮着记：每台一份本机记录，后端是同一个假后端（按动作整项替换）。练过的组一组不能少、也不能多
const LOG = '/api/gym/log', LAT = 'lat_pulldown';
async function gym(fn) {
  const s = await start();
  const link = {
    get: async (day = plus(0)) => (await fetch(s.base + '/api/gym/day?day=' + day)).json(),
    put: async (url, body, heard) => { try { const r = await fetch(s.base + url, { method: 'POST', body: JSON.stringify(body) }); heard(); return r.ok ? '' : r.status === 409 ? 'stale' : '没保存成功，请稍后再试'; } catch { return '没有回音'; } },
    save() {},
  };
  const device = (kind = 'd2') => ({ day: plus(0), kind, sent: '[]', swap: {}, sets: {} });
  const add = (d, reps, id = LAT) => (d.sets[id] ||= []).push({ set_no: d.sets[id].length + 1, weight: 40, reps, pain: false });
  const go = (d, end, more) => sync(d, { ...link, ...more }, { end });
  const has = (kind = 'd2', id = LAT) => (s.log[kind]?.sets[id] || []).map(x => x.reps);
  try { await fn({ s, device, add, go, has }); } finally { s.close(); }
}

test('两台设备交替记：最后组数对得上，数字一样的组也不会被当成同一组', async () => {
  for (const reps of [[12, 11, 10, 9, 8, 7], [10, 10, 10, 10, 10, 10]]) await gym(async ({ s, device, add, go, has }) => {
    const pc = device(), phone = device();
    for (const [i, r] of reps.entries()) { const d = i % 2 ? phone : pc; add(d, r); assert.equal(await go(d), ''); }
    assert.deepEqual(has(), reps);
    assert.deepEqual(s.log.d2.sets[LAT].map(x => x.set_no), [1, 2, 3, 4, 5, 6]);
    assert.equal(await go(pc, true), '');
    assert.deepEqual(has(), reps, '记得少的那台点结束，不能盖掉');
    assert.equal(pc.sets[LAT].length, 6);
  });
});

test('电脑带着 2 组，手机练到 4 组并结束：电脑没有新的就什么都不交；有没存过的一组也不丢', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device(), phone = device();
    add(pc, 12); add(pc, 11);
    await go(pc);
    await go(phone);
    add(phone, 10); add(phone, 9);
    await go(phone, true);
    s.next.kind = 'd3'; // 轮到下一天了
    const k = s.posts.length;
    assert.equal(unsaved(pc), false);
    assert.equal(await go(pc), '');
    assert.deepEqual([has(), s.posts.length - k], [[12, 11, 10, 9], 0]);
    add(pc, 8);
    assert.equal(unsaved(pc), true);
    await go(pc);
    assert.deepEqual([has(), has('d3')], [[12, 11, 10, 9, 8], []]);
  });
});

test('存失败、没回音、读不到：本机的组都留着，再存一次不多不少', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device(), phone = device();
    add(pc, 10);
    s.fail = LOG;
    assert.notEqual(await go(pc), '');
    assert.deepEqual([pc.sets[LAT].length, unsaved(pc)], [1, true]);
    const k = s.posts.length;
    assert.notEqual(await go(pc, false, { get: async () => { throw new Error('断网'); } }), '');
    assert.equal(s.posts.length, k, '不知道后端有几组，就不交');
    s.fail = null;
    add(phone, 10); // 断网时手机也记了数字一样的一组
    await go(phone);
    await go(pc);
    assert.deepEqual(has(), [10, 10]);
    add(pc, 10);
    assert.notEqual(await go(pc, false, { put: async (_, b) => { s.save(b); return '没有回音'; } }), ''); // 其实存上了，回音丢了
    await go(phone);
    add(phone, 9);
    await go(phone);
    await go(pc);
    assert.deepEqual(has(), [10, 10, 10, 9]);
  });
});

test('撤销过一组再存：别的设备后来记的留着，撤掉的不回来', async () => {
  await gym(async ({ device, add, go, has }) => {
    const pc = device(), phone = device();
    add(pc, 12); add(pc, 11); add(pc, 5, 'db_curl');
    await go(pc);
    await go(phone);
    add(phone, 9);
    await go(phone);
    pc.sets[LAT].pop();
    pc.sets.db_curl.pop(); // 撤到 0 组
    add(pc, 8);
    await go(pc);
    assert.deepEqual(has(), [12, 9, 8]);
    add(pc, 7);
    await go(pc);
    assert.deepEqual([has(), pc.sets.db_curl], [[12, 9, 8, 7], []]);
  });
});

test('撤到 0 组：后端也撤掉，别的动作、别的设备记的留着；另一台不会再交回来', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device(), phone = device();
    add(pc, 12); add(pc, 5, 'db_curl');
    await go(pc);
    await go(phone); // 手机上也看得到这两个动作
    pc.sets.db_curl.pop();
    assert.equal(unsaved(pc), true, '撤掉的也算没存');
    assert.equal(await go(pc), '');
    assert.deepEqual([has(), has('d2', 'db_curl'), unsaved(pc)], [[12], [], false]);
    add(phone, 11);
    await go(phone);
    assert.deepEqual([has(), has('d2', 'db_curl')], [[12, 11], []], '手机再存不会把撤掉的带回来');
    pc.sets[LAT].pop();
    await go(pc);
    assert.deepEqual(has(), [11], '只撤自己那一组');
    pc.sets[LAT].pop();
    await go(pc);
    assert.equal(s.log.d2, undefined, '一组不剩，这一节也没了');
  });
});

test('保存超时但其实存上了，再撤销：后端也撤掉，别的设备后来记的留着', async () => {
  for (const other of [false, true]) await gym(async ({ s, device, add, go, has }) => {
    const pc = device(), phone = device();
    add(pc, 12);
    assert.notEqual(await go(pc, false, { put: async (_, b) => { s.save(b); return '没有回音'; } }), '');
    if (other) { await go(phone); add(phone, 9); await go(phone); }
    pc.sets[LAT].pop();
    assert.equal(unsaved(pc), true, '不知道存没存上，也要再对一次');
    assert.equal(await go(pc), '');
    assert.deepEqual([has(), pc.sets[LAT].map(x => x.reps), unsaved(pc)], other ? [[9], [9], false] : [[], [], false]);
  });
});

test('读完到交上去之间别的设备又记了一组：重读再交，撤一组不会带走它', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device();
    add(pc, 12);
    await go(pc);
    pc.sets[LAT].pop();
    let n = 0;
    const get = async () => { const d = await (await fetch(`${s.base}/api/gym/day?day=${plus(0)}`)).json(); if (!n++) s.log.d2.sets[LAT].push({ set_no: 2, weight: 40, reps: 9 }); return d; };
    assert.equal(await go(pc, false, { get }), '');
    assert.deepEqual([has(), n], [[9], 2]);
  });
});

test('撤到 0 组没回音、其实撤掉了，接着又记一组一样的：新记的还在', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device();
    add(pc, 12);
    await go(pc);
    pc.sets[LAT].pop();
    assert.notEqual(await go(pc, false, { put: async (_, b) => { s.save(b); return '没有回音'; } }), '');
    assert.deepEqual(has(), []);
    add(pc, 12);
    assert.equal(await go(pc), '');
    assert.deepEqual([has(), pc.sets[LAT].length], [[12], 1]);
  });
});

test('上次没回音的那份，恰好在读完以后才存进去：不会变成两倍', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const pc = device();
    let slow, n = 0;
    add(pc, 12);
    await go(pc, false, { put: async (_, b) => { slow = b; return '没有回音'; } });
    const get = async () => { const d = await (await fetch(`${s.base}/api/gym/day?day=${plus(0)}`)).json(); if (!n++) s.save(slow); return d; };
    assert.equal(await go(pc, false, { get }), '');
    assert.deepEqual([has(), pc.sets[LAT].length], [[12], 1]);
  });
});

test('同一天两台设备都记过，昨天没存上的那台今天才补：合到昨天，不进今天', async () => {
  await gym(async ({ s, device, add, go }) => {
    const pc = device(), phone = device();
    pc.day = phone.day = plus(-1);
    add(phone, 12); add(phone, 7, 'db_curl');
    await go(phone);
    add(pc, 10); add(pc, 9);
    assert.equal(await go(pc), '');
    const y = s.past[plus(-1)].d2.sets;
    assert.deepEqual([y[LAT].map(x => x.reps), y.db_curl.length, s.log], [[12, 10, 9], 1, {}]);
  });
});

test('存的时候又记了一组：下一次照样交上去', async () => {
  await gym(async ({ device, add, go, has }) => {
    const pc = device();
    add(pc, 12);
    const first = go(pc, false, { save() { if (pc.sets[LAT].length < 2) add(pc, 11); } });
    await first;
    await go(pc);
    assert.deepEqual(has(), [12, 11]);
  });
});

test('旧版本留在本机的、没写存没存过：和后端开头一样就不算新的', async () => {
  await gym(async ({ device, add, go, has }) => {
    const pc = device(), phone = device();
    for (const r of [12, 11, 10]) add(phone, r);
    await go(phone);
    delete pc.sent;
    add(pc, 12); add(pc, 11);
    await go(pc);
    assert.deepEqual([has(), pc.sets[LAT].length], [[12, 11, 10], 3]);
  });
});

test('填 0 公斤：要填重量的动作不收，自重的照旧收', () => {
  const cable = { equipment: 'cable' }, body = { equipment: 'bodyweight' };
  assert.deepEqual([0, -1, NaN, null, 2.5].map(w => kgOk(cable, w)), [false, false, false, false, true]);
  assert.deepEqual([0, -1, NaN, null, 2.5].map(w => kgOk(body, w)), [true, false, false, false, true]);
});

test('本机已经有 0 公斤的组：一组一组找出来，补上或删掉以后交得上去', async () => {
  await gym(async ({ s, device, add, go, has }) => {
    const moves = await (await fetch(s.base + '/api/gym/exercises')).json(), pc = device();
    add(pc, 12); add(pc, 11); add(pc, 10); add(pc, 8, 'pull_up');
    pc.sets[LAT][0].weight = pc.sets[LAT][1].weight = pc.sets.pull_up[0].weight = 0;
    assert.notEqual(await go(pc), '', '后端整份不收');
    assert.deepEqual(blank(pc, moves), { id: LAT, i: 0 });
    fill(pc, { id: LAT, i: 0 }, 40);
    assert.deepEqual(blank(pc, moves), { id: LAT, i: 1 });
    fill(pc, { id: LAT, i: 1 }, null);
    assert.equal(blank(pc, moves), null, '自重的 0 不算');
    assert.equal(await go(pc), '');
    assert.deepEqual([has(), s.log.d2.sets[LAT].map(x => [x.set_no, x.weight]), has('d2', 'pull_up')], [[12, 10], [[1, 40], [2, 40]], [8]]);
  });
});

// ---- 程序写死的话要有译文，私人的话不许混进去 ----
test('教练的固定文案：每句都有法语和英语，而且后端真的这么写', () => {
  const py = ['coach', 'plan'].map(f => fs.readFileSync(new URL(`../src/workbench/gym/${f}.py`, import.meta.url), 'utf8')).join('\n');
  for (const t of FIXED) {
    assert.ok(tr(t) && tr(t, 'en'), `缺译文：${t}`);
    assert.ok(py.includes(t.replace(/。$/, '')), `后端已经不这么写了：${t}`);
  }
  assert.match(py, /牵涉到\{.*\}的动作我先拿掉了，不疼了点「恢复」。/);
  assert.match(py, /疼，先停"/);
  const shadow = py.match(/"shadowed": True, "text": "([^"]+)"/)[1];
  assert.ok(tr(shadow) && tr(shadow, 'en'));
  assert.doesNotMatch(shadow, /环境变量/);
});

test('一段话里只认程序写的那几句，其余原样、不翻', () => {
  const p = pieces('我的私事。牵涉到肩、腰的动作我先拿掉了，不疼了点「恢复」。你说有地方疼，具体是哪里？我先不给你加重量和组数。');
  assert.deepEqual(p.map(x => !!x.fr && !!x.en), [false, true, true]);
  assert.equal(p[0].zh, '我的私事。');
  assert.match(p[1].fr, /épaules, bas du dos/);
  assert.match(p[1].en, /shoulders, lower back/);
  assert.equal(p.map(x => x.zh).join(''), '我的私事。牵涉到肩、腰的动作我先拿掉了，不疼了点「恢复」。你说有地方疼，具体是哪里？我先不给你加重量和组数。');
  assert.deepEqual(pieces('牵涉到我朋友的动作我先拿掉了，不疼了点「恢复」。').map(x => x.fr), [undefined]);
  assert.match(pieces('膝盖疼，先停')[0].fr, /genou/);
  assert.match(pieces('这个月约用了 $30，到上限了，下个月 1 号恢复。')[0].en, /\$30/);
  assert.deepEqual(pieces(''), []);
  for (const z of fs.readFileSync(new URL('../src/workbench/gym/rules.py', import.meta.url), 'utf8').match(/REGIONS = \{[\s\S]*?\n\}/)[0].matchAll(/: \("([^"]+)"/g)) assert.ok(pieces(z[1] + '疼，先停')[0].fr, z[1]);
});
