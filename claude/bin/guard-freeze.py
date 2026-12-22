#!/usr/bin/env python3
"""編集範囲のロック（gstack の /freeze・/unfreeze を移植）。

会社をまたいで情報を混ぜない（全社共通ルール 3・7）ために、そのセッションで
編集してよいディレクトリを 1 つに絞る。ファイル編集ツールが範囲外を指したら deny する。
シェルの sed やリダイレクトは止められない（事故防止であって、セキュリティの境界ではない）。

対応するエージェントとツール（2026-12-16 に Codex・Devin へ広げた）:
  Claude Code  Edit / Write / NotebookEdit（tool_input.file_path・notebook_path）
  Devin CLI    write / edit（tool_input.file_path。cwd は来ない）
  Codex CLI    apply_patch（tool_input.command のパッチの "*** Add/Update/Delete File:"・"*** Move to:"）

状態はセッションごと: ~/.claude/state/freeze/<hook の session_id>
（並行して動く別セッションには効かない）

設定・解除は CLI で行う。ただし Devin はシェルにセッション ID を渡さず、Codex のシェルは
サンドボックスで ~/.claude に書けないことがある。そのため、シェル（Bash / exec）の hook が
"guard-freeze.py set <dir>" / "clear" の実行を見て、hook の session_id で記録する。
CLI は自分でも記録できるときは記録し、記録されたことを確かめてから FREEZE_SET を出す。

CLI（Skill freeze から使う）:
  guard-freeze.py set <dir>     範囲を設定（実パスに解決）
  guard-freeze.py clear         解除
  guard-freeze.py status        今の範囲
hook: 引数なしで stdin に PreToolUse の JSON を受ける。

経緯: dotfiles/claude/docs/gstack-adoption.md
"""
from __future__ import annotations
import json
import os
import re
import shlex
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/state/freeze")
EDIT_TOOLS = {"Edit", "Write", "NotebookEdit", "MultiEdit", "write", "edit", "multi_edit"}
SHELL_TOOLS = {"Bash", "exec"}
PATCH_PATH = re.compile(r"^\*\*\* (?:(?:Add|Update|Delete) File|Move to): (.+?)\s*$", re.M)


def state_path(session_id: str) -> str:
    safe = "".join(c for c in session_id if c.isalnum() or c in "-_")
    return os.path.join(STATE_DIR, safe or "unknown")


def resolve(p: str, base: str | None = None) -> str:
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        p = os.path.join(base or os.getcwd(), p)
    return os.path.realpath(p)


def write_state(sid: str, target: str) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_path(sid), "w", encoding="utf-8") as f:
        f.write(target.rstrip("/") + "/")


def read_state(sid: str) -> str | None:
    try:
        return open(state_path(sid), encoding="utf-8").read().strip()
    except OSError:
        return None


def own_session_id() -> str | None:
    """CLI を動かしているエージェントのセッション ID。

    Codex・Devin を Claude Code から起動すると CLAUDE_CODE_SESSION_ID が引き継がれるので、
    Codex・Devin の印を先に見る。Devin はシェルにセッション ID を渡さない（None）。
    """
    if os.environ.get("CODEX_SESSION_ID"):
        return os.environ["CODEX_SESSION_ID"]
    if os.environ.get("DEVIN_TRACEPARENT") or os.environ.get("CHISEL_SESSION_DB"):
        return None
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or None


def recently_recorded(target: str, within: float = 60) -> bool:
    """hook が直前に同じ範囲を記録したか（セッション ID が分からない Devin 用）。"""
    want = target.rstrip("/") + "/"
    try:
        names = os.listdir(STATE_DIR)
    except OSError:
        return False
    now = time.time()
    for n in names:
        p = os.path.join(STATE_DIR, n)
        try:
            if now - os.path.getmtime(p) <= within and open(p, encoding="utf-8").read().strip() == want:
                return True
        except OSError:
            continue
    return False


