//! Extracts the `:root` token rules of a stylesheet (the style's single source, glass.css).

use std::sync::LazyLock;

use regex::Regex;

static COMMENT: LazyLock<Regex> = LazyLock::new(|| Regex::new(r"(?s)/\*.*?\*/").unwrap());
/// `:root` with only classes, attributes or `:not()` on it.
static ROOT_SELECTOR: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^:root(?:\.[\w-]+|\[[^\]]*\]|:not\([^()]*\))*$").unwrap());

/// Splits a stylesheet without comments into its top-level `(prelude, block)` rules.
///
/// Statements without a block, such as `@import`, are skipped.
fn rules(css: &str) -> Vec<(&str, &str)> {
    let (mut found, mut depth, mut start, mut open_at) = (Vec::new(), 0usize, 0, 0);
    for (i, c) in css.char_indices() {
        match c {
            '{' => {
                if depth == 0 {
                    open_at = i;
                }
                depth += 1;
            }
            '}' if depth > 0 => {
                depth -= 1;
                if depth == 0 {
                    found.push((css[start..open_at].trim(), &css[open_at + 1..i]));
                    start = i + 1;
                }
            }
            ';' if depth == 0 => start = i + 1,
            _ => {}
        }
    }
    found
}

/// Splits a selector list at the commas that are not inside parentheses.
fn split_selectors(prelude: &str) -> Vec<&str> {
    let (mut parts, mut depth, mut start) = (Vec::new(), 0i32, 0);
    for (i, c) in prelude.char_indices() {
        match c {
            '(' => depth += 1,
            ')' => depth -= 1,
            ',' if depth <= 0 => {
                parts.push(prelude[start..i].trim());
                start = i + 1;
            }
            _ => {}
        }
    }
    parts.push(prelude[start..].trim());
    parts
}

/// Returns the selectors of `prelude` when each one is `:root` alone or with classes,
/// attributes or `:not()`; otherwise `None`.
fn root_selectors(prelude: &str) -> Option<Vec<&str>> {
    let selectors = split_selectors(prelude);
    selectors
        .iter()
        .all(|s| ROOT_SELECTOR.is_match(s))
        .then_some(selectors)
}

/// Returns the `:root` token rules of `css`, one per line.
///
/// Keeps every top-level rule whose selectors are all `:root`-based and every `@media` block
/// made only of such rules; drops comments, `@import` and everything else.
pub fn root_tokens(css: &str) -> String {
    let css = COMMENT.replace_all(css, "");
    let mut out = Vec::new();
    for (prelude, block) in rules(&css) {
        if prelude.starts_with("@media") {
            let inner = rules(block);
            let kept: Option<Vec<String>> = inner
                .iter()
                .map(|(p, b)| root_selectors(p).map(|s| format!("{} {{{b}}}", s.join(", "))))
                .collect();
            if let Some(kept) = kept.filter(|k| !k.is_empty()) {
                out.push(format!("{prelude} {{{}}}", kept.concat()));
            }
        } else if !prelude.starts_with('@') {
            if let Some(s) = root_selectors(prelude) {
                out.push(format!("{} {{{block}}}", s.join(", ")));
            }
        }
    }
    out.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    const CSS: &str = r#"@import url('x.css?a=1;b=2');
/* :root { --gone: 1; } */
:root { --tint: blue; }
:root.light, :root[data-theme="light"] { color-scheme: light; }
:root:not(.light) { --x: 1; }
:root .card, :root { --no: 1; }
html, :root { --no: 2; }
@media (prefers-contrast: more) { :root { --tint: navy; } }
@media (prefers-color-scheme: dark) { :root.dark { --y: 2; } }
@media (max-width: 600px) { .wrap { padding: 0; } }
@media (min-width: 1px) { :root { --z: 3; } .wrap { padding: 0; } }
.card { background: var(--card); }
:root { --sym: url("a"); }
"#;

    #[test]
    fn keeps_only_root_rules_and_their_media() {
        let kept = [
            ":root { --tint: blue; }",
            ":root.light, :root[data-theme=\"light\"] { color-scheme: light; }",
            ":root:not(.light) { --x: 1; }",
            "@media (prefers-contrast: more) {:root { --tint: navy; }}",
            "@media (prefers-color-scheme: dark) {:root.dark { --y: 2; }}",
            ":root { --sym: url(\"a\"); }",
        ];
        assert_eq!(root_tokens(CSS), kept.join("\n"));
    }
}
