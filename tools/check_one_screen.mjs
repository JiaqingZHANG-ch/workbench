// 用法：node tools/check_one_screen.mjs [http://127.0.0.1:8790] [--only gym,gym/train] [--extra "#/course?c=X"]
// 规矩（用户 11-28 定、11-29 再强调）：工作台每一页，电脑和手机都要一屏看完，不往下滑；放不下就收成入口点开看，
// 或者在手机上做成左右滑的卡片。这个脚本用本机 Edge（无界面）按五种尺寸（电脑、390×844、三种矮手机）打开每一页，量三件事：
//   1. 整页能不能往下滑（scrollHeight > 窗口高）
//   2. 页面里有没有要上下滚的小框（overflow-y: auto/scroll 且内容比框高）——对话记录这种本来就该滚的，元素上加 data-scroll-ok
//   3. 整页有没有横向溢出（左右滑的卡片条自己 overflow-x 不算）
// 只发 GET，不点任何按钮，对真库安全。任何一页不过就以退出码 1 结束。不打开 #/map。
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const base = (args.find(a => /^https?:/.test(a)) || "http://127.0.0.1:8790").replace(/\/$/, "");
const ROUTES = ["", "week", "review", "gym", "gym/train", "learn", "code", "french"];
const only = opt("--only");
const routes = [...(only ? only.split(",") : ROUTES).map(r => "#/" + r), ...(opt("--extra") ? [opt("--extra")] : [])];
if (routes.some(r => /^#\/map/.test(r))) { console.error("不检查 #/map"); process.exit(2); }
// 真 iPhone Safari 带工具栏时看得见的只有约 660–750 高：除了 390×844 再量三种矮手机
const SIZES = [{ name: "电脑", width: 1440, height: 900, mobile: false }, { name: "电脑", width: 1280, height: 800, mobile: false }, { name: "窄电脑", width: 900, height: 800, mobile: false },
  { name: "手机", width: 390, height: 844, mobile: true },
  { name: "矮手机", width: 390, height: 750, mobile: true }, { name: "矮手机", width: 390, height: 700, mobile: true }, { name: "矮手机", width: 375, height: 667, mobile: true }];
const EDGE = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(p => fs.existsSync(p));
if (!EDGE) { console.error("找不到 Edge 或 Chrome"); process.exit(2); }

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "one-screen-"));
const browser = spawn(EDGE, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function devtoolsPort() {
  const f = path.join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100; i++) { if (fs.existsSync(f)) return fs.readFileSync(f, "utf8").split("\n")[0]; await sleep(100); }
  throw new Error("Edge 没起来");
}

function connect(url) {
  const ws = new WebSocket(url), wait = new Map();
  let id = 0;
  ws.onmessage = e => { const m = JSON.parse(e.data); if (wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } };
  const send = (method, params = {}) => new Promise((res, rej) => {
    const n = ++id;
    wait.set(n, m => (m.error ? rej(new Error(`${method}: ${m.error.message}`)) : res(m.result)));
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  return new Promise(res => (ws.onopen = () => res({ send, close: () => ws.close() })));
}

// 在页面里跑：返回超出的地方（空数组 = 一屏）
const MEASURE = `(() => {
  const out = [], se = document.scrollingElement, H = innerHeight, W = innerWidth;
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

let failed = 0;
try {
  const port = await devtoolsPort();
  const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const cdp = await connect(page.webSocketDebuggerUrl);
  await cdp.send("Page.enable");
  for (const s of SIZES) {
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: s.width, height: s.height, deviceScaleFactor: 1, mobile: s.mobile });
    await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: s.mobile });
    for (const r of routes) {
      await cdp.send("Page.navigate", { url: `${base}/${r}` });
      await sleep(3000); // 等数据回来、入场动画放完
      const { result } = await cdp.send("Runtime.evaluate", { expression: MEASURE, returnByValue: true });
      const bad = result.value || ["量不出来"];
      if (bad.length) failed++;
      console.log(`${bad.length ? "✗" : "✓"} ${s.name} ${s.width}×${s.height}  ${r}${bad.length ? "\n    " + bad.join("\n    ") : ""}`);
    }
  }
  cdp.close();
} finally {
  browser.kill();
  await sleep(500);
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
console.log(failed ? `\n${failed} 处不是一屏` : "\n全部一屏");
process.exit(failed ? 1 : 0);
