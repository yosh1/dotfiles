#!/bin/bash
# hostwatch（メモリ・ディスク監視）だけを入れる。母艦でなくても使える（MacBook Pro などの手元の Mac）。
#   ./remote/install-hostwatch.sh            入れる／入れ直す（スクリプトを直したら流し直す）
#   ./remote/install-hostwatch.sh --remove   外す
# setup-host.sh --hostwatch もこれを呼ぶ。中身は bin/hostwatch、説明は README の「母艦が落ちる」。
set -e
R="$(cd "$(dirname "$0")" && pwd)"
L=jp.kaino.hostwatch
PL=~/Library/LaunchAgents/$L.plist
launchctl bootout gui/$(id -u)/$L 2>/dev/null || true
if [ "${1:-}" = --remove ]; then
  rm -f "$PL" ~/.local/bin/hostwatch ~/.local/libexec/kaino/hostwatch
  echo "[ok]   hostwatch を外した（記録 ~/Library/Logs/kaino/hostwatch.* は残す）"; exit 0
fi
[ -x /usr/bin/python3 ] && /usr/bin/python3 -c1 2>/dev/null || { echo "[warn] /usr/bin/python3 が動かない。xcode-select --install"; exit 1; }
# launchd からは ~/Documents の中を読めない（TCC）ので、本体を ~/.local/libexec に写して使う
mkdir -p ~/.local/libexec/kaino ~/.local/bin ~/Library/Logs/kaino ~/Library/LaunchAgents
cp "$R/bin/hostwatch" ~/.local/libexec/kaino/hostwatch && chmod +x ~/.local/libexec/kaino/hostwatch
ln -sf ~/.local/libexec/kaino/hostwatch ~/.local/bin/hostwatch
sed "s|__HOME__|$HOME|g" "$R/launchd/$L.plist" > "$PL"
plutil -lint "$PL" >/dev/null
launchctl bootstrap gui/$(id -u) "$PL"
echo "[ok]   hostwatch: 10 分ごと（記録 ~/Library/Logs/kaino/hostwatch.csv・hostwatch report で一覧）"
