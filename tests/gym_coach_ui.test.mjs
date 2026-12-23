// 健身页教练的界面：一行话、抽屉、改动、撤销、填 key、键盘。后端是 gym_coach_fake.mjs（全是编的数据），不连真服务也不调 Claude。
import test from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { buildSettleExpr, launchHeadlessBrowser } from '../tools/browser_helper.mjs';
import { plus, scene as makeScene, start } from './gym_coach_fake.mjs';

let s, br, n = 0;
const ev = async e => {
  const r = await br.cdp.send('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const until = async (e, what = e) => {
  const ok = await ev(`(async()=>{for(const t=Date.now();Date.now()-t<15000;){if(${e})return true;await new Promise(r=>setTimeout(r,40))}return false})()`);
  assert.ok(ok, `等不到：${what}\n页面上是：${await ev(`(document.querySelector('.gy-coach')||document.querySelector('.gy-wo')||document.body).innerText.slice(0,400)`)}`);
};
const SEEN = `(e=>!!e&&e.checkVisibility({visibilityProperty:true}))`; // 弹层关了内容还在，只是 visibility:hidden
const has = (text, sel = 'body') => until(`[...document.querySelectorAll(${JSON.stringify(sel)})].some(e=>${SEEN}(e)&&e.innerText.replace(/\\s+/g,'').includes(${JSON.stringify(text.replace(/\s+/g, ''))}))`, `「${text}」在 ${sel}`);
const text = sel => ev(`[...document.querySelectorAll(${JSON.stringify(sel)})].filter(${SEEN}).map(e=>e.innerText).join('|')`);
// 按看得见的字或读屏名点
const tap = async (name, root = 'body') => {
  const f = `[...document.querySelector(${JSON.stringify(root)}).querySelectorAll('button,a,summary')].filter(${SEEN}).find(b=>[b.innerText.trim(),b.getAttribute('aria-label')].includes(${JSON.stringify(name)}))`;
  await until(f, `按钮「${name}」`);
  await ev(`${f}.click()`);
};
const KEYS = { Enter: [13, '\r'], Tab: [9], Escape: [27] };
const press = async (key, modifiers = 0) => {
  const [code, text] = KEYS[key], k = { key, code: key, windowsVirtualKeyCode: code, modifiers };
  await br.cdp.send('Input.dispatchKeyEvent', { type: 'keyDown', ...k, ...(text ? { text } : {}) });
  await br.cdp.send('Input.dispatchKeyEvent', { type: 'keyUp', ...k });
};
const type = t => br.cdp.send('Input.insertText', { text: t });
const openRow = () => ev(`[...document.querySelectorAll('button.gy-cr,.gy-cq,.gy-cbtn')].find(${SEEN}).click()`);
const SHUT = `!document.querySelector('#scrim').open`;
const draft = () => ev(`document.querySelector('.gyc-in').value`);
const sent = p => s.posts.filter(x => x[0] === p).map(x => x[1]);
const COACH = '/api/gym/coach';

async function page(scene, { at = 'gym', lang = 'zh', w = 1440, h = 900 } = {}) {
  s.use(scene);
  await br.cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 500 });
  await br.cdp.send('Emulation.setTouchEmulationEnabled', { enabled: w < 500 });
  await br.cdp.send('Page.navigate', { url: `${s.base}/ui.js` });
  await until(`location.pathname==='/ui.js'&&document.readyState==='complete'`);
  await ev(`localStorage.clear();localStorage.setItem('wb-lang','${lang}')`);
  await br.cdp.send('Page.navigate', { url: `${s.base}/?${++n}#/${at}` }); // 换个查询串：内存里的草稿不带到下一条
  await until(at === 'gym' ? `document.querySelector('.gy-wo .gy-lb')` : `document.querySelector('.gy-off-train,.exb,.photo')`);
  await ev(buildSettleExpr(1000, 60));
}

test.before(async () => { s = await start(); br = await launchHeadlessBrowser('gym-coach-ui-'); }, { timeout: 60_000 });
// 只结束这次测试自己起的浏览器（和 gym_narrow 一样，按临时目录名认）；收完尾还有东西吊着就报红退出
const killOwn = () => {
  for (const h of process._getActiveHandles()) {
    if (!h.pid || !h.spawnargs?.some(a => a.includes('gym-coach-ui-'))) continue;
    if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(h.pid), '/T', '/F'], { stdio: 'ignore', timeout: 5000 });
    else h.kill('SIGKILL');
  }
};
test.after(async () => {
  s?.close();
  killOwn();
  if (br) br.cdp.send = async () => {};
  try { await br?.close(); } finally { setTimeout(() => process.exit(1), 10_000).unref(); }
}, { timeout: 30_000 });
const it = (name, fn) => test(name, { timeout: 60_000 }, fn);

it('那一行在每种状态下写什么', async () => {
  for (const [scene, want, pill] of [['A', '今天怎么样？累、疼、赶时间，直接说'], ['sleep', '今天每项少一组。还累就说'], ['D', '今天轻一点：少 2 个动作、少 7 组', '看改动'], ['ask', '教练在等你回一句'],
    ['F:no_key', '教练还没接上，照原计划练', '接上'], ['F:bad_key', 'key 用不了了，照原计划练', '换 key'], ['F:no_credit', '教练的额度用完了，照原计划练', '换 key'],
    ['F:cap', '这个月聊到上限了，下月 1 号恢复'], ['F:offline', '没连上，照原计划练', '再试一次']]) {
    await page(scene);
    await has(want, '.gy-cr');
    assert.equal(await text('.gy-cp'), pill || '', scene);
    assert.ok(await ev(`${SEEN}(document.querySelector('.gy-wo .gy-go'))`), `${scene}：「开练」一直能点`);
  }
});

it('快捷词只填进输入框；键盘：Shift+回车换行，回车发送，回话读得到「改好了」', async () => {
  await page('A');
  await openRow();
  await tap('很累', '.gy-coach');
  assert.equal(await draft(), '很累');
  assert.deepEqual(sent(COACH), [], '点快捷词不许替他发');
  await press('Enter', 8);
  await type('不想碰绳索');
  assert.equal(await draft(), '很累\n不想碰绳索');
  let answer;
  s.reply = () => new Promise(ok => { answer = ok; });
  await press('Enter');
  await has('很累', '.gyc-me'); // 他的话立刻出来
  await has('在看你最近几次训练', '.gyc-wait');
  assert.equal(await draft(), '');
  await until(`!document.querySelector('.gyc-go:not(:disabled)')`, '等的时候发送键停用');
  // 关抽屉不取消；回来还在等
  await press('Escape');
  await has('教练在想今天怎么改', '.gy-cr');
  const D = makeScene('D');
  D.talk.messages[0].text = '很累\n不想碰绳索';
  Object.assign(s, D);
  answer({ status: 'changed', text: '', card: D.talk.messages[1].card });
  await has('看改动', '.gy-cr');
  assert.deepEqual(sent(COACH), [{ text: '很累\n不想碰绳索' }]);
  await openRow();
  await has('今天改成这样', '.gyc-card');
  assert.equal(await ev(`document.querySelector('.gyc-msgs').ariaLive`), 'polite');
  assert.match(await ev(`document.querySelector('.gyc-msgs .gyc-co').textContent`), /改好了/);
});

it('改动块写全：总数、变了的、没变的、后面几天、记住了；动作格写原来多少', async () => {
  await page('D');
  assert.match(await text('.gy-xt.co small'), /3 组 · 原来 4 组/);
  assert.match(await text('.gy-xt.co small'), /换掉了 绳索下压/);
  assert.match(await text('.gy-body .gy-wk .co'), /./);
  assert.match(await ev(`document.querySelector('.gy-body .gy-wk').textContent`), /教练改过/);
  await openRow();
  for (const t of ['7 → 5 个动作 · 22 → 15 组 · 约 67 → 45 分钟', '4 → 3 组', '不练了', '个没变', '不排面拉', '记住了：']) await has(t, '.gyc-msgs');
});

it('回到原计划：不用确认，提示条里能撤销', async () => {
  await page('D');
  await openRow();
  await tap('回到原计划', '.gy-coach');
  await has('今天和后面几天都回到原计划了', '.toast');
  await has('13:20 回到原计划', '.gyc-sys');
  await until(`!document.querySelector('.gyc-msgs>.gyc-co>.gyc-card')`, '旧块收成一行');
  await tap('撤销');
  await has('今天改成这样', '.gyc-card');
  assert.deepEqual(sent(COACH + '/reset'), [{}, { undo: 1 }]);
  await press('Escape');
  await until(SHUT, '抽屉关上');
  await until(`document.activeElement===document.querySelector('.gy-cr')`, '后面的页面重画过，关了抽屉焦点还回到那一行');
});

it('练完问一句：好 → 记下了；存不上写明白；累 → 开抽屉；点问题 → 直接说，带上是哪天', async () => {
  await page('B');
  await tap('状态好');
  await has('记下了', '.toast');
  assert.deepEqual(sent('/api/gym/feedback'), [{ day: plus(-1), state: 'good' }]);
  assert.deepEqual(sent(COACH), [], '点一下就存，不等 AI');
  await until(`!document.querySelector('.gy-fb')`);
  await page('B');
  s.fail = '/api/gym/feedback';
  await tap('一般');
  await has('没记上，再点一次', '.gy-fb');
  s.fail = null;
  await tap('累');
  await until(`document.querySelector('.gy-coach')`, '说累就开抽屉');
  await page('B');
  await openRow();
  await has('练得怎么样？', '.gyc-q');
  await type('最后两组没力气');
  await press('Enter');
  await until(`document.querySelector('.gyc-card')`);
  assert.deepEqual(sent(COACH), [{ text: '最后两组没力气', about: plus(-1) }]);
});

it('没连上：话留在输入框，再试一次发的是同一句；关掉再开也还在', async () => {
  await page('A');
  await openRow();
  await type('今天很累');
  s.reply = () => ({ status: 'offline', text: '', card: null });
  await press('Enter');
  await has('你刚才那句还在', '.gyc-down');
  assert.equal(await draft(), '今天很累');
  await press('Escape');
  await until(SHUT, '抽屉关上');
  await has('没连上，照原计划练', '.gy-cr');
  await openRow(); // 那一行写着「再试一次」，点开就重发；还是没连上，话还在
  await has('你刚才那句还在', '.gyc-down');
  assert.equal(await draft(), '今天很累');
  s.reply = null;
  await tap('再试一次', '.gy-coach');
  await has('今天改成这样', '.gyc-card');
  assert.deepEqual(sent(COACH).map(x => x.text), Array(3).fill('今天很累'));
  assert.equal(await draft(), '');
});

it('急性伤：只有「好了，恢复」能恢复；开练不当主按钮', async () => {
  await page('acute');
  await has('今天先别练', '.gy-rest');
  await has('去看医生', '.gy-rest');
  assert.ok(!(await text('.gy-wo')).includes('回到原计划'));
  await tap('好了，恢复', '.gy-wo');
  await until(`document.querySelector('.gy-xl')`, '恢复后动作列表回来');
  assert.deepEqual(sent(COACH + '/heal'), [{ region: 'acute' }]);
});

it('手机：就医提示不省略，停着的部位在卡上点得到恢复', async () => {
  for (const h of [844, 667]) {
    await page('acute', { w: 390, h });
    assert.ok(await ev(`(p=>p.scrollHeight<=p.clientHeight+1)(document.querySelector('.gy-rest>p'))`), `${h}：就医提示被切`);
    await page('G', { w: 390, h });
    await tap('已好了，恢复', '.gy-wo');
    await until(`!document.querySelector('.gy-wo .gy-stop')`);
    assert.deepEqual(sent(COACH + '/heal'), [{ region: 'shoulder' }]);
  }
  await page('D', { w: 375, h: 667 });
  assert.equal(await ev(`[...document.querySelectorAll('.gy-cbtn')].find(${SEEN})?.ariaLabel`), '教练改过今天的计划，点开看');
});

