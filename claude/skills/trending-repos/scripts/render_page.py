#!/usr/bin/env python3
"""Keep a page per day of trending repositories and rebuild the history page with every day.

Merges the repositories from `trending.py fetch` with Claude's summaries into
HISTORY/<day>.json and rebuilds HISTORY/index.html from every day file, from assets/page.html,
with the shared Glass stylesheet (claude/design/glass.css) inlined so the page stands alone.
A second run on the same day adds its repos to that day. HISTORY is $TRENDING_HISTORY, by
default ~/.dotfiles/trending (gitignored).

A day file holds:

    {"date": "YYYY-MM-DD", "rebuilt": false, "failed": ["trendshift: ..."],
     "left_for_later": 0, "repos": [... fetch fields without "readme", plus "summary" ...]}

"rebuilt" marks a past day written again by backfill.sh: its repos have no source, rank or
stars gained that day.

The summaries file holds one entry per repository Claude summarized, in Portuguese:

    {"owner/repo": {
      "what": "Two or three sentences on the problem it solves and how.",
      "who": "Who it is for.",
      "alternatives": "Like X, but Y." or null,
      "maturity": one of MATURITIES,
      "translated_from": "chinês" or null     # the README's language, unless pt or en
    }}

A repository with no entry still goes on the page, with its GitHub description. An entry for a
repository that is not in the fetch output, or with a missing field, exits with an error and
writes nothing.

Today's repos are marked seen only once Chrome was launched: when it cannot be (no display),
the day is written, nothing is marked, and the exit status is 1, so the session-start hook
retries.

Usage:
    render_page.py REPOS_JSON SUMMARIES_JSON           today: write, open, mark seen
    render_page.py --day YYYY-MM-DD REPOS_JSON SUMMARIES_JSON
                                                       a past day: write only
    render_page.py --rebuild                           rebuild index.html
    render_page.py --open                              open the newest day
"""

import datetime
import json
import os
import pathlib
import subprocess
import sys

import trending

SKILL = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "assets" / "page.html"
GLASS = SKILL.parent.parent / "design" / "glass.css"
MATURITIES = ("protótipo", "beta", "pronto para uso", "educacional")
TEXT_FIELDS = ("what", "who")
OPTIONAL_FIELDS = ("alternatives", "translated_from")


def history():
    return pathlib.Path(os.environ.get("TRENDING_HISTORY",
                                       pathlib.Path.home() / ".dotfiles" / "trending"))


def check(summaries, names):
    """Lists the ways the summaries do not fit the fetched repositories."""
    if not isinstance(summaries, dict):
        return ["the summaries file must be an object keyed by owner/repo"]
    problems = []
    for name, summary in summaries.items():
        if name not in names:
            problems.append(f"{name} is not in the fetched repositories")
            continue
        if not isinstance(summary, dict):
            problems.append(f"{name}: the summary must be an object")
            continue
        problems += [f"{name}: '{field}' must be a non-empty string" for field in TEXT_FIELDS
                     if not isinstance(summary.get(field), str) or not summary[field].strip()]
        problems += [f"{name}: '{field}' must be a string or null" for field in OPTIONAL_FIELDS
                     if not isinstance(summary.get(field), (str, type(None)))]
        if summary.get("maturity") not in MATURITIES:
            problems.append(f"{name}: 'maturity' must be one of {MATURITIES}")
    return problems


