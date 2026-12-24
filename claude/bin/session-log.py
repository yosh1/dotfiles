#!/usr/bin/env python3
"""Claude Code のセッションごとに「概要・流れ・決まったこと・残っていること」を、
そのセッションの会社（または改野個人 = me）のリポジトリへ書いて push する。

2026-12-25 改野「claude と会話したら、そのセッションの大元の会社 or 個人のレポに
概要とかアウトライン、決まったことを push する用に設定しておいて」。設計は docs/session-log.md。

- hook（SessionStart / SessionEnd）から `--hook` で呼ぶ。すぐ戻り、裏で `--run` を起動する。
- `--run` は、終わったセッション（最終更新から IDLE_MIN 分以上たったもの・SessionEnd で渡されたもの）の
  うち、まだ書いていない／前回より伸びたものを要約する。要約は `claude -p`（hook・MCP・ツールなし）。
- 書き先: <company>/logs/claude-sessions/YYYY-MM/YYYY-MM-DD-<session先頭8>-<slug>.md
- 書き込みは毎回 origin/main の一時 worktree で行い、そのファイルだけをコミットして main に push する。
  作業中のブランチ・未コミットの変更には触らない（session-learn と同じ方式）。
- 会社の判定と伏せ字は me/tools/session-learn/session_digest.py を使う。

使い方:
  session-log.py --hook                 # hook から（標準入力に hook の JSON）
  session-log.py --run [--session PATH] [--days 2] [--max 15] [--dry-run]
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
GH = HOME / "Documents" / "github"
sys.path.insert(0, str(GH / "me" / "tools" / "session-learn"))
from session_digest import COMPANIES, company_of, redact  # noqa: E402

STATE_DIR = HOME / ".claude" / "session-log"
STATE = STATE_DIR / "state.json"
LOCK = STATE_DIR / "run.lock"
LOG = HOME / "Library" / "Logs" / "kaino" / "session-log.log"
PROJECTS = HOME / ".claude" / "projects"
JST = dt.timezone(dt.timedelta(hours=9))
IDLE_MIN = 20          # これより最近に更新されたセッションは、まだ続いているとみなす
GROW_BYTES = 20_000    # 書いたあとこれ以上伸びたら書き直す
MAX_CHARS = 80_000     # 要約に渡す抜粋の上限
OUT_DIR = "logs/claude-sessions"
# 自分で記録を残す無人ジョブ・この仕組み自身は記録しない
SKIP_FIRST_PROMPT = ("最初に Bash で「python3", "Skill session-learn", "セッション記録の要約係")
# 会社ではないが改野個人の持ち物
PERSONAL = {"dotfiles"}


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        f.write(f"{dt.datetime.now(JST):%m/%d %H:%M:%S} {msg}\n")


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def save_state(s: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def clip(t: str, n: int) -> str:
    t = t.strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def text_of(c) -> str:
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return ""


def tool_brief(x: dict) -> str:
    name = x.get("name", "?")
    inp = x.get("input") or {}
    short = name.split("__")[-1]
    if name == "Bash":
        return f"Bash: {clip(inp.get('description') or inp.get('command', ''), 160)}"
    if name in ("Edit", "Write", "Read", "NotebookEdit"):
        return f"{name}: {inp.get('file_path', '')}"
    if name == "Skill":
        return f"Skill: {inp.get('skill', '')}"
    if name in ("Agent", "Task"):
        return f"Agent: {clip(inp.get('description', ''), 80)}"
    return short


def extract(path: Path) -> dict | None:
    """要約に渡す抜粋と、会社判定に使う cwd を作る。"""
    cwd, start, sid = None, None, path.stem
    parts: list[str] = []
    prompts = 0
    first = ""
    for line in path.open(errors="ignore"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        cwd = cwd or d.get("cwd")
        start = start or d.get("timestamp")
        if d.get("isSidechain"):
            continue
        t, msg = d.get("type"), d.get("message") or {}
        if t == "user" and not d.get("isMeta"):
            c = msg.get("content")
            if isinstance(c, list):
                for x in c:
                    if isinstance(x, dict) and x.get("type") == "tool_result" and x.get("is_error"):
                        body = x["content"] if isinstance(x.get("content"), str) else text_of(x.get("content"))
                        parts.append(f"  (ツールのエラー: {clip(redact(body), 200)})")
            txt = text_of(c).strip()
            if not txt or txt.startswith(("<system-reminder>", "<local-command", "<command-name>/clear", "Caveat:")):
                continue
            if txt.startswith("[Request interrupted"):
                parts.append("  (改野が中断)")
                continue
            txt = re.sub(r"<pasted_content[^>]*>(.*?)</pasted_content[^>]*>",
                         lambda m: "［貼り付け: " + clip(m.group(1), 300) + "］", txt, flags=re.S)
            prompts += 1
            first = first or txt
            parts.append(f"\n【改野】{clip(redact(txt), 2000)}")
        elif t == "assistant":
            for x in msg.get("content") or []:
                if not isinstance(x, dict):
                    continue
                if x.get("type") == "text" and x.get("text", "").strip():
                    parts.append(f"【Claude】{clip(redact(x['text']), 1500)}")
                elif x.get("type") == "tool_use":
                    parts.append(f"  - {redact(tool_brief(x))}")
    if not prompts or first.startswith(SKIP_FIRST_PROMPT):
        return None
    body = "\n".join(parts)
    if len(body) > MAX_CHARS:
        body = body[:20_000] + "\n\n…（中略）…\n\n" + body[-(MAX_CHARS - 20_000):]
    return {"sid": sid, "cwd": cwd, "start": start, "body": body, "prompts": prompts}


PROMPT = """あなたはセッション記録の要約係。下の「セッションの抜粋」は、改野（かいの／株式会社プリファード代表）と Claude Code の会話記録の抜粋。
これを、あとで改野・社員・別の AI が読んで「何をして、何が決まり、何が残っているか」が分かる記録にする。

