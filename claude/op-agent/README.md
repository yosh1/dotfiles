# op-agent: Playwright MCP ＋ 1Password の自動ログイン（会社別・出先から使える）

承認なしでブラウザ操作とログインを行う構成（2026-12-10）。母艦の Mac mini に入れて、出先からは Claude アプリ（Remote Control）で指示し、画面が要るときは Sill で見る。MacBook Pro にも同じものを入れる。

```
iPhone / Fold / iPad
  ├─ Claude アプリ（Remote Control）──▶ Mac mini の Claude Code（会社ごと）
  │                                        ├─ Playwright MCP ─▶ 常駐 Chrome（会社ごとのプロフィール・ポート）
  │                                        └─ op-login MCP ─▶ 1Password（会社ごとのサービスアカウント。Touch ID 不要）
  └─ Sill ──▶ Mac mini の画面（CAPTCHA・SMS コードなど人の手が要るときだけ）
```

## 部品

| ファイル | 役割 |
|---|---|
| `profiles.mjs` | 会社の決め方と、会社ごとのポート・プロフィール・金庫の表。Claude Code を起動したディレクトリ（`~/Documents/github/<会社>/`）で決まる。会社でなければ `me` |
| `playwright-mcp.sh` | MCP `playwright` の起動コマンド。会社の Chrome（`~/.playwright-mcp-profiles/<会社>`）を CDP 付きで1つだけ常駐させ、`@playwright/mcp@0.0.86` をつなぐ。このフォルダで `npm install` 済みなら node で直接起動し、無ければ npx（待つだけの npm プロセスが1セッションに1個増える）。版を上げるときは `package.json` と `MCP_VERSION` をそろえる |
| `login-core.mjs` | ログイン入力の本体 |
| `item-index.mjs` | 項目一覧の保存と取り直し・`op` の呼び出し・上限の判定 |
| `op-login-mcp.mjs` | MCP `op-login`（`login_candidates`・`login_fill`）。依存なしの stdio サーバー |
| `op-login.mjs` | 同じことを手で試す CLI（`~/.local/bin/op-login`） |
| `op-shim.sh` | `~/.local/bin/op` にリンク。Claude の中（`CLAUDECODE=1`）の読み取り（item get/list・read・inject・run・vault list・whoami）だけ、会社のサービスアカウントで動かす。書き込みと人の操作は本物の `op`（本人のログイン）へ渡す。`OP_AGENT_USE_DESKTOP=1` で本人のログインを強制 |
| `brand-profile.mjs` | 会社の Chrome のプロフィールに「Claude <会社>」の名前を付ける（起動直前に `playwright-mcp.sh` が呼ぶ。Sill で画面を見たとき見分けるため。テーマ色は Chrome が消すので付けない） |
| `move-private.py` | 1回だけ使った移行スクリプト（Private のログインを Claude Agent 金庫へ移動） |

## 会社の表

| 会社 | ポート | 金庫（サービスアカウントが読むだけ） |
|---|---|---|
| me（改野個人・その他） | 9333 | **Private 以外の全16金庫**（2026-12-10 改野指示。Private はサービスアカウントが読めない仕様） |
| preferred-inc | 9341 | Preferred Inc.、｜IT、｜Slow Rush Coffee、｜みやび不動産、｜[Ext] CORES、｜[Ext] Sazae（「｜管理者」は入れない） |
| aiosoken | 9342 | AIO総研（「AIO総研｜管理者」は入れない） |
| macbee | 9343 | Macbee Planet Inc.（my.1password.com 側の共有金庫）。会社の 1Password（`macbeeplanet.1password.com`：Employee・MP-管理本部・MPグループ共通）は `--account macbeeplanet.1password.com` を付けると本人のログインで読む |
| q2a（Mac mini は `q2a-inc`） | 9344 | Q2A Inc.、newCreator Inc. |
| newcreator-org | 9345 | newCreator.org、newCreator.org｜日本数学検定協会 |
| v4w-llc | 9346 | なし（ブラウザ操作だけ） |
| preferred-agency | 9347 | なし |

