import { el, getJson, postJson, fmtNum } from '../ui.js';

// #/french 法语每日练习。结构是用户 12-01 在三版里挑的「一周小路」（.impeccable/surfaces/web-pages-french-js.md）：
// 上面深蓝的一周进度带（今天这颗分两半：左半开口卡片、右半今日一说），中间两步各一张大卡，底下三个真数。
// 点「开始」或话筒，那张卡就地展开成练习台（不弹窗，view transition 过渡）；做完回到总览，今天那颗对应的半边亮起来。
// 声音都在本机：法语答案用电脑自带的法语语音读，自己的录音只在这一页留着；今日一说用浏览器听写，文字交给工作台的 AI 老师。
const P = {
  play: 'M8 5.5v13l10.5-6.5z',
  mic: 'M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M9 21h6',
  spk: 'M4 10v4h3.5L12 18V6L7.5 10zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11',
  rec: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
  stop: 'M7 7h10v10H7z',
  swap: 'M4 8h13l-3.5-3.5M20 16H7l3.5 3.5',
  back: 'M15 5l-7 7 7 7',
  ok: 'M5 12.5l4.5 4.5L19 7.5',
  ear: 'M6 10a6 6 0 1 1 12 0c0 3-2.5 4-3.5 5.5S13 20 10.5 20M9.5 10a2.5 2.5 0 0 1 5 0',
};
const ic = (name, cls = 'fx-i') => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', cls); s.setAttribute('aria-hidden', 'true'); s.innerHTML = `<path d="${P[name]}"/>`; return s; };
const fr = (tag, text, cls = '') => { const n = el(tag, text, { className: cls }); n.lang = 'fr'; n.dataset.noI18n = ''; return n; };
// 内容里的中文（卡片题目、AI 的解释）不交给界面翻译：题目一翻成法语，答案就露了
const zh = (tag, text, cls = '') => { const n = el(tag, text, { className: cls }); n.lang = 'zh'; n.dataset.noI18n = ''; return n; };
const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const morph = f => (document.startViewTransition && !calm() ? document.startViewTransition(f).finished.catch(() => {}) : Promise.resolve(f()));
const WD = ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'];
const iso = (D = new Date()) => `${D.getFullYear()}-${String(D.getMonth() + 1).padStart(2, '0')}-${String(D.getDate()).padStart(2, '0')}`;
const ask = async (url, body) => { const r = await postJson(url, body); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '没记上'); return r.json(); };

// 数字从 0 滚到目标值（只在第一次画页面时）
function count(node, to, fmt = v => String(Math.round(v))) {
  if (calm() || !to) { node.textContent = fmt(to); return; }
  const t0 = performance.now(), T = 700;
  const step = t => { const k = Math.min(1, (t - t0) / T), e = 1 - Math.pow(1 - k, 3); node.textContent = fmt(to * e); if (k < 1 && node.isConnected) requestAnimationFrame(step); };
  requestAnimationFrame(step);
}

// ---- 本机声音：法语朗读、录自己、话筒音量 ----
const voice = () => (window.speechSynthesis?.getVoices() || []).find(v => /^fr/i.test(v.lang));
window.speechSynthesis?.getVoices(); // Chrome 第一次取是空的，先叫醒
function say(text, btn) {
  const s = window.speechSynthesis;
  if (!s) return;
  s.cancel();
  const u = new SpeechSynthesisUtterance(text.replace(/[«»]/g, ''));
  u.lang = 'fr-FR'; u.rate = .95;
  const v = voice(); if (v) u.voice = v;
  if (btn) { btn.classList.add('on'); u.onend = u.onerror = () => btn.classList.remove('on'); }
  s.speak(u);
}
// 话筒：拿到流、把音量写进 --lvl（话筒周围的圈跟着声音动），stop() 关掉
async function openMic(node) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext(), an = ctx.createAnalyser(), buf = new Uint8Array(256);
  an.fftSize = 512; ctx.createMediaStreamSource(stream).connect(an);
  let live = true;
  const tick = () => { if (!live) return; an.getByteTimeDomainData(buf); let s = 0; for (const b of buf) s += (b - 128) ** 2; node?.style.setProperty('--lvl', Math.min(1, Math.sqrt(s / buf.length) / 40).toFixed(3)); requestAnimationFrame(tick); };
  tick();
  return { stream, stop() { live = false; node?.style.setProperty('--lvl', 0); stream.getTracks().forEach(t => t.stop()); ctx.close(); } };
}

