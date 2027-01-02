"""The OpenCode adapter (0040): an OpenCode tool call relayed by the plugin → the calls Claude Code's hooks would judge
→ exit 0 (allow) or 2 (block, the message on stderr).

`.opencode/plugins/sdlc-zouj.ts` (`sdlc bind opencode`) relays OpenCode v2.6.6's `tool.execute.before` event to
`.opencode/sdlc-hook.sh`, which runs `python3 -I -m sdlc_engine.adapters.opencode <tool|idle>` with
`{"v": 1, "event", "tool", "input", "codemode", "sessionID", "agent", "cwd"}` on stdin (spec R-3). It decides nothing
itself: each call is translated into the payload Claude Code would send (`Bash`, `Write`, `Edit`, `Read`, `Grep`,
`Glob`, an `mcp__` name) and judged by the code the Codex adapter already runs (`adapters/codex.py`: the governance
core through `claude_code.to_call`, then the gate guard through `cli_hooks`). Rule ids, messages and procedures are
the engine's own. Every failure of a `tool` call blocks (R-6); `idle` runs `make check` and never blocks (R-5).
Nothing here reads a user message or approves a gate: OpenCode accepts no typed approval (R-7).
"""

import json
import os
import re
import sys
import time

from ..core import port
from ..core.model import Decision
from . import claude_code as cc
from . import codex
from .codex import Blocked, PayloadError

HOOKS = {"tool": "zouj-ai-sdlc", "idle": "stop-verify"}
# The plugin awaits the tool hook before OpenCode runs the tool; a throw refuses that call (v2.6.6,
# packages/core/src/plugin/hooks.ts:25). Idle only warns.
CAPABILITIES = {"tool": "blocking"}
HOOK = HOOKS["tool"]
VERSION = 1

