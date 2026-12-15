// 量化页画图用的纯函数（不碰 DOM）：刻度、谷底、按 x 取值、格式。tests/quant_chart.test.mjs 测。

// 1 / 2 / 2.5 / 5 × 10^n 里离「跨度 ÷ 想要几格」最近、又不小于它的那个
export function niceStep(span, want = 4) {
  const raw = span / want, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

export function ticks(lo, hi, want = 4) {
  if (!(hi > lo)) hi = lo + 0.001; // 一条平线：给一点跨度，免得除以 0
  const step = niceStep(hi - lo, want), out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return { step, ticks: out };
}

// 刻度要几位小数才不丢精度（0.025 → 3），至少 2 位
export function decimals(step) {
  let dp = 0;
  while (dp < 6 && Math.abs(Math.round(step * 10 ** dp) - step * 10 ** dp) > 1e-6) dp++;
  return Math.max(2, dp);
}

// 这段里最深的一次回撤，给大图标注用。points 是接口给的 [时间, 倍数, 离这段最高点跌了多少]。
// 回撤浅于 min 就不标（几个百分点的起伏不值得一句话）；from = 跌之前的最高点；recovered = 之后回到过那个高点。
export function trough(points, min = 0.03) {
  let k = -1;
  points.forEach((p, i) => { if (p[2] <= -min && (k < 0 || p[2] < points[k][2])) k = i; });
  if (k < 0) return null;
  const [t, v, dd] = points[k], from = v / (1 + dd);
  return { t, v, dd, from, recovered: points.slice(k + 1).some(p => p[1] >= from - 1e-9) };
}

// 点按 x 排好；取 x 处的值 = 不晚于 x 的最后一个点（阶梯，余额只在成交时变）。x 在第一个点之前或最后一个点之后都没有值。
export function valueAt(points, x) {
  if (!points.length || x < points[0][0] || x > points[points.length - 1][0]) return null;
  let a = 0, b = points.length - 1;
  while (a < b) { const m = (a + b + 1) >> 1; if (points[m][0] <= x) a = m; else b = m - 1; }
  return points[a];
}

const sign = v => (v > 0 ? '+' : v < 0 ? '−' : '');
export const pct = (v, dp = 2) => (v == null ? '—' : sign(+(v * 100).toFixed(dp)) + Math.abs(v * 100).toFixed(dp) + '%');
export const mult = (v, dp = 4) => (v == null ? '—' : '×' + v.toFixed(dp));
// 时长：不足 1 天写小时，免得「0.3 天」看不懂
export const span = days => (days < 1 ? `${Math.max(1, Math.round(days * 24))} 小时` : `${days < 10 ? days.toFixed(1) : Math.round(days)} 天`);
