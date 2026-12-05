#!/bin/bash
# Builds the preview window and installs it with its icon and desktop entry under $PREFIX
# (default ~/.local).
set -euo pipefail

app=$(cd "$(dirname "$0")" && pwd)
prefix=${PREFIX:-$HOME/.local}

cd "$app"
cargo build --release -p preview-window
install -Dm755 target/release/preview-window "$prefix/bin/preview-window"
install -Dm644 window/icons/512x512.png \
  "$prefix/share/icons/hicolor/512x512/apps/preview-window.png"
install -Dm644 preview-window.desktop "$prefix/share/applications/preview-window.desktop"
echo "installed to $prefix"
