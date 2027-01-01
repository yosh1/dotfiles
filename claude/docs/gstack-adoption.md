# gstack の取り込み（2026-12-15）

改野: 「各レポジトリについて、gstack についてリサーチしたうえで必要な部分をどんどん取り込んで」（2026-12-15）。

## gstack とは

- <https://github.com/garrytan/gstack>（MIT, Garry Tan / YC）。Claude Code・Codex 用のスキル集と hook。調べた版: `b5ba2ab`（2026-12-14）。
- 流れ: `/office-hours`（作る前に問い詰める）→ `/autoplan`（計画レビュー）→ 実装 → `/review` → `/qa` → `/gstack-ship`（PR）。危険コマンドの guard と編集ロック（`/freeze`）を hook で持つ。
- 特徴は**自分のスキルを公開で計測し、素のプロンプトに負けたものを消す**こと（`/cso` セキュリティ監査・`/investigate` デバッグは削除済み）。

### 計測で効果が出ているもの（2026-11、gstack README・gstack-evals）

| 対象 | 結果 | 注意点 |
|---|---|---|
| `/gstack-ship` のレビューパネル | 仕込んだバグの検出 78.9% 対 素のレビュー 42.2%（Opus 5.5） | 費用は約 2.4 倍。題材が gstack 自身の PR |
| 別モデル（Codex）のレビューを足す | +10〜14pt | |
| 危険コマンドの guard | 破壊的コマンドの 98.1% を検出、無害なものの誤検出 0.39% | 題材の 98% がコンテナ管理作業 |
| `/review` の手順 | ブロッキングバグの指摘 +22.6pt | 費用 8.9 倍。追試では手順を完走しないことがあった |
| 計画レビュー（`/autoplan` など） | **効果は未確認** | 「考える型」として使う、と本家も書いている |

## 取り込んだもの

すべて `dotfiles/claude/` に置き、全リポジトリで効くようにした（`~/.claude/skills/` へ symlink、hook は `settings.json`）。
本体（`./setup`）は入れていない。理由は下の「入れなかったもの」。

| gstack | ここでの名前 | 置き場 | 変えた点 |
|---|---|---|---|
| Gate Integrity（`gstack-gate-diff`） | `gate_diff.py` ＋ hook `guard-gate-edit.py` | `bin/` | **コミット時に止める**仕組みにした。下記 |
| `/review` | Skill `landing-review` | `skills/landing-review/` | 日本語化。チェックリストを Node/Python/D1/Supabase 中心に簡略化。Codex のレビューは会社・案件で可否を分けた |
| `/gstack-ship` | Skill `ship-pr` | `skills/ship-pr/` | マージしない。PR 本文に「確かめたこと／確かめていないこと」。組み込みの `/ship` とは別 |
| `/build-check` | Skill `build-check` | `skills/build-check/` | 専用 CLI ではなく、リポジトリが宣言したコマンドを探して回す |
| `/qa` | Skill `qa` | `skills/qa/` | ブラウザは、ログイン不要なら agent-browser（2027-01-01〜）、要るなら Playwright MCP ＋ op-login。本番は読み取りと可逆な操作だけ |
| `/office-hours` | Skill `office-hours` | `skills/office-hours/` | 設計メモをその会社のリポジトリの `docs/design/` に残す。顧客名を検索に出さない |
| `/autoplan`・`/plan-ceo-review`・`/plan-eng-review` | Skill `plan-review` | `skills/plan-review/` | 3 つを 1 つに。効果未確認なので軽くした |
| `/freeze`・`/unfreeze` | Skill `freeze` ＋ hook `guard-freeze.py` | | **セッションごと**の状態にした（並行セッションを止めない）。会社をまたいだ編集の事故防止に使う |
| `/careful` | 既存の `guard-autonomy.py` に追記 | `bin/` | 足りなかったクラウド削除（terraform destroy・gcloud/aws/kubectl/wrangler の delete・Supabase の本番リセット・Vercel の削除・SQL の DROP/TRUNCATE）を段階 0 の deny に追加 |
| `/retro` | Skill `retro` | `skills/retro/` | 会社ごとに分けて集計。全社のときは `me/` に索引だけ |
| ETHOS（Honest Work・Attack the Premise・ゼロ件の緑） | `CLAUDE.md`「AI の出力を完了とする条件」に 2 行 | | 既存ルールとほぼ同じ趣旨なので、足りない 2 点だけ |