it('矮手机：教练等你回话时，圆钮有小圆点，读屏听得出来', async () => {
  const seen = () => ev(`(b=>b&&[b.ariaLabel,getComputedStyle(b,'::after').content!=='none'])([...document.querySelectorAll('.gy-cbtn')].find(${SEEN}))`);
  await page('ask', { w: 375, h: 667 });
  assert.deepEqual(await seen(), ['教练在等你回一句', true]);
  await page('A', { w: 375, h: 667 });
  assert.deepEqual(await seen(), ['跟教练说一句', false]);
});

it('矮手机：回话发出后关抽屉，圆钮马上改写「教练在想」、收掉圆点', async () => {
  await page('ask', { w: 375, h: 667 });
  let answer;
  s.reply = () => new Promise(ok => { answer = ok; });
  await openRow();
  await ev(`document.querySelector('.gyc-in').focus()`);
  await type('练的时候疼');
  await tap('发送', '.gy-coach');
  await press('Escape');
  await until(SHUT, '抽屉关上');
  assert.deepEqual(await ev(`(b=>[b.ariaLabel,b.classList.contains('on')])([...document.querySelectorAll('.gy-cbtn')].find(${SEEN}))`), ['教练在想今天怎么改…', false]);
  answer({ status: 'none', text: '', card: makeScene('none').talk.messages[1].card });
});

it('圆钮和那一行说同一件事：歇着或断线时教练又在等回话', async () => {
  const both = () => ev(`[document.querySelector('.gy-wo>.gy-cr .t').textContent,document.querySelector('.gy-cbtn').ariaLabel,document.querySelector('.gy-cbtn').classList.contains('on')]`);
  const ask = makeScene('ask').talk.messages[1], ASK = ['教练在等你回一句', '教练在等你回一句', true];
  const real = s.use;
  try {
    for (const [name, more] of [['rest', {}], ['acute', {}], ['D', { state: 'offline' }]]) {
      s.use = x => { real.call(s, x); s.talk.messages.push({ ...ask, id: 9 }); Object.assign(s.talk, more); };
      await page(name, { w: 375, h: 667 });
      assert.deepEqual(await both(), ASK, name);
    }
  } finally { s.use = real; }
  await page('D', { w: 375, h: 667 });
  assert.equal((await both())[1], '教练改过今天的计划，点开看');
});

it('矮手机带译文、人形收掉：每周几组和「恢复练这块」都点得到', async () => {
  const real = s.use;
  s.use = x => { real.call(s, x); s.next.stopped_muscles = ['chest']; };
  try {
    for (const name of ['rest', 'cardio']) for (const lang of ['zh', 'en']) {
      await page(name, { lang: 'fr', w: 375, h: 667 });
      await ev(`document.querySelector('.tr-menu button[lang="${lang}"]').click()`);
      await br.cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 1 }); // 无头浏览器偶尔不出帧，逼它画一帧，ResizeObserver 才跑
      await ev(buildSettleExpr(1000, 60));
      // 可点区域够大、中心点没被盖住
      const hit = sel => ev(`(e=>{if(!e||!e.getClientRects().length)return '没有';const r=e.getBoundingClientRect();return r.width>=40&&r.height>=40&&e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))||Math.round(r.width)+'×'+Math.round(r.height)})(document.querySelector('${sel}'))`);
      assert.equal(await hit('.gy-vbtn'), true, `${name} ${lang} 每周几组`);
      await ev(`document.querySelector('.gy-vbtn').click()`);
      await ev(buildSettleExpr(800, 60));
      await ev(`document.querySelector('#modal .gy-stop .gy-lbtn').scrollIntoView({block:'center'})`);
      assert.equal(await hit('#modal .gy-stop .gy-lbtn'), true, `${name} ${lang} 恢复练这块`);
    }
  } finally { s.use = real; }
});

it('圆钮和那一行说同一件事：只改了后面几天、教练断线', async () => {
  const both = () => ev(`[document.querySelector('.gy-wo>.gy-cr .t').textContent,document.querySelector('.gy-cbtn').ariaLabel,document.querySelector('.gy-cbtn').classList.contains('on')]`);
  await page('later', { w: 375, h: 667 });
  assert.deepEqual(await both(), ['后面几天改过了', '后面几天改过了', true]);
  await page('F:offline', { w: 375, h: 667 });
  assert.deepEqual(await both(), ['没连上，照原计划练', '没连上，照原计划练', true]);
  const real = s.use, note = '之前改的那版现在不合适了，先按原计划。';
  try {
    s.use = x => { real.call(s, x); s.next.coach = { mode: 'train', note, changes: [] }; };
    await page('A', { w: 375, h: 667 });
    assert.deepEqual(await both(), [note, note, true]);
  } finally { s.use = real; }
});

it('密钥失效或到上限：回不了话，就不写「教练在等你回一句」', async () => {
  const ask = makeScene('ask').talk.messages[1], real = s.use;
  try {
    for (const scene of ['D', 'rest']) for (const state of ['bad_key', 'no_credit', 'cap']) {
      s.use = x => { real.call(s, x); s.talk.messages.push({ ...ask, id: 9 }); s.talk.state = state; };
      await page(scene, { w: 375, h: 667 });
      const said = await ev(`[document.querySelector('.gy-wo>.gy-cr .t').textContent,document.querySelector('.gy-cbtn').ariaLabel]`);
      assert.ok(said.every(t => !t.includes('等你回')), `${scene} ${state}：${said}`);
    }
  } finally { s.use = real; }
});

// 画一帧让 ResizeObserver 跑完；切译文走和用户一样的菜单
const painted = async () => { await br.cdp.send('Page.captureScreenshot', { format: 'jpeg', quality: 1 }); await ev(buildSettleExpr(800, 60)); };
const switchTr = async lang => { await ev(`document.querySelector('.tr-menu button[lang="${lang}"]').click()`); await painted(); };
const ENTRY = `(e=>e.getClientRects().length>0&&e.getBoundingClientRect().height>=40)(document.querySelector('.gy-vbtn'))`, FIG_GONE = `!document.querySelector('.gy-figs>svg').getClientRects().length`;
// 三张小卡：内容超出卡底多少 px、画着的柱子最矮多高、标题的字伸进右内边距多少 px
const smallCards = () => ev(`(()=>{const seen=e=>e.getClientRects().length,cards=[...document.querySelectorAll('.gy-two>.gy-card')];
  const spill=Math.max(0,...cards.flatMap(c=>[...c.querySelectorAll('*')].filter(seen).map(e=>e.getBoundingClientRect().bottom-c.getBoundingClientRect().bottom)));
  const pods=cards.map(c=>c.querySelector('.gy-pods')).filter(p=>p&&seen(p)).map(p=>Math.round(p.getBoundingClientRect().height));
  const edge=Math.max(0,...cards.map(c=>{const h=c.querySelector('h2'),g=document.createRange();g.selectNodeContents(h);return Math.max(...[...g.getClientRects()].map(x=>x.right))-(c.getBoundingClientRect().right-parseFloat(getComputedStyle(c).paddingRight))}));
  return {n:cards.length,spill:Math.round(spill),low:pods.filter(h=>h<16),edge:Math.round(edge)}})()`);

// 按屏幕尺寸拆开：一条里开太多页面，电脑忙时会撞上 60 秒时限
for (const [what, scenes] of [['急性伤', ['acute', 'acute:unclear']], ['休息、有氧和训练日', ['rest', 'cardio', 'A', 'B']]]) for (const [w, h] of [[375, 667], [360, 740]]) {
  it(`矮手机小卡（${what}，${w}×${h}）：内容不掉出卡底，柱子不留短线`, async () => {
    const bad = [];
    for (const scene of scenes) for (const lang of ['fr', 'zh', 'en']) {
      await page(scene, { lang: 'fr', w, h });
      if (lang !== 'fr') await switchTr(lang); else await painted();
      const r = await smallCards();
      if (r.n !== 3 || r.spill > 0 || r.low.length || r.edge > 0) bad.push(`${w}×${h} ${lang} ${scene} ${JSON.stringify(r)}`);
      if (scene === 'rest' || scene === 'cardio') {
        if (lang !== 'fr' && !await ev(ENTRY)) bad.push(`${w}×${h} ${lang} ${scene} 入口按钮没了`);
      }
      if (!scene.startsWith('acute') && await ev(FIG_GONE) && !await ev(ENTRY)) bad.push(`${w}×${h} ${lang} ${scene} 人体图收了却没有入口`);
    }
    assert.deepEqual(bad, []);
  });
}

for (const [body, what] of [['nogoal', '没设目标'], ['gone', '体重读不到']]) for (const [w, h] of [[375, 667], [360, 740]]) {
  it(`矮手机${what}（${w}×${h}）：小卡不掉字；人形收掉时有入口（急性伤在「今天」抽屉里）`, async () => {
    const real = s.use, bad = [];
    try {
      s.use = x => { real.call(s, x); s.body = body; };
      for (const scene of ['A', 'rest', 'acute']) for (const lang of ['fr', 'zh', 'en']) {
        await page(scene, { lang: 'fr', w, h });
        if (lang !== 'fr') await switchTr(lang); else await painted();
        const r = await smallCards(), why = `${body} ${w}×${h} ${lang} ${scene}`;
        // 放不下的一个角落：没设目标 + 急性伤 + 英文译文 + 375×667，就医提示占掉一大半。改前掉 31px，不许更糟
        const most = body === 'nogoal' && scene === 'acute' && lang === 'en' && h === 667 ? 31 : 0;
        if (r.n !== (body === 'gone' ? 1 : 3) || r.spill > most || r.low.length) bad.push(`${why} ${JSON.stringify(r)}`);
        if (scene !== 'acute' && await ev(FIG_GONE) && !await ev(ENTRY)) bad.push(`${why} 人体图收了却没有入口`);
      }
    } finally { s.use = real; }
    assert.deepEqual(bad, []);
  });
}

// 现编的数据里小卡都放得下；把体重那张的字人为撑大，走到「掉字 → 收掉人形」那一支。改宽高会让页面重新量
const swell = async (w, h) => {
  await ev(`document.head.append(Object.assign(document.createElement('style'),{textContent:'.gy-wtl>.note{font-size:26px!important}'}))`);
  await br.cdp.send('Emulation.setDeviceMetricsOverride', { width: w, height: h - 1, deviceScaleFactor: 1, mobile: true });
  await painted();
};
it('矮手机小卡掉字收掉人形：卡头不掉到按钮下面，放回按钮后柱子不留短线', async () => {
  const real = s.use, bad = [];
  try {
    s.use = x => { real.call(s, x); s.body = 'new'; };
    for (const [w, h] of [[390, 750], [375, 667], [360, 740]]) {
      await page('A', { w, h });
      assert.ok(await ev(`!document.querySelector('.gy').classList.contains('gy-nofig')`), `${w}×${h}：撑高前人形就收了，这条会空转`);
      await swell(w, h);
      const r = await ev(`(()=>{const g=document.querySelector('.gy'),c=document.querySelector('.gy-body>.gy-ch');
        const under=getComputedStyle(c).position!=='absolute'&&[...document.querySelectorAll('.gy-body>.gy-vbtn,.gy-nog>.gy-dark')].some(b=>b.getClientRects().length&&c.getBoundingClientRect().top>=b.getBoundingClientRect().bottom-1);
        return {nofig:g.classList.contains('gy-nofig'),under,low:[...g.querySelectorAll('.gy-two .gy-pods')].filter(p=>p.getClientRects().length).map(p=>Math.round(p.getBoundingClientRect().height)).filter(x=>x<16)}})()`);
      if (!r.nofig || r.under || r.low.length) bad.push(`${w}×${h} ${JSON.stringify(r)}`);
    }
    // 按钮放回来以后高度又少了：这几个尺寸不重新量，柱子只剩 15px 以下
    for (const [w, h] of [[360, 780], [360, 700], [360, 680]]) {
      await page('rest', { lang: 'fr', w, h });
      await switchTr('en');
      await swell(w, h);
      const low = await ev(`[...document.querySelectorAll('.gy-two .gy-pods')].filter(p=>p.getClientRects().length).map(p=>Math.round(p.getBoundingClientRect().height)).filter(x=>x<16)`);
      if (low.length) bad.push(`${w}×${h} en rest 柱高 ${low}`);
    }
  } finally { s.use = real; }
  assert.deepEqual(bad, []);
});

