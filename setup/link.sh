#!/usr/bin/env bash
# Symlink repo files into $HOME, replacing whatever is there. Safe to re-run.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"

while read -r src dest; do
    mkdir -p "$(dirname "$HOME/$dest")"
    ln -sfn "$repo/$src" "$HOME/$dest"
done <<'EOF'
claude/CLAUDE.md                .claude/CLAUDE.md
claude/agents                   .claude/agents
claude/settings.json            .claude/settings.json
claude/statusline.sh            .claude/statusline.sh
editor/.vimrc                   .vimrc
editor/devin/keybindings.json   .config/Devin/User/keybindings.json
editor/devin/settings.json      .config/Devin/User/settings.json
editor/yazi/init.lua            .config/yazi/init.lua
editor/yazi/keymap.toml         .config/yazi/keymap.toml
editor/yazi/package.toml        .config/yazi/package.toml
editor/yazi/theme.toml          .config/yazi/theme.toml
editor/yazi/yazi.toml           .config/yazi/yazi.toml
git/.gitconfig                  .gitconfig
git/ignore                      .config/git/ignore
history/history-backup.service  .config/systemd/user/history-backup.service
history/history-backup.timer    .config/systemd/user/history-backup.timer
shell/.zshenv                   .zshenv
shell/.zshrc                    .zshrc
shell/atuin.toml                .config/atuin/config.toml
terminal/.tmux.conf             .tmux.conf
terminal/ghostty/config         .config/ghostty/config
terminal/ghostty/github-dark    .config/ghostty/themes/github-dark
EOF

# Each user-level Claude Code skill is a directory, linked as a whole
mkdir -p "$HOME/.claude/skills"
for skill in "$repo"/claude/skills/*/; do
    ln -sfn "${skill%/}" "$HOME/.claude/skills/$(basename "$skill")"
done

# Keep the model and effort picked in Claude Code out of the committed settings
git -C "$repo" config filter.claude-settings.clean \
    'jq --indent 2 "del(.model, .effortLevel, .modelSettings, .alwaysThinkingEnabled)"'
