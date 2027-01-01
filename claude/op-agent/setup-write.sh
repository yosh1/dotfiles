#!/bin/bash
# 新規保存（op item create）用のサービスアカウントを会社ごとに作り、この端末のキーチェーンに入れる（2027-01-01）。
#   claude/op-agent/setup-write.sh [会社...]     # 使う端末の上で実行。作成時だけ 1Password の承認が出る
# - 金庫の範囲は profiles.mjs の writeVaults（無ければ vaults）。トークンは読み取り用と分け、op-sa-claude-write-<会社> に置く。
# - 1Password の write_items は create だけに絞れない（edit・delete もできる）。create だけに使うのは op-shim.sh の側で守る。
# - 金庫の名前と ID の表を ~/.config/kaino/op-write-vaults.tsv に書く（op-shim.sh が宛先の判定に使う。秘密は入らない）。
# - 権限や金庫はあとから変えられない。変えるときは 1Password.com で取り消し、キーチェーンの項目を消してからやり直す。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OP=/opt/homebrew/bin/op; [ -x "$OP" ] || OP=/usr/local/bin/op
unset OP_SERVICE_ACCOUNT_TOKEN OP_CONNECT_HOST OP_CONNECT_TOKEN   # 作成は本人のログインで行う
ACCOUNT=my.1password.com
DEVICE="$(scutil --get ComputerName)"
MAP=~/.config/kaino/op-write-vaults.tsv
mkdir -p "$(dirname "$MAP")"; touch "$MAP"

PLAN="$(node --input-type=module -e "
import { PROFILES } from '$HERE/profiles.mjs';
for (const [co, p] of Object.entries(PROFILES)) { const v = p.writeVaults || p.vaults; if (v.length) console.log([co, ...v].join('\t')); }
")"
VAULTS="$("$OP" vault list --account "$ACCOUNT" --format json)"

while IFS=$'\t' read -r -a row <&3; do
  co="${row[0]}"; svc="op-sa-claude-write-$co"
  if [ $# -gt 0 ] && [[ " $* " != *" $co "* ]]; then continue; fi
  if security find-generic-password -a "$USER" -s "$svc" >/dev/null 2>&1; then echo "$co: 既にある"; continue; fi
  args=(); lines=""
  for v in "${row[@]:1}"; do
    id="$(V="$v" python3 -c 'import json,os,sys; m=[x["id"] for x in json.load(sys.stdin) if x["name"]==os.environ["V"]]; print(m[0] if len(m)==1 else "")' <<< "$VAULTS")"
    [ -n "$id" ] || { echo "$co: 金庫「${v}」が見つからないか重複している" >&2; exit 1; }
    args+=(--vault "${id}:read_items,write_items"); lines+="$co"$'\t'"$v"$'\t'"$id"$'\n'
  done
  T="$("$OP" service-account create "Claude Code $co write ($DEVICE)" "${args[@]}" --account "$ACCOUNT" --raw </dev/null)"
  printf '%s\n' "$T" | OP_STORE_PREFIX=op-sa-claude-write "$HERE/store-token.sh" "$co"
  unset T
  { awk -F'\t' -v c="$co" '$1 != c' "$MAP"; printf '%s' "$lines"; } > "$MAP.tmp" && mv "$MAP.tmp" "$MAP"
done 3<<< "$PLAN"
echo "✅ 完了"
