# Native preview window Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Chrome `--app` preview window and its Python server with a Tauri app that
embeds the HTTP server in Rust, drops version history, and draws the iPadOS-style title bar.

**Architecture:** A Cargo workspace in `claude/skills/previews/app/` with two crates:
`preview-server` (axum router, tabs, choices, cleanup, Glass tokens; no GTK, so its tests run
headless) and `preview-window` (Tauri binary that owns the window and runs the server on the
same Tokio runtime). The window is reached from the server through a `WindowControl` trait.
The Python hooks and `wait.py` stay as clients of the same HTTP API.

**Tech Stack:** Rust 1.92, Tauri 2, axum 0.8, tokio, serde/serde_json, tempfile; Python 3
`unittest`; HTML/JS with `claude/design/glass.css`.

**Spec:** `docs/superpowers/specs/2026-12-05-preview-window-design.md`

## Global Constraints

- Server binds `127.0.0.1:8765` only; serves files from `/tmp/previews`.
- Host header must be `localhost:8765` or `127.0.0.1:8765`, else 403.
- POST is trusted when `Origin` is `http://localhost:8765` or `http://127.0.0.1:8765`, or when
  there is no `Origin` and `X-Preview: 1` is set; else 403.
- Topic regex: `[A-Za-z0-9_-]+`.
- No version history anywhere: no `.history/`, no `version` in choices or messages.
- Choice files: `/tmp/previews/<topic>.choice.json`, written atomically (temp `.choice-*` in
  the same folder, then rename; `dismiss` links instead so a pending choice is never replaced).
- Tabs mirror: `/tmp/previews/.tabs.json`, list of `{"topic","project","since"}`.
- Window: frameless, always on top, never takes focus; secondary monitor filled, else 1200×800
  centred on the only one.
- Shell always dark; tokens come from `claude/design/glass.css` `:root` rules.
- Code: 100-char lines, Google-style docstrings on non-trivial public APIs (Python), `///` on
  public Rust items; absolute imports in Python (scripts import siblings by name, as today).
- Commits: Conventional Commits, scope `previews`, subject ≤50 chars, body lines ≤72, ending
  with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Never push.
- Python tests: `/usr/bin/python3 -m pytest claude/skills -q -p no:cacheprovider` from the repo
  root. Rust tests: `cargo test -p preview-server` in `claude/skills/previews/app/`.

## Review Focus

- **Preview rewritten while shown:** the shell reloads that tab's iframe and keeps the selected
  variant if its id still exists (Task 6 checks it by hand; Task 3 pins `mtime` in `/state`).
- **Choice and dismiss race:** a `dismiss` (window closed, ×) after a `choice` must not
  overwrite the choice (Task 2 test `dismiss_keeps_pending_choice`, Task 3 route test).
- **Topic with path tricks** (`../x`, `a/b`, `%2e%2e`): POST routes 404, GET never leaves
  `/tmp/previews` (Task 3 test `traversal_is_refused`).
- **App restarted with open tabs:** tabs come back from `.tabs.json` and the window reopens, so a
  running `wait.py` keeps waiting (Task 2 test `tabs_survive_reload`, Task 5 startup).
- **Preview opened in a plain browser or headless:** served unchanged, no chrome drawn; with
  `?variant=` only that variant shows (Task 3 tests `page_served_unchanged`,
  `variant_query_hides_others`).

---

### Task 1: Python side without versions

Trims the Python modules to the new contract and moves their tests onto a fake server, so they
no longer import `serve.py` or `tabs.py`.

**Files:**
- Modify: `claude/skills/previews/scripts/store.py`
- Modify: `claude/skills/previews/scripts/choices.py`
- Modify: `claude/skills/previews/scripts/wait.py` (docstring and messages only)
- Modify: `claude/skills/previews/scripts/test_previews.py`
- Create: `claude/skills/previews/scripts/fake_server.py` (test helper)

