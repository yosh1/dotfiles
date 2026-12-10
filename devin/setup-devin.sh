#!/bin/bash
# Devin CLI の設定を Claude Code に揃える（~/.config/devin/config.json に config.base.json をかぶせる。org_id・Orca の hooks などはそのまま）。
# ルール（CLAUDE.md）・スキル（.claude/skills）・MCP（~/.claude.json）は Devin が Claude の設定をそのまま読むので、ここでは権限だけを持つ。
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
CFG="$HOME/.config/devin/config.json"
mkdir -p "$(dirname "$CFG")"; [ -f "$CFG" ] || echo '{}' > "$CFG"
cp "$CFG" "$CFG.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$CFG" "$DIR/config.base.json" <<'PY'
import json, sys
cfg, base = sys.argv[1], sys.argv[2]
c = json.load(open(cfg)); b = json.load(open(base))
c["permission_mode"] = b["permission_mode"]
c["permissions"] = b["permissions"]
json.dump(c, open(cfg, "w"), ensure_ascii=False, indent=2)
PY
chmod 600 "$CFG"
# Dew は使わない（2026-12-10）。消さずに止めるだけ
command -v devin >/dev/null && devin mcp disable --scope user dew >/dev/null 2>&1 || true
echo "devin: configured"
