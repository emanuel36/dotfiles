---
name: previews
description: >-
  Use before showing the user any HTML preview: three variants of a design, layout or format to
  choose from, a diagram, a screen mockup, or a draft for Jira, Confluence, GitHub or email to
  approve. Covers writing the page, checking it, showing it in the preview window, waiting for
  the choice, new rounds, typed answers and cleanup. Not for design docs or superpowers plans
  (Markdown), Slack drafts (chat) or Artifacts.
---

# Previews

## Write the page
- **Path:** `/tmp/previews/<topic>.html`; nowhere else, never claude.ai or Atlassian Artifacts.
- **Topic:** letters, digits, `-`, `_`. One topic per decision; never reuse another decision's
  or session's topic.
- **Variants:** wrap each in an element with `data-variant="<id>"` and
  `data-title="<short name>"`. A draft to approve is a single `data-variant`.
- **Window adds the controls:** variant switcher, notes field and Confirm button. It sends
  the variant, the notes and the values of named form fields. Never write your own switcher,
  Confirm button or `fetch`; for other data define `window.previewData = variant => ({...})`.
- **Questions live in the page:** its text, the notes field or named form fields; never in the
  chat or AskUserQuestion.
- **Style:** start the page with `<html class="dark">` and paste
  `~/.dotfiles/claude/design/glass.css` into its `<style>`; use its classes and tokens
  (`~/.dotfiles/claude/design/GUIDE.md`). Platform drafts imitate the platform instead, and a
  variant whose subject is another look keeps Glass only around it.

## Existing UIs
- **Faithful:** a preview of a screen that already exists must match what the user sees.
- **Real output:** build each variant in the real code (scratch branch or worktree), run it with
  the user's real data and capture the output: terminal screens with their colours and font,
  web pages as screenshots. Save them under `/tmp/previews/<topic>/` and reference them.
- **No mocks:** never hand-draw an existing UI.

## Show it
1. Run `sh ~/.claude/skills/previews/scripts/shot.sh <topic>` and read every PNG it prints (one
   per variant). Fix a broken or ugly page first. If it prints no PNG, say so in one line and do
   not show the preview.
2. Run `python3 ~/.claude/skills/previews/scripts/wait.py <topic>` with `run_in_background`.
3. End the turn without asking anything. Writing the file alone opens nothing; never open a
   preview any other way.

The window is the native Previews app with the system title bar. A left sidebar lists the
open previews and the variants (numbered; digits or ↑ ↓ switch, Enter confirms), with Notas and
Confirmar at its foot. A new preview raises the window without taking focus.

## Results
- **Confirmed:** Confirm closes the tab and the waiter's output wakes the session with the
  choice.
- **Not on screen:** if `wait.py` says so, say it in one line; do not ask for an opinion.
- **Tab closed, no choice reached it:** the answer came in the chat or with the user's message;
  act on it and ask nothing.
- **Dismissed:** the user closed the tab or window without choosing; ask in the chat what to do.
- **Typed answer while a waiter runs:** take it, TaskStop the waiter, then run
  `curl -s -X POST -H 'X-Preview: 1' localhost:8765/close/<topic>`.
- **Choice from a gone waiter:** it arrives with the next message or from the next `wait.py` of
  that topic, which prints it instead of the new round; act on it first.

## New round
- TaskStop the topic's previous waiter if it still runs.
- Rewrite the same file, check it with `shot.sh` and run `wait.py` again.
- Never ask the user to reopen a preview; write a new round instead.

## Cleanup
Delete the preview and its files once the user approves, rejects or drops it.
