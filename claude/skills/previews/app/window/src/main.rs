//! The preview window: a native Tauri window around the preview server.
//!
//! One process owns the HTTP server, the tabs and the window. The window opens on the first
//! `/show`, is raised without taking focus and is never pinned on top, and closes when the
//! last tab goes; closing it by hand dismisses every tab. A window that goes while tabs remain
//! is opened again, and one that cannot be created dismisses every tab, so no waiter is left
//! without a window. The process stays alive with no window until it is killed.
//!
//! Reads `PREVIEWS_ASSETS` (the folder with `shell.html`) and `PREVIEWS_GLASS` (`glass.css`),
//! both required, and for tests `PREVIEWS_PORT` (default 8765) and `PREVIEWS_ROOT` (default
//! `/tmp/previews`).

use std::env;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use preview_server::router::{serve, AppState, WindowControl};
use preview_server::store::cleanup;
use preview_server::tabs::Tabs;
use serde_json::Value;
use tauri::{
    AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};

/// The label of the only window.
const LABEL: &str = "main";
/// What `/state` reports as `app`, to recognise a server that is already running.
const APP: &str = "preview-window";

/// The Tauri window, created on demand on the main thread.
#[derive(Clone)]
struct TauriWindow {
    app: AppHandle,
    open: Arc<AtomicBool>,
    url: Url,
    tabs: Arc<Mutex<Tabs>>,
}

fn lock(tabs: &Mutex<Tabs>) -> MutexGuard<'_, Tabs> {
    tabs.lock().unwrap_or_else(|e| e.into_inner())
}

impl TauriWindow {
    /// Restores the window, or creates it; on the main thread.
    ///
    /// A window that cannot be created dismisses every tab, so their waiters end. Takes the
    /// tabs lock then, so the caller must not hold it.
    fn show_now(&self) {
        if let Some(window) = self.app.get_webview_window(LABEL) {
            if window.is_minimized().unwrap_or(false) {
                let _ = window.unminimize();
            }
            raise(&window);
            return;
        }
        match create(&self.app, self.url.clone()) {
            Ok(window) => {
                raise(&window);
                self.open.store(true, Ordering::SeqCst);
            }
            Err(e) => {
                eprintln!("preview-window: cannot open the window: {e}");
                if let Err(e) = lock(&self.tabs).dismiss_all() {
                    eprintln!("preview-window: cannot dismiss the tabs: {e}");
                }
            }
        }
    }

    /// After the window was destroyed, opens it again if tabs remain.
    ///
    /// Runs off the main thread, so the open is queued behind the destroy, and under the tabs
    /// lock, like the server's calls, so it keeps their order.
    fn reopen_if_tabs(self) {
        std::thread::spawn(move || {
            let tabs = lock(&self.tabs);
            if !tabs.list().is_empty() {
                self.open();
            }
        });
    }
}

impl WindowControl for TauriWindow {
    fn open(&self) {
        let window = self.clone();
        let _ = self.app.run_on_main_thread(move || window.show_now());
    }

    fn close(&self) {
        let app = self.app.clone();
        let _ = self.app.run_on_main_thread(move || {
            if let Some(window) = app.get_webview_window(LABEL) {
                let _ = window.destroy();
            }
        });
    }

    fn is_open(&self) -> bool {
        self.open.load(Ordering::SeqCst)
    }
}

/// Raises the window above the others without focusing or pinning it.
fn raise(window: &WebviewWindow) {
    let _ = window.set_always_on_top(true);
    let _ = window.set_always_on_top(false);
}

/// Creates the window on the first monitor that is not the primary one, filling it, or else
/// 1200×800 in the centre of the primary monitor.
fn create(app: &AppHandle, url: Url) -> tauri::Result<WebviewWindow> {
    let builder = WebviewWindowBuilder::new(app, LABEL, WebviewUrl::External(url))
        .title("Previews")
        .decorations(true)
        .always_on_top(false)
        .focused(false)
        .visible(true);
    let monitors = app.available_monitors()?;
    let secondary = app.primary_monitor()?.and_then(|primary| {
        monitors
            .into_iter()
            .find(|m| m.position() != primary.position())
    });
    let builder = match secondary {
        Some(monitor) => {
            let scale = monitor.scale_factor();
            let (pos, size) = (monitor.position(), monitor.size());
            builder
                .position(f64::from(pos.x) / scale, f64::from(pos.y) / scale)
                .inner_size(
                    f64::from(size.width) / scale,
                    f64::from(size.height) / scale,
                )
        }
        None => builder.inner_size(1200.0, 800.0).center(),
    };
    builder.build()
}

