#!/usr/bin/env bash
# Encrypt ~/.zsh_history and the atuin database into the repo. Needs only the public key, so it
# runs anywhere.
# Usage: history-backup.sh [--commit]
#   --commit  for the weekly timer: skip when nothing changed since the last run, commit only the
#             backup files on master, and push only when every unpushed commit is a backup one.
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
recipient="$repo/secrets/recipient.txt"
atuin_db="$HOME/.atuin/data/history.db"
zsh_out="secrets/zsh_history.age"
atuin_out="secrets/atuin_history.gz.age"
state="${XDG_STATE_HOME:-$HOME/.local/state}/history-backup/last.sha256"
subject="chore(secrets): update shell history backup"
commit=false
[ "${1:-}" = --commit ] && commit=true

if $commit; then
    branch=$(git -C "$repo" symbolic-ref --short -q HEAD || true)
    if [ "$branch" != master ]; then
        echo "Skipped: the repo is on '${branch:-detached HEAD}', not master."
        exit 0
    fi
    if ! git -C "$repo" diff --cached --quiet; then
        echo "Skipped: the repo has staged changes."
        exit 0
    fi
    for op in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD REBASE_HEAD; do
        if git -C "$repo" rev-parse -q --verify "$op" >/dev/null; then
            echo "Skipped: a merge, cherry-pick, revert or rebase is in progress."
            exit 0
        fi
    done
fi

# Push only backup commits: a run whose push failed (no network at boot) is retried next time,
# while any other unpushed work leaves the push to the user
push_backups() {
    if ! git -C "$repo" fetch -q origin master; then
        echo "Not pushed: fetch failed; the next run retries."
        return
    fi
    local behind other
    behind=$(git -C "$repo" rev-list --count HEAD..origin/master)
    other=$(git -C "$repo" log --format=%s origin/master..HEAD | grep -cvxF "$subject" || true)
    if [ "$behind" -ne 0 ] || [ "$other" -ne 0 ]; then
        echo "Not pushed: $other other unpushed commits, $behind behind origin; push by hand."
    elif [ "$(git -C "$repo" rev-list --count origin/master..HEAD)" -eq 0 ]; then
        :
    elif git -C "$repo" push -q origin master; then
        echo "Pushed to origin/master."
    else
        echo "Not pushed: push failed; the next run retries."
    fi
}

tmp="$(umask 077 && mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

if [ -f "$atuin_db" ]; then
    # VACUUM INTO reads in one transaction, so the copy is consistent while shells write to the
    # database; with gzip it shrinks from ~6 MB to ~1.6 MB, since git can't delta an encrypted file
    sqlite3 "$atuin_db" "VACUUM INTO '$tmp/history.db'"
fi

# age output differs on every run, so compare the plain inputs to skip a no-op commit
inputs=("$HOME/.zsh_history")
[ -f "$tmp/history.db" ] && inputs+=("$tmp/history.db")
sum=$(cat "${inputs[@]}" | sha256sum | cut -d' ' -f1)
if $commit && [ -f "$state" ] && [ "$(cat "$state")" = "$sum" ]; then
    echo "Skipped: history unchanged since the last backup."
    push_backups
    exit 0
fi

age -R "$recipient" -o "$repo/$zsh_out" "$HOME/.zsh_history"
echo "Updated $zsh_out"
if [ -f "$tmp/history.db" ]; then
    gzip -9 -n -c "$tmp/history.db" | age -R "$recipient" -o "$repo/$atuin_out"
    echo "Updated $atuin_out"
fi

if ! $commit; then
    echo "Commit the files above to save the backup."
    exit 0
fi

cd "$repo"
files=("$zsh_out")
[ -f "$atuin_out" ] && files+=("$atuin_out")
git add -- "${files[@]}"
git commit -q -m "$subject" -- "${files[@]}"
mkdir -p "$(dirname "$state")"
echo "$sum" > "$state"
echo "Committed $(git rev-parse --short HEAD)."

push_backups
