#!/usr/bin/env python3
"""声（Siri ショートカット）から Mac mini の Claude に頼む中継（2026-12-26）。

iPhone のショートカット → Tailscale（tailscale serve が 127.0.0.1 へ中継）→ この中継 → claude -p → 読み上げ用の文。

- 127.0.0.1 だけで待つ。外からは tailscale serve 経由でだけ届く。
- tailscale serve が付ける Tailscale-User-Login が VOICE_ALLOWED_LOGIN と一致しない要求は断る（トークンを iPhone に置かないため）。
- 声には本人確認が無いので、claude は CLAUDE_AUTONOMY_ASK=1 で起動し、送信・投稿・マージ・デプロイを hook に止めさせる。
- SYNC_TIMEOUT 秒で終わらなければ「あとで」と返し、続きは裏で走らせる。結果は GET /last で読める。
- macOS 標準の python3（3.9）で動くように書く。

POST /ask  本文: {"text": "..."} か text/plain  → 返事（text/plain）
GET  /last → 最後の依頼の状態と返事（text/plain）。共有したファイルの新しい結果があれば続けて読む
POST /drop → 共有シートから渡したファイル（本文がそのまま中身。Content-Type で拡張子を決める）。
             DROP_DIR に保存し、順番に claude（Skill file-intake）で置き場へ入れる。すぐ「受け取りました」と返す（2026-12-27）
GET  /drops → 共有したファイルの直近 5 件の結果
GET  /health → ok
"""
import json
import mimetypes
import os
import queue
import re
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
# launchd から動くので ~/Downloads・~/Documents（macOS の保護）を避けて置く
DROP_DIR = Path(os.environ.get("VOICE_DROP_DIR", str(Path.home() / ".local/share/kaino/drop")))
DROP_MAX = int(os.environ.get("VOICE_DROP_MAX", str(100 * 1024 * 1024)))

SYSTEM = """これは改野が声（Siri のショートカット）で頼んだ依頼。返事は iPhone が読み上げる。
- 返事は日本語で 3 文以内。Markdown・記号・URL・表は使わない。数字は読みやすく。
- どの会社の話かを決め、その会社のディレクトリの CLAUDE.md に従う。決まらなければ改野個人（me）として扱う。
- 声には本人確認が無い。調べもの・記録・メモ・TODO の追記など、取り消せて社外に出ないことだけを実行する。
- メール・Slack・LINE の送信、予約・購入・支払い、予定の確定、削除、公開はしない。必要なら下書きまで作り、「下書きを作りました」と言う。
- 速さを優先する。調べ回らず、いちばん直接の道具（MCP・決まったファイル）で答える。1Password は読まない。
- コマンドを裏で走らせない（run_in_background を使わない）。答えが出たらすぐ終える。
- 時間がかかる作業は最後までやってよい。返事には結果の要点だけを書く。"""

DROP_SYSTEM = """これは改野が iPhone の共有シートから Mac mini に渡したファイル。返事は iPhone の通知と読み上げに使う。
- Skill file-intake の手順で処理する：中身を確かめ、どの会社か改野個人（me）かを決め、決まった場所に置き、関連する記録を更新してコミット・Push し、渡された元ファイルを消す。
- 中身が URL だけの .txt なら、ページを読んで会社を決め、その会社のメモに要点と URL を残す。
- 郵便物・請求書・役所や会社からの通知など対応が要るものは、期限と要点を記録し、タスクの置き場（改野個人は Todoist の Yoshihisa Kaino、会社はそのリポジトリの TODO.md）に 1 件入れる。日付には時刻も付ける。
- 会社や置き場が決まらないときは、置かずに元ファイルを残し、理由を 1 文で返す。推測で置かない。
- メール・Slack・LINE の送信、支払い・申込・予約、元ファイル以外の削除、公開はしない。
- 返事は日本語 2 文以内。どこに置いたかと、やることがあればその要点。Markdown・URL は使わない。
- コマンドを裏で走らせない（run_in_background を使わない）。1Password は読まない。"""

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


