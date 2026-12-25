// 用法：node tools/feature_inventory.mjs [http://127.0.0.1:8791] [--only home|radar]
// 旧功能清单检查：首页（#/）与 AI 前沿雷达页（#/radar）改版丢功能就变红（退出码 1）。
// 退出码：0 测到的全部通过（这份数据测不到的写「没测」，不算在通过里）；1 有检查失败；2 参数/地址/测试服或浏览器不可用；3 其余通过但有可选页没配置（由 check.py 映射为必查 SKIP）。
// 用本机 Edge（无界面）打开独立测试服（默认 8791），禁止连接 8790；所有非 GET 请求均在网络层拦截，不写数据、不点任何写按钮。
import os from "node:os";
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

const only = opt("--only");
const allScopes = [...(localExtra.INVENTORY_SCOPES ?? []), "home", "radar"];
const allowedScopes = new Set(allScopes);
const scopes = only ? only.split(",").map(s => s.trim()).filter(Boolean) : allScopes;
if (!scopes.length || scopes.some(s => !allowedScopes.has(s))) {
  console.error(`用法：node tools/feature_inventory.mjs [http://127.0.0.1:8791] [--only ${allScopes.join("|")}]`);
  process.exit(2);
}

await probeWorkbench(base);

const RENDER_WAIT_MS = Math.max(500, Number(process.env.FEATURE_INVENTORY_RENDER_WAIT_MS || process.env.ONE_SCREEN_RENDER_WAIT_MS || 6000));
const SETTLE_MS = Math.max(0, Number(process.env.FEATURE_INVENTORY_SETTLE_MS || process.env.ONE_SCREEN_SETTLE_MS || 1200));
const EXIT_OPTIONAL_UNCONFIGURED = 3;

const results = [];
const blocked = [];
const pageErrors = [];
const loadErrors = [];

// 这些非 GET 照样拦住、不落库，只是不算失败。打开雷达条目会记「看过」，那几条的 state 地址在雷达检查里逐个补进来
const silentBlockPaths = [];
const muteReadMarks = ids => silentBlockPaths.push(...ids.map(id => new URL(`/api/radar/items/${id}/state`, base).pathname));

function record(name, ok, detail = "") {
  results.push({ name, status: ok ? "pass" : "fail", detail: String(detail || "") });
}

function recordSkip(name, reason) {
  results.push({ name, status: "skip", detail: String(reason || "") });
}

// 这份数据下测不到的：输出里写明，不算通过，也不改退出码（账户全有数据是常态，不能因此一直红）
function recordUntested(name, reason) {
  results.push({ name, status: "untested", detail: reason });
}

async function fetchJson(urlPath) {
  const r = await fetch(`${base}${urlPath}`, { redirect: "manual", signal: AbortSignal.timeout(5000) });
  if (r.status !== 200) throw new Error(`${urlPath} 返回 HTTP ${r.status}`);
  return r.json();
}

async function evalJs(cdp, expression, awaitPromise = false) {
  const { result, exceptionDetails } = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise,
    returnByValue: true,
  });
  if (exceptionDetails) {
    const msg = exceptionDetails.exception?.description || exceptionDetails.text || "脚本执行失败";
    throw new Error(String(msg).split("\n")[0]);
  }
  return result?.value;
}

// 页面卡死时 evalJs 永远不回：最多等 ms 毫秒，到点当作 late
function within(promise, ms, late) {
  let timer;
  return Promise.race([promise, new Promise(ok => { timer = setTimeout(ok, ms, late); })]).finally(() => clearTimeout(timer));
}

async function waitFor(cdp, expr, timeoutMs = RENDER_WAIT_MS) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const val = await within(evalJs(cdp, expr), deadline - Date.now() + 2000, false); // 只防卡死：页面忙、回得慢一点的照样算
      if (val) return true;
    } catch {}
    await sleep(100);
  }
  return false;
}

const cpuTimes = () => os.cpus().reduce(([idle, all], { times: t }) => [idle + t.idle, all + t.user + t.nice + t.sys + t.irq + t.idle], [0, 0]);

// 首页等超时那一刻的现场，写成一行（check.py 会截断多行）。还没下完的文件浏览器不记，不在里面；外站不给看的写 0
async function homeTimeoutInfo(cdp, [idle0, all0]) {
  const [idle, all] = cpuTimes();
  const files = await within(evalJs(cdp, `[...performance.getEntriesByType('navigation'), ...performance.getEntriesByType('resource')].sort((a, b) => b.responseEnd - a.responseEnd).map(e => {
    const u = new URL(e.name);
    return (u.origin === location.origin ? '' : u.host) + u.pathname + ' ' + [e.startTime, e.requestStart, e.responseStart, e.responseEnd].map(Math.round).join('/');
  }).join('，')`), 2000, '读不到（页面没回应）').catch(e => `读不到（${e.message}）`);
  return `：等的这段时间整机 CPU ${Math.round(100 * (1 - (idle - idle0) / (all - all0)))}%，可用内存 ${(os.freemem() / 2 ** 30).toFixed(1)}G；已下完的文件（开始/等到连接/首字节/完成，打开页面后的毫秒数，最晚的在前）：${files}`;
}

async function navigateAndWait(cdp, hash, readyExpr) {
  const cpu0 = cpuTimes(), scene = () => (hash === "#/" ? homeTimeoutInfo(cdp, cpu0) : "");
  await cdp.send("Page.navigate", { url: "about:blank" });
  await sleep(40);
  const targetUrl = new URL(hash, `${base}/`).href;
  const nav = await cdp.send("Page.navigate", { url: targetUrl });
  if (nav?.errorText) throw new Error(`导航失败：${nav.errorText}`);
  const appOk = await waitFor(cdp, APP_READY_EXPR);
  if (!appOk) throw new Error(`等待 #app 渲染超时（${hash}）${await scene()}`);
  if (readyExpr) {
    const readyOk = await waitFor(cdp, readyExpr);
    if (!readyOk) throw new Error(`等待页面内容就绪超时（${hash}）${await scene()}`);
  }
  if (SETTLE_MS > 0) {
    await evalJs(cdp, buildSettleExpr(SETTLE_MS), true).catch(() => {});
  }
}

async function clickCenter(cdp, selector, { forbidSelector = null } = {}) {
  const info = await evalJs(
    cdp,
    `(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return { ok: false, reason: '找不到元素：' + ${JSON.stringify(selector)} };
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') return { ok: false, reason: '元素不可见：' + ${JSON.stringify(selector)} };
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return { ok: false, reason: '元素尺寸为 0：' + ${JSON.stringify(selector)} };
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (x < 0 || y < 0 || x > innerWidth || y > innerHeight) return { ok: false, reason: '元素不在视口内：' + ${JSON.stringify(selector)} };
      const hit = document.elementFromPoint(x, y);
      const forbid = ${JSON.stringify(forbidSelector)};
      if (forbid && hit && hit.closest(forbid)) return { ok: false, reason: '点击点落入禁止区域：' + forbid };
      if (!hit || (!el.contains(hit) && !hit.contains(el))) {
        return { ok: false, reason: '元素被遮挡，命中了：' + (hit ? hit.tagName + '.' + [...hit.classList].join('.') : 'null') };
      }
      return { ok: true, x, y };
    })()`,
  );
  if (!info?.ok) throw new Error(info?.reason || `无法点击 ${selector}`);
  await cdp.send("Input.dispatchMouseEvent", { type: "mouseMoved", x: info.x, y: info.y });
  await cdp.send("Input.dispatchMouseEvent", { type: "mousePressed", x: info.x, y: info.y, button: "left", clickCount: 1 });
  await cdp.send("Input.dispatchMouseEvent", { type: "mouseReleased", x: info.x, y: info.y, button: "left", clickCount: 1 });
}

const HOME_READY_EXPR = `(() => {
  const dash = document.querySelector('#app .dash');
  if (!dash) return false;
  return !!dash.querySelector('.dp-ai') && !!dash.querySelector('.dp-day')
    && !!dash.querySelector('.dw-gym') && !!dash.querySelector('.dw-fr')
    && !!dash.querySelector('.dw-course') && !!dash.querySelector('.dw-news')
    && !!dash.querySelector('.dw-radar');
})()`;

