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
import { mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs"
const [plugin, root, foreignRoot] = process.argv.slice(2)
import { execSync } from "node:child_process"
globalThis.__clean = () => execSync(`git -C ${root}/.ai add -A && git -C ${root}/.ai -c user.name=t -c user.email=t@t commit -qm c`)
const mod = (await import(pathToFileURL(plugin).href)).default
const hooks = {}
const synthetic = []
let sessions = []
const entries = []
const actions = []
const requested = []
let receive
let observed
const emit = async (type, data) => {
  const done = new Promise((resolve) => { observed = resolve })
  receive({ value: { type, data, id: "evt_test", created: 1000 }, done: false })
  await done
}
let compactFailed = false
let ctxTokens = { input: 5, cache: { read: 30000, write: 0 } }
let ctxModel
let configDocs
let messageID = "msg_1"
let checkpoint
let listFailed = false
let paginated = false
const cleanup = await mod.setup({
  location: { directory: root },
  event: { subscribe: ({ signal }) => ({
    [Symbol.asyncIterator]() { return this },
    next() {
      observed?.()
      return new Promise((resolve) => {
        receive = resolve
        signal.onabort = () => resolve({ done: true })
      })
    },
  }) },
  tool: { hook: async (name, fn) => { hooks[name] = fn } },
  model: { list: async () => [{ providerID: "fx", id: "small", limit: { context: 128000 } }] },
  config: { get: async () => configDocs },
  session: {
    hook: async (name, fn) => { hooks[name] = fn },
    get: async ({ sessionID }) => {
      if (sessionID === "lookup_fails") throw new Error("unavailable")
      if (sessionID === "no_location") return {}
      const location = { directory: sessionID.startsWith("foreign") ? foreignRoot : root + "/../" + root.split("/").pop() }
      return sessionID === "child" ? { parentID: "root", location } : { location }
    },
    list: async ({ parentID, cursor }) => {
      if (listFailed) throw new Error("list unavailable")
      if (cursor) return { data: sessions.filter((s) => s.parentID === "s1") }
      if (paginated && parentID === "s1") return { data: [], cursor: { next: "page-two" } }
      return { data: sessions.filter((s) => s.parentID === parentID) }
    },
    synthetic: async (m) => { synthetic.push(m) },
    context: async () => [{ type: "user" }, { type: "assistant", id: messageID, tokens: ctxTokens, model: ctxModel },
      ...(checkpoint ? [checkpoint] : [])],
    compact: async (input) => {
      requested.push(input)
      actions.push(["compact"])
      if (compactFailed) throw new Error("private-provider-error")
      return { id: input.id }
    },
    instructions: { entry: {
      put: async (e) => { entries.push(["put", e.key, e.value]) },
      remove: async (e) => { entries.push(["remove", e.key]) },
    } },
  },
})
const out = { hooks: Object.keys(hooks).sort() }
const compaction = () => ({ sessionID: "ses_full_history", system: [], messages: [],
  options: { maxTokens: 32000 }, tools: { read: {} } })
const handoff = compaction()
await hooks.compaction(handoff)
out.handoff = handoff
out.recovery = entries.splice(0)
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
paginated = true
out.paginated_busy = await idle("s1")
paginated = false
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
// 130k with .ai dirty (the test made it so): the entry once, no other action.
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
ctxTokens = { input: 3, cache: { read: 140000, write: 9996 } }
await idle("s1")
out.below = actions.slice()
ctxTokens.cache.write++
await idle("child")
await idle("s1", [{}])
sessions[2].time.idle = 0
paginated = true
await idle("s1")
out.busyBig = actions.slice()
paginated = false
sessions[2].time.idle = 30
listFailed = true
await idle("s1")
out.unknownDescendants = actions.slice()
listFailed = false
await idle("s1")
out.after_clean = actions.slice()
await idle("s1")
await idle("s1")
out.guard = actions.slice()
await emit("session.compaction.started", { sessionID: "s1", reason: "manual", inputID: requested.at(-1).id })
const valid = "## Objective\n- Current change\n## Work State\n### Active\n- Implement it\n## Next Move\n1. Test it\n## Relevant Files\n- Full history (read-only, large; search it, never read it whole): `opencode session export s1 | grep -n -i <term>`"
await emit("session.compaction.ended", { sessionID: "s1", reason: "manual", text: valid, tokens: { input: 150000 } })
const completed = valid.replace("export s1 ", "export completed ").replace("- Implement it", "- (none)")
await emit("session.compaction.ended", { sessionID: "completed", reason: "manual", text: completed })
await emit("session.compaction.ended", { sessionID: "legacy", reason: "manual", text: valid.replace("export s1 ", "export legacy ").replace("## Objective", "## Goal") })
await emit("session.compaction.started", { sessionID: "manual", reason: "manual", inputID: "msg_manual" })
await emit("session.compaction.ended", { sessionID: "manual", reason: "manual", text: "## Relevant Files\n- Full history (read-only, large; search it, never read it whole): `opencode session export WRONG | grep -n -i <term>`\n## Objective\n(none)\n## Work State\n### Active\n\n## Next Move\n[placeholder]" })
await emit("session.compaction.started", { sessionID: "manual", reason: "manual", inputID: "msg_failure" })
await emit("session.compaction.failed", { sessionID: "manual", reason: "manual", error: { type: "compaction.failed", message: "PRIVATE_API_KEY" } })
await emit("session.compaction.ended", { sessionID: "native", reason: "manual", text: "PRIVATE_SUMMARY", native: { messages: [] } })
out.handoffEntries = entries.filter((e) => e[1] === "llm-agent-handoff")
out.logs = readFileSync(`${root}/.ai/.git/llm-agent-compaction.jsonl`, "utf8").trim().split("\n").map(JSON.parse)
out.aiCleanAfterLogs = execSync(`git -C ${root}/.ai status --porcelain`, { encoding: "utf8" })
checkpoint = { type: "compaction", status: "completed", tokens: ctxTokens }
await idle("s1")
out.back = { entries: entries.slice(), actions: actions.slice() }
const configPath = `${root}/.opencode/opencode.json`
const config = JSON.parse(readFileSync(configPath, "utf8"))
config.compaction.buffer = "25%"
writeFileSync(configPath, JSON.stringify(config))
checkpoint = undefined
messageID = "msg_2"
await idle("s1")
const override = compaction()
await hooks.compaction(override)
out.override = { actions: actions.slice(), system: override.system }
await emit("session.compaction.ended", { sessionID: "custom", reason: "manual", text: "PRIVATE_CUSTOM" })
delete config.compaction.buffer
writeFileSync(configPath, JSON.stringify(config))
// Effective policy: a global document overriding the scaffold's block wins.
configDocs = [
  { type: "document", path: `${root}/.opencode/opencode.json`, info: { compaction: config.compaction } },
  { type: "document", path: "/global/opencode.json", info: { compaction: { buffer: "25%" } } },
]
messageID = "msg_merged"
const beforeMerged = requested.length
await idle("merged")
out.mergedRequests = requested.length - beforeMerged
configDocs = [{ type: "document", path: `${root}/.opencode/opencode.json`, info: { compaction: config.compaction } }]
// A 128k window compacts below 150k (83.2k), at a clean turn end.
ctxModel = { providerID: "fx", id: "small" }
ctxTokens = { input: 10, cache: { read: 90000, write: 0 } }
messageID = "msg_small"
await idle("small")
out.smallRequests = requested.filter((r) => r.sessionID === "small").length
ctxModel = undefined
configDocs = undefined
ctxTokens = { input: 10, cache: { read: 150000, write: 20000 } }
messageID = "msg_failed"
compactFailed = true
await idle("s1")
await idle("s1")
out.failedRequests = requested.filter((r) => r.sessionID === "s1").length
out.logs = readFileSync(`${root}/.ai/.git/llm-agent-compaction.jsonl`, "utf8").trim().split("\n").map(JSON.parse)
const logPath = `${root}/.ai/.git/llm-agent-compaction.jsonl`
// Another project's sessions reach this instance too: no record, no entry.
const entriesBefore = entries.length
const logBefore = readFileSync(logPath, "utf8")
for (const id of ["foreign_1", "lookup_fails", "no_location"]) {
  await emit("session.compaction.started", { sessionID: id, reason: "manual", inputID: "msg_f" })
  await emit("session.compaction.ended", { sessionID: id, reason: "manual", text: "## Objective\nx" })
  await emit("session.compaction.failed", { sessionID: id, reason: "manual", error: { type: "compaction.failed" } })
  const foreignHook = compaction()
  foreignHook.sessionID = id
  await hooks.compaction(foreignHook)
  if (foreignHook.system.length) out.foreignHookActed = true
  await hooks["experimental.idle"]({ sessionID: id, background: [] })
}
out.foreignQuiet = readFileSync(logPath, "utf8") === logBefore && entries.length === entriesBefore
await emit("session.compaction.started", { sessionID: "own_after", reason: "manual", inputID: "msg_own" })
out.ownLogged = readFileSync(logPath, "utf8").includes("own_after")
writeFileSync(logPath, "x".repeat(262144))
await emit("session.compaction.failed", { sessionID: "manual", reason: "manual", error: { type: "compaction.failed", message: "PRIVATE_API_KEY" } })
out.rotated = readFileSync(logPath + ".1", "utf8").length
for (let i = 0; i < 260; i++) {
  await emit("session.compaction.started", { sessionID: `capacity_${i}`, reason: "manual", inputID: `msg_cap_${i}` })
}
const beforeCapacity = requested.length
await idle("overflow")
await idle("overflow")
out.capacityRequests = requested.length - beforeCapacity
out.capacityLogs = readFileSync(logPath, "utf8").trim().split("\n").map(JSON.parse).filter((r) => r.event === "state_capacity").length
renameSync(logPath, logPath + ".test")
mkdirSync(logPath)
await emit("session.deleted", { sessionID: "capacity_0" })
await idle("overflow")
out.releasedRequests = requested.length - beforeCapacity
cleanup()

const tui = (await import(new URL("./llm-agent-alert/tui.js", pathToFileURL(plugin)))).default
const listeners = new Map()
const toasts = []
const location = { directory: root }
const profile = { auto: true, background: false, keep: { tokens: 10000 } }
const document = (info, path = configPath) => ({ type: "document", path, info: { compaction: info } })
let documents = [document(profile)]
const stop = tui.setup({
  client: { config: { get: async ({ location: requested }) => {
    if (requested !== location) throw new Error("wrong session location")
    return documents
  } } },
  data: {
    on: (name, callback) => { listeners.set(name, callback); return () => listeners.delete(name) },
    session: { get: (id) => id === "unknown" ? undefined : { location, parentID: id === "child" ? "s1" : undefined } },
  },
  ui: { toast: { show: (toast) => toasts.push(toast) } },
})
const step = (sessionID, total) => listeners.get("session.step.ended")({
  data: { sessionID, tokens: { input: 3, cache: { read: 110000, write: total - 110003 } } },
})
await step("s1", 119999)
await step("unknown", 130000)
await step("child", 130000)
await Promise.all([step("s1", 120000), step("s1", 130000)])
await step("s1", 150000)
listeners.get("session.compaction.ended")({ data: { sessionID: "s1" } })
await step("s1", 151000)
documents = [document(profile), document({ buffer: "25%" }, "/different/opencode.json")]
await step("custom", 130000)
documents = [document(profile, "/global/opencode.json")]
await step("unscaffolded", 130000)
documents = [document({ auto: false, background: false, keep: { tokens: 0 } })]
await step("legacy", 130000)
stop()
out.alert = { toasts, listeners: listeners.size }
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
             str(root / ".opencode/plugins/llm-agent.js"), str(root),
             str(Path(tmp) / "other")],
            capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAIL: driver exit {r.returncode}: {r.stderr}")
            return 1
        out = json.loads(r.stdout)

    if not out["foreignQuiet"] or out.get("foreignHookActed"):
        fail("foreign or unresolvable sessions must leave no record, entry or hook change")
    if not out["ownLogged"]:
        fail("an own session's compaction event must still be logged")
    if out["hooks"] != ["compaction", "execute.before", "experimental.idle"]:
        fail(f"registered hooks: {out['hooks']}")
    handoff = out["handoff"]
    prompt = handoff["system"][0]["text"]
    if ("opencode session export ses_full_history" not in prompt
            or "## Objective" not in prompt or "## Relevant Files" not in prompt
            or "latest substantive user ask" not in prompt or "Do not call tools" not in prompt
            or handoff["messages"] != []
            or handoff["options"] != {"maxTokens": 32000} or "result" in handoff):
        fail(f"lean prompt should augment the native summary request: {handoff}")
    if out["recovery"] != [["put", "llm-agent-recovery", "- Full history (read-only, large; search it, never read it whole): `opencode session export ses_full_history | grep -n -i <term>`"]]:
        fail(f"exact recovery entry missing: {out['recovery']}")
    logs = out["logs"]
    reasons = {r.get("reason") for r in logs if r["event"] == "decision"}
    if not {"background_busy", "descendants_busy", "descendants_unknown", "ai_dirty", "eligible", "no_assistant", "custom_policy"} <= reasons:
        fail(f"missing decision reasons: {reasons}")
    ended = [r for r in logs if r["event"] == "ended"]
    if (ended[0]["source"] != "framework" or not all(ended[0]["validation"][k] for k in ("recovery", "goal", "workState", "active", "nextMove"))
            or ended[0]["validation"]["semantics"] != "not_checked"):
        fail(f"framework outcome not validated: {ended[0]}")
    if not all(ended[1]["validation"][k] for k in ("recovery", "goal", "workState", "active", "nextMove")):
        fail(f"completed handoff with no active work not validated: {ended[1]}")
    if ended[2]["validation"]["goal"] or not ended[2]["validation"]["recovery"]:
        fail(f"missing Objective not detected: {ended[2]}")
    if ended[3]["source"] != "unattributed_manual" or any(ended[3]["validation"][k] for k in ("recovery", "goal", "workState", "active", "nextMove")):
        fail(f"malformed manual handoff not rejected: {ended[3]}")
    if ended[4]["validation"] != {"semantics": "native_checkpoint_not_checked"}:
        fail(f"native checkpoint incorrectly validated: {ended[4]}")
    if ended[5]["validation"] != {"semantics": "custom_policy_not_checked"}:
        fail(f"custom policy incorrectly validated: {ended[5]}")
    if (out["aiCleanAfterLogs"] or out["rotated"] != 262144 or out["failedRequests"] != 2
            or "PRIVATE" in json.dumps(logs) or "private-provider-error" in json.dumps(logs)
            or any("timestamp" not in r for r in logs)
            or sum(r["event"] == "request_failed" for r in logs) != 1):
        fail("logs dirty .ai, leak content, lack timestamps/rotation, or retry a failed request")
    if out["capacityRequests"] != 0 or out["capacityLogs"] != 1 or out["releasedRequests"] != 1:
        fail("session capacity displaced a guard or spammed idle diagnostics")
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
    if out["grandchild_busy"] != 0 or out["paginated_busy"] != 0:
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
            or "130k" not in mid["entries"][0][2]):
        fail(f"over the threshold: want one entry once, got {mid['entries']}")
    if mid["actions"]:
        fail(f"130k: no action beyond the entry, got {mid['actions']}")
    if out["child_total"] != len(mid["entries"]) + len(mid["actions"]):
        fail("a sub-agent's idle was acted on")
    if out["dirty_big"] != []:
        fail(f"compacted with uncommitted .ai: {out['dirty_big']}")
    if out["below"] or out["busyBig"] or out["unknownDescendants"]:
        fail("compacted below 150k, with active work, or without verifying descendants")
    if out["after_clean"] != [["compact"]]:
        fail(f"150k with clean .ai: want one compaction, got {out['after_clean']}")
    if out["guard"] != out["after_clean"]:
        fail(f"the idle after a compaction acted on the stale size: {out['guard']}")
    back = out["back"]
    if back["entries"][-1] != ["remove", "llm-agent-context"] or back["actions"] != out["after_clean"]:
        fail(f"checkpoint usage must not trigger compaction: {back}")
    if out["override"] != {"actions": out["after_clean"], "system": []}:
        fail(f"explicit built-in compaction policy must take precedence: {out['override']}")
    he = out["handoffEntries"]
    manual = [e for e in he if e[0] == "put"]
    if (not any(e == ["remove", "llm-agent-handoff"] for e in he)
            or len(manual) != 2 or "the Objective" not in manual[0][2]
            or "the history pointer" not in manual[1][2]
            or "never read it whole" not in manual[1][2]):
        fail(f"incomplete handoffs must reach the agent as an entry, complete ones clear it: {he}")
    if out["mergedRequests"] != 0:
        fail("a global document overriding the scaffold's policy must disable the framework trigger")
    if out["smallRequests"] != 1:
        fail(f"a 128k window must compact at 90k: {out['smallRequests']} request(s)")
    alert = out["alert"]
    toasts = alert["toasts"]
    if (len(toasts) != 3 or alert["listeners"] != 0
            or [t["sessionID"] for t in toasts] != ["s1", "s1", "legacy"]
            or any(t["variant"] != "warning" for t in toasts)
            or not toasts[0]["message"].startswith("120k input tokens")
            or "threshold is reached" not in toasts[1]["message"]):
        fail(f"TUI warns once per compaction cycle for a scaffolded root session: {alert}")
    for msg in failures:
        print(f"FAIL: {msg}")
    if not failures:
        print("ok: plugin blocks, passes, and keeps the idle loop finite")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
