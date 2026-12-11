// 用法：node export_schedule.mjs <两周日程表.html> <日程.json> [--days 7] [--today YYYY-MM-DD]
// 在假 document 里跑页面自己的 <script>，取它合并好的 D/T，按页面 renderDay 的规则出每天的行。
// 退出码：0 正常；1 失败、旧文件没动；2 写了但有警告（缺天、时间倒序、有课没出门），早晨排程要报给用户。
import fs from "node:fs";
import vm from "node:vm";

const args = process.argv.slice(2);
const opt = (name, dflt) => { const i = args.indexOf(name); return i < 0 ? dflt : args[i + 1]; };
const pos = args.filter((a, i) => !a.startsWith("--") && !args[i - 1]?.startsWith("--"));
const [src, out] = pos;
const nDays = Number(opt("--days", "7"));
const pad = n => String(n).padStart(2, "0");
const iso = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function fail(msg) { console.error("export_schedule: " + msg); process.exit(1); }

try {
  if (!src || !out) fail("需要 <html> <json> 两个路径");
  if (!Number.isInteger(nDays) || nDays < 1) fail("--days 要是 ≥1 的整数");
  const html = fs.readFileSync(src, "utf8");
  const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
  if (scripts.length !== 1) fail(`应该有 1 个 <script>，找到 ${scripts.length} 个`);

  // 任何属性都返回自己、可调用：吞掉渲染代码对 DOM 的所有操作
  const fake = new Proxy(function () {}, {
    get: (_, k) => (k === Symbol.iterator ? () => [][Symbol.iterator]() : k === Symbol.toPrimitive ? () => "" : fake),
    apply: () => fake, construct: () => fake, set: () => true,
  });
  const ctx = vm.createContext({ document: fake, window: fake, localStorage: fake, navigator: fake, getSelection: fake });
  vm.runInContext(scripts[0][1] + "\n;globalThis.__x = {Y, T, D};", ctx);
  const { Y, T, D } = ctx.__x;

  const start = opt("--today", null) ? new Date(opt("--today") + "T00:00:00") : new Date();
  start.setHours(0, 0, 0, 0);
  const days = {};
  for (let i = 0; i < nDays; i++) {
    const dt = new Date(start); dt.setDate(dt.getDate() + i);
    const x = D.find(e => e.d === `${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}`);
    if (!x) continue;
    const rows = [];
    for (const r of x.rows || T[x.t]) {
      let [a, b, label, kind, slot] = r;
      const p = slot && x[slot];
      if (p) {
        if (kind === "class" && !/上课/.test(p.h)) kind = "proj";
        label = p.h;
      } else if (label === null) continue;
      else if (kind === "class" && x.cls && a === "08:30") label = x.cls;
      rows.push([a, b || "", label, kind]);
    }
    days[iso(dt)] = { head: x.head || "", note: x.note || "", rows };
  }

  const warn = [];
  for (let i = 0; i < nDays; i++) {
    const dt = new Date(start); dt.setDate(dt.getDate() + i);
    const day = days[iso(dt)], md = iso(dt).slice(5);
    if (!day) { warn.push(`${md} 没有安排`); continue; }
    const starts = day.rows.map(r => r[0]);
    if (starts.some(t => !/^\d\d:\d\d$/.test(t))) warn.push(`${md} 有开始时间不是 HH:MM`);
    else if (starts.some((t, j) => j && t < starts[j - 1])) warn.push(`${md} 开始时间没按顺序`);
    // 只查有没有出门那一行，不查到站早晚：有课的早上坐 7:33 那班、晚几分钟是用户定的规则
    const cls = day.rows.find(r => r[3] === "class");
    if (cls && !day.rows.some(r => r[0] < cls[0] && /出门/.test(r[2]))) warn.push(`${md} 有课但课前没有出门那一行`);
  }

  if (!Object.keys(days).length) fail("这 " + nDays + " 天一天都没匹配上（页面里没有这些日期？），旧文件没动");

  const off = -new Date().getTimezoneOffset(), s = off < 0 ? "-" : "+";
  const tz = `${s}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
  const n = new Date();
  const updated = `${iso(n)}T${pad(n.getHours())}:${pad(n.getMinutes())}:${pad(n.getSeconds())}${tz}`;
  const tmp = out + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify({ updated, days }, null, 1), "utf8");
  fs.renameSync(tmp, out);
  console.log(`export_schedule: ${Object.keys(days).length} 天 -> ${out}`);
  if (warn.length) { console.error("export_schedule: 警告 " + warn.join("；")); process.exitCode = 2; }
} catch (e) {
  fail(String(e && e.stack || e));
}
