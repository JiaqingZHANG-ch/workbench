// tools/a11y_check.mjs 的命令行：默认地址、默认页面和尺寸、拒绝 8790、连不上不许算过。
// 每次都把 fetch 换成假的（--import），脚本不管写成什么样都连不到任何服务，也就碰不到 8790；连不上时脚本在开浏览器之前就结束。
// 文件后半段真开浏览器：查的是本机随机端口上的几行假页面，axe 也是假的，不起工作台。
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { localExtra } from '../tools/browser_helper.mjs';

const SCRIPT = fileURLToPath(new URL('../tools/a11y_check.mjs', import.meta.url));
const DOWN = 'globalThis.fetch = async u => { throw new Error("想连 " + u); };';
const redirect = to => `globalThis.fetch = async () => new Response(null, { status: 302, headers: { location: ${JSON.stringify(to)} } });`;
function run(args, stub = DOWN) {
  // AXE_JS 指到一个存在的文件就行：没装 axe-core 的机器也能跑
  const r = spawnSync(process.execPath, ['--import', 'data:text/javascript,' + encodeURIComponent(stub), SCRIPT, ...args],
    { encoding: 'utf8', timeout: 60000, env: { ...process.env, AXE_JS: SCRIPT } });
  return { code: r.status, out: r.stdout + r.stderr };
}
const PAGES = ['', 'week', 'review', 'gym', 'gym/train', 'learn', 'code', 'french', ...(localExtra.ROUTES ?? []), 'radar'];
// 本机可选页自己的假页面，没有就是空的
const CASES = new URL('local_a11y_cases.mjs', import.meta.url);
const { MISSED = {}, GOOD = {}, WORDS = [] } = fs.existsSync(CASES) ? await import(CASES) : {};
const names = o => Object.keys(o).map(k => k + ',').join('');
const SIZES = ['1440×900', '1912×914', '390×844'];