J, A, R = "judged", "allowed", "refused"
# Every built-in tool of OpenCode v2.6.6, by effective name (tests/fixtures/opencode-tools.json cites each source).
TOOL_CLASSES = {
    "shell": J, "bash": J, "edit": J, "write": J, "patch": J, "read": J, "grep": J, "glob": J,
    "question": A, "todowrite": A, "skill": A, "websearch": A, "webfetch": A, "wait": A, "subagent": A, "task": A,
    "execute": A, "cancel": A, "classify": A, "request_secret": A, "opencode_rename": A, "opencode_models": A,
    "opencode_worktree_list": A, "opencode_artifact_create": R, "opencode_artifact_read": A,
    "opencode_artifact_update": R, "opencode_artifact_delete": A, "opencode_list_mcp_events": A,
    "opencode_list_mcp_resources": A, "opencode_read_mcp_resource": A, "opencode_session_create": R,
    "opencode_session_prompt": R, "opencode_session_interrupt": A, "opencode_session_search": A,
    "opencode_session_read": A, "automation_create": R, "automation_update": R, "automation_list": A,
    "automation_pause": A, "automation_resume": A, "automation_delete": A, "machine_list": A, "machine_forward": A,
    "machine_unforward": A,
    "cd": R, "opencode_session_move": R, "opencode_worktree_create": R, "opencode_worktree_remove": R,
    "machine_copy": R, "machine_move": R, "generate_image": R, "generate_video": R,
    # review round 2, R2-3: the built-in browser plugin (packages/plugin-browser) and the console watches
    "browser_fill_form": A,
    "browser_tabs_list": A, "browser_tabs_open": J, "browser_tabs_focus": A, "browser_tabs_close": A,
    "browser_navigate": J, "browser_reload": A, "browser_frames": A, "browser_snapshot": A, "browser_find": A,
    "browser_evaluate": A, "browser_click": A, "browser_fill": A, "browser_select": A, "browser_check": A,
    "browser_press": A, "browser_scroll": A, "browser_wait": A, "browser_screenshot": A, "browser_dialog": A,
    "browser_files_upload": R, "browser_files_drop": R, "browser_files_list": A, "browser_files_get": A,
    "browser_console": A, "browser_network_list": A, "browser_network_get": A, "browser_trace_start": A,
    "browser_trace_stop": A, "browser_trace_analyze": A, "browser_cpu_start": A, "browser_cpu_analyze": A,
    "browser_heap_snapshot": A, "browser_heap_summary": A, "browser_heap_query": A, "browser_heap_object": A,
    "browser_heap_compare": A, "browser_lighthouse": A, "browser_back": A, "browser_forward": A, "browser_stop": A,
    "browser_hover": A, "browser_drag": A, "browser_cpu_stop": A, "console_watch_watch": A,
    "console_watch_unwatch": A, "console_watch_watches": A, "console_watch_events": A,
}  # fmt: skip
REFUSED_WHY = {
    "cd": "it moves the session's working directory, which the guards can't follow",
    "opencode_session_move": "it moves a session's working directory, which the guards can't follow",
    "opencode_worktree_create": "it creates a git worktree the guards don't judge",
    "opencode_worktree_remove": "it deletes a worktree's directory the guards don't judge",
    "machine_copy": "it copies files the guards don't judge",
    "machine_move": "it moves files the guards don't judge",
    "generate_image": "it writes a file the guards don't judge",
    "generate_video": "it writes a file the guards don't judge",
    # review round 1, R1-1, R1-2, R1-7: these run work outside `execute.before`
    "automation_create": "an automation's shell action runs through OpenCode's own shell, which no guard sees",
    "automation_update": "an automation's shell action runs through OpenCode's own shell, which no guard sees",
    "opencode_session_create": "it starts a session in a directory where this plugin may not be loaded",
    "opencode_session_prompt": "it runs another session's turn, which may be in a directory where this plugin isn't "
                               "loaded",
    "opencode_artifact_create": "it reads local files into an artifact the guards don't judge",
    "opencode_artifact_update": "it reads local files into an artifact the guards don't judge",
    "browser_files_upload": "it sends local files to a web page, which the secret-read guard can't judge",
    "browser_files_drop": "it sends local files to a web page, which the secret-read guard can't judge",
}
# A path on another machine, as OpenCode v2.6.6 reads one (environment/path.ts:57-90): `<prefix>:<rest>`, the prefix
# two characters or more and machine-like (OpenCode refuses a typo too), the rest rooted and not `//` (a URL). So
# `local:/x`, `GPU:/w`, `gpu:~/p`, `win:C:\x` and `wrk_…:/w` are; `C:\x`, `notes:1.txt` and `local:rel` are local names
# (review round 2, R2-5).
# a machine-like name, or a workspace id of any length (packages/schema/src/workspace-id.ts:5; review round 3, R3-5)
_MACHINE_PREFIX_RE = re.compile(r"\A(?:[A-Za-z][A-Za-z0-9._-]{1,62}|wrk_[A-Za-z0-9_-]+)\Z")
_ROOTED_REST_RE = re.compile(r"\A(?:/(?!/)|~|[A-Za-z]:[\\/]|\\)")
_PATCH_PATH_RE = re.compile(r"\A(\s*\*\*\* (?:Add File|Delete File|Update File|Move to): )(.*?)(\r?)\Z")


def _machine(path):
    colon = path.find(":")
    return colon > 1 and bool(_MACHINE_PREFIX_RE.match(path[:colon]) and _ROOTED_REST_RE.match(path[colon + 1 :]))


def _home(path, cwd):
    """A path placed as OpenCode places it (v2.6.6, file-access.ts:120-129): `~` is the home directory and `~/rest` is
    `rest` under it, whatever slashes follow (node's `path.join` keeps the home, where `os.path.join` would drop it for
    `~//bin`; review rounds 2 and 3, R2-1, R3-1); any other path is resolved from the cwd with `..` folded lexically,
    as node's `path.resolve` does. Where the guards could read the text otherwise, they get that resolved path, absolute
    (review round 4, R4-1): after a `~` expansion, when a component starts with `~` (they would expand `./~root/..`
    themselves), and when a `..` folds elsewhere than the file system lands (a link before it, `homebin/..`: R3-6).
    Any other path goes as given, so their messages quote what the model wrote, as Claude Code's do."""
    if path == "~":
        return os.path.expanduser("~")
    if path.startswith("~/"):
        return os.path.normpath(os.path.expanduser("~").rstrip("/") + "/" + path[2:].lstrip("/"))
    parts = path.split("/")
    if any(p.startswith("~") for p in parts):
        return os.path.normpath(os.path.join(cwd, path))
    if ".." in parts:
        full = os.path.join(cwd, path)
        try:
            if os.path.realpath(full) != os.path.realpath(os.path.normpath(full)):
                return os.path.normpath(full)
        except (OSError, ValueError):
            return os.path.normpath(full)  # what the file system can't place, the text does; the guards judge it
    return path


