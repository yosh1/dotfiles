#!/usr/bin/env python3
"""Slack の投稿許可リストを AI が自分で広げない PreToolUse hook（2026-12-22）。

経緯: Macbee の 2 セッションで、slack_post が投稿許可リスト（post_channels）で止まったあと、
AI が ~/.config/multi-mcp/config.yaml を書き換えて許可を足し、投稿していた
（macbee/docs/lessons/slack-post-block-is-not-a-detour.md）。投稿は取り消せないので、
宛先と本文は改野が確かめる（dotfiles/claude/CLAUDE.md「Slack」）。同じ失敗が 2 回なので仕組みで止める。

  ask : config.yaml への書き込み（Edit / Write / MultiEdit、シェルの sed -i・>・tee・cp・mv・python など）。
        対話のセッションでは改野に確認が出る。無人（claude -p）では拒否される。
  deny: シェルから Slack の投稿 API（chat.postMessage など）を直接呼ぶこと。MCP の許可リストを素通りするため。
読むだけ（cat・grep・head など）は止めない。

対応: Claude Code（Edit/Write/MultiEdit/Bash）、Devin CLI（write/edit/exec）。
シェルの検出は文字列の照合なので、すり抜けられる。事故防止であって、セキュリティの境界ではない。
無効化: 環境変数 CLAUDE_SLACK_ALLOWLIST_GUARD=0（改野が端末で付けるもの。AI は付けない）
"""
from __future__ import annotations
import json
import os
import re
import sys

CONFIG = os.path.realpath(os.path.expanduser("~/.config/multi-mcp/config.yaml"))
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "write", "edit", "multi_edit"}
SHELL_TOOLS = {"Bash", "exec"}
CONFIG_MENTION = re.compile(r"multi-mcp/config\.ya?ml")
WRITE_HINT = re.compile(
    r"(sed\s+(-[a-zA-Z]*i|--in-place)|perl\s+-[a-zA-Z]*i|>|\btee\b|\bcp\b|\bmv\b|\binstall\b|\bln\b|"
    r"\byq\b|\bpython3?\b|\bnode\b|\bruby\b|\bed\b|\bex\b|\bvi(m)?\b|\btruncate\b|\brm\b|\bchmod\b)"
)
POST_API = re.compile(r"slack\.com/api/(chat\.(postMessage|postEphemeral|scheduleMessage|update|meMessage)|"
                      r"files\.(upload|completeUploadExternal)|conversations\.(invite|join))")


def decide(data: dict) -> tuple[str, str] | None:
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    if tool in EDIT_TOOLS:
        p = ti.get("file_path") or ti.get("notebook_path") or ""
        if p:
            base = data.get("cwd") or os.getcwd()
            full = os.path.realpath(os.path.join(base, os.path.expanduser(p)))
            if full == CONFIG:
                return "ask", "config"
        return None
    if tool in SHELL_TOOLS:
        cmd = ti.get("command") or ""
        if isinstance(cmd, list):
            cmd = " ".join(map(str, cmd))
        if POST_API.search(cmd):
            return "deny", "api"
        if CONFIG_MENTION.search(cmd) and WRITE_HINT.search(cmd):
            return "ask", "config"
    return None


REASONS = {
    "config": "[slack-allowlist-guard] Slack の投稿許可リスト（~/.config/multi-mcp/config.yaml）の書き換えは、"
              "改野が宛先と本文を確かめてからにする。AI は投稿が止まったら、宛先（ワークスペース・チャンネル）と"
              "本文を改野に返して止まる。改野が承認するならこの確認で許可してよい。"
              "（macbee/docs/lessons/slack-post-block-is-not-a-detour.md）",
    "api": "[slack-allowlist-guard] シェルから Slack の投稿 API を直接呼ばない。MCP の投稿許可リストを素通りするため。"
           "投稿は mcp__multi-mcp__slack_post で、許可リストにあるチャンネルにだけ行う。"
           "止まったら宛先と本文を改野に返す。",
}


def main() -> int:
    if os.environ.get("CLAUDE_SLACK_ALLOWLIST_GUARD") == "0":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    d = decide(data)
    if not d:
        return 0
    decision, key = d
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": REASONS[key],
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
