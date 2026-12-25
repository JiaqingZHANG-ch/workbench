// AI 前沿雷达页：#/radar 是 7 个领域的总览，?d=<领域> 是单领域页，?day=<日期> 翻以前的，#/radar/<id> 直接打开阅读层
// 只调 /api/radar/domains、/api/radar/days、/api/radar/items/<id>、/api/radar/items/<id>/state（只发 is_read / saved_to_topic / queued_for_deep_dive）
// 安全：所有后端文字经 escHtml 转义后再插；图片只认 /api/radar/media/；
// 深拆解 Markdown 使用纯 DOM 构造的 notemd.js（wiki:false，零 innerHTML）。
import { live, onLeave } from '../app.js';
import { render as renderNoteMd } from '../notemd.js';
import {
  CHEV,
  avatarHtml,
  boardFirstDayState,
  chipsHtml,
  coverHtml,
  coverLayout,
  daysHtml,
  domainPageHtml,
  domainShort,
  domainsOk,
  escHtml,
  fmtPostedAt,
  fmtTotalShort,
  initialHtml,
  itemCopy,
  itemStateUrl,
  itemUrl,
  metricTag,
  navIn,
  orderSections,
  originalText,
  overviewHtml,
  radarHash,
  safeUrl,
  shownItems,
  spotIn,
  updatedLabel,
  withoutImage,
} from '../radar.js';

// 从总览点进单领域页时为真：这时「总览」按钮走后退，好回到原来的滚动位置
let cameFromOverview = false;
let unreadOnly = false; // 换日期时保留

// 手动改回没看的条目：这次浏览里自动标记跳过它们，手动再标看过就清掉
const KEPT_KEY = 'radarKeptUnread';
function keptUnread() {
  try { return new Set(JSON.parse(sessionStorage.getItem(KEPT_KEY)) || []); } catch { return new Set(); }
}
function keepUnread(id, keep) {
  const ids = keptUnread();
  ids[keep ? 'add' : 'delete'](id);
  try { sessionStorage.setItem(KEPT_KEY, JSON.stringify([...ids])); } catch { /* 存不了就只管这一次打开 */ }
}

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

