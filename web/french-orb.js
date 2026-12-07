// 法语页声学磁流体球（WebGL2 + Canvas 2D 回退，零第三方依赖）：
// 挂在 .fx-mic 按钮里，不改动页面布局与按钮尺寸。
// 状态：idle（钴蓝丝绒光学呼吸）| listen（Web Audio 实时频谱驱动磁流体驻波与色散高光）| think（AI 老师批改时的流光脉冲）。
// 性能：单小画布受限于按钮尺寸（80–132px），IntersectionObserver + visibilitychange + isConnected 自动休眠；遵守 prefers-reduced-motion。

const VS = `#version 300 es
layout(location=0) in vec2 aPos;
out vec2 vUv;
void main(){ vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }`;

const FS = `#version 300 es
precision highp float;
in vec2 vUv;
uniform float uT, uAmp, uHover, uMode; // uMode: 0=idle, 1=listen, 2=think
uniform vec2 uPtr;
out vec4 o;

float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
    mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x),
    f.y
  );
}
float fbm(vec2 p){
  float v = 0.0, a = 0.5;
  for(int i = 0; i < 4; i++){ v += a * noise(p); p *= 2.04; a *= 0.5; }
  return v;
}

void main(){
  vec2 p = vUv * 2.0 - 1.0;
  float r = length(p);
  float ang = atan(p.y, p.x);

  // 说话时随音量起伏的磁流体有机轮廓
  float liveWave = (
    sin(ang * 4.0 + uT * 3.8) * 0.45 +
    cos(ang * 7.0 - uT * 4.9) * 0.35 +
    sin(ang * 11.0 + uT * 6.2) * 0.20
  ) * (0.012 + uAmp * 0.115 + uHover * 0.018);

  // 思考态的优雅旋转脉冲
  float thinkWave = sin(ang * 3.0 - uT * 4.2) * 0.028 * step(1.5, uMode);
  float R = 0.84 + liveWave + thinkWave;
  float mask = 1.0 - smoothstep(R - 0.032, R + 0.014, r);

  // 外圈光学声学光晕（静音极轻，说话/思考时扩散）
  float aura = exp(-max(0.0, r - R) * 6.5) * (0.18 + uAmp * 0.52 + uHover * 0.14 + step(1.5, uMode) * 0.25);
  if(mask <= 0.002){
    vec3 auraCol = mix(vec3(0.22, 0.48, 0.98), vec3(0.32, 0.84, 0.98), clamp(uAmp + step(1.5, uMode) * 0.5, 0.0, 1.0));
    o = vec4(auraCol, clamp(aura, 0.0, 0.78));
    return;
  }

  // 球面 3D 法线 + 内部磁流体流体纹理
  float z = sqrt(max(0.001, 1.0 - clamp((r / R) * (r / R), 0.0, 0.999)));
  vec3 N = normalize(vec3(p / max(R, 0.001), z));
  vec2 flowUv = p * (2.6 + uAmp * 1.4) + vec2(uT * 0.42, -uT * 0.36) - uPtr * 0.35;
  float n1 = fbm(flowUv);
  float n2 = fbm(flowUv * 1.85 - vec2(uT * 0.72, uT * 0.52));
  float ridge = sin((n1 * 3.6 + n2 * 2.2) * 3.14159 + uT * 1.6) * 0.5 + 0.5;
  ridge = pow(ridge, 1.65);

  // 钴蓝丝绒 -> 皇家蓝 -> 发光冰青色散
  vec3 deepCol  = vec3(0.055, 0.135, 0.385);
  vec3 midCol   = mix(vec3(0.145, 0.385, 0.92), vec3(0.34, 0.28, 0.92), step(1.5, uMode) * 0.55);
  vec3 cyanCol  = vec3(0.22, 0.79, 0.97);
  vec3 col = mix(deepCol, midCol, smoothstep(0.12, 0.85, n1 + uAmp * 0.35));
  col = mix(col, cyanCol, ridge * (0.28 + uAmp * 0.62 + uHover * 0.16));

  // 模拟厚玻璃球面光影：顶部暖白主高光 + 边缘菲涅尔色散光环 + 底部冷反光
  vec3 L = normalize(vec3(-0.42 + uPtr.x * 0.32, 0.56 - uPtr.y * 0.32, 0.72));
  vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
  float diff = max(dot(N, L), 0.0);
  float spec = pow(max(dot(N, H), 0.0), 28.0) * (0.68 + uAmp * 0.35);
  float fresnel = pow(1.0 - max(N.z, 0.0), 2.75);
  float bounce = pow(max(dot(N, normalize(vec3(0.35, -0.7, 0.35))), 0.0), 3.0) * 0.28;

  col *= (0.68 + 0.44 * diff);
  col += vec3(0.55, 0.86, 1.0) * fresnel * (0.65 + uAmp * 0.45);
  col += vec3(0.96, 0.98, 1.0) * spec;
  col += vec3(0.36, 0.72, 1.0) * bounce;
  // 中心柔和暗衬，保证叠在球面上的白色话筒图标与文字清晰可读
  float centerPad = smoothstep(0.68, 0.0, r / R);
  col *= (1.0 - centerPad * 0.22);

  o = vec4(clamp(col, 0.0, 1.0), mask);
}`;

