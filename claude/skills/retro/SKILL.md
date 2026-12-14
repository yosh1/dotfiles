---
name: retro
description: 1 社分（または全社横断）の 1 週間の開発をふりかえる。各リポジトリの git log からコミット・PR・テストの増減・ホットスポット・ゲートを緩めた変更を数え、良かったこと 3 つ・直す習慣 3 つを出す。「今週のふりかえり」「retro」「先週何を出した？」「開発の週報」に使う。gstack の /retro を移植したもの。
---

# retro — 週次のふりかえり

出典: gstack `/retro`（MIT）。数字は git・gh で数えたものだけを書く。推測で埋めない。

## 0. 範囲
- 引数: 期間（既定 `7d`。`14d`・`30d` も可）と会社（既定は今いるディレクトリの会社。`all` で全社）。
- **全社（all）のとき**: 会社ごとに節を分け、会社をまたいで数字・内容を混ぜない（全社共通ルール 3・7）。保存先は `me/logs/retro/` で、書くのは「どのリポジトリで何件」までの索引だけ（業務の中身は書かない。ルール 4）。
- 1 社のとき: その会社のリポジトリ（`<会社>/`・`<会社>/dev/*`・`<会社>/clients/*`）が対象。保存先は `<会社>/docs/retro/YYYY-MM-DD.md`。

## 1. 数える
各リポジトリで（先に `git fetch -q` して古い数字を出さない）:

```bash
SINCE="7 days ago"
git log --since="$SINCE" --no-merges --format='%h|%an|%ad|%s' --date=short origin/HEAD 2>/dev/null || git log --since="$SINCE" --no-merges --format='%h|%an|%ad|%s' --date=short
git log --since="$SINCE" --no-merges --shortstat --format= | awk '{a+=$4; d+=$6} END {print a, d}'
git log --since="$SINCE" --no-merges --name-only --format= | sort | uniq -c | sort -rn | head -10   # ホットスポット
gh pr list --state merged --search "merged:>=$(date -v-7d +%F)" --json number,title,additions,deletions 2>/dev/null
python3 ~/Documents/github/dotfiles/claude/bin/gate_diff.py --range "$(git rev-list -1 --before="$SINCE" HEAD)..HEAD"
```

- コミットの種類（feat/fix/docs/test/chore）の割合
- テストファイルの増減（`git diff --stat` でテストのパス）
- PR の大きさの分布（〜50 行／〜200／〜500／それ以上）
- ゲートを緩めた変更（`gate_diff.py` のタグ）と、それに `Gate-Edit:` の理由があるか
- 連続して出荷した日数

## 2. 書く
```markdown
# ふりかえり <会社> <期間>
## 数字
| リポジトリ | コミット | +/- 行 | PR | テスト増減 |
## 今週の 1 本（一番価値のあった変更と理由）
## 良かったこと 3 つ
## 直す習慣 3 つ（来週の行動として。例「500 行を超える PR を 2 つに割る」）
## 見直すべき変更（ゲートの緩和・大きすぎる PR・テストなしの機能追加）
## 前回との比較（前回のファイルがあれば）
```
保存してコミット・Push。改野への返答は数字の要約と「直す習慣」だけ短く。
