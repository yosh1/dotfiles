#!/bin/bash
# Codex CLI を Claude Code・Devin とそろえる（2026-12-10）。何度流してもよい。
# - 共通ルール: ~/.codex/AGENTS.md → dotfiles/claude/CLAUDE.md（Claude・Devin と同じ1つのファイル）
# - 各リポジトリの CLAUDE.md も読む（project_doc_fallback_filenames）
# - MCP: Playwright・op-login を足し、Dew の設定を消す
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
# Dew はアンインストールした（2026-12-10）。表ごと消す
s = re.sub(r"(?ms)^\[mcp_servers\.dew\]\n.*?(?=^\[|\Z)", "", s)
open(cfg, "w").write(s)
PY

# スキル（gstack から移植したものなど）: Codex は ~/.agents/skills を読む（2026-12-15）
mkdir -p "$HOME/.agents/skills"
for d in "$ROOT"/claude/skills/*/; do
  name=$(basename "$d")
  if [ -e "$HOME/.agents/skills/$name" ] && [ ! -L "$HOME/.agents/skills/$name" ]; then
    echo "skip skill $name（既存）"
  else
    ln -sfn "${d%/}" "$HOME/.agents/skills/$name"
  fi
done

# hook: Claude Code と互換の PreToolUse（Bash）。段階 0 の deny とゲート緩和のコミット止め（2026-12-15）
# 既存の hook の番号（信頼済みハッシュの鍵）を変えないよう、PreToolUse の末尾に足す。
# 足した hook は Codex の /hooks で「信頼」するまで動かない。
python3 - "$CX/hooks.json" "$ROOT" <<'PY'
import json, os, sys
path, root = sys.argv[1], sys.argv[2]
d = json.load(open(path)) if os.path.exists(path) else {"hooks": {}}
pre = d.setdefault("hooks", {}).setdefault("PreToolUse", [])
# freeze は apply_patch（ファイル編集）と Bash（set/clear の記録）の両方を見る
for script, matcher in (("guard-autonomy.py", "Bash"), ("guard-gate-edit.py", "Bash"),
                        ("guard-freeze.py", "^(apply_patch|Bash)$")):
    cmd = f'python3 "{root}/claude/bin/{script}"'
    if not any(h.get("command") == cmd for g in pre for h in g.get("hooks", [])):
        pre.append({"matcher": matcher, "hooks": [{"type": "command", "command": cmd, "timeout": 15}]})
json.dump(d, open(path, "w"), indent=2, ensure_ascii=False)
PY
echo "codex: configured"
