// 把课里的 Mermaid 流程图（几步动作 + 判断 + 回到第几步）读成编号步骤线，画法和课程页右栏一致。
// 只认这一小套写法：A["字"] / C{"问"} / A --> B / C -- "标签" --> D / C -->|标签| D；
// 没有判断、有分叉或汇合的（两路并行再合并，比如检索的两路召回）画成「并排的一步」；
// 认不出的（子图、样式、判断里套判断、判断和并行混着……）返回 null，交回 Mermaid 去画。
const NODE = /^([A-Za-z_][\w-]*)(?:\["([^"]*)"\]|\[([^\]]*)\]|\{"([^"]*)"\}|\{([^}]*)\}|\("([^"]*)"\)|\(([^)]*)\))?/;
const ARROW = /^\s*(?:--\s*"([^"]*)"\s*-->|--\s+([^">-][^>]*?)\s+-->|-->\s*\|"?([^|"]*)"?\||-->)\s*/;

function parse(src) {
  const lines = String(src || '').split('\n').map(s => s.trim()).filter(s => s && !s.startsWith('%%'));
  if (!/^(flowchart|graph)\s+(TD|TB|LR|RL|BT)\s*;?$/.test(lines.shift() || '')) return null;
  const nodes = new Map(), out = new Map(), order = [];
  const node = s => {
    const m = NODE.exec(s);
    if (!m) return null;
    const [, id, ...t] = m, text = t.find(x => x != null);
    if (!nodes.has(id)) { nodes.set(id, { id, text: id, dec: false }); out.set(id, []); order.push(id); }
    if (text != null) Object.assign(nodes.get(id), { text: text.trim(), dec: m[4] != null || m[5] != null });
    return [id, s.slice(m[0].length)];
  };
  for (let line of lines) {
    let a = node(line.replace(/;$/, ''));
    if (!a) return null;
    for (;;) {
      const [from, rest] = a;
      if (!rest.trim()) break;
      const e = ARROW.exec(rest);
      if (!e) return null;
      a = node(rest.slice(e[0].length));
      if (!a) return null;
      out.get(from).push({ to: a[0], label: (e[1] ?? e[2] ?? e[3] ?? '').trim() });
    }
  }
  return nodes.size ? { nodes, out, order } : null;
}

export function flowSteps(src) {
  const g = parse(src);
  if (!g) return null;
  const { nodes, out, order } = g;
  const into = new Set([...out.values()].flat().map(e => e.to));
  const forks = order.filter(id => !into.has(id)).length > 1 || order.some(id => out.get(id).length > 1);
  if (forks && !order.some(id => nodes.get(id).dec)) return lanes(g);
  const start = order.find(id => !into.has(id));
  if (!start || order.some(id => !nodes.get(id).dec && out.get(id).length > 1)) return null;

  const num = new Map(), steps = [], seen = new Set();
  // 从一个分支口往下走：直到终点、碰到判断、或者跳回已经走过的地方
  const chain = id => {
    const path = [];
    while (!seen.has(id) && !path.includes(id) && !nodes.get(id).dec) {
      path.push(id);
      const o = out.get(id);
      if (!o.length) return { path, end: 'stop' };
      id = o[0].to;
    }
    return { path, end: nodes.get(id).dec && !seen.has(id) && !path.includes(id) ? 'dec' : 'jump', to: id };
  };
  let cur = start;
  while (cur) {
    if (seen.has(cur)) { steps.at(-1).back = cur; break; }
    seen.add(cur); num.set(cur, steps.length + 1);
    const n = nodes.get(cur), o = out.get(cur), step = { text: n.text, q: n.dec };
    steps.push(step);
    cur = null;
    if (!n.dec) { cur = o[0]?.to; continue; }
    const brs = o.map(e => ({ label: e.label, ...chain(e.to) }));
    // 别的支绕一下又汇进来的那支就是主线：绕的那支截到汇合点为止，写「接第几步」
    const head = b => b.path[0] ?? b.to;
    const merge = brs.find(b => b.end !== 'jump' && brs.some(x => x !== b && (x.path.includes(head(b)) || x.to === head(b))));
    if (merge) for (const x of brs) {
      const i = x.path.indexOf(head(merge));
      if (x !== merge && (i >= 0 || x.to === head(merge))) Object.assign(x, { path: i >= 0 ? x.path.slice(0, i) : x.path, end: 'jump', to: head(merge) });
    }
    // 不然一路往下的那支：唯一的一支，或最长的、不回头且（走到下一个判断或至少两步）的那支
    const main = merge || brs.length === 1 && brs[0].end !== 'jump' ? merge || brs[0]
      : brs.filter(b => b.end !== 'jump' && (b.end === 'dec' || b.path.length >= 2)).sort((a, b) => b.path.length - a.path.length)[0];
    step.branches = brs.map(b => {
      if (b === main) { cur = b.path[0] ?? b.to; return { label: b.label, main: true }; }
      if (b.end === 'dec') return null; // 旁支里又有判断：步骤线讲不清，交回 Mermaid
      b.path.forEach(id => seen.add(id));
      return { label: b.label, texts: b.path.map(id => nodes.get(id).text), to: b.end === 'jump' ? b.to : null };
    });
    if (step.branches.includes(null)) return null;
  }
  if (order.some(id => !seen.has(id))) return null;
  for (const s of steps) {
    if (s.back) s.back = num.get(s.back);
    for (const b of s.branches || []) if (b.to) {
      const id = b.to;
      b.to = num.get(id) ?? null;
      if (b.to) continue;
      if (out.get(id).length) return null;
      b.texts.push(nodes.get(id).text); // 跳到别的支里那个终点（如「不发」）：直接写出来
    }
  }
  const last = steps.at(-1);
  if (!last.q && !last.back) last.goal = true;
  return steps;
}

