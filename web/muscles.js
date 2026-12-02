// 肌肉中文名 + 一张简单的正面/背面示意图：主练的涂深色，辅助的涂浅色。id 和后端 rules.py 的 MUSCLES 一致
export const MUSCLE_ZH = {
  chest: '胸大肌', back: '背部（背阔肌等）', front_delts: '三角肌前束', side_delts: '三角肌中束', rear_delts: '三角肌后束',
  biceps: '肱二头肌', brachialis: '肱肌', forearms: '前臂（肱桡肌）', triceps: '肱三头肌', abs: '腹直肌', obliques: '腹斜肌',
  quads: '股四头肌', hamstrings: '腘绳肌（大腿后侧）', glutes: '臀大肌', calves: '小腿（腓肠肌）',
};
export const muscleName = m => MUSCLE_ZH[m] || m;
// 排行里的短名（健身页肌肉卡，一行放得下不出省略号）；抽屉标题还用上面的全名
const SHORT = { chest: '胸肌', back: '背', front_delts: '肩前束', side_delts: '肩中束', rear_delts: '肩后束', biceps: '二头肌', brachialis: '肱肌',
  forearms: '前臂', triceps: '三头肌', abs: '腹肌', obliques: '腹斜肌', quads: '股四头肌', hamstrings: '腘绳肌', glutes: '臀肌', calves: '小腿' };
export const muscleShort = m => SHORT[m] || muscleName(m);

// 每块肌肉在图上的位置：[正面 0 / 背面 1, 离身体中线的距离（0 = 正中一个，否则左右各一个）, y, rx, ry]
const SPOTS = {
  chest: [[0, 5.5, 23, 5, 4]], front_delts: [[0, 14.5, 19, 3, 3.5]],
  side_delts: [[0, 17.5, 21, 1.8, 3.5], [1, 17.5, 21, 1.8, 3.5]],
  biceps: [[0, 16, 28.5, 2.6, 5]], brachialis: [[0, 17.8, 33.5, 1.4, 2.4]], forearms: [[0, 16, 43, 2.4, 6.5]],
  abs: [[0, 0, 39, 4.2, 9.5]], obliques: [[0, 9, 40, 2.4, 7]], quads: [[0, 6, 64, 4.6, 10]],
  back: [[1, 6.5, 31, 5, 10]], rear_delts: [[1, 14.5, 19, 3, 3.5]], triceps: [[1, 16, 28.5, 2.6, 5]],
  glutes: [[1, 5.5, 55, 5, 5]], hamstrings: [[1, 6, 67, 4.4, 8]], calves: [[1, 6, 81, 3.4, 6]],
};
const NS = 'http://www.w3.org/2000/svg';
const node = (tag, a) => { const n = document.createElementNS(NS, tag); for (const k in a) n.setAttribute(k, a[k]); return n; };

export function bodyMap(primary, secondary = [], size = 64) {
  const svg = node('svg', { viewBox: '0 0 100 96', width: size, height: size * .96, class: 'bodymap', role: 'img',
    'aria-label': '练到的位置：主练 ' + muscleName(primary) + (secondary.length ? '，辅助 ' + secondary.map(muscleName).join('、') : '') });
  [25, 75].forEach((cx, side) => {
    const g = node('g', { class: 'bm-body' });
    g.append(node('circle', { cx, cy: 8, r: 6 }), node('rect', { x: cx - 12, y: 16, width: 24, height: 34, rx: 6 }),
      node('rect', { x: cx - 19.5, y: 17, width: 7, height: 34, rx: 3.5 }), node('rect', { x: cx + 12.5, y: 17, width: 7, height: 34, rx: 3.5 }),
      node('rect', { x: cx - 11.5, y: 49, width: 10.5, height: 40, rx: 5 }), node('rect', { x: cx + 1, y: 49, width: 10.5, height: 40, rx: 5 }));
    svg.append(g);
    for (const [m, cls] of [...secondary.map(m => [m, 'bm-2']), [primary, 'bm-1']])
      for (const [s, dx, cy, rx, ry] of SPOTS[m] || []) {
        if (s !== side) continue;
        for (const x of dx ? [cx - dx, cx + dx] : [cx]) svg.append(node('ellipse', { cx: x, cy, rx, ry, class: cls }));
      }
    const t = node('text', { x: cx, y: 95.5, class: 'bm-t' });
    t.textContent = side ? '背面' : '正面';
    svg.append(t);
  });
  return svg;
}
