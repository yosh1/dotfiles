---
name: build-check
description: リポジトリが定めている型チェック・lint・ビルド・テストを見つけて実行し、赤なら直して再実行し、緑になるか「なぜ確かめられないか」を言うまで回す。テストや設定を緩めて緑にはしない。実装の途中・コミット前・「ビルド通る？」「テスト回して」「CI 通るか確認して」に使う。gstack の /build-check を移植したもの。
---

# build-check — 回す・直す・また回す

出典: gstack `/build-check`（MIT）。レビュー・バージョン更新・Push・PR はしない（`landing-review`・`ship-pr`）。

## 1. 何を回すかを見つける（推測で作らない）

次の順に探し、**リポジトリが宣言しているコマンドだけ**を使う。

1. `CLAUDE.md`・`AGENTS.md` の `verify:` 行（例 `verify: pnpm typecheck && pnpm test`）
2. `package.json` の scripts: `typecheck` / `type-check` / `tsc`、`lint`、`build`、`test`（パッケージマネージャは lockfile で決める）
3. `Makefile` の `check` / `test` / `lint`
4. `pyproject.toml`（pytest・ruff・mypy の設定がある）、`go.mod`（`go vet ./... && go test ./...`）、`Cargo.toml`
5. `.github/workflows/` で CI が実際に走らせているコマンド（CI と同じものを回すのが一番確か）

何も無ければ「宣言されたチェックが無いので何も回していない」と報告して止まる。自分で考えたコマンドの結果を「チェック済み」と言わない。
見つけたコマンドを `verify:` 行として CLAUDE.md に足すことを一度だけ提案する。

## 2. 回す → 直す → 回す

- 各コマンドの **終了コードと実行件数** を記録する。`0 passed`・`No tests found`・`no tests ran` は ZERO-RUN = 失敗扱い。終了コード 0 だけを緑の根拠にしない。
- `FAIL`: テスト対象のコードを直す。自分が触ったファイルが触っていないテストを壊したら自分のバグ。「もともと赤」と言えるのは、この作業で最初に回したときにすでに赤だったときだけ（最初の結果を残しておく）。
- 環境要因（ツール・サービス・シークレット・ネットワークが無い、タイムアウト）は直さず報告する。スタブや skip で回避しない。
- 1 つずつ直すときはそのコマンドだけ再実行し、最後の編集のあとに全部を回し直してから止まる。

**禁止**: テスト・チェッカー設定・package.json の scripts を緩める、skip する、消す、期待値を書き換える。
（コミット時に `guard-gate-edit.py` が止める。理由があるなら `Gate-Edit:` 行に書く）

## 3. 止めどき

- 5 周回した／同じ失敗が修正後に 2 回戻った／環境要因 → 止めて、まだ赤いものと理由を報告。
- 同じ前提に立つ修正が 2 回失敗したら、3 回目の前に**その前提を反証する観察**（ログ・最小再現・プロファイル）を 1 つ走らせる（gstack ETHOS「Attack the Premise」）。

## 4. 報告

```
build-check: READY | NOT_READY
- typecheck: PASS (pnpm typecheck, 12s)
- test: PASS 148 件 (pnpm test, 41s)
- lint: FAIL → 修正 → PASS
- 未確認: e2e（ローカルにブラウザなし）
```
