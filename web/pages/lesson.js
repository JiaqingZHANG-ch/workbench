import { el, getJson } from '../ui.js';
import { parseSteps } from '../steps.js';
import { card } from '../practice-card.js';
import { createFrenchRecognizer } from '../french-voice.js';
import { flowSteps } from '../flowsteps.js';

// #/lesson?id=w2d3：一课 = 讲给十岁的你 → 流程图 → AI 替你做了什么 / 常在哪跑偏 / 你要做的判断 → 有空再看视频 → 点选过关
// 「跟着 Claude 搭工作台」的课多一块「跟着做」：必看视频在上，动手步骤在下，换掉「有空再看视频」
// 错的题排到最后再答一次；全对才过关，过关时服务器先记学习记录再标进度
const MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs';
let mermaid = null; // 第一次画图才加载
let seq = 0;

// 课里的图大多是「几步动作 + 判断 + 回到第几步」：画成和右栏一样的编号步骤线；读不懂的（数据流、判断套判断）才交给 Mermaid
function stepLine(steps) {
  // 一步一张卡，卡间箭头；并排的几路是一排卡，上下用分叉/汇合线接上。有并排就没有判断和跳转，编号用不上，藏掉
  const ol = el('ol', null, { className: 'fl' + (steps.some(s => s.par) ? ' lanes' : '') });
  steps.forEach((s, i) => {
    const li = el('li', null, { className: 'fl-s' + (s.q ? ' q' : '') + (s.goal ? ' goal' : '') + (s.par ? ' par' : '') });
    if (s.par) { // 几路同时走，每路一张卡；一路里有几站就在卡里往下排
      const row = el('ul', null, { className: 'fl-par' + (s.par.length > 3 ? ' many' : '') });
      row.style.setProperty('--n', s.par.length);
      for (const lane of s.par) {
        const c = el('li');
        c.append(...lane.map(t => el('p', t)));
        row.append(c);
      }
      li.append(row);
      ol.append(li);
      return;
    }
    const card = el('div', null, { className: 'fl-c' });
    card.append(el('i', String(i + 1), { ariaHidden: 'true' }), el('p', s.q && !/[？?]$/.test(s.text) ? s.text + '？' : s.text));
    const jump = to => el('em', to <= i + 1 ? `↩ 回到第 ${to} 步` : `↪ 接第 ${to} 步`);
    if (s.branches) {
      const ul = el('ul', null, { className: 'fl-br' });
      for (const b of s.branches) {
        const r = el('li', null, { className: b.main ? 'main' : '' });
        if (b.label) r.append(el('b', b.label));
        r.append(el('span', b.main ? '往下走 ↓' : b.texts.join(' → ')));
        if (b.to) r.append(jump(b.to));
        ul.append(r);
      }
      card.append(ul);
    }
    if (s.back) card.append(jump(s.back));
    li.append(card);
    ol.append(li);
  });
  return ol;
}

export async function drawFlow(box, src) {
  const steps = flowSteps(src);
  if (steps) { box.classList.add('fl-on'); box.replaceChildren(stepLine(steps)); return; }
  try {
    mermaid ??= import(MERMAID).then(m => {
      m.default.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'base', fontFamily: getComputedStyle(document.body).fontFamily, // 要给真实字体，不然量字宽量错、字被截掉
        flowchart: { curve: 'linear', padding: 14, nodeSpacing: 32, rankSpacing: 36 },
        themeVariables: { background: '#F4F4F6', primaryColor: '#FFFFFF', primaryTextColor: '#0A0A0A', primaryBorderColor: '#E2E2E8', lineColor: '#A3A7B3', edgeLabelBackground: '#F4F4F6', fontSize: '14px' } });
      return m.default;
    });
    const { svg } = await (await mermaid).render('ls-flow-' + ++seq, src);
    box.innerHTML = svg;
  } catch {
    mermaid = null; // 下次再试
    box.replaceChildren(el('p', '流程图没画出来（可能没联网），先看文字版：', { className: 'ls-muted' }), el('pre', src, { className: 'ls-src' }));
  }
}

// 安全渲染行内 **加粗** 和 `代码`（纯 DOM 节点，不用 innerHTML）
function rich(text) {
  const frag = document.createDocumentFragment();
  const re = /(`[^`]+`|\*\*[^*]+\*\*)/g;
  let last = 0, m;
  while ((m = re.exec(String(text || '')))) {
    if (m.index > last) frag.append(text.slice(last, m.index));
    const tok = m[0];
    frag.append(tok[0] === '`' ? el('code', tok.slice(1, -1), { className: 'ls-ic' }) : el('strong', tok.slice(2, -2)));
    last = m.index + tok.length;
  }
  if (last < String(text || '').length) frag.append(String(text).slice(last));
  return frag;
}
const richEl = (tag, text, attrs) => { const n = el(tag, null, attrs); n.append(rich(text)); return n; };
const sec = (title, ...kids) => { const s = el('section', null, { className: 'ls-sec' }); s.append(el('h3', title), ...kids); return s; };
const paras = t => t.split(/\n\s*\n/).map(p => richEl('p', p.trim()));
const list = (items, cls) => { const u = el('ul', null, { className: cls }); u.append(...items.map(x => richEl('li', x))); return u; };
// 段落、编号步骤、- 列表（怎么分块见 steps.js），并支持行内加粗和代码
const steps = t => parseSteps(t).map(b => {
  if (b.type === 'p') return richEl('p', b.text);
  const o = el(b.type);
  if (b.start > 1) o.start = b.start;
  o.append(...b.items.map(x => richEl('li', x)));
  return o;
});

