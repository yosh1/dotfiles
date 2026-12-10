#!/bin/bash
# Codex CLI を Claude Code・Devin とそろえる（2026-12-10）。何度流してもよい。
# - 共通ルール: ~/.codex/AGENTS.md → dotfiles/claude/CLAUDE.md（Claude・Devin と同じ1つのファイル）
# - 各リポジトリの CLAUDE.md も読む（project_doc_fallback_filenames）
# - MCP: Playwright・op-login を足し、Dew を止める（消さない）
set -euo pipefail
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
CX="$HOME/.codex"; CFG="$CX/config.toml"
mkdir -p "$CX"; [ -f "$CFG" ] || : > "$CFG"
TS=$(date +%Y%m%d%H%M%S)
cp "$CFG" "$CFG.bak-$TS"

if [ -e "$CX/AGENTS.md" ] && [ ! -L "$CX/AGENTS.md" ]; then mv "$CX/AGENTS.md" "$CX/AGENTS.md.bak-$TS"; fi
ln -sfn "$ROOT/claude/CLAUDE.md" "$CX/AGENTS.md"

python3 - "$CFG" "$ROOT" <<'PY'
import os, re, sys
cfg, root = sys.argv[1], sys.argv[2]
s = open(cfg).read()
op = f"{root}/claude/op-agent"
# トップレベルのキーは最初の表より前に置く
if not re.search(r"(?m)^project_doc_fallback_filenames\s*=", s):
    m = re.search(r"(?m)^\[", s)
    line = 'project_doc_fallback_filenames = ["CLAUDE.md"]\n'
    s = s[:m.start()] + line + "\n" + s[m.start():] if m else s + line
def table(name, body):
    global s
    if re.search(rf"(?m)^\[mcp_servers\.{re.escape(name)}\]", s): return
    s = s.rstrip("\n") + f"\n\n[mcp_servers.{name}]\n{body}\n"
table("playwright", f'command = "{op}/playwright-mcp.sh"\ntool_timeout_sec = 600\ndefault_tools_approval_mode = "approve"')
table("op-login", f'command = "node"\nargs = ["{op}/op-login-mcp.mjs"]\ntool_timeout_sec = 120\ndefault_tools_approval_mode = "approve"')
# メール・Slack・カレンダーの横断検索（認証コードの確認など）。読むだけ承認なし、送信系は Codex からは使わない
mm = os.path.expanduser("~/Documents/github/me/dev/multi-mcp/dist/src/index.js")
if os.path.exists(mm):
    table("multi-mcp", f'command = "node"\nargs = ["{mm}"]\ntool_timeout_sec = 120\ndefault_tools_approval_mode = "approve"\ndisabled_tools = ["mail_send", "mail_draft", "slack_post"]')
# 承認なしで使う（Claude の allow と同じ）。既にある表には足す
for name in ("playwright", "op-login"):
    m = re.search(rf"(?ms)^\[mcp_servers\.{re.escape(name)}\]\n(.*?)(?=^\[|\Z)", s)
    if m and "default_tools_approval_mode" not in m.group(1):
        s = s[:m.end(1)].rstrip("\n") + '\ndefault_tools_approval_mode = "approve"\n\n' + s[m.end(1):]
# Dew は使わない（2026-12-10）
m = re.search(r"(?ms)^\[mcp_servers\.dew\]\n(.*?)(?=^\[|\Z)", s)
if m and not re.search(r"(?m)^enabled\s*=", m.group(1)):
    s = s[:m.end(1)].rstrip("\n") + "\nenabled = false\n\n" + s[m.end(1):]
open(cfg, "w").write(s)
PY
echo "codex: configured"
