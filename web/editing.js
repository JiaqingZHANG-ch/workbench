// 实时刷新别冲掉卡片里正在填的东西（健身页的目标表单、记体重）：box 里有输入框正聚焦、或填过还没存，就先不重画。
// 聚焦离开、又没改过时补画一次；改过的等保存后 load() 重画（重画时调 reset）。不碰全局 DOM，tests/test_editing.py 用 node 拿假的 box 跑
export function holdEdits(box) {
  let dirty = false, pending = null;
  const doc = box.ownerDocument;
  const editing = () => dirty || (box.contains(doc.activeElement) && doc.activeElement.matches('input, select, textarea'));
  box.addEventListener('input', () => { dirty = true; });
  // 等焦点落到下一个元素再看：在表单里从一格换到下一格不算离开
  box.addEventListener('focusout', () => setTimeout(() => {
    if (pending && !editing()) { const fn = pending; pending = null; fn(); }
  }));
  return {
    // 正在填：记下 fn，之后补跑，返回 true；没在填返回 false，由调用的人自己马上画
    defer(fn) { if (!editing()) return false; pending = fn; return true; },
    reset() { dirty = false; pending = null; },
  };
}
