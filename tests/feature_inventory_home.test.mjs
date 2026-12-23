// 功能清单回首页时的等待：真脚本、真首页，假接口。
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { sleep } from '../tools/browser_helper.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..'), WEB = path.join(ROOT, 'web');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.woff2': 'font/woff2' };

// slow = { 路径: 晚多少毫秒回，Infinity 是一直不回，字符串是换成这段 js；也可以给函数，每次请求现算 }；接口只给一份空的周计划，其余 404，首页各卡照样画出来、照样能点
async function inventory(t, slow, env) {
  const server = http.createServer(async (q, r) => {
    const p = new URL(q.url, 'http://x').pathname, f = path.join(WEB, p === '/' ? 'index.html' : p);
    const wait = typeof slow[p] === 'function' ? slow[p]() : slow[p];
    if (wait === Infinity) return; // 收尾时 closeAllConnections 断开
    if (typeof wait === 'string') return r.writeHead(200, { 'Content-Type': TYPES['.js'] }).end(wait);
    if (wait) await sleep(wait);
    if (p === '/api/week') return r.writeHead(200, { 'Content-Type': 'application/json' }).end('{"days":[]}');
    if (p.startsWith('/api/') || !fs.existsSync(f)) return r.writeHead(404).end();
    r.writeHead(200, { 'Content-Type': TYPES[path.extname(f)] || 'application/octet-stream' }).end(fs.readFileSync(f));
  });
  await new Promise(ok => server.listen(0, '127.0.0.1', ok));
  t.after(() => { server.close(); server.closeAllConnections(); });
  const child = spawn(process.execPath, [path.join(ROOT, 'tools', 'feature_inventory.mjs'), `http://127.0.0.1:${server.address().port}`, '--only', 'home'],
    { env: { ...process.env, ONE_SCREEN_FONT_ORIGINS: '', ...env }, windowsHide: true });
  // 测试自己超时的话，脚本和它开的浏览器还在：按 pid 收掉这棵进程树
  t.after(() => { if (child.exitCode === null) spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true }); });
  let out = '';
  for (const s of [child.stdout, child.stderr]) s.setEncoding('utf8').on('data', d => { out += d; });
  await new Promise(ok => child.on('close', ok));
  return out;
}

test('回首页：卡片还藏着时不去点，等露出来再点', { timeout: 300_000 }, async t => {
  const out = await inventory(t, { '/api/french/stats': 1000 }, { FEATURE_INVENTORY_RENDER_WAIT_MS: '20000' }); // 法语晚 1 秒回：两边的卡一直藏到那时
  assert.doesNotMatch(out, /元素不可见/);
  // 只列点完要跳页、再回首页的四项。没有 18：它只开合弹窗，不回首页；卡片藏着就去点它的话，上一行会报
  for (const n of [15, 16, 17, 19]) assert.match(out, new RegExp(`✓ 首页入口 ${n}：`), out);
});

test('点得过去但回首页超时：那一项不算过，带上现场', { timeout: 180_000 }, async t => {
  let n = 0; // 第几次打开首页：1 是脚本探测服务，2 是正式打开，3 是点完入口 15 回来——只有这次数据晚 12 秒（超过 10 秒的上限；一直不回会把后面几次打开也拖住）
  const out = await inventory(t, { '/': () => { n++; }, '/api/week': () => (n === 3 ? 12_000 : 0) }, { FEATURE_INVENTORY_RENDER_WAIT_MS: '10000' });
  assert.match(out, /✗ 首页入口 15：.*\n.*超时（#\/）：.*CPU \d+%，可用内存/, out);
});

test('首页等超时：打印各文件的等连接、首字节、完成时间，和当时的 CPU、可用内存', { timeout: 120_000 }, async t => {
  const out = await inventory(t, { '/home.css': 700, '/api/week': Infinity }, { FEATURE_INVENTORY_RENDER_WAIT_MS: '10000' });
  const line = out.split('\n').find(l => l.includes('等待 #app 渲染超时（#/）')) ?? '';
  assert.match(line, /CPU \d+%，可用内存 \d+(\.\d+)?G/, out);
  const [, start, sent, first, end] = line.match(/\/home\.css (\d+)\/(\d+)\/(\d+)\/(\d+)/)?.map(Number) ?? assert.fail(`没有 home.css 的耗时：${line}`);
  assert.ok(start <= sent && first - sent >= 690 && end >= first, `home.css 晚 700 毫秒才回，印出来是 ${start}/${sent}/${first}/${end}`);
  assert.match(line, /\/app\.js \d+\/\d+\/\d+\/\d+/);
});

test('页面卡死：等超时照样报出来，现场写读不到', { timeout: 120_000 }, async t => {
  const out = await inventory(t, { '/app.js': 'for (;;);' }, { FEATURE_INVENTORY_RENDER_WAIT_MS: '5000' });
  assert.match(out, /等待 #app 渲染超时（#\/）：.*读不到（页面没回应）/, out);
});
