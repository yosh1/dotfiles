#!/usr/bin/env python3
"""声（Siri ショートカット）から Mac mini の Claude に頼む中継（2026-12-26）。

iPhone のショートカット → Tailscale（tailscale serve が 127.0.0.1 へ中継）→ この中継 → claude -p → 読み上げ用の文。

- 127.0.0.1 だけで待つ。外からは tailscale serve 経由でだけ届く。
- tailscale serve が付ける Tailscale-User-Login が VOICE_ALLOWED_LOGIN と一致しない要求は断る（トークンを iPhone に置かないため）。
- 声には本人確認が無いので、claude は CLAUDE_AUTONOMY_ASK=1 で起動し、送信・投稿・マージ・デプロイを hook に止めさせる。
- SYNC_TIMEOUT 秒で終わらなければ「あとで」と返し、続きは裏で走らせる。結果は GET /last で読める。
- macOS 標準の python3（3.9）で動くように書く。

POST /ask  本文: {"text": "..."} か text/plain  → 返事（text/plain）
GET  /last → 最後の依頼の状態と返事（text/plain）
GET  /health → ok
"""
import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("VOICE_PORT", "8766"))  # tailscale serve は tailnet 側 8765 → ここ
ALLOWED_LOGIN = os.environ.get("VOICE_ALLOWED_LOGIN", "")
# 先に普段のログインの claude（claude.ai の Todoist・Gmail・カレンダー連携が使える）、
# 認証で失敗したら無人用の長期トークンの claude-agent（連携は使えないが期限で切れない）。
CLAUDES = [c for c in os.environ.get(
    "VOICE_CLAUDES", "/opt/homebrew/bin/claude:" + str(Path.home() / ".local/libexec/kaino/claude-agent")).split(":") if c]
AUTH_WORDS = ("login", "log in", "authenticat", "oauth", "token", "401", "ログイン")
WORKDIR = os.environ.get("VOICE_WORKDIR", str(Path.home() / "Documents/github"))
SYNC_TIMEOUT = float(os.environ.get("VOICE_SYNC_TIMEOUT", "45"))
JOB_TIMEOUT = float(os.environ.get("VOICE_JOB_TIMEOUT", "900"))
RESULT_GRACE = float(os.environ.get("VOICE_RESULT_GRACE", "20"))
MAX_CHARS = 2000
LOG_DIR = Path(os.environ.get("VOICE_LOG_DIR", str(Path.home() / "Library/Logs/kaino/voice")))

SYSTEM = """これは改野が声（Siri のショートカット）で頼んだ依頼。返事は iPhone が読み上げる。
- 返事は日本語で 3 文以内。Markdown・記号・URL・表は使わない。数字は読みやすく。
- どの会社の話かを決め、その会社のディレクトリの CLAUDE.md に従う。決まらなければ改野個人（me）として扱う。
- 声には本人確認が無い。調べもの・記録・メモ・TODO の追記など、取り消せて社外に出ないことだけを実行する。
- メール・Slack・LINE の送信、予約・購入・支払い、予定の確定、削除、公開はしない。必要なら下書きまで作り、「下書きを作りました」と言う。
- 速さを優先する。調べ回らず、いちばん直接の道具（MCP・決まったファイル）で答える。1Password は読まない。
- コマンドを裏で走らせない（run_in_background を使わない）。答えが出たらすぐ終える。
- 時間がかかる作業は最後までやってよい。返事には結果の要点だけを書く。"""

_lock = threading.Lock()  # 同時に 1 件だけ動かす
_last = {"state": "なし", "text": "", "answer": "", "at": ""}


def _log(line):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_DIR / (datetime.now().strftime("%Y-%m") + ".log"), "a") as f:
        f.write(datetime.now().isoformat(timespec="seconds") + " " + line.replace("\n", " ") + "\n")


def _run(text, done):
    answer, state, auth_fail = "", "失敗", False
    for i, claude in enumerate(CLAUDES):
        answer, state, auth_fail = _run_one(claude, text)
        if not auth_fail:
            break
        _log("認証で失敗したので次へ: %s" % os.path.basename(claude))
    else:
        answer = "Claude を起動できませんでした。Mac mini でログインし直すか、長期トークンを入れ直す必要があります。"
    _last.update(state=state, answer=answer, at=datetime.now().strftime("%H:%M"))
    _log("%s chars=%d" % (state, len(answer)))
    done.set()
    _lock.release()


