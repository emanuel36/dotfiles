# Preview Standard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every HTML preview opens as a tab of one window on the secondary monitor, Confirm wakes
the session with the choice, and jira-comment / fold-branch / CLAUDE.md follow the same rules.

**Architecture:** `serve.py` stops opening windows on file writes. A session shows a preview by
running `wait.py <topic>` in the background: it registers the topic with the server, which opens a
tab in a single shell page (`shell.html`, one iframe per topic) and opens that window if needed;
`wait.py` exits when the topic is confirmed or dismissed, which re-invokes the session. Tab state
lives in a new `tabs.py` module persisted to `/tmp/previews/.tabs.json`.

**Tech Stack:** Python 3 stdlib (`http.server`, `unittest`), vanilla JS, Chrome `--app` and
`--headless=new`, `xdotool`/`xrandr`.

**Spec:** `docs/superpowers/specs/2026-11-12-preview-standard-design.md`

## Global Constraints

- Branch `feat/preview-standard` from `master`; merge later with `--no-ff`, never push.
- Commits: Conventional Commits, scopes `previews`, `jira-comment`, `fold-branch`, `claude`;
  subject ≤50 chars; body bullets ≤72 chars; end with
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Python: 100-char lines, Google-style docstrings on public functions, modules in
  `claude/previews/` import siblings by bare name (`import store`), as today.
- Plugin skills (superpowers, frontend-design, atlassian, slack) are not edited.
- Server: `127.0.0.1:8765`, root `/tmp/previews`, topic regex `[A-Za-z0-9_-]+`.
- Preview tests: `cd claude/previews && /usr/bin/python3 -m pytest test_previews.py -q`.
  fold-branch tests: `/usr/bin/python3 -m pytest claude/skills/fold-branch/scripts -q`.
- The user's uncommitted edits to `claude/CLAUDE.md` and `claude/settings.json` (Faithful UI
  rule, `/tmp/**` permissions, clangd plugin) stay; Task 7 builds on them.

## Review Focus

- **Two sessions show different topics at once:** both tabs appear in the one window, each
  labelled with its project; confirming one leaves the other open and wakes only its waiter.
- **User closes the whole window:** every open tab is dismissed and every waiter exits with
  "dismissed"; a page reload (Chrome restores, F5) within 5 s is not a close.
- **Server restarted while tabs are open:** tabs come back from `.tabs.json`, waiters keep
  polling and still get their choice.
- **Forged POST from another site** (`Origin: https://evil.example`) to `/choice/x` is rejected
  with 403 and writes nothing.
- **Same topic shown twice** (new round): one tab, reloaded and selected, no second window.

Each line has a test in Task 1 or Task 2.

---

### Task 1: Tab state (`tabs.py`) and dismissed choices

**Files:**
- Create: `claude/previews/tabs.py`
- Modify: `claude/previews/store.py` (docstring: `.tabs.json`), `claude/previews/choices.py`
- Test: `claude/previews/test_previews.py`

**Interfaces:**
- Produces:
  - `tabs.load() -> list[dict]` — open tabs, each `{"topic": str, "project": str, "since": float}`,
    in opening order; `[]` when the file is missing or invalid.
  - `tabs.show(topic: str, project: str) -> None` — adds the tab or moves it last (selected);
    keeps one entry per topic.
  - `tabs.close(topic: str) -> bool` — removes it; True when it was open.
  - `tabs.dismiss(topic: str) -> None` — closes the tab and writes `<topic>.choice.json` as
    `{"dismissed": true}` when no choice is pending.
  - `choices.deliver(topic: str) -> str` (existing) now returns
    "Preview `t` was closed without a choice; ask in the chat what to do with it." for a dismissed
    choice, and the current text otherwise.

- [ ] **Step 1: Write failing tests** in a new `TabsTest(PreviewTest)`:
  `test_show_adds_once_and_moves_last` (show a, b, a → topics `["b", "a"]`),
  `test_close_reports_whether_open`, `test_load_survives_garbage` (write `.tabs.json` = `"{"` →
  `[]`), `test_dismiss_writes_dismissed_choice` (file content `{"dismissed": true}`, tab gone),
  `test_dismiss_keeps_pending_choice` (existing `a.choice.json` with variant B is unchanged),
  and in `ChoicesTest` `test_dismissed_choice_text` (`"closed without a choice"` in output).
