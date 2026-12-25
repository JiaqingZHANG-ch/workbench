// AI 前沿雷达的纯计算、格式化和拼 HTML（无 DOM 依赖，配有 tests/radar.test.mjs 单元测试）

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

// 总星数用的紧凑写法：981 / 7.5k / 13.2万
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

// 7 个领域的简称和图标（全称用接口的 name）。图标是 24×24 线稿
const DOMAIN_META = {
  ai_product: { short: 'AI', icon: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M18.5 15.5l.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6z"/>' },
  creator: { short: '自媒体', icon: '<rect x="3" y="5" width="14" height="14" rx="2.5"/><path d="M17 9.5l4-2.5v10l-4-2.5z"/>' },
  learning: { short: '学习', icon: '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11v5c3 2 9 2 12 0v-5"/>' },
  pkm: { short: '知识', icon: '<path d="M4 19.5V5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2.5z"/><path d="M8 7h8M8 11h6"/>' },
  workbench: { short: '工程', icon: '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>' },
  ui_design: { short: 'UI', icon: '<rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="5" rx="1.5"/><rect x="13" y="10" width="8" height="11" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/>' },
  quant: { short: '量化', icon: '<polyline points="3 17 9 11 13 15 21 7"/><polyline points="15 7 21 7 21 13"/>' },
};
const domainMeta = id => (Object.hasOwn(DOMAIN_META, id) ? DOMAIN_META[id] : null);

export const domainShort = d => domainMeta(d?.id)?.short || d?.name || '';
export const domainIcon = id => `<svg class="r-dom-ico" viewBox="0 0 24 24" aria-hidden="true">${domainMeta(id)?.icon || '<circle cx="12" cy="12" r="8"/>'}</svg>`;

// 领域说明：后端的 note 原样显示；0 条又没有 note 才自己补一句（翻以前的日子说「那天」）
export function domainNote(d, past = false) {
  return d?.note || (d?.items?.length ? '' : `${past ? '那天' : '今天'}没有够格的`);
}

export function radarHash({ day = null, d = null } = {}) {
  const q = [day && `day=${encodeURIComponent(day)}`, d && `d=${encodeURIComponent(d)}`].filter(Boolean).join('&');
  return q ? `#/radar?${q}` : '#/radar';
}

export function dayLabel(day, today) {
  const ago = (Date.parse(today) - Date.parse(day)) / 864e5;
  if (ago === 0) return '今天';
  if (ago === 1) return '昨天';
  const [y, m, d] = day.split('-').map(Number);
  return `${String(y) === today.slice(0, 4) ? '' : `${y}年`}${m}月${d}日`;
}

// 「只看没看的」下页面上实际显示的那些
export const shownItems = (items, unread) => (unread ? items.filter(it => !it.is_read) : items);

// 日期条：latest 是默认页的日期（地址不带日期），那天一条没上页也给一格。current 是地址里的日期，view 是正看着的领域
export function daysHtml({ days, today, latest }, current, view) {
  const list = latest && !days.some(x => x.day === latest)
    ? [...days, { day: latest, unread: 0 }].sort((a, b) => b.day.localeCompare(a.day)) : days;
  return list.map(x => {
    const on = x.day === (current || latest);
    const label = dayLabel(x.day, today);
    return `<a class="r-day${on ? ' on' : ''}" href="${escHtml(radarHash({ day: x.day === latest ? null : x.day, d: view }))}"${on ? ' aria-current="page"' : ''} aria-label="${escHtml(`${label}，${x.unread} 条没看`)}"><span class="r-day-lbl">${escHtml(label)}</span><b class="r-day-n">${Number(x.unread)}</b></a>`;
  }).join('');
}

// 讲解的固定顺序；旧讲解里的 pain 放在从头讲起的位置之后
const SECTION_ORDER = ['basics', 'pain', 'how', 'example', 'why_now', 'vs', 'value'];
export const orderSections = list => [...(list || [])].sort((a, b) => SECTION_ORDER.indexOf(a.key) - SECTION_ORDER.indexOf(b.key));

// 接口内容在入口处查这一次（前沿页和首页小格共用），后面就不用到处防
export const domainsOk = data => Array.isArray(data?.domains) && data.domains.every(d => Array.isArray(d?.items));

// 接口的 top 只有 {domain, id}，到领域里把那一条找出来；对不上就用热度最高的一条（同分取靠前的）
export function findTop(data) {
  const all = (data?.domains || []).flatMap(domain => domain.items.map(item => ({ domain, item })));
  const heat = x => x.item.score ?? -1;
  return all.find(x => x.domain.id === data.top?.domain && x.item.id === data.top.id)
    || all.reduce((best, x) => (best && heat(best) >= heat(x) ? best : x), null);
}

const flat = s => s.replace(/\s+/g, ' ').trim();

// 卡片主文案和副标题：中文一句话当主文案、desc 当副标题。
// 还没有中文时主文案用原标题；X 帖的标题就是正文开头，这时不再把正文写一遍。
export function itemCopy(item) {
  const text = v => (typeof v === 'string' ? v.trim() : '');
  const zh = text(item?.one_liner);
  const desc = text(item?.desc);
  if (zh) return { primary: zh, subtitle: desc === zh ? '' : desc, missingZh: false };
  const title = text(item?.title);
  if (!title) return { primary: desc, subtitle: '', missingZh: true };
  const bare = title.replace(/(…|\.{3})$/, '');
  const repeated = item?.source === 'x' && flat(desc).startsWith(flat(bare));
  const cut = repeated && bare === title && flat(desc).length > flat(title).length; // 后端只取前 80 个字，断了要看得出来
  return { primary: cut ? `${title}…` : title, subtitle: repeated ? '' : desc, missingZh: true };
}

// 阅读层里的原文（X 帖带换行）：和主文案只差换行时不再写一遍
export function originalText(item) {
  const desc = typeof item?.desc === 'string' ? item.desc.trim() : '';
  return flat(desc) === flat(itemCopy(item).primary) ? '' : desc;
}

const BIG_COVER_KINDS = new Set(['readme', 'social', 'tweet_media']);

export function isLocalMediaUrl(u) {
  if (typeof u !== 'string') return false;
  if (!u.startsWith('/api/radar/media/')) return false;
  const rest = u.slice('/api/radar/media/'.length);
  if (!rest || rest.includes('..') || /[\s\\<>'"]/.test(rest)) return false;
  return true;
}

// 头像只认同源 /api/radar/media/ 缓存地址（禁止外链与 javascript:），无可用头像时前端退回首字母块
export function usableAvatar(item) {
  if (!item) return '';
  if (isLocalMediaUrl(item.avatar_url)) return item.avatar_url;
  if (item.cover_kind === 'avatar' && isLocalMediaUrl(item.cover_url)) return item.cover_url;
  return '';
}

// 横图铺满头条框行不行。电脑上（1181 宽起）头条框太扁，一律放右边；更窄时裁掉不超过 15% 才铺满
const fillsBox = (ratio, { vw, w, h }) => vw < 1181 && Math.min(ratio * h / w, w / (ratio * h)) >= 0.85;

// 封面怎么放（总览头条、列表缩略图、单领域页、阅读层、首页小格都走这里）：
// fill = 横图铺满；wide = 超宽图完整放下；side = 排版封面，右边放整张图或头像；none = 只有排版封面
// thumb：缩略图优先放头像（多半就是项目标志，大截图缩小了认不出）。box：总览头条框的实际尺寸和窗口宽 {vw, w, h}
export function coverLayout(item, { thumb = false, box = null } = {}) {
  const big = BIG_COVER_KINDS.has(item?.cover_kind) && isLocalMediaUrl(item.cover_url);
  const url = usableAvatar(item);
  if (!big || (thumb && url)) {
    return { fit: url ? 'side' : 'none', url, avatar: Boolean(url), w: null, h: null };
  }
  const w = Number(item.cover_w) || null;
  const h = Number(item.cover_h) || null;
  const ratio = w && h ? w / h : Infinity; // 不知道尺寸就完整放下，不冒裁坏的险
  const fit = ratio > 3.2 ? 'wide' : ratio >= 1.3 && (!box || fillsBox(ratio, box)) ? 'fill' : 'side';
  return { fit, url: item.cover_url, avatar: false, w, h };
}

// 图没下载到时去掉那个地址，再走一遍 coverLayout，就会退到头像或排版封面
export function withoutImage(item, url) {
  return { ...item, cover_url: item.cover_url === url ? null : item.cover_url, avatar_url: item.avatar_url === url ? null : item.avatar_url };
}

// 封面的 HTML。size：lg 横向大卡 / md 头条和大图卡 / rd 阅读层 / th 缩略图（放不下字，只放图、头像或首字母）
export function coverHtml(item, { size = 'md', lazy = true, box = null } = {}) {
  const c = coverLayout(item, { thumb: size === 'th', box });
  const img = c.url
    ? `<img src="${escHtml(c.url)}" alt=""${c.w && c.h ? ` width="${c.w}" height="${c.h}"` : ''}${lazy ? ' loading="lazy"' : ''} decoding="async">`
    : '';
  const typo = c.fit === 'side' || c.fit === 'none';
  let text = '';
  let theme = '';
  if (size === 'th') {
    if (!img) text = `<b class="r-cov-init" aria-hidden="true">${escHtml(itemInitial(item))}</b>`;
  } else if (typo) {
    const isX = item.source === 'x';
    const { owner, repo } = isX ? { owner: item.handle, repo: item.author_name || item.handle || 'X' } : splitRepo(item.title);
    // 长仓库名只在 / - _ 后面断行
    const brk = t => escHtml(t).replace(/([/_-])/g, '$1<wbr>');
    const cls = repo.length > 24 ? ' is-xl' : repo.length > 14 ? ' is-md' : '';
    text = `<span class="r-tc-body">${owner && owner !== repo ? `<span class="r-tc-owner">${brk(owner)}</span>` : ''}<span class="r-tc-repo${cls}">${brk(repo)}</span></span>`;
  }
  if (typo) {
    const t = coverTheme(item.id || item.title);
    theme = ` data-pat="${t.pattern}" style="--tc-ang:${t.angle}deg;--tc-px:${t.posX}px;--tc-py:${t.posY}px"`;
  }
  return `<span class="r-cov${typo ? ' r-typo-cover' : ''}" data-size="${size}" data-fit="${c.fit}"${c.avatar ? ' data-av' : ''}${theme}>${text}${img}</span>`;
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

// GitHub、X 各推各的：页面分两块，GitHub 在前，名次各算各的
export const sourceBlocks = d => [['github', 'GitHub'], ['x', 'X']].map(([source, label]) => (
  { source, label, items: (d?.items || []).filter(it => (it.source === 'x') === (source === 'x')) }));

// 这一条在哪一块、块里第几（从 1 数）；不在这个领域里是 null
export function spotIn(domain, item) {
  const block = sourceBlocks(domain).find(b => b.items.includes(item));
  return block ? { ...block, rank: block.items.indexOf(item) + 1 } : null;
}

// 一条只归一个领域；翻条就在它所在的领域里按页面顺序走，不跨领域
export function navIn(data, id) {
  const domain = data?.domains?.find(d => d.items.some(it => it.id === id)) || null;
  return { domain, ...readerNav(sourceBlocks(domain).flatMap(b => b.items), id) };
}

export function streakLabel(days) {
  const n = Number(days || 0);
  return n >= 2 ? `还在涨 · 第 ${n} 天` : '';
}

// 这一块没有一条有前一天的名次（首日；X 推荐过的不再出现，所以总是这样）：这时不出「新」签
export function boardFirstDayState(items) {
  const list = Array.isArray(items) ? items : [];
  return list.length > 0 && !list.some(it => it?.rank_prev != null);
}

export function rankBadge(item, { hideNew = false } = {}) {
  if (!item || item.rank_prev == null) {
    if (hideNew) return null;
    return { kind: 'new', text: '新上榜', label: '新上榜' };
  }
  const diff = item.rank_prev - item.rank;
  if (diff > 0) return { kind: 'up', text: `↑${diff}`, label: `上升 ${diff} 名` };
  if (diff < 0) return { kind: 'down', text: `↓${-diff}`, label: `下降 ${-diff} 名` };
  return null; // 名次没变不出签
}

// 数字和标签按 metric.kind 写；周涨星是估的（estimated）前面加「约」
const METRIC_LABELS = { stars_week: '本周涨星', stars_today: '今日涨星', likes: 'X 点赞' };
export function metricTag(item) {
  const m = item?.metric || {};
  const kind = m.kind || (item?.source === 'x' ? 'likes' : '');
  const label = METRIC_LABELS[kind] || '涨星';
  if (typeof m.value !== 'number' || !Number.isFinite(m.value)) return { value: '—', label };
  const num = Math.abs(m.value) >= 10000 ? fmtTotalShort(m.value) : fmtNum(m.value);
  return { value: `${m.estimated ? '约 ' : ''}${kind === 'likes' ? '' : '+'}${num}`, label };
}

export const metricIcon = item => (item?.source === 'x'
  ? '<svg class="r-mi" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 14S1.6 10.3 1.6 5.9A3.4 3.4 0 0 1 8 4.2a3.4 3.4 0 0 1 6.4 1.7C14.4 10.3 8 14 8 14z"/></svg>'
  : '<svg class="r-mi" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.5l2 4.1 4.5.6-3.3 3.2.8 4.5L8 11.8l-4 2.1.8-4.5L1.5 6.2l4.5-.6z"/></svg>');

// 合同约定：id 含 '/'（如 gh:owner/repo），拼 URL 时不编码
export function itemUrl(id) {
  return `/api/radar/items/${id}`;
}

export function itemStateUrl(id) {
  return `/api/radar/items/${id}/state`;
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

// ===== 总览和单领域页的 HTML（放在这里 node 测试才跑得到）。所有后端文字都经 escHtml =====
const X_ICON = '<svg class="r-xi" viewBox="0 0 24 24" aria-hidden="true"><path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/></svg>';
export const CHEV = dir => `<svg class="r-chev" viewBox="0 0 16 16" aria-hidden="true"><path d="${dir < 0 ? 'M10 3L5 8l5 5' : 'M6 3l5 5-5 5'}"/></svg>`;

export function chipsHtml(item, { hideNew = false } = {}) {
  const parts = [];
  const b = rankBadge(item, { hideNew });
  if (b) parts.push(`<span class="r-badge r-badge-${b.kind}" aria-label="${escHtml(b.label)}">${escHtml(b.kind === 'new' ? '新' : b.text)}</span>`);
  const streak = streakLabel(item.streak_days);
  if (streak) parts.push(`<span class="r-streak">${escHtml(streak)}</span>`);
  if (item.saved_to_topic) parts.push('<span class="r-saved" title="已收进选题库"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5h9v11.5L8 10.8 3.5 14z"/></svg><span>已收藏</span></span>');
  if (item.is_read) parts.push('<span class="r-read-tag">已读</span>');
  if (!item.has_deep_dive && item.queued_for_deep_dive) parts.push('<span class="r-queued-tag">已排队</span>');
  return parts.length ? `<span class="r-chips">${parts.join('')}</span>` : '';
}

export const initialHtml = (item, cls) => `<span class="${cls} r-av-init" aria-hidden="true">${escHtml(itemInitial(item))}</span>`;

export function avatarHtml(item, cls) {
  const av = usableAvatar(item);
  return av ? `<img class="r-av ${cls}" data-cls="${cls}" src="${escHtml(av)}" alt="" loading="lazy" decoding="async">` : initialHtml(item, cls);
}

function metricBoxHtml(item, size) {
  const m = metricTag(item);
  return `<span class="r-mbox ${size} ${item.source === 'x' ? 'is-x' : 'is-gh'}">
    <span class="r-mbox-v">${metricIcon(item)}${escHtml(m.value)}</span><span class="r-mbox-k">${escHtml(m.label)}</span>
  </span>`;
}

function srcPinHtml(item, rank) {
  return item.source === 'x'
    ? `<span class="r-pin is-x" aria-label="X 第 ${rank} 条">${X_ICON}<span>· #${rank}</span></span>`
    : `<span class="r-pin is-gh">GitHub · #${rank}</span>`;
}

const scoreText = item => (item.score == null ? '' : `热度 ${item.score}`);

function scoreBarHtml(item) {
  if (item.score == null) return '';
  return `<div class="r-score${item.source === 'x' ? ' is-x' : ''}"><div><span>热度</span><b>${escHtml(item.score)} / 100</b></div><i style="--w:${Number(item.score) || 0}%"></i></div>`;
}

const readCls = item => (item.is_read ? ' is-read-card' : '');
const readSr = item => (item.is_read ? '<span class="r-sr">已读</span>' : '');

// 没有中文的条目：小签 +（有的话）原文简介
function missingHtml(copy) {
  if (!copy.missingZh) return '';
  return `<span class="r-sub"><span class="r-miss-zh">中文待补</span>${copy.subtitle ? ` ${escHtml(copy.subtitle)}` : ''}</span>`;
}

function leadHtml(item) {
  const copy = itemCopy(item);
  return `<button type="button" class="r-lead${readCls(item)}" data-open="${escHtml(item.id)}">
    <span class="r-media">${coverHtml(item)}${srcPinHtml(item, 1)}</span>
    <span class="r-lead-body">
      ${metricBoxHtml(item, 'is-sm')}
      <span class="r-lead-txt"><span class="r-lead-zh">${escHtml(copy.primary)}</span>${missingHtml(copy)}${readSr(item)}</span>
    </span>
  </button>`;
}

function rowHtml(item, rank) {
  const copy = itemCopy(item);
  const m = metricTag(item);
  return `<button type="button" class="r-li${readCls(item)}" data-open="${escHtml(item.id)}">
    <span class="r-li-no">#${rank}</span>
    <span class="r-li-th">${coverHtml(item, { size: 'th' })}</span>
    <span class="r-li-txt"><span class="r-li-zh">${escHtml(copy.primary)}</span>${missingHtml(copy)}${readSr(item)}</span>
    <span class="r-minl ${item.source === 'x' ? 'is-x' : 'is-gh'}" title="${escHtml(m.label)}">${metricIcon(item)}${escHtml(m.value)}<span class="r-sr">${escHtml(m.label)}</span></span>
  </button>`;
}

// 一块的小标题：来源 + 条数；这一块没有就在同一行写明，不拿另一边补
function blockHeadHtml({ source, label, items }, tag, past, unread) {
  const name = source === 'x' ? `${X_ICON}<span class="r-sr">X</span>` : label;
  return `<div class="r-src-hd"><${tag} class="r-src-name">${name}</${tag}><span>${items.length ? `${shownItems(items, unread).length} 条` : `${past ? '那天' : '今天'}没有够好的`}</span></div>`;
}

const reasonHtml = item => (item.pick_reason ? `<p class="r-reason">${escHtml(item.pick_reason)}</p>` : '');

function domainCardHtml(d, day, unread) {
  const n = d.items.length;
  const count = shownItems(d.items, unread).length;
  const note = domainNote(d, Boolean(day));
  const head = `<div class="r-dom-hd">
    <div class="r-dom-title"><span class="r-dom-box">${domainIcon(d.id)}</span><h2>${escHtml(d.name)}</h2></div>
    <a class="r-dom-all" href="${escHtml(radarHash({ day, d: d.id }))}" aria-label="${count} 条 · 全部 › ${escHtml(d.name)}">${count} 条 · 全部 ›</a>
  </div>`;
  if (!n) {
    return `<article class="r-dom is-zero" data-dom="${escHtml(d.id)}">${head}
      <div class="r-zero"><span class="r-zero-ico">${domainIcon(d.id)}</span><p>${escHtml(note)}</p></div>
    </article>`;
  }
  // 只有一条时把它的入选理由和热度写出来，免得卡片下半截空着
  const sparse = n > 1 ? '' : reasonHtml(d.items[0]) + scoreBarHtml(d.items[0]);
  const blocks = sourceBlocks(d);
  const first = blocks.find(b => b.items.length); // 一张卡只有一条头条，放在第一个有内容的块里
  return `<article class="r-dom" data-dom="${escHtml(d.id)}">${head}
    ${blocks.map(b => {
      const rows = b.items.map((it, i) => (b === first && !i ? '' : rowHtml(it, i + 1))).join('');
      return `<section class="r-src" data-src="${b.source}">${blockHeadHtml(b, 'h3', Boolean(day), unread)}
        ${b === first ? leadHtml(b.items[0]) : ''}${rows ? `<div class="r-list">${rows}</div>` : ''}
        ${b === first && sparse ? `<div class="r-sparse">${sparse}</div>` : ''}
      </section>`;
    }).join('')}
    ${note ? `<p class="r-dom-note">${escHtml(note)}</p>` : ''}
  </article>`;
}

export function overviewHtml(domains, day = null, unread = false) {
  const cards = list => list.map(d => domainCardHtml(d, day, unread)).join('');
  return `<div class="r-ov" data-state="ready">
    <div class="r-ov-top">${cards(domains.slice(0, 3))}</div>
    <div class="r-ov-bot">${cards(domains.slice(3))}</div>
  </div>`;
}

function tabsHtml(domains, activeId, day, unread) {
  return `<nav class="r-tabs" aria-label="领域">${domains.map(d => {
    const on = d.id === activeId;
    return `<a class="r-tab${on ? ' on' : ''}${d.items.length ? '' : ' is-zero'}" href="${escHtml(radarHash({ day, d: d.id }))}" data-dom="${escHtml(d.id)}"${on ? ' aria-current="page"' : ''}>
      ${domainIcon(d.id)}<span class="r-tab-name">${escHtml(d.name)}</span><b>${shownItems(d.items, unread).length}<span class="r-sr"> 条</span></b>
    </a>`;
  }).join('')}</nav>`;
}

function heroHtml(item, d, hideNew) {
  const copy = itemCopy(item);
  const lead = item.pick_reason || (copy.missingZh ? '' : copy.subtitle);
  return `<button type="button" class="r-dhero${readCls(item)}" data-open="${escHtml(item.id)}">
    <span class="r-dhero-l">
      <span class="r-dhero-kick"><span class="r-dhero-badge">${escHtml(d.name)} · ${item.source === 'x' ? 'X' : 'GitHub'} #1</span><span class="r-heat">${escHtml(scoreText(item))}</span>${chipsHtml(item, { hideNew })}</span>
      <span class="r-dhero-copy">
        <span class="r-dhero-zh">${escHtml(copy.primary)}</span>
        ${missingHtml(copy)}
        ${lead ? `<span class="r-dhero-lead">${escHtml(lead)}</span>` : ''}
      </span>
      <span class="r-dhero-foot">${metricBoxHtml(item, 'is-lg')}<span class="r-dhero-cta">${item.has_deep_dive ? '读深度拆解' : '点开读详情'}${CHEV(1)}</span></span>
    </span>
    <span class="r-media">${coverHtml(item, { size: 'lg', lazy: false })}${srcPinHtml(item, 1)}</span>
  </button>`;
}

function cardHtml(item, rank, hideNew) {
  const copy = itemCopy(item);
  const who = item.source === 'x' ? item.author_name || item.handle || 'X' : item.title;
  return `<button type="button" class="r-dcard${readCls(item)}" data-open="${escHtml(item.id)}">
    <span class="r-media">${coverHtml(item)}${srcPinHtml(item, rank)}</span>
    <span class="r-dcard-body">
      <span class="r-dcard-main">${metricBoxHtml(item, 'is-sm')}<span class="r-lead-txt"><span class="r-dcard-zh">${escHtml(copy.primary)}</span>${missingHtml(copy)}</span></span>
      ${chipsHtml(item, { hideNew })}
      <span class="r-dcard-foot"><span class="r-who">${avatarHtml(item, 'r-who-av')}<span>${escHtml(who)}</span></span><span class="r-heat">${escHtml(scoreText(item))}</span></span>
    </span>
  </button>`;
}

export function domainPageHtml(domains, d, day = null, unread = false) {
  const n = d.items.length;
  const note = domainNote(d, Boolean(day));
  const blocks = sourceBlocks(d);
  const first = blocks.find(b => b.items.length); // 整页只有一张横向大卡
  const body = n
    ? `${blocks.map(b => {
      const hideNew = boardFirstDayState(b.items);
      const cards = b.items.map((it, i) => (b === first && !i ? '' : cardHtml(it, i + 1, hideNew))).filter(Boolean);
      return `<section class="r-src" data-src="${b.source}">${blockHeadHtml(b, 'h2', Boolean(day), unread)}
        ${b === first ? heroHtml(b.items[0], d, hideNew) : ''}
        ${cards.length ? `<div class="r-dgrid is-n${Math.min(cards.length, 4)}">${cards.join('')}</div>` : ''}
      </section>`;
    }).join('')}
      ${note ? `<p class="r-dom-note">${escHtml(note)}</p>` : ''}`
    : `<div class="r-empty-panel"><span class="r-zero-ico">${domainIcon(d.id)}</span><p>${escHtml(note)}</p></div>`;
  return `${tabsHtml(domains, d.id, day, unread)}<div class="r-stage" data-state="ready">${body}</div>`;
}
