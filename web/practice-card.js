import { el, postJson } from './ui.js';
import { ico } from './cards.js';

// 练习卡（从 pages/practice.js 挪出来，课页、编码课页、#/practice 共用）
export const say = (box, cls, ...kids) => { box.className = 'px-res ' + cls; box.replaceChildren(...kids); };

export const CODE = /^(c|py|pj)\d/; // 项目实验（pj）也不整段翻译
// 老师的话里 `反引号` 包起来的显示成行内代码
const line = t => { const p = el('p'); p.append(...t.split('`').map((s, k) => (k % 2 ? el('code', s) : s))); return p; };

// 测试模式拦下的是 503 加原因：照着说，别猜成别的
const blocked = async r => (r?.status === 503 ? (await r.json().catch(() => null))?.detail : null);

// 「打开 xx.py」按钮：在电脑上打开练习文件，结果写进 res（课页的练习卡和学习页的回测卡共用）
export function openBtn(id, f, res) {
  const b = el('button', null, { type: 'button', className: 'chipbtn' });
  b.append('打开', el('code', f));
  b.onclick = async () => {
    const r = await postJson(`/api/practice/${encodeURIComponent(id)}/open/${encodeURIComponent(f)}`, {}).catch(() => null);
    const j = r?.ok ? await r.json().catch(() => ({})) : null;
    if (!r?.ok) return say(res, 'bad', await blocked(r) || '没打开：只有在电脑上能直接打开文件');
    if (j?.via === 'url' && j.vscode_url) {
      const a = el('a', '', { href: j.vscode_url });
      document.body.append(a);
      a.click();
      a.remove();
    }
    const kids = [`已经在电脑上打开 ${f}，改完记得保存`];
    if (j?.vscode_url) kids.push(' · ', el('a', '在 VS Code 打开 ↗', { href: j.vscode_url }));
    say(res, 'info', ...kids);
  };
  return b;
}

