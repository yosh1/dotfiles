"""Benchmark Ollama models on the MSI box: speed, VRAM fit, and a short Japanese answer."""
import json
import sys
import urllib.request

URL = __import__("os").environ.get("MSI_OLLAMA", "http://localhost:11434")
PROMPT = "次の文を一文で要約してください：本日の会議では、来月のリリース計画と予算の見直しについて話し合い、予算を1割削る案が出たが結論は来週に持ち越した。"


def post(path, body, timeout=900):
    req = urllib.request.Request(URL + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def get(path):
    with urllib.request.urlopen(URL + path, timeout=30) as r:
        return json.load(r)


models = sys.argv[1:] or [m["name"] for m in get("/api/tags")["models"]]
for m in models:
    if "bge" in m or "embed" in m:
        d = post("/api/embed", {"model": m, "input": ["会議の議事録", "予算の見直し"]})
        print(f"{m:18s} embedding dim={len(d['embeddings'][0])}")
        continue
    body = {"model": m, "prompt": PROMPT, "stream": False, "options": {"num_ctx": 4096}}
    if m.startswith("qwen3"):
        body["think"] = False
    d = post("/api/generate", body)
    ps = {x["name"]: x for x in get("/api/ps")["models"]}.get(m, {})
    gpu = ps.get("size_vram", 0) / max(ps.get("size", 1), 1)
    tok = d.get("eval_count", 0) / max(d.get("eval_duration", 1) / 1e9, 1e-3)
    ans = d.get("response", "").strip().replace("\n", " ")[:80]
    print(f"{m:18s} {tok:5.1f} tok/s  GPU {gpu*100:3.0f}%  {ans}")
    post("/api/generate", {"model": m, "keep_alive": 0})  # unload before the next model
