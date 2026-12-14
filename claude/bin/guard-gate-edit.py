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
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_diff import BLOCKING, format_tags, scan  # noqa: E402

TRAILER = re.compile(r"Gate-Edit:\s*\S", re.I)


def strip_text(cmd: str) -> str:
    """heredoc 本文と引用符の中身を消す（`claude -p "...git commit..."` などで誤検知しない）。"""
    cmd = re.sub(r"<<-?\s*['\"]?(\w+)['\"]?.*?\n.*?\n\s*\1\s*(?:\n|$)", " ", cmd, flags=re.S)
    cmd = re.sub(r"'[^']*'", "''", cmd)
    cmd = re.sub(r'"(?:\\.|[^"\\])*"', '""', cmd)
    return cmd


def split_segments(cmd: str):
    # heredoc を含むコマンドでも区切りが崩れないよう、行と && ; で粗く分ける
    return re.split(r"&&|;|\n|\|\|", cmd)


def find_commit(cmd: str, base_cwd: str):
    """(repo_dir, mode, msg_file) を返す。git commit が無ければ None。

    mode: "staged"（staged だけ）/ "tracked"（-a。追跡中の変更すべて）/
          "worktree"（同じコマンドの中で先に git add している。hook は実行前に走るので
          まだ staged になっていない。未追跡ファイルも含めて見る）
    """
    cwd = base_cwd
    add_seen = False
    for seg in split_segments(cmd):
        s = seg.strip()
        m = re.match(r"^cd\s+(\S+)\s*$", s)
        if m:
            p = os.path.expanduser(m.group(1).strip("'\""))
            cwd = p if os.path.isabs(p) else os.path.join(cwd, p)
            continue
        if re.search(r"\bgit\b.*\badd\b", s) and not re.search(r"\bcommit\b", s):
            add_seen = True
            continue
        if not re.search(r"\bgit\b.*\bcommit\b", s):
            continue
        try:
            toks = shlex.split(s, posix=True)
        except ValueError:
            toks = s.split()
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
        for k, t in enumerate(rest):
            if t in ("-F", "--file") and k + 1 < len(rest):
                msg_file = rest[k + 1]
            elif t.startswith("--file="):
                msg_file = t.split("=", 1)[1]
        if msg_file and not os.path.isabs(msg_file):
            msg_file = os.path.join(repo, msg_file)
        mode = "worktree" if add_seen else ("tracked" if all_flag else "staged")
        return repo, mode, msg_file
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
    found = find_commit(strip_text(cmd), data.get("cwd") or os.getcwd())
    if not found:
        return 0
    repo, mode, msg_file = found
    if TRAILER.search(cmd):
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
