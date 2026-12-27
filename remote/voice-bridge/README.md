# voice-bridge：声（Siri ショートカット）から Mac mini の Claude に頼む

iPhone・Apple Watch・AirPods の「Hey Siri, ティム」→ 口述 → Tailscale → Mac mini の `claude -p` → 返事を読み上げ。
家の外でも同じように使える。マイク端末（ESP32-S3）を買う前に、声で頼む使い方が定着するかを確かめるための入口（2026-12-26）。

```
iPhone ショートカット ──POST /ask──▶ tailscale serve（tailnet :8765・Tailscale-User-Login を付ける）
                                        └▶ 127.0.0.1:8766 server.py ─▶ claude-agent -p（~/Documents/github で起動）
```

## 入れる・外す（Mac mini）

```sh
remote/voice-bridge/install.sh            # 入れる・server.py を直したら流し直す
remote/voice-bridge/install.sh --remove   # 外す（launchd と tailscale serve を戻す）
```

- 先に `me/tools/agent-jobs/install.sh`（`claude-agent` と長期トークン）が入っていること。
- 許可する利用者は、その端末の Tailscale のログイン名（自分）を install.sh が読み取って launchd に渡す。公開リポなのでここに書かない。
- ログ：`~/Library/Logs/kaino/voice/YYYY-MM.log`（受付・完了・拒否と文字数だけ。依頼文と返事は残さない）。

## 守り

| 何を | どうやって |
|---|---|
| 自分以外を断る | 127.0.0.1 だけで待ち、外からは tailscale serve 経由だけ。serve が付ける `Tailscale-User-Login` を照合する。iPhone にトークンを置かない。名乗りを偽った要求は serve が本物の名前に書き換える（12/26 実測） |
| 声で送信させない | 声には本人確認が無い（テレビ・来客でも動く）。`CLAUDE_AUTONOMY_ASK=1` で送信・投稿・マージ・デプロイを hook が止める。指示でも下書きまでにさせる |
| 居座り | stream-json の `result` で返事を確定し、20 秒待って終わらなければプロセスグループごと止める（12/26 に裏の `op item list` が止まって 5 分返らなかった） |
| 同時実行 | 1 件ずつ。処理中は「前の依頼をまだ処理しています」と返す |

## iPhone のショートカット

**楽な方法**：`make-shortcuts.py` で作って `shortcuts sign` した `.shortcut` を iCloud Drive の `Claude/` に置いてある（12/26）。iPhone のファイル App → iCloud Drive → Claude で 2 つをタップし「ショートカットを追加」。12/27 に実機で取り込めることと「ティムの結果」が通ることを確かめた（iPhone の Tailscale が切れていると「hostname could not be found」になる）。

**手で作る場合**

前提：iPhone の Tailscale がつながっていること（Tailscale アプリの設定で「VPN On Demand」をオンにしておくと切れにくい）。
URL の `<mini>` は Mac mini の MagicDNS 名（`tailscale serve status` に出る。実際の値は `me/docs/human-only-ops-elimination-2026-12.md`）。

**1. 「ティム」**（Siri で「ティム」と言うと起動。12/27 に「クロード」から改名：「クロード」だと Siri が Claude アプリや Web 検索に回してしまった）
1. 「テキストを音声入力」：言語＝日本語、聞き取りを停止＝一時停止後
2. 「URL の内容を取得」：URL＝`http://<mini>:8765/ask`、方法＝POST、本文を要求＝JSON、フィールド `text`（テキスト）＝「音声入力されたテキスト」
3. 「テキストを読み上げる」：入力＝「URL の内容」

**2. 「ティムの結果」**（45 秒で終わらなかった依頼の答えを聞く）
1. 「URL の内容を取得」：URL＝`http://<mini>:8765/last`（GET）
2. 「テキストを読み上げる」

## 共有シートから渡す（2026-12-27）

- ショートカット「Claude に渡す」は共有シートに出る。写真・PDF・ファイル・URL・文字を 1 件ずつ `POST /drop` に送り、返事（「受け取りました」）を通知に出す。
- Mac mini は `~/.local/share/kaino/drop/` に保存し（600）、1 件ずつ claude の Skill `file-intake` で会社を決めて置き場に入れ、コミット・Push して元ファイルを消す。対応が要る郵便物・請求書は期限と要点を記録し、タスクの置き場に 1 件入れる。会社や置き場が決まらなければ置かずに残す。
- 声の依頼とは別の列なので、同時に動く。結果は「ティムの結果」で声の結果に続けて読み上げる（一度読んだものは繰り返さない）。`GET /drops` で直近 5 件。
- 送信・支払い・申込・予約・公開はしない（`CLAUDE_AUTONOMY_ASK=1` と追加のシステムプロンプト）。
- 確かめたこと：偽の claude で 11 項目（受付・待ち件数・既読・拒否・空・上限・/ask）。本番で MacBook から tailnet 越しに試験用テキストを送り、約 10 秒で「置かずに残す」と返った。
- **未検証**：iPhone での取り込み、写真・PDF・URL を共有したときの本文の形（とくに URL がテキストで届くか）、ファイル名（今は Content-Type から拡張子だけ決め、名前は shared）。

## 分かっている制約（12/26 時点）

- 返事まで：簡単な質問で約 5 秒、道具を使うと 10〜60 秒。45 秒を超えると「あとで結果を聞いて」と返し、裏で続ける。ショートカット側の待ち時間の上限は未検証。
- 先に普段のログインの claude（claude.ai の Todoist・Gmail・カレンダー連携が使える）で動かし、起動直後に認証で失敗したら無人用の長期トークンの claude-agent で動かし直す（連携は使えないが期限で切れない）。順番は環境変数 `VOICE_CLAUDES`。
- 起動フォルダは `~/Documents/github`（振り分けの CLAUDE.md）。会社は依頼の中身から決めさせる。
