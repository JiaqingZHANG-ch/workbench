// 双世界果冻透镜时间胶囊（176×50 全宽像素全景 + WebGL2 双 FBO Albedo/Emission + 4×4 拜耳抖动 + 泛光 + 弹簧果冻透镜 + X 轴传送门）
// 五幕留法日常（07:00–23:30，统一地面 y=40，主角锁球心，x=49/74/102/127 同姿溶解）：
//   1. 07:00 卡昂早公寓：百叶窗/咖啡/海报；镜内霓虹画、红闪低电、咖啡爆星
//   2. 08:15 6B公交上课：拉环/车窗树影/6B灯牌；镜内青色降噪耳机、漂浮音符、6B霓虹
//   3. 14:00 Basic-Fit健身：深蹲架/杠铃/3L水壶；镜内珊瑚橙灯带、举铁火花、蓝光水量条
//   4. 17:00 傍晚写AI代码：昼夜窗/17点台灯/显示器；镜内眨眼橘猫+紫青代码屏、掉电/专注电池
//   5. 20:30 夜公寓&梦境球：练字看书→22:45熄灯飘Zzz；镜内梦境球、星尘灵蝶绕弯月、云与满格绿电

const PW = 176, PH = 50, GROUND = 40;
const MIN_T = 7 * 60;        // 07:00
const MAX_T = 23 * 60 + 30;  // 23:30
const SPAN_T = MAX_T - MIN_T; // 990 min
const ACT_CUTS = [49, 74, 102, 127];

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const wrapX = x => ((x % PW) + PW) % PW;
const wrap01 = u => ((u % 1) + 1) % 1;
const smoothstep = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

export function minutesToNorm(m) {
  return wrap01((m - MIN_T) / SPAN_T);
}
export function normToMinutes(u) {
  const m = Math.round(MIN_T + wrap01(u) * SPAN_T);
  return clamp(m, MIN_T, MAX_T);
}
export function fmtTime(m) {
  const h = Math.floor(m / 60) % 24, mm = Math.floor(m % 60);
  return String(h).padStart(2, '0') + ':' + String(mm).padStart(2, '0');
}

// ===== WebGL2 Shaders =====
const VS_QUAD = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() {
  vUv = aPos * 0.5 + 0.5;
  gl_Position = vec4(aPos, 0.0, 1.0);
}`;

// Pass 1：双世界着色（1px 前景描边 + 暖顶冷底光 + 4×4 拜耳抖动 + 镜外素描灰 / 镜内全彩发光）
const FS_WORLD = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uAlbedo;
uniform sampler2D uEmissive;
uniform vec2 uTexSize;
uniform int uMode; // 0 = 镜外低饱和素描灰, 1 = 镜内高饱和全彩
out vec4 outColor;

float bayer4(vec2 p) {
  int x = int(mod(floor(p.x), 4.0));
  int y = int(mod(floor(p.y), 4.0));
  int idx = y * 4 + x;
  const float M[16] = float[16](
     0.0,  8.0,  2.0, 10.0,
    12.0,  4.0, 14.0,  6.0,
     3.0, 11.0,  1.0,  9.0,
    15.0,  7.0, 13.0,  5.0
  );
  return (M[idx] + 0.5) / 16.0 - 0.5;
}

vec4 sampleWrap(sampler2D tex, vec2 uv) {
  return texture(tex, vec2(fract(uv.x), clamp(uv.y, 0.0, 1.0)));
}

void main() {
  vec2 px = 1.0 / uTexSize;
  vec2 uv = vec2(vUv.x, 1.0 - vUv.y); // Canvas2D Y 向下
  vec4 c = sampleWrap(uAlbedo, uv);
  vec4 em = sampleWrap(uEmissive, uv);

  // 前景 1px 描边检测（由 alpha > 0.92 标记前景角色/主体）
  bool isFg = c.a > 0.92;
  bool nearFg = false;
  if (!isFg) {
    float n1 = sampleWrap(uAlbedo, uv + vec2(px.x, 0.0)).a;
    float n2 = sampleWrap(uAlbedo, uv - vec2(px.x, 0.0)).a;
    float n3 = sampleWrap(uAlbedo, uv + vec2(0.0, px.y)).a;
    float n4 = sampleWrap(uAlbedo, uv - vec2(0.0, px.y)).a;
    nearFg = max(max(n1, n2), max(n3, n4)) > 0.92;
  }

  vec3 col = c.rgb;

  // 暖顶冷底环境光
  vec3 warmTop = (uMode == 1) ? vec3(1.06, 1.01, 0.94) : vec3(1.02, 1.01, 0.99);
  vec3 coolBot = (uMode == 1) ? vec3(0.90, 0.95, 1.06) : vec3(0.95, 0.96, 0.99);
  col *= mix(warmTop, coolBot, smoothstep(0.05, 0.95, uv.y));

  // 4×4 拜耳有序抖动（克制细腻，保留像素颗粒质感）
  float d = bayer4(uv * uTexSize);
  if (uMode == 0) {
    // 镜外：低饱和素描灰 + 细腻铅笔纸纹
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    vec3 sketch = mix(vec3(0.32, 0.34, 0.38), vec3(0.93, 0.94, 0.96), luma);
    sketch += d * 0.032;
    if (nearFg) sketch = mix(sketch, vec3(0.22, 0.24, 0.29), 0.72);
    outColor = vec4(clamp(sketch, 0.0, 1.0), 1.0);
  } else {
    // 镜内：高饱和全彩 + 清晰 1px 深色描边 + 轻微量化抖动
    float luma = dot(col, vec3(0.299, 0.587, 0.114));
    col = mix(vec3(luma), col, 1.22);
    col += d * 0.028;
    if (nearFg) col = mix(col, vec3(0.09, 0.09, 0.14), 0.78);
    col += em.rgb * em.a * 1.15;
    outColor = vec4(clamp(col, 0.0, 1.5), 1.0);
  }
}`;

