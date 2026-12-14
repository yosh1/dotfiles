---
name: ship-pr
description: 作業ブランチを PR にする一連の手順。base を取り込み、build-check でテストを回し、landing-review（別モデルのレビュー込み）で直し、ゲートの走査をして、「何を確かめ・何を確かめていないか」を本文に書いた PR を出す。マージはしない。「PR にして」「PR 出して」「出荷して」「ship して」と言われたとき、実装が終わって PR を作るときに使う。gstack の /gstack-ship を移植したもの（組み込みの /ship とは別物で、こちらは PR を見張らない）。
---

# ship-pr — 証拠つきの PR を出す

出典: gstack `/gstack-ship`（MIT）。計測で、レビューパネル（複数観点＋別モデル）は素のレビュー 1 回より
仕込んだバグを多く見つけた（78.9% 対 42.2%、費用は約 2.4 倍）。

**やらないこと**: マージ・force push・`--no-verify`・リリース。マージは各社の `docs/pr-merge-policy.md` と CI に任せる。

## 1. 前提の確認
- `git branch --show-current` が base（main/master/既定ブランチ）なら止める。ブランチを切ってから進める（`git switch -c <種類>/<内容>`）。
- 会社のディレクトリが合っているか（`gh repo view --json nameWithOwner`）。会社をまたぐ変更が混ざっていないか `git diff --stat` で見る。
- 未コミットの変更が自分の作業か確かめる。他人・他セッションのものは含めない。

## 2. base を取り込む
`git fetch origin && git merge origin/<base>`（rebase で履歴を書き換えない）。衝突は自分で解く。解けない・意図が分からない衝突は止めて聞く。

## 3. テスト（Skill `build-check`）
- 宣言されたチェックを全部回す。実行件数 0 は失敗扱い。
- 赤のまま PR を出すなら、draft にして本文に赤いものと理由を書く。

## 4. レビュー（Skill `landing-review`）
- CRITICAL は直す（直せないものは人に聞く）。直したら 3 に戻ってテストを回す。
- 周回は 2 回まで。上限に達しても未解決の CRITICAL は「承認」ではない。本文に書いて draft にする。

## 5. ゲートの走査（最終）
```bash
python3 ~/Documents/github/dotfiles/claude/bin/gate_diff.py --base <base>
```
タグごとに「元に戻した／理由つきで残した（理由）／人の判断待ち」を決め、本文の `Gate edits` に書く。判断待ちが 1 つでもあれば draft。

## 6. ドキュメント
差分が挙動・設定・コマンドを変えたら、README・docs・CHANGELOG・CLAUDE.md の該当箇所を同じ PR で直す。決めた理由（何を捨て何を優先したか）を docs かコミットメッセージに残す。

## 7. Push と PR
```bash
git push -u origin HEAD
gh pr create --title "<変更の要約>" --body-file <本文ファイル>   # 赤・判断待ちがあれば --draft
```

本文の型（数字は実際に回した結果だけ。回していないものは「未確認」と書く）:

```markdown
## 何を変えたか
- …

## なぜ
- …（Issue・依頼へのリンク）

## 確かめたこと
- テスト: `pnpm test` 148 件 PASS（追加 9 件）／typecheck PASS／lint PASS
- 手で動かした: <URL・コマンド・画面> で <結果>
- レビュー: CRITICAL 1 件修正（src/pay.ts の二重課金）、Codex レビュー実行・追加指摘 0
- Gate edits: なし

## 確かめていないこと
- 本番データでの動作、e2e（ローカルに環境なし）など

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

自分が同じ PR で足したテストだけを根拠に「検証済み」と書かない（全社共通ルール 9）。既存テスト・実際に動かした結果を挙げる。

## 8. 報告
PR の URL、draft かどうか、確かめていないこと、人に決めてほしいことを短く返す。
