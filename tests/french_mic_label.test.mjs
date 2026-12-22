// 法语页对聊按钮（「开始对聊」「继续对聊」）无障碍名称自测：
// 真开无界面浏览器跑真实 web/pages/french.js，验证两种状态下读屏名都包含看得见的字，且 mountFrenchOrb 照常挂载。
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { installReadOnlyFetchGuard, launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';

const WEB = fileURLToPath(new URL('../web', import.meta.url));
const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
if (process.env.ONE_SCREEN_BROWSER === undefined && fs.existsSync(CHROME)) process.env.ONE_SCREEN_BROWSER = CHROME;
const HELPER = new URL('../tools/browser_helper.mjs', import.meta.url).href;
const probe = spawnSync(process.execPath, ['--input-type=module', '-e', `(await import(${JSON.stringify(HELPER)})).findBrowser()`], { encoding: 'utf8' });
const skip = probe.status === 2 && /找不到 Edge 或 Chrome/.test(probe.stderr) && '跳过：这台机器找不到 Edge 或 Chrome';

const todayData = () => ({
  cards: [],
  done: 0,
  spoke: 0,
  week: Array.from({ length: 7 }, (_, i) => ({ date: `2026-12-${String(21 + i).padStart(2, '0')}`, done: false })),
  focus: [],
  progress: { rate: [{ taux: 3.2 }, { taux: null }, { taux: 2.1 }], acquired: 2, rules: 10 },
});

const packsData = turns => ({
  packs: [{ id: 'gym', icon: '🏋️', zh: '健身房', fr: 'À la salle', desc: '常见寒暄' }],
  start_pack: 'gym',
  generating: false,
  reactions: [{ id: 'r1', pack: 'gym', ctx: '在健身房', prompt_fr: 'Tu fais encore beaucoup de séries ?', chunks: [{ fr: 'Plus que deux' }], done: false }],
  scenarios: [{ id: 'sc1', pack: 'gym', title_zh: '轮流用器械', opener_zh: '对方问能不能一起练', opener_fr: 'On peut tourner ?', chunks: ['Bien sûr'] }],
  recent_chat_ids: [],
  islands: [{ id: 'i1', icon: '☕', zh: '咖啡', prompt: '说说今天喝的咖啡' }],
  today: { reactions_done: 0, chat_turns: turns, islands_done: 0 },
  week: Array.from({ length: 7 }, (_, i) => ({ date: `2026-12-${String(21 + i).padStart(2, '0')}`, done: turns > 0 && i === 1 })),
});

describe('法语页对聊按钮读屏名与可见文字一致', { skip }, () => {
  let server, base, expectedOrigin, cdp, close;
  let chatTurns = 0;

  before(async () => {
    server = await new Promise(ok => {
      const s = http.createServer((req, res) => {
        const u = new URL(req.url, 'http://127.0.0.1');
        if (u.pathname === '/api/french/today') {
          res.writeHead(200, { 'content-type': 'application/json' });
          return res.end(JSON.stringify(todayData()));
        }
        if (u.pathname === '/api/french/packs') {
          res.writeHead(200, { 'content-type': 'application/json' });
          return res.end(JSON.stringify(packsData(chatTurns)));
        }
        if (u.pathname === '/api/i18n/content') {
          res.writeHead(200, { 'content-type': 'application/json' });
          return res.end('{}');
        }
        if (u.pathname === '/api/events') {
          res.writeHead(200, { 'content-type': 'text/event-stream' });
          return res.end(': ok\n\n');
        }
        const rel = u.pathname === '/' ? 'index.html' : u.pathname.replace(/^\/+/, '');
        const full = path.resolve(WEB, rel);
        if (!full.startsWith(WEB) || !fs.existsSync(full) || fs.statSync(full).isDirectory()) {
          res.writeHead(404); return res.end();
        }
        res.writeHead(200, { 'content-type': MIME[path.extname(full)] || 'application/octet-stream' });
        fs.createReadStream(full).pipe(res);
      }).listen(0, '127.0.0.1', () => ok(s));
    });
    base = `http://127.0.0.1:${server.address().port}`;
    expectedOrigin = base;
    ({ cdp, close } = await launchHeadlessBrowser('french-mic-'));
    await installReadOnlyFetchGuard(cdp, { expectedOrigin, allowedFontOrigins: new Set(), onBlocked: () => {} });
    await cdp.send('Accessibility.enable');
    await cdp.send('DOM.enable');
  });

  after(async () => {
    await close?.();
    server?.closeAllConnections();
    server?.close();
  });

  async function inspectMic(turns, { island = false } = {}) {
    chatTurns = turns;
    const errors = [];
    cdp.on('Runtime.exceptionThrown', p => errors.push(p.exceptionDetails?.text || 'exception'));
    await cdp.send('Page.navigate', { url: 'about:blank' });
    await sleep(50);
    await cdp.send('Page.navigate', { url: `${base}/#/french` });

    let ready = false;
    for (let i = 0; i < 40; i++) {
      const { result } = await cdp.send('Runtime.evaluate', {
        expression: `Boolean(document.querySelector('.fx-s2 .fx-mic span') && document.querySelector('.fx-s2 .fx-mic canvas.fx-orb-cv'))`,
        returnByValue: true,
      });
      if (result.value) { ready = true; break; }
      await sleep(100);
    }
    assert.ok(ready, '法语页对聊按钮或声学球未渲染');

    if (island) {
      const { result: clicked } = await cdp.send('Runtime.evaluate', {
        expression: `(() => {
          const tab = [...document.querySelectorAll('.fx-s2 .fx-ov-pills button')].find(b => b.textContent.includes('今日语岛'));
          if (!tab) return false;
          tab.click();
          return true;
        })()`,
        returnByValue: true,
      });
      assert.equal(clicked.value, true, '未找到「今日语岛」标签');
      let islandReady = false;
      for (let i = 0; i < 40; i++) {
        const { result } = await cdp.send('Runtime.evaluate', {
          expression: `Boolean(document.querySelector('.fx-s2 .fx-mic span')?.textContent.includes('讲今日故事') && document.querySelector('.fx-s2 .fx-mic canvas.fx-orb-cv'))`,
          returnByValue: true,
        });
        if (result.value) { islandReady = true; break; }
        await sleep(50);
      }
      assert.ok(islandReady, '今日语岛按钮或声学球未渲染');
    }

    const { result: info } = await cdp.send('Runtime.evaluate', {
      expression: `(() => {
        const btn = document.querySelector('.fx-s2 .fx-mic');
        const cv = btn.querySelector('canvas.fx-orb-cv');
        return {
          visibleText: btn.innerText.trim(),
          ariaLabel: btn.getAttribute('aria-label'),
          hasOrbCanvas: Boolean(cv && cv.getAttribute('aria-hidden') === 'true'),
        };
      })()`,
      returnByValue: true,
    });
    const { root } = await cdp.send('DOM.getDocument', { depth: -1 });
    const { nodeId } = await cdp.send('DOM.querySelector', { nodeId: root.nodeId, selector: '.fx-s2 .fx-mic' });
    const { nodes } = await cdp.send('Accessibility.getPartialAXTree', { nodeId, fetchRelatives: false });
    const btnAx = nodes.find(n => n.role?.value === 'button');
    return { ...info.value, accessibleName: btnAx?.name?.value || '', errors };
  }

  test('未聊过（turns=0）：显示「开始对聊」，读屏名包含可见文字，声学球正常挂载', async () => {
    const r = await inspectMic(0);
    assert.equal(r.visibleText, '开始对聊');
    assert.ok(r.accessibleName.includes(r.visibleText), `读屏名「${r.accessibleName}」不包含可见文字「${r.visibleText}」（aria-label=${JSON.stringify(r.ariaLabel)}）`);
    assert.equal(r.hasOrbCanvas, true, 'mountFrenchOrb 未挂上 canvas');
    assert.deepEqual(r.errors, []);
  });

  test('已聊过（turns=3）：显示「继续对聊」，读屏名包含可见文字，声学球正常挂载', async () => {
    const r = await inspectMic(3);
    assert.equal(r.visibleText, '继续对聊');
    assert.ok(r.accessibleName.includes(r.visibleText), `读屏名「${r.accessibleName}」不包含可见文字「${r.visibleText}」（aria-label=${JSON.stringify(r.ariaLabel)}）`);
    assert.equal(r.hasOrbCanvas, true, 'mountFrenchOrb 未挂上 canvas');
    assert.deepEqual(r.errors, []);
  });

  test('切到「今日语岛」标签：显示「讲今日故事」，读屏名包含可见文字，声学球正常挂载', async () => {
    const r = await inspectMic(0, { island: true });
    assert.equal(r.visibleText, '讲今日故事');
    assert.ok(r.accessibleName.includes(r.visibleText), `读屏名「${r.accessibleName}」不包含可见文字「${r.visibleText}」（aria-label=${JSON.stringify(r.ariaLabel)}）`);
    assert.equal(r.hasOrbCanvas, true, 'mountFrenchOrb 未挂上 canvas');
    assert.deepEqual(r.errors, []);
  });
});
