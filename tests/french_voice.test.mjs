import { test, mock } from 'node:test';
import assert from 'node:assert/strict';

// 假的浏览器识别引擎：测「引擎自己结束 / 报 network」时识别器会不会续上、字会不会丢
const live = [];
class FakeSR {
  start() { live.push(this); this.onstart?.(); }
  stop() {}
  say(text, isFinal = true) { this.onresult({ results: [Object.assign([{ transcript: text }], { isFinal })] }); }
  end(error) { if (error) this.onerror?.({ error }); this.onend?.(); }
}
globalThis.window = { SpeechRecognition: FakeSR };
const { createFrenchRecognizer, speakFrench } = await import('../web/french-voice.js');

function setup(lang) {
  live.length = 0;
  const seen = { full: '', errors: [], stopped: 0 };
  const asr = createFrenchRecognizer({
    lang,
    onUpdate: ({ full }) => { seen.full = full; },
    onStatus: (msg, kind, code) => { if (kind === 'error') seen.errors.push(code); },
    onStop: () => { seen.stopped++; },
  });
  asr.start();
  return { asr, seen };
}

test('说长了引擎自己结束（含一次 network）：自动续上，前面的字保留', () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  const { asr, seen } = setup('fr-FR');
  live[0].say('je pense que', false);
  live[0].end('network');
  mock.timers.tick(2000);
  assert.equal(live.length, 2);
  live[1].say('la question est');
  live[1].end();
  mock.timers.tick(2000);
  assert.equal(live.length, 3);
  assert.equal(seen.full, 'je pense que la question est');
  assert.deepEqual(seen.errors, []);
  assert.equal(asr.stop(), 'je pense que la question est');
  mock.timers.reset();
});

test('真断网（连两次 network 没识别出字）才报 network，字保留', () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  const { seen } = setup('fr-FR');
  live[0].say('bonjour');
  live[0].end('network');
  mock.timers.tick(2000);
  live[1].end('network');
  mock.timers.tick(2000);
  assert.deepEqual(seen.errors, ['network']);
  assert.equal(seen.stopped, 1);
  assert.equal(seen.full, 'bonjour');
  assert.equal(live.length, 2);
  mock.timers.reset();
});

test('中文分段拼接不插空格', () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  const { asr } = setup('zh-CN');
  live[0].say('我觉得');
  live[0].end();
  mock.timers.tick(2000);
  live[1].say('这样不对', false);
  assert.equal(asr.stop(), '我觉得这样不对');
  mock.timers.reset();
});

test('测试模式的首页刚打开（data-test-mode 是空的，/api/version 还没回来）：只用本机语音，没有就不念', () => {
  const said = [];
  const online = { lang: 'fr-FR', localService: false }, local = { lang: 'fr-FR', localService: true };
  let voices = [online];
  window.speechSynthesis = { getVoices: () => voices, cancel() {}, speak: u => said.push(u.voice) };
  globalThis.SpeechSynthesisUtterance = class {};
  globalThis.document = { documentElement: { dataset: { testMode: '' } } };
  try {
    let ended = 0;
    speakFrench('bonjour', { onEnd: () => ended++ });
    assert.deepEqual([said, ended], [[], 1]);
    voices = [online, local];
    speakFrench('bonjour');
    assert.deepEqual(said, [local]);
    document.documentElement.dataset = {}; // 平时照旧，用第一个法语语音
    speakFrench('bonjour');
    assert.equal(said[1], online);
  } finally { delete globalThis.document; delete globalThis.SpeechSynthesisUtterance; delete window.speechSynthesis; }
});