export async function render(root, alive) {
  if (!document.querySelector('link[href="/french.css"]')) document.head.append(el('link', null, { rel: 'stylesheet', href: '/french.css' }));
  const page = el('div', null, { className: 'fx fit' });
  root.append(page);
  let d;
  try { d = await getJson('/api/french/today'); } catch { if (alive()) page.replaceChildren(el('p', '读不到法语卡片，稍后会自动再试', { className: 'note' })); return; }
  if (!alive()) return;
  const band = el('section', null, { className: 'fx-band', ariaLabel: '本周进度' }), main = el('div', null, { className: 'fx-main' });
  page.append(band, main);
  const state = { first: true };
  const refresh = async () => { try { d = await getJson('/api/french/today'); } catch { /* 留着旧的 */ } };
  const home = async () => {
    await refresh();
    if (!page.isConnected) return;
    await morph(() => { page.classList.remove('staged'); paintBand(band, d); main.replaceChildren(...overview(d, go, state)); });
  };
  const go = which => morph(() => {
    page.classList.add('staged');
    const sync = () => refresh().then(() => paintBand(band, d));
    main.replaceChildren(which === 'cards' ? cardsStage(d, home, sync, () => go('speak')) : speakStage(d, home, sync));
  });
  paintBand(band, d);
  main.append(...overview(d, go, state));
  state.first = false;
}

// ---- 一周进度带 ----
function paintBand(band, d) {
  const today = iso(), n = d.week.filter(x => x.done).length;
  const cardsDone = !d.cards.length && d.done > 0, spoke = d.spoke > 0;
  const wk = el('div', null, { className: 'fx-wk' });
  const big = el('div', null, { className: 'fx-wkn' });
  big.append(el('b', String(n)), el('span', ' / 5 天'));
  wk.append(el('small', '本周'), big, el('p', '7 天里练 5 天就满，漏一天不清零'));
  const path = el('ol', null, { className: 'fx-path', ariaLabel: `本周练了 ${n} 天，目标 5 天` });
  path.dataset.noI18n = '';
  path.append(...d.week.map((x, i) => {
    const now = x.date === today, past = x.date < today;
    const li = el('li', null, { className: [x.done ? 'on' : '', now ? 'now' : '', past ? 'past' : ''].join(' ').trim() });
    const dot = el('span', null, { className: 'fx-node' });
    if (now) {
      dot.innerHTML = '<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="17" class="bg"/><path class="h l" pathLength="1" d="M22 7.1A17 17 0 0 0 22 40.9"/><path class="h r" pathLength="1" d="M26 7.1A17 17 0 0 1 26 40.9"/></svg>';
      // 刚做完的那半边画着亮起来（第一次画页面时直接亮，不放动画）
      const was = band.dataset.half;
      [[dot.querySelector('.l'), cardsDone, 0], [dot.querySelector('.r'), spoke, 1]].forEach(([arc, on, k]) => {
        if (!on) return;
        if (!was || was[k] === '1') arc.classList.add('on');
        else requestAnimationFrame(() => requestAnimationFrame(() => arc.classList.add('on')));
      });
      band.dataset.half = `${+cardsDone}${+spoke}`;
      dot.append(el('b', `${+cardsDone + +spoke}/2`));
    } else if (x.done) dot.append(ic('ok'));
    li.append(dot, el('small', `${WD[i]} ${+x.date.slice(8)}${now ? ' · auj.' : ''}`));
    li.title = now ? `今天：开口卡片${cardsDone ? '做完了' : '还没做完'}，今日一说${spoke ? '说过了' : '还没说'}` : x.done ? '练过了' : past ? '这天没练' : '';
    return li;
  }));
  const why = el('div', null, { className: 'fx-why' });
  why.append(el('b', n >= 5 ? '这周满了，多练的都是赚的' : '练满 5 天，这几颗会连成一条'), el('p', '今天这颗分两半：左半是开口卡片，右半是今日一说'));
  band.replaceChildren(wk, path, why);
}

// ---- 总览：两步 + 三个数（手机上三张左右滑） ----
function overview(d, go, state) {
  const s1 = stepCards(d, () => go('cards')), s2 = stepSpeak(d, () => go('speak')), st = stats(d, state.first);
  const rail = el('div', null, { className: 'fx-rail' });
  rail.append(s1, s2, st);
  const tabs = el('div', null, { className: 'fx-tabs', role: 'tablist', ariaLabel: '法语页的三张卡' });
  const items = [[s1, '开口卡片'], [s2, '今日一说'], [st, '进步']];
  const bs = items.map(([card, t], i) => {
    const b = el('button', t, { type: 'button', role: 'tab', className: i ? '' : 'on', ariaSelected: String(!i) });
    b.onclick = () => rail.scrollTo({ left: card.offsetLeft - rail.offsetLeft, behavior: calm() ? 'auto' : 'smooth' });
    return b;
  });
  rail.addEventListener('scroll', () => {
    const k = Math.round(rail.scrollLeft / Math.max(1, s1.offsetWidth));
    bs.forEach((b, i) => { b.classList.toggle('on', i === k); b.ariaSelected = String(i === k); });
  }, { passive: true });
  tabs.append(...bs);
  return [rail, tabs];
}