// tutor：编码课页用。检查红了自动请 AI 老师看一眼（第几次按这页打开后算）；只露「看答案」，老师连不上才露提示和半截代码。
// onGreen：检查绿了之后调（编码课页拿来看这课过没过关）
export function card(x, i, open, { tutor = false, onGreen } = {}) {
  const ok = x.done && !x.redo;  // 该重写的题先拿掉勾，重写对了再算
  const c = el('details', null, { className: 'hc hc-static px' + (ok ? ' done' : ''), open });
  if (CODE.test(x.id)) c.dataset.noI18n = '';  // 编码课不整段翻译，关键名词括号里已写法语（用户 11-27）
  const sum = el('summary'), no = el('i', ok ? '' : String(i + 1));
  if (ok) no.append(ico('ok'));
  const lv = el('span', null, { className: 'px-lv', title: `难度 ${x.level} / 3` });
  for (let k = 1; k <= 3; k++) lv.append(el('b', null, { className: k <= x.level ? 'on' : '' }));
  sum.append(no, el('span', x.title, { className: 'px-t' }), lv);
  const steps = el('ol', null, { className: 'cues' });
  steps.append(...x.steps.map(s => el('li', s)));
  const res = el('div', null, { className: 'px-res', role: 'status' });
  const acts = el('div', null, { className: 'px-acts' });
  acts.append(...x.files.map(f => openBtn(x.id, f, res)));
  const chk = el('button', '检查我改对了没', { type: 'button', className: 'go-set' });
  chk.onclick = async () => {
    chk.disabled = true;
    say(res, 'info', '正在检查…');
    let r = null, why503 = null;
    try {
      const q = await postJson(`/api/practice/${encodeURIComponent(x.id)}/check`, {});
      why503 = await blocked(q);
      r = why503 ? null : await q.json();
    } catch (e) { /* 下面照实说 */ }
    chk.disabled = false;
    if (why503) return say(res, 'bad', why503);
    if (!r) return say(res, 'bad', '检查没跑起来，稍后再试');
    if (r.ok) {
      c.classList.add('done');
      no.replaceChildren(ico('ok'));
      say(res, 'good', '改对了，这一关过了');
      teacher.remove();
      x.done ||= true;
      return onGreen?.();
    }
    const more = el('details'), pre = el('pre', r.out);
    more.append(el('summary', '看完整输出'), pre);
    const why = el('p');
    why.append('报错说：', el('code', r.why || '（没有单独的报错行，看下面完整输出）'));
    say(res, 'bad', why, more);
    if (tutor) ask(++round);
  };
  let round = 0, help = null;
  const teacher = el('div', null, { className: 'px-tutor', role: 'status' });
  async function ask(n) {
    teacher.replaceChildren(el('b', '老师'), el('p', '在看你的代码……'));
    res.after(teacher);
    const r = await postJson(`/api/practice/${encodeURIComponent(x.id)}/tutor`, { round: n }).then(r => r.json()).catch(() => null);
    if (n !== round) return;  // 又点了一次检查，这个回复过时了
    if (r?.ok) return teacher.replaceChildren(el('b', `老师（第 ${n} 次）`), ...r.reply.split(/\n+/).map(line));
    teacher.replaceChildren(el('b', '老师'), el('p', '老师这次没连上。先看上面的报错，或者点下面的提示。'));
    if (help?.dataset.tutor) help.replaceWith(help = helpBox(layers));  // 后备：一层层的提示
  }
  const rst = el('button', '恢复原样', { type: 'button', className: 'chipbtn px-reset' });
  let sure = false;
  rst.onclick = async () => {
    if (!sure) { sure = true; rst.textContent = '再点一次，改过的会被换回原样'; return; }
    sure = false;
    const r = await postJson(`/api/practice/${encodeURIComponent(x.id)}/reset`, {}).catch(() => null);
    rst.textContent = '恢复原样';
    say(res, r?.ok ? 'info' : 'bad', r?.ok ? '已经换回原样，编辑器里重新打开一下文件' : await blocked(r) || '没恢复成，稍后再试');
  };
  acts.append(chk, rst);
  const body = el('div', null, { className: 'px-b' });
  if (x.redo) body.append(el('p', '该重写了（看过答案 3 天了）：先点「恢复原样」，再不看答案写一遍', { className: 'px-redo' }));
  body.append(steps, acts, res);
  const layers = [['提示', x.hints, false], ['半截代码', x.half, true], ['答案', x.answer, true]].filter(l => l[1]?.length);
  // 卡住了：点一次多露一层，提示 → 半截代码 → 答案；露答案时记下日期，满 3 天要重写
  function helpBox(ls) {
    const box = el('div', null, { className: 'px-ex' }), btn = el('button', null, { type: 'button', className: 'chipbtn' });
    let n = 0;
    const label = () => { if (n >= ls.length) btn.remove(); else btn.textContent = ls.length === 1 ? '看答案（会记下日期，3 天后要重写）' : `卡住了？看${ls[n][0]}`; };  // .chipbtn 的 display 会盖掉 hidden
    btn.onclick = () => {
      const [name, lines, isCode] = ls[n++];
      delete box.dataset.tutor;  // 已经露了东西，老师连不上也不换掉
      box.insertBefore(el('b', name), btn);
      if (isCode) box.insertBefore(el('pre', lines.join('\n'), { className: 'px-code' }), btn);
      else { const ol = el('ol', null, { className: 'cues' }); ol.append(...lines.map(s => el('li', s))); box.insertBefore(ol, btn); }
      if (name === '答案') { x.peeked ||= true; postJson(`/api/practice/${encodeURIComponent(x.id)}/peek`, {}).catch(() => {}); }
      label();
    };
    label();
    box.append(btn);
    return box;
  }
  const mine = tutor ? layers.filter(l => l[0] === '答案') : layers;
  if (mine.length) {
    help = helpBox(mine);
    if (tutor) help.dataset.tutor = '1';
    body.append(help);
  }
  if (x.explain?.length) {
    const ex = el('details', null, { className: 'px-ex' }), ol = el('ol', null, { className: 'cues' });
    ex.append(el('summary', '卡住了？讲给我听'), ol);
    ol.append(...x.explain.map(s => el('li', s)));
    body.append(ex);
  }
  if (x.lesson && !tutor) body.append(el('a', '这个练习对应的那一课 →', { href: '#/lesson?id=' + encodeURIComponent(x.lesson), className: 'px-lesson' }));
  c.append(sum, body);
  return c;
}