def _local(path, cwd, what="path"):
    """A path on another machine (`local:/x`, `gpu:~/p`) is refused: the guards judge this machine's paths, and the
    adapter would read it as a relative name (review round 1, R1-3). Else the path as OpenCode places it."""
    if _machine(path):
        raise _block("G-FAIL-05", f"the {what} '{path}' names another machine, which the guards can't inspect, so the "
                     "call fails closed.", "work on this machine's files, or ask the human.")
    return _home(path, cwd)


def _inside(cwd, root, workdir):
    """In an initialized repo, a shell `workdir` outside it is refused: the gate guard finds the repo from the
    command's directory, so a command run from outside would be judged with the gates off (review round 4, R4-2).
    The command itself may still `cd` anywhere: the guards follow that."""
    from pathlib import Path

    from .. import cli

    top = os.path.realpath(root)
    if not cli.initialized(Path(root)) or cwd == top:
        return
    if not cwd.startswith(top.rstrip("/") + "/"):
        raise _block("G-FAIL-05", f"the workdir '{workdir}' is outside the repo, where the gates can't judge the "
                     "command, so the call fails closed.", "run the command from inside the repo (a `cd` in the "
                     "command itself is judged), or ask the human.")
    # A nested git repo is a repo of its own to the gate guard, which finds the repo from the command's directory
    # (0041 R-1, review round 5, R5-1). Inside a work tree git always names a top: no answer is refused.
    from .. import machine

    if not os.path.isdir(cwd):  # review round 1, R1-4: name the cause
        raise _block("G-FAIL-03", f"the workdir '{workdir}' doesn't exist or isn't a directory, so the repository it "
                     "would be in can't be read and the call fails closed.", "run the command from an existing "
                     "directory of the session repo.")
    nested = machine.git(cwd, "rev-parse", "--show-toplevel")
    if not nested:
        if machine.git(cwd, "rev-parse", "--is-inside-git-dir") == "true":
            raise _block("G-FAIL-03", f"the workdir '{workdir}' is inside a git directory, which has no work tree for "
                         "the gates to judge from, so the call fails closed.", "run the command from the session "
                         "repo's work tree.")
        raise _block("G-FAIL-03", f"the workdir '{workdir}' is in a repository git can't read (a failure, a timeout or "
                     "a broken .git), so a nested repo can't be ruled out and the call fails closed.",
                     "run the command from the session repo's own directories, or ask the human to repair it.")
    if os.path.realpath(nested) != top:
        raise _block("G-FAIL-05", f"the workdir '{workdir}' is in the nested git repository '{nested}', where the "
                     "gates can't judge the command, so the call fails closed.", "run the command from the session "
                     "repo (a `cd` in the command itself is judged), or ask the human.")


def _patch_text(text, cwd):
    """The patch as OpenCode applies it (util/src/patch.ts:62-69): an `*** Environment ID:` preamble right after
    `*** Begin Patch` is ignored, and each file path is local, its `~` expanded (R2-1, R2-5). A path on another machine
    is refused (R1-3)."""
    lines = text.split("\n")
    begin = next((i for i, ln in enumerate(lines) if ln.strip()), None)
    out = []
    for i, line in enumerate(lines):
        if begin is not None and i == begin + 1 and line.strip().startswith("*** Environment ID:") and \
                line.strip()[len("*** Environment ID:"):].strip():
            continue
        m = _PATCH_PATH_RE.match(line)
        if m:
            line = m.group(1) + _local(m.group(2).strip(), cwd) + m.group(3)
        out.append(line)
    return "\n".join(out)


_FILE_ADDRESS_RE = re.compile(r"\A(?:file|workspace):", re.I)
_LINE_SUFFIX_RE = re.compile(r"(?:#L\d+(?:C\d+)?(?:-L?\d+(?:C\d+)?)?|:\d+(?::\d+)?(?:-\d+(?::\d+)?)?:?)\Z", re.I)


