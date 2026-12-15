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

// 真钱按本金算，不复利（主人 12-15 定）：这段 % = 末倍数 − 初倍数；金额 = 倍数差 × 本金，有接口给的准确金额（自起点 cum_pnl）就用它；
// 日均 = 金额 ÷ 天数，不足 1 天按 1 天（和后端 rate 同一口径）。真钱倍数 = 1 + 平仓累计 ÷ 本金，所以倍数差 × 本金就是这段平仓盈亏。
export function principal(v, cap, exact = null) {
  if (!v || v.last == null || v.base == null) return null;
  const chg = v.last - v.base, pnl = exact ?? (cap > 0 ? chg * cap : null);
  return { chg, pnl, daily: pnl == null ? null : pnl / Math.max(1, v.days || 0) };
}

// 这段里最深的一次回撤，给大图标注用。points 是接口给的 [时间, 倍数, 离这段最高点跌了多少]。
// 回撤浅于 min 就不标（几个百分点的起伏不值得一句话）；from = 跌之前的最高点；recovered = 之后回到过那个高点。
export function trough(points, min = 0.03) {
  const pk = envelope(points);
  let k = -1;
  points.forEach((p, i) => { if (p[2] != null && p[2] <= -min && (k < 0 || p[2] < points[k][2])) k = i; }); // 回撤为 null 排不了深浅，跳过
  if (k < 0) return null;
  const [t, v, dd] = points[k], from = pk[k];
  return { t, v, dd, from, recovered: points.slice(k + 1).some(p => p[1] >= from - 1e-9) };
}

// 每一点跌之前的高点 = 倍数 ÷ (1 + 回撤)。回撤为 null（倍数不是正数）或接近 −100%（曲线碰到 0，除下去是 NaN / 无穷）时反推不了，
// 改用到这一点为止的最高倍数。大图的包络线、最深回吐的高点、十字线的「离高点」都从这里取。
export function envelope(points) {
  let hi = -Infinity;
  return points.map(p => {
    const pk = p[2] != null && Math.abs(1 + p[2]) >= 1e-4 ? p[1] / (1 + p[2]) : Math.max(hi, p[1]);
    hi = Math.max(hi, pk, p[1]);
    return pk;
  });
}

// 真钱「当前回吐」的金额 = (现在倍数 − 这段高点) × 本金；回吐不到 0.05%（显示成 0.0%）算在高点，返回 null。缺 peak / dd_now / 本金也返回 null。
export function giveback(v, cap) {
  if (!v || v.peak == null || v.dd_now == null || v.last == null || !(cap > 0) || v.dd_now > -5e-4) return null;
  return (v.last - v.peak) * cap;
}

