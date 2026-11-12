---
name: explain-permission
description: Use when the user shares a screenshot of a Claude Code permission prompt ("Do you want to create/edit/run ...?"), or asks why a permission was requested or how to stop being asked. Global settings only.
---

# Explaining a permission prompt

Turns one permission prompt the user keeps seeing into an explanation and, when safe, a global
allow rule, so the prompts shrink over time. Scope is `~/.dotfiles/claude/settings.json` (what
`~/.claude/settings.json` points to); never touch project settings.

## Steps

1. **Read the screenshot.** Take the tool (Edit, Write, Bash, an MCP tool), the target (path,
   command, tool name) and the options shown. If the project directory is not visible, say
   which one you assume. The prompt shows only the file name and the folder of option 2;
   join them into the full path and state it.
2. **Check the rules.** Read `permissions.allow`, `deny`, `ask` and `defaultMode` in the
   settings file. Also read, only to diagnose, the project's `.claude/settings.json` and
   `settings.local.json` when the project is known. Never edit them.
3. **Explain why it asked**, in Portuguese, naming the cause:
   - no `allow` rule covers this tool and target;
   - the target is outside the session's directory, or `defaultMode` is `default`, which
     confirms every edit;
   - an `ask` rule matches (it wins over `allow`);
   - the command or tool is new: MCP tools need a rule per tool or per server;
   - a rule already covers it, yet the prompt appeared: the session started before the rule
     was added (rules load at session start; `/permissions` lists the active ones), or a
     project settings file has an `ask` or `deny` for it. Check the file's `git diff` for a
     rule added recently, and name which case fits.
   The "always allow ... for this session" option lasts until the session ends; only a rule in
   the settings file is permanent.
4. **Suggest what to do**, one of:
   - **Nothing to add:** a rule already covers it. Tell the user to restart the session or
     to check `/permissions`.
   - **Allow:** the narrowest rule that covers the case, such as `Edit(//tmp/**)` plus
     `Write(//tmp/**)` (`//` marks an absolute path), a folder the user works in, or one MCP
     tool. Read-only tools and throwaway folders qualify. Cover the folder's parent rather
     than the single folder named by the "for this session" option when it is a throwaway
     area such as `/tmp`.
   - **Ask first:** an MCP tool that sends, posts, deletes or edits something outside the
     machine. Allow only on a clear yes.
   - **Keep asking:** credentials, `.ssh`, `~/.claude`, `git push`, `sudo`, `rm -rf`, or a
     match with a `deny` rule. Say why the prompt is worth keeping.
5. **Apply** after the user agrees: add the rule to `permissions.allow` keeping the file's
   indentation, check it with `jq -e`, and tell the user the file changed. Do not commit.
   Never remove a `deny` rule.

Answer in the chat; no HTML preview, since at most one rule changes.
