// 右下角「问 Claude」：每页都在。打字或点话筒说话，交给 /api/chat；Claude 记了什么、改了什么列在回复下面。
// 对话只存在这个标签页（sessionStorage），关掉就清空
import { el, postJson } from './ui.js';

const KEY = 'wb-chat';
const MIC = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
const BUBBLE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v11H9l-5 4z"/></svg>';
const DOWN = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
const UP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg>';
// 空对话时的几句示范：点一下填进输入框，看过再发（手机上打字慢）
const EXAMPLES = ['TP1 做完了', '我晚了半小时，帮我重排今天', '把健身挪到明天'];
let msgs = [];
try { msgs = JSON.parse(sessionStorage.getItem(KEY)) || []; } catch { /* 隐私模式读不了就从空开始 */ }
const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(msgs)); } catch { /* 存不了也不影响这次对话 */ } };

const fab = el('button', null, { type: 'button', className: 'chat-fab', ariaLabel: '问 Claude' });
fab.innerHTML = BUBBLE + '<span class="fab-l">Claude</span>'; // 手机底栏第六格的字
const panel = el('section', null, { className: 'chat', ariaLabel: '问 Claude', hidden: true });
const head = el('header');
const clear = el('button', '清空', { type: 'button', className: 'btn ghost' });
const close = el('button', null, { type: 'button', className: 'btn ghost ic', ariaLabel: '关闭' });
close.innerHTML = DOWN;
head.append(close, el('b', '问 Claude'), clear);
const list = el('div', null, { className: 'chat-list', role: 'log', ariaLive: 'polite' });
const form = el('form', null, { className: 'chat-in' });
// 多行框：随字数长高；字号 16px，iPhone 点进去不会把整页放大
const input = el('textarea', null, { className: 'text', rows: 1, placeholder: '说点什么…', maxLength: 4000, ariaLabel: '说点什么', enterKeyHint: 'send' });
const grow = () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 132) + 'px'; };
input.oninput = grow;
// 回车发送，Shift+回车换行；中文输入法选字时的回车不算
input.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); ask(input.value); } };
const mic = el('button', null, { type: 'button', className: 'btn mic', ariaLabel: '语音输入' });
mic.innerHTML = MIC;
const send = el('button', null, { type: 'submit', className: 'btn primary send', ariaLabel: '发送' });
send.innerHTML = UP;
form.append(input, mic, send);
panel.append(head, list, form);
// 按钮放进窄轨（编码课下面、同步点上面）：≥1024 在左边窄轨里，768–1023 回到顶栏右边，手机上 CSS 把它挪到底部标签栏最右格
document.querySelector('#rail .sp').before(fab);
document.body.append(panel);

