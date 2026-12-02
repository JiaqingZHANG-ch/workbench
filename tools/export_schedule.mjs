// 用法：node export_schedule.mjs <两周日程表.html> <日程.json> [--days 7] [--today YYYY-MM-DD]
// 在假 document 里跑页面自己的 <script>，取它合并好的 D/T，按页面 renderDay 的规则出每天的行。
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

  if (!Object.keys(days).length) fail("这 " + nDays + " 天一天都没匹配上（页面里没有这些日期？），旧文件没动");

  const off = -new Date().getTimezoneOffset(), s = off < 0 ? "-" : "+";
  const tz = `${s}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
  const n = new Date();
  const updated = `${iso(n)}T${pad(n.getHours())}:${pad(n.getMinutes())}:${pad(n.getSeconds())}${tz}`;
  const tmp = out + ".tmp";
  fs.writeFileSync(tmp, JSON.stringify({ updated, days }, null, 1), "utf8");
  fs.renameSync(tmp, out);
  console.log(`export_schedule: ${Object.keys(days).length} 天 -> ${out}`);
} catch (e) {
  fail(String(e && e.stack || e));
}
