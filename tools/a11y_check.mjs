// 用法：node tools/a11y_check.mjs [http://127.0.0.1:8794] [--only gym,learn]
// 用本机 Edge（无界面）按电脑 1440×900、手机 390×844 打开每一页，注入 axe-core 查无障碍（WCAG 2.1 A/AA）。
// 只发 GET，不点按钮；不打开 #/map。有违规就以退出码 1 结束。
// axe-core 装在 AI工作空间/工具与运行环境/审查工具/node_modules/（npm install --prefix <那个目录> axe-core），也可用 AXE_JS 指定。
import { spawn } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const args = process.argv.slice(2);
const opt = name => { const i = args.indexOf(name); return i < 0 ? null : args[i + 1]; };
const base = (args.find(a => /^https?:/.test(a)) || "http://127.0.0.1:8790").replace(/\/$/, "");
const ROUTES = ["", "week", "review", "gym", "gym/train", "learn", "code"];
const routes = (opt("--only") ? opt("--only").split(",") : ROUTES).map(r => "#/" + r);
if (routes.some(r => /^#\/map/.test(r))) { console.error("不检查 #/map"); process.exit(2); }
const AXE = process.env.AXE_JS || "U:/Obsidian/AI工作空间/工具与运行环境/审查工具/node_modules/axe-core/axe.min.js";
if (!fs.existsSync(AXE)) { console.error(`找不到 axe-core：${AXE}\n装法：npm install --prefix "U:/Obsidian/AI工作空间/工具与运行环境/审查工具" axe-core`); process.exit(2); }
const SIZES = [{ name: "电脑", width: 1440, height: 900, mobile: false }, { name: "手机", width: 390, height: 844, mobile: true }];
const EDGE = ["C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "C:/Program Files/Google/Chrome/Application/chrome.exe"].find(p => fs.existsSync(p));
if (!EDGE) { console.error("找不到 Edge 或 Chrome"); process.exit(2); }

const profile = fs.mkdtempSync(path.join(os.tmpdir(), "a11y-"));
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

const RUN = `axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }).then(r =>
  r.violations.map(v => ({ id: v.id, impact: v.impact, at: v.nodes.map(x => x.target.join(' ')) })))`;
// 看过、判为误报的：这几个是整块可点的数据卡（圈、图、数字），里面的字是数据不是按钮名，aria-label 说点了去哪（WCAG 2.5.3 管的是「看得见的标签」）
const KNOWN = { "label-content-name-mismatch": [".ai-net", ".hg-water", ".gy-dial", ".gy-chart", ".ln-cb"] };
const known = (id, t) => (KNOWN[id] || []).some(c => t.split(/[ >]/).pop().includes(c));

let failed = 0;
try {
  const port = await devtoolsPort();
  const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const cdp = await connect(page.webSocketDebuggerUrl);
  await cdp.send("Page.enable");
  const src = fs.readFileSync(AXE, "utf8");
  for (const s of SIZES) {
    await cdp.send("Emulation.setDeviceMetricsOverride", { width: s.width, height: s.height, deviceScaleFactor: 1, mobile: s.mobile });
    await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: s.mobile });
    // 开了手机模拟后无界面 Edge 会把页面当成 hidden，过渡动画停住（导航的深色胶囊停在上一项上，被误报对比度）
    await cdp.send("Emulation.setFocusEmulationEnabled", { enabled: true });
    await cdp.send("Page.bringToFront");
    for (const r of routes) {
      await cdp.send("Page.navigate", { url: `${base}/${r}` });
      await sleep(3000); // 等数据回来、入场动画放完（动画中途的半透明会被当成对比度不够）
      await cdp.send("Runtime.evaluate", { expression: src });
      const { result, exceptionDetails } = await cdp.send("Runtime.evaluate", { expression: RUN, awaitPromise: true, returnByValue: true });
      const bad = exceptionDetails ? [{ id: "axe 没跑起来", at: [""] }]
        : result.value.map(v => ({ ...v, at: v.at.filter(t => !known(v.id, t)) })).filter(v => v.at.length);
      if (bad.length) failed++;
      console.log(`${bad.length ? "✗" : "✓"} ${s.name} ${r}`);
      for (const v of bad) console.log(`    ${v.id}（${v.impact || "?"}）×${v.at.length}  ${v.at.slice(0, 3).join(" | ")}`);
    }
  }
  cdp.close();
} finally {
  browser.kill();
  await sleep(500);
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
}
console.log(failed ? `\n${failed} 页有无障碍问题` : "\n全部通过");
process.exit(failed ? 1 : 0);
