import { el, getJson, postJson, failNote, ytFrame, openModal, closeModal } from '../ui.js';
import { muscleName } from '../muscles.js';
import { figure } from '../figure.js';
import { every, onLeave } from '../app.js';
import { ico, ringW } from '../cards.js';

// 开始训练：一次一个超级组，A/B 两张动作卡；每组点一下记下，接着自动休息倒计时；全部做完一次保存
// 记了一半的存在 localStorage（按日期），切页、刷新、关掉再开都还在；保存成功才清
// 11-29 用户：计划太死板 → 每个动作「⋯」调整（换动作 / 跳过 / 加减一组）、顶上「换一天练」「时间不够」，计划只是预先填好，记的是实际做的
// 11-29 重做照样稿方案 1（.impeccable/mockups/gym-redesign.html）：示范区固定 16:9、要领收起、调整面板从底部弹出
const KEY = 'workbench-train';
const REST_AB = 30, REST_ROUND = 90; // docs/gym-rules-research.md B5：组内 ≤30 秒，一轮做完 90–120 秒
const WARM = 5; // 热身分钟，和后端 plan.WARMUP_MIN 一样
const EQUIP = { machine: '器械', cable: '龙门架', dumbbell: '哑铃', smith: '史密斯架', bodyweight: '自重' };
// 进度条上每项的短名字：主练肌肉归到主页身体卡的六块（today.js 的 PARTS）
export const PART = { chest: '胸', back: '背', front_delts: '肩', side_delts: '肩', rear_delts: '肩', biceps: '手臂', brachialis: '手臂', forearms: '手臂', triceps: '手臂', abs: '腹', obliques: '腹', quads: '腿', hamstrings: '腿', glutes: '腿', calves: '腿' };
const today = () => new Date().toLocaleDateString('sv');
const fmt = s => Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
const num = v => Number(v).toLocaleString(document.documentElement.lang || 'zh'); // 法语界面写 2,5；输入框里照旧用点

// 法语界面（i18n.js 开着时 <html> 有 bi）动作名用法语、中文做小字；纯中文界面反过来
const FR = () => document.documentElement.classList.contains('bi');
export const nameOf = x => (FR() ? x.fr : x.zh);
// 副名：纯中文界面附法语名；法语界面只在翻译选了中文时露中文名（.sub-n，style.css），平时不夹中文。
// pre / post 是和旁边文字之间的「 · 」，跟着副名一起藏
export function subName(x, pre = '', post = '') {
  const s = el('span', pre + (FR() ? x.zh : x.fr) + post, { lang: FR() ? 'zh' : 'fr', className: 'sub-n' });
  s.dataset.noI18n = '';
  return s;
}

// 样稿里的线条图标（cards.js 没有的几样）
const PATHS = {
  more: '<circle cx="5" cy="12" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="19" cy="12" r="1.3"/>',
  done: '<path d="M5 12.5l4.5 4.5L19 7.5"/>', // 健身页「结束训练」
  play: '<path d="M7 4l13 8-13 8z"/>', down: '<path d="M6 9l6 6 6-6"/>',
  swap: '<path d="M4 7h13l-3-3M20 17H7l3 3"/>', skip: '<path d="M5 5l9 7-9 7zM18 5v14"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>', time: '<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>',
  busy: '<path d="M12 8v4M12 16h.01"/><circle cx="12" cy="12" r="9"/>', ban: '<circle cx="12" cy="12" r="9"/><path d="M6 6l12 12"/>',
  tip: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-4 10.5c.6.6 1 1.5 1 2.5h6c0-1 .4-1.9 1-2.5A6 6 0 0 0 12 3z"/>',
  go: '<path d="M5 12h14M13 6l6 6-6 6"/>', // 健身页黑卡「开练 →」
  warm: '<path d="M12 3v10M8 7l4-4 4 4M5 21h14"/>', bars: '<path d="M5 20V10M12 20V4M19 20v-7"/>', day: '<rect x="3" y="4" width="18" height="17" rx="3"/><path d="M8 2v4M16 2v4M3 10h18"/>',
};
export const icon = k => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = PATHS[k]; // 只放上面写死的路径
  return s;
};
// 每个弹层右上角的 ×
export const shut = () => {
  const x = el('button', null, { type: 'button', className: 'x', ariaLabel: '关闭' });
  x.append(ico('x'));
  x.onclick = closeModal;
  return x;
};
// 次数环 / 组数环：cards.js 的 ringW（进页时扫到位一次，style.css .hc-ring .arc）
export function ring(n, of, unit, text) {
  const r = ringW(unit);
  r.set(n, of, text);
  r.el.classList.add('gy-ring');
  return r.el;
}
// 昨晚睡得少（后端 plan.next_session 的 tired）：一条提示，后端已经每项少一组、重量不加
export const tired = d => {
  if (!d.tired) return [];
  const p = el('p', d.tired.reason, { className: 'gy-tired', role: 'note' });
  p.onclick = () => p.classList.add('open'); // 手机训练页上先只显示一行
  return [p];
};
// 演示区：一张动作线稿（Open-Exercise-Art，CC BY-SA）+ 下面一个「看视频」，点了才播（11-26 用户：一开始别出视频；11-30：不循环）
export function demo(x, playing, onPlay) {
  const ph = el('div', null, { className: 'photo art' });
  if (x.video && playing) { ph.append(ytFrame(x.video, nameOf(x))); return ph; }
  ph.append(el('img', null, { src: `/img/ex/${x.id}.svg`, alt: nameOf(x), loading: 'lazy' }));
  if (x.video) {
    const play = el('button', null, { type: 'button', className: 'vplay' });
    play.append(icon('play'), el('span', '看视频'));
    // 视频从底部弹层 16:9 全宽放（12-01 审核：在卡里放压成一条，要领也跟着没了）
    play.onclick = () => {
      onPlay?.();
      const v = el('div', null, { className: 'vid-16x9' });
      v.append(ytFrame(x.video, nameOf(x)));
      openModal([shut(), el('h3', nameOf(x)), v]);
    };
    ph.append(play);
  }
  if (x.approx) ph.append(el('span', '示范是相近动作', { className: 'approx', title: x.cues[0] }));
  return ph;
}
// 选一天练的按钮（健身页本周练完、训练页、换一天弹层共用）
export function dayList(days, pick, cur = null, lock = false) {
  const row = el('div', null, { className: 'gy-days' });
  row.append(...days.map(x => {
    const b = el('button', null, { type: 'button', className: 'gy-day' + (x.kind === cur ? ' on' : ''), disabled: lock && x.kind !== cur });
    b.append(el('small', `第 ${x.kind[1]} 天`), el('b', x.name));
    b.onclick = () => pick(x.kind);
    return b;
  }));
  return row;
}

