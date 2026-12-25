import { failNote, shown, tidy, minutes, endMin } from '../ui.js';
import { doneKey } from '../calendar.js';
import { every, live, onLeave, retryLater } from '../app.js';
import { ymd, load, loadLog, kit } from '../plan.js';

// 本周计划 · V3 Studio（极速零卡顿 GPU 合成版）
// 核心优化：
// - 筛选 / Focus / 选中日程态全部纯 CSS / class 切换，绝不销毁重建日历 DOM（保留按压触感 + 0 布局抖动）
// - 拖拽全程用 GPU translate3d，不改 top 触发回流
// - 零常驻 filter:blur 动画、零每帧 @property 重绘；抽屉使用非对称丝滑曲线（开 280ms / 关 200ms）

const H0 = 6, H1 = 19.5, SPAN = (H1 - H0) * 60;
const wd = dd => '周' + '日一二三四五六'[dd.getDay()];
const dNum = dd => `${wd(dd)} ${dd.getDate()} 日`;
const dFull = dd => `${dd.getMonth() + 1} 月 ${dd.getDate()} 日 ${wd(dd)}`;

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmtM = m => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(Math.round(m % 60)).padStart(2, '0');
const hh = m => (m / 60).toFixed(1).replace('.0', '');
const durText = m => (m >= 60 ? hh(m) + ' h' : m + ' 分');
const dtOf = s => new Date(s + 'T12:00');
const mnOf = t => (t ? minutes(t) : null);
// 一段的起止：新建、改时间、预览都用它。后端不收跨零点的，所以当天最晚到 23:59
const LAST = 23 * 60 + 59;
function slot(time, dur) {
  const s = mnOf(time) ?? 14 * 60, e = Math.min(LAST, s + dur);
  return { start: fmtM(s), end: fmtM(e), min: e - s, err: e > s ? '' : '23:59 开始排不下了，开始时间往前挪一点。', say: (s + dur > LAST ? '当天最晚排到 23:59。' : '') + (s < H0 * 60 ? '6 点前的不在周计划格子里显示，在主页的当天日程里看。' : '') };
}

const ICON = {
  class: '<svg viewBox="0 0 24 24"><path d="M22 10L12 5 2 10l10 5 10-5z"/><path d="M6 12v5c0 1.5 2.7 3 6 3s6-1.5 6-3v-5"/></svg>',
  ai:    '<svg viewBox="0 0 24 24"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
  sport: '<svg viewBox="0 0 24 24"><path d="M6 7v10M18 7v10M3 9v6M21 9v6M6 12h12"/></svg>',
  meal:  '<svg viewBox="0 0 24 24"><path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2"/><path d="M7 2v20"/><path d="M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3v7"/></svg>',
  habit: '<svg viewBox="0 0 24 24"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>',
  perso: '<svg viewBox="0 0 24 24"><path d="M22 16.92v3a2 2 0 0 1-2.18 2A19.8 19.8 0 0 1 3.1 5.18 2 2 0 0 1 5.1 3h3a2 2 0 0 1 2 1.72c.12.96.36 1.9.7 2.8a2 2 0 0 1-.45 2.11L9.1 10.9a16 16 0 0 0 4 4l1.27-1.27a2 2 0 0 1 2.11-.45c.9.34 1.84.58 2.8.7A2 2 0 0 1 22 16.92z"/></svg>',
  moon:  '<svg viewBox="0 0 24 24"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
  check: '<svg viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>',
  trash: '<svg viewBox="0 0 24 24"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>',
  focus: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>',
  replay:'<svg viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>',
  bars:  '<svg viewBox="0 0 24 24"><line x1="6" y1="20" x2="6" y2="12"/><line x1="12" y1="20" x2="12" y2="5"/><line x1="18" y1="20" x2="18" y2="9"/></svg>',
  plus:  '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  close: '<svg viewBox="0 0 24 24"><path d="M18 6L6 18M6 6l12 12"/></svg>',
};

const CATS = [
  { id: 'ai',    label: 'AI 学习', short: 'AI',   kind: 'proj' },
  { id: 'class', label: '上课',    short: '上课', kind: 'class' },
  { id: 'sport', label: '健身',    short: '健身', kind: 'must' },
  { id: 'meal',  label: '吃饭',    short: '吃饭', kind: 'life' },
  { id: 'habit', label: '日常习惯', short: '习惯', kind: 'must' },
  { id: 'perso', label: '私事',    short: '私事', kind: 'flex' },
];
const EDIT_CATS = CATS.filter(c => c.id !== 'class');

function classify(raw, origK) {
  const s = (raw || '').trim();
  if (/^(早饭|午饭|晚饭|Petit-déj|Déjeuner|Dîner)/i.test(s)) return 'meal';
  if (origK === 'life') return 'life';
  if (origK === 'class') return 'class';
  if (origK === 'flex' || s.includes('打电话') || /appel/i.test(s)) return 'perso';
  if (s.startsWith('健身') || /\b(sport|gym|jambes|pect|dos)\b/i.test(s)) return 'sport';
  if (s.startsWith('学习路线') || s.startsWith('编码课') || s.startsWith('学习地图') || origK === 'proj' || /parcours\s*ia|\b(py\d|pj\d|python)\b/i.test(s)) return 'ai';
  return 'habit';
}

