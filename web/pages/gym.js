import { el, getJson, postJson, openModal, closeModal, lockModal, guardModal, afterModal, failNote, ytFrame, fmtNum } from '../ui.js';
import { muscleName, muscleShort, bodyMap } from '../muscles.js';
import { bi } from '../i18n.js';
import { figure } from '../figure.js';
import { mountWaterVial } from '../water-vial.js';
import { every, live, onLeave } from '../app.js';
import { holdEdits } from '../editing.js';
import { flush, pickedKind, pickDay, started, nameOf, subName, icon, shut, demo } from './train.js';
import { mountCoach, resting, tileNote } from './gym-coach.js';

// 目标是一个数（上下限相等，用户 11-30 定）时只写一个数，否则写区间
const tgt = g => g.target_lo === g.target_hi ? `${g.target_lo}` : `${g.target_lo}–${g.target_hi}`;
const ST = { on: '在计划线上', ahead: '比计划快', behind: '比计划慢', nodata: '数据还不够' };
const ymd = d => d.toLocaleDateString('sv');
const dm = s => `${s.slice(8, 10)}/${s.slice(5, 7)}`; // 2026-12-06 → 06/12
const md = s => `${+s.slice(5, 7)} 月 ${+s.slice(8, 10)} 日`; // → 法语「6 déc.」（i18n 的日期规则）
// 「组」：法语 2 以下用单数（1,5 série），i18n 只按字面换，单复数在这里给；纯中文界面就是「组」
const sets = v => (document.documentElement.classList.contains('bi') ? bi(v < 2 ? 'série' : 'séries', '组', v === 1 ? 'set' : 'sets') : '组');
const ymdLong = s => `${s.slice(0, 4)} 年 ${+s.slice(5, 7)} 月 ${+s.slice(8, 10)} 日`; // → 「6 juin 2027」
const kg1 = x => fmtNum(x); // 80 / 79,5（法语逗号，整数不带 ,0）
const hm = m => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`; // 分钟 → 7:30
const Lt = ml => fmtNum(ml / 1000); // 毫升 → 升，一位小数（法语用逗号）
const wd = s => '日一二三四五六'[new Date(s + 'T12:00').getDay()]; // 2026-12-02 → 三

// 11-30 D2「身体当主角」（稿 docs/mockups/2026-11-30-gym/d2-body.html，用户选定）：电脑左 57 右 43 两列，
// 左边一张身体卡（今天三格 / 正反人形 + 排行 / 本周 7 天），右边 下一次训练 / 睡眠、步数两张小卡 / 体重一条。
// 手机一屏：身体卡吃掉剩下的高度 → 训练一条 → 睡眠、步数、体重三块小卡；每块点开进抽屉（电脑右侧、手机底部弹层）看细节
const CAP = 20; // 条形图按每周 20 组封顶
// 后端第一次练某个动作时的理由，只差次数；这种在列表上面说一次，行里不再重复
const FIRST = /^第一次：选一个能做到 \d+ 次、还留 2 次力气的重量$/;
const why = x => (FIRST.test(x.reason) ? '' : x.reason);
// 简介里写死的「约 50 分钟」不当时长用：时长只看后端 d.minutes
const about = t => (t || '').replace(/[，,]?\s*约\s*\d+\s*分钟\s*$/, '');
const NS = 'http://www.w3.org/2000/svg';
// 今天三格：活动、喝水、昨晚睡眠（11-30 用户：训练次数不是必须的一项，不再占一个环）；颜色只剩橙、青、靛三种
const G = [['activity', '活动', 'var(--acc)'], ['water', '喝水', 'var(--gy-cy)'], ['sleep', '昨晚', 'var(--gy-ind)']];
const GI = {
  activity: '<path d="M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-2 1-3 2-4 0 2 1 3 2 3-1-3 0-6 1-9z"/>',
  water: '<path d="M12 3.5c3 4 6 7 6 10.5a6 6 0 0 1-12 0c0-3.5 3-6.5 6-10.5z"/>',
  sleep: '<path d="M19 14.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 9.5 9.5z"/>',
};
const wk = v => Math.round(v / 4 * 10) / 10; // /api/gym/volume 是近 4 周合计 → 每周平均
const frac = x => (x.done ? 1 : x.value == null || !x.target ? 0 : Math.min(x.value / x.target, 1));
// 日程里那天健身几点开始（/api/week 的行：[开始, 结束, 文字, 类型]）；找不到就不写时间
const gymAt = (w, day) => w?.days?.find(x => x.date === day)?.rows?.find(r => /^健身/.test(r[2]))?.[0] || '';
// 健身页的下钻：电脑右侧抽屉、手机底部弹层（11-30 起所有弹层都这样，ui.js openModal）；open(nodes, false) 照旧居中
const open = openModal;
// 和 body.expected_kg 同一个式子：那天计划该到多少
const planAt = (b, day) => {
  const g = b.goal, t0 = Date.parse(g.start_day), t1 = Date.parse(g.end_day);
  return g.start_kg - (g.start_kg - b.plan.mid) * Math.min(Math.max((Date.parse(day) - t0) / (t1 - t0), 0), 1);
};
// 小线条图标（只放上面写死的路径）
const svgI = (d, cls = '') => {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('aria-hidden', 'true');
  if (cls) s.setAttribute('class', cls);
  s.innerHTML = d;
  return s;
};
// 一格的数：数字在前，目标小一号灰色；没手表数据写「—」
function val(k, x) {
  const v = el('b');
  if (x.value == null) v.append('—');
  else if (k === 'activity') v.append(fmtNum(x.value), el('small', 'kcal'));
  else if (k === 'sleep') v.append(hm(x.value), el('small', `/ ${hm(x.target)}`));
  else v.append(Lt(x.value), el('small', `/ ${Lt(x.target)} L`));
  return v;
}


export async function render(root, alive) {
  const err = el('p', '', { className: 'note gy-err' }), box = el('div', null, { className: 'gy fit gy-stage' });
  root.append(err, box);
  // 手机标题行（11-30）：大字标题下面「日期 · 本周 x/n」+ 44px 玻璃称重圆钮；电脑上藏起来（体重卡里有「+ 称重」）。标题栏是外壳的，离开这页时摘掉
  const hd = el('div', null, { className: 'gy-hd' });
  document.getElementById('nav').append(hd);
  onLeave(() => hd.remove());
  const hold = holdEdits(box); // 卡里现在没有输入框（都进了弹层），留着：以后卡里再放输入框也不会被实时刷新冲掉
  let busy = false, first = true, failed = false, retrying = false;
  const coach = mountCoach({ reload: () => load(), toast: (t, act) => toast(t, act), box });

  // 同一时间只发一个请求；成功返回 true，失败把中文原因写到 err
  async function send(url, body, method) {
    if (busy) return false;
    busy = true;
    const off = [...box.querySelectorAll('button:not(:disabled)')];
    off.forEach(b => (b.disabled = true));
    lockModal(true);
    let res = null, msg = '没保存成功，请稍后再试';
    try {
      res = await postJson(url, body, method);
      if (!res.ok) {
        const d = (await res.json().catch(() => ({}))).detail;
        if (res.status === 400 && typeof d === 'string') msg = d;
      }
    } catch (e) {
      // 超时时服务器可能其实已经存了，别让人以为一定没存而重记一遍
      if (e.name === 'TimeoutError') msg = '保存没有回音，可能已经存上了。先刷新页面看看，再决定要不要重记';
    }
    busy = false;
    lockModal(false);
    off.forEach(b => (b.disabled = false));
    if (res && res.ok) { err.textContent = ''; return true; }
    err.textContent = msg;
    return false;
  }

  let seq = 0;
  async function load() {
    if (!alive()) return;
    let d, vol, b, sched, talk;
    const n = ++seq; // 教练改完、实时刷新、按钮会前后脚重读：只认最后一次，旧数不盖新数
    try {
      const k = pickedKind(); // 训练页或黑卡 J 圆点选了「换一天练」：这里也列那一天
      // 目标那份读不到不挡训练：b 为 null 时今天、体重两格写读不到；日程只拿来写黑卡上「几点练」，读不到就不写时间
      [d, vol, b, sched, talk] = await Promise.all([getJson('/api/gym/next' + (k ? '?kind=' + k : '')), getJson('/api/gym/volume'),
        getJson('/api/body').catch(() => null), getJson('/api/week').catch(() => null), getJson('/api/gym/coach').catch(() => null)]);
    } catch (e) {
      if (!alive() || n !== seq) return;
      box.replaceChildren(failNote('健身数据'));
      if (!retrying) every(() => failed && alive() && load(), 60000); // 每分钟重试，读到就不再动
      retrying = failed = true;
      return;
    }
    if (!alive() || n !== seq) return;
    failed = !b; // 身体那份读不到：左边写「稍后会自动再试」，这里就真的每分钟再读
    if (failed && !retrying) { every(() => failed && alive() && load(), 60000); retrying = true; }
    coach.set(d, talk);
    draw(d, vol, b, sched);
    if (/[?&]pesee\b/.test(location.hash)) { // 主页「称重」入口：只开一次，开完把参数去掉
      history.replaceState(null, '', '#/gym');
      if (b) weighModal(b);
    }
  }

  const card = (cls, tag = 'section') => el(tag, null, { className: 'solid gy-card ' + cls + (first ? ' reveal' : '') });


  // 今天三格：一条浅底胶囊，三格等宽，每格 小环 + 图标 / 灰标签 / 数字；点格子开抽屉看目标怎么来的。
  // 喝水格旁边一个小「+」记一瓶，记完 toast 里能撤销（抽屉里也有「撤销一瓶」）
  function gauges(b, vol, d) {
    const r = b.rings, row = el('div', null, { className: 'gy-gauges' });
    for (const [k, name, col] of G) {
      const x = r[k], g = el('button', null, { type: 'button', className: 'gy-g' }); // 名字就是看得见的「活动 500 kcal」
      const ring = el('span', null, { className: 'gy-gr' + (k === 'water' ? ' gy-vial-mini' : '') });
      let vial = null;
      if (k === 'water') {
        queueMicrotask(() => { if (ring.isConnected) vial = mountWaterVial(ring, { level: frac(x), shape: 'capsule' }); });
      } else {
        const s = document.createElementNS(NS, 'svg');
        s.setAttribute('viewBox', '0 0 64 64');
        s.setAttribute('aria-hidden', 'true');
        s.innerHTML = `<circle cx="32" cy="32" r="27" class="t"/><circle cx="32" cy="32" r="27" class="a${frac(x) ? '' : ' z'}" pathLength="100" stroke-dasharray="${(frac(x) * 99.9).toFixed(1)} 100"/>`;
        ring.append(s, svgI(GI[k], 'ic'));
      }
      const tx = el('span', null, { className: 'tx' }), lab = el('span');
      lab.append(el('span', name), ...(k === 'activity' && x.target ? [el('span', ` · 目标 ${fmtNum(x.target)}`, { className: 'x' })] : []));
      tx.append(lab, val(k, x));
      g.style.setProperty('--c', col);
      if (x.done) g.classList.add('ok');
      g.append(ring, tx);
      g.onclick = () => ringsInfo(b, vol, d);
      if (k !== 'water') { row.append(g); continue; }
      const w = el('span', null, { className: 'gy-gw' }), plus = el('button', null, { type: 'button', className: 'gy-gplus', title: `喝了一瓶 · ${Lt(b.goal.bottle_ml)} L`, ariaLabel: '喝了一瓶水' });
      plus.append(icon('plus'));
      w.addEventListener('pointerenter', () => vial?.splash(-3.2));
      plus.onclick = async () => {
        vial?.splash(-7.5);
        if (navigator.userActivation?.isActive) navigator.vibrate?.(10);
        if (!(await send('/api/body/water'))) return;
        load();
        toast(`喝了一瓶 · ${Lt(b.goal.bottle_ml)} L`, ['撤销', async () => { if (await send('/api/body/water/undo')) load(); }]);
      };
      w.append(g, plus);
      row.append(w);
    }
    return row;
  }

  // 点今天三格：每项是什么、目标怎么来的，热量蛋白质和原因
  function ringsInfo(b, vol, d) {
    const r = b.rings, t = b.targets, ul = el('ul', null, { className: 'gy-ri' });
    const say = {
      activity: 'Apple Watch 记的活动消耗，目标跟手表上的活动目标走',
      water: '点「+」记一瓶；练的日子多喝 500 ml',
      sleep: '昨晚睡了多久，从 Apple Watch 读',
    };
    for (const [k, name, col] of G) {
      const li = el('li'), top = el('div');
      li.style.setProperty('--c', col);
      top.append(el('i'), el('b', name), val(k, r[k]), el('em', r[k].done ? '满了' : '', { className: 'ok' }));
      li.append(top, el('p', say[k]));
      ul.append(li);
    }
    const facts = el('div', null, { className: 'gy-facts' });
    for (const [v, u, lab] of [[t.kcal, 'kcal', '热量'], [t.protein_g, 'g', '蛋白质'], [Lt(t.water_ml), 'L', '喝水']]) {
      const f = el('div'), x = el('b', String(v));
      x.append(el('small', u));
      f.append(x, el('span', lab));
      facts.append(f);
    }
    const rs = el('ul', null, { className: 'gy-rs' });
    rs.append(...t.reasons.map(x => el('li', x)));
    const undo = el('button', '撤销一瓶', { type: 'button', className: 'btn' });
    undo.onclick = async () => { if (await send('/api/body/water/undo')) { closeModal(); toast('撤销了一瓶'); load(); } };
    const addB = el('button', '+1 瓶', { type: 'button', className: 'gy-dark' });
    const vialBox = el('div', null, { className: 'gy-vial-hero' });
    const vialHost = el('div', null, { className: 'gy-vial-tall', ariaHidden: 'true' });
    const vialMeta = el('div', null, { className: 'gy-vial-meta' });
    const vialBtns = el('div', null, { className: 'gy-acts' });
    vialBtns.append(addB, ...(r.water.value ? [undo] : []));
    vialMeta.append(el('span', '喝水'), val('water', r.water), vialBtns);
    vialBox.append(vialHost, vialMeta);
    let tallVial = null;
    addB.onclick = async () => {
      tallVial?.splash(-11);
      if (!(await send('/api/body/water'))) return;
      closeModal();
      toast(`喝了一瓶 · ${Lt(b.goal.bottle_ml)} L`, ['撤销', async () => { if (await send('/api/body/water/undo')) load(); }]);
      load();
    };
    // 人形收掉时（急性伤带译文的矮手机，卡上的按钮也放不下）：每周几组的入口放这里
    const all = el('button', '每块肌肉每周几组', { type: 'button', className: 'btn' });
    all.onclick = () => volume(vol, d);
    open([shut(), el('h3', '今天'), vialBox, ul, ...(box.classList.contains('gy-nofig') ? [all] : []), el('h4', '吃多少、喝多少', { className: 'gy-h4' }), facts, rs]);
    queueMicrotask(() => { if (vialHost.isConnected) tallVial = mountWaterVial(vialHost, { level: frac(r.water), shape: 'tall' }); });
  }


  // 热身每一步：弹层里列要领，旁边按钮打开示范视频
  function warmup(steps) {
    const list = el('ol', null, { className: 'gy-wsteps' });
    steps.forEach((s, i) => {
      const li = el('li'), top = el('div', null, { className: 'gy-wtop' }), t = el('div');
      t.append(el('b', `${i + 1}. ${s.name}`), el('small', s.time));
      top.append(t);
      if (s.video) {
        const b = el('button', '看示范', { type: 'button', className: 'chipbtn' });
        b.onclick = () => clip(s.name, s.video, s.cues);
        top.append(b);
      }
      const cues = el('ul', null, { className: 'gy-wcues' });
      cues.append(...s.cues.map(c => el('li', c)));
      li.append(top, cues);
      list.append(li);
    });
    open([shut(), el('h3', `热身 · ${steps.length} 步`), list]);
  }

  // 热身示范：用户点了「看示范」才开，直接播
  function clip(name, video, cues) {
    const f = ytFrame(video, name), v = el('div', null, { className: 'gy-video' }), ol = el('ol', null, { className: 'cues' });
    v.append(f);
    ol.append(...cues.map(c => el('li', c)));
    open([shut(), el('h3', name), v, ol, el('p', `视频：${video.title} · ${video.channel}`, { className: 'note' })]);
    afterModal(() => f.remove()); // 关掉弹层就停掉视频，别在后台接着播
  }

  // 练到哪：主练深色、辅助浅色，配一张正面/背面示意图
  function muscles(x, size) {
    const m = el('div', null, { className: 'gy-mw' }), t = el('p');
    t.append(el('span', '主练', { className: 'tag t1' }), muscleName(x.primary));
    if (x.secondary.length) t.append(el('span', '辅助', { className: 'tag t2' }), x.secondary.map(muscleName).join('、'));
    m.append(bodyMap(x.primary, x.secondary, size), t);
    return m;
  }

  function confirmNone(x) {
    const yes = el('button', '确定，店里没有', { className: 'btn' }), no = el('button', '算了', { className: 'btn' });
    const acts = el('div', null, { className: 'gy-acts' });
    acts.append(yes, no);
    no.onclick = closeModal;
    yes.onclick = async () => {
      yes.disabled = true;
      const ok = await send('/api/gym/unavailable', { exercise_id: x.id });
      if (!alive()) return;
      closeModal();
      if (ok) load();
    };
    open([shut(), el('h3', '店里没有「' + nameOf(x) + '」？'), el('p', '之后会自动换成别的动作，这个动作不再排进来。'), acts]);
    no.focus();
  }

  // 一个动作一行：编号、小图、名字（两行可折）、组 × 次、右边重量；点开看示范、练到哪、说明和「店里没有」
  function line(x, no, letter) {
    const r = el('button', null, { type: 'button', className: 'gy-ex', ariaLabel: nameOf(x) + ' · 详情' }), name = el('span', null, { className: 'gy-name' });
    const sm = el('small');
    sm.append(`${letter ? letter + ' · ' : ''}${x.sets} × `, x.target ? el('span', x.target) : `${x.rep_low}–${x.rep_high}`, subName(x, ' · '));
    name.append(el('b', nameOf(x)), sm);
    const kg = x.weight == null ? el('span', '找重量', { className: 'gy-new' })
      : x.weight === 0 && x.rep_low == null ? el('span', '自重', { className: 'gy-new' }) : el('span', String(x.weight), { className: 'gy-kg' });
    if (kg.className === 'gy-kg') kg.append(el('small', 'kg'));
    r.append(el('i', no, { className: 'gy-no' }), el('img', null, { src: `/img/ex/${x.id}.svg`, alt: '', className: 'gy-pic', loading: 'lazy' }), name, kg);
    r.onclick = () => detail(x, [x.note, x.reason].filter(Boolean).join(' · '));
    return r;
  }

  // 动作详情：和训练页一样先放照片，点了才播视频（「近似动作」那条说的是照片，视频里不适用）
  function detail(x, tip) {
    const none = el('button', '店里没有', { className: 'btn' }), ol = el('ol', null, { className: 'cues' });
    none.onclick = () => confirmNone(x);
    ol.append(...x.cues.filter(c => !(x.video && c.startsWith('近似动作'))).map(c => el('li', c)));
    const h = el('h3', nameOf(x)), hs = el('small');
    hs.append(subName(x));
    h.append(hs);
    const v = demo(x);
    open([shut(), h, v, muscles(x, 96), ...(tip ? [el('p', tip, { className: 'gy-why' })] : []), ol,
      ...(x.video ? [el('p', `视频：${x.video.title} · ${x.video.channel}`, { className: 'note' })] : []), none]);
    afterModal(() => document.querySelectorAll('.modal iframe').forEach(f => f.remove()));
  }

  // 动作单：在训练卡里，一个动作一行
  function list(d) {
    const xs = d.pairs.flatMap(p => [p.a, p.b]).filter(Boolean);
    const c = el('div', null, { className: 'gy-list' });
    c.dataset.scrollOk = ''; // 一屏：390×844 和电脑上放得下；更矮的手机才在这个动作单里滚，不压住「开始训练」
    const note = t => el('p', t, { className: 'note gy-why-all' }); // 列表上面说一次；手机上收起，每个动作点开的详情里都有
    if (xs.some(x => FIRST.test(x.reason))) c.append(note('第一次做的动作：选一个能做到目标次数、还留 2 次力气的重量'));
    // 剩下的理由（第一次的已经说了）都一样时，只在列表上面说一次
    const rs = xs.map(why), same = rs.every(r => r === rs[0]);
    if (same && rs[0]) c.append(note(rs[0]));
    d.pairs.forEach((p, i) => {
      const g = el('div', null, { className: 'gy-pair' });
      g.append(line(p.a, String(i + 1), p.b ? 'A' : '')); // 单个动作不标 A
      if (p.b) g.append(line(p.b, '', 'B'));
      c.append(g);
    });
    return c;
  }

  function logModal(d) {
    const rows = [], secs = [], form = el('div', null, { className: 'gy-form' });
    const scroll = el('div', null, { className: 'gy-body' });
    const had = d.open?.logged || []; // 12-01：今天已经记了的组带出来，接着往下填
    form.append(el('h3', '记录这次训练 · ' + d.title),
      el('p', had.length ? `已经记的 ${had.length} 组带出来了，接着往下填；没做的项次数空着` : '哪一项这次没做，次数空着就行；换了动作在名字旁边选', { className: 'note' }), scroll);
    for (const p of d.pairs) for (const x of [p.a, p.b]) {
      if (!x) continue;
      const sec = el('div', null, { className: 'gy-fx' }), ws = [], cur = { x, id: x.id, rows: [] };
      secs.push(cur);
      const ids = [x.id, ...(x.alts || []).map(a => a.id)];
      const mine = had.filter(o => ids.includes(o.exercise_id));
      if (mine.length) cur.id = mine[0].exercise_id; // 已经换成替代动作记的：照记的那个动作
      const h = el('h4', nameOf(x));
      // 11-29 练的和计划不一样：这一项换成了别的动作就选一下；整项次数都空着 = 这次没做
      if (x.alts?.length) {
        const sel = el('select', null, { className: 'field gy-alt', ariaLabel: nameOf(x) + ' 实际做的动作' });
        sel.append(...[x, ...x.alts].map(a => el('option', a === x ? '照计划' : '换成 ' + nameOf(a), { value: a.id })));
        sel.value = cur.id;
        sel.onchange = () => {
          const a = [x, ...x.alts].find(y => y.id === sel.value), was = [x, ...x.alts].find(y => y.id === cur.id);
          ws.forEach(f => { if (f.value === String(was.weight ?? '')) f.value = a.weight ?? ''; }); // 没改过的重量换成新动作的建议
          cur.id = a.id;
        };
        h.append(sel);
      }
      sec.append(h);
      const top = Math.max(x.sets, ...mine.filter(o => o.exercise_id === cur.id).map(o => o.set_no));
      for (let i = 1; i <= top; i++) {
        const o = mine.find(m => m.exercise_id === cur.id && m.set_no === i);
        const w = el('input', null, { type: 'number', step: '0.5', min: '0', value: o ? o.weight : x.weight ?? '', className: 'field', inputMode: 'decimal', ariaLabel: '第 ' + i + ' 组重量 kg' });
        const r = el('input', null, { type: 'number', min: '0', max: '100', value: o ? o.reps : '', placeholder: x.rep_low != null ? x.rep_low + '–' + x.rep_high : '次数', className: 'field', inputMode: 'numeric', ariaLabel: '第 ' + i + ' 组次数' });
        w.dataset.v0 = w.value; r.dataset.v0 = r.value; // 带出来的值：没改过就不算「填了还没保存」
        const row = el('div', null, { className: 'gy-set' }); // 11-26 用户：身体很好，不用每组问疼不疼
        row.append(el('span', '第 ' + i + ' 组'), w, el('span', 'kg ×'), r, el('span', '次'));
        sec.append(row);
        rows.push({ x, i, w, r });
        cur.rows.push({ x, i, w, r });
        ws.push(w);
      }
      // 第 1 组的重量往下抄到还空着的组（抄过去的、用户没再改的也跟着变）；次数不抄
      ws[0]?.addEventListener('input', () => ws.slice(1).forEach(f => {
        if (f.value !== '' && !f.dataset.copied) return;
        f.value = ws[0].value;
        f.dataset.copied = f.value;
        f.classList.remove('bad');
      }));
      scroll.append(sec);
    }
    const msg = el('p', '', { className: 'gy-msg' }), acts = el('div', null, { className: 'gy-acts' });
    // 12-01：存组和「练完了」分开。补记多半是练完才记：主按钮顺手结束；还要接着练就「只保存」
    const save = el('button', '保存 · 结束训练', { className: 'btn' }), part = el('button', '只保存', { className: 'btn' });
    const cancel = el('button', '先不记', { className: 'btn' });
    acts.append(save, part, cancel);
    // 填了东西又要关（Esc、点遮罩、×、先不记）：在弹层里先问一句，不用 window.confirm
    const ask = el('div', null, { className: 'gy-acts', hidden: true }), q = el('span', null, { className: 'gy-q' });
    const drop = el('button', '放弃', { className: 'btn' }), keep = el('button', '继续填', { className: 'btn' });
    ask.append(q, drop, keep);
    let then = null; // 切路由被拦下时，「放弃」之后接着去那一页
    drop.onclick = () => { closeModal(); if (then) then(); };
    keep.onclick = () => { ask.hidden = true; acts.hidden = false; save.focus(); };
    // 只算用户自己动过的组；从第 1 组抄下去的重量不算
    const typed = () => rows.filter(o => o.r.value !== o.r.dataset.v0 || (o.w.value !== o.w.dataset.v0 && !o.w.dataset.copied)).length;
    const leave = go => {
      const n = typed();
      if (!n) return false;
      then = go;
      q.textContent = `有 ${n} 组填了还没保存，确定放弃？`;
      acts.hidden = true;
      ask.hidden = false;
      keep.focus();
      return true;
    };
    cancel.onclick = () => leave() || closeModal();
    form.addEventListener('input', e => { e.target.classList.remove('bad'); delete e.target.dataset.copied; }); // 自己改过的格子不再被第 1 组覆盖
    const commit = async end => {
      // 一项的次数全空 = 这次没做（跳过）；填了一部分的才要求填完
      const done = secs.filter(c => c.rows.some(o => o.r.value !== ''));
      const o = done.length ? done.flatMap(c => c.rows).find(o => o.w.value === '' || o.r.value === '') : rows[0];
      if (o) {
        const f = o.w.value === '' ? o.w : o.r;
        msg.textContent = `${nameOf(o.x)} 第 ${o.i} 组还没填` + (f === o.w ? '重量（自重动作填 0）' : '次数');
        f.classList.add('bad');
        f.focus();
        f.scrollIntoView({ block: 'center' });
        return;
      }
      msg.textContent = '';
      const sets = done.flatMap(c => c.rows.map(o => ({ exercise_id: c.id, set_no: o.i, weight: Number(o.w.value), reps: Number(o.r.value), pain: false })));
      const swaps = done.filter(c => c.id !== c.x.id).map(c => ({ planned: c.x.id, actual: c.id }));
      const skipped = end ? secs.filter(c => !done.includes(c)).map(c => c.x.id) : []; // 还没练完：没做的项不算跳过
      const b = end ? save : part, was = b.textContent;
      save.disabled = part.disabled = cancel.disabled = true;
      b.textContent = '正在保存…';
      const ok = await send('/api/gym/log', { day: new Date().toLocaleDateString('sv'), kind: d.kind, deload: d.deload, sets, swaps, skipped, finish: end });
      if (!alive()) return;
      if (ok) { closeModal(); toast(end ? `练完了 · ${d.title} · ${sets.length} 组` : `已保存 ${sets.length} 组 · 今天这次还没结束`); load(); return; }
      msg.textContent = err.textContent; // 失败原因留在弹层里，填好的内容不丢
      err.textContent = '';
      b.textContent = was;
      save.disabled = part.disabled = cancel.disabled = false;
    };
    save.onclick = () => commit(true);
    part.onclick = () => commit(false);
    const foot = el('div', null, { className: 'gy-foot' });
    foot.append(msg, acts, ask);
    form.append(foot);
    const x = shut();
    x.onclick = () => leave() || closeModal(); // × 和「先不记」一样：填了东西先问
    open([x, form], false) // 补记表单很宽：照旧在中间;
    guardModal(leave, typed);
  }

  // 放在 #app 外面：保存后页面重画也不会把它冲掉
  // act = [按钮字, 点了做什么]：带「撤销」的多留几秒
  function toast(t, act) {
    const n = el('div', null, { className: 'solid toast' + (act ? ' act' : ''), role: 'status', popover: 'manual' }); // 最上层，不用拼 z-index
    n.append(t instanceof Node ? t : el('span', t));
    if (act) {
      const u = el('button', act[0], { type: 'button' });
      u.onclick = () => { n.remove(); act[1](); };
      n.append(u);
    }
    // 抽屉开着时外面点不到（dialog 是模态的）：放进去，关了再挪出来
    const scrim = document.getElementById('scrim');
    (scrim.open ? scrim : document.body).append(n);
    n.showPopover();
    afterModal(() => { if (n.isConnected) { document.body.append(n); n.showPopover(); } });
    setTimeout(() => n.remove(), act ? 5000 : 2500);
  }

  // 弹层里每个细分肌群每周几组（近 4 周合计 ÷ 4）；0 组的标「要补练」；on = 点进来的那一块，高亮
  function bars(vol, on) {
    const c = el('div', null, { className: 'gy-vol' }), h = el(on ? 'h4' : 'h3', '每块肌肉每周几组', on ? { className: 'gy-h4' } : {});
    h.append(el('small', '近 4 周平均'));
    c.append(h);
    const all = Object.entries(vol);
    if (all.every(([, v]) => !v)) return c.append(el('p', '还没有记录', { className: 'note' })), c; // 全是 0 时不画十几根空条
    const g = el('div', null, { className: 'gy-bars' });
    for (const [m, v] of all) {
      const lab = el('span', null, { className: (v ? '' : 'low') + (m === on ? ' on' : '') }), track = el('i');
      lab.append(el('span', muscleShort(m)), ...(v ? [] : [' · ', el('span', '要补练')]));
      if (v) { const f = el('b'); f.style.width = Math.min(wk(v), CAP) / CAP * 100 + '%'; track.append(f); }
      g.append(lab, track, el('em', fmtNum(wk(v)), { className: v ? '' : 'low' }));
    }
    c.append(g);
    return c;
  }
  const NOTE = '这不是医疗建议。哪里刺痛或关节痛就停，连续两次同一处痛请看医生或理疗师。';
  // 停练的肌肉在这里也能恢复：矮手机上人形收掉后，点不到那一块肌肉
  const volume = (vol, d) => open([shut(), bars(vol), ...d.stopped_muscles.map(mu => stopRow(mu, '恢复练这块')), weekStrip(d.week), el('p', NOTE, { className: 'note' })]);

  // 停练的一块：「先不练：X（连续两次痛）」+ 恢复按钮（/api/gym/resume）；黑卡和肌肉抽屉共用
  function stopRow(mu, label = '已好了，恢复') {
    const row = el('div', null, { className: 'gy-stop' }), ok = el('button', label, { type: 'button', className: 'gy-lbtn' }), t = el('span');
    ok.onclick = async () => {
      ok.disabled = true;
      if (await send('/api/gym/resume', { muscle: mu })) { closeModal(); load(); }
      else ok.disabled = false;
    };
    t.append(el('span', '先不练：'), el('span', muscleName(mu)), el('span', '（连续两次痛）')); // 三段各自翻译
    row.append(t, ok);
    return row;
  }

  // 点一块肌肉 / 一行：这块每周几组、停练的话「恢复练这块」，下面是全部细分肌群（这块高亮）
  function muscle(m, vol, d) {
    const v = wk(vol[m] || 0), h = el('h3', muscleName(m)), say = el('p', null, { className: 'gy-mu' });
    const u = el('span');
    u.append(sets(v));
    if (v) say.append(el('b', fmtNum(v)), ' ', u, ' · ', el('span', '近 4 周平均'));
    else say.append(el('span', '该补了', { className: 'gy-zero' }), ' · ', el('span', '近 4 周没练到'));
    const stop = d.stopped_muscles.includes(m) ? [stopRow(m, '恢复练这块')] : [];
    open([shut(), h, say, ...stop, bars(vol, m), el('p', NOTE, { className: 'note' })]);
  }

  // 本周 7 天（/api/gym/next 的 week.days）：一排胶囊，练过的橙底写 J 号，排了没练橙虚线，今天深色描边
  function weekStrip(w) {
    const ol = el('ol', null, { className: 'gy-wk', ariaLabel: '本周' }), now = ymd(new Date());
    for (const x of w.days || []) {
      const D = new Date(x.day + 'T12:00'), li = el('li', null, { className: 's-' + x.state + (x.day === now ? ' now' : '') });
      // 老记录的 kind 不是 d1–d5 时只写日子
      const j = x.kind && /^d\d$/.test(x.kind) ? ` J${x.kind[1]}` : '';
      li.append(...(x.day === now ? [el('span', '今天', { className: 'lg' }), el('span', '今', { className: 'sh' })] : [el('span', `周${'日一二三四五六'[D.getDay()]}`)]), ...(j ? [el('b', j)] : []));
      if (x.state !== 'rest') li.title = x.state === 'done' ? '练完了' : '还没练';
      if (x.coached) { li.classList.add('co'); li.append(el('span', '教练改过', { className: 'sr' })); }
      ol.append(li);
    }
    return ol;
  }

  // 哪天：今天 / 明天 / 周三
  const dayWord = s => (s === ymd(new Date()) ? '今天' : s === ymd(new Date(Date.now() + 864e5)) ? '明天' : `周${wd(s)}`);

  // 身体卡（主角）：今天三格；正反两面解剖人形（热度 = 近 4 周每周几组，下一次要练的描黑边）+ 右边排行；底下本周 7 天。
  // 点一块肌肉或一行开那块的抽屉，点卡片别处开全部细分肌群。手机只留三格、人形和一行说明（CSS）
  function bodyCard(vol, d, b) {
    const c = card('gy-body tap'), per = Object.fromEntries(Object.entries(vol).map(([m, v]) => [m, wk(v)]));
    const next = new Set(d.day ? d.pairs.flatMap(p => [p.a, p.b]).filter(Boolean).map(x => x.primary) : []);
    const head = el('div', null, { className: 'gy-ch' });
    head.append(el('h2', '身体'), el('span', '颜色 = 近 4 周每周几组', { className: 'gy-mut' }));
    let top;
    if (b?.goal) top = gauges(b, vol, d);
    else {
      top = el('div', null, { className: 'gy-gauges gy-nog' });
      if (b) {
        const go = el('button', '设目标', { type: 'button', className: 'gy-dark' });
        go.onclick = () => goalModal(null);
        top.append(el('p', '定了目标，这里每天有活动、喝水、睡眠三格和热量目标', { className: 'note' }), go);
      } else top.append(failNote('今天的活动、喝水、睡眠'));
    }
    const figs = el('div', null, { className: 'gy-figs' });
    figs.append(figure('front', per, next), figure('back', per, next));
    const rank = Object.entries(per).sort((a, b) => b[1] - a[1]), most = rank[0]?.[1] || 0, zeros = rank.filter(([, v]) => !v);
    const rows = [...rank.filter(([, v]) => v).slice(0, 7 - Math.min(zeros.length, 2)), ...zeros.slice(0, 2)];
    const ml = el('div', null, { className: 'gy-mr' });
    if (!most) ml.append(el('p', '还没有记录', { className: 'note' }));
    else rows.forEach(([m, v], i) => {
      const r = el('button', null, { type: 'button', className: (v ? '' : 'zero') + (next.has(m) ? ' nx' : '') }), bar = el('i'), f = el('b');
      f.style.width = v / most * 100 + '%';
      f.style.setProperty('--i', i);
      bar.append(f);
      const n = el('span', null, { className: 'n' });
      n.append(el('span', muscleShort(m)), ...(v ? [] : [' · ', el('span', '该补了')]), ...(next.has(m) ? [el('small', ' · '), el('small', '下次练')] : []));
      r.append(n, el('em', v ? fmtNum(v) : '0'), bar);
      r.onclick = () => muscle(m, vol, d);
      ml.append(r);
    });
    const leg = el('p', null, { className: 'gy-leg' });
    leg.append(el('span', '少'), el('i'), el('span', `${fmtNum(3.5)}+`), el('span', '组/周'));
    if (most) ml.append(leg);
    const stage = el('div', null, { className: 'gy-bs' });
    stage.append(figs, ml);
    // 手机上排行藏起来：一行说明黑线是什么、哪块 0 组
    const note = el('p', null, { className: 'gy-bnote' });
    if (next.size) note.append(el('i'), el('span', '黑线 = 下次要练'));
    if (most && zeros.length) { const z = el('em'); z.append(el('span', muscleShort(zeros[0][0])), ' 0 · ', el('span', '该补了')); note.append(z); }
    const all = el('button', null, { type: 'button', className: 'gy-vbtn' }); // 只在人形收掉时露出来（CSS）
    all.append(el('span', '每块肌肉每周几组'), icon('next'));
    all.onclick = () => volume(vol, d);
    c.append(head, top, stage, note, all, weekStrip(d.week));
    c.onclick = e => {
      const p = e.target.closest('.fig [data-m]');
      if (p) muscle(p.dataset.m, vol, d);
      else if (!e.target.closest('button')) volume(vol, d);
    };
    return c;
  }

  // 手机上按量出来的结果收东西：人形画不清就先收紧身体卡、再整块收掉；小卡柱子太矮就收掉；
  // 身体卡的按钮把小卡内容挤出卡底时不露（点卡片空白照样打开）。每次都从原样量起，不会来回跳
  function fitPhone(body, cards) {
    const fit = () => {
      if (!body.isConnected) { ro.disconnect(); mo.disconnect(); return; }
      const css = getComputedStyle(body), min = k => parseFloat(css.getPropertyValue(k));
      const h = e => e.getBoundingClientRect().height;
      const lowFig = () => h(body.querySelector('.gy-figs>svg')) < min('--gy-fig-min');
      const lowPods = () => cards.some(c => { const p = c.querySelector('.gy-pods'); return p && h(p) < min('--gy-pods-min'); });
      const spills = () => cards.some(c => { const end = c.getBoundingClientRect().bottom + .5; return [...c.querySelectorAll('*')].some(e => e.getBoundingClientRect().bottom > end); });
      box.classList.remove('gy-tight', 'gy-nofig', 'gy-nopods', 'gy-novbtn');
      if (!matchMedia('(max-width:820px)').matches) return;
      if (lowFig()) box.classList.add('gy-tight');
      if (lowFig()) box.classList.add('gy-nofig');
      if (lowPods()) box.classList.add('gy-nopods');
      if (!box.classList.contains('gy-nofig') && spills()) { // 小卡的字掉出卡底（没设目标时）：人形让出高度
        box.classList.add('gy-tight', 'gy-nofig'); // tight 一起加：卡头收起来，不然会被排到两个按钮下面
        box.classList.remove('gy-nopods');
        if (lowPods()) box.classList.add('gy-nopods');
      }
      if (box.classList.contains('gy-nofig') && spills()) {
        box.classList.add('gy-novbtn');
        box.classList.remove('gy-nopods'); // 按钮让出了高度，柱子重新量
        if (lowPods()) box.classList.add('gy-nopods');
        if (spills()) { // 收了按钮还是放不下：收它没用，放回来；高度又少了，柱子重新量
          box.classList.remove('gy-novbtn', 'gy-nopods');
          if (lowPods()) box.classList.add('gy-nopods');
        }
      }
    };
    // 切译文时卡片外框可能一点不变（人形收着的时候），所以另外盯 data-tr
    const ro = new ResizeObserver(fit), mo = new MutationObserver(fit);
    [box, body, ...cards].forEach(x => ro.observe(x));
    mo.observe(document.documentElement, { attributeFilter: ['data-tr'] });
  }

  // J1–J5：当天那个是「去训练页」的链接，别的点了就今天改练那一天；训练页已经记了组时锁住
  function jdots(d) {
    const lock = started() || !!d.open, jd = el('div', null, { className: 'gy-jd', role: 'group', ariaLabel: '换一天练' });
    for (const x of d.days || []) {
      const on = !!d.day && x.kind === d.kind, n = x.kind[1], j = el(on ? 'a' : 'button', `J${n}`, { className: on ? 'on' : '', title: `第 ${n} 天 · ${x.name}` }); // 名字是看得见的 J 号，哪天练什么放 title
      if (on) { j.href = '#/gym/train'; j.setAttribute('aria-current', 'true'); }
      else { j.type = 'button'; j.disabled = lock; j.onclick = () => pick(x.kind); }
      jd.append(j);
    }
    if (lock) jd.title = '已经记了组：先保存这次，再换别的一天';
    return jd;
  }
  const goBtn = d => {
    const go = el('a', null, { className: 'gy-go', href: '#/gym/train' });
    go.append(el('span', resting(d) && (d.open || started()) ? '结束训练' : d?.open ? '接着练' : '开练'), icon('go'));
    return go;
  };
  // 12-01「结束训练」：今天记了组还没结束时才有。点了这次才算练完（轮换往下一天、训练环打勾），toast 里能撤销
  function endBtn(d) {
    const b = el('button', null, { type: 'button', className: 'gy-tool gy-end' });
    b.append(icon('done'), el('span', '结束训练'));
    b.onclick = async () => {
      if (started()) { location.hash = '#/gym/train'; return; } // 训练页里还有没存上的组：去那里结束，一起存
      closeModal();
      const day = d.day, name = d.title;
      if (!(await send('/api/gym/finish', { day }))) { toast(err.textContent || '没结束成功，请稍后再试'); err.textContent = ''; return; }
      toast(`练完了 · ${name}`, ['撤销', async () => { if (await send('/api/gym/finish', { day, done: false })) load(); }]);
      load();
    };
    return b;
  }
  const toolBtn = (ic, text, fn) => {
    const b = el('button', null, { type: 'button', className: 'gy-tool', title: text });
    b.append(icon(ic), el('span', text));
    b.onclick = fn;
    return b;
  };
  // 一个动作的小卡：线稿缩略图 + 名字 + 组 × 次 · 重量；点开看示范、练到哪、「店里没有」
  function exTile(x, d) {
    const r = el('button', null, { type: 'button', className: 'gy-xt' }), t = el('span', null, { className: 't' }), q = el('small');
    const now = tileNote(d, x); // 教练改过的：写改成什么、原来多少
    if (now) { r.classList.add('co'); q.append(...now); }
    else q.append(`${x.sets} × `, x.target ? el('span', x.target) : `${x.rep_low}–${x.rep_high}`, ' · ',
      x.weight == null ? el('span', '找重量') : x.weight === 0 && x.rep_low == null ? el('span', '自重') : `${kg1(x.weight)} kg`);
    t.append(el('b', nameOf(x)), q);
    r.append(el('img', null, { src: `/img/ex/${x.id}.svg`, alt: '', loading: 'lazy' }), t);
    r.onclick = () => detail(x, [x.note, x.reason].filter(Boolean).join(' · '));
    return r;
  }

  // 「还有 N 个动作」：N = 卡片上真正没露出来的个数（CSS 收起的 + 高度不够、字会叠在一起而收起的），窗口变了重算；点开完整动作单
  function moreBtn(xl, d) {
    const more = el('button', null, { type: 'button', className: 'gy-more', hidden: true }), tiles = [...xl.children];
    more.onclick = () => exList(d);
    let said = 0;
    const fit = () => {
      if (!xl.isConnected) return ro.disconnect();
      tiles.forEach(t => (t.hidden = false));
      if (!xl.offsetParent) { more.hidden = true; return; } // 手机、反馈没填：列表换成一排缩略图，一个不少
      let on = tiles.filter(t => t.offsetParent);
      more.hidden = on.length === tiles.length;
      while (on.length && on.some(t => t.lastChild.offsetHeight > t.offsetHeight)) {
        on.pop().hidden = true;
        more.hidden = false;
      }
      const n = tiles.length - on.length;
      if (n && n !== said) more.textContent = `还有 ${said = n} 个动作`;
    };
    const ro = new ResizeObserver(fit);
    ro.observe(xl);
    return more;
  }

  // 下一次训练（右上）：「下一次训练 · 周三 14:00」、J 号（细）+ 名字（粗）、几个动作约几分钟；
  // 全部动作两列（线稿缩略图）；底下 热身、J1–J5、橙色「开练 →」。手机上只留标题、一排缩略图和「开练」，点卡片开动作单抽屉
  function woCard(d, sched) {
    const c = card('gy-wo tap'), w = d.week;
    const k = el('p', null, { className: 'gy-k' }), h = el('h2', null, { className: 'gy-wh' }), m = el('p', null, { className: 'gy-wm' });
    const log = el('button', '补记', { type: 'button', className: 'gy-log', title: '练完了才想起来记：一次填完' });
    log.onclick = () => logModal(d);
    const body = [], stops = el('div', null, { className: 'gy-ls' });
    stops.append(...d.stopped_muscles.map(mu => stopRow(mu)), ...coach.painRows());
    stops.dataset.scrollOk = '';
    if (d.pains?.length) stops.classList.add('pain'); // 手机卡上也露：抽屉里写着「不疼了在训练卡点恢复」
    if (d.day) {
      const at = gymAt(sched, d.day);
      // 休息、有氧、先别练：只写哪一天，不写「下一次训练」和钟点，免得和下面那句打架
      if (resting(d)) k.append(el('span', dayWord(d.day)), ...(d.open ? [' · ', el('span', `已记 ${d.open.n} 组`)] : []));
      else if (d.open) k.append(el('span', '今天在练'), ' · ', el('span', `已记 ${d.open.n} 组`)); // 没点结束：还停在这一次
      else k.append(el('span', '下一次训练'), ' · ', el('span', dayWord(d.day)), ...(at ? [' ' + at] : []));
      const name = d.days?.find(x => x.kind === d.kind)?.name;
      h.title = d.title;
      h.append(el('span', `J${d.kind[1]}`, { className: 'j' }), el('span', name || d.title, { className: 'tx' }));
      if (d.deload) h.append(el('span', '减量周', { className: 'chip gy-deload', style: '--c:var(--k-flex)' }));
      const xs = d.pairs.flatMap(p => [p.a, p.b]).filter(Boolean);
      // 这周已经练够了还来练：写「本周加练」，不写「第 4 / 3 次」
      const rest = resting(d); // 教练改成了休息 / 轻松有氧 / 先别练
      m.append(...(rest ? [] : [el('span', `${xs.length} 个动作`)]), ...(!rest && d.minutes ? [' · ≈ ', el('span', `${d.minutes} 分钟`)] : []),
        ...(w.n ? [rest ? '' : ' · ', el('span', w.done >= w.n ? '本周加练' : `本周第 ${w.done + 1} / ${w.n} 次`)] : []));
      const xl = el('div', null, { className: 'gy-xl' }), strip = el('div', null, { className: 'gy-strip', ariaHidden: 'true' });
      xl.append(...xs.map(x => exTile(x, d)));
      const more = moreBtn(xl, d);
      strip.append(...xs.map(x => el('img', null, { src: `/img/ex/${x.id}.svg`, alt: '', loading: 'lazy', className: tileNote(d, x) ? 'co' : '' })));
      body.push(coach.row(), ...(stops.children.length ? [stops] : []), ...(rest ? [coach.restBlock()] : []), ...(xs.length ? [xl, more, strip] : []));
    } else {
      // 本周排的都练完了，或这周根本没排：一句话 + 圆点选一天就今天练
      k.textContent = w.done ? `排的 ${w.n} 次都练完了` : '还想练？';
      h.append(el('span', w.done ? '本周练完了' : '这周没有排健身', { className: 'tx' }));
      body.push(coach.row(), ...(stops.children.length ? [stops] : []));
      if (d.days?.length) m.append(started() ? '已经记了组：先保存这次，再换别的一天' : '还想练就在下面选一天');
    }
    const hd = el('div', null, { className: 'gy-wt0' }), ttl = el('div');
    ttl.append(k, h, m);
    hd.append(ttl, ...(d.day && !d.pairs.length ? [] : [log]));
    const foot = el('div', null, { className: 'gy-lb' });
    // 在练的时候不能换一天（J 号本来也锁着），那一格换成「结束训练」
    // 练到一半热身早做过了，让位给「结束训练」（抽屉里还有热身）
    foot.append(coach.roundBtn(), ...(d.day && !d.open && d.pairs.length ? [toolBtn('warm', '热身', () => warmup(d.warmup))] : []), ...(!d.open ? [jdots(d)] : resting(d) ? [] : [endBtn(d)]), ...(d.day ? [goBtn(d)] : [])); // 停练了又记过组：右边那颗就是「结束训练」（手机卡上只看得到它）
    c.append(hd, ...body, foot);
    if (resting(d)) c.classList.add('gy-noex');
    c.onclick = e => { if (!e.target.closest('button,a,.gy-fb,.gy-rest')) exList(d); };
    return c;
  }
  // 动作单：抽屉里一个动作一行，点开看示范、练到哪、「店里没有」；底下热身、补记、换一天（手机卡片上放不下的都在这）
  function exList(d) {
    const h = el('h3', d.title || '健身'), a = about(d.about), foot = el('div', null, { className: 'gy-lb gy-xfoot' });
    const log = toolBtn('day', '补记', () => logModal(d));
    foot.append(...(d.pairs.length ? [...(resting(d) ? [] : [toolBtn('warm', '热身', () => warmup(d.warmup))]), log] : d.day ? [] : [log]), d.open ? endBtn(d) : jdots(d));
    open([shut(), h, ...(a ? [el('p', a, { className: 'note' })] : []), ...coach.painRows(), ...(resting(d) ? [coach.restBlock()] : []), ...(d.pairs.length ? [list(d)] : []), foot]);
  }

  // 换一天：toast 里「撤销」= 回到原来选的那天（原来没选就是不选，照日程）
  function pick(kind) {
    const was = pickedKind();
    closeModal();
    if (started()) return load(); // 这页画好以后，另一个标签页里已经记了组：别换掉它
    pickDay(kind);
    load();
    toast(`今天改练第 ${kind[1]} 天`, ['撤销', () => { if (!started()) pickDay(was); load(); }]);
  }

  // ===== 11-29 减脂目标（spec 2026-11-29-fitness-goal-design「页面」）：数字全由后端 body.py 算，这里只画 =====
  // 设目标表单：没目标时「设目标」、有目标时「改目标」，都在抽屉里开同一张；点保存才写进库
  function goalForm(g) {
    const v = g || { start_day: ymd(new Date()), bottle_ml: 500 }; // 公开仓库：身高、体重这些不给默认值，自己填
    const f = el('form', null, { className: 'gy-gform' }), ins = {};
    const field = (k, lab, type, unit, attrs) => {
      const l = el('label'), row = el('div', null, { className: 'gy-in' });
      const i = el('input', null, { type, name: k, value: v[k] ?? '', required: true, className: 'field', ...attrs });
      row.append(i, ...(unit ? [el('small', unit)] : []));
      l.append(el('span', lab), row);
      ins[k] = i;
      return l;
    };
    const num = (k, lab, unit, min, max, step) => field(k, lab, 'number', unit, { min, max, step, inputMode: 'decimal' });
    // 性别用两个单选，不用下拉：下拉的选项翻译走不到
    const sexL = el('fieldset', null, { className: 'gy-sex' });
    sexL.append(el('legend', '性别')); // 不预选；required 让浏览器拦住没选就存
    for (const [k, t] of [['male', '男'], ['female', '女']]) {
      const l = el('label'), r = el('input', null, { type: 'radio', name: 'sex', value: k, checked: v.sex === k, required: true });
      l.append(r, el('span', t));
      sexL.append(l);
    }
    f.append(num('start_kg', '起点体重', 'kg', 30, 250, 0.1), field('start_day', '起点日期', 'date'),
      num('target_lo', '目标下限', 'kg', 30, 250, 0.1), num('target_hi', '目标上限', 'kg', 30, 250, 0.1), field('end_day', '期限', 'date'),
      num('height_cm', '身高', 'cm', 120, 230, 0.5), num('age', '年龄', '岁', 10, 100, 1), sexL, num('bottle_ml', '一瓶水', 'ml', 100, 2000, 50));
    const msg = el('p', '', { className: 'gy-msg' }), acts = el('div', null, { className: 'gy-acts' });
    const save = el('button', '保存目标', { className: 'gy-dark gy-save' });
    acts.append(save, msg);
    f.append(acts);
    f.onsubmit = async e => {
      e.preventDefault();
      const out = Object.fromEntries(Object.entries(ins).map(([k, i]) => [k, i.type === 'number' ? Number(i.value) : i.value]));
      out.sex = f.elements.sex.value;
      // 后端也查；这两条在这里先说，免得白跑一趟
      if (out.target_lo > out.target_hi) return (msg.textContent = '目标下限不能比上限大');
      if (out.end_day <= out.start_day) return (msg.textContent = '期限要在起点之后');
      if (out.start_kg <= (out.target_lo + out.target_hi) / 2) return (msg.textContent = '起点体重要比目标中间值重');
      msg.textContent = '';
      const ok = await send('/api/body/goal', out, 'PUT');
      if (!alive()) return;
      if (ok) { closeModal(); toast('目标存好了'); load(); return; }
      msg.textContent = err.textContent; // 原因留在表单旁边
      err.textContent = '';
    };
    return f;
  }
  const goalModal = g => open([shut(), el('h3', g ? '改目标' : '设个减脂目标'),
    ...(g ? [] : [el('p', '填好起点和目标，之后每周称一次体重，点会画在计划线上。点保存才记下。', { className: 'note gy-gnote' })]), goalForm(g)]);

  // 已减 x kg + 状态：在线上 / 比计划快 / 比计划慢 / 数据还不够
  function lostLine(b) {
    const s = b.status, big = el('div', null, { className: 'gy-lost' }), n = el('b', kg1(Math.abs(b.lost)));
    n.append(el('small', 'kg'));
    const chip = el('span', null, { className: 'gy-st ' + s.state });
    chip.append(el('span', ST[s.state]), ...(s.diff != null && s.state !== 'on' ? [` ${kg1(Math.abs(s.diff))} kg`] : []));
    big.append(chip, el('span', b.lost < 0 ? '多了' : '已减'), n);
    return big;
  }

  // 体重图（spec「右上体重」）：真实称重点直线连（不平滑、不插值）+ 下面淡橙面积，计划起点到目标的灰虚线，
  // 目标是一个数画绿虚线、是区间画淡绿带，「今天」竖线，月份刻度，没有格网。悬停 / 方向键看每次称重；回车开历次称重（点击由卡片接）。
  // SVG 里的字翻译走不到：月份用浏览器的法语 / 中文缩写，「目标」「今天」两个字按界面语言写
  function chart(b) {
    const g = b.goal, ws = b.weights, now = ymd(new Date()), anim = first, fr = document.documentElement.classList.contains('bi');
    const wrap = el('div', null, { className: 'gy-chart', tabIndex: 0, role: 'button' });
    wrap.setAttribute('aria-label', ws.length ? `体重：称了 ${ws.length} 次，最近 ${kg1(ws.at(-1).kg)} kg` : '体重：还没称过');
    const svg = document.createElementNS(NS, 'svg'), tip = el('div', null, { className: 'gy-tip', hidden: true });
    svg.setAttribute('aria-hidden', 'true');
    wrap.append(svg, tip);
    const T = s => Date.parse(s), t0 = T(g.start_day), t1 = T(g.end_day), tn = T(now), one = g.target_lo === g.target_hi;
    const ts = [t0, t1, ...ws.map(w => T(w.day))], x0 = Math.min(...ts), x1 = Math.max(...ts);
    const ks = [g.start_kg, g.target_lo, g.target_hi, ...ws.map(w => w.kg)], y0 = Math.min(...ks) - 1.5, y1 = Math.max(...ks) + 1.5;
    const mon = new Intl.DateTimeFormat(fr ? 'fr' : 'zh', { month: 'short', timeZone: 'UTC' });
    // 能看的点：每次称重；一次都没称就只有计划起点
    const pts = ws.length ? ws : [{ day: g.start_day, kg: g.start_kg, start: true }];
    let H = 0, P = null, sx = null, sy = null, at = -1, drawn = false;
    const paint = () => {
      const W = wrap.clientWidth;
      H = wrap.clientHeight;
      if (!W || !H) return;
      const small = W < 260; // 手机小卡：迷你版，不放字
      P = small ? { l: 6, r: 8, t: 8, b: 6 } : { l: 12, r: 12, t: 30, b: 26 };
      sx = t => P.l + (t - x0) / (x1 - x0) * (W - P.l - P.r);
      sy = k => P.t + (y1 - k) / (y1 - y0) * (H - P.t - P.b);
      const f = n => n.toFixed(1), fx = anim && !drawn ? ' in' : '', base = H - P.b, X = t => f(sx(t)), Y = k => f(sy(k));
      let s = '<defs><linearGradient id="gy-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FF4D2D" stop-opacity=".22"/><stop offset="1" stop-color="#FF4D2D" stop-opacity="0"/></linearGradient></defs>';
      s += one ? `<line x1="${P.l}" x2="${W - P.r}" y1="${Y(g.target_lo)}" y2="${Y(g.target_lo)}" class="goal"/>`
        : `<rect x="${P.l}" width="${W - P.l - P.r}" y="${Y(g.target_hi)}" height="${f(sy(g.target_lo) - sy(g.target_hi))}" rx="6" class="band"/>`;
      if (!small) s += `<text x="${W - P.r}" y="${f(sy(g.target_hi) - 7)}" text-anchor="end" class="gl">${tgt(g)} kg · ${fr ? 'objectif' : '目标'}</text>`;
      s += `<line x1="${X(t0)}" y1="${Y(g.start_kg)}" x2="${X(t1)}" y2="${Y(b.plan.mid)}" class="plan"/>`;
      const inNow = tn >= x0 && tn <= x1, nx = sx(tn);
      if (inNow) s += `<line x1="${f(nx)}" x2="${f(nx)}" y1="${P.t}" y2="${base}" class="now"/>`;
      if (!small) {
        // 月份刻度：每月 1 号，挤就隔几个月一个；离「今天」太近的让位
        const per = (W - P.l - P.r) / ((x1 - x0) / (30.4 * 864e5)), step = Math.max(1, Math.ceil(46 / per));
        const d = new Date(x0); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + 1, 1); d.setUTCHours(0, 0, 0, 0);
        for (let i = 0; +d <= x1; i++, d.setUTCMonth(d.getUTCMonth() + 1)) {
          const x = sx(+d);
          if (i % step || x < P.l + 14 || x > W - P.r - 14 || (inNow && Math.abs(x - nx) < 34)) continue;
          s += `<text x="${f(x)}" y="${H - 6}" text-anchor="middle" class="ax">${mon.format(d)}</text>`;
        }
        if (inNow) s += `<text x="${f(nx)}" y="${H - 6}" text-anchor="middle" class="ax tn">${fr ? 'auj.' : '今天'}</text>`;
      }
      if (ws.length > 1) {
        const xy = ws.map(w => X(T(w.day)) + ',' + Y(w.kg));
        s += `<polygon points="${xy.join(' ')} ${X(T(ws.at(-1).day))},${base} ${X(T(ws[0].day))},${base}" class="area${fx}"/>`;
        // 线的渐变按画布坐标从第一次到最近一次：两次一样重时线是水平的，按包围盒算会画不出来
        s += `<linearGradient id="gy-wl" gradientUnits="userSpaceOnUse" x1="${X(T(ws[0].day))}" x2="${X(T(ws.at(-1).day))}"><stop offset="0" stop-color="#FFB49E"/><stop offset="1" stop-color="#FF4D2D"/></linearGradient>`
          + `<polyline points="${xy.join(' ')}" pathLength="100" class="wl${fx}"/>`;
      }
      s += `<line class="cross" y1="${P.t}" y2="${base}" visibility="hidden"/>`;
      if (!ws.length) s += `<circle cx="${X(t0)}" cy="${Y(g.start_kg)}" r="${small ? 3 : 4.5}" class="st"/>`;
      // 点上的数字：从最近一次往前，离上一个数字太近的不写
      let lx = Infinity;
      ws.forEach((w, i) => { s += `<circle cx="${X(T(w.day))}" cy="${Y(w.kg)}" r="${i === ws.length - 1 ? (small ? 4 : 6) : (small ? 3 : 4.5)}" class="wd${i === ws.length - 1 ? ' last' + fx : ''}"/>`; });
      if (!small) [...pts].reverse().forEach(p => {
        const x = sx(T(p.day));
        if (lx - x < 30) return;
        lx = x;
        s += `<text x="${f(x)}" y="${f(sy(p.kg) - 13)}" text-anchor="middle" class="pl">${kg1(p.kg)}</text>`;
      });
      svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
      svg.innerHTML = s; // 只有上面算出来的数字和写死的两个词，没有外来文字
      drawn = true; // 入场只描一次：拉窗口重画时不再重播
      if (at >= 0) show(at);
    };
    // 提示框：kg 在前，日期和那天的计划在后
    const show = i => {
      at = i;
      const p = pts[i], x = sx(T(p.day)), cr = svg.querySelector('.cross');
      cr.setAttribute('x1', x); cr.setAttribute('x2', x); cr.setAttribute('visibility', 'visible');
      tip.replaceChildren(el('b', `${kg1(p.kg)} kg`), el('span', md(p.day)), el('span', p.start ? '计划起点' : `计划 ${kg1(planAt(b, p.day))} kg`));
      tip.hidden = false;
      tip.style.left = Math.min(Math.max(x, 50), wrap.clientWidth - 50) + 'px';
      tip.style.top = (sy(p.kg) < H / 2 ? H - P.b - 58 : P.t - 4) + 'px'; // 点在上半截就把提示放到下面，别盖住点
    };
    const hide = () => { at = -1; tip.hidden = true; svg.querySelector('.cross')?.setAttribute('visibility', 'hidden'); };
    wrap.onpointermove = e => {
      if (!sx || e.pointerType === 'touch' || wrap.clientWidth < 260) return;
      const x = e.clientX - wrap.getBoundingClientRect().left;
      let best = 0;
      pts.forEach((p, i) => { if (Math.abs(sx(T(p.day)) - x) < Math.abs(sx(T(pts[best].day)) - x)) best = i; });
      show(best);
    };
    wrap.onpointerleave = hide;
    wrap.onfocus = () => sx && show(pts.length - 1);
    wrap.onblur = hide;
    wrap.onkeydown = e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); weights(b); return; }
      const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (d && sx) { e.preventDefault(); show(Math.min(Math.max((at < 0 ? pts.length - 1 : at) + d, 0), pts.length - 1)); }
    };
    // 宽高变了（转屏、拉窗口）重画；卡片被换掉以后不再管
    const ro = new ResizeObserver(() => (wrap.isConnected ? paint() : ro.disconnect()));
    ro.observe(wrap);
    return wrap;
  }

  // 记体重（弹层）：默认今天，0.1 kg 一档，回车就存
  function weigh(b) {
    const f = el('form', null, { className: 'gy-weigh' }), last = b.weights.at(-1), now = ymd(new Date());
    const lab = el('div', null, { className: 'lab' });
    lab.append(...(last ? [el('small', `上次 ${dm(last.day)} · ${kg1(last.kg)} kg`)] : []));
    const kg = el('input', null, { type: 'number', step: '0.1', min: '30', max: '250', required: true, className: 'field', inputMode: 'decimal',
      placeholder: kg1(last ? last.kg : b.goal.start_kg), ariaLabel: '体重 kg' });
    const day = el('input', null, { type: 'date', value: now, max: now, required: true, className: 'field', ariaLabel: '称的日期' });
    const go = el('button', '记下', { className: 'gy-dark' });
    f.append(lab, kg, day, go);
    f.onsubmit = async e => {
      e.preventDefault();
      const v = Math.round(Number(kg.value) * 10) / 10;
      if (await send('/api/body/weight', { day: day.value, kg: v })) { closeModal(); toast(`记下了 · ${kg1(v)} kg`); load(); }
    };
    return f;
  }
  // 今天还没称、且上次称过 ≥ 7 天或今天周日：「+ 称重」高亮
  const due = b => {
    const last = b.weights.at(-1), now = ymd(new Date());
    return !last || (last.day !== now && ((Date.parse(now) - Date.parse(last.day)) / 864e5 >= 7 || new Date().getDay() === 0));
  };
  function weighModal(b) {
    const f = weigh(b);
    open([shut(), el('h3', due(b) ? '该称体重了' : '记体重'), f]);
    f.querySelector('input').focus();
  }
  // 点体重条：最近一次（下面一张体重图，11-30 起从主页挪进这里）（没称过就是计划起点）、状态，历次称重（新的在上，每次和那天的计划差多少），计划，「+ 称重」，下面直接是改目标的表单
  function weights(b) {
    const g = b.goal, ws = [...b.weights].reverse(), last = ws[0], ol = el('ol', null, { className: 'gy-wl' });
    for (const w of ws) {
      const li = el('li'), k = el('b', kg1(w.kg)), d = w.kg - planAt(b, w.day);
      k.append(el('small', 'kg'));
      li.append(el('span', dm(w.day), { className: 'd' }), k, el('small', `计划 ${kg1(planAt(b, w.day))} kg`), el('em', (d > 0 ? '+' : d < 0 ? '−' : '±') + kg1(Math.abs(d)), { className: d > 0.5 ? 'up' : '' }));
      ol.append(li);
    }
    const top = el('p', null, { className: 'gy-wnow' }), n = el('b', kg1(last ? last.kg : g.start_kg));
    n.append(el('small', 'kg'));
    top.append(n, el('span', last ? '上次称重' : '计划起点'), el('span', ' · '), el('span', md(last ? last.day : g.start_day)));
    const plan = el('p', null, { className: 'gy-wplan' }), pv = el('b');
    pv.append(el('span', `每周 ${fmtNum(b.plan.rate, 2)} kg`), ` → ${tgt(g)} kg · `, el('span', ymdLong(g.end_day)));
    plan.append(el('span', '计划'), pv);
    const acts = el('div', null, { className: 'gy-acts' }), add = el('button', '+ 称重', { type: 'button', className: 'gy-dark' });
    add.onclick = () => weighModal(b);
    acts.append(add);
    open([shut(), el('h3', '体重'), top, lostLine(b), chart(b), ws.length ? ol : el('p', '还没称过体重', { className: 'note' }), plan, acts,
      el('h4', '改目标', { className: 'gy-h4' }), goalForm(g)]);
  }


  // 近 7 天七个胶囊（/api/body 的 week，旧的在前）：没数据的那天画斜纹，不当 0；有目标的画一条虚线；最后一个是今天
  function pods(vs, max, line) {
    const p = el('div', null, { className: 'gy-pods' });
    if (line) { const t = el('span', null, { className: 'tl' }); t.style.bottom = line / max * 100 + '%'; p.append(t); }
    vs.forEach((v, i) => {
      const s = el('span', null, { className: 'pod' + (v == null ? ' nd' : '') + (i === vs.length - 1 ? ' now' : '') });
      if (v != null) { const f = el('b'); f.style.height = Math.max(v / max * 100, 8) + '%'; s.append(f); }
      p.append(s);
    });
    return p;
  }
  const days7 = w => w.map((x, i) => el('span', i === w.length - 1 ? '今' : wd(x.day)));
  const SL = { sleep: ['睡眠', '近 7 晚', 'sleep_min'], steps: ['步数', '近 7 天', 'steps'] };
  const avgOf = vs => { const got = vs.filter(v => v != null); return got.length ? Math.round(got.reduce((a, v) => a + v, 0) / got.length) : null; };
  const shown7 = (k, v) => (v == null ? '—' : k === 'sleep' ? hm(v) : fmtNum(v, 0));
  const scale = (k, vs) => Math.max(k === 'sleep' ? 540 : 0, ...vs.map(v => v || 0)) * (k === 'sleep' ? 1 : 1.08) || 1;

  // 睡眠 / 步数小卡（Apple 健康那种周视图）：大字是有数据那几晚的平均，下面七个胶囊；点开看每天
  function podTile(k, b) {
    const [name, span, key] = SL[k], c = card('gy-cap tap gy-' + k), vs = b.week.map(x => x[key]), avg = avgOf(vs);
    const line = k === 'sleep' ? b.rings?.sleep?.target : null;
    const head = el('div', null, { className: 'gy-ch' }), big = el('p', null, { className: 'gy-big' });
    head.append(el('h2', name), el('span', span, { className: 'gy-mut' }), svgI('<path d="M9 6l6 6-6 6"/>', 'chev'));
    big.append(shown7(k, avg), el('small', avg == null ? '还没有数据' : '平均')); // 目标是图上那条虚线，数字在抽屉里
    const dl = el('div', null, { className: 'gy-d7' });
    dl.append(...days7(b.week));
    c.append(head, big, pods(vs, scale(k, vs), line), dl);
    c.tabIndex = 0;
    c.role = 'button';
    c.onclick = () => weekInfo(k, b);
    c.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); weekInfo(k, b); } };
    return c;
  }
  // 抽屉：大一号的七个胶囊 + 每天一行
  function weekInfo(k, b) {
    const [name, span, key] = SL[k], vs = b.week.map(x => x[key]), avg = avgOf(vs), line = k === 'sleep' ? b.rings?.sleep?.target : null;
    const top = el('p', null, { className: 'gy-wnow' }), n = el('b', shown7(k, avg));
    top.append(n, ...(avg == null ? [el('span', '还没有数据')] : [el('span', span), el('span', '平均')]), ...(line ? [el('span', ' · '), el('span', '目标'), el('span', hm(line))] : []));
    const ch = el('div', null, { className: 'gy-cap gy-' + k + ' big' }), dl = el('div', null, { className: 'gy-d7' });
    dl.append(...days7(b.week));
    ch.append(pods(vs, scale(k, vs), line), dl);
    const ol = el('ol', null, { className: 'gy-wl' });
    for (const x of [...b.week].reverse()) {
      const li = el('li'), v = x[key];
      li.append(el('span', dm(x.day), { className: 'd' }), el('b', shown7(k, v)), el('small', v == null ? '没数据' : ''), el('em', ''));
      ol.append(li);
    }
    open([shut(), el('h3', name), top, ch, ol, el('p', k === 'sleep' ? '从 Apple Watch 读；手表没戴的那晚是空的，不算进平均' : '从 iPhone / Apple Watch 读', { className: 'note' })]);
  }

  // 体重一条：最近一次（没称过就是计划起点）大字 + 「→ 目标体重 · 还差多少」+ 一根细进度条 + 「+」称重；点开看历次称重、曲线、改目标
  function weightTile(b) {
    const c = card('gy-wtl tap'), g = b?.goal, head = el('h2');
    if (!g) {
      const go = el('button', '设目标', { type: 'button', className: 'gy-tool' });
      go.onclick = () => goalModal(null);
      c.classList.remove('tap');
      head.append('体重');
      c.append(head, b ? el('p', '还没设目标', { className: 'note' }) : failNote('体重'), ...(b ? [go] : []));
      return c;
    }
    const last = b.weights.at(-1), cur = last ? last.kg : g.start_kg, n = el('b', kg1(cur), { className: 'gy-wn' });
    n.append(el('small', 'kg'));
    const rem = Math.round((cur - g.target_hi) * 10) / 10, mid = el('div', null, { className: 'gy-wmid' }), p = el('p');
    const l = el('span'), r = el('span', null, { className: due(b) ? 'due' : '' });
    l.append(`→ ${tgt(g)} kg · `, ...(rem > 0 ? [el('span', '还差'), ` ${kg1(rem)}`] : [el('span', '到目标了')]));
    r.append(...(due(b) ? [el('span', '该称了')] : last ? [el('span', '上次'), ` ${dm(last.day)}`] : []));
    p.append(l, r);
    const bar = el('span', null, { className: 'gy-wbar' }), f = el('b');
    f.style.width = Math.max(b.progress * 100, 3) + '%';
    bar.append(f);
    mid.append(p, bar);
    const add = el('button', null, { type: 'button', className: 'gy-wadd' + (due(b) ? ' due' : ''), ariaLabel: due(b) ? '称重 · 该称体重了' : '称重' });
    add.append(icon('plus'));
    add.onclick = () => weighModal(b);
    // 整条点开历次称重；键盘走标题「体重」这个按钮（整条当按钮会把「+」套在按钮里）
    const hb = el('button', '体重', { type: 'button', className: 'gy-hb' });
    hb.onclick = () => weights(b);
    head.append(hb);
    c.append(head, n, mid, add);
    c.onclick = e => { if (!e.target.closest('button')) weights(b); };
    return c;
  }

  // 一屏（11-28 规矩）：电脑左 57 右 43（左 身体卡，右 训练 / 睡眠、步数 / 体重），手机一列：身体 → 训练 → 三块小卡
  function draw(d, vol, b, sched) {
    hold.reset();
    box.classList.toggle('still', !first);
    const L = bodyCard(vol, d, b), R = el('div', null, { className: 'gy-col gy-r' }), two = el('div', null, { className: 'gy-two' });
    if (b) two.append(podTile('sleep', b), podTile('steps', b));
    two.append(weightTile(b));
    R.append(woCard(d, sched), two);
    box.replaceChildren(L, R);
    fitPhone(L, [...two.children]);
    [L, R.firstChild, ...two.children].forEach((c, i) => c.style.setProperty('--i', i)); // 入场一张接一张
    // 手机标题行：副标题「日期 · 本周 x/n」+ 44px 玻璃称重圆钮（电脑上外壳顶栏有日期、体重条里有「+」，这行藏起来）
    const D = new Date(), sub = el('p', null, { className: 'gy-hs' }), goal = b?.goal;
    sub.append(el('span', `${D.getMonth() + 1}月${D.getDate()}日 · 周${'日一二三四五六'[D.getDay()]}`), ...(d.week.n ? [' · ', el('span', `本周 ${d.week.done}/${d.week.n}`)] : []));
    const hw = goal && el('button', null, { type: 'button', className: 'gy-hw glass' + (due(b) ? ' due' : ''), ariaLabel: due(b) ? '该称体重了' : '记体重' });
    if (hw) { hw.append(icon('plus')); hw.onclick = () => weighModal(b); }
    hd.replaceChildren(sub, ...(hw ? [hw] : []));
    first = false;
  }

  // 实时：弹层开着就等它关了再刷；卡片里的输入框正在填也先等；正在存的话不用管，存好后 load() 本来就会重读
  let waiting = false;
  const refresh = () => {
    if (!alive() || waiting) return;
    if (coach.isOpen()) return load(); // 教练的抽屉就地更新，不用等关
    if (afterModal(() => { waiting = false; refresh(); })) waiting = true;
    else if (!hold.defer(refresh) && !busy) load();
  };
  live(['gym'], refresh);
  flush(); // 训练页没存上的组在后面补；存上了后端会推一声，这里自己刷新
  addEventListener('online', flush);
  onLeave(() => removeEventListener('online', flush));
  await load();
}