let ac = null;
const wakeAudio = () => { try { ac ||= new AudioContext(); if (ac.state === 'suspended') ac.resume(); } catch { /* 没有声音也不影响 */ } };
function beep() {
  try {
    const a = ac || (ac = new AudioContext()), o = a.createOscillator(), g = a.createGain();
    o.frequency.value = 880;
    g.gain.setValueAtTime(.2, a.currentTime);
    g.gain.exponentialRampToValueAtTime(.001, a.currentTime + .5);
    o.connect(g).connect(a.destination);
    o.start();
    o.stop(a.currentTime + .5);
  } catch (e) { /* 没有声音也不影响 */ }
}

function load() {
  try {
    const s = JSON.parse(localStorage.getItem(KEY));
    return s && s.day === today() ? s : null;
  } catch (e) { return null; }
}
const keep = s => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* 存不了就只在这一页里记 */ } };
// 健身页的列表跟着训练页选的那一天走
export const pickedKind = () => load()?.pick || null;
// 没排也想练：选一天，就今天练（健身页、训练页同一个做法）
// 训练页今天已经记了组：健身页别让人换一天（pickDay 会清掉记了一半的组）
export const started = () => Object.values(load()?.sets || {}).some(v => v.length);
export const pickDay = kind => keep({ day: today(), kind: null, pick: kind, pair: 0, turn: 'a', sets: {} });

