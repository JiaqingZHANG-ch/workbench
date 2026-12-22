// 图文讲解页在 </body> 前引用：把正文高度报给外面的课程页，课程页照着给 iframe 定高（收的那头在 pages/lesson.js）
// 量 body 不量 html：html 至少和 iframe 一样高，量它就只会越撑越高
new ResizeObserver(() => parent.postMessage({ lessonHeight: Math.ceil(document.body.getBoundingClientRect().height) }, '*')).observe(document.body);
