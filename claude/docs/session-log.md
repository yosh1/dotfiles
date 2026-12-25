# セッションからメモリを作って push する（session-log）

- 2026-12-25 改野「基本的に claude と会話したら、そのセッションの大元の会社 or 個人のレポに概要とかアウトライン、決まったこととかを push する用に設定しておいて」
- 同日「memory/ の粒度にしたい」→ セッションごとの記録（`logs/claude-sessions/`）をやめ、1 ファイル 1 事実のメモリ（`memory/`）にした。旧記録はメモリにまとめ直してから消した（git の履歴には残る）。

本体は `bin/session-log.py`、起動は `settings.json` の SessionStart / SessionEnd hook。

## 形式

- 置き場所: `<company>/memory/<name>.md`、索引 `<company>/memory/MEMORY.md`（frontmatter から毎回作り直す）。
- Claude Code の内蔵メモリと同じ形: frontmatter（`name`・`description`・`metadata.type`・`metadata.updated`・`metadata.sessions`）＋本文。project は **Why:** / **How to apply:** つき。関連は `[[name]]`。
- 種類は project（案件の状態・決定・期限）・reference（置き場所・URL・ID）・user（改野個人。me だけ）。
- AI の動き方の教訓（feedback）は書かない。Skill `session-learn` が `docs/lessons/` に書くので、二重にしない。

## 流れ

1. hook が `session-log.py --hook` を呼ぶ。すぐ戻り、裏で `--run` を起動する。
2. `--run` は終わったセッション（SessionEnd で渡されたもの、または最終更新から 20 分たったもの・直近 2 日）のうち、未処理か、処理後に 20KB 以上伸びたものを古い順に拾う（1 回 15 件まで）。
3. その会社の既存メモリ（origin/main。全文は 60KB まで、それ以上は索引だけ）と会話の抜粋（伏せ字済み）を `claude -p --model sonnet`（ツール・hook・MCP なし）に渡し、create / update / append / delete を JSON で返させる。
4. 全文を見せていないメモリは書き換え・削除させず、追記だけにする（見ていない内容を消さないため）。
5. 書き先は起動フォルダの会社（`me/tools/session-learn/session_digest.py` の `company_of`）。決まらないときは全社の索引を見せて中身で決めさせ、複数社なら会社ごとに分けて自社の事実だけを書かせる。`dotfiles/` は me。
6. origin/main の一時 worktree（`~/Documents/github/_wt/session-log-<company>`）で `memory/` だけをコミットし、main に push する。手元の checkout が main で変更なしなら fast-forward する。
7. 状態は `~/.claude/session-log/state.json`、ログは `~/Library/Logs/kaino/session-log.log`。push に失敗した会社は通知し、次回やり直す。

## 決めたこと

| 決めたこと | 理由 | 捨てた案 |
|---|---|---|
| 1 ファイル 1 事実のメモリ | 改野の指示。セッションごとの記録は流れが中心で、あとから「今どうなっているか」を引きにくい | セッションごとの記録（12/25 午前に作って同日やめた） |
| 既存メモリを見せて更新・追記させる | 同じ話題が毎回新しいファイルになると、内蔵メモリの重複と同じ問題になる | 毎回新規作成して夜にまとめる |
| hook で起動し、終わったものを拾い直す | SessionEnd は端末を閉じた・落ちたときに来ないことがある | launchd（`~/Documents` を読めない＝TCC）／CLAUDE.md に書く（守られない） |
| 要約は別プロセスの `claude -p`（sonnet・ツールなし） | 会話を止めない。要約係が何かを実行することはない | 会話中の Claude に書かせる |
| main に直接 push（PR なし） | 記録だけで取り消せる・社外に出ない＝段階 3。session-learn と同じ | PR |
| 無人ジョブ・session-learn・この仕組み自身は対象外 | それぞれ記録を残す。再帰を防ぐ（`CLAUDE_SESSION_LOG_WORKER=1`） | |

## 注意・リスク

- AI の要約で人は確かめていない。外に出す数字・名前・決定は元の作業で確かめる。
- 振り分け・統合の判断は要約係による。間違ったメモリは直接直すか消してよい（次のセッションからはその状態を前提にする）。
- 1 セッションあたり sonnet を 1 回呼ぶ。
- 止める: `touch ~/.claude/session-log/PAUSE`（再開は削除）、または `CLAUDE_SESSION_LOG_OFF=1`。手で回す: `python3 bin/session-log.py --run [--dry-run] [--session <jsonl>]`。
