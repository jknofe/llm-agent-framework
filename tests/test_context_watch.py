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
    check(run(json.dumps({"context_tokens": 119_999})) == {}, "below threshold passes")
    out = run(json.dumps({"context_tokens": 176_579}))
    t = text(out)
    check(out.get("hookSpecificOutput", {}).get("hookEventName") == "UserPromptSubmit",
          "Claude Code event name")
    check("177k" in t and "fresh session" in t and "`worker`" in t
          and "together in one turn" in t and "rule 1" in t,
          f"reminder names size, fresh session, worker, batching, notes: {t!r}")
    check("—" not in t, "no em dash")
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
        t = text(run(json.dumps({"hook_event_name": "UserPromptSubmit",
                                  "transcript_path": str(tr)})))
        check("130k" in t, f"last assistant usage incl. cache counts: {t!r}")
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
