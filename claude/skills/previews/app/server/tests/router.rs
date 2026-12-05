//! Route tests, run against the router in-process.

use std::fs;
use std::path::Path;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Mutex, OnceLock, TryLockError};
use std::time::UNIX_EPOCH;

use axum::body::Body;
use axum::http::{Request, StatusCode};
use http_body_util::BodyExt;
use preview_server::router::{router, AppState, WindowControl};
use preview_server::tabs::Tabs;
use serde_json::{json, Value};
use tempfile::TempDir;
use tower::ServiceExt;

#[derive(Default)]
struct FakeWindow {
    opened: AtomicUsize,
    closed: AtomicUsize,
    open: AtomicBool,
    /// The tabs of the fixture, to see whether a call came with their lock held.
    tabs: OnceLock<Arc<Mutex<Tabs>>>,
    /// Each open or close, with whether the tabs lock was held during the call.
    calls: Mutex<Vec<(&'static str, bool)>>,
}

impl FakeWindow {
    fn record(&self, call: &'static str) {
        let held = matches!(
            self.tabs.get().unwrap().try_lock(),
            Err(TryLockError::WouldBlock)
        );
        self.calls.lock().unwrap().push((call, held));
    }
}

impl WindowControl for FakeWindow {
    fn open(&self) {
        self.opened.fetch_add(1, Ordering::SeqCst);
        self.record("open");
    }
    fn close(&self) {
        self.closed.fetch_add(1, Ordering::SeqCst);
        self.record("close");
    }
    fn is_open(&self) -> bool {
        self.open.load(Ordering::SeqCst)
    }
}

struct Fixture {
    dir: TempDir,
    window: Arc<FakeWindow>,
    state: AppState,
}

fn fixture() -> Fixture {
    let dir = TempDir::new().unwrap();
    let root = dir.path().join("previews");
    fs::create_dir(&root).unwrap();
    fs::write(
        dir.path().join("shell.html"),
        "<style>/* @glass-tokens */</style>",
    )
    .unwrap();
    fs::write(dir.path().join("glass.css"), ":root{--x:1}").unwrap();
    let window = Arc::new(FakeWindow::default());
    let tabs = Arc::new(Mutex::new(Tabs::load(&root)));
    window.tabs.set(tabs.clone()).unwrap();
    let state = AppState {
        tabs,
        window: window.clone(),
        shell_html: dir.path().join("shell.html"),
        glass_css: dir.path().join("glass.css"),
        started: 1.5,
        port: 8765,
        root,
    };
    Fixture { dir, window, state }
}

impl Fixture {
    fn root(&self) -> &Path {
        &self.state.root
    }

    async fn send(&self, req: Request<Body>) -> (StatusCode, String) {
        let res = router(self.state.clone()).oneshot(req).await.unwrap();
        let status = res.status();
        let body = res.into_body().collect().await.unwrap().to_bytes();
        (status, String::from_utf8_lossy(&body).into_owned())
    }

    async fn get(&self, path: &str) -> (StatusCode, String) {
        let req = Request::get(path)
            .header("Host", "localhost:8765")
            .body(Body::empty());
        self.send(req.unwrap()).await
    }

    async fn post(&self, path: &str, body: &str) -> (StatusCode, String) {
        let req = Request::post(path)
            .header("Host", "localhost:8765")
            .header("X-Preview", "1")
            .body(Body::from(body.to_string()));
        self.send(req.unwrap()).await
    }

    fn page(&self, topic: &str, html: &str) {
        fs::write(self.root().join(format!("{topic}.html")), html).unwrap();
    }

    fn choice(&self, topic: &str) -> Value {
        let text = fs::read_to_string(self.root().join(format!("{topic}.choice.json"))).unwrap();
        serde_json::from_str(&text).unwrap()
    }