async function runHomeChecks(cdp) {
  await navigateAndWait(cdp, "#/", HOME_READY_EXPR);
  await local?.homeReady(cdp);
  await sleep(250);

  // 检查首页无 failNote 错误提示
  const failNotes = await evalJs(
    cdp,
    `(() => {
      const failRe = /读不到.*稍后会自动再试|Impossible de lire|Can['’]t read.*retrying/i;
      const out = [];
      for (const el of document.querySelectorAll('#app p.note, #app .dw-dim')) {
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') continue;
        const txt = (el.textContent || '').trim();
        if (failRe.test(txt)) out.push(txt);
      }
      return out;
    })()`,
  );
  if (failNotes.length) {
    record("首页：所有模块接口加载正常（无 failNote）", false, failNotes.join("；"));
  }

  // 逐项检查静态入口可见性与链接属性
  const checkVisible = async (name, selector, extraCheck = "") => {
    const res = await evalJs(
      cdp,
      `(() => {
        const el = document.querySelector(${JSON.stringify(selector)});
        if (!el) return { ok: false, detail: '找不到元素：' + ${JSON.stringify(selector)} };
        const cs = getComputedStyle(el);
        if (cs.display === 'none' || cs.visibility === 'hidden') return { ok: false, detail: '元素隐藏：' + ${JSON.stringify(selector)} };
        const r = el.getBoundingClientRect();
        if (r.width < 1 || r.height < 1) return { ok: false, detail: '元素尺寸为 0：' + ${JSON.stringify(selector)} };
        ${extraCheck}
        return { ok: true, detail: '' };
      })()`,
    );
    record(name, res.ok, res.detail);
  };

  // A. 顶部主导航 5 个入口
  await checkVisible("首页入口 1：顶部导航「主页」（当前高亮）", '#side a[href="#/"][data-r="today"]', "if (!el.classList.contains('on')) return { ok: false, detail: '主页导航项未高亮 .on' };");
  await checkVisible("首页入口 2：顶部导航「本周计划」", '#side a[href="#/week"][data-r="week"]');
  await checkVisible("首页入口 3：顶部导航「课程」", '#side a[href="#/review"][data-r="review"]');
  await checkVisible("首页入口 4：顶部导航「健身」", '#side a[href="#/gym"][data-r="gym"]');
  await checkVisible("首页入口 5：顶部导航「学习」", '#side a[href="#/learn"][data-r="learn"]');

  // B. 左侧窄轨工具栏 的入口（编码课 / 法语 / 前沿 / 问 Claude）
  await checkVisible("首页入口 6：左侧窄轨「编码课」", '#rail a.rl-code[href="#/code"]');
  await checkVisible("首页入口 7：左侧窄轨「法语」", '#rail a.rl-fr[href="#/french"]');
  await local?.homeNav(checkVisible);
  await checkVisible("首页入口 8b：左侧窄轨「前沿」", '#rail a.rl-radar[href="#/radar"]');

  // 入口 9：问 Claude 按钮（点击展开面板再关闭，不发请求）
  {
    let ok = false, detail = "";
    try {
      await clickCenter(cdp, "#rail button.chat-fab");
      const opened = await waitFor(cdp, "document.querySelector('section.chat') && !document.querySelector('section.chat').hidden", 1500);
      if (!opened) {
        detail = "点击「问 Claude」后对话面板未展开";
      } else {
        await clickCenter(cdp, "section.chat header button.ic");
        await waitFor(cdp, "document.querySelector('section.chat')?.hidden === true", 1500);
        ok = true;
      }
    } catch (e) {
      detail = e.message;
    }
    record("首页入口 9：左侧窄轨「问 Claude」对话入口（可开合）", ok, detail);
  }

  // C. 首页顶栏状态条
  {
    const hd = await evalJs(
      cdp,
      `(() => {
        const req = [['.hd .hd-date', '日期'], ['.hd .hd-clock', '时钟'], ['.hd .jd-wrap', '果冻时间胶囊'], ['.hd .hd-now', '当前状态']];
        const errs = [];
        for (const [sel, lbl] of req) {
          const el = document.querySelector(sel);
          if (!el) { errs.push('缺少' + lbl); continue; }
          const cs = getComputedStyle(el);
          const r = el.getBoundingClientRect();
          if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1) errs.push(lbl + '不可见');
        }
        return errs;
      })()`,
    );
    record("首页入口 11：首页顶栏（日期 / 时钟 / 果冻时间胶囊 / 当前状态）", hd.length === 0, hd.join("；"));
  }

  // D. AI 学习路线面板入口
  {
    const ai = await evalJs(
      cdp,
      `(() => {
        const errs = [];
        const checks = [
          ['.dp-ai a.dp-t[href="#/learn"]', 'AI 路线标题链接'],
          ['.dp-ai a.ai-net[href="#/learn"]', 'AI 路线图入口'],
          ['.dp-ai a.ai-next[href]', 'AI 下一步入口'],
        ];
        for (const [sel, lbl] of checks) {
          const el = document.querySelector(sel);
          if (!el) { errs.push('缺少' + lbl); continue; }
          const cs = getComputedStyle(el);
          const r = el.getBoundingClientRect();
          if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1) errs.push(lbl + '不可见');
        }
        return errs;
      })()`,
    );
    record("首页入口 12：AI 学习路线面板（标题 / 路线图 / 下一步入口）", ai.length === 0, ai.join("；"));
  }

  // E. 今天的计划面板入口
  {
    const day = await evalJs(
      cdp,
      `(() => {
        const errs = [];
        const titleA = document.querySelector('.dp-day a.dp-t[href="#/week"]');
        const dl = document.querySelector('.dp-day .dl');
        for (const [el, lbl] of [[titleA, '计划标题链接(#/week)'], [dl, '今日时间线列表']]) {
          if (!el) { errs.push('缺少' + lbl); continue; }
          const cs = getComputedStyle(el);
          const r = el.getBoundingClientRect();
          if (cs.display === 'none' || cs.visibility === 'hidden' || r.width < 1 || r.height < 1) errs.push(lbl + '不可见');
        }
        return errs;
      })()`,
    );
    record("首页入口 13：今天的计划面板（跳 #/week 入口与时间线）", day.length === 0, day.join("；"));
  }

  // F. 可选的本机小卡（必须在切走路由前检验）
  await local?.homeCard(cdp);

  // G. 右栏小格点击跳转（健身、法语、课程；健身绝不点喝水按钮 .hg-water）
  const clickTileNav = async (name, clickSel, expectedHash, opts = {}) => {
    let ok = false, detail = "";
    try {
      await clickCenter(cdp, clickSel, opts);
      const jumped = await waitFor(cdp, `location.hash === ${JSON.stringify(expectedHash)}`, 2500);
      if (!jumped) {
        const actual = await evalJs(cdp, "location.hash");
        detail = `点击后期望跳到 ${expectedHash}，实际 ${actual}`;
      } else {
        ok = true;
      }
      await navigateAndWait(cdp, "#/", HOME_READY_EXPR);
    } catch (e) {
      ok = false; // 跳过去了但没回到首页，也不算过
      detail = e.message;
    }
    record(name, ok, detail);
  };

  await clickTileNav("首页入口 15：健身小格入口（点击跳 #/gym）", "button.dw.dw-gym .dw-t", "#/gym", { forbidSelector: ".hg-water" });
  await clickTileNav("首页入口 16：法语每日练习小格入口（点击跳 #/french）", "button.dw.dw-fr", "#/french");
  await clickTileNav("首页入口 17：课程复习小格入口（点击跳 #/review）", "button.dw.dw-course", "#/review");

  // H. 本周大事（新闻）与 AI 前沿雷达小格（新闻弹只读弹窗后关闭，绝不点「重新整理」；雷达小格点击跳 #/radar）
  const clickTileModal = async (name, tileSel) => {
    let ok = false, detail = "";
    try {
      await clickCenter(cdp, tileSel);
      const opened = await waitFor(cdp, "document.querySelector('#scrim.on .wkview h3') !== null", 2000);
      if (!opened) {
        detail = "点击后未弹出列表弹窗";
      } else {
        await clickCenter(cdp, "#modal button.x");
        await waitFor(cdp, "!document.querySelector('#scrim')?.classList.contains('on')", 1500);
        ok = true;
      }
    } catch (e) {
      detail = e.message;
    }
    record(name, ok, detail);
  };

  await clickTileModal("首页入口 18：本周大事（新闻）小格入口（弹窗可开合）", "button.dw.dw-news");

  // 12-22 合并版：每张卡用的图形都在，图上的数和接口对得上
  {
    const errs = [];
    try {
      const [route, review, stats, gym] = await Promise.all(["/api/route", "/api/review", "/api/french/stats", "/api/gym/next"].map(fetchJson));
      const ui = await evalJs(
        cdp,
        `(() => {
          const $$ = sel => [...document.querySelectorAll(sel)];
          const inside = (el, box) => { const a = el.getBoundingClientRect(), b = box.getBoundingClientRect(); return a.width > 0 && a.left >= b.left - 1 && a.right <= b.right + 1 && a.top >= b.top - 1 && a.bottom <= b.bottom + 1; };
          const stops = $$('.dp-ai .ai-net .st'), books = $$('.dw-course .cr-art rect'), left = $$('.dash .col-l > *'), news = document.querySelector('.dw-news');
          return {
            stops: stops.length, stopsIn: stops.filter(x => inside(x, x.closest('.ai-net'))).length, cur: $$('.dp-ai .st.cur').length,
            legs: $$('.ai-way :is(.done,.todo)').length, curAt: stops.findIndex(x => x.classList.contains('cur')), opt: stops.filter(x => x.matches('.opt')).length,
            names: stops.map(x => (x.querySelector('.zh') || x.querySelector('b > span') || x).textContent), allPct: document.querySelector('.ai-all b')?.textContent || '',
            books: books.length, booksOn: books.filter(x => x.classList.contains('on')).length, booksIn: books.filter(x => inside(x, x.closest('.cr-art'))).length,
            parts: $$('.dw-gym .hg-l').map(x => ({ name: x.querySelector('span')?.textContent || '', n: x.querySelector('b')?.textContent || '' })),
            gymNext: document.querySelector('.dw-gym .hg-next')?.textContent || '',
            voice: $$('.dw-fr .fr-v g').map(x => ({ n: Number(x.dataset.n), h: Math.max(...[...x.querySelectorAll('rect')].map(b => b.getBoundingClientRect().height)) })),
            newsLast: !!news && left.at(-1) === news && left.every(x => x === news || x.getBoundingClientRect().bottom <= news.getBoundingClientRect().top + 1),
          };
        })()`,
      );
      if (!route.error) {
        const ws = route.weeks, N = ws.length, names = ws.map(w => w.short || `第 ${w.n} 周`), left = w => route.steps.some(s => s.week === w.n && !(s.kind === "iv" && /-lc$/.test(s.id)) && !s.done);
        if (ui.stops !== N || ui.stopsIn !== N) errs.push(`路线该有 ${N} 站（一周一站）且都在图里，实际 ${ui.stops} 站、${ui.stopsIn} 站在图里`);
        if (ui.names.join() !== names.join()) errs.push(`站名和接口的周对不上：${ui.names.join("、")}`);
        if (ui.legs !== Math.max(0, N - 1)) errs.push(`${N} 站该有 ${N - 1} 段线，实际 ${ui.legs}`);
        const at = route.next ? ws.findIndex(w => w.n === route.next.week) : -1;
        if (ui.curAt !== at || ui.cur !== (at < 0 ? 0 : 1)) errs.push(`「下一步」该标在第 ${at + 1} 站，实际第 ${ui.curAt + 1} 站`);
        const opt = ws.filter(w => w.optional && left(w)).length;
        if (ui.opt !== opt) errs.push(`该有 ${opt} 个淡的选学站，实际 ${ui.opt}`);
        const cn = route.core_total ?? route.total, pct = `${cn ? Math.round(100 * (route.core_done ?? route.done) / cn) : 0}%`;
        if (ui.allPct !== pct) errs.push(`整条路线该写 ${pct}，实际 ${ui.allPct}`);
      }
      const total = review.reduce((a, c) => a + c.total, 0), done = review.reduce((a, c) => a + c.done, 0);
      if (ui.books !== total || ui.booksOn !== done || ui.booksIn !== total) errs.push(`书架该有 ${total} 本、${done} 本上色，实际 ${ui.books} 本、${ui.booksOn} 本上色、${ui.booksIn} 本完整在书架里`);
      if (ui.parts.length !== 6 || ui.parts.some(x => !x.name || !/^\d+(\.5)?$/.test(x.n))) errs.push(`雷达该有六个部位各带组数，实际 ${JSON.stringify(ui.parts)}`);
      const train = gym.day && (gym.coach?.mode || "train") === "train", gymName = train ? gym.days?.find(x => x.kind === gym.kind)?.name || gym.title : "";
      if (!!gym.day !== !!ui.gymNext || !ui.gymNext.includes(gymName)) errs.push(`健身卡的下一次该是「${gym.day ? gymName || gym.coach.mode : "没有"}」，和健身页一样，实际「${ui.gymNext}」`);
      const days = (stats.daily || []).slice(-7).map(d => d.fautes);
      if (days.length !== 7) errs.push(`/api/french/stats 只给了 ${days.length} 天，没法验七根声柱`);
      if (JSON.stringify(ui.voice.map(v => v.n)) !== JSON.stringify(days)) errs.push(`声柱该是 ${days.join("、")}，实际 ${ui.voice.map(v => v.n).join("、")}`);
      if (ui.voice.some(v => v.h < 1)) errs.push("有声柱画成 0 高");
      if (!ui.newsLast) errs.push("新闻不在左栏最下面");
    } catch (e) {
      errs.push(`读取首页图形异常：${e.message}`);
    }
    record("首页样子 20：路线一周一站、书架、六部位雷达、下一次练什么、七根声柱、新闻在左栏最下面", errs.length === 0, errs.join("；"));
  }

  // 首页雷达小格：显示接口 top 那一条（对不上时显示热度最高的一条），底下每个领域一个胶囊写条数
  {
    const errs = [];
    try {
      const api = await fetchJson("/api/radar/domains");
      const domains = api.domains || [];
      const listed = domains.flatMap(dom => dom.items.map(it => ({ dom, it })));
      const { dom, it: want } = listed.find(x => x.dom.id === api.top?.domain && x.it.id === api.top.id)
        || [...listed].sort((a, b) => (b.it.score ?? -1) - (a.it.score ?? -1))[0] || {};
      const tile = await evalJs(
        cdp,
        `(() => {
          const w = document.querySelector('button.dw.dw-radar');
          const t = sel => (w?.querySelector(sel)?.textContent || '').trim();
          const r = w?.getBoundingClientRect();
          return {
            text: w?.innerText || '',
            all: w?.textContent || '', // 翻译后中文原文藏在里面，innerText 读不到
            id: w?.querySelector('[data-top]')?.dataset.top || '',
            title: t('.rd-h-zh'), dom: t('.rd-h-dom'), stat: t('.rd-h-stat'), label: w?.querySelector('.rd-h-stat')?.getAttribute('aria-label') || '',
            bars: [...(w?.querySelectorAll('.rd-h-bar') || [])].map(b => ({ short: (b.querySelector('.rd-h-s')?.textContent || '').trim(), text: (b.querySelector('i')?.textContent || '').trim() })),
            over: w ? w.scrollHeight - w.clientHeight : 0,
            box: r ? Math.round(r.width) + '×' + Math.round(r.height) : '',
          };
        })()`,
      );
      if (tile.bars.length !== domains.length) errs.push(`条数胶囊期望 ${domains.length} 个，实际 ${tile.bars.length} 个`);
      domains.forEach((d, i) => {
        const b = tile.bars[i];
        if (b && b.text !== String(d.items.length)) errs.push(`第 ${i + 1} 个胶囊该写 ${d.items.length}，实际「${b.text}」`);
        if (b && b.short !== RADAR_SHORT[d.id]) errs.push(`第 ${i + 1} 个胶囊期望简称「${RADAR_SHORT[d.id]}」，实际「${b.short}」`);
      });
      if (want) {
        if (tile.id !== want.id) errs.push(`小格显示「${tile.id}」，期望「${want.id}」`);
        if (tile.title !== radarTitle(want)) errs.push(`小格标题「${tile.title}」，期望「${radarTitle(want)}」`);
        if (!tile.dom.includes(RADAR_SHORT[dom.id])) errs.push(`小格缺少领域简称「${RADAR_SHORT[dom.id]}」（实际「${tile.dom}」）`);
        if (!tile.label.includes(RADAR_LABEL[want.metric.kind])) errs.push(`小格数字标签期望「${RADAR_LABEL[want.metric.kind]}」，实际「${tile.label}」`);
        if (want.metric.estimated !== tile.stat.includes("约")) errs.push(`估的数要带「约」、实数不带，实际「${tile.stat}」`);
      } else if (!tile.all.includes("今天各领域都没有够格的")) {
        errs.push(`一条都没有时小格要说明今天没有够格的，实际「${tile.text.slice(0, 60)}」`);
      }
      if (/null|undefined|NaN/.test(tile.text)) errs.push(`小格出现坏字：「${tile.text.slice(0, 80)}」`);
      if (tile.over > 1) errs.push(`小格内容撑出 ${tile.over}px（${tile.box}）`);
      if (want) {
        await cdp.send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
        await sleep(400);
        const m = await evalJs(
          cdp,
          `(() => {
            const w = document.querySelector('button.dw.dw-radar'), q = s => w.querySelector(s);
            const dom = q('.rd-h-dom'), zh = q('.rd-h-zh'), box = dom.getBoundingClientRect(), range = document.createRange();
            const seen = [...dom.childNodes].filter(n => { // 整段都在框里才算看得到
              range.selectNodeContents(n);
              const r = range.getBoundingClientRect(), mid = (r.top + r.bottom) / 2;
              return r.right <= box.right + 1 && mid > box.top && mid < box.bottom;
            }).map(n => n.textContent).join('').trim();
            const line = parseFloat(getComputedStyle(zh).lineHeight);
            return {
              seen, domCut: dom.scrollWidth - dom.clientWidth, zhCut: zh.scrollHeight - zh.clientHeight, lines: Math.round(zh.clientHeight / line), line,
              free: q('.rd-h-bars').getBoundingClientRect().top - q('.rd-h-top').getBoundingClientRect().bottom, over: w.scrollHeight - w.clientHeight,
            };
          })()`,
        );
        const short = RADAR_SHORT[dom.id];
        if (m.domCut > 0 || ![short, tile.dom].includes(m.seen)) errs.push(`手机 390×844 领域名被截断：完整露出的只有「${m.seen}」，超出 ${m.domCut}px`);
        if (m.zhCut > 1 && m.lines < 3 && m.free >= m.line) errs.push(`手机 390×844 标题只给 ${m.lines} 行就截断，下面还空着 ${Math.round(m.free)}px`);
        if (m.over > 1) errs.push(`手机 390×844 小格内容撑出 ${m.over}px`);
      }
    } catch (e) {
      errs.push(`读取或比对首页雷达小格异常：${e.message}`);
    } finally {
      await cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await sleep(200);
    }
    record("首页入口 19a：AI 前沿雷达小格显示接口 top，带每个领域的条数", errs.length === 0, errs.join("；"));
  }

  await clickTileNav("首页入口 19：AI 前沿雷达小格入口（点击跳 #/radar）", "button.dw.dw-radar", "#/radar");
  await runHomeFaults(cdp);
}

