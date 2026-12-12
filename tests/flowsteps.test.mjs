import { test } from 'node:test';
import assert from 'node:assert/strict';
import { flowSteps } from '../web/flowsteps.js';

test('动作 + 判断 + 回头：旁支写清回到第几步，主线接着编号，最后一步是终点', () => {
  const s = flowSteps(`flowchart TD
  A["发现出错"] --> B["写下报错"]
  B --> C{"再跑一次，一样出错吗"}
  C -- "不一定" --> D["继续缩小条件"]
  D --> C
  C -- "每次都出错" --> E["让 AI 修"]
  E --> F["照同样的步骤再跑"]
  F --> G{"错不见了吗"}
  G -- "是" --> H["算修好"]`);
  assert.deepEqual(s.map(x => x.text), ['发现出错', '写下报错', '再跑一次，一样出错吗', '让 AI 修', '照同样的步骤再跑', '错不见了吗', '算修好']);
  assert.deepEqual(s[2].branches, [{ label: '不一定', texts: ['继续缩小条件'], to: 3 }, { label: '每次都出错', main: true }]);
  assert.ok(s[2].q && s[6].goal);
});

test('两支都很短：都列成分支，流程到这结束；回头的那支指向编号', () => {
  const s = flowSteps(`flowchart TD
  A["拿出清单"] --> B["挑一条"]
  B --> C{"对吗"}
  C -- "对" --> E["下一条"]
  C -->|不对| F["记下来"]
  E --> B`);
  assert.equal(s.length, 3);
  assert.deepEqual(s[2].branches, [{ label: '对', texts: ['下一条'], to: 2 }, { label: '不对', texts: ['记下来'], to: null }]);
  assert.ok(!s[2].goal);
});

test('认不出的写法交回 Mermaid', () => {
  assert.equal(flowSteps('sequenceDiagram\n A->>B: hi'), null);
  assert.equal(flowSteps('flowchart TD\n A --> B\n A --> C'), null);          // 一个动作分两路
  assert.equal(flowSteps('flowchart TD\n subgraph X\n A --> B\n end'), null);
  assert.equal(flowSteps('flowchart TD\n A{"q"} -- "x" --> B{"r"}\n A -- "y" --> C\n C --> D\n B -- "z" --> E\n B --> F'), null);
});

test('绕一下又汇回主线的支：截到汇合点，写接第几步', () => {
  const s = flowSteps(`flowchart TD
  A["开始"] --> C{"要细节吗"}
  C -- "要" --> D["读文件"]
  D --> E["只留结论"]
  C -- "不要" --> F["直接推进"]
  E --> F`);
  assert.deepEqual(s.map(x => x.text), ['开始', '要细节吗', '直接推进']);
  assert.deepEqual(s[1].branches, [{ label: '要', texts: ['读文件', '只留结论'], to: 3 }, { label: '不要', main: true }]);
  assert.ok(s[2].goal);
});
