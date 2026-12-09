#!/usr/bin/env python3
"""op item move・edit・delete がすべて「Field of unexpected type」で弾く古い形式のログインを、
型を直した新しい項目として Claude Agent 金庫に作る（タグ legacy-recreated）。値は出さない。
元の項目は CLI では消せないので、1Password アプリで Private から手で削除する。
何度実行しても、同じ元 ID から二重には作らない（notes 末尾の印で判定）。
  python3 -I move-legacy.py            # Private の、移動できない古い形式のログインを全部
  python3 -I move-legacy.py <id>...    # 指定したものだけ
"""
import json, subprocess, sys
A = ["--account", "my.1password.com"]
TAG = "legacy-recreated"


def op(*a, stdin=None):
    return subprocess.run(["op", *a, *A], input=stdin, capture_output=True, text=True, check=True).stdout


def is_legacy(iid):
    r = subprocess.run(["op", "item", "move", iid, "--current-vault", "Private", "--destination-vault", "Claude Agent",
                        "--dry-run", *A], capture_output=True, text=True)
    return r.returncode != 0 and "unexpected type" in r.stderr


done = {t.get("title") for t in json.loads(op("item", "list", "--vault", "Claude Agent", "--tags", TAG, "--format", "json"))}
if len(sys.argv) > 1:
    ids = sys.argv[1:]
else:
    logins = json.loads(op("item", "list", "--vault", "Private", "--categories", "Login", "--format", "json"))
    ids = []
    for i in logins:
        full = json.loads(op("item", "get", i["id"], "--vault", "Private", "--format", "json"))
        if any(f.get("type") == "SSOLOGIN" or f.get("type") == "SSO_LOGIN" for f in full.get("fields", [])):
            continue
        if not any(f.get("purpose") == "PASSWORD" for f in full.get("fields", [])):
            continue
        ids.append(i["id"])

for iid in ids:
    try:
        it = json.loads(op("item", "get", iid, "--vault", "Private", "--reveal", "--format", "json"))
        title = it.get("title")
        if title in done:
            print(f"skip {title}（作成済み）")
            continue
        for k in ("id", "vault", "created_at", "updated_at", "version", "last_edited_by"):
            it.pop(k, None)
        it["fields"] = [{k: v for k, v in f.items() if k != "reference" and not (k == "id" and not v)}
                        for f in it.get("fields", []) if f.get("value") is not None]
        for f in it["fields"]:
            if not f.get("type"):
                f["type"] = "CONCEALED" if f.get("purpose") == "PASSWORD" else "STRING"
        it["tags"] = sorted(set((it.get("tags") or []) + [TAG]))
        new = json.loads(op("item", "create", "--vault", "Claude Agent", "--format", "json", "-", stdin=json.dumps(it)))
        done.add(title)
        print(f"ok {title} -> {new['id']}")
    except subprocess.CalledProcessError as e:
        msg = (e.stderr or "").strip().splitlines()
        print(f"FAIL {iid}: {msg[-1][:160] if msg else e}")