// 接口出错时首页说不说真话：在页面里换掉 fetch 的返回（纯中文界面，好对字），null = 503，其余当 200 的内容
const HOME_CARDS = { 今天的计划: ".dp-day", "AI 路线": ".dp-ai", 健身: ".dw-gym", 法语: ".dw-fr", 课程: ".dw-course", 新闻: ".dw-news", 前沿雷达: ".dw-radar" };
async function runHomeFaults(cdp) {
  const RETRY = "，稍后会自动再试";
  const withFakes = async (fakes, fn) => {
    const { identifier } = await cdp.send("Page.addScriptToEvaluateOnNewDocument", {
      source: `(() => {
        if (location.protocol === 'about:') return;
        window.__fakes = ${JSON.stringify(fakes)}; window.__errs = 0; window.__busy = 0; window.__last = 0;
        const real = window.fetch.bind(window), err = console.error;
        console.error = (...xs) => { window.__errs++; err(...xs); };
        window.fetch = (u, o) => { const p = new URL(u, location.href).pathname; return p in __fakes ? Promise.resolve(new Response(JSON.stringify(__fakes[p] ?? {}), { status: __fakes[p] === null ? 503 : 200, headers: { 'content-type': 'application/json' } })) : (__busy++, real(u, o).finally(() => { __busy--; __last = performance.now(); })); };
      })()`,
    });
    try {
      await navigateAndWait(cdp, "#/", null);
      await waitFor(cdp, "!!document.querySelector('#app .dash:not(.wait), #app > .note')");
      await waitFor(cdp, "window.__busy === 0 && performance.now() - window.__last > 300"); // 请求都回来、画完了再看
      return await fn();
    } finally {
      await cdp.send("Page.removeScriptToEvaluateOnNewDocument", { identifier });
    }
  };
  const cards = () => evalJs(cdp, `({ page: (document.querySelector('#app')?.textContent || '').slice(0, 60), errs: window.__errs, text: Object.fromEntries(Object.entries(${JSON.stringify(HOME_CARDS)}).map(([k, s]) => [k, document.querySelector('.dash ' + s)?.textContent ?? null])) })`);
  const onlyBad = (s, bad, says, when) => {
    const gone = Object.keys(s.text).filter(k => s.text[k] === null);
    if (gone.length) return [`${when}：${gone.join("、")} 不见了，整页是「${s.page}」`];
    const errs = Object.keys(s.text).filter(k => k !== bad && s.text[k].includes("读不到")).map(k => `${when}：${k}也跟着写了读不到`);
    if (bad && !s.text[bad].includes(says + RETRY)) errs.push(`${when}：${bad}该写「${says + RETRY}」，实际「${s.text[bad].slice(0, 60)}」`);
    return errs;
  };

  // 1. 回 200 但内容是 {}：只有那张卡说读不到；进页时、数据变了重画时都一样，好了能画回来
  {
    const errs = [];
    for (const [path, bad, says, kind] of [
      ["/api/french/stats", "法语", "读不到纠错本"], ["/api/french/today", "法语", "读不到纠错本"], ["/api/review", "课程", "读不到复习清单", "review"], ["/api/route", "AI 路线", "读不到学习路线", "map"],
      ["/api/today", "今天的计划", "读不到今天的日程"], ["/api/weekly", "新闻", "读不到本周 AI 动态", "weekly"], ["/api/radar/domains", "前沿雷达", "读不到前沿雷达", "radar"], ["/api/log", null],
    ]) {
      try {
        errs.push(...await withFakes({ [path]: {} }, async () => {
          const first = await cards(), out = onlyBad(first, bad, says, `${path} 回 {}`);
          if (!out.length && !first.errs) out.push(`${path} 回 {}：控制台里没有报错，被悄悄吞掉了`);
          if (out.length || !kind) return out;
          const fire = async fakes => { await evalJs(cdp, `window.__fakes = ${JSON.stringify(fakes)}; dispatchEvent(new CustomEvent('live', { detail: '${kind}' }))`); await sleep(50); await waitFor(cdp, "window.__busy === 0 && performance.now() - window.__last > 300"); return cards(); };
          const back = await fire({});
          if (back.text[bad]?.includes("读不到")) out.push(`${path} 好了以后，${bad}没画回来`);
          return [...out, ...onlyBad(await fire({ [path]: {} }), bad, says, `${path} 重画时回 {}`)];
        }));
      } catch (e) {
        errs.push(`${path}：${e.message}`);
      }
    }
    record("首页出错 21：一个接口回 {}，只有那张卡写读不到，其余卡照常", errs.length === 0, errs.join("；"));
  }

  // 2. 训练量读不到写「—」，真的是 0 才写 0
  {
    const errs = [];
    try {
      const zero = Object.fromEntries(Object.keys(await fetchJson("/api/gym/volume")).map(k => [k, 0]));
      for (const [when, body, want, label] of [["训练量 503", null, "—", "读不到近 4 周训练量"], ["训练量回 {}", {}, "—", "读不到近 4 周训练量"], ["训练量真的是 0", zero, "0", "胸 0 · 背 0"]]) {
        const ui = await withFakes({ "/api/gym/volume": body }, () => evalJs(cdp, `({ n: [...document.querySelectorAll('.dw-gym .hg-l')].map(x => x.querySelector('span').textContent + x.querySelector('b').textContent), area: document.querySelectorAll('.dw-gym .hg-area,.dw-gym .hg-pt').length, label: document.querySelector('.dw-gym .hg-rad')?.getAttribute('aria-label') || '' })`));
        const names = ["胸", "背", "肩", "手臂", "腹", "腿"].map(x => x + want);
        if (ui.n.join() !== names.join()) errs.push(`${when}：该写 ${names.join("、")}，实际 ${ui.n.join("、")}`);
        if (ui.area) errs.push(`${when}：还画了多边形`);
        if (!ui.label.startsWith(label)) errs.push(`${when}：读屏文字该是「${label}」，实际「${ui.label}」`);
      }
    } catch (e) {
      errs.push(e.message);
    }
    record("首页出错 22：训练量读不到时六个部位写「—」，真的是 0 才写 0", errs.length === 0, errs.join("；"));
  }

  // 3. 法语卡：不知道就不说；只有真做完了才写做完了
  {
    const errs = [];
    try {
      const real = await fetchJson("/api/french/stats"), rule = { regle: "x", fr: "Exemple", zh: "例子", en: "Example", total: 3 };
      const stats = rules => ({ ...real, stats: { ...real.stats, rules } }), day = done => ({ cards: [], minutes: 0, done, spoke: 0 });
      for (const [when, today, rules, k, meta, spoke] of [
        ["今天的卡片 503", null, [rule], "— 张卡片要练", "", ""],
        ["一张卡片都没有", day(0), [], "还没有练习卡片", "", "还没开口说法语"],
        ["有规则、今天没有到期的", day(0), [rule], "今天没有要练的卡片", "", "还没开口说法语"],
        ["今天的做完了", day(3), [rule], "今天做完了", "练完了", "还没开口说法语"],
      ]) {
        const ui = await withFakes({ "/api/french/today": today, "/api/french/stats": stats(rules) }, () => evalJs(cdp, `(() => { const t = s => document.querySelector('.dw-fr ' + s)?.textContent || ''; return { k: t('.fr-k'), meta: t('.dw-m'), spoke: t('.fr-spoke') }; })()`));
        for (const [name, got, want] of [["正文", ui.k, k], ["右上角", ui.meta, meta], ["开口那行", ui.spoke, spoke]]) if (got !== want) errs.push(`${when}：${name}该写「${want}」，实际「${got}」`);
      }
    } catch (e) {
      errs.push(e.message);
    }
    record("首页出错 23：法语卡只在真做完时写做完了，读不到不说「还没开口」", errs.length === 0, errs.join("；"));
  }
}