function shortLabel(raw) {
  const s = shown(raw || '').trim();
  if (s.startsWith('早饭')) return '早饭';
  if (s.startsWith('午饭')) return '午饭';
  if (s.startsWith('晚饭')) return '晚饭';
  if (/^\(TP\d|^CM |^Présentation/.test(s)) return s.replace(/ · .*$/, '');
  if (/^TP /.test(s)) return s.replace(/ \(.*$| · .*$/, '');
  if (s.startsWith('法语')) return '法语';
  if (s.includes('练腿') || s.includes('第 3 天 · 腿')) return '练腿';
  if (s.includes('少胸 + 肩 + 三头')) return '少胸 + 肩';
  if (s.includes('肩 + 三头')) return '肩 + 三头';
  if (s.includes('背 + 二头 + 肩强化')) return '背 + 二头 + 肩';
  if (s.includes('上肢泵感')) return '上肢';
  if (s.includes('胸 + 腹')) return '胸 + 腹';
  if (s.includes('背 + 二头')) return '背 + 二头';
  if (s.startsWith('健身')) return '健身';
  if (s.includes('pj01-1')) return 'AI 学习 · pj01-1';
  if (s.includes('第一段')) return 'AI 学习 · 第一段';
  if (s.includes('第二段')) return 'AI 学习 · 第二段';
  if (s.startsWith('学习路线')) return 'AI 学习';
  if (s.startsWith('预习')) return '预习';
  if (s.startsWith('课程复习')) {
    const m = s.match(/课程复习[：:]\s*([^\s（(]+)/);
    return m ? `复习 · ${m[1]}` : '课程复习';
  }
  if (s.startsWith('复习')) return '今日复习';
  if (s.startsWith('手写代码')) return '手写代码';
  if (s.includes('投递')) return '投递';
  if (/^CC\d/.test(s)) return '真题 ' + s.slice(0, 3);
  if (s.startsWith('练字')) return '练字';
  if (s.startsWith('看书')) return '看书';
  if (s.includes('打电话')) return '打电话';
  if (s.startsWith('称体重')) return '称体重';
  return tidy(s) || s;
}

function extractRoom(raw) {
  const s = raw || '';
  const m = s.match(/·\s*([A-Za-z0-9 ]+)$/);
  if (m) return m[1].trim();
  return s.match(/\((?:ctre|centre)\s+([^)]+)\)/i)?.[1] || ''; // 校外的课：「TP … (ctre X)」
}

function catToBackendKind(catId, origK) {
  if (origK === 'class') return 'class';
  if (catId === 'ai') return origK === 'must' ? 'must' : 'proj';
  if (catId === 'sport' || catId === 'habit') return 'must';
  if (catId === 'perso') return 'flex';
  if (catId === 'meal') return 'life';
  return origK || 'proj';
}

export async function render(root, alive) {
  let [week, weights] = await Promise.all([load('/api/week'), load('/api/review/weights')]);
  if (!alive()) return;
  if (!week || !week.days?.length) { root.append(failNote('日程')); retryLater(); return; }
  let done = (await loadLog(week))?.done || new Set();
  if (!alive()) return;

  const nowInfo = () => {
    const n = new Date();
    return { today: ymd(n), nowM: n.getHours() * 60 + n.getMinutes() };
  };

  function buildDays(w, doneSet) {
    return w.days.map((d, di) => ({
      raw: d,
      date: d.date,
      head: d.head || '',
      note: d.note || '',
      dd: dtOf(d.date),
      ev: d.rows.map((row, idx) => {
        const s = mnOf(row[0]) ?? 0;
        const e = endMin(row);
        const cat = classify(row[2], row[3]);
        const key = doneKey(d.date, row);
        return {
          id: `${d.date}|${idx}|${row[0]}`,
          key,
          dayIdx: di,
          dayDate: d.date,
          row,
          a: row[0],
          b: row[1] || fmtM(e),
          s,
          e,
          t: shortLabel(row[2]),
          room: extractRoom(row[2]),
          detail: shown(row[2]),
          rawTitle: row[2],
          origK: row[3],
          cat,
          done: doneSet.has(key),
        };
      }),
    }));
  }

  const todayIdx = Math.max(0, week.days.findIndex(d => d.date === ymd(new Date())));
  const state = {
    days: buildDays(week, done),
    energy: null,
    selDay: todayIdx,
    briefDay: todayIdx,
    filter: 'all',
    focusMode: false,
    drawerOpen: false,
    drawerTab: 'energy',
    energyMode: 'active',
    energyFocus: null,
    selectedKey: null,
    draft: { dayIdx: todayIdx, time: '14:00', dur: 60, cat: 'ai' },
    mMode: 'day',
    playIntro: !document.body.classList.contains('settled'),
  };
  const firstWork = state.days[todayIdx]?.ev.find(e => e.cat !== 'life' && e.cat !== 'meal');
  state.selectedKey = firstWork?.key || null;

  // 仅挂载浮层（不再挂载全屏 blur(72px) 动画层，彻底释放 GPU）
  const backdrop = document.createElement('div');
  backdrop.className = 'wks-backdrop';

  const drawer = document.createElement('aside');
  drawer.className = 'wks-drawer';
  drawer.setAttribute('aria-hidden', 'true');
  drawer.innerHTML = `
    <div class="wks-drtop">
      <div class="wks-drseg">
        <button type="button" data-dt="energy">用时</button>
        <button type="button" data-dt="brief">简报</button>
        <button type="button" data-dt="inspect">详情</button>
        <button type="button" data-dt="create">+ 安排</button>
      </div>
      <button type="button" class="wks-drclose" aria-label="关闭">${ICON.close}</button>
    </div>
    <div class="wks-drbody" data-scroll-ok></div>`;
  const drBody = drawer.querySelector('.wks-drbody');

  const mMask = document.createElement('div');
  mMask.className = 'wks-mmask';
  const mSheet = document.createElement('div');
  mSheet.className = 'wks-msheet';
  mSheet.setAttribute('data-scroll-ok', '');
  mMask.append(mSheet);

  document.body.append(backdrop, drawer, mMask);

  const wrap = document.createElement('div');
  wrap.className = 'wks-root';
  wrap.innerHTML = `
    <section class="wks-sheet ${state.playIntro ? 'wks-intro' : ''}" data-filter="all">
      <div class="wks-cmd"></div>
      <div class="wks-heads"></div>
      <div class="wks-grid"></div>
      <div class="wks-soir"></div>
    </section>
    <div class="wks-monly wks-mbar">
      <div class="wks-mseg">
        <button type="button" class="on" data-m="day">日</button>
        <button type="button" data-m="energy">用时</button>
        <button type="button" data-m="week">周</button>
      </div>
      <button type="button" class="wks-mplus" aria-label="安排">${ICON.plus}</button>
    </div>
    <div class="wks-monly wks-mstrip"></div>
    <section class="wks-monly wks-mcard"></section>`;
  root.append(wrap);

  const sheetEl = wrap.querySelector('.wks-sheet');
  const cmdEl = wrap.querySelector('.wks-cmd');
  const headsEl = wrap.querySelector('.wks-heads');
  const gridEl = wrap.querySelector('.wks-grid');
  const soirEl = wrap.querySelector('.wks-soir');
  const mSegEl = wrap.querySelector('.wks-mseg');
  const mPlusBtn = wrap.querySelector('.wks-mplus');
  const mStripEl = wrap.querySelector('.wks-mstrip');
  const mCardEl = wrap.querySelector('.wks-mcard');

  let syncTimer = null;
  function flashSync(msg, isErr = false) {
    const pill = cmdEl.querySelector('.wks-sync');
    if (!pill) return;
    pill.querySelector('span').textContent = msg;
    pill.classList.toggle('err', isErr);
    pill.classList.add('flash');
    clearTimeout(syncTimer);
    syncTimer = setTimeout(() => {
      pill.classList.remove('flash', 'err');
      const sp = pill.querySelector('span');
      if (sp) sp.textContent = '已同步 · AI 已更新';
    }, isErr ? 3600 : 2400);
  }

  function computeEnergy() {
    const mins = { sleep: 0, ai: 0, class: 0, sport: 0, habit: 0, meal: 0, perso: 0 };
    const perDay = state.days.map(d => {
      const bed = d.ev.find(e => e.rawTitle.startsWith('睡觉'));
      const wake = d.ev.find(e => e.rawTitle.startsWith('起床'));
      const slp = (24 * 60 - (bed ? bed.s : 22 * 60)) + (wake ? wake.s : 6 * 60);
      mins.sleep += slp;
      const dm = { sleep: slp, free: 0, ai: 0, class: 0, sport: 0, habit: 0, meal: 0, perso: 0 };
      d.ev.forEach(e => {
        if (e.cat !== 'life' && dm[e.cat] !== undefined) {
          const dur = Math.max(0, e.e - e.s);
          dm[e.cat] += dur;
          mins[e.cat] += dur;
        }
      });
      const usedDay = slp + dm.ai + dm.class + dm.sport + dm.habit + dm.meal + dm.perso;
      dm.free = Math.max(0, 24 * 60 - usedDay) + dm.perso;
      const active = dm.ai + dm.class + dm.sport + dm.habit + dm.perso;
      return { d, dm, active };
    });
    const totalWeek = state.days.length * 24 * 60;
    const used = mins.sleep + mins.ai + mins.class + mins.sport + mins.habit + mins.meal + mins.perso;
    const freeOnly = Math.max(0, totalWeek - used) + mins.perso;
    const bars = [
      { id: 'sleep', label: '睡眠',     m: mins.sleep, color: 'var(--wks-c-sleep)' },
      { id: 'free',  label: '空闲',     m: freeOnly,   color: 'var(--wks-c-free)' },
      { id: 'ai',    label: 'AI 学习',  m: mins.ai,    color: 'var(--wks-c-ai)' },
      { id: 'class', label: '上课',     m: mins.class, color: 'var(--wks-c-class)' },
      { id: 'meal',  label: '吃饭',     m: mins.meal,  color: 'var(--wks-c-meal)' },
      { id: 'habit', label: '日常习惯', m: mins.habit, color: 'var(--wks-c-habit)' },
      { id: 'sport', label: '健身',     m: mins.sport, color: 'var(--wks-c-sport)' },
    ];
    const sportSessions = state.days.reduce((s, d) => s + d.ev.filter(e => e.cat === 'sport').length, 0);
    state.energy = { bars, perDay, totalWeek, activeTotal: mins.ai + mins.class + mins.sport + mins.habit + mins.perso, mins, sportSessions };
    return state.energy;
  }

  // 重读后这 7 天会往后挪：手上的「第几天」按日期重新对上；过了零点，停在「今天」的跟到新的今天（自己点选的日子不动）
  let seen = ymd(new Date());
  function setDays(days) {
    const was = state.days, now = ymd(new Date());
    const to = (i, stay) => Math.max(0, days.findIndex(d => d.date === (was[i]?.date === seen && !stay ? now : was[i]?.date)));
    state.selDay = to(state.selDay);
    state.briefDay = to(state.briefDay, true);
    state.draft = { ...state.draft, dayIdx: to(state.draft.dayIdx, state.draft.picked) }; // 换一份新的：开着的弹窗还用它自己那份
    state.days = days;
    seen = now;
  }

  const refresh = async () => {
    const w = await load('/api/week');
    if (!alive()) return;
    if (w && w.days?.length) week = w;
    const l = await loadLog(week);
    if (!alive()) return;
    if (l) done = l.done;
    setDays(buildDays(week, done));
    renderData(false);
  };

  const { setDone, onEdit, onMove, actions } = kit({ getWeek: () => week, weights: weights || [], after: refresh });

  function findByKey(key) {
    if (!key) return null;
    for (let di = 0; di < state.days.length; di++) {
      const idx = state.days[di].ev.findIndex(e => e.key === key || e.id === key);
      if (idx !== -1) return { d: state.days[di], di, e: state.days[di].ev[idx], idx };
    }
    return null;
  }

  // 纯轻量状态同步：绝不重建日历 DOM！点击零抖动、按压触感完整保留
  function syncVisualState() {
    sheetEl.dataset.filter = state.filter;
    sheetEl.classList.toggle('is-focus', state.focusMode);
    cmdEl.querySelectorAll('[data-fk]').forEach(b => b.classList.toggle('on', b.dataset.fk === state.filter));
    cmdEl.querySelector('.wks-focus')?.classList.toggle('on', state.focusMode);
    cmdEl.querySelector('.wks-enbtn')?.classList.toggle('on', state.drawerOpen && state.drawerTab === 'energy');
    const showSel = state.drawerOpen && state.drawerTab === 'inspect' ? state.selectedKey : null;
    wrap.querySelectorAll('.wks-ev.selected,.wks-spill.selected').forEach(el => {
      if (el.dataset.ekey !== showSel) el.classList.remove('selected');
    });
    if (showSel) {
      wrap.querySelectorAll(`[data-ekey="${CSS.escape(showSel)}"]`).forEach(el => el.classList.add('selected'));
    }
  }

  let drawerSig = '';
  function openDrawer(tab) {
    state.drawerOpen = true;
    if (tab) state.drawerTab = tab;
    syncDrawer();
  }
  function closeDrawer() {
    state.drawerOpen = false;
    syncDrawer();
  }
  function drawerSignature() {
    if (state.drawerTab === 'energy') return `energy|${state.energyMode}|${state.energyFocus || ''}|${state.energy?.activeTotal || 0}`;
    if (state.drawerTab === 'brief') return `brief|${state.briefDay}|${state.days[state.briefDay]?.date || ''}`;
    if (state.drawerTab === 'inspect') return `inspect|${state.selectedKey || ''}|${done.size}`;
    return `create|${state.draft.dayIdx}|${state.draft.time}|${state.draft.dur}|${state.draft.cat}`;
  }
  function syncDrawer() {
    document.body.classList.toggle('wks-drawer-open', state.drawerOpen);
    drawer.classList.toggle('open', state.drawerOpen);
    drawer.setAttribute('aria-hidden', String(!state.drawerOpen));
    drawer.inert = !state.drawerOpen;
    backdrop.classList.toggle('open', state.drawerOpen);
    drawer.querySelectorAll('.wks-drseg button').forEach(b => b.classList.toggle('on', b.dataset.dt === state.drawerTab));
    syncVisualState();
    if (state.drawerOpen) {
      const sig = drawerSignature();
      if (sig !== drawerSig) {
        drawerSig = sig;
        renderDrawerBody(state.energy || computeEnergy());
      }
    }
  }

  const OVER = '晚上 12 点以后算第二天 0 点起，已经超出这 7 天，先换一天。', OUT = '这一晚不在这 7 天里，先刷新页面再加。';
  const NO_TODAY = '这 7 天里没有今天，先刷新页面再加。', TURNED = '刚过零点，今天换了一天，看一眼日期再加。';
  // err：认出来了但不能存，为什么；on：说了「今晚 / 明晚」时，按哪一天当的今天
  function parseQuick(text, days = state.days, draft = state.draft) {
    let { dayIdx, time, dur, cat } = draft, err = '', on = '';
    let clean = text || '';
    const dayMap = { lun: 0, mar: 1, mer: 2, jeu: 3, ven: 4, sam: 5, dim: 6 };
    const dm = clean.match(/\b(lun|mar|mer|jeu|ven|sam|dim)[a-z.]*\b/i);
    if (dm) {
      const targetDow = (dayMap[dm[1].toLowerCase()] + 1) % 7;
      const found = days.findIndex(d => d.dd.getDay() === targetDow);
      if (found >= 0) dayIdx = found;
      clean = clean.replace(dm[0], '');
    }
    const zd = clean.match(/(?<!下)(?:周|星期|礼拜)([日一二三四五六天])/);
    if (zd) {
      const found = days.findIndex(d => d.dd.getDay() === '日一二三四五六'.indexOf(zd[1].replace('天', '日')));
      if (found >= 0) dayIdx = found;
      clean = clean.replace(zd[0], '');
    }
    // 「晚上8点」「今晚 8:30」：先说哪一段再说几点。晚上 12 点到 4 点算第二天的凌晨；第二天排不进这 7 天就不让存
    let hasTime = false;
    const PART = '(今天\\s*晚上|今晚|明天\\s*晚上|明晚|凌晨|早上|上午|中午|下午|傍晚|晚上)?\\s*';
    const zt = clean.match(new RegExp(PART + '(?<!\\d)([01]?\\d|2[0-3])[:：]([0-5]\\d)(?!\\d)')) || clean.match(new RegExp(PART + '(?<!\\d)(1?\\d|2[0-4])\\s*点(?:(半)|\\s*([0-5]\\d)(?:分(?!钟)|(?!\\s*(?:\\d|分|个|小时|h|m))))?', 'i'));
    if (zt) {
      const part = zt[1] || '', night = part.endsWith('晚') || part.endsWith('晚上');
      let h = +zt[2];
      if (/^[今明]/.test(part)) { // 用的时候按现在的日期找：这页可能是昨天开的
        on = ymd(new Date());
        const t = days.findIndex(d => d.date === on), k = part[0] === '明' ? t + 1 : t;
        if (t < 0) err = NO_TODAY; else if (k >= days.length) err = OUT; else dayIdx = k;
      }
      if (/下午|傍晚/.test(part) && h < 12 || part === '中午' && h < 3 || night && h > 4 && h < 12) h += 12;
      else if (h === 24 || night && (h < 5 || h === 12)) { h %= 12; if (dayIdx + 1 < days.length) dayIdx++; else err ||= on ? OUT : OVER; }
      else if (part === '凌晨') h %= 12;
      time = String(h).padStart(2, '0') + ':' + (zt[3] === '半' ? '30' : zt[4] || (/^\d/.test(zt[3] || '') ? zt[3] : '00'));
      clean = clean.replace(zt[0], ' ');
      hasTime = true;
    }
    if (!hasTime) {
      const tmH = clean.match(/\b([6-9]|1\d|2[0-2])\s*h\s*([0-5]\d)?\b/i);
      if (tmH) {
        time = String(+tmH[1]).padStart(2, '0') + ':' + (tmH[2] || '00');
        clean = clean.replace(tmH[0], '');
      }
    }
    const durM = clean.match(/\b([1-5])\s*h\s*(15|30|45)?\b|\b(\d{2,3})\s*(?:min|m)\b/i);
    if (durM) {
      dur = durM[1] ? (+durM[1] * 60 + +(durM[2] || 0)) : Math.max(15, +durM[3]);
      clean = clean.replace(durM[0], '');
    }
    const zm = clean.match(/(?:(\d+(?:\.\d+)?)\s*个?(半)?|半个?)\s*小时(半)?|(\d{2,3})\s*分钟?/);
    if (zm) {
      dur = zm[4] ? Math.max(15, +zm[4]) : Math.min(300, (+(zm[1] || 0)) * 60 + (!zm[1] || zm[2] || zm[3] ? 30 : 0));
      clean = clean.replace(zm[0], '');
    }
    if (/sport|gym|jambes|pect|dos|健身/i.test(clean)) cat = 'sport';
    else if (/ia|python|code|agent|parcours|学习|编码/i.test(clean)) cat = 'ai';
    else if (/dîner|déj|repas|早饭|午饭|晚饭/i.test(clean)) cat = 'meal';
    else if (/appel|电话/i.test(clean)) cat = 'perso';
    else if (/français|lecture|calligraphie|法语|看书|练字|复习/i.test(clean)) cat = 'habit';
    return { dayIdx, time, dur, cat, err, on, title: clean.replace(/\s+/g, ' ').trim() };
  }

  // 快速输入的预览，电脑抽屉和手机弹窗共用
  function preview(box, d, sp, cat) {
    const say = box.querySelector('.wks-nlpsay');
    box.querySelector('.wks-nlpchips').innerHTML = `
      <span class="wks-nlpchip hi">${dNum(d.dd)}</span>
      <span class="wks-nlpchip">${sp.start}–${sp.end} · ${durText(sp.min)}</span>
      <span class="wks-nlpchip">${(CATS.find(c => c.id === cat) || CATS[0]).label}</span>`;
    if (say.textContent !== sp.say) say.textContent = sp.say; // 没变就不动，免得读屏每打一个字念一遍
  }

  // 详情里改时间，电脑抽屉和手机弹窗共用。没动过的结束原样留着（旧安排有跨零点的、不是整刻钟的），动过的和新建一样算
  function retime(box, id, { d, e }, days) {
    const [day, time, len] = ['Day', 'Time', 'Dur'].map(k => box.querySelector(`#${id}${k}`)), say = box.querySelector('.wks-nlpsay'), was = len.value, b = e.row[1] || '';
    const now = () => {
      const to = days[+day.value].date, start = time.value || e.a;
      const same = start === e.a && len.value === was && (to === d.date || b > e.a); // 跨零点的换到别的天，后端不收，只能截
      const sp = same || !b ? { start, end: b, say: '', err: '' } : slot(start, +len.value);
      return { ...sp, to, moved: to !== d.date || start !== e.a || sp.end !== b };
    };
    for (const x of [day, time, len]) x.addEventListener('input', () => { const t = now().say; if (say.textContent !== t) say.textContent = t; });
    return now;
  }

  function renderEnergyHTML(en) {
    const { today } = nowInfo();
    const foc = state.energyFocus;
    const focObj = foc ? en.bars.find(b => b.id === foc) : null;
    const is24 = !foc && state.energyMode === 'full24';

    const vals = en.perDay.map(x => (foc ? (x.dm[foc] || 0) : (is24 ? 24 * 60 : x.active)));
    const ceilH = is24 ? 24 : foc ? Math.max(3, Math.ceil(Math.max(...vals, 60) / 60 / 2) * 2) : Math.max(10, Math.ceil(Math.max(...vals, 60) / 60 / 2) * 2);
    const maxM = ceilH * 60;
    const avgV = vals.reduce((a, b) => a + b, 0) / Math.max(1, vals.length);
    const avgTop = (1 - Math.min(0.95, Math.max(0.05, avgV / maxM))) * 100;
    const ticks = is24 ? [24, 18, 12, 6, 0] : ceilH >= 10 ? [ceilH, Math.round(ceilH * 0.8), Math.round(ceilH * 0.6), Math.round(ceilH * 0.4), Math.round(ceilH * 0.2), 0] : [ceilH, ceilH / 2, 0];

    const yAxis = ticks.map(h => `<span style="top:${(1 - h / ceilH) * 100}%">${h}h</span>`).join('');
    const gLines = ticks.filter(h => h > 0).map(h => `<i class="wks-bcgl" style="top:${(1 - h / ceilH) * 100}%"></i>`).join('');

    const barsHTML = en.perDay.map((x, i) => {
      const v = vals[i], hPct = Math.round(v / maxM * 100);
      let segs;
      if (foc) segs = [{ bg: focObj.color, m: v }];
      else if (is24) segs = [
        { bg: '#4B578C', m: x.dm.sleep },
        { bg: '#5B6FD6', m: x.dm.class + x.dm.ai },
        { bg: '#DF643E', m: x.dm.sport },
        { bg: '#4B978C', m: x.dm.habit },
        { bg: '#C89242', m: x.dm.meal },
        { bg: '#D5D8E0', m: x.dm.free },
      ].filter(s => s.m > 0);
      else segs = [
        { bg: 'linear-gradient(180deg,#6474D6,#4958B8)', m: x.dm.class + x.dm.ai },
        { bg: 'linear-gradient(180deg,#E86F4B,#D95632)', m: x.dm.sport },
        { bg: 'linear-gradient(180deg,#5BA89C,#3D8A7E)', m: x.dm.habit + x.dm.perso },
      ].filter(s => s.m > 0);
      return `<div class="wks-bccol" data-brief="${i}" title="${wd(x.d.dd)} · ${hh(v)} h">
        <div class="wks-bctrack"><div class="wks-bcstack" style="--bi:${i};height:${Math.max(v ? 3 : 0, hPct)}%">
          ${segs.map(s => `<i style="flex:${s.m};background:${s.bg}"></i>`).join('')}
        </div></div>
      </div>`;
    }).join('');

    const valsRow = en.perDay.map((x, i) => `<span class="${x.d.date === today ? 'today' : ''}">${hh(vals[i])}</span>`).join('');
    const daysRow = en.perDay.map(x => `<span class="${x.d.date === today ? 'today' : ''}">${wd(x.d.dd)}</span>`).join('');
    const maxBarM = Math.max(1, ...en.bars.map(b => b.m));
    const heroMin = foc ? focObj.m : (is24 ? en.totalWeek : en.activeTotal);

    return `
      <div class="wks-enhero">
        <div class="wks-ennum">
          <b>${hh(heroMin)} h</b>
          <span>${foc ? focObj.label + ' · ' + Math.round(focObj.m / en.totalWeek * 100) + '%' : (is24 ? '整周' : '有安排')}</span>
        </div>
        ${!foc ? `<div class="wks-enmode">
          <button type="button" class="${state.energyMode === 'active' ? 'on' : ''}" data-em="active">有安排</button>
          <button type="button" class="${state.energyMode === 'full24' ? 'on' : ''}" data-em="full24">24 h</button>
        </div>` : `<button type="button" class="wks-enbtn" data-ef="${foc}" style="height:26px;font-size:11px">全部显示</button>`}
      </div>
      <div class="wks-bchart">
        ${!is24 ? `<div class="wks-bcvalrow"><div></div><div class="wks-bcvals">${valsRow}</div></div>` : ''}
        <div class="wks-bcstage">
          <div class="wks-bcyaxis">${yAxis}</div>
          <div class="wks-bcplot">
            ${gLines}
            ${!is24 ? `<div class="wks-bcavg" style="top:${avgTop.toFixed(1)}%"><span>平均 ${hh(avgV)} h</span></div>` : ''}
            ${barsHTML}
          </div>
        </div>
        <div class="wks-bcxrow"><div></div><div class="wks-bcdays">${daysRow}</div></div>
      </div>
      <div>
        <div class="wks-seclbl"><b>时间分布 · 168 h</b><span>点一类只看它</span></div>
        <div class="wks-ribbon">
          ${en.bars.map(b => `<i class="wks-cat-${b.id} ${foc && foc !== b.id ? 'dim' : ''}" data-ef="${b.id}" style="flex:${Math.max(1, b.m)}"></i>`).join('')}
        </div>
        <div class="wks-enlist">
          ${en.bars.map((b, ri) => `<div class="wks-enrow wks-cat-${b.id} ${foc === b.id ? 'active' : ''} ${foc && foc !== b.id ? 'dim' : ''}" style="--ri:${ri}" data-ef="${b.id}">
            <i></i>
            <span class="rn">${b.label}</span>
            <div class="rmt"><div class="rmf" style="width:${(b.m / maxBarM * 100).toFixed(1)}%"></div></div>
            <span class="rh">${hh(b.m)} h</span>
            <span class="rp">${Math.round(b.m / en.totalWeek * 100)}%</span>
          </div>`).join('')}
        </div>
      </div>
      <div class="wks-kpis">
        <div class="wks-kpi"><b>${hh(en.mins.sleep / Math.max(1, state.days.length))} h</b><small>每晚睡眠</small></div>
        <div class="wks-kpi"><b>${en.sportSessions}×</b><small>健身次数</small></div>
        <div class="wks-kpi"><b>${Math.round(en.bars.find(b => b.id === 'free').m / en.totalWeek * 100)}%</b><small>空闲</small></div>
      </div>`;
  }

  function bindEnergyEvents(scope, isMobile = false) {
    scope.querySelectorAll('[data-em]').forEach(b => b.onclick = () => {
      state.energyMode = b.dataset.em;
      if (isMobile) renderMobile(state.energy); else renderDrawerBody(state.energy);
    });
    scope.querySelectorAll('[data-ef]').forEach(el => el.onclick = () => {
      state.energyFocus = state.energyFocus === el.dataset.ef ? null : el.dataset.ef;
      if (isMobile) renderMobile(state.energy); else renderDrawerBody(state.energy);
    });
    scope.querySelectorAll('.wks-bccol[data-brief]').forEach(el => el.onclick = () => {
      state.briefDay = +el.dataset.brief;
      if (isMobile || innerWidth <= 820) openMBrief(state.briefDay); else openDrawer('brief');
    });
  }

  function renderBriefHTML(dayIdx, en) {
    const d = state.days[dayIdx], dayEn = en.perDay[dayIdx];
    const heavy = dayEn.active >= 8.5 * 60;
    const bus = d.ev.filter(e => /\b\d{1,2}[AB]\b|\d+ ?路|公交|大巴|\bctre\b|\bcentre\b|出门|回家/i.test(e.rawTitle));
    return `
      <div class="wks-ihead">
        <b style="font-size:18px;letter-spacing:-.02em">${dFull(d.dd)}</b>
        <span class="wks-itime">${hh(dayEn.active)} h 有安排</span>
      </div>
      <div class="wks-bbadges">
        <span class="wks-bbadge ${heavy ? 'warn' : ''}">${heavy ? '这天排得满 · 晚上留点余地' : '这天松紧合适'}</span>
      </div>
      ${d.head ? `<div class="wks-idetail"><b>当天概要</b>${esc(shown(d.head))}</div>` : ''}
      ${d.note ? `<div class="wks-idetail"><b>备注与 AI 说明</b>${esc(shown(d.note))}</div>` : ''}
      ${bus.length ? `<div class="wks-idetail"><b>路程与地点</b>${bus.map(b => `<div>• ${b.a} — ${esc(b.detail)}</div>`).join('')}</div>` : ''}`;
  }

  function renderDrawerBody(en) {
    setDays(state.days);
    drawerSig = drawerSignature();
    if (state.drawerTab === 'energy') {
      drBody.innerHTML = renderEnergyHTML(en);
      bindEnergyEvents(drBody, false);
      return;
    }

    if (state.drawerTab === 'brief') {
      drBody.innerHTML = renderBriefHTML(state.briefDay, en) + `
        <div class="wks-iacts">
          <button type="button" class="wks-bsec" id="wksBrPrev">‹ 前一天</button>
          <button type="button" class="wks-bsec" id="wksBrNext">后一天 ›</button>
        </div>`;
      drBody.querySelector('#wksBrPrev').onclick = () => { state.briefDay = (state.briefDay + state.days.length - 1) % state.days.length; renderDrawerBody(en); };
      drBody.querySelector('#wksBrNext').onclick = () => { state.briefDay = (state.briefDay + 1) % state.days.length; renderDrawerBody(en); };
      return;
    }

    if (state.drawerTab === 'create') {
      const dr = { ...state.draft }; // 打的字认出来的只放这里；点选的才记进草稿，再往后打字时没写的就沿用点过的
      const dObj = state.days[dr.dayIdx] || state.days[0];
      drBody.innerHTML = `
        <div class="wks-ihead"><b style="font-size:17px">安排一段时间</b><span class="wks-itime" id="wksNDayBadge">${dNum(dObj.dd)}</span></div>
        <div class="wks-nlp">
          <input class="wks-nlpin" id="wksNlpIn" placeholder="例：周四 15:30 复习算法 1 小时">
          <div class="wks-nlpchips" id="wksNlpChips"></div>
          <p class="wks-nlpsay" role="status"></p>
        </div>
        <div class="wks-egrid">
          <select class="wks-sel" id="wksNDay">${state.days.map((d, i) => `<option value="${i}" ${i === dr.dayIdx ? 'selected' : ''}>${dNum(d.dd)}</option>`).join('')}</select>
          <input class="wks-sel" id="wksNTime" type="time" value="${dr.time}" step="900">
          <select class="wks-sel" id="wksNDur">${[30, 45, 60, 90, 120].map(m => `<option value="${m}" ${m === dr.dur ? 'selected' : ''}>${durText(m)}</option>`).join('')}</select>
        </div>
        <div class="wks-catrow">${EDIT_CATS.map(c => `<button type="button" class="wks-cchip wks-cat-${c.id} ${dr.cat === c.id ? 'on' : ''}" data-ncat="${c.id}"><i></i>${c.short}</button>`).join('')}</div>
        <p class="wks-err" id="wksNErr" role="alert"></p>
        <div class="wks-iacts">
          <button type="button" class="wks-bsec" id="wksNCancel">取消</button>
          <button type="button" class="wks-bpri" id="wksNSave">加进计划</button>
        </div>`;

      const nlpIn = drBody.querySelector('#wksNlpIn');
      const nDay = drBody.querySelector('#wksNDay');
      const nTime = drBody.querySelector('#wksNTime');
      const nDur = drBody.querySelector('#wksNDur');
      const nBadge = drBody.querySelector('#wksNDayBadge');
      const nErr = drBody.querySelector('#wksNErr');
      const nSave = drBody.querySelector('#wksNSave');

      const syncCreateUI = () => {
        const cd = state.days[dr.dayIdx] || state.days[0];
        nDay.value = dr.dayIdx;
        nTime.value = dr.time;
        if (![...nDur.options].some(o => +o.value === dr.dur)) {
          const opt = document.createElement('option');
          opt.value = dr.dur; opt.textContent = durText(dr.dur);
          nDur.append(opt);
        }
        nDur.value = dr.dur;
        nBadge.textContent = `${dNum(cd.dd)}`;
        drBody.querySelectorAll('[data-ncat]').forEach(b => b.classList.toggle('on', b.dataset.ncat === dr.cat));
        preview(drBody, cd, slot(dr.time, dr.dur), dr.cat);
      };
      preview(drBody, dObj, slot(dr.time, dr.dur), dr.cat);

      nlpIn.oninput = () => {
        const p = parseQuick(nlpIn.value);
        dr.dayIdx = p.dayIdx; dr.time = p.time; dr.dur = p.dur; dr.cat = p.cat === 'class' ? 'ai' : p.cat; dr.on = p.on;
        nErr.textContent = p.err;
        syncCreateUI();
      };
      drBody.querySelectorAll('[data-ncat]').forEach(b => b.onclick = () => { dr.cat = state.draft.cat = b.dataset.ncat; syncCreateUI(); });
      nDay.onchange = e => { dr.dayIdx = state.draft.dayIdx = +e.target.value; state.draft.picked = true; syncCreateUI(); };
      nTime.onchange = e => { dr.time = state.draft.time = e.target.value; syncCreateUI(); };
      nDur.onchange = e => { dr.dur = state.draft.dur = +e.target.value; syncCreateUI(); };
      drBody.querySelector('#wksNCancel').onclick = closeDrawer;

      const commitNew = async () => {
        const p = parseQuick(nlpIn.value);
        const title = p.title || nlpIn.value.trim();
        if (!title) { nErr.textContent = '先写个标题再加。'; nlpIn.focus(); return; }
        const no = p.err || slot(dr.time, dr.dur).err;
        if (no) { nErr.textContent = no; nlpIn.focus(); return; }
        if (p.on !== (dr.on || '')) { nlpIn.oninput(); nErr.textContent = TURNED; nlpIn.focus(); return; } // 打字之后过了零点
        const d = state.days[dr.dayIdx] || state.days[0], { start, end } = slot(dr.time, dr.dur);
        nSave.disabled = true; nErr.textContent = '';
        flashSync('正在保存…');
        try {
          await onEdit({ op: 'add', day: d.date, start, end, title, kind: catToBackendKind(dr.cat, null) });
          state.selectedKey = `${d.date}|${start}|${title.split(/\s+/).filter(Boolean).join(' ')}`;
          state.drawerTab = 'inspect';
          syncDrawer();
          flashSync('已加上 · AI 已知道');
        } catch (err) {
          nErr.textContent = err.message || '没加上';
          flashSync(err.message || '没同步上', true);
          nSave.disabled = false;
        }
      };
      nSave.onclick = commitNew;
      nlpIn.onkeydown = e => { if (e.key === 'Enter') commitNew(); };
      return;
    }

    // 详情与调整
    const hit = findByKey(state.selectedKey);
    if (!hit) {
      drBody.innerHTML = `<p style="color:var(--ink3);font-size:13px">点日历里的一件事，看详情、标记完成或改时间。</p>`;
      return;
    }
    const { d, di, e } = hit;
    const dur = Math.max(15, e.e - e.s);
    const catObj = CATS.find(c => c.id === e.cat) || CATS[0];
    const isClass = e.origK === 'class';
    const act = actions();
    const go = act.links ? act.links(e.row) : [];
    const parts = e.detail.split(/；|→/).map(p => p.trim()).filter(Boolean);
    const durOpts = [...new Set([20, 30, 45, 60, 90, 120, 150, dur])].sort((a, b) => a - b);

    drBody.innerHTML = `
      <div class="wks-ihead">
        <span class="wks-itag wks-cat-${e.cat}">${ICON[e.cat] || ICON.habit}${catObj.label}</span>
        <span class="wks-itime">${dFull(d.dd)} · ${e.a}${e.row[1] ? '–' + e.b : ''}</span>
      </div>
      ${isClass
        ? `<div class="wks-ititle" style="padding:0;margin:0">${esc(e.t)}</div>`
        : `<input class="wks-ititle" id="wksEdTitle" value="${esc(e.rawTitle)}" aria-label="标题">`}
      <div class="wks-idetail">
        <b>安排详情</b>
        ${parts.length > 1
          ? `<div>${esc(parts[0])}</div><ol>${parts.slice(1).map(p => `<li>${esc(p)}</li>`).join('')}</ol>`
          : esc(e.detail)}
      </div>
      <div id="wksMoreSlot"></div>
      ${go.length ? `<div class="wks-golinks">${go.map(g => `<a class="wks-golink" href="${esc(g.href)}">${esc(g.text)}</a>`).join('')}</div>` : ''}
      ${isClass
        ? `<div class="wks-locknote">课表上的课，时间改不了。</div>`
        : `<div><div class="wks-egrid">
            <select class="wks-sel" id="wksEdDay">${state.days.map((x, i) => `<option value="${i}" ${i === di ? 'selected' : ''}>${dNum(x.dd)}</option>`).join('')}</select>
            <input class="wks-sel" id="wksEdTime" type="time" value="${e.a}" step="900">
            <select class="wks-sel" id="wksEdDur">${durOpts.map(m => `<option value="${m}" ${m === dur ? 'selected' : ''}>${durText(m)}</option>`).join('')}</select>
          </div><p class="wks-nlpsay" role="status"></p></div>
          <div class="wks-catrow">${EDIT_CATS.map(c => `<button type="button" class="wks-cchip wks-cat-${c.id} ${e.cat === c.id ? 'on' : ''}" data-ecat="${c.id}"><i></i>${c.short}</button>`).join('')}</div>
          ${di < state.days.length - 1 ? `<button type="button" class="wks-bsec" id="wksTomorrow" style="flex:none">没做 → 挪到明天（${e.a}）</button>` : ''}`}
      ${e.origK !== 'life' && !e.done ? `<input class="wks-txt" id="wksDoneNote" placeholder="做完记一句（可不填）" maxlength="200">` : ''}
      <p class="wks-err" id="wksEdErr" role="alert"></p>
      <div class="wks-iacts">
        ${e.origK !== 'life' ? `<button type="button" class="${e.done ? 'wks-bsec done-on' : 'wks-bpri'}" id="wksEdDone">${ICON.check}${e.done ? '已完成 · 点一下撤回' : '标记完成'}</button>` : ''}
        ${!isClass ? `<button type="button" class="wks-bsec" id="wksEdSave">保存</button><button type="button" class="wks-bsec wks-bdel" id="wksEdDel" title="删除" aria-label="删除">${ICON.trash}</button>` : ''}
      </div>`;

    const extra = act.more && act.more(d.raw, e.row);
    if (extra) {
      const slot = drBody.querySelector('#wksMoreSlot');
      extra.then(nodes => {
        if (!alive() || !slot.isConnected) return;
        const box = document.createElement('div');
        box.className = 'wks-idetail';
        box.append(...nodes);
        slot.replaceChildren(box);
      }, () => {});
    }

    drBody.querySelectorAll('.wks-golink').forEach(a => {
      if (a.getAttribute('href')?.startsWith('#')) a.onclick = closeDrawer;
    });

    const edErr = drBody.querySelector('#wksEdErr');
    saveOnEdit(drBody, drBody.querySelector('#wksEdDone'), drBody.querySelector('#wksEdSave'));
    const runOp = async (btn, fn, okMsg) => {
      if (btn) btn.disabled = true;
      edErr.textContent = '';
      flashSync('正在保存…');
      try {
        await fn();
        flashSync(okMsg);
      } catch (err) {
        edErr.textContent = err.message || '没存上';
        flashSync(err.message || '没存上', true);
        if (btn) btn.disabled = false;
      }
    };

    const doneBtn = drBody.querySelector('#wksEdDone');
    if (doneBtn) {
      doneBtn.onclick = () => runOp(doneBtn, () => setDone(d.raw, e.row, !e.done, drBody.querySelector('#wksDoneNote')?.value || ''), e.done ? '已改回没做' : '已标完成 · AI 已知道');
    }

    if (!isClass) {
      let chosenCat = e.cat;
      drBody.querySelectorAll('[data-ecat]').forEach(b => b.onclick = () => {
        chosenCat = b.dataset.ecat;
        drBody.querySelectorAll('[data-ecat]').forEach(x => x.classList.toggle('on', x.dataset.ecat === chosenCat));
      });
      const tomBtn = drBody.querySelector('#wksTomorrow');
      if (tomBtn) {
        tomBtn.onclick = () => runOp(tomBtn, () => onMove(d.raw, e.row, state.days[di + 1].date, e.a, e.row[1] ? e.b : ''), '已挪到明天 · 已同步');
      }
      const saveBtn = drBody.querySelector('#wksEdSave'), when = retime(drBody, 'wksEd', hit, state.days);
      saveBtn.onclick = () => runOp(saveBtn, async () => {
        const newTitle = (drBody.querySelector('#wksEdTitle').value || '').trim() || e.rawTitle;
        const { to, start, end, moved, err } = when(); // 先记下：改标题那步会重读重画
        if (err) throw new Error(err);
        const newKind = catToBackendKind(chosenCat, e.origK);
        const base = { day: d.date, start: e.a, title: e.rawTitle };
        const renamed = newTitle !== e.rawTitle.trim();
        if (renamed || newKind !== e.origK) {
          await onEdit({ op: 'update', ...base, new_title: newTitle, kind: newKind });
        }
        if (moved) {
          await onEdit({ op: 'move', day: d.date, start: e.a, title: renamed ? newTitle : e.rawTitle, to_day: to, to_start: start, to_end: end });
        }
        state.selectedKey = `${to}|${start}|${newTitle.split(/\s+/).filter(Boolean).join(' ')}`;
      }, '已保存 · 已同步');

      const delBtn = drBody.querySelector('#wksEdDel');
      delBtn.onclick = () => {
        if (!confirm(`删掉「${e.t}」？`)) return;
        runOp(delBtn, async () => {
          await onEdit({ op: 'delete', day: d.date, start: e.a, title: e.rawTitle });
          state.selectedKey = null;
          closeDrawer();
        }, '已删除 · 已同步');
      };
    }
  }

  // 仅在数据变化 / 初次挂载 / 重播入场时构建日历 DOM
  // 时间重叠的事件分栏并排（12-01 审核 #15：以前叠着画，14:30 那条压在 13:00 和 15:15 上）。
  // 一串互相接上的算一组；组里按开始时间放进第一条已经空出来的栏。结束时间按画出来的最小高度算，免得短事件看着还是压住。
  function lanes(evs, minSlot = 25) {
    const out = new Map();
    let group = [], cols = [], end = -1;
    const flush = () => { group.forEach(e => { out.get(e).n = cols.length; }); group = []; cols = []; };
    for (const e of [...evs].sort((a, b) => a.s - b.s || b.e - a.e)) {
      if (e.s >= end) flush();
      const ve = Math.max(e.e, e.s + minSlot);
      let k = cols.findIndex(c => c <= e.s);
      if (k < 0) k = cols.length;
      cols[k] = ve;
      out.set(e, { k, n: 1 });
      group.push(e);
      end = Math.max(end, ve);
    }
    flush();
    return out;
  }

  // 详情里主按钮是「标记完成」；改了日期 / 时间 / 时长 / 标题 / 类型，才露出「保存」并换它做主按钮（12-01 审核 #11）
  function saveOnEdit(scope, doneB, saveB) {
    if (!doneB || !saveB) return;
    saveB.hidden = true;
    const show = () => { saveB.hidden = false; saveB.className = 'wks-bpri'; doneB.classList.replace('wks-bpri', 'wks-bsec'); };
    scope.querySelectorAll('.wks-egrid select, .wks-egrid input, #wksEdTitle').forEach(x => x.addEventListener('input', show));
    scope.querySelectorAll('[data-ecat]').forEach(x => x.addEventListener('click', show));
  }

  function renderData(withIntro = state.playIntro) {
    setDays(state.days);
    const en = computeEnergy();
    const { today, nowM } = nowInfo();
    const visibleCats = CATS.map(c => ({ ...c, m: en.mins[c.id] || 0 })).filter(c => c.m > 0);
    const todayDay = state.days.find(d => d.date === today);
    const nextUp = todayDay?.ev.find(e => e.cat !== 'life' && e.cat !== 'meal' && !e.done && e.e > nowM);

    // 1. 命令栏
    cmdEl.innerHTML = `
      <div class="wks-chips">
        <button type="button" class="wks-fchip ${state.filter === 'all' ? 'on' : ''}" data-fk="all">全部</button>
        ${visibleCats.map(c => `<button type="button" class="wks-fchip wks-cat-${c.id} ${state.filter === c.id ? 'on' : ''}" data-fk="${c.id}"><i class="sw"></i>${c.label}<span class="hr">${hh(c.m)} h</span></button>`).join('')}
      </div>
      <div class="wks-cmd-r">
        <button type="button" class="wks-focus ${state.focusMode ? 'on' : ''}">${ICON.focus}专注</button>
        <span class="wks-sync"><i></i><span>已同步 · AI 已更新</span></span>
        <button type="button" class="wks-icbtn" id="wksReplay" title="重放入场动画（R）">${ICON.replay}</button>
        <button type="button" class="wks-enbtn ${state.drawerOpen && state.drawerTab === 'energy' ? 'on' : ''}">${ICON.bars}用时 · ${hh(en.activeTotal)} h</button>
        <button type="button" class="wks-planbtn">${ICON.plus}安排</button>
      </div>`;
    // 筛选 / Focus 走纯轻量 CSS 切换，0 DOM 重建
    cmdEl.querySelectorAll('[data-fk]').forEach(b => b.onclick = () => { state.filter = b.dataset.fk; syncVisualState(); });
    cmdEl.querySelector('.wks-focus').onclick = () => { state.focusMode = !state.focusMode; syncVisualState(); };
    cmdEl.querySelector('#wksReplay').onclick = replayEntrance;
    cmdEl.querySelector('.wks-enbtn').onclick = () => (state.drawerOpen && state.drawerTab === 'energy' ? closeDrawer() : openDrawer('energy'));
    cmdEl.querySelector('.wks-planbtn').onclick = () => openDrawer('create');

    // 2. 周表头
    headsEl.innerHTML = `<div class="wks-hcorner">06:00</div>` + state.days.map((d, i) => {
      const wks = d.ev.filter(e => e.cat !== 'life' && e.cat !== 'meal');
      const dm = wks.reduce((s, e) => s + (e.e - e.s), 0);
      const heavy = dm >= 8.5 * 60;
      const segs = ['ai', 'class', 'sport', 'habit', 'perso'].map(id => ({ id, m: wks.filter(e => e.cat === id).reduce((s, e) => s + (e.e - e.s), 0) })).filter(x => x.m > 0);
      const we = d.dd.getDay() === 0 || d.dd.getDay() === 6;
      return `<div class="wks-dh ${withIntro ? 'wks-intro' : ''} ${d.date === today ? 'today' : ''} ${we ? 'we' : ''}" style="--di:${i}" data-brief="${i}" title="点开看当天简报">
        <div class="wks-dh-row">
          <span class="wks-dh-wd">${wd(d.dd)}</span>
          <span class="wks-dh-num">${d.dd.getDate()}</span>
          <span class="wks-dh-meta">${heavy ? '<i class="wks-loaddot" title="这天排得满（≥ 8.5 h）"></i>' : ''}<span class="wks-dh-h">${hh(dm)} h</span></span>
        </div>
        <div class="wks-dhmix ${withIntro ? 'wks-intro' : ''}" style="--di:${i}">${segs.map(s => `<i class="wks-cat-${s.id}" style="flex:${s.m}"></i>`).join('')}</div>
      </div>`;
    }).join('');
    headsEl.querySelectorAll('[data-brief]').forEach(el => el.onclick = () => { state.briefDay = +el.dataset.brief; openDrawer('brief'); });

    // 3. 主网格 06:30–19:15
    const pct = m => (m - H0 * 60) / SPAN * 100;
    let gut = '', lines = '';
    for (let h = 7; h <= 19; h++) {
      const top = pct(h * 60);
      gut += `<span style="top:${top}%">${String(h).padStart(2, '0')}:00</span>`;
      lines += `<i class="wks-hl ${h % 2 === 0 ? 'even' : ''}" style="top:${top}%"></i>`;
    }
    const showNow = todayDay && nowM >= H0 * 60 && nowM <= H1 * 60;
    gridEl.innerHTML = `<div class="wks-gut">${gut}</div>` + state.days.map((d, di) => {
      const we = d.dd.getDay() === 0 || d.dd.getDay() === 6;
      const evs = d.ev.filter(e => e.cat !== 'life' && e.s >= H0 * 60 && e.s < H1 * 60 && !(e.cat !== 'meal' && e.s >= 18 * 60 + 45));
      const ln = lanes(evs);
      return `<div class="wks-col ${d.date === today ? 'today' : ''} ${we ? 'we' : ''}" data-col="${di}">
        ${evs.map((e, ri) => {
          const { k, n } = ln.get(e), side = n > 1 ? `left:calc(4px + (100% - 8px) * ${k} / ${n});right:auto;width:calc((100% - 8px) / ${n} - 2px);` : '';
          const dur = Math.max(15, Math.min(e.e, H1 * 60) - e.s);
          const one = dur <= 50 || e.cat === 'meal', tall = dur >= 90;
          const past = d.date < today || (d.date === today && e.e <= nowM);
          const isNext = nextUp && e.key === nextUp.key;
          const locked = e.origK === 'class';
          const sub = one ? e.a : e.a + '–' + e.b + (e.room ? ' · ' + esc(e.room) : '');
          return `<div class="wks-ev wks-cat-${e.cat} ${locked ? 'wks-locked' : ''} ${withIntro ? 'wks-intro' : ''} ${isNext ? 'next-up' : ''} ${one ? 'one' : ''} ${tall ? 'tall' : ''} ${past ? 'past' : ''} ${e.done ? 'done' : ''}"
            data-ekey="${esc(e.key)}" data-di="${di}" style="--ci:${di};--ri:${ri};${side}top:${pct(e.s)}%;height:calc(${dur / SPAN * 100}% - 2px);min-height:22px">
            <div class="wks-evtop"><span class="wks-evic">${ICON[e.cat] || ICON.habit}</span><span class="wks-evt">${esc(e.t)}</span>${isNext ? '<i class="wks-nextdot" aria-hidden="true"></i>' : ''}</div>
            <span class="wks-evm">${sub}</span>
            ${locked ? '' : '<div class="wks-resize"></div>'}
          </div>`;
        }).join('')}
        ${d.date === today && showNow ? `<div class="wks-now ${withIntro ? 'wks-intro' : ''}" style="top:${pct(nowM)}%"></div>` : ''}
      </div>`;
    }).join('') + lines + (showNow ? `<span class="wks-nowpill" style="top:${pct(nowM)}%">${fmtM(nowM)}</span>` : '');

    // 4. 晚间「今晚」轨道
    soirEl.innerHTML = `<div class="wks-soirlbl">${ICON.moon}<span>今晚</span><small>19–22 点</small></div>` + state.days.map(d => {
      const evs = d.ev.filter(e => e.cat !== 'life' && e.cat !== 'meal' && e.s >= 18 * 60 + 45);
      return `<div class="wks-soircol ${d.date === today ? 'today' : ''}">
        ${evs.map(e => `<div class="wks-spill wks-cat-${e.cat} ${e.done ? 'done' : ''}" data-ekey="${esc(e.key)}">
          <span class="sd"></span><span class="st">${esc(e.t)}</span><span class="sh">${e.a}</span>
        </div>`).join('')}
      </div>`;
    }).join('');

    state.playIntro = false;
    drawerSig = '';
    syncVisualState();
    if (state.drawerOpen) {
      drawerSig = drawerSignature();
      renderDrawerBody(en);
    } else if (!drBody.childElementCount) {
      // 预热能量抽屉纹理，避免首次点击打开时边建 DOM 边滑入导致首帧掉帧
      drawer.inert = true;
      drawerSig = `energy|${state.energyMode}|${state.energyFocus || ''}|${en.activeTotal}`;
      renderDrawerBody(en);
    }
    bindGridInteractions();
    renderMobile(en);
  }

  function bindGridInteractions() {
    soirEl.querySelectorAll('.wks-spill[data-ekey]').forEach(el => el.onclick = () => {
      state.selectedKey = el.dataset.ekey;
      openDrawer('inspect');
    });

    gridEl.querySelectorAll('.wks-ev[data-ekey]').forEach(el => {
      const key = el.dataset.ekey;
      if (el.classList.contains('wks-locked')) {
        // 课程块走标准 click，保留完整 :active 按压回弹触感，绝不重建 DOM
        el.onclick = ev => {
          ev.stopPropagation();
          state.selectedKey = key;
          openDrawer('inspect');
        };
        return;
      }

      el.onpointerdown = ev => {
        if (ev.button !== 0) return;
        ev.stopPropagation();
        const hit = findByKey(key);
        if (!hit) return;
        const isRz = !!ev.target.closest('.wks-resize'), days = state.days;
        const cols = [...gridEl.querySelectorAll('.wks-col')];
        const colRects = cols.map(c => c.getBoundingClientRect());
        const gridH = colRects[0].height || 1;
        const startY = ev.clientY, startX = ev.clientX;
        const origS = hit.e.s, origE = hit.e.e, dur = Math.max(15, origE - origS);
        let moved = false, curDi = hit.di, newS = origS, newE = origE;

        const onMovePtr = mv => {
          const dx = mv.clientX - startX, dy = mv.clientY - startY;
          if (!moved && Math.abs(dy) < 5 && Math.abs(dx) < 5) return;
          moved = true;
          el.classList.add('dragging');
          const dyMin = Math.round((dy / gridH) * SPAN / 15) * 15;
          if (isRz) {
            newE = Math.max(origS + 15, Math.min(H1 * 60, origE + dyMin));
            el.style.height = `calc(${(newE - origS) / SPAN * 100}% - 2px)`;
          } else {
            newS = Math.max(H0 * 60, Math.min(H1 * 60 - dur, origS + dyMin));
            newE = newS + dur;
            const snapDyPx = ((newS - origS) / SPAN) * gridH;
            let overIdx = curDi;
            for (let idx = 0; idx < colRects.length; idx++) {
              const r = colRects[idx];
              const over = mv.clientX >= r.left && mv.clientX <= r.right;
              cols[idx].classList.toggle('drop-hover', over && idx !== hit.di);
              if (over) overIdx = idx;
            }
            curDi = overIdx;
            const snapDxPx = colRects[curDi].left - colRects[hit.di].left;
            // 纯 GPU 合成位移动画，拖拽零回流
            el.style.transform = `translate3d(${snapDxPx}px, ${snapDyPx}px, 0) scale(1.02)`;
          }
        };

        const onUpPtr = async () => {
          removeEventListener('pointermove', onMovePtr);
          removeEventListener('pointerup', onUpPtr);
          cols.forEach(c => c.classList.remove('drop-hover'));
          el.classList.remove('dragging');
          el.style.transform = '';
          state.selectedKey = key;
          if (moved && (curDi !== hit.di || newS !== origS || newE !== origE)) {
            const toDay = days[curDi].date;
            const nsStr = fmtM(newS), neStr = hit.e.row[1] ? fmtM(newE) : '';
            flashSync('正在保存…');
            try {
              await onMove(hit.d.raw, hit.e.row, toDay, nsStr, neStr);
              state.selectedKey = `${toDay}|${nsStr}|${hit.e.rawTitle.split(/\s+/).filter(Boolean).join(' ')}`;
              flashSync(isRz ? `时长改成 ${nsStr}–${neStr} · 已同步` : `挪到 ${wd(days[curDi].dd)} ${nsStr} · 已同步`);
            } catch (err) {
              flashSync(err.message || '没挪成', true);
              renderData(false);
            }
          } else {
            // 纯点击：零 DOM 重建，直接滑开详情抽屉
            openDrawer('inspect');
          }
        };
        addEventListener('pointermove', onMovePtr);
        addEventListener('pointerup', onUpPtr);
      };
    });

    gridEl.querySelectorAll('.wks-col').forEach(col => {
      col.onpointerdown = ev => {
        if (ev.button !== 0 || ev.target.closest('.wks-ev')) return;
        const di = +col.dataset.col, rect = col.getBoundingClientRect();
        const yToMin = y => Math.max(H0 * 60, Math.min(H1 * 60, Math.round((H0 * 60 + ((y - rect.top) / rect.height) * SPAN) / 15) * 15));
        const s0 = yToMin(ev.clientY);
        let s1 = s0 + 45, dragged = false, ghost = null;
        const onMovePtr = mv => {
          if (!dragged && Math.abs(mv.clientY - ev.clientY) < 8) return;
          dragged = true;
          s1 = Math.max(s0 + 30, yToMin(mv.clientY));
          if (!ghost) { ghost = document.createElement('div'); ghost.className = 'wks-ghost'; col.append(ghost); }
          ghost.style.top = ((s0 - H0 * 60) / SPAN * 100) + '%';
          ghost.style.height = ((s1 - s0) / SPAN * 100) + '%';
          const d = s1 - s0;
          ghost.innerHTML = `${fmtM(s0)}–${fmtM(s1)}<span>${durText(d)}</span>`;
        };
        const onUpPtr = () => {
          removeEventListener('pointermove', onMovePtr);
          removeEventListener('pointerup', onUpPtr);
          if (ghost) ghost.remove();
          if (dragged) {
            Object.assign(state.draft, { dayIdx: di, picked: true, time: fmtM(s0), dur: s1 - s0 });
            openDrawer('create');
            setTimeout(() => drBody.querySelector('#wksNlpIn')?.focus(), 100);
          }
        };
        addEventListener('pointermove', onMovePtr);
        addEventListener('pointerup', onUpPtr);
      };
      col.ondblclick = ev => {
        if (ev.target.closest('.wks-ev')) return;
        const di = +col.dataset.col, rect = col.getBoundingClientRect();
        const snapped = Math.max(H0 * 60, Math.min(18 * 60, Math.round((H0 * 60 + ((ev.clientY - rect.top) / rect.height) * SPAN) / 15) * 15));
        Object.assign(state.draft, { dayIdx: di, picked: true, time: fmtM(snapped), dur: 60 });
        openDrawer('create');
        setTimeout(() => drBody.querySelector('#wksNlpIn')?.focus(), 100);
      };
    });
  }

  function renderMobile(en) {
    const { today, nowM } = nowInfo();
    mStripEl.style.display = state.mMode === 'day' ? '' : 'none';
    mStripEl.innerHTML = state.days.map((d, i) => {
      const wks = d.ev.filter(e => e.cat !== 'life' && e.cat !== 'meal');
      const segs = ['ai', 'class', 'sport', 'habit', 'perso'].map(id => ({ id, m: wks.filter(e => e.cat === id).reduce((s, e) => s + (e.e - e.s), 0) })).filter(x => x.m > 0);
      return `<button type="button" class="wks-msd ${i === state.selDay ? 'on' : ''} ${d.date === today ? 'today' : ''}" data-mdi="${i}">
        <span>${wd(d.dd)}</span><b>${d.dd.getDate()}</b>
        <span class="mbar">${segs.map(s => `<i class="wks-cat-${s.id}" style="flex:${s.m}"></i>`).join('')}</span>
      </button>`;
    }).join('');
    mStripEl.querySelectorAll('[data-mdi]').forEach(b => b.onclick = () => {
      state.selDay = state.draft.dayIdx = +b.dataset.mdi;
      renderMobile(state.energy);
    });

    const pct = m => (m - H0 * 60) / SPAN * 100;
    if (state.mMode === 'day') {
      const md = state.days[state.selDay] || state.days[0];
      const mDay = md.ev.filter(e => e.cat !== 'life' && e.s >= H0 * 60 && e.s < H1 * 60 && !(e.cat !== 'meal' && e.s >= 18 * 60 + 45));
      const mEve = md.ev.filter(e => e.cat !== 'life' && e.cat !== 'meal' && e.s >= 18 * 60 + 45);
      const mNx = md.ev.find(e => e.cat !== 'life' && !e.done && (md.date > today || (md.date === today && e.e > nowM)));
      const showNow = md.date === today && nowM >= H0 * 60 && nowM <= H1 * 60;
      let mGut = '', mLines = '';
      for (let h = 6; h <= 18; h += 2) {
        const top = pct(h * 60);
        mGut += `<span class="${h === 6 ? 'first' : ''}" style="top:${top}%">${String(h).padStart(2, '0')}:00</span>`;
        mLines += `<i class="wks-mhl" style="top:${top}%"></i>`;
      }
      if (showNow) mGut += `<span class="mnowt" style="top:${pct(nowM)}%">${fmtM(nowM)}</span>`;
      mCardEl.innerHTML = `
        <div class="wks-mch" title="点开看当天简报">
          <b>${md.date === today ? `今天 · ${dNum(md.dd)}` : `${dFull(md.dd)}`}</b>
          ${mNx ? `<span class="mnx">${mNx.a} · ${esc(mNx.t)}</span>` : ''}
        </div>
        <div class="wks-mtl">
          <div class="wks-mgut">${mGut}</div>
          <div class="wks-mlane">
            ${mLines}
            ${((ln) => mDay.map(e => {
              const dur = Math.max(15, Math.min(e.e, H1 * 60) - e.s), tall = dur >= 90;
              const { k, n } = ln.get(e), side = n > 1 ? `left:calc(100% * ${k} / ${n});right:auto;width:calc(100% / ${n} - 3px);` : '';
              const past = md.date < today || (md.date === today && e.e <= nowM);
              const topP = Math.min(pct(e.s), 94), hP = Math.min(dur / SPAN * 100, Math.max(4, 100 - topP));
              return `<div class="wks-mev wks-cat-${e.cat} ${tall ? 'tall' : ''} ${past ? 'past' : ''} ${e.done ? 'done' : ''}" data-mekey="${esc(e.key)}"
                style="${side}top:${topP.toFixed(2)}%;height:calc(${hP.toFixed(2)}% - 2px);min-height:19px">
                <div class="mtrow"><span class="wks-evic">${ICON[e.cat] || ICON.habit}</span><span class="mtt">${esc(e.t)}</span><span class="mts">${tall ? e.a + '–' + e.b : e.a}</span></div>
                ${tall && e.room ? `<span class="mts" style="padding-left:17px">${esc(e.room)}</span>` : ''}
              </div>`;
            }).join(''))(lanes(mDay, 34))}
            ${showNow ? `<div class="wks-now" style="top:${pct(nowM)}%"></div>` : ''}
          </div>
        </div>
        <div class="wks-msoir">
          <div class="wks-msoirh">${ICON.moon}今晚 · 19–22 点<span>${mEve.length} 件</span></div>
          <div class="wks-msoirrow">${mEve.length ? mEve.map(e => `<span class="wks-mschip wks-cat-${e.cat} ${e.done ? 'done' : ''}" data-mekey="${esc(e.key)}"><i></i>${esc(e.t)} <small>${e.a}</small></span>`).join('') : '<span style="font-size:10.5px;color:var(--ink3)">晚上没安排</span>'}</div>
        </div>`;
      mCardEl.querySelector('.wks-mch').onclick = () => openMBrief(state.selDay);
      mCardEl.querySelectorAll('[data-mekey]').forEach(el => el.onclick = () => openMDetail(el.dataset.mekey));
    } else if (state.mMode === 'energy') {
      mCardEl.innerHTML = `<div class="wks-mch"><b>用时 · 7 天</b><span class="mnx">168 h</span></div><div class="wks-mpad" data-scroll-ok>${renderEnergyHTML(en)}</div>`;
      bindEnergyEvents(mCardEl, true);
    } else {
      mCardEl.innerHTML = `
        <div class="wks-mch"><b>整周一览</b><span class="mnx">${hh(en.activeTotal)} h</span></div>
        <div class="wks-mpad" data-scroll-ok style="gap:6px">
          ${en.perDay.map((x, i) => {
            const segs = ['class', 'ai', 'sport', 'habit', 'perso'].map(id => ({ id, m: x.dm[id] })).filter(s => s.m > 0);
            const labels = x.d.ev.filter(e => e.cat !== 'life' && e.cat !== 'meal' && e.s < H1 * 60).slice(0, 2).map(e => e.t).join(' · ');
            const cnt = x.d.ev.filter(e => e.cat !== 'life').length;
            return `<div class="wks-mwrow ${x.d.date === today ? 'today' : ''}" data-jump="${i}">
              <div class="wks-mwd">${dNum(x.d.dd)}<small>${cnt} 段</small></div>
              <div class="wks-mwmid"><div class="wks-mwbar">${segs.map(s => `<i class="wks-cat-${s.id}" style="flex:${s.m}"></i>`).join('')}</div><div class="wks-mwt">${esc(labels || '这天没安排')}</div></div>
              <div class="wks-mwh">${hh(x.active)} h</div>
            </div>`;
          }).join('')}
        </div>`;
      mCardEl.querySelectorAll('[data-jump]').forEach(el => el.onclick = () => {
        state.selDay = +el.dataset.jump; state.mMode = 'day'; syncMSeg(); renderMobile(state.energy);
      });
    }
  }

  const goDay = date => { state.selDay = Math.max(0, state.days.findIndex(x => x.date === date)); };
  function openMBrief(dayIdx) {
    mSheet.innerHTML = renderBriefHTML(dayIdx, state.energy) + `
      <div class="wks-iacts"><button type="button" class="wks-bsec" id="wksMClose">关闭</button></div>`;
    mSheet.querySelector('#wksMClose').onclick = () => mMask.classList.remove('open');
    mMask.classList.add('open');
  }

  function openMDetail(key) {
    const hit = findByKey(key);
    if (!hit) return;
    const { d, di, e } = hit, dur = Math.max(15, e.e - e.s), days = state.days; // 弹窗开着时重读，「第几天」会变，存的时候按开着那会儿的
    const catObj = CATS.find(c => c.id === e.cat) || CATS[0];
    const isClass = e.origK === 'class';
    const act = actions();
    const go = act.links ? act.links(e.row) : [];
    const durOpts = [...new Set([20, 30, 45, 60, 90, 120, dur])].sort((a, b) => a - b);

    mSheet.innerHTML = `
      <div class="wks-ihead"><span class="wks-itag wks-cat-${e.cat}">${ICON[e.cat] || ICON.habit}${catObj.label}</span><span class="wks-itime">${dNum(d.dd)} · ${e.a}${e.row[1] ? '–' + e.b : ''}</span></div>
      <b style="font-size:16.5px">${esc(e.t)}</b>
      <div class="wks-idetail">${esc(e.detail)}</div>
      ${go.length ? `<div class="wks-golinks">${go.map(g => `<a class="wks-golink" href="${esc(g.href)}">${esc(g.text)}</a>`).join('')}</div>` : ''}
      ${isClass ? `<div class="wks-locknote">课表上的课，时间改不了。</div>` : `
      <div><div class="wks-egrid">
        <select class="wks-sel" id="wksMsDay">${state.days.map((x, i) => `<option value="${i}" ${i === di ? 'selected' : ''}>${dNum(x.dd)}</option>`).join('')}</select>
        <input class="wks-sel" id="wksMsTime" type="time" value="${e.a}" step="900">
        <select class="wks-sel" id="wksMsDur">${durOpts.map(m => `<option value="${m}" ${m === dur ? 'selected' : ''}>${durText(m)}</option>`).join('')}</select>
      </div><p class="wks-nlpsay" role="status"></p></div>`}
      <p class="wks-err" id="wksMsErr" role="alert"></p>
      <div class="wks-iacts">
        ${e.origK !== 'life' ? `<button type="button" class="${e.done ? 'wks-bsec done-on' : 'wks-bpri'}" id="wksMsDone">${ICON.check}${e.done ? '已完成' : '标记完成'}</button>` : ''}
        ${!isClass ? `<button type="button" class="${e.origK === 'life' ? 'wks-bpri' : 'wks-bsec'}" id="wksMsSave">保存</button>` : `<button type="button" class="wks-bsec" id="wksMsClose">关闭</button>`}
      </div>`;
    mSheet.querySelectorAll('.wks-golink').forEach(a => { if (a.getAttribute('href')?.startsWith('#')) a.onclick = () => mMask.classList.remove('open'); });
    const errEl = mSheet.querySelector('#wksMsErr');
    const doneBtn = mSheet.querySelector('#wksMsDone');
    if (doneBtn) doneBtn.onclick = async () => {
      doneBtn.disabled = true;
      try { await setDone(d.raw, e.row, !e.done, ''); mMask.classList.remove('open'); }
      catch (err) { errEl.textContent = err.message || '没存上'; doneBtn.disabled = false; }
    };
    const closeB = mSheet.querySelector('#wksMsClose');
    if (closeB) closeB.onclick = () => mMask.classList.remove('open');
    const saveB = mSheet.querySelector('#wksMsSave');
    const when = saveB && retime(mSheet, 'wksMs', hit, days);
    if (saveB) saveB.onclick = async () => {
      const { to, start, end, moved, err } = when();
      if (err) { errEl.textContent = err; return; }
      saveB.disabled = true;
      try {
        if (moved) await onMove(d.raw, e.row, to, start, end);
        goDay(to);
        mMask.classList.remove('open');
      } catch (err) { errEl.textContent = err.message || '没存上'; saveB.disabled = false; }
    };
    saveOnEdit(mSheet, doneBtn, saveB);
    mMask.classList.add('open');
  }

  function replayEntrance() {
    state.playIntro = true;
    sheetEl.classList.remove('wks-intro');
    void sheetEl.offsetWidth;
    sheetEl.classList.add('wks-intro');
    renderData(true);
  }

  function syncMSeg() {
    mSegEl.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.m === state.mMode));
  }

  drawer.querySelector('.wks-drclose').onclick = closeDrawer;
  backdrop.onclick = closeDrawer;
  drawer.querySelectorAll('.wks-drseg button').forEach(b => b.onclick = () => { state.drawerTab = b.dataset.dt; syncDrawer(); });
  mMask.onclick = e => { if (e.target === mMask) mMask.classList.remove('open'); };
  mSegEl.querySelectorAll('button').forEach(b => b.onclick = () => {
    state.mMode = b.dataset.m; syncMSeg(); renderMobile(state.energy);
  });
  mPlusBtn.onclick = () => {
    setDays(state.days);
    const { days, draft } = state, d = days[state.selDay] || days[0]; // 弹窗开着时重读，「第几天」会变，这里一直用开着那会儿的
    draft.dayIdx = state.selDay;
    mSheet.innerHTML = `
      <div class="wks-ihead"><b style="font-size:15.5px">安排 · ${dNum(d.dd)}</b></div>
      <input class="wks-txt" id="wksMaIn" placeholder="例：复习算法">
      <div class="wks-mprev"><div class="wks-nlpchips"></div><p class="wks-nlpsay" role="status"></p></div>
      <div class="wks-egrid">
        <select class="wks-sel" id="wksMaDay" aria-label="哪天">${days.map((x, i) => `<option value="${i}" ${i === state.selDay ? 'selected' : ''}>${dNum(x.dd)}</option>`).join('')}</select>
        <input class="wks-sel" id="wksMaTime" type="time" value="${draft.time}" step="900" aria-label="几点">
        <select class="wks-sel" id="wksMaDur" aria-label="多久">${[30, 45, 60, 90, 120].map(m => `<option value="${m}" ${m === draft.dur ? 'selected' : ''}>${durText(m)}</option>`).join('')}</select>
      </div>
      <p class="wks-err" id="wksMaErr" role="alert"></p>
      <div class="wks-iacts"><button type="button" class="wks-bpri" id="wksMaSave">加进计划</button></div>`;
    const btn = mSheet.querySelector('#wksMaSave');
    const inp = mSheet.querySelector('#wksMaIn');
    const errEl = mSheet.querySelector('#wksMaErr');
    // 哪天 / 几点 / 多久点选就行（12-01 审核 #19：用户说过不想打字）；标题里顺手写了「周四 15:30 1 小时」也会认出来填进框里
    const mDay = mSheet.querySelector('#wksMaDay'), mTime = mSheet.querySelector('#wksMaTime'), mDur = mSheet.querySelector('#wksMaDur');
    let p = parseQuick('', days, draft);
    const now = () => slot(mTime.value || p.time, +mDur.value), show = () => preview(mSheet, days[+mDay.value] || d, now(), p.cat);
    show();
    inp.oninput = () => {
      p = parseQuick(inp.value, days, draft);
      mDay.value = p.dayIdx; mTime.value = p.time;
      if (![...mDur.options].some(o => +o.value === p.dur)) mDur.append(new Option(durText(p.dur), p.dur));
      mDur.value = p.dur;
      errEl.textContent = p.err;
      show();
    };
    // 点选的值也记进草稿：再往标题里打字时，没写日期时间就沿用点过的
    mDay.onchange = () => { draft.dayIdx = +mDay.value; show(); };
    mTime.onchange = () => { draft.time = mTime.value; show(); };
    mDur.onchange = () => { draft.dur = +mDur.value; show(); };
    const goAdd = async () => {
      const { on } = p;
      p = parseQuick(inp.value, days, draft);
      const title = p.title || inp.value.trim();
      if (!title) { errEl.textContent = '先写个标题。'; inp.focus(); return; }
      const no = p.err || now().err;
      if (no) { errEl.textContent = no; inp.focus(); return; }
      if (p.on !== on) { inp.oninput(); errEl.textContent = TURNED; inp.focus(); return; } // 打字之后过了零点
      const { date } = days[+mDay.value] || d, { start, end } = now();
      btn.disabled = true;
      try {
        await onEdit({ op: 'add', day: date, start, end, title, kind: catToBackendKind(p.cat, null) });
        goDay(date);
        mMask.classList.remove('open');
      } catch (err) { errEl.textContent = err.message || '没存上'; btn.disabled = false; }
    };
    btn.onclick = goAdd;
    inp.onkeydown = e => { if (e.key === 'Enter') goAdd(); };
    mMask.classList.add('open');
    setTimeout(() => inp.focus(), 100);
  };

  let t0 = null;
  mCardEl.addEventListener('touchstart', e => { t0 = e.touches.length === 1 ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null; }, { passive: true });
  mCardEl.addEventListener('touchend', e => {
    if (!t0 || state.mMode !== 'day') return;
    const t = e.changedTouches[0], dx = t.clientX - t0.x, dy = t.clientY - t0.y;
    t0 = null;
    if (Math.abs(dx) > 56 && Math.abs(dx) > 2 * Math.abs(dy)) {
      const ni = state.selDay + (dx < 0 ? 1 : -1);
      if (ni >= 0 && ni < state.days.length) { state.selDay = ni; renderMobile(state.energy); }
    }
  }, { passive: true });

  const onKey = e => {
    if (e.key === 'Escape') {
      if (state.drawerOpen) closeDrawer();
      if (mMask.classList.contains('open')) mMask.classList.remove('open');
    }
    if (e.key.toLowerCase() === 'r' && !e.ctrlKey && !e.metaKey && !e.altKey && !['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement?.tagName)) {
      replayEntrance();
    }
  };
  addEventListener('keydown', onKey);

  onLeave(() => {
    clearTimeout(syncTimer);
    removeEventListener('keydown', onKey);
    document.body.classList.remove('wks-drawer-open');
    backdrop.remove(); drawer.remove(); mMask.remove();
  });

  renderData(state.playIntro);
  every(() => (week.days[0]?.date === ymd(new Date()) ? renderData(false) : refresh()), 60000); // 过了零点就重读，没读到下一分钟再读
  live(['schedule', 'log'], refresh);
}
