# remote/ — 出先の軽い端末から、家の Mac の Claude Code とシェルを使う

母艦（Mac mini を想定）で Claude Code・リポ・ローカル MCP を動かし、GPD Pocket4 / iPad / Galaxy Fold / iPhone は「窓口」にする。
方針の正本は `~/Documents/github/me/docs/remote-access-mobile-2026-11.md`。

## 2つの入口

| 入口 | 使う場面 | 端末 |
|---|---|---|
| **A. Claude アプリ（Remote Control）** | 指示・承認・進み具合の確認。ターミナル不要 | iPad・Fold・iPhone（Claude アプリ / claude.ai/code） |
| **B. シェル（Tailscale + mosh + tmux）** | git・ログ・手で直す・Claude Code の TUI そのもの | Pocket4（WSL）・iPad（Blink）・Fold（Termux） |

どちらも**会社ごとに分かれる**（`companies` の1行 = tmux セッション1つ = Remote Control サーバー1つ）。会社のディレクトリで起動するので、その会社の `CLAUDE.md` がそのまま効く。

## 中身

| ファイル | 役割 |
|---|---|
| `setup-host.sh` | 母艦の設定。`--system`（sudo: リモートログイン・sshd 鍵のみ・スリープ無効・停電後起動・mosh をファイアウォール許可）、`--autostart`（ログイン時に `rc-up`）、`--jump`（MacBook Air 用：スリープ完全無効・ふたを閉じても寝ない） |
| `bin/cc` | `cc pi` で preferred-inc の tmux セッションへ（無ければ作って `claude --remote-control` を起動）。`cc` だけで一覧 |
| `bin/rc-up` | 会社ごとに `claude remote-control --spawn same-dir --no-create-session-in-dir` を tmux セッション `rc` で常駐（待つだけ。セッションはアプリから開いたときに起動する）。落ちたら15秒後に再起動 |
| `bin/hostwatch` | 10 分ごとにメモリ・ディスクを測って `~/Library/Logs/kaino/hostwatch.csv` に記録。12 時間使っていない Orca の Claude を閉じ、swap が実メモリの 125% を超えたら 1GB 超の playwright-mcp を止め、ディスク空き 25GB 未満で作り直せるキャッシュを消し、swap 実メモリの 50%・ディスク空き 40GB・Orca 4GB で通知する。`hostwatch report` で止まっている Claude セッションの一覧（下の「母艦が落ちる」） |
| `bin/sync-keys` | GitHub に登録した公開鍵を Mac mini の authorized_keys に追加（消さない） |
| `clients/setup-client.sh` | 窓口端末（WSL・Termux・Mac）を1行で設定 |
| `companies` | 略称とディレクトリの対応（hub, pi, aio, mb, q2a, nco, v4w, pa, me） |
| `tmux.conf` | Esc 遅延 10ms・OSC52 クリップボード・extended-keys・画面サイズ違いの端末で同時 attach |
| `launchd/…claude-rc.plist` | `--autostart` が入れる LaunchAgent |
| `clients/ssh_config` | 窓口端末の `~/.ssh/config` に足す分 |
| `clients/termux.properties` | Fold の Termux に Esc/Ctrl/Tab/矢印キーの段を出す |
| `homecam/` | 家のカメラ（Tapo の RTSP）を Mac mini に録画する。留守のときだけ録り、iPhone のショートカットで在宅/留守を切り替える（`homecam/README.md`） |
| `homeassistant/` | Home Assistant（OrbStack）。MCP で me/ の Claude Code から家電を操作し、在宅の判定を homecam に渡す（`homeassistant/README.md`） |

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

## MacBook Air を2台目の母艦にする（2026-12-11）

Mac mini と同じく `ssh air` / `mosh air -- cc pi` で入れる。手順は Mac mini と同じで、違いは次の3つ。

1. `./remote/setup-host.sh --system --jump`（sudo）。ターミナルにフルディスクアクセスが無いと `systemsetup` が失敗するので、スクリプトは `launchctl` で sshd を上げる。
2. システム設定 → 一般 → 共有 → リモートログインの (i) で「リモートユーザのフルディスクアクセスを許可」をオンにする。オフのままだと ssh から `~/Documents` が `Operation not permitted` になり、`cc` が動かない。
3. Tailscale は GUI 版（`brew install --cask tailscale-app`）。システム拡張の許可・ログインは画面で行う。GUI 版の CLI は ssh からは動かない（`cli_guiAlreadyRunning`）。管理画面で Key expiry を無効にする。

