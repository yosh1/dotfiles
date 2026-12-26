#!/bin/bash
# Playwright MCP の起動。Claude Code を起動したディレクトリで会社を決め（profiles.mjs）、
# その会社専用プロフィールの Chrome を1つだけ常駐させて（CDP: 127.0.0.1:<会社のポート>）、MCP をそこにつなぐ。
# 同じ会社の複数セッションは同じ Chrome を共有し、会社をまたいではログイン状態が混ざらない。
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
MCP_VERSION="0.0.86"

read -r COMPANY PORT PROFILE < <(node "$DIR/profiles.mjs" "$PWD")
mkdir -p "$PROFILE" "$HOME/.playwright-mcp-output/$COMPANY"

up() { curl -fsS "http://127.0.0.1:$PORT/json/version" >/dev/null 2>&1; }

if ! up; then
  # 前回の Chrome が残したロックがあると起動できないので、プロセスが無いときだけ消す
  if ! pgrep -f -- "--user-data-dir=$PROFILE" >/dev/null; then rm -f "$PROFILE/SingletonLock"; fi
  # open 経由で起動して、launchd の子にする（Claude や tmux の終了で一緒に落ちないように。Chrome は SIGHUP で終わるため nohup では足りない）
  # 会社の名前と色を付ける（Chrome が止まっている今だけ書ける）
  node "$DIR/brand-profile.mjs" "$PWD" >/dev/null 2>&1 || true
  open -n -g -a "Google Chrome" --args --window-name="Claude $COMPANY" --remote-debugging-port="$PORT" --remote-debugging-address=127.0.0.1 \
    --user-data-dir="$PROFILE" --no-first-run --no-default-browser-check about:blank
  for _ in $(seq 1 60); do up && break; sleep 0.5; done
fi

# npx 経由だと待つだけの npm プロセスが1セッションに1個残る。package.json と同じ版が入っていれば node で直接起動する
CLI="$DIR/node_modules/@playwright/mcp"
if [ "$(node -p "require('$CLI/package.json').version" 2>/dev/null)" = "$MCP_VERSION" ]; then
  RUN=(node "$CLI/cli.js")
else
  RUN=(npx -y "@playwright/mcp@$MCP_VERSION")
fi

exec "${RUN[@]}" --cdp-endpoint "http://127.0.0.1:$PORT" \
  --output-dir "$HOME/.playwright-mcp-output/$COMPANY"
