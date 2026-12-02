// 日程弹窗里的「去做」入口：按标题判断是哪类事，判断不出就不给。不碰 DOM，tests/test_golinks.py 用 node 直接跑
const fold = t => t.toLowerCase().replace(/[’']/g, "'").normalize('NFD').replace(/[̀-ͯ]/g, '');
const enc = encodeURIComponent;

// weights：/api/review/weights（写到某门课的中文名或法文原名 → 去这门课复习）
export function goLinks(row, { weights = [] } = {}) {
  if (row[3] === 'life') return [];
  const out = [], raw = row[2], t = raw.replace(/（.*?）/g, ''); // 括号里多是备注，比如「今天不健身」
  if (t.includes('健身')) out.push({ href: '#/gym/train', text: '开始训练 →' });
  if (t.includes('编码课')) out.push({ href: '#/code', text: '去上编码课 →' });
  if (t.includes('学习路线')) { // 课号写在括号里（「学习路线：找最大值（py12）」），所以从没去括号的原标题里找
    const code = raw.match(/\b(py\d+)\b/), ai = raw.match(/\b(p\d+|w\d+d\d+|[bms]\d+)\b/); // AI 课号：原理 p、周课 wNdN、工作台实战 b、搭工作台 m、股市 s
    const pj = raw.match(/\b(pj\d+-\d+)\b/);
    out.push(pj ? { href: '#/project?id=' + pj[1], text: '去做这个项目 →' } : code ? { href: '#/code?id=' + code[1], text: '去上这一课 →' } : ai ? { href: '#/lesson?id=' + ai[1], text: '去上这一课 →' } : { href: '#/code', text: '去上编码课 →' });
  }
  if (/学习地图|训练地图|AI ?学习/.test(t)) out.push({ href: '#/learn', text: '去学习 →' });
  // 括号里写的库内路径（「做往年真题（02-课程/约束与线性规划/CC3真题讲义/）」）：打开那个文件夹的笔记，并算作提到了这门课（12-02）
  const paths = [...raw.matchAll(/\b0\d-[^\s（）()，,；;：]+/g)].map(m => m[0].replace(/\/+$/, ''));
  const inPath = paths.map(p => p.split('/')).filter(ps => ps[0] === '02-课程' && ps[1]).map(ps => ps[1]);
  for (const p of paths) if (p.split('/').length > 2) out.push({ href: '#/note?n=' + enc(p), text: `打开「${p.split('/').pop()}」→` });
  const ft = fold(t);
  for (const w of weights) {
    // 法文名取权重表「代码 / 原名」一栏去掉代码和括号
    const keys = [w.name.replace(/ ?项目$/, ''), w.code.replace(/^\S+\s+/, '').replace(/（.*$/, '')].map(fold).filter(k => k.length >= 3);
    if (inPath.includes(w.name) || keys.some(k => ft.includes(k))) out.push({ href: '#/review?c=' + enc(w.name), text: `去「${w.name}」复习 →` });
  }
  for (const [, note] of raw.matchAll(/\[\[([^\]|#]+)[^\]]*\]\]/g)) // 在工作台里打开笔记，不跳 Obsidian（11-30）
    out.push({ href: '#/note?n=' + enc(note.trim()), text: `看笔记「${note.trim()}」→` });
  return out;
}