it('没设目标的小卡「设目标」：矮手机收矮但点按区够 40px，高屏至少 42px', async () => {
  const real = s.use;
  try {
    s.use = x => { real.call(s, x); s.body = 'nogoal'; };
    await page('A', { w: 390, h: 844 });
    assert.ok(await ev(`Math.round(document.querySelector('.gy-wtl>.gy-tool').getBoundingClientRect().height)`) >= 42);
    await page('A', { w: 375, h: 667 });
    // 中心上下各 19px 都点得到它
    assert.deepEqual(await ev(`(b=>{const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;return [-19.5,19.5].map(d=>document.elementFromPoint(x,y+d)===b)})(document.querySelector('.gy-wtl>.gy-tool'))`), [true, true]);
  } finally { s.use = real; }
});

it('高屏手机没设目标：「设目标」的字在按钮框里，小卡不掉字，人体图还在', async () => {
  const real = s.use, bad = [];
  try {
    s.use = x => { real.call(s, x); s.body = 'nogoal'; };
    for (const [w, h] of [[390, 844], [360, 780]]) for (const lang of ['fr', 'zh', 'en']) {
      await page('A', { lang: 'fr', w, h });
      if (lang !== 'fr') await switchTr(lang); else await painted();
      const r = await ev(`(b=>{const k=b.getBoundingClientRect(),g=document.createRange();g.selectNodeContents(b);
        return {h:Math.round(k.height),lines:[...b.querySelectorAll('*')].filter(e=>!e.children.length&&e.getClientRects().length).reduce((n,e)=>{const q=document.createRange();q.selectNodeContents(e);return n+q.getClientRects().length},0),out:[...g.getClientRects()].some(x=>x.width&&(x.top<k.top-.5||x.bottom>k.bottom+.5||x.left<k.left-.5||x.right>k.right+.5)),
          fig:!document.querySelector('.gy').classList.contains('gy-nofig')&&!!document.querySelector('.gy-figs>svg').getClientRects().length}})(document.querySelector('.gy-wtl>.gy-tool'))`);
      const c = await smallCards();
      if (r.h < 42 || r.lines > 2 || r.out || !r.fig || c.spill > 0) bad.push(`${w}×${h} ${lang} ${JSON.stringify({ ...r, spill: c.spill })}`);
    }
  } finally { s.use = real; }
  assert.deepEqual(bad, []);
});

it('睡得少、今天聊过但计划没变：圆钮有圆点，抽屉里看得到原因', async () => {
  const real = s.use;
  try {
    s.use = x => { real.call(s, x); s.talk.messages = makeScene('none').talk.messages; };
    await page('sleep', { w: 375, h: 667 });
    assert.equal(await ev(`[...document.querySelectorAll('.gy-cbtn')].find(${SEEN}).classList.contains('on')`), true);
    await openRow();
    await has('昨晚只睡了', '.gy-coach .gy-tired');
  } finally { s.use = real; }
});

it('急性伤带译文、卡上按钮放不下：「今天」抽屉里点得到每周几组', async () => {
  await page('acute', { lang: 'fr', w: 375, h: 667 });
  await switchTr('en');
  assert.equal(await ev(ENTRY), false, '卡上本来就没有按钮，才需要抽屉里这个');
  await ev(`document.querySelector('.gy-g').click()`);
  await until(`${SEEN}(document.querySelector('#modal .gy-vial-hero'))`);
  await ev(`[...document.querySelectorAll('#modal button.btn')].find(b=>b.textContent.includes('每块肌肉每周几组')).click()`);
  await until(`${SEEN}(document.querySelector('#modal .gy-vol'))`);
});

it('睡得少、今天自动减一组：矮手机圆钮有小圆点，读屏听得出来', async () => {
  await page('sleep', { w: 375, h: 667 });
  assert.deepEqual(await ev(`(b=>[b.ariaLabel.includes('今天每项少一组'),b.classList.contains('on')])([...document.querySelectorAll('.gy-cbtn')].find(${SEEN}))`), [true, true]);
});

it('390×844 休息和有氧日：教练那行不省略，休息说明整段露着', async () => {
  const real = s.use, bad = [];
  try {
    s.use = x => { real.call(s, x); s.next.coach.why = '你昨晚没睡好，白天又一直很赶，今天歇一天；明天精神回来了接着练背，重量先不加，累了随时停。'; };
    for (const scene of ['rest', 'cardio']) for (const lang of ['fr', 'zh', 'en']) {
      await page(scene, { lang: 'fr', w: 390, h: 844 });
      if (lang !== 'fr') await switchTr(lang); else await painted();
      const cut = await ev(`['.gy-cr .t','.gy-rest>p'].filter(q=>[document.querySelector('.gy-wo '+q),...document.querySelectorAll('.gy-wo '+q+' *')].some(e=>getComputedStyle(e).overflow!=='visible'&&(e.scrollWidth>e.clientWidth+1||e.scrollHeight>e.clientHeight+1)))`);
      if (cut.length) bad.push(`${lang} ${scene} ${cut}`);
      const out = await ev(`['.gy-cr','.gy-rest'].filter(q=>{const box=document.querySelector('.gy-wo>'+q),b=box.getBoundingClientRect(),g=document.createRange();g.selectNodeContents(box);
        return box.scrollHeight>box.clientHeight+1||box.scrollWidth>box.clientWidth+1||[...g.getClientRects()].some(r=>r.width&&(r.bottom>b.bottom+1||r.right>b.right+1))||b.bottom>document.querySelector('.gy-wo').getBoundingClientRect().bottom+1})`);
      if (out.length) bad.push(`${lang} ${scene} 外层裁字 ${out}`);
    }
  } finally { s.use = real; }
  assert.deepEqual(bad, []);
});

it('矮手机切译文：英文切中文人体图回来，中文切英文又收掉', async () => {
  const fig = () => ev(`Math.round(document.querySelector('.gy-figs>svg').getBoundingClientRect().height)`);
  await page('B', { lang: 'fr', w: 375, h: 667 });
  await switchTr('en');
  assert.equal(await fig(), 0, '英文');
  await switchTr('zh');
  assert.ok(await fig() >= 64, '英文切中文');
  await switchTr('en');
  assert.equal(await fig(), 0, '中文切英文');
});

it('记忆：能忘掉、能撤销；返回后焦点回到入口', async () => {
  await page('A');
  await openRow();
  await ev(`document.querySelector('.gyc-more').click()`);
  const count = await ev(`document.querySelectorAll('.gyc-mem>li').length`);
  await ev(`document.querySelector('.gyc-x').click()`);
  await has('忘掉了：', '.toast');
  await until(`document.querySelectorAll('.gyc-mem>li').length===${count - 1}`);
  await tap('撤销');
  await until(`document.querySelectorAll('.gyc-mem>li').length===${count}`);
  await tap('返回', '.gy-coach');
  assert.ok(await ev(`document.activeElement===document.querySelector('.gyc-more')`));
});

it('花费：默认不限，只写这个月约多少；配了上限才写上限、画进度条', async () => {
  const mo = +plus(0).slice(5, 7), clean = t => t.replace(/\s+/g, ' ').trim();
  // 法语页里三种话都在（中文、英文是下面那行小字，按设置显示哪种），中文页只有中文
  const langs = (sel, lang) => ev(`(b=>${lang === 'zh' ? `[b.textContent]` : `['zh','fr','en'].map(l=>b.querySelector('.i18n>.'+l).textContent)`})(document.querySelector('${sel}'))`).then(x => x.map(clean));
  const FREE = [`${mo} 月约 $3.20`, 'Ce mois-ci : ≈ 3,20 $', 'This month: ≈ $3.20'];
  const CAPPED = [`${mo} 月约 $25.10，上限 $30`, 'Ce mois-ci : ≈ 25,10 $, plafond 30 $', 'This month: ≈ $25.10, limit $30'];
  const NEAR = ['这个月用了 $25 / $30', '25 $ / 30 $ ce mois-ci', '$25 / $30 this month'];
  for (const lang of ['zh', 'fr']) for (const scene of ['A', 'money']) {
    const cap = scene === 'money', pick = a => (lang === 'zh' ? a.slice(0, 1) : a.map(t => t.replace(/(\d)\.(\d)/, '$1,$2'))); // 法语页里小数点全用逗号
    await page(scene, { lang });
    await openRow();
    await until(`${SEEN}(document.querySelector('.gyc-more'))`);
    const row = await ev(`document.querySelector('.gyc-more').textContent`);
    if (cap) assert.deepEqual(await langs('.gyc-more>span', lang), pick(NEAR));
    await ev(`document.querySelector('.gyc-more').click()`);
    await until(`${SEEN}(document.querySelector('.gyc-spend'))`);
    assert.deepEqual(await langs('.gyc-spend>span', lang), pick(cap ? CAPPED : FREE));
    assert.equal(await ev(`document.querySelectorAll('.gyc-bar').length`), +cap);
    if (!cap) assert.doesNotMatch(row + await ev(`document.querySelector('.gyc-about').textContent`), /上限|plafond|limit|null|NaN/i);
  }
});

it('填 key：失败写原因并选中；关抽屉就清空；存好后页面、地址栏、本机存储里都没有它', async () => {
  await page('F:no_key');
  await openRow();
  assert.equal(await ev(`document.querySelector('#gyc-key').type`), 'password');
  for (const [k, why] of [['fake-short', '这个 key 不对'], ['fake-empty', 'key 是对的，但没有额度了'], ['fake-offline', '没连上，没法试']]) {
    await ev(`(i=>{i.value='';i.focus()})(document.querySelector('#gyc-key'))`);
    await type(k);
    await press('Enter');
    await has(why, '.gyc-err');
    assert.equal(await ev(`(i=>i.selectionEnd-i.selectionStart)(document.querySelector('#gyc-key'))`), k.length, '选中了，再粘就覆盖');
  }
  await press('Escape');
  await until(SHUT, '抽屉关上');
  await openRow();
  assert.equal(await ev(`document.querySelector('#gyc-key').value`), '');
  await ev(`document.querySelector('#gyc-key').focus()`);
  await type('fake-good');
  await tap('接上', '.gyc-key');
  await has('已存好、能用', '.gy-coach');
  assert.equal(await ev(`!!document.querySelector('#gyc-key')`), false);
  const left = await ev(`JSON.stringify([location.href,{...localStorage},{...sessionStorage},document.documentElement.outerHTML,[...document.querySelectorAll('input,textarea')].map(i=>i.value)])`);
  assert.ok(!left.includes('fake-'), 'key 留在页面里了');
  // 手机上不出现输入框
  await page('phone', { w: 390, h: 844 });
  await openRow();
  await has('请在电脑上填 key', '.gyc-down');
  assert.equal(await ev(`!!document.querySelector('#gyc-key')`), false);
});

