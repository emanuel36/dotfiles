//! Layout of the preview folder: `<topic>.html` is the preview and `<topic>.choice.json` a
//! choice not yet delivered.

use std::fs;
use std::io;
use std::path::Path;
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{Duration, SystemTime};

const HOUR: Duration = Duration::from_secs(3600);
const DAY: Duration = Duration::from_secs(24 * 3600);
static COUNTER: AtomicU64 = AtomicU64::new(0);

/// Returns whether `s` is a valid topic: one or more of `A-Za-z0-9_-`.
pub fn is_topic(s: &str) -> bool {
    !s.is_empty()
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

/// Writes `data` as the pending choice of `topic` in one step, so a reader never sees it half
/// written.
///
/// With `replace` false a pending choice is kept. Returns whether `data` was written.
pub fn write_choice(
    root: &Path,
    topic: &str,
    data: &serde_json::Value,
    replace: bool,
) -> io::Result<bool> {
    fs::create_dir_all(root)?;
    let path = root.join(format!("{topic}.choice.json"));
    let n = COUNTER.fetch_add(1, Ordering::Relaxed);
    let tmp = root.join(format!(".choice-{}-{n}", std::process::id()));
    fs::write(&tmp, serde_json::to_string_pretty(data)?)?;
    let result = if replace {
        fs::rename(&tmp, &path).map(|_| true)
    } else {
        match fs::hard_link(&tmp, &path) {
            Ok(()) => Ok(true),
            Err(e) if e.kind() == io::ErrorKind::AlreadyExists => Ok(false),
            Err(e) => Err(e),
        }
    };
    let _ = fs::remove_file(&tmp);
    result
}

/// Tidies the preview folder at startup.
///
/// Removes the leftovers of the old layout (`.history/`, `.draft/`, `.seen/` and the old
/// server's `.server.pid`), `.choice-*` temporary files older than an hour and pending
/// `*.choice.json` older than a day.
pub fn cleanup(root: &Path, now: SystemTime) -> io::Result<()> {
    for dir in [".history", ".draft", ".seen"] {
        let _ = fs::remove_dir_all(root.join(dir));
    }
    let _ = fs::remove_file(root.join(".server.pid"));
    for entry in fs::read_dir(root)? {
        let entry = entry?;
        let name = entry.file_name().to_string_lossy().into_owned();
        let limit = if name.starts_with(".choice-") {
            HOUR
        } else if name.ends_with(".choice.json") {
            DAY
        } else {
            continue;
        };
        let Ok(modified) = entry.metadata().and_then(|m| m.modified()) else {
            continue;
        };
        if now.duration_since(modified).is_ok_and(|age| age > limit) {
            let _ = fs::remove_file(entry.path());
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::fs::File;
    use tempfile::TempDir;

    fn read(root: &Path, topic: &str) -> serde_json::Value {
        let text = fs::read_to_string(root.join(format!("{topic}.choice.json"))).unwrap();
        serde_json::from_str(&text).unwrap()
    }

    fn age(path: &Path, by: Duration) {
        let t = SystemTime::now() - by;
        File::options()
            .write(true)
            .open(path)
            .unwrap()
            .set_modified(t)
            .unwrap();
    }

    #[test]
    fn topic_regex() {
        assert!(is_topic("a-B_9"));
        assert!(!is_topic("../x"));
        assert!(!is_topic(""));
        assert!(!is_topic("a/b"));
    }

    #[test]
    fn write_choice_replaces() {
        let dir = TempDir::new().unwrap();
        assert!(write_choice(dir.path(), "t", &json!({"a": 1}), true).unwrap());
        assert!(write_choice(dir.path(), "t", &json!({"a": 2}), true).unwrap());
        assert_eq!(read(dir.path(), "t"), json!({"a": 2}));
        let temps = fs::read_dir(dir.path())
            .unwrap()
            .filter(|e| {
                e.as_ref()
                    .unwrap()
                    .file_name()
                    .to_string_lossy()
                    .starts_with(".choice-")
            })
            .count();
        assert_eq!(temps, 0);
    }

    #[test]
    fn dismiss_keeps_pending_choice() {
        let dir = TempDir::new().unwrap();
        write_choice(dir.path(), "t", &json!({"variant": "x"}), true).unwrap();
        let wrote = write_choice(dir.path(), "t", &json!({"dismissed": true}), false).unwrap();
        assert!(!wrote);
        assert_eq!(read(dir.path(), "t"), json!({"variant": "x"}));
    }

    #[test]
    fn cleanup_drops_old_layout() {
        let dir = TempDir::new().unwrap();
        let r = dir.path();
        for d in [".history", ".draft", ".seen"] {
            fs::create_dir(r.join(d)).unwrap();
            fs::write(r.join(d).join("f"), "x").unwrap();
        }
        fs::write(r.join(".choice-x"), "{}").unwrap();
        age(&r.join(".choice-x"), 2 * HOUR);
        fs::write(r.join("a.choice.json"), "{}").unwrap();
        age(&r.join("a.choice.json"), 2 * DAY);
        fs::write(r.join("b.choice.json"), "{}").unwrap();
        fs::write(r.join(".server.pid"), "123").unwrap();
        cleanup(r, SystemTime::now()).unwrap();
        let gone = [
            ".history",
            ".draft",
            ".seen",
            ".choice-x",
            "a.choice.json",
            ".server.pid",
        ];
        for d in gone {
            assert!(!r.join(d).exists(), "{d} should be gone");
        }
        assert!(r.join("b.choice.json").exists());
    }
}
