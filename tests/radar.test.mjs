import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as radar from '../web/radar.js';

const { escHtml, usableAvatar, itemInitial, coverTheme, readerNav, boardFirstDayState, streakLabel, rankBadge, itemUrl, itemStateUrl, updatedLabel } = radar;

const M = '/api/radar/media/';
const gh = (cover_w, cover_h, more = {}) => ({ source: 'github', title: 'o/r', cover_kind: 'readme', cover_url: `${M}a.jpg`, avatar_url: `${M}av.jpg`, cover_w, cover_h, ...more });

test('封面分类：横图铺满，方图竖图放旁边不裁，超宽图完整放下', () => {
  const fit = (w, h, more) => radar.coverLayout(gh(w, h, more)).fit;
  // 真实数据里的尺寸
  for (const [w, h] of [[1280, 640], [2400, 1350], [1560, 1150], [800, 594], [2172, 724]]) assert.equal(fit(w, h), 'fill', `${w}×${h}`);
  for (const [w, h] of [[1024, 1024], [512, 512], [1125, 2000], [717, 561]]) assert.equal(fit(w, h), 'side', `${w}×${h}`);
  for (const [w, h] of [[816, 197], [1600, 440], [2560, 640]]) assert.equal(fit(w, h), 'wide', `${w}×${h}`);
  // 边界：1.3 和 3.2 都算横图
  assert.equal(fit(1300, 1000), 'fill');
  assert.equal(fit(3200, 1000), 'fill');
  assert.equal(fit(3201, 1000), 'wide');
  assert.equal(fit(1299, 1000), 'side');
  assert.deepEqual(radar.coverLayout(gh(1280, 640)), { fit: 'fill', url: `${M}a.jpg`, avatar: false, w: 1280, h: 640 });
});

test('封面分类：readme、social、tweet_media 三种大图都铺满，别的类型不当大图', () => {
  for (const cover_kind of ['readme', 'social', 'tweet_media']) {
    assert.deepEqual(radar.coverLayout(gh(1280, 640, { cover_kind })), { fit: 'fill', url: `${M}a.jpg`, avatar: false, w: 1280, h: 640 }, cover_kind);
  }
  assert.equal(radar.coverLayout(gh(1280, 640, { cover_kind: 'other' })).url, `${M}av.jpg`);
});

test('封面分类：头像不铺满；没尺寸的图按不裁处理；没图只排版', () => {
  const av = radar.coverLayout(gh(200, 200, { cover_kind: 'avatar', cover_url: `${M}av2.jpg`, avatar_url: null }));
  assert.equal(av.fit, 'side');
  assert.equal(av.avatar, true);
  assert.equal(av.url, `${M}av2.jpg`);
  // 横的头像也还是头像
  assert.equal(radar.coverLayout(gh(400, 200, { cover_kind: 'avatar' })).fit, 'side');
  assert.equal(radar.coverLayout(gh(null, null)).fit, 'wide');
  assert.deepEqual(radar.coverLayout(gh(null, null, { cover_kind: 'none', cover_url: null })), { fit: 'side', url: `${M}av.jpg`, avatar: true, w: null, h: null });
  assert.deepEqual(radar.coverLayout({ source: 'x', title: 't', cover_kind: 'none', cover_url: null, avatar_url: null }), { fit: 'none', url: '', avatar: false, w: null, h: null });
  assert.equal(radar.coverLayout(null).fit, 'none');
});

test('总览头条的横图：1181 宽以上放右边；更窄时裁掉不超过 15% 才铺满', () => {
  const fit = (w, h, box) => radar.coverLayout(gh(w, h), { box }).fit;
  // 电脑：框再合适也放右边
  assert.equal(fit(2400, 1350, { vw: 1181, w: 356, h: 200 }), 'side');
  assert.equal(fit(1560, 1150, { vw: 1440, w: 648, h: 148 }), 'side');
  // 手机：头条框约 2:1
  const phone = { vw: 390, w: 360, h: 176 };
  assert.equal(fit(1280, 640, phone), 'fill');
  assert.equal(fit(1560, 1150, phone), 'side');
  // 边界：裁左右、裁上下都算
  const sq = { vw: 390, w: 200, h: 100 };
  assert.equal(fit(1700, 1000, sq), 'fill');
  assert.equal(fit(1690, 1000, sq), 'side');
  assert.equal(fit(2350, 1000, sq), 'fill');
  assert.equal(fit(2360, 1000, sq), 'side');
  // 方图、超宽图、头像不受影响
  assert.equal(fit(512, 512, phone), 'side');
  assert.equal(fit(2560, 640, { vw: 1440, w: 648, h: 148 }), 'wide');
});

