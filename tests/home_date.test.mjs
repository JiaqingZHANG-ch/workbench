// 手机主页顶栏：把「今天」固定成全年最长的那天，三种语言下日期都只占一行，不碰右边小图，也不压到「今天的计划」。
// 自带静态服务和现编的日程，不用开测试服，也不看跑测试那天是星期几。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { buildSettleExpr, getAllowedFontOrigins, installReadOnlyFetchGuard, launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';

const WEB = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };
// 逐天量过 2026–2032 年的字宽：最宽的依次是法语、英文、中文的这一天
const DAYS = ['2026-09-13', '2026-09-16', '2026-12-29'];
const rows = [['08:00', '09:00', '法语', 'class'], ['13:00', '14:00', '健身', 'must'], ['15:00', '16:00', '项目', 'proj'], ['18:00', '19:00', '阅读', 'flex']];
const data = { '/api/today': { rows }, '/api/week': { days: Array(7).fill({ date: DAYS[0], rows }) }, '/api/log': [], '/api/i18n/content': {}, '/api/version': { web: 'test' } };
const server = http.createServer((q, r) => {
  const p = new URL(q.url, 'http://x').pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
  if (p in data) return r.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(data[p]));
  if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
  r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
});

const measure = () => {
  const R = s => document.querySelector(s).getBoundingClientRect(), date = document.querySelector('.hd-date'), rg = document.createRange();
  rg.selectNodeContents(date);
  const ink = [...rg.getClientRects()].filter(r => r.width && r.height);
  return {
    text: date.innerText.trim(), size: parseFloat(getComputedStyle(date).fontSize),
    lines: new Set(ink.map(r => Math.round(r.bottom))).size, right: Math.max(...ink.map(r => r.right)), bottom: Math.max(...ink.map(r => r.bottom)),
    clock: { top: R('.hd-clock').top, bottom: R('.hd-clock').bottom, width: R('.hd-clock').width }, art: R('.hd .jd-wrap').left,
    need: R('.hd-l').height, floor: parseFloat(getComputedStyle(document.querySelector('.hd')).minHeight), plan: R('.dp-day').top,
  };
};

test('手机主页：全年最长的日期也只占一行，时钟不被计划卡压住', { timeout: 110_000 }, async () => {
  await new Promise(r => server.listen(0, '127.0.0.1', r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const { cdp, close } = await launchHeadlessBrowser('home-date-');
  try {
    const ev = async expression => {
      const r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
      return r.result.value;
    };
    await installReadOnlyFetchGuard(cdp, { expectedOrigin: base, allowedFontOrigins: getAllowedFontOrigins(), onBlocked() {} });
    const bad = [], seen = [];
    let script;
    for (const day of DAYS) for (const ui of ['fr', 'zh']) {
      if (script) await cdp.send('Page.removeScriptToEvaluateOnNewDocument', { identifier: script });
      // 时间照走，只是从那天中午开始
      script = (await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: `{
        try { localStorage.setItem('wb-lang', '${ui}'); } catch {}
        const Real = Date, off = new Real('${day}T12:00:00').getTime() - Real.now();
        globalThis.Date = class extends Real { constructor(...a) { a.length ? super(...a) : super(Real.now() + off); } static now() { return Real.now() + off; } };
      }` })).identifier;
      await cdp.send('Emulation.setDeviceMetricsOverride', { width: 375, height: 667, deviceScaleFactor: 1, mobile: true });
      await cdp.send('Page.navigate', { url: `${base}/?${day}${ui}#/` });
      for (const end = Date.now() + 20_000; !await ev(`!!document.querySelector('.hd-date')?.textContent && !!document.querySelector('.dp-day .dl-r')`); await sleep(50)) assert.ok(Date.now() < end, '主页没画出来');
      for (const lang of ui === 'zh' ? ['纯中文'] : ['法语', '中文', '英语']) {
        await ev(`(()=>{const d=document.documentElement.dataset;${lang === '中文' ? "d.tr='zh'" : lang === '英语' ? "d.tr='en'" : 'delete d.tr'}})()`);
        for (const [w, h] of [[375, 667], [390, 844]]) {
          await cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: true });
          await ev(buildSettleExpr(1500, 60));
          const m = await ev(`(${measure})()`), at = `${lang} ${w}×${h}「${m.text}」：`;
          seen.push(m.text);
          if (m.lines !== 1) bad.push(`${at}日期占了 ${m.lines} 行`);
          if (m.size < 14.5) bad.push(`${at}字号只有 ${m.size}px`);
          if (m.right > m.art) bad.push(`${at}日期碰到右边小图 ${(m.right - m.art).toFixed(1)}px`);
          if (!m.clock.width || m.clock.top < m.bottom - 3) bad.push(`${at}时钟不见了或和日期叠在一起`);
          // 页面排满时顶栏会被挤到保底高度：内容比它高，时钟就会被计划卡压住
          if (m.need > m.floor) bad.push(`${at}日期加时钟高 ${m.need.toFixed(1)}px，顶栏只保底 ${m.floor}px`);
          if (m.clock.bottom > m.plan) bad.push(`${at}时钟被计划卡压住 ${(m.clock.bottom - m.plan).toFixed(1)}px`);
        }
      }
    }
    assert.deepEqual(bad, []);
    // 量的真是那几天、那几种语言
    for (const t of ['dimanche 13 septembre', 'Wednesday 16 September', '12 月 29 日 · 星期二']) assert.ok(seen.includes(t), `没量到「${t}」，只有：${[...new Set(seen)].join('；')}`);
  } finally { server.close(); server.closeAllConnections(); await close(); }
});
