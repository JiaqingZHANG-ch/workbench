// 知识球（学习页「下一步」卡，11-30 用户在三个候选里挑了「线团球」，样稿 docs/mockups/2026-11-30-sphere/a.html）：
// Canvas 2D 自己算 3D 投影，不用库。节点 = 路线里的步，学过的亮，没学的暗，当前一课有脉冲圈。
// 动效（11-30 用户要「一直在动、有设计感」）：主角是点火——进场时学过的点沿线团从北极一颗颗亮起来，之后新学的步单独亮一下；
// 常驻的是光点沿学过的那段线流向当前课、当前课往外扩波纹、亮点轻轻闪；鼠标停在球上自转放慢。
// 可拖动（带惯性）、点一下看是哪一课。看不见（切页、后台标签、滚出）就停帧；减少动态效果时全都不动，直接是点亮后的样子。
const TAU = Math.PI * 2;
const DIM = [185, 178, 168]; // 没学的点：暖灰，和轨道 #EEEAE4 一家
const LIT_EDGE = [139, 92, 246]; // 学过的连线：学习页紫 --ln-p

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a.toFixed(3)})`;

// 线团：整条路线按顺序绕成一根螺旋线（Saff–Kuijlaars 等距螺旋），第一步在北极；
// 相邻的步挨着（粗线 = 学习顺序），每个点再连到上一圈离它最近的点（细线，织成网）
export function spiral(n) {
  const pts = [];
  let phi = 0;
  for (let i = 0; i < n; i++) {
    const h = n > 1 ? -1 + 2 * i / (n - 1) : 0;
    if (i > 0 && i < n - 1) phi += 3.6 / Math.sqrt(n * (1 - h * h));
    const th = Math.acos(-h);
    pts.push([Math.sin(th) * Math.cos(phi), Math.cos(th), Math.sin(th) * Math.sin(phi)]);
  }
  const edges = [];
  for (let i = 1; i < n; i++) edges.push([i - 1, i, true]);
  for (let i = 4; i < n; i++) {
    let best = 0, bd = 9;
    for (let j = 0; j < i - 3; j++) {
      const d = (pts[i][0] - pts[j][0]) ** 2 + (pts[i][1] - pts[j][1]) ** 2 + (pts[i][2] - pts[j][2]) ** 2;
      if (d < bd) { bd = d; best = j; }
    }
    edges.push([best, i, false]);
  }
  return { pts, edges };
}

// nodes: [{p:[x,y,z] 单位球上, done, fresh(这次要点火), cur, color:'#rrggbb', group(同一周), label(球面上的小字), …}]；edges: [[i, j, strong]]，粗线按学习顺序首尾相连
// onTip(node|null, [x, y]) 鼠标停上去或点一下时回调，之后每帧再调一次好让提示框跟着点走；返回 { stop }，重画前要调 stop
export function mountSphere(box, { nodes, edges, tilt = 1, yaw0 = .4, speed = .12, onTip }) {
  const cv = document.createElement('canvas');
  cv.className = 'ks-cv';
  box.prepend(cv);
  const ctx = cv.getContext('2d');
  const rm = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => rm.matches;
  const rgb = nodes.map(n => hex(n.color));

  let W = 0, H = 0, R = 0, cx = 0, cy = 0, dpr = 1;
  let yaw = yaw0, pitch = tilt, vYaw = 0, vPitch = 0;
  let drag = null, hover = -1, pick = -1, raf = 0, last = 0, seen = true, dead = false, over = false, slow = 1;
  const t0 = performance.now();
  let halo = null; // 大气光，尺寸变了才重建
  // 点火时刻：这次新点亮的点按学习顺序排队，200ms 起、1.4s 内依次亮完
  const fresh = nodes.map((n, i) => (n.done && n.fresh ? i : -1)).filter(i => i >= 0);
  const fireAt = new Float64Array(nodes.length).fill(-1);
  fresh.forEach((i, k) => { fireAt[i] = 200 + 1400 * (1 - Math.pow(1 - k / Math.max(1, fresh.length), 2)); });
  const IGNITE = fresh.length ? 1900 : 0;
  // 信号走的路：从第一步沿粗线走到当前课（没有当前课就走到最后一个学过的）
  let end = nodes.findIndex(n => n.cur);
  if (end < 0) end = nodes.map(n => n.done).lastIndexOf(true);
  const glow = (i, ms) => (calm() || fireAt[i] < 0 ? 1 : Math.min(1, Math.max(0, (ms - fireAt[i]) / 320)));
  const P = nodes.map(() => [0, 0, 0, 0]); // 屏幕 x, y, 深度(0 后 → 1 前), 透视缩放
  const order = nodes.map((_, i) => i);

  const D = 3.4; // 相机距离（球半径 1）
  function project() {
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    for (let i = 0; i < nodes.length; i++) {
      const p = nodes[i].p, o = P[i];
      const x1 = p[0] * cyw + p[2] * syw, z1 = -p[0] * syw + p[2] * cyw;
      const y2 = p[1] * cp - z1 * sp, z2 = p[1] * sp + z1 * cp, s = D / (D - z2);
      o[0] = cx + x1 * R * s; o[1] = cy - y2 * R * s; o[2] = (z2 + 1) / 2; o[3] = s;
    }
  }

  function paint(now = performance.now()) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!R) return;
    project();
    const ms = now - t0;
    if (halo) { ctx.fillStyle = halo; ctx.fillRect(0, 0, W, H); }
    // 暗线：按「前/后 × 粗/细」分 4 条路径一次画完；亮线（两头都学过）一条条画，跟着点火慢慢显出来
    for (const front of [false, true]) for (const strong of [false, true]) {
      ctx.beginPath();
      for (const [a, b, st] of edges) {
        if (st !== strong || (P[a][2] + P[b][2] > 1) !== front) continue;
        if (nodes[a].done && nodes[b].done && Math.min(glow(a, ms), glow(b, ms)) >= 1) continue;
        ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
      }
      ctx.strokeStyle = rgba(DIM, (strong ? .5 : .28) * (front ? 1 : .35));
      ctx.lineWidth = strong ? 1.1 : .8;
      ctx.stroke();
    }
    // 鼠标停着/点着的那个点：它那一周的线整条描亮，点也放大一点
    const show = pick >= 0 ? pick : hover, hg = show >= 0 ? nodes[show].group : undefined;
    if (hg !== undefined) {
      for (const front of [false, true]) {
        ctx.beginPath();
        for (const [a, b, st] of edges) {
          if (!st || nodes[a].group !== hg || nodes[b].group !== hg || (P[a][2] + P[b][2] > 1) !== front) continue;
          ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
        }
        ctx.strokeStyle = rgba(LIT_EDGE, front ? .85 : .3);
        ctx.lineWidth = 2.4;
        ctx.stroke();
      }
    }
    for (const [a, b, st] of edges) {
      if (!nodes[a].done || !nodes[b].done) continue;
      const g = Math.min(glow(a, ms), glow(b, ms));
      if (g <= 0) continue;
      ctx.beginPath(); ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
      ctx.strokeStyle = rgba(LIT_EDGE, (st ? .55 : .3) * g * (P[a][2] + P[b][2] > 1 ? 1 : .35));
      ctx.lineWidth = st ? 1.6 : .8;
      ctx.stroke();
    }
    // 点：从后往前画
    order.sort((a, b) => P[a][2] - P[b][2]);
    const pulse = calm() ? .5 : (Math.sin(ms / 520) + 1) / 2;
    const unit = R / 110 + .45;
    for (const i of order) {
      const n = nodes[i], c = rgb[i], [x, y, d, s] = P[i];
      const k = .3 + .7 * d; // 越靠后越淡
      const r = 2.6 * s * unit * (hg !== undefined && n.group === hg ? 1.3 : 1);
      const g = n.done ? glow(i, ms) : 0;
      if (n.cur) {
        if (!calm()) { // 波纹：每 1.8 秒从当前课往外扩一圈
          const q = (ms % 1800) / 1800;
          ctx.beginPath(); ctx.arc(x, y, r * (1.6 + 6 * q), 0, TAU);
          ctx.lineWidth = 1.2; ctx.strokeStyle = rgba(c, .5 * (1 - q) * (1 - q) * k); ctx.stroke();
        }
        ctx.beginPath(); ctx.arc(x, y, r * (2.4 + 1.4 * pulse), 0, TAU);
        ctx.fillStyle = rgba(c, (.22 - .16 * pulse) * k); ctx.fill();
        ctx.beginPath(); ctx.arc(x, y, r * 1.25, 0, TAU);
        ctx.fillStyle = '#fff'; ctx.fill();
        ctx.lineWidth = Math.max(1.6, r * .55); ctx.strokeStyle = rgba(c, k); ctx.stroke();
      } else if (g > 0) {
        const tw = calm() ? 1 : .8 + .2 * Math.sin(ms / 640 + i * 1.7); // 各自错开地轻轻闪
        const flash = g < 1 ? 4 * g * (1 - g) : 0; // 点火那一下：光晕先放大再收回
        if (g < 1) { ctx.beginPath(); ctx.arc(x, y, r * .78, 0, TAU); ctx.fillStyle = rgba(DIM, (.25 + .5 * k) * (1 - g)); ctx.fill(); }
        ctx.beginPath(); ctx.arc(x, y, r * (2.3 + 3.2 * flash), 0, TAU);
        ctx.fillStyle = rgba(c, (.13 * tw + .25 * flash) * k * g); ctx.fill();
        ctx.beginPath(); ctx.arc(x, y, r * (1 + .5 * flash), 0, TAU);
        ctx.fillStyle = rgba(c, (.35 + .65 * k) * g); ctx.fill();
      } else {
        ctx.beginPath(); ctx.arc(x, y, r * .78, 0, TAU);
        ctx.fillStyle = rgba(DIM, .25 + .5 * k); ctx.fill();
      }
      if (i === hover || i === pick) {
        ctx.beginPath(); ctx.arc(x, y, r * 1.25 + 4, 0, TAU);
        ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(22,24,29,.7)'; ctx.stroke();
      }
    }
    // 球面上的小字（周标签、当前课名）：朝前才画，越靠边越淡
    if (R > 80) {
      ctx.font = `600 ${R > 125 ? 11.5 : 10.5}px Inter, "Noto Sans SC", sans-serif`;
      ctx.textBaseline = 'middle';
      for (const i of order) {
        const n = nodes[i];
        if (!n.label || P[i][2] < .62) continue;
        const a = n.cur ? 1 : Math.min(1, (P[i][2] - .62) / .2), [x, y] = P[i], w = ctx.measureText(n.label).width + 12, h = 19;
        const lx = n.cur ? (x + 12 + w > W - 2 ? x - 12 - w : x + 12) : Math.min(Math.max(x - w / 2, 2), W - w - 2), ly = n.cur ? y - h / 2 : y - 22; // 快出框就翻到另一边
        ctx.globalAlpha = a;
        ctx.beginPath(); ctx.roundRect(lx, ly, w, h, 9.5);
        ctx.fillStyle = n.cur ? '#16181D' : 'rgba(255,255,255,.92)'; ctx.fill();
        if (!n.cur) { ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(10,10,10,.08)'; ctx.stroke(); }
        ctx.fillStyle = n.cur ? '#fff' : '#4A4E58';
        ctx.textAlign = 'left'; ctx.fillText(n.label, lx + 6, ly + h / 2 + .5);
        ctx.globalAlpha = 1;
      }
    }
    // 停着/选中的点：提示框跟着它走，转到背面就收起
    if (show >= 0) {
      if (P[show][2] < .35) { if (pick >= 0) pick = -1; hover = -1; onTip?.(null, null); } else onTip?.(nodes[show], P[show]);
    }
    // 信号：5 颗光点沿学过的那段线从第一步流向当前课，点火完才出发，每 7 秒走完一趟
    if (!calm() && end > 0 && ms > IGNITE) {
      const L = end, run = (ms - IGNITE) / 7000;
      for (let k = 0; k < 5; k++) {
        const u = (run + k / 5) % 1, head = u * L;
        for (let j = 5; j >= 0; j--) { // 带一小段尾巴
          const f = head - j * .35;
          if (f < 0) continue;
          const a = Math.floor(f), b = Math.min(L, a + 1), t = f - a, A = P[a], B = P[b];
          const x = A[0] + (B[0] - A[0]) * t, y = A[1] + (B[1] - A[1]) * t, d = A[2] + (B[2] - A[2]) * t;
          const fade = Math.min(1, u * 8, (1 - u) * 8) * (.25 + .75 * d) * (1 - j / 6);
          ctx.beginPath(); ctx.arc(x, y, (j ? 1.6 : 2.4) * unit, 0, TAU);
          ctx.fillStyle = j ? rgba(LIT_EDGE, .55 * fade) : `rgba(255,255,255,${(.95 * fade).toFixed(3)})`; ctx.fill();
          if (!j) { ctx.beginPath(); ctx.arc(x, y, 6 * unit, 0, TAU); ctx.fillStyle = rgba(LIT_EDGE, .22 * fade); ctx.fill(); }
        }
      }
    }
  }

  // 只有在转（自转、惯性、拖动）时才要下一帧；减少动效时停住就不重画
  const moving = () => !calm() || drag || Math.abs(vYaw) + Math.abs(vPitch) > .002;
  const loop = () => {
    if (dead || raf) return;
    if (seen && !document.hidden && moving()) raf = requestAnimationFrame(frame);
    else last = 0;
  };
  function frame(now) {
    raf = 0;
    if (!box.isConnected) return stop(); // 学习页重画或切到别的页
    const dt = Math.min(.05, (now - (last || now)) / 1000); last = now;
    if (!drag) {
      slow += ((over ? .25 : 1) - slow) * Math.min(1, dt * 4); // 鼠标停在球上时慢下来，方便点
      yaw += vYaw * dt + (calm() ? 0 : speed * slow * dt);
      pitch = Math.max(-1.2, Math.min(1.2, pitch + vPitch * dt));
      const f = Math.pow(.04, dt); vYaw *= f; vPitch *= f; // 甩一下约 1 秒停
    }
    paint(now);
    loop();
  }

  // 离手指/鼠标最近、朝前的点
  const near = (ex, ey) => {
    const b = cv.getBoundingClientRect(), x = ex - b.left, y = ey - b.top;
    let best = -1, bd = 18 * 18;
    for (let i = 0; i < P.length; i++) {
      if (P[i][2] < .45) continue;
      const dx = P[i][0] - x, dy = P[i][1] - y, dd = dx * dx + dy * dy;
      if (dd < bd) { bd = dd; best = i; }
    }
    return best;
  };

  cv.addEventListener('pointerdown', e => {
    cv.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, t: performance.now(), moved: 0 };
    vYaw = vPitch = 0; loop();
  });
  cv.addEventListener('pointermove', e => {
    if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y, now = performance.now(), dt = Math.max(1, now - drag.t) / 1000;
      drag.moved += Math.abs(dx) + Math.abs(dy);
      yaw += dx * .01; pitch = Math.max(-1.2, Math.min(1.2, pitch + dy * .01));
      vYaw = dx * .006 / dt; vPitch = dy * .006 / dt;
      Object.assign(drag, { x: e.clientX, y: e.clientY, t: now });
    } else if (e.pointerType === 'mouse') {
      const h = near(e.clientX, e.clientY);
      if (h !== hover) {
        hover = h; cv.style.cursor = h >= 0 ? 'pointer' : '';
        if (h < 0 && pick < 0) onTip?.(null, null);
        if (!raf) paint();
      }
    }
  });
  cv.addEventListener('pointerup', e => {
    if (!drag) return;
    const tap = drag.moved < 6;
    if (performance.now() - drag.t > 80) vYaw = vPitch = 0; // 停住再松手就不甩
    drag = null;
    if (tap) {
      pick = near(e.clientX, e.clientY);
      if (pick < 0) onTip?.(null, null);
    }
    paint(); loop();
  });
  cv.addEventListener('pointercancel', () => { drag = null; loop(); });
  cv.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') over = true; });
  cv.addEventListener('pointerleave', () => {
    over = false;
    if (hover >= 0) { hover = -1; if (pick < 0) onTip?.(null, null); if (!raf) paint(); }
  });

  const ro = new ResizeObserver(() => {
    const b = box.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    W = b.width; H = b.height;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    R = Math.max(0, Math.min(W, H) / 2 - 10);
    cx = W / 2; cy = H / 2;
    // 大气光：球边一圈很淡的紫，往外散掉；球里面微微提亮
    halo = R ? ctx.createRadialGradient(cx, cy, R * .2, cx, cy, R + 9) : null; // 到框边正好散完，不留切口
    if (halo) {
      halo.addColorStop(0, 'rgba(255,255,255,.55)');
      halo.addColorStop(.7, 'rgba(243,239,254,.35)');
      halo.addColorStop(.88, 'rgba(139,92,246,.10)');
      halo.addColorStop(1, 'rgba(139,92,246,0)');
    }
    paint();
  });
  ro.observe(box);
  const io = new IntersectionObserver(([en]) => { seen = en.isIntersecting; wake(); });
  io.observe(cv);
  const wake = () => (box.isConnected ? loop() : stop());
  document.addEventListener('visibilitychange', wake);
  rm.addEventListener('change', wake);
  function stop() {
    dead = true;
    cancelAnimationFrame(raf); raf = 0;
    ro.disconnect(); io.disconnect();
    document.removeEventListener('visibilitychange', wake);
    rm.removeEventListener('change', wake);
  }
  loop();
  return { stop };
}