it('带译文时：他说的话、教练的话、记忆都不进待译清单', async () => {
  await page('D', { lang: 'fr' });
  await openRow();
  await until(`document.querySelector('.gyc-card')`);
  await ev(`document.querySelector('.gyc-more').click()`);
  await new Promise(r => setTimeout(r, 1500)); // 待译清单攒一会儿才报
  const talk = JSON.stringify(s.talk), told = JSON.stringify(sent('/api/i18n/missing'));
  const mine = [...JSON.parse(talk).messages.map(m => m.text), ...JSON.parse(talk).memory.map(m => m.text), ...s.next.coach.changes.map(c => c.why)].filter(t => t && t !== '回到原计划');
  assert.ok(mine.length > 5);
  for (const t of mine) assert.ok(!told.includes(t), `报出去了：${t}`);
  assert.equal(await text('.gy-coach .gyc-about h3'), 'À propos du coach');
});

it('训练页：改过的、只剩一个动作、休息、有氧、急性伤都打得开', async () => {
  for (const [scene, want] of [['D', null], ['one', null], ['rest', '今天休息'], ['cardio', '轻松有氧'], ['acute', '今天先别练']]) {
    await page(scene, { at: 'gym/train' });
    if (want) await has(want, '.gy-off-train'); else assert.ok(await ev(`!!document.querySelector('.photo')`), scene);
  }
});

// ---- 12-22 界面复审 ----
it('断在半路、后端其实改好了：只显示改好了，那句不能再发一遍', async () => {
  for (const late of [false, true]) { // late：断的时候后端还没存完，点「再试一次」之前才存好
    await page('A');
    await openRow();
    await type('今天很累');
    const store = () => { const D = makeScene('D'); D.talk.messages[0].text = '今天很累'; Object.assign(s, D); };
    s.reply = () => { if (!late) store(); return 'cut'; };
    await press('Enter');
    if (late) {
      await has('你刚才那句还在', '.gyc-down');
      store();
      await tap('再试一次', '.gy-coach');
    }
    await has('今天改成这样', '.gyc-card');
    await until(`!document.querySelector('.gyc-down')`, '「没连上」收掉');
    assert.equal(await draft(), '', '那句已经收到了，不留在输入框');
    assert.equal(sent(COACH).length, 1, '只许发一次');
  }
});

it('填 key 的框：进「关于教练」再返回还在、还能填，来回两次', async () => {
  for (const state of ['no_key', 'bad_key', 'no_credit']) {
    await page('F:' + state);
    await openRow();
    for (let i = 0; i < 2; i++) {
      await until(`document.querySelector('.gyc-talk #gyc-key')`, `${state}：填 key 的框`);
      await ev(`document.querySelector('.gyc-more').click()`);
      await tap('返回', '.gy-coach');
    }
    await until(`document.querySelector('.gyc-talk #gyc-key')`, `${state}：来回两次以后填 key 的框`);
    await ev(`document.querySelector('#gyc-key').focus()`);
    await type('fake-good');
    await tap('接上', '.gyc-key');
    await has('已存好、能用', '.gy-coach');
  }
});

const LOG = '/api/gym/log', local = () => ev(`JSON.parse(localStorage.getItem('workbench-train'))`);
// 离开训练页、后端换个样子、再进来
const reenter = async change => {
  await ev(`location.hash='#/gym'`);
  await until(`document.querySelector('.gy-wo .gy-lb')`);
  change();
  await ev(`location.hash='#/gym/train'`);
  await until(`document.querySelector('.gy-off-train,.exb')`);
};
const doSet = async () => { const k = sent(LOG).length; await tap('完成这一组'); while (sent(LOG).length === k) await new Promise(r => setTimeout(r, 20)); };
const endIt = async () => { await tap('提前结束训练'); await ev(`document.querySelector('.save').click()`); };

it('练到一半改成休息：记过的组能结束，没存上就不清本机', async () => {
  for (const scene of ['rest', 'cardio', 'acute']) {
    await page('A', { at: 'gym/train' });
    s.fail = LOG;
    await doSet();
    await reenter(() => { s.next = makeScene(scene).next; });
    await has('已记 1 组', '.gy-off-train');
    await tap('结束训练');
    await has('没保存成功', '.gy-off-train');
    assert.equal((await local()).sets.lat_pulldown.length, 1, '没存上：本机还在');
    s.fail = null;
    await tap('结束训练');
    await has('练完了', '.gy-off-train');
    const b = sent(LOG).at(-1);
    assert.deepEqual([b.kind, b.finish, b.sets.map(x => [x.exercise_id, x.weight])], ['d2', true, [['lat_pulldown', 40]]]);
    assert.equal(await local(), null, '存上了才清');
  }
  // 本机没有、后端记着今天开着的训练：也能结束
  await page('A', { at: 'gym/train' });
  await reenter(() => { s.next = makeScene('rest').next; s.next.open = { n: 2, logged: [{ exercise_id: 'lat_pulldown', set_no: 1, weight: 40, reps: 10 }, { exercise_id: 'lat_pulldown', set_no: 2, weight: 40, reps: 9 }] }; });
  await has('已记 2 组', '.gy-off-train');
  await tap('结束训练');
  await has('练完了', '.gy-off-train');
  assert.deepEqual(sent('/api/gym/finish'), [{ day: plus(0) }]);
});

const adj = async word => {
  await ev(`document.querySelector('.adj-open').click()`);
  await until(`document.querySelector('.adj-b')`);
  await ev(`[...document.querySelectorAll('.adj-b')].find(b=>b.innerText.includes('${word}')).click()`);
};

it('记过组以后改成休息、有氧、急性伤：加过一组、换过动作都不能接着练，只能结束', async () => {
  for (const scene of ['rest', 'cardio', 'acute']) for (const how of ['加过一组', '换过动作']) {
    const why = `${scene} · ${how}`, alts = { lat_pulldown: [{ ...makeScene('A').next.pairs[0].a, id: 'straight_arm_pulldown', zh: '直臂下压', weight: 10, alts: [] }] }; // 要计划外的：计划里已有的不给换
    await page('A', { at: 'gym/train' });
    await reenter(() => { s.next.pairs[0].a.alts = alts.lat_pulldown; });
    await doSet();
    if (how === '加过一组') await adj('加一组');
    else {
      await ev(`document.querySelector('.strip>.seg').click()`);
      await adj('换一个动作');
      await until(`document.querySelector('.adj-opt')`);
      await ev(`document.querySelector('.adj-opt').click()`);
    }
    await until(how === '加过一组' ? `JSON.parse(localStorage.getItem('workbench-train')).extra.lat_pulldown===1` : `JSON.parse(localStorage.getItem('workbench-train')).swap.lat_pulldown`, why);
    s.alts = alts;
    s.next = makeScene(scene).next;
    await ev(`location.hash='#/gym'`); // 健身页：不写「接着练」，只给「结束训练」
    await has('已记 1 组', '.gy-wo .gy-k');
    const foot = await text('.gy-wo .gy-lb');
    assert.ok(foot.includes('结束训练') && !/接着练|开练/.test(foot), `${why}：${foot}`);
    await tap('结束训练', '.gy-wo');
    await until(`document.querySelector('.gy-off-train,.exb')`);
    assert.equal(await ev(`!!document.querySelector('.exb')`), false, `${why}：还能接着练`);
    await has({ rest: '今天休息', cardio: '轻松有氧', acute: '今天先别练' }[scene], '.gy-off-train');
    await has('已记 1 组', '.gy-off-train');
    if (scene === 'acute') { await has('可能是急性伤', '.gy-off-train'); await has('去看医生', '.gy-off-train'); await has('好了，恢复', '.gy-off-train button'); }
    await tap('结束训练', '.gy-off-train');
    await has('练完了', '.gy-off-train');
    const b = sent(LOG).at(-1);
    assert.deepEqual([b.finish, b.sets.map(x => x.exercise_id)], [true, ['lat_pulldown']], why);
  }
});

it('急性伤停在训练页：点「好了，恢复」接着练，做过的组还在；没恢复成写明白', async () => {
  await page('A', { at: 'gym/train' });
  await doSet();
  await reenter(() => { s.next = makeScene('acute').next; });
  s.fail = COACH + '/heal';
  await tap('好了，恢复', '.gy-off-train');
  await has('没改成，稍后再试', '.gy-off-train');
  s.fail = null;
  await tap('好了，恢复', '.gy-off-train');
  await has('第 2 / 4 组', '.exb');
  assert.deepEqual(sent(COACH + '/heal').at(-1), { region: 'acute' });
});

it('结束时「正在保存…」：整块点不到，存完才放开', async () => {
  await page('A', { at: 'gym/train' });
  await doSet();
  let go;
  s.hold = new Promise(ok => { go = ok; });
  await endIt();
  await has('正在保存…', '.save');
  const hit = `(r=>!!document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('.board'))([...document.querySelectorAll('.exb .go-set')].find(${SEEN}).getBoundingClientRect())`;
  assert.equal(await ev(hit), false, '保存时还点得到「完成这一组」');
  s.fail = LOG; // 没存上：放开，还能接着记
  go();
  await has('没保存成功', '.gy-err');
  assert.equal(await ev(hit), true);
  s.fail = s.hold = null;
  await ev(`document.querySelector('.save').click()`); // 刚才确认过了，点一次就存
  await has('练完了', '.done-sum');
  assert.equal(await ev(`document.querySelector('.board').inert`), false);
});

it('断网记的组，动作后来被教练拿掉：结束时照样交，换动作按原动作记', async () => {
  await page('A', { at: 'gym/train' });
  await reenter(() => { const [, b, c] = s.next.pairs; b.a.alts = [{ ...c.a, id: 'db_curl', zh: '哑铃弯举', weight: 10 }]; s.next.pairs.splice(2); }); // 只留两项，第二项能换
  s.fail = LOG;
  await doSet(); // 第一项记一组，没存上
  await ev(`document.querySelectorAll('.strip>.seg')[1].click()`);
  await ev(`document.querySelector('.adj-open').click()`);
  await until(`document.querySelector('.adj-b')`);
  await ev(`document.querySelector('.adj-b').click()`);
  await until(`document.querySelector('.adj-opt')`);
  await ev(`[...document.querySelectorAll('.adj-opt')].find(b=>b.innerText.includes('哑铃弯举')).click()`);
  await has('哑铃弯举', '.exb');
  await doSet();
  await reenter(() => { s.next.pairs.shift(); }); // 教练拿掉第一项，第二项变成第一项
  await has('哑铃弯举', '.exb');
  s.fail = null;
  await endIt();
  await has('练完了', '.done-sum');
  const b = sent(LOG).at(-1);
  assert.deepEqual(b.sets.map(x => x.exercise_id).sort(), ['db_curl', 'lat_pulldown']);
  assert.deepEqual(b.swaps, [{ planned: 'seated_cable_row', actual: 'db_curl' }]);
  assert.match(await text('.sum-stats'), /^2\s*组/);
  assert.equal(await local(), null);
});

