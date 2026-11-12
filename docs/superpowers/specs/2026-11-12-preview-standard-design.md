# Previews: one window, one tab per decision, one click to choose

## Why

Every kind of preview behaves differently today, and the user has to learn each one:

- **Choices are typed twice.** Confirm in the preview only reaches the session on the user's next
  message, so they type "A", "escolhi" or "feito" anyway (about 35 times in two weeks). Sometimes
  the typed letter contradicts the click.
- **Questions about windows that are closed.** The window closes on Confirm and Claude then asks
  about it, or asks in the chat about a preview nobody is looking at ("não abriu", "reabra",
  "mostre novamente": about 15 times).
- **Windows pile up or cross sessions.** Several windows for one decision, previews overwriting
  each other, a choice from one session delivered to another.
- **Every skill has its own channel.** jira-comment opens its own page with `xdg-open` and makes
  the user save a Markdown file to `~/Downloads`; Slack drafts pile up; plans go to HTML in one
  rule and to Markdown in another.
- **Hand-drawn mocks of real screens** that look nothing like the screen, often never looked at
  by Claude before being shown.
- **fold-branch's plan map is drawn by hand** in the chat, so its columns and arrows come out
  crooked.

## Goals

- **One HTML preview system:** every HTML preview goes through the `/tmp/previews` server.
- **One window, one tab per decision**, on the secondary monitor, never duplicated.
- **The click is the answer:** Confirm wakes the session with the choice; the user types nothing.
- **Never ask about a preview that is not on screen.**
- **Clear split between HTML and chat** (below), the same in every skill and rule the user owns.
- **Faithful previews of existing screens**, checked by Claude before they are shown.
- **fold-branch's map is always aligned.**

## Non-goals and constraints

- **Plugin skills stay untouched** (superpowers brainstorming and its visual companion,
  writing-plans, frontend-design, atlassian, slack). They already defer to the user's CLAUDE.md;
  the new system reaches them through CLAUDE.md alone.
- **Report pages are out of scope:** daily-recap and trending-repos open read-only pages, not
  previews, and keep doing so.
- **Anti-goal:** shell loops polling for a choice, visible in the session, as before Nov 8. The
  user rejected those ("não use o comando shell em background pra monitorar resposta"). The wait
  below is one silent command per preview that ends when the user clicks.

## What goes where

| Content | Where | How the answer comes back |
|---|---|---|
| Screens, layouts, visual formats, diagrams | HTML preview | Confirm |
| Drafts for Jira, Confluence, GitHub, email | HTML preview that looks like the platform, editable | Confirm (posts) |
| Technical decisions, plans, config and file changes | Chat | Chat |
| Slack drafts | Chat, then `slack_send_message_draft` | Chat |
| Design docs, superpowers plans | Markdown in `docs/superpowers/` | Chat |
| fold-branch plan | Chat, rendered by a script | Chat |
| Daily recap, trending repos | Their own report page | None |

AskUserQuestion stays for short choices in the terminal; its `preview` field never sketches a
screen that already exists (that needs a faithful HTML preview).

## The preview window

