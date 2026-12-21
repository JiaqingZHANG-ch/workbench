// AI 前沿雷达页（第 3 轮改版 · 方向 C 账本排行表，DESIGN.md「AI 前沿雷达」）
// 只调合同接口：/api/radar?board=...、/api/radar/items/<id>、/api/radar/items/<id>/state（只发 is_read / saved_to_topic / queued_for_deep_dive）
// 安全：所有后端文字经 escHtml 转义后再插；深拆解 Markdown 使用纯 DOM 构造的 notemd.js（wiki:false，零 innerHTML）
import { live, onLeave } from '../app.js';
import { render as renderNoteMd } from '../notemd.js';
import {
  boardFirstDayState,
  boardUrl,
  displayItems,
  escHtml,
  fmtNum,
  fmtPostedAt,
  itemCopy,
  itemStateUrl,
  itemUrl,
  metricLabel,
  rankBadge,
  readerNav,
  safeUrl,
  sparkGeometry,
  streakLabel,
  updatedLabel,
  xEmptyState,
} from '../radar.js';

let sparkUid = 0;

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

function renderTagsRowHtml(item, { maxTags = 3 } = {}) {
  const tags = Array.isArray(item.tags) ? item.tags.slice(0, maxTags) : [];
  const hasTags = tags.length > 0;
  const hasLang = !!item.lang;
  if (!hasTags && !hasLang) return '';
  const tagsHtml = hasTags ? tags.map(t => `<span class="r-tag">${escHtml(t)}</span>`).join('') : '';
  const langHtml = hasLang ? `<span class="r-lang"><i class="r-lang-dot" data-lang="${escHtml(item.lang)}"></i>${escHtml(item.lang)}</span>` : '';
  return `<div class="r-meta-tags">${tagsHtml}${langHtml}</div>`;
}

function renderSparkHtml(spark, { width = 70, height = 18, accent = false, quietEmpty = false } = {}) {
  const g = sparkGeometry(spark, { width, height });
  if (!g) {
    if (quietEmpty) {
      return `<div class="r-spark r-spark-quiet" aria-hidden="true"><span class="r-spark-dash"></span></div>`;
    }
    return `<div class="r-spark r-spark-empty" aria-label="首日收录，暂无 7 天涨星走势"><span class="r-spark-dash" aria-hidden="true"></span><span>首日收录</span></div>`;
  }
  const id = `rspg-${++sparkUid}`;
  const color = accent ? 'var(--primary)' : 'var(--ink-2)';
  const strokeCls = accent ? 'r-sp-line accent' : 'r-sp-line';
  return `<div class="r-spark" role="img" aria-label="近 ${g.values.length} 天涨星走势：${escHtml(g.values.join('、'))}">
    <svg viewBox="0 0 ${g.width} ${g.height}" width="${g.width}" height="${g.height}" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="${accent ? '0.24' : '0.14'}"/>
          <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
        </linearGradient>
      </defs>
      <path d="${g.areaD}" fill="url(#${id})"/>
      <path d="${g.lineD}" class="${strokeCls}"/>
      <circle cx="${g.last[0].toFixed(1)}" cy="${g.last[1].toFixed(1)}" r="${accent ? '2.6' : '2.2'}" class="r-sp-dot ${accent ? 'accent' : ''}"/>
    </svg>
  </div>`;
}