test('缩略图优先放头像，没头像才放封面，再没有放首字母', () => {
  const th = it => radar.coverHtml(it, { size: 'th' });
  const it = gh(2400, 1350);
  assert.match(th(it), /data-av/);
  assert.match(th(it), /src="[^"]*av\.jpg"/);
  assert.match(radar.coverHtml(it), /src="[^"]*\/a\.jpg"/, '大图位置照旧放封面');
  // 头像坏了退到封面，封面也坏了退到首字母
  const noAv = radar.withoutImage(it, it.avatar_url);
  assert.match(th(noAv), /src="[^"]*\/a\.jpg"/);
  assert.match(th(radar.withoutImage(noAv, it.cover_url)), /<b class="r-cov-init" aria-hidden="true">/);
});

test('封面只认本机 /api/radar/media/ 地址', () => {
  for (const cover_url of ['https://example.com/x.png', 'http://example.com/x.png', 'javascript:alert(1)', '/static/x.png', `${M}../etc.png`]) {
    assert.equal(radar.coverLayout(gh(1280, 640, { cover_url, avatar_url: null })).fit, 'none', cover_url);
  }
});

test('头像解析、首字母兜底、排版封面纹理', () => {
  assert.equal(usableAvatar({ avatar_url: `${M}av.jpg` }), `${M}av.jpg`);
  assert.equal(usableAvatar({ avatar_url: null, cover_kind: 'avatar', cover_url: `${M}av2.jpg` }), `${M}av2.jpg`);
  assert.equal(usableAvatar({ avatar_url: 'https://pbs.twimg.com/a.jpg' }), '');
  assert.equal(usableAvatar({ avatar_url: 'javascript:alert(1)' }), '');
  assert.equal(itemInitial({ source: 'github', title: 'Leonxlnx/cinetic' }), 'C');
  assert.equal(itemInitial({ source: 'x', author_name: 'OpenAI', handle: '@OpenAI' }), 'O');
  // 按 id 确定性计算，且不同 id 有变化
  const t1 = coverTheme('gh:Leonxlnx/cinetic');
  assert.deepEqual(t1, coverTheme('gh:Leonxlnx/cinetic'));
  assert.ok(t1.angle >= 100 && t1.angle <= 260);
  assert.ok(t1.pattern === 'dots' || t1.pattern === 'grid');
  const uniq = new Set(['o/a', 'o/b', 'p/c', 'q/dd', 'r/eee', 's/f', 't/g', 'u/h', 'v/i', 'w/j'].map(x => `${coverTheme(x).angle}-${coverTheme(x).pattern}`));
  assert.ok(uniq.size >= 4);
});

test('数字标签按 metric.kind 写，估的数前面加「约」', () => {
  const tag = metric => radar.metricTag({ metric });
  assert.deepEqual(tag({ kind: 'stars_week', value: 1369, estimated: false }), { value: '+1,369', label: '本周涨星' });
  assert.deepEqual(tag({ kind: 'stars_week', value: 2722, estimated: true }), { value: '约 +2,722', label: '本周涨星' });
  assert.deepEqual(tag({ kind: 'stars_today', value: 57 }), { value: '+57', label: '今日涨星' });
  assert.deepEqual(tag({ kind: 'likes', value: 47764, estimated: false }), { value: '4.8万', label: 'X 点赞' });
  assert.deepEqual(tag({ kind: 'stars_week', value: 19558, estimated: true }), { value: '约 +2万', label: '本周涨星' });
  assert.deepEqual(tag({ kind: 'stars_week', value: 15945 }), { value: '+1.6万', label: '本周涨星' });
});

test('数字缺失时显示 —，不显示 +0、NaN 或 undefined', () => {
  assert.deepEqual(radar.metricTag({ source: 'github', metric: null }), { value: '—', label: '涨星' });
  assert.deepEqual(radar.metricTag({ source: 'x', metric: {} }), { value: '—', label: 'X 点赞' });
  assert.deepEqual(radar.metricTag({ source: 'github', metric: { kind: 'stars_week', value: null, estimated: true } }), { value: '—', label: '本周涨星' });
  assert.deepEqual(radar.metricTag({ source: 'github', metric: { kind: 'stars_week', value: 0 } }), { value: '+0', label: '本周涨星' });
});

