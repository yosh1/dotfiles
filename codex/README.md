# Codex CLI の設定（2026-12-10）

Claude Code・Devin と同じルール・ブラウザ・1Password を使う。`setup-codex.sh` を流す（何度流してもよい。元の設定は `config.toml.bak-*`）。

| 中身 | どうしたか |
|---|---|
| 共通ルール | `~/.codex/AGENTS.md` → `dotfiles/claude/CLAUDE.md`（Claude・Devin と同じファイル） |
| 各リポジトリのルール | `project_doc_fallback_filenames = ["CLAUDE.md"]`（AGENTS.md が無いリポジトリでは CLAUDE.md を読む） |
| ブラウザ・自動ログイン | MCP に `playwright`・`op-login` を足し、`default_tools_approval_mode = "approve"`（承認なし） |
| `op` | `op-shim.sh` が `CODEX_THREAD_ID` を見て会社のサービスアカウントで読む（ただし Codex のサンドボックスがネットワークを止めているときは届かない） |
| Dew | `[mcp_servers.dew]` を消す（2026-12-10 にアプリごとアンインストール） |
| 画像 | Codex 自身は組み込みの image_gen を使う（Claude・Devin からは `codex-image`） |

確認（2026-12-10、MacBook・preferred-inc）: `codex exec` で TODO.md のルールを答えられた／Playwright でページを開き、op-login の候補が company=preferred-inc で2件出た。
