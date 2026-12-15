// 用法：node tools/check_one_screen.mjs [http://127.0.0.1:8791] [--only gym,gym/train] [--extra "#/course?c=X"]
// 规矩（用户 11-28 定、11-29 再强调）：工作台每一页，电脑和手机都要一屏看完，不往下滑；放不下就收成入口点开看，
// 或者在手机上做成左右滑的卡片。这个脚本用本机 Edge（无界面）按七种尺寸（电脑、窄电脑、手机、三种矮手机）打开每一页，量三件事：
//   1. 整页能不能往下滑（scrollHeight > 窗口高）
//   2. 页面里有没有要上下滚的小框（overflow-y: auto/scroll 且内容比框高）——对话记录这种本来就该滚的，元素上加 data-scroll-ok
//   3. 整页有没有横向溢出（左右滑的卡片条自己 overflow-x 不算）
// 只发 GET，不点任何按钮；禁止连接 8790（真库服务），请指向独立测试服（默认 8791）。任何一页不过就以退出码 1 结束。不打开 #/map。
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// web/index.html 引用了 Google Fonts；一屏检查量的是高度，拦掉字体会换成后备字体、改变行高和换行
const DEFAULT_ALLOWED_FONT_ORIGINS = ["https://fonts.googleapis.com", "https://fonts.gstatic.com"];
function parseTestFontOrigins(raw) {
  const items = raw.split(",").map(s => s.trim()).filter(Boolean);
  const origins = [];
  for (const item of items) {
    let u;
    try { u = new URL(item); } catch {
      console.error("✗ ONE_SCREEN_FONT_ORIGINS 非法：包含无法解析的地址");
      process.exit(2);
    }
    if (u.username || u.password) {
      console.error("✗ ONE_SCREEN_FONT_ORIGINS 含账号密码，已拒绝");
      process.exit(2);
    }
    if (!["http:", "https:"].includes(u.protocol)) {
      console.error(`✗ ONE_SCREEN_FONT_ORIGINS 协议非法：${u.protocol}`);
      process.exit(2);
    }
    const host = u.hostname.toLowerCase();
    if (!["127.0.0.1", "localhost"].includes(host)) {
      console.error(`✗ ONE_SCREEN_FONT_ORIGINS 仅允许 127.0.0.1 或 localhost，已拒绝：${host}`);
      process.exit(2);
    }
    if (u.port === "8790") {
      console.error("✗ ONE_SCREEN_FONT_ORIGINS 禁止包含 8790，已拒绝");
      process.exit(2);
    }
    origins.push(u.origin.toLowerCase());
  }
  return origins;
}
const ALLOWED_FONT_ORIGINS = new Set(
  process.env.ONE_SCREEN_FONT_ORIGINS !== undefined
    ? parseTestFontOrigins(process.env.ONE_SCREEN_FONT_ORIGINS)
    : DEFAULT_ALLOWED_FONT_ORIGINS,
);
const WORKBENCH_MARKERS = ["<title>工作台</title>", 'id="side"', '<main id="app"></main>'];

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const positionalUrl = args.find((a, i) => !a.startsWith("--") && !(args[i - 1]?.startsWith("--")));
const rawInput = (positionalUrl ?? "http://127.0.0.1:8791").trim();

let parsed;
try {
  parsed = new URL(rawInput);
} catch {
  console.error("测试服地址非法");
  process.exit(2);
}
if (parsed.username || parsed.password) {
  console.error("地址含账号密码，已拒绝");
  process.exit(2);
}
if (/\s/.test(rawInput) || /[^\x20-\x7e]/.test(rawInput)) {
  console.error("测试服地址含空格或非 ASCII 字符，已拒绝");
  process.exit(2);
}
if (!["http:", "https:"].includes(parsed.protocol)) {
  console.error(`测试服协议非法：${parsed.protocol}`);
  process.exit(2);
}
if (!["127.0.0.1", "localhost"].includes(parsed.hostname.toLowerCase())) {
  console.error(`测试服主机必须是 127.0.0.1 或 localhost：${parsed.hostname}`);
  process.exit(2);
}
if (parsed.port === "8790") {
  console.error("禁止连接 8790（真库服务），请改用独立测试服（默认 8791）");
  process.exit(2);
}
const base = `${parsed.protocol}//${parsed.hostname.toLowerCase()}${parsed.port ? ":" + parsed.port : ""}${parsed.pathname.replace(/\/$/, "")}`;
const expectedOrigin = parsed.origin.toLowerCase();

