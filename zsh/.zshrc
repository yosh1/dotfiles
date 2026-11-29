export NVM_DIR="$HOME/.nvm"
[ -s "/opt/homebrew/opt/nvm/nvm.sh" ] && . "/opt/homebrew/opt/nvm/nvm.sh" # This loads nvm
[ -s "/opt/homebrew/opt/nvm/etc/bash_completion.d/nvm" ] && . "/opt/homebrew/opt/nvm/etc/bash_completion.d/nvm" # This loads nvm bash_completion

export PATH=/usr/local/bin:$PATH

# Source Prezto.
if [[ -s "${ZDOTDIR:-$HOME}/.zprezto/init.zsh" ]]; then
  source "${ZDOTDIR:-$HOME}/.zprezto/init.zsh"
fi

# Starship prompt
eval "$(starship init zsh)"


# rbenv
export PATH="$HOME/.rbenv/bin:$PATH" 
eval "$(rbenv init - zsh)"

export PATH="/opt/homebrew/opt/openssl@3/bin:$PATH"


export ANDROID_HOME=$HOME/Library/Android/sdk
export PATH=$PATH:$ANDROID_HOME/emulator
export PATH=$PATH:$ANDROID_HOME/platform-tools

# The next line updates PATH for the Google Cloud SDK.
if [ -f '/Users/yoshihisakaino/google-cloud-sdk/path.zsh.inc' ]; then . '/Users/yoshihisakaino/google-cloud-sdk/path.zsh.inc'; fi

# The next line enables shell command completion for gcloud.
if [ -f '/Users/yoshihisakaino/google-cloud-sdk/completion.zsh.inc' ]; then . '/Users/yoshihisakaino/google-cloud-sdk/completion.zsh.inc'; fi

# Fix: Node.js OpenSSL 3.5.4 TLS 1.3 causes ECONNRESET with api.anthropic.com
# Applied ONLY to Claude Code to avoid breaking other Node.js/Electron apps (Zoom etc.)
alias claude='NODE_OPTIONS="--tls-max-v1.2" /Users/yoshihisakaino/.claude/local/claude'
alias yolo='NODE_OPTIONS="--tls-max-v1.2" claude --dangerously-skip-permissions'
export SKIP_AUTH=true

# Added by LM Studio CLI (lms)
export PATH="$PATH:/Users/yoshihisakaino/.lmstudio/bin"
# End of LM Studio CLI section


# bun completions
[ -s "/Users/yoshihisakaino/.bun/_bun" ] && source "/Users/yoshihisakaino/.bun/_bun"

# bun
export BUN_INSTALL="$HOME/.bun"
export PATH="$BUN_INSTALL/bin:$PATH"
export PATH="$HOME/.local/share/aquaproj-aqua/bin:$PATH"

export PATH="$HOME/.local/bin:$PATH"
