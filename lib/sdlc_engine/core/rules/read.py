"""Read, Grep and Glob: secret material is never read into the session (G-SEC-06, G-SEC-03), in every repo
(0022 R-6; was hooks/guard-read.sh).

Each path-like argument is checked as given, physically resolved, and lexically-then-physically resolved (the form
Claude Code reads), and each form also as a directory (`<form>/x`) unless that form is a template or public key. A
search then runs the secret-read scan: a glob that reaches secret material, or a search root outside the repo that
holds a secret directory.
"""

import pwd

from ... import secret_scan
from .. import errors, paths
from ..lists import ListSet
from ..model import ALLOW, Decision, short
from .common import environment_problem, rel_path, secret_template, strip_one_slash

PROCEDURE = "use .env.example or the docs for variable names; real secrets never enter the session."
SCAN_PROCEDURE = "use .env.example / documentation for names; never read real secrets into the session."
SCAN_FAIL_PROCEDURE = (
    "install python3 >= 3.9, or tell the human; the error above names the cause (also a secret-paths list that can't "
    "be used: the plugin's missing, or one that isn't a regular file)."
)


def _resolve(v, root, pattern):
    """(physical, lexical-then-physical) forms of v; a failure names v in the block."""
    try:
        real = paths.real_path(v, root, pattern)
        lex = paths.lexical_path(v, root)
    except errors.PathUnresolvable as e:
        raise errors.PathUnresolvable(e.path, e.reason, shown=v) from None
    try:
        lex = paths.real_path(lex, root, pattern)
    except errors.PathUnresolvable as e:
        raise errors.PathUnresolvable(e.path, e.reason, shown=v) from None
    return real, lex


def _user_home_form(raw):
    """`~name/rest` with name's home from the user database (what `os.path.expanduser` gives), else None."""
    if not raw.startswith("~") or raw.startswith("~/") or raw == "~":
        return None
    name, _, rest = raw[1:].partition("/")
    try:
        home = pwd.getpwnam(name).pw_dir
    except (KeyError, OSError, ValueError):
        return None
    return f"{home.rstrip('/') or '/'}/{rest}" if rest else home


def _check(call, lists, v, pattern, shown):
    """G-SEC-06 if v, its resolved forms, or (as a directory) anything inside them is secret material."""
    root = call.project_root
    real, lex = _resolve(v, root, pattern)  # a glob's tail never exists: pattern mode (0020 S20)
    candidates = [v, real, lex]
    # a directory would read everything inside it; template-ness is per form, so a template-named link to a secret
    # directory (keys.pub -> ~/.ssh) is probed in its resolved forms (0023 R-9)
    candidates += [f"{strip_one_slash(c)}/x" for c in (v, real, lex) if not secret_template(rel_path(c, root))]
    for candidate in candidates:
        rel = rel_path(candidate, root)
        if rel.startswith("**/"):
            rel = rel[3:]  # **/.env → .env
        if secret_template(rel):
            continue
        hit = lists.match("secret-paths", rel)
        if hit:
            return Decision.block("G-SEC-06", call.hook, f"'{short(shown)}' is secret material ({hit[1]})", PROCEDURE)
    return None


def decide(call):
    problem = environment_problem(call)
    if problem is not None:
        return problem
    root = call.project_root
    lists = ListSet(call.plugin_root, root)
    search_root = glob = None
    for arg in call.paths:
        if arg.role == "search-root":
            search_root = arg.raw  # the scan expands `~` and `~user` itself, as on main (0022 S12)
        if arg.role == "glob":
            glob = arg.raw
        values = [arg.value] if arg.value else []
        user_form = _user_home_form(arg.raw)
        if user_form and user_form != arg.value:
            values.append(user_form)  # `~someone/...` checked as that user's home too (stricter, 0022 S12)
        for v in values:
            d = _check(call, lists, v, arg.role == "glob", shown=arg.value or v)
            if d is not None:
                return d
    if call.action == "search":
        return _scan(call, lists, search_root, glob)
    return ALLOW


def _scan(call, lists, search_root, glob):
    """Grep/Glob on a directory that holds a secret directory (`~`), or whose glob reaches one."""
    try:
        lists.entries("secret-paths")  # read first, as the scan always did: an unusable list fails it (G-FAIL-03)
        why = secret_scan.check_search(
            {"path": search_root, "glob": glob},
            call.project_root,
            lists,
            home=call.home,
            deadline=lists.started + secret_scan.SCAN_SECONDS,  # one clock per call (0023 R-8)
        )
    except errors.ScanBounded as e:  # the listing passed its limit: name the word and the limit (0023 R-8)
        return Decision.block("G-FAIL-03", "zouj-ai-sdlc", secret_scan.bounded_reason(e), secret_scan.BOUNDED_PROCEDURE)
    except errors.ListUnusable as e:  # G-FAIL-03 has always named the plugin, not the guard (0020 S43)
        return Decision.block(
            "G-FAIL-03",
            "zouj-ai-sdlc",
            "the secret-read scan failed to run (exit 3), so it fails closed.",
            SCAN_FAIL_PROCEDURE,
            notes=(f"zouj-ai-sdlc: the secret-read scan can't use its pattern list: {e.detail or e}",),
        )
    if why:
        return Decision.block("G-SEC-03", call.hook, why, SCAN_PROCEDURE)
    return ALLOW
