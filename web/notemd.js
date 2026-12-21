import { el } from './ui.js';
import { drawFlow } from './pages/lesson.js';

// 复习笔记（Obsidian 写法）→ 页面元素。只造元素、不塞 HTML：笔记里的字一律当文字放。
// 认：属性区（跳过）、# 标题、段落、- / 1. 列表、| 表格、``` 代码（mermaid 画图）、$$ 公式、> 引用、
// > [!type]- 标题 callout（可折叠、可套 >>）、![[图片|宽]]、[[双链|别名]]、[文字](网址)、`代码`、**粗**、*斜*、$公式$
// 打开图片和别的笔记：/api/note/file?p=、#/note?n=（后端 api.py）

const KATEX = 'https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/';
let katex = null; // 第一次碰到公式才加载
const IMG = /\.(png|jpe?g|gif|webp|svg|avif)$/i;
export const noteHref = n => '#/note?n=' + encodeURIComponent(n);

function inline(t, opts = {}) {
  const allowWiki = opts.wiki !== false;
  const out = [];
  let last = 0;
  const re = /`([^`]+)`|!\[\[([^\]]+)\]\]|\[\[([^\]]+)\]\]|\[([^\]]+)\]\((https?:[^)\s]+)\)|\*\*(.+?)\*\*|(?<![\w*])\*([^*\s][^*]*?)\*(?!\w)|(?<![\\$\w])\$([^$\s](?:[^$]*?[^$\s])?)\$(?![\w$])/g;
  for (const m of t.matchAll(re)) {
    out.push(t.slice(last, m.index));
    if (m[1] != null) out.push(el('code', m[1]));
    else if (m[2] != null) out.push(allowWiki ? embed(m[2]) : m[0]);
    else if (m[3] != null) out.push(allowWiki ? wiki(m[3]) : m[0]);
    else if (m[4] != null) out.push(el('a', m[4], { href: m[5], target: '_blank', rel: 'noopener' }));
    else if (m[6] != null) { const b = el('b'); b.append(...inline(m[6], opts)); out.push(b); }
    else if (m[7] != null) { const i = el('em'); i.append(...inline(m[7], opts)); out.push(i); }
    else out.push(math(m[8], false));
    last = m.index + m[0].length;
  }
  out.push(t.slice(last));
  return out.filter(x => x !== '');
}
const node = (tag, t, cls, opts) => { const n = el(tag, null, cls ? { className: cls } : null); n.append(...inline(t, opts)); return n; };

function wiki(raw) {
  const [target, alias] = raw.split('|');
  const name = target.split('#')[0].trim();
  const shown = (alias || target).trim();
  if (!name || IMG.test(name) || /\.\w{2,4}$/.test(name)) return el('span', shown, { className: 'nt-wl off' }); // 指向 PDF 这类附件：只显示名字
  return el('a', shown, { className: 'nt-wl', href: noteHref(name) });
}

function embed(raw) {
  const [target, size] = raw.split('|');
  if (!IMG.test(target.trim())) return wiki(raw); // 嵌整篇笔记：给一个链接，不展开
  const img = el('img', null, { className: 'nt-img', src: '/api/note/file?p=' + encodeURIComponent(target.trim()), alt: '', loading: 'lazy', decoding: 'async' });
  if (/^\d+$/.test(size || '')) img.style.width = `min(100%, ${size}px)`;
  img.onerror = () => img.replaceWith(el('span', `（图片没找到：${target.trim()}）`, { className: 'nt-miss' }));
  return img;
}

function math(tex, block) {
  const e = el(block ? 'div' : 'span', tex, { className: block ? 'nt-math blk' : 'nt-math' });
  e.dataset.tex = tex;
  return e;
}

function table(rows, opts) {
  const cells = r => r.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
  const t = el('table', null, { className: 'nt-table' });
  rows.filter(r => !/^\|[\s:|-]+$/.test(r.trim())).forEach((r, k) => {
    const tr = el('tr');
    tr.append(...cells(r).map(c => node(k ? 'td' : 'th', c, null, opts)));
    t.append(tr);
  });
  const w = el('div', null, { className: 'nt-tw' });
  w.append(t);
  return w;
}

// callout：> [!example] 标题，正文是后面去掉一层 > 的行，正文里还能再套 callout；[!x]- 默认收起
function callout(lines, opts) {
  const m = lines[0].match(/^\[!(\w+)\]([-+]?)\s*(.*)$/);
  const kind = m[1].toLowerCase(), fold = m[2], body = blocks(lines.slice(1), opts);
  const head = node(fold ? 'summary' : 'div', m[3] || '', 'nt-ct', opts);
  const box = el(fold ? 'details' : 'aside', null, { className: 'nt-co ' + kind });
  if (fold === '+') box.open = true;
  box.append(head, ...body);
  return box;
}

function blocks(lines, opts = {}) {
  const allowWiki = opts.wiki !== false;
  const out = [];
  for (let i = 0; i < lines.length;) {
    const ln = lines[i];
    if (!ln.trim()) { i++; continue; }
    if (/^\s*```/.test(ln)) {
      const fence = ln.trim().match(/^`+/)[0], lang = ln.trim().slice(fence.length).trim(), buf = [];
      while (++i < lines.length && !(lines[i].trim().startsWith(fence) && /^`+\s*$/.test(lines[i].trim()))) buf.push(lines[i]);
      i++;
      if (lang === 'mermaid') { const f = el('div', null, { className: 'nt-flow' }); f.dataset.src = buf.join('\n'); out.push(f); }
      else out.push(el('pre', buf.join('\n'), { className: 'nt-code' }));
    } else if (ln.trim().startsWith('$$')) {
      const buf = [ln.trim().slice(2)];
      if (!(buf[0].endsWith('$$') && buf[0].length > 1)) while (++i < lines.length && !lines[i].includes('$$')) buf.push(lines[i]);
      if (i < lines.length && buf.length > 1) buf.push(lines[i].split('$$')[0]);
      i++;
      out.push(math(buf.join('\n').replace(/\$\$\s*$/, '').trim(), true));
    } else if (/^#{1,6} /.test(ln)) {
      const lv = Math.min(ln.match(/^#+/)[0].length + 1, 5); // 笔记的 # 是页标题，页面里往下降一级
      out.push(node('h' + lv, ln.replace(/^#+ /, ''), null, opts));
      i++;
    } else if (allowWiki && /^\s*!\[\[[^\]]+\]\]\s*$/.test(ln)) {
      const f = el('figure', null, { className: 'nt-fig' });
      f.append(embed(ln.trim().slice(3, -2)));
      out.push(f);
      i++;
    } else if (ln.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|')) rows.push(lines[i++]);
      out.push(table(rows, opts));
    } else if (ln.startsWith('>')) {
      const buf = [];
      while (i < lines.length && lines[i].startsWith('>')) buf.push(lines[i++].replace(/^>\s?/, ''));
      if (/^\[!\w+\]/.test(buf[0])) out.push(callout(buf, opts));
      else { const q = el('blockquote', null, { className: 'nt-quote' }); q.append(...blocks(buf, opts)); out.push(q); }
    } else if (/^\s*([-*+]|\d+[.)]) /.test(ln) && !/^\s*[-*_](\s*[-*_]){2,}\s*$/.test(ln)) {
      out.push(list(lines, i, n => { i = n; }, opts));
    } else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(ln)) {
      out.push(el('hr'));
      i++;
    } else {
      const buf = [];
      while (i < lines.length && lines[i].trim() && !/^(\s*```|\s*\$\$|#{1,6} |\||>|\s*([-*+]|\d+[.)]) )/.test(lines[i])) buf.push(lines[i++].trim());
      const p = el('p');
      buf.forEach((b, k) => { if (k) p.append(el('br')); p.append(...inline(b, opts)); });
      out.push(p);
    }
  }
  return out;
}

// 列表：缩进更深的行挂到上一项下面；- [ ] 显示成小方框（只看，不在这里勾）
function list(lines, i, setI, opts) {
  const ind = lines[i].match(/^\s*/)[0].length, ol = /^\s*\d/.test(lines[i]);
  const l = el(ol ? 'ol' : 'ul', null, { className: 'nt-list' });
  const start = +(lines[i].match(/^\s*(\d+)/) || [])[1];
  if (ol && start > 1) l.start = start;
  let li = null;
  while (i < lines.length) {
    const ln = lines[i], m = ln.match(/^(\s*)([-*+]|\d+[.)]) (.*)$/);
    if (m && m[1].length === ind) {
      const tk = m[3].match(/^\[([ xX])\]\s*(.*)$/);
      li = node('li', tk ? tk[2] : m[3], null, opts);
      if (tk) { li.className = 'nt-task' + (tk[1] !== ' ' ? ' done' : ''); li.prepend(el('i', null, { ariaHidden: 'true' })); }
      l.append(li);
      i++;
    } else if (m && m[1].length > ind && li) {
      li.append(list(lines, i, n => { i = n; }, opts));
    } else if (ln.trim() && li && /^\s+/.test(ln) && !m) {
      li.append(' ', ...inline(ln.trim(), opts));
      i++;
    } else break;
  }
  setI(i);
  return l;
}

export function render(text, opts = {}) {
  const lines = text.replace(/\r/g, '').split('\n');
  let s = 0;
  if (lines[0]?.trim() === '---') { const e = lines.indexOf('---', 1); if (e > 0) s = e + 1; } // 属性区不显示
  return blocks(lines.slice(s), opts);
}

// 12-02 用户说流程图太小：mermaid 按原大画，竖着的图常只有正文栏的六成宽、字 15px。放大到最多 1.45 倍，不超过正文栏
function grow(box) {
  const s = box.querySelector('svg'), w = s?.viewBox?.baseVal?.width;
  if (w) { s.style.width = '100%'; s.style.maxWidth = Math.round(w * 1.45) + 'px'; }
}

// 公式和流程图要等元素进了页面再画（KaTeX、mermaid 都是第一次用时才从网上加载；没网就留原文）
export async function paint(root) {
  for (const f of root.querySelectorAll('.nt-flow:not(.done)')) { f.classList.add('done'); drawFlow(f, f.dataset.src).then(() => grow(f)); }
  const ms = [...root.querySelectorAll('.nt-math:not(.done)')];
  if (!ms.length) return;
  if (!document.querySelector(`link[href="${KATEX}katex.min.css"]`)) document.head.append(el('link', null, { rel: 'stylesheet', href: KATEX + 'katex.min.css' }));
  try {
    katex ??= import(KATEX + 'katex.mjs').then(m => m.default);
    const k = await katex;
    for (const e of ms) {
      e.classList.add('done');
      k.render(e.dataset.tex, e, { throwOnError: false, output: 'html' }); // 块公式也按行内排，窄屏能折行（.nt-math.blk 负责居中放大）
    }
  } catch {
    katex = null; // 下次再试；这次公式就按原文显示
  }
}
