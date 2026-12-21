# 無人ジョブの Claude 認証（長期トークン）

2026-12-21 に切り替えた。対話のログインは期限が来ると切れ、launchd の無人ジョブが全部止まる（12/20 に「12/21 までに切れる」と警告が出た）。改野が `claude setup-token` への切り替えを決めた。

## しくみ

- `claude setup-token` で発行する 1 年有効の OAuth トークンを、macOS のキーチェーン（サービス名 `claude-oauth-token-agent-jobs`）に入れる。値はファイル・plist・会話に出さない。
- 無人ジョブは `bin/claude-agent` 経由で claude を起動する。キーチェーンから読んで `CLAUDE_CODE_OAUTH_TOKEN` に入れ、`exec claude`。この環境変数はキーチェーンのログインより優先される（公式ドキュメント env-vars）。
- launchd からは `~/Documents` の中のスクリプトを読めない（TCC）。各 install.sh が `~/.local/libexec/kaino/claude-agent` に実体を写して、plist はそこを指す。
  - `me/tools/agent-jobs/install.sh`（jp.kaino.*）
  - `preferred-inc/tools/launchd/install.sh`（jp.pref.* のうち claude を使うもの）
- V4W の無人開発（`v4w-llc/scripts/autonomous/run-skill.sh`。jp.v4w.*）は、キーチェーンの `claude-code-oauth-token`（account `v4w`）を読む。同じトークンをそこにも入れた。入れ直すときは両方を更新する。

1Password ではなくキーチェーンにしたのは、op のサービスアカウントのトークンと同じ置き方で、launchd から本人の承認なしに読め、1Password への書き込み（本人の承認が要る）も要らないため。

## 期限と入れ直し

- 発行 2026-12-21。期限は 1 年後（2027-12-21 ごろ）。更新のタスクは改野個人の Todoist にある。
- 入れ直し: `claude setup-token` を pty で動かし、出たトークンを画面に出さずに `security -i` へ `add-generic-password -U -a $USER -s claude-oauth-token-agent-jobs -w <token>` として流す（引数に載せない）。ブラウザで claude.ai にログイン済みなら承認は自動で進む。
- 確かめ方: `CLAUDE_CODE_OAUTH_TOKEN="$(security find-generic-password -a $USER -s claude-oauth-token-agent-jobs -w)" claude -p "OKとだけ返して"`。偽の値では `401 OAuth access token is invalid` になるので、トークンが使われていることも分かる。
- トークンが無い・切れたときは claude-agent が通知して止まる。ログは `~/Library/Logs/kaino/`・`~/Library/Logs/pref/`。

## 対象外

- 対話のセッションと Remote Control（`com.yoshihisakaino.claude-rc`）は今までどおり対話のログインを使う。期限が来たら `claude auth login` でログインし直す。
- Claude Desktop の予定タスク（`~/.claude/scheduled-tasks/`）はアプリのログインで動く。
