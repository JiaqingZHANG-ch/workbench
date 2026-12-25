// 可选的本机页面登记在这里，没有就是空的；app.js、today.js 只看这份登记，不认具体是哪一页。
// routes：{ '/路径': 'pages/ 下的文件名' }；titles：{ 文件名: 标题 }，窄栏按钮的类名是 rl-文件名，主色是 --m-文件名；
// deep：下面还有一层地址的路由（'/路径' 登记了，'/路径/…' 也归它）；
// home：(工具) => 给首页添一张小卡
export const extra = { routes: {}, titles: {}, deep: [], home: null };