const RADAR_SHORT = { ai_product: "AI", creator: "自媒体", learning: "学习", pkm: "知识", workbench: "工程", ui_design: "UI", quant: "量化" };
const RADAR_LABEL = { stars_week: "本周涨星", stars_today: "今日涨星", likes: "X 点赞" };
const radarTitle = it => (it.one_liner || "").trim() || it.title.trim();

async function runRadarChecks(cdp) {
  let domains = null;
  let api = null;
  try {
    api = await fetchJson("/api/radar/domains");
    domains = api.domains;
  } catch (e) {
    record("雷达页预检：读取 /api/radar/domains 接口", false, e.message);
    return;
  }
  const full = domains.filter(d => d.items.length > 0);
  const lead = full[0]?.items[0] || null; // 第一个有内容的领域的头条
  const leadTotal = full[0]?.items.length || 0;
  const LEAD = lead ? `#app .rx .r-lead[data-open="${lead.id}"]` : "#app .rx .r-lead";
  const idsOf = d => d.items.map(it => it.id);
  muteReadMarks(domains.flatMap(idsOf));

  // 页面文字里不许出现的东西，加上标签和「中文待补」对不对得上接口
  const textErrs = (text, items) => {
    const errs = [];
    for (const bad of ["null", "undefined", "NaN", "质量分", "已完成筛选评分与中文提炼", "𝕏"]) {
      if (new RegExp(`(^|[^A-Za-z])${bad}([^A-Za-z]|$)`).test(text)) errs.push(`页面出现「${bad}」`);
    }
    for (const [kind, label] of Object.entries(RADAR_LABEL)) {
      const has = items.some(it => it.metric?.kind === kind);
      if (!has && text.includes(label)) errs.push(`没有 ${kind} 的条目却写了「${label}」`);
    }
    const want = items.filter(it => !(it.one_liner || "").trim()).length;
    const got = text.split("中文待补").length - 1;
    if (want !== got) errs.push(`「中文待补」期望 ${want} 处，实际 ${got} 处`);
    return errs;
  };

  await navigateAndWait(cdp, "#/radar", null);
  await waitFor(cdp, "!!document.querySelector('#app .rx .r-ov[data-state=\"ready\"]')", 3500);
  await sleep(250);

  const info = await evalJs(
    cdp,
    `(() => {
      const rx = document.querySelector('#app .rx');
      const rail = document.querySelector('#rail a.rl-radar[href="#/radar"]');
      const rr = rail?.getBoundingClientRect();
      const txt = (el, sel) => (el.querySelector(sel)?.textContent || '').trim();
      return {
        hash: location.hash,
        hasRx: !!rx,
        rxHasFit: !!rx && rx.classList.contains('fit'),
        railVis: !!rr && rr.width > 0 && rr.height > 0 && getComputedStyle(rail).visibility !== 'hidden',
        hasReader: !!document.querySelector('#app .rx dialog.r-reader'),
        hasOld: !!document.querySelector('#app .rx [data-tab], #app .rx .r-front, #app .rx .r-aside, #app .rx .r-table-card, #app .rx .r-drawer'),
        text: rx?.innerText || '',
        cards: [...document.querySelectorAll('#app .rx .r-dom')].map(c => ({
          id: c.dataset.dom, name: txt(c, 'h2'), all: txt(c, '.r-dom-all'), href: c.querySelector('a.r-dom-all')?.getAttribute('href') || '',
          icon: !!c.querySelector('.r-dom-hd svg'), lead: c.querySelector('.r-lead')?.dataset.open || null,
          leadZh: txt(c, '.r-lead-zh'), rows: [...c.querySelectorAll('.r-li')].map(l => ({ id: l.dataset.open, zh: txt(l, '.r-li-zh'), thumb: !!l.querySelector('.r-li-th'), num: txt(l, '.r-minl') })),
          text: c.innerText,
        })),
      };
    })()`,
  );

  record(
    "雷达页 1：#/radar 能打开且左侧工具栏有雷达入口",
    info.hasRx && info.hash === "#/radar" && info.railVis,
    [
      !info.hasRx && "未渲染 #app .rx",
      info.hash !== "#/radar" && `路由为 ${info.hash}`,
      !info.railVis && "左侧工具栏缺少可见的 #rail a.rl-radar[href=\"#/radar\"]",
    ].filter(Boolean).join("；"),
  );

  {
    const errs = [];
    if (info.cards.map(c => c.id).join() !== domains.map(d => d.id).join()) errs.push(`领域卡期望 [${domains.map(d => d.id)}]，实际 [${info.cards.map(c => c.id)}]`);
    else domains.forEach((d, i) => {
      const c = info.cards[i];
      const n = d.items.length;
      if (c.name !== d.name) errs.push(`第 ${i + 1} 张领域名期望「${d.name}」，实际「${c.name}」`);
      if (!c.icon) errs.push(`${d.name} 缺图标`);
      if (!c.all.startsWith(`${n} 条`)) errs.push(`${d.name} 条数期望「${n} 条」，实际「${c.all}」`);
      if (c.href !== `#/radar?d=${d.id}`) errs.push(`${d.name} 的「全部」指向 ${c.href}`);
      if ([c.lead, ...c.rows.map(r => r.id)].filter(Boolean).join() !== idsOf(d).join()) errs.push(`${d.name} 的条目或顺序和接口不一样`);
      if (n && c.leadZh !== radarTitle(d.items[0])) errs.push(`${d.name} 头条文案「${c.leadZh.slice(0, 30)}」不对`);
      c.rows.forEach((r, k) => {
        const it = d.items[k + 1];
        if (!it) return;
        if (r.zh !== radarTitle(it)) errs.push(`${d.name} 第 ${k + 2} 条文案「${r.zh.slice(0, 30)}」不对`);
        if (!r.thumb) errs.push(`${d.name} 第 ${k + 2} 条没有缩略图`);
        if (Boolean(it.metric.estimated) !== r.num.includes("约")) errs.push(`${d.name} 第 ${k + 2} 条的「约」不对（${r.num}）`);
      });
      const none = c.text.split("今天没有够格的").length - 1;
      if (n === 0 && none !== (!d.note || d.note.includes("今天没有够格的") ? 1 : 0)) errs.push(`${d.name} 0 条，「今天没有够格的」出现 ${none} 次`);
      if (d.note && !c.text.replace(/\s/g, "").includes(d.note.replace(/\s/g, ""))) errs.push(`${d.name} 没写出领域说明「${d.note}」`);
    });
    record(`雷达页 2：总览 ${domains.length} 张领域卡，顺序、条数、条目照接口`, errs.length === 0, errs.slice(0, 6).join("；"));
  }

  record(
    "雷达页 3：允许整页自然滚动，阅读层在，旧的三档切换和旧版式都没了",
    !info.rxHasFit && info.hasReader && !info.hasOld,
    [
      info.rxHasFit && ".rx 仍带 .fit 锁死一屏高",
      !info.hasReader && "缺少居中阅读层 dialog.r-reader",
      info.hasOld && "仍残留旧的三档切换 / 杂志头版 / X 栏",
    ].filter(Boolean).join("；"),
  );

  {
    const errs = textErrs(info.text, domains.flatMap(d => d.items));
    record("雷达页 4：标签按接口写，没有坏字和写死的不实文案，没中文的都标「中文待补」", errs.length === 0, errs.join("；"));
  }

  // 4a. 单领域页：从最下面一张卡点「全部」进去，后退回到原来的滚动位置
  {
    const errs = [];
    const d = full[full.length - 1] || domains[domains.length - 1];
    const readPage = `(() => {
      const rx = document.querySelector('#app .rx');
      return {
        tabs: [...document.querySelectorAll('#app .rx .r-tab')].map(t => t.dataset.dom),
        on: document.querySelector('#app .rx .r-tab[aria-current="page"]')?.dataset.dom || '',
        hero: document.querySelector('#app .rx .r-dhero')?.dataset.open || null,
        cards: [...document.querySelectorAll('#app .rx .r-dcard')].map(c => c.dataset.open),
        stage: document.querySelector('#app .rx .r-stage')?.innerText || '',
        text: rx?.innerText || '',
      };
    })()`;
    try {
      const sel = `#app .rx .r-dom[data-dom="${d.id}"] .r-dom-all`;
      await evalJs(cdp, `document.querySelector(${JSON.stringify(sel)})?.scrollIntoView({ block: 'center' })`);
      await sleep(120);
      const y0 = await evalJs(cdp, "Math.round(scrollY)");
      await clickCenter(cdp, sel);
      const ready = await waitFor(cdp, "!!document.querySelector('#app .rx .r-stage[data-state=\"ready\"]')", 3000);
      if (!ready) errs.push("点「全部 ›」没有打开单领域页");
      else {
        const hash = await evalJs(cdp, "location.hash");
        if (hash !== `#/radar?d=${d.id}`) errs.push(`地址期望 #/radar?d=${d.id}，实际 ${hash}`);
        const pg = await evalJs(cdp, readPage);
        if (pg.tabs.join() !== domains.map(x => x.id).join()) errs.push(`页签期望 [${domains.map(x => x.id)}]，实际 [${pg.tabs}]`);
        if (pg.on !== d.id) errs.push(`选中的页签是「${pg.on}」，期望「${d.id}」`);
        if ([pg.hero, ...pg.cards].filter(Boolean).join() !== idsOf(d).join()) errs.push("单领域页的条目或顺序和接口不一样");
        errs.push(...textErrs(pg.text, d.items));
        for (const z of domains.filter(x => x.items.length === 0)) {
          await clickCenter(cdp, `#app .rx .r-tab[data-dom="${z.id}"]`);
          await waitFor(cdp, `document.querySelector('#app .rx .r-tab[aria-current="page"]')?.dataset.dom === '${z.id}'`, 1500);
          const zp = await evalJs(cdp, readPage);
          const none = zp.stage.split("今天没有够格的").length - 1;
          if (zp.hero || zp.cards.length) errs.push(`${z.name} 0 条，页面却塞了别的条目`);
          if (none !== (!z.note || z.note.includes("今天没有够格的") ? 1 : 0)) errs.push(`${z.name} 单领域页「今天没有够格的」出现 ${none} 次`);
        }
        await evalJs(cdp, "history.back()");
        const back = await waitFor(cdp, "location.hash === '#/radar' && !!document.querySelector('#app .rx .r-ov[data-state=\"ready\"]')", 3000);
        await sleep(200);
        const y1 = await evalJs(cdp, "Math.round(scrollY)");
        if (!back) errs.push("后退没有回到总览");
        else if (Math.abs(y1 - y0) > 4) errs.push(`后退后滚动位置 ${y1}，原来是 ${y0}`);
      }
      for (const bad of ["nope", "constructor"]) {
        await evalJs(cdp, `location.hash = '#/radar?d=${bad}'`);
        const home = await waitFor(cdp, "location.hash === '#/radar' && !!document.querySelector('#app .rx .r-ov[data-state=\"ready\"]')", 3000);
        if (!home) errs.push(`d=${bad} 没有回总览（${await evalJs(cdp, "location.hash")}）`);
      }
    } catch (e) {
      errs.push(`单领域页检查异常：${e.message}`);
    }
    record("雷达页 4a：「全部 ›」进单领域页，页签、条目照接口，后退回原滚动位置，d 写错回总览", errs.length === 0, errs.join("；"));
    await navigateAndWait(cdp, "#/radar", null);
    await waitFor(cdp, "!!document.querySelector('#app .rx .r-ov[data-state=\"ready\"]')", 3000);
  }

  // 5. 电脑端居中阅读层：居中展示 + 在本领域里上一条 / 下一条切换 + 关闭焦点回原卡
  if (lead) {
    const errs = [];
    try {
      await clickCenter(cdp, LEAD);
      const opened = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
      if (!opened) {
        errs.push("点击领域头条后未打开 dialog.r-reader");
      } else {
        await sleep(150);
        const rd = await evalJs(
          cdp,
          `(() => {
            const dlg = document.querySelector('#app .rx dialog.r-reader');
            const sheet = dlg?.querySelector('.r-rd-sheet');
            const sr = sheet?.getBoundingClientRect();
            const prev = dlg?.querySelector('#rPrevDesk');
            const next = dlg?.querySelector('#rNextDesk');
            const pos = (dlg?.querySelector('#rRdPos')?.textContent || '').trim();
            const centerDiff = sr ? Math.abs((sr.left + sr.right) / 2 - innerWidth / 2) : 9999;
            return {
              hasSheet: !!sheet,
              sheetW: sr ? Math.round(sr.width) : 0,
              centerDiff: Math.round(centerDiff),
              prevDisabled: prev ? prev.disabled : null,
              nextDisabled: next ? next.disabled : null,
              pos,
              kpi: (dlg?.querySelector('.r-kpi-grid')?.innerText || '').replace(/\\s+/g, ' '),
              text: dlg?.innerText || '',
            };
          })()`,
        );
        if (!rd.kpi.includes(RADAR_LABEL[lead.metric.kind]) || !rd.kpi.includes("热度") || !rd.kpi.includes(RADAR_SHORT[full[0].id])) errs.push(`三格数不对：「${rd.kpi}」`);
        if (/undefined|\bnull\b|NaN|质量分/.test(rd.text)) errs.push("阅读层出现坏字或「质量分」");
        if (!rd.hasSheet) errs.push("阅读层缺少 .r-rd-sheet");
        if (rd.centerDiff > 40) errs.push(`阅读层未居中（中心偏移 ${rd.centerDiff}px）`);
        if (rd.sheetW < 640 || rd.sheetW > 900) errs.push(`阅读层宽度异常（${rd.sheetW}px，期望约 720–820px）`);
        if (rd.prevDisabled !== true) errs.push("第 1 条时上一条按钮应禁用");
        if (leadTotal > 1 && rd.nextDisabled !== false) errs.push("第 1 条时下一条按钮应可用");
        if (!rd.pos.includes(`第 1 / ${leadTotal} 条`)) errs.push(`位置文案期望含「第 1 / ${leadTotal} 条」，实际「${rd.pos}」`);

        let steppedId = null;
        if (leadTotal > 1 && rd.nextDisabled === false) {
          steppedId = full[0].items[1].id;
          await clickCenter(cdp, "#rNextDesk");
          await waitFor(cdp, `(document.querySelector('#rRdPos')?.textContent || '').includes('第 2 / ${leadTotal} 条')`, 1500);
          const pos2 = await evalJs(cdp, "(document.querySelector('#rRdPos')?.textContent || '').trim()");
          if (!pos2.includes(`第 2 / ${leadTotal} 条`)) errs.push(`点下一条后位置未更新（实际「${pos2}」）`);
        }

        await clickCenter(cdp, "#rClose");
        const closed = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === false", 1500);
        if (!closed) errs.push("点关闭按钮后阅读层未关闭");
        else if (steppedId) {
          const focusedId = await evalJs(cdp, "document.activeElement?.dataset?.open || null");
          if (focusedId !== steppedId) errs.push(`关闭后焦点未回到当前所看卡片（期望 ${steppedId}，实际 ${focusedId}）`);
        }

        // 键盘和背景：→ ← 翻条，Esc 关，点纸外面关，浏览器后退也关；每次关完焦点都在
        const isOpen = want => waitFor(cdp, `document.querySelector('#app .rx dialog.r-reader')?.open === ${want}`, 1500);
        const press = async (key, code) => {
          for (const type of ["rawKeyDown", "keyUp"]) await cdp.send("Input.dispatchKeyEvent", { type, key, code: key, windowsVirtualKeyCode: code });
        };
        const at = n => waitFor(cdp, `(document.querySelector('#rRdPos')?.textContent || '').includes('第 ${n} / ${leadTotal} 条')`, 1500);
        for (const [how, close] of [
          ["Esc", () => press("Escape", 27)],
          ["点背景", async () => { for (const type of ["mousePressed", "mouseReleased"]) await cdp.send("Input.dispatchMouseEvent", { type, x: 30, y: 450, button: "left", clickCount: 1 }); }],
          ["后退键", () => evalJs(cdp, "history.back()")],
        ]) {
          await clickCenter(cdp, LEAD);
          if (!(await isOpen(true))) { errs.push(`试「${how}」时阅读层没打开`); continue; }
          if (how === "Esc" && leadTotal > 1) {
            await press("ArrowRight", 39);
            if (!(await at(2))) errs.push("按 → 没有翻到第 2 条");
            await press("ArrowLeft", 37);
            if (!(await at(1))) errs.push("按 ← 没有翻回第 1 条");
          }
          await close();
          if (!(await isOpen(false))) { errs.push(`「${how}」没有关掉阅读层`); continue; }
          await sleep(120);
          const after = await evalJs(cdp, "({ hash: location.hash, focus: document.activeElement?.dataset?.open || null })");
          if (after.hash !== "#/radar") errs.push(`「${how}」关掉后地址是 ${after.hash}`);
          if (after.focus !== lead.id) errs.push(`「${how}」关掉后焦点没回原卡（${after.focus}）`);
        }
      }
    } catch (e) {
      errs.push(`电脑居中阅读层检查异常：${e.message}`);
    }
    record("雷达页 5：电脑端居中阅读层含上一条 / 下一条（只在本领域里走），翻条后关闭焦点回当前卡", errs.length === 0, errs.join("；"));
  }

  // 6. 手机端（390×844）：7 张领域卡单列往下排 + 全屏阅读页
  {
    const errs = [];
    try {
      await cdp.send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
      await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: true });
      await sleep(250);
      const mob = await evalJs(
        cdp,
        `(() => {
          const cards = [...document.querySelectorAll('#app .rx .r-dom')].map(c => c.getBoundingClientRect());
          return { n: cards.length, oneCol: cards.every((r, i) => !i || r.top >= cards[i - 1].bottom - 1), over: document.documentElement.scrollWidth - 390 }; // 不用 innerWidth：内容撑宽时它会跟着变大
        })()`,
      );
      if (mob.n !== domains.length) errs.push(`手机端领域卡期望 ${domains.length} 张，实际 ${mob.n}`);
      if (!mob.oneCol) errs.push("手机端领域卡没有排成一列");
      if (mob.over > 1) errs.push(`手机端横向撑出 ${mob.over}px`);
      if (lead) {
        await clickCenter(cdp, LEAD);
        const opened = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
        if (!opened) {
          errs.push("手机端点击领域头条未打开全屏阅读页");
        } else {
          await sleep(150);
          const mrd = await evalJs(
            cdp,
            `(() => {
              const dlg = document.querySelector('#app .rx dialog.r-reader');
              const r = dlg?.getBoundingClientRect();
              const back = dlg?.querySelector('#rBack');
              const prev = dlg?.querySelector('#rPrevMob');
              const next = dlg?.querySelector('#rNextMob');
              const vis = el => { if (!el) return false; const c = getComputedStyle(el); const b = el.getBoundingClientRect(); return c.display !== 'none' && b.width > 0 && b.height > 0; };
              return {
                fullW: r ? Math.round(r.width) : 0,
                fullH: r ? Math.round(r.height) : 0,
                backVis: vis(back),
                prevVis: vis(prev),
                nextVis: vis(next),
              };
            })()`,
          );
          if (mrd.fullW < 380 || mrd.fullH < 800) errs.push(`手机阅读页未全屏（${mrd.fullW}×${mrd.fullH}）`);
          if (!mrd.backVis) errs.push("手机阅读页顶部缺少返回按钮 #rBack");
          if (!mrd.prevVis || !mrd.nextVis) errs.push("手机阅读页底部缺少上一条/下一条按钮");
          await clickCenter(cdp, "#rBack");
          const closedMob = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === false", 1500);
          if (!closedMob) errs.push("手机端点击返回后阅读层未关闭");
        }
      }
    } catch (e) {
      errs.push(`手机端检查异常：${e.message}`);
    } finally {
      await cdp.send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
      await cdp.send("Emulation.setTouchEmulationEnabled", { enabled: false });
      await sleep(120);
    }
    record("雷达页 6：手机端领域卡排成一列，阅读页全屏带顶部返回与底部翻条", errs.length === 0, errs.join("；"));
  }

  // 7. 关闭竞态：关闭后同一帧触发 resize，阅读层不得自己重新打开
  if (lead) {
    const errs = [];
    try {
      await navigateAndWait(cdp, "#/radar", null);
      await waitFor(cdp, "!!document.querySelector('#app .rx .r-lead')", 3000);
      await clickCenter(cdp, LEAD);
      const opened = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
      if (!opened) {
        errs.push("前置打开阅读层失败");
      } else {
        await evalJs(
          cdp,
          `(() => {
            document.querySelector('#rClose')?.click();
            window.dispatchEvent(new Event('resize'));
          })()`,
        );
        await sleep(200);
        const stillOpen = await evalJs(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true");
        if (stillOpen) errs.push("关闭后立即触发 resize，阅读层重新打开了（关闭竞态）");
      }
    } catch (e) {
      errs.push(`关闭竞态检查异常：${e.message}`);
    }
    record("雷达页 7：关闭阅读层后立即 resize 不会重新打开（无关闭竞态）", errs.length === 0, errs.join("；"));
  }

  // 7a. 关掉后马上点开另一条：新的留着，只占一层历史；关掉后按前进，原来那条重新打开
  if (leadTotal > 1) {
    const errs = [];
    try {
      const at = "({ open: document.querySelector('#app .rx dialog.r-reader')?.open === true, id: history.state?.radarModal ? history.state.radarOpen : null, hash: location.hash })";
      const [a, b] = idsOf(full[0]);
      const open = id => `document.querySelector('#app .rx [data-open="${id}"]').click();`;
      await navigateAndWait(cdp, "#/radar", null);
      await waitFor(cdp, "!!document.querySelector('#app .rx .r-lead')", 3000);
      await evalJs(cdp, `${open(a)} void 0`);
      await sleep(200);
      await evalJs(cdp, `document.querySelector('#rClose').click(); ${open(b)} void 0`);
      await sleep(300);
      const s1 = await evalJs(cdp, at);
      if (!s1.open || s1.id !== b) errs.push(`关掉马上点开另一条，没留住（${JSON.stringify(s1)}）`);
      await evalJs(cdp, "document.querySelector('#rClose')?.click()");
      await sleep(250);
      const s2 = await evalJs(cdp, at);
      if (s2.open || s2.id || s2.hash !== "#/radar") errs.push(`再关一次后不对（${JSON.stringify(s2)}）`);
      await evalJs(cdp, "history.forward()");
      await sleep(300);
      const s3 = await evalJs(cdp, at);
      if (!s3.open || s3.id !== b) errs.push(`前进没有重新打开那一条（${JSON.stringify(s3)}）`);
      await evalJs(cdp, "history.back()");
      await sleep(250);
      const s4 = await evalJs(cdp, at);
      if (s4.open || s4.hash !== "#/radar") errs.push(`前进后再后退一次没关掉（${JSON.stringify(s4)}）`);
    } catch (e) {
      errs.push(`连续开关检查异常：${e.message}`);
    }
    record("雷达页 7a：关掉马上点开另一条能留住，前进重新打开，都是后退一次就关", errs.length === 0, errs.join("；"));
  }

  // 8. 深链关闭后从列表再点开，浏览器后退只关阅读层、留在雷达页
  if (lead) {
    const errs = [];
    try {
      const firstId = lead.id;
      await navigateAndWait(cdp, "#/", null);
      await sleep(150);
      await evalJs(cdp, `location.hash = ${JSON.stringify(`#/radar/${firstId}`)}`);
      const openedDeep = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 3000);
      if (!openedDeep) {
        errs.push(`深链 #/radar/${firstId} 未打开阅读层`);
      } else {
        await clickCenter(cdp, "#rClose");
        const closedDeep = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === false", 1500);
        if (!closedDeep) errs.push("深链阅读层点关闭未关闭");
        await sleep(150);
        await clickCenter(cdp, LEAD);
        const reopened = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
        if (!reopened) {
          errs.push("关闭深链后从列表再点开失败");
        } else {
          await evalJs(cdp, "history.back()");
          await sleep(250);
          const afterBack = await evalJs(
            cdp,
            "({ hash: location.hash, open: document.querySelector('#app .rx dialog.r-reader')?.open === true })",
          );
          if (afterBack.open) errs.push("深链后再打开，按后退阅读层未关闭");
          if (afterBack.hash !== "#/radar") errs.push(`深链后再打开，按后退离开了雷达页（hash=${afterBack.hash}）`);
        }
      }
    } catch (e) {
      errs.push(`深链后退检查异常：${e.message}`);
    }
    record("雷达页 8：深链关闭后再从列表打开，后退只关阅读层并留在 #/radar", errs.length === 0, errs.join("；"));
  }

  // 9. 阅读层开着时从左栏切去别页，返回雷达页后再按一次后退直接回主页（不留多余历史）
  if (lead) {
    const errs = [];
    try {
      await navigateAndWait(cdp, "#/", null);
      await sleep(120);
      await evalJs(cdp, "location.hash = '#/radar'");
      await waitFor(cdp, "!!document.querySelector('#app .rx .r-lead')", 3000);
      await clickCenter(cdp, LEAD);
      const opened = await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
      if (!opened) {
        errs.push("前置打开阅读层失败");
      } else {
        await evalJs(cdp, "document.querySelector('#rail a[href=\"#/french\"]')?.click()");
        const leftOk = await waitFor(cdp, "location.hash === '#/french'", 2000);
        if (!leftOk) {
          errs.push("从左栏切到 #/french 失败");
        } else {
          await sleep(150);
          await evalJs(cdp, "history.back()");
          const backToRadar = await waitFor(cdp, "location.hash === '#/radar'", 2000);
          if (!backToRadar) {
            errs.push(`从 #/french 后退未回到 #/radar（hash=${await evalJs(cdp, "location.hash")}）`);
          } else {
            await sleep(200);
            await evalJs(cdp, "history.back()");
            const backToHome = await waitFor(cdp, "location.hash === '#/'", 2000);
            if (!backToHome) {
              errs.push(`回雷达页后再按一次后退未回 #/（残留多余历史，hash=${await evalJs(cdp, "location.hash")}）`);
            }
          }
        }
      }
    } catch (e) {
      errs.push(`离页历史检查异常：${e.message}`);
    }
    record("雷达页 9：阅读层开着时从左栏跳走，返回后不留多余历史", errs.length === 0, errs.join("；"));
  }

  // 10. 深链的条目不在今天的领域列表里，照样能打开
  {
    const today = new Set(domains.flatMap(idsOf));
    let old = null;
    for (const path of ["/api/radar?board=github_daily", "/api/radar?board=github_weekly", "/api/radar?board=x_hot"]) {
      old ||= (await fetchJson(path).catch(() => null))?.items?.find(it => !today.has(it.id)) || null;
    }
    if (!old) recordSkip("雷达页 10：深链条目不在今天列表里也能打开", "测试库里没有今天列表之外的条目");
    else {
      muteReadMarks([old.id]); // 特意打开的这一条不在当天列表里
      await navigateAndWait(cdp, "#/", null);
      await evalJs(cdp, `location.hash = ${JSON.stringify(`#/radar/${old.id}`)}`);
      const ok = await waitFor(cdp, `document.querySelector('#app .rx dialog.r-reader')?.open === true && (document.querySelector('#rRdTitle')?.textContent || '').trim() === ${JSON.stringify(radarTitle(old))}`, 3000);
      record("雷达页 10：深链条目不在今天列表里也能打开", ok, ok ? "" : `#/radar/${old.id} 没打开，或标题不对`);
    }
  }

  // 11. 换成带 <img onerror> 标题、没有中文的数据：标题不执行，每条都写「中文待补」；最后一条按 → 不跨领域
  if (full.length > 1) {
    const errs = [];
    try {
      const evil = '<img src=x onerror="window.__radarXss=1">';
      const fake = structuredClone(api);
      for (const d of fake.domains) for (const it of d.items) Object.assign(it, { one_liner: null, title: evil, desc: evil, author_name: evil, handle: evil, pick_reason: evil });
      const last = full[0].items[leadTotal - 1].id;
      const total = domains.reduce((n, d) => n + d.items.length, 0);
      await navigateAndWait(cdp, "#/radar", null);
      await waitFor(cdp, "!!document.querySelector('#app .rx .r-lead')", 3000);
      await evalJs(
        cdp,
        `(() => {
          const real = window.fetch.bind(window), body = ${JSON.stringify(JSON.stringify(fake))};
          window.fetch = (u, o) => (String(u).endsWith('/api/radar/domains') ? Promise.resolve(new Response(body, { headers: { 'content-type': 'application/json' } })) : real(u, o));
          dispatchEvent(new CustomEvent('live', { detail: 'radar' }));
        })()`,
      );
      const swapped = await waitFor(cdp, "(document.querySelector('#app .rx .r-lead-zh')?.textContent || '').startsWith('<img')", 2000);
      if (!swapped) errs.push("带标签的标题没有原样显示成文字");
      await evalJs(cdp, `document.querySelector('#app .rx [data-open="${last}"]').click()`);
      await waitFor(cdp, "document.querySelector('#app .rx dialog.r-reader')?.open === true", 2000);
      for (const type of ["rawKeyDown", "keyUp"]) await cdp.send("Input.dispatchKeyEvent", { type, key: "ArrowRight", code: "ArrowRight", windowsVirtualKeyCode: 39 });
      await sleep(250);
      const r = await evalJs(
        cdp,
        `({
          xss: window.__radarXss === 1, img: document.querySelectorAll('#app img[onerror]').length,
          miss: document.querySelectorAll('#app .rx #rView .r-miss-zh').length, missRd: (document.querySelector('#rRdBody')?.innerText || '').includes('中文待补'),
          id: history.state?.radarOpen, pos: document.querySelector('#rRdPos').textContent, end: document.querySelector('#rNextDesk').disabled,
        })`,
      );
      if (r.xss || r.img) errs.push("标题里的 <img onerror> 被当成标签了");
      if (r.miss !== total || !r.missRd) errs.push(`「中文待补」期望 ${total} 处加阅读层一处，实际 ${r.miss} 处${r.missRd ? "" : "，阅读层没有"}`);
      if (r.id !== last || !r.end || !r.pos.includes(`第 ${leadTotal} / ${leadTotal} 条`)) errs.push(`最后一条按 → 跑到别处了（${r.id}，${r.pos}）`);
    } catch (e) {
      errs.push(`坏标题检查异常：${e.message}`);
    }
    record("雷达页 11：带标签的标题只当文字，没中文都标「中文待补」，最后一条按 → 不跨领域", errs.length === 0, errs.join("；"));
  }
}

const local = localExtra.inventory?.({ expectedOrigin, sleep, fetchJson, evalJs, waitFor, navigateAndWait, clickCenter, record, recordSkip, recordUntested, HOME_READY_EXPR, RENDER_WAIT_MS });
await local?.load();

const { cdp, close } = await launchHeadlessBrowser("feature-inventory-");
try {
  await cdp.send("Emulation.setFocusEmulationEnabled", { enabled: true });
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
  });

  await installReadOnlyFetchGuard(cdp, {
    expectedOrigin,
    allowedFontOrigins: ALLOWED_FONT_ORIGINS,
    onBlocked: msg => blocked.push(msg),
    silentBlockPaths,
  });

  cdp.on("Network.responseReceived", p => {
    const url = p.response?.url || "";
    const status = p.response?.status;
    let u = null;
    try { u = new URL(url); } catch {}
    if (!u || u.origin.toLowerCase() !== expectedOrigin) return;
    if (p.type === "Script" && (status < 200 || status >= 300)) {
      loadErrors.push(`脚本加载失败 HTTP ${status}：${url}`);
    }
  });

  local?.watch(cdp);

  cdp.on("Runtime.exceptionThrown", p => {
    const ex = p.exceptionDetails || {};
    const msg = ex.exception?.description || ex.text || "页面脚本异常";
    pageErrors.push(`pageerror：${String(msg).split("\n")[0]}`);
  });

  for (const s of localExtra.INVENTORY_SCOPES ?? []) if (scopes.includes(s)) await local.run(s, cdp);
  if (scopes.includes("home")) {
    await runHomeChecks(cdp);
  }
  if (scopes.includes("radar")) {
    await runRadarChecks(cdp);
  }

  await cdp.send("Page.navigate", { url: "about:blank" }).catch(() => {});
  await sleep(60);
} finally {
  await close();
}

