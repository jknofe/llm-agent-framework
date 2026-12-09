#!/usr/bin/env python3
"""The context watch hook (CONCEPT.md section 108).

Run: python3 tests/test_context_watch.py

Stdlib only. Runs templates/hooks/context_watch.py as the harnesses do:
OpenCode's plugin passes `context_tokens`, Claude Code's `UserPromptSubmit`
passes `transcript_path`. Pins the threshold, the reminder's content, the
transcript parsing (the last assistant usage counts, cache included) and
that bad input fails open.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "templates/hooks/context_watch.py"
FAILS = []


def run(payload):
    r = subprocess.run([sys.executable, str(HOOK)], input=payload,
                       capture_output=True, text=True)
    if r.returncode != 0:
        FAILS.append(f"exit {r.returncode}: {r.stderr}")
    return json.loads(r.stdout)


def text(out):
    return (out.get("hookSpecificOutput") or {}).get("additionalContext", "")


def check(cond, msg):
    if not cond:
        FAILS.append(msg)


def main():
    out = run(json.dumps({"context_tokens": 119_999}))
    check(not text(out) and out.get("compact") is False
          and out.get("compact_at") == 150_000, f"below threshold: no reminder: {out}")
    # Model windows never lower the safe-idle threshold; OpenCode auto is fallback.
    out = run(json.dumps({"context_tokens": 70_000, "window": 128_000}))
    check(not text(out) and out.get("compact") is False and out.get("compact_at") == 150_000,
          f"128k window: no early reminder or compaction: {out}")
    out = run(json.dumps({"context_tokens": 130_000, "window": 1_000_000}))
    check(out.get("compact_at") == 150_000, f"1M window: the 150k cap holds: {out}")
    # One source: the terminal plugin's copy equals the script's thresholds.
    tui = (REPO / "templates/hooks/opencode_compaction_tui.js").read_text()
    src = HOOK.read_text()
    for name, js in (("THRESHOLD", "WARN_AT"), ("COMPACT_AT", "COMPACT_AT")):
        py_v = re.search(rf"^{name} = ([\d_]+)", src, re.M).group(1)
        js_v = re.search(rf"^const {js} = ([\d_]+)", tui, re.M).group(1)
        check(py_v.replace("_", "") == js_v.replace("_", ""),
              f"terminal plugin {js} {js_v} != script {name} {py_v}")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / ".ai").mkdir()
        subprocess.run(["git", "-C", str(root / ".ai"), "init", "-q"], check=True)
        # OpenCode path: the reminder from the threshold, compact only from
        # COMPACT_AT and only with a clean .ai.
        out = run(json.dumps({"context_tokens": 130_000, "cwd": str(root)}))
        t = text(out)
        check(out.get("compact") is False and "orchestrate" not in out,
              f"130k: reminder, no compaction: {out}")
        check("130k" in t and "`worker`" in t and "fresh session" in t
              and "rule 1" in t, f"reminder: {t!r}")
        check("—" not in t, "no em dash")
        out = run(json.dumps({"context_tokens": 176_579, "cwd": str(root)}))
        check(out.get("compact") is True and out.get("compact_reason") == "eligible",
              f"177k, clean .ai: compact: {out}")
        (root / ".ai" / "notes.md").write_text("x\n")
        out = run(json.dumps({"context_tokens": 176_579, "cwd": str(root)}))
        check(out.get("compact") is False and out.get("compact_reason") == "ai_dirty"
              and "130k" not in text(out),
              f"177k, dirty .ai: no compaction before the notes are safe: {out}")
    out = run(json.dumps({"context_tokens": 150_000, "cwd": "/nonexistent"}))
    check(out.get("compact") is False and out.get("compact_reason") == "ai_unavailable",
          f"unavailable .ai has an explicit reason: {out}")
    # Claude Code path: the reminder only, no OpenCode actions.
    with tempfile.TemporaryDirectory() as tmp:
        tr = Path(tmp) / "t.jsonl"
        lines = [
            {"type": "user", "message": {"content": "hi"}},
            {"type": "assistant", "message": {"usage": {
                "input_tokens": 5, "cache_read_input_tokens": 200_000,
                "cache_creation_input_tokens": 0}}},
            {"type": "assistant", "message": {"usage": {
                "input_tokens": 10, "cache_read_input_tokens": 90_000,
                "cache_creation_input_tokens": 40_000}}},
            {"type": "user", "message": {"content": "next"}},
        ]
        tr.write_text("\n".join(json.dumps(l) for l in lines) + "\nnot json\n")
        out = run(json.dumps({"hook_event_name": "UserPromptSubmit",
                               "transcript_path": str(tr)}))
        t = text(out)
        check("130k" in t, f"last assistant usage incl. cache counts: {t!r}")
        check(out.get("hookSpecificOutput", {}).get("hookEventName")
              == "UserPromptSubmit", "Claude Code event name")
        check("fresh session" in t and "`worker`" in t and "rule 1" in t
              and "compact" not in out,
              f"Claude Code gets the reminder only: {out}")
        tr.write_text(json.dumps(lines[0]) + "\n")
        check(run(json.dumps({"transcript_path": str(tr)})) == {},
              "no assistant usage yet passes")
    check(run(json.dumps({"transcript_path": "/nonexistent"})) == {}, "missing transcript fails open")
    check(run("not json") == {}, "bad stdin fails open")
    for f in FAILS:
        print("FAIL", f)
    if not FAILS:
        print("ok: context watch, threshold, transcript, fail-open")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
