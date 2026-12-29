"""The Claude Code adapter (0022 R-2): PreToolUse hook JSON on stdin → ToolCall → core.decide() → exit 0 (allow) or
2 (block, the message on stderr).

Run by hooks/guard-read.sh (`read`: Read, Grep, Glob) and hooks/guard-files.sh (`files`: Edit, MultiEdit, Write,
NotebookEdit) as `python3 -I`, with the plugin's lib/ first on sys.path; 0023 R-5 adds `bash` (guard-bash), `deploy`
(guard-deploy) and `tests` (guard-tests), mapped as their scripts read the payload with jq, and R-7 the inner-loop hooks
`post-edit-format` and `stop-verify` (exit 0 or 2, decided by inner_loop.py). It imports only the core, inner_loop and
the stdlib: no cli, approvals, lifecycle or setup, so a hook starts fast.
"""

import json
import os
import sys

from .. import engine_roots
from ..core import errors, port
from ..core.model import Decision, PathArg, ToolCall

HOOKS = {
    "read": "guard-read", "files": "guard-files", "bash": "guard-bash", "deploy": "guard-deploy", "tests": "guard-tests",
}  # fmt: skip
# These are Claude Code PreToolUse events: the harness waits for this hook's exit status before running the tool.
CAPABILITIES = {name: "blocking" for name in HOOKS}
TOOL_ACTIONS = {
    "read": {"Read": "read", "Grep": "search", "Glob": "search"},
    "files": {"Edit": "write", "MultiEdit": "write", "Write": "write", "NotebookEdit": "write"},
    "bash": {"Bash": "shell"},
    "deploy": {"Bash": "shell", "mcp__*": "mcp", "Write": "other"},
    "tests": {"Edit": "write", "MultiEdit": "write", "Write": "write", "NotebookEdit": "write"},
}
KNOWN_CLAUDE_TOOLS = frozenset(tool for mapping in TOOL_ACTIONS.values() for tool in mapping if tool != "mcp__*")
INNER = ("post-edit-format", "stop-verify")  # the inner-loop hooks (0023 R-7): lib/sdlc_engine/inner_loop.py
_PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
_SOURCE_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
_MARKER = os.path.join(_SOURCE_ROOT, ".claude-plugin", "plugin.json")  # the marker (0051 S4): a regular file, no link
_CHECKOUT = os.path.isfile(_MARKER) and not os.path.islink(_MARKER)
PLUGIN_ROOT = _SOURCE_ROOT if _CHECKOUT else os.path.join(_PACKAGE_DIR, "resources")


def _text(v):
    """A field as the shell guards' json_get printed it: a string as is, anything else as JSON, missing as ""."""
    if v is None:
        return ""
    return v if isinstance(v, str) else json.dumps(v)


def _jq(v):
    """A field as the shell guards' json_get printed it with jq: a string as is, null and false as "" (jq's `//`),
    anything else as jq's `tojson` (compact, non-ASCII kept)."""
    if v is None or v is False:
        return ""
    return v if isinstance(v, str) else json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def _subst(text):
    """What bash's `$(…)` kept of a printed value: NULs dropped, trailing newlines removed."""
    return text.replace("\x00", "").rstrip("\n")