// 图文讲解页（图解/<课号>.html）放在沙箱 iframe 里，高度由它自己报（发的那头在 lesson-page.js）。
// 3 秒没报高度就当没有、调 onFail：iframe 碰到 404 不触发 error，只能等。el() 在测试模式不给 iframe，这里直接建
function pageFrame(id, onFail) {
  const f = document.createElement('iframe');
  f.className = 'ls-page';
  f.title = '图文讲解';
  f.setAttribute('sandbox', 'allow-scripts'); // 别加 allow-same-origin：两个一起给等于没有沙箱
  f.setAttribute('scrolling', 'no');
  f.src = `/api/lesson/${encodeURIComponent(id)}/page`;
  const onMsg = e => {
    const h = e.data?.lessonHeight;
    if (e.source !== f.contentWindow || !Number.isFinite(h) || h < 40 || h > 30000) return; // 沙箱页的 origin 是 "null"，只能认窗口
    clearTimeout(late);
    f.style.height = h + 'px';
  };
  const stop = () => { clearTimeout(late); removeEventListener('message', onMsg); };
  const late = setTimeout(() => { stop(); onFail(); }, 3000);
  addEventListener('message', onMsg);
  addEventListener('hashchange', stop, { once: true }); // 不引 app.js：notemd.js 引了本文件，会把整个应用带进去
  return f;
}
const fold = (label, node) => { const d = el('details', null, { className: 'ls-fold' }); d.append(el('summary', label), node); return d; };

export async function render(root, alive, q) {
  if (!document.querySelector('link[href="/lesson.css"]')) document.head.append(el('link', null, { rel: 'stylesheet', href: '/lesson.css' }));
  const box = el('div', null, { className: 'ls ls-lesson' });
  root.append(box);
  const id = q.get('id') || '';
  let l;
  try {
    const r = await fetch('/api/lesson/' + encodeURIComponent(id));
    l = await r.json();
    if (!r.ok) throw new Error(l.detail || r.status);
  } catch (e) {
    if (alive()) box.replaceChildren(el('div', null, { className: 'ls-col' }));
    box.firstChild?.append(el('p', e.message, { className: 'ls-err' }), el('a', '← 学习', { href: '#/learn', className: 'ls-btn' }));
    return;
  }
  if (!alive()) return;

  const col = el('div', null, { className: 'ls-col' });
  const head = el('header', null, { className: 'ls-head' });
  const upgraded = !!(l.predict || l.feynman);
  const videoFirst = !!(upgraded && l.video && !l.follow);
  head.append(el('span', (l.week ? `第 ${l.week} 周` : (l.topic || '工作台实战')) + (l.done ? ' · 已过关' : ''), { className: 'ls-tag' + (l.done ? ' done' : '') }), el('h2', l.title));
  const flow = el('div', null, { className: 'ls-flow' });
  const judge = sec('你要做的判断', list(l.judge, 'ls-judge'));
  judge.classList.add('key');
  const bodyWrap = el('div', null, { className: 'ls-body' + (l.predict && !l.done && !videoFirst ? ' gated' : '') });
  const kid = sec(upgraded ? '② 看完速查 · 核心机制与真实边界' : '讲给十岁的你', ...(upgraded ? steps(l.kid) : paras(l.kid)));
  const flowSec = sec('流程图', flow);
  // 宽屏把短的、相关的块并排（CSS 只在 ≥1180 / ≥1440 时排开），窄屏照旧一列
  const wrap = (cls, ...kids) => { const d = el('div', null, { className: cls }); d.append(...kids); return d; };
  const drift = sec('AI 常在哪跑偏', list(l.drifts, 'ls-drift'));
  drift.classList.add('warn');
  // 有图文讲解页：它占满一行，原来的文字和流程图收在下面；没放成就换回原来那一对
  let paged = null, flowFold = null;
  if (l.page) {
    flowFold = fold('展开看流程图', flowSec);
    paged = sec(upgraded ? '② 图文讲解' : '图文讲解', pageFrame(id, () => {
      paged.replaceWith(wrap('ls-pair ls-pair-flow', kid, flowSec));
      if (upgraded) toc.set(1, '速查复盘', kid);
      else { toc.set(0, '讲解', kid); toc.set(1, '流程图', flowSec); }
    }), fold('展开看文字版', kid), flowFold);
  }
  bodyWrap.append(paged || wrap('ls-pair ls-pair-flow', kid, flowSec), wrap('ls-trio', sec('AI 替你做了什么', ...paras(l.ai_does)), drift, judge));
  const extra = l.follow ? follow(l) : l.video && !videoFirst ? video(l.video) : null;
  if (extra) bodyWrap.append(extra);
  const qz = quiz(l, { title: upgraded ? '③ 高仿真诊断题 · 闭卷检验' : '过关题' });
  bodyWrap.append(l.feynman ? wrap('ls-pair ls-pair-test', qz, feynmanCard(l)) : qz);
  const end = upgraded ? finale(l) : null;
  if (end) bodyWrap.append(end);

  col.append(head);
  const hero = videoFirst ? videoHero(l.video) : null;
  let pre = null;
  if (l.predict) {
    const unlock = () => bodyWrap.classList.remove('gated');
    pre = predictCard(l.predict, unlock, l.done || videoFirst, videoFirst);
  }
  if (hero && pre) col.append(wrap('ls-intro', hero, pre)); // 视频和「带着这个问题看」本来就是一对
  else if (hero || pre) col.append(hero || pre);
  col.append(bodyWrap);

  // 本课流程：宽屏是右边一列跟着滚的导航，窄屏是标题下一行；点了跳过去，滚到哪亮哪，过关后全打勾
  const v = l.video;
  const stages = upgraded
    ? [[videoFirst ? '看视频' : '先猜后看', videoFirst && v.start ? `从 ${Math.floor(v.start / 60)}:${String(v.start % 60).padStart(2, '0')} 起` : '带着问题进来', hero || pre || (paged ? head : kid)],
      [paged ? '图文讲解' : '速查复盘', '机制 · 流程图 · 判断', paged || kid],
      ['诊断 + 费曼', `${l.quiz.length} 道题${l.feynman ? ` · ${l.feynman.rubric.length} 个判定点` : ''}`, qz],
      ['实战 & 复习', 'D+1 到 D+30 自动回测', end]]
    : [[paged ? '图文讲解' : '讲解', '讲给十岁的你', paged || kid], ['流程图', '', flowFold || flowSec], ['你要做的判断', '', judge],
      ...(extra ? [[l.follow ? '跟着做' : '视频', l.follow ? '' : '有空再看', extra]] : []), ['过关题', `${l.quiz.length} 道`, qz]];
  const toc = outline(stages, l.done);
  head.append(toc.bar);
  box.replaceChildren(col, toc.side);
  box.addEventListener('ls-pass', () => {
    toc.done();
    if (end) { end.classList.add('on'); end.querySelector('.ls-sr-tag').textContent = '已排进回测队列'; }
  });

  labs(l, upgraded).then(x => {
    if (!x || !alive()) return;
    if (end) end.querySelector('.ls-lab-slot').append(...x);
    else { bodyWrap.append(x); toc.add('动手练', '可选', x); }
  });
  drawFlow(flow, l.flow);
}

