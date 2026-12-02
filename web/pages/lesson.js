import { el, getJson } from '../ui.js';
import { parseSteps } from '../steps.js';
import { card } from '../practice-card.js';

// #/lesson?id=w2d3：一课 = 讲给十岁的你 → 流程图 → AI 替你做了什么 / 常在哪跑偏 / 你要做的判断 → 有空再看视频 → 点选过关
// 「跟着 Claude 搭工作台」的课多一块「跟着做」：必看视频在上，动手步骤在下，换掉「有空再看视频」
// 错的题排到最后再答一次；全对才过关，过关时服务器先记学习记录再标进度
const MERMAID = 'https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs';
let mermaid = null; // 第一次画图才加载
let seq = 0;

export async function drawFlow(box, src) {
  try {
    mermaid ??= import(MERMAID).then(m => {
      m.default.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'base', fontFamily: getComputedStyle(document.body).fontFamily, // 要给真实字体，不然量字宽量错、字被截掉
        themeVariables: { background: '#F5F5F8', primaryColor: '#FFFFFF', primaryTextColor: '#16181D', primaryBorderColor: '#C9B8F7', lineColor: '#8A93A6', edgeLabelBackground: '#F5F5F8', fontSize: '15px' } });
      return m.default;
    });
    const { svg } = await (await mermaid).render('ls-flow-' + ++seq, src);
    box.innerHTML = svg;
  } catch {
    mermaid = null; // 下次再试
    box.replaceChildren(el('p', '流程图没画出来（可能没联网），先看文字版：', { className: 'ls-muted' }), el('pre', src, { className: 'ls-src' }));
  }
}

const sec = (title, ...kids) => { const s = el('section', null, { className: 'ls-sec' }); s.append(el('h3', title), ...kids); return s; };
const paras = t => t.split(/\n\s*\n/).map(p => el('p', p.trim()));
const list = (items, cls) => { const u = el('ul', null, { className: cls }); u.append(...items.map(x => el('li', x))); return u; };
// 跟着做：段落、编号步骤、- 列表（怎么分块见 steps.js）
const steps = t => parseSteps(t).map(b => {
  if (b.type === 'p') return el('p', b.text);
  const o = el(b.type);
  if (b.start > 1) o.start = b.start;
  o.append(...b.items.map(x => el('li', x)));
  return o;
});

export async function render(root, alive, q) {
  if (!document.querySelector('link[href="/lesson.css"]')) document.head.append(el('link', null, { rel: 'stylesheet', href: '/lesson.css' }));
  const box = el('div', null, { className: 'ls' });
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
  head.append(el('span', (l.week ? `第 ${l.week} 周` : (l.topic || '工作台实战')) + (l.done ? ' · 已过关' : ''), { className: 'ls-tag' + (l.done ? ' done' : '') }), el('h2', l.title));
  const flow = el('div', null, { className: 'ls-flow' });
  const judge = sec('你要做的判断', list(l.judge, 'ls-judge'));
  judge.classList.add('key');
  col.append(head, sec('讲给十岁的你', ...paras(l.kid)), sec('流程图', flow),
    sec('AI 替你做了什么', ...paras(l.ai_does)), sec('AI 常在哪跑偏', list(l.drifts, 'ls-drift')), judge);
  if (l.follow) col.append(follow(l));
  else if (l.video) col.append(video(l.video));
  col.append(quiz(l));
  box.replaceChildren(col);
  labs(l).then(s => s && alive() && col.append(s));
  drawFlow(flow, l.flow);
}

// 跟着做：必看的视频（有的话）+ 动手步骤；这课的现成实验统一放在课页最下面的「可选：动手练」
function follow(l) {
  const s = sec('跟着做');
  s.classList.add('do');
  if (l.video) s.append(player(l.video, `▶ 先看这段视频 · ${l.video.title || '从 ' + l.video.start + ' 秒开始'}`));
  s.append(...steps(l.follow));
  return s;
}

// 练习场里 课: 写了这课号的实验；没有就不放这一节
async function labs(l) {
  const mine = (await getJson('/api/practice').catch(() => [])).filter(x => x.lesson === l.id);
  if (!mine.length) return null;
  const s = sec('可选：动手练', el('p', '做不做都不影响过关，做对了算进编码能力', { className: 'ls-muted' }));
  s.append(...mine.map((x, i) => card(x, i, false, { tutor: true })));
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
const qtext = t => t.split(/```\w*\n?/).map((part, k) => k % 2 ? el('pre', part.replace(/\n$/, ''), { className: 'ls-code' }) : el('p', part.trim(), { className: 'ls-q' })).filter(n => n.textContent);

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
    qq.c.forEach((c, k) => {
      const b = el('button', c, { type: 'button', className: 'ls-opt' });
      b.onclick = () => {
        opts.querySelectorAll('button').forEach(x => (x.disabled = true));
        const ok = k === qq.a;
        b.classList.add(ok ? 'ok' : 'bad');
        if (!ok) opts.children[qq.a].classList.add('ok');
        queue.shift();
        if (ok) right.add(i);
        else { if (!firstWrong.has(i)) firstWrong.set(i, k); queue.push(i); }
        const next = el('button', queue.length ? '下一题' : '看结果', { type: 'button', className: 'ls-btn primary' });
        next.onclick = ask;
        after.replaceChildren(el('p', (ok ? '对。' : '不对。') + qq.e, { className: ok ? 'ls-ok' : 'ls-bad' }), next);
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