test('有中文：one_liner 当主文案，desc 当副标题', () => {
  const it = { source: 'github', title: 'o/r', one_liner: '把AI知识打成可验真的本地镜像', desc: 'The open framework AI agents use' };
  assert.deepEqual(radar.itemCopy(it), { primary: '把AI知识打成可验真的本地镜像', subtitle: 'The open framework AI agents use', missingZh: false });
  assert.deepEqual(radar.itemCopy({ ...it, desc: null }), { primary: '把AI知识打成可验真的本地镜像', subtitle: '', missingZh: false });
});

test('没有中文：主文案用原标题，下面放 desc，标「中文待补」', () => {
  assert.deepEqual(
    radar.itemCopy({ source: 'github', title: 'jub0t/Concat', one_liner: null, desc: 'The open-source CapCut alternative' }),
    { primary: 'jub0t/Concat', subtitle: 'The open-source CapCut alternative', missingZh: true },
  );
  assert.deepEqual(
    radar.itemCopy({ source: 'github', title: 'o/r', one_liner: '   ', desc: null }),
    { primary: 'o/r', subtitle: '', missingZh: true },
  );
});

test('没有中文的 X 帖：标题就是正文开头时不写两遍', () => {
  const desc = 'Google and others are all now shipping\nfantastic models at an ever increasing pace.';
  const cut = 'Google and others are all now shipping fantastic mod';
  const primary = title => {
    const { primary, ...rest } = radar.itemCopy({ source: 'x', title, one_liner: null, desc });
    assert.deepEqual(rest, { subtitle: '', missingZh: true });
    return primary;
  };
  assert.equal(primary(cut), `${cut}…`, '后端硬切的补省略号');
  assert.equal(primary('Google and others '), 'Google and others…');
  for (const title of [`${cut}…`, `${cut}...`, desc.replace('\n', ' ')]) assert.equal(primary(title), title, '已有省略号或本来就完整的不加');
  assert.equal(radar.itemCopy({ source: 'x', title: '另起的标题', one_liner: null, desc }).primary, '另起的标题');
  assert.equal(radar.itemCopy({ source: 'github', title: 'o/r', one_liner: null, desc: 'o/r is a tool' }).primary, 'o/r', '仓库名不加');
  assert.equal(radar.itemCopy({ source: 'x', title: '另起的标题', one_liner: null, desc }).subtitle, desc);
});

test('阅读层的原文：只比标题多了换行就不再写一遍，更长才写，换行留着', () => {
  const x = { source: 'x', one_liner: null };
  assert.equal(radar.originalText({ ...x, title: '第一行 第二行', desc: '第一行\n\n第二行' }), '');
  assert.equal(radar.originalText({ ...x, title: '第一行', desc: '第一行\n第二行' }), '第一行\n第二行');
  assert.equal(radar.originalText({ ...x, title: '第一行 第二行', one_liner: '中文', desc: '第一行\n第二行' }), '第一行\n第二行');
  assert.equal(radar.originalText({ ...x, title: '标题', desc: null }), '');
});

test('没有中文、标题也空：主文案用正文，不留空白', () => {
  for (const title of ['', '   ', null, undefined]) {
    assert.deepEqual(radar.itemCopy({ source: 'x', title, one_liner: null, desc: '正文第一句' }), { primary: '正文第一句', subtitle: '', missingZh: true });
  }
});

test('领域简称和图标：7 个 id 都有，认不出的用接口的名字', () => {
  const ids = ['ai_product', 'creator', 'learning', 'pkm', 'workbench', 'ui_design', 'quant'];
  assert.deepEqual(ids.map(id => radar.domainShort({ id, name: 'x' })), ['AI', '自媒体', '学习', '知识', '工程', 'UI', '量化']);
  for (const id of ids) assert.match(radar.domainIcon(id), /^<svg [^>]*aria-hidden="true"[^>]*><.+<\/svg>$/);
  assert.equal(radar.domainShort({ id: 'new_one', name: '新领域' }), '新领域');
  assert.match(radar.domainIcon('new_one'), /^<svg /);
  assert.match(radar.domainIcon('constructor'), /^<svg [^>]*><circle/);
});

