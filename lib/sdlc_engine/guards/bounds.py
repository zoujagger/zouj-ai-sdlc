"""Deadlines, the watchdog, byte, entry and nesting budgets, and `_block`, the block builder every module uses.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import contextvars
import signal
import threading
import time

from .. import secret_scan


def _block(rule_id, reason, procedure):
    """The block message: the rule id (defaults/rules), the reason and the procedure."""
    return f"BLOCKED [{rule_id}] by zouj-ai-sdlc: {reason}\nProcedure: {procedure} (details: `sdlc why {rule_id}`)"


PATH_BYTES = 4096  # PATH_MAX: the OS refuses a longer path (ENAMETOOLONG), so no real command needs one (0025 S13)
PATH_LIMIT = f"{PATH_BYTES:,} bytes per path"
ENGINE_MENTIONS = 1024
ENGINE_MENTIONS_LIMIT = f"{ENGINE_MENTIONS:,} engine.sh mentions"
MAX_COMMAND_BYTES = 65536  # the raw command, as guard-bash's bound (0025 R-2)
# The deadline of the pre-bash call in progress (0025 R-1): its glob expansion, protected-file listings and git
# lookups share one 5 s, nested readings (`bash -c`, `eval`) included. None outside a call.
_DEADLINE = contextvars.ContextVar("zouj_sdlc_deadline", default=None)


def _deadline():
    return _DEADLINE.get()


WATCHDOG_SECONDS = 10.0  # a hard wall-clock limit per pre-bash call (0025 S15): twice its own 5 s, a sixth of 60 s


class WatchdogExpired(BaseException):
    """Raised by the SIGALRM handler when a pre-bash call passes WATCHDOG_SECONDS. A BaseException, so no
    `except Exception` between the loop it interrupts and check_bash can swallow it."""


def _watchdog_message():
    return _block(
        "G-FAIL-03",
        f"the gate guard stopped after {WATCHDOG_SECONDS:g} s per call (a wall-clock watchdog over every pre-bash "
        "call), so it fails closed.",
        secret_scan.BOUNDED_PROCEDURE,
    )


def _arm_watchdog():
    """On the main thread of a platform with SIGALRM: the handler and timer found, and a WATCHDOG_SECONDS timer whose
    handler raises WatchdogExpired. Elsewhere None (the hook process's backstop in cli.py still applies)."""
    if not hasattr(signal, "SIGALRM") or threading.current_thread() is not threading.main_thread():
        return None

    def expired(_signum, _frame):
        raise WatchdogExpired()

    state = {"handler": signal.signal(signal.SIGALRM, expired), "start": time.monotonic()}
    state["timer"] = signal.setitimer(signal.ITIMER_REAL, WATCHDOG_SECONDS)
    return state


def _disarm_watchdog(state):
    """Stop the timer and put back the handler and any timer the caller had armed, with its remaining time."""
    if not state or state.get("done"):
        return
    signal.setitimer(signal.ITIMER_REAL, 0)
    state["done"] = True
    signal.signal(signal.SIGALRM, state["handler"])
    delay, interval = state["timer"]
    if delay > 0:
        signal.setitimer(signal.ITIMER_REAL, max(delay - (time.monotonic() - state["start"]), 0.001), interval)


BRACE_LIMIT = f"{secret_scan.SCAN_ENTRIES:,} brace alternatives"
FIND_TESTS = 1024  # -name/-iname/-path/… tests of one find (0025 S14)
FIND_TESTS_LIMIT = f"{FIND_TESTS:,} find tests"
PATCH_BYTES = 1 << 20  # a patch file the gate guard reads (0025 S12)
PATCH_LIMIT = "1 MiB of patch"
PATCH_PATH_LIMIT = "4,096 bytes or 256 components per patch path"
PATCH_VALUES = 1024  # distinct -d/--directory and -i/--input values (0025 S13)
PATCH_VALUES_LIMIT = f"{PATCH_VALUES:,} patch option values"
_SUBSTITUTED = contextvars.ContextVar("_SUBSTITUTED", default=None)  # [bytes added], one per pre-bash call (0025 S16)
SUBSTITUTED_CALL_BYTES = 1 << 20
SUBSTITUTED_CALL_LIMIT = "1 MiB of substituted variables per call"
_PATH_DIRS = contextvars.ContextVar("_PATH_DIRS", default=None)  # {PATH: dirs}, one per pre-bash call (0025 S10)
# the engine roots ((kind, path), engine_roots.roots), read once per gate-guard call (0052 S5); None outside a call
_ENGINE_ROOTS = contextvars.ContextVar("_ENGINE_ROOTS", default=None)
# the session's project root an in-process caller gives (the Codex and OpenCode adapters' root, 0052 review round 1
# F-1), read by `_session_root` before CLAUDE_PROJECT_DIR; None when the caller gives none
_SESSION_ROOT = contextvars.ContextVar("_SESSION_ROOT", default=None)
SUBSTITUTED_LIMIT = f"{MAX_COMMAND_BYTES:,} bytes of substituted variables"
LS_FILES_BYTES = 65536  # and its pathspecs in 64 KB, far under ARG_MAX (0025 S11: E2BIG was read as nothing tracked)


def _short_flags(a, letter):
    """`a` is a short-option cluster (`-fa`, not `--all`) that holds `letter`."""
    return a.startswith("-") and not a.startswith("--") and letter in a[1:]


def _substituted(sub, rest):
    """A writing plumbing command (`update-index`, `checkout-index`, `hash-object -w`) one of whose words holds a
    command substitution: the tokenizer cuts a word at `$(` (leaving a word that ends in `$`), keeps a quoted
    `"$(…)"` whole and leaves a backtick in the word, so the path git gets can't be read (0026 S24, R3-4)."""
    if sub == "hash-object":
        if not any(_short_flags(a, "w") for a in rest):
            return False
    elif sub not in ("update-index", "checkout-index"):
        return False
    return any(a.endswith("$") or "$(" in a or "`" in a for a in rest)