- [ ] **Step 2: Run** the preview tests. Expected: the new tests fail (no module `tabs`).
- [ ] **Step 3: Implement `tabs.py`** — JSON file `store.ROOT/.tabs.json`, written atomically
  (`os.replace` from a temp file); a module-level `threading.Lock` around read-modify-write.
  Add the dismissed branch to `choices.deliver`.
- [ ] **Step 4: Run** the preview tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat(previews): track open tabs and dismissals`.

### Task 2: Server — shell window with tabs, show/close/dismiss endpoints, Origin check

**Files:**
- Create: `claude/previews/shell.html`
- Modify: `claude/previews/serve.py`, `claude/previews/bar.html`
- Test: `claude/previews/test_previews.py`

**Interfaces:**
- Consumes: `tabs.load/show/close/dismiss` (Task 1).
- Produces (HTTP, all on `127.0.0.1:8765`):
  - `GET /` → `shell.html` (tab strip + one iframe per tab).
  - `GET /state` → `{"tabs": [...tabs.load()], "window": bool, "started": float}`; `window` is
    true while a shell page holds its event stream; `started` is the server start time.
  - `GET /events?shell=1` → SSE; sends `data: tabs` whenever the tab list changes and
    `data: close` when it becomes empty (the shell calls `window.close()`).
  - `POST /show/<topic>` body `{"project": str}` → 404 when `<topic>.html` is missing; else
    `tabs.show`, and opens the shell window with `open_window()` when `window` is false.
  - `POST /close/<topic>` → `tabs.close` without writing a choice (answer typed in the chat).
  - `POST /dismiss/<topic>` → `tabs.dismiss` (the tab's × in the shell).
  - `POST /choice/<topic>` (existing) → also `tabs.close(topic)`.
  - Every POST requires header `Origin: http://localhost:8765` (or no Origin and header
    `X-Preview: 1`, used by `wait.py`); otherwise 403 and nothing written.

- [ ] **Step 1: Write failing tests** using a real `ThreadingHTTPServer` on port 0 started in
  `setUp` of a new `ServerTest(PreviewTest)` (patch `serve.open_window` with a mock):
  `test_show_opens_one_window_for_two_topics` (show a, show b → `open_window` called once while
  the shell stream is connected; simulate the stream by setting `serve.shells = 1`),
  `test_show_missing_preview_404`, `test_choice_closes_tab`, `test_close_writes_no_choice`,
  `test_dismiss_writes_dismissed`, `test_foreign_origin_rejected` (403, no `x.choice.json`),
  `test_window_closed_dismisses_all` (call `serve.shell_gone()` with grace patched to 0 → both
  topics have `{"dismissed": true}`), `test_state_lists_tabs_after_restart` (pre-write
  `.tabs.json`, start server, `/state` lists them).
- [ ] **Step 2: Run** the preview tests. Expected: new tests fail.
- [ ] **Step 3: Implement in `serve.py`:**
  - `watch()` keeps saving versions but no longer opens windows.
  - `shells` counter for connected shell streams; `shell_gone()` runs when a shell stream ends:
    after `WINDOW_GRACE = 5` s with `shells == 0` and tabs still open, dismiss every tab.
  - `open_window()` opens `--app=http://localhost:8765/` (not a topic URL); placement unchanged.
  - `with_bar()` waits up to `SETTLE` for a file being written before rendering, so the bar
    never posts `version: null`.
  - Topic pages keep their reload stream (`FOLLOW`) but never `window.close()`; the shell does.
- [ ] **Step 4: Write `shell.html`:** tab strip at the top (label `topic · project`, × button
  posting `/dismiss/<topic>`), the newest tab selected, iframes kept alive across switches,
  re-fetches `/state` on each `tabs` event, `window.close()` on `close`.
  **`bar.html`:** status after a successful POST becomes `Sent`; the POST adds no headers
  (same-origin `fetch` sends `Origin`).
