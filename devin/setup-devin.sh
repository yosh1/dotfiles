#!/bin/bash
# Devin CLI の設定を Claude Code に揃える（~/.config/devin/config.json に config.base.json をかぶせる。org_id・Orca の hooks などはそのまま）。
# ルール（CLAUDE.md）・スキル（.claude/skills）・MCP（~/.claude.json）は Devin が Claude の設定をそのまま読むので、ここでは権限だけを持つ。
set -euo pipefail
DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
CFG="$HOME/.config/devin/config.json"
mkdir -p "$(dirname "$CFG")"; [ -f "$CFG" ] || echo '{}' > "$CFG"
cp "$CFG" "$CFG.bak-$(date +%Y%m%d%H%M%S)"
python3 - "$CFG" "$DIR/config.base.json" <<'PY'
import json, os, sys
cfg, base = sys.argv[1], sys.argv[2]
c = json.load(open(cfg)); b = json.load(open(base))
c["permission_mode"] = b["permission_mode"]
c["permissions"] = b["permissions"]
# hook: Claude Code と同じ guard（段階 0 の deny・ゲート緩和のコミット止め）。2026-12-15
# Devin はシェルを tool_name "exec" で渡す（cwd は渡さないので hook のカレントで判定する）
root = os.path.dirname(os.path.dirname(os.path.abspath(base)))
pre = c.setdefault("hooks", {}).setdefault("PreToolUse", [])
# freeze はファイル編集（write・edit）と exec（set/clear の記録）を見る。2026-12-16
for script, matcher in (("guard-autonomy.py", "exec"), ("guard-gate-edit.py", "exec"),
                        ("guard-freeze.py", "^(exec|write|edit|multi_edit)$")):
    cmd = f'python3 "{root}/claude/bin/{script}"'
    if not any(h.get("command") == cmd for g in pre for h in g.get("hooks", [])):
        pre.append({"matcher": matcher, "hooks": [{"type": "command", "command": cmd, "timeout": 15}]})
json.dump(c, open(cfg, "w"), ensure_ascii=False, indent=2)
PY
chmod 600 "$CFG"
# 自分のリポジトリ（作業場の直下）を信頼済みにする。-p（非対話）は信頼済みのフォルダでしか動かないため
python3 - <<'PY'
import json, os
f = os.path.expanduser("~/.local/share/devin/cli/trusted_workspaces.json")
os.makedirs(os.path.dirname(f), exist_ok=True)
d = json.load(open(f)) if os.path.exists(f) else {}
paths = d.setdefault("trusted_paths", [])
root = os.path.expanduser("~/Documents/github")
for name in ["me", "dotfiles", "preferred-inc", "aiosoken", "macbee", "q2a", "q2a-inc", "newcreator-org", "v4w-llc", "preferred-agency"]:
    p = os.path.join(root, name)
    if os.path.isdir(p) and p not in paths:
        paths.append(p)
json.dump(d, open(f, "w"), indent=2)
PY
# Dew はアンインストールした（2026-12-10）。設定も消す
command -v devin >/dev/null && devin mcp remove --scope user dew >/dev/null 2>&1 || true
echo "devin: configured"