def cli(argv) -> int:
    sid = own_session_id()
    cmd = argv[0] if argv else ""
    if cmd == "set" and len(argv) == 2:
        target = resolve(argv[1])
        if not os.path.isdir(target):
            print(f"FREEZE_ERROR: ディレクトリではない: {target}")
            return 2
        if sid:
            try:
                write_state(sid, target)
            except OSError:
                pass  # Codex のサンドボックス。hook が記録していれば下の確認で通る
        ok = (read_state(sid) == target.rstrip("/") + "/") if sid else recently_recorded(target)
        if not ok:
            print("FREEZE_ERROR: 範囲を記録できなかった（このエージェントに guard-freeze.py の hook が"
                  "入っていない可能性。dotfiles の setup を見直す）")
            return 2
        print(f"FREEZE_SET: {target}/")
        return 0
    if cmd == "clear":
        if sid:
            try:
                os.remove(state_path(sid))
            except OSError:
                pass
        print("FREEZE_CLEARED")
        return 0
    if cmd == "status":
        if not sid:
            print("FREEZE_UNKNOWN: このエージェントはシェルにセッション ID を渡さないので確かめられない"
                  "（範囲外を編集しようとすれば hook が止める）")
            return 0
        cur = read_state(sid)
        print("FREEZE_ACTIVE: " + cur if cur else "FREEZE_NONE")
        return 0
    print(__doc__)
    return 2


HEREDOC_BODY = re.compile(r"(<<-?\s*['\"]?([\w.-]+)['\"]?[^\n]*)\n.*?\n\s*\2[ \t]*(?=\n|$)", re.S)
SHELL_OPS = {";", "&&", "||", "|", "&", "(", ")"}


def freeze_invocations(command: str):
    """実際に実行される guard-freeze.py set/clear だけを (op, arg) で返す。

    コマンドの先頭（python3 guard-freeze.py / guard-freeze.py）で呼ばれたものだけを数える。
    `echo guard-freeze.py clear`・引用符の中・heredoc の本文・コメントは数えない
    （2026-12-16 Codex の指摘: 文字列が現れるだけで解除されていた）。
    """
    if "guard-freeze.py" not in command:
        return []
    text = HEREDOC_BODY.sub(lambda m: m.group(1), command).replace("\n", " ; ")
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = "#"
    try:
        toks = list(lex)
    except ValueError:
        return []
    out, cmd = [], []
    for t in toks + [";"]:
        if t not in SHELL_OPS:
            cmd.append(t)
            continue
        c = cmd[1:] if cmd and os.path.basename(cmd[0]) in ("python3", "python") else cmd
        if c and c[0].endswith("guard-freeze.py") and len(c) >= 2:
            if c[1] == "set" and len(c) == 3:
                out.append(("set", c[2]))
            elif c[1] == "clear" and len(c) == 2:
                out.append(("clear", None))
        cmd = []
    return out


def record_from_shell(command: str, sid: str, base: str | None) -> None:
    """シェルで guard-freeze.py set/clear が実行されるのを見て、hook の session_id で記録する。"""
    for op, arg in freeze_invocations(command):
        if op == "set":
            target = resolve(arg, base)
            if os.path.isdir(target):
                write_state(sid, target)
        else:
            try:
                os.remove(state_path(sid))
            except OSError:
                pass


def edit_targets(tool: str, inp: dict) -> list[str]:
    if tool == "apply_patch":
        return PATCH_PATH.findall(inp.get("command") or inp.get("patch") or "")
    if tool in EDIT_TOOLS:
        t = inp.get("file_path") or inp.get("notebook_path")
        return [t] if t else []
    return []


def deny(boundary: str, target: str) -> None:
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": (
            f"[freeze] このセッションの編集範囲は {boundary} に限っている。{target} は範囲外。"
            "別の会社・リポジトリの作業なら、範囲を変える理由を改野に伝えてから Skill freeze で変更・解除する。"
        ),
    }}, ensure_ascii=False))


def hook() -> int:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
    except Exception:
        return 0  # ロックが無いセッションまで止めないよう、状態を読む前は fail-open
    sid = data.get("session_id") or ""
    if not sid:
        return 0
    tool = data.get("tool_name") or ""
    inp = data.get("tool_input") or {}
    base = data.get("cwd") or inp.get("workdir")
    if tool in SHELL_TOOLS:
        try:
            record_from_shell(inp.get("command") or "", sid, base)
        except Exception:
            pass
        return 0
    boundary = read_state(sid)
    if not boundary:
        return 0
    for target in edit_targets(tool, inp):
        try:
            real = resolve(target, base)
        except Exception:
            real = None  # ロック中に解決できないパスは止める（fail-closed）
        if not (real and (real + "/").startswith(boundary)):
            deny(boundary, target)
            return 0
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(cli(sys.argv[1:]))
    sys.exit(hook())
