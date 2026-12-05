//! The HTTP routes of the preview window: the window page, the tab state, the actions that
//! open and close tabs, and the preview files themselves.

use std::collections::HashMap;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, MutexGuard};
use std::time::UNIX_EPOCH;

use axum::body::{Body, Bytes};
use axum::extract::{Query, Request, State};
use axum::http::{header, HeaderValue, Method, StatusCode};
use axum::middleware::{self, Next};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde_json::{json, Value};
use tower::ServiceExt;
use tower_http::services::ServeDir;

use crate::store;
use crate::tabs::Tabs;
use crate::tokens::root_tokens;

/// Marker in the window page that is replaced with the style tokens.
const TOKENS_MARKER: &str = "/* @glass-tokens */";

/// The native window that shows the tabs; the server asks it to open and close.
///
/// `open` and `close` are called with the tabs lock held, so the calls follow the order of the
/// tab changes. They must only queue work and never wait on anything that takes that lock.
pub trait WindowControl: Send + Sync {
    /// Creates the window if missing; if minimised, asks the window manager to restore it,
    /// which some (GNOME) only flag for attention; never takes focus. Called after every
    /// `/show`.
    fn open(&self);
    /// Closes the window. Called when the last tab goes.
    fn close(&self);
    /// Whether the window is open now.
    fn is_open(&self) -> bool;
}

/// What the routes share.
#[derive(Clone)]
pub struct AppState {
    /// The preview folder, served as files and holding choices and the tab list.
    pub root: PathBuf,
    /// The open tabs.
    pub tabs: Arc<Mutex<Tabs>>,
    /// The window to open and close.
    pub window: Arc<dyn WindowControl>,
    /// The window page, with the tokens marker.
    pub shell_html: PathBuf,
    /// The style whose `:root` rules fill the tokens marker.
    pub glass_css: PathBuf,
    /// When the server started, in seconds since the epoch.
    pub started: f64,
    /// The port the server listens on (8765 in production).
    pub port: u16,
}

impl AppState {
    fn tabs(&self) -> MutexGuard<'_, Tabs> {
        self.tabs.lock().unwrap_or_else(|e| e.into_inner())
    }
}

/// Builds the routes.
///
/// Requests whose `Host` is not `localhost:<port>` or `127.0.0.1:<port>` get 403, so a site
/// that rebinds its own name to this address cannot read previews. A POST also needs an
/// `Origin` of `http://localhost:<port>` or `http://127.0.0.1:<port>` (either one, whatever
/// the `Host`), or no `Origin` and `X-Preview: 1`, so another page cannot forge a choice or
/// open tabs.
pub fn router(state: AppState) -> Router {
    Router::new()
        .route("/", get(shell))
        .route("/state", get(tab_state))
        .route("/{action}/{topic}", post(act).fallback(files))
        .fallback(files)
        .layer(middleware::from_fn_with_state(state.port, guard))
        .with_state(state)
}

/// Serves `state` on `listener` until the server fails.
pub async fn serve(state: AppState, listener: tokio::net::TcpListener) -> io::Result<()> {
    axum::serve(listener, router(state)).await
}

/// Whether the request passes the host check and, for a POST, the trust check.
fn allowed(req: &Request, port: u16) -> bool {
    let header = |name| req.headers().get(name).and_then(|v| v.to_str().ok());
    let own = |scheme: &str, value: Option<&str>| {
        value.is_some_and(|v| {
            [
                format!("{scheme}localhost:{port}"),
                format!("{scheme}127.0.0.1:{port}"),
            ]
            .iter()
            .any(|o| o == v)
        })
    };
    let trusted = match req.headers().get("origin") {
        Some(origin) => own("http://", origin.to_str().ok()),
        None => header("x-preview") == Some("1"),
    };
    own("", header("host")) && (req.method() != Method::POST || trusted)
}

/// Host check, POST trust and `Cache-Control: no-store` on every response.
async fn guard(State(port): State<u16>, req: Request, next: Next) -> Response {
    let mut res = if allowed(&req, port) {
        next.run(req).await
    } else {
        StatusCode::FORBIDDEN.into_response()
    };
    res.headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    res
}

fn html(body: impl Into<Body>) -> Response {
    let kind = HeaderValue::from_static("text/html; charset=utf-8");
    ([(header::CONTENT_TYPE, kind)], body.into()).into_response()
}

/// The window page with the style tokens of `glass_css`, read on every request.
async fn shell(State(state): State<AppState>) -> Response {
    let read = |path: &Path| fs::read_to_string(path);
    match (read(&state.shell_html), read(&state.glass_css)) {
        (Ok(page), Ok(css)) => html(page.replace(TOKENS_MARKER, &root_tokens(&css))),
        _ => StatusCode::INTERNAL_SERVER_ERROR.into_response(),
    }
}

fn mtime(path: &Path) -> Option<f64> {
    let modified = fs::metadata(path).ok()?.modified().ok()?;
    Some(modified.duration_since(UNIX_EPOCH).ok()?.as_secs_f64())
}