it('本机没存上的组属于另一天：先存回那一天，不丢；存过的不再交', async () => {
  for (const saved of [false, true]) {
    await page('A', { at: 'gym/train' });
    s.fail = saved ? null : LOG;
    await doSet();
    if (saved) await until(`JSON.parse(localStorage.getItem('workbench-train')).sent`, '存上了记一笔');
    const k = sent(LOG).length;
    s.fail = null; // 离开前就恢复：健身页也会在后面补存，恢复晚了会多出一次失败的
    await reenter(() => { s.next.kind = 'd3'; });
    assert.deepEqual(sent(LOG).slice(k).map(b => [b.kind, b.finish, b.sets.length]), saved ? [] : [['d2', false, 1]]);
  }
});

it('另一天的组补存失败：停在「再试一次」，不进下一天，本机原样留着', async () => {
  for (const make of [n => { n.kind = 'd3'; }, n => { Object.assign(n, makeScene('rest').next, { kind: 'd3' }); }, n => { n.day = null; }]) {
    await page('A', { at: 'gym/train' });
    s.fail = LOG;
    await doSet();
    const was = (await local()).sets;
    await reenter(() => { make(s.next); if (!s.next.day) s.next.kind = null; });
    await has('没保存成功', '.gy-off-train');
    await tap('再试一次', '.gy-off-train');
    await has('没保存成功', '.gy-off-train');
    assert.equal(await ev(`!!document.querySelector('.exb,.gy-day')`), false, '没进下一天，也不给选');
    assert.deepEqual([(await local()).kind, (await local()).sets], ['d2', was]);
    s.fail = null;
    await tap('再试一次', '.gy-off-train');
    while (!s.log.d2) await new Promise(r => setTimeout(r, 20)); // 点了再试页面先清空，要等到真的存上
    assert.ok(sent(LOG).every(b => b.kind === 'd2'), 'J2 的组没有一次记在别的天');
    assert.deepEqual([Object.keys(s.log), s.log.d2.sets.lat_pulldown.length], [['d2'], 1]);
  }
});

const kg = v => ev(`(()=>{const i=document.querySelector('.exb input,.gy-off-train input');i.value=${JSON.stringify(v)};i.dispatchEvent(new Event('input',{bubbles:true}))})()`);

it('要填重量的动作填 0：当场提示，不记这一组；自重动作能填 0', async () => {
  await page('A', { at: 'gym/train' });
  await kg('0');
  await tap('完成这一组');
  await has('先填重量，不能是 0', '.ex-err');
  assert.equal(sent(LOG).length, 0);
  await kg('40');
  assert.equal(await text('.ex-err'), '', '改了数字就消');
  await doSet();
  assert.equal(s.log.d2.sets.lat_pulldown[0].weight, 40);
  await reenter(() => { Object.assign(s.next.pairs[0].a, { id: 'pull_up', zh: '引体向上', equipment: 'bodyweight', weight: 0 }); });
  await has('引体向上', '.exb');
  await doSet();
  assert.equal(s.log.d2.sets.pull_up[0].weight, 0);
});

it('本机已经有没填重量的组：说清是哪一组，补上或删掉以后接着走，不卡在「再试一次」', async () => {
  for (const kind of ['d3', 'd2']) {
    await page('A', { at: 'gym/train' });
    await reenter(() => { s.next.kind = kind; });
    const sets = { lat_pulldown: [0, 0, 40].map((weight, i) => ({ set_no: i + 1, weight, reps: 12 - i, pain: false })), pull_up: [{ set_no: 1, weight: 0, reps: 8, pain: false }] };
    await ev(`localStorage.setItem('workbench-train',${JSON.stringify(JSON.stringify({ day: plus(0), kind: 'd2', pick: null, pair: 0, turn: 'a', sent: '[]', sets }))})`);
    await reenter(() => {});
    await has('有一组没填重量', '.gy-off-train');
    await has('高位下拉 · 第 1 组 · 12 次', '.gy-off-train');
    assert.equal((await text('.gy-off-train')).includes('第 2 天'), kind === 'd3', '是另一天的才写第几天');
    await tap('补上重量');
    await has('先填重量，不能是 0', '.gy-err');
    await kg('35');
    await tap('补上重量');
    await has('第 2 组 · 11 次', '.gy-off-train');
    assert.equal(await ev(`document.querySelector('.gy-off-train input').value`), '35', '先填好上一组的重量');
    assert.equal((await local()).sets.lat_pulldown[0].weight, 35, '补一组存一组');
    await tap('删掉这一组');
    await until(`document.querySelector('.exb')`, '进了训练');
    if (kind === 'd2') await endIt();
    await until(`!document.querySelector('.gy-off-train')`);
    if (kind === 'd2') await has('练完了', '.done-sum');
    assert.deepEqual([Object.keys(s.log), s.log.d2.sets.lat_pulldown.map(x => [x.set_no, x.weight, x.reps]), s.log.d2.sets.pull_up.length], [['d2'], [[1, 35, 12], [2, 40, 10]], 1]);
  }
});

it('两台设备：电脑带出 2 组，手机练到 4 组；电脑再进、再记、点结束都不会变少', async () => {
  const sets = n => ({ day: plus(0), kind: 'd2', sets: Array.from({ length: n }, (_, i) => ({ exercise_id: 'lat_pulldown', set_no: i + 1, weight: 40, reps: 10 })) }), lat = () => s.log.d2.sets.lat_pulldown.length;
  // 手机练完并结束，电脑再进：什么都不交
  await page('A', { at: 'gym/train' });
  await reenter(() => s.save(sets(2)));
  await has('第 3 / 4 组', '.exb');
  await ev(`document.querySelector('.strip>.seg').click()`); // 点一下进度条，写进本机
  await reenter(() => { s.save({ ...sets(4), finish: true }); s.next.kind = 'd3'; });
  await until(`document.querySelector('.exb')`);
  assert.deepEqual([lat(), sent(LOG).length], [4, 0]);
  // 还没结束：电脑重进带出 3 组；停在页面上时手机又记了一组，再记一组是第 5 组
  await page('A', { at: 'gym/train' });
  await reenter(() => s.save(sets(2)));
  await ev(`document.querySelector('.strip>.seg').click()`);
  await reenter(() => s.save(sets(3)));
  await has('第 4 / 4 组', '.exb');
  s.save(sets(4));
  await tap('完成这一组');
  await until(`JSON.parse(JSON.parse(localStorage.getItem('workbench-train')).sent).length===5`, '合到一起是 5 组，存上了');
  assert.equal(lat(), 5);
  s.save({ ...sets(6) });
  await endIt();
  await has('练完了', '.done-sum');
  assert.equal(lat(), 6, '点结束也不盖掉');
  assert.match(await text('.sum-stats'), /^6\s*组/);
});

it('加过一组以后说疼：只显示做过的，不能再点完成，也不能再加', async () => {
  await page('A', { at: 'gym/train' });
  await doSet();
  await ev(`document.querySelector('.adj-open').click()`);
  await until(`document.querySelector('.adj-b')`);
  await ev(`[...document.querySelectorAll('.adj-b')].find(b=>b.innerText.includes('加一组')).click()`);
  await has('第 2 / 5 组', '.exb');
  await doSet();
  await reenter(() => { Object.assign(s.next.pairs[0].a, { sets: 2, stopped: true }); s.next.pairs.splice(3); s.next.pairs[2].a.sets = 1; });
  await ev(`document.querySelector('.strip>.seg').click()`);
  await has('做完了', '.exb');
  assert.ok(!(await text('.exb')).includes('/ 3'));
  assert.equal(await ev(`document.querySelector('.exb .go-set').disabled`), true);
  await ev(`document.querySelector('.adj-open').click()`);
  await until(`document.querySelector('.adj-b')`);
  assert.equal(await ev(`[...document.querySelectorAll('.adj-b')].find(b=>b.innerText.includes('加一组')).disabled`), true);
  // 撤销只减一组：还是停着，别的动作做完也不会叫回它
  await ev(`document.querySelector('#modal [aria-label="关闭"]').click()`);
  await tap('撤销上一组', '.exb');
  await until(`JSON.parse(localStorage.getItem('workbench-train')).sets.lat_pulldown.length===1`);
  await has('做完了', '.exb');
  assert.equal(await ev(`[...document.querySelectorAll('.exb')].some(b=>b.innerText.includes('高位下拉')&&b.querySelector('.go-set:not(:disabled)'))`), false);
  await ev(`document.querySelectorAll('.strip>.seg')[2].click()`);
  await doSet(); // 最后一项做完，回头找没做完的：跳过停掉的第一项，去第二项
  await has('下一组：坐姿划船', '.nextup');
});

it('断线后把那句改长再发，原句其实收到了：说一声这句还没发', async () => {
  await page('A');
  await openRow();
  await type('今天很累');
  s.reply = () => 'cut';
  await press('Enter');
  await has('你刚才那句还在', '.gyc-down');
  s.reply = null;
  const D = makeScene('D');
  D.talk.messages[0].text = '今天很累';
  Object.assign(s, D);
  await ev(`(i=>{i.focus();i.setSelectionRange(i.value.length,i.value.length)})(document.querySelector('.gyc-in'))`);
  await type('，腿也酸');
  await press('Enter');
  await has('刚才那句已经收到了，这句还没发', '.toast');
  await until(`document.querySelector('.gyc-in').value`, '输入框放回那句'); // 提示先出，重读完才画
  assert.equal(await draft(), '今天很累，腿也酸');
  assert.equal(sent(COACH).length, 1);
});

it('回到原计划：等的时候按钮停用；没有可撤的不给「撤销」', async () => {
  await page('D');
  s.gone0 = true;
  let go;
  s.hold = new Promise(ok => { go = ok; });
  await openRow();
  await tap('回到原计划', '.gy-coach');
  const b = `[...document.querySelectorAll('.gyc-acts button')].find(x=>x.innerText==='回到原计划')`;
  assert.equal(await ev(`${b}.disabled`), true);
  await ev(`${b}.click()`);
  go();
  await has('今天和后面几天都回到原计划了', '.toast');
  assert.equal(await ev(`document.querySelectorAll('.toast button').length`), 0);
  assert.equal(sent(COACH + '/reset').length, 1);
});

it('动作单里点「恢复」「回到原计划」：成了就关掉，不留旧内容', async () => {
  for (const [scene, name] of [['G', '已好了，恢复'], ['rest', '回到原计划'], ['acute', '好了，恢复']]) {
    await page(scene);
    await ev(`document.querySelector('.gy-wo .gy-wh').click()`);
    await until(`document.querySelector('#scrim').open`, `${scene}：动作单开了`);
    await tap(name, '#modal');
    await until(SHUT, `${scene}：动作单关上`);
    await until(`document.querySelector('.gy-wo .gy-xl')&&!document.querySelector('.gy-wo .gy-stop')`, `${scene}：卡上是新的`);
  }
});

it('休息、有氧、先别练：卡头只写哪天；下一次不在今天时训练页不写「今天休息」', async () => {
  for (const scene of ['rest', 'cardio', 'acute']) {
    await page(scene);
    assert.equal(await text('.gy-wo .gy-k'), '今天', scene);
  }
  await page('rest:1', { at: 'gym/train' });
  await has('下一次休息', '.gy-off-train');
  assert.ok(!(await text('.gy-off-train')).includes('今天休息'));
});

it('没接上、到上限：输入框写明还能报疼；到上限写几号恢复；手机上那一行不截断', async () => {
  for (const scene of ['F:bad_key', 'phone', 'F:cap']) {
    await page(scene, { w: 390, h: 844 });
    assert.ok(await ev(`(e=>e.scrollWidth<=e.clientWidth+1)(document.querySelector('.gy-cr .t'))`), `${scene}：那一行被截断`);
    await openRow();
    assert.equal(await ev(`document.querySelector('.gyc-in').placeholder`), '哪里疼可以直接说，会先停掉那块');
    if (scene === 'F:cap') await has('到上限了，下月 1 号恢复', '.gyc-down');
  }
});

