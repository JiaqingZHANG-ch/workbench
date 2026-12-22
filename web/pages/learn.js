import { el, getJson, postJson, openModal, closeModal, failNote, fmtNum } from '../ui.js';
import { live, retryLater } from '../app.js';
import { mountSphere, spiral } from '../knowsphere.js';
import { openBtn } from '../practice-card.js';

// 学习页 #/learn（11-30 照定稿 docs/mockups/2026-11-30-claude/learn.html 落代码）：
// 四块：路线卡（双环 + W1–W8 航线）、下一步卡（浅紫底 + 三步 + 知识球 + 今天清单）、这周卡（四类同心环 + 百分比图例）、编码能力卡（双环 + 要回头看）。
// 中文为主、关键词标法语，整页 data-no-i18n 不走翻译层；电脑和手机（含 375×667）一屏不滚。
const NS = 'http://www.w3.org/2000/svg';
const KIND = {
  code: { zh: '编码', fr: 'Code', c: 'var(--k-code)', hex: '#0891B2' },
  ai: { zh: '原理', fr: 'Théorie', c: 'var(--k-ai)', hex: '#7C3AED' },
  wf: { zh: '项目', fr: 'Projet', c: 'var(--k-wf)', hex: '#4D7C0F' },
  iv: { zh: '面试', fr: 'Entretien', c: 'var(--k-iv)', hex: '#B45309' },
};
const KIND_KEYS = ['code', 'ai', 'wf', 'iv'];
const STEPS = { code: ['看视频', '先猜后看', '做实验'], ai: ['看视频', '读讲解', '过关题'] };
const SUBS = {
  code: d => [
    d ? (d.video ? d.video.title || '视频片段' : '没有视频就跳过') : '讲给十五岁的你',
    '电脑一步步怎么跑',
    d ? (d.exps?.length ? `${d.exps.length} 个实验` : '在练习场里跑通') : '在练习场里跑通',
  ],
  ai: d => [
    d ? (d.video ? d.video.title || '视频片段' : '没有视频就跳过') : '核心直觉片段',
    '讲给十岁的你 + 流程图',
    d ? `${d.quiz?.length || 0} 道点选题` : '过关点选题',
  ],
};

const hrs = m => fmtNum(m / 60);
const ymd = s => { const [y, m, d] = s.split('-'); return new Date(Number(y), Number(m) - 1, Number(d)); };
const pctInt = (a, b) => (b ? Math.round((a / b) * 100) : 0);
const core = r => [r.core_done ?? r.done, r.core_total ?? r.total]; // 总进度不算选学周，和主页同一个数；旧服务没有这两个字段
const kw = (zh, fr, tag = 'span') => {
  const e = el(tag, zh);
  if (fr) e.append(el('i', fr, { className: 'fr', lang: 'fr' }));
  return e;
};
const shut = () => {
  const x = el('button', '×', { type: 'button', className: 'x', ariaLabel: '关闭' });
  x.onclick = closeModal;
  return x;
};

// 平涂同心圆环（照定稿 & 首页「Cette semaine」）：一圈一件事，外圈在前，圆头，暖灰轨道 #EEEAE4
function concentric({ rings, size = 116, w = 11, gap = 3, big = '', sub = '' }) {
  const box = el('div', null, { className: 'ln-ring' });
  box.style.width = size + 'px';
  box.style.height = size + 'px';
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', `0 0 ${size} ${size}`);
  s.setAttribute('width', String(size));
  s.setAttribute('height', String(size));
  s.setAttribute('fill', 'none');
  s.setAttribute('stroke-width', String(w));
  s.setAttribute('stroke-linecap', 'round');
  s.setAttribute('aria-hidden', 'true');
  const cx = size / 2;
  rings.forEach((g, i) => {
    const rr = cx - w / 2 - i * (w + gap);
    const C = 2 * Math.PI * rr;
    const p = Math.min(Math.max(g.pct || 0, 0), 100) / 100;
    const bg = document.createElementNS(NS, 'circle');
    bg.setAttribute('cx', String(cx));
    bg.setAttribute('cy', String(cx));
    bg.setAttribute('r', rr.toFixed(2));
    bg.setAttribute('stroke', 'var(--track)');
    s.append(bg);
    if (p > 0) {
      const fg = document.createElementNS(NS, 'circle');
      fg.setAttribute('cx', String(cx));
      fg.setAttribute('cy', String(cx));
      fg.setAttribute('r', rr.toFixed(2));
      fg.setAttribute('stroke', g.color);
      fg.setAttribute('stroke-dasharray', `${Math.max(C * p, 0.01).toFixed(2)} ${C.toFixed(2)}`);
      if (g.label) {
        const tt = document.createElementNS(NS, 'title');
        tt.textContent = `${g.label} ${Math.round(g.pct || 0)}%`;
        fg.append(tt);
      }
      s.append(fg);
    }
  });
  const inner = el('div', null, { className: 'in' });
  if (big !== '') inner.append(el('b', String(big)));
  if (sub !== '') inner.append(el('span', String(sub)));
  box.append(s, inner);
  return box;
}

