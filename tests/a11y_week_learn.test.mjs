// 本周页（#/week）与学习页（#/learn）无障碍、交互样式与数据边界自测：
// 1. 本周页交互样式（不依赖 axe）：过去/做完日程保留选中环与拖动阴影、三餐不加环、详情按钮高度 <= 48px 且图标与字同行（未做完/已做完/改过未保存，1440 与 390）、不使用整块 opacity。
// 2. 本周页对比度（依赖 axe，缺 axe 时显式跳过）：固定页面时间为白天 15:00 确保测到 .wks-nowpill / .mnowt / .mnx，覆盖 6 分类、超长标题、15 分钟、全天、空日及全 past / 全 done。
// 3. 学习页读屏名与悬停（不依赖 axe）：第 1 周、最后一周、0 步、全做完 ✓、无当前周；390 宽读屏含周标题与已过课数，1440 宽不重复念标题，可见字连续排在最前；.ln-btn.go 悬停为更深紫而非 #E8432A。
// 4. 390 宽下法语、英文、中文界面及学习页全边界 axe 无障碍检查（依赖 axe，缺 axe 时显式跳过）。
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { installReadOnlyFetchGuard, launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';
import { axePath } from '../tools/tool_home.mjs';

const WEB = fileURLToPath(new URL('../web', import.meta.url));
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const AXE = axePath();
const HAS_AXE = fs.existsSync(AXE);
const axeSrc = HAS_AXE ? fs.readFileSync(AXE, 'utf8') : '';
const skipNoAxe = !HAS_AXE && '跳过：未安装 axe-core';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
if (process.env.ONE_SCREEN_BROWSER === undefined && fs.existsSync(CHROME)) process.env.ONE_SCREEN_BROWSER = CHROME;
const HELPER = new URL('../tools/browser_helper.mjs', import.meta.url).href;
const probe = spawnSync(process.execPath, ['--input-type=module', '-e', `(await import(${JSON.stringify(HELPER)})).findBrowser()`], { encoding: 'utf8' });
const skip = probe.status === 2 && /找不到 Edge 或 Chrome/.test(probe.stderr) && '跳过：这台机器找不到 Edge 或 Chrome';

// 固定页面时钟在白天 15:00（本地时区），保证任何钟点跑测试都能渲染出 .wks-nowpill、.mnowt 与 .mnx
const FIXED_YEAR = 2026, FIXED_MONTH = 12, FIXED_DAY = 22, FIXED_HOUR = 15, FIXED_MIN = 0;
const FIXED_DATE_MS = new Date(FIXED_YEAR, FIXED_MONTH - 1, FIXED_DAY, FIXED_HOUR, FIXED_MIN, 0, 0).getTime();
const pad2 = n => String(n).padStart(2, '0');
const dayAt = offset => {
  const d = new Date(FIXED_YEAR, FIXED_MONTH - 1, FIXED_DAY + offset, 12, 0, 0, 0);
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
};

// WCAG 2.1 相对亮度与对比度计算（用于不依赖 axe 的悬停对比度断言）
function parseRgb(str) {
  const m = String(str || '').match(/rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/);
  if (m) return [+m[1], +m[2], +m[3]];
  const s = String(str || '').match(/color\(\s*srgb\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)/);
  if (s) return [+s[1] * 255, +s[2] * 255, +s[3] * 255];
  throw new Error(`无法解析颜色：${str}`);
}
function contrastRatio(rgb1, rgb2) {
  const lum = ([r, g, b]) => {
    const f = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const l1 = lum(rgb1), l2 = lum(rgb2);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

// 构造覆盖全部数据边界的模拟本周日程（含 6 种分类、超长标题、15 分钟短日程、全天、空日程、已完成项）
function makeWeekData() {
  return {
    days: [
      {
        date: dayAt(0),
        head: '今天覆盖 6 种分类、超长标题与 15 分钟短日程',
        note: '边界测试数据',
        rows: [
          ['07:00', '07:30', '早饭', 'life'],
          ['07:45', '08:00', '称体重与 15 分钟快检', 'must'], // 15 min habit (past & done via /api/log)
          ['08:00', '09:30', 'CM Architecture distribuée et systèmes tolérants aux pannes (super long title for boundary test) · Amphi A', 'class'], // class + long title (past)
          ['09:45', '11:15', '学习路线：超长标题测试模块验证多行与截断在对比度下清晰可读', 'proj'], // ai + long title (past, not done)
          ['12:00', '12:45', '午饭', 'life'], // meal (past)
          ['14:00', '15:30', '健身：练腿 · 健身房', 'must'], // sport (in progress at 15:00)
          ['16:00', '17:30', '打电话：家人与朋友长通话', 'flex'], // perso (upcoming at 15:00)
          ['18:00', '18:30', '晚饭', 'life'], // meal (upcoming)
          ['19:15', '20:00', '看书 45 分钟', 'must'], // evening habit
          ['20:15', '20:45', '练字 30 分钟', 'must'], // evening habit (done via /api/log)
        ],
      },
      {
        date: dayAt(1),
        head: '全天日程测试',
        note: '',
        rows: [['06:30', '19:15', '学习路线：全天黑客松冲刺（覆盖整日主网格）', 'proj']],
      },
      { date: dayAt(2), head: '空日程测试', note: '', rows: [] },
      { date: dayAt(3), head: '', note: '', rows: [['09:00', '10:30', 'TP Systèmes d’exploitation · B204', 'class']] },
      { date: dayAt(4), head: '', note: '', rows: [['10:00', '11:00', '健身：胸 + 腹', 'must']] },
      { date: dayAt(5), head: '', note: '', rows: [['15:00', '16:00', '打电话：周末聊天', 'flex']] },
      { date: dayAt(6), head: '', note: '', rows: [] },
    ],
  };
}

function makeLogData() {
  return [
    { kind: 'done', day: dayAt(0), start: '07:45', title: '称体重与 15 分钟快检' },
    { kind: 'done', day: dayAt(0), start: '20:15', title: '练字 30 分钟' },
  ];
}

// 构造覆盖全部数据边界的学习路线（第 1 周、全做完 ✓、0 步、最后一周；支持 noCurrent 模式）
function makeRouteData(noCurrent = false) {
  const mkSteps = (w, n, doneCnt) => Array.from({ length: n }, (_, i) => ({
    id: `w${w}s${i + 1}`,
    kind: ['code', 'ai', 'wf', 'iv'][i % 4],
    title: `W${w} 步骤 ${i + 1}`,
    min: 30,
    done: i < doneCnt,
    ready: true,
    href: i % 2 === 0 ? `#/code?id=py0${i + 1}` : `#/lesson?id=l0${i + 1}`,
  }));
  const weeks = [
    { n: 1, title: '起点与基础机制', start: '2026-11-02', goal: '打好基础', done: 4, total: 4, min_done: 120, min_plan: 120, steps: mkSteps(1, 4, 4) },
    { n: 2, title: '语义空间与检索', start: '2026-11-09', goal: '掌握向量检索', done: 3, total: 6, min_done: 90, min_plan: 180, steps: mkSteps(2, 6, 3) },
    { n: 3, title: '工作流与评测', start: '2026-11-16', goal: '防盲改评测', done: 0, total: 7, min_done: 0, min_plan: 210, steps: mkSteps(3, 7, 0) },
    { n: 4, title: '收官与公开验证', start: '2026-11-23', goal: '完成收官', done: noCurrent ? 5 : 0, total: 5, min_done: noCurrent ? 150 : 0, min_plan: 150, steps: mkSteps(4, 5, noCurrent ? 5 : 0) },
  ];
  const done = weeks.reduce((s, w) => s + w.done, 0);
  const total = weeks.reduce((s, w) => s + w.total, 0);
  return {
    week: noCurrent ? null : 3,
    done,
    total,
    weeks,
    next: noCurrent ? null : weeks[2].steps[0],
    today: noCurrent ? [] : weeks[2].steps.slice(0, 2),
    code: {
      passed: 12,
      total: 40,
      levels: [
        { n: 1, passed: 6, total: 6 },
        { n: 2, passed: 6, total: 10 },
        { n: 3, passed: 0, total: 24 },
      ],
    },
    feedback: { hard: [{ id: 'py03', title: '边界切片练习', wrong: 2 }] },
  };
}

describe('本周页与学习页无障碍与数据边界', { skip }, () => {
  let server, base, expectedOrigin, cdp, close;
  let noCurrentWeek = false;

  before(async () => {
    server = await new Promise(ok => {
      const s = http.createServer((req, res) => {
        const u = new URL(req.url, 'http://127.0.0.1');
        const json = obj => { res.writeHead(200, { 'content-type': 'application/json; charset=utf-8' }); res.end(JSON.stringify(obj)); };
        if (u.pathname === '/api/week') return json(makeWeekData());
        if (u.pathname === '/api/review/weights') return json([]);
        if (u.pathname === '/api/log') return json(makeLogData());
        if (u.pathname === '/api/route') return json(makeRouteData(noCurrentWeek));
        if (u.pathname === '/api/learn/due') return json({ due_total: 2, cards: [] });
        if (u.pathname.startsWith('/api/code/') || u.pathname.startsWith('/api/lesson/')) return json({ quiz: [1, 2], exps: [1] });
        if (u.pathname === '/api/i18n/content') return json({});
        if (u.pathname === '/api/version') return json({ web: 'test', test_mode: true });
        if (u.pathname === '/api/events') { res.writeHead(200, { 'content-type': 'text/event-stream' }); return res.end(': ok\n\n'); }
        const rel = u.pathname === '/' ? 'index.html' : u.pathname.replace(/^\/+/, '');
        const full = path.resolve(WEB, rel);
        if (!full.startsWith(WEB) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
          res.writeHead(404); return res.end();
        }
        let body = fs.readFileSync(full);
        if (rel === 'index.html') {
          body = Buffer.from(body.toString('utf8').split('\n').filter(l => !l.includes('fonts.googleapis.com') && !l.includes('fonts.gstatic.com')).join('\n'));
        }
        res.writeHead(200, { 'content-type': MIME[path.extname(full)] || 'application/octet-stream' });
        res.end(body);
      }).listen(0, '127.0.0.1', () => ok(s));
    });
    base = `http://127.0.0.1:${server.address().port}`;
    expectedOrigin = base;
    ({ cdp, close } = await launchHeadlessBrowser('a11y-wl-'));
    await installReadOnlyFetchGuard(cdp, { expectedOrigin, allowedFontOrigins: new Set(), onBlocked: () => {} });
    await cdp.send('Accessibility.enable');
    await cdp.send('DOM.enable');
    await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
    // 在页面脚本运行前固定时钟到 2026-12-22 15:00
    await cdp.send('Page.addScriptToEvaluateOnNewDocument', {
      source: `(() => {
        const FIXED = ${FIXED_DATE_MS};
        const RealDate = Date;
        class FakeDate extends RealDate {
          constructor(...args) { super(...(args.length ? args : [FIXED])); }
          static now() { return FIXED; }
        }
        globalThis.Date = FakeDate;
      })();`,
    });
  });

  after(async () => {
    await close?.();
    server?.closeAllConnections();
    server?.close();
  });

  const evalJs = async expr => {
    const { result, exceptionDetails: e } = await cdp.send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true });
    if (e) throw new Error(e.exception?.description?.split('\n')[0] || e.text);
    return result?.value;
  };

  async function openRoute(hash, { width, height, mobile }, readyExpr, langMode = 'fr') {
    await cdp.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
    await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: mobile });
    await cdp.send('Emulation.setFocusEmulationEnabled', { enabled: true });
    await cdp.send('Page.bringToFront');
    await cdp.send('Page.navigate', { url: 'about:blank' });
    await sleep(40);
    await cdp.send('Page.navigate', { url: `${base}/${hash}` });
    for (let i = 0; i < 60; i++) {
      if (await evalJs(readyExpr)) break;
      await sleep(100);
    }
    assert.ok(await evalJs(readyExpr), `${hash} 在 ${width}×${height} 下未就绪`);
    await evalJs("localStorage.removeItem('wb-lang')");
    if (langMode === 'en' || langMode === 'zh') {
      await evalJs(`(() => {
        const menu = document.querySelector('.tr-menu');
        const want = ${JSON.stringify(langMode === 'en' ? 'Français + English' : 'Français + 中文')};
        const opt = [...(menu?.querySelectorAll('button') || [])].find(b => b.textContent.trim() === want);
        if (opt) opt.click();
      })()`);
    }
    await sleep(200);
  }

  async function runAxe(rules = null) {
    if (!HAS_AXE) throw new Error('axe-core 未安装，不能跳过对比度检查并算通过');
    await evalJs(`${axeSrc};0`);
    const opt = rules ? `{ runOnly: { type: 'rule', values: ${JSON.stringify(rules)} } }` : `{ runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }`;
    return evalJs(`axe.run(document, ${opt}).then(r => r.violations.map(v => ({
      id: v.id,
      nodes: v.nodes.map(n => ({ target: n.target.join(' '), data: n.any?.[0]?.data || {} })),
    })))`);
  }

  test('本周页：过去/完成选中环与拖动阴影、详情按钮高度 <= 48px、去整块 opacity（不依赖 axe）', async () => {
    // 1440 桌面端
    await openRoute('#/week', { width: 1440, height: 900, mobile: false }, "document.body.classList.contains('settled') && !!document.querySelector('.wks-root')");
    const acc = await evalJs("getComputedStyle(document.body).getPropertyValue('--wks-accent').trim().toUpperCase()");
    assert.equal(acc, '#FF4D2D');

    // 点选一个过去且未完成的非三餐日程（09:45 AI 块），检查选中环 + 详情「Marquer fait」按钮
    const selCheck = await evalJs(`(() => {
      const ev = document.querySelector('.wks-ev.past.wks-cat-ai');
      if (!ev) return { missing: true };
      ev.dispatchEvent(new PointerEvent('pointerdown', { button: 0, bubbles: true, clientX: 10, clientY: 10 }));
      window.dispatchEvent(new PointerEvent('pointerup', { button: 0, bubbles: true, clientX: 10, clientY: 10 }));
      const cs = getComputedStyle(ev);
      const pastShadow = cs.boxShadow, pastBorder = cs.borderTopColor, pastBW = cs.borderTopWidth;
      // 再加 done 验证 done+selected 也有环
      ev.classList.add('done');
      const doneShadow = getComputedStyle(ev).boxShadow;
      ev.classList.remove('done');
      // 验证 past/done 拖动阴影仍在
      ev.classList.remove('selected');
      ev.classList.add('dragging');
      const dragShadow = getComputedStyle(ev).boxShadow;
      ev.classList.remove('dragging');
      // 验证三餐 selected 不多出环
      const meal = document.querySelector('.wks-ev.past.wks-cat-meal');
      meal?.classList.add('selected');
      const mealShadow = meal ? getComputedStyle(meal).boxShadow : '';
      meal?.classList.remove('selected');
      // 验证晚间小条 done+selected 变底色与边框
      const spill = document.querySelector('.wks-spill.done');
      spill?.classList.add('selected');
      const spillBg = spill ? getComputedStyle(spill).backgroundColor : '';
      spill?.classList.remove('selected');
      // 验证过去/完成块不用整块 opacity 变淡
      const badOp = [...document.querySelectorAll('.wks-ev.past, .wks-ev.done, .wks-spill.done')].filter(e => parseFloat(getComputedStyle(e).opacity) < 0.99).length;
      return { pastShadow, pastBorder, pastBW, doneShadow, dragShadow, mealShadow, spillBg, badOp };
    })()`);
    assert.ok(!selCheck.missing, '找不到 .wks-ev.past.wks-cat-ai');
    assert.match(selCheck.pastShadow, /0px 0px 0px 3px/, `过去日程选中环丢失：${selCheck.pastShadow}`);
    assert.match(selCheck.doneShadow, /0px 0px 0px 3px/, `完成日程选中环丢失：${selCheck.doneShadow}`);
    assert.match(selCheck.dragShadow, /0px 16px 30px -10px/, `过去日程拖动阴影丢失：${selCheck.dragShadow}`);
    assert.doesNotMatch(selCheck.mealShadow, /0px 0px 0px 3px/, `三餐不应有选中环：${selCheck.mealShadow}`);
    assert.notEqual(selCheck.spillBg, 'rgb(246, 247, 249)', `晚间小条 done+selected 底色未变化：${selCheck.spillBg}`);
    assert.equal(selCheck.badOp, 0, '仍有日程块用整块 opacity 变淡');

    // 核对电脑抽屉按钮三种状态（没做完、改过未保存、已做完）：高度 <= 48px，图标正常且与文字同行
    const measureBtn = sel => evalJs(`(() => {
      const b = document.querySelector(${JSON.stringify(sel)});
      if (!b || b.hidden) return null;
      const r = b.getBoundingClientRect();
      const svg = b.querySelector('svg');
      const sr = svg ? svg.getBoundingClientRect() : null;
      return { cls: b.className, text: b.textContent.trim(), h: r.height, w: r.width, svgW: sr?.width ?? 0, svgH: sr?.height ?? 0, svgCy: sr ? sr.top + sr.height / 2 : 0, btnCy: r.top + r.height / 2 };
    })()`);

    const dNotDone = await measureBtn('#wksEdDone');
    assert.ok(dNotDone && dNotDone.cls.includes('wks-bpri'), `未做完按钮应为 .wks-bpri：${JSON.stringify(dNotDone)}`);
    assert.ok(dNotDone.h <= 48 && dNotDone.h >= 28, `1440 未做完按钮高度异常：${dNotDone.h}px`);
    assert.ok(dNotDone.svgW <= 20 && dNotDone.svgH <= 20, `1440 未做完按钮 svg 尺寸异常：${dNotDone.svgW}×${dNotDone.svgH}`);
    assert.ok(Math.abs(dNotDone.svgCy - dNotDone.btnCy) <= 6, `1440 未做完按钮图标与文字未同行`);

    // 改过未保存态
    await evalJs(`(() => { const inp = document.querySelector('#wksEdTitle'); inp.value += ' x'; inp.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    const dEditSave = await measureBtn('#wksEdSave');
    const dEditDone = await measureBtn('#wksEdDone');
    assert.ok(dEditSave && dEditSave.cls.includes('wks-bpri') && dEditSave.h <= 48, `1440 改过未保存保存按钮异常：${JSON.stringify(dEditSave)}`);
    assert.ok(dEditDone && dEditDone.cls.includes('wks-bsec') && dEditDone.h <= 48 && dEditDone.svgH <= 20, `1440 改过未保存完成按钮异常：${JSON.stringify(dEditDone)}`);

    // 已做完态（点选 07:45 已完成项）
    await evalJs(`(() => {
      const ev = document.querySelector('.wks-ev.done');
      ev.dispatchEvent(new PointerEvent('pointerdown', { button: 0, bubbles: true, clientX: 10, clientY: 10 }));
      window.dispatchEvent(new PointerEvent('pointerup', { button: 0, bubbles: true, clientX: 10, clientY: 10 }));
    })()`);
    const dDone = await measureBtn('#wksEdDone');
    assert.ok(dDone && dDone.cls.includes('done-on') && dDone.h <= 48 && dDone.svgH <= 20, `1440 已做完按钮异常：${JSON.stringify(dDone)}`);

    // 390 手机端：同样核对三种状态
    await openRoute('#/week', { width: 390, height: 844, mobile: true }, "document.body.classList.contains('settled') && !!document.querySelector('.wks-root')");
    await evalJs("document.querySelector('.wks-mev.past.wks-cat-ai')?.click()");
    await sleep(150);
    const mNotDone = await measureBtn('#wksMsDone');
    assert.ok(mNotDone && mNotDone.cls.includes('wks-bpri') && mNotDone.h <= 48 && mNotDone.svgH <= 20, `390 未做完按钮异常：${JSON.stringify(mNotDone)}`);
    assert.ok(Math.abs(mNotDone.svgCy - mNotDone.btnCy) <= 6, `390 未做完按钮图标与文字未同行`);

    await evalJs(`(() => { const s = document.querySelector('#wksMsDur'); s.value = '90'; s.dispatchEvent(new Event('input', { bubbles: true })); })()`);
    const mEditSave = await measureBtn('#wksMsSave');
    const mEditDone = await measureBtn('#wksMsDone');
    assert.ok(mEditSave && mEditSave.cls.includes('wks-bpri') && mEditSave.h <= 48, `390 改过未保存保存按钮异常：${JSON.stringify(mEditSave)}`);
    assert.ok(mEditDone && mEditDone.cls.includes('wks-bsec') && mEditDone.h <= 48 && mEditDone.svgH <= 20, `390 改过未保存完成按钮异常：${JSON.stringify(mEditDone)}`);

    await evalJs("document.querySelector('.wks-mmask')?.classList.remove('open'); document.querySelector('.wks-mev.done')?.click()");
    await sleep(150);
    const mDone = await measureBtn('#wksMsDone');
    assert.ok(mDone && mDone.cls.includes('done-on') && mDone.h <= 48 && mDone.svgH <= 20, `390 已做完按钮异常：${JSON.stringify(mDone)}`);
  });

  test('本周页对比度：15:00 固定时钟下 6 分类、边界日程、nowpill/mnowt/mnx、全 past 与全 done 均过（需 axe）', { skip: skipNoAxe }, async () => {
    for (const vp of [{ width: 1440, height: 900, mobile: false }, { width: 390, height: 844, mobile: true }]) {
      await openRoute('#/week', vp, "document.body.classList.contains('settled') && !!document.querySelector('.wks-root')");
      if (!vp.mobile) {
        const cats = await evalJs("[...new Set([...document.querySelectorAll('.wks-ev')].map(e => [...e.classList].find(c => c.startsWith('wks-cat-'))))]");
        for (const c of ['wks-cat-class', 'wks-cat-ai', 'wks-cat-sport', 'wks-cat-meal', 'wks-cat-habit', 'wks-cat-perso']) {
          assert.ok(cats.includes(c), `缺少分类 ${c}`);
        }
        assert.ok(await evalJs("!!document.querySelector('.wks-nowpill')"), '15:00 时电脑端必须渲染 .wks-nowpill');
      } else {
        assert.ok(await evalJs("!!document.querySelector('.mnowt')"), '15:00 时手机端必须渲染 .mnowt');
        assert.ok(await evalJs("!!document.querySelector('.mnx')"), '15:00 时手机端必须渲染 .mnx');
      }
      // 1) 正常态 + 2) 全 past（只给日间块，不给晚间小条硬加 past） + 3) 全 done + 4) 全 past+done
      for (const mode of ['normal', 'past', 'done', 'both']) {
        if (mode !== 'normal') {
          await evalJs(`(() => {
            document.querySelectorAll('.wks-ev, .wks-mev').forEach(e => {
              e.classList.toggle('past', ${mode === 'past' || mode === 'both'});
              e.classList.toggle('done', ${mode === 'done' || mode === 'both'});
            });
            document.querySelectorAll('.wks-spill, .wks-mschip').forEach(e => {
              e.classList.toggle('done', ${mode === 'done' || mode === 'both'});
            });
          })()`);
          await sleep(100);
        }
        const violations = await runAxe(['color-contrast']);
        assert.deepEqual(violations, [], `${vp.width} ${mode} 对比度不合格：${JSON.stringify(violations)}`);
      }
      if (vp.mobile) {
        for (const mdi of [1, 2]) {
          await evalJs(`document.querySelector('.wks-msd[data-mdi="${mdi}"]')?.click()`);
          await sleep(120);
          const violations = await runAxe(['color-contrast']);
          assert.deepEqual(violations, [], `手机切到第 ${mdi + 1} 天对比度不合格：${JSON.stringify(violations)}`);
        }
      }
    }
  });

  test('学习页：读屏名（390 含标题与课数、1440 不重复、可见字连续在前）与 .ln-btn.go 悬停深紫（不依赖 axe）', async () => {
    const weekTitles = ['起点与基础机制', '语义空间与检索', '工作流与评测', '收官与公开验证'];
    for (const noCur of [false, true]) {
      noCurrentWeek = noCur;
      for (const vp of [{ width: 1440, height: 900, mobile: false }, { width: 390, height: 844, mobile: true }]) {
        await openRoute('#/learn', vp, "document.body.classList.contains('settled') && !!document.querySelector('.ln')");

        const { root } = await cdp.send('DOM.getDocument', { depth: -1 });
        const sels = noCur ? ['.ln-st', '.ln-cd-main'] : ['.ln-st', '.ln-mini', '.ln-cd-main'];
        for (const sel of sels) {
          const { nodeIds } = await cdp.send('DOM.querySelectorAll', { nodeId: root.nodeId, selector: sel });
          assert.ok(nodeIds.length > 0, `缺少 ${sel}`);
          for (let idx = 0; idx < nodeIds.length; idx++) {
            const nodeId = nodeIds[idx];
            const { nodes } = await cdp.send('Accessibility.getPartialAXTree', { nodeId, fetchRelatives: false });
            const ax = nodes.find(n => n.role?.value === 'button' || n.role?.value === 'link');
            const name = (ax?.name?.value || '').replace(/\s+/g, ' ').trim();
            const { object } = await cdp.send('DOM.resolveNode', { nodeId });
            const { result } = await cdp.send('Runtime.callFunctionOn', {
              objectId: object.objectId,
              functionDeclaration: `function() {
                const walk = n => {
                  if (n.nodeType === 3) return n.data;
                  if (n.nodeType !== 1) return '';
                  if (n.classList.contains('sr') || n.getAttribute('aria-hidden') === 'true') return '';
                  const cs = getComputedStyle(n);
                  if (cs.display === 'none' || cs.visibility === 'hidden') return '';
                  return [...n.childNodes].map(walk).join(' ');
                };
                return walk(this).replace(/\\s+/g, ' ').trim();
              }`,
              returnByValue: true,
            });
            const vis = result.value;
            assert.ok(name.startsWith(vis), `${sel} (${vp.width}, noCur=${noCur}) 读屏名「${name}」未以可见字「${vis}」开头`);
            if (sel === '.ln-st') {
              const title = weekTitles[idx];
              const count = name.split(title).length - 1;
              assert.equal(count, 1, `${sel}[${idx}] (${vp.width}) 读屏名「${name}」中周标题「${title}」出现 ${count} 次，应恰好 1 次`);
            }
            if (sel === '.ln-cd-main' && vp.mobile) {
              assert.ok(name.includes('12 / 40 课'), `390 编码能力卡读屏名「${name}」缺少已过课数`);
            }
          }
        }

        // 1440 下检查 .ln-btn.go 正常态与真实鼠标悬停态（不能变回 #E8432A，且白字对比度 >= 4.5）
        if (!vp.mobile && !noCur) {
          const box = await evalJs("(() => { const r = document.querySelector('.ln-btn.go')?.getBoundingClientRect(); return r && { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()");
          assert.ok(box, '找不到 .ln-btn.go');
          const normal = await evalJs("(() => { const cs = getComputedStyle(document.querySelector('.ln-btn.go')); return { bg: cs.backgroundColor, fg: cs.color }; })()");
          assert.ok(contrastRatio(parseRgb(normal.fg), parseRgb(normal.bg)) >= 4.5, `.ln-btn.go 正常态对比度不足：${JSON.stringify(normal)}`);
          await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box.x, y: box.y });
          await sleep(120);
          const hovered = await evalJs("(() => { const cs = getComputedStyle(document.querySelector('.ln-btn.go')); return { bg: cs.backgroundColor, fg: cs.color }; })()");
          await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 2, y: 2 });
          const [r, g, b] = parseRgb(hovered.bg);
          assert.notEqual(hovered.bg, 'rgb(232, 67, 42)', `.ln-btn.go 悬停变成了错误的橙红 #E8432A`);
          assert.ok(b > r && b > g, `.ln-btn.go 悬停不是紫色：${hovered.bg}`);
          const hoverCr = contrastRatio(parseRgb(hovered.fg), [r, g, b]);
          assert.ok(hoverCr >= 4.5, `.ln-btn.go 悬停对比度 ${hoverCr.toFixed(2)} < 4.5（${hovered.bg}）`);
        }
      }
    }
    noCurrentWeek = false;
  });

  test('学习页全边界与 390 宽法/英/中界面 axe 无障碍检查（需 axe）', { skip: skipNoAxe }, async () => {
    for (const noCur of [false, true]) {
      noCurrentWeek = noCur;
      for (const vp of [{ width: 1440, height: 900, mobile: false }, { width: 390, height: 844, mobile: true }]) {
        await openRoute('#/learn', vp, "document.body.classList.contains('settled') && !!document.querySelector('.ln')");
        const violations = await runAxe();
        assert.deepEqual(violations, [], `learn(noCur=${noCur}) ${vp.width} 违规：${JSON.stringify(violations)}`);
      }
    }
    noCurrentWeek = false;
    for (const lang of ['fr', 'en', 'zh']) {
      for (const hash of ['#/week', '#/learn']) {
        await openRoute(hash, { width: 390, height: 844, mobile: true }, "document.body.classList.contains('settled') && document.querySelector('#app').children.length > 0", lang);
        const violations = await runAxe();
        assert.deepEqual(violations, [], `${hash} (${lang}, 390) 违规：${JSON.stringify(violations)}`);
      }
    }
  });
});
