// 健身页教练的假后台：静态网页 + 一套现编的数据，会收 POST 并改状态。给 gym_coach_ui.test.mjs 和截图用，数字、话、key 全是编的。
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..'), WEB = path.join(ROOT, 'web');
const EX = JSON.parse(fs.readFileSync(path.join(ROOT, 'src/workbench/gym/exercises.json'), 'utf8'));
// 部位名和牵涉的肌肉照后端那张表读，不另抄
const PLACES = [...fs.readFileSync(path.join(ROOT, 'src/workbench/gym/rules.py'), 'utf8').matchAll(/"(\w+)": \("(\S+)", (\[[^\]]+\])\)/g)].map(([, region, zh, m]) => ({ region, zh, muscles: JSON.parse(m) }));
const ymd = d => d.toLocaleDateString('sv');
export const plus = n => ymd(new Date(Date.now() + n * 864e5));
const zf = id => { const x = EX.find(e => e.id === id); return { id, zh: x.zh, fr: x.fr }; };

const PLAN = [['lat_pulldown', 4, 40], ['seated_cable_row', 4, 35], ['cable_pushdown', 3, 20], ['db_curl', 3, 10], ['face_pull', 3, 15], ['cable_curl', 3, 15], ['cable_crunch', 2, 25]];
const move = ([id, sets, weight]) => ({ ...zf(id), equipment: 'cable', sets, rep_low: 8, rep_high: 12, target: null, note: '', weight, reason: '', step_kg: 1, primary: 'back', secondary: [], cues: [], approx: false, video: null, alts: [], last: [] });
const chg = (type, id, more) => ({ type, ...zf(id), from: null, from_zh: null, from_fr: null, was: '', sets: null, weight: null, reps: null, why: '', fresh: true, ...more });
const from = id => { const x = zf(id); return { from: id, from_zh: x.zh, from_fr: x.fr }; };
const CHANGES = [
  chg('tweak', 'lat_pulldown', { sets: [4, 3], why: '背还是练，少一组' }),
  chg('swap', 'overhead_db_extension', { ...from('cable_pushdown'), sets: [3, 3], why: '今天不碰绳索' }),
  chg('tweak', 'db_curl', { sets: [3, 2], weight: [10, 8] }),
  chg('drop', 'face_pull', { sets: [3, 0], why: '昨天肩练过了' }),
  chg('drop', 'cable_crunch', { sets: [2, 0] }),
];
const card = more => ({ status: 'changed', changed: true, mode: 'train', why: '', acute: false, day: plus(0), cardio_min: null, changes: [], totals: null, done: [], kept: 0, later: [], remembered: [], blocked: [], missed: false, sore: [], unheard: false, ...more });
// 本周 7 天：今天练 J2，前后按 J1–J5 轮着排。教练说的日期也从这里取，两处不会各编各的
const WEEK = () => { const monday = -((new Date().getDay() + 6) % 7); return Array.from({ length: 7 }, (_, i) => ({ day: plus(monday + i), kind: `d${(monday + i + 11) % 5 + 1}`, state: monday + i < 0 ? 'done' : 'planned', coached: false })); };
const CARD = () => card({ changes: CHANGES, totals: { items: [7, 5], sets: [22, 15], minutes: [67, 45] }, kept: 2,
  later: [{ kind: 'd4', title: 'Épaules', mode: 'train', day: WEEK().find(x => x.kind === 'd4' && x.day > plus(0))?.day ?? null, changes: [chg('drop', 'face_pull', { sets: [3, 0] })] }], remembered: [{ id: 6, text: '不喜欢碰绳索' }] });
const AFTER = [['lat_pulldown', 3, 40], ['seated_cable_row', 4, 35], ['overhead_db_extension', 3, 12], ['db_curl', 2, 8], ['cable_curl', 3, 15]];
const MEMORY = () => ['不喜欢碰绳索', '早上练比晚上有劲', '卧推时左肩容易不舒服', '周五一般只有半小时', '喜欢先练背再练手臂', '不想每次都加重量'].map((text, i) => ({ id: 6 - i, text, day: plus(-i) }));
const at = hm => `${plus(0)}T${hm}:00`;
const REST = { why: '你昨晚没睡好，今天歇一天，明天再接着练。' };