**Interfaces:**
- Produces: `store.ROOT`, `store.TOPIC`, `store.write_choice(topic, data, replace=True) -> bool`,
  `store.owner(topic) -> str | None`, `store.set_owner(topic, session)`;
  `choices.deliver(topic) -> str` (reads and deletes the choice file);
  `fake_server.FakeServer(root)` with `.port`, `.tabs: list[dict]`, `.window: bool`,
  `.start()`, `.stop()`, implementing `GET /state`, `POST /show|choice|close|dismiss/<topic>`
  with the same file effects as the Rust server (choice file + tab removal).

- [ ] **Step 1: Rewrite the tests for the new contract**

In `test_previews.py`: delete `SnapshotTest`, `BarTest`, `TokensTest`, `TabsTest`,
`ServerTest`, `CleanupTest`, `test_forged_version_stays_in_history`,
`test_outdated_choice_names_current_version`; drop `import serve` and `import tabs`. Base
`WaitTest` on `PreviewTest` + `FakeServer`. Change and add:

```python
def test_owner_receives_choice_once(self):
    # after choices.main() delivers it:
    self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "a.choice.json")))
    self.assertFalse(os.path.exists(os.path.join(self.tmp.name, ".history")))

def test_choice_text_has_no_version(self):
    store.write_choice("a", {"variant": "b", "title": "B"})
    text = choices.deliver("a")
    self.assertTrue(text.startswith("Choice confirmed in preview `a`:\n"))
    self.assertNotIn("version", text)

def test_dismissed_choice_text(self):
    store.write_choice("a", {"dismissed": True})
    self.assertEqual(choices.deliver("a"),
                     "Preview `a` was closed without a choice; ask in the chat what to do "
                     "with it.")
```

Keep every `WaitTest` case (`test_wait_returns_choice`, `…_reports_dismissal`,
`…_fails_without_window`, `…_fails_when_server_dies`, `…_fails_for_missing_preview`,
`…_delivers_choice_from_earlier_round_instead_of_showing`,
`…_choice_already_delivered_by_hook`, `…_rejects_bad_topic`,
`…_reports_close_without_choice`), driving the fake server instead of `serve.shells`.

- [ ] **Step 2: Run the tests and see them fail**

Run: `/usr/bin/python3 -m pytest claude/skills/previews -q -p no:cacheprovider`
Expected: FAIL (`fake_server` missing, version text still produced).

- [ ] **Step 3: Implement**

`store.py`: delete `history`, `versions`, `snapshot`, `valid_version` and the `filecmp`/`shutil`
imports; update the module docstring (no `.history/`). `choices.py`: `deliver` reads the file,
`os.remove`s it, returns the dismissed text or
``f"Choice confirmed in preview `{topic}`:\n{text}"``.
`wait.py`: no logic change. `fake_server.py`: `ThreadingHTTPServer` on port 0 in a thread;
`/show` returns 404 when `<root>/<topic>.html` is missing, else appends the tab;
`/choice` writes the body with `store.write_choice` and removes the tab; `/dismiss` writes
`{"dismissed": true}` with `replace=False` and removes the tab; `/close` removes the tab.

- [ ] **Step 4: Run the tests and see them pass**

Run: `/usr/bin/python3 -m pytest claude/skills/previews -q -p no:cacheprovider`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add claude/skills/previews/scripts
git commit -m "refactor(previews): drop versions from the clients"
```

---

### Task 2: preview-server crate: tabs, choices, cleanup, tokens

**Files:**
- Create: `claude/skills/previews/app/Cargo.toml` (workspace: `server`, `window`)
- Create: `claude/skills/previews/app/server/Cargo.toml`
- Create: `claude/skills/previews/app/server/src/lib.rs`
- Create: `claude/skills/previews/app/server/src/store.rs`
- Create: `claude/skills/previews/app/server/src/tabs.rs`
- Create: `claude/skills/previews/app/server/src/tokens.rs`
- Modify: `.gitignore` (add `claude/skills/previews/app/target/`)

**Interfaces:**
- Produces:
  - `store::is_topic(s: &str) -> bool`
  - `store::write_choice(root: &Path, topic: &str, data: &serde_json::Value, replace: bool)
    -> io::Result<bool>`
  - `store::cleanup(root: &Path, now: SystemTime) -> io::Result<()>`
  - `tabs::Tab { topic: String, project: String, since: f64 }` (serde)
  - `tabs::Tabs::load(root: &Path) -> Tabs`, `.list() -> Vec<Tab>`,
    `.show(topic, project)`, `.close(topic) -> bool`, `.dismiss(topic) -> io::Result<()>`,
    `.dismiss_all() -> io::Result<()>`; each change rewrites `.tabs.json` atomically. Shared
    as `Arc<Mutex<Tabs>>` by later tasks.
  - `tokens::root_tokens(css: &str) -> String`

- [ ] **Step 1: Write the failing tests** (unit tests in each module, `tempfile::TempDir` roots)

```rust
#[test] fn topic_regex() { assert!(is_topic("a-B_9")); assert!(!is_topic("../x"));
    assert!(!is_topic("")); assert!(!is_topic("a/b")); }
