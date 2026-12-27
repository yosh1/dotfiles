#!/bin/bash
# 1Password Connect を Mac mini に立て、会社ごとの読み取り専用トークンをキーチェーンに入れる。
#   MINI=<user@mac-mini> remote/op-connect/setup.sh        # 手元の Mac（Touch ID が出る端末）で実行
# - Connect サーバーとトークンの作成は本人のログインの op（書き込み）なので、1Password の承認が出る。
# - 資格情報ファイルは Mac mini の ~/op-connect にだけ置く。手元の一時ファイルは消す。トークンは画面に出さない。
# - 会社と金庫の対応は claude/op-agent/profiles.mjs（サービスアカウントと同じ範囲）。トークンは読み取り専用（,r）。
# - 理由: サービスアカウントは個人アカウント全体で 1 日 1,000 回まで。Connect はキャッシュするので読み直しは無制限。
set -euo pipefail
MINI="${MINI:?MINI=<user@mac-mini> を指定}"
MINI_HOST="${MINI#*@}"
HERE="$(cd "$(dirname "$0")" && pwd)"
AGENT="$HERE/../../claude/op-agent"
OP=/opt/homebrew/bin/op; [ -x "$OP" ] || OP=/usr/local/bin/op
SERVER="${OP_CONNECT_SERVER:-claude-mac-mini}"
TS_PORT=8770
unset OP_SERVICE_ACCOUNT_TOKEN   # 作成は本人のログインで行う

# 会社ごとの金庫（金庫が無い会社は飛ばす）。1 行 =「会社<TAB>金庫1<TAB>金庫2…」
PLAN="$(node --input-type=module -e "
import { PROFILES } from '$AGENT/profiles.mjs';
for (const [co, p] of Object.entries(PROFILES)) if (p.vaults.length) console.log([co, ...p.vaults].join('\t'));
")"
# サーバーに許す金庫 = me の金庫（全社の金庫を含む上位集合。Private は Connect の仕様で許せない）
IFS=$'\t' read -r -a ALL_VAULTS <<< "$(grep '^me'$'\t' <<< "$PLAN" | cut -f2-)"

echo "1/4 Connect サーバー（${SERVER}）"
if "$OP" connect server get "$SERVER" >/dev/null 2>&1; then
  echo "  既にある。資格情報は作り直さない"
  ssh "$MINI" 'test -s ~/op-connect/1password-credentials.json' || { echo "  Mac mini に資格情報が無い。1Password でサーバーを消してからやり直す" >&2; exit 1; }
else
  TMP="$(mktemp -d)"; chmod 700 "$TMP"; trap 'rm -rf "$TMP"' EXIT
  args=(); for v in "${ALL_VAULTS[@]}"; do args+=(--vaults "$v"); done
  (cd "$TMP" && "$OP" connect server create "$SERVER" "${args[@]}" >/dev/null)
  ssh "$MINI" 'mkdir -p ~/op-connect && chmod 700 ~/op-connect'
  scp -q "$TMP/1password-credentials.json" "$MINI:op-connect/1password-credentials.json"
  ssh "$MINI" 'chmod 600 ~/op-connect/1password-credentials.json'
  rm -rf "$TMP"
fi

echo "2/4 Mac mini で起動（OrbStack）"
scp -q "$HERE/compose.yaml" "$MINI:op-connect/compose.yaml"
ssh "$MINI" "cd ~/op-connect && ~/.orbstack/bin/docker compose up -d --quiet-pull 2>&1 | tail -2
TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale; command -v tailscale >/dev/null && TS=\$(command -v tailscale)
\$TS serve --bg --yes --http=$TS_PORT http://127.0.0.1:18080 >/dev/null
for i in \$(seq 30); do curl -fsS -m 2 http://127.0.0.1:18080/heartbeat >/dev/null 2>&1 && exit 0; sleep 2; done; echo '  heartbeat が返らない' >&2; exit 1"

echo "3/4 会社ごとのトークン（読み取り専用）"
while IFS=$'\t' read -r -a row; do
  co="${row[0]}"; svc="op-connect-claude-$co"
  if security find-generic-password -a "$USER" -s "$svc" >/dev/null 2>&1; then echo "  $co: 既にある"; continue; fi
  args=(); for v in "${row[@]:1}"; do args+=(--vault "$v,r"); done
  T="$("$OP" connect token create "claude-$co" --server "$SERVER" "${args[@]}")"
  printf '%s\n' "$T" | OP_STORE_PREFIX=op-connect-claude "$AGENT/store-token.sh" "$co" >/dev/null
  printf '%s\n' "$T" | ssh "$MINI" "OP_STORE_PREFIX=op-connect-claude ~/Documents/github/dotfiles/claude/op-agent/store-token.sh '$co'" >/dev/null
  unset T; echo "  $co: 保存（手元・Mac mini）"
done <<< "$PLAN"

echo "4/4 接続先を書いて確かめる"
mkdir -p ~/.config/kaino
echo "http://$MINI_HOST:$TS_PORT" > ~/.config/kaino/op-connect-host
ssh "$MINI" 'mkdir -p ~/.config/kaino && echo http://127.0.0.1:18080 > ~/.config/kaino/op-connect-host'
H="$(cat ~/.config/kaino/op-connect-host)"
curl -fsS -m 5 "$H/heartbeat" >/dev/null && echo "  heartbeat ok（${H}）"
TOK="$(security find-generic-password -a "$USER" -s op-connect-claude-me -w)"
n="$(curl -fsS -m 10 -H "Authorization: Bearer $TOK" "$H/v1/vaults" | python3 -c 'import sys,json;print(len(json.load(sys.stdin)))')"
unset TOK
echo "  me のトークンで見える金庫: $n 件（期待 ${#ALL_VAULTS[@]}）"
echo "✅ 完了"
