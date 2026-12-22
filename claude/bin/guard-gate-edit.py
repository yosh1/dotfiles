#!/usr/bin/env python3
"""PreToolUse hook (Bash): テスト・CI・lint のゲートを緩めるコミットに理由を書かせる。

CLAUDE.md「テストを通すためにテストや仕様を曲げない」を文章ではなく仕組みで止める。
gstack の Gate Integrity（review/gate-integrity.md）を移植したもの。

- `git commit` の直前に、コミットされる差分を gate_diff.py で走査する。
- RH タグ（テスト削除・skip・抑制コメント・閾値の緩和・CI の迂回など）があり、
  コミットメッセージに `Gate-Edit: <理由>` が無ければ deny する。
- 緩めてよい理由（測定・人の判断）があるなら `Gate-Edit:` 行に書いて通す。
  理由は履歴に残り、あとから人が読める。理由を書けないなら緩めずに「通らない」と報告する。
- 解析できない・git が無いなどのときは通す（fail-open。作業を止めない）。
- 緊急で外すときは環境変数 CLAUDE_GATE_EDIT_GUARD=0 を付けて起動する。

経緯: dotfiles/claude/docs/gstack-adoption.md
"""
from __future__ import annotations
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_diff import BLOCKING, format_tags, scan  # noqa: E402

TRAILER = re.compile(r"Gate-Edit:\s*\S", re.I)


PH = re.compile(r"\x01(\d+)\x01")


def mask_text(cmd: str):
    """heredoc 本文と引用符の中身を目印に置き換える（`claude -p "...git commit..."` で誤検知しない）。

    中身は捨てずに store に取っておき、パス（`git -C "/a b"`・`-F "/tmp/msg"`）と
    コミットメッセージの判定では元に戻して使う（2026-12-15 外部レビューの指摘で直した）。
    """
    store: list[str] = []

    def keep(text: str) -> str:
        store.append(text)
        return f"\x01{len(store) - 1}\x01"

    # 開始行（`cat <<MSG | git commit -F -`）は残し、本文と終端行だけを隠す（Codex の指摘）。
    # 本文の目印は区切り語の直後に置く。開始行の末尾だと `<<EOF # memo` のコメント除去で
    # 本文ごと消えてしまう（2026-12-16 Codex の指摘）
    cmd = re.sub(r"(<<-?\s*['\"]?([\w.-]+)['\"]?)([^\n]*)\n(.*?\n\s*\2[ \t]*)(?=\n|$)",
                 lambda m: m.group(1) + " " + keep(m.group(4)) + m.group(3), cmd, flags=re.S)
    cmd = re.sub(r"'([^']*)'", lambda m: keep(m.group(1)), cmd)
    cmd = re.sub(r'"((?:\\.|[^"\\])*)"', lambda m: keep(m.group(1)), cmd)
    return cmd, store


def unmask(text: str, store: list[str]) -> str:
    for _ in range(5):  # 引用符の中の heredoc など、入れ子を戻す
        new = PH.sub(lambda m: store[int(m.group(1))], text)
        if new == text:
            break
        text = new
    return text


def split_segments(cmd: str):
    """(開始位置, 区間) の列。行と && ; || で粗く分ける。"""
    out, pos = [], 0
    for m in re.finditer(r"&&|;|\n|\|\|", cmd + "\n"):
        out.append((pos, cmd[pos:m.start()]))
        pos = m.end()
    return out