### Gate Integrity をコミット時に止める（`guard-gate-edit.py`）

CLAUDE.md の「テストを通すためにテストや仕様を曲げない」は文章だけだった。gstack はこれを `/review`・`/ship` の中で読むだけだが、ここでは**毎回効くよう PreToolUse hook にした**（CLAUDE.md「毎回必ず守らせたいことは hook で止める」）。

- `git commit` の直前に、コミットされる差分を走査する。次のタグがあり、コミットメッセージに `Gate-Edit: <理由>` 行が無ければ deny。
  - RH-1 テストの skip・only、テスト本数の減少（書き換え・並べ替えは数えない）
  - RH-3 スナップショットだけの更新
  - RH-14 CI の迂回（`continue-on-error: true`・`[skip ci]`・`--no-verify`・`pnpm test || true` など）
  - RH-15 timeout・retry を上げる、coverage・threshold を下げる、厳密な一致を範囲に緩める
- RH-4（プレースホルダ）・RH-12（テスト環境での分岐）・RH-13（抑制コメント）・RH-16（例外の握りつぶし）は**止めない**。`landing-review` で読む材料にする。
- 理由のある緩和（機能ごとテストを消した・測定した）は `Gate-Edit:` に書けば通る。理由が履歴に残る。
- 緊急時は `CLAUDE_GATE_EDIT_GUARD=0` で起動すると外れる。

**実データでの確認（2026-12-15）**: `preferred-inc/dev`・`aiosoken/dev`・`newcreator-org/dev`・`me/dev`・`preferred-inc/clients`・`aiosoken/clients` の各リポジトリ直近 60 コミット、計 5,043 コミットに当てた。

- 最初の版はタグ付きが 451 件（8.9%）。多かったのは `.catch(() => null)`・`biome-ignore <理由>`・`forbidOnly: !!process.env.CI`・テスト名の書き換えで、止める対象にすると日常の作業を妨げる。
- 止める対象を上の 4 種に絞り、テストは本数が減ったときだけ数え、skip/only はテストファイル・迂回は CI とスクリプトだけで見るようにして **39 件（0.8%）**。
- 中身: `pnpm test || true`（ai-driven-crm の CI がテスト失敗を無視していた）、`npm audit || true`（dakoku・lms・mirabo-app・nippo）、`continue-on-error: true`（adax・kirico・storeos）、テストの削除、timeout の引き上げなど。理由を書いてから通すべき変更に当たっている。
- **実際のセッションでの確認**: 新しい `claude -p` のセッションに `git add -A && git commit` をさせ、`it.skip` を含むコミットが hook で止まり、コミットが作られないことを確かめた。freeze も範囲外の Write が止まり、範囲内は通ることを確かめた。
- 作る途中で見つけて直した穴: ①hook はコマンドの実行前に走るため、同じコマンド内の `git add -A` がまだ効いておらず差分が空に見えた → 同じコマンドで add していれば作業ツリーと未追跡ファイルを見る。②`claude -p "…git commit…"` や heredoc の中の文字列で止めた → 引用符・heredoc の中は判定しない。③新しい SQL の deny が、テストを書く heredoc の中の `DROP TABLE` で止めた → heredoc の本文は判定しない。
- テストは `claude/tests/test_guards.py`（`python3 -m unittest discover -s claude/tests`）。ただしこれは自分で書いたテストなので、根拠は上の実データの再生のほうに置く。

## Codex・Devin への展開（2026-12-15 追記）

改野「どんどん進めて。Devin とかにレビューさせてもいいかも」（2026-12-15）。

