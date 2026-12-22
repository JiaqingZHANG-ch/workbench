// 图文讲解页在 </body> 前引用：把正文高度报给外面的课程页，课程页照着给 iframe 定高（收的那头在 pages/lesson.js）
{
  // 量 body 不量 html：html 至少和 iframe 一样高，量它就只会越撑越高
  const tell = () => parent.postMessage({ lessonHeight: Math.ceil(document.body.getBoundingClientRect().height) }, '*');
  tell(); // 先报一次：iframe 在屏幕外时浏览器不给它渲染，ResizeObserver 要等滚到才响，课程页会以为没有这页
  new ResizeObserver(tell).observe(document.body);
}