* `--account` で `my.1password.com` 以外（会社の 1Password）を指すと、読み取りでもサービスアカウントを使わず本人のログインで動く（2026-12-11 改野指示「Macbee のも CLI から見れるようにして」）。サービスアカウントは Employee・Private・Personal 金庫を読めず、あとから金庫も足せない仕様なので、会社アカウント用のサービスアカウントは作っていない。本人のログインなので、1Password アプリがロック中なら Touch ID が要る。
* 金庫を増やしたら `profiles.mjs` に足し、**サービスアカウントを作り直す**（あとから金庫を足せない仕様）。金庫の一覧は `op vault list --account my.1password.com` で全件を見る（12/10 に `head` で切って7金庫を見落とした）。

## 1Password 側

* アカウントは `my.1password.com`（Families）。
* **サービスアカウントは端末×会社ごと**に作った（例「Claude Code preferred-inc (MacBook Pro)」）。端末をなくしたら、その端末の分だけ 1Password.com で取り消せる。権限は `read_items` だけ。
* トークンは各端末の macOS キーチェーンだけに置く（サービス名 `op-sa-claude-<会社>`）。ファイル・環境変数・リポには置かない。
* サービスアカウントは Private 金庫を読めない（仕様）。そのため **Private のログインを「Claude Agent」金庫へ移動した**（2026-12-10 改野判断。コピーは重複とずれが出るのでやめた）。自動入力・アプリ・スマホはこれまでどおり使える。新しいログインは Claude Agent 金庫に保存すると Claude も使える。
  * 移動の結果（2026-12-10）: 746件中 **671件を移動**。Private に残ったのは75件。
    * 56件は「Google でサインイン」など SSO 型（CLI が扱えない型。パスワードを持たないので支障なし）。
    * 19件は形式が古く、CLI の移動・編集・削除がすべて「Field of unexpected type」で弾かれる。`move-legacy.py` で型を直した新しい項目を Claude Agent 金庫に作った（タグ `legacy-recreated`。ID・パスワード・URL がハッシュで19/19一致）。**元の19件は CLI で消せないので、1Password アプリで Private から手で削除する**（消すまでは自動入力に2件ずつ出る）。
  * ログイン以外（2026-12-10）: API キー・銀行・本人確認書類など28件を移動。クレジットカード16件は有効期限の欄（空の `validFrom`）の型が古く移動・削除が弾かれるので、空欄を除いた新しい項目を Claude Agent 金庫に作った（欄の数を照合）。**元の16件も Private から手で削除する**。
  * 移動中に 409 の再試行で2件が二重に作られたので、片方をアーカイブした（Wi2・TechTrain）。もとから Private に重複していた6組はそのまま。
* 読み取りには上限がある。次の「読み取りの上限」を見る。1回の入力で読むのは1件。

## 読み取りの上限（2026-12-27）