function head(num, title, sub, meta) {
  const h = el('header', null, { className: 'fx-sh' });
  const t = el('div');
  t.append(el('h2', title), el('p', sub));
  h.append(el('span', num, { className: 'fx-num' }), t, el('span', meta, { className: 'fx-meta' }));
  return h;
}

function stepCards(d, start) {
  const left = d.cards.length, total = left + d.done;
  const box = el('article', null, { className: 'fx-card fx-s1' + (left ? '' : ' done') });
  box.append(head('1', '开口卡片', '看中文说法语，或者把你自己说错的句子说对', left ? `已做 ${d.done} / ${total}` : '今天做完了'));
  const deck = el('div', null, { className: 'fx-deck' });
  const top = el('div', null, { className: 'fx-dk' });
  if (left) {
    const c = d.cards[0], tg = el('div', null, { className: 'fx-dkh' });
    tg.append(el('span', c.kind === 'x' ? '中 → 法 · 说出来' : '把这句改对', { className: 'fx-tag' }), el('span', `1 / ${left}`));
    top.append(tg, c.kind === 'x' ? zh('p', c.front, 'fx-dkq') : fr('p', c.front, 'fx-dkq faux'));
    const k = el('p', null, { className: 'fx-keys' });
    k.append(el('kbd', '空格'), el('span', ' 翻面　'), el('kbd', '1'), el('kbd', '2'), el('kbd', '3'), el('span', ' 又错了 · 差一点 · 会了'));
    top.append(k);
  } else {
    top.classList.add('fin');
    top.append(ic('ok', 'fx-i big'), el('p', d.done ? `今天 ${d.done} 张都练过了` : '今天没有要练的卡', { className: 'fx-dkq' }), el('p', '明天会有到期的和新挑的句子', { className: 'fx-keys' }));
  }
  deck.append(el('i'), el('i'), top);
  const foot = el('footer', null, { className: 'fx-foot' });
  const q = el('p', null, { className: 'fx-q' });
  const nx = d.cards.filter(c => c.kind === 'x').length;
  q.append(el('b', left ? `${left} 张 · 约 ${Math.max(1, d.minutes)} 分钟` : '明天再来'), el('small', left ? `${nx} 句中译法，${left - nx} 句改你自己说错的` : '累了只做卡片也算今天练过'));
  // 做完了按钮也照实说（12-01 审核：灰掉的「开始练」看着像还没做）
  const b = el('button', null, { type: 'button', className: 'fx-go' + (left ? '' : ' fin'), disabled: !left });
  b.append(left ? ic('play', 'fx-i fill') : ic('ok', 'fx-i'), el('span', left ? '开始练' : '做完了'));
  b.onclick = start;
  foot.append(q, b);
  box.append(deck, foot);
  return box;
}

function stepSpeak(d, start) {
  const box = el('article', null, { className: 'fx-card fx-s2' + (d.spoke ? ' done' : '') });
  box.append(head('2', '今日一说', '就在这页说，AI 老师听着', d.spoke ? `今天说了 ${d.spoke} 个词` : '约 7 分钟'));
  box.append(fr('p', `« ${d.scene.fr} »`, 'fx-scene'), zh('p', d.scene.zh, 'fx-scz'));
  box.append(focusRows(d.focus));
  const say = el('div', null, { className: 'fx-say' });
  const mic = el('button', null, { type: 'button', className: 'fx-mic', ariaLabel: '开始今日一说' });
  mic.append(ic('mic'), el('span', d.spoke ? '再说一次' : '开始说'));
  mic.onclick = start;
  const t = el('div');
  t.append(el('b', '说 1 分钟'), el('p', 'AI 只告诉你哪句错，你再说一遍，最后才看改法'));
  say.append(mic, t);
  box.append(say);
  return box;
}

// 本周重点两条：名字 + 你最近一次在这条上说错的句子（开口前先看一眼要留意什么）
function focusRows(focus) {
  const box = el('div', null, { className: 'fx-focus' });
  box.append(el('h3', '本周重点'));
  if (!focus.length) { box.append(el('p', '还没有纠错记录', { className: 'fx-ex' })); return box; }
  const ul = el('ul');
  ul.append(...focus.map(f => {
    const li = el('li', null, { title: `本周错 ${f.week} 次 · 上周 ${f.prev} 次` });
    const n = el('p', null, { className: 'fx-rn' });
    n.append(fr('b', f.fr), zh('i', f.zh));
    const ex = el('p', null, { className: 'fx-ex' });
    ex.append(fr('s', f.example.faux), el('span', ' → '), fr('b', f.example.correct));
    li.append(n, ex);
    return li;
  }));
  box.append(ul);
  return box;
}