// 本课流程：同一份数据画两处（窄屏标题下一行胶囊、宽屏右栏竖排），CSS 按宽度只露一处
function outline(stages, done) {
  const bar = el('nav', null, { className: 'ls-loop', ariaLabel: '本课流程' });
  const side = el('aside', null, { className: 'ls-side', ariaLabel: '本课流程' });
  const list = el('ol', null, { className: 'ls-steps' });
  side.append(el('p', '本课流程', { className: 'ls-side-hd' }), list);
  const items = [];
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const add = (t, sub, node) => {
    const n = items.length + 1;
    const it = { node };
    const go = () => { pin = n - 1; settle(); if (it.node.tagName === 'DETAILS') it.node.open = true; spy(); it.node.scrollIntoView({ behavior: reduce.matches ? 'auto' : 'smooth', block: 'start' }); };
    const a = el('button', null, { type: 'button', className: 'ls-loop-step' + (done ? ' done' : '') });
    a.append(el('i', String(n)), el('span', t));
    const b = el('button', null, { type: 'button', className: 'ls-step' + (done ? ' done' : '') });
    b.append(el('i', String(n)), el('b', t));
    if (sub) b.append(el('small', sub));
    a.onclick = b.onclick = go;
    bar.append(a);
    const li = el('li');
    li.append(b);
    list.append(li);
    items.push(Object.assign(it, { btns: [a, b] }));
  };
  for (const [t, sub, node] of stages) if (node) add(t, sub, node);
  // 滚到哪亮哪：最后一个顶边过了视口 35% 的那段
  let raf = 0, pin = -1;
  const spy = () => {
    raf = 0;
    if (!side.isConnected) { for (const t of UNPIN) removeEventListener(t, unpin); return removeEventListener('scroll', onScroll, true); }
    const y = innerHeight * 0.35;
    let cur = 0;
    const tops = items.map(it => it.node.getBoundingClientRect().top);
    tops.forEach((t, i) => { if (t < y && !(i && Math.abs(t - tops[i - 1]) < 4)) cur = i; }); // 并排的两块顶边一样高，算前一块
    // 最后一段在页底、顶边到不了那条线：它整段露出来就算到了
    if (items.length && items.at(-1).node.getBoundingClientRect().bottom <= innerHeight + 2) cur = items.length - 1;
    if (pin >= 0) cur = pin; // 刚点过的那步先亮着，页面短滚不到位也不跳
    items.forEach((it, i) => it.btns.forEach(x => (i === cur ? x.setAttribute('aria-current', 'step') : x.removeAttribute('aria-current'))));
  };
  // 点击引起的那次滚动停下 200 毫秒后，再滚就松开：在图文页 iframe 里滚，外面收不到下面那几个事件，只能看滚动
  let still = 0;
  const settle = () => { clearTimeout(still); still = setTimeout(() => { still = 0; }, 200); };
  const onScroll = () => { if (still) settle(); else pin = -1; raf ||= requestAnimationFrame(spy); };
  addEventListener('scroll', onScroll, { passive: true, capture: true });
  const UNPIN = ['wheel', 'touchstart', 'keydown'], unpin = () => { pin = -1; };
  for (const t of UNPIN) addEventListener(t, unpin, { passive: true });
  requestAnimationFrame(spy);
  const set = (i, t, node) => { items[i].node = node; items[i].btns.forEach(x => { x.querySelector('span, b').textContent = t; }); };
  return { bar, side, add, set, done: () => items.forEach(it => it.btns.forEach(x => x.classList.add('done'))) };
}