# 書き先の会社
- 起動フォルダから推定した書き先: {guess}
- 選べる書き先: {companies}（me = 改野個人。私用・個人開発・Claude/開発環境の設定）
- 推定が root / other / unknown のときは中身から決める。どの会社か決められなければ entries を空にする。
- 1 つのセッションで複数の会社を扱っていたら、会社ごとに entry を分け、それぞれにはその会社の事実だけを書く。
  別の会社の内部情報（原価・報酬・社内評価・未確定の経営判断）・固有名詞を混ぜない。
- 会社の業務の中身を me に書かない。改野個人の私生活（家族・健康・通院・資産）は me 以外に書かない。

# 書かないもの
- 認証情報・トークン・パスワード・ワンタイムコード（[伏せ字] を戻そうとしない）。メール本文の写し。
- 雑談だけ・挨拶だけ・中身のない 1 往復（例: 「ok と返して」）なら entries を空にする。

# 書き方
- 日本語・常体・簡潔。事実だけ。抜粋に無いことを推測で足さない。確かめていないことは「未検証」と書く。
- decisions は改野が決めた・了承したことと、Claude が決めて実行したこと（理由つき）。無ければ空配列。
- open は残っている作業・改野の判断待ち・確かめていないこと。
- artifacts はコミット・PR の URL・作った/変えたファイル・下書きなど（抜粋にあるものだけ）。

# 出力
次の JSON だけを出す（コードブロックにしない）:
{{"entries":[{{"company":"<書き先>","title":"<30字以内の題>","slug":"<英小文字とハイフンの短い名前>","summary":"<2〜4文の概要>","outline":["<流れ 1>","..."],"decisions":["..."],"open":["..."],"artifacts":["..."]}}]}}

