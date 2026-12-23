// 无界面 Edge/Chrome 启动、CDP 连接、测试服地址校验与只读请求拦截的共用模块。
// 供 tools/ 下的 check_one_screen、feature_inventory、shot、a11y_check 复用。
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

// web/index.html 引用了 Google Fonts；拦掉字体会换成后备字体、改变行高和字宽
export const DEFAULT_ALLOWED_FONT_ORIGINS = [
  "https://fonts.googleapis.com",
  "https://fonts.gstatic.com",
];

export const WORKBENCH_MARKERS = [
  "<title>工作台</title>",
  'id="side"',
  '<main id="app"></main>',
];

// 本机可选页带的检查（没有这个文件就是空的）
export const localExtra = fs.existsSync(new URL("./local_extra.mjs", import.meta.url)) ? await import("./local_extra.mjs") : {};

export const sleep = ms => new Promise(r => setTimeout(r, ms));

export function parseTestFontOrigins(raw) {
  const items = raw.split(",").map(s => s.trim()).filter(Boolean);
  const origins = [];
  for (const item of items) {
    let u;
    try {
      u = new URL(item);
    } catch {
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

export function getAllowedFontOrigins() {
  return new Set(
    process.env.ONE_SCREEN_FONT_ORIGINS !== undefined
      ? parseTestFontOrigins(process.env.ONE_SCREEN_FONT_ORIGINS)
      : DEFAULT_ALLOWED_FONT_ORIGINS,
  );
}

export function parseTestUrl(rawInput) {
  const trimmed = String(rawInput ?? "http://127.0.0.1:8791").trim();
  let parsed;
  try {
    parsed = new URL(trimmed);
  } catch {
    console.error("测试服地址非法");
    process.exit(2);
  }
  if (parsed.username || parsed.password) {
    console.error("地址含账号密码，已拒绝");
    process.exit(2);
  }
  if (/\s/.test(trimmed) || /[^\x20-\x7e]/.test(trimmed)) {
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
  return { base, expectedOrigin, parsed };
}

export async function probeWorkbench(base) {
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
}

export function findBrowser() {
  const candidates = process.env.ONE_SCREEN_BROWSER !== undefined
    ? [process.env.ONE_SCREEN_BROWSER].filter(Boolean)
    : [
        "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
        "C:/Program Files/Google/Chrome/Application/chrome.exe",
      ];
  const found = candidates.find(p => fs.existsSync(p));
  if (!found) {
    console.error("找不到 Edge 或 Chrome");
    process.exit(2);
  }
  return found;
}

function connectCdp(url) {
  const ws = new WebSocket(url);
  const wait = new Map();
  const listeners = new Map();
  let id = 0;
  ws.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id && wait.has(m.id)) {
      wait.get(m.id)(m);
      wait.delete(m.id);
      return;
    }
    if (m.method) emit(m.method, m.params || {});
  };
  const send = (method, params = {}) =>
    new Promise((res, rej) => {
      const n = ++id;
      wait.set(n, m => (m.error ? rej(new Error(`${method}: ${m.error.message}`)) : res(m.result)));
      ws.send(JSON.stringify({ id: n, method, params }));
    });
  const on = (method, fn) => {
    if (!listeners.has(method)) listeners.set(method, []);
    listeners.get(method).push(fn);
  };
  const emit = (method, params) => { for (const fn of listeners.get(method) || []) fn(params); };
  return new Promise((res, rej) => {
    ws.onopen = () => res({ send, on, emit, close: () => ws.close() });
    ws.onerror = err => rej(err);
  });
}

async function waitDevtoolsPort(profile) {
  const f = path.join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100; i++) {
    if (fs.existsSync(f)) return fs.readFileSync(f, "utf8").split("\n")[0];
    await sleep(100);
  }
  throw new Error("Edge 没起来");
}

// 8790 的替身：浏览器把去 8790 的连接全导到这里，一律断开，并报告是谁来过。
// 页面里的 Fetch 拦截看不见 Worker、Service Worker、预渲染、WebSocket；这里在浏览器连接层，都看得见。
async function startBannedSink(onHit) {
  const sink = net.createServer(sock => {
    let head = "";
    sock.once("data", d => { head = d.toString("latin1"); sock.destroy(); });
    sock.setTimeout(1000, () => sock.destroy()); // 预连接只连不说话
    sock.on("error", () => {});
    sock.on("close", () => onHit(/^host: *(\S+)/im.exec(head)?.[1] || "未知主机:8790"));
  });
  await new Promise((ok, no) => sink.once("error", no).listen(0, "127.0.0.1", ok));
  sink.unref(); // 浏览器崩了，等着的命令永远不回话：别让这个监听撑着脚本不退出
  return sink;
}

// 等 promise，最多 ms 毫秒；等到了返回 true
function within(promise, ms) {
  let timer;
  return Promise.race([promise.then(() => true), new Promise(r => { timer = setTimeout(r, Math.max(0, ms), false); })]).finally(() => clearTimeout(timer));
}

// Windows 上浏览器子进程退得慢，会锁住文件、还会再写新文件。rmSync 自带的重试不重新列目录，遇到新文件会白等 11 秒也删不掉，所以每次从头删。
// 删不掉只剩临时目录，不能让检查崩掉。用异步删：同步删一次要多久管不住，会超过 deadline
export async function removeProfile(dir, deadline) {
  for (;;) {
    let err;
    const done = await within(fs.promises.rm(dir, { recursive: true, force: true }).catch(e => { err = e; }), deadline - Date.now());
    if (done && !err) return;
    if (!done || Date.now() > deadline) return console.error(`临时目录没删掉（不影响结果）：${err ? err.code || err.message : "到点还没删完"}`);
    await sleep(200);
  }
}

// 上次没删掉的临时目录不会自己消失，里面还有页面缓存。只认系统临时目录第一层、前缀 + mkdtemp 的 6 位尾巴、超过 24 小时的真目录，
// 里面还得有浏览器的数据（手工建的 shot-review 也对得上名字）：新的可能别人正在用；lstat 不跟链接走。删不掉就跳过。signal 一停就不再删下一个，不拖住关闭
async function sweepOldProfiles(prefix, signal) {
  const root = os.tmpdir();
  for (const name of await fs.promises.readdir(root).catch(() => [])) {
    if (signal.aborted) return;
    if (!name.startsWith(prefix) || !/^[A-Za-z0-9]{6}$/.test(name.slice(prefix.length))) continue;
    const dir = path.join(root, name), ud = path.join(dir, "ud");
    try {
      const st = await fs.promises.lstat(dir);
      // 浏览器数据在 ud 子目录里；旧布局直接在第一层
      const profile = fs.existsSync(ud) ? ud : dir;
      const isProfile = ["Local State", "Default"].some(f => fs.existsSync(path.join(profile, f)));
      const used = Math.max(st.mtimeMs, (await fs.promises.lstat(profile)).mtimeMs); // 浏览器写文件只更新它自己那层的时间
      if (st.isDirectory() && isProfile && Date.now() - used > 24 * 3600e3) await fs.promises.rm(dir, { recursive: true, force: true });
    } catch {}
  }
}

export async function launchHeadlessBrowser(prefix = "wb-check-") {
  const exe = findBrowser();
  let cdp = null;
  const sink = await startBannedSink(host => cdp?.emit("bannedConnection", host));
  const closing = new AbortController();
  sweepOldProfiles(prefix, closing.signal); // 不等它：不拖慢启动
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), prefix));
  // 浏览器被强杀会在 Windows 全局原子表里永久留下一个带用户目录最后一段的名字：固定叫 ud，就只会有这一个
  const profile = path.join(temp, "ud");
  const browser = spawn(
    exe,
    [
      "--headless=new",
      "--remote-debugging-port=0",
      `--user-data-dir=${profile}`,
      "--no-first-run",
      // 全新 profile 的 Edge 会自动登录并弹同步确认框，弹出后滚轮进不了图文框（跨进程 iframe），被外层页面收走
      "--disable-features=msImplicitSignin",
      // 按端口认，主机怎么写都算；不用 PAC：它管不到回环地址，<-loopback> 对它也不起作用（Edge、Chrome 159 实测）
      // 开着系统代理时，外部名字能绕过：域名交给代理去连，这条规则管不到，也不报告；localhost、127.0.0.1 照样拦得住。
      // 没加 --no-proxy-server：要靠代理才能加载 Google Fonts 时字体会变，量出来的尺寸就不准
      `--host-resolver-rules=MAP *:8790 127.0.0.1:${sink.address().port}`,
      "--disable-extensions",
      "--disable-component-extensions-with-background-pages",
      "about:blank",
    ],
    { stdio: "ignore" },
  );

  const cleanupSignal = () => {
    try { browser.kill(); } catch {}
    process.exit(1);
  };
  process.on("SIGINT", cleanupSignal);
  process.on("SIGTERM", cleanupSignal);

  const close = async () => {
    const deadline = Date.now() + 7000; // 整个关闭过程的总时限，下面每一段都从里面扣
    const until = (promise, reserve) => within(promise, deadline - reserve - Date.now()); // 最多等到总时限前 reserve 毫秒，留给后面几段
    closing.abort();
    process.off("SIGINT", cleanupSignal);
    process.off("SIGTERM", cleanupSignal);
    // Browser.close 只是答应关，进程随后才退：等它自己退完。不能先 kill() 主进程，那会丢下子进程，它们还锁着、写着临时目录
    const hasExited = () => browser.exitCode !== null || browser.signalCode !== null;
    const exited = new Promise(r => { if (hasExited()) r(); else browser.once("exit", r); });
    const agreed = cdp && await until(Promise.resolve(cdp.send("Browser.close")).catch(() => {}), 5000); // 可能永不返回
    try { cdp?.close(); } catch {}
    // 已经退了就不能再按 PID 结束：Windows 会把 PID 分给别的进程
    if (!(agreed && await until(exited, 3000)) && !hasExited() && process.platform === "win32") {
      // 连子进程一起结束。不用 spawnSync：机器忙时 taskkill 会卡十几秒，它的 timeout 也拦不住
      const killer = spawn("taskkill", ["/PID", String(browser.pid), "/T", "/F"], { stdio: "ignore" });
      killer.unref();
      await until(new Promise(r => killer.once("exit", r).once("error", r)), 2000);
    }
    try { browser.kill(); } catch {}
    await sleep(500);
    await new Promise(r => sink.close(r)); // 等最后几个连接报告完（只连不说话的最多 1 秒），调用方在 close() 之后还会再看一次
    await removeProfile(temp, deadline);
    // 前面几步失败都不报，最后统一看浏览器到底结束没有。直接问系统，不等退出事件：机器占满时，结束了的进程要十几秒才收完
    const alive = () => {
      if (hasExited()) return false;
      try { process.kill(browser.pid, 0); return true; } catch (e) { return e.code !== "ESRCH"; }
    };
    while (alive() && Date.now() < deadline) await sleep(100);
    if (alive()) {
      console.error(`浏览器没关掉（进程 ${browser.pid}），要手动结束`);
      // 不抛错，免得盖掉调用方自己的报错；调用方就算 process.exit(0)，也改成非 0
      process.on("exit", () => { if (!process.exitCode) process.exitCode = 2; });
    }
    browser.unref(); // 判过了才放手，别让脚本再等它的退出事件
  };

  try {
    const port = await waitDevtoolsPort(profile);
    const page = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
    cdp = await connectCdp(page.webSocketDebuggerUrl);
    await cdp.send("Page.enable");
    await cdp.send("Network.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Emulation.setEmulatedMedia", {
      features: [{ name: "prefers-reduced-motion", value: "reduce" }],
    });
    return { cdp, close };
  } catch (e) {
    await close();
    throw e;
  }
}

