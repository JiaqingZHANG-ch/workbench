import { el, shown, tidy, minutes, endMin, kindName, openModal, closeModal } from './ui.js';
import { ymd } from './plan.js';

const WD = ['日', '一', '二', '三', '四', '五', '六'];
const MONTH = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十', '十一', '十二'].map(m => m + '月');
const H0 = 6 * 60, H1 = 23 * 60;
const span = r => [minutes(r[0]), endMin(r)];

// 日历卡头上的日期范围，例如 22 – 28 十一月
export function range(days) {
  const a = new Date(days[0].date + 'T12:00'), b = new Date(days[6].date + 'T12:00');
  const r = el('div', null, { className: 'range' });
  if (a.getMonth() === b.getMonth()) r.append(`${a.getDate()} – ${b.getDate()}`, el('small', MONTH[a.getMonth()]));
  else r.append(`${a.getDate()} ${MONTH[a.getMonth()]} – ${b.getDate()} ${MONTH[b.getMonth()]}`);
  return r;
}

// 重叠的行分到不同的道；一组连锁重叠的行共用同一个 lanes
export function lanes(rows) {
  const out = [], sorted = rows.map(row => ({ row, s: span(row)[0], e: span(row)[1] })).sort((a, b) => a.s - b.s);
  let group = [], ends = [], gEnd = -1;
  const flush = () => { group.forEach(g => (g.lanes = ends.length)); out.push(...group); group = []; ends = []; };
  for (const it of sorted) {
    if (group.length && it.s >= gEnd) flush();
    let lane = ends.findIndex(e => e <= it.s);
    if (lane < 0) lane = ends.length;
    ends[lane] = it.e;
    gEnd = Math.max(gEnd, it.e);
    group.push({ row: it.row, lane });
  }
  flush();
  return out;
}

// 完成记录的键：和后端 log.norm 同一条规则（空白压成一个空格）
export const norm = t => t.split(/\s+/).filter(Boolean).join(' ');
export const doneKey = (date, row) => `${date}|${row[0]}|${norm(row[2])}`;

const hm = m => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
const KINDS = ['class', 'must', 'proj', 'flex', 'life'];
const daySelect = (days, cur) => {
  const sel = el('select', null, { className: 'text', ariaLabel: '哪一天' });
  sel.append(...days.map(dd => { const z = new Date(dd + 'T12:00'); return el('option', `周${WD[z.getDay()]} ${z.getDate()}日`, { value: dd, selected: dd === cur }); }));
  return sel;
};
const kindSelect = cur => {
  const sel = el('select', null, { className: 'text', ariaLabel: '类型' });
  sel.append(...KINDS.map(kk => el('option', kindName(kk), { value: kk, selected: kk === cur })));
  return sel;
};