async fn tab_state(State(state): State<AppState>) -> Json<Value> {
    let tabs: Vec<Value> = state
        .tabs()
        .list()
        .into_iter()
        .map(|t| {
            let file = state.root.join(format!("{}.html", t.topic));
            json!({"topic": t.topic, "project": t.project, "since": t.since,
                   "mtime": mtime(&file)})
        })
        .collect();
    Json(
        json!({"app": "preview-window", "tabs": tabs, "window": state.window.is_open(),
                "started": state.started}),
    )
}

/// `POST /<show|close|dismiss|choice>/<topic>`.
async fn act(
    State(state): State<AppState>,
    axum::extract::Path((action, topic)): axum::extract::Path<(String, String)>,
    body: Bytes,
) -> Response {
    if !store::is_topic(&topic)
        || !["show", "close", "dismiss", "choice"].contains(&action.as_str())
    {
        return StatusCode::NOT_FOUND.into_response();
    }
    let has_preview = state.root.join(format!("{topic}.html")).is_file();
    let result = match action.as_str() {
        "close" => {
            close_tab(&state, |tabs| tabs.close(&topic));
            Ok(())
        }
        "dismiss" => dismiss(&state, &topic),
        _ if !has_preview => return StatusCode::NOT_FOUND.into_response(),
        _ => {
            let data: Value = if body.is_empty() {
                json!({})
            } else if let Ok(data) = serde_json::from_slice(&body) {
                data
            } else {
                return (StatusCode::BAD_REQUEST, "Body must be JSON").into_response();
            };
            if action == "show" {
                show(&state, &topic, &data);
                Ok(())
            } else {
                choose(&state, &topic, data)
            }
        }
    };
    match result {
        Ok(()) => StatusCode::OK.into_response(),
        Err(e) => (StatusCode::INTERNAL_SERVER_ERROR, e.to_string()).into_response(),
    }
}

/// Runs `remove` on the tabs and closes the window when that took the last tab.
///
/// The close is queued before the lock is released, so a `/show` that follows cannot queue
/// its open ahead of it.
fn close_tab(state: &AppState, remove: impl FnOnce(&mut Tabs) -> bool) {
    let mut tabs = state.tabs();
    if remove(&mut tabs) && tabs.list().is_empty() {
        state.window.close();
    }
}

fn dismiss(state: &AppState, topic: &str) -> io::Result<()> {
    let mut result = Ok(());
    close_tab(state, |tabs| {
        let open = tabs.list().iter().any(|t| t.topic == topic);
        if open {
            result = tabs.dismiss(topic);
        }
        open
    });
    result
}

fn show(state: &AppState, topic: &str, data: &Value) {
    let project = data.get("project").and_then(Value::as_str).unwrap_or("");
    let mut tabs = state.tabs();
    tabs.show(topic, project);
    state.window.open();
}

fn choose(state: &AppState, topic: &str, data: Value) -> io::Result<()> {
    let data = if data.is_object() {
        data
    } else {
        json!({"data": data})
    };
    // A failed write keeps the tab, so the waiter does not report the preview as answered in
    // the chat and the user can confirm again.
    store::write_choice(&state.root, topic, &data, true)?;
    close_tab(state, |tabs| tabs.close(topic));
    Ok(())
}

/// Preview pages (with `?variant=`) and every other file under the preview folder.
async fn files(
    State(state): State<AppState>,
    Query(query): Query<HashMap<String, String>>,
    req: Request,
) -> Response {
    let topic = req
        .uri()
        .path()
        .strip_prefix('/')
        .and_then(|p| p.strip_suffix(".html"));
    if let (&Method::GET, Some(topic)) = (req.method(), topic) {
        if store::is_topic(topic) {
            return page(&state.root, topic, query.get("variant").map(String::as_str));
        }
    }
    match ServeDir::new(&state.root).oneshot(req).await {
        Ok(res) => res.into_response(),
        Err(e) => match e {},
    }
}

/// Serves preview `topic`; with a valid `variant`, hides the other `data-variant` blocks.
fn page(root: &Path, topic: &str, variant: Option<&str>) -> Response {
    let Ok(mut bytes) = fs::read(root.join(format!("{topic}.html"))) else {
        return StatusCode::NOT_FOUND.into_response();
    };
    if let Some(v) = variant.filter(|v| store::is_topic(v)) {
        let style = format!(
            "<style>[data-variant]:not([data-variant=\"{v}\"]){{display:none!important}}</style>"
        );
        let at = bytes
            .windows(7)
            .position(|w| w.eq_ignore_ascii_case(b"</head>"))
            .unwrap_or_else(|| after_doctype(&bytes));
        bytes.splice(at..at, style.into_bytes());
    }
    html(bytes)
}

/// Where to insert markup in a page with no `</head>`: after a leading doctype, else at the
/// start, so the page keeps standards mode.
fn after_doctype(bytes: &[u8]) -> usize {
    let start = bytes.iter().take_while(|b| b.is_ascii_whitespace()).count();
    let rest = &bytes[start..];
    if rest.len() >= 9 && rest[..9].eq_ignore_ascii_case(b"<!doctype") {
        if let Some(end) = rest.iter().position(|&b| b == b'>') {
            return start + end + 1;
        }
    }
    0
}
