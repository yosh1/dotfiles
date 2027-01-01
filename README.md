# dotfiles

macOS development environment configuration files.

**This repo is public.** Never commit API keys or tokens; keep real host names / IPs in `~/.ssh/config` only.

## Structure

```
remote/           Mac host for iPad / Galaxy Fold / GPD Pocket (tmux, mosh, Remote Control) — see remote/README.md
ghostty/          Ghostty terminal config, shaders, and custom theme
zsh/              Zsh configuration (Prezto + pure prompt)
starship/         Starship prompt theme (black & yellow)
git/              Git global configuration
claude/           Claude Code settings and custom instructions
cursor/           Cursor editor MCP config
vim/              Vim configuration
mac/              macOS system preferences script
editor/           EditorConfig
```

## New Mac Setup

```bash
# 1. Clone into the workspace, and keep ~/dotfiles as a symlink to it
git clone https://github.com/yosh1/dotfiles.git ~/Documents/github/dotfiles
ln -s ~/Documents/github/dotfiles ~/dotfiles
cd ~/dotfiles

# 2. Run setup script (installs Homebrew, packages, creates symlinks)
./setup.sh
```

The setup script handles:
- Homebrew installation
- CLI tools (git, gh, starship, nvm, rbenv, terminal-notifier, vim, tmux)
- GUI apps (Ghostty, Cursor, VS Code)
- Prezto (zsh framework)
- All symlinks (configs listed below)
- macOS system preferences (optional, interactive)

## WSL2 (Ubuntu) Setup — GPD Pocket4

```bash
curl -fsSL https://raw.githubusercontent.com/yosh1/dotfiles/master/wsl/setup.sh | bash
```

Installs zsh, git, gh, tmux, mosh, starship, mise (Node LTS), Claude Code, links `wsl/.zshrc`, `wsl/.tmux.conf`, `git/.gitconfig`, `starship/starship.toml`, and generates a new SSH key for the device. Then run `gh auth login` and `claude`.

## Remote access (iPad / Fold / Pocket → Mac)

```bash
./remote/setup-host.sh            # tmux / mosh / cc / rc-up
./remote/setup-host.sh --system   # sudo: Remote Login, keys-only sshd, no sleep, firewall
./remote/setup-host.sh --autostart
```

Details: [remote/README.md](remote/README.md)

## Manual Symlinks

If you prefer to link individual configs:

```bash
# Ghostty
ln -sf $(pwd)/ghostty/config  ~/.config/ghostty/config
ln -sf $(pwd)/ghostty/shaders ~/.config/ghostty/shaders
ln -sf $(pwd)/ghostty/themes  ~/.config/ghostty/themes

# Shell
ln -sf $(pwd)/zsh/.zshrc ~/.zshrc
ln -sf $(pwd)/starship/starship.toml ~/.config/starship.toml

# Git
ln -sf $(pwd)/git/.gitconfig ~/.gitconfig

# AI tools
ln -sf $(pwd)/claude/CLAUDE.md     ~/.claude/CLAUDE.md
ln -sf $(pwd)/claude/settings.json ~/.claude/settings.json
ln -sf $(pwd)/cursor/mcp.json      ~/.cursor/mcp.json

# ブラウザ操作と 1Password 自動ログイン（手順は claude/op-agent/README.md）
cd claude/op-agent && npm install && ln -sf $(pwd)/op-login.mjs ~/.local/bin/op-login && cd ../..
claude mcp add playwright -s user -- $(pwd)/claude/op-agent/playwright-mcp.sh

# agent-browser（CLI のブラウザ操作。使い分けは claude/docs/agent-gui-tools.md）
npm ci --ignore-scripts --prefix claude/agent-browser && ln -sfn $(pwd)/claude/bin/agent-browser ~/.local/bin/agent-browser

# Editor
ln -sf $(pwd)/vim/.vimrc ~/.vimrc
ln -sf $(pwd)/editor/.editorconfig ~/.editorconfig
```

## claude/settings.json の注意

* `hooks` と `statusLine` の大半は **Orca（ターミナル）が自動で書き込む**もの（`~/.orca/agent-hooks/` を呼ぶ）。手で直さない。Orca が更新すると差分が出るので、そのままコミットしてよい。書き換えの前に Orca が `settings.json.bak` を作るが、git では追跡しない（`.gitignore`）。
* **`~/.claude/settings.json` が symlink でなくなることがある**（2026-12-22 に発覚。12/21 以前から普通のファイルに書き換わり、gate-edit・freeze・カレンダー件名・`!` 案内・完了通知の hook が効いていなかった。書き換えたツールは未特定）。毎晩の `me/tools/agent-jobs/mcp_health.py` が `claude-settings` の行で NG を出す。直すときは live にしかない設定を dotfiles に移してから `ln -sf` し直す。
* hook を動かす `python3` は `/usr/bin/python3`（3.9）。`str | None` などの注釈は `from __future__ import annotations` を付けないと起動時に落ち、PreToolUse は終了コード 1 だと止めずに通すので気づけない（2026-12-22 に freeze・gate-edit がこれで動いていなかった）。
* 2026-12-10 時点の変更: プラグイン agentkit-shopify・figma・macbee-slides を無効化、`model` 指定（`opus[1m]`）を削除、Playwright MCP と `op-login` を許可リストに追加。

## codex-image（2026-12-10）

画像は Codex の組み込み image_gen で作る（Claude・Devin 共通のルールは `claude/CLAUDE.md`「画像の生成」）。`claude/bin/codex-image` を `~/.local/bin/codex-image` にリンクする（`ln -sf ~/Documents/github/dotfiles/claude/bin/codex-image ~/.local/bin/codex-image`）。Codex にログインしていること（`codex login`）。

Mac mini は 2026-12-10 に Codex を 0.175.0 に上げ、モデルを MacBook と同じ `gpt-6-astra` にした（それまでの `gpt-5.3-codex` は ChatGPT アカウントで使えず、画像が作れなかった。元は `~/.codex/config.toml.bak-*`）。両方の Mac で `codex-image` の生成を確認済み。