function chips(focus) {
  const row = el('p', null, { className: 'fx-chips' });
  row.append(el('span', '本周重点'));
  for (const f of focus) {
    const c = el('span', null, { className: 'fx-chip', title: `本周错 ${f.week} 次 · 上周 ${f.prev} 次\n最近：${f.example.faux} → ${f.example.correct}` });
    c.append(fr('b', f.fr), zh('i', f.zh));
    row.append(c);
  }
  if (!focus.length) row.append(el('span', '还没有纠错记录', { className: 'fx-chip none' }));
  return row;
}

function stats(d, first) {
  const p = d.progress, box = el('section', null, { className: 'fx-stats' + (first ? ' enter' : ''), ariaLabel: '进步' });
  // ① 每 100 词错几个
  const a = el('article', null, { className: 'fx-card fx-st' }), known = p.rate.filter(x => x.taux != null), last = known.at(-1);
  const nums = el('div', null, { className: 'fx-stv' }), v = el('b', '—', { className: 'fx-big' });
  const bars = el('div', null, { className: 'fx-bars', role: 'img', ariaLabel: '最近 6 周每 100 词错几个：' + p.rate.map(x => x.taux == null ? '没数据' : fmtNum(x.taux)).join('、') });
  const mx = Math.max(1, ...known.map(x => x.taux));
  bars.append(...p.rate.map((x, i) => { const b = el('i', null, { className: x.taux == null ? 'no' : i === p.rate.length - 1 ? 'now' : '' }); if (x.taux != null) b.style.setProperty('--h', Math.max(.12, x.taux / mx)); return b; }));
  nums.append(v, bars);
  const prev = known.length > 1 ? known.at(-2) : null, empty = p.rate.length - known.length;
  const note = el('p');
  const bits = [prev && `上一周 ${fmtNum(prev.taux)}`, empty && `${empty} 周没数据（斜纹）`].filter(Boolean);
  bits.forEach((b, k) => note.append(...(k ? [el('span', ' · ')] : []), el('span', b))); // 分开放，界面翻译才认得每一段
  if (!bits.length) note.textContent = '最近 6 周';
  a.append(sh('每 100 词错几个', '越低越好'), nums, note);
  if (last) first ? count(v, last.taux, fmtNum) : (v.textContent = fmtNum(last.taux));
  // ② 第一次就说对
  const b = el('article', null, { className: 'fx-card fx-st' }), ft = p.first_try;
  const bv = el('b', '—', { className: 'fx-big' + (ft.n ? '' : ' nil') });
  const bn = el('div', null, { className: 'fx-stv' }); bn.append(bv);
  if (ft.n) { first ? count(bv, 100 * ft.ok / ft.n, x => Math.round(x) + '%') : (bv.textContent = Math.round(100 * ft.ok / ft.n) + '%'); }
  b.append(sh('第一次就说对', '卡片回来时算'), bn, el('p', ft.n ? `${ft.ok} / ${ft.n} 张 · 最近 30 天` : '卡片过几天回来，才知道第一次说对了几张'));
  // ③ 拿下的规则
  const c = el('article', null, { className: 'fx-card fx-st' });
  const cv = el('b', String(p.acquired), { className: 'fx-big' }), cn = el('div', null, { className: 'fx-stv' });
  const of = el('span', ` / ${p.rules}`, { className: 'fx-of' });
  cn.append(cv, of);
  const seg = el('div', null, { className: 'fx-seg', role: 'img', ariaLabel: `拿下 ${p.acquired} 条，共 ${p.rules} 条` });
  seg.style.gridTemplateColumns = `repeat(${Math.max(1, p.rules)},minmax(0,1fr))`;
  seg.append(...Array.from({ length: p.rules }, (_, i) => el('i', null, { className: i < p.acquired ? 'on' : '' })));
  c.append(sh('拿下的规则', `共 ${p.rules} 条规则`), cn, seg, el('p', d.focus.length ? `本周在练：${d.focus.map(f => f.fr).join(' · ')}` : '复习到 30 天档、两周没再犯才算拿下'));
  if (first && p.acquired) count(cv, p.acquired);
  box.append(a, b, c);
  return box;
}
const sh = (t, s) => { const h = el('h3', null); h.append(el('span', t), el('small', s)); return h; };