const ACT = {
  log_done: a => a.result.error ? '没记上：' + a.result.error : '记了完成：' + a.input.title,
  log_question: a => a.result.error ? '没记上：' + a.result.error : '记了问题：' + a.input.question,
  edit_schedule: a => a.result.error ? '没改成：' + a.result.error : '改了日程：' + a.result.note,
  resolve_question: a => a.result.error ? '没标上：' + a.result.error : '问题标成已解决',
  check_review_item: a => a.result.error ? '没打上勾：' + a.result.error : (a.result.done ? '复习打勾：' : '取消打勾：') + a.result.item,
  log_gym: a => a.result.error ? '没记上：' + a.result.error : '记了健身：' + a.result.logged.join('、'),
  replan_today: a => a.result.error ? '没改成：' + a.result.error : [
    '重排了：' + (a.result.moved.join('、') || '没有要挪的'),
    a.result.overflow?.length ? '今天放不下：' + a.result.overflow.join('、') : '',
    a.result.calendar?.error || '',
  ].filter(Boolean).join('\n'),
  undo_replan: a => a.result.error ? '没撤销成：' + a.result.error : ['撤销了刚才的重排', a.result.calendar?.error || ''].filter(Boolean).join('\n'),
};
// 只有最近一次、还没撤销过的重排下面放「撤销」（服务器也只记一步）
function lastReplan() {
  let at = -1;
  msgs.forEach((m, i) => (m.actions || []).forEach(a => {
    if (a.result?.error) return;
    if (a.tool === 'replan_today') at = m.undone ? -1 : i;
    if (a.tool === 'undo_replan') at = -1;
  }));
  return at;
}
async function undo(m, btn) {
  btn.disabled = true;
  const r = await postJson('/api/replan/undo', {}).catch(() => null);
  const j = r ? await r.json().catch(() => ({})) : { error: '连不上工作台，稍后再试' };
  if (j.error || !r?.ok) msgs.push({ role: 'assistant', error: true, content: '没撤销成：' + (j.error || j.detail || '稍后再试') });
  else { m.undone = true; msgs.push({ role: 'assistant', content: '撤销好了。', actions: [{ tool: 'undo_replan', input: {}, result: j }] }); }
  save();
  draw();
}
function bubble(m, i, undoAt) {
  const b = el('div', null, { className: 'msg ' + m.role + (m.error ? ' err' : '') });
  const p = el('p', m.content);
  if (!m.error) p.dataset.noI18n = '';
  b.append(p);
  for (const a of m.actions || []) b.append(el('small', '✓ ' + (ACT[a.tool]?.(a) ?? a.tool), { className: a.result?.error ? 'bad' : '' }));
  if (i === undoAt) {
    const btn = el('button', '撤销', { type: 'button', className: 'btn ghost undo' });
    btn.onclick = () => undo(m, btn);
    b.append(btn);
  }
  return b;
}
// 每周日从改动记录里提的建议：点「好」写进日程规则，点「不用」以后不再提
let sugg = [];
async function loadSugg() {
  try { sugg = (await (await fetch('/api/suggestions')).json()).items || []; } catch { sugg = []; }
  draw();
}
function suggCard() {
  const c = el('section', null, { className: 'sugg', ariaLabel: '这周我注意到' });
  c.append(el('b', '这周我注意到'));
  for (const s of sugg) {
    const row = el('div', null, { className: 'sugg-i' });
    const yes = el('button', '好', { type: 'button', className: 'btn primary' });
    const no = el('button', '不用', { type: 'button', className: 'btn ghost' });
    const reply = ok => async () => {
      yes.disabled = no.disabled = true;
      const r = await postJson('/api/suggestions/' + encodeURIComponent(s.id), { ok }).catch(() => null);
      if (r?.ok) sugg = sugg.filter(x => x !== s);
      else { yes.disabled = no.disabled = false; msgs.push({ role: 'assistant', error: true, content: '没记上，稍后再试' }); }
      draw();
    };
    yes.onclick = reply(true);
    no.onclick = reply(false);
    const btns = el('span');
    btns.append(yes, no);
    row.append(el('p', s.text), btns);
    c.append(row);
  }
  return c;
}
// 记忆里新记住的（每天整理的、对话里当场记的）：点「不对」删掉并恢复它替换掉的旧说法，「知道了」全部收起
let mem = [];
async function loadMem() {
  try { mem = (await (await fetch('/api/memory/changes')).json()).items || []; } catch { mem = []; }
  draw();
}
function memCard() {
  const c = el('section', null, { className: 'sugg', ariaLabel: '我记住了' });
  c.append(el('b', '我记住了'));
  const send = async (m, ok) => {
    const r = await postJson('/api/memory/changes/' + m.id, { ok }).catch(() => null);
    if (r?.status === 404) {  // 已经撤销掉的改动
      mem = mem.filter(x => x !== m);
      msgs.push({ role: 'assistant', content: '这条已经不在了' });
      return true;
    }
    if (r?.ok) mem = mem.filter(x => x !== m);
    return !!r?.ok;
  };
  for (const m of mem) {
    const row = el('div', null, { className: 'sugg-i' });
    const no = el('button', '不对', { type: 'button', className: 'btn ghost' });
    no.onclick = async () => {
      no.disabled = true;
      if (!await send(m, false)) { no.disabled = false; msgs.push({ role: 'assistant', error: true, content: '没删掉，稍后再试' }); }
      draw();
    };
    const p = el('p', m.new);
    if (m.old) p.append(el('small', '原来：' + m.old, { className: 'mem-old' }));
    const btns = el('span');
    btns.append(no);
    row.append(p, btns);
    c.append(row);
  }
  const done = el('button', '知道了', { type: 'button', className: 'btn primary' });
  done.onclick = async () => { done.disabled = true; for (const m of [...mem]) await send(m, true); draw(); };
  const foot = el('div', null, { className: 'sugg-i' });
  foot.append(el('span'));
  foot.lastChild.append(done);
  c.append(foot);
  return c;
}
function empty() {
  const box = el('div', null, { className: 'chat-empty' });
  box.append(el('p', '说说今天做了什么、哪里没懂，或者要挪哪件事。', { className: 'note' }));
  for (const t of EXAMPLES) {
    const b = el('button', t, { type: 'button', className: 'chat-ex' });
    // 填看到的那句：翻译后按钮里三种语言都在，只取显示着的那个
    b.onclick = () => { input.value = [...b.querySelectorAll('.i18n>span')].find(x => x.offsetParent)?.textContent ?? b.textContent; grow(); input.focus(); };
    box.append(b);
  }
  return box;
}
function draw(waiting) {
  const at = lastReplan();
  list.replaceChildren(...(mem.length ? [memCard()] : []), ...(sugg.length ? [suggCard()] : []),
    ...(msgs.length ? msgs.map((m, i) => bubble(m, i, at)) : [empty()]));
  if (waiting) list.append(el('div', '想一下……', { className: 'msg assistant wait' }));
  list.scrollTop = list.scrollHeight;
}