test('领域说明：0 条只写一遍「今天没有够格的」，note 为空才用它兜底', () => {
  assert.equal(radar.domainNote({ items: [], note: '今天没有够格的' }), '今天没有够格的');
  assert.equal(radar.domainNote({ items: [], note: 'X 抓取失败；今天没有够格的' }), 'X 抓取失败；今天没有够格的');
  assert.equal(radar.domainNote({ items: [], note: null }), '今天没有够格的');
  assert.equal(radar.domainNote({ items: [{}], note: '今天够格的只有 1 条' }), '今天够格的只有 1 条');
  assert.equal(radar.domainNote({ items: [{}], note: null }), '');
});

test('接口的 top 只有领域和 id，要到领域里找那一条', () => {
  const domains = [{ id: 'a', items: [{ id: '1' }] }, { id: 'b', items: [{ id: '1' }, { id: '2' }] }];
  assert.deepEqual(radar.findTop({ top: { domain: 'b', id: '2' }, domains }), { domain: domains[1], item: { id: '2' } });
  assert.equal(radar.findTop({ top: { domain: 'b', id: '1' }, domains }).domain.id, 'b');
  assert.equal(radar.findTop(null), null);
});

test('top 对不上：用热度最高的一条顶上，同分取接口里靠前的；一条都没有才算空', () => {
  const domains = [
    { id: 'a', items: [{ id: '1', score: null }, { id: '2', score: 80 }] },
    { id: 'b', items: [] },
    { id: 'c', items: [{ id: '3', score: 95 }, { id: '4', score: 95 }] },
  ];
  for (const top of [null, undefined, { domain: 'a', id: '9' }, { domain: 'none', id: '1' }]) {
    const got = radar.findTop({ top, domains });
    assert.equal(got.item.id, '3');
    assert.equal(got.domain.id, 'c');
  }
  assert.equal(radar.findTop({ top: null, domains: [{ id: 'a', items: [{ id: '1' }, { id: '2' }] }] }).item.id, '1', '都没有热度时取第一条');
  assert.equal(radar.findTop({ top: { domain: 'b', id: '1' }, domains: [domains[1]] }), null);
});

test('接口内容查一次：domains 不是数组、某个领域没有 items 都算读不到', () => {
  assert.equal(radar.domainsOk({ domains: [{ items: [] }, { items: [{}] }] }), true);
  for (const bad of [null, undefined, {}, [], { domains: null }, { domains: {} }, { domains: [null] }, { domains: [{ items: [] }, {}] }, { domains: [{ items: null }] }]) {
    assert.equal(radar.domainsOk(bad), false, JSON.stringify(bad));
  }
});

test('连着上榜 ≥2 天才写「还在涨 · 第 N 天」', () => {
  assert.equal(streakLabel(5), '还在涨 · 第 5 天');
  assert.equal(streakLabel(2), '还在涨 · 第 2 天');
  for (const d of [1, 0, null, undefined]) assert.equal(streakLabel(d), '');
});

test('首日整区 rank_prev 全为 null 时不出「新」，有一条非 null 照旧规则', () => {
  const day1 = [{ rank: 1, rank_prev: null }, { rank: 2, rank_prev: null }];
  assert.equal(boardFirstDayState(day1), true);
  assert.equal(rankBadge(day1[0], { hideNew: true }), null);
  const day2 = [{ rank: 1, rank_prev: null }, { rank: 2, rank_prev: 4 }];
  assert.equal(boardFirstDayState(day2), false);
  assert.deepEqual(rankBadge(day2[0]), { kind: 'new', text: '新上榜', label: '新上榜' });
  assert.equal(boardFirstDayState([]), false);
});

