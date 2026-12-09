// OpenCode V2 plugin: shared hooks, lean handoffs and compaction diagnostics.
// Missing scripts or host APIs pass. Diagnostics never admit a message turn.
import { spawnSync } from "node:child_process"
import { appendFileSync, existsSync, readFileSync, realpathSync, renameSync, statSync } from "node:fs"
import { randomUUID } from "node:crypto"
import { join, resolve } from "node:path"

const HOOKS = ".opencode/hooks"
const MAX_SESSIONS = 256
const LOG_BYTES = 262144

function run(directory, script, payload) {
  return spawnSync("python3", [join(directory, HOOKS, script)], {
    cwd: directory,
    input: JSON.stringify(payload),
    encoding: "utf8",
    timeout: 15000,
  })
}

// The framework's compaction policy (CONCEPT.md section 112): OpenCode's own
// trigger stays on as the safety net, with a short verbatim tail. 15.4/15.5's
// block (auto off, no tail) still counts as the framework's until an update.
// Any other explicit project policy takes precedence over the framework's.
const TAIL = 10000
const frameworkPolicy = (c) => c !== undefined && c !== null && c.buffer === undefined
  && c.background === false
  && ((c.auto !== false && c.keep?.tokens === TAIL) || (c.auto === false && c.keep?.tokens === 0))

// Judge the effective policy, as the terminal plugin does: the scaffold's own
// file must hold the framework block, and no other config document (global,
// managed, a second project file) may override it. Hosts without config
// documents fall back to the scaffold's file alone.
async function leanCompaction(ctx, directory) {
  try {
    const entries = await ctx.config?.get?.({ location: ctx.location })
    if (Array.isArray(entries)) {
      const merged = {}
      let scaffold = false
      for (const { type, path, info } of entries) {
        if (type !== "document" || !info?.compaction) continue
        const { keep, ...settings } = info.compaction
        Object.assign(merged, settings)
        if (keep !== undefined) merged.keep = keep
        if (path?.replaceAll("\\", "/").endsWith("/.opencode/opencode.json")
            && frameworkPolicy(info.compaction)) scaffold = true
      }
      return scaffold && frameworkPolicy(merged)
    }
  } catch {
    // Fall through to the scaffold's file.
  }
  try {
    const { compaction } = JSON.parse(readFileSync(join(directory, ".opencode/opencode.json"), "utf8"))
    return frameworkPolicy(compaction)
  } catch {
    return false
  }
}

// The model's input window: its input limit, capped at its context limit.
async function windowOf(ctx, model, cache) {
  if (!model?.providerID || !model?.id) return undefined
  const key = model.providerID + "/" + model.id
  if (cache.has(key)) return cache.get(key)
  let window
  try {
    const listed = await ctx.model?.list?.()
    const items = Array.isArray(listed) ? listed : listed?.data ?? []
    const info = items.find((m) => m.providerID === model.providerID && m.id === model.id)
    const limits = [info?.limit?.input, info?.limit?.context].filter((n) => n > 0)
    window = limits.length ? Math.min(...limits) : undefined
  } catch {
    window = undefined
  }
  cache.set(key, window)
  return window
}

// Large: hundreds of thousands of tokens. Search it; reading it whole would
// undo the compaction (section 113).
const recoveryLine = (sessionID) => "- Full history (read-only, large; search it, never read it whole): `opencode session export "
  + sessionID + " | grep -n -i <term>`"

function compactHandoff(event) {
  const instruction = [
    "Write a handoff for the latest substantive user ask. Carry forward only what is needed to continue it.",
    "Keep the current ask, still-applicable constraints, last verified result, and next action or open question.",
    "Include the latest user corrections and the assistant's latest substantive progress, not just older task state.",
    "An active task file is relevant only if it belongs to the current work. The current work may be inline planning, a fix, or a question.",
    "Under ## Objective state the current ask. Under ## Work State report current active, completed or blocked work; say (none) when there is no active work. Under ## Next Move state the next action or that nothing remains.",
    "Omit completed or unrelated prior threads and facts recoverable from project notes or task files. Link only files needed to continue.",
    "Aim for 1,000–2,000 visible tokens if needed, shorter when enough. Use OpenCode's required headings and omit inapplicable sections.",
    "Under ## Relevant Files, copy this recovery line exactly, even if there are no files. This is a required recovery reference, not session setup to omit:",
    recoveryLine(event.sessionID),
    "Return the handoff only. Do not call tools or continue the work.",
  ].join("\n")
  // System only: as a transcript message it would itself become the latest
  // user ask the handoff is told to carry forward.
  event.system.push({ type: "text", text: instruction })
}

