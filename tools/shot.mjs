// 用法：node tools/shot.mjs <网址> <输出目录> [--scroll "<CSS 选择器>"] [--name 前缀] [--desktop]
// 用本机 Edge（无界面）按 1440×900、1280×800、390×844 三种尺寸各截一张图，存成 <前缀>-1440.png / -1280.png / -390.png。
// 所有非 GET 请求一律拦掉，截图不会改库。网址请指向独立测试服务器（8791，lifespan='off'），别截 8790。
// --scroll 给了就先把那个元素滚进视口再截，不给就截页面顶部。--desktop 只截两张电脑尺寸（学习页不做手机版）。
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const [url, out] = args.filter((a, i) => !a.startsWith("--") && !(args[i - 1]?.startsWith("--") && args[i - 1] !== "--desktop"));
if (!url || !out) { console.error('用法：node tools/shot.mjs <网址> <输出目录> [--scroll "<选择器>"] [--name 前缀] [--desktop]'); process.exit(2); }
if (/:8790\b/.test(url)) { console.error("别截 8790（真库在跑）：开 8791 测试服务器再截"); process.exit(2); }
const scroll = opt("--scroll"), name = opt("--name") || "shot";
const EDGE = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(p => fs.existsSync(p));
if (!EDGE) { console.error("找不到 Edge 或 Chrome"); process.exit(2); }
fs.mkdirSync(out, { recursive: true });

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "shot-"));
const browser = spawn(EDGE, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
try {
  let port;
  for (let i = 0; i < 100 && !port; i++) { const f = path.join(profile, "DevToolsActivePort"); if (fs.existsSync(f)) port = fs.readFileSync(f, "utf8").split("\n")[0]; else await sleep(100); }
  if (!port) throw new Error("Edge 没起来");
  const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(page.webSocketDebuggerUrl), wait = new Map();
  let id = 0;
  const send = (method, params = {}) => new Promise(r => { const n = ++id; wait.set(n, r); ws.send(JSON.stringify({ id: n, method, params })); });
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (wait.has(m.id)) { wait.get(m.id)(m.result || m.error); wait.delete(m.id); return; }
    if (m.method !== "Fetch.requestPaused") return;
    const p = m.params;
    send(p.request.method === "GET" ? "Fetch.continueRequest" : "Fetch.failRequest",
      p.request.method === "GET" ? { requestId: p.requestId } : { requestId: p.requestId, errorReason: "BlockedByClient" });
  };
  await new Promise(r => (ws.onopen = r));
  await send("Page.enable");
  await send("Fetch.enable", { patterns: [{ urlPattern: "*", requestStage: "Request" }] });
  // 无界面 Edge 开了手机模拟会把页面当 hidden，过渡动画停住
  await send("Emulation.setFocusEmulationEnabled", { enabled: true });
  const sizes = [[1440, 900, false], [1280, 800, false], [390, 844, true]].slice(0, args.includes("--desktop") ? 2 : 3);
  for (const [w, h, mobile] of sizes) {
    await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile });
    await send("Page.navigate", { url });
    await sleep(3500); // 等数据回来、入场动画放完
    await send("Runtime.evaluate", { expression: scroll ? `document.querySelector(${JSON.stringify(scroll)})?.scrollIntoView({block:'center'})` : "scrollTo(0,0)" });
    await sleep(600);
    const s = await send("Page.captureScreenshot", { format: "png" });
    const file = path.join(out, `${name}-${w}.png`);
    fs.writeFileSync(file, Buffer.from(s.data, "base64"));
    console.log(file);
  }
  ws.close();
} finally {
  browser.kill();
  await sleep(500);
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
