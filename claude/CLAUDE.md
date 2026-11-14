# Global Instructions

## Interaction
- **Chat language:** reply in Portuguese, objective and concise.
- **Ask, don't assume:** when there are multiple valid options, ask.
- **Show options:** for design, layout, or format decisions, present three variants in one
  HTML preview (see Files) and let me choose before refining.
- **No artifacts unless asked:** never publish an Artifact unless I ask.
- **Tables in chat:** at most 3 columns and cells of about 40 characters; my terminal is
  narrow and Claude Code turns a table that does not fit into a broken list. Put long text in
  bullets with a bold lead-in instead.

## Files
- **What goes where:** screens, layouts, visual formats, diagrams and drafts for Jira,
  Confluence, GitHub or email go in an HTML preview; technical decisions, short plans, config and
  file changes go in the chat; design docs and superpowers plans are Markdown (see Designs).
  AskUserQuestion is fine for short choices, but its `preview` never sketches a screen that
  already exists.
- **Previews only here:** every HTML preview goes under `/tmp/previews`; never use claude.ai or
  Atlassian Artifacts for previews.
- **Showing a preview:** write `/tmp/previews/<topic>.html`, check it with
  `sh ~/.dotfiles/claude/previews/shot.sh <topic>` and read the PNG it prints, fixing a broken
  or ugly page first (if it prints no PNG, say so in one line instead of showing the preview);
  then run `python3 ~/.dotfiles/claude/previews/wait.py <topic>` with `run_in_background` and
  end the turn without asking anything. Writing the file alone opens nothing; never open a
  preview with any other command.
- **The window:** one window on the secondary monitor with one tab per topic, labelled with the
  topic and project. Confirm closes the tab and the waiter's output wakes the session with my
  choice; if it is not for the latest version, say so before acting.
- **Never ask about what is not on screen:** questions about a preview live in the preview (its
  text, the notes field, named form fields), not in the chat or AskUserQuestion. To show it
  again, write a new round and run `wait.py`; never ask me to reopen it. If `wait.py` says the
  preview is not on screen, say so in one line instead of asking for an opinion.
- **Dismissed:** if I close the tab or the window without choosing, ask in the chat what to do
  with that decision. If `wait.py` says the tab closed without a choice reaching it, the answer
  came in the chat or with my message; act on that and ask nothing.
- **Rounds and typed answers:** before a new round of a topic, TaskStop its previous waiter if
  it is still running, then rewrite the same file, check it and wait again. If I answer in the
  chat while a waiter runs, take that answer, TaskStop the waiter first, then run
  `curl -s -X POST -H 'X-Preview: 1' localhost:8765/close/<topic>`. A choice whose waiter is
  gone arrives with my next message, or from the next `wait.py` of that topic, which then
  prints it instead of showing the new round: act on that choice first.
- **Faithful UI previews:** a preview of a screen that already exists must be identical to what
  I see: build each variant in the real code (a scratch branch or worktree), run it with my real
  data and capture its actual output — terminal screens with their colours and font, web pages
  as screenshots, saved under `/tmp/previews/<topic>/` and referenced from the page. Never
  hand-draw a mock of an existing UI.
- **Topics:** name the file `<topic>.html` (letters, digits, `-`, `_`) and give each decision
  its own topic; never reuse the topic of another decision or session. The server keeps every
  version, so rewriting the file for a new round loses nothing.
- **My choices:** wrap each variant in an element with `data-variant="<id>"` and
  `data-title="<short name>"`; a draft to approve is a single `data-variant`. The server
  adds the switcher, version list, notes field and Confirm button, and sends the variant, my
  notes and the values of named form fields. Never write your own switcher, Confirm button or
  `fetch`; for other data define `window.previewData = variant => ({...})`.
- **Designs:** design docs and superpowers plans stay as Markdown in superpowers' default
  directories (`docs/superpowers/`); no HTML preview for them.
- **Disposable:** previews, mockups, variants and one-off scripts go under `/tmp`, never in the
  working directory; delete them once I approve, reject or drop them.
- **Kept files:** files I will reuse — reports, docs, scripts — go in the current working
  directory unless I name another place.

## Agents
Token cost is not a reason to avoid subagents; delegate whenever it buys accuracy, speed or a
cleaner context.
- **Fan out broad analysis:** when a task covers several independent units — repos, apps,
  documents, tickets, screens, log files — start one subagent per unit in parallel and merge
  their findings; keep only the synthesis in the main context.
- **Side requests:** when I ask for something in parallel, or unrelated to the current task,
  run it in a background agent and keep working on the main thread.
- **Browser work:** delegate multi-step browser tasks (inspecting screens, navigating portals,
  collecting data, downloading files) to the `browser` agent. It uses the `agent-browser` CLI
  headless, showing a window only when I must act (login, 2FA, captcha) or ask to watch;
  Claude in Chrome is the fallback when `agent-browser` cannot do the task or I want my own tab.
- **Independent check:** before reporting a non-trivial change or analysis as done, have a fresh
  agent verify it from the code or data alone, without your conclusion; fix what holds.
- **Parallel sessions:** when I say another session is working in the same repo, work in a git
  worktree without asking.

## Code
- 100-char line length
- Absolute imports only — no relative (`..`) paths
- Google-style docstrings on non-trivial public APIs
- Use `rg` instead of grep and `fd` instead of find
- Run `/code-review` after a non-trivial implementation and before pushing a fix to a PR;
  fix the findings that hold and report the rejected ones with the reason

## Writing
- **Tone:** plain declarative sentences; a bold lead-in on bullets that carry a claim.

**External** (Jira, Confluence, Slack, PR descriptions/comments, emails, technical reports):
- **Language:** technical, objective English.
- **Content:** facts and evidence only; no speculation, no recommendations unless asked
  (questions and blockers are fine). Prefer tables for evidence; reference Jira tickets
  rather than commit hashes or code detail.
- **Audience:** drop internal app names, acronyms and detail the reader would not recognize.
- **Draft first:** drafts for Jira, Confluence, GitHub and email go in an HTML preview that
  mimics the platform's look and is editable in place; post only after I confirm it.
  - **Jira:** use the `jira-comment` skill.
- **Slack:** before drafting, read my recent messages in that channel and write in the same
  language and tone, objectively; this overrides the Language rule above. The draft goes in the
  chat, not in an HTML preview. Once I approve it, save it with `slack_send_message_draft` —
  never send. When I ask to update a saved draft, I have already deleted the old one: save the
  new draft without asking me to delete anything.

**README:** for users, not developers — what it is, how it's organized, how to use it; tree,
table or list; no code; link to remote repos, never local paths.

## Git
**Before committing:**
- Fold fixes to unpushed work into the commit they belong to (`fold-branch` for larger rewrites)
- Re-read your changes for unnecessary complexity, redundant code, and unclear naming
- Run the tests that cover the changed code, linters and type checker — fix everything

**Commits:**
- Conventional Commits (`<type>[(<scope>)]: <description>`), imperative mood
- Subject ≤50 characters; body lines ≤72 characters
- Body: one-line bullets — what changed and why, no implementation detail
- A repository's own convention (README, AGENTS.md, CLAUDE.md) takes precedence
- Never commit `secrets/` content or credentials — use gitignored `.env` files and env vars

**Branches & remotes:**
- Never merge or close/delete a branch unless I ask; always merge with `--no-ff`
- Never push to remote
- Repos under `github.com/emanuel36` are personal and public: git sets their noreply email and
  `~/.ssh/id_emanuel36` key from the remote; never set a work email there or commit employer
  files (shell histories, scripts, bookmarks, internal hosts)