// 置顶主视频卡：名校/一线权威视频 + 精准片段提示 + 页内播放 & YouTube 直达外链
function videoHero(v) {
  const s = sec('① 先看权威教学视频');
  s.classList.add('ls-vidhero');
  const from = v.start ? `从 ${Math.floor(v.start / 60)}:${String(v.start % 60).padStart(2, '0')} 起` : '';
  const slot = el('div', null, { className: 'ls-vh-slot' });
  // 缩略图就是播放键：YouTube 官方封面（hqdefault 是 4:3 带黑边，16:9 框里 cover 正好裁掉）；没网就剩渐变底
  const playBtn = el('button', null, { type: 'button', className: 'ls-vh-thumb', ariaLabel: `页内播放${from ? `（${from}）` : ''}` });
  const img = el('img', null, { src: `https://i.ytimg.com/vi/${encodeURIComponent(v.yt)}/hqdefault.jpg`, alt: '', decoding: 'async' });
  img.onerror = () => img.remove();
  playBtn.append(img, el('span', null, { className: 'ls-vh-play' }), el('span', `页内播放${from ? ' · ' + from : ''}`, { className: 'ls-vh-chip' }));
  slot.append(playBtn);
  s.append(slot);
  if (v.title) s.append(el('p', v.title, { className: 'ls-vh-title' }));
  if (v.seg) s.append(el('p', v.seg, { className: 'ls-vh-seg' }));
  const acts = el('div', null, { className: 'ls-vh-acts' });
  const ytUrl = `https://www.youtube.com/watch?v=${encodeURIComponent(v.yt)}${v.start ? `&t=${v.start}s` : ''}`;
  const extLink = el('a', '↗ 去 YouTube 全屏/倍速看', { href: ytUrl, target: '_blank', rel: 'noopener noreferrer', className: 'ls-btn' });
  playBtn.onclick = () => {
    const f = el('iframe', null, {
      src: `https://www.youtube-nocookie.com/embed/${encodeURIComponent(v.yt)}?start=${v.start || 0}&rel=0&autoplay=1`, // 是点了缩略图才放进来的，直接播
      title: v.title || '教学视频',
      allow: 'autoplay; encrypted-media; picture-in-picture; fullscreen',
      referrerPolicy: 'strict-origin-when-cross-origin',
      className: 'ls-video',
    });
    slot.replaceChildren(f);
  };
  acts.append(...(v.ch ? [el('span', v.ch, { className: 'ls-vh-ch' })] : []), extLink); // 出处和外链一行，卡不至于比旁边的先猜卡高一截
  s.append(acts);
  return s;
}

// ④ 收尾：先动手微实验（练习场的卡异步插进 .ls-lab-slot），再是间隔复习的 5 个节点；过关时整段加 .on，节点亮起
function finale(l) {
  const s = sec('④ 实战 & 复习');
  s.classList.add('ls-finale');
  if (l.done) s.classList.add('on');
  const plan = el('div', null, { className: 'ls-srplan' });
  const top = el('div', null, { className: 'ls-sr-top' });
  top.append(el('h4', '间隔复习'), el('span', l.done ? '已排进回测队列' : '过关后自动排进', { className: 'ls-sr-tag' }));
  const track = el('ol', null, { className: 'ls-sr-track' });
  track.append(...['D+1', 'D+3', 'D+7', 'D+14', 'D+30'].map(d => el('li', d)));
  plan.append(top, track,
    el('p', '答错的诊断题和本课的费曼考点，会按这 5 个间隔进每天 10 分钟的跨章混考，不用自己做闪卡。', { className: 'ls-sr-desc' }),
    el('a', '打开今日回测 →', { href: '#/learn', className: 'ls-btn' }));
  s.append(el('div', null, { className: 'ls-lab-slot' }), plan);
  return s;
}

// 选项每次随机排：不让「答案总在 B」「最长那个对」成了线索。k 仍是原题里的下标，记错题照旧
function shuffled(n) {
  const a = [...Array(n).keys()];
  for (let i = n - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; }
  return a;
}

