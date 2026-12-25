// 主页（今天）和本周计划共用：读完成记录、打勾、改日程、弹窗里的「去做」链接和健身动作单
import { el, getJson, postJson } from './ui.js';
import { goLinks } from './golinks.js';

export const ymd = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
export const load = (url, opt) => getJson(url, opt).catch(() => null);

// 写接口：失败就抛出带原因的错，弹层里显示
export async function post(url, body) {
  const r = await postJson(url, body).catch(() => null);
  if (!r) throw new Error('连不上工作台，稍后再试');
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || '没改成，稍后再试');
}

// 上次的内容：存本机浏览器，一个接口一份，带时间和日期（day 用发请求那一刻的）。坏了、放不下都当没有。
// 存的格式变了就把版本号加一：别的版本的存货一打开就清掉
const KEPT = 'wb_last:', KEEP = KEPT + '2:';
try { for (const k of Object.keys(localStorage)) if (k.startsWith(KEPT) && !k.startsWith(KEEP)) localStorage.removeItem(k); } catch { /* 存不了就算了 */ }
export function drop(url) { try { localStorage.removeItem(KEEP + url); } catch { /* 存不了就算了 */ } }
export function keep(url, data, day) {
  try { localStorage.setItem(KEEP + url, JSON.stringify({ at: Date.now(), day, data })); } catch { drop(url); }
}
export function last(url) {
  try { const x = JSON.parse(localStorage.getItem(KEEP + url)); return x?.day && x.data != null ? x : null; } catch { return null; }
}

export const doneSet = rows => new Set(rows.filter(r => r.kind === 'done').map(r => `${r.day}|${r.start}|${r.title}`));
// 这一周的完成记录：rows 原样（今天做了什么要用），done 是 day|start|title 的集合（日程格子打勾用）
export async function loadLog(week) {
  const rows = await load(`/api/log?start=${week.days[0].date}&end=${week.days[6].date}`);
  return rows && { rows, done: doneSet(rows) };
}

// 健身那行的动作单：和「开始训练」页同一份（/api/gym/next）；它排的不是这一天就照实说
async function gymDetail(day) {
  const g = await load('/api/gym/next');
  if (!g) return [el('p', '动作单没读到，点「开始训练」看', { className: 'dim' })];
  if (g.day !== day.date || !g.pairs.length) return [el('p', '这天的动作单到时候再排（看前面几次练没练），点「开始训练」看当天的', { className: 'dim' })];
  const one = x => `${x.zh} ${x.sets} 组 × ${x.rep_low}–${x.rep_high} 次 · 留 ${x.rir} 次力气` + (x.weight == null ? ' · 第一次先试出重量' : ` · ${x.weight} kg`);
  const ol = el('ol', null, { className: 'steps' });
  // 热身是几步（各有要领和视频，在「开始训练」页看）；五分化里有的组只有一个动作（b 为空）
  ol.append(el('li', '热身：' + g.warmup.map(w => w.name).join(' → ')),
    ...g.pairs.map((p, i) => el('li', p.b ? `超级组 ${i + 1}：${one(p.a)}；${one(p.b)}` : `第 ${i + 1} 组：${one(p.a)}`)));
  return [el('span', `动作单 · ${g.title}${g.deload ? ' · 减量周' : ''}`, { className: 'lbl' }), ol,
    el('span', '怎么算做完', { className: 'lbl' }), el('p', `${g.pairs.length} 组动作每组都在「开始训练」页记下重量和次数并保存`)];
}

// after：写完之后重读（日程、完成记录）并重画。主页自己排写的先后，给 write 代替它；marked：打勾记上了，重读之前先改画面
export function kit({ getWeek, weights, after, write = async job => { await job(); await after(); }, marked = () => {} }) {
  const setDone = (day, row, on, note) => write(async () => {
    await post('/api/log/done', { day: day.date, start: row[0], title: row[2], done: on, note });
    marked(day, row, on);
  });
  const onEdit = op => write(() => post('/api/schedule/edit', op));
  const onMove = (d, row, to, s, e) => onEdit({ op: 'move', day: d.date, start: row[0], title: row[2], to_day: to, to_start: s, to_end: row[1] ? e : '' });
  const links = row => goLinks(row, { weights });
  // more(day,row)：弹窗打开后再补的详解（异步），没有就 null
  const more = (day, row) => goLinks(row).some(g => g.href === '#/gym/train') ? gymDetail(day) : null;
  const actions = () => ({ onDone: setDone, onEdit, days: getWeek().days.map(d => d.date), links, more });
  return { setDone, onEdit, onMove, actions };
}
