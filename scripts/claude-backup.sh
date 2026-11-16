#!/usr/bin/env bash
# Pack Claude Code transcripts, prompt history, plans and todos into one compressed archive.
# Usage: claude-backup.sh [output dir], defaulting to the current directory.
set -euo pipefail

out="${1:-.}/claude-transcripts-$(date +%F).tar.zst"

tar -C "$HOME/.claude" -cf - projects history.jsonl plans todos | zstd -T0 -q -o "$out"
echo "Created $out"
