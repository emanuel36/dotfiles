# Instant prompt: draw the cached prompt right away while the rest of this file loads. Keep it
# first; anything that asks for input must go above it.
if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
    source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
fi

# Interactive zsh config. Sections run in order, and the order matters: cached_init before
# everything, fzf before atuin (so atuin owns ^R), plugins after completion, local overrides last.
# First-time setup on a new machine: ~/.dotfiles/scripts/install.sh

ZSH_PLUGINS="$HOME/.local/share/zsh/plugins"
ZSH_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/zsh"
[[ -d $ZSH_CACHE ]] || mkdir -p "$ZSH_CACHE"

# Source the init script a tool prints, cached until the tool's binary or the command changes.
# The first line of the cache records the command; a failed run keeps the old cache.
# Usage: cached_init <name> <command...>
cached_init() {
    local name=$1; shift
    local bin=${1:c} cache="$ZSH_CACHE/$name.zsh" header="# $*" first
    [[ -x $bin ]] || return 0
    [[ -r $cache ]] && read -r first < "$cache"
    if [[ $first != "$header" || ! $cache -nt $bin ]]; then
        local tmp="$cache.$$"
        { print -r -- "$header" && "$@" } >| "$tmp" && mv -f "$tmp" "$cache" || rm -f "$tmp"
    fi
    [[ -r $cache ]] && source "$cache"
}

# --- Environment and PATH ------------------------------------------------------------------

export EDITOR=vim
export BUN_INSTALL="$HOME/.bun"
export LD_LIBRARY_PATH="$HOME/.local/lib:$LD_LIBRARY_PATH"

# Sets HOMEBREW_*, MANPATH and fpath; its PATH entries are reordered below
cached_init brew /home/linuxbrew/.linuxbrew/bin/brew shellenv zsh

# -U drops duplicates (first occurrence wins); (N) drops dirs that don't exist.
typeset -U path PATH
path=(
    $HOME/.npm-global/bin(N)
    $HOME/.local/bin
    $HOME/.fzf/bin(N)
    /home/linuxbrew/.linuxbrew/{bin,sbin}(N)
    $BUN_INSTALL/bin(N)
    $HOME/workspace/scripts/.venv/bin(N)
    /usr/local/bin
    $HOME/workspace/scripts/utils(N)
    $path
)

# --- Options and history -------------------------------------------------------------------

HISTFILE=~/.zsh_history
HISTSIZE=1100000
SAVEHIST=1000000
setopt extended_history hist_expire_dups_first hist_ignore_dups hist_ignore_space \
    hist_verify share_history

setopt auto_cd auto_pushd pushd_ignore_dups pushd_minus interactive_comments \
    rm_star_silent

WORDCHARS=''

# --- Key bindings --------------------------------------------------------------------------

# Emacs keymap plus the keys terminals send for Home, End, Delete and Ctrl+arrows
bindkey -e
bindkey '^[[H' beginning-of-line
bindkey '^[[F' end-of-line
bindkey '^[[3~' delete-char
bindkey '^[[1;5C' forward-word
bindkey '^[[1;5D' backward-word

# Up/Down recall only commands that start with what is already typed
autoload -Uz up-line-or-beginning-search down-line-or-beginning-search
zle -N up-line-or-beginning-search
zle -N down-line-or-beginning-search
bindkey '^[[A' up-line-or-beginning-search
bindkey '^[OA' up-line-or-beginning-search
bindkey '^[[B' down-line-or-beginning-search
bindkey '^[OB' down-line-or-beginning-search

# --- Completion ----------------------------------------------------------------------------