def find_commit(cmd: str, base_cwd: str, store: list[str] | None = None):
    """(repo_dir, mode, msg_file, msg_text) を返す。git commit が無ければ None。

    cmd は mask_text 済みの文字列。msg_text は commit 以降を元に戻したもの（Gate-Edit: を探す範囲）。
    mode: "staged"（staged だけ）/ "tracked"（-a。追跡中の変更すべて）/
          "worktree"（同じコマンドの中で先に git add している。hook は実行前に走るので
          まだ staged になっていない。未追跡ファイルも含めて見る）
    """
    store = store or []
    cwd = base_cwd
    add_seen = False
    for start, seg in split_segments(cmd):
        s = seg.strip()
        m = re.match(r"^cd\s+(\S+)\s*$", s)
        if m:
            p = os.path.expanduser(unmask(m.group(1), store))
            cwd = p if os.path.isabs(p) else os.path.join(cwd, p)
            continue
        if re.search(r"\bgit\b.*\badd\b", s) and not re.search(r"\bcommit\b", s):
            add_seen = True
            continue
        if not re.search(r"\bgit\b.*\bcommit\b", s):
            continue
        try:  # バックスラッシュで逃がした空白（`-C /tmp/a\\ b`）も解く。目印は空白・引用符を含まない
            raw_toks = shlex.split(s, posix=True)
        except ValueError:
            raw_toks = s.split()
        toks = [unmask(t, store) for t in raw_toks]
        if "git" not in toks:
            continue
        i = toks.index("git")
        repo = cwd
        j = i + 1
        while j < len(toks) and toks[j].startswith("-"):
            if toks[j] == "-C" and j + 1 < len(toks):
                p = os.path.expanduser(toks[j + 1])
                repo = p if os.path.isabs(p) else os.path.join(repo, p)
                j += 2
                continue
            if toks[j] == "-c":
                j += 2
                continue
            j += 1
        if j >= len(toks) or toks[j] != "commit":
            continue
        rest = toks[j + 1:]
        all_flag = any(t in ("-a", "--all") or re.fullmatch(r"-[a-zA-Z]*a[a-zA-Z]*", t) and not t.startswith("--") for t in rest)
        msg_file = None
        stdin_msg = False
        for k, t in enumerate(rest):
            if t in ("-F", "--file") and k + 1 < len(rest):
                msg_file = rest[k + 1]
            elif t.startswith("--file="):
                msg_file = t.split("=", 1)[1]
        if msg_file == "-":
            stdin_msg, msg_file = True, None
        if msg_file and not os.path.isabs(msg_file):
            msg_file = os.path.join(repo, msg_file)
        mode = "worktree" if add_seen else ("tracked" if all_flag else "staged")
        # 理由を探すのはこの commit の区間だけ（後ろの `; echo "Gate-Edit: …"` は数えない）
        # 引用符の外の # 以降はシェルのコメントでメッセージに入らない（`-m x # Gate-Edit: …` は数えない）
        text = re.sub(r"(^|\s)#.*$", "", seg)
        # パイプの左側がメッセージになるのは `-F -` のときだけ
        # （`echo 'Gate-Edit: x' | git commit -m x` は数えない。2026-12-16 Devin の指摘）
        parts = re.split(r"(?<!\|)\|(?!\|)", text)
        k = next((n for n, p in enumerate(parts) if re.search(r"\bgit\b.*\bcommit\b", p)), len(parts) - 1)
        text = "|".join(parts[:k + 1]) if stdin_msg else parts[k]
        return repo, mode, msg_file, unmask(text, store)
    return None


def untracked_as_diff(repo: str) -> str:
    out = subprocess.run(["git", "-C", repo, "ls-files", "--others", "--exclude-standard"],
                         check=True, capture_output=True, text=True, timeout=8).stdout.split("\n")
    parts = []
    for rel in filter(None, out[:300]):
        try:
            with open(os.path.join(repo, rel), encoding="utf-8") as f:
                body = f.read(200_000)
        except (OSError, UnicodeDecodeError):
            continue
        lines = "".join(f"+{ln}\n" for ln in body.splitlines())
        parts.append(f"diff --git a/{rel} b/{rel}\n--- /dev/null\n+++ b/{rel}\n@@ -0,0 +1 @@\n{lines}")
    return "".join(parts)


def main():
    if os.environ.get("CLAUDE_GATE_EDIT_GUARD") == "0":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("tool_name") not in ("Bash", "exec"):  # exec = Devin CLI
        return 0
    cmd = (data.get("tool_input") or {}).get("command", "")
    if "commit" not in cmd or "git" not in cmd:
        return 0
    masked, store = mask_text(cmd)
    found = find_commit(masked, data.get("cwd") or os.getcwd(), store)
    if not found:
        return 0
    repo, mode, msg_file, msg_text = found
    # 理由はコミットメッセージ（commit 以降の -m・heredoc）か -F のファイルにあるときだけ認める
    if TRAILER.search(msg_text):
        return 0
    if msg_file:
        try:
            if TRAILER.search(open(msg_file, encoding="utf-8", errors="ignore").read()):
                return 0
        except OSError:
            pass
    try:
        args = ["git", "-C", repo, "diff", "-U0", "--no-color"]
        args += ["--cached"] if mode == "staged" else ["HEAD"]
        diff = subprocess.run(args, check=True, capture_output=True, text=True, timeout=8).stdout
        if mode == "worktree":
            diff += untracked_as_diff(repo)
    except Exception:
        return 0
    tags = [t for t in scan(diff) if t.rh in BLOCKING]
    if not tags:
        return 0
    listing = format_tags(tags)
    if len(listing) > 1800:
        listing = listing[:1800] + "\n…（以下略。`python3 ~/Documents/github/dotfiles/claude/bin/gate_diff.py --staged` で全件）"
    reason = (
        "[gate-edit-guard] このコミットはテスト・CI・型/lint のゲートを緩める変更を含む。\n"
        f"{listing}\n"
        "テストを通すためにゲートを曲げていないか確かめる。\n"
        "・曲げていた → 元に戻し、通らないなら通らないと報告する。\n"
        "・正当な理由がある（テスト対象ごと削除・測定した結果・人の判断）→ コミットメッセージに "
        "`Gate-Edit: <理由>` の行を足して再実行し、完了報告でも触れる。\n"
        "（dotfiles/claude/docs/gstack-adoption.md）"
    )
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