// Pass 2：可分离高斯泛光（仅对镜内 Emissive 做 9-tap 水平/垂直柔和辉光）
const FS_BLUR = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uTex;
uniform vec2 uDir;
out vec4 outColor;
void main() {
  vec2 uv = vec2(vUv.x, vUv.y);
  const float W[5] = float[5](0.227027, 0.1945946, 0.1216216, 0.054054, 0.016216);
  vec3 sum = texture(uTex, uv).rgb * W[0];
  for (int i = 1; i < 5; i++) {
    vec2 off = uDir * float(i);
    sum += texture(uTex, vec2(fract(uv.x + off.x), clamp(uv.y + off.y, 0.0, 1.0))).rgb * W[i];
    sum += texture(uTex, vec2(fract(uv.x - off.x), clamp(uv.y - off.y, 0.0, 1.0))).rgb * W[i];
  }
  outColor = vec4(sum, 1.0);
}`;

// Pass 3：果冻玻璃透镜 + X 轴周期传送门（中央 68% 零畸变 1.16× 平场放大 + 外圈 32% 厚玻璃折射/RGB 色散/菲涅尔高光）
const FS_COMPOSITE = `#version 300 es
precision highp float;
in vec2 vUv;
uniform sampler2D uOut;
uniform sampler2D uIn;
uniform sampler2D uBloom;
uniform vec2 uRes;      // 画布像素尺寸
uniform float uLensX;   // [0, 1) 球心归一化 X
uniform float uStretch; // 弹簧速度拉伸 [-0.22, 0.22]
uniform float uHover;   // 0..1 悬停微微提亮
out vec4 outColor;

vec3 sampleIn(vec2 uv) {
  vec2 w = vec2(fract(uv.x), clamp(uv.y, 0.0, 1.0));
  return texture(uIn, w).rgb + texture(uBloom, w).rgb * 0.52;
}

