import { el, getJson, postJson, fmtNum } from '../ui.js';
import { mountFrenchOrb } from '../french-orb.js';
import { createFrenchRecognizer, compareFrench, speakFrench, hasFrenchVoice, openMicMeter } from '../french-voice.js';
import { reactionStage, chatStage, islandStage } from '../french-life.js';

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
// 轻量 3D 视差纸面扫光（纯 GPU transform + --mx/--my，无需 WebGL）
function bindCardSheen(card, maxDeg = 4.5) {
  if (calm()) return;
  card.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    const r = card.getBoundingClientRect();
    if (!r.width || !r.height) return;
    const nx = (e.clientX - r.left) / r.width;
    const ny = (e.clientY - r.top) / r.height;
    card.style.setProperty('--mx', (nx * 100).toFixed(1) + '%');
    card.style.setProperty('--my', (ny * 100).toFixed(1) + '%');
    card.style.setProperty('--rx', ((0.5 - ny) * maxDeg).toFixed(2) + 'deg');
    card.style.setProperty('--ry', ((nx - 0.5) * maxDeg).toFixed(2) + 'deg');
  });
  card.addEventListener('pointerleave', () => {
    card.style.setProperty('--rx', '0deg');
    card.style.setProperty('--ry', '0deg');
  });
}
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