export async function render(root, alive) {
  let r, dueData = { due_total: 0, cards: [] };
  try {
    [r, dueData] = await Promise.all([
      getJson('/api/route'),
      getJson('/api/learn/due?limit=6').catch(() => ({ due_total: 0, cards: [] })),
    ]);
  } catch { if (alive()) { root.append(failNote('学习路线')); retryLater(); } return; }
  if (!alive()) return;
  // 法语页挂在「学习」下面却没有入口（12-01 审核）：标题行右边放一个，换页时标题整行重画就跟着没了
  const frA = el('a', null, { href: '#/french', className: 'ln-fr' });
  frA.append(el('span', '法语'), ' →');
  document.getElementById('ptitle')?.append(frA);

  const page = el('div', null, { className: 'ln fit' });
  page.dataset.noI18n = '';
  root.append(page);

  // 下一步那一课的视频/题数/实验数缓存
  const info = {};
  const lessonInfo = async n => {
    try {
      const res = await fetch((n.kind === 'code' ? '/api/code/' : '/api/lesson/') + encodeURIComponent(n.id));
      if (res.ok) info[n.id] = await res.json();
    } catch { /* 留默认副标题 */ }
    return info[n.id] || null;
  };

  let openWeekNo = null;
  const reload = async () => {
    try {
      [r, dueData] = await Promise.all([
        getJson('/api/route'),
        getJson('/api/learn/due?limit=6').catch(() => dueData),
      ]);
    } catch { return; }
    if (!alive()) return;
    draw();
    if (openWeekNo != null && document.getElementById('scrim')?.classList.contains('on')) {
      const wk = r.weeks?.find(x => x.n === openWeekNo);
      if (wk) weekModal(wk);
    }
  };

  // 每日 10 分钟跨章间隔回测弹窗（Rohrer 跨章混考：答完才揭晓出处，按 D+1/3/7/14 排期）
  async function openDueModal() {
    openWeekNo = null;
    try { dueData = await getJson('/api/learn/due?limit=6'); } catch { /* 沿用现有 */ }
    if (!alive()) return;
    const wrap = el('div', null, { className: 'ln-dr ln-sr' });
    wrap.dataset.noI18n = '';
    const cards = (dueData.cards || []).slice();
    let idx = 0, doneCnt = 0;
    const stage = el('div', null, { className: 'ln-sr-stage' });
    const head = el('div', null, { className: 'ln-dr-top' });
    const sub = el('p', '', { className: 'ln-dr-goal' });
    head.append(el('h3', '🔁 今日跨章间隔回测'), sub);
    wrap.append(shut(), head, stage);

    function showCard() {
      if (idx >= cards.length) {
        sub.textContent = cards.length ? `本轮已完成 ${doneCnt} / ${cards.length} 题，答对的已拉长间隔，答错的明天继续。` : '今天没有到期的错题或待重写实验，继续推进新任务！';
        const again = el('button', '回到学习页', { type: 'button', className: 'ln-btn go' });
        again.onclick = () => { closeModal(); reload(); };
        stage.replaceChildren(el('p', cards.length ? '🎉 10 分钟间隔扫雷完成！' : '✓ 当前到期回测已清空', { className: 'ln-sr-done' }), again);
        return;
      }
      const c = cards[idx];
      sub.textContent = `第 ${idx + 1} / ${cards.length} 题（共 ${dueData.due_total} 题到期） · 故意隐藏出处，先自己判断再揭晓`;
      const body = el('div', null, { className: 'ln-sr-card' });
      const kindTag = el('span', c.mode === 'lab' ? '实验闭卷回忆' : c.mode === 'mcq' ? '跨章混考题' : '错题闭卷提取', { className: 'ln-sr-tag' });
      const qParts = String(c.q || '').split(/```\w*\n?/).map((part, k) =>
        k % 2 ? el('pre', part.replace(/\n$/, ''), { className: 'ln-sr-code' }) : el('p', part.trim(), { className: 'ln-sr-q' })
      ).filter(n => n.textContent);
      const fb = el('div', null, { className: 'ln-sr-fb' });
      body.append(kindTag, ...qParts);

      const finishCard = async ok => {
        doneCnt++;
        let msg = ok ? '已记为掌握' : '已排入明天重测';
        try {
          const g = await postJson('/api/learn/due/grade', { id: c.id, ok });
          if (g && g.ok) msg = ok ? `稳过 ✓ · 下次回测：${g.days} 天后（${g.next_due}）` : `已重置 · 明天（${g.next_due}）再测一次`;
        } catch { /* ignore */ }
        const src = el('div', null, { className: 'ln-sr-src' });
        src.append(el('span', `出处揭晓：${c.source_title}`), el('a', '回原课 →', { href: c.href, onclick: closeModal }));
        const nextBtn = el('button', idx + 1 < cards.length ? '下一题 →' : '完成本轮', { type: 'button', className: 'ln-btn go' });
        nextBtn.onclick = () => { idx++; showCard(); };
        fb.append(el('p', msg, { className: 'ln-sr-res ' + (ok ? 'ok' : 'bad') }), src, nextBtn);
        nextBtn.focus();
      };

      if (c.mode === 'mcq' && Array.isArray(c.choices)) {
        const opts = el('div', null, { className: 'ln-sr-opts' });
        c.choices.forEach((txt, k) => {
          const b = el('button', txt, { type: 'button', className: 'ln-sr-opt' });
          b.onclick = () => {
            opts.querySelectorAll('button').forEach(x => { x.disabled = true; });
            const ok = k === c.correct_idx;
            b.classList.add(ok ? 'ok' : 'bad');
            if (!ok && opts.children[c.correct_idx]) opts.children[c.correct_idx].classList.add('ok');
            if (c.explain) fb.append(el('p', (ok ? '答对了。' : '又踩坑了。') + c.explain, { className: 'ln-sr-exp' }));
            finishCard(ok);
          };
          opts.append(b);
        });
        body.append(opts, fb);
      } else {
        const revealBtn = el('button', '先在脑中想 10 秒 → 揭晓答案', { type: 'button', className: 'ln-btn ghost' });
        revealBtn.onclick = () => {
          revealBtn.remove();
          const ansBox = el('div', null, { className: 'ln-sr-ans' });
          if (c.wrong_before) ansBox.append(el('small', `你上次错选了：「${c.wrong_before}」`));
          ansBox.append(el('b', `正确答案：${c.answer}`));
          if (c.explain) ansBox.append(el('p', c.explain));
          if (c.mode === 'lab') {  // 实验题：答案就是「去重写」，得真给出去的路和文件
            const res = el('div', null, { className: 'px-res', role: 'status' });
            const go = el('div', null, { className: 'ln-sr-lab' });
            go.append(el('a', '去空白重写 →', { href: c.href, className: 'ln-btn ghost', onclick: closeModal }), ...(c.files || []).map(f => openBtn(c.lab, f, res)));
            ansBox.append(go, el('small', '文件里还是你上次照答案写的版本：到实验页先点「恢复原样」，再不看答案写一遍，检查跑绿就算过。', { className: 'ln-sr-hint' }), res);
          }
          const acts = el('div', null, { className: 'ln-sr-gacts' });
          const bOk = el('button', '稳过 ✓（拉长间隔）', { type: 'button', className: 'ln-btn go' });
          const bNo = el('button', '卡壳 / 忘了（明天重测）', { type: 'button', className: 'ln-btn ghost' });
          bOk.onclick = () => { acts.remove(); finishCard(true); };
          bNo.onclick = () => { acts.remove(); finishCard(false); };
          acts.append(bOk, bNo);
          fb.append(ansBox, acts);
        };
        body.append(revealBtn, fb);
      }
      stage.replaceChildren(body);
    }

    showCard();
    openModal([wrap], true);
  }
  live(['map'], reload);

  // 打勾失败提示：浮在底上，抽屉开着也看得见
  const err = el('p', null, { className: 'ln-err', role: 'status' });
  let errT = 0, busy = false;
  const oops = () => { err.textContent = '没打上勾，稍后再试'; clearTimeout(errT); errT = setTimeout(() => { err.textContent = ''; }, 5000); };

  const check = async s => {
    if (busy) return;
    busy = true;
    try {
      const res = await postJson('/api/route/check/' + encodeURIComponent(s.id), {});
      if (!res.ok) throw new Error('check failed');
    } catch {
      busy = false;
      oops();
      return;
    }
    err.textContent = '';
    await reload();
    busy = false;
  };

  const tick = s => {
    const manual = s.kind === 'wf' || s.kind === 'iv';
    if (!manual) return el('span', s.done ? '✓' : '', { className: 'ln-ck' + (s.done ? ' on' : '') });
    const b = el('button', s.done ? '✓' : '', {
      type: 'button',
      className: 'ln-ck btn' + (s.done ? ' on' : ''),
      ariaLabel: s.title,
      ariaPressed: String(!!s.done),
    });
    b.onclick = e => { e.preventDefault(); e.stopPropagation(); check(s); };
    return b;
  };

  // 抽屉里的单行步骤
  const drawerRow = s => {
    const go = s.href && s.ready;
    const a = el(go ? 'a' : 'div', null, {
      className: 'ln-r' + (s.done ? ' done' : '') + (r.next && s.id === r.next.id ? ' now' : ''),
    });
    if (go) a.href = s.href;
    a.style.setProperty('--c', KIND[s.kind]?.c || 'var(--ln-p)');
    a.append(el('span', null, { className: 'dot' }), el('span', s.title, { className: 't', title: s.note || s.title }));
    if (s.tag) a.append(el('span', s.tag, { className: 'tag' }));
    if (!s.ready) a.append(el('span', '还没写好', { className: 'tag off' }));
    a.append(el('span', `${s.min} 分`, { className: 'm' }), tick(s));
    return a;
  };

  function weekModal(w) {
    if (!w) return;
    openWeekNo = w.n;
    const wrap = el('div', null, { className: 'ln-dr' });
    wrap.dataset.noI18n = '';
    const list = el('div', null, { className: 'ln-mlist' });
    list.append(...w.steps.map(drawerRow));
    const headRow = el('div', null, { className: 'ln-dr-top' });
    headRow.append(el('h3', `第 ${w.n} 周 · ${w.title}`));
    const catBtn = el('button', '全部课', { type: 'button', className: 'ln-dr-cat' });
    catBtn.onclick = catalog;
    const sub = el('div', null, { className: 'ln-dr-meta' });
    sub.append(el('span', `已走 ${w.done} / ${w.total} 步 · ${hrs(w.min_done)} / ${hrs(w.min_plan)} 小时`), catBtn);
    wrap.append(shut(), headRow, el('p', w.goal, { className: 'ln-dr-goal' }), sub, list);
    openModal([wrap], true);
  }

  async function catalog() {
    openWeekNo = null;
    let cat;
    try { cat = await getJson('/api/lessons/catalog'); } catch {
      if (alive()) {
        const w = el('div', null, { className: 'ln-dr' });
        w.dataset.noI18n = '';
        w.append(shut(), el('h3', '全部课'), failNote('课程目录'));
        openModal([w], true);
      }
      return;
    }
    if (!alive()) return;
    const wrap = el('div', null, { className: 'ln-dr' });
    wrap.dataset.noI18n = '';
    const box = el('div', null, { className: 'ln-cat' });
    for (const g of cat) {
      box.append(el('h4', g.name));
      const ul = el('div', null, { className: 'ln-cat-g' });
      for (const l of g.lessons) {
        const a = el('a', null, { href: '#/lesson?id=' + encodeURIComponent(l.id), className: l.done ? 'done' : '' });
        a.append(el('span', l.title), el('small', l.done ? '✓' : l.id));
        ul.append(a);
      }
      box.append(ul);
    }
    wrap.append(shut(), el('h3', '全部课'), el('p', `不在 ${r.weeks.length} 周路线里的课也从这里进`, { className: 'ln-dr-goal' }), box);
    openModal([wrap], true);
  }

  // ① 路线卡：同心双环（全程 + 这周）+ W1–W8 航线
  function routeCard(cur) {
    const box = el('section', null, { className: 'solid ln-route' });
    const weeks = r.weeks || [];
    const totalPct = pctInt(...core(r));
    const curPct = cur ? pctInt(cur.done, cur.total) : totalPct;

    const sum = el('div', null, { className: 'ln-sum' });
    sum.append(concentric({
      size: 116, w: 11, gap: 3,
      rings: [
        { pct: totalPct, color: 'var(--ln-pd)', label: '路线' },
        { pct: curPct, color: 'var(--ln-pl)', label: '这周' },
      ],
      big: `${totalPct}%`,
      sub: 'parcours',
    }));

    const sx = el('div', null, { className: 'ln-sx' });
    const title = kw(`${weeks.length || 8} 周路线`, 'parcours', 'div');
    title.className = 'ln-l';
    const kl = el('div', null, { className: 'ln-kl' });
    const s1 = el('span'), d1 = el('i'); d1.style.background = 'var(--ln-pd)'; s1.append(d1, `路线 ${core(r).join('/')} 步`);
    const s2 = el('span'), d2 = el('i'); d2.style.background = 'var(--ln-pl)'; s2.append(d2, `这周 ${curPct}%`);
    kl.append(s1, s2);
    const wipA = el('a', '🎯 主攻课', { href: '#/review', className: 'ln-wip-pill', title: '双线 WIP ≤ 2 聚焦：点这里直达当前主攻课' });
    const paintWip = name => { if (name) { wipA.textContent = `🎯 主攻：${name}`; wipA.href = '#/review?c=' + encodeURIComponent(name); } };
    const pinned = localStorage.getItem('wb-wip-course');
    // 没选过就当权重最高的那门，和课程页一致；读不到就只留通往课程页的链接
    if (pinned) paintWip(pinned); else getJson('/api/review/weights').then(ws => paintWip([...ws].sort((a, b) => b.weight - a.weight)[0]?.name)).catch(() => {});

    const meta = el('div', null, { className: 'ln-m' });
    if (weeks.length) {
      const last = weeks[weeks.length - 1];
      const end = ymd(last.start);
      end.setDate(end.getDate() + 6);
      const now = new Date();
      const today0 = new Date(now.getFullYear(), now.getMonth(), now.getDate());
      const left = Math.max(0, Math.round((end - today0) / 864e5));
      meta.append('还剩 ', el('em', `${left} 天`), el('br'), el('span', ' · ', { className: 'sep' }), `${end.getMonth() + 1}月${end.getDate()}日 收官`);
    }
    sx.append(title, kl, meta, wipA);
    sum.append(sx);

    const track = el('div', null, { className: 'ln-track' });
    const line = el('div', null, { className: 'ln-line' });
    const nW = Math.max(1, weeks.length);
    line.style.setProperty('--nw', String(nW));
    const rail2 = el('span', null, { className: 'ln-rail2' });
    const fill = el('span', null, { className: 'ln-fill' });
    let fillPct = 0;
    if (nW > 1) {
      const curIdx = cur ? Math.max(0, weeks.findIndex(x => x.n === cur.n)) : nW - 1;
      const frac = cur && cur.total ? cur.done / cur.total : 1;
      fillPct = Math.min(1, (curIdx + frac) / (nW - 1)) * 100 * ((nW - 1) / nW);
    }
    fill.style.width = fillPct.toFixed(2) + '%';
    line.append(rail2, fill);

    for (const w of weeks) {
      const isNow = cur && w.n === cur.n;
      const isPast = cur ? w.n < cur.n : true;
      const full = w.total > 0 && w.done >= w.total;
      const doneAll = isPast && full;
      const st = el('button', null, {
        type: 'button',
        className: 'ln-st' + (isNow ? ' now' : isPast || full ? ' done' : ''),
      });
      st.append(
        el('span', doneAll ? '✓' : `W${w.n}`, { className: 'nd' }),
        el('span', w.title, { className: 't', title: w.title }),
        el('span', `${w.done}/${w.total}`, { className: 'c' }),
        el('span', ` 步，第 ${w.n} 周${doneAll ? '已完成' : ''}${isNow ? '（当前周）' : ''}`, { className: 'sr' }),
        el('span', `：${w.title}`, { className: 'sr ln-sr-m' }),
        el('span', '，查看全部步骤', { className: 'sr' }),
      );
      st.onclick = () => weekModal(w);
      line.append(st);
    }
    track.append(line);
    box.append(sum, track);
    return box;
  }

  // 知识球（11-30 用户挑的「线团球」）：整条路线 160 步按顺序绕成一根线，学过的亮；左边是总进度和四类点亮了几个
  let sphere = null, litBefore = null, pctBefore = 0;
  function sphereBox() {
    const steps = (r.weeks || []).flatMap(w => w.steps.map(s => ({ ...s, week: w.n })));
    const box = el('div', null, { className: 'ks' });
    if (!steps.length) return box;
    const pct = pctInt(...core(r));
    const num = el('b', String(pct));
    const big = el('div', null, { className: 'ks-pct' });
    big.append(num, el('small', '%'));
    const lg = el('ul', null, { className: 'ks-lg' });
    for (const k of KIND_KEYS) {
      const xs = steps.filter(s => s.kind === k);
      if (!xs.length) continue;
      const li = el('li'), d = el('i');
      d.style.background = KIND[k].c;
      li.append(d, KIND[k].zh, el('em', `${xs.filter(s => s.done).length}/${xs.length}`));
      lg.append(li);
    }
    const info = el('div', null, { className: 'ks-info' });
    info.append(big, el('span', `必学已点亮 ${core(r).join(' / ')} 步`, { className: 'ks-sub' }), lg);

    const stage = el('div', null, { className: 'ks-stage', role: 'img', ariaLabel: `知识球：全部 ${r.total} 步（必学加选学），已点亮 ${r.done} 步。拖动可以转，点一个点看是哪一课` });
    const tip = el('div', null, { className: 'ks-tip' });
    tip.hidden = true;
    stage.append(tip);
    box.append(info, stage);

    // 第一次画时学过的全部点火；之后（打勾、自动刷新）只点火新学的
    const fresh = s => s.done && (!litBefore || !litBefore.has(s.id));
    const { pts, edges } = spiral(steps.length);
    const nodes = steps.map((s, i) => ({
      p: pts[i], done: !!s.done, fresh: fresh(s), cur: !!r.next && s.id === r.next.id, group: s.week,
      // 球面小字：每周第一步标 Wn，当前课标短名（截短防撞到左侧百分比）
      label: r.next && s.id === r.next.id ? s.title.split(/[：，]/)[0].slice(0, 10) : i === 0 || steps[i - 1].week !== s.week ? `W${s.week}` : '',
      color: (KIND[s.kind] || KIND.ai).hex, title: s.title,
      sub: `${(KIND[s.kind] || KIND.ai).zh} · 第 ${s.week} 周 · ${s.done ? '学过了' : '还没学'}`,
      href: s.href && s.ready ? s.href : '',
    }));
    litBefore = new Set(steps.filter(s => s.done).map(s => s.id));
    let tipFor = null;
    box.append(miniBox());
    sphere = mountSphere(stage, {
      nodes, edges,
      onTip(n, p) {
        if (!n) { tip.hidden = true; tipFor = null; return; }
        if (tipFor !== n) { // 换了点才重建内容，跟着走时只挪位置
          tipFor = n;
          tip.replaceChildren(el('b', n.title), el('span', n.sub));
          if (n.href) tip.append(el('a', '去学 →', { href: n.href }));
          tip.hidden = false;
        }
        tip.style.left = Math.min(Math.max(p[0], 100), stage.clientWidth - 100) + 'px';
        tip.style.top = p[1] + 'px';
        tip.classList.toggle('below', p[1] < 80);
      },
    });
    // 百分比跟着点火从上次的数涨上去（减少动效时直接是终值）
    const from = pctBefore;
    pctBefore = pct;
    if (from !== pct && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const t0 = performance.now();
      const step = now => {
        if (!num.isConnected && now - t0 > 100) return;
        const q = Math.min(1, (now - t0) / 1600);
        num.textContent = String(Math.round(from + (pct - from) * (1 - Math.pow(1 - q, 3))));
        if (q < 1) requestAnimationFrame(step);
      };
      num.textContent = String(from);
      requestAnimationFrame(step);
    }
    return box;
  }

  // 手机上不放会转的球（11-30 用户：手机简化但要好看，在点阵和静态缩略球里挑了点阵）
  function miniBox() {
    const box = el('div', null, { className: 'ks-mini' });
    // 点阵（像贡献图）：每周一块，块里按顺序竖着排、7 个一列；学过的是它那类的颜色，当前课是白心圈带波纹
    const weeks = r.weeks || [], ROWS = 7, C = 10, GAP = 6;
    let x0 = 0, g = '';
    for (const w of weeks) {
      w.steps.forEach((s, k) => {
        const x = x0 + Math.floor(k / ROWS) * C + C / 2, y = (k % ROWS) * C + C / 2, kc = (KIND[s.kind] || KIND.ai).hex;
        if (r.next && s.id === r.next.id) g += `<circle cx="${x}" cy="${y}" r="4" class="cur" style="--c:${kc}"/><circle cx="${x}" cy="${y}" r="3.1" fill="#fff" stroke="${kc}" stroke-width="1.8"/>`;
        else g += `<rect x="${x - 3.6}" y="${y - 3.6}" width="7.2" height="7.2" rx="2" fill="${s.done ? kc : '#E4DED5'}"/>`;
      });
      x0 += Math.ceil(w.steps.length / ROWS) * C + GAP;
    }
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', `0 0 ${x0 - GAP} ${ROWS * C}`);
    svg.setAttribute('preserveAspectRatio', 'xMinYMid meet');
    svg.setAttribute('aria-hidden', 'true');
    svg.innerHTML = g;
    box.append(svg);
    return box;
  }

  // ② 下一步卡：浅紫底 + 标题 + 3 胶囊 + 3 步 + 知识球 + 今天清单 + 行动钮
  function todayCard(cur) {
    const box = el('section', null, { className: 'solid ln-today' });
    const kEl = kw('下一步', 'prochaine étape', 'div');
    kEl.className = 'ln-k';
    box.append(kEl);

    const n = r.next;
    if (r.stuck) {
      box.append(el('h2', '剩下的课还没写好'), el('p', '还没写好的：' + (r.missing || []).join('、'), { className: 'ln-notew' }));
      const acts = el('div', null, { className: 'ln-acts' });
      const catBtn = el('button', '全部课', { type: 'button', className: 'ln-btn ghost' });
      catBtn.onclick = catalog;
      acts.append(catBtn);
      box.append(acts);
      return box;
    }
    if (!n) {
      box.append(el('h2', `${r.weeks.length} 周路线全部走完了`), el('p', '每一周的课、项目和面试步都完成了。', { className: 'ln-notew' }));
      const acts = el('div', null, { className: 'ln-acts' });
      const catBtn = el('button', '全部课', { type: 'button', className: 'ln-btn ghost' });
      catBtn.onclick = catalog;
      acts.append(catBtn);
      box.append(acts);
      return box;
    }

    const kind = KIND[n.kind] || KIND.ai;
    box.append(el('h2', n.title));

    const meta = el('div', null, { className: 'ln-meta' });
    const c1 = el('span', null, { className: 'ln-chip' });
    const dot = el('i'); dot.style.background = kind.c;
    c1.append(dot, `${kind.zh} · ${n.id}`);
    if (n.tag) c1.append(` · ${n.tag}`);
    const c2 = el('span', (n.clip ? `${n.clip} · ` : '') + `约 ${n.min} 分钟`, { className: 'ln-chip' });
    meta.append(c1, c2);
    if (cur) meta.append(el('span', `第 ${cur.n} 周 · ${cur.title}`, { className: 'ln-chip' }));
    box.append(meta);

    const mid = el('div', null, { className: 'ln-mid' });
    if (STEPS[n.kind]) {
      const s3 = el('div', null, { className: 'ln-steps3' });
      const subs = SUBS[n.kind](info[n.id] || null).map(t => el('small', t));
      STEPS[n.kind].forEach((label, i) => {
        const sp = el('span');
        sp.append(el('b', String(i + 1)), label, subs[i]);
        s3.append(sp);
      });
      mid.append(s3);
      if (!info[n.id]) {
        lessonInfo(n).then(d => {
          if (!d || !alive()) return;
          SUBS[n.kind](d).forEach((t, i) => {
            if (subs[i].isConnected) { subs[i].textContent = t; subs[i].title = t; }
          });
        });
      }
    } else {
      // 项目步 / 视频步 / 面试步：展示 3 步实操闭环，不再重复大标题造成冗余和挤压
      const flow = n.video_url
        ? [['看核心片段', '点下方直达精确时间点'], ['合上复述三句', '用自己的话讲清底层机制'], ['回工作台打勾', '进入架构课或项目实战']]
        : n.kind === 'iv'
          ? [['先开口自答', '不看稿用法语/中文讲一遍'], ['对照核心要点', '查漏补缺，抓住边界取舍'], ['讲顺了打勾', '转去法语页继续练口语']]
          : [['点开项目任务', '读清业务场景与防翻车目标'], ['改代码并检查', '离线假模型验证，卡住问 AI 老师'], ['绿灯自动打勾', '顺手用 1 句话总结产品价值']];
      const s3 = el('div', null, { className: 'ln-steps3' });
      flow.forEach(([label, subTxt], i) => {
        const sp = el('span');
        sp.append(el('b', String(i + 1)), label, el('small', subTxt));
        s3.append(sp);
      });
      mid.append(s3);
    }
    mid.append(sphereBox());
    box.append(mid);

    const q = r.today || [];
    if (q.length) {
      const qBox = el('div', null, { className: 'ln-q' });
      const qHd = el('div', null, { className: 'ln-hd' });
      qHd.append(el('b', '今天'), el('i', "aujourd'hui", { className: 'fr', lang: 'fr' }),
        el('span', `${q.length} 步 · ${hrs(q.reduce((a, s) => a + s.min, 0))} 小时`, { className: 'sub' }));
      qBox.append(qHd);

      q.forEach((s, i) => {
        const sk = KIND[s.kind] || KIND.ai;
        const manual = s.kind === 'wf' || s.kind === 'iv';
        const go = s.href && s.ready;
        const row = el(go ? 'a' : 'div', null, { className: 'ln-row' + (i === 0 ? ' first' : '') });
        if (go) row.href = s.href;
        let bx;
        if (manual) {
          bx = el('button', s.done ? '✓' : '', {
            type: 'button',
            className: 'bx btn' + (s.done ? ' on' : ''),
            ariaLabel: s.title,
            ariaPressed: String(!!s.done),
          });
          bx.onclick = e => { e.preventDefault(); e.stopPropagation(); check(s); };
        } else {
          bx = el('span', s.done ? '✓' : '', { className: 'bx' + (s.done ? ' on' : '') });
        }
        const kd = el('span', null, { className: 'ln-kd' });
        const kdDot = el('i'); kdDot.style.background = sk.c;
        kd.append(kdDot, sk.zh);
        row.append(bx, el('span', s.title, { className: 'tt', title: s.title }), kd, el('span', `${s.min} 分`, { className: 'mn' }));
        qBox.append(row);
      });
      box.append(qBox);
    }

    const acts = el('div', null, { className: 'ln-acts' });
    if (n.href) {
      acts.append(el('a', '开始学习 →', { href: n.href, className: 'ln-btn go' }));
    } else if (n.video_url) {
      acts.append(el('a', '去看片段 ↗', { href: n.video_url, target: '_blank', rel: 'noopener', className: 'ln-btn go' }));
      const b = el('button', '看完打勾 ✓', { type: 'button', className: 'ln-btn ghost' });
      b.onclick = () => check(n);
      acts.append(b);
    } else {
      const b = el('button', '做完了 ✓', { type: 'button', className: 'ln-btn go' });
      b.onclick = () => check(n);
      acts.append(b);
    }
    if (cur) {
      const allW = el('button', `本周全部 ${cur.total} 步`, { type: 'button', className: 'ln-btn ghost wk' });
      allW.onclick = () => weekModal(cur);
      acts.append(allW);
    }
    const dueToday = Math.min(dueData.due_total || 0, 6);
    const dueBtn = el('button', dueToday ? `🔁 今日回测 · ${dueToday} 题` : '🔁 回测清空 ✓', {
      type: 'button',
      className: 'ln-btn due' + (dueToday ? ' has' : ''),
      title: dueData.due_total > 6
        ? `每日 10 分钟只需做 6 题（待清总库 ${dueData.due_total} 题，自动跨章抽题）`
        : '每日 10 分钟跨章间隔回测（自动汇总错题与看过答案的实验）',
    });
    dueBtn.onclick = openDueModal;
    acts.append(dueBtn);
    const catBtn = el('button', '全部课', { type: 'button', className: 'ln-btn cat' });
    catBtn.onclick = catalog;
    acts.append(catBtn);
    box.append(acts);
    return box;
  }

  // ③ 这周卡：四类同心环 + 百分比图例 + 下一个
  function weekCard(cur) {
    const box = el('section', null, { className: 'solid ln-wk' });
    const hd = el('div', null, { className: 'ln-hd' });
    const dot = el('i', null, { className: 'hdot' }); dot.style.background = 'var(--k-ai)';
    hd.append(dot, el('b', '这周'), el('i', 'cette semaine', { className: 'fr', lang: 'fr' }));
    if (cur) {
      hd.append(el('span', `第 ${cur.n} 周 · ${hrs(cur.min_done)} / ${hrs(cur.min_plan)} 小时`, { className: 'sub' }));
    }
    box.append(hd);

    if (!cur) {
      box.append(el('p', `${r.weeks.length} 周都走完了`, { className: 'ln-goal' }));
      return box;
    }

    const goal = el('div', null, { className: 'ln-goal' });
    goal.append(kw('目标', 'objectif'), `：${cur.goal}`);
    box.append(goal);

    const byK = KIND_KEYS.map(k => {
      const st = cur.steps.filter(x => x.kind === k);
      return { k, st, passed: st.filter(x => x.done).length, total: st.length, next: st.find(x => !x.done) };
    });

    const wkb = el('div', null, { className: 'ln-wkb' });
    const mini = el('button', null, { type: 'button', className: 'ln-mini' });
    mini.append(concentric({
      size: 148, w: 9, gap: 3,
      rings: byK.map(x => ({ label: KIND[x.k].zh, pct: x.total ? (x.passed / x.total) * 100 : 0, color: KIND[x.k].c })),
      big: `${pctInt(cur.done, cur.total)}%`,
      sub: `${cur.done}/${cur.total} 步`,
    }), el('span', `，查看第 ${cur.n} 周全部 ${cur.total} 步`, { className: 'sr' }));
    mini.onclick = () => weekModal(cur);

    const wr = el('div', null, { className: 'ln-wr' });
    const lgs = el('div', null, { className: 'ln-lgs' });
    for (const x of byK) {
      const km = KIND[x.k];
      const row = el('div', null, { className: 'ln-lgw' + (x.total ? '' : ' none') });
      const d = el('i'); d.style.background = km.c;
      const nm = el('span', null, { className: 'nm' });
      nm.append(km.zh, el('i', km.fr, { className: 'fr', lang: 'fr' }));
      const ct = el('span', null, { className: 'ct' });
      if (x.total) {
        ct.append(el('small', `${x.passed} / ${x.total}`), el('b', `${pctInt(x.passed, x.total)}%`));
      } else {
        ct.append(el('b', '—'));
      }
      const nxText = x.next ? `下一个：${x.next.title}` : x.total ? '这周的都做完了' : '';
      const nx = el('span', nxText, { className: 'nx', title: nxText });
      row.append(d, nm, ct, nx);
      lgs.append(row);
    }
    wr.append(lgs);
    wkb.append(mini, wr);
    box.append(wkb);
    return box;
  }

  // ④ 编码能力卡：双环（全部 + 正在做的级）+ 三行图例 + 要回头看
  function codeCard() {
    const box = el('section', null, { className: 'solid ln-cd' });
    const C = r.code || { passed: 0, total: 0, levels: [] };
    const levels = C.levels || [];
    const CL = levels.find(l => l.passed < l.total) || levels[levels.length - 1] || null;
    const allPct = pctInt(C.passed, C.total);
    const clPct = CL ? pctInt(CL.passed, CL.total) : 100;
    const doneLevels = levels.filter(l => l.total > 0 && l.passed >= l.total).length;

    const left = el('a', null, { href: '#/code', className: 'ln-cd-main' });
    const hd = el('div', null, { className: 'ln-hd' });
    const dot = el('i', null, { className: 'hdot' }); dot.style.background = 'var(--k-code)';
    hd.append(dot, el('b', '编码能力'), el('i', 'niveau en code', { className: 'fr', lang: 'fr' }));
    left.append(hd);

    const cring = el('div', null, { className: 'ln-cring' });
    cring.append(concentric({
      size: 124, w: 12, gap: 3,
      rings: [
        { pct: allPct, color: 'var(--k-code)', label: '全部' },
        { pct: clPct, color: 'var(--c-l)', label: CL ? `第 ${CL.n} 级` : '当前级' },
      ],
      big: `${allPct}%`,
      sub: `${C.passed}/${C.total} 课`,
    }));

    const lgs = el('div', null, { className: 'ln-lgs cl' });
    const mkRow = (color, name, val, sub) => {
      const row = el('div', null, { className: 'ln-lgw' });
      const d = el('i'); d.style.background = color;
      const ct = el('span', null, { className: 'ct' });
      ct.append(el('b', val));
      row.append(d, el('span', name, { className: 'nm' }), ct, el('span', sub, { className: 'nx' }));
      return row;
    };
    lgs.append(
      mkRow('var(--k-code)', '全部', `${allPct}%`, `${C.passed} / ${C.total} 课`),
      mkRow('var(--c-l)', CL ? `第 ${CL.n} 级` : '全部级', `${clPct}%`, CL ? `正在做 · ${CL.passed} / ${CL.total} 课` : '已全部完成'),
      mkRow('var(--track)', '已过完', `${doneLevels} 级`, `共 ${levels.length} 级`),
    );
    cring.append(lgs);
    left.append(
      cring,
      el('span', `，已过 ${C.passed} / ${C.total} 课`, { className: 'sr ln-sr-m' }),
      el('span', '，点进编码课路线图', { className: 'sr' }),
    );

    const rv = el('div', null, { className: 'ln-rv' });
    const rhd = el('div', null, { className: 'ln-hd' });
    rhd.append(el('b', '要回头看'), el('i', 'à revoir', { className: 'fr', lang: 'fr' }));
    rv.append(rhd);
    const hard = r.feedback?.hard || [];
    if (hard.length) {
      const ul = el('ul');
      for (const x of hard) {
        const li = el('li');
        const a = el('a', null, { href: '#/code?id=' + encodeURIComponent(x.id), title: x.title });
        a.append(el('span', x.title), el('em', `错 ${x.wrong} 题`));
        li.append(a);
        ul.append(li);
      }
      rv.append(ul);
    } else {
      rv.append(el('p', '还没有需要回头看的错题', { className: 'ln-rv-empty' }));
    }

    box.append(left, rv);
    return box;
  }

  function draw() {
    if (r.error) {
      page.replaceChildren(el('p', r.error, { className: 'note' }));
      return;
    }
    const cur = (r.weeks || []).find(x => x.n === r.week) || (r.weeks || [])[r.weeks.length - 1] || null;
    const side = el('div', null, { className: 'ln-side' });
    side.append(weekCard(cur), codeCard());
    sphere?.stop();
    sphere = null;
    page.replaceChildren(routeCard(cur), todayCard(cur), side, err);
  }

  draw();
}