- [ ] **Step 5: Run** the preview tests. Expected: all pass.
- [ ] **Step 6: Manual check:** restart the server, write `/tmp/previews/t1.html` and
  `t2.html` with two `data-variant` blocks each, `curl -X POST -H 'X-Preview: 1' -d
  '{"project":"x"}' localhost:8765/show/t1` then `/show/t2`. Expected: one window on the
  secondary monitor with two tabs; Confirm in t1 closes only its tab; × on t2 closes the window.
- [ ] **Step 7: Commit** `feat(previews): one window with a tab per topic`.

### Task 3: `wait.py` — show a topic and wake the session on its answer

**Files:**
- Create: `claude/previews/wait.py`
- Test: `claude/previews/test_previews.py`

**Interfaces:**
- Consumes: `/show`, `/state` (Task 2), `choices.deliver` (Task 1).
- Produces: CLI `python3 ~/.dotfiles/claude/previews/wait.py <topic>`:
  - POSTs `/show/<topic>` with `X-Preview: 1` and `project` = basename of `os.getcwd()`.
  - Exit 1 with `Preview <topic> is not on screen: <reason>` when the POST fails or the topic is
    not in `/state` tabs with `window: true` within `SHOW_TIMEOUT = 10` s.
  - Then polls every 0.5 s: when `<topic>.choice.json` exists, prints `choices.deliver(topic)`
    and exits 0; when the topic left the tabs with no choice file (closed via `/close`), exits 0
    printing nothing.
  - `wait(topic, base_url) -> int` is importable for tests; `main()` wraps it.

- [ ] **Step 1: Write failing tests** against the `ServerTest` server: `test_wait_returns_choice`
  (thread posts a choice after 1 s → output contains the variant, exit 0),
  `test_wait_reports_dismissal`, `test_wait_fails_without_window` (`window` false, timeout patched
  to 1 s → exit 1, message contains "not on screen"), `test_wait_silent_on_close`.
- [ ] **Step 2: Run** the preview tests. Expected: new tests fail.
- [ ] **Step 3: Implement `wait.py`** with `urllib.request` only.
- [ ] **Step 4: Run** the preview tests. Expected: all pass.
- [ ] **Step 5: Commit** `feat(previews): wake the session on a choice`.

### Task 4: Server lifecycle, cleanup, opener guard and screenshot helper

**Files:**
- Modify: `claude/previews/open.sh`, `claude/previews/serve.py` (startup cleanup),
  `claude/previews/block_open.py`
- Create: `claude/previews/shot.sh`
- Test: `claude/previews/test_previews.py`

**Interfaces:**
- Produces:
  - `serve.cleanup(now: float) -> None` — removes `.draft/`, `.seen/` and pending
    `*.choice.json` older than 24 h; called once at startup.
  - `open.sh` restarts the server when `started` from `/state` is older than the newest mtime
    of `claude/previews/*.py`, `bar.html`, `shell.html` (kills the pid in
    `/tmp/previews/.server.pid`, which `serve.py` writes at startup). It starts the server with
    `DISPLAY=${DISPLAY:-:0}`.
  - `shot.sh <topic>` → `google-chrome --headless=new --hide-scrollbars --window-size=1080,1920
    --screenshot=/tmp/previews/.shots/<topic>.png http://localhost:8765/<topic>.html`; prints
    the PNG path.
  - `block_open.py` blocks a command whose *executable* (first word of any `;`/`&&`/`|` segment)
    is `xdg-open`, `google-chrome*`, `chromium*`, `firefox` or `sensible-browser` and whose
    arguments name `localhost:8765` or `/tmp/previews`, unless they contain `--headless`.

- [ ] **Step 1: Write failing tests:** `test_cleanup_drops_old_choices_and_dirs`;
  `BlockOpenTest` with `block_open.blocks(command: str) -> bool` cases: blocks
  `xdg-open /tmp/previews/a.html`, `firefox file:///tmp/previews/a.html`,
  `cd /x && google-chrome --app=http://localhost:8765/a.html`; allows
  `rg 'xdg-open.*localhost:8765' ~/.claude`, `jq . /tmp/previews/a.choice.json`,
  `sh shot.sh a` and `google-chrome --headless=new --screenshot=... http://localhost:8765/a.html`.
