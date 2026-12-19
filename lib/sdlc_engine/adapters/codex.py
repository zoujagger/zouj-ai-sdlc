"""The OpenAI Codex adapter (0039): Codex hook JSON on stdin → the calls Claude Code's hooks would judge → exit 0
(allow) or 2 (block, the message on stderr).

Run by `.codex/sdlc-hook.sh` (`sdlc bind codex`) as `python3 -I -m sdlc_engine.adapters.codex <event>`, for
`pre-tool-use`, `user-prompt-submit` and `stop`. It decides nothing itself: each Codex tool call is translated into the
payload Claude Code would send (a `Bash` command, a `Write` per file an `apply_patch` changes) and judged by the same
code Claude Code's hooks run, in their order: the governance core (`claude_code.to_call`, `core.port.decide`) for
guard-bash, guard-deploy, guard-files and guard-tests, then the gate guard (`cli_hooks.dispatch`, as `sdlc hook
pre-bash|pre-edit` runs it). The first block is the answer. Rule ids, messages and procedures are the engine's own.

Codex has no `CLAUDE_PROJECT_DIR`: the project root is the git work tree's top found from the payload's `cwd`, and it
is set in this process's environment for the code that reads it. Every failure of a `pre-tool-use` call blocks
(spec R-7); a prompt or a stop never fails closed on an error of the adapter's own (R-6, R-7).
"""

import io
import json
import os
import shlex
import sys
import tempfile
from pathlib import Path

from ..core import port
from ..core.model import Decision
from . import claude_code as cc

HOOKS = {"pre-tool-use": "zouj-ai-sdlc", "user-prompt-submit": "prompt", "stop": "stop-verify"}
# Codex waits for a PreToolUse hook's result before it runs the tool, and blocks it on exit 2 (its documentation).
# Prompt submission and end of turn aren't guards: they follow claude_code.py's prompt and stop-verify semantics.
CAPABILITIES = {"pre-tool-use": "blocking"}
HOOK = HOOKS["pre-tool-use"]
SHELL_TOOLS = ("Bash", "shell", "local_shell", "exec_command")
SHELLS = ("sh", "bash", "zsh")


class PayloadError(ValueError):
    """A Codex payload whose shape the adapter can't read (G-FAIL-02)."""


class Blocked(Exception):
    """A decision reached while translating: carries the block's (status, message)."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


def _unreadable(e):
    return Decision.block(
        "G-FAIL-02",
        HOOK,
        f"the Codex hook input can't be read ({e}), so the guardrail cannot inspect this call.",
        "tell the human; check that the hook input is the documented Codex JSON (`.codex/hooks.json` runs "
        "`.codex/sdlc-hook.sh <event>`).",
    )


def _refused(reason, procedure):
    return Decision.block("G-FAIL-05", HOOK, reason, procedure)


def shell_command(command):
    """The shell text of a Codex command: a string as is; `[sh|bash|zsh, -c|-lc, script]` as the script; any other
    list of strings joined with shell quoting (spec R-3)."""
    if isinstance(command, str):
        return command
    if not isinstance(command, list) or not command or not all(isinstance(w, str) for w in command):
        raise PayloadError(f"tool_input.command is a {type(command).__name__}, not a string or a list of strings")
    if len(command) == 3 and os.path.basename(command[0]) in SHELLS and command[1] in ("-c", "-lc"):
        return command[2]
    return shlex.join(command)


def _string(data, key, where="the payload"):
    v = data.get(key)
    if not isinstance(v, str):
        raise PayloadError(f"{key} in {where} is a {type(v).__name__}, not a string")
    return v


def _root(cwd):
    from ..machine import project_root

    return str(project_root(cwd))


def _env(root, cwd):
    """The environment Claude Code's hooks read, for the Codex session: the project root as CLAUDE_PROJECT_DIR, the
    call's directory as PWD."""
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = root
    env["PWD"] = cwd
    return env


def _shell_call(data):
    """(command, cwd) of a Codex shell call: `workdir` (or `cwd`) in tool_input is a cd from the payload's cwd."""
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
    command = shell_command(ti.get("command"))
    cwd = data["cwd"]
    for key in ("workdir", "cwd"):
        if key in ti:
            workdir = _string(ti, key, "tool_input")
            cwd = os.path.normpath(os.path.join(cwd, workdir))
            break
    return command, cwd


def to_call(name, data, raw, env):
    """The core ToolCall for Claude Code guard `name` (a key of claude_code.HOOKS: `bash` or `deploy` for a shell
    call) from a Codex payload: the call Claude Code's guard reads, with the project root found from `cwd`."""
    command, cwd = _shell_call(data)
    claude = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
    env = dict(env)
    env.setdefault("CLAUDE_PROJECT_DIR", cwd)
    env["PWD"] = cwd
    return cc.to_call(name, claude, json.dumps(claude), env)