// 破冰预测：先暴露直觉盲区，视频优先模式下不锁正文（带着问题看视频）
function predictCard(p, unlock, alreadyDone, videoFirst = false) {
  const s = sec(videoFirst ? '带着这个问题看视频 · 先猜后验' : '破冰预测 · 先猜再看原理');
  s.classList.add('ls-predict');
  const opts = el('div', null, { className: 'ls-opts' });
  const after = el('div', null, { className: 'ls-after' });
  const skip = alreadyDone ? null : el('button', '跳过预测，直接看正文', { type: 'button', className: 'ls-skip' });
  if (skip) skip.onclick = () => { unlock(); skip.remove(); };
  shuffled(p.c.length).forEach(k => {
    const c = p.c[k];
    const b = el('button', c, { type: 'button', className: 'ls-opt' });
    b.dataset.k = k;
    b.onclick = () => {
      opts.querySelectorAll('button').forEach(x => (x.disabled = true));
      const ok = k === p.a;
      b.classList.add(ok ? 'ok' : 'bad');
      if (!ok) opts.querySelector(`[data-k="${p.a}"]`).classList.add('ok');
      after.replaceChildren(richEl('p', (ok ? '猜中了。' : '反直觉吧？') + p.e, { className: ok ? 'ls-ok' : 'ls-bad' }));
      skip?.remove();
      unlock();
    };
    opts.append(b);
  });
  s.append(...qtext(p.q), opts, after);
  if (skip) s.append(skip);
  return s;
}

// 渲染「底层逻辑重讲」卡片（未答对时自动展开吃透漏点，或点「直接讲透底层逻辑」主动看）
function renderTeachList(items, heading, gapLabel = '差在哪') {
  if (!items || !items.length) return null;
  const box = el('div', null, { className: 'ls-fey-teach' });
  box.append(el('div', heading, { className: 'ls-fey-teach-hd' }));
  items.forEach(t => {
    const card = el('div', null, { className: 'ls-ft-item' });
    if (t.point) card.append(el('h4', t.point, { className: 'ls-ft-pt' }));
    const addRow = (cls, lbl, txt) => {
      if (!txt) return;
      const row = el('div', null, { className: 'ls-ft-row ' + cls });
      row.append(el('span', lbl, { className: 'ls-ft-lbl ' + cls }), richEl('span', txt, { className: 'ls-ft-txt' }));
      card.append(row);
    };
    addRow('gap', gapLabel, t.gap);
    addRow('logic', '底层逻辑', t.logic);
    addRow('ex', '举个例子', t.example);
    box.append(card);
  });
  return box;
}