// 一个场景 = 健身数据 + 教练数据；场景名和界面说明的 A–G 对应
export function scene(name) {
  const next = { day: plus(0), kind: 'd2', title: 'Dos + biceps', about: '', deload: false, warmup: [], minutes: 67, stopped_muscles: [], pains: [], pain_unclear: false, pain_placed: false, pairs: PLAN.map(p => ({ a: move(p), b: null, min: 8 })),
    week: { n: 5, done: 1, days: WEEK() },
    open: null, rotation: {}, days: [1, 2, 3, 4, 5].map(i => ({ kind: `d${i}`, name: ['胸', '背', '腿', '肩', '手臂'][i - 1] })), feedback_due: null };
  const talk = { state: 'ok', text: '', busy: false, messages: [], memory: MEMORY(), spend: { month: plus(0).slice(0, 7), usd: 3.2, cap: null }, edited: false, key: { saved: true, ok: true, here: true } };
  const say = (id, who, text, c = null, hm = '13:0' + id) => talk.messages.push({ id, at: at(hm), who, text, card: c });
  const edit = c => { talk.edited = true; next.coach = { mode: 'train', why: '', edited: true, cardio_min: null, note: '', acute: false, changes: [], done: [], totals: null, ...c }; next.week.days.forEach(x => { if (x.day === plus(0) || x.day === plus(2)) x.coached = true; }); };
  const edited = () => { next.pairs = AFTER.map(p => ({ a: move(p), b: null, min: 9 })); next.minutes = 45; const c = CARD(); edit({ changes: c.changes, totals: c.totals }); };
  const off = (mode, more) => { next.pairs = []; next.minutes = 0; edit({ mode, ...REST, ...more }); };
  const [base, arg] = name.split(':');
  ({
    A() {},
    sleep() { next.tired = { sleep_min: 310, reason: '昨晚只睡了 5 小时 10 分，今天每项少做一组，重量不加', why: '', rest: false }; },
    B() { next.feedback_due = { day: plus(-1), kind: 'd1' }; },
    C() { say(1, 'me', '今天很累，不想碰绳索'); talk.busy = true; },
    D() { edited(); say(1, 'me', '今天很累，不想碰绳索'); say(2, 'coach', '行，今天轻一点。绳索下压换成哑铃颈后臂屈伸，背照练，少几组，四十五分钟能走。', CARD()); },
    E() { edited(); say(1, 'me', '今天很累，不想碰绳索'); say(2, 'coach', '行，今天轻一点。', CARD()); say(3, 'me', '弯举也再轻点');
      const c = CARD(); c.changes = c.changes.map(x => ({ ...x, fresh: x.id === 'db_curl' })); c.remembered = []; say(4, 'coach', '弯举降到 8 公斤，两组就够。', c); },
    ask() { say(1, 'me', '有点疼'); say(2, 'coach', '哪儿疼？是练的时候疼，还是平时也疼？', card({ status: 'ask', changed: false })); },
    none() { say(1, 'me', '昨天那顿吃多了'); say(2, 'coach', '没事，照常练就行。', card({ status: 'none', changed: false })); },
    blocked() { say(1, 'me', '直接给我加到 100 公斤'); say(2, 'coach', '今天先不加这么多。', card({ status: 'blocked', changed: false, blocked: ['高位下拉一次最多加 2.5 kg，100 kg 太多'] })); },
    F() { talk.state = arg; talk.text = ''; talk.key = { saved: arg !== 'no_key', ok: arg === 'no_key' ? null : arg !== 'bad_key', here: true }; if (arg === 'cap') Object.assign(talk.spend, { usd: 30.02, cap: 30 }); },
    phone() { talk.state = 'no_key'; talk.key = { saved: false, ok: null, here: false }; },
    G() { say(1, 'me', '今天很累，不想碰绳索'); say(2, 'coach', '行，今天轻一点。', CARD()); say(3, 'note', '回到原计划', null, '13:20'); next.pains = [{ region: 'shoulder', zh: '肩' }]; },
    rest() { off('rest'); if (arg) next.day = plus(+arg); say(1, 'me', '昨晚没睡'); say(2, 'coach', '今天歇一天，明天再接着练。', card({ mode: 'rest', ...REST })); },
    cardio() { off('cardio', { cardio_min: 25, why: '腿还酸，骑车或快走，能说话的强度就行。' }); say(1, 'me', '腿很酸'); say(2, 'coach', '今天不练器械，骑二十五分钟车。', card({ mode: 'cardio', cardio_min: 25 })); },
    unclear() { next.pain_unclear = true; say(1, 'me', '下蹲就疼'); say(2, 'coach', '行，先不加。你说有地方疼，具体是哪里？我先不给你加重量和组数。', card({ status: 'ask', changed: false, missed: true })); },
    acute() { const why = '你说的情况可能是急性伤：今天别练了，先休息；没缓解或者加重就去看医生。好了以后告诉我，再接着排。'; off('rest', { acute: true, why }); next.pains = [{ region: 'acute', zh: '急性伤' }]; say(1, 'me', '刚才肩膀咔的一声，抬不起来'); say(2, 'coach', why, card({ mode: 'rest', acute: true, why, unheard: true })); next.pain_unclear = arg === 'unclear'; },
    later() { talk.edited = true; next.week.days.forEach(x => { x.coached = x.day === plus(2); }); say(1, 'me', '后天不想练面拉'); say(2, 'coach', '好，后天不排面拉。', card({ later: CARD().later })); },
    one() { edited(); next.pairs = next.pairs.slice(0, 1); next.coach.done = []; },
    long() { edited(); for (let i = 1; i < 14; i += 2) { say(i, 'me', '第二句话，说得长一点看看会不会换行，换行以后气泡要好看'); say(i + 1, 'coach', '听到了。', i < 11 ? null : CARD()); } },
    money() { Object.assign(talk.spend, { usd: 25.1, cap: 30 }); },
    empty() { talk.memory = []; },
  })[base]();
  return { next, talk };
}

