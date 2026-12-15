import { el } from './ui.js';

// 按功能板块的卡片零件（主页、本周计划、课程页共用）：线条图标、卡头、进度环。样式在 style.css 的 .hc-*
const SVG = 'http://www.w3.org/2000/svg';
const ICONS = {
  today: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  plan: '<rect x="3" y="4" width="18" height="17" rx="3"/><path d="M8 2v4M16 2v4M3 10h18M9 15l2 2 4-4"/>',
  week: '<rect x="3" y="4" width="18" height="17" rx="3"/><path d="M8 2v4M16 2v4M3 10h18M8 14h2M14 14h2M8 18h2"/>',
  news: '<path d="M4 4h13v16H6a2 2 0 0 1-2-2z"/><path d="M17 8h3v10a2 2 0 0 1-2 2M8 8h5M8 12h5M8 16h3"/>',
  gh: '<path d="M12 2l3 6.5 7 .8-5.2 4.8 1.4 6.9L12 17.5 5.8 21l1.4-6.9L2 9.3l7-.8z"/>',
  log: '<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
  class: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5"/>',
  must: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  proj: '<path d="M8 6l-6 6 6 6M16 6l6 6-6 6"/>',
  flex: '<path d="M2 5h7a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H2zM22 5h-7a3 3 0 0 0-3 3v12a2 2 0 0 1 2-2h8z"/>',
  life: '<path d="M3 10l9-7 9 7v10a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/>',
  course: '<path d="M4 19.5V5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2.5z"/><path d="M8 7h8M8 11h6"/>',
  map: '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>',
  flag: '<path d="M5 21V4M5 4h11l-2 4 2 4H5"/>',
  bars: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  pie: '<path d="M21 12A9 9 0 1 1 12 3v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/>',
  chev: '<path d="M9 6l6 6-6 6"/>',
  fr: '<path d="M4 5h16v11H10l-5 4v-4H4z"/><path d="M8 9h8M8 12h5"/>',
  quant: '<path d="M3 17l5-5 4 3 8-8"/><path d="M15 7h5v5"/>',
  x: '<path d="M7 7l10 10M17 7L7 17"/>',
  ok: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="18" height="7" rx="1.5"/>',
  grip: '<path d="M9 5h.01M15 5h.01M9 12h.01M15 12h.01M9 19h.01M15 19h.01"/>',
  up: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  down: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  pulse: '<path d="M3 12h4l2.5-6 4 12 2.5-6H21"/>',
  spark: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M18.5 15.5l.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6z"/>',
};
export const ico = name => {
  const s = document.createElementNS(SVG, 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = ICONS[name] || ICONS.life; // 只放上面这几段写死的路径，不放数据
  return s;
};

// 卡头 = 板块图标 + 板块名（颜色跟卡上的 --c）+ 右边一句说明和箭头；meta 可以是字符串或元素
export const cardHead = (icon, title, meta) => {
  const h = el('span', null, { className: 'hc-h' }), r = el('span', null, { className: 'hc-r' });
  r.append(meta || '', ...(meta ? [ico('chev')] : []));
  h.append(ico(icon), el('span', title), r);
  return h;
};

// 进度环：set(n, of) 改弧长和中间的「n/of」，unit 是下面那行小字
export function ringW(unit = '已完成') {
  const C = 2 * Math.PI * 48, svg = document.createElementNS(SVG, 'svg');
  svg.setAttribute('viewBox', '0 0 112 112');
  svg.setAttribute('aria-hidden', 'true');
  svg.innerHTML = `<circle cx="56" cy="56" r="48" class="track"/><circle cx="56" cy="56" r="48" class="arc" stroke-dasharray="${C}" stroke-dashoffset="${C}"/>`;
  const num = el('b'), box = el('span', null, { className: 'hc-ring' });
  box.append(svg, num);
  const set = (n, of, text = `${n}/${of}`) => {
    svg.lastChild.setAttribute('stroke-dashoffset', C * (1 - (of ? Math.min(1, n / of) : 0)));
    num.replaceChildren(text, el('small', unit));
  };
  return { el: box, set };
}