// ---- 点部位就先停 ----
const PAIN = COACH + '/pain', PLACES = '.gyc-places', OFF = r => `document.querySelector('.gyc-places [data-region=${r}]').ariaDisabled==='true'`;

it('「哪里疼」那排：教练用不了、急性伤、没说清哪里才出现；关节在前，没有「别处」', async () => {
  for (const scene of ['F:no_key', 'F:bad_key', 'F:no_credit', 'F:cap', 'F:offline', 'acute', 'unclear', 'A', 'D']) {
    await page(scene);
    await openRow();
    await until(`document.querySelector('.gyc-in')`);
    if (scene === 'A' || scene === 'D') { assert.equal(await text(PLACES), '', `${scene}：不该出现`); continue; }
    await has('哪里疼？点一下就先停', PLACES);
    const names = (await text(PLACES + ' .gyc-chip')).split('|');
    assert.equal(names.length, 18, scene);
    assert.equal(names[0], '肩');
    assert.ok(names.indexOf('脚踝') < names.indexOf('胸') && !names.includes('别处'), names.join());
  }
});

it('点部位：马上停、写「已停」、不能再点，焦点还在；训练卡上能恢复', async () => {
  for (const scene of ['F:no_key', 'acute', 'unclear']) {
    await page(scene);
    await openRow();
    await until(`document.querySelector('${PLACES} [data-region=elbow]')`);
    await ev(`document.querySelector('${PLACES} [data-region=elbow]').focus()`);
    await press('Enter');
    await until(OFF('elbow'), `${scene}：手肘停了`);
    await has('手肘 已停', PLACES);
    assert.ok(await ev(`(([a, b]) => b.getBoundingClientRect().left - a.getBoundingClientRect().right)([...document.querySelector('${PLACES} .gyc-chip.off').children])`) >= 3, '「已停」和部位名粘在一起');
    await has('手肘还停着，不疼了在训练卡点「恢复」', PLACES + ' [role=status]');
    assert.equal(await ev(`document.activeElement.dataset.region`), 'elbow', `${scene}：焦点丢了`);
    await press('Enter');
    await tap('膝盖', PLACES);
    await until(OFF('knee'), `${scene}：膝盖也停了`);
    assert.deepEqual(sent(PAIN), [{ region: 'elbow' }, { region: 'knee' }], '停了的再点不发');
    assert.deepEqual(sent(COACH), [], '不问 AI');
    await press('Escape');
    await until(SHUT, '抽屉关上');
    await has('先不练：手肘', '.gy-wo');
    await tap('已好了，恢复', '.gy-wo');
    await until(`!document.querySelector('.gy-wo').innerText.includes('手肘')`, `${scene}：手肘恢复`);
    await has('先不练：膝盖', '.gy-wo');
    await openRow();
    await until(`document.querySelector('${PLACES} [data-region=elbow]')`);
    assert.deepEqual(await ev(`[${OFF('elbow')},${OFF('knee')}]`), [false, true], `${scene}：恢复了的又能点`);
  }
});

it('点部位没停成：不变样，说没停成，能再点', async () => {
  await page('unclear');
  await openRow();
  s.fail = PAIN;
  await tap('膝盖', PLACES);
  await has('没停成，再点一次', PLACES + ' [role=status]');
  assert.equal(await ev(OFF('knee')), false);
  assert.ok(!(await text(PLACES)).includes('已停'));
  assert.ok(!(await text('.gy-wo')).includes('先不练'));
  s.fail = null;
  await tap('膝盖', PLACES);
  await until(OFF('knee'), '再点就停了');
  assert.ok(!(await text(PLACES)).includes('没停成'));
});

it('真断网、出错：程序只认出一处疼，那排部位也出现，漏的那处能点', async () => {
  for (const lost of ['offline', 'error']) {
    await page('A');
    await openRow();
    await until(`document.querySelector('.gyc-in')`);
    assert.equal(await text(PLACES), '');
    s.lost = lost;
    await type('膝盖疼，肩也怪怪的');
    await press('Enter');
    await has('膝盖 已停', PLACES);
    await until(`!document.querySelector('.gyc-wait')`);
    await tap('肩', PLACES);
    await until(OFF('shoulder'), `${lost}：肩也停了`);
    await page('A'); // 又连上了、也没说疼：不出现
    await openRow();
    await until(`document.querySelector('.gyc-in')`);
    assert.equal(await text(PLACES), '');
  }
});

it('教练没看过的那句（拒答）：那排部位出现，点肩真的停', async () => {
  await page('A');
  await openRow();
  await until(`document.querySelector('.gyc-in')`);
  assert.equal(await text(PLACES), '');
  s.lost = 'refused';
  await type('虎口怪怪的，肩也不得劲');
  await press('Enter');
  await has('哪里疼？点一下就先停', PLACES);
  await tap('肩', PLACES);
  await until(OFF('shoulder'), '肩停了');
  assert.deepEqual(sent(PAIN), [{ region: 'shoulder' }]);
  await has('先不练：肩', '.gy-wo');
});

it('断网后点了「回到原计划」、刷新：那排部位还在', async () => {
  await page('D');
  await openRow();
  s.lost = 'offline';
  await type('膝盖疼，肩也怪怪的');
  await press('Enter');
  await has('膝盖 已停', PLACES);
  await until(`!document.querySelector('.gyc-wait')`);
  await tap('回到原计划', '.gy-coach');
  await until(`document.querySelector('.gyc-msgs').lastElementChild.innerText.includes('回到原计划')`);
  await has('膝盖 已停', PLACES);
  await br.cdp.send('Page.navigate', { url: `${s.base}/ui.js` }); // 先离开再回来：直接刷新的话，下一句可能还在旧页面里查
  await until(`location.pathname==='/ui.js'&&document.readyState==='complete'`);
  await br.cdp.send('Page.navigate', { url: `${s.base}/?${++n}#/gym` });
  await until(`document.querySelector('.gy-wo .gy-lb')`);
  await ev(buildSettleExpr(1000, 60));
  await openRow();
  await has('膝盖 已停', PLACES);
});

it('连点 5 处：健身页上就医那句、「好了，恢复」、「开练」和每处的恢复照样看得全、点得到', async () => {
  for (const [w, h] of [[1440, 900], [1366, 768], [390, 844], [390, 667]]) for (const lang of ['zh', 'fr']) for (const scene of ['acute', 'unclear']) {
    const why = `${w}×${h} ${lang} ${scene}`;
    await page(scene, { w, h, lang });
    await openRow();
    for (const r of ['shoulder', 'neck', 'elbow', 'wrist', 'knee']) {
      await until(`document.querySelector('${PLACES} [data-region=${r}]')`, why);
      await ev(`document.querySelector('${PLACES} [data-region=${r}]').click()`);
      await until(OFF(r), `${why} ${r}`);
    }
    await press('Escape');
    await until(SHUT, '抽屉关上');
    await ev(buildSettleExpr(1000, 60));
    const cut = await ev(`(()=>{const W=document.querySelector('.gy-wo'),bad=[];
      for(const e of [...W.querySelectorAll('.gy-rest>p,.gy-rest>.gy-lbtn,.gy-lb .gy-go,.gy-stop .gy-lbtn')]){
        if(e.closest('.gy-stop'))e.scrollIntoView({block:'nearest',inline:'nearest'});
        const r=e.getBoundingClientRect(),n=e.innerText.slice(0,12);
        if(e.scrollHeight>e.clientHeight+1)bad.push(n+' 被切');
        for(const y of [r.top+3,r.bottom-3]){const t=document.elementFromPoint(r.x+r.width/2,y);if(t!==e&&!e.contains(t))bad.push(n+' 盖住 '+Math.round(y)+' '+(t?.className||t))}}
      return bad.join('；')})()`);
    assert.equal(cut, '', why);
  }
});

it('手机上那排部位：每颗够 44 高、点得到，不横滚，不挡输入框和填 key 的框', async () => {
  const hit = q => ev(`(e=>{e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return e===t||e.contains(t)})(document.querySelector('${q}'))`);
  for (const w of [390, 360]) for (const lang of ['zh', 'fr']) for (const scene of ['F:no_key', 'acute', 'unclear']) {
    const why = `${w} ${lang} ${scene}`;
    await page(scene, { w, h: 740, lang });
    await openRow();
    await until(`document.querySelector('${PLACES} .gyc-chip')`, why);
    const all = await ev(`[...document.querySelectorAll('${PLACES} .gyc-chip')].map(b=>[b.dataset.region,b.getBoundingClientRect().height,b.getBoundingClientRect().width])`);
    for (const [region, h, wide] of all) {
      assert.ok(h >= 44 && wide >= 44, `${why} ${region}：${wide}×${h}`);
      assert.ok(await hit(`${PLACES} [data-region=${region}]`), `${why} ${region}：点不到`);
    }
    assert.ok(await ev(`['html','.gyc-log','.gyc-form'].map(q=>document.querySelector(q)).every(e=>e.scrollWidth<=e.clientWidth+1)`), `${why}：横着能滚`);
    if (scene === 'F:no_key') assert.ok(await hit('#gyc-key'), `${why}：填 key 的框被挡`);
    assert.ok(await hit('.gyc-in'), `${why}：输入框被挡`);
  }
});

it('训练页急性伤：没说清哪里疼时，先叫他去点部位；说清了就没有这行', async () => {
  await page('acute:unclear', { at: 'gym/train' });
  await has('先去健身页的教练那里点一下哪里疼，再点恢复', '.gy-off-train');
  await has('好了，恢复', '.gy-off-train button');
  await tap('回到健身页', '.gy-off-train');
  await until(`location.hash==='#/gym'&&document.querySelector('.gy-wo .gy-lb')`, '跳到健身页');
  await page('acute', { at: 'gym/train' });
  await has('好了，恢复', '.gy-off-train button');
  assert.ok(!(await text('.gy-off-train')).includes('哪里疼'));
  await page('acute:unclear', { at: 'gym/train' });
  await reenter(() => { Object.assign(s.next, { pain_placed: true, pains: [...s.next.pains, { region: 'knee', zh: '膝盖' }] }); });
  await has('点过的部位先停着；头晕、胸闷这些都好了，再点恢复', '.gy-off-train');
  assert.ok(!/哪里疼|回到健身页/.test(await text('.gy-off-train')), '点过了就别再叫他去点');
});

it('程序写死的话有译文，他自己的话原样', async () => {
  await page('acute', { lang: 'fr', w: 390, h: 844 });
  assert.match(await text('.gy-rest>p'), /blessure|médecin/i);
  assert.ok(await ev(`(p=>p.scrollHeight<=p.clientHeight+1)(document.querySelector('.gy-rest>p'))`), '法语的就医提示被切');
  await openRow();
  await has('刚才肩膀咔的一声', '.gyc-me');
});

// ---- 12-22 两个旧问题：过零点丢组、撤销的组还在 ----
const late = () => ev(`JSON.parse(localStorage.getItem('workbench-train-old')||'[]')`);
const lat = (n, reps = 10) => Array.from({ length: n }, (_, i) => ({ set_no: i + 1, weight: 40, reps: reps - i, pain: false }));
const leave = (day, sets, more) => ev(`localStorage.setItem('workbench-train',${JSON.stringify(JSON.stringify({ day, kind: 'd2', pick: null, pair: 0, turn: 'a', sent: '[]', sets, ...more }))})`);
const settled = async (f, what) => { for (const t = Date.now(); !f(); await new Promise(r => setTimeout(r, 20))) assert.ok(Date.now() - t < 15000, `等不到：${what}\n${JSON.stringify([s.log, s.past, s.posts])}`); };

