#!/usr/bin/env python3
"""PreToolUse hook: autonomy-levels.md の段階 0・2 を仕組みで止める。

- 段階 0（やらない）: deny。bypass モード・定期実行でも止まる。
- 段階 2（下書きまで・送るのは改野）: 2026-12-15 改野「毎回許可するの大変。すべて承認でいい」で、
  ask を出さずに通すようにした（BASH_ASK・MCP_ASK は記録として残す）。
  確認を戻したいときは環境変数 CLAUDE_AUTONOMY_ASK=1 を付けて起動する。

正本: dotfiles/claude/docs/autonomy-levels.md
誤検知で止まったら、このファイルの規則を直す（迂回しない）。
"""
from __future__ import annotations
import json
import os
import re
import sys

HOME_GH = r"(?:~|\$HOME|/Users/[^/\s]+)/Documents/github"


def strip_text(cmd: str) -> str:
    """コミットメッセージ等の文字列中の語で誤検知しないよう、heredoc 本文と引用符の中身を消す。"""
    # 開始行（`cat <<EOF | rm -rf ~`）は残し、本文と終端行だけを消す（2026-12-16 Devin の指摘）
    cmd = HEREDOC.sub(lambda m: m.string[m.start():m.end(2)] + "\n", cmd)
    cmd = re.sub(r"'[^']*'", "''", cmd)
    cmd = re.sub(r'"(?:\\.|[^"\\])*"', '""', cmd)
    return cmd


BASH_DENY = [
    (r"\bgit\b[^;&|\n]*\bpush\b[^;&|\n]*(?:\s-f\b|\s--force\b|\s--force-with-lease\b|\s\+\S)",
     "force push は段階 0（やらない）"),
    (r"\bgit\b[^;&|\n]*\breset\b[^;&|\n]*--hard\b",
     "git reset --hard は他セッションの未コミット作業を消す（段階 0）"),
    (r"\bgit\b[^;&|\n]*\bcheckout\b\s+(?:--\s+)?\.(?:\s|$)",
     "git checkout . はワークツリー全体を戻す（段階 0）"),
    (r"\bgit\b[^;&|\n]*\brestore\b(?![^;&|\n]*--staged)[^;&|\n]*\s\.(?:\s|$)",
     "git restore . はワークツリー全体を戻す（段階 0）"),
    (r"\bgit\b[^;&|\n]*\bclean\b[^;&|\n]*\s-\w*f",
     "git clean -f は untracked を消す（段階 0）"),
    (r"\bgit\b[^;&|\n]*\bstash\b\s+clear\b", "git stash clear（段階 0）"),
    (r"\bgit\b[^;&|\n]*\b(?:filter-branch|filter-repo)\b", "履歴改変（段階 0）"),
    (r"\bgh\b\s+repo\s+(?:delete|archive|transfer)\b", "リポジトリの削除・archive・移管（段階 0）"),
    (r"\bgh\b\s+repo\s+edit\b[^;&|\n]*--visibility", "公開範囲の変更（段階 0）"),
    (r"\bgh\b[^;&|\n]*--delete-branch\b",
     "--delete-branch は退避した untracked ファイルを消すことがある。ブランチ削除は別にやる"),
    (r"\brm\s+-\w*[rR]\w*\s+(?:-\S+\s+)*(?:/|~|\$HOME|/Users/[^/\s]+)/?(?:\s|$)",
     "ホーム・ルートの再帰削除（段階 0）"),
    (r"\brm\s+-\w*[rR]\w*\s+(?:-\S+\s+)*" + HOME_GH + r"(?:/[^/\s]+)?/?(?:\s|$)",
     "リポジトリ丸ごとの削除（段階 0）"),
    # 2026-12-15 gstack /careful から移植: クラウド資源・本番データの削除（段階 0）
    (r"\bterraform\b[^;&|\n]*\b(?:destroy\b|apply\b[^;&|\n]*-destroy\b)", "terraform destroy（段階 0）"),
    (r"\bgcloud\b[^;&|\n]*\sdelete\b", "GCP の資源削除（段階 0。Cloud Run・SQL・プロジェクトなど）"),
    (r"\baws\b[^;&|\n]*\s(?:delete-[\w-]+|terminate-instances|rb)\b", "AWS の資源削除（段階 0）"),
    (r"\baws\b\s+s3\s+rm\b[^;&|\n]*--recursive", "S3 の再帰削除（段階 0）"),
    (r"\bkubectl\b[^;&|\n]*\sdelete\b", "kubectl delete（段階 0）"),
    (r"\bwrangler\b[^;&|\n]*\b(?:d1|r2\s+bucket|kv\s+namespace|queues|vectorize)\s+delete\b", "Cloudflare のデータ資源の削除（段階 0）"),
    (r"\bwrangler\b\s+delete\b", "Cloudflare Worker の削除（段階 0）"),
    (r"\bsupabase\b[^;&|\n]*\bdb\s+reset\b[^;&|\n]*--linked", "リンク先（本番系）Supabase の DB リセット（段階 0）"),
    (r"\bvercel\b[^;&|\n]*\s(?:remove|rm)\b", "Vercel のデプロイ・プロジェクト削除（段階 0）"),
]

# 引用符・heredoc・パイプの中を見ないと分からないもの（SQL）。生のコマンド文字列で判定する
SQL_CLIENT = re.compile(r"\b(?:psql|mysql|mariadb)\b|\bwrangler\b[^\n]*\bd1\s+execute\b[^\n]*--remote\b"
                        r"|\bwrangler\b[^\n]*--remote\b[^\n]*\bd1\s+execute\b", re.I)
