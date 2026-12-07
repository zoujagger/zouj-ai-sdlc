"""The Bash safety, secret and SDLC rules (0023 R-2; was hooks/guard-bash.sh).

The command is normalised as the script did: bash's `$(…)` drops NULs and trailing newlines (`cmd`), then ASCII
whitespace runs become one space (`c`, `tr -s '[:space:]' ' '`), and `u` is `c` without quotes and backslashes. The
patterns are the values bash set from the script's definitions (tests/test_core.py::BashRule proves both the values
and their matching equal to bash's `[[ =~ ]]`), tried in the script's order so the first match reports. The safety and
secret rules run in every repo; G-MERGE-03, G-MERGE-04, the allowance and the test-lock words only in an initialized
one. Like bash's regexec, a few patterns are quadratic in the length of one `;&|`-free run (`git push` repeated); the
one cubic in `re` (re_cred_print's gcloud alternative) is scanned in linear time, and a folded command over 65,536
bytes is G-FAIL-05 before any pattern (0023 S16; the script had no bound).
"""

import os
import re

from .. import errors, paths
from ..lists import ListSet
from ..model import ALLOW, Decision, short
from .common import aiops_enabled, rel_path, test_lock, test_path_hit

HOOK = "guard-bash"
_S = "(^|[ ;&|(])"  # start of a command word
_E = "([ ;&|)]|$)"  # end of a token

REGEXES = {  # name -> the value bash set (guard-bash.sh:61-84), in the script's order
    "re_rm_root": _S + r"rm -[a-zA-Z]*r[a-zA-Z]* (/|~|\$HOME|\.|\*)" + _E,
    "re_force_push": "git push[^;&|]*( --force| -[a-zA-Z]*f[a-zA-Z]*" + _E + "| --mirror" + _E + "| [+][^ ;&|])",
    "re_push_main": "git push[^;&|]*( |:)(main|master)" + _E,
    "re_history": "git (reset --hard|clean -[a-z]*f|filter-branch|filter-repo)",
    "re_bypass": r"(--no-verify|core\.hooksPath|SKIP_STOP_VERIFY=1|--dangerously-skip-permissions)",
    "re_pipe_sh": r"(curl|wget)[^|]*\| ?(sudo )?(ba|z)?sh" + _E,
    "re_cred_print": (
        "(gh auth token|gh auth status[^;&|]*(-t|--show-token)|git( -[cC] [^ ;&|]+)* credential(-[a-z]+)? (fill|get)"
        "|aws configure (get [^;&|]*(secret|token)|export-credentials)|gcloud auth [^;&|]*print-[a-z-]*token"
        "|az account get-access-token|kubectl config view[^;&|]*--raw|docker-credential-[a-z0-9-]+ get|" + _S + "op read)"
    ),
    "re_dump_env": "(" + _S + "printenv|" + _S + "env" + _E + ")",
    "re_dump_env_cmd": "(^|[;&|(`]) ?([^ ;&|]*/)?(printenv|env)" + _E,
    "re_environ": "/proc/[^ ;&|]*/(env|e[^ ;&|/]*[*?[]|[*?[])",
    "re_environ_word": "(^|[ /])environ" + _E,
    "re_environ_path": "/environ" + _E,
    "re_proc_ctx": "(/proc(/|$|[ ;&|])|(^|[ ])proc/|/p[^ /]*[*?[{][^ /]*/|/dev/fd(/|$|[ ;&|]))",
    "re_env_glob": "(^|[ /])[^ ;&|/]*[*?[{]",
    "re_ansi": "[$]'",
    "re_proc_dump": "(grep +-[a-zA-Z]*[rR]|tar +[^;&|]*c|xargs|rsync|cp +-[a-zA-Z]*[rRa])",
    "re_echo_secret": r"echo .*\$[A-Z_]*(KEY|TOKEN|SECRET|PASSWORD)",
    "re_system": _S + "(sudo|mkfs|dd if=|chmod -R 777)" + _E,
    "re_gate": "gh (pr merge|pr review [^;&|]*--approve|release delete|repo delete)",
    "re_lock": r"\.aiops/state/test-lock",
    "re_write_op": "(>|" + _S + "(sed -i|tee|mv|cp|rm|truncate|perl -pi)" + _E + ")",
}
# `c` and `u` hold no newline (tr folded it), so Python's `$` and `.` act as POSIX's here
COMPILED = {name: re.compile(regex) for name, regex in REGEXES.items()}