function renderTableRowHtml(item, idx, { hideNewBadge = false, quietEmptySpark = false } = {}) {
  const m = metricLabel(item);
  const copy = itemCopy(item);
  const top3 = idx < 3;
  const rkStr = String(item.displayRank ?? (idx + 1)).padStart(2, '0');
  const cls = ['r-row', top3 ? 'is-top3' : '', item.is_read ? 'is-read' : ''].filter(Boolean).join(' ');
  const missingTag = copy.missingZh ? `<span class="r-miss-zh">中文待补</span>` : '';
  const extraBadges = [
    missingTag,
    renderStreakHtml(item),
    renderSavedHtml(item),
    renderReadHtml(item),
    renderQueuedHtml(item),
  ].filter(Boolean).join('');

  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}" data-src="gh">
    <span class="r-rk-cell">
      <span class="r-rk-num">${escHtml(rkStr)}</span>
      ${renderRankBadgeHtml(item, { shortNew: true, hideNew: hideNewBadge })}
    </span>
    <span class="r-desc-cell">
      <span class="r-zh-line">
        <span class="r-zh">${escHtml(copy.primary || item.title)}</span>
        ${extraBadges}
      </span>
      ${copy.subtitle ? `<span class="r-en">${escHtml(copy.subtitle)}</span>` : ''}
    </span>
    <span class="r-repo-cell">
      <span class="r-repo">${escHtml(item.title)}</span>
      ${renderTagsRowHtml(item)}
    </span>
    <span class="r-spark-cell">${renderSparkHtml(item.spark, { width: 70, height: 18, accent: top3 && !item.is_read, quietEmpty: quietEmptySpark })}</span>
    <span class="r-num-cell">
      <b class="r-gain r-stars-val">${escHtml(m.primary)}</b>
      <small class="r-total">${escHtml(m.total)}</small>
    </span>
  </button>`;
}

function renderXCardHtml(item, { compact = false, hideNewBadge = false } = {}) {
  const m = metricLabel(item);
  const copy = itemCopy(item);
  const cls = ['r-x-item', compact ? 'is-compact' : '', item.is_read ? 'is-read' : ''].filter(Boolean).join(' ');
  const author = item.author_name || item.handle || '';
  const handleMeta = [item.handle, item.posted_at ? fmtPostedAt(item.posted_at) : ''].filter(Boolean).join(' · ');
  const missingTag = copy.missingZh ? `<span class="r-miss-zh">中文待补</span>` : '';

  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}" data-src="x_hot">
    <span class="r-x-hd-row">
      <span class="r-x-author-row">
        <span class="r-x-pill">X #${escHtml(item.displayRank ?? item.rank ?? 1)}</span>
        <b class="r-x-author">${escHtml(author)}</b>
        ${handleMeta ? `<span class="r-x-handle">${escHtml(handleMeta)}</span>` : ''}
        ${renderRankBadgeHtml(item, { hideNew: hideNewBadge })}
        ${renderStreakHtml(item)}
        ${renderSavedHtml(item)}
        ${renderReadHtml(item)}
        ${renderQueuedHtml(item)}
        ${missingTag}
      </span>
      <span class="r-x-likes r-stars-val">${escHtml(m.primary)}<small>${escHtml(m.unit)}</small></span>
    </span>
    <span class="r-zh r-x-zh">${escHtml(copy.primary || item.title)}</span>
    <span class="r-x-foot">
      ${copy.subtitle ? `<span class="r-en">${escHtml(copy.subtitle)}</span>` : '<span></span>'}
      ${renderTagsRowHtml(item, { maxTags: compact ? 2 : 3 })}
    </span>
  </button>`;
}

