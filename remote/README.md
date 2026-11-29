# remote/ — 出先の軽い端末から、家の Mac の Claude Code とシェルを使う

母艦（Mac mini を想定）で Claude Code・リポ・ローカル MCP を動かし、GPD Pocket4 / iPad / Galaxy Fold / iPhone は「窓口」にする。
方針の正本は `~/Documents/github/me/docs/remote-access-mobile-2026-11.md`。

## 2つの入口

| 入口 | 使う場面 | 端末 |
|---|---|---|
| **A. Claude アプリ（Remote Control）** | 指示・承認・進み具合の確認。ターミナル不要 | iPad・Fold・iPhone（Claude アプリ / claude.ai/code） |
| **B. シェル（Tailscale + mosh + tmux）** | git・ログ・手で直す・Claude Code の TUI そのもの | Pocket4（WSL）・iPad（Blink / Moshi）・Fold（Termux） |

どちらも**会社ごとに分かれる**（`companies` の1行 = tmux セッション1つ = Remote Control サーバー1つ）。会社のディレクトリで起動するので、その会社の `CLAUDE.md` がそのまま効く。

## 中身

| ファイル | 役割 |
|---|---|
| `setup-host.sh` | 母艦の設定。`--system`（sudo: リモートログイン・sshd 鍵のみ・スリープ無効・停電後起動・mosh をファイアウォール許可）、`--autostart`（ログイン時に `rc-up`） |
| `bin/cc` | `cc pi` で preferred-inc の tmux セッションへ（無ければ作って `claude --remote-control` を起動）。`cc` だけで一覧 |
| `bin/rc-up` | 会社ごとに `claude remote-control --spawn same-dir` を tmux セッション `rc` で常駐。落ちたら15秒後に再起動 |
| `companies` | 略称とディレクトリの対応（hub, pi, aio, mb, q2a, nco, v4w, pa, me） |
| `tmux.conf` | Esc 遅延 10ms・OSC52 クリップボード・extended-keys・画面サイズ違いの端末で同時 attach |
| `launchd/…claude-rc.plist` | `--autostart` が入れる LaunchAgent |
| `clients/ssh_config` | 窓口端末の `~/.ssh/config` に足す分 |
| `clients/termux.properties` | Fold の Termux に Esc/Ctrl/Tab/矢印キーの段を出す |

## 母艦のセットアップ

```bash
cd ~/dotfiles   # または ~/Documents/github/dotfiles
./remote/setup-host.sh                 # 1. ユーザー側（sudo 不要）
# 2. 窓口端末の公開鍵を ~/.ssh/authorized_keys に足す（1端末1鍵）
./remote/setup-host.sh --system        # 3. sudo の設定
claude remote-control                  # 4. 初回だけ手で起動して「Enable Remote Control?」に y → Ctrl+C
./remote/setup-host.sh --autostart     # 5. 以後はログイン時に rc-up が上がる
```

Claude Code の `/config` で **Push when actions required** と **Push when Claude decides** をオンにすると、承認待ち・完了がスマホに通知される。

## 窓口端末

- **GPD Pocket4（WSL）**: `clients/ssh_config` を `~/.ssh/config` に足す → `mosh mini -- cc pi`
- **iPad**: Tailscale ＋ Claude アプリ（入口 A）。シェルは Blink Shell か Moshi（mosh 対応）で `mosh mini -- cc pi`
- **Galaxy Fold**: Tailscale ＋ Claude アプリ。シェルは Termux（`pkg install openssh mosh`、`clients/termux.properties` を `~/.termux/` へ）
- 鍵は端末ごとに新しく作る。Mac の秘密鍵はコピーしない。

## 制約

- **FileVault が On なので、停電・再起動の後はログイン画面で止まる**（Tailscale・sshd は上がっても、ユーザーの LaunchAgent と鍵束は動かない）。OS アップデートなど計画した再起動は `sudo fdesetup authrestart` で。
- Remote Control のサーバーは回線が約10分切れると終了する（公式ドキュメント）。`rc-up` が再起動する。
- Tailscale の Standalone 版（いま入っているもの）は Tailscale SSH のサーバーになれない。macOS 標準の sshd を Tailscale の IP 越しに使う。