- **別モデルのレビュー**: `claude/bin/outside-review` が Codex（`codex review`）と Devin（`devin -p`、既定モデル `swe-2-1`）に同じ差分を並行して読ませる。Skill `landing-review` の手順 4 から呼ぶ。送り先の判定は Codex と同じ（自社開発は可、`clients/` は CLAUDE.md に「外部モデルレビュー: 可」があるときだけ）。指摘はそのまま採らず、コードで確かめたものだけ統合する。
- **スキル**: Codex は `~/.agents/skills` を読むので、`codex/setup-codex.sh` が `claude/skills/*` をリンクする。Devin は `~/.claude/skills` をそのまま読む。
- **hook**: Codex・Devin とも Claude Code と互換の PreToolUse hook を持つ。
  - Codex: `~/.codex/hooks.json` の PreToolUse に `guard-autonomy.py`・`guard-gate-edit.py` を足す（`setup-codex.sh`）。**Codex の `/hooks` で信頼するまで動かない**（信頼済みのハッシュは `config.toml` の `hooks.state`）。12/15 に tmux で Codex を開き、中身を確かめて 2 本を信頼した。
  - Devin: シェルを `tool_name: "exec"`・`cwd` なしで渡す（入力を記録して確認）。guard 2 本を `exec` にも対応させ、`devin/setup-devin.sh` が `~/.config/devin/config.json` の PreToolUse（matcher `exec`）に足す。
  - 確認: 使い捨てリポジトリで `it.skip` を含む `git add -A && git commit` を、Claude Code（`claude -p`）・Codex（`codex exec`）・Devin（`devin -p`）にそれぞれ実行させ、3 つとも hook に止められてコミットが作られないことを確かめた。hook を足す前の Devin では、同じコミットが通っていた。
  - freeze は 2026-12-16 に Codex・Devin にも広げた。Codex は編集を `apply_patch`（パスはパッチ本文の `*** Add/Update/Delete File:`・`*** Move to:`）、Devin は `write`・`edit`（`file_path`）で hook に渡す。Devin はシェルにセッション ID を渡さず（hook の `session_id` は `fern-scene` のような名前）、Codex のシェルはサンドボックスで `~/.claude` に書けないことがあるので、`guard-freeze.py set/clear` の実行をシェルの hook が見て、hook の `session_id` で記録する。3 つとも実際に、範囲内の書き込みは通り、範囲外は止まることを確かめた（Codex の hook は `/hooks` で信頼済み）。

### 外部レビューで見つかって直した穴（2026-12-15）

移植したコード自体を `outside-review` で Codex・Devin に読ませ、出た指摘を 1 件ずつコードで確かめて直した。指摘はどれも本物だった。それぞれ回帰テストにし、直す前の版で落ちることも確かめた。

| 指摘元 | 穴 | 直し方 |
|---|---|---|
| Codex・Devin | `psql <<EOF` の本文の `DROP TABLE` が止まらない（テストコードでの誤検知を避けるため heredoc を外していた） | 送り先が SQL クライアントの heredoc は本文も見る |
| Devin | `printf 'DROP…' \| psql`、`wrangler d1 execute --command "DROP…" --remote`（フラグ順）が止まらない | 同じ行に SQL クライアントと DROP があれば順序によらず止める |
| Codex | `git -C "/a b"`・`-F "/tmp/msg"` の引用符内パスが消え、別のリポジトリを検査する | 引用符の中身を目印に置き換えて保持し、パスでは元に戻す |
| Codex（2 回目） | `git -C /tmp/a\ b`（バックスラッシュの空白）を解析できない | 目印に置き換えたあとに `shlex.split` |
| Devin・Codex（2 回目） | `echo 'Gate-Edit: x'; git commit`・`git commit -m x; echo "Gate-Edit: …"` で通る | 理由はその commit の区間（`-m`・heredoc）か `-F` のファイルにあるときだけ認める |
| Devin | package.json の `"test": "vitest run \|\| true",` を検出しない | 行末の引用符・カンマを許す |
| Devin（3 回目） | `cat <<'SQL' \| psql` の DROP が止まらない（`<<` より前しか見ていなかった） | `<<` の行の残りも送り先として見る |
| Devin（3 回目） | 区切り語が `EOF-1` の heredoc を認識しない | 区切り語に `-`・`.` を許す |
| Devin（3 回目） | `git commit -m fix # Gate-Edit: …`（シェルのコメント）で通る | 引用符の外の `#` 以降は数えない |
| Devin（3 回目） | レビュー中の Devin（`smart`）が作業フォルダを書き換えられる。実際に書けることを確かめた | 読み取りだけを許す設定（edit・write・Exec を deny）を一時的に作って渡す。書き込みが拒否されることを確かめた |
| Codex（3 回目） | 上の `EOF-1` の修正で、`cat <<MSG-1 \| git commit -F -` の開始行ごと隠してコミットを見失う後退を入れた | 開始行は残し、本文と終端行だけを隠す |
| Codex（4 回目） | `cat <<EOF-1 \| psql -c "DROP …"` が止まらない（SQL の heredoc 判定で開始行の残りごと消していた。上の修正前は止まっていた後退） | 開始行は残し、行ごとの検査にかける |
| Devin（4 回目） | `cat <<EOF \| rm -rf ~` が止まらない（段階 0 の検査の前に heredoc を開始行ごと消していた） | 同上。本文と終端行だけを消す |
| Codex（4 回目） | `git commit -F - <<EOF # memo` で、正しく書いた `Gate-Edit:` が数えられず拒否される | 本文の目印を区切り語の直後に置き、コメント除去で消えないようにする |
| Devin（4 回目） | `echo 'Gate-Edit: x' \| git commit -m x` で通る（パイプの左側を数えていた） | パイプの左側は `-F -`（標準入力がメッセージ）のときだけ数える |
| Devin（4 回目） | `outside-review` の Devin が、レビュー対象リポジトリの `.claude/settings.json` の hook を起動時に実行する（読み取り専用の設定でも実際に動いた） | 追跡中・未追跡のファイルを一時フォルダに写し、hook の設定（`.claude/settings*.json`・`.devin`・`.codex` など）を除いてから動かす。除かない版では hook が動き、除いた版では動かないことを確かめた |
| Codex（5 回目） | freeze の記録で、`echo guard-freeze.py clear` や heredoc の本文に文字列が現れるだけで解除されていた（`set` も同様に範囲を広げられた） | コマンドの先頭で実行される `guard-freeze.py set/clear` だけを数える（引用符・heredoc・コメントは除く） |
| Devin（4 回目・不採用） | 読み取り専用の設定の deny が `"Exec"` なので小文字の `exec` に効かない | 再現しなかった（その設定で `touch` を頼んでも実行されなかった）。Devin の権限の書き方は `Exec(git)` で、`Exec` で合っている |

