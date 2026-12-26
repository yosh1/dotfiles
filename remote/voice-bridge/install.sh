#!/bin/bash
# 声の中継（voice-bridge）を Mac mini に入れる。端末ごとに 1 回。server.py を直したら流し直す。
#   remote/voice-bridge/install.sh            # 入れる・入れ直す
#   remote/voice-bridge/install.sh --remove   # 外す（launchd と tailscale serve を戻す）
# - launchd からは ~/Documents の中を読めない（TCC）ので、実体を ~/.local/libexec/kaino/ に写す。
# - 許可する利用者は、この端末の Tailscale のログイン名（自分）。公開リポに書かないため、ここで読み取る。
# - tailnet 側 8765 を tailscale serve で 127.0.0.1:8766 へ中継する。serve が Tailscale-User-Login を付ける。
set -euo pipefail
TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale
command -v tailscale >/dev/null && TS=$(command -v tailscale)
LABEL=jp.kaino.voice-bridge
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
BIN="$HOME/.local/libexec/kaino/voice-bridge.py"
if [ "${1:-}" = "--remove" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  "$TS" serve --http=8765 off 2>/dev/null || true
  echo "外した"; exit 0
fi
[ -x "$HOME/.local/libexec/kaino/claude-agent" ] || { echo "claude-agent が無い。先に me/tools/agent-jobs/install.sh を流す" >&2; exit 1; }
LOGIN=$("$TS" status --json | /usr/bin/python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["User"][str(d["Self"]["UserID"])]["LoginName"])')
[ -n "$LOGIN" ] || { echo "Tailscale のログイン名が取れない" >&2; exit 1; }
mkdir -p "$(dirname "$BIN")" "$HOME/Library/Logs/kaino"
cp "$(cd "$(dirname "$0")" && pwd)/server.py" "$BIN"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- 生成元: dotfiles/remote/voice-bridge/install.sh。直すときは install.sh を直して流し直す。 -->
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>$BIN</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>15</integer>
  <key>EnvironmentVariables</key><dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    <key>VOICE_ALLOWED_LOGIN</key><string>$LOGIN</string>
  </dict>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/kaino/voice-bridge.out</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/kaino/voice-bridge.out</string>
</dict></plist>
PL
plutil -lint "$PLIST" >/dev/null
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
"$TS" serve --bg --yes --http=8765 http://127.0.0.1:8766
sleep 1
curl -fsS http://127.0.0.1:8766/health >/dev/null && echo "✅ ${LABEL}（127.0.0.1:8766 ← tailnet :8765）"
