// 健身页的教练：训练卡里的一行话 + 点开的抽屉（对话、改动、关于教练、填 key）。改什么、数字多少全由后端给，这里只画。
// 他说的话、教练的话、记忆、原因都带 data-no-i18n：翻译引擎会把认不得的中文报进待译清单，这些是私人的。
import { el, getJson, postJson, openModal, closeModal, lockModal, afterModal, fmtNum } from '../ui.js';
import { bi, tr } from '../i18n.js';
import { icon, shut, nameOf, tired, pickedKind } from './train.js';
import { laterDay, received, said, unsay } from '../gym-logic.js';

const FR = () => document.documentElement.classList.contains('bi');
const L = (zh, fr, en) => (FR() ? bi(fr, zh, en) : zh); // 带数字的句子：单复数字典换不了，三种话在这里给全
const T = zh => (FR() ? tr(zh) || zh : zh); // 元素已经在页面上时改属性，翻译引擎看不到
const ymd = d => d.toLocaleDateString('sv');
const pl = (n, one, many) => `${n} ${n < 2 ? one : many}`;
const raw = (t, cls = '', tag = 'span') => { const e = el(tag, t, { className: cls }); e.dataset.noI18n = ''; return e; };
const node = (tag, cls, ...kids) => { const e = el(tag, null, { className: cls }); e.append(...kids.filter(k => k != null)); return e; };
const btn = (cls, text, fn, more) => { const b = el('button', null, { type: 'button', className: cls, ...more }); if (text) b.append(el('span', text)); b.onclick = fn; return b; };
const name = (zh, fr) => raw(nameOf({ zh, fr }));
const comma = () => (FR() ? ', ' : '、');
const gap = () => (FR() ? ' ' : ''); // 「不排面拉」中文不空格
const KEYED = new Set(['no_key', 'bad_key', 'no_credit']); // 换个 key 就能好的三种
const FAIL = '没改成，稍后再试';

// 只放内存里（切页还在，刷新就没了）：没发出去的字、正在等的那句、上一次没成的原因。不进 localStorage
const S = { draft: '', about: null, pending: null, down: null, ui: null };

// 「少 2 个动作、少 8 组」：三种话各一句
function delta(c) {
  const out = [[], [], []], put = ([a, b], zh, fr, en) => {
    const n = Math.abs(b - a), less = b < a;
    if (!n) return;
    out[0].push(`${less ? '少' : '多'} ${n} ${zh}`);
    out[1].push(`${less ? '−' : '+'}${pl(n, ...fr)}`);
    out[2].push(`${less ? '−' : '+'}${n} ${en[+(n > 1)]}`);
  };
  if (c.totals) {
    put(c.totals.items, '个动作', ['exercice', 'exercices'], ['exercise', 'exercises']);
    put(c.totals.sets, '组', ['série', 'séries'], ['set', 'sets']);
  }
  const n = c.changes.length;
  return out[0].length ? [out[0].join('、'), out[1].join(', '), out[2].join(', ')] : [`改了 ${n} 处`, pl(n, 'changement', 'changements'), `${n} ${n > 1 ? 'changes' : 'change'}`];
}
// 休息 / 轻松有氧 / 先别练 的标题
const restTitle = (c, isToday) => (c.acute ? '今天先别练' : c.mode !== 'cardio' ? (isToday ? '今天休息' : '下一次休息')
  : c.cardio_min ? L(`轻松有氧 ${c.cardio_min} 分钟`, `Cardio léger, ${c.cardio_min} min`, `Easy cardio, ${c.cardio_min} min`) : '轻松有氧');
export const resting = d => !!d.coach && d.coach.mode !== 'train';

const kg = w => `${fmtNum(w)} kg`;
const setsWord = n => L(`${n} 组`, pl(n, 'série', 'séries'), `${n} ${n > 1 ? 'sets' : 'set'}`);
const reps = r => (r[0] === r[1] ? `${r[0]}` : `${r[0]}–${r[1]}`);
// 一项改动右边的字：不练了 / 先停 / 4 → 3 组 / 30 → 25 kg …
function what(c) {
  if (c.type === 'drop') return [el('span', '不练了')];
  if (c.type === 'pause') return [el('span', '先停', { className: 'warn' })];
  if (c.type === 'add') return [node('span', '', setsWord(c.sets[1]))];
  const out = [];
  if (c.sets && c.sets[0] !== c.sets[1]) { const [a, b] = c.sets; out.push(L(`${a} → ${b} 组`, `${a} → ${pl(b, 'série', 'séries')}`, `${a} → ${b} ${b > 1 ? 'sets' : 'set'}`)); }
  if (c.weight) out.push(`${fmtNum(c.weight[0])} → ${kg(c.weight[1])}`);
  if (c.reps) { const [a, b] = c.reps.map(reps); out.push(L(`${a} → ${b} 次`, `${a} → ${b} reps`, `${a} → ${b} reps`)); }
  if (!out.length && c.sets) out.push(setsWord(c.sets[1])); // 换了动作、组数没变
  return out.map(x => node('span', '', x));
}
// 动作格第二行：「3 组 · 原来 4 组」「换掉了 绳索下压」；没变过的返回 null，照旧写组数次数
export function tileNote(d, x) {
  const c = d.coach?.changes?.find(y => y.id === x.id);
  if (!c) return null;
  if (c.type === 'swap') return [el('span', '换掉了'), ' ', name(c.from_zh, c.from_fr)];
  if (c.type === 'add') return [el('span', '新加的'), ' · ', setsWord(c.sets[1])];
  const side = i => [c.sets && setsWord(c.sets[i]), c.weight && kg(c.weight[i]), !c.sets && !c.weight && c.reps && L(`${reps(c.reps[i])} 次`, `${reps(c.reps[i])} reps`, `${reps(c.reps[i])} reps`)]
    .filter(Boolean).flatMap((t, j) => (j ? [' ', t] : [t]));
  return [...side(1), ' · ', el('span', '原来'), ' ', ...side(0)];
}