# re_cred_print's gcloud alternative (`lead[^;&|]*mid[a-z-]*tail`) is cubic in `re` (`[^;&|]*` and `[a-z-]*` overlap
# on a run of `print-`; 0023 S16, review HIGH 1), so decide scans it in one pass and the rest of the constant stays in
# `re`. tests/test_core.py::BashRule proves the scanner equal to bash's `[[ =~ ]]`.
_GCLOUD_ALT = re.compile(r"\|(([A-Za-z0-9 -]+)\[\^;&\|\]\*([a-z-]+)\[a-z-\]\*([a-z-]+))(?=[|)])")
_RUN = re.compile("[^;&|]+")
_STRETCH = re.compile("[a-z-]+")


def _depths(regex):
    """{position: group depth before it} for each position outside escapes and bracket classes, and the end."""
    out, depth, i = {}, 0, 0
    while i < len(regex):
        out[i] = depth
        ch = regex[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[":
            i = regex.index("]", i + 2 if regex.startswith("[^", i) else i + 1) + 1
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        i += 1
    out[len(regex)] = depth
    return out


def gcloud_parts(regex):
    """(the alternative's text, `regex` without it, (lead, mid, tail)) for the one alternative of the shape
    `lead[^;&|]*mid[a-z-]*tail` in `regex`'s one outer group. Any other shape raises: the scanner only knows this."""
    depth = _depths(regex)
    outer = regex.startswith("(") and depth[len(regex)] == 0 and min(v for k, v in depth.items() if 0 < k < len(regex)) == 1
    found = [m for m in _GCLOUD_ALT.finditer(regex) if depth.get(m.start()) == 1]
    if not outer or len(found) != 1:
        raise ValueError(f"the scanner can't read {regex!r}")
    m = found[0]
    return m.group(1), regex[: m.start()] + regex[m.end() :], (m.group(2), m.group(3), m.group(4))


GCLOUD_REGEX, _CRED_REST, GCLOUD_LITERALS = gcloud_parts(REGEXES["re_cred_print"])
_CRED_REST_RE = re.compile(_CRED_REST)


def gcloud_scan(s):
    """Whether bash's `[[ s =~ GCLOUD_REGEX ]]` matches, in O(len(s)). In each `;&|`-free run only its first `lead`
    counts (any later one allows less); after it, `mid[a-z-]*tail` lies inside one `[a-z-]` stretch (mid and tail are
    `[a-z-]` text), so it matches iff the stretch's first `mid` is followed by a `tail` in that stretch."""
    lead, mid, tail = GCLOUD_LITERALS
    for run in _RUN.finditer(s):
        i = s.find(lead, run.start(), run.end())
        if i < 0:
            continue
        for st in _STRETCH.finditer(s, i + len(lead), run.end()):
            p = s.find(mid, st.start(), st.end())
            if p >= 0 and s.find(tail, p + len(mid), st.end()) >= 0:
                return True
    return False


# Environment dumps (0026 R-3): `export`, `declare`, `typeset`, `set` and `ps e` that print the whole environment. A
# scanner of its own, not a REGEXES entry (those are bash's proven values). `u` is folded to single spaces and has no
# quotes, so one token pass reads it: a word, or one of `;|&()` or a backtick; an `&` next to `<`/`>` stays in its
# redirection word (`2>&1`, `&>f`). Linear: each token is looked at once, and each word's own checks are bounded by the
# word.
_DUMP_HINT = re.compile(r"\b(export|declare|typeset|set|ps)\b")
_TOKEN = re.compile(r"(?:[^ ;|()`&]|(?<=[<>])&|&(?=>))+|[;|()`&]")
_ASSIGN = re.compile(r"[A-Za-z_]\w*(\[[^]]*\])?\+?=")
_SHELL_C = re.compile(r"-\w*c")  # a shell's -c (`bash -c`, `sh -lc`): the next word is a command word
_REDIR = re.compile(r"\d*(&>>|&>|>>|>&|>\||<>|<<<|<<-|<<|<&|>|<)")
_SEPS = frozenset(";|&(`{")  # a command word follows; `{` only as a word of its own
_PREFIXES = frozenset(("then", "do", "else", "if", "elif", "while", "until", "!", "builtin", "command", "eval", "exec"))
PS_VALUE = frozenset((
    "-o", "-O", "-p", "-q", "-u", "-U", "-g", "-G", "-t", "-C", "-s", "--format", "--sort", "--pid", "--ppid", "--user",
    "--group", "--tty", "--sid", "--cols", "--rows", "--quick-pid",
))  # fmt: skip
PS_BSD_VALUE = frozenset("oOpqtU")  # BSD letters taking the next word (`ps o user`); BSD `u` takes none


def _operands(args):
    """The words after the command word, without redirections (`>f`, `2>&1`, and `>`'s next word)."""
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        m = _REDIR.match(a)
        if m:
            skip = m.end() == len(a)
            continue
        out.append(a)
    return out


def _ps_dumps(ops):
    """`ps` with the BSD `e` letter (`ps e`, `ps aeux`) or `-E`; option values (`-o user`, `ps o user`) are skipped."""
    skip = False
    for a in ops:
        if skip:
            skip = False
        elif a.startswith("--"):
            skip = a in PS_VALUE
        elif a.startswith("-"):
            for k, ch in enumerate(a[1:], 1):
                if ch == "E":
                    return True
                if "-" + ch in PS_VALUE:  # the rest of the word is its value, or else the next word is
                    skip = k == len(a) - 1
                    break
        elif a.isascii() and a.isalpha():
            for k, ch in enumerate(a):
                if ch == "e":
                    return True
                if ch in PS_BSD_VALUE:
                    skip = k == len(a) - 1
                    break
    return False


def _dumps(word, args):
    ops = _operands(args)
    if word == "set":
        return not ops
    if word == "export":
        return all(a.startswith("-") for a in ops)  # no name: `export`, `export -p`
    if word in ("declare", "typeset"):
        if any(not a.startswith(("-", "+")) for a in ops):
            return False  # a name: `declare -p FOO`, `declare -a arr`
        opts = [a for a in ops if a != "--"]
        return not opts or any("p" in a[1:] or "x" in a[1:] for a in opts)
    return _ps_dumps(ops)


def _env_dump(u):
    """True for a command that prints the whole environment: `export`/`export -p` (options only), `declare`/`typeset`
    bare or with only options holding p or x, a bare `set`, `ps` with the BSD `e` letter or `-E`, each in a command
    word's position (the start, after `;&|(`, an opening backtick, a `{`, a keyword, `!`, `builtin`, `command`,
    `eval`, `exec`, an assignment, or a `-c` word such as a shell's). Linear: one token pass."""
    if not _DUMP_HINT.search(u):
        return False
    toks = [m.group() for m in _TOKEN.finditer(u)]
    n, i = len(toks), 0
    pos, backtick = True, False
    while i < n:
        t = toks[i]
        if t == ")":
            pos = False  # the words after `$(…)` belong to the outer command
        elif t == "`":
            backtick = not backtick
            pos = backtick  # an opening backtick starts a command, a closing one doesn't
        elif t in _SEPS:
            pos = True
        elif pos and (t in _PREFIXES or _ASSIGN.match(t)):
            pass
        elif pos:
            pos = False
            base = t.rsplit("/", 1)[-1]
            if t in ("export", "declare", "typeset", "set") or base == "ps":
                j = i + 1
                while j < n and toks[j] not in _SEPS and toks[j] not in ")`":
                    j += 1
                if _dumps("ps" if base == "ps" else t, toks[i + 1 : j]):
                    return True
                i = j
                continue
        elif _SHELL_C.fullmatch(t):
            pos = True
        i += 1
    return False

DEFAULT_PROCEDURE = "explain why this is needed and ask the human to run it themselves."
ENV_PROCEDURE = (
    "read the one variable you need by a name that isn't secret, or check that it's set ([ -n \"$VAR\" ])."
)
SCAN_PROCEDURE = "use .env.example / documentation for names; never read real secrets into the session."
SCAN_FAIL_PROCEDURE = (
    "install python3 >= 3.9, or tell the human; the error above names the cause (also a secret-paths list that can't "
    "be used: the plugin's missing, or one that isn't a regular file)."
)
MAX_WORD = 4096
MAX_BYTES = 65536  # the raw command before any parsing (0025 R-2; folding only shrinks it), as guard-deploy's
_SPACE = re.compile("[ \t\n\v\f\r]+")  # tr's [:space:], byte-based: ASCII only
_UNQUOTE = str.maketrans("", "", "\"'\\")
_WORD_BREAKS = str.maketrans("<>|&;()", "       ")


def forms(content):
    """(cmd, c, u): the command as bash's `$(…)` gave it (NULs dropped, then trailing newlines), whitespace folded, and
    that without quotes and backslashes."""
    cmd = content.replace("\x00", "").rstrip("\n")
    c = _SPACE.sub(" ", cmd)
    return cmd, c, c.translate(_UNQUOTE)


def _m(name, text):
    if name == "re_cred_print":  # its gcloud alternative by the scanner, the rest in `re` (0023 S16)
        return _CRED_REST_RE.search(text) is not None or gcloud_scan(text)
    return COMPILED[name].search(text) is not None


def _block(rule, reason, procedure=DEFAULT_PROCEDURE):
    return Decision.block(rule, HOOK, reason, procedure)


def _dump_block(u):
    """G-ENV-03 for an environment dump (0026 R-3), never `heuristic`: no allowance lifts it (ADR 0002)."""
    if _env_dump(u):
        return _block("G-ENV-03", "dumping the environment can print secrets", ENV_PROCEDURE)
    return None


def _allowed(root, rule, cmd):
    """The human listed this exact command for this heuristic rule (imported here: only a block path pays for it).
    Any failure means no allowance (as the shell guard's allowance did)."""
    try:
        from ... import rules

        return bool(rules.allowed(root, rule, cmd))
    except Exception:  # noqa: BLE001 - a broken allowance never lifts a rule
        return False


def _scan(call, lists):
    """The secret-read scan in-process with the call's lists, home and clock: a block, or None."""
    from ... import secret_scan

    try:
        lists.entries("secret-paths")  # read first, as the scan always did: an unusable list fails it
        why = secret_scan.check_shell(
            call.content, call.cwd, call.scan_root, lists, home=call.home,
            deadline=lists.started + secret_scan.SCAN_SECONDS,
        )  # fmt: skip
    except errors.ScanBounded as e:  # 0023 R-8: name the word and the limit
        return Decision.block("G-FAIL-03", "zouj-ai-sdlc", secret_scan.bounded_reason(e), secret_scan.BOUNDED_PROCEDURE)
    except errors.ListUnusable as e:  # G-FAIL-03 has always named the plugin, not the guard (0020 S43)
        note = f"zouj-ai-sdlc: the secret-read scan can't use its pattern list: {e.detail or e}"
        return _scan_failed(3, note)
    except Exception as e:  # noqa: BLE001 - the scan's own failure: the shell guard saw python exit 1
        return _scan_failed(1, f"zouj-ai-sdlc: the secret-read scan failed: {type(e).__name__}: {e}")
    if why:
        return _block("G-SEC-03", why, SCAN_PROCEDURE)
    return None


def _scan_failed(status, note):
    return Decision.block(
        "G-FAIL-03", "zouj-ai-sdlc", f"the secret-read scan failed to run (exit {status}), so it fails closed.",
        SCAN_FAIL_PROCEDURE, notes=(note,),
    )  # fmt: skip


def _blen(text):
    return len(text.encode("utf-8", "surrogatepass"))


def _lock_words(root, lists, u):
    """G-TEST-02 for the first word that is a test path, as written or with `..`/`.`/`//` removed from the root."""
    lists.entries("test-paths")  # both lists read before any word, once per call (0020 S29): unusable is G-FAIL-06
    for tok in u.translate(_WORD_BREAKS).split(" "):
        if not tok:
            continue
        if _blen(tok) > MAX_WORD:  # before the prefix strip and the list match (0020 S28, S36)
            return _block(
                "G-FAIL-05",
                f"a word of the command is too long to check (over {MAX_WORD} bytes): '{short(tok)}', so it fails closed.",
                "split the command, or write long content to a file with the Write tool first.",
            )
        hit = test_path_hit(lists, rel_path(tok, root))
        if not hit and (".." in tok or "/./" in tok or "//" in tok):  # also from the root, as text (0020 S35)
            lex = tok if tok.startswith("/") else f"{root}/{tok}"
            try:
                lex = paths.lexical_path(lex, root)
            except errors.PathUnresolvable as e:
                raise errors.PathUnresolvable(e.path, e.reason, shown=tok) from None
            hit = test_path_hit(lists, lex[len(root) + 1 :] if lex.startswith(root + "/") else lex)
        if hit:
            return _block(
                "G-TEST-02",
                f"test files are locked during /zouj-ai-sdlc:fix ({short(tok)})",
                "change production code only; the approved failing test defines done.",
            )
    return None


def decide(call):
    if call.action != "shell":
        raise ValueError(f"guard-bash has no rule for the action '{call.action}'")
    root = call.project_root
    if _blen(call.content) > MAX_BYTES:  # the raw command, before `forms` folds it (0025 R-2): no parse is unbounded
        return _block(
            "G-FAIL-05", f"the command is too long to check (over {MAX_BYTES} bytes), so it fails closed.",
            "split the command, or write long content to a file with the Write tool first.",
        )  # fmt: skip
    cmd, c, u = forms(call.content)  # folding only shrinks the command: the raw cap above bounds `c` too (0025 S12)
    enabled = aiops_enabled(root)

    def heuristic(rule, reason, procedure=DEFAULT_PROCEDURE):
        if enabled and _allowed(root, rule, cmd):
            return None  # only this rule is lifted; the checks below still run
        return _block(rule, reason, procedure)

    if _m("re_rm_root", c):
        return _block("G-BASH-02", "recursive delete of root/home/cwd", "name the paths to remove.")
    if _m("re_force_push", u):
        return _block("G-BASH-03", "force push", "create a new commit (or git revert) and push normally.")
    if enabled and _m("re_push_main", u):
        return _block("G-MERGE-03", "direct push to main/master", "push a feature branch and open a PR (/zouj-ai-sdlc:pr).")
    if _m("re_history", c):
        return _block("G-BASH-04", "history/worktree destruction", "use git revert or git stash; ask the human if history must change.")
    if _m("re_bypass", c):
        return _block("G-BASH-05", "attempt to bypass hooks or permissions", "fix what the hook reports; ask the human if a hook is wrong.")
    if _m("re_pipe_sh", c):
        return _block("G-BASH-06", "piping remote script to shell", "download the script, show it for review, then run it.")
    lists = ListSet(call.plugin_root, call.scan_root)
    d = _scan(call, lists)
    if d is not None:
        return d
    if _m("re_cred_print", u):
        return _block(
            "G-ENV-01", "printing credentials into the session",
            "use the tool's own auth (gh, git, aws) without printing the token; never read real secrets.",
        )  # fmt: skip
    if _m("re_echo_secret", c):  # the secret rule first: a command matching both reports the id never allowed
        return _block(
            "G-ENV-04", "echoing a secret-named variable prints a credential",
            "check that it's set without printing it ([ -n \"$VAR\" ]).",
        )  # fmt: skip
    if (
        _m("re_environ", u)
        or _m("re_environ_path", u)
        or (_m("re_proc_ctx", u) and (_m("re_environ_word", u) or _m("re_env_glob", u) or _m("re_proc_dump", u) or _m("re_ansi", c)))
    ):  # fmt: skip
        return _block("G-ENV-05", "reading a process environment prints every secret in it", ENV_PROCEDURE)
    if _m("re_dump_env", c) or _m("re_dump_env_cmd", u):
        d = heuristic("G-ENV-03", "dumping the environment can print secrets", ENV_PROCEDURE)
        if d is not None:
            return d
    if _m("re_system", c):
        d = heuristic("G-BASH-07", "privileged or dangerous system command")
        if d is not None:
            return d
    if enabled and _m("re_gate", c):
        return _block(
            "G-MERGE-04", "merging/approving/deleting is a human gate",
            "a CODEOWNER approves and merges the PR (state 5 is the human's decision); the agent never approves its own work.",
        )  # fmt: skip
    if not enabled:
        return _dump_block(u) or ALLOW
    # the test lock: released only by the Stop hook (make check green) or a human
    if _m("re_lock", c) and _m("re_write_op", c):
        return _block("G-TEST-01", "modifying the test lock", "fix the code until make check passes; the Stop hook releases the lock.")
    if os.path.isfile(test_lock(root)) and _m("re_write_op", c):
        # a ListSet of their own, made after the scan: the lock words get a fresh 10 s, as main ran them in their own
        # process; sharing the scan's gave G-FAIL-06 on a slow host (0023 S18, review MEDIUM 2)
        d = _lock_words(root, ListSet(call.plugin_root, root), u)
        if d is not None:
            return d
    return _dump_block(u) or ALLOW
