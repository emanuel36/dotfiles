#!/bin/sh
# Usage: sh shot.sh <topic> -- screenshots localhost:8765/<topic>.html headless (no window) and
# prints the PNG path. Prints nothing and exits 1 when the topic is invalid, the page is not
# served or the screenshot fails.
topic=$1
case $topic in
  '' | *[!A-Za-z0-9_-]*) exit 1 ;;
esac
page="http://localhost:8765/$topic.html"
curl -sf -o /dev/null "$page" || exit 1
dir=/tmp/previews/.shots
mkdir -p "$dir" || exit 1
out="$dir/$topic.png"
rm -f "$out"
google-chrome --headless=new --hide-scrollbars --window-size=1080,1920 \
  --screenshot="$out" "$page" >/dev/null 2>&1 || exit 1
[ -s "$out" ] || exit 1
echo "$out"