def _strings(obj):
    """Every string in the decoded payload (keys too)."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def _cwd(env):
    pwd = env.get("PWD", "")
    try:
        if pwd.startswith("/") and os.path.samefile(pwd, "."):
            return pwd  # the logical directory, as bash's $PWD
    except OSError:
        pass
    return os.getcwd()


def _guard_call(name, data, env):
    """(action, paths, content, cwd, tool, scan_root) for guard-bash, guard-deploy or guard-tests (0023 R-5), each
    field as the script's `json_get` read it. A tool_input jq couldn't index (not an object or null) is G-FAIL-02
    wherever the script read a field of it; guard-tests reads it first, lock or not (R-11). `scan_root`: the scan's
    root (guard-bash only, else None)."""
    tool = _subst(_jq(data.get("tool_name")))  # tool=$(json_get tool_name)
    ti = data.get("tool_input")

    def fields():
        if ti is not None and not isinstance(ti, dict):  # main's jq failed on it: G-FAIL-02
            raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
        return ti or {}

    cwd = _cwd(env)
    if name == "bash":  # the command as sent; the rule drops NULs and trailing newlines itself
        command = fields().get("command")
        if command is not None and not isinstance(command, str):  # main's scan crashed on it and blocked (0023 S19)
            raise PayloadError(f"tool_input.command is a {type(command).__name__}, not a string")
        given = _jq(data.get("cwd"))
        scan_root = env.get("CLAUDE_PROJECT_DIR") or given or os.getcwd()  # as main's scan took it, not `$PWD`
        return _mapped_action(name, tool), (), command or "", given or scan_root, tool, scan_root
    if name == "deploy":
        action = _mapped_action(name, tool)
        if action == "shell":
            return "shell", (), _jq(fields().get("command")), cwd, tool, None
        if action == "mcp":
            return "mcp", (), _jq(ti), cwd, tool, None  # the whole tool_input; the rule takes `$(…)` and `tr` itself
        return action, (), "", cwd, tool, None  # main read only tool_name
    ti = fields()
    path = _subst(_jq(ti.get("file_path"))) or _subst(_jq(ti.get("notebook_path")))  # notebook_path: decision 4
    return _mapped_action(name, tool), (PathArg(path, "target"),) if path else (), "", cwd, tool, None


def _mapped_action(name, tool):
    """The canonical action for an explicitly known raw tool, or `other` for an unknown tool."""
    # Preserve the pre-contract adapter behavior for legacy payloads that omit tool_name or send it empty.
    if not tool:
        return {"read": "read", "files": "write", "bash": "shell", "deploy": "other", "tests": "write"}[name]
    action = TOOL_ACTIONS[name].get(tool)
    if action is None and name == "deploy" and tool.startswith("mcp__"):
        action = TOOL_ACTIONS[name]["mcp__*"]
    return action if action is not None else "other"


def _known_tool(name, tool):
    """Whether the raw tool belongs to this event's explicit mapping (including the deploy MCP namespace)."""
    return not tool or tool in TOOL_ACTIONS[name] or (
        name == "deploy" and (tool in KNOWN_CLAUDE_TOOLS or tool.startswith("mcp__"))
    )


def location_warning(root, env):
    """The warning line of a hook that isn't a guard, when the engine or its interpreter is inside `root` (0053
    contract 7), else "". The Codex and OpenCode adapters use it too."""
    err = engine_roots.location_error(root, env.get("HOME", ""), env)
    return port.location_warning(err) if err else ""


