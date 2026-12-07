// 知识球（学习页「下一步」卡，Atelier Optique 光学玻璃 3D 神经星云球升级版）：
// 零第三方库、零布局改动：保留原有 spiral(n) 与 mountSphere(box, opts) 完整接口与交互（拖拽惯性、悬停减速、点选周高亮、卡片提示、点火入场、流淌光丝），
// 视觉升级为真实光学玻璃球外壳（暖顶冷底内部折射 + 边缘 RGB 色散菲涅尔高光 + 弧面镜面反光 + 悬浮底影 + 鼠标光斑微跟）
// 搭配双世界星核对比（未学哑光素描灰 vs 已学四色发光泛光精灵 + 白点高光核心 + 点火全息冲击波）。
// 性能：静态渐变在 Resize 时缓存、四色光晕预烘为 48px 离屏精灵，每帧 0 渐变分配；切页 / 后台标签 / 滚出视口自动停帧；遵守 prefers-reduced-motion。
const TAU = Math.PI * 2;
const DIM = [148, 157, 176]; // 未学节点：冷素描灰（双世界对比更干净）
const LIT_EDGE = [124, 58, 237]; // 学过连线：光学紫
const PULSE_CYAN = [56, 189, 248]; // 脉冲光尾：折射青

const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a.toFixed(3)})`;

// 预烘发光精灵（每个颜色只生成一次 48×48 离屏画布，每帧 drawImage 几乎零开销）
const SPRITES = new Map();
function glowSprite(key, c) {
  let s = SPRITES.get(key);
  if (s) return s;
  s = document.createElement('canvas');
  s.width = s.height = 48;
  const g = s.getContext('2d');
  const gr = g.createRadialGradient(24, 24, 0, 24, 24, 24);
  gr.addColorStop(0, rgba(c, .95));
  gr.addColorStop(.28, rgba(c, .48));
  gr.addColorStop(.62, rgba(c, .14));
  gr.addColorStop(1, rgba(c, 0));
  g.fillStyle = gr;
  g.fillRect(0, 0, 48, 48);
  SPRITES.set(key, s);
  return s;
}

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

export function mountSphere(box, { nodes, edges, tilt = 1, yaw0 = .4, speed = .12, onTip }) {
  const cv = document.createElement('canvas');
  cv.className = 'ks-cv';
  box.prepend(cv);
  const ctx = cv.getContext('2d');
  const rm = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => rm.matches;
  const rgb = nodes.map(n => hex(n.color));
  const sprites = nodes.map((n, i) => glowSprite(n.color, rgb[i]));
  const cometSprite = glowSprite('__comet', [139, 92, 246]);

  let W = 0, H = 0, R = 0, cx = 0, cy = 0, dpr = 1;
  let yaw = yaw0, pitch = tilt, vYaw = 0, vPitch = 0;
  let drag = null, hover = -1, pick = -1, raf = 0, last = 0, seen = true, dead = false, over = false, slow = 1;
  // 鼠标位置归一化（驱动玻璃球顶面微弱高光偏移，像轻转水晶球）
  let ptrX = -0.32, ptrY = -0.35, aimX = -0.32, aimY = -0.35;
  const t0 = performance.now();

  // 缓存的静态光学层（只在尺寸变化时重建）
  let floorShadow = null, glassDome = null, outerAura = null, causticGrad = null;

  // 点火时刻：这次新点亮的点按学习顺序排队，180ms 起、1.35s 内依次亮完
  const fresh = nodes.map((n, i) => (n.done && n.fresh ? i : -1)).filter(i => i >= 0);
  const fireAt = new Float64Array(nodes.length).fill(-1);
  fresh.forEach((i, k) => { fireAt[i] = 180 + 1350 * (1 - Math.pow(1 - k / Math.max(1, fresh.length), 2)); });
  const IGNITE = fresh.length ? 1850 : 0;

  let end = nodes.findIndex(n => n.cur);
  if (end < 0) end = nodes.map(n => n.done).lastIndexOf(true);
  const glow = (i, ms) => (calm() || fireAt[i] < 0 ? 1 : Math.min(1, Math.max(0, (ms - fireAt[i]) / 300)));
  const P = nodes.map(() => [0, 0, 0, 0]);
  const order = nodes.map((_, i) => i);

  // 星核略微收在玻璃壳内层（0.88R），留出真实厚玻璃折射壳层
  const D = 3.5;
  function project() {
    const cyw = Math.cos(yaw), syw = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const innerR = R * 0.875;
    for (let i = 0; i < nodes.length; i++) {
      const p = nodes[i].p, o = P[i];
      const x1 = p[0] * cyw + p[2] * syw, z1 = -p[0] * syw + p[2] * cyw;
      const y2 = p[1] * cp - z1 * sp, z2 = p[1] * sp + z1 * cp, s = D / (D - z2);
      o[0] = cx + x1 * innerR * s; o[1] = cy - y2 * innerR * s; o[2] = (z2 + 1) / 2; o[3] = s;
    }
  }

  function rebuildCache() {
    if (!R) { floorShadow = glassDome = outerAura = causticGrad = null; return; }
    // 1. 悬浮底座柔光影
    floorShadow = ctx.createRadialGradient(cx, cy + R * 0.99, R * 0.08, cx, cy + R * 0.99, R * 0.86);
    floorShadow.addColorStop(0, 'rgba(91,52,201,0.16)');
    floorShadow.addColorStop(.55, 'rgba(124,58,237,0.06)');
    floorShadow.addColorStop(1, 'rgba(124,58,237,0)');
    // 2. 玻璃球外圈极浅光学气晕（到框边正好散完，不留切口）
    outerAura = ctx.createRadialGradient(cx, cy, R * 0.86, cx, cy, R + 11);
    outerAura.addColorStop(0, 'rgba(139,92,246,0.12)');
    outerAura.addColorStop(.55, 'rgba(56,189,248,0.05)');
    outerAura.addColorStop(1, 'rgba(139,92,246,0)');
    // 3. 暖顶冷底水晶球内腔底衬
    glassDome = ctx.createRadialGradient(cx - R * 0.3, cy - R * 0.34, R * 0.08, cx, cy, R);
    glassDome.addColorStop(0, 'rgba(255,255,255,0.92)');
    glassDome.addColorStop(.56, 'rgba(244,246,255,0.74)');
    glassDome.addColorStop(.86, 'rgba(227,232,253,0.78)');
    glassDome.addColorStop(1, 'rgba(206,216,250,0.88)');
    // 4. 右下角冷色二次焦散反射
    causticGrad = ctx.createRadialGradient(cx + R * 0.36, cy + R * 0.42, R * 0.02, cx + R * 0.36, cy + R * 0.42, R * 0.56);
    causticGrad.addColorStop(0, 'rgba(165,243,252,0.34)');
    causticGrad.addColorStop(.6, 'rgba(196,181,253,0.14)');
    causticGrad.addColorStop(1, 'rgba(196,181,253,0)');
  }

  function paint(now = performance.now()) {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    if (!R) return;
    project();
    const ms = now - t0;

    // Pass 1: 悬浮底影 + 外圈大气微晕
    if (floorShadow) {
      ctx.fillStyle = floorShadow;
      ctx.beginPath();
      ctx.ellipse(cx, cy + R * 0.99, R * 0.84, R * 0.14, 0, 0, TAU);
      ctx.fill();
    }
    if (outerAura) {
      ctx.fillStyle = outerAura;
      ctx.beginPath();
      ctx.arc(cx, cy, R + 11, 0, TAU);
      ctx.fill();
    }

    // Pass 2: 水晶玻璃球内腔（裁剪在球内）
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, TAU);
    ctx.clip();

    if (glassDome) { ctx.fillStyle = glassDome; ctx.fillRect(cx - R, cy - R, R * 2, R * 2); }

    // 极细 3D 经纬刻度线（随球旋转的光学仪器纵深感）
    ctx.strokeStyle = 'rgba(124,58,237,0.055)';
    ctx.lineWidth = 0.85;
    for (let m = 0; m < 3; m++) {
      const a = yaw + (m * Math.PI) / 3;
      const rx = Math.abs(Math.cos(a)) * R * 0.96;
      ctx.beginPath();
      ctx.ellipse(cx, cy, Math.max(2, rx), R * 0.96, 0, 0, TAU);
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.ellipse(cx, cy, R * 0.96, Math.max(2, Math.abs(Math.sin(pitch)) * R * 0.96), 0, 0, TAU);
    ctx.stroke();

    // Pass 3: 双世界连线（暗灰细网 + 学过光学紫亮线）
    for (const front of [false, true]) for (const strong of [false, true]) {
      ctx.beginPath();
      for (const [a, b, st] of edges) {
        if (st !== strong || (P[a][2] + P[b][2] > 1) !== front) continue;
        if (nodes[a].done && nodes[b].done && Math.min(glow(a, ms), glow(b, ms)) >= 1) continue;
        ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
      }
      ctx.strokeStyle = rgba(DIM, (strong ? .34 : .18) * (front ? 1 : .38));
      ctx.lineWidth = strong ? 1.0 : .7;
      ctx.stroke();
    }

    const show = pick >= 0 ? pick : hover, hg = show >= 0 ? nodes[show].group : undefined;
    if (hg !== undefined) {
      for (const front of [false, true]) {
        ctx.beginPath();
        for (const [a, b, st] of edges) {
          if (!st || nodes[a].group !== hg || nodes[b].group !== hg || (P[a][2] + P[b][2] > 1) !== front) continue;
          ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
        }
        ctx.strokeStyle = rgba(LIT_EDGE, front ? .88 : .28);
        ctx.lineWidth = 2.4;
        ctx.stroke();
      }
    }

    for (const [a, b, st] of edges) {
      if (!nodes[a].done || !nodes[b].done) continue;
      const g = Math.min(glow(a, ms), glow(b, ms));
      if (g <= 0) continue;
      const front = P[a][2] + P[b][2] > 1;
      ctx.beginPath(); ctx.moveTo(P[a][0], P[a][1]); ctx.lineTo(P[b][0], P[b][1]);
      ctx.strokeStyle = rgba(LIT_EDGE, (st ? .62 : .28) * g * (front ? 1 : .32));
      ctx.lineWidth = st ? 1.75 : .8;
      ctx.stroke();
    }

    // Pass 4: 按深度绘制 160 颗双世界星核
    order.sort((a, b) => P[a][2] - P[b][2]);
    const pulse = calm() ? .5 : (Math.sin(ms / 520) + 1) / 2;
    const unit = R / 110 + .42;
    for (const i of order) {
      const n = nodes[i], c = rgb[i], [x, y, d, s] = P[i];
      const k = .28 + .72 * d;
      const r = 2.65 * s * unit * (hg !== undefined && n.group === hg ? 1.28 : 1);
      const g = n.done ? glow(i, ms) : 0;

      if (n.cur) {
        if (!calm()) {
          const q = (ms % 1900) / 1900;
          ctx.beginPath(); ctx.arc(x, y, r * (1.7 + 6.5 * q), 0, TAU);
          ctx.lineWidth = 1.3; ctx.strokeStyle = rgba(c, .55 * (1 - q) * (1 - q) * k); ctx.stroke();
          const q2 = ((ms + 950) % 1900) / 1900;
          ctx.beginPath(); ctx.arc(x, y, r * (1.5 + 4.8 * q2), 0, TAU);
          ctx.lineWidth = 1.0; ctx.strokeStyle = rgba(PULSE_CYAN, .35 * (1 - q2) * (1 - q2) * k); ctx.stroke();
        }
        const spR = r * (4.6 + 1.4 * pulse);
        ctx.globalAlpha = (.65 - .15 * pulse) * k;
        ctx.drawImage(sprites[i], x - spR, y - spR, spR * 2, spR * 2);
        ctx.globalAlpha = 1;
        ctx.beginPath(); ctx.arc(x, y, r * 1.32, 0, TAU);
        ctx.fillStyle = '#fff'; ctx.fill();
        ctx.lineWidth = Math.max(1.8, r * .58); ctx.strokeStyle = rgba(c, k); ctx.stroke();
      } else if (g > 0) {
        const tw = calm() ? 1 : .82 + .18 * Math.sin(ms / 620 + i * 1.7);
        const flash = g < 1 ? 4 * g * (1 - g) : 0;
        if (g < 1) {
          ctx.beginPath(); ctx.arc(x, y, r * .76, 0, TAU);
          ctx.fillStyle = rgba(DIM, (.25 + .45 * k) * (1 - g)); ctx.fill();
        }
        // 预烘精灵次表面发光泛光
        const spR = r * (3.6 + 3.4 * flash);
        ctx.globalAlpha = Math.min(1, (.58 * tw + .45 * flash) * k * g);
        ctx.drawImage(sprites[i], x - spR, y - spR, spR * 2, spR * 2);
        ctx.globalAlpha = 1;
        // 饱满彩色星核
        ctx.beginPath(); ctx.arc(x, y, r * (1.06 + .45 * flash), 0, TAU);
        ctx.fillStyle = rgba(c, (.42 + .58 * k) * g); ctx.fill();
        // 左上角白高光针点（宝石感）
        if (d > 0.35) {
          ctx.beginPath(); ctx.arc(x - r * 0.28, y - r * 0.28, Math.max(0.7, r * 0.34), 0, TAU);
          ctx.fillStyle = `rgba(255,255,255,${(.85 * k * g).toFixed(3)})`; ctx.fill();
        }
      } else {
        ctx.beginPath(); ctx.arc(x, y, r * .74, 0, TAU);
        ctx.fillStyle = rgba(DIM, .22 + .48 * k); ctx.fill();
      }

      if (i === hover || i === pick) {
        ctx.beginPath(); ctx.arc(x, y, r * 1.35 + 4, 0, TAU);
        ctx.lineWidth = 1.6; ctx.strokeStyle = 'rgba(16,18,24,.78)'; ctx.stroke();
      }
    }

    // Pass 5: 信号流光（5 颗白热核心 + 紫青渐变光尾沿学过路线流向当前课）
    if (!calm() && end > 0 && ms > IGNITE) {
      const L = end, run = (ms - IGNITE) / 6800;
      for (let k = 0; k < 5; k++) {
        const u = (run + k / 5) % 1, head = u * L;
        for (let j = 5; j >= 0; j--) {
          const f = head - j * .34;
          if (f < 0) continue;
          const a = Math.floor(f), b = Math.min(L, a + 1), t = f - a, A = P[a], B = P[b];
          const x = A[0] + (B[0] - A[0]) * t, y = A[1] + (B[1] - A[1]) * t, d = A[2] + (B[2] - A[2]) * t;
          const fade = Math.min(1, u * 8, (1 - u) * 8) * (.25 + .75 * d) * (1 - j / 6);
          if (!j) {
            const cR = 7.5 * unit;
            ctx.globalAlpha = .58 * fade;
            ctx.drawImage(cometSprite, x - cR, y - cR, cR * 2, cR * 2);
            ctx.globalAlpha = 1;
            ctx.beginPath(); ctx.arc(x, y, 2.3 * unit, 0, TAU);
            ctx.fillStyle = `rgba(255,255,255,${(.98 * fade).toFixed(3)})`; ctx.fill();
          } else {
            ctx.beginPath(); ctx.arc(x, y, 1.55 * unit, 0, TAU);
            ctx.fillStyle = rgba(j < 3 ? PULSE_CYAN : LIT_EDGE, .62 * fade); ctx.fill();
          }
        }
      }
    }

    // Pass 6: 点火全息冲击波（刚点亮或进场时一圈光晕扫过球面）
    if (!calm() && fresh.length && ms < 2200) {
      const q = Math.max(0, Math.min(1, (ms - 120) / 1450));
      if (q > 0 && q < 1) {
        const ease = 1 - Math.pow(1 - q, 3);
        ctx.beginPath();
        ctx.arc(cx, cy, R * (0.18 + ease * 0.92), 0, TAU);
        ctx.lineWidth = 2.2 * (1 - q);
        ctx.strokeStyle = `rgba(124,58,237,${(0.32 * (1 - q)).toFixed(3)})`;
        ctx.stroke();
      }
    }

    // Pass 7: 水晶玻璃球光学外壳覆层（盖在星核之上，打造真实厚玻璃透镜质感）
    // 7a. 右下角焦散回光
    if (causticGrad) { ctx.fillStyle = causticGrad; ctx.fillRect(cx - R, cy - R, R * 2, R * 2); }

    // 7b. 左上角弧面主高光（轻微跟随鼠标移动，像转动真实水晶球）
    const sx = cx + ptrX * R * 0.92, sy = cy + ptrY * R * 0.92;
    const spec = ctx.createRadialGradient(sx, sy, R * 0.02, sx, sy, R * 0.52);
    spec.addColorStop(0, 'rgba(255,255,255,0.72)');
    spec.addColorStop(.45, 'rgba(255,255,255,0.22)');
    spec.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = spec;
    ctx.beginPath();
    ctx.ellipse(sx, sy, R * 0.44, R * 0.25, -0.58, 0, TAU);
    ctx.fill();

    // 7c. RGB 色散边缘厚玻璃折射环（内圈青色偏折 + 外圈紫色偏折 + 菲涅尔高光边）
    ctx.lineWidth = 2.2;
    ctx.strokeStyle = 'rgba(56,189,248,0.22)';
    ctx.beginPath(); ctx.arc(cx - 0.8, cy - 0.6, R - 1.6, 0, TAU); ctx.stroke();

    ctx.lineWidth = 1.6;
    ctx.strokeStyle = 'rgba(139,92,246,0.28)';
    ctx.beginPath(); ctx.arc(cx + 0.7, cy + 0.7, R - 1.2, 0, TAU); ctx.stroke();

    // 顶部暖白菲涅尔弧线高光
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = 'rgba(255,255,255,0.85)';
    ctx.beginPath(); ctx.arc(cx, cy, R - 1.1, Math.PI * 1.08, Math.PI * 1.66); ctx.stroke();

    ctx.restore(); // 结束球体裁剪

    // 球体最外层 1px 精密玻璃轮廓
    ctx.lineWidth = 1.1;
    ctx.strokeStyle = 'rgba(124,58,237,0.22)';
    ctx.beginPath(); ctx.arc(cx, cy, R, 0, TAU); ctx.stroke();

    // Pass 8: 球面上的小字（画在玻璃壳最顶层，确保锐利易读）
    if (R > 76) {
      ctx.font = `600 ${R > 125 ? 11.5 : 10.5}px Inter, "Noto Sans SC", sans-serif`;
      ctx.textBaseline = 'middle';
      for (const i of order) {
        const n = nodes[i];
        if (!n.label || P[i][2] < .62) continue;
        const a = n.cur ? 1 : Math.min(1, (P[i][2] - .62) / .2), [x, y] = P[i], w = ctx.measureText(n.label).width + 12, h = 19;
        const lx = n.cur ? (x + 12 + w > W - 2 ? x - 12 - w : x + 12) : Math.min(Math.max(x - w / 2, 2), W - w - 2), ly = n.cur ? y - h / 2 : y - 22;
        ctx.globalAlpha = a;
        ctx.beginPath(); ctx.roundRect(lx, ly, w, h, 9.5);
        ctx.fillStyle = n.cur ? '#12141B' : 'rgba(255,255,255,.94)'; ctx.fill();
        if (!n.cur) { ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(124,58,237,.16)'; ctx.stroke(); }
        ctx.fillStyle = n.cur ? '#fff' : '#3F4452';
        ctx.textAlign = 'left'; ctx.fillText(n.label, lx + 6, ly + h / 2 + .5);
        ctx.globalAlpha = 1;
      }
    }

    if (show >= 0) {
      if (P[show][2] < .35) { if (pick >= 0) pick = -1; hover = -1; onTip?.(null, null); } else onTip?.(nodes[show], P[show]);
    }
  }

  const moving = () => !calm() || drag || Math.abs(vYaw) + Math.abs(vPitch) > .002;
  const loop = () => {
    if (dead || raf) return;
    if (seen && !document.hidden && moving()) raf = requestAnimationFrame(frame);
    else last = 0;
  };
  function frame(now) {
    raf = 0;
    if (!box.isConnected) return stop();
    const dt = Math.min(.05, (now - (last || now)) / 1000); last = now;
    if (!drag) {
      slow += ((over ? .25 : 1) - slow) * Math.min(1, dt * 4);
      yaw += vYaw * dt + (calm() ? 0 : speed * slow * dt);
      pitch = Math.max(-1.2, Math.min(1.2, pitch + vPitch * dt));
      const f = Math.pow(.04, dt); vYaw *= f; vPitch *= f;
    }
    ptrX += (aimX - ptrX) * Math.min(1, dt * 6);
    ptrY += (aimY - ptrY) * Math.min(1, dt * 6);
    paint(now);
    loop();
  }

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
    const b = cv.getBoundingClientRect();
    if (b.width > 0 && b.height > 0) {
      const nx = ((e.clientX - b.left) / b.width - 0.5) * 0.55;
      const ny = ((e.clientY - b.top) / b.height - 0.5) * 0.55;
      aimX = Math.max(-0.48, Math.min(0.18, -0.32 + nx * 0.35));
      aimY = Math.max(-0.48, Math.min(0.12, -0.35 + ny * 0.35));
    }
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
    if (performance.now() - drag.t > 80) vYaw = vPitch = 0;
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
    over = false; aimX = -0.32; aimY = -0.35;
    if (hover >= 0) { hover = -1; if (pick < 0) onTip?.(null, null); if (!raf) paint(); }
  });

  const ro = new ResizeObserver(() => {
    const b = box.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    W = b.width; H = b.height;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    R = Math.max(0, Math.min(W, H) / 2 - 12);
    cx = W / 2; cy = H / 2 - 2;
    rebuildCache();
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