void main() {
  // 像素坐标比例
  float aspect = uRes.x / uRes.y;
  // X 轴周期折返距离：右出 1px 左入 1px 无缝传送门！
  float dx = vUv.x - uLensX;
  dx = mod(dx + 0.5, 1.0) - 0.5;
  float dy = vUv.y - 0.5;

  // 弹簧果冻形变（拖动拉伸 X，保持面积压缩 Y）
  float sx = 1.0 + uStretch;
  float sy = 1.0 / sx;
  float radiusY = 0.455; // 球半径占轨道高度 ~91%
  vec2 p = vec2((dx * aspect) / (radiusY * sx), dy / (radiusY * sy));
  float r = length(p);

  // 镜外背景（低饱和素描灰）
  vec3 colOut = texture(uOut, vUv).rgb;

  // 外部柔和投影（落在素描世界上增加浮空玻璃厚度）
  float shadowDist = length(p - vec2(0.04, -0.09));
  float dropShadow = smoothstep(1.18, 0.88, shadowDist) * 0.16;
  colOut *= (1.0 - dropShadow);

  // 柔和抗锯齿球边缘
  float aa = 1.5 / (uRes.y * radiusY);
  float mask = 1.0 - smoothstep(1.0 - aa, 1.0 + aa, r);

  if (mask <= 0.001) {
    outColor = vec4(colOut, 1.0);
    return;
  }

  // ===== 果冻透镜光学 =====
  // 中央 68%：零畸变 1.16× 平场放大
  // 外圈 32%（0.68 -> 1.0）：厚玻璃球面折射 + RGB 色散 + 菲涅尔高光
  float mag = 1.16;
  vec2 flatOffset = vec2(dx, dy) / mag;
  vec3 colIn;

  if (r <= 0.68) {
    vec2 uvIn = vec2(uLensX, 0.5) + flatOffset;
    colIn = sampleIn(uvIn);
  } else {
    float rimT = clamp((r - 0.68) / 0.32, 0.0, 1.0);
    float bend = rimT * rimT * 0.34;
    vec2 radDir = (r > 0.0001) ? (p / r) : vec2(0.0);
    vec2 refractShift = vec2(radDir.x / aspect, radDir.y) * radiusY * bend;
    // RGB 三通道色散偏移
    vec2 disp = vec2(radDir.x / aspect, radDir.y) * radiusY * (0.042 * rimT * rimT);
    vec2 baseUv = vec2(uLensX, 0.5) + flatOffset - refractShift;
    float cr = sampleIn(baseUv + disp).r;
    float cg = sampleIn(baseUv).g;
    float cb = sampleIn(baseUv - disp).b;
    colIn = vec3(cr, cg, cb);
    // 玻璃厚边缘微暗折射带 + 清透蓝白折射光泽
    colIn *= mix(1.0, 0.87, smoothstep(0.76, 1.0, r));
    colIn += vec3(0.14, 0.20, 0.30) * pow(rimT, 2.4) * 0.45;
  }

  // 菲涅尔边缘高光（Fresnel）
  float fresnel = pow(clamp(r, 0.0, 1.0), 3.6);
  vec3 rimGlow = vec3(1.0, 0.99, 0.97) * fresnel * (0.48 + 0.12 * uHover);

  // 左上弧形玻璃主高光 + 右下柔反光
  vec2 hp1 = (p - vec2(-0.34, 0.42)) * vec2(1.4, 2.6);
  float specTop = smoothstep(0.46, 0.08, length(hp1)) * 0.46;
  vec2 hp2 = (p - vec2(0.32, -0.48)) * vec2(1.6, 3.0);
  float specBot = smoothstep(0.42, 0.08, length(hp2)) * 0.22;

  // 极细玻璃外框高光线
  float glassRim = smoothstep(0.93, 0.985, r) * (1.0 - smoothstep(0.985, 1.01, r)) * 0.65;

  colIn = colIn + rimGlow + vec3(1.0) * (specTop + glassRim) + vec3(0.82, 0.92, 1.0) * specBot;

  vec3 finalCol = mix(colOut, colIn, mask);
  outColor = vec4(clamp(finalCol, 0.0, 1.0), 1.0);
}`;

// ===== 像素画双世界绘制器（176×50）=====
function createPixelPainter() {
  const mk = () => {
    const c = document.createElement('canvas');
    c.width = PW; c.height = PH;
    const g = c.getContext('2d', { alpha: true });
    g.imageSmoothingEnabled = false;
    return { c, g };
  };
  const albOut = mk(), emOut = mk(), albIn = mk(), emIn = mk();

  // 辅助画笔：支持 X 轴安全环绕绘制
  const px = (g, x, y, w, h, col) => {
    g.fillStyle = col;
    const rx = Math.round(x), ry = Math.round(y), rw = Math.round(w), rh = Math.round(h);
    if (rx >= 0 && rx + rw <= PW) { g.fillRect(rx, ry, rw, rh); return; }
    for (let dx = 0; dx < rw; dx++) {
      const wx = wrapX(rx + dx);
      g.fillRect(wx, ry, 1, rh);
    }
  };

  // 画固定场景（两套世界共用几何结构，镜内加全彩高饱和与专属彩蛋发光）
  function drawBackdrop(g, eg, isIn, tSec) {
    g.clearRect(0, 0, PW, PH);
    eg.clearRect(0, 0, PW, PH);
    // 背景用 alpha=0.88（<0.92），前景主角用 alpha=1.0（>0.92），让着色器精准只给主角描 1px 边！
    const bgA = isIn ? 0.88 : 0.88;

    // 统一天空/墙体分段渐变（五幕平滑过渡）
    const fillZone = (x0, x1, topC, botC, floorC) => {
      const w = x1 - x0;
      const grad = g.createLinearGradient(0, 0, 0, GROUND);
      grad.addColorStop(0, topC);
      grad.addColorStop(1, botC);
      g.globalAlpha = bgA;
      g.fillStyle = grad;
      g.fillRect(x0, 0, w, GROUND);
      g.fillStyle = floorC;
      g.fillRect(x0, GROUND, w, PH - GROUND);
      // 统一地平线
      g.fillStyle = isIn ? '#2B2F42' : '#858B97';
      g.fillRect(x0, GROUND, w, 1);
      g.globalAlpha = 1;
    };

    // 幕 1：07:00 卡昂早公寓（0..49）
    fillZone(0, 49, isIn ? '#FCE1B6' : '#DCE0E6', isIn ? '#F7C18E' : '#C8CDD6', isIn ? '#A67856' : '#9CA3AF');
    // 幕 2：08:15 6B 公交 & 校园（49..74）
    fillZone(49, 74, isIn ? '#7EC8F2' : '#D4D9E2', isIn ? '#BBE4FA' : '#C4CAD4', isIn ? '#49566B' : '#8F96A3');
    // 幕 3：14:00 Basic-Fit 健身房（74..102）
    fillZone(74, 102, isIn ? '#2F3448' : '#D0D5DE', isIn ? '#464D66' : '#BFC6D1', isIn ? '#323542' : '#8B929E');
    // 幕 4：17:00 傍晚写 AI 代码（102..127）
    fillZone(102, 127, isIn ? '#2D284D' : '#CBD1DC', isIn ? '#5B3F6E' : '#BBC2CE', isIn ? '#4E435A' : '#8A919E');
    // 幕 5：20:30 夜公寓 & 22:45 梦境球（127..176）
    fillZone(127, 176, isIn ? '#141530' : '#C5CCD7', isIn ? '#292252' : '#B5BCC9', isIn ? '#1B1A33' : '#828996');

    g.globalAlpha = bgA;

    // ===== 幕 1 细节：卡昂早公寓（x=0..49）=====
    // 百叶窗（x=5..19, y=7..25）
    px(g, 5, 7, 14, 18, isIn ? '#F5D598' : '#EBEEF2');
    px(g, 4, 6, 16, 1, isIn ? '#8C5B38' : '#7A818E');
    px(g, 4, 25, 16, 1, isIn ? '#8C5B38' : '#7A818E');
    for (let sy = 9; sy < 24; sy += 3) {
      px(g, 5, sy, 14, 1, isIn ? '#C98942' : '#B5BCC8');
    }
    // 墙画（镜外素描框 / 镜内霓虹 CAEN AI 发光画）
    px(g, 24, 9, 13, 10, isIn ? '#191830' : '#AEB5C2');
    px(g, 25, 10, 11, 8, isIn ? '#271E47' : '#D5DAE2');
    if (isIn) {
      // 霓虹画发光线条
      px(eg, 26, 12, 3, 4, '#FF4D8D');
      px(eg, 30, 12, 2, 4, '#2EE6D6');
      px(eg, 33, 12, 2, 4, '#FFD166');
      px(g, 26, 12, 3, 4, '#FF6FA8');
      px(g, 30, 12, 2, 4, '#4AF2E2');
      px(g, 33, 12, 2, 4, '#FFE08A');
    } else {
      px(g, 27, 13, 7, 2, '#9299A6');
    }
    // 早餐桌 + 咖啡杯（x=36..47）
    px(g, 35, 31, 12, 2, isIn ? '#8B5A3C' : '#858C98');
    px(g, 37, 33, 1, 7, isIn ? '#6E442B' : '#7A818E');
    px(g, 45, 33, 1, 7, isIn ? '#6E442B' : '#7A818E');
    px(g, 39, 27, 4, 4, isIn ? '#FFF8EE' : '#E3E7ED');
    px(g, 40, 28, 2, 1, isIn ? '#6B3E26' : '#8A919E');
    // 咖啡爆星彩蛋（镜内）
    const stPhase = Math.floor(tSec * 4) % 4;
    if (isIn) {
      const s1y = 23 - (stPhase % 2);
      const s2y = 21 - ((stPhase + 1) % 2);
      px(g, 40, s1y, 1, 1, '#FFE66D'); px(eg, 40, s1y, 1, 1, '#FFD166');
      px(g, 43, s2y, 1, 1, '#FFF3B0'); px(eg, 43, s2y, 1, 1, '#FFB703');
      px(g, 38, 24 - (stPhase % 2), 1, 1, '#FF8FA3'); px(eg, 38, 24 - (stPhase % 2), 1, 1, '#FF5C8A');
    } else {
      px(g, 40, 24 - (stPhase % 2), 1, 2, '#AEB5C2');
    }

    // ===== 幕 2 细节：6B 公交 → Campus 2（x=49..74）=====
    // 车厢顶栏 + 扶手杆
    px(g, 49, 4, 25, 3, isIn ? '#24344D' : '#8B929E');
    px(g, 49, 9, 25, 1, isIn ? '#94A3B8' : '#9AA1AD');
    // 公交车窗 + 流动校园树影
    px(g, 51, 11, 21, 15, isIn ? '#9AD8FA' : '#E2E6EC');
    const treeOff = Math.floor(tSec * 14) % 12;
    for (let tx = 51 + (12 - treeOff); tx < 71; tx += 12) {
      px(g, tx, 18, 4, 6, isIn ? '#48A868' : '#B8C0CC');
      px(g, tx + 1, 24, 2, 2, isIn ? '#7C5438' : '#9EA5B2');
    }
    // 6B 发光车牌灯（镜内琥珀霓虹）
    px(g, 52, 5, 6, 3, isIn ? '#181E2E' : '#737A86');
    if (isIn) {
      px(g, 53, 6, 4, 1, '#FFAA2B');
      px(eg, 53, 6, 4, 1, '#FF9500');
    }
    // 摇摆拉环
    const sway = Math.round(Math.sin(tSec * 3.5));
    for (const hx of [55, 65]) {
      px(g, hx, 10, 1, 4, isIn ? '#64748B' : '#858C98');
      px(g, hx - 1 + sway, 14, 3, 2, isIn ? '#FF6B4A' : '#99A0AC');
    }
    // 公交座椅
    px(g, 50, 32, 6, 8, isIn ? '#2E62B8' : '#969DAA');
    px(g, 67, 32, 6, 8, isIn ? '#2E62B8' : '#969DAA');

    // ===== 幕 3 细节：Basic-Fit 健身房（x=74..102）=====
    // Basic-Fit 标志性顶部珊瑚橙灯带（镜内发光）
    px(g, 75, 5, 26, 2, isIn ? '#FF4D2D' : '#9AA1AE');
    if (isIn) px(eg, 76, 5, 24, 2, '#FF5C38');
    // 健身房大镜面 + 深蹲架立柱
    px(g, 77, 11, 22, 20, isIn ? '#3A4259' : '#D9DEE6');
    px(g, 79, 12, 2, 28, isIn ? '#1E2230' : '#868D99');
    px(g, 95, 12, 2, 28, isIn ? '#1E2230' : '#868D99');
    // 杠铃横杆 + 杠铃片
    px(g, 78, 22, 20, 1, isIn ? '#CBD5E1' : '#9299A6');
    px(g, 77, 19, 2, 7, isIn ? '#FF4D2D' : '#7E8592');
    px(g, 97, 19, 2, 7, isIn ? '#FF4D2D' : '#7E8592');
    // 3L 蓝色水壶（右下）
    px(g, 98, 34, 3, 6, isIn ? '#22B8CF' : '#9AA1AE');
    if (isIn) px(eg, 99, 35, 1, 4, '#38D9EE');

    // ===== 幕 4 细节：17:00 傍晚写 AI 代码（x=102..127）=====
    // 昼夜渐变窗（落日珊瑚 → 深蓝暮色）
    px(g, 104, 7, 10, 14, isIn ? '#382B66' : '#DCE0E8');
    if (isIn) {
      px(g, 104, 15, 10, 6, '#F27955');
      px(g, 107, 17, 4, 2, '#FFD166');
      px(eg, 107, 17, 4, 2, '#FF9E64');
    }
    // 书桌 + 双屏代码显示器
    px(g, 105, 31, 20, 2, isIn ? '#6E5044' : '#878E9A');
    px(g, 107, 33, 1, 7, isIn ? '#4F3930' : '#7C8390');
    px(g, 123, 33, 1, 7, isIn ? '#4F3930' : '#7C8390');
    // 显示器框（x=114..123, y=22..30）
    px(g, 114, 22, 10, 8, isIn ? '#191B28' : '#7D8491');
    px(g, 115, 23, 8, 6, isIn ? '#231D42' : '#D2D7E0');
    px(g, 118, 30, 2, 1, isIn ? '#4A5168' : '#858C98');
    // 镜内彩蛋：代码屏变眨眼橘猫 + 17 点暖黄台灯
    if (isIn) {
      const blink = (Math.floor(tSec * 2.2) % 7) === 0;
      // 屏幕里的橘猫头 + 耳朵
      px(g, 116, 25, 6, 4, '#FF9F43');
      px(g, 116, 24, 2, 1, '#FF9F43');
      px(g, 120, 24, 2, 1, '#FF9F43');
      if (!blink) {
        px(g, 117, 26, 1, 1, '#FFF3B0'); px(eg, 117, 26, 1, 1, '#FFE66D');
        px(g, 120, 26, 1, 1, '#FFF3B0'); px(eg, 120, 26, 1, 1, '#FFE66D');
      } else {
        px(g, 117, 26, 1, 1, '#9A4D12');
        px(g, 120, 26, 1, 1, '#9A4D12');
      }
      // 17:00 暖黄台灯
      px(g, 106, 24, 4, 2, '#FFD166');
      px(eg, 106, 25, 4, 2, '#FFB703');
      px(g, 108, 26, 1, 5, '#D4A373');
    } else {
      px(g, 116, 25, 6, 1, '#A4ABB8');
      px(g, 116, 27, 4, 1, '#A4ABB8');
      px(g, 107, 24, 3, 2, '#99A0AC');
      px(g, 108, 26, 1, 5, '#8A919E');
    }

    // ===== 幕 5 细节：20:30 夜公寓 & 22:45 梦境球（x=127..176）=====
    // 练字看书夜桌（x=129..142）
    px(g, 129, 32, 12, 2, isIn ? '#43385C' : '#858C98');
    px(g, 132, 30, 6, 2, isIn ? '#F8F2E4' : '#DCE0E8'); // 摊开的书本
    // 小床（x=150..172）
    px(g, 150, 35, 22, 5, isIn ? '#312E59' : '#969DAA');
    px(g, 151, 33, 5, 2, isIn ? '#E2D9F3' : '#DFE3EA'); // 枕头
    px(g, 156, 33, 15, 4, isIn ? '#5B4B99' : '#B0B7C4'); // 被子

    // 星空 + 弯月 + 漂浮云朵 + 星尘灵蝶（镜内梦境球）
    const tw = Math.floor(tSec * 3);
    const stars = [[133, 8], [142, 6], [149, 12], [160, 7], [169, 10], [172, 17], [138, 16]];
    for (let i = 0; i < stars.length; i++) {
      const [sx, sy] = stars[i];
      const on = ((tw + i) % 3) !== 0;
      if (isIn) {
        px(g, sx, sy, 1, 1, on ? '#FFF6CC' : '#9F8FEF');
        if (on) px(eg, sx, sy, 1, 1, '#C7B8FF');
      } else {
        px(g, sx, sy, 1, 1, '#A6ADB9');
      }
    }

    // 弯月（x=159, y=11）
    if (isIn) {
      px(g, 159, 10, 4, 6, '#FFE680');
      px(g, 161, 11, 3, 4, '#141530');
      px(eg, 159, 10, 3, 6, '#FFD166');
      // 柔和紫云
      px(g, 145, 20, 10, 3, '#4B3E80');
      px(g, 147, 19, 6, 1, '#6859A8');
      px(g, 163, 22, 9, 3, '#4B3E80');
      // 星尘灵蝶绕弯月飞行
      const ang = tSec * 1.9;
      const bx = Math.round(160 + Math.cos(ang) * 9);
      const by = Math.round(14 + Math.sin(ang * 1.5) * 4);
      const wing = (Math.floor(tSec * 10) % 2) === 0 ? 1 : 0;
      px(g, bx - 1, by - wing, 1, 2, '#6FFFE9');
      px(g, bx + 1, by - wing, 1, 2, '#D896FF');
      px(eg, bx - 1, by - wing, 3, 2, '#72EFDD');
    } else {
      // 镜外 22:45 飘 Zzz
      const zy = 26 - (Math.floor(tSec * 2) % 4);
      px(g, 158, zy, 3, 1, '#7D8491');
      px(g, 159, zy + 1, 1, 1, '#7D8491');
      px(g, 158, zy + 2, 3, 1, '#7D8491');
    }

    g.globalAlpha = 1;
  }

  // 主角锁在球心 lensPx（同姿跨幕溶解：x=49 / 74 / 102 / 127），alpha=1.0 触发 1px 前景描边！
  function drawHero(g, eg, lensPx, isIn, tSec) {
    const cx = wrapX(Math.round(lensPx));
    const bob = Math.round(Math.sin(tSec * 4.2) * 0.6);
    const y0 = GROUND - 15 + bob;

    // 确定当前所处幕（0..4）
    const act = cx < ACT_CUTS[0] ? 0 : cx < ACT_CUTS[1] ? 1 : cx < ACT_CUTS[2] ? 2 : cx < ACT_CUTS[3] ? 3 : 4;
    const isDreamSleep = cx >= 158; // 22:00+ 熄灯进入梦境球，无缝衔接 07:00 传送门

    const skin = isIn ? '#FAD3B2' : '#D5D9E0';
    const hair = isIn ? '#1E2130' : '#5F6673';
    const topCol = isIn
      ? (act === 0 ? '#5B6FD6' : act === 1 ? '#2F6BEA' : act === 2 ? '#FF4D2D' : act === 3 ? '#7C3AED' : '#4C5B9E')
      : '#858C99';
    const pants = isIn ? '#242B3D' : '#6F7682';

    if (isDreamSleep) {
      // 22:45 梦境球睡姿：蜷缩漂浮/安睡 + 头顶满格绿电
      px(g, cx - 4, GROUND - 9, 4, 4, skin);
      px(g, cx - 5, GROUND - 10, 4, 2, hair);
      px(g, cx, GROUND - 8, 6, 4, topCol);
      if (isIn) {
        // 满格绿电（头顶漂浮）
        const by = GROUND - 20 + Math.round(Math.sin(tSec * 2.6));
        px(g, cx - 4, by, 8, 4, '#18242E');
        px(g, cx + 4, by + 1, 1, 2, '#94A3B8');
        px(g, cx - 3, by + 1, 6, 2, '#22C55E');
        px(eg, cx - 3, by + 1, 6, 2, '#4ADE80');
      }
      return;
    }

    // 站/坐统一清晰像素剪影（头 + 发 + 身体 + 腿）
    px(g, cx - 2, y0, 5, 2, hair);        // 头发
    px(g, cx - 2, y0 + 2, 5, 4, skin);    // 脸
    px(g, cx - 1, y0 + 3, 1, 1, '#1A1C26'); // 眼
    px(g, cx + 1, y0 + 3, 1, 1, '#1A1C26');
    px(g, cx - 3, y0 + 6, 7, 5, topCol);  // 上衣
    px(g, cx - 2, y0 + 11, 2, 4, pants);  // 左腿
    px(g, cx + 1, y0 + 11, 2, 4, pants);  // 右腿

    // 各幕专属彩蛋道具（镜内发光！）
    if (act === 0) {
      // 早公寓：手捧咖啡 + 头顶红闪低电（镜内）
      px(g, cx + 4, y0 + 7, 2, 3, isIn ? '#FFF8EE' : '#D5D9E0');
      if (isIn) {
        const redOn = (Math.floor(tSec * 3.5) % 2) === 0;
        px(g, cx - 3, y0 - 7, 7, 4, '#241822');
        px(g, cx + 4, y0 - 6, 1, 2, '#A0AEC0');
        if (redOn) {
          px(g, cx - 2, y0 - 6, 2, 2, '#FF3B30');
          px(eg, cx - 2, y0 - 6, 2, 2, '#FF4D4F');
        }
      }
    } else if (act === 1) {
      // 6B 公交：镜内青色降噪耳机 + 音符
      if (isIn) {
        px(g, cx - 3, y0 + 1, 1, 4, '#22D3EE');
        px(g, cx + 3, y0 + 1, 1, 4, '#22D3EE');
        px(g, cx - 2, y0 - 1, 5, 1, '#22D3EE');
        px(eg, cx - 3, y0 + 2, 1, 2, '#38BDF8');
        px(eg, cx + 3, y0 + 2, 1, 2, '#38BDF8');
        // 飘升音符
        const ny = y0 - 5 - (Math.floor(tSec * 5) % 4);
        px(g, cx + 5, ny, 2, 2, '#5EEAD4');
        px(eg, cx + 5, ny, 2, 2, '#2DD4BF');
        px(g, cx - 6, y0 - 4 - ((Math.floor(tSec * 5) + 2) % 4), 2, 2, '#93C5FD');
        px(eg, cx - 6, y0 - 4 - ((Math.floor(tSec * 5) + 2) % 4), 2, 2, '#60A5FA');
      }
    } else if (act === 2) {
      // Basic-Fit 健身房：举起哑铃/杠铃 + 镜内金色力量火花
      const lift = Math.round(Math.sin(tSec * 5.2) * 1.6);
      px(g, cx - 6, y0 + 4 - lift, 13, 1, isIn ? '#E2E8F0' : '#9AA1AE');
      px(g, cx - 7, y0 + 2 - lift, 2, 5, isIn ? '#FF4D2D' : '#7D8491');
      px(g, cx + 6, y0 + 2 - lift, 2, 5, isIn ? '#FF4D2D' : '#7D8491');
      if (isIn && lift > 0) {
        px(g, cx - 7, y0 - 1, 1, 1, '#FFD166'); px(eg, cx - 7, y0 - 1, 1, 1, '#FFB703');
        px(g, cx + 7, y0 - 1, 1, 1, '#FFD166'); px(eg, cx + 7, y0 - 1, 1, 1, '#FFB703');
        px(g, cx, y0 - 4, 1, 1, '#FF8FA3'); px(eg, cx, y0 - 4, 1, 1, '#FF4D2D');
      }
    } else if (act === 3) {
      // 傍晚写 AI 代码：头顶掉电 / 专注脉冲电池（镜内）
      if (isIn) {
        const pulse = (Math.floor(tSec * 3) % 2) === 0;
        px(g, cx - 3, y0 - 7, 7, 4, '#1F1B33');
        px(g, cx + 4, y0 - 6, 1, 2, '#94A3B8');
        px(g, cx - 2, y0 - 6, 3, 2, pulse ? '#F59E0B' : '#EF4444');
        px(eg, cx - 2, y0 - 6, 3, 2, pulse ? '#FBBF24' : '#FF4D4F');
      }
    } else {
      // 20:30 夜公寓：头顶暖心小房子 + 灵蝶靠近
      if (isIn) {
        const hy = y0 - 8 + Math.round(Math.sin(tSec * 2.8));
        px(g, cx - 2, hy + 2, 5, 3, '#E9D5FF');
        px(g, cx - 3, hy + 1, 7, 1, '#C084FC');
        px(g, cx - 1, hy, 3, 1, '#C084FC');
        px(g, cx, hy + 3, 1, 2, '#FFD166');
        px(eg, cx, hy + 3, 1, 2, '#FFE066');
      }
    }
  }

  function paint(lensNorm, tSec) {
    const lensPx = wrap01(lensNorm) * PW;
    drawBackdrop(albOut.g, emOut.g, false, tSec);
    drawHero(albOut.g, emOut.g, lensPx, false, tSec);
    drawBackdrop(albIn.g, emIn.g, true, tSec);
    drawHero(albIn.g, emIn.g, lensPx, true, tSec);
    return { albOut: albOut.c, emOut: emOut.c, albIn: albIn.c, emIn: emIn.c };
  }

  return { paint };
}

// ===== WebGL2 渲染管线封装 =====
function createGLRenderer(canvas) {
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: false, powerPreference: 'high-performance' });
  if (!gl) return null;

  const compile = (type, src) => {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      console.error('JellyGL shader:', gl.getShaderInfoLog(s));
      gl.deleteShader(s);
      return null;
    }
    return s;
  };
  const link = (vsSrc, fsSrc) => {
    const vs = compile(gl.VERTEX_SHADER, vsSrc), fs = compile(gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    const p = gl.createProgram();
    gl.attachShader(p, vs); gl.attachShader(p, fs); gl.linkProgram(p);
    gl.deleteShader(vs); gl.deleteShader(fs);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      console.error('JellyGL link:', gl.getProgramInfoLog(p));
      gl.deleteProgram(p);
      return null;
    }
    return p;
  };

  const pWorld = link(VS_QUAD, FS_WORLD);
  const pBlur = link(VS_QUAD, FS_BLUR);
  const pComp = link(VS_QUAD, FS_COMPOSITE);
  if (!pWorld || !pBlur || !pComp) return null;

  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  const vbo = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

  const mkTex = (w, h, filter) => {
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    return t;
  };
  const mkFBO = (w, h, filter) => {
    const tex = mkTex(w, h, filter);
    const fbo = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    return { fbo, tex, w, h };
  };

  const tAlbOut = mkTex(PW, PH, gl.NEAREST);
  const tEmOut = mkTex(PW, PH, gl.NEAREST);
  const tAlbIn = mkTex(PW, PH, gl.NEAREST);
  const tEmIn = mkTex(PW, PH, gl.NEAREST);

  const fboOut = mkFBO(PW, PH, gl.NEAREST);
  const fboIn = mkFBO(PW, PH, gl.NEAREST);
  const fboBlurA = mkFBO(PW, PH, gl.LINEAR);
  const fboBlurB = mkFBO(PW, PH, gl.LINEAR);

  const upload = (tex, src) => {
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, src);
  };

  const uW = { alb: gl.getUniformLocation(pWorld, 'uAlbedo'), em: gl.getUniformLocation(pWorld, 'uEmissive'), sz: gl.getUniformLocation(pWorld, 'uTexSize'), mode: gl.getUniformLocation(pWorld, 'uMode') };
  const uB = { tex: gl.getUniformLocation(pBlur, 'uTex'), dir: gl.getUniformLocation(pBlur, 'uDir') };
  const uC = { out: gl.getUniformLocation(pComp, 'uOut'), inn: gl.getUniformLocation(pComp, 'uIn'), blm: gl.getUniformLocation(pComp, 'uBloom'), res: gl.getUniformLocation(pComp, 'uRes'), lx: gl.getUniformLocation(pComp, 'uLensX'), st: gl.getUniformLocation(pComp, 'uStretch'), hv: gl.getUniformLocation(pComp, 'uHover') };

  function renderFrame(pix, lensX, stretch, hover) {
    gl.bindVertexArray(vao);
    if (pix) {
      upload(tAlbOut, pix.albOut);
      upload(tEmOut, pix.emOut);
      upload(tAlbIn, pix.albIn);
      upload(tEmIn, pix.emIn);

      // Pass 1a: 镜外 FBO
      gl.bindFramebuffer(gl.FRAMEBUFFER, fboOut.fbo);
      gl.viewport(0, 0, PW, PH);
      gl.useProgram(pWorld);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tAlbOut); gl.uniform1i(uW.alb, 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tEmOut); gl.uniform1i(uW.em, 1);
      gl.uniform2f(uW.sz, PW, PH);
      gl.uniform1i(uW.mode, 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Pass 1b: 镜内 FBO
      gl.bindFramebuffer(gl.FRAMEBUFFER, fboIn.fbo);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tAlbIn);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, tEmIn);
      gl.uniform1i(uW.mode, 1);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      // Pass 2: 镜内发光分离高斯泛光（H + V）
      gl.useProgram(pBlur);
      gl.bindFramebuffer(gl.FRAMEBUFFER, fboBlurA.fbo);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tEmIn); gl.uniform1i(uB.tex, 0);
      gl.uniform2f(uB.dir, 1.35 / PW, 0.0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);

      gl.bindFramebuffer(gl.FRAMEBUFFER, fboBlurB.fbo);
      gl.bindTexture(gl.TEXTURE_2D, fboBlurA.tex);
      gl.uniform2f(uB.dir, 0.0, 1.35 / PH);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }

    // Pass 3: 果冻透镜 + X 轴周期传送门合成到主屏
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.useProgram(pComp);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, fboOut.tex); gl.uniform1i(uC.out, 0);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, fboIn.tex); gl.uniform1i(uC.inn, 1);
    gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, fboBlurB.tex); gl.uniform1i(uC.blm, 2);
    gl.uniform2f(uC.res, canvas.width, canvas.height);
    gl.uniform1f(uC.lx, wrap01(lensX));
    gl.uniform1f(uC.st, clamp(stretch, -0.22, 0.22));
    gl.uniform1f(uC.hv, hover);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  function destroy() {
    [tAlbOut, tEmOut, tAlbIn, tEmIn, fboOut.tex, fboIn.tex, fboBlurA.tex, fboBlurB.tex].forEach(t => gl.deleteTexture(t));
    [fboOut.fbo, fboIn.fbo, fboBlurA.fbo, fboBlurB.fbo].forEach(f => gl.deleteFramebuffer(f));
    [pWorld, pBlur, pComp].forEach(p => gl.deleteProgram(p));
    gl.deleteBuffer(vbo);
    gl.deleteVertexArray(vao);
  }

  return { renderFrame, destroy };
}

// ===== 对外挂载组件：createJellyDay({ onScrub }) =====
export function createJellyDay({ onScrub } = {}) {
  const wrap = document.createElement('div');
  wrap.className = 'jd-wrap';
  wrap.setAttribute('data-no-i18n', '');
  wrap.setAttribute('role', 'slider');
  wrap.setAttribute('tabindex', '0');
  wrap.setAttribute('aria-label', '双世界果冻时间胶囊（拖拽、滚轮或方向键探索全天，双击回现在）');
  wrap.setAttribute('aria-valuemin', String(MIN_T));
  wrap.setAttribute('aria-valuemax', String(MAX_T));

  const pill = document.createElement('div');
  pill.className = 'jd-pill';
  const canvas = document.createElement('canvas');
  canvas.className = 'jd-cv';
  pill.append(canvas);

  // 下沿暗色时间胶囊（跟随球心水平移动，并在接近传送门边缘时平滑折返）
  const tag = document.createElement('span');
  tag.className = 'jd-tag';
  const dot = document.createElement('i');
  const tagTxt = document.createElement('b');
  tag.append(dot, tagTxt);

  wrap.append(pill, tag);

  const painter = createPixelPainter();
  let glr = null;
  let ctx2d = null;
  let glTimer = 0;

  const nowMin = () => {
    const d = new Date();
    return clamp(d.getHours() * 60 + d.getMinutes(), MIN_T, MAX_T);
  };

  let lockedLive = true;
  let targetU = minutesToNorm(nowMin());
  let posU = targetU;
  let velU = 0;
  let stretch = 0;
  let stretchVel = 0;
  let dragging = false;
  let hover = 0;
  let hoverTarget = 0;
  let lastPaintT = 0;
  let lastTagMin = -1;
  let rafId = 0;
  let alive = true;
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  function resize() {
    const rect = pill.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(176, Math.round(rect.width * dpr));
    const h = Math.max(50, Math.round(rect.height * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      lastPaintT = 0;
    }
  }

  function notify(u, isLive) {
    const m = normToMinutes(u);
    wrap.setAttribute('aria-valuenow', String(m));
    wrap.setAttribute('aria-valuetext', fmtTime(m));
    if (m !== lastTagMin) {
      lastTagMin = m;
      tagTxt.textContent = fmtTime(m);
      if (onScrub) onScrub(m, isLive);
    }
    tag.classList.toggle('live', isLive);
    // 跟随球心位置（留 14% 边界安全区，避免暗色胶囊超出药丸弧边）
    const pct = clamp(wrap01(u) * 100, 12, 88);
    tag.style.left = pct.toFixed(2) + '%';
  }

  function stepTo(nextU, isLive = false) {
    lockedLive = isLive;
    targetU = wrap01(nextU);
    if (reduced()) {
      posU = targetU;
      velU = 0;
      stretch = 0;
    }
    lastPaintT = 0;
  }

  // 指针拖拽（支持跨越左右边缘的无限周期循环！）
  let dragStartX = 0, dragStartU = 0, prevPtrX = 0;
  pill.addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    e.preventDefault();
    dragging = true;
    lockedLive = false;
    wrap.classList.add('dragging');
    pill.setPointerCapture(e.pointerId);
    const rect = pill.getBoundingClientRect();
    const clickU = clamp((e.clientX - rect.left) / Math.max(1, rect.width), 0, 1);
    dragStartX = prevPtrX = e.clientX;
    dragStartU = clickU;
    targetU = clickU;
    lastPaintT = 0;
  });
  pill.addEventListener('pointermove', e => {
    if (!dragging) return;
    const rect = pill.getBoundingClientRect();
    const du = (e.clientX - dragStartX) / Math.max(1, rect.width);
    const instDx = (e.clientX - prevPtrX) / Math.max(1, rect.width);
    prevPtrX = e.clientX;
    targetU = wrap01(dragStartU + du);
    stretchVel += instDx * 4.2;
    lastPaintT = 0;
  });
  const endDrag = () => {
    if (!dragging) return;
    dragging = false;
    wrap.classList.remove('dragging');
  };
  pill.addEventListener('pointerup', endDrag);
  pill.addEventListener('pointercancel', endDrag);

  // 双击瞬间弹回真实当前时间
  pill.addEventListener('dblclick', () => {
    stepTo(minutesToNorm(nowMin()), true);
    if (onScrub) onScrub(nowMin(), true);
  });

  // 滚轮丝滑拨动（跨午夜无缝循环）
  wrap.addEventListener('wheel', e => {
    e.preventDefault();
    const delta = (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY);
    const step = (delta > 0 ? 1 : -1) * 0.018;
    stepTo(targetU + step, false);
    stretchVel += step * 3.8;
  }, { passive: false });

  // 方向键控制（←/→ 15 分钟，Home 回现在）
  wrap.addEventListener('keydown', e => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowUp') {
      e.preventDefault();
      stepTo(targetU + 15 / SPAN_T, false);
      stretchVel += 0.12;
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') {
      e.preventDefault();
      stepTo(targetU - 15 / SPAN_T, false);
      stretchVel -= 0.12;
    } else if (e.key === 'Home' || e.key === 'Escape') {
      e.preventDefault();
      stepTo(minutesToNorm(nowMin()), true);
      if (onScrub) onScrub(nowMin(), true);
    }
  });

  wrap.addEventListener('pointerenter', () => { hoverTarget = 1; });
  wrap.addEventListener('pointerleave', () => { hoverTarget = 0; });

  const ro = new ResizeObserver(resize);
  ro.observe(pill);

  let peeking = false;
  let lastFrame = performance.now();
  function loop(now) {
    if (!alive) return;
    rafId = requestAnimationFrame(loop);
    if (document.hidden) { lastFrame = now; return; }

    const dt = Math.min(0.05, Math.max(0.001, (now - lastFrame) / 1000));
    lastFrame = now;

    // 锁定实时模式时，跟随真实时钟缓慢前行
    if (lockedLive && !dragging) {
      targetU = minutesToNorm(nowMin());
    }

    // 弹簧物理沿最短周期路径追踪 targetU
    let diff = targetU - posU;
    diff = ((diff + 0.5) % 1 + 1) % 1 - 0.5;
    if (reduced()) {
      posU = targetU;
      velU = 0;
      stretch = 0;
    } else {
      const k = dragging ? 260 : 170;
      const damp = dragging ? 24 : 16;
      velU += (diff * k - velU * damp) * dt;
      posU = wrap01(posU + velU * dt);

      // 果冻形变二阶弹簧（拖动拉伸 / 松手 Q 弹回正）
      const targetStretch = clamp(velU * 0.28, -0.20, 0.20);
      stretchVel += ((targetStretch - stretch) * 210 - stretchVel * 14) * dt;
      stretch = clamp(stretch + stretchVel * dt, -0.22, 0.22);
    }
    hover += (hoverTarget - hover) * Math.min(1, dt * 10);

    notify(posU, lockedLive || peeking);

    // 静止时像素层按 12fps 刷新（正宗像素动画韵律 + 极低 GPU 占用）；拖拽/弹跳时满帧渲染
    const activeMotion = dragging || Math.abs(velU) > 0.002 || Math.abs(stretch) > 0.003 || Math.abs(hoverTarget - hover) > 0.02;
    const pixInterval = reduced() ? 1000 : (activeMotion ? 33 : 85);
    let pix = null;
    if (now - lastPaintT >= pixInterval || lastPaintT === 0) {
      lastPaintT = now;
      pix = painter.paint(posU, reduced() ? 0 : now / 1000);
    }

    if (glr) {
      if (pix || activeMotion) glr.renderFrame(pix, posU, stretch, hover);
    } else if (ctx2d && (pix || activeMotion)) {
      // 2D 兜底渲染
      const p = pix || painter.paint(posU, now / 1000);
      ctx2d.imageSmoothingEnabled = false;
      ctx2d.drawImage(p.albOut, 0, 0, canvas.width, canvas.height);
      const cx = posU * canvas.width, cy = canvas.height / 2, r = canvas.height * 0.45;
      ctx2d.save();
      ctx2d.beginPath(); ctx2d.arc(cx, cy, r, 0, Math.PI * 2); ctx2d.clip();
      ctx2d.drawImage(p.albIn, 0, 0, canvas.width, canvas.height);
      ctx2d.restore();
    }
  }

  resize();
  notify(posU, true);
  // 等浏览器完成首屏绘制（双 rAF + 120ms）再编译 WebGL2 着色器，避免拖慢 First Paint / FCP
  rafId = requestAnimationFrame(() => {
    if (!alive) return;
    rafId = requestAnimationFrame(() => {
      if (!alive) return;
      glTimer = setTimeout(() => {
        glTimer = 0;
        if (!alive) return;
        resize();
        glr = createGLRenderer(canvas);
        ctx2d = glr ? null : canvas.getContext('2d');
        lastPaintT = 0;
        rafId = requestAnimationFrame(loop);
      }, 120);
    });
  });

  return {
    el: wrap,
    snapLive() { peeking = false; stepTo(minutesToNorm(nowMin()), true); },
    // 悬停日程行时让果冻球轻盈飞过去预览那一幕（不改 live 锁，移开后自动滑回现在）
    peekMin(min) {
      if (dragging) return;
      if (min == null) { if (!peeking) return; peeking = false; lockedLive = true; targetU = minutesToNorm(nowMin()); return; }
      const u = minutesToNorm(min);
      const d = ((u - posU + 0.5) % 1 + 1) % 1 - 0.5;
      peeking = true;
      lockedLive = false;
      targetU = u;
      stretchVel += clamp(d * 4.5, -1.8, 1.8);
    },
    destroy() {
      alive = false;
      clearTimeout(glTimer);
      cancelAnimationFrame(rafId);
      ro.disconnect();
      if (glr) glr.destroy();
    },
  };
}
