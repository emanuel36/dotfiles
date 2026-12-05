#!/usr/bin/env python3
"""Render the comment variants JSON into a standard preview page and print its path.

The page is /tmp/previews/<topic>.html: one data-variant section per variant, which the
preview server's choice bar switches between and confirms. The first round of a comment gets
the topic jira-<KEY>-<YYYYmmddHHMMSS>; every later round of the same comment passes it back
with --topic.

Usage:
    render_editor.py VARIANTS_JSON [--topic TOPIC]
"""

import argparse
import datetime
import html
import json
import pathlib
import re
import sys

ROOT = "/tmp/previews"
SKILL = pathlib.Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "assets" / "editor.html"
GLASS = SKILL.parent.parent / "design" / "glass.css"
COMMENT = re.compile(r"/\*.*?\*/", re.S)
# A `:root`-based selector: `:root` with only classes, attributes or :not() on it.
ROOT_SELECTOR = re.compile(r":root(?:\.[\w-]+|\[[^\]]*\]|:not\([^()]*\))*")
# A comma that separates selectors, not one inside :not(...).
LIST_COMMA = re.compile(r",(?![^()]*\))")
TOPIC = re.compile(r"[A-Za-z0-9_-]+")
REQUIRED = ("key", "variants")
VARIANT_REQUIRED = ("name", "markdown")
LINK_ICON = (
    '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8"'
    ' stroke-linecap="round" aria-hidden="true"><path d="M6.5 9.5l3-3M7 4.5l1-1a3 3 0 014.2'
    ' 4.2l-1 1M9 11.5l-1 1a3 3 0 01-4.2-4.2l1-1"/></svg>'
)
EDIT_ICON = (
    '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"'
    ' stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M11 2.5l2.5 2.5L6 12.5H3.5V10z"/></svg>'
)


def blocks(css):
    """Split a stylesheet into its top-level rules.

    Statements without a block, such as @import, are skipped.

    Args:
        css: Stylesheet text without comments.

    Returns:
        A list of (prelude, body) pairs: the selector list or at-rule prelude, and the text
        between its braces.
    """
    found, depth, start, open_at = [], 0, 0, 0
    for index, char in enumerate(css):
        if char == "{":
            if depth == 0:
                open_at = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                found.append((css[start:open_at].strip(), css[open_at + 1:index]))
                start = index + 1
        elif char == ";" and depth == 0:
            start = index + 1
    return found


def is_root(prelude):
    """Return whether every selector of `prelude` is `:root` alone or `:root` with classes,
    attributes or :not(), such as `:root.dark`."""
    return all(ROOT_SELECTOR.fullmatch(s.strip()) for s in LIST_COMMA.split(prelude))


def tokens(css):
    """Return the token rules of glass.css, so the page shares its single source.

    Keeps every top-level rule whose selectors are all `:root`-based (`:root`, `:root.dark`,
    `:root[data-theme=dark]`, `:root:not(...)`) and every @media block made only of such
    rules; drops comments, @import and everything else. previews/scripts/serve.py applies
    the same rule.

    Args:
        css: The text of glass.css.

    Returns:
        The kept rules as CSS text, one per line.
    """
    kept = []
    for prelude, body in blocks(COMMENT.sub("", css)):
        if prelude.startswith("@media"):
            inner = blocks(body)
            if inner and all(is_root(p) for p, _ in inner):
                rules = "".join(f"{p} {{{b}}}" for p, b in inner)
                kept.append(f"{prelude} {{{rules}}}")
        elif not prelude.startswith("@") and is_root(prelude):
            kept.append(f"{prelude} {{{body}}}")
    return "\n".join(kept)


def section(data, index, variant):
    """Return one variant's section: its heading, the editable view and the Markdown field."""
    esc = html.escape
    letter = chr(65 + index)
    detail = ""
    if variant.get("detail"):
        detail = f'<span class="chip">{esc(variant["detail"])}</span>'
    why = f'<span class="why">{esc(variant["why"])}</span>' if variant.get("why") else ""
    return (
        f'<section data-variant="{letter}" data-title="{esc(variant["name"], quote=True)}">\n'
        f'  <p class="variant"><span class="name">{esc(variant["name"])}</span>{detail}{why}</p>\n'
        '  <div class="jira" contenteditable="true" spellcheck="true"'
        ' aria-label="Comment, editable"></div>\n'
        f'  <p class="cap">{EDIT_ICON}As it will look in Jira · click to edit</p>\n'
        f'  <textarea name="markdown" hidden>{esc(variant["markdown"], quote=False)}</textarea>\n'
        '</section>'
    )


def render(data):
    """Return the page HTML for the validated variants data."""
    esc = html.escape
    key = esc(data["key"])
    if data.get("url"):
        link = f'<a class="key" href="{esc(data["url"], quote=True)}">{LINK_ICON}{key}</a>'
    else:
        link = f'<span class="key">{key}</span>'
    sections = "\n".join(section(data, i, v) for i, v in enumerate(data["variants"]))
    replacements = {
        "<!--__TITLE__-->": f"{key} comment",
        "<!--__KEY__-->": link,
        "<!--__HEADING__-->": esc(data.get("title", "")),
        "<!--__PURPOSE__-->": esc(data.get("purpose", "")),
        "<!--__VARIANTS__-->": sections,
        "<!--__TOKENS__-->": tokens(GLASS.read_text()),
    }
    page = TEMPLATE.read_text()
    for marker, value in replacements.items():
        page = page.replace(marker, value)
    return page


def main(argv):
    """Validates the variants JSON, writes the preview page and prints its path.

    Args:
        argv: The command-line arguments, without the program name.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("variants", help="path of the variants JSON")
    parser.add_argument("--topic", help="topic of an earlier round of the same comment")
    args = parser.parse_args(argv)
    if args.topic is not None and not TOPIC.fullmatch(args.topic):
        sys.exit(f"Invalid topic: {args.topic}")
    data = json.loads(pathlib.Path(args.variants).read_text())
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        sys.exit(f"Variants JSON is missing: {', '.join(missing)}")
    if not TOPIC.fullmatch(data["key"]):
        sys.exit(f"Invalid ticket key: {data['key']}")
    if not data["variants"]:
        sys.exit("Variants JSON has no variants")
    for index, variant in enumerate(data["variants"]):
        missing = [key for key in VARIANT_REQUIRED if key not in variant]
        if missing:
            sys.exit(f"Variant {index} is missing: {', '.join(missing)}")

    stamp = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
    topic = args.topic or f"jira-{data['key']}-{stamp}"
    output = pathlib.Path(ROOT) / f"{topic}.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(data))
    print(output)


if __name__ == "__main__":
    main(sys.argv[1:])
