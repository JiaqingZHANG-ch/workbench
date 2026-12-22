// 由 test_lesson_page.py 调用：node tests/lesson_page_browser.mjs <测试服地址>。开一次浏览器，把图文页的隔离、高度、兜底都走一遍
import assert from 'node:assert/strict';
import http from 'node:http';
import { launchHeadlessBrowser, sleep } from '../tools/browser_helper.mjs';

const base = process.argv[2];
const { cdp, close } = await launchHeadlessBrowser('wb-lesson-page-');
const ev = async expression => {
  const r = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const until = async (expression, why, ms = 8000) => {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) if (await ev(expression).catch(() => false)) return;
  const at = await ev(`(r => r && [r.top, r.height, innerHeight])(document.querySelector('iframe.ls-page')?.getBoundingClientRect())`).catch(() => null);
  assert.fail(`等不到：${why}（${expression}）；图文框 [上边, 高, 窗口高] = ${JSON.stringify(at)}`);
};
const open = async (hash, at = base) => { await cdp.send('Page.navigate', { url: 'about:blank' }); await cdp.send('Page.navigate', { url: `${at}/#/lesson?id=${hash}` }); };
const FRAME = `document.querySelector('iframe.ls-page')`;
const height = () => ev(`${FRAME}.getBoundingClientRect().height`);
const post = m => ev(`${FRAME}.contentWindow.postMessage(${m}, '*')`);
const steps = () => ev(`[...document.querySelectorAll('.ls-step b')].map(x => x.textContent).join('|')`);
const current = () => ev(`[...document.querySelectorAll('.ls-step')].findIndex(x => x.ariaCurrent === 'step')`);
// 网慢：同一个测试服前面垫一层，/fonts/ 的每个响应都晚 5 秒
const slow = http.createServer((q, s) => setTimeout(() => {
  const up = http.get(base + q.url, { agent: false, headers: { ...q.headers, host: new URL(base).host } }, r => { s.writeHead(r.statusCode, r.headers); r.pipe(s); });
  up.on('error', () => s.destroy());
  s.on('close', () => up.destroy()); // 事件推送是长连接，不断开这个进程就退不出
}, q.url.startsWith('/fonts/') ? 5000 : 0));
await new Promise(r => slow.listen(0, '127.0.0.1', r));

