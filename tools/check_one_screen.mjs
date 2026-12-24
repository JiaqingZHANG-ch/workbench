// 用法：node tools/check_one_screen.mjs [http://127.0.0.1:8791] [--only gym,gym/train] [--extra "#/course?c=X"] [--tr zh|en]
// 规矩（用户 11-28 定、11-29 再强调）：工作台每一页，电脑和手机都要一屏看完，不往下滑；放不下就收成入口点开看，
// 或者在手机上做成左右滑的卡片。这个脚本用本机 Edge（无界面）按十一种尺寸（三种电脑含 1366×768 矮笔记本、四种窄电脑、手机、三种矮手机）打开每一页，量这几件事：
//   1. 整页能不能往下滑（scrollHeight > 窗口高）
//   2. 页面里有没有要上下滚的小框（overflow-y: auto/scroll 且内容比框高）——对话记录这种本来就该滚的，元素上加 data-scroll-ok
//   3. 整页有没有横向溢出（左右滑的卡片条自己 overflow-x 不算）
//   4. 卡片里被 overflow:hidden 裁掉的元素或文字行（多行省略号、读屏专用的 1px 框、aria-hidden 装饰不算；隔着内层裁切 / 滚动框的归内层管）
//   5. 本该显示、里面有看得见的东西的块被挤成 0 高或只剩边框（display:none 收起的、空壳不算）
//   6. 同一个 flex / grid 里的兄弟元素互相压住（比如顶栏导航盖住按钮和标题；子元素溢出框外压到邻居也算；
//      display:contents 的子项摊平算；sticky、aria-hidden 装饰不算）
//   7. 本机可选页自己带的检查（tools/local_extra.mjs，没有就跳过）
// 量的时候模拟「减少动效」（prefers-reduced-motion: reduce），入场动画不算。
// --tr：每页先在顶栏翻译菜单里选「Français + 中文 / English」再量（只点这一个，别的按钮不点）。
// 只发 GET；禁止连接 8790（真库服务），请指向独立测试服（默认 8791）。任何一页不过就以退出码 1 结束。不打开 #/map。
import {
  APP_READY_EXPR,
  buildSettleExpr,
  getAllowedFontOrigins,
  installReadOnlyFetchGuard,
  launchHeadlessBrowser,
  localExtra,
  parseTestUrl,
  probeWorkbench,
  sleep,
} from "./browser_helper.mjs";

const ALLOWED_FONT_ORIGINS = getAllowedFontOrigins();

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const positionalUrl = args.find((a, i) => !a.startsWith("--") && !(args[i - 1]?.startsWith("--")));
const { base, expectedOrigin } = parseTestUrl(positionalUrl ?? "http://127.0.0.1:8791");

