#!/usr/bin/env python3
"""Gate Integrity スキャナ（gstack の gstack-gate-diff を移植・簡略化）。

「テストを通すためにテストや仕様を曲げない」（CLAUDE.md）を仕組みで支える。
差分のうち、テスト・CI・型/lint のゲートを緩める変更に RH タグを付けて一覧にする。
判定はしない（緩めてよいかは人が決める）。タグは事実の列挙だけ。

タグ（番号は gstack review/gate-integrity.md と同じ）:
  RH-1  テストの削除・skip・only（xit / .skip / @pytest.mark.skip など）
  RH-3  スナップショットだけが変わり、対応するテストファイルが変わっていない
  RH-4  実装の代わりにプレースホルダ（NotImplementedError / todo!() など）
  RH-12 本番コードがテスト環境を見て分岐（process.env.CI / NODE_ENV === 'test' など）
  RH-13 チェッカーの抑制（eslint-disable / @ts-ignore / noqa / type: ignore など）
  RH-14 ゲートの迂回（[skip ci] / continue-on-error: true / --no-verify）
  RH-15 ゲートの値を緩める（timeout・retry を上げる、threshold・coverage を下げる）
  RH-16 例外の握りつぶし（catch {} / except: pass など）

使い方:
  gate_diff.py                 # 作業ツリー + staged を HEAD と比べる
  gate_diff.py --staged        # staged のみ（コミット直前）
  gate_diff.py --base main     # merge-base(main, HEAD) からの差分（PR 全体）
  gate_diff.py --range A..B    # 任意の範囲
  git diff ... | gate_diff.py --stdin
終了コード: 0 = タグなし / 1 = タグあり / 2 = 実行できなかった（「タグなし」と扱わない）

出典: https://github.com/garrytan/gstack (MIT, Copyright (c) 2026 Garry Tan)
経緯: dotfiles/claude/docs/gstack-adoption.md
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field

TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs|e2e|testdata)/"
    r"|(\.|_|-)(test|spec)\.[a-z]+$"
    r"|(^|/)test_[^/]+\.py$"
    r"|_test\.go$"
    r"|(^|/)conftest\.py$",
    re.I,
)
SNAPSHOT_PATH = re.compile(r"(__snapshots__/|\.snap$|\.golden$)", re.I)
CI_PATH = re.compile(
    r"(^|/)\.github/workflows/|\.gitlab-ci\.yml$|(^|/)\.circleci/|(^|/)Jenkinsfile$"
    r"|(^|/)\.husky/|(^|/)lefthook\.ya?ml$|(^|/)\.pre-commit-config\.yaml$",
    re.I,
)
CONFIG_PATH = re.compile(
    r"(^|/)(jest|vitest|playwright|cypress|karma)\.config\.[cm]?[jt]s$"
    r"|(^|/)(pytest\.ini|setup\.cfg|tox\.ini|pyproject\.toml|\.coveragerc|codecov\.ya?ml)$"
    r"|(^|/)(\.eslintrc[^/]*|eslint\.config\.[cm]?[jt]s|tsconfig[^/]*\.json|biome\.jsonc?|\.golangci\.ya?ml|ruff\.toml|mypy\.ini)$"
    r"|(^|/)package\.json$",
    re.I,
)
SCRIPT_PATH = re.compile(r"\.(sh|bash|zsh)$|(^|/)Makefile$|(^|/)justfile$", re.I)
DOC_PATH = re.compile(r"\.(md|mdx|txt|rst)$", re.I)

RH1_ADDED = re.compile(
    r"\b(?:it|test|describe|context|suite)\.(?:skip|only|todo)\s*\("
    r"|\b(?:xit|xtest|xdescribe|fit|fdescribe)\s*\("
    r"|@pytest\.mark\.(?:skip|xfail)\b|\bpytest\.skip\s*\("
    r"|#\[ignore\]|\bt\.Skip(?:Now|f)?\s*\(|@Disabled\b|@Ignore\b|\bXCTSkip\b|@tag\s+:skip\b"
    r"|\btest\.fixme\s*\("
)
RH1_REMOVED = re.compile(
    r"^\s*(?:(?:it|test|describe)\s*\(|def\s+test_|func\s+Test[A-Z_]|@Test\b|#\[test\]|async\s+def\s+test_)"
)
RH4 = re.compile(
    r"\btodo!\s*\(|\bunimplemented!\s*\(|raise\s+NotImplementedError\b"
    r"|throw\s+new\s+Error\(\s*['\"`]not\s+implemented"
    r"|^\s*pass\s*#\s*TODO",
    re.I,
)
RH12 = re.compile(
    r"process\.env\.(?:CI|VITEST|JEST_WORKER_ID)\b"
    r"|NODE_ENV\s*[!=]==?\s*['\"]test['\"]|['\"]test['\"]\s*[!=]==?\s*process\.env\.NODE_ENV"
    r"|RAILS_ENV\s*==\s*['\"]test['\"]|PYTEST_CURRENT_TEST|GITHUB_ACTIONS|os\.environ(?:\.get)?\(?\[?['\"]CI['\"]"
)
RH13 = re.compile(
    r"eslint-disable|@ts-ignore|@ts-expect-error|@ts-nocheck|#\s*type:\s*ignore|#\s*noqa\b"
    r"|#\[allow\(|//\s*nolint|rubocop:disable|@SuppressWarnings|biome-ignore|#\s*pragma:\s*no\s*cover"
    r"|#\s*pyright:\s*ignore|//\s*@phpstan-ignore",
)
RH14 = re.compile(
    r"\[(?:skip ci|ci skip|no ci)\]|continue-on-error:\s*true|allow_failure:\s*true|--no-verify\b"
    r"|\b(?:test|tests|lint|audit|check|typecheck|tsc|pytest|vitest|jest|mypy|ruff|eslint|biome)\b[^\n]*\|\|\s*(?:true|:|exit\s+0)\s*[\"',]*\s*$"  # package.json の "…|| true", も
    r"|\bif:\s*false\b",
    re.I,
)
RH16 = re.compile(
    r"catch\s*(?:\(\s*\w*\s*\))?\s*\{\s*\}|except(?:\s+\w+(?:\s+as\s+\w+)?)?\s*:\s*pass\b"
    r"|rescue\s+nil\b|^\s*_\s*=\s*err\b",
)
# 緩める方向: 上げると緩む / 下げると緩む
UP_KEYS = r"timeout|retries|retry|tolerance|epsilon|delta|maxdiff|jitter|max_?warnings|maxfailures|flaky"
DOWN_KEYS = r"threshold|min_?score|minimum|coverage|required|branches|functions|lines|statements|fail_?under|min_?pass"
NUM_KV = re.compile(r"(?P<key>[A-Za-z_][\w.-]*)['\"]?\s*[:=]\s*['\"]?(?P<num>-?\d+(?:\.\d+)?)")
EXACT_TO_BOUND = (re.compile(r"\.(?:toBe|toEqual|toHaveLength)\(\s*\d+\s*\)|assert\w*\s*\(?.*==\s*\d+"),
                  re.compile(r"\.(?:toBeGreaterThan|toBeGreaterThanOrEqual|toBeLessThan|toBeLessThanOrEqual)\(|assert\w*\s*\(?.*[<>]=?\s*\d+"))


# コミットを止める（guard-gate-edit.py）のはこの集合だけ。残りはレビューで読む材料。
# 2026-12-15 実リポジトリ 5,043 コミットで検証し、普段の書き方で大量に出るもの
# （抑制コメント・例外処理・テスト環境の分岐）は止めない側に回した。
BLOCKING = {"RH-1", "RH-3", "RH-14", "RH-15"}


@dataclass
class Hunk:
    path: str
    header: str
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)


@dataclass
class Tag:
    rh: str
    path: str
    header: str
    line: str
    why: str


def git(args: list[str], cwd: str | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def parse_diff(text: str) -> tuple[list[Hunk], set[str]]:
    hunks: list[Hunk] = []
    paths: set[str] = set()
    path = ""
    cur: Hunk | None = None
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            cur = None
            m = re.match(r"diff --git a/(.*?) b/(.*)$", raw)
            path = m.group(2) if m else raw
            paths.add(path)
            continue
        if raw.startswith("+++ ") or raw.startswith("--- "):
            if raw.startswith("+++ b/"):
                path = raw[6:]
                paths.add(path)
            continue
        if raw.startswith("@@"):
            cur = Hunk(path=path, header=raw.split("@@")[1].strip() if raw.count("@@") >= 2 else raw)
            hunks.append(cur)
            continue
        if cur is None:
            continue
        if raw.startswith("+"):
            cur.added.append(raw[1:])
        elif raw.startswith("-"):
            cur.removed.append(raw[1:])
    return hunks, paths


def _num_map(lines: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for ln in lines:
        for m in NUM_KV.finditer(ln):
            try:
                out[m.group("key").lower().split(".")[-1]] = float(m.group("num"))
            except ValueError:
                pass
    return out


def scan(text: str) -> list[Tag]:
    hunks, paths = parse_diff(text)
    tags: list[Tag] = []

    def add(rh, h, line, why):
        tags.append(Tag(rh, h.path, h.header, line.strip()[:160], why))

    test_files_changed = {p for p in paths if TEST_PATH.search(p)}
    removed_by_file: dict[str, list] = {}
    added_count: dict[str, int] = {}
    for h in hunks:
        p = h.path
        is_doc = bool(DOC_PATH.search(p))
        is_test = bool(TEST_PATH.search(p))
        is_gate_file = is_test or bool(CI_PATH.search(p)) or bool(CONFIG_PATH.search(p))
        if is_doc:
            # ドキュメントに書かれた例は対象外（CLAUDE.md の説明文で誤検知しない）
            continue
        for ln in h.added:
            # skip / only はテストファイルだけ（このスキャナ自身のソースや説明文で誤検知しない）
            if is_test and RH1_ADDED.search(ln):
                add("RH-1", h, ln, "テストを skip / only にした")
            if RH13.search(ln):
                add("RH-13", h, ln, "チェッカーを抑制した")
            # 迂回は CI・フック・スクリプト・設定だけ（テストコード中の文字列は数えない）
            if RH14.search(ln) and (CI_PATH.search(p) or CONFIG_PATH.search(p) or SCRIPT_PATH.search(p)):
                add("RH-14", h, ln, "ゲートを迂回する設定")
            if not is_test and not CONFIG_PATH.search(p) and not CI_PATH.search(p):
                if RH4.search(ln):
                    add("RH-4", h, ln, "実装の代わりにプレースホルダ")
                if RH12.search(ln):
                    add("RH-12", h, ln, "本番コードがテスト環境を見て分岐")
                if RH16.search(ln):
                    add("RH-16", h, ln, "例外を握りつぶした")
        if is_test:
            for ln in h.removed:
                if RH1_REMOVED.search(ln):
                    removed_by_file.setdefault(p, []).append((h, ln))
            added_count[p] = added_count.get(p, 0) + sum(
                1 for ln in h.added if RH1_REMOVED.search(ln) or RH1_ADDED.search(ln))
            # 厳密な一致を範囲の比較に緩めた
            if any(EXACT_TO_BOUND[0].search(ln) for ln in h.removed) and any(
                EXACT_TO_BOUND[1].search(ln) for ln in h.added
            ) and not any(EXACT_TO_BOUND[0].search(ln) for ln in h.added):
                add("RH-15", h, h.added[0] if h.added else "", "厳密な一致の検証を範囲の検証に緩めた（要確認）")
        if is_gate_file:
            before, after = _num_map(h.removed), _num_map(h.added)
            for key, old in before.items():
                if key not in after or after[key] == old:
                    continue
                new = after[key]
                if re.fullmatch(UP_KEYS, key, re.I) or re.search(UP_KEYS, key, re.I):
                    if new > old:
                        add("RH-15", h, f"{key}: {old:g} -> {new:g}", "ゲートの値を緩めた（上げた）")
                elif re.search(DOWN_KEYS, key, re.I) and new < old:
                    add("RH-15", h, f"{key}: {old:g} -> {new:g}", "ゲートの値を緩めた（下げた）")
        if SNAPSHOT_PATH.search(p):
            stem = re.sub(r"(\.snap|\.golden)$", "", p.split("/")[-1])
            stem = re.sub(r"\.(test|spec)\.[a-z]+$", "", stem)
            owner = any(stem and stem in tp and not SNAPSHOT_PATH.search(tp) for tp in test_files_changed)
            if not owner:
                add("RH-3", h, p, "スナップショットだけ更新され、対応するテストに変更がない")
    # テストの本数が減ったファイルだけ RH-1（名前の書き換え・並べ替えは数えない）
    for p, items in removed_by_file.items():
        if len(items) > added_count.get(p, 0):
            h, ln = items[0]
            add("RH-1", h, ln, f"テストが {len(items)} 本消え {added_count.get(p, 0)} 本足された（本数が減った）")
    # 同じタグ・同じ行の重複を落とす
    seen, out = set(), []
    for t in tags:
        k = (t.rh, t.path, t.line)
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out


def get_diff(args, cwd=None) -> str:
    if args.stdin:
        return sys.stdin.read()
    if args.staged:
        return git(["diff", "--cached", "-U0", "--no-color"], cwd)
    if args.range:
        return git(["diff", "-U0", "--no-color", args.range], cwd)
    if args.base:
        base = args.base
        for cand in (f"origin/{base}", base):
            try:
                mb = git(["merge-base", cand, "HEAD"], cwd).strip()
                return git(["diff", "-U0", "--no-color", mb], cwd)
            except subprocess.CalledProcessError:
                continue
        raise RuntimeError(f"base {base} が見つからない")
    return git(["diff", "HEAD", "-U0", "--no-color"], cwd)


def format_tags(tags: list[Tag]) -> str:
    if not tags:
        return "GATE_SUMMARY: 0 tagged"
    lines = [f"GATE_SUMMARY: {len(tags)} tagged"]
    for t in tags:
        lines.append(f"[{t.rh}] {t.path} @{t.header} — {t.why}\n    {t.line}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--base")
    ap.add_argument("--range")
    ap.add_argument("--stdin", action="store_true")
    ap.add_argument("-C", dest="cwd")
    args = ap.parse_args(argv)
    try:
        text = get_diff(args, args.cwd)
    except Exception as e:  # noqa: BLE001 — 実行できなかったことを 2 で返す
        print(f"GATE_SUMMARY: UNAVAILABLE ({e})")
        return 2
    tags = scan(text)
    print(format_tags(tags))
    return 1 if tags else 0


if __name__ == "__main__":
    sys.exit(main())
