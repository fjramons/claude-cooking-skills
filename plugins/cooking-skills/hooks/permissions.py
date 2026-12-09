#!/usr/bin/env python3
"""PreToolUse hook: auto-approve a few READ-ONLY, local commands of this plugin.

Allowed without a prompt (exact shape, single command, no shell operators, and only when the
script path resolves to this plugin's own copy):
  <plugin>/scripts/env_detect [tool]
  <plugin>/scripts/cooking-config path|show|learnings-path|get KEY [DEFAULT]|setup-status SKILL
  <plugin>/skills/recipe-export/scripts/export_recipe.py check   (tool versions only)

Everything else (downloads, probes that contact a site, transcription, config changes) gets no
decision from this hook, so Claude Code's normal permission flow applies. A user's deny/ask rules
always win over this hook.
"""
from __future__ import annotations

import json
import os
import shlex
import sys

sys.dont_write_bytecode = True
OPERATORS = set(";&|`<>\n\r") | {"$("}


def real(p: str) -> str:
    return os.path.realpath(os.path.expanduser(p))


def decide(cmd: str, root: str) -> str | None:
    if any(op in cmd for op in OPERATORS):
        return None
    try:
        argv = shlex.split(cmd)
    except ValueError:
        return None
    if not argv:
        return None
    if argv[0] in ("python3", "python") and len(argv) >= 2:
        argv = argv[2:] if argv[1] == "-I" else argv[1:]
        if not argv:
            return None
    first = real(argv[0])
    if first == real(os.path.join(root, "scripts/env_detect")) and len(argv) <= 2:
        return "env_detect is read-only"
    if first == real(os.path.join(root, "scripts/cooking-config")) and len(argv) >= 2:
        sub = argv[1:]
        if sub in (["path"], ["show"], ["learnings-path"]) or (sub[0] == "get" and len(sub) in (2, 3)) \
                or (sub[0] == "setup-status" and len(sub) == 2):
            return "cooking-config read-only query"
    if first == real(os.path.join(root, "skills/recipe-export/scripts/export_recipe.py")) and argv[1:] == ["check"]:
        return "export_recipe.py check is read-only"
    return None


def main() -> int:
    root = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CLAUDE_PLUGIN_ROOT", "")
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if data.get("tool_name") != "Bash" or not root:
        return 0
    reason = decide(str((data.get("tool_input") or {}).get("command", "")).strip(), root)
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "permissionDecisionReason": f"cooking-skills: {reason}"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
