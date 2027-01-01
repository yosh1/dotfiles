#!/usr/bin/env python3
"""agent-browser を、制限つきのラッパー（~/.local/bin/agent-browser）を通さずに起動するのを止める PreToolUse hook（2027-01-01）。

本体を直接呼ぶと、会社別 Chrome（9333・9341〜9347）にどの会社からでもつながってしまう（全社ルール7）。
ラッパー claude/bin/agent-browser が接続・ログイン持ち込みを断るので、ここでは抜け道だけを見る。
  deny: npx / bunx / pnpm dlx などでの起動、node_modules などのパスでの直接起動、グローバルへの別インストール
文字列の照合なので、すり抜けられる。事故防止であって、セキュリティの境界ではない。
無効化: 環境変数 CLAUDE_AGENT_BROWSER_GUARD=0（改野が端末で付けるもの。AI は付けない）
"""
from __future__ import annotations
import json
import os
import re
import sys

START = r"(?:^|[;&|\n(]|\$\()\s*(?:(?:env|command|exec|time|nohup)\s+)*(?:[A-Za-z_]\w*=\S*\s+)*"
RUNNER = re.compile(START + r"(?:npx|bunx|(?:pnpm|yarn)\s+dlx|pnpm\s+exec|yarn\s+exec|npm\s+(?:exec|x)|bun\s+x)\s+"
                    r"(?:-\S+\s+)*agent-browser(?:@\S+)?(?=\s|$|[;&|)])")
DIRECT = re.compile(START + r"(?:node\s+)?[\"']?[^\s\"';&|]*node_modules/[^\s\"';&|]*agent-browser[^\s\"';&|]*")
GLOBAL = re.compile(START + r"(?:(?:npm|pnpm|bun)\s+(?:i|install|add)\s+(?=[^;&|\n]*(?:-g\b|--global\b))[^;&|\n]*\bagent-browser\b"
                    r"|brew\s+install\s+[^;&|\n]*\bagent-browser\b)")
REASON = ("[agent-browser-guard] agent-browser は PATH にある `agent-browser`（制限つきのラッパー）だけを使う。"
          "本体を直接起動すると、別の会社のログイン済み Chrome にもつながるため。"
          "ログインが要る画面は Playwright MCP ＋ op-login を使う。（dotfiles/claude/docs/agent-gui-tools.md）")


def blocked(cmd: str) -> bool:
    return bool(RUNNER.search(cmd) or DIRECT.search(cmd) or GLOBAL.search(cmd))


def main() -> int:
    if os.environ.get("CLAUDE_AGENT_BROWSER_GUARD") == "0":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if data.get("tool_name") not in ("Bash", "exec"):
        return 0
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if isinstance(cmd, list):
        cmd = " ".join(map(str, cmd))
    if blocked(cmd):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": REASON,
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