const ROUTES = ["", "week", "review", "gym", "gym/train", "learn", "code", "french"];
const only = opt("--only");
const routes = [...(only !== null ? only.split(",") : ROUTES).map(r => "#/" + r), ...(opt("--extra") ? [opt("--extra")] : [])];
if (routes.some(r => /^#\/map/.test(r))) { console.error("不检查 #/map"); process.exit(2); }

// 严格探测：不跟随重定向，必须 HTTP 200 且包含工作台特有标记才允许启动浏览器检查
try {
  const probe = await fetch(`${base}/`, { redirect: "manual", signal: AbortSignal.timeout(3000) });
  const html = probe.status === 200 ? await probe.text() : "";
  if (probe.status !== 200 || !WORKBENCH_MARKERS.every(m => html.includes(m))) {
    console.error(`测试服未就绪或不是工作台页面（HTTP ${probe.status}）：${base}/`);
    process.exit(2);
  }
} catch (e) {
  console.error(`测试服连不上（${base}/）：${e.message}`);
  process.exit(2);
}

// 真 iPhone Safari 带工具栏时看得见的只有约 660–750 高：除了 390×844 再量三种矮手机
const SIZES = [{ name: "电脑", width: 1440, height: 900, mobile: false }, { name: "电脑", width: 1280, height: 800, mobile: false }, { name: "窄电脑", width: 900, height: 800, mobile: false },
  { name: "手机", width: 390, height: 844, mobile: true },
  { name: "矮手机", width: 390, height: 750, mobile: true }, { name: "矮手机", width: 390, height: 700, mobile: true }, { name: "矮手机", width: 375, height: 667, mobile: true }];
const browserCandidates = process.env.ONE_SCREEN_BROWSER !== undefined
  ? [process.env.ONE_SCREEN_BROWSER].filter(Boolean)
  : ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"];
const EDGE = browserCandidates.find(p => fs.existsSync(p));
if (!EDGE) { console.error("找不到 Edge 或 Chrome"); process.exit(2); }

const SETTLE_MS = Math.max(0, Number(process.env.ONE_SCREEN_SETTLE_MS || 2500));
const RENDER_WAIT_MS = Math.max(500, Number(process.env.ONE_SCREEN_RENDER_WAIT_MS || 5000));

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "one-screen-"));
const browser = spawn(
  EDGE,
  [
    "--headless=new",
    "--remote-debugging-port=0",
    `--user-data-dir=${profile}`,
    "--no-first-run",
    "--disable-extensions",
    "--disable-component-extensions-with-background-pages",
    "about:blank",
  ],
  { stdio: "ignore" },
);
const sleep = ms => new Promise(r => setTimeout(r, ms));

const cleanupSignal = () => { try { browser.kill(); } catch {} process.exit(1); };
process.on("SIGINT", cleanupSignal);
process.on("SIGTERM", cleanupSignal);

async function devtoolsPort() {
  const f = path.join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100; i++) { if (fs.existsSync(f)) return fs.readFileSync(f, "utf8").split("\n")[0]; await sleep(100); }
  throw new Error("Edge 没起来");
}

function connect(url) {
  const ws = new WebSocket(url), wait = new Map(), listeners = new Map();
  let id = 0;
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); return; }
    if (m.method && listeners.has(m.method)) {
      for (const fn of listeners.get(m.method)) fn(m.params || {});
    }
  };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const n = ++id;
    wait.set(n, m => (m.error ? rej(new Error(`${method}: ${m.error.message}`)) : res(m.result)));
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const on = (method, fn) => {
    if (!listeners.has(method)) listeners.set(method, []);
    listeners.get(method).push(fn);
  };
  return new Promise((res, rej) => {
    ws.onopen = () => res({ send, on, close: () => ws.close() });
    ws.onerror = err => rej(err);
  });
}

function originOf(url) {
  try { return new URL(url).origin.toLowerCase(); } catch { return ""; }
}

// 在页面里跑：校验路由、failNote 错误提示、#app 渲染以及一屏边界（空数组 = 一屏）
function buildMeasureExpr(expectedHash) {
  return `(() => {
    const out = [], se = document.scrollingElement, H = innerHeight, W = innerWidth;
    if (!se) return ['缺少文档根元素'];
    const expectedHash = ${JSON.stringify(expectedHash)};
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
    if (se.scrollHeight > H + 2) out.push('整页要往下滑 ' + (se.scrollHeight - H) + 'px');
    if (se.scrollWidth > W + 2) out.push('整页横向溢出 ' + (se.scrollWidth - W) + 'px');
    const name = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + [...el.classList].slice(0, 3).map(c => '.' + c).join('');
    for (const el of document.querySelectorAll('body *')) {
      const cs = getComputedStyle(el);
      if (!/(auto|scroll)/.test(cs.overflowY) || el.scrollHeight <= el.clientHeight + 4) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height || cs.visibility === 'hidden' || el.closest('[data-scroll-ok], dialog:not([open]), [hidden]')) continue;
      out.push('框里要上下滚 ' + name(el) + ' 多出 ' + (el.scrollHeight - el.clientHeight) + 'px');
    }
    return out;
  })()`;
}

