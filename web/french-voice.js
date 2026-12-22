// 法语语音识别 + 朗读 + 逐词比对纠错共享引擎（供 Module 1 开口卡片 & Module 2 今日一说共用）
// 1. createFrenchRecognizer: 同步启动不抢 Windows 麦、audio-capture 自动释放音量流、onend 落袋 interim 后重建干净实例、防双击竞态。
// 2. compareFrench(said, expected): 针对法语缩合/重音/标点优化的 LCS 逐词比对，返回匹配度、说对/漏错词标注与自评建议。
// 3. speakFrench(text, opts): 支持正常语速（0.94×）与慢速（0.72×）法语语音朗读。

const SR_CTOR = () => window.SpeechRecognition || window.webkitSpeechRecognition || null;

// ---- 法语朗读（支持正常 / 慢速） ----
export const hasFrenchVoice = () => !!(window.speechSynthesis?.getVoices() || []).find(v => /^fr/i.test(v.lang));
window.speechSynthesis?.getVoices();

export function speakFrench(text, { rate = 0.94, btn = null, onEnd = null } = {}) {
  const s = window.speechSynthesis;
  if (!s || !text) { onEnd?.(); return; }
  s.cancel();
  const u = new SpeechSynthesisUtterance(String(text).replace(/[«»]/g, ''));
  u.lang = 'fr-FR';
  u.rate = rate;
  const local = 'testMode' in document.documentElement.dataset; // 测试模式不连外网：Edge 的在线语音会把文字发给微软，只用装在本机的
  const v = (s.getVoices() || []).find(x => /^fr/i.test(x.lang) && (!local || x.localService));
  if (local && !v) { onEnd?.(); return; }
  if (v) u.voice = v;
  let finished = false;
  const finish = () => {
    if (finished) return;
    finished = true;
    if (btn) btn.classList.remove('on');
    onEnd?.();
  };
  if (btn) btn.classList.add('on');
  u.onend = finish;
  u.onerror = finish;
  s.speak(u);
}