fn var_or(name: &str, default: &str) -> String {
    env::var(name).unwrap_or_else(|_| default.to_string())
}

fn required(name: &str) -> Result<PathBuf, String> {
    env::var(name)
        .map(PathBuf::from)
        .map_err(|_| format!("{name} is not set"))
}

/// Asks the server on `port` for `/state` and returns its `app` field.
fn running_app(port: u16) -> Option<String> {
    let mut stream = TcpStream::connect(("127.0.0.1", port)).ok()?;
    stream.set_read_timeout(Some(Duration::from_secs(2))).ok()?;
    let request =
        format!("GET /state HTTP/1.0\r\nHost: localhost:{port}\r\nConnection: close\r\n\r\n");
    stream.write_all(request.as_bytes()).ok()?;
    let mut response = String::new();
    stream.read_to_string(&mut response).ok()?;
    let (_, body) = response.split_once("\r\n\r\n")?;
    let state: Value = serde_json::from_str(body).ok()?;
    Some(state.get("app")?.as_str()?.to_string())
}

fn main() -> ExitCode {
    match run() {
        Ok(code) => code,
        Err(e) => {
            eprintln!("preview-window: {e}");
            ExitCode::FAILURE
        }
    }
}

fn run() -> Result<ExitCode, String> {
    let port: u16 = var_or("PREVIEWS_PORT", "8765")
        .parse()
        .map_err(|_| "PREVIEWS_PORT is not a port".to_string())?;
    let root = PathBuf::from(var_or("PREVIEWS_ROOT", "/tmp/previews"));
    let shell_html = required("PREVIEWS_ASSETS")?.join("shell.html");
    let glass_css = required("PREVIEWS_GLASS")?;

    let listener = match TcpListener::bind(("127.0.0.1", port)) {
        Ok(listener) => listener,
        Err(_) if running_app(port).as_deref() == Some(APP) => return Ok(ExitCode::SUCCESS),
        Err(e) => return Err(format!("port {port} is taken by another program: {e}")),
    };
    listener.set_nonblocking(true).map_err(|e| e.to_string())?;

    std::fs::create_dir_all(&root).map_err(|e| format!("cannot create {root:?}: {e}"))?;
    cleanup(&root, SystemTime::now()).map_err(|e| format!("cannot tidy {root:?}: {e}"))?;
    let tabs = Arc::new(Mutex::new(Tabs::load(&root)));
    let open = Arc::new(AtomicBool::new(false));
    let url = Url::parse(&format!("http://localhost:{port}/")).map_err(|e| e.to_string())?;
    let started = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0.0, |d| d.as_secs_f64());

    let events_tabs = tabs.clone();
    let events_open = open.clone();
    let events_url = url.clone();
    let app = tauri::Builder::default()
        .setup(move |app| {
            let window = Arc::new(TauriWindow {
                app: app.handle().clone(),
                open,
                url,
                tabs: tabs.clone(),
            });
            // On the main thread `open` runs at once and may take the lock, so release it.
            let restored = !lock(&tabs).list().is_empty();
            if restored {
                window.open();
            }
            let state = AppState {
                root,
                tabs,
                window,
                shell_html,
                glass_css,
                started,
                port,
            };
            let handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                let served = match tokio::net::TcpListener::from_std(listener) {
                    Ok(listener) => serve(state, listener).await,
                    Err(e) => Err(e),
                };
                if let Err(e) = served {
                    eprintln!("preview-window: the server stopped: {e}");
                }
                handle.exit(1);
            });
            Ok(())
        })
        .on_window_event(move |window, event| match event {
            WindowEvent::CloseRequested { .. } => {
                if let Err(e) = lock(&events_tabs).dismiss_all() {
                    eprintln!("preview-window: cannot dismiss the tabs: {e}");
                }
            }
            WindowEvent::Destroyed => {
                events_open.store(false, Ordering::SeqCst);
                // A `/show` after a close request, or a close queued just before a `/show`,
                // leaves tabs with no window; their waiters need it back.
                TauriWindow {
                    app: window.app_handle().clone(),
                    open: events_open.clone(),
                    url: events_url.clone(),
                    tabs: events_tabs.clone(),
                }
                .reopen_if_tabs();
            }
            _ => {}
        })
        .build(tauri::generate_context!())
        .map_err(|e| e.to_string())?;
    app.run(|_, event| {
        // Closing the last window must not end the process; an explicit exit still does.
        if let RunEvent::ExitRequested {
            code: None, api, ..
        } = event
        {
            api.prevent_exit();
        }
    });
    Ok(ExitCode::SUCCESS)
}
