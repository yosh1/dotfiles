#!/bin/bash
# Make this Mac the host that iPad / Galaxy Fold / GPD Pocket connect to.
# Intended for the always-on Mac mini. Safe to re-run.
#
#   ./remote/setup-host.sh              user-level setup (no sudo)
#   ./remote/setup-host.sh --system     also: Remote Login, sshd hardening, power, firewall (sudo)
#   ./remote/setup-host.sh --autostart  also: start rc-up at login (LaunchAgent)
#   ./remote/setup-host.sh --tmux-base  start a tmux server in the GUI session at login (no rc-up).
#                                       Needed so claude/gh run from ssh (via cc) can read the keychain.
#   ./remote/setup-host.sh --hostwatch  every 10 min: watch swap/disk, stop bloated playwright-mcp, notify (bin/hostwatch)
#   ./remote/setup-host.sh --jump       MacBook Air role: always-on jump host on the home LAN
#                                       (used to unlock the Mac mini's FileVault over SSH after a power cut)
set -e

DOTFILES="$(cd "$(dirname "$0")/.." && pwd)"
R="$DOTFILES/remote"
info() { printf "\033[36m[info]\033[m %s\n" "$1"; }
warn() { printf "\033[33m[warn]\033[m %s\n" "$1"; }
ok()   { printf "\033[32m[ok]\033[m   %s\n" "$1"; }

SYSTEM=0; AUTOSTART=0; JUMP=0; TMUXBASE=0; HOSTWATCH=0
for a in "$@"; do
  case "$a" in --system) SYSTEM=1 ;; --autostart) AUTOSTART=1 ;; --jump) JUMP=1 ;; --tmux-base) TMUXBASE=1 ;; --hostwatch) HOSTWATCH=1 ;; esac
done

# FileVault can be unlocked over SSH after a restart only on Apple silicon + macOS 26+
MACOS_MAJOR="$(sw_vers -productVersion | cut -d. -f1)"
if [ "$MACOS_MAJOR" -lt 26 ]; then
  warn "macOS $MACOS_MAJOR: 再起動後の FileVault を SSH で解除できない（macOS 26 以降が必要）"
fi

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
ln -sf "$R/bin/sync-keys" ~/.local/bin/sync-keys
chmod +x "$R/bin/"*
ok "~/.tmux.conf, ~/.local/bin/{cc,rc-up,sync-keys}"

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
fdesetup status | grep -q "On" && info "FileVault On：再起動後は MacBook Air 経由で ssh mini-unlock して解除する（README）"

# ---------- 4. system (sudo) ----------
if [ "$SYSTEM" = 1 ]; then
  info "sudo の設定を行う"
  # Remote Login (sshd)
  if ! sudo systemsetup -getremotelogin 2>/dev/null | grep -q On; then
    # systemsetup needs Full Disk Access for the terminal; launchctl does not (2026-12-11, MacBook Air)
    sudo systemsetup -setremotelogin on 2>/dev/null || {
      sudo launchctl enable system/com.openssh.sshd
      sudo launchctl bootstrap system /System/Library/LaunchDaemons/ssh.plist 2>/dev/null || true
    }
    nc -z localhost 22 2>/dev/null && ok "sshd 起動" \
      || warn "sshd が上がらない。システム設定 → 一般 → 共有 → リモートログイン をオンにする"
  fi
  warn "共有 → リモートログイン の (i) で『リモートユーザのフルディスクアクセスを許可』をオンにする（オフだと ssh から ~/Documents が読めず cc が動かない）"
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
  if [ "$JUMP" = 1 ]; then
    # MacBook Air: keep the lid OPEN (closed lid without a display = sleep). Screen off after 2 min.
    # Display never turns off on AC: on this Air, "require password after display off" is forced to
    # "immediately" (iPhone Mirroring / system), so a display-off always ends at the lock screen (2026-12-12).
    sudo pmset -c sleep 0 disksleep 0 displaysleep 0 womp 1 tcpkeepalive 1
    # Never sleep, even on battery or with the lid closed (2026-12-11 改野「スリープしないように」).
    # Undo: sudo pmset -a disablesleep 0
    sudo pmset -a sleep 0 disksleep 0 womp 1 tcpkeepalive 1 powernap 0
    sudo pmset -a disablesleep 1
    ok "pmset: スリープなし（バッテリー・ふたを閉じても。戻すときは pmset -a disablesleep 0）"
    warn "システム設定 → バッテリー → 『バッテリー充電の最適化』をオンにする（つなぎっぱなし対策）"
  else
    # Mac mini: never sleep, wake on network, power back on after an outage
    sudo pmset -c sleep 0 disksleep 0 displaysleep 10 womp 1 tcpkeepalive 1
    sudo pmset -a autorestart 1 2>/dev/null || true
    ok "pmset: スリープなし・停電後に自動起動（FileVault は MacBook Air 経由の SSH で解除）"
    networksetup -listallhardwareports | grep -q Ethernet && \
      route -n get default 2>/dev/null | grep -q 'interface: en0' && ok "有線 LAN（en0）が既定経路" || \
      warn "有線 LAN を推奨（再起動直後の FileVault 解除は有線が確実）。ルーターで LAN IP を固定する"
  fi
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

# ---------- 6. tmux server in the GUI session ----------
if [ "$TMUXBASE" = 1 ]; then
  PL=~/Library/LaunchAgents/com.yoshihisakaino.tmux-base.plist
  cp "$R/launchd/com.yoshihisakaino.tmux-base.plist" "$PL"
  launchctl bootout gui/$(id -u) "$PL" 2>/dev/null || true
  launchctl bootstrap gui/$(id -u) "$PL"
  ok "ログイン時に GUI セッションで tmux を起動（$PL）"
  warn "初回は画面に『tmux が書類フォルダへのアクセスを求めています』が出る。許可しないと tmux が止まったままになる"
  warn "op（1Password CLI）を tmux の中で使うと『tmux がほかのアプリのデータへのアクセスを求めています』が毎回出て止まる。システム設定 → プライバシーとセキュリティ → フルディスクアクセス に $(readlink -f "$(command -v tmux)") を足す"
fi

# ---------- 7. hostwatch (memory / disk watchdog) ----------
if [ "$HOSTWATCH" = 1 ]; then
  # launchd からは ~/Documents の中を読めない（TCC）ので、本体を ~/.local/libexec に写して使う
  mkdir -p ~/.local/libexec/kaino ~/Library/Logs/kaino
  cp "$R/bin/hostwatch" ~/.local/libexec/kaino/hostwatch && chmod +x ~/.local/libexec/kaino/hostwatch
  ln -sf ~/.local/libexec/kaino/hostwatch ~/.local/bin/hostwatch
  PL=~/Library/LaunchAgents/jp.kaino.hostwatch.plist
  sed "s|__HOME__|$HOME|g" "$R/launchd/jp.kaino.hostwatch.plist" > "$PL"
  plutil -lint "$PL" >/dev/null
  launchctl bootout gui/$(id -u)/jp.kaino.hostwatch 2>/dev/null || true
  launchctl bootstrap gui/$(id -u) "$PL"
  ok "hostwatch: 10 分ごと（記録 ~/Library/Logs/kaino/hostwatch.csv・hostwatch report で一覧）"
fi

echo
ok "完了。確認: 窓口端末から  ssh <host> cc ls  /  mosh <host> -- cc pi"
