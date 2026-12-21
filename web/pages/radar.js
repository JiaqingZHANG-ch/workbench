// AI 前沿雷达页（第 4 轮改版 · v1 杂志头版，DESIGN.md「AI 前沿雷达」）
// 只调合同接口：/api/radar?board=...、/api/radar/items/<id>、/api/radar/items/<id>/state（只发 is_read / saved_to_topic / queued_for_deep_dive）
// 安全：所有后端文字经 escHtml 转义后再插；封面仅认 /api/radar/media/ 且 cover_kind 为 readme/social/tweet_media；
// 深拆解 Markdown 使用纯 DOM 构造的 notemd.js（wiki:false，零 innerHTML）。
import { live, onLeave } from '../app.js';
import { render as renderNoteMd } from '../notemd.js';
import {
  boardFirstDayState,
  boardUrl,
  coverTheme,
  displayItems,
  escHtml,
  fmtNum,
  fmtPostedAt,
  fmtTotalShort,
  itemCopy,
  itemInitial,
  itemStateUrl,
  itemUrl,
  partitionFrontPage,
  rankBadge,
  readerNav,
  safeUrl,
  splitRepo,
  streakKpiText,
  streakLabel,
  updatedLabel,
  usableAvatar,
  usableCover,
  xEmptyState,
} from '../radar.js';

async function fetchRadarJson(url, opts = {}) {
  let resp;
  try {
    resp = await fetch(url, opts);
  } catch (err) {
    return { ok: false, status: 0, error: `网络连接失败：${err?.message || '无法连接服务'}` };
  }
  let data = null;
  let rawText = '';
  try {
    rawText = await resp.text();
    data = rawText ? JSON.parse(rawText) : null;
  } catch {
    data = null;
  }
  if (!resp.ok) {
    const detail = (data && (data.detail || data.error)) || rawText.slice(0, 160) || resp.statusText || '请求失败';
    return { ok: false, status: resp.status, error: `接口返回 HTTP ${resp.status}：${detail}` };
  }
  return { ok: true, status: resp.status, data };
}

function renderRankBadgeHtml(item, { shortNew = false, hideNew = false } = {}) {
  const b = rankBadge(item, { hideNew });
  if (!b) return '';
  const text = shortNew && b.kind === 'new' ? '新' : b.text;
  return `<span class="r-badge r-badge-${b.kind}" aria-label="${escHtml(b.label)}">${escHtml(text)}</span>`;
}

function renderStreakHtml(item) {
  const txt = streakLabel(item.streak_days);
  return txt ? `<span class="r-streak">${escHtml(txt)}</span>` : '';
}

function renderSavedHtml(item) {
  if (!item.saved_to_topic) return '';
  return `<span class="r-saved" title="已收进选题库"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5h9v11.5L8 10.8 3.5 14z"/></svg><span>已收藏</span></span>`;
}

function renderReadHtml(item) {
  return item.is_read ? `<span class="r-read-tag">已读</span>` : '';
}

function renderQueuedHtml(item) {
  return !item.has_deep_dive && item.queued_for_deep_dive ? `<span class="r-queued-tag">已排队</span>` : '';
}

function renderCardChipsHtml(item, { hideNewBadge = false, missingZh = false, includeRankBadge = false } = {}) {
  const parts = [];
  if (includeRankBadge) {
    const rb = renderRankBadgeHtml(item, { shortNew: true, hideNew: hideNewBadge });
    if (rb) parts.push(rb);
  }
  if (missingZh) parts.push('<span class="r-miss-zh">中文待补</span>');
  const st = renderStreakHtml(item);
  if (st) parts.push(st);
  const sv = renderSavedHtml(item);
  if (sv) parts.push(sv);
  const rd = renderReadHtml(item);
  if (rd) parts.push(rd);
  const qd = renderQueuedHtml(item);
  if (qd) parts.push(qd);
  return parts.length ? `<span class="r-chips">${parts.join('')}</span>` : '';
}

function coverImgAttrs(cover, { lazy = true } = {}) {
  const parts = [`src="${escHtml(cover.url)}"`, 'alt=""'];
  if (lazy) parts.push('loading="lazy"');
  else parts.push('fetchpriority="high"');
  parts.push('decoding="async"');
  if (cover.w && cover.h) {
    parts.push(`width="${cover.w}"`, `height="${cover.h}"`, `style="aspect-ratio:${cover.aspectRatio}"`);
  }
  return parts.join(' ');
}

function renderAvatarVisualHtml(item, cls, { lazy = true } = {}) {
  const av = usableAvatar(item);
  if (av) {
    return `<img class="${cls}" src="${escHtml(av)}" alt="" ${lazy ? 'loading="lazy" ' : ''}decoding="async" />`;
  }
  const ch = itemInitial(item);
  return `<span class="${cls} r-av-init" aria-hidden="true">${escHtml(ch)}</span>`;
}

// 排版封面安全断行：先转义，再仅在 / 和 - 后插 <wbr>，保证长仓库名不截断出「…」也不在单词中间乱断
function breakRepoHtml(text) {
  return escHtml(text).replace(/([/-])/g, '$1<wbr>');
}

function repoSizeCls(repo) {
  const len = String(repo || '').length;
  if (len > 24) return ' is-xl';
  if (len > 14) return ' is-md';
  return '';
}

function typoCoverAttrs(item) {
  const t = coverTheme(item.id || item.title);
  return `data-pat="${t.pattern}" style="--tc-ang:${t.angle}deg;--tc-px:${t.posX}px;--tc-py:${t.posY}px"`;
}

function renderStarBoxHtml(item, variant = '') {
  const m = item.metric || {};
  const isWeek = m.kind === 'stars_week';
  const gain = Number(m.value || 0);
  const totalShort = fmtTotalShort(m.total || 0);
  const cls = variant ? `r-star-box ${variant}` : 'r-star-box';
  const sub = variant === 'is-hero'
    ? `${isWeek ? '本周' : '今日'} · 总 ${totalShort}`
    : `总 ${totalShort}`;
  return `<span class="${cls}">
    <span class="r-sb-up"><span class="r-sb-tri" aria-hidden="true">▲</span>+${escHtml(fmtNum(gain))}</span>
    <span class="r-sb-sub">${escHtml(sub)}</span>
  </span>`;
}

