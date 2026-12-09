# op-agent: Playwright MCP ＋ 1Password の自動ログイン

承認なしでブラウザ操作とログインを行うための構成（2026-12-10）。

## 構成

| 部品 | 役割 |
|---|---|
| `playwright-mcp.sh` | Claude Code の MCP `playwright` の起動コマンド。専用プロフィール `~/.playwright-mcp-profile` の Chrome を CDP（`127.0.0.1:9333`）付きで1つだけ常駐させ、`@playwright/mcp@0.0.86` をそこにつなぐ |
| `op-login.mjs` | `~/.local/bin/op-login` にリンク。常駐 Chrome の今のページに、1Password のログインを入れる |
| `sync-private.py` | 1Password の `Private` 金庫のログインを `Claude Agent` 金庫にコピーして揃える |

## 1Password 側

* アカウント `my.1password.com`（Families）に金庫 **Claude Agent** を作った。
* サービスアカウント **Claude Code Playwright** は、この金庫を読むだけ（`read_items`）。トークンは macOS キーチェーン（サービス名 `op-sa-claude-playwright`）にだけ置く。ファイル・環境変数・リポには置かない。
* サービスアカウントは Private 金庫を読めない（1Password の仕様）。そのため Private のログインを全件コピーした（2026-12-10 改野判断）。
* 読み取りの上限は1時間1,000回（Families）。`op-login` は項目一覧を10分キャッシュし（`~/.cache/op-agent/index.json`。ID・名前・URL だけ）、1回の入力で読むのは1件だけ。

## 同期

コピーは Private を変えても自動では追従しない。パスワードを変えたら、改野の Mac で次を実行する（1Password アプリの承認が要る）。

```bash
python3 -I ~/Documents/github/dotfiles/claude/op-agent/sync-private.py
```

* 更新されたものは作り直し、Private から消えたものはコピーも消す。対応表は `~/.config/op-agent/map.json`（値は入れない）。
* 添付ファイルとパスキーはコピーされない。
* 並列数は `OP_AGENT_WORKERS`（既定3）。上げると 409 Conflict が増える。

## 安全のための決まり

* `op-login` は**ページのドメインと項目の URL の登録ドメインが一致するときだけ**入れる（`--item` を指定しても同じ）。偽サイトに誘導されても入れない。
* 値は標準出力に出さないので、Claude の会話に入らない。
* CDP ポートは 127.0.0.1 だけで待ち受ける。ただし同じ Mac のプロセスからはログイン済みの Chrome を操作できる。

## 初回セットアップ（別の Mac）

```bash
cd ~/Documents/github/dotfiles/claude/op-agent && npm install
ln -sf "$PWD/op-login.mjs" ~/.local/bin/op-login
claude mcp add playwright -s user -- "$PWD/playwright-mcp.sh"
# サービスアカウントのトークンをキーチェーンへ（画面に出さない）
TOKEN=$(op service-account create "Claude Code Playwright" --account my.1password.com --vault "Claude Agent:read_items" --raw) \
  && security add-generic-password -U -a "$USER" -s op-sa-claude-playwright -w "$TOKEN"; unset TOKEN
```
