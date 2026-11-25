# --- 1. Instant prompt ---------------------------------------------------------------------
# Draws the cached prompt right away while the rest loads. Keep it first; anything that asks for
# input must go above it.
if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
    source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
fi

# Interactive zsh config. First-time setup on a new machine: ~/.dotfiles/setup/install.sh
#
#   1. Instant prompt          6. Tools (fzf, fnm, zoxide, atuin)
#   2. Startup cache           7. Plugins
#   3. Environment and PATH    8. Keys
#   4. Options and history     9. Aliases and functions
#   5. Completion             10. Prompt (prompt.zsh) and local overrides
#
# Order matters: the cache comes before any tool, the Emacs keymap before tools bind keys,
# completion before plugins, fzf before atuin (atuin takes Ctrl+R), the autosuggest strategy
# after atuin, local overrides last.

# --- 2. Startup cache ----------------------------------------------------------------------
# Sources the init script a tool prints, cached until the tool's binary or the command changes;
# startup takes ~67 ms instead of ~215 ms. The cache's first line records the command, and a
# failed run keeps the old cache.
# Usage: cached_init <name> <command...>
ZSH_PLUGINS="$HOME/.local/share/zsh/plugins"
ZSH_CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/zsh"
[[ -d $ZSH_CACHE ]] || mkdir -p "$ZSH_CACHE"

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

# --- 3. Environment and PATH ---------------------------------------------------------------
export EDITOR=vim
export BUN_INSTALL="$HOME/.bun"

# Sets HOMEBREW_*, MANPATH and fpath; its PATH entries are reordered below
cached_init brew /home/linuxbrew/.linuxbrew/bin/brew shellenv zsh

# -U drops duplicates (first occurrence wins); (N) drops dirs that don't exist
typeset -U path PATH
path=(
    $HOME/.npm-global/bin(N)
    $HOME/.local/bin
    $HOME/.fzf/bin(N)
    /home/linuxbrew/.linuxbrew/{bin,sbin}(N)
    $BUN_INSTALL/bin(N)
    /usr/local/bin
    $path
)

# Tied to an array so nested shells don't repeat the entry; ${...:#} drops empty entries, which
# would make the loader search the current directory
typeset -TUx LD_LIBRARY_PATH ld_library_path
ld_library_path=($HOME/.local/lib ${ld_library_path:#})

# --- 4. Options and history ----------------------------------------------------------------
HISTFILE=~/.zsh_history
HISTSIZE=1100000
SAVEHIST=1000000
setopt extended_history hist_expire_dups_first hist_ignore_dups hist_ignore_space \
    hist_verify share_history

setopt auto_cd auto_pushd pushd_ignore_dups pushd_minus interactive_comments rm_star_silent

# Word motions stop at any punctuation
WORDCHARS=''

# Emacs keymap, set before tools bind keys into the main keymap; an EDITOR=vim inherited from
# the environment would otherwise start zsh in vi mode
bindkey -e

# --- 5. Completion -------------------------------------------------------------------------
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

# --- 6. Tools ------------------------------------------------------------------------------
# fzf: Ctrl+T, Alt+C and **<Tab>. fd lists files 3-5x faster than fzf's own walker; skipping
# caches and .gitignore'd paths turns ~2.5M entries in ~ into ~650k (Ctrl+T in ~: 3.4 s -> 0.2 s)
cached_init fzf fzf --zsh
if (( $+commands[fd] )); then
    () {
        local skip=(.git node_modules .cache .gradle .cargo .rustup .npm .m2 .var .bun snap)
        local fd_cmd="fd --hidden --follow ${(j: :)${(@)skip/#/--exclude }}"
        export FZF_CTRL_T_COMMAND=$fd_cmd FZF_ALT_C_COMMAND="$fd_cmd --type d"
    }
fi

# fnm: switches node version from .nvmrc on cd. Its env is per shell (it creates a multishell
# dir), so it can't be cached
(( $+commands[fnm] )) &&
    eval "$(fnm env --use-on-cd --version-file-strategy=recursive --shell zsh)"

# zoxide: z and zi
cached_init zoxide zoxide init zsh

# atuin: Ctrl+R, after fzf so it takes the key; the arrows keep the prefix search (section 8).
# Its init would spawn `atuin uuid` (~40 ms) for the session id; read one from the kernel instead
if [[ -z $ATUIN_SESSION || $ATUIN_SHLVL != $SHLVL ]] && [[ -r /proc/sys/kernel/random/uuid ]]; then
    export ATUIN_SESSION=${$(</proc/sys/kernel/random/uuid)//-} ATUIN_SHLVL=$SHLVL
fi
cached_init atuin atuin init zsh --disable-up-arrow

[ -s "$BUN_INSTALL/_bun" ] && source "$BUN_INSTALL/_bun"
[ -f /etc/zsh_command_not_found ] && source /etc/zsh_command_not_found

# --- 7. Plugins ----------------------------------------------------------------------------
# Cloned by setup/install.sh. Update them with:
#   for p in $ZSH_PLUGINS/*/.git(:h); git -C $p pull --ff-only

# Gray suggestion from history. Must come after atuin's init, which adds its own strategy; that
# one spawns `atuin search` on every keystroke
ZSH_AUTOSUGGEST_STRATEGY=(history)
source "$ZSH_PLUGINS/zsh-autosuggestions/zsh-autosuggestions.zsh"
# Ctrl+G Ctrl+<key>: pick git files (F), branches (B), commits (H)... with fzf
source "$ZSH_PLUGINS/fzf-git/fzf-git.sh"
source "$ZSH_PLUGINS/dirhistory/dirhistory.plugin.zsh"

# --- 8. Keys -------------------------------------------------------------------------------
# Bindings set elsewhere:
#   Ctrl+R            atuin history search (tools)
#   Ctrl+T, Alt+C     fzf file and directory search (tools)
#   Ctrl+G Ctrl+<key> fzf-git (plugins)
#   Alt+arrows        dirhistory: back, forward, parent, child (plugins)

# Home, End, Delete and Ctrl+arrows as terminals send them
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

# Ctrl+F live text search (rgfzf, section 9); Ctrl+P file search like Ctrl+T
zle -N rgfzf
bindkey '^F' rgfzf
bindkey '^P' fzf-file-widget

# --- 9. Aliases and functions --------------------------------------------------------------
alias ls='ls --color=tty'
alias l='ls -lah'
alias ll='ls -lh'
alias la='ls -lAh'

alias ...='../..'
alias ....='../../..'

alias x='ouch decompress'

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

# --- 10. Prompt and local overrides --------------------------------------------------------
source "${${(%):-%x}:A:h}/prompt.zsh"

# Work and machine-specific config (not versioned)
[ -f ~/.zshrc.local ] && source ~/.zshrc.local
