# dotfiles

Personal configuration for Ubuntu with GNOME. Files are grouped by area, and `setup/link.sh`
symlinks them into the home directory, so edits show up in the repository right away.

| Directory | What it holds |
|---|---|
| `shell/` | zsh and Atuin |
| `terminal/` | Ghostty and tmux |
| `editor/` | vim, yazi and Devin |
| `git/` | Git config, aliases and hooks |
| `claude/` | Claude Code instructions, settings, agents, skills and the Glass style |
| `history/` | Encrypted shell history and its weekly backup |
| `setup/` | Install script, link map and the apt package list |
| `docs/` | Design docs and plans for the Claude Code skills |

## Contents

1. [Setup](#setup)
2. [Shell (zsh)](#shell-zsh)
3. [Terminal (ghostty and tmux)](#terminal-ghostty-and-tmux)
4. [Editor and files (vim, yazi, devin)](#editor-and-files-vim-yazi-devin)
5. [Git](#git)
6. [Claude Code](#claude-code)
7. [Secrets and local files](#secrets-and-local-files)

## Setup

1. Clone into `~/.dotfiles`.
2. To restore shell history, copy the age key from 1Password to `history/key.txt`.
3. Run `setup/install.sh`: apt packages, Homebrew shell tools, zsh plugins, fzf, fonts,
   links, node, history, zsh as login shell.
4. Set the terminal font to MesloLGS NF and the background to `#1C1C1C`.
5. Install yazi with Homebrew, then its plugins with `ya pkg install`.
6. Install by hand what the script skips: `gitleaks` (personal pushes fail without it), `jq`
   (strips the Claude Code model from commits), `xclip`, `gh` and `git-lfs`.

- **New config file:** move it into its area, add it to the map in `setup/link.sh`, run the
  script.
- **New skill:** move it into `claude/skills/` and run `setup/link.sh`. Third-party skills come
  as plugins listed in `claude/settings.json`, installed automatically.
- **History backup:** a weekly systemd timer encrypts the zsh and Atuin history into `history/`,
  commits it on master and pushes when that is the only unpushed commit. Run it now with
  `systemctl --user start history-backup`; see its log with `journalctl --user -u history-backup`.

## Shell (zsh)

Plain zsh without a framework, tuned for a fast start. `shell/.zshrc` holds the config in
numbered sections, in load order: startup cache, environment and PATH, options, completion,
tools, plugins, key bindings, aliases and functions, then the prompt and local overrides. An
index at its top explains the order; the prompt lives in `shell/prompt.zsh`.

- **Prompt:** [powerlevel10k](https://github.com/romkatv/powerlevel10k), configured in
  `shell/prompt.zsh`, with instant prompt: host, directory and git on the left (blue when there are
  changes); exit code, command duration and time on the right.
- **History:** [Atuin](https://atuin.sh), configured in `shell/atuin.toml`, kept local with no sync.
- **Directories:** [zoxide](https://github.com/ajeetdsouza/zoxide) jumps to frequent ones;
  dirhistory walks through the ones visited.
- **Node:** [fnm](https://github.com/Schniz/fnm) switches versions from `.nvmrc` on `cd`.
- **Plugins:** [zsh-autosuggestions](https://github.com/zsh-users/zsh-autosuggestions),
  [fzf-git](https://github.com/junegunn/fzf-git.sh), dirhistory and powerlevel10k, cloned by the
  install script.

| Keys | Action |
|---|---|
| `Ctrl+R` | Search history with Atuin |
| `Ctrl+F` | Live ripgrep search with preview; Enter opens the match in vim |
| `Ctrl+P` / `Ctrl+T` | Find a file with fzf |
| `Alt+←` / `Alt+→` | Previous or next visited directory |
| `Alt+↑` / `Alt+↓` | Parent directory / first subdirectory |
| `z <name>` / `zi` | Jump to a frequent directory / pick one with fzf |
| `x <file>` | Extract any archive (ouch) |
| `mkcd <dir>` | Create a directory and enter it |

## Terminal (ghostty and tmux)

Ghostty uses the GitHub Dark theme with copy on select; tmux copies to the clipboard with `y`
in vi copy mode and keeps a 10k-line history.

| Keys | Action |
|---|---|
| `Alt+Shift+arrows` (ghostty) | New split in that direction |
| `Alt+arrows` | Move between splits or panes |
| `Ctrl+Shift+arrows` (ghostty) | Resize split |
| `Alt+Z` / `Alt+=` / `Alt+Q` (ghostty) | Zoom, equalize, close split |
| `Alt+H` / `Alt+V` (tmux) | Split pane side by side / stacked |
| `Shift+←→` / `Alt+K` (tmux) | Previous or next window / close pane |

## Editor and files (vim, yazi, devin)

| Tool | What it adds |
|---|---|
| vim | airline, gitgutter, rainbow brackets, trailing-whitespace highlight, aurora theme |
| yazi | git status, diff, smart enter, full border, Tokyo Night Storm; pinned in `package.toml` |
| devin | IDE settings and keybindings (VS Code format) |

## Git

| Alias | What it does |
|---|---|
| `git cleanup` | Prunes remote branches and tags, deletes merged or gone branches except `main` and `develop`, submodules included |
| `git sync` | Fast-forwards every local branch to its remote, skipping local commits and worktrees |
| `git sync-remote` | Resets the current branch to its upstream, discarding local changes and commits |

- **No default email:** a repository refuses to commit until a remote sets one.
- **Personal:** `github.com/emanuel36` remotes get the noreply email and personal SSH key.
- **Work:** work remotes get the email and the blocked email domains from `~/.gitconfig.local`.
- **Pre-push check:** in personal repos, blocks those domains and secrets found by gitleaks;
  `--no-verify` skips it.
- **Repo hooks:** personal repos use `git/hooks`, which still runs each repo's own hooks.

## Claude Code

| Part | What it does |
|---|---|
| `CLAUDE.md` | Global instructions: language, output, subagents, code, writing and git rules |
| `settings.json` | Permissions, hooks, plugins; denies reading `~/.ssh`, force pushes, hard resets, `git clean`, `chmod`, `chown` |
| `agents` | `browser`: runs multi-step browser tasks headless and reports back in writing |
| `design` | Glass, the visual style for every HTML page |
| `backup.sh` | Packs Claude Code transcripts, prompt history, plans and todos into one archive |

| Skill | What it does |
|---|---|
| [`daily-recap`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/daily-recap) | Daily work summary for the standup, kept in a local diary |
| [`trending-repos`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/trending-repos) | Page with today's trending GitHub repos not seen yet |
| [`fold-branch`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/fold-branch) | Rewrites a branch into clean commits |
| [`jira-comment`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/jira-comment) | Drafts a Jira comment to edit and approve before posting |
| [`previews`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/previews) | Preview server and the flow for showing an HTML preview and waiting for the choice |
| [`explain-permission`](https://github.com/emanuel36/dotfiles/tree/master/claude/skills/explain-permission) | Explains a permission prompt and how to stop it |

- **At session start:** `daily-recap` fills in the last 7 days that lack a recap,
  `trending-repos` writes the day's page once, and the preview server starts.
- **Plugins:** superpowers, code-review, frontend-design, humanizer, Atlassian, Slack,
  rust-analyzer, clangd, Apollo skills (Rust best practices) and systems-programming (Rust
  async patterns).

## Secrets and local files

- **Shell history:** encrypted with [age](https://age-encryption.org). Backup needs only
  `history/recipient.txt`; restore needs `history/key.txt`, gitignored and kept in 1Password.
  Past jobs (Motorola, Samsung) sit in `history/previous-jobs/` with the same key, unlinked.
- **Work settings:** aliases, VPN, proxy and cloud project live in `~/.zshrc.local`.
- **Claude Code model and effort:** a git filter set by `setup/link.sh` strips them from
  `settings.json` on commit.
- **Work diary:** `diary/`, gitignored.