async function ask(text) {
  text = text.trim();
  if (!text || send.disabled) return;
  msgs.push({ role: 'user', content: text });
  msgs = msgs.slice(-200);
  input.value = '';
  grow();
  send.disabled = true;
  draw(true);
  try {
    // 只把文字发回去（不带出错的那几条）；Claude 要查要改会自己调工具，可能要十几秒
    const history = msgs.filter(m => !m.error).map(m => ({ role: m.role, content: m.content })).slice(-40);
    const r = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: history }), signal: AbortSignal.timeout(120000) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.detail || '没回上，稍后再试');
    msgs.push({ role: 'assistant', content: j.reply, actions: j.actions });
  } catch (e) {
    msgs.push({ role: 'assistant', content: e.name === 'TimeoutError' ? '等太久了，稍后再试' : e.message, error: true });
  }
  send.disabled = false;
  save();
  draw();
  input.focus();
}
form.onsubmit = e => { e.preventDefault(); ask(input.value); };
clear.onclick = () => { msgs = []; save(); draw(); };
// 手机上整屏打开：背后的页面不跟着滚；键盘弹出时面板只占键盘上面那块，输入框一直贴着键盘
const vv = window.visualViewport;
const fit = () => {
  const full = matchMedia('(max-width:820px)').matches && !panel.hidden;
  panel.style.height = full && vv ? vv.height + 'px' : '';
  panel.style.top = full && vv ? vv.offsetTop + 'px' : '';
  if (full) list.scrollTop = list.scrollHeight;
};
vv?.addEventListener('resize', fit);
vv?.addEventListener('scroll', fit);
const toggle = on => {
  panel.hidden = !on; fab.hidden = on;
  document.documentElement.classList.toggle('chat-open', on);
  fit();
  if (on) { draw(); if (matchMedia('(pointer:fine)').matches) input.focus(); loadMem(); loadSugg(); }
};
fab.onclick = () => toggle(true);
close.onclick = () => toggle(false);
addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) toggle(false); });

// 语音：Edge / Chrome 自带的识别。点一下开始，停下来想也不断；再点一下停，字留在框里，自己看过再按发送（2026-11-25 用户：停顿就自动发出去不对）
const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
// 出错要在对话里说出来，不然看起来就是「点了没反应」；标 error: true，不会发给 Claude
const MIC_ERR = {
  'not-allowed': '麦克风被拦了。Claude 应用里的浏览器不让用麦克风，请在 Edge 里打开 http://127.0.0.1:8790 再试；已经在 Edge 里的话，点地址栏左边的图标，把「麦克风」改成「允许」，再刷新。',
  'service-not-allowed': '这个浏览器不提供语音识别，请换 Edge 打开 http://127.0.0.1:8790。',
  'network': '语音识别要联网，现在连不上它的服务。Edge 最稳；Chrome 有时也连不上。',
  'audio-capture': '没找到麦克风，看看耳机或麦克风有没有插好、Windows 设置里有没有关掉。',
  'no-speech': '没听到声音，再点一次话筒，靠近一点说。',
  'language-not-supported': '这个浏览器不支持中文语音识别，请换 Edge。',
};
if (!SR) mic.hidden = true;
else {
  let rec = null;
  mic.onclick = () => {
    if (rec) return rec.stop();
    rec = new SR();
    rec.lang = 'zh-CN';
    rec.interimResults = true;
    rec.continuous = true;
    const before = input.value; // 浏览器自己断了再点一次，接着框里已有的字往后写
    rec.onresult = e => { input.value = before + [...e.results].map(r => r[0].transcript).join(''); };
    rec.onerror = e => {
      if (e.error === 'aborted') return;
      msgs.push({ role: 'assistant', error: true, content: MIC_ERR[e.error] || '语音出错了（' + e.error + '），再点一次话筒试试' });
      draw();
    };
    rec.onend = () => { rec = null; mic.classList.remove('on'); input.focus(); };
    mic.classList.add('on');
    rec.start();
  };
}
