# trending-repos: a history page with every day

## Why

The `trending-repos` skill writes one page a day to `/tmp/trending-repos/today.html`, and the
next day's run replaces it. The user wants to go back to earlier days: browse what trended on a
given day, find a repo seen weeks ago, and keep the ones worth revisiting. The model is the
daily-recap diary: one page, the days in a sidebar on the left, one day at a time on the right.

## Goals

- **Every day on one page:** `~/.dotfiles/trending/index.html` holds every day that has a
  page, newest first in the sidebar, with the open day on the right.
- **Past days rebuilt:** the days in `seen.json` before 2026-12-05 (31 days from 2026-11-02;
  none on 2026-11-20 and 2026-11-21; about 476 repos) get a page each, with summaries written
  again from today's README and numbers.
- **Kept from now on:** each run saves its day for good instead of overwriting `/tmp`.
- **Languages per day:** one stacked bar of the day's languages; clicking a language filters
  the list to it.
- **Favourites:** a star on each repo; a "Favoritos" entry in the sidebar lists every starred
  repo across days.
- **Search:** one field in the sidebar that finds days by repo name or summary text.

## Non-goals

- **No topics, maturity counts or star growth panels.** Shown in an earlier round and dropped
  by the user. The summary keeps its `maturity` field and the one-line facts keep showing it.
- **No history tab or cross-day charts.**
- **No change to sources, the seen list, the cap or the summaries format.**
- **No change to the open-repo detail** (the "Linha única" layout merged on 2026-12-05).

## Anti-goals

- **Not in git:** the history folder is gitignored, like `diary/`. The dotfiles repo is public,
  and a commit per day would bury the real history.
- **No server:** the page is a static file opened from disk, as today.
- **No wrong data:** a rebuilt day must not pretend to know what it cannot (source, rank, stars
  gained that day). Those fields are null and the page says the day was rebuilt.

## Constraints

- Runs unattended from `catch_up.sh` once a day; must keep working with no one to answer.
- Repos are marked seen only after the page opens in Chrome, as today.
- Glass style (`claude/design/glass.css`, `GUIDE.md`), dark, inlined so the page stands alone.
- Favourites live in the browser (`localStorage` of the `file://` origin in Chrome). Clearing
  Chrome's site data loses them; the user accepted that over running a server.

## Approaches

- **A. One page rebuilt from per-day files (chosen).** Each run writes `<day>.json`; the
  renderer rebuilds `index.html` with every day embedded. Same model as the daily-recap diary.
  Search and favourites work across days without a server.
- **B. One page per day plus an index of links.** Lighter pages, but search and favourites
  across days get awkward.
- **C. A small local server.** Favourites saved to a file, but a service to keep running for a
  page read once a day.

The user picked A.

## Design

### Storage

- **Folder:** `~/.dotfiles/trending/`, added to `.gitignore` as `/trending/`.
- **`<day>.json`:** `{"date", "rebuilt": bool, "failed": [...], "left_for_later": N,
  "repos": [...]}`. Repos as `merge()` builds them today: fetch fields without `readme`, plus
  `summary` (or null), sorted by stars.
- **`index.html`:** rebuilt from every `<day>.json` on each run, with the days embedded the way
  `render_recap.py` embeds the diary.
- **`/tmp/trending-repos/`** stays the scratch folder for `repos.json` and `summaries.json`.
  `today.json` and `today.html` go away.

### Rendering (`render_page.py`)

- `render_page.py REPOS SUMMARIES` merges into today's `<day>.json` (a second run the same day
  adds to it, as today), rebuilds `index.html`, opens `index.html#<day>` in Chrome, then marks
  the repos seen. It also writes `failed` and `left_for_later` from the fetch output.
- `render_page.py --day YYYY-MM-DD REPOS SUMMARIES` writes that day with `rebuilt: true`,
  rebuilds the page, and neither opens Chrome nor marks anything seen.
- `render_page.py --rebuild` only rebuilds `index.html`.
- `render_page.py --open` opens `index.html` at the newest day.

### Page (`assets/page.html`)

Layout approved in preview round 2 ("Com linha de resumo"):

- **Sidebar** (copied from the diary): search field; a "Favoritos" row with the count; days
  grouped by month, each with weekday, a meter against the busiest day and the repo count; the
  open day highlighted. The selected day is in the URL hash.
- **Header:** the weekday and date as eyebrow, title "Em alta hoje" for today and the date for
  other days, then one summary line: `N repositórios novos · <sources>` and, in orange, any
  failed source (`Trendshift falhou`). A rebuilt day says `refeito em <date>` instead of the
  sources.
- **Languages panel:** full width of the list; a stacked bar plus a legend with counts, null
  language as "Outra". Clicking a segment or legend item shows only that language's repos;
  clicking it again or "Mostrar todas" clears the filter. The filter resets when the day
  changes.
- **List:** the current collapsed rows and "Linha única" detail, unchanged, plus a star toggle
  at the end of each row. Rebuilt days show no "+N hoje".
- **Favoritos view:** the same list layout with every starred repo, newest day first; the
  languages panel works on it too.
- **Search:** like the diary: the sidebar keeps the days whose repo names or summary text
  contain every word, with a matching snippet.
- **Narrow screens:** the diary's rule (sidebar stacks above the content at ≤900px).

### Rebuilding past days

- **`trending.py refetch DAY`** prints the fetch output for the repos `seen.json` dates to that
  day: `enrich()` on each name, with `source`, `rank` and `gained` null. A repo GitHub no
  longer has keeps its name with null fields and an empty README.
- **`scripts/backfill.sh`** loops over the days in `seen.json` that have no `<day>.json`,
  oldest first. Per day: `refetch` into `/tmp/trending-repos/backfill/<day>.repos.json`, one
  unattended `claude -p` run of the skill to write the summaries, then `render_page.py --day`.
  Runs in the background with a log in the state folder; a day that fails is left without a
  file, so running the script again retries it.
- **Today is never rebuilt:** the loop skips the current day, so a rebuilt day and a real run
  never merge into one file.
- **2026-12-05 is migrated, not rebuilt:** a one-off step converts
  `/tmp/trending-repos/today.json` into `2026-12-05.json` with `rebuilt: false`, keeping its real
  sources and summaries, before the backfill runs (my call).
- Run once by hand after the change merges; not wired into the session-start hook.

### Skill text

`SKILL.md` describes the history page, the folder, `--day`, `--rebuild` and `backfill.sh`, and
points "já vi esse repo?" at the page search as well as `seen.json`.

## Left to the builder

- How `index.html` embeds the days (one JSON blob, as the diary does, is fine).
- The `localStorage` key and shape for favourites.
- How the skill's summary step reads a large day file in the backfill (in parts, as today).
- Tests: extend `test_render_page.py` and `test_trending.py` for the day file, `--day`,
  `--rebuild` and `refetch`.
