#!/usr/bin/env python3
"""Regression tests for the ai_repo_clean turn-end hook.

Run: python3 tests/test_ai_repo_clean.py

Stdlib only. Runs templates/hooks/ai_repo_clean.py as the harness does, with
a JSON payload on stdin, in throwaway directories. A block is stdout JSON with
"decision": "block"; a pass is "{}".

What it pins down:

  no .ai       a directory without .ai passes and creates nothing.
  clean        a committed .ai passes.
  dirty        an uncommitted .ai change blocks and names the path.
  retry        the second pass (stop_hook_active) lets the turn end.
  self-heal    an .ai without .git (a scaffold whose `git init .ai` failed;
               seen 14.7 in two cluster folders) gets a repo and blocks once
               asking for the first commit, instead of passing silently.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / "templates/hooks/ai_repo_clean.py"


def run(cwd, **extra):
    payload = {"cwd": str(cwd), **extra}
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                       capture_output=True, text=True, cwd=cwd)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t",
                    "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


def main():
    fails = []

    def check(name, cond):
        print(("ok   " if cond else "FAIL ") + name)
        if not cond:
            fails.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        none = root / "none"
        none.mkdir()
        check("no .ai passes", run(none) == {})
        check("no .ai creates nothing", not (none / ".ai").exists())

        ok = root / "ok"
        (ok / ".ai").mkdir(parents=True)
        (ok / ".ai" / "notes.md").write_text("x\n")
        git(ok / ".ai", "init", "-q")
        git(ok / ".ai", "add", "notes.md")
        git(ok / ".ai", "commit", "-q", "-m", "init")
        check("clean passes", run(ok) == {})

        (ok / ".ai" / "notes.md").write_text("y\n")
        out = run(ok)
        check("dirty blocks", out.get("decision") == "block"
              and "notes.md" in out.get("reason", ""))
        check("retry passes", run(ok, stop_hook_active=True) == {})

        heal = root / "heal"
        (heal / ".ai" / "agent").mkdir(parents=True)
        (heal / ".ai" / "notes.md").write_text("x\n")
        (heal / ".ai" / "agent" / "framework.json").write_text("{}\n")
        out = run(heal)
        check("self-heal creates .ai/.git", (heal / ".ai" / ".git").is_dir())
        reason = out.get("reason", "")
        check("self-heal blocks with first-commit line",
              out.get("decision") == "block"
              and "Created the missing .ai git repository" in reason
              and "git -C .ai add" in reason and "notes.md" in reason
              and "agent/" in reason and "add -A" not in reason)
        git(heal / ".ai", "add", "notes.md", "agent")
        git(heal / ".ai", "commit", "-q", "-m", "init: track .ai")
        check("self-heal then clean passes", run(heal) == {})

    if fails:
        print(f"\n{len(fails)} failed")
        sys.exit(1)
    print("\nall passed")


if __name__ == "__main__":
    main()