**One window** on the secondary monitor (first monitor without `*` in `xrandr --listmonitors`),
opened by the server as a Chrome `--app` window and moved there as today. It holds a **tab
strip** the server draws itself, one tab per open topic; each tab shows its preview in an iframe,
with the existing choice bar inside the preview. The server owns the tabs (not Chrome's tabs), so
it always knows what is on screen, never opens a second window and can close the exact tab.

- **Tab label:** topic, plus the project name of the session that wrote it (sessions from several
  repos share the window).
- **New topic shown** (its waiter registers): a tab opens and is selected; the window opens if
  it is closed.
- **Same topic shown again:** its tab reloads and is selected.
- **Confirm:** the tab closes; the window closes with its last tab.
- **User closes a tab (×) or the window:** counts as "dismissed without choosing" and is reported
  to the session the same way as a choice.
- **Open tabs survive a server restart** (persisted under `/tmp/previews/.tabs.json`).
- `/` serves the window; `/<topic>.html` still serves a bare preview (used by the iframe and by
  headless screenshots).

## The click wakes the session

1. Claude writes `/tmp/previews/<topic>.html`. Writing alone opens nothing.
2. Claude checks the page with a headless screenshot (see Faithful previews) and fixes it first.
3. In the same turn, Claude runs `python3 ~/.dotfiles/claude/previews/wait.py <topic>` with
   `run_in_background`, then ends the turn without asking anything in the chat.
4. `wait.py` registers with the server, which opens (or reloads and selects) the topic's tab;
   *(Claude's call: tabs open on registration, not on write, so the user never sees a page
   before it was checked.)* If the tab does not show within a few seconds, `wait.py` exits at
   once with an error so Claude knows the user sees nothing.
5. It then blocks until the topic is confirmed or dismissed, prints the result in the same text
   format `choices.py` uses today (variant, title, notes, fields, data, version and whether it is
   the latest), moves the choice to the topic's history and exits.
6. The exit re-invokes the session, which acts on the choice.

- **Dismissed (tab × or whole window closed):** the session asks in the chat what to do with
  that decision (user's answer). Closing the window dismisses every tab in it *(Claude's call)*.
- **Answer typed in the chat while a waiter runs:** Claude takes the typed answer, closes the tab
  through a server endpoint and stops the waiter with TaskStop *(Claude's call)*.
- **New round of the same topic:** Claude stops the previous waiter with TaskStop before starting
  the new one, so a superseded waiter never wakes the session *(Claude's call)*.

`choices.py` stays as the fallback for a choice whose waiter is gone (session restarted, waiter
killed), delivered on the next message as today. The session that runs `wait.py <topic>` is
recorded as the topic's owner, as the one that wrote it is, so the fallback reaches it. A choice
still pending when the next `wait.py` of the topic starts is printed by that waiter instead of
showing a new round.

A topic is waited on by one waiter at a time.

## Never ask about what is not on screen

- After showing a preview, Claude ends the turn; any question about it lives in the preview
  (its text, the notes field, named form fields), not in the chat or AskUserQuestion.
- To show something again, Claude rewrites the file (a new round), which reopens the tab; it
  never asks the user to reopen it, and never `touch`es files to force a window.
- If `wait.py` reports the tab is not open, Claude says so in one line instead of asking for an
  opinion.

## Server fixes that ride along

- **Stale server:** `open.sh` restarts the server when its code is newer than the running process
  (the server reports its start time), and passes the session's `DISPLAY`.
- **Forged choices:** POST `/choice/<topic>` is accepted only from the server's own pages (Origin
  `http://localhost:8765` or `http://127.0.0.1:8765`), so another web page cannot inject a
  "confirmed choice" into a session.
- **Version of a choice:** the bar always posts the version it rendered; a page served mid-write
  waits for the file to settle before rendering.
- **block_open.py:** also blocks opening `/tmp/previews` files directly (`xdg-open`, `file://`,
  firefox), and matches only real opener commands, not `rg`/`jq` searches that mention them.
- **Cleanup:** a confirmed or dismissed topic leaves the folder (into `.history`); when the server
  starts, pending choices older than 24 h move into `.history` too, and the unused `.draft/` and
  `.seen/` folders and temporary choice files older than 1 h are removed.

## Faithful previews of existing screens

The CLAUDE.md rule stays (build in the real code, real data, real capture). Added:

- **Look before showing:** Claude takes a headless Chrome screenshot of the preview
  (`/<topic>.html`) and reads it before writing the waiter; a broken or ugly page is fixed first.
- **Terminal captures** keep the terminal's colours and font; screenshots of web pages are
  embedded as files under `/tmp/previews/<topic>/`.

## jira-comment

The skill's own editor page, `xdg-open` and the `~/Downloads` Markdown file go away.

- `render_editor.py` writes `/tmp/previews/jira-<KEY>-<YYYYmmddHHMMSS>.html`, a topic new for
  each comment that later rounds pass back with `--topic`: one `data-variant` per variant,
  each rendered as Jira shows it (no Markdown visible), editable in place, with its Markdown kept
  in a named field so Confirm returns the edited text.
- The skill then writes the waiter and ends the turn.
- **Confirm is the approval to post:** the session posts exactly the returned text and replies
  with the ticket link. Notes on the Confirm (e.g. "shorter") mean a new round instead of a post.
- The Jira look (fonts, tables, panels, status lozenges) stays from today's editor.

## fold-branch

- A new `scripts/render_plan.py` takes the plan as JSON and prints the flow map, computing
  display widths (wide and ambiguous characters included), the connector column, and `…` cuts to
  fit the terminal. Claude pastes its output unchanged into the chat.
- **Width:** the terminal's current width, measured at render time (user's answer). Bash has no
  TTY, so the script walks up its parent processes to the first one with a terminal and reads
  `stty -F /dev/<tty> size` (155 columns today), minus the chat's margin; 100 when none is found
  *(fallback is Claude's call)*.
- The map's visual format is picked during implementation: three variants rendered by the script
  on a real branch, captured as they look in the terminal, in one preview.
- The plan is still approved in the chat.

## CLAUDE.md, memories and docs

- **CLAUDE.md** `Files` section rewritten to the rules above: the HTML/chat split, one window
  with tabs, `wait.py` after every preview (replacing "never wait … end the turn"), never asking
  about what is not on screen, the screenshot check, and no Atlassian Artifacts or claude.ai
  Artifacts for previews.
- **Slack contradiction** fixed: Slack leaves the "Draft first … preview mimics the platform"
  list; its draft stays in the chat.
- **Memories:** the claudometer `single-mockup-file` memory (visual companion, repo-root
  `mockup.html`) is deleted; the trending-repos-site memory (no HTML for technical choices) is
  covered by the global split and deleted.
- **README** line for `previews` updated.
- **Tests:** `test_previews.py` extended for tabs, waiter, Origin check and cleanup.

## Left to the builder

- Tab strip look, iframe sizing, and how the selected tab is shown.
- `wait.py` timeouts and its exact output wording, as long as it matches `choices.py`'s.
- How the server tells a newer code version apart (mtime, hash).
- Which headless Chrome flags take the screenshot.
