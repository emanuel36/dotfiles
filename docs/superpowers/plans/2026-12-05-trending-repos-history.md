# trending-repos history page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the single `/tmp` page of `trending-repos` with a kept, per-day history in
`~/.dotfiles/trending/` and one `index.html` with a day sidebar, a language filter, favourites
and search, and rebuild the past days.

**Architecture:** `render_page.py` writes `<day>.json` and rebuilds `index.html` from every day
file, embedding them as one JSON blob, the way `daily-recap/scripts/render_recap.py` does.
`trending.py refetch DAY` re-enriches a past day's repos from `seen.json`; `backfill.sh` loops
over missing days with one unattended `claude -p` per day.

**Tech Stack:** Python 3 stdlib, unittest (run with pytest), bash, vanilla JS/HTML with the
Glass stylesheet.

**Spec:** `docs/superpowers/specs/2026-12-05-trending-repos-history-design.md`

## Global Constraints

- 100-char lines; Google-style docstrings on non-trivial public functions.
- History folder: `$TRENDING_HISTORY`, default `~/.dotfiles/trending`; gitignored as
  `/trending/`.
- Scratch folder stays `$TRENDING_WORKDIR`, default `/tmp/trending-repos` (repos and summaries).
- Page copy in Portuguese; Glass, dark (`<html lang="pt-BR" class="dark">`), stylesheet inlined.
- Repos marked seen only after Chrome launched; `--day` never opens Chrome or marks seen.
- Rebuilt days: `source`, `rank`, `gained` null; `"rebuilt": true`.
- No topics, maturity panel, star growth or history tab.
- Commits: Conventional Commits, scope `trending-repos`, subject ≤50 chars, end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Work on branch
  `feat/trending-history`; never push.
- Tests: `/usr/bin/python3 -m pytest claude/skills/trending-repos -q -p no:cacheprovider`.

## Review Focus

- **Day file from an older run without `failed`/`rebuilt`:** page treats missing keys as
  `[]`/`false`, no crash. Test in Task 1 (`test_index_tolerates_minimal_day`).
- **Hostile README text in any day:** embedded blob still has exactly one `</script>`. Test in
  Task 1 (existing hostile tests, retargeted to `index.html`).
- **Unknown hash / no days:** page opens the newest day; with no day files `--open` exits with
  an error. Test in Task 1 (`test_open_without_any_day_fails`); hash checked in Task 3.
- **Repo GitHub no longer has:** `refetch` keeps the name with null numbers and empty README.
  Test in Task 2 (`test_refetch_keeps_missing_repo`).
- **Backfill on today or an existing day:** skipped. Test in Task 4 (`TRENDING_DRY_RUN` output).

---

### Task 1: Day files and index in `render_page.py`

**Files:**
- Modify: `claude/skills/trending-repos/scripts/render_page.py`
- Modify: `claude/skills/trending-repos/scripts/test_render_page.py`
- Modify: `.gitignore` (add `/trending/` under the diary entry, comment `# trending history`)

**Interfaces:**
- Produces:
  - `history() -> pathlib.Path`: `$TRENDING_HISTORY` or `~/.dotfiles/trending`.
  - `merge(repos, summaries, day, previous, *, rebuilt=False, failed=(), left_for_later=0)
    -> dict`: returns `{"date", "rebuilt", "failed", "left_for_later", "repos"}`; merges with
    `previous` only when `previous["date"] == day`; `failed` is the union (order kept),
    `left_for_later` the latest value; `rebuilt` is `rebuilt and previous.get("rebuilt", True)`.
  - `save_day(page) -> pathlib.Path`: writes `history()/<date>.json` (indent=1,
    ensure_ascii=False).
  - `build_index() -> pathlib.Path`: reads every `history()/????-??-??.json`, newest first,
    writes `history()/index.html` from `assets/page.html`, replacing `/*__GLASS__*/` and
    `/*__DAYS__*/null` (a JSON list of day objects, every `<` escaped as `\u003c`, as today).
  - `open_page(path, day=None) -> bool`: opens `file://<path>#<day>` (or no hash).
  - CLI: `REPOS SUMMARIES` (today; open; mark seen), `--day YYYY-MM-DD REPOS SUMMARIES`
    (rebuilt; no open; no mark; prints the day file path), `--rebuild` (prints index path),
    `--open` (newest day; exits non-zero when there is no day file or Chrome fails).
  - The fetch output's `failed` and `left_for_later` keys are read when present.
