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
TEMPLATE = pathlib.Path(__file__).resolve().parent.parent / "assets" / "editor.html"
TOPIC = re.compile(r"[A-Za-z0-9_-]+")
REQUIRED = ("key", "variants")
VARIANT_REQUIRED = ("name", "markdown")


def section(data, index, variant):
    """Return one variant's section: its heading, the editable view and the Markdown field."""
    esc = html.escape
    letter = chr(65 + index)
    detail = ""
    if variant.get("detail"):
        detail = f'<span class="detail">{esc(variant["detail"])}</span>'
    why = f'<p class="why">{esc(variant["why"])}</p>' if variant.get("why") else ""
    return (
        f'<section data-variant="{letter}" data-title="{esc(variant["name"], quote=True)}">\n'
        f'  <p class="variant"><span class="letter">{letter}</span> '
        f'<span class="name">{esc(variant["name"])}</span>{detail}</p>\n{why}'
        '  <p class="label">As it will look in Jira · click to edit</p>\n'
        '  <div class="jira" contenteditable="true" spellcheck="true"'
        ' aria-label="Comment, editable"></div>\n'
        f'  <textarea name="markdown" hidden>{esc(variant["markdown"], quote=False)}</textarea>\n'
        '</section>'
    )


def render(data):
    """Return the page HTML for the validated variants data."""
    esc = html.escape
    key = esc(data["key"])
    link = f'<a href="{esc(data["url"], quote=True)}">{key}</a>' if data.get("url") else key
    sections = "\n".join(section(data, i, v) for i, v in enumerate(data["variants"]))
    replacements = {
        "<!--__TITLE__-->": f"{key} comment",
        "<!--__KEY__-->": link,
        "<!--__HEADING__-->": esc(data.get("title", "")),
        "<!--__PURPOSE__-->": esc(data.get("purpose", "")),
        "<!--__VARIANTS__-->": sections,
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
