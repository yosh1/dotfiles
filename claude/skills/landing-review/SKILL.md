---
name: landing-review
description: マージ前のコードレビュー。ローカルの差分・ブランチ・PR を読み、CI は通るが本番で壊れるバグ（データ消失・競合・認可漏れ・enum の取りこぼし・テストや CI を緩めた変更）を file:line の証拠つきで探し、機械的に直せるものは直し、判断が要るものだけ聞く。「レビューして」「差分を見て」「この PR を見て」「マージ前に確認して」、PR を出す前・マージする前に使う。gstack の /review を移植したもの。
---

# landing-review — マージ前レビュー

出典: gstack `/review`（MIT, Garry Tan）。計測では、手順つきレビューは素のレビューより
ブロッキングバグの検出が多く（+22.6pt）、別モデルのレビューを足すとさらに +10〜14pt 上がった。
経緯と数字の注意点は `~/Documents/github/dotfiles/claude/docs/gstack-adoption.md`。

コミット・Push・PR 作成はしない（それは Skill `ship-pr`）。

## 1. 対象と base を決める

```bash
BASE=$(gh pr view --json baseRefName -q .baseRefName 2>/dev/null || git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#origin/##' || echo main)
git fetch -q origin "$BASE" 2>/dev/null && echo "BASE: fresh" || echo "BASE: stale"
DIFF_BASE=$(git merge-base "origin/$BASE" HEAD 2>/dev/null || git merge-base "$BASE" HEAD)
git diff "$DIFF_BASE" --stat; git status --short
```

- 差分が無ければ「レビュー対象の差分なし」で終わる。
- 未追跡の新規ファイル（`git ls-files --others --exclude-standard`）も読む。
- fetch できなければ「base は古いまま（stale）」と報告に書く。空の差分と取り違えない。

## 2. ゲートの走査（必ず最初に機械で）

```bash
python3 ~/Documents/github/dotfiles/claude/bin/gate_diff.py --base "$BASE"
```

- `GATE_SUMMARY: UNAVAILABLE` は「走査できなかった」。「問題なし」と書かない。
- タグの付いた hunk はすべて読み、1 つだけ問う: **この緩和は、それが守っていた失敗を黙らせていないか。差分の中に測定・決定の根拠があるか。**
- 根拠が無いものは指摘（Gate edits）。**自動で直さない・自動で受け入れない**。選択肢は
  A) ゲートを元に戻す B) 理由つきで残す（`Gate-Edit:` 行）C) 人の判断に回す。
- タグが付かないが読むもの: モックや静的な読みを「本番で確かめた」と書いている（RH-2）、落ちようのないテスト（自分の setup を検証しているだけ・実装の写し・否定ケースが無い。RH-5）。

## 3. 差分を読む（2 パス）

最初の行に `PR type: docs-only | CI/infra | scripts | application | mixed` を書く。
チェックリストは同じフォルダの `checklist.md` を Read して使う（記憶で済ませない）。

- **パス 1（CRITICAL）**: SQL とデータ安全／競合と並行処理／LLM 出力の信頼境界／シェルインジェクション／enum と値の網羅／ゲートの健全性
- **パス 2（INFORMATIONAL）**: 非同期の混在／カラム名／LLM プロンプト／網羅の穴／時間窓／境界での型変換／フロント／CI と配布／リポジトリの慣習

差分の外も読む。enum や受け付ける値を増やしたら、それを使う箇所をすべて grep して **読む**。

### 横展開（どの指摘にも）
- 同じパターンを他の入口（ルート・CLI・ワーカー・webhook・cron）でも探し、最悪のものに合わせて重大度を付ける。
- データ消失・信頼境界の違反（認可・テナント分離・署名・同意の素通り）・上限の無い課金（有料 API の呼び出し・リトライ・ループ）は見つけた時点で CRITICAL。下げない。

### 「問題なし」と書く前に必ず確かめる 4 点
1. 番兵と特殊値（`None`/`null`/`undefined` と falsy の取り違え、空文字・0）
2. 副作用の契約（`process.env` などグローバルの書き換え、既定引数）
3. 呼び出し順（早期 return・throw の前に必要な副作用が走るか）
4. ガード条件の意図しない拡大・縮小

## 4. 別モデルのレビュー（outside voice）

Codex と Devin（ログイン済みのもの）に同じ差分を読ませる。送ってよいのは次のどちらか。
- 自社開発のリポジトリ（`*/dev/*`・`dotfiles`・`me`）
- `clients/` 配下で、そのリポジトリの CLAUDE.md に「外部モデルレビュー: 可」とある

```bash
~/Documents/github/dotfiles/claude/bin/outside-review --base "$BASE"   # Codex と Devin を並行で
```

Codex・Devin の指摘は**そのまま採らない**。1 件ずつコードで確かめ、確かめたものだけ自分の指摘に統合する。
走らせなかったら理由（未ログイン・クライアント案件で未許可）を報告に書く。

## 5. 確信度と出力

各指摘に確信度 1〜10。7 以上は本文、5〜6 は「要確認」、4 以下は捨てる。指摘には必ず
`path:line`・該当コードの引用・どう壊れるか（入力 → 誤った結果）を付ける。根拠が書けない指摘は出さない。
「指摘なし」は正しい結論になりうる。水増ししない。

```
PR type: application
Pre-Landing Review: N 件（CRITICAL X / INFORMATIONAL Y）
Gate edits: <要約 | なし | 走査できず>
Outside voice: <Codex 実行・統合 N 件 | 未実行: 理由>

[CRITICAL] (9/10) src/pay.ts:42 — 同じ注文に二重課金。status 確認と更新が別クエリ
  修正案: WHERE status='pending' 付きの UPDATE で 1 文にする
```

## 6. Fix-First

- **自動で直す**（機械的・上級エンジニアなら議論せず直すもの）: 未使用変数・デッドコード、コードと矛盾した古いコメント、N+1、マジックナンバー、LLM 出力の形式チェック漏れ、パスやバージョンの不一致。
- **聞く**（まとめて 1 回）: セキュリティ、競合、設計判断、20 行を超える修正、enum の網羅、機能の削除、利用者に見える挙動の変更、ゲートの緩和（常に聞く）。
- 直したら関係するテストを回し、結果（実行件数を含む）を書く。テスト 0 件で緑は「未検証」。
- 見落としを防ぐため、直したあとにもう一度 `gate_diff.py` を回す。

## やらないこと
- 指摘を作るための推測（「念のため」のエラー処理追加の提案、すでにフレームワークが扱う例外の指摘）。
- テスト用の固定値・閾値の説明コメントを求める指摘。
- コミット・Push・PR 作成・マージ。
