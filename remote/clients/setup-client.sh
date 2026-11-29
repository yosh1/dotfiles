#!/usr/bin/env bash
# Set up a "window" device (GPD Pocket WSL / Galaxy Fold Termux / a Mac) to reach the Mac mini.
#
#   curl -fsSL https://raw.githubusercontent.com/yosh1/dotfiles/master/remote/clients/setup-client.sh | bash -s -- <mac-mini-magicdns-name>
#
# Prerequisite (by hand): Tailscale is installed and logged in to the PERSONAL tailnet, exit node = None.
# Then: the device's public key must be registered on GitHub (this script does it if `gh` is logged in),
# and the Mac mini must re-import keys:  ssh mini ~/.local/bin/sync-keys  (from a device that already works)
set -euo pipefail

HOST="${1:-}"
[ -z "$HOST" ] && { echo "usage: setup-client.sh <mac-mini-magicdns-name>   (see: tailscale status)"; exit 1; }
MINI_USER="${MINI_USER:-yosh1}"
RAW="https://raw.githubusercontent.com/yosh1/dotfiles/master/remote/clients"

info() { printf "\033[36m[info]\033[m %s\n" "$1"; }
ok()   { printf "\033[32m[ok]\033[m   %s\n" "$1"; }
warn() { printf "\033[33m[warn]\033[m %s\n" "$1"; }

# ---------- packages ----------
if [ -n "${TERMUX_VERSION:-}" ] || [ -d /data/data/com.termux ]; then
  PLATFORM=termux
  pkg install -y openssh mosh >/dev/null
  mkdir -p ~/.termux
  curl -fsSL "$RAW/termux.properties" -o ~/.termux/termux.properties
  command -v termux-reload-settings >/dev/null && termux-reload-settings || true
  ok "Termux: openssh・mosh・Esc/Ctrl キーの段"
elif command -v apt-get >/dev/null; then
  PLATFORM=linux
  command -v mosh >/dev/null || { sudo apt-get update -y >/dev/null && sudo apt-get install -y mosh openssh-client >/dev/null; }
  ok "apt: mosh・openssh"
elif command -v brew >/dev/null; then
  PLATFORM=mac
  command -v mosh >/dev/null || brew install mosh >/dev/null
  ok "brew: mosh"
else
  warn "mosh を手で入れてください"; PLATFORM=other
fi

# ---------- key (one per device, never copied) ----------
mkdir -p ~/.ssh && chmod 700 ~/.ssh
if [ ! -f ~/.ssh/id_ed25519 ]; then
  ssh-keygen -t ed25519 -N "" -C "$(hostname 2>/dev/null || echo device)-$PLATFORM" -f ~/.ssh/id_ed25519 >/dev/null
  ok "SSH 鍵を作った"
fi
if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
  gh ssh-key add ~/.ssh/id_ed25519.pub --title "$(hostname 2>/dev/null || echo device)-$PLATFORM-$(date +%Y%m%d)" 2>/dev/null \
    && ok "公開鍵を GitHub に登録" || info "公開鍵は GitHub に登録済み（か登録できなかった）"
else
  warn "gh がないので、この公開鍵を https://github.com/settings/keys に手で登録："
  cat ~/.ssh/id_ed25519.pub
fi

# ---------- ssh config ----------
if ! grep -q '^Host mini$' ~/.ssh/config 2>/dev/null; then
  cat >> ~/.ssh/config <<EOF

# Mac mini (always-on host) via Tailscale — dotfiles/remote
Host mini
  HostName $HOST
  User $MINI_USER
  ServerAliveInterval 30
  ServerAliveCountMax 4
  IdentityFile ~/.ssh/id_ed25519
EOF
  chmod 600 ~/.ssh/config
  ok "~/.ssh/config に Host mini を追加"
else
  info "~/.ssh/config に Host mini は既にある"
fi

echo
ok "完了。Mac mini 側で鍵を取り込んだら:  mosh mini -- cc pi"
echo "  鍵の取り込み（つながる端末から）:  ssh mini ~/.local/bin/sync-keys"
