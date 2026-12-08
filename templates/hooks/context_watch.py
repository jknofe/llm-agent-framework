#!/usr/bin/env python3
"""Context watch: tell the agent once its session has grown expensive.

Every model call re-sends the whole session, so a long session costs most
per call (CONCEPT.md section 108). Above THRESHOLD tokens the agent gets a
reminder: write durable notes, run the next unrelated topic in a fresh
session, delegate larger work to the `worker` sub-agent.

Input on stdin, one of:
- `{"context_tokens": <n>}` from the OpenCode plugin, which reads the token
  count of the session's last model call;
- Claude Code's `UserPromptSubmit` payload, whose `transcript_path` holds the
  usage of every assistant message; the last one is the current size.

Output: Claude Code's `UserPromptSubmit` shape, which the OpenCode plugin
reads too: `{"hookSpecificOutput": {..., "additionalContext": <text>}}`
above the threshold, `{}` below it. Copilot's hooks see no token counts, so
it has no context watch.

For OpenCode (`context_tokens` given) the output also carries `compact`
(section 109): true from COMPACT_AT on when `.ai` has nothing uncommitted,
so the notes are safe before the plugin compacts the session. Claude Code's
hooks cannot compact, so it gets the reminder only.

Fails open: any error prints `{}` and exits 0.
"""
import json
import os
import sys

# The one source of the thresholds (section 113). The terminal plugin
# (`opencode_compaction_tui.js`) carries a copy, and a test keeps it equal.
# With the model's input window known, both scale down for small windows:
# compaction at 65% of the window, the reminder at 50%, never above these.
THRESHOLD = 120_000
COMPACT_AT = 150_000
WARN_SHARE = 0.50
COMPACT_SHARE = 0.65
TAIL_BYTES = 2_000_000

REMINDER = (
    "Context watch: this session holds about {k}k tokens, and every model "
    "call re-sends all of it. Write durable notes now (AGENTS.md rule 1). "
    "Tell the user to run the next unrelated topic in a fresh session. "
    "Delegate any task needing more than about three tool calls to the "
    "`worker` sub-agent with a self-contained brief."
)


def ai_status(cwd):
    """A content-free reason for the OpenCode compaction decision."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", os.path.join(cwd or ".", ".ai"),
                            "status", "--porcelain"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return "ai_unavailable"
    if r.returncode != 0:
        return "ai_unavailable"
    return "ai_dirty" if r.stdout.strip() else "eligible"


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
    data, opencode = {}, False
    try:
        data = json.load(sys.stdin)
        opencode = data.get("context_tokens") is not None
        tokens = data.get("context_tokens")
        if tokens is None and data.get("transcript_path"):
            tokens = transcript_tokens(data["transcript_path"])
        tokens = int(tokens or 0)
    except Exception:
        tokens = 0
    warn_at, compact_at = THRESHOLD, COMPACT_AT
    try:
        window = int(data.get("window") or 0)
    except (TypeError, ValueError):
        window = 0
    if window > 0:
        warn_at = min(warn_at, int(window * WARN_SHARE))
        compact_at = min(compact_at, int(window * COMPACT_SHARE))
    out = {}
    if tokens >= warn_at:
        out["hookSpecificOutput"] = {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": REMINDER.format(k=round(tokens / 1000))}
    if opencode:
        reason = ai_status(data.get("cwd")) if tokens >= compact_at else "below_threshold"
        out["compact"] = reason == "eligible"
        out["compact_reason"] = reason
        out["compact_at"] = compact_at
    print(json.dumps(out))


if __name__ == "__main__":
    main()
