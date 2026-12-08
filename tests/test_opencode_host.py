#!/usr/bin/env python3
"""OpenCode 2.4.4's real Promise adapter and compaction runner, offline.

Run: python3 tests/test_opencode_host.py
Requires Linux Landlock (including TCP restrictions) and the installed 2.4.4
binary. All TCP connects and writes outside a scratch directory are denied.
The fixture supplies a compaction hook result; no provider request is needed.
Source contract: anomalyco/opencode tag v2.4.4, packages/plugin/src/promise/
adapter.ts, schema/src/session-event.ts, core/src/session/{session,runner/llm,
compaction,instruction-entry}.ts. Unsupported hosts skip, never run unsandboxed.
"""
import base64
import ctypes
import json
import os
from pathlib import Path
import selectors
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.request

REPO = Path(__file__).resolve().parent.parent
MODEL = {"providerID": "fixture", "id": "offline"}
FIXTURE = r'''
import { readFileSync, writeFileSync, appendFileSync } from "node:fs"
import framework from "../../framework.mjs"
const emit = (ctx, data) => appendFileSync(ctx.location.directory + "/events.jsonl", JSON.stringify(data) + "\n")
export default {
  id: "offline-contract",
  async setup(ctx) {
    const hooks = {}
    const stop = await framework.setup({ ...ctx, session: { ...ctx.session,
      hook: async (name, callback, ...options) => {
        hooks[name] = callback
        return ctx.session.hook(name, callback, ...options)
      },
    } })
    await ctx.session.hook("compaction", (event) => {
      emit(ctx, { kind: "hook", sessionID: event.sessionID,
        system: event.system, messages: event.messages, options: event.options })
      const mode = JSON.parse(readFileSync(ctx.location.directory + "/control.json", "utf8")).mode
      event.result = { summary: mode === "invalid" ? "## Objective\n- incomplete" :
        "## Objective\n- Current fixture work\n## Work State\n### Active\n- Continue fixture work\n## Next Move\n1. Verify fixture work\n## Relevant Files\n- Full history (read-only, large; search it, never read it whole): `opencode session export " + event.sessionID + " | grep -n -i <term>`" }
    })
    // This hook must never be reached by a provider-backed primary request.
    await ctx.session.hook("context", () => {
      emit(ctx, { kind: "forbidden-primary" })
      throw new Error("offline test forbids primary generation")
    })
    await ctx.session.hook("http.request", () => {
      emit(ctx, { kind: "forbidden-wire" })
      throw new Error("offline test forbids provider requests")
    })
    const abort = new AbortController()
    const observed = new Map()
    const waiters = new Map()
    const loop = (async () => {
      for await (const event of ctx.event.subscribe({ signal: abort.signal,
        types: ["session.compaction.started", "session.compaction.ended", "session.compaction.failed"] })) {
        emit(ctx, { kind: "event", event })
        if (event.type !== "session.compaction.started") {
          observed.set(event.data.sessionID, event)
          waiters.get(event.data.sessionID)?.(event)
        }
      }
    })()
    const ended = (sessionID) => observed.has(sessionID) ? Promise.resolve(observed.get(sessionID))
      : new Promise((resolve) => waiters.set(sessionID, resolve))
    await ctx.command.transform((editor) => editor.add({
      name: "offline-verify",
      async execute() {
        const control = JSON.parse(readFileSync(ctx.location.directory + "/control.json", "utf8"))
        observed.delete(control.sessionID)
        let admitted
        if (control.seed) await ctx.session.instructions.entry.put({ sessionID: control.sessionID,
          key: "llm-agent-recovery", value: "- Full history (read-only, large; search it, never read it whole): `opencode session export " + control.sessionID + " | grep -n -i <term>`" })
        if (control.mode === "idle") {
          await hooks["experimental.idle"]({ sessionID: control.sessionID, background: [] })
        } else admitted = await ctx.session.compact({ sessionID: control.sessionID, id: control.id })
        const event = await ended(control.sessionID)
        await ctx.session.wait({ sessionID: control.sessionID })
        const messages = await ctx.session.context({ sessionID: control.sessionID })
        const entries = await ctx.session.instructions.entry.list({ sessionID: control.sessionID })
        writeFileSync(ctx.location.directory + "/result.json", JSON.stringify({ admitted, event, messages, entries }))
      },
    }))
    writeFileSync(ctx.location.directory + "/ready", ctx.app.version)
    return async () => {
      stop?.()
      abort.abort()
      await loop.catch(() => {})
      writeFileSync(ctx.location.directory + "/unloaded", "yes")
    }
  },
}
'''