// 点开一件事：标题、时间、步骤、为什么这样排、去做的链接；有 actions 时下面能打勾（可写一句做了什么）、改时间文字、挪到明天、删掉
// actions = { done, onDone(day,row,on,note), onEdit(op), days（这一周的日期，改时间用）,
//             links(row) → [{href,text}], more(day,row) → Promise<节点[]>|null（打开后再补的详解，比如健身动作单） }
export function detail(day, row, actions = {}) {
  const { done = false, onDone, onEdit, days = [], links, more } = actions;
  const [s, e, t, k] = row, dt = new Date(day.date + 'T12:00');
  const chip = el('span', kindName(k), { className: 'chip' });
  chip.style.setProperty('--c', `var(--k-${k})`);
  const tm = el('div', s + (e ? ' – ' + e : ''), { className: 'tm' });
  tm.append(el('small', `周${WD[dt.getDay()]} · ${dt.getMonth() + 1}月${dt.getDate()}日`));
  const x = el('button', '×', { type: 'button', className: 'x', ariaLabel: '关闭' });
  x.onclick = closeModal;
  const nodes = [x, chip, el('h3', tidy(shown(t))), tm];
  const parts = shown(t).split(/；|→/).map(p => p.trim()).filter(Boolean);
  if (parts.length > 1) {
    const ol = el('ol', null, { className: 'steps' });
    ol.append(...parts.slice(1).map(p => el('li', p)));
    nodes.push(el('span', '步骤', { className: 'lbl' }), ol);
  } else if (tidy(shown(t)) !== shown(t)) nodes.push(el('p', shown(t)));
  if (day.head) {
    const p = el('p', null, { className: 'dim' });
    p.append(el('span', '当天', { className: 'lbl' }), shown(day.head));
    nodes.push(p);
  }
  if (day.note && k !== 'life') nodes.push(el('span', '为什么这样排', { className: 'lbl' }), el('p', shown(day.note), { className: 'dim' }));
  const extra = more && more(day, row);
  if (extra) {
    const slot = el('div', null, { className: 'more' });
    extra.then(ns => slot.replaceChildren(...ns), () => {});
    nodes.push(slot);
  }
  const go = (links && links(row)) || [];
  if (go.length) {
    const box = el('div', null, { className: 'golinks' });
    box.append(...go.map(g => {
      const a = el('a', g.text, { className: 'golink', href: g.href });
      if (g.href.startsWith('#')) a.onclick = closeModal;
      return a;
    }));
    nodes.push(box);
  }
  const msg = el('p', null, { className: 'err', role: 'alert' });
  const run = async (btn, fn) => {
    btn.disabled = true;
    msg.textContent = '';
    try { await fn(); closeModal(); } catch (err) { msg.textContent = err.message || '没改成，稍后再试'; btn.disabled = false; }
  };
  // ① 完成
  if (onDone && k !== 'life') {
    const box = el('div', null, { className: 'acts' });
    if (done) {
      const b = el('button', '✓ 已完成 · 点这里撤销', { type: 'button', className: 'btn' });
      b.onclick = () => run(b, () => onDone(day, row, false));
      box.append(b);
    } else {
      const note = el('input', null, { className: 'text wide', placeholder: '做了什么、做到哪了（可不写）', maxLength: 200, ariaLabel: '备注' });
      const b = el('button', '标记完成', { type: 'button', className: 'btn primary' });
      b.onclick = () => run(b, () => onDone(day, row, true, note.value));
      note.onkeydown = ev => { if (ev.key === 'Enter') b.click(); };
      box.append(note, b);
    }
    nodes.push(box);
  }
  // ② 改：没做挪到明天 / 改时间文字 / 删。课不给改（用户 11-26 硬规则：时间跟老师的课表一模一样）
  if (onEdit && k === 'class') nodes.push(el('p', '课的时间是老师定的，不能挪', { className: 'note' }));
  else if (onEdit) {
    const base = { day: day.date, start: s, title: t };
    const di = days.indexOf(day.date);
    if (di >= 0 && di < days.length - 1) {
      const quick = el('div', null, { className: 'acts' });
      const b = el('button', '没做 → 挪到明天同一时间', { type: 'button', className: 'btn' });
      b.onclick = () => run(b, () => onEdit({ op: 'move', ...base, to_day: days[di + 1], to_start: s, to_end: e }));
      quick.append(b);
      nodes.push(quick);
    }
    const form = el('details', null, { className: 'editbox' });
    form.append(el('summary', '改时间、改文字、删掉'));
    const dSel = daySelect(days, day.date), kSel = kindSelect(k);
    const sIn = el('input', null, { type: 'time', className: 'text', value: s, step: 900, ariaLabel: '开始' });
    const eIn = el('input', null, { type: 'time', className: 'text', value: e, step: 900, ariaLabel: '结束' });
    const tIn = el('input', null, { className: 'text wide', value: t, ariaLabel: '做什么' });
    const row1 = el('div', null, { className: 'frow' });
    row1.append(dSel, sIn, el('span', '–'), eIn, kSel);
    const save = el('button', '保存', { type: 'button', className: 'btn primary' }), del = el('button', '删掉这件', { type: 'button', className: 'btn danger' });
    save.onclick = () => run(save, async () => {
      const renamed = tIn.value.trim() !== t.trim();
      if (renamed || kSel.value !== k) await onEdit({ op: 'update', ...base, new_title: tIn.value, kind: kSel.value });
      if (dSel.value !== day.date || sIn.value !== s || eIn.value !== e)
        await onEdit({ op: 'move', ...base, title: renamed ? tIn.value : t, to_day: dSel.value, to_start: sIn.value, to_end: eIn.value });
    });
    del.onclick = () => { if (confirm('删掉「' + tidy(shown(t)) + '」？')) run(del, () => onEdit({ op: 'delete', ...base })); };
    const row2 = el('div', null, { className: 'acts' });
    row2.append(save, del);
    form.append(row1, tIn, row2);
    nodes.push(form);
  }
  nodes.push(msg);
  return nodes;
}