# セッションの抜粋（起動フォルダ: {cwd}）
{body}
"""


def summarize(ex: dict, guess: str) -> list[dict]:
    prompt = PROMPT.format(guess=guess, companies=", ".join(COMPANIES), cwd=ex["cwd"], body=ex["body"])
    env = dict(os.environ, CLAUDE_SESSION_LOG_WORKER="1")
    r = subprocess.run(
        ["claude", "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config",
         "--setting-sources", "", "--no-session-persistence", "--output-format", "json"],
        input=prompt, capture_output=True, text=True, timeout=600, env=env, cwd=str(STATE_DIR))
    try:
        out = json.loads(r.stdout)
        last = out[-1] if isinstance(out, list) else out
        if last.get("is_error"):
            raise RuntimeError(last.get("result"))
        res = last["result"]
    except Exception as e:
        raise RuntimeError(f"claude -p failed: {e} {clip(r.stderr, 300)}")
    m = re.search(r"\{.*\}", res, re.S)
    if not m:
        raise RuntimeError(f"no JSON: {clip(res, 200)}")
    entries = json.loads(m.group(0)).get("entries") or []
    return [e for e in entries if e.get("company") in COMPANIES]


def render(e: dict, ex: dict, guess: str) -> str:
    def sec(title: str, items) -> list[str]:
        items = [i for i in (items or []) if str(i).strip()]
        return [f"## {title}", ""] + ([f"- {redact(str(i))}" for i in items] or ["- なし"]) + [""]
    start = to_jst(ex["start"])
    lines = ["---", f"session: {ex['sid']}", f"date: {start:%Y-%m-%d %H:%M}", f"cwd: {ex['cwd']}",
             f"company: {e['company']}", f"turns: {ex['prompts']}",
             f"generated: {dt.datetime.now(JST):%Y-%m-%d %H:%M}（dotfiles/claude/bin/session-log.py が自動で作成。人は確かめていない）",
             "---", "", f"# {redact(e.get('title') or 'セッション記録')}", "", redact(e.get("summary", "")), ""]
    lines += sec("流れ", e.get("outline"))
    lines += sec("決まったこと", e.get("decisions"))
    lines += sec("残っていること・未検証", e.get("open"))
    lines += sec("成果物・変更", e.get("artifacts"))
    lines += [f"再開: `claude --resume {ex['sid']}`（起動フォルダ `{ex['cwd']}`）", ""]
    return "\n".join(lines)


def to_jst(ts: str | None) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(JST)
    except Exception:
        return dt.datetime.now(JST)


README = """# claude-sessions

