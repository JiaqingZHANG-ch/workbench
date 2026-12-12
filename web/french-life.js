import { el, postJson } from './ui.js';
import { mountFrenchOrb } from './french-orb.js';
import { createFrenchRecognizer, compareFrench, speakFrench } from './french-voice.js';

const P = {
  mic: 'M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M9 21h6',
  spk: 'M4 10v4h3.5L12 18V6L7.5 10zM15.5 9a4 4 0 0 1 0 6M18 6.5a7.5 7.5 0 0 1 0 11',
  back: 'M15 5l-7 7 7 7',
  ok: 'M5 12.5l4.5 4.5L19 7.5',
  send: 'M4 12l16-8-5 16-3-6-8-2z',
  spark: 'M12 3l2.2 6.2L20 11l-5.8 2.2L12 20l-2.2-6.8L4 11l5.8-1.8z',
  plus: 'M12 5v14M5 12h14',
};
const ic = (name, cls = 'fx-i') => {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('class', cls);
  s.setAttribute('aria-hidden', 'true');
  s.innerHTML = `<path d="${P[name]}"/>`;
  return s;
};
const fr = (tag, text, cls = '') => { const n = el(tag, text, { className: cls }); n.lang = 'fr'; n.dataset.noI18n = ''; return n; };
const zh = (tag, text, cls = '') => { const n = el(tag, text, { className: cls }); n.lang = 'zh'; n.dataset.noI18n = ''; return n; };
const ask = async (url, body) => {
  const r = await postJson(url, body);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '请求失败');
  return r.json();
};
const say = (text, btn, rate = 0.94, onEnd = null) => speakFrench(text, { rate, btn, onEnd });

// 「收下」：把这句收进卡组，过几天在「我的句子」里回来。这一页里收过的不再显示可点
const kept = new Set();
function keepBtn(c, ctx) {
  const b = el('button', null, { type: 'button', className: 'fx-tl fx-f-spk fx-keep', title: '收进卡组，过几天在「我的句子」里考你' });
  const set = (on, label) => { b.replaceChildren(ic(on ? 'ok' : 'plus'), el('span', label || (on ? '已收下' : '收下'))); b.disabled = on; b.classList.toggle('on', on); };
  set(kept.has(c.fr));
  b.onclick = async () => {
    set(true);
    try { await ask('/api/french/chunk', { fr: c.fr, zh: c.zh, ctx: ctx || '' }); kept.add(c.fr); }
    catch { set(false, '没收下，再点'); }
  };
  return b;
}
const btnRow = (...bs) => { const d = el('div', null, { className: 'fx-pron-btns' }); d.append(...bs); return d; };

function backBtn(fn) {
  const b = el('button', null, { type: 'button', className: 'fx-back', ariaLabel: '回到法语页（Esc）', title: '回到法语页（Esc）' });
  b.append(ic('back'), el('span', '法语页'));
  b.onclick = fn;
  return b;
}

function renderDiffInto(node, diff, fallback) {
  node.replaceChildren();
  if (!diff || !diff.target.length) { node.textContent = fallback; return; }
  diff.target.forEach((tok, idx) => {
    if (idx) node.append(' ');
    node.append(el('span', tok.text, { className: tok.hit ? 'fx-w hit' : 'fx-w miss' }));
  });
}

