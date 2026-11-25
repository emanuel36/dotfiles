#!/bin/sh
# SessionStart hook: starts the preview server, and restarts it when its code is newer than the
# running process. Writing a preview opens nothing; wait.py shows it in the server's window.

dir=$(cd "$(dirname "$0")" && pwd)
assets=$(cd "$dir/../assets" && pwd)
url=http://localhost:8765

# Whether pid $1 runs a preview server (pid reuse guard).
ours() {
  [ -n "$1" ] || return 1
  cmd=$(tr '\0' ' ' 2>/dev/null < "/proc/$1/cmdline") || return 1
  cmd=${cmd% }
  case "$cmd" in
    *"$dir/serve.py"* | */skills/previews/scripts/serve.py) return 0 ;;
  esac
  return 1
}

newest=$(stat -c %Y "$dir"/*.py "$assets"/*.html 2>/dev/null | sort -n | tail -1)
if curl -s -o /dev/null "$url/"; then
  # A server older than /state answers it with no JSON `started`: it is stale too.
  started=$(curl -s "$url/state" | python3 -c \
    'import json,sys; print(int(json.load(sys.stdin)["started"]))' 2>/dev/null)
  if [ -n "$started" ] && [ -n "$newest" ] && [ "$started" -ge "$newest" ]; then
    exit 0
  fi
  # Stale: stop the recorded pid, or the one listening on the port when an older server left
  # no pid file, and only if it is a preview server.
  recorded=$(cat /tmp/previews/.server.pid 2>/dev/null)
  listening=$(ss -ltnpH 'sport = :8765' 2>/dev/null | sed -n 's/.*pid=\([0-9]*\).*/\1/p' |
    head -1)
  for pid in "$recorded" "$listening"; do
    if ours "$pid"; then
      kill "$pid"
      # Wait up to 5 s for the port to be free.
      i=0
      while [ "$i" -lt 50 ] && curl -s -o /dev/null "$url/"; do
        sleep 0.1
        i=$((i + 1))
      done
      break
    fi
  done
fi

if ! curl -s -o /dev/null "$url/"; then
  DISPLAY=${DISPLAY:-:0} setsid -f python3 "$dir/serve.py" >/dev/null 2>&1
fi
exit 0