// ---- 练习台：开口卡片 ----
// 一张一张来：先出声说（可以录下来）→ 翻面看答案、听标准读音 → 自己点三档。卡片按自评往不同方向飞走。
// 「又错了」的这一轮末尾再来一次。键盘：空格 / 回车翻面，1 2 3 自评，Esc 回法语页。
function cardsStage(d, home, synced, next) {
  const q = d.cards.map(c => ({ ...c })), tally = { again: 0, hard: 0, good: 0 }, recs = new Map();
  let total = q.length, i = 0, open = false, busy = false, mic = null, rec = null;
  const box = el('section', null, { className: 'fx-stage fx-cards', tabIndex: -1, ariaLabel: '开口卡片' });
  const pips = el('ol', null, { className: 'fx-pips', ariaHidden: 'true' });
  pips.append(...q.map(() => el('li')));
  const ctr = el('span', '', { className: 'fx-ctr' });
  const top = el('header', null, { className: 'fx-stop' });
  top.append(backBtn(() => leave()), el('h2', '开口卡片'), pips, ctr);
  const table = el('div', null, { className: 'fx-table' }), ctl = el('footer', null, { className: 'fx-ctl' }), err = el('p', '', { className: 'fx-err', role: 'status' });
  box.append(top, table, ctl, err);

  const stopRec = () => { if (rec && rec.state !== 'inactive') rec.stop(); mic?.stop(); mic = null; };
  async function record(btn) {
    if (rec && rec.state === 'recording') { stopRec(); return; }
    try { mic = await openMic(btn); } catch { err.textContent = '没拿到话筒：在浏览器地址栏左边允许使用麦克风'; return; }
    const c = q[i], parts = [];
    rec = new MediaRecorder(mic.stream);
    rec.ondataavailable = e => parts.push(e.data);
    rec.onstop = () => { const old = recs.get(c.id); if (old) URL.revokeObjectURL(old); recs.set(c.id, URL.createObjectURL(new Blob(parts, { type: rec.mimeType }))); btn.classList.remove('rec'); btn.lastChild.textContent = '重录'; paintTools(); };
    rec.start(); btn.classList.add('rec'); btn.lastChild.textContent = '停';
  }
  const tools = el('div', null, { className: 'fx-tools' });
  function paintTools() {
    const c = q[i]; if (!c) return;
    const r = el('button', null, { type: 'button', className: 'fx-tl' });
    r.append(ic('rec'), el('span', recs.has(c.id) ? '重录' : '录下我说的'));
    r.onclick = () => record(r);
    const row = [r];
    if (recs.has(c.id)) { const m = el('button', null, { type: 'button', className: 'fx-tl' }); m.append(ic('ear'), el('span', '听我的')); m.onclick = () => new Audio(recs.get(c.id)).play(); row.push(m); }
    if (open) { const s = el('button', null, { type: 'button', className: 'fx-tl pri', disabled: !window.speechSynthesis }); s.append(ic('spk'), el('span', '听标准读音')); s.title = voice() ? '' : '这台电脑没装法语语音，会用默认声音读'; s.onclick = () => say(c.back, s); row.push(s); }
    if (!open && c.new && c.kind === 'x' && !c.again) { const w = el('button', null, { type: 'button', className: 'fx-tl ghost' }); w.append(ic('swap'), el('span', '换一句')); w.onclick = () => swap(w); row.push(w); }
    tools.replaceChildren(...row);
  }
  async function swap(btn) {
    btn.disabled = true;
    try { await ask('/api/french/swap', { id: q[i].id }); } catch (e) { btn.disabled = false; err.textContent = e.message; return; }
    q.splice(i, 1); total--; pips.lastChild?.remove(); fly('swap');
  }

  function face(c, back) {
    const f = el('div', null, { className: 'fx-face ' + (back ? 'back' : 'front') });
    const tag = el('div', null, { className: 'fx-dkh' });
    tag.append(el('span', (c.kind === 'x' ? '中 → 法 · 说出来' : '把这句改对') + (c.again ? ' · 再来一次' : c.new ? ' · 新' : ''), { className: 'fx-tag' }), el('span', `${Math.min(i + 1, total)} / ${total}`));
    f.append(tag);
    if (!back) {
      f.append(c.kind === 'x' ? zh('p', c.front, 'fx-q1') : fr('p', c.front, 'fx-q1 faux'));
      f.append(el('p', c.kind === 'x' ? '先出声说一遍，再翻面' : '划线这句是你以前说错的，说出对的', { className: 'fx-hint' }));
      return f;
    }
    f.append(c.kind === 'x' ? zh('p', c.front, 'fx-q2') : fr('p', c.front, 'fx-q2 faux'));
    f.append(fr('p', c.back, 'fx-ans'));
    if (c.kind === 'x' && c.mots?.length) { const m = el('ul', null, { className: 'fx-mots' }); m.append(...c.mots.slice(0, 4).map(w => { const li = el('li'); li.append(zh('span', w.zh + ' → '), fr('b', w.fr)); return li; })); f.append(m); }
    if (c.kind === 'f') { if (c.why) f.append(zh('p', c.why, 'fx-why2')); if (c.rule) { const r = el('p', null, { className: 'fx-rtag' }); r.append(fr('b', c.rule.fr), zh('span', c.rule.zh)); f.append(r); } }
    return f;
  }
  function paint(enter) {
    if (i >= q.length) return finish();
    const c = q[i];
    ctr.textContent = `${Math.min(i + 1, total)} / ${total}${i >= total ? ' · 再来' : ''}`;
    const card = el('div', null, { className: 'fx-c3' + (enter ? ' in' : '') }), flip = el('div', null, { className: 'fx-flip' + (open ? ' on' : '') });
    flip.append(face(c, false), face(c, true));
    card.append(flip);
    card.onclick = e => { if (!open && !e.target.closest('button')) turn(); };
    table.replaceChildren(el('i', null, { className: 'fx-ghost g2' }), el('i', null, { className: 'fx-ghost g1' }), card);
    paintTools();
    card.querySelector(open ? '.back' : '.front').append(tools);
    paintCtl();
  }
  function paintCtl() {
    const c = q[i];
    if (!open) {
      const b = el('button', null, { type: 'button', className: 'fx-go wide' });
      b.append(el('span', '翻面'), el('kbd', '空格'));
      b.onclick = turn;
      ctl.replaceChildren(b);
      b.focus({ preventScroll: true });
      return;
    }
    // 「又错了」这一轮末尾还会再出一次，所以写「这轮再来」（12-01 审核：三个都写「明天」看不出差别）
    const row = [['again', '又错了', '这轮再来', '1'], ['hard', '差一点', '明天', '2'], ['good', '会了', `${c.good || 1} 天后`, '3']].map(([g, t, s, k]) => {
      const b = el('button', null, { type: 'button', className: 'fx-gr ' + g });
      b.append(el('kbd', k), el('b', t), el('small', s));
      b.onclick = () => grade(g);
      return b;
    });
    ctl.replaceChildren(...row);
    box.focus({ preventScroll: true }); // 焦点不放在自评按钮上，免得回车翻面后再一下回车误点
  }
  function turn() {
    if (open || i >= q.length) return;
    stopRec(); open = true;
    const flip = table.querySelector('.fx-flip');
    flip.classList.add('on');
    paintTools(); flip.querySelector('.back').append(tools);
    paintCtl();
  }
  function fly(kind) {
    const card = table.querySelector('.fx-c3');
    const next = () => { i += kind === 'swap' ? 0 : 1; open = false; paint(true); };
    if (calm() || !card) return next();
    card.classList.add('out-' + kind);
    setTimeout(next, 280);
  }
  async function grade(g) {
    if (busy || !open) return;
    busy = true; err.textContent = '';
    const c = q[i];
    try { await ask('/api/french/grade', { id: c.id, grade: g }); } catch (e) { busy = false; err.textContent = e.message + '，再点一次'; return; }
    busy = false;
    if (!c.again) { tally[g]++; const pip = pips.children[i]; pip?.classList.add(g); }
    if (g === 'again' && !c.again) q.push({ ...c, again: true });
    fly(g);
  }
  function finish() {
    removeEventListener('keydown', keys);
    synced();
    const t = el('div', null, { className: 'fx-fin' });
    const n = el('div', null, { className: 'fx-finn' });
    n.append(el('b', String(total)), el('span', '张做完了'));
    const sum = el('p', null, { className: 'fx-sum' });
    for (const [g, s] of [['good', '会了'], ['hard', '差一点'], ['again', '又错了']]) { const x = el('span', null, { className: g }); x.append(el('b', String(tally[g])), el('span', ' ' + s)); sum.append(x); }
    const go = el('button', null, { type: 'button', className: 'fx-go' });
    go.append(ic('mic'), el('span', '接着今日一说'));
    go.onclick = () => { removeEventListener('keydown', keys); next(); };
    const later = el('button', '回到法语页', { type: 'button', className: 'fx-tl ghost' });
    later.onclick = () => home();
    const acts = el('div', null, { className: 'fx-acts' });
    acts.append(go, later);
    t.append(ic('ok', 'fx-i big'), n, sum, el('p', '今天那颗的左半边已经亮了。再说 1 分钟，右半边也亮。', { className: 'fx-hint' }), acts);
    table.replaceChildren(t); ctl.replaceChildren(); ctr.textContent = '';
    go.focus({ preventScroll: true });
  }
  function leave() { stopRec(); window.speechSynthesis?.cancel(); removeEventListener('keydown', keys); home(); }
  const keys = e => {
    if (!box.isConnected) return removeEventListener('keydown', keys);
    if (e.target.closest?.('input,textarea')) return;
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
    else if (!open && (e.key === ' ' || e.key === 'Enter') && !(e.target.closest?.('button') && !e.target.closest('.fx-ctl'))) { e.preventDefault(); turn(); } // 焦点在返回、录音这些按钮上时让按钮自己响应
    else if (open && ['1', '2', '3'].includes(e.key)) grade(['again', 'hard', 'good'][+e.key - 1]);
  };
  addEventListener('keydown', keys);
  paint(false);
  return box;
}

