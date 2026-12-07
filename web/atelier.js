// Atelier Optique · 全局轻量交互引擎（零框架依赖、0 空闲开销）
// 1. Pointer Spotlight：单监听追踪当前悬停卡片，实时写 --px / --py / --at-o（Linear / Raycast 质感）
// 2. 自动排除已有自定义 ::before 装饰的容器（如 .gy-body）与触屏 / 减少动效模式。

const SEL = '.dp, .dw, .fx-card, .ls-col, .ln-route, .ln-today, .ln-wk, .ln-cd, .cv-chart, .cv-list, .cv-stats > article, .gy-wo, .gy-cap, .gy-wtl';

if (matchMedia('(hover: hover) and (pointer: fine)').matches && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  let active = null;
  let raf = 0, lastX = 0, lastY = 0;

  const update = () => {
    raf = 0;
    if (!active || !active.isConnected) { active = null; return; }
    const r = active.getBoundingClientRect();
    if (!r.width || !r.height) return;
    active.style.setProperty('--px', (lastX - r.left).toFixed(1) + 'px');
    active.style.setProperty('--py', (lastY - r.top).toFixed(1) + 'px');
  };

  document.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    lastX = e.clientX;
    lastY = e.clientY;
    const hit = e.target?.closest?.(SEL) || null;
    if (hit !== active) {
      if (active) active.style.setProperty('--at-o', '0');
      active = hit;
      if (active) {
        active.classList.add('at-lit');
        active.style.setProperty('--at-o', '1');
      }
    }
    if (active && !raf) raf = requestAnimationFrame(update);
  }, { passive: true });

  document.addEventListener('pointerleave', () => {
    if (active) { active.style.setProperty('--at-o', '0'); active = null; }
  });
}

// 3. 课程页 WIP ≤ 2 聚焦模式（无侵入式挂在 #/review 侧栏，不改 review.js）
function syncCourseWip() {
  if (!/^#\/(review|course)(\?|$)/.test(location.hash)) return;
  const rail = document.querySelector('.cv-rail');
  const rows = rail?.querySelector('.cv-rows');
  const heroTitle = document.querySelector('.cv-who h1')?.textContent?.trim();
  if (!rail || !rows || rail.querySelector('.cv-wip-bar')) return;

  const getPin = () => localStorage.getItem('wb-wip-course') || rows.querySelector('.cv-row b')?.firstChild?.textContent?.trim() || ''; // 没选过就当第一门（清单按权重排）
  const isOn = () => localStorage.getItem('wb-wip-on') === '1';

  const bar = document.createElement('div');
  bar.className = 'cv-wip-bar';
  const tog = document.createElement('button');
  tog.type = 'button';
  tog.className = 'cv-wip-tog';
  const pin = document.createElement('button');
  pin.type = 'button';
  pin.className = 'cv-wip-pinbtn';
  bar.append(tog, pin);
  rows.before(bar);

  const paintWip = () => {
    const pinned = getPin();
    const on = isOn();
    const cur = document.querySelector('.cv-who h1')?.textContent?.trim() || heroTitle || pinned;
    rows.classList.toggle('cv-wip-on', on);
    tog.classList.toggle('on', on);
    tog.textContent = on ? '🎯 WIP 聚焦：开' : '🎯 WIP 聚焦：关';
    pin.textContent = cur === pinned ? `✓ 主攻：${pinned}` : `设「${cur}」为主攻`;
    pin.disabled = cur === pinned;
    rows.querySelectorAll('.cv-row').forEach(btn => {
      const name = btn.querySelector('b')?.firstChild?.textContent?.trim() || btn.querySelector('b')?.textContent?.trim() || '';
      btn.classList.toggle('cv-wip-star', name === pinned);
    });
  };

  tog.onclick = () => { localStorage.setItem('wb-wip-on', isOn() ? '0' : '1'); paintWip(); };
  pin.onclick = () => {
    const cur = document.querySelector('.cv-who h1')?.textContent?.trim();
    if (cur) { localStorage.setItem('wb-wip-course', cur); localStorage.setItem('wb-wip-on', '1'); paintWip(); }
  };
  rows.addEventListener('click', () => setTimeout(paintWip, 50));
  paintWip();
}

const wipObs = new MutationObserver(() => syncCourseWip());
wipObs.observe(document.getElementById('app') || document.body, { childList: true, subtree: true });
window.addEventListener('hashchange', () => setTimeout(syncCourseWip, 60));