#[test] fn write_choice_replaces() { /* write {"a":1} then {"a":2} with replace=true →
    file holds {"a":2}, returns true; no .choice-* left */ }
#[test] fn dismiss_keeps_pending_choice() { /* write {"variant":"x"}; write_choice(..,
    {"dismissed":true}, false) returns false; file still holds variant x */ }
#[test] fn show_adds_once_and_moves_last() { /* show a, show b, show a → topics [b, a] */ }
#[test] fn close_reports_whether_open() { /* close a → true; again → false */ }
#[test] fn tabs_survive_reload() { /* show a; Tabs::load(root).list() has a */ }
#[test] fn load_survives_garbage() { /* .tabs.json = "{" → empty list */ }
#[test] fn dismiss_all_writes_each_dismissed() { /* tabs a,b; a has a pending choice →
    a keeps it, b gets {"dismissed":true}; list empty */ }
#[test] fn cleanup_drops_old_layout() { /* .history/, .draft/, .seen/ removed; .choice-x aged
    2 h removed; a.choice.json aged 2 days removed; fresh b.choice.json kept */ }
#[test] fn keeps_only_root_rules_and_their_media() { /* the TokensTest.CSS sample from the
    old test_previews.py → exactly the six KEPT lines, joined by "\n" */ }
```

Copy the CSS sample and the six expected lines verbatim from the deleted `TokensTest`
(git show HEAD~1:claude/skills/previews/scripts/test_previews.py).

- [ ] **Step 2: Run them and see them fail**

Run: `cargo test -p preview-server` (in `app/`)
Expected: FAIL to compile (functions missing).

- [ ] **Step 3: Implement the four modules**

`tokens.rs` ports `serve.py`'s `rules`, `root_selectors` and `tokens(":root")`: strip
`/* */` comments, split top-level rules by brace depth (skip `;`-terminated statements), keep
a rule when every comma-separated selector (commas inside `:not(...)` do not split) matches
`:root` followed only by `.class`, `[attr]` or `:not(...)`; keep `@media` blocks whose inner
rules all qualify, written as `"{prelude} {{{inner rules joined}}}"`; plain rules as
`"{selectors joined by ", "} {{{block}}}"`. Dates use `SystemTime`; ages as in the spec (one
hour for `.choice-*`, one day for `*.choice.json`).

- [ ] **Step 4: Run them and see them pass**

Run: `cargo test -p preview-server`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add .gitignore claude/skills/previews/app
git commit -m "feat(previews): add the Rust preview store"
```

---

### Task 3: preview-server router

**Files:**
- Create: `claude/skills/previews/app/server/src/router.rs`
- Modify: `claude/skills/previews/app/server/src/lib.rs`
- Test: `claude/skills/previews/app/server/tests/router.rs`

**Interfaces:**
- Consumes: Task 2 `store`, `tabs`, `tokens`.
- Produces:
  - `pub trait WindowControl: Send + Sync { fn open(&self); fn close(&self);
    fn is_open(&self) -> bool; }` — `open` is called after every `/show`, `close` when the
    last tab goes.
  - `pub struct AppState { pub root: PathBuf, pub tabs: Arc<Mutex<Tabs>>,
    pub window: Arc<dyn WindowControl>, pub shell_html: PathBuf, pub glass_css: PathBuf,
    pub started: f64 }`
  - `pub fn router(state: AppState) -> axum::Router`
  - `pub async fn serve(state: AppState, listener: tokio::net::TcpListener) -> io::Result<()>`
  - `/state` JSON: `{"app": "preview-window", "tabs": [{"topic","project","since","mtime"}],
    "window": bool, "started": f64}`; `mtime` is the preview file's mtime in seconds, or null.