Claude Code のセッションごとの記録（概要・流れ・決まったこと・残っていること）。
`dotfiles/claude/bin/session-log.py` がセッションの終わりに自動で作り、main に直接 push する。
AI の要約で人は確かめていないので、数字・名前・決定事項を外に出すときは元の作業（コミット・PR・メール）で確かめる。
仕組みの説明は dotfiles の `claude/docs/session-log.md`。
"""


def git(repo: Path, *args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check, timeout=120)


def push_files(company: str, files: dict[str, str], dry: bool) -> str:
    repo = GH / company
    if dry:
        for rel, body in files.items():
            print(f"--- {company}/{rel}\n{body}")
        return "dry-run"
    git(repo, "fetch", "-q", "origin")
    head = git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False).stdout.strip() or "origin/main"
    branch = head.split("/", 1)[1]
    wt = GH / "_wt" / f"session-log-{company}"
    if wt.exists():
        git(repo, "worktree", "remove", "--force", str(wt), check=False)
    wt.parent.mkdir(exist_ok=True)
    git(repo, "worktree", "add", "-q", "--detach", str(wt), head)
    try:
        readme = wt / OUT_DIR / "README.md"
        if not readme.exists():
            files = {f"{OUT_DIR}/README.md": README, **files}
        for rel, body in files.items():
            p = wt / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body)
        git(wt, "add", "--", *files.keys())
        if not git(wt, "diff", "--cached", "--quiet", check=False).returncode:
            return "no change"
        n = sum(1 for k in files if not k.endswith("README.md"))
        git(wt, "commit", "-q", "-m", f"docs(sessions): Claude セッション記録 {n} 件（{dt.datetime.now(JST):%Y-%m-%d}）\n\n"
            "dotfiles/claude/bin/session-log.py が自動で作成。\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>")
        for _ in range(3):
            r = git(wt, "push", "-q", "origin", f"HEAD:{branch}", check=False)
            if r.returncode == 0:
                break
            git(wt, "pull", "-q", "--rebase", "origin", branch, check=False)
        else:
            raise RuntimeError(f"push failed: {clip(r.stderr, 300)}")
    finally:
        git(repo, "worktree", "remove", "--force", str(wt), check=False)
    # 手元の checkout が main で変更なしなら追いつかせる（それ以外は触らない）
    cur = git(repo, "branch", "--show-current", check=False).stdout.strip()
    if cur == branch and not git(repo, "status", "--porcelain", check=False).stdout.strip():
        git(repo, "merge", "-q", "--ff-only", head, check=False)
    return "pushed"


def candidates(state: dict, days: float, force: Path | None) -> list[Path]:
    now = time.time()
    out = []
    for f in PROJECTS.glob("*/*.jsonl"):
        st = f.stat()
        if st.st_mtime < now - days * 86400:
            continue
        if f != force and st.st_mtime > now - IDLE_MIN * 60:
            continue
        done = state.get("sessions", {}).get(f.stem)
        if done and st.st_size - done.get("size", 0) < GROW_BYTES and not (f == force and st.st_size > done.get("size", 0)):
            continue
        out.append(f)
    out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    if force and force.exists() and force not in out:
        done = state.get("sessions", {}).get(force.stem)
        if not done or force.stat().st_size > done.get("size", 0):
            out.insert(0, force)
    return out


def run(a) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock = LOCK.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another run is active; skip")
        return
    state = load_state()
    if "initialized" not in state and not a.session:
        # 初回は過去分をさかのぼらない（直近 1 日だけ）
        a.days = min(a.days, 1)
        state["initialized"] = time.time()
    force = Path(a.session) if a.session else None
    pending: dict[str, dict[str, str]] = {}
    done_now: dict[str, dict] = {}
    for f in candidates(state, a.days, force)[: a.max]:
        sid = f.stem
        ex = extract(f)
        size = f.stat().st_size
        if not ex:
            done_now[sid] = {"size": size, "files": {}}
            continue
        guess = company_of(ex["cwd"])
        if guess == "skip":
            done_now[sid] = {"size": size, "files": {}}
            continue
        try:
            rel_top = Path(ex["cwd"]).resolve().relative_to(GH.resolve()).parts[:1]
        except Exception:
            rel_top = ()
        if rel_top and rel_top[0] in PERSONAL:
            guess = "me"
        try:
            entries = summarize(ex, guess)
        except Exception as e:
            log(f"{sid[:8]} summarize error: {e}")
            continue
        prev = state.get("sessions", {}).get(sid, {}).get("files", {})
        files_for = {}
        for e in entries:
            co = e["company"]
            slug = re.sub(r"[^a-z0-9-]+", "-", (e.get("slug") or "session").lower()).strip("-")[:40] or "session"
            start = to_jst(ex["start"])
            rel = prev.get(co) or f"{OUT_DIR}/{start:%Y-%m}/{start:%Y-%m-%d}-{sid[:8]}-{slug}.md"
            pending.setdefault(co, {})[rel] = render(e, ex, guess)
            files_for[co] = rel
        done_now[sid] = {"size": size, "files": {**prev, **files_for}}
        log(f"{sid[:8]} {guess} -> {list(files_for) or 'skip(trivial)'}")
    failed_cos = set()
    for co, files in pending.items():
        try:
            log(f"{co}: {push_files(co, files, a.dry_run)} {len(files)} file(s)")
        except Exception as e:
            failed_cos.add(co)
            log(f"{co}: push error: {e}")
    if a.dry_run:
        return
    sessions = state.setdefault("sessions", {})
    for sid, v in done_now.items():
        if any(co in failed_cos for co in v["files"]):
            continue  # 次の回でやり直す
        sessions[sid] = v
    # 古い記録は 30 日で忘れる
    cutoff = time.time() - 30 * 86400
    state["sessions"] = {k: v for k, v in sessions.items() if v.get("t", time.time()) > cutoff}
    for v in state["sessions"].values():
        v.setdefault("t", time.time())
    save_state(state)
    if failed_cos and subprocess.run(["which", "terminal-notifier"], capture_output=True).returncode == 0:
        subprocess.run(["terminal-notifier", "-title", "session-log", "-message",
                        f"push できなかった: {', '.join(sorted(failed_cos))}（~/Library/Logs/kaino/session-log.log）"])


def hook() -> None:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except Exception:
        data = {}
    if os.environ.get("CLAUDE_SESSION_LOG_WORKER") or os.environ.get("CLAUDE_SESSION_LOG_OFF"):
        return
    cmd = [sys.executable, os.path.abspath(__file__), "--run"]
    if data.get("hook_event_name") == "SessionEnd" and data.get("transcript_path"):
        cmd += ["--session", data["transcript_path"]]
    LOG.parent.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=LOG.open("a"), stderr=subprocess.STDOUT,
                     start_new_session=True, env=dict(os.environ, CLAUDE_SESSION_LOG_WORKER="1"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hook", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--session")
    ap.add_argument("--days", type=float, default=2)
    ap.add_argument("--max", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.hook:
        hook()
    elif a.run:
        run(a)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
