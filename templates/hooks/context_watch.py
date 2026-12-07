#!/usr/bin/env python3
"""Context watch: tell the agent once its session has grown expensive.

Every model call re-sends the whole session, so a long session costs most
per call (CONCEPT.md section 108). Above THRESHOLD tokens the agent gets a
reminder: write durable notes, run the next unrelated topic in a fresh
session, delegate larger work to the `worker` sub-agent, batch tool calls.

Input on stdin, one of:
- `{"context_tokens": <n>}` from the OpenCode plugin, which reads the token
  count of the session's last model call;
- Claude Code's `UserPromptSubmit` payload, whose `transcript_path` holds the
  usage of every assistant message; the last one is the current size.

Output: Claude Code's `UserPromptSubmit` shape, which the OpenCode plugin
reads too: `{"hookSpecificOutput": {..., "additionalContext": <text>}}`
above the threshold, `{}` below it. Copilot's hooks see no token counts, so
it has no context watch.

Fails open: any error prints `{}` and exits 0.
"""
import json
import os
import sys

THRESHOLD = 120_000
TAIL_BYTES = 2_000_000

REMINDER = (
    "Context watch: this session holds about {k}k tokens, and every model "
    "call re-sends all of it. Write durable notes now (AGENTS.md rule 1). "
    "Tell the user to run the next unrelated topic in a fresh session. "
    "Delegate any task needing more than about three tool calls to the "
    "`worker` sub-agent with a self-contained brief. Issue independent tool "
    "calls together in one turn."
)


def transcript_tokens(path):
    """Context size of the last assistant message in a Claude Code
    transcript: its input plus cache read and cache creation tokens."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        usage = (entry.get("message") or {}).get("usage") \
            if isinstance(entry, dict) else None
        if entry.get("type") == "assistant" and isinstance(usage, dict):
            return (usage.get("input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0)
                    + usage.get("cache_creation_input_tokens", 0))
    return 0


def main():
    try:
        data = json.load(sys.stdin)
        tokens = data.get("context_tokens")
        if tokens is None and data.get("transcript_path"):
            tokens = transcript_tokens(data["transcript_path"])
        tokens = int(tokens or 0)
    except Exception:
        tokens = 0
    if tokens < THRESHOLD:
        print("{}")
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": REMINDER.format(k=round(tokens / 1000)),
    }}))


if __name__ == "__main__":
    main()