// 本金线距离的几种写法。p = (净值 − 本金线) ÷ 本金线；p ≤ 0 就是已经跌破，写「跌破」并标 bad，不能去掉负号写成还有余量。
// line：卡片副标题；stamp：印章；tiny：手机上的短标签（样图 b2「本金 14%」）；value：抽屉里的值
export function floorText(p, dp = 1) {
  if (p == null) return null;
  const a = pct(Math.abs(p), dp).replace('+', ''), bad = p <= 0;
  return bad ? { bad, line: `跌破本金线 ${a}`, stamp: `跌破本金 ${a}`, tiny: `破本金 ${a}`, value: `跌破 ${a}` }
    : { bad, line: `距本金线 ${a}`, stamp: `距本金 ${a}`, tiny: `本金 ${a}`, value: a };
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

// ---------- 账本日历：近几周的周一到周五，每格当天已平仓盈亏 ----------
// daily 只列有成交的日子（{d:'YYYY-MM-DD', pnl, ret, n}），没列的当 0；today 是服务器日；from 之前（起点前、或超出接口给的天数）画空格。
// 格子 state：trade（有成交）/ zero（那天没成交）/ before（起点前或没数据）/ future（今天以后）。周合计含周末的成交；整周都没数据是 null。
const DAY = 86400000;
const ymd = ms => new Date(ms).toISOString().slice(0, 10);
const utc = s => Date.parse(s.slice(0, 10) + 'T00:00:00Z');
export function calendar(daily, today, from, weeks = 5) {
  const byDay = Object.fromEntries((daily || []).map(r => [r.d, r]));
  const t = utc(today), mon0 = t - ((new Date(t).getUTCDay() + 6) % 7) * DAY - (weeks - 1) * 7 * DAY;
  const f = from ? utc(from) : -Infinity;
  const out = [];
  let maxAbs = 0;
  for (let w = 0; w < weeks; w++) {
    const mon = mon0 + w * 7 * DAY, days = [];
    let sum = null;
    for (let k = 0; k < 7; k++) {
      const ms = mon + k * DAY, d = ymd(ms), r = byDay[d];
      const state = ms > t ? 'future' : ms < f ? 'before' : r ? 'trade' : 'zero';
      if (state === 'trade' || state === 'zero') sum = (sum || 0) + (r ? r.pnl : 0);
      if (k < 5) days.push({ d, pnl: state === 'trade' ? r.pnl : state === 'zero' ? 0 : null, n: r?.n ?? 0, ret: r?.ret ?? null, state, today: ms === t });
      if (state === 'trade' && k < 5) maxAbs = Math.max(maxAbs, Math.abs(r.pnl)); // 起点前、今天以后的格子不画色，不参与分档
    }
    out.push({ mon: ymd(mon), days, sum: sum == null ? null : Math.round(sum * 100) / 100 });
  }
  return { weeks: out, maxAbs };
}

// 颜色深浅按这几周里最大的那一格分三档（不写死金额，换账户、换本金都适用）
export function tier(pnl, maxAbs) {
  if (!pnl) return 'zero';
  const r = maxAbs ? Math.abs(pnl) / maxAbs : 0;
  return `${pnl > 0 ? 'pos' : 'neg'}-${r >= 0.66 ? 3 : r >= 0.33 ? 2 : 1}`;
}

// ---------- 门槛进度条 ----------
// 满格 = 门槛 × span（门槛竖线落在 1/span 处）；值超过满格就画满。门槛或值缺了返回 null，页面就不画这一条。
export function gate(value, threshold, span = 2) {
  if (value == null || !(threshold > 0)) return null;
  return { frac: Math.max(0, Math.min(1, value / (threshold * span))), tick: 1 / span };
}

// ---------- 模拟策略小图的同一把尺 ----------
// views：各策略这段的 view（可以有 null；base 不大于 0 的归一不了，跳过，那张卡自己显示「—」）。y 按各自这段开头归一（自起点档开头就是 ×1.0），尺子总把 ×1.0 包进来；
// x：自起点档按「起点后第几天」对齐（x0s[i] 是各自起点），其余档按真实时间。返回 lo / hi / span（秒）。
export const usable = v => !!v && v.points?.length > 0 && v.base > 0;
export function sharedScale(views, x0s) {
  let lo = 1, hi = 1, span = 0;
  views.forEach((v, i) => {
    if (!usable(v)) return;
    for (const p of v.points) { const y = p[1] / v.base; lo = Math.min(lo, y); hi = Math.max(hi, y); }
    span = Math.max(span, v.points[v.points.length - 1][0] - x0s[i]);
  });
  const pad = Math.max((hi - lo) * 0.06, 0.002);
  return { lo: lo - pad, hi: hi + pad, span: span || 1 };
}

// ---------- 选哪张卡（上半的大数字、曲线和日历跟着它） ----------
// 先用存下的 id；它不在这份接口里（卡被删了、换了名）就用默认的稳定版；没有稳定版就第一张模拟卡，再没有就第一张卡。cards 已按接口 order 排好。
export const DEFAULT_PICK = 'v4_stable';
export function pickCard(cards, saved) {
  const has = id => id != null && cards.some(c => c.id === id);
  if (has(saved)) return saved;
  if (has(DEFAULT_PICK)) return DEFAULT_PICK;
  return (cards.find(c => c.kind !== 'real') || cards[0])?.id ?? null;
}

// 卡的当前倍数：上半卡脚和下方模拟卡同一个口径。实时读数 metrics.multiple 优先，没有才用曲线最后一点（曲线按天采样，会差零点几个千分点）
export const nowMult = c => c?.metrics?.multiple ?? c?.view?.last ?? null;

// 日历格子放不下完整金额时的紧凑写法：+13,192 → +13.2k，−1,250,000 → −1.3M，不到 1000 写整数。不带币种（币种写在日历标题里）。
export function kfmt(v) {
  if (v == null || !Number.isFinite(v)) return '—';
  const a = Math.abs(v), s = sign(Math.round(a) ? v : 0);
  const t = a < 999.5 ? String(Math.round(a)) : a < 99950 ? (a / 1000).toFixed(1).replace(/\.0$/, '') + 'k'
    : a < 999500 ? Math.round(a / 1000) + 'k' : (a / 1e6).toFixed(1).replace(/\.0$/, '') + 'M';
  return s + t;
}