const ROUTES = ["", "week", "review", "gym", "gym/train", "learn", "code", "french", "radar", ...(localExtra.ROUTES ?? [])];
// 学习页只在电脑上用、不做手机版（PRODUCT.md 2026-12-12），手机尺寸不量
const DESKTOP_ONLY = /^#\/learn(\?|$)/;
// 前沿雷达页是资讯页，允许整页往下滑（仅免第 1 条整页不滚；第 2–6 条照查，并加首屏领域卡完整性检查）
const ALLOW_PAGE_SCROLL = /^#\/radar(\?|$)/;
const only = opt("--only");
const tr = opt("--tr");
if (args.includes("--tr") && !["zh", "en"].includes(tr)) { console.error("--tr 只能是 zh 或 en"); process.exit(2); }
const routes = [...(only !== null ? only.split(",") : ROUTES).map(r => "#/" + r), ...(opt("--extra") ? [opt("--extra")] : [])];
if (routes.some(r => /^#\/map/.test(r))) { console.error("不检查 #/map"); process.exit(2); }

// 严格探测：不跟随重定向，必须 HTTP 200 且包含工作台特有标记才允许启动浏览器检查
await probeWorkbench(base);

// 量雷达总览时问接口今天有几个领域；顺带多量一个单领域页（第一个有内容的）
const radarDomains = routes.includes("#/radar")
  ? await fetch(new URL("/api/radar/domains", base), { redirect: "manual" }).then(r => (r.ok ? r.json() : null)).then(d => d?.domains ?? null, () => null)
  : null;
if (radarDomains?.length) routes.push(`#/radar?d=${(radarDomains.find(d => d.items.length) ?? radarDomains[0]).id}`);

// 真 iPhone Safari 带工具栏时看得见的只有约 660–750 高：除了 390×844 再量三种矮手机；雷达页额外查 1912×914 与 1920×1080 大屏首屏；量化页额外查 1181×800（刚过窄电脑断点）和 900×768
const SIZES = [
  { name: "电脑", width: 1440, height: 900, mobile: false },
  { name: "大屏", width: 1912, height: 914, mobile: false, radarOnly: true },
  { name: "大屏", width: 1920, height: 1080, mobile: false, radarOnly: true },
  { name: "电脑", width: 1280, height: 800, mobile: false },
  { name: "电脑", width: 1366, height: 768, mobile: false },
  { name: "电脑", width: 1181, height: 800, mobile: false, quantOnly: true },
  { name: "窄电脑", width: 1180, height: 800, mobile: false },
  { name: "窄电脑", width: 1024, height: 768, mobile: false },
  { name: "窄电脑", width: 900, height: 800, mobile: false },
  { name: "窄电脑", width: 900, height: 768, mobile: false, quantOnly: true },
  { name: "窄电脑", width: 860, height: 800, mobile: false },
  { name: "手机", width: 390, height: 844, mobile: true },
  { name: "矮手机", width: 390, height: 750, mobile: true },
  { name: "矮手机", width: 390, height: 700, mobile: true },
  { name: "矮手机", width: 375, height: 667, mobile: true },
];

const SETTLE_MS = Math.max(0, Number(process.env.ONE_SCREEN_SETTLE_MS || 2500));
const RENDER_WAIT_MS = Math.max(500, Number(process.env.ONE_SCREEN_RENDER_WAIT_MS || 5000));

// 总览首屏要整张露出几张领域卡（张数从接口来，不看页面上有几张）；读不到接口就判不过
function radarFirstScreen(hash, { width, height }) {
  if (hash !== "#/radar") return null;
  const total = radarDomains ? radarDomains.length : -1;
  const full = { "1440x900": 3, "1366x768": 3, "390x844": 1, "1912x914": total, "1920x1080": total }[`${width}x${height}`] ?? 0;
  return { total, full: Math.min(full, Math.max(total, 0)) };
}

// 在页面里跑：校验路由、failNote 错误提示、#app 渲染以及一屏边界（空数组 = 一屏）
function buildMeasureExpr(expectedHash, width, radar = null) {
  const allowPageScroll = ALLOW_PAGE_SCROLL.test(expectedHash);
  return `(() => {
    const out = [], se = document.scrollingElement, H = innerHeight, W = ${width}; // 不用 innerWidth：手机页被撑宽时它会跟着变大，量不出横向溢出
    if (!se) return ['缺少文档根元素'];
    const expectedHash = ${JSON.stringify(expectedHash)};
    const allowPageScroll = ${JSON.stringify(allowPageScroll)};
    if (location.hash !== expectedHash) {
      out.push('路由不符：期望 ' + expectedHash + '，实际 ' + (location.hash || '(空)'));
    }
    const app = document.querySelector('#app');
    if (!app || app.children.length === 0) {
      out.push('应用未渲染（#app 为空）');
    } else {
      // web/ui.js:242 failNote 生成 <p class="note">读不到...，稍后会自动再试</p>（含中/法/英 i18n）
      const failRe = /读不到.*稍后会自动再试|Impossible de lire|Can['’]t read.*retrying/i;
      const appChildren = [...app.children];
      if (appChildren.every(c => c.matches('p.note'))) {
        const txt = (appChildren[0].textContent || '').trim();
        out.push('页面仅显示错误提示（#app > p.note）' + (txt ? '：' + txt : ''));
      } else {
        for (const el of app.querySelectorAll('p.note')) {
          const cs = getComputedStyle(el);
          if (cs.display === 'none' || cs.visibility === 'hidden' || el.closest('[hidden], dialog:not([open])')) continue;
          const txt = (el.textContent || '').trim();
          if (failRe.test(txt)) out.push('页面显示错误提示（failNote）：' + txt);
        }
      }
    }
    if (!allowPageScroll && se.scrollHeight > H + 2) out.push('整页要往下滑 ' + (se.scrollHeight - H) + 'px');
    if (se.scrollWidth > W + 2) out.push('整页横向溢出 ' + (se.scrollWidth - W) + 'px');
    const radar = ${JSON.stringify(radar)};
    if (radar) {
      const cards = [...document.querySelectorAll('#app .rx .r-ov .r-dom')];
      if (radar.total < 0) out.push('读不到 /api/radar/domains，不知道该有几张领域卡');
      else if (cards.length !== radar.total) out.push('领域卡期望 ' + radar.total + ' 张，实际 ' + cards.length + ' 张');
      cards.slice(0, radar.full).forEach((card, i) => {
        const r = card.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) out.push('第 ' + (i + 1) + ' 张领域卡尺寸为 0');
        else if (r.top < -1 || r.bottom > H + 1 || r.left < -1 || r.right > W + 1) out.push('第 ' + (i + 1) + ' 张领域卡没整张露在首屏里（底边 ' + Math.round(r.bottom) + '，窗口高 ' + H + '，差 ' + Math.round(r.bottom - H) + 'px）');
      });
    }
    const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + [...el.classList].slice(0, 3).map(c => '.' + c).join('');
    // 故意的：局部滚动（data-scroll-ok）、关着的弹层、hidden、inert、aria-hidden 的装饰
    const exempt = el => el.closest('[data-scroll-ok], dialog:not([open]), [hidden], [inert], [aria-hidden="true"]');
    const all = [...document.querySelectorAll('body *')];
    const css = new Map(all.map(el => [el, getComputedStyle(el)]));
    for (const el of all) {
      const cs = css.get(el);
      if (!/(auto|scroll)/.test(cs.overflowY) || el.scrollHeight <= el.clientHeight + 4) continue;
      const r = el.getBoundingClientRect();
      // 宽为 0 是祖先 display:none 收起了；高为 0 却有内容是被挤扁了，照样判
      if (!r.width || cs.visibility === 'hidden' || exempt(el)) continue;
      out.push((r.height < 1 ? '被挤成 0 高的滚动框 ' : '框里要上下滚 ') + name(el) + ' 多出 ' + (el.scrollHeight - el.clientHeight) + 'px');
    }
    const W_ = el => { const r = el.getBoundingClientRect(); return r.width >= 1 && r.height >= 1; };
    // 读屏专用的 1×1 框才算「小到不用管」；一边 1–3.9px 的是被挤扁了，照样判
    // 计算后的颜色 alpha 为 0：transparent、rgba(0, 0, 0, 0)、rgb(0 0 0 / 0)、color(srgb … / 0)
    const clear = c => c === 'transparent' || /^rgba\\((?:[^,]+,){3}\\s*0(?:\\.0*)?\\)$|\\/\\s*0(?:\\.0*)?\\s*\\)$/.test(c);
    const tiny = r => r.width < 1 || r.height < 1 || (r.width < 4 && r.height < 4);
    // 后代 / 子项层面的豁免：aria-hidden 装饰、hidden、inert、关着的弹层（局部滚动框本身照样量，里面归它自己）
    // 只给读屏的 sr-only 块（1px + clip-path:inset(50%) / clip:rect(0…)）也看不见，如电脑档 .top:not(.sub)
    const srOnly = el => { for (let a = el; a; a = a.parentElement) { const c = css.get(a); if (c && (c.clipPath.includes('inset(50%)') || /^rect.0(px)?,? 0/.test(c.clip))) return true; } return false; };
    const deco = el => el.closest('dialog:not([open]), [hidden], [inert], [aria-hidden="true"]') || srOnly(el);
    // d 和外框 el 之间隔着自己会裁、会滚的框（含 data-scroll-ok）：d 归那个内层管
    const innerBoundary = (d, el) => {
      for (let a = d.parentElement; a && a !== el; a = a.parentElement) {
        if (a.hasAttribute('data-scroll-ok') || /(hidden|clip|auto|scroll)/.test(css.get(a)?.overflowY || '')) return true;
      }
      return false;
    };
    // 子树里有没有看得见的东西：非空文字，或 img/svg/canvas/video/input 这类本身就有画面的元素
    const MEDIA = /^(IMG|SVG|CANVAS|VIDEO|INPUT|TEXTAREA|SELECT|PROGRESS|METER|IFRAME)$/i;
    const hasContent = el => {
      const tw = document.createTreeWalker(el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
        acceptNode: n => {
          if (n.nodeType === 3) return n.data.trim() ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
          const c = css.get(n);
          if (!c || c.display === 'none' || /(absolute|fixed)/.test(c.position) || deco(n)) return NodeFilter.FILTER_REJECT; // 绝对定位的不靠外框撑高
          return c.visibility !== 'hidden' && MEDIA.test(n.tagName) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
        },
      });
      for (let n; (n = tw.nextNode());) if (n.nodeType !== 3 || css.get(n.parentElement)?.visibility !== 'hidden') return true;
      return false;
    };
    // display:contents 的盒子不占地方，它的子项算在外层 flex / grid 里
    const flowKids = el => [...el.children].flatMap(k => css.get(k)?.display === 'contents' ? flowKids(k) : [k]);
    // 卡片里被 overflow:hidden/clip 裁掉的：后代元素的下边超出了框的可见区
    const clipped = [];
    for (const el of all) {
      const cs = css.get(el);
      if (!/(hidden|clip)/.test(cs.overflowY) || el.scrollHeight <= el.clientHeight) continue; // 超出多少由下面逐个元素按宽限判
      const r = el.getBoundingClientRect();
      if (cs.webkitLineClamp && cs.webkitLineClamp !== 'none') {
        // 多行省略号藏掉后面的行是故意的；但框被挤得比 N 行还矮，就有该露的行没露、也没有省略号
        if (tiny(r) || cs.visibility === 'hidden' || exempt(el) || deco(el)) continue;
        const rg = document.createRange(); rg.selectNodeContents(el);
        const lines = [];
        for (const q of [...rg.getClientRects()].sort((a, b) => a.top - b.top)) if (q.width && q.height && !lines.some(b => Math.abs(b.top - q.top) < q.height / 2)) lines.push(q);
        const want = Math.min(parseInt(cs.webkitLineClamp, 10) || 1, lines.length);
        const shown = lines.filter(q => q.bottom <= r.top + el.clientTop + el.clientHeight + 4).length;
        if (shown < want) out.push('多行省略号被挤矮 ' + name(el) + '：该露 ' + want + ' 行，只露 ' + shown + ' 行');
        continue;
      }
      // 读屏专用的 1px 框、看不见的框不算
      if (tiny(r) || cs.visibility === 'hidden' || exempt(el) || deco(el)) continue;
      const bottom = r.top + el.clientTop + el.clientHeight;
      const lost = [];
      for (const d of el.querySelectorAll('*')) {
        const dc = css.get(d);
        if (!dc || d.ownerSVGElement || dc.position === 'fixed' || dc.visibility === 'hidden' || !W_(d) || deco(d) || innerBoundary(d, el)) continue; // 图里的线条算在 svg 本身
        // 字形比行高多出几像素不算，所以给 4px 宽限；画了看得见的下边框的块（卡片、面板）边线裁掉 1px 就看得见，只给 0.5px。透明占位边框（alpha 0）不算
        const edge = parseFloat(dc.borderBottomWidth) > 0 && dc.borderBottomStyle !== 'none' && !clear(dc.borderBottomColor);
        const tol = edge ? 0.5 : 4;
        if (d.getBoundingClientRect().bottom <= bottom + tol || lost.some(x => x.contains(d))) continue;
        lost.push(d);
      }
      // 只有文字的框：按行量，被裁的行算丢（字形比行高多出的几像素不算）；里层自己裁的（多行省略号等）归里层管
      const tw = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      for (let t; (t = tw.nextNode());) {
        const p = t.parentElement;
        if (!t.data.trim() || p.closest('svg') || css.get(p)?.visibility === 'hidden' || deco(p) || lost.some(x => x.contains?.(p))) continue;
        if (p !== el && (innerBoundary(p, el) || p.hasAttribute('data-scroll-ok') || /(hidden|clip|auto|scroll)/.test(css.get(p).overflowY))) continue;
        const rg = document.createRange(); rg.selectNodeContents(t);
        if ([...rg.getClientRects()].some(q => q.bottom > bottom + Math.max(4, q.height / 3))) {
          const lb = { txt: name(p) + ' 里的文字', bottom: Math.max(...[...rg.getClientRects()].map(q => q.bottom)) };
          if (!lost.some(x => x.txt === lb.txt)) lost.push(lb);
        }
      }
      if (!lost.length) continue; // 只有字形比行高多出几像素，没有整块元素被裁
      if (clipped.some(x => x.contains(el))) continue; // 外层卡片已经报过
      clipped.push(el);
      const bot = d => d.txt ? d.bottom : d.getBoundingClientRect().bottom;
      const worst = Math.round(Math.max(...lost.map(bot)) - bottom);
      out.push('卡片里被裁掉 ' + name(el) + ' 超出可见区 ' + worst + 'px：' + lost.slice(0, 5).map(d => d.txt || name(d)).join('、') + (lost.length > 5 ? ' 等 ' + lost.length + ' 个' : ''));
    }
    // 本该显示的块被挤成 0 高：没被 display:none 收起、里面有东西，内容区却没有高度（滚动框上面已经量过）
    const squashed = [];
    for (const el of app ? app.querySelectorAll('*') : []) {
      const cs = css.get(el);
      if (/^(none|contents|inline)$/.test(cs.display) || /(absolute|fixed)/.test(cs.position) || /(auto|scroll)/.test(cs.overflowY)) continue;
      if (cs.visibility === 'hidden' || exempt(el) || deco(el) || squashed.some(x => x.contains(el))) continue;
      const r = el.getBoundingClientRect();
      const inner = el.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
      // svg 里的元素 clientHeight 恒为 0，按外框量；别的元素带边框、内高为 0 照样算被挤扁
      if (r.width < 1 || inner >= 1 || el.clientHeight === 0 && r.height >= 1 && el instanceof SVGElement) continue;
      if (!hasContent(el)) continue; // 空的进度条、分隔线、空壳套空壳本来就没高度
      const kids = [...el.children].filter(k => { const kc = css.get(k); return kc.display !== 'none' && !/(absolute|fixed)/.test(kc.position) && !deco(k); });
      squashed.push(el);
      out.push('被挤成 0 高 ' + name(el) + '（里面 ' + (kids.length || '一段文字') + (kids.length ? ' 个元素' : '') + '看不见）');
    }
    // 互相压住：同一个 flex / grid 里排在流里的兄弟元素重叠（比如顶栏导航盖住按钮、标题）；
    // 不裁内容的框，子元素溢出框外（被挤矮的 flex:1 + 居中）也算它占的地方
    const reach = k => {
      const r = k.getBoundingClientRect(), box = { left: r.left, right: r.right, top: r.top, bottom: r.bottom };
      if (/(hidden|clip|auto|scroll)/.test(css.get(k).overflowY)) return box;
      for (const c of flowKids(k)) {
        const cc = css.get(c);
        if (!cc || cc.display === 'none' || cc.visibility === 'hidden' || /(absolute|fixed|sticky)/.test(cc.position) || !W_(c) || deco(c)) continue;
        const q = c.getBoundingClientRect();
        box.top = Math.min(box.top, q.top); box.bottom = Math.max(box.bottom, q.bottom);
      }
      return box;
    };
    for (const el of all) {
      const cs = css.get(el);
      if (!/(flex|grid)/.test(cs.display) || cs.visibility === 'hidden' || exempt(el)) continue;
      // sticky 贴边时本来就会盖在别的上面；display:contents 的子项摊平算进来（#tools > #rail）
      const kids = flowKids(el).filter(k => { const kc = css.get(k); return kc && kc.display !== 'none' && kc.visibility !== 'hidden' && !/(absolute|fixed|sticky)/.test(kc.position) && W_(k) && !deco(k); });
      for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) {
        const a = reach(kids[i]), b = reach(kids[j]);
        const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left), oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (ox <= 2 || oy <= 2) continue;
        const ca = css.get(kids[i]), cb = css.get(kids[j]);
        // grid 里放进同一格是故意叠的
        if (/grid/.test(cs.display) && ca.gridRowStart === cb.gridRowStart && ca.gridColumnStart === cb.gridColumnStart && ca.gridRowStart !== 'auto') continue;
        out.push('互相压住 ' + name(kids[i]) + ' 和 ' + name(kids[j]) + ' 重叠 ' + Math.round(ox) + '×' + Math.round(oy) + 'px');
      }
    }
    // 健身页人体图：显示着就得看得清，下限和 gym.css 是同一个数（读不到按 64）
    for (const s of document.querySelectorAll('#app .gy-figs>svg')) {
      const h = s.getBoundingClientRect().height, min = parseFloat(css.get(s).getPropertyValue('--gy-fig-min')) || 64;
      if (s.getClientRects().length && h < min) out.push('人体图只有 ' + Math.round(h) + 'px 高，看不清（至少 ' + min + 'px，放不下就整块收掉）');
    }
    // 健身页三张小卡（手机）：看得见的内容不许超出卡底；柱子要么看得清要么整块不画
    for (const card of W <= 820 ? document.querySelectorAll('#app .gy-two>.gy-card') : []) {
      const end = card.getBoundingClientRect().bottom;
      const over = Math.max(0, ...[...card.querySelectorAll('*')].filter(e => e.getClientRects().length && !deco(e)).map(e => e.getBoundingClientRect().bottom - end));
      if (over > 0.5) out.push('小卡内容掉出卡底 ' + name(card) + ' ' + Math.round(over) + 'px');
      const pods = card.querySelector('.gy-pods'), min = parseFloat(css.get(card).getPropertyValue('--gy-pods-min')) || 16;
      if (pods?.getClientRects().length && pods.getBoundingClientRect().height < min) out.push('柱子只有 ' + Math.round(pods.getBoundingClientRect().height) + 'px 高 ' + name(card) + '（至少 ' + min + 'px，放不下就整块收掉）');
    }
    ${localExtra.CARD_CHECK ?? ""}
    return out;
  })()`;
}

const globalBlocked = [];
let failed = 0;

// 一个浏览器依次量这几种尺寸
async function measureSizes(sizes) {
  const records = [];
  const { cdp, close } = await launchHeadlessBrowser("one-screen-");
  try {
    let routeState = null;
    const reqMeta = new Map();

    await installReadOnlyFetchGuard(cdp, {
      expectedOrigin,
      allowedFontOrigins: ALLOWED_FONT_ORIGINS,
      onBlocked: msg => (routeState ? routeState.blocked : globalBlocked).push(msg),
      silentBlockPaths: ["/api/i18n/missing"], // 页面定时上报缺词：照样拦下，不算页面不过
    });

    cdp.on("Network.requestWillBeSent", p => {
      if (p.requestId && p.request?.url) {
        reqMeta.set(p.requestId, { url: p.request.url, type: p.type || "" });
      }
    });

    cdp.on("Network.responseReceived", p => {
      if (!routeState) return;
      const url = p.response?.url || "";
      const status = p.response?.status;
      let parsedResp = null;
      try { parsedResp = new URL(url); } catch {}
      if (parsedResp && parsedResp.port === "8790") return;
      const orig = parsedResp ? parsedResp.origin.toLowerCase() : "";
      if (ALLOWED_FONT_ORIGINS.has(orig)) return;
      if (p.type === "Document" && orig === expectedOrigin) {
        routeState.docStatus = status;
      } else if (p.type === "Script" && orig === expectedOrigin && (status < 200 || status >= 300)) {
        routeState.loadErrors.push(`脚本加载失败 HTTP ${status}：${url}`);
      }
    });

    cdp.on("Network.loadingFailed", p => {
      if (!routeState) return;
      const meta = reqMeta.get(p.requestId) || { url: "", type: p.type || "" };
      let parsedMeta = null;
      try { parsedMeta = new URL(meta.url); } catch {}
      if (parsedMeta && parsedMeta.port === "8790") return;
      const orig = parsedMeta ? parsedMeta.origin.toLowerCase() : "";
      if (ALLOWED_FONT_ORIGINS.has(orig)) return; // 字体外链断网/加载失败不记 ✗
      if (p.canceled) return;
      if ((p.type === "Document" || meta.type === "Document") && orig === expectedOrigin) {
        routeState.docError = p.errorText || "主文档加载失败";
      } else if ((p.type === "Script" || meta.type === "Script") && orig === expectedOrigin) {
        routeState.loadErrors.push(`脚本加载失败（${p.errorText || "unknown"}）：${meta.url}`);
      }
    });

    cdp.on("Runtime.exceptionThrown", p => {
      if (!routeState) return;
      const ex = p.exceptionDetails || {};
      const msg = ex.exception?.description || ex.text || "页面脚本异常";
      routeState.pageErrors.push(`pageerror：${String(msg).split("\n")[0]}`);
    });

    for (const s of sizes) {
      const activeRoutes = routes.filter(r => (!s.radarOnly || ALLOW_PAGE_SCROLL.test(r)) && (!s.quantOnly || /^#\/quant\b/.test(r)));
      if (!activeRoutes.length) continue;
      await cdp.send("Emulation.setDeviceMetricsOverride", { width: s.width, height: s.height, deviceScaleFactor: 1, mobile: s.mobile });
      await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: s.mobile });
      for (const r of activeRoutes) {
        if (s.mobile && DESKTOP_ONLY.test(r)) { records.push({ s, r, skipped: true }); continue; }
        routeState = null;
        reqMeta.clear();
        await cdp.send("Page.navigate", { url: "about:blank" });
        await sleep(50);

        const state = { blocked: [], docStatus: null, docError: null, loadErrors: [], pageErrors: [] };
        routeState = state;
        const navUrl = new URL(r, `${base}/`);
        const targetUrl = navUrl.href;
        const expectedHash = navUrl.hash;
        try {
          const nav = await cdp.send("Page.navigate", { url: targetUrl });
          if (nav?.errorText) state.docError = nav.errorText;
        } catch (e) {
          state.docError = e.message || String(e);
        }

        // 等主文档与 #app 渲染出来（不被慢字体阻塞）
        let rendered = false;
        const deadline = Date.now() + RENDER_WAIT_MS;
        while (Date.now() < deadline) {
          if (state.docError) break;
          if (state.docStatus !== null && (state.docStatus < 200 || state.docStatus >= 300)) break;
          try {
            const { result } = await cdp.send("Runtime.evaluate", { expression: APP_READY_EXPR, returnByValue: true });
            if (result?.value === true) { rendered = true; break; }
          } catch {}
          await sleep(150);
        }
        if (rendered && tr) {
          const { result } = await cdp.send("Runtime.evaluate", { returnByValue: true, expression: `(() => { document.querySelector('.tr-menu button[lang="${tr}"]')?.click(); return document.documentElement.dataset.tr === "${tr}"; })()` });
          if (result?.value !== true) state.pageErrors.push(`译文没打开：--tr ${tr}`);
        }
        let settled = true;
        if (rendered && SETTLE_MS > 0) {
          try {
            const { result } = await cdp.send("Runtime.evaluate", {
              expression: buildSettleExpr(SETTLE_MS),
              awaitPromise: true,
              returnByValue: true,
            });
            settled = result?.value === true;
          } catch {
            settled = false;
          }
        }

        // 无头浏览器偶尔不出帧，页面里的 ResizeObserver 还没跑就量会误红：截一张小图逼它画，再等它稳下来
        if (rendered) {
          await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 1 }).catch(() => {});
          await cdp.send("Runtime.evaluate", { expression: buildSettleExpr(600, 60), awaitPromise: true }).catch(() => {});
        }

        let measured = null;
        let measureErr = null;
        if (!state.docError && state.docStatus !== null && state.docStatus >= 200 && state.docStatus < 300 && rendered) {
          try {
            const { result, exceptionDetails } = await cdp.send("Runtime.evaluate", { expression: buildMeasureExpr(expectedHash, s.width, radarFirstScreen(expectedHash, s)), returnByValue: true });
            measured = Array.isArray(result?.value) ? result.value : ["量不出来" + (exceptionDetails ? "：" + (exceptionDetails.exception?.description || exceptionDetails.text || "").split("\n")[0] : "")];
          } catch (e) {
            measureErr = `测量脚本执行失败：${e.message || e}`;
          }
        }
        // 给测量期间刚触发的异步外源请求留一个事件回合，确保记入当前路由的 state
        await sleep(80);
        records.push({ s, r, state, rendered, settled, measured, measureErr });
      }
    }

    // 所有路由测量结束后先切空白页并短暂等待，再统一汇总错误并判定
    routeState = null;
    await cdp.send("Page.navigate", { url: "about:blank" }).catch(() => {});
    await sleep(50);
  } finally {
    await close();
  }
  return records;
}

