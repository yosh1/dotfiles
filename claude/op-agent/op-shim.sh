#!/bin/bash
# op のラッパー（~/.local/bin/op にリンク）。AI エージェントの中（Claude Code は CLAUDECODE=1、Devin などは AI_AGENT、Codex は CODEX_THREAD_ID）で読み取りのコマンドだけ、
# 起動したディレクトリの会社のサービスアカウント（キーチェーン op-sa-claude-<会社>）で動かす。
# Touch ID が要らないので、出先（Remote Control）からでも止まらない。
# 書き込み（create・edit・move・delete など）と、人がターミナルで打つ op は、いつもどおり本人のログインで動く。
REAL=/opt/homebrew/bin/op
[ -x "$REAL" ] || REAL=/usr/local/bin/op


# --- 使用回数の見張り（2026-12-27） ------------------------------------------
# サービスアカウントの上限は「トークンごと 1 時間 1,000 回」と「アカウント全体で 24 時間 1,000 回」（個人・Families）。
# 6 社のトークンは同じ個人アカウントにあるので、1 日 1,000 回を全社で分け合う。12/26 に 2FA 棚卸しの一括読み
# （約 690 件）で使い切り、全社のログインが止まった。その再発を防ぐため、この端末からの呼び出しを数える。
# - 10 分で OP_BUDGET_BURST 回（既定 60）を超える読み取りは断る（一括処理は OP_AGENT_USE_DESKTOP=1 で本人のログインへ）。
# - 24 時間で OP_BUDGET_SOFT 回（既定 800）を超えたら、ログイン（op-login）以外の読み取りを断る。残りはログイン用に取っておく。
# - 数えるのはこの端末の分だけ（Mac mini と MacBook は別々に数える）。1 コマンドが複数回の要求になることもあるので目安。
LEDGER="${XDG_STATE_HOME:-$HOME/.local/state}/kaino/op-sa-calls.log"
op_budget_log() {
  mkdir -p "$(dirname "$LEDGER")" 2>/dev/null || return 0
  echo "$(date +%s) ${1:-call}" >> "$LEDGER" 2>/dev/null
  if [ "$(wc -l < "$LEDGER" 2>/dev/null)" -gt 5000 ]; then
    awk -v c="$(( $(date +%s) - 86400 ))" '$1 >= c' "$LEDGER" > "$LEDGER.tmp" 2>/dev/null && mv "$LEDGER.tmp" "$LEDGER"
  fi
}
op_budget_check() {
  [ -f "$LEDGER" ] || return 0
  local now day burst
  now=$(date +%s)
  read -r day burst < <(awk -v d="$((now - 86400))" -v b="$((now - 600))" \
    '$1 >= d {n++} $1 >= b && $2 != "login" {m++} END {print n+0, m+0}' "$LEDGER")
  if [ "$burst" -ge "${OP_BUDGET_BURST:-60}" ]; then
    echo "[op-shim] 10 分で ${burst} 回読んだので止めました。サービスアカウントは全社で 1 日 1,000 回までです。一括で読むなら OP_AGENT_USE_DESKTOP=1 を付けて本人のログインで回してください。" >&2
    exit 75
  fi
  if [ "$day" -ge "${OP_BUDGET_SOFT:-800}" ]; then
    echo "[op-shim] この端末から 24 時間で ${day} 回読みました。残りはログイン用に取っておくので止めました。急ぐなら OP_AGENT_USE_DESKTOP=1（本人のログイン）を付けてください。" >&2
    exit 75
  fi
}

if { [ "${CLAUDECODE:-}" != "1" ] && [ -z "${AI_AGENT:-}" ] && [ -z "${CODEX_THREAD_ID:-}" ]; } || [ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ] || [ -n "${OP_AGENT_USE_DESKTOP:-}" ]; then
  # op-login はトークンを自分で渡してくる。断らずに数えるだけにする（ログインを止めないため）
  [ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ] && op_budget_log login
  exec "$REAL" "$@"
fi

# 読み取りのコマンドか（サブコマンドの組み合わせで判定）
case "${1:-} ${2:-}" in
  "item get"*|"item list"*|"vault list"*|"vault get"*|"document get"*|"document list"*|"read "*|"inject "*|"run "*|"whoami "*) ;;
  read|inject|run|whoami) ;;
  *) exec "$REAL" "$@" ;;
esac

# --account で my.1password.com 以外（例: 会社の 1Password macbeeplanet.1password.com）を指したら、本人のログインで動かす。
# サービスアカウントは my.1password.com 側にしか無く、会社のアカウントや Employee 金庫は読めない（Employee は 1Password の仕様で不可）。
prev=""
for a in "$@"; do
  acct=""
  case "$a" in --account=*) acct="${a#--account=}" ;; esac
  [ "$prev" = "--account" ] && acct="$a"
  if [ -n "$acct" ] && [ "$acct" != "my.1password.com" ] && [ "$acct" != "my" ]; then
    exec "$REAL" "$@"
  fi
  prev="$a"
done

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
# --- 1Password Connect（2026-12-27） ----------------------------------------------
# Mac mini の Connect（remote/op-connect）が生きていれば、Connect が受け付ける読み取り
# （read・inject・run・item get --format json）はそちらへ回す。Connect はキャッシュするので回数の上限にかからない。
# Connect が受け付けないもの（item list・vault list・--otp・document）と、Connect が落ちているときはサービスアカウントへ。
CHOST="$(cat "$HOME/.config/kaino/op-connect-host" 2>/dev/null)"
if [ -n "$CHOST" ] && [ -z "${OP_AGENT_NO_CONNECT:-}" ]; then
  use=0
  case "${ARGS[0]:-}" in
    read|inject|run) use=1 ;;
    item)
      if [ "${ARGS[1]:-}" = get ]; then
        fmt=""; otp=0; p=""
        for a in "${ARGS[@]}"; do
          case "$a" in --format=*) fmt="${a#--format=}" ;; --otp) otp=1 ;; esac
          [ "$p" = "--format" ] && fmt="$a"; p="$a"
        done
        [ "$fmt" = json ] && [ $otp = 0 ] && use=1
      fi ;;
  esac
  if [ $use = 1 ]; then
    CTOKEN="$(security find-generic-password -a "$USER" -s "op-connect-claude-${CO:-me}" -w 2>/dev/null)"
    if [ -n "$CTOKEN" ] && curl -fsS -m 2 "$CHOST/heartbeat" >/dev/null 2>&1; then
      OP_CONNECT_HOST="$CHOST" OP_CONNECT_TOKEN="$CTOKEN" exec "$REAL" "${ARGS[@]}"
    fi
  fi
fi

op_budget_check
op_budget_log read
OP_SERVICE_ACCOUNT_TOKEN="$TOKEN" exec "$REAL" "${ARGS[@]}"
