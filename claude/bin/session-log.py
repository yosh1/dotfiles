#!/usr/bin/env python3
"""Claude Code のセッションから、決まったこと・案件の状態・参照先を「1 ファイル 1 事実」のメモリにして、
そのセッションの会社（または改野個人 = me）のリポジトリの memory/ に書いて push する。

2026-12-25 改野「claude と会話したら、そのセッションの大元の会社 or 個人のレポに概要とかアウトライン、
決まったことを push する用に設定しておいて」→ 同日「memory/ の粒度にしたい」。設計は docs/session-log.md。

- 形式は Claude Code の内蔵メモリと同じ: frontmatter（name / description / metadata.type）＋本文。
  索引は memory/MEMORY.md（スクリプトが frontmatter から作り直す）。
- 種類は user（改野個人について。me だけ）・project（案件の状態・決定・期限）・reference（置き場所・URL・ID）。
  AI の動き方の教訓（feedback）は Skill session-learn が docs/lessons/ に書くので、ここでは書かない。
- hook（SessionStart / SessionEnd）から `--hook` で呼ぶ。すぐ戻り、裏で `--run` を起動する。
- 要約係は `claude -p`（sonnet・hook・MCP・ツールなし）。既存のメモリを見せて、重複は作らず更新・追記させる。
- 書き込みは origin/main の一時 worktree で行い、memory/ だけをコミットして main に push する。
- 会社の判定と伏せ字は me/tools/session-learn/session_digest.py を使う。

使い方:
  session-log.py --hook                 # hook から（標準入力に hook の JSON）
  session-log.py --run [--session PATH] [--days 2] [--max 15] [--dry-run]
  session-log.py --migrate COMPANY [--dry-run]   # logs/claude-sessions/ の記録をメモリに移して消す（1 回だけ）
止める: ~/.claude/session-log/PAUSE を置く、または CLAUDE_SESSION_LOG_OFF=1。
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
PAUSE = STATE_DIR / "PAUSE"
LOG = HOME / "Library" / "Logs" / "kaino" / "session-log.log"
PROJECTS = HOME / ".claude" / "projects"
JST = dt.timezone(dt.timedelta(hours=9))
IDLE_MIN = 20          # これより最近に更新されたセッションは、まだ続いているとみなす
GROW_BYTES = 20_000    # 処理したあとこれ以上伸びたら、もう一度読む
MAX_CHARS = 80_000     # 要約に渡す抜粋の上限
MEM_BUDGET = 60_000    # 要約に全文を見せる既存メモリの上限（超えた分は索引だけ見せ、追記しかさせない）
MEM_DIR = "memory"
OLD_DIR = "logs/claude-sessions"
TYPES = ("user", "project", "reference")
# 自分で記録を残す無人ジョブ・この仕組み自身は記録しない
SKIP_FIRST_PROMPT = ("最初に Bash で「python3", "Skill session-learn", "セッション記録の要約係", "メモリ係")
PERSONAL = {"dotfiles"}  # 会社ではないが改野個人の持ち物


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
    if name == "Bash":
        return f"Bash: {clip(inp.get('description') or inp.get('command', ''), 160)}"
    if name in ("Edit", "Write", "Read", "NotebookEdit"):
        return f"{name}: {inp.get('file_path', '')}"
    if name == "Skill":
        return f"Skill: {inp.get('skill', '')}"
    if name in ("Agent", "Task"):
        return f"Agent: {clip(inp.get('description', ''), 80)}"
    return name.split("__")[-1]


def extract(path: Path) -> dict | None:
    """要約に渡す抜粋と、会社判定に使う cwd を作る。"""
    cwd, start = None, None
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
    return {"sid": path.stem, "cwd": cwd, "start": start, "body": body}


def to_jst(ts: str | None) -> dt.datetime:
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(JST)
    except Exception:
        return dt.datetime.now(JST)


# ---------- メモリの読み書き ----------

def parse_mem(text: str) -> dict:
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not m:
        return {"name": "", "description": "", "type": "project", "updated": "", "sessions": [], "body": text}
    fm, body = m.group(1), m.group(2).strip()
    get = lambda k: (re.search(rf"^\s*{k}:\s*(.*)$", fm, re.M) or [None, ""])[1].strip()
    ses = get("sessions").strip("[]")
    return {"name": get("name"), "description": get("description"), "type": get("type") or "project",
            "updated": get("updated"), "sessions": [x.strip() for x in ses.split(",") if x.strip()], "body": body}


def dump_mem(m: dict) -> str:
    return ("---\n"
            f"name: {m['name']}\n"
            f"description: {m['description'].replace(chr(10), ' ')}\n"
            "metadata:\n"
            f"  type: {m['type']}\n"
            f"  updated: {m['updated']}\n"
            f"  sessions: [{', '.join(m['sessions'][-10:])}]\n"
            "---\n\n" + m["body"].strip() + "\n")


def index_md(mems: dict[str, dict]) -> str:
    head = {"project": "案件・決定事項", "reference": "置き場所・参照先", "user": "改野について"}
    out = ["# memory", "",
           "Claude のセッションから自動で作るメモリ（1 ファイル 1 事実）。作業の前に関係しそうなものを読む。",
           "`dotfiles/claude/bin/session-log.py` がセッションの終わりに更新して push する。AI の要約で人は確かめていない。",
           "AI の動き方の教訓は `docs/lessons/`。", ""]
    for t in ("project", "reference", "user"):
        rows = sorted((m for m in mems.values() if m["type"] == t), key=lambda m: m["updated"], reverse=True)
        if rows:
            out += [f"## {head[t]}", ""] + [f"- [{m['name']}]({m['name']}.md) — {m['description']}" for m in rows] + [""]
    return "\n".join(out)


def git(repo: Path, *args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check, timeout=120)


def remote_head(repo: Path) -> str:
    return git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False).stdout.strip() or "origin/main"


def load_mems(company: str) -> dict[str, dict]:
    repo = GH / company
    git(repo, "fetch", "-q", "origin")
    head = remote_head(repo)
    names = git(repo, "ls-tree", "--name-only", f"{head}:{MEM_DIR}", check=False).stdout.split()
    mems = {}
    for n in names:
        if n.endswith(".md") and n != "MEMORY.md":
            m = parse_mem(git(repo, "show", f"{head}:{MEM_DIR}/{n}").stdout)
            m["name"] = n[:-3]
            mems[m["name"]] = m
    return mems


# ---------- 要約係 ----------

PROMPT = """あなたはメモリ係。改野（かいの／株式会社プリファード代表）と Claude Code の会話記録から、
あとで改野・社員・別の AI が作業の前に読む「メモリ」を作る・直す。メモリは 1 ファイル 1 事実。

