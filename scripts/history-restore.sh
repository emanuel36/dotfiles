#!/usr/bin/env bash
# Decrypt the backed-up history: zsh's goes before the current ~/.zsh_history, atuin's database
# is restored only where atuin has none yet.
# Meant for a new machine: running it where the history already exists duplicates entries.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
key="${AGE_KEY:-$repo/secrets/key.txt}"
atuin_db="$HOME/.atuin/data/history.db"

tmp="$(mktemp)"
age -d -i "$key" -o "$tmp" "$repo/secrets/zsh_history.age"
[ -f "$HOME/.zsh_history" ] && cat "$HOME/.zsh_history" >> "$tmp"
mv "$tmp" "$HOME/.zsh_history"
echo "Restored zsh history ($(wc -l < "$HOME/.zsh_history") lines)."

# Atuin keeps its data private (0700); the decrypted history must be too
if [ ! -f "$atuin_db" ]; then
    if [ -f "$repo/secrets/atuin_history.gz.age" ]; then
        # Decrypt beside the target and rename, so a failure never leaves a broken database
        (umask 077 && mkdir -p "$(dirname "$atuin_db")" &&
            age -d -i "$key" "$repo/secrets/atuin_history.gz.age" | gunzip > "$atuin_db.tmp" &&
            mv "$atuin_db.tmp" "$atuin_db") || { rm -f "$atuin_db.tmp"; exit 1; }
        echo "Restored atuin history."
    elif command -v atuin >/dev/null; then
        atuin import zsh
    fi
fi