- [ ] **Step 2: Run** the preview tests. Expected: new tests fail.
- [ ] **Step 3: Implement** (extract `blocks()` in `block_open.py`; its main keeps exit 2).
- [ ] **Step 4: Run** the preview tests. Expected: all pass. Then edit `serve.py`'s comment,
  run `sh claude/previews/open.sh` and check `curl -s localhost:8765/state` shows a new `started`.
- [ ] **Step 5: Commit** `fix(previews): restart stale server, guard openers`.

### Task 5: jira-comment uses the standard preview

**Files:**
- Modify: `claude/skills/jira-comment/scripts/render_editor.py`,
  `claude/skills/jira-comment/assets/editor.html`, `claude/skills/jira-comment/SKILL.md`
- Test: `claude/skills/jira-comment/scripts/test_render_editor.py` (create)

**Interfaces:**
- Consumes: the preview contract (`data-variant`, `data-title`, named fields, `wait.py`).
- Produces: `render_editor.py VARIANTS_JSON` writes `/tmp/previews/jira-<KEY>.html` and prints
  its path. Each variant is `<section data-variant="<letter>" data-title="<name>">` with the
  Jira-rendered comment (`contenteditable`) and a hidden `<textarea name="markdown">` kept in
  sync through turndown on every input. Confirm therefore returns `fields.markdown` = the edited
  Markdown of the chosen variant.

