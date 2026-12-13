# Devin CLI の設定（2026-12-10）

Devin CLI は Claude Code の設定をそのまま読む（`read_config_from.claude`）。そのため、ここには Devin だけが持つ権限の設定だけを置く。

| 中身 | どこから |
|---|---|
| ルール | `~/.claude/CLAUDE.md` と各リポジトリの `CLAUDE.md`（Claude と同じものを読む） |
| スキル | 各リポジトリの `.claude/skills`、`~/.claude/skills` |
| MCP | `~/.claude.json`（Playwright・op-login を含む。会社の判定は起動したディレクトリで、Claude と同じ） |
| 権限 | `config.base.json` → `setup-devin.sh` で `~/.config/devin/config.json` にかぶせる |

* モードは `smart`（Claude の auto に相当。安全と判定した操作は承認なしで動き、`rm`・パッケージの追加・git の書き込みなどは聞く）。
* 許可: Playwright・op-login・pencil の MCP、`op-login`、`op` の読み取り、Claude と同じ普段のコマンド。
* 禁止: force push・`git reset --hard`、1Password の書き込み（create・edit・move・delete・service-account）、キーチェーンからトークンを読むこと。
* `op` は `~/.local/bin/op`（`claude/op-agent/op-shim.sh`）が `AI_AGENT`（Devin が付ける。例 `devin_3000-16-16_agent`）を見て、会社のサービスアカウントで読む。Touch ID は要らない。
* Dew の MCP は消した（`devin mcp remove --scope user dew`。2026-12-10 にアプリごとアンインストール）。

確認（2026-12-10、MacBook）: preferred-inc で Devin から `op whoami` が SERVICE_ACCOUNT になった。

## Mac mini（2026-12-10）

* Devin CLI を公式のインストーラー（`https://cli.devin.ai/install.sh`、チェックサム照合あり）で入れ、`setup-devin.sh` を流した。MCP は MacBook と同じものが見える。
* ログインは GitHub（2026-12-10）。`devin auth login` →「Paste a token manually」で出る URL を Playwright の Chrome で開き、GitHub（op-login・ワンタイムコードも 1Password）でサインインして、出たコードを tmux に貼った。
* `-p`（非対話）は信頼済みのフォルダでしか動かないので、`setup-devin.sh` が作業場の直下を信頼済みにする。
* ssh から直接動かすとキーチェーンが読めず `op` が失敗する。Remote Control と同じ tmux の中なら動く（preferred-inc で SERVICE_ACCOUNT を確認）。

## computer use（Claude Code・Mac mini）

* 2026-12-10 に `/mcp` から `computer-use` を有効にした（24 ツール）。
* macOS の「アクセシビリティ」「画面収録」は **tmux** に付ける（Mac mini の Claude は launchd → tmux で動くため）。2026-12-10 に Chrome リモートデスクトップで入れた（管理者パスワードは改野が入力）。画面収録を入れたあとに「tmux がウインドウピッカーを迂回する」確認が出るので「許可」。
* 権限を入れる前から動いていた Claude では効かないことがある。新しく起動した Claude でスクリーンショットが撮れることを確認した（前面のアプリを正しく答えた）。

## MacBook Air M3（2026-12-13 入れ直し）

* Devin CLI が消えていたので、公式インストーラー（v3000.17.16）で入れ直して `setup-devin.sh` を流した。
* GitHub ログインは、op-login が 1Password を読めずに止まったので使わなかった（`op` が 1Password のデータフォルダを開くところで止まる。画面に出ている macOS の許可ダイアログの返事待ちとみられる。未解決）。
* 代わりに **メールログイン** で入った: `devin auth login --force-manual-token-flow` を tmux で起動 → Playwright で URL を開き、Email に GitHub と同じ `yoppy1125yoppy@gmail.com` を入れる → 届いたコード（`mcp__multi-mcp__mail_search`、account `google-personal`）を入れる → 出たログインコードを tmux に貼る。
* GitHub ログインと同じアカウント（User ID `github|32868028`・Teams・Organization `preferred`）になった。`devin -p` が `me/` で動くことを確認した。