function renderHeroCardHtml(item, { hideNewBadge = false, board = 'github_daily' } = {}) {
  const copy = itemCopy(item);
  const cover = usableCover(item);
  const av = usableAvatar(item);
  const { owner, repo } = splitRepo(item.title);
  const repoLabel = repo || item.title;
  const isWeek = board === 'github_weekly';
  const chips = renderCardChipsHtml(item, { hideNewBadge, missingZh: copy.missingZh, includeRankBadge: true });
  const cls = ['r-hero', cover ? '' : 'is-noimg', item.is_read ? 'is-read-card' : ''].filter(Boolean).join(' ');
  const ctaText = item.has_deep_dive ? '读 5 段深度拆解' : '查看条目快览';

  const rightHtml = cover
    ? `<span class="r-hero-right"><img ${coverImgAttrs(cover, { lazy: false })} /></span>`
    : `<span class="r-hero-right is-noimg r-typo-cover${av ? ' has-av' : ''}" ${typoCoverAttrs(item)}>
        ${av ? `<img class="r-tc-av" src="${escHtml(av)}" alt="" decoding="async" />` : ''}
        <span class="r-tc-body">
          ${owner ? `<span class="r-tc-owner">${breakRepoHtml(owner)}</span>` : ''}
          <span class="r-tc-repo${repoSizeCls(repoLabel)}">${breakRepoHtml(repoLabel)}</span>
        </span>
      </span>`;

  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}" data-src="gh" data-tier="hero">
    <span class="r-hero-left">
      <span class="r-hero-kicker">
        <span class="r-hero-rank-badge"><i>头条 · #${escHtml(item.displayRank ?? 1)}</i>${isWeek ? '本周最热' : '今日最热'}</span>
        ${chips}
      </span>
      <span class="r-hero-copy">
        <span class="r-hero-title">${escHtml(copy.primary || item.title)}</span>
        ${copy.subtitle ? `<span class="r-hero-lead">${escHtml(copy.subtitle)}</span>` : ''}
      </span>
      <span class="r-hero-foot">
        ${renderStarBoxHtml(item, 'is-hero')}
        <span class="r-hero-cta">${escHtml(ctaText)}</span>
      </span>
    </span>
    ${rightHtml}
  </button>`;
}

function renderBigCardHtml(item, { hideNewBadge = false } = {}) {
  const copy = itemCopy(item);
  const cover = usableCover(item);
  const av = usableAvatar(item);
  const rk = item.displayRank ?? item.rank ?? '';
  const chips = renderCardChipsHtml(item, { hideNewBadge, missingZh: copy.missingZh, includeRankBadge: true });
  const cls = ['r-vcard', cover ? '' : 'is-noimg', item.is_read ? 'is-read-card' : ''].filter(Boolean).join(' ');
  const { owner, repo } = splitRepo(item.title);
  const repoLabel = repo || item.title;

  const mediaHtml = cover
    ? `<span class="r-vcover">
        <img ${coverImgAttrs(cover, { lazy: true })} />
        <span class="r-vrank-pin">#${escHtml(rk)}</span>
      </span>`
    : `<span class="r-vcover is-noimg r-typo-cover${av ? ' has-av' : ''}" ${typoCoverAttrs(item)}>
        <span class="r-vrank-pin is-light">#${escHtml(rk)}</span>
        ${av ? `<img class="r-tc-av" src="${escHtml(av)}" alt="" loading="lazy" decoding="async" />` : ''}
        <span class="r-tc-body">
          ${owner ? `<span class="r-tc-owner">${breakRepoHtml(owner)}</span>` : ''}
          <span class="r-tc-repo${repoSizeCls(repoLabel)}">${breakRepoHtml(repoLabel)}</span>
        </span>
      </span>`;

  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}" data-src="gh" data-tier="big">
    ${mediaHtml}
    <span class="r-vbody">
      ${renderStarBoxHtml(item)}
      <span class="r-vtext">
        <span class="r-vtitle">${escHtml(copy.primary || item.title)}</span>
        ${chips}
      </span>
    </span>
  </button>`;
}

