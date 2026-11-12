#!/usr/bin/env python3
"""Render the fold-branch plan as an aligned before/after flow map.

Claude writes the plan as JSON; this script computes the columns, so the connectors line up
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
MIN_SIDE = 20
MIN_WIDTH = 40
ARROW_JOIN = {"┘": "┴", "┤": "┼"}  # junction on the row that carries the arrow
ARROW_LEN = 7  # "──┼──▶ " or "──┐    "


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


def connector(index, count, arrow_row):
    """Returns the connector drawn after the left column for row index of a group."""
    if count == 1:
        return "─────▶ "
    kind = "┐" if index == 0 else "┘" if index == count - 1 else "┤"
    if index == arrow_row:
        return "──" + ARROW_JOIN.get(kind, kind) + "──▶ "
    return pad(f"──{kind}", ARROW_LEN)


def render(plan, width):
    """Renders the plan as the before/after map, every line at most width columns."""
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
    groups = [[old[s] for s in n["from"]] for n in plan["new"]]
    dropped = [old[s] for s in plan.get("dropped", [])]
    natural_left = max(
        (width_of(f"● {c['sha']} {c['subject']}") for g in groups + [dropped] for c in g),
        default=0,
    )
    natural_right = max(
        (width_of(f"◆ {n['id']} {n['subject']}") for n in plan["new"]), default=0
    )
    left_w = natural_left
    if left_w + 1 + ARROW_LEN + natural_right > width:
        left_w = min(left_w, max(MIN_SIDE, (width - 1 - ARROW_LEN) // 2))
    right_w = max(width - left_w - 1 - ARROW_LEN, MIN_SIDE)
    blank = " " * (left_w + 1 + ARROW_LEN)

    def left(commit):
        return pad(truncate(f"● {commit['sha']} {commit['subject']}", left_w), left_w + 1)

    out = [truncate(
        f"{plan['branch']} on {plan['base']}   {len(plan['old'])} → {len(plan['new'])}   "
        f"{plan['strategy']}", width), ""]
    out.append(pad("BEFORE", left_w + 1) + "AFTER")
    for new, group in zip(plan["new"], groups):
        count = len(group)
        arrow_row = count // 2 if count > 1 else 0
        right = {arrow_row: truncate(f"◆ {new['id']} {new['subject']}", right_w)}
        detail = new.get("detail", "")
        rows = [left(c) + connector(i, count, arrow_row) for i, c in enumerate(group)]
        if detail:
            inline = f"{right[arrow_row]}  {detail}"
            if count == 2 and width_of(inline) <= right_w:
                right[arrow_row] = inline
            else:
                right[arrow_row + 1] = truncate(detail, right_w)
        for i in range(max(len(rows), max(right) + 1)):
            row = rows[i] if i < len(rows) else blank
            out.append((row + right.get(i, "")).rstrip())
        out.append("")
    for commit in dropped:
        out.append(left(commit) + "──✕ dropped")
    if dropped:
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