// 加一件：双击日历空白处或点「+ 加一件」
export function addForm(date, start, days, onEdit) {
  const x = el('button', '×', { type: 'button', className: 'x', ariaLabel: '关闭' });
  x.onclick = closeModal;
  const m = minutes(start), dSel = daySelect(days, date), kSel = kindSelect('proj');
  const sIn = el('input', null, { type: 'time', className: 'text', value: start, step: 900, ariaLabel: '开始' });
  const eIn = el('input', null, { type: 'time', className: 'text', value: hm(Math.min(m + 60, 23 * 60 + 45)), step: 900, ariaLabel: '结束' });
  const tIn = el('input', null, { className: 'text wide', placeholder: '做什么，比如：R Markdown 练习 TP2', ariaLabel: '做什么' });
  const row1 = el('div', null, { className: 'frow' });
  row1.append(dSel, sIn, el('span', '–'), eIn, kSel);
  const msg = el('p', null, { className: 'err', role: 'alert' }), ok = el('button', '加进日程', { type: 'button', className: 'btn primary' });
  ok.onclick = async () => {
    ok.disabled = true;
    try { await onEdit({ op: 'add', day: dSel.value, start: sIn.value, end: eIn.value, title: tIn.value, kind: kSel.value }); closeModal(); }
    catch (err) { msg.textContent = err.message || '没加上'; ok.disabled = false; }
  };
  tIn.onkeydown = ev => { if (ev.key === 'Enter') ok.click(); };
  const acts = el('div', null, { className: 'acts' });
  acts.append(ok);
  openModal([x, el('h3', '加一件事'), row1, tIn, acts, msg]);
  tIn.focus();
}

