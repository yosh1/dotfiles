# remote/windows — Windows の GPU 機（ローカル LLM・文字起こし）

Mac から tailnet 越しに使う Windows のノート（RTX 4060 Laptop 8GB）。機種・経緯は `me/docs/remote-access-mobile-2026-11.md`（非公開）。

## Mac から使う

| コマンド | 中身 |
|---|---|
| `ssh msi` | PowerShell に入る（`~/.ssh/config` の `Host msi`） |
| `msi-transcribe 会議.m4a` | Whisper（large-v3-turbo・GPU）で文字起こし。`会議.txt` を書いて表示する。音声は Windows 側に残さない。1 時間の音声で 5〜6 分（11 倍速を 2 分の音声で計測） |
| `msi-llm "要約して" < メモ.txt` | Ollama（既定 `qwen3:8b`）に投げる。tailnet の外には出ない。細部の正確さは Claude に及ばないので下処理向け |

## Windows 側のセットアップ（2026-12-12 に実施した内容）

1. Tailscale（`winget install Tailscale.Tailscale`）でログイン、管理画面で Key expiry を無効化
2. OpenSSH Server（`Add-WindowsCapability -Online -Name OpenSSH.Server~~~~0.0.1.0`。Windows Update 経由で 20 分以上かかることがある）
   - 鍵：GitHub の公開鍵を `C:\ProgramData\ssh\administrators_authorized_keys`（管理者ユーザーはこちら。`icacls` で Administrators と SYSTEM だけに）
   - `sshd_config` に `PasswordAuthentication no` と `KbdInteractiveAuthentication no`
   - ファイアウォール規則 `OpenSSH-Server-In-TCP` の RemoteAddress を `100.64.0.0/10`（tailnet）だけに
3. Ollama（`winget install Ollama.Ollama`）
   - `OLLAMA_HOST=0.0.0.0:11434` をマシンの環境変数に。ポート 11434 は tailnet からだけ許可する規則を自分で作り、初回起動で Windows が作る「全ネットワーク許可」の規則は消す
   - サーバーは Windows にログインしてから上がる（スタートアップ）
4. Whisper：Python 3.12 → `C:\ai\whisper` に venv → `pip install faster-whisper nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"`、`winget install Gyan.FFmpeg`、`transcribe.py` を `C:\ai\whisper\` に置く
   - PyAV 19 は faster-whisper 1.2.1 と合わない（`open() got an unexpected keyword argument 'metadata_errors'`）。古い PyAV は Windows 用のビルド済みが無いので、`transcribe.py` は ffmpeg で読み込む
5. 電源：電源接続中はスリープ・休止なし、ふたを閉じても何もしない（`powercfg`）。ログオン中は Windows Update で自動再起動しない（ポリシー `NoAutoRebootWithLoggedOnUsers`）

## Chrome リモートデスクトップで操作するときのコツ

- こちらで書いたクリップボードは、ブラウザのタブを一度切り替えると Windows 側に同期される
- 管理者の PowerShell は検索 → 「管理者として実行」。UAC の「はい」も CRD から押せる
