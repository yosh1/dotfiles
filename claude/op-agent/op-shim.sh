#!/bin/bash
# op のラッパー（~/.local/bin/op にリンク）。AI エージェントの中（Claude Code は CLAUDECODE=1、Devin などは AI_AGENT、Codex は CODEX_THREAD_ID）で読み取りのコマンドだけ、
# 起動したディレクトリの会社のサービスアカウント（キーチェーン op-sa-claude-<会社>）で動かす。
# Touch ID が要らないので、出先（Remote Control）からでも止まらない。
# 書き込み（create・edit・move・delete など）と、人がターミナルで打つ op は、いつもどおり本人のログインで動く。
REAL=/opt/homebrew/bin/op
[ -x "$REAL" ] || REAL=/usr/local/bin/op

if { [ "${CLAUDECODE:-}" != "1" ] && [ -z "${AI_AGENT:-}" ] && [ -z "${CODEX_THREAD_ID:-}" ]; } || [ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ] || [ -n "${OP_AGENT_USE_DESKTOP:-}" ]; then
  exec "$REAL" "$@"
fi

# 読み取りのコマンドか（サブコマンドの組み合わせで判定）
case "${1:-} ${2:-}" in
  "item get"*|"item list"*|"vault list"*|"vault get"*|"document get"*|"document list"*|"read "*|"inject "*|"run "*|"whoami "*) ;;
  read|inject|run|whoami) ;;
  *) exec "$REAL" "$@" ;;
esac

DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
CO="$(node "$DIR/profiles.mjs" "$PWD" 2>/dev/null | cut -d' ' -f1)"
TOKEN="$(security find-generic-password -a "$USER" -s "op-sa-claude-${CO:-me}" -w 2>/dev/null)"
[ -n "$TOKEN" ] || exec "$REAL" "$@"

# サービスアカウントでは --account を付けられないので外す
ARGS=()
skip=0
for a in "$@"; do
  if [ $skip = 1 ]; then skip=0; continue; fi
  case "$a" in
    --account) skip=1; continue ;;
    --account=*) continue ;;
  esac
  ARGS+=("$a")
done
OP_SERVICE_ACCOUNT_TOKEN="$TOKEN" exec "$REAL" "${ARGS[@]}"
