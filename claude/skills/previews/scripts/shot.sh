#!/bin/sh
# Usage: sh shot.sh <topic> -- screenshots localhost:8765/<topic>.html headless (no window), one
# PNG per variant (or one for a page with none), and prints every PNG path, one per line.
# Exits 1 when the topic is invalid, the page is not served or any screenshot fails.
# Overrides: PREVIEWS_PORT (8765), PREVIEWS_ROOT (/tmp/previews).
topic=$1
case $topic in
  '' | *[!A-Za-z0-9_-]*) exit 1 ;;
esac
base="http://localhost:${PREVIEWS_PORT:-8765}/$topic.html"
html=$(curl -sf "$base") || exit 1
dir=${PREVIEWS_ROOT:-/tmp/previews}/.shots
mkdir -p "$dir" || exit 1
# Ids also matched in CSS or script text would repeat; keep the first of each.
ids=$(printf '%s' "$html" | grep -o 'data-variant="[^"]*"' | sed 's/^data-variant="//; s/"$//' |
  awk '!s[$0]++')
[ -n "$ids" ] || ids=-
failed=0
for id in $ids; do
  case $id in
    *[!A-Za-z0-9_-]*) failed=1; continue ;;
  esac
  if [ "$id" = - ]; then
    out="$dir/$topic.png"
    page=$base
  else
    out="$dir/$topic-$id.png"
    page="$base?variant=$id"
  fi
  rm -f "$out"
  google-chrome --headless=new --hide-scrollbars --window-size=1080,1920 \
    --screenshot="$out" "$page" >/dev/null 2>&1
  if [ -s "$out" ]; then echo "$out"; else failed=1; fi
done
exit $failed
