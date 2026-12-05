//! Serves the preview window page without the native window, for checks in a browser.
//!
//! Reads `PREVIEWS_ROOT` (preview folder), `PREVIEWS_PORT`, `PREVIEWS_ASSETS` (the folder
//! with the window page, `shell.html`) and `PREVIEWS_GLASS` (`glass.css`), as the window app
//! does. The window always counts as open.

use std::env;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};

use preview_server::router::{serve, AppState, WindowControl};
use preview_server::tabs::Tabs;

/// A window that is always open and ignores open and close.
struct NoWindow;

impl WindowControl for NoWindow {
    fn open(&self) {}
    fn close(&self) {}
    fn is_open(&self) -> bool {
        true
    }
}

fn var(name: &str) -> String {
    env::var(name).unwrap_or_else(|_| panic!("{name} is not set"))
}

#[tokio::main]
async fn main() -> std::io::Result<()> {
    let root = PathBuf::from(var("PREVIEWS_ROOT"));
    let port: u16 = var("PREVIEWS_PORT")
        .parse()
        .expect("PREVIEWS_PORT is not a port");
    std::fs::create_dir_all(&root)?;
    let started = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs_f64();
    let state = AppState {
        tabs: Arc::new(Mutex::new(Tabs::load(&root))),
        window: Arc::new(NoWindow),
        shell_html: PathBuf::from(var("PREVIEWS_ASSETS")).join("shell.html"),
        glass_css: PathBuf::from(var("PREVIEWS_GLASS")),
        started,
        port,
        root,
    };
    let listener = tokio::net::TcpListener::bind(("127.0.0.1", port)).await?;
    serve(state, listener).await
}