- Removes: `workdir()`, `write_page()`, `load_previous()`, the `today.json`/`today.html` files.

- [ ] **Step 1: Write the failing tests** in `test_render_page.py`. Patch `TRENDING_HISTORY` to
  `root / "history"` in `MainTest.setUp`; `self.page` becomes `history / "index.html"`.

```python
def test_merge_records_failures_and_rebuilt(self):
    page = render_page.merge([repo("a/a")], {}, TODAY, None, rebuilt=True,
                             failed=["trendshift: timeout"], left_for_later=2)
    self.assertEqual((page["rebuilt"], page["failed"], page["left_for_later"]),
                     (True, ["trendshift: timeout"], 2))

def test_merge_same_day_unions_failures(self):
    first = render_page.merge([repo("a/a")], {}, TODAY, None, failed=["x"])
    page = render_page.merge([repo("b/b")], {}, TODAY, first, failed=["y"])
    self.assertEqual(page["failed"], ["x", "y"])
    self.assertFalse(page["rebuilt"])

# MainTest
def test_today_run_writes_day_file_and_index(self):
    self.run_main()
    day = json.loads((self.history / f"{date.today()}.json").read_text())
    self.assertEqual({r["name"] for r in day["repos"]}, {"a/a", "b/b"})
    self.assertFalse(day["rebuilt"])
    self.assertTrue(self.page.exists())

def test_day_run_is_rebuilt_and_marks_nothing(self):
    with mock.patch("render_page.open_page") as opened, \
         contextlib.redirect_stdout(io.StringIO()):
        render_page.main(["--day", "2026-11-02", str(self.repos_file),
                          str(self.summaries_file)])
    opened.assert_not_called()
    self.assertTrue(json.loads((self.history / "2026-11-02.json").read_text())["rebuilt"])
    self.assertFalse(self.seen.exists())

def test_index_holds_every_day_newest_first(self):
    for day in ("2026-11-02", "2026-11-04", "2026-11-03"):
        render_page.save_day(render_page.merge([repo("a/a")], {}, day, None))
    html = render_page.build_index().read_text()
    self.assertLess(html.index('"2026-11-04"'), html.index('"2026-11-02"'))

def test_index_tolerates_minimal_day(self):
    self.history.mkdir(parents=True)
    (self.history / "2026-11-02.json").write_text('{"date": "2026-11-02", "repos": []}')
    self.assertTrue(render_page.build_index().exists())

def test_open_without_any_day_fails(self):
    with self.assertRaises(SystemExit):
        render_page.main(["--open"])
```

  Retarget the hostile-text, glass and Chrome-failure tests to `self.page` (the index). Delete
  `test_merge_adds_to_todays_page_and_drops_yesterdays`' reliance on `today.json` (keep its
  merge assertions) and `test_open_without_todays_page_fails`.

- [ ] **Step 2: Run tests, confirm the new ones fail**
  Run: `/usr/bin/python3 -m pytest claude/skills/trending-repos -q -p no:cacheprovider`
  Expected: failures on `history`, `save_day`, `build_index`, `--day`, `rebuilt`.

- [ ] **Step 3: Implement** the interfaces above in `render_page.py`; update its module
  docstring (folder, day file shape, the four CLI forms). For `build_index` in this task, add
  the `/*__DAYS__*/null` placeholder to `assets/page.html` in place of `/*__DATA__*/null` and
  set `const DAYS = /*__DAYS__*/null; const PAGE = DAYS[0];` so the current page keeps working
  until Task 3.

- [ ] **Step 4: Run tests, confirm all pass** (same command). Expected: all pass.

- [ ] **Step 5: Commit** `feat(trending-repos): keep a day file per run`

### Task 2: `trending.py refetch DAY`

**Files:**
- Modify: `claude/skills/trending-repos/scripts/trending.py`
- Modify: `claude/skills/trending-repos/scripts/test_trending.py`

**Interfaces:**
- Produces: `refetch(day: str) -> None`: prints `{"repos": [...], "left_for_later": 0,
  "failed": []}` like `fetch`, for every name in `load_seen()` whose value is `day`, sorted by
  name, each through `enrich({"name": name})`. CLI: `trending.py refetch YYYY-MM-DD`; a value
  that is not a date exits with the usage text.

- [ ] **Step 1: Write the failing tests**

