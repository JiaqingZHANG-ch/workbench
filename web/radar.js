// AI 前沿雷达纯计算与格式化函数（无 DOM 依赖，配有 tests/radar.test.mjs 单元测试）

export function escHtml(s) {
  return String(s ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function fmtNum(n) {
  return Number(n || 0).toLocaleString('en-US');
}

export function fmtCompact(n) {
  const v = Number(n || 0);
  if (Math.abs(v) >= 10000) {
    const k = v / 1000;
    return `${k >= 100 ? Math.round(k) : Number(k.toFixed(1))}k`;
  }
  return fmtNum(v);
}

export function fmtTimeHM(iso) {
  if (!iso) return '从没更新过';
  const m = String(iso).match(/T(\d{2}:\d{2})/);
  return m ? m[1] : String(iso);
}

export function fmtPostedAt(iso) {
  if (!iso) return '';
  const m = String(iso).match(/(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/);
  if (!m) return String(iso);
  return `${m[2]}-${m[3]} ${m[4]}`;
}

export function splitRepo(title) {
  const s = String(title || '');
  const i = s.indexOf('/');
  if (i < 0) return { owner: '', repo: s };
  return { owner: s.slice(0, i), repo: s.slice(i + 1) };
}

export function summaryText(item) {
  if (!item) return '';
  return item.one_liner || item.desc || '';
}

export function streakLabel(days) {
  const n = Number(days || 0);
  return n >= 2 ? `还在涨 · 第 ${n} 天` : '';
}

export function rankBadge(item) {
  if (!item || item.rank_prev == null) {
    return { kind: 'new', text: '新上榜', label: '新上榜' };
  }
  const diff = item.rank_prev - item.rank;
  if (diff > 0) return { kind: 'up', text: `↑${diff}`, label: `上升 ${diff} 名` };
  if (diff < 0) return { kind: 'down', text: `↓${-diff}`, label: `下降 ${-diff} 名` };
  return { kind: 'flat', text: '—', label: '排名持平' };
}

export function sparkInfo(spark) {
  if (!Array.isArray(spark) || spark.length === 0) {
    return { empty: true, label: '首日收录', values: [] };
  }
  return { empty: false, label: '', values: spark.map(Number) };
}

export function metricLabel(item) {
  const m = (item && item.metric) || {};
  if (m.kind === 'stars_today') {
    return { primary: `+${fmtNum(m.value)}`, unit: '★ 今天', total: `总 ${fmtNum(m.total)} ★` };
  }
  if (m.kind === 'stars_week') {
    return { primary: `+${fmtNum(m.value)}`, unit: '★ 本周', total: `总 ${fmtNum(m.total)} ★` };
  }
  return { primary: fmtNum(m.value), unit: '赞', total: '' };
}

// 合同约定：id 含 '/'（如 gh:owner/repo），拼 URL 时不编码
export function itemUrl(id) {
  return `/api/radar/items/${id}`;
}

export function itemStateUrl(id) {
  return `/api/radar/items/${id}/state`;
}

export function boardUrl(board) {
  return `/api/radar?board=${board}`;
}

export function topItems(items, limit = 10) {
  return Array.isArray(items) ? items.slice(0, limit) : [];
}

export function updatedLabel(boardObj) {
  if (!boardObj || !boardObj.as_of) {
    return { stale: true, text: '从没更新过' };
  }
  const hm = fmtTimeHM(boardObj.as_of);
  if (boardObj.stale) {
    return { stale: true, text: `数据过期 · 上次 ${hm}` };
  }
  return { stale: false, text: `更新于 ${hm}` };
}

export function safeUrl(u) {
  return typeof u === 'string' && /^https?:\/\//i.test(u) ? u : '';
}

export function homeRadarMetric(item) {
  const val = item?.metric?.value;
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    return { hasVal: false, compact: '—', full: '—' };
  }
  return { hasVal: true, compact: `+${fmtCompact(val)}`, full: `+${fmtNum(val)}` };
}

export function xEmptyState(boardObj, netErr = '') {
  if (netErr) {
    return { title: 'X 热点读取失败', message: String(netErr) };
  }
  if (boardObj && boardObj.error) {
    return { title: 'X 热点榜暂不可用', message: String(boardObj.error) };
  }
  if (!boardObj || !boardObj.as_of) {
    return { title: 'X 热点榜', message: 'X 热点还没抓过' };
  }
  return { title: 'X 热点榜', message: '本期未收录到 X 热点' };
}

export function sparkGeometry(spark, { width = 92, height = 28, large = false } = {}) {
  const info = sparkInfo(spark);
  if (info.empty) return null;
  const padX = 4;
  const padY = large ? 7 : 4;
  const vals = info.values.length === 1 ? [info.values[0], info.values[0]] : info.values;
  const max = Math.max(...vals, 1);
  const min = Math.min(...vals, 0);
  const span = Math.max(max - min, 1);
  const pts = vals.map((v, i) => {
    const x = padX + (i / (vals.length - 1)) * (width - padX * 2);
    const y = height - padY - ((v - min) / span) * (height - padY * 2);
    return [x, y];
  });
  const lineD = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const areaD = `${lineD} L${pts[pts.length - 1][0].toFixed(1)},${(height - 1).toFixed(1)} L${pts[0][0].toFixed(1)},${(height - 1).toFixed(1)} Z`;
  const peakIdx = vals.indexOf(max);
  return {
    width,
    height,
    pts,
    lineD,
    areaD,
    last: pts[pts.length - 1],
    peak: pts[peakIdx],
    peakIsLast: peakIdx === vals.length - 1,
    values: info.values,
  };
}