def _run_one(claude, text):
    """claude を stream-json で動かし、result が出たら返事を確定する。
    result のあとも裏のコマンドや hook で claude が終わらないことがある（12/26 に op が止まって 5 分待った）ので、
    RESULT_GRACE 秒待っても終わらなければプロセスグループごと止める。"""
    env = dict(os.environ, CLAUDE_AUTONOMY_ASK="1")
    answer, state, got_result = "", "失敗", False
    started = time.time()
    p = None
    try:
        p = subprocess.Popen(
            [claude, "-p", text, "--append-system-prompt", SYSTEM,
             "--permission-mode", "bypassPermissions", "--output-format", "stream-json", "--verbose"],
            cwd=WORKDIR, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, start_new_session=True,
        )
        killer = threading.Timer(JOB_TIMEOUT, _killpg, (p,))
        killer.start()
        for line in p.stdout:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "result":
                got_result = True
                answer = str(ev.get("result") or "").strip()
                state = "失敗" if ev.get("is_error") else "完了"
                break
        killer.cancel()
        if not answer:
            answer = "時間切れで止めました。" if p.poll() is None else "返事が空でした。"
        try:
            p.wait(RESULT_GRACE)
        except subprocess.TimeoutExpired:
            _killpg(p)
            _log("result のあと終わらないので止めた")
    except Exception as e:  # 起動できないなど
        answer, state = "起動できませんでした: %s" % e, "失敗"
        if p is not None:
            _killpg(p)
    # 認証切れは起動直後に result なしで終わるか、エラーの result に認証の語が出る。時間切れは切り替えない。
    quick = time.time() - started < 60
    auth_fail = state == "失敗" and quick and (not got_result or any(w in answer.lower() for w in AUTH_WORDS))
    return answer, state, auth_fail


def _killpg(p):
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "voice-bridge"

    def _send(self, code, body):
        b = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _allowed(self):
        login = self.headers.get("Tailscale-User-Login", "")
        if not ALLOWED_LOGIN or login != ALLOWED_LOGIN:
            _log("拒否 login=%r path=%s" % (login, self.path))
            self._send(403, "許可されていない利用者です。")
            return False
        return True

    def log_message(self, fmt, *args):  # 標準のアクセスログは出さない（依頼文を残さない）
        pass

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, "ok")
        if not self._allowed():
            return
        if self.path == "/last":
            l = _last
            if l["state"] == "実行中":
                return self._send(200, "まだ考え中です。")
            if l["state"] == "なし":
                return self._send(200, "まだ依頼がありません。")
            return self._send(200, "%sの結果です。%s" % (l["at"], l["answer"]))
        self._send(404, "not found")

    def do_POST(self):
        if self.path != "/ask":
            return self._send(404, "not found")
        if not self._allowed():
            return
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(n, 64 * 1024)).decode("utf-8", "replace")
        text = raw
        if "json" in (self.headers.get("Content-Type") or ""):
            try:
                text = str(json.loads(raw).get("text", ""))
            except (ValueError, AttributeError):
                return self._send(400, "JSON が読めませんでした。")
        text = text.strip()[:MAX_CHARS]
        if not text:
            return self._send(400, "聞き取れませんでした。")
        if not _lock.acquire(blocking=False):
            return self._send(200, "前の依頼をまだ処理しています。終わったら結果を聞いてください。")
        _last.update(state="実行中", text=text, answer="", at=datetime.now().strftime("%H:%M"))
        _log("受付 chars=%d" % len(text))
        done = threading.Event()
        threading.Thread(target=_run, args=(text, done), daemon=True).start()
        if done.wait(SYNC_TIMEOUT):
            return self._send(200, _last["answer"])
        self._send(200, "時間がかかっています。続けて進めるので、あとで結果を聞いてください。")


def main():
    if not ALLOWED_LOGIN:
        sys.exit("VOICE_ALLOWED_LOGIN が空。許可する Tailscale のログイン名を入れる。")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    _log("起動 port=%d" % PORT)
    srv.serve_forever()


if __name__ == "__main__":
    main()
