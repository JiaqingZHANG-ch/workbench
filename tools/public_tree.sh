#!/usr/bin/env bash
# 公开版 = 一个提交去掉它自己的 tools/publish-exclude.txt 里列的文件。publish.sh 推它，pre-push 钩子用 --check 认出没过滤的提交。
# 用法：bash tools/public_tree.sh <提交>            打印过滤后的树的哈希（用临时 index，不碰工作区和暂存区）
#       bash tools/public_tree.sh --check <提交...>  还有不该公开的文件就列出来、退出 1
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
export GIT_LITERAL_PATHSPECS=1
list_of() { git show "$1:tools/publish-exclude.txt" 2>/dev/null | tr -d '\r' | grep -v -e '^[[:space:]]*$' -e '^#'; }

if [ "${1:-}" = --check ]; then
  shift
  # 过滤时清单自己也去掉了，所以树里还有清单就是没过滤，不管当前提交有没有清单
  list="tools/publish-exclude.txt
$(list_of HEAD || true)"
  IFS=$'\n'; set -f
  bad=$(for c in "$@"; do
    git -c core.quotePath=false ls-tree -r --name-only "$c" | grep -iE '(^|/)quant[^/]*$' || true
    git -c core.quotePath=false ls-tree -r --name-only "$c" -- $list
  done | sort -u)
  [ -z "$bad" ] || { echo "这些只在本机用，不能公开（用 tools/publish.sh 推，它会去掉）："; echo "$bad"; exit 1; }
  exit 0
fi

c=$(git rev-parse -q --verify "${1:?用法：bash tools/public_tree.sh <提交>}^{commit}") || { echo "认不出提交 $1" >&2; exit 1; }
list=$(list_of "$c") || { echo "这个提交里没有 tools/publish-exclude.txt（或是空的），不知道该去掉什么，不推。至少把清单自己写进去" >&2; exit 1; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export GIT_INDEX_FILE="$tmp/index"
git read-tree "$c"
printf '%s\n' "$list" | git rm -r -f -q --cached --ignore-unmatch --pathspec-from-file=- >&2
git write-tree
