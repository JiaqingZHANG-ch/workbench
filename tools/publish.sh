#!/usr/bin/env bash
# 推 GitHub：只推公开版（去掉 tools/publish-exclude.txt 里的文件）的快照，接在 GitHub 的 main 后面；不推本地提交历史。
# 用法：bash tools/publish.sh "这次改了什么"
set -euo pipefail
cd "$(dirname "$0")/.."
git fetch -q origin
tree=$(bash tools/public_tree.sh HEAD)
msg="${1:-同步工作台} （本地 $(git rev-parse --short HEAD)）

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
c=$(git commit-tree "$tree" -p origin/main -m "$msg")
# 扫的就是要推的这个提交，和 pre-push 钩子共用同两份检查
bash tools/public_tree.sh --check "$c"
bash tools/scan_private.sh "$c"
if [ "$(git rev-parse 'origin/main^{tree}')" = "$tree" ]; then echo "GitHub 上已经是这一版"; exit 0; fi
git push -q origin "$c:refs/heads/main"
echo "推上去了：$(git rev-parse --short "$c")"