def merge(repos, summaries, day, previous, *, rebuilt=False, failed=(), left_for_later=0):
    """Returns a day's page data: the repositories with their summaries, by stars.

    Args:
        repos: the "repos" list printed by `trending.py fetch` or `refetch`.
        summaries: Claude's summaries, by owner/repo.
        day: the day, as YYYY-MM-DD.
        previous: that day's saved data from an earlier run, or None.
        rebuilt: whether the day is written again after the fact.
        failed: the sources that failed in this run, as the fetch output lists them; an
            earlier run's failures are dropped, since this run tried those sources again.
        left_for_later: how many repos the fetch left out over the cap.

    Returns:
        {"date", "rebuilt", "failed", "left_for_later", "repos"}, each repo without its
        README and with its summary or None, sorted by stars, unknown stars last.
    """
    problems = check(summaries, {repo["name"] for repo in repos})
    if problems:
        sys.exit("Summaries do not match the repositories:\n  " + "\n  ".join(problems))
    page = {}
    if previous and previous.get("date") == day:
        page = {repo["name"]: repo for repo in previous["repos"]}
        rebuilt = rebuilt and previous.get("rebuilt", True)
    for repo in repos:
        entry = {key: value for key, value in repo.items() if key != "readme"}
        page[repo["name"]] = {**entry, "summary": summaries.get(repo["name"])}
    ordered = sorted(page.values(), key=lambda repo: (repo["stars"] is None, -(repo["stars"] or 0)))
    return {"date": day, "rebuilt": rebuilt, "failed": list(failed),
            "left_for_later": left_for_later, "repos": ordered}


def write_atomic(path, text):
    """Writes a file through a temporary one, so a reader never sees it half written."""
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text)
    os.replace(temporary, path)


def day_files():
    """The day files in the history folder, newest first."""
    return sorted(history().glob("????-??-??.json"), reverse=True)


def save_day(page):
    """Saves a day's data to the history folder; returns the file's path."""
    directory = history()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{page['date']}.json"
    write_atomic(path, json.dumps(page, ensure_ascii=False, indent=1))
    return path


def load_day(day):
    try:
        return json.loads((history() / f"{day}.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def build_index():
    """Rebuilds index.html with every day in the history folder; returns its path."""
    days = []
    for path in day_files():
        try:
            day = json.loads(path.read_text())
        except json.JSONDecodeError:
            continue
        # One broken file must not blank the whole page.
        if isinstance(day, dict) and isinstance(day.get("repos"), list) and day.get("date"):
            days.append(day)
    # No "<" at all in the injected data: "</script>" would close the page's script tag and
    # "<!--<script" would keep the real closing tag from ending it.
    data = json.dumps(days, ensure_ascii=False).replace("<", "\\u003c")
    history().mkdir(parents=True, exist_ok=True)
    path = history() / "index.html"
    html = TEMPLATE.read_text().replace("/*__GLASS__*/", GLASS.read_text())
    write_atomic(path, html.replace("/*__DAYS__*/null", data))
    return path


def open_page(path, day=None):
    """Opens the page in Chrome at a day; returns False when Chrome cannot be launched."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    url = path.as_uri() + (f"#{day}" if day else "")
    try:
        subprocess.Popen(["google-chrome", url], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


def write_day(args, day, rebuilt):
    """Merges a fetch output and its summaries into a day file; returns the day's data."""
    fetched = json.loads(pathlib.Path(args[0]).read_text())
    summaries = json.loads(pathlib.Path(args[1]).read_text())
    page = merge(fetched["repos"], summaries, day, load_day(day), rebuilt=rebuilt,
                 failed=fetched.get("failed", []),
                 left_for_later=fetched.get("left_for_later", 0))
    save_day(page)
    return page


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--rebuild"]:
        print(build_index())
        return
    if args == ["--open"]:
        files = day_files()
        if not files:
            sys.exit("There is no day in the history yet.")
        path = build_index()
        if not open_page(path, files[0].stem):
            sys.exit(f"Chrome could not be launched; the page is at {path}")
        print(path)
        return
    if args[:1] == ["--day"] and len(args) == 4:
        try:
            day = datetime.date.fromisoformat(args[1]).isoformat()
        except ValueError:
            sys.exit(f"Not a day: {args[1]}")
        write_day(args[2:], day, rebuilt=True)
        build_index()
        print(history() / f"{day}.json")
        return
    if len(args) != 2:
        sys.exit(__doc__)
    today = datetime.date.today().isoformat()
    page = write_day(args, today, rebuilt=False)
    path = build_index()
    if not open_page(path, today):
        sys.exit(f"Chrome could not be launched, so nothing was marked as seen: {path}")
    trending.mark_seen([repo["name"] for repo in page["repos"]])
    print(path)


if __name__ == "__main__":
    main()