def restrict(root, binary, port):
    """Called only in the child: no production files or outbound TCP."""
    lib = ctypes.CDLL(None, use_errno=True)

    def checked(result):
        if result < 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
        return result

    class Attr(ctypes.Structure):
        _fields_ = [("fs", ctypes.c_uint64), ("net", ctypes.c_uint64)]

    class PathRule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("access", ctypes.c_uint64), ("fd", ctypes.c_int32)]

    class NetRule(ctypes.Structure):
        _fields_ = [("access", ctypes.c_uint64), ("port", ctypes.c_uint64)]

    rules = checked(lib.syscall(444, ctypes.byref(Attr(65535, 3)), 16, 0))
    for path, access in [(root, 65535), ("/usr", 13), ("/etc", 12),
                         ("/dev", 12), ("/dev/null", 6), (binary, 5),
                         ("/sys", 12), ("/proc/sys", 12), ("/proc/self", 12),
                         ("/proc/stat", 4)]:
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        checked(lib.syscall(445, rules, 1, ctypes.byref(PathRule(access, fd)), 0))
        os.close(fd)
    checked(lib.syscall(445, rules, 2, ctypes.byref(NetRule(1, port)), 0))
    checked(lib.prctl(38, 1, 0, 0, 0))
    checked(lib.syscall(446, rules, 0))
    os.close(rules)


