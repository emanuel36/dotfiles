#!/usr/bin/env python3
"""PreToolUse hook: block a Bash command that opens a preview from localhost:8765.

The preview server shows a preview in its own window when `wait.py <topic>` asks for it, so a
command opening one only duplicates it. Exit 2 blocks the call. A headless browser (a
screenshot, see shot.sh) opens no window and is allowed.
"""

import json
import re
import shlex
import sys

OPENERS = re.compile(r"(xdg-open|google-chrome\S*|chromium\S*|firefox|sensible-browser)")
SEGMENT = re.compile(r"&&|\|\||[;|&\n]")
PREVIEW = ("localhost:8765", "/tmp/previews")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=.*")
# Commands that run the command after them, with their options that take a value.
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "nohup": set(),
    "setsid": set(),
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-R", "-r", "-t", "-T", "-U"},
    "exec": {"-a"},
    "command": set(),
}
SHELLS = ("sh", "bash", "dash", "zsh")


def _command(words):
    """Returns `words` without the leading assignments and wrapper commands and their options,
    so its first word is the program that runs."""
    i = 0
    while i < len(words):
        name = words[i].rsplit("/", 1)[-1]
        if ASSIGNMENT.fullmatch(words[i]):
            i += 1
        elif name in WRAPPERS:
            takes_value = WRAPPERS[name]
            i += 1
            while i < len(words) and words[i].startswith("-"):
                option = words[i]
                i += 2 if option in takes_value else 1
                if option == "--":
                    break
        else:
            return words[i:]
    return []


def blocks(command: str) -> bool:
    """Returns True when a segment runs a browser opener on a preview, and not headless.

    Leading `VAR=value` assignments and wrappers such as `env`, `nohup`, `setsid` or `sudo` are
    skipped, and the script of `sh -c` / `bash -c` is inspected as a command of its own.
    """
    for segment in SEGMENT.split(command):
        try:
            words = shlex.split(segment)
        except ValueError:
            words = segment.split()
        words = _command(words)
        if not words:
            continue
        name = words[0].rsplit("/", 1)[-1]
        if name in SHELLS and "-c" in words[1:-1]:
            if blocks(words[words.index("-c", 1) + 1]):
                return True
            continue
        if not OPENERS.fullmatch(name):
            continue
        args = " ".join(words[1:])
        if any(p in args for p in PREVIEW) and "--headless" not in args:
            return True
    return False


if __name__ == "__main__":
    if blocks(json.load(sys.stdin).get("tool_input", {}).get("command", "")):
        print("Do not open previews with a command. Check the page with "
              "`sh ~/.claude/skills/previews/scripts/shot.sh <topic>`, then run "
              "`python3 ~/.claude/skills/previews/scripts/wait.py <topic>` in the background; it "
              "shows the preview in the preview window.",
              file=sys.stderr)
        sys.exit(2)
