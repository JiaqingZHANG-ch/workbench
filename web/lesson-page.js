// 图文讲解页在 </body> 前引用：把正文高度报给外面的课程页，课程页照着给 iframe 定高（收的那头在 pages/lesson.js）
{
  // 量 body 不量 html：html 至少和 iframe 一样高，量它就只会越撑越高
  const tell = () => parent.postMessage({ lessonHeight: Math.ceil(document.body.getBoundingClientRect().height) }, '*');
  tell(); // 先报一次：iframe 在屏幕外时浏览器不给它渲染，ResizeObserver 要等滚到才响，课程页会以为没有这页
  new ResizeObserver(tell).observe(document.body);
  // 报完再加字体，字体来得慢也不耽误上面那次。样式到了、字到了各报一次：在屏幕外时 ResizeObserver 不响
  document.fonts.onloadingdone = tell;
  for (const f of ['noto-serif-sc', 'lxgw-wenkai']) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: `/fonts/${f}.css`, onload: tell }));
}
