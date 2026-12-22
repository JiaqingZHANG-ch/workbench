// 用法：node tools/shot.mjs <网址> <输出目录> [--scroll "<CSS 选择器>"] [--name 前缀] [--desktop]
// 用本机 Edge/Chrome（无界面）按 1440×900、1912×914、1280×800、390×844 四种尺寸各截一张图，存成 <前缀>-1440.png / -1912.png / -1280.png / -390.png。
// 复用 browser_helper 的地址校验与只读拦截：所有非 GET 一律拦掉；8790（真库）不许连（直接给地址、端口变形、重定向、页面跳转、WebSocket 都算，发现即退出码 2 且不留截图）。
// 放行测试服同源、Google Fonts 与学习页视频封面（https://i.ytimg.com）；别的外站请求被拦时打印到 stderr。
// --scroll 给了就先把那个元素滚进视口再截，不给就截页面顶部。--desktop 只截三张电脑尺寸，不截手机（学习页不做手机版）。
import fs from "node:fs";
import path from "node:path";
import { getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, parseTestUrl, sleep } from "./browser_helper.mjs";

process.on("uncaughtException", e => { console.error(e); process.exit(2); });

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const [url, out] = args.filter((a, i) => !a.startsWith("--") && !(args[i - 1]?.startsWith("--") && args[i - 1] !== "--desktop"));
if (!url || !out) { console.error('用法：node tools/shot.mjs <网址> <输出目录> [--scroll "<选择器>"] [--name 前缀] [--desktop]'); process.exit(2); }

const { expectedOrigin, parsed } = parseTestUrl(url);
const targetUrl = parsed.href;
const scroll = opt("--scroll"), name = opt("--name") || "shot";

function refuse8790(why) {
  console.error(`${why}：禁止连接 8790（真库服务），已停下`);
  process.exit(2);
}

// 启动浏览器前先探测目标地址：测试服没开、返回错误、或 302（含多跳）指向 8790 / 非测试服时直接退出码 2，不留截图
async function probeTarget(startUrl) {
  let cur = new URL(startUrl);
  cur.hash = "";
  for (let hop = 0; hop < 10; hop++) {
    let r;
    try {
      r = await fetch(cur.href, { redirect: "manual", signal: AbortSignal.timeout(5000) });
    } catch (e) {
      console.error(`测试服连不上（${cur.href}）：${e.message}`);
      process.exit(2);
    }
    if (r.status >= 300 && r.status < 400) {
      const to = r.headers.get("location");
      if (!to) {
        console.error(`测试服返回重定向（HTTP ${r.status}）但没有 Location：${cur.href}`);
        process.exit(2);
      }
      let next;
      try { next = new URL(to, cur); } catch {
        console.error(`测试服重定向地址非法：${to}`);
        process.exit(2);
      }
      if (next.port === "8790") refuse8790(`${cur.href} 重定向到 ${next.href}`);
      if (next.origin.toLowerCase() !== expectedOrigin) {
        console.error(`测试服重定向到非测试服地址（${next.href}），已拒绝`);
        process.exit(2);
      }
      cur = next;
      continue;
    }
    if (r.status < 200 || r.status >= 300) {
      console.error(`测试服未就绪（HTTP ${r.status}）：${cur.href}`);
      process.exit(2);
    }
    return;
  }
  console.error(`测试服重定向次数过多：${startUrl}`);
  process.exit(2);
}

await probeTarget(targetUrl);

// 放行 Google Fonts 与学习页视频封面；别的外站拦截并打印，避免悄悄缺图
const allowedOrigins = new Set([...getAllowedFontOrigins(), "https://i.ytimg.com"]);
const { cdp, close } = await launchHeadlessBrowser("shot-");
let hit8790 = "";
let navErr = "";
const blockedNotes = new Set();
const shots = [];

const waitUnlessHit = async ms => {
  const end = Date.now() + ms;
  while (!hit8790 && Date.now() < end) await sleep(Math.min(100, end - Date.now()));
};

try {
  await installReadOnlyFetchGuard(cdp, {
    expectedOrigin,
    allowedFontOrigins: allowedOrigins,
    onBlocked: m => {
      if (m.includes("8790")) {
        hit8790 ||= m;
      } else if (!blockedNotes.has(m)) {
        blockedNotes.add(m);
        console.error(m);
      }
    },
  });
  // WebSocket 不走 Fetch.requestPaused：注入构造器拦截 + 监听兜底，阻止直连 8790
  await cdp.send("Runtime.addBinding", { name: "__wbWsBlocked" });
  cdp.on("Runtime.bindingCalled", p => {
    if (p.name === "__wbWsBlocked") hit8790 ||= p.payload;
  });
  cdp.on("Network.webSocketCreated", ({ url: wsUrl }) => {
    try { if (new URL(wsUrl).port === "8790") hit8790 ||= `拦截 WebSocket ${wsUrl}`; } catch {}
  });
  await cdp.send("Page.addScriptToEvaluateOnNewDocument", {
    source: `(() => {
      const W = globalThis.WebSocket, B = globalThis.__wbWsBlocked;
      if (!W) return;
      globalThis.WebSocket = function WebSocket(u, ...rest) {
        let p;
        try { p = new URL(String(u), location.href); } catch {}
        if (p && p.port === "8790") {
          B?.("拦截 WebSocket " + p.origin);
          throw new DOMException("禁止连接 8790", "SecurityError");
        }
        return new W(u, ...rest);
      };
      globalThis.WebSocket.prototype = W.prototype;
      Object.setPrototypeOf(globalThis.WebSocket, W);
    })();`,
  });
  await cdp.send("Emulation.setEmulatedMedia", { features: [] }); // 助手默认关动效；截图按平常的样子拍
  // 无界面 Edge 开了手机模拟会把页面当 hidden，过渡动画停住
  await cdp.send("Emulation.setFocusEmulationEnabled", { enabled: true });

  const sizes = [[1440, 900, false], [1912, 914, false], [1280, 800, false], [390, 844, true]]
    .filter(([, , mobile]) => !mobile || !args.includes("--desktop"));

  for (const [w, h, mobile] of sizes) {
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile });
    await cdp.send("Page.navigate", { url: "about:blank" });
    await sleep(50);
    const nav = await cdp.send("Page.navigate", { url: targetUrl });
    if (nav?.errorText) {
      await sleep(50);
      if (!hit8790) navErr = `页面加载失败（${targetUrl}）：${nav.errorText}`;
      break;
    }
    await waitUnlessHit(3500); // 等数据回来、入场动画放完
    if (hit8790) break;
    await cdp.send("Runtime.evaluate", {
      expression: scroll ? `document.querySelector(${JSON.stringify(scroll)})?.scrollIntoView({block:'center'})` : "scrollTo(0,0)",
    });
    await waitUnlessHit(600);
    if (hit8790) break;
    const s = await cdp.send("Page.captureScreenshot", { format: "png" });
    if (hit8790) break;
    shots.push({ file: path.join(out, `${name}-${w}.png`), data: Buffer.from(s.data, "base64") });
  }
} finally {
  let t;
  await Promise.race([close().finally(() => clearTimeout(t)), new Promise(r => { t = setTimeout(r, 2000); })]);
}

if (hit8790) refuse8790(hit8790);
if (navErr) { console.error(navErr); process.exit(2); }

fs.mkdirSync(out, { recursive: true });
for (const { file, data } of shots) {
  fs.writeFileSync(file, data);
  console.log(file);
}