// ---- 法语逐词比对（处理法语省音 j'ai / l'eau / c'est 与轻度重音容错） ----
const normWord = w => w
  .toLowerCase()
  .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  .replace(/[’'`]/g, "'")
  .replace(/^[^a-z0-9]+|[^a-z0-9]+$/g, '');

function tokenizeDisplay(str) {
  // 保留显示形态，同时按空格/法语省音拆分用于精准逐词对齐
  return String(str || '')
    .replace(/[«»"]/g, ' ')
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map(raw => ({ raw, key: normWord(raw) }))
    .filter(t => t.key.length > 0);
}

function splitMatchKeys(tok) {
  // 把 j'ai / l'homme / qu'est-ce 拆成可比对的子键，兼容听写带空格或不带空格
  return tok.key.split(/['-]/).filter(Boolean);
}

export function compareFrench(said, expected) {
  const sToks = tokenizeDisplay(said);
  const tToks = tokenizeDisplay(expected);
  if (!tToks.length) return { score: 0, verdict: 'retry', target: [], said: [], missing: [] };

  // 展平法语子词做 LCS 对齐（处理 j'ai vs j ai、est-ce vs est ce）
  const sFlat = [], tFlat = [];
  sToks.forEach((tok, idx) => splitMatchKeys(tok).forEach(k => sFlat.push({ k, idx })));
  tToks.forEach((tok, idx) => splitMatchKeys(tok).forEach(k => tFlat.push({ k, idx })));

  const m = tFlat.length, n = sFlat.length;
  const dp = Array.from({ length: m + 1 }, () => new Uint16Array(n + 1));
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      dp[i][j] = tFlat[i - 1].k === sFlat[j - 1].k
        ? dp[i - 1][j - 1] + 1
        : Math.max(dp[i - 1][j], dp[i][j - 1]);
    }
  }
  const hitT = new Set(), hitS = new Set();
  let i = m, j = n;
  while (i > 0 && j > 0) {
    if (tFlat[i - 1].k === sFlat[j - 1].k) {
      hitT.add(i - 1);
      hitS.add(j - 1);
      i--; j--;
    } else if (dp[i - 1][j] >= dp[i][j - 1]) i--;
    else j--;
  }

  // 聚合回原展示词：目标词只要所有子键命中（或命中大半）即算说对
  const tCounts = tToks.map(() => ({ ok: 0, tot: 0 }));
  tFlat.forEach((f, fi) => { tCounts[f.idx].tot++; if (hitT.has(fi)) tCounts[f.idx].ok++; });
  const sCounts = sToks.map(() => ({ ok: 0, tot: 0 }));
  sFlat.forEach((f, fi) => { sCounts[f.idx].tot++; if (hitS.has(fi)) sCounts[f.idx].ok++; });

  const target = tToks.map((tok, idx) => ({
    text: tok.raw,
    hit: tCounts[idx].ok >= Math.ceil(tCounts[idx].tot * 0.6),
  }));
  const saidOut = sToks.map((tok, idx) => ({
    text: tok.raw,
    ok: sCounts[idx].ok >= Math.ceil(sCounts[idx].tot * 0.6),
  }));

  const matchedSub = hitT.size;
  const recall = m ? matchedSub / m : 0;
  const precision = n ? matchedSub / n : 0;
  // 召回权重大一些（鼓励开口多说，重点看目标句关键表达有没有说出来）
  const score = Math.round(Math.min(1, recall * 0.72 + precision * 0.28) * 100);
  const verdict = score >= 82 ? 'great' : score >= 52 ? 'close' : 'retry';
  const missing = target.filter(x => !x.hit).map(x => x.text);
  return { score, verdict, target, said: saidOut, missing };
}

// ---- 可选麦克风音量流（供声学磁流体球可视化，冲突时自动让位） ----
export async function openMicMeter(node, onLevel) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const ctx = new AudioContext(), an = ctx.createAnalyser(), buf = new Uint8Array(256);
  an.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(an);
  let live = true;
  const tick = () => {
    if (!live) return;
    an.getByteTimeDomainData(buf);
    let s = 0;
    for (const b of buf) s += (b - 128) ** 2;
    const lvl = Math.min(1, Math.sqrt(s / buf.length) / 36);
    node?.style.setProperty('--lvl', lvl.toFixed(3));
    onLevel?.(lvl);
    requestAnimationFrame(tick);
  };
  tick();
  return {
    stream,
    stop() {
      live = false;
      node?.style.setProperty('--lvl', 0);
      onLevel?.(0);
      stream.getTracks().forEach(t => t.stop());
      ctx.close().catch(() => {});
    },
  };
}

// ---- 高韧性法语语音识别器（解决 Windows 抢麦 / 停顿假死 / interim 丢词 / 双击冲突） ----
export function createFrenchRecognizer({
  lang = 'fr-FR',
  continuous = true,
  useMeter = false,
  meterNode = null,
  isAlive = () => true,
  onUpdate,   // ({ full, confirmed, interim })
  onStatus,   // (msg, kind: 'idle'|'connecting'|'listening'|'speech'|'warn'|'error', errorCode?)
  onEnergy,   // (0..1)
  onStop,     // ({ full, reason })
} = {}) {
  let rec = null, on = false, busyStart = false;
  let baseText = '', instFinal = '', interimText = '';
  let meter = null, soloMic = !useMeter;
  let gen = 0, errStreak = 0, restartT = 0, pulseT = 0;

  const supported = () => !!SR_CTOR();
  // 中日韩不用空格分词，接段落时加空格会把一句话断开
  const gap = /^(zh|ja|ko)/i.test(lang) ? '' : ' ';
  const joinParts = (...xs) => xs.map(x => (x || '').trim()).filter(Boolean).join(gap);

  function pulseOrb(lvl = 0.55) {
    if (meter) return;
    onEnergy?.(lvl);
    clearTimeout(pulseT);
    pulseT = setTimeout(() => { if (on && !meter) onEnergy?.(0.16); }, 250);
  }

  function emitUpdate() {
    const confirmed = joinParts(baseText, instFinal);
    const full = joinParts(confirmed, interimText);
    onUpdate?.({ full, confirmed, interim: interimText.trim() });
  }

  function flushSegment() {
    baseText = joinParts(baseText, instFinal, interimText);
    instFinal = '';
    interimText = '';
  }

  function releaseMeter() {
    if (meter) { try { meter.stop(); } catch {} meter = null; }
  }

  function spawn(myGen) {
    const SR = SR_CTOR();
    if (!on || gen !== myGen || !SR || !isAlive()) return;
    const r = new SR();
    r.lang = lang;
    r.continuous = continuous;
    r.interimResults = true;
    r.maxAlternatives = 1;
    rec = r;

    r.onstart = () => {
      // errStreak 只在 onresult 清零：断网时 onstart 照样会触发，在这清零会无限重连、永远不报错
      if (gen !== myGen || !on) return;
      onStatus?.(continuous ? '在听……直接说法语就行，停顿不会断；说完点话筒暂停。' : '在听……直接读出这句法语，说完再点一下停止。', 'listening');
      pulseOrb(0.24);
    };
    r.onspeechstart = () => {
      if (gen !== myGen || !on) return;
      onStatus?.('识别中……', 'speech');
      pulseOrb(0.65);
    };
    r.onresult = e => {
      if (gen !== myGen) return;
      errStreak = 0;
      let fin = '', intr = '';
      for (let k = 0; k < e.results.length; k++) {
        const seg = e.results[k];
        const tr = (seg[0]?.transcript || '').trim();
        if (!tr) continue;
        if (seg.isFinal) fin = joinParts(fin, tr);
        else intr = joinParts(intr, tr);
      }
      instFinal = fin;
      interimText = intr;
      pulseOrb(intr ? 0.72 : 0.48);
      emitUpdate();
    };
    r.onerror = e => {
      if (gen !== myGen) return;
      const code = e?.error || '';
      if (code === 'no-speech') {
        if (on) onStatus?.('在听……停顿没关系，想好随时接着说。', 'listening');
        return;
      }
      if (code === 'not-allowed' || code === 'service-not-allowed') {
        onStatus?.('浏览器不让用麦克风：请在地址栏左边允许麦克风后重试。', 'error', code);
        stop('permission');
        return;
      }
      if (code === 'audio-capture' || code === 'aborted') {
        errStreak++;
        if (meter) { soloMic = true; releaseMeter(); }
        if (errStreak <= 3 && on) {
          onStatus?.('麦克风抖动，正在自动重连…', 'warn');
        } else {
          onStatus?.('麦克风被系统占用或中断，刚说的话已保留；可再点话筒重试。', 'error', code);
          stop('error');
        }
        return;
      }
      if (code === 'network') {
        errStreak++;
        if (errStreak <= 1 && on) {
          onStatus?.('语音识别网络抖动，正在重试…', 'warn');
        } else {
          onStatus?.('浏览器语音识别网络连不上，已保留文字；可检查网络后重试。', 'error', code);
          stop('error');
        }
        return;
      }
      errStreak++;
      if (errStreak > 2) {
        onStatus?.(`语音识别中断（${code || '未知'}），已保留文字；可再点话筒重试。`, 'error', code);
        stop('error');
      }
    };
    r.onend = () => {
      if (rec === r) rec = null;
      if (gen !== myGen) return;
      flushSegment();
      emitUpdate();
      if (!on) return;
      const delay = errStreak ? Math.min(1200, 260 * errStreak) : 160;
      clearTimeout(restartT);
      restartT = setTimeout(() => {
        if (on && gen === myGen && isAlive()) spawn(myGen);
      }, delay);
    };

    try {
      r.start();
    } catch {
      if (rec === r) rec = null;
      errStreak++;
      if (errStreak <= 3 && on) {
        clearTimeout(restartT);
        restartT = setTimeout(() => {
          if (on && gen === myGen && isAlive()) spawn(myGen);
        }, 240 * errStreak);
      } else {
        onStatus?.('语音识别启动失败，可再点一次话筒。', 'error');
        stop('error');
      }
    }
  }

  function start(seedText = '') {
    if (on || busyStart || !SR_CTOR()) return false;
    busyStart = true;
    // 朗读时先停掉语音合成，免得麦克风录到电脑自己的声音
    window.speechSynthesis?.cancel();
    baseText = String(seedText || '').trim();
    instFinal = '';
    interimText = '';
    errStreak = 0;
    const myGen = ++gen;
    on = true;
    onStatus?.('正在连麦克风…', 'connecting');
    emitUpdate();

    spawn(myGen);
    busyStart = false;

    if (useMeter && !soloMic && navigator.mediaDevices?.getUserMedia) {
      openMicMeter(meterNode, lvl => onEnergy?.(lvl)).then(m => {
        if (!on || gen !== myGen || soloMic || !isAlive()) { m.stop(); return; }
        meter = m;
      }).catch(() => {});
    }
    return true;
  }

  function stop(reason = 'user') {
    const wasOn = on;
    on = false;
    busyStart = false;
    gen++;
    clearTimeout(restartT);
    clearTimeout(pulseT);
    flushSegment();
    const oldRec = rec;
    rec = null;
    if (oldRec) {
      try { oldRec.onend = null; oldRec.onerror = null; oldRec.stop(); } catch {}
    }
    releaseMeter();
    onEnergy?.(0);
    emitUpdate();
    const full = baseText.trim();
    if (wasOn) onStop?.({ full, reason });
    return full;
  }

  function reset(seed = '') {
    baseText = String(seed || '').trim();
    instFinal = '';
    interimText = '';
    emitUpdate();
  }

  return {
    supported,
    isActive: () => on,
    getText: () => joinParts(baseText, instFinal, interimText),
    start,
    stop,
    reset,
    destroy() {
      on = false; gen++;
      clearTimeout(restartT); clearTimeout(pulseT);
      if (rec) { try { rec.onend = null; rec.onerror = null; rec.abort(); } catch {} rec = null; }
      releaseMeter();
    },
  };
}
