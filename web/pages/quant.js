// 量化页「账本」（2026-12-15 定稿样图 b2）：上半是真钱账户（今日 / 累计盈亏 + 一条倍数曲线，灰色区域 = 盈利回吐），
// 下半左边是每日盈亏日历（周一到周五 + 周合计），右边是模拟策略 2×2 卡（同一把尺的小曲线 + 三条达标门槛进度条）。
// 余额、持仓、回撤、终端这些明细收在抽屉里（点「明细」或点卡片），默认不展开。全部只读：没有任何交易或改设置的按钮。
// 数据来自 /api/quant?range=…（后端后台线程读 MT5，接口只回缓存）；这里每 10 秒取一次，每秒更新「N 秒前」。
// 门槛、警报都由后端给（thresholds / alerts），前端不写死任何一条线；缺字段就不画那一块，不拿默认值顶。
// 画图是手写 SVG，算数在 quant-chart.js（纯函数，有 node 测试）。页面正文是中文（data-no-i18n），样式在 quant.css 的 .qx 里。
import { every } from '../app.js';
import { ticks, decimals, trough, valueAt, pct, mult, span, calendar, tier, gate, sharedScale, principal, envelope, giveback, floorText, usable, pickCard, kfmt, nowMult } from '../quant-chart.js';

// 不用 ui.js 的 getJson：它失败会把「同步失败」挂到全站；这页自己安静地说明就行
const qget = url => fetch(url).then(r => (r.ok ? r.json() : null)).catch(() => null);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const p2 = n => String(n).padStart(2, '0');
const hm = t => { const d = new Date(t * 1000); return `${p2(d.getHours())}:${p2(d.getMinutes())}`; };
const hms = t => `${hm(t)}:${p2(new Date(t * 1000).getSeconds())}`;
const mdhm = t => { const d = new Date(t * 1000); return `${p2(d.getMonth() + 1)}-${p2(d.getDate())} ${hm(t)}`; };
const md = t => { const d = new Date(t * 1000); return `${p2(d.getMonth() + 1)}-${p2(d.getDate())}`; };
const sign = v => (v > 0 ? '+' : v < 0 ? '−' : '');
const abs = (v, dp) => Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp });
// 余额、净值这类数：保留负号（穿仓时是负的），缺了写「—」
const num = (v, dp = 2) => (v == null ? '—' : (+v.toFixed(dp) < 0 ? '−' : '') + abs(v, dp));
// 金额：+$142 / −$62 / $0；不是美元就把币种写在后面
const money = (v, cur = 'USD', dp = 0) => (v == null ? '—' : sign(+v.toFixed(dp)) + (cur === 'USD' ? '$' : '') + abs(v, dp) + (cur && cur !== 'USD' ? ' ' + esc(cur) : ''));
const tone = v => (v > 0 ? 'pos' : v < 0 ? 'neg' : 'zero');
const ageText = s => (s < 60 ? `${Math.max(0, Math.floor(s))} 秒前` : s < 3600 ? `${Math.floor(s / 60)} 分钟前` : `${Math.floor(s / 3600)} 小时前`);
const ymd = ms => new Date(ms).toISOString().slice(0, 10);
const pctT = v => `${+(Math.abs(v) * 100).toFixed(2)}%`; // 门槛和警戒线：照原样写，不四舍五入成整数（0.075 → 7.5%）

const RANGES = [['today', '今天'], ['7d', '7 天'], ['all', '自起点']];
const RANGE_KEY = 'quant-range';
const PICK_KEY = 'quant-pick'; // 上次选中的卡 id；默认和退回规则见 quant-chart.js 的 pickCard
const MIN_DAYS = 14; // 跑满这么多天之前，日均增长率只当参考（灰显 + 写明样本太短）
const WINDOW_DAYS = 56; // 接口 daily 只给近 56 个服务器日
const DD_REAL = '盈利回吐 = 累计盈利从高点回吐了多少（倍数 = 1 + 累计交易盈亏 ÷ 本金），不是账户里的钱跌了这么多：这个账户每天转入固定本金、收盘转出，不复利。';
const DD_SIM = '回撤 = 净值倍数从这段最高点跌了多少（倍数 = 净值 ÷ 起始余额，复利）';
const NOTE = { real: '每日固定本金，不复利；灰色区域是盈利回吐，不是本金亏损', sim: '倍数 = 净值 ÷ 起始余额，复利；灰色区域是离最高点的回撤' };
const KIND = { offline: '掉线', stale: '数据过期', dd: '回撤警戒', floor: '本金线警戒', stop_out: '强平' };
const STAMP = { offline: 'EA 掉线', stale: '数据过期', dd: '回撤超线', stop_out: '有强平' };
const MISSING = { days: '天数不足', avg_daily: '日均偏低', max_dd: '回撤超线' };
const EA = { on: '在线', unconfirmed: '未确认', off: '离线', unknown: '未知' };
const ALL = '*alerts'; // 抽屉里看全部警报（不是卡片 id）
const SERIES = ['#136F48', '#1C1917', '#78716C', '#A8A29E']; // 模拟小图的线色（样图 b2）

const ranOf = (c, now) => (c.since_ts ? (now - c.since_ts) / 86400 : 0);
const isShort = (c, rng, now) => rng !== 'today' && ranOf(c, now) < MIN_DAYS;
const sinceMd = c => (c.since || '').slice(5, 10);
const capOf = c => c.metrics?.real?.capital || null;
const cumOf = c => c.cum_pnl ?? c.metrics?.real?.cum_pnl ?? null;
// 倍数差 × 这个数 = 金额：真钱是每日本金（不复利），模拟是起始余额（倍数 = 净值 ÷ 起始余额）
const scaleOf = c => (c.kind === 'real' ? capOf(c) : c.metrics?.start_balance || null);
const ddWord = c => (c.kind === 'real' ? '回吐' : '回撤');

// ---------- 真钱曲线：倍数 + 历史最高包络 + 灰色回吐区 + 最深那次标注 ----------

