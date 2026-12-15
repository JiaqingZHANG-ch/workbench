import { el, shown, tidy, minutes, endMin as end, failNote, kindName, openModal, closeModal, ring, postJson, fmtNum } from '../ui.js';
import { doneKey, detail } from '../calendar.js';
import { every, live, onLeave, retryLater } from '../app.js';
import { ymd, load, post, loadLog, kit } from '../plan.js';
import { ico } from '../cards.js';
import { createJellyDay, fmtTime } from '../jelly-day.js';

// 主页（11-28 用户选的「表盘圆环」样子，样稿见 .impeccable/mocks/decision/rings.html）：黑底深灰面板，一屏放下不用滑。
// 左：AI 技能网络球 + 掌握进度；中：今天的时间线（现在 / 下一件）；右：心率、健身、法语、今天的圆环、课程、本周大事、GitHub。
// 小格整块可点，点开弹窗或跳到那一页。数字都从日程、笔记、记录里现算，没有的就写「—」
const NOT_SCHEDULED = '今天还没排，早上的定时任务跑完就有'; // 和后端 NOTHING_TODAY 同一句
const label = t => tidy(shown(t));
// 睡觉行没有结束时间，和日历一样按 30 分钟算；过午夜的行（23:00–00:30）算到今天结束
const secs = () => { const d = new Date(); return d.getHours() * 3600 + d.getMinutes() * 60 + d.getSeconds(); };
const fmt = s => {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), ss = String(s % 60).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
};
// 「18 分钟后」「1 小时 10 分钟后」：下一件的倒计时按分钟说，不跳秒
const dur = s => { const m = Math.max(1, Math.ceil(s / 60)); return m < 60 ? `${m} 分钟后` : `${Math.floor(m / 60)} 小时 ${m % 60} 分钟后`; };
const num = (x, dp = 0) => fmtNum(x, dp, dp); // 8 214、7,5（纯中文界面写点）
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const settled = () => document.body.classList.contains('settled'); // 进页的入场放完了（app.js）：之后重画直接到终态
// 「2026-W48」→ 那周的周一（ISO 周：1 月 4 日所在的周是第 1 周）
const isoMonday = w => { const [y, n] = w.split('-W').map(Number), j4 = new Date(y, 0, 4); return new Date(y, 0, 4 - ((j4.getDay() + 6) % 7) + (n - 1) * 7, 0, 0); };
const NS = 'http://www.w3.org/2000/svg';
const KINDS = ['class', 'must', 'proj', 'flex', 'life'];
const svg = (w, h, inner, cls) => {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', `0 0 ${w} ${h}`);
  s.setAttribute('aria-hidden', 'true');
  if (cls) s.setAttribute('class', cls);
  s.innerHTML = inner;
  return s;
};
// 数字从上次显示的值滚到新值（ease-out 四次方，和圆环同一条曲线）；减少动态、或实时刷新重画时直接跳到
function countTo(node, to, dp = 0) {
  if (settled()) { node._v = to; node.textContent = num(to, dp); return; }
  const from = node._v || 0, t0 = performance.now(), ms = 700;
  node._v = to;
  const step = now => {
    if (node._v !== to) return;
    const t = still() ? 1 : Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 4);
    node.textContent = num(from + (to - from) * e, dp);
    if (t < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}
// shortcut: 三个目标写死（运动 30 分钟、8 000 步、睡 8 小时），以后要能自己改再放进配置

export async function render(root, alive) {
  // 2026-12-05：立刻与日程并行拉取 /api/route，消除「等 today+week → 等 log → 才发 route」的串行瀑布
  const routeReq = load('/api/route');
  let [today, week, weights] = await Promise.all([load('/api/today'), load('/api/week'), load('/api/review/weights')]);
  if (!alive()) return;
  if (!week) { root.append(failNote('日程')); retryLater(); return; }
  let done = new Set();
  const loadDone = async () => { const l = await loadLog(week); if (l) ({ done } = l); };
  await loadDone();
  if (!alive()) return;

  const refresh = async () => {
    const [t, w] = await Promise.all([load('/api/today'), load('/api/week')]);
    if (!alive()) return;
    if (t) today = t;
    if (w) week = w;
    await loadDone();
    if (alive()) drawPlan();
  };
  const { setDone, actions } = kit({ getWeek: () => week, weights: weights || [], after: refresh });
  const shut = () => { const x = el('button', '×', { type: 'button', className: 'x', ariaLabel: '关闭' }); x.onclick = closeModal; return x; };
  const dim = text => el('span', text, { className: 'dw-dim' });

  // 面板（大块，里面有自己的按钮）和小格（整块是一个按钮）。--c 是这块的颜色，图标和标题用它
  const panel = (cls, title, icon, color, href) => {
    const box = el('section', null, { className: 'dp ' + cls }), h = el('div', null, { className: 'dp-h' });
    box.style.setProperty('--c', color);
    const t = el(href ? 'a' : 'h2', null, href ? { href, className: 'dp-t' } : { className: 'dp-t' });
    t.append(ico(icon), el('span', title));
    if (href) t.append(ico('chev'));
    const meta = el('span', null, { className: 'dp-m' }), body = el('div', null, { className: 'dp-b' });
    h.append(t, meta);
    box.append(h, body);
    return { box, meta, body };
  };
  const tile = (cls, title, icon, color, open) => {
    const box = el('button', null, { type: 'button', className: 'dw ' + cls }), h = el('span', null, { className: 'dw-h' });
    box.style.setProperty('--c', color);
    const meta = el('span', null, { className: 'dw-m' }), body = el('span', null, { className: 'dw-b' }), key = el('b', null, { className: 'dw-k' });
    const t = el('span', Array.isArray(title) ? null : title, { className: 'dw-t' }); // [长名, 短名]：矮手机收成一行时用短名
    if (Array.isArray(title)) t.append(el('span', title[0], { className: 'lg' }), el('span', title[1], { className: 'sm' }));
    h.append(ico(icon), t, key, meta); // key：矮手机上小格收成一行入口时只露这一个数（home.css）
    box.append(h, body);
    box.onclick = open;
    return { box, meta, body, key };
  };
  const big = (n, unit, cls = '') => {
    const b = el('span', null, { className: 'dw-big ' + cls }), v = el('b');
    if (typeof n === 'number') countTo(v, n); else v.textContent = n;
    b.append(v);
    if (unit) b.append(el('small', unit));
    return b;
  };

  // ===== 顶栏：左日期时间 · 中双世界果冻时间胶囊 · 右现在/预览安排 =====
  const hd = el('header', null, { className: 'hd' });
  const hdL = el('div', null, { className: 'hd-l' });
  const dDate = el('h1', null, { className: 'hd-date' }), dClock = el('span', null, { className: 'hd-clock' });
  hdL.append(dDate, dClock);
  const dNow = el('span', null, { className: 'hd-pill hd-now', role: 'status' });
  let scrubbing = false;
  const actLabel = m => (m < 8 * 60 + 15 ? '卡昂早公寓' : m < 13 * 60 ? '6B 公交与上课' : m < 16 * 60 + 30 ? 'Basic-Fit 健身' : m < 20 * 60 ? '傍晚写 AI 代码' : m < 22 * 60 + 45 ? '夜公寓练字看书' : '22:45 梦境球');
  const previewAt = (min, isLive) => {
    const wasScrub = scrubbing;
    scrubbing = !isLive;
    dNow.classList.toggle('scrub', scrubbing);
    if (isLive) { if (wasScrub) drawPlan(); return; }
    const rows = today?.rows || [];
    const hit = rows.find(r => minutes(r[0]) <= min && min < end(r));
    const txt = hit ? label(hit[2]) : actLabel(min);
    dNow.replaceChildren(el('i'), el('b', txt), el('span', fmtTime(min) + ' · 点回现在'));
  };
  const jelly = createJellyDay({ onScrub: previewAt });
  dNow.onclick = () => { if (scrubbing) jelly.snapLive(); };
  onLeave(() => jelly.destroy());
  hd.append(hdL, jelly.el, dNow);
  let dateKey = null;
  const drawClock = () => {
    const d = new Date(), p = n => String(n).padStart(2, '0');
    dClock.replaceChildren(`${p(d.getHours())}:${p(d.getMinutes())}`, el('small', ':' + p(d.getSeconds())));
    if (dateKey === ymd(d)) return;
    if (dateKey) refresh();
    dateKey = ymd(d);
    dDate.textContent = `${d.getFullYear()} 年 ${d.getMonth() + 1} 月 ${d.getDate()} 日 · 星期${'日一二三四五六'[d.getDay()]}`;
  };

  // ===== 中间：今天的时间线 =====
  const dayP = panel('dp-day', '今天的计划', 'plan', 'var(--d-cyan)', '#/week');
  const dlist = el('ol', null, { className: 'dl' }), strip = el('div', null, { className: 'dstrip', role: 'img' });
  dlist.addEventListener('pointerleave', () => { if (!scrubbing) jelly.peekMin(null); });
  // 11-29 用户选的样稿 C「日弧」（.impeccable/mockups/plan-dial-v2.html）：上面一道弧是起床到睡觉，小太阳跟着真实时间走，弧上一段一件事（点一下打勾）；
  // 下面的指针指着今天完成了百分之几，打勾时指针和数字一路涨上去。太阳和指针对着看就知道今天的节奏（不说快慢，只画出来）
  const dial = el('div', null, { className: 'dd' }), dialNow = el('b'), dialDay = el('span'), dialN = el('span');
  const dialU = el('div', null, { className: 'dd-u' }), nowL = el('span');
  nowL.append(el('span', '现在'), dialNow);
  dialU.append(nowL, dialDay, dialN);
  const dleg = el('div', null, { className: 'dd-leg' });
  // 手机（12-01 审核：以前手机主页只有日弧和下一件，勾不了）：一根细进度 + 现在和接下来 2 件，每件右边就是勾
  const mBar = el('div', null, { className: 'dm-u' }), mList = el('ol', null, { className: 'dm' });
  dayP.body.append(dial, dialU, dleg, dlist, strip, mBar, mList);
  let curKey = null, live1 = null, dLeft = null; // live1：每秒要改的那几个字（{ el, f }）
  const hm = m => (m >= 60 ? `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}` : `${m} min`);
  const pad2 = n => String(n).padStart(2, '0');
  // 日弧的几何：圆心 (150,164)，半径 124；起床在左端（π），睡觉在右端（2π）
  const CX = 150, CY = 164, RA = 124, RG = 86;
  const pol = (r, a) => `${(CX + r * Math.cos(a)).toFixed(1)} ${(CY + r * Math.sin(a)).toFixed(1)}`;
  const arcP = (r, a1, a2) => `M${pol(r, a1)} A${r} ${r} 0 0 1 ${pol(r, a2)}`; // 最多半圈，大弧标志永远是 0
  let dayAng = null, sunEls = null, shownPct = null, dayShown = null; // shownPct：指针现在指着的百分比，打勾后从这里走到新值
  function moveSun(t) {
    if (!sunEls || !dayAng) return;
    const a = dayAng(t / 60), [x, y] = [CX + RA * Math.cos(a), CY + RA * Math.sin(a)];
    for (const c of [sunEls.sun, sunEls.halo]) { c.setAttribute('cx', x.toFixed(1)); c.setAttribute('cy', y.toFixed(1)); }
    sunEls.passed.setAttribute('d', a > Math.PI + 0.01 ? arcP(RA, Math.PI, a) : '');
    const day = Math.round((a - Math.PI) / Math.PI * 100);
    if (day !== dayShown) { dayShown = day; dialDay.textContent = `今天过了 ${day}%`; } // 只在整数变了才换字，免得翻译每秒重来
    dialNow.textContent = (d => `${pad2(d.getHours())}:${pad2(d.getMinutes())}:${pad2(d.getSeconds())}`)(new Date());
  }
  function needleTo(g, to) {
    // 第一次进页指针从 0 扫到今天的完成度（700ms）；之后打勾从旧值走到新值，实时刷新没变就不动
    const first = shownPct == null, from = first ? (settled() ? to : 0) : shownPct, gauge = g.querySelector('.dd-g'), nd = g.querySelector('.dd-nd'), num = g.querySelector('.dd-p');
    const put = v => {
      shownPct = v;
      const gd = v > 0.5 ? arcP(RG, Math.PI, Math.PI + v / 100 * Math.PI) : '';
      gauge.setAttribute('d', gd);
      nd.setAttribute('transform', `rotate(${(-90 + v * 1.8).toFixed(2)} ${CX} ${CY})`);
      num.textContent = Math.round(v) + '%';
    };
    if (from === to || still()) return put(to);
    const t0 = performance.now(), ms = 700;
    const step = now => {
      if (!g.isConnected) return;
      const k = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - k, 4);
      put(from + (to - from) * e);
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    if (!first && to > from) { // 涨了：在指针上方冒一个「+14%」
      const pop = el('span', `+${Math.round(to - from)}%`, { className: 'dd-pop' });
      dial.append(pop);
      setTimeout(() => pop.remove(), 1300);
    }
  }
  function drawDial(rows, date, t, n, total, day) {
    const wake = minutes(rows[0][0]), last = rows[rows.length - 1];
    const sleep = last[1] ? end(last) : minutes(last[0]), span = Math.max(sleep - wake, 60);
    dayAng = m => Math.PI + Math.min(Math.max((m - wake) / span, 0), 1) * Math.PI;
    let g = `<defs>
      <linearGradient id="dd-gg" x1="0%" y1="100%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#0891B2"/><stop offset="55%" stop-color="#06B6D4"/><stop offset="100%" stop-color="#7C3AED"/>
      </linearGradient>
      <linearGradient id="dd-ng" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#1E293B"/><stop offset="100%" stop-color="#0B0E14"/>
      </linearGradient>
      <radialGradient id="dd-sg" cx="35%" cy="32%" r="65%">
        <stop offset="0%" stop-color="#FFF7D6"/><stop offset="45%" stop-color="#FBBF24"/><stop offset="100%" stop-color="#EA580C"/>
      </radialGradient>
    </defs>`;
    g += `<path d="${arcP(RA, Math.PI, 2 * Math.PI - 0.0001)}" class="dd-tr"/><path class="dd-past"/>`;
    rows.forEach((r, i) => {
      if (!r[1] || minutes(r[0]) >= sleep) return;
      const life = r[3] === 'life', a1 = dayAng(minutes(r[0])) + 0.012, a2 = dayAng(end(r)) - 0.012;
      if (a2 - a1 < 0.01) return;
      const k = KINDS.includes(r[3]) ? r[3] : 'flex', isDone = done.has(doneKey(date, r));
      g += `<path d="${arcP(RA, a1, a2)}" class="dd-s${life ? ' life' : isDone ? '' : ' todo'}" style="--c:var(--d-k-${k})"${life ? '' : ` data-i="${i}"`}/>`;
    });
    const lab = (txt, m) => { const a = dayAng(m), [x, y] = pol(RA + 21, a).split(' ');
      return `<text x="${x}" y="${(+y + 4).toFixed(1)}" class="dd-h" style="text-anchor:${a < Math.PI * 1.2 ? 'end' : a > Math.PI * 1.8 ? 'start' : 'middle'}">${txt}</text>`; };
    // 两端的起床、睡觉写在弧脚下面（写在外侧手机上会被卡片边裁掉）
    const foot = (txt, x) => `<text x="${x}" y="${CY + 24}" class="dd-h" style="text-anchor:middle">${txt}</text>`;
    g += foot(pad2(Math.floor(wake / 60)) + ':' + pad2(wake % 60), CX - RA) + foot(pad2(Math.floor(sleep / 60) % 24) + ':' + pad2(sleep % 60), CX + RA); // 拼进 innerHTML 的只放算出来的数字，不放日程原文
    for (const h of [12, 18]) if (h * 60 > wake + 60 && h * 60 < sleep - 60) g += lab(`${h}:00`, h * 60);
    g += `<circle r="10.5" class="dd-halo"/><circle r="7.5" class="dd-sun" fill="url(#dd-sg)"/>`;
    g += `<path d="${arcP(RG, Math.PI, 2 * Math.PI - 0.0001)}" class="dd-gt"/><path class="dd-g" stroke="url(#dd-gg)"/>`;
    for (let k = 0; k <= 20; k++) { const a = Math.PI + k / 20 * Math.PI, maj = k % 5 === 0; g += `<path d="M${pol(maj ? 68 : 71, a)} L${pol(maj ? 76 : 74.5, a)}" class="dd-tk${maj ? ' big' : ''}"/>`; }
    // 精密腕表指针（含配重尾针 + 红宝石轴心点）
    g += `<g class="dd-nd"><path d="M${CX - 3.6} ${CY + 10} L${CX - 1.2} ${CY - 66} L${CX} ${CY - 70} L${CX + 1.2} ${CY - 66} L${CX + 3.6} ${CY + 10} Z" fill="url(#dd-ng)"/></g><circle cx="${CX}" cy="${CY}" r="7.5" class="dd-nc"/><circle cx="${CX}" cy="${CY}" r="3.1" fill="#FF4D2D"/><circle cx="${CX - 1}" cy="${CY - 1}" r="1.1" fill="#FFF"/>`;
    g += `<text x="${CX}" y="${CY + 50}" class="dd-p"></text>`;
    const s = svg(300, 222, g, 'dd-svg');
    // 弧段只给鼠标点；键盘和读屏走旁边清单的勾（12-01 审核：同一件事 Tab 两遍，弧段焦点看不见）
    s.setAttribute('role', 'img');
    s.removeAttribute('aria-hidden');
    s.setAttribute('aria-label', `完成 ${n} / ${total}`);
    s.querySelectorAll('[data-i]').forEach(p => {
      const r = rows[+p.dataset.i], on = done.has(doneKey(date, r));
      const go = () => { p.style.pointerEvents = 'none'; setDone(day, r, !on).catch(err => { p.style.pointerEvents = ''; alert(err.message); }); };
      p.onclick = go;
      const tip = document.createElementNS(NS, 'title');
      tip.textContent = `${r[0]} ${label(r[2])}`;
      p.append(tip);
    });
    sunEls = { sun: s.querySelector('.dd-sun'), halo: s.querySelector('.dd-halo'), passed: s.querySelector('.dd-past') };
    dial.replaceChildren(s);
    moveSun(t);
    needleTo(s, total ? n / total * 100 : 0);
    dialN.textContent = `完成 ${n} / ${total}`;
    // 图例：每种事一共几小时（睡觉不算）
    const mins = {};
    for (const r of rows) if (!(r === last && !r[1])) mins[r[3]] = (mins[r[3]] || 0) + end(r) - minutes(r[0]);
    dleg.replaceChildren(...['class', 'must', 'proj', 'flex', 'life'].filter(k => mins[k]).map(k => {
      const s = el('span'); s.style.setProperty('--c', `var(--d-k-${k})`); s.append(el('i'), el('span', kindName(k)), el('b', hm(mins[k]))); return s; }));
  }

  function drawPlan() {
    const rows = today ? today.rows : [], date = ymd(new Date()), t = secs();
    live1 = null;
    if (!rows.length) {
      const why = today ? (today.error || NOT_SCHEDULED) : '读不到今天的日程，稍后会自动再试';
      dayP.meta.textContent = '';
      dlist.replaceChildren(el('li', why, { className: 'dl-empty' }));
      [strip, dial, dleg, mBar, mList].forEach(x => x.replaceChildren());
      dialU.hidden = true;
      sunEls = null;
      dNow.replaceChildren(why);
      curKey = null;
      return;
    }
    const work = rows.filter(r => r[3] !== 'life'), n = work.filter(r => done.has(doneKey(date, r))).length;
    dayP.meta.textContent = '';
    dialU.hidden = false;
    const day = week.days.find(x => x.date === date) || { date, head: '' };
    drawDial(rows, date, t, n, work.length, day);
    const cur = rows.find(r => minutes(r[0]) * 60 <= t && t < end(r) * 60);
    const nxt = rows.find(r => minutes(r[0]) * 60 > t), nxt2 = nxt && rows[rows.indexOf(nxt) + 1];
    curKey = cur ? cur[0] + cur[2] : null;
    drawMobile(rows, date, t, n, work.length, day, cur);

    // 顶栏的「现在」：正在做的那件和还剩多久；用户正在拨动果冻胶囊预览时不覆盖
    if (!scrubbing) {
      if (cur) {
        const left = el('span', '还剩 ' + fmt(end(cur) * 60 - t));
        dNow.replaceChildren(el('i'), el('b', label(cur[2])), left);
        dLeft = left;
        live1 = { el: left, f: tt => '还剩 ' + fmt(end(cur) * 60 - tt) };
      } else if (nxt) dNow.replaceChildren(el('i'), el('b', label(nxt[2])), el('span', dur(minutes(nxt[0]) * 60 - t)));
      else dNow.replaceChildren(el('i'), el('b', '今天的都做完了'));
    }

    // 下一件的卡：时间写大，后面跟着再下一件；这两行不在列表里重复
    const card = el('li', null, { className: 'dnext' });
    if (nxt) {
      const a = el('button', null, { type: 'button', className: 'dn-a' });
      a.append(el('b', nxt[0], { className: 'dn-t' }), el('span', label(nxt[2]), { className: 'dn-l' }), el('span', dur(minutes(nxt[0]) * 60 - t), { className: 'dn-in' }));
      a.onclick = () => openModal(detail(day, nxt, { ...actions(), done: done.has(doneKey(date, nxt)) }));
      card.append(a);
      if (nxt2) {
        const b = el('button', null, { type: 'button', className: 'dn-b' });
        b.style.setProperty('--c', `var(--d-k-${nxt2[3]})`);
        b.append(el('i'), el('b', nxt2[0]), el('span', label(nxt2[2])));
        b.onclick = () => openModal(detail(day, nxt2, { ...actions(), done: done.has(doneKey(date, nxt2)) }));
        card.append(b);
      }
    } else card.append(el('span', '今天的都做完了', { className: 'dn-l' }));

    const items = [];
    let placed = false;
    const placeNow = () => {
      if (placed) return;
      placed = true;
      const now = el('li', null, { className: 'dl-now' });
      now.append(el('span', `${String(Math.floor(t / 3600)).padStart(2, '0')}:${String(Math.floor(t % 3600 / 60)).padStart(2, '0')}`), el('b', '现在'));
      items.push(now, card);
    };
    for (const r of rows) {
      if (!placed && minutes(r[0]) * 60 > t) placeNow();
      if (r === nxt || r === nxt2) continue;
      const isDone = done.has(doneKey(date, r)), life = r[3] === 'life', isNow = r === cur, past = end(r) * 60 <= t;
      const li = el('li', null, { className: 'dl-r' + (isDone ? ' done' : '') + (isNow ? ' now' : '') + (past && !isNow ? ' past' : '') + (life ? ' life' : '') });
      li.style.setProperty('--c', `var(--d-k-${r[3]})`);
      const open = el('button', null, { type: 'button', className: 'dl-l' });
      open.append(el('span', r[0], { className: 'dl-t' }), el('i'), el('b', label(r[2])));
      open.onclick = () => openModal(detail(day, r, { ...actions(), done: done.has(doneKey(date, r)) }));
      li.addEventListener('pointerenter', () => { if (!scrubbing) jelly.peekMin(minutes(r[0])); });
      li.append(open);
      if (isNow) {
        const left = el('small', '还剩 ' + fmt(end(r) * 60 - t), { className: 'dl-left' });
        li.style.setProperty('--pf', (t - minutes(r[0]) * 60) / ((end(r) - minutes(r[0])) * 60));
        li.append(left);
        live1 = { el: left, f: tt => '还剩 ' + fmt(end(r) * 60 - tt), li: r };
      }
      if (!life) {
        const chk = el('button', null, { type: 'button', className: 'dl-ck', ariaLabel: (isDone ? '撤销完成：' : '标记完成：') + label(r[2]), ariaPressed: String(isDone) });
        chk.append(ico('ok'));
        chk.onclick = () => { chk.disabled = true; setDone(day, r, !isDone).catch(err => { chk.disabled = false; alert(err.message); }); };
        li.append(chk);
      }
      items.push(li);
    }
    placeNow();
    dlist.replaceChildren(...items);
    // 列表放不下就滚到「现在」那行，上面留一件做完的（12-01 审核：以前超出的直接裁掉）
    const nowLi = dlist.querySelector('.dl-now');
    if (nowLi) dlist.scrollTop = Math.max(0, nowLi.offsetTop - (nowLi.previousElementSibling?.offsetHeight || 0) - 4);

    // 手机上列表收起来，换成一根 06–23 点的条：每件事一段，颜色按类型，白线是现在
    const A = 360, B = 1380, x = m => Math.max(0, Math.min(100, 100 * (m - A) / (B - A)));
    const segs = rows.map(r => {
      const s = el('i', null, { className: 'ds-s' + (done.has(doneKey(date, r)) ? ' done' : '') + (r === cur ? ' now' : '') });
      s.style.setProperty('--c', `var(--d-k-${r[3]})`);
      s.style.left = x(minutes(r[0])) + '%';
      s.style.width = Math.max(0.6, x(end(r)) - x(minutes(r[0])) - 0.4) + '%';
      return s;
    });
    const mark = el('b', null, { className: 'ds-now' });
    mark.style.left = x(t / 60) + '%';
    const bar = el('span', null, { className: 'ds-bar' }), ticks = el('span', null, { className: 'ds-ticks' });
    bar.append(...segs, mark);
    ticks.append(...['06:00', '12:00', '18:00', '23:00'].map(s => el('span', s)));
    strip.replaceChildren(bar, ticks);
    strip.setAttribute('aria-label', `完成 ${n} / ${work.length}`);
  }

  function drawMobile(rows, date, t, n, total, day, cur) {
    const bar = el('i'), fill = el('b');
    fill.style.width = (total ? n / total * 100 : 0) + '%';
    bar.append(fill);
    const cnt = el('span'), all = el('a', null, { href: '#/week', className: 'dm-all' });
    cnt.append(el('b', `${n} / ${total}`), ' ', el('span', '件做完'));
    all.append(el('span', '全部'), ' →');
    mBar.replaceChildren(cnt, bar, all);
    const work = rows.filter(r => r[3] !== 'life');
    const upcoming = work.filter(r => r === cur || minutes(r[0]) * 60 > t);
    const pendingPast = work.filter(r => r !== cur && minutes(r[0]) * 60 <= t && !done.has(doneKey(date, r)));
    // 优先展示「现在 + 接下来」；不足 3 条时（如傍晚/晚间）自动补入今天前面还没打勾的事项，避免明明未做完却显示空卡
    const pick = [...upcoming, ...pendingPast.reverse()].slice(0, 3);
    if (!pick.length) { mList.replaceChildren(el('li', n === total && total > 0 ? '今天的都做完了' : '今天还没有安排事项', { className: 'dm-empty' })); return; }
    mList.replaceChildren(...pick.map(r => {
      const isDone = done.has(doneKey(date, r)), overdue = r !== cur && minutes(r[0]) * 60 <= t && !isDone;
      const li = el('li', null, { className: 'dm-r' + (isDone ? ' done' : '') + (r === cur ? ' now' : '') + (overdue ? ' overdue' : '') });
      li.style.setProperty('--c', `var(--d-k-${r[3]})`);
      const open = el('button', null, { type: 'button', className: 'dm-l' });
      open.append(el('span', r[0], { className: 'dm-t' }), el('b', label(r[2])), ...(r === cur ? [el('small', '现在')] : overdue ? [el('small', '未勾', { className: 'dm-late' })] : []));
      open.onclick = () => openModal(detail(day, r, { ...actions(), done: isDone }));
      const chk = el('button', null, { type: 'button', className: 'dm-ck', ariaLabel: (isDone ? '撤销完成：' : '标记完成：') + label(r[2]), ariaPressed: String(isDone) });
      chk.append(ico('ok'));
      chk.onclick = () => { chk.disabled = true; setDone(day, r, !isDone).catch(err => { chk.disabled = false; alert(err.message); }); };
      li.append(open, chk);
      return li;
    }));
  }

  // 每秒只改「还剩」那几个字和钟；现在这件换了（到点了）才整张重画，免得按钮在手底下被换掉
  function tick() {
    drawClock();
    if (dial.isConnected) moveSun(secs());
    const rows = today ? today.rows : [], t = secs();
    const cur = rows.find(r => minutes(r[0]) * 60 <= t && t < end(r) * 60);
    if ((cur ? cur[0] + cur[2] : null) !== curKey) return drawPlan();
    if (live1) live1.el.textContent = live1.f(t);
    if (cur && dLeft) dLeft.textContent = '还剩 ' + fmt(end(cur) * 60 - t);
  }

  // ===== 左边：8 周路线卡（只吃 /api/route）=====
  // 11-28 用户选了 B 版（样稿 .impeccable/mockups/ai-route-card.html）：双圆环（整条路线 / 本周）+ 知识网 + 五条线 + 反馈 + 下一步
  const aiP = panel('dp-ai', 'AI 学习路线', 'spark', 'var(--d-violet)', '#/learn');
  const aiTop = el('div', null, { className: 'ai-top' }), aiNet = el('a', null, { className: 'ai-net', href: '#/learn' });
  const aiThr = el('div', null, { className: 'ai-thr' }), aiFb = el('ul', null, { className: 'ai-fb' });
  const aiNext = el('a', null, { className: 'ai-next' });
  aiP.body.append(aiTop, aiNet, aiThr, aiFb, aiNext);
  let aiRetry = false;
  const dot = k => el('i', null, { className: 'kd k-' + k });
  const isLc = s => s.kind === 'iv' && /-lc$/.test(s.id); // 刷题单算一条线，不进网
  const EVAL = /^(w3-eval|pj03-2|w5-judge|pj05-2|w5-tech|w8-fix|pj08-1|p9)$/, LORA = /^(w6-lora|pj06-4|w6-zh|p15|v06)$/;
  // 网上 10 个点：每个点认路线里的哪几步（一周一个点，评测和 LoRA 单拎出来）；坐标在 336×196 里
  const NODES = [
    ['LLM · JSON', s => s.week === 1, 26, 30], ['Transformer', s => s.week === 2, 104, 24], ['RAG', s => s.week === 3 && !EVAL.test(s.id), 186, 34],
    ['Eval', s => EVAL.test(s.id), 290, 34], ['Agent · MCP', s => s.week === 4, 146, 92], ['Guardrails', s => s.week === 5 && !EVAL.test(s.id), 250, 100],
    ['RAG+', s => s.week === 6 && !LORA.test(s.id), 62, 98], ['LoRA', s => LORA.test(s.id), 24, 154], ['Deploy', s => s.week === 7, 146, 158],
    ['Demo', s => s.week === 8 && !EVAL.test(s.id), 300, 156]];
  const EDGES = [[0, 1], [1, 2], [2, 3], [1, 4], [2, 4], [3, 5], [4, 5], [2, 6], [4, 6], [6, 7], [1, 7], [5, 8], [6, 8], [8, 9], [3, 9]]; // 先学谁才好学谁
  // 环（11-30 动效整理）：进页时从 12 点顺时针扫到位一次（--F 是扫的长度，见 home.css .arc-in），之后静止；满了就是一整圈，不另加光。
  // dl = 晚多少毫秒开始扫（双环错开），false = 不扫（知识网上的小圈）
  const arc = (r, w, p, c, track, dl = 150) => { const L = 2 * Math.PI * r, F = L * Math.min(p, 1);
    return `<circle r="${r}" fill="none" stroke="${track}" stroke-width="${w}"/>` + (p > 0 ? `<circle r="${r}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-dasharray="${F.toFixed(1)} ${L.toFixed(1)}" transform="rotate(-90)"`
      + (dl === false ? '' : ` class="arc-in" style="--F:${F.toFixed(1)};--dl:${dl}ms"`) + '/>' : ''); };
  const FB_ICO = { up: '<path d="M4 16l6-6 4 4 6-7"/>', hard: '<circle cx="12" cy="12" r="8"/><path d="M12 8v5M12 16h0"/>', eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>' };
  const fbRow = (k, b, rest) => { const li = el('li', null, { className: 'fb-' + k });
    li.append(svg(24, 24, FB_ICO[k], 'fb-i'), el('span', null)); li.lastChild.append(el('b', b), ...(rest ? [el('span', rest)] : [])); return li; };
  function drawAI(rt) {
    if (!rt || rt.error) { // 读不到：清掉旧内容免得新旧混着，一分钟后整页重试一次
      [aiNet, aiThr, aiFb, aiNext].forEach(x => x.replaceChildren()); aiNext.removeAttribute('href');
      aiTop.replaceChildren(dim(rt ? '学习路线读不懂：' + rt.error : '读不到学习路线，稍后会自动再试'));
      if (!rt && !aiRetry) { aiRetry = true; every(async () => { const r = await load('/api/route'); if (alive() && r) drawAI(r); }, 60000); }
      return;
    }
    const w = rt.week && rt.weeks.find(x => x.n === rt.week), n = rt.next;
    const all = rt.total ? rt.done / rt.total : 0, wk = w && w.total ? w.done / w.total : 0;
    // ① 双圆环：外圈整条路线，内圈本周
    const rg = el('div', null, { className: 'ai-rg' });
    const rs = svg(150, 150, `<g transform="translate(75 75)">${arc(64, 11, all, '#7C3AED', '#F0EBFF')}${arc(46, 11, wk, '#A78BFA', '#F1F1F4', 260)}</g>`, 'ai-rs');
    rg.append(rs, el('b', Math.round(100 * all) + '%'), el('small', '整条路线'));
    const side = el('div', null, { className: 'ai-side' });
    if (w) {
      side.append(el('span', `第 ${w.n} 周`, { className: 'ai-k' }), el('b', Math.round(100 * wk) + '%', { className: 'ai-wp' }),
        el('p', w.goal, { className: 'ai-goal' }));
      const leg = el('div', null, { className: 'ai-leg' });
      leg.append(el('span', '整条路线', { className: 'lg-all' }), el('span', '本周', { className: 'lg-wk' }));
      side.append(leg);
    } else side.append(el('b', rt.stuck ? '后面的课还没写好' : '8 周走完了', { className: 'ai-big' }));
    aiTop.replaceChildren(rg, side);
    // ② 知识网：光学微光拓扑 + 当前节点呼吸环 + 已连通路径流光微粒
    const pc = NODES.map(([, f]) => { const xs = rt.steps.filter(s => !isLc(s) && f(s)); return xs.length ? xs.filter(s => s.done).length / xs.length : 0; });
    const cur = n ? NODES.findIndex(([, f]) => !isLc(n) && f(n)) : -1;
    let g = `<defs><linearGradient id="ai-eg" x1="0%" y1="0%" x2="100%" y2="0%"><stop offset="0%" stop-color="#7C3AED"/><stop offset="100%" stop-color="#0891B2"/></linearGradient></defs>`;
    g += EDGES.map(([a, b], ei) => {
      const on = pc[a] > 0 && pc[b] > 0;
      const pId = `ai-p${ei}`;
      const line = `<path id="${pId}" d="M${NODES[a][2]} ${NODES[a][3]} L${NODES[b][2]} ${NODES[b][3]}" class="${on ? 'e on' : 'e'}"${on ? ' stroke="url(#ai-eg)"' : ''}/>`;
      const spark = on && !still() ? `<circle r="2.1" class="ai-sp"><animateMotion dur="${(2.6 + (ei % 3) * 0.6).toFixed(1)}s" repeatCount="indefinite"><mpath href="#${pId}"/></animateMotion></circle>` : '';
      return line + spark;
    }).join('');
    g += NODES.map(([l, , x, y], i) => { const c = i === cur, r = c ? 17 : 13, p = Math.round(100 * pc[i]);
      const halo = c ? `<circle r="${r + 5}" class="ai-cur-h"/>` : '';
      return `<g transform="translate(${x} ${y})" class="${c ? 'nd cur' : 'nd'}">${halo}<circle r="${r}" class="nb"/>${arc(r, c ? 4 : 3, pc[i], '#7C3AED', c ? '#E9E0FF' : '#ECECF0', false)}` +
        `<text class="np" y="3.5">${p ? p + '%' : i + 1}</text><text class="nl" y="${r + 13}">${l}</text></g>`; }).join('');
    aiNet.replaceChildren(svg(336, 196, g, 'ai-ns'));
    aiNet.setAttribute('aria-label', '知识网');
    // ③ 五条线（对齐 12-04 精简底层路线：编码 / 底层视频 / 原理 / 工作台实战 / 法语面试）
    const cnt = f => { const xs = rt.steps.filter(f); return [xs.filter(s => s.done).length, xs.length]; };
    const isVid = s => s.kind === 'wf' && /^v\d+$/.test(s.id);
    const TH = [['Python', [rt.code.passed, rt.code.total]], ['底层视频', cnt(isVid)], ['理论', cnt(s => s.kind === 'ai')], ['项目实战', cnt(s => s.kind === 'wf' && !isVid(s))], ['面试', cnt(s => s.kind === 'iv' && !isLc(s))]];
    aiThr.replaceChildren(...TH.map(([l, [d, t]], i) => { const r = el('div', null, { className: 'ai-t1' }), b = el('span', null, { className: 'ai-tb' }), f = el('i', null, { className: 'grow-x' });
      f.style.width = (t ? 100 * d / t : 0) + '%'; // 宽度直接是终值，长出来靠 transform（style.css .grow-x），不动 width
      f.style.setProperty('--j', i);
      b.append(f); r.append(el('span', l), b, el('em', `${d} / ${t}`));
      return r; }));
    // ④ 反馈：只说做到了什么、哪里老错，不说落后
    const fb = rt.feedback || {};
    aiFb.replaceChildren(...[
      fb.ahead ? fbRow('up', `开课前已经做了 ${fb.ahead} 步`) : w ? fbRow('up', `这周做了 ${w.done} / ${w.total} 步`) : null,
      fb.hard?.length ? fbRow('hard', '第一次猜错多的课', fb.hard.slice(0, 3).map(x => x.title.split('：')[0]).join(' · ')) : null,
      fb.passed ? fbRow('eye', `过关 ${fb.passed} 课，看过答案的 ${fb.peeked} 课`) : null].filter(Boolean));
    // ⑤ 下一步
    aiNext.href = n ? n.href || '#/learn' : '#/learn';
    aiNext.replaceChildren(...(n ? [el('span', '下一步', { className: 'ai-k' }), dot(n.kind), el('span', n.title, { className: 'ai-nl' }), (e => (e.append(el('span', '分')), e))(el('em', n.min + ' ', { className: 'ai-m' })), el('b', '→', { className: 'ai-ar' })]
      : [el('span', '去学习 →', { className: 'ai-nl' })]));
  }

  // ===== 右边小格 =====
  // 本周大事 / GitHub AI 前十：一周整理一次（用你的 API key），存在 Obsidian「04-AI学习/每周AI动态」；主页只露第一条，点开看全部
  let wkState = null;
  const para = (lbl, text) => [el('span', lbl, { className: 'lbl' }), el('p', text)];
  const link = (href, text) => el('a', text, { href, target: '_blank', rel: 'noopener', className: 'wk-a' });
  const host = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return u; } };
  const backTo = kind => { const b = el('button', '← 返回列表', { type: 'button', className: 'btn ghost back' }); b.onclick = () => openList(kind); return b; };
  const newsModal = n => openModal([shut(), backTo('news'), el('h3', n.title), el('div', n.date, { className: 'tm' }),
    ...para('发生了什么', n.what), ...para('为什么重要', n.why), ...para('对学 AI 的人意味着什么', n.meaning),
    el('span', '来源', { className: 'lbl' }), ...n.sources.filter(u => /^https?:\/\//i.test(u)).map(u => link(u, host(u)))]);
  const repoModal = (g, i) => openModal([shut(), backTo('github'), el('h3', `${i}. ${g.repo}`),
    el('div', `本周 +${g.stars_week.toLocaleString()} ★${g.lang ? ' · ' + g.lang : ''}`, { className: 'tm' }),
    ...para('拿来干嘛', g.what), ...para('适合谁', g.who), ...para('为什么这周火', g.why_hot), ...para('怎么上手', g.start),
    link(g.url, '在 GitHub 上看 →')]);
  const TITLE = { news: '本周大事', github: 'GitHub AI 前十' };
  const wkData = () => wkState && (wkState.data || wkState.previous);
  const wkNote = s => {
    if (!s) return '读不到本周 AI 动态，稍后会自动再试';
    const old = !s.data && s.previous ? `先看上一周（${s.previous.week}）的。` : '';
    return { ready: '', working: '本周的还在整理，约 1 分钟。' + old, error: '本周的没整理出来：' + s.error + '。' + old, none: old }[s.state] || '';
  };
  const items = kind => { const d = wkData(); return (d && d[kind] && d[kind].items) || []; };
  const partError = kind => { const d = wkData(); return d && d[kind] && d[kind].error; };
  function openList(kind) {
    const ol = el('ol', null, { className: 'wk-list' });
    ol.append(...(items(kind).length ? items(kind).map((x, i) => {
      const b = el('button', null, { type: 'button', className: 'wk-row' });
      if (kind === 'news') { b.append(el('b', x.title), el('small', x.date)); b.onclick = () => newsModal(x); }
      else { b.append(el('i', String(i + 1)), el('b', x.repo), el('small', `+${x.stars_week.toLocaleString()} ★ · ${x.summary}`)); b.onclick = () => repoModal(x, i + 1); }
      const li = el('li'); li.append(b); return li;
    }) : [el('li', partError(kind) ? '没整理出来：' + partError(kind) : '还没有', { className: 'empty' })]));
    const redo = el('button', '重新整理', { type: 'button', className: 'btn ghost' });
    redo.disabled = !!wkState && wkState.state === 'working';
    redo.onclick = async () => {
      if (!confirm('重新整理会再花一次 API 额度（几美分），确定吗？')) return;
      redo.disabled = true;
      try { await post('/api/weekly/refresh', {}); drawWeekly(await load('/api/weekly')); closeModal(); } catch (err) { alert(err.message); redo.disabled = false; }
    };
    const note = wkNote(wkState), box = el('div', null, { className: 'wkview' });
    box.append(el('h3', TITLE[kind]), ...(note ? [el('p', note, { className: 'note' })] : []), ol, redo);
    openModal([shut(), box]);
  }
  const newsW = tile('dw-news', '新闻', 'news', 'var(--d-red)', () => openList('news'));
  const ghW = tile('dw-gh', 'GitHub 榜', 'gh', 'var(--d-amber)', () => openList('github'));
  function drawWeekly(s) {
    wkState = s;
    const note = wkNote(s), news = items('news'), gh = items('github');
    const empty = kind => dim(partError(kind) ? '没整理出来，点开看原因' : note || '还没有');
    const d = wkData();
    newsW.meta.textContent = ghW.meta.textContent = d ? d.week.replace(/^\d+-W/, 'S') : '';
    if (news.length) { // 一周七天每天几条（周一开头），旁边总数，下面头条
      const mon = new Date(d.week ? isoMonday(d.week) : Date.now()), cnt = Array(7).fill(0);
      for (const x of news) { const k = Math.round((new Date(x.date + 'T12:00') - mon) / 864e5); if (k >= 0 && k < 7) cnt[k]++; }
      const mx = Math.max(1, ...cnt), days = el('span', null, { className: 'nw-days', role: 'img', ariaLabel: cnt.join(' · ') });
      days.append(...cnt.map((c, i) => { const b = el('i', null, { className: 'grow-y' + (c ? '' : ' zero') }); b.style.setProperty('--j', i); b.style.height = (c ? Math.max(25, 100 * c / mx) : 10) + '%'; return b; }));
      const top = el('span', null, { className: 'nw-top' }); top.append(days, big(news.length, '条新闻'));
      newsW.body.replaceChildren(top, el('span', news[0].title, { className: 'dw-prev' }));
    } else newsW.body.replaceChildren(empty('news'));
    newsW.key.textContent = news.length ? String(news.length) : '';
    ghW.key.textContent = gh.length ? '+' + num(gh[0].stars_week / 1000, 1) + 'k' : '';
    if (gh.length) { // 本周涨星前三：名字 + 星数 + 一根按星数比例的细条
      const top = Math.max(...gh.slice(0, 3).map(x => x.stars_week));
      ghW.body.replaceChildren(...gh.slice(0, 3).map((x, i) => {
        const r = el('span', null, { className: 'gh-r' + (i ? '' : ' on') }), b = el('i', null, { className: 'grow-x' });
        b.style.setProperty('--j', i);
        b.style.width = (100 * x.stars_week / top) + '%';
        r.append(el('span', x.repo.split('/')[1], { className: 'gh-n' }), el('b', '+' + num(x.stars_week / 1000, 1) + 'k'), b);
        return r;
      }));
    } else ghW.body.replaceChildren(empty('github'));
    for (const [w, xs] of [[newsW, news], [ghW, gh]]) if (xs.length && note) w.body.append(dim(note));
  }

  // 法语（11-30 用户定）：小格 = 今天还有几张开口卡片 + 最常错的三条 + 最近 7 天每天错几个；点进 #/french 练
  let frStats = null, frDay = null;
  const frW = tile('dw-fr', ['法语每日练习', '法语'], 'fr', 'var(--d-amber)', () => { location.hash = '#/french'; });
  const frNum = x => fmtNum(x);
  function drawFrench() {
    frW.key.textContent = '';
    if (!frStats) return frW.body.replaceChildren(dim('读不到纠错本，稍后会自动再试'));
    const s = frStats.stats, n = frDay ? frDay.cards.length : 0, done = frDay ? frDay.done : 0;
    frW.meta.textContent = frDay ? (n ? `约 ${frDay.minutes} 分钟` : '今天的卡片做完了') : '';
    frW.key.textContent = String(n);
    const left = el('span', null, { className: 'fr-l' });
    // 圆环：今天的卡片做了几成
    const rg = el('span', null, { className: 'fr-rg' });
    rg.append(svg(60, 60, `<g transform="translate(30 30)">${arc(24, 7, n + done ? done / (n + done) : 0, 'var(--d-amber)', '#FCEBD2')}</g>`), el('b', String(n)));
    left.append(el('b', n ? '张卡片要练' : '今天做完了', { className: 'fr-k' }), el('span', frDay && frDay.spoke ? `今天说了 ${frDay.spoke} 个法语词` : '还没开口说法语', { className: 'dw-dim' }));
    if (s.rate7 != null) {
      const r = el('span', null, { className: 'fr-rate' });
      r.append(el('b', frNum(s.rate7)), el('span', '个错 / 100 词'));
      left.append(r);
      if (s.rate7_prev != null) {
        const d = Math.round((s.rate7 - s.rate7_prev) * 10) / 10;
        left.append(el('span', d < 0 ? `比前 7 天少 ${frNum(-d)}` : d > 0 ? `比前 7 天多 ${frNum(d)}` : '和前 7 天一样', { className: 'fr-dl ' + (d < 0 ? 'down' : d > 0 ? 'up' : '') }));
      }
    }
    // 右：最常错的三条规则，条的长短 = 一共错了几次（规则名本来就是法语，不翻）
    const topR = [...s.rules].sort((a, b) => b.total - a.total).slice(0, 3), mx = Math.max(1, ...topR.map(r => r.total));
    const list = el('span', null, { className: 'fr-top3' });
    list.append(...topR.map((r, i) => {
      const row = el('span', null, { className: 'fr-r' }), tr = el('span', null, { className: 'fr-tr' }), f = el('i', null, { className: 'grow-x' });
      row.dataset.noI18n = '';
      f.style.width = (100 * r.total / mx) + '%';
      f.style.setProperty('--j', i + 3); // 接在柱子后面长
      tr.append(f);
      row.append(el('span', r.fr, { className: 'fr-name' }), el('em', '×' + r.total), tr);
      return row;
    }));
    // 最近 7 天每天错几个：进页时从左到右依次长出来，今天那根最后长、深色、日期加粗（静态高亮，不再有光往上冒）
    const dd = (frStats.daily || []).slice(-7), dm = Math.max(1, ...dd.map(x => x.fautes));
    const bars = el('span', null, { className: 'fr-days', role: 'img', ariaLabel: dd.map(x => x.fautes).join(' · ') });
    bars.append(...dd.map((x, i) => { const last = i === dd.length - 1, c = el('span', null, { className: last ? 'on' : '' }), b = el('i', null, { className: 'grow-y' + (last ? ' on' : '') + (x.fautes ? '' : ' zero') });
      b.style.setProperty('--j', i);
      b.style.height = (x.fautes ? Math.max(8, 100 * x.fautes / dm) : 6) + '%'; c.append(b, el('small', x.date.slice(8))); return c; }));
    const topRow = el('span', null, { className: 'fr-row' }); topRow.append(rg, left, bars);
    frW.body.replaceChildren(topRow, list);
  }

  // 健身一格：本周几次 + 最近 8 周的小柱子（11-28 用户取消了 Apple Watch 数据，心率、圆环两格一起去掉）
  const gymW = tile('dw-gym', '健身', 'bars', 'var(--d-red)', () => { location.hash = '#/gym'; });
  // 11-28 样稿：左边六个部位的雷达（最近 4 周每个部位练了几组），右边本周几次的圆环 + 最近 8 周柱子，下面是下一次练什么
  const PARTS = [['胸', ['chest']], ['背', ['back']], ['肩', ['front_delts', 'side_delts', 'rear_delts']], ['手臂', ['biceps', 'brachialis', 'forearms', 'triceps']],
    ['腹', ['abs', 'obliques']], ['腿', ['quads', 'hamstrings', 'glutes', 'calves']]];
  function nextGym() { // 日程里今天之后（或今天还没开始的）第一格健身
    const now = ymd(new Date()), t = secs() / 60;
    for (const d of week.days || []) for (const r of d.rows || []) {
      if (!/^健身/.test(r[2]) || d.date < now || (d.date === now && minutes(r[0]) <= t)) continue;
      return { when: `${d.date.slice(8)}/${d.date.slice(5, 7)} ${r[0]}`, what: label(r[2]).replace(/^健身[：:]\s*/, '') };
    }
    return null;
  }
  // 11-29 喝水：小格整块是一个按钮，按钮里不能再套按钮，所以「+」是叠在健身格右上角的另一个按钮（同一个 grid-area）
  const waterB = el('button', null, { type: 'button', className: 'hg-water', hidden: true, ariaLabel: '喝了一瓶水' });
  const Lt = ml => String(Math.round(ml / 100) / 10);
  let gbody = null;
  function drawWater(text) {
    const w = gbody?.goal && gbody.rings?.water;
    waterB.hidden = !w;
    if (w) waterB.replaceChildren(...(text ? [el('span', text)] : [el('span', Lt(w.value)), el('small', ` / ${Lt(w.target)}`), ' L']), el('b', '+')); // 手机上只留「1.5 L」
  }
  waterB.onclick = async () => {
    waterB.disabled = true;
    const r = await postJson('/api/body/water').catch(() => null);
    if (r?.ok && gbody) { gbody.rings.water.value = (await r.json()).ml; drawWater(); } else { drawWater('没记上'); setTimeout(() => drawWater(), 2500); }
    waterB.disabled = false;
  };
  function drawBody(p, nx, vol, bd) {
    gymW.meta.textContent = '';
    gymW.key.textContent = nx?.week ? `${nx.week.done}/${nx.week.n}` : '';
    gbody = bd;
    drawWater();
    const g = p.gym || [], wk = (nx && nx.week) || null;
    const sum = ms => ms.reduce((a, m) => a + ((vol && vol[m]) || 0), 0), v = PARTS.map(([, ms]) => sum(ms)), mx = Math.max(1, ...v);
    const rad = el('span', null, { className: 'hg-rad', role: 'img', ariaLabel: PARTS.map(([l], i) => `${l} ${v[i]}`).join(' · ') });
    const pt = (i, s) => { const a = i / 6 * 2 * Math.PI - Math.PI / 2; return [(75 + 44 * s * Math.cos(a)).toFixed(1), (65 + 44 * s * Math.sin(a)).toFixed(1)]; };
    let s = [0.34, 0.67, 1].map(k => `<polygon points="${PARTS.map((_, i) => pt(i, k).join(',')).join(' ')}" class="hg-grid${k === 1 ? ' out' : ''}"/>`).join('');
    s += PARTS.map((_, i) => `<line x1="75" y1="65" x2="${pt(i, 1)[0]}" y2="${pt(i, 1)[1]}" class="hg-grid"/>`).join('');
    s += `<polygon points="${v.map((x, i) => pt(i, Math.max(x / mx, 0.05)).join(',')).join(' ')}" class="hg-area"/>`;
    s += v.map((x, i) => `<circle cx="${pt(i, Math.max(x / mx, 0.05))[0]}" cy="${pt(i, Math.max(x / mx, 0.05))[1]}" r="2.6" class="hg-pt${x ? '' : ' zero'}"/>`).join('');
    rad.append(svg(150, 130, s));
    // 部位名用 HTML 放在雷达外圈，翻译才走得到（SVG 里的字不翻）
    rad.append(...PARTS.map(([l], i) => { const [x, y] = pt(i, 1.36), t = el('span', l, { className: 'hg-l' + (v[i] ? '' : ' zero') }); t.style.left = (x / 150 * 100) + '%'; t.style.top = (y / 130 * 100) + '%'; return t; }));
    const side = el('span', null, { className: 'hg-side' });
    if (wk) {
      const rg = el('span', null, { className: 'hg-rg' });
      rg.append(svg(52, 52, `<g transform="translate(26 26)">${arc(21, 6, wk.n ? wk.done / wk.n : 0, 'var(--d-red)', '#FFE1E6')}</g>`), el('b', `${wk.done}/${wk.n}`));
      const t = el('span', null, { className: 'hg-rt' }); t.append(el('b', '次训练'), el('small', '本周'));
      const row = el('span', null, { className: 'hg-row' }); row.append(rg, t); side.append(row);
    }
    if (bd?.goal) { // 11-29 减脂目标：已减 x / 10–15 kg，一根细条
      const g = bd.goal, gl = el('span', null, { className: 'hg-goal' }), t = el('span', null, { className: 'hg-gt' }), bar = el('i'), f = el('b', null, { className: 'grow-x' });
      t.append(el('span', bd.lost < 0 ? '多了' : '已减'), el('b', fmtNum(Math.abs(bd.lost))), ` / ${g.target_lo === g.target_hi ? '' : fmtNum(g.start_kg - g.target_hi) + '–'}${fmtNum(g.start_kg - g.target_lo)} kg`);
      f.style.width = bd.progress * 100 + '%';
      bar.append(f);
      gl.append(t, bar);
      side.append(gl);
    }
    const top = Math.max(1, ...g.map(x => x.n)), bars = el('span', null, { className: 'sp-bars', role: 'img', ariaLabel: g.map(x => x.n).join(' · ') });
    bars.append(...g.map((x, i) => { const b = el('i', null, { className: 'grow-y' + (i === g.length - 1 ? ' on' : '') + (x.n ? '' : ' zero') }); b.style.setProperty('--j', i); b.style.height = (x.n ? Math.max(20, 100 * x.n / top) : 12) + '%'; return b; }));
    side.append(bars, el('span', '最近 8 周', { className: 'dw-dim' }));
    const main = el('span', null, { className: 'hg-main' }); main.append(rad, side);
    const nxt = nextGym(), pill = el('span', null, { className: 'hg-next' });
    if (nxt) pill.append(el('span', '下一次', { className: 'hg-k' }), el('b', nxt.what), el('em', nxt.when));
    gymW.body.replaceChildren(main, ...(nxt ? [pill] : []));
  }

  // 课程：每门课复习清单做了几章，一根条
  const courseW = tile('dw-course', '课程', 'course', 'var(--d-teal)', () => { location.hash = '#/review'; });
  function drawCourses(list) {
    if (!list) return courseW.body.replaceChildren(dim('读不到复习清单，稍后会自动再试'));
    const all = list.filter(c => c.total), a = all.reduce((s, c) => s + c.done, 0), b = all.reduce((s, c) => s + c.total, 0);
    courseW.meta.textContent = courseW.key.textContent = `${a}/${b}`;
    // 11-28 样稿：按课程权重排，每门课一行小方块，一格 = 复习清单里的一项，做完的填色；最重要的课名加粗
    const wt = Object.fromEntries((weights || []).map(w => [w.name, w.weight]));
    const sorted = [...all].sort((x, y) => (wt[y.name] || 0) - (wt[x.name] || 0)), topW = Math.max(0, ...sorted.map(c => wt[c.name] || 0));
    // 进页时每门课的格子按完成顺序从左往右点亮一次（一行接一行，home.css .cr-sq）；整门复习完的数字变青绿带勾
    const rows = sorted.map((c, ri) => {
      const row = el('span', null, { className: 'cr' + ((wt[c.name] || 0) === topW && topW ? ' cr-top' : '') + (c.done >= c.total ? ' full' : '') }), sq = el('span', null, { className: 'cr-sq' });
      row.style.setProperty('--r', ri);
      sq.append(...Array.from({ length: c.total }, (_, i) => { const x = el('i', null, { className: i < c.done ? 'on' : '' }); x.style.setProperty('--i', i); return x; }));
      row.append(el('span', c.name, { className: 'cr-n' }), sq, el('em', `${c.done}/${c.total}`));
      return row;
    });
    // 底下一句：考试日期填了就说最近一门还剩几天，没填照实说；再说先从哪门开始
    const ex = all.filter(c => c.days_left != null).sort((x, y) => x.days_left - y.days_left)[0];
    const foot = el('span', null, { className: 'cr-foot' });
    // 三段挤一行会三处省略号：没填考试日期时只说先复习哪门；最近要考的就是先复习的那门时不重复
    if (ex) foot.append(el('span', `${ex.name} 还有 ${ex.days_left} 天考试`));
    else if (!sorted[0]) foot.append(el('span', '考试日期还没填'));
    if (sorted[0] && (!ex || ex.name !== sorted[0].name)) foot.append(el('span', '先复习', { className: 'cr-k' }), el('b', sorted[0].name));
    courseW.body.replaceChildren(el('span', null, { className: 'cr-list' }), foot);
    courseW.body.firstChild.append(...rows);
  }

  // ===== 量化小卡：配好了才出现；接口不在（旧服务）、没配、断网都整张不显示，也不挂全站「同步失败」 =====
  const qBox = el('div', null, { className: 'dw dw-q' }), qH = el('span', null, { className: 'dw-h' });
  const qKey = el('b', null, { className: 'dw-k' }), qMeta = el('span', null, { className: 'dw-m q-on' });
  const qT = el('span', null, { className: 'dw-t' }); qT.append(el('span', '量化', { className: 'lg' }), el('span', '量化', { className: 'sm' }));
  qH.append(ico('quant'), qT, qKey, qMeta);
  const qBody = el('span', null, { className: 'dw-b' }); qBody.dataset.noI18n = '';
  qBox.style.setProperty('--c', 'var(--m-quant)');
  qBox.append(qH, qBody);
  qBox.onclick = () => { location.hash = '#/quant'; };
  const qGet = url => fetch(url).then(r => (r.ok ? r.json() : null)).catch(() => null);
  function drawQuant(q) {
    const cs = (q && q.cards) || [];
    if (!cs.length) return false;
    const on = cs.filter(c => c.status === 'ok').length, sims = cs.filter(c => c.kind !== 'real' && c.metrics);
    qMeta.replaceChildren(el('i', null, { className: 'q-dot' + (on ? '' : ' off') }), on === cs.length ? '实时' : `${on}/${cs.length} 在线`);
    qKey.textContent = `${cs.length} 个在跑`;
    const pills = el('span', null, { className: 'q-pills' });
    for (const c of sims) {
      const d = c.metrics.multiple - 1;
      pills.append(el('span', `${c.short} ${d >= 0 ? '+' : '−'}${Math.abs(d * 100).toFixed(2)}%`, { className: 'q-pill' }));
    }
    qBody.replaceChildren(pills);
    return true;
  }

  // ===== 拼起来：DOM 顺序 = 读的顺序；位置写在 style.css 的 .dash grid-template-areas 里 =====
  const home = el('div', null, { className: 'dash' });
  home.append(hd, aiP.box, dayP.box, gymW.box, waterB, frW.box, courseW.box, newsW.box, ghW.box);
  [aiP.box, dayP.box, gymW.box, frW.box, courseW.box, newsW.box, ghW.box].forEach((b, i) => b.style.setProperty('--i', i));
  root.append(home);
  drawClock();
  drawPlan();

  // 0ms 秒开缓存：先用上次的路线快照把左侧 AI 拓扑立刻画出来，最新 /api/route 回来后再静默刷新
  try {
    const cached = JSON.parse(sessionStorage.getItem('wb_route_v1') || 'null');
    if (cached && !cached.error && Array.isArray(cached.steps)) drawAI(cached);
  } catch { /* ignore */ }
  const pRoute = routeReq.then(rt => {
    if (!alive()) return;
    if (rt && !rt.error) { try { sessionStorage.setItem('wb_route_v1', JSON.stringify(rt)); } catch { /* ignore */ } }
    drawAI(rt);
  });
  const pBody = Promise.all([load('/api/progress'), load('/api/gym/next'), load('/api/gym/volume'), load('/api/body')]).then(([p, gnx, gvol, gb]) => {
    if (!alive()) return;
    if (p) drawBody(p, gnx, gvol, gb); else gymW.body.replaceChildren(dim('读不到健身记录，稍后会自动再试'));
  });
  const pCourse = load('/api/review').then(review => { if (alive()) drawCourses(review); });
  const pWeekly = load('/api/weekly').then(wk => { if (alive()) drawWeekly(wk); });
  const pFrench = Promise.all([load('/api/french/stats'), load('/api/french/today')]).then(([s, d]) => {
    if (!alive()) return;
    frStats = s; frDay = d;
    drawFrench();
  });

  qGet('/api/quant').then(q => {
    if (!alive() || !q || !q.configured || !drawQuant(q)) return;
    home.classList.add('has-q'); home.insertBefore(qBox, newsW.box);
    every(async () => { const n = await qGet('/api/quant'); if (alive() && n && n.configured) drawQuant(n); }, 15000); // 接口只返回后台缓存，不连 MT5
  });
  every(tick, 1000);
  every(drawPlan, 60000); // 过了点的变成过去、下一件的倒计时按分钟走
  live(['map'], async () => { const r = await load('/api/route'); if (alive()) drawAI(r); });
  live(['log', 'gym'], async () => { const [x, a, b, c] = await Promise.all([load('/api/progress'), load('/api/gym/next'), load('/api/gym/volume'), load('/api/body')]); if (alive() && x) drawBody(x, a, b, c); });
  live(['review'], async () => { const x = await load('/api/review'); if (alive()) drawCourses(x); });
  live(['weekly'], async () => { const s = await load('/api/weekly'); if (alive()) drawWeekly(s); });
  // 早上的定时任务写完日程、过了零点、或日程文件改了：重读
  live(['schedule'], refresh);
  live(['log'], async () => { await loadDone(); if (alive()) drawPlan(); });
  await Promise.all([pRoute, pBody, pCourse, pWeekly, pFrench]);
}