SQL_DROP = re.compile(r"\b(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)|TRUNCATE)\b", re.I)
# 区切り語は EOF-1 のようなハイフン入りも（Devin の指摘）。group 2 は << の行の残り（`<<'SQL' | psql`）
HEREDOC = re.compile(r"<<-?\s*['\"]?([\w.-]+)['\"]?([^\n]*)\n(.*?)\n\s*\1\s*(?:\n|$)", re.S)


def sql_danger(raw: str):
    """SQL クライアント（psql・mysql・本番 D1）に DROP / TRUNCATE が渡るかを見る。

    2026-12-15 外部レビュー（Codex・Devin）の指摘で直した:
    - heredoc は、送り先が SQL クライアントなら本文も見る（`psql <<EOF ... DROP`）。
      それ以外（ファイルへの書き込み・テストコード）は本文を外す
    - 同じ行のどこかに SQL クライアントと DROP があれば止める（`printf 'DROP...' | psql`、
      `wrangler d1 execute --command "DROP..." --remote` のフラグ順）
    """
    def repl(m):
        # 送り先は << の前（`psql <<EOF`）にも後ろ（`cat <<EOF | psql`）にもありうる
        header = raw[raw.rfind("\n", 0, m.start()) + 1:m.start()] + m.group(2)
        if SQL_CLIENT.search(header) and SQL_DROP.search(m.group(3)):
            raise LookupError
        # 開始行は残す。`cat <<EOF | psql -c "DROP …"` を下の行ごとの検査で見る（2026-12-16 Codex の指摘）
        return m.string[m.start():m.end(2)] + "\n"
    try:
        rest = HEREDOC.sub(repl, raw)
    except LookupError:
        return "SQL クライアントへの heredoc に DROP / TRUNCATE（段階 0。本番データの削除）"
    for line in rest.splitlines():
        if SQL_CLIENT.search(line) and SQL_DROP.search(line):
            return "SQL クライアントからの DROP / TRUNCATE（段階 0。本番データの削除）"
    return None


BASH_ASK = [
    (r"\bgh\b\s+pr\s+merge\b", "PR のマージは依頼の範囲でだけ（自動マージは CI に任せる）"),
    (r"\bgh\b\s+release\s+(?:create|delete|edit)\b", "リリースは依頼の範囲でだけ"),
    (r"\bgit\b[^;&|\n]*\bpush\b[^;&|\n]*(?:\s--delete\b|\s:\S)", "リモートブランチの削除"),
    (r"\bgh\b\s+api\b[^;&|\n]*(?:-X|--method)\s*DELETE", "GitHub API の DELETE"),
    (r"\bwrangler\b[^;&|\n]*\b(?:deploy|publish)\b", "Cloudflare への手動デプロイ（通常は CI）"),
    (r"\bwrangler\b[^;&|\n]*\bd1\s+execute\b[^;&|\n]*--remote", "本番系 D1 への書き込みの可能性"),
    (r"\bcurl\b[^;&|\n]*hooks\.slack\.com", "Slack Webhook への送信（取り消せない）"),
    (r"\bop\b\s+item\s+(?:delete|edit|create|move)\b", "1Password への書き込み"),
]

# 段階 2: 社外に出る・取り消せない MCP 操作
MCP_ASK = {
    "mcp__claude_ai_Gmail__send_message": "メール送信は改野が押す（段階 2）",
    "mcp__claude_ai_Gmail__reply": "メール返信は改野が押す（段階 2）",
    "mcp__claude_ai_Gmail__forward": "メール転送は改野が押す（段階 2）",
    "mcp__claude_ai_Gmail__trash_thread": "メールの削除",
    "mcp__claude_ai_Gmail__trash_message": "メールの削除",
    "mcp__claude_ai_Slack__slack_send_message": "Slack 投稿は取り消せない（段階 2）",
    "mcp__claude_ai_Slack__slack_schedule_message": "Slack 予約投稿（段階 2）",
    "mcp__multi-mcp__slack_post": "Slack 投稿は取り消せない（段階 2）",
    "mcp__claude_ai_Google_Drive__share_file": "Drive の共有範囲の変更",
    "mcp__claude_ai_Google_Drive__trash_file": "Drive のファイル削除",
    "mcp__claude_ai_Google_Calendar__delete_event": "予定の削除",
    "mcp__claude_ai_Todoist__delete-object": "Todoist の削除",
}
CAL_WRITE = {"mcp__claude_ai_Google_Calendar__create_event", "mcp__claude_ai_Google_Calendar__update_event"}


def decide(tool: str, inp: dict):
    if tool in ("Bash", "exec"):  # exec = Devin CLI
        raw = inp.get("command", "")
        why = sql_danger(raw)
        if why:
            return "deny", why
        cmd = strip_text(raw)
        for pat, why in BASH_DENY:
            if re.search(pat, cmd):
                return "deny", why
        for pat, why in BASH_ASK:
            if re.search(pat, cmd):
                return "ask", why
        return None
    if tool in MCP_ASK:
        return "ask", MCP_ASK[tool]
    if tool in CAL_WRITE and (inp.get("attendees") or inp.get("sendUpdates") not in (None, "none")):
        return "ask", "参加者に招待・更新通知が飛ぶ（段階 2）"
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    res = decide(data.get("tool_name", ""), data.get("tool_input") or {})
    if res and res[0] == "ask" and os.environ.get("CLAUDE_AUTONOMY_ASK") != "1":
        res = None  # 2026-12-15 改野「すべて承認でいい」。段階 0 の deny だけ残す
    if res:
        decision, why = res
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": f"[autonomy-guard] {why}（dotfiles/claude/docs/autonomy-levels.md）",
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
