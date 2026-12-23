// 浏览器层的 8790 拦截与关闭收尾：Worker、SharedWorker、Service Worker、预渲染、预取都不经过页面目标，页面里的拦截看不见它们。
// 绝不碰真服 8790：tools/ 复制到临时目录，禁用端口换成自己起的假服务（trap）的端口。
import { after, before, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { promisify } from 'node:util';
import { removeProfile } from '../tools/browser_helper.mjs';

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const browserEnv = process.env.ONE_SCREEN_BROWSER === undefined && fs.existsSync(CHROME) ? { ONE_SCREEN_BROWSER: CHROME } : {};
const HELPER = new URL('../tools/browser_helper.mjs', import.meta.url).href;
const probe = spawnSync(process.execPath, ['--input-type=module', '-e', `(await import(${JSON.stringify(HELPER)})).findBrowser()`], { encoding: 'utf8' });
const skip = probe.status === 2 && /找不到 Edge 或 Chrome/.test(probe.stderr) && '跳过：这台机器找不到 Edge 或 Chrome';

const listen = (handler, port = 0) => new Promise((ok, no) => { const s = http.createServer(handler).once('error', no).listen(port, '127.0.0.1', () => ok(s)); });
const pngsIn = dir => (fs.existsSync(dir) ? fs.readdirSync(dir).filter(f => f.endsWith('.png')).sort() : []);
// 后台连接用 localhost，预渲染、预取用 127.0.0.1：拦截规则改窄成只认其中一种写法就会红
const both = (port, tag) => `fetch('http://localhost:${port}/${tag}').catch(() => {}); new WebSocket('ws://localhost:${port}/${tag}');`;
const rules = (kind, url) => `<script type="speculationrules">${JSON.stringify({ [kind]: [{ urls: [url], eagerness: 'immediate' }] })}</script>`;
const BANNED_PAGES = {
  'worker-ws': p => `<script>new Worker(URL.createObjectURL(new Blob(["new WebSocket('ws://localhost:${p}/worker')"])))</script>`,
  'shared-worker': () => `<script>new SharedWorker('/s.js')</script>`,
  'service-worker': () => `<script>navigator.serviceWorker.register('/sw.js')</script>`,
  prerender: p => rules('prerender', `http://127.0.0.1:${p}/prerender`),
  prefetch: p => rules('prefetch', `http://127.0.0.1:${p}/prefetch`),
  'prerender-302': () => rules('prerender', '/r302?prerender'),
  'prefetch-302': () => rules('prefetch', '/r302?prefetch'),
};

test('删临时目录：还有进程在往里写也删得掉', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'browser-guard-rm-')), sub = path.join(dir, 'Default');
  const writer = spawn(process.execPath, ['-e', `const fs = require('fs'), end = Date.now() + 1500; let i = 0;
    while (Date.now() < end) { try { fs.mkdirSync(process.argv[1]); } catch {} try { fs.writeFileSync(process.argv[1] + '/' + i++ % 50, 'x'); } catch {} }`, sub], { stdio: 'ignore' });
  const exited = new Promise(ok => writer.on('exit', ok));
  while (!fs.existsSync(sub)) await new Promise(ok => setTimeout(ok, 20));
  await removeProfile(dir, Date.now() + 8000);
  await exited;
  assert.ok(!fs.existsSync(dir), '临时目录还在');
});

