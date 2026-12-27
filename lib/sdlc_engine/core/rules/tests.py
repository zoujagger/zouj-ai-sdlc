"""The /fix test lock (0023 R-3; was hooks/guard-tests.sh): Edit, MultiEdit, Write and NotebookEdit.

Only while `.aiops/state/test-lock` exists (set by `sdlc lock` after a human approved the failing test): a raw path
over 4096 bytes is G-FAIL-05 before any other work; then three forms of the path are checked and any one blocks: as
written (first, so a plain test path never needs resolving), lexical (`..`/`.`/`//` removed as text, what Claude Code
writes) and physical (links followed, relative to the resolved root). The lock file itself is G-TEST-01, a test-paths
match G-TEST-02; a path that can't be resolved is G-FAIL-05, an unusable list G-FAIL-06 (raised to the port).
NotebookEdit's notebook_path arrives as the target like any other (stress-test decision 4; main skipped it).
"""

import os

from .. import errors
from ..model import ALLOW, Decision, short
from .common import rel_path, test_lock, test_path_hit

LOCK_REL = ".aiops/state/test-lock"
MAX_PATH = 4096


def ListSet(root):
    """core.lists.ListSet of the package's shipped lists (SHIPPED, 0051) and `root`'s, imported on use: with the lock
    off the rule loads no list or path code (0023 S7, R-12)."""
    from ..lists import SHIPPED, ListSet as lists

    return lists(SHIPPED, root)


def _resolved(fn, p, cwd, shown):
    """paths.fn(p, cwd), a failure naming `shown` (the path the script's path_error named)."""
    try:
        return fn(p, cwd)
    except errors.PathUnresolvable as e:
        raise errors.PathUnresolvable(e.path, e.reason, shown=shown) from None


def decide(call):
    if call.action != "write":
        raise ValueError(f"guard-tests has no rule for the action '{call.action}'")
    root = call.project_root
    if not os.path.isfile(test_lock(root)):  # the lock off: nothing else is read (the common case)
        return ALLOW
    path = next((a.value for a in call.paths if a.role == "target"), "")
    if path and len(os.fsencode(path)) > MAX_PATH:  # before rel_path and the list match (0020 S28)
        raise errors.PathUnresolvable(path, "the path is too long to check (over 4096 bytes)")
    from .. import paths  # the lock is on: only now is path code loaded (0023 S7)

    lists = ListSet(root)
    rel = rel_path(path, root)

    def check(form, base):
        if rel_path(form, base) == LOCK_REL:
            return Decision.block(
                "G-TEST-01", call.hook,
                "the test lock can only be released by the Stop hook (make check green) or a human.",
                "fix the code until make check passes.",
            )  # fmt: skip
        if test_path_hit(lists, rel_path(form, base)):
            return Decision.block(
                "G-TEST-02", call.hook,
                f"'{short(rel)}' is a test file and tests are locked during this fix.\n"
                "Reason: the approved failing test defines done; changing it would hide the bug.",
                "change production code only. If the test itself is wrong, stop and ask the human to re-approve it.",
            )  # fmt: skip
        return None

    d = check(path, root)
    if d is None and path:
        d = check(_resolved(paths.lexical_path, path, root, path), root)
        if d is None:
            root_real = _resolved(paths.real_path, root, call.cwd, root)
            d = check(_resolved(paths.real_path, path, root, path), root_real)
    return ALLOW if d is None else d