4. `./remote/setup-host.sh --tmux-base`：ログイン時に GUI セッションで tmux サーバーを立てる。ssh から最初に立てた tmux（とその中の claude・gh）はキーチェーンを読めず「未ログイン」になるため。初回は「tmux が書類フォルダへのアクセスを求めています」を許可する。素の ssh シェルでは `gh`・`claude` の認証が見えないので、`cc` か `tmux attach -t base` の中で使う。
5. Claude Code のログイン（`/login`）は画面上のターミナルで行う（ssh からはキーチェーンに書けない）。
6. tmux 本体（`readlink -f $(which tmux)`）にフルディスクアクセスを付ける。付けないと、tmux の中で `op` を動かすたびに「tmux がほかのアプリのデータへのアクセスを求めています」が出て止まる（許可しても次の起動でまた出る）。
7. 1Password のサービスアカウントは端末×会社ごとに作る（`claude/op-agent/README.md`）。zsh で `--vault "$v:read_items"` と書くと `:r` が修飾子として効いて名前が崩れるので `"${v}:read_items"` と書く。

Remote Control の常駐（`--autostart`）は入れていない。要るときに `cc <略称>` で起動する（Air はファンなし 16GB）。

## 母艦が落ちる（メモリ・ディスク）— `--hostwatch`（2026-12-25）

`./remote/setup-host.sh --hostwatch` で `jp.kaino.hostwatch` を 10 分ごとに回す。母艦でない Mac（MacBook Pro など）は `./remote/install-hostwatch.sh` だけを流す（`setup-host.sh` は ssh・スリープ設定まで変えるので使わない）。外すときは `--remove`。

入れた端末（2026-12-25）: Mac mini・MacBook Air M3（Air は ssh から git が `--version` でも固まるため、scp で送って入れた。Air の dotfiles は古いまま）。MacBook Pro M5 は未（オフラインだったため。開いたら `cd ~/Documents/github/dotfiles && git pull && ./remote/install-hostwatch.sh`）。Windows（win11-msi）・iPad・iPhone・Fold は macOS 専用のスクリプトなので対象外。

- 原因（2026-12-25 の計測）: Orca で開いた Claude セッションが 2 日で 31 個たまり、各セッションが MCP（playwright・firecrawl・grafana・context7…）を起動して node が 361 個。長く動いた playwright-mcp は 1 個 0.7〜1.9GB に膨らみ、45 個で計 14.9GB。swap 33/34GB（97%）で、落ちる直前だった。OrbStack（twenty-app-dev など）も 5.5GB。
- swap は「使用量 ÷ 実メモリ」で見る。macOS は swap の総量を足りなくなるたびに増やすので、総量に対する割合では判定にならない（Air で 2GB 中 1.3GB が 64% と出て誤報した）。
- 自動でやる（取り消せる）: swap が実メモリの 125%（16GB 機で 20GB）を超えたら 1GB 超の playwright-mcp を止める（Chrome とセッションは残る。そのセッションで再びブラウザを使うときは `/mcp` で再接続）。ディスク空き 25GB 未満で DerivedData・npm の `_cacache`・`brew cleanup`。
- 自動で閉じる（2026-12-26 改野承認）: Orca のターミナルで開いた Claude のうち、最後の入力・応答から 12 時間たったもの。会話は残り、`hostwatch.log` に書いた `claude --resume <id>` で戻れる。応答中・裏でコマンドが動いている・状態が読めないもの、`cc`（tmux）、Remote Control、Orca のボットは閉じない。入力途中で送っていない文と、そのセッション内だけの定期実行（CronCreate）は消える。
- 停止時間は `~/.claude/sessions/<pid>.json`（Claude Code が書く状態。非公開の形式）で見る。以前の「CPU 時間が増えていない」は、待機中も少しずつ増えるためほぼ検出できなかった。Claude Code の更新で形式が変わると何も閉じなくなる（誤って閉じる側には倒れない）。
- 人が決める（通知と `hostwatch report` に出すだけ）: Orca の再起動、OrbStack のコンテナ。
- 通知は Mac mini の画面（terminal-notifier）だけ。出先からは `ssh mini hostwatch report` で見る。
- 使っていない分を起動しない（2026-12-26）: `rc-up` が会社ごとに先に作っていた未使用の9セッションが計約5GB（1つに MCP など約15プロセス）を占め、空の会社別 Chrome 6個も立ち上げていた。`--no-create-session-in-dir` で待受だけにした（9社で約0.4GB）。あわせて Playwright MCP を npx なしの node 直接起動、context7 を HTTP 版（`https://mcp.context7.com/mcp`。設定は各端末の `~/.claude.json`）に変えた。swap は 7.9GB → 5.5GB。
- `rc-up` を止めてすぐ上げ直すと「already served by a terminal」が数分出る。サーバー側の古い登録が切れると自動で復帰するので待つ。
- しきい値はスクリプト先頭の定数。止めた記録は `~/Library/Logs/kaino/hostwatch.log`。

