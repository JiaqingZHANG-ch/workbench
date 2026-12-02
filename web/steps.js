// 上课页「跟着做」的文字分块：段落、「1. 」编号步骤、「- 」列表。不碰 DOM，tests/test_steps.py 用 node 直接跑
// 空行隔开的编号步骤算同一个列表（接着数）；紧跟在步骤下面、不是编号开头的行接到那一步后面；中间夹了段落就另起列表
export function parseSteps(text) {
  const out = [];
  let list = null, para = null, blank = false, lastItem = false;
  for (const raw of String(text).split('\n')) {
    const ln = raw.trim();
    if (!ln) { blank = true; para = null; lastItem = false; continue; }
    const num = ln.match(/^(\d+)[.)]\s+(.*)$/), dash = ln.match(/^[-*]\s+(.*)$/);
    if (num || dash) {
      const type = num ? 'ol' : 'ul';
      if (list?.type !== type) { list = type === 'ol' ? { type, start: +num[1], items: [] } : { type, items: [] }; out.push(list); }
      list.items.push(num ? num[2] : dash[1]);
      para = null; lastItem = true;
    } else if (lastItem && !blank) {
      list.items[list.items.length - 1] += ' ' + ln;
    } else {
      if (para && !blank) para.text += '\n' + ln;
      else { para = { type: 'p', text: ln }; out.push(para); }
      list = null; lastItem = false;
    }
    blank = false;
  }
  return out;
}
