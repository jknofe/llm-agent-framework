// OpenCode V2 plugin: runs the shared hooks and adds the OpenCode compaction prompt.
//
// `tool.hook("execute.before")`: git_guard.py inspects any tool call carrying
// a `command`. Exit 2 blocks it; a throw is how a hook refuses a tool call.
// `session.hook("experimental.idle")`: ai_repo_clean.py checks `.ai` when a
// session is about to go idle. A synthetic message keeps it working, once.
// At the same idle, context_watch.py judges the size of the session's last
// model call; above its threshold the plugin attaches its reminder as a
// session instruction entry, which costs no extra turn (CONCEPT.md 108), and
// compacts the session once it is larger still and `.ai` is committed
// (section 109). When the session is small again it drops the entry.
//
// A missing python3 or script passes: like the scripts, the bridge never
// blocks work it could not judge.
import { spawnSync } from "node:child_process"
import { existsSync, readFileSync } from "node:fs"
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

// An explicit project compaction policy takes precedence over the framework's.
function leanCompaction(directory) {
  try {
    const { compaction } = JSON.parse(readFileSync(join(directory, ".opencode/opencode.json"), "utf8"))
    return compaction?.auto === false && compaction.background === false
      && compaction.keep?.tokens === 0 && compaction.buffer === undefined
  } catch {
    return false
  }
}

function compactHandoff(event) {
  const instruction = [
    "Write a handoff for the latest substantive user ask. Carry forward only what is needed to continue it.",
    "Keep the current ask, still-applicable constraints, last verified result, and next action or open question.",
    "An active task file is relevant only if it belongs to the current work. The current work may be inline planning, a fix, or a question.",
    "Omit completed or unrelated prior threads and facts recoverable from project notes or task files. Link only files needed to continue.",
    "Aim for 1,000–2,000 visible tokens if needed, shorter when enough. Use OpenCode's required headings and omit inapplicable sections.",
    "Under ## Relevant Files, copy this recovery line exactly, even if there are no files. The ID is only for transcript recovery:",
    "- Full history (read-only): `opencode session export " + event.sessionID + "`",
    "Return the handoff only. Do not call tools or continue the work.",
  ].join("\n")
  event.system.push({ type: "text", text: instruction })
  event.messages.push({ role: "user", content: [{ type: "text", text: instruction }] })
}

async function descendantBusy(ctx, rootID) {
  try {
    const pending = new Set([rootID])
    for (const parentID of pending) {
      let cursor
      do {
        const page = await ctx.session.list(cursor ? { cursor } : { parentID, limit: 50 })
        for (const child of page.data) {
          if ((child.time?.busy ?? 0) > (child.time?.idle ?? 0)) return true
          pending.add(child.id)
        }
        cursor = page.cursor?.next
      } while (cursor)
    }
    return false
  } catch {
    // Don't summarize while we can't tell whether a descendant is working.
    return undefined
  }
}

export default {
  id: "llm-agent",
  setup: async (ctx) => {
    // A worktree's own directory first, then the project root.
    const directory = [ctx.location.directory, ctx.location.project?.directory]
      .find((dir) => dir && existsSync(join(dir, HOOKS)))
    if (!directory) return

    await ctx.session.hook("compaction", (event) => {
      if (leanCompaction(directory)) compactHandoff(event)
    })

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

    // Only one request per last assistant response, even if the next idle
    // sees stale size data or the checkpoint failed to generate.
    const watched = new Set()
    const compacted = new Map()
    const contextWatch = async (sessionID, canCompact) => {
      const entry = ctx.session.instructions?.entry
      if (typeof ctx.session.context !== "function") return
      let tokens = 0
      let last
      try {
        const messages = await ctx.session.context({ sessionID })
        // Checkpoint usage describes the summary request, not the new context.
        // A successful checkpoint bounds history even if the host returns it all.
        const latest = messages.findLast((m) => (m.type === "assistant" && m.tokens)
          || (m.type === "compaction" && m.status === "completed"))
        if (latest?.type === "assistant") last = latest
        const t = last?.tokens ?? {}
        tokens = (t.input ?? 0) + (t.cache?.read ?? 0) + (t.cache?.write ?? 0)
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
        if (!last) compacted.delete(sessionID)
        if (canCompact && verdict.compact && last?.id && leanCompaction(directory)
            && existsSync(join(directory, ".ai/.git"))
            && typeof ctx.session.compact === "function") {
          if (compacted.get(sessionID) !== last.id) {
            compacted.set(sessionID, last.id)
            await ctx.session.compact({ sessionID })
          }
          return
        }
        if (text && !watched.has(sessionID) && typeof entry?.put === "function") {
          await entry.put({ sessionID, key: "llm-agent-context", value: text })
          watched.add(sessionID)
        }
        if (!text && watched.delete(sessionID) && typeof entry?.remove === "function") {
          await entry.remove({ sessionID, key: "llm-agent-context" })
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
      const busy = await descendantBusy(ctx, sessionID)
      if (busy) return
      await contextWatch(sessionID, busy === false)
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