const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.jpg': 'image/jpeg' };
// 返回 { base, posts（收到的 POST）, alts（练到一半改成休息时留下的动作带什么替代：{ 动作 id: [动作] }）, use(场景), reply（下一句教练怎么回：函数，可以返回 promise；返回 'cut' = 收到了但连接断在半路）, hold（promise：别的 POST 等它）, body（'nogoal' 没设目标 / 'new' 没设目标、手表也没数据 / 'gone' 体重读不到）, gone0（回到原计划时没有可撤的）, close }
export async function start(port = 0) {
  const s = { posts: [], use(name) { Object.assign(s, scene(name), { was: null, log: {}, past: {} }); s.posts.length = 0; s.reply = s.lost = s.fail = s.hold = s.gone0 = s.alts = s.body = null; }, close() { server.close(); server.closeAllConnections(); } };
  // 和 store.save_session 一样：同一天同一计划只有一份，按动作整项替换，没交的动作不动
  // s.log = 今天的，s.past = { 日期: 那天的 }
  const book = day => (!day || day === plus(0) ? s.log : s.past[day] ??= {});
  const rows = (k, log = s.log) => Object.entries(log[k]?.sets || {}).flatMap(([exercise_id, v]) => v.map(x => ({ exercise_id, ...x })));
  s.save = b => {
    if (b.sets.some(x => !(x.weight > 0 || (x.weight === 0 && EX.find(e => e.id === x.exercise_id)?.equipment === 'bodyweight')))) return { detail: '记录里有不合法的重量、次数或动作' }; // 和 api_gym_log 一样
    const log = book(b.day), by = Object.groupBy(b.sets, x => x.exercise_id), gone = b.cleared || [];
    if (!b.sets.length && !gone.length) return { detail: '没有任何一组记录' };
    const pick = list => JSON.stringify(list.filter(x => x.exercise_id in by || gone.includes(x.exercise_id)).map(x => [x.exercise_id, x.set_no, x.weight, x.reps]).sort());
    if (b.seen && pick(b.seen) !== pick(rows(b.kind, log))) return { detail: '刚刚变过', code: 409 };
    const one = log[b.kind] ??= { sets: {}, finished: false };
    for (const id of gone) delete one.sets[id];
    for (const [id, v] of Object.entries(by)) one.sets[id] = v.map(({ set_no, weight, reps, pain }) => ({ set_no, weight, reps, ...(pain ? { pain } : {}) }));
    if (b.finish) one.finished = true;
    if (!Object.keys(one.sets).length) delete log[b.kind]; // 撤到一组不剩：这一节就没了
    return { ok: true };
  };
  // 和 plan.next_session 一样：open = 今天还没结束的那份；saved = 今天别的几份（结束了的）
  const sore = x => s.next.pains.some(p => PLACES.find(r => r.region === p.region)?.muscles.some(m => { const e = EX.find(e => e.id === x.id); return e.primary === m || e.secondary.includes(m); }));
  const next = () => {
    const k = s.next.kind, on = s.log[k] && !s.log[k].finished, rest = Object.keys(s.log).filter(x => x !== k || !on);
    const open = on ? { n: rows(k).length, logged: rows(k) } : s.next.open, off = s.next.coach && s.next.coach.mode !== 'train';
    // 休息、有氧、急性伤：做过的动作留在 pairs 里，组数 = 做过的组数，替代动作照带（plan._coached）
    const kept = off && open ? Object.entries(Object.groupBy(open.logged, x => x.exercise_id)).flatMap(([id, v]) => { const p = PLAN.find(x => x[0] === id); return p ? [{ a: { ...move(p), sets: v.length, alts: s.alts?.[id] || [] }, b: null, min: 8 }] : []; }) : null;
    return { ...s.next, open, pairs: kept || s.next.pairs.filter(p => !sore(p.a)), ...(rest.length ? { saved: Object.fromEntries(rest.map(x => [x, rows(x)])) } : {}) };
  };
  const POST = {
    '/api/gym/coach': async b => {
      if (s.reply) return s.reply(b);
      if (s.lost === 'refused') { // Claude 拒答：进对话，程序认不出部位，GET 照样 ok
        const c = card({ status: 'blocked', changed: false, blocked: ['教练这次没给出能用的回答'], unheard: true }), id = s.talk.messages.length + 1, text = '这次没改成，计划我没动。换个说法再试一次也行。';
        s.talk.messages.push({ id, at: at('13:3' + id), who: 'me', text: b.text, card: null }, { id: id + 1, at: at('13:3' + (id + 1)), who: 'coach', text, card: c });
        return { status: 'blocked', text, card: c };
      }
      if (s.lost) { // 真断网（offline / error）和后端一样：说了疼的话进对话、认出来的部位先停，GET 的 state 照样是 ok；没说疼就什么都不留
        const r = PLACES.find(x => b.text.includes(x.zh + '疼'));
        if (!r) return { status: s.lost, text: '没连上网。', card: null };
        const c = card({ status: s.lost, sore: [r.zh], unheard: true }), id = s.talk.messages.length + 1, text = '没连上网。你刚才那句还在。';
        s.talk.messages.push({ id, at: at('13:3' + id), who: 'me', text: b.text, card: null }, { id: id + 1, at: at('13:3' + (id + 1)), who: 'coach', text, card: c });
        await POST['/api/gym/coach/pain'](r);
        return { status: s.lost, text, card: c };
      }
      const n = scene('D');
      n.talk.messages[0].text = b.text;
      Object.assign(s, n);
      return { status: 'changed', text: '', card: n.talk.messages[1].card };
    },
    '/api/gym/log': b => s.save(b), '/api/gym/finish': b => { for (const x of Object.values(s.log)) x.finished = b.done !== false; return { ok: true }; },
    '/api/gym/feedback': () => { s.next.feedback_due = null; return { ok: true }; },
    '/api/gym/coach/reset': b => {
      if (b.undo) { Object.assign(s, s.was); return { ok: true, n: 1, undo: 0, paused: [] }; }
      s.was = { next: s.next, talk: s.talk };
      const { next, talk } = scene('A');
      talk.messages = [...s.talk.messages, { id: 99, at: at('13:20'), who: 'note', text: '回到原计划', card: null }];
      Object.assign(s, { next: { ...next, pains: s.next.pains }, talk });
      return { ok: true, n: s.gone0 ? 0 : 1, undo: s.gone0 ? 0 : 1, paused: [] };
    },
    '/api/gym/coach/heal': b => { const { next } = scene('A'); s.next = { ...(b.region === 'acute' ? next : s.next), pain_unclear: s.next.pain_unclear, pain_placed: s.next.pain_placed, pains: s.next.pains.filter(p => p.region !== b.region) }; return { ok: true }; },
    '/api/gym/coach/pain': b => {
      const r = PLACES.find(x => x.region === b.region);
      if (!r) return { detail: '未知部位' };
      if (!s.next.pains.some(x => x.region === r.region)) s.next.pains = [...s.next.pains, { region: r.region, zh: r.zh }];
      s.next.pain_placed = s.next.pain_unclear;
      return { ok: true };
    },
    '/api/gym/coach/forget': b => {
      s.gone ??= {};
      if (b.undo) s.talk.memory.unshift(s.gone[b.id]); else { s.gone[b.id] = s.talk.memory.find(m => m.id === b.id); s.talk.memory = s.talk.memory.filter(m => m.id !== b.id); }
      return { ok: true };
    },
    '/api/gym/coach/key': b => {
      const no = { 'fake-short': ['bad_key', '这个 key 不对，检查一下有没有少粘一截'], 'fake-empty': ['no_credit', 'key 是对的，但没有额度了'], 'fake-offline': ['offline', '没连上，没法试，所以还没存'] }[b.key];
      if (no) return { ok: false, state: no[0], text: no[1] };
      Object.assign(s.talk, { state: 'ok', key: { saved: true, ok: true, here: true } });
      return { ok: true, shadowed: false, text: '已存好、能用' };
    },
    '/api/i18n/missing': () => ({ ok: true }),
  };
  const GET = q => ({
    '/api/gym/day': { on: q.get('day'), deload: false, saved: { ...(q.get('day') === plus(0) && s.next.open ? { [s.next.kind]: s.next.open.logged } : {}), ...Object.fromEntries(Object.keys(book(q.get('day'))).map(k => [k, rows(k, book(q.get('day')))])) } },
    '/api/gym/exercises': Object.fromEntries(EX.map(({ id, zh, fr, equipment }) => [id, { zh, fr, equipment }])), '/api/gym/next': next(), '/api/gym/coach': { ...s.talk, unheard: s.talk.messages.some(m => m.card?.unheard), regions: PLACES.map(({ region, zh }) => ({ region, zh })) }, '/api/gym/volume': { back: 40, chest: 32, quads: 24, biceps: 20, triceps: 16, abs: 12, calves: 8 },
    ...(s.body === 'gone' ? {} : { '/api/body': {
      goal: { height_cm: 170, age: 30, sex: 'male', start_day: plus(-30), start_kg: 80, target_lo: 70, target_hi: 70, end_day: plus(90), bottle_ml: 500 },
      weights: [], plan: { rate: 0.5, mid: 70, expected_today: 78, points: [] }, status: { state: 'nodata' }, trend: null, adjusts: [], lost: 0, progress: 0,
      targets: { kcal: 2000, protein_g: 100, water_ml: 2000, tdee: 2400, basis: '', adjust_total: 0, reasons: [] },
      rings: Object.fromEntries(['training', 'activity', 'sleep', 'water'].map(k => [k, { value: 100, target: 400, done: false, state: '' }])),
      week: Array.from({ length: 7 }, (_, i) => ({ day: plus(i - 6), sleep_min: 400, steps: 5000, active_kcal: 300 })),
      ...(s.body === 'new' ? { week: Array.from({ length: 7 }, (_, i) => ({ day: plus(i - 6), sleep_min: null, steps: null, active_kcal: null })) } : {}),
      ...(s.body === 'nogoal' || s.body === 'new' ? { goal: null, plan: null, status: null, targets: null, rings: null, lost: null, progress: null } : {}), // 和 body.summary 没设目标时一样
    } }),
    '/api/week': { days: [{ date: plus(0), rows: [['14:00', '15:00', '健身', '习惯']] }] }, '/api/i18n/content': {}, '/api/version': { web: 'test' },
  });
  const server = http.createServer(async (q, r) => {
    const u = new URL(q.url, 'http://x'), p = u.pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
    const json = (code, o) => r.writeHead(code, { 'Content-Type': 'application/json' }).end(JSON.stringify(o));
    if (q.method === 'POST') {
      let t = '';
      for await (const c of q) t += c;
      const body = JSON.parse(t || '{}');
      s.posts.push([p, body]);
      if (p !== '/api/gym/coach') await s.hold;
      if (!POST[p] || s.fail === p) return json(500, {});
      const o = await POST[p](body);
      if (o !== 'cut') return json(o.code || (o.detail ? 400 : 200), o);
      // 先回一个头再断：一个字都没回就断的话，浏览器会自己把 POST 重发几遍，量到的就不是页面发了几次
      r.writeHead(200, { 'Content-Type': 'application/json', 'Content-Length': 99 }).write('{');
      return void setTimeout(() => q.socket.destroy(), 50);
    }
    if (p === '/api/events') return void r.writeHead(200, { 'Content-Type': 'text/event-stream' }).write(':\n\n');
    const d = GET(u.searchParams);
    if (p in d) return json(200, d[p]);
    if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
  });
  s.use('A');
  await new Promise(ok => server.listen(port, '127.0.0.1', ok));
  s.base = `http://127.0.0.1:${server.address().port}`;
  return s;
}