// 页面多时开两个浏览器，各量一半尺寸（一项不少，时间约减半）；只查几页时一个就够
const lanes = routes.length > 3 ? 2 : 1;
const settledLanes = await Promise.allSettled(Array.from({ length: lanes }, (_, i) => measureSizes(SIZES.filter((_, k) => k % lanes === i))));
const crashed = settledLanes.find(l => l.status === "rejected");
if (crashed) throw crashed.reason;
const records = settledLanes.flatMap(l => l.value).sort((a, b) => SIZES.indexOf(a.s) - SIZES.indexOf(b.s));

for (const { s, r, skipped, state, rendered, settled, measured, measureErr } of records) {
  if (skipped) { console.log(`- ${s.name} ${s.width}×${s.height}  ${r}  电脑专用页，手机不量`); continue; }
  const bad = [];
  for (const msg of new Set(state.blocked)) bad.push(msg);
  if (state.docError) bad.push(`导航失败：${state.docError}`);
  if (state.docStatus === null) {
    if (!state.docError && state.blocked.length === 0) bad.push("主文档无 HTTP 响应");
  } else if (state.docStatus < 200 || state.docStatus >= 300) {
    bad.push(`主文档响应状态异常：HTTP ${state.docStatus}`);
  }
  for (const msg of new Set(state.loadErrors)) bad.push(msg);
  for (const msg of new Set(state.pageErrors)) bad.push(msg);
  if (!state.docError && state.docStatus !== null && state.docStatus >= 200 && state.docStatus < 300) {
    if (!rendered) {
      bad.push(`等待应用渲染超时（#${"app"} 无子元素）`);
    } else if (measureErr) {
      bad.push(measureErr);
    } else if (measured) {
      for (const item of measured) bad.push(item);
    }
  }
  if (bad.length) failed++;
  const unstableTag = rendered && !settled ? "（未稳定）" : "";
  console.log(`${bad.length ? "✗" : "✓"} ${s.name} ${s.width}×${s.height}  ${r}${unstableTag}${bad.length ? "\n    " + bad.join("\n    ") : ""}`);
}
for (const msg of new Set(globalBlocked)) {
  failed++;
  console.log(`✗ 页面外请求\n    ${msg}`);
}
console.log(failed ? `\n${failed} 处不是一屏` : "\n全部一屏");
process.exit(failed ? 1 : 0);