class HostContract(unittest.TestCase):
    def test_real_compaction_without_provider(self):
        binary = shutil.which("opencode")
        if not binary or sys.platform != "linux":
            self.skipTest("requires installed OpenCode 2.4.4 and Linux")
        version = subprocess.run([binary, "--version"], capture_output=True, text=True, check=True).stdout.strip()
        if version != "opencode v2.4.4":
            self.skipTest(f"pinned contract requires 2.4.4, found {version}")
        abi = ctypes.CDLL(None).syscall(444, 0, 0, 1)
        if abi < 5:
            self.skipTest("requires Landlock ABI >= 5; no unsandboxed fallback")
        scratch = "/tmp/opencode" if Path("/tmp/opencode").is_dir() else None
        with tempfile.TemporaryDirectory(prefix="framework-host-", dir=scratch) as tmp:
            root = Path(tmp)
            project = root / "project"
            project.mkdir()
            for name in ["home", "config", "data", "state", "cache", "run", "tmp"]:
                (root / name).mkdir()
            subprocess.run([sys.executable, str(REPO / "init_agent.py"), "--name", "t",
                            "--description", "d", "--harness", "opencode", "-y"],
                           cwd=project, check=True, capture_output=True)
            # Only the wrapper loads; it calls the emitted framework on the real context.
            shutil.move(project / ".opencode/plugins/llm-agent.js", project / "framework.mjs")
            (project / ".opencode/plugins/offline-contract.js").write_text(FIXTURE)
            config = {"model": "fixture/offline", "providers": {"fixture": {
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {"baseURL": "http://127.0.0.1:1/v1"},
                "models": {"offline": {"limit": {"context": 300000, "output": 32000}}}}},
                "compaction": {"auto": False, "background": False, "keep": {"tokens": 0}},
                "permissions": [{"action": "*", "resource": "*", "effect": "deny"}]}
            (project / ".opencode/opencode.json").write_text(json.dumps(config))
            env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": str(root / "home"),
                   "TMPDIR": str(root / "tmp"), "OPENCODE_DISABLE_AUTOUPDATE": "1",
                   "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_SERVER_PASSWORD": "offline-fixture"}
            for key, name in [("CONFIG", "config"), ("DATA", "data"), ("STATE", "state"),
                              ("CACHE", "cache"), ("RUNTIME", "run")]:
                env["XDG_RUNTIME_DIR" if key == "RUNTIME" else f"XDG_{key}_HOME"] = str(root / name)
            with socket.socket() as reservation:
                reservation.bind(("127.0.0.1", 0))
                port = reservation.getsockname()[1]
            errors = root / "server.err"
            with errors.open("w") as stderr:
                launcher = ("import os, runpy, sys; "
                            "runpy.run_path(sys.argv[1])['restrict'](sys.argv[2], sys.argv[3], int(sys.argv[4])); "
                            "os.execv(sys.argv[3], [sys.argv[3], 'serve', '--hostname', '127.0.0.1', '--port', sys.argv[4]])")
                server = subprocess.Popen([sys.executable, "-c", launcher, str(Path(__file__).resolve()), str(root), binary, str(port)],
                    cwd=project, env=env, stdout=subprocess.PIPE, stderr=stderr, text=True)
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(server.stdout, selectors.EVENT_READ)
                        self.assertTrue(selector.select(30), "private server startup timed out")
                    line = server.stdout.readline()
                    self.assertIn(f"http://127.0.0.1:{port}", line, errors.read_text())
                    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                    auth = "Basic " + base64.b64encode(b"opencode:offline-fixture").decode()

                    def api(path, data=None):
                        request = urllib.request.Request(f"http://127.0.0.1:{port}" + path,
                            data=None if data is None else json.dumps(data).encode(),
                            headers={"Authorization": auth, "Content-Type": "application/json"})
                        with opener.open(request, timeout=30) as response:
                            if response.status == 204:
                                return None
                            value = json.load(response)
                            return value.get("data", value) if isinstance(value, dict) else value

                    carrier = api("/api/session", {"model": MODEL})
                    self.assertEqual(api("/api/location")["directory"], str(project))
                    self.assertEqual(api("/api/info")["version"], "2.4.4")
                    info = dict(carrier, id="ses_offline_fixture", slug="offline-fixture")
                    messages = [{"type": "user", "id": "msg_fixture_user", "text": "Current fixture work",
                                 "time": {"created": 1000}},
                                {"type": "assistant", "id": "msg_fixture_assistant", "agent": "build",
                                 "model": MODEL, "content": [{"type": "text", "text": "Fixture progress"}],
                                 "tokens": {"input": 150001, "output": 1, "reasoning": 0,
                                            "cache": {"read": 0, "write": 0}},
                                 "time": {"created": 1001, "completed": 1002}}]
                    target = api("/api/experimental/session/import", {"info": info, "messages": messages,
                                  "location": {"directory": str(project)}})
                    sid = target["id"]
                    for mode in ["idle", "manual", "invalid"]:
                        if mode == "manual":
                            # Reload before a real Nothing-to-compact failure; the recovery
                            # entry must still exist after history was compacted and reloaded.
                            api("/api/location/reload", {})
                            self.assertTrue((project / "unloaded").exists(), errors.read_text())
                        if mode == "invalid":
                            info["id"] = "ses_offline_invalid"
                            messages = json.loads(json.dumps(messages))
                            for message in messages:
                                message["id"] += "_invalid"
                            target = api("/api/experimental/session/import", {"info": info, "messages": messages,
                                          "location": {"directory": str(project)}})
                            sid = target["id"]
                        control = {"mode": mode, "sessionID": sid, "id": "msg_offline_" + mode,
                                   "seed": mode == "invalid"}
                        (project / "control.json").write_text(json.dumps(control))
                        api(f"/api/session/{carrier['id']}/command", {"name": "offline-verify", "text": ""})
                        result = json.loads((project / "result.json").read_text())
                        self.assertEqual(result["event"]["type"],
                            "session.compaction.failed" if mode == "manual" else "session.compaction.ended", (mode, result["event"]))
                        self.assertEqual(result["event"]["data"]["reason"], "manual")
                        self.assertIsInstance(result["event"]["created"], (int, float))
                        checkpoint = next(m for m in reversed(result["messages"]) if m["type"] == "compaction")
                        self.assertEqual(checkpoint["status"], "failed" if mode == "manual" else "completed")
                        if mode != "manual":
                            self.assertEqual(checkpoint["summary"], result["event"]["data"]["text"])
                        else:
                            self.assertEqual(result["event"]["data"]["error"]["type"], "compaction.unavailable")
                        self.assertIn({"key": "llm-agent-recovery", "value":
                            f"- Full history (read-only, large; search it, never read it whole): `opencode session export {sid} | grep -n -i <term>`"}, result["entries"])
                        if mode != "idle":
                            self.assertEqual(result["admitted"]["id"], control["id"])
                    events = [json.loads(line) for line in (project / "events.jsonl").read_text().splitlines()]
                    self.assertFalse(any(x["kind"].startswith("forbidden-") for x in events))
                    starts = [x["event"] for x in events if x["kind"] == "event" and x["event"]["type"].endswith(".started")]
                    self.assertEqual(len(starts), 3)
                    self.assertEqual(starts[1]["data"]["inputID"], "msg_offline_manual")
                    hooks = [x for x in events if x["kind"] == "hook"]
                    self.assertEqual(len(hooks), 2)
                    self.assertTrue(any("<context key=\"llm-agent-recovery\">" in str(part) for part in hooks[1]["system"]))
                    logs = [json.loads(line) for line in (project / ".ai/.git/llm-agent-compaction.jsonl").read_text().splitlines()]
                    ended = [x for x in logs if x["event"] == "ended"]
                    self.assertEqual(len(ended), 2)
                    self.assertEqual(ended[0]["source"], "framework")
                    self.assertTrue(all(ended[0]["validation"][key] for key in
                        ("recovery", "goal", "workState", "active", "nextMove")))
                    self.assertTrue(ended[1]["validation"]["goal"])
                    self.assertFalse(any(ended[1]["validation"][key] for key in
                        ("recovery", "workState", "active", "nextMove")))
                    self.assertEqual(len([x for x in logs if x["event"] == "failed"]), 1)
                    self.assertEqual(subprocess.run(["git", "-C", str(project / ".ai"), "status", "--porcelain"],
                        capture_output=True, text=True, check=True).stdout, "")
                    # Reload exercises real adapter cleanup, not a simulated AbortSignal.
                    api("/api/location/reload", {})
                    self.assertTrue((project / "unloaded").exists(), errors.read_text())
                    self.assertFalse(any(x["event"] == "event_stream_failed" for x in logs))
                    print("ok: actual 2.4.4 adapter, two completed compactions and one failure, event/inputID correlation, persisted recovery, validation and cleanup; no primary or HTTP dispatch; outbound TCP denied")
                finally:
                    server.terminate()
                    try:
                        server.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=10)
                    server.stdout.close()


if __name__ == "__main__":
    unittest.main()