for (const msg of new Set(blocked)) record("只读与隔离护栏", false, msg);
for (const msg of new Set(loadErrors)) record("脚本加载无错", false, msg);
for (const msg of new Set(pageErrors)) record("页面运行无未捕获异常", false, msg);

let failed = 0;
let skipped = 0;
let untested = 0;
for (const r of results) {
  if (r.status === "fail") {
    failed++;
    console.log(`✗ ${r.name}${r.detail ? "\n    " + r.detail : ""}`);
  } else if (r.status === "skip") {
    skipped++;
    console.log(`SKIP ${r.name}：${r.detail}`);
  } else if (r.status === "untested") {
    untested++;
    console.log(`没测 ${r.name}：${r.detail}`);
  } else {
    console.log(`✓ ${r.name}`);
  }
}
if (failed) {
  console.log(`\n${failed} 项功能清单检查未通过（共 ${results.length} 项）`);
  process.exit(1);
}
if (skipped) {
  console.log(`\n其余通过，但有可选页没配置，没验证（跳过 ${skipped} 项）`);
  process.exit(EXIT_OPTIONAL_UNCONFIGURED);
}
console.log(`\n${untested ? `${results.length - untested} 项功能清单检查通过，另有 ${untested} 项没测到（见上面「没测」）` : `全部 ${results.length} 项功能清单检查通过`}`);
process.exit(0);