// =========================================================================
// 练习台 1：5 秒听觉接话反应练（听法语 → 5 秒倒计时直接开口接话 + 反问 → 看地道接法与句块）
// =========================================================================
export function reactionStage(packsData, initialPack, home, sync) {
  let packId = initialPack || 'gym';
  let list = [];
  let idx = 0, revealed = false, showText = false, timer = 0, leftMs = 5000, saidText = '', doneCount = 0;
  let coachKey = '', coachState = null, coachSeq = 0; // { loading, data, err }
  let flash = null; // 上一句「我的句子」的判分，画在下一张卡顶上

  const box = el('section', null, { className: 'fx-stage fx-react', tabIndex: -1, ariaLabel: '5 秒听觉接话' });
  const top = el('header', null, { className: 'fx-stop' });
  const packBar = el('div', null, { className: 'fx-pills' });
  const ctr = el('span', '', { className: 'fx-ctr' });
  top.append(backBtn(() => leave()), el('h2', '5 秒听觉接话'), packBar, ctr);

  const body = el('div', null, { className: 'fx-rbody' });
  body.dataset.scrollOk = '';
  const foot = el('footer', null, { className: 'fx-rfoot' });
  const err = el('p', '', { className: 'fx-err', role: 'status' });
  box.append(top, body, foot, err);

  let saidPreview = null, micBtn = null, barFill = null, secLabel = null;

  const asr = createFrenchRecognizer({
    continuous: true,
    useMeter: false,
    isAlive: () => box.isConnected,
    onUpdate({ full }) {
      saidText = full;
      if (saidPreview) {
        saidPreview.replaceChildren(full ? fr('span', full) : zh('span', '在听……直接用法语接话并顺手反问一句！', 'ph'));
        saidPreview.classList.toggle('live', asr.isActive());
      }
    },
    onStatus(msg, kind) {
      err.textContent = kind === 'error' ? msg : '';
    },
    onStop({ full }) {
      saidText = full;
      if (micBtn) {
        micBtn.classList.remove('on');
        micBtn.lastChild.textContent = full ? '重说一遍' : '开口接话';
      }
      if (full) {
        if (!revealed) reveal();
        else requestCoach(); // 重说一遍后自动刷新发音纠偏与范例
      }
    },
  });

  function stopTimer() { clearInterval(timer); timer = 0; }
  function startCountdown() {
    stopTimer();
    leftMs = 5000;
    const paintClock = () => {
      if (barFill) barFill.style.width = `${Math.max(0, (leftMs / 5000) * 100)}%`;
      if (secLabel) secLabel.textContent = leftMs > 0 ? `${(leftMs / 1000).toFixed(1)}s` : '时间到 · 直接开口！';
    };
    paintClock();
    timer = setInterval(() => {
      leftMs = Math.max(0, leftMs - 100);
      paintClock();
      if (leftMs <= 0) stopTimer();
    }, 100);
  }

  function loadPack(pid) {
    packId = pid;
    const all = packsData.reactions.filter(r => r.pack === pid);
    const todo = all.filter(r => !r.done);
    list = todo.length ? todo : all;
    idx = 0;
    renderPills();
    paintCard(true);
  }

  function renderPills() {
    packBar.replaceChildren(...packsData.packs.map(p => {
      const b = el('button', `${p.icon} ${p.zh}`, { type: 'button', className: 'fx-pill' + (p.id === packId ? ' on' : '') });
      b.dataset.noI18n = '';
      b.onclick = () => { if (p.id !== packId) loadPack(p.id); };
      return b;
    }));
  }

  function playPrompt(rate = 0.94, btn = null) {
    const item = list[idx];
    if (!item || !window.speechSynthesis) return;
    say(item.prompt_fr, btn, rate);
    if (!revealed) startCountdown();
  }

  async function requestCoach() {
    const item = list[idx];
    const clean = saidText.trim();
    if (!item || !clean) { coachKey = ''; coachState = null; return; }
    const key = `${item.id}::${clean}`;
    if (coachKey === key && coachState && !coachState.err) return;
    coachKey = key;
    const seq = ++coachSeq;
    coachState = { loading: true, data: null, err: '' };
    paintCard(false);
    try {
      const res = await ask('/api/french/reaction/coach', { id: item.id, said: clean });
      if (seq !== coachSeq || !box.isConnected) return;
      if (!res.ok) coachState = { loading: false, data: null, err: res.why || 'AI 教练暂时连不上' };
      else coachState = { loading: false, data: res, err: '' };
    } catch (e) {
      if (seq !== coachSeq || !box.isConnected) return;
      coachState = { loading: false, data: null, err: e.message || 'AI 教练暂时连不上' };
    }
    paintCard(false);
  }

  function reveal() {
    stopTimer();
    if (asr.isActive()) asr.stop('user');
    revealed = true;
    paintCard(false);
    if (saidText.trim()) requestCoach();
  }

  async function nextCard() {
    const item = list[idx];
    stopTimer();
    if (asr.isActive()) asr.stop('cancel');
    window.speechSynthesis?.cancel();
    if (item) {
      try {
        const res = await ask('/api/french/reaction/done', { id: item.id, said: saidText });
        flash = res.grade ? res : null;
        item.done = true;
        doneCount += 1;
        sync();
      } catch (e) {
        err.textContent = e.message;
      }
    }
    if (idx + 1 < list.length) {
      idx += 1;
      paintCard(true);
    } else {
      paintFinish();
    }
  }

  function paintCard(autoPlay) {
    const item = list[idx];
    if (!item) return paintFinish();
    if (autoPlay) { revealed = false; showText = false; saidText = ''; coachKey = ''; coachState = null; coachSeq++; asr.reset(''); }
    ctr.textContent = `${idx + 1} / ${list.length}`;
    err.textContent = '';

    const card = el('div', null, { className: 'fx-rcard' });
    if (flash) card.append(flashNote());
    const ctx = zh('p', item.ctx, 'fx-rctx');

    // 听觉区：先磨耳朵听法国人说，不逼你先看中文翻译
    const hearRow = el('div', null, { className: 'fx-rhear' });
    const listenBtn = el('button', null, { type: 'button', className: 'fx-tl voice' });
    listenBtn.append(ic('spk'), el('span', '听他怎么说'));
    listenBtn.onclick = () => playPrompt(0.95, listenBtn);

    const slowBtn = el('button', null, { type: 'button', className: 'fx-tl' });
    slowBtn.append(ic('spk'), el('span', '慢速'));
    slowBtn.onclick = () => playPrompt(0.76, slowBtn);

    const peekBtn = el('button', showText || revealed ? '隐藏原文' : '听不清？看原文与中文', { type: 'button', className: 'fx-tl ghost' });
    peekBtn.onclick = () => { showText = !showText; paintCard(false); };
    hearRow.append(listenBtn, slowBtn, peekBtn);

    card.append(ctx, hearRow);

    if (showText || revealed) {
      const qBox = el('div', null, { className: 'fx-rqbox' });
      qBox.append(zh('p', item.prompt_zh, 'fx-rqzh'), fr('p', `« ${item.prompt_fr} »`, 'fx-rqfr'));
      card.append(qBox);
    } else {
      const blind = el('div', null, { className: 'fx-rblind' });
      blind.append(zh('p', '先闭眼听一遍，5 秒内直接脱口接话（别在脑子里翻中文！）', 'fx-rhint'));
      card.append(blind);
    }

    // 5 秒倒计时条 + 开口接话
    const timerBox = el('div', null, { className: 'fx-rtimer' });
    const bar = el('div', null, { className: 'fx-rbar' });
    barFill = el('i');
    barFill.style.width = revealed ? '0%' : `${(leftMs / 5000) * 100}%`;
    bar.append(barFill);
    secLabel = el('span', revealed ? '已作答' : `${(leftMs / 1000).toFixed(1)}s`, { className: 'fx-rsec' });
    timerBox.append(bar, secLabel);

    const speakRow = el('div', null, { className: 'fx-cv-box' });
    micBtn = el('button', null, { type: 'button', className: 'fx-tl voice' + (asr.isActive() ? ' on' : '') });
    micBtn.append(ic('mic'), el('span', asr.isActive() ? '说完点停' : saidText ? '重说一遍' : '开口接话'));
    micBtn.onclick = () => {
      if (!asr.supported()) { err.textContent = '浏览器不支持听写，可直接出声说完点下方「看地道接法」'; return; }
      if (asr.isActive()) { asr.stop('user'); return; }
      window.speechSynthesis?.cancel();
      saidText = ''; asr.reset('');
      micBtn.classList.add('on'); micBtn.lastChild.textContent = '说完点停';
      asr.start();
    };
    saidPreview = el('div', null, { className: 'fx-cv-said' + (asr.isActive() ? ' live' : '') });
    saidPreview.append(saidText ? fr('span', saidText) : zh('span', '直接脱口回一句，再顺手反问一句 Et toi ? / Et vous ?', 'ph'));
    speakRow.append(micBtn, saidPreview);
    card.append(timerBox, speakRow);

    if (revealed) {
      // 个性化 AI 发音纠偏 + 表达改错 + 顺着你原意的 2 句法国人正常回答范例
      if (saidText.trim()) {
        const cbox = el('div', null, { className: 'fx-rcoach' });
        if (!coachState || coachState.loading) {
          cbox.append(zh('p', '正在分析你的发音易错点与表达，并生成 2 句法国人正常接法…', 'fx-rc-load'));
        } else if (coachState.err) {
          const retry = el('button', '重试 AI 纠偏', { type: 'button', className: 'fx-tl ghost' });
          retry.onclick = () => { coachKey = ''; requestCoach(); };
          cbox.append(zh('p', coachState.err, 'fx-rc-err'), retry);
        } else if (coachState.data) {
          const d = coachState.data;
          if (d.verdict) cbox.append(zh('p', d.verdict, 'fx-rc-verdict'));

          if (d.pronunciation?.length) {
            const pSec = el('div', null, { className: 'fx-rc-sec' });
            const pHead = el('div', null, { className: 'fx-rc-h' });
            pHead.append(zh('h3', '🎙 发音标准与纠偏'), zh('small', '基于听写反推易错音 · 点喇叭慢速跟读对照', 'fx-rc-sub'));
            pSec.append(pHead);
            d.pronunciation.forEach(p => {
              const row = el('div', null, { className: 'fx-pron' });
              const main = el('div', null, { className: 'fx-pron-main' });
              const topLine = el('div', null, { className: 'fx-pron-top' });
              topLine.append(fr('b', p.word, 'fx-pron-w'), el('code', p.ipa, { className: 'fx-ipa' }));
              main.append(topLine, zh('p', `易错：${p.issue}`, 'fx-pron-iss'), zh('p', `标准：${p.tip}`, 'fx-pron-tip'));
              const btns = el('div', null, { className: 'fx-pron-btns' });
              const sp1 = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
              sp1.append(ic('spk'), el('span', '原速'));
              sp1.onclick = () => say(p.word, sp1, 0.94);
              const sp2 = el('button', null, { type: 'button', className: 'fx-tl fx-f-spk' });
              sp2.append(ic('spk'), el('span', '慢速'));
              sp2.onclick = () => say(p.word, sp2, 0.72);
              btns.append(sp1, sp2);
              row.append(main, btns);
              pSec.append(row);
            });
            cbox.append(pSec);
          }

          if (d.fautes?.length) {
            const fSec = el('div', null, { className: 'fx-rc-sec' });
            const fHead = el('div', null, { className: 'fx-rc-h' });
            fHead.append(zh('h3', '✏️ 刚才这句的表达改错'));
            if (d.logged) fHead.append(zh('small', '已记入纠错本 ✓', 'fx-rc-ok'));
            fSec.append(fHead);
            d.fautes.forEach(f => {
              const r = el('div', null, { className: 'fx-rfaute' });
              const diff = el('p', null, { className: 'fx-rf-line' });
              diff.append(fr('del', f.faux), el('span', ' → ', { className: 'fx-rf-arr' }), fr('ins', f.correct));
              r.append(diff, zh('p', f.pourquoi, 'fx-rf-why'));
              fSec.append(r);
            });
            cbox.append(fSec);
          }

          if (d.native_examples?.length) {
            const eSec = el('div', null, { className: 'fx-rc-sec' });
            eSec.append(zh('h3', '🇫🇷 照你刚才的意思，法国人正常会这么回（2 句范例）'));
            d.native_examples.forEach(ex => {
              const row = el('div', null, { className: 'fx-rrep fx-rrep-ai' });
              const txt = el('div');
              const zhRow = el('p', null, { className: 'fx-rrep-zh' });
              if (ex.style) zhRow.append(zh('span', ex.style, 'fx-rtag-mini'), ' ');
              zhRow.append(zh('span', ex.zh));
              txt.append(zhRow, fr('p', ex.fr, 'fx-rrep-fr'));
              const btns = el('div', null, { className: 'fx-pron-btns' });
              const sp1 = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
              sp1.append(ic('spk'), el('span', '听'));
              sp1.onclick = () => say(ex.fr, sp1, 0.94);
              const sp2 = el('button', null, { type: 'button', className: 'fx-tl fx-f-spk' });
              sp2.append(ic('spk'), el('span', '慢速'));
              sp2.onclick = () => say(ex.fr, sp2, 0.75);
              btns.append(sp1, sp2, keepBtn(ex, item.ctx));
              row.append(txt, btns);
              eSec.append(row);
            });
            cbox.append(eSec);
          }
        }
        card.append(cbox);
      }

      const ans = el('div', null, { className: 'fx-rans' });
      ans.append(zh('h3', saidText.trim() ? '本场景通用接法与句块参考' : '法国人最自然的接法（中文在上，法语在下）'));
      item.replies.forEach(r => {
        const row = el('div', null, { className: 'fx-rrep' });
        const txt = el('div');
        txt.append(zh('p', r.zh, 'fx-rrep-zh'), fr('p', r.fr, 'fx-rrep-fr'));
        const sp = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
        sp.append(ic('spk'), el('span', '听'));
        sp.onclick = () => say(r.fr, sp, 0.94);
        row.append(txt, btnRow(sp, keepBtn(r, item.ctx)));
        ans.append(row);
      });
      if (item.chunks?.length) {
        const ch = el('div', null, { className: 'fx-rchunks' });
        item.chunks.forEach(c => {
          const b = el('button', null, { type: 'button', className: 'fx-chunk' });
          b.append(fr('b', c.fr), zh('span', c.zh));
          b.onclick = () => say(c.fr, b, 0.92);
          const w = el('span', null, { className: 'fx-chunkw' });
          w.append(b, keepBtn(c, item.ctx));
          ch.append(w);
        });
        ans.append(ch);
      }
      card.append(ans);
    }

    body.replaceChildren(card);

    if (!revealed) {
      const revBtn = el('button', null, { type: 'button', className: 'fx-go wide' });
      revBtn.append(el('span', '说完了，看地道接法'));
      revBtn.onclick = reveal;
      foot.replaceChildren(revBtn);
    } else {
      const nxtBtn = el('button', null, { type: 'button', className: 'fx-go wide' });
      nxtBtn.append(el('span', idx + 1 < list.length ? '下一句 →' : '完成本组 ✓'));
      nxtBtn.onclick = nextCard;
      foot.replaceChildren(nxtBtn);
    }

    if (autoPlay && window.speechSynthesis) {
      setTimeout(() => { if (box.isConnected && !revealed) playPrompt(0.94, listenBtn); }, 180);
    }
  }

  function flashNote() {  // 上一句「我的句子」的判分：用上了那句才算会
    const ok = flash.grade === 'good';
    const n = el('p', null, { className: 'fx-note fx-mine' + (ok ? ' good' : ''), role: 'status' });
    n.append(ic(ok ? 'ok' : 'spark'), zh('span', ok ? `上一句用上了 · ${flash.days} 天后再考你` : '上一句没用上要练的那句，明天再来：'));
    if (!ok) n.append(fr('b', flash.target));
    flash = null;
    return n;
  }

  function paintFinish() {
    stopTimer();
    const t = el('div', null, { className: 'fx-fin' });
    if (flash) t.append(flashNote());
    const n = el('div', null, { className: 'fx-finn' });
    n.append(el('b', String(doneCount || list.length)), el('span', ' 句接话完成'));
    const acts = el('div', null, { className: 'fx-acts' });
    const replay = el('button', '再刷一遍', { type: 'button', className: 'fx-tl pri' });
    replay.onclick = () => { idx = 0; paintCard(true); };
    const back = el('button', '回到法语页', { type: 'button', className: 'fx-go' });
    back.onclick = leave;
    acts.append(replay, back);
    t.append(ic('ok', 'fx-i big'), n, zh('p', '今天这颗左半边已点亮！去右侧真场景对聊几轮，把刚记住的句块直接用出来。', 'fx-hint'), acts);
    body.replaceChildren(t);
    foot.replaceChildren();
    ctr.textContent = '';
  }

  function leave() {
    stopTimer();
    if (asr.isActive()) asr.stop('cancel');
    asr.destroy();
    window.speechSynthesis?.cancel();
    removeEventListener('keydown', keys);
    home();
  }
  const keys = e => {
    if (!box.isConnected) { asr.destroy(); return removeEventListener('keydown', keys); }
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
  };
  addEventListener('keydown', keys);
  loadPack(packId);
  return box;
}