// Structural checks are not a semantic judgment of whether the latest work survived.
function validateHandoff(text, sessionID) {
  const sections = new Map()
  let heading
  for (const line of text.split(/\r?\n/)) {
    if (line.startsWith("## ")) {
      heading = line.trim()
      sections.set(heading, [])
    } else if (heading) sections.get(heading).push(line)
  }
  const populated = (lines) => lines.some((line) =>
    line.trim() && !/^###?\s/.test(line) && !/^[-*\s]*(\(none\)|\[.*\])\s*$/i.test(line))
  const meaningful = (name) => populated(sections.get(name) ?? [])
  const explicitNone = (lines) => lines.some((line) => /^\s*[-*]?\s*\(none\)\s*$/i.test(line))
  const active = (sections.get("## Work State") ?? []).join("\n")
    .split(/^### Active[ \t]*$/m)[1]?.split(/^### /m)[0] ?? ""
  return {
    recovery: (sections.get("## Relevant Files") ?? []).includes(recoveryLine(sessionID)),
    goal: meaningful("## Objective"),
    workState: meaningful("## Work State") || explicitNone(sections.get("## Work State") ?? []),
    active: populated(active.split("\n")) || explicitNone(active.split("\n")),
    nextMove: meaningful("## Next Move"),
    semantics: "not_checked",
  }
}

function compactionLog(directory) {
  // Git's administrative directory is private runtime state, never a dirty .ai file.
  let warned = false
  return (record) => {
    try {
      const ai = join(directory, ".ai")
      if (!existsSync(join(ai, ".git"))) throw new Error("log unavailable")
      const result = spawnSync("git", ["rev-parse", "--git-path", "llm-agent-compaction.jsonl"], {
        cwd: ai, encoding: "utf8", timeout: 1000,
      })
      if (result.status !== 0 || !result.stdout.trim()) throw new Error("log unavailable")
      const path = resolve(ai, result.stdout.trim())
      if (existsSync(path) && statSync(path).size >= LOG_BYTES) renameSync(path, path + ".1")
      appendFileSync(path, JSON.stringify({ timestamp: new Date().toISOString(), ...record }) + "\n", { mode: 0o600 })
    } catch {
      if (!warned) console.error("llm-agent: compaction log unavailable")
      warned = true
    }
  }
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
    return undefined
  }
}

export default {
  id: "llm-agent",
  setup: async (ctx) => {
    const directory = [ctx.location.directory, ctx.location.project?.directory]
      .find((dir) => dir && existsSync(join(dir, HOOKS)))
    if (!directory) return
    const log = compactionLog(directory)
    // One OpenCode service loads one plugin instance per project directory and
    // sends it every session's events and hooks; act only on sessions whose
    // location is this project (section 114). A failed lookup is not cached.
    const real = (dir) => {
      try { return realpathSync(dir) } catch { return resolve(dir) }
    }
    const mine = new Set([ctx.location.directory, directory].filter(Boolean).map(real))
    const owners = new Map()
    const own = async (sessionID) => {
      if (owners.has(sessionID)) return owners.get(sessionID)
      try {
        const dir = (await ctx.session.get({ sessionID }))?.location?.directory
        if (typeof dir !== "string" || !dir) return false
        if (owners.size >= MAX_SESSIONS * 4) owners.clear()
        const answer = mine.has(real(dir))
        owners.set(sessionID, answer)
        return answer
      } catch {
        return false
      }
    }
    const sessions = new Map()
    const windows = new Map()
    // Keep the pre-existing .ai one-shot guard independent of diagnostics capacity.
    const told = new Set()
    let capacityLogged = false
    const stateFor = (sessionID) => {
      if (!sessions.has(sessionID)) {
        // Refuse new automatic requests rather than evict an in-flight guard.
        if (sessions.size >= MAX_SESSIONS) return
        sessions.set(sessionID, {})
      }
      return sessions.get(sessionID)
    }
    const decision = (sessionID, state, reason, tokens = 0, assistantID) => {
      const key = [assistantID, reason].join(":")
      if (state?.decision === key) return
      if (state) state.decision = key
      log({ event: "decision", sessionID, reason, tokens, assistantID })
    }

    await ctx.session.hook("compaction", async (event) => {
      if (!(await own(event.sessionID))) return
      if (!(await leanCompaction(ctx, directory))) return
      compactHandoff(event)
      // Unlike the model-written summary, this exact pointer survives deterministically.
      try {
        await ctx.session.instructions?.entry?.put?.({
          sessionID: event.sessionID, key: "llm-agent-recovery", value: recoveryLine(event.sessionID),
        })
      } catch {
        log({ event: "recovery_entry_failed", sessionID: event.sessionID })
      }
    })

    // A structurally incomplete handoff is told to the agent, at no turn: the
    // entry names what is missing and where to recover it (section 113).
    const handoffNotice = async (sessionID, validation) => {
      const entry = ctx.session.instructions?.entry
      if (typeof entry?.put !== "function" || validation?.semantics !== "not_checked") return
      const missing = [["recovery", "the history pointer"], ["goal", "the Objective"],
        ["workState", "the Work State"], ["nextMove", "the Next Move"]]
        .filter(([k]) => !validation[k]).map(([, label]) => label)
      try {
        if (missing.length) {
          await entry.put({ sessionID, key: "llm-agent-handoff", value:
            "The last compaction summary lacks " + missing.join(", ") + ". Before you continue, "
            + "recover what you need from .ai/notes.md, the task file and the full history: "
            + recoveryLine(sessionID).replace(/^- /, "") })
        } else if (typeof entry.remove === "function") {
          await entry.remove({ sessionID, key: "llm-agent-handoff" })
        }
      } catch {
        log({ event: "handoff_entry_failed", sessionID })
      }
    }

    const controller = new AbortController()
    if (typeof ctx.event?.subscribe === "function") {
      void (async () => {
        for await (const event of ctx.event.subscribe({
          types: ["session.compaction.started", "session.compaction.ended", "session.compaction.failed", "session.deleted"],
          signal: controller.signal,
        })) {
          const sessionID = event.data.sessionID
          if (event.type === "session.deleted") {
            sessions.delete(sessionID)
            told.delete(sessionID)
            owners.delete(sessionID)
            continue
          }
          if (!(await own(sessionID))) continue
          const state = stateFor(sessionID)
          if (event.type === "session.compaction.started") {
            const source = state?.requestID === event.data.inputID && state?.requestID
              ? "framework" : event.data.reason === "auto" ? "opencode_auto" : "unattributed_manual"
            if (state) state.active = { source, inputID: event.data.inputID, started: event.created }
            log({ event: "started", sessionID, eventID: event.id, source, inputID: event.data.inputID })
          } else {
            // A failure with another control's ID must not consume a newer start.
            const active = event.data.inputID && event.data.inputID !== state?.active?.inputID
              ? undefined : state?.active
            const record = {
              event: event.type.endsWith(".ended") ? "ended" : "failed",
              sessionID, eventID: event.id, source: active?.source ?? "unknown",
              hostTimestamp: new Date(event.created).toISOString(),
              inputID: active?.inputID ?? event.data.inputID,
              durationMs: active ? Math.max(0, event.created - active.started) : undefined,
              tokens: event.data.tokens,
            }
            if (event.type.endsWith(".ended")) {
              record.validation = !(await leanCompaction(ctx, directory))
                ? { semantics: "custom_policy_not_checked" }
                : event.data.native?.messages !== undefined
                  ? { semantics: "native_checkpoint_not_checked" }
                  : validateHandoff(event.data.text, sessionID)
              await handoffNotice(sessionID, record.validation)
            }
            log(record)
            if (state && active) {
              delete state.active
              if (state.requestID === active.inputID) delete state.requestID
            }
          }
        }
      })().catch(() => {
        if (!controller.signal.aborted) log({ event: "event_stream_failed" })
      })
    } else log({ event: "event_stream_unavailable" })

    await ctx.tool.hook("execute.before", (call) => {
      const result = run(directory, "git_guard.py", {
        tool_name: call.tool, tool_input: call.input, cwd: directory,
      })
      if (result.status === 2) throw new Error(result.stderr.trim() || "Blocked by git_guard.py")
    })

    const contextWatch = async (sessionID, blocker) => {
      const state = stateFor(sessionID)
      if (!state) {
        if (!capacityLogged) log({ event: "state_capacity" })
        capacityLogged = true
        return
      }
      const entry = ctx.session.instructions?.entry
      if (typeof ctx.session.context !== "function") return decision(sessionID, state, "context_unavailable")
      let tokens = 0
      let last
      let checkpoint
      let window
      try {
        const messages = await ctx.session.context({ sessionID })
        const latest = messages.findLast((m) => (m.type === "assistant" && m.tokens)
          || (m.type === "compaction" && m.status === "completed"))
        if (latest?.type === "assistant") last = latest
        const index = messages.indexOf(last)
        // A failed or still-running checkpoint must not cause an automatic retry.
        checkpoint = messages.slice(index + 1).some((m) => m.type === "compaction")
        const t = last?.tokens ?? {}
        tokens = (t.input ?? 0) + (t.cache?.read ?? 0) + (t.cache?.write ?? 0)
        window = await windowOf(ctx, last?.model, windows)
      } catch {
        return decision(sessionID, state, "context_failed")
      }
      const result = run(directory, "context_watch.py", { context_tokens: tokens, window, cwd: directory })
      let verdict
      try {
        if (result.status !== 0) throw new Error("hook failed")
        verdict = JSON.parse(result.stdout)
      } catch {
        return decision(sessionID, state, "watch_failed", tokens, last?.id)
      }
      // The threshold is the script's: one source, scaled to the window.
      const compactAt = verdict.compact_at ?? 150000
      if (tokens >= compactAt && state.threshold !== last?.id) {
        state.threshold = last?.id
        log({ event: "threshold_crossed", sessionID, tokens, compactAt, assistantID: last?.id })
      }
      if (blocker && blocker !== "descendants_unknown") return decision(sessionID, state, blocker, tokens, last?.id)
      const reason = !(await leanCompaction(ctx, directory)) ? "custom_policy"
        : !last?.id ? "no_assistant"
        : blocker ?? (checkpoint ? "checkpoint_present"
          : state.compacted === last.id ? "already_requested"
          : tokens < compactAt ? "below_threshold"
          : !existsSync(join(directory, ".ai/.git")) ? "no_ai_repo"
          : verdict.compact_reason ?? (verdict.compact ? "eligible" : "ai_not_clean"))
      decision(sessionID, state, reason, tokens, last?.id)
      const text = verdict?.hookSpecificOutput?.additionalContext ?? ""
      try {
        if (reason === "eligible" && verdict.compact && typeof ctx.session.compact === "function") {
          if (state.compacted !== last.id) {
            state.compacted = last.id
            const requestID = "msg_" + randomUUID().replaceAll("-", "")
            state.requestID = requestID
            log({ event: "request_start", sessionID, tokens, assistantID: last.id, inputID: requestID })
            try {
              const admitted = await ctx.session.compact({ sessionID, id: requestID })
              log({ event: "request_admitted", sessionID, inputID: admitted.id,
                source: admitted.id === requestID ? "framework" : "preexisting" })
              if (admitted.id !== requestID && state.requestID === requestID) delete state.requestID
            } catch {
              if (state.requestID === requestID) delete state.requestID
              log({ event: "request_failed", sessionID, assistantID: last.id, inputID: requestID })
            }
          }
          return
        }
        if (reason === "eligible" && typeof ctx.session.compact !== "function") {
          decision(sessionID, state, "compact_unavailable", tokens, last?.id)
        }
        if (text && !state.watched && typeof entry?.put === "function") {
          await entry.put({ sessionID, key: "llm-agent-context", value: text })
          state.watched = true
        }
        if (!text && state.watched && typeof entry?.remove === "function") {
          await entry.remove({ sessionID, key: "llm-agent-context" })
          state.watched = false
        }
      } catch {
        log({ event: "watch_entry_failed", sessionID })
      }
    }

    await ctx.session.hook("experimental.idle", async ({ sessionID, background }) => {
      if (!(await own(sessionID))) return
      let session
      try {
        session = await ctx.session.get({ sessionID })
      } catch {
        return decision(sessionID, stateFor(sessionID), "session_unavailable")
      }
      if (session.parentID) return
      const busy = background.length > 0 ? true : await descendantBusy(ctx, sessionID)
      const blocker = background.length > 0 ? "background_busy"
        : busy ? "descendants_busy" : busy === undefined ? "descendants_unknown" : undefined
      await contextWatch(sessionID, blocker)
      if (busy) return
      const result = run(directory, "ai_repo_clean.py", { cwd: directory, stop_hook_active: told.delete(sessionID) })
      let verdict = {}
      try {
        verdict = JSON.parse(result.stdout)
      } catch {
        return
      }
      if (verdict.decision !== "block") return
      told.add(sessionID)
      await ctx.session.synthetic({ sessionID, text: verdict.reason, description: "Uncommitted .ai changes" })
    })
    return () => controller.abort()
  },
}