```python
def test_refetch_lists_only_that_day(self):
    seen = {"a/a": "2026-11-02", "b/b": "2026-11-03"}
    with mock.patch.object(trending, "load_seen", return_value=seen), \
         mock.patch.object(trending, "get", fake_get), \
         contextlib.redirect_stdout(io.StringIO()) as out:
        trending.refetch("2026-11-02")
    repos = json.loads(out.getvalue())["repos"]
    self.assertEqual([r["name"] for r in repos], ["a/a"])
    self.assertEqual((repos[0]["source"], repos[0]["rank"], repos[0]["gained"]),
                     (None, None, None))
    self.assertEqual(repos[0]["stars"], 1200)

def test_refetch_keeps_missing_repo(self):
    with mock.patch.object(trending, "load_seen", return_value={"gone/x": "2026-11-02"}), \
         mock.patch.object(trending, "get", rate_limited), \
         contextlib.redirect_stdout(io.StringIO()) as out:
        trending.refetch("2026-11-02")
    repo = json.loads(out.getvalue())["repos"][0]
    self.assertEqual((repo["name"], repo["stars"], repo["readme"]), ("gone/x", None, ""))
```

- [ ] **Step 2: Run, confirm they fail** (same pytest command). Expected: `AttributeError: refetch`.
- [ ] **Step 3: Implement `refetch`**, the CLI branch, and a usage line in the docstring.
- [ ] **Step 4: Run, confirm all pass.**
- [ ] **Step 5: Commit** `feat(trending-repos): refetch a past day's repos`

### Task 3: History page (`assets/page.html`)

**Files:**
- Modify: `claude/skills/trending-repos/assets/page.html`
- Reference (copy patterns, do not import): `claude/skills/daily-recap/assets/diary.html`
  (`.side`, `#list`, `.search`, `.side .row`, `.meter`, month grouping, search `matches()` and
  `snippet()`, ≤900px rule)

**Interfaces:**
- Consumes: `DAYS` (Task 1): list of `{"date", "rebuilt"?, "failed"?, "left_for_later"?,
  "repos"}`, newest first.
- Produces: the page. Favourites in `localStorage["trending-favs"]` as a JSON array of
  `owner/repo`, every access in `try/catch`.

Behaviour (approved preview "Com linha de resumo"):
- **Sidebar:** search input (`placeholder="Buscar repositório ou resumo"`); a "Favoritos" row
  with the count (`#favoritos` hash); days grouped by month (`dezembro de 2026`, capitalised),
  each `<day> <weekday short>`, meter against the busiest day, repo count; selected row `.sel`.
  Hash `#YYYY-MM-DD` selects a day; missing or unknown hash opens the newest day.
- **Header:** eyebrow = weekday and date (`Sábado, 5 de dezembro`); `<h1>` = `Em alta hoje`
  when the day is the local today, else `5 de dezembro`. Summary line:
  `N repositórios novos · <sources joined by " · ">`, then `<span class="fail">Trendshift
  falhou</span>` per failed source (orange, `var(--orange)`; name from the text before `:`,
  `trendshift`→Trendshift, `github_trending`→GitHub Trending). Rebuilt day:
  `N repositórios · refeito depois, sem fonte nem ranking do dia`.
- **Languages panel:** `.panel.lang` full list width; stacked bar + legend `Python 3`; null
  language as `Outra`; click on a segment or legend item filters the list to that language,
  second click or `Mostrar todas` clears; filter resets on day change. Hidden when the list is
  empty.
- **List:** current rows and "Linha única" detail unchanged; append a star button
  (`aria-label="Favoritar"`, `aria-pressed`) after the value; its click must not toggle the
  `<details>` (`preventDefault` + `stopPropagation`). Rebuilt days: no `+N hoje`.
- **Favoritos view:** title `Favoritos`, summary `N repositórios favoritos`, every starred repo
  found in `DAYS` (newest day first), same panel and list. Empty: `Nenhum favorito ainda.`
- **Search:** words matched in each repo's name, description and `summary.what`; sidebar keeps
  matching days with a snippet; `N dias encontrados`; none: `Nenhum dia menciona isso.`
- Drop the source segmented control (`#filter`) and the `#counts` header.

