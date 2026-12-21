// AI 前沿雷达页（方向 C：今日简报，DESIGN.md「AI 前沿雷达」）
// 只调合同 v1.1 接口：/api/radar?board=...、/api/radar/items/<id>、/api/radar/items/<id>/state（只发 is_read / saved_to_topic / queued_for_deep_dive）
// 安全：所有后端文字经 escHtml 转义后再插；深拆解 Markdown 使用已核验纯 DOM 构造的 notemd.js（零 innerHTML）
import { live, onLeave } from '../app.js';
import { render as renderNoteMd } from '../notemd.js';
import {
  boardUrl,
  escHtml,
  fmtNum,
  fmtPostedAt,
  fmtTimeHM,
  itemStateUrl,
  itemUrl,
  metricLabel,
  rankBadge,
  safeUrl,
  sparkGeometry,
  splitRepo,
  streakLabel,
  summaryText,
  topItems,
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

function renderRankBadgeHtml(item) {
  const b = rankBadge(item);
  return `<span class="r-badge r-badge-${b.kind}" aria-label="${escHtml(b.label)}">${escHtml(b.text)}</span>`;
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

function renderTagsRowHtml(item) {
  const tags = Array.isArray(item.tags) ? item.tags.slice(0, 3) : [];
  const hasTags = tags.length > 0;
  const hasLang = !!item.lang;
  if (!hasTags && !hasLang) return '';
  const tagsHtml = hasTags ? tags.map(t => `<span class="r-tag">${escHtml(t)}</span>`).join('') : '';
  const langHtml = hasLang ? `<span class="r-lang"><i class="r-lang-dot" data-lang="${escHtml(item.lang)}"></i>${escHtml(item.lang)}</span>` : '';
  return `<div class="r-meta-tags">${tagsHtml}${langHtml}</div>`;
}

function renderSparkHtml(spark, { width = 92, height = 28, large = false, accent = false } = {}) {
  const g = sparkGeometry(spark, { width, height, large });
  if (!g) {
    return `<div class="r-spark r-spark-empty ${large ? 'r-spark-lg' : ''}" aria-label="首日收录，暂无 7 天涨星走势"><span class="r-spark-dash" aria-hidden="true"></span><span>首日收录</span></div>`;
  }
  const id = `rspg-${++sparkUid}`;
  const color = accent ? 'var(--primary)' : 'var(--ink)';
  const strokeCls = accent ? 'r-sp-line accent' : 'r-sp-line';
  return `<div class="r-spark ${large ? 'r-spark-lg' : ''}" role="img" aria-label="近 ${g.values.length} 天涨星走势：${escHtml(g.values.join('、'))}">
    <svg viewBox="0 0 ${g.width} ${g.height}" width="${g.width}" height="${g.height}" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="${large ? '0.22' : '0.15'}"/>
          <stop offset="100%" stop-color="${color}" stop-opacity="0.01"/>
        </linearGradient>
      </defs>
      ${large ? `<line x1="0" y1="${(g.height - 1).toFixed(1)}" x2="${g.width}" y2="${(g.height - 1).toFixed(1)}" class="r-sp-base"/>` : ''}
      <path d="${g.areaD}" fill="url(#${id})"/>
      <path d="${g.lineD}" class="${strokeCls}"/>
      ${large && !g.peakIsLast ? `<circle cx="${g.peak[0].toFixed(1)}" cy="${g.peak[1].toFixed(1)}" r="2.2" class="r-sp-peak"/>` : ''}
      <circle cx="${g.last[0].toFixed(1)}" cy="${g.last[1].toFixed(1)}" r="${large ? '3.2' : '2.5'}" class="r-sp-dot ${accent ? 'accent' : ''}"/>
    </svg>
  </div>`;
}

function renderHeroCardHtml(item, idx) {
  const { owner, repo } = splitRepo(item.title);
  const m = metricLabel(item);
  const text = summaryText(item);
  const tagsHtml = renderTagsRowHtml(item);
  const cls = ['r-hero-card', idx === 0 ? 'rank1' : '', item.is_read ? 'is-read' : ''].filter(Boolean).join(' ');
  const repoHtml = owner ? `<span>${escHtml(owner)}/</span>${escHtml(repo)}` : escHtml(repo);
  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}">
    <div class="r-hc-top">
      <div class="r-hc-rank">
        <span class="r-rk-num">#${escHtml(item.rank)}</span>
        ${renderRankBadgeHtml(item)}
        ${renderStreakHtml(item)}
      </div>
      <div class="r-hc-marks">${renderSavedHtml(item)}${renderReadHtml(item)}</div>
    </div>
    <div class="r-hc-metric">
      <div class="r-hc-big r-stars-val">${escHtml(m.primary)}<small>${escHtml(m.unit)}</small></div>
      <span class="r-hc-total">${escHtml(m.total)}</span>
    </div>
    <div class="r-hc-spark">${renderSparkHtml(item.spark, { width: 220, height: 40, large: true, accent: idx === 0 && !item.is_read })}</div>
    <div class="r-hc-repo r-repo-name">${repoHtml}</div>
    <p class="r-hc-desc r-oneliner">${escHtml(text)}</p>
    ${tagsHtml ? `<div class="r-hc-foot">${tagsHtml}</div>` : ''}
  </button>`;
}

function renderTableRowHtml(item) {
  const { owner, repo } = splitRepo(item.title);
  const m = metricLabel(item);
  const text = summaryText(item);
  const tagsHtml = renderTagsRowHtml(item);
  const cls = ['r-tbl-row', item.is_read ? 'is-read' : ''].filter(Boolean).join(' ');
  const repoText = owner ? `${owner}/${repo}` : repo;
  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}">
    <span class="r-tr-rk">#${escHtml(item.rank)}</span>
    <div class="r-tr-name">
      <div class="r-tr-repo r-repo-name">${escHtml(repoText)}</div>
      <div class="r-tr-badges">
        ${renderRankBadgeHtml(item)}
        ${renderStreakHtml(item)}
        ${renderSavedHtml(item)}
        ${renderReadHtml(item)}
      </div>
    </div>
    <div class="r-tr-desc">
      <p class="r-oneliner">${escHtml(text)}</p>
      ${tagsHtml}
    </div>
    <div class="r-tr-spark">${renderSparkHtml(item.spark, { width: 80, height: 22 })}</div>
    <div class="r-tr-stars"><b class="r-stars-val">${escHtml(m.primary)} ${escHtml(m.unit)}</b><small>${escHtml(m.total)}</small></div>
  </button>`;
}

function renderXItemHtml(item) {
  const m = metricLabel(item);
  const summary = summaryText(item);
  const tagsHtml = renderTagsRowHtml(item);
  const cls = ['r-x-item', item.is_read ? 'is-read' : ''].filter(Boolean).join(' ');
  return `<button type="button" class="${cls}" data-open="${escHtml(item.id)}">
    <div class="r-x-t1">
      <b class="r-x-author">${escHtml(item.author_name || item.handle || '')}</b>
      <span class="r-read-tag">#${escHtml(item.rank)}</span>
    </div>
    <div class="r-x-t2">
      ${item.handle ? `<span class="r-x-handle">${escHtml(item.handle)}</span><span>·</span>` : ''}
      ${item.posted_at ? `<time>${escHtml(fmtPostedAt(item.posted_at))}</time>` : ''}
      ${renderRankBadgeHtml(item)}
      ${renderStreakHtml(item)}
      ${renderSavedHtml(item)}
      ${renderReadHtml(item)}
    </div>
    <p class="r-x-title">${escHtml(item.title)}</p>
    ${summary && summary !== item.title ? `<p class="r-oneliner">${escHtml(summary)}</p>` : ''}
    <div class="r-x-foot">
      <span class="r-x-likes">${escHtml(m.primary)}<span>${escHtml(m.unit)}</span></span>
      ${tagsHtml}
    </div>
  </button>`;
}

function renderXEmptyHtml(boardObj, netErr) {
  const { title, message } = xEmptyState(boardObj, netErr);
  const upd = updatedLabel(boardObj);
  return `<div class="r-x-empty" role="status">
    <div class="r-x-empty-art" aria-hidden="true">
      <svg viewBox="0 0 88 88" width="72" height="72">
        <circle cx="44" cy="44" r="36" fill="none" stroke="var(--line)" stroke-width="1.2" stroke-dasharray="3 4"/>
        <circle cx="44" cy="44" r="22" fill="none" stroke="var(--primary-border)" stroke-width="1.2"/>
        <circle cx="44" cy="44" r="9" fill="var(--primary-soft)" stroke="currentColor" stroke-width="1.4"/>
        <path d="M44 44 L65 25" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/>
        <circle cx="44" cy="44" r="3" fill="currentColor"/>
        <circle cx="65" cy="25" r="3" fill="var(--surface)" stroke="currentColor" stroke-width="1.6"/>
      </svg>
    </div>
    <h3 class="r-x-empty-title">${escHtml(title)}</h3>
    <p class="r-x-empty-err">${escHtml(message)}</p>
    <p class="r-x-empty-meta"><span>状态：${escHtml(upd.text)}</span></p>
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

function renderDetailInto(container, item, { loading = false, error = '', stateErr = '' } = {}) {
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
  const kpi1 = isGH ? { k: '总星数', v: fmtNum(m.total) } : { k: '当前点赞', v: fmtNum(m.value) };
  const kpi2 = isGH
    ? { k: m.kind === 'stars_week' ? '本周涨星' : '今日涨星', v: `+${fmtNum(m.value)}`, accent: true }
    : { k: '所在排名', v: `#${item.rank || '—'}`, accent: true };
  const kpi3 = { k: '上榜天数', v: `第 ${item.streak_days || 1} 天` };

  const safeHref = safeUrl(item.url);
  const headerTitle = isGH
    ? `<h2 class="r-det-title r-repo-wrap" id="rDrTitle">${escHtml(item.title)}</h2>`
    : `<div class="r-det-xhead"><b class="r-det-xauthor">${escHtml(item.author_name || '')}</b><span class="r-det-xhandle">${escHtml(item.handle || '')}${item.posted_at ? ' · ' + escHtml(fmtPostedAt(item.posted_at)) : ''}</span></div><h2 class="r-det-title" id="rDrTitle">${escHtml(item.title)}</h2>`;

  const badgesLine = `<div class="r-det-badges">
    ${item.rank ? `<span class="r-rank-pill">#${escHtml(item.rank)}</span>` : ''}
    ${renderRankBadgeHtml(item)}
    ${renderStreakHtml(item)}
    ${item.lang ? `<span class="r-lang"><i class="r-lang-dot" data-lang="${escHtml(item.lang)}"></i>${escHtml(item.lang)}</span>` : ''}
    ${(Array.isArray(item.tags) ? item.tags.slice(0, 3) : []).map(t => `<span class="r-tag">${escHtml(t)}</span>`).join('')}
  </div>`;

  const dd = item.deep_dive || null;
  const tldrHtml = dd && dd.tldr ? `<p class="r-tldr">${escHtml(dd.tldr)}</p>` : '';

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
    ${headerTitle}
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

  if (!item.has_deep_dive || !dd) {
    const queued = !!item.queued_for_deep_dive;
    const summary = summaryText(item) || '暂无描述';
    const card = document.createElement('section');
    card.className = 'r-nodive-card';
    card.innerHTML = `<div class="r-nodive-top">
        <span class="r-nodive-pill">今天没拆</span>
        <span class="r-nodive-sub">仅完成自动抓取与基础指标建档</span>
      </div>
      <p class="r-nodive-desc">${escHtml(summary)}</p>
      ${item.one_liner && item.desc && item.one_liner !== item.desc ? `<p class="r-nodive-orig">${escHtml(item.desc)}</p>` : ''}
      <div class="r-nodive-cta">
        <button type="button" class="r-queue-btn ${queued ? 'queued' : ''}" data-act="queue" data-id="${escHtml(item.id)}" aria-pressed="${queued}">
          ${queued
            ? '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg><span>已排队</span>'
            : '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3.5v9M3.5 8h9"/></svg><span>加入下次深拆解队列</span>'}
        </button>
        <span class="r-nodive-hint">${queued ? '已登记，下一次定时任务会自动写入 5 段第一性原理拆解' : '不消耗额外 API 额度，由下次定时任务顺带生成'}</span>
      </div>`;
    article.append(card);
    container.append(article);
    return;
  }

  // 完整 5 段深拆解：Markdown 正文用纯 DOM 的 notemd.js 渲染（绝不 innerHTML 后端 Markdown）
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
    // 禁用 Obsidian 嵌图与 wikilink（![[...]] / [[...]] 原样当纯文字，防止外部文本读本机库文件）
    const nodes = renderNoteMd(String(sec.md || ''), { wiki: false });
    mdBox.append(...nodes);
    secEl.append(mdBox);

    body.append(secEl);
  }

  // 附带链接（如有除主链接外的其他链接）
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

export async function render(root, alive, q) {
  const initialBoard = q?.get('board') === 'github_weekly' ? 'github_weekly' : 'github_daily';
  const hashPath = location.hash.slice(1).split('?')[0];
  const hashItemId = hashPath.startsWith('/radar/') ? hashPath.slice('/radar/'.length) : '';
  const initialOpen = q?.get('open') || hashItemId || null;

  let ghBoard = initialBoard;
  let mTab = q?.get('board') === 'x_hot' ? 'x_hot' : initialBoard;
  let activeId = initialOpen;
  let activeDetail = null;
  let detailLoading = false;
  let detailErr = '';
  let stateErr = '';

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
      <div class="r-mast-left">
        <h1>AI 前沿雷达</h1>
        <span class="r-updated" id="rUpdated" role="status"><i aria-hidden="true"></i><span>读取中…</span></span>
      </div>
      <div class="r-mast-right">
        <div class="r-seg" role="group" aria-label="GitHub 榜周期" id="rDeskSeg">
          <button type="button" data-gh="github_daily" aria-pressed="${ghBoard === 'github_daily'}">今日涨星</button>
          <button type="button" data-gh="github_weekly" aria-pressed="${ghBoard === 'github_weekly'}">本周</button>
        </div>
      </div>
    </header>
    <div class="r-grid">
      <div class="r-left">
        <div class="r-hero-head">
          <div class="r-hero-title">
            <h2 id="rHeroHeading">${ghBoard === 'github_weekly' ? '本周领涨 Top 3' : '今日领涨 Top 3'}</h2>
            <span>7 天涨星轨迹 · 点卡片看深拆解</span>
          </div>
        </div>
        <section class="r-top3" id="rTop3" aria-label="Top 3 领涨大卡"></section>
        <div class="r-snap-dots" id="rSnapDots" aria-label="切换 Top 3 卡片">
          <button type="button" class="on" data-dot="0" aria-label="第 1 张"></button>
          <button type="button" data-dot="1" aria-label="第 2 张"></button>
          <button type="button" data-dot="2" aria-label="第 3 张"></button>
        </div>
        <div class="r-m-seg">
          <div class="r-seg" role="group" aria-label="榜单切换">
            <button type="button" data-mtab="github_daily" aria-pressed="${mTab === 'github_daily'}">更多今日</button>
            <button type="button" data-mtab="github_weekly" aria-pressed="${mTab === 'github_weekly'}">本周榜</button>
            <button type="button" data-mtab="x_hot" aria-pressed="${mTab === 'x_hot'}">X 热点</button>
          </div>
        </div>
        <section class="r-more-box" id="rMoreBox" aria-label="第 4 至 10 名列表">
          <div class="r-more-hd">
            <b id="rMoreTitle">第 4 – 10 名 · 紧凑追踪</b>
            <span id="rMoreCount"></span>
          </div>
          <div class="r-more-list" id="rMoreList" data-scroll-ok></div>
        </section>
      </div>
      <aside class="r-x-rail" id="rXRail" aria-label="X 热点榜">
        <div class="r-x-hd">
          <h2>X 热点榜</h2>
          <span id="rXMeta"></span>
        </div>
        <div class="r-x-list" id="rXList" data-scroll-ok></div>
      </aside>
    </div>
    <dialog class="r-drawer" id="rDrawer" aria-labelledby="rDrTitle">
      <div class="r-drawer-bar">
        <button type="button" class="r-m-back" id="rBack">← 返回简报</button>
        <span class="r-drawer-bar-label" id="rDrLabel">第一性原理深拆解</span>
        <button type="button" class="r-close-btn" id="rClose" aria-label="关闭">×</button>
      </div>
      <div class="r-drawer-scroll" id="rDrBody" data-scroll-ok></div>
    </dialog>`;
  root.replaceChildren(host);

  const $ = s => host.querySelector(s);
  const dlg = $('#rDrawer');
  const top3El = $('#rTop3');
  const isMobile = () => window.innerWidth <= 820;
  let lastTrigger = null;
  let pendingFocusAct = null;

  // 深链同步：写 #/radar/<id>（不编码）或回到 #/radar，走 history.replaceState 避免触发 hashchange 整页重画与丢滚动位置
  function syncRadarHash(nextHash) {
    if (location.hash === nextHash) return;
    try {
      history.replaceState(history.state, '', nextHash);
    } catch { /* ignore */ }
  }

  function findItemInBoards(id) {
    for (const k of ['github_daily', 'github_weekly', 'x_hot']) {
      const hit = boards[k].data?.items?.find(x => x.id === id);
      if (hit) return hit;
    }
    return null;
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
    const gbSlot = boards[ghBoard];
    const gb = gbSlot.data;
    const updEl = $('#rUpdated');
    if (gbSlot.err) {
      updEl.classList.add('is-err');
      updEl.classList.remove('is-stale');
      updEl.innerHTML = `<i aria-hidden="true"></i><span>读取失败</span>`;
    } else if (gb) {
      const upd = updatedLabel(gb);
      updEl.classList.remove('is-err');
      updEl.classList.toggle('is-stale', upd.stale);
      updEl.innerHTML = `<i aria-hidden="true"></i><span>${escHtml(upd.text)}</span>`;
    }

    $('#rHeroHeading').textContent = ghBoard === 'github_weekly' ? '本周领涨 Top 3' : '今日领涨 Top 3';
    const heroHead = $('.r-hero-head');
    const moreBox = $('#rMoreBox');
    const dots = $('#rSnapDots');

    if (gbSlot.err) {
      heroHead.hidden = true;
      moreBox.hidden = true;
      dots.hidden = true;
      top3El.innerHTML = `<div class="r-err-box r-empty-board" role="alert"><p>${escHtml(gbSlot.err)}</p><button type="button" class="r-x-empty-btn" data-act="retry-gh">重试加载</button></div>`;
      $('#rMoreList').innerHTML = '';
    } else if (!gb) {
      heroHead.hidden = false;
      moreBox.hidden = false;
      dots.hidden = true;
      top3El.innerHTML = `<p class="r-empty-board">读取榜单中…</p>`;
      $('#rMoreList').innerHTML = '';
    } else {
      heroHead.hidden = false;
      moreBox.hidden = false;
      const list = topItems(gb.items, 10);
      const top3 = list.slice(0, 3);
      const rest = list.slice(3);
      if (!list.length) {
        const msg = gb.error ? gb.error : '当前榜单还没有上榜项目';
        top3El.innerHTML = `<div class="r-empty-board" role="status">${escHtml(msg)}</div>`;
        $('#rMoreTitle').textContent = '第 4 – 10 名 · 紧凑追踪';
        $('#rMoreCount').textContent = '0 项';
        $('#rMoreList').innerHTML = '';
      } else {
        top3El.innerHTML = top3.map((it, idx) => renderHeroCardHtml(it, idx)).join('');
        $('#rMoreTitle').textContent = rest.length ? `第 4 – ${list.length} 名 · 紧凑追踪` : '第 4 – 10 名 · 紧凑追踪';
        $('#rMoreCount').textContent = `${rest.length} 项`;
        $('#rMoreList').innerHTML = rest.length
          ? rest.map(renderTableRowHtml).join('')
          : `<p class="r-empty-board">本期共 ${list.length} 项，已全部在上方展示</p>`;
      }
      // 更新圆点个数与选中态
      dots.hidden = top3.length <= 1;
      dots.innerHTML = top3
        .map((_, idx) => `<button type="button" class="${idx === 0 ? 'on' : ''}" data-dot="${idx}" aria-label="第 ${idx + 1} 张"></button>`)
        .join('');
    }

    // X 热点列
    const xSlot = boards.x_hot;
    const xb = xSlot.data;
    const xItems = xb ? topItems(xb.items, 10) : [];
    if (xSlot.err) {
      $('#rXMeta').textContent = '读取失败';
      $('#rXList').innerHTML = renderXEmptyHtml(null, xSlot.err);
    } else if (!xb) {
      $('#rXMeta').textContent = '读取中…';
      $('#rXList').innerHTML = `<p class="r-empty-board">读取 X 热点中…</p>`;
    } else if (!xItems.length) {
      $('#rXMeta').textContent = xb.as_of ? fmtTimeHM(xb.as_of) : '从没更新过';
      $('#rXList').innerHTML = renderXEmptyHtml(xb, '');
    } else {
      $('#rXMeta').textContent = `${xItems.length} 条 · ${fmtTimeHM(xb.as_of)}`;
      $('#rXList').innerHTML = xItems.map(renderXItemHtml).join('');
    }

    // 切换按钮激活态
    host.querySelectorAll('[data-gh]').forEach(b => {
      const on = b.dataset.gh === ghBoard;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', String(on));
    });
    host.querySelectorAll('[data-mtab]').forEach(b => {
      const on = b.dataset.mtab === mTab;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', String(on));
    });

    const xRail = $('#rXRail');
    if (isMobile()) {
      moreBox.dataset.mHide = mTab === 'x_hot' ? '1' : '0';
      xRail.dataset.mShow = mTab === 'x_hot' ? '1' : '0';
    } else {
      moreBox.dataset.mHide = '0';
      xRail.dataset.mShow = '0';
    }
  }

  function paintDrawer({ focusAct = null } = {}) {
    if (!activeId) {
      if (dlg.open) dlg.close();
      return;
    }
    const bodyEl = $('#rDrBody');
    const prevScroll = bodyEl.scrollTop;
    const activeEl = document.activeElement;
    const keepAct = focusAct
      || (activeEl && bodyEl.contains(activeEl) ? activeEl.dataset?.act : null)
      || pendingFocusAct;
    const item = activeDetail || findItemInBoards(activeId);
    const hasDive = Boolean(item && item.has_deep_dive);
    $('#rDrLabel').textContent = detailLoading
      ? '读取详情中…'
      : hasDive
        ? '第一性原理深拆解'
        : '条目快览 · 未拆解';
    renderDetailInto(bodyEl, item, { loading: detailLoading, error: detailErr, stateErr });
    bodyEl.scrollTop = prevScroll;
    if (!dlg.open) dlg.showModal();
    if (keepAct) {
      const nextBtn = bodyEl.querySelector(`[data-act="${CSS.escape(keepAct)}"]`);
      if (nextBtn) nextBtn.focus({ preventScroll: true });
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
  }

  async function openDetail(id, { force = false, trigger = null, silent = false } = {}) {
    if (trigger) lastTrigger = trigger;
    activeId = id;
    detailErr = '';
    if (!silent) stateErr = '';
    syncRadarHash(`#/radar/${id}`);
    const cached = !force ? detailCache.get(id) : null;
    if (cached) {
      activeDetail = cached;
      detailLoading = false;
      paintDrawer();
      return;
    }
    if (!silent) {
      activeDetail = findItemInBoards(id);
      detailLoading = true;
      paintDrawer();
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
    paintDrawer();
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
      paintDrawer({ focusAct: restoreAct });
    } else {
      stateErr = res.error;
      if (btn) btn.disabled = false;
      paintDrawer({ focusAct: restoreAct });
    }
  }

  // 手机 Top 3 横滑圆点联动
  top3El.addEventListener('scroll', () => {
    const cards = [...top3El.querySelectorAll('.r-hero-card')];
    if (!cards.length) return;
    const w = cards[0].offsetWidth + 10;
    const idx = Math.max(0, Math.min(cards.length - 1, Math.round(top3El.scrollLeft / w)));
    host.querySelectorAll('[data-dot]').forEach(d => d.classList.toggle('on', Number(d.dataset.dot) === idx));
  }, { passive: true });

  host.addEventListener('click', e => {
    const dot = e.target.closest('[data-dot]');
    if (dot) {
      const idx = Number(dot.dataset.dot);
      const card = top3El.querySelectorAll('.r-hero-card')[idx];
      if (card) card.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
      return;
    }

    const ghBtn = e.target.closest('[data-gh]');
    if (ghBtn) {
      const next = ghBtn.dataset.gh;
      if (next !== ghBoard) {
        ghBoard = next;
        mTab = next;
        paintBoards();
        if (!boards[ghBoard].data || boards[ghBoard].err) loadBoard(ghBoard);
      }
      return;
    }

    const mBtn = e.target.closest('[data-mtab]');
    if (mBtn) {
      mTab = mBtn.dataset.mtab;
      if (mTab !== 'x_hot') {
        ghBoard = mTab;
        if (!boards[ghBoard].data || boards[ghBoard].err) loadBoard(ghBoard);
      }
      paintBoards();
      return;
    }

    const openBtn = e.target.closest('[data-open]');
    if (openBtn) {
      openDetail(openBtn.dataset.open, { trigger: openBtn });
      return;
    }

    const actBtn = e.target.closest('[data-act]');
    if (actBtn) {
      const act = actBtn.dataset.act;
      if (act === 'retry-gh') { loadBoard(ghBoard); return; }
      if (act === 'retry-x') { loadBoard('x_hot'); return; }
      if (act === 'retry-detail') { openDetail(actBtn.dataset.id, { force: true }); return; }

      const id = actBtn.dataset.id;
      const item = (activeDetail && activeDetail.id === id) ? activeDetail : findItemInBoards(id);
      if (!item) return;
      if (act === 'save') writeState(id, { saved_to_topic: !item.saved_to_topic }, actBtn);
      else if (act === 'read') writeState(id, { is_read: !item.is_read }, actBtn);
      else if (act === 'queue') writeState(id, { queued_for_deep_dive: !item.queued_for_deep_dive }, actBtn);
    }
  });

  $('#rClose').addEventListener('click', () => dlg.close());
  $('#rBack').addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', e => {
    if (e.target !== dlg) return;
    const r = dlg.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dlg.close();
  });
  dlg.addEventListener('close', () => {
    const prevId = activeId;
    activeId = null;
    activeDetail = null;
    detailLoading = false;
    detailErr = '';
    stateErr = '';
    if (location.hash.startsWith('#/radar/') || (location.hash.startsWith('#/radar?') && location.hash.includes('open='))) {
      syncRadarHash('#/radar');
    }
    const trig = lastTrigger && lastTrigger.isConnected
      ? lastTrigger
      : (prevId ? host.querySelector(`[data-open="${CSS.escape(prevId)}"]`) : null);
    lastTrigger = null;
    if (trig) trig.focus({ preventScroll: true });
  });

  const onResize = () => paintBoards();
  window.addEventListener('resize', onResize);
  onLeave(() => window.removeEventListener('resize', onResize));

  // 订阅实时事件：定时任务或其它终端改了雷达数据自动刷新（silent 静默刷新不闪 loading，避免丢焦点与滚动）
  live(['radar'], () => {
    detailCache.clear();
    loadBoard(ghBoard);
    loadBoard('x_hot');
    if (activeId) openDetail(activeId, { force: true, silent: true });
  });

  paintBoards();
  await Promise.all([loadBoard(ghBoard), loadBoard('x_hot')]);
  if (!alive()) {
    window.removeEventListener('resize', onResize);
    return;
  }
  if (initialOpen) {
    await openDetail(initialOpen);
  }
}