def to_call(name, data, raw, env):
    """The ToolCall for guard `name` (a key of HOOKS) from the decoded payload `data`, its raw text and the
    environment. Raises errors.EngineInProject when the engine is inside the project (0053 contract 7)."""
    hook = HOOKS[name]
    root = env.get("CLAUDE_PROJECT_DIR") or _cwd(env)
    home = env.get("HOME", "")
    err = engine_roots.location_error(root, home, env)
    if err:
        raise err
    if name in ("bash", "deploy", "tests"):
        action, args, content, cwd, tool, scan_root = _guard_call(name, data, env)
        return ToolCall(
            action=action, paths=args, content=content, cwd=cwd, project_root=root,
            plugin_root=env.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT, home=home,
            path_dirs=tuple(env.get("PATH", "").split(":")) if env.get("PATH") else (), hook=hook, tool=tool,
            scan_root=scan_root, engine_roots=engine_roots.roots(home),
        )  # fmt: skip
    ti = data.get("tool_input")
    if ti is None:
        ti = {}
    if not isinstance(ti, dict):  # main's jq failed on it: G-FAIL-02 (0022 S13)
        raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
    for key in ("file_path", "notebook_path", "path", "glob", "pattern"):
        if key == "pattern" and _text(data.get("tool_name")) != "Glob":
            continue  # Grep's pattern is a regex, not a path
        if ti.get(key) is not None and not isinstance(ti.get(key), str):
            raise PayloadError(f"tool_input.{key} is a {type(ti.get(key)).__name__}, not a string")
    tool = _text(data.get("tool_name"))
    if name == "read":
        fields = [("file_path", "target"), ("path", "search-root"), ("glob", "glob")]
        if tool == "Glob":
            fields.append(("pattern", "glob"))  # Grep's pattern is a regex, not a path
        args = []
        for key, role in fields:
            given = _text(ti.get(key))  # as the harness sent it (not `raw`, the payload text)
            v = home + given[1:] if given.startswith("~") else given  # bash ${v/#\~/$HOME}
            if v:
                args.append(PathArg(v, role, given))  # the raw form for the scan and ~user (0022 S12)
        action = _mapped_action(name, tool)
        content = ""
    else:
        path = _text(ti.get("file_path")) or _text(ti.get("notebook_path"))  # NotebookEdit's target (0022 S13)
        args = [PathArg(path, "target")] if path else []
        action = _mapped_action(name, tool)
        content = raw + "\n" + "\n".join(_strings(data))  # the raw payload and every decoded string
    return ToolCall(
        action=action,
        paths=tuple(args),
        content=content,
        cwd=_cwd(env),
        project_root=root,
        plugin_root=env.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT,
        home=home,
        path_dirs=tuple(env.get("PATH", "").split(":")) if env.get("PATH") else (),
        hook=hook,
        tool=tool,
        engine_roots=engine_roots.roots(home),
    )


class PayloadError(ValueError):
    """A hook payload whose shape the guard can't read (G-FAIL-02)."""


def _emit(text):
    try:
        sys.stderr.write(text)
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        pass  # a closed stderr can't turn a block into an allow: the exit status still says 2


def encode_decision(decision):
    """The Claude Code PreToolUse wire result: allow is status 0/no message; block is status 2/message on stderr."""
    return (0, "") if decision.allowed else (2, decision.message())


def _unreadable(hook, e):
    return Decision.block(
        "G-FAIL-02",
        hook,
        f"the hook input isn't a valid JSON object ({e}), so the guardrail cannot inspect this call.",
        "tell the human; check that the hook input is valid JSON.",
    )


def _second_stop(raw):
    """stop-verify's `[[ "$(json_get stop_hook_active)" == "true" ]]`: true or "true" in a JSON object; anything
    unreadable is no payload (json_get's errors were ignored there)."""
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return isinstance(data, dict) and _subst(_jq(data.get("stop_hook_active"))) == "true"


def _inner(name, env):
    """(status, message) of the inner-loop hook `name` (0023 R-7), in the current directory: the script has already run
    `cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0`, so a relative value isn't resolved a second time (0023 S17). Dormant
    without `.aiops/`; then stop-verify's SKIP_STOP_VERIFY before the engine (`stop_hook_active` is read by main())."""
    from .. import inner_loop

    root = "."
    if not inner_loop.enabled(root):
        return 0, ""
    profile = inner_loop.hook_profile(env.get("SDLC_HOOK_PROFILE"))
    if name == "post-edit-format":
        return inner_loop.post_edit_format(root, profile)
    if env.get("SKIP_STOP_VERIFY", "0") == "1":
        return 0, ""
    return inner_loop.stop_verify(root, profile, os.path.join(root, inner_loop.LOCK))


def _inner_failed(err, hook):
    """An inner-loop crash: G-FAIL-05 by the hook, worded for a hook (port.internal says "guard")."""
    return Decision.block(
        "G-FAIL-05",
        hook,
        f"the hook failed internally ({type(err).__name__}: {err}), so it fails closed.",
        "tell the human; the plugin or its environment is broken (see the error above).",
    )


