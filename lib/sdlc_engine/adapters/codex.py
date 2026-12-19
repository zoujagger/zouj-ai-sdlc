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
import re
import shlex
import sys
import tempfile
import time
from pathlib import Path

from ..core import port
from ..core.model import Decision
from . import claude_code as cc
from .codex_patch import PatchError, apply_hunks, parse

HOOKS = {"pre-tool-use": "zouj-ai-sdlc", "user-prompt-submit": "prompt", "stop": "stop-verify"}
# Codex waits for a PreToolUse hook's result before it runs the tool, and blocks it on exit 2 (its documentation).
# Prompt submission and end of turn aren't guards: they follow claude_code.py's prompt and stop-verify semantics.
CAPABILITIES = {"pre-tool-use": "blocking"}
HOOK = HOOKS["pre-tool-use"]
SHELL_TOOLS = ("Bash", "shell", "local_shell", "exec_command")
PATCH_TOOLS = ("apply_patch", "Edit", "Write")  # Codex matches apply_patch as any of the three
SHELLS = ("sh", "bash", "zsh")
MAX_FILE = 16 << 20  # bytes of a file an Update reads, to compute its new text
DEADLINE_SECONDS = 25  # per pre-tool-use call, well within Codex's 60 s hook timeout (round 1, R1-5)
_AP = r"(?:apply_patch|applypatch)"
# The shell forms read as a patch (R-3; round 1, R1-1, R1-2): `apply_patch` alone with a heredoc, or with one quoted
# argument, nothing before or after. bash expands an unquoted heredoc and a double-quoted argument, so those are read
# only when they hold none of `$`, a backquote or a backslash.
_HEREDOC_RE = re.compile(rf"\A\s*{_AP}[ \t]+<<[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*\n(.*?\n)?\2[ \t]*\n?\s*\Z",
                         re.S)
_SINGLE_RE = re.compile(rf"\A\s*{_AP}[ \t]+'([^']*)'[ \t]*\n?\s*\Z")
_DOUBLE_RE = re.compile(rf"\A\s*{_AP}[ \t]+\"([^\"]*)\"[ \t]*\n?\s*\Z")
_EXPANDS_RE = re.compile(r"[$`\\]")
# Any other mention of apply_patch, read with the shell's quotes and backslashes removed, is refused, except in a
# search that can't run it: one grep, rg or git grep/log with no operator, substitution, redirect or `--pre`.
_AP_NAME_RE = re.compile(r"apply_?patch")
_SEARCH_RE = re.compile(r"\A\s*(?:e?grep|fgrep|rg|echo|printf|git[ \t]+(?:grep|log))[ \t]")
_SHELL_META_RE = re.compile(r"[;&|<>()`$\n\\{}]|--pre\b")
# core.worktree moves the top level `git rev-parse --show-toplevel` prints, which the hooks run their launcher from
# (round 1, R1-4): no command may name it, in any spelling the shell reads as that key.
_WORKTREE_RE = re.compile(r"core\.worktree", re.I)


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


_deadline = [None]


def _check_deadline():
    """Block when the call has run DEADLINE_SECONDS (round 1, R1-5); read before each judgment and in hunk seeks."""
    if _deadline[0] is not None and time.monotonic() > _deadline[0]:
        raise PatchError("G-FAIL-03", f"the call ran past its {DEADLINE_SECONDS} s deadline")


def _unquoted(command):
    """The command as the shell joins its words: quotes and backslashes removed (enough to find a name)."""
    return command.replace("'", "").replace('"', "").replace("\\", "")


def _protect_engine(root):
    """Writes to the engine the hooks run, and to the import directory it lives in, are what runs at the next
    approval (round 1, R1-9): when that directory isn't project code, it joins PATH for this call, so the guards'
    toolchain rule (G-TOOL-04) covers it as it covers a user-writable PATH directory."""
    lib = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
    real_root = os.path.realpath(root)
    if lib == real_root or lib.startswith(real_root + os.sep):
        return
    path = os.environ.get("PATH", "")
    if lib not in path.split(os.pathsep):
        os.environ["PATH"] = lib + (os.pathsep + path if path else "")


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
            cwd = os.path.realpath(os.path.join(cwd, workdir))  # a chdir: the kernel follows links (R1-3)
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


