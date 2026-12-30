"""The port: decide(ToolCall) -> Decision, the single entry point of the governance core (0022 R-1).

A rule returns a Decision or raises a core.errors.GuardError; anything else it raises becomes a G-FAIL-05 block, so the
port never lets an internal failure through.
"""

from . import errors
from .model import Decision, short

LIST_PROCEDURE = (
    "tell the human; they fix defaults/{name} in the plugin or .aiops/config/{name} in the repo: it must be a readable "
    "regular file of at most 1 MiB, under directories (a parent that is a file or a broken link counts), hold no "
    "extglob operator ('?(', '*(', '+(', '@(', '!(') and at most two '*' per pattern; the plugin's own list must exist."
)
PATH_PROCEDURE = (
    "check the path: a symlink loop, a parent that isn't a searchable directory, a newline, a link under /proc, a path "
    "of 1024 bytes or more, or a link chain too long to walk can't be checked."
)
# 0052 spec contract 5 (ADR 0011): the record's path is fixed under home, so it is shown with `~`
RECORD_REASON = (
    "the engines record '~/.config/zouj-ai-sdlc/engines' can't be read ({reason}), so the guard can't tell which "
    "engines to protect and fails closed."
)
RECORD_PROCEDURE = (
    "tell the human; they run sdlc repair in their own terminal (it backs the record up beside it and writes a "
    "readable one), or fix or remove it by hand: a regular file they own, not group- or world-writable, at most 64 KiB, "
    "the first line 'zouj-ai-sdlc-engines 1', then one absolute engine directory per line."
)
# 0053 contract 7: an engine or interpreter the agent can change judges nothing
LOCATION_REASON = (
    "the {what} these guards run ('{path}') is inside this project ('{root}'), where the agent can change it, so "
    "{effect}."
)
LOCATION_PROCEDURE = (
    "tell the human; they install the engine outside the project (uv tool install, pipx, Homebrew or a virtualenv "
    "elsewhere) and run sdlc repair from it in their own terminal (this repository's own development uses make dev). The "
    "Claude Code plugin can't be moved: when it is what's inside the project (~/.claude, say), they start the session "
    "in another directory."
)


def _tilde(path, home):
    """`path` with the home directory shown as `~`, cut to short()'s length."""
    if home and home != "/" and (path + "/").startswith(home + "/"):
        path = "~" + path[len(home):]
    return short(path)


def location_reason(err, effect):
    """Contract 7's reason for an errors.EngineInProject; `effect` says what follows for this hook."""
    path, root = _tilde(err.path, err.home), _tilde(err.root, err.home)
    return LOCATION_REASON.format(what=err.what, path=path, root=root, effect=effect)


def location_warning(err):
    """The one line a hook that isn't a guard prints instead of doing its work (contract 7, *Other hooks*)."""
    return f"zouj-ai-sdlc: warning: {location_reason(err, 'this hook does nothing')} Procedure: {LOCATION_PROCEDURE}\n"


def from_error(err, hook):
    """The block for a GuardError, worded as the shell guards' list_error and path_error were (0020)."""
    if isinstance(err, errors.ListUnusable):
        return Decision.block(
            "G-FAIL-06",
            hook,
            f"the pattern list '{err.name}' can't be used, so the guard fails closed.",
            LIST_PROCEDURE.format(name=err.name),
        )
    if isinstance(err, errors.EngineRecordUnusable):
        return Decision.block("G-FAIL-05", hook, RECORD_REASON.format(reason=err.reason), RECORD_PROCEDURE)
    if isinstance(err, errors.EngineInProject):
        return Decision.block("G-FAIL-07", hook, location_reason(err, "the call is blocked"), LOCATION_PROCEDURE)
    if isinstance(err, errors.PathUnresolvable):
        return Decision.block(
            "G-FAIL-05",
            hook,
            f"the path '{short(err.shown)}' can't be resolved (see the reason above), so it fails closed.",
            PATH_PROCEDURE,
            notes=(f"zouj-ai-sdlc: can't resolve '{short(err.path)}': {err.reason}",),
        )
    return internal(err, hook)


def internal(err, hook):
    return Decision.block(
        "G-FAIL-05",
        hook,
        f"the guard failed internally ({type(err).__name__}: {err}), so it fails closed.",
        "tell the human; the plugin or its environment is broken (see the error above).",
    )


# (hook, action) -> module under core.rules: two guards decide the same Bash call (0023 R-5)
RULES = {
    ("guard-read", "read"): "read",
    ("guard-read", "search"): "read",
    ("guard-files", "write"): "files",
    ("guard-bash", "shell"): "bash",
    ("guard-deploy", "shell"): "deploy",
    ("guard-deploy", "mcp"): "deploy",
    ("guard-deploy", "other"): "deploy",
    ("guard-tests", "write"): "tests",
}


def _default_rule(key):
    """The rule for `key`, imported on use: a write never loads the read rule and its secret scan (0022 S10)."""
    import importlib

    name = RULES.get(key)
    return importlib.import_module(f"{__package__}.rules.{name}").decide if name else None


def decide(call, rules=None):
    """The decision on `call`. `rules` maps (hook, action) to its rule function (tests inject their own)."""
    try:
        key = (call.hook, call.action)
        rule = _default_rule(key) if rules is None else rules.get(key)
        if rule is None:
            raise ValueError(f"no rule for the action '{call.action}' of {call.hook}")
        return rule(call)
    except errors.GuardError as e:
        return from_error(e, call.hook)
    except Exception as e:  # noqa: BLE001 - fail closed on anything a rule raises
        return internal(e, call.hook)