function renderCompactCardHtml(item, { hideNewBadge = false } = {}) {
  const copy = itemCopy(item);
  const cover = usableCover(item);
  const av = usableAvatar(item);
  const rk = item.displayRank ?? item.rank ?? '';
  const chips = renderCardChipsHtml(item, { hideNewBadge, missingZh: copy.missingZh, includeRankBadge: true });
  const cls = ['r-ccard', item.is_read ? 'is-read-card' : ''].filter(Boolean).join(' ');

  const thumbHtml = cover
    ? `<span class="r-cthumb"><img ${coverImgAttrs(cover, { lazy: true })} /><span class="r-crk-badge">#${escHtml(rk)}</span></span>`
    : `<span class="r-cthumb is-noimg r-typo-cover" ${typoCoverAttrs(item)}>
        ${av
          ? `<img class="r-cnoimg-av" src="${escHtml(av)}" alt="" loading="lazy" decoding="async" />`
          : `<span class="r-cthumb-init" aria-hidden="true">${escHtml(itemInitial(item))}</span>`}
        <span class="r-crk-badge">#${escHtml(rk)}</span>
      </span>`;

  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}" data-src="gh" data-tier="compact">
    ${thumbHtml}
    <span class="r-cmid">
      <span class="r-ctitle">${escHtml(copy.primary || item.title)}</span>
      ${chips}
    </span>
    ${renderStarBoxHtml(item, 'is-mini')}
  </button>`;
}

function renderXItemHtml(item, { hideNewBadge = false } = {}) {
  const copy = itemCopy(item);
  const cover = usableCover(item);
  const rk = item.displayRank ?? item.rank ?? 1;
  const author = item.author_name || item.handle || 'X';
  const likesVal = Number(item.metric?.value || 0);
  const likesStr = `${fmtTotalShort(likesVal)} 赞`;
  const chips = renderCardChipsHtml(item, { hideNewBadge, missingZh: copy.missingZh, includeRankBadge: false });
  const readCls = item.is_read ? ' is-read-card' : '';

  if (cover) {
    const wrapStyle = cover.aspectRatio ? ` style="aspect-ratio:${cover.aspectRatio}"` : '';
    return `<button type="button" class="r-x-card r-x-photo${readCls}" data-open="${escHtml(item.id)}" data-src="x_hot">
      <span class="r-x-photo-wrap"${wrapStyle}>
        <img ${coverImgAttrs(cover, { lazy: true })} />
        <span class="r-x-top-flag${rk >= 2 ? ' is-t2' : ''}">TOP ${escHtml(rk)}</span>
      </span>
      <span class="r-x-photo-body">
        <span class="r-x-zh">${escHtml(copy.primary || item.title)}</span>
        ${chips}
        <span class="r-x-meta">
          <span class="r-x-who">
            ${renderAvatarVisualHtml(item, 'r-x-av', { lazy: true })}
            <span class="r-x-name">${escHtml(author)}</span>
          </span>
          <span class="r-x-likes">${escHtml(likesStr)}</span>
        </span>
      </span>
    </button>`;
  }

  return `<button type="button" class="r-x-card r-x-text${readCls}" data-open="${escHtml(item.id)}" data-src="x_hot">
    <span class="r-x-text-top">
      <span class="r-x-text-who">
        ${renderAvatarVisualHtml(item, 'r-x-text-av', { lazy: true })}
        <span class="r-x-text-author">
          <b>${escHtml(author)}</b>
          <small>TOP ${escHtml(rk)} · X 热帖</small>
        </span>
      </span>
      <span class="r-x-likes">${escHtml(likesStr)}</span>
    </span>
    <span class="r-x-zh">${escHtml(copy.primary || item.title)}</span>
    ${chips}
  </button>`;
}

function renderXAsideHtml(xSlot, xItems) {
  const xb = xSlot.data;
  const countText = xItems.length ? `今日 ${xItems.length} 条` : '状态';
  let bodyHtml = '';

  if (xSlot.err || !xb || !xItems.length) {
    const empty = xEmptyState(xb, xSlot.err);
    const isErr = Boolean(xSlot.err || xb?.error);
    bodyHtml = `<div class="r-x-aside-empty" role="status">
      <p class="${isErr ? 'r-x-err-pill' : 'r-x-muted-pill'}">${escHtml(empty.message)}</p>
      ${xb && !xb.as_of && !xb.error && !xSlot.err ? '<p class="r-x-aside-hint">接入抓手后在此展示高信噪比动态</p>' : ''}
      ${xSlot.err ? '<button type="button" class="r-x-empty-btn" data-act="retry-x">重试加载</button>' : ''}
    </div>`;
  } else {
    const xFirstDay = boardFirstDayState(xItems);
    bodyHtml = `<div class="r-x-list">${xItems.map(it => renderXItemHtml(it, { hideNewBadge: xFirstDay.hideNewBadges })).join('')}</div>`;
  }

  return `<aside class="r-aside" aria-label="X 热点">
    <div class="r-x-hd">
      <h2>X 热点</h2>
      <span>${escHtml(countText)}</span>
    </div>
    ${bodyHtml}
  </aside>`;
}

function renderXFullEmptyHtml(boardObj, netErr) {
  const { title, message } = xEmptyState(boardObj, netErr);
  const upd = updatedLabel(boardObj);
  return `<div class="r-x-empty" role="status">
    <div class="r-x-empty-art" aria-hidden="true">
      <svg viewBox="0 0 88 88" width="60" height="60">
        <circle cx="44" cy="44" r="36" fill="none" stroke="var(--line)" stroke-width="1.2" stroke-dasharray="3 4"/>
        <circle cx="44" cy="44" r="22" fill="none" stroke="var(--primary-border)" stroke-width="1.2"/>
        <circle cx="44" cy="44" r="9" fill="var(--primary-soft)" stroke="currentColor" stroke-width="1.4"/>
        <path d="M44 44 L65 25" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>
        <circle cx="44" cy="44" r="3" fill="currentColor"/>
        <circle cx="65" cy="25" r="3" fill="var(--surface)" stroke="currentColor" stroke-width="1.6"/>
      </svg>
    </div>
    <h2 class="r-x-empty-title">${escHtml(title)}</h2>
    <p class="${netErr || boardObj?.error ? 'r-x-err-pill' : 'r-x-muted-pill'}">${escHtml(message)}</p>
    <p class="r-x-empty-meta">状态：${escHtml(upd.text)}</p>
    ${netErr ? `<button type="button" class="r-x-empty-btn" data-act="retry-x">重试加载</button>` : ''}
  </div>`;
}

function renderHowStepsHtml(steps) {
  if (!Array.isArray(steps) || !steps.length) return '';
  return `<ol class="r-steps" aria-label="运转步骤">${steps
    .map((s, idx) => {
      const cleanTitle = String(s.title || '').replace(/^\d+\.\s*/, '');
      return `<li class="r-step">
        <div class="r-step-rail"><span class="r-step-no">${idx + 1}</span>${idx < steps.length - 1 ? '<i class="r-step-line" aria-hidden="true"></i>' : ''}</div>
        <div class="r-step-body"><b>${escHtml(cleanTitle)}</b><p>${escHtml(s.text)}</p></div>
      </li>`;
    })
    .join('')}</ol>`;
}

function renderDetailInto(container, item, { displayRank = null, loading = false, error = '', stateErr = '', hideNewBadge = false } = {}) {
  container.replaceChildren();
  if (!item) {
    const p = document.createElement('p');
    p.className = 'r-empty-board';
    p.textContent = error || '找不到该条目';
    container.append(p);
    return;
  }

  const isGH = item.source === 'github';
  const m = item.metric || {};
  const copy = itemCopy(item);
  const cover = usableCover(item);
  const kpi1 = isGH
    ? { k: m.kind === 'stars_week' ? '本周涨星' : '今日涨星', v: `+${fmtNum(m.value)}`, accent: true }
    : { k: '当前点赞', v: fmtNum(m.value), accent: true };
  const kpi2 = isGH
    ? { k: '总星', v: fmtNum(m.total), accent: false }
    : { k: '所在排名', v: `#${displayRank || item.rank || '—'}`, accent: false };
  const kpi3 = { k: '上榜天数', v: streakKpiText(item.streak_days), accent: false };

  const safeHref = safeUrl(item.url);
  const rkShown = displayRank ?? item.displayRank ?? item.rank;
  const badgesLine = `<div class="r-det-badges">
    ${rkShown ? `<span class="r-rank-pill">#${escHtml(rkShown)}</span>` : ''}
    ${renderRankBadgeHtml(item, { hideNew: hideNewBadge })}
    ${renderStreakHtml(item)}
    ${copy.missingZh ? `<span class="r-miss-zh">中文待补</span>` : ''}
    ${item.lang ? `<span class="r-lang"><i class="r-lang-dot" data-lang="${escHtml(item.lang)}"></i>${escHtml(item.lang)}</span>` : ''}
    ${(Array.isArray(item.tags) ? item.tags.slice(0, 3) : []).map(t => `<span class="r-tag">${escHtml(t)}</span>`).join('')}
  </div>`;

  const mainHeading = copy.primary || item.title;
  const subIdent = isGH
    ? item.title
    : [item.author_name, item.handle, item.posted_at ? fmtPostedAt(item.posted_at) : ''].filter(Boolean).join(' · ');

  const coverStyle = cover?.aspectRatio ? ` style="aspect-ratio:${cover.aspectRatio}"` : '';
  const coverHtml = cover
    ? `<div class="r-rd-cover"${coverStyle}><img ${coverImgAttrs(cover, { lazy: false })} /></div>`
    : '';

  const dd = item.deep_dive || null;
  const hasDive = Boolean(item.has_deep_dive && dd);
  const tldrText = hasDive && dd.tldr ? dd.tldr : '';
  const tldrHtml = tldrText ? `<p class="r-tldr"><b>一句话拆解：</b>${escHtml(tldrText)}</p>` : '';

  const kpiGrid = `<div class="r-det-kpis">
    <div class="r-kpi ${kpi1.accent ? 'accent' : ''}"><span>${kpi1.k}</span><b>${escHtml(kpi1.v)}</b></div>
    <div class="r-kpi ${kpi2.accent ? 'accent' : ''}"><span>${kpi2.k}</span><b>${escHtml(kpi2.v)}</b></div>
    <div class="r-kpi"><span>${kpi3.k}</span><b>${escHtml(kpi3.v)}</b></div>
  </div>`;

  // 一页只有一个实心主色按钮：「收进选题库」
  const actionBar = `<div class="r-det-actions">
    <button type="button" class="r-toggle r-btn-primary ${item.saved_to_topic ? 'on' : ''}" data-act="save" data-id="${escHtml(item.id)}" aria-pressed="${Boolean(item.saved_to_topic)}">
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5h9v11.5L8 10.8 3.5 14z"/></svg>
      <span>${item.saved_to_topic ? '已收进选题库' : '收进选题库'}</span>
    </button>
    <button type="button" class="r-toggle ${item.is_read ? 'on-muted' : ''}" data-act="read" data-id="${escHtml(item.id)}" aria-pressed="${Boolean(item.is_read)}">
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>
      <span>${item.is_read ? '已读' : '标为已读'}</span>
    </button>
    ${safeHref ? `<a class="r-ext-link" href="${escHtml(safeHref)}" target="_blank" rel="noopener">
      <span>${isGH ? 'GitHub 原仓库' : '查看原帖'}</span>
      <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11L11 5M6 5h5v5"/></svg>
    </a>` : ''}
  </div>`;

  const article = document.createElement('article');
  article.className = 'r-detail';
  article.innerHTML = `<header class="r-det-head">
    ${badgesLine}
    <h2 class="r-det-title" id="rRdTitle">${escHtml(mainHeading)}</h2>
    ${subIdent ? `<div class="r-det-ident-row">${renderAvatarVisualHtml(item, 'r-det-av', { lazy: false })}<span class="r-det-ident r-repo-wrap">${escHtml(subIdent)}</span></div>` : ''}
    ${coverHtml}
    ${kpiGrid}
    ${actionBar}
    ${stateErr ? `<p class="r-inline-err" role="alert">${escHtml(stateErr)}</p>` : ''}
  </header>${tldrHtml}`;

  if (loading) {
    const ld = document.createElement('p');
    ld.className = 'r-det-loading';
    ld.textContent = '读取深拆解中…';
    article.append(ld);
    container.append(article);
    return;
  }

  if (error) {
    const errBox = document.createElement('div');
    errBox.className = 'r-err-box';
    errBox.setAttribute('role', 'alert');
    errBox.innerHTML = `<p>${escHtml(error)}</p><button type="button" class="r-x-empty-btn" data-act="retry-detail" data-id="${escHtml(item.id)}">重试</button>`;
    article.append(errBox);
    container.append(article);
    return;
  }

  if (!hasDive) {
    const queued = !!item.queued_for_deep_dive;
    const card = document.createElement('section');
    card.className = 'r-nodive-card';
    card.innerHTML = `<div class="r-nodive-top">
        <span class="r-nodive-pill">今日未拆解</span>
        <span class="r-nodive-sub">仅完成自动抓取与基础指标建档</span>
      </div>
      ${copy.subtitle ? `<p class="r-nodive-orig">${escHtml(copy.subtitle)}</p>` : ''}
      <div class="r-nodive-cta">
        <button type="button" class="r-queue-btn ${queued ? 'queued' : ''}" data-act="queue" data-id="${escHtml(item.id)}" aria-pressed="${queued}">
          ${queued
            ? '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg><span>已排队</span>'
            : '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3.5v9M3.5 8h9"/></svg><span>加入下次深拆解队列</span>'}
        </button>
        <span class="r-nodive-hint">${queued ? '已登记，下一次定时任务会自动写入 5 段深度拆解' : '不消耗额外 API 额度，由下次定时任务顺带生成'}</span>
      </div>`;
    article.append(card);
    container.append(article);
    return;
  }

  // 完整 5 段深拆解：Markdown 正文用纯 DOM 的 notemd.js 渲染（wiki:false，零 innerHTML）
  const body = document.createElement('div');
  body.className = 'r-det-body';
  for (const sec of dd.sections || []) {
    const secEl = document.createElement('section');
    secEl.className = 'r-sec';
    secEl.dataset.secKey = sec.key || '';

    const h3 = document.createElement('h3');
    h3.textContent = sec.title || '';
    secEl.append(h3);

    if (sec.key === 'how' && Array.isArray(dd.how_steps) && dd.how_steps.length > 0) {
      const stepsWrap = document.createElement('div');
      stepsWrap.innerHTML = renderHowStepsHtml(dd.how_steps);
      if (stepsWrap.firstElementChild) secEl.append(stepsWrap.firstElementChild);
    }

    const mdBox = document.createElement('div');
    mdBox.className = 'r-md';
    const nodes = renderNoteMd(String(sec.md || ''), { wiki: false });
    mdBox.append(...nodes);
    secEl.append(mdBox);

    body.append(secEl);
  }

  const extraLinks = (dd.links || []).filter(lk => safeUrl(lk.url) && lk.url !== item.url);
  if (extraLinks.length) {
    const lkSec = document.createElement('section');
    lkSec.className = 'r-sec r-sec-links';
    const h3 = document.createElement('h3');
    h3.textContent = '相关链接';
    lkSec.append(h3);
    const list = document.createElement('div');
    list.className = 'r-links-row';
    for (const lk of extraLinks) {
      const a = document.createElement('a');
      a.className = 'r-ext-link';
      a.href = safeUrl(lk.url);
      a.target = '_blank';
      a.rel = 'noopener';
      a.textContent = lk.label || lk.url;
      list.append(a);
    }
    lkSec.append(list);
    body.append(lkSec);
  }

  article.append(body);
  container.append(article);
}

function shortHint(item) {
  if (!item) return '';
  if (item.source === 'x') return item.handle || item.author_name || '';
  const tail = String(item.title || '').split('/').pop();
  return tail || item.title || '';
}

export async function render(root, alive, q) {
  const qBoard = q?.get('board');
  const initialTab = qBoard === 'github_weekly' ? 'github_weekly' : qBoard === 'x_hot' ? 'x_hot' : 'github_daily';
  const hashPath = location.hash.slice(1).split('?')[0];
  const hashItemId = hashPath.startsWith('/radar/') ? hashPath.slice('/radar/'.length) : '';
  let deepLinkPending = q?.get('open') || hashItemId || null;

  let activeTab = initialTab;
  let readerBoard = initialTab;
  let activeId = null;
  let activeDetail = null;
  let detailLoading = false;
  let detailErr = '';
  let stateErr = '';

  let lastTrigger = null;
  let pendingFocusAct = null;
  let pushedModal = false;
  let suppressNextPop = false;

  const boards = {
    github_daily: { data: null, err: '' },
    github_weekly: { data: null, err: '' },
    x_hot: { data: null, err: '' },
  };
  const detailCache = new Map();

  const host = document.createElement('div');
  host.className = 'rx';
  host.dataset.noI18n = '';
  host.innerHTML = `<header class="r-mast">
      <div class="r-mast-l">
        <h1>AI 前沿雷达</h1>
        <span class="r-updated" id="rUpdated" role="status"><i aria-hidden="true"></i><span>读取中…</span></span>
      </div>
      <div class="r-mast-r">
        <div class="r-seg" role="group" aria-label="榜单切换" id="rBoardSeg">
          <button type="button" data-tab="github_daily" aria-pressed="${activeTab === 'github_daily'}">今日涨星</button>
          <button type="button" data-tab="github_weekly" aria-pressed="${activeTab === 'github_weekly'}">本周</button>
          <button type="button" data-tab="x_hot" aria-pressed="${activeTab === 'x_hot'}" id="rXTabBtn">X 热点</button>
        </div>
      </div>
    </header>
    <div class="r-stage" id="rStage"></div>
    <dialog class="r-reader" id="rReader" aria-label="条目详情">
      <div class="r-rd-stage" id="rRdStage">
        <button type="button" class="r-nav-side r-nav-prev" id="rPrevDesk" aria-label="上一条">
          <span class="r-nav-arrow" aria-hidden="true">←</span>
          <span class="r-nav-lbl">上一条</span>
          <small id="rPrevHint"></small>
        </button>
        <div class="r-rd-sheet" id="rRdSheet">
          <div class="r-rd-topbar">
            <button type="button" class="r-m-back" id="rBack">← 返回榜单</button>
            <span class="r-rd-pos" id="rRdPos"></span>
            <span class="r-rd-label" id="rRdLabel">第一性原理深拆解</span>
            <button type="button" class="r-close-btn" id="rClose" aria-label="关闭">×</button>
          </div>
          <div class="r-rd-scroll" id="rRdBody" data-scroll-ok tabindex="-1"></div>
          <div class="r-rd-mfoot">
            <button type="button" class="r-m-nav" id="rPrevMob">← 上一条</button>
            <span class="r-m-pos" id="rRdPosMob"></span>
            <button type="button" class="r-m-nav" id="rNextMob">下一条 →</button>
          </div>
        </div>
        <button type="button" class="r-nav-side r-nav-next" id="rNextDesk" aria-label="下一条">
          <span class="r-nav-arrow" aria-hidden="true">→</span>
          <span class="r-nav-lbl">下一条</span>
          <small id="rNextHint"></small>
        </button>
      </div>
    </dialog>`;
  root.replaceChildren(host);

  const $ = s => host.querySelector(s);
  const dlg = $('#rReader');

  function boardList(name) {
    const raw = boards[name]?.data?.items;
    return displayItems(raw, 10, name);
  }

  function findItemWithBoard(id) {
    for (const k of [readerBoard, activeTab, 'github_daily', 'github_weekly', 'x_hot']) {
      const list = boardList(k);
      const hit = list.find(x => x.id === id);
      if (hit) return { item: hit, board: k };
    }
    return { item: null, board: readerBoard };
  }

  function mergeUpdatedItem(updated) {
    if (!updated || !updated.id) return;
    detailCache.set(updated.id, updated);
    if (activeId === updated.id) activeDetail = updated;
    for (const k of ['github_daily', 'github_weekly', 'x_hot']) {
      const list = boards[k].data?.items;
      if (!Array.isArray(list)) continue;
      for (const it of list) {
        if (it.id === updated.id) {
          it.is_read = updated.is_read;
          it.saved_to_topic = updated.saved_to_topic;
          it.queued_for_deep_dive = updated.queued_for_deep_dive;
          it.has_deep_dive = updated.has_deep_dive;
        }
      }
    }
  }

  function paintBoards() {
    const curSlot = boards[activeTab];
    const curBoard = curSlot.data;
    const updEl = $('#rUpdated');
    if (curSlot.err) {
      updEl.classList.add('is-err');
      updEl.classList.remove('is-stale');
      updEl.innerHTML = `<i aria-hidden="true"></i><span>读取失败</span>`;
    } else if (curBoard) {
      const upd = updatedLabel(curBoard);
      updEl.classList.remove('is-err');
      updEl.classList.toggle('is-stale', upd.stale);
      updEl.innerHTML = `<i aria-hidden="true"></i><span>${escHtml(upd.text)}</span>`;
    } else {
      updEl.classList.remove('is-err', 'is-stale');
      updEl.innerHTML = `<i aria-hidden="true"></i><span>读取中…</span>`;
    }

    const xSlot = boards.x_hot;
    const xItems = boardList('x_hot');
    $('#rXTabBtn').textContent = xItems.length ? `X 热点 · ${xItems.length}` : 'X 热点';

    host.querySelectorAll('#rBoardSeg [data-tab]').forEach(b => {
      const on = b.dataset.tab === activeTab;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', String(on));
    });

    const stage = $('#rStage');

    if (activeTab === 'x_hot') {
      if (xSlot.err) {
        stage.innerHTML = `<section class="r-x-view">${renderXFullEmptyHtml(null, xSlot.err)}</section>`;
      } else if (!xSlot.data) {
        stage.innerHTML = `<section class="r-x-view"><p class="r-empty-board">读取 X 热点中…</p></section>`;
      } else if (!xItems.length) {
        stage.innerHTML = `<section class="r-x-view">${renderXFullEmptyHtml(xSlot.data, '')}</section>`;
      } else {
        const xFirstDay = boardFirstDayState(xItems);
        stage.innerHTML = `<section class="r-x-view">
          <div class="r-x-view-hd"><h2>今日 X 热点 · ${escHtml(xItems.length)} 条</h2><span>点击任意一条居中阅读拆解</span></div>
          <div class="r-x-view-grid">${xItems.map(it => renderXItemHtml(it, { hideNewBadge: xFirstDay.hideNewBadges })).join('')}</div>
        </section>`;
      }
      return;
    }

    // GitHub 杂志头版（今日涨星 / 本周）
    if (curSlot.err) {
      stage.innerHTML = `<div class="r-err-box" role="alert"><p>${escHtml(curSlot.err)}</p><button type="button" class="r-x-empty-btn" data-act="retry-cur">重试加载</button></div>`;
      return;
    }

    if (!curBoard) {
      stage.innerHTML = `<div class="r-front" data-state="loading"><div class="r-main"><p class="r-empty-board">读取榜单中…</p></div>${renderXAsideHtml(xSlot, xItems)}</div>`;
      return;
    }

    const list = boardList(activeTab);
    const firstDay = boardFirstDayState(list);
    const { hero, bigCards, compactCards } = partitionFrontPage(list);
    const sortHint = activeTab === 'github_weekly' ? '按本周涨星排列 · 点开看原仓库与拆解' : '按今日涨星排列 · 点开看原仓库与拆解';

    let mainInner = '';
    if (!hero) {
      mainInner = `<div class="r-empty-board" role="status">${escHtml(curBoard.error || '当前榜单还没有上榜项目')}</div>`;
    } else {
      const heroHtml = renderHeroCardHtml(hero, { hideNewBadge: firstDay.hideNewBadges, board: activeTab });
      const top3Html = bigCards.length
        ? `<div class="r-top3 is-n${bigCards.length}">${bigCards.map(it => renderBigCardHtml(it, { hideNewBadge: firstDay.hideNewBadges })).join('')}</div>`
        : '';
      const compactRange = compactCards.length === 1 ? '#5' : `#5 – #${4 + compactCards.length}`;
      const moreHtml = compactCards.length
        ? `<section class="r-more" aria-label="继续上榜">
            <div class="r-more-hd">
              <h2>继续上榜 · ${escHtml(compactRange)}</h2>
              <span>${escHtml(sortHint)}</span>
            </div>
            <div class="r-compact-grid is-n${compactCards.length}">${compactCards.map(it => renderCompactCardHtml(it, { hideNewBadge: firstDay.hideNewBadges })).join('')}</div>
          </section>`
        : '';
      mainInner = `${heroHtml}${top3Html}${moreHtml}`;
    }

    stage.innerHTML = `<div class="r-front" data-state="ready" data-count="${list.length}">
      <div class="r-main">${mainInner}</div>
      ${renderXAsideHtml(xSlot, xItems)}
    </div>`;
  }

  function paintReader({ focusAct = null, initialFocus = false } = {}) {
    if (!activeId) {
      if (dlg.open) dlg.close();
      return;
    }
    const bodyEl = $('#rRdBody');
    const prevScroll = bodyEl.scrollTop;
    const activeEl = document.activeElement;
    const keepAct = focusAct
      || (activeEl && bodyEl.contains(activeEl) ? activeEl.dataset?.act : null)
      || pendingFocusAct;

    const navList = boardList(readerBoard);
    const navFirstDay = boardFirstDayState(navList);
    const nav = readerNav(navList, activeId);
    const found = findItemWithBoard(activeId);
    // 保留列表中可能存在的 cover_* 与 displayRank（合并 detail 时以 detail 为主，但若列表有 cover 而详情无则保留）
    const item = activeDetail
      ? { ...(found.item || {}), ...activeDetail, displayRank: nav.index >= 0 ? nav.index + 1 : found.item?.displayRank }
      : found.item;
    const displayRank = nav.index >= 0 ? nav.index + 1 : (found.item?.displayRank ?? item?.rank ?? null);

    const hasDive = Boolean(item && item.has_deep_dive);
    $('#rRdLabel').textContent = detailLoading
      ? '读取详情中…'
      : hasDive
        ? '深度拆解 · 5 段'
        : '条目快览 · 未拆解';

    const posEl = $('#rRdPos');
    const posMobEl = $('#rRdPosMob');
    if (nav.index >= 0) {
      posEl.textContent = nav.posText;
      posEl.hidden = false;
      posMobEl.textContent = `${nav.index + 1} / ${nav.total}`;
    } else {
      posEl.textContent = '';
      posEl.hidden = true;
      posMobEl.textContent = '';
    }

    const pDesk = $('#rPrevDesk');
    const nDesk = $('#rNextDesk');
    const pMob = $('#rPrevMob');
    const nMob = $('#rNextMob');
    pDesk.disabled = !nav.prev;
    nDesk.disabled = !nav.next;
    pMob.disabled = !nav.prev;
    nMob.disabled = !nav.next;
    $('#rPrevHint').textContent = nav.prev ? `#${nav.prev.displayRank} ${shortHint(nav.prev)}` : '已是第 1 条';
    $('#rNextHint').textContent = nav.next ? `#${nav.next.displayRank} ${shortHint(nav.next)}` : '已是最后一条';

    renderDetailInto(bodyEl, item, {
      displayRank,
      loading: detailLoading,
      error: detailErr,
      stateErr,
      hideNewBadge: navFirstDay.hideNewBadges,
    });
    if (dlg.querySelector('#rRdTitle')) {
      dlg.setAttribute('aria-labelledby', 'rRdTitle');
      dlg.removeAttribute('aria-label');
    } else {
      dlg.removeAttribute('aria-labelledby');
      dlg.setAttribute('aria-label', '条目详情');
    }

    bodyEl.scrollTop = initialFocus ? 0 : prevScroll;
    const wasOpen = dlg.open;
    if (!wasOpen) {
      dlg.showModal();
      document.body.classList.add('r-reader-open');
    }

    if (keepAct) {
      const nextBtn = bodyEl.querySelector(`[data-act="${CSS.escape(keepAct)}"]`);
      if (nextBtn) nextBtn.focus({ preventScroll: true });
    } else if (!wasOpen || initialFocus) {
      bodyEl.focus({ preventScroll: true });
    }
  }

  async function loadBoard(name) {
    const res = await fetchRadarJson(boardUrl(name));
    if (!alive()) return;
    if (res.ok) {
      boards[name] = { data: res.data, err: '' };
    } else {
      boards[name] = { data: boards[name].data, err: res.error };
    }
    paintBoards();
    if (activeId) paintReader();
  }

  async function openDetail(id, { force = false, trigger = null, silent = false, srcBoard = null, fromStep = false, skipHistoryPush = false } = {}) {
    if (trigger) lastTrigger = trigger;
    if (srcBoard) {
      readerBoard = srcBoard;
    } else if (!fromStep) {
      const hit = findItemWithBoard(id);
      readerBoard = hit.board || activeTab;
    }

    const openingFresh = !dlg.open;
    activeId = id;
    detailErr = '';
    if (!silent) stateErr = '';

    if (openingFresh && !skipHistoryPush && !fromStep) {
      try {
        history.pushState({ ...(history.state || {}), radarOpen: id, radarModal: true }, '', location.href);
        pushedModal = true;
      } catch { /* ignore */ }
    } else if (pushedModal && fromStep) {
      try {
        history.replaceState({ ...(history.state || {}), radarOpen: id, radarModal: true }, '', location.href);
      } catch { /* ignore */ }
    }

    const cached = !force ? detailCache.get(id) : null;
    if (cached) {
      activeDetail = cached;
      detailLoading = false;
      paintReader({ initialFocus: !silent });
      return;
    }
    if (!silent) {
      activeDetail = findItemWithBoard(id).item;
      detailLoading = true;
      paintReader({ initialFocus: true });
    }

    const res = await fetchRadarJson(itemUrl(id));
    if (!alive() || activeId !== id) return;
    detailLoading = false;
    if (res.ok) {
      mergeUpdatedItem(res.data);
      activeDetail = res.data;
    } else if (!silent) {
      detailErr = res.error;
    }
    paintReader();
  }

  function stepReader(delta) {
    if (!activeId) return;
    const nav = readerNav(boardList(readerBoard), activeId);
    const target = delta < 0 ? nav.prev : nav.next;
    if (!target) return;
    openDetail(target.id, { fromStep: true, srcBoard: readerBoard });
  }

  async function writeState(id, patch, btn) {
    stateErr = '';
    const restoreAct = btn?.dataset?.act || null;
    pendingFocusAct = restoreAct;
    if (btn) btn.disabled = true;
    const res = await fetchRadarJson(itemStateUrl(id), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    if (!alive()) return;
    pendingFocusAct = null;
    if (res.ok) {
      mergeUpdatedItem(res.data);
      paintBoards();
      paintReader({ focusAct: restoreAct });
    } else {
      stateErr = res.error;
      if (btn) btn.disabled = false;
      paintReader({ focusAct: restoreAct });
    }
  }

  host.addEventListener('click', e => {
    const tabBtn = e.target.closest('[data-tab]');
    if (tabBtn) {
      const next = tabBtn.dataset.tab;
      if (next !== activeTab) {
        activeTab = next;
        paintBoards();
        if (!boards[activeTab].data || boards[activeTab].err) loadBoard(activeTab);
      }
      return;
    }

    const openBtn = e.target.closest('[data-open]');
    if (openBtn) {
      const src = openBtn.dataset.src === 'x_hot' ? 'x_hot' : activeTab;
      openDetail(openBtn.dataset.open, { trigger: openBtn, srcBoard: src });
      return;
    }

    const actBtn = e.target.closest('[data-act]');
    if (actBtn) {
      const act = actBtn.dataset.act;
      if (act === 'retry-cur') { loadBoard(activeTab); return; }
      if (act === 'retry-x') { loadBoard('x_hot'); return; }
      if (act === 'retry-detail') { openDetail(actBtn.dataset.id, { force: true, fromStep: true }); return; }

      const id = actBtn.dataset.id;
      const item = (activeDetail && activeDetail.id === id) ? activeDetail : findItemWithBoard(id).item;
      if (!item) return;
      if (act === 'save') writeState(id, { saved_to_topic: !item.saved_to_topic }, actBtn);
      else if (act === 'read') writeState(id, { is_read: !item.is_read }, actBtn);
      else if (act === 'queue') writeState(id, { queued_for_deep_dive: !item.queued_for_deep_dive }, actBtn);
    }
  });

  function closeReader({ fromPop = false, restoreFocus = true, skipHistory = false } = {}) {
    if (!activeId && !dlg.open && !pushedModal) return;
    const prevId = activeId;
    const wasPushed = pushedModal;
    activeId = null;
    activeDetail = null;
    detailLoading = false;
    detailErr = '';
    stateErr = '';
    pushedModal = false;
    document.body.classList.remove('r-reader-open');

    if (dlg.open) dlg.close();

    if (!skipHistory) {
      if (wasPushed && !fromPop) {
        suppressNextPop = true;
        history.back();
      } else if (location.hash.startsWith('#/radar/') || (location.hash.startsWith('#/radar?') && location.hash.includes('open='))) {
        try { history.replaceState(history.state, '', '#/radar'); } catch { /* ignore */ }
      }
    }

    if (restoreFocus) {
      const sel = prevId ? `[data-open="${CSS.escape(prevId)}"]` : '';
      const trig = (sel && host.querySelector(sel))
        || (lastTrigger && lastTrigger.isConnected ? lastTrigger : null);
      if (trig) trig.focus({ preventScroll: true });
    }
    lastTrigger = null;
  }

  $('#rClose').addEventListener('click', () => closeReader());
  $('#rBack').addEventListener('click', () => closeReader());
  $('#rPrevDesk').addEventListener('click', () => stepReader(-1));
  $('#rNextDesk').addEventListener('click', () => stepReader(1));
  $('#rPrevMob').addEventListener('click', () => stepReader(-1));
  $('#rNextMob').addEventListener('click', () => stepReader(1));

  dlg.addEventListener('click', e => {
    if (e.target === dlg || e.target === $('#rRdStage')) closeReader();
  });
  dlg.addEventListener('cancel', e => {
    e.preventDefault();
    closeReader();
  });
  dlg.addEventListener('close', () => {
    if (activeId || pushedModal) closeReader();
  });

  const onPopState = () => {
    if (suppressNextPop) {
      suppressNextPop = false;
      return;
    }
    if ((dlg.open || activeId) && !history.state?.radarModal) {
      closeReader({ fromPop: true });
    }
  };
  const onKeyDown = e => {
    if (!dlg.open) return;
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); stepReader(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); stepReader(1); }
  };
  const onResize = () => {
    if (activeId) paintReader();
  };
  const onDocNavClick = e => {
    if (!pushedModal) return;
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target?.closest?.('a[href^="#/"]');
    if (!a || a.target === '_blank') return;
    const href = a.getAttribute('href');
    if (!href || href === '#/radar' || href.startsWith('#/radar?') || href.startsWith('#/radar/')) return;
    e.preventDefault();
    closeReader({ restoreFocus: false, skipHistory: true });
    try { history.replaceState(null, '', location.href); } catch { /* ignore */ }
    location.replace(href);
  };

  window.addEventListener('popstate', onPopState);
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('resize', onResize);
  document.addEventListener('click', onDocNavClick, true);
  if (history.state?.radarModal && !deepLinkPending) {
    suppressNextPop = true;
    history.back();
  }
  onLeave(() => {
    window.removeEventListener('popstate', onPopState);
    window.removeEventListener('keydown', onKeyDown);
    window.removeEventListener('resize', onResize);
    document.removeEventListener('click', onDocNavClick, true);
    closeReader({ restoreFocus: false, skipHistory: true });
  });

  live(['radar'], () => {
    detailCache.clear();
    loadBoard(activeTab);
    if (activeTab !== 'x_hot') loadBoard('x_hot');
    if (activeId) openDetail(activeId, { force: true, silent: true, fromStep: true });
  });

  paintBoards();
  const loaders = [loadBoard(activeTab)];
  if (activeTab !== 'x_hot') loaders.push(loadBoard('x_hot'));
  await Promise.all(loaders);
  if (!alive()) return;
  if (deepLinkPending) {
    const openId = deepLinkPending;
    deepLinkPending = null;
    openDetail(openId, { skipHistoryPush: true });
  }
}