try {
  await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: `
    try { localStorage.setItem('wb-lang', 'zh'); } catch {} // 沙箱页和 about:blank 里读不了
    window.__probe = {}; window.__listening = 0;
    addEventListener('message', e => { if (e.data?.probe) __probe[e.data.probe] = e.data.v; });
    const add = window.addEventListener, off = window.removeEventListener;
    window.addEventListener = function (t, ...a) { if (t === 'message') __listening++; return add.call(this, t, ...a); };
    window.removeEventListener = function (t, ...a) { if (t === 'message') __listening--; return off.call(this, t, ...a); };` });

  // 有图文页：隔离、字体、原文字收起来还在
  await open('good');
  await until(`parseFloat(${FRAME}?.style.height) > 300`, '图文页报来高度');
  assert.equal(await ev(`${FRAME}.getAttribute('sandbox')`), 'allow-scripts');
  assert.ok(await ev(`${FRAME}.title`));
  await until(`Object.keys(__probe).length >= 4`, '四样都试完');
  const probe = await ev('__probe');
  for (const k of ['fetch', 'parent', 'storage']) assert.match(probe[k], /^blocked:/, k);
  assert.equal(probe.font, 'ok', '沙箱页加载本站字体');
  assert.deepEqual(await ev(`[...document.querySelectorAll('.ls-fold')].map(d => d.open)`), [false, false]);
  assert.match(await ev(`document.querySelector('.ls-fold').textContent`), /就像搭积木/);
  assert.match(await steps(), /图文讲解/);

  // 高度跟着内容变；窗口变窄再变宽能变回来；别的窗口发的、不是正常数字的都不管
  await ev(`${FRAME}.scrollIntoView()`); // 整个在屏幕外时浏览器不渲染它，高度变了也不报
  await sleep(1000); // 滚进来补报的那次、换字体的那次都落定了再记原高度
  const h0 = await height();
  await post('{ grow: 900 }');
  await until(`${FRAME}.getBoundingClientRect().height === ${h0 + 600}`, '变高');
  await post('{ grow: 300 }');
  await until(`${FRAME}.getBoundingClientRect().height === ${h0}`, '变矮');
  const width = (w, h = 900) => cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await width(700);
  await until(`${FRAME}.getBoundingClientRect().height < ${h0}`, '窗口变窄跟着变');
  await width(1440);
  await until(`${FRAME}.getBoundingClientRect().height === ${h0}`, '窗口变宽变回来');
  for (const raw of ['NaN', 'Infinity', '-500', '0', '1e9', '"700"', 'null', '{}']) await post(`{ raw: ${raw} }`);
  await ev(`postMessage({ lessonHeight: 777 }, '*')`);
  await sleep(400);
  assert.equal(await height(), h0, '不该动的高度动了');
  await post('{ raw: 555 }');
  await until(`${FRAME}.getBoundingClientRect().height === 555`, '正常的数照收（上面那些不是因为没送到才没动）');

  // 右栏高亮：点了哪步亮哪步，滚完也不变；之后在图文页里滚（外面收不到滚轮），就按位置重新亮
  await ev(`document.querySelector('.ls-opt').click()`); // 先猜一个，正文才展开、页面才滚得动
  await until(`!document.querySelector('.gated')`, '正文展开');
  await post('{ grow: 1500 }');
  await until(`${FRAME}.getBoundingClientRect().height > 1500`, '图文页变长');
  await ev('scrollTo(0, 0)'); // 前面量高度时滚过：回到顶上，下面才证明是点击滚的
  assert.equal(await ev('scrollY'), 0);
  await width(1440, 1500); // 窗口高，第 3 步滚不到顶：只看位置会亮成第 4 步
  for (const i of [2, 3, 1]) {
    await ev(`document.querySelectorAll('.ls-step')[${i}].click()`);
    await sleep(1500);
    assert.equal(await current(), i, `点了第 ${i + 1} 步，滚完还亮它`);
  }
  await width(1440);
  await ev(`document.querySelectorAll('.ls-step')[1].click()`);
  await sleep(1500);
  await ev(`window.__wheel = 0; addEventListener('wheel', () => __wheel++, { capture: true, passive: true })`);
  // 点完第 2 步，在图文页里往上滚回顶，该亮第 1 步
  const wheel = dy => cdp.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 500, y: 700, deltaX: 0, deltaY: dy });
  const y0 = await ev('scrollY');
  assert.ok(y0 > 200, '点第 2 步要真滚了');
  for (let i = 0; i < 12; i++) { await wheel(-100); await sleep(80); }
  await until('scrollY < 20', '在图文页里滚回顶', 3000);
  await until(`document.querySelectorAll('.ls-step')[0].ariaCurrent === 'step'`, '在图文页里滚，高亮跟着位置走', 3000);
  assert.equal(await ev('__wheel'), 0, '滚轮应该都落在图文页里');

  // 离开课程页：监听摘掉
  assert.equal(await ev('__listening'), 1);
  await ev(`location.hash = '#/learn'`);
  await until(`!document.querySelector('.ls-lesson')`, '离开课程页');
  assert.equal(await ev('__listening'), 0);

  // 不报高度：3 秒后撤掉，和没有图文页的课长得一样
  const shape = () => ev(`(n => { const w = x => x.tagName + '.' + x.className + '(' + [...x.children].map(w).join('') + ')'; return w(n); })(document.querySelector('.ls-body'))`);
  await open('plain');
  await until(`document.querySelector('.ls-side') && document.querySelector('.fl')`, '没有图文页的课');
  assert.equal(await ev(`document.querySelectorAll('iframe, .ls-fold').length`), 0);
  const plain = [await shape(), await steps()];
  assert.match(plain[1], /速查复盘/);
  await open('silent');
  await until(`!!${FRAME}`, '先放 iframe');
  await sleep(1500);
  assert.ok(await ev(`!!${FRAME}`), '没到 3 秒别撤');
  await until(`!${FRAME}`, '3 秒后撤掉', 3000);
  assert.deepEqual([await shape(), await steps()], plain);
  assert.equal(await ev('__listening'), 0);

  // 老格式的课也能带图文页：点「流程图」会把收起来的那段打开
  await open('old');
  await until(`parseFloat(${FRAME}?.style.height) > 300`, '老格式课的图文页');
  assert.match(await steps(), /^图文讲解\|流程图/);
  await ev(`document.querySelectorAll('.ls-step')[1].click()`);
  assert.deepEqual(await ev(`[...document.querySelectorAll('.ls-fold')].map(d => d.open)`), [false, true]);

  // 老格式的课、不报高度：两步的名字换回来，点了跳到各自那段
  await open('old-silent');
  await until(`!!${FRAME}`, '老格式课先放 iframe');
  assert.match(await steps(), /^图文讲解\|流程图/);
  await until(`!${FRAME}`, '老格式课 3 秒后撤掉', 5000);
  assert.match(await steps(), /^讲解\|流程图/);
  await ev(`Element.prototype.scrollIntoView = function () { window.__to = this; }`);
  const target = i => ev(`(document.querySelectorAll('.ls-step')[${i}].click(), [__to.isConnected, __to.querySelector('h3').textContent])`);
  assert.deepEqual(await target(0), [true, '讲给十岁的你']);
  assert.deepEqual(await target(1), [true, '流程图']);

  // 一课直接切到另一课：只剩新课的图文页，旧课的监听和 3 秒倒计时都不再起作用
  await open('silent');
  await until(`!!${FRAME}`, '旧课的 iframe');
  await ev(`window.__old = ${FRAME}; location.hash = '#/lesson?id=good'`);
  await until(`parseFloat(${FRAME}?.style.height) > 300 && !__old.isConnected`, '新课的图文页');
  const h1 = await height();
  await ev(`dispatchEvent(new MessageEvent('message', { data: { lessonHeight: 999 } }))`); // 撤下来的 iframe 没有窗口，source 是 null 正好对上它
  await sleep(3500);
  assert.deepEqual(await ev(`[...document.querySelectorAll('iframe')].map(f => new URL(f.src).pathname)`), ['/api/lesson/good/page']);
  assert.deepEqual([await height(), await ev('__old.style.height'), await ev('__listening')], [h1, '', 1]);

  // 网慢：字体 5 秒才到，图文页照样留着；字体到了，高度跟着变
  await open('slow', `http://127.0.0.1:${slow.address().port}`);
  await until(`parseFloat(${FRAME}?.style.height) > 40`, '字体没到也先报高度', 15000);
  await sleep(1000); // 头一次可能是 iframe 还没定宽时量的，等它稳下来
  const h2 = await height();
  await sleep(3500);
  assert.equal(await height(), h2, '过了 3 秒还留着');
  const asked = async () => { await ev('delete __probe.body'); await post('1'); await until('!!__probe.body', '问正文多高'); return ev('__probe.body'); };
  for (const end = Date.now() + 20000; !(await asked())[1];) { assert.ok(Date.now() < end, '字体一直没到'); await sleep(200); }
  await sleep(300);
  assert.notEqual(await height(), h2, '换上字体，高度该变');
  assert.equal(await height(), (await asked())[0], '高度和正文一样，不裁字');

  // 直接打开这个网址也在沙箱里
  await cdp.send('Page.navigate', { url: `${base}/api/lesson/good/page` });
  await until(`document.querySelector('h2')`, '直接打开');
  assert.equal(await ev('self.origin'), 'null');
  assert.equal(await ev(`(() => { try { localStorage.length; return 'ok'; } catch (e) { return e.name; } })()`), 'SecurityError');
  console.log('图文页浏览器检查通过');
} finally { await close(); slow.close(); slow.closeAllConnections(); }
