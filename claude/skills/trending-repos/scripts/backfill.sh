#!/usr/bin/env bash
# Rebuild the history page's past days: one day file per day in the seen list that has none.
#
# For each day in seen.json, oldest first, skipping today and the days that already have
# $history/<day>.json: trending.py refetch writes the day's repos (today's GitHub numbers and
# README, no source, rank or stars gained that day) to $workdir/backfill/<day>.repos.json, an
# unattended `claude -p` run of the trending-repos skill writes their summaries, and
# render_page.py --day saves the day as rebuilt and rebuilds index.html. Nothing is opened or
# marked seen. Up to $TRENDING_JOBS days (default 4) run at once; index.html is rebuilt once more
# at the end, since days finishing together can each miss the other on the page. A day that
# fails is logged and left without a file, so running the script again retries it. Runs in the
# foreground; start it in the background to keep the terminal. The log is in
# $state/backfill.log.
#
# TRENDING_DRY_RUN=1 prints each day's command instead of running it.
set -euo pipefail

skill="$HOME/.claude/skills/trending-repos"
state="${XDG_STATE_HOME:-$HOME/.local/state}/trending-repos"
history="${TRENDING_HISTORY:-$HOME/.dotfiles/trending}"
workdir="${TRENDING_WORKDIR:-/tmp/trending-repos}/backfill"
today=$(date +%F)
dry="${TRENDING_DRY_RUN:-}"
jobs_max="${TRENDING_JOBS:-4}"

mkdir -p "$state" "$workdir"
exec 9> "$state/backfill.lock"
flock -n 9 || { echo "backfill.sh is already running" >&2; exit 1; }
[[ -n "$dry" ]] || exec >> "$state/backfill.log" 2>&1

# One day: refetch, summarize with an unattended run, save. Its output is held in a file and
# appended to the log when the day ends, so days running together do not interleave lines.
backfill_day() {
    local day="$1" repos="$workdir/$1.repos.json" summaries="$workdir/$1.summaries.json"
    local render="python3 $skill/scripts/render_page.py --day $day $repos $summaries"
    local prompt="Use the trending-repos skill. This is an unattended backfill of the past day \
$day: the repositories are already fetched in $repos. Write their summaries to $summaries, then \
build the day with exactly this command: $render"
    local command=(
        claude -p "$prompt"
        --permission-mode dontAsk
        --allowedTools
        "Skill(trending-repos)"
        # "//" makes the path absolute; Edit rules also cover the Write tool.
        "Read(/$workdir/**)" "Edit(/$workdir/**)"
        "Bash($render)"
    )
    if [[ -n "$dry" ]]; then
        printf '%q ' "${command[@]}"
        echo
        return 0
    fi
    echo "== $(date -Is) $day"
    rm -f "$summaries"
    if ! python3 "$skill/scripts/trending.py" refetch "$day" > "$repos"; then
        echo "== $day: refetch failed"
        return 0
    fi
    (cd "$workdir" && TRENDING_RUN=1 "${command[@]}" < /dev/null) || echo "== $day: claude failed"
    [[ -e "$history/$day.json" ]] || echo "== $day: no day file written"
}

for day in $(jq -r '[.[]] | unique | .[]' "$state/seen.json"); do
    [[ "$day" == "$today" || -e "$history/$day.json" ]] && continue
    if [[ -n "$dry" ]]; then
        backfill_day "$day"
        continue
    fi
    while (( $(jobs -rp | wc -l) >= jobs_max )); do
        wait -n || true
    done
    {
        backfill_day "$day" > "$workdir/$day.log" 2>&1
        cat "$workdir/$day.log"
        rm -f "$workdir/$day.log"
    } &
done
wait || true
[[ -n "$dry" ]] || python3 "$skill/scripts/render_page.py" --rebuild > /dev/null
echo "== $(date -Is) done"
