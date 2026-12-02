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
if [ "$(git rev-parse 'origin/main^{tree}')" = "$tree" ]; then echo "GitHub 上已经是这一版"; exit 0; fi
msg="${1:-同步工作台} （本地 $(git rev-parse --short HEAD)）

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
c=$(git commit-tree "$tree" -p origin/main -m "$msg")
git push -q origin "$c:refs/heads/main"
echo "推上去了：$(git rev-parse --short "$c")"
