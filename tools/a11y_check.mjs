// 用法：node tools/a11y_check.mjs [http://127.0.0.1:8791] [--only gym,learn]
// 用本机 Edge（无界面）按电脑 1440×900、大屏 1912×914、手机 390×844 打开每一页，注入 axe-core 查无障碍（WCAG 2.1 A/AA）。
// 前沿页（#/radar 总览）每种尺寸再点开第一条，单独查一次阅读层，另查一个领域页（接口里第一个有内容的）。不打开 #/map。
// 非 GET 请求一律拦掉，点开阅读层也不会改库；8790（真库）不许连，直接给地址、重定向过去、页面里去请求都算。
// 退出码：0 全查到了且没有违规；1 全查到了、有违规；2 没法查（参数不对、指向 8790、缺 axe-core 或浏览器）；
//         3 有「没查到」的（连不上、没画出来、只有错误提示、可选页没配置、地址不对、阅读层没打开、领域接口拿不到），不管别的页有没有违规。
// axe-core 的位置见 tool_home.mjs，也可用 AXE_JS 指定。
import fs from "node:fs";
import { axePath, toolHome } from "./tool_home.mjs";
import { WORKBENCH_MARKERS, installReadOnlyFetchGuard, launchHeadlessBrowser, localExtra, parseTestUrl, sleep } from "./browser_helper.mjs";

