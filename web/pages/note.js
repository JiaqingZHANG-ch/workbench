import { el, getJson, postJson, failNote } from '../ui.js';
import { render as md, paint } from '../notemd.js';

// #/note?n=笔记名：在工作台里看一篇复习笔记、看完勾掉这一章（用户 11-30：复习不跳 Obsidian）
// 版面是用户 11-30 从三版里挑的「整页长文」：整页往下滑，左边目录跟着走（DESIGN.md 一屏规矩的例外）；手机上目录变成顶上一排

// 「约束与线性规划｜从零复习 05｜单纯形法…」→「05 · 单纯形法…」
const short = name => {
  const ps = name.split('｜');
  return (ps.length > 1 ? ps.slice(1) : ps).join(' · ').replace(/从零复习 /, '');
};

export async function render(root, alive, q) {
  if (!document.querySelector('link[href="/note.css"]')) { // 等样式到了再画，不然目录先闪一下没排版的样子
    const css = el('link', null, { rel: 'stylesheet', href: '/note.css' });
    document.head.append(css);
    await new Promise(r => { css.onload = css.onerror = r; });
  }
  const name = q.get('n') || '';
  let note, review = [];
  try {
    [note, review] = await Promise.all([getJson('/api/note?n=' + encodeURIComponent(name)), getJson('/api/review').catch(() => [])]);
  } catch (e) {
    if (!alive()) return;
    return root.append(/ 404$/.test(e.message) ? el('p', `没找到笔记「${name}」：可能改了名，或者不在知识库里。`, { className: 'note' }) : failNote('这篇笔记'));
  }
  if (!alive()) return;
  document.title = `${short(note.name)} · 工作台`;
  // 「← 课程」回到这篇所属的那门课（课程页 ?c= 选中它），不是回到默认那门
  const back = document.querySelector('#nav a');
  if (back && note.course) back.href = '#/review?c=' + encodeURIComponent(note.course);

  // 复习清单里挂着这篇的那一章：能在这页勾掉
  let x = null;
  for (const f of review) for (const it of f.items) if (!x && it.link === note.name) x = { it, path: f.path };

  const blocks = md(note.text);
  if (blocks[0]?.tagName === 'H2') blocks.shift(); // 笔记第一行的 # 标题就是这页的标题

  // 按 ## 分节（渲染后是 h3），第一个 ## 前面的导读单独算一节
  const secs = [];
  for (const b of blocks) {
    if (b.tagName === 'H3') secs.push({ title: b.textContent, kids: [b] });
    else { if (!secs.length) secs.push({ title: '这一章讲什么', kids: [] }); secs.at(-1).kids.push(b); }
  }

  const box = el('div', null, { className: 'nt' });
  box.dataset.noI18n = ''; // 笔记是学习内容，不走翻译层
  const art = el('article', null, { className: 'nt-body' });
  const toc = el('nav', null, { className: 'nt-toc', ariaLabel: '这篇的几节' });
  secs.forEach((s, i) => {
    const sec = el('section', null, { id: 'nt-s' + i });
    sec.append(...s.kids);
    art.append(sec);
    const b = el('button', s.title, { type: 'button' });
    b.onclick = () => sec.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
    toc.append(b);
  });

  const head = el('header', null, { className: 'nt-head' });
  head.append(el('h1', short(note.name)));
  const act = el('div', null, { className: 'nt-act' }), st = el('p', '', { className: 'nt-st', role: 'status' });
  // 勾完成的按钮放两处：边栏顶上一个，文末一个（12-01 审核：读完 15 屏还得滚回顶上才能勾）
  const dones = [];
  const doneBtn = () => {
    const done = el('button', null, { type: 'button', className: 'nt-done' });
    dones.push(done);
    done.onclick = async () => {
      const want = !x.it.done;
      dones.forEach(d => { d.disabled = true; });
      const r = await postJson('/api/review/toggle', { path: x.path, line_no: x.it.line_no, text: x.it.text, done: want }).catch(() => null);
      if (!alive()) return;
      dones.forEach(d => { d.disabled = false; });
      if (r && r.ok) { x.it.done = want; st.textContent = want ? '已写入笔记 ✓' : '已撤销'; }
      else st.textContent = r && r.status === 409 ? '复习清单刚被改过，刷新一下再勾' : '没保存成功，再点一次';
      show();
    };
    return done;
  };
  const show = () => dones.forEach(d => { d.textContent = x.it.done ? '已复习 · 撤销' : '复习完了，勾掉这一章'; d.classList.toggle('on', x.it.done); });
  if (x) act.append(doneBtn());
  else act.append(el('small', '这篇不在复习清单里'));
  act.append(st);

  const rail = el('aside', null, { className: 'nt-rail' });
  rail.append(head, toc, act);
  if (x) { const end = el('footer', null, { className: 'nt-end' }); end.append(doneBtn()); art.append(end); show(); }
  box.append(rail, art);
  root.append(box);
  paint(art);

  // 读到哪一节，目录里亮哪一节
  const io = new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) toc.querySelectorAll('button').forEach((b, i) => b.classList.toggle('on', 'nt-s' + i === e.target.id));
  }), { rootMargin: '-15% 0px -75% 0px' });
  art.querySelectorAll('section').forEach(s => io.observe(s));
  toc.firstChild?.classList.add('on');
}
