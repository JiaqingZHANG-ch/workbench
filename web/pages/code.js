import { el, getJson, postJson, failNote } from '../ui.js';
import { player, quiz, routeNext } from './lesson.js';
import { card } from '../practice-card.js';

// #/code 编码课（用户 11-27）：#/code 是整张路线图（11-28），#/code?lv=2 是一级的课，#/code?lv=1&id=py02 是一课：
// 视频 → 讲给十五岁的你 → 电脑一步步怎么跑 → 常见的错 → 法语关键词 → 先猜后看 → 三个实验（红了 AI 老师带着改）
// 整页不做自动翻译：讲解是中文，关键名词括号里已经写了法语（用户 11-27）

// 讲解里的 Markdown：### 小标题、表格、```代码块、- / 1. 列表、> 引用、`行内代码`、**加粗**。只造元素，不塞 HTML
function inline(t) {
  const out = [];
  let last = 0;
  for (const m of t.matchAll(/`([^`]+)`|\*\*([^*]+)\*\*/g)) {
    out.push(t.slice(last, m.index), m[1] != null ? el('code', m[1]) : el('b', m[2]));
    last = m.index + m[0].length;
  }
  out.push(t.slice(last));
  return out.filter(x => x !== '');
}
const node = (tag, t) => { const n = el(tag); n.append(...inline(t)); return n; };
const LIST = /^\s*([-*]|\d+\.) /, SPECIAL = /^(```|#{2,4} |\||>|\s*([-*]|\d+\.) )/;

function table(rows) {
  const cells = r => r.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
  const t = el('table', null, { className: 'kc-table' });
  rows.filter(r => !/^\|[\s:|-]+$/.test(r.trim())).forEach((r, k) => {
    const tr = el('tr');
    tr.append(...cells(r).map(c => node(k ? 'td' : 'th', c)));
    t.append(tr);
  });
  const w = el('div', null, { className: 'kc-tw' });
  w.append(t);
  return w;
}

export function md(text) {
  const out = [], lines = text.split('\n');
  for (let i = 0; i < lines.length;) {
    const ln = lines[i];
    if (!ln.trim()) { i++; continue; }
    if (ln.startsWith('```')) {
      const fence = ln.match(/^`+/)[0], buf = []; // ```` 开头的块里可以再放 ```，要等同样长的一行反引号才收
      while (++i < lines.length && !(lines[i].startsWith(fence) && /^`+\s*$/.test(lines[i]))) buf.push(lines[i]);
      i++;
      out.push(el('pre', buf.join('\n'), { className: 'ls-code' }));
    } else if (/^#{2,4} /.test(ln)) {
      out.push(node('h4', ln.replace(/^#+ /, '')));
      i++;
    } else if (ln.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++]);
      out.push(table(rows));
    } else if (ln.startsWith('>')) {
      const q = el('blockquote', null, { className: 'kc-note' });
      while (i < lines.length && lines[i].startsWith('>')) q.append(node('p', lines[i++].replace(/^>\s?(\[!\w+\]\s*)?/, '')));
      out.push(q);
    } else if (LIST.test(ln)) {
      const ol = /^\s*\d/.test(ln), l = el(ol ? 'ol' : 'ul', null, { className: 'kc-list' });
      while (i < lines.length && LIST.test(lines[i])) l.append(node('li', lines[i++].replace(LIST, '')));
      out.push(l);
    } else {
      const buf = [];
      while (i < lines.length && lines[i].trim() && !SPECIAL.test(lines[i])) buf.push(lines[i++].trim());
      out.push(node('p', buf.join('')));
    }
  }
  return out.filter(n => n.textContent.trim() || n.tagName === 'PRE');
}

const sec = (title, ...kids) => { const s = el('section', null, { className: 'ls-sec' }); s.append(el('h3', title), ...kids); return s; };
const bullets = (items, cls) => { const u = el('ul', null, { className: cls }); u.append(...items.map(x => node('li', x))); return u; };
const num = id => +id.replace(/\D/g, '');

// 和上课页同一套流程栏（lesson.css，用户 12-12：AI 学习各页都照上课页排）：窄屏标题下一行胶囊，宽屏右栏竖排，CSS 按宽度只露一处。
// 每项 {t, sub, done, href 或 go}；mark(k) 亮第 k 项
export function rail(title, items) {
  const bar = el('nav', null, { className: 'ls-loop', ariaLabel: title });
  const side = el('aside', null, { className: 'ls-side ls-rail', ariaLabel: title });
  const list = el('ol', null, { className: 'ls-steps' });
  side.append(el('p', title, { className: 'ls-side-hd' }), list);
  const pairs = items.map((x, i) => {
    const mk = cls => {
      const b = el(x.href ? 'a' : 'button', null, x.href ? { href: x.href } : { type: 'button' });
      b.className = cls + (x.done ? ' done' : '');
      if (x.go) b.onclick = x.go;
      return b;
    };
    const a = mk('ls-loop-step'), b = mk('ls-step');
    a.append(el('i', String(i + 1)), el('span', x.t));
    b.append(el('i', String(i + 1)), el('b', x.t));
    if (x.sub) b.append(el('small', x.sub));
    const li = el('li');
    li.append(b);
    bar.append(a);
    list.append(li);
    return [a, b];
  });
  const mark = k => {
    pairs.forEach((p, i) => p.forEach(x => (i === k ? x.setAttribute('aria-current', 'step') : x.removeAttribute('aria-current'))));
    requestAnimationFrame(() => { if (pairs[k]) bar.scrollLeft = pairs[k][0].offsetLeft - pairs[0][0].offsetLeft - 24; }); // 手机上亮的那颗胶囊滚进来（量差值，不动整页）
  };
  return { bar, side, mark };
}
// 白纸 + 右栏装进 .ls-lesson（宽屏两栏）
const page = (col, side) => { const p = el('div', null, { className: 'ls-lesson' }); p.append(col, side); return p; };
const STATUS = { new: ['○', '没开始'], quiz: ['▶', '先猜后看过了'], passed: ['✓', '过关'] };

// 一课的链接带上级号，顶栏「返回」才能回到这一级（app.js）
export const lessonHref = x => `#/code?lv=${num(x.level)}&id=${encodeURIComponent(x.id)}`;
const levelHref = n => '#/code?lv=' + n;
// 路线分三段（用户 11-28）：前五级对着数据分析项目要用的代码，再练面试题，最后按岗位往上爬
const STAGE = n => n <= 5 ? ['数据项目线', 'stock'] : n <= 7 ? ['面试题型', 'job'] : ['AI 岗位线', 'ai'];
const total = v => v.lessons.length || v.planned.length;
const state = v => !v.lessons.length ? 'soon' : v.n_passed === v.lessons.length ? 'done' : 'open';

export async function render(root, alive, q) {
  if (!document.querySelector('link[href="/lesson.css"]')) { // 等样式到了再画：列表框要先有高度，才滚得到正在学的那一项
    const css = el('link', null, { rel: 'stylesheet', href: '/lesson.css' });
    document.head.append(css);
    await new Promise(r => { css.onload = css.onerror = r; });
  }
  const id = q.get('id'), lv = q.get('lv');
  // 路线图和一级：一屏（11-29），列表在自己框里滚；一课：整页往下滑，不再塞进小框（用户 11-30）
  const box = el('div', null, { className: 'ls kc' + (id ? '' : ' fit') });
  if (id || lv) box.dataset.noI18n = '';  // 课和级的正文是学习内容，不翻；路线图那页的界面字照常翻（11-28 体检）
  root.append(box);
  return id ? one(box, alive, id, q.get('ex')) : lv ? level(box, alive, +lv) : roadmap(box, alive);
}

const bar = (done, all) => {
  const b = el('span', null, { className: 'kc-bar' });
  const i = el('i');
  i.style.width = (all ? Math.round(done / all * 100) : 0) + '%';
  b.append(i);
  return b;
};

async function loadLevels(box, alive) {
  try { const v = await getJson('/api/code/levels'); return alive() ? v : null; } catch {
    if (alive()) box.replaceChildren(failNote('编码课'));
    return null;
  }
}

function redoNote(lv) {
  const redo = lv.flatMap(v => v.lessons).filter(x => x.redo);
  if (!redo.length) return [];
  const p = el('p', '有实验该重写了（看过答案满 3 天）：', { className: 'px-redo' });
  redo.forEach(x => p.append(el('a', `第 ${num(x.id)} 课 ${x.title}`, { href: lessonHref(x) }), ' '));
  return [p];
}
// 宽屏同一份「该重写」放右栏，一课一行（正文里那条长段落 CSS 藏掉，给列表腾高度）
function redoSide(lv) {
  const redo = lv.flatMap(v => v.lessons).filter(x => x.redo);
  if (!redo.length) return [];
  const d = el('div', null, { className: 'kc-redo' });
  d.append(el('p', '该重写的实验', { className: 'ls-side-hd' }), ...redo.map(x => el('a', `第 ${num(x.id)} 课 ${x.title}`, { href: lessonHref(x) })));
  return [d];
}

// #/code：整张路线图。上面是「接着学」，下面一级一张卡片，点进去看这一级的课
async function roadmap(box, alive) {
  const lv = await loadLevels(box, alive);
  if (!lv) return;
  const col = el('div', null, { className: 'ls-col kc-wide' });
  const all = lv.flatMap(v => v.lessons), passed = all.filter(x => x.status === 'passed').length;
  const nowL = lv.find(v => state(v) === 'open') || lv.find(v => state(v) === 'soon');
  const doneLv = lv.filter(v => state(v) === 'done').length;

  const hero = el('header', null, { className: 'kc-hero' });
  const txt = el('div');
  txt.append(el('span', 'Python 编码路线', { className: 'kc-eyebrow' }), el('h2', `${lv.length} 级，从第一行代码到手写 attention`),
    el('p', '前五级练的是数据分析项目里真用到的代码，接着是笔试题型，最后按 AI 岗位往上爬。一级学完再开下一级。', { className: 'ls-muted' }));
  const stats = el('div', null, { className: 'kc-stats' });
  const stat = (b, s) => { const d = el('div'); d.append(el('b', b), el('small', s)); return d; };
  stats.append(stat(`${doneLv}/${lv.length}`, '级学完'), stat(`${passed}/${all.length}`, '课过关'), stat(nowL ? `第 ${nowL.n} 级` : '—', '正在学'));
  hero.append(txt, stats);
  col.append(hero, ...redoNote(lv));

  // 只有路线的下一步正好是编码课才显示，免得出现第二个「下一步」
  const nx = await getJson('/api/route').then(r => r.next).catch(() => null);
  if (!alive()) return;
  if (nx && nx.kind === 'code') {
    const go = el('a', null, { href: nx.href, className: 'kc-next' });
    const t = el('span');
    t.append(el('small', '接着学'), el('b', nx.title));
    go.append(t, el('em', '开始 →'));
    col.append(go);
  }

  const path = el('ol', null, { className: 'kc-path' });
  path.dataset.scrollOk = '';
  let stage = null;
  for (const v of lv) {
    const [sname, skey] = STAGE(v.n);
    if (sname !== stage) path.append(el('li', (stage = sname), { className: 'kc-stage ' + skey }));
    const st = state(v), li = el('li', null, { className: `kc-lv ${st}${v === nowL ? ' now' : ''}` });
    const a = el('a', null, { href: levelHref(v.n) });
    const dot = el('i', st === 'done' ? '✓' : String(v.n));
    const body = el('span', null, { className: 'kc-lv-b' });
    const top = el('span', null, { className: 'kc-lv-t' });
    top.append(el('small', `第 ${v.n} 级`), el('em', st === 'soon' ? `${total(v)} 课 · 还没开课` : `${v.n_passed}/${v.lessons.length} 课过关`));
    body.append(top, el('b', v.title || v.id), el('span', v.about, { className: 'kc-lv-a' }));
    if (st !== 'soon') body.append(bar(v.n_passed, v.lessons.length));
    a.append(dot, body);
    li.append(a);
    path.append(li);
  }
  col.append(path);
  // 右栏：三段路线，点了路线框滚到那一段，滚到哪段亮哪段
  const heads = [...path.querySelectorAll('.kc-stage')], names = heads.map(h => h.textContent);
  const r = rail('三段路线', names.map((t, i) => {
    const in_ = lv.filter(v => STAGE(v.n)[0] === t), d = in_.filter(v => state(v) === 'done').length;
    return {
      t, sub: `第 ${in_[0].n}–${in_.at(-1).n} 级 · ${d}/${in_.length} 级学完`, done: d === in_.length,
      go: () => path.scrollTo({ top: heads[i].offsetTop - 8, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }),
    };
  }));
  const spy = () => r.mark(Math.max(0, heads.findLastIndex(h => h.offsetTop - 40 <= path.scrollTop)));
  path.addEventListener('scroll', spy, { passive: true });
  box.replaceChildren(page(col, r.side));
  reveal(path, path.querySelector('.now'), 24); // 露出上一级的一角，看得出上面还有
  r.side.append(...redoSide(lv));
  spy();
}

// 框里滚的列表：一打开就把正在学的那一项滚到上面，不用自己找（列表框是 position:relative，offsetTop 量的是框里的位置）
const reveal = (list, item, gap = 8) => { if (item) list.scrollTop = item.offsetTop - gap; };

// 手机上左右滑的几张卡，下面一排点跟着亮（电脑上点藏掉，卡并排）
function swipe(row) {
  const dots = el('span', null, { className: 'kc-dots', ariaHidden: 'true' });
  dots.append(...[...row.children].map(() => el('i')));
  const paint = () => {
    const w = row.scrollWidth / row.children.length, k = w ? Math.round(row.scrollLeft / w) : 0; // 还没进页面时宽是 0
    [...dots.children].forEach((d, i) => d.classList.toggle('on', i === k));
  };
  row.addEventListener('scroll', paint, { passive: true });
  paint();
  return dots;
}

// #/code?lv=2：一级。学完能做到什么、和数据项目的关系、这一级的课（还没出的只列标题）
async function level(box, alive, n) {
  const lv = await loadLevels(box, alive);
  if (!lv) return;
  const k = lv.findIndex(v => v.n === n), v = lv[k];
  const col = el('div', null, { className: 'ls-col' });
  if (!v) {
    col.append(el('p', `没有第 ${n} 级。`, { className: 'ls-err' }), el('a', '← 回路线图', { href: '#/code', className: 'ls-btn' }));
    return box.replaceChildren(col);
  }
  const st = state(v), head = el('header', null, { className: 'ls-head kc-lvhead' });
  head.append(el('span', `第 ${v.n} 级 · ${STAGE(v.n)[0]}` + (st === 'done' ? ' · 学完了' : ''), { className: 'ls-tag kc-tag' + (st === 'done' ? ' done' : '') }),
    el('h2', v.title || v.id), el('p', v.about, { className: 'kc-lead' }));
  if (st !== 'soon') {
    const pr = el('div', null, { className: 'kc-prog' });
    pr.append(el('span', `${v.n_passed}/${v.lessons.length} 课过关`), bar(v.n_passed, v.lessons.length));
    head.append(pr);
  }
  col.append(head);
  const box2 = el('div', null, { className: 'kc-why' });
  const why = (t, d) => { if (!d) return; const x = el('div'); x.append(el('small', t), node('p', d)); box2.append(x); };
  why('学完能做到', v.goal);
  why('和数据项目的关系', v.project);
  if (box2.children.length) col.append(box2, swipe(box2));
  col.append(...redoNote([v]));

  const list = el('div', null, { className: 'kc-lessons' });
  list.dataset.scrollOk = '';
  if (v.lessons.length) {
    for (const x of v.lessons) {
      const [mark, word] = STATUS[x.status] || STATUS.new;
      const a = el('a', null, { href: lessonHref(x), className: 'kc-item ' + x.status });
      const txt = el('span');
      txt.append(el('b', `第 ${num(x.id)} 课 ${x.title}`), el('small', x.about || ''));
      a.append(el('i', mark, { title: word }), txt, el('em', (x.redo ? '该重写 · ' : '') + (x.n_exp ? `实验 ${x.n_done}/${x.n_exp}` : word)));
      list.append(a);
    }
  } else {
    list.append(el('p', '这一级的课还没出。上一级学得差不多时，在 Claude 里说「备编码课第 ' + v.n + ' 级」，照下面的顺序出。', { className: 'ls-muted' }));
    v.planned.forEach((t, i) => {
      const d = el('div', null, { className: 'kc-item soon' });
      const txt = el('span');
      txt.append(el('b', `${i + 1}. ${t}`));
      d.append(el('i', '·'), txt, el('em', '还没出'));
      list.append(d);
    });
  }
  col.append(list);

  const nav = el('nav', null, { className: 'kc-lvnav' });
  nav.append(lv[k - 1] ? el('a', `← 第 ${lv[k - 1].n} 级`, { href: levelHref(lv[k - 1].n), className: 'ls-btn' }) : el('a', '← 路线图', { href: '#/code', className: 'ls-btn' }),
    lv[k + 1] ? el('a', `第 ${lv[k + 1].n} 级 →`, { href: levelHref(lv[k + 1].n), className: 'ls-btn' }) : el('span'));
  col.append(nav);
  // 右栏：整条路线的各级，点了换级
  const r = rail('编码路线', lv.map(x => ({
    t: x.title || x.id, href: levelHref(x.n), done: state(x) === 'done',
    sub: state(x) === 'soon' ? `第 ${x.n} 级 · 还没开课` : `第 ${x.n} 级 · ${x.n_passed}/${x.lessons.length} 课`,
  })));
  r.mark(k);
  r.side.append(...redoSide([v]));
  box.replaceChildren(page(col, r.side));
  r.side.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' });
  reveal(list, list.querySelector('.kc-item:not(.passed)'));
}

async function one(box, alive, id, ex) {
  let l;
  try {
    const r = await fetch('/api/code/' + encodeURIComponent(id));
    l = await r.json();
    if (!r.ok) throw new Error(l.detail || r.status);
  } catch (e) {
    if (!alive()) return;
    const col = el('div', null, { className: 'ls-col' });
    col.append(el('p', e.message, { className: 'ls-err' }), el('a', '← 回路线图', { href: '#/code', className: 'ls-btn' }));
    return box.replaceChildren(col);
  }
  if (!alive()) return;
  let k = 0;
  const secs = [];
  const n = t => '①②③④⑤⑥⑦⑧'[k++] + ' ' + t;

  const col = el('div', null, { className: 'ls-col' });
  const head = el('header', null, { className: 'ls-head' });
  const tag = el('span', null, { className: 'ls-tag' });
  const paint = st => { tag.textContent = `${l.level} · 第 ${num(id)} 课` + (st === 'passed' ? ' · 已过关' : ''); tag.classList.toggle('done', st === 'passed'); };
  paint(l.status);
  head.append(tag, el('h2', l.title));
  col.append(head);

  if (l.video) {
    const t = l.video.start, two = n => String(n).padStart(2, '0'), at = (t >= 3600 ? `${Math.floor(t / 3600)}:${two(Math.floor(t / 60) % 60)}` : Math.floor(t / 60)) + ':' + two(t % 60);
    secs.push(sec(n('先看视频'), player(l.video, `▶ ${l.video.title || '看视频'}（从 ${at} 开始）`),
      el('p', '英文视频，可以打开字幕。没全听懂没关系，后面几步会一点一点讲。', { className: 'ls-muted' })));
  }
  secs.push(sec(n('讲给十五岁的你'), ...md(l.teach)), sec(n('电脑一步步怎么跑'), ...md(l.trace)),
    sec(n('常见的错'), bullets(l.errors, 'ls-drift')), sec(n('法语关键词'), bullets(l.words, 'kc-words')));

  const progress = body => postJson(`/api/code/${encodeURIComponent(id)}/progress`, body).then(async r => {
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || '没记上，等一下再试');
    paint(j.status);
    return j.status;
  });
  const left = () => l.exps.filter(x => !x.done).length;
  secs.push(quiz(l, {
    title: n('先猜后看'),
    back: () => routeNext(id),
    pass: async wrong => (await progress({ quiz: true, wrong })) === 'passed'
      ? '全对，这一课过关了，已记进学习记录。'
      : `全对。接着做下面的实验，还差 ${left()} 个，都做对一次这课就过关。`,
  }));

  const labs = sec(n('动手实验'));
  labs.append(el('p', '三个实验由易到难：先改一处，再补半句，最后从空白写。点「打开」在电脑上改文件，保存后点「检查」。没过的话，老师会先问你一个问题，第二次指到哪一行，第三次给半截写法。', { className: 'ls-muted' }));
  if (!l.exps.length) labs.append(el('p', '这课的实验还在准备。', { className: 'ls-muted' }));
  const first = l.exps.find(x => x.id === ex) || l.exps.find(x => !x.done || x.redo);
  const onGreen = () => progress({}).then(st => {
    if (st === 'passed' && !labs.querySelector('.kc-passed')) labs.append(el('p', '这一课过关了，已记进学习记录。', { className: 'ls-ok kc-passed' }));
  }).catch(() => {});
  labs.append(...l.exps.map((x, i) => card(x, i, x === first, { tutor: true, onGreen })));
  const go = el('a', '← 学习', { href: '#/learn', className: 'ls-btn' });
  routeNext(id).then(([t, h]) => { go.textContent = t; go.href = h; });
  labs.append(go);
  secs.push(labs);
  col.classList.add('kc-one');
  const pg = pager(secs, l.status === 'new' && !ex ? 0 : secs.length - 1, l.status === 'passed'); // 先猜后看做过了、或从回测卡点「去重写」来的，直接到实验
  head.append(pg.bar);
  col.append(pg.stage, pg.foot);
  box.replaceChildren(page(col, pg.side));
}

// 一课一次只摊开一块（11-29），流程栏点着跳（12-12 换成上课页那套），下面上一步 / 下一步；这一块多长整页就多长（11-30）
function pager(secs, start, passed) {
  const name = s => s.querySelector('h3').textContent.replace(/^\S+ /, '');
  const r = rail('这一课', secs.map((s, i) => ({ t: name(s), done: passed, go: () => show(i) })));
  const stage = el('div', null, { className: 'kc-pane' });
  stage.append(...secs);
  const prev = el('button', '←', { type: 'button', className: 'ls-btn', ariaLabel: '上一步' });
  prev.append(el('span', ' 上一步')); // 手机上只留箭头，右下角让给对话按钮
  const next = el('button', null, { type: 'button', className: 'ls-btn primary' });
  const foot = el('nav', null, { className: 'kc-foot' });
  foot.append(prev, next);
  let cur = start;
  const show = i => {
    // 切走的那一块里视频还在放就停掉：<video> 暂停，嵌入的播放器重设地址（跨域 iframe 没别的办法停）
    if (cur !== i && secs[cur]) {
      secs[cur].querySelectorAll('video').forEach(v => v.pause());
      secs[cur].querySelectorAll('iframe').forEach(f => { f.src = f.src; });
    }
    cur = i;
    secs.forEach((s, k) => (s.hidden = k !== i));
    r.mark(i);
    prev.disabled = !i;
    next.hidden = i === secs.length - 1;
    if (!next.hidden) next.textContent = `下一步：${name(secs[i + 1])} →`;
    if (stage.getBoundingClientRect().top < 0) stage.closest('.ls-col').scrollIntoView({ block: 'start' }); // 从长的一块底下点「下一步」：回到这一课开头
  };
  prev.onclick = () => show(cur - 1);
  next.onclick = () => show(cur + 1);
  show(start);
  return { bar: r.bar, side: r.side, stage, foot };
}
