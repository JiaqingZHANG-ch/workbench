import test from 'node:test';
import assert from 'node:assert/strict';

const mk = tag => ({ tag, kids: [], dataset: {}, append(...k) { this.kids.push(...k); }, replaceChildren(...k) { this.kids = k; }, click() { clicked.push(this.href); }, remove() {} });
const clicked = [];
globalThis.document = { createElement: mk, body: mk('body'), documentElement: mk('html'), addEventListener() {}, getElementById: () => ({ ...mk('x'), addEventListener() {}, querySelector: mk }) };
globalThis.addEventListener ??= () => {};
globalThis.matchMedia = () => ({ matches: true, addEventListener() {} });
const { openBtn } = await import('../web/practice-card.js');
const { el, ytFrame } = await import('../web/ui.js');

const open = async (status, body) => {
  globalThis.fetch = async () => new Response(JSON.stringify(body), { status });
  const res = mk('div');
  await openBtn('01', 'm.py', res).onclick();
  return res.kids.map(k => k.textContent ?? k).join('');
};

test('测试模式拦下「打开」：说真正的原因，不点开任何链接', async () => {
  assert.equal(await open(503, { detail: '测试模式下不启动别的程序' }), '测试模式下不启动别的程序');
  assert.deepEqual(clicked, []);
});

test('平时的说法不变', async () => {
  assert.equal(await open(501, { detail: 'x' }), '没打开：只有在电脑上能直接打开文件');
  assert.match(await open(200, { ok: true, via: 'url', vscode_url: 'vscode://file/x' }), /已经在电脑上打开/);
  assert.deepEqual(clicked, ['vscode://file/x']);
});

test('测试模式下不放外站播放器：一放进页面浏览器就去连，CSP 只拦得住内容', () => {
  assert.equal(ytFrame({ yt: 'x', start: 0 }, 't').tag, 'iframe');
  document.documentElement.dataset.testMode = '';
  try {
    const f = ytFrame({ yt: 'x', start: 0 }, 't');
    assert.deepEqual([f.tag, f.textContent, f.src], ['p', '测试模式下不连外网', undefined]);
    assert.equal(el('div').tag, 'div');
  } finally { delete document.documentElement.dataset.testMode; }
});
