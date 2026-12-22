// 顶边小标签写什么（/api/version 的返回）：测试模式一直写；后端代码或依赖和正在跑的不一样就提醒重启；都没有就是空的
export function envTags(v) {
  const out = [];
  if (v.test_mode) out.push('测试模式');
  const merged = v.disk && v.running !== v.disk; // 提交号一样 = 改了还没提交
  if (v.stale) out.push(merged ? '已合并、还没重启' : '后端代码改了、还没重启');
  if (v.stale && merged) out.push(`正在跑 ${v.running}，硬盘上 ${v.disk}`);
  else if ((v.stale || v.test_mode) && v.running) out.push(`正在跑 ${v.running}`);
  return out;
}
