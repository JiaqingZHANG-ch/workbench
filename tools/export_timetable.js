// 在登录着的 webmail.unicaen.fr 页面里用 javascript_tool 跑：取「Emploi du temps」今天往后的课，
// 只留解析要的几行（不带老师名、描述），返回 .ics 文本。存成 data/school-timetable.ics 后
// `uv run python -m workbench.timetable import data/school-timetable.ics`。
const d = new Date(), ymd = x => `${x.getFullYear()}/${x.getMonth() + 1}/${x.getDate()}`;
const r = await fetch(`/home/~/Emploi%20du%20temps.ics?start=${ymd(d)}&end=${ymd(new Date(d.getFullYear() + 1, 7, 31))}`, {credentials: 'include'});
if (!r.ok) throw new Error(`导出失败 HTTP ${r.status}（多半是登录过期）`);
const keep = [];
let inEv = false;
for (const l of (await r.text()).replace(/\r?\n[ \t]/g, '').split(/\r?\n/)) {
  if (l === 'BEGIN:VEVENT') inEv = true;
  if (inEv && /^(BEGIN:VEVENT|END:VEVENT|SUMMARY|LOCATION|DTSTART|DTEND|STATUS|RRULE)[;:]/.test(l + ':')) keep.push(l);
  if (l === 'END:VEVENT') inEv = false;
}
'BEGIN:VCALENDAR\n' + keep.join('\n') + '\nEND:VCALENDAR'
