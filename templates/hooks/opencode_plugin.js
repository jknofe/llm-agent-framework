// OpenCode V2 plugin: runs the framework's two hook scripts, the same ones the
// other harnesses call directly. OpenCode has no command hooks, so this file
// is only the bridge; the rules stay in the Python.
//
// `tool.hook("execute.before")`: git_guard.py inspects any tool call carrying
// a `command`. Exit 2 blocks it; a throw is how a hook refuses a tool call.
// `session.hook("experimental.idle")`: ai_repo_clean.py checks `.ai` when a
// session is about to go idle. A synthetic message keeps it working, once.
// At the same idle, context_watch.py judges the size of the session's last
// model call; above its threshold the plugin attaches its reminder as a
// session instruction entry, which costs no extra turn (CONCEPT.md 108),
// switches a `build` session to the `orchestrator` agent, and compacts the
// session once it is larger still and `.ai` is committed (section 109). When
// the session is small again it switches back and drops the entry.
//
// A missing python3 or script passes: like the scripts, the bridge never
// blocks work it could not judge.
import { spawnSync } from "node:child_process"
import { existsSync } from "node:fs"
import { join } from "node:path"

const HOOKS = ".opencode/hooks"

function run(directory, script, payload) {
  return spawnSync("python3", [join(directory, HOOKS, script)], {
    cwd: directory,
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 15000,
  })
}

async function descendantBusy(ctx, rootID, directory) {
  if (typeof ctx.session.list !== "function") return false
  try {
    const page = await ctx.session.list({ directory, limit: 50 })
    const items = page?.data ?? page?.items ?? (Array.isArray(page) ? page : [])
    const byId = new Map(items.map((s) => [s.id, s]))
    const underRoot = (s) => {
      const seen = new Set()
      let cur = s
      while (cur?.parentID && !seen.has(cur.id)) {
        if (cur.parentID === rootID) return true
        seen.add(cur.id)
        cur = byId.get(cur.parentID)
      }
      return false
    }
    return items.some(
      (s) => underRoot(s) && (s.time?.busy ?? 0) > (s.time?.idle ?? 0),
    )
  } catch {
    return false
  }
}

export default {
  id: "llm-agent",
  setup: async (ctx) => {
    // A worktree's own directory first, then the project root.
    const directory = [ctx.location.directory, ctx.location.project?.directory]
      .find((dir) => dir && existsSync(join(dir, HOOKS)))
    if (!directory) return

    await ctx.tool.hook("execute.before", (call) => {
      const result = run(directory, "git_guard.py", {
        tool_name: call.tool,
        tool_input: call.input,
        cwd: directory,
      })
      if (result.status === 2) {
        throw new Error(result.stderr.trim() || "Blocked by git_guard.py")
      }
    })

    // Sessions holding the context-watch entry, sessions this plugin switched
    // to the orchestrator, and sessions with a compaction just requested (the
    // next idle may still report the old size: it is skipped, not acted on).
    const watched = new Set()
    const switched = new Set()
    const compacting = new Set()
    const contextWatch = async (sessionID) => {
      const entry = ctx.session.instructions?.entry
      if (typeof ctx.session.context !== "function") return
      if (typeof entry?.put !== "function") return
      if (compacting.delete(sessionID)) return
      let tokens = 0
      let agent = ""
      try {
        const messages = await ctx.session.context({ sessionID })
        const last = [...(messages ?? [])].reverse().find((m) => m?.tokens)
        const t = last?.tokens ?? {}
        tokens = (t.input ?? 0) + (t.cache?.read ?? 0) + (t.cache?.write ?? 0)
        agent = last?.agent ?? ""
      } catch {
        return
      }
      const result = run(directory, "context_watch.py", {
        context_tokens: tokens,
        cwd: directory,
      })
      let verdict = {}
      try {
        verdict = JSON.parse(result.stdout)
      } catch {
        return
      }
      const text = verdict?.hookSpecificOutput?.additionalContext ?? ""
      try {
        if (verdict.compact && typeof ctx.session.compact === "function") {
          compacting.add(sessionID)
          await ctx.session.compact({ sessionID })
          return
        }
        if (text && !watched.has(sessionID)) {
          await entry.put({ sessionID, key: "llm-agent-context", value: text })
          watched.add(sessionID)
        }
        if (verdict.orchestrate && agent === "build" && !switched.has(sessionID)
            && typeof ctx.session.switchAgent === "function") {
          await ctx.session.switchAgent({ sessionID, agent: "orchestrator" })
          switched.add(sessionID)
        }
        if (!text) {
          if (watched.delete(sessionID)) {
            await entry.remove({ sessionID, key: "llm-agent-context" })
          }
          if (switched.delete(sessionID)) {
            await ctx.session.switchAgent({ sessionID, agent: "build" })
          }
        }
      } catch {
        // A host without these calls: no watch, never a failure.
      }
    }

    // Sessions told about a dirty `.ai`: their next idle passes, so a repo
    // the agent cannot commit never traps the loop.
    const told = new Set()
    await ctx.session.hook("experimental.idle", async ({ sessionID, background }) => {
      // Its own worker is still running and will wake it; a sub-agent's turn
      // end is not the user's, as with Claude Code's Stop.
      if (background.length > 0) return
      const session = await ctx.session.get({ sessionID })
      if (session.parentID) return
      if (await descendantBusy(ctx, sessionID, directory)) return
      await contextWatch(sessionID)
      const result = run(directory, "ai_repo_clean.py", {
        cwd: directory,
        stop_hook_active: told.delete(sessionID),
      })
      let verdict = {}
      try {
        verdict = JSON.parse(result.stdout)
      } catch {
        return
      }
      if (verdict.decision !== "block") return
      told.add(sessionID)
      await ctx.session.synthetic({
        sessionID,
        text: verdict.reason,
        description: "Uncommitted .ai changes",
      })
    })
  },
}