# メモリの種類
- project: 案件・取り組みの状態、決まったこと（だれが・いつ・なぜ）、期限、残っている判断。日付は絶対日付（YYYY-MM-DD）。
  本文は事実のあとに **Why:**（なぜそうなったか）と **How to apply:**（次に作業する人・AI がどう使うか）を書く。
- reference: どこに何があるか（リポのパス・URL・ID・担当の窓口）。
- user: 改野個人について（好み・役割・私的な予定の扱い）。me にだけ書ける。
- AI の動き方の教訓（「次から AI はこうする」）は別の仕組みが扱うので書かない。

# 粒度
- 1 つのメモリには 1 つの話題だけ。セッションの流れ・作業ログは書かない（「〜を調べた」「〜を作った」は不要）。
  あとで読んで役に立つ結論・状態・決定・場所だけを残す。成果物はパスや URL で示す。
- その場限りのこと（一度きりの確認、すぐ終わった作業）、コードや git の履歴を見れば分かることは書かない。
- 中身のないセッションなら ops を空にする。

# 既存のメモリとの関係（重要）
- まず既存のメモリに同じ話題がないか見る。あれば新しく作らず update（全文を見せたもの）か append（索引だけ見せたもの）にする。
- 状況が変わった・決定が覆ったら、古い記述を残さず update で書き直す（必要なら「YYYY-MM-DD に〜から変更」と 1 行残す）。
- 間違い・もう意味のないものは delete（全文を見せたものだけ）。
- このセッションの前半はすでに反映済みかもしれない。既存メモリにあることを繰り返さない。
- 関係するメモリは本文で [[name]] とつなぐ。