// 两条一起跑，同时最多开四个浏览器；万一有命中，看命中的路径就知道是哪一条
describe('浏览器层拦 8790、关闭收尾', { skip, concurrency: 2 }, () => {
  let dir, trap, server, banned, base;
  const hits = [];

  before(async () => {
    dir = fs.mkdtempSync(path.join(os.tmpdir(), 'browser-guard-test-'));
    fs.writeFileSync(path.join(dir, 'axe.js'), 'globalThis.axe = { run: async () => ({ violations: [] }) };');
    const onPage = (req, res) => {
      const u = new URL(req.url, 'http://127.0.0.1');
      if (u.pathname === '/r302') { res.writeHead(302, { Location: `http://127.0.0.1:${banned}/from${u.search}` }); return res.end(); }
      if (/^\/sw?\.js$/.test(u.pathname)) { res.setHeader('content-type', 'text/javascript'); return res.end(both(banned, u.pathname.slice(1))); }
      const name = u.pathname.split('/')[1];
      const post = name === 'post' ? `<script>fetch('/api/x', { method: 'POST' }).catch(() => {})</script>` : '';
      res.setHeader('content-type', 'text/html; charset=utf-8');
      res.end(`<!doctype html><html lang="zh"><meta charset="utf-8"><title>工作台</title><link rel="icon" href="data:,"><body class="settled" data-m="x">
<aside id="side"></aside><main id="app"></main><script>document.querySelector('#app').innerHTML = '<h1>页</h1>'</script>${BANNED_PAGES[name]?.(banned) ?? post}</body></html>`);
    };
    // 测试服端口的数字里要含禁用端口（像 18790 含 8790），所以禁用端口取四位、测试服在前面加 1
    for (let i = 0; !server; i++) {
      const p = 2000 + Math.floor(Math.random() * 3500);
      try {
        trap = await listen((q, r) => { hits.push(`HTTP ${q.url}`); r.end('TRAP'); }, p);
        server = await listen(onPage, 10000 + p);
      } catch (e) { trap?.close(); if (i > 20) throw e; }
    }
    trap.on('upgrade', (q, sock) => { hits.push(`WS ${q.url}`); sock.destroy(); });
    trap.on('connection', () => hits.push('TCP 连接')); // 只连不发请求（预连接）也算碰到
    banned = String(trap.address().port);
    base = `http://127.0.0.1:${server.address().port}`;
  });

  after(async () => {
    for (const s of [server, trap]) { s?.closeAllConnections(); s?.close(); }
    if (dir) await removeProfile(dir, Date.now() + 10000); // 机器忙时可能还锁着，删不掉也不算测试失败
  });

  const STUCK = ['cdp.send("Browser.close")', '(console.error("卡住于 " + Date.now()), new Promise(() => {}))'];
  // 每次跑都有自己的系统临时目录（seed 先往里放东西），跑完看里面剩没剩 profile、有没有进程还在用它
  // inject 把脚本里的几句换掉，用来造出浏览器崩掉这类情况
  async function run(tool, page, { hang = false, inject = [], seed } = {}) {
    const to = fs.mkdtempSync(path.join(dir, `${tool}-${page}-`)), tmp = path.join(to, 'tmp'), out = path.join(to, 'out');
    fs.mkdirSync(tmp);
    await seed?.(tmp);
    const swaps = [['8790', banned], ['sleep(3000)', 'sleep(1200)'], ['waitUnlessHit(3500)', 'waitUnlessHit(1200)'],
      ['${sink.address().port}`', '${sink.address().port} , MAP 127.0.0.1 127.0.0.1 , MAP * ~NOTFOUND`']]; // 别的域名一律解析不了，测试不外连
    // 卡住的用例从 Browser.close 卡住那一刻量到脚本退出：启动和截图的快慢随机器忙闲变，不算在内；页面等待缩短只为测试快些
    if (hang) inject = [STUCK, ...inject];
    if (hang) swaps.unshift(['sleep(3000)', 'sleep(500)'], ['waitUnlessHit(3500)', 'waitUnlessHit(500)'], ['waitUnlessHit(600)', 'waitUnlessHit(100)']);
    let code = [`${tool}.mjs`, 'browser_helper.mjs', 'tool_home.mjs'].map(f => [f, fs.readFileSync(new URL(`../tools/${f}`, import.meta.url), 'utf8')]);
    for (const [a] of inject) assert.ok(code.some(([, c]) => c.includes(a)), `tools/ 里找不到「${a}」，这里要跟着改`);
    swaps.unshift(...inject);
    for (const [a, b] of swaps) code = code.map(([f, c]) => [f, c.replaceAll(a, b)]);
    for (const [f, c] of code) fs.writeFileSync(path.join(to, f), c);
    const args = tool === 'shot' ? [`${base}/${page}`, out, '--desktop'] : [`${base}/${page}`, '--only', 'week'];
    const r = await new Promise(ok => {
      const p = spawn(process.execPath, [path.join(to, `${tool}.mjs`), ...args], { timeout: 60000, env: { ...process.env, ...browserEnv, TEMP: tmp, TMP: tmp, TMPDIR: tmp, AXE_JS: path.join(dir, 'axe.js') } });
      let text = '';
      p.stdout.on('data', d => { text += d; });
      p.stderr.on('data', d => { text += d; });
      p.on('close', status => ok({ code: status, text }));
    });
    const exitAt = Date.now();
    // 目录和进程分开算：机器忙时目录可能删不掉，报了那一句就不算错；没报又留着才算（silentLeft）
    const silentLeft = /临时目录没删掉/.test(r.text) ? [] : fs.readdirSync(tmp).filter(f => /^(shot|a11y)-/.test(f));
    return { ...r, tmp, exitAt, stuckMs: exitAt - Number(/(?:卡住|崩)于 (\d+)/.exec(r.text)?.[1]), pngs: pngsIn(out), silentLeft };
  }
  // 命令行里带着这个临时目录的进程（子进程也带），就是这次运行自己起的浏览器。脚本退出后反复查，没了就返回空，到 limit 还活着就清掉、返回细节；seen 记下每个是什么、第几毫秒查时已经没了。
  // 列出来以后再逐个问系统结束没有，不等进程表清空：CPU 占满时，已经结束的进程还会在表里留二十几秒，算进去就误红。
  // 按开始查的时刻算：机器忙时 powershell 自己要跑好几秒，不能算在浏览器头上
  const browsersLeft = async r => (await watchBrowsers(r, 10000)).left;
  async function watchBrowsers({ tmp, exitAt }, limit) {
    const seen = new Map();
    for (;;) {
      const asked = Date.now();
      const { stdout } = await promisify(execFile)('powershell', ['-NoProfile', '-Command',
        `Get-CimInstance Win32_Process -Filter "Name='chrome.exe' or Name='msedge.exe'" | Where-Object { $_.CommandLine -like '*${path.basename(path.dirname(tmp))}*' } | ForEach-Object { "$($_.ProcessId) $($_.ThreadCount) $($_.CommandLine)" }`]);
      const left = [...stdout.matchAll(/^(\d+) (\d+) (.*)$/gm)].map(([, pid, threads, cmd]) => ({ pid: Number(pid), threads: Number(threads), type: /--type=([\w-]+)/.exec(cmd)?.[1] ?? '主进程', profile: /--user-data-dir=("[^"]*"|[^\s"]+)/.exec(cmd)?.[1] }))
        .filter(({ pid }) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code !== 'ESRCH'; } }); // 只有 ESRCH 是已经结束，EPERM 之类都算还活着
      for (const { pid, type } of left) if (!seen.has(pid)) seen.set(pid, { type });
      for (const [pid, s] of seen) if (!left.some(l => l.pid === pid)) s.goneMs ??= asked - exitAt;
      if (!left.length) return { left, seen };
      if (asked - exitAt >= limit) {
        for (const { pid } of left) { try { process.kill(pid); } catch {} } // 断言失败也别把自己起的浏览器留下
        return { left, seen };
      }
      await new Promise(ok => setTimeout(ok, 500));
    }
  }

  test('浏览器被强杀：全局原子表里不出现带这次随机目录名的名字（漏满了全电脑的截图粘贴都会失败）', { skip: process.platform !== 'win32' && '跳过：原子表只有 Windows 有' }, async () => {
    const prefix = `wb-atom-${Date.now().toString(36)}-`, tmp = fs.mkdtempSync(path.join(dir, 'atom-'));
    // 不用 spawnSync：假测试服也在这个进程里，整个进程一停，并行的那条会连不上
    const exec = promisify(execFile);
    const forceKill = pid => exec('taskkill', ['/PID', String(pid), '/T', '/F']).then(() => '', e => e.message); // 只结束自己起的这一棵进程树
    const p = spawn(process.execPath, ['--input-type=module', '-e', `await (await import(${JSON.stringify(HELPER)})).launchHeadlessBrowser(${JSON.stringify(prefix)}); console.log('开好了')`],
      { timeout: 60000, env: { ...process.env, ...browserEnv, TEMP: tmp, TMP: tmp, TMPDIR: tmp }, stdio: ['ignore', 'pipe', 'pipe'] });
    try {
      let text = '';
      p.stderr.on('data', d => { text += d; });
      const exited = new Promise(ok => p.once('exit', () => ok(true)));
      const opened = await Promise.race([new Promise(ok => p.stdout.once('data', () => ok(true))), exited.then(() => false)]);
      assert.ok(opened, `浏览器没开起来：${text}`);
      const said = await forceKill(p.pid);
      assert.ok(await Promise.race([exited, new Promise(ok => setTimeout(ok, 30000, false).unref())]), `强杀后进程没退（${p.pid}）：${said}`);
    } finally {
      if (p.exitCode === null && p.signalCode === null) { await forceKill(p.pid); p.kill(); }
      // 主进程没了浏览器子进程可能还在：按命令行里的临时目录找出来清掉
      await browsersLeft({ tmp: path.join(tmp, 'x'), exitAt: Date.now() }).finally(() => removeProfile(tmp, Date.now() + 8000));
    }
    const py = `import ctypes;k=ctypes.WinDLL('kernel32');b=ctypes.create_unicode_buffer(256);print(chr(10).join(b.value for i in range(0xC000,0x10000) if k.GlobalGetAtomNameW(i,b,256)))`;
    const { stdout } = await exec('python', ['-X', 'utf8', '-c', py], { maxBuffer: 1e8 }); // 退出码非 0、输出超限都会抛错
    const atoms = stdout.split(/\r?\n/).filter(Boolean);
    assert.ok(16384 - atoms.length >= 100, `原子表快满（${atoms.length}/16384），测不了：新名字写不进去，旧代码也会通过`);
    const bare = s => s.replace(/[^A-Za-z0-9]/g, ''); // 浏览器起名时会去掉目录名里的 - 之类
    assert.deepEqual(atoms.filter(n => bare(n).includes(bare(prefix))), [], '出现了带随机目录名的名字');
    assert.ok(atoms.some(n => n.endsWith('.ud.Default')), '读到的原子表里没有浏览器固定用的名字，这条测试没量到东西');
  });

  for (const page of Object.keys(BANNED_PAGES)) {
    test(`${page} 连禁用端口：假服务零命中，两个脚本都报错退出，不留截图`, async () => {
      const from = hits.length;
      const [shot, a11y] = await Promise.all([run('shot', page), run('a11y_check', page)]);
      assert.deepEqual({ hits: hits.slice(from), shot: shot.code, a11y: a11y.code, pngs: shot.pngs }, { hits: [], shot: 2, a11y: 2, pngs: [] }, shot.text + a11y.text);
      for (const r of [shot, a11y]) assert.match(r.text, new RegExp(`禁止连接 ${banned}（真库服务），已停下`));
    });
  }

  for (const [page, code, pngs] of [['ok', 0, 3], ['worker-ws', 2, 0]]) {
    test(`Browser.close 永不返回（${page}）：卡住后很快结束，浏览器进程随后都没了，临时目录删掉或报一句，退出码和截图不受影响`, async t => {
      const all = await Promise.all([run('shot', page, { hang: true }), run('a11y_check', page, { hang: true })]);
      const left = await Promise.all(all.map(browsersLeft));
      t.diagnostic(`卡住到退出：${all.map(r => `${r.stuckMs}ms`).join('、')}`);
      // 平常 10 秒内结束；上限放到 20 秒，机器占满时不误红
      assert.deepEqual(all.map((r, i) => ({ code: r.code, inTime: r.stuckMs < 20000, silentLeft: r.silentLeft, left: left[i], pngs: r.pngs.length })),
        [pngs, 0].map(n => ({ code, inTime: true, silentLeft: [], left: [], pngs: n })), all.map(r => `${r.stuckMs}ms ${r.text}`).join('\n'));
    });
  }

  test('浏览器怎么也结束不掉：说一句，以非 0 退出，不会安静退出 0', async () => {
    const inject = [['spawn("taskkill", ["/PID", String(browser.pid), "/T", "/F"]', 'spawn("cmd", ["/c", "exit 1"]'], ['browser.kill()', 'false']];
    const all = await Promise.all([run('shot', 'ok', { hang: true, inject }), run('a11y_check', 'ok', { hang: true, inject: [...inject, ['process.exit(missed ? 3 : failed ? 1 : 0)', 'process.exit(3)']] })]);
    await Promise.all(all.map(browsersLeft)); // 只为清掉。这条故意不结束浏览器，留下的子进程不是脚本漏收的，不判红
    assert.deepEqual(all.map(r => ({ code: r.code, said: /浏览器没关掉/.test(r.text) })), [{ code: 2, said: true }, { code: 3, said: true }], all.map(r => `${r.code} ${r.stuckMs}ms ${r.text}`).join('\n'));
  });

  test('页面打开后浏览器崩了：两个脚本自己以非 0 退出，不会一直挂着', async t => {
    const inject = [['return { cdp, close };', `cdp.on("Page.frameNavigated", p => { if (/^http/.test(p.frame.url)) { console.error("崩于 " + Date.now()); browser.kill(); } });
    return { cdp, close };`]];
    const all = await Promise.all([run('shot', 'ok', { inject }), run('a11y_check', 'ok', { inject })]);
    // 残留不判红：崩溃是测试自己造的，脚本没机会收子进程，它们退得多快是浏览器的事；脚本该收的由「永不返回」那条管
    const watched = await Promise.all(all.map(r => watchBrowsers(r, 30000)));
    for (const [i, { seen }] of watched.entries()) {
      t.diagnostic(`${['shot', 'a11y_check'][i]} 退出后还剩 ${seen.size} 个：${[...seen].map(([pid, s]) => `${s.type}(${pid}) ${s.goneMs === undefined ? '30 秒还没退，已清掉' : `${(s.goneMs / 1000).toFixed(1)} 秒时已自己退`}`).join('、') || '无'}`);
    }
    t.diagnostic(`崩掉到退出：${all.map(r => `${r.stuckMs}ms，退出码 ${r.code}`).join('、')}`);
    // 到 60 秒还不退会被外层结束，那时 code 是 null，照样红。不卡更短的时间：平常一两秒，CPU 占满时要等系统收完死掉的浏览器，二十几秒
    assert.deepEqual(all.map(r => r.stuckMs >= 0 && r.code > 0), [true, true], all.map(r => `${r.code} ${r.stuckMs}ms ${r.text}`).join('\n'));
  });

  test('浏览器一启动就退了：它的 PID 已经归了别的进程，收尾不能把那个进程停掉', async () => {
    const other = spawn(process.execPath, ['-e', 'process.stdin.pipe(process.stdout)'], { stdio: ['pipe', 'pipe', 'ignore'] });
    other.stdin.on('error', () => {});
    const gone = new Promise(ok => other.once('exit', () => ok('被停掉了')));
    try {
      const r = await run('shot', 'ok', { inject: [['const port = await waitDevtoolsPort(profile);', `browser.kill(); await new Promise(r => browser.once("exit", r));
    Object.defineProperty(browser, "pid", { value: ${other.pid} }); throw new Error("浏览器一启动就退了");`]] });
      other.stdin.write('x');
      const state = await Promise.race([gone, new Promise(ok => other.stdout.once('data', () => ok('还在')))]);
      assert.deepEqual({ failed: r.code > 0, state }, { failed: true, state: '还在' }, r.text);
      assert.match(r.text, /浏览器一启动就退了/);
    } finally { other.kill(); }
  });

  test('测试服端口的数字里含禁用端口：页面里被拦的 POST 不算碰了禁用端口', async () => {
    const [shot, a11y] = await Promise.all([run('shot', 'post'), run('a11y_check', 'post')]);
    assert.deepEqual({ shot: shot.code, pngs: shot.pngs.length, a11y: a11y.code }, { shot: 0, pngs: 3, a11y: 0 }, shot.text + a11y.text);
  });

  test('同时跑两个脚本：一个碰了禁用端口，另一个不受影响，都收拾干净', async () => {
    const [bad, good] = await Promise.all([run('shot', 'worker-ws'), run('a11y_check', 'ok')]);
    const left = await Promise.all([bad, good].map(browsersLeft));
    assert.deepEqual({ codes: [bad.code, good.code], silentLeft: [bad.silentLeft, good.silentLeft], left }, { codes: [2, 0], silentLeft: [[], []], left: [[], []] }, bad.text + good.text);
  });

  test('启动时顺手删旧临时目录：只删自己前缀、随机尾巴、超过 24 小时、里面是浏览器数据的真目录，删不掉就跳过', async () => {
    const outside = fs.mkdtempSync(path.join(dir, 'outside-')), old = new Date(Date.now() - 25 * 3600e3), recent = new Date(Date.now() - 23 * 3600e3);
    fs.writeFileSync(path.join(outside, 'keep.txt'), 'x');
    let busy;
    const r = await run('shot', 'ok', { seed: async tmp => {
      const at = name => path.join(tmp, name);
      for (const name of ['shot-AAbusy', 'shot-Old123', 'shot-New123', 'a11y-Old123', 'shot-Old1234', 'shot-test-Old123']) {
        fs.mkdirSync(at(`${name}/Default`), { recursive: true });
        fs.writeFileSync(at(`${name}/Default/x`), 'x');
      }
      // 现在的布局：浏览器数据在里面的 ud 子目录，按 ud 的时间算新旧
      for (const name of ['shot-Ud2501', 'shot-Ud2301', 'shot-UdLive']) {
        fs.mkdirSync(at(`${name}/ud/Default`), { recursive: true });
        fs.writeFileSync(at(`${name}/ud/Default/x`), 'x');
      }
      fs.mkdirSync(at('shot-review/notes'), { recursive: true }); // 手工建的，名字正好对得上
      fs.symlinkSync(outside, at('shot-Old123/link'), 'junction'); // 旧目录里面的链接也不能跟出去
      fs.symlinkSync(outside, at('shot-Link12'), 'junction');
      fs.writeFileSync(at('shot-File12'), 'x');
      busy = spawn(process.execPath, ['-e', 'console.log(1); setInterval(() => {}, 1000)'], { cwd: at('shot-AAbusy'), stdio: ['ignore', 'pipe', 'ignore'] }); // 占着当前目录，删不掉
      await new Promise(ok => busy.stdout.once('data', ok));
      fs.utimesSync(outside, old, old);
      for (const name of fs.readdirSync(tmp)) { const t = ['shot-New123', 'shot-Ud2301'].includes(name) ? recent : old; fs.lutimesSync(at(name), t, t); }
      for (const [name, t] of [['shot-Ud2501', old], ['shot-Ud2301', recent], ['shot-UdLive', recent]]) fs.utimesSync(at(`${name}/ud`), t, t);
      assert.ok(Date.now() - fs.lstatSync(at('shot-Link12')).mtimeMs > 24 * 3600e3, '链接本身也得是旧的，不然测不出');
    } });
    const names = fs.readdirSync(r.tmp).filter(f => /Old1|New1|Link1|File1|AAbusy|review|Ud2|UdLive/.test(f)).sort(); // 不算这次运行自己的 profile
    busy.kill();
    assert.deepEqual({ code: r.code, names, outside: fs.readdirSync(outside) },
      { code: 0, names: ['a11y-Old123', 'shot-AAbusy', 'shot-File12', 'shot-Link12', 'shot-New123', 'shot-Old1234', 'shot-Ud2301', 'shot-UdLive', 'shot-review', 'shot-test-Old123'], outside: ['keep.txt'] }, r.text);
    assert.doesNotMatch(r.text, /AAbusy|EBUSY|EPERM/);
  });
});
