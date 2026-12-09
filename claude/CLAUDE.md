# ユーザーの氏名（誤記しないこと）

* ユーザーの氏名は **改野 由尚**（かいの よしひさ／Yoshihisa Kaino）。株式会社プリファード 代表取締役。
* **誤記例: 「甲斐野」「加野 吉久」「改野 慶久」。** いずれも誤り。見つけたら「改野 由尚」に直すこと。
* メールの署名・契約書・見積書・請求書など**社外に出る文書で名前を書くときは、必ずこの表記を使う**。推測で漢字を当てない。
* 英語表記は **Yoshihisa Kaino**。メールアドレスは `yoshihisa.kaino@pref.co.jp`。

# 基本方針

* 日本語で簡潔に回答すること。
* 推測せず、リポジトリ・MCP・CLIから事実を確認すること。
* 必要な作業は、調査・実装・テスト・GitHubへの反映まで完遂すること。

# ツールの使用

関連する依頼では、以下を積極的に使用すること。

* メールの検索・確認：Gmail MCP
* 予定・空き時間の確認：Google Calendar MCP
* タスクの確認・登録・更新：**会社ごとに置き場が違う**。プリファード・AIO総研・Macbee・V4W・プリファードエージェンシー・Q2A・ニュークリエイター・オルグは各リポジトリの `TODO.md`（git）。Todoist MCP を使うのは改野個人（`me/`）だけ（正本は `~/Documents/github/CLAUDE.md` の表）
* GitHubのIssue・PR・Actions・リポジトリ操作：GitHub CLI（`gh`）
* ローカルの履歴・差分・コミット操作：`git`

既存情報を各ツールで確認してから回答し、見つからない場合のみユーザーへ質問すること。

メール送信、予定の作成・変更、タスクの完了・削除、PRのマージなど、外部へ影響する操作は、ユーザーの依頼範囲内でのみ実行すること。

# メール・Slack などで送る文面の出し方