it('昨天断网没存上的组：打开训练页先存回昨天，存好才清本机，今天的照常练', async () => {
  await page('A');
  s.past[plus(-1)] = { d2: { sets: { lat_pulldown: lat(1, 12), db_curl: lat(1, 9) }, finished: true } }; // 昨天手机上也记过
  await leave(plus(-1), { lat_pulldown: lat(2) });
  s.next.kind = 'd3';
  await ev(`location.hash='#/gym/train'`);
  await until(`document.querySelector('.exb')`);
  assert.deepEqual([...new Set(sent(LOG).map(b => [b.day, b.kind].join()))], [plus(-1) + ',d2'], '只交到昨天');
  assert.deepEqual(s.past[plus(-1)].d2.sets.lat_pulldown.map(x => x.reps), [12, 10, 9], '手机昨天记的还在');
  assert.equal(s.past[plus(-1)].d2.sets.db_curl.length, 1);
  assert.deepEqual([s.log, await late()], [{}, []]);
  await doSet();
  assert.deepEqual([Object.keys(s.log), (await local()).day], [['d3'], plus(0)]);
});

it('昨天的组存不上：本机还在、写明是哪天的、能再试；也能先练今天的，两份都不丢', async () => {
  await page('A');
  s.fail = LOG;
  await leave(plus(-1), { lat_pulldown: lat(2) });
  await ev(`location.hash='#/gym/train'`);
  await has('没保存成功', '.gy-off-train');
  const [, m, d] = plus(-1).split('-').map(Number);
  await has(`${m} 月 ${d} 日 · 第 2 天 · 已记 2 组`, '.gy-off-train');
  assert.deepEqual((await late()).map(o => [o.day, o.sets.lat_pulldown.length]), [[plus(-1), 2]]);
  await tap('再试一次', '.gy-off-train');
  await has('没保存成功', '.gy-off-train');
  await tap('先练今天的', '.gy-off-train');
  await until(`document.querySelector('.exb')`);
  await doSet();
  assert.deepEqual([(await late())[0].day, (await local()).day], [plus(-1), plus(0)], '两份都在本机');
  s.fail = null;
  await ev(`dispatchEvent(new Event('online'))`);
  await settled(() => s.past[plus(-1)]?.d2 && s.log.d2, '连上网自己补存');
  await until(`JSON.parse(localStorage.getItem('workbench-train-old')||'[]').length===0`, '存好了才清');
  assert.deepEqual([s.past[plus(-1)].d2.sets.lat_pulldown.length, s.log.d2.sets.lat_pulldown.length], [2, 1]);
});

it('昨天的组还没存，先在健身页选了今天练哪天：昨天那份不会被盖掉', async () => {
  await page('A');
  s.fail = LOG;
  await leave(plus(-1), { lat_pulldown: lat(2) });
  await ev(`[...document.querySelectorAll('.gy-jd button')].find(b=>b.innerText==='J3').click()`);
  await until(`JSON.parse(localStorage.getItem('workbench-train')).pick==='d3'`);
  assert.deepEqual((await late()).map(o => [o.day, o.kind]), [[plus(-1), 'd2']]);
});

it('记一组再撤销：后端也没了；撤到一组不剩、断网时撤的都算', async () => {
  await page('A', { at: 'gym/train' });
  await doSet();
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet();
  await settled(() => s.log.d2?.sets.lat_pulldown.length === 2, '存了 2 组');
  await tap('撤销上一组', '.exb');
  await settled(() => s.log.d2.sets.lat_pulldown.length === 1, '撤掉 1 组');
  s.fail = LOG; // 断网时撤最后一组
  await tap('撤销上一组', '.exb');
  await has('没保存成功', '.gy-err');
  assert.equal(s.log.d2.sets.lat_pulldown.length, 1);
  s.fail = null;
  await ev(`dispatchEvent(new Event('online'))`);
  await settled(() => !s.log.d2, '连上网自己撤掉');
  await until(`!document.querySelector('.board~.gy-err').innerText`, '提示收掉');
});

it('断网时撤到 0 组就关了：再打开健身页就补撤，组不会又冒出来', async () => {
  await page('A', { at: 'gym/train' });
  await doSet();
  await settled(() => s.log.d2, '存上');
  await until(`JSON.parse(localStorage.getItem('workbench-train')).sent?.length>2`);
  s.fail = LOG;
  await tap('撤销上一组', '.exb');
  await has('没保存成功', '.gy-err');
  await reenter(() => {});
  assert.equal(await text('.got'), '', '重进训练页不会带回来');
  s.fail = null;
  await ev(`location.hash='#/gym'`);
  await settled(() => !s.log.d2, '补撤');
});

it('撤销和保存前后脚：上一组还在存就撤，最后也是没有', async () => {
  await page('A', { at: 'gym/train' });
  let go;
  s.hold = new Promise(ok => { go = ok; });
  await tap('完成这一组');
  await ev(`document.querySelector('.strip>.seg').click()`);
  await tap('撤销上一组', '.exb');
  go();
  s.hold = null;
  await settled(() => sent(LOG).length === 2 && !s.log.d2, '先存后撤');
});

it('标了疼的组不在训练页撤：撤了停练也跟着没了', async () => {
  await page('A', { at: 'gym/train' });
  await reenter(() => { s.log.d2 = { sets: { lat_pulldown: [{ set_no: 1, weight: 40, reps: 10, pain: true }] } }; });
  await has('40×10', '.got');
  assert.ok(!(await text('.got')).includes('撤销上一组'));
});

it('训练页开过零点：接着记的还算开练那天；隔天再动就重新排，昨天的先存回昨天', async () => {
  await page('A', { at: 'gym/train' });
  await clock(0, 23, 50);
  await reenter(() => {});
  s.fail = LOG;
  await doSet();
  await clock(1, 0, 5);
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet();
  assert.deepEqual((await late()).map(o => [o.day, o.sets.lat_pulldown.length]), [[plus(0), 2]], '过了零点也还写着开练那天');
  s.fail = null;
  await ev(`globalThis.ahead+=3*36e5;dispatchEvent(new Event('online'))`);
  await settled(() => s.log.d2?.sets.lat_pulldown.length === 2, '存回开练那天');
  await until(`!localStorage.getItem('workbench-train-old')&&document.querySelector('.exb')`);
  assert.deepEqual([...new Set(sent(LOG).map(b => b.day))], [plus(0)]);
});

it('正在重试的时候连上网：不用再等下一轮，马上再存', async () => {
  await page('A', { at: 'gym/train' });
  s.fail = LOG;
  await doSet();
  await until(`JSON.parse(localStorage.getItem('workbench-train')).tried===undefined`);
  let go;
  s.hold = new Promise(ok => { go = ok; });
  const net = () => ev(`void dispatchEvent(new Event('online'))`), k = sent(LOG).length;
  await net();
  await settled(() => sent(LOG).length > k, '正在重试');
  await net();
  go(); // 这一次还是没成
  await settled(() => sent(LOG).length > k + 1, '马上再试');
  s.fail = s.hold = null;
  await net();
  await settled(() => s.log.d2, '存上');
});

// ---- 12-22 复审第 1 轮 ----
// 把页面的钟拨到第 n 天的几点几分（0 = 今天）；只拨页面，假后端还是真日期
const clock = async (day, h, m) => {
  const at = new Date(); at.setDate(at.getDate() + day); at.setHours(h, m, 0, 0);
  await ev(`(()=>{const D=globalThis.RealDate??=Date;globalThis.ahead=${at.getTime()}-D.now();globalThis.Date=class extends D{constructor(...a){a.length?super(...a):super(D.now()+globalThis.ahead)}static now(){return D.now()+globalThis.ahead}}})()`);
};

it('晚上 23:50 打开训练页，零点后才记第一组：记到今天，不用再点一次', async () => {
  for (const undone of [false, true]) {
    await page('A', { at: 'gym/train' });
    await clock(0, 23, 50);
    await reenter(() => {});
    if (undone) { // 零点前记过一组又撤了，断网没撤成：昨天那组照样要撤掉
      await doSet();
      await settled(() => s.log.d2, '存上');
      await until(`JSON.parse(localStorage.getItem('workbench-train')).sent?.length>2&&!JSON.parse(localStorage.getItem('workbench-train')).tried`);
      s.fail = LOG;
      await tap('撤销上一组', '.exb');
      await has('没保存成功', '.gy-err');
    }
    await clock(1, 0, 5);
    await ev(`document.querySelector('.strip>.seg').click()`);
    await tap('完成这一组');
    s.fail = null;
    await ev(`dispatchEvent(new Event('online'))`);
    await settled(() => s.past[plus(1)]?.d2?.sets.lat_pulldown.length === 1, '记到今天');
    await settled(() => !s.log.d2, '昨天那天没有这一组');
    assert.equal((await local()).day, plus(1));
  }
});

it('页面开着过了夜，隔天按「完成这一组」：不记到昨天，说清没记上，数字还在，再点就记到今天', async () => {
  for (const reload of [false, true]) { // reload：早上练的，晚上重新打开过页面，也算离上一组超过两小时
    await page('A', { at: 'gym/train' });
    await clock(0, reload ? 8 : 21, 0);
    await reenter(() => {});
    await doSet();
    await settled(() => s.log.d2, '存上');
    await until(`!JSON.parse(localStorage.getItem('workbench-train')).tried`);
    if (reload) { await clock(0, 23, 0); await reenter(() => {}); }
    await ev(`document.querySelector('.strip>.seg').click()`);
    await kg(42);
    await clock(1, reload ? 0 : 8, 30);
    await tap('完成这一组');
    await has('刚才这一组还没记上：', '.gy-err');
    assert.match(await text('.gy-err'), /42×12/);
    assert.equal(await ev(`document.querySelector('.exb input').value`), '42', '填的数字还在');
    assert.deepEqual([s.log.d2.sets.lat_pulldown.length, s.past[plus(1)]], [1, undefined], '没有存到昨天');
    await tap('完成这一组');
    await settled(() => s.past[plus(1)]?.d2, '记到今天');
    assert.deepEqual([s.past[plus(1)].d2.sets.lat_pulldown.map(x => x.weight), s.log.d2.sets.lat_pulldown.length], [[42], 1]);
    assert.equal(await text('.gy-err'), '', '记上了就收掉');
  }
});

it('隔天今天休息：刚才没记上的那一组也要说清楚', async () => {
  await page('A', { at: 'gym/train' });
  await clock(0, 21, 0);
  await reenter(() => {});
  await doSet();
  await clock(1, 8, 0);
  s.next = makeScene('rest').next;
  await kg(42);
  await tap('完成这一组');
  await has('刚才这一组还没记上：', '.gy-err');
  assert.match(await text('.gy-err'), /42×/);
});

it('隔天先点「撤销上一组」：撤的是昨天的，之后再记的算今天', async () => {
  await page('A', { at: 'gym/train' });
  await clock(0, 21, 0);
  await reenter(() => {});
  await doSet();
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet();
  await settled(() => s.log.d2?.sets.lat_pulldown.length === 2, '存上 2 组');
  await clock(1, 8, 0);
  await tap('撤销上一组', '.exb');
  await settled(() => s.log.d2.sets.lat_pulldown.length === 1, '昨天的撤掉 1 组');
  await tap('完成这一组');
  await has('刚才这一组还没记上：', '.gy-err');
  assert.equal(s.log.d2.sets.lat_pulldown.length, 1);
});