// 费曼反诘：AI 面试官对照本课 rubric 严格评审；没答对时自动重讲底层逻辑，多轮补充默认清空输入框避免前后文字冲突
function feynmanCard(l) {
  const f = l.feynman;
  const s = sec('费曼反诘 · 用自己的话讲清');
  s.classList.add('ls-feynman');
  const qEl = el('div', null, { className: 'ls-fey-q' });
  qEl.append(...qtext(f.q));
  const hint = el('p', `核心判定点：${f.rubric.length} 条 · 不堆术语，讲清因果与工程边界（Ctrl+Enter 提交）`, { className: 'ls-muted' });
  const roundBanner = el('div', null, { className: 'ls-fey-round' });
  const ta = el('textarea', '', { className: 'ls-fey-ta', rows: 4, placeholder: '用 3–5 句自己的话作答，试着向挑刺的面试官解释清楚…' });
  const btn = el('button', '交给 AI 面试官评审', { type: 'button', className: 'ls-btn primary' });
  const explainBtn = el('button', '💡 没看懂，直接讲透底层逻辑', { type: 'button', className: 'ls-btn ls-explain' });
  const fb = el('div', null, { className: 'ls-fey-fb' });
  const refBox = el('details', null, { className: 'ls-ref' });
  refBox.append(el('summary', '查看参考高分要点'), ...paras(f.ref));
  const history = [];
  let inputMode = 'review'; // 'review' | 'supplement' | 'rewrite'
  let busy = false;

  let rec = null;
  const stopMic = () => rec?.stop();

  const syncModeUI = () => {
    if (!history.length) {
      inputMode = 'review';
      roundBanner.replaceChildren();
      ta.placeholder = '用 3–5 句自己的话作答，试着向挑刺的面试官解释清楚…';
      btn.textContent = '交给 AI 面试官评审';
      return;
    }
    const last = history[history.length - 1];
    const hitCount = (last.hits || []).length;
    roundBanner.replaceChildren();
    const top = el('div', null, { className: 'ls-fey-rtop' });
    const msg = last.passed
      ? `本关已通过 ✓ 想打磨完整口述稿可点「改为整篇重写」，或点「清空重练」重新盲答`
      : inputMode === 'rewrite'
        ? `整篇重写模式 · 本轮只评审下面这版完整回答，忽略前 ${history.length} 轮旧错`
        : `第 ${history.length + 1} 轮补充 · 已答对的 ${hitCount} 条自动保留，下面只需补齐/修正漏点（有修改以最新为准）`;
    top.append(el('span', msg, { className: 'ls-fey-rmsg' }));
    const acts = el('span', null, { className: 'ls-fey-racts' });
    const toggleBtn = el('button', inputMode === 'rewrite' ? '切回只写补充' : '改为整篇重写', { type: 'button', className: 'ls-fey-link' });
    toggleBtn.onclick = () => {
      if (busy) return;
      if (inputMode === 'rewrite') {
        inputMode = 'supplement';
      } else {
        inputMode = 'rewrite';
        if (!ta.value.trim()) {
          ta.value = history.map(h => h.answer).filter(Boolean).join('\n');
        }
      }
      syncModeUI();
      ta.focus();
    };
    const resetBtn = el('button', '清空重练', { type: 'button', className: 'ls-fey-link' });
    resetBtn.onclick = () => {
      if (busy) return;
      stopMic();
      history.length = 0;
      inputMode = 'review';
      ta.value = '';
      fb.replaceChildren();
      syncModeUI();
      ta.focus();
    };
    acts.append(toggleBtn, resetBtn);
    top.append(acts);
    roundBanner.append(top);

    const prevDet = el('details', null, { className: 'ls-fey-prev' });
    prevDet.append(el('summary', `查看前 ${history.length} 轮我的作答记录`));
    history.forEach((h, idx) => {
      prevDet.append(el('p', `第 ${idx + 1} 轮：${h.answer}`, { className: 'ls-fey-prev-row' }));
    });
    roundBanner.append(prevDet);

    ta.placeholder = inputMode === 'rewrite'
      ? '写一版干净完整的新回答（已自动忽略旧错，避免前后冲突）…'
      : '只写这一轮的补充或修正即可（上面已答对的点会自动保留；若修正上一轮说错的，以最新为准）…';
    btn.textContent = inputMode === 'rewrite' ? '按完整新版重新评审' : '提交本轮补充评审';
  };

  const setBusy = (on, which = 'review') => {
    busy = on;
    btn.disabled = on;
    explainBtn.disabled = on;
    if (on) {
      if (which === 'explain') explainBtn.textContent = '正在拆解底层逻辑…';
      else btn.textContent = '面试官评审中…';
    } else {
      explainBtn.textContent = '💡 没看懂，直接讲透底层逻辑';
      syncModeUI();
    }
  };

  const submit = async () => {
    if (busy) return;
    stopMic();
    const answer = ta.value.trim();
    if (!answer) { ta.focus(); return; }
    const reqMode = history.length ? inputMode : 'review';
    setBusy(true, 'review');
    try {
      const r = await fetch(`/api/lesson/${encodeURIComponent(l.id)}/feynman`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer, history, mode: reqMode }),
      });
      const j = await r.json().catch(() => ({ ok: false, why: '评审服务暂时不可用' }));
      fb.replaceChildren();
      if (!r.ok || !j.ok) {
        fb.append(el('p', j.why || j.detail || 'AI 面试官暂时连不上，已展开参考要点供自查。', { className: 'ls-bad' }));
        refBox.open = true;
        return;
      }
      if (reqMode === 'rewrite') history.length = 0;
      history.push({ answer, passed: !!j.passed, hits: j.hits || [], misses: j.misses || [], critique: j.critique || '' });
      const totalRubric = Math.max(f.rubric.length, (j.hits || []).length + (j.misses || []).length);
      fb.append(el('span', j.passed
        ? '通过 ✓ 核心因果已吃透'
        : `还有缺口（已命中 ${(j.hits || []).length} / ${totalRubric}）· 先看下方底层逻辑重讲，再只补漏点`,
      { className: 'ls-fey-badge ' + (j.passed ? 'ok' : 'bad') }));
      const pills = el('ul', null, { className: 'ls-fey-rubric' });
      (j.hits || []).forEach(h => pills.append(el('li', '✓ ' + h, { className: 'hit' })));
      (j.misses || []).forEach(m => pills.append(el('li', '× ' + m, { className: 'miss' })));
      if (pills.children.length) fb.append(pills);
      if (j.critique) fb.append(richEl('p', j.critique, { className: 'ls-fey-crit' }));
      const teachBox = renderTeachList(
        j.teach,
        j.passed ? '📖 进阶工程边界补强' : '📖 没吃透的底层逻辑 · 帮你重新讲透',
        '差在哪',
      );
      if (teachBox) fb.append(teachBox);
      if (j.passed && j.polished_answer) {
        const pol = el('div', null, { className: 'ls-fey-polish' });
        pol.append(el('div', '✨ 整合版面试回答（基于你的表述润色）', { className: 'ls-fey-polish-hd' }), richEl('p', j.polished_answer));
        fb.append(pol);
      }
      if (j.followup) fb.append(richEl('p', (j.passed ? '延伸思考：' : '针对漏点再答一轮：') + j.followup, { className: 'ls-fey-follow' }));
      if (j.passed) {
        refBox.open = true;
      } else {
        // 关键防冲突设计：未通过时自动切到「补充模式」并清空输入框，避免用户在旧错话后面直接追加导致前后矛盾
        inputMode = 'supplement';
        ta.value = '';
      }
    } catch {
      fb.replaceChildren(el('p', '网络异常，已展开参考要点供自查。', { className: 'ls-bad' }));
      refBox.open = true;
    } finally {
      setBusy(false);
    }
  };

  const askExplain = async () => {
    if (busy) return;
    stopMic();
    setBusy(true, 'explain');
    try {
      const r = await fetch(`/api/lesson/${encodeURIComponent(l.id)}/feynman`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ answer: ta.value.trim(), history, mode: 'explain' }),
      });
      const j = await r.json().catch(() => ({ ok: false, why: '讲解服务暂时不可用' }));
      fb.replaceChildren();
      if (!r.ok || !j.ok) {
        fb.append(el('p', j.why || j.detail || 'AI 导师暂时连不上，已展开参考要点供自查。', { className: 'ls-bad' }));
        refBox.open = true;
        return;
      }
      fb.append(el('span', '📖 底层逻辑精讲 · 看懂后再用自己的话复述检验', { className: 'ls-fey-badge info' }));
      if (j.summary) fb.append(richEl('p', j.summary, { className: 'ls-fey-crit' }));
      const teachBox = renderTeachList(j.teach, '逐条拆透这道题的因果链', '常见误区');
      if (teachBox) fb.append(teachBox);
      if (j.try_prompt) fb.append(richEl('p', '吃透后试试：' + j.try_prompt, { className: 'ls-fey-follow' }));
    } catch {
      fb.replaceChildren(el('p', '网络异常，已展开参考要点供自查。', { className: 'ls-bad' }));
      refBox.open = true;
    } finally {
      setBusy(false);
    }
  };

  btn.onclick = submit;
  explainBtn.onclick = askExplain;
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); submit(); } });
  const bar = el('div', null, { className: 'ls-fey-bar' });
  bar.append(btn);

  // 语音回答：复刻对话框的 Edge/Chrome Web Speech 模式，停顿思考不断、不自动提交，说完自己改专业词再点评审
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const micMsg = el('p', '', { className: 'ls-mic-msg', role: 'status' });
  const MIC_ERR = {
    'not-allowed': '麦克风被拦了：请用 Edge 打开 http://127.0.0.1:8790，点地址栏左侧图标允许麦克风后刷新。',
    'service-not-allowed': '当前浏览器不支持语音识别，请换 Edge 打开 http://127.0.0.1:8790。',
    'network': '语音识别需要联网，Edge 最稳。',
    'audio-capture': '没检测到麦克风，检查耳机/麦克风和 Windows 隐私设置。',
  };
  if (SR) {
    const langs = [['zh-CN', '中文'], ['fr-FR', '法语'], ['en-US', '英语']];
    let li = 0;
    const micBtn = el('button', '🎙 语音回答', { type: 'button', className: 'ls-btn ls-mic' });
    const langBtn = el('button', '中文', { type: 'button', className: 'ls-lang', title: '点击切换语音识别语言（中文 / 法语 / 英语）' });
    langBtn.onclick = () => {
      if (rec) stopMic();
      li = (li + 1) % langs.length;
      langBtn.textContent = langs[li][1];
    };
    const cleanupNav = () => stopMic();
    micBtn.onclick = () => {
      if (rec) return stopMic();
      const [code, label] = langs[li];
      const listening = `正在听（${label}）…停顿思考不会自动提交，说完点「停止录音」`;
      const base = ta.value;
      const sep = base && !/[\s\n]$/.test(base) ? '\n' : '';
      // 共享识别器：浏览器每段识别自己结束（长句、静音、Edge/Chrome 会话上限）后自动续上，已说的字不丢
      rec = createFrenchRecognizer({
        lang: code,
        isAlive: () => ta.isConnected,
        onUpdate({ full }) {
          ta.value = base + (full ? sep + full : '');
          ta.scrollTop = ta.scrollHeight;
        },
        onStatus(msg, kind, err) {
          if (kind === 'error') {
            micMsg.className = 'ls-mic-msg bad';
            micMsg.textContent = MIC_ERR[err] || msg;
          } else if (kind === 'warn') micMsg.textContent = msg;
          else if (kind === 'listening') micMsg.textContent = listening;
        },
        onStop() {
          rec = null;
          micBtn.classList.remove('on');
          micBtn.textContent = '🎙 语音回答';
          removeEventListener('hashchange', cleanupNav);
          if (!micMsg.classList.contains('bad')) micMsg.textContent = '';
          ta.focus();
        },
      });
      micBtn.classList.add('on');
      micBtn.textContent = '⏹ 停止录音';
      micMsg.className = 'ls-mic-msg on';
      micMsg.textContent = listening;
      addEventListener('hashchange', cleanupNav, { once: true });
      rec.start();
    };
    bar.append(micBtn, langBtn);
  }
  bar.append(explainBtn);
  s.append(qEl, hint, roundBanner, ta, bar, micMsg, fb, refBox);
  return s;
}