// done：已完成的键（doneKey）；actions：见 detail；onMove(day,row,到哪天,开始,结束)：鼠标拖动 / 拖底边；onAdd(日期,开始)：双击空白
export function weekCalendar(week, { now, height, mode, dayIndex = 0, animate = true, done = new Set(), actions = {}, onMove, onAdd }) {
  const days = mode === 'day' ? [week.days[dayIndex]] : week.days;
  const nowM = now.getHours() * 60 + now.getMinutes(), today = ymd(now);
  const px = m => (Math.min(Math.max(m, H0), H1) - H0) / (H1 - H0) * height;
  const toMin = y => H0 + y / height * (H1 - H0);
  const snap = m => Math.round(m / 15) * 15;
  const grid = el('div', null, { className: 'grid' + (mode === 'day' ? ' one' : '') + (animate ? '' : ' still') });
  grid.append(el('div'));
  for (const d of days) {
    const dt = new Date(d.date + 'T12:00'), h = el('div', WD[dt.getDay()], { className: 'dh' + (d.date === today ? ' today' : '') });
    h.append(el('b', dt.getDate()));
    grid.append(h);
  }
  const hrs = el('div', null, { className: 'hours' });
  hrs.style.height = height + 'px';
  // 格子够高（手机的时间线）每小时一个「07:00」，不然隔两小时写个数字
  const hourly = height / ((H1 - H0) / 60) >= 48;
  for (let t = hourly ? 7 : 8; t <= 22; t += hourly ? 1 : 2) { const s = el('span', hourly ? hm(t * 60) : t); s.style.top = px(t * 60) + 'px'; hrs.append(s); }
  grid.append(hrs);
  days.forEach((d, di) => {
    const isToday = d.date === today, col = el('div', null, { className: 'col' + (isToday ? ' today' : '') });
    col.dataset.date = d.date;
    col.style.height = height + 'px';
    col.style.setProperty('--hh', height / ((H1 - H0) / 60) + 'px'); // 每小时一条细线
    if (!d.rows.length) col.append(el('div', '还没排', { className: 'empty' }));
    if (onAdd) col.ondblclick = ev => { if (ev.target === col || ev.target.classList.contains('empty')) onAdd(d.date, hm(Math.min(snap(toMin(ev.offsetY)), 23 * 60))); };
    const floor = {}; // 每道上一个块的底边：连着的短块撑到 14px 后会叠住，往下让一点
    const place = (row, lane, n, i) => {
      const [sm, em] = span(row), k = row[3], key = k === 'life' ? 'life' : lane;
      if (em <= H0) return;
      // 短于 55 分钟的（习惯这类）至少 14px 高、只放一行小字；够高的块标题可以折成两行
      const top = Math.min(height - 14, Math.max(px(sm), floor[key] ?? 0));
      const h = Math.max(14, px(em) - top - 2), when = row[0] + (row[1] ? '–' + row[1] : '');
      floor[key] = top + h + 2;
      // 36px 放得下时间加一行标题；按天看时短的事够高也给两行。格子很高（手机时间线）时要 50px 才放得下时间加两行，不够就一行、时间只写开始
      const size = h >= (hourly ? 50 : 36) && (mode === 'day' || em - sm >= 55) ? ' tall' : em - sm < 55 ? ' short' : '';
      const ok = done.has(doneKey(d.date, row));
      const b = el('div', null, { className: 'ev ' + k + size + (isToday && em <= nowM ? ' past' : '') + (ok ? ' done' : ''), title: when + ' ' + shown(row[2]) + (ok ? ' · 已完成' : '') });
      if (k !== 'life') b.append(el('time', mode === 'day' && !(hourly && size !== ' tall') ? when : row[0]), el('span', mode === 'day' ? shown(row[2]) : tidy(shown(row[2])), { className: 't' }));
      else if (mode === 'day') b.append(el('span', tidy(shown(row[2])), { className: 't' })); // 按天看时宽，吃饭睡觉也写上一行灰字
      b.style.cssText = `--c:var(--k-${k});top:${top}px;height:${h}px;` +
        `left:calc(3px + (100% - 6px) * ${lane} / ${n});width:calc((100% - 6px) / ${n} - 2px);animation-delay:${di * .03 + Math.min(i, 8) * .004}s`;
      let dragged = false;
      b.onclick = () => { if (dragged) { dragged = false; return; } openModal(detail(d, row, { ...actions, done: ok })); };
      if (onMove && row[1] && k !== 'class') {
        if (k !== 'life') b.append(el('i', null, { className: 'rz', title: '往下拖改结束时间' }));
        // 只接鼠标：触屏上拖会和滚动打架，手机上点开用「改时间」
        b.onpointerdown = e0 => {
          if (e0.pointerType !== 'mouse' || e0.button !== 0) return;
          e0.preventDefault(); // 不然按住拖会变成选中文字
          b.setPointerCapture(e0.pointerId); // 一按下就锁定：拖得快、第一下就离开这个块也收得到移动
          const resize = e0.target.classList.contains('rz'), y0 = e0.clientY, x0 = e0.clientX, cr0 = col.getBoundingClientRect();
          let moving = false, target = col, dm = 0;
          const reset = () => { b.classList.remove('drag'); b.style.transform = ''; b.style.height = h + 'px'; delete b.dataset.when; };
          const move = ev => {
            if (!moving && Math.abs(ev.clientY - y0) + Math.abs(ev.clientX - x0) < 5) return;
            if (!moving) { moving = true; b.classList.add('drag'); grid.classList.add('dragging'); }
            dm = snap((ev.clientY - y0) / height * (H1 - H0));
            if (resize) { dm = Math.max(dm, 15 - (em - sm)); b.style.height = Math.max(14, h + dm / (H1 - H0) * height) + 'px'; }
            else {
              dm = Math.min(Math.max(dm, H0 - sm), H1 - em);
              const c = document.elementsFromPoint(ev.clientX, ev.clientY).find(n => n.classList && n.classList.contains('col')) || target;
              if (c !== target) { target.classList.remove('drop'); target = c; }
              target.classList.toggle('drop', target !== col);
              b.style.transform = `translate(${target.getBoundingClientRect().left - cr0.left}px,${dm / (H1 - H0) * height}px)`;
            }
            b.dataset.when = resize ? `${row[0]}–${hm(em + dm)}` : `${hm(sm + dm)}–${hm(em + dm)}`;
          };
          const up = async () => {
            b.removeEventListener('pointermove', move);
            target.classList.remove('drop');
            grid.classList.remove('dragging');
            if (!moving) return;
            dragged = true;
            const to = target.dataset.date || d.date;
            if (!dm && to === d.date) return reset();
            try { await onMove(d, row, to, hm(resize ? sm : sm + dm), hm(em + dm)); }
            catch (err) { reset(); alert(err.message || '没挪成'); }
          };
          b.addEventListener('pointermove', move);
          b.addEventListener('pointerup', up, { once: true });
          b.addEventListener('pointercancel', up, { once: true });
        };
      }
      col.append(b);
    };
    if (mode === 'day') d.rows.filter(r => r[3] === 'life').forEach((r, i) => place(r, 0, 1, i));
    lanes(d.rows.filter(r => r[3] !== 'life')).forEach((x, i) => place(x.row, x.lane, x.lanes, i));
    if (isToday) { const n = el('div', null, { className: 'nowline' }); n.style.top = px(nowM) + 'px'; col.append(n); }
    grid.append(col);
  });
  return grid;
}
