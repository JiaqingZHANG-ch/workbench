// 健身页 2D 浅水波浪物理水合胶囊（零第三方依赖）：
// 1D 弹簧波动方程驱动真实晃动液面 + 弯月面折射白亮边 + 升腾微气泡 + 玻璃外壳左弧高光。
// shape: 'capsule'（嵌在今天三格 .gy-gr 里的小胶囊）| 'tall'（点开「今天」抽屉里的竖立水合瓶）。
// 性能：切页 / 后台标签 / 滚出视口自动停帧；遵守 prefers-reduced-motion。

export function mountWaterVial(host, { level = 0, shape = 'capsule', interactive = true } = {}) {
  const cv = document.createElement('canvas');
  cv.className = 'gy-vial-cv';
  cv.setAttribute('aria-hidden', 'true');
  host.replaceChildren(cv);

  const ctx = cv.getContext('2d');
  const rm = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => rm.matches;

  const isTall = shape === 'tall';
  const N = isTall ? 26 : 18;
  const cols = new Float32Array(N);
  const vels = new Float32Array(N);
  let curLevel = Math.max(0, Math.min(1, level));
  let targetLevel = curLevel;
  const bubbles = Array.from({ length: isTall ? 10 : 5 }, (_, i) => ({
    x: (i * 0.37 + 0.13) % 1,
    y: (i * 0.29 + 0.17) % 1,
    r: isTall ? 1.4 + (i % 3) * 0.75 : 1.0 + (i % 2) * 0.55,
    s: 0.22 + (i % 4) * 0.1,
  }));

  let W = 0, H = 0, dpr = 1, seen = true, dead = false, raf = 0;

  function splash(idx, force) {
    if (calm()) return;
    const clamped = Math.max(1, Math.min(N - 2, idx));
    for (let i = -2; i <= 2; i++) {
      const k = clamped + i;
      if (k >= 0 && k < N) vels[k] += force * (1 - Math.abs(i) * 0.3);
    }
    loop();
  }

  function resize() {
    const r = host.getBoundingClientRect();
    dpr = Math.min(devicePixelRatio || 1, 2);
    W = Math.max(24, Math.round(r.width));
    H = Math.max(24, Math.round(r.height));
    cv.width = Math.round(W * dpr);
    cv.height = Math.round(H * dpr);
    draw(performance.now(), false);
  }

  function draw(now = performance.now(), step = true) {
    if (!W || !H) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    if (step) {
      curLevel += (targetLevel - curLevel) * 0.1;
      if (!calm()) {
        // 轻微自然呼吸微澜（保持液面生动但不喧宾夺主）
        const t = now / 1000;
        vels[0] += Math.sin(t * 2.4) * 0.014;
        vels[N - 1] += Math.cos(t * 2.1) * 0.014;
        for (let i = 0; i < N; i++) {
          vels[i] += -0.068 * cols[i];
          vels[i] *= 0.935;
          cols[i] += vels[i];
        }
        for (let pass = 0; pass < 3; pass++) {
          for (let i = 0; i < N; i++) {
            if (i > 0) vels[i - 1] += 0.14 * (cols[i] - cols[i - 1]);
            if (i < N - 1) vels[i + 1] += 0.14 * (cols[i] - cols[i + 1]);
          }
        }
      }
    }

    const pad = isTall ? 6 : 2;
    const bw = W - pad * 2;
    const bh = H - pad * 2;
    const rad = bw / 2;

    ctx.save();
    ctx.beginPath();
    ctx.roundRect(pad, pad, bw, bh, rad);
    ctx.clip();

    // 1. 玻璃内腔通透底衬
    const bg = ctx.createLinearGradient(pad, 0, pad + bw, 0);
    bg.addColorStop(0, '#E8F3FA');
    bg.addColorStop(0.48, '#F9FCFF');
    bg.addColorStop(1, '#DFEEF9');
    ctx.fillStyle = bg;
    ctx.fillRect(pad, pad, bw, bh);

    // 2. 浅水波浪液面
    const fillRatio = curLevel <= 0.001 ? 0 : Math.max(0.08, Math.min(0.96, curLevel));
    if (fillRatio > 0) {
      const baseY = pad + bh * (1 - fillRatio);
      const waveAmp = isTall ? 1 : 0.45;
      ctx.beginPath();
      ctx.moveTo(pad, H);
      for (let i = 0; i < N; i++) {
        ctx.lineTo(pad + (i / (N - 1)) * bw, baseY + cols[i] * waveAmp);
      }
      ctx.lineTo(pad + bw, H);
      ctx.closePath();

      const lg = ctx.createLinearGradient(0, baseY - 6, 0, H);
      lg.addColorStop(0, '#44DEF2');
      lg.addColorStop(0.45, '#129CC5');
      lg.addColorStop(1, '#0A6284');
      ctx.fillStyle = lg;
      ctx.fill();

      // 弯月面折射白亮边
      ctx.strokeStyle = 'rgba(255,255,255,0.88)';
      ctx.lineWidth = isTall ? 2.0 : 1.4;
      ctx.beginPath();
      for (let i = 0; i < N; i++) {
        const x = pad + (i / (N - 1)) * bw;
        const y = baseY + cols[i] * waveAmp;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      }
      ctx.stroke();

      // 升腾微气泡
      ctx.fillStyle = 'rgba(255,255,255,0.58)';
      for (const b of bubbles) {
        if (step && !calm()) { b.y -= b.s * 0.008; if (b.y < 0) b.y = 1; }
        const by = baseY + (isTall ? 10 : 5) + b.y * Math.max(0, H - baseY - (isTall ? 16 : 8));
        if (by > baseY + 3 && by < H - 4) {
          ctx.beginPath();
          ctx.arc(pad + (isTall ? 11 : 6) + b.x * Math.max(4, bw - (isTall ? 22 : 12)), by, b.r, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    // 3. 左侧玻璃胶囊反光弧条
    ctx.fillStyle = 'rgba(255,255,255,0.6)';
    ctx.beginPath();
    ctx.roundRect(pad + (isTall ? 8 : 4), pad + (isTall ? 12 : 6), isTall ? 7 : 3.6, Math.max(8, bh - (isTall ? 24 : 12)), 99);
    ctx.fill();

    ctx.restore();

    // 4. 玻璃精密外描边
    ctx.strokeStyle = 'rgba(18,156,197,0.32)';
    ctx.lineWidth = isTall ? 1.5 : 1.25;
    ctx.beginPath();
    ctx.roundRect(pad, pad, bw, bh, rad);
    ctx.stroke();
  }

  function frame(now) {
    raf = 0;
    if (dead || !host.isConnected) return stop();
    draw(now, true);
    loop();
  }

  function loop() {
    if (dead || raf) return;
    if (seen && !document.hidden && !calm()) raf = requestAnimationFrame(frame);
  }

  const onMove = e => {
    if (!interactive) return;
    const r = host.getBoundingClientRect();
    if (!r.width) return;
    const idx = Math.floor(((e.clientX - r.left) / r.width) * N);
    splash(idx, Math.max(-5, Math.min(5, (e.movementX || 2) * (isTall ? 0.42 : 0.25))));
  };
  if (interactive) host.addEventListener('pointermove', onMove);

  const ro = new ResizeObserver(() => resize());
  ro.observe(host);
  const io = new IntersectionObserver(([en]) => { seen = en.isIntersecting; wake(); });
  io.observe(host);
  const wake = () => (host.isConnected ? loop() : stop());
  document.addEventListener('visibilitychange', wake);
  rm.addEventListener('change', wake);

  resize();
  // 进场轻轻激起一圈柔和波纹
  splash(Math.floor(N / 2), isTall ? -5.5 : -2.6);

  function stop() {
    dead = true;
    cancelAnimationFrame(raf); raf = 0;
    ro.disconnect(); io.disconnect();
    document.removeEventListener('visibilitychange', wake);
    rm.removeEventListener('change', wake);
    if (interactive) host.removeEventListener('pointermove', onMove);
  }

  return {
    setLevel(v) {
      targetLevel = Math.max(0, Math.min(1, v || 0));
      splash(Math.floor(N / 2), isTall ? -10 : -4.5);
      if (calm()) { curLevel = targetLevel; draw(performance.now(), false); }
    },
    splash(force = -6) { splash(Math.floor(N / 2), force); },
    stop,
  };
}