def _browser_files(inp, cwd):
    """The local files a `tabs_open` or `navigate` would show, as the browser plugin reads them (v2.6.6,
    plugin-browser tools.ts:325-335, files.ts:74-103): a `path`, or a `file:` or `workspace:` address in `url` or
    `path`, its percent-encoding decoded and a line suffix (`:12`, `#L3`) dropped. Every spelling is judged, raw and
    decoded, so none is laxer than another; a `workspace:` address that names no path is refused (review round 3,
    R3-3). A web address in `url` names no local file."""
    import urllib.parse  # here, not at module level: Python 3.14's pathlib no longer loads it (0041 R-2)

    path = _optional(inp, "path")
    url = _optional(inp, "url")
    value = (path if path is not None else url or "").strip()
    if path is None and not _FILE_ADDRESS_RE.match(value):
        return []
    found = []
    if re.match(r"\Aworkspace:", value, re.I):
        m = re.match(r"\Aworkspace://[^/]*/(.*)\Z", value, re.I | re.S)
        if not m:
            raise _block("G-FAIL-05", f"the browser address '{value}' names no workspace file the guards can place, so "
                         "the call fails closed.", "pass the file's own path, or ask the human.")
        value = m.group(1)
    elif re.match(r"\Afile:", value, re.I):
        parts = urllib.parse.urlsplit(value)
        if parts.netloc not in ("", "localhost"):
            return []  # another host: the plugin refuses it (files.ts:98-99)
        value = parts.path
        if not value.startswith("/"):  # node reads `file:.env` as `/.env`: both spellings are judged
            found.extend(_browser_names("/" + value, cwd))
    found.extend(_browser_names(value, cwd))
    return sorted(set(found))


def _browser_names(value, cwd):
    import urllib.parse  # see _browser_files

    found = []
    decoded = urllib.parse.unquote(value)
    # the plugin reads every `\` as `/` (files.ts:100): each spelling is judged both ways (review round 4, R4-3)
    for spelled in {value, decoded, value.replace("\\", "/"), decoded.replace("\\", "/")}:
        for name in {spelled, _LINE_SUFFIX_RE.sub("", spelled)}:
            if name:
                found.append(_local(name, cwd))
    return found


def _block(rule, reason, procedure):
    return Blocked(Decision.block(rule, HOOK, reason, procedure).message())


def _unreadable(e):
    return Decision.block(
        "G-FAIL-02",
        HOOK,
        f"the OpenCode tool call can't be read ({e}), so the guardrail cannot inspect it.",
        "tell the human; check that `.opencode/plugins/sdlc-zouj.ts` is the one `sdlc bind opencode` wrote and that "
        "OpenCode is v2.6.6 or a release with the same plugin API.",
    )


def _string(data, key, where="the payload"):
    return codex._string(data, key, where)


def _optional(data, key, where="input"):
    if key not in data or data[key] is None:
        return None
    return _string(data, key, where)


def _payload(data, event):
    """The relayed call (spec R-3), its shape checked: anything else is G-FAIL-02."""
    if data.get("v") != VERSION or isinstance(data.get("v"), bool):
        raise PayloadError(f"v is {data.get('v')!r}, not {VERSION}")
    if data.get("event") != event:
        raise PayloadError(f"event is {data.get('event')!r}, not {event!r}")
    _string(data, "tool")
    if not isinstance(data.get("input"), dict):
        raise PayloadError(f"input is a {type(data.get('input')).__name__}, not an object")
    if not isinstance(data.get("codemode"), bool):
        raise PayloadError("codemode is not a boolean")
    _string(data, "sessionID")
    _string(data, "agent")
    cwd = _string(data, "cwd")
    if not os.path.isabs(cwd) or not os.path.isdir(cwd):
        raise PayloadError(f"cwd {cwd!r} is not an existing absolute directory")
    return data


def _path(inp, cwd, keys=("path", "filePath"), required=True):
    """A tool's file path (V1 `filePath` read as `path`), as given: the guards resolve it from the call's directory,
    as they do Claude Code's. A path on another machine (`gpu:/x`) is refused: the guards judge this one."""
    for key in keys:
        if key in inp and inp[key] is not None:
            path = _string(inp, key, "input")
            break
    else:
        if required:
            raise PayloadError(f"input has no {keys[0]}")
        return None
    return _local(path, cwd)


def _judge_read(claude, root, cwd):
    d = codex._core("read", claude, codex._env(root, cwd))
    if not d.allowed:
        raise Blocked(d.message(), logged=True)


def _unpredictable(path, why):
    return _block(
        "G-FAIL-05",
        f"the edit of '{path}' can't be judged: {why}, and OpenCode may then apply it by a looser match (trailing "
        "whitespace, typographic quotes) whose result the guards can't predict, so it fails closed.",
        "re-read the file and retry with its exact text (oldString found once, or replaceAll), or use write.",
    )


