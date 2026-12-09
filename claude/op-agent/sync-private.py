#!/usr/bin/env python3
"""Private 金庫のログインを「Claude Agent」金庫にコピーして揃える。

- 初回: 全件コピー。2回目以降: Private で更新されたものは作り直し、消えたものはコピーも消す。
- 改野本人の 1Password セッション（デスクトップアプリ連携）で動く。値は画面にもログにも出さない。
- 対応表（元 ID → コピー ID・元の更新日時）は ~/.config/op-agent/map.json。値は入れない。
"""
import json
import os
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ACCOUNT = "my.1password.com"
SRC = "Private"
DEST = "Claude Agent"
MAP = os.path.expanduser("~/.config/op-agent/map.json")
WORKERS = int(os.environ.get("OP_AGENT_WORKERS", "3"))
LOCK = threading.Lock()
DROP = ("id", "vault", "created_at", "updated_at", "version", "last_edited_by")


def op(*args, stdin=None):
    for attempt in range(8):
        r = subprocess.run(["op", *args, "--account", ACCOUNT], input=stdin,
                           capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        err = r.stderr.lower()
        if attempt < 7 and any(k in err for k in ("rate", "timeout", "connection", "409", "conflict")):
            time.sleep(random.uniform(1, 3) * (attempt + 1))
            continue
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "op failed")


def save(m):
    tmp = MAP + ".tmp"
    with open(tmp, "w") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, MAP)


def copy(src_id):
    item = json.loads(op("item", "get", src_id, "--vault", SRC, "--format", "json"))
    for k in DROP:
        item.pop(k, None)
    item["tags"] = sorted(set((item.get("tags") or []) + ["from-private"]))
    new = json.loads(op("item", "create", "--vault", DEST, "--format", "json", "-",
                        stdin=json.dumps(item)))
    return new["id"], len(item.get("files") or [])


def main():
    os.makedirs(os.path.dirname(MAP), mode=0o700, exist_ok=True)
    m = json.load(open(MAP)) if os.path.exists(MAP) else {}
    src = json.loads(op("item", "list", "--vault", SRC, "--categories", "Login", "--format", "json"))
    src_ids = {s["id"] for s in src}
    c = {"new": 0, "updated": 0, "skip": 0, "fail": 0, "files": 0, "done": 0}

    def work(s):
        cur = m.get(s["id"])
        if cur and cur["updated_at"] == s["updated_at"]:
            with LOCK:
                c["skip"] += 1
            return
        try:
            if cur:
                op("item", "delete", cur["copy_id"], "--vault", DEST)
            copy_id, nfiles = copy(s["id"])
            with LOCK:
                c["files"] += bool(nfiles)
                m[s["id"]] = {"copy_id": copy_id, "updated_at": s["updated_at"], "title": s.get("title", "")}
                save(m)
                c["updated" if cur else "new"] += 1
        except Exception as e:  # 1件の失敗で止めない
            with LOCK:
                c["fail"] += 1
            print(f"FAIL {s['id']} {s.get('title','')}: {e}", file=sys.stderr, flush=True)
        finally:
            with LOCK:
                c["done"] += 1
                if c["done"] % 25 == 0:
                    print(f"{c['done']}/{len(src)} {c}", flush=True)

    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(work, src))
    made, updated, skipped, failed, with_files = c["new"], c["updated"], c["skip"], c["fail"], c["files"]
    removed = 0
    for sid in [k for k in m if k not in src_ids]:
        try:
            op("item", "delete", m[sid]["copy_id"], "--vault", DEST)
        except Exception as e:
            print(f"FAIL delete {sid}: {e}", file=sys.stderr)
            continue
        del m[sid]
        removed += 1
    # 対応表に無いコピー（途中で止めたときに残った重複）を消す
    known = {v["copy_id"] for v in m.values()}
    dest = json.loads(op("item", "list", "--vault", DEST, "--tags", "from-private", "--format", "json"))
    for d in dest:
        if d["id"] not in known:
            op("item", "delete", d["id"], "--vault", DEST)
            removed += 1
    save(m)
    print(f"done total={len(src)} new={made} updated={updated} skip={skipped} "
          f"removed={removed} fail={failed} attachments_not_copied={with_files}")


if __name__ == "__main__":
    main()
