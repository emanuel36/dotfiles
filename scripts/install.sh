#!/usr/bin/env bash
# Bootstrap a fresh Ubuntu machine with these dotfiles.
# Afterwards: set terminal background to #1C1C1C and select the MesloLGS NF font.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"

sudo apt update
sudo apt install -y curl git tig lnav ripgrep bat vim unzip build-essential coreutils tree \
    htop tmux net-tools gnome-shell-extensions gnome-shell-extension-prefs gnome-tweaks \
    zsh age sqlite3

# Homebrew holds the shell tools apt lacks or ships too old
if ! command -v brew >/dev/null; then
    NONINTERACTIVE=1 bash -c \
        "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi
eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv bash)"
brew install atuin zoxide fnm fd ouch hyperfine

plugins="$HOME/.local/share/zsh/plugins"
mkdir -p "$plugins/dirhistory"
# Guarded so a rerun after a failure doesn't stop on existing clones
[ -d "$plugins/zsh-autosuggestions" ] || git clone --depth 1 \
    https://github.com/zsh-users/zsh-autosuggestions "$plugins/zsh-autosuggestions"
[ -d "$plugins/fzf-git" ] || git clone --depth 1 \
    https://github.com/junegunn/fzf-git.sh "$plugins/fzf-git"
[ -d "$plugins/powerlevel10k" ] || git clone --depth 1 \
    https://github.com/romkatv/powerlevel10k "$plugins/powerlevel10k"
omz=https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master
curl -fsSL -o "$plugins/dirhistory/dirhistory.plugin.zsh" \
    "$omz/plugins/dirhistory/dirhistory.plugin.zsh"
[ -d ~/.fzf ] || git clone --depth 1 https://github.com/junegunn/fzf.git ~/.fzf
~/.fzf/install --bin

media=https://github.com/romkatv/powerlevel10k-media/raw/master
wget -P ~/.local/share/fonts \
    "$media/MesloLGS%20NF%20Regular.ttf" \
    "$media/MesloLGS%20NF%20Bold.ttf" \
    "$media/MesloLGS%20NF%20Italic.ttf" \
    "$media/MesloLGS%20NF%20Bold%20Italic.ttf"

"$repo/scripts/link.sh"

eval "$(fnm env --shell bash)"
fnm install --lts
fnm default lts-latest

if [ -f "$repo/secrets/key.txt" ]; then
    "$repo/scripts/history-restore.sh"
    # Only after a restore: otherwise the weekly backup would replace the real one with a new,
    # nearly empty history
    systemctl --user daemon-reload
    systemctl --user enable --now history-backup.timer
else
    echo "Skipping history: copy the age key from 1Password to $repo/secrets/key.txt," \
        "then run $repo/scripts/history-restore.sh and enable history-backup.timer"
fi

chsh -s "$(command -v zsh)"