// 跟着做：必看的视频（有的话）+ 动手步骤；这课的现成实验统一放在课页最下面的「可选：动手练」
function follow(l) {
  const s = sec('跟着做');
  s.classList.add('do');
  if (l.video) s.append(player(l.video, `▶ 先看这段视频 · ${l.video.title || '从 ' + l.video.start + ' 秒开始'}`));
  s.append(...steps(l.follow));
  return s;
}

// 练习场里 课: 写了这课号，或课笔记 frontmatter 写了 labs: pj03-1, pj03-2 的实验；没有就不放这一节
// 新版课返回放进 ④ 的几个节点，旧版课返回一整节
async function labs(l, upgraded = false) {
  const want = l.labs || [];
  const mine = (await getJson('/api/practice').catch(() => [])).filter(x =>
    x.lesson === l.id || want.some(p => x.id === p || x.id.startsWith(p + '-')));
  if (!mine.length) return null;
  const cards = mine.map((x, i) => card(x, i, false, { tutor: true }));
  if (upgraded) return [el('h4', '动手微实验', { className: 'ls-sub' }), el('p', '在练习场里亲手跑通、看测试变绿，刚学的原理才落得下来。点开一个开始。', { className: 'ls-muted' }), ...cards];
  const s = sec('可选：动手练', el('p', '做不做都不影响过关，做对了算进编码能力', { className: 'ls-muted' }));
  s.append(...cards);
  return s;
}