def _judge_write(path, content, cwd, root):
    """A file write as Claude Code's Write hooks judge it: guard-files, guard-tests, then the gate's pre-edit."""
    claude = {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}, "cwd": cwd,
              "hook_event_name": "PreToolUse"}
    env = _env(root, cwd)
    for guard in ("files", "tests"):
        d = _core(guard, claude, env)
        if not d.allowed:
            raise Blocked(d.message())
    status, message = _gate("pre-edit", claude, root)
    if status:
        raise Blocked(message)


def _patch_refused(rule, reason):
    bound = rule == "G-FAIL-03"
    return Decision.block(
        rule,
        HOOK,
        f"the apply_patch can't be judged ({reason}), so it fails closed.",
        "split the patch (1 MiB of patch, 16 MiB per updated file, paths under 4,096 bytes)." if bound else
        "write a well-formed patch (*** Begin Patch … *** End Patch) whose hunks match the current files, or "
        "make the change another way.",
    ).message()


def _read_file(path, name):
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            raise PatchError("G-FAIL-02", f"'{name}' to update or delete isn't an existing regular file")
        if os.path.getsize(path) > MAX_FILE:
            raise PatchError("G-FAIL-03", f"'{name}' is over 16 MiB")
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "surrogateescape")
    except OSError as e:
        raise PatchError("G-FAIL-02", f"'{name}' can't be read: {e.strerror}") from None


def _judge_patch(text, cwd, root):
    """Every operation of a Codex patch, judged in order (spec R-4): Add and Update as a Write of the file's whole new
    text, Move as a Write of the destination and an `rm` of the source, Delete as an `rm`. The whole patch is read
    first: a patch that can't be read or applied blocks before anything is judged."""
    calls = []
    try:
        for op in parse(text):
            _check_deadline()
            path = os.path.join(cwd, op.path)
            if op.kind == "add":
                if os.path.lexists(path):
                    raise PatchError("G-FAIL-02", f"'{op.path}' to add exists already")
                calls.append(("write", path, op.content))
            elif op.kind == "delete":
                _read_file(path, op.path)
                calls.append(("rm", op.path, None))
            else:
                new = apply_hunks(_read_file(path, op.path), op.hunks, op.path, _check_deadline)
                if op.move_to is not None:
                    calls.append(("write", os.path.join(cwd, op.move_to), new))
                    calls.append(("rm", op.path, None))
                else:
                    calls.append(("write", path, new))
    except PatchError as e:
        raise Blocked(_patch_refused(e.rule, e.reason)) from None
    for kind, path, content in calls:
        try:
            _check_deadline()
        except PatchError as e:
            raise Blocked(_patch_refused(e.rule, e.reason)) from None
        if kind == "write":
            _judge_write(path, content, cwd, root)
        else:
            _judge_shell("rm -- " + shlex.quote(path), cwd, root)


def _shell_patch(command):
    """The patch text of a shell `apply_patch` (a heredoc, or one argument), None when the command runs no
    apply_patch, else a block: an apply_patch the adapter can't read (spec R-3; round 1, R1-1, R1-2)."""
    if not _AP_NAME_RE.search(_unquoted(command)):
        return None
    m = _HEREDOC_RE.match(command)
    if m and (m.group(1) or not _EXPANDS_RE.search(m.group(3) or "")):
        return m.group(3) or ""
    m = _SINGLE_RE.match(command)
    if m:
        return m.group(1)
    m = _DOUBLE_RE.match(command)
    if m and not _EXPANDS_RE.search(m.group(1)):
        return m.group(1)
    if _SEARCH_RE.match(command) and not _SHELL_META_RE.search(command):
        return None
    raise Blocked(_refused(
        "the command runs or names apply_patch in a form the guard can't read, so it fails closed.",
        "run apply_patch alone, as `apply_patch <<'EOF'` … `EOF` or with the patch as its one single-quoted "
        "argument, or use the apply_patch tool.",
    ).message())


def _patch_text(data):
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
    for key in ("command", "input"):
        if key in ti:
            return _string(ti, key, "tool_input")
    raise PayloadError("tool_input has no patch text (command or input)")


