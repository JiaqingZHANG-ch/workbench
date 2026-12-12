import { el, getJson } from '../ui.js';
import { routeNext } from './lesson.js';
import { card } from '../practice-card.js';
import { rail } from './code.js';

// #/project?id=pj01-2：学习路线里的项目步（用户 11-29：Wayfinder 先停，项目以本机工作台为主，也练本机模型）。
// 一步 = 练习场里「pj01-2-名字」那个实验：任务、打开文件、检查、AI 老师，和编码课的实验卡同一套；检查绿了路线自动打勾
export async function render(root, alive, q) {
  if (!document.querySelector('link[href="/lesson.css"]')) document.head.append(el('link', null, { rel: 'stylesheet', href: '/lesson.css' }));
  const id = q.get('id') || '';
  const col = el('div', null, { className: 'ls-col' });
  const box = el('div', null, { className: 'ls' }), wrap = el('div', null, { className: 'ls-lesson' }); // 和上课页同一套排版（12-12）
  wrap.append(col);
  box.append(wrap);
  root.append(box);
  const back = el('a', '← 学习', { href: '#/learn', className: 'ls-btn' });
  let labs = [], step = null, sibs = [];
  try {
    const [all, r] = await Promise.all([getJson('/api/practice'), getJson('/api/route').catch(() => null)]);
    labs = all.filter(x => x.id.startsWith(id + '-'));
    step = r?.steps?.find(s => s.id === id) || null;
    sibs = r?.steps?.filter(s => s.id.startsWith(id.replace(/-\d+$/, '') + '-')) || [];
  } catch { /* 下面照实说 */ }
  if (!alive()) return;
  if (!id || !labs.length) {
    col.append(el('p', '这一步的实验还没写好，写好了会自动出现在学习页。', { className: 'ls-err' }), back);
    return;
  }
  const head = el('header', null, { className: 'ls-head' });
  head.append(el('span', '项目', { className: 'ls-tag' + (step?.done ? ' done' : '') }), el('h2', step?.title || labs[0].title));
  if (step) head.append(el('p', `第 ${step.week} 周 · 约 ${step.min} 分钟 · 做在你自己的工作台上`, { className: 'ls-muted' }));
  // 右栏：这个项目的几步，点了换步
  if (sibs.length > 1) {
    const r = rail('这个项目', sibs.map(x => ({ t: x.title, sub: `约 ${x.min} 分钟`, href: x.href, done: x.done })));
    r.mark(sibs.findIndex(x => x.id === id));
    head.append(r.bar);
    wrap.append(r.side);
  }
  const s = el('section', null, { className: 'ls-sec' });
  s.append(el('h3', '动手做'));
  s.append(el('p', '点「打开」在电脑上改文件，保存后点「检查」。检查用的是假模型，不联网、不花钱；没过的话 AI 老师会一步步带你改。做对了，学习页上这一步自动打勾。', { className: 'ls-muted' }));
  const onGreen = () => { if (!s.querySelector('.kc-passed')) s.append(el('p', '这一步做完了，学习页上已经打勾。💡 产品视角 1 分钟：这个机制上线后能防止哪种真实用户翻车？顺口用法语复述一句，面试直接用。', { className: 'ls-ok kc-passed' })); };
  s.append(...labs.map((x, i) => card(x, i, true, { tutor: true, onGreen })));
  routeNext(id).then(([t, h]) => { back.textContent = t; back.href = h; });
  s.append(back);
  col.append(head, s);
}