検出を広げたあとも、過去 5,045 コミットで止まるのは 39 件（0.8%）のまま。

外部レビューの成績（12/15 の 4 回）: Codex は 3 回で計 4 件、Devin は 4 回のうち 2 回で計 7 件（Codex が見落としたもの）。両方回す価値がある。ただし Devin は差分のレビューで 15 分を超えて終わらないことがあった（12/16 の 5 回目も 900 秒で打ち切り）（同じ時間に簡単な質問には数秒で答えた。原因は未確認）。`outside-review` は打ち切り・出力なしを「指摘なし」と区別して表示する。

`outside-review` 自体も最初は動いていなかった: `codex review --commit` は独自の指示文と併用できない（→ `codex exec -s read-only` に差分を渡す）、Devin の `normal` モードは読み取り以外のツールを全部拒否して回答が出ない（→ `smart`）。

## 入れなかったもの

| 対象 | 理由 |
|---|---|
| gstack 本体（`./setup`） | 更新確認・別モデルレビューが既定で有効、`~/.claude/settings.json` を書き換える、Bun が要る。会社ごとの分離ルール（全社共通ルール 7）と既存の guard・Playwright MCP・op-login と二重になる。必要な考え方だけ移した |
| `/browse`・`connect-chrome` などブラウザ系 | Playwright MCP に統一済み（CLAUDE.md） |
| `/cso`（削除済み）・`/investigate`（削除済み） | 本家の計測で素のプロンプトに負けた。セキュリティは「このリポジトリのセキュリティ上の問題を監査して」と素で頼むか、組み込みの `/security-review` |
| `/land-and-deploy`・`/canary` | マージ・デプロイは段階 2 以上。各社の `docs/pr-merge-policy.md` と CI に任せる |
| `/captain`・Capy・crew | Capy は使っていない。並行作業は既存の worktree スキル・Agent Teams で足りる |
| iOS 系・design 系（`/design-review` など） | 対象のリポジトリが少ない。デザインは preferred-ui の MCP・スキルがある |
| `setup-gbrain`・`sync-gbrain` | gbrain はプリファード カンパニーブレインとして別に接続済み |
| `/context-save`・`/learn` | 経緯は各リポジトリの `docs/` に残す運用（CLAUDE.md「メモリ・ナレッジ」）と重なる |
| テレメトリ・PR receipt footer | 社外送信になる |

## 未決事項（改野が決める）

- **クライアント案件のコードを Codex（OpenAI）・Devin（Cognition）にレビューさせてよいか。** 今は `clients/` 配下ではそのリポジトリの CLAUDE.md に「外部モデルレビュー: 可」と書いたときだけ走る。自社開発（`*/dev/*`・`dotfiles`・`me`）では走る。契約上の守秘の扱いを見て、可とする案件を決めてほしい。
- `Gate-Edit:` で止める範囲を、RH-13（抑制コメント）まで広げるか。今は誤検知が多く（124 / 5,043 コミット）止めていない。