process.on("uncaughtException", e => { console.error(e); process.exit(2); }); // 浏览器起不来之类：别落到 1（有违规）
const args = process.argv.slice(2);
const only = args.includes("--only") ? args[args.indexOf("--only") + 1] : null;
const rest = args.filter((a, i) => a !== "--only" && args[i - 1] !== "--only");
if (rest.length > 1 || rest.some(a => a.startsWith("--")) || only === undefined || only?.startsWith("--")) {
  console.error("用法：node tools/a11y_check.mjs [http://127.0.0.1:8791] [--only gym,learn]"); process.exit(2);
}
const { base, expectedOrigin } = parseTestUrl(rest[0]);
const ROUTES = ["", "week", "review", "gym", "gym/train", "learn", "code", "french", ...(localExtra.ROUTES ?? []), "radar"];
const routes = (only === null ? ROUTES : only.split(",")).map(r => "#/" + r);
const DOMAIN = "#/radar?d=（第一个有内容的）"; // 先占一行，敲过门再换成真的 id；换不成就报没查到
if (routes.includes("#/radar")) routes.push(DOMAIN);
if (routes.some(r => /^#\/map/.test(r))) { console.error("不检查 #/map"); process.exit(2); }
const AXE = axePath();
if (!fs.existsSync(AXE)) { console.error(`找不到 axe-core：${AXE}\n装法：npm install --prefix "${toolHome()}" axe-core`); process.exit(2); }
const SIZES = [
  { name: "电脑", width: 1440, height: 900, mobile: false },
  { name: "大屏", width: 1912, height: 914, mobile: false },
  { name: "手机", width: 390, height: 844, mobile: true },
];

const run = root => `axe.run(${root}, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }).then(r =>
  r.violations.map(v => ({ id: v.id, impact: v.impact, at: v.nodes.map(x => x.target.join(' ')) })))`;
// 看过、判为误报的：这几个是整块可点的数据卡（圈、图、数字），里面的字是数据不是按钮名，aria-label 说点了去哪（WCAG 2.5.3 管的是「看得见的标签」）
const KNOWN = { "label-content-name-mismatch": [".ai-net", ".hg-water", ".gy-chart"] };
const known = (id, t) => (KNOWN[id] || []).some(c => t.split(/[ >]/).pop().includes(c));

let failed = 0, missed = 0;
// miss 有字 = 没查到，不打 ✓；这时查出的违规照样列出来
function report(s, what, bad, miss) {
  if (miss) missed++; else if (bad.length) failed++;
  console.log(`${miss ? "?" : bad.length ? "✗" : "✓"} ${s.name} ${s.width}×${s.height}  ${what}${miss ? `  没查到：${miss}` : ""}`);
  for (const v of bad) console.log(`    ${v.id}（${v.impact || "?"}）×${v.at.length}  ${v.at.slice(0, 3).join(" | ")}`);
}
const READER = " 阅读层", hasReader = r => r === "#/radar";
const missAll = why => { for (const s of SIZES) for (const r of routes) { report(s, r, [], why); if (hasReader(r)) report(s, r + READER, [], why); } };
function finish() {
  console.log(failed || missed ? `\n${failed} 页有无障碍问题，${missed} 页没查到` : "\n全部通过");
  process.exit(missed ? 3 : failed ? 1 : 0);
}
function refuse8790(why) { console.error(`${why}：禁止连接 8790（真库服务），已停下`); process.exit(2); }

// 先敲一次门：不是能用的测试服就不开浏览器，全部记成没查到
async function whyDown() {
  try {
    const r = await fetch(`${base}/`, { redirect: "manual", signal: AbortSignal.timeout(5000) });
    const to = r.headers.get("location");
    if (to && new URL(to, `${base}/`).port === "8790") refuse8790(`${base}/ 重定向到 ${to}`);
    if (r.status !== 200) return `HTTP ${r.status}${to ? ` 转去 ${to}` : ""}`;
    const html = await r.text();
    return WORKBENCH_MARKERS.every(m => html.includes(m)) ? "" : "打开的不是工作台页面";
  } catch (e) { return `连不上 ${base}/（${e.message}）`; }
}
const down = await whyDown();
if (down) { missAll(down); finish(); }
let noDomain = "";
if (routes.includes(DOMAIN)) {
  try {
    const r = await fetch(new URL("/api/radar/domains", base), { redirect: "manual", signal: AbortSignal.timeout(5000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const d = (await r.json()).domains.find(d => d.items.length);
    if (d) routes[routes.indexOf(DOMAIN)] = `#/radar?d=${d.id}`; else noDomain = "没有一个领域有内容";
  } catch (e) { noDomain = `领域接口拿不到（${e.message}）`; }
}
// 前沿页画好的标记：总览和领域页各认各的，领域写错会退回总览，不能互相顶替
const radarMark = r => !/^#\/radar\b/.test(r) ? null : /[?&]d=/.test(r) ? [".r-stage", "领域页"] : [".r-ov", "总览"];

// 在页面里跑：说得出「为什么不能算查过」就返回原因，画好了返回空串
const pageState = r => `(() => {
  const app = document.querySelector('#app'), want = ${JSON.stringify(r)}, mark = ${JSON.stringify(radarMark(r))};
  const seen = el => !!el && el.checkVisibility({ visibilityProperty: true });
  const text = el => (el.querySelector('.zh') || el).textContent.trim().slice(0, 60);
  if (location.origin.toLowerCase() !== ${JSON.stringify(expectedOrigin)} || location.hash !== want) return '地址不对，实际是 ' + location.href;
  if (!app || !app.children.length || !seen(app)) return '页面没渲染';
  if (want !== '#/' && document.body.dataset.m === 'today') return '没有这一页，显示的是主页';
  const box = [...app.querySelectorAll('${[".r-err-box", localExtra.EMPTY_BOX].filter(Boolean)}')].find(seen);
  if (box) return '页面写着「' + text(box) + '」';
  // 错误提示带三种语言的译文，藏着的中文也在里面：按中文认，看得见看不见以整块译文为准
  const own = el => [...el.childNodes].some(n => n.nodeType === 3 && /^\\s*读不到|还没读到过|稍后会自动再试|连不上工作台|第一次读取(中|还没完成)/.test(n.data));
  const err = [...app.querySelectorAll('*')].filter(own).map(el => el.closest('.i18n') || el).find(el => seen(el) || el.matches('${localExtra.FOLDED_NOTE ?? ":not(*)"}')); // 放不下收起来的提示也算（可选页自己说是哪些）
  if (err) return '页面写着「' + text(err) + '」';
  if ([...app.children].every(c => c.matches('p.note'))) return '页面只有一句提示「' + text(app) + '」';
  if (mark && !app.querySelector(mark[0] + '[data-state="ready"]')) return mark[1] + '没画出来';
  return document.body.classList.contains('settled') ? '' : '10 秒了还没画完';
})()`;
const readerState = `(() => {
  const d = document.querySelector('#rReader');
  if (!d?.open || !d.checkVisibility()) return '阅读层没打开';
  if (/读取详情中/.test(d.querySelector('#rRdLabel')?.textContent)) return '详情没读完';
  const err = d.querySelector('.r-err-box, .r-det-loading');
  if (err) return '阅读层写着「' + err.textContent.trim().slice(0, 60) + '」';
  return d.querySelector('#rRdBody')?.textContent.trim() ? '' : '阅读层是空的';
})()`;

const { cdp, close } = await launchHeadlessBrowser("a11y-");
let hit8790 = "";
try {
  // 外站的 GET（字体、封面图）照旧放行，只拦写请求和 8790
  await installReadOnlyFetchGuard(cdp, { expectedOrigin, allowedFontOrigins: { has: () => true }, onBlocked: (m, banned) => { if (banned) hit8790 ||= m; } });
  await cdp.send("Emulation.setEmulatedMedia", { features: [] }); // 助手默认关动效；这里按平常的样子查
  const js = async expression => {
    const { result, exceptionDetails: e } = await cdp.send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (e) throw new Error(e.exception?.description?.split("\n")[0] || e.text);
    return result.value;
  };
  const until = async (expr, ms) => { // 等到原因变空；到点还没空就返回最后那个原因
    const end = Date.now() + ms;
    for (;;) { const why = await js(expr); if (!why || Date.now() > end || hit8790) return why; await sleep(200); }
  };
  const src = fs.readFileSync(AXE, "utf8");
  const check = async (s, what, root, state, ms) => {
    let bad = [], miss;
    try {
      miss = await until(state, ms);
      if (miss && root !== "document") return report(s, what, bad, miss); // 阅读层没打开：别把底下那页的违规算到它头上
      await js(`${src};0`);
      bad = (await js(run(root))).map(v => ({ ...v, at: v.at.filter(t => !known(v.id, t)) })).filter(v => v.at.length);
      miss ||= await js(state); // 查的中途跳走、重画成错误提示也不算
    } catch (e) { miss ||= `axe 没跑起来（${e.message}）`; }
    if (!hit8790) report(s, what, bad, miss);
  };
  sizes: for (const s of SIZES) {
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: s.width, height: s.height, deviceScaleFactor: 1, mobile: s.mobile });
    await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: s.mobile });
    // 开了手机模拟后无界面 Edge 会把页面当成 hidden，过渡动画停住（导航的深色胶囊停在上一项上，被误报对比度）
    await cdp.send("Emulation.setFocusEmulationEnabled", { enabled: true });
    await cdp.send("Page.bringToFront");
    for (const r of routes) {
      if (r === DOMAIN) { report(s, r, [], noDomain); continue; }
      await cdp.send("Page.navigate", { url: "about:blank" }); // 只换 # 不会重新加载，先清空才不会查到上一页
      await sleep(50);
      await cdp.send("Page.navigate", { url: `${base}/${r}` });
      await sleep(3000); // 等数据回来、入场动画放完（动画中途的半透明会被当成对比度不够）
      await check(s, r, "document", pageState(r), 7000);
      if (hasReader(r) && !hit8790) {
        await js("document.querySelector('#app [data-open]')?.click()").catch(() => {});
        await sleep(1000); // 等阅读层的入场动画
        await check(s, r + READER, "document.querySelector('#rReader')", readerState, 7000);
      }
      if (hit8790) break sizes;
    }
  }
} finally {
  await close();
}
if (hit8790) refuse8790(hit8790);
finish();
