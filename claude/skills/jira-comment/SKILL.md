---
name: jira-comment
description: >-
  Use when the user wants to write, draft, post or update a comment on a Jira ticket: a progress
  update, test results, the tests that approve a pull request, a question or blocker for another
  team, or a closing summary ("vamos fazer um comentário na task", "comenta no ticket",
  "atualiza o ticket com o progresso", "registra no Jira os testes que fiz", a
  pltsci.atlassian.net/browse link with a request to report on it). Not for creating or editing
  tickets, transitioning status, or reviewing a ticket's pull requests.
---

# Jira comment

The shape of a comment depends on the ticket and on what the comment is for, so the user picks
it: three variants open in a preview, the user edits the one they want and confirms it, and only
the confirmed text is posted.

## 1. Gather

- **Ticket:** fetch it with `getJiraIssue` (cloudId `8b1d485a-fc8f-45c4-a6e3-7e16f7731943` for
  pltsci; otherwise `getAccessibleAtlassianResources`): type, status, description, acceptance
  criteria or test cases, and the existing comments, so the new one continues them instead of
  repeating them.
- **Material:** what the user gave in the conversation (test results, a Slack or Teams thread,
  logs), and the work on the current branch when it is a code ticket.
- **Purpose:** progress update, test results, approval of a pull request, question or blocker,
  closing summary. Ask when the material does not make it clear.

## 2. Write three variants

Each variant changes **both the structure and the level of detail**, so the three read
differently, for example:

| Variant | Structure | Detail |
|---|---|---|
| A | Outcome sentence and a results table | Short: what a reader scanning the ticket needs |
| B | One bold-titled block per item (test case, finding, task) with bullets | Medium |
| C | Outcome, then context, evidence table and open items | Full: everything with its evidence |

Pick the three that fit this ticket and purpose; the table is a starting point, not a fixed set.
Every variant follows the external writing rules in the user's CLAUDE.md, plus:

- The first sentence states the outcome.
- When an earlier comment left items open, say which ones this comment resolves.
- Name exact versions, builds, firmware and dates, as they appear in the material.
- Status tables close with a legend line, e.g. `**Legend:** ✅ Completed · ⏳ Pending · 🚫 N/A`.
- Markdown only: headings, bold, lists, tables, code blocks, links. No HTML.

## 3. Show the preview

Write the variants as JSON to `/tmp/jira-comment-<KEY>.json`:

```json
{
  "key": "VP-431",
  "title": "Ticket summary",
  "url": "https://pltsci.atlassian.net/browse/VP-431",
  "purpose": "Test results from the truck session",
  "variants": [
    {"name": "Results table", "detail": "Short", "why": "Readers only need the status",
     "markdown": "..."}
  ]
}
```

```bash
python3 <skill-dir>/scripts/render_editor.py /tmp/jira-comment-<KEY>.json
sh ~/.claude/skills/previews/scripts/shot.sh <topic>
```

The first command writes and prints `/tmp/previews/<topic>.html`; `<topic>` is its file name
without `.html`, `jira-<KEY>-<YYYYmmddHHMMSS>`, new for each comment. Writing it opens
nothing. Read the PNG from `shot.sh` to check the page: Jira look, no visible Markdown (if it
prints no PNG, say so in one line and stop). Then run
`python3 ~/.claude/skills/previews/scripts/wait.py <topic>` in the background and end the turn;
`wait.py` shows the preview in the preview window. The page shows each variant as Jira will
render it; the user switches variants, edits the text in place, may add notes and presses
**Confirm**.

## 4. Post

The output of `wait.py` wakes the session:

- **Confirm with empty notes:** this is the approval. Post exactly `fields.markdown` with
  `addOrEditJiraIssueComment` (`contentFormat: markdown`); to update a comment, pass its
  `commentId`. Reply with the ticket link, then delete `/tmp/jira-comment-<KEY>.json` and
  `/tmp/previews/<topic>.html`.
- **Confirm with notes:** a new round of the same comment. Write new variants that apply the
  notes, rewrite the same page with `render_editor.py /tmp/jira-comment-<KEY>.json --topic
  <topic>`, check it with `shot.sh`, run `wait.py <topic>` again in the background and end the
  turn.
- **A choice from an earlier round** (`wait.py` prints it instead of showing the page): it is a
  real Confirm; handle it as above.
- **Closed without a choice:** ask in the chat what to do with the preview. Post nothing.
- **Closed without a choice reaching the waiter:** the answer came in the chat or with the
  user's message; act on that.
- **Not on screen** (`wait.py` prints that the preview is not on screen): say so and the reason
  in one line. Post nothing.

Post nothing without a Confirm.

## Common mistakes

- **Posting a variant instead of `fields.markdown`.** The user's edits live only in the
  confirmed field.
- **Three variants that differ only in wording.** Vary the structure and the depth.
- **Repeating the ticket description or earlier comments.** Add only what is new.