test('不带网址连的是 8791，不是 8790', () => {
  const { out } = run([]);
  assert.match(out, /想连 http:\/\/127\.0\.0\.1:8791\//);
  assert.doesNotMatch(out, /8790/);
});

test('默认每页 × 3 种尺寸，前沿页每种尺寸多查一次阅读层和一个领域页；连不上全标「没查到」，退出码 3', () => {
  const { code, out } = run([]);
  const rows = out.split('\n').filter(l => /^[✓✗?] /.test(l));
  const want = SIZES.flatMap(s => [...PAGES.map(p => `${s}  #/${p}`), `${s}  #/radar 阅读层`, `${s}  #/radar?d=（第一个有内容的）`]);
  assert.deepEqual(rows.map(l => l.replace(/^\S+ \S+ /, '').replace(/  没查到.*$/, '')), want);
  assert.ok(rows.every(l => l.startsWith('? ') && l.includes('没查到')), out);
  assert.equal(code, 3);
});

test('--only 只查点名的页；不带 radar 就没有阅读层和领域页', () => {
  const { out } = run(['http://127.0.0.1:8791', '--only', 'week,french']);
  assert.equal(out.split('\n').filter(l => l.startsWith('? ')).length, 6);
  assert.doesNotMatch(out, /阅读层|radar/);
});

test('指向 8790 的一律拒绝，退出码 2，一个请求都不发', () => {
  for (const u of ['http://127.0.0.1:8790', 'http://localhost:8790', 'http://[::1]:8790', 'HTTP://LocalHost:8790/', 'http://127.0.0.1:08790/#/week', 'http://127.1:8790', 'localhost:8790']) {
    const { code, out } = run([u]);
    assert.equal(code, 2, `${u} → ${code}\n${out}`);
    assert.doesNotMatch(out, /想连/, u);
  }
});

test('测试服重定向到 8790 也拒绝；重定向到别处算没查到', () => {
  for (const to of ['http://127.0.0.1:8790/', 'http://LOCALHOST:8790/', 'http://[::1]:8790/']) {
    const { code, out } = run(['http://127.0.0.1:8791'], redirect(to));
    assert.equal(code, 2, `${to} → ${code}\n${out}`);
    assert.match(out, /8790/);
  }
  assert.equal(run(['http://127.0.0.1:8791'], redirect('/login')).code, 3);
});

// ---- 真开浏览器 ----
// 假页面：路由 → #app 里的内容。文字照抄 web/pages/，原文改了下面第一个用例会红
const FAKE = {
  // 都该算「没查到」
  ...Object.fromEntries(Object.entries(MISSED).map(([k, [html]]) => ['#/' + k, html])),
  '#/home-radar': '<h1>主页</h1><div class="dw-dim">\n  读不到前沿雷达</div>',
  '#/blank': '',
  '#/axe-broken': '<h1>axe 跑到一半抛错</h1>',
  '#/turns-bad': '<h1>axe 跑的时候变成错误提示</h1>',
  '#/radar?d=old': '<div class="r-front" data-state="ready">改版前的标记</div>',
  // 有违规
  '#/gym': '<h1>健身</h1>',
  // 都该通过
  '#/': '<h1>主页</h1><div class="dw-dim">今天没有新内容</div>',
  '#/review': '<h1>复习</h1><p>没读到 课程权重.md，先按有清单的课列出来</p>',
  ...Object.fromEntries(Object.entries(GOOD).map(([k, html]) => ['#/' + k, html])),
  '#/known-only': '<h1>只有名单里的误报</h1>',
  // 页面里去连禁用端口（PORT 换成监听器的端口）
  '#/calls-banned': '<h1>偷偷连禁用端口</h1><img src="http://127.0.0.1:PORT/hit">',
  '#/ws-banned': '<h1>偷偷用 WebSocket 连禁用端口</h1>',
};
// 前沿页两种画好的标记（web/radar.js 的 overviewHtml、domainPageHtml）；领域页的 id 由 /api/radar/domains 给，第一个没内容，要跳过
const OV = opens => `<div class="r-ov" data-state="ready"><p>模型读不到图时怎么办</p><button data-open="1" ${opens ? 'onclick="rReader.show()"' : ''}>第一条</button></div>`;
const STAGE = '<nav class="r-tabs">领域</nav><div class="r-stage" data-state="ready"><button data-open="1">第一条</button></div>';
const DOMAINS = { domains: [{ id: 'none', items: [] }, { id: 'some', items: [{ id: '1' }] }] };
// 几台假测试服：api 是领域接口的内容（null = 500），over / domain 是总览和领域页画出来的东西，body 是阅读层正文
const SITES = {
  good: { api: DOMAINS, over: OV(true), domain: STAGE },
  back: { api: DOMAINS, over: OV(false), domain: OV(false) }, // 点了没反应；领域页退回了总览
  swap: { api: null, over: STAGE, domain: STAGE }, // 总览画成了领域页；接口坏了
  none: { api: { domains: [DOMAINS.domains[0]] }, over: OV(true), domain: STAGE, body: '<p class="r-det-loading">找不到该条目</p>' },
  jump: { jump: true, over: OV(true), domain: STAGE, body: '<p class="r-err-box">详情读取失败</p>' }, // 领域接口 302 去禁用端口；阅读层里是错误框
};
const AXE = `globalThis.axe = { run: async () => {
  const h = location.hash, name = 'label-content-name-mismatch', v = (id, ...t) => ({ id, impact: 'serious', nodes: t.map(x => ({ target: [x] })) });
  if (h === '#/axe-broken') throw new Error('假 axe 坏了');
  if (h === '#/turns-bad') document.querySelector('#app').innerHTML = '<div class="r-err-box">这一块读坏了</div>';
  return { violations: { '#/gym': [v(name, '.hg-water', '.not-listed'), v('color-contrast', '.gy-chart')], '#/known-only': [v(name, '.ai-net', '.hg-water', '.gy-chart')] }[h] || [] };
} };`;

// 优先用 Chrome：下面切断外站域名后它不再外连；Edge 主进程会自己连微软，没有开关能关
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const browserEnv = process.env.ONE_SCREEN_BROWSER === undefined && fs.existsSync(CHROME) ? { ONE_SCREEN_BROWSER: CHROME } : {};
// 先问脚本自己找不找得到浏览器；只有它明说找不到才跳过，别的毛病照常往下跑、照常红
const HELPER = new URL('../tools/browser_helper.mjs', import.meta.url).href;
const probe = spawnSync(process.execPath, ['--input-type=module', '-e', `(await import(${JSON.stringify(HELPER)})).findBrowser()`], { encoding: 'utf8' });
const skip = probe.status === 2 && /找不到 Edge 或 Chrome/.test(probe.stderr) && '跳过：这台机器找不到 Edge 或 Chrome，真开浏览器的用例没跑';

describe('真开浏览器查假页面', { skip }, () => {
  let dir, trap, runs;
  const sites = {};
  const hits = [];
  const listen = handler => new Promise(ok => { const s = http.createServer(handler).listen(0, '127.0.0.1', () => ok(s)); });
  const page = (site, port) => `<!doctype html><html lang="zh"><meta charset="utf-8"><title>工作台</title><link rel="icon" href="data:,">
<body class="settled"><aside id="side"></aside><main id="app"></main>
<dialog id="rReader"><p id="rRdLabel">详情</p><div id="rRdBody">${site.body || '正文'}</div></dialog>
<script>document.body.dataset.m = location.hash === '#/' ? 'today' : 'x';
document.querySelector('#app').innerHTML = ${JSON.stringify({ ...FAKE, '#/radar': site.over, '#/radar?d=some': site.domain }).replaceAll('PORT', port)}[location.hash];
if (location.hash === '#/ws-banned') new WebSocket('ws://127.0.0.1:' + ${JSON.stringify(port)} + '/ws');</script></body></html>`;

  // 跑的是 tools/ 的临时副本，只改等待时间等几处，再让浏览器解析不了外站域名（浏览器自己后台也会联网）；
  // 要换的字找不到就报错，免得悄悄跑成别的
  function start(name, swaps, base, only) {
    const to = path.join(dir, name), files = ['a11y_check.mjs', 'browser_helper.mjs', 'tool_home.mjs', 'local_extra.mjs'].filter(f => fs.existsSync(new URL(`../tools/${f}`, import.meta.url)));
    let code = files.map(f => fs.readFileSync(new URL(`../tools/${f}`, import.meta.url), 'utf8'));
    for (const [a, b] of [['sleep(3000)', 'sleep(200)'], ['sleep(1000)', 'sleep(100)'],
      // 并进脚本自己那条规则：同名参数只认最后一条；也不能用 EXCLUDE 放行本机，它会连禁用端口的改道一起放过
      ['${sink.address().port}`', '${sink.address().port} , MAP 127.0.0.1 127.0.0.1 , MAP * ~NOTFOUND`'], ...swaps]) {
      assert.ok(code.some(c => c.includes(a)), `tools/ 里找不到「${a}」，这里要跟着改`);
      code = code.map(c => c.replaceAll(a, b));
    }
    fs.mkdirSync(to);
    files.forEach((f, i) => fs.writeFileSync(path.join(to, f), code[i]));
    return new Promise(ok => {
      const p = spawn(process.execPath, [path.join(to, 'a11y_check.mjs'), base, '--only', only], { timeout: 90000, env: { ...process.env, ...browserEnv, AXE_JS: path.join(dir, 'axe.js') } });
      let out = '';
      p.stdout.on('data', d => { out += d; });
      p.stderr.on('data', d => { out += d; });
      p.on('close', code => ok({ code, out }));
    });
  }

  before(async () => {
    dir = fs.mkdtempSync(path.join(os.tmpdir(), 'a11y-test-'));
    fs.writeFileSync(path.join(dir, 'axe.js'), AXE);
    trap = await listen((q, r) => { hits.push(q.url); r.end(); });
    trap.on('upgrade', (q, sock) => { hits.push('WS ' + q.url); sock.destroy(); });
    const banned = String(trap.address().port);
    for (const [name, site] of Object.entries(SITES)) sites[name] = await listen((q, r) => {
      if (q.url === '/api/radar/domains' && site.jump) { r.writeHead(302, { Location: `http://127.0.0.1:${banned}/from-domains` }); return r.end(); }
      if (q.url === '/api/radar/domains') { r.statusCode = site.api ? 200 : 500; return r.end(JSON.stringify(site.api)); }
      r.setHeader('content-type', 'text/html; charset=utf-8'); r.end(page(site, banned));
    });
    const at = name => `http://127.0.0.1:${sites[name].address().port}`, quick = [['7000', '1000'], ['sizes: for (const s of SIZES)', 'sizes: for (const s of SIZES.slice(0, 1))']];
    // 每种情况各开一次浏览器，同时跑。「没查到」每页都要等满，所以只查一种尺寸、少等一会
    const [missed, swap, none, jump, bad, good, port, ws] = await Promise.all([
      start('missed', quick, at('back'), names(MISSED) + 'home-radar,blank,axe-broken,turns-bad,radar?d=old,radar'),
      start('swap', quick, at('swap'), 'radar'),
      start('none', quick, at('none'), 'radar'),
      start('jump', [...quick, ['8790', banned]], at('jump'), 'radar'),
      start('bad', [], at('good'), 'gym'),
      start('good', [], at('good'), ',review,' + names(GOOD) + 'known-only,radar'),
      start('port', [['8790', banned]], at('good'), 'calls-banned'),
      start('ws', [['8790', banned]], at('good'), 'ws-banned'),
    ]);
    runs = { missed, swap, none, jump, bad, good, port, ws };
  });
  after(async () => {
    for (const s of [...Object.values(sites), trap]) { s?.closeAllConnections(); s?.close(); }
    if (dir) fs.rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  });
  const isMissed = (what, why, name = 'missed') => {
    const row = runs[name].out.split('\n').find(l => l.includes(`  ${what}  `));
    assert.ok(row?.startsWith('? ') && row.includes(`没查到：${why}`), `${what} 应该是「没查到：${why}」\n${runs[name].out}`);
  };

  test('假页面里的文字和 web/pages/ 的原文一致', () => {
    for (const [f, ...words] of [...WORDS, ['today.js', '读不到前沿雷达'], ['review.js', '没读到 课程权重.md，先按有清单的课列出来'],
      ['../radar.js', '<div class="r-ov" data-state="ready">', '<div class="r-stage" data-state="ready">', 'data-open="'],
      ['radar.js', 'id="rReader"', 'id="rRdLabel"', 'id="rRdBody"', "className = 'r-err-box'", "className = 'r-det-loading'", '找不到该条目', '读取详情中…'],
      ['today.js', "className: 'ai-net'", "className: 'hg-water'"], ['gym.js', "className: 'gy-chart'"]]) {
      const code = fs.readFileSync(new URL(`../web/pages/${f}`, import.meta.url), 'utf8');
      for (const w of words) assert.ok(code.includes(w), `${f} 里没有「${w}」了，检查脚本认的文字和这里都要跟着改`);
    }
  });
  for (const [k, [, why]] of Object.entries(MISSED)) test(`可选页写着「${why}」算没查到（${k}）`, () => isMissed('#/' + k, `页面写着「${why}」`));
  test('首页前沿雷达卡读不到算没查到', () => isMissed('#/home-radar', '页面写着「读不到前沿雷达」'));
  test('页面没渲染算没查到', () => isMissed('#/blank', '页面没渲染'));
  test('阅读层没打开算没查到', () => isMissed('#/radar 阅读层', '阅读层没打开'));
  test('领域页退回总览算没查到：总览的标记不能顶替', () => isMissed('#/radar?d=some', '领域页没画出来'));
  test('总览画成了领域页也算没查到：领域页的标记不能顶替', () => isMissed('#/radar', '总览没画出来', 'swap'));
  test('只有改版前的标记算没查到', () => isMissed('#/radar?d=old', '领域页没画出来'));
  test('领域接口拿不到、没有一个领域有内容，都占一行报没查到', () => {
    isMissed('#/radar?d=（第一个有内容的）', '领域接口拿不到（HTTP 500）', 'swap');
    isMissed('#/radar?d=（第一个有内容的）', '没有一个领域有内容', 'none');
    assert.deepEqual([runs.swap.code, runs.none.code], [3, 3]);
  });
  test('阅读层里写着找不到该条目算没查到', () => isMissed('#/radar 阅读层', '阅读层写着「找不到该条目」', 'none'));
  test('阅读层里是错误框算没查到', () => isMissed('#/radar 阅读层', '阅读层写着「详情读取失败」', 'jump'));
  test('领域接口重定向到 8790：不跟过去，报没查到，退出码 3', () => {
    assert.deepEqual(hits.filter(h => h.includes('from-domains')), [], '跟着重定向连上了禁用端口');
    isMissed('#/radar?d=（第一个有内容的）', '领域接口拿不到（HTTP 302）', 'jump');
    assert.equal(runs.jump.code, 3, runs.jump.out);
  });
  test('axe 没跑起来算没查到', () => isMissed('#/axe-broken', 'axe 没跑起来（Error: 假 axe 坏了）'));
  test('查的中途变成错误提示算没查到', () => isMissed('#/turns-bad', '页面写着「这一块读坏了」'));
  test('有没查到的，退出码 3', () => assert.equal(runs.missed.code, 3, runs.missed.out));
  test('有违规退出码 1；误报名单只管名单里的元素和那一条规则', () => {
    const { code, out } = runs.bad;
    assert.equal(code, 1, out);
    assert.equal(out.match(/label-content-name-mismatch（serious）×1  \.not-listed$/gm)?.length, 3, out);
    assert.equal(out.match(/color-contrast（serious）×1  \.gy-chart$/gm)?.length, 3, out);
  });
  test('正常页面判通过，退出码 0：复习页的「没读到 课程权重.md」、标题中间的「读不到」、收起的别的警报、名单里的误报都不算；前沿页查了总览、阅读层、第一个有内容的领域', () => {
    const { code, out } = runs.good;
    assert.equal(code, 0, out);
    assert.equal(out.match(/^✓ /gm)?.length, (6 + Object.keys(GOOD).length) * SIZES.length, out);
    for (const what of ['#/radar', '#/radar 阅读层', '#/radar?d=some']) assert.equal(out.split('\n').filter(l => l.startsWith('✓ ') && l.endsWith(`  ${what}`)).length, SIZES.length, out);
  });
  test('页面里去连 8790：退出码 2，请求没发出去', () => {
    assert.deepEqual(hits.filter(h => !h.startsWith('WS ')), [], '禁用端口收到了请求');
    assert.equal(runs.port.code, 2, runs.port.out);
    assert.match(runs.port.out, /已停下/);
  });
  test('页面里用 WebSocket 连 8790：退出码 2，连接没发出去', () => {
    assert.deepEqual(hits.filter(h => h.startsWith('WS ')), [], '禁用端口收到了 WebSocket 连接');
    assert.equal(runs.ws.code, 2, runs.ws.out);
    assert.match(runs.ws.out, /已停下/);
  });
});
