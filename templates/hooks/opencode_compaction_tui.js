// OpenCode's step events let the terminal warn before the server's idle hook.
const WARN_AT = 120_000
const COMPACT_AT = 150_000
const TAIL = 10000
// Same test as the server plugin's: OpenCode's trigger on with the short tail,
// or 15.4/15.5's block until an update replaces it.
const frameworkPolicy = (c) => c.buffer === undefined && c.background === false
  && ((c.auto !== false && c.tail === TAIL) || (c.auto === false && c.tail === 0))

export default {
  id: "llm-agent-compaction-alert",
  setup(ctx) {
    const warned = new Map()
    let disposed = false
    const stopStep = ctx.data.on("session.step.ended", async ({ data }) => {
      const { sessionID, tokens } = data
      const session = ctx.data.session.get(sessionID)
      if (!session || session.parentID || warned.has(sessionID)) return
      const input = tokens.input + tokens.cache.read + tokens.cache.write
      if (input < WARN_AT) return

      // Check the session's effective settings, including any project opt-out.
      const warning = {}
      warned.set(sessionID, warning)
      try {
        const entries = await ctx.client.config.get({ location: session.location })
        const policy = {}
        let scaffold = false
        for (const { type, path, info } of entries) {
          if (type !== "document" || !info.compaction) continue
          const { keep, ...settings } = info.compaction
          Object.assign(policy, settings)
          if (keep?.tokens !== undefined) policy.tail = keep.tokens
          if (path?.replaceAll("\\", "/").endsWith("/.opencode/opencode.json")
              && frameworkPolicy({ ...settings, tail: keep?.tokens })) scaffold = true
        }
        if (!scaffold || !frameworkPolicy(policy)) return
        if (disposed) return
        const compacted = warned.get(sessionID) !== warning
        const status = compacted
          ? "The session has since compacted."
          : input >= COMPACT_AT
            ? "The 150k compaction threshold is reached. OpenCode will compact at a safe idle."
            : "OpenCode will compact at a safe idle once input reaches 150k."
        ctx.ui.toast.show({
          sessionID,
          title: "Context watch",
          variant: "warning",
          duration: 8000,
          message: Math.floor(input / 1000) + "k input tokens. " + status,
        })
      } catch {
        // Don't prevent a future warning if the config request failed.
        if (warned.get(sessionID) === warning) warned.delete(sessionID)
      }
    })
    const stopCompaction = ctx.data.on("session.compaction.ended", ({ data }) => warned.delete(data.sessionID))
    return () => {
      disposed = true
      stopStep()
      stopCompaction()
      warned.clear()
    }
  },
}