def _judge_edit(inp, cwd, root):
    """An `edit` as Claude Code's `Edit` hooks judge it (guard-files, guard-tests, the gate's pre-edit), then allowed
    only when its result is the verbatim replacement: `oldString` found exactly once, or at least once with
    `replaceAll`. OpenCode's fallbacks (v2.6.6, packages/core/src/tool/plugin/edit.ts:43-97) are refused, never
    guessed (R-4). The guards come first, so an edit they refuse gets their rule whatever the file holds (0040 S9)."""
    path = _path(inp, cwd)
    old, new = _string(inp, "oldString", "input"), _string(inp, "newString", "input")
    replace_all = inp.get("replaceAll", False)
    if replace_all is None:
        replace_all = False
    if not isinstance(replace_all, bool):
        raise PayloadError("replaceAll in input is not a boolean")
    claude = _claude("Edit", {"file_path": path, "old_string": old, "new_string": new, "replace_all": replace_all},
                     cwd)
    env = codex._env(root, cwd)
    for guard in ("files", "tests"):
        d = codex._core(guard, claude, env)
        if not d.allowed:
            raise Blocked(d.message(), logged=True)
    status, message = codex._gate("pre-edit", claude, root)
    if status:
        raise Blocked(message, logged=True)
    full = os.path.join(cwd, path)
    try:
        if os.path.getsize(full) > codex.MAX_FILE:
            raise _unpredictable(path, f"the file is over {codex.MAX_FILE >> 20} MiB")
        with open(full, "rb") as f:
            text = f.read().decode("utf-8", "surrogateescape")
    except OSError as e:
        raise _unpredictable(path, f"the file can't be read ({e.strerror or e})") from None
    count = text.count(old) if old else 0
    if count == 0:
        raise _unpredictable(path, "oldString isn't in the file verbatim")
    if count > 1 and not replace_all:
        raise _unpredictable(path, f"oldString is in the file {count} times and replaceAll isn't set")


def _claude(tool, ti, cwd):
    return {"tool_name": tool, "tool_input": ti, "cwd": cwd, "hook_event_name": "PreToolUse"}


def _tool(data):
    name = data["tool"]
    key = name.replace(".", "_")
    inp, cwd = data["input"], data["cwd"]
    root = codex._root(cwd)
    cls = TOOL_CLASSES.get(key)
    if cls == A:
        return
    if cls == R:
        raise _block("G-FAIL-05", f"the OpenCode tool '{name}' is refused: {REFUSED_WHY[key]}.",
                     "do it with the shell or file tools, which the guards judge, or ask the human.")
    if key in ("shell", "bash"):
        command = _string(inp, "command", "input")
        workdir = _optional(inp, "workdir")
        if workdir is not None:
            # OpenCode resolves the workdir lexically, `..` folded first (shell.ts:489); the chdir then follows links
            cwd = os.path.realpath(os.path.normpath(os.path.join(cwd, _local(workdir, cwd, "workdir"))))
            _inside(cwd, root, workdir)
        codex._judge_shell(command, cwd, root)
        return
    if key == "write":
        codex._judge_write(_path(inp, cwd), _string(inp, "content", "input"), cwd, root)
        return
    if key == "read":
        _judge_read(_claude("Read", {"file_path": _path(inp, cwd)}, cwd), root, cwd)
        return
    if key in ("grep", "glob"):
        ti = {"pattern": _string(inp, "pattern", "input")}
        path = _path(inp, cwd, required=False)
        if path is not None:
            ti["path"] = path
        include = _optional(inp, "include") if key == "grep" else None
        if include is not None:
            ti["glob"] = include
        _judge_read(_claude("Grep" if key == "grep" else "Glob", ti, cwd), root, cwd)
        return
    if key == "edit":
        _judge_edit(inp, cwd, root)
        return
    if key == "patch":
        codex._judge_patch(_patch_text(_string(inp, "patchText", "input"), cwd), cwd, root)
        return
    if key in ("browser_tabs_open", "browser_navigate"):  # a file shown to the person is a read (R2-3, R3-3)
        for path in _browser_files(inp, cwd):
            _judge_read(_claude("Read", {"file_path": path}, cwd), root, cwd)
        return
    # Any other name is an MCP tool (`<server>_<tool>`): guard-deploy, as Claude Code's `mcp__.*deploy.*` matcher
    # runs it; its rule allows what isn't a deploy.
    d = codex._core("deploy", _claude("mcp__" + name, inp, cwd), codex._env(root, cwd))
    if not d.allowed:
        raise Blocked(d.message(), logged=True)


