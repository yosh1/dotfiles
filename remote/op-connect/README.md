# 1Password Connect（Mac mini）

Claude が 1Password を読む経路を、サービスアカウントから Mac mini の Connect サーバーに替えたもの（2026-12-27）。

## なぜ

- サービスアカウントの上限は、トークンごとに 1 時間 1,000 回と、**個人アカウント全体で 24 時間 1,000 回**（個人・Families プラン）。6 社のトークンは同じアカウントにあるので、全社で 1 日 1,000 回を分け合う。12/26〜27 に 2FA の棚卸しの一括読みで使い切り、全社のログインが止まった。
- Connect は中身を手元にキャッシュするので、読み直しは無制限。2025-02-27 から全プランで無料（Families はファミリーの管理者が作れる）。

## 構成

```
Claude（MacBook / Mac mini）
  └ op ラッパー（claude/op-agent/op-shim.sh）・op-login（login-core.mjs）
      ├ Connect が生きている → http://<mini>:8770（tailscale serve）→ 127.0.0.1:18080（OrbStack の connect-api）
      └ 落ちている・未対応のコマンド → サービスアカウント（従来どおり）
```

- サーバー名は `claude-mac-mini`。許す金庫は `profiles.mjs` の me の金庫（16 件。Private は Connect の仕様で許せない）。
- トークンは会社ごとに読み取り専用（`claude-<会社>`）で、金庫の範囲はサービスアカウントと同じ。キーチェーンの `op-connect-claude-<会社>` に、MacBook と Mac mini の両方で入っている。
- 接続先は `~/.config/kaino/op-connect-host`（Mac mini は `http://127.0.0.1:18080`、ほかは tailnet 経由）。リポには書かない。
- 資格情報 `1password-credentials.json` は Mac mini の `~/op-connect/` にだけある（600）。

## Connect に回るもの・回らないもの

| 使い方 | 読み先 |
|---|---|
| `op read`・`op inject`・`op run`・`op item get --format json` | Connect |
| op-login（一覧・ID/パスワード・ワンタイムコード） | Connect の REST API（`totp` 欄で今のコードが返る） |
| `op item list`・`op vault list`・`op item get --otp`・`op document get` | サービスアカウント（CLI が Connect に対応していない） |
| 新規保存（`op item create`。自社の金庫だけ） | 書き込み用のサービスアカウント（2027-01-01。`claude/op-agent/README.md`） |
| ほかの書き込み（edit・move・delete）・人のターミナル | 本人のログイン（従来どおり） |

`OP_AGENT_NO_CONNECT=1` で Connect を使わない。

## 入っている端末（2026-12-27）

| 端末 | 状態 |
|---|---|
| Mac mini | Connect 本体。`127.0.0.1:18080` で読む |
| MacBook Pro M5 | 入れた。op ラッパー・op-login とも Connect 経由を確認 |
| MacBook Air M3 | ✅ 入れた（`add-client.sh`）。op-login と `op read` の Connect 経由を確認（12/31。サービスアカウントの記録0件）。op 本体が `Caskroom/1password-cli/2.43.0/op` の場所でだけ起動前（`_dyld_start`）に止まっていたが、再起動で直った（隔離属性を外す・入れ直す・フォルダを作り直す、では直らなかった） |
| WIN11-MSI | 未（12/27 はオフライン。キーチェーンが無いので、入れるなら別の仕組みが要る） |
| iPhone・iPad・Z Fold8 | 対象外（Claude Code・op を動かさない） |

端末を足すときは、トークンが入っている Mac で `remote/op-connect/add-client.sh <ssh 先>`。相手の dotfiles は op-agent と op-connect のフォルダだけを既定のブランチにそろえ、ほかの未コミットの変更には触らない。

## 導入・やり直し

```
MINI=<user@mac-mini> remote/op-connect/setup.sh
```

手元の Mac で実行する。サーバーとトークンの作成で 1Password の承認が出る。作り済みのもの（サーバー・キーチェーンにあるトークン）は飛ばす。

## 確かめたこと（2026-12-27）

- 会社ごとのトークンで見える金庫の数：me 16・preferred-inc 6・aiosoken 1・macbee 1・q2a 2・newcreator-org 2（profiles.mjs と一致）
- サービスアカウントの上限を使い切った状態で、`op read`・`op item get --format json` が Connect 経由で読めた
- op-login の読み取り部分：me のログイン項目 1,343 件の一覧（初回 9〜12 秒、以後 24 時間キャッシュ）・ID とパスワード欄・6 桁のワンタイムコード
- 通し試験：MacBook の me の Chrome で login.ngrok.com を開き、`op-login` が Connect 経由で候補 1 件を選び、メールとパスワードの欄に入れた（送信はせず、確かめたあと欄を消した）。Mac mini では tmux の中で読み取り部分を確認（0.6 秒）
- **未検証**：Connect を止めたときにサービスアカウントへ戻る op-login の経路（上限が戻ってから確かめる）

## 注意

- OrbStack が止まると Connect も止まる（`orb config set app.start_at_login true` 済み）。止まっている間はサービスアカウントに戻るので、ログインは続くが上限は効く。
- トークンに期限は付けていない。漏れたら 1Password の「開発者」→ Connect サーバーからトークンを取り消し、キーチェーンの `op-connect-claude-<会社>` を消して setup.sh をやり直す。
