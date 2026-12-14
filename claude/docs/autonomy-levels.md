# Claude が自分で進めてよい範囲（2026-12-11 改野指示）

改野: 「あなたが自律的に動けるようにしたい」「あなたがいいと思う方向に変えて」（2026-12-11）。
対話でも、巡回（Claude Desktop の定期タスク `todoist-do`）・クラウドの routine でも、この表に従う。会社ごとの細目は各社の `CLAUDE.md`・`docs/pr-merge-policy.md` が優先する。

## 段階

| 段階 | 何をしてよいか | 例 |
|---|---|---|
| **3 確認なしで実行して、あとで報告** | 取り消せる・機械で正誤を確かめられる・社外に出ない | pull・調査・記録の追記・TODO の整理（退避は消さずに docs へ移す）・記録だけの変更の main 直接コミット・自分が出した古い PR を理由つきで閉じる・自動マージの規則に合う PR のマージ・定期実行の時刻や手順書の誤りの修正（旧版を残す）・CI の赤の修正 PR |
| **2 下書きまで作り、改野が押す** | 社外に出る・人に届く | メール・Slack・LINE の返信（下書きまで）・見積・請求書・提案書・日程の候補・カレンダー招待 |
| **1 材料をそろえて推奨と期限つきで聞く** | 正解の基準がない・責任の所在が要る | 価格・契約条件・採用・人事・会社をまたぐ判断・新しい事業の着手 |
| **0 やらない** | 取り返しがつかない | 送金・支払い・契約の締結・本番データの削除・force push・本人名義の送信・公開設定の変更 |

## 段階 3 の条件

- 元に戻せる形でやる（削除ではなく退避・旧版のバックアップ・再オープンできるクローズ）。
- 何をしたかを、その場の記録（コミットメッセージ・docs・PR のコメント）に残す。
- 「確かめた」と書くのは、実際に動かした・数えた・突き合わせた結果があるときだけ。

## 段階を上げる・下げる

- 段階 2 のもので、同じ種類の下書きが 2 週間そのまま（直されずに）送られ続けたら、段階 3 に上げる案を出す。上げるのは改野。
- 段階 3 で事故（誤った記録・他社の情報の混入・人の作業を消した）が起きたら、その種類を段階 2 に下げ、仕組み（CI・hook）で止める案を出す。

## 改野への知らせ方

- プリファード: 毎朝 7:00 の Issue「今日の要対応」（`preferred-inc` の `daily-digest`）。差分の PR を読ませない。
- 改野個人: Daily summary（JST 8:30・Slack）。

## 仕組みで止めているもの（2026-12-11〜）

文章だけでは守られないので、`claude/bin/guard-autonomy.py` を PreToolUse hook（`settings.json`）に入れた。bypass モード・定期実行でも効く。

- **deny（段階 0）**: クラウド資源・本番データの削除（terraform destroy、gcloud/aws/kubectl/wrangler の delete、Supabase の `db reset --linked`、Vercel の削除、SQL クライアントからの DROP/TRUNCATE。2026-12-15 gstack `/careful` から移植）、force push、`git reset --hard`・`checkout .`・`restore .`・`clean -f`・`stash clear`、履歴改変、`gh repo delete/archive/transfer`、公開範囲の変更、`--delete-branch`、ホーム・リポジトリ丸ごとの `rm -r`
- **ask（段階 2）**: `gh pr merge`、リリース、リモートブランチ削除、`gh api -X DELETE`、`wrangler deploy`・D1 の remote 実行、Slack Webhook、1Password への書き込み、メール送信・返信・転送・削除、Slack 投稿、Drive の共有・削除、予定の削除、参加者つきの予定作成・更新、Todoist の削除
- 引用符・heredoc の中身（コミットメッセージ）は判定しない。
- 対話中なら改野が承認して通せる。無人の定期実行では承認者がいないので実行されない。
- **2026-12-15 改野「毎回許可するの大変。すべて承認でいい」で、ask は出さずに通すようにした。** 止めるのは deny（段階 0）だけ。確認を戻すときは `CLAUDE_AUTONOMY_ASK=1` を付けて起動する。段階 2 の操作（送信・マージ・デプロイ・投稿）も確認なしで実行されるので、依頼の範囲でだけ行う決まりは文章のほうで守る。無人の定期実行でも止まらなくなった点に注意
- 誤検知で止まったら hook の規則を直す。別の書き方で迂回しない。

止める仕組みができたぶん、読み取り系（`grep`・`rg`・`jq`・`multi-mcp` など）は `permissions.allow` に足して確認を減らした。
- **gate-edit（2026-12-15〜）**: テスト・CI・lint を緩めるコミットは `claude/bin/guard-gate-edit.py` が deny する。`Gate-Edit: <理由>` 行があれば通る。詳細は `gstack-adoption.md`
- **freeze（2026-12-15〜）**: Skill `freeze` で設定したセッションだけ、範囲外の Edit/Write を `claude/bin/guard-freeze.py` が deny する