export async function installReadOnlyFetchGuard(
  cdp,
  { expectedOrigin, allowedFontOrigins, onBlocked, silentBlockPaths = [] },
) {
  // 第二个参数 true 表示碰了 8790；别从文字里找 8790，测试服端口可能是 18790
  cdp.on("bannedConnection", host => onBlocked(`拦截非测试服请求 ${host}（禁止连接 8790；不经页面拦截的连接：Worker、预渲染、WebSocket 等）`, true));
  await cdp.send("Fetch.enable", { patterns: [{ urlPattern: "*", requestStage: "Request" }] });
  cdp.on("Fetch.requestPaused", p => {
    const reqUrl = p.request?.url || "";
    const method = (p.request?.method || "GET").toUpperCase();
    const fail = () => cdp.send("Fetch.failRequest", { requestId: p.requestId, errorReason: "BlockedByClient" }).catch(() => {});
    const cont = () => cdp.send("Fetch.continueRequest", { requestId: p.requestId }).catch(() => {});

    if (/^(about:|data:|blob:)/i.test(reqUrl)) { cont(); return; }
    let reqParsed = null;
    try { reqParsed = new URL(reqUrl); } catch {}
    // 先无条件拒绝端口 8790，再看方法与白名单
    if (reqParsed && reqParsed.port === "8790") {
      onBlocked(`拦截非测试服请求 ${reqParsed.origin.toLowerCase()}（禁止连接 8790）`, true);
      fail();
      return;
    }
    const orig = reqParsed ? reqParsed.origin.toLowerCase() : "";
    if (method !== "GET" && method !== "HEAD") {
      // 某些后台定时只上报缺词（如 POST /api/i18n/missing）：依然在网络层拦截不落库，但可按需不记为交互失败
      const isSilent = orig === expectedOrigin && reqParsed && silentBlockPaths.includes(reqParsed.pathname);
      if (!isSilent) onBlocked(`拦截非 GET 请求 ${method} ${reqUrl}`);
      fail();
      return;
    }
    if (orig === expectedOrigin || allowedFontOrigins.has(orig)) {
      cont();
      return;
    }
    onBlocked(`拦截非测试服请求 ${orig && orig !== "null" ? orig : reqUrl}`);
    fail();
  });
}

// 不等 document.readyState === 'complete'，避免慢字体/断网外链卡住应用就绪判定。首页 .dash.wait 时两边的卡还藏着（最多 1.2 秒），量不准也点不到，等它露出来
export const APP_READY_EXPR = `(() => {
  const app = document.querySelector('#app');
  return document.readyState !== 'loading' && !!app && app.children.length > 0 && !app.querySelector('.dash.wait');
})()`;

// 等页面稳定：1) 等 document.fonts.ready；2) 隔约 150ms 连续两次 #app 与 documentElement 的 scrollHeight 都不变；3) 最多等 maxMs
export function buildSettleExpr(maxMs, intervalMs = 150) {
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
