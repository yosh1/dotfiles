---
name: freeze
description: このセッションで編集してよいディレクトリを 1 つに絞る（範囲外の Edit/Write を hook が止める）。会社をまたいで情報を混ぜないため、1 社・1 リポジトリだけを触る作業、デバッグ中に関係ないファイルを触らないために使う。「このリポジトリだけ触って」「編集範囲を絞って」「freeze」「unfreeze」「ロック解除」に使う。gstack の /freeze・/unfreeze を移植したもの。
---

# freeze — 編集範囲のロック

出典: gstack `/freeze`・`/unfreeze`（MIT）。仕組みは `~/Documents/github/dotfiles/claude/bin/guard-freeze.py`（PreToolUse hook）。

- 状態はセッションごと。並行して動いている別のセッションには効かない。
- 止めるのは Edit・Write・NotebookEdit だけ。Bash の `sed`・リダイレクトは止まらない（事故防止であって、セキュリティの境界ではない）。ロック中は Bash でファイルを書き換えない。

## 設定
範囲が指定されていなければ、今の作業のリポジトリのルート（`git rev-parse --show-toplevel`）を提案して確認する。

```bash
python3 ~/Documents/github/dotfiles/claude/bin/guard-freeze.py set "<ディレクトリ>"
```

`FREEZE_SET: <パス>/` が出たときだけ「設定した」と伝える。

## 確認・解除
```bash
python3 ~/Documents/github/dotfiles/claude/bin/guard-freeze.py status
python3 ~/Documents/github/dotfiles/claude/bin/guard-freeze.py clear   # unfreeze
```

範囲外を編集する必要が出たら、勝手に解除せず、何のためにどこを触るかを改野に伝えてから変更する。