test('阅读层上一条/下一条：首条无上一条、末条无下一条、换榜按新榜顺序走', () => {
  const daily = [
    { id: 'gh:a/1', title: 'a/1' },
    { id: 'gh:a/2', title: 'a/2' },
    { id: 'gh:a/3', title: 'a/3' },
  ];
  const weekly = [
    { id: 'gh:w/1', title: 'w/1' },
    { id: 'gh:a/2', title: 'a/2' },
  ];

  const first = readerNav(daily, 'gh:a/1');
  assert.equal(first.index, 0);
  assert.equal(first.prev, null);
  assert.equal(first.next?.id, 'gh:a/2');
  assert.equal(first.posText, '第 1 / 3 条');

  const mid = readerNav(daily, 'gh:a/2');
  assert.equal(mid.index, 1);
  assert.equal(mid.prev?.id, 'gh:a/1');
  assert.equal(mid.next?.id, 'gh:a/3');
  assert.equal(mid.posText, '第 2 / 3 条');

  const last = readerNav(daily, 'gh:a/3');
  assert.equal(last.index, 2);
  assert.equal(last.prev?.id, 'gh:a/2');
  assert.equal(last.next, null);
  assert.equal(last.posText, '第 3 / 3 条');

  // 切换到本周榜后，同一条目 gh:a/2 按新榜顺序走（第 2 / 2 条，无下一条）
  const onWeekly = readerNav(weekly, 'gh:a/2');
  assert.equal(onWeekly.index, 1);
  assert.equal(onWeekly.prev?.id, 'gh:w/1');
  assert.equal(onWeekly.next, null);
  assert.equal(onWeekly.posText, '第 2 / 2 条');
});

test('翻条只在本领域里走：一个领域的最后一条没有下一条，第一条没有上一条', () => {
  const data = { domains: [{ id: 'a', items: [{ id: '1' }, { id: '2' }] }, { id: 'b', items: [] }, { id: 'c', items: [{ id: '3' }] }] };
  const last = radar.navIn(data, '2');
  assert.equal(last.domain.id, 'a');
  assert.equal(last.prev.id, '1');
  assert.equal(last.next, null);
  assert.equal(last.posText, '第 2 / 2 条');
  const only = radar.navIn(data, '3');
  assert.deepEqual([only.domain.id, only.current.id, only.prev, only.next], ['c', '3', null, null]);
  assert.deepEqual([radar.navIn(data, '9').domain, radar.navIn(data, '9').current, radar.navIn(null, '1').current], [null, null, null]);
});

test('rank_prev null 出「新上榜」，名次变化出 ↑n / ↓n，持平不出签', () => {
  assert.deepEqual(rankBadge({ rank: 1, rank_prev: null }), { kind: 'new', text: '新上榜', label: '新上榜' });
  assert.deepEqual(rankBadge({ rank: 3, rank_prev: 5 }), { kind: 'up', text: '↑2', label: '上升 2 名' });
  assert.deepEqual(rankBadge({ rank: 4, rank_prev: 1 }), { kind: 'down', text: '↓3', label: '下降 3 名' });
  assert.equal(rankBadge({ rank: 2, rank_prev: 2 }), null);
});

test('转义函数把 <script>、"、& 转成实体', () => {
  assert.equal(
    escHtml('<script>alert("x" & \'y\')</script>'),
    '&lt;script&gt;alert(&quot;x&quot; &amp; &#39;y&#39;)&lt;/script&gt;',
  );
  assert.equal(escHtml(null), '');
  assert.equal(escHtml(123), '123');
});

test('外链只放行 http 和 https', () => {
  for (const u of ['https://example.com/a?b=1', 'http://example.com', 'HTTPS://EXAMPLE.COM/']) assert.equal(radar.safeUrl(u), u);
  for (const u of ['javascript:alert(1)', 'JavaScript:alert(1)//https://a.b', ' https://example.com', 'data:text/html,<b>x</b>', '//example.com', '/api/x', 'ftp://a.b', '', null, undefined, 1, {}]) {
    assert.equal(radar.safeUrl(u), '', String(u));
  }
});

// 页面真正拼出来的 HTML：7 个领域里各种卡（头条、列表行、单条卡、大卡、大图卡）都走一遍
const EVIL = '<img src=x onerror="alert(1)">';
const page = item => {
  const items = [1, 2, 3].map(rank => ({ id: `gh:o/${rank}`, source: 'github', title: 'o/r', desc: null, one_liner: null, rank, rank_prev: null, score: 90, metric: { kind: 'stars_week', value: 5 }, ...item }));
  const domains = [{ id: 'ai_product', name: '领域一', items, note: null }, { id: 'x', name: '领域二', items: items.slice(0, 1), note: null }, { id: 'y', name: '领域三', items: [], note: null }];
  return { overview: radar.overviewHtml(domains), domain: radar.domainPageHtml(domains, domains[0]), empty: radar.domainPageHtml(domains, domains[2]) };
};

