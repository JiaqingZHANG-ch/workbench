import { extra } from '../extra.js';
import { nextGym } from '../gym-home.js';
import { el, shown, tidy, minutes, endMin as end, kindName, openModal, closeModal, postJson, fmtNum } from '../ui.js';
import { doneKey, detail } from '../calendar.js';
import { every, live, onLeave } from '../app.js';
import { ymd, load, post, keep, last, drop, doneSet, kit } from '../plan.js';
import { BAD, PARTS, bare, slim, valid } from '../home-data.js';
import { ico } from '../cards.js';
import { ROUTE, SHELF, VOICE, DIAL, DIAL_M, route, spread, shelf, voice, dayPos, arcAt, arcD } from '../home-art.js';
import { createJellyDay, fmtTime } from '../jelly-day.js';
import { coverHtml, domainShort, domainsOk, findTop, itemCopy, metricIcon, metricTag, withoutImage } from '../radar.js';

// 主页（12-22 用户选的「合并版 d」，规矩见 DESIGN.md「主页」）：中间今天的计划，左边 AI 路线 / 新闻，右边健身 / 法语 / 课程 / 前沿；一屏放下不用滑。
// 小格整块可点，点开弹窗或跳到那一页。数字都从日程、笔记、记录里现算，没有就照实说没有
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
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const NS = 'http://www.w3.org/2000/svg';
const KINDS = ['class', 'must', 'proj', 'flex', 'life'];
const kindVar = r => `var(--d-k-${KINDS.includes(r[3]) ? r[3] : 'flex'})`;
const svg = (w, h, inner, cls) => {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', `0 0 ${w} ${h}`);
  s.setAttribute('aria-hidden', 'true');
  if (cls) s.setAttribute('class', cls);
  s.innerHTML = inner;
  return s;
};
const WAIT = 15000; // 手机刚醒网络卡住时，请求不能一直挂着
export async function render(root, alive) {
  let today, week = null, done = new Set(); // today：undefined = 还没读到，null = 读不到
  const weights = []; // 课程权重；kit 拿着同一个数组
  const { setDone, actions } = kit({ getWeek: () => week || { days: [{ date: ymd(new Date()) }] }, weights, write: job => dayP.write(job),
    marked: (day, row, on) => { done[on ? 'add' : 'delete'](doneKey(day.date, row)); drawPlan(); } });
  const shut = () => { const x = el('button', '×', { type: 'button', className: 'x', ariaLabel: '关闭' }); x.onclick = closeModal; return x; };
  // 取不到就当没有，不挂全站「同步失败」
  const qGet = url => fetch(url, { signal: AbortSignal.timeout(WAIT) }).then(r => (r.ok ? r.json() : null)).catch(() => null);
  // 出错和没数据的那句；手机半宽的卡只放得下短句（完整的原因点开看）
  const dim = (text, short = /^读不到.+，/.test(text) && '读不到') => names(el('span', null, { className: 'dw-dim' }), [text, short]);

  // 面板（大块，里面有自己的按钮）和小格（整块是一个按钮）。--c 是这块的颜色：标题前的圆点和图都用它
  const box = (tag, cls, color, title) => {
    const b = el(tag, null, { className: cls + ' sk' }), h = el('span', null, { className: 'dw-h' }), stale = el('span', '没更新到', { className: 'dw-old', hidden: true }), meta = el('span', null, { className: 'dw-m' }), body = el('span', null, { className: 'dw-b' });
    b.style.setProperty('--c', color);
    h.append(title, stale, meta);
    b.append(h, body);
    return { box: b, meta, body, head: h, stale };
  };
  const names = (t, [long, short]) => { // 短名给手机上半宽的小卡
    t.append(el('span', long, { className: 'lg' }));
    if (short) { t.classList.add('two'); t.append(el('span', short, { className: 'sm' })); }
    return t;
  };
  const panel = (cls, title, color, href) => { const h = el('h2'); h.append(names(el('a', null, { href, className: 'dw-t dp-t' }), title)); return box('section', 'dp ' + cls, color, h); };
  // 每张卡自己兜住错误：没取到、内容不对，只在这张卡上说一句，别的卡照常。draw 抛错就走 fail
  const guard = (fail, draw) => Object.assign((...xs) => { try { return draw(...xs); } catch (err) { console.error(err); return fail(); } }, { raw: draw });
  const unread = (t, msg) => () => { t.bad = true; t.meta.replaceChildren(); t.body.replaceChildren(dim(msg)); return true; };
  // 取数、画卡：进页、数据变了、点过之后、换了天、没读全时每分钟再试，都走这一个。draw 按 urls 的先后收各接口的回答，第一个是主内容。
  // 先画上次的（主内容还作数才画，画不出来就当没有）；新的到了一样就不动，不一样才换。sk = 这张卡还没有内容，只有占位。
  // 每次请求编一个号：晚发先到的画过了、点过「+」或打过勾、换过天，之前发出去的就不画也不存
  const feeds = [];
  const feed = (t, kinds, urls, draw, get = load) => {
    let cur = null, lost = false, dirty = false, sent = 0, from = 0, writing = 0, queue = Promise.resolve(), now; // from：编号比它小的回答作废
    const show = xs => { try { if (xs[0] == null) return false; draw.raw(...xs); t.box.classList.remove('sk'); cur = xs; return true; } catch { return false; } };
    const ask = async u => slim(u, await get(u, { signal: AbortSignal.timeout(WAIT) }));
    t.run = () => (writing ? now : now = (async () => {
      const my = ++sent, day = ymd(new Date()), xs = await Promise.all(urls.map(ask));
      if (!alive()) return;
      drawClock(); // 路上过了零点：先换天，这一份作废
      if (my < from) return now;
      from = my;
      lost = xs.some(x => x == null || x === BAD);
      const kept = xs[0] == null && cur; // 主内容没读到：留着原来的，说一声
      t.stale.hidden = !kept;
      if (kept) return;
      if (dirty || !cur || JSON.stringify(xs) !== JSON.stringify(cur)) { t.bad = dirty = false; draw(...xs); }
      cur = t.bad ? null : xs;
      t.fresh = true;
      t.box.classList.remove('sk');
      if (cur) urls.forEach((u, i) => { if (xs[i] != null && xs[i] !== BAD) keep(u, bare(u, xs[i]), day); });
    })());
    // 写：按点的先后一个个记，都记完再重读一次。改到的那几份存货先删掉，免得没读回来就关页，下次先看到点之前的
    t.write = (job, touched = urls) => {
      from = sent + 1;
      writing++;
      touched.forEach(drop);
      const p = queue.then(job).then(() => { dirty = true; });
      queue = p.catch(() => {});
      now = queue.then(() => { writing--; return t.run(); });
      return p.then(() => now);
    };
    // 换天：还作数的留着，不作数的清成占位，再重读
    t.turnDay = (was, day) => {
      from = sent + 1;
      t.fresh = false;
      if (!cur || !show(cur.map((x, i) => valid(urls[i], x, was, day)))) {
        cur = null;
        t.stale.hidden = true;
        t.meta.replaceChildren();
        if (t.blank) t.blank(); else t.body.replaceChildren();
        t.box.classList.add('sk');
      }
      t.run();
    };
    feeds.push(t);
    try { const day = ymd(new Date()); show(urls.map(u => { const x = last(u); return x && valid(u, x.data, x.day, day); })); } catch { /* 存的坏了就当没有 */ }
    live(kinds, t.run);
    every(() => { if (t.bad || lost) t.run(); }, 60000);
    return t.run();
  };
  const tile = (cls, title, color, open) => { const x = box('button', 'dw ' + cls, color, names(el('span', null, { className: 'dw-t' }), title)); x.box.type = 'button'; x.box.onclick = open; return x; };

  // ===== 顶栏：左日期时间 · 中双世界果冻时间胶囊 · 右现在/预览安排 =====
  const hd = el('header', null, { className: 'hd' });
  const hdL = el('div', null, { className: 'hd-l' });
  const dDate = el('h1', null, { className: 'hd-date' }), dClock = el('span', null, { className: 'hd-clock' });
  hdL.append(dDate, dClock);
  const dNow = el('span', null, { className: 'hd-pill hd-now', role: 'status' });
  let scrubbing = false;
  const actLabel = m => (m < 8 * 60 + 15 ? '清晨公寓' : m < 13 * 60 ? '公交与上课' : m < 16 * 60 + 30 ? '健身房' : m < 20 * 60 ? '傍晚写 AI 代码' : m < 22 * 60 + 30 ? '夜公寓练字看书' : '梦境球');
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
    const was = dateKey;
    dateKey = ymd(d);
    // 手机上只有一行的地方，不写年份
    const short = `${d.getMonth() + 1} 月 ${d.getDate()} 日 · 星期${'日一二三四五六'[d.getDay()]}`, long = `${d.getFullYear()} 年 ${short}`;
    dDate.replaceChildren();
    names(dDate, [long, short]);
    if (!was) return;
    feeds.forEach(t => t.turnDay(was, dateKey));
    setTimeout(() => { if (alive()) feeds.forEach(t => t.run()); }, 5000); // 手机的钟比电脑快几秒时，刚才那次拿到的还是昨天的
  };

  // ===== 中间：今天的计划。日弧 + 现在 + 下一件 + 清单；手机上弧压扁，只留过期那行和两件事 =====
  const phone = matchMedia('(max-width:820px)'), narrow = matchMedia('(max-width:1180px)');
  const dayP = panel('dp-day', ['今天的计划'], 'var(--m-plan)', '#/week');
  const dial = el('div', null, { className: 'dd' }), dleg = el('div', null, { className: 'dd-leg' }), dfocus = el('div', null, { className: 'df' });
  const dlist = el('ol', null, { className: 'dl' }), dmore = el('div', null, { className: 'dl-more', hidden: true }), dcount = el('button', null, { type: 'button' });
  let openDay = () => {}; // 今天全部的事（收起来的、做完的都在），drawPlan 里换成当天的
  dcount.onclick = () => openDay();
  dmore.append(dcount, el('a', '本周计划 →', { href: '#/week' }));
  dlist.addEventListener('pointerleave', () => { if (!scrubbing) jelly.peekMin(null); });
  dayP.body.append(dial, dleg, dfocus, dlist, dmore);
  dayP.blank = () => {
    today = undefined; week = null; done = new Set();
    sun = curKey = live1 = dLeft = null;
    [dial, dleg, dfocus, dlist, dNow].forEach(x => x.replaceChildren());
    dmore.hidden = true;
  };
  let curKey = null, live1 = null, dLeft = null; // live1：每秒要改的那几个字（{ el, f }）
  const hm = m => (m >= 60 ? `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}` : `${m} min`);
  const pad2 = n => String(n).padStart(2, '0'), hhmm = t => `${pad2(Math.floor(t / 3600))}:${pad2(Math.floor(t % 3600 / 60))}`;
  const GAUGE = { cx: DIAL.cx, cy: DIAL.cy, rx: 98, ry: 98 }; // 里面那道细弧：今天做完了几成
  let sun = null, shownPct = null; // shownPct：细弧现在画到百分之几，打勾后从这里长到新值
  const pill = (text, cls = '') => el('span', text, { className: 'pl ' + cls });

  function moveSun(t) {
    if (!sun) return;
    const p = dayPos(t / 60), [x, y] = arcAt(p, sun.g), pct = Math.round(p * 100), now = hhmm(t);
    for (const c of sun.dots) { c.setAttribute('cx', x); c.setAttribute('cy', y); }
    sun.past.setAttribute('d', arcD(0, p, sun.g));
    sun.drop?.setAttribute('d', `M${x} ${y} V${y + (sun.g.cy - y) * 0.45}`); // 停在大数字上面，不从字中间穿过去
    if (sun.now !== now) sun.clock.textContent = sun.now = now; // 只在变了才换字
    if (sun.pct !== pct) { sun.pct = pct; sun.day.textContent = sun.g === DIAL ? `今天过了 ${pct}%` : `已过 ${pct}%`; }
  }
  function growGauge(path, to) {
    const from = shownPct ?? to; // 进页直接到位，打勾之后才长
    const put = v => { shownPct = v; path.setAttribute('d', v > 0.5 ? arcD(0, v / 100, GAUGE) : ''); };
    if (from === to || still()) return put(to);
    const t0 = performance.now(), ms = 700;
    const step = now => {
      if (!path.isConnected) return;
      const k = Math.min(1, (now - t0) / ms);
      put(from + (to - from) * (1 - Math.pow(1 - k, 4)));
      if (k < 1) requestAnimationFrame(step);
    };
    put(from);
    requestAnimationFrame(step);
    if (to > from) { // 涨了：在数字上方冒一个「+14%」
      const pop = el('span', `+${Math.round(to - from)}%`, { className: 'dd-pop' });
      dial.append(pop);
      setTimeout(() => pop.remove(), 1300);
    }
  }
  function drawDial(rows, day, date, t, n, total) {
    const flat = narrow.matches, g = flat ? DIAL_M : DIAL, pct = total ? Math.round(n / total * 100) : 0;
    let s = `<path d="${arcD(0, 1, g)}" class="dd-tr"/><path class="dd-past"/>`;
    if (!flat) s += `<path d="M${g.cx - g.rx - 26} ${g.cy} H${g.cx + g.rx + 26}" class="dd-hz"/><path class="dd-drop"/><path d="${arcD(0, 1, GAUGE)}" class="dd-gt"/><path class="dd-g"/>`;
    rows.forEach((r, i) => { // 拼进 innerHTML 的只放算出来的数字，不放日程原文
      const a = dayPos(minutes(r[0])) + 0.004, b = dayPos(end(r)) - 0.004, isDone = done.has(doneKey(date, r)), life = r[3] === 'life';
      if (!r[1] || b - a < 0.003) return;
      const st = life ? 'life' : isDone ? '' : end(r) * 60 <= t ? 'late' : minutes(r[0]) * 60 <= t ? 'now' : 'todo';
      s += `<path d="${arcD(a, b, g)}" class="dd-s ${st}" style="--k:${kindVar(r)}"${life ? '' : ` data-i="${i}"`}/>`;
    });
    s += '<circle r="18" class="dd-halo"/><circle r="8.2" class="dd-sun"/>';
    const pic = svg(g.w, g.h, s, 'dd-svg');
    // 弧段只给鼠标点；键盘和读屏走旁边清单的勾（12-01 审核：同一件事 Tab 两遍，弧段焦点看不见）
    pic.setAttribute('role', 'img');
    pic.removeAttribute('aria-hidden');
    pic.setAttribute('aria-label', `完成 ${n} / ${total}`);
    if (!flat) pic.querySelectorAll('[data-i]').forEach(p => {
      const r = rows[+p.dataset.i], on = done.has(doneKey(date, r)), tip = document.createElementNS(NS, 'title');
      p.onclick = () => { p.style.pointerEvents = 'none'; setDone(day, r, !on).catch(err => { p.style.pointerEvents = ''; alert(err.message); }); };
      tip.textContent = `${r[0]} ${label(r[2])}`;
      p.append(tip);
    });
    // 字都用 HTML 盖上去：弧缩小时字号不跟着缩
    const box = el('div', null, { className: 'dd-in' }), at = (node, x, y) => { node.style.left = 100 * x / g.w + '%'; node.style.top = 100 * y / g.h + '%'; return node; };
    const clock = el('span'), dayEl = el('span'), c = el('div', null, { className: 'dd-c' });
    box.append(pic);
    if (!flat) for (const h of [9, 12, 15, 18, 21]) box.append(at(el('span', `${pad2(h)}:00`, { className: 'dd-h' }), ...arcAt(dayPos(h * 60), { ...g, rx: g.rx + 31, ry: g.ry + 21 })));
    box.append(...[['06:30', -1], ['22:30', 1]].map(([x, k]) => at(el('span', x, { className: 'dd-h foot' }), g.cx + k * g.rx, g.cy + 13)));
    if (total) c.append(el('b', `${n} / ${total}`));
    const sub = el('span', null, { className: 'dd-cs' });
    sub.append(...(flat ? [] : [clock, ' · ']), el('span', total ? `已完成 ${pct}%` : '今天没有要勾的事'));
    c.append(sub);
    box.append(c);
    if (flat) { const f = el('span', null, { className: 'dd-h foot dd-fm' }); f.append(clock, ' · ', dayEl); box.append(at(f, g.cx, g.cy + 13)); }
    const all = el('button', null, { type: 'button', className: 'dd-all' }); all.onclick = () => openDay();
    all.append(el('span', '全部'), ' →');
    dial.replaceChildren(box, ...(phone.matches ? [all] : []));
    sun = { g, dots: pic.querySelectorAll('.dd-sun,.dd-halo'), past: pic.querySelector('.dd-past'), drop: pic.querySelector('.dd-drop'), clock, day: dayEl };
    dayEl.className = flat ? '' : 'pl';
    dayP.meta.replaceChildren(pill(`完成 ${n} / ${total}`, 'on'), pill(pct + '%', 'num'), ...(flat ? [] : [dayEl]));
    moveSun(t);
    if (!flat) growGauge(pic.querySelector('.dd-g'), total ? n / total * 100 : 0);
    // 图例：每种事一共几小时（没写结束时间的不算）
    const mins = {};
    for (const r of rows) if (r[1]) mins[r[3]] = (mins[r[3]] || 0) + end(r) - minutes(r[0]);
    dleg.replaceChildren(...KINDS.filter(k => mins[k]).map(k => { const x = el('span'); x.style.setProperty('--k', `var(--d-k-${k})`); x.append(el('i'), el('span', kindName(k)), el('b', hm(mins[k]))); return x; }));
  }

  const drawPlan = guard(() => { today = null; drawPlan(); }, () => {
    if (today === undefined) return;
    const rows = today ? today.rows : [], date = ymd(new Date()), t = secs();
    live1 = dLeft = null;
    if (!rows.length) {
      const why = today ? (today.error || NOT_SCHEDULED) : '读不到今天的日程，稍后会自动再试';
      [dial, dleg, dfocus, dayP.meta].forEach(x => x.replaceChildren());
      dlist.replaceChildren(el('li', why, { className: 'dl-empty' }));
      dmore.hidden = true;
      sun = curKey = null;
      dNow.replaceChildren(why);
      return;
    }
    const dayNow = () => week?.days.find(x => x.date === date) || { date, head: '' }, day = dayNow(); // 点开时重新找：画的时候这一周可能还没到，或是存货（没有备注）
    const isDone = r => done.has(doneKey(date, r)), from = r => minutes(r[0]) * 60, to = r => end(r) * 60;
    const work = rows.filter(r => r[3] !== 'life'), n = work.filter(isDone).length;
    const cur = rows.find(r => from(r) <= t && t < to(r)), nxt = rows.find(r => from(r) > t), nxt2 = nxt && rows[rows.indexOf(nxt) + 1];
    const late = work.filter(r => r !== cur && to(r) <= t && !isDone(r));
    curKey = cur ? cur[0] + cur[2] : null;
    drawDial(rows, day, date, t, n, work.length);

    // 顶栏的「现在」：正在做的那件和还剩多久；用户正在拨动果冻胶囊预览时不覆盖
    if (!scrubbing) {
      if (cur) {
        dLeft = el('span', '还剩 ' + fmt(to(cur) - t));
        dNow.replaceChildren(el('i'), el('b', label(cur[2])), dLeft);
      } else if (nxt) dNow.replaceChildren(el('i'), el('b', label(nxt[2])), el('span', dur(from(nxt) - t)));
      else dNow.replaceChildren(el('i'), el('b', late.length ? '今天的安排都过了' : '今天的都做完了'));
    }

    openDay = () => { // 点一件打开详情，做完的在那里撤销
      const ol = el('ol', null, { className: 'wk-list' }), view = el('div', null, { className: 'wkview' }), wk = el('a', '本周计划 →', { href: '#/week', className: 'btn ghost' });
      ol.append(...rows.map(r => {
        const li = el('li'), b = el('button', null, { type: 'button', className: 'wk-row' }), st = r[3] === 'life' ? kindName(r[3]) : isDone(r) ? '已完成' : late.includes(r) ? '未勾 · 已过' : r === cur ? '现在' : kindName(r[3]);
        const when = el('small', r[0] + ' · '); when.append(el('span', st));
        b.append(el('b', label(r[2])), when);
        b.onclick = () => openModal(detail(dayNow(), r, { ...actions(), done: isDone(r) }));
        li.append(b); return li;
      }));
      wk.onclick = closeModal;
      view.append(el('h3', '今天的计划'), ol, wk);
      openModal([shut(), view]);
    };
    const opener = (r, cls, ...xs) => { const b = el('button', null, { type: 'button', className: cls }); b.style.setProperty('--k', kindVar(r)); b.append(...xs); b.onclick = () => openModal(detail(dayNow(), r, { ...actions(), done: isDone(r) })); return b; };
    const check = r => {
      const on = isDone(r), b = el('button', null, { type: 'button', className: 'dl-ck', ariaLabel: (on ? '撤销完成：' : '标记完成：') + label(r[2]), ariaPressed: String(on) });
      b.style.setProperty('--k', kindVar(r));
      b.append(ico('ok'));
      b.onclick = () => { b.disabled = true; setDone(day, r, !on).catch(err => { b.disabled = false; alert(err.message); }); };
      return b;
    };
    const line = r => {
      const life = r[3] === 'life', isLate = late.includes(r), ttl = el('b', null, { className: 'dl-n' });
      const li = el('li', null, { className: 'dl-r' + (isDone(r) ? ' done' : '') + (r === cur ? ' now' : '') + (isLate ? ' late' : '') + (life ? ' life' : '') });
      if (isLate) ttl.append(el('span', '未勾 · 已过', { className: 'dl-late' }), ' ');
      ttl.append(el('span', label(r[2])));
      li.dataset.p = life && to(r) <= t ? 0 : isDone(r) ? 1 : life ? 2 : isLate ? 4 : 3; // 放不下时小的先收
      li.append(opener(r, 'dl-l', el('span', r[0], { className: 'dl-t' }), ttl), ...(life ? [] : [check(r)]));
      li.addEventListener('pointerenter', () => { if (!scrubbing) jelly.peekMin(minutes(r[0])); });
      return li;
    };

    if (phone.matches) { // 手机：现在和接下来，一共两件；都过去了就补没勾的
      const pick = [...rows.filter(r => r === cur || (r[3] !== 'life' && from(r) > t)), ...late].slice(0, 2), rest = late.filter(r => !pick.includes(r));
      dfocus.replaceChildren();
      if (rest.length) { const what = el('b'); what.append(el('span', rest[0][0]), ' ', el('span', label(rest[0][2]))); const b = opener(rest[0], 'df-late', el('span', `${rest.length} 件过期没勾`), what); dfocus.append(b); }
      dlist.replaceChildren(...(pick.length ? pick.map(line) : [el('li', '今天的都做完了', { className: 'dl-empty' })]));
      return;
    }

    // 「现在」卡：正在做的事；空着或都过了也照实说
    const card = el('div', null, { className: 'df-now' + (cur ? '' : ' free') });
    if (cur) {
      const left = el('span', '还剩 ' + fmt(to(cur) - t)), when = el('span', null, { className: 'df-t' }), x = el('span', null, { className: 'df-x' }), sub = el('small');
      left.dataset.tick = '';
      when.append(el('b', cur[0]), el('small', '现在'));
      sub.append(el('span', cur[1] ? `${cur[0]}–${cur[1]}` : cur[0]), ' · ', left);
      x.append(el('b', label(cur[2])), sub);
      card.append(opener(cur, 'df-a', when, x), ...(cur[3] === 'life' ? [] : [check(cur)]));
      live1 = { el: left, f: tt => '还剩 ' + fmt(to(cur) - tt) };
    } else {
      const sub = el('small');
      if (nxt) sub.append(el('span', '下一件'), ' ', el('span', dur(from(nxt) - t)));
      else if (late.length) sub.append(el('span', `还有 ${late.length} 件没打勾`));
      card.append(el('b', nxt ? '现在空着' : late.length ? '今天的安排都过了' : '今天的都做完了'), sub);
    }
    const mark = el('div', null, { className: 'df-line' }), two = el('div', null, { className: 'df-nx' });
    const mk = el('span'); mk.append(el('b', hhmm(t)), ' · ', el('span', '现在')); mark.append(mk);
    if (nxt) two.append(opener(nxt, 'nx first', el('b', nxt[0], { className: 'nx-t' }), el('em', dur(from(nxt) - t)), el('span', label(nxt[2]), { className: 'nx-n' })));
    if (nxt2) {
      const k = el('small'); k.append(el('i'), el('span', kindName(nxt2[3])));
      two.append(opener(nxt2, 'nx', el('b', nxt2[0], { className: 'nx-t' }), k, el('span', label(nxt2[2]), { className: 'nx-n' })));
    }
    dfocus.replaceChildren(card, ...(nxt ? [mark, two] : []));
    dlist.replaceChildren(...rows.filter(r => r !== cur && r !== nxt && r !== nxt2).map(line));
  });
  // 今天还没读到过才写「读不到」；之后刷新失败留着原来的
  const noDay = () => { if (dayP.fresh && today) dayP.stale.hidden = false; else today = null; dayP.bad = true; drawPlan(); };
  const drawDay = guard(noDay, (t, log) => {
    if (!t) return noDay();
    if (!Array.isArray(t.rows)) throw new Error('/api/today 的回答里没有 rows');
    const was = today;
    if (!dayP.fresh) shownPct = null;
    if (Array.isArray(log)) done = doneSet(log); // 打勾没读到：先空着，一分钟后再试
    else if (log) console.error('/api/log 的回答不是一张单子');
    today = t;
    try { drawPlan.raw(); } catch (err) { today = was; throw err; }
  });
  // 清单放不下的整行收起来，写「还有 N 件」：先收过去的生活行、做完的，再收晚一点的，没勾的最后收
  function fitList() {
    const lis = [...dlist.children], over = () => dlist.scrollHeight > dlist.clientHeight;
    lis.forEach(x => { x.hidden = false; });
    dmore.hidden = true;
    if (phone.matches || !over()) return;
    dmore.hidden = false;
    const order = lis.map((x, i) => [x, +x.dataset.p, i]).sort((a, b) => a[1] - b[1] || (a[1] >= 2 ? b[2] - a[2] : a[2] - b[2]));
    let k = 0;
    while (k < order.length && over()) order[k++][0].hidden = true;
    if (dcount.dataset.n !== String(k)) { dcount.dataset.n = k; dcount.replaceChildren(el('b', `还有 ${k} 件`)); }
  }
  for (const m of [phone, narrow]) { m.addEventListener('change', drawPlan); onLeave(() => m.removeEventListener('change', drawPlan)); }

  // 每秒只改「还剩」那几个字和钟；现在这件换了（到点了）才整张重画，免得按钮在手底下被换掉
  function tick() {
    drawClock();
    const rows = today ? today.rows : [], t = secs();
    moveSun(t);
    const cur = rows.find(r => minutes(r[0]) * 60 <= t && t < end(r) * 60);
    if ((cur ? cur[0] + cur[2] : null) !== curKey) return drawPlan();
    if (live1) live1.el.textContent = live1.f(t);
    if (cur && dLeft) dLeft.textContent = '还剩 ' + fmt(end(cur) * 60 - t);
  }

  // ===== 左边：AI 学习路线（只吃 /api/route）=====
  // 12-22：一周一站，站数、站名都从接口来，串成一条来回弯的线：实线走到「下一步」那站，后面是虚线；坐标在 home-art.js
  const aiP = panel('dp-ai', ['AI 学习路线', 'AI 路线'], 'var(--m-ai)', '#/learn');
  const aiNet = el('a', null, { className: 'ai-net', href: '#/learn' });
  const aiPct = el('div', null, { className: 'ai-pct' }), aiGoal = el('p', null, { className: 'ai-goal' });
  const aiThr = el('div', null, { className: 'ai-thr' }), aiFb = el('ul', null, { className: 'ai-fb' });
  const aiNext = el('a', null, { className: 'ai-next' });
  aiP.body.append(aiNet, aiPct, aiGoal, aiThr, aiFb, aiNext);
  const isLc = s => s.kind === 'iv' && /-lc$/.test(s.id); // 刷题单算一条线，不进路线图
  const pctB = (p, text, cls) => { const x = el('span', null, { className: cls }); x.append(el('b', Math.round(100 * p) + '%'), ' ', el('span', text)); return x; };
  aiP.blank = () => { [aiNet, aiPct, aiGoal, aiThr, aiFb, aiNext].forEach(x => x.replaceChildren()); aiP.box.classList.remove('bad'); };
  const drawAI = guard(() => drawAI(null), rt => {
    const bad = !rt || !!rt.error; // 要真布尔：toggle 的第二个参数是 undefined 时会变成来回切
    aiP.box.classList.toggle('bad', aiP.bad = bad);
    if (bad) { // 读不到：清掉旧内容免得新旧混着
      [aiP.meta, aiNet, aiPct, aiThr, aiFb, aiNext].forEach(x => x.replaceChildren()); aiNext.removeAttribute('href');
      aiGoal.replaceChildren(dim(rt ? '学习路线读不懂：' + rt.error : '读不到学习路线，稍后会自动再试', '读不到'));
      return;
    }
    const w = rt.week && rt.weeks.find(x => x.n === rt.week), n = rt.next;
    // 总百分比不算选学周；旧服务和旧快照没有 core_*，退回全部步数
    const cn = rt.core_total ?? rt.total, cd = rt.core_done ?? rt.done, all = cn ? cd / cn : 0, wk = w && w.total ? w.done / w.total : 0;
    aiP.meta.replaceChildren(...(w ? [el('span', `第 ${w.n} 周`, { className: 'ai-wn' })] : []), el('b', Math.round(100 * all) + '%', { className: 'ai-ap' }));
    // ① 路线图
    const pc = rt.weeks.map(({ n: k }) => { const xs = rt.steps.filter(s => !isLc(s) && s.week === k); return xs.length ? xs.filter(s => s.done).length / xs.length : 0; });
    const names = rt.weeks.map(w => w.short || `第 ${w.n} 周`), cur = n ? rt.weeks.findIndex(w => w.n === n.week) : -1, way = route(pc, cur, rt.weeks.map(w => w.optional));
    const pic = svg(ROUTE.w, ROUTE.h, `<path d="M0 34 C70 8,120 66,190 40 S300 20,340 46"/><path d="M0 84 C60 60,130 112,200 84 S310 70,340 92"/><path d="M0 124 C80 104,150 134,220 118 S310 112,340 126"/>${way.legs.map(l => `<path class="${l.on ? 'done' : 'todo'}${l.thin ? ' thin' : ''}" d="${l.d}"/>`).join('')}`, 'ai-way');
    pic.setAttribute('preserveAspectRatio', 'none');
    aiNet.style.setProperty('--rows', Math.ceil(pc.length / 3));
    aiNet.replaceChildren(pic, ...way.stops.map((s, i) => {
      const x = el('span', null, { className: `st ${s.state}${s.opt ? ' opt' : ''}` }), t = el('b'), p = Math.round(100 * pc[i]);
      x.style.left = 100 * s.x / ROUTE.w + '%'; x.style.top = 100 * s.y / ROUTE.h + '%';
      t.append(el('span', names[i]));
      if (p) t.append(el('i', pc[i] >= 1 ? ' ✓' : ` ${p}%`));
      x.append(t);
      return x;
    }));
    const got = pc.filter(p => p >= 1).length;
    aiNet.setAttribute('aria-label', `路线 ${pc.length} 站，学完 ${got} 站` + (cur < 0 ? '' : `，下一步在 ${names[cur]}`));
    aiPct.replaceChildren(pctB(all, '整条路线', 'ai-all'), ...(w ? [pctB(wk, '本周', 'ai-wk')] : []));
    aiGoal.replaceChildren(w ? w.goal : el('b', rt.stuck ? '后面的课还没写好' : `${rt.weeks.length} 周走完了`));
    // ② 五条线（对齐 12-04 精简底层路线：编码 / 底层视频 / 原理 / 工作台实战 / 法语面试）
    const cnt = f => { const xs = rt.steps.filter(f); return [xs.filter(s => s.done).length, xs.length]; };
    const isVid = s => s.kind === 'wf' && /^v\d+$/.test(s.id);
    const TH = [['Python', [rt.code.passed, rt.code.total]], ['视频', cnt(isVid)], ['理论', cnt(s => s.kind === 'ai')], ['实战', cnt(s => s.kind === 'wf' && !isVid(s))], ['面试', cnt(s => s.kind === 'iv' && !isLc(s))]];
    aiThr.replaceChildren(...TH.map(([l, [d, t]]) => { const r = el('div', null, { className: 'ai-t1' }), b = el('span', null, { className: 'ai-tb' }), f = el('i');
      f.style.width = (t ? 100 * d / t : 0) + '%';
      b.append(f); r.append(el('span', l), el('em', `${d}/${t}`), b);
      return r; }));
    // ③ 反馈：只说做到了什么、哪里老错，不说落后
    const fb = rt.feedback || {}, li = (...xs) => { const x = el('li'); x.append(...xs); return x; };
    const did = [fb.ahead ? el('b', `开课前已经做了 ${fb.ahead} 步`) : w ? el('b', `这周做了 ${w.done} / ${w.total} 步`) : null, fb.passed ? el('span', `过关 ${fb.passed} 课，看过答案的 ${fb.peeked} 课`) : null].filter(Boolean);
    aiFb.replaceChildren(...[
      did.length ? li(...did.flatMap((x, i) => (i ? [' · ', x] : [x]))) : null,
      fb.hard?.length ? li(el('b', '第一次猜错多的课'), ...fb.hard.slice(0, 3).map(x => el('span', x.title.split('：')[0], { className: 'ai-hd' }))) : null].filter(Boolean));
    // ④ 下一步
    aiNext.href = n ? n.href || '#/learn' : '#/learn';
    const mins = el('em'); if (n) mins.append(n.min + ' ', el('span', '分'), ' →');
    const pw = w && el('span', null, { className: 'ai-pw' }); // 手机上没有百分比那一行，也放不下整句标题：写「S5 50% · 站名」
    if (pw) { const s = el('b', `S${w.n} ${Math.round(100 * wk)}%`); pw.append(s, ...(w.short ? [' · ', el('span', w.short)] : [])); }
    aiNext.replaceChildren(...(n ? [el('span', '下一步', { className: 'ai-k' }), ...(pw ? [pw] : []), el('b', n.title, { className: 'ai-nt' }), mins] : [el('b', '去学习 →')]));
  });

  // ===== 小格 =====
  // 本周大事：一周整理一次（用你的 API key），存在 Obsidian「04-AI学习/每周AI动态」；主页只露第一条，点开看全部
  let wkState, reading = null; // wkState：undefined = 还没读到，null = 读不到；reading：还没读到就点开的那张弹窗
  const para = (lbl, text) => [el('span', lbl, { className: 'lbl' }), el('p', text)];
  const link = (href, text) => el('a', text, { href, target: '_blank', rel: 'noopener', className: 'wk-a' });
  const host = u => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return u; } };
  const backTo = () => { const b = el('button', '← 返回列表', { type: 'button', className: 'btn ghost back' }); b.onclick = () => openNewsList(); return b; };
  const newsModal = n => openModal([shut(), backTo(), el('h3', n.title), el('div', n.date, { className: 'tm' }),
    ...para('发生了什么', n.what), ...para('为什么重要', n.why), ...para('对学 AI 的人意味着什么', n.meaning),
    el('span', '来源', { className: 'lbl' }), ...n.sources.filter(u => /^https?:\/\//i.test(u)).map(u => link(u, host(u)))]);
  const wkData = () => wkState && (wkState.data || wkState.previous);
  const wkNote = s => {
    if (s === undefined) return '正在读本周 AI 动态…';
    if (!s) return '读不到本周 AI 动态，稍后会自动再试';
    const old = !s.data && s.previous ? `先看上一周（${s.previous.week}）的。` : '';
    return { ready: '', working: '本周的还在整理，约 1 分钟。' + old, error: '本周的没整理出来：' + s.error + '。' + old, none: old }[s.state] || '';
  };
  const newsItems = () => { const d = wkData(); return (d && d.news && d.news.items) || []; };
  const newsError = () => { const d = wkData(); return d && d.news && d.news.error; };
  function newsList() {
    const ol = el('ol', null, { className: 'wk-list' });
    const xs = newsItems();
    ol.append(...(xs.length ? xs.map(x => {
      const b = el('button', null, { type: 'button', className: 'wk-row' });
      b.append(el('b', x.title), el('small', x.date));
      b.onclick = () => newsModal(x);
      const li = el('li'); li.append(b); return li;
    }) : wkState ? [el('li', newsError() ? '没整理出来：' + newsError() : '还没有', { className: 'empty' })] : []));
    const redo = el('button', '重新整理', { type: 'button', className: 'btn ghost' });
    redo.disabled = !!wkState && wkState.state === 'working';
    redo.onclick = async () => {
      if (!confirm('重新整理会再花一次 API 额度（几美分），确定吗？')) return;
      redo.disabled = true;
      try { await post('/api/weekly/refresh', {}); await newsW.run(); closeModal(); } catch (err) { alert(err.message); redo.disabled = false; }
    };
    const note = wkNote(wkState), box = el('div', null, { className: 'wkview' });
    box.append(el('h3', '本周大事'), ...(note ? [el('p', note, { className: 'note' })] : []), ol, redo);
    reading = wkState === undefined ? box : null;
    return box;
  }
  const openNewsList = () => openModal([shut(), newsList()]);
  const newsCame = s => { wkState = s; reading?.replaceWith(newsList()); }; // 点开时还在读：到了就地换上
  const newsW = tile('dw-news', ['新闻'], 'var(--m-news)', () => openNewsList());
  newsW.blank = () => { wkState = undefined; newsW.body.replaceChildren(); };
  const noNews = unread(newsW, wkNote(null));
  const drawWeekly = guard(() => { newsCame(null); return noNews(); }, s => {
    if (!s?.state) throw new Error('/api/weekly 没读到或没有 state');
    newsCame(s);
    const note = wkNote(s), brief = { error: '没整理出来', working: '还在整理' }[s.state], news = newsItems(), d = wkData();
    newsW.meta.textContent = d ? d.week.replace(/^\d+-W/, 'S') : '';
    if (!news.length) return newsW.body.replaceChildren(newsError() ? dim('没整理出来，点开看原因', '没整理出来') : dim(note || '还没有', brief));
    const strip = el('span', null, { className: 'nw-strip' });
    strip.append(names(el('b'), ['本周大事', '大事']), el('span', `${news.length} 条新闻`));
    // 头条一定露；左栏没有可选小卡时多出一截，再露两条
    newsW.body.replaceChildren(strip, ...news.slice(0, 3).map((x, i) => el('span', x.title, { className: i ? 'nw-x' : 'nw-top' })), ...(note ? [dim(note, brief)] : []));
  });

  // AI 前沿雷达小格：今天热度最高的一条 + 7 个领域各几条，点进 #/radar
  const radarW = tile('dw-radar', ['AI 前沿雷达'], 'var(--m-ai)', () => { location.hash = '#/radar'; });
  const drawRadar = guard(unread(radarW, '读不到前沿雷达，稍后会自动再试'), d => {
    if (!domainsOk(d)) throw new Error('/api/radar/domains 没读到或内容不对');
    radarW.meta.textContent = '';
    const counts = d.domains.map(x => x.items.length), total = counts.reduce((a, b) => a + b, 0);
    if (d.stale) radarW.meta.textContent = '过期';
    else radarW.meta.append(el('span', `${counts.filter(Boolean).length}/${counts.length} 区 · `, { className: 'rd-h-areas' }), `${total} 条`);
    const bars = el('span', null, { className: 'rd-h-bars', role: 'img' });
    bars.setAttribute('aria-label', '各领域条数：' + d.domains.map((x, i) => `${domainShort(x)} ${counts[i]}`).join('，'));
    bars.append(...d.domains.map((x, i) => {
      const b = el('span', null, { className: 'rd-h-bar' });
      b.dataset.n = counts[i];
      b.append(el('i', String(counts[i])), el('span', domainShort(x), { className: 'rd-h-s' }));
      return b;
    }));
    const top = findTop(d);
    if (!top) {
      radarW.body.replaceChildren(dim('今天各领域都没有够格的'), bars);
      return;
    }
    const { item, domain } = top, m = metricTag(item);
    const row = el('span', null, { className: 'rd-h-top' }), txt = el('span', null, { className: 'rd-h-txt' }), line = el('span', null, { className: 'rd-h-row' });
    row.dataset.top = item.id;
    row.innerHTML = coverHtml(item, { size: 'th' }); // 里面已转义
    const img = row.querySelector('img');
    if (img) img.onerror = () => { Object.assign(item, withoutImage(item, img.getAttribute('src'))); drawRadar(d); };
    const stat = el('span', m.value, { className: 'rd-h-stat', role: 'img' });
    stat.setAttribute('aria-label', `${m.label} ${m.value}`);
    stat.insertAdjacentHTML('afterbegin', metricIcon(item));
    const dom = el('span', null, { className: 'rd-h-dom' });
    dom.append(el('span', domainShort(domain)), el('span', ' · 头条'));
    line.append(dom, stat);
    txt.append(line, el('span', itemCopy(item).primary, { className: 'rd-h-zh' }));
    row.append(txt);
    radarW.body.replaceChildren(row, bars);
  });

  // 法语：今天还有几张开口卡片 + 最近 7 天每天错几个（声柱）+ 最常错的三条；点进 #/french 练
  const frW = tile('dw-fr', ['法语每日练习', '法语'], 'var(--d-amber)', () => { location.hash = '#/french'; });
  const drawFrench = guard(unread(frW, '读不到纠错本，稍后会自动再试'), (frStats, frDay) => {
    // 卡片数是 null = 没读到，写「—」；0 张时，今天练过才算做完了
    const s = frStats.stats, n = frDay ? frDay.cards.length : null, did = n === 0 && frDay.done > 0;
    frW.meta.textContent = n ? `约 ${frDay.minutes} 分钟` : did ? '练完了' : '';
    const left = el('span', null, { className: 'fr-l' }), k = el('span', null, { className: 'fr-k' });
    k.append(...(n === 0 ? [el('span', did ? '今天做完了' : s.rules.length ? '今天没有要练的卡片' : '还没有练习卡片')] : [el('b', n == null ? '—' : String(n)), ' ', el('span', '张卡片要练')]));
    left.append(k);
    left.append(!frDay ? el('span', null, { className: 'fr-spoke' }) : names(el('span', null, { className: 'fr-spoke' }), frDay.spoke ? [`今天说了 ${frDay.spoke} 个法语词`, `今说 ${frDay.spoke} 词`] : ['还没开口说法语']));
    if (s.rate7 != null) {
      const r = el('span', null, { className: 'fr-rate' });
      r.append(el('b', fmtNum(s.rate7)), ' ', names(el('span'), ['个错 / 100 词', '错/100 词']));
      left.append(r);
      if (s.rate7_prev != null) {
        const d = Math.round((s.rate7 - s.rate7_prev) * 10) / 10;
        left.append(el('span', d < 0 ? `比前 7 天少 ${fmtNum(-d)}` : d > 0 ? `比前 7 天多 ${fmtNum(d)}` : '和前 7 天一样', { className: 'fr-dl ' + (d < 0 ? 'down' : d > 0 ? 'up' : '') }));
      }
    }
    // 声柱：越高错越多，今天那根深色
    const vs = voice(frStats.daily), box = el('span', null, { className: 'fr-days', role: 'img', ariaLabel: vs.map(x => x.n).join(' · ') }), days = el('span', null, { className: 'fr-dd' });
    const mid = VOICE.h / 2, bar = (x, h, w, cls) => `<rect x="${(x - w / 2).toFixed(1)}" y="${(mid - h / 2).toFixed(1)}" width="${w}" height="${h.toFixed(1)}" rx="${w / 2}" class="${cls}"/>`;
    const pic = svg(VOICE.w, VOICE.h, vs.map(x => { const c = x.on ? 'v on' : 'v'; return `<g data-n="${+x.n}">${bar(x.x - 7, x.h * 0.6, 4, c + ' side')}${bar(x.x, x.h, 5, c)}${bar(x.x + 7, x.h * 0.6, 4, c + ' side')}</g>`; }).join(''), 'fr-v');
    pic.setAttribute('preserveAspectRatio', 'none');
    days.append(...vs.map(x => el('span', x.date.slice(8), { className: x.on ? 'on' : '' })));
    box.append(pic, days);
    // 最常错的三条规则，条的长短 = 一共错了几次（规则名本来就是法语，不翻）
    const top3 = [...s.rules].sort((a, b) => b.total - a.total).slice(0, 3), mx = Math.max(1, ...top3.map(r => r.total));
    const list = el('span', null, { className: 'fr-top3' });
    list.append(...top3.map(r => {
      const row = el('span', null, { className: 'fr-r' }), tr = el('span', null, { className: 'fr-tr' }), f = el('i');
      f.style.width = (100 * r.total / mx) + '%';
      tr.append(f);
      row.append(el('span', r.fr, { className: 'fr-name' }), tr, el('em', '×' + r.total));
      return row;
    }));
    const row = el('span', null, { className: 'fr-row' }); row.append(left, ...(vs.length ? [box] : []));
    frW.body.replaceChildren(row, ...(top3.length ? [list] : []));
  });

  // 健身：六个部位的雷达（最近 4 周每个部位练了几组）+ 本周几次 + 最近 8 周柱子 + 下一次练什么
  const gymW = tile('dw-gym', ['健身'], 'var(--d-red)', () => { location.hash = '#/gym'; });
  // 11-29 喝水：小格整块是一个按钮，按钮里不能再套按钮，所以「+」是叠在健身格右上角的另一个按钮（.gy 里绝对定位）
  const waterB = el('button', null, { type: 'button', className: 'hg-water', hidden: true, ariaLabel: '喝了一瓶水' });
  const Lt = ml => String(Math.round(ml / 100) / 10);
  let gbody = null;
  function drawWater(text) {
    const w = gbody?.goal && gbody.rings?.water;
    waterB.hidden = !w;
    if (w) waterB.replaceChildren(...(text ? [el('span', text)] : [el('span', Lt(w.value)), el('small', ` / ${Lt(w.target)}`), ' L']), el('b', '+')); // 手机上只留「1.5 L」
  }
  let sips = 0; // 还没记完的有几次
  waterB.onclick = async () => {
    sips++;
    waterB.ariaBusy = 'true';
    try {
      await gymW.write(async () => {
        try {
          const r = await postJson('/api/body/water');
          if (!r.ok) throw new Error('/api/body/water ' + r.status);
          const { ml } = await r.json();
          if (gbody?.rings?.water) { gbody.rings.water.value = ml; drawWater(); }
        } finally { if (!--sips) waterB.ariaBusy = null; }
      }, ['/api/body']);
    } catch { drawWater('没记上'); setTimeout(() => drawWater(), 2500); }
  };
  const drawBody = guard(unread(gymW, '读不到健身记录，稍后会自动再试'), (p, nx, vol, bd, w) => {
    const g = p.gym || [], wk = nx?.week; // 下一次没读到：留着这两格写「—」，读到了不撑高
    if (w?.days) week = w;
    gbody = bd;
    drawWater();
    // 接口每次都给全部肌群；缺了就是没读到，写「—」，不当成 0
    const known = vol?.chest != null, v = PARTS.map(([, ms]) => (known ? ms.reduce((a, m) => a + (vol[m] || 0), 0) : '—')), mx = known ? Math.max(...v) : 0;
    const pt = (i, s) => { const a = i / 6 * 2 * Math.PI - Math.PI / 2; return [(112 + 42 * s * Math.cos(a)).toFixed(1), (61 + 42 * s * Math.sin(a)).toFixed(1)]; };
    const poly = (f, cls) => `<polygon points="${PARTS.map((_, i) => pt(i, f(i)).join(',')).join(' ')}" class="${cls}"/>`;
    let s = [0.34, 0.67, 1].map(k => poly(() => k, 'hg-grid')).join('') + PARTS.map((_, i) => `<line x1="112" y1="61" x2="${pt(i, 1)[0]}" y2="${pt(i, 1)[1]}" class="hg-grid"/>`).join('');
    if (mx) s += poly(i => v[i] / mx, 'hg-area') + v.map((x, i) => `<circle cx="${pt(i, x / mx)[0]}" cy="${pt(i, x / mx)[1]}" r="2.8" class="hg-pt"/>`).join('');
    // 部位名用 HTML 放在雷达外圈
    const rad = el('span', null, { className: 'hg-rad', role: 'img', ariaLabel: known ? PARTS.map(([l], i) => `${l} ${v[i]}`).join(' · ') : '读不到近 4 周训练量' }), inn = el('span', null, { className: 'hg-in' });
    const net = svg(224, 122, s);
    net.setAttribute('preserveAspectRatio', 'xMidYMid slice'); // 窄框里裁掉两边留给部位名的空
    inn.append(net);
    const names = PARTS.map(([l], i) => { const [cls, y] = [['', 9], ['r', 27], ['r', 73], ['', 91], ['l', 73], ['l', 27]][i], t = el('span', null, { className: 'hg-l ' + cls }); t.dataset.n = v[i]; t.append(el('span', l), el('b', String(v[i]))); t.style.top = y + '%'; return t; });
    rad.append(inn, ...names);
    const side = el('span', null, { className: 'hg-side' });
    if (wk?.n || !nx) { // 这周没排训练就不写「0/0」
      const t = el('span', null, { className: 'hg-wk' });
      t.append(el('b', nx ? `${wk.done}/${wk.n}` : '—'), el('span', '次训练 · 本周')); side.append(t);
    }
    if (bd?.goal) { // 11-29 减脂目标：已减 x / 要减的 kg，一根细条
      const g = bd.goal, gl = el('span', null, { className: 'hg-goal' }), t = el('span', null, { className: 'hg-gt' }), bar = el('i'), f = el('b');
      const to = el('span', ` / ${g.lo === g.hi ? '' : fmtNum(g.lo) + '–'}${fmtNum(g.hi)}`, { className: 'hg-to' }); // 手机上只留已减多少
      t.append(el('span', bd.lost < 0 ? '多了' : '已减'), ' ', el('b', fmtNum(Math.abs(bd.lost))), to, ' kg');
      f.style.width = bd.progress * 100 + '%';
      bar.append(f);
      gl.append(t, bar);
      side.append(gl);
    }
    if (g.some(x => x.n)) {
      const top = Math.max(...g.map(x => x.n)), bars = el('span', null, { className: 'sp-bars', role: 'img', ariaLabel: '最近 8 周：' + g.map(x => x.n).join(' · '), title: '最近 8 周' });
      bars.append(...g.map((x, i) => { const b = el('i', null, { className: (i === g.length - 1 ? 'on' : '') + (x.n ? '' : ' zero') }); b.style.height = (x.n ? Math.max(20, 100 * x.n / top) : 8) + '%'; return b; }));
      side.append(bars);
    }
    const main = el('span', null, { className: 'hg-main' }); main.append(rad, side);
    const nxt = nx ? nextGym(nx, week?.days, ymd(new Date())) : { tag: '下一次', what: '—' }, next = el('span', null, { className: 'hg-next' });
    if (nxt) {
      const what = el('b'); what.append(...(nxt.j ? [nxt.j + ' '] : []), el('span', nxt.what), ...(nxt.min ? [' ', el('span', `${nxt.min} 分钟`)] : []));
      next.append(...(nxt.tag ? [el('span', nxt.tag), ' '] : []), what, ...(nxt.when ? [el('em', nxt.when)] : []));
    }
    gymW.body.replaceChildren(main, ...(nxt ? [next] : []));
  });

  // 课程：两层书架，一本 = 复习清单里的一项，做完的上色；下面每门课做了几项
  const courseW = tile('dw-course', ['课程'], 'var(--d-teal)', () => { location.hash = '#/review'; });
  const drawCourses = guard(unread(courseW, '读不到复习清单，稍后会自动再试'), (list, ws) => {
    if (Array.isArray(ws)) weights.splice(0, weights.length, ...ws);
    courseW.meta.textContent = '';
    const all = list.filter(c => c.total), a = all.reduce((s, c) => s + c.done, 0), b = all.reduce((s, c) => s + c.total, 0);
    if (!b) return courseW.body.replaceChildren(dim('还没有复习清单'));
    courseW.meta.textContent = `${a}/${b}`;
    // 按课程权重排，最重要的课名加粗；书架的先后和下面的名单一样
    const wt = Object.fromEntries(weights.map(w => [w.name, w.weight]));
    const sorted = [...all].sort((x, y) => (wt[y.name] || 0) - (wt[x.name] || 0)), topW = Math.max(0, ...sorted.map(c => wt[c.name] || 0));
    const hue = i => `var(--h-bk${i % 7 + 1})`, { books, boards } = shelf(sorted);
    const art = el('span', null, { className: 'cr-art', role: 'img', ariaLabel: `复习清单 ${b} 项，做完 ${a} 项` });
    art.append(svg(SHELF.w, SHELF.h, boards.map(y => `<path d="M8 ${y + 1} H${SHELF.w - 8}" class="bd"/>`).join('') + books.map(k => `<rect x="${k.x.toFixed(2)}" y="${k.y}" width="${k.w.toFixed(2)}" height="${k.h}" rx="${Math.min(1.6, k.w / 4).toFixed(2)}" class="bk${k.on ? ' on' : ''}" style="--k:${hue(k.c)}"/>`).join('')));
    const rows = sorted.map((c, i) => {
      const row = el('span', null, { className: 'cr' + ((wt[c.name] || 0) === topW && topW ? ' cr-top' : '') + (c.done >= c.total ? ' full' : '') });
      row.style.setProperty('--k', hue(i));
      row.append(el('i'), el('span', c.name, { className: 'cr-n' }), el('em', `${c.done >= c.total ? '✓ ' : ''}${c.done}/${c.total}`));
      return row;
    });
    // 底下一句：考试日期填了就说最近一门还剩几天；再说先从哪门开始（最近要考的就是它时不重复）
    const ex = all.filter(c => c.days_left >= 0 && c.days_left != null).sort((x, y) => x.days_left - y.days_left)[0], first = sorted[0].name;
    const foot = el('span', null, { className: 'cr-foot' });
    const exam = all[0].days_left === undefined ? '' : ex ? `${ex.name} 还有 ${ex.days_left} 天考试` : '考试日期还没填'; // undefined = 上次存的、隔了天，先不说
    if (exam) foot.append(el('span', exam));
    if (!ex || ex.name !== first) foot.append(exam && ' · ', el('span', '先复习'), ' ', el('b', first));
    const names = el('span', null, { className: 'cr-list' }); names.append(...rows);
    courseW.body.replaceChildren(art, names, foot);
  });

  // ===== 拼起来：DOM 顺序 = 读的顺序（先今天，再左栏、右栏）；三栏在 home.css，手机上栏打散重排 =====
  const home = el('div', null, { className: 'dash wait', ariaBusy: 'true' }), gy = el('div', null, { className: 'gy' });
  const col = (cls, ...xs) => { const c = el('div', null, { className: 'col ' + cls }); c.append(...xs); return c; };
  gy.append(gymW.box, waterB);
  home.append(hd, col('col-m', dayP.box), col('col-l', aiP.box, newsW.box), col('col-r', gy, frW.box, courseW.box, radarW.box));
  drawClock();

  // 一屏放不下时：图先缩到最矮（home.css 的 min-height），还不够就按这张单子从前往后一样样收，直到放得下；页面里不写「…」，也不切半行字
  const DROP = {
    '.col-l': ['.nw-x:nth-child(4)', '.nw-x', '.ai-fb', '.nw-strip', '.ai-goal', '.ai-thr', '.ai-pct'],
    '.col-r': ['.fr-r:nth-child(3)', '.fr-r:nth-child(2)', '.fr-top3', '.sp-bars', '.fr-dl', '.cr-foot', '.fr-spoke', '.rd-h-bars', '.hg-goal', '.cr:nth-child(n+6)', '.cr-art', '.fr-rate', '.cr:nth-child(n+4)', '.hg-next'],
    phone: ['.nw-strip', '.fr-rate', '.cr:nth-child(2)', '.fr-spoke', '.cr-list', '.hg-next', '.hg-goal', '.ai-next', '.rd-h-bars', '.nw-top', '.fr-l', '.rd-h-top', '.dd', '.df-late b'], // 日弧是压矮，不藏
  };
  function squeeze(box, over, list) {
    const off = [];
    for (const sel of list) {
      if (!over()) break;
      const xs = [...box.querySelectorAll(sel)].filter(x => !x.classList.contains('off'));
      xs.forEach(x => x.classList.add('off'));
      if (xs.length) off.push(xs);
    }
    for (const xs of off.reverse().slice(1)) { xs.forEach(x => x.classList.remove('off')); if (over()) xs.forEach(x => x.classList.add('off')); } // 收了也没用的放回来
  }
  // 站名：每站带百分比 → 只有「下一步」带 → 都不带 → 只画站点，取第一种不碰、不出框的
  function fitNet() {
    const c = aiNet.classList, bs = [...aiNet.querySelectorAll('.st b')];
    const ok = () => {
      const w = aiNet.clientWidth, at = bs.map(b => [b, parseFloat(b.parentNode.style.left) * w / 100, b.getBoundingClientRect().width]);
      for (let i = 0; i < at.length; i += 3) {
        const row = at.slice(i, i + 3).sort((a, b) => a[1] - b[1]), d = spread(row.map(x => x[1]), row.map(x => x[2]), w);
        if (!d) return false;
        row.forEach(([b], k) => { b.parentNode.style.translate = d[k] ? d[k].toFixed(1) + 'px' : ''; });
      }
      return true;
    };
    c.remove('tight', 'no-pct', 'only-dots');
    for (const k of ['tight', 'no-pct', 'only-dots']) { if (ok()) return; c.add(k); }
    bs.forEach(b => { b.parentNode.style.translate = ''; });
  }
  // 一行放不下：错题课少写一门
  function fitLines() {
    const hard = [...aiFb.querySelectorAll('.ai-hd')];
    hard.forEach(x => { x.hidden = false; });
    for (const x of hard.slice(1).reverse()) { if (x.parentNode.scrollWidth <= x.parentNode.clientWidth) break; x.hidden = true; }
  }
  const fits = [fitNet, fitLines];
  // 排版只在露出、换尺寸、多了少了一张卡时做，做完把每张卡钉住；之后内容换了只在自己那张里收（refit），不推别的卡
  const bottom = x => x.offsetTop + x.offsetHeight; // offset* 不算入场动画的位移
  const pinned = () => home.querySelectorAll('.col-l>*,.col-r>*'), unhide = box => box.querySelectorAll('.off').forEach(x => x.classList.remove('off'));
  const sizeOf = () => `${home.clientWidth}×${home.clientHeight}`;
  let laid = '', whole = false;
  function layout() {
    laid = sizeOf();
    whole = false;
    home.style.gridTemplateRows = '';
    pinned().forEach(x => { x.style.flex = x.style.height = ''; });
    fits.forEach(f => f());
    unhide(home);
    if (phone.matches) squeeze(home, () => bottom(radarW.box) > home.clientHeight + 1, DROP.phone);
    else for (const c of ['.col-l', '.col-r']) { const b = home.querySelector(c); squeeze(b, () => bottom(b.lastElementChild) > b.clientHeight + 1, DROP[c]); }
    fitList();
    if (phone.matches) home.style.gridTemplateRows = getComputedStyle(home).gridTemplateRows;
    else [...pinned()].map(x => [x, x.getBoundingClientRect().height]).forEach(([x, h]) => { x.style.flex = 'none'; x.style.height = h + 'px'; });
  }
  function refit() {
    if (laid !== sizeOf()) return layout();
    fits.forEach(f => f());
    for (const b of home.querySelectorAll(':is(.dp,.dw):not(.sk)')) {
      if (!b.offsetHeight) continue; // 这个尺寸不显示的卡，高 0 不是放不下
      const body = b.querySelector('.dw-b'), low = x => x.getBoundingClientRect().bottom;
      const over = () => Math.max(low(body), ...[...body.children].map(low)) > low(b) - parseFloat(getComputedStyle(b).paddingBottom) + 1;
      unhide(b);
      squeeze(b, over, phone.matches ? DROP.phone : DROP[b.closest('.col-l') ? '.col-l' : '.col-r']);
      if (over()) return layout(); // 收完还放不下，只好重排
    }
    fitList();
  }
  let fitQ = 0;
  const fitSoon = all => {
    whole ||= all === true;
    cancelAnimationFrame(fitQ);
    fitQ = requestAnimationFrame(() => { if (home.classList.contains('wait')) return; if (whole) layout(); else refit(); });
  };
  // 卡片重画、窗口或字体变了都重新量；每秒跳的「还剩」、钟、日弧和「还有 N 件」不算（它们高度固定，算进来会自己触发自己）
  const seen = new MutationObserver(ms => { if (ms.some(m => m.target.isConnected && !m.target.closest?.('.hd,.dd,.dl-more,[data-tick]'))) fitSoon(ms.some(m => m.target.classList.contains('col'))); });
  const size = new ResizeObserver(() => { if (laid !== sizeOf()) fitSoon(true); });
  // 没人看着的时候重排一次，钉久了的高度跟上内容；手机从后台回来先对一次钟，日期变了马上换天
  const away = () => { if (!document.hidden) tick(); else if (!home.classList.contains('wait')) layout(); };
  document.addEventListener('visibilitychange', away);
  document.fonts?.addEventListener('loadingdone', fitSoon); // 宋体按字分片下载，一页会到好几次
  onLeave(() => { seen.disconnect(); size.disconnect(); document.fonts?.removeEventListener('loadingdone', fitSoon); cancelAnimationFrame(fitQ); document.removeEventListener('visibilitychange', away); });

  // 每张卡的第一次取数。可选的本机小卡：画卡、取数、出错兜底、放不下时先收什么都由它自己写（往 DROP、fits 里插）
  const firsts = [
    feed(dayP, ['schedule', 'log'], ['/api/today', '/api/log'], drawDay, (u, opt) => load(u === '/api/log' ? `${u}?start=${ymd(new Date())}&end=${ymd(new Date())}` : u, opt)),
    feed(aiP, ['map'], ['/api/route'], drawAI),
    feed(newsW, ['weekly'], ['/api/weekly'], drawWeekly),
    feed(gymW, ['log', 'gym', 'schedule'], ['/api/progress', '/api/gym/next', '/api/gym/volume', '/api/body', '/api/week'], drawBody),
    feed(frW, [], ['/api/french/stats', '/api/french/today'], drawFrench),
    feed(courseW, ['review'], ['/api/review', '/api/review/weights'], drawCourses),
    feed(radarW, ['radar'], ['/api/radar/domains'], drawRadar, qGet),
    extra.home?.({ home, before: newsW.box, tile, el, qGet, alive, every, guard, DROP, fits }),
  ].filter(Boolean); // 没有可选卡的那格不算「到了一个」
  // 什么时候露：上次的内容够一半，一搭好就露；不够就等新的，到齐、或过半后 300 毫秒没有新的、或第一个到了 1.2 秒，一起露。
  // 先到先露会先撑后挤、满屏跳；等最慢的那个又要干等。没到的那张先占着位子
  if (home.querySelectorAll('.sk').length <= home.querySelectorAll('.dp,.dw').length / 2) home.classList.remove('wait');
  root.append(home);
  if (!home.classList.contains('wait')) layout();
  seen.observe(home, { childList: true, subtree: true });
  size.observe(home);
  every(tick, 1000);
  every(drawPlan, 60000); // 过了点的变成过去、下一件的倒计时按分钟走

  let got = 0, quiet, late;
  const show = () => { if (home.classList.contains('wait')) { home.classList.remove('wait'); layout(); } };
  onLeave(() => { clearTimeout(quiet); clearTimeout(late); });
  await Promise.all(firsts.map(p => Promise.resolve(p).catch(err => console.error(err)).then(() => {
    if (!alive()) return;
    clearTimeout(quiet);
    if (++got === 1) late = setTimeout(show, 1200);
    if (got === firsts.length) show(); else if (got * 2 > firsts.length) quiet = setTimeout(show, 300);
  })));
  if (alive()) home.removeAttribute('aria-busy');
}