// ---- 共享语音与比对辅助 ----
const voice = hasFrenchVoice;
const say = (text, btn, rate = 0.94) => speakFrench(text, { rate, btn });
const openMic = openMicMeter;
const countWords = s => (String(s || '').trim().match(/[\p{L}\p{N}'’]+/gu) || []).length;

function renderDiffInto(node, diff, fallback) {
  node.replaceChildren();
  if (!diff || !diff.target.length) {
    node.textContent = fallback;
    return;
  }
  diff.target.forEach((tok, idx) => {
    if (idx) node.append(' ');
    node.append(el('span', tok.text, { className: tok.hit ? 'fx-w hit' : 'fx-w miss' }));
  });
}

function diffBadgeText(diff, isShadow) {
  if (!diff) return '';
  if (diff.verdict === 'great') return isShadow ? `${diff.score}% · 复述很准 ✓` : `${diff.score}% · 说得很准 ✓`;
  if (diff.verdict === 'close') return isShadow ? `${diff.score}% · 差不多，红标词再顺一遍` : `${diff.score}% · 意思接近，红标词再顺一遍`;
  return isShadow ? `${diff.score}% · 先慢速听一遍再跟读` : `${diff.score}% · 先听标准音，再跟读复述一遍`;
}

export async function render(root, alive) {
  if (!document.querySelector('link[href="/french.css"]')) document.head.append(el('link', null, { rel: 'stylesheet', href: '/french.css' }));
  const page = el('div', null, { className: 'fx fit' });
  root.append(page);
  let d, p;
  try {
    [d, p] = await Promise.all([getJson('/api/french/today'), getJson('/api/french/packs')]);
  } catch {
    if (alive()) page.replaceChildren(el('p', '读不到法语练习，稍后会自动再试', { className: 'note' }));
    return;
  }
  if (!alive()) return;
  const band = el('section', null, { className: 'fx-band', ariaLabel: '本周进度' }), main = el('div', null, { className: 'fx-main' });
  page.append(band, main);
  // 默认打开后端挑的包（「我的句子」没练完就先它，否则最久没练的）；语岛按日期轮换
  const state = { first: true, reactPack: p.start_pack || 'gym', chatTab: 'gym', islandId: p.islands[new Date().getDate() % p.islands.length].id };
  const refresh = async () => {
    try { [d, p] = await Promise.all([getJson('/api/french/today'), getJson('/api/french/packs')]); } catch { /* 留着旧的 */ }
  };
  const home = async () => {
    await refresh();
    if (!page.isConnected) return;
    await morph(() => { page.classList.remove('staged'); paintBand(band, d, p); main.replaceChildren(...overview(d, p, go, state)); });
  };
  const go = (which, arg) => morph(() => {
    page.classList.add('staged');
    const sync = () => refresh().then(() => paintBand(band, d, p));
    if (which === 'react') main.replaceChildren(reactionStage(p, arg || state.reactPack, home, sync));
    else if (which === 'chat') main.replaceChildren(chatStage(p, arg, home, sync));
    else if (which === 'island') main.replaceChildren(islandStage(p, arg || state.islandId, home, sync));
    else if (which === 'cards') main.replaceChildren(cardsStage(d, home, sync, () => go('chat')));
    else main.replaceChildren(speakStage(d, home, sync));
  });
  paintBand(band, d, p);
  main.append(...overview(d, p, go, state));
  state.first = false;
  // AI 正在后台出今天的新句：过一会儿再拉一次，还停在总览就换上
  if (p.generating) setTimeout(async () => {
    if (!alive() || page.classList.contains('staged')) return;
    await refresh();
    if (p.generating || !alive() || page.classList.contains('staged')) return;
    state.reactPack = p.start_pack || state.reactPack;
    home();
  }, 30000);
}

// ---- 一周进度带 ----
function paintBand(band, d, p) {
  const today = iso();
  const week = p?.week?.length ? p.week : d.week;
  const n = week.filter(x => x.done).length;
  const leftDone = (p?.today?.reactions_done || 0) > 0 || (!d.cards.length && d.done > 0);
  const rightDone = (p?.today?.chat_turns || 0) > 0 || (p?.today?.islands_done || 0) > 0 || d.spoke > 0;
  const wk = el('div', null, { className: 'fx-wk' });
  const big = el('div', null, { className: 'fx-wkn' });
  big.append(el('b', String(n)), el('span', ' / 5 天'));
  wk.append(el('small', '本周'), big, el('p', '7 天里练 5 天就满，漏一天不清零'));
  const path = el('ol', null, { className: 'fx-path', ariaLabel: `本周练了 ${n} 天，目标 5 天` });
  path.dataset.noI18n = '';
  path.append(...week.map((x, i) => {
    const now = x.date === today, past = x.date < today;
    const li = el('li', null, { className: [x.done ? 'on' : '', now ? 'now' : '', past ? 'past' : ''].join(' ').trim() });
    const dot = el('span', null, { className: 'fx-node' });
    if (now) {
      dot.innerHTML = '<svg viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="17" class="bg"/><path class="h l" pathLength="1" d="M22 7.1A17 17 0 0 0 22 40.9"/><path class="h r" pathLength="1" d="M26 7.1A17 17 0 0 1 26 40.9"/></svg>';
      const was = band.dataset.half;
      [[dot.querySelector('.l'), leftDone, 0], [dot.querySelector('.r'), rightDone, 1]].forEach(([arc, on, k]) => {
        if (!on) return;
        if (!was || was[k] === '1') arc.classList.add('on');
        else requestAnimationFrame(() => requestAnimationFrame(() => arc.classList.add('on')));
      });
      band.dataset.half = `${+leftDone}${+rightDone}`;
      dot.append(el('b', `${+leftDone + +rightDone}/2`));
    } else if (x.done) dot.append(ic('ok'));
    li.append(dot, el('small', `${WD[i]} ${+x.date.slice(8)}${now ? ' · auj.' : ''}`));
    li.title = now ? `今天：5 秒接话${leftDone ? '已练' : '还没练'}，场景对聊/语岛${rightDone ? '已练' : '还没练'}` : x.done ? '练过了' : past ? '这天没练' : '';
    return li;
  }));
  const why = el('div', null, { className: 'fx-why' });
  why.append(el('b', n >= 5 ? '这周满了，多练的都是赚的' : '练满 5 天，这几颗会连成一条'), el('p', '左半是 5 秒听觉接话，右半是真场景对聊 / 生活语岛'));
  band.replaceChildren(wk, path, why);
}

// ---- 总览：5 秒听觉接话 + 真场景乒乓对聊/生活语岛 + 三个数 ----
function overview(d, p, go, state) {
  const s1 = stepReaction(d, p, go, state), s2 = stepChat(d, p, go, state), st = stats(d, p, state.first);
  const rail = el('div', null, { className: 'fx-rail' });
  rail.append(s1, s2, st);
  const tabs = el('div', null, { className: 'fx-tabs', role: 'tablist', ariaLabel: '法语页的三张卡' });
  const items = [[s1, '5秒接话'], [s2, '场景对聊'], [st, '进步']];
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

function stepReaction(d, p, go, state) {
  const rDone = p.today.reactions_done;
  const box = el('article', null, { className: 'fx-card fx-s1' + (rDone ? ' done' : '') });
  const header = head('1', '5 秒听觉接话', '先听法国人开口，5 秒内直接脱口接话并反问', rDone ? `今日已接 ${rDone} 句` : '约 4 分钟');
  const pills = el('div', null, { className: 'fx-pills fx-ov-pills' });
  const deck = el('div', null, { className: 'fx-deck fx-rdeck' });
  const foot = el('footer', null, { className: 'fx-foot' });

  function paint() {
    const pack = p.packs.find(x => x.id === state.reactPack) || p.packs[0];
    const items = p.reactions.filter(r => r.pack === pack.id);
    const nextItem = items.find(r => !r.done) || items[0];
    const doneInPack = items.filter(r => r.done).length;

    pills.replaceChildren(...p.packs.map(pk => {
      const b = el('button', `${pk.icon} ${pk.zh}`, { type: 'button', className: 'fx-pill' + (pk.id === pack.id ? ' on' : '') });
      b.dataset.noI18n = '';
      b.onclick = () => { state.reactPack = pk.id; paint(); };
      return b;
    }));

    const top = el('div', null, { className: 'fx-dk' });
    const tg = el('div', null, { className: 'fx-dkh' });
    tg.append(el('span', `${pack.icon} ${pack.fr} · 听完立刻回`, { className: 'fx-tag' }), el('span', `${doneInPack} / ${items.length}`));
    top.append(tg, zh('p', nextItem.ctx, 'fx-ov-ctx'), fr('p', `« ${nextItem.prompt_fr} »`, 'fx-dkq fx-ov-fr'));
    const ch = el('p', null, { className: 'fx-keys' });
    (nextItem.chunks || []).slice(0, 2).forEach(c => ch.append(el('kbd', c.fr)));
    top.append(ch);
    deck.replaceChildren(el('i'), el('i'), top);
    bindCardSheen(top, 5);

    const q = el('p', null, { className: 'fx-q' });
    q.append(el('b', `${pack.zh} · ${items.length} ${pack.id === 'mine' ? '句到期' : '个高频场景'}`), el('small', pack.desc));
    const acts = el('div', null, { className: 'fx-ov-acts' });
    if (d.cards.length) {
      const oldBtn = el('button', `旧错句 (${d.cards.length})`, { type: 'button', className: 'fx-tl ghost fx-old-btn', title: '复习以前记下的错句与表达卡' });
      oldBtn.onclick = () => go('cards');
      acts.append(oldBtn);
    }
    const startBtn = el('button', null, { type: 'button', className: 'fx-go' });
    startBtn.append(ic('play', 'fx-i fill'), el('span', '开始接话'));
    startBtn.onclick = () => go('react', pack.id);
    acts.append(startBtn);
    foot.replaceChildren(q, acts);
  }

  box.append(header, pills, deck, foot);
  paint();
  return box;
}

function stepChat(d, p, go, state) {
  const turns = p.today.chat_turns, isls = p.today.islands_done;
  const doneToday = turns > 0 || isls > 0 || d.spoke > 0;
  const box = el('article', null, { className: 'fx-card fx-s2' + (doneToday ? ' done' : '') });
  const metaTxt = turns ? `今日聊了 ${turns} 轮` : isls ? `今日 ${isls} 个语岛` : d.spoke ? `今日 ${d.spoke} 词` : '6–8 轮对聊';
  const header = head('2', '真场景乒乓对聊', 'AI 扮法国年轻人真聊不打断，聊完出 3 句地道金句', metaTxt);
  const pills = el('div', null, { className: 'fx-pills fx-ov-pills' });
  const body = el('div', null, { className: 'fx-ov-chat' });
  const sayBox = el('div', null, { className: 'fx-say' });

  const tabItems = [
    ...p.packs.filter(pk => pk.id !== 'mine').map(pk => ({ id: pk.id, label: `${pk.icon} ${pk.zh}` })), // 「我的句子」只有接话题，没有对聊场景
    { id: 'island', label: '🏝️ 今日语岛' },
  ];

  function paint() {
    pills.replaceChildren(...tabItems.map(tb => {
      const b = el('button', tb.label, { type: 'button', className: 'fx-pill' + (tb.id === state.chatTab ? ' on' : '') });
      b.dataset.noI18n = '';
      b.onclick = () => { state.chatTab = tb.id; paint(); };
      return b;
    }));

    body.replaceChildren();
    sayBox.replaceChildren();

    if (state.chatTab === 'island') {
      const isl = p.islands.find(x => x.id === state.islandId) || p.islands[0];
      const row = el('div', null, { className: 'fx-isl-chips' });
      p.islands.forEach(item => {
        const c = el('button', `${item.icon} ${item.zh}`, { type: 'button', className: 'fx-chip fx-chip-btn' + (item.id === isl.id ? ' on' : '') });
        c.dataset.noI18n = '';
        c.onclick = () => { state.islandId = item.id; paint(); };
        row.append(c);
      });
      body.append(row, zh('p', isl.prompt, 'fx-ov-prompt'));

      const mic = el('button', null, { type: 'button', className: 'fx-mic fx-orb', ariaLabel: '讲今天的生活语岛' });
      mic.append(ic('mic'), el('span', '讲今日故事'));
      mic.onclick = () => go('island', isl.id);
      const t = el('div');
      t.append(el('b', '3 分钟个人语岛'), el('p', '随口讲件今天真发生的事 → AI 先接茬，再生成 30 秒地道口语版跟读'));
      sayBox.append(mic, t);
      queueMicrotask(() => { if (mic.isConnected) mountFrenchOrb(mic); });
      return;
    }

    const scs = p.scenarios.filter(s => s.pack === state.chatTab);
    // 先挑这几天没聊过的，再按日期轮换；全聊过就至少避开最近那个
    const recent = p.recent_chat_ids || [];
    const fresh = scs.filter(s => !recent.includes(s.id));
    const pool = fresh.length ? fresh : (scs.length > 1 ? scs.filter(s => s.id !== recent[0]) : scs);
    const dayNo = Math.floor((Date.now() - new Date().getTimezoneOffset() * 6e4) / 864e5);
    const sc = pool[dayNo % pool.length] || p.scenarios[0];
    const openBox = el('div', null, { className: 'fx-ov-open' });
    openBox.append(zh('p', sc.opener_zh, 'fx-ov-zh'), fr('p', `« ${sc.opener_fr} »`, 'fx-scene fx-ov-sc'));
    const chRow = el('div', null, { className: 'fx-ov-ch' });
    sc.chunks.slice(0, 3).forEach(c => chRow.append(fr('span', c, 'fx-mini-ch')));
    body.append(openBox, chRow);

    const mic = el('button', null, { type: 'button', className: 'fx-mic fx-orb', ariaLabel: '开始真场景对聊' });
    mic.append(ic('mic'), el('span', turns ? '继续对聊' : '开始对聊'));
    mic.onclick = () => go('chat', sc.id);
    const t = el('div');
    t.append(el('b', sc.title_zh), el('p', '对话中绝不打断纠错，每句上方带中文兜底，聊完给 3 句明天能用的金句'));
    sayBox.append(mic, t);
    queueMicrotask(() => { if (mic.isConnected) mountFrenchOrb(mic); });
  }

  box.append(header, pills, body, sayBox);
  paint();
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

function stats(d, packs, first) {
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
  // ② 今日实战开口（接话 + 对聊轮数 + 今日开口词数）
  const b = el('article', null, { className: 'fx-card fx-st' }), td = packs?.today || { reactions_done: 0, chat_turns: 0, islands_done: 0 };
  const totalLife = td.reactions_done + td.chat_turns + td.islands_done;
  const bv = el('b', totalLife ? String(totalLife) : '0', { className: 'fx-big' + (totalLife ? '' : ' nil') });
  const bn = el('div', null, { className: 'fx-stv' });
  bn.append(bv, el('span', ' 次互动', { className: 'fx-of' }));
  b.append(sh('今日实战开口', d.spoke ? `今日说了 ${d.spoke} 词` : '接话 + 对聊'), bn, el('p', `5 秒接话 ${td.reactions_done} 句 · 场景对聊 ${td.chat_turns} 轮 · 语岛 ${td.islands_done} 个`));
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

// ---- 练习台：开口卡片（升级闭环：开口说 → 逐词纠正与标准答案 → 听正常/慢速 → 跟读复述验证 → 智能建议自评）----
function cardsStage(d, home, synced, next) {
  const q = d.cards.map(c => ({ ...c })), tally = { again: 0, hard: 0, good: 0 }, recs = new Map();
  let total = q.length, i = 0, open = false, busy = false, mic = null, rec = null;
  // 每张卡的语音尝试与复述状态
  let attemptText = '', attemptDiff = null, shadowMode = false, voiceStatus = '';
  let frontSaidEl = null, frontMicBtn = null, backAnsEl = null, backCheckEl = null, shadowBtn = null;

  const box = el('section', null, { className: 'fx-stage fx-cards', tabIndex: -1, ariaLabel: '开口卡片' });
  const pips = el('ol', null, { className: 'fx-pips', ariaHidden: 'true' });
  pips.append(...q.map(() => el('li')));
  const ctr = el('span', '', { className: 'fx-ctr' });
  const top = el('header', null, { className: 'fx-stop' });
  top.append(backBtn(() => leave()), el('h2', '开口卡片'), pips, ctr);
  const table = el('div', null, { className: 'fx-table' }), ctl = el('footer', null, { className: 'fx-ctl' }), err = el('p', '', { className: 'fx-err', role: 'status' });
  box.append(top, table, ctl, err);

  const asr = createFrenchRecognizer({
    continuous: true,
    useMeter: false,
    isAlive: () => box.isConnected,
    onUpdate({ full, interim }) {
      attemptText = full;
      const c = q[i];
      if (!open) {
        if (frontSaidEl) {
          frontSaidEl.replaceChildren();
          if (full) {
            frontSaidEl.append(fr('span', full));
          } else {
            frontSaidEl.append(el('span', asr.isActive() ? '在听……直接说出法语' : '点左边「开口说」直接说出来，或按空格翻面', { className: 'ph' }));
          }
          frontSaidEl.classList.toggle('live', asr.isActive());
        }
      } else if (c) {
        // 背面跟读复述：实时逐词点亮正确答案 + 刷新复述反馈
        attemptDiff = full ? compareFrench(full, c.back) : null;
        if (backAnsEl) renderDiffInto(backAnsEl, attemptDiff, c.back);
        paintBackCheck(interim);
        highlightSuggestedGrade();
      }
    },
    onStatus(msg, kind) {
      voiceStatus = msg;
      err.textContent = kind === 'error' ? msg : '';
      if (!open && frontSaidEl && !attemptText) {
        frontSaidEl.replaceChildren(el('span', msg, { className: 'ph' }));
      }
      if (open && backCheckEl && shadowMode && !attemptText) paintBackCheck('');
    },
    onStop({ full }) {
      attemptText = full;
      const c = q[i];
      if (frontMicBtn) {
        frontMicBtn.classList.remove('on');
        frontMicBtn.lastChild.textContent = full ? '重说一遍' : '开口说法语';
      }
      if (shadowBtn) {
        shadowBtn.classList.remove('on');
        shadowBtn.lastChild.textContent = full ? '再复述一遍' : '跟读复述';
      }
      if (open && c && full) {
        attemptDiff = compareFrench(full, c.back);
        if (backAnsEl) renderDiffInto(backAnsEl, attemptDiff, c.back);
        paintBackCheck('');
        highlightSuggestedGrade();
      }
    },
  });

  const stopRec = () => {
    if (rec && rec.state !== 'inactive') rec.stop();
    mic?.stop(); mic = null;
    if (asr.isActive()) asr.stop('cancel');
  };

  async function record(btn) {
    if (asr.isActive()) asr.stop('cancel');
    if (rec && rec.state === 'recording') { if (rec.state !== 'inactive') rec.stop(); mic?.stop(); mic = null; return; }
    try { mic = await openMic(btn); } catch { err.textContent = '没拿到话筒：在浏览器地址栏左边允许使用麦克风'; return; }
    const c = q[i], parts = [];
    rec = new MediaRecorder(mic.stream);
    rec.ondataavailable = e => parts.push(e.data);
    rec.onstop = () => { const old = recs.get(c.id); if (old) URL.revokeObjectURL(old); recs.set(c.id, URL.createObjectURL(new Blob(parts, { type: rec.mimeType }))); btn.classList.remove('rec'); btn.lastChild.textContent = '重录原声'; paintTools(); };
    rec.start(); btn.classList.add('rec'); btn.lastChild.textContent = '停';
  }

  function toggleFrontSpeak() {
    if (!asr.supported()) { err.textContent = '这个浏览器不支持语音识别，可以直接翻面自测'; return; }
    if (asr.isActive()) {
      asr.stop('user');
      turn(); // 说完自动翻面看逐词纠正与标准答案！
      return;
    }
    err.textContent = '';
    shadowMode = false;
    attemptText = '';
    asr.start('');
    if (frontMicBtn) {
      frontMicBtn.classList.add('on');
      frontMicBtn.lastChild.textContent = '说完了 · 看纠正';
    }
  }

  function toggleBackShadow() {
    if (!asr.supported()) { err.textContent = '这个浏览器不支持语音识别，可以点「录原声」对比'; return; }
    if (asr.isActive()) {
      asr.stop('user');
      return;
    }
    err.textContent = '';
    shadowMode = true;
    attemptText = '';
    attemptDiff = null;
    const c = q[i];
    if (backAnsEl && c) renderDiffInto(backAnsEl, null, c.back);
    asr.start('');
    if (shadowBtn) {
      shadowBtn.classList.add('on');
      shadowBtn.lastChild.textContent = '停止复述';
    }
    paintBackCheck('');
  }

  function paintBackCheck(interim = '') {
    if (!backCheckEl) return;
    if (!attemptText && !asr.isActive()) {
      backCheckEl.hidden = true;
      backCheckEl.replaceChildren();
      return;
    }
    backCheckEl.hidden = false;
    const topRow = el('div', null, { className: 'fx-chk-top' });
    topRow.append(el('span', shadowMode ? '跟读复述' : '你刚才说的', { className: 'fx-chk-lbl' }));
    if (attemptDiff) {
      topRow.append(el('span', diffBadgeText(attemptDiff, shadowMode), { className: 'fx-chk-badge ' + attemptDiff.verdict }));
    } else if (asr.isActive()) {
      topRow.append(el('span', voiceStatus || '在听……直接跟着读', { className: 'fx-chk-badge live' }));
    }
    const line = el('p', null, { className: 'fx-chk-said', lang: 'fr' });
    line.dataset.noI18n = '';
    if (attemptDiff && attemptDiff.said.length) {
      attemptDiff.said.forEach((tok, idx) => {
        if (idx) line.append(' ');
        line.append(el('span', tok.text, { className: tok.ok ? 'ok' : 'bad' }));
      });
    } else if (attemptText) {
      line.textContent = attemptText;
    } else {
      line.append(el('span', interim || '请朗读上面的法语标准答案…', { className: 'ph' }));
    }
    backCheckEl.replaceChildren(topRow, line);
  }

  function highlightSuggestedGrade() {
    if (!open || !attemptDiff) return;
    const want = attemptDiff.verdict === 'great' ? 'good' : attemptDiff.verdict === 'close' ? 'hard' : 'again';
    ctl.querySelectorAll('.fx-gr').forEach(b => b.classList.toggle('rec-hint', b.classList.contains(want)));
  }

  const tools = el('div', null, { className: 'fx-tools' });
  function paintTools() {
    const c = q[i]; if (!c) return;
    const row = [];
    if (open) {
      const s = el('button', null, { type: 'button', className: 'fx-tl pri', disabled: !window.speechSynthesis });
      s.append(ic('spk'), el('span', '听标准音'));
      s.title = voice() ? '' : '这台电脑没装法语语音，会用默认声音读';
      s.onclick = () => say(c.back, s, 0.94);
      row.push(s);

      const sl = el('button', null, { type: 'button', className: 'fx-tl', disabled: !window.speechSynthesis });
      sl.append(ic('spk'), el('span', '慢速'));
      sl.onclick = () => say(c.back, sl, 0.72);
      row.push(sl);

      if (asr.supported()) {
        const shBtn = el('button', null, { type: 'button', className: 'fx-tl voice' + (asr.isActive() && shadowMode ? ' on' : '') });
        shBtn.append(ic('mic'), el('span', asr.isActive() && shadowMode ? '停止复述' : shadowMode && attemptText ? '再复述一遍' : '跟读复述'));
        shBtn.onclick = toggleBackShadow;
        shadowBtn = shBtn;
        row.push(shBtn);
      }
    }
    const r = el('button', null, { type: 'button', className: 'fx-tl ghost' });
    r.append(ic('rec'), el('span', recs.has(c.id) ? '重录原声' : '录原声'));
    r.onclick = () => record(r);
    row.push(r);
    if (recs.has(c.id)) {
      const m = el('button', null, { type: 'button', className: 'fx-tl' });
      m.append(ic('ear'), el('span', '听我的'));
      m.onclick = () => new Audio(recs.get(c.id)).play();
      row.push(m);
    }
    if (!open && c.new && c.kind === 'x' && !c.again) {
      const w = el('button', null, { type: 'button', className: 'fx-tl ghost' });
      w.append(ic('swap'), el('span', '换一句'));
      w.onclick = () => swap(w);
      row.push(w);
    }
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
    tag.append(el('span', (c.kind !== 'f' ? '中 → 法 · 说出来' : '把这句改对') + (c.again ? ' · 再来一次' : c.new ? ' · 新' : ''), { className: 'fx-tag' }), el('span', `${Math.min(i + 1, total)} / ${total}`));
    f.append(tag);
    if (!back) {
      f.append(c.kind !== 'f' ? zh('p', c.front, 'fx-q1') : fr('p', c.front, 'fx-q1 faux'));
      if (asr.supported()) {
        const vb = el('div', null, { className: 'fx-cv-box' });
        const mBtn = el('button', null, { type: 'button', className: 'fx-tl voice' });
        mBtn.append(ic('mic'), el('span', '开口说法语'));
        mBtn.onclick = e => { e.stopPropagation(); toggleFrontSpeak(); };
        const said = el('div', null, { className: 'fx-cv-said' });
        said.append(el('span', c.kind !== 'f' ? '点左边开口说出法语（快捷键 V），说完自动翻面纠正' : '点左边直接说出正确的法语，说完自动翻面纠正', { className: 'ph' }));
        vb.append(mBtn, said);
        frontMicBtn = mBtn;
        frontSaidEl = said;
        f.append(vb);
      } else {
        f.append(el('p', c.kind !== 'f' ? '先出声说一遍，再翻面' : '划线这句是你以前说错的，说出对的', { className: 'fx-hint' }));
      }
      return f;
    }
    f.append(c.kind !== 'f' ? zh('p', c.front, 'fx-q2') : fr('p', c.front, 'fx-q2 faux'));
    const ans = fr('p', c.back, 'fx-ans');
    backAnsEl = ans;
    f.append(ans);
    const chk = el('div', null, { className: 'fx-check' });
    chk.hidden = true;
    backCheckEl = chk;
    f.append(chk);
    if (c.kind === 'x' && c.mots?.length) { const m = el('ul', null, { className: 'fx-mots' }); m.append(...c.mots.slice(0, 4).map(w => { const li = el('li'); li.append(zh('span', w.zh + ' → '), fr('b', w.fr)); return li; })); f.append(m); }
    if (c.kind === 'f') { if (c.why) f.append(zh('p', c.why, 'fx-why2')); if (c.rule) { const r = el('p', null, { className: 'fx-rtag' }); r.append(fr('b', c.rule.fr), zh('span', c.rule.zh)); f.append(r); } }
    return f;
  }

  function paint(enter) {
    if (i >= q.length) return finish();
    const c = q[i];
    attemptText = ''; attemptDiff = null; shadowMode = false; voiceStatus = '';
    frontSaidEl = frontMicBtn = backAnsEl = backCheckEl = shadowBtn = null;
    ctr.textContent = `${Math.min(i + 1, total)} / ${total}${i >= total ? ' · 再来' : ''}`;
    const card = el('div', null, { className: 'fx-c3' + (enter ? ' in' : '') }), flip = el('div', null, { className: 'fx-flip' + (open ? ' on' : '') });
    flip.append(face(c, false), face(c, true));
    card.append(flip);
    bindCardSheen(card, 3.8);
    card.onclick = e => { if (!open && !e.target.closest('button,.fx-cv-box')) turn(); };
    table.replaceChildren(el('i', null, { className: 'fx-ghost g2' }), el('i', null, { className: 'fx-ghost g1' }), card);
    paintTools();
    card.querySelector(open ? '.back' : '.front').append(tools);
    paintCtl();
  }

  function paintCtl() {
    const c = q[i];
    if (!open) {
      const b = el('button', null, { type: 'button', className: 'fx-go wide' });
      b.append(el('span', '翻面看答案'), el('kbd', '空格'));
      b.onclick = turn;
      ctl.replaceChildren(b);
      b.focus({ preventScroll: true });
      return;
    }
    const row = [['again', '又错了', '这轮再来', '1'], ['hard', '差一点', '明天', '2'], ['good', '会了', `${c.good || 1} 天后`, '3']].map(([g, t, s, k]) => {
      const b = el('button', null, { type: 'button', className: 'fx-gr ' + g });
      b.append(el('kbd', k), el('b', t), el('small', s));
      b.onclick = () => grade(g);
      return b;
    });
    ctl.replaceChildren(...row);
    highlightSuggestedGrade();
    box.focus({ preventScroll: true });
  }

  function turn() {
    if (open || i >= q.length) return;
    const spoken = asr.isActive() ? asr.stop('flip') : attemptText;
    stopRec();
    open = true;
    const c = q[i];
    attemptText = spoken;
    attemptDiff = spoken ? compareFrench(spoken, c.back) : null;
    const flip = table.querySelector('.fx-flip');
    flip.classList.add('on');
    if (backAnsEl) renderDiffInto(backAnsEl, attemptDiff, c.back);
    paintBackCheck('');
    paintTools();
    flip.querySelector('.back').append(tools);
    paintCtl();
  }

  function fly(kind) {
    if (asr.isActive()) asr.stop('next');
    const card = table.querySelector('.fx-c3');
    const next = () => { i += kind === 'swap' ? 0 : 1; open = false; paint(true); };
    if (calm() || !card) return next();
    card.classList.add('out-' + kind);
    setTimeout(next, 280);
  }
  async function grade(g) {
    if (busy || !open) return;
    if (asr.isActive()) asr.stop('grade');
    busy = true; err.textContent = '';
    const c = q[i];
    try { await ask('/api/french/grade', { id: c.id, grade: g }); } catch (e) { busy = false; err.textContent = e.message + '，再点一次'; return; }
    busy = false;
    if (!c.again) { tally[g]++; const pip = pips.children[i]; pip?.classList.add(g); }
    if (g === 'again' && !c.again) q.push({ ...c, again: true });
    fly(g);
  }
  function finish() {
    asr.destroy();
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
  function leave() { stopRec(); asr.destroy(); window.speechSynthesis?.cancel(); removeEventListener('keydown', keys); home(); }
  const keys = e => {
    if (!box.isConnected) { asr.destroy(); return removeEventListener('keydown', keys); }
    if (e.target.closest?.('input,textarea')) return;
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
    else if (e.key.toLowerCase() === 'v' && asr.supported()) { e.preventDefault(); open ? toggleBackShadow() : toggleFrontSpeak(); }
    else if (!open && (e.key === ' ' || e.key === 'Enter') && !(e.target.closest?.('button') && !e.target.closest('.fx-ctl'))) { e.preventDefault(); turn(); }
    else if (open && !asr.isActive() && ['1', '2', '3'].includes(e.key)) grade(['again', 'hard', 'good'][+e.key - 1]);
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

// ---- 练习台：今日一说（直出完整纠正版：开口说 → 立刻给出逐句纠正+地道法语 → 听/慢速+跟读复述巩固）----
function speakStage(d, home, synced) {
  let phase = 'speak', t0 = 0, elapsed = 0, timer = 0;
  let shadowTarget = '', shadowNatP = null, shadowBox = null, shadowToggleBtn = null;

  const box = el('section', null, { className: 'fx-stage fx-speak', tabIndex: -1, ariaLabel: '今日一说' });
  const steps = el('ol', null, { className: 'fx-rounds' });
  steps.append(...['开口说', '看纠正 · 跟读复述'].map((t, k) => el('li', t, { className: k ? '' : 'now' })));
  const top = el('header', null, { className: 'fx-stop' });
  top.append(backBtn(() => leave()), el('h2', '今日一说'), steps);
  const left = el('div', null, { className: 'fx-spl' }), right = el('div', null, { className: 'fx-spr' });
  right.dataset.scrollOk = '';

  // 场景区增加「听题」法语朗读钮，先磨耳朵再开口
  const scRow = el('div', null, { className: 'fx-sc-row' });
  scRow.append(fr('p', `« ${d.scene.fr} »`, 'fx-scene'));
  if (window.speechSynthesis) {
    const listenSc = el('button', null, { type: 'button', className: 'fx-tl pri fx-sc-spk', title: '听一遍法语题目' });
    listenSc.append(ic('spk'), el('span', '听题'));
    listenSc.onclick = () => say(d.scene.fr, listenSc, 0.92);
    scRow.append(listenSc);
  }
  left.append(scRow, zh('p', d.scene.zh, 'fx-scz'), focusRows(d.focus));

  const mic = el('button', null, { type: 'button', className: 'fx-mic fx-orb big' });
  const micT = el('span', '开始说'), clock = el('span', '', { className: 'fx-clock' });
  mic.append(ic('mic'), micT);
  let orb = null;
  queueMicrotask(() => { if (mic.isConnected) orb = mountFrenchOrb(mic); });

  const status = el('p', '', { className: 'fx-status', role: 'status' });
  const sayBox = el('div', null, { className: 'fx-sayc' });
  sayBox.append(mic, clock, status);
  left.append(sayBox);

  // 右侧：实时词数 + 可实时显示也能直接编辑的法语文本框 + 实时识别预览条 + 提交/清空栏
  const wcEl = el('small', '0 词', { className: 'fx-wc' });
  const editor = el('textarea', null, { className: 'fx-type fx-live-ed', rows: 5, placeholder: '点左边话筒说法语，说的话会实时出现在这里（也能直接修改）…', lang: 'fr' });
  const interimBar = el('p', '', { className: 'fx-interim-bar', lang: 'fr' });
  interimBar.dataset.noI18n = '';
  interimBar.hidden = true;
  const sendBtn = el('button', '立刻纠正', { type: 'button', className: 'fx-go fx-send' });
  const clearBtn = el('button', '清空重说', { type: 'button', className: 'fx-tl ghost fx-clr' });
  const rActs = el('div', null, { className: 'fx-racts' });
  rActs.append(sendBtn, clearBtn);

  function renderShadowFeedback(said, interim = '') {
    if (!shadowTarget || !shadowBox || !shadowNatP) return;
    const diff = said ? compareFrench(said, shadowTarget) : null;
    renderDiffInto(shadowNatP, diff, shadowTarget);
    if (!said && !asr.isActive()) {
      shadowBox.hidden = true;
      shadowBox.replaceChildren();
      return;
    }
    shadowBox.hidden = false;
    const topR = el('div', null, { className: 'fx-chk-top' });
    topR.append(el('span', '你的跟读复述', { className: 'fx-chk-lbl' }));
    if (diff) topR.append(el('span', diffBadgeText(diff, true), { className: 'fx-chk-badge ' + diff.verdict }));
    else topR.append(el('span', '在听……照着上面的地道说法大声读', { className: 'fx-chk-badge live' }));
    const line = el('p', null, { className: 'fx-chk-said', lang: 'fr' });
    line.dataset.noI18n = '';
    if (diff && diff.said.length) {
      diff.said.forEach((tok, idx) => {
        if (idx) line.append(' ');
        line.append(el('span', tok.text, { className: tok.ok ? 'ok' : 'bad' }));
      });
    } else line.append(el('span', interim || '请跟读上面的地道法语…', { className: 'ph' }));
    shadowBox.replaceChildren(topR, line);
  }

  function syncEditor(scroll = false, interim = '') {
    const w = countWords(editor.value);
    wcEl.textContent = `${w} 词`;
    if (asr.isActive() && interim) {
      interimBar.hidden = false;
      interimBar.textContent = '… ' + interim;
    } else {
      interimBar.hidden = true;
      interimBar.textContent = '';
    }
    if (scroll) editor.scrollTop = editor.scrollHeight;
    const hasText = !!editor.value.trim();
    sendBtn.disabled = !hasText || box.classList.contains('think');
    clearBtn.hidden = !hasText || asr.isActive();
  }

  const asr = createFrenchRecognizer({
    continuous: true,
    useMeter: true,
    meterNode: mic,
    isAlive: () => box.isConnected,
    onUpdate({ full, interim }) {
      if (phase === 'shadow') {
        renderShadowFeedback(full, interim);
        return;
      }
      editor.value = full;
      syncEditor(true, interim);
    },
    onStatus(msg) {
      status.textContent = msg;
    },
    onEnergy(lvl) {
      orb?.setEnergy(lvl);
    },
    onStop({ full, reason }) {
      clearInterval(timer);
      editor.readOnly = false;
      orb?.setMode('idle');
      mic.classList.remove('on');
      if (phase === 'shadow') {
        micT.textContent = full ? '再复述一遍' : '复述地道版';
        if (shadowToggleBtn) {
          shadowToggleBtn.classList.remove('on');
          shadowToggleBtn.lastChild.textContent = full ? '再复述一遍' : '跟读复述';
        }
        renderShadowFeedback(full, '');
        if (reason === 'user') status.textContent = full ? '可以反复听、反复跟读，直到满屏变绿！' : '点话筒大声跟读上面的地道说法。';
        return;
      }
      const hasText = !!full.trim();
      micT.textContent = hasText ? '继续说' : '开始说';
      if (reason === 'user') {
        status.textContent = hasText
          ? '已暂停：点「立刻纠正」直接看改法与地道说法，或点话筒接着说。'
          : '点一下话筒开始说，说完直接给你完整纠正。';
      }
      syncEditor();
    },
  });

  const SR_OK = asr.supported();
  status.textContent = SR_OK ? '点一下开始说，停顿不会断；说完点「立刻纠正」，马上出完整改法与地道示范。' : '这个浏览器不能听写，在右边打字后点「立刻纠正」。';
  if (!SR_OK) {
    editor.placeholder = 'Écris ce que tu dirais…';
    mic.disabled = true;
  }

  editor.addEventListener('input', () => {
    if (!asr.isActive()) asr.reset(editor.value);
    syncEditor();
  });
  editor.addEventListener('keydown', e => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && editor.value.trim()) {
      e.preventDefault();
      if (asr.isActive()) asr.stop('submit');
      submit(editor.value);
    }
  });
  sendBtn.onclick = () => {
    if (asr.isActive()) asr.stop('submit');
    submit(editor.value);
  };
  clearBtn.onclick = () => {
    if (asr.isActive()) asr.stop('clear');
    asr.reset('');
    editor.value = '';
    elapsed = 0; clock.textContent = '';
    micT.textContent = '开始说';
    status.textContent = SR_OK ? '已清空，点话筒重新说。' : '已清空，可以重新写。';
    syncEditor();
  };

  function headingRow(title) {
    const h = el('div', null, { className: 'fx-spr-h' });
    h.append(el('h3', title), wcEl);
    return h;
  }

  function resetToSpeak() {
    if (asr.isActive()) asr.stop('reset');
    phase = 'speak';
    shadowTarget = ''; shadowNatP = shadowBox = shadowToggleBtn = null;
    asr.reset('');
    editor.value = '';
    elapsed = 0; clock.textContent = '';
    steps.children[0].className = 'now';
    steps.children[1].className = '';
    mic.disabled = !SR_OK;
    micT.textContent = '开始说';
    status.textContent = SR_OK ? '再说一段新的：说完直接给你完整纠正。' : '写完点「立刻纠正」。';
    right.replaceChildren(headingRow('你说的'), editor, interimBar, rActs);
    syncEditor();
    (SR_OK ? mic : editor).focus({ preventScroll: true });
  }

  right.replaceChildren(headingRow('你说的'), editor, interimBar, rActs);
  syncEditor();
  box.append(top, left, right);

  function startSpeak() {
    if (!SR_OK) return;
    if (asr.isActive()) { asr.stop('user'); return; }
    if (phase === 'shadow') {
      if (shadowNatP) renderDiffInto(shadowNatP, null, shadowTarget);
      orb?.setMode('listen');
      mic.classList.add('on');
      micT.textContent = '停止复述';
      if (shadowToggleBtn) {
        shadowToggleBtn.classList.add('on');
        shadowToggleBtn.lastChild.textContent = '停止复述';
      }
      asr.start('');
      renderShadowFeedback('', '');
      return;
    }
    editor.readOnly = true;
    t0 = Date.now() - elapsed * 1000;
    orb?.setMode('listen');
    mic.classList.add('on');
    micT.textContent = '暂停';
    asr.start(editor.value.trim());
    clearInterval(timer);
    timer = setInterval(() => {
      elapsed = Math.round((Date.now() - t0) / 1000);
      clock.textContent = `${Math.floor(elapsed / 60)}:${String(elapsed % 60).padStart(2, '0')}`;
    }, 500);
    syncEditor();
  }
  mic.onclick = startSpeak;

  async function submit(said) {
    said = (said || '').trim();
    if (!said) { status.textContent = '没听到内容，点话筒再说一次或直接打字。'; return; }
    mic.disabled = true; sendBtn.disabled = true; clearBtn.hidden = true; editor.readOnly = true;
    box.classList.add('think'); orb?.setMode('think'); status.textContent = 'AI 老师正在逐句纠正……';
    let r;
    // 直接走 round=2（first=null）一次到位给出完整纠正 + 地道法语，不再强迫盲猜重说！
    try { r = await ask('/api/french/speak', { text: said, round: 2, first: null }); } catch (e) { r = { ok: false, why: e.message }; }
    mic.disabled = !SR_OK; editor.readOnly = false; box.classList.remove('think'); orb?.setMode('idle');
    if (!r.ok) {
      status.textContent = `${r.why || '没看成'}。你说的还在右边，可以点「立刻纠正」重试。`;
      syncEditor();
      return;
    }
    synced();
    phase = 'shadow';
    steps.children[0].className = 'done';
    steps.children[1].className = 'now';
    showCorrection(r, said);
  }

  function showCorrection(r, originalSaid) {
    shadowTarget = r.naturel || '';
    const out = [];

    // 1. 先直接把你的具体纠正摆在最上面，每条可点小喇叭直接听正确读音！
    if (r.fautes?.length) {
      out.push(el('h3', `具体纠正 · ${r.fautes.length} 处`));
      const ul = el('ul', null, { className: 'fx-fautes' });
      ul.append(...r.fautes.map(f => {
        const li = el('li');
        const row = el('div', null, { className: 'fx-faute-row' });
        const l = el('p');
        l.append(fr('s', f.faux), el('span', ' → '), fr('b', f.correct));
        row.append(l);
        if (window.speechSynthesis && f.correct) {
          const spf = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk', title: '听这句正确读音' });
          spf.append(ic('spk'), el('span', '听'));
          spf.onclick = () => say(f.correct, spf, 0.92);
          row.append(spf);
        }
        li.append(row, zh('small', f.pourquoi));
        return li;
      }));
      out.push(ul);
    } else {
      out.push(el('p', '这段说得很棒，没挑出明显语法或搭配错误！', { className: 'fx-note good' }));
    }

    // 2. 地道法语示范 + 听 / 慢速 / 跟读复述
    out.push(el('h3', '地道法语示范 · 听完跟着复述一遍'));
    const nat = el('div', null, { className: 'fx-nat' });
    const natP = fr('p', shadowTarget);
    shadowNatP = natP;
    const natBtns = el('div', null, { className: 'fx-nat-btns' });
    const sp = el('button', null, { type: 'button', className: 'fx-tl pri' }); sp.append(ic('spk'), el('span', '听'));
    sp.onclick = () => say(shadowTarget, sp, 0.94);
    const spSlow = el('button', null, { type: 'button', className: 'fx-tl' }); spSlow.append(ic('spk'), el('span', '慢速'));
    spSlow.onclick = () => say(shadowTarget, spSlow, 0.72);
    natBtns.append(sp, spSlow);
    if (SR_OK) {
      const shB = el('button', null, { type: 'button', className: 'fx-tl voice' });
      shB.append(ic('mic'), el('span', '跟读复述'));
      shB.onclick = startSpeak;
      shadowToggleBtn = shB;
      natBtns.append(shB);
    }
    nat.append(natP, natBtns);
    out.push(nat);

    const shBox = el('div', null, { className: 'fx-check fx-sh-box' });
    shBox.hidden = true;
    shadowBox = shBox;
    out.push(shBox);

    if (r.bravo) out.push(zh('p', r.bravo, 'fx-note good'));

    // 折叠保留刚才说的原文，方便前后对照
    if (originalSaid) {
      const det = el('details', null, { className: 'fx-orig' });
      det.append(el('summary', '查看你刚才说的原文'), fr('p', originalSaid));
      out.push(det);
    }

    const acts = el('div', null, { className: 'fx-acts' });
    const b = el('button', null, { type: 'button', className: 'fx-go' }); b.append(ic('ok'), el('span', '今天的法语练完了'));
    b.onclick = () => home();
    const againB = el('button', '再说一段新的', { type: 'button', className: 'fx-tl ghost' });
    againB.onclick = resetToSpeak;
    acts.append(b, againB, el('small', r.logged ? `已记进纠错本 · ${r.fautes.length} 条` : '', { className: 'fx-logged' }));
    out.push(acts);
    right.replaceChildren(...out);
    right.scrollTop = 0;

    mic.disabled = !SR_OK;
    micT.textContent = SR_OK ? '复述地道版' : '练完了';
    clock.textContent = '';
    status.textContent = SR_OK ? '纠正已经出来啦！先听一遍地道说法，再点话筒大声跟读复述一遍记住它。' : '纠正已生成，今天那颗的右半边已经亮了。';
  }

  function leave() { clearInterval(timer); asr.destroy(); window.speechSynthesis?.cancel(); removeEventListener('keydown', keys); home(); }
  const keys = e => { if (!box.isConnected) { asr.destroy(); clearInterval(timer); return removeEventListener('keydown', keys); } if (e.key === 'Escape' && !e.target.closest?.('textarea')) { e.preventDefault(); leave(); } };
  addEventListener('keydown', keys);
  queueMicrotask(() => (SR_OK ? mic : editor).focus({ preventScroll: true }));
  return box;
}
