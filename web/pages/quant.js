// 量化页「实时追踪」：真钱和模拟分两层。
// 左边主卡只讲真钱参考账户（acc2）：一个主数字（自起点倍数）、一条干净的曲线（灰色区域 = 离最高点回吐），最深那次回撤直接在图上写一句话；
// 右边 4 个模拟策略是一张排行列表，按日均增长从快到慢，跑满 14 天之前灰显并写「样本太短」。
// 余额、持仓、回撤、终端这些明细都还在，收在「明细」里：点主卡右上角或点一行才展开。全部只读：页面上没有任何交易或改设置的按钮。
// 数据来自 /api/quant?range=…（后端后台线程每 30–60 秒读一次 MT5，接口只返回缓存，曲线和增长率在后端算好）；
// 这里每 10 秒取一次缓存，每秒更新「N 秒前」。画图是手写 SVG（工作台健身页、法语页同一做法，不加图表库）。
// 页面正文是中文（data-no-i18n）。样式在 quant.css，全部限定在 .qx 里。
import { every } from '../app.js';
import { ticks, decimals, trough, valueAt, pct, mult, span } from '../quant-chart.js';

// 不用 ui.js 的 getJson：它失败会把「同步失败」挂到全站；这页自己安静地说明就行
const qget = url => fetch(url).then(r => (r.ok ? r.json() : null)).catch(() => null);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const p2 = n => String(n).padStart(2, '0');
const hms = t => { const d = new Date(t * 1000); return `${p2(d.getHours())}:${p2(d.getMinutes())}:${p2(d.getSeconds())}`; };
const mdhm = t => { const d = new Date(t * 1000); return `${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${p2(d.getHours())}:${p2(d.getMinutes())}`; };
const md = t => { const d = new Date(t * 1000); return `${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const sign = v => (v > 0 ? '+' : v < 0 ? '−' : '');
const num = (v, dp = 2) => Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp });
const delta = (v, cur, dp = 2) => (v == null ? '—' : sign(v) + (cur === 'USD' ? '$' : '') + num(v, dp) + (cur && cur !== 'USD' ? ' ' + cur : ''));
const tone = v => (v > 0 ? 'up' : v < 0 ? 'down' : '');
const ageText = s => (s < 60 ? `${Math.max(0, Math.floor(s))} 秒前` : s < 3600 ? `${Math.floor(s / 60)} 分钟前` : `${Math.floor(s / 3600)} 小时前`);

const RANGES = [['today', '今天'], ['7d', '7 天'], ['all', '自起点']];
const RANGE_KEY = 'quant-range';
const MIN_DAYS = 14; // 跑满这么多天之前，日均增长率只当参考（灰显 + 写明样本太短）
const DD_REAL = '这是累计盈利从高点回吐了多少（按 1 + 累计交易盈亏 ÷ 本金算），不是账户里的钱跌了这么多：这个账户每天转入固定本金、收盘转出，不复利。';
// 起点按配置原文写日期（服务器日历，和 MT5 里看到的一致）；悬停给本机时间，横轴用的也是这一刻
const sinceMd = c => (c.since || '').slice(5, 10);
const sinceTitle = c => `起点：服务器时间 ${c.since}（本机 ${mdhm(c.since_ts)}）`;
const CHEVRON = '<svg class="q-chev" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg>';

const EA = { on: ['在线', 'on'], unconfirmed: ['未确认', 'warn'], off: ['离线', 'off'], unknown: ['未知', 'off'] };

// 状态点：模拟策略看 EA（推断），真钱参考账户看终端
function statusDot(c) {
  if (c.status === 'loading') return ['读取中', 'off', ''];
  if (c.status === 'error') return ['读取出错', 'err', c.error || ''];
  if (c.kind === 'real') return c.status === 'ok' ? ['终端在线', 'on', ''] : ['终端离线', 'off', ''];
  const [t, k] = EA[c.ea?.state] || EA.unknown;
  return [`${t} · 推断`, k, `EA ${t}（推断）：MT5 没法直接问 EA 在不在，这是看终端、算法交易开关和近期活动推断的。依据：${c.ea?.basis || '—'}`];
}
const stPill = c => { const [t, k, title] = statusDot(c); return `<span class="q-st ${k}"${title ? ` title="${esc(title)}"` : ''}>${t}</span>`; };

// 跑了几天、够不够 14 天（「今天」档只看今天涨跌，不谈样本）
const ranOf = (c, now) => (c.since_ts ? (now - c.since_ts) / 86400 : 0);
const isShort = (c, rng, now) => rng !== 'today' && ranOf(c, now) < MIN_DAYS;

// ---------- 主卡的大图：只画真钱参考账户一条线 ----------

function xTicks(x0, x1, maxN) {
  const out = [], spanS = x1 - x0, m = new Date(x0 * 1000); m.setMinutes(0, 0, 0);
  if (spanS < 2 * 86400) {
    const h = spanS / 3600, st = [1, 2, 3, 4, 6, 12].find(s => h / s <= maxN) || 12;
    for (let t = m.getTime() / 1000 + 3600; t <= x1; t += 3600) { const d = new Date(t * 1000); if (d.getHours() % st === 0) out.push([t, `${p2(d.getHours())}:00`]); }
    return out;
  }
  const d = spanS / 86400, st = [1, 2, 3, 7, 14, 30].find(s => d / s <= maxN) || 30;
  m.setHours(0);
  for (let t = m.getTime() / 1000 + 86400, k = 0; t <= x1; t += 86400, k++) if (k % st === 0) out.push([t, md(t)]);
  return out;
}

function heroSvg(W, H, v) {
  const P = v.points, narrow = W < 520;
  const x0 = P[0][0], x1 = Math.max(P[P.length - 1][0], x0 + 3600);
  // 每一点跌之前的最高点 = 倍数 ÷ (1 + 回撤)；它和曲线之间就是「回吐」区域
  const pk = P.map(p => p[1] / (1 + p[2]));
  let lo = Math.min(...P.map(p => p[1])), hi = Math.max(...pk);
  const pad = Math.max((hi - lo) * 0.1, 0.002);
  const yt = ticks(lo - pad, hi + pad, H < 220 ? 3 : 5), dp = decimals(yt.step);
  lo = Math.min(lo - pad, yt.ticks[0]); hi = Math.max(hi + pad, yt.ticks[yt.ticks.length - 1]);
  const L = narrow ? 46 : 52, R = W - (narrow ? 10 : 18), T = 8, B = H - 24;
  const X = t => L + (t - x0) / (x1 - x0) * (R - L), Y = y => B - (y - lo) / (hi - lo) * (B - T);
  const f = n => n.toFixed(1), out = [];
  for (const t of yt.ticks) {
    out.push(`<line class="${Math.abs(t - 1) < 1e-9 ? 'q-base' : 'q-gl'}" x1="${L}" x2="${R}" y1="${f(Y(t))}" y2="${f(Y(t))}"/>`,
      `<text class="q-tk" x="${L - 10}" y="${f(Y(t))}" text-anchor="end" dominant-baseline="middle">×${t.toFixed(dp)}</text>`);
  }
  for (const [t, s] of xTicks(x0, x1, (R - L) / (narrow ? 56 : 80))) out.push(`<text class="q-tk" x="${f(X(t))}" y="${H - 5}" text-anchor="middle">${s}</text>`);
  const line = P.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))} ${f(Y(p[1]))}`).join('');
  const env = P.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))} ${f(Y(pk[k]))}`).join('');
  const back = P.map((p, k) => `L${f(X(P[P.length - 1 - k][0]))} ${f(Y(P[P.length - 1 - k][1]))}`).join('');
  out.push(`<path class="q-gap" d="${env}${back}Z"/>`, `<path class="q-env" d="${env}"/>`, `<path class="q-line" d="${line}"/>`);
  // 最深那次回撤：圆圈 + 一句话，优先写在谷底左边（那里在跌之前，曲线在高处，下面是空的）；左边放不下写右边，都不够就居中写在点上方。
  // 窄图只写一行短的，长的那句在读屏标签和十字线提示里都有
  const tr = trough(P);
  if (tr) {
    const one = narrow || B - T < 140; // 窄图或展开明细后图变矮：只写一行短的
    const tx = X(tr.t), ty = Y(tr.v), w = one ? 128 : 250;
    const side = tx - L >= w + 12 ? 'left' : R - tx >= w + 12 ? 'right' : 'mid';
    const ax = side === 'left' ? tx - 12 : side === 'right' ? tx + 12 : Math.max(L + w / 2, Math.min(R - w / 2, tx));
    const anchor = side === 'left' ? 'end' : side === 'right' ? 'start' : 'middle';
    const after = tr.recovered ? (v.peak > tr.from * 1.001 ? '之后收复并创新高' : '之后已收复') : `现在 ×${v.last.toFixed(2)}`;
    const text = one
      ? `<tspan class="a">${md(tr.t)} 回吐 ${pct(tr.dd, 1)}</tspan>`
      : `<tspan class="a">${md(tr.t)} 从 ×${tr.from.toFixed(2)} 回吐到 ×${tr.v.toFixed(2)}</tspan><tspan class="b" x="${f(ax)}" dy="17">离高点 ${pct(tr.dd, 1)}，${after}</tspan>`;
    const y1 = side === 'mid' ? Math.max(T + 12, ty - (one ? 12 : 30)) : Math.min(ty + (one ? 4 : -4), B - (one ? 4 : 24));
    out.push(`<circle class="q-tr" cx="${f(tx)}" cy="${f(ty)}" r="4.5"/>`, `<text class="q-ann" x="${f(ax)}" y="${f(y1)}" text-anchor="${anchor}">${text}</text>`);
  }
  out.push(`<circle class="q-endpt" cx="${f(X(P[P.length - 1][0]))}" cy="${f(Y(P[P.length - 1][1]))}" r="4.5"/>`);
  return { svg: out.join(''), Y, L, R, T, B, x0, x1, P };
}

// ---------- 模拟策略的小曲线：只画形状，数字写在旁边 ----------

function spark(v) {
  if (!v || v.points.length < 2) return '<span class="q-spark none" aria-hidden="true"></span>';
  const P = v.points, t0 = P[0][0], t1 = P[P.length - 1][0] || t0 + 1;
  const ys = P.map(p => p[1]), lo = Math.min(...ys, v.base), hi = Math.max(...ys, v.base), dy = hi - lo || 1e-6;
  const X = t => ((t - t0) / ((t1 - t0) || 1) * 100).toFixed(2), Y = y => (2 + (1 - (y - lo) / dy) * 28).toFixed(2);
  const d = P.map((p, k) => `${k ? 'L' : 'M'}${X(p[0])} ${Y(p[1])}`).join('');
  return `<svg class="q-spark" viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden="true"><line class="q-sp0" x1="0" x2="100" y1="${Y(v.base)}" y2="${Y(v.base)}"/><path class="q-sp" d="${d}"/></svg>`;
}

// ---------- 明细（点开才显示）：原来卡片上的数字一个不少 ----------

const item = (k, v, title = '') => `<div${title ? ` title="${esc(title)}"` : ''}><dt>${k}</dt><dd>${v}</dd></div>`;

function details(c, rng, age, stale) {
  const m = c.metrics, v = c.view, real = c.kind === 'real';
  const rows = [];
  if (v) {
    rows.push(item(rng === 'all' ? '自起点最高' : '这段最高', mult(v.peak, 3), '这段时间里倍数的最高点'),
      item(rng === 'all' ? '最大回撤' : '这段最大回撤', `<b class="${v.max_dd <= -0.0005 ? 'down' : ''}">${pct(v.max_dd, 1)}</b>${real ? ' <small>盈利回吐</small>' : ''}`,
        `${real ? DD_REAL + ' ' : ''}这段时间里离最高点最深跌了多少${real ? '' : '（含快照后的浮动）'}；现在离最高点 ${pct(v.dd_now, 1)}`));
  }
  if (m) {
    const cur = m.currency, fl = m.positions.floating;
    const pos = item('持仓', `${m.positions.n} 笔 · 浮动 <b class="${tone(fl)}">${delta(fl, cur)}</b>${m.positions.n_other ? `（另 ${m.positions.n_other} 笔非本策略）` : ''}`);
    // 真钱参考账户是手动交易的，算法交易关着是常态，不标红
    const term = item('终端', c.terminal && c.terminal.running ? `${c.terminal.connected ? '已连服务器' : '<b class="down">没连上服务器</b>'} · 算法交易${c.terminal.algo ? '开' : real ? '关' : '<b class="down">关</b>'}` : '没在运行');
    if (real) {
      const r = m.real;
      rows.push(
        item('今日交易盈亏', `<b class="${tone(m.today.pnl)}">${delta(m.today.pnl, cur)}</b>`, '已平仓的买卖成交，已剔除入金和出金'),
        item(`${esc(r.cum_from.slice(5))} 起累计`, `<b class="${tone(r.cum_pnl)}">${delta(r.cum_pnl, cur)}</b>`, `交易盈亏累计，不含 ${r.flow_rows} 笔入金/出金记账`),
        r.capital ? item('每日本金', `${num(r.capital, 0)} ${esc(cur)}`, '倍数 = 1 + 累计交易盈亏 ÷ 本金（每天转入转出，余额常为 0，所以不用净值 ÷ 起点）') : '',
        pos,
        item('强平', `今天 <b class="${r.stop_out_today ? 'down' : ''}">${r.stop_out_today}</b> 次 · 累计 ${r.stop_out_cum} 次`, '按成交的原因为 stop out 统计，一次强平可能平掉好几笔'),
        item('余额 / 净值', `${num(m.balance)} / ${num(m.equity)}`),
        term);
    } else {
      const eq = m.dd_equity;
      rows.push(
        item('起点', `${num(m.start_balance)} <small>${esc(m.start_time.slice(5))}</small>`, '相对起点倍数 = 净值 ÷ 起点余额'),
        item('余额 / 净值', `${num(m.balance)} / ${num(m.equity)}`),
        item('今日盈亏', `<b class="${tone(m.today.pnl)}">${delta(m.today.pnl, cur)}</b> <small>已平 ${m.today.n_deals} 笔</small>`, '今天（服务器日）已平仓成交的盈亏 + 佣金 + 隔夜费，不含出入金；浮动盈亏在持仓里'),
        pos,
        m.lot_mult != null ? item('手数倍数', `×${m.lot_mult.toFixed(4)}`, `手数随余额放大：当前余额 ÷ 基准余额 ${num(m.lot_base, 0)}`) : '',
        m.floor ? item('离本金线', `<b class="${m.floor.distance < 0 ? 'down' : ''}">${delta(m.floor.distance, cur)}</b> <small>${pct(m.floor.pct, 1)}</small>`, `净值 − 本金线 ${num(m.floor.line)}`) : '',
        item('回撤 · 余额', `${num(m.dd_balance.pct * 100)}%`, `从起点余额起按已平仓成交算的峰谷回撤（${m.dd_balance.n} 笔），出入金不影响；不含持仓浮亏`),
        item('回撤 · 净值', eq && eq.n > 1 ? `${num(eq.pct * 100)}%` : '刚开始记', eq && eq.since ? `净值回撤只能靠快照：工作台每次读到就记一笔，从 ${mdhm(eq.since)} 开始` : '净值回撤只能靠快照，刚开始记'),
        term);
    }
  }
  if (!real && c.ea?.basis) rows.push(item('EA 依据', `<small>${esc(c.ea.basis)}</small>`, 'MT5 没法直接问 EA 在不在，在线是推断的'));
  const fresh = c.fetched_at ? `<p class="q-ts${stale ? ' stale' : ''}" data-id="${esc(c.id)}">${stale ? '数据已过期 · ' : ''}更新于 ${hms(c.fetched_at)} · ${ageText(age)}</p>` : '<p class="q-ts">还没有数据</p>';
  return `<dl>${rows.join('')}</dl>${fresh}`;
}

// 出错或拿的是旧数字：写在明细上面；默认视图里靠状态点和灰显看得出
const notice = (c, old) => (c.status === 'error' ? `<p class="q-err" role="status">${esc(c.error)}</p>` : old ? `<p class="q-old">下面是 ${mdhm(c.metrics_at)} 读到的旧数字</p>` : '');

// ---------- 主卡（真钱）和排行行（模拟） ----------

function heroHead(c, rng, now, open) {
  const v = c.view, short = isShort(c, rng, now);
  const sum = !v ? `${c.status === 'loading' ? '第一次读取还没完成' : c.metrics && !c.metrics.real?.capital ? '配置里没填本金 capital，画不了倍数' : '还没有曲线'}`
    : rng === 'today' ? `今天 <b class="${tone(v.change)}">${pct(v.change)}</b>`
    : `${rng === 'all' ? `<span class="q-opt" title="${esc(sinceTitle(c))}">${esc(sinceMd(c))} 起<i aria-hidden="true">·</i></span><span>已跑 ${span(v.days)}</span><i aria-hidden="true">·</i><span>累计` : `<span>近 ${span(v.days)}`} <b class="${tone(v.change)}">${pct(v.change)}</b></span><i aria-hidden="true">·</i><span>日均 <b class="${short ? 'thin' : tone(v.rate)}" title="${esc(`按天复利的日均增长率${short ? `。只跑了 ${span(ranOf(c, now))}，不满 ${MIN_DAYS} 天：样本太短，不代表长期` : ''}`)}">${pct(v.rate)}</b>${short ? ' <em>样本太短</em>' : ''}</span>`;
  return `<div class="q-hh"><h2 id="qHeroT">${esc(c.short)}<span class="q-tag">真钱</span></h2>${stPill(c)}
      <button type="button" class="q-more" data-focus="hero" aria-expanded="${open}" aria-controls="qHeroDet">明细${CHEVRON}</button></div>
    <div class="q-top"><div class="q-num"><span class="q-big${v ? '' : ' none'}" title="1 + 累计交易盈亏 ÷ 本金（每日固定本金，不复利）">${v ? mult(v.last) : '—'}</span><span class="q-unit">自起点倍数</span></div>
    <div class="q-txt"><p class="q-sum">${sum}</p>
    <p class="q-cav"><span title="倍数 = 1 + 累计交易盈亏 ÷ 本金；模拟策略是账户余额复利">每日固定本金，不复利</span><i aria-hidden="true">·</i><span title="${esc(DD_REAL)}"><span class="q-swatch" aria-hidden="true"></span>灰色<span class="q-opt">区域</span>是盈利回吐，不是本金亏损</span></p></div></div>`;
}

function row(c, rank, rng, now, age, stale, open) {
  const v = c.view, short = isShort(c, rng, now), old = c.metrics_at && c.status !== 'ok' && c.status !== 'loading';
  const ran = ranOf(c, now);
  // 顺序按要紧程度排；起点日期在手机上不显示
  const meta = [stale ? '<em class="warn">数据已过期</em>' : '', `已跑 ${span(ran)}`, short ? '<em>样本太短</em>' : '',
  ].filter(Boolean).join('<i aria-hidden="true">·</i>') + `<span class="q-opt" title="${esc(sinceTitle(c))}"><i aria-hidden="true">·</i>${esc(sinceMd(c))} 起</span>`;
  const rateTitle = rng === 'today' ? '今天 0 点到现在涨了多少'
    : `这段时间按天复利的日均增长率${v && v.days < 1 ? '（不足 1 天按 1 天算）' : ''}${short ? `。只跑了 ${span(ran)}，不满 ${MIN_DAYS} 天：样本太短，不代表长期` : ''}`;
  return `<li class="q-row${short ? ' short' : ''}${stale || old ? ' dim' : ''}${open ? ' open' : ''}" data-id="${esc(c.id)}">
    <button type="button" class="q-rb" data-focus="${esc(c.id)}" aria-expanded="${open}" aria-controls="qd-${esc(c.id)}">
      <span class="q-rk">${rank}</span>
      <span class="q-nm"><b title="${esc(c.name)} · ${esc(c.sub)}">${esc(c.short)}</b><small>${meta}</small></span>
      ${spark(v)}
      <span class="q-mx" title="净值 ÷ 起点余额（余额复利）">${v ? mult(v.last) : '—'}</span>
      <span class="q-rt" title="${esc(rateTitle)}"><b class="${short ? 'thin' : tone(v?.rate)}">${v ? pct(v.rate) : '—'}</b><small>${rng === 'today' ? '今天' : '日均'}</small></span>
      <span class="q-rs">${stPill(c)}${CHEVRON}</span>
    </button>
    <div class="q-det" id="qd-${esc(c.id)}"${open ? '' : ' hidden'}>${notice(c, old)}${details(c, rng, age, stale)}</div>
  </li>`;
}

// ---------- 页面 ----------

export async function render(root, alive) {
  let rng = RANGES.some(r => r[0] === localStorage.getItem(RANGE_KEY)) ? localStorage.getItem(RANGE_KEY) : 'all';
  const host = document.createElement('div');
  host.className = 'qx fit'; host.dataset.noI18n = '';
  host.innerHTML = `<div class="q-bar">
      <h1>量化</h1>
      <div class="q-seg" role="group" aria-label="时间范围">${RANGES.map(([k, t]) => `<button type="button" data-r="${k}" aria-pressed="${k === rng}">${t}</button>`).join('')}</div>
      <span class="sp"></span>
      <span class="q-live" id="qLive" role="status" aria-live="polite"><span class="live-dot" aria-hidden="true"></span><span id="qLiveT">读取中…</span></span>
      <span class="q-ro">全部只读</span>
    </div>
    <div class="q-main" id="qMain">
      <section class="q-hero" id="qHero" aria-labelledby="qHeroT">
        <div id="qHeroHead"></div>
        <div class="q-det" id="qHeroDet" hidden></div>
        <div class="q-plot" id="qPlot"><div class="q-tip" id="qTip" hidden></div></div>
      </section>
      <section class="q-sims" aria-labelledby="qSimsT">
        <div class="q-sh"><h2 id="qSimsT">模拟策略</h2><span>按日均增长排序</span></div>
        <p class="q-scap">账户余额复利 · 跑满 ${MIN_DAYS} 天之前灰显：样本太短，不代表长期</p>
        <ol class="q-list" id="qList"></ol>
      </section>
    </div>`;
  root.replaceChildren(host);
  const $ = s => host.querySelector(s);
  const list = $('#qList'), live = $('#qLive'), liveT = $('#qLiveT'), plot = $('#qPlot'), tip = $('#qTip'), heroHeadEl = $('#qHeroHead'), heroDet = $('#qHeroDet');

  let snap = null, gotAt = 0, geo = null, openId = null, heroOpen = false; // gotAt：浏览器收到这份快照的时刻，用来把「服务器读数的时间」换算成此刻的「N 秒前」
  const ageOf = c => Math.max(0, (snap.now - c.fetched_at) + (Date.now() - gotAt) / 1000);
  const staleAfter = () => Math.max(120, (snap.interval || 45) * 2.5);
  const realCard = () => snap.cards.find(c => c.kind === 'real');

  function drawChart() {
    const c = snap && snap.configured && realCard(), v = c?.view;
    const W = plot.clientWidth, H = plot.clientHeight;
    if (!v || v.points.length < 2 || W < 50 || H < 50) {
      plot.querySelector('svg')?.remove(); geo = null;
      if (!plot.querySelector('.q-none') && H >= 50) plot.insertAdjacentHTML('afterbegin', '<p class="q-none">还没有曲线：第一次读取完成后就会画出来。</p>');
      return;
    }
    plot.querySelector('.q-none')?.remove();
    geo = heroSvg(W, H, v);
    const tr = trough(v.points);
    const label = `${c.short} 倍数曲线：从 ×${v.points[0][1].toFixed(2)} 到 ×${v.last.toFixed(2)}${tr ? `，${md(tr.t)} 最深回吐到 ×${tr.v.toFixed(2)}（${pct(tr.dd, 1)}）` : ''}`;
    const svg = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${geo.svg}<g id="qCross"></g></svg>`;
    const old = plot.querySelector('svg');
    if (old) old.outerHTML = svg; else plot.insertAdjacentHTML('afterbegin', svg);
  }

  // 十字线：指到哪个时间，就写出那一刻的倍数和离最高点多少
  function cross(ev) {
    const svg = plot.querySelector('svg'), g = svg?.querySelector('#qCross');
    if (!geo || !g) return;
    const r = svg.getBoundingClientRect(), px = ev.clientX - r.left;
    if (px < geo.L || px > geo.R) { hideCross(); return; }
    const p = valueAt(geo.P, geo.x0 + (px - geo.L) / (geo.R - geo.L) * (geo.x1 - geo.x0));
    if (!p) { hideCross(); return; }
    g.innerHTML = `<line class="q-cross" x1="${px}" x2="${px}" y1="${geo.T}" y2="${geo.B}"/><circle class="q-endpt" cx="${px}" cy="${geo.Y(p[1])}" r="3.5"/>`;
    tip.innerHTML = `<b>${mdhm(p[0])}</b><span>倍数<em>×${p[1].toFixed(4)}</em></span><span>离最高点<em>${pct(p[2], 1)}</em></span>`;
    tip.hidden = false;
    const tw = tip.offsetWidth;
    tip.style.left = `${Math.max(4, Math.min(r.width - tw - 4, px + (px > r.width / 2 ? -tw - 14 : 14)))}px`;
  }
  const hideCross = () => { tip.hidden = true; const g = plot.querySelector('#qCross'); if (g) g.innerHTML = ''; };
  plot.addEventListener('pointermove', cross);
  plot.addEventListener('pointerleave', hideCross);
  new ResizeObserver(() => drawChart()).observe(plot);

  // 整块重画：数据、范围、过期状态或展开的那一行变了才画；画完把焦点还给原来那个按钮
  function paint() {
    const fk = document.activeElement?.dataset?.focus;
    const now = snap.now, byId = Object.fromEntries(snap.cards.map(c => [c.id, c]));
    const real = realCard();
    // 展开前记下图高：展开后图高不变，明细把下面的内容往下推（页面可以滚）
    if (!host.classList.contains('open') && plot.clientHeight) host.style.setProperty('--ph', `${plot.clientHeight}px`);
    host.classList.toggle('open', heroOpen || openId != null);
    $('#qHero').hidden = !real;
    if (real) {
      const age = real.fetched_at ? ageOf(real) : 0, stale = age > staleAfter(), old = real.metrics_at && real.status !== 'ok' && real.status !== 'loading';
      $('#qHero').classList.toggle('dim', stale || !!old);
      $('#qHero').classList.toggle('det', heroOpen);
      heroHeadEl.innerHTML = heroHead(real, snap.range, now, heroOpen);
      heroDet.innerHTML = notice(real, old) + details(real, snap.range, age, stale);
      heroDet.hidden = !heroOpen;
    }
    const sims = snap.order.map(id => byId[id]).filter(c => c && c.kind !== 'real');
    list.innerHTML = sims.map((c, i) => { const age = c.fetched_at ? ageOf(c) : 0; return row(c, i + 1, snap.range, now, age, age > staleAfter(), openId === c.id); }).join('');
    if (fk) host.querySelector(`[data-focus="${CSS.escape(fk)}"]`)?.focus();
    drawChart();
  }

  function draw() {
    if (!snap) return;
    if (!snap.configured) {
      $('#qMain').innerHTML = '<div class="q-empty">量化数据还没配置：把仓库根目录的 quant-live.example.json 复制成 data/quant-live.json，填好本机的 MT5 实例路径、起点和 Magic，重启工作台后刷新这页。</div>';
      return;
    }
    // 平时每秒只改「N 秒前」，不打断读数
    const sig = JSON.stringify([snap.range, snap.updated_at, openId, heroOpen, snap.cards.map(c => [c.id, c.fetched_at, c.status, c.fetched_at && ageOf(c) > staleAfter()])]);
    if (host._sig !== sig) { host._sig = sig; paint(); }
    tick();
  }

  function tick() {
    if (!snap || !snap.configured) return;
    for (const ts of host.querySelectorAll('.q-ts[data-id]')) {
      const c = snap.cards.find(x => x.id === ts.dataset.id);
      if (c && c.fetched_at) ts.textContent = `${ts.classList.contains('stale') ? '数据已过期 · ' : ''}更新于 ${hms(c.fetched_at)} · ${ageText(ageOf(c))}`;
    }
    const cs = snap.cards.filter(c => c.fetched_at), worst = cs.length ? Math.max(...cs.map(ageOf)) : null;
    const down = (Date.now() - gotAt) / 1000 > 45; // 取缓存本身连续失败：工作台后台可能挂了
    const bad = snap.cards.filter(c => c.status === 'error' || c.status === 'offline').length;
    const old = down || worst == null || worst > staleAfter();
    live.classList.toggle('off', old);
    liveT.textContent = down ? '连不上工作台，下面是旧数据' : worst == null ? '读取中…' : worst > staleAfter() ? `数据已过期（${ageText(worst)}）` : `实时 · 每 ${snap.interval} 秒${bad ? ` · ${bad} 个没读到` : ''}`;
  }

  async function poll() {
    const want = rng, d = await qget(`/api/quant?range=${want}`);
    if (!alive() || want !== rng) return; // 等的时候切了范围：丢掉旧范围的结果
    if (d) { snap = d; gotAt = Date.now(); draw(); } else tick();
  }

  host.querySelector('.q-seg').addEventListener('click', e => {
    const b = e.target.closest('button[data-r]');
    if (!b || b.dataset.r === rng) return;
    rng = b.dataset.r; localStorage.setItem(RANGE_KEY, rng);
    for (const x of host.querySelectorAll('.q-seg button')) x.setAttribute('aria-pressed', String(x.dataset.r === rng));
    poll();
  });
  // 明细：主卡一个开关；排行一次只展开一行（保证一屏放得下）
  host.addEventListener('click', e => {
    if (e.target.closest('.q-more')) heroOpen = !heroOpen;
    else { const b = e.target.closest('.q-rb'); if (!b) return; const id = b.closest('.q-row').dataset.id; openId = openId === id ? null : id; }
    draw();
  });

  await poll();
  if (!snap) $('#qMain').innerHTML = '<div class="q-empty">连不上工作台后台，稍后会自动再试。</div>';
  every(poll, 10000);
  every(tick, 1000);
}
