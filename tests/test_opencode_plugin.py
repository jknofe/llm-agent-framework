#!/usr/bin/env python3
"""The OpenCode plugin against a fake host, without OpenCode or a model.

A scratch scaffold's own plugin file runs under node with a stand-in for the
V2 plugin context: `tool.hook` and `session.hook` hand their callbacks to the
checks below. It proves the bridge: a guarded command throws the script's
message, a harmless one passes, a dirty `.ai` gets one synthetic message and
the next idle passes, and a sub-agent or a session waiting on background work
is left alone. A live run is in tests/task-commands.md. Skips without node.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INIT = REPO / "init_agent.py"

DRIVER = r"""
import { pathToFileURL } from "node:url"
const [plugin, root] = process.argv.slice(2)
import { execSync } from "node:child_process"
globalThis.__clean = () => execSync(`git -C ${root}/.ai add -A && git -C ${root}/.ai -c user.name=t -c user.email=t@t commit -qm c`)
const mod = (await import(pathToFileURL(plugin).href)).default
const hooks = {}
const synthetic = []
let sessions = []
const entries = []
const actions = []
let ctxTokens = { input: 5, cache: { read: 30000, write: 0 } }
let ctxAgent = "build"
await mod.setup({
  location: { directory: root },
  tool: { hook: async (name, fn) => { hooks[name] = fn } },
  session: {
    hook: async (name, fn) => { hooks[name] = fn },
    get: async ({ sessionID }) =>
      sessionID === "child" ? { parentID: "root" } : {},
    list: async () => ({ data: sessions }),
    synthetic: async (m) => { synthetic.push(m) },
    context: async () => [{ type: "user" }, { type: "assistant", agent: ctxAgent, tokens: ctxTokens }, { type: "user" }],
    switchAgent: async ({ agent }) => { actions.push(["agent", agent]); ctxAgent = agent },
    compact: async () => { actions.push(["compact"]) },
    instructions: { entry: {
      put: async (e) => { entries.push(["put", e.key, e.value]) },
      remove: async (e) => { entries.push(["remove", e.key]) },
    } },
  },
})
const out = { hooks: Object.keys(hooks).sort() }
const shell = async (command) => {
  try {
    await hooks["execute.before"]({ tool: "shell", input: { command } })
    return null
  } catch (e) { return e.message }
}
out.harmless = await shell("git status")
out.coauthor = await shell('git commit -m "x\n\nCo-Authored-By: a <a@b>"')
out.merge = await shell("git merge topic")
const idle = async (sessionID, background = []) => {
  await hooks["experimental.idle"]({ sessionID, background })
  return synthetic.length
}
out.child = await idle("child")
out.waiting = await idle("s1", [{}])
sessions = [
  { id: "s1", time: { busy: 10 } },
  { id: "c1", parentID: "s1", time: { busy: 12, idle: 20 } },
  { id: "g1", parentID: "c1", time: { busy: 25 } },
]
out.grandchild_busy = await idle("s1")
sessions = [
  { id: "s1", time: { busy: 10 } },
  { id: "c1", parentID: "s1", time: { busy: 12, idle: 20 } },
  { id: "g1", parentID: "c1", time: { busy: 25, idle: 30 } },
]
out.first = await idle("s1")
out.text = synthetic[0]?.text ?? ""
out.second = await idle("s1")
out.third = await idle("s1")
out.small = entries.length + actions.length
// 130k with .ai dirty (the test made it so): entry once, switch once.
ctxTokens = { input: 10, cache: { read: 110000, write: 20000 } }
await idle("s1")
await idle("s1")
out.mid = { entries: entries.slice(), actions: actions.slice() }
await idle("child")
out.child_total = entries.length + actions.length
// 170k with .ai still dirty: no compaction.
ctxTokens = { input: 10, cache: { read: 150000, write: 20000 } }
await idle("s1")
out.dirty_big = actions.slice()
globalThis.__clean()
await idle("s1")
out.after_clean = actions.slice()
await idle("s1")
out.guard = actions.slice()
// The compacted session is small: entry removed, switched back to build.
ctxTokens = { input: 10, cache: { read: 30000, write: 0 } }
await idle("s1")
out.back = { entries: entries.slice(), actions: actions.slice() }
console.log(JSON.stringify(out))
"""

failures = []


def fail(msg):
    failures.append(msg)


def main():
    if shutil.which("node") is None:
        print("skip: node not found")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "p"
        root.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root,
                       check=True)
        subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "i"],
                       cwd=root, check=True,
                       env={"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                            "GIT_COMMITTER_NAME": "t",
                            "GIT_COMMITTER_EMAIL": "t@t",
                            "PATH": "/usr/bin:/bin:/opt/homebrew/bin"})
        subprocess.run([sys.executable, str(INIT), "--name", "t",
                        "--description", "d", "--harness", "opencode", "-y"],
                       cwd=root, check=True, capture_output=True)
        with (root / ".ai" / "notes.md").open("a") as f:
            f.write("- dirty\n")
        driver = Path(tmp) / "driver.mjs"
        driver.write_text(DRIVER)
        r = subprocess.run(
            ["node", str(driver),
             str(root / ".opencode/plugins/llm-agent.js"), str(root)],
            capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAIL: driver exit {r.returncode}: {r.stderr}")
            return 1
        out = json.loads(r.stdout)

    if out["hooks"] != ["execute.before", "experimental.idle"]:
        fail(f"registered hooks: {out['hooks']}")
    if out["harmless"] is not None:
        fail(f"git status was blocked: {out['harmless']}")
    if "co-author" not in (out["coauthor"] or ""):
        fail(f"co-author commit not blocked with the reason: {out['coauthor']}")
    if "default branch" not in (out["merge"] or ""):
        fail(f"merge into main not blocked with the reason: {out['merge']}")
    if out["child"] != 0:
        fail("a sub-agent's idle was told about .ai")
    if out["waiting"] != 0:
        fail("a session waiting on background work was told about .ai")
    if out["grandchild_busy"] != 0:
        fail("a root session with a busy grandchild reviewer was told about .ai")
    if out["first"] != 1 or "notes.md" not in out["text"]:
        fail(f"dirty .ai: {out['first']} message(s), text {out['text']!r}")
    if out["second"] != 1:
        fail("the idle after the message did not pass, so the loop can trap")
    if out["third"] != 2:
        fail("a later turn end with .ai still dirty was not told again")
    if out["small"] != 0:
        fail(f"context watch acted below the threshold: {out['small']}")
    mid = out["mid"]
    if (len(mid["entries"]) != 1 or mid["entries"][0][:2] != ["put", "llm-agent-context"]
            or "130k" not in mid["entries"][0][2] or "orchestrator" not in mid["entries"][0][2]):
        fail(f"over the threshold: want one orchestrator entry, got {mid['entries']}")
    if mid["actions"] != [["agent", "orchestrator"]]:
        fail(f"over the threshold: want one switch to orchestrator, got {mid['actions']}")
    if out["child_total"] != len(mid["entries"]) + len(mid["actions"]):
        fail("a sub-agent's idle was acted on")
    if out["dirty_big"] != [["agent", "orchestrator"]]:
        fail(f"compacted with uncommitted .ai: {out['dirty_big']}")
    if out["after_clean"] != [["agent", "orchestrator"], ["compact"]]:
        fail(f"170k with clean .ai: want one compaction, got {out['after_clean']}")
    if out["guard"] != out["after_clean"]:
        fail(f"the idle after a compaction acted on the stale size: {out['guard']}")
    back = out["back"]
    if back["entries"][-1] != ["remove", "llm-agent-context"] or back["actions"][-1] != ["agent", "build"]:
        fail(f"small again: want entry removed and switch to build, got {back}")
    for msg in failures:
        print(f"FAIL: {msg}")
    if not failures:
        print("ok: plugin blocks, passes, and keeps the idle loop finite")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
