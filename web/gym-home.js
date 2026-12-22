// 主页健身卡的「下一次」：练哪天、练什么都听 /api/gym/next（教练改过的也在里面），和健身页同一个来源；日程只用来取那天几点。
// 休息、有氧、先别练的说法和 pages/gym-coach.js 的 restTitle 一样（那边连着整个训练页，主页不为一句话加载它）
export function nextGym(nx, days, today) {
  if (!nx?.day) return null; // 这周练完了、没排、读不到
  const c = nx.coach, now = nx.day === today, date = `${nx.day.slice(8)}/${nx.day.slice(5, 7)}`;
  if (c && c.mode !== 'train') {
    const cardio = !c.acute && c.mode === 'cardio';
    return { tag: '', j: '', what: c.acute ? '今天先别练' : cardio ? '轻松有氧' : now ? '今天休息' : '下一次休息', when: date, ...(cardio && c.cardio_min ? { min: c.cardio_min } : {}) };
  }
  const at = days?.find(d => d.date === nx.day)?.rows?.find(r => /^健身/.test(r[2]))?.[0];
  return { tag: nx.open ? '今天在练' : '下一次', j: 'J' + nx.kind[1], what: nx.days?.find(x => x.kind === nx.kind)?.name || nx.title, when: nx.open ? '' : date + (at ? ' ' + at : '') };
}