- [ ] **Step 1: Write the failing tests** (`tower::ServiceExt::oneshot`, a `FakeWindow` that
  counts `open`/`close` and holds `is_open`)

```rust
#[tokio::test] async fn foreign_host_rejected()        // Host: evil.com → 403
#[tokio::test] async fn foreign_origin_rejected()      // POST /show/a, Origin http://x → 403
#[tokio::test] async fn x_preview_without_origin_ok()  // POST /show/a, X-Preview: 1 → 200
#[tokio::test] async fn show_missing_preview_404()
#[tokio::test] async fn show_opens_window_and_lists_tab() // tabs [a], project from body,
                                                          // FakeWindow.open called
#[tokio::test] async fn choice_writes_file_and_closes()   // body {"variant":"b"} → file has
                       // variant b; tab gone; FakeWindow.close called when it was the last
#[tokio::test] async fn close_writes_no_choice()
#[tokio::test] async fn dismiss_keeps_pending_choice_route()
#[tokio::test] async fn bad_body_is_400()               // POST /choice/a with "{" → 400
#[tokio::test] async fn state_has_mtime_and_window()    // mtime ≈ file mtime; window = is_open
#[tokio::test] async fn page_served_unchanged()         // GET /a.html body == file bytes
#[tokio::test] async fn variant_query_hides_others()    // GET /a.html?variant=b contains
    // "<style>[data-variant]:not([data-variant=\"b\"]){display:none!important}</style>"
    // before </head> (or at the start when there is no </head>)
#[tokio::test] async fn shell_gets_tokens()             // GET / replaces "/* @glass-tokens */"
#[tokio::test] async fn traversal_is_refused()          // POST /show/..%2Fx → 404;
                                                        // GET /../etc/passwd → 404
#[tokio::test] async fn history_route_gone()            // GET /events → 404
```

- [ ] **Step 2: Run them and see them fail**

Run: `cargo test -p preview-server --test router`
Expected: FAIL to compile.

- [ ] **Step 3: Implement `router.rs`**

Host check and POST trust as a `middleware::from_fn`. Static files with
`tower_http::services::ServeDir` rooted at `root` for everything except `/`, `/state`, `.html`
pages (handled to support `?variant=`) and POSTs. `Cache-Control: no-store` on every response.
`variant` must pass `is_topic`, else ignore it. After `/choice`, `/dismiss` or `/close`
empties the tabs, call `window.close()`.

- [ ] **Step 4: Run them and see them pass**

Run: `cargo test -p preview-server`
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add claude/skills/previews/app/server
git commit -m "feat(previews): serve previews from Rust"
```

---

### Task 4: Install the system libraries (user)

Not code. Ask the user to run, in the session prompt:

```
! sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev librsvg2-dev
```

- [ ] **Step 1:** Check `pkg-config --modversion webkit2gtk-4.1 gtk+-3.0` prints two versions.
  Stop and report if it does not.

---

### Task 5: preview-window Tauri app

**Files:**
- Create: `claude/skills/previews/app/window/Cargo.toml` (bin `preview-window`)
- Create: `claude/skills/previews/app/window/build.rs` (`tauri_build::build()`)
- Create: `claude/skills/previews/app/window/tauri.conf.json`
- Create: `claude/skills/previews/app/window/capabilities/default.json`
- Create: `claude/skills/previews/app/window/src/main.rs`
- Create: `claude/skills/previews/app/window/icons/` (PNGs 32, 128, 256, 512 + `icon.png`)
- Create: `claude/skills/previews/app/icon.svg` (moved from
  `docs/superpowers/assets/preview-window-icon.svg`)

**Interfaces:**
- Consumes: `preview_server::{AppState, WindowControl, serve, tabs::Tabs, store::cleanup}`.
- Produces: binary `preview-window`; window label `"main"`; window class/`StartupWMClass`
  `preview-window`.

- [ ] **Step 1: Config**

`tauri.conf.json`: `productName` "Previews", `identifier` "dev.previews.window",
`app.withGlobalTauri: true`, `app.windows: []` (created in code), `bundle.icon` the PNGs,
`build.frontendDist` pointing at an empty `dist/` (the window loads
`http://localhost:8765/` as an external URL). Capability for `main`, remote URL
`http://localhost:8765/*`, permissions `core:window:allow-close`,
`core:window:allow-minimize`, `core:window:allow-toggle-maximize`,
`core:window:allow-start-dragging`.

