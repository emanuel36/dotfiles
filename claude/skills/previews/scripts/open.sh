#!/bin/sh
# SessionStart hook: starts the preview window, and restarts it when the installed binary is
# newer than the running process. Writing a preview opens nothing; wait.py shows it.
# Overrides: PREVIEWS_PORT (8765), PREVIEWS_ROOT (/tmp/previews), PREVIEWS_BIN.

dir=$(cd -P "$(dirname "$0")" && pwd -P)
assets=$(cd -P "$dir/../assets" && pwd -P)
glass=$(cd -P "$dir/../../../design" && pwd -P)/glass.css
port=${PREVIEWS_PORT:-8765}
root=${PREVIEWS_ROOT:-/tmp/previews}
bin=${PREVIEWS_BIN:-$HOME/.local/bin/preview-window}
url=http://localhost:$port

if [ ! -x "$bin" ]; then
  echo "preview-window is not installed; run: bash $(cd -P "$dir/../app" && pwd -P)/install.sh"
  exit 0
fi

# Whether pid $1 runs the preview window or the old Python server (pid reuse guard).
ours() {
  [ -n "$1" ] || return 1
  cmd=$(tr '\0' ' ' 2>/dev/null < "/proc/$1/cmdline") || return 1
  cmd=${cmd% }
  case "$cmd" in
    preview-window | */preview-window) return 0 ;;
    *"$dir/serve.py"* | */skills/previews/scripts/serve.py) return 0 ;;
  esac
  return 1
}

# The server reads shell.html on every request, so only the binary makes it stale.
newest=$(stat -c %Y "$bin" 2>/dev/null)
if curl -s -o /dev/null "$url/"; then
  # A server that is not the window, or older than the binary, is stale.
  started=$(curl -s "$url/state" | python3 -c '
import json, sys
s = json.load(sys.stdin)
print(int(s["started"]) if s.get("app") == "preview-window" else "")' 2>/dev/null)
  if [ -n "$started" ] && [ -n "$newest" ] && [ "$started" -ge "$newest" ]; then
    exit 0
  fi
  listening=$(ss -ltnpH "sport = :$port" 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' |
    head -1)
  if ours "$listening"; then
    kill "$listening"
    # Wait up to 5 s for the port to be free.
    i=0
    while [ "$i" -lt 50 ] && curl -s -o /dev/null "$url/"; do
      sleep 0.1
      i=$((i + 1))
    done
  fi
fi

if [ -n "$DISPLAY" ] && ! curl -s -o /dev/null "$url/"; then
  PREVIEWS_ASSETS=$assets PREVIEWS_GLASS=$glass PREVIEWS_PORT=$port PREVIEWS_ROOT=$root \
    setsid -f "$bin" >/dev/null 2>&1
fi
exit 0
