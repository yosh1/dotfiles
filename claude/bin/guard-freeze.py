#!/usr/bin/env python3
"""編集範囲のロック（gstack の /freeze・/unfreeze を移植）。

会社をまたいで情報を混ぜない（全社共通ルール 3・7）ために、そのセッションで
編集してよいディレクトリを 1 つに絞る。Edit / Write / NotebookEdit が範囲外を
指したら deny する。Bash の sed やリダイレクトは止められない（事故防止であって
セキュリティ境界ではない）。

状態はセッションごと: ~/.claude/state/freeze/<session_id>
（並行して動く別セッションには効かない）

CLI（Skill freeze から使う。セッション ID は $CLAUDE_CODE_SESSION_ID）:
  guard-freeze.py set <dir>     範囲を設定（実パスに解決）
  guard-freeze.py clear         解除
  guard-freeze.py status        今の範囲
hook: 引数なしで stdin に PreToolUse の JSON を受ける。

経緯: dotfiles/claude/docs/gstack-adoption.md
"""
import json
import os
import sys

STATE_DIR = os.path.expanduser("~/.claude/state/freeze")


def state_path(session_id: str) -> str:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return os.path.join(STATE_DIR, safe or "unknown")


def resolve(p: str, base: str | None = None) -> str:
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(base or os.getcwd(), p)
    return os.path.realpath(p)


def cli(argv) -> int:
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not sid:
        print("FREEZE_ERROR: CLAUDE_CODE_SESSION_ID が無い（Claude Code の Bash から実行する）")
        return 2
    path = state_path(sid)
    cmd = argv[0]
    if cmd == "set" and len(argv) == 2:
        target = resolve(argv[1])
        if not os.path.isdir(target):
            print(f"FREEZE_ERROR: ディレクトリではない: {target}")
            return 2
        os.makedirs(STATE_DIR, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(target.rstrip("/") + "/")
        print(f"FREEZE_SET: {target}/")
        return 0
    if cmd == "clear":
        if os.path.exists(path):
            os.remove(path)
        print("FREEZE_CLEARED")
        return 0
    if cmd == "status":
        if os.path.exists(path):
            print("FREEZE_ACTIVE: " + open(path, encoding="utf-8").read().strip())
        else:
            print("FREEZE_NONE")
        return 0
    print(__doc__)
    return 2


def hook() -> int:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except Exception:
        return 0  # ロックが無いセッションまで止めないよう、状態を読む前は fail-open
    sid = data.get("session_id") or ""
    path = state_path(sid)
    if not sid or not os.path.exists(path):
        return 0
    boundary = open(path, encoding="utf-8").read().strip()
    inp = data.get("tool_input") or {}
    target = inp.get("file_path") or inp.get("notebook_path")
    if not target:
        return 0
    try:
        real = resolve(target, data.get("cwd"))
    except Exception:
        real = None  # ロック中に解決できないパスは止める（fail-closed）
    if real and (real + "/").startswith(boundary):
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"[freeze] このセッションの編集範囲は {boundary} に限っている。{target} は範囲外。"
            "別の会社・リポジトリの作業なら、範囲を変える理由を改野に伝えてから Skill freeze で変更・解除する。"
        ),
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv[1:]))
    sys.exit(hook())