- [ ] **Step 2: Icons**

Render `app/icon.svg` with `rsvg-convert -w N -h N` to `window/icons/{32x32,128x128,
256x256,512x512}.png` and `icon.png` (512). Commit the PNGs; the SVG stays the source.

- [ ] **Step 3: `main.rs`**

- Before Tauri starts: `std::net::TcpListener::bind("127.0.0.1:8765")` (set non-blocking and
  converted with `tokio::net::TcpListener::from_std` inside the runtime); on failure GET
  `/state` and exit
  0 when `app == "preview-window"`, else exit 1 with a message.
- `store::cleanup(root, now)`; `Tabs::load(root)`.
- `TauriWindow` implements `WindowControl` via `AppHandle::run_on_main_thread`:
  `open` creates `"main"` if missing with `WebviewUrl::External("http://localhost:8765/")`,
  `decorations(false)`, `always_on_top(true)`, `focused(false)`, `visible(true)`, placement
  from `available_monitors()`/`primary_monitor()` (first non-primary: its position and size;
  else 1200×800 centred); a later `open` does nothing (no `set_focus`). `close` destroys it.
  `is_open` reads an `AtomicBool` set on create and cleared on `Destroyed`.
- `on_window_event` `CloseRequested`: `tabs.lock().dismiss_all()`, then let it close.
- Run `serve(state, listener)` on `tauri::async_runtime::spawn`. `RunEvent::ExitRequested`
  calls `prevent_exit()` so the process stays alive with no window.
- If the restored tabs are non-empty, call `window.open()` once the app is ready.
- Paths: `root` `/tmp/previews` (created if missing); `shell_html` is
  `$PREVIEWS_ASSETS/shell.html` and `glass_css` is `$PREVIEWS_GLASS`, both set by `open.sh`
  (the installed binary lives outside the repo, so it cannot find them on its own).

- [ ] **Step 4: Build**

Run: `cargo build --release -p preview-window` (in `app/`)
Expected: builds; `cargo test -p preview-server` still passes.

- [ ] **Step 5: Smoke test**

Run `PREVIEWS_ASSETS=… PREVIEWS_GLASS=… target/release/preview-window &`, write
`/tmp/previews/smoke.html`, `curl -s -X POST -H 'X-Preview: 1' -d '{"project":"x"}'
localhost:8765/show/smoke`. Expected: a frameless window on top, terminal keeps focus, `/state`
shows `"window": true`. Close it with the window manager: `/tmp/previews/smoke.choice.json`
holds `{"dismissed": true}`. Kill the process; delete the smoke files.

- [ ] **Step 6: Commit**

```bash
git add claude/skills/previews/app docs/superpowers/assets
git commit -m "feat(previews): add the Tauri preview window"
```

---

### Task 6: Window page

**Files:**
- Modify (rewrite): `claude/skills/previews/assets/shell.html`

**Interfaces:**
- Consumes: `GET /state` (Task 3), `POST /choice|dismiss/<topic>`, Tauri JS API
  `window.__TAURI__.window.getCurrentWindow()` when present.

- [ ] **Step 1: Write the page**

Structure from the spec's "Window page" section and the chosen mockups:
- Title bar (`data-tauri-drag-region`, 56 px, Glass): three dots (close, minimise, maximise →
  Tauri `close()`, `minimize()`, `toggleMaximize()`; hidden when `__TAURI__` is absent) ·
  `.tabs` segmented control centred, one button per variant (`data-title`, fallback id),
  hidden with fewer than two variants · `Notas` (`.btn.small`, opens a `.popover` with a
  textarea) · `Confirmar` (`.btn.primary.small`).