## 窓口端末

**1行で設定**（先に Tailscale を個人 tailnet でログイン・出口ノードは None にしておく）：

```bash
curl -fsSL https://raw.githubusercontent.com/yosh1/dotfiles/master/remote/clients/setup-client.sh | bash -s -- <mac-mini-magicdns-name>
```

mosh・鍵の作成・GitHub への公開鍵登録（`gh` があれば）・`~/.ssh/config` の `Host mini`・Termux なら Esc/Ctrl キーの段まで入る。
そのあと、つながる端末から `ssh mini ~/.local/bin/sync-keys` で Mac mini に新しい鍵を取り込む（GitHub の `yosh1.keys` から追加するだけで、消さない）。

- **GPD Pocket4（WSL）**: `clients/ssh_config` を `~/.ssh/config` に足す → `mosh mini -- cc pi`
- **iPad**: Tailscale ＋ Claude アプリ（入口 A）。シェルは Blink Shell（mosh 対応）で `mosh mini -- cc pi`
- **Galaxy Fold**: Tailscale ＋ Claude アプリ。シェルは Termux（`pkg install openssh mosh`、`clients/termux.properties` を `~/.termux/` へ）
- 鍵は端末ごとに新しく作る。Mac の秘密鍵はコピーしない。

## 停電・再起動のあと（UPS は使わない）

**いまの構成（2026-11-29）**：Mac mini は FileVault オフ・**自動ログインをオン**。停電から戻ると `autorestart` で起動 → 自動ログイン → Tailscale と `rc-up`（LaunchAgent）まで自動で上がる。何もしなくてよい。
自動ログインの代償：家に入った人が Mac mini を触ると中身を見られる。

FileVault をオンにする場合（macOS 26 以降が必要）は、下の手順で外から解除する。

以下は FileVault をオンにした場合の手順（MacBook Air など LAN 内の常時稼働機を踏み台にする）。2026-11-29 時点では使っていない。

1. 停電 → Mac mini は落ちる（ルーターも落ちるので、どのみち外からはつながらない）
2. 復電 → Mac mini は自動起動（`pmset autorestart 1`）して **FileVault の画面で止まる**。Tailscale はまだ動いていない
3. 外から `ssh mini-unlock`（`clients/ssh_config`：Air を踏み台にして Mac mini の LAN IP へ）→ Mac mini のログインパスワードを入れると解除され、起動が進む
4. 解除後に `ssh mini` で入れることを確かめ、必要なら `rc-up`

条件：Apple シリコン・macOS 26 以降・リモートログインがオン・**有線 LAN**・Mac mini の LAN IP をルーターで固定。Air 側は `./remote/setup-host.sh --system --jump`（ふたは開けたまま、充電の最適化をオン）。

**未確認**：SSH で解除したあと、ユーザーのセッション（LaunchAgent・キーチェーン）まで上がるか。

## 再起動のしかた（2026-11-29 の失敗から）

- 外から再起動するときは、`cc` の tmux の中で `sudo shutdown -r now`（パスワードは自分で入れる）。
- `osascript` で loginwindow に再起動を頼む方法は使わない。アプリが終了を拒むと再起動は取り消されるのに、Tailscale などは終了してしまい、外からつながらなくなった（LAN から `open -a Tailscale` で復旧した）。
- Tailscale の「ログイン時に起動」がオフでも上がるよう、LaunchAgent が `open -ga Tailscale` してから `rc-up` を起動する。

## キーチェーンの注意（2026-11-29 確認）

`claude` と `gh` のログイン情報は macOS のキーチェーンにある。**素の `ssh mini` のシェルからは読めない**（`claude` は未ログイン、`gh` は 401 になる）。
`cc`（tmux）の中は、ログイン時に LaunchAgent が立てた tmux サーバーの中なので読める。作業は `mosh mini -- cc pi` か `ssh -t mini cc pi` で入って、tmux の中でする。

## 制約

- 計画した再起動（OS アップデートなど）は `sudo fdesetup authrestart` でも FileVault を飛ばせる。
- Remote Control のサーバーは回線が約10分切れると終了する（公式ドキュメント）。`rc-up` が再起動する。
- Tailscale の Standalone 版（いま入っているもの）は Tailscale SSH のサーバーになれない。macOS 標準の sshd を Tailscale の IP 越しに使う。