// GitHub、X 分两块：读出每块的标题、条数、条目和名次（接口里故意 X 混在前面，页面仍要 GitHub 在前）
const splitDomain = (g, x) => {
  const mk = (source, n) => Array.from({ length: n }, (_, i) => ({
    id: `${source === 'x' ? 'x:' : 'gh:o/'}${i + 1}`, source, title: `${source} ${i + 1}`, one_liner: `${source} 第 ${i + 1}`,
    desc: null, rank: i + 1, rank_prev: null, score: 90, metric: { kind: source === 'x' ? 'likes' : 'stars_week', value: 5 },
  }));
  return { id: 'ai_product', name: '领域一', note: null, items: [...mk('x', x), ...mk('github', g)] };
};
const text = html => html.replace(/<svg.*?<\/svg>/g, '').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const readBlocks = html => html.split('<section ').slice(1).map(part => {
  const sec = part.split('</section>')[0];
  return {
    src: sec.match(/data-src="(\w+)"/)[1],
    head: text(sec.match(/<div class="r-src-hd">.*?<\/div>/s)[0]),
    items: sec.split('data-open="').slice(1).map(b => `${b.split('"')[0]} #${b.match(/#(\d)</)[1]}`),
  };
});
const GH = n => ({ src: 'github', head: n ? `GitHub ${n} 条` : 'GitHub 今天没有够好的', items: ['gh:o/1 #1', 'gh:o/2 #2', 'gh:o/3 #3'].slice(0, n) });
const X = n => ({ src: 'x', head: n ? `X ${n} 条` : 'X 今天没有够好的', items: ['x:1 #1', 'x:2 #2'].slice(0, n) });

for (const [g, x] of [[3, 2], [3, 0], [0, 2], [1, 0]]) {
  test(`分两块：GitHub ${g} 条 + X ${x} 条，条数、名次、翻页顺序都对得上`, () => {
    const d = splitDomain(g, x);
    for (const html of [radar.overviewHtml([d]), radar.domainPageHtml([d], d)]) {
      assert.deepEqual(readBlocks(html), [GH(g), X(x)]);
      assert.equal(html.split('data-open="').length - 1, g + x, '每一条都画出来，不重复');
      assert.doesNotMatch(html, /今天没有够格的/);
      // 从第一条一路点「下一条」，顺序就是页面顺序
      const onPage = html.split('data-open="').slice(1).map(b => b.split('"')[0]);
      const walked = [];
      for (let nav = radar.navIn({ domains: [d] }, onPage[0]); nav.current; nav = radar.navIn({ domains: [d] }, nav.next?.id)) {
        walked.push(nav.current.id);
        assert.equal(nav.posText, `第 ${walked.length} / ${g + x} 条`);
      }
      assert.deepEqual(walked, onPage);
    }
    assert.equal(radar.overviewHtml([d]).split('class="r-lead"').length - 1, 1, '一张卡只有一条头条');
    assert.equal(radar.domainPageHtml([d], d).split('class="r-dhero"').length - 1, 1);
  });
}

test('分两块：两边都是 0 条时沿用整张空状态，不分块', () => {
  const d = splitDomain(0, 0);
  const [ov, pg] = [radar.overviewHtml([d]), radar.domainPageHtml([d], d)];
  assert.match(ov, /class="r-dom is-zero"/);
  assert.match(pg, /class="r-empty-panel"/);
  for (const html of [ov, pg]) {
    assert.deepEqual(readBlocks(html), []);
    assert.equal(html.split('今天没有够格的').length - 1, 1);
    assert.doesNotMatch(html, /data-open|今天没有够好的/);
  }
});

test('阅读层用的名次：在自己那一块里算', () => {
  const d = splitDomain(3, 2);
  const at = id => { const { label, rank } = radar.spotIn(d, d.items.find(it => it.id === id)); return `${label} ${rank}`; };
  assert.deepEqual(['gh:o/1', 'gh:o/3', 'x:1', 'x:2'].map(at), ['GitHub 1', 'GitHub 3', 'X 1', 'X 2']);
  assert.equal(radar.spotIn(d, { id: 'gh:none' }), null);
  assert.equal(radar.spotIn(null, null), null);
});

