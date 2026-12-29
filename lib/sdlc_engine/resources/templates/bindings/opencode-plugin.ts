// zouj-ai-sdlc's OpenCode plugin, written by `sdlc bind opencode` for this machine (human-owned, git-ignored: change it
// with `sdlc repair` in your own terminal). It relays every tool call to .opencode/sdlc-hook.sh, naming the engine both
// record, and refuses it unless the engine allows it: a block, a crash or no answer within 25 s refuses it. Before a
// session goes idle it starts `make check` and logs the result, never blocking. Written for OpenCode v2.6.6's plugin API,
// as plain JavaScript. If OpenCode can't load it, the guards are off: check OpenCode's log after an upgrade.
// sdlc-launcher: 1
const ENGINE = Object.freeze({ py: {{sdlc:engine-python-json}}, lib: {{sdlc:engine-dir-json}}, version: {{sdlc:engine-version-json}} })
import { spawn } from "node:child_process"

const TOOL_LIMIT_MS = 25000
const IDLE_LIMIT_MS = 600000
const FIX = "Procedure: tell the human; they run sdlc repair in their own terminal."
const WARNINGS = /^zouj-ai-sdlc: warning:.*\n?/gm

// A test may only lower the limit, never raise it.
function limit(ms) {
  const lowered = Number(process.env.SDLC_OPENCODE_LIMIT_MS)
  return lowered > 0 && lowered < ms ? lowered : ms
}

function blocked(reason) {
  return new Error("BLOCKED [G-FAIL-04] by sdlc-zouj: " + reason + ", so the call is blocked.\n" + FIX)
}

// Runs the launcher once: resolves to { status, out, err, why }, status null when it didn't exit on its own.
function run(project, event, payload, ms) {
  return new Promise((resolve) => {
    let [out, err] = ["", ""]
    let [done, timer] = [false, null]
    const finish = (status, why) => {
      if (done) return
      done = true
      clearTimeout(timer)
      if (status === 0) err = err.replace(WARNINGS, (l) => (console.warn(l.trimEnd()), ""))
      resolve({ status, out, err, why })
    }
    let child
    // a tool call's launcher gets its own process group, so a timeout ends the engine it started too; idle's stays in
    // OpenCode's, so a Ctrl-C that ends OpenCode ends its `make check`
    const opts = { cwd: project, detached: event !== "idle" }
    try {
      const launcher = [project + "/.opencode/sdlc-hook.sh", event, "--engine", ENGINE.py, ENGINE.lib, ENGINE.version]
      child = spawn("/bin/sh", launcher, opts)
    } catch (e) {
      finish(null, "the launcher could not start (" + String(e) + ")")
      return
    }
    timer = setTimeout(() => {
      try {
        if (!opts.detached) throw new Error("no group")
        process.kill(-child.pid, "SIGKILL")
      } catch (e) {
        try {
          child.kill("SIGKILL")
        } catch (e2) {}
      }
      finish(null, "the engine gave no answer within " + ms / 1000 + " s")
    }, ms)
    child.stdout.on("data", (d) => (out += d))
    child.stderr.on("data", (d) => (err += d))
    child.on("error", (e) => finish(null, "the launcher could not start (" + e.message + ")"))
    child.on("close", (code, sig) => finish(sig ? null : code, sig ? "the launcher was ended by " + sig : null))
    child.stdin.on("error", () => {})
    child.stdin.end(JSON.stringify(payload))
  })
}

async function judge(ctx, event) {
  let project
  let payload
  try {
    project = ctx.location.project.directory
    payload = {
      v: 1,
      event: "tool",
      tool: event.tool,
      input: event.input,
      codemode: event.codemode === true,
      sessionID: String(event.sessionID),
      agent: String(event.agent),
      cwd: ctx.location.directory,
    }
    payload = JSON.parse(JSON.stringify(payload))
  } catch (e) {
    throw blocked("the call could not be read (" + String(e) + ")")
  }
  const r = await run(project, "tool", payload, limit(TOOL_LIMIT_MS))
  if (r.status === 0) return
  // Only the engine's own refusal is passed on: /bin/sh also exits 2 for a missing launcher.
  if (r.status === 2 && r.err.startsWith("BLOCKED [")) throw new Error(r.err.trim())
  throw blocked(r.why || "the launcher exited with status " + r.status + (r.err ? " (" + r.err.trim() + ")" : ""))
}

let idleRunning = false

function idle(ctx, event) {
  if (idleRunning) return
  idleRunning = true
  let started
  try {
    const payload = { v: 1, event: "idle", sessionID: String(event && event.sessionID), cwd: ctx.location.directory }
    started = run(ctx.location.project.directory, "idle", payload, limit(IDLE_LIMIT_MS))
  } catch (e) {
    started = Promise.resolve({ status: null, out: "", err: "", why: String(e) })
  }
  started
    .then((r) => console.warn("zouj-ai-sdlc idle check: " + (r.out.trim() || r.err.trim() || r.why || "no output")))
    .catch((e) => console.warn("zouj-ai-sdlc idle check failed: " + String(e)))
    .finally(() => (idleRunning = false))
}

export default {
  id: "sdlc-zouj",
  setup: async (ctx) => {
    await ctx.tool.hook("execute.before", (event) => judge(ctx, event))
    await ctx.session.hook("experimental.idle", (event) => {
      idle(ctx, event)
    })
  },
}
