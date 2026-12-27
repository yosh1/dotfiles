#!/bin/bash
# サービスアカウントのトークンを標準入力から受け取り、キーチェーン（op-sa-claude-<会社>）に入れる。画面には出さない。
#   op service-account create ... --raw | ssh mini '~/Documents/github/dotfiles/claude/op-agent/store-token.sh preferred-inc'
# ssh からはログインキーチェーンに書けない（User interaction is not allowed）ので、
# GUI のログインで動いている tmux（Remote Control の rc セッション）の中で書く。
set -euo pipefail
CO="${1:?company}"
SERVICE="${OP_STORE_PREFIX:-op-sa-claude}-$CO"
export PATH="/opt/homebrew/bin:$PATH"

IFS= read -r TOKEN
[ -n "$TOKEN" ] || { echo "empty token" >&2; exit 1; }

if security add-generic-password -U -a "$USER" -s "$SERVICE" -w "$TOKEN" 2>/dev/null; then
  echo "$CO: stored"; exit 0
fi

DIR="$(mktemp -d "${TMPDIR:-/tmp}/op-agent.XXXXXX")"; chmod 700 "$DIR"
trap 'rm -rf "$DIR"' EXIT
mkfifo -m 600 "$DIR/in"
tmux new-window -d "IFS= read -r T < '$DIR/in'; security add-generic-password -U -a '$USER' -s '$SERVICE' -w \"\$T\" > '$DIR/out' 2>&1 && echo ok >> '$DIR/out'"
printf '%s\n' "$TOKEN" > "$DIR/in"
unset TOKEN
for _ in $(seq 1 20); do grep -q ok "$DIR/out" 2>/dev/null && { echo "$CO: stored (via tmux)"; exit 0; }; sleep 0.5; done
echo "$CO: failed: $(cat "$DIR/out" 2>/dev/null)" >&2; exit 1
