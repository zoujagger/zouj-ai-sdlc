"""Claude state-engine hook dispatch, separate from the public command registry."""

import json
import os
import re
import sys
from pathlib import Path

from . import asset_resources
from . import cli


def bootstrap_text():
    text = asset_resources.read_text("skills/using-zouj-ai-sdlc/SKILL.md")
    return cli.A.parse(text).body.strip()


def _arm_backstop(seconds):
    """Exit on a stuck gate hook; engine.sh turns its non-0/2 exit into a closed block."""
    import faulthandler

    class Backstop:
        @staticmethod
        def cancel():
            faulthandler.cancel_dump_traceback_later()

    faulthandler.dump_traceback_later(seconds, exit=True, file=sys.stderr)
    return Backstop()


_blocked_by = [None]  # the rule id of the gate guard's last block, for the audit log


def _pre(check):
    def run(data):
        msg = check(data)
        if msg:
            cli.out(msg, sys.stderr)
            found = re.search(r"BLOCKED \[(G-[A-Z]+-\d\d)\]", msg)
            _blocked_by[0] = found.group(1) if found else None
            return 2
        return 0

    return run


def _log(event, data, status, actor, start):
    """The gate guard's decision in the audit log (0048): metadata of the call, and only the rule id of the message."""
    try:
        from .adapters.claude_code import log_decision
        from .core.model import Decision, PathArg, ToolCall

        data = data if isinstance(data, dict) else {}
        ti = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
        cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
        start = start or os.environ.get("CLAUDE_PROJECT_DIR") or cwd
        path = ti.get("file_path") or ti.get("notebook_path")
        command = ti.get("command")
        tool = data.get("tool_name")
        call = ToolCall(
            action="shell" if event == "pre-bash" else "write",
            paths=(PathArg(path, "target"),) if event == "pre-edit" and isinstance(path, str) else (),
            content=command if event == "pre-bash" and isinstance(command, str) else "",
            cwd=cwd, project_root=start, plugin_root="", home=os.environ.get("HOME", ""),
            path_dirs=os.environ.get("PATH", "").split(":"), hook=event, tool=tool if isinstance(tool, str) else "",
        )  # fmt: skip
        decision = Decision(True) if status == 0 else Decision(False, _blocked_by[0] or "unknown", event)
        log_decision(actor, start, event, call, decision, os.environ)
    except Exception:  # noqa: BLE001 - the log must never change what the guard does
        pass


def hook_profile(data, match):
    """Apply the human's typed first-profile command to the Claude session repository."""
    from . import lifecycle, setup

    root, name = cli.project_root(data.get("cwd")), match.group(1).lower()
    session = os.environ.get("CLAUDE_PROJECT_DIR") or ""
    if name not in setup.PROFILES:
        _ok, msg = setup.set_first_profile(root, name)
    elif not session or cli.project_root(session) != root:
        msg = (
            "profile NOT set: the setup command acts only on the session's repo "
            f"({setup.printable(session or 'unknown')}), and the prompt's working directory resolves to "
            f"{setup.printable(str(root))}. Nothing was written. Type it from the session's repo, or run in your own "
            f"terminal there: `{lifecycle.human_command('setup', '--profile', name)}`."
        )
    elif any(cli.git(Path(directory), "config", "core.worktree") for directory in (session, data.get("cwd") or session)):
        msg = (
            f"profile NOT set: this repo's git config sets core.worktree, which points git at another directory: "
            f"the session's repo {setup.printable(session)} resolves to {setup.printable(str(root))}. Nothing was "
            "written. Remove it (`git config --unset core.worktree`) and type the command again, or run in your own "
            "terminal there: "
            f"`{lifecycle.human_command('setup', '--profile', name)}`."
        )
    else:
        _ok, msg = setup.set_first_profile(root, name, cwd=data.get("cwd"))
    notice = getattr(msg, "notice", msg).strip()
    notice = "\n".join(setup.printable(line) for line in notice.split("\n"))
    cli.out(
        json.dumps(
            {
                "systemMessage": f"zouj-ai-sdlc {notice}",
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": f"zouj-ai-sdlc {msg}"},
            }
        )
    )
    return 0


def hook_prompt(data):
    prompt = data.get("prompt") or ""
    match = cli.APPROVE_RE.match(prompt)
    if not match:
        match = cli.PROFILE_RE.match(prompt)
        return hook_profile(data, match) if match else 0
    root = cli.project_root(data.get("cwd"))
    if not cli.initialized(root):
        return 0
    kind, ident = match.group(1).lower(), match.group(2)
    intent = cli.find_dir(root, ident) if ident else cli.active_dir(root)
    if intent is None:
        msg = (
            f"zouj-ai-sdlc: the human typed an approval but no intent {ident or '(active)'} was found, so "
            "nothing was approved. Ask which intent they mean (e.g. `Plan Approved 0001`)."
        )
    else:
        from . import compat

        versions = compat.repository(root)  # before anything is written; a terminal's `approve` only says it (0059 R-7)
        if versions.level == "block":
            msg = compat.refused(versions, kind, intent.name[:4])
            cli.out(json.dumps({
                "systemMessage": msg,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg},
            }))  # fmt: skip
            return 0
        ok, msg = cli.approvals.approve(root, intent, kind, via="prompt")
        msg = f"zouj-ai-sdlc gate {'OPENED' if ok else 'NOT opened'}. {msg}"
    cli.out(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg}}))
    return 0


