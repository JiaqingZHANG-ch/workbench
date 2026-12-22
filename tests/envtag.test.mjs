import test from 'node:test';
import assert from 'node:assert/strict';
import { envTags } from '../web/envtag.js';
import { tr } from '../web/i18n.js';

test('平时不显示；测试模式一直显示；版本不一致提醒重启', () => {
  assert.deepEqual(envTags({ test_mode: false, stale: false, running: 'aaa1111', disk: 'aaa1111' }), []);
  assert.deepEqual(envTags({ test_mode: true, stale: false, running: 'aaa1111', disk: 'aaa1111' }), ['测试模式', '正在跑 aaa1111']);
  assert.deepEqual(envTags({ test_mode: false, stale: true, running: 'aaa1111', disk: 'bbb2222' }), ['已合并、还没重启', '正在跑 aaa1111，硬盘上 bbb2222']);
  assert.deepEqual(envTags({ test_mode: true, stale: false, running: null, disk: null }), ['测试模式']);
});

test('没提交、只改了后端代码：不说「已合并」', () => {
  assert.deepEqual(envTags({ test_mode: false, stale: true, running: 'aaa1111', disk: 'aaa1111' }), ['后端代码改了、还没重启', '正在跑 aaa1111']);
  assert.ok(tr('后端代码改了、还没重启'));
  // 只合并了网页或文档：提交号不同也不提醒
  assert.deepEqual(envTags({ test_mode: false, stale: false, running: 'aaa1111', disk: 'bbb2222' }), []);
});

test('标签有法语', () => {
  for (const t of envTags({ test_mode: true, stale: true, running: 'aaa1111', disk: 'bbb2222' })) assert.ok(tr(t), t);
});

test('测试模式下朗读只用装在本机的语音：Edge 的在线语音会把文字发给微软', async () => {
  const spoken = [];
  let voices = [{ lang: 'fr-FR', name: '在线', localService: false }];
  globalThis.window = { speechSynthesis: { getVoices: () => voices, cancel() {}, speak: u => spoken.push(u.voice?.name) } };
  globalThis.SpeechSynthesisUtterance = class {};
  globalThis.document = { documentElement: { dataset: {} } };
  const { speakFrench } = await import('../web/french-voice.js');
  speakFrench('oui');
  assert.deepEqual(spoken, ['在线']); // 平时和原来一样
  document.documentElement.dataset.testMode = '1';
  let ended = 0;
  speakFrench('oui', { onEnd: () => ended++ });
  assert.deepEqual(spoken, ['在线']);
  assert.equal(ended, 1); // 没有本机语音就当念完了，页面不会一直等
  voices = [...voices, { lang: 'fr-FR', name: '本机', localService: true }];
  speakFrench('oui');
  assert.deepEqual(spoken, ['在线', '本机']);
});
