# previews: a native preview window in Tauri

## Why

The `previews` skill shows Claude's HTML previews (design variants, mockups, drafts) in a
Chrome `--app` window. The user wants the window to do one thing: show how something will
look, let them pick a variant and confirm. Today it also keeps every version of every
preview, lists versions, and spends most of its server code guessing whether the Chrome window
is open (event-stream liveness, grace timers, `xdotool` placement). The user wants a real
native window with its own icon, in the iOS 26 Glass look, and nothing more.

## Goals

- **Native window:** a Tauri app with its own icon, a `.desktop` entry and the system's own
  title bar (Ubuntu's minimise, maximise and close), so minimising works like any window.
- **Raised, not pinned:** a new preview brings the window above the others once, without
  taking focus; it is not always on top (user's note in round "Escolha na barra esquerda").
- **Everything in the left sidebar** (preview round "Escolha na barra esquerda", option
  "Lista com atalhos"; this replaces the earlier "Controles no título" bar, which the user
  rejected after seeing it overflow): the sidebar is always shown and holds, top to bottom,
  a "Previews" section (one row per open preview: page title, project, a discreet × that
  dismisses it alone), a separator, a "Variantes" section of numbered rows (`1`…`n` key hint,
  full variant title, ✓ on the selected one), a hint line ("1–n ou ↑ ↓ para trocar · Enter
  confirma"), then the notes field and `Confirmar` at the bottom. The content area is free.
- **Keyboard:** digits pick a variant, ↑ ↓ move the selection, Enter confirms, when focus is
  not in a text field.
- **Previews without variants** (a diagram, a draft to approve) show no "Variantes" section
  and keep the notes and `Confirmar` (user's choice).
- **Controls stay Glass** inside the window (user's choice); only the title bar is native.
- **Icon:** "Variantes empilhadas": three ivory cards fanned on a clay gradient, an organic
  spark on the front card. Source: `claude/skills/previews/app/icon.svg`. The
  spark is drawn for this app; it is not Anthropic's logo.
- **Server in Rust, inside the app:** one process owns the HTTP API, the tabs and the window,
  so the window state is known directly instead of inferred.
- **Same HTTP API for the clients:** `wait.py`, `shot.sh` and the hooks keep working with small
  changes; the skill's instructions barely change.

## Non-goals

- **No version history.** No `.history/`, no snapshots, no version list, no `version` in a
  choice. Each round overwrites the file; nothing is kept.
- **No change list or visual diff** between rounds (dropped in round 1).
- **No grid, carousel, sheet, queue or one-window-per-preview layouts** (dropped).
- **No change to how previews are written:** same `/tmp/previews/<topic>.html`,
  `data-variant`/`data-title`, named form fields, `window.previewData`.
- **No change to the ownership and delivery hooks' logic** beyond dropping versions.

## Anti-goals

- The window steals focus or keyboard input from the terminal when a preview arrives.
- A preview page opened on its own (headless screenshot, plain browser) draws window chrome.
- A choice reaches the wrong session, or a waiter hangs after the window is closed.

## Current state

Code in `claude/skills/previews/` (linked to `~/.claude/skills/previews`):

| Part | Role today | Fate |
|---|---|---|
| `scripts/serve.py` | Server, tabs, Chrome window, versions, tokens | Replaced by Rust |
| `scripts/tabs.py` | `.tabs.json` with open tabs | Moves to Rust |
| `scripts/store.py` | Folder layout, versions, choices, owners | Trimmed: no versions |
| `scripts/choices.py` | UserPromptSubmit hook, delivers choices | Trimmed: no versions |
| `scripts/wait.py` | Shows a topic, blocks until answered | Kept, small changes |
| `scripts/own.py` | PostToolUse hook, records owners | Unchanged |
| `scripts/block_open.py` | PreToolUse hook, blocks `xdg-open` etc. | Unchanged |
| `scripts/open.sh` | SessionStart hook, (re)starts the server | Starts the app |
| `scripts/shot.sh` | Headless screenshot of a preview | One PNG per variant |
| `assets/shell.html` | Window page: sidebar + iframes | Rewritten for the new bar |
| `assets/bar.html` | Choice control injected into every preview | Removed |
| `scripts/test_previews.py` | Tests for all of the above | Split: Rust + Python |

HTTP routes today, all on `127.0.0.1:8765`, Host-checked, POSTs need a same-origin `Origin`
or `X-Preview: 1`:

- `GET /state` → `{"tabs": [{topic, project, since}], "window": bool, "started": epoch}`
  (the new server adds `mtime` to each tab)
- `GET /<topic>.html` → the preview, with the choice bar and a reload script injected
- `GET /events` → event streams (window liveness, page reload)
- `POST /show/<topic>` `{"project"}` → open or select the tab, open the window
- `POST /choice/<topic>` `{variant, title, notes, fields, …}` → write the choice, close the tab
- `POST /close/<topic>` → close the tab (used when the user answers in the chat)
- `POST /dismiss/<topic>` → write `{"dismissed": true}` unless a choice is pending, close

## Approaches

1. **Tauri window only, Python server kept.** Smallest rewrite, but two processes must share
   the window state over some channel, which is where today's grace timers come from.
2. **Tauri app with the server embedded in Rust (chosen).** One process; the window state is a
   field, not a guess. Costs a rewrite of the server and its tests. Rust is needed for Tauri
   anyway. The user picked this.
3. **Electron or pywebview.** Offered; the user picked Tauri.

## Design

### Process and lifecycle

- **One binary,** `preview-window`, built from a Cargo project in
  `claude/skills/previews/app/` and installed to `~/.local/bin/preview-window`.
- **Started by `open.sh`** at SessionStart, detached, as today; restarted when the installed
  binary is newer than the running process's `started` (from `/state`), as today with
  `serve.py`.
- **Runs with no window.** The server lives as long as the process. The window is created on
  the first `/show` and destroyed when the last tab closes; the process keeps running.
- **Single instance:** if the port is taken by a live `preview-window`, a second start exits.
- **Needs a display (my call):** GTK connects to X at startup, so without a display the whole
  process, server included, does not run. Previews are only useful with a screen, so this is
  accepted: `open.sh` starts the app only when `DISPLAY` is set, and `wait.py` reports "not on
  screen" otherwise, as today when the window cannot open.

### Window

- **Native decorations** (`decorations: true`): the window manager draws the title bar and
  its buttons; the page draws no window controls. The title is "Previews".
- **Not always on top.** Shown without taking focus (`focused(false)` on creation; never call
  `set_focus`). On every `/show` the window is raised above other windows once without focus
  (for example by setting always-on-top and clearing it right after); a minimised window is
  asked to restore, which GNOME may only flag for attention (user's decision).
- **Placement:** on the first monitor that is not the primary one, filling it; with one monitor,
  a 1200×800 window centred on it. Placement uses Tauri's monitor API, not `xdotool`.
- **Icon:** the chosen SVG rendered to PNG sizes (32, 128, 256, 512) at build time and
  embedded; the `.desktop` file points at the 512 px PNG installed under
  `~/.local/share/icons/hicolor/`. `StartupWMClass` matches the window class so docks group it.
- **Closing the window** (button, `Alt+F4`, window manager) dismisses every open tab at once:
  each gets `{"dismissed": true}` unless a choice is already pending.

### Window page (`assets/shell.html`, rewritten)

- **Sidebar:** as in Goals: Previews rows, Variantes rows with key hints and ✓, the hint line,
  notes textarea and `Confirmar` (`.btn.primary`) at the bottom; always visible; long titles
  wrap or truncate inside the sidebar width, nothing overlaps. The notes go with the choice.
- **Content:** one iframe per open tab, same origin (`http://localhost:8765/<topic>.html`), only
  the selected one visible. The shell reads variants from the iframe's DOM and switches them by
  toggling `hidden` on the `data-variant` elements, as `bar.html` does today.
- **Preview rows:** the page's `<title>` (falls back to the topic), the project and the ×
  that posts `/dismiss/<topic>`. Selection is tint-filled. Tabs keep opening order; a new tab
  is selected.
- **Confirm:** posts `/choice/<topic>` with `variant`, `title` (the variant's `data-title`),
  `notes`, `fields` (named form fields of the iframe) and `window.previewData(variant)` when
  defined, merged as today. The tab closes; with no tabs left the window closes.
- **Reload:** each tab in `/state` carries its preview's `mtime`; the shell polls `/state`
  every 500 ms and reloads an iframe whose `mtime` changed, keeping the selected variant when
  it still exists. Polling keeps the shell working in a plain browser for tests.
- **Style:** Glass tokens come from `claude/design/glass.css`, injected into the shell at
  serve time as `serve.py` does now (`:root` rules only). Always dark.

### Server (Rust, `axum` on Tokio inside the Tauri process)

- **Routes kept:** `GET /state`, `GET /<topic>.html` and other files under `/tmp/previews`,
  `POST /show|choice|close|dismiss/<topic>`, with the same Host check and the same POST trust
  rule (`Origin` of the server, or `X-Preview: 1` without `Origin`).
- **`GET /<topic>.html` serves the file unchanged:** no bar, no reload script. A page opened
  alone is just the page.
- **`GET /<topic>.html?variant=<id>` (my call):** the same file with one injected `<style>`
  that hides every `[data-variant]` except `<id>`. Only `shot.sh` uses it, so a headless
  screenshot shows one variant, as the injected bar did before.
- **`/state.window`** is true while the window exists.
- **Routes removed:** `GET /events` and `GET /.history/…`.
- **Tabs:** kept in memory and mirrored to `/tmp/previews/.tabs.json` so a restarted app
  restores its tabs (and reopens the window) and `wait.py` keeps waiting across an upgrade.
- **Files:** choices are written atomically as `<topic>.choice.json` (temp file + rename;
  `dismiss` does not replace a pending choice), the same contract the Python hooks read.
- **Startup cleanup:** removes `.choice-*` temp files older than an hour, pending choices
  older than a day, and leftovers of the old layout (`.history/`, `.draft/`, `.seen/`).

### Python clients and hooks

- **`store.py`:** drops `history`, `versions`, `snapshot`, `valid_version`; keeps `ROOT`,
  `TOPIC`, `write_choice`, `owner`, `set_owner`.
- **`choices.py`:** `deliver` reads and deletes the pending choice (no history folder) and
  returns `Choice confirmed in preview `<topic>`:\n<json>`, or the dismissed text as today.
- **`wait.py`:** unchanged flow (deliver a pending choice, `POST /show`, wait for the tab on
  `/state`, wait for the choice file or the tab to go). Only the version wording goes.
- **`tabs.py` and `serve.py`** are deleted.
- **`open.sh`:** starts `~/.local/bin/preview-window` instead of `serve.py`; if the binary is
  missing it prints one line saying how to build it and exits 0.
- **`shot.sh` (my call):** takes one PNG per variant (`<topic>-<id>.png`, through
  `?variant=<id>`) and prints every path; a page without variants gives one PNG as today. The
  variant ids come from the page's `data-variant` attributes.
- **`SKILL.md`:** step 1 of "Show it" reads every PNG `shot.sh` prints; drop the "server
  keeps every version" line and any version wording in Results.

### Build and install

- **System packages** (needs `sudo`, the user runs it): `libwebkit2gtk-4.1-dev`,
  `libgtk-3-dev`, `librsvg2-dev`; no tray, so no appindicator library. Today neither
  WebKitGTK 4.1 nor GTK 3 dev files are installed; Rust 1.92 is.
- **Build:** `cargo build --release` in `app/`; no `tauri-cli` needed. A script
  `app/install.sh` builds, copies the binary to `~/.local/bin`, installs the icons and the
  `.desktop` file. `target/` is gitignored.
- **`setup/link.sh`** is not changed; `install.sh` is run by hand after pulling a change to
  `app/`.

### Tests

- **Rust:** integration tests on the router (Host check, POST trust, show/choice/close/dismiss
  effects on tabs and files, `dismiss` not replacing a choice, `/state` shape, cleanup) with
  the window behind a trait so tests run headless.
- **Python:** the existing tests for `wait.py`, `choices.py`, `own.py`, `block_open.py` and
  `store.py`, minus versions, run against a small fake server instead of `serve.py`.
- **By hand:** one preview, two previews from two projects, confirm, notes, close window,
  page rewrite reloads, app restart with open tabs, headless `shot.sh`.

## Left to the builder

- Crate choices beyond `tauri`, `axum`, `tokio`, `serde` (for example the SVG to PNG
  step).
- Exact motion of the sidebar and popover, within the Glass tokens.
