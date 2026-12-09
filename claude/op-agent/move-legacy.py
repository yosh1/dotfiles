#!/usr/bin/env python3
"""op item move が「Field of unexpected type」で弾く古い形式のログインを、作り直して Claude Agent 金庫へ移す。
読み出し → フィールドの型を直して作成 → 元はアーカイブ（Private のアーカイブに残る。消さない）。値は出さない。
  python3 -I move-legacy.py <id> [<id>...]
"""
import json, subprocess, sys
A = ["--account", "my.1password.com"]
op = lambda *a, stdin=None: subprocess.run(["op", *a, *A], input=stdin, capture_output=True, text=True, check=True).stdout

for iid in sys.argv[1:]:
    try:
        it = json.loads(op("item", "get", iid, "--vault", "Private", "--reveal", "--format", "json"))
        for k in ("id", "vault", "created_at", "updated_at", "version", "last_edited_by"):
            it.pop(k, None)
        fields = []
        for f in it.get("fields", []):
            if f.get("value") is None:
                continue  # 値の無い欄（空のメモなど）は作り直さない
            if not f.get("type"):
                f["type"] = "CONCEALED" if f.get("purpose") == "PASSWORD" else "STRING"
            if not f.get("id"):
                f.pop("id", None)  # 空の id は作成時に弾かれる
            f.pop("reference", None)
            fields.append(f)
        it["fields"] = fields
        new = json.loads(op("item", "create", "--vault", "Claude Agent", "--format", "json", "-", stdin=json.dumps(it)))
        op("item", "delete", iid, "--vault", "Private", "--archive")
        print(f"ok {it.get('title')} -> {new['id']}")
    except subprocess.CalledProcessError as e:
        print(f"FAIL {iid}: {(e.stderr or '').strip().splitlines()[-1][:160] if e.stderr else e}")
