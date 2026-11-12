#!/usr/bin/env python3
"""Render the fold-branch plan as an aligned tree map.

Claude writes the plan as JSON; this script computes the columns, so the details line up
and no line exceeds the terminal width. Paste its output unchanged in one code block.

Usage:
    render_plan.py PLAN_JSON [--width N]

Plan JSON:
    {"branch": str, "base": str, "strategy": str,
     "old": [{"sha": str, "subject": str}],
     "new": [{"id": str, "subject": str, "detail": str, "from": [sha, ...]}],
     "dropped": [sha, ...], "warnings": [str], "options": [str], "question": str}
"""

import argparse
import json
import os
import subprocess
import sys
import unicodedata

DEFAULT_WIDTH = 100
CHAT_MARGIN = 4
MIN_WIDTH = 40
DETAIL_GAP = "   "
DETAIL_INDENT = "   "


def width_of(text):
    """Returns the terminal display width of text (wide and fullwidth = 2, combining = 0)."""
    total = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        total += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return total


def _ps(pid):
    """Returns (ppid, tty) of a process, or ("1", "?") when it cannot be read."""
    try:
        out = subprocess.run(
            ["ps", "-o", "ppid=,tty=", "-p", str(pid)], capture_output=True, text=True,
            check=False,
        ).stdout.split()
        return out[0], out[1]
    except (OSError, IndexError):
        return "1", "?"


def _stty_columns(tty):
    """Returns the column count of a tty, or None."""
    try:
        out = subprocess.run(
            ["stty", "-F", f"/dev/{tty}", "size"], capture_output=True, text=True, check=False,
        ).stdout.split()
        return int(out[1])
    except (OSError, IndexError, ValueError):
        return None


def terminal_width():
    """Returns the chat width: columns of the nearest ancestor's tty minus 4, else 100.

    The Bash tool has no tty, so the parent processes are walked until one has a controlling
    terminal.
    """
    pid = str(os.getppid())
    for _ in range(32):
        if pid in ("0", "1", ""):
            break
        ppid, tty = _ps(pid)
        if tty not in ("?", "", "??"):
            columns = _stty_columns(tty)
            if columns:
                return max(columns - CHAT_MARGIN, MIN_WIDTH)
        pid = ppid
    return DEFAULT_WIDTH


def truncate(text, limit):
    """Cuts text to limit display columns, ending in an ellipsis when shortened."""
    if width_of(text) <= limit:
        return text
    out = ""
    for char in text:
        if width_of(out + char) > limit - 1:
            break
        out += char
    return out + "…"


def pad(text, size):
    """Pads text with spaces to size display columns."""
    return text + " " * (size - width_of(text))


def wrap(text, limit, indent=""):
    """Wraps text on spaces to limit display columns; continuation lines get indent."""
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if width_of(candidate) <= limit or not current:
            current = candidate
        else:
            lines.append(current)
            current = indent + word
    lines.append(current)
    return [truncate(line, limit) for line in lines]


def render(plan, width):
    """Renders the plan as a tree of new commits, every line at most width columns."""
    old = {c["sha"]: c for c in plan["old"]}
    used = [s for n in plan["new"] for s in n["from"]] + list(plan.get("dropped", []))
    for sha in used:
        if sha not in old:
            raise ValueError(f"sha {sha} is not in old")
        if used.count(sha) > 1:
            raise ValueError(f"sha {sha} is listed more than once in from and dropped")
    for sha in old:
        if sha not in used:
            raise ValueError(f"sha {sha} is in neither a new commit nor dropped")
    titles = [f"◆ {n['id']} {n['subject']}" for n in plan["new"]]
    column = min(max((width_of(t) for t in titles), default=0), width)
    out = [truncate(
        f"{plan['branch']} on {plan['base']}   {len(plan['old'])} → {len(plan['new'])}   "
        f"{plan['strategy']}", width), ""]
    for new, title in zip(plan["new"], titles):
        detail = new.get("detail", "")
        if detail and column + len(DETAIL_GAP) + width_of(detail) <= width:
            out.append(pad(title, column) + DETAIL_GAP + detail)
        else:
            out.append(truncate(title, width))
            if detail:
                limit = width - len(DETAIL_INDENT)
                out.extend(DETAIL_INDENT + line for line in wrap(detail, limit))
        shas = new["from"]
        for i, sha in enumerate(shas):
            branch = "└─" if i == len(shas) - 1 else "├─"
            commit = old[sha]
            out.append(truncate(f"   {branch} {sha} {commit['subject']}", width))
        out.append("")
    for sha in plan.get("dropped", []):
        out.append(truncate(f"✕ dropped  {sha} {old[sha]['subject']}", width))
    if plan.get("dropped"):
        out.append("")
    for warning in plan.get("warnings", []):
        out.extend(wrap(f"⚠ {warning}", width, "  "))
    for option in plan.get("options", []):
        out.extend(wrap(option, width, "  "))
    if plan.get("question"):
        out.extend(wrap(plan["question"], width))
    return "\n".join(out).rstrip() + "\n"


def main():
    """Reads the plan JSON and prints the map."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plan", help="path of the plan JSON, or - for stdin")
    parser.add_argument("--width", type=int, help="line width (default: terminal width - 4)")
    args = parser.parse_args()
    if args.width is not None and args.width < MIN_WIDTH:
        parser.error(f"--width must be at least {MIN_WIDTH}")
    source = sys.stdin if args.plan == "-" else open(args.plan, encoding="utf-8")
    with source:
        plan = json.load(source)
    try:
        sys.stdout.write(render(plan, args.width or terminal_width()))
    except ValueError as error:
        sys.exit(f"render_plan: {error}")


if __name__ == "__main__":
    main()