- [ ] **Step 1: Write failing tests:** `test_page_has_one_section_per_variant` (3 variants →
  3 `data-variant` sections, titles from `name`), `test_markdown_field_holds_source`
  (textarea content equals the variant's Markdown, HTML-escaped), `test_no_own_switcher_or_save`
  (no `Save`, no `download`, no `fetch(` in the page), `test_output_path` (`jira-VP-1.html` under
  the patched previews root).
- [ ] **Step 2: Run** `/usr/bin/python3 -m pytest claude/skills/jira-comment/scripts -q`.
  Expected: fail.
- [ ] **Step 3: Implement:** strip the editor's own variant switcher, Save button and download
  code; keep the Jira look, `marked` and `turndown`. Rewrite SKILL.md steps 3–4: render, check
  with `shot.sh`, run `wait.py jira-<KEY>` in the background and end the turn; on a choice with
  empty notes post `fields.markdown` with `addOrEditJiraIssueComment` and reply with the link;
  with notes, write a new round; on dismissal ask in the chat. Remove every `~/Downloads`
  and `xdg-open` mention; update "Common mistakes".
- [ ] **Step 4: Run** the tests. Expected: pass. Render a sample with three variants, run
  `shot.sh jira-VP-1` and read the PNG: Jira look, no visible Markdown.
- [ ] **Step 5: Commit** `feat(jira-comment): confirm in the standard preview`.

### Task 6: fold-branch renders its map with a script

**Files:**
- Create: `claude/skills/fold-branch/scripts/render_plan.py`,
  `claude/skills/fold-branch/scripts/test_render_plan.py`
- Modify: `claude/skills/fold-branch/SKILL.md` (section 4)

**Interfaces:**
- Produces: `render_plan.py PLAN_JSON [--width N]` prints the map. Plan JSON:
  `{"branch", "base", "strategy", "old": [{"sha", "subject"}], "new": [{"id", "subject",
  "detail", "from": [sha...]}], "dropped": [sha...], "warnings": [str], "options": [str],
  "question": str}`. Functions: `width_of(text: str) -> int` (East Asian wide/fullwidth = 2,
  combining = 0, the box/arrow glyphs used = 1), `terminal_width() -> int` (walks parent
  pids to the first with a tty, `stty -F /dev/<tty> size`, minus 4; `100` when none),
  `render(plan: dict, width: int) -> str`.

- [ ] **Step 1: Write failing tests:** `test_connectors_share_one_column` (every `──` connector
  on the old side starts at the same display column, with a subject containing `é` and a CJK
  word), `test_lines_fit_width` (every line `width_of <= 60` with `width=60`, long subjects end
  in `…`), `test_dropped_commit_marked`, `test_width_of_wide_chars` (`width_of("漢字") == 4`),
  `test_terminal_width_fallback` (no tty → 100).
- [ ] **Step 2: Run** the fold-branch tests. Expected: fail.
- [ ] **Step 3: Implement** with `unicodedata` only.
- [ ] **Step 4: Run** the tests. Expected: pass.
- [ ] **Step 5: Format choice (user):** render three layouts of the same real plan (from this
  repo's history) — today's arrows; a compact two-column table; a grouped list without
  connectors — captured as the terminal shows them (the user's terminal font, 155 columns) in
  one preview `fold-branch-map`, shown with `wait.py`. Keep the chosen layout as the only one.
- [ ] **Step 6: Update SKILL.md section 4:** write the plan JSON, run `render_plan.py`, paste
  its output unchanged in one code block; remove the hand-alignment instructions and replace the
  example with the chosen layout.
- [ ] **Step 7: Commit** `feat(fold-branch): render the plan map by script`.

### Task 7: CLAUDE.md, memories, README

**Files:**
- Modify: `claude/CLAUDE.md` (Interaction "Show options", Files section, Writing "Draft first"),
  `README.md` (previews row)
- Delete: `~/.claude/projects/-home-epereir-Documents-claudometer/memory/single-mockup-file.md`,
  `~/.claude/projects/-home-epereir-Documents-trending-repos-site/memory/feedback-no-preview-for-tech-choices.md`
  and their lines in each project's `MEMORY.md` (outside the repo; not committed).

- [ ] **Step 1: Rewrite the Files section** with these rules, one bullet each, in the file's
  style:
  - **What goes where:** the table from the spec as bullets (HTML for screens, layouts, visual
    formats, diagrams and platform drafts except Slack; chat for technical decisions, plans,
    config and file changes; Markdown for design docs and superpowers plans).
  - **Showing a preview:** write `/tmp/previews/<topic>.html`, check it with
    `sh ~/.dotfiles/claude/previews/shot.sh <topic>` and read the PNG, then run
    `python3 ~/.dotfiles/claude/previews/wait.py <topic>` with `run_in_background` and end the
    turn. Writing alone opens nothing; never open a preview with another command.
  - **The window:** one window on the secondary monitor, one tab per topic; Confirm closes the
    tab and wakes the session.
  - **Never ask about what is not on screen:** questions live in the preview; to show again,
    write a new round and run `wait.py`; if `wait.py` exits with "not on screen", say so.
  - **Rounds and typed answers:** TaskStop the previous waiter before a new round; if the user
    answers in the chat, `curl -X POST -H 'X-Preview: 1' localhost:8765/close/<topic>` and
    TaskStop the waiter.
  - **Dismissed:** ask in the chat what to do.
  - Keep Faithful UI previews, Topics, My choices, Designs, Disposable, Kept files; drop
    "Receiving choices" and the old "Preview window" text; add "no claude.ai or Atlassian
    Artifacts for previews".
- [ ] **Step 2: Fix "Draft first":** list Jira, Confluence, GitHub, email; Slack keeps its own
  bullet (draft in the chat).
- [ ] **Step 3: Update the README previews row** (one window, a tab per decision, Confirm
  answers the session).
- [ ] **Step 4: Delete the two memories** and their `MEMORY.md` lines.
- [ ] **Step 5: Commit** `docs(claude): one preview standard` (CLAUDE.md, README; the user's
  pending CLAUDE.md and settings.json edits go in this commit).

### Task 8: End-to-end check

- [ ] **Step 1:** Restart the server through `open.sh`. In a fresh Claude session, ask for a
  three-variant layout choice. Expected: one tab opens on the secondary monitor only after the
  screenshot check; clicking Confirm closes the tab and the session continues without typing.
- [ ] **Step 2:** Same session, a second topic while the first is open: two tabs, one window.
- [ ] **Step 3:** Close the window: the session asks in the chat about the dismissed topics.
- [ ] **Step 4:** Have a fresh agent verify the branch against the spec (CLAUDE.md "Independent
  check"), then run `/code-review`; fix what holds.
