#!/usr/bin/env python3
"""Private 金庫のログインを「Claude Agent」金庫へ移動する（2026-12-10 改野判断。コピー方式をやめた）。

1. コピー方式の名残（タグ from-private の項目）を消す
2. Private のログインを全件 Claude Agent へ移す（op item move。移動後は ID が変わる）
何度実行してもよい。値は扱わない（op が金庫の間で動かすだけ）。
"""
import json
import random
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ACCOUNT = "my.1password.com"
SRC, DEST = "Private", "Claude Agent"
WORKERS = 3
LOCK = threading.Lock()


def op(*args):
    for attempt in range(8):
        r = subprocess.run(["op", *args, "--account", ACCOUNT], capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        err = r.stderr.lower()
        if attempt < 7 and any(k in err for k in ("rate", "timeout", "connection", "409", "conflict")):
            time.sleep(random.uniform(1, 3) * (attempt + 1))
            continue
        raise RuntimeError((r.stderr.strip().splitlines() or ["op failed"])[-1])


def run(label, ids, fn):
    c = {"ok": 0, "fail": 0}

    def work(i):
        try:
            fn(i)
            k = "ok"
        except Exception as e:
            k = "fail"
            print(f"FAIL {label} {i}: {e}", file=sys.stderr, flush=True)
        with LOCK:
            c[k] += 1
            n = c["ok"] + c["fail"]
            if n % 25 == 0 or n == len(ids):
                print(f"{label} {n}/{len(ids)} {c}", flush=True)

    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(work, ids))
    return c


copies = [i["id"] for i in json.loads(op("item", "list", "--vault", DEST, "--tags", "from-private", "--format", "json"))]
run("delete-copy", copies, lambda i: op("item", "delete", i, "--vault", DEST))

src = [i["id"] for i in json.loads(op("item", "list", "--vault", SRC, "--categories", "Login", "--format", "json"))]
c = run("move", src, lambda i: op("item", "move", i, "--current-vault", SRC, "--destination-vault", DEST))
left = len(json.loads(op("item", "list", "--vault", SRC, "--categories", "Login", "--format", "json")))
total = len(json.loads(op("item", "list", "--vault", DEST, "--format", "json")))
print(f"done moved={c['ok']} fail={c['fail']} private_logins_left={left} claude_agent_items={total}")
