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

// 涨星方块副行使用的紧凑总数：981 / 7.5k / 13.2万
export function fmtTotalShort(n) {
  const v = Number(n || 0);
  if (Math.abs(v) >= 10000) {
    const w = v / 10000;
    return `${w >= 100 ? Math.round(w) : Number(w.toFixed(1))}万`;
  }
  if (Math.abs(v) >= 1000) {
    const k = v / 1000;
    return `${Number(k.toFixed(1))}k`;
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

// 卡片主文案与英文说明：one_liner 为中文主文案、desc 为副标题；one_liner 缺失时用 desc 兜底并标「中文待补」
export function itemCopy(item) {
  const zh = typeof item?.one_liner === 'string' ? item.one_liner.trim() : '';
  const desc = typeof item?.desc === 'string' ? item.desc.trim() : '';
  if (zh) {
    return {
      primary: zh,
      subtitle: desc && desc !== zh ? desc : '',
      missingZh: false,
    };
  }
  return {
    primary: desc,
    subtitle: '',
    missingZh: Boolean(desc),
  };
}

// GitHub 今日榜和本周榜按 metric.value 降序排列（值相同时保持接口顺序），再取前 limit 条并 1–N 连续编号；
// X 热点不重排，严格照接口顺序。
export function displayItems(items, limit = 10, board = null) {
  if (!Array.isArray(items) || items.length === 0) return [];
  const shouldSort = board === 'x_hot'
    ? false
    : (board === 'github_daily' || board === 'github_weekly'
      ? true
      : !items.every(it => it?.source === 'x'));
  const ordered = shouldSort
    ? items
      .map((it, idx) => ({ it, idx }))
      .sort((a, b) => {
        const av = Number(a.it?.metric?.value);
        const bv = Number(b.it?.metric?.value);
        const an = Number.isFinite(av) ? av : 0;
        const bn = Number.isFinite(bv) ? bv : 0;
        return (bn - an) || (a.idx - b.idx);
      })
      .map(x => x.it)
    : items;
  return topItems(ordered, limit).map((it, idx) => ({
    ...it,
    displayRank: idx + 1,
  }));
}

// 杂志头版分层：第 1 条头条大卡、第 2–4 条大图卡、第 5–10 条紧凑小卡
export function partitionFrontPage(items) {
  const list = Array.isArray(items) ? items : [];
  return {
    hero: list[0] || null,
    bigCards: list.slice(1, 4),
    compactCards: list.slice(4, 10),
  };
}

const BIG_COVER_KINDS = new Set(['readme', 'social', 'tweet_media']);

export function isLocalMediaUrl(u) {
  if (typeof u !== 'string') return false;
  if (!u.startsWith('/api/radar/media/')) return false;
  const rest = u.slice('/api/radar/media/'.length);
  if (!rest || rest.includes('..') || /[\s\\<>'"]/.test(rest)) return false;
  return true;
}

// 封面规则（卡 H 合同）：cover_url 以 /api/radar/media/ 开头且 cover_kind 为 readme / social / tweet_media 才出大图
export function usableCover(item) {
  if (!item || !BIG_COVER_KINDS.has(item.cover_kind)) return null;
  if (!isLocalMediaUrl(item.cover_url)) return null;
  const w = Number(item.cover_w);
  const h = Number(item.cover_h);
  const hasDim = Number.isFinite(w) && w > 0 && Number.isFinite(h) && h > 0;
  return {
    url: item.cover_url,
    kind: item.cover_kind,
    w: hasDim ? w : null,
    h: hasDim ? h : null,
    aspectRatio: hasDim ? `${w} / ${h}` : '',
  };
}

// 头像只认同源 /api/radar/media/ 缓存地址（禁止外链与 javascript:），无可用头像时前端退回首字母块
export function usableAvatar(item) {
  if (!item) return '';
  if (isLocalMediaUrl(item.avatar_url)) return item.avatar_url;
  if (item.cover_kind === 'avatar' && isLocalMediaUrl(item.cover_url)) return item.cover_url;
  return '';
}

// 无头像时的首字母兜底：GitHub 取仓库名首字母，X 取作者名/handle 首字母
export function itemInitial(item) {
  if (!item) return '?';
  let base = '';
  if (item.source === 'x') {
    base = String(item.author_name || item.handle || item.title || '').replace(/^@+/, '').trim();
  } else {
    const { repo, owner } = splitRepo(item.title);
    base = (repo || owner || String(item.title || '')).trim();
  }
  const m = base.match(/[\p{L}\p{N}]/u);
  return m ? m[0].toUpperCase() : '?';
}

// 没封面时的「排版封面」稳定纹理参数：按条目 id 计算确定性的渐变角度、纹理样式与偏移
const COVER_ANGLES = [118, 134, 152, 206, 224, 242];
export function coverTheme(id) {
  const s = String(id || '');
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  return {
    angle: COVER_ANGLES[h % COVER_ANGLES.length],
    pattern: ((h >>> 4) & 1) === 0 ? 'dots' : 'grid',
    posX: ((h >>> 8) % 16),
    posY: ((h >>> 12) % 16),
  };
}

// 阅读层上一条 / 下一条定位（按当前榜显示顺序）
export function readerNav(items, activeId) {
  const list = Array.isArray(items) ? items : [];
  const total = list.length;
  const index = list.findIndex(it => it && it.id === activeId);
  if (index < 0) {
    return { index: -1, total, current: null, prev: null, next: null, posText: '' };
  }
  return {
    index,
    total,
    current: list[index],
    prev: index > 0 ? list[index - 1] : null,
    next: index < total - 1 ? list[index + 1] : null,
    posText: `第 ${index + 1} / ${total} 条`,
  };
}

export function streakLabel(days) {
  const n = Number(days || 0);
  return n >= 2 ? `还在涨 · 第 ${n} 天` : '';
}

export function streakKpiText(days) {
  return typeof days === 'number' && Number.isFinite(days) && days > 0 ? `第 ${days} 天` : '—';
}

// 判断整榜是否处于首日状态：
// - 整榜没有任何一条有前一天排名（rank_prev 全为 null）时，不出「新」签
// - 整榜没有任何一条有走势数组（spark 全空）时，allSparkEmpty 为 true
export function boardFirstDayState(items) {
  const list = Array.isArray(items) ? items : [];
  const hasAnyRankPrev = list.some(it => it && it.rank_prev != null);
  const hasAnySpark = list.some(it => Array.isArray(it?.spark) && it.spark.length > 0);
  return {
    hideNewBadges: list.length > 0 && !hasAnyRankPrev,
    allSparkEmpty: list.length > 0 && !hasAnySpark,
  };
}

export function rankBadge(item, { hideNew = false } = {}) {
  if (!item || item.rank_prev == null) {
    if (hideNew) return null;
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
    return { primary: `+${fmtNum(m.value)}`, unit: '今日涨星', total: `总 ${fmtNum(m.total)}` };
  }
  if (m.kind === 'stars_week') {
    return { primary: `+${fmtNum(m.value)}`, unit: '本周涨星', total: `总 ${fmtNum(m.total)}` };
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

export function sparkGeometry(spark, { width = 72, height = 18, large = false } = {}) {
  const info = sparkInfo(spark);
  if (info.empty) return null;
  const padX = 3;
  const padY = large ? 6 : 3;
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