// =========================================================================
// 练习台 2：真场景乒乓对聊（连续 6–8 轮不打断纠错，每句中文在法语上面，聊完一键出复盘卡）
// =========================================================================
export function chatStage(packsData, initialScenarioId, home, sync) {
  let sc = packsData.scenarios.find(s => s.id === initialScenarioId) || packsData.scenarios[0];
  let history = [];
  let hint = null;
  let busy = false;
  let recapMode = false;
  let liveCall = false;
  let blindMode = false;
  let callPhase = 'idle'; // idle | ai_speaking | listening | thinking
  let silenceT = 0, countdownI = 0, reopenT = 0, callGen = 0, sendAt = 0;
  let lastSpeechAt = 0, hasInterim = false;
  const PAUSE_MODES = [
    { ms: 3000, label: '停顿 3s 发' },
    { ms: 4500, label: '停顿 4.5s 发' },
    { ms: 0, label: '按空格发' },
  ];
  let pauseIdx = 0; // 默认 3s，避免法语思考或转写卡顿时被提前截断

  const box = el('section', null, { className: 'fx-stage fx-chat', tabIndex: -1, ariaLabel: '真场景乒乓对聊' });
  const top = el('header', null, { className: 'fx-stop' });
  const turnBadge = el('span', '第 0 / 6 轮', { className: 'fx-ctr' });
  const callBtn = el('button', '📞 真实连麦', { type: 'button', className: 'fx-tl fx-call-btn', title: '免提连续对话：对方说完自动开麦，你停顿 1.8 秒自动发送' });
  const blindBtn = el('button', '🙈 盲听：关', { type: 'button', className: 'fx-tl ghost fx-blind-btn', title: '开启后先隐藏对方文字，纯靠听觉对话，听不懂再点气泡看字' });
  const recapBtn = el('button', null, { type: 'button', className: 'fx-tl pri' });
  recapBtn.append(ic('spark'), el('span', '结束并复盘'));
  recapBtn.disabled = true;
  top.append(backBtn(() => leave()), el('h2', '真场景乒乓对聊'), turnBadge, callBtn, blindBtn, recapBtn);

  const left = el('aside', null, { className: 'fx-chat-l' });
  left.dataset.scrollOk = '';
  const right = el('div', null, { className: 'fx-chat-r' });
  box.append(top, left, right);

  const liveBar = el('div', null, { className: 'fx-livebar' });
  liveBar.hidden = true;
  const liveDot = el('i', null, { className: 'fx-ldot' });
  const liveTxt = zh('span', '', 'fx-ltxt');
  const pauseBtn = el('button', PAUSE_MODES[pauseIdx].label, { type: 'button', className: 'fx-tl ghost fx-lpause', title: '点击切换自动发送等待时长（3秒 / 4.5秒 / 按空格手动发）' });
  const sendNowBtn = el('button', '立刻发 ⏎', { type: 'button', className: 'fx-tl pri fx-lsendnow', title: '说完了不等倒计时，立刻发送（也可按空格键）' });
  const bargeBtn = el('button', '✋ 抢话 / 轮到我', { type: 'button', className: 'fx-tl ghost fx-lbarge' });
  const hangBtn = el('button', '挂断', { type: 'button', className: 'fx-tl fx-lhang' });
  liveBar.append(liveDot, liveTxt, pauseBtn, sendNowBtn, bargeBtn, hangBtn);

  const feed = el('div', null, { className: 'fx-feed' });
  feed.dataset.scrollOk = '';
  const hintBar = el('div', null, { className: 'fx-hintbar' });
  hintBar.hidden = true;

  const composer = el('div', null, { className: 'fx-comp' });
  const micBtn = el('button', null, { type: 'button', className: 'fx-tl voice fx-cmic', title: '按住或点击说口语' });
  micBtn.append(ic('mic'), el('span', '说'));
  const input = el('textarea', null, { className: 'fx-cinput', rows: 2, placeholder: '点左边话筒直接说法语，或者直接打字回他…', lang: 'fr' });
  const hintBtn = el('button', '卡壳提示', { type: 'button', className: 'fx-tl ghost' });
  const sendBtn = el('button', null, { type: 'button', className: 'fx-go fx-csend' });
  sendBtn.append(ic('send'), el('span', '发送'));
  sendBtn.disabled = true;
  composer.append(micBtn, input, hintBtn, sendBtn);
  const statusEl = el('p', '', { className: 'fx-err', role: 'status' });
  right.append(liveBar, feed, hintBar, composer, statusEl);

  function clearCallTimers() {
    clearTimeout(silenceT); silenceT = 0;
    clearInterval(countdownI); countdownI = 0;
    clearTimeout(reopenT); reopenT = 0;
    sendAt = 0;
  }
  function paintLiveBar() {
    callBtn.classList.toggle('on', liveCall);
    callBtn.textContent = liveCall ? '📞 连麦中' : '📞 真实连麦';
    const prepBtn = left.querySelector('.fx-prep-go');
    if (prepBtn) prepBtn.textContent = liveCall ? '📞 连麦进行中 · 点此挂断' : '📞 准备好了，开启真实连麦';
    liveBar.hidden = !liveCall || recapMode;
    liveBar.dataset.phase = callPhase;
    bargeBtn.hidden = callPhase !== 'ai_speaking';
    pauseBtn.hidden = !liveCall || recapMode;
    sendNowBtn.hidden = !(callPhase === 'listening' && input.value.trim());
    const mode = PAUSE_MODES[pauseIdx];
    if (callPhase === 'ai_speaking') liveTxt.textContent = '对方正在说话…说完自动开麦';
    else if (callPhase === 'listening') {
      if (sendAt > Date.now()) {
        const leftS = Math.max(0.1, (sendAt - Date.now()) / 1000).toFixed(1);
        liveTxt.textContent = `停顿检测中 · ${leftS}s 后发送（接着说会立刻取消）`;
      } else if (hasInterim) {
        liveTxt.textContent = '正在听你说法语…（说完会等停稳再发）';
      } else {
        liveTxt.textContent = mode.ms ? `轮到你了，直接开口（${mode.label} · 空格可立刻发）` : '轮到你了，说完按空格或点「立刻发」';
      }
    } else if (callPhase === 'thinking') liveTxt.textContent = '对方正在接你的话…';
    else liveTxt.textContent = '连麦已就绪';
  }
  function scheduleAutoSend() {
    clearTimeout(silenceT); silenceT = 0;
    clearInterval(countdownI); countdownI = 0;
    sendAt = 0;
    const mode = PAUSE_MODES[pauseIdx];
    if (!liveCall || busy || callPhase !== 'listening' || !input.value.trim() || !mode.ms) {
      paintLiveBar();
      return;
    }
    // 转写还在出临时字（interim）时，多给 1.5s 缓冲，绝不在半句卡顿时截断
    const waitMs = hasInterim ? mode.ms + 1500 : mode.ms;
    const gen = callGen;
    sendAt = Date.now() + waitMs;
    paintLiveBar();
    countdownI = setInterval(() => {
      if (!liveCall || busy || gen !== callGen || !sendAt) { clearInterval(countdownI); countdownI = 0; return; }
      paintLiveBar();
    }, 200);
    silenceT = setTimeout(() => {
      clearInterval(countdownI); countdownI = 0; sendAt = 0;
      if (liveCall && !busy && gen === callGen && input.value.trim()) sendMessage();
    }, waitMs);
  }
  function openMicForCall(gen) {
    if (!liveCall || busy || recapMode || gen !== callGen || !box.isConnected) return;
    if (!asr.supported()) { statusEl.textContent = '当前浏览器不支持语音听写，请用 Edge 打开工作台。'; stopLiveCall(); return; }
    hasInterim = false;
    callPhase = 'listening';
    paintLiveBar();
    input.value = '';
    asr.reset('');
    micBtn.classList.add('on');
    micBtn.lastChild.textContent = '停';
    asr.start();
  }
  function speakThenListen(text) {
    clearCallTimers();
    if (asr.isActive()) asr.stop('cancel');
    const gen = ++callGen;
    if (!window.speechSynthesis || !text) {
      if (liveCall) reopenT = setTimeout(() => openMicForCall(gen), 220);
      return;
    }
    if (liveCall) { callPhase = 'ai_speaking'; paintLiveBar(); }
    say(text, null, 0.95, () => {
      if (!liveCall || gen !== callGen || !box.isConnected || recapMode) return;
      reopenT = setTimeout(() => openMicForCall(gen), 320); // 留 320ms 防扬声器回声进麦
    });
  }
  function startLiveCall() {
    if (!asr.supported()) { statusEl.textContent = '连麦模式需要语音识别，请用 Edge 打开 http://127.0.0.1:8790。'; return; }
    liveCall = true;
    statusEl.textContent = '';
    const lastAi = [...history].reverse().find(m => m.role === 'ai');
    if (userTurns() === 0 && lastAi) speakThenListen(lastAi.text);
    else openMicForCall(++callGen);
  }
  function stopLiveCall() {
    liveCall = false;
    callPhase = 'idle';
    callGen++;
    clearCallTimers();
    if (asr.isActive()) asr.stop('user');
    window.speechSynthesis?.cancel();
    paintLiveBar();
  }

  callBtn.onclick = () => (liveCall ? stopLiveCall() : startLiveCall());
  hangBtn.onclick = stopLiveCall;
  pauseBtn.onclick = () => {
    pauseIdx = (pauseIdx + 1) % PAUSE_MODES.length;
    pauseBtn.textContent = PAUSE_MODES[pauseIdx].label;
    scheduleAutoSend();
  };
  sendNowBtn.onclick = () => { if (input.value.trim() && !busy) sendMessage(); };
  bargeBtn.onclick = () => {
    window.speechSynthesis?.cancel();
    clearCallTimers();
    openMicForCall(++callGen);
  };
  blindBtn.onclick = () => {
    blindMode = !blindMode;
    blindBtn.classList.toggle('on', blindMode);
    blindBtn.textContent = blindMode ? '🙈 盲听：开' : '🙈 盲听：关';
    feed.classList.toggle('blind', blindMode);
  };

  const asr = createFrenchRecognizer({
    continuous: true,
    useMeter: false,
    isAlive: () => box.isConnected,
    onUpdate({ full, interim }) {
      const prev = input.value;
      input.value = full;
      sendBtn.disabled = busy || !full.trim();
      hasInterim = !!interim;
      if (liveCall && !busy && full.trim() && (full !== prev || !silenceT)) {
        lastSpeechAt = Date.now();
        scheduleAutoSend();
      } else if (liveCall && callPhase === 'listening') {
        paintLiveBar();
      }
    },
    onStatus(msg, kind) {
      if (kind === 'speech' && liveCall && !busy) {
        // 浏览器检测到你又开口出声：立刻重置停顿倒计时，绝不打断
        lastSpeechAt = Date.now();
        clearTimeout(silenceT); silenceT = 0;
        clearInterval(countdownI); countdownI = 0;
        sendAt = 0;
        paintLiveBar();
      }
      if (kind === 'error') {
        statusEl.textContent = msg;
        if (liveCall) stopLiveCall();
      }
    },
    onStop() {
      hasInterim = false;
      micBtn.classList.remove('on');
      micBtn.lastChild.textContent = '说';
      sendBtn.disabled = busy || !input.value.trim();
    },
  });

  micBtn.onclick = () => {
    if (!asr.supported()) { statusEl.textContent = '浏览器不支持语音听写，可以直接打字聊天'; return; }
    if (asr.isActive()) { asr.stop('user'); return; }
    window.speechSynthesis?.cancel();
    statusEl.textContent = '';
    asr.reset(input.value);
    micBtn.classList.add('on');
    micBtn.lastChild.textContent = '停';
    asr.start();
  };

  input.addEventListener('input', () => {
    if (!asr.isActive()) asr.reset(input.value);
    sendBtn.disabled = busy || !input.value.trim();
  });
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && input.value.trim() && !busy) {
      e.preventDefault();
      sendMessage();
    }
  });
  sendBtn.onclick = sendMessage;

  hintBtn.onclick = () => {
    const h = hint || {
      zh: `先顺着他的话回一句，再反问一句「你呢？」（参考：${sc.chunks[0]}）`,
      fr: sc.chunks[0] + ' ! Et toi ?',
    };
    hintBar.replaceChildren();
    const txt = el('div');
    txt.append(zh('p', '卡壳可以直接这么接：' + h.zh, 'fx-hb-zh'), fr('p', h.fr, 'fx-hb-fr'));
    const use = el('button', '听一遍', { type: 'button', className: 'fx-tl pri' });
    use.onclick = () => say(h.fr, use, 0.92);
    hintBar.append(txt, use);
    hintBar.hidden = false;
  };

  function userTurns() { return history.filter(m => m.role === 'user').length; }

  // 新话题：输入框留空就按当前场景包随机出一个没聊过的；renderLeft 重画时保留输入和生成状态
  const topicInput = el('input', null, { type: 'text', className: 'fx-nt-in', maxLength: 200, placeholder: '想聊什么话题？留空随机生成', ariaLabel: '新话题' });
  const topicBtn = el('button', '🎲 新话题', { type: 'button', className: 'fx-tl pri fx-nt-go' });
  const topicBox = el('div', null, { className: 'fx-nt' });
  topicBox.append(topicInput, topicBtn);
  let genBusy = false;
  async function newTopic(btn = topicBtn) {
    if (genBusy || busy) return;
    genBusy = true;
    const label = btn.textContent;
    topicBtn.disabled = topicInput.disabled = btn.disabled = true;
    btn.textContent = '生成中…';
    statusEl.textContent = '';
    try {
      const pack = ['gym', 'campus', 'daily', 'custom'].includes(sc.pack) ? sc.pack : 'custom';
      const r = await ask('/api/french/chat/new-scenario', { pack, topic: topicInput.value.trim() });
      if (!r.ok) { statusEl.textContent = '新话题没生成出来：' + (r.why || 'AI 伙伴连不上，稍后再试'); return; }
      packsData.scenarios.unshift(r.scenario);
      topicInput.value = '';
      startScenario(r.scenario);
      sync();
    } catch (e) {
      statusEl.textContent = '新话题没生成出来：' + (e.message || '请稍后再试');
    } finally {
      genBusy = false;
      topicBtn.disabled = topicInput.disabled = btn.disabled = false;
      btn.textContent = label;
    }
  }
  topicBtn.onclick = () => newTopic();
  topicInput.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); newTopic(); }
  });

  function renderLeft() {
    left.replaceChildren();
    const sw = el('div', null, { className: 'fx-sc-list' });
    packsData.scenarios.forEach(item => {
      const b = el('button', (item.custom ? '✨ ' : '') + item.title_zh, { type: 'button', className: 'fx-sc-opt' + (item.id === sc.id ? ' on' : '') });
      b.dataset.noI18n = '';
      b.onclick = () => { if (item.id !== sc.id) startScenario(item); };
      sw.append(b);
    });
    const info = el('div', null, { className: 'fx-cinfo' });
    info.append(
      zh('h3', sc.title_zh),
      fr('p', sc.title_fr, 'fx-csub'),
      zh('p', `聊天对象：${sc.partner}`, 'fx-cmeta'),
      zh('p', `目标：${sc.goal_zh}`, 'fx-cgoal'),
    );
    const chBox = el('div', null, { className: 'fx-cchunks' });
    chBox.append(zh('small', '救命句块（点击听发音）'));
    const chWrap = el('div', null, { className: 'fx-rchunks' });
    sc.chunks.forEach(c => {
      const b = el('button', null, { type: 'button', className: 'fx-chunk' });
      b.append(fr('b', c));
      b.onclick = () => say(c, b, 0.92);
      chWrap.append(b);
    });
    chBox.append(chWrap);
    const goLive = el('button', '📞 准备好了，开启真实连麦', { type: 'button', className: 'fx-go wide fx-prep-go' });
    goLive.onclick = () => (liveCall ? stopLiveCall() : startLiveCall());
    left.append(topicBox, sw, info, chBox, goLive);
  }

  function addBubble(m) {
    const b = el('div', null, { className: 'fx-bub ' + m.role });
    if (m.role === 'ai') {
      const txtWrap = el('div', null, { className: 'fx-btxt' });
      if (m.zh) txtWrap.append(zh('p', m.zh, 'fx-bzh'));
      txtWrap.append(fr('p', m.text, 'fx-bfr'));
      const row = el('div', null, { className: 'fx-bfr-row' });
      const sp = el('button', null, { type: 'button', className: 'fx-bspk', title: '听一遍法语' });
      sp.append(ic('spk'));
      sp.onclick = e => { e.stopPropagation(); say(m.text, sp, 0.95); };
      row.append(txtWrap, sp);
      b.append(row);
      b.title = '盲听模式下点击可显隐文字';
      b.onclick = () => { if (blindMode) b.classList.toggle('peek'); };
    } else {
      b.append(fr('p', m.text, 'fx-bfr'));
    }
    feed.append(b);
    feed.scrollTop = feed.scrollHeight;
    return b;
  }

  function attachFix(afterNode, r) {
    const fixFr = (r.fix_fr || '').trim();
    const fixWhy = (r.fix_why || '').trim();
    const pronTip = (r.pron_tip || '').trim();
    const boxFix = el('div', null, { className: 'fx-cfix' + (!fixFr ? ' ok' : '') });
    if (fixFr) {
      const topR = el('div', null, { className: 'fx-cfix-top' });
      const txt = el('div', null, { className: 'fx-cfix-txt' });
      txt.append(zh('span', '更地道：', 'fx-cfix-lbl'), fr('b', fixFr, 'fx-cfix-fr'));
      const btns = el('div', null, { className: 'fx-pron-btns' });
      const sp1 = el('button', null, { type: 'button', className: 'fx-bspk', title: '听原速示范' });
      sp1.append(ic('spk'));
      sp1.onclick = () => say(fixFr, sp1, 0.94);
      const sp2 = el('button', '慢', { type: 'button', className: 'fx-bspk fx-bspk-s', title: '听慢速跟读' });
      sp2.onclick = () => say(fixFr, sp2, 0.74);
      btns.append(sp1, sp2);
      topR.append(txt, btns);
      boxFix.append(topR);
      if (fixWhy) boxFix.append(zh('p', fixWhy, 'fx-cfix-why'));
    } else {
      boxFix.append(zh('p', '✓ 这句表达很地道！', 'fx-cfix-ok'));
    }
    if (pronTip) boxFix.append(zh('p', `🎙 发音：${pronTip}`, 'fx-cfix-pron'));
    afterNode.after(boxFix);
    feed.scrollTop = feed.scrollHeight;
  }

  function startScenario(nextSc) {
    if (liveCall) stopLiveCall();
    sc = nextSc;
    recapMode = false;
    hint = null;
    hintBar.hidden = true;
    statusEl.textContent = '';
    composer.hidden = false;
    recapBtn.hidden = false;
    recapBtn.disabled = true;
    history = [{ role: 'ai', text: sc.opener_fr, zh: sc.opener_zh }];
    turnBadge.textContent = '第 0 / 6 轮';
    feed.replaceChildren();
    addBubble(history[0]);
    renderLeft();
    if (window.speechSynthesis) {
      setTimeout(() => { if (box.isConnected && !liveCall) say(sc.opener_fr, null, 0.95); }, 180);
    }
  }

  async function sendMessage() {
    const text = input.value.trim();
    if (!text || busy) return;
    clearCallTimers();
    if (asr.isActive()) asr.stop('submit');
    window.speechSynthesis?.cancel();
    busy = true;
    if (liveCall) { callPhase = 'thinking'; paintLiveBar(); }
    statusEl.textContent = '';
    hintBar.hidden = true;
    const prevHistory = history.map(m => ({ role: m.role, text: m.text }));
    history.push({ role: 'user', text });
    const userBub = addBubble({ role: 'user', text });
    input.value = '';
    asr.reset('');
    sendBtn.disabled = true;
    const typing = el('div', '对方正在回复…', { className: 'fx-bub ai typing' });
    feed.append(typing);
    feed.scrollTop = feed.scrollHeight;
    try {
      const r = await ask('/api/french/chat/turn', { scenario_id: sc.id, history: prevHistory, user_text: text });
      typing.remove();
      if (!r.ok) {
        statusEl.textContent = r.why || 'AI 伙伴连不上，稍后再试';
        if (liveCall) stopLiveCall();
      } else {
        attachFix(userBub, r);
        const aiMsg = { role: 'ai', text: r.reply_fr, zh: r.reply_zh };
        history.push(aiMsg);
        hint = { fr: r.hint_reply_fr, zh: r.hint_reply_zh };
        addBubble(aiMsg);
        const n = userTurns();
        turnBadge.textContent = `第 ${n} / 6 轮`;
        recapBtn.disabled = false;
        if (n >= 6) statusEl.textContent = '已经聊满 6 轮啦！可以接着聊，或点右上角「结束并复盘」拿地道金句。';
        sync();
        busy = false; // 先解除 busy，便于 TTS 结束后立刻自动开麦
        if (box.isConnected) speakThenListen(r.reply_fr);
      }
    } catch (e) {
      typing.remove();
      statusEl.textContent = e.message || '发送失败';
      if (liveCall) stopLiveCall();
    } finally {
      busy = false;
      sendBtn.disabled = !input.value.trim();
    }
  }

  recapBtn.onclick = async () => {
    if (busy || !userTurns()) return;
    if (liveCall) stopLiveCall();
    if (asr.isActive()) asr.stop('cancel');
    window.speechSynthesis?.cancel();
    busy = true;
    recapBtn.disabled = true;
    statusEl.textContent = '正在提炼最关键的 2–3 条改法和法国年轻人金句…';
    try {
      const r = await ask('/api/french/chat/recap', {
        scenario_id: sc.id,
        history: history.map(m => ({ role: m.role, text: m.text })),
      });
      if (!r.ok) {
        statusEl.textContent = r.why || '复盘失败';
        recapBtn.disabled = false;
        return;
      }
      recapMode = true;
      composer.hidden = true;
      hintBar.hidden = true;
      recapBtn.hidden = true;
      statusEl.textContent = '';
      paintRecap(r);
      sync();
    } catch (e) {
      statusEl.textContent = e.message || '复盘失败';
      recapBtn.disabled = false;
    } finally {
      busy = false;
    }
  };

  function paintRecap(r) {
    const card = el('div', null, { className: 'fx-recap' });
    card.append(zh('p', r.bravo, 'fx-note good'));
    if (r.used?.length) {  // 这几天在练的句子，聊天里自己用出来了：算复习过一次
      const u = el('div', null, { className: 'fx-note fx-mine good', role: 'status' });
      u.append(ic('ok'), zh('span', `你自己用上了 ${r.used.length} 句在练的表达，算复习过：`));
      r.used.forEach(c => u.append(fr('b', c.fr)));
      card.append(u);
    }

    // 3 句法国年轻人地道金句
    if (r.chunks?.length) {
      card.append(zh('h3', '明天就能直接甩出来的 3 句地道金句'));
      const list = el('div', null, { className: 'fx-rc-list' });
      r.chunks.forEach(c => {
        const row = el('div', null, { className: 'fx-rrep' });
        const txt = el('div');
        txt.append(zh('p', `${c.zh} · ${c.when}`, 'fx-rrep-zh'), fr('p', c.fr, 'fx-rrep-fr'));
        const sp = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
        sp.append(ic('spk'), el('span', '听'));
        sp.onclick = () => say(c.fr, sp, 0.92);
        row.append(txt, btnRow(sp, keepBtn(c, `${sc.title_zh} · ${c.when}`)));
        list.append(row);
      });
      card.append(list);
    }

    // 最多 3 条关键改法
    card.append(zh('h3', r.fautes?.length ? `最值得改的 ${r.fautes.length} 处（已自动记入纠错本）` : '这次聊得超级自然，几乎没有硬伤！'));
    if (r.fautes?.length) {
      const ul = el('ul', null, { className: 'fx-fautes' });
      r.fautes.forEach(f => {
        const li = el('li');
        const row = el('div', null, { className: 'fx-faute-row' });
        const p = el('p');
        p.append(fr('s', f.faux), el('span', ' → '), fr('b', f.correct));
        row.append(p);
        const sp = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
        sp.append(ic('spk'), el('span', '听'));
        sp.onclick = () => say(f.correct, sp, 0.92);
        row.append(sp);
        li.append(row, zh('small', f.pourquoi));
        ul.append(li);
      });
      card.append(ul);
    }

    const acts = el('div', null, { className: 'fx-acts' });
    const again = el('button', '换个场景继续聊', { type: 'button', className: 'fx-go' });
    again.onclick = () => {
      const i = packsData.scenarios.findIndex(x => x.id === sc.id);
      startScenario(packsData.scenarios[(i + 1) % packsData.scenarios.length]);
    };
    const fresh = el('button', '🎲 生成全新话题', { type: 'button', className: 'fx-tl pri' });
    fresh.onclick = () => newTopic(fresh);
    const done = el('button', '回到法语页', { type: 'button', className: 'fx-tl' });
    done.onclick = leave;
    acts.append(again, fresh, done);
    card.append(acts);
    feed.replaceChildren(card);
  }

  function leave() {
    liveCall = false; callGen++;
    clearCallTimers();
    if (asr.isActive()) asr.stop('cancel');
    asr.destroy();
    window.speechSynthesis?.cancel();
    removeEventListener('keydown', keys);
    home();
  }
  const keys = e => {
    if (!box.isConnected) { asr.destroy(); return removeEventListener('keydown', keys); }
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
    if (e.code === 'Space' && liveCall && callPhase === 'listening' && document.activeElement !== input && document.activeElement !== topicInput && input.value.trim() && !busy) {
      e.preventDefault();
      sendMessage();
    }
  };
  addEventListener('keydown', keys);
  startScenario(sc);
  return box;
}