# 書き先の会社
- 起動フォルダから推定した書き先: {guess}
- 選べる書き先: {companies}（me = 改野個人。私用・個人開発・Claude/開発環境の設定）
- 推定が root / other / unknown のときは中身から決める。決められなければ書かない。
- 複数の会社を扱ったセッションは、会社ごとに op を分け、それぞれにはその会社の事実だけを書く。
  別の会社の内部情報（原価・報酬・社内評価・未確定の経営判断）・固有名詞を混ぜない。
- 会社の業務の中身を me に書かない。改野個人の私生活（家族・健康・通院・資産）は me 以外に書かない。

# 書かないもの
- 認証情報・トークン・パスワード・ワンタイムコード（[伏せ字] を戻さない）。メール本文の写し。
- 抜粋に無いことを推測で足さない。確かめていないことは「未検証」と書く。

# 既存のメモリ
{existing}

# 出力
次の JSON だけを出す（コードブロックにしない）。name は英小文字とハイフン（kebab-case・既存を直すときはその name）:
{{"ops":[{{"op":"create|update|append|delete","company":"<書き先>","name":"<kebab-case>","type":"project|reference|user","description":"<1 行。関係あるか判断できる具体さで>","body":"<create/update の本文（Markdown）>","text":"<append で足す 1〜3 行>"}}]}}