- Sidebar (`.glass`, 210 px) visible only with ≥2 tabs, sliding with `--dur`/`--ease-out`;
  rows: iframe `document.title` or topic, project in `.sub`, × posting `/dismiss/<topic>`;
  selected row tint-filled.
- One same-origin iframe per tab; only the selected one visible; a new tab becomes selected.
- Variant switching sets `hidden` on `[data-variant]` in the iframe and injects
  `[data-variant][hidden]{display:none!important}`; ← → switch when focus is not in a field;
  the chosen variant is remembered per topic in `sessionStorage`.
- Confirm posts `{variant, title, notes, fields}` plus `data: window.previewData(el)` when the
  iframe defines it; `fields` collected exactly as `bar.html` `fields()` did (skip fields inside
  hidden variants; checkbox groups as arrays). Pages with no variant post
  `{notes, fields}` (and `data` when defined).
- Poll `/state` every 500 ms, one request at a time; add/remove iframes to match the tabs;
  reload an iframe when its `mtime` changes and restore its variant.
- Glass: `<html class="dark">`, `/* @glass-tokens */` inside `<style>`, only token-based rules.

- [ ] **Step 2: Check it in a plain browser**

With the app or `cargo run -p preview-window` serving, show two previews (one with three
variants, one without), then:
`google-chrome --headless=new --window-size=1400,900 --screenshot=/tmp/shell.png
http://localhost:8765/` and read the PNG. Expected: sidebar with two rows, segmented control
for the first preview, no window dots (no Tauri). With one preview: no sidebar.

- [ ] **Step 3: Check it in the app by hand**

Confirm a variant with notes → choice file has variant, title, notes; × on a row → that
preview gets `{"dismissed": true}` and the sidebar leaves when one is left; rewrite a shown
preview → it reloads on the same variant.

- [ ] **Step 4: Commit**

```bash
git add claude/skills/previews/assets/shell.html
git commit -m "feat(previews): draw the new window page"
```

---

### Task 7: Install, hooks and cleanup of the old server

**Files:**
- Create: `claude/skills/previews/app/install.sh`
- Create: `claude/skills/previews/app/preview-window.desktop`
- Modify: `claude/skills/previews/scripts/open.sh`
- Modify: `claude/skills/previews/scripts/shot.sh`
- Modify: `claude/skills/previews/SKILL.md`
- Delete: `claude/skills/previews/scripts/serve.py`, `scripts/tabs.py`, `assets/bar.html`

**Interfaces:**
- Consumes: binary from Task 5; `?variant=` from Task 3.

- [ ] **Step 1: `install.sh`**

`cargo build --release -p preview-window`; install the binary to
`~/.local/bin/preview-window`, `window/icons/512x512.png` to
`~/.local/share/icons/hicolor/512x512/apps/preview-window.png`, the `.desktop` file to
`~/.local/share/applications/` (`Name=Previews`, `Exec=preview-window`,
`Icon=preview-window`, `StartupWMClass=preview-window`, `NoDisplay=true`).

- [ ] **Step 2: `open.sh`**

Same flow as today with: the newest-code check uses the mtime of
`~/.local/bin/preview-window`; `ours()` matches a cmdline ending in `preview-window`; start
with `DISPLAY` set only (exit 0 when unset) as
`PREVIEWS_ASSETS=<skill>/assets PREVIEWS_GLASS=<repo>/claude/design/glass.css setsid -f
~/.local/bin/preview-window`; when the binary is missing print
`preview-window is not installed; run claude/skills/previews/app/install.sh` and exit 0.

- [ ] **Step 3: `shot.sh`**

Read the variant ids from the served page (`curl` + `grep -o 'data-variant="[^"]*"'`); for each
id screenshot `…/<topic>.html?variant=<id>` to `/tmp/previews/.shots/<topic>-<id>.png`; with no
ids, one `<topic>.png` as today. Print every path, one per line; exit 1 if any fails.

- [ ] **Step 4: `SKILL.md`**

