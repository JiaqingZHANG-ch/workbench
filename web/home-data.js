// 主页每个接口用得到哪些字段（只有这些会存进本机浏览器），和上次的内容隔了天、跨了周还作不作数。不碰 DOM
import { ymd } from './plan.js';
import { findTop } from './radar.js';

// 雷达六个部位各算哪几块肌肉
export const PARTS = [['胸', ['chest']], ['背', ['back']], ['肩', ['front_delts', 'side_delts', 'rear_delts']], ['手臂', ['biceps', 'brachialis', 'forearms', 'triceps']],
  ['腹', ['abs', 'obliques']], ['腿', ['quads', 'hamstrings', 'glutes', 'calves']]];

const pick = (x, keys) => x && Object.fromEntries(keys.split(' ').filter(k => x[k] !== undefined).map(k => [k, x[k]]));
const news = d => d && { week: d.week, news: d.news && { error: d.news.error, items: d.news.items?.map(x => pick(x, 'title date what why meaning sources')) } };
const list = x => { if (!Array.isArray(x)) throw new Error('不是一张单子'); return x; };
const SLIM = {
  '/api/today': d => ({ rows: list(d.rows), error: d.error }),
  '/api/log': xs => list(xs).filter(x => x.kind === 'done').map(x => pick(x, 'kind day start title')),
  '/api/week': d => ({ days: d.days.map(x => pick(x, 'date head note rows')) }),
  '/api/route': d => (d.error ? { error: d.error } : {
    ...pick(d, 'week stuck total done core_total core_done'), next: pick(d.next, 'week title min href'), code: pick(d.code, 'passed total'),
    weeks: d.weeks.map(x => pick(x, 'n short goal optional done total')), steps: d.steps.map(x => pick(x, 'kind id week done')),
    feedback: d.feedback && { ...pick(d.feedback, 'ahead passed peeked'), hard: d.feedback.hard?.map(x => pick(x, 'title')) },
  }),
  '/api/weekly': d => ({ state: d.state, error: d.error, data: news(d.data), previous: news(d.previous) }),
  '/api/progress': d => ({ gym: (d.gym || []).map(x => ({ n: x.n })) }),
  '/api/gym/next': d => ({ ...pick(d, 'day open kind title'), days: d.days?.map(x => pick(x, 'kind name')), week: pick(d.week, 'done n'), coach: d.coach && { mode: d.coach.mode, acute: !!d.coach.acute, cardio_min: d.coach.cardio_min } }),
  '/api/gym/volume': d => pick(d, PARTS.flatMap(p => p[1]).join(' ')),
  // 体重本身不留：只留一共要减多少（lo–hi）、已经减了多少
  '/api/body': d => ({ goal: d.goal && { lo: d.goal.start_kg - d.goal.target_hi, hi: d.goal.start_kg - d.goal.target_lo }, lost: d.lost, progress: d.progress, rings: d.rings && { water: pick(d.rings.water, 'value target') } }),
  '/api/french/stats': d => ({ stats: { ...pick(d.stats, 'rate7 rate7_prev'), rules: d.stats.rules.map(x => pick(x, 'fr total')) }, daily: d.daily?.map(x => pick(x, 'date fautes')) }),
  '/api/french/today': d => ({ cards: { length: d.cards.length }, ...pick(d, 'done minutes spoke') }),
  '/api/review': xs => list(xs).map(x => pick(x, 'name done total days_left')),
  '/api/review/weights': xs => list(xs).map(x => pick(x, 'name code weight')),
  '/api/radar/domains': d => { // 只有头条那条要画出来，别的只数条数
    const top = findTop(d)?.item;
    return { top: d.top, stale: d.stale, domains: d.domains.map(x => ({ ...pick(x, 'id name'), items: x.items.map(i => (i === top ? pick(i, 'id title one_liner desc source score metric handle author_name cover_kind cover_url cover_w cover_h avatar_url') : {})) })) };
  },
};
// 内容不对的回答：画的时候会抛错，那张卡写「读不到」
export const BAD = Object.freeze({});
export const slim = (url, data) => { if (data == null) return null; try { return SLIM[url](data); } catch { return BAD; } };

// 存进本机的那份：备注只在弹窗里用、现读现用，不留
export const bare = (url, data) => (url === '/api/week' ? { ...data, days: data.days.map(({ note, ...x }) => x) } : data);

// day 那天的内容，今天（now）还能不能显示；不能就是 null
const DAILY = ['/api/today', '/api/log', '/api/week', '/api/gym/next', '/api/french/today', '/api/radar/domains'], WEEKLY = ['/api/route', '/api/weekly'];
const monday = s => { const d = new Date(s + 'T12:00'); d.setDate(d.getDate() - (d.getDay() + 6) % 7); return ymd(d); };
export function valid(url, data, day, now) {
  if (data == null || day === now) return data;
  if (DAILY.includes(url) || WEEKLY.includes(url) && monday(day) !== monday(now)) return null;
  if (url === '/api/body') return { ...data, rings: null }; // 喝水是当天的
  if (url === '/api/review') return data.map(({ days_left, ...x }) => x); // 「还有 N 天」会过期
  return data;
}