function backBtn(fn) {
  const b = el('button', null, { type: 'button', className: 'fx-back', ariaLabel: '回到法语页（Esc）', title: '回到法语页（Esc）' });
  b.append(ic('back'), el('span', '法语页'));
  b.onclick = fn;
  return b;
}

// ---- 练习台：今日一说 ----
// 第 1 遍说 → AI 只标出哪几句有错、错在哪类 → 第 2 遍再说 → 完整改法，第二遍还错的记进纠错本。
// 听写用浏览器自带的（Chrome / Edge 会把声音交给它们的听写服务，用户 12-01 同意）；不支持的浏览器就打字。
function speakStage(d, home, synced) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let round = 1, first = null, rec = null, on = false, text = '', meter = null, t0 = 0, timer = 0;
  const box = el('section', null, { className: 'fx-stage fx-speak', tabIndex: -1, ariaLabel: '今日一说' });
  const steps = el('ol', null, { className: 'fx-rounds' });
  steps.append(...['第一遍说', '再说一遍', '看改法'].map((t, k) => el('li', t, { className: k ? '' : 'now' })));
  const top = el('header', null, { className: 'fx-stop' });
  top.append(backBtn(() => leave()), el('h2', '今日一说'), steps);
  const left = el('div', null, { className: 'fx-spl' }), right = el('div', null, { className: 'fx-spr' });
  right.dataset.scrollOk = '';
  left.append(fr('p', `« ${d.scene.fr} »`, 'fx-scene'), zh('p', d.scene.zh, 'fx-scz'), focusRows(d.focus));
  const mic = el('button', null, { type: 'button', className: 'fx-mic big' });
  const micT = el('span', '开始说'), clock = el('span', '', { className: 'fx-clock' });
  mic.append(ic('mic'), micT);
  const status = el('p', SR ? '点一下开始，说完再点一下。说 1 分钟左右就行。' : '这个浏览器不能听写，在右边打字也行。', { className: 'fx-status', role: 'status' });
  const sayBox = el('div', null, { className: 'fx-sayc' });
  sayBox.append(mic, clock, status);
  left.append(sayBox);
  const live = el('div', null, { className: 'fx-live' });
  const typed = SR ? null : el('textarea', null, { className: 'fx-type', rows: 6, placeholder: 'Écris ce que tu dirais…', lang: 'fr' });
  const send = SR ? null : el('button', '交给 AI 老师', { type: 'button', className: 'fx-go' });
  if (send) send.onclick = () => submit(typed.value);
  right.append(el('h3', '你说的'), typed || live, ...(send ? [send] : []));
  box.append(top, left, right);
  if (!SR) mic.disabled = true;

  function show(interim = '') {
    live.replaceChildren(fr('span', text), fr('span', interim, 'interim'));
    if (!text && !interim) live.append(el('span', on ? '在听…' : '说的话会出现在这里', { className: 'ph' }));
  }
  show();
  async function start() {
    text = ''; show();
    try { meter = await openMic(mic); } catch { status.textContent = '没拿到话筒：在浏览器地址栏左边允许使用麦克风，再点一次。'; return; }
    rec = new SR(); rec.lang = 'fr-FR'; rec.continuous = true; rec.interimResults = true;
    rec.onresult = e => { let interim = ''; for (let k = e.resultIndex; k < e.results.length; k++) { const r = e.results[k]; if (r.isFinal) text += r[0].transcript.trim() + ' '; else interim += r[0].transcript; } show(interim); };
    rec.onerror = e => { if (['not-allowed', 'service-not-allowed'].includes(e.error)) { status.textContent = '浏览器不让听写：允许麦克风后再试。'; halt(false); } else if (e.error === 'network') { status.textContent = '听写服务连不上，检查一下网络。'; halt(false); } };
    rec.onend = () => { if (on) try { rec.start(); } catch { /* 已经在听 */ } }; // Chrome 停顿久了会自己停，接着听
    rec.start(); on = true; t0 = Date.now();
    mic.classList.add('on'); micT.textContent = '说完了'; status.textContent = '在听……说完点一下话筒。';
    timer = setInterval(() => { const s = Math.round((Date.now() - t0) / 1000); clock.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }, 500);
  }
  function halt(go = true) {
    on = false; clearInterval(timer); rec?.stop(); meter?.stop(); meter = null;
    mic.classList.remove('on'); micT.textContent = round === 1 ? '开始说' : '再说一遍';
    if (go) setTimeout(() => submit(text), 400); // 等最后一段听写结果回来
  }
  mic.onclick = () => (on ? halt() : start());

  async function submit(said) {
    said = (said || '').trim();
    if (!said) { status.textContent = '没听到内容，再说一次试试。'; return; }
    mic.disabled = true; if (send) send.disabled = true; box.classList.add('think'); status.textContent = 'AI 老师在看……';
    let r;
    try { r = await ask('/api/french/speak', { text: said, round, first }); } catch (e) { r = { ok: false, why: e.message }; }
    mic.disabled = !SR; if (send) send.disabled = false; box.classList.remove('think');
    if (!r.ok) { status.textContent = `${r.why || '没看成'}。你说的还在右边，可以再点话筒重说。`; return; }
    synced();
    if (round === 1) { first = { text: r.text, sentences: r.sentences }; feedback1(r); round = 2; steps.children[0].className = 'done'; steps.children[1].className = 'now'; micT.textContent = '再说一遍'; }
    else { feedback2(r); round = 3; steps.children[1].className = 'done'; steps.children[2].className = 'now'; mic.disabled = true; micT.textContent = '练完了'; }
  }
  function feedback1(r) {
    const bad = r.sentences.filter(s => s.wrong).length;
    const list = el('ol', null, { className: 'fx-sents' });
    list.append(...r.sentences.map(s => { const li = el('li', null, { className: s.wrong ? 'bad' : '' }); li.append(fr('span', s.text)); if (s.wrong) li.append(zh('em', s.kind)); return li; }));
    right.replaceChildren(el('h3', bad ? `第一遍：${bad} 句有错` : '第一遍：没挑出错'), list, zh('p', r.note, 'fx-note'), el('h3', '第二遍'), ...(typed ? [typed, send] : [live]));
    text = ''; show();
    if (typed) { typed.value = ''; typed.focus({ preventScroll: true }); }
    status.textContent = bad ? '先别看答案：想想标出来的那几句哪里不对，整段再说一遍。' : '很好。整段再说一遍，试着说得更自然一点。';
    mic.focus({ preventScroll: true });
  }
  function feedback2(r) {
    const out = [el('h3', '地道的说法')];
    const nat = el('div', null, { className: 'fx-nat' });
    const sp = el('button', null, { type: 'button', className: 'fx-tl pri' }); sp.append(ic('spk'), el('span', '听'));
    sp.onclick = () => say(r.naturel, sp);
    nat.append(fr('p', r.naturel), sp);
    out.push(nat);
    if (r.fautes.length) {
      const ul = el('ul', null, { className: 'fx-fautes' });
      ul.append(...r.fautes.map(f => { const li = el('li'); const l = el('p'); l.append(fr('s', f.faux), el('span', ' → '), fr('b', f.correct)); li.append(l, zh('small', f.pourquoi)); return li; }));
      out.push(el('h3', `第二遍还有 ${r.fautes.length} 处`), ul);
    } else out.push(el('p', '第二遍没挑出错。', { className: 'fx-note good' }));
    out.push(zh('p', r.bravo, 'fx-note good'));
    const acts = el('div', null, { className: 'fx-acts' });
    const b = el('button', null, { type: 'button', className: 'fx-go' }); b.append(ic('ok'), el('span', '今天的法语练完了'));
    b.onclick = () => home();
    acts.append(b, el('small', r.logged ? `改法记进纠错本了 · ${r.fautes.length} 条` : r.fautes.length ? '这次没记进纠错本' : '', { className: 'fx-logged' }));
    out.push(acts);
    right.replaceChildren(...out);
    status.textContent = '今天那颗的右半边亮了。';
    b.focus({ preventScroll: true });
  }
  function leave() { if (on) halt(false); window.speechSynthesis?.cancel(); removeEventListener('keydown', keys); home(); }
  const keys = e => { if (!box.isConnected) return removeEventListener('keydown', keys); if (e.key === 'Escape' && !e.target.closest?.('textarea')) { e.preventDefault(); leave(); } };
  addEventListener('keydown', keys);
  queueMicrotask(() => (SR ? mic : typed).focus({ preventScroll: true }));
  return box;
}
