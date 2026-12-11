#!/usr/bin/env bash
# 推 GitHub（12-02 用户定：只同步功能和设计，不同步个人数据）。
# 推的是「现在这一版代码」的快照，接在 GitHub 的 main 后面；不推本地提交历史，因为历史里有过照真实数据做的小样。
# 用法：bash tools/publish.sh "这次改了什么"
set -euo pipefail
cd "$(dirname "$0")/.."
git fetch -q origin
tree=$(git rev-parse 'HEAD^{tree}')
# 守门：个人数据、交接文档、带真数据的小样又进了 git 就不推
bad=$(git ls-tree -r --name-only HEAD | grep -E '^(data/|docs/handoff/|docs/mockups/|\.impeccable/mockups/|docs/superpowers/specs/assets/)|\.(db|sqlite|ics|jsonl)$' || true)
if [ -n "$bad" ]; then echo "这些不该推，先从 git 里拿掉："; echo "$bad"; exit 1; fi
# 守门 2（12-02 仓库公开后加）：内容里不能有个人信息。名单在 data/publish-blocklist.txt（只在本机，不进 git），
# 一行一个原文（身高体重、常去地点、同学姓名、电话邮箱等），# 开头是注释；另外拦 Windows 用户目录路径
block=data/publish-blocklist.txt
[ -s "$block" ] || { echo "缺个人信息名单 $block，补上再推"; exit 1; }
pat=$(mktemp); trap 'rm -f "$pat"' EXIT
grep -v -e '^[[:space:]]*$' -e '^#' "$block" > "$pat"  # 空行会匹配所有内容，必须去掉
hits=$( { git grep -n -I -i -w -F -f "$pat" HEAD -- || true; git grep -n -I -E 'C:[\\/]+Users[\\/]+[A-Za-z0-9_.-]+' HEAD -- || true;
  git grep -n -I -E '(^|[^0-9.])([4-9][0-9]|1[0-4][0-9]) ?(→|->) ?([4-9][0-9]|1[0-4][0-9]) ?kg' HEAD -- || true; } )  # 12-11 加：「起点→目标 kg」这种写法名单拦不住
if [ -n "$hits" ]; then echo "这些地方有个人信息，换成示例值再推："; echo "$hits"; exit 1; fi
if [ "$(git rev-parse 'origin/main^{tree}')" = "$tree" ]; then echo "GitHub 上已经是这一版"; exit 0; fi
msg="${1:-同步工作台} （本地 $(git rev-parse --short HEAD)）

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
c=$(git commit-tree "$tree" -p origin/main -m "$msg")
git push -q origin "$c:refs/heads/main"
echo "推上去了：$(git rev-parse --short "$c")"