    fn topics(&self) -> Vec<String> {
        let tabs = self.state.tabs.lock().unwrap();
        tabs.list().into_iter().map(|t| t.topic).collect()
    }
}

#[tokio::test]
async fn foreign_host_rejected() {
    let f = fixture();
    let req = Request::get("/state")
        .header("Host", "evil.com")
        .body(Body::empty())
        .unwrap();
    assert_eq!(f.send(req).await.0, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn foreign_origin_rejected() {
    let f = fixture();
    f.page("a", "<html></html>");
    let req = Request::post("/show/a")
        .header("Host", "localhost:8765")
        .header("Origin", "http://x")
        .body(Body::empty())
        .unwrap();
    assert_eq!(f.send(req).await.0, StatusCode::FORBIDDEN);
    assert!(f.topics().is_empty());
}

#[tokio::test]
async fn own_origin_ok() {
    let f = fixture();
    f.page("a", "<html></html>");
    let req = Request::post("/show/a")
        .header("Host", "127.0.0.1:8765")
        .header("Origin", "http://127.0.0.1:8765")
        .body(Body::empty())
        .unwrap();
    assert_eq!(f.send(req).await.0, StatusCode::OK);
}

#[tokio::test]
async fn x_preview_without_origin_ok() {
    let f = fixture();
    f.page("a", "<html></html>");
    assert_eq!(f.post("/show/a", "").await.0, StatusCode::OK);
    let req = Request::post("/show/a")
        .header("Host", "localhost:8765")
        .body(Body::empty());
    assert_eq!(f.send(req.unwrap()).await.0, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn show_missing_preview_404() {
    let f = fixture();
    assert_eq!(f.post("/show/a", "").await.0, StatusCode::NOT_FOUND);
    assert!(f.topics().is_empty());
}

#[tokio::test]
async fn show_opens_window_and_lists_tab() {
    let f = fixture();
    f.page("a", "<html></html>");
    assert_eq!(
        f.post("/show/a", r#"{"project":"demo"}"#).await.0,
        StatusCode::OK
    );
    assert_eq!(f.topics(), ["a"]);
    assert_eq!(f.state.tabs.lock().unwrap().list()[0].project, "demo");
    assert_eq!(f.window.opened.load(Ordering::SeqCst), 1);
}

#[tokio::test]
async fn choice_writes_file_and_closes() {
    let f = fixture();
    f.page("a", "<html></html>");
    f.post("/show/a", "").await;
    assert_eq!(
        f.post("/choice/a", r#"{"variant":"b"}"#).await.0,
        StatusCode::OK
    );
    assert_eq!(f.choice("a")["variant"], "b");
    assert!(f.topics().is_empty());
    assert_eq!(f.window.closed.load(Ordering::SeqCst), 1);
}

#[tokio::test]
async fn choice_wraps_non_object() {
    let f = fixture();
    f.page("a", "<html></html>");
    f.post("/choice/a", "[1,2]").await;
    assert_eq!(f.choice("a"), json!({"data": [1, 2]}));
}

#[tokio::test]
async fn window_stays_while_tabs_remain() {
    let f = fixture();
    f.page("a", "x");
    f.page("b", "x");
    f.post("/show/a", "").await;
    f.post("/show/b", "").await;
    f.post("/close/a", "").await;
    assert_eq!(f.window.closed.load(Ordering::SeqCst), 0);
    f.post("/close/b", "").await;
    assert_eq!(f.window.closed.load(Ordering::SeqCst), 1);
}

#[tokio::test]
async fn close_writes_no_choice() {
    let f = fixture();
    f.page("a", "<html></html>");
    f.post("/show/a", "").await;
    assert_eq!(f.post("/close/a", "").await.0, StatusCode::OK);
    assert!(f.topics().is_empty());
    assert!(!f.root().join("a.choice.json").exists());
}

#[tokio::test]
async fn dismiss_keeps_pending_choice_route() {
    let f = fixture();
    f.page("a", "<html></html>");
    f.post("/show/a", "").await;
    f.post("/choice/a", r#"{"variant":"x"}"#).await;
    f.post("/show/a", "").await;
    assert_eq!(f.post("/dismiss/a", "").await.0, StatusCode::OK);
    assert_eq!(f.choice("a")["variant"], "x");
    assert!(f.topics().is_empty());
    // Dismissing a topic with no open tab does nothing and still answers 200.
    assert_eq!(f.post("/dismiss/zzz", "").await.0, StatusCode::OK);
    assert!(!f.root().join("zzz.choice.json").exists());
}

#[tokio::test]
async fn dismiss_writes_dismissed() {
    let f = fixture();
    f.page("a", "x");
    f.post("/show/a", "").await;
    f.post("/dismiss/a", "").await;
    assert_eq!(f.choice("a"), json!({"dismissed": true}));
}

#[tokio::test]
async fn bad_body_is_400() {
    let f = fixture();
    f.page("a", "<html></html>");
    assert_eq!(f.post("/choice/a", "{").await.0, StatusCode::BAD_REQUEST);
    assert!(!f.root().join("a.choice.json").exists());
}

#[tokio::test]
async fn state_has_mtime_and_window() {
    let f = fixture();
    f.page("a", "<html></html>");
    f.post("/show/a", r#"{"project":"p"}"#).await;
    f.window.open.store(true, Ordering::SeqCst);
    let (status, body) = f.get("/state").await;
    assert_eq!(status, StatusCode::OK);
    let v: Value = serde_json::from_str(&body).unwrap();
    assert_eq!(v["app"], "preview-window");
    assert_eq!(v["window"], true);
    assert_eq!(v["started"], 1.5);
    assert_eq!(v["tabs"][0]["topic"], "a");
    assert_eq!(v["tabs"][0]["project"], "p");
    let modified = fs::metadata(f.root().join("a.html"))
        .unwrap()
        .modified()
        .unwrap();
    let expected = modified.duration_since(UNIX_EPOCH).unwrap().as_secs_f64();
    assert!((v["tabs"][0]["mtime"].as_f64().unwrap() - expected).abs() < 0.01);
}

#[tokio::test]
async fn state_mtime_null_when_file_gone() {
    let f = fixture();
    f.page("a", "x");
    f.post("/show/a", "").await;
    fs::remove_file(f.root().join("a.html")).unwrap();
    let v: Value = serde_json::from_str(&f.get("/state").await.1).unwrap();
    assert!(v["tabs"][0]["mtime"].is_null());
}

#[tokio::test]
async fn page_served_unchanged() {
    let f = fixture();
    f.page("a", "<html><head></head><body>hi</body></html>");
    let (status, body) = f.get("/a.html").await;
    assert_eq!(status, StatusCode::OK);
    assert_eq!(body, "<html><head></head><body>hi</body></html>");
}

#[tokio::test]
async fn variant_query_hides_others() {
    let f = fixture();
    f.page(
        "a",
        "<html><head><title>t</title></head><body></body></html>",
    );
    let (_, body) = f.get("/a.html?variant=b").await;
    let style = "<style>[data-variant]:not([data-variant=\"b\"]){display:none!important}</style>";
    assert!(body.contains(&format!("{style}</head>")), "{body}");
    f.page("n", "<p>no head</p>");
    let (_, body) = f.get("/n.html?variant=b").await;
    assert_eq!(body, format!("{style}<p>no head</p>"));
    let (_, body) = f.get("/a.html?variant=b%22x").await;
    assert!(!body.contains("<style>"));
}

#[tokio::test]
async fn other_files_are_served() {
    let f = fixture();
    fs::write(f.root().join("img.txt"), "data").unwrap();
    assert_eq!(
        f.get("/img.txt").await,
        (StatusCode::OK, "data".to_string())
    );
    assert_eq!(f.get("/missing.txt").await.0, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn shell_gets_tokens() {
    let f = fixture();
    let (status, body) = f.get("/").await;
    assert_eq!(status, StatusCode::OK);
    assert!(!body.contains("@glass-tokens"));
    assert!(body.contains("--x:1"));
    fs::write(f.dir.path().join("glass.css"), ":root{--y:2}").unwrap();
    assert!(f.get("/").await.1.contains("--y:2"));
}

#[tokio::test]
async fn responses_are_not_cached() {
    let f = fixture();
    let req = Request::get("/state")
        .header("Host", "localhost:8765")
        .body(Body::empty());
    let res = router(f.state.clone()).oneshot(req.unwrap()).await.unwrap();
    assert_eq!(res.headers()["cache-control"], "no-store");
}

#[tokio::test]
async fn traversal_is_refused() {
    let f = fixture();
    f.page("a", "x");
    assert_eq!(f.post("/show/..%2Fx", "").await.0, StatusCode::NOT_FOUND);
    assert_eq!(f.post("/choice/a%2Fb", "{}").await.0, StatusCode::NOT_FOUND);
    assert_eq!(f.get("/../etc/passwd").await.0, StatusCode::NOT_FOUND);
    assert_eq!(f.get("/%2e%2e/etc/passwd").await.0, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn history_route_gone() {
    let f = fixture();
    assert_eq!(f.get("/events").await.0, StatusCode::NOT_FOUND);
}

#[tokio::test]
async fn wrong_port_host_rejected() {
    let f = fixture();
    let req = Request::get("/state")
        .header("Host", "localhost:9999")
        .body(Body::empty());
    assert_eq!(f.send(req.unwrap()).await.0, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn origin_may_differ_from_host_name() {
    let f = fixture();
    f.page("a", "<html></html>");
    let req = Request::post("/show/a")
        .header("Host", "127.0.0.1:8765")
        .header("Origin", "http://localhost:8765")
        .body(Body::empty())
        .unwrap();
    assert_eq!(f.send(req).await.0, StatusCode::OK);
    let req = Request::post("/show/a")
        .header("Host", "localhost:8765")
        .header("Origin", "http://localhost:9999")
        .body(Body::empty())
        .unwrap();
    assert_eq!(f.send(req).await.0, StatusCode::FORBIDDEN);
}

#[tokio::test]
async fn variant_style_goes_after_doctype() {
    let f = fixture();
    f.page("d", "\n<!DOCTYPE html><p>x</p>");
    let (_, body) = f.get("/d.html?variant=b").await;
    let style = "<style>[data-variant]:not([data-variant=\"b\"]){display:none!important}</style>";
    assert_eq!(body, format!("\n<!DOCTYPE html>{style}<p>x</p>"));
}

#[tokio::test]
async fn window_calls_happen_under_the_tabs_lock() {
    let f = fixture();
    f.page("a", "x");
    f.page("b", "x");
    f.post("/show/a", "").await;
    f.post("/close/a", "").await;
    f.post("/show/b", "").await;
    f.post("/dismiss/b", "").await;
    f.post("/show/a", "").await;
    f.post("/choice/a", "{}").await;
    let calls = f.window.calls.lock().unwrap().clone();
    let expected = ["open", "close", "open", "close", "open", "close"];
    assert_eq!(calls.iter().map(|c| c.0).collect::<Vec<_>>(), expected);
    assert!(calls.iter().all(|c| c.1), "a call left the lock: {calls:?}");
}

#[tokio::test]
async fn failed_choice_keeps_tab() {
    let f = fixture();
    f.page("a", "x");
    f.post("/show/a", "").await;
    // A folder where the choice goes makes the write fail.
    fs::create_dir(f.root().join("a.choice.json")).unwrap();
    let (status, _) = f.post("/choice/a", r#"{"variant":"b"}"#).await;
    assert_eq!(status, StatusCode::INTERNAL_SERVER_ERROR);
    assert_eq!(f.topics(), ["a"]);
    assert_eq!(f.window.closed.load(Ordering::SeqCst), 0);
}