def hook_session_start(data):
    root = cli.project_root(data.get("cwd"))
    if not cli.initialized(root):
        cli.out(
            "zouj-ai-sdlc is installed but this repo is not initialized (no .aiops/), so its gates are off here. "
            "To use the AI-native SDLC workflow, type: /zouj-ai-sdlc:setup solo|team"
        )
        return 0
    intent = cli.active_dir(root)
    status = (
        cli.card(root, cli.evaluate(root, intent))
        if intent
        else f"## zouj-ai-sdlc · no active intent ({len(cli.intent_dirs(root))} in .aiops/). Code is read-only until an "
        "intent's plan is approved. Start: /zouj-ai-sdlc:intent" + "".join(f"\n{line}" for line in cli.terminal_lines(root))
    )
    lockf = root / ".aiops" / "state" / "test-lock"
    if lockf.exists():
        status += "\n- ⚠️ Test lock active (/fix): test files are read-only until make check is green."
    if os.environ.get("SDLC_HOOK_PROFILE") == "spike":
        status += "\n- ⚠️ Spike profile: the read-only lock and make check are not enforced. Not for work headed to a PR."
    cli.out(status + "\n\n" + bootstrap_text())
    return 0


def hook_post_edit(data):
    path = (data.get("tool_input") or {}).get("file_path") or ""
    root = cli.project_root(data.get("cwd"))
    if not cli.initialized(root):
        return 0
    try:
        relative = Path(path).resolve().relative_to(root).as_posix()
    except ValueError:
        return 0
    match = cli.guards.ARTIFACT_RE.match(relative)
    if not match:
        return 0
    errors, warnings = cli.validate(root / ".aiops" / match.group(1), match.group(2))
    if errors:
        cli.out(
            f"NOT VALID [G-ART-09] by zouj-ai-sdlc: {relative} was saved but does not validate yet (fix before asking "
            "for approval):\n- "
            + "\n- ".join(errors + warnings)
            + f"\nProcedure: fix the errors above; `sdlc validate {match.group(1)[:4]}` lists them. "
            "(details: `sdlc why G-ART-09`)",
            sys.stderr,
        )
        return 2
    return 0


HOOKS = {
    "pre-edit": _pre(cli.guards.check_edit),
    "pre-bash": _pre(cli.guards.check_bash),
    "prompt": hook_prompt,
    "session-start": hook_session_start,
    "post-edit": hook_post_edit,
}


def dispatch(event, actor="claude-code", start=None):
    """Read and dispatch one state-engine event, preserving its established error/status protocol. The gate guard's
    decisions go to the audit log as `actor`'s, once the backstop is off: a slow log can't turn into a block. `start`
    is a directory of the repo whose log it is; by default the session's."""
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    _blocked_by[0] = None
    from . import engine_roots

    # The Codex and OpenCode adapters run the gate guard in process and warn for their own launchers. session-start's
    # stdout is text for the agent, so the once-per-session warning is left to a hook that can show it to the human.
    warning = actor == "claude-code" and event != "session-start" and engine_roots.fallback_warning(
        "claude-plugin", os.environ.get("CLAUDE_PROJECT_DIR"), data)  # fmt: skip
    status = _dispatch_warned(event, data, warning) if warning else _dispatch(event, data)
    if event in ("pre-edit", "pre-bash"):
        _log(event, data, status, actor, start)
    return status


def _dispatch_warned(event, data, warning):
    """_dispatch, with the fallback's warning (0053 contract 13) after what the event says: always on stderr, and as a
    systemMessage when the event allows and its stdout is JSON or empty. Text for the agent stays as it is."""
    import contextlib
    import io

    said, status = io.StringIO(), 1
    try:
        with contextlib.redirect_stdout(said):
            status = _dispatch(event, data)
        return status
    finally:
        text = said.getvalue()
        if status == 0:
            try:
                out = json.loads(text) if text.strip() else {}
            except ValueError:
                out = None
            if isinstance(out, dict):
                out["systemMessage"] = "\n".join(m for m in (out.get("systemMessage"), warning) if m)
                text = json.dumps(out) + "\n"
        sys.stdout.write(text)
        cli.out(warning, sys.stderr)


def _location_warned(event, data):
    """Whether the engine or its interpreter is inside the session's project (0053 contract 7): the event then prints
    the warning and does nothing, so no approval is made by an engine the agent can change. The guards block instead
    (`guards/`)."""
    from . import engine_roots
    from .core import port
    from .guards.paths import _session_root

    err = engine_roots.location_error(_session_root(data.get("cwd") or "."), str(Path.home()), os.environ)
    if err is None:
        return False
    warning = port.location_warning(err)
    if event == "post-edit":
        cli.out(warning.rstrip("\n"), sys.stderr)
    else:  # shown to the human
        cli.out(json.dumps({"systemMessage": warning.rstrip("\n")}))
    return True


def _dispatch(event, data):
    backstop = _arm_backstop(cli.guards.WATCHDOG_SECONDS + 2) if event == "pre-bash" else None
    try:
        if event not in ("pre-edit", "pre-bash") and _location_warned(event, data):
            return 0
        return HOOKS[event](data)
    except Exception as exc:  # noqa: BLE001: a guard that crashes must not silently allow
        if event in ("pre-edit", "pre-bash"):
            cli.out(
                f"BLOCKED [G-FAIL-01] by zouj-ai-sdlc: the guard crashed ({type(exc).__name__}: {exc}), so it fails "
                "closed.\nProcedure: tell the human. They can fix the plugin or run /plugin disable zouj-ai-sdlc. "
                "(details: `sdlc why G-FAIL-01`)",
                sys.stderr,
            )
            _blocked_by[0] = "G-FAIL-01"
            return 2
        cli.out(f"zouj-ai-sdlc {event} hook error: {exc}", sys.stderr)
        return 0
    finally:
        if backstop is not None:
            backstop.cancel()