function heroSvg(W, H, c, hot, ddWarn) {
  const v = c.view, P = v.points, narrow = W < 420, cap = scaleOf(c), cur = c.metrics?.currency || 'USD', dw = ddWord(c);
  const tiny = H < 80; // 矮手机：只剩一条小曲线，图例和横轴字让位
  const L = 46, R = W - 14, T = tiny ? 4 : narrow ? 17 : 20, B = H - (tiny ? 4 : narrow ? 19 : 22);
  const x0 = P[0][0], x1 = Math.max(P[P.length - 1][0], x0 + 3600);
  const pk = envelope(P); // 历史最高包络；回撤为 null 或碰到 0 的点用到这里为止的最高倍数
  const lo0 = Math.min(...P.map(p => p[1])), hi0 = Math.max(...pk), sp = Math.max(0.02, hi0 - lo0);
  const lo = lo0 - sp * 0.04, hi = hi0 + sp * 0.06;
  const yt = ticks(lo, hi, H < 150 ? 3 : 4), dp = decimals(yt.step);
  const X = t => L + (t - x0) / (x1 - x0) * (R - L), Y = y => T + (hi - y) / (hi - lo) * (B - T);
  const f = n => n.toFixed(1), out = [];
  let lastY = -Infinity;
  for (const t of yt.ticks) {
    if (t < lo || t > hi || Math.abs(Y(t) - lastY) < 14) continue; // 刻度字太挤就跳过
    lastY = Y(t);
    out.push(`<line class="q-gl" x1="${L}" x2="${R}" y1="${f(Y(t))}" y2="${f(Y(t))}"/>`,
      `<text class="q-ax" x="${L - 8}" y="${f(Y(t) + 3.5)}" text-anchor="end">×${t.toFixed(dp)}</text>`);
  }
  if (lo < 0.998 && hi > 1.002) out.push(`<line class="q-one" x1="${L}" x2="${R}" y1="${f(Y(1))}" y2="${f(Y(1))}"/>`);
  const line = P.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))} ${f(Y(p[1]))}`).join('');
  const env = P.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))} ${f(Y(pk[k]))}`).join('');
  const back = P.map((p, k) => `L${f(X(P[P.length - 1 - k][0]))} ${f(Y(P[P.length - 1 - k][1]))}`).join('');
  out.push(`<path class="q-gap" d="${env}${back}Z"/>`, `<path class="q-env" d="${env}"/>`, `<path class="q-line" d="${line}"/>`);
  const end = P[P.length - 1];
  out.push(`<circle class="q-end" cx="${f(X(end[0]))}" cy="${f(Y(end[1]))}" r="3.6"/>`);
  // 最深那次回吐：从包络到谷底一条虚线 + 空心圈 + 一句话；正在回吐且超了警戒线，就写「当前回吐 … 超警戒」
  const tr = v.max_dd == null ? null : trough(P, 0.005); // 后端不给最深回撤（倍数跌破 0）就不标，和卡片「—」一致
  if (tr) {
    const now = !tr.recovered && hot && ddWarn != null && -v.dd_now > ddWarn;
    // 「当前」用左边「当前回撤」格子同一个算法（giveback），「最深」按谷底算
    const wx = X(tr.t), wy = Y(tr.v), amt = cap ? ` ${money(now ? giveback(v, cap) : (tr.v - tr.from) * cap, cur)}` : '';
    const short = now ? `当前${dw}${amt} (${pct(v.dd_now, 1)})` : `最深${amt} (${pct(tr.dd, 1)})`;
    let text = now ? `当前${dw}${amt} (${pct(v.dd_now, 1)}) 超 ${pctT(ddWarn)} 警戒` : `最深${dw}${amt} (${pct(tr.dd, 1)}) · ${md(tr.t)}`;
    let right = narrow || wx > L + (R - L) * 0.54;
    if (narrow) text = short;
    else { // 估字宽（中文一个字号、其余约 0.6 个）：这边写不下换另一边，两边都写不下用短句
      const tw = s => [...s].reduce((a, ch) => a + (ch > '\u2e80' ? 11.5 : 7), 0);
      const room = r => (r ? Math.min(wx - 10, R - 4) - L : R - Math.max(wx + 10, L + 4));
      const fit = [[text, right], [text, !right], [short, right], [short, !right]].find(([t, r]) => tw(t) <= room(r));
      [text, right] = fit || [short, room(true) >= room(false)];
    }
    const lx = narrow ? R - 2 : right ? Math.min(wx - 10, R - 4) : Math.max(wx + 10, L + 4);
    const ly = tiny ? B - 1 : narrow ? B - 6 : Math.min(B - 10, Math.max(T + 16, wy + 18));
    out.push(`<line class="q-vl" x1="${f(wx)}" x2="${f(wx)}" y1="${f(Y(tr.from))}" y2="${f(wy)}"/>`,
      `<circle class="q-vc" cx="${f(wx)}" cy="${f(wy)}" r="4"/>`,
      `<text class="q-vt" x="${f(lx)}" y="${f(ly)}" text-anchor="${right ? 'end' : 'start'}">${text}</text>`);
  }
  // 横轴只标起、中、末
  const lab = t => (x1 - x0 < 2 * 86400 ? hm(t) : md(t));
  if (tiny) return { svg: out.join(''), Y, L, R, T, B, x0, x1, P, pk, tr, cap, cur };
  out.push(`<text class="q-ax" x="${L}" y="${H - 4}" text-anchor="start">${lab(x0)}</text>`);
  if (R - L > 200) out.push(`<text class="q-ax" x="${f((L + R) / 2)}" y="${H - 4}" text-anchor="middle">${lab((x0 + x1) / 2)}</text>`);
  out.push(`<text class="q-ax" x="${R}" y="${H - 4}" text-anchor="end">${lab(x1)}</text>`);
  out.push(`<g class="q-lg" transform="translate(${L + 6} 10)"><line x1="0" x2="14" y1="0" y2="0"/><text x="18" y="3.5">历史最高包络</text><rect x="88" y="-4" width="11" height="8" rx="1.5"/><text x="103" y="3.5">${c.kind === 'real' ? '盈利回吐' : '回撤'}</text></g>`);
  return { svg: out.join(''), Y, L, R, T, B, x0, x1, P, pk, tr, cap, cur };
}

// ---------- 模拟策略的小曲线：几张卡同一把尺，竖线是「天数」门槛 ----------

function miniSvg(c, sc, x0, color, gateDays, short) {
  const v = c.view, W = 180, H = 32;
  const X = t => 3 + (t - x0) / sc.span * (W - 8), Y = y => 3 + (sc.hi - y) / (sc.hi - sc.lo) * (H - 6), f = n => n.toFixed(2);
  const gx = gateDays != null && gateDays * 86400 < sc.span ? f(X(x0 + gateDays * 86400)) : null;
  const base = `<line class="q-m1" x1="3" x2="${W - 5}" y1="${f(Y(1))}" y2="${f(Y(1))}"/>${gx ? `<line class="q-mg" x1="${gx}" x2="${gx}" y1="3" y2="${H - 3}"/>` : ''}`;
  if (!usable(v) || v.points.length < 2) return `<svg class="q-msvg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${base}</svg>`;
  const P = v.points, d = P.map((p, k) => `${k ? 'L' : 'M'}${f(X(p[0]))} ${f(Y(p[1] / v.base))}`).join(''), e = P[P.length - 1];
  // 拉伸的 SVG 里圆会被压扁：末端点用零长线段 + 圆端点画
  return `<svg class="q-msvg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${base}<path class="q-ml${short ? ' short' : ''}" d="${d}" stroke="${color}"/><path class="q-mdot" d="M${f(X(e[0]))} ${f(Y(e[1] / v.base))}h0" stroke="${color}"/></svg>`;
}