const DOWN_ROW = { no_key: '教练还没接上，照原计划练', bad_key: 'key 用不了了，照原计划练', no_credit: '教练的额度用完了，照原计划练',
  cap: '这个月聊到上限了，下月 1 号恢复', offline: '没连上，照原计划练', error: '教练这边出错了，照原计划练' };
const DOWN_SAY = { no_key: '教练还没接上', bad_key: '这个 key 用不了了', no_credit: '这个 key 没有额度了', offline: '没连上', error: '教练这边出错了，要修' };

// ctx：{ reload（重读整页数据）, toast(字或节点, 按钮), box（页面容器，关抽屉后焦点回到那一行） }
export function mountCoach(ctx) {
  let d = null, data = null, view = 'talk', keyForm = null, keyMsg = '', poll = 0, ui = null; // ui = 抽屉开着时的几个节点
  S.ui = { reload: ctx.reload, paint: () => paint() };
  const here = () => data?.key?.here;
  const down = () => S.down?.state || (!data ? 'offline' : data.state !== 'ok' ? data.state : null);
  const busy = () => !!S.pending || !!data?.busy;
  const lastCard = () => data?.messages.at(-1)?.card;
  const isToday = day => !day || day === ymd(new Date());
  const post = async (url, body) => { try { const r = await postJson('/api/gym/coach/' + url, body); return r.ok ? await r.json() : null; } catch { return null; } };
  const undo = (url, body) => ['撤销', async () => { if (!await post(url, body)) ctx.toast(FAIL); ctx.reload(); }];

  // ---- 说一句话：关了抽屉、切了页也接着等，回来画在当时开着的那一页上 ----
  async function say(text) {
    text = text.trim();
    if (busy() || !text) return;
    const kind = pickedKind(), about = S.about, was = S.down?.kept ? S.down : null;
    Object.assign(S, { draft: '', about: null, down: null, pending: { text, at: Date.now() } });
    keyMsg = '';
    S.ui.paint();
    ctx.box.querySelector('.gy-wo>.gy-cr')?.replaceWith(row()); // 卡上那行（矮手机是圆钮）马上写「教练在想」，关掉抽屉也看得到
    ctx.box.querySelector('.gy-wo>.gy-lb>.gy-cbtn')?.replaceWith(roundBtn());
    const slow = setTimeout(() => S.ui.paint(), 15000);
    let r, mark = { text, last: data?.messages.at(-1)?.id ?? 0 };
    try {
      if (was || !data) { // 上次断在半路，后端可能其实收到了：先看一眼再发，不然重复花钱、重复减组
        mark = was || { text, last: Infinity };
        const t = await getJson('/api/gym/coach');
        if (received(was, t.messages)) r = { status: 'got' };
        else if (was && t.busy) r = { status: was.state };
        else mark = { text, last: t.messages.at(-1)?.id ?? 0 };
      }
      if (!r) {
        const res = await postJson('/api/gym/coach', { text, ...(kind ? { kind } : {}), ...(about ? { about } : {}) }, 'POST', 330000); // 后端最多想两轮，每轮 120 秒，前面还可能排着一句
        r = res.ok ? await res.json() : { status: 'error' };
      }
    } catch { r = { status: 'offline' }; }
    clearTimeout(slow);
    S.pending = null;
    if (!r.card) { // 没进对话：话放回输入框（等的时候又打了字就接在后面）；上次那句其实收到了，就只放回后来加的
      S.draft = [r.status === 'got' ? unsay(text, was.text) : text, S.draft].filter(Boolean).join('\n');
      if (r.status !== 'got') S.about = about;
      else if (S.draft) ctx.toast('刚才那句已经收到了，这句还没发');
    }
    if (r.status === 'offline' || r.status === 'error') S.down = { state: r.status, kept: !r.card, ...mark };
    await S.ui.reload();
    S.ui.paint();
  }
  const retry = () => { if (S.down?.kept && S.draft.trim()) return say(S.draft); S.down = null; ctx.reload(); };

  // ---- 马上生效的几个按钮 ----
  async function reset() {
    const r = await post('reset', {});
    if (!r) return ctx.toast(FAIL);
    if (!ui) closeModal(); // 在动作单里点的：那张还是旧内容，关掉
    ctx.toast('今天和后面几天都回到原计划了', r.n ? undo('reset', { undo: r.undo }) : undefined); // 别处已经撤过了：没有可撤销的
    await ctx.reload();
  }
  async function heal(region) {
    const ok = !!await post('heal', { region });
    if (ok && !ui) closeModal();
    ctx.toast(ok ? '恢复了' : FAIL);
    if (ok) await ctx.reload();
    return ok;
  }
  async function forget(m) {
    if (!await post('forget', { id: m.id })) return ctx.toast(FAIL);
    ctx.toast(node('span', '', el('span', '忘掉了：'), gap(), raw(m.text)), undo('forget', { id: m.id, undo: true }));
    ctx.reload();
  }

  // ---- 训练卡里的一行 ----
  const question = due => `${due.day === ymd(new Date()) ? '今天' : '昨天'} J${due.kind[1]} 练得怎么样？`;
  // 这会儿该说哪件事：那一行和圆钮共用这个先后。等回话排在休息前面：歇着已经有一整块写着，等回话只有这里说
  function mood() {
    if (busy()) return 'busy';
    if (down() && !d.coach?.edited && !resting(d)) return 'down';
    const dn = down(); // 密钥失效、到上限：点进去回不了话，别说在等他回
    if (lastCard()?.status === 'ask' && !KEYED.has(dn) && dn !== 'cap') return 'ask';
    if (resting(d)) return 'rest';
    if (d.coach?.changes?.length) return 'changed';
    if (d.coach?.note) return 'note';
    if (data?.edited) return 'later'; // 只改了后面几天
    return d.tired ? 'tired' : ''; // 睡得少、今天自动减一组
  }
  function rowSays() { // [一句话, 右边的小字]
    const c = d.coach, dn = down(), today = isToday(d.day), now = mood();
    if (now === 'busy') return ['教练在想今天怎么改…'];
    if (now === 'down') return [DOWN_ROW[dn], KEYED.has(dn) ? here() && (dn === 'no_key' ? '接上' : '换 key') : dn !== 'cap' && '再试一次'];
    if (now === 'ask') return ['教练在等你回一句'];
    if (now === 'rest') return [today ? '教练改过今天的计划' : '教练改过下一次的计划', '看改动'];
    if (now === 'changed') {
      const t = c.totals, by = t ? t.sets[1] - t.sets[0] || t.items[1] - t.items[0] : 0, [zh, fr, en] = delta(c);
      const how = by < 0 ? ['轻一点', 'Allégé', 'Lighter'] : by > 0 ? ['多练一点', 'Un peu plus', 'A bit more'] : ['微调', 'Ajusté', 'Adjusted'];
      const day = today ? '今天' : '下一次', rest = `${how[0]}：${zh}`; // 手机上放不下，卡头已经写了哪天，省掉这两个字
      return [FR() ? bi(`${how[1]} : ${fr}`, day + rest, `${how[2]}: ${en}`)
        : node('span', '', el('span', day, { className: 'lg' }), rest), '看改动'];
    }
    if (now === 'note') return [c.note];
    if (now === 'later') return ['后面几天改过了', '看改动'];
    const m = d.tired?.sleep_min;
    if (d.tired) return [m != null ? `昨晚睡了 ${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}，今天每项少一组。还累就说` : '今天每项少一组。还累就说'];
    return ['今天怎么样？累、疼、赶时间，直接说'];
  }
  function row() {
    const due = d.feedback_due;
    if (due && !busy()) return askRow(due);
    const [text, pill] = rowSays();
    const b = btn('gy-cr' + (busy() ? ' busy' : ''), null, () => { open(); if (pill === '再试一次') retry(); });
    b.append(icon('whistle'), node('span', 't', text instanceof Node ? text : el('span', text)), ...(pill ? [el('span', pill, { className: 'gy-cp' })] : []));
    return b;
  }
  // 练完问一句：点一下就存，不靠 AI；点问题那半边是直接说
  function askRow(due) {
    const box = el('div', null, { className: 'gy-cr gy-fb', role: 'group', ariaLabel: question(due) }), t = el('span', question(due), { className: 't' });
    const q = btn('gy-cq', null, () => { S.about = due.day; open(); });
    q.append(icon('whistle'), t);
    const chips = [['good', '状态好', '好'], ['ok', '一般'], ['tired', '累']].map(([v, long, short]) => {
      const b = btn('gy-fb-c', null, async () => {
        chips.forEach(x => (x.disabled = true));
        let ok = false;
        try { ok = (await postJson('/api/gym/feedback', { day: due.day, state: v })).ok; } catch { /* 下面写没记上 */ }
        chips.forEach(x => (x.disabled = false));
        if (!ok) { t.textContent = '没记上，再点一次'; t.role = 'alert'; b.focus(); return; }
        await ctx.reload();
        if (v === 'tired') open(); else ctx.toast('记下了'); // 说累：教练那句「哪块累」已经在对话里了
      });
      b.append(...(short ? [el('span', long, { className: 'lg' }), el('span', short, { className: 'sh' })] : [el('span', long)]));
      return b;
    });
    box.append(q, ...chips);
    return box;
  }
  // 矮手机上平时只露这颗圆钮（CSS 切换），不占高度
  function roundBtn() {
    const now = mood(), on = now ? now !== 'busy' : !!d.coach?.edited;
    const says = now === 'busy' ? '教练在想今天怎么改…' : now === 'down' ? DOWN_ROW[down()] : now === 'later' ? '后面几天改过了' : now === 'note' ? d.coach.note : now === 'ask' ? '教练在等你回一句' : now === 'tired' ? rowSays()[0] : !on ? '跟教练说一句' : isToday(d.day) ? '教练改过今天的计划，点开看' : '教练改过下一次的计划';
    const b = btn('gy-cbtn' + (on ? ' on' : '') + (now === 'down' ? ' down' : ''), null, () => open(), { ariaLabel: says });
    b.append(icon('whistle'));
    return b;
  }
  // 休息 / 轻松有氧 / 急性伤：占动作列表的位置。急性伤只能由他自己说好了，「回到原计划」恢复不了
  const onceBtn = (cls, text, fn) => { const b = btn(cls, text, async () => { b.disabled = true; await fn(); b.disabled = false; }); return b; }; // 等的时候再点不算
  const healBtn = (cls, region, text) => onceBtn(cls, text, () => heal(region));
  const resetBtn = cls => onceBtn(cls, '回到原计划', reset);
  const restBlock = () => {
    const c = d.coach;
    return node('div', 'gy-rest' + (c.acute ? ' acute' : ''), node('b', '', restTitle(c, isToday(d.day))), c.why ? node('p', '', ...said(c.why)) : null,
      c.acute ? healBtn('gy-lbtn', 'acute', '好了，恢复') : c.edited ? resetBtn('gy-lbtn') : null);
  };
  // 因为疼停着的部位（急性伤在上面那块里）：「先不练：肩」+ 恢复
  const pains = () => (d.pains || []).filter(p => p.region !== 'acute');
  const painRows = () => pains().map(p => node('div', 'gy-stop', node('span', '', el('span', '先不练：'), el('span', p.zh)), healBtn('gy-lbtn', p.region, '已好了，恢复')));

  // 「哪里疼？点一下就先停」：认字总有漏的说法，点的不会漏。教练用不了、急性伤停着、今天没说清哪里疼、今天有话教练没看过（unheard，后端定），才出现。
  function paintPlaces() {
    const off = new Set((d.pains || []).map(p => p.region)), box = ui.places, on = off.has('acute') || d.pain_unclear || down() || data?.unheard;
    box.hidden = !(on && data?.regions);
    if (box.hidden) return;
    if (!box.firstChild) {
      const h = el('h4', '哪里疼？点一下就先停', { id: 'gyc-where' });
      box.setAttribute('aria-labelledby', h.id);
      box.append(h, node('div', 'gyc-w', ...data.regions.map(r => {
        const b = btn('gyc-chip', r.zh, () => hurt(b));
        b.dataset.region = r.region;
        return b;
      })), el('p', null, { className: 'gyc-note', role: 'status' }));
    }
    for (const b of box.querySelectorAll('.gyc-chip')) { // 只改样子不重画，焦点留在点的那颗上
      const no = off.has(b.dataset.region);
      if (no === b.classList.contains('off')) continue;
      b.classList.toggle('off', no);
      b.ariaDisabled = no ? 'true' : null;
      if (no) b.append(' ', el('span', '已停')); else b.replaceChildren(b.firstChild);
    }
    const names = pains().map(p => p.zh), sig = ui.noStop ? '没停成' : names.join(), note = box.lastChild;
    if (note.sig === sig) return; // 没变就别让读屏再念一遍
    note.sig = sig;
    note.classList.toggle('gyc-err', !!ui.noStop);
    note.replaceChildren(...(ui.noStop ? [el('span', '没停成，再点一次')] : names.length ? stillOff(names) : []));
  }
  async function hurt(b) {
    if (b.ariaDisabled || b.ariaBusy) return;
    b.ariaBusy = 'true';
    if (ui.noStop) { ui.noStop = false; paintPlaces(); }
    const ok = !!await post('pain', { region: b.dataset.region });
    if (ok) await ctx.reload();
    b.ariaBusy = null;
    if (ok) return;
    if (!ui) return ctx.toast('没停成，再点一次'); // 等的时候抽屉关了
    ui.noStop = true;
    paintPlaces();
  }

  // ---- 抽屉 ----
  function open() {
    view = 'talk';
    const root = el('div', null, { className: 'gy-coach', tabIndex: -1 }), fine = !matchMedia('(pointer:coarse)').matches;
    const log = el('div', null, { className: 'gyc-log' }), msgs = el('div', null, { className: 'gyc-msgs', ariaLive: 'polite' }), aux = el('div', null, { className: 'gyc-aux' });
    log.dataset.scrollOk = '';
    const places = node('div', 'gyc-places');
    places.role = 'group';
    log.append(msgs, aux, places);
    const input = el('textarea', null, { rows: 1, maxLength: 500, className: 'gyc-in', ariaLabel: '跟教练说一句' });
    const go = btn('gyc-go', null, () => say(input.value), { ariaLabel: '发送' });
    go.append(icon('up'));
    const grow = () => { input.style.height = 'auto'; const h = input.scrollHeight + 2; input.style.height = Math.min(h, 116) + 'px'; input.style.overflowY = h > 116 ? 'auto' : 'hidden'; }; // 4 行封顶；2 = 上下边框
    input.oninput = () => { S.draft = input.value; go.disabled = busy() || !input.value.trim(); grow(); };
    // 电脑回车发送、Shift+回车换行；选字时的回车不算；手机上回车就是换行
    input.onkeydown = e => { if (fine && e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); say(input.value); } };
    const talk = node('div', 'gyc-talk', log, node('div', 'gyc-form', input, go)), about = el('div', null, { className: 'gyc-about', hidden: true });
    about.dataset.scrollOk = '';
    const more = btn('gyc-more', null, () => { view = 'about'; paint(); about.querySelector('.gyc-back').focus(); });
    root.append(el('h3', '教练'), more, talk, about);
    ui = { root, log, msgs, aux, places, input, go, grow, talk, about, more };
    openModal([shut(), root]);
    afterModal(() => {
      if (!S.pending && !S.down?.kept) S.about = null;
      dropKey(); // 关抽屉就清空，key 不留在页面里
      keyMsg = '';
      ui = null;
      if (document.activeElement === document.body || document.activeElement.closest('#scrim')) [...ctx.box.querySelectorAll('button.gy-cr,.gy-cq,.gy-cbtn')].find(b => b.offsetParent)?.focus(); // 后面的页面重画过，浏览器还不了焦点
    });
    paint();
    const mine = [...msgs.querySelectorAll('.gyc-me')].at(-1);
    log.scrollTop = mine ? mine.offsetTop - 8 : log.scrollHeight; // 从他最近那句看起：直接到底会把教练的话切掉
    if (fine) (keyForm?.el.isConnected ? keyForm : input).focus(); // 手机上不自动弹键盘
  }

  // 改动块；old = 收起来的旧块（没有按钮），marks = 第二次改以后标「刚改」
  function changeCard(c, { old = false, marks = false } = {}) {
    const today = isToday(c.day), box = node('div', 'gyc-card' + (c.acute ? ' acute' : ''));
    if (c.mode !== 'train') box.append(node('h4', '', restTitle(c, today)));
    else if (c.changes.length) {
      const tot = [], [[i0, i1], [s0, s1], [m0, m1]] = c.totals ? [c.totals.items, c.totals.sets, c.totals.minutes.map(Math.round)] : [[], [], []];
      if (i0 !== i1) tot.push(L(`${i0} → ${i1} 个动作`, `${i0} → ${pl(i1, 'exercice', 'exercices')}`, `${i0} → ${i1} ${i1 > 1 ? 'exercises' : 'exercise'}`));
      if (s0 !== s1) tot.push(L(`${s0} → ${s1} 组`, `${s0} → ${pl(s1, 'série', 'séries')}`, `${s0} → ${s1} ${s1 > 1 ? 'sets' : 'set'}`));
      if (m0 !== m1) tot.push(L(`约 ${m0} → ${m1} 分钟`, `≈ ${m0} → ${m1} min`, `≈ ${m0} → ${m1} min`));
      box.append(el('h4', today ? '今天改成这样' : '下一次改成这样'), ...(tot.length ? [node('p', 'gyc-tot', ...tot.flatMap((x, i) => (i ? [' · ', x] : [x])))] : []));
      box.append(node('ul', 'gyc-ch', ...c.changes.map(x => node('li', x.type, el('img', null, { src: `/img/ex/${x.id}.svg`, alt: '', loading: 'lazy' }),
        node('span', 'n', node(x.type === 'drop' ? 'del' : 'b', '', name(x.zh, x.fr)),
          x.type === 'swap' ? node('small', '', el('span', '原来是'), ' ', name(x.from_zh, x.from_fr)) : x.type === 'add' ? el('small', '新加的') : null,
          x.why ? node('small', '', ...said(x.why)) : null),
        node('span', 'r', ...what(x), marks && x.fresh ? el('span', '刚改', { className: 'new' }) : null)))));
      const moved = new Set(c.changes.map(x => x.id)), kept = c.kept - c.done.filter(i => !moved.has(i)).length; // kept 把练过的也算在内，那些另写一行
      if (kept > 0) box.append(node('p', 'gyc-note', L(`另外 ${kept} 个没变`, pl(kept, 'autre inchangé', 'autres inchangés'), `${kept} ${kept > 1 ? 'others' : 'other'} unchanged`)));
    }
    const done = d.pairs.flatMap(p => [p.a, p.b]).filter(x => x && c.done.includes(x.id));
    if (done.length) box.append(node('p', 'gyc-note', raw(done.map(nameOf).join(comma()) + (FR() ? ' : ' : '：')), el('span', '已经练了，没动')));
    for (const x of c.later) {
      const on = laterDay(d.week.days, x, ymd(new Date()), old);
      if (!on) continue;
      const line = node('p', 'gyc-later', el('span', isToday(on.day) ? '今天' : on.day ? `周${'日一二三四五六'[new Date(on.day + 'T12:00').getDay()]}` : '下次'), ' ', el('b', `J${x.kind[1]}`), ' · ');
      if (x.mode !== 'train') line.append(el('span', x.mode === 'cardio' ? '轻松有氧' : '休息'));
      else if (!x.changes.length) line.append(el('span', '照原计划'));
      x.changes.forEach((y, i) => line.append(...(i ? [comma()] : []), ...(y.type === 'drop' || y.type === 'pause' ? [el('span', '不排'), gap(), name(y.zh, y.fr)]
        : y.type === 'swap' ? [name(y.from_zh, y.from_fr), ' → ', name(y.zh, y.fr)] : y.type === 'add' ? [el('span', '加上'), gap(), name(y.zh, y.fr)] : [name(y.zh, y.fr), ' ', ...what(y).flatMap(w => [w, ' '])])));
      box.append(line);
    }
    if (!old) box.append(node('div', 'gyc-acts', btn('gyc-ok', '就这样', closeModal),
      c.acute ? (d.coach?.acute ? healBtn('gyc-txt', 'acute', '好了，恢复') : null) : data?.edited ? resetBtn('gyc-txt') : null));
    return box;
  }
  const stillOff = names => [...names.flatMap((z, i) => [...(i ? [comma()] : []), el('span', z)]), gap(), el('span', '还停着，不疼了在训练卡点「恢复」')];
  function msgNode({ m, folded, n, mem, sore }) {
    if (m.who === 'me') { const p = raw(m.text, 'gyc-me', 'p'); p.ariaLive = 'off'; return p; } // 自己刚说的不用再念一遍
    if (m.who === 'note') return node('div', 'gyc-sys', node('p', '', m.at.slice(11, 16) + ' ', el('span', m.text)),
      sore ? node('p', '', ...stillOff(sore)) : null);
    const c = m.card, box = node('div', 'gyc-co', m.text ? node('p', 'say', c?.changed ? el('span', '改好了。', { className: 'sr' }) : null, ...said(m.text)) : null);
    if (!c) return box;
    if (c.changed && folded) {
      const [zh, fr, en] = delta(c);
      box.append(node('details', 'gyc-old', node('summary', '', L(`第 ${n} 次改：`, `Modification ${n} : `, `Change ${n}: `), c.mode !== 'train' ? restTitle(c, isToday(c.day)) : L(zh, fr, en)), changeCard(c, { old: true })));
    } else if (c.changed) box.append(changeCard(c, { marks: n > 1 }));
    if (c.status === 'none') box.append(el('p', '今天的计划没变', { className: 'gyc-note' }));
    for (const b of c.blocked || []) box.append(node('p', 'gyc-note', el('span', '这条没照做：'), gap(), raw(b)));
    for (const x of c.remembered || []) {
      const on = mem.includes(x.id);
      box.append(node('p', 'gyc-note mem', node('span', '', el('span', on ? '记住了：' : '忘掉了：'), gap(), raw(x.text)), on ? btn('gyc-txt', '别记', () => forget(x)) : null));
    }
    return box;
  }
  // 要画的每一条，连同它的样子由什么决定（写进签名，没变的块不重画）
  function wanted() {
    const all = data?.messages || [], changed = all.filter(m => m.card?.changed), cut = all.findLastIndex(m => m.who === 'note' && m.text === '回到原计划');
    const newest = all.slice(cut + 1).findLast(m => m.card?.changed), sore = pains().map(p => p.zh), known = new Set(data?.memory.map(x => x.id));
    const out = all.map((m, i) => ({ m, folded: m !== newest, n: changed.indexOf(m) + 1, mem: (m.card?.remembered || []).map(x => x.id).filter(x => known.has(x)), sore: i === cut && sore.length ? sore : null }));
    // 改动是前几天说的、或者只是疼停掉的：今天的对话里没有那一块，「看改动」点开也要看得到
    if (!newest && d.coach && (d.coach.changes?.length || resting(d))) {
      const c = { changes: [], done: [], ...d.coach }, ids = new Set(c.changes.map(x => x.id));
      const now = { n: 1, mem: [], m: { who: 'coach', text: resting(d) ? c.why : '', card: { ...c, changed: true, later: [], day: d.day, kept: d.pairs.flatMap(p => [p.a, p.b]).filter(x => x && !ids.has(x.id)).length } } };
      out.splice(cut < 0 ? 0 : out.length, 0, now);
    }
    if (S.pending) out.push({ m: { who: 'me', text: S.pending.text } });
    return out;
  }
  function paintMsgs() {
    const had = new Map([...ui.msgs.children].map(n => [n.sig, n]));
    const nodes = wanted().map(o => {
      const sig = JSON.stringify([o.m.who === 'me' ? o.m.text : o, o.m.card?.changed && !o.folded ? [data?.edited, d.coach?.acute] : 0, o.m.card?.later?.length ? d.week.days : 0]); // 自己那句：等的时候和存好后是同一个节点
      const n = had.get(sig) || msgNode(o);
      had.delete(sig); // 同一句话说了两遍：第二遍另画一个
      n.sig = sig;
      return n;
    });
    if (nodes.length === ui.msgs.children.length && nodes.every((n, i) => n === ui.msgs.children[i])) return;
    const more = ui.shown && nodes.length > ui.shown, mine = nodes.findLast(n => n.className === 'gyc-me');
    // 只动变了的：整批重放会让读屏把旧话再念一遍，展开着的也会收起来
    for (const n of [...ui.msgs.children]) if (!nodes.includes(n)) n.remove();
    nodes.forEach((n, i) => { if (ui.msgs.children[i] !== n) ui.msgs.insertBefore(n, ui.msgs.children[i] || null); });
    if (more && mine) requestAnimationFrame(() => { if (ui) ui.log.scrollTop = mine.offsetTop - 8; }); // 新回话从他那句开始看，不直接跳到底
    ui.shown = nodes.length;
  }
  // 对话下面那块：在想 / 用不了 / 起头的四个词
  function paintAux() {
    const dn = down(), kept = !!S.down?.kept, slow = S.pending && Date.now() - S.pending.at >= 14900, empty = !ui.msgs.children.length;
    const sig = JSON.stringify([busy(), slow, dn, kept, empty, keyMsg, here(), S.about, d.feedback_due, d.tired, mood() === 'tired']); // 只看这一种：别的设备改了计划时别重画，正在粘 key 的框会丢焦点
    if (ui.auxSig === sig) return; // 正在粘 key、读屏正在念的别重画
    ui.auxSig = sig;
    const out = [];
    let form = false;
    if (busy()) out.push(node('p', 'gyc-wait', el('i'), el('span', slow ? '还在想。可以先关掉，改好了会写在训练卡上' : '在看你最近几次训练…', { role: 'status' })));
    else {
      if (keyMsg) out.push(el('p', keyMsg, { className: 'gyc-note', role: 'status' }));
      if (dn) {
        const usd = data && fmtNum(data.spend.usd, 0);
        out.push(node('div', 'gyc-down', dn === 'cap' ? node('p', '', L(`这个月约用了 $${usd}，到上限了，下月 1 号恢复`, `Environ ${usd} $ ce mois-ci : plafond atteint, reprise le 1er`, `About $${usd} this month: limit reached, back on the 1st`)) : el('p', DOWN_SAY[dn]),
          kept ? el('p', '你刚才那句还在') : null, KEYED.has(dn) ? (here() ? null : el('p', '请在电脑上填 key')) : dn !== 'cap' ? btn('gyc-ok', '再试一次', retry) : null));
        form = KEYED.has(dn) && here();
        if (form) out.push((keyForm ||= makeKeyForm()).el);
      } else if (empty || S.about) {
        out.push(el('p', S.about && d.feedback_due ? question(d.feedback_due) : '今天怎么样？', { className: 'gyc-q' }), ...tired(d));
        if (!S.about) out.push(node('div', 'gyc-w', ...['很累', '有点疼', '只有 30 分钟', '不想碰绳索'].map(w => btn('gyc-chip', w, () => { // 只填进输入框，不替他发
          S.draft = [S.draft.trim(), w].filter(Boolean).join('，');
          paint();
          ui.input.focus();
          ui.input.setSelectionRange(S.draft.length, S.draft.length);
        }))));
      } else if (mood() === 'tired') out.push(...tired(d)); // 今天聊过、计划没变：圆点亮着，原因也要在这里看得到
    }
    if (!form) dropKey();
    ui.aux.replaceChildren(...out);
    if (busy() || dn) ui.log.scrollTop = ui.log.scrollHeight;
  }

  function paint() {
    if (!ui?.root.isConnected || !d) return; // 没开，或别的弹层换掉了内容
    const s = data?.spend, n = data?.memory.length, had = ui.root.contains(document.activeElement);
    if (!data) view = 'talk';
    const about = view === 'about';
    ui.more.hidden = about || !data;
    ui.root.firstChild.hidden = ui.talk.hidden = about;
    ui.about.hidden = !about;
    if (s) ui.more.replaceChildren(node('span', '', s.cap != null && s.usd > s.cap * .8 ? L(`这个月用了 $${fmtNum(s.usd, 0)} / $${fmtNum(s.cap)}`, `${fmtNum(s.usd, 0)} $ / ${fmtNum(s.cap)} $ ce mois-ci`, `$${fmtNum(s.usd, 0)} / $${fmtNum(s.cap)} this month`)
      : n ? L(`记得你 ${n} 件事`, `Il retient ${pl(n, 'chose', 'choses')} sur toi`, `Remembers ${n} ${n > 1 ? 'things' : 'thing'} about you`) : '关于教练'), icon('next'));
    if (about) paintAbout();
    else {
      paintMsgs();
      paintPlaces(); // 在 paintAux 前面：它要滚到底
      paintAux();
      if (ui.input.value !== S.draft) ui.input.value = S.draft;
      ui.go.disabled = busy() || !S.draft.trim();
      ui.input.placeholder = T(KEYED.has(down()) || down() === 'cap' ? '哪里疼可以直接说，会先停掉那块' : lastCard()?.status === 'ask' ? '回一句' : data?.messages.some(m => m.card?.changed) ? '哪里不合适？接着说' : '累、疼、赶时间，直接说');
      ui.grow();
    }
    if (had && !ui.root.contains(document.activeElement)) ui.root.focus(); // 点的那个按钮重画没了：焦点留在抽屉里
  }

  // ---- 第二层「关于教练」 ----
  function paintAbout() {
    const s = data.spend, typing = keyForm?.el.contains(document.activeElement), back = btn('gyc-back', null, () => { view = 'talk'; dropKey(); keyMsg = ''; ui.auxSig = null; paint(); ui.more.focus(); }); // auxSig：填 key 的框刚清掉，对话页要重画
    back.append(icon('back'), el('span', '返回'));
    const mem = data.memory.map(m => {
      const t = raw(m.text, '', 'b'), [, mo, da] = m.day.split('-').map(Number), x = btn('gyc-x', null, () => forget(m)), fr = `${da}/${String(mo).padStart(2, '0')}`;
      t.id = `gyc-m${m.id}`;
      x.setAttribute('aria-labelledby', `gyc-forget ${t.id}`); // 名字里有私人内容，不写 aria-label（翻译引擎会收走）
      x.append(icon('close'));
      return node('li', '', node('span', '', t, node('small', '', L(`${mo}月${da}日你说的`, `Dit le ${fr}`, `You said it on ${fr}`))), x);
    });
    const usd = fmtNum(s.usd, 2, 2), capped = s.cap != null, cap = capped && fmtNum(s.cap), bar = node('i', 'gyc-bar', el('b')), usable = data.key.saved && !KEYED.has(down());
    bar.firstChild.style.width = Math.min(100, s.usd / s.cap * 100) + '%';
    ui.about.replaceChildren(back, el('h3', '关于教练'), el('span', '忘掉：', { className: 'sr', id: 'gyc-forget' }),
      mem.length ? node('ul', 'gyc-mem', ...mem) : el('p', '还没记住什么。你说过的喜好会写在这里', { className: 'gyc-note' }),
      node('p', 'gyc-spend', node('span', '', L(`${+s.month.slice(5)} 月约 $${usd}${capped ? `，上限 $${cap}` : ''}`, `Ce mois-ci : ≈ ${usd} $${capped ? `, plafond ${cap} $` : ''}`, `This month: ≈ $${usd}${capped ? `, limit $${cap}` : ''}`)), el('small', '估算')), ...(capped ? [bar] : []),
      ...(usable ? [node('div', 'gyc-ks', node('p', '', el('b', 'Claude 的 key'), ' ', el('span', keyMsg || (data.key.ok ? '已存好、能用' : '已存好'), { role: 'status' })),
        here() && !keyForm ? btn('gyc-txt', '换 key', () => { keyMsg = ''; keyForm = makeKeyForm(); paint(); keyForm.focus(); }) : null)] : []),
      ...(keyForm ? [keyForm.el] : []));
    if (typing) keyForm.focus(); // 重放一遍会丢焦点
  }

  // 填 key：密码框，存完立刻清空；失败时选中，直接再粘就覆盖
  const dropKey = () => { keyForm?.clear(); keyForm = null; };
  function makeKeyForm() {
    const inp = el('input', null, { type: 'password', id: 'gyc-key', autocomplete: 'off', autocapitalize: 'none', spellcheck: false, className: 'field' });
    const err = el('p', '', { className: 'gyc-err', role: 'alert' });
    const go = btn('gyc-ok', '接上', async () => {
      const key = inp.value.trim(), old = data?.key?.saved && data.state === 'ok', t = go.firstChild;
      if (!key || go.disabled) return inp.focus();
      go.disabled = inp.disabled = true;
      go.replaceChildren(el('span', '正在试…'));
      err.textContent = '';
      lockModal(true);
      let r;
      try { const res = await postJson('/api/gym/coach/key', { key }, 'POST', 40000), j = await res.json(); r = res.ok ? j : { text: j.detail }; } catch { r = {}; }
      lockModal(false);
      go.disabled = inp.disabled = false;
      go.replaceChildren(t);
      if (r.ok) {
        dropKey();
        keyMsg = r.shadowed ? r.text : '已存好、能用';
        S.down = null;
        await ctx.reload();
        paint();
        if (ui) (view === 'about' ? ui.about.querySelector('.gyc-back') : ui.input).focus(); // 没说成的那句还在输入框里，不替他发
        return;
      }
      if (!ui) return; // 试的时候抽屉被关了，框已经清空
      err.append(el('span', typeof r.text === 'string' ? r.text : '没连上，没法试，所以还没存'), ...(old ? [FR() ? '. ' : '。', el('span', '原来那个还在用')] : []));
      inp.focus();
      inp.select();
    });
    inp.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); go.click(); } };
    return { el: node('div', 'gyc-key', el('label', '把 Claude 的 key 粘在这里', { htmlFor: 'gyc-key' }), node('div', 'r', inp, go), el('small', '只存在你这台电脑上，存完就不再显示'), err),
      clear: () => { inp.value = ''; }, focus: () => inp.focus() };
  }

  return {
    // 每次重读后：换上新数据，抽屉开着就地更新
    set(next, talk) {
      d = next; data = talk;
      if (data && received(S.down, data.messages)) { // 断在半路，其实收到了：输入框里那句拿掉，不能再发一遍
        S.draft = unsay(S.draft, S.down.text);
        S.down = S.about = null;
      }
      if (data && S.down?.state === 'offline' && !S.down.kept) S.down = null; // 又连上了
      clearTimeout(poll);
      if (data?.busy && !S.pending) poll = setTimeout(ctx.reload, 8000); // 别的设备在说：事件漏了也能等到它说完
      paint();
    },
    isOpen: () => !!ui?.root.isConnected,
    row, roundBtn, restBlock, painRows, open,
  };
}