function renderXBottomHtml(xSlot, xItems, { compactLaptop = false } = {}) {
  const xb = xSlot.data;
  if (xSlot.err || !xb || !xItems.length) {
    const empty = xEmptyState(xb, xSlot.err);
    const showPill = Boolean(xSlot.err || xb?.error);
    return `<section class="r-x-bottom is-empty" aria-label="X 热点状态">
      <div class="r-x-single-row is-static" role="status">
        <span class="r-x-tag">X 热点</span>
        <span class="${showPill ? 'r-x-err-pill' : 'r-x-muted-pill'}">${escHtml(empty.message)}</span>
        <span class="r-x-hint">${xb && !xb.as_of && !xb.error && !xSlot.err ? '接入抓手后在此展示 1–3 条高信噪比动态' : ''}</span>
        ${xSlot.err ? `<button type="button" class="r-x-retry" data-act="retry-x">重试加载</button>` : '<span></span>'}
      </div>
    </section>`;
  }

  if (xItems.length === 1) {
    const x0 = xItems[0];
    const m = metricLabel(x0);
    const copy = itemCopy(x0);
    const author = x0.author_name || x0.handle || '';
    const missingTag = copy.missingZh ? `<span class="r-miss-zh">中文待补</span>` : '';
    return `<section class="r-x-bottom is-single" aria-label="X 热点精选">
      <button type="button" class="r-x-single-row ${x0.is_read ? 'is-read' : ''}" data-open="${escHtml(x0.id)}" data-src="x_hot">
        <span class="r-x-tag">X 热点 · 1 条</span>
        <span class="r-x-who"><b>${escHtml(author)}</b>${x0.handle ? `<small>${escHtml(x0.handle)}</small>` : ''}</span>
        <span class="r-x-sub">
          <span class="r-x-zh-line"><span class="r-zh">${escHtml(copy.primary || x0.title)}</span>${missingTag}</span>
          ${copy.subtitle ? `<span class="r-en">${escHtml(copy.subtitle)}</span>` : ''}
        </span>
        <span class="r-x-likes r-stars-val">${escHtml(m.primary)}<small>${escHtml(m.unit)}</small></span>
      </button>
    </section>`;
  }

  // 多条（最多展示 3 条）：矮笔记本上收成单行入口防溢出，1440 桌面展开 2–3 列横带
  const shown = xItems.slice(0, 3);
  if (compactLaptop) {
    const x0 = shown[0];
    const copy = itemCopy(x0);
    return `<section class="r-x-bottom is-single" aria-label="X 热点精选">
      <button type="button" class="r-x-single-row" data-tab="x_hot">
        <span class="r-x-tag">X 热点 · ${escHtml(shown.length)} 条</span>
        <span class="r-x-who"><b>${escHtml(x0.author_name || x0.handle || '')}</b></span>
        <span class="r-x-sub"><span class="r-zh">${escHtml(copy.primary || x0.title)}</span></span>
        <span class="r-x-more-cta">展开全部 ${escHtml(shown.length)} 条 →</span>
      </button>
    </section>`;
  }

  const xFirstDay = boardFirstDayState(xItems);
  return `<section class="r-x-bottom is-multi is-n${shown.length}" aria-label="X 热点精选">
    <div class="r-x-band-hd">
      <div class="r-x-band-title">
        <b>X 热点精选</b>
        <span class="r-x-count">今日 ${escHtml(shown.length)} 条</span>
      </div>
      <span class="r-x-band-sub">点卡片居中阅读拆解</span>
    </div>
    <div class="r-x-cards">${shown.map(it => renderXCardHtml(it, { compact: true, hideNewBadge: xFirstDay.hideNewBadges })).join('')}</div>
  </section>`;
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
  const kpi1 = isGH ? { k: '总星', v: fmtNum(m.total) } : { k: '当前点赞', v: fmtNum(m.value) };
  const kpi2 = isGH
    ? { k: m.kind === 'stars_week' ? '本周涨星' : '今日涨星', v: `+${fmtNum(m.value)}`, accent: true }
    : { k: '所在排名', v: `#${displayRank || item.rank || '—'}`, accent: true };
  const kpi3 = { k: '上榜天数', v: `第 ${item.streak_days || 1} 天` };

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

  const dd = item.deep_dive || null;
  const hasDive = Boolean(item.has_deep_dive && dd);
  // 未拆解时不显示「一句话总结」框，避免与标题重复
  const tldrText = hasDive && dd.tldr ? dd.tldr : '';
  const tldrHtml = tldrText ? `<p class="r-tldr"><b>一句话总结：</b>${escHtml(tldrText)}</p>` : '';

  const kpiGrid = `<div class="r-det-kpis">
    <div class="r-kpi"><span>${kpi1.k}</span><b>${escHtml(kpi1.v)}</b></div>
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
    ${subIdent ? `<div class="r-det-ident r-repo-wrap">${escHtml(subIdent)}</div>` : ''}
    ${tldrHtml}
    ${kpiGrid}
    ${actionBar}
    ${stateErr ? `<p class="r-inline-err" role="alert">${escHtml(stateErr)}</p>` : ''}
  </header>`;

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
  host.className = 'rx fit';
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
  const isMobile = () => window.innerWidth <= 820;
  const isShortLaptop = () => !isMobile() && (window.innerHeight <= 820 || window.innerWidth <= 1180);

  function boardList(name) {
    const raw = boards[name]?.data?.items;
    return displayItems(raw, 10);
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
    const mob = isMobile();
    const shortDesk = isShortLaptop();
    stage.classList.toggle('has-x-multi', !mob && !shortDesk && activeTab !== 'x_hot' && xItems.length >= 2);

    if (activeTab === 'x_hot') {
      if (xSlot.err) {
        stage.innerHTML = `<section class="r-x-view" data-scroll-ok>${renderXFullEmptyHtml(null, xSlot.err)}</section>`;
      } else if (!xSlot.data) {
        stage.innerHTML = `<section class="r-x-view" data-scroll-ok><p class="r-empty-board">读取 X 热点中…</p></section>`;
      } else if (!xItems.length) {
        stage.innerHTML = `<section class="r-x-view" data-scroll-ok>${renderXFullEmptyHtml(xSlot.data, '')}</section>`;
      } else {
        const xFirstDay = boardFirstDayState(xItems);
        stage.innerHTML = `<section class="r-x-view" data-scroll-ok>
          <div class="r-x-view-hd"><b>今日 X 热点 · ${escHtml(xItems.length)} 条</b><span>点击任意一条居中阅读拆解</span></div>
          <div class="r-x-view-list">${xItems.map(it => renderXCardHtml(it, { hideNewBadge: xFirstDay.hideNewBadges })).join('')}</div>
        </section>`;
      }
      return;
    }

    // GitHub 排行表（今日涨星 / 本周）
    if (curSlot.err) {
      stage.innerHTML = `<div class="r-err-box" role="alert"><p>${escHtml(curSlot.err)}</p><button type="button" class="r-x-empty-btn" data-act="retry-cur">重试加载</button></div>`;
      return;
    }

    if (!curBoard) {
      stage.innerHTML = `<section class="r-table-card"><div class="r-tbody" data-scroll-ok><p class="r-empty-board">读取榜单中…</p></div></section>`;
      return;
    }

    const list = boardList(activeTab);
    const firstDay = boardFirstDayState(list);
    const gainColTitle = activeTab === 'github_weekly' ? '本周涨星' : '今日涨星';
    const sparkColTitle = firstDay.allSparkEmpty ? '7 日趋势 · 明天起有' : '7 日趋势';
    const tableCls = [
      'r-table-card',
      firstDay.hideNewBadges ? 'is-no-rank-badge' : '',
      firstDay.allSparkEmpty ? 'is-spark-firstday' : '',
    ].filter(Boolean).join(' ');
    const tbodyHtml = list.length
      ? list.map((it, idx) => renderTableRowHtml(it, idx, {
        hideNewBadge: firstDay.hideNewBadges,
        quietEmptySpark: firstDay.allSparkEmpty,
      })).join('')
      : `<div class="r-empty-board" role="status">${escHtml(curBoard.error || '当前榜单还没有上榜项目')}</div>`;

    const mobileFirstDayBar = mob && firstDay.allSparkEmpty
      ? `<div class="r-m-firstday-hint">首日收录 · 明天起显示 7 日趋势与名次变化</div>`
      : '';
    const xBottom = mob ? '' : renderXBottomHtml(xSlot, xItems, { compactLaptop: shortDesk });

    stage.innerHTML = `<section class="${tableCls}" aria-label="AI 前沿排行表">
        <div class="r-thead" aria-hidden="true">
          <span>排名</span>
          <span>项目内容（中文主文案 / 英文原文）</span>
          <span>仓库 · 标签 · 语言</span>
          <span class="ta-c">${escHtml(sparkColTitle)}</span>
          <span class="ta-r">${escHtml(gainColTitle)}</span>
        </div>
        ${mobileFirstDayBar}
        <div class="r-tbody" data-scroll-ok>${tbodyHtml}</div>
      </section>
      ${xBottom}`;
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
    const item = activeDetail || found.item;
    const displayRank = nav.index >= 0 ? nav.index + 1 : (found.item?.displayRank ?? item?.rank ?? null);

    const hasDive = Boolean(item && item.has_deep_dive);
    $('#rRdLabel').textContent = detailLoading
      ? '读取详情中…'
      : hasDive
        ? '第一性原理深拆解'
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
      // 打开阅读层时焦点进入阅读容器（键盘可直接翻页/Tab，鼠标与触屏点击不出现多余按钮焦点框）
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

    // 浏览器后退键关闭阅读层：首次从列表打开时 pushState（同 URL，不触发 app.js hashchange 重画），翻条时 replaceState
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
    // 先同步清掉状态再调 dlg.close()，避免 close 事件异步触发前被 resize / loadBoard / live 重开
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
      // 关掉阅读层后，焦点回到当前正在看的那一条（翻条后回当前行），找不到再退回最早触发按钮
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

  // 点阅读层外暗色背景关闭；Esc 走 cancel 事件同步走 closeReader()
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
    paintBoards();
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
