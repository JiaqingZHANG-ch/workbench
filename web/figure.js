// 健身页的解剖人形（11-30 D2「身体当主角」，稿 docs/mockups/2026-11-30-gym/d2-body.html）：
// 正反两面男性肌肉轮廓（body-paths.js，MIT），每块按近 4 周每周几组上热度色，3.5 组最深；0 组琥珀虚线；下一次要练的描黑边。
import { BODY } from './body-paths.js';

const NS = 'http://www.w3.org/2000/svg';
// 轮廓库的 slug → 工作台的肌肉 id（后端 MUSCLES）；几块合一的取每周组数最大的。不在表里的（头、手、膝、内收肌…）画成皮肤
const MAP = {
  front: { chest: ['chest'], deltoids: ['front_delts', 'side_delts'], biceps: ['biceps'], triceps: ['triceps'], forearm: ['forearms'], abs: ['abs'],
    obliques: ['obliques'], quadriceps: ['quads'], calves: ['calves'], trapezius: ['back'] },
  back: { trapezius: ['back'], 'upper-back': ['back'], 'lower-back': ['back'], deltoids: ['rear_delts'], triceps: ['triceps'], forearm: ['forearms'],
    gluteal: ['glutes'], hamstring: ['hamstrings'], calves: ['calves'] },
};

// 热度：#FFD6C8 → #FF4D2D（6 成）→ #BE280E，每周 3.5 组到最深
export function heat(v) {
  const t = Math.min(v / 3.5, 1), a = [255, 214, 200], b = [255, 77, 45], c = [190, 40, 14];
  const [p, q, s] = t < .6 ? [a, b, t / .6] : [b, c, (t - .6) / .4];
  return `rgb(${p.map((x, i) => Math.round(x + (q[i] - x) * s)).join(',')})`;
}

let uid = 0; // 高光渐变的 id：一页上有两个人形，各用各的
// side 'front' | 'back'；per {肌肉 id: 每周组数}；next 下一次要练的肌肉 id（Set）
export function figure(side, per, next = new Set()) {
  const B = BODY[side], s = document.createElementNS(NS, 'svg'), id = 'bd-sh' + ++uid;
  s.setAttribute('viewBox', `${+B.vb.split(' ')[0] + 40} 155 648 1210`); // 裁到人形本身（轮廓边界 x 49–679、y 167–1352），两边不留大块白
  s.setAttribute('class', 'fig bd');
  s.setAttribute('aria-hidden', 'true'); // 键盘和读屏走旁边的排行，每一行都是按钮
  let h = `<defs><radialGradient id="${id}" cx=".35" cy=".25" r=".9"><stop offset="0" stop-color="#fff" stop-opacity=".55"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></radialGradient></defs><path class="base" d="${B.edge}"/>`;
  B.parts.forEach(([slug, ds], j) => {
    const ids = MAP[side][slug];
    if (!ids) { h += ds.map(d => `<path class="skin" d="${d}"/>`).join(''); return; }
    const m = ids.reduce((a, b) => ((per[b] || 0) > (per[a] || 0) ? b : a)), v = per[m] || 0;
    const cls = 'm' + (v ? '' : ' zero') + (ids.some(i => next.has(i)) ? ' next' : '');
    h += ds.map(d => `<path class="${cls}" data-m="${m}" d="${d}" style="--j:${j}${v ? ';fill:' + heat(v) : ''}"/>`).join('');
  });
  s.innerHTML = h + `<path class="edge" d="${B.edge}"/><path class="shine" fill="url(#${id})" d="${B.edge}"/>`; // 只有写死的路径和算出来的颜色
  return s;
}
