# remote/linux — MSI の GPU 機を Ubuntu にする

Windows 11（`win11-msi`）だった GPU 機（MSI Thin GF63・RTX 4060 Laptop 8GB）を、Ubuntu Server 26.04 LTS（`msi-linux`）に入れ替えるための道具。役目は今までどおり **ローカル LLM（Ollama）と文字起こし（Whisper）**。経緯と機種は `me/docs/remote-access-mobile-2026-11.md`（非公開）。

## なぜ Linux にしたか（2026-12-31 改野が決定）

- Mac と同じ道具（ssh・bash・Docker・Tailscale）がそのまま使え、Claude が扱いやすい。Windows だと PowerShell・資格情報マネージャー用に別の作りが要る。
- Windows でしか動かないものは無く、中身はすべて消してよいと確認した。

## いまの状態（2026-12-31）

- ISO は Mac mini の `~/.cache/kaino/linux/kaino-msi.iso` に作成済み（Wi-Fi「Y」・パスワード9文字・ログインのハッシュ入り）。1Password の項目は「Linux ログイン（MSI）」（生成）と「Wi-Fi Y（自宅）」。
- 残り：USB に書く（下の 2）→ MSI で起動（3）→ Claude が tailnet につなぐ（5）。
- 値を標準入力で渡すときは `{ op read A; op read B; }`。`op read` が改行を付けるので echo を足すと2つ目が空になる（12/31 に一度、Wi-Fi のパスワードが空の ISO ができた。今は空なら止まる）。

## 入れ方（人がやるのは USB を差して起動するところだけ）

1. Mac で ISO を作る：
   `WIFI_SSID=<自宅の SSID> WIFI_REF='op://Claude Agent/<Wi-Fi の項目>/password' remote/linux/build-iso.sh`
   - Ubuntu の ISO を落とし、公式の SHA256 で確かめてから、`autoinstall.yaml`・初回起動の処理・GRUB の `autoinstall` を詰め直す。
   - 自宅にいないとき（テザリング）は 3GB を落とさない。Mac mini で作る：`{ op read <PW>; op read <Wi-Fi>; } | ssh mini 'cd ~/Documents/github/dotfiles/remote/linux && PATH=/opt/homebrew/bin:$PATH STDIN_SECRETS=1 WIFI_SSID=<SSID> ./build-iso.sh'`。Mac mini には ISO（26.04.1・SHA256 確認済み）と xorriso を入れてある（12/31）。
   - ログインのパスワードは 1Password「Linux ログイン（MSI）」（生成済み）を SHA-512 のハッシュにして入れる。ssh は GitHub の `yosh1.keys` の鍵だけ（パスワードでは入れない）。
2. USB（8GB 以上）を Mac に差して `remote/linux/write-usb.sh` で一覧 → `write-usb.sh diskN`。管理者パスワードの画面が出るので本人が入れる。
3. USB を MSI に差し、電源を入れてすぐ **F11** を連打 → USB を選ぶ。**確認なしで内蔵ディスクを消して入る**。終わると自動で再起動する。
4. 初回起動で `firstboot.sh` が 1 回だけ走る（NVIDIA ドライバー・Tailscale・Ollama とモデル 4 つ・Whisper・ファイアウォール）。終わるともう一度再起動する。ログは `/var/log/kaino-firstboot.log`。
5. Claude が家の LAN から `ssh yosh1@msi-linux.local`（Mac mini 経由）で入り、`sudo tailscale up` → 出た URL で承認、管理画面で Key expiry を無効にし、古い `win11-msi` を消す。`~/.ssh/config` の `Host msi` を `msi-linux` に向ける。

## 中身

| ファイル | 役目 |
|---|---|
| `autoinstall.yaml.tmpl` | 自動インストールの雛形。日本語・東京・JIS キーボード、Wi-Fi と有線（Wake-on-LAN）、ディスク全体、ssh は鍵のみ、ふたを閉じても寝ない、`yosh1` は sudo にパスワード不要 |
| `kaino/firstboot.sh`・`kaino-firstboot.service` | 初回起動の処理。二度流しても壊れない。失敗したら `sudo systemctl start kaino-firstboot` で流し直す |
| `build-iso.sh` | ISO を作る。出力 `~/.cache/kaino/linux/kaino-msi.iso` は Wi-Fi のパスワードを含むので 600。USB に書いたら消してよい |
| `write-usb.sh` | USB に書く。内蔵・256GB 超には書かない |

Mac から使うコマンド（`msi-llm`・`msi-transcribe`）は Windows と Linux の両方で動く（`uname` で見分ける）。Whisper は Linux では `~/ai/whisper`（Python 3.12 を uv で用意。Ubuntu 26.04 の Python は新しすぎて ctranslate2 のビルド済みが無いおそれがあるため）。

## 決めたこと・注意

- **鍵・パスワードを USB に入れすぎない**：Tailscale の認証鍵は入れず、LAN から ssh して `tailscale up` する。USB に入るのは Wi-Fi のパスワードとログインのハッシュだけ。
- **sudo にパスワードを付けない**：エージェントの作業機なので、Claude が ssh から管理できるように。入口は ssh 鍵（家の LAN・tailnet から）だけ。
- ファイアウォール（ufw）：ssh は `192.168.0.0/16` と tailnet、Ollama（11434）と mosh は tailnet だけ。
- **この USB は MSI 以外に差して起動しない**（確認なしでディスクを消す）。使い終わったら USB を消すか、別の用途で上書きする。
- 確認したこと（12/31）：雛形を埋めた設定が subiquity の公式スキーマに通る。Mac mini で仮の Wi-Fi で ISO を作り、`/autoinstall.yaml`（ホスト名・ユーザー・SHA-512 ハッシュ・鍵3本）・GRUB の `autoinstall`・`/kaino` の3ファイル・BIOS と UEFI の起動情報が入ることを確かめた（試しの ISO は消した）。
- 未検証（2026-12-31 時点）：実機への導入そのもの。NVIDIA ドライバーが 26.04 で 4060 Laptop を認識するか、Wi-Fi のチップがインストーラーで使えるか。つまずいたら有線でつなぐ。