def _inner_main(name):
    """stop-verify reads `stop_hook_active` first, before inner_loop is imported or the filesystem is touched, so no
    failure inside the engine can block a second consecutive stop (0023 S17, review round 1 HIGH 2): on `main` a
    second stop exited 0 whether dormant or not. Everything after that is inside one catch: a crash blocks once."""
    try:
        raw = _read_stdin()
        if name == "stop-verify" and _second_stop(raw):
            return 0, ""
        warning = location_warning(os.getcwd(), os.environ)  # the script has already run `cd` to the project
        if warning:
            return 0, warning
        return _inner(name, os.environ)
    except Exception as e:  # noqa: BLE001 - a crash blocks, with the reason, rather than skipping
        return 2, _inner_failed(e, name).message()


def _read_stdin():
    stream = getattr(sys.stdin, "buffer", None)
    return stream.read().decode("utf-8", "surrogateescape") if stream is not None else sys.stdin.read()


def _emit_bytes(text):
    """The inner loop's output as make printed it (undecodable bytes kept)."""
    try:
        stream = getattr(sys.stderr, "buffer", None)
        if stream is None:
            sys.stderr.write(text)
        else:
            stream.write(text.encode("utf-8", "surrogateescape"))
        sys.stderr.flush()
    except (AttributeError, OSError, ValueError):
        pass


def log_decision(actor, start, hook, call, decision, env):
    """Append the decision to the audit log of the repo `start` is in (0048), once it is final and its message printed.
    `call` is None when the payload couldn't be read. Never raises: a guard decides the same without the log."""
    try:
        from .. import audit

        if call is None:
            call = ToolCall("other", (), "", start, start, "", "", (), hook)
        audit.log(actor, start, call, decision, env)
    except Exception:  # noqa: BLE001 - see above
        pass


def main(argv):
    if argv and argv[0] in INNER:  # not guards: no ToolCall, and a payload that isn't JSON is no payload here
        status, message = _inner_main(argv[0])
        _emit_bytes(message)
        return status
    hook = HOOKS.get(argv[0] if argv else "", "zouj-ai-sdlc")
    if argv and argv[0] in HOOKS:
        from . import blocking_capable

        capable = blocking_capable(CAPABILITIES, argv[0])
    else:
        capable = True
    if not capable:
        decision = Decision.block(
            "G-FAIL-05",
            hook,
            f"the harness event '{argv[0]}' does not declare native synchronous blocking, so the guard fails closed.",
            "tell the human; use an event whose harness can apply a block before the requested tool runs.",
        )
        status, message = encode_decision(decision)
        _emit(message)
        return status
    call = data = None
    try:
        raw = sys.stdin.read()
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError(f"expected a JSON object, got {type(data).__name__}")
        except ValueError as e:
            d = _unreadable(hook, e)
        else:
            if argv[0] not in HOOKS:
                raise ValueError(f"unknown guard {argv[0]!r}")
            try:
                call = to_call(argv[0], data, raw, os.environ)
            except PayloadError as e:
                d = _unreadable(hook, e)
            except errors.GuardError as e:  # the engines record unreadable (0052 contract 5), not "failed internally"
                d = port.from_error(e, hook)
            else:
                # The deploy rule intentionally handles known non-deploy tools as `other`; an unrecognized tool
                # instead asks the core to resolve an unmapped action, which is a fail-closed G-FAIL-05.
                raw_tool = _subst(_jq(data.get("tool_name")))
                d = port.decide(call, rules={} if not _known_tool(argv[0], raw_tool) else None)
    except Exception as e:  # noqa: BLE001 - anything outside decide() fails closed too
        d = port.internal(e, hook)
    status, message = encode_decision(d)
    if message:
        _emit(message)
    warning = engine_roots.fallback_warning("claude-plugin", os.environ.get("CLAUDE_PROJECT_DIR"), data)
    if warning:
        _emit(warning + "\n")
        if status == 0:  # Claude Code shows the human a systemMessage, and reads stdout only on an allow
            try:
                print(json.dumps({"systemMessage": warning}), flush=True)
            except (AttributeError, OSError, ValueError):
                pass  # as _emit: a closed stdout changes no status
    if argv and argv[0] in HOOKS:
        log_decision("claude-code", os.environ.get("CLAUDE_PROJECT_DIR") or ".", hook, call, d, os.environ)
    return status
