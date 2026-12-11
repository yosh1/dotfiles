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

## 入れてあるモデルと速さ（実用的なものだけ残した）（2026-12-12・RTX 4060 Laptop 8GB・`ollama-bench.py`）

同じ日本語の要約を頼んだ結果。8GB に収まるものは GPU だけで動いて速く、12B 以上は一部が CPU に回って遅くなる。

| モデル | 大きさ | 速さ | GPU に載る割合 | 向いていること |
|---|---|---|---|---|
| `gemma3:4b` | 3.4GB | 59 tok/s | 100% | 軽い分類・抽出を大量に。「案が出た」を「結論が出ず」程度には正しく要約 |
| `qwen3:8b`（既定） | 5.2GB | 33〜41 tok/s | 100% | 日本語の要約・下書きの標準 |
| `qwen2.5vl:7b` | 6.0GB | 43 tok/s | 100% | 画像も読める（スクリーンショット・書類の読み取り） |
| `bge-m3` | 1.2GB | — | — | 埋め込み（1024 次元）。文書の検索・似た文の探索用 |

12B・14B（gemma3:12b・qwen3:14b）は 6 割しか GPU に載らず 9〜11 tok/s と遅いので外した。DeepSeek（deepseek-r1:8b）は要約の日本語が崩れ（「持ち越しることになった」）、計算問題で考え込んで 10 分返らなかったので外した。

計算・論理は `MSI_THINK=1`（qwen3 に考えさせる）。「1.2 億円は前年比 20% 増、前年は？」を、考えないと 8000 万円と誤答、考えさせると 25 秒で 1.0 億円。使い分けは `MSI_MODEL=gemma3:4b msi-llm "..."`。一度に GPU に載るのは 1 つ（8GB）なので、切り替えのたびに読み込みに数秒かかる。
