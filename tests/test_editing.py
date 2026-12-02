"""健身页实时刷新不冲掉正在填的表单（web/editing.js 的 holdEdits）：用 node 拿一个假的 box 跑。"""
import json
import subprocess
from pathlib import Path

MOD = (Path(__file__).parent.parent / "web" / "editing.js").as_uri()

SCRIPT = """
const on = {}, inside = new Set(), doc = { activeElement: null };
const input = { matches: s => s.includes('input') }, button = { matches: () => false };
inside.add(input); inside.add(button);
const box = { ownerDocument: doc, contains: e => inside.has(e), addEventListener: (k, f) => (on[k] = f) };
const h = holdEdits(box), log = [], tick = () => new Promise(r => setTimeout(r, 5));
const redraw = () => log.push('redraw');
log.push(h.defer(redraw));                     // 没在填：false，调用的人自己画
doc.activeElement = input;
log.push(h.defer(redraw));                     // 聚焦在输入框：先不画
doc.activeElement = null; on.focusout(); await tick();
log.push('blur');                              // 没改过就离开：补画一次
doc.activeElement = input; on.input(); log.push(h.defer(redraw));
doc.activeElement = button; on.focusout(); await tick();
log.push('blur-dirty');                        // 改过没存，焦点去了按钮：还是不画
h.reset(); log.push(h.defer(redraw));          // 保存后重画了：又能直接画
console.log(JSON.stringify(log));
"""


def test_hold_edits():
    js = f"import {{ holdEdits }} from {json.dumps(MOD)};" + SCRIPT
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [False, True, "redraw", "blur", True, "blur-dirty", False]