"Show it" step 1: run `shot.sh` and read every PNG it prints. Remove "The server keeps every
version, so a new round loses nothing." and "If it is not for the latest version, say so
before acting." Describe the window as: one title bar with the variants, Notas and Confirmar;
a sidebar listing the open previews appears when there are several.

- [ ] **Step 5: Delete the old server**

`git rm` `serve.py`, `tabs.py`, `bar.html`. Run
`rg -n "serve\.py|tabs\.py|bar\.html|\.history" claude/` and fix every remaining reference.

- [ ] **Step 6: Verify end to end**

Run `app/install.sh`, then `sh scripts/open.sh`; `/state` answers with `"app":
"preview-window"`. Write a 3-variant preview, run `shot.sh` (three PNGs), run `wait.py` in the
background, confirm in the window → `wait.py` prints the choice without "version". Run the
Python and Rust test suites; both pass.

- [ ] **Step 7: Commit**

```bash
git add -A claude/skills/previews
git commit -m "feat(previews): switch to the native window"
```

---

## Round 2 (after the user saw the real window)

The user rejected the title-bar controls, the drawn window dots and always-on-top. The spec
now says: native decorations, raised once per `/show` but not pinned, and everything in an
always-visible left sidebar ("Lista com atalhos"). See the spec's Goals and Window sections.

### Task 8: Sidebar chooser in the window page

**Files:**
- Modify: `claude/skills/previews/assets/shell.html`

**Interfaces:**
- Consumes: `/state`, `POST /choice|dismiss/<topic>` (unchanged).

- [ ] **Step 1: Rewrite the layout**

No title bar and no window dots. A Glass sidebar (about 250 px, always visible) holds, top to
bottom: section header "Previews" with one row per tab (page title or topic, project in
secondary text, × posting `/dismiss/<topic>`, selected row tint-filled); a separator; section
header "Variantes" with one row per `data-variant` (key hint `1`…`n` in a small filled
label, full `data-title`, ✓ in tint on the selected row, selected row on `--fill2`); the hint
line "1–n ou ↑ ↓ para trocar · Enter confirma" (n = variant count); a flexible gap; the notes
textarea (placeholder "Notas"); `Confirmar` (`.btn.primary`, full width). Without variants the
Variantes section and hint are absent. Long titles wrap inside the sidebar; nothing overlaps.
The content area (iframes) fills the rest.

- [ ] **Step 2: Keyboard**

When focus is not in an input, textarea, select or contenteditable (in the shell or the
iframe): digits 1–9 pick that variant, ↑ ↓ move the selection (wrapping), Enter confirms.
Remove ← → switching. Keep per-topic variant memory, notes per tab, polling, reload, confirm
payloads and error handling as they are.

- [ ] **Step 3: Check**

Dev server (`cargo run -p preview-server --example dev`, port 8766, root `/tmp/previews-dev`):
two previews, one with six long-titled variants, one with none; headless screenshots at
1200×800 and 900×600; Playwright: digits, ↑ ↓, Enter posts the choice, × dismisses.

- [ ] **Step 4: Commit** `feat(previews): choose from the left sidebar`

### Task 9: Native window, raised but not pinned

**Files:**
- Modify: `claude/skills/previews/app/window/src/main.rs`
- Modify: `claude/skills/previews/app/window/capabilities/default.json`

- [ ] **Step 1:** Window builder: `decorations(true)`, `always_on_top(false)`, title
  "Previews", keep `focused(false)` and placement.
- [ ] **Step 2:** `open()` on an existing window: if minimised, `unminimize()` (as now); then
  raise without focus: `set_always_on_top(true)` followed by `set_always_on_top(false)` on
  the main thread. Never `set_focus`. On creation, the window is raised the same way.
- [ ] **Step 3:** Drop the window-control permissions the page no longer uses (close,
  minimize, toggle-maximize, start-dragging); keep the capability valid for the remote URL if
  Tauri still needs it, else remove the file.
- [ ] **Step 4:** fmt, clippy, `cargo test -p preview-server`, release build. No GUI tests
  (the controller runs the final visual check).
- [ ] **Step 5: Commit** `feat(previews): use the native title bar`