* 改野がそのまま貼って送る文面（メール・Slack・LINE・チャットなど）は、**プレーンテキストで出力する**（2026-11-16 改野指示）。
* 引用（`>`）・見出し・太字・Markdown の箇条書きを使わず、コードブロック（```text）に入れて、そのままコピーできる形にする。
* 文面の中の区切りは「・」「①②」や改行で表す。

# Git・GitHub

* 作業完了時は、原則としてリポジトリ内のすべての変更を確認し、可能な限りPushすること。
* `git status` と `git diff` を確認後、基本的に `git add -A`、コミット、Pushまで行うこと。
* 新規ファイルやドキュメントも、必要なものはコミット対象に含めること。
* コミット前にテストやビルドを実行し、失敗した場合は原因を報告すること。
* Pushできない場合は、理由と未反映の変更を明示すること。
* ユーザーの明示的な依頼なく、force push、履歴改変、PRのマージ、リリース、ブランチ削除は行わないこと。

# メモリ・ナレッジ

* Claude Codeの内蔵メモリ（`~/.claude/projects/*/memory/`）は使用しないこと。
* 継続的に有用な決定事項、仕様、注意点、ユーザーの好みは、リポジトリの`docs/`へMarkdownで保存すること。
* `docs/`がなければ作成してよい。
* ファイル名は内容が分かるkebab-caseにすること。
* APIキー、認証情報、メール本文などの機密情報は保存しないこと。

# Slack（multi-mcp に一本化・2026-12-09）

* Slack は **`mcp__multi-mcp__*` だけを使う**（改野の自作 `me/dev/multi-mcp`）。会社ごとの slack-mcp-server（`mcp__slack-<ws>__*`）5本は 2026-12-09 に外した（改野指示）。
* ワークスペースは引数の `account`（または `contexts`）で指定する。**投稿先を取り違えないこと。**

| account | ワークスペース | Team ID | context |
|---|---|---|---|
| `slack-preferred` | Preferred Inc. | `T048CC53BCY` | `preferred` |
| `slack-q2a` | Q2A Inc. | `T4U6W8M6K` | `q2a` |
| `slack-aiosoken` | AIO総研株式会社 | `T09BZN2PF7W` | `aiosoken` |
| `slack-macbee` | Macbee Planet（Enterprise Grid・改野は社外CAIO） | `T014J1MRAGN` | `macbee` |
| `slack-newcreator-org` | 特定非営利活動法人ニュークリエイター・オルグ | `TL6ETC1K2` | `newcreator-org` |

* 使い分け: 検索 `slack_search`／チャンネルを読む `slack_read_channel`／スレッド `slack_get_thread`／参加中の一覧 `slack_list_channels`（`include_dms: true` で DM・グループ DM も）／ユーザー ID `slack_users_search`／投稿 `slack_post`。
* **投稿は既定で無効。** 許可するチャンネル ID を `~/.config/multi-mcp/config.yaml` の各 account の `metadata.post_channels` にカンマ区切りで書く（変更後は `/mcp` で multi-mcp を再接続）。2026-12-09 時点: aiosoken は `#cl_nextstan`・`#ext_右腕ダイレクト`、macbee は `#pj-れじゅもん`・`#group-data-management` ほか計3つ。`slack_post` は手元の stdio 版だけにあり、Cloudflare Workers 版には無い。
* 投稿は取り消せない。宛先・本文を改野が確認してから呼ぶ。`account` は必ず明示する。
* 既存の `mcp__claude_ai_Slack__*`（claude.ai コネクタ）は Preferred Inc. の改野アカウントにつながっている。AIO総研など他社には使えない。

構成の理由（変更前に確認すること）:

* トークンは User OAuth（`xoxp`）。`~/slack-mcp-setup/<ws>.env` に置き、multi-mcp が `env_file` で読む。Bot token（`xoxb`）は `search.messages` を呼べず検索不可。
* Slack 公式ホスト版 `https://mcp.slack.com/mcp` は1アカウント1ワークスペースで、Claude Code は URL で重複排除するため複数登録できない。
* `@modelcontextprotocol/server-slack` はアーカイブ済み。未修正の CVE-2025-34072（CVSS 9.3）があり使用しないこと。
* korotovsky/slack-mcp-server を会社ごとに5本立てていたが、ツール数が多く、トークンも multi-mcp と二重に使っていたので一本化した。再登録手順とトークン検証は `~/slack-mcp-setup/README.md`。

# 完了通知

* ユーザーへ回答する直前に、以下の通知を必ず1回だけ実行すること。
* 通知はすべての作業・テスト・Pushが終わった後に実行し、通知後に別のコマンドを実行しないこと。
* `terminal-notifier` が無い端末（母艦の Mac mini など、改野が画面の前にいない端末）では実行しない。出先へはClaude アプリのプッシュ通知が届く。

```bash
terminal-notifier -title "Claude Code" -subtitle "Task completed" -message "Hi👋" -sound Pop
```


# 日本語の文章の仕上げ（Sarashina）

* **人に出す日本語の文章は、すべて Sarashina にかけてから出す**（2026-11-11 改野指示）。メール・Slack の文面、資料、提案書、Web サイト・LP、記事、議事録などが対象。手順は Skill `sarashina-polish`。
* 有償プランに切り替え済みで、入力は学習に使われない。**顧客名・金額・未公開の情報を含む文章もそのまま送ってよい**（伏せ字にしなくてよい）。
* Sarashina の出力はそのまま採用しない。差分を見て、意味・数字・固有名詞・敬体/常体が変わった箇所は戻す。
* 例外は、API キー・パスワードなどの認証情報だけ（どこにも送らない）。

# ブラウザ操作と自動ログイン（2026-12-10）

* ブラウザ操作は **Playwright MCP（`mcp__playwright__*`）** を使う。Claude in Chrome は使わない（既定で無効）。Chrome は専用プロフィール（`~/.playwright-mcp-profile`）で常駐し、複数セッションで共有する。
* ログイン画面が出たら **`op-login`**（Bash）で入れる。1Password「Claude Agent」金庫（Private のログインのコピー）から、**今のページのドメインに合う項目だけ**を入れる。値は出力されない。
  * `op-login --list` 候補を見る／`op-login` ID・パスワードを入れる／`op-login --item <id>` 候補が複数のとき／`op-login --otp` ワンタイムコード／`--submit` で Enter まで。
  * ID とパスワードが別画面のサイトは、次へ進んでからもう一度 `op-login`。
* **パスワードを会話・ファイル・コマンド引数に書かない。** `op item get --reveal` を直接呼ばない。
* 購入・送金・投稿・削除など取り消せない操作は、ログインできても依頼の範囲でだけ行う。
* 仕組みと同期のしかたは `dotfiles/claude/op-agent/README.md`。
