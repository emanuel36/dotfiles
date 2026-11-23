#!/usr/bin/env bash
# Symlink repo files into $HOME, replacing whatever is there. Safe to re-run.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"

while read -r src dest; do
    mkdir -p "$(dirname "$HOME/$dest")"
    ln -sfn "$repo/$src" "$HOME/$dest"
done <<'EOF'
atuin/config.toml               .config/atuin/config.toml
claude/CLAUDE.md                .claude/CLAUDE.md
claude/agents                   .claude/agents
claude/settings.json            .claude/settings.json
claude/statusline.sh            .claude/statusline.sh
devin/keybindings.json          .config/Devin/User/keybindings.json
devin/settings.json             .config/Devin/User/settings.json
ghostty/config                  .config/ghostty/config
ghostty/github-dark             .config/ghostty/themes/github-dark
git/.gitconfig                  .gitconfig
git/ignore                      .config/git/ignore
systemd/history-backup.service  .config/systemd/user/history-backup.service
systemd/history-backup.timer    .config/systemd/user/history-backup.timer
tmux/.tmux.conf                 .tmux.conf
vim/.vimrc                      .vimrc
yazi/init.lua                   .config/yazi/init.lua
yazi/keymap.toml                .config/yazi/keymap.toml
yazi/package.toml               .config/yazi/package.toml
yazi/theme.toml                 .config/yazi/theme.toml
yazi/yazi.toml                  .config/yazi/yazi.toml
zsh/.zshenv                     .zshenv
zsh/.zshrc                      .zshrc
EOF

# Each user-level Claude Code skill is a directory, linked as a whole
mkdir -p "$HOME/.claude/skills"
for skill in "$repo"/claude/skills/*/; do
    ln -sfn "${skill%/}" "$HOME/.claude/skills/$(basename "$skill")"
done

# Keep the model and effort picked in Claude Code out of the committed settings
git -C "$repo" config filter.claude-settings.clean \
    'jq --indent 2 "del(.model, .effortLevel, .modelSettings, .alwaysThinkingEnabled)"'