// 一次都没读成功过 = metrics 为空（不管 status 是 loading / error / offline）：后端 qualify 是空架子（missing 全列），判不了达标，不看 missing
const unread = c => !c.metrics;
const UNREAD = { loading: '第一次读取中', error: '读取出错，还没读到过', offline: '终端没开，还没读到过' };

// 三条门槛进度条：满格 = 门槛的倍数（天数、日均 2 倍，回撤 1.5 倍），刻度线就是门槛
function gates(c, q, short) {
  const qa = c.qualify;
  if (!qa || !q) return '';
  if (unread(c)) return '<span class="q-gates none">数据不足，还判断不了达标</span>';
  const bar = (lbl, sl, g, fill, val, cls, title) => `<span class="q-gb" title="${esc(title)}"><span class="q-glb"><span class="l">${lbl}</span><span class="s">${sl}</span></span><span class="q-gt">${g ? `<i class="q-gf" style="width:${(g.frac * 100).toFixed(1)}%;background:${fill}"></i><i class="q-gk" style="left:${(g.tick * 100).toFixed(1)}%"></i>` : ''}</span><span class="q-gv ${cls}">${val}</span></span>`;
  const dPass = qa.days >= q.days, aPass = qa.avg_daily != null && qa.avg_daily >= q.avg_daily, ddPass = qa.max_dd != null && qa.max_dd <= q.max_dd;
  return `<span class="q-gates">${[
    bar('已跑天数', '天数', gate(qa.days, q.days, 2), dPass ? 'var(--pos)' : '#C8C0B4', `${Math.floor(qa.days)} 天`, dPass ? 'pass' : 'muted', `门槛 ≥${q.days} 天`),
    bar('日均增长', '日均', gate(qa.avg_daily, q.avg_daily, 2), short ? '#CFC7BB' : aPass ? 'var(--pos)' : 'var(--warn-bar)', pct(qa.avg_daily), short || qa.avg_daily == null ? 'muted' : aPass ? 'pass' : 'warn',
      short ? `样本太短，不代表长期（门槛 ≥${pct(q.avg_daily)}）` : `门槛 ≥${pct(q.avg_daily)}，按天复利`),
    bar('最大回撤', '回撤', gate(qa.max_dd, q.max_dd, 1.5), ddPass ? '#57534E' : 'var(--neg)', qa.max_dd == null ? '—' : pct(-qa.max_dd, 1), qa.max_dd == null ? 'muted' : ddPass ? '' : 'fail',
      `警戒线 ≤${pctT(q.max_dd)}（曲线、余额、净值回撤里最深的）`),
  ].join('')}</span>`;
}

// ---------- 抽屉里的明细 ----------

const kv = (k, v, cls = '', hint = '', full = false) => `<div class="q-kv${full ? ' full' : ''}"><div class="k">${k}</div><div class="v ${cls}">${v}</div>${hint ? `<div class="hint">${hint}</div>` : ''}</div>`;
const termText = (c, real) => (!c.terminal || !c.terminal.running ? ['没在运行', 'neg'] : !c.terminal.connected ? ['没连上服务器', 'neg']
  : ['已连服务器', '', `算法交易${c.terminal.algo ? '开' : '关'}`, !c.terminal.algo && !real ? 'neg' : '']);

function drawerBody(c, snap, alerts, age, stale) {
  const m = c.metrics, v = c.view, real = c.kind === 'real', cur = m?.currency || 'USD', th = snap.thresholds;
  const out = alerts.map(a => `<p class="q-dalert">${esc(a.text)}</p>`);
  if (c.status === 'error') out.push(`<p class="q-dalert">读取出错：${esc(c.error)}</p>`);
  else if (c.metrics_at && c.status !== 'ok' && c.status !== 'loading') out.push(`<p class="q-dnote">下面是 ${mdhm(c.metrics_at)} 读到的旧数字</p>`);
  const rows = [];
  if (m) {
    const t = termText(c, real), fl = m.positions?.floating;
    const term = kv('交易终端', `${t[0]}${t[2] ? ` · <span class="${t[3]}">${t[2]}</span>` : ''}`, t[1]);
    const pos = `${m.positions?.n ?? 0} 笔 · <span class="${tone(fl)}">${money(fl, cur, 2)}</span>${m.positions?.n_other ? ` <small>另 ${m.positions.n_other} 笔非本策略</small>` : ''}`;
    if (real) {
      const r = m.real || {};
      rows.push(kv('今日盈亏（已平仓）', money(m.today?.pnl, cur, 2), tone(m.today?.pnl), '已剔除入金和出金'),
        kv(`${esc((r.cum_from || '').slice(5))} 起累计`, money(cumOf(c), cur, 2), tone(cumOf(c)), r.flow_rows != null ? `不含 ${r.flow_rows} 笔入金/出金记账` : ''),
        r.capital ? kv('每日本金', `${num(r.capital, 0)} ${esc(cur)}`, '', '倍数 = 1 + 累计盈亏 ÷ 本金，不复利') : '',
        kv('持仓与浮动', pos),
        kv('强平', `今天 ${r.stop_out_today ?? 0} · 累计 ${r.stop_out_cum ?? 0}`, r.stop_out_today ? 'neg' : '', '按成交原因为 stop out 统计'),
        kv('余额 / 净值', `${num(m.balance)} / ${num(m.equity)}`),
        v ? kv(snap.range === 'all' ? '自起点最大回撤' : '这段最大回撤', `${pct(v.max_dd, 1)} <small>盈利回吐</small>`, '', DD_REAL, true) : '',
        term, kv('EA', '云端，本机看不到', 'muted', 'EA 在云端跑，掉线只看终端连接'));
    } else {
      const eq = m.dd_equity, q = th?.qualify, qa = c.qualify;
      rows.push(kv('账户余额', num(m.balance)), kv('账户净值', num(m.equity)),
        kv('起点', `${num(m.start_balance)} <small>${esc((m.start_time || '').slice(5))}</small>`, '', '倍数 = 净值 ÷ 起点余额，复利'),
        kv('今日盈亏（已平仓）', `${money(m.today?.pnl, cur, 2)} <small>${m.today?.n_deals ?? 0} 笔</small>`, tone(m.today?.pnl)),
        kv('持仓与浮动', pos, '', '', true),
        m.dd_balance ? kv('最大回撤 · 余额', pct(-m.dd_balance.pct, 1), '', '按已平仓成交算的峰谷，不含浮亏') : '',
        kv('最大回撤 · 净值', eq && eq.n > 1 ? pct(-eq.pct, 1) : '刚开始记', '', eq?.since ? `靠快照，从 ${mdhm(eq.since)} 开始记` : '靠快照'),
        m.floor ? kv(`本金线距离${th ? `（${pctT(th.floor_warn)} 警戒）` : ''}`, `${floorText(m.floor.pct).value} <small>${money(m.floor.distance, cur, 2)}</small>`,
          m.floor.pct <= 0 || (th && m.floor.pct < th.floor_warn) ? 'neg' : '', `净值 − 本金线 ${num(m.floor.line)}`, true) : '',
        m.lot_mult != null ? kv('手数倍数', `×${m.lot_mult.toFixed(4)}`, '', `余额 ÷ 基准 ${num(m.lot_base, 0)}`) : '',
        qa && q ? kv('达标情况', qa.pass ? '达标' : qa.missing.map(k => MISSING[k] || k).join('、'), qa.pass ? 'pos' : '', `门槛：≥${q.days} 天 · 日均 ≥${pct(q.avg_daily)} · 回撤 ≤${pctT(q.max_dd)}`) : '',
        term,
        kv('EA 在线（推断）', EA[c.ea?.state] || '未知', c.ea?.state === 'off' ? 'neg' : c.ea?.state === 'on' ? 'pos' : '', esc(c.ea?.basis || '')));
    }
  }
  out.push(`<div class="q-dgrid">${rows.join('')}</div>`);
  out.push(c.fetched_at ? `<p class="q-ts${stale ? ' stale' : ''}" data-id="${esc(c.id)}">${stale ? '数据已过期 · ' : ''}更新于 ${hms(c.fetched_at)} · ${ageText(age)}</p>` : '<p class="q-ts">还没有数据</p>');
  return out.join('');
}

