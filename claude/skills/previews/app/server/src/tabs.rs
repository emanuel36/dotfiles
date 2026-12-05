//! Open tabs of the preview window, kept in `.tabs.json` under the preview folder.

use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use serde::{Deserialize, Serialize};

use crate::store;

/// One open tab.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Tab {
    /// Topic of the preview shown in the tab.
    pub topic: String,
    /// Project the preview belongs to.
    pub project: String,
    /// Time the tab was opened, in seconds since the epoch.
    pub since: f64,
}

/// The open tabs, in opening order; every change rewrites `.tabs.json` atomically.
#[derive(Debug)]
pub struct Tabs {
    root: PathBuf,
    tabs: Vec<Tab>,
}

impl Tabs {
    /// Loads the tabs saved under `root`; a missing or unreadable file gives no tabs.
    pub fn load(root: &Path) -> Tabs {
        let tabs = fs::read_to_string(root.join(".tabs.json"))
            .ok()
            .and_then(|text| serde_json::from_str(&text).ok())
            .unwrap_or_default();
        Tabs {
            root: root.to_path_buf(),
            tabs,
        }
    }

    /// Returns the open tabs in opening order.
    pub fn list(&self) -> Vec<Tab> {
        self.tabs.clone()
    }

    /// Opens the tab of `topic`, or moves it last, so it is the selected one.
    pub fn show(&mut self, topic: &str, project: &str) {
        self.tabs.retain(|t| t.topic != topic);
        let since = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_or(0.0, |d| d.as_secs_f64());
        self.tabs.push(Tab {
            topic: topic.into(),
            project: project.into(),
            since,
        });
        self.save();
    }

    /// Closes the tab of `topic` and returns whether it was open.
    pub fn close(&mut self, topic: &str) -> bool {
        let before = self.tabs.len();
        self.tabs.retain(|t| t.topic != topic);
        let was_open = self.tabs.len() != before;
        if was_open {
            self.save();
        }
        was_open
    }

    /// Records that the tab of `topic` was closed without a choice, then closes it.
    ///
    /// The record comes first, so a waiter never sees the tab gone with no choice. A choice
    /// already pending for the topic is kept.
    pub fn dismiss(&mut self, topic: &str) -> io::Result<()> {
        store::write_choice(
            &self.root,
            topic,
            &serde_json::json!({"dismissed": true}),
            false,
        )?;
        self.close(topic);
        Ok(())
    }

    /// Dismisses every open tab.
    ///
    /// A tab whose record cannot be written is closed all the same, so no tab outlives the
    /// window; returns the first such error.
    pub fn dismiss_all(&mut self) -> io::Result<()> {
        let mut result = Ok(());
        for tab in self.list() {
            if let Err(e) = self.dismiss(&tab.topic) {
                self.close(&tab.topic);
                result = result.and(Err(e));
            }
        }
        result
    }

    fn save(&self) {
        let _ = self.write();
    }

    fn write(&self) -> io::Result<()> {
        fs::create_dir_all(&self.root)?;
        let tmp = self.root.join(format!(".tabs-{}", std::process::id()));
        fs::write(&tmp, serde_json::to_string(&self.tabs)?)?;
        fs::rename(&tmp, self.root.join(".tabs.json")).inspect_err(|_| {
            let _ = fs::remove_file(&tmp);
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use tempfile::TempDir;

    fn topics(tabs: &Tabs) -> Vec<String> {
        tabs.list().into_iter().map(|t| t.topic).collect()
    }

    #[test]
    fn show_adds_once_and_moves_last() {
        let dir = TempDir::new().unwrap();
        let mut tabs = Tabs::load(dir.path());
        for t in ["a", "b", "a"] {
            tabs.show(t, "proj");
        }
        assert_eq!(topics(&tabs), ["b", "a"]);
        assert_eq!(tabs.list()[0].project, "proj");
    }

    #[test]
    fn close_reports_whether_open() {
        let dir = TempDir::new().unwrap();
        let mut tabs = Tabs::load(dir.path());
        tabs.show("a", "p");
        assert!(tabs.close("a"));
        assert!(!tabs.close("a"));
    }

    #[test]
    fn tabs_survive_reload() {
        let dir = TempDir::new().unwrap();
        Tabs::load(dir.path()).show("a", "p");
        assert_eq!(topics(&Tabs::load(dir.path())), ["a"]);
    }

    #[test]
    fn load_survives_garbage() {
        let dir = TempDir::new().unwrap();
        fs::write(dir.path().join(".tabs.json"), "{").unwrap();
        assert!(Tabs::load(dir.path()).list().is_empty());
    }

    #[test]
    fn dismiss_all_writes_each_dismissed() {
        let dir = TempDir::new().unwrap();
        let r = dir.path();
        let mut tabs = Tabs::load(r);
        tabs.show("a", "p");
        tabs.show("b", "p");
        store::write_choice(r, "a", &json!({"variant": "x"}), true).unwrap();
        tabs.dismiss_all().unwrap();
        let read = |t: &str| -> serde_json::Value {
            serde_json::from_str(&fs::read_to_string(r.join(format!("{t}.choice.json"))).unwrap())
                .unwrap()
        };
        assert_eq!(read("a"), json!({"variant": "x"}));
        assert_eq!(read("b"), json!({"dismissed": true}));
        assert!(tabs.list().is_empty());
        assert!(Tabs::load(r).list().is_empty());
    }

    #[test]
    fn dismiss_all_closes_every_tab_on_error() {
        use std::os::unix::fs::PermissionsExt;
        let dir = TempDir::new().unwrap();
        let r = dir.path();
        let mut tabs = Tabs::load(r);
        tabs.show("a", "p");
        tabs.show("b", "p");
        fs::set_permissions(r, fs::Permissions::from_mode(0o555)).unwrap();
        let result = tabs.dismiss_all();
        fs::set_permissions(r, fs::Permissions::from_mode(0o755)).unwrap();
        assert!(result.is_err(), "a read-only folder must fail the record");
        assert!(tabs.list().is_empty());
        assert!(!r.join("a.choice.json").exists());
        assert!(!r.join("b.choice.json").exists());
    }
}