def _pre_tool_use(data):
    tool = _string(data, "tool_name")
    if tool in SHELL_TOOLS:
        command, cwd = _shell_call(data)
        root = _root(data["cwd"])
        _protect_engine(root)
        if _WORKTREE_RE.search(_unquoted(command)):
            raise Blocked(_refused(
                "the command names core.worktree, which would move the work tree the Codex hooks run their launcher "
                "from, so it is refused.",
                "leave core.worktree to the human; run git from the work tree it belongs to.",
            ).message())
        _judge_shell(command, cwd, root)
        argv = data["tool_input"].get("command")
        if isinstance(argv, list) and len(argv) == 2 and os.path.basename(argv[0]) in ("apply_patch", "applypatch"):
            text = argv[1]  # no shell reads an argv command: the patch is the argument as given
        else:
            text = _shell_patch(command)
        if text is not None:
            _judge_patch(text, cwd, root)
        return
    if tool in PATCH_TOOLS:
        text = _patch_text(data)
        root = _root(data["cwd"])
        _protect_engine(root)
        _judge_patch(text, data["cwd"], root)
        return
    if tool.startswith("mcp__"):  # Claude Code's `mcp__.*deploy.*` matcher runs guard-deploy; its rule allows the rest
        root = _root(data["cwd"])
        claude = {"tool_name": tool, "tool_input": data.get("tool_input"), "cwd": data["cwd"],
                  "hook_event_name": "PreToolUse"}
        d = _core("deploy", claude, _env(root, data["cwd"]))
        if not d.allowed:
            raise Blocked(d.message())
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
            _deadline[0] = time.monotonic() + DEADLINE_SECONDS
            _pre_tool_use(data)
        except PayloadError as e:
            return cc.encode_decision(_unreadable(e))
    except Blocked as b:
        return 2, b.message
    except Exception as e:  # noqa: BLE001 - anything else fails closed
        return cc.encode_decision(port.internal(e, HOOK))
    return 0, ""


def _prompt_main():
    """(stdout, stderr) of user-prompt-submit: an `Intent|Spec|Plan Approved [NNNN]` typed as the whole prompt is
    approved by cli_hooks.hook_prompt's approval branch (approvals.approve, via="prompt"); its message is shown to the
    human as systemMessage too. `/zouj-ai-sdlc:setup` and every other prompt pass untouched, as does an error: it
    approves nothing and never blocks the prompt (spec R-6, R-7)."""
    try:
        from .. import cli, cli_hooks

        data = _parse(_read())
        prompt = data.get("prompt")
        if not isinstance(prompt, str) or not cli.APPROVE_RE.match(prompt):
            return "", ""
        cwd = _string(data, "cwd")
        if not os.path.isabs(cwd) or not os.path.isdir(cwd):
            raise PayloadError(f"cwd {cwd!r} is not an existing absolute directory")
        root = _root(cwd)
        os.environ["CLAUDE_PROJECT_DIR"] = root
        os.chdir(root)
        saved = sys.stdout
        try:
            sys.stdout = io.StringIO()
            cli_hooks.hook_prompt({"prompt": prompt, "cwd": cwd})
            out = sys.stdout.getvalue()
        finally:
            sys.stdout = saved
        if not out.strip():
            return "", ""
        response = json.loads(out)
        response["systemMessage"] = response["hookSpecificOutput"]["additionalContext"]
        return json.dumps(response), ""
    except Exception as e:  # noqa: BLE001 - an approval that fails approves nothing; the prompt goes on
        return "", f"zouj-ai-sdlc user-prompt-submit hook error: {e}; nothing was approved.\n"


def _stop_main():
    """(status, message) of stop: stop-verify as Claude Code runs it (claude_code._inner_main), from the project root
    found from the payload's cwd. A second consecutive stop (`stop_hook_active`) passes before anything else."""
    try:
        raw = _read()
        if cc._second_stop(raw):
            return 0, ""
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = None
        cwd = data.get("cwd") if isinstance(data, dict) else None
        if isinstance(cwd, str) and os.path.isabs(cwd):
            os.chdir(_root(cwd))
        return cc._inner("stop-verify", os.environ)
    except Exception as e:  # noqa: BLE001 - a crash blocks once, with the reason
        return 2, cc._inner_failed(e, "stop-verify").message()


def main(argv):
    event = argv[0] if argv else ""
    if event == "user-prompt-submit":
        out, err = _prompt_main()
        if out:
            print(out)
        if err:
            cc._emit(err)
        return 0
    if event == "stop":
        status, message = _stop_main()
        cc._emit_bytes(message)
        return status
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