def _tool_main():
    data = None
    try:
        try:
            data = codex._parse(codex._read())
            _payload(data, "tool")
            os.chdir(data["cwd"])
            codex._deadline[0] = time.monotonic() + codex.DEADLINE_SECONDS
            _tool(data)
            return 0, ""
        except PayloadError as e:
            message = _unreadable(e).message()
    except Blocked as b:
        message = b.message
        if b.logged:
            return 2, message
    except Exception as e:  # noqa: BLE001 - anything else fails closed
        message = port.internal(e, HOOK).message()
    codex._log_refusal(data, message)
    return 2, message


def _idle_main():
    """(stdout text) of idle: stop-verify as Claude Code's Stop hook runs it (`make check`, the /fix lock release), from
    the project root found from the payload's cwd. It never blocks: a failure, a crash or an unreadable payload is
    reported in the text, and the plugin logs it (R-5, R-8)."""
    try:
        data = codex._parse(codex._read())
        if data.get("v") != VERSION or data.get("event") != "idle":
            raise PayloadError("not an idle event of the v1 payload")
        cwd = _string(data, "cwd")
        if not os.path.isabs(cwd) or not os.path.isdir(cwd):
            raise PayloadError(f"cwd {cwd!r} is not an existing absolute directory")
        os.chdir(codex._root(cwd))
        warning = cc.location_warning(os.getcwd(), os.environ)
        if warning:
            return warning
        status, message = cc._inner("stop-verify", os.environ)
    except Exception as e:  # noqa: BLE001 - an idle check that can't run is reported, never a block
        return f"sdlc idle check: not run ({type(e).__name__}: {e})\n"
    if status == 0:
        return "sdlc idle check: PASS\n"
    return "sdlc idle check: FAILED\n" + (message if message.endswith("\n") else message + "\n")


def to_call(name, data, raw, env):
    """The core ToolCall guard `name` judges for an OpenCode `shell` call (the HarnessAdapter contract): the
    Claude-shaped `Bash` payload, with the project root as CLAUDE_PROJECT_DIR."""
    inp = data.get("input") if isinstance(data, dict) else None
    if not isinstance(inp, dict):
        raise cc.PayloadError("input is not an object")
    cwd = data.get("cwd")
    claude = _claude("Bash", {"command": inp.get("command")}, cwd)
    env = dict(env)
    env.setdefault("CLAUDE_PROJECT_DIR", cwd if isinstance(cwd, str) else "")
    return cc.to_call(name, claude, json.dumps(claude), env)


def main(argv):
    codex.actor[0], codex._raw[0] = "opencode", ""
    event, known, verdict = codex._launcher_args(argv)
    status = _main(event, known, verdict)
    # Only a plugin written before 0.8 gets here with a warning: it drops what an allowed call prints, and logs idle's
    # stdout, so the once-per-session warning is kept for what it shows (0053 review V-2).
    if event == "idle":
        sys.stdout.write(codex._version_warning(verdict, "call"))
        codex._warn_fallback("opencode", sys.stdout.write)
        sys.stdout.flush()
    elif status:
        codex._warn_fallback("opencode")
    elif codex.integration_version[0] is not None:  # an allowed call, by a plugin that logs its warnings (0059)
        cc._emit(codex._version_warning(verdict, "call"))
    return status


def _main(event, known, verdict):
    if event == "idle":
        if not known:
            cc._emit(codex.ARGS_WARNING)
        sys.stdout.write(_idle_main())
        sys.stdout.flush()
        return 0
    if event == "tool":
        from . import blocking_capable

        if not blocking_capable(CAPABILITIES, event):  # never false as declared; kept as claude_code.main does
            status, message = cc.encode_decision(Decision.block(
                "G-FAIL-05", HOOK, f"the OpenCode event '{event}' does not declare native synchronous blocking, so "
                "the guard fails closed.", "tell the human."))
        elif not known:
            status, message = cc.encode_decision(
                codex._refused(f"{codex.ARGS_PROBLEM}, so the guard fails closed.", f"{codex.ARGS_FIX}."))
            codex._log_refusal(None, message)
        elif verdict.level == "block":
            status, message = codex._mismatched(verdict)
        else:
            status, message = _tool_main()
    else:
        status, message = cc.encode_decision(_unreadable(f"unknown event {event!r}"))
        codex._log_refusal(None, message)
    if message:
        cc._emit(message if message.endswith("\n") else message + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
