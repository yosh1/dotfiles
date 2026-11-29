#!/bin/bash
# Make this Mac the host that iPad / Galaxy Fold / GPD Pocket connect to.
# Intended for the always-on Mac mini. Safe to re-run.
#
#   ./remote/setup-host.sh              user-level setup (no sudo)
#   ./remote/setup-host.sh --system     also: Remote Login, sshd hardening, power, firewall (sudo)
#   ./remote/setup-host.sh --autostart  also: start rc-up at login (LaunchAgent)
set -e

DOTFILES="$(cd "$(dirname "$0")/.." && pwd)"
R="$DOTFILES/remote"
info() { printf "\033[36m[info]\033[m %s\n" "$1"; }
warn() { printf "\033[33m[warn]\033[m %s\n" "$1"; }
ok()   { printf "\033[32m[ok]\033[m   %s\n" "$1"; }

SYSTEM=0; AUTOSTART=0
for a in "$@"; do
  case "$a" in --system) SYSTEM=1 ;; --autostart) AUTOSTART=1 ;; esac
done

# ---------- 1. packages ----------
command -v brew >/dev/null || { warn "Homebrew がない。先に ./setup.sh"; exit 1; }
for p in tmux mosh; do
  brew list "$p" >/dev/null 2>&1 || { info "brew install $p"; brew install "$p"; }
done
ok "tmux / mosh"

# ---------- 2. links ----------
if [ -e ~/.tmux.conf ] && [ ! -L ~/.tmux.conf ]; then
  mv ~/.tmux.conf ~/.tmux.conf.bak.$(date +%Y%m%d%H%M%S); warn "既存の ~/.tmux.conf を退避した"
fi
ln -sf "$R/tmux.conf" ~/.tmux.conf
mkdir -p ~/.local/bin
ln -sf "$R/bin/cc" ~/.local/bin/cc
ln -sf "$R/bin/rc-up" ~/.local/bin/rc-up
chmod +x "$R/bin/"*
ok "~/.tmux.conf, ~/.local/bin/{cc,rc-up}"

# mosh-server / cc must be on PATH for non-interactive ssh (mosh bootstraps over ssh)
if ! grep -q 'remote-host PATH' ~/.zshenv 2>/dev/null; then
  cat >> ~/.zshenv <<'EOF'
# remote-host PATH (dotfiles/remote): mosh-server and cc for non-interactive ssh
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
EOF
  ok "~/.zshenv に PATH を追加"
fi

# ---------- 3. checks ----------
if pgrep -qf 'io.tailscale.ipn.macsys' && /usr/local/bin/tailscale status >/dev/null 2>&1; then
  ok "Tailscale: $(/usr/local/bin/tailscale status --self --peers=false 2>/dev/null | head -1)"
else
  warn "Tailscale が止まっている。メニューバーから Connect、設定で Launch at login をオン。管理画面でこの端末の Key expiry を無効化"
fi
[ -s ~/.ssh/authorized_keys ] && ok "authorized_keys: $(grep -c . ~/.ssh/authorized_keys) 本" \
  || warn "~/.ssh/authorized_keys が空。各窓口端末で作った公開鍵を追記する（README 参照）"
fdesetup status | grep -q 'On' && warn "FileVault On：停電・再起動の後はログイン画面で止まり、外から入れない（README の『再起動』参照）"

# ---------- 4. system (sudo) ----------
if [ "$SYSTEM" = 1 ]; then
  info "sudo の設定を行う"
  # Remote Login (sshd)
  if ! sudo systemsetup -getremotelogin 2>/dev/null | grep -q On; then
    sudo systemsetup -setremotelogin on 2>/dev/null \
      || warn "systemsetup が失敗（フルディスクアクセス不足）。システム設定 → 一般 → 共有 → リモートログイン をオンにする"
  fi
  # sshd: keys only. Applied only when at least one key is registered, to avoid lockout.
  if [ -s ~/.ssh/authorized_keys ]; then
    sudo tee /etc/ssh/sshd_config.d/200-remote-host.conf >/dev/null <<'EOF'
# dotfiles/remote/setup-host.sh
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
EOF
    ok "sshd: 公開鍵のみ"
  else
    warn "authorized_keys が空なのでパスワード認証の無効化は見送った"
  fi
  # Power: never sleep on AC, wake on network, power back on after outage
  sudo pmset -c sleep 0 disksleep 0 displaysleep 10 womp 1 tcpkeepalive 1
  sudo pmset -a autorestart 1 2>/dev/null || true
  ok "pmset: 電源接続時スリープなし・停電後に自動起動"
  # Firewall: let mosh-server receive UDP
  MOSH="$(readlink -f "$(brew --prefix mosh)/bin/mosh-server")"
  FW=/usr/libexec/ApplicationFirewall/socketfilterfw
  sudo "$FW" --add "$MOSH" >/dev/null && sudo "$FW" --unblockapp "$MOSH" >/dev/null
  ok "firewall: mosh-server 許可"
fi

# ---------- 5. autostart ----------
if [ "$AUTOSTART" = 1 ]; then
  PL=~/Library/LaunchAgents/com.yoshihisakaino.claude-rc.plist
  sed "s|__HOME__|$HOME|g" "$R/launchd/com.yoshihisakaino.claude-rc.plist" > "$PL"
  launchctl bootout gui/$(id -u) "$PL" 2>/dev/null || true
  launchctl bootstrap gui/$(id -u) "$PL"
  ok "ログイン時に rc-up を起動（$PL）"
fi

echo
ok "完了。確認: 窓口端末から  ssh <host> cc ls  /  mosh <host> -- cc pi"