def _run_one(claude, text, system=SYSTEM):
    """claude を stream-json で動かし、result が出たら返事を確定する。
    result のあとも裏のコマンドや hook で claude が終わらないことがある（12/26 に op が止まって 5 分待った）ので、
    RESULT_GRACE 秒待っても終わらなければプロセスグループごと止める。"""
    env = dict(os.environ, CLAUDE_AUTONOMY_ASK="1")
    answer, state, got_result = "", "失敗", False
    started = time.time()
    p = None
    try:
        p = subprocess.Popen(
            [claude, "-p", text, "--append-system-prompt", system,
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


_drops = queue.Queue()
_drop_results = []  # 新しい順。{"at", "name", "answer", "state", "seen"}


def _drop_worker():
    """共有されたファイルを 1 件ずつ処理する（声の依頼とは別の列。同時に動いてよい）。"""
    while True:
        path = _drops.get()
        text = "iPhone から共有されたファイルを処理して: %s" % path
        answer, state = "", "失敗"
        for claude in CLAUDES:
            answer, state, auth_fail = _run_one(claude, text, DROP_SYSTEM)
            if not auth_fail:
                break
        _drop_results.insert(0, {"at": datetime.now().strftime("%H:%M"), "name": path.name,
                                 "answer": answer, "state": state, "seen": False})
        del _drop_results[5:]
        _log("drop %s chars=%d" % (state, len(answer)))
        _drops.task_done()


def _save_drop(body, ctype, name_hint):
    ctype = (ctype or "").split(";")[0].strip().lower()
    ext = Path(name_hint).suffix if name_hint else ""
    if not ext:
        ext = {"text/plain": ".txt", "image/jpeg": ".jpg", "image/heic": ".heic"}.get(ctype) or mimetypes.guess_extension(ctype) or ".bin"
    stem = re.sub(r"[^\w.-]+", "_", Path(name_hint).stem)[:60] if name_hint else "shared"
    DROP_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DROP_DIR, 0o700)
    path = DROP_DIR / ("%s-%s%s" % (datetime.now().strftime("%Y%m%d-%H%M%S"), stem, ext))
    i = 1
    while path.exists():
        path = path.with_name("%s-%d%s" % (path.stem, i, ext)); i += 1
    with open(path, "wb") as f:
        f.write(body)
    os.chmod(path, 0o600)
    return path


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
                msg = "まだ考え中です。"
            elif l["state"] == "なし":
                msg = "まだ依頼がありません。"
            else:
                msg = "%sの結果です。%s" % (l["at"], l["answer"])
            new = [d for d in _drop_results if not d["seen"]]
            for d in new:
                d["seen"] = True
            if new:
                msg += " 共有したファイルの結果です。" + " ".join("%s、%s" % (d["at"], d["answer"]) for d in reversed(new))
            if _drops.unfinished_tasks:
                msg += " 共有したファイルがあと%d件、処理中です。" % _drops.unfinished_tasks
            return self._send(200, msg)
        if self.path == "/drops":
            if not _drop_results and not _drops.unfinished_tasks:
                return self._send(200, "共有したファイルはまだありません。")
            lines = ["%s %s %s" % (d["at"], d["state"], d["answer"]) for d in _drop_results]
            if _drops.unfinished_tasks:
                lines.insert(0, "処理中・待ち %d 件" % _drops.unfinished_tasks)
            return self._send(200, "\n".join(lines))
        self._send(404, "not found")

    def do_POST(self):
        path, _, qs = self.path.partition("?")
        if path == "/drop":
            if not self._allowed():
                return
            return self._drop(qs)
        if path != "/ask":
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

    def _drop(self, qs):
        from urllib.parse import parse_qs
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return self._send(400, "ファイルが空でした。")
        if n > DROP_MAX:
            return self._send(413, "ファイルが大きすぎます（%d MB まで）。" % (DROP_MAX // 1024 // 1024))
        body = self.rfile.read(n)
        name = (parse_qs(qs).get("name") or [""])[0]
        p = _save_drop(body, self.headers.get("Content-Type"), name)
        _drops.put(p)
        _log("drop 受付 bytes=%d ext=%s" % (n, p.suffix))
        waiting = _drops.unfinished_tasks - 1
        self._send(200, "受け取りました。置き場に入れておきます。" + ("前に%d件あります。" % waiting if waiting > 0 else ""))


def main():
    if not ALLOWED_LOGIN:
        sys.exit("VOICE_ALLOWED_LOGIN が空。許可する Tailscale のログイン名を入れる。")
    threading.Thread(target=_drop_worker, daemon=True).start()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    _log("起動 port=%d" % PORT)
    srv.serve_forever()


if __name__ == "__main__":
    main()