export async function render(root, alive) {
  const saved = load();
  const again = () => { if (alive()) { root.replaceChildren(); render(root, alive); } };
  let d;
  try { d = await getJson('/api/gym/next' + (saved?.pick ? '?kind=' + saved.pick : '')); } catch (e) { if (alive()) root.replaceChildren(failNote('今天的训练')); return; }
  if (!alive()) return;
  if (!d.day) {
    const box = el('section', null, { className: 'gy-off-train' }), c = el('div', null, { className: 'solid gy-done' }), t = el('div');
    t.append(el('h2', d.week.done ? '本周练完了' : '这周没有排健身'));
    if (d.week.done) t.append(el('p', `排的 ${d.week.n} 次都练完了`));
    const tt = el('div', null, { className: 'gy-tt' });
    tt.append(...(d.week.n ? [ring(d.week.done, d.week.n, '次训练')] : []), t);
    c.append(tt);
    box.append(c);
    if (d.days?.length) {
      const sec = el('div', null, { className: 'gy-sec' });
      sec.append(el('h2', '还想练？'), el('small', '选一天，就今天练'));
      box.append(sec, dayList(d.days, k => { pickDay(k); again(); }));
    }
    root.append(box);
    return;
  }
  const shown = () => d.pairs.flatMap(p => [p.a, p.b]).filter(Boolean);
  const exs = [...new Map(shown().flatMap(x => [x, ...(x.alts || [])]).map(x => [x.id, x])).values()]; // 连同替代动作（按 id 去重）：换过去做的组也要存
  let s = saved;
  if (!s || s.kind !== d.kind) s = { day: today(), kind: d.kind, pick: saved?.pick || null, pair: 0, turn: 'a', sets: {} };
  s.pair = Math.max(0, Math.min(s.pair, d.pairs.length - 1));
  for (const x of exs) s.sets[x.id] ||= [];
  // 12-01：今天已经存进工作台的组（换了设备、清了缓存、在对话框里记的）本机没有就带出来，接着往后记
  if (d.open && !Object.values(s.sets).some(v => v.length))
    for (const o of d.open.logged) if (s.sets[o.exercise_id]) s.sets[o.exercise_id].push({ set_no: o.set_no, weight: o.weight, reps: o.reps, pain: false });
  // 器械被占时现场换的动作（用户 11-26）：s.swap 记「第几项 + a/b」→ 换成的动作 id，刷新后照样是换过的
  s.swap ||= {};
  s.skip ||= {};  // 这次跳过的动作 id
  s.extra ||= {}; // 动作 id → 比计划多（+）或少（−）几组
  s.straight ||= {}; // 第几项 → true：这项不交替，先做完一个再做另一个（12-01 用户：器械离得远没法交替）
  const orig = {};
  d.pairs.forEach((p, i) => ['a', 'b'].forEach(k => {
    if (!p[k]) return;
    orig[i + k] = p[k];
    const a = p[k].alts?.find(y => y.id === s.swap[i + k]);
    if (a) p[k] = a;
  }));
  // 当前这组的输入：先沿用上一组，没有上一组就用后端建议的重量、目标次数上限
  const draft = {};
  for (const x of exs) {
    const last = s.sets[x.id].at(-1);
    draft[x.id] = { w: last ? last.weight : x.weight ?? '', r: last ? last.reps : x.rep_high ?? '' };
  }

  // 这次要做几组：跳过的、时间不够砍掉的 = 已经做了的那几组（没做就是 0）；否则计划 ± 自己加减的，至少 1 组
  const logged = x => s.sets[x.id].length;
  const cutPairs = () => {
    const out = new Set();
    if (!s.cut) return out;
    let t = WARM;
    d.pairs.forEach((p, i) => { t += p.min; if (i && t > s.cut) out.add(i); }); // 计划里主要动作排在前面：留前面的
    return out;
  };
  const isOff = x => !!s.skip[x.id] || [...cutPairs()].some(i => d.pairs[i].a === x || d.pairs[i].b === x);
  const want = x => (isOff(x) ? logged(x) : Math.max(1, x.sets + (s.extra[x.id] || 0), logged(x)));
  const doneAll = x => logged(x) >= want(x);
  const pairOver = q => [q.a, q.b].filter(Boolean).every(doneAll);
  const firstTurn = q => (doneAll(q.a) && q.b ? 'b' : 'a');
  const nextOpen = i => { // 往后找第一项还没做完的，到底了再从头找
    for (let k = 1; k < d.pairs.length; k++) { const j = (i + k) % d.pairs.length; if (!pairOver(d.pairs[j])) return j; }
    return -1;
  };
  // 跳过、加减组、砍时间之后：当前这项做完了就去下一项，轮到的那张做完了就换另一张
  function settle() {
    const p = d.pairs[s.pair];
    if (pairOver(p)) {
      const j = nextOpen(s.pair);
      if (j >= 0) { s.pair = j; s.turn = firstTurn(d.pairs[j]); }
    } else if (!p[s.turn] || doneAll(p[s.turn])) s.turn = s.turn === 'a' && p.b ? 'b' : 'a';
    keep(s);
    draw();
  }

  const board = el('section', null, { className: 'solid board train fit reveal' });
  const msg = el('p', '', { className: 'note gy-err', role: 'status' });
  root.append(board, msg);
  // 休息不再挡全屏，收成页面顶上一条：休息时还能看卡、调下一组的数字（12-01 审核）
  const rest = el('div', null, { className: 'rest', role: 'status', ariaLabel: '组间休息' });
  root.append(rest); // 放在页面里：切走时跟着页面一起清掉
  let restLeft = 0, restTotal = 0, restEnd = 0;
  every(() => {
    if (restLeft <= 0) return;
    restLeft = Math.ceil((restEnd - Date.now()) / 1000);
    paintRest();
    if (restLeft <= 0) { beep(); rest.classList.remove('on'); }
  }, 1000);

  // 练的时候屏幕别自己黑（手机放在一边看倒计时）；切回来重新要，离开这一页就放掉
  let lock = null;
  const wake = async () => {
    if (lock || document.visibilityState !== 'visible' || !navigator.wakeLock) return;
    try { lock = await navigator.wakeLock.request('screen'); lock.addEventListener('release', () => { lock = null; }); } catch (e) { /* 不支持就算了 */ }
  };
  wake();
  every(wake, 5000);
  onLeave(() => lock?.release());

  function paintRest() {
    rest.querySelector('b').textContent = fmt(Math.max(0, restLeft));
    rest.querySelector('.fg').style.strokeDashoffset = 100 * (1 - restLeft / restTotal);
  }
  function startRest(sec, next) {
    restLeft = restTotal = sec;
    restEnd = Date.now() + sec * 1000;
    wakeAudio();
    const panel = el('div', null, { className: 'solid panel' });
    const clock = el('div', null, { className: 'clock' });
    clock.style.setProperty('--c', 'var(--m-gym)');
    clock.innerHTML = '<svg viewBox="0 0 100 100" aria-hidden="true"><circle class="bg" cx="50" cy="50" r="45"/><circle class="fg" cx="50" cy="50" r="45" pathLength="100" stroke-dasharray="100"/></svg><div class="t"><b></b><small>休息</small></div>';
    const shift = sec => {
      restEnd += sec * 1000;
      restLeft = Math.ceil((restEnd - Date.now()) / 1000);
      if (restLeft <= 0) { restLeft = 0; rest.classList.remove('on'); return; }
      restTotal = Math.max(restTotal + sec, restLeft);
      paintRest();
    };
    const less = el('button', '−15 秒', { type: 'button', className: 'chipbtn' }), plus = el('button', '+15 秒', { type: 'button', className: 'chipbtn' });
    const skip = el('button', '跳过休息', { type: 'button', className: 'chipbtn' });
    less.onclick = () => shift(-15);
    plus.onclick = () => shift(15);
    skip.onclick = () => { restLeft = 0; rest.classList.remove('on'); };
    const row = el('div', null, { className: 'row' }), nx = el('p', '下一组：', { className: 'nextup' }), info = el('div', null, { className: 'rest-i' });
    row.append(less, plus, skip);
    nx.append(el('b', next));
    info.append(el('div', '组间休息', { className: 'rest-h' }), nx);
    panel.append(clock, info, row);
    rest.replaceChildren(panel);
    rest.classList.add('on');
    paintRest();
  }

  function finish(p, k) {
    const x = p[k], v = draft[x.id];
    const w = Number(v.w), r = Number(v.r);
    // 报错贴在这张卡的 kg 框下面，改了数字就消（以前在页面最底下，填了还在）
    if (v.w === '' || !Number.isFinite(w) || w < 0) { err = { id: x.id, t: '先填重量（自重动作填 0）' }; return draw(); }
    if (v.r === '') { err = { id: x.id, t: '先填做了几次' }; return draw(); } // 空着以前会记成 0 次
    if (!Number.isInteger(r) || r < 0 || r > 100) { err = { id: x.id, t: '次数要在 0–100 之间' }; return draw(); }
    err = null;
    msg.textContent = '';
    s.sets[x.id].push({ set_no: logged(x) + 1, weight: w, reps: r, pain: false });
    const o = k === 'a' ? 'b' : 'a', other = p[o], i = d.pairs.indexOf(p);
    if (s.turn !== k) s.straight[i] = !s.straight[i]; // 没照提示做：交替时接着做同一个 → 分开做；分开做时点另一张 → 回到交替
    s.start ||= Date.now(); // 第一组的时间：结束时算用了多久
    if (pairOver(p)) {
      const j = nextOpen(s.pair);
      if (j >= 0) {
        s.pair = j;
        s.turn = firstTurn(d.pairs[j]);
        startRest(REST_ROUND, nameOf(d.pairs[j][s.turn]));
      }
    } else if (s.straight[i]) { // 分开做：这个做完再换另一个，每组都休整段
      s.turn = doneAll(x) ? o : k;
      startRest(REST_ROUND, nameOf(p[s.turn]));
    } else {
      s.turn = other && !doneAll(other) ? o : k;
      if (s.turn === 'b') startRest(REST_AB, nameOf(other));
      else startRest(REST_ROUND, nameOf(p[s.turn]));
    }
    keep(s);
    draw();
    store_(false).catch(() => { /* 只是顺手存一份；结束训练时会整份再存 */ });
  }

  function stepper(x, f, unit, step) {
    const v = draft[x.id], box = el('div', null, { className: 'stp' });
    const minus = el('button', '−', { type: 'button', ariaLabel: '减' + unit }), plus = el('button', '+', { type: 'button', ariaLabel: '加' + unit });
    const inp = el('input', null, { type: 'number', inputMode: 'decimal', value: v[f], min: '0', step: String(step), placeholder: '—', ariaLabel: nameOf(x) + ' ' + unit });
    const clear = () => { if (err?.id === x.id) { err = null; box.closest('.exb')?.querySelector('.ex-err')?.remove(); } };
    inp.oninput = () => { v[f] = inp.value === '' ? '' : Number(inp.value); clear(); };
    const bump = dir => { v[f] = Math.max(0, +((Number(v[f]) || 0) + dir * step).toFixed(1)); inp.value = v[f]; clear(); };
    const hold = (b, dir) => { // 点一下加一格；按住 0.4 秒后连加（第一次做的动作从空到 25 kg 不用点 10 下）
      let t0 = null, t1 = null, held = false;
      const stop = () => { clearTimeout(t0); clearInterval(t1); };
      b.onpointerdown = () => { held = false; t0 = setTimeout(() => { held = true; t1 = setInterval(() => bump(dir), 90); }, 400); };
      b.onpointerup = b.onpointerleave = b.onpointercancel = stop;
      b.onclick = () => { if (!held) bump(dir); held = false; };
    };
    hold(minus, -1);
    hold(plus, 1);
    const mid = el('label', null, { className: 'v' });
    mid.append(inp, el('small', unit));
    box.append(minus, mid, plus);
    return box;
  }

  function card(p, k) {
    const x = p[k];
    if (!x) return el('div');
    const active = s.turn === k && !doneAll(x), n = logged(x);
    const c = el('article', null, { className: 'ex' + (active ? ' active' : doneAll(x) ? ' over' : ' wait') + ((peek || s.turn) === k ? ' show' : '') });
    const body = el('div', null, { className: 'exb' }), h = el('h3', nameOf(x)), hs = el('small');
    body.dataset.scrollOk = ''; // 要领展开、或矮手机上放不下时，在卡里自己滚；主按钮贴在底部（style.css）
    hs.append(subName(x, '', ' · '), el('span', muscleName(x.primary)));
    h.append(hs);
    // 「⋯」放在名字旁边，一眼能看到（11-28 用户：换动作的入口藏太深找不到）
    const more = el('button', null, { type: 'button', className: 'adj-open', ariaLabel: '调整这个动作' });
    more.append(icon('more'));
    more.onclick = () => adjust(k, x);
    const hrow = el('div', null, { className: 'exh' });
    hrow.append(h, more);
    // 目标一行 + 组点：做完的实心，正在做的带一圈
    const goal = el('div', null, { className: 'goal' }), gt = el('span'), spec = el('b', `${want(x)} × `);
    spec.append(x.target ? el('span', x.target) : `${x.rep_low}–${x.rep_high}`);
    gt.append(spec, ' · ', el('span', isOff(x) && !n ? '这次跳过' : doneAll(x) ? '做完了' : `第 ${n + 1} / ${want(x)} 组`));
    const dots = el('span', null, { className: 'dots', ariaHidden: 'true' });
    for (let i = 0; i < want(x); i++) dots.append(el('i', null, { className: i < n ? 'ok' : i === n && active ? 'on' : '' }));
    goal.append(gt, dots);
    body.append(hrow, goal);
    // 上次每组做了多少、动作备注（递减组之类）直接写在卡上；「第一次」做完一组就不再提示
    const o = orig[d.pairs.indexOf(p) + k];
    const info = [x.weight == null && !n && '第一次：先试出重量', x.last?.length && '上次做了 ' + x.last.map(([w, r]) => `${num(w)}×${r}`).join(' '),
      o && o !== x && '原计划：' + nameOf(o), x.note].filter(Boolean);
    if (info.length) {
      const pi = el('p', null, { className: 'ex-info' });
      info.forEach((t, i) => pi.append(...(i ? [' · '] : []), el('span', t)));
      body.append(pi);
    }
    if (!doneAll(x)) {
      const steps = el('div', null, { className: 'steppers' });
      steps.append(stepper(x, 'w', x.equipment === 'dumbbell' ? '公斤/只' : '公斤', x.step_kg || 2), stepper(x, 'r', '次', 1));
      body.append(steps);
      if (err?.id === x.id) body.append(el('p', err.t, { className: 'ex-err', role: 'alert' }));
    }
    // 两张都能记（12-01 用户：没法交替时要能接着做同一个）；轮到的那张只是建议
    const go = el('button', doneAll(x) ? '这个动作做完了' : '完成这一组', { type: 'button', className: 'go-set', disabled: doneAll(x) });
    go.onclick = () => finish(p, k);
    body.append(go);
    if (n) { // 记下的几组：点错了能撤回最后一组
      const got = el('div', null, { className: 'got' });
      got.append(...s.sets[x.id].map(v => el('span', `${num(v.weight)}×${v.reps}`, { className: 'got-s' })));
      const undo = el('button', '撤销上一组', { type: 'button', className: 'chipbtn' });
      undo.onclick = () => {
        const v = s.sets[x.id].pop();
        draft[x.id] = { w: v.weight, r: v.reps };
        s.pair = d.pairs.indexOf(p);
        s.turn = k;
        keep(s);
        draw();
      };
      got.append(undo);
      body.append(got);
    }
    // 要领、备注、练到哪：组间不用每次看，收进「要领」
    const cues = x.cues.filter(t => !t.startsWith('近似动作'));
    const mus = size => {
      const m = el('div', null, { className: 'gy-mw' }), mt = el('p');
      mt.append(el('span', '主练', { className: 'tag t1' }), muscleName(x.primary));
      if (x.secondary.length) mt.append(el('span', '辅助', { className: 'tag t2' }), x.secondary.map(muscleName).join('、'));
      // 和健身页「身体」卡同一套解剖人形（12-01 审核：以前是方块小人，两套画风）：主练深色、辅助浅色
      const per = { ...Object.fromEntries(x.secondary.map(y => [y, 1.2])), [x.primary]: 3.5 }, figs = el('div', null, { className: 'tip-figs' });
      figs.style.setProperty('--h', size + 'px');
      figs.append(figure('front', per), figure('back', per));
      m.append(figs, mt);
      return m;
    };
    // 要领点了从底部弹出来（12-01 用户：以前在卡里往下展开，手机上展开的在卡底下看不见，要拖）
    const tips = el('button', null, { type: 'button', className: 'tips' });
    tips.append(icon('tip'), el('span', `要领 · ${cues.length}`), icon('go'));
    tips.onclick = () => {
      const ol = el('ol', null, { className: 'cues tip-cues' });
      ol.append(...cues.map(t => el('li', t)));
      const h = el('h3', nameOf(x)), hs = el('small', '要领');
      h.append(hs);
      openModal([shut(), h, ol, ...(x.note ? [el('p', x.note, { className: 'note tip-note' })] : []), mus(96)]);
    };
    // 电脑上右栏地方够：练到哪（身体图放大）直接摆在卡里，不留一大片空白
    if (matchMedia('(min-width:821px)').matches) body.append(mus(120));
    // 要领放在动作图左下角，和「看视频」一左一右：手机上卡片底下常被挤出屏幕，图总在最上面看得见
    const ph = demo(x);
    ph.append(tips);
    c.append(ph, body);
    return c;
  }

  // ⋯ 调整：手机上从底部弹出，四个大块（拇指好点），下面一行器械被占，再下面弱化的「店里没有」
  function adjust(k, x) {
    const i = d.pairs.findIndex(q => q.a === x || q.b === x), o = orig[i + k];
    const big = (ic, t, sub, fn, on = true) => {
      const b = el('button', null, { type: 'button', className: 'adj-b', disabled: !on });
      b.append(icon(ic), el('b', t), el('small', sub));
      b.onclick = fn;
      return b;
    };
    const grid = el('div', null, { className: 'adj-grid' });
    const alts = swapOpts(i, k, x);
    grid.append(
      big('swap', '换一个动作', alts.length ? `同部位还有 ${alts.length} 个` : '没有同部位的替代', () => swapSheet(i, k, x), alts.length > 0),
      s.skip[x.id] ? big('skip', '不跳过了', '放回今天的计划', () => { delete s.skip[x.id]; closeModal(); settle(); })
        : big('skip', '这次跳过', logged(x) ? `已做的 ${logged(x)} 组照样记` : '计划不变，只是这次不做', () => { s.skip[x.id] = true; closeModal(); settle(); }),
      big('plus', '加一组', `现在 ${want(x)} 组`, () => { s.extra[x.id] = (s.extra[x.id] || 0) + 1; closeModal(); settle(); }, !isOff(x)),
      big('minus', '少一组', '至少 1 组', () => { s.extra[x.id] = (s.extra[x.id] || 0) - 1; closeModal(); settle(); }, !isOff(x) && want(x) > Math.max(1, logged(x))),
    );
    const row = (ic, t, cls = '') => {
      const b = el('button', null, { type: 'button', className: 'adj-row' + cls }), lab = el('span', t);
      b.append(icon(ic), lab);
      return [b, lab];
    };
    const more = el('div', null, { className: 'adj-more' });
    const later = d.pairs.findIndex((q, j) => j !== i && !pairOver(q));
    if (later >= 0 && !pairOver(d.pairs[i])) {
      const [b] = row('busy', `器械被占：先做第 ${later + 1} 项，空了再回来`);
      b.onclick = () => { closeModal(); jump(d.pairs[later], later); };
      more.append(b);
    }
    // 店里根本没有：以后的计划都不排它（点两下，免得手滑）
    const [none, lab] = row('ban', `店里没有「${nameOf(o)}」，以后别排`, ' weak');
    none.onclick = async () => {
      if (!none.dataset.sure) { none.dataset.sure = '1'; none.classList.add('sure'); lab.textContent = '确定？再点一次'; return; }
      none.disabled = true;
      try { const r = await postJson('/api/gym/unavailable', { exercise_id: o.id }); if (!r.ok) throw new Error(); }
      catch (e) { none.disabled = false; lab.textContent = '没记上，再点一次'; return; }
      lab.textContent = '记下了：下次起换成别的动作';
    };
    more.append(none);
    const h = el('h3', nameOf(x)), hs = el('small');
    hs.append(subName(x, '', ' · '), el('span', doneAll(x) ? '做完了' : `第 ${logged(x) + 1} / ${want(x)} 组`));
    h.append(hs);
    openModal([shut(), h, grid, more]);
  }

  // 能换成的：原计划的动作（已经换过的话）+ 同部位别的动作，今天别处要练的不算
  function swapOpts(i, k, x) {
    const o = orig[i + k], used = new Set(shown().map(y => y.id));
    return [...(x !== o ? [o] : []), ...(o.alts || []).filter(a => !used.has(a.id))];
  }

  // 按器材分组（找不到哪个器材就看别的组）；练过的后端已排在前面，写建议重量，没练过的在上面说一次「先轻一点」
  function swapSheet(i, k, x) {
    const o = orig[i + k], groups = new Map(), opts = swapOpts(i, k, x);
    for (const a of opts) {
      const g = a === o ? '原计划' : EQUIP[a.equipment] || a.equipment;
      if (!groups.has(g)) groups.set(g, []);
      groups.get(g).push(a);
    }
    const list = el('div', null, { className: 'adj-swap' });
    for (const [g, xs] of groups) {
      list.append(el('h4', g));
      for (const a of xs) {
        const b = el('button', null, { type: 'button', className: 'adj-opt' }), t = el('span', null, { className: 'adj-t' }), sm = el('small');
        const hint = a === o ? '换回原来的' : a.weight > 0 ? (a.equipment === 'bodyweight' ? `负重 ${a.weight} kg` : `建议 ${a.weight} kg`) : a.weight === 0 ? '自重' : '';
        sm.append(...(hint ? [el('span', hint)] : []), subName(a, hint ? ' · ' : ''));
        t.append(el('b', nameOf(a)), sm);
        b.append(el('img', null, { src: `/img/ex/${a.id}.svg`, alt: '', loading: 'lazy' }), t);
        b.onclick = () => {
          if (a === o) delete s.swap[i + k]; else s.swap[i + k] = a.id;
          d.pairs[i][k] = a;
          closeModal();
          settle();
        };
        list.append(b);
      }
    }
    const back = el('button', '← 调整', { type: 'button', className: 'chipbtn adj-back' });
    back.onclick = () => adjust(k, x);
    const fresh = opts.some(a => a !== o && a.weight == null);
    openModal([shut(), back, el('h3', `把「${nameOf(x)}」换成…`), el('p', '只改这一次，计划本身不变；记录里会写「计划 → 实际」', { className: 'note' }),
      ...(fresh ? [el('p', '没练过：先用轻一点的重量试', { className: 'note' })] : []), list]);
  }
  const jump = (q, i) => { s.pair = i; s.turn = firstTurn(q); keep(s); draw(); };

  // 换一天练：已经记了组就不让换（换了那几组对不上这一天），先保存
  function daySheet() {
    const started = Object.values(s.sets).some(v => v.length);
    const row = dayList(d.days || [], kind => { closeModal(); if (kind === d.kind) return; s.pick = kind; keep(s); again(); }, d.kind, started);
    openModal([shut(), el('h3', '今天练哪一天'), el('p', started ? '已经记了组：先保存这次，再换别的一天' : '只改今天；下次接着从你练的这天往后轮', { className: 'note' }), row]);
  }

  // 时间不够：只留前面的主要动作（计划里大动作排在前面），按估的时间砍后面的项；和「不限时间」一样多的那几档不列
  function timeSheet() {
    const row = el('div', null, { className: 'gy-days' });
    for (const m of [20, 30, 45, 0]) {
      let n = d.pairs.length;
      if (m) { let t = WARM; n = d.pairs.filter((p, i) => (t += p.min) <= m || !i).length; }
      if (m && n === d.pairs.length && s.cut !== m) continue;
      const b = el('button', null, { type: 'button', className: 'gy-day' + ((s.cut || 0) === m ? ' on' : '') });
      b.append(el('b', m ? `${m} 分钟` : '不限时间'), el('small', `做 ${n} / ${d.pairs.length} 项`));
      b.onclick = () => { s.cut = m || null; closeModal(); settle(); };
      row.append(b);
    }
    openModal([shut(), el('h3', '今天有多少时间'), el('p', `全部做完约 ${d.minutes} 分钟（含热身 ${WARM} 分钟）`, { className: 'note' }), row]);
  }

  // 存进工作台：end = 这次练完了（轮换往下走、训练环打勾）；不带 end 只是存组，今天这次还开着（用户 12-01）
  function store_(end) {
    const sets = exs.flatMap(x => s.sets[x.id].map(v => ({ exercise_id: x.id, ...v })));
    const swaps = Object.entries(s.swap).filter(([key, id]) => orig[key] && s.sets[id]?.length).map(([key, id]) => ({ planned: orig[key].id, actual: id }));
    const skipped = end ? shown().filter(x => isOff(x) && !logged(x)).map(x => x.id) : [];
    return postJson('/api/gym/log', { day: s.day, kind: d.kind, deload: d.deload, sets, swaps, skipped, finish: end });
  }

  async function save() {
    if (!Object.values(s.sets).some(v => v.length)) return (msg.textContent = '还没有记任何一组');
    const btn = board.querySelector('.save');
    // 没做完先问一句，免得误触就结束
    const left = shown().reduce((a, x) => a + Math.max(0, want(x) - logged(x)), 0);
    if (left && !btn.dataset.sure) { btn.dataset.sure = '1'; btn.textContent = `还剩 ${left} 组，确定结束？`; return; }
    btn.disabled = true;
    btn.textContent = '正在保存…';
    let ok = false, why = '没保存成功，请稍后再试';
    try {
      const r = await store_(true);
      ok = r.ok;
      if (!ok) { const m = (await r.json().catch(() => ({}))).detail; if (typeof m === 'string') why = m; }
    } catch (e) {
      if (e.name === 'TimeoutError') why = '保存没有回音，可能已经存上了。先去「健身记录」看看，再决定要不要重存';
    }
    if (!ok) { btn.disabled = false; btn.textContent = '结束训练'; msg.textContent = why; return; }
    try { localStorage.removeItem(KEY); } catch (e) { /* 没存过 */ }
    summary();
  }

  // 练完一屏（12-01 审核：以前点了就静默跳回健身页）：组数、用时、总重量、比上次重了的动作、练到的部位；能撤销结束
  function summary() {
    rest.classList.remove('on');
    const did = exs.filter(x => logged(x));
    const n = did.reduce((a, x) => a + logged(x), 0);
    const kg = did.reduce((a, x) => a + s.sets[x.id].reduce((b, v) => b + v.weight * v.reps, 0), 0);
    const min = s.start ? Math.max(1, Math.round((Date.now() - s.start) / 60000)) : null;
    const up = did.map(x => {
      const now = Math.max(...s.sets[x.id].map(v => v.weight)), was = x.last?.length ? Math.max(...x.last.map(([w]) => w)) : null;
      return was != null && now > was ? [x, was, now] : null;
    }).filter(Boolean);
    const box = el('div', null, { className: 'done-sum' }), stats = el('div', null, { className: 'sum-stats' });
    const stat = (v, u) => { const b = el('div'); b.append(el('b', v), el('small', u)); return b; };
    stats.append(stat(String(n), '组'), ...(min ? [stat(String(min), '分钟')] : []), stat(num(Math.round(kg)), '公斤总量'));
    box.append(el('h2', '练完了'), el('p', d.title, { className: 'sum-t' }), stats);
    if (up.length) {
      const ul = el('ul', null, { className: 'sum-up' });
      ul.append(...up.map(([x, a, b]) => { const li = el('li'); li.append(el('span', nameOf(x)), el('b', `${num(a)} → ${num(b)} kg`)); return li; }));
      box.append(el('h3', '比上次重了'), ul);
    }
    const hit = el('div', null, { className: 'sum-hit' }); // 部位一个一个做成胶囊，翻译才能逐个认出来
    hit.append(el('span', '今天练到：'), ...[...new Set(did.map(x => muscleName(x.primary)))].map(m => el('span', m, { className: 'sum-m' })));
    box.append(hit);
    const back = el('button', '回到健身页', { type: 'button', className: 'go-set' }), undo = el('button', '撤销结束', { type: 'button', className: 'btn' });
    back.onclick = () => { location.hash = '#/gym'; };
    undo.onclick = async () => {
      undo.disabled = true;
      try { const r = await postJson('/api/gym/finish', { day: s.day, done: false }); if (!r.ok) throw new Error(); }
      catch (e) { undo.disabled = false; undo.textContent = '没撤销成，再点一次'; return; }
      keep(s);
      again();
    };
    const row = el('div', null, { className: 'sum-row' });
    row.append(undo, back);
    box.append(row);
    board.replaceChildren(box);
    back.focus();
  }

  let viewAt = '', peek = '', err = null; // 手机上翻过去看的那张（轮到下一组就回到默认）、哪张卡的输入有错
  function draw() {
    const p = d.pairs[s.pair];
    if (viewAt !== s.pair + s.turn) { peek = ''; viewAt = s.pair + s.turn; }
    const cut = cutPairs(), got = x => Math.min(want(x), logged(x));
    // 顶上：今天练哪天、两个胶囊（时间不够 / 换一天）、右边组数环
    const top = el('div', null, { className: 'train-top' }), h = el('h2', d.title);
    if (d.deload) h.append(el('span', '减量周', { className: 'chip', style: '--c:var(--k-flex)' }));
    const tools = el('div', null, { className: 'train-tools' });
    const timeB = el('button', null, { type: 'button', className: 'tpill' + (s.cut ? ' on' : '') }), dayB = el('button', null, { type: 'button', className: 'tpill' });
    timeB.append(icon('time'), el('span', s.cut ? `${s.cut} 分钟内` : '时间不够'));
    dayB.append(icon('day'), el('span', '换一天练'));
    timeB.onclick = timeSheet;
    dayB.onclick = daySheet;
    tools.append(timeB, dayB);
    // 组数和健身页「已记 N 组」同一个口径：记了几组就是几组（换过的动作、多做的组都算）
    top.append(h, tools, ring(exs.reduce((a, x) => a + logged(x), 0), shown().reduce((a, x) => a + want(x), 0), '组做完'));
    // 进度条：每项一段，带短名字；做完 / 正在做 / 被砍（斜纹虚线，不能看着像做完）
    const strip = el('div', null, { className: 'strip', ariaLabel: '动作进度' });
    strip.style.setProperty('--n', d.pairs.length);
    d.pairs.forEach((q, i) => {
      const xs = [q.a, q.b].filter(Boolean), off = xs.every(x => isOff(x) && !logged(x));
      const done = xs.reduce((a, x) => a + got(x), 0), all = xs.reduce((a, x) => a + want(x), 0);
      const nm = xs.map(nameOf).join(' + '); // 11-30：动作名（以前是「胸 胸 胸」认不出哪项是哪项）
      const b = el('button', null, { type: 'button', className: 'seg' + (off ? ' cut' : i === s.pair ? ' cur' : pairOver(q) ? ' done' : ''), ariaLabel: `${i + 1} ${nm}`, title: nm }); // 和看得见的字一致（无障碍：label 要包含可见文字）
      if (i === s.pair) b.setAttribute('aria-current', 'step');
      const bar = el('i');
      if (!off && done) { const f = el('b'); f.style.width = done / all * 100 + '%'; bar.append(f); }
      const lab = el('span', null, { className: 'nm' });
      lab.append(el('em', String(i + 1)), ' ', el('span', nm)); // 手机上格子窄，只露编号和小图（CSS）
      lab.dataset.noI18n = '';
      // 格子里放动作小线稿（12-01 审核：以前只有 1–5，认不出哪格是哪项）；两张图就是超级组
      const th = el('span', null, { className: 'thumbs', ariaHidden: 'true' });
      th.append(...xs.map(x => el('img', null, { src: `/img/ex/${x.id}.svg`, alt: '', loading: 'lazy' })));
      b.append(lab, th, bar);
      b.onclick = () => jump(q, i);
      strip.append(b);
    });
    const pair = el('div', null, { className: 'pair' + (p.b ? '' : ' solo') });
    pair.append(card(p, 'a'), card(p, 'b'));
    const kids = [top, ...tired(d), strip];
    // 手机一屏只放一张卡（11-28 用户：一屏看完）：上面 A/B 切换看另一张，默认是轮到的那张
    if (p.b) {
      const ab = el('div', null, { className: 'pair-ab', role: 'group', ariaLabel: '看 A 还是 B' });
      for (const k of ['a', 'b']) {
        const b = el('button', null, { type: 'button', ariaPressed: String((peek || s.turn) === k) });
        b.append(el('em', k.toUpperCase()), el('span', nameOf(p[k]), { className: 'nm' }));
        b.onclick = () => { peek = k; draw(); };
        ab.append(b);
      }
      kids.push(ab);
    }
    const foot = el('div', null, { className: 'train-foot' });
    // 健身计划规则 4：组间休 90 秒；交替做的两项之间不休息
    const sep = s.straight[s.pair];
    foot.append(el('p', !p.b ? `组间休息 ${REST_ROUND} 秒` : sep ? `一个一个做，组间休息 ${REST_ROUND} 秒 · 点另一张卡就回到交替` : `A→B 交替，一轮休息 ${REST_ROUND} 秒 · 也可以先做完一个`, { className: 'train-hint' }));
    const all = shown().every(doneAll);
    if (all || Object.values(s.sets).some(v => v.length)) {
      // 每组记下时已经顺手存进工作台；这个按钮只管「这次练完了」。没全做完也能结束，下次照样轮下一天
      const sv = el('button', all ? '全部做完 · 结束训练' : '提前结束训练', { type: 'button', className: (all ? 'go-set' : 'btn') + ' save' });
      sv.onclick = save;
      foot.append(sv);
    }
    board.replaceChildren(...kids, pair, foot);
  }
  if (pairOver(d.pairs[s.pair])) { const j = nextOpen(s.pair); if (j >= 0) { s.pair = j; s.turn = firstTurn(d.pairs[j]); } } // 带出来的组已做完这一项
  draw();
}
