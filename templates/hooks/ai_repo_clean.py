#!/usr/bin/env python3
"""Turn-end hook: keep the agent working while .ai has uncommitted changes.

Enforces the AGENTS.md protocol rule "commit .ai after changing it"
deterministically. One script for every harness; they share the Claude Code
wire shape, so the differences are only in the names below:

Claude Code `Stop`, Copilot `agentStop` and VS Code `Stop` all set
`stop_hook_active` (Copilot: `stopHookActive`) on the pass after a block.
OpenCode's `experimental.idle` has no such flag, so its plugin sets
`stop_hook_active` itself and turns the block into a synthetic message.

The block is the stdout JSON, which all of them read; the message is what the
agent sees. A second pass lets the turn end even if still dirty, so a repo
the hook cannot commit never traps the loop.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

try:
    data = json.load(sys.stdin)
except Exception:
    data = {}

cwd = data.get("cwd")
if cwd and os.path.isdir(cwd):
    os.chdir(cwd)

attempt = data.get("stop_hook_active") or data.get("stopHookActive")
if attempt:
    print("{}")
    sys.exit(0)

if not Path(".ai").is_dir():
    print("{}")
    sys.exit(0)

# A scaffold whose `git init .ai` failed (the scaffolder only warns) would
# otherwise leave this hook silent and the commit rule unenforceable. Heal it
# here: create the repo and let the dirty check below ask for the first commit.
healed = False
if not Path(".ai/.git").exists():
    try:
        init = subprocess.run(["git", "init", "-q", ".ai"],
                              capture_output=True, text=True)
    except OSError:
        init = None
    if init is None or init.returncode != 0:
        print("{}")
        sys.exit(0)
    healed = True

r = subprocess.run(
    ["git", "-C", ".ai", "status", "--porcelain"],
    capture_output=True, text=True,
)
if r.returncode == 0 and r.stdout.strip():
    # Name the paths and never suggest `add -A`: with tasks running in
    # parallel (.ai/.current-<id>), some of these may be another session's
    # half-written files, and only this session knows which are its own.
    dirty = [ln[3:].strip() for ln in r.stdout.splitlines() if ln.strip()]
    shown = ", ".join(dirty[:8]) + (" ..." if len(dirty) > 8 else "")
    reason = ("Created the missing .ai git repository; commit its current "
              "content now: git -C .ai add " + " ".join(dirty) + " && git -C "
              '.ai commit -m "init: track .ai".') if healed else (
              "Uncommitted .ai changes: " + shown + ". Commit the ones you "
              "changed now: git -C .ai add <your paths> && git -C .ai "
              'commit -m "<short summary>". Leave paths of another task '
              "running in parallel (a .ai/.current-<id> pointer) to its "
              "session.")
    print(json.dumps({"decision": "block", "reason": reason}))
    sys.exit(0)
print("{}")
sys.exit(0)