// ---------- 页面 ----------

export async function render(root, alive, q) {
  let rng = RANGES.some(r => r[0] === localStorage.getItem(RANGE_KEY)) ? localStorage.getItem(RANGE_KEY) : 'all';
  // #/quant?pick=acc2 直接打开某张卡（不记住，接口里没有这张就当没给）；平时用上次选的
  let urlPick = q?.get('pick'), pick = null;
  try { pick = localStorage.getItem(PICK_KEY); } catch {}
  const host = document.createElement('div');
  host.className = 'qx fit'; host.dataset.noI18n = '';
  host.innerHTML = `<header class="q-mast">
      <h1>量化账本</h1>
      <p class="q-status" id="qStatus" role="status" aria-live="polite"><i class="q-sdot" aria-hidden="true"></i><span id="qStatusT">读取中…</span></p>
      <div class="q-seg" role="group" aria-label="时间范围">${RANGES.map(([k, t]) => `<button type="button" data-r="${k}" aria-pressed="${k === rng}">${t}</button>`).join('')}</div>
    </header>
    <section class="q-alerts" id="qAlerts" aria-label="警报" hidden></section>
    <div class="q-empty" id="qEmpty" hidden></div>
    <div class="q-ledger" id="qMain">
      <section class="q-hero" id="qHero" aria-labelledby="qRealT" hidden>
        <div class="q-stmt">
          <div class="q-sth"><h2 class="q-sec" id="qRealT">实盘账户</h2><span class="q-accs" id="qAcc"></span><button type="button" class="q-link" id="qRealMore">明细 ›</button></div>
          <div class="q-real" id="qReal"></div>
        </div>
        <div class="q-curve">
          <div class="q-ctop"><p class="q-who" id="qWho"></p><span class="q-cside" id="qCside"></span></div>
          <div class="q-plot" id="qPlot"><div class="q-tip" id="qTip" hidden></div></div>
          <p class="q-note" id="qNote"></p>
        </div>
      </section>
      <div class="q-lower">
        <section class="q-panel q-calp" aria-labelledby="qCalT">
          <div class="q-ph"><h2 class="q-sec" id="qCalT">每日盈亏</h2><span class="q-psub" id="qCalSub"></span></div>
          <div class="q-cal" id="qCal"></div>
          <div class="q-legend"><span>每格是当天已平仓盈亏；黑框是今天</span><span class="q-chips" aria-hidden="true">亏<i style="background:#B83227"></i><i style="background:#F4C4BF"></i><i style="background:#E9F5EE"></i><i style="background:#C2E6D3"></i><i style="background:#197A50"></i>赚</span></div>
        </section>
        <section class="q-panel q-simp" aria-labelledby="qSimT">
          <div class="q-ph"><h2 class="q-sec" id="qSimT">模拟策略备选池</h2><span class="q-psub" id="qSimSub"></span></div>
          <div class="q-sims" id="qSims"></div>
          <div class="q-rule" id="qRule"></div>
        </section>
      </div>
    </div>
    <dialog class="q-drawer" id="qDrawer" aria-labelledby="qDrT">
      <div class="q-dhead"><div><h2 class="q-dtitle" id="qDrT"></h2><p class="q-dsub" id="qDrSub"></p></div>
        <button type="button" class="q-dclose" id="qDrClose" aria-label="关闭明细">✕</button></div>
      <div class="q-dbody" id="qDrBody"></div>
    </dialog>`;
  root.replaceChildren(host);
  const $ = s => host.querySelector(s);
  const plot = $('#qPlot'), tip = $('#qTip'), cal = $('#qCal'), dlg = $('#qDrawer');

  let snap = null, gotAt = 0, geo = null, openId = null, weeks = 0, calW = 0; // gotAt：浏览器收到这份快照的时刻，把「服务器读数时间」换算成此刻的「N 秒前」
  const ageOf = c => Math.max(0, (snap.now - c.fetched_at) + (Date.now() - gotAt) / 1000);
  const staleAfter = () => snap.thresholds?.stale_s ?? Infinity; // 门槛不写死：后端没给就不判过期
  const realCard = () => snap.cards.find(c => c.kind === 'real');
  const ordered = () => (snap.order || snap.cards.map(c => c.id)).map(id => snap.cards.find(c => c.id === id)).filter(Boolean);
  const selCard = () => { const cs = ordered(), id = pickCard(cs, cs.some(c => c.id === urlPick) ? urlPick : pick); return snap.cards.find(c => c.id === id); };
  const alertsOf = id => (snap.alerts || []).filter(a => a.id === id);
  const hot = c => alertsOf(c.id).some(a => a.level === 'bad' || a.kind === 'dd'); // 真钱卡出事：卡片和曲线画红
  const weeksWanted = () => parseInt(getComputedStyle(cal).getPropertyValue('--weeks'), 10) || 5;

  function drawChart() {
    const c = snap && snap.configured && selCard(), v = c?.view;
    const W = plot.clientWidth, H = plot.clientHeight;
    plot.classList.toggle('hot', !!c && hot(c));
    if (!v || v.points.length < 2 || W < 80 || H < 36) {
      plot.querySelector('svg')?.remove(); geo = null;
      plot.querySelector('.q-none')?.remove();
      const why = !c ? '' : c.status === 'loading' ? '第一次读取还没完成' : c.kind === 'real' && !capOf(c) && c.metrics ? '配置里没填本金 capital，画不了倍数' : v && v.points.length >= 2 ? '' : '还没有曲线';
      if (why && H >= 30) plot.insertAdjacentHTML('afterbegin', `<p class="q-none">${why}</p>`);
      return;
    }
    plot.querySelector('.q-none')?.remove();
    geo = heroSvg(W, H, c, hot(c), snap.thresholds?.dd_warn);
    const label = `${c.short} 倍数曲线：从 ×${v.points[0][1].toFixed(3)} 到 ×${v.last.toFixed(3)}${geo.tr ? `，${md(geo.tr.t)} 最深${ddWord(c)}到 ×${geo.tr.v.toFixed(3)}（${pct(geo.tr.dd, 1)}）` : ''}`;
    const svg = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${geo.svg}<g id="qCross"></g></svg>`;
    const old = plot.querySelector('svg');
    if (old) old.outerHTML = svg; else plot.insertAdjacentHTML('afterbegin', svg);
  }

  // 十字线：指到哪个时间，就写那一刻的倍数和离高点多少
  function cross(ev) {
    const svg = plot.querySelector('svg'), g = svg?.querySelector('#qCross');
    if (!geo || !g) return;
    const r = svg.getBoundingClientRect(), px = ev.clientX - r.left;
    if (px < geo.L || px > geo.R) { hideCross(); return; }
    const p = valueAt(geo.P, geo.x0 + (px - geo.L) / (geo.R - geo.L) * (geo.x1 - geo.x0));
    if (!p) { hideCross(); return; }
    g.innerHTML = `<line class="q-chl" x1="${px}" x2="${px}" y1="${geo.T}" y2="${geo.B}"/><circle class="q-chdot" cx="${px}" cy="${geo.Y(p[1])}" r="4.2"/>`;
    const off = p[1] - geo.pk[geo.P.indexOf(p)]; // valueAt 返回的就是 P 里的那一项
    tip.innerHTML = `<span>${geo.x1 - geo.x0 < 2 * 86400 ? hm(p[0]) : mdhm(p[0])}</span><b>×${p[1].toFixed(3)}</b><span>${p[2] == null ? '' : p[2] > -1e-6 ? '创最高点' : `离高点${geo.cap ? ' ' + money(off * geo.cap, geo.cur) : ''} (${pct(p[2], 1)})`}</span>`;
    tip.hidden = false;
  }
  const hideCross = () => { tip.hidden = true; const g = plot.querySelector('#qCross'); if (g) g.innerHTML = ''; };
  plot.addEventListener('pointermove', cross);
  plot.addEventListener('pointerdown', cross);
  plot.addEventListener('pointerleave', hideCross);
  new ResizeObserver(() => { if (snap?.configured) drawChart(); }).observe(plot);
  // 日历显示几周由 CSS 按屏幕定（--weeks），窗口变了就重排
  new ResizeObserver(() => { if (!snap?.configured) return; fitAlerts(); if (weeksWanted() !== weeks || cal.clientWidth !== calW) paintCal(); }).observe(host);
  document.fonts?.ready.then(() => { if (alive() && snap?.configured) paintCal(); }); // 日历金额按字宽挑写法：字体换好后再量一次

  function paintStatus() {
    const st = $('#qStatus'), t = $('#qStatusT');
    const down = (Date.now() - gotAt) / 1000 > 45; // 取缓存本身连续失败：工作台后台可能挂了
    const cs = snap.cards.filter(c => c.fetched_at), worst = cs.length ? Math.max(...cs.map(ageOf)) : null;
    const al = snap.alerts, at = snap.updated_at ? ` · 更新于 ${hm(snap.updated_at)}` : '';
    let text, cls = '';
    if (down) { text = '连不上工作台，下面是旧数据'; cls = 'warn'; }
    else if (worst == null) text = '读取中…';
    else if (al && al.length) { text = `${al.length} 项异常${at}`; cls = 'bad'; }
    else if (!al && worst > staleAfter()) { text = `数据已过期（${ageText(worst)}）`; cls = 'warn'; }
    else if (al) text = `全部正常 · ${snap.cards.filter(c => c.kind !== 'real' && c.ea?.state === 'on').length} 个 EA 在线（推断）${at}`;
    else text = `实时 · 每 ${snap.interval} 秒${at}`; // 后端没给 alerts：不敢说「全部正常」
    if (t.textContent !== text) t.textContent = text;
    st.className = `q-status ${cls}`;
  }

  const alertLi = (a, byId) => `<li class="q-aent"><span class="q-chip${a.level === 'bad' ? '' : ' warn'}">${KIND[a.kind] || '异常'}</span><span class="q-atext">${esc(a.text)}</span>${byId[a.id] ? `<button type="button" class="q-ago" data-open="${esc(a.id)}" aria-label="查看 ${esc(byId[a.id].short)} 明细">查看 →</button>` : ''}</li>`;
  function paintAlerts() {
    const box = $('#qAlerts'), al = snap.alerts || [], byId = Object.fromEntries(snap.cards.map(c => [c.id, c]));
    box.hidden = !al.length;
    host.classList.toggle('alerting', al.length > 0);
    box.innerHTML = al.length ? `<ul class="q-alist">${al.map(a => alertLi(a, byId)).join('')}</ul><button type="button" class="q-ago q-amore" data-open="${ALL}" hidden>全部 ${al.length} 项 →</button>` : '';
    fitAlerts();
  }
  // 警报条只占一行（样图 b2）：放不下的从后往前收起（警报已按轻重排好），收起了就露「全部 N 项」，点开在抽屉里看
  function fitAlerts() {
    const list = $('#qAlerts .q-alist'), more = $('#qAlerts .q-amore');
    if (!list || $('#qAlerts').hidden) return;
    const items = [...list.children];
    const over = () => list.scrollWidth > list.clientWidth + 1;
    for (const li of items) li.hidden = false;
    list.classList.remove('tight');
    more.hidden = true;
    if (!over()) return;
    more.hidden = false;
    for (let k = items.length - 1; k > 0 && over(); k--) items[k].hidden = true;
    list.classList.toggle('tight', over()); // 只剩一条还放不下（手机）：让它折行
  }

  // 真钱卡的切换按钮：电脑放在上半标题旁，手机放进大数字卡的卡头（标题行在手机上让位）
  const accBtn = (r, on) => `<button type="button" class="q-acc" data-pick="${esc(r.id)}" aria-pressed="${on}" title="看 ${esc(r.short)} 的曲线和日历"><i aria-hidden="true"></i>${esc(r.short)}</button>`;

  // 上半：选中的那张卡（真钱按本金算、日均写金额；模拟按复利算、日均是几何日均）
  function paintHero(c) {
    const now = snap.now, v = c.view, m = c.metrics, real = c.kind === 'real', cur = m?.currency || 'USD', short = isShort(c, snap.range, now), h = hot(c);
    const age = c.fetched_at ? ageOf(c) : 0, stale = age > staleAfter();
    const today = m?.today?.pnl, cum = cumOf(c), t = termText(c, real), r = realCard();
    const pr = real ? principal(v, capOf(c), snap.range === 'all' ? cum : null) : null; // 真钱按本金：这段 % 和日均（金额）
    const gb = giveback(v, scaleOf(c)), ddAmt = gb == null ? '' : money(gb, cur) + ' ';
    const ddHot = alertsOf(c.id).some(a => a.kind === 'dd'), ddTitle = real ? DD_REAL : DD_SIM, dw = ddWord(c);
    const chg = real ? pr?.chg : v?.change;
    const daily = real ? `日均 ${money(pr?.daily, cur, 1)}` : `日均 ${pct(v?.rate)}`;
    const ft = m?.floor ? floorText(m.floor.pct) : null, fw = snap.thresholds?.floor_warn;
    const ddNow = `<div title="${esc(ddTitle)}"><dt>当前${dw}</dt><dd class="${ddHot ? 'neg' : ''}">${v?.dd_now == null ? '—' : v.dd_now <= -5e-4 ? `${ddAmt}${pct(v.dd_now, 1)}` : '在高点'}</dd></div>`;
    const ddMax = `<div title="${esc(ddTitle)}"><dt>${snap.range === 'all' ? '自起点最深' : '这段最深'}</dt><dd>${v?.max_dd == null ? '—' : pct(v.max_dd, 1)}</dd></div>`;
    const posCell = `<div><dt>持仓 · 浮动</dt><dd>${m ? `${m.positions?.n ?? 0} 笔 <span class="${tone(m.positions?.floating)}">${money(m.positions?.floating, cur)}</span>` : '—'}</dd></div>`;
    const cells = real ? [posCell, ddNow, ddMax,
      `<div><dt>强平</dt><dd class="${m?.real?.stop_out_today ? 'neg' : ''}">今天 ${m?.real?.stop_out_today ?? '—'} · 累计 ${m?.real?.stop_out_cum ?? '—'}</dd></div>`,
      `<div><dt>终端</dt><dd class="${t[1]}">${t[0]}</dd></div>`,
      '<div title="EA 在云端跑，本机读不到它在不在；掉线只看终端连接"><dt>EA</dt><dd class="muted">云端，本机看不到</dd></div>']
      : [`<div><dt>余额 · 净值</dt><dd>${m ? `${num(m.balance, 0)} / ${num(m.equity, 0)}` : '—'}</dd></div>`, posCell, ddNow, ddMax,
        ft ? `<div title="净值 − 本金线 ${esc(num(m.floor.line))}"><dt>本金线</dt><dd class="${ft.bad || (fw != null && m.floor.pct < fw) ? 'neg' : ''}">${ft.bad ? ft.value : `距 ${ft.value}`}</dd></div>`
          : `<div><dt>本金线</dt><dd class="muted">${m ? '没设' : '—'}</dd></div>`, // 没读到数据时不知道设没设
        `<div title="${esc(c.ea?.basis || '')}"><dt>EA（推断）</dt><dd class="${c.ea?.state === 'off' ? 'neg' : c.ea?.state === 'on' ? 'pos' : 'muted'}">${EA[c.ea?.state] || '未知'}</dd></div>`];
    const tag = h ? '有警报' : real ? (c.sub ? '参考' : '真钱') : '模拟';
    $('#qReal').innerHTML = `<div class="q-rcard${h ? ' hot' : ''}${stale || c.status === 'error' ? ' dim' : ''}">
        <div class="q-rhead"><span class="q-rname"><i aria-hidden="true"></i>${esc(c.short)}</span><span class="q-rtag${h ? ' hot' : ''}"${real && c.sub ? ` title="${esc(c.sub)}"` : ''}>${tag}</span>${r ? accBtn(r, r === c) : ''}<button type="button" class="q-link q-rmore" data-open="${esc(c.id)}" aria-label="${esc(c.short)} 明细">明细 ›</button></div>
        <div class="q-rnums"><div class="q-n"><div class="k">今日盈亏</div><div class="v ${tone(today)}">${money(today, cur)}</div></div>
          <div class="q-n"><div class="k">累计盈亏</div><div class="v">${money(cum, cur)}</div></div></div>
        <div class="q-rfoot"><span>${v ? `${mult(nowMult(c), 3)} · ${snap.range === 'today' ? '今天' : span(v.days)}` : '还没有曲线'}</span>
          <span${short ? ` class="thin" title="只跑了 ${span(ranOf(c, now))}，不满 ${MIN_DAYS} 天：样本太短，不代表长期"` : ''}>${v ? (snap.range === 'today' ? `今天 ${pct(chg)}` : `${daily}${short ? ' · 样本太短' : ''}`) : ''}</span></div>
      </div>
      <dl class="q-rkv">${cells.join('')}</dl>
      ${c.fetched_at ? `<p class="q-ts${stale ? ' stale' : ''}" data-id="${esc(c.id)}">${stale ? '数据已过期 · ' : ''}更新于 ${hms(c.fetched_at)} · ${ageText(age)}</p>` : '<p class="q-ts">还没有数据</p>'}`;
    $('#qRealT').textContent = real ? '实盘账户' : '模拟策略'; // 模拟数据不挂在「实盘账户」下
    $('#qAcc').innerHTML = r ? accBtn(r, r === c) : '';
    $('#qRealMore').dataset.open = c.id;
    $('#qRealMore').setAttribute('aria-label', `${c.short} 明细`);
    $('#qWho').innerHTML = `${esc(c.short)} · 倍数与${real ? '盈利回吐' : '回撤'} <span>${v ? (snap.range === 'all' ? `${span(v.days)}（${esc(sinceMd(c))} 起）` : snap.range === '7d' ? '近 7 天' : '今天') : ''}</span>`;
    $('#qCside').innerHTML = v ? `这段 <b class="${tone(chg)}">${pct(chg)}</b>` : '';
    $('#qNote').textContent = NOTE[real ? 'real' : 'sim'];
  }

  function paintCal() {
    const c = selCard();
    weeks = weeksWanted(); calW = cal.clientWidth;
    if (!c) { cal.innerHTML = ''; $('#qCalT').textContent = '每日盈亏'; $('#qCalSub').textContent = ''; return; }
    const today = ymd((snap.now + (c.tz || 0) * 3600) * 1000);
    const win = ymd(Date.parse(today + 'T00:00:00Z') - (WINDOW_DAYS - 1) * 86400000);
    const since = (c.since || '').slice(0, 10), has = Array.isArray(c.daily);
    // 没有 daily：整片画空格（起点设成今天之后），不当成「每天都是 0」
    const from = !has ? '9999-12-31' : since > win ? since : win;
    const cur = c.metrics?.currency || 'USD';
    const { weeks: W, maxAbs } = calendar(has ? c.daily : [], today, from, weeks);
    $('#qCalT').textContent = `每日盈亏 · ${c.short}`;
    const usd = cur === 'USD';
    // 金额三种写法，整张日历用同一种：完整（+13,192 USC）→ 去掉币种（+13,192，币种写进副标题）→ 紧凑（+13.2k）。
    // 从完整的开始试，有一格放不下就整张换下一种；完整数字一直在格子的 title 里，抽屉里也有
    const amtAt = (v, lv) => (lv === 0 ? money(v, cur) : lv === 1 ? sign(+v.toFixed(0)) + (usd ? '$' : '') + abs(v, 0) : kfmt(v).replace(/^([+−]?)/, `$1${usd ? '$' : ''}`));
    const head = `<div class="q-chd" aria-hidden="true"><span>周一</span><span>周二</span><span>周三</span><span>周四</span><span>周五</span><span class="wk">周合计</span></div>`;
    const build = lv => head + W.map(w => `<div class="q-wk">${w.days.map(d => {
        const cls = d.state === 'trade' ? tier(d.pnl, maxAbs) : d.state === 'zero' ? 'zero' : 'empty';
        const amt = d.state === 'trade' || d.state === 'zero' ? amtAt(d.pnl, lv) : d.state === 'future' ? '未开' : '—';
        const full = d.state === 'trade' || d.state === 'zero' ? money(d.pnl, cur) : amt;
        return `<div class="q-day ${cls}${d.today ? ' today' : ''}" title="${d.d}${d.today ? '（今天）' : ''} ${full}${d.n ? ` · ${d.n} 笔` : ''}"><span class="dd">${d.d.slice(5)}</span><span class="da">${amt}</span></div>`;
      }).join('')}<div class="q-wsum"${w.sum == null ? '' : ` title="${w.mon.slice(5)} 那周合计 ${money(w.sum, cur)}"`}><span class="t">周计</span><span class="v ${w.sum ? tone(w.sum) : ''}">${w.sum == null ? '—' : amtAt(w.sum, lv)}</span></div></div>`).join('');
    let lv = 0;
    for (; lv < 3; lv++) {
      cal.innerHTML = build(lv);
      // 只量金额那段文字，不量格子本身：周合计靠右对齐，溢出往左跑，格子的 scrollWidth 看不出来
      if (lv === 2 || ![...cal.querySelectorAll('.q-day, .q-wsum')].some(e => { const cs = getComputedStyle(e), room = e.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight); return [...e.querySelectorAll('.da, .v')].some(k => k.scrollWidth > room + .5); })) break;
    }
    $('#qCalSub').innerHTML = has ? `近 ${weeks} 周交易日<span class="q-opt">（${W[0].days[0].d.slice(5)} 至 ${W[W.length - 1].days[4].d.slice(5)}）</span> · 含周合计${lv && !usd ? ` · ${esc(cur)}` : ''}` : '还没有每日数据';
  }

  function paintSims() {
    const now = snap.now, q = snap.thresholds?.qualify, fw = snap.thresholds?.floor_warn;
    const sims = ordered().filter(c => c.kind !== 'real'), selId = selCard()?.id;
    $('#qSims').classList.toggle('many', sims.length > 4); // 多于 4 张：电脑排 3 列
    const all = snap.range === 'all';
    const t0 = Math.min(...sims.map(c => c.view?.t0 ?? Infinity));
    const x0s = sims.map(c => (all ? c.since_ts || c.view?.t0 : t0) || 0);
    const sc = sharedScale(sims.map(c => c.view), x0s);
    $('#qSimSub').innerHTML = !sims.length ? '' : `同刻度 ×${sc.lo.toFixed(2)}–${sc.hi.toFixed(2)}${all && q ? '<span class="q-opt"> · 竖线是天数门槛</span>' : ''}`;
    $('#qRule').innerHTML = q ? `<span>门槛：天数 ≥${q.days} 天 · 日均 ≥${pct(q.avg_daily)} · 回撤 ≤${pctT(q.max_dd)}</span><span>不满 ${MIN_DAYS} 天灰显日均</span>` : '<span>后端还没给门槛，进度条先不画</span>';
    $('#qSims').innerHTML = sims.map((c, i) => {
      const al = alertsOf(c.id), short = isShort(c, 'all', now), qa = c.qualify, m = c.metrics;
      const a0 = al.find(a => !(unread(c) && a.kind === 'stale')); // 从没读到过：印章写「数据不足」，不写「数据过期」
      const ft = m?.floor ? floorText(m.floor.pct) : null;
      const stamp = a0 ? `<span class="q-stamp alert">${a0.kind === 'floor' && ft ? ft.stamp : STAMP[a0.kind] || '异常'}</span>`
        : unread(c) ? '<span class="q-stamp short">数据不足</span>'
        : qa?.pass ? '<span class="q-stamp pass">达标</span>'
        : short ? '<span class="q-stamp short">样本太短</span>'
        : qa?.missing?.length ? `<span class="q-stamp fail">${MISSING[qa.missing[0]] || '未达标'}</span>` : '';
      const floor = ft ? `<span class="q-floor${ft.bad ? ' bad' : fw != null && m.floor.pct < fw ? ' warn' : ''}"> · <span class="lg">${ft.line}</span><span class="sm">${ft.tiny}</span></span>` : '';
      const stale = c.fetched_at && ageOf(c) > staleAfter();
      const on = c.id === selId;
      return `<button type="button" class="q-sim${al.length ? ' broken' : qa?.pass ? ' ok' : ''}${stale || c.status === 'error' ? ' dim' : ''}${on ? ' sel' : ''}" data-pick="${esc(c.id)}" aria-pressed="${on}">
        <span class="q-stop"><span class="q-sid"><span class="q-sname">${esc(c.short)}</span><span class="q-sstart">${unread(c) ? UNREAD[c.status] || '还没读到数据' : `${esc(sinceMd(c))} 起 · ${nowMult(c) != null ? mult(nowMult(c), 3) : '—'}${floor}`}</span></span>${stamp}</span>
        <span class="q-mini"><span class="q-mtag" aria-hidden="true">×1.0 线</span>${miniSvg(c, sc, x0s[i], al.length ? '#B83227' : SERIES[i % SERIES.length], all && q ? q.days : null, short)}${!unread(c) && !usable(c.view) ? '<span class="q-mnone" aria-hidden="true">—</span>' : ''}</span>
        ${gates(c, q, short)}
      </button>`;
    }).join('') || '<p class="q-none">还没有模拟策略</p>';
  }

  function paintDrawer() {
    if (!dlg.open || !openId) return;
    if (openId === ALL) {
      const al = snap.alerts || [], byId = Object.fromEntries(snap.cards.map(c => [c.id, c]));
      $('#qDrT').textContent = '全部警报';
      $('#qDrSub').textContent = `${al.length} 项${snap.updated_at ? ` · 更新于 ${hm(snap.updated_at)}` : ''}`;
      $('#qDrBody').innerHTML = al.length ? `<ul class="q-alist q-dall">${al.map(a => alertLi(a, byId)).join('')}</ul>` : '<p class="q-none">现在没有警报</p>';
      return;
    }
    const c = snap.cards.find(x => x.id === openId);
    if (!c) { dlg.close(); return; }
    const age = c.fetched_at ? ageOf(c) : 0;
    $('#qDrT').textContent = c.name || c.short;
    $('#qDrSub').textContent = `${c.kind === 'real' ? '真钱' : '模拟'}${c.sub ? ` · ${c.sub}` : ''}${c.since ? ` · ${sinceMd(c)} 起（${span(ranOf(c, snap.now))}）` : ''}`;
    $('#qDrBody').innerHTML = drawerBody(c, snap, alertsOf(c.id), age, age > staleAfter());
  }

  // 同一个 data-open 会出现在警报条、真钱卡、模拟卡好几处：按所在区域和类名认回原来那个
  const spotOf = el => {
    const k = el?.dataset?.open != null ? 'open' : el?.dataset?.pick != null ? 'pick' : null;
    if (!k) return null;
    if (el.id) return `#${el.id}`;
    const box = el.closest('[id]');
    return `${box ? `#${box.id} ` : ''}.${el.classList[0]}[data-${k}="${CSS.escape(el.dataset[k])}"]`;
  };
  const shown = el => el?.isConnected && el.checkVisibility?.() !== false;
  const refocus = (el, sel) => { const t = shown(el) ? el : sel && [...host.querySelectorAll(sel)].find(shown); t?.focus(); return t; };
  let trig = null, trigSel = null;

  function paint() {
    const fk = spotOf(document.activeElement), fr = document.activeElement?.dataset?.r;
    const sel = selCard();
    host.classList.toggle('no-real', !sel); // 一张卡都没有：没有上半，日历多给几周
    $('#qHero').hidden = !sel;
    paintAlerts();
    if (sel) paintHero(sel);
    paintCal();
    paintSims();
    paintDrawer();
    // 手机上按下的 acc2 小签会收起：焦点退到这块的「明细」，不掉回页首
    if (fk && !dlg.open) refocus(null, fk) || refocus(null, '#qReal .q-rmore, #qRealMore');
    else if (fr) host.querySelector(`[data-r="${CSS.escape(fr)}"]`)?.focus();
    drawChart();
  }

  // 没配置、连不上时只换提示块，#qMain 里的结构留着，之后读到数据还能直接画
  function empty(text) {
    $('#qEmpty').hidden = !text; $('#qMain').hidden = !!text;
    if (text) { $('#qEmpty').textContent = text; host._sig = null; }
  }

  function draw() {
    if (!snap) return;
    if (!snap.configured) {
      empty('量化数据还没配置：把仓库根目录的 quant-live.example.json 复制成 data/quant-live.json，填好本机的 MT5 实例路径、起点和 Magic，重启工作台后刷新这页。');
      $('#qStatusT').textContent = '没配置';
      return;
    }
    empty(null);
    // 平时每秒只改「N 秒前」，不打断读数和悬停
    const sig = JSON.stringify([snap.range, snap.updated_at, snap.alerts, snap.cards.map(c => [c.id, c.fetched_at, c.status, c.fetched_at && ageOf(c) > staleAfter()])]);
    if (host._sig !== sig) { host._sig = sig; paint(); }
    tick();
  }

  function tick() {
    if (!snap || !snap.configured) return;
    for (const ts of host.querySelectorAll('.q-ts[data-id]')) {
      const c = snap.cards.find(x => x.id === ts.dataset.id);
      if (c && c.fetched_at) ts.textContent = `${ts.classList.contains('stale') ? '数据已过期 · ' : ''}更新于 ${hms(c.fetched_at)} · ${ageText(ageOf(c))}`;
    }
    paintStatus();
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
  // 明细抽屉：<dialog> 自带 Esc 关闭和焦点锁定；点背景也关
  // 选卡：上半和日历切到这张，记住它；「明细」是另一个按钮，照旧开抽屉
  host.addEventListener('click', e => {
    const b = e.target.closest('[data-pick]');
    if (!b || !snap) return;
    pick = b.dataset.pick; urlPick = null;
    paint();
    try { localStorage.setItem(PICK_KEY, pick); } catch {} // 存不了（无痕、配额满）只是下次不记得
  });
  host.addEventListener('click', e => {
    const b = e.target.closest('[data-open]');
    if (!b || !snap) return;
    openId = b.dataset.open;
    if (!dlg.open) { trig = b; trigSel = spotOf(b); dlg.showModal(); }
    paintDrawer();
  });
  $('#qDrClose').addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', e => {
    if (e.target !== dlg) return;
    const r = dlg.getBoundingClientRect(); // 抽屉自己的空白处也是 target === dlg：按坐标判断是不是点在背景上
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dlg.close();
  });
  dlg.addEventListener('close', () => { openId = null; refocus(trig, trigSel); trig = trigSel = null; });

  await poll();
  if (!alive()) return; // 第一次请求还没回来就离开了这页：不再登记定时器
  if (!snap) { empty('连不上工作台后台，稍后会自动再试。'); $('#qStatusT').textContent = '连不上工作台'; $('#qStatus').className = 'q-status warn'; }
  every(poll, 10000);
  every(tick, 1000);
}
