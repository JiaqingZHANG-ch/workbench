// tools/shot.mjs 的安全边界与基本功能自测：
// 绝不碰真服 8790：把 tools/ 复制到临时目录、把禁用端口换成随机空闲替身端口（trap），在替身上验证拦截。
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const browserEnv = process.env.ONE_SCREEN_BROWSER === undefined && fs.existsSync(CHROME) ? { ONE_SCREEN_BROWSER: CHROME } : {};
const HELPER = new URL('../tools/browser_helper.mjs', import.meta.url).href;
const probe = spawnSync(process.execPath, ['--input-type=module', '-e', `(await import(${JSON.stringify(HELPER)})).findBrowser()`], { encoding: 'utf8' });
const skip = probe.status === 2 && /找不到 Edge 或 Chrome/.test(probe.stderr) && '跳过：这台机器找不到 Edge 或 Chrome';

const listen = handler => new Promise(ok => { const s = http.createServer(handler).listen(0, '127.0.0.1', () => ok(s)); });
const pngsIn = dir => (fs.existsSync(dir) ? fs.readdirSync(dir).filter(f => f.endsWith('.png')).sort() : []);

describe('tools/shot.mjs 防护与功能', { skip }, () => {
  let dir, trap, server, closedPort, banned, base;
  const trapHits = [];
  const serverHits = [];
  let afterProbeCount = 0;

  // 把 tools/shot.mjs 与 tools/browser_helper.mjs 复制到临时目录，替换禁用端口为替身端口，并阻断真实外网 DNS
  function copyTools(name, { fast = true } = {}) {
    const to = path.join(dir, name);
    fs.mkdirSync(to, { recursive: true });
    for (const f of ['shot.mjs', 'browser_helper.mjs']) {
      let code = fs.readFileSync(new URL(`../tools/${f}`, import.meta.url), 'utf8');
      code = code.replaceAll('8790', banned);
      // 并进脚本自己那条规则：同名参数只认最后一条；也不能用 EXCLUDE 放行本机，它会连禁用端口的改道一起放过
      if (f === 'browser_helper.mjs') assert.ok(code.includes('${sink.address().port}`'), 'browser_helper.mjs 的 host-resolver-rules 变了，这里要跟着改');
      code = code.replaceAll('${sink.address().port}`', '${sink.address().port} , MAP 127.0.0.1 127.0.0.1 , MAP localhost 127.0.0.1 , MAP * ~NOTFOUND`');
      if (fast && f === 'shot.mjs') {
        code = code.replace(/\b3500\b/g, '500').replace(/\b600\b/g, '100');
      }
      fs.writeFileSync(path.join(to, f), code);
    }
    return path.join(to, 'shot.mjs');
  }

  function runShot(script, args, envExtra = {}) {
    return new Promise(ok => {
      const p = spawn(process.execPath, [script, ...args], {
        timeout: 90000,
        env: { ...process.env, ...browserEnv, ...envExtra },
      });
      let out = '', err = '';
      p.stdout.on('data', d => { out += d; });
      p.stderr.on('data', d => { err += d; });
      p.on('close', code => ok({ code, out, err, all: out + err }));
    });
  }

  before(async () => {
    dir = fs.mkdtempSync(path.join(os.tmpdir(), 'shot-test-'));

    // 替身「8790」：只要收到任何 HTTP 请求或 WebSocket 升级就记下来
    trap = await listen((req, res) => {
      trapHits.push(`HTTP ${req.method} ${req.url}`);
      res.setHeader('content-type', 'text/html; charset=utf-8');
      res.end('<!doctype html><h1>TRAP</h1>');
    });
    trap.on('upgrade', (req, sock) => {
      trapHits.push(`WS ${req.url}`);
      sock.destroy();
    });
    banned = String(trap.address().port);

    // 找一个确定没在监听的空闲端口（测试服没开）
    const tmp = await listen((q, r) => r.end());
    closedPort = tmp.address().port;
    await new Promise(ok => tmp.close(ok));

    // 假测试服：提供各种重定向、延迟跳转、外链与正常页面
    server = await listen((req, res) => {
      serverHits.push(`${req.method} ${req.url}`);
      const u = new URL(req.url, 'http://127.0.0.1');
      if (u.pathname === '/redir-once') {
        res.writeHead(302, { Location: `http://127.0.0.1:${banned}/from-302` });
        return res.end();
      }
      if (u.pathname === '/redir-hop1') {
        res.writeHead(302, { Location: '/redir-hop2' });
        return res.end();
      }
      if (u.pathname === '/redir-hop2') {
        res.writeHead(302, { Location: `http://127.0.0.1:${banned}/from-302-chain` });
        return res.end();
      }
      if (u.pathname === '/redir-after-probe') {
        afterProbeCount++;
        if (afterProbeCount === 1) {
          res.setHeader('content-type', 'text/html; charset=utf-8');
          return res.end('<!doctype html><h1>ok on probe</h1>');
        }
        res.writeHead(302, { Location: '/redir-hop2' });
        return res.end();
      }
      if (u.pathname === '/jump-loc-2s') {
        res.setHeader('content-type', 'text/html; charset=utf-8');
        return res.end(`<!doctype html><h1>2s jump</h1><script>setTimeout(() => { location.href = 'http://127.0.0.1:${banned}/from-loc-2s'; }, 2000);</script>`);
      }
      if (u.pathname === '/jump-meta') {
        res.setHeader('content-type', 'text/html; charset=utf-8');
        return res.end(`<!doctype html><meta http-equiv="refresh" content="0;url=http://127.0.0.1:${banned}/from-meta"><h1>meta jump</h1>`);
      }
      if (u.pathname === '/ws-banned') {
        res.setHeader('content-type', 'text/html; charset=utf-8');
        return res.end(`<!doctype html><h1>ws</h1><script>new WebSocket('ws://127.0.0.1:${banned}/ws');</script>`);
      }
      if (u.pathname === '/normal') {
        res.setHeader('content-type', 'text/html; charset=utf-8');
        return res.end(`<!doctype html><html><head>
          <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter">
          <link rel="preconnect" href="https://fonts.gstatic.com">
          <style>body{margin:0;height:2400px}#target{margin-top:1600px;height:40px}</style>
        </head><body>
          <div id="info"></div>
          <img src="https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg" alt="">
          <img src="https://blocked.example/secret.png" alt="">
          <div id="target">TARGET</div>
          <script>
            document.getElementById('info').textContent = location.search + '|' + location.hash;
            window.addEventListener('scroll', () => { if (window.scrollY > 0) fetch('/scrolled'); }, { once: true });
            fetch('/record?q=' + encodeURIComponent(location.search + '|' + location.hash));
            fetch('/api/write', { method: 'POST', body: '{}' }).catch(() => {});
          </script>
        </body></html>`);
      }
      res.writeHead(200, { 'content-type': 'text/plain' });
      res.end('ok');
    });
    base = `http://127.0.0.1:${server.address().port}`;
  });

  after(async () => {
    for (const s of [server, trap]) { s?.closeAllConnections(); s?.close(); }
    if (dir) fs.rmSync(dir, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  });

  test('端口绕法（:08790、localhost:8790、127.1:8790）一律退出码 2、不连替身、不留截图', async () => {
    const script = copyTools('port-bypass');
    const urls = [
      `http://127.0.0.1:0${banned}`,
      `http://127.0.0.1:0${banned}/#/french`,
      `http://localhost:${banned}`,
      `localhost:${banned}`,
      `http://127.1:${banned}`,
      `127.1:${banned}`,
      `http://127.1:0${banned}`,
    ];
    for (let i = 0; i < urls.length; i++) {
      const outDir = path.join(dir, `out-port-${i}`);
      const beforeHits = trapHits.length;
      const r = await runShot(script, [urls[i], outDir]);
      assert.equal(r.code, 2, `${urls[i]} 应退出 2，实际 ${r.code}\n${r.all}`);
      assert.equal(trapHits.length, beforeHits, `${urls[i]} 连上了替身端口：${JSON.stringify(trapHits.slice(beforeHits))}`);
      assert.deepEqual(pngsIn(outDir), [], `${urls[i]} 留下了截图`);
    }
  });

  test('测试服 302 单跳、302 连跳两次、探测后浏览器内 302 跳到禁用端口：退出码 2、不连替身、不留截图', async () => {
    const script = copyTools('redir');
    for (const p of ['/redir-once', '/redir-hop1', '/redir-after-probe']) {
      const outDir = path.join(dir, `out-${p.slice(1)}`);
      const beforeHits = trapHits.length;
      const r = await runShot(script, [`${base}${p}`, outDir]);
      assert.equal(r.code, 2, `${p} 应退出 2，实际 ${r.code}\n${r.all}`);
      assert.equal(trapHits.length, beforeHits, `${p} 连上了替身端口：${JSON.stringify(trapHits.slice(beforeHits))}`);
      assert.deepEqual(pngsIn(outDir), [], `${p} 留下了截图`);
    }
  });

  test('页面加载 2 秒后 location.href 跳禁用端口：退出码 2、不连替身、不留截图', async () => {
    const script = copyTools('loc-2s', { fast: false }); // 保留完整 3500ms 等待，覆盖 2 秒后跳转
    const outDir = path.join(dir, 'out-loc-2s');
    const beforeHits = trapHits.length;
    const r = await runShot(script, [`${base}/jump-loc-2s`, outDir, '--desktop']);
    assert.equal(r.code, 2, `2s location 跳转应退出 2，实际 ${r.code}\n${r.all}`);
    assert.equal(trapHits.length, beforeHits, `2s location 跳转连上了替身端口：${JSON.stringify(trapHits.slice(beforeHits))}`);
    assert.deepEqual(pngsIn(outDir), [], '2s location 跳转留下了截图');
  });

  test('页面 meta refresh 跳禁用端口：退出码 2、不连替身、不留截图', async () => {
    const script = copyTools('meta');
    const outDir = path.join(dir, 'out-meta');
    const beforeHits = trapHits.length;
    const r = await runShot(script, [`${base}/jump-meta`, outDir, '--desktop']);
    assert.equal(r.code, 2, `meta refresh 应退出 2，实际 ${r.code}\n${r.all}`);
    assert.equal(trapHits.length, beforeHits, `meta refresh 连上了替身端口：${JSON.stringify(trapHits.slice(beforeHits))}`);
    assert.deepEqual(pngsIn(outDir), [], 'meta refresh 留下了截图');
  });

  test('页面 WebSocket 连禁用端口：退出码 2、不连替身、不留截图', async () => {
    const script = copyTools('ws');
    const outDir = path.join(dir, 'out-ws');
    const beforeHits = trapHits.length;
    const r = await runShot(script, [`${base}/ws-banned`, outDir, '--desktop']);
    assert.equal(r.code, 2, `WebSocket 应退出 2，实际 ${r.code}\n${r.all}`);
    assert.equal(trapHits.length, beforeHits, `WebSocket 连上了替身端口：${JSON.stringify(trapHits.slice(beforeHits))}`);
    assert.deepEqual(pngsIn(outDir), [], 'WebSocket 留下了截图');
  });

  test('测试服没开：报错退出码 2，不能截空白页当成功', async () => {
    const script = copyTools('down');
    const outDir = path.join(dir, 'out-down');
    const r = await runShot(script, [`http://127.0.0.1:${closedPort}/#/french`, outDir]);
    assert.equal(r.code, 2, `测试服没开应退出 2，实际 ${r.code}\n${r.all}`);
    assert.deepEqual(pngsIn(outDir), [], '测试服没开却留下了截图');
  });

  test('正常用法：四尺寸/--desktop/--name/--scroll/带 ?v= 和 #/、拦非 GET、放行 Google Fonts 与 i.ytimg.com、打印被拦外站', async () => {
    const script = copyTools('normal');
    const outAll = path.join(dir, 'out-all');
    const hitsStart = serverHits.length;
    const r1 = await runShot(script, [`${base}/normal?v=42#/french`, outAll, '--name', 'fr', '--scroll', '#target']);
    assert.equal(r1.code, 0, r1.all);
    assert.deepEqual(pngsIn(outAll), ['fr-1280.png', 'fr-1440.png', 'fr-1912.png', 'fr-390.png']);

    const seen = serverHits.slice(hitsStart);
    assert.ok(seen.some(h => h === 'GET /record?q=%3Fv%3D42%7C%23%2Ffrench'), `未保留 ?v= 和 #/：${JSON.stringify(seen)}`);
    assert.ok(seen.some(h => h === 'GET /scrolled'), `--scroll 未把元素滚进视口：${JSON.stringify(seen)}`);
    assert.ok(!seen.some(h => h.startsWith('POST ')), `非 GET 请求没拦住：${JSON.stringify(seen)}`);

    // 未放行的外站被拦且打印出来；Google Fonts 与 i.ytimg.com 不在拦截列表里
    assert.match(r1.all, /blocked\.example/, `被拦外站未打印：\n${r1.all}`);
    assert.doesNotMatch(r1.all, /拦截[^\n]*i\.ytimg\.com/, `误拦了 i.ytimg.com：\n${r1.all}`);
    assert.doesNotMatch(r1.all, /拦截[^\n]*fonts\.googleapis\.com/, `误拦了 fonts.googleapis.com：\n${r1.all}`);
    assert.doesNotMatch(r1.all, /拦截[^\n]*fonts\.gstatic\.com/, `误拦了 fonts.gstatic.com：\n${r1.all}`);

    // --desktop 只截三种电脑尺寸，不截 390
    const outDesk = path.join(dir, 'out-desk');
    const r2 = await runShot(script, [`${base}/normal`, outDesk, '--desktop']);
    assert.equal(r2.code, 0, r2.all);
    assert.deepEqual(pngsIn(outDesk), ['shot-1280.png', 'shot-1440.png', 'shot-1912.png']);
  });
});