// 过关后的去处：路线的下一步，读不到就回「学习」
export async function routeNext(selfId) {
  try {
    const n = (await getJson('/api/route')).next;
    if (n && n.id !== selfId) return [`下一步：${n.title} →`, n.href || '#/learn'];
  } catch { /* 回学习页 */ }
  return ['← 学习', '#/learn'];
}

// 视频折叠着：点了才插 iframe，从片段起点开始，有声音、不循环
function video(v) {
  const s = sec('有空再看视频');
  const seg = (v.seg || '').split('。')[0]; // 地图里片段说明后半句是旧版「动手开局」，不要
  s.append(player(v, `▶ 看片段 · ${seg || '从 ' + v.start + ' 秒开始'}`), el('p', '没时间就跳过，上面的讲解已经够过关。', { className: 'ls-muted' }));
  return s;
}

export function player(v, label) {
  const btn = el('button', label, { type: 'button', className: 'ls-btn' });
  btn.onclick = () => {
    const f = el('iframe', null, { src: `https://www.youtube-nocookie.com/embed/${encodeURIComponent(v.yt)}?start=${v.start}&rel=0`, title: v.title || '视频片段',
      allow: 'encrypted-media; picture-in-picture; fullscreen', referrerPolicy: 'strict-origin-when-cross-origin', className: 'ls-video' });
    btn.replaceWith(f, el('p', [v.title, v.ch].filter(Boolean).join(' · '), { className: 'ls-muted' }));
  };
  return btn;
}

// 题干里的 ```python … ``` 显示成代码（编码课的先猜后看要用）
const qtext = t => t.split(/```\w*\n?/).map((part, k) => k % 2 ? el('pre', part.replace(/\n$/, ''), { className: 'ls-code' }) : richEl('p', part.trim(), { className: 'ls-q' })).filter(n => n.textContent);

async function lessonPass(l, wrong) {
  const r = await fetch(`/api/lesson/${encodeURIComponent(l.id)}/pass`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ wrong }) });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || '没记上，等一下再试');
  return `过关了，已记进学习记录。` + (wrong.length ? `第一次答错 ${wrong.length} 道，也记下了。` : '第一次就全对。');
}

// pass(wrong) 返回要显示的那句话，失败就抛错；编码课用自己的 pass 和返回链接
export function quiz(l, { title = '过关题', pass = w => lessonPass(l, w), back = () => routeNext(l.id) } = {}) {
  const s = sec(title);
  const body = el('div', null, { className: 'ls-quiz' });
  s.append(body);
  const queue = l.quiz.map((_, i) => i), firstWrong = new Map(), right = new Set();
  const total = l.quiz.length;

  function ask() {
    if (!queue.length) return finish();
    const i = queue[0], qq = l.quiz[i];
    const opts = el('div', null, { className: 'ls-opts' });
    const after = el('div', null, { className: 'ls-after' });
    body.replaceChildren(el('p', `第 ${right.size + 1} / ${total} 题` + (firstWrong.has(i) ? ' · 再答一次' : ''), { className: 'ls-muted' }), ...qtext(qq.q), opts, after);
    shuffled(qq.c.length).forEach(k => {
      const c = qq.c[k];
      const b = el('button', c, { type: 'button', className: 'ls-opt' });
      b.dataset.k = k;
      b.onclick = () => {
        opts.querySelectorAll('button').forEach(x => (x.disabled = true));
        const ok = k === qq.a;
        b.classList.add(ok ? 'ok' : 'bad');
        if (!ok) opts.querySelector(`[data-k="${qq.a}"]`).classList.add('ok');
        queue.shift();
        if (ok) right.add(i);
        else { if (!firstWrong.has(i)) firstWrong.set(i, k); queue.push(i); }
        const next = el('button', queue.length ? '下一题' : '看结果', { type: 'button', className: 'ls-btn primary' });
        next.onclick = ask;
        after.replaceChildren(richEl('p', (ok ? '对。' : '不对。') + qq.e, { className: ok ? 'ls-ok' : 'ls-bad' }), next);
        next.focus();
      };
      opts.append(b);
    });
  }

  async function finish() {
    const wrong = [...firstWrong].map(([q, picked]) => ({ q, picked }));
    const line = el('p', null, { className: 'ls-ok' });
    const nextLink = el('a', '← 学习', { href: '#/learn', className: 'ls-btn' });
    body.replaceChildren(line, nextLink);
    const setNext = () => (typeof back === 'function' ? back() : Promise.resolve(back)).then(([t, h]) => { nextLink.textContent = t; nextLink.href = h; });
    if (l.recorded) { line.textContent = '全对了。这课已经记进学习记录，这次不再记。'; setNext(); return; }
    line.textContent = '在记……';
    try {
      line.textContent = await pass(wrong);
      l.done = l.recorded = true;
      s.dispatchEvent(new CustomEvent('ls-pass', { bubbles: true })); // 上课页的流程导航和复习节点跟着亮
      setNext();
    } catch (e) {
      line.className = 'ls-bad';
      line.textContent = e.message;
      const again = el('button', '再点一次过关', { type: 'button', className: 'ls-btn primary' });
      again.onclick = finish;
      body.append(again);
    }
  }

  ask();
  return s;
}
