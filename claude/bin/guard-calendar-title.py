#!/usr/bin/env python3
"""個人カレンダーの予定名に日本語・絵文字を入れさせない PreToolUse hook。

ルール: me/docs/calendar-event-title-style.md（件名は英語で短く・絵文字なし・補足は説明欄）。
2026-12-16 改野指示。同じ指摘を 2 回受けたので文章ではなく hook で止める。

対象: Google Calendar MCP の create_event / update_event（tool_input.summary があるときだけ）。
止めないもの:
  - summary が無い更新（時刻・説明だけの変更）
  - 会社カレンダーから同期された予定の名前（先頭が "[Preferred]" などの [タグ]。各社のルールに従う）
  - primary 以外のカレンダー（calendarId が個人のアドレス・primary 以外）
説明欄（description）・場所（location）は日本語のままでよい。

無効化: 環境変数 CLAUDE_CALENDAR_TITLE_GUARD=0
"""
from __future__ import annotations
import json
import os
import re
import sys

TOOLS = re.compile(r"Google_Calendar__(create_event|update_event)$")
PERSONAL_IDS = {"", "primary", "yoppy1125yoppy@gmail.com"}
COMPANY_TAG = re.compile(r"^\s*\[[^\]]+\]")

JAPANESE = re.compile(
    r"[　-〿"   # 和文の記号（、。「」など）
    r"぀-ゟ"    # ひらがな
    r"゠-ヿ"    # カタカナ
    r"ㇰ-ㇿ"
    r"㐀-䶿一-鿿豈-﫿"  # 漢字
    r"！-｠￠-￯]"  # 全角英数・記号（（）・～ など）
)
EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF"  # 絵文字・記号・国旗
    "☀-➿"           # ☀ ✈ ✅ など
    "⬀-⯿"
    "️‍]"
)


def check(summary: str):
    problems = []
    ja = sorted(set(JAPANESE.findall(summary)))
    em = sorted(set(EMOJI.findall(summary)))
    if ja:
        problems.append("日本語・全角文字: " + "".join(ja[:20]))
    if em:
        problems.append("絵文字: " + " ".join(e for e in em if e not in "️‍")[:40])
    return problems


def main():
    if os.environ.get("CLAUDE_CALENDAR_TITLE_GUARD") == "0":
        return 0
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if not TOOLS.search(data.get("tool_name") or ""):
        return 0
    ti = data.get("tool_input") or {}
    summary = ti.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return 0
    if (ti.get("calendarId") or "") not in PERSONAL_IDS:
        return 0
    if COMPANY_TAG.match(summary):
        return 0
    problems = check(summary)
    if not problems:
        return 0
    reason = (
        f"[calendar-title-guard] 個人カレンダーの件名「{summary}」はルール違反（{' / '.join(problems)}）。\n"
        "件名は英語で短く、絵文字なし。型: `Dinner at <店名>`・`Visit <場所>`・`Travel to <行き先> (Uber)`・"
        "`Stay at <ホテル>`・`Check out at <ホテル>`・`Gym at <場所>`・`<ツアー名> Tour (<予約サイト>)`・`Busy (<理由>)`。\n"
        "予約番号・注意・日本語の補足は description に書く。店名・地名は英語表記（カタカナにしない）。\n"
        "（me/docs/calendar-event-title-style.md）"
    )
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
