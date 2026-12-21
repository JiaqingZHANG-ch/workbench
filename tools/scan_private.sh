#!/usr/bin/env bash
# 扫个人数据，publish.sh 和 tools/hooks/pre-push 共用这一份（item 118）。
# 用法：bash tools/scan_private.sh [提交...]（默认 HEAD）。命中或缺名单就退出 1；命中只报「提交:文件:行号」，不回显原文。
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
[ $# -gt 0 ] || set -- HEAD
for r in "$@"; do git rev-parse -q --verify "$r^{commit}" >/dev/null || { echo "认不出提交 $r"; exit 1; }; done
# 守门：个人数据、交接文档、带真数据的小样又进了 git 就不推
bad=$(for r in "$@"; do git ls-tree -r --name-only "$r"; done | grep -E '^(data/|docs/handoff/|docs/mockups/|\.impeccable/mockups/|docs/superpowers/specs/assets/)|\.(db|sqlite|ics|jsonl)$' | sort -u || true)
if [ -n "$bad" ]; then echo "这些不该推，先从 git 里拿掉："; echo "$bad"; exit 1; fi
# 守门 2（12-02 仓库公开后加）：内容里不能有个人信息。名单在 data/publish-blocklist.txt（只在本机，不进 git），
# 一行一个原文（身高体重、常去地点、同学姓名、电话邮箱等），# 开头是注释；另外拦 Windows 用户目录路径
block=data/publish-blocklist.txt
[ -s "$block" ] || { echo "缺个人信息名单 $block，补上再推"; exit 1; }
pat=$(mktemp); trap 'rm -f "$pat"' EXIT
tr -d '\r' < "$block" | grep -v -e '^[[:space:]]*$' -e '^#' > "$pat"  # 空行会匹配所有内容，必须去掉；CRLF 的 \r 不去就一个都匹配不上
hits=$( { git grep -n -I -i -w -F -f "$pat" "$@" -- || true; git grep -n -I -E 'C:[\\/]+Users[\\/]+[A-Za-z0-9_.-]+' "$@" -- || true;
  git grep -n -I -E '(^|[^0-9.])([4-9][0-9]|1[0-4][0-9]) ?(→|->) ?([4-9][0-9]|1[0-4][0-9]) ?kg' "$@" -- || true; } | cut -d: -f1-3 )  # 12-11 加：「起点→目标 kg」这种写法名单拦不住
if [ -n "$hits" ]; then echo "这些地方有个人信息，换成示例值再推（只列位置）："; echo "$hits"; exit 1; fi
