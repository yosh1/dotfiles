#!/bin/bash
# Playwright MCP の起動。専用プロフィールの Chrome を1つだけ常駐させ（CDP: 127.0.0.1:9333）、
# MCP と op-login の両方がそこにつなぐ。複数の Claude セッションから同時に使ってもプロフィールが衝突しない。
set -euo pipefail
PORT="${OP_AGENT_CDP_PORT:-9333}"
PROFILE="$HOME/.playwright-mcp-profile"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MCP_VERSION="0.0.86"

up() { curl -fsS "http://127.0.0.1:$PORT/json/version" >/dev/null 2>&1; }

if ! up; then
  # 前回の Chrome が残したロックがあると起動できないので、プロセスが無いときだけ消す
  if ! pgrep -f -- "--user-data-dir=$PROFILE" >/dev/null; then rm -f "$PROFILE/SingletonLock"; fi
  nohup "$CHROME" --remote-debugging-port="$PORT" --remote-debugging-address=127.0.0.1 \
    --user-data-dir="$PROFILE" --no-first-run --no-default-browser-check \
    about:blank >/dev/null 2>&1 &
  disown
  for _ in $(seq 1 60); do up && break; sleep 0.5; done
fi

exec npx -y "@playwright/mcp@$MCP_VERSION" --cdp-endpoint "http://127.0.0.1:$PORT" \
  --output-dir "$HOME/.playwright-mcp-output"