function compile(gl, type, src) {
  const s = gl.createShader(type);
  gl.shaderSource(s, src);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { gl.deleteShader(s); return null; }
  return s;
}

export function mountFrenchOrb(btn) {
  const cv = document.createElement('canvas');
  cv.className = 'fx-orb-cv';
  cv.setAttribute('aria-hidden', 'true');
  btn.prepend(cv);

  const rm = matchMedia('(prefers-reduced-motion: reduce)');
  const calm = () => rm.matches;

  // 尝试 WebGL2，不支持则优雅回退到 2D 光学球
  let gl = null, prog = null, vao = null, uT, uAmp, uHover, uMode, uPtr;
  try {
    gl = cv.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: false });
    if (gl) {
      const vs = compile(gl, gl.VERTEX_SHADER, VS);
      const fs = compile(gl, gl.FRAGMENT_SHADER, FS);
      if (vs && fs) {
        prog = gl.createProgram();
        gl.attachShader(prog, vs); gl.attachShader(prog, fs); gl.linkProgram(prog);
        if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
          vao = gl.createVertexArray();
          gl.bindVertexArray(vao);
          const vb = gl.createBuffer();
          gl.bindBuffer(gl.ARRAY_BUFFER, vb);
          gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
          gl.enableVertexAttribArray(0);
          gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
          uT = gl.getUniformLocation(prog, 'uT');
          uAmp = gl.getUniformLocation(prog, 'uAmp');
          uHover = gl.getUniformLocation(prog, 'uHover');
          uMode = gl.getUniformLocation(prog, 'uMode');
          uPtr = gl.getUniformLocation(prog, 'uPtr');
          gl.enable(gl.BLEND);
          gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        } else { gl = null; }
      } else { gl = null; }
    }
  } catch { gl = null; }
  const ctx2 = gl ? null : cv.getContext('2d');

  let mode = 0; // 0=idle, 1=listen, 2=think
  let targetAmp = 0.06, amp = 0.06;
  let targetHover = 0, hover = 0;
  let ptrX = 0, ptrY = 0, aimX = 0, aimY = 0;
  let seen = true, dead = false, raf = 0, last = 0, w = 0, h = 0;

  function resize() {
    const r = btn.getBoundingClientRect();
    const dpr = Math.min(devicePixelRatio || 1, 2);
    // 比按钮略宽一点留给外圈声学泛光，CSS inset:-12px 居中对齐
    const bw = Math.max(80, Math.round((r.width + 24) * dpr));
    const bh = Math.max(80, Math.round((r.height + 24) * dpr));
    if (bw !== w || bh !== h) { w = cv.width = bw; h = cv.height = bh; }
  }

  function paint2D(t) {
    if (!ctx2 || !w || !h) return;
    ctx2.clearRect(0, 0, w, h);
    const cx = w / 2, cy = h / 2, R = Math.min(w, h) * (0.41 + amp * 0.03);
    const g = ctx2.createRadialGradient(cx - R * 0.3, cy - R * 0.35, R * 0.08, cx, cy, R);
    g.addColorStop(0, '#60A5FA');
    g.addColorStop(0.45, '#2563EB');
    g.addColorStop(1, '#0F2566');
    ctx2.fillStyle = g;
    ctx2.beginPath(); ctx2.arc(cx, cy, R, 0, Math.PI * 2); ctx2.fill();
    ctx2.strokeStyle = `rgba(165,243,252,${(0.4 + amp * 0.4 + Math.sin(t * 2) * 0.08).toFixed(2)})`;
    ctx2.lineWidth = Math.max(2, w * 0.012);
    ctx2.stroke();
  }

  function draw(now) {
    raf = 0;
    if (dead || !btn.isConnected) return stop();
    const dt = Math.min(0.05, (now - (last || now)) / 1000);
    last = now;
    const t = calm() ? 0.6 : now / 1000;

    const baseAmp = mode === 1 ? Math.max(0.14, targetAmp) : mode === 2 ? 0.26 + 0.12 * Math.sin(t * 3.4) : 0.06;
    amp += (baseAmp - amp) * Math.min(1, dt * (mode === 1 ? 14 : 6));
    hover += (targetHover - hover) * Math.min(1, dt * 8);
    ptrX += (aimX - ptrX) * Math.min(1, dt * 7);
    ptrY += (aimY - ptrY) * Math.min(1, dt * 7);

    if (gl && prog) {
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(prog);
      gl.bindVertexArray(vao);
      gl.uniform1f(uT, t);
      gl.uniform1f(uAmp, amp);
      gl.uniform1f(uHover, hover);
      gl.uniform1f(uMode, mode);
      gl.uniform2f(uPtr, ptrX, ptrY);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    } else {
      paint2D(t);
    }
    loop();
  }

  function loop() {
    if (dead || raf) return;
    if (seen && !document.hidden && (!calm() || mode > 0)) raf = requestAnimationFrame(draw);
    else last = 0;
  }

  const onEnter = () => { targetHover = 1; if (calm()) draw(performance.now()); };
  const onLeavePtr = () => { targetHover = 0; aimX = 0; aimY = 0; };
  const onMove = e => {
    const r = btn.getBoundingClientRect();
    if (!r.width || !r.height) return;
    aimX = Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width) * 2 - 1));
    aimY = Math.max(-1, Math.min(1, ((e.clientY - r.top) / r.height) * 2 - 1));
  };
  btn.addEventListener('pointerenter', onEnter);
  btn.addEventListener('pointerleave', onLeavePtr);
  btn.addEventListener('pointermove', onMove);

  const ro = new ResizeObserver(() => { resize(); if (calm()) draw(performance.now()); });
  ro.observe(btn);
  const io = new IntersectionObserver(([en]) => { seen = en.isIntersecting; wake(); });
  io.observe(btn);
  const wake = () => (btn.isConnected ? loop() : stop());
  document.addEventListener('visibilitychange', wake);
  rm.addEventListener('change', wake);

  resize();
  draw(performance.now());

  function stop() {
    dead = true;
    cancelAnimationFrame(raf); raf = 0;
    ro.disconnect(); io.disconnect();
    document.removeEventListener('visibilitychange', wake);
    rm.removeEventListener('change', wake);
    btn.removeEventListener('pointerenter', onEnter);
    btn.removeEventListener('pointerleave', onLeavePtr);
    btn.removeEventListener('pointermove', onMove);
  }

  return {
    setEnergy(v) { targetAmp = Math.max(0, Math.min(1, v || 0)); },
    setMode(m) {
      mode = m === 'listen' ? 1 : m === 'think' ? 2 : 0;
      if (mode === 0) targetAmp = 0.06;
      wake();
    },
    stop,
  };
}