**アカウント全体で1日（24時間）1,000回**（Families。読み書きの合計）。全端末・全会社のサービスアカウントが同じ枠を分け合う。これとは別に、トークンごとに1時間あたり読み取り1,000回の上限がある（[公式の表](https://www.1password.dev/service-accounts/rate-limits)）。12/27 に1日の枠を使い切り、定期実行と自動ログインが止まった。

* 数え方: `op read`・`op item get` は、金庫か項目を名前で指定すると3回、**両方 ID なら1回**。`op item list` は金庫を絞らないと「1＋金庫の数」回、金庫を ID で絞ると2回（[公式の表](https://www.1password.dev/service-accounts/use-with-1password-cli#commands-that-make-multiple-requests)）。スクリプトでは ID で指定し、`op item list` をくり返さない。
* 項目一覧は金庫ごとに1日使い回す（`~/.cache/op-agent/items-<会社>.json`。項目の ID・名前・URL・伏せた ID・金庫の名前と ID と、金庫ごとに取った時刻だけ。値は保存しない）。金庫の ID は一度引いたら使い回し、権限の無い金庫があるときだけ1日に1回 `op vault list` で引き直す。
* 取り直すのは要る金庫だけ（2026-12-27）。
  * 今のページに合う項目があり、その金庫が1日以内に取ったもの → op を呼ばない。1日たっていたら、その金庫だけ取り直す。
  * 合う項目が無い → まだ取っていない金庫（会社の並び順）→ 取ってから長い金庫の順に1つずつ取り、見つかったところで止める。どの金庫にも無いサイトだけは全部の金庫を見る。
  * `login_candidates` に `refresh: true`（CLI は `--refresh`）→ 全部の金庫。
  * **取り直しは会社ごとに10分に1回まで**（失敗した回も数える）。ただし、まだ一度も取っていない金庫は1つにつき1回だけなので、10分以内でも取る（上限に掛かったあとは取らない）。
  * 取れなかった金庫・項目があったのに急に0件を返した金庫は、前の一覧を残す。1件も無い一覧は保存しない。
* すでに項目があるサイトに2つ目のログインを足したときは、`refresh: true` を付けるまで最長1日出てこない。
* 回数の比べ方: `node claude/tests/op-requests-bench.mjs`（偽の `op` で、直す前・PR #19・作業中の版を同じ1日の想定で数える。想定は仮のもの）。
* 上限のときは「読み取り上限に達しています」（`limited: true`）と返す。「金庫にありません」とは返さず、空の一覧も保存しない。
* 使った分は `~/.cache/op-agent/calls.log` で追える（`op-shim.sh` が書く。時刻・サブコマンド・呼び出し元だけ。引数の値・`op://` の参照先・トークンは残さない。1MB で `calls.log.1` に送る）。`/opt/homebrew/bin/op` を直接呼ぶスクリプトの分は残らない。端末ごとの記録なので、ほかの Mac の分はその Mac で見る。
* 残りとリセットの目安は `op service-account ratelimit`。上限を避けるために別のアカウントやトークンへ切り替えない。
* テスト: `node --test claude/tests/op-agent.test.mjs`（偽の `op` を使い、1Password にはつながない）。

## 安全のための決まり

* **ページの登録ドメインと項目の URL が一致するときだけ**入れる（`item` を指定しても同じ）。偽サイトに誘導されても入れない。
* 値は返さないので、Claude の会話に入らない。候補には ID の一部だけ（`ac***@pref.co.jp`）を出す。
* CDP ポートは 127.0.0.1 だけで待ち受ける。ただし同じ Mac のプロセスからはログイン済みの Chrome を操作できる。

## 既知の穴: スナップショットにパスワードが平文で出る（2026-12-14）

`login_fill` で入れたパスワードは、ログインが進まずに欄に残っていると、Playwright の `browser_snapshot`（アクセシビリティの読み取り）に `textbox "Password": <値>` として**平文で出る**。会話の記録と `~/.playwright-mcp-output/<会社>/*.yml` に残る。

- 12/14: AWS (Pref) のルートでログインしようとして、ルート用のボタンが押せないまま IAM 用の欄に入り、直後のスナップショットに出た。同じ掃除で、12/11〜12/13 の別セッションのファイル7件（Cloudflare ほか）にも平文で残っていたので消した。該当のパスワードは変える（preferred-inc `TODO.md`）
- 直し方の案（未実装・改野判断）: ①`login_fill` の最後に、数秒たっても画面が移らなければパスワード欄を空にする ②PreToolUse hook で、`login_fill` の直後の `browser_snapshot` を止める ③`~/.playwright-mcp-output` を定期的に掃除する
- それまでの運用: `login_fill` の前にスナップショットで欄を確かめ、入れた後は `browser_snapshot` を使わずにスクリーンショットで進み具合を見る

## セットアップ（端末ごと）

```bash
cd ~/Documents/github/dotfiles/claude/op-agent && npm install
ln -sf "$PWD/op-login.mjs" ~/.local/bin/op-login
claude mcp add playwright -s user -- "$PWD/playwright-mcp.sh"
claude mcp add op-login   -s user -- node "$PWD/op-login-mcp.mjs"
# settings.json の permissions.allow に mcp__playwright と mcp__op-login（dotfiles で共有済み）
```

サービスアカウントは、1Password アプリでサインインできる端末（MacBook Pro）で作り、トークンを画面に出さずに対象の端末のキーチェーンへ入れる（Mac mini へは ssh の標準入力で渡した）。MacBook Air には 2026-12-11 に「Claude Code <会社> (MacBook Air)」を6つ（me・preferred-inc・aiosoken・macbee・q2a・newcreator-org）作って同じ方法で入れた。