test('主页前沿卡：头条照接口的 top，只有 GitHub 或只有 X 的领域也对；来源标记跟着那一条走', () => {
  const only = (id, g, x) => ({ ...splitDomain(g, x), id });
  const domains = [only('ai_product', 3, 2), only('quant', 3, 0), only('ui_design', 0, 2), only('pkm', 0, 0)];
  const see = (domain, id) => {
    const { domain: d, item } = radar.findTop({ top: { domain, id }, domains });
    return [d.id, item.id, radar.metricTag(item).label, radar.metricIcon(item) === radar.metricIcon({ source: 'x' })];
  };
  assert.deepEqual(see('ai_product', 'gh:o/1'), ['ai_product', 'gh:o/1', '本周涨星', false]); // 接口里它不在第一个
  assert.deepEqual(see('ai_product', 'x:1'), ['ai_product', 'x:1', 'X 点赞', true]);
  assert.deepEqual(see('quant', 'gh:o/1'), ['quant', 'gh:o/1', '本周涨星', false]);
  assert.deepEqual(see('ui_design', 'x:1'), ['ui_design', 'x:1', 'X 点赞', true]);
  assert.equal(radar.domainsOk({ domains }), true);
});

test('「新」签按块判断：X 推荐过就不再出现，整块都没有前一天名次，不满屏挂「新」', () => {
  const d = splitDomain(2, 2);
  d.items.find(it => it.id === 'gh:o/1').rank_prev = 1;
  const news = html => html.split('data-open="').slice(1).filter(b => b.includes('r-badge-new')).map(b => b.split('"')[0]);
  assert.deepEqual(news(radar.domainPageHtml([d], d)), ['gh:o/2']);
});

test('页面拼出来的 HTML：带 <img onerror> 的标题、简介、作者、理由都只当文字', () => {
  for (const source of ['github', 'x']) {
    for (const one_liner of [null, EVIL]) {
      const { overview, domain } = page({ source, one_liner, title: EVIL, desc: `另一段 ${EVIL}`, author_name: EVIL, handle: EVIL, pick_reason: EVIL });
      for (const html of [overview, domain]) {
        assert.doesNotMatch(html, /<img/);
        assert.match(html, /&lt;img src=x onerror=&quot;alert\(1\)&quot;&gt;/);
      }
    }
  }
});

test('没中文的条目每一条都写「中文待补」，有中文的一处都没有', () => {
  const count = html => html.split('<span class="r-miss-zh">中文待补</span>').length - 1;
  const none = page({ desc: 'An English intro' });
  assert.deepEqual([count(none.overview), count(none.domain)], [4, 3]);
  const some = page({ one_liner: '有中文' });
  assert.deepEqual([count(some.overview), count(some.domain)], [0, 0]);
  assert.match(none.empty, /今天没有够格的/);
});

test('id 含 / 时拼出的 URL 不编码（合同约定）', () => {
  assert.equal(itemUrl('gh:owner/repo'), '/api/radar/items/gh:owner/repo');
  assert.equal(itemStateUrl('gh:owner/repo'), '/api/radar/items/gh:owner/repo/state');
  assert.equal(itemUrl('x:2132999000000000001'), '/api/radar/items/x:2132999000000000001');
});

test('过期状态文案', () => {
  assert.deepEqual(updatedLabel({ as_of: '2026-12-20T08:30:00+01:00', stale: false }), {
    stale: false,
    text: '更新于 08:30',
  });
  assert.deepEqual(updatedLabel({ as_of: '2026-12-18T08:30:00+01:00', stale: true }), {
    stale: true,
    text: '数据过期 · 上次 08:30',
  });
  assert.deepEqual(updatedLabel({ as_of: null, stale: true }), {
    stale: true,
    text: '从没更新过',
  });
});

