// .claude/agents/ 三份审查说明：测试服只用 tools/test_server.py 起停（它怎么做由 tests/test_test_server.py 管）。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

test('三份审查说明都用 tools/test_server.py 起停测试服，没有直接起服、按端口关的写法', () => {
  for (const name of ['a11y-auditor', 'evidence-collector', 'reality-checker']) {
    const md = fs.readFileSync(new URL(`../.claude/agents/${name}.md`, import.meta.url), 'utf8');
    for (const want of [/tools\/test_server\.py up/, /tools\/test_server\.py down/]) assert.match(md, want, name);
    assert.doesNotMatch(md, /uvicorn|lifespan=|-m workbench|WORKBENCH_TEST_DIR|WORKBENCH_PORT|Stop-Process|taskkill|rm -rf|:8791/, name);
  }
});