function renderDetailInto(container, item, { id: itemId = '', domain = null, spot = null, loading = false, error = '', stateErr = '', hideNew = false, origOpen = false } = {}) {
  container.replaceChildren();
  if (!item) {
    if (error) {
      const box = document.createElement('div');
      box.className = 'r-err-box';
      box.setAttribute('role', 'alert');
      box.innerHTML = `<p>${escHtml(error)}</p><button type="button" class="r-retry" data-act="retry-detail" data-id="${escHtml(itemId)}">重试</button>`;
      container.append(box);
      return;
    }
    const p = document.createElement('p');
    p.className = 'r-det-loading';
    p.textContent = loading ? '读取详情中…' : '找不到该条目';
    container.append(p);
    return;
  }

  const isGH = item.source === 'github';
  const m = metricTag(item);
  const copy = itemCopy(item);
  const id = escHtml(item.id);
  const safeHref = safeUrl(item.url);
  const total = isGH && item.metric?.total ? fmtTotalShort(item.metric.total) : '';
  const badges = [
    spot ? `<span class="r-rank-pill">${spot.label} #${spot.rank}</span>` : '',
    chipsHtml(item, { hideNew }),
    copy.missingZh ? '<span class="r-miss-zh">中文待补</span>' : '',
    total ? `<span class="r-lang">总星 ${escHtml(total)}</span>` : '',
    item.lang ? `<span class="r-lang"><i class="r-lang-dot" data-lang="${escHtml(item.lang)}"></i>${escHtml(item.lang)}</span>` : '',
    ...(Array.isArray(item.tags) ? item.tags.slice(0, 3) : []).map(t => `<span class="r-tag">${escHtml(t)}</span>`),
  ].join('');

  const subIdent = isGH
    ? item.title
    : [item.author_name, item.handle, item.posted_at ? fmtPostedAt(item.posted_at) : ''].filter(Boolean).join(' · ');

  const cover = coverLayout(item);
  const coverBox = cover.url && !cover.avatar ? `<div class="r-rd-cover">${coverHtml(item, { size: 'rd', lazy: false })}</div>` : '';

  // 不在今天领域里的老条目没有热度和领域，那两格就不画
  const kpis = [[m.label, m.value, true]];
  if (item.score != null) kpis.push(['热度', `${item.score} / 100`]);
  if (domain) kpis.push(['所属领域', domainShort(domain)]);

  const dd = item.deep_dive || null;
  const hasDive = Boolean(item.has_deep_dive && dd);
  const orig = originalText(item);
  // 有讲解时原文排到讲解后面，结论和「从头讲起」挨着
  const origHtml = orig ? `<section class="r-orig${origOpen ? ' is-open' : ''}"><h3>${isGH ? '项目简介' : '原文'}</h3><p id="rOrig">${escHtml(orig)}</p><button type="button" class="r-orig-btn" data-act="orig" aria-controls="rOrig" aria-expanded="${origOpen}" hidden>${origOpen ? '收起' : '展开全文'}</button></section>` : '';

  const article = document.createElement('article');
  article.className = 'r-detail';
  // 一页只有一个实心主色按钮：「收进选题库」
  article.innerHTML = `<header class="r-det-head">
    <div class="r-det-badges">${badges}</div>
    <h2 class="r-det-title" id="rRdTitle">${escHtml(copy.primary)}</h2>
    ${subIdent ? `<div class="r-det-ident-row">${avatarHtml(item, 'r-det-av')}<span class="r-det-ident">${escHtml(subIdent)}</span></div>` : ''}
    ${coverBox}
    <div class="r-kpi-grid">${kpis.map(([k, v, accent]) => `<div class="r-kpi${accent ? ' accent' : ''}"><span>${escHtml(k)}</span><b>${escHtml(v)}</b></div>`).join('')}</div>
    <div class="r-det-actions">
      <button type="button" class="r-toggle r-btn-primary ${item.saved_to_topic ? 'on' : ''}" data-act="save" data-id="${id}" aria-pressed="${Boolean(item.saved_to_topic)}">
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 2.5h9v11.5L8 10.8 3.5 14z"/></svg>
        <span>${item.saved_to_topic ? '已收进选题库' : '收进选题库'}</span>
      </button>
      <button type="button" class="r-toggle ${item.is_read ? 'on-muted' : ''}" data-act="read" data-id="${id}">
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg>
        <span>${item.is_read ? '改回没看' : '标为已读'}</span>
      </button>
      ${safeHref ? `<a class="r-ext-link" href="${escHtml(safeHref)}" target="_blank" rel="noopener">
        <span>${isGH ? 'GitHub 原仓库' : '查看原帖'}</span>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11L11 5M6 5h5v5"/></svg>
      </a>` : ''}
    </div>
    ${stateErr ? `<p class="r-inline-err" role="alert">${escHtml(stateErr)}</p>` : ''}
  </header>
  ${item.pick_reason ? `<p class="r-tldr"><b>入选理由：</b>${escHtml(item.pick_reason)}</p>` : ''}
  ${hasDive && dd.tldr ? `<p class="r-tldr"><b>一句话结论：</b>${escHtml(dd.tldr)}</p>` : ''}
  ${hasDive && !loading && !error ? '' : origHtml}`;
  container.append(article);

  if (loading) {
    const ld = document.createElement('p');
    ld.className = 'r-det-loading';
    ld.textContent = '读取详情中…';
    article.append(ld);
    return;
  }

  if (error) {
    const errBox = document.createElement('div');
    errBox.className = 'r-err-box';
    errBox.setAttribute('role', 'alert');
    errBox.innerHTML = `<p>${escHtml(error)}</p><button type="button" class="r-retry" data-act="retry-detail" data-id="${id}">重试</button>`;
    article.append(errBox);
    return;
  }

  if (!hasDive) {
    const queued = !!item.queued_for_deep_dive;
    const card = document.createElement('section');
    card.className = 'r-nodive-card';
    card.innerHTML = `<span class="r-nodive-pill">还没有深拆解</span>
      <button type="button" class="r-queue-btn ${queued ? 'queued' : ''}" data-act="queue" data-id="${id}" aria-pressed="${queued}">
        ${queued
          ? '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8"/></svg><span>已排队</span>'
          : '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3.5v9M3.5 8h9"/></svg><span>加入深拆解队列</span>'}
      </button>
      <span class="r-nodive-hint">${queued ? '已登记，等下一次定时任务来写' : '排上队后，由下一次定时任务来写'}</span>`;
    article.append(card);
    return;
  }

  // 深拆解：Markdown 正文用纯 DOM 的 notemd.js 渲染（wiki:false，零 innerHTML）
  const body = document.createElement('div');
  body.className = 'r-det-body';
  for (const sec of orderSections(dd.sections)) {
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

  if (dd.terms?.length) {
    const termSec = document.createElement('section');
    termSec.className = 'r-sec r-terms';
    const h3 = document.createElement('h3');
    h3.textContent = '词语解释';
    const dl = document.createElement('dl');
    for (const t of dd.terms) {
      const dt = document.createElement('dt');
      dt.textContent = t.word;
      const ddEl = document.createElement('dd');
      ddEl.textContent = t.plain;
      dl.append(dt, ddEl);
    }
    termSec.append(h3, dl);
    body.append(termSec);
  }

  if (origHtml) body.insertAdjacentHTML('beforeend', origHtml);

  const links = [
    { url: item.url, label: isGH ? 'GitHub 原仓库' : '查看原帖' },
    ...(dd.links || []).filter(lk => lk.url !== item.url),
  ].filter(lk => safeUrl(lk.url));
  if (links.length) {
    const lkSec = document.createElement('section');
    lkSec.className = 'r-sec r-sec-links';
    const h3 = document.createElement('h3');
    h3.textContent = '原文链接';
    lkSec.append(h3);
    const list = document.createElement('div');
    list.className = 'r-links-row';
    for (const lk of links) {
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
}

export async function render(root, alive, q) {
  const hashPath = location.hash.slice(1).split('?')[0];
  let deepLinkPending = q?.get('open') || (hashPath.startsWith('/radar/') ? hashPath.slice('/radar/'.length) : '') || null;
  let view = q?.get('d') || null; // null = 总览，否则是领域 id
  const day = q?.get('day') || null; // null = 最新（默认页），否则翻那一天
  const fromOverview = cameFromOverview;
  cameFromOverview = false;

  let data = null;
  let loadErr = '';
  let days = null; // /api/radar/days：{today, days:[{day,total,unread}]}
  let daysErr = '';
  let autoTried = false; // 这次打开自动标过已读没有：改回没看后不能又标上
  let activeId = null;
  let activeDetail = null;
  let detailLoading = false;
  let detailErr = '';
  let origOpen = false;

  let lastTrigger = null;
  let pendingFocus = null; // 等保存结果时按的是哪条的哪个按钮 {id, act}，翻到别的条就作废
  let pushedModal = false; // 阅读层在历史里占着一层
  let suppressNextPop = false; // 自己发的 history.back() 还没落地
  let pushAfterPop = false; // 没落地时又点开了一条，等落地再加那一层
  const saveErrs = new Map(); // 没存上的条目 id → 报错，翻回去还看得到
  const detailCache = new Map();

  const host = document.createElement('div');
  host.className = 'rx';
  host.innerHTML = `<header class="r-mast">
      <div class="r-mast-l">
        <a class="r-home" id="rHome" href="${escHtml(radarHash({ day }))}" hidden>${CHEV(-1)}<span>总览</span></a>
        <h1>AI 前沿雷达</h1>
        <span class="r-updated" id="rUpdated" role="status"></span>
      </div>
      <div class="r-datebar" id="rDateBar" hidden>
        <nav class="r-days" id="rDays" aria-label="日期"></nav>
        <button type="button" class="r-unread-only" id="rUnread" data-act="unread" aria-pressed="false">只看没看的</button>
      </div>
      <span class="r-sum" id="rSum" hidden></span>
    </header>
    <div id="rView"></div>
    <dialog class="r-reader" id="rReader" aria-label="条目详情">
      <div class="r-rd-stage" id="rRdStage">
        <button type="button" class="r-nav-side r-nav-prev" id="rPrevDesk">
          ${CHEV(-1)}
          <span class="r-nav-lbl">上一条</span>
          <small id="rPrevHint"></small>
        </button>
        <div class="r-rd-sheet" id="rRdSheet">
          <div class="r-rd-topbar">
            <button type="button" class="r-m-back" id="rBack">${CHEV(-1)}<span>返回</span></button>
            <span class="r-rd-pos" id="rRdPos"></span>
            <span class="r-rd-label" id="rRdLabel"></span>
            <button type="button" class="r-close-btn" id="rClose" aria-label="关闭"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg></button>
          </div>
          <div class="r-rd-scroll" id="rRdBody" data-scroll-ok tabindex="-1"></div>
          <div class="r-rd-mfoot">
            <button type="button" class="r-m-nav" id="rPrevMob">${CHEV(-1)}<span>上一条</span></button>
            <span class="r-m-pos" id="rRdPosMob"></span>
            <button type="button" class="r-m-nav" id="rNextMob"><span>下一条</span>${CHEV(1)}</button>
          </div>
        </div>
        <button type="button" class="r-nav-side r-nav-next" id="rNextDesk">
          ${CHEV(1)}
          <span class="r-nav-lbl">下一条</span>
          <small id="rNextHint"></small>
        </button>
      </div>
    </dialog>`;
  root.replaceChildren(host);

  const $ = s => host.querySelector(s);
  const dlg = $('#rReader');

  const itemOf = id => navIn(data, id).current || (activeDetail?.id === id ? activeDetail : null);

  function mergeUpdatedItem(updated) {
    if (!updated || !updated.id) return;
    detailCache.set(updated.id, updated);
    if (activeId === updated.id) activeDetail = updated;
    const item = navIn(data, updated.id).current;
    if (!item) return;
    for (const k of ['is_read', 'saved_to_topic', 'queued_for_deep_dive', 'has_deep_dive']) item[k] = updated[k];
  }

  function paintDays() {
    const nav = $('#rDays');
    const html = daysErr
      ? `<span class="r-days-err" role="alert">日期列表没读到：${escHtml(daysErr)}</span>`
      : days?.days.length ? daysHtml(days, day, view) : '';
    $('#rDateBar').hidden = !html;
    if (nav.dataset.html === html) return;
    const held = nav.contains(document.activeElement) ? document.activeElement.getAttribute('href') : null;
    nav.innerHTML = html;
    nav.dataset.html = html;
    if (held) nav.querySelector(`[href="${CSS.escape(held)}"]`)?.focus({ preventScroll: true });
    const on = nav.querySelector('.on');
    if (on) nav.scrollLeft += on.getBoundingClientRect().right - nav.getBoundingClientRect().right + 3;
  }

  async function loadDays() {
    const res = await fetchRadarJson('/api/radar/days');
    if (!alive()) return;
    if (res.ok && Array.isArray(res.data?.days)) {
      days = res.data;
      daysErr = '';
    } else {
      daysErr = res.error || '接口返回的内容不对';
    }
    paintDays();
  }

  function paintPage() {
    const upd = $('#rUpdated');
    const label = data && !day ? updatedLabel(data) : null; // 以前的日子没有「过期」可说
    const text = loadErr
      ? (data ? '刷新失败，显示的是上次的内容' : '读取失败')
      : data ? [data.date, label?.text].filter(Boolean).join(' · ') : '读取中…';
    upd.className = `r-updated${loadErr ? ' is-err' : day ? ' is-past' : label?.stale ? ' is-stale' : ''}`;
    upd.innerHTML = `<i aria-hidden="true"></i><span>${escHtml(text)}</span>`;

    const box = $('#rView');
    if (!data) {
      box.innerHTML = loadErr
        ? `<div class="r-err-box" role="alert"><p>${escHtml(loadErr)}</p><button type="button" class="r-retry" data-act="retry">重试</button></div>`
        : '<p class="r-loading">读取中…</p>';
      $('#rSum').hidden = true;
      $('#rHome').hidden = !view;
      return;
    }

    const domains = data.domains;
    if (view && !domains.some(d => d.id === view)) {
      view = null;
      try { history.replaceState(history.state, '', radarHash({ day })); } catch { /* ignore */ }
    }
    const active = view ? domains.find(d => d.id === view) : null;
    const counts = domains.map(d => shownItems(d.items, unreadOnly).length);
    $('#rSum').hidden = false;
    const has = unreadOnly ? '没看的' : day ? '内容' : '更新';
    $('#rSum').textContent = `${counts.filter(Boolean).length} / ${domains.length} 领域有${has} · 共 ${counts.reduce((a, b) => a + b, 0)} 条`;
    $('#rHome').hidden = !active;
    const held = box.contains(document.activeElement) && document.activeElement.dataset.open; // 重画后焦点还给原来那张卡
    box.innerHTML = active ? domainPageHtml(domains, active, day, unreadOnly) : overviewHtml(domains, day, unreadOnly);
    host.classList.toggle('unread-only', unreadOnly);
    $('#rUnread').setAttribute('aria-pressed', String(unreadOnly));
    const inView = (active ? [active] : domains).flatMap(d => d.items);
    if (unreadOnly && inView.every(it => it.is_read)) {
      const what = active ? '这个领域' : '这一天';
      const panel = `<div class="r-empty-panel r-allread"><p>${inView.length ? `${what}的都看完了。` : `${what}没有内容。`}</p><button type="button" class="r-retry" data-act="unread">显示全部</button></div>`;
      if (active) box.querySelector('.r-stage').innerHTML = panel;
      else box.innerHTML = panel;
    }
    if (held) {
      const card = box.querySelector(`[data-open="${CSS.escape(held)}"]`);
      // 「只看没看的」下这张刚存成看过、收起来了，焦点交给开关
      (unreadOnly && !card?.checkVisibility() ? $('#rUnread') : card)?.focus({ preventScroll: true });
    }
    fitLeads();
    box.querySelector('.r-tab.on')?.scrollIntoView({ block: 'nearest', inline: 'center' });
  }

  // 头条框的宽高排好版才知道，量完再定横图铺满还是放右边
  function fitLeads() {
    for (const lead of host.querySelectorAll('.r-lead')) {
      const item = navIn(data, lead.dataset.open).current;
      if (!item) continue;
      const { width: w, height: h } = lead.querySelector('.r-media').getBoundingClientRect();
      const cov = lead.querySelector('.r-cov');
      const box = { vw: innerWidth, w, h };
      if (w && coverLayout(item, { box }).fit !== cov.dataset.fit) cov.outerHTML = coverHtml(item, { box });
    }
  }

  // 弹窗打开后才量得到高度：原文没超过 6 行就不出「展开全文」
  function fitOrig() {
    const orig = $('#rOrig');
    if (orig) $('.r-orig-btn').hidden = !origOpen && orig.scrollHeight <= orig.clientHeight + 2;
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
      || pendingFocus?.act;

    const nav = navIn(data, activeId);
    const { current: listed, domain } = nav;
    // 列表里的名次、热度、数字优先；详情只补深拆解正文
    const item = activeDetail ? { ...activeDetail, ...listed, deep_dive: activeDetail.deep_dive } : listed;
    const sections = item?.has_deep_dive ? item.deep_dive?.sections?.length || 0 : 0;

    $('#rRdLabel').textContent = detailLoading
      ? '读取详情中…'
      : item?.has_deep_dive
        ? `深度拆解${sections ? ` · ${sections} 段` : ''}`
        : '条目快览';

    $('#rRdPos').textContent = nav.posText;
    $('#rRdPos').hidden = !nav.posText;
    $('#rRdPosMob').textContent = nav.posText;

    const hint = (it, end) => {
      const to = spotIn(domain, it);
      return to ? `${to.label} #${to.rank}` : nav.posText ? end : '';
    };
    const spot = spotIn(domain, listed);
    for (const [ids, to] of [[['#rPrevDesk', '#rPrevMob'], nav.prev], [['#rNextDesk', '#rNextMob'], nav.next]]) {
      for (const sel of ids) $(sel).disabled = !to;
    }
    $('#rPrevHint').textContent = hint(nav.prev, '已是第 1 条');
    $('#rNextHint').textContent = hint(nav.next, '已是最后一条');

    renderDetailInto(bodyEl, item, {
      id: activeId,
      domain,
      spot,
      loading: detailLoading,
      error: detailErr,
      stateErr: saveErrs.get(activeId) || '',
      hideNew: !spot || boardFirstDayState(spot.items),
      origOpen,
    });
    if (dlg.querySelector('#rRdTitle')) {
      dlg.setAttribute('aria-labelledby', 'rRdTitle');
      dlg.removeAttribute('aria-label');
    } else {
      dlg.removeAttribute('aria-labelledby');
      dlg.setAttribute('aria-label', '条目详情');
    }

    const wasOpen = dlg.open;
    if (!wasOpen) {
      dlg.showModal();
      document.body.classList.add('r-reader-open');
    }
    fitOrig();
    bodyEl.scrollTop = initialFocus ? 0 : prevScroll;

    if (keepAct) {
      const nextBtn = bodyEl.querySelector(`[data-act="${CSS.escape(keepAct)}"]`);
      if (nextBtn) nextBtn.focus({ preventScroll: true });
    } else if (!wasOpen || initialFocus) {
      bodyEl.focus({ preventScroll: true });
    }
  }

  async function load() {
    loadDays();
    const res = await fetchRadarJson(`/api/radar/domains${day ? `?day=${encodeURIComponent(day)}` : ''}`);
    if (!alive()) return;
    if (res.ok && domainsOk(res.data)) {
      data = res.data;
      loadErr = '';
    } else {
      loadErr = res.error || '接口返回的内容不对';
    }
    paintPage();
    if (activeId) paintReader();
  }

  // 阅读层在历史里只占一层：翻条、点别的卡都是换掉这一层，后退一次就关
  function noteHistory(id, fresh) {
    if (suppressNextPop) {
      pushAfterPop ||= fresh;
      return;
    }
    if (!pushedModal && !fresh) return; // 深链直接打开的没有加层
    try {
      history[pushedModal ? 'replaceState' : 'pushState']({ ...(history.state || {}), radarOpen: id, radarModal: true }, '', location.href);
      pushedModal = true;
    } catch { /* ignore */ }
  }

  async function openDetail(id, { force = false, trigger = null, silent = false, skipHistoryPush = false } = {}) {
    if (trigger) lastTrigger = trigger;
    if (activeId !== id) {
      origOpen = false;
      pendingFocus = null;
      autoTried = false;
    }
    activeId = id;
    detailErr = '';
    if (!skipHistoryPush) noteHistory(id, !dlg.open);

    const cached = !force ? detailCache.get(id) : null;
    if (cached) {
      activeDetail = cached;
      detailLoading = false;
      paintReader({ initialFocus: !silent });
      autoRead();
      return;
    }
    if (!silent) {
      activeDetail = null;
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
    autoRead();
  }

  // 打开且正文出来了就算看过
  function autoRead() {
    if (autoTried || activeDetail?.id !== activeId) return;
    autoTried = true;
    if (!itemOf(activeId)?.is_read && !keptUnread().has(activeId)) writeState(activeId, { is_read: true });
  }

  function stepReader(delta) {
    if (!activeId) return;
    const nav = navIn(data, activeId);
    const target = delta < 0 ? nav.prev : nav.next;
    if (target) openDetail(target.id);
  }

  async function writeState(id, patch, btn = null) {
    const mine = btn && { id, act: btn.dataset.act };
    if (mine) {
      pendingFocus = mine;
      btn.disabled = true;
    }
    saveErrs.delete(id);
    const res = await fetchRadarJson(itemStateUrl(id), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    // 换了日期这一页就作废了，但改回没看要照样记住
    if (res.ok && 'is_read' in patch) keepUnread(id, !patch.is_read);
    if (!alive()) return;
    if (res.ok) {
      mergeUpdatedItem(res.data);
      paintPage();
      if ('is_read' in patch) loadDays();
    } else {
      saveErrs.set(id, `没存上：${res.error}`);
    }
    // 回来时可能已经翻到别的条：那就只记下结果，不动眼前这条
    if (activeId === id) paintReader({ focusAct: mine && pendingFocus === mine ? mine.act : null });
    if (mine && pendingFocus === mine) pendingFocus = null;
  }

  const plainClick = e => e.button === 0 && !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey);

  host.addEventListener('click', e => {
    const openBtn = e.target.closest('[data-open]');
    if (openBtn) {
      openDetail(openBtn.dataset.open, { trigger: openBtn });
      return;
    }

    if (e.target.closest('.r-dom-all') && plainClick(e)) {
      // 记下滚到哪了，后退回来时接着看
      try { history.replaceState({ ...(history.state || {}), radarY: Math.round(scrollY) }, ''); } catch { /* ignore */ }
      cameFromOverview = true;
      return;
    }
    if (e.target.closest('#rHome') && fromOverview && plainClick(e)) {
      e.preventDefault();
      history.back();
      return;
    }
    const tab = e.target.closest('.r-tab');
    if (tab && plainClick(e)) {
      // 换页签不进历史，后退一次就回总览
      e.preventDefault();
      view = tab.dataset.dom;
      try { history.replaceState(history.state, '', radarHash({ day, d: view })); } catch { /* ignore */ }
      paintPage();
      paintDays();
      $('.r-tab.on')?.focus({ preventScroll: true });
      return;
    }

    const actBtn = e.target.closest('[data-act]');
    if (actBtn) {
      const act = actBtn.dataset.act;
      if (act === 'retry') { load(); return; }
      if (act === 'retry-detail') { openDetail(actBtn.dataset.id, { force: true }); return; }
      if (act === 'orig') { origOpen = !origOpen; paintReader({ focusAct: 'orig' }); return; }
      if (act === 'unread') {
        unreadOnly = !unreadOnly;
        paintPage();
        $('#rUnread').focus({ preventScroll: true });
        return;
      }

      const id = actBtn.dataset.id;
      const item = itemOf(id);
      if (!item) return;
      if (act === 'save') writeState(id, { saved_to_topic: !item.saved_to_topic }, actBtn);
      else if (act === 'read') writeState(id, { is_read: !item.is_read }, actBtn);
      else if (act === 'queue') writeState(id, { queued_for_deep_dive: !item.queued_for_deep_dive }, actBtn);
    }
  });

  // 图没下载到：封面退到头像或排版封面，小头像退到首字母（error 不冒泡，用捕获）
  host.addEventListener('error', e => {
    const img = e.target;
    if (img.tagName !== 'IMG') return;
    const id = img.closest('[data-open]')?.dataset.open || activeId;
    const item = itemOf(id);
    if (!item) return;
    const cov = img.closest('.r-cov');
    Object.assign(item, withoutImage(item, img.getAttribute('src')));
    if (!cov) img.outerHTML = initialHtml(item, img.dataset.cls);
    else if (cov.dataset.size === 'rd') cov.parentElement.remove();
    else cov.outerHTML = coverHtml(item, { size: cov.dataset.size, lazy: false });
  }, true);

  function closeReader({ fromPop = false, restoreFocus = true, skipHistory = false } = {}) {
    if (!activeId && !dlg.open && !pushedModal) return;
    const prevId = activeId;
    const wasPushed = pushedModal;
    activeId = null;
    activeDetail = null;
    detailLoading = false;
    detailErr = '';
    pendingFocus = null;
    pushedModal = false;
    pushAfterPop = false;
    document.body.classList.remove('r-reader-open');

    if (dlg.open) dlg.close();

    if (!skipHistory) {
      if (wasPushed && !fromPop) {
        suppressNextPop = true;
        history.back();
      } else if (location.hash.startsWith('#/radar/') || (location.hash.startsWith('#/radar?') && location.hash.includes('open='))) {
        try { history.replaceState(history.state, '', radarHash({ day, d: view })); } catch { /* ignore */ }
      }
    }

    if (restoreFocus) {
      const sel = prevId ? `[data-open="${CSS.escape(prevId)}"]` : '';
      const trig = (sel && host.querySelector(sel))
        || (lastTrigger && lastTrigger.isConnected ? lastTrigger : null);
      // 「只看没看的」下刚看完的那张收起来或整片换掉了，焦点交给开关
      const to = unreadOnly && !trig?.checkVisibility() ? $('#rUnread') : trig;
      to?.focus({ preventScroll: true });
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
    // close 事件是晚一步来的：来的时候可能又点开了一条，那就不关
    if (!dlg.open && (activeId || pushedModal)) closeReader();
  });

  // 历史停在阅读层那一层（浏览器前进、刷新）：把那一条重新打开，这样后退一次就关
  function reopenFromHistory() {
    if (!history.state?.radarModal) return false;
    pushedModal = true;
    if (activeId !== history.state.radarOpen) openDetail(history.state.radarOpen, { skipHistoryPush: true });
    return true;
  }

  const onPopState = () => {
    if (suppressNextPop) {
      suppressNextPop = false;
      if (pushAfterPop && activeId) noteHistory(activeId, true);
      pushAfterPop = false;
      return;
    }
    if (reopenFromHistory()) return;
    if (dlg.open || activeId) closeReader({ fromPop: true });
  };
  const onKeyDown = e => {
    if (!dlg.open) return;
    if (e.target && /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); stepReader(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); stepReader(1); }
  };
  const onResize = () => {
    fitLeads();
    fitOrig();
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
  onLeave(() => {
    window.removeEventListener('popstate', onPopState);
    window.removeEventListener('keydown', onKeyDown);
    window.removeEventListener('resize', onResize);
    document.removeEventListener('click', onDocNavClick, true);
    closeReader({ restoreFocus: false, skipHistory: true });
  });

  live(['radar'], () => {
    detailCache.clear();
    load();
    if (activeId) openDetail(activeId, { force: true, silent: true });
  });

  paintPage();
  if (view) scrollTo(0, 0);
  await load();
  if (!alive()) return;
  const { radarY, ...rest } = history.state || {};
  if (radarY != null && !view) {
    scrollTo(0, radarY);
    try { history.replaceState(rest, ''); } catch { /* ignore */ }
  }
  if (deepLinkPending) {
    const openId = deepLinkPending;
    deepLinkPending = null;
    openDetail(openId, { skipHistoryPush: true });
  } else {
    reopenFromHistory();
  }
}
