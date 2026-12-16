"""Claude state-engine hook dispatch, separate from the public command registry."""

import json
import os
import re
import sys
from pathlib import Path

from . import asset_resources
from . import cli

EVENTS = ("pre-edit", "pre-bash", "prompt", "session-start", "post-edit")


def bootstrap_text():
    text = asset_resources.read_text("skills/using-zouj-ai-sdlc/SKILL.md", plugin_root=cli.PLUGIN_ROOT)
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


def _pre(check):
    def run(data):
        msg = check(data)
        if msg:
            cli.out(msg, sys.stderr)
            return 2
        return 0

    return run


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
            f"terminal there: `{lifecycle.human_command(f'setup --profile {name}')}`."
        )
    elif any(cli.git(Path(directory), "config", "core.worktree") for directory in (session, data.get("cwd") or session)):
        msg = (
            f"profile NOT set: this repo's git config sets core.worktree, which points git at another directory: "
            f"the session's repo {setup.printable(session)} resolves to {setup.printable(str(root))}. Nothing was "
            "written. Remove it (`git config --unset core.worktree`) and type the command again, or run in your own "
            "terminal there: "
            f"`{lifecycle.human_command(f'setup --profile {name}')}`."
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


def dispatch(event):
    """Read and dispatch one Claude state-engine event, preserving its established error/status protocol."""
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except ValueError:
        data = {}
    backstop = _arm_backstop(cli.guards.WATCHDOG_SECONDS + 2) if event == "pre-bash" else None
    try:
        return HOOKS[event](data)
    except Exception as exc:  # noqa: BLE001: a guard that crashes must not silently allow
        if event in ("pre-edit", "pre-bash"):
            cli.out(
                f"BLOCKED [G-FAIL-01] by zouj-ai-sdlc: the guard crashed ({type(exc).__name__}: {exc}), so it fails "
                "closed.\nProcedure: tell the human. They can fix the plugin or run /plugin disable zouj-ai-sdlc. "
                "(details: `sdlc why G-FAIL-01`)",
                sys.stderr,
            )
            return 2
        cli.out(f"zouj-ai-sdlc {event} hook error: {exc}", sys.stderr)
        return 0
    finally:
        if backstop is not None:
            backstop.cancel()