def _core(guard, claude, env):
    """Claude Code's adapter's decision for guard `guard` on the Claude-shaped payload (claude_code.main's steps)."""
    hook = cc.HOOKS[guard]
    try:
        try:
            call = cc.to_call(guard, claude, json.dumps(claude), env)
        except cc.PayloadError as e:
            return cc._unreadable(hook, e)
        raw_tool = cc._subst(cc._jq(claude.get("tool_name")))
        return port.decide(call, rules={} if not cc._known_tool(guard, raw_tool) else None)
    except Exception as e:  # noqa: BLE001 - anything outside decide() fails closed, as in claude_code.main
        return port.internal(e, hook)


def _gate(event, claude, root):
    """`sdlc hook pre-bash|pre-edit` on the Claude-shaped payload, run in-process through cli_hooks.dispatch (its
    backstop, crash handling and messages included), as engine.sh runs it: pre-edit only in an initialized repo.
    Returns (status, message)."""
    from .. import cli, cli_hooks

    if event != "pre-bash" and not cli.initialized(Path(root)):
        return 0, ""
    saved = sys.stdin, sys.stdout, sys.stderr
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="surrogateescape") as err:
        try:
            sys.stdin, sys.stdout, sys.stderr = io.StringIO(json.dumps(claude)), io.StringIO(), err
            status = cli_hooks.dispatch(event)
        finally:
            sys.stdin, sys.stdout, sys.stderr = saved
        err.seek(0)
        message = err.read()
    if status not in (0, 2):  # engine.sh: any other status of a pre-* event is a closed block
        return 2, (
            f"BLOCKED [G-FAIL-04] by zouj-ai-sdlc: the state engine failed to run (exit {status}), so the guard "
            "fails closed.\nProcedure: tell the human. They can fix the engine (python3 >= 3.9 required) or unbind "
            "Codex's hooks. (details: `sdlc why G-FAIL-04`)\n"
        )
    return status, message


def _judge_shell(command, cwd, root):
    """A shell command as Claude Code's Bash hooks judge it: guard-bash, guard-deploy, then the gate guard."""
    claude = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd, "hook_event_name": "PreToolUse"}
    env = _env(root, cwd)
    for guard in ("bash", "deploy"):
        d = _core(guard, claude, env)
        if not d.allowed:
            raise Blocked(d.message())
    status, message = _gate("pre-bash", claude, root)
    if status:
        raise Blocked(message)














def _pre_tool_use(data):
    tool = _string(data, "tool_name")
    if tool in SHELL_TOOLS:
        command, cwd = _shell_call(data)
        _judge_shell(command, cwd, _root(data["cwd"]))
        return
    raise Blocked(_refused(
        f"the Codex tool '{tool}' isn't one the guards can judge, so it fails closed.",
        "tell the human; `.codex/hooks.json` sends only shell, apply_patch and MCP tools to the guards.",
    ).message())


def _read():
    stream = getattr(sys.stdin, "buffer", None)
    return stream.read().decode("utf-8", "surrogateescape") if stream is not None else sys.stdin.read()


def _parse(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as e:
        raise PayloadError(f"not JSON: {e}") from None
    if not isinstance(data, dict):
        raise PayloadError(f"expected a JSON object, got {type(data).__name__}")
    return data


def _guard_main():
    try:
        try:
            data = _parse(_read())
            cwd = _string(data, "cwd")
            if not os.path.isabs(cwd):
                raise PayloadError("cwd is not an absolute path")
            os.chdir(cwd)
            _pre_tool_use(data)
        except PayloadError as e:
            return cc.encode_decision(_unreadable(e))
    except Blocked as b:
        return 2, b.message
    except Exception as e:  # noqa: BLE001 - anything else fails closed
        return cc.encode_decision(port.internal(e, HOOK))
    return 0, ""






def main(argv):
    event = argv[0] if argv else ""
    if event == "pre-tool-use":
        from . import blocking_capable

        if not blocking_capable(CAPABILITIES, event):  # never false as declared; kept as claude_code.main does
            status, message = cc.encode_decision(_refused(
                f"the Codex event '{event}' does not declare native synchronous blocking, so the guard fails closed.",
                "tell the human; use an event whose harness can apply a block before the requested tool runs."))
        else:
            status, message = _guard_main()
    else:
        status, message = cc.encode_decision(_unreadable(f"unknown event {event!r}"))
    if message:
        cc._emit(message if message.endswith("\n") else message + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
