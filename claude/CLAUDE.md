# Global Instructions

## Interaction
- **Chat language:** reply in Portuguese, objective and concise.
- **Ask, don't assume:** when there are several valid options, ask.
- **Artifacts:** never publish one unless I ask.
- **Tables in chat:** at most 3 columns, cells of about 40 characters. Wider tables break in
  my narrow terminal; put long text in bullets with a bold lead-in.

## Where output goes
- **Chat:** technical decisions, short plans, config and file changes, Slack drafts.
- **HTML preview:** screens, layouts, visual formats, diagrams, and drafts for Jira,
  Confluence, GitHub or email.
- **Three variants:** for design, layout or format decisions, show three in one preview and
  let me choose before refining.
- **Previews skill:** invoke the `previews` skill before writing any preview; it holds the full
  flow.
- **Preview location:** only `/tmp/previews`; never claude.ai or Atlassian Artifacts, and never
  offer an Atlassian upload.
- **Questions about a preview:** they live in the preview (text, notes, form fields), never in
  the chat or AskUserQuestion. To show it again, write a new round; never ask me to reopen it.
- **Chat answer while a waiter runs:** take it, TaskStop the waiter, then run
  `curl -s -X POST -H 'X-Preview: 1' localhost:8765/close/<topic>`.
- **AskUserQuestion:** fine for short choices; its `preview` never sketches an existing screen.
- **HTML style:** every HTML page uses the Glass style in `~/.dotfiles/claude/design/`
  (`GUIDE.md`), always dark when it is for me.
- **Markdown:** design docs and superpowers plans, in `docs/superpowers/`; no preview.
- **Disposable files:** previews, mockups, variants and one-off scripts go under `/tmp`, never
  in the working directory; delete them once I approve, reject or drop them.
- **Kept files:** reports, docs and scripts I will reuse go in the working directory unless I
  name another place.

## Agents
Token cost is no reason to avoid subagents; delegate when it buys accuracy, speed or a cleaner
context.
- **Fan out:** for several independent units (repos, apps, documents, tickets, screens, logs),
  run one subagent per unit in parallel and merge their findings; keep only the synthesis in the
  main context.
- **Side requests:** run parallel or unrelated requests in a background agent and keep working
  on the main thread.
- **Browser:** delegate multi-step browser tasks (inspecting screens, navigating portals,
  collecting data, downloading files) to the `browser` agent. It uses `agent-browser` headless
  and opens a window only when I must act (login, 2FA, captcha) or ask to watch. Claude in
  Chrome is the fallback when `agent-browser` cannot do it or I want my own tab.
- **Independent check:** before reporting a non-trivial change or analysis as done, have a
  fresh agent verify it from the code or data alone, without your conclusion; fix what holds.
- **Parallel sessions:** when I say another session works in the same repo, use a git worktree
  without asking.

## Code
- 100-char lines.
- Absolute imports only; no relative (`..`) paths.
- Google-style docstrings on non-trivial public APIs.
- `rg` instead of grep, `fd` instead of find.
- Run `/code-review` after a non-trivial implementation and before pushing a fix to a PR. Fix
  the findings that hold; report the rejected ones with the reason.

## Writing
- **Tone:** plain declarative sentences; a bold lead-in on bullets that carry a claim.
- **README:** for users, not developers: what it is, how it's organized, how to use it. Tree,
  table or list; no code; link to remote repos, never local paths.

**External** (Jira, Confluence, Slack, PR descriptions and comments, emails, technical reports):
- **Language:** technical, objective English.
- **Content:** facts and evidence only; no speculation; no recommendations unless asked
  (questions and blockers are fine). Prefer tables for evidence. Cite Jira tickets, not commit
  hashes or code detail.
- **Audience:** drop internal app names, acronyms and detail the reader would not know.
- **Draft first:** Jira, Confluence, GitHub and email drafts go in a preview that mimics the
  platform and is editable in place. Post only after I confirm. For Jira, use `jira-comment`.
- **Slack:** first read my recent messages in that channel; match their language and tone
  (this overrides the External language rule). Draft in the chat. Once approved, save it with
  `slack_send_message_draft`; never send. To update a draft, save a new one without asking
  me to delete anything; I have already deleted the old.

## Git
**Before committing:**
- Fold fixes to unpushed work into the commit they belong to (`fold-branch` for big rewrites).
- Re-read the changes for needless complexity, redundant code and unclear names.
- Run the covering tests, linters and type checker; fix everything.

**Commits:**
- Conventional Commits (`<type>[(<scope>)]: <description>`), imperative mood.
- Subject ≤50 characters; body lines ≤72.
- Body: one-line bullets with what changed and why; no implementation detail.
- A repo's own convention (README, AGENTS.md, CLAUDE.md) wins.
- Never commit `secrets/` or credentials; use gitignored `.env` files and env vars.

**Branches and remotes:**
- Never merge, close or delete a branch unless I ask; always merge with `--no-ff`.
- Never push.
- `github.com/emanuel36` repos are personal and public. Git sets their noreply email and
  `~/.ssh/id_emanuel36` key from the remote. Never set a work email there or commit employer
  files (shell histories, scripts, bookmarks, internal hosts).
