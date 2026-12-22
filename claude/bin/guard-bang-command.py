#!/usr/bin/env python3
"""Stop hook: 改野に「`! <command>` で打って」と頼む応答を止める（2026-12-11 改野指示）。

コマンドは Claude が自分で実行する。対話入力が要るものも expect / pty / osascript で
自分で起動し、改野に頼むのはスマホ承認・QR スキャンなど本人の物理操作だけ。
直前の応答に `! ` で始まるコマンドの案内があれば block して書き直させる。
誤検知で止まったら、このファイルの規則を直す（迂回しない）。
"""
from __future__ import annotations
import json
import re
import sys

PATTERNS = [
    r"(?m)^\s*!\s+\S",              # 行頭の "! cmd"（コードブロック内を含む）
    r"`!\s+[^`]+`",                 # インラインの `! cmd`
    r"`!`\s*(?:prefix|を付け|で実行|で打|プレフィックス)",
]


def last_assistant_text(path: str) -> str:
    entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    texts = []
    for e in reversed(entries):
        msg = e.get("message") or {}
        content = msg.get("content")
        if e.get("type") == "user":
            # tool_result だけのユーザー行は同じ応答の途中なので読み進める
            if isinstance(content, str) or any(
                isinstance(c, dict) and c.get("type") == "text" for c in (content or [])
            ):
                break
            continue
        if e.get("type") == "assistant" and isinstance(content, list):
            for c in content:
                if isinstance(c, dict) and c.get("type") == "text":
                    texts.append(c.get("text", ""))
    return "\n".join(reversed(texts))


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    if data.get("stop_hook_active"):
        return
    path = data.get("transcript_path")
    if not path:
        return
    try:
        text = last_assistant_text(path)
    except OSError:
        return
    if any(re.search(p, text) for p in PATTERNS):
        print(json.dumps({
            "decision": "block",
            "reason": (
                "改野に `! <command>` で実行させる案内は禁止（2026-12-11 改野指示）。"
                "コマンドは自分で実行すること。対話入力が要るなら expect / pty か osascript で"
                "ターミナルを開いて自分で起動し、値は 1Password（op read）から渡す。"
                "改野に頼むのはスマホ承認・QR スキャン・SMS コードなど本人の物理操作だけにして、応答を書き直す。"
            ),
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