// 并行（12-12）：一串只进一条、只出一条的连成一段；按「最长走几段到这」分层，一层一步，几段就并排几列。
// 相邻两层必须「上一层每段都连到下一层每段」（分叉、汇合、交叉都是这样），不然并排两行会让人以为一列对一列，交回 Mermaid
function lanes({ nodes, out, order }) {
  if ([...out.values()].flat().some(e => e.label)) return null; // 并行箭头上的字步骤线写不出来
  const ins = new Map(order.map(id => [id, []]));
  for (const [f, es] of out) for (const e of es) ins.get(e.to).push(f);
  const glued = id => ins.get(id).length === 1 && out.get(ins.get(id)[0]).length === 1;
  const segs = [];
  for (const id of order) if (!glued(id)) {
    const seg = [id];
    for (let x = id; out.get(x).length === 1 && glued(out.get(x)[0].to);) seg.push(x = out.get(x)[0].to);
    segs.push(seg);
  }
  if (segs.flat().length !== order.length) return null; // 首尾相接的圈
  const sid = new Map(segs.flatMap((seg, i) => seg.map(id => [id, i])));
  const next = segs.map(seg => [...new Set(out.get(seg.at(-1)).map(e => sid.get(e.to)))]);
  const indeg = segs.map(() => 0), layer = segs.map(() => 0);
  next.flat().forEach(j => indeg[j]++);
  const q = segs.map((_, i) => i).filter(i => !indeg[i]);
  let done = 0;
  while (q.length) {
    const i = q.shift();
    done++;
    for (const j of next[i]) { layer[j] = Math.max(layer[j], layer[i] + 1); if (!--indeg[j]) q.push(j); }
  }
  if (done < segs.length) return null; // 有回头的圈
  const rows = [];
  segs.forEach((_, i) => (rows[layer[i]] ??= []).push(i));
  for (let k = 0; k + 1 < rows.length; k++)
    if (rows[k].some(i => next[i].length !== rows[k + 1].length || next[i].some(j => layer[j] !== k + 1))) return null;
  const steps = rows.flatMap(r => r.length === 1 ? segs[r[0]].map(id => ({ text: nodes.get(id).text, q: false }))
    : [{ text: '', q: false, par: r.map(i => segs[i].map(id => nodes.get(id).text)) }]);
  if (!steps.at(-1).par) steps.at(-1).goal = true;
  return steps;
}
