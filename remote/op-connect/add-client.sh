#!/bin/bash
# Connect を使う端末を足す。トークンが入っている Mac（setup.sh を回した端末）で実行する。
#   remote/op-connect/add-client.sh <ssh 先>      例: remote/op-connect/add-client.sh yoshis-macbook-air-m3
# - 相手の dotfiles は op-agent と op-connect のフォルダだけを 既定のブランチ（origin/HEAD）にそろえる（ほかの未コミットの変更を巻き込まない）。
# - 会社ごとの読み取り専用トークンを、手元のキーチェーンから相手のキーチェーンへ移す（画面・引数に出さない）。
# - 接続先（tailnet の Mac mini）を ~/.config/kaino/op-connect-host に書き、相手の上で heartbeat と金庫の数を確かめる。
set -euo pipefail
DEST="${1:?ssh 先}"
MINI_HOST="${MINI_HOST:-$(sed -E 's#^https?://([^:/]+).*#\1#' ~/.config/kaino/op-connect-host)}"
HOST_URL="http://${MINI_HOST}:8770"
COS=(me preferred-inc aiosoken macbee q2a newcreator-org)

echo "1/4 dotfiles の op-agent・op-connect を最新に"
ssh "$DEST" 'cd ~/Documents/github/dotfiles && git fetch -q origin && git checkout origin/HEAD -- claude/op-agent remote/op-connect && (cd claude/op-agent && { [ -d node_modules ] || PATH=/opt/homebrew/bin:$PATH npm ci --no-audit --no-fund >/dev/null; }) && readlink ~/.local/bin/op'

echo "2/4 Connect に届くか"
ssh "$DEST" "curl -fsS -m 5 '$HOST_URL/heartbeat' >/dev/null && echo '  heartbeat ok'"

echo "3/4 トークン"
for co in "${COS[@]}"; do
  security find-generic-password -a "$USER" -s "op-connect-claude-$co" -w 2>/dev/null \
    | ssh "$DEST" "PATH=/opt/homebrew/bin:\$PATH OP_STORE_PREFIX=op-connect-claude ~/Documents/github/dotfiles/claude/op-agent/store-token.sh '$co'" \
    | sed 's/^/  /'
done

echo "4/4 接続先を書いて確かめる"
ssh "$DEST" "mkdir -p ~/.config/kaino && echo '$HOST_URL' > ~/.config/kaino/op-connect-host"
ssh "$DEST" 'cd ~/Documents/github/dotfiles/claude/op-agent && cat > /tmp/opc-check.mjs <<"JS"
const m = await import(process.argv[2] + "/login-core.mjs");
for (const co of ["me", "macbee"]) { const be = await m.connectBackend(co); console.log("  " + co + ": " + (be ? be.kind : "Connect を使えない（キーチェーンが読めない・届かない）")); }
JS
tmux new-window -d "cd $PWD && PATH=/opt/homebrew/bin:\$PATH node /tmp/opc-check.mjs $PWD > /tmp/opc-check.out 2>&1"
for i in $(seq 20); do grep -q macbee /tmp/opc-check.out 2>/dev/null && break; sleep 1; done; cat /tmp/opc-check.out; rm -f /tmp/opc-check.mjs /tmp/opc-check.out'
echo "✅ ${DEST}"