// =========================================================================
// 练习台 3：3 分钟个人生活「语岛」故事（讲今天一件真事 → 朋友接茬 → 30 秒地道版 + 影子跟读）
// =========================================================================
export function islandStage(packsData, initialIslandId, home, sync) {
  let island = packsData.islands.find(i => i.id === initialIslandId) || packsData.islands[0];
  let phase = 'tell', shadowTarget = '', shadowNatEl = null, shadowResEl = null, shadowBtn = null, orb = null;

  const box = el('section', null, { className: 'fx-stage fx-speak', tabIndex: -1, ariaLabel: '个人生活语岛' });
  const top = el('header', null, { className: 'fx-stop' });
  const pills = el('div', null, { className: 'fx-pills' });
  top.append(backBtn(() => leave()), el('h2', '今日生活语岛'), pills);

  const left = el('div', null, { className: 'fx-spl' });
  const right = el('div', null, { className: 'fx-spr' });
  right.dataset.scrollOk = '';

  const titleFr = fr('p', '', 'fx-scene');
  const promptZh = zh('p', '', 'fx-isl-prompt');
  const mic = el('button', null, { type: 'button', className: 'fx-mic fx-orb big' });
  const micT = el('span', '讲件今天的小事');
  mic.append(ic('mic'), micT);
  queueMicrotask(() => { if (mic.isConnected) orb = mountFrenchOrb(mic); });
  const status = el('p', '像发微信语音一样，随口讲 1 分钟今天真实发生的事。', { className: 'fx-status', role: 'status' });
  const sayBox = el('div', null, { className: 'fx-sayc' });
  sayBox.append(mic, status);
  left.append(titleFr, promptZh, sayBox);

  const editor = el('textarea', null, { className: 'fx-type fx-live-ed', rows: 5, placeholder: '点左边话筒开始讲，或者直接写几句法语…', lang: 'fr' });
  const sendBtn = el('button', '生成朋友回应 + 30 秒地道版', { type: 'button', className: 'fx-go fx-send' });
  sendBtn.disabled = true;
  const clearBtn = el('button', '清空', { type: 'button', className: 'fx-tl ghost' });
  const rActs = el('div', null, { className: 'fx-racts' });
  rActs.append(sendBtn, clearBtn);

  function renderPills() {
    pills.replaceChildren(...packsData.islands.map(isl => {
      const b = el('button', `${isl.icon} ${isl.zh}`, { type: 'button', className: 'fx-pill' + (isl.id === island.id ? ' on' : '') });
      b.dataset.noI18n = '';
      b.onclick = () => { island = isl; resetStory(); };
      return b;
    }));
  }

  function resetStory() {
    if (asr.isActive()) asr.stop('cancel');
    phase = 'tell'; shadowTarget = '';
    titleFr.textContent = `${island.icon} ${island.fr}`;
    promptZh.textContent = island.prompt;
    micT.textContent = '讲件今天的小事';
    editor.value = ''; asr.reset('');
    sendBtn.disabled = true;
    right.replaceChildren(zh('h3', '你的真实小故事（说完直接生成地道口语版）'), editor, rActs);
    renderPills();
  }

  const asr = createFrenchRecognizer({
    continuous: true,
    useMeter: true,
    meterNode: mic,
    isAlive: () => box.isConnected,
    onUpdate({ full }) {
      if (phase === 'shadow') {
        if (shadowNatEl && shadowTarget) {
          const diff = full ? compareFrench(full, shadowTarget) : null;
          renderDiffInto(shadowNatEl, diff, shadowTarget);
          if (shadowResEl && diff) shadowResEl.textContent = `跟读匹配度：${diff.score}%`;
        }
        return;
      }
      editor.value = full;
      sendBtn.disabled = !full.trim() || box.classList.contains('think');
    },
    onEnergy(lvl) { orb?.setEnergy(lvl); },
    onStatus(msg) { status.textContent = msg; },
    onStop({ full }) {
      orb?.setMode('idle');
      mic.classList.remove('on');
      if (phase === 'shadow') {
        micT.textContent = '再跟读一遍';
        if (shadowBtn) { shadowBtn.classList.remove('on'); shadowBtn.lastChild.textContent = '再跟读一遍'; }
      } else {
        micT.textContent = full ? '继续讲' : '讲件今天的小事';
        sendBtn.disabled = !full.trim();
      }
    },
  });

  mic.onclick = () => {
    if (!asr.supported()) { status.textContent = '浏览器不支持语音听写，可在右侧直接输入。'; return; }
    if (asr.isActive()) { asr.stop('user'); return; }
    window.speechSynthesis?.cancel();
    if (phase === 'shadow') asr.reset('');
    else asr.reset(editor.value);
    mic.classList.add('on');
    micT.textContent = '说完点停';
    orb?.setMode('listen');
    asr.start();
  };

  editor.addEventListener('input', () => {
    if (!asr.isActive()) asr.reset(editor.value);
    sendBtn.disabled = !editor.value.trim();
  });
  clearBtn.onclick = () => { editor.value = ''; asr.reset(''); sendBtn.disabled = true; };

  sendBtn.onclick = async () => {
    const text = editor.value.trim();
    if (!text) return;
    if (asr.isActive()) asr.stop('submit');
    box.classList.add('think');
    sendBtn.disabled = true;
    orb?.setMode('think');
    status.textContent = '法国朋友正在听你讲故事，并为你润色 30 秒地道版…';
    try {
      const r = await ask('/api/french/island', { island_id: island.id, text });
      box.classList.remove('think');
      orb?.setMode('idle');
      if (!r.ok) { status.textContent = r.why || '生成失败'; sendBtn.disabled = false; return; }
      phase = 'shadow';
      shadowTarget = r.story_fr;
      micT.textContent = '跟读 30 秒地道版';
      status.textContent = '先听两遍地道版，再点话筒影子跟读——明天遇到同学就能直接讲这个故事！';
      paintResult(r);
      sync();
    } catch (e) {
      box.classList.remove('think');
      orb?.setMode('idle');
      status.textContent = e.message || '生成失败';
      sendBtn.disabled = false;
    }
  };

  function paintResult(r) {
    right.replaceChildren();
    // 1. 朋友回应（中文在上，法语在下）
    const reactBox = el('div', null, { className: 'fx-rrep' });
    const rt = el('div');
    rt.append(zh('p', r.react_zh, 'fx-rrep-zh'), fr('p', r.react_fr, 'fx-rrep-fr'));
    const rsp = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
    rsp.append(ic('spk'), el('span', '听'));
    rsp.onclick = () => say(r.react_fr, rsp, 0.95);
    reactBox.append(rt, rsp);
    right.append(zh('h3', '法国朋友先接你的茬'), reactBox);

    // 2. 30 秒地道口语版（中文在上 + 法语逐词跟读高亮）
    const natBox = el('div', null, { className: 'fx-nat' });
    natBox.append(zh('p', r.story_zh, 'fx-rrep-zh'));
    shadowNatEl = fr('p', r.story_fr);
    shadowResEl = el('small', '', { className: 'fx-logged' });
    const btns = el('div', null, { className: 'fx-nat-btns' });
    const p1 = el('button', null, { type: 'button', className: 'fx-tl pri' });
    p1.append(ic('spk'), el('span', '听地道版'));
    p1.onclick = () => say(r.story_fr, p1, 0.94);
    const p2 = el('button', null, { type: 'button', className: 'fx-tl' });
    p2.append(ic('spk'), el('span', '慢速'));
    p2.onclick = () => say(r.story_fr, p2, 0.78);
    shadowBtn = el('button', null, { type: 'button', className: 'fx-tl voice' });
    shadowBtn.append(ic('mic'), el('span', '影子跟读'));
    shadowBtn.onclick = () => mic.click();
    btns.append(p1, p2, shadowBtn);
    natBox.append(shadowNatEl, btns, shadowResEl);
    right.append(zh('h3', '你的 30 秒地道口语版（明天直接讲给同学听）'), natBox);

    if (r.fautes?.length) {
      right.append(zh('h3', `关键改法（${r.fautes.length} 处）`));
      const ul = el('ul', null, { className: 'fx-fautes' });
      r.fautes.forEach(f => {
        const li = el('li');
        const p = el('p');
        p.append(fr('s', f.faux), el('span', ' → '), fr('b', f.correct));
        li.append(p, zh('small', f.pourquoi));
        ul.append(li);
      });
      right.append(ul);
    }

    if (r.chunks?.length) {
      right.append(zh('h3', '值得收下的说法'));
      const list = el('div', null, { className: 'fx-rc-list' });
      r.chunks.forEach(c => {
        const row = el('div', null, { className: 'fx-rrep' });
        const txt = el('div');
        txt.append(zh('p', c.zh, 'fx-rrep-zh'), fr('p', c.fr, 'fx-rrep-fr'));
        const sp = el('button', null, { type: 'button', className: 'fx-tl pri fx-f-spk' });
        sp.append(ic('spk'), el('span', '听'));
        sp.onclick = () => say(c.fr, sp, 0.92);
        row.append(txt, btnRow(sp, keepBtn(c, island.zh)));
        list.append(row);
      });
      right.append(list);
    }

    const acts = el('div', null, { className: 'fx-acts' });
    const again = el('button', '再讲一个故事', { type: 'button', className: 'fx-tl pri' });
    again.onclick = resetStory;
    const back = el('button', '回到法语页', { type: 'button', className: 'fx-go' });
    back.onclick = leave;
    acts.append(again, back);
    right.append(acts);
  }

  function leave() {
    liveCall = false; callGen++;
    clearCallTimers();
    if (asr.isActive()) asr.stop('cancel');
    asr.destroy();
    window.speechSynthesis?.cancel();
    removeEventListener('keydown', keys);
    home();
  }
  const keys = e => {
    if (!box.isConnected) { asr.destroy(); return removeEventListener('keydown', keys); }
    if (e.key === 'Escape') { e.preventDefault(); leave(); }
  };
  addEventListener('keydown', keys);
  box.append(top, left, right);
  resetStory();
  return box;
}