// 第二个标签页：同源 iframe，和真标签页一样共用本机记录和锁；拿掉它 = 关掉那个标签页
const tab2 = async at => {
  await ev(`(()=>{const f=document.createElement('iframe');f.id='tab2';f.style.cssText='position:fixed;left:0;top:0;width:1200px;height:800px;z-index:9999';f.src='/?t2#/${at}';document.body.append(f)})()`);
  await until(`document.querySelector('#tab2').contentDocument?.querySelector('.gy-wo .gy-lb,.exb,.gy-off-train')`, '第二个标签页画好');
};
const T2 = `document.querySelector('#tab2').contentDocument`, net2 = () => ev(`void document.querySelector('#tab2').contentWindow.dispatchEvent(new Event('online'))`);
const net = () => ev(`void dispatchEvent(new Event('online'))`);
const wait = ms => new Promise(r => setTimeout(r, ms));
const kept = `JSON.parse(localStorage.getItem('workbench-train'))`;

it('两个标签页都开训练页：组只存一份；第二页说明已在别处开着，那边离开后这里接着记', async () => {
  await page('A', { at: 'gym/train' });
  s.fail = LOG;
  await doSet();
  await until(`!${kept}.tried`);
  await tab2('gym/train');
  s.fail = null;
  await net2();
  await wait(500);
  await net();
  await settled(() => s.log.d2, '存上');
  await until(`${kept}.sent?.length>2`);
  await wait(300);
  assert.equal(s.log.d2.sets.lat_pulldown.length, 1, '后端只有一份');
  assert.match(await ev(`${T2}.body.innerText`), /训练页已在另一个标签页开着/);
  assert.equal(await ev(`${T2}.querySelectorAll('.exb').length`), 0, '不进记录界面');
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet(); // 原来那页照常记
  assert.equal((await local()).sets.lat_pulldown.length, 2);
  await ev(`location.hash='#/gym'`); // 离开就放开，第二页自己接上
  await until(`${T2}.querySelector('.exb')`, '第二页接上');
  assert.match(await ev(`${T2}.querySelector('.got').innerText`), /40×12\s*40×12/);
  // 反过来：第二页开着，这一页进不去；关掉第二页（包括崩掉）就能进
  await ev(`location.hash='#/gym/train'`);
  await has('训练页已在另一个标签页开着', '.gy-off-train');
  await ev(`document.querySelector('#tab2').remove()`);
  await until(`document.querySelector('.exb')`, '关掉那页就能接着记');
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet();
  await settled(() => s.log.d2.sets.lat_pulldown.length === 3, '接着记');
});

it('另一个标签页开着训练页：健身页不去补存它那份，也不换掉它', async () => {
  await page('A', { at: 'gym/train' });
  s.fail = LOG;
  await clock(0, 23, 50);
  await reenter(() => {});
  await doSet();
  await clock(1, 0, 5);
  await ev(`document.querySelector('.strip>.seg').click()`);
  await doSet();
  await until(`JSON.parse(localStorage.getItem('workbench-train-old')||'[]')[0]?.sets.lat_pulldown.length===2`);
  await tab2('gym');
  s.fail = null;
  await net2();
  await wait(700);
  await net();
  await settled(() => s.log.d2, '存上');
  await wait(700);
  assert.equal(s.log.d2.sets.lat_pulldown.length, 2, '后端只有一份');
  // 健身页画好以后，训练页才记的组：点别的 J 不能把它换掉
  await page('A', { at: 'gym/train' });
  s.fail = LOG;
  await tab2('gym');
  await doSet();
  await ev(`[...${T2}.querySelectorAll('.gy-jd button')].find(b=>b.innerText==='J3').click()`);
  await wait(300);
  assert.equal((await local())?.sets?.lat_pulldown?.length, 1, '本机那组还在');
});

it('休息那天的训练页：没存上的组，离开后健身页接着补存', async () => {
  await page('rest');
  s.fail = LOG;
  await leave(plus(0), { lat_pulldown: lat(1) });
  await ev(`location.hash='#/gym/train'`);
  await has('已记 1 组', '.gy-off-train');
  await settled(() => sent(LOG).length, '先试了一次');
  await until(`!${kept}.tried`);
  s.fail = null;
  await ev(`location.hash='#/gym'`);
  await settled(() => s.log.d2, '健身页补存');
});

it('手机走 http 没有锁：训练页照样进得去、存得上，离开再进来也行', async () => {
  const { identifier } = await br.cdp.send('Page.addScriptToEvaluateOnNewDocument', { source: `Object.defineProperty(Navigator.prototype,'locks',{value:undefined})` });
  try {
    await page('A', { at: 'gym/train', w: 390, h: 844 });
    assert.equal(await ev(`typeof navigator.locks`), 'undefined');
    await doSet();
    await reenter(() => {});
    await until(`document.querySelector('.exb')`);
    await settled(() => s.log.d2?.sets.lat_pulldown.length === 1, '存上');
  } finally { await br.cdp.send('Page.removeScriptToEvaluateOnNewDocument', { identifier }); }
});

it('同一页里马上离开又进来、连着重画：不会被自己的锁挡住', async () => {
  await page('A', { at: 'gym/train' });
  let go;
  s.hold = new Promise(ok => { go = ok; });
  await tap('完成这一组'); // 还在存就离开
  await ev(`(async()=>{for(const h of ['#/gym','#/gym/train','#/gym','#/gym/train']){location.hash=h;await new Promise(r=>setTimeout(r,30))}})()`);
  await wait(200);
  assert.ok(!(await text('body')).includes('另一个标签页'), '不能说成别的标签页');
  go();
  s.hold = null;
  await until(`document.querySelector('.exb')`);
  for (let i = 0; i < 5; i++) await reenter(() => {});
  await until(`document.querySelector('.exb')`);
  assert.equal(s.log.d2.sets.lat_pulldown.length, 1);
});

it('锁还没到手就离开训练页：到手后也要放开，别的标签页进得去', async () => {
  await page('A', { at: 'gym' });
  await ev(`(()=>{const l=navigator.locks,r=l.request.bind(l);l.request=(...a)=>new Promise(ok=>setTimeout(ok,a[0]==='workbench-train'?300:0)).then(()=>r(...a))})()`);
  await ev(`location.hash='#/gym/train'`);
  await wait(100);
  await ev(`location.hash='#/gym'`);
  await wait(600);
  assert.equal(await ev(`navigator.locks.query().then(q=>q.held.filter(k=>k.name==='workbench-train').length)`), 0);
  await tab2('gym/train');
  await until(`${T2}.querySelector('.exb')`, '第二页直接进记录界面');
});

// ---- 12-22 复审第 2 轮 ----
// 昨晚记过一组、页面一直开着，今天早上填了 42 按「完成这一组」；change：按之前后端换个样子
const nextMorning = async change => {
  await page('A', { at: 'gym/train' });
  await clock(0, 21, 0);
  await reenter(() => {});
  await doSet();
  await settled(() => s.log.d2, '存上');
  await until(`!${kept}.tried`);
  await ev(`document.querySelector('.strip>.seg').click()`);
  await kg(42);
  await clock(1, 8, 0);
  await change?.();
  await tap('完成这一组');
};
const MISSED = '刚才这一组还没记上：高位下拉 42×12';

it('隔天按「完成这一组」，今天的计划里没有那个动作：照样画出今天的动作，提示还在，能接着记', async () => {
  await nextMorning(() => { s.next.kind = 'd3'; s.next.pairs = s.next.pairs.slice(1); });
  assert.ok(s.next.pairs.some(p => p.b === null), '有单做的一项');
  await has(MISSED, '.gy-err');
  await has('坐姿划船', '.exb');
  await tap('完成这一组');
  await settled(() => s.past[plus(1)]?.d3?.sets.seated_cable_row?.length === 1, '记到今天');
  assert.equal(s.log.d2.sets.lat_pulldown.length, 1, '昨天的没动');
});

const down = on => ev(`(()=>{const f=globalThis.realFetch??=fetch;globalThis.fetch=${on}?(u,...a)=>String(u).includes('/api/gym/next')?Promise.reject(new TypeError('断网')):f(u,...a):f})()`);
it('隔天没记上的那一组：断网、前几天的没存上、今天没排，这几屏都写着，画出训练页还带着数字', async () => {
  const ready = async () => {
    await until(`document.querySelector('.exb')`);
    await has(MISSED, '.gy-err');
    assert.equal(await ev(`document.querySelector('.exb input').value`), '42', '数字还在');
    await reenter(() => {});
    assert.equal(await text('.gy-err'), '', '说过一次就收掉');
  };
  // 断网，读不到今天的计划
  await nextMorning(() => down(true));
  await has(MISSED, '.gy-err');
  assert.equal(await ev(`!!document.querySelector('.exb')`), false);
  await down(false);
  await ev(`void dispatchEvent(new HashChangeEvent('hashchange'))`); // 页面每分钟自己重试就是这一下
  await ready();
  // 前几天的没存上
  await nextMorning(async () => {
    s.fail = LOG;
    await tap('撤销上一组', '.exb');
    await kg(42);
  });
  await has('没保存成功', '.gy-off-train');
  await has(MISSED, '.gy-err');
  await tap('再试一次', '.gy-off-train');
  await has('没保存成功', '.gy-off-train');
  await has(MISSED, '.gy-err');
  await tap('先练今天的', '.gy-off-train');
  await ready();
  // 今天没排，自己选一天练
  let was;
  await nextMorning(() => { was = s.next; s.next = { ...was, day: null, kind: null, pairs: [] }; });
  await has('还想练？');
  await has(MISSED, '.gy-err');
  s.next = was;
  await ev(`document.querySelector('.gy-day').click()`);
  await ready();
});

it('过了零点点「换一天练」：第一次选的就算数；还在练的那节点当前这天不会被换掉', async () => {
  const pick = async n => {
    await tap('换一天练');
    await until(`document.querySelector('#scrim .gy-day')`);
    await ev(`document.querySelectorAll('#scrim .gy-day')[${n - 1}].click()`);
    await wait(500);
  };
  const asked = () => ev(`performance.getEntriesByType('resource').map(e=>e.name).filter(u=>u.includes('/api/gym/next')).at(-1).split('/api/gym/next')[1]`);
  for (const n of [3, 2]) { // 2 = 昨天排的就是这天，今天还想练它
    await page('A', { at: 'gym/train' });
    await clock(0, 23, 50);
    await reenter(() => {});
    await clock(1, 0, 5);
    await pick(n);
    assert.equal(await asked(), `?kind=d${n}`);
    assert.deepEqual([(await local()).day, (await local()).pick], [plus(1), `d${n}`]);
  }
  await page('A', { at: 'gym/train' });
  await clock(0, 23, 50);
  await reenter(() => {});
  await doSet();
  await settled(() => s.log.d2, '存上');
  await clock(1, 0, 5);
  await pick(2);
  await has('40×12', '.got');
});

it('今天没排、那一组也没再记，又过了一天：不再提它，数字也不带过去', async () => {
  let was;
  await nextMorning(() => { was = s.next; s.next = { ...was, day: null, kind: null, pairs: [] }; });
  await has(MISSED, '.gy-err');
  await clock(2, 8, 0);
  await reenter(() => { s.next = was; });
  await until(`document.querySelector('.exb')`);
  assert.deepEqual([await text('.gy-err'), await ev(`document.querySelector('.exb input').value`)], ['', '40']);
});