// 不等 document.readyState === 'complete'，避免慢字体/断网外链卡住应用就绪判定
const APP_READY = `(() => {
  const app = document.querySelector('#app');
  return document.readyState !== 'loading' && !!app && app.children.length > 0;
})()`;

// 等页面稳定：1) 等 document.fonts.ready；2) 隔约 150ms 连续两次 #app 与 documentElement 的 scrollHeight 都不变；3) 最多等 maxMs
function buildSettleExpr(maxMs, intervalMs = 150) {
  return `(async () => {
    const deadline = performance.now() + ${maxMs};
    const wait = ms => new Promise(r => setTimeout(r, Math.max(0, ms)));
    const snap = () => {
      const app = document.querySelector('#app');
      return [app ? app.scrollHeight : -1, document.documentElement ? document.documentElement.scrollHeight : -1];
    };
    if (document.fonts && document.fonts.ready) {
      const rem = deadline - performance.now();
      if (rem > 0) await Promise.race([document.fonts.ready.catch(() => {}), wait(rem)]);
    }
    let prev = snap();
    while (performance.now() < deadline) {
      const rem = deadline - performance.now();
      if (rem <= 0) break;
      const step = Math.min(${intervalMs}, rem);
      await wait(step);
      const cur = snap();
      if (step >= ${intervalMs} && cur[0] === prev[0] && cur[1] === prev[1]) return true;
      prev = cur;
    }
    return false;
  })()`;
}

const records = [];
const globalBlocked = [];
let failed = 0;
let cdp = null;
try {
  const port = await devtoolsPort();
  const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  cdp = await connect(page.webSocketDebuggerUrl);
  await cdp.send("Page.enable");
  await cdp.send("Network.enable");
  await cdp.send("Runtime.enable");
  await cdp.send("Fetch.enable", { patterns: [{ urlPattern: "*", requestStage: "Request" }] });

  let routeState = null;
  const reqMeta = new Map();

  cdp.on("Fetch.requestPaused", p => {
    const reqUrl = p.request?.url || "";
    const method = (p.request?.method || "GET").toUpperCase();
    const fail = () => cdp.send("Fetch.failRequest", { requestId: p.requestId, errorReason: "BlockedByClient" }).catch(() => {});
    const cont = () => cdp.send("Fetch.continueRequest", { requestId: p.requestId }).catch(() => {});

    if (/^(about:|data:|blob:)/i.test(reqUrl)) { cont(); return; }
    if (method !== "GET" && method !== "HEAD") {
      const msg = `拦截非 GET 请求 ${method} ${reqUrl}`;
      (routeState ? routeState.blocked : globalBlocked).push(msg);
      fail();
      return;
    }
    let reqParsed = null;
    try { reqParsed = new URL(reqUrl); } catch {}
    // 先无条件拒绝端口 8790，再看白名单
    if (reqParsed && reqParsed.port === "8790") {
      const msg = `拦截非测试服请求 ${reqParsed.origin.toLowerCase()}（禁止连接 8790）`;
      (routeState ? routeState.blocked : globalBlocked).push(msg);
      fail();
      return;
    }
    const orig = reqParsed ? reqParsed.origin.toLowerCase() : "";
    if (orig === expectedOrigin || ALLOWED_FONT_ORIGINS.has(orig)) {
      cont();
      return;
    }
    const msg = `拦截非测试服请求 ${orig && orig !== "null" ? orig : reqUrl}`;
    (routeState ? routeState.blocked : globalBlocked).push(msg);
    fail();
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

  for (const s of SIZES) {
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: s.width, height: s.height, deviceScaleFactor: 1, mobile: s.mobile });
    await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: s.mobile });
    for (const r of routes) {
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
          const { result } = await cdp.send("Runtime.evaluate", { expression: APP_READY, returnByValue: true });
          if (result?.value === true) { rendered = true; break; }
        } catch {}
        await sleep(150);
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

      let measured = null;
      let measureErr = null;
      if (!state.docError && state.docStatus !== null && state.docStatus >= 200 && state.docStatus < 300 && rendered) {
        try {
          const { result } = await cdp.send("Runtime.evaluate", { expression: buildMeasureExpr(expectedHash), returnByValue: true });
          measured = Array.isArray(result?.value) ? result.value : ["量不出来"];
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
  try { await cdp?.send("Browser.close"); } catch {}
  try { cdp?.close(); } catch {}
  try { browser.kill(); } catch {}
  await sleep(500);
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}

for (const { s, r, state, rendered, settled, measured, measureErr } of records) {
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
