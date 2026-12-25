
// 「J 几排在哪天」只有日历条（/api/gym/next 的 week.days）说了算：换一天练以后会整条挪动，教练的话里存着的日期是旧的。
// x = 教练改动里后面的一节 { kind, mode }；old = 收起来的旧改动，只讲当时改了什么。返回 { day }；这周没排到 day 是 null；整条已经不管用了返回 null
export function laterDay(days, x, today, old = false) {
  const on = days.find(s => s.day >= today && s.kind === x.kind && s.state !== 'rest' && (old || x.mode === 'train' || s.coached));
  return on ? { day: on.day } : old || x.mode === 'train' ? { day: null } : null; // 休息和有氧认日期，挪走了就不算数
}

// ---- 断在半路的那句话 ----
// down = { text, last: 发之前最后一条消息的 id }：后面多出来一条一样的，就是后端其实收到了
export const received = (down, messages) => !!down && messages.some(m => m.who === 'me' && m.id > down.last && m.text === down.text);
// 从输入框里拿掉已经收到的那句，后来又打的字留着
export const unsay = (draft, text) => (draft === text ? '' : draft.startsWith(text + '\n') ? draft.slice(text.length + 1) : draft);

// ---- 训练页记在本机的那份 ----
// 本机记过的每一组，不管那个动作还在不在今天的计划里（教练可能后来拿掉了）
export const allSets = sets => Object.entries(sets || {}).flatMap(([exercise_id, v]) => v.map(x => ({ exercise_id, ...x })));
// 现场换的动作记成「原动作 id → 换成的 id」。12-22 以前记的是「第几项 + a/b」，计划一改就对不上：照现在的计划换成新的，对不上的丢掉（组还在）
export const swapsById = (swap, pairs) => Object.fromEntries(Object.entries(swap || {}).flatMap(([key, to]) => {
  const m = /^(\d+)([ab])$/.exec(key), x = m && pairs[m[1]]?.[m[2]];
  return !m ? [[key, to]] : x?.alts?.some(a => a.id === to) ? [[x.id, to]] : [];
}));
// 重量收不收，和后端 api_gym_log 一样：自重动作能是 0，别的都要大于 0
export const kgOk = (x, w) => Number.isFinite(w) && (w > 0 || (w === 0 && x.equipment === 'bodyweight'));
// 本机第一组没填重量的（12-22 以前记得进去，后端整份不收）；moves = { 动作 id: 动作 }
export const blank = (s, moves) => Object.entries(s.sets || {}).map(([id, v]) => ({ id, i: v.findIndex(o => moves[id] && !kgOk(moves[id], o.weight)) })).find(o => o.i >= 0) || null;
// 补上那一组的重量；kg = null 是删掉那一组
export const fill = (s, { id, i }, kg) => { s.sets[id] = kg == null ? s.sets[id].filter((_, j) => j !== i).map((o, j) => ({ ...o, set_no: j + 1 })) : s.sets[id].with(i, { ...s.sets[id][i], weight: kg }); };
// 交给 /api/gym/log 的整份。cleared = 撤到 0 组的动作；seen = 交之前后端有的组，对不上（刚有别的设备存过）后端不收
export const logBody = (s, deload, finish = false, skipped = []) => ({ day: s.day, kind: s.kind, deload, sets: allSets(s.sets), skipped, finish,
  cleared: Object.keys(parse(s.sent) || {}).filter(id => !s.sets[id]?.length), seen: s.sent ? JSON.parse(s.sent) : undefined,
  swaps: Object.entries(s.swap || {}).filter(([from, to]) => !/^\d+[ab]$/.test(from) && s.sets[to]?.length).map(([planned, actual]) => ({ planned, actual })) });

// ---- 和后端对账：别的设备可能也记了，交之前先读一遍、合到一起，谁记的都不丢 ----
// s.sent = 上次对上时后端有的组；s.tried = 交出去没等到回音的那份（可能其实存上了）。都是 allSets 的 JSON
const byMove = list => {
  const out = {};
  for (const { exercise_id, set_no, weight, reps, pain = false } of list) (out[exercise_id] ||= []).push({ set_no, weight, reps, pain });
  return out;
};
const same = (a, b) => { let i = 0; while (i < a.length && i < b.length && a[i].weight === b[i].weight && a[i].reps === b[i].reps) i++; return i; }; // 开头几组一样
const parse = json => (json ? byMove(JSON.parse(json)) : null);
const ids = (...xs) => [...new Set(xs.flatMap(x => Object.keys(x || {})))];
// 后端那一天的组。d = /api/gym/day（写着 on）或 /api/gym/next（只有今天）；不是同一天的返回 undefined
const rows = (s, d) => ((d.on || new Date().toLocaleDateString('sv')) !== s.day ? undefined : d.open && d.kind === s.kind ? d.open.logged : d.saved?.[s.kind] || []);
// 本机和后端有没有对不上的：多记的、撤掉的（撤到 0 组也算）、交出去没等到回音的
export const unsaved = s => {
  const had = parse(s.sent) || {};
  return !!s.tried || ids(had, s.sets).some(id => { const a = s.sets?.[id] || [], b = had[id] || []; return a.length !== b.length || same(a, b) < a.length; });
};
// 按动作三方合并：后端后来多的 + 本机后来多的，各自撤掉的都算撤掉
export function pull(s, d) {
  const now = rows(s, d);
  if (!now) return;
  const had = parse(s.sent), tried = parse(s.tried), all = byMove(now);
  for (const id of ids(all, s.sets)) {
    const theirs = all[id] || [], mine = s.sets[id] || [], t = tried && (tried[id] || []);
    let base = had ? had[id] || [] : mine.slice(0, same(mine, theirs)); // 12-22 以前的本机记录没写存没存过：开头一样的当存过
    const k = same(base, theirs);
    if (t && same(t, theirs) === t.length && (t.length > base.length || (k < base.length && k <= t.length))) base = t; // 那次其实存上了（撤掉的也算）
    const a = same(mine, base), b = same(theirs, base);
    s.sets[id] = [...theirs.slice(0, Math.min(a, b)), ...theirs.slice(b), ...mine.slice(a)].map((x, i) => ({ ...x, set_no: i + 1 }));
  }
  s.sent = JSON.stringify(now);
  delete s.tried;
}
// 存进后端；成了返回 ''，没成返回原因，本机的组都还在。io = { get 读那一天, put(url, body, 有回音时叫一声) 返回 'stale' = 刚有别的设备存过, save 写本机 }
export async function sync(s, io, { end = false, skipped = () => [] } = {}) {
  for (let i = 0; i < 3; i++) {
    let d;
    try { d = await io.get(s.day); } catch { break; } // 不知道后端有几组，不敢整项替换
    const lost = s.tried;
    pull(s, d);
    if (!end && !unsaved(s)) { io.save(); return ''; }
    const body = logBody(s, d.deload, end, skipped());
    s.tried = JSON.stringify(body.sets);
    io.save();
    const why = await io.put('/api/gym/log', body, () => { delete s.tried; });
    if (!why) s.sent = JSON.stringify(body.sets);
    if (why === 'stale' && lost) s.tried = lost; // 刚存进去的也可能是上次没等到回音的那份，别当成别的设备记的
    io.save();
    if (why !== 'stale') return why;
  }
  return '没保存成功，请稍后再试';
}
