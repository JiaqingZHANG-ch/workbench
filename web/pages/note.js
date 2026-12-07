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

  // 一键渐隐遮罩：遮住「手算一遍」答案列与「考试会怎么问」法语标准答，点哪块揭晓哪块（Sweller 渐隐例题 + 闭卷提取）
  const maskBtn = el('button', '🧠 渐隐遮罩：关', { type: 'button', className: 'nt-mask-btn', ariaPressed: 'false' });
  maskBtn.onclick = () => {
    const on = art.classList.toggle('masked');
    maskBtn.classList.toggle('on', on);
    maskBtn.setAttribute('aria-pressed', String(on));
    maskBtn.textContent = on ? '🧠 渐隐遮罩：开（点遮挡揭晓）' : '🧠 渐隐遮罩：关';
    if (!on) art.querySelectorAll('.peek').forEach(n => n.classList.remove('peek'));
  };
  art.addEventListener('click', e => {
    if (!art.classList.contains('masked')) return;
    const hit = e.target.closest('.nt-table td:not(:first-child), .nt-co.example p');
    if (hit) hit.classList.toggle('peek');
  });
  act.append(maskBtn, st);

  // 文末 S-F-R-I-D 互动实训台（挂进左侧目录，一键直达）
  const trainSec = buildTrainer(note);
  trainSec.id = 'nt-s' + secs.length;
  art.append(trainSec);
  const tb = el('button', '⚡ S-F-R-I-D 实训台', { type: 'button', className: 'nt-toc-train' });
  tb.onclick = () => trainSec.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  toc.append(tb);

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

function buildTrainer(note) {
  const sec = el('section', null, { className: 'nt-train' });
  sec.append(
    el('h3', '⚡ S-F-R-I-D 深度实训台'),
    el('p', '看完别直接划走：选一种模式闭卷动手推演一遍，再让 AI 考官逐条批改并润色考卷法语。', { className: 'nt-tr-sub' }),
  );
  const modes = [
    { id: 'faded', label: '📐 渐隐手推题', desc: '给第 1 步示范，你补全核心推导' },
    { id: 'exam', label: '🇫🇷 考官闭卷抽查', desc: '法国 M2 笔试原味简答与推导' },
    { id: 'interleave', label: '🔀 跨章混考变式', desc: '混入同课其他章，先判别方法再解' },
  ];
  const bar = el('div', null, { className: 'nt-tr-modes' });
  const stage = el('div', null, { className: 'nt-tr-stage' });
  const modeBtns = [];

  const runMode = async mode => {
    modeBtns.forEach(b => { b.disabled = true; b.classList.toggle('on', b.dataset.mode === mode); });
    stage.replaceChildren(el('p', '考官正在根据这篇笔记出题…', { className: 'nt-tr-busy' }));
    try {
      const r = await fetch('/api/note/train', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: note.name, action: 'generate', mode }),
      });
      const j = await r.json().catch(() => ({ ok: false, why: '出题失败，请重试' }));
      if (!r.ok || !j.ok) {
        stage.replaceChildren(el('p', j.why || j.detail || '出题失败，请稍后重试', { className: 'nt-tr-err' }));
        return;
      }
      renderProblem(stage, note.name, mode, j);
    } catch {
      stage.replaceChildren(el('p', '网络异常，请重试', { className: 'nt-tr-err' }));
    } finally {
      modeBtns.forEach(b => { b.disabled = false; });
    }
  };

  modes.forEach(m => {
    const b = el('button', null, { type: 'button', className: 'nt-tr-mbtn' });
    b.dataset.mode = m.id;
    b.append(el('b', m.label), el('small', m.desc));
    b.onclick = () => runMode(m.id);
    modeBtns.push(b);
    bar.append(b);
  });
  sec.append(bar, stage);
  return sec;
}

function renderProblem(stage, noteName, mode, prob) {
  const card = el('div', null, { className: 'nt-tr-card' });
  if (prob.title) card.append(el('h4', prob.title));
  if (prob.question_fr) card.append(el('p', prob.question_fr, { className: 'nt-tr-fr', lang: 'fr' }));
  if (prob.setup) {
    const s = el('div', null, { className: 'nt-tr-box' });
    s.append(el('small', '已给条件 / 第 1 步示范'), el('p', prob.setup));
    card.append(s);
  }
  if (prob.task) card.append(el('p', '你的任务：' + prob.task, { className: 'nt-tr-task' }));
  if (prob.hint) {
    const h = el('details', null, { className: 'nt-tr-det' });
    h.append(el('summary', '💡 卡住看一步提示'), el('p', prob.hint));
    card.append(h);
  }

  const ta = el('textarea', '', {
    className: 'nt-tr-ta', rows: 5,
    placeholder: '写下你的完整推导步骤、判断依据，尽量附上 1–3 句可写上考卷的法语回答（Ctrl+Enter 提交）…',
  });
  const submitBtn = el('button', '交给 AI 考官批改', { type: 'button', className: 'nt-tr-go' });
  const fb = el('div', null, { className: 'nt-tr-fb' });
  const refDet = el('details', null, { className: 'nt-tr-det ref' });
  refDet.append(el('summary', '查看完整参考解答（建议先自己写一轮）'), el('p', prob.model_answer || ''));
  const history = [];

  const doGrade = async () => {
    const answer = ta.value.trim();
    if (!answer) { ta.focus(); return; }
    submitBtn.disabled = true;
    submitBtn.textContent = '考官批改中…';
    try {
      const r = await fetch('/api/note/train', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: noteName, action: 'grade', mode, problem: prob, answer, history }),
      });
      const j = await r.json().catch(() => ({ ok: false, why: '批改失败' }));
      fb.replaceChildren();
      if (!r.ok || !j.ok) {
        fb.append(el('p', j.why || j.detail || '考官连不上，已展开参考解答供自查。', { className: 'nt-tr-err' }));
        refDet.open = true;
        return;
      }
      history.push({ answer, critique: j.critique });
      fb.append(el('span', j.passed ? '通过 ✓ 考官认可' : '还有缺口 · 针对追问再改一轮', { className: 'nt-tr-badge ' + (j.passed ? 'ok' : 'bad') }));
      const ul = el('ul', null, { className: 'nt-tr-rubric' });
      (j.hits || []).forEach(x => ul.append(el('li', '✓ ' + x, { className: 'hit' })));
      (j.misses || []).forEach(x => ul.append(el('li', '× ' + x, { className: 'miss' })));
      if (ul.children.length) fb.append(ul);
      if (j.critique) fb.append(el('p', j.critique, { className: 'nt-tr-crit' }));
      if (j.followup) fb.append(el('p', (j.passed ? '延伸变式：' : '考官追问：') + j.followup, { className: 'nt-tr-follow' }));
      if (j.french_polish) {
        const fp = el('div', null, { className: 'nt-tr-polish' });
        fp.append(el('small', '🇫🇷 可直接写上考卷的标准法语'), el('p', j.french_polish, { lang: 'fr' }));
        fb.append(fp);
      }
      if (j.passed) refDet.open = true;
    } catch {
      fb.replaceChildren(el('p', '网络异常，已展开参考解答供自查。', { className: 'nt-tr-err' }));
      refDet.open = true;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = history.length ? '补充后再次批改' : '交给 AI 考官批改';
    }
  };

  submitBtn.onclick = doGrade;
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); doGrade(); } });
  card.append(ta, submitBtn, fb, refDet);
  stage.replaceChildren(card);
}
