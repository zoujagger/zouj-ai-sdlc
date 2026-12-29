// 0040 S6 (spec R-8, R-16): runs the OpenCode plugin under node with a fake v2.6.6 plugin context and prints what it
// did as JSON. argv: <plugin.mjs> <project> <scenario: setup | tool | idle>. The project's .opencode/sdlc-hook.sh is
// the test's stub launcher.
import { pathToFileURL } from "node:url"

const [pluginPath, project, scenario] = process.argv.slice(2)
const mod = await import(pathToFileURL(pluginPath).href)
const hooks = {}
const ctx = {
  location: { directory: project + "/src", project: { directory: project } },
  tool: { hook: async (name, cb) => { hooks["tool." + name] = cb } },
  session: { hook: async (name, cb) => { hooks["session." + name] = cb } },
}
const warnings = []
console.warn = (m) => warnings.push(String(m))
const result = { id: mod.default.id }
const setup = mod.default.setup(ctx)
result.setupIsPromise = setup instanceof Promise
await setup
result.hooks = Object.keys(hooks).sort()
if (scenario === "tool") {
  const event = { tool: "shell", input: { command: "ls" }, codemode: false, sessionID: "ses_1", agent: "build",
    id: "call_1", messageID: "msg_1" }
  try {
    await hooks["tool.execute.before"](event)
    result.outcome = "allowed"
  } catch (e) {
    result.outcome = "thrown"
    result.message = e instanceof Error ? e.message : String(e)
  }
  result.warnings = warnings
} else if (scenario === "idle") {
  const t0 = Date.now()
  const r = hooks["session.experimental.idle"]({ sessionID: "ses_1" })
  result.returnedUndefined = r === undefined
  result.returnMs = Date.now() - t0
  await new Promise((done) => setTimeout(done, Number(process.env.WAIT_MS || 1500)))
  result.warnings = warnings
}
process.stdout.write(JSON.stringify(result))
process.exit(0)