# 会話記録の抜粋（起動フォルダ: {cwd}・日付: {date}）
{body}
"""


def existing_block(mems_by_co: dict[str, dict[str, dict]], order: list[str]) -> tuple[str, set]:
    full, budget, out = set(), MEM_BUDGET, []
    for co in order:
        mems = mems_by_co.get(co) or {}
        if not mems:
            out.append(f"## {co}\n（まだない）")
            continue
        out.append(f"## {co}")
        for m in sorted(mems.values(), key=lambda m: m["updated"], reverse=True):
            text = dump_mem(m)
            if len(text) <= budget:
                budget -= len(text)
                full.add((co, m["name"]))
                out.append(f"### {m['name']}（全文）\n{text}")
            else:
                out.append(f"- {m['name']}（{m['type']}・索引だけ）: {m['description']}")
    return "\n".join(out), full


def ask(prompt: str) -> list[dict]:
    env = dict(os.environ, CLAUDE_SESSION_LOG_WORKER="1")
    r = subprocess.run(
        ["claude", "-p", "--model", "sonnet", "--tools", "", "--strict-mcp-config",
         "--setting-sources", "", "--no-session-persistence", "--output-format", "json"],
        input=prompt, capture_output=True, text=True, timeout=900, env=env, cwd=str(STATE_DIR))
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
    return json.loads(m.group(0)).get("ops") or []


def apply_ops(ops: list[dict], mems_by_co: dict, full: set, sid: str, date: str, allowed: set) -> dict[str, set]:
    """ops を手元の dict に当てる。変わった（会社 → name）を返す。delete は値 None。"""
    changed: dict[str, set] = {}
    for o in ops:
        co, op = o.get("company"), o.get("op")
        if co not in allowed:
            continue
        name = re.sub(r"[^a-z0-9-]+", "-", str(o.get("name", "")).lower()).strip("-")[:60]
        if not name or name == "memory":
            continue
        typ = o.get("type") if o.get("type") in TYPES else "project"
        if typ == "user" and co != "me":
            continue
        mems = mems_by_co.setdefault(co, {})
        cur = mems.get(name)
        seen_full = (co, name) in full
        if cur and op == "create":
            op = "update" if seen_full else "append"
        if not cur and op in ("update", "append"):
            op = "create"
        if cur and op in ("update", "delete") and not seen_full:
            op = "append" if op == "update" else None  # 全文を見ていないものは書き換えない
        if op == "delete":
            mems.pop(name, None)
        elif op == "create" or op == "update":
            body = redact(str(o.get("body") or o.get("text") or "")).strip()
            if not body:
                continue
            sessions = (cur or {}).get("sessions", [])
            mems[name] = {"name": name, "description": redact(str(o.get("description") or (cur or {}).get("description", ""))),
                          "type": typ, "updated": date, "sessions": sessions + ([sid] if sid not in sessions else []),
                          "body": body}
            full.add((co, name))
        elif op == "append":
            text = redact(str(o.get("text") or o.get("body") or "")).strip()
            if not text:
                continue
            cur["body"] = cur["body"].rstrip() + f"\n\n**追記 {date}:** {text}"
            cur["updated"] = date
            if sid not in cur["sessions"]:
                cur["sessions"].append(sid)
        else:
            continue
        changed.setdefault(co, set()).add(name)
    return changed


def push_company(company: str, mems: dict[str, dict], names: set, dry: bool, remove_old: bool = False,
                 label: str = "") -> str:
    repo = GH / company
    if dry:
        for n in sorted(names):
            print(f"--- {company}/{MEM_DIR}/{n}.md\n{dump_mem(mems[n]) if n in mems else '(delete)'}")
        return "dry-run"
    head = remote_head(repo)
    branch = head.split("/", 1)[1]
    wt = GH / "_wt" / f"session-log-{company}"
    if wt.exists():
        git(repo, "worktree", "remove", "--force", str(wt), check=False)
    wt.parent.mkdir(exist_ok=True)
    git(repo, "fetch", "-q", "origin")
    git(repo, "worktree", "add", "-q", "--detach", str(wt), head)
    try:
        d = wt / MEM_DIR
        d.mkdir(exist_ok=True)
        for n in names:
            p = d / f"{n}.md"
            if n in mems:
                p.write_text(dump_mem(mems[n]))
            elif p.exists():
                p.unlink()
        (d / "MEMORY.md").write_text(index_md(mems))
        git(wt, "add", "-A", "--", MEM_DIR)
        if remove_old and (wt / OLD_DIR).exists():
            git(wt, "rm", "-rq", "--", OLD_DIR)
        if not git(wt, "diff", "--cached", "--quiet", check=False).returncode:
            return "no change"
        git(wt, "commit", "-q", "-m", f"docs(memory): {label or 'セッションから'} {len(names)} 件（{dt.datetime.now(JST):%Y-%m-%d}）\n\n"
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
    cur = git(repo, "branch", "--show-current", check=False).stdout.strip()
    if cur == branch and not git(repo, "status", "--porcelain", check=False).stdout.strip():
        git(repo, "merge", "-q", "--ff-only", head, check=False)
    return "pushed"


# ---------- 実行 ----------

def candidates(state: dict, days: float, force: Path | None) -> list[Path]:
    now = time.time()
    seen = state.get("sessions", {})
    out = []
    for f in PROJECTS.glob("*/*.jsonl"):
        st = f.stat()
        if st.st_mtime < now - days * 86400 or (f != force and st.st_mtime > now - IDLE_MIN * 60):
            continue
        done = seen.get(f.stem)
        if done and st.st_size - done.get("size", 0) < GROW_BYTES and not (f == force and st.st_size > done.get("size", 0)):
            continue
        out.append(f)
    out.sort(key=lambda p: p.stat().st_mtime)  # 古い順に当てる（あとの決定が上書きする）
    if force and force.exists() and force not in out:
        done = seen.get(force.stem)
        if not done or force.stat().st_size > done.get("size", 0):
            out.append(force)
    return out


def take_lock():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock = LOCK.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return None
    return lock


def run(a) -> None:
    if PAUSE.exists():
        return
    lock = take_lock()
    if not lock:
        log("another run is active; skip")
        return
    state = load_state()
    force = Path(a.session) if a.session else None
    files = candidates(state, a.days, force)
    files = files[-a.max:]
    mems_by_co: dict[str, dict] = {}
    changed: dict[str, set] = {}
    done_now: dict[str, dict] = {}
    for f in files:
        sid, size = f.stem, f.stat().st_size
        ex = extract(f)
        guess = company_of(ex["cwd"]) if ex else "skip"
        if not ex or guess == "skip":
            done_now[sid] = {"size": size, "companies": []}
            continue
        try:
            top = Path(ex["cwd"]).resolve().relative_to(GH.resolve()).parts[:1]
        except Exception:
            top = ()
        if top and top[0] in PERSONAL:
            guess = "me"
        order = [guess] if guess in COMPANIES else []
        # 推定できないときは全社の索引を見せる（全文は予算の範囲で）
        order += [c for c in COMPANIES if c not in order] if guess not in COMPANIES else []
        try:
            for co in order:
                if co not in mems_by_co:
                    mems_by_co[co] = load_mems(co)
            existing, full = existing_block(mems_by_co, order)
            date = f"{to_jst(ex['start']):%Y-%m-%d}"
            ops = ask(PROMPT.format(guess=guess, companies=", ".join(COMPANIES), existing=existing,
                                    cwd=ex["cwd"], date=date, body=ex["body"]))
            allowed = set(COMPANIES) if guess not in COMPANIES else set(COMPANIES)
            ch = apply_ops(ops, mems_by_co, full, sid[:8], dt.datetime.now(JST).strftime("%Y-%m-%d"), allowed)
        except Exception as e:
            log(f"{sid[:8]} error: {e}")
            continue
        for co, names in ch.items():
            changed.setdefault(co, set()).update(names)
        done_now[sid] = {"size": size, "companies": sorted(ch)}
        log(f"{sid[:8]} {guess} -> {', '.join(f'{c}:{len(n)}' for c, n in ch.items()) or 'none'}")
    failed = set()
    for co, names in changed.items():
        try:
            log(f"{co}: {push_company(co, mems_by_co[co], names, a.dry_run)} {len(names)} memory")
        except Exception as e:
            failed.add(co)
            log(f"{co}: push error: {e}")
    if a.dry_run:
        return
    sessions = state.setdefault("sessions", {})
    now = time.time()
    for sid, v in done_now.items():
        if not (set(v["companies"]) & failed):
            sessions[sid] = {**v, "t": now}
    state["sessions"] = {k: v for k, v in sessions.items() if v.get("t", now) > now - 30 * 86400}
    save_state(state)
    if failed:
        subprocess.run(["terminal-notifier", "-title", "session-log", "-message",
                        f"push できなかった: {', '.join(sorted(failed))}（~/Library/Logs/kaino/session-log.log）"],
                       capture_output=True)


def migrate(a) -> None:
    """logs/claude-sessions/ の記録（旧形式）を読み、メモリにまとめ直して、旧記録を消す。"""
    co = a.migrate
    lock = take_lock()
    if not lock:
        sys.exit("another run is active")
    repo = GH / co
    mems = {co: load_mems(co)}
    head = remote_head(repo)
    olds = sorted(n for n in git(repo, "ls-tree", "-r", "--name-only", head, "--", OLD_DIR).stdout.split()
                  if n.endswith(".md") and not n.endswith("README.md"))
    if not olds:
        print("no old logs")
        return
    batches, cur = [], ""
    for n in olds:  # ファイル名が日付順なので古い順
        t = git(repo, "show", f"{head}:{n}").stdout
        if len(cur) + len(t) > 40_000 and cur:
            batches.append(cur)
            cur = ""
        cur += f"\n\n===== {n} =====\n{t}"
    batches.append(cur)
    changed: set = set()
    today = dt.datetime.now(JST).strftime("%Y-%m-%d")
    for i, b in enumerate(batches, 1):
        existing, full = existing_block(mems, [co])
        body = ("（以下は会話そのものではなく、以前の仕組みが作ったセッションごとの記録。古い順。"
                "あとの記録が前の状態を上書きする。すべて書き先は " + co + "）\n" + b)
        ops = ask(PROMPT.format(guess=co, companies=co, existing=existing, cwd=f"{co}（記録の移行）",
                                date=today, body=body))
        ch = apply_ops(ops, mems, full, "migrated", today, {co})
        changed |= ch.get(co, set())
        print(f"batch {i}/{len(batches)}: {len(ch.get(co, set()))} memories", flush=True)
    print(co, push_company(co, mems[co], changed, a.dry_run, remove_old=True, label="セッション記録から移行"),
          len(changed))


def hook() -> None:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except Exception:
        data = {}
    if os.environ.get("CLAUDE_SESSION_LOG_WORKER") or os.environ.get("CLAUDE_SESSION_LOG_OFF") or PAUSE.exists():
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
    ap.add_argument("--migrate", metavar="COMPANY")
    ap.add_argument("--session")
    ap.add_argument("--days", type=float, default=2)
    ap.add_argument("--max", type=int, default=15)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.hook:
        hook()
    elif a.migrate:
        migrate(a)
    elif a.run:
        run(a)
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