- [ ] **Step 1: Build a fixture page.** Run, from `claude/skills/trending-repos/scripts`:
  `TRENDING_HISTORY=/tmp/trending-fixture python3 -c "..."` saving three days with
  `render_page.save_day(render_page.merge(...))` from `/tmp/trending-repos/today.json` repos
  (one `rebuilt=True`, one with `failed=["trendshift: timeout"]`), then `--rebuild`.
- [ ] **Step 2: Implement the page** per the behaviour above.
- [ ] **Step 3: Verify in headless Chrome.** Screenshot
  `google-chrome --headless=new --window-size=1280,1100 --virtual-time-budget=6000
  --screenshot=... file:///tmp/trending-fixture/index.html#<day>` for: newest day, the rebuilt
  day, `#favoritos` (after seeding localStorage via a fixture copy that sets it), and a 420px
  width. Expected: sidebar, summary line with orange failure, language panel full width,
  rebuilt line, no `+N hoje` on the rebuilt day, no console errors
  (`--enable-logging=stderr --v=0` shows none from the page).
- [ ] **Step 4: Verify the filter and star in a real Chrome tab** (Claude in Chrome or the
  `browser` agent): clicking `Python` leaves only Python rows; star toggles and survives reload;
  star click does not open the row.
- [ ] **Step 5: Run tests** (Task 1 command). Expected: all pass.
- [ ] **Step 6: Commit** `feat(trending-repos): history page with day sidebar`

### Task 4: Backfill, migration and skill text

**Files:**
- Create: `claude/skills/trending-repos/scripts/backfill.sh`
- Modify: `claude/skills/trending-repos/SKILL.md`
- Modify: `claude/skills/trending-repos/scripts/catch_up.sh` (only the header comment: the page
  is now the history page)

**Interfaces:**
- Consumes: `trending.py refetch DAY` (Task 2), `render_page.py --day DAY REPOS SUMMARIES`
  (Task 1).
- Produces: `backfill.sh` — for each distinct day in `seen.json`, oldest first, skipping the
  local today and days with `$history/<day>.json`: `refetch` into
  `$workdir/backfill/<day>.repos.json`; `claude -p` with the skill (prompt: unattended backfill
  of DAY, repos already fetched at that path, write summaries to
  `$workdir/backfill/<day>.summaries.json`, then run exactly
  `python3 $skill/scripts/render_page.py --day DAY <repos> <summaries>`), allowed tools
  `Skill(trending-repos)`, `Read(/$workdir/**)`, `Edit(/$workdir/**)` and that exact Bash
  command, `--permission-mode dontAsk`, `TRENDING_RUN=1`. A failing day logs and continues.
  Log to `$state/backfill.log`. `TRENDING_DRY_RUN=1` prints each day's command instead.
  `flock` on `$state/backfill.lock` so two runs never overlap.

- [ ] **Step 1: Write `backfill.sh`** (bash, `set -euo pipefail`, header comment in the style of
  `catch_up.sh`).
- [ ] **Step 2: Verify dry run.** Run with `TRENDING_DRY_RUN=1` and a temp `TRENDING_HISTORY`
  holding `2026-11-02.json`. Expected: commands for every seen day except 2026-11-02 and today.
- [ ] **Step 3: Update `SKILL.md`**: Tools (`--day`, `--rebuild`, `--open`, `refetch`,
  `backfill.sh`), the history folder and page in "Building the page" step 3 and 4, "Já vi esse
  repo?" pointing at the page search and `seen.json`. Keep the summaries format as is.
- [ ] **Step 4: Run tests and `bash -n` on both scripts.** Expected: all pass, no syntax error.
- [ ] **Step 5: Commit** `feat(trending-repos): backfill past days`

### Task 5: Migrate today and run the backfill (after merge, on master)

- [ ] **Step 1:** Ask the user to approve merging `feat/trending-history` with `--no-ff`.
- [ ] **Step 2: Migrate 2026-12-05.** From `scripts/`: load `/tmp/trending-repos/today.json`,
  take `failed` from `/tmp/trending-repos/repos.json`, `render_page.save_day({... "rebuilt":
  False, "failed": failed, "left_for_later": 0})`, then `render_page.py --rebuild`. Expected:
  `~/.dotfiles/trending/2026-12-05.json` with 8 repos and the Trendshift failure.
- [ ] **Step 3: Start `backfill.sh`** in the background. Expected: `backfill.log` shows one
  `== <day>` line per day; 31 day files when done.
- [ ] **Step 4: Open the page** with `render_page.py --open` and report days, repos and any
  failed day.
