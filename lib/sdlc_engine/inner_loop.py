"""The inner-loop hooks (0023 R-7): post-edit-format (PostToolUse Edit|MultiEdit|Write: `make format`, then
`make lint`) and stop-verify (Stop: the definition of done, `make check`). Each returns (status, message) as the
bash scripts before 0023 exited and printed: 0 lets the call or the stop through, 2 feeds the message back to Claude.

Outside core/: they decide no tool call. The adapter (adapters/claude_code.py) reads what is Claude Code's
(`stop_hook_active`, SDLC_HOOK_PROFILE, SKIP_STOP_VERIFY, CLAUDE_PROJECT_DIR) and tests `.aiops/`. make and git run from
PATH as before (the repo's own commands, by design), each started with an argument list, never a shell.
"""

import os
import shutil
import subprocess

LOCK = os.path.join(".aiops", "state", "test-lock")

NO_MAKE = "stop-verify: make not installed, skipping definition-of-done check\n"
SPIKE_STOP = (
    "stop-verify: spike profile, definition of done not enforced. Unset SDLC_HOOK_PROFILE before "
    "/zouj-ai-sdlc:review or /zouj-ai-sdlc:pr.\n"
)
RELEASED = "stop-verify: make check is green, test lock released.\n"
FORMAT_NONBLOCKING = "post-edit: 'make format' failed (non-blocking)\n"
FORMAT_STRICT = "post-edit: 'make format' failed (strict profile). Fix before continuing:\n"
LINT_SPIKE = "post-edit: 'make lint' failed (spike profile: not blocking; fix before leaving spike mode)\n"
LINT_BLOCK = "post-edit: 'make lint' failed after your edit. Fix these before continuing:\n"
STOP_BLOCK = (
    "BLOCKED [G-STOP-01] by stop-verify: definition of done not met: 'make check' failed.\n"
    "Procedure: fix the issues below before finishing. (details: `sdlc why G-STOP-01`)\n"
)
STOP_LOCKED = "Tests are locked (/zouj-ai-sdlc:fix): change production code only.\n"


def enabled(root):
    """The shell hooks' `aiops_enabled` (before 0023): .aiops/ on disk, or tracked in git. Unlike the guards'
    (core/rules/common.py), a git that can't answer reads as not initialized, as `git ls-files … | head -n1` printing
    nothing did here."""
    if os.path.isdir(os.path.join(root, ".aiops")):
        return True
    _, out = _run(["git", "-C", root, "ls-files", "--", ".aiops"], ".", merged=False)
    return bool(out.split("\n", 1)[0])


def hook_profile(value):
    """strict | spike | standard (anything else, unset or empty), from SDLC_HOOK_PROFILE's value."""
    return value if value in ("strict", "spike") else "standard"


def _run(args, root, merged):
    """(status, output) of `args` in `root`: stdout and stderr merged (`2>&1`), or stdout alone with stderr dropped.
    A program that can't start is status 127 with no output, as bash reports it."""
    try:
        r = subprocess.run(
            args, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if merged else subprocess.DEVNULL, check=False,
        )  # fmt: skip
    except OSError:
        return 127, ""
    return r.returncode, r.stdout.decode("utf-8", "surrogateescape")


def _tail(out, n):
    """`printf '%s\\n' "$(…)" | tail -n <n>`: NULs dropped, trailing newlines cut, the last n lines."""
    lines = out.replace("\x00", "").rstrip("\n").split("\n")
    return "\n".join(lines[-n:]) + "\n"


def _configured(root, target):
    """`! make -n <target> 2>/dev/null | grep -q "not configured"` under pipefail: a target is skipped only when
    `make -n` succeeds and prints "not configured"."""
    status, out = _run(["make", "-n", target], root, merged=False)
    return not (status == 0 and "not configured" in out)


def post_edit_format(root, profile):
    """Format, then lint. strict: a format failure blocks; spike: a lint failure doesn't."""
    if shutil.which("make") is None:
        return 0, ""
    msg = ""
    if _configured(root, "format"):
        status, out = _run(["make", "format"], root, merged=True)
        if status != 0:
            if profile == "strict":
                return 2, FORMAT_STRICT + _tail(out, 30)
            msg += FORMAT_NONBLOCKING
    if _configured(root, "lint"):
        status, out = _run(["make", "lint"], root, merged=True)
        if status != 0:
            if profile == "spike":
                return 0, msg + LINT_SPIKE
            return 2, msg + LINT_BLOCK + _tail(out, 30)
    return 0, msg


def _unchanged(root):
    """Inside a git work tree with nothing changed outside .aiops/state. A git that fails prints nothing, which reads
    as nothing changed (the script's `[[ -z "$(git status …)" ]]`)."""
    status, _ = _run(["git", "rev-parse", "--is-inside-work-tree"], root, merged=False)
    if status != 0:
        return False
    _, out = _run(["git", "status", "--porcelain", "--", ".", ":!.aiops/state"], root, merged=False)
    return not out.replace("\x00", "").rstrip("\n")


def stop_verify(root, profile, lock):
    """The definition of done: `make check` must pass when the tree changed or the /fix test lock (`lock`, a path) is
    set; a green check releases the lock. spike skips unless the lock is set."""
    if shutil.which("make") is None:
        return 0, NO_MAKE
    if profile == "spike" and not os.path.isfile(lock):
        return 0, SPIKE_STOP
    if _unchanged(root) and not os.path.isfile(lock):
        return 0, ""
    status, out = _run(["make", "check"], root, merged=True)
    if status != 0:
        locked = STOP_LOCKED if os.path.isfile(lock) else ""
        return 2, STOP_BLOCK + locked + "---\n" + _tail(out, 60)
    if os.path.isfile(lock):
        try:
            os.unlink(lock)
        except OSError:
            pass  # `rm -f` printed its own error and the script went on
        return 0, RELEASED
    return 0, ""