# Full compinit (with security check) once a day, cached dump otherwise
autoload -Uz compinit
() {
    setopt local_options extended_glob
    if [[ -n $1(#qN.mh-24) ]]; then
        compinit -C -d $1
    else
        compinit -d $1 && touch $1
    fi
} "$ZSH_CACHE/zcompdump"

[[ -z $LS_COLORS ]] && cached_init dircolors dircolors -b

zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{[:lower:][:upper:]}={[:upper:][:lower:]}' \
    'r:|=*' 'l:|=* r:|=*'
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"
zstyle ':completion:*' special-dirs true
zstyle ':completion:*' use-cache yes
zstyle ':completion:*' cache-path "$ZSH_CACHE/completion"

# --- Tools ---------------------------------------------------------------------------------

# Ctrl+T, Alt+C and ** completion; ~/.fzf/bin is on PATH above
cached_init fzf fzf --zsh

# fd lists files 3-5x faster than fzf's own walker; skipping caches and .gitignore'd paths
# turns ~2.5M entries in ~ into ~650k, so Ctrl+T (and Ctrl+P) in ~ drops from ~3.4 s to ~0.2 s
if (( $+commands[fd] )); then
    _fzf_skip=(.git node_modules .cache .gradle .cargo .rustup .npm .m2 .var .bun snap)
    _fzf_fd="fd --hidden --follow ${(j: :)${(@)_fzf_skip/#/--exclude }}"
    export FZF_CTRL_T_COMMAND=$_fzf_fd FZF_ALT_C_COMMAND="$_fzf_fd --type d"
    unset _fzf_skip _fzf_fd
fi

# fnm env is per shell (it creates a multishell dir), so it can't be cached
(( $+commands[fnm] )) &&
    eval "$(fnm env --use-on-cd --version-file-strategy=recursive --shell zsh)"

cached_init zoxide zoxide init zsh

# After fzf, so atuin takes ^R; the up arrow keeps the prefix search above.
# Its init would spawn `atuin uuid` (~40 ms) for the session id; read one from the kernel instead.
if [[ -z $ATUIN_SESSION || $ATUIN_SHLVL != $SHLVL ]] && [[ -r /proc/sys/kernel/random/uuid ]]; then
    export ATUIN_SESSION=${$(</proc/sys/kernel/random/uuid)//-} ATUIN_SHLVL=$SHLVL
fi
cached_init atuin atuin init zsh --disable-up-arrow
# Atuin's suggestion strategy spawns `atuin search` on every keystroke; zsh history is instant
ZSH_AUTOSUGGEST_STRATEGY=(history)

[ -s "$BUN_INSTALL/_bun" ] && source "$BUN_INSTALL/_bun"
[ -f /etc/zsh_command_not_found ] && source /etc/zsh_command_not_found

# --- Plugins -------------------------------------------------------------------------------

# Cloned by scripts/install.sh. Update them with:
#   for p in $ZSH_PLUGINS/*/.git(:h); git -C $p pull --ff-only
source "$ZSH_PLUGINS/zsh-autosuggestions/zsh-autosuggestions.zsh"
source "$ZSH_PLUGINS/fzf-git/fzf-git.sh"
# Alt+Left/Right walk back and forward through visited dirs; Alt+Up/Down go to parent/child
source "$ZSH_PLUGINS/dirhistory/dirhistory.plugin.zsh"

# --- Prompt --------------------------------------------------------------------------------

# powerlevel10k without a framework, configured here (no ~/.p10k.zsh); its gitstatusd daemon
# computes the git segment in the background, so the prompt never waits on git
POWERLEVEL9K_INSTANT_PROMPT=quiet
POWERLEVEL9K_MODE='nerdfont-complete'

POWERLEVEL9K_ICON_PADDING=none
POWERLEVEL9K_ICON_BEFORE_CONTENT=true
POWERLEVEL9K_TRANSIENT_PROMPT=false

POWERLEVEL9K_LEFT_PROMPT_ELEMENTS=(
    #os_icon
    host
    dir
    vcs
)

POWERLEVEL9K_RIGHT_PROMPT_ELEMENTS=(
    status
    #ram
    command_execution_time
    time
)

COLOR1='black'
COLOR2='#BBBBBB'
VERDE='#24AF89'
AZUL='#559EF9'

POWERLEVEL9K_FOREGROUND=$COLOR1
POWERLEVEL9K_BACKGROUND=$COLOR2

POWERLEVEL9K_LEFT_PROMPT_FIRST_SEGMENT_START_SYMBOL='▒▓'
POWERLEVEL9K_LEFT_SEGMENT_SEPARATOR='\uE0BC'
POWERLEVEL9K_LEFT_PROMPT_LAST_SEGMENT_END_SYMBOL='\uE0B0'

POWERLEVEL9K_RIGHT_PROMPT_FIRST_SEGMENT_START_SYMBOL='\uE0B6'
POWERLEVEL9K_RIGHT_SEGMENT_SEPARATOR='\uE0BA'
POWERLEVEL9K_RIGHT_SUBSEGMENT_SEPARATOR='\uE0BD'
POWERLEVEL9K_RIGHT_PROMPT_LAST_SEGMENT_END_SYMBOL='\uE0B4'

POWERLEVEL9K_HOST_TEMPLATE="󱐋 emanuel"

POWERLEVEL9K_FOLDER_ICON=''
POWERLEVEL9K_HOME_SUB_ICON=''
POWERLEVEL9K_DIR_HOME_SUBFOLDER_ICON=''
POWERLEVEL9K_DIR_ETC_ICON=''
POWERLEVEL9K_DIR_HOME_ICON=''
POWERLEVEL9K_DIR_FOREGROUND=$COLOR2
POWERLEVEL9K_DIR_BACKGROUND=$COLOR1
POWERLEVEL9K_SHORTEN_STRATEGY='truncate_to_beggining'
POWERLEVEL9K_SHORTEN_DIR_LENGTH=2

POWERLEVEL9K_VCS_GIT_ICON=''
POWERLEVEL9K_VCS_GITHUB_ICON=''
POWERLEVEL9K_VCS_CLEAN_BACKGROUND=$VERDE
POWERLEVEL9K_VCS_UNTRACKED_BACKGROUND=$AZUL
POWERLEVEL9K_VCS_MODIFIED_BACKGROUND=$AZUL

POWERLEVEL9K_STATUS_OK=false
POWERLEVEL9K_STATUS_ERROR=true
POWERLEVEL9K_STATUS_ERROR_BACKGROUND='red3'
POWERLEVEL9K_STATUS_ERROR_FOREGROUND='yellow'
POWERLEVEL9K_STATUS_ERROR_VISUAL_IDENTIFIER_EXPANSION=''

POWERLEVEL9K_COMMAND_EXECUTION_TIME_THRESHOLD=0.5
POWERLEVEL9K_COMMAND_EXECUTION_TIME_PRECISION=1
POWERLEVEL9K_COMMAND_EXECUTION_TIME_FOREGROUND=$COLOR2
POWERLEVEL9K_COMMAND_EXECUTION_TIME_BACKGROUND=$COLOR1

POWERLEVEL9K_TIME_FORMAT='%D{%H:%M}'

source "$ZSH_PLUGINS/powerlevel10k/powerlevel10k.zsh-theme"

# --- Aliases -------------------------------------------------------------------------------

alias ls='ls --color=tty'
alias l='ls -lah'
alias ll='ls -lh'
alias la='ls -lAh'

alias ...='../..'
alias ....='../../..'

alias x='ouch decompress'
alias extract='ouch decompress'

# --- Functions -----------------------------------------------------------------------------

mkcd() {
    mkdir -p "$*" && cd "$*"
}

# Live ripgrep search with preview; Enter opens the match in vim
rgfzf() {
    local rg_prefix="rg --column --line-number --no-heading --color=always --smart-case "
    : | fzf --ansi --disabled --query "${*:-}" \
        --bind "start:reload:$rg_prefix {q}" \
        --bind "change:reload:sleep 0.1; $rg_prefix {q} || true" \
        --delimiter : \
        --preview 'batcat --color=always {1} --highlight-line {2}' \
        --preview-window 'up,60%,border-bottom,+{2}+3/3,~3' \
        --bind 'enter:become(vim {1} +{2})'
}
zle -N rgfzf
bindkey '^f' rgfzf
bindkey '^P' fzf-file-widget

# --- Local overrides -----------------------------------------------------------------------

# Work and machine-specific config (not versioned)
[ -f ~/.zshrc.local ] && source ~/.zshrc.local
