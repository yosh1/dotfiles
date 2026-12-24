# セッション記録の自動 push（session-log）

2026-12-25 改野「基本的に claude と会話したら、そのセッションの大元の会社 or 個人のレポに概要とかアウトライン、決まったこととかを push する用に設定しておいて」。
本体は `bin/session-log.py`、起動は `settings.json` の SessionStart / SessionEnd hook。

## 流れ

1. SessionEnd（と SessionStart）の hook が `session-log.py --hook` を呼ぶ。hook はすぐ戻り、裏で `--run` を起動する。
2. `--run` は、終わったセッション（SessionEnd で渡されたもの、または最終更新から 20 分たったもの・直近 2 日）のうち、まだ書いていない／書いたあと 20KB 以上伸びたものを拾う（1 回 15 件まで）。
3. 抜粋（改野の発言・Claude の返答・ツール名・エラー。認証情報らしい文字列は伏せ字）を `claude -p --model sonnet`（ツール・hook・MCP なし）に渡し、概要・流れ・決まったこと・残っていること・成果物を JSON で返させる。
4. 書き先は起動フォルダの会社（`me/tools/session-learn/session_digest.py` の `company_of`）。作業場の直下などで決まらないときは中身で決め、複数社にまたがれば会社ごとに分けて、それぞれ自社の事実だけを書く。`dotfiles/` は改野個人（me）。決められない・中身のないセッションは書かない。
5. `<company>/logs/claude-sessions/YYYY-MM/YYYY-MM-DD-<session先頭8>-<slug>.md` に書き、origin/main の一時 worktree（`~/Documents/github/_wt/session-log-<company>`）でそのファイルだけをコミットして main に push する。手元の checkout が main で変更なしなら fast-forward する。
6. 状態は `~/.claude/session-log/state.json`、ログは `~/Library/Logs/kaino/session-log.log`。push に失敗した会社は通知し、次回やり直す。

## 決めたこと

| 決めたこと | 理由 | 捨てた案 |
|---|---|---|
| hook で起動し、終わったものを拾い直す | SessionEnd は端末を閉じた・落ちたときに来ないことがある。次のセッションの開始時に拾える | launchd の定期実行（`~/Documents` のスクリプトを launchd から読めない＝TCC）／CLAUDE.md に「最後に書け」と書く（文章では守られない） |
| 要約は別プロセスの `claude -p`（sonnet・ツールなし） | 会話中のセッションを止めない。ツールなしなので要約係が何かを実行することはない | 会話中の Claude に書かせる（応答が遅くなり、忘れる） |
| main に直接 push（PR なし） | 記録だけで取り消せる・社外に出ない＝段階 3。session-learn と同じ扱い | PR（毎回レビューが要り、記録が溜まらない） |
| 一時 worktree で書く | 作業中のブランチ・未コミットの変更を巻き込まない | `git add -A`（他の変更を巻き込む） |
| 初回は直近 1 日だけ | 過去分を一気に要約すると時間と利用量を食う | 全件さかのぼる |
| 無人ジョブ（mcp_health で始まるもの）・session-learn・この仕組み自身は記録しない | それぞれ自分の記録を残している。再帰を防ぐ（`CLAUDE_SESSION_LOG_WORKER=1`） | |

## 注意・リスク

- AI の要約で人は確かめていない。ファイルの先頭にそう書いてある。外に出す数字・名前・決定は元の作業で確かめる。
- 会社の振り分けは要約係の判断。混ざっていたら該当ファイルを消し、`state.json` の該当セッションを消せば作り直す。
- 1 セッションあたり sonnet を 1 回呼ぶ。
- 止める: その端末で `export CLAUDE_SESSION_LOG_OFF=1`、または settings.json の hook を外す。手で回す: `python3 bin/session-log.py --run [--dry-run] [--session <jsonl>]`。
