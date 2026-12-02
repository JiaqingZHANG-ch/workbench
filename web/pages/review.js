import { el, shown, tidy, getJson, postJson, failNote } from '../ui.js';
import { every, live, retryLater } from '../app.js';
import { ico } from '../cards.js';

// 课程页 #/review（12-02 用户定：左右一一对应；12-09 改版：去掉深青大头部，整页只剩一个焦点「下一章 + 开始复习」）：
// 电脑：左边课程清单（课名 · 权重条 · 进度，表头写最近一场考试），右边一张白卡就是选中的那一门：
//   课名和考试倒计时 → 下一章大标题 + 开始复习 → 一章一格的进度条 → 全部章节（能勾、能打开笔记）→ 没弄懂的问题。
// 手机：顶上一排左右滑的课程条，点哪门下面就换成哪门，不弹抽屉。
// 12-02 起学习地图并进复习清单拿掉了：一门课只有一份章节清单（复习进度.md），一章一篇从零复习笔记，勾写回笔记。
// 用户 11-30：课程和学习是用来学的，中文写、关键词后面标法语，整页不走翻译层（data-no-i18n）。

const label = t => tidy(shown(t)).replace(/`/g, ''); // 只用于显示：去掉 Markdown 行内代码的反引号
const NS = 'http://www.w3.org/2000/svg';
// 每门课一个小图形，按课名里的词挑，先中先用
const GLYPH = [
  [/并行|分布式|操作系统/, '<path d="M4 7h12M4 12h16M4 17h10"/><path d="m14 5 2 2-2 2M18 10l2 2-2 2M12 15l2 2-2 2"/>'],
  [/规划|优化|代数/, '<path d="M4 20 20 4M4 14l6-6M10 20l10-10"/><circle cx="15" cy="15" r="1.6"/>'],
  [/协作|经济/, '<path d="M4 19V5M4 19h16"/><path d="m7 15 4-4 3 3 5-6"/>'],
  [/深度学习|神经/, '<circle cx="5" cy="7" r="1.6"/><circle cx="5" cy="17" r="1.6"/><circle cx="12" cy="5" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="12" cy="19" r="1.6"/><circle cx="19" cy="12" r="1.6"/><path d="m6.5 7.5 4 4M6.5 16.5l4-4M6.5 7 10.5 5M6.5 17l4 2M13.5 5.5l4 5.5M13.5 12h4M13.5 18.5l4-5.5"/>'],
  [/挖掘|数据/, '<circle cx="6" cy="6" r="2"/><circle cx="18" cy="8" r="2"/><circle cx="9" cy="18" r="2"/><circle cx="17" cy="17" r="2"/><path d="m8 6.6 8 1M7 8l1.6 8M11 18l4-.6M18 10l-.6 5"/>'],
  [/识别|分类/, '<circle cx="8" cy="8" r="3.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/><path d="m16 4 3.5 6h-7z"/>'],
  [/影像|医|健康/, '<circle cx="12" cy="12" r="8"/><path d="M12 8v8M8 12h8"/>'],
  [/图像|视觉/, '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="m4 16 5-5 4 4 2-2 5 5"/><circle cx="15" cy="9" r="1.5"/>'],
  [/信号/, '<path d="M2 12c2-6 4-6 6 0s4 6 6 0 4-6 6 0"/>'],
  [/统计|概率/, '<path d="M3 19h18"/><path d="M4 19c3 0 4-12 8-12s5 12 8 12"/>'],
  [/基因|生物/, '<path d="M8 3c0 6 8 6 8 12s-8 6-8 6M16 3c0 6-8 6-8 12"/><path d="M9 7h6M9 17h6M10 12h4"/>'],
  [/项目|实验/, '<path d="M3 12h4l2-5 3 10 2-7 2 2h5"/>'],
];
function svg(inner, cls, box = 24) {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', `0 0 ${box} ${box}`);
  s.setAttribute('class', cls);
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = inner;
  return s;
}
const glyph = (name, cls = 'cv-g') => svg(GLYPH.find(([re]) => re.test(name))?.[1] || '<circle cx="12" cy="12" r="7"/>', cls);
const NOTE_ICON = '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h4"/>';
// 中文 + 后面一个小号法语词（复习单词用）
const kw = (zh, fr, tag = 'span') => { const e = el(tag, zh); e.append(el('i', fr, { className: 'fr', lang: 'fr' })); return e; };
const frac = c => (c.total ? c.done / c.total : 0);
const noteHref = n => '#/note?n=' + encodeURIComponent(n); // 复习笔记在工作台里看（pages/note.js）
const pct = c => Math.round(frac(c) * 100);
const nextOf = c => c.items.find(x => !x.it.done);
const soon = d => d != null && d >= 0 && d <= 7;
// 考试倒计时：天数单独一个 <b>，排得比字大
function exam(d) {
  const e = el('p', null, { className: 'cv-exam' + (soon(d) ? ' soon' : '') + (d == null || d < 0 ? ' none' : '') });
  if (d == null) e.textContent = '考试日期还没填';
  else if (d < 0) e.textContent = '已考完';
  else if (d === 0) e.append(el('b', '今天'), '考试');
  else e.append('还有', el('b', String(d)), '天考试');
  return e;
}
const unit = c => (c.project ? '件' : '章');
const short = n => n.replace(/^\d{4}-\d{2}-\d{2}｜[^｜]+｜/, ''); // 笔记名去掉「日期｜类型｜」

export async function render(root, alive, q) {
  let data, weights = [], lines = [];
  try {
    // lines 是 AI 学习课的各条线（项目挂了「学习线」时画进度）
    [data, weights, lines] = await Promise.all([getJson('/api/review'), getJson('/api/review/weights').catch(() => []),
      getJson('/api/lessons/catalog').catch(() => [])]);
  } catch (e) {
    data = null;
  }
  if (!alive()) return;
  if (!data) { retryLater(); return root.append(failNote('复习进度')); }

  const hint = el('p', null, { className: 'note cv-hint' }), stage = el('div', null, { className: 'cv fit' });
  hint.dataset.noI18n = stage.dataset.noI18n = '';
  root.append(hint, stage);
  let first = true, saving = 0, pending = false, status = '';
  let sel = q && q.get('c') || null; // 右边显示哪门：null = 按权重自动挑的那门；?c= 能直接打开某一门、刷新还停在这门
  const qs = new Map(), asked = new Set(); // 课名 → 没弄懂的问题（选中时才读）

  // 权重表里的课 + 有清单但表里没写的课；同名几份清单合成一门，每章记住来自哪个文件
  function courses() {
    const files = new Map();
    for (const f of data) files.set(f.name, [...(files.get(f.name) || []), f]);
    const named = new Set(weights.map(w => w.name));
    const extra = [...new Set(data.map(f => f.name))].filter(n => !named.has(n));
    const W = weights.reduce((a, w) => a + w.weight, 0);
    const list = [...weights, ...extra.map(name => ({ name, weight: 0, code: '', where: '', project: false }))].map(w => {
      const fs = files.get(w.name) || [], items = fs.flatMap(f => f.items.map(it => ({ it, path: f.path })));
      const ds = fs.map(f => f.days_left).filter(d => d != null), up = ds.filter(d => d >= 0);
      const fr = (w.code || '').replace(/^[A-Z0-9]+(\s+|$)/, '');
      return {
        name: w.name, w: w.weight, share: W ? Math.round(100 * w.weight / W) : 0, project: w.project, where: w.where,
        fr: /[A-Za-zÀ-ÿ]/.test(fr) && fr !== w.name ? fr : '', has: fs.length > 0, items,
        done: items.filter(x => x.it.done).length, total: items.length,
        days: up.length ? Math.min(...up) : ds.length ? Math.max(...ds) : null,
        note: fs.map(f => f.exam_note).filter(Boolean).join(' '),
        status: fs.map(f => f.status).find(Boolean) || '', step: fs.map(f => f.next_step).find(Boolean) || '',
        line: lines.find(l => fs.some(f => f.line === l.line)), notes: fs.flatMap(f => f.notes || []),
      };
    });
    const days = c => (c.days != null && c.days >= 0 ? c.days : 1e6);
    return list.sort((a, b) => b.w - a.w || days(a) - days(b));
  }
  // 现在复习哪门：有没勾章节的课里权重最高的，一样就取进度少的（sort 稳定，再一样按列表顺序）；项目排在课后面
  const pick = all => all.filter(nextOf).sort((a, b) => a.project - b.project || b.w - a.w || frac(a) - frac(b))[0];
  const here = () => '#/review' + (sel ? '?c=' + encodeURIComponent(sel) : '');
  // 点左边哪门，右边就换成哪门（电脑、手机一样）
  function choose(name) {
    const auto = pick(courses());
    sel = auto && auto.name === name ? null : name;
    history.replaceState(null, '', here()); // 刷新还停在这门，不触发路由
    draw(true);
  }

  // ---------- 保存一勾（同一时间只存一个：文件是整份读改写的，两个并发会丢一个） ----------
  async function toggle(x, want) {
    if (saving) return;
    saving++;
    x.it.done = want; // 先改界面，再存
    status = '';
    draw();
    let res = null;
    try {
      res = await postJson('/api/review/toggle', { path: x.path, line_no: x.it.line_no, text: x.it.text, done: want });
    } catch (e) {}
    if (!alive()) return;
    if (res && res.ok) status = '已写入笔记 ✓';
    else {
      x.it.done = !want; // 没存上：先退回去，再试着重读
      const conflict = res && res.status === 409;
      status = conflict ? '文件刚被改过，已按最新内容刷新，请再勾一次' : '没保存成功，已撤回这一勾';
      if ((await reload()) && !conflict) status = '没保存成功，已按文件里的内容恢复';
      if (!alive()) return;
    }
    saving--;
    draw();
    const s = status;
    setTimeout(() => { if (alive() && status === s && s.endsWith('✓')) { status = ''; showStatus(); } }, 1500);
    if (pending) refresh();
  }

  // ---------- 刷新：正在存的勾先记下，存完再刷；内容一样就不重画 ----------
  async function reload() {
    try {
      data = await getJson('/api/review');
    } catch (e) {
      return false;
    }
    return alive();
  }
  async function refresh() {
    pending = false;
    if (saving) { pending = true; return; }
    const old = JSON.stringify(data, (k, v) => (k === 'next' ? undefined : v)); // next 是后端算的，比较时去掉
    if (!(await reload())) return;
    if (saving) { pending = true; return; }
    if (JSON.stringify(data, (k, v) => (k === 'next' ? undefined : v)) !== old) draw();
  }
  const showStatus = () => {
    hint.textContent = weights.length ? '' : '没读到 课程权重.md，先按有清单的课列出来';
    const s = stage.querySelector('.cv-st');
    if (s) s.textContent = status;
  };

  // ---------- 左边：全部课程（一行一门：图形 · 课名 / 权重条 · 进度 / 权重） ----------
  function rail(all, hot) {
    const box = el('section', null, { className: 'solid cv-rail' });
    // 表头：总的加权进度 + 已复习章节（只算课，项目任务不混进来）+ 最近一场考试
    const listed = all.filter(c => c.total && !c.project), dn = listed.reduce((a, c) => a + c.done, 0), tt = listed.reduce((a, c) => a + c.total, 0);
    const sw = listed.reduce((a, c) => a + c.w, 0), wp = sw ? Math.round(100 * listed.reduce((a, c) => a + c.w * frac(c), 0) / sw) : 0;
    const near = all.filter(c => !c.project && c.days != null && c.days >= 0).sort((a, b) => a.days - b.days)[0];
    const head = el('header', null, { className: 'cv-rh' }), top = el('div');
    const tot = el('span', null, { className: 'cv-tot', title: '按权重算：权重高的课多算，只算有清单的课' });
    tot.append(el('b', wp + '%'), ' 加权进度');
    top.append(kw('全部课程', 'tous les cours', 'h2'), tot);
    head.append(top, el('small', `已复习 ${dn} / ${tt} 章，条越长考试权重越大`),
      el('small', near ? `最近一场考试：${near.name}，${near.days ? `还有 ${near.days} 天` : '就在今天'}` : '考试日期都还没填', { className: 'cv-near' + (near && soon(near.days) ? ' soon' : '') }));
    const ul = el('div', null, { className: 'cv-rows', role: 'listbox', ariaLabel: '选一门课' });
    ul.dataset.scrollOk = ''; // 课会越加越多：放不下时在自己框里滚（DESIGN.md 一屏规矩里的长列表例外）
    const maxW = Math.max(1, ...all.map(c => c.w));
    all.forEach((c, i) => {
      const on = c === hot, b = el('button', null, { type: 'button', className: 'cv-row' + (on ? ' on' : '') + (c.total ? '' : ' off'), role: 'option' });
      b.setAttribute('aria-selected', String(on));
      b.style.setProperty('--i', i);
      const nm = el('b', c.name); // atelier.js 读 b 的第一个文本当课名
      const tag = c.project ? '项目' : c.days != null && c.days >= 0 && c.days <= 14 ? (c.days ? `${c.days} 天后考` : '今天考') : '';
      if (tag) nm.append(el('i', tag, { className: 'cv-tag' + (soon(c.days) ? ' soon' : '') }));
      // 读屏名字以看得见的字开头（axe label-content-name-mismatch），后面再补一句白话
      const pc = c.total ? pct(c) + '%' : '—', wt = c.project ? '' : `权重 ${c.share}%`; // 项目名后面已经有「项目」标签
      b.setAttribute('aria-label', `${c.name}${tag ? ' ' + tag : ''} ${c.total ? pc : ''} ${wt}，${c.total ? `复习了 ${pc}` : c.project ? '项目' : '还没有复习清单'}`.replace(/ +/g, ' '));
      // 横条：长 = 考试权重（项目没有权重就画满），填色 = 已复习
      const bar = el('span', null, { className: 'cv-bar' }), fill = el('i');
      bar.style.setProperty('--k', c.project ? 1 : Math.max(c.w / maxW, .06));
      fill.style.setProperty('--p', frac(c) * 100 + '%');
      bar.append(fill);
      b.append(glyph(c.name), nm, el('span', pc, { className: 'cv-pc' }), bar, el('small', wt, { className: 'cv-wt' }));
      b.onclick = () => choose(c.name);
      ul.append(b);
    });
    box.append(head, ul);
    return box;
  }

  // ---------- 右边：选中的那一门（一张白卡：课名 → 下一章 → 一章一格 → 全部章节 → 问题） ----------
  function course(c, auto) {
    const box = el('section', null, { className: 'solid cv-main' + (c && c.project ? ' proj' : '') });
    if (!c) {
      const none = !data.length, who = el('header', null, { className: 'cv-who' }), t = el('div');
      t.append(el('h1', none ? '还没有复习清单' : '清单全部做完'));
      who.append(t);
      box.append(who, el('p', none ? '在课程文件夹里写好 复习进度.md，这里就会列出章节。' : '每门课的清单都勾完了。', { className: 'cv-empty' }));
      return box;
    }
    const n = nextOf(c), u = unit(c);
    // 第一行：这门课是谁 + 考试倒计时（项目不写考试）+ 不是自动挑的那门时「回到 …」
    const who = el('header', null, { className: 'cv-who' }), t = el('div');
    t.append(el('h1', c.name), el('span', [c.fr, c.project ? '项目' : `占考试权重 ${c.share}%`].filter(Boolean).join('，')));
    who.append(glyph(c.name, 'cv-g cv-gl'), t);
    const side = el('div', null, { className: 'cv-chips' });
    if (!c.project) side.append(exam(c.days));
    if (auto && c !== auto) {
      const back = el('button', null, { type: 'button', className: 'cv-back' });
      back.append(svg('<path d="M15 6l-6 6 6 6"/>', 'cv-g'), el('span', `回到 ${auto.name}`));
      back.onclick = () => choose(auto.name);
      side.append(back);
    }
    who.append(side);

    // 焦点：下一章大标题 + 开始复习（整页唯一的橙色按钮）
    const nx = el('div', null, { className: 'cv-nx' });
    if (n) {
      nx.append(c === auto ? kw('现在复习', 'à réviser') : c.project ? kw('下一件', 'prochaine tâche') : kw('下一章', 'prochain chapitre'), el('b', label(n.it.text)));
      const act = el('div', null, { className: 'cv-act' });
      if (n.it.link) act.append(el('a', '开始复习', { className: 'cv-btn pri', href: noteHref(n.it.link) })); // 在工作台里看笔记，不跳 Obsidian（11-30）
      const mark = el('button', c.project ? '这件做完了' : '标记已复习', { type: 'button', className: 'cv-btn ' + (n.it.link ? '' : 'pri'), disabled: !!saving });
      mark.dataset.k = 'mark';
      mark.onclick = () => toggle(n, true);
      act.append(mark);
      nx.append(act);
    } else nx.append(el('b', !c.total ? (c.has ? '清单还没有章节' : '还没有复习清单') : c.project ? '任务全部做完' : '全部复习完'));

    // 进度：一章一格（勾了 = 青，下一章 = 深色，其余灰），右边写数
    const prog = el('div', null, { className: 'cv-prog' });
    if (c.total) {
      const seg = el('div', null, { className: 'cv-seg', role: 'img', ariaLabel: `${c.done} / ${c.total} ${u}${c.project ? '做完' : '已复习'}` });
      for (const y of c.items) seg.append(el('i', null, { className: y.it.done ? 'on' : y === n ? 'now' : '' }));
      const nb = el('span', null, { className: 'cv-pn' });
      nb.append(el('b', `${c.done} / ${c.total}`), ` ${u}${c.project ? '做完' : '已复习'}，${pct(c)}%`);
      prog.append(seg, nb);
    }
    box.append(who, nx);
    if (c.total) box.append(prog);
    // 项目写状态和下一步，课写老师的考试说明
    for (const [k, v] of [['', c.status || c.note], ['下一步', c.step]]) {
      if (!v) continue;
      const p = el('p', null, { className: 'cv-note' });
      if (k) p.append(el('b', k));
      p.append(v);
      box.append(p);
    }
    if (c.line) { // 挂着的 AI 学习课线：一课一格，点了去上
      const ln = el('div', null, { className: 'cv-line' }), dots = el('div'), ls = c.line.lessons, k = ls.filter(l => l.done).length;
      for (const l of ls) dots.append(el('a', null, { href: '#/lesson?id=' + encodeURIComponent(l.id), className: l.done ? 'on' : '', title: l.title, ariaLabel: `${l.title}${l.done ? '（学过了）' : ''}` }));
      ln.append(el('span', `学习线：${c.line.name}`), el('small', `${k} / ${ls.length} 课`), dots);
      box.append(ln);
    }

    // 全部章节摊开，能勾、能打开笔记；最后是没弄懂的问题
    const card = el('div', null, { className: 'cv-chs' }), h = el('header', null, { className: 'cv-ct' });
    h.append(kw(c.project ? `全部 ${c.total} 件` : `全部 ${c.total} 章`, c.project ? 'toutes les tâches' : 'tous les chapitres', 'h2'), el('p', status, { className: 'cv-st', role: 'status' }));
    card.append(h);
    const lst = el('div', null, { className: 'cv-lst' });
    lst.dataset.scrollOk = ''; // 一门课二三十章：在自己框里滚（长列表例外）
    if (!c.total) lst.append(el('p', (c.has ? '这份清单还没有章节' : '这门还没有复习清单') + (c.where ? `。资料在：${c.where}` : '，在课程文件夹里写好 复习进度.md 就会列出来。'), { className: 'cv-empty' }));
    const grid = el('div', null, { className: 'cv-grid' });
    grid.style.setProperty('--rows', Math.ceil(c.items.length / 2)); // 两栏按列排：左栏前一半，右栏接着往下，和笔记编号顺序一致
    lst.append(grid);
    for (const y of c.items) {
      const row = el('div', null, { className: 'cv-it' + (y.it.done ? ' done' : y === n ? ' now' : '') });
      const lab = el('label'), cb = el('input', null, { type: 'checkbox', checked: y.it.done, disabled: !!saving });
      cb.dataset.k = y.path + ':' + y.it.line_no;
      cb.onchange = () => toggle(y, cb.checked);
      lab.append(cb, el('span', label(y.it.text)));
      row.append(lab);
      if (y.it.link) {
        const a = el('a', null, { className: 'cv-open', href: noteHref(y.it.link), ariaLabel: `${y === n ? '开始复习' : '打开笔记'}：${label(y.it.text)}`, title: '打开笔记' });
        a.append(svg(NOTE_ICON, 'cv-g'));
        if (y === n) a.append(el('span', '开始复习'));
        row.append(a);
      }
      grid.append(row);
    }
    if (c.project && c.notes.length) {
      const nt = el('div', null, { className: 'cv-nts' });
      for (const x of c.notes) nt.append(el('a', short(x), { href: noteHref(x) }));
      lst.append(nt);
    }
    const qa = qs.get(c.name) || [];
    if (qa.length) {
      const qh = el('h3', null, { className: 'cv-qh' });
      qh.append(ico('flag'), kw(`没弄懂的问题 ${qa.length} 个`, 'questions en suspens'));
      lst.append(qh);
      for (const y of qa) {
        const r = el('div', null, { className: 'cv-q' }), tx = el('div');
        tx.append(el('b', y.title), el('small', [y.day, y.note].filter(Boolean).join('，')));
        const ok = el('button', '弄懂了', { type: 'button', className: 'cv-btn sm' });
        ok.onclick = async () => {
          ok.disabled = true;
          const res = await postJson(`/api/log/questions/${y.id}/resolve`, {}).catch(() => null);
          if (res && res.ok) { qs.set(c.name, qa.filter(z => z !== y)); draw(); } else ok.disabled = false;
        };
        r.append(tx, ok);
        lst.append(r);
      }
    }
    card.append(lst);
    box.append(card);
    return box;
  }

  function draw(swap) {
    const all = courses(), auto = pick(all), hot = all.find(c => c.name === sel) || auto;
    const same = stage.dataset.c === hot?.name;
    const sc = same ? stage.querySelector('.cv-lst')?.scrollTop || 0 : 0, rs = stage.querySelector('.cv-rows')?.scrollLeft || 0;
    const fk = document.activeElement?.dataset?.k;
    stage.classList.toggle('still', !first);
    stage.dataset.c = hot?.name || '';
    stage.replaceChildren(rail(all, hot), course(hot, auto));
    const rows = stage.querySelector('.cv-rows');
    if (rows) rows.scrollLeft = rs;
    stage.querySelector('.cv-lst')?.scrollTo(0, sc);
    if (swap) stage.querySelector('.cv-main')?.classList.add('swap');
    // 选中的那门滚进视野（手机课程条 / 电脑长清单）；第一次打开 ?c= 时直接跳到位
    if (swap || first) stage.querySelector('.cv-row.on')?.scrollIntoView({ block: 'nearest', inline: 'center', behavior: first || matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
    if (fk) stage.querySelector(`[data-k="${CSS.escape(fk)}"]`)?.focus();
    showStatus();
    first = false;
    if (hot && !asked.has(hot.name)) loadQs(hot.name);
  }
  async function loadQs(name) {
    asked.add(name);
    const a = await getJson('/api/log/questions?course=' + encodeURIComponent(name)).catch(() => null);
    if (!alive() || !a) return;
    qs.set(name, a);
    if (stage.dataset.c === name && a.length) draw();
  }

  draw();
  live(['review'], refresh);
  live(['log'], () => { const n = stage.dataset.c; if (n) { asked.delete(n); loadQs(n); } });
  every(refresh, 60000); // 断线时的后备；正在存勾时 refresh 自己会等
}