test('notemd.render({ wiki: false }) 把 ![[...]] 与 [[...]] 原样当纯文字，不生成本机 img 或 #/note 链，默认模式不受影响', async () => {
  class FakeEl {
    constructor(tag) {
      this.tagName = tag.toUpperCase();
      this.children = [];
      this.dataset = {};
      this.classList = { toggle() {}, add() {}, remove() {}, contains() { return false; } };
      this.style = {};
      this._text = '';
    }
    set textContent(v) { this._text = String(v ?? ''); this.children = []; }
    get textContent() { return this._text + this.children.map(c => (typeof c === 'string' ? c : c.textContent)).join(''); }
    append(...xs) { this.children.push(...xs); }
    prepend(...xs) { this.children.unshift(...xs); }
    querySelector() { return new FakeEl('b'); }
    setAttribute(k, v) { this[k] = v; }
    addEventListener() {}
    removeEventListener() {}
    dispatchEvent() {}
    getBoundingClientRect() { return { top: 0, bottom: 0, left: 0, right: 0, width: 0, height: 0 }; }
    close() {}
    showModal() {}
  }
  const prevDoc = globalThis.document;
  const prevWin = globalThis.window;
  const prevAdd = globalThis.addEventListener;
  const prevRem = globalThis.removeEventListener;
  const prevMM = globalThis.matchMedia;
  globalThis.window = globalThis;
  globalThis.document = {
    createElement: tag => new FakeEl(tag),
    getElementById: () => new FakeEl('div'),
    documentElement: { classList: { contains: () => false } },
  };
  globalThis.addEventListener = () => {};
  globalThis.removeEventListener = () => {};
  globalThis.matchMedia = () => ({ matches: false });

  try {
    const { render } = await import('../web/notemd.js');
    const md = [
      '![[secret.png]]',
      '',
      '行内嵌图 ![[other.png]] 和双链 [[内部笔记|别名]] 与 [外链](https://example.com) 及 [坏链](javascript:alert(1)) 与 <script>x</script>',
      '',
      '| 列 | 值 |',
      '|---|---|',
      '| 双链 | [[表格里]] ![[t.png]] |',
      '',
      '```python',
      'print("ok")',
      '```',
    ].join('\n');

    const walk = nodes => {
      const out = [];
      for (const n of nodes) {
        if (typeof n === 'string') continue;
        out.push(n);
        out.push(...walk(n.children));
      }
      return out;
    };

    const safeNodes = render(md, { wiki: false });
    const safeAll = walk(safeNodes);
    const safeImgs = safeAll.filter(n => n.tagName === 'IMG');
    const safeLinks = safeAll.filter(n => n.tagName === 'A');
    const safeText = safeNodes.map(n => n.textContent).join('\n');
    assert.equal(safeImgs.length, 0);
    assert.deepEqual(safeLinks.map(a => a.href), ['https://example.com']);
    assert.ok(safeText.includes('![[secret.png]]'));
    assert.ok(safeText.includes('![[other.png]]'));
    assert.ok(safeText.includes('[[内部笔记|别名]]'));
    assert.ok(safeText.includes('[[表格里]]'));
    assert.ok(safeAll.some(n => n.tagName === 'TABLE'));
    assert.ok(safeAll.some(n => n.tagName === 'PRE'));

    // 默认模式（其他页面）照旧支持嵌图与 wikilink
    const defNodes = render('![[pic.png]]\n\n[[复习笔记]]');
    const defAll = walk(defNodes);
    assert.ok(defAll.some(n => n.tagName === 'IMG' && String(n.src).includes('/api/note/file?p=pic.png')));
    assert.ok(defAll.some(n => n.tagName === 'A' && String(n.href).startsWith('#/note?n=')));
  } finally {
    globalThis.document = prevDoc;
    globalThis.window = prevWin;
    globalThis.addEventListener = prevAdd;
    globalThis.removeEventListener = prevRem;
    globalThis.matchMedia = prevMM;
  }
});

test('图坏了先去掉封面、再去掉头像，最后只剩排版和首字母', () => {
  const it = gh(1280, 640);
  const a = radar.withoutImage(it, it.cover_url);
  assert.equal(radar.coverLayout(a).url, it.avatar_url);
  const b = radar.withoutImage(a, a.avatar_url);
  assert.equal(radar.coverLayout(b).fit, 'none');
  assert.match(radar.coverHtml(b, { size: 'th' }), /r-cov-init/);
  assert.doesNotMatch(radar.coverHtml(b), /<img|null|undefined/);
});

test('封面里的后端文字都转义；X 帖写作者名', () => {
  const bad = radar.coverHtml(gh(null, null, { title: '<b>o</b>/<i>r</i>', cover_url: null, avatar_url: null }));
  assert.doesNotMatch(bad, /<b>o|<i>r/);
  const x = radar.coverHtml({ source: 'x', title: '帖子开头', author_name: 'A & B', handle: '@ab', cover_kind: 'none' });
  assert.match(x, /A &amp; B/);
  assert.doesNotMatch(x, /帖子开头/);
});

test('日期标签跨年：昨天照样叫昨天，更早的写上年份', () => {
  assert.equal(radar.dayLabel('2026-12-31', '2027-01-01'), '昨天');
  assert.equal(radar.dayLabel('2026-12-30', '2027-01-02'), '2026年12月30日');
  assert.equal(radar.dayLabel('2027-01-01', '2027-01-03'), '1月1日');
});
