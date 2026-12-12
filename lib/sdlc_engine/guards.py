"""PreToolUse decisions. Each check returns None (allow) or a block message stating the reason and the procedure.

Rules (only in repos initialized with `.aiops/`):
  * Artifacts: agents create them as Draft, in order (spec needs an approved intent, plan an approved spec,
    review an approved plan), and never write a gate status or `approved-*` fields.
  * Read-only lock: in states 1-3 (and with no active intent) nothing outside `.aiops/` and the exempt globs
    may be written, by Edit/Write or by shell commands.
  * Always: no shell writes to artifacts or `.aiops/config|state`, no forged approvals, no merging into main.
"""

import bisect
import contextvars
import fnmatch
import os
import posixpath
import re
import shlex
import signal
import subprocess
import threading
import time
from fnmatch import fnmatchcase
from pathlib import Path

from . import artifacts as A
from . import secret_scan
from .core import errors
from .core.model import short as _short
from .shell import RESET, flatten_substitutions, join_tokens, proc_cwd_text, scoped_segments, segments, tokenize
from .machine import (
    GIT,
    PLUGIN_ROOT,
    SCHEMAS,
    active_dir,
    config,
    current_branch,
    evaluate,
    gate,
    git,
    glob_hit,
    glob_hit_ci,
    globs,
    initialized,
    lock,
    phrase,
    project_root,
)

ARTIFACT_RE = re.compile(r"^\.aiops/(\d{4}-[a-z0-9-]+)/(intent|spec|plan|review)\.md$")
GUARDED_RE = re.compile(r"^\.aiops/(config(/|\.json$)|state(/|$)|install-state\.json$)")
INTENT_TREE_RE = re.compile(r"^\.aiops(/\d{4}-[a-z0-9-]+(/.*)?)?$")
INTENT_DIR_RE = re.compile(r"^\.aiops/(\d{4}-[a-z0-9-]+)(/|$)")  # an intent folder, by name


def _aiops_protected(rel):
    """`.aiops` itself, an intent folder or anything in it, or engine state/config: never a shell target. Compared
    literally and casefolded (0026 R-4, ADR 0005): `.AIOPS` is `.aiops` on a case-insensitive filesystem."""
    return any(bool(INTENT_TREE_RE.match(r) or GUARDED_RE.match(r)) for r in (rel, rel.casefold()))


def _in_git_dir(rel):
    """`.git` or a path in it, compared casefolded (0026 R-4): `.GIT/config` is `.git/config` on macOS/Windows."""
    folded = rel.casefold()
    return folded == ".git" or folded.startswith(".git/")


def _block(rule_id, reason, procedure):
    """The block message: the rule id (defaults/rules), the reason and the procedure."""
    return f"BLOCKED [{rule_id}] by zouj-ai-sdlc: {reason}\nProcedure: {procedure} (details: `sdlc why {rule_id}`)"


def lock_procedure(st):
    if st is None:
        return "start from an intent: run /zouj-ai-sdlc:intent (or `sdlc use NNNN` to resume one)."
    if st.state in (1, 2, 3):
        kind = ("intent", "spec", "plan")[st.state - 1]
        return (
            f"you are in a read-only state. Finish {kind}.md under {st.dir.name}/, then stop and ask the human "
            f"to type `{phrase(kind, st.id)}`. Code is unlocked only after `Plan Approved`."
        )
    return "this intent is finished. Start a new one with /zouj-ai-sdlc:intent."


PATH_BYTES = 4096  # PATH_MAX: the OS refuses a longer path (ENAMETOOLONG), so no real command needs one (0025 S13)
PATH_LIMIT = f"{PATH_BYTES:,} bytes per path"


def _path_capped(p, word):
    """Refuse a path over PATH_BYTES before resolving it (0025 S13): resolution walks a path component by component,
    so a 32 KB path cost seconds, and a dozen held pre-bash past the hook timeout."""
    if len(os.fsencode(str(p))) >= PATH_BYTES:  # PATH_MAX counts the terminating NUL: 4,095 bytes is the longest
        raise errors.ScanBounded(str(word if word is not None else p)[:80], PATH_LIMIT)


def _realpath(p, word=None):
    """os.path.realpath, after the path cap."""
    _path_capped(p, word)
    return os.path.realpath(p)


def _resolved(p, word=None):
    """Path(p).resolve(), after the path cap."""
    _path_capped(p, word)
    return Path(p).resolve()


def _rel(root, path, cwd):
    p = Path(path).expanduser()
    p = (Path(cwd) / p) if not p.is_absolute() else p
    try:
        return _resolved(p).relative_to(root).as_posix()
    except ValueError:
        return None  # outside the project: not this repo's application code


# ---------------------------------------------------------------- Edit / Write / MultiEdit


def simulate(tool, ti, path):
    """The file content after the tool runs, or None if it can't be predicted (the tool will fail anyway)."""
    if tool == "Write":
        return ti.get("content", "")
    current = path.read_text() if path.is_file() else ""
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if old not in current:
            return None
        current = current.replace(old, new) if e.get("replace_all") else current.replace(old, new, 1)
    return current


def check_edit(data):
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    cwd = data.get("cwd") or "."
    root = project_root(cwd)
    if not initialized(root):
        return None
    if _in_plugin(path, cwd, root):
        return _block(
            "G-TOOL-01",
            f"'{path}' is inside the installed plugin, which the human runs to approve.",
            "change the plugin through its own repo.",
        )
    rel = _rel(root, path, cwd)
    if rel is None:
        return None
    folded = rel.casefold()
    if GUARDED_RE.match(rel) or GUARDED_RE.match(folded):
        return _block(
            "G-ART-01",
            f"'{rel}' is engine state or human-owned configuration.",
            "propose the change in chat; a human edits .aiops/config. State changes go through `sdlc`.",
        )
    if INTENT_TREE_RE.match(folded) and not rel.startswith(".aiops/"):  # 0026 R-4: the literal exemption below
        return _block(
            "G-ART-01",
            f"'{rel}' is a case variant of .aiops/ (an intent folder or its artifacts): on a case-insensitive "
            "filesystem it is the same file, outside the artifact checks.",
            "edit the lower-case path (.aiops/…), so the artifact checks see the change.",
        )
    folded_dir, literal_dir = INTENT_DIR_RE.match(folded), INTENT_DIR_RE.match(rel)
    if (ARTIFACT_RE.match(folded) and not ARTIFACT_RE.match(rel)) or (  # 0026 S12 (H-2): PLAN.md, 0001-CSV-EXPORT/
        folded_dir and (not literal_dir or literal_dir.group(1) != folded_dir.group(1))
    ):
        return _block(
            "G-ART-01",
            f"'{rel}' is a case variant of an intent folder or artifact under .aiops/: on a case-insensitive "
            "filesystem it is the same file, outside the artifact checks.",
            "edit the lower-case path (.aiops/NNNN-slug/intent.md, spec.md, plan.md, review.md), so the artifact "
            "checks see the change.",
        )
    m = ARTIFACT_RE.match(rel)
    if m:
        new = simulate(data.get("tool_name", ""), ti, root / rel)
        return None if new is None else check_artifact(root / ".aiops" / m.group(1), m.group(2), new)
    if rel.startswith(".aiops/") or glob_hit(rel, globs(root, "readonly-exempt")):
        return None
    locked, reason, st = lock(root)
    if locked:
        return _block("G-LOCK-01", f"cannot edit '{rel}': {reason}.", lock_procedure(st))
    return None


def check_artifact(d, kind, new_text):
    schema = SCHEMAS[kind]
    ident = d.name[:4]
    path = d / f"{kind}.md"
    new = A.parse(new_text)
    gate_value = schema["gate"]
    if new.get("id") and new.get("id") != ident:
        return _block(
            "G-ART-02",
            f"`id: {new.get('id')}` in {kind}.md must match its folder ({ident}).",
            "keep `id` equal to the folder number; artifacts can't be moved between intents.",
        )
    if not path.is_file():
        if schema["requires"]:
            ok, why = gate(d, schema["requires"])
            if not ok:
                req = schema["requires"]
                return _block(
                    "G-GATE-01",
                    f"{kind}.md needs an approved {req}.md first ({req}.md: {why}).",
                    f"finish {req}.md and ask the human to type `{phrase(req, ident)}`.",
                )
        if gate_value and new.get("status") not in ("", "Draft"):
            return _block(
                "G-GATE-02",
                f"a new {kind}.md must start as `status: Draft`.",
                "write it as Draft; the human approves it by typing the approval phrase.",
            )
        if any(new.get(f) for f in A.APPROVAL_FIELDS):
            return _block(
                "G-GATE-03",
                "approved-* fields are written only by a human approval.",
                "leave them out; they are stamped when the human approves.",
            )
        return None
    old = A.parse(path.read_text())
    if old.get("id") != new.get("id"):
        return _block("G-ART-03", f"`id` in {kind}.md can't be changed.", "keep `id` equal to the folder number.")
    for f in A.APPROVAL_FIELDS:
        if old.get(f) != new.get(f):
            return _block(
                "G-GATE-04",
                f"`{f}` in {kind}.md can only be written by a human approval.",
                f"leave approval fields untouched. The human types `{phrase(kind, ident)}`."
                if gate_value
                else "leave approval fields untouched.",
            )
    if gate_value and new.get("status") != old.get("status") and new.get("status") != "Draft":
        return _block(
            "G-GATE-05",
            f"setting {kind}.md to `status: {new.get('status')}` is a human decision.",
            f"stop and ask the human to type `{phrase(kind, ident)}` in the prompt."
            if new.get("status") == gate_value
            else "only `Draft` may be set by the agent.",
        )
    return None


# ---------------------------------------------------------------- Bash

PREFIXES = {
    "sudo",
    "command",
    "env",
    "nohup",
    "time",
    "exec",
    "builtin",
    "xargs",
    "then",
    "do",
    "else",
    "if",
    "while",
    "until",
    "!",
    "{",
}  # a stray `!`/`{` is stripped, never the command word (0005 review round 6)
ALL_TARGETS = {"rm", "rmdir", "touch", "mkdir", "truncate", "tee", "shred", "unlink"}
DEST_TARGET = {"cp", "ln", "install", "rsync", "scp"}
INPLACE = {"sed", "perl", "ruby", "gsed"}
PKG = {
    "npm": {"install", "i", "add", "ci", "uninstall", "remove", "rm", "update", "up", "upgrade", "link"},
    "pnpm": {"install", "i", "add", "remove", "rm", "update", "up", "upgrade", "link"},
    "yarn": {"", "install", "add", "remove", "upgrade", "up"},
    "bun": {"install", "i", "add", "remove", "update"},
    "pip": {"install", "uninstall"},
    "pip3": {"install", "uninstall"},
    "uv": {"add", "remove", "sync", "pip", "lock"},
    "poetry": {"add", "remove", "install", "update", "lock"},
    "go": {"get"},
    "cargo": {"add", "remove", "install", "update"},
    "gem": {"install", "uninstall"},
    "bundle": {"install", "add", "update"},
    "composer": {"require", "install", "update", "remove"},
}
GIT_LOCKED = {
    "apply",
    "am",
    "cherry-pick",
    "merge",
    "rebase",
    "revert",
    "pull",
    "restore",
    "rm",
    "mv",
    "clean",
    "reset",
    "stash",
}
GIT_MAIN_FORBIDDEN = {"merge", "rebase", "cherry-pick", "am"}
GIT_TREE_WRITERS = {"rm", "mv", "checkout", "restore", "reset", "clean", "stash"}
MAKE_WRITERS = {"format", "fmt", "fix", "generate", "gen", "migrate", "codegen"}
HUMAN_SUBS = r"(approve|close|unlock|hook|legacy-approvals)"
# Commands that run their arguments as a command; any literal words (options, durations) may follow them. Shells
# count only with -c (`sh script.sh $x hook` runs a script, not $x).
WRAPPER_WORDS = {
    "sudo",
    "doas",
    "command",
    "exec",
    "env",
    "nohup",
    "time",
    "builtin",
    "xargs",
    "eval",
    "nice",
    "timeout",
    "stdbuf",
    "setsid",
    "ionice",
    "chrt",
    "taskset",
    "unbuffer",
    "watch",
    "flock",
    "trap",
    "coproc",
    "strace",
    "ltrace",
    "parallel",
    "busybox",
    "then",
    "do",
    "else",
    "while",
    "until",
    "if",
    "elif",
    "!",
    "{",
}
WRAPPERS = (
    r"(sudo|doas|command|exec|env|nohup|time|builtin|xargs|eval|nice|timeout|stdbuf|setsid|ionice|chrt|"
    r"taskset|unbuffer|watch|flock|trap|coproc|strace|ltrace|parallel|python[\d.]*)"
)
SHELLS_RE = r"(ba|z|da|k|fi|a|mk|ya|c|tc)?sh"  # one shell list (r14/r15): ash, mksh, yash, csh, tcsh too
SHELL_C = rf"((busybox|su)\s+)?(\S*/)?{SHELLS_RE}\s+(-\S+\s+)*?-\w*c|script\s+(-\S+\s+)*?-\w*c|su\s+(-\S+\s+)*?-c"
CMD_POS = (
    rf"(^|[;&|()`\n{{!]|\b(then|do|else|while|until|if|elif|coproc)\s)\s*"
    rf"(((\S*/)?{WRAPPERS}|{SHELL_C})(\s+[^\s$`;&|]+)*?\s+|\w+=\S*\s+)*"
)
SHELL_FED_RE = re.compile(
    rf"\|\s*(\S*/)?((busybox|su)\s+)?{SHELLS_RE}\b|\b(source|\.)\s+(<\(|/dev/stdin|/dev/fd|/proc/)"
)
HUMAN_WORD_RE = re.compile(rf"(^|[\s=;&|(]|:-){HUMAN_SUBS}(\s|$|[;&|)}}])")  # also a `${x:-approve}` default
ENGINE_RES = (  # matched against the command with quotes and backslashes removed, so `"sdl\c"` reads `sdlc`
    re.compile(rf"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*{HUMAN_SUBS}\b"),
    re.compile(rf"{CMD_POS}[^\s;&|]*[$`][^\s;&|]*\s+{HUMAN_SUBS}\b"),  # dynamic command word: $s, ${s}lc, $(…)
    re.compile(rf"{CMD_POS}(\$\([^)]*\)|`[^`]*`)\S*\s+{HUMAN_SUBS}\b"),  # $(which sdlc) hook, `which sdlc` close
    re.compile(r"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*\S*[$`]"),  # dynamic subcommand: sdlc $x, sdlc $(…)
    re.compile(r"(\bfunction\s+\w+|\b\w+\s*\(\s*\))\s*\{[^}]*\bsdlc\b"),  # a function wrapping sdlc
    re.compile(r"\balias\s+\w+=\S*\bsdlc\b"),
    re.compile(r"\bxargs\b[^;&|\n]*\bsdlc\b"),
    re.compile(r"\b(cp|install|rsync|ln|mv|scp)\b[^;&|\n]*(\bbin/sdlc\b|\bsdlc_engine\b)"),  # copying the engine
    re.compile(r"\b(cat|tee)\b[^;&|\n]*(\bbin/sdlc\b|\bsdlc_engine\b)[^;&|\n]*>"),
    re.compile(r"-m\s+sdlc_engine\b|\bsdlc_engine\.|\b(import|from)\s+sdlc_engine\b"),
)
SHELL_PREFIX = rf"(\S*/)?((busybox|su)\s+)?{SHELLS_RE}\s+(-o\s+\S+\s+|[-+]\S+\s+)*|(source|\.)\s+"
ENGINE_SH_RE = re.compile(  # 0007 r8: a run of a script named engine.sh; _plugin_engine_sh decides if it's ours
    rf"{CMD_POS}({SHELL_PREFIX})?"
    rf"(?P<path>[^\s;&|()<>]*(engine\.sh|[*?\[{{$])[^\s;&|()<>]*)"  # r11: a glob or variable in the name too
)
ENGINE_EVENTS = r"(prompt|pre-bash|pre-edit|post-edit|session-start)"
ENGINE_EVENT_RE = re.compile(  # 0007 r12: whatever its name, a script run with an engine event as its first argument
    rf"{CMD_POS}(?P<sh>{SHELL_PREFIX})?(?P<path>[^\s;&|()<>]+)\s+{ENGINE_EVENTS}(?=\s|$|[;&|)<>])"
)
DIR_ELSEWHERE_RE = re.compile(r"\bCDPATH\b|\benv\b[^;&|\n]*\s(-C|--chdir\b)")  # r11: cd/pushd aren't the only ways
DIR_CMD_RE = re.compile(r"(^|[\s;&|(])(?P<cmd>cd|pushd|popd)(?P<args>(\s+[^\s;&|)<>]+)*)")
CD_OPTION_RE = re.compile(r"^-[LPe@]+$")
SHELL_RUN_RE = re.compile(  # 0007 r13: a shell or source and the rest of its simple command, whatever its options
    rf"{CMD_POS}(?P<sh>(\S*/)?((busybox|su)\s+)?{SHELLS_RE}|source|\.)(?P<rest>(\s+[^;&|\n]*)?)"
)
PLUGIN_DIR_RE = re.compile(r"CLAUDE_PLUGIN_ROOT|\.claude/plugins/")
UNREADABLE_PATH_RE = re.compile(r"CLAUDE_PLUGIN_ROOT|\.claude/plugins/|[$`*?\[{]")  # the plugin's, or unreadable
TRAILER_RE = re.compile(r"AIOps-Approval\s*:")
FORMAT_TRAILER_RE = re.compile(r"AIOps-\S*[%$]\S*:|\w+=\S*AIOps-")  # printf 'AIOps-%s:', AIOps-$x:, m=AIOps-…
MARKERS = r"(CLAUDECODE|CLAUDE_CODE_CHILD_SESSION)"
ENV_RES = (
    re.compile(rf"(?<![\w$]){MARKERS}="),  # an assignment, not `[ $CLAUDECODE = 1 ]`
    re.compile(rf"\bunset\b[^;&|\n]*\b{MARKERS}\b"),
    re.compile(rf"(\s-u\s*|--unset[=\s]+){MARKERS}\b"),
    re.compile(r"\benv\s+(-\S+\s+)*(-i|--ignore-environment|-)(\s|$)"),
    re.compile(rf"\b(export|declare|typeset|readonly|local)\b[^;&|\n]*\b{MARKERS}\b"),  # export -n, declare +x, …
    # computed marker names: `unset ${a}CODE`, `unset CLAUDE{CODE,}`, `unset CLAUDE*`, printf-built `CLAUDE%s`
    re.compile(r"\bunset\b[^;&|\n]*\s(\$|[^\s$\[]*[{*?%])"),
    re.compile(r"\benv\b[^;&|\n]*\s(-u\s*|--unset[=\s]+)(\$|[^\s$]*[{*?%])"),
    re.compile(r"\b(export|declare|typeset)\b[^;&|\n]*\s(-n|\+x)\b[^;&|\n]*\s(\$|[^\s$]*[{*?%])"),
    re.compile(r"\bexec\s+-\w*c"),  # bash's own empty-environment exec
)


SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "ash", "mksh", "yash", "csh", "tcsh"}


ENGINE_MENTIONS = 1024
ENGINE_MENTIONS_LIMIT = f"{ENGINE_MENTIONS:,} engine.sh mentions"


def _plugin_engine_sh(plain, cwd):
    """True when the command may run the plugin's hooks/engine.sh (0007 r8-r12). It fails closed. A script run with
    an engine event as its first argument (`prompt`, `pre-bash`, …), or named engine.sh, runs only when its path is
    literal and, from the cwd and every `cd`/`pushd` before it, resolves to an existing file that is neither the
    plugin's nor byte-equal to it. A bare name with no `/` before an event is a PATH command (`make prompt`). The
    plugin's directory, a variable, a glob, `popd`, `cd -`, a bare `cd`, `CDPATH`, `env -C` or an unknown home counts
    as the plugin's; so does any name that could expand to engine.sh (`engine.s?`)."""
    ours_path = _resolved(PLUGIN_ROOT / "hooks" / "engine.sh")
    try:
        ours = ours_path.read_bytes()
    except OSError:
        ours = None
    home = str(Path.home())
    if plain.count("engine.sh") > ENGINE_MENTIONS:  # 0025 S16: each mention resolves a path
        raise errors.ScanBounded("engine.sh", ENGINE_MENTIONS_LIMIT)
    cds, ends, bases, elsewhere = [], [], [Path(cwd)], []  # read on the first mention, once (0025 S16): one forward
    # pass over the cds, bases[k] the directory after the first k (None once one is unknown), extended on demand

    def step(base, c):
        """The directory after cd/pushd/popd `c` from `base`; None when the parser can't know it."""
        if base is None:
            return None
        args = [w for w in c.group("args").split() if w != "--" and not CD_OPTION_RE.match(w)]
        args = [w for w in args if not re.match(r"^[0-9]*[<>]", w) and w not in ("/dev/null",)]
        if c.group("cmd") == "popd" or not args or args[0].startswith(("-", "+")):
            return None  # back to a directory the parser didn't see
        d = re.sub(r"^\$(HOME\b|\{HOME\})", lambda _: home, args[0])
        if UNREADABLE_PATH_RE.search(d):
            return None
        try:
            d = Path(d).expanduser()
        except RuntimeError:  # an unknown ~user
            return None
        if len(os.fsencode(str(base))) + 1 + len(os.fsencode(str(d))) >= PATH_BYTES:
            raise errors.ScanBounded(args[0][:80], PATH_LIMIT)
        return base / d

    def base_at(start):
        """The directory a mention at `start` runs in: every cd that ends before it, as `plain[:start]` reads them."""
        if not elsewhere:
            cds.extend(DIR_CMD_RE.finditer(plain))
            ends.extend(c.end() for c in cds)
            elsewhere.append(bool(DIR_ELSEWHERE_RE.search(plain)))
        k = bisect.bisect_right(ends, start)
        while len(bases) <= k:
            bases.append(step(bases[-1], cds[len(bases) - 1]))
        base = bases[k]
        if k < len(cds) and cds[k].start() < start:  # a cd cut by the mention: read as plain[:start] reads it
            cut = DIR_CMD_RE.match(plain, cds[k].start(), start)
            if cut:
                base = step(base, cut)
        return base

    def ours_or_unreadable(path, start):
        secret_scan._check_time(_deadline(), path)  # per mention (0025 S16)
        if UNREADABLE_PATH_RE.search(path):
            return True
        try:
            base = base_at(start)
            if elsewhere[0]:  # CDPATH, env -C: a directory the parser can't follow
                return True
            if base is None:
                return True
            target = _resolved(base / Path(path).expanduser())
            return target == ours_path or not target.is_file() or same_as_ours(target)
        except (OSError, RuntimeError):  # an unknown ~user, an unreadable file: refuse as the plugin's
            return True

    def same_as_ours(target):  # sizes first, so a large file isn't read on every Bash call (r13)
        return ours is not None and target.stat().st_size == len(ours) and target.read_bytes() == ours

    for m in SHELL_RUN_RE.finditer(plain):  # r13: every word a shell or source is given, options or not
        words, script_seen, skip = m.group("rest").split(), False, False
        for word in words:
            word = re.sub(r"^[0-9]*[<>]+", "", word)
            if skip:  # an option's own argument (`-O extglob`, `--rcfile f`)
                skip = False
                continue
            if not word or word.startswith(("-", "+")) and "/" not in word:
                skip = word in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
                continue
            script = not script_seen  # r15: the first non-option word is the script (or `-c`'s command)
            script_seen = True
            name = word.rsplit("/", 1)[-1]
            if name == "engine.sh":  # resolved from the cwd and any cd before it; fails closed
                if ours_or_unreadable(word, m.start("rest")):
                    return True
                continue
            if re.search(r"[$`*?\[{]", name):  # r14: a name that could expand to engine.sh
                pattern = re.sub(r"\{[^}]*\}", "*", re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$\w*|`[^`]*`", "*", name))
                literal = re.sub(r"[*?]|\[[^\]]*\]", "", pattern)
                if fnmatch.fnmatchcase("engine.sh", pattern) and (  # any length only at the script position (r15)
                    len(literal) >= 4 or script and (PLUGIN_DIR_RE.search(word) or "$" in word[: -len(name) or None])
                ):
                    return True
                continue
            try:  # a literal path, or a bare name read from the cwd first (`bash run prompt`, run -> ours)
                target = _resolved(Path(cwd) / Path(word).expanduser())
                if target.is_file() and (target == ours_path or same_as_ours(target)):
                    return True
            except (OSError, RuntimeError):
                continue
    for m in ENGINE_EVENT_RE.finditer(plain):  # r12: the event decides, not the name
        path = m.group("path")
        if not m.group("sh") and "/" not in path and not UNREADABLE_PATH_RE.search(path) and path != "engine.sh":
            continue  # a command found on PATH; the plugin's hooks directory is never on it (not after a shell, r13)
        if ours_or_unreadable(path, m.start("path")):
            return True
    for m in ENGINE_SH_RE.finditer(plain):
        path = m.group("path")
        name = path.rsplit("/", 1)[-1]
        if name != "engine.sh":  # r11: a name with a glob or variable that could expand to engine.sh is ours
            pattern = re.sub(r"\{[^}]*\}", "*", re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$\w*", "*", name))
            literal = re.sub(r"[*?]|\[[^\]]*\]", "", pattern)
            if fnmatch.fnmatchcase("engine.sh", pattern) and (  # r15: a bare `*` in the plugins directory isn't
                len(literal) >= 4 or (PLUGIN_DIR_RE.search(path) and literal)
            ):
                return True
            continue
        if ours_or_unreadable(path, m.start("path")):
            return True
    return False


def _dynamic_engine_call(cmd, plain):
    """Per simple command: a command word the parser can't read (`$s`, `${s}lc`, a glob/brace like `bin/sdl?`, after
    wrappers, keywords and assignments) whose first argument is a human-only subcommand, or is itself dynamic while
    a human-only word is assigned somewhere (`x=approve; $s $x`). Also text piped or sourced into a shell."""
    if not HUMAN_WORD_RE.search(plain):
        return False
    if SHELL_FED_RE.search(plain) and re.search(rf"([$`?*\[{{]\S*|sdl\S*)\s+{HUMAN_SUBS}\b", plain):
        return True
    human = re.compile(rf"^{HUMAN_SUBS}$")
    assigned = re.search(rf"\w+={HUMAN_SUBS}\b", plain)
    for words, _ in segments(tokenize(cmd)):
        i = 0
        while i < len(words) and (
            words[i] in WRAPPER_WORDS
            or re.match(r"^[A-Za-z_]\w*=", words[i])
            or re.match(r"^python[\d.]*$", Path(words[i]).name)
            or (  # options of a wrapper or of python (`python3 -I bin/sdl? hook`, 0007 r11)
                i
                and words[i].startswith("-")
                and (
                    words[i - 1] in WRAPPER_WORDS
                    or re.match(r"^python[\d.]*$", Path(words[i - 1]).name)
                    or words[i - 1].startswith("-")
                )
            )
        ):
            i += 1
        if i + 1 < len(words) and Path(words[i]).name in SHELLS and re.search(r"[$`?*\[{]", words[i + 1]):
            i += 1  # `sh "$(command -v sdlc)" approve`
        head = [] if i >= len(words) else [words[i]] if re.match(r"^(\$\(|`)", words[i]) else words[i].split()
        if not head or not re.search(r"[$`?*\[{]", head[0]):
            continue
        rest = head[1:] + words[i + 1 :]  # `eval "$s approve …"` keeps its words in one token
        first = next((w for w in rest if not w.startswith("-")), "")
        if human.match(first) or (assigned and re.search(r"[$`]", first)) or re.search(r"\$[@*]|\$\{\w+:?[-=]", first):
            return True
    return False


PARALLEL_VALUE_OPTS = {
    "-j",
    "--jobs",
    "--halt",
    "--halt-on-error",
    "--retries",
    "--memfree",
    "--load",
    "-X",
    "-N",
    "-n",
    "--max-args",
    "-S",
    "--sshlogin",
    "-a",
    "--arg-file",
    "--colsep",
    "-d",
    "--delimiter",
    "-E",
    "--eof",
    "--timeout",
    "--delay",
    "--joblog",
    "--results",
    "--tmpdir",
    "-P",
    "--max-procs",
    "-L",
    "--max-lines",
    "-s",
    "--max-chars",
}


def _nested_command(words):
    """The command string a simple command runs: `bash -c '…' _ args` (positional args substituted), `eval …`,
    `trap '…' SIG`, `coproc …`, `watch [opts] …`, `parallel … ::: args`, `flock … -c '…'`. Else None."""
    if not words:
        return None
    name = Path(words[0]).name
    if name == "eval":
        return " ".join(words[1:])
    if name in SHELLS:
        for i, a in enumerate(words[1:], 1):
            if re.match(r"^-[a-zA-Z]*c[a-zA-Z]*$", a) and i + 1 < len(words):
                script, pos = words[i + 1], words[i + 3 :]  # $0 = words[i + 2]
                if i + 2 < len(words):
                    script = re.sub(r'"?\$0\b"?|"?\$\{0\}"?', lambda _m: shlex.quote(words[i + 2]), script)
                for k, v in enumerate(pos, 1):
                    pat = r'"?\$' + str(k) + r'\b"?|"?\$\{' + str(k) + r'\}"?'  # "$1", $1, ${1}
                    script = re.sub(pat, lambda _m, v=v: shlex.quote(v), script)
                if pos:
                    script = re.sub(r'"?\$\{?[@*]\}?"?', " ".join(shlex.quote(p) for p in pos), script)
                    if re.search(r"\bshift\b|\bfor +\w+ *(;|\n| do\b)|\$\{?[0-9]", script):  # args read indirectly
                        script += " ; rm -rf -- " + " ".join(shlex.quote(p) for p in pos)  # judge each as a target
                return script
    if name == "trap":
        rest = [w for w in words[1:] if w != "--"]
        return rest[0] if rest and not rest[0].startswith("-") else None
    if name == "coproc" and len(words) > 1:
        return " ".join(shlex.quote(w) for w in words[1:])
    if name in ("script", "su"):  # script -qc '…' file, su -c '…' user
        for i, a in enumerate(words[1:], 1):
            if a.startswith("--command="):
                return a.split("=", 1)[1]
            if (a in ("-c", "--command") or (re.match(r"^-[a-zA-Z]*c$", a) and name == "script")) and i + 1 < len(
                words
            ):
                return words[i + 1]
    if name == "watch":
        i = 1
        while i < len(words) and words[i].startswith("-"):
            if words[i] == "--":
                i += 1
                break
            i += 2 if words[i] in ("-n", "--interval") and "=" not in words[i] else 1
        return shlex.join(words[i:]) or None
    if name == "parallel" and ":::" in words:
        k, i = words.index(":::"), 1
        while i < k and words[i].startswith("-"):  # parallel's own options
            i += 2 if words[i] in PARALLEL_VALUE_OPTS else 1
        return " ".join(shlex.quote(w) for w in words[i:k] + words[k + 1 :])
    if name == "flock":
        for i, a in enumerate(words):
            if a.startswith("--command="):
                return a.split("=", 1)[1]
            if a in ("-c", "--command") and i + 1 < len(words):
                return words[i + 1]
    return None


# Commands that run the rest of their arguments as a command: their options that take a value, and how many plain
# operands come before the command (`timeout 5 rm …`, `flock /tmp/l rm …`). 0005 review round 1: a wrapper must
# never hide a write.
WRAPPER_OPTS = {
    "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "nice": {"-n", "--adjustment"},
    "ionice": {"-c", "-n", "-p", "-P", "-u", "--class", "--classdata", "--pid", "--pgid", "--uid"},
    "stdbuf": {"-i", "-o", "-e", "--input", "--output", "--error"},
    "chrt": set(),
    "taskset": set(),
    "flock": {"-w", "--timeout", "-E", "--conflict-exit-code"},
    "setsid": set(),
    "nohup": set(),
    "unbuffer": set(),
    "sudo": {
        "-u",
        "-g",
        "-h",
        "-p",
        "-C",
        "-U",
        "-r",
        "-t",
        "-T",
        "-D",
        "--user",
        "--group",
        "--host",
        "--prompt",
        "--chdir",
        "--close-from",
        "--role",
        "--type",
        "--command-timeout",
    },
    "doas": {"-u", "-C"},
    "command": set(),
    "builtin": set(),
    "time": {"-f", "--format", "-o", "--output"},
    "exec": {"-a"},
    "xargs": {
        "-n",
        "-I",
        "-P",
        "-L",
        "-d",
        "-a",
        "-E",
        "-s",
        "--max-args",
        "--max-procs",
        "--delimiter",
        "--arg-file",
        "--max-lines",
        "--max-chars",
        "--replace",
    },
    "env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"},
    "busybox": set(),
    "runuser": {"-u", "-g", "-G", "--user", "--group", "--supp-group", "-w", "--whitelist-environment"},
    "strace": {"-o", "-e", "-p", "-s", "-u", "-P", "-E"},
    "ltrace": {"-o", "-e", "-p", "-s", "-u"},
}
WRAPPER_OPERANDS = {"timeout": 1, "chrt": 1, "taskset": 1, "flock": 1}


def _strip_prefix(words):
    """The words after any leading keywords, assignments and wrappers (with their options and operands)."""
    i = 0
    while i < len(words):
        w = words[i]
        name = Path(w).name
        if name == "flock" and any(a in ("-c", "--command") or a.startswith("--command=") for a in words[i:]):
            break  # `flock f -c '…'`: _nested_command reads the script
        if name in WRAPPER_OPTS:
            i += 1
            while i < len(words) and words[i].startswith("-") and words[i] != "-":
                if words[i] == "--":
                    i += 1
                    break
                takes = words[i] in WRAPPER_OPTS[name]
                i += 2 if takes and "=" not in words[i] else 1
            i += WRAPPER_OPERANDS.get(name, 0)
            continue
        if w in PREFIXES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            i += 1
            continue
        break
    return words[i:]


GIT_CONFIG_ENV_RE = re.compile(r"^GIT_CONFIG(_GLOBAL|_SYSTEM)?=")
# Variables that hand git settings no `-c` on its command line shows (0026 S27, review round 4 R4-1a)
GIT_CONFIG_VARS_RE = re.compile(r"^(GIT_CONFIG(_GLOBAL|_SYSTEM|_COUNT|_PARAMETERS|_KEY_\w*|_VALUE_\w*)?)=")


GIT_CONFIG_LONG = (
    "--global",
    "--system",
    "--local",
    "--worktree",
    "--file",
    "--blob",
    "--type",
    "--default",
    "--comment",
    "--value",
    "--get",
    "--get-all",
    "--get-regexp",
    "--get-urlmatch",
    "--list",
    "--unset",
    "--unset-all",
    "--replace-all",
    "--add",
    "--rename-section",
    "--remove-section",
    "--edit",
    "--fixed-value",
    "--null",
    "--name-only",
    "--show-origin",
    "--show-scope",
    "--includes",
    "--no-includes",
    "--bool",
    "--int",
    "--bool-or-int",
    "--path",
    "--expiry-date",
)


def _norm_git_config(rest):
    """git config's arguments with long options expanded from any unique prefix git accepts (--fil → --file,
    --glob → --global) and a stuck -f<path> split (0005 review round 2)."""
    out = []
    for a in rest:
        if a.startswith("--") and len(a) > 2:
            name, eq, val = a.partition("=")
            full = [o for o in GIT_CONFIG_LONG if o.startswith(name)]
            name = name if name in GIT_CONFIG_LONG else (full[0] if len(full) == 1 else name)
            out += [name + eq + val] if eq else [name]
        elif re.match(r"^-f.+", a):
            out += ["-f", a[2:]]
        else:
            out.append(a)
    return out


def _git_config_outside(rest, cwd, root, env_file):
    """True if this `git config` writes a file other than the repo's own: --global/--system (any abbreviation git
    accepts, e.g. --glob), -f/--file outside the repo, or GIT_CONFIG*= set before the command."""
    if env_file:
        return True
    for i, a in enumerate(rest):
        if len(a) >= 4 and ("--global".startswith(a) or "--system".startswith(a)):
            return True
        f = (
            rest[i + 1]
            if a in ("-f", "--file") and i + 1 < len(rest)
            else a.split("=", 1)[1]
            if a.startswith("--file=")
            else None
        )
        if f is not None and (
            _rel(root, os.path.expanduser(f), cwd) is None or _toolchain_path(Path(os.path.expanduser(f)), root)
        ):
            return True
    return False


def _holds_toolchain(p, root=None):
    """True if the directory p is the home directory, or holds a toolchain, secret or plugin directory: a copy or an
    extraction into it can overwrite what runs when the human approves."""
    real = _realpath(str(p))
    home = _realpath(str(Path.home()))
    inside = [os.path.join(home, d) for d in (".ssh", ".config", ".claude", ".aws", "bin", ".local/bin", ".gnupg")]
    real_root = _realpath(str(root)) if root is not None else None
    inside += [_realpath(str(PLUGIN_ROOT))] + [  # an activated in-repo venv isn't the human's toolchain
        d for d in _writable_path_dirs() if not (real_root and (d == real_root or d.startswith(real_root + "/")))
    ]
    under = real.rstrip("/") + "/"  # the root directory holds everything (0026 S23)
    return real == home or home.startswith(under) or any(c == real or c.startswith(under) for c in inside)


CLONE_VALUE_OPTS = {
    "-b",
    "--branch",
    "-o",
    "--origin",
    "-c",
    "--config",
    "--depth",
    "--reference",
    "--reference-if-able",
    "--template",
    "--separate-git-dir",
    "-u",
    "--upload-pack",
    "--filter",
    "-j",
    "--jobs",
    "--shallow-since",
    "--shallow-exclude",
    "--bundle-uri",
    "--server-option",
}


def write_targets(words, cwd):
    """Paths a simple command writes to, as far as a static read can tell."""
    if not words:
        return []
    name, args = Path(words[0]).name, words[1:]
    nonopt = [a for a in args if not a.startswith("-")]
    target_dir = _target_directory(args, name)
    main_dir = _main_target_directory(args)  # 0026 S32 (R7-1): main's reading stays, the cluster reading only adds
    if name in ALL_TARGETS:
        return nonopt
    if name in ("chmod", "chown", "chgrp"):
        return nonopt[1:]
    if name == "mv":
        return _union(nonopt + target_dir, main_dir)
    if name == "link":
        return nonopt[:2]
    if name == "ln" and not any(re.match(r"^-[a-zA-Z]*s", a) or a == "--symbolic" for a in args):
        return _union(nonopt + target_dir, main_dir)  # a hard link makes its source writable through the new name
    if name == "cp" and any(a in ("-l", "--link") or re.match(r"^-[a-zA-Z]*l", a) for a in args):
        return _union(nonopt + target_dir, main_dir)
    if name in DEST_TARGET:
        return _union(target_dir or nonopt[-1:], main_dir or nonopt[-1:])
    if name == "dd":
        return [a[3:] for a in args if a.startswith("of=")]
    if name in ("curl", "wget"):
        return [t for t in _download_targets(name, args) if t != "-"]
    if name == "git":  # git clone <url> <dir>; git --work-tree=<dir> …
        wt = [a.split("=", 1)[1] for a in args if a.startswith("--work-tree=")] + [
            args[i + 1] for i, a in enumerate(args[:-1]) if a == "--work-tree"
        ]
        if "clone" in args:
            rest, after = [], args[args.index("clone") + 1 :]
            k = 0
            while k < len(after):
                if after[k] in CLONE_VALUE_OPTS:
                    k += 2
                    continue
                if not after[k].startswith("-"):
                    rest.append(after[k])
                k += 1
            wt += rest[1:2]
        return wt
    if name == "find" and any(a in FIND_ACTIONS for a in args):
        return args[: next((i for i, a in enumerate(args) if a.startswith("-") or a in ("(", "!")), len(args))]
    inplace = (
        _sed_inplace(name, args)
        or (name in INPLACE and any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args))
        or (name in ("awk", "gawk") and _awk_inplace(args))
    )
    if inplace:
        return [a for a in nonopt if (Path(cwd) / os.path.expanduser(HOME_VAR_RE.sub(str(Path.home()), a))).is_file()]
    return []


def _download_targets(name, args):
    """Files curl (-o/--output, --output-dir) or wget (-O/--output-document, -P/--directory-prefix) would write."""
    short, long = ("o", "--output") if name == "curl" else ("O", "--output-document")
    dir_long, dir_short = ("--output-dir", None) if name == "curl" else ("--directory-prefix", "-P")
    out = []
    named = any(
        a.startswith((long, dir_long))
        or (a.startswith("-") and not a.startswith("--") and (short in a[1:] or (dir_short and dir_short[1] in a[1:])))
        for a in args
    )
    remote_name = name == "wget" or any(
        a in ("-O", "--remote-name", "-J", "--remote-name-all") or (re.match(r"^-[a-zA-Z]+$", a) and "O" in a)
        for a in args
    )
    if remote_name and not named:  # saved under its remote name, in the current directory
        out.append("./")
        out += [
            "./" + posixpath.basename(a.split("?", 1)[0].rstrip("/"))
            for a in args
            if "://" in a and posixpath.basename(a.split("?", 1)[0].rstrip("/"))
        ]
    for i, a in enumerate(args):
        if a.startswith(dir_long + "="):
            out.append(a.split("=", 1)[1] + "/")
        elif a in (dir_long, dir_short) and i + 1 < len(args):
            out.append(args[i + 1] + "/")
        elif dir_short and a.startswith(dir_short) and len(a) > 2:
            out.append(a[2:] + "/")
    for i, a in enumerate(args):
        if a.startswith(long + "="):
            out.append(a.split("=", 1)[1])
        elif a == long and i + 1 < len(args):
            out.append(args[i + 1])
        elif re.match(r"^-[a-zA-Z]+$", a) and short in a[1:]:
            rest = a[a.index(short, 1) + 1 :]
            if rest:
                out.append(rest)  # -oFILE / -sSLoFILE
            elif i + 1 < len(args):
                out.append(args[i + 1])  # -o FILE / -sSLo FILE
    return out


FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls"}


TARGET_DIR_CLUSTERS = {"cp", "mv", "ln", "install"}  # whose `-t` takes a value inside a short-option cluster
TARGET_DIR_CLUSTER_RE = re.compile(r"^-([A-RT-Za-fhijklnp-su-z]*)t(.*)$")
TARGET_DIR_VALUE_SHORT = {"cp": "S", "mv": "S", "ln": "S", "install": "Sgmo"}  # short options that take a value
TARGET_DIR_VALUE_LONG = {
    "cp": {"--suffix"},
    "mv": {"--suffix"},
    "ln": {"--suffix"},
    "install": {"--suffix", "--mode", "--owner", "--group"},
}


def _target_directory(args, name=None):
    """The DIR of `-t DIR`, `-tDIR`, `--target-directory DIR` or `--target-directory=DIR`, and, for cp, mv, ln and
    install (`name`), of a short-option cluster that reaches `t` (`-rt DIR`, `-vtDIR`: the rest of the cluster, else
    the next word; 0026 S28, R4-4). A cluster stops at `S` (the suffix is what follows it) and at install's `g`, `m`,
    `o`; rsync's `-t` is `--times`, so its clusters aren't read. Options end at `--`, and an option's value (`-S
    SUFFIX`, `--suffix SUFFIX`, install's `-m`, `-o`, `-g` and their long forms, as the next word or the rest of a
    cluster) is never read as an option, so the real destination stays the target (0026 S31, R6-1)."""
    vshort = TARGET_DIR_VALUE_SHORT.get(name, "")
    vlong = TARGET_DIR_VALUE_LONG.get(name, set())
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "--":
            return []
        if a in vlong:
            skip = True
            continue
        if a in ("-t", "--target-directory") and i + 1 < len(args):
            return [args[i + 1]]
        if a.startswith("--target-directory="):
            return [a.split("=", 1)[1]]
        if re.match(r"^-t.+", a):
            return [a[2:]]
        m = TARGET_DIR_CLUSTER_RE.match(a) if name in TARGET_DIR_CLUSTERS else None
        if m:
            if m[2]:
                return [m[2]]
            if i + 1 < len(args):
                return [args[i + 1]]
        if vshort and len(a) > 1 and a[0] == "-" and a[1] != "-":
            # a cluster that reaches a value letter: its value is the rest, else the next word
            j = next((k for k, ch in enumerate(a[1:], 1) if ch in vshort), None)
            skip = j == len(a) - 1
    return []


def _main_target_directory(args):
    """main's reading of the target directory, kept beside `_target_directory` so that reading only adds targets
    (0026 S32, R7-1): `-t DIR`, `-tDIR`, `--target-directory DIR` or `--target-directory=DIR`, no `--` stop, no
    clusters, no option values. An abbreviated value option (`--suf`), install's `--strip-program`,
    `POSIXLY_CORRECT` or a value before `--` can then never hide a destination main judged."""
    for i, a in enumerate(args):
        if a in ("-t", "--target-directory") and i + 1 < len(args):
            return [args[i + 1]]
        if a.startswith("--target-directory="):
            return [a.split("=", 1)[1]]
        if re.match(r"^-t.+", a):
            return [a[2:]]
    return []


def _union(*lists):
    """The words of every list, in order, each once."""
    return list(dict.fromkeys(w for lst in lists for w in lst))


AWK_INPLACE_VALUES = ("inplace", "inplace.awk")


def _awk_inplace_value(v):
    return v is not None and (v in AWK_INPLACE_VALUES or v.endswith(("/inplace", "/inplace.awk")))


def _awk_inplace(args):
    """gawk's in-place extension: `-i` alone or ending a short-option cluster (`-bi`), its value attached or the next
    word, and `--include` or a prefix of it of 3 characters or more (`--i`, `--incl`), its value after `=` or the next
    word; the value `inplace`, `inplace.awk` or a path ending in one (0026 S39, S40: R14-3, R15-2)."""
    for i, a in enumerate(args):
        nxt = args[i + 1] if i + 1 < len(args) else None
        m = re.match(r"^-[a-zA-Z]*i(.*)$", a)
        if m and not a.startswith("--") and _awk_inplace_value(m.group(1) or nxt):
            return True
        opt, eq, val = a.partition("=")
        if len(opt) >= 3 and "--include".startswith(opt) and _awk_inplace_value(val if eq else nxt):
            return True
    return False


GIT_COMMIT_VALUE_OPTS = {
    "-m",
    "--message",
    "-F",
    "--file",
    "-C",
    "--reuse-message",
    "-c",
    "--reedit-message",
    "--author",
    "--date",
    "--fixup",
    "--squash",
    "-t",
    "--template",
    "--trailer",
    "--cleanup",
}


def _git_commit_pathspecs(rest):
    """Paths named on a `git commit` command line (they get committed even if not staged)."""
    paths, i = [], 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            return paths + rest[i + 1 :]
        if a in GIT_COMMIT_VALUE_OPTS or (re.match(r"^-[a-zA-Z]+$", a) and a[-1] in "mFCct"):
            i += 2
            continue
        if not a.startswith("-"):
            paths.append(a)
        i += 1
    return paths


def _git_sub(args, cwd):
    """(subcommand, its args, the directory git runs in after any `-C DIR`)."""
    i = 0
    while i < len(args):
        if args[i] in ("-C", "--work-tree") and i + 1 < len(args) or args[i].startswith("--work-tree="):
            value = args[i].split("=", 1)[1] if "=" in args[i] else args[i + 1]
            d = Path(value).expanduser()
            cwd = d if d.is_absolute() else cwd / d
            i += 1 if "=" in args[i] else 2
        elif args[i] in ("-c", "--git-dir", "--config-env"):  # `--config-env NAME=VAR` (0026 S27)
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[i], _long_opts(args[i], args[i + 1 :])[0], cwd
    return "", [], cwd


def _git_config_env_keys(args):
    """The keys git's own `--config-env=<key>=<var>` and `--config-env <key>=<var>` set, before the subcommand
    (0026 S27, review round 4 R4-1): read as `-c`, but the value is a variable's, which the guard doesn't read."""
    keys, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--config-env" and i + 1 < len(args) or a.startswith("--config-env="):
            keys.append((args[i + 1] if a == "--config-env" else a.split("=", 1)[1]).split("=", 1)[0])
            i += 2 if a == "--config-env" else 1
        elif a in ("-C", "-c", "--git-dir", "--work-tree"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            break
    return keys


# The long options of the subcommands the guard parses, as git 2.53 spells them (`git <sub>
# --git-completion-helper-all`, negations included); `=` marks an option that takes a value (`--cacheinfo` reads one
# to three words). git accepts any unique prefix of a long option (gitcli(7)), so `_git_sub` rewrites one to its full
# spelling before any parser reads it (0026 S19, review round 2 N-5).
GIT_LONG_OPTS = {
    sub: {o.rstrip("="): o.endswith("=") for o in spellings.split()}
    for sub, spellings in {
        "update-index": "add again assume-unchanged cacheinfo= chmod= clear-resolve-undo force-remove "
        "force-untracked-cache force-write-index fsmonitor fsmonitor-valid ignore-missing ignore-skip-worktree-entries "
        "ignore-submodules index-info index-version= info-only no-add no-assume-unchanged no-force-remove "
        "no-force-untracked-cache no-force-write-index no-fsmonitor no-fsmonitor-valid no-ignore-missing "
        "no-ignore-skip-worktree-entries no-ignore-submodules no-index-version no-info-only no-remove no-replace "
        "no-show-index-version no-skip-worktree no-split-index no-test-untracked-cache no-unmerged no-untracked-cache "
        "no-verbose really-refresh refresh remove replace show-index-version skip-worktree split-index stdin "
        "test-untracked-cache unmerged unresolve untracked-cache verbose",
        "checkout-index": "all create force ignore-skip-worktree-bits index no-all no-create no-force "
        "no-ignore-skip-worktree-bits no-index no-prefix no-quiet no-stdin no-temp prefix= quiet stage= stdin temp",
        "read-tree": "aggressive debug-unpack dry-run empty exclude-per-directory= index-output= no-aggressive "
        "no-debug-unpack no-dry-run no-empty no-quiet no-recurse-submodules no-reset no-sparse-checkout "
        "no-super-prefix no-trivial no-verbose prefix= quiet recurse-submodules reset sparse-checkout super-prefix= "
        "trivial verbose",
        "hash-object": "filters literally no-filters no-literally no-path no-stdin no-stdin-paths path= stdin "
        "stdin-paths",
        "update-ref": "batch-updates create-reflog deref no-batch-updates no-create-reflog no-deref no-stdin stdin",
        "symbolic-ref": "delete no-delete no-quiet no-recurse no-short quiet recurse short",
        "switch": "conflict= create= detach discard-changes force force-create= guess ignore-other-worktrees merge "
        "no-conflict no-create no-detach no-discard-changes no-force no-force-create no-guess "
        "no-ignore-other-worktrees no-merge no-orphan no-overwrite-ignore no-progress no-quiet no-recurse-submodules "
        "no-track orphan= overwrite-ignore progress quiet recurse-submodules track",
        "checkout": "conflict= detach force guess ignore-other-worktrees ignore-skip-worktree-bits inter-hunk-context= "
        "merge no-conflict no-detach no-force no-guess no-ignore-other-worktrees no-ignore-skip-worktree-bits "
        "no-merge no-orphan no-overlay no-overwrite-ignore no-patch no-pathspec-file-nul no-pathspec-from-file "
        "no-progress no-quiet no-recurse-submodules no-track orphan= ours overlay overwrite-ignore patch "
        "pathspec-file-nul pathspec-from-file= progress quiet recurse-submodules theirs track unified=",
        "reset": "hard intent-to-add inter-hunk-context= keep merge mixed no-intent-to-add no-patch "
        "no-pathspec-file-nul no-pathspec-from-file no-quiet no-recurse-submodules no-refresh patch pathspec-file-nul "
        "pathspec-from-file= quiet recurse-submodules refresh soft unified=",
        "revert": "abort cleanup= commit continue edit gpg-sign mainline= no-cleanup no-commit no-edit no-gpg-sign "
        "no-mainline no-reference no-rerere-autoupdate no-signoff no-strategy no-strategy-option quit reference "
        "rerere-autoupdate signoff skip strategy-option= strategy=",
        "restore": "conflict= ignore-skip-worktree-bits ignore-unmerged inter-hunk-context= merge no-conflict "
        "no-ignore-skip-worktree-bits no-ignore-unmerged no-merge no-overlay no-patch no-pathspec-file-nul "
        "no-pathspec-from-file no-progress no-quiet no-recurse-submodules no-source no-staged no-worktree ours "
        "overlay patch pathspec-file-nul pathspec-from-file= progress quiet recurse-submodules source= staged theirs "
        "unified= worktree",
        "branch": "abbrev all color column contains copy create-reflog delete edit-description force format= "
        "ignore-case list merged move no-abbrev no-color no-column no-contains no-copy no-create-reflog no-delete "
        "no-edit-description no-force no-format no-ignore-case no-list no-merged no-move no-omit-empty no-points-at "
        "no-quiet no-recurse-submodules no-set-upstream no-set-upstream-to no-show-current no-sort no-track "
        "no-unset-upstream no-verbose omit-empty points-at= quiet recurse-submodules remotes set-upstream "
        "set-upstream-to= show-current sort= track unset-upstream verbose with without",  # 0026 S20
        "fetch": "all append atomic auto-gc auto-maintenance deepen= depth= dry-run filter= force ipv4 ipv6 jobs= keep "
        "multiple negotiate-only negotiation-tip= no-all no-append no-atomic no-auto-gc no-auto-maintenance no-deepen "
        "no-depth no-dry-run no-filter no-force no-jobs no-keep no-multiple no-negotiate-only no-negotiation-tip "
        "no-porcelain no-prefetch no-progress no-prune no-prune-tags no-quiet no-recurse-submodules "
        "no-recurse-submodules-default no-server-option no-set-upstream no-shallow-exclude no-shallow-since "
        "no-show-forced-updates no-stdin no-submodule-prefix no-tags no-update-head-ok no-update-shallow "
        "no-upload-pack no-verbose no-write-commit-graph no-write-fetch-head porcelain prefetch progress prune "
        "prune-tags quiet recurse-submodules recurse-submodules-default= refetch refmap= server-option= set-upstream "
        "shallow-exclude= shallow-since= show-forced-updates stdin submodule-prefix= tags unshallow update-head-ok "
        "update-shallow upload-pack= verbose write-commit-graph write-fetch-head",
        "push": "all atomic branches delete dry-run exec= follow-tags force force-if-includes force-with-lease ipv4 "
        "ipv6 mirror no-all no-atomic no-branches no-delete no-dry-run no-exec no-follow-tags no-force "
        "no-force-if-includes no-force-with-lease no-mirror no-porcelain no-progress no-prune no-push-option no-quiet "
        "no-receive-pack no-recurse-submodules no-repo no-set-upstream no-signed no-tags no-thin no-verbose no-verify "
        "porcelain progress prune push-option= quiet receive-pack= recurse-submodules= repo= set-upstream signed tags "
        "thin verbose verify",
        "replace": "convert-graft-file delete edit force format= graft list no-force no-format no-raw raw",
        "rm": "cached dry-run force ignore-unmatch no-cached no-dry-run no-force no-ignore-unmatch "
        "no-pathspec-file-nul no-pathspec-from-file no-quiet no-sparse pathspec-file-nul pathspec-from-file= quiet "
        "sparse",  # 0026 S22
        "add": "all chmod= dry-run edit force ignore-errors ignore-missing ignore-removal intent-to-add "
        "inter-hunk-context= interactive no-all no-chmod no-dry-run no-edit no-force no-ignore-errors "
        "no-ignore-missing no-ignore-removal no-intent-to-add no-interactive no-patch no-pathspec-file-nul "
        "no-pathspec-from-file no-refresh no-renormalize no-sparse no-update no-verbose no-warn-embedded-repo patch "
        "pathspec-file-nul pathspec-from-file= refresh renormalize sparse unified= update verbose warn-embedded-repo",
        "commit": "ahead-behind all allow-empty allow-empty-message amend author= branch cleanup= date= dry-run edit "
        "file= fixup= gpg-sign include inter-hunk-context= interactive long message= no-ahead-behind no-all "
        "no-allow-empty no-allow-empty-message no-amend no-author no-branch no-cleanup no-date no-dry-run no-edit "
        "no-file no-fixup no-gpg-sign no-include no-interactive no-long no-message no-null no-only no-patch "
        "no-pathspec-file-nul no-pathspec-from-file no-porcelain no-post-rewrite no-quiet no-reedit-message "
        "no-reset-author no-reuse-message no-short no-signoff no-squash no-status no-template no-untracked-files "
        "no-verbose no-verify null only patch pathspec-file-nul pathspec-from-file= porcelain post-rewrite quiet "
        "reedit-message= reset-author reuse-message= short signoff squash= status template= trailer= unified= "
        "untracked-files verbose verify",
        # `git stash push`'s, read only for `push` and git's implicit push (`_long_opts`)
        "stash": "all include-untracked inter-hunk-context= keep-index message= no-all no-include-untracked "
        "no-keep-index no-message no-pathspec-file-nul no-pathspec-from-file no-patch no-quiet no-staged patch "
        "pathspec-file-nul pathspec-from-file= quiet staged unified=",
    }.items()
}
GIT_INPUT_OPTS = {"stdin", "stdin-paths", "index-info", "pathspec-from-file"}  # they read paths or refs from input
GIT_SHORT_VALUES = {  # short options whose value may be the next word, so it isn't read as an option
    "hash-object": "t",
    "update-ref": "m",
    "symbolic-ref": "m",
    "switch": "cC",
    "checkout": "bBU",
    "reset": "U",
    "revert": "mX",
    "restore": "sU",
    "branch": "u",  # 0026 S20
    "fetch": "jo",
    "push": "o",
    "commit": "mFCct",  # 0026 S22
    "stash": "mU",
}


def _long_opts(sub, rest):
    """(rest, ambiguous) for a git subcommand in `GIT_LONG_OPTS`: each `--xyz[=v]` that uniquely prefixes one long
    option (an exact spelling wins) is rewritten to it, as git's parse-options reads it; the words after `--` or
    `--end-of-options`, and an option's value word, are kept. `ambiguous` is `(word, candidates)` for the first word
    that prefixes several options of which one takes a value or reads input (git refuses it; the guard can't tell
    which option it is, so it refuses it too: `_ambiguous_option`); an ambiguous or unknown word is kept as written.
    One pass, a bounded table per word (0026 S19)."""
    names = GIT_LONG_OPTS.get(sub)
    if not names or sub == "stash" and rest and not rest[0].startswith("-") and rest[0] != "push":
        return rest, None  # `git stash show|apply|…` take other options
    shorts, out, ambiguous, i = GIT_SHORT_VALUES.get(sub, ""), [], None, 0
    while i < len(rest):
        a = rest[i]
        out.append(a)
        i += 1
        if a in ("--", "--end-of-options"):
            out.extend(rest[i:])
            break
        if a.startswith("--"):
            name, eq, value = a[2:].partition("=")
            if name not in names:
                hits = [n for n in names if n.startswith(name)] if name else []
                if len(hits) != 1:
                    if ambiguous is None and any(names[n] or n in GIT_INPUT_OPTS for n in hits):
                        ambiguous = (a, sorted(hits))
                    continue
                name = hits[0]
                out[-1] = f"--{name}{eq}{value}"
            if names[name] and not eq and i < len(rest):  # `--prefix <value>`: the next word is its value
                out.append(rest[i])
                i += 1
        elif a.startswith("-") and len(a) > 1:  # a short cluster ending in a value option: `-m <msg>`, `-fb <name>`
            k = next((k for k, ch in enumerate(a[1:], 1) if ch in shorts), None)
            if k == len(a) - 1 and i < len(rest):
                out.append(rest[i])
                i += 1
    return out, ambiguous


def _ambiguous_option(sub, rest):
    """The block for an ambiguous prefix of a value-taking or input-reading long option (0026 S19), else None."""
    hit = _long_opts(sub, rest)[1]
    if not hit:
        return None
    word, names = hit
    return _block(
        "G-ART-08" if sub in PLUMBING else "G-FILE-06",
        f"can't tell which option `{word.split('=', 1)[0]}` is (`git {sub}` reads it as a prefix of "
        + ", ".join(f"--{n}" for n in names[:4])
        + "), so its paths or refs can't be inspected.",
        "spell the option out in full.",
    )


PATHSPEC_FILE_SUBS = {"checkout", "restore", "reset", "rm", "add", "stash", "commit"}


def _pathspec_file(sub, rest):
    """The block for `--pathspec-from-file` on a subcommand that writes the paths it names (0026 S22, review round 3
    R3-2), else None. `rest` has its long options spelled out (`_git_sub`); an option's value word (`-m <msg>`) and
    the words after `--` are skipped, so a message that spells the option isn't read as it."""
    if sub not in PATHSPEC_FILE_SUBS or sub == "stash" and rest and not rest[0].startswith("-") and rest[0] != "push":
        return None
    names, shorts, i = GIT_LONG_OPTS.get(sub, {}), GIT_SHORT_VALUES.get(sub, ""), 0
    while i < len(rest):
        a = rest[i]
        i += 1
        if a in ("--", "--end-of-options"):
            return None
        if a.startswith("--"):
            name, eq, value = a[2:].partition("=")
            if names.get(name) and not eq and i < len(rest):
                value = rest[i]
                i += 1
            if name == "pathspec-from-file":
                return _block(
                    "G-ART-08",
                    f"`git {sub} --pathspec-from-file` reads its paths from "
                    + ("standard input" if value == "-" else "a file")
                    + f": can't tell which paths `{value}` names (`.aiops/` and protected paths included).",
                    "name the paths on the command line.",
                )
        elif a.startswith("-") and len(a) > 1:
            k = next((k for k, ch in enumerate(a[1:], 1) if ch in shorts), None)
            if k == len(a) - 1 and i < len(rest):
                i += 1
    return None


def _code_paths(root, rels):
    exempt = globs(root, "readonly-exempt")
    return [r for r in rels if r and not r.startswith(".aiops/") and not glob_hit(r, exempt)]


def _git_changed(root, staged_only):
    out = git(root, "diff", "--cached", "--name-only") if staged_only else git(root, "status", "--porcelain")
    if not out:
        return []
    return [ln if staged_only else ln[3:].split(" -> ")[-1] for ln in out.splitlines()]


# `sdlc init|setup` anywhere on the line: fed to a shell (`echo … | sh`, `<<<`), behind a runner the guard doesn't know
# (`setarch`, `uv run`) or after `find -execdir`, it still runs. A line that only mentions it is matched too.
SCAFFOLD_RE = re.compile(r"(^|[^\w-])sdlc\s+(-\S+\s+)*(init|setup|upgrade|repair|uninstall)\b")
# a real uninstall is human-only; its --dry-run is open to anyone (group 3: the rest of that simple command)
UNINSTALL_RE = re.compile(r"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*uninstall\b([^;&|\n]*)")
RELOCATE_RE = re.compile(
    r"(^|[\s;&|(])(cd|pushd|popd)(\s|$)"
    r"|\b(GIT_[A-Z_]+|CLAUDE_PROJECT_DIR|HOME|SDLC_HOOK_PROFILE|AIOPS_INTENT)="
    r"|(^|\s)(-C\S*|--chdir\S*|-execdir|-okdir)(\s|$)"
)


def _scaffold_elsewhere(cwd, plain):
    """The agent's `sdlc init|setup|upgrade|repair|uninstall` runs only in this session's repo. The hook knows the session's project
    (CLAUDE_PROJECT_DIR); the CLI, started from the agent's shell, doesn't. So a command that moves (cd, pushd, -C,
    env --chdir, find -execdir) or sets a variable the engine reads for its root (GIT_*, CLAUDE_PROJECT_DIR, HOME) is
    refused, and so is one whose working directory is in another repo. Matching the whole line also refuses a line that
    only mentions `sdlc setup` next to a `cd`: that fails closed, and splitting the command avoids it."""
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if not session or not SCAFFOLD_RE.search(plain):
        return None
    if RELOCATE_RE.search(plain) or project_root(cwd) != project_root(session):
        return _block(
            "G-SCAF-01",
            "`sdlc init|setup|upgrade|repair|uninstall` run by the agent may act only on "
            "this session's repo "
            f"({project_root(session)}), from there, without cd, -C, --chdir, -execdir or GIT_*, "
            "CLAUDE_PROJECT_DIR or HOME settings.",
            "run it from the project as a command of its own; another repo is set up by the human in "
            "their own terminal.",
        )
    return None


SPACE_RUN_RE = re.compile(r"\s+")  # greedy from each start, no backtracking: linear


def _fold_newline_run(m):
    r"""A whitespace run with three or more newlines keeps what comes before its first and after its last, with two
    newlines between: a single `\s` crosses neither, `\s+` crosses both, so no pattern reads them differently."""
    run = m.group()
    first, last = run.find("\n"), run.rfind("\n")
    return run if run.count("\n") < 3 else run[:first] + "\n\n" + run[last + 1 :]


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


def check_bash(data):
    state = None
    try:
        state = _arm_watchdog()
        try:
            return _check_bash_bounded(data)
        finally:
            _disarm_watchdog(state)
    except WatchdogExpired:  # also when it fires between the return and the disarm
        _disarm_watchdog(state)
        return _watchdog_message()


def _check_bash_bounded(data):
    cmd = (data.get("tool_input") or {}).get("command", "")
    if isinstance(cmd, str) and len(cmd.encode("utf-8", "surrogatepass")) > MAX_COMMAND_BYTES:  # before any parse
        return _block(
            "G-FAIL-05", f"the command is too long to check (over {MAX_COMMAND_BYTES} bytes), so it fails closed.",
            "split the command, or write long content to a file with the Write tool first.",
        )  # fmt: skip
    token = _DEADLINE.set(secret_scan._now() + secret_scan.SCAN_SECONDS)  # pre-bash's own 5 s (0025 R-1)
    dirs_token = _PATH_DIRS.set({})
    subst_token = _SUBSTITUTED.set([0])
    try:
        return _check_bash(data, cmd)
    except errors.ScanBounded as e:
        return _block(
            "G-FAIL-03",
            f"the gate guard stopped at '{_short(e.word)}' after {e.limit} (its brace and glob expansion, "
            "protected-file listings, git lookups and patch reading are bounded), so it fails closed.",
            secret_scan.BOUNDED_PROCEDURE,
        )
    finally:
        _SUBSTITUTED.reset(subst_token)
        _PATH_DIRS.reset(dirs_token)
        _DEADLINE.reset(token)


def _check_bash(data, cmd):
    cwd = data.get("cwd") or "."
    # a run of newlines reads as two (0025 S2): the patterns see the same separators, and CMD_POS's `\s*` after
    # each `\n` no longer rescans a long run of newlines (cubic: hours at 64 KB)
    plain = SPACE_RUN_RE.sub(_fold_newline_run, re.sub(r"[\\'\"]", "", cmd))
    elsewhere = _scaffold_elsewhere(cwd, plain)  # before the initialized check: the other repo may not be
    if elsewhere:
        return elsewhere
    root = project_root(cwd)
    if not cmd.strip():
        return None
    hook_sh = _plugin_engine_sh(plain, cwd)
    human_only = hook_sh or any(r.search(plain) for r in ENGINE_RES) or _dynamic_engine_call(cmd, plain)
    initialized_ = initialized(root)
    blocked = _human_only(cmd, plain, hook_sh, human_only, initialized_)
    if blocked:
        return blocked
    # the command, then (0027 S4, R-4) its text with a word-initial /proc/self/cwd read as `.`, the shell's own cwd:
    # an extra reading, never instead of the first; a block from either refuses
    texts = [cmd] + [x for x in (proc_cwd_text(cmd),) if x != cmd]
    if not initialized_:  # SDLC gates dormant; the safety checks run in every repo (0005, gap 2)
        args = (False, "", None, False)
        kw = {"gates": False}
    else:
        locked, reason, st = lock(root)
        args = (locked, reason, st, current_branch(root) == config(root)["main_branch"])
        kw = {}
    for text in texts:
        msg = _check_command(text, Path(cwd), root, *args, depth=0, **kw)
        if msg:
            return msg
    return None


def _human_only(cmd, plain, hook_sh, human_only, initialized_):
    """G-GATE-06, G-ENV-02, G-GATE-07 on the command text, in every repo (0026 R-5, ADR 0004): what they protect
    may be another repo's gate, so where the session started says nothing about the risk."""
    if TRAILER_RE.search(plain) or (
        "AIOps-" in plain  # both alternatives need it; the scan is quadratic on one long word (0025 S17)
        and "Approval" in plain
        and re.search(r"\bgit\b", plain)
        and FORMAT_TRAILER_RE.search(plain)
    ):  # also printf- or variable-built
        return _block(
            "G-GATE-06",
            "approval commits are created only by a human approval.",
            "ask the human to approve in their terminal (`<plugin>/bin/sdlc approve NNNN intent|spec|plan`, "
            "the exact path is in the refusal message).",
        )
    if any(r.search(plain) for r in ENV_RES):
        return _block(
            "G-ENV-02",
            "changing CLAUDECODE / CLAUDE_CODE_CHILD_SESSION (or clearing the environment) "
            "would let human-only commands run as the agent.",
            "leave the environment alone; human-only steps are run by the human.",
        )
    if any("--dry-run" not in m.group(3).split("#", 1)[0].split() for m in UNINSTALL_RE.finditer(plain)):
        return _block(
            "G-GATE-07",
            "`sdlc uninstall` removes the workflow's files; it is human-only.",
            "preview it with `sdlc uninstall --dry-run`; the human runs the real uninstall in their own terminal.",
        )
    if human_only:
        return _block(
            "G-GATE-07",
            "`sdlc approve|close|unlock|hook|legacy-approvals` and the plugin's `hooks/engine.sh` are human-only "
            "(or hook-only).",
            "stop and ask the human: they type `Intent|Spec|Plan Approved NNNN` in the prompt, "
            "or run the command in their own terminal."
            if initialized_
            else "stop and ask the human: they type the command or phrase in the prompt themselves "
            "(`/zouj-ai-sdlc:setup solo|team|strict` sets up this repo), or run it in their own terminal.",
        )
    return None


PWD_RE = re.compile(r"\$\{PWD\}|\$PWD\b|\$\(\s*pwd\s*\)|`\s*pwd\s*`|(?<![\w/])~\+")
GLOB_CHARS = re.compile(r"[*?\[]")


BRACE_RE = re.compile(r"(?<!\$)\{([^{}]*,[^{}]*)\}")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VAR_RE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
DECLARERS = {"export", "declare", "typeset", "local", "readonly"}


BRACE_LIMIT = f"{secret_scan.SCAN_ENTRIES:,} brace alternatives"


def _braces(word, budget=None, deadline=None, name=None):
    """Bash brace expansion of `{a,b}` lists, innermost first (a superset is fine here; `${…}` is left alone), in
    0.4.0's order. Bounded (0025 S10): past `budget` alternatives (1,024, duplicates counted) or the deadline, read
    per alternative, ScanBounded names `name` (default `word`): the alternatives multiply with the groups."""
    budget = secret_scan.SCAN_ENTRIES if budget is None else budget
    name = word if name is None else name
    out, stack, leaves = {}, [word], 0
    while stack:  # depth first, first alternative first: the recursive version's order, without its recursion
        secret_scan._check_time(deadline, name)
        w = stack.pop()
        m = BRACE_RE.search(w)
        if not m:
            leaves += 1
            if leaves > budget:
                raise errors.ScanBounded(name, BRACE_LIMIT)
            out.setdefault(w)  # the first occurrence keeps its place
            continue
        if leaves + len(stack) + m.group(1).count(",") + 1 > budget:  # each pending word yields a leaf at least:
            raise errors.ScanBounded(name, BRACE_LIMIT)  # counted before any is built (0025 S14)
        stack += [w[: m.start()] + alt + w[m.end() :] for alt in reversed(m.group(1).split(","))]
    return list(out)


HOME_VAR_RE = re.compile(r"\$\{(HOME|XDG_CONFIG_HOME)\}|\$(HOME|XDG_CONFIG_HOME)\b")


def _expand(target, cwd):
    """A write target as the shell would see it: $PWD / $(pwd) / ~+ / ~ / $HOME / $XDG_CONFIG_HOME resolved, braces and
    globs expanded."""
    out = []
    target = HOME_VAR_RE.sub(
        lambda m: (
            os.environ.get(m[1] or m[2])
            or str(Path.home() / ".config" if (m[1] or m[2]) == "XDG_CONFIG_HOME" else Path.home())
        ),
        target,
    )
    target = os.path.expanduser(target) if target.startswith("~") and not target.startswith("~+") else target
    word = target  # what a G-FAIL-03 names: the word after its variables, before its braces
    for t in _braces(PWD_RE.sub(lambda _m: str(cwd), target), deadline=_deadline(), name=word):
        if not GLOB_CHARS.search(t):
            out.append(t)
            continue
        pattern = t if Path(t).is_absolute() else str(Path(cwd) / t)
        # the bounded walker, in name order (0025 R-1): 1,024 entries per alternative, the call's deadline
        out += secret_scan._walk(pattern, secret_scan.SCAN_ENTRIES, _deadline(), word=word) or [t]
    return out


def _find_hits_aiops(args, cwd, root):
    """True if a destructive `find` could reach `.aiops`: a start path inside it, or an ancestor of it whose
    name/path filters (or lack of filters) match something in the `.aiops` tree."""
    if not any(a in FIND_ACTIONS for a in args) or _find_only_empty_dirs(args):  # empty dirs only: no artifact
        return False
    starts = args[
        : next((i for i, a in enumerate(args) if a.startswith("-") or a in ("(", "!", "\\(", "\\!")), len(args))
    ] or ["."]
    names = [(args[i + 1], a == "-iname") for i, a in enumerate(args[:-1]) if a in ("-name", "-iname")]
    paths = [
        (args[i + 1], a.startswith("-i"))
        for i, a in enumerate(args[:-1])
        if a in ("-path", "-ipath", "-wholename", "-iwholename")
    ]
    if len(names) + len(paths) > FIND_TESTS:  # every test meets every .aiops entry (0025 S14)
        raise errors.ScanBounded(" ".join(args)[:80], FIND_TESTS_LIMIT)
    names = [(n.lower() if ci else n, ci) for n, ci in names]  # each -i* pattern lowered once
    paths = [(q.lower() if ci else q, ci) for q, ci in paths]
    aiops = root / ".aiops"
    for start in starts:
        rel = _rel(root, start, cwd)
        if rel is None:
            continue
        if _aiops_protected(rel):
            return True
        base = _resolved(root / rel) if rel != "." else root
        if not (aiops == base or base in aiops.parents):
            continue
        if not names and not paths:
            return True  # everything below the start, .aiops included
        # the .aiops tree, bounded (0025 R-1): rglob's view (no symlinked directory entered), 65,536 entries, the deadline
        entries = [aiops] + [aiops / r for r, _d in secret_scan._tree(aiops, None, _deadline(), word=".aiops")]
        for e in entries:
            secret_scan._check_time(_deadline(), ".aiops")  # per entry (0025 S14)
            shown = f"{start.rstrip('/')}/{e.relative_to(base).as_posix()}"
            if any(_fnmatch(e.name, n, ci) for n, ci in names) or any(_fnmatch(shown, q, ci) for q, ci in paths):
                return True
    return False


FIND_TESTS = 1024  # -name/-iname/-path/… tests of one find (0025 S14)
FIND_TESTS_LIMIT = f"{FIND_TESTS:,} find tests"


def _fnmatch(name, pattern, ci):
    """find's matching: -name/-path are case-sensitive, their -i* forms are not (the caller lowers the pattern)."""
    return fnmatchcase(name.lower(), pattern) if ci else fnmatchcase(name, pattern)


PATCH_PATH_RE = re.compile(r"^(?:diff --git a/(\S+) b/(\S+)|(?:---|\+\+\+) ([^\t\n ]+)|rename (?:from|to) (\S+))", re.M)
PATCH_VALUE_OPTS = {
    "-p",
    "-o",
    "--output",
    "-r",
    "--reject-file",
    "-B",
    "--prefix",
    "-D",
    "--ifdef",
    "-F",
    "--fuzz",
    "-z",
    "--suffix",
    "-V",
    "--version-control",
    "--exclude",
    "--include",
}
AM_CONTROL = {"--continue", "--abort", "--skip", "--quit", "--show-current-patch", "--resolved", "-r"}


PATCH_BYTES = 1 << 20  # a patch file the gate guard reads (0025 S12)
PATCH_LIMIT = "1 MiB of patch"
PATCH_PATH_LIMIT = "4,096 bytes or 256 components per patch path"
PATCH_VALUES = 1024  # distinct -d/--directory and -i/--input values (0025 S13)
PATCH_VALUES_LIMIT = f"{PATCH_VALUES:,} patch option values"


def _patch_check(args, cwd, root, git_am=False):
    """Why applying this patch is refused: "aiops" if it could write into the .aiops tree (any `-pN` strip level,
    under any `--directory`/`-d`), "stdin" if the patch can't be read, else None."""
    if git_am and any(a in AM_CONTROL or a.startswith("--show-current-patch") for a in args):
        return None
    dirs, files, stdin, i = [""], [], False, 0
    while i < len(args):
        a = args[i]
        if a.startswith(("--directory=", "--input=")):
            (dirs if a.startswith("--d") else files).append(a.split("=", 1)[1])
        elif a in ("-d", "--directory", "-i", "--input") and i + 1 < len(args):
            (dirs if a in ("-d", "--directory") else files).append(args[i + 1])
            i += 1
        elif re.match(r"^-[di].+", a):
            (dirs if a[1] == "d" else files).append(a[2:])
        elif a in PATCH_VALUE_OPTS:
            i += 1
        elif a == "-":
            stdin = True
        elif not a.startswith("-"):
            files.append(a)
        i += 1
    dirs, files = list(dict.fromkeys(dirs)), list(dict.fromkeys(files))  # each value once (0025 S13)
    if len(dirs) + len(files) > PATCH_VALUES + 1:  # "" is the default directory
        raise errors.ScanBounded(" ".join(args)[:80], PATCH_VALUES_LIMIT)
    for v in dirs + files:
        if len(os.fsencode(v)) >= PATH_BYTES or v.count("/") >= 256:
            raise errors.ScanBounded(v[:80], PATH_LIMIT)
    for f in files:
        secret_scan._check_time(_deadline(), f)
        rel = _rel(root, f, cwd)
        if rel and _aiops_protected(rel):
            return "aiops"  # `patch .aiops/…/plan.md < x`: the file patched in place
    readable = [(f, Path(cwd) / f) for f in files if (Path(cwd) / f).is_file()]
    if stdin or not readable:
        return "stdin"
    for name, f in readable:
        with open(f, "rb") as fh:  # bounded (0025 S12): the file, each path and the strip levels, under the deadline
            data = fh.read(PATCH_BYTES + 1)
        if len(data) > PATCH_BYTES:
            raise errors.ScanBounded(name, PATCH_LIMIT)
        for m in PATCH_PATH_RE.finditer(data.decode("utf-8", errors="replace")):
            for g in filter(None, m.groups()):
                if g.startswith('"') and g.endswith('"'):  # git's C-quoted names: "a/.aio\160s/…"
                    g = g[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
                if len(g.encode("utf-8", "surrogatepass")) > 4096 or g.count("/") >= 256:
                    raise errors.ScanBounded(g, PATCH_PATH_LIMIT)
                parts = g.split("/")
                for k in range(len(parts)):  # every -pN strip level
                    secret_scan._check_time(_deadline(), g)
                    for d in dirs:
                        secret_scan._check_time(_deadline(), g)  # per value too (0025 S13)
                        rel = _rel(root, "/".join(filter(None, [d] + parts[k:])), cwd)
                        if rel and _aiops_protected(rel):
                            return "aiops"
    return None


def _extract_dirs(name, args):
    """Where `tar -x` / `unzip` extract to ("." when no directory is given), or [] if the command doesn't extract."""
    args = _norm_tar(args) if name == "tar" else args
    if name == "unzip":
        if any(a in ("-l", "-t", "-v", "-Z", "-p") for a in args):
            return []
        dirs = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-d"] + [
            a[2:] for a in args if a.startswith("-d") and len(a) > 2
        ]
        return dirs or ["."]
    if name == "tar":
        if not any(a in ("--extract", "--get") or re.match(r"^-[A-Za-z]*x", a) for a in args) and not (
            args and not args[0].startswith("-") and "x" in args[0]
        ):
            return []
        dirs = (
            [args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-C", "--directory")]
            + [a[2:] for a in args if a.startswith("-C") and len(a) > 2]
            + [a.split("=", 1)[1] for a in args if a.startswith("--directory=")]
        )
        return dirs or ["."]
    return []


INCOMING_GUARDED_RE = re.compile(r"^(\.aiops/(config(/|\.json$)|install-state\.json$)|\.claude/settings\.json$)")


def _incoming_problem(root, rels):
    """The first incoming path that is human-owned config or protected, else None. Intent folders (approvals) pass."""
    pglobs = globs(root, "protected-paths")
    for rel in rels:
        rel = posixpath.normpath(rel.lstrip("/"))
        if rel.startswith("../") or rel == "..":
            continue  # lands outside the repo
        if INCOMING_GUARDED_RE.match(rel) or INCOMING_GUARDED_RE.match(rel.casefold()) or glob_hit_ci(rel, pglobs):
            return rel
    return None


def _archive_file(name, args):
    """The archive a `tar -x` / `unzip` reads, else None."""
    if name == "unzip":
        skip = False
        for a in args:
            if skip:
                skip = False
            elif a == "-d":
                skip = True
            elif not a.startswith("-"):
                return a
        return None
    for i, a in enumerate(args):  # tar
        if a in ("-f", "--file") and i + 1 < len(args):
            return args[i + 1]
        if a.startswith("--file="):
            return a.split("=", 1)[1]
        if a.startswith("-") and not a.startswith("--") and "f" in a:  # -xzf x.tgz, -xzfx.tgz
            rest = a[a.index("f") + 1 :]
            return rest or (args[i + 1] if i + 1 < len(args) else None)
        if i == 0 and not a.startswith("-") and "f" in a:  # old style: `tar xfz x.tgz`
            return args[1] if len(args) > 1 else None
    return None


def _archive_members(path):
    """(member names, [(link member, its target)]) of a tar (any compression) or zip archive, or None if it can't be read."""
    import tarfile
    import zipfile

    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                infos = z.infolist()
                links = [
                    (i.filename, z.read(i).decode(errors="replace"))
                    for i in infos
                    if (i.external_attr >> 16) & 0o170000 == 0o120000
                ]
                return [i.filename for i in infos], links
        with tarfile.open(path) as t:
            members = t.getmembers()
            return [m.name for m in members], [
                (m.name, m.linkname if m.issym() else posixpath.relpath(m.linkname, posixpath.dirname(m.name) or "."))
                for m in members
                if m.issym() or m.islnk()
            ]
    except (OSError, tarfile.TarError, zipfile.BadZipFile, EOFError):
        return None


TAR_REWRITE_RE = re.compile(r"^(--transform|--xform|--absolute-names$|-P$|-[A-Za-z]*P[A-Za-z]*$)")


TAR_LONG = (
    "--strip-components",
    "--transform",
    "--xform",
    "--one-top-level",
    "--one-file-system",
    "--absolute-names",
    "--directory",
    "--file",
    "--extract",
    "--get",
    "--list",
    "--create",
    "--to-stdout",
    "--to-command",
    "--totals",
    "--touch",
    "--delay-directory-restore",
    "--dereference",
    "--delete",
    "--diff",
    "--gzip",
    "--gunzip",
)


def _norm_tar(args):
    """tar's arguments with long options expanded from any unique prefix GNU tar accepts (--strip-comp, --tran)."""
    out = []
    for a in args:
        if a.startswith("--") and len(a) > 2:
            name, eq, val = a.partition("=")
            full = [o for o in TAR_LONG if o.startswith(name)]
            name = name if name in TAR_LONG else (full[0] if len(full) == 1 else name)
            a = name + eq + val
        out.append(a)
    return out


def _strip_count(args):
    for i, a in enumerate(args):
        if a.startswith("--strip-components=") or a.startswith("--strip="):
            return int(a.split("=", 1)[1]) if a.split("=", 1)[1].isdigit() else -1
        if a in ("--strip-components", "--strip") and i + 1 < len(args):
            return int(args[i + 1]) if args[i + 1].isdigit() else -1
    return 0


def _dest_guarded(root, base):
    """True if extracting into repo-relative dir `base` could reach the repo root, .aiops/, .claude/ or a protected path."""
    prefix = "" if base in ("", ".") else base.rstrip("/").casefold() + "/"  # folded (0026 R-4)
    return (
        not prefix
        or any(g.startswith(prefix) for g in (".aiops/", ".claude/"))
        or any(g.casefold().startswith(prefix) for g, _ in globs(root, "protected-paths"))
        or prefix.startswith((".aiops/", ".claude/"))
    )


TAR_ABSOLUTE_RE = re.compile(r"^(--absolute-names$|-[ABDEFGIJMOQRSUWYZacdehijklmnopqrstuvwxyz]*P)")  # a cluster
# stops at a letter that takes a value (`-CPath` is a directory)


def _tar_absolute_members(args, cwd, links=None, written=(), opaque=False):
    """(why, targets) for `tar -x` with `-P`/`--absolute-names`, which writes each member where its name says: an
    absolute name as it is, a relative one under the extraction directory, `..` kept (0026 S28, R4-4). `targets` are
    for the safety checks in every repo; `why` names an archive that can't be read first. (None, []) without `-P`."""
    args = _norm_tar(args)
    if not _extract_dirs("tar", args) or not any(
        TAR_ABSOLUTE_RE.match(a) or (k == 0 and not a.startswith("-") and "P" in a) for k, a in enumerate(args)
    ):
        return None, []
    archive = _archive_file("tar", args)
    apath = os.path.normpath(str(Path(cwd) / os.path.expanduser(archive))) if archive else ""
    if archive and (opaque or any(w == apath or apath.startswith(w.rstrip("/") + "/") for w in written)):
        return f"an earlier part of this command writes '{archive}', and `tar -P` writes where its members say", []
    listing = _archive_members(Path(cwd) / os.path.expanduser(archive)) if archive else None
    if listing is None:
        return f"`tar -P` writes where its members say, and the archive can't be read ({archive or 'none named'})", []
    strip = max(_strip_count(args), 0)
    targets = []
    for d in [v for d in _extract_dirs("tar", args) for v in _via_links_all(d, cwd, links or {})]:
        base = Path(cwd) / os.path.expanduser(d)
        for m in listing[0]:
            for name in {m, "/".join(Path(m).parts[strip:]) if strip else m}:  # with and without the stripped parts
                targets.append(os.path.normpath(name if name.startswith("/") else str(base / name)))
    return None, list(dict.fromkeys(targets))


def _incoming_archive(name, args, cwd, root, links=None, written=(), opaque=False):
    """Why extracting this archive into the repo is refused (G-FILE-06), else None."""
    args = _norm_tar(args) if name == "tar" else args
    if name == "tar" and any(a.startswith("--one-top-level") for a in args):
        return "`tar --one-top-level` chooses where members land, so the archive can't be inspected"
    dests = [v for d in _extract_dirs(name, args) for v in _via_links_all(d, cwd, links or {})]
    dests = [d for d in dests if _rel(root, d, cwd) is not None]
    if not dests:
        return None  # not extracting, or only outside the repo
    archive = _archive_file(name, args)
    apath = os.path.normpath(str(Path(cwd) / os.path.expanduser(archive))) if archive else ""
    if archive and (opaque or any(w == apath or apath.startswith(w.rstrip("/") + "/") for w in written)):
        return f"an earlier part of this command writes '{archive}', so it can't be inspected before it's extracted"
    listing = _archive_members(Path(cwd) / os.path.expanduser(archive)) if archive else None
    strip = _strip_count(args) if name == "tar" else 0
    if listing is not None:
        if name == "tar" and any(TAR_REWRITE_RE.match(a) for a in args if a != args[0] or a.startswith("-")):
            return "`tar --transform` / `-P` rewrites where members land, so the archive can't be inspected"
        if strip < 0:
            return "`--strip-components` has no count the guard can read"
        for member, target in listing[1]:  # links: only where they can't reach out of the destination
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(member), target))
            if (
                target.startswith("/")
                or resolved == ".."
                or resolved.startswith("../")
                or any(_dest_guarded(root, _rel(root, d, cwd)) for d in dests)
            ):
                return "the archive holds a symlink or hardlink member that can redirect where files land"
    members = (
        None
        if listing is None
        else ["/".join(Path(m.lstrip("/")).parts[strip:]) for m in listing[0] if len(Path(m.lstrip("/")).parts) > strip]
    )
    if members is None:
        # tar and unzip drop `..` member names, so an unreadable archive matters only where guarded paths lie below
        for d in dests:
            if _dest_guarded(root, _rel(root, d, cwd)):
                return f"`{name}` reads an archive that can't be inspected ({archive or 'no archive named'})"
        return None
    real_root = _realpath(str(root))
    for d in dests:
        base = _rel(root, d, cwd)
        landed = []
        for m in members:
            rel = posixpath.join(base, m)
            landed.append(rel)
            real = _realpath(os.path.join(real_root, rel))  # through symlinks already in the repo
            if real.startswith(real_root.rstrip("/") + "/"):
                landed.append(os.path.relpath(real, real_root))
        hit = _incoming_problem(root, landed)
        if hit:
            return f"the archive would write '{hit}', which is human-owned or protected"
    return None


GIT_VALUE_OPTS = {  # options whose value is the next word (0005 review round 1: a value isn't a ref)
    "merge": {
        "-m",
        "-F",
        "-s",
        "-X",
        "--strategy",
        "--strategy-option",
        "--into-name",
        "--file",
        "--message",
        "--cleanup",
    },
    "rebase": {"-s", "-X", "--strategy", "--strategy-option", "-x", "--exec", "-C", "--onto"},
    "cherry-pick": {"-m", "--mainline", "-X", "--strategy", "--strategy-option"},
    "switch": {"-c", "-C", "--create", "--force-create", "--orphan", "--conflict"},  # 0026 S2
    "checkout": {"-b", "-B", "--orphan", "--conflict", "--pathspec-from-file"},
    "reset": {"--pathspec-from-file"},
    "revert": {"-m", "--mainline", "-X", "--strategy", "--strategy-option", "--cleanup"},  # 0026 S3
    "update-ref": {"-m"},
    "symbolic-ref": {"-m"},
    "branch": {"-u", "--set-upstream-to", "--format", "--sort", "--points-at"},  # 0026 S20
    "fetch": {"-j", "--jobs", "-o", "--server-option", "--depth", "--deepen", "--shallow-since", "--shallow-exclude",
              "--refmap", "--upload-pack", "--negotiation-tip", "--filter", "--recurse-submodules-default",
              "--submodule-prefix"},  # fmt: skip
    "push": {"-o", "--push-option", "--repo", "--receive-pack", "--exec", "--recurse-submodules"},
    "replace": {"--format"},
    "worktree": {"-b", "-B", "--reason"},  # 0026 S21
}


def _git_operands(sub, rest, extra=()):
    """(operands, {option: value}) of a git subcommand, skipping option values (`extra`: more value options)."""
    ops, vals, i, takes = [], {}, 0, GIT_VALUE_OPTS.get(sub, set()) | set(extra)
    while i < len(rest):
        a = rest[i]
        if a in takes and i + 1 < len(rest):
            vals[a] = rest[i + 1]
            i += 2
            continue
        if len(a) > 2 and a.startswith("-") and not a.startswith("--"):  # clusters and stuck values: -m2, -nm2
            hit = next((k for k, ch in enumerate(a[1:], 1) if "-" + ch in takes), None)
            if hit is not None:
                val = a[hit + 1 :] or (rest[i + 1] if i + 1 < len(rest) else "")
                vals["-" + a[hit]] = val
                i += 1 if a[hit + 1 :] else 2
                continue
        if a.startswith("--") and "=" in a:
            vals[a.split("=", 1)[0]] = a.split("=", 1)[1]
        elif not a.startswith("-"):
            ops.append(a)
        i += 1
    return ops, vals


def _git_paths(root, *args):
    """Paths a git command lists with -z, or None if it fails."""
    out = git(root, *args)
    return None if out is None else [p for p in out.split("\0") if p]


GIT_RUNS_KEYS = (  # git -c keys whose value git runs as a command (0005 review rounds 3-4)
    r"core\.(editor|pager|sshcommand|fsmonitor|askpass|hookspath)|sequence\.editor|pager\.[^=]+|"
    r"diff\.[^=]*(external|textconv|command)|credential\.[^=]*helper|(merge|diff)tool\.[^=]+|gpg\.[^=]*program|"
    r"filter\.[^=]+\.(clean|smudge|process)|uploadpack\.packobjectshook|alias\.[^=]+|merge\.[^=]+\.driver"
)
GIT_RUNS_RE = re.compile(rf"^({GIT_RUNS_KEYS})=(?P<cmd>.+)$", re.I)
SAFE_READ_COMMANDS = {
    "ls",
    "cat",
    "echo",
    "printf",
    "true",
    "false",
    "test",
    "[",
    "[[",
    "pwd",
    "grep",
    "rg",
    "head",
    "tail",
    "wc",
    "sleep",
    ":",
    "which",
    "type",
    "stat",
    "file",
    "du",
    "df",
    "date",
    "env",
    "mkdir",
    "cd",
    "pushd",
    "popd",
    "find",
    "tree",
    "sort",
    "uniq",
    "diff",
    "cmp",
    "sha256sum",
    "md5sum",
}


GIT_READONLY_SUBS = {
    "status",
    "log",
    "diff",
    "show",
    "rev-parse",
    "ls-files",
    "ls-tree",
    "cat-file",
    "describe",
    "shortlog",
    "blame",
    "grep",
    "fetch",
    "rev-list",
    "name-rev",
    "for-each-ref",
    "show-ref",
    "merge-base",
    "remote",
    "help",
    "version",
    "config",
    "",
    "add",
    "commit",
    "restore",
    "rm",
    "mv",
    "stash",
    "clean",
    "apply",
    "am",
    "format-patch",
    "bisect",
    "submodule",
    "clone",
    "init",
    "gc",
    "fsck",
    "count-objects",
    "verify-commit",
    "verify-tag",
}


HEAD_MOVERS = {"switch", "checkout", "reset", "revert", "symbolic-ref", "update-ref"}  # 0026 R-2
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
NEW_BRANCH_OPTS = ("-b", "-B", "-c", "-C", "--create", "--force-create", "--orphan")


REFS_DELETED = "deleted"  # an earlier segment only deleted branches other than main (0026 S15)


def _main_refs(root):
    """The names of the main refs (0026 resolved question 1: the main refs only, no ancestry). A name alone is not
    trusted: `_main_commits` is (0026 S15, review round 1 M-3)."""
    main = config(root)["main_branch"]
    return {main, f"origin/{main}", f"refs/heads/{main}", f"refs/remotes/origin/{main}"}


def _main_commits(root, word):
    """The commits of `refs/heads/<main>` and `refs/remotes/origin/<main>`: a target is trusted as main when it resolves
    to one of them, not by its name (0026 S15, review round 1 M-3: after `git tag main other`, `main` names the tag).
    One strict lookup: a failure or a timeout is G-FAIL-03; a missing ref is simply absent."""
    main = config(root)["main_branch"]
    want = (f"refs/heads/{main}", f"refs/remotes/origin/{main}")
    out = _git_bounded(root, "for-each-ref", "--format=%(refname) %(objectname)", *want, word=word, strict=True)
    pairs = (line.partition(" ") for line in (out or "").splitlines())
    return {sha for name, _sep, sha in pairs if name in want}  # exact names: a pattern also matches below a slash


REPLACE_REFS = "refs/replace/"
BRANCH_LIST_OPTS = {"-l", "--list", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--with",
                    "--without", "--show-current", "--edit-description", "--unset-upstream", "-u",
                    "--set-upstream-to"}  # fmt: skip


def _hits_main_ref(root, ref):
    """True when writing `ref` (a refspec destination, a branch or a ref name) could write `refs/heads/<main>`,
    `refs/remotes/origin/<main>` or a replace ref (0026 S20, review round 2 M-8). A short name is read every way git
    may complete it (`main`, `heads/main`, `origin/main`), case-folded (one loose ref file on a case-insensitive
    filesystem); a `*` pattern counts when it can match one of them."""
    main = config(root)["main_branch"]
    mains = (f"refs/heads/{main}".casefold(), f"refs/remotes/origin/{main}".casefold())
    r = ref.lstrip("+").casefold()
    forms = {r} if r.startswith("refs/") else {r, f"refs/{r}", f"refs/heads/{r}", f"refs/remotes/{r}"}
    for f in forms:
        if "*" not in f:
            if f in mains or f.startswith(REPLACE_REFS):
                return True
            continue
        pat = re.compile(".*".join(re.escape(part) for part in f.split("*")), re.S)
        pre = f.split("*", 1)[0]
        if any(pat.fullmatch(m) for m in mains) or REPLACE_REFS.startswith(pre) or pre.startswith(REPLACE_REFS):
            return True
    return False


def _git_flags(rest):
    """The options of a subcommand's words, a short cluster split into its letters (`-fq` → `-f`, `-q`), up to `--`."""
    flags = set()
    for a in rest:
        if a in ("--", "--end-of-options"):
            break
        if a.startswith("--"):
            flags.add(a.split("=", 1)[0])
        elif a.startswith("-") and len(a) > 1:
            flags |= {f"-{ch}" for ch in a[1:]}
    return flags


def _long_is(word, full):
    """True if word spells the long option `full`, or a prefix of it git reads as it (the caller knows it unique)."""
    name = word.split("=", 1)[0]
    return name == full or (len(name) > 3 and full.startswith(name))


def _worktree_branch(rest):
    """The branch `git worktree add` creates (0026 S21, review round 3 R3-1): `-b|-B <name>`, or, with neither,
    no `--detach` and no commit (or `--orphan`), the one git names after the new directory (`add ../main`). None if
    it creates none. A prefix of `--orphan` or `--detach` is read as git reads it."""
    ops, vals = _git_operands("worktree", rest)
    if ops[:1] != ["add"]:
        return None
    for o in ("-b", "-B"):
        if o in vals:
            return vals[o]
    words = [a for a in rest if a.startswith("--")]
    if any(_long_is(a, "--detach") for a in words) or len(ops) < 2:
        return None
    if len(ops) == 2 or any(_long_is(a, "--orphan") for a in words):
        return os.path.basename(ops[1].rstrip("/")) or None
    return None


def _ref_destinations(sub, rest, args=(), current=None):
    """(refs a git command writes, why it can't be inspected) for the commands that can write a main ref or a replace
    ref (0026 S20): `update-ref`/`symbolic-ref` (their ref), `branch` (create, `-f`, `-m|-M|-c|-C`: the new name;
    since S21 `-d|-D` too: the names it deletes), `switch -c|-C`/`checkout -b|-B` and `worktree add` (the new branch),
    and the destinations of `fetch`/`push` refspecs (with `--refmap` and `-c remote.*.fetch`; since S21
    `-c remote.*.push` for a push and `-c remote.*.fetch` for `remote update`). `fetch --stdin` reads its refspecs
    from input. Since S27: the old name of `branch -m|-M|--move` (`current()`, HEAD's branch, when only the new name
    is given), the branch `stash branch <name>` creates, and the branch `worktree add <dir> <branch>` checks out."""
    ops, vals = _git_operands(sub, rest)
    if sub == "stash":
        return (ops[1:2] if ops[:1] == ["branch"] else []), None
    if sub in ("update-ref", "symbolic-ref"):
        return (ops[:1] if len(ops) >= 2 or any(a in ("-d", "--delete") for a in rest) else []), None
    if sub in ("switch", "checkout"):
        return [vals[o] for o in NEW_BRANCH_OPTS if o in vals], None
    if sub == "worktree":
        branch = _worktree_branch(rest)
        if branch:
            return [branch], None
        detached = any(_long_is(a, "--detach") for a in rest if a.startswith("--")) or "-d" in _git_flags(rest)
        checked_out = ops[:1] == ["add"] and len(ops) >= 3 and not detached  # a commit there moves that branch
        return (ops[2:3] if checked_out else []), None
    if sub == "branch":
        flags = _git_flags(rest)
        if flags & {"-d", "-D", "--delete"}:
            return ops, None  # deleting main lets a later command create it anew (0026 S21)
        if flags & BRANCH_LIST_OPTS or not ops:
            return [], None
        if flags & {"-m", "-M", "--move"}:  # a rename deletes its old name (0026 S27, review round 4 R4-1)
            old = ops[:1] if len(ops) >= 2 else [current() or ""] if current else []
            return [o for o in old if o] + ops[-1:], None
        if flags & {"-c", "-C", "--copy"}:
            return ops[-1:], None
        return ops[:1], None
    configured = {"fetch": "fetch", "push": "push", "remote": "fetch"}
    if sub not in configured or sub == "remote" and ops[:1] != ["update"]:
        return [], None
    if sub == "fetch" and "--stdin" in rest:
        return [], "`git fetch --stdin` reads its refspecs from input, so their destinations can't be inspected"
    multi = sub == "remote" or sub == "fetch" and any(a in ("--all", "--multiple") for a in rest)
    specs = [] if multi else ops[1:]
    specs += [a.split("=", 1)[1] for a in rest if a.startswith("--refmap=")]
    specs += [rest[i + 1] for i, a in enumerate(rest[:-1]) if a == "--refmap"]
    key = re.compile(rf"^remote\.[^=]+\.{configured[sub]}=", re.I)
    specs += [args[i + 1].split("=", 1)[1] for i, a in enumerate(args[:-1]) if a == "-c" and key.match(args[i + 1])]
    return [s.split(":", 1)[1] for s in specs if ":" in s and not s.startswith("^")], None


REMOTE_REFSPEC_KEY_RE = re.compile(r"^(remote\..+\.(fetch|push|mirror)|rebase\.updaterefs)$", re.I)  # S21, S27
REF_WRITERS = {  # write refs they name nowhere on the command line (0026 S21, review round 3 R3-1)
    "send-pack": "pushes refs into the repository it names, `.` included",
    "receive-pack": "updates this repository's refs from what it reads on input",
    "fast-import": "writes the refs its input stream names",
}


def _refspecs_unseen(sub, rest, args):
    """Why a git command is refused for moving refs through refspecs that aren't on its command line (0026 S21,
    review round 3 R3-1): a `git config` write of `remote.*.fetch|push|mirror` (a later plain `git fetch`/`git push`
    follows it into any ref), `git remote add --mirror[=fetch|push]` (it writes `+refs/*:refs/*`), `-c
    remote.*.mirror` on a push, and the plumbing that writes refs named on its input. None if fine."""
    if sub in REF_WRITERS:
        return f"`git {sub}` {REF_WRITERS[sub]}, so their destinations can't be inspected"
    if sub == "config":
        write, words, _files = _git_config_write(_norm_git_config(rest))
        if write and words and REMOTE_REFSPEC_KEY_RE.match(words[0]):
            return (
                f"`git config` writes '{words[0]}', a remote's refspecs or mirror setting or a rebase's ref updates: "
                "a later plain `git fetch`, `git push` or `git rebase` follows it into any ref, main's and "
                "refs/replace/ included, unseen on its command line"
            )
    if sub == "remote" and rest[:1] == ["add"] and any(_long_is(a, "--mirror") for a in rest if a.startswith("--")):
        return "`git remote add --mirror` sets the refspec `+refs/*:refs/*`, so a later fetch can rewrite main's refs"
    if sub == "push" and any(
        a == "-c" and re.match(r"^remote\.[^=]+\.mirror(=|$)", args[i + 1], re.I) for i, a in enumerate(args[:-1])
    ):
        return "`-c remote.*.mirror` makes a push mirror every ref, so its destinations can't be inspected"
    return None


FALSE_WORDS = {"false", "no", "off", "0"}
CONFIG_ENV_UNREAD_RE = re.compile(  # keys the guard reads in `-c` (0026 S27): their `--config-env` value is unread
    rf"^(remote\..+|branch\..+|url\..+|rebase\.updaterefs|{GIT_RUNS_KEYS})$", re.I
)


def _update_refs(sub, rest, args):
    """Why a rebase is refused for updating the branches inside what it rewrites (0026 S27, review round 4 R4-1c):
    `--update-refs` (any prefix git reads as it, whatever follows it) or `-c rebase.updateRefs` not false moves every
    branch, main's included, that points into the rebased commits. None if fine."""
    if sub not in ("rebase", "pull"):
        return None
    if sub == "rebase" and any(_long_is(a, "--update-refs") for a in rest if a.startswith("--")):
        return "`git rebase --update-refs` moves every branch that points into the rebased commits, main's included"
    for i, a in enumerate(args[:-1]):
        key, eq, value = args[i + 1].partition("=")
        if a == "-c" and key.lower() == "rebase.updaterefs" and (not eq or value.lower() not in FALSE_WORDS):
            return f"`-c {args[i + 1]}` makes a rebase move every branch that points into the rebased commits"
    return None


def _main_ref_write(sub, rest, root, args=()):
    """Why a git command is refused for writing a main ref or a replace ref (G-FILE-06, 0026 S20, review round 2 M-8):
    main is trusted by the commit `refs/heads/<main>` and `refs/remotes/origin/<main>` point to, and a replace ref
    changes what any object reads as, so the agent writes neither. `git replace` is refused but for its read forms
    (bare, `-l`/`--list`, `--format`). None if fine."""
    if sub == "replace":
        flags = _git_flags(rest)
        ops = _git_operands(sub, rest)[0]
        reads = {"-l", "--list", "--format"}
        if flags <= reads and (not ops or flags & {"-l", "--list"}):
            return None
        return "`git replace` writes a ref under refs/replace/, which changes what an object reads as"
    why = _refspecs_unseen(sub, rest, args)
    if why:
        return why
    dests, why = _ref_destinations(sub, rest, args, lambda: current_branch(root))
    if why:
        return why
    hit = next((d for d in dests if _hits_main_ref(root, d)), None)
    if hit is None:
        return None
    main = config(root)["main_branch"]
    if "refs/replace" in hit.casefold() or hit.casefold().startswith("replace/"):
        return f"`git {sub}` writes '{hit}' under refs/replace/, which changes what an object reads as"
    flags = _git_flags(rest) if sub == "branch" else set()
    renamed = flags & {"-m", "-M", "--move"} and dests.index(hit) < len(dests) - 1  # the old name (0026 S27)
    if flags & {"-d", "-D", "--delete"} or renamed:  # 0026 S21
        return (
            f"`git branch` {'renames away, so deletes,' if renamed else 'deletes'} '{hit}' (refs/heads/{main} or "
            f"refs/remotes/origin/{main}): main is trusted by the commit those refs point to, and without it a later "
            "command can create main at another commit"
        )
    what = (
        "`git stash branch` creates the branch"
        if sub == "stash"
        else ("`git worktree add` creates the branch" if _worktree_branch(rest) else "`git worktree add` checks out")
        if sub == "worktree"
        else f"`git {sub}` writes"
    )
    return (
        f"{what} '{hit}' (refs/heads/{main} or refs/remotes/origin/{main}), and main is trusted by the "
        "commit those refs point to"
    )


def _deletes_branches(sub, rest, root):
    """True for a `git branch -d|-D|--delete <names>` that deletes local branches other than main and does nothing
    else (0026 S15, review round 1 M-1): it moves no ref a later main target resolves to, so after it a target spelled
    as a main ref that resolves to main's commit is still trusted. Anything else in it counts as a moved ref."""
    if sub != "branch" or not any(a in ("-d", "-D", "--delete") or re.match(r"^-[dDfq]*[dD][dDfq]*$", a) for a in rest):
        return False
    names = [a for a in rest if not a.startswith("-")]
    opts = [a for a in rest if a.startswith("-")]
    if not names or not all(a in ("--delete", "--force", "--quiet") or re.match(r"^-[dDfq]+$", a) for a in opts):
        return False
    main = config(root)["main_branch"].casefold()
    return not any(n.casefold() in (main, f"refs/heads/{main}") for n in names)


def _is_path(root, op, cwd):
    """True if op names an existing path, or a tracked one (a file deleted on disk), from where git runs."""
    if os.path.lexists(Path(cwd) / Path(op).expanduser()):
        return True
    rel = _rel(root, op, cwd)
    if rel is None:
        return False
    return bool(_git_bounded(root, "ls-files", "-z", "--", rel or ".", word=op, strict=True))


def _head_target(sub, rest, root, cwd):
    """(target, why, paths, sha) for a switch/checkout/reset that moves HEAD, the index or the tree to another commit;
    all None for its path forms (judged as today) and for no move. A target the guard can't resolve is `why`. `paths`
    limits the move to a pathspec (read from git's cwd): `-p` with a revision, `reset <rev> <paths>` (0026 S11). A bare
    trailing `--` is git's ref form, not a path form (review round 1 H-1). `sha` is the commit git moves to: `switch`
    and `checkout <branch>` read `refs/heads/<name>` first, as git does, so a tag can't stand in for a branch (S15)."""
    none = None, None, None, None
    if any(a.startswith("--pathspec-from-file") for a in rest):
        return none  # the path form
    patch = sub != "switch" and any(a in ("-p", "--patch") for a in rest)
    paths, dashdash = None, "--" in rest
    if dashdash:
        rest, paths = rest[: rest.index("--")], rest[rest.index("--") + 1 :] or None
        if paths and not (sub == "reset" or patch):
            return none  # `checkout [<rev>] -- <paths>`: judged by the tree checks
    ops, vals = _git_operands(sub, ["@{-1}" if a == "-" else a for a in rest])
    new = next((k for k in NEW_BRANCH_OPTS if k in vals), None)
    if new and not ops:  # a new branch at HEAD; `switch --orphan` empties the tree, `checkout --orphan` keeps it
        return (EMPTY_TREE, None, None, EMPTY_TREE) if sub == "switch" and new == "--orphan" else none
    if not ops:
        return none  # `git reset`, `git checkout`, `git reset -- <paths>`: HEAD
    if not paths and not new and len(ops) > 1 and sub != "switch":
        if sub != "reset" and not patch:
            return none  # `checkout <rev> <paths>`
        paths = ops[1:]  # `reset <rev> <paths>`, `checkout -p <rev> <paths>` (or a path list: not a commit below)
    op = ops[0]
    if paths and op in ("HEAD", "@"):
        return none  # from HEAD: no other revision
    sha = None
    if sub != "reset" and not new and not paths and "@{" not in op:  # `switch x`, `checkout x`: the branch first
        sha = _git_bounded(root, "rev-parse", "-q", "--verify", f"refs/heads/{op}^{{commit}}", word=op)
    if sha is None:
        sha = _git_bounded(root, "rev-parse", "-q", "--verify", f"{op}^{{commit}}", word=op)
    if sha is not None:
        return op, None, paths, sha  # non-strict: a miss is None, a timeout raises
    if not new and sub != "switch" and (paths and not dashdash or not paths and _is_path(root, op, cwd)):
        return none  # a path list, or an existing or tracked path
    if not new and sub != "reset":  # git's DWIM: `checkout x` with only `<remote>/x`
        out = _git_bounded(
            root, "for-each-ref", "--format=%(refname) %(objectname)", f"refs/remotes/*/{op}", word=op, strict=True
        )
        refs = (out or "").splitlines()
        if len(refs) == 1:
            ref, _sep, sha = refs[0].partition(" ")
            return ref, None, paths, sha
    return None, f"`git {sub} {op}` can't be inspected (unknown ref: fetch it first)", None, None


FORCE_CREATE_OPTS = ("-B", "-C", "--force-create")


def _force_resets_branch(sub, rest, root):
    """True for `switch -C|--force-create <name>` or `checkout -B <name>` with no start point when `<name>` already
    exists: git resets that branch to HEAD, so a later segment can't trust what it resolved to before the command ran
    (0026 S16, review round 2 N-1). `-c`/`-b` refuse an existing branch, so they move nothing. A non-strict probe of
    `refs/heads/<name>`: a missing branch is False, a timeout raises (`_git_bounded`)."""
    if sub not in ("switch", "checkout"):
        return False
    ops, vals = _git_operands(sub, rest[: rest.index("--")] if "--" in rest else rest)
    name = next((vals[k] for k in FORCE_CREATE_OPTS if k in vals), None)
    if not name or ops:
        return False  # not a force-create, or one with a start point (`_head_target` inspects it)
    return _git_bounded(root, "rev-parse", "-q", "--verify", f"refs/heads/{name}", word=name) is not None


def _listed_commits(ops, lookup):
    """The commits a cherry-pick or revert lists (ranges through `rev-list`, else each operand), or None if one
    doesn't resolve. `lookup(*args)` runs git: `machine.git` for cherry-pick (0027's), `_git_bounded` for revert."""
    if any(".." in o or o.startswith("^") for o in ops):
        listed = lookup("rev-list", *ops)
        return listed.split() if listed else None
    commits = [lookup("rev-parse", "-q", "--verify", f"{o}^{{commit}}") for o in ops]
    return None if None in commits else commits


def _incoming_revert(rest, root, refs_moved):
    """Why a `git revert` is refused (G-FILE-06, 0026 R-2): a reverted commit's change touches human-owned config or a
    protected path. No commit is trusted as "from main" (resolved question 1). Lookups are bounded and fail closed."""
    if any(a in ("--abort", "--continue", "--skip", "--quit") for a in rest):
        return None
    if "--stdin" in rest:
        return "`git revert --stdin` reads its commits from input, so they can't be inspected"
    ops, vals = _git_operands("revert", rest)
    if refs_moved:
        return "an earlier part of this command moves a ref, so `git revert` can't be inspected before it runs"
    mainline = vals.get("-m") or vals.get("--mainline") or "1"
    commits = _listed_commits(ops, lambda *a: _git_bounded(root, *a, word=" ".join(ops)[:80] or "revert"))
    if not commits:
        return "`git revert` can't be inspected (unknown commit: fetch it first)"
    for c in commits:
        parents = (_git_bounded(root, "rev-list", "--parents", "-n", "1", c, word=c, strict=True) or "").split()[1:]
        if parents:
            base = f"{c}^{mainline}" if len(parents) > 1 else f"{c}^"
            out = _git_bounded(root, "diff", "-z", "--name-only", "--no-renames", base, c, "--", word=c, strict=True)
        else:  # a root commit
            out = _git_bounded(root, "show", "-z", "--name-only", "--no-renames", "--format=", c, word=c, strict=True)
        hit = _incoming_problem(root, [p for p in (out or "").split("\0") if p])
        if hit:
            return f"`git revert {c[:10]}` would bring in '{hit}', which is human-owned or protected"
    return None


def _ref_move(sub, rest, root):
    """(moves, new, why) for `git symbolic-ref` / `git update-ref` (0026 R-2, resolved question 8): `moves` when it
    repoints HEAD or the branch HEAD names (`symbolic-ref -q HEAD`, a non-strict probe: detached, only HEAD counts),
    `new` the commit-ish HEAD would then be. `update-ref --stdin` can't be inspected (`why`). The `-d` forms delete a
    ref and bring nothing in: a Known gap, they pass. Any other ref passes (a later switch to it is inspected)."""
    if sub not in ("symbolic-ref", "update-ref"):
        return False, None, None
    if sub == "update-ref" and "--stdin" in rest:
        return True, None, "`git update-ref --stdin` reads its updates from input, so they can't be inspected"
    if any(a in ("-d", "--delete") for a in rest):
        return False, None, None
    ops, _vals = _git_operands(sub, rest)
    if len(ops) < 2:
        return False, None, None  # the read forms: `symbolic-ref [-q] [--short] HEAD`
    if ops[0] not in ("HEAD", "@"):
        branch = _git_bounded(root, "symbolic-ref", "-q", "HEAD", word=ops[0])
        if not branch or ops[0] != branch:
            return False, None, None
    return True, ops[1], None


def _ref_writes(sub, rest):
    """True for a `symbolic-ref`/`update-ref` that writes or deletes some ref (not a read form): the segments after
    it can't trust what a ref resolved to before the command ran (0026 S15)."""
    if "--stdin" in rest or any(a in ("-d", "--delete") for a in rest):
        return True
    return len(_git_operands(sub, rest)[0]) >= 2


def _moves_head(sub, rest, root):
    """True for the HEAD-moving `symbolic-ref` and `update-ref` forms: locked in states 1-3 (0026 spec correction 1)."""
    return _ref_move(sub, rest, root)[0]


def _incoming_head(sub, rest, root, refs_moved, cwd=None, moved=None):
    """Why a switch, checkout <branch>, reset <ref>, revert, `symbolic-ref HEAD <ref>` or `update-ref` of HEAD is
    refused (G-FILE-06, 0026 R-2): the commit it moves HEAD, the index or the tree to (or the reverted change) changes
    human-owned config or a protected path (lockfiles included, as for merges), and it doesn't resolve to main's commit
    (a revert never counts as main). `--soft`, `--mixed`, `--keep`, `--merge` and `--hard` all count. An unresolvable
    target is refused; a failed or timed-out lookup is G-FAIL-03 (`_git_bounded`). None if fine. `moved` (a list)
    gets True when this segment moves HEAD or writes a ref, so the segments after it can't be inspected (0026 S15:
    not for a path form, a bare reset or checkout, or a new branch at HEAD; a force-create of an existing branch
    counts, S16)."""
    mark = moved.append if moved is not None else (lambda _x: None)
    if sub == "revert":
        mark(True)
        return _incoming_revert(rest, root, refs_moved)
    if sub in ("symbolic-ref", "update-ref"):
        if _ref_writes(sub, rest):
            mark(True)
        moves, new, why = _ref_move(sub, rest, root)
        if why or not moves:
            return why
        target, paths = new, None
        sha = _git_bounded(root, "rev-parse", "-q", "--verify", f"{new}^{{commit}}", word=new)
        if sha is None:
            target, why = None, f"`git {sub} {new}` can't be inspected (unknown ref: fetch it first)"
    elif sub in ("switch", "checkout", "reset"):
        target, why, paths, sha = _head_target(sub, rest, root, cwd or root)
        if target is not None or why or _force_resets_branch(sub, rest, root):
            mark(True)
    else:
        return None
    if refs_moved and (target or why):
        if (  # only branches other than main were deleted: a main ref still resolves as it did (0026 S15, M-1)
            refs_moved == REFS_DELETED
            and not why
            and target in _main_refs(root)
            and sha in _main_commits(root, target)
        ):
            return None
        return f"an earlier part of this command moves a ref, so `git {sub}` can't be inspected before it runs"
    if why or target is None:
        return why
    out = _git_bounded(  # a pathspec is read from git's cwd; the names come back relative to the top
        cwd or root if paths else root,
        "diff",
        "-z",
        "--name-only",
        "--no-renames",
        "HEAD",
        sha,  # the commit git moves to, not the name: a tag `main` resolves before the branch (0026 S15)
        "--",
        *(paths or ()),
        word=target,
        strict=True,
    )
    hit = _incoming_problem(root, [p for p in (out or "").split("\0") if p])
    if not hit or sha in _main_commits(root, target):  # main, by its commit (0026 S15, review round 1 M-3)
        return None
    shown = "--orphan" if target == EMPTY_TREE else target
    return f"`git {sub} {shown}` would bring in '{hit}', which is human-owned or protected"


def _incoming_git(sub, rest, root, on_main, args=(), refs_moved=False, cwd=None, moved=None):
    """Why a stash pop/apply, merge, rebase, cherry-pick or pull is refused (G-FILE-06): it would bring in
    human-owned config or a protected path from somewhere a human didn't merge. The main branch (and origin/<main>)
    is trusted when the name resolves to its commit (0026 S15); intent folders (approval commits) always pass. Every
    operand is inspected. None if fine. A HEAD mover (switch, checkout, reset, …) is judged by `_incoming_head`
    (0026 R-2), which reports into `moved`."""
    if sub in HEAD_MOVERS:
        return _incoming_head(sub, rest, root, refs_moved, cwd, moved)
    main = config(root)["main_branch"]
    trusted = _main_refs(root)
    if any(a in ("--abort", "--continue", "--skip", "--quit") for a in rest):
        return None
    if sub not in ("pull", "stash", "merge", "rebase", "cherry-pick"):
        return None
    ops, vals = _git_operands(sub, rest)
    if refs_moved and (sub != "stash" or ops[:1] in (["pop"], ["apply"], ["branch"])):
        return f"an earlier part of this command moves a ref, so `git {sub}` can't be inspected before it runs"
    if sub == "pull":
        gconf = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "-c"]
        if (
            on_main
            and ops in ([], ["origin"], ["origin", main])
            and not any(c.startswith(("branch.", "remote.", "url.")) for c in gconf)
        ):  # a pull of main itself
            return None
        return "`git pull` brings in changes that can't be inspected before they land"
    if sub == "stash" and ops[:1] in (["pop"], ["apply"], ["branch"]):
        if git(root, "rev-parse", "-q", "--verify", "refs/stash") is None:
            return None  # no stash: git refuses on its own
        ref = (ops[2] if ops[0] == "branch" else ops[1]) if len(ops) > (2 if ops[0] == "branch" else 1) else "stash@{0}"
        paths = _git_paths(root, "stash", "show", "-z", "--name-only", "--include-untracked", ref)
        if paths is None:
            paths = _git_paths(root, "stash", "show", "-z", "--name-only", ref)
        if paths is None:
            return f"`git stash {ops[0]} {ref}` can't be inspected"
        hit = _incoming_problem(root, paths)
        return f"`git stash {ops[0]}` would write '{hit}', which is human-owned or protected" if hit else None
    if sub in ("merge", "rebase"):
        refs = ops + ([vals["--onto"]] if "--onto" in vals else [])
        if not refs:
            if git(root, "rev-parse", "-q", "--verify", "@{u}") is None:
                return None  # no upstream: git refuses on its own
            refs = ["@{u}"]
        for n, ref in enumerate(refs):
            if ref in trusted:  # by the commit it resolves to, not the name: a tag `main` comes first (0026 S15)
                sha = _git_bounded(root, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", word=ref)
                if sha is not None and sha in _main_commits(root, ref):
                    continue
            paths = _git_paths(root, "diff", "-z", "--name-only", f"HEAD...{ref}")
            if paths is not None and sub == "rebase" and n == 1:  # `rebase <upstream> <branch>` checks out <branch>
                more = _git_paths(root, "diff", "-z", "--name-only", "HEAD", ref)
                paths = None if more is None else paths + more
            if paths is None:
                return f"`git {sub} {ref}` can't be inspected (unknown ref: fetch it first)"
            hit = _incoming_problem(root, paths)
            if hit:
                return f"`git {sub} {ref}` would bring in '{hit}', which is human-owned or protected"
        return None
    if sub == "cherry-pick":
        if "--stdin" in rest:
            return "`git cherry-pick --stdin` reads its commits from input, so they can't be inspected"
        mainline = vals.get("-m") or vals.get("--mainline") or "1"
        commits = _listed_commits(ops, lambda *a: git(root, *a))
        if commits is None:
            return "`git cherry-pick` can't be inspected (unknown commit: fetch it first)"
        for c in commits:
            if any(git(root, "merge-base", "--is-ancestor", c, t) is not None for t in (main, f"origin/{main}")):
                continue  # already on main: trusted like main itself (review round 6)
            parents = (git(root, "rev-list", "--parents", "-n", "1", c) or "").split()[1:]
            if parents:
                base = f"{c}^{mainline}" if len(parents) > 1 else f"{c}^"
                paths = _git_paths(root, "diff", "-z", "--name-only", base, c)
            else:
                paths = _git_paths(root, "show", "-z", "--name-only", "--format=", c)
            if paths is None:
                return f"`git cherry-pick {c[:10]}` can't be inspected"
            hit = _incoming_problem(root, paths)
            if hit:
                return f"`git cherry-pick {c[:10]}` would bring in '{hit}', which is human-owned or protected"
    return None


SIGNING_CONFIG_RE = re.compile(
    r"^(user\.signingkey|gpg\..+|core\.(hookspath|fsmonitor|attributesfile|sshcommand|editor|pager)|sequence\.editor|"
    r"include\..+|includeif\..+|filter\..+|alias\..+|diff\..+)$",
    re.I,
)
GIT_CONFIG_READS = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "-l", "--list"}  # not --path/-z: formats
GIT_CONFIG_WRITES = {
    "--unset",
    "--unset-all",
    "--replace-all",
    "--add",
    "--rename-section",
    "--remove-section",
    "-e",
    "--edit",
}
GIT_CONFIG_VALUE_OPTS = {"-f", "--file", "--blob", "--type", "--default", "--comment", "--value"}
GIT_CONFIG_SUB_WRITES = {"set", "unset", "rename-section", "remove-section", "edit"}


def _git_config_write(rest):
    """(writes, its words, its files) of a `git config …` whose options `_norm_git_config` spelled out: writes is
    True when it sets or removes a key (`--add`, `--unset`, `set|unset …`, `key value`); words starts at the key.
    Knows the `git config set|unset|get` subcommand form."""
    opts, words, files, i = [], [], [], 0
    while i < len(rest):
        a = rest[i]
        if a in GIT_CONFIG_VALUE_OPTS and i + 1 < len(rest):
            files += [rest[i + 1]] if a in ("-f", "--file") else []
            opts.append(a)
            i += 2
            continue
        if a.startswith("--file="):
            files.append(a.split("=", 1)[1])
        (opts if a.startswith("-") else words).append(a)
        i += 1
    write = any(o in GIT_CONFIG_WRITES for o in opts)
    if words and words[0] in GIT_CONFIG_SUB_WRITES:
        write, words = True, words[1:]
    elif words and words[0] in ("get", "list"):
        return False, words[1:], files
    if not write and any(o in GIT_CONFIG_READS for o in opts):
        return False, words, files
    return write or len(words) >= 2, words, files  # `git config key value`


def _git_config_writes_signing(rest, cwd, root):
    """`git config …` that sets or removes a key able to run code or change signing, or writes a file under
    `.git/` (`-f .git/config`). Reads stay allowed."""
    write, words, files = _git_config_write(rest)
    if not write:
        return False
    in_git_dir = any((r := _rel(root, f, cwd)) is not None and _in_git_dir(r) for f in files)
    if write and (in_git_dir or (not words and not files)):  # `git config -e` / `git config edit` opens .git/config
        return True
    return write and bool(words) and bool(SIGNING_CONFIG_RE.match(words[0]))


def _secret_template(rel):
    """`.env.example|.sample|.template` and public keys are documentation, not secrets (as the shell guards had it)."""
    name = rel.rsplit("/", 1)[-1]
    return name in (".env.example", ".env.sample", ".env.template") or name.endswith(".pub")


_SUBSTITUTED = contextvars.ContextVar("_SUBSTITUTED", default=None)  # [bytes added], one per pre-bash call (0025 S16)
SUBSTITUTED_CALL_BYTES = 1 << 20
SUBSTITUTED_CALL_LIMIT = "1 MiB of substituted variables per call"
_PATH_DIRS = contextvars.ContextVar("_PATH_DIRS", default=None)  # {PATH: dirs}, one per pre-bash call (0025 S10)


def _writable_path_dirs():
    cache = _PATH_DIRS.get()
    path = os.environ.get("PATH", "")
    if cache is not None and path in cache:  # an access() and a realpath per PATH entry: once per call, not per target
        return list(cache[path])
    out = []
    for d in path.split(os.pathsep):
        if d and os.path.isabs(d) and os.access(d, os.W_OK):
            out.append(_realpath(d))
    if cache is not None:
        cache[path] = tuple(out)
    return out


def _toolchain_path(p, root):
    """Shell startup files, git's global config, installed plugins (defaults/toolchain-paths), ~/bin and every
    user-writable PATH directory: an agent's write there runs inside the human's next approval. The target is
    resolved (symlinks, `..`) and also probed as a directory (`cp x ~/.local/bin/`, `cp x ~/.config/fish`)."""
    real = _realpath(str(p))
    probes = [real, real + "/x"]  # a directory target, existing or not, counts as inside
    homebin = _realpath(str(Path.home() / "bin"))
    dirs = _writable_path_dirs() + [homebin]
    return any(
        glob_hit(q, globs(root, "toolchain-paths")) or any(q == d or q.startswith(d.rstrip("/") + "/") for d in dirs)
        for q in probes
    )


WHOLE_TREE_RE = re.compile(r"^(\.|\./|:/.*|:\(.*|.*[*?\[].*)$")


def _rewrites_tree_from_rev(sub, rest):
    """`git checkout <rev> -- .` / `git restore -s <rev> ':/'` / `git reset <rev> .`: older versions of everything,
    protected files included. `git restore -p -s <rev>` with no path is the whole tree; `reset` from HEAD (`git reset
    HEAD .`, unstaging) isn't another revision (0026 S11)."""
    if sub == "restore":
        rev = any(
            a in ("-s", "--source") or a.startswith("--source=") or (a.startswith("-s") and len(a) > 2) for a in rest
        )
        if rev and any(a in ("-p", "--patch") for a in rest):
            values = {i + 1 for i, a in enumerate(rest) if a in ("-s", "--source")}
            if all(a.startswith("-") or i in values for i, a in enumerate(rest)):
                return True
    elif sub in ("checkout", "reset") and "--" in rest:
        before = [a for a in rest[: rest.index("--")] if not a.startswith("-")]
        rev = bool(before) and (sub == "checkout" or before[0] not in ("HEAD", "@"))
    elif sub in ("checkout", "reset"):  # `git checkout HEAD~1 .`: a rev, then paths
        operands = [a for a in rest if not a.startswith("-")]
        if sub == "reset" and operands[:1] in (["HEAD"], ["@"]):
            return False
        return len(operands) >= 2 and any(WHOLE_TREE_RE.match(p) for p in operands[1:])
    else:
        return False
    paths = rest[rest.index("--") + 1 :] if "--" in rest else [a for a in rest if not a.startswith("-")]
    return rev and any(WHOLE_TREE_RE.match(p) for p in paths)


def _in_plugin(target, cwd, root):
    """True for a write into the installed plugin (not when the project *is* the plugin checkout)."""
    if _resolved(PLUGIN_ROOT) == _resolved(root):
        return False
    p = Path(target).expanduser()
    p = (Path(cwd) / p) if not p.is_absolute() else p
    try:
        _resolved(p).relative_to(_resolved(PLUGIN_ROOT))
        return True
    except ValueError:
        return False


def _write_safety_problem(t, words, cwd, root, gates):
    """The checks a write target gets in every repo, before the gated ones: the installed plugin (G-TOOL-02) and,
    outside the repo or in a repo without gates, secret material (G-SEC-01) and what runs when the human approves
    (G-TOOL-04). Shared by the shell write targets and `checkout-index --prefix` (0026 S13). Returns (the block
    message or None, the target's repo-relative path or None)."""
    if _in_plugin(t, cwd, root):
        return (
            _block(
                "G-TOOL-02",
                f"`{' '.join(words)[:80]}` writes into the installed plugin ({t}).",
                "the plugin's code is what the human runs to approve; change it through its own repo.",
            ),
            None,
        )
    rel = _rel(root, t, cwd)
    if rel is not None and gates:  # inside an initialized repo: the gated checks name it
        return None, rel
    p = Path(t).expanduser()  # outside the repo: never secret material, nor what runs inside the human's approval
    p = p if p.is_absolute() else Path(cwd) / p
    if glob_hit_ci(str(p), globs(root, "secret-paths")) and not _secret_template(p.name):
        return (
            _block(
                "G-SEC-01",
                f"'{p}' is secret material; shell writes count too.",
                "ask the human to change credentials themselves.",
            ),
            rel,
        )
    if _toolchain_path(p, root) or _holds_toolchain(p, root):
        return (
            _block(
                "G-TOOL-04",
                f"'{p}' is part of what runs when the human approves (PATH, shell "
                "startup, git config, installed plugins).",
                "ask the human to change it themselves.",
            ),
            rel,
        )
    return None, rel


DELETERS = {"rm", "rmdir", "unlink", "shred"}
FIND_FILTERS = {
    "-name",
    "-iname",
    "-path",
    "-ipath",
    "-wholename",
    "-iwholename",
    "-regex",
    "-iregex",
    "-type",
    "-newer",
    "-mtime",
    "-mmin",
    "-size",
    "-empty",
    "-user",
    "-group",
    "-perm",
}


def delete_targets(words):
    """The paths a simple command deletes or moves away: rm/rmdir/unlink/shred operands, mv sources, find -delete
    roots. Options end at `--`."""
    if not words:
        return []
    name, args = Path(words[0]).name, words[1:]
    ops, after = [], False
    for a in args:
        if after or not a.startswith("-") or a == "-":
            ops.append(a)
        elif a == "--":
            after = True
    if name in DELETERS:
        return ops
    if name == "link":  # hard link: the source becomes writable through the new name
        return ops[:1]
    if (name == "cp" and any(a in ("-l", "--link") or re.match(r"^-[a-zA-Z]*l", a) for a in args)) or (
        name == "ln" and not any(re.match(r"^-[a-zA-Z]*s", a) or a == "--symbolic" for a in args)
    ):
        return ops[:-1] if not (_target_directory(args, name) or _main_target_directory(args)) else ops
    if name == "mv":
        return ops if (_target_directory(args, name) or _main_target_directory(args)) else ops[:-1]
    if name == "rsync":
        rops = _rsync_operands(args)
        linkdest = [a.split("=", 1)[1] for a in args if a.startswith("--link-dest=")] + [
            args[i + 1] for i, a in enumerate(args[:-1]) if a == "--link-dest"
        ]
        out = rops[-1:] if any(a.startswith("--del") for a in args) else []  # --del, --delete*: the destination
        return out + linkdest + (rops[:-1] if {"--remove-source-files", "--remove-sent-files"} & set(args) else [])
    if (
        name == "find"
        and _find_deletes(args)
        and not _find_only_empty_dirs(args)
        and (not _find_name_filters(args) or _find_negated(args))
    ):  # unfiltered or negated: the whole tree
        return _find_roots(args)
    return []


RSYNC_VALUE_OPTS = {
    "-e",
    "--rsh",
    "-f",
    "--filter",
    "--exclude",
    "--include",
    "--exclude-from",
    "--include-from",
    "--files-from",
    "--chmod",
    "--chown",
    "--backup-dir",
    "--suffix",
    "--partial-dir",
    "-T",
    "--temp-dir",
    "--compare-dest",
    "--copy-dest",
    "--link-dest",
    "--log-file",
    "--password-file",
    "--bwlimit",
    "--timeout",
    "--port",
    "--max-size",
    "--min-size",
    "--modify-window",
    "-B",
    "--block-size",
    "--rsync-path",
    "--out-format",
    "--log-file-format",
    "--usermap",
    "--groupmap",
}


def _rsync_operands(args):
    ops, i = [], 0
    while i < len(args):
        a = args[i]
        if a in RSYNC_VALUE_OPTS:
            i += 2
            continue
        if not a.startswith("-"):
            ops.append(a)
        i += 1
    return ops


FIND_DELETING = {
    "rm",
    "rmdir",
    "unlink",
    "shred",
    "mv",
    "truncate",
    "cp",
    "sed",
    "tee",
    "dd",
    "install",
    "perl",
    "ln",
    "link",
}  # -exec writers count too (round 4)


def _find_roots(args):
    return args[
        : next((i for i, a in enumerate(args) if a.startswith("-") or a in ("(", "!", "\\(", "\\!")), len(args))
    ] or ["."]


FIND_NEGATIONS = {"-not", "!", "-o", "-or", ","}


def _find_exec_commands(args):
    """[words] run by each -exec/-execdir/-ok/-okdir, wrappers stripped."""
    out = []
    for i, a in enumerate(args):
        if a in ("-exec", "-execdir", "-ok", "-okdir"):
            end = next((j for j in range(i + 1, len(args)) if args[j] in (";", "\\;", "+")), len(args))
            out.append(_strip_prefix(args[i + 1 : end]))
    return out


def _find_deletes(args):
    """True if this find deletes: -delete, or an -exec running a deleting command, a shell, eval or xargs."""
    return "-delete" in args or any(
        w and (Path(w[0]).name in FIND_DELETING | SHELLS | {"eval", "xargs"}) for w in _find_exec_commands(args)
    )


def _find_negated(args):
    """True if find's tests can't be read as a plain union of name/path tests: -not, !, `,`, or an -o branch without
    a name/path test (an -exec branch after -o, say)."""
    if {"-not", "!", "\\!", ","} & set(args):
        return True
    if not {"-o", "-or"} & set(args):
        return False
    branches, cur = [], []
    for a in args:
        if a in ("-o", "-or"):
            branches.append(cur)
            cur = []
        else:
            cur.append(a)
    branches.append(cur)
    names = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename"}
    return any(not names & set(b) for b in branches)


def _find_only_empty_dirs(args):
    """`find … -type d [-empty] -delete` with no -exec and no negation: -delete removes only empty directories."""
    pairs = list(zip(args, args[1:]))
    return ("-type", "d") in pairs and "-delete" in args and not _find_exec_commands(args) and not _find_negated(args)


def _find_name_filters(args):
    """[(test, pattern)] for -name/-iname/-path/-ipath/-wholename tests; more than FIND_TESTS block (0025 S16: both
    find checks match every test against every entry)."""
    tests = [
        (a, args[i + 1])
        for i, a in enumerate(args[:-1])
        if a in ("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename")
    ]
    if len(tests) > FIND_TESTS:
        raise errors.ScanBounded(" ".join(args)[:80], FIND_TESTS_LIMIT)
    return tests


GIT_FAILED = "a failed git lookup"


PATHSPEC_ENV = ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS")


def _git_env():
    """The environment of the guard's own git (0026 S20, review round 2 M-8 and LOW): objects are read as they are, not
    through replace refs (`GIT_NO_REPLACE_OBJECTS=1`), and the pathspec-reading variables are dropped, so the guard's
    `:(icase)` pathspecs are read as magic whatever the hook's environment holds."""
    env = {k: v for k, v in os.environ.items() if k not in PATHSPEC_ENV}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return env


def _git_bounded(root, *args, word="git", strict=False):
    """stdout of `git args` in root under the call's deadline (0025 R-1): the time left is git's timeout (10 s outside a
    call, as machine.git), and running out raises ScanBounded naming `word`. Any other failure is None, machine.git's
    meaning, unless `strict` (the `ls-files` lookups, 0025 S11): then a failure (an OSError such as E2BIG, a non-zero
    exit) raises ScanBounded too, and only a root that isn't a git work tree still reads as None, "nothing tracked"."""
    dl = _deadline()
    left = 10 if dl is None else dl - secret_scan._now()
    if left <= 0:
        raise errors.ScanBounded(word, secret_scan.TIME_LIMIT)
    try:
        r = subprocess.run([GIT, *args], cwd=root, capture_output=True, text=True, timeout=left, env=_git_env())
    except subprocess.TimeoutExpired:
        raise errors.ScanBounded(word, secret_scan.TIME_LIMIT) from None
    except OSError:
        r = None
    if r is not None and r.returncode == 0:
        return r.stdout.strip()
    if strict and _git_bounded(root, "rev-parse", "--is-inside-work-tree", word=word) == "true":
        raise errors.ScanBounded(word, GIT_FAILED)
    return None


def _protected_files_under(root, rel):
    """Existing protected files (protected-paths globs) and git-tracked protected or secret files under rel. Every
    listing is bounded (0025 R-1): a glob by the walker, its literal prefix by one tree walk (65,536 entries, no
    2,000-directory cut), git by the call's deadline."""
    prefix = "" if rel in ("", ".") else rel.rstrip("/").casefold() + "/"  # folded (0026 R-4)
    pglobs, sglobs = globs(root, "protected-paths"), globs(root, "secret-paths")
    found = set()
    for g, why in pglobs:
        if not (g.casefold().startswith(prefix) or not prefix):
            continue
        full = str(Path(root) / g)
        if not GLOB_CHARS.search(g):
            hits = [full] if os.path.lexists(full) else []
        else:
            hits = secret_scan._walk(full, secret_scan.LIST_ENTRIES, _deadline(), word=g)
            if "**" in g:  # glob(recursive=True): `**` also matches zero or more directories
                hits += secret_scan._walk(full.replace("**/", ""), secret_scan.LIST_ENTRIES, _deadline(), word=g)
        for f in hits:
            found.add(Path(f).relative_to(root).as_posix())
        lit = re.split(r"[*?\[]", g, maxsplit=1)[0].rsplit("/", 1)[0] if GLOB_CHARS.search(g) else ""
        base = Path(root) / lit
        flat = [(g, why), (g.replace("**/", ""), why)] if "**" in g else [(g, why)]
        if lit and base.is_dir():  # a bash-style * crosses /: walk the literal prefix
            for r, is_dir in secret_scan._tree(base, None, _deadline(), word=g):
                rel_f = f"{lit}/{r}"
                if glob_hit_ci(rel_f, flat) and (not is_dir or "**" in g):
                    found.add(rel_f)
        elif not lit and "**" in g:  # `**/x`: glob's `**` at any depth, from the root (0025 S11), as glob(recursive)
            for r, _is_dir in secret_scan._tree(Path(root), None, _deadline(), word=g, globbing=True):
                if glob_hit_ci(r, flat):
                    found.add(r)
    for f in filter(
        None,
        (
            _git_bounded(root, "ls-files", "-z", "--", ICASE + (rel or "."), word=rel or ".", strict=True) or ""
        ).split("\0"),
    ):
        if glob_hit_ci(f, pglobs) or (not _secret_template(f) and glob_hit_ci(f, sglobs)):
            found.add(f)
    return sorted(found)


def _find_hits_protected(args, cwd, root):
    """A filtered find that deletes: the first protected file under its roots that a name/path test would reach."""
    if not _find_deletes(args) or _find_negated(args):  # negated tests: delete_targets judges the tree
        return None
    tests = [(t, pat.lower() if t.startswith("-i") else pat, t.startswith("-i")) for t, pat in _find_name_filters(args)]
    for r in _find_roots(args):  # each -i* pattern lowered once, outside the file loop (0025 S16)
        rel = _rel(root, r, cwd)
        if rel is None:
            continue
        files = _protected_files_under(root, rel)
        dirs = {
            p
            for f in files
            for p in (Path(f).parents)
            if str(p) != "." and str(p).startswith(rel.rstrip("/")) or (rel in ("", ".") and str(p) != ".")
        }  # `-name .github -exec rm -rf`: the directories too
        for f in files + sorted(str(d) for d in dirs):
            secret_scan._check_time(_deadline(), f)  # per file (0025 S16)
            for t, pat, ci in tests:
                subject = f.rsplit("/", 1)[-1] if t in ("-name", "-iname") else f"./{f}"
                if _fnmatch(subject, pat, ci) or (t not in ("-name", "-iname") and _fnmatch(f, pat, ci)):
                    return f
    return None


def _via_links_all(target, cwd, links):
    """target as written, plus its rewrite through every destination of every symlink made earlier in the same
    command that it is under (`ln -s .github q && rm -rf q/x`). `links` maps a link to the set of every destination
    given to it in the command (chains resolved when it was made), so no later link can hide an earlier one: each
    candidate is judged (0026 S33, R8-1, R8-4)."""
    if not links:
        return [target]
    out = [target]
    t = os.path.normpath(str(Path(target) if Path(target).is_absolute() else Path(cwd) / target))
    trail = "/" if target.endswith("/") else ""
    for name, dests in links.items():
        if t == name or t.startswith(name + "/"):
            out += [dest + t[len(name) :] + trail for dest in sorted(dests)]
    return list(dict.fromkeys(out))


def _dir_rel(root, target, cwd):
    """(why, rel) for deleting `target`: `why` when it is the repo, a directory above it or above home; else `rel`,
    its path in the repo when it is a directory there (the only case `_contains_protected` lists), else None."""
    raw = Path(os.path.expanduser(str(target)))
    raw = raw if raw.is_absolute() else Path(cwd) / raw
    if not str(target).endswith("/") and raw.is_symlink():
        return None, None  # `rm link` removes the link, not what it points to
    p = Path(_realpath(str(raw)))
    real_root = Path(_realpath(str(root)))
    if p == real_root or p in real_root.parents:
        return f"'{target}' is the repository itself or a directory above it", None
    home = Path(_realpath(str(Path.home())))
    if p == home or p in home.parents:  # ~/.ssh, the global git config, the installed plugin
        return f"'{target}' is your home directory or a directory above it", None
    try:
        rel = p.relative_to(real_root).as_posix()
    except ValueError:
        return None, None
    return None, (rel if p.is_dir() else None)


SUBSTITUTED_LIMIT = f"{MAX_COMMAND_BYTES:,} bytes of substituted variables"
PATHSPEC_MAGIC_RE = re.compile(r"[*?\[]|^:")
LS_FILES_CHUNK = secret_scan.SCAN_ENTRIES  # one glob's expansion fits in one lookup (0025 S4)
ICASE = ":(icase)"  # git's case-insensitive pathspec magic, before every tracked-file lookup's path (0026 R-4)
LS_FILES_BYTES = 65536  # and its pathspecs in 64 KB, far under ARG_MAX (0025 S11: E2BIG was read as nothing tracked)


def _tracked_under(root, rels):
    """{rel: the tracked files under it, in casefolded order} for directory rels, from one `git ls-files` per 1,024 of
    them under the call's deadline (0025 R-1). A rel with pathspec magic is looked up alone, as before. Each rel is an
    `:(icase)` pathspec and owns the files whose folded name is under its folded name (0026 R-4)."""
    import bisect

    plain = sorted({r for r in rels if not PATHSPEC_MAGIC_RE.search(r)})
    out, chunks = {}, []
    for r in plain:  # at most 1,024 rels and 65,536 bytes of them per call, far under ARG_MAX (0025 S11)
        size = len(ICASE) + len(r.encode("utf-8", "surrogateescape")) + 1
        if not chunks or len(chunks[-1][0]) >= LS_FILES_CHUNK or chunks[-1][1] + size > LS_FILES_BYTES:
            chunks.append(([], 0))
        chunks[-1] = (chunks[-1][0] + [r], chunks[-1][1] + size)
    for chunk, _size in chunks:  # `:(icase)` (0026 R-4): `.GITHUB` holds the tracked `.github/…` files
        listing = _git_bounded(root, "ls-files", "-z", "--", *(ICASE + r for r in chunk), word=chunk[0], strict=True)
        files = sorted((f.casefold(), f) for f in (listing or "").split("\0") if f)  # attributed by the folded name
        keys = [k for k, _f in files]
        for r in chunk:
            folded = r.casefold()
            lo, hi = bisect.bisect_left(keys, folded + "/"), bisect.bisect_left(keys, folded + "0")  # "0" follows "/"
            out[r] = [f for _k, f in files[lo:hi]]
    for r in set(rels) - set(plain):
        found = _git_bounded(root, "ls-files", "-z", "--", ICASE + r, word=r, strict=True) or ""
        out[r] = [f for f in found.split("\0") if f]
    return out


def _contains_protected(root, target, cwd, tracked=None):
    """Why deleting the directory `target` is refused (G-FILE-05), else None: it is the repo, a directory above it or
    above home, or a directory with a protected-paths glob or a git-tracked protected or secret file under it.
    Untracked trees (node_modules, build output) are never walked; `rm link` (no trailing slash) is fine. `tracked`
    ({rel: files}, `_tracked_under`) holds the segment's one git lookup; a rel missing from it is looked up alone."""
    why, rel = _dir_rel(root, target, cwd)
    if why or rel is None:
        return why
    prefix = rel.rstrip("/").casefold() + "/"  # folded (0026 R-4): `.GitHub/` holds `.github/workflows/…`
    pglobs, sglobs = globs(root, "protected-paths"), globs(root, "secret-paths")
    hit = next((g for g, _ in pglobs if g.casefold().startswith(prefix)), None)
    if hit:
        return f"'{rel}' contains a protected path ({hit})"
    if tracked is not None and rel in tracked:
        files = tracked[rel]
    else:
        files = (_git_bounded(root, "ls-files", "-z", "--", ICASE + rel, word=rel, strict=True) or "").split("\0")
    for f in filter(None, files):
        if glob_hit_ci(f, pglobs):
            return f"'{rel}' contains the protected file '{f}'"
        if not _secret_template(f) and glob_hit_ci(f, sglobs):
            return f"'{rel}' contains the tracked secret '{f}'"
    return None


PLUMBING = {"update-index", "checkout-index", "read-tree", "hash-object"}  # 0026 R-1


def _short_flags(a, letter):
    """`a` is a short-option cluster (`-fa`, not `--all`) that holds `letter`."""
    return a.startswith("-") and not a.startswith("--") and letter in a[1:]


def _git_top(gcwd):
    """The work-tree top git finds from `gcwd`: the nearest directory, lexically upward, holding `.git` (a directory
    or a worktree's file); `gcwd` itself when there is none (0026 S18)."""
    d = Path(os.path.normpath(str(gcwd)))
    for c in (d, *d.parents):
        if (c / ".git").exists():
            return c
    return d


def _index_path(word, gcwd, top):
    """`word` as git reads a path argument: from git's directory `gcwd`, as a path relative to the work-tree top
    (lexical, as git's own prefixing is). A word starting with `~` or `$` is left as it is (0026 S18)."""
    if word.startswith(("~", "$")):
        return word
    full = os.path.normpath(os.path.join(str(gcwd), word))
    return os.path.relpath(full, str(top))


def _checkout_index_args(rest):
    """(prefix, names, whole, opaque) of a `checkout-index` command line."""
    prefix, names, whole, opaque, i = "", [], False, False, 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            names.extend(rest[i + 1 :])
            break
        if a in ("--prefix", "--stage") and i + 1 < len(rest):
            prefix = rest[i + 1] if a == "--prefix" else prefix
            i += 2
            continue
        if a.startswith("--prefix="):
            prefix = a.split("=", 1)[1]
        elif a == "--stdin":
            opaque = True
        elif a == "--all" or _short_flags(a, "a"):
            whole = True
        elif not a.startswith("-"):
            names.append(a)
        i += 1
    return prefix, names, whole, opaque


def _prefix_dir(prefix):
    """The directory an unnamed `checkout-index --prefix` write (`-a`, `--stdin`) lands in, relative to the work-tree
    top: the prefix up to its last `/` (`.` when it has none, `/` for a root-level one); None for no prefix, which
    writes inside the work tree. It is judged as `<dir>/*` (anything under it, with no glob expansion: secret
    material, a toolchain directory) and as the directory itself (home, or a directory above a toolchain one)
    (0026 S18, N-6)."""
    if not prefix:
        return None
    return (prefix[: prefix.rfind("/")] or "/") if "/" in prefix else "."


def _plumbing_targets(sub, rest, gcwd=".", top=None):
    """(paths, whole, opaque) a plumbing command stages or writes (0026 R-1): the paths it names, relative to the
    work-tree top `top` (or absolute) as git reads them (0026 S18): `update-index`/`hash-object` path arguments from
    git's directory `gcwd`, `--cacheinfo` paths from the top, and a `checkout-index` name from `gcwd` to its index
    path, written to `<prefix><index path>` from the top. `whole` when it writes any path of the index or tree
    (`checkout-index -a`, `read-tree -u`, `update-index -g`), `opaque` when it reads its paths from input
    (`--stdin`, `--index-info`, `--stdin-paths`). A read-only form (`--refresh`, `hash-object` without `-w`,
    `read-tree` without `-u`) names nothing."""
    top = gcwd if top is None else top
    paths, whole, opaque = [], False, False
    if sub == "read-tree":
        return [], any(a == "-u" or _short_flags(a, "u") for a in rest if a != "--"), False
    if sub == "hash-object":
        write, i = False, 0
        while i < len(rest):
            a = rest[i]
            if a in ("-t", "--path"):
                i += 2
                continue
            if a in ("--stdin", "--stdin-paths"):
                opaque = True
            elif a == "--":
                paths.extend(rest[i + 1 :])
                break
            elif a.startswith("-") and not a.startswith("--") and not a.startswith("-t"):
                write |= "w" in a[1:]
            elif not a.startswith("-"):
                paths.append(a)
            i += 1
        paths = [_index_path(w, gcwd, top) for w in paths]
        return (paths, False, opaque) if write else ([], False, False)
    if sub == "checkout-index":
        prefix, names, whole, opaque = _checkout_index_args(rest)
        return [prefix + _index_path(n, gcwd, top) for n in names], whole, opaque
    i = 0  # update-index: a path argument is read from git's directory, a `--cacheinfo` path from the top
    while i < len(rest):
        a = rest[i]
        if a == "--":
            paths.extend(_index_path(w, gcwd, top) for w in rest[i + 1 :])
            break
        if a == "--index-version":
            i += 2
            continue
        if a in ("--stdin", "--index-info"):
            opaque = True
        elif a in ("-g", "--again"):
            whole = True
        elif a == "--cacheinfo" or a.startswith("--cacheinfo="):
            value = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else "")
            if value.count(",") >= 2:  # <mode>,<sha>,<path>
                paths.append(value.split(",", 2)[2])
                i += 1 if "=" in a else 2
            else:  # the old form: <mode> <sha> <path>
                paths.extend(rest[i + 3 : i + 4])
                i += 4
            continue
        elif not a.startswith("-"):
            paths.append(_index_path(a, gcwd, top))
        i += 1
    return paths, whole, opaque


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


def _tree_write_problem(sub, rels, root, verb=None):
    """The block for a git command that writes or stages `rels` (repo-relative), else None: an artifact or engine
    file → G-ART-08, a protected path or a directory above one → G-FILE-03. The porcelain (`GIT_TREE_WRITERS`) keeps
    its messages (verb None); plumbing passes its own verb (0026 R-1)."""
    hit = next((r for r in rels if _aiops_protected(r)), None)
    if hit:
        return _block(
            "G-ART-08",
            f"`git {sub}` on '{hit}' would {verb or 'delete or rewrite'} an artifact outside the gate guard.",
            "edit artifacts with the Edit/Write tools; ask the human to remove one.",
        )
    pglobs = globs(root, "protected-paths")
    prot = next(
        (
            r
            for r in rels
            if glob_hit_ci(r, pglobs)
            or any(g.casefold().startswith(r.rstrip("/").casefold() + "/") for g, _ in pglobs)
        ),
        None,
    )  # a directory
    if prot:
        return _block(
            "G-FILE-03",
            f"`git {sub}` would {verb or 'rewrite'} '{prot}', a protected path.",
            "propose the change in chat; a human edits protected files.",
        )
    return None


# 0026 S28 (review round 4 R4-4): git path words the guard can't read as a path. The tokenizer drops quotes, so a
# word's glob may be the shell's (it expands to files that exist) or git's own pathspec glob (`*` crosses `/` and
# matches a leading dot): both are judged as git's, a superset of the shell's.
GLOB_STAR, GLOB_ANY = 0, 1  # tokens of a glob; any other token is a (casefolded) literal character
UNREAD_WORD_RE = re.compile(r"\$\{|\$\(|`|\$$")  # `${x:-…}`, a substitution, a word the tokenizer cut at `$(`
PATH_WORD_VALUE_OPTS = {"stash": {"-m", "--message"}, "restore": {"-s", "--source"}, "clean": {"-e", "--exclude"}}
ARTIFACT_PROBES = (".aiops", ".aiops/config.json", ".aiops/config/x", ".aiops/state/x", ".aiops/install-state.json") + tuple(
    f".aiops/0000-x/{a}" for a in ("intent.md", "spec.md", "plan.md", "review.md")
)
AIOPS_LISTING_ENTRIES = 4096  # the `.aiops` tree's names read as probes


def _glob_tokens(pattern):
    """A git glob's tokens, casefolded: `*` (runs of it one), `?`, a bracket expression read as any one character (a
    superset), a backslash escaping the next character, and literal characters."""
    p, out, i = pattern.casefold(), [], 0
    while i < len(p):
        c = p[i]
        if c == "\\" and i + 1 < len(p):
            out.append(p[i + 1])
            i += 2
            continue
        if c == "*":
            if not out or out[-1] != GLOB_STAR:
                out.append(GLOB_STAR)
        elif c == "?":
            out.append(GLOB_ANY)
        elif c == "[" and p.find("]", i + 2) > 0:
            out.append(GLOB_ANY)
            i = p.find("]", i + 2)
        else:
            out.append(c)
        i += 1
    return out


def _glob_states(tokens, text):
    """The token positions alive after the glob reads `text` (casefolded); `len(tokens)` among them is a full match."""

    def close(states):
        out, stack = set(states), list(states)
        while stack:
            k = stack.pop()
            if k < len(tokens) and tokens[k] == GLOB_STAR and k + 1 not in out:
                out.add(k + 1)
                stack.append(k + 1)
        return out

    states = close({0})
    for ch in text.casefold():
        nxt = set()
        for k in states:
            if k < len(tokens):
                t = tokens[k]
                if t == GLOB_STAR:
                    nxt.add(k)
                elif t == GLOB_ANY or t == ch:
                    nxt.add(k + 1)
        states = close(nxt)
        if not states:
            break
    return states


def _aiops_names(root):
    """The repo-relative names in the `.aiops` tree on disk, bounded (AIOPS_LISTING_ENTRIES, the call's deadline)."""
    out, stack = [], [Path(root) / ".aiops"]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            secret_scan._check_time(_deadline(), ".aiops")
            if len(out) >= AIOPS_LISTING_ENTRIES:
                raise errors.ScanBounded(".aiops", f"{AIOPS_LISTING_ENTRIES:,} .aiops entries")
            rel = os.path.relpath(e.path, root).replace(os.sep, "/")
            out.append(rel)
            if e.is_dir(follow_symlinks=False):
                stack.append(Path(e.path))
    return out


def _glob_reach(root, pattern):
    """A guarded path (an artifact, engine state or config, a protected path) the git glob `pattern` (repo-relative)
    could match, else None. A pattern that starts with a literal is read against each guarded tree's literal prefix
    (`.aiop?/…` reaches `.aiops`); every pattern is also matched against probe names (the `.aiops` tree on disk, an
    intent's artifact names, each protected glob with its wildcards filled) and against the tracked files git lists
    for it."""
    tokens = _glob_tokens(pattern)
    pglobs = globs(root, "protected-paths")
    if not tokens:
        return "the whole tree"
    if tokens[0] not in (GLOB_STAR, GLOB_ANY):
        for g in [".aiops"] + [re.split(r"[*?\[]", g, maxsplit=1)[0] for g, _ in pglobs]:
            if g and _glob_states(tokens, g):
                return g
    probes = list(ARTIFACT_PROBES) + [re.sub(r"[*?]", "x", re.sub(r"\[[^\]]*\]", "x", g)) for g, _ in pglobs]
    for probe in probes + _aiops_names(root):
        secret_scan._check_time(_deadline(), pattern)
        if len(tokens) in _glob_states(tokens, probe):
            return probe
    listing = _git_bounded(root, "ls-files", "-z", "--", ":(top,icase)" + pattern, word=pattern, strict=True)
    for f in filter(None, (listing or "").split("\0")):
        if _aiops_protected(f) or glob_hit_ci(f, pglobs):
            return f
    return None


def _pathspec_magic(word):
    """(from the top, an exclusion, the pattern) of a git pathspec: `:/x`, `:!x`, `:(top,glob)x`; magic makes git
    read the pattern as a glob (or a literal), which the guard reads as a glob either way."""
    if not word.startswith(":"):
        return False, False, word
    if word.startswith(":("):
        end = word.find(")")
        if end < 0:
            return True, False, word[2:]
        magic = {m.split(":", 1)[0].strip() for m in word[2:end].split(",")}
        return "top" in magic, "exclude" in magic, word[end + 1 :]
    i, top, excl = 1, False, False
    while i < len(word) and word[i] in "/!^":
        top, excl = top or word[i] == "/", excl or word[i] in "!^"
        i += 1
    return top, excl, word[i + 1 :] if word[i : i + 1] == ":" else word[i:]


GIT_READS = {  # subcommands that write neither the tree, the index nor a ref (`-C $(…)` keeps today's decision)
    "status", "log", "diff", "show", "rev-parse", "ls-files", "ls-tree", "cat-file", "describe", "shortlog", "blame",
    "grep", "rev-list", "name-rev", "for-each-ref", "show-ref", "merge-base", "help", "version",
}  # fmt: skip


def _git_dir_unread(args):
    """The `-C`, `--work-tree` or `--git-dir` value (before the subcommand) the guard can't read as a directory: a
    substitution or `${…}` (0026 S28, R4-4), else None."""
    i = 0
    while i < len(args):
        a, value = args[i], None
        if a in ("-C", "--work-tree", "--git-dir") and i + 1 < len(args):
            value, i = args[i + 1], i + 2
        elif a.startswith(("--work-tree=", "--git-dir=")):
            value, i = a.split("=", 1)[1], i + 1
        elif a in ("-c", "--config-env"):
            i += 2
            continue
        elif a.startswith("-"):
            i += 1
            continue
        else:
            return None
        if UNREAD_WORD_RE.search(value):
            return value
    return None


def _unexpanded_problem(sub, words, root, verb=None, links=None):
    """The block for a git command that writes the tree or the index (0026 S28, R4-4) when one of its path words
    `words` ([(word, the directory git reads it from)]) can't be read as a path: `${…}` or a substitution, or a brace
    list, glob or pathspec magic that could reach a guarded path. A brace list is expanded as bash does; each
    literal alternative is judged as a named path, each glob by `_glob_reach`; each alternative also through every
    destination of a link made in the command (`links`; `--prefix={r,q}/` after `ln -s .aiops q`, 0026 S35). Else
    None."""
    for word, base in words:
        if UNREAD_WORD_RE.search(word):
            return _block(
                "G-ART-08",
                f"`git {sub}` names '{word[:80]}', a path the guard can't expand (a variable's default or a "
                "substitution), so it could stage or write `.aiops/` or a protected path.",
                "name the path literally.",
            )
        top, excl, pattern = _pathspec_magic(word)
        if excl or not (pattern != word or BRACE_RE.search(word) or GLOB_CHARS.search(word)):
            continue
        alts = _braces(pattern, deadline=_deadline(), name=word)
        for alt in [v for a in alts for v in _via_links_all(a, root if top else base, links or {})]:
            rel = _rel(root, alt, root if top else base)
            if rel is None:
                continue
            if pattern == word and not GLOB_CHARS.search(alt):  # a literal alternative of a brace list
                msg = _tree_write_problem(sub, [rel], root, verb)
                if msg:
                    return msg
                continue
            hit = _glob_reach(root, "" if rel == "." else rel)
            if hit:
                return _block(
                    "G-ART-08",
                    f"`git {sub}` names '{word[:80]}', a path the guard can't expand, and git could match "
                    f"'{hit}' with it (an artifact, engine state or a protected path).",
                    "name the path literally (outside .aiops/ and protected paths).",
                )
    return None


DEVICE_RE = re.compile(r"/dev/(?:null|stdout|stderr|stdin|tty|fd/[0-9]+)")


def _device(p):
    """A standard device path, compared as written: `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/stdin`,
    `/dev/tty`, `/dev/fd/N`. Any other `/dev/…` word (`/dev/..$HOME/bin`, `/dev/shm/x`) is judged as a path
    (0026 S38, R13-3)."""
    return bool(DEVICE_RE.fullmatch(p))


FD_DEVICE_RE = re.compile(r"/dev/(?:stdout|stderr|stdin|fd/[0-9]+)")


def _dev_proc_target(t, cwd):
    """How a write target reaches a descriptor or /proc (0026 S40, R15-1), read as written: joined to the tracked cwd
    when relative, repeated slashes collapsed, `.` and `..` folded one component at a time, no file system call.
    None: it never passes through `/dev/fd`, `/dev/std…` or `/proc` (judged as any target). "fd": it is exactly
    `/dev/stdin`, `/dev/stdout`, `/dev/stderr` or `/dev/fd/<digits>` as written (S39's rule). "refuse": any other
    form that passes through one of them at any step (`/dev//stdin`, relative `fd/3` after `cd /dev`, `/dev/fd/$fd`,
    `/dev/fd/3/../x`, `/proc/self/cwd/x`): what it reaches depends on the shell's descriptors or process."""
    full = t if t.startswith("/") else f"{cwd}/{t}"
    stack, hit = [], False
    for part in re.sub(r"/+", "/", full).split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            stack = stack[:-1]
            continue
        stack.append(part)
        if stack[0] == "proc" or (
            stack[0] == "dev" and len(stack) > 1 and (stack[1] == "fd" or stack[1].startswith("std"))
        ):
            hit = True
    if not hit:
        return None
    return "fd" if FD_DEVICE_RE.fullmatch(t) else "refuse"


def _opens_fd_from_file(cmd):
    """The command text opens a descriptor from a file: a `<` or `<>` token in any reading (`< f`, `3< f`, `exec 3< f`,
    `3<> f`); not a heredoc, a here-string `<<<`, a duplication `<&` or a process substitution `<(`. Every such token
    counts, in `[[ ]]`, `(( ))` and comments too: S40's filter hid real ones (0026 S39, S41: R14-1, R16-1)."""
    return any(t in ("<", "<>") for t in tokenize(cmd))


def _exact_operand(o):
    """The operand names a file itself, as written: no trailing `/`, no `.` or `..` component but a leading `./`
    (`q`, `./q`, `d/q`; not `q/`, `q/.`, `q/../q`), so the kernel can't follow a link inside it (0026 S38, R13-2)."""
    parts = o.split("/")
    if parts[:1] == ["."]:
        parts = parts[1:]
    return bool(parts) and parts[-1] != "" and not any(x in (".", "..") for x in parts)


def _sed_inplace(name, args):
    """`sed`/`gsed` edit in place: `-i` in a short cluster, or `--in-place` or a prefix of it of 3 characters or
    more (`--i`, `--in`, `--in-pl=.bak`; GNU takes any unique prefix). 0026 S38 (R13-8)."""
    return name in ("sed", "gsed") and any(
        re.match(r"^-[a-zA-Z]*i", a) or (len(a.split("=", 1)[0]) >= 3 and "--in-place".startswith(a.split("=", 1)[0]))
        for a in args
    )


def _ln_symbolic(args):
    """`ln` makes a symbolic link: `-s` in a short cluster, or `--symbolic` or a prefix of it of 4 characters or more
    (`--sy`, `--sym`, …; GNU accepts any unique prefix). 0026 S37 (R12-7)."""
    return any(re.match(r"^-[a-zA-Z]*s", a) or (len(a) >= 4 and "--symbolic".startswith(a)) for a in args)


def _segment_write(words, redirs, cwd, git_dirs=()):
    """The first thing a segment writes, as the guard reads it, for the symlink-command rule (0026 S37): a redirect
    (not to a standard device), a `GIT_WORK_TREE=`/`GIT_DIR=` directory (`git_dirs`, 0026 S38), a write or delete
    target, an extract directory (`tar -x`, `unzip`), or an in-place editor run (`sed -i`, `sed --in`, `perl -i`,
    `awk -i inplace`), whether its file exists or not. Else None."""
    for r in list(redirs) + list(git_dirs):
        if not _device(r):
            return r
    if not words:
        return None
    name, args = Path(words[0]).name, words[1:]
    for w in write_targets(words, cwd) + delete_targets(words) + _extract_dirs(name, args):
        if not _device(w):
            return w
    if name == "unzip" and not any(a in ("-l", "-t", "-v", "-Z", "-p", "-z") for a in args):
        return " ".join(words)[:80]
    if (
        _sed_inplace(name, args)
        or (name == "perl" and any(re.match(r"^-[anlpswtTuU0]*i", a) for a in args))
        or (name in ("awk", "gawk") and (_awk_inplace(args) or any(_awk_inplace_value(a) for a in args)))
    ):  # any `inplace` argument, as at ddb4f6a, for the symlink rule (0026 S40, R15-2)
        return " ".join(words)[:80]
    return None


def _judge_targets(targets, words, cwd, root, gates, locked, reason, st, made=None):
    """The block for a segment's write targets (already expanded and taken through the link map), else None: the
    safety checks in every repo, then `.git/`, `.aiops/`, protected, secret and lock checks where the gates run.
    Shared by every segment and, since 0026 S37 (R12-6), by the redirects of `cd`/`pushd`/`popd` and of a
    nested-command segment."""
    for t in targets:
        secret_scan._check_time(_deadline(), t)  # per target, after its walk (0025 S10)
        how = _dev_proc_target(t, cwd)  # before any resolving: not in the guard's own process (0026 S40, R15-1)
        if how == "refuse":  # in every repo
            return _block(
                "G-FAIL-05",
                f"'{t[:80]}' is reached through the shell's descriptors or /proc, so what it writes can't be told.",
                "write to the file by its name.",
            )
        if how == "fd" and made is not None and made.get("fd_dev") is None:
            made["fd_dev"] = t  # judged at the top level against a descriptor opened from a file (0026 S39)
        if _device(t):  # a standard device only, as written (0026 S38, R13-3)
            continue
        msg, rel = _write_safety_problem(t, words, cwd, root, gates)
        if msg:
            return msg
        if rel is None or not gates:  # outside the repo, or an uninitialized repo: the safety checks are all
            continue
        if _in_git_dir(rel):
            return _block(
                "G-TOOL-03",
                f"shell writes to '{rel}' (git config, hooks) can hijack signing.",
                "use git commands; ask the human for config or hook changes.",
            )
        if _aiops_protected(rel):
            return _block(
                "G-ART-05",
                f"shell writes to '{rel}' bypass the gate guard.",
                "edit artifacts with the Edit/Write tools; engine state changes go through `sdlc`.",
            )
        prot_hit = glob_hit_ci(rel, globs(root, "protected-paths"))
        hit = prot_hit or (not _secret_template(rel) and glob_hit_ci(rel, globs(root, "secret-paths")))
        if prot_hit:
            return _block(
                "G-FILE-01",
                f"'{rel}' is protected ({hit[1] or hit[0]}); shell writes count too.",
                "propose the change in chat; a human edits protected files.",
            )
        if hit:
            return _block(
                "G-SEC-02",
                f"'{rel}' is secret material ({hit[1] or hit[0]}); shell writes count too.",
                "use .env.example for names; ask the human to change real secrets.",
            )
        if locked and _code_paths(root, [rel]):
            return _block("G-LOCK-02", f"`{' '.join(words)[:80]}` writes '{rel}': {reason}.", lock_procedure(st))
    return None


def _check_command(cmd, cwd, root, locked, reason, st, on_main, depth, gates=True, links=None, made=None):
    """The first block for cmd, else None. gates=False (a repo without .aiops/) runs only the safety checks: writes
    into the installed plugin, writes outside the repo to secrets or the approval toolchain, `git config --global`
    of signing keys, and nesting. `links` is the same-command link map, shared with every nested reading so it
    sees the outer links and adds its own (0026 S35, R10-2); a new reading (`RESET`) starts it afresh. `made` records
    whether the command makes a symlink, its one `ln -s` invocation and link names, and the first other write the
    guard reads; shared with every nested reading and never reset, a symlink plus a write is refused at the top
    level when nothing else blocks (0026 S37)."""
    assigned = {}
    dirstack, written, refs_moved, sticky_config_env, opaque = [], set(), False, False, False
    links = {} if links is None else links
    made = {"symlink": False, "ln": None, "names": set(), "writes": None} if made is None else made
    made.setdefault("fd_in", False)
    made.setdefault("fd_dev", None)

    def note(what):  # the first write the guard reads, for the symlink-command rule (0026 S37)
        if what is not None and made["writes"] is None:
            made["writes"] = what

    tar_env, seen_segment, head_moved, refs_deleted = False, False, False, False
    replace_env = False  # GIT_REPLACE_REF_BASE, in this segment or an earlier one (0026 S20)
    config_vars = ""  # the first GIT_CONFIG_* variable set, in this segment or an earlier one (0026 S27)
    start_cwd = cwd
    tokens = tokenize(PWD_RE.sub(lambda _m: shlex.quote(str(cwd)), cmd))
    made["fd_in"] = made["fd_in"] or _opens_fd_from_file(cmd)  # in any reading (0026 S39, S40)
    exported_git = []  # GIT_WORK_TREE=/GIT_DIR= exported in an earlier segment (0026 S39, R14-2)
    for flat in flatten_substitutions(tokens):  # <(…), >(…): their commands as commands, an extra reading
        if depth >= 3:  # (0027 S2, R13-5)
            return _block("G-BASH-01", "nested shells are too deep to inspect.", "run the command directly.")
        msg = _check_command(
            join_tokens(flat), cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made
        )
        if msg:
            return msg
    for words, redirs in scoped_segments(tokens):
        refs_moved |= head_moved  # a switch, checkout or reset in an earlier segment moved HEAD (0026 S2)
        head_moved = False  # set again only by a segment that moves one (0026 S15)
        if redirs is None:  # subshell scopes are not applied: cd and assignments persist, as on main (a `)`
            if words == RESET:  # bash keeps inside a word fooled every scoped reading; 0005 review round 9).
                cwd, dirstack, assigned, links = start_cwd, [], {}, {}  # A new reading starts afresh: state that
            continue  # weakens a check is reset, state that only adds blocks persists
        if seen_segment:  # every later segment (0025 S16); the first comes straight after the regex pass, whose
            secret_scan._check_time(_deadline(), " ".join(words)[:80] or "cd")  # residual cost isn't a chain's
        seen_segment = True
        config_env = sticky_config_env or any(GIT_CONFIG_ENV_RE.match(w) for w in words)
        total = 0  # `d=$d$d` doubles a word per segment (0025 S10): a segment's words stay within the command cap,

        def substituted(w):  # counted in bytes as each is built (0025 S14), so `rm $b $b …` stops at the first
            nonlocal total
            if "$" not in w:
                out = w
            else:
                out = VAR_RE.sub(lambda m: assigned.get(m[1] or m[2], m[0]), w)
                call = _SUBSTITUTED.get()  # across segments and nested readings too (0025 S16)
                if call is not None and len(out) > len(w):
                    call[0] += len(out.encode("utf-8", "surrogatepass")) - len(w.encode("utf-8", "surrogatepass"))
                    if call[0] > SUBSTITUTED_CALL_BYTES:
                        raise errors.ScanBounded(out[:80], SUBSTITUTED_CALL_LIMIT)
            total += len(out.encode("utf-8", "surrogatepass"))
            if total > MAX_COMMAND_BYTES:
                raise errors.ScanBounded(out[:80], SUBSTITUTED_LIMIT)
            return out

        words, redirs = ([substituted(w) for w in ws] for ws in (words, redirs))
        extra_targets, git_dirs, prior_written = [], [], set(written)  # only earlier segments count for time of check
        seg_tar_env = any(w.startswith("TAR_OPTIONS=") for w in words)
        replace_env |= any(w.startswith("GIT_REPLACE_REF_BASE=") for w in words)
        config_vars = config_vars or next((m[1] for m in map(GIT_CONFIG_VARS_RE.match, words) if m), "")
        for w in words:  # GIT_EDITOR=… git commit: the variable runs a command
            m = re.match(
                r"^(GIT_EDITOR|GIT_SEQUENCE_EDITOR|GIT_PAGER|GIT_SSH_COMMAND|GIT_EXTERNAL_DIFF|GIT_ASKPASS|"
                r"SSH_ASKPASS|GIT_SSH|GIT_PROXY_COMMAND|EDITOR|VISUAL|PAGER)=(.+)$",
                w,
            )
            if m:
                msg = _check_command(m.group(2), cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made)
                if msg:
                    return msg
            if w.startswith("GIT_WORK_TREE="):
                extra_targets.append(w.split("=", 1)[1] + "/")
            if w.startswith(("GIT_WORK_TREE=", "GIT_DIR=")):
                git_dirs.append(w.split("=", 1)[1])  # writes, for the symlink-command rule (0026 S38, R13-1)
        # 0027 S3, S6: the assignments of the command's prefix, wrappers included (`env`, `nice`; R1-2), and only
        # those (R1-4): GIT_INDEX_FILE= is where git writes its index (R14-4), from the repo top too when relative,
        # as git resolves it (R1-3); GIT_DIR= a written directory, as an exported one is since 0026 S39
        prefix_env = [w for w in words[: len(words) - len(_strip_prefix(words))] if ASSIGN_RE.match(w)]
        for w in prefix_env:
            name, value = w.split("=", 1)
            if name == "GIT_INDEX_FILE":
                extra_targets.append(value)
                if not value.startswith(("/", "~", "$")):
                    extra_targets.append(os.path.join(str(root), value))
            elif name == "GIT_DIR":
                extra_targets.append(value + "/")
        bare = [w for w in (words[1:] if words[:1] and words[0] in DECLARERS else words) if not w.startswith("-")]
        if bare and not redirs and all(ASSIGN_RE.match(w) for w in bare):  # `d=.aiops; rm -rf $d`
            assigned.update(w.split("=", 1) for w in bare)
            tar_env |= any(w.startswith("TAR_OPTIONS=") for w in bare)
            sticky_config_env |= any(GIT_CONFIG_ENV_RE.match(w) for w in bare)  # `export GIT_CONFIG=…; git config`
            if words[0] == "export" or (
                words[0] in ("declare", "typeset") and any(re.match(r"^-[a-zA-Z]*x", w) for w in words[1:])
            ):
                exported_git += [w.split("=", 1)[1] for w in bare if w.startswith(("GIT_WORK_TREE=", "GIT_DIR="))]
            continue
        prefix_trees = list(dict.fromkeys(w.split("=", 1)[1] for w in prefix_env if w.startswith("GIT_WORK_TREE=")))
        words = _strip_prefix(words)
        if prefix_trees and words and Path(words[0]).name == "git":  # pathspecs under the work tree given: also
            if depth >= 3:  # read as `git -C <dir> …`, an extra reading (0027 S3, R13-7)
                return _block("G-BASH-01", "nested shells are too deep to inspect.", "run the command directly.")
            for tree in prefix_trees:
                msg = _check_command(
                    join_tokens(["git", "-C", tree] + words[1:]),
                    cwd,
                    root,
                    locked,
                    reason,
                    st,
                    on_main,
                    depth + 1,
                    gates,
                    links=links,
                    made=made,
                )
                if msg:
                    return msg
        if exported_git and words and Path(words[0]).name == "git":  # as if they were its prefix (0026 S39)
            git_dirs += exported_git
            extra_targets += [v + "/" for v in exported_git]
        if not (words and Path(words[0]).name == "ln" and _ln_symbolic(words[1:])):  # the ln itself: below
            rm_link = (  # `rm q`/`unlink q`: only exact link names as written, not recursive, no redirect (0026 S37,
                bool(words)  # S38)
                and not git_dirs
                and Path(words[0]).name in ("rm", "unlink")
                and not any(not _device(r) for r in redirs)
                and not any(a in ("-r", "-R", "--recursive") or re.match(r"^-[a-zA-Z]*[rR]", a) for a in words[1:])
                and bool(delete_targets(words))
                and all(
                    _exact_operand(o) and os.path.normpath(str(cwd / o)) in made["names"]
                    for o in delete_targets(words)
                )
            )
            if not rm_link:
                note(_segment_write(words, redirs, cwd, git_dirs))
        if words and words[0] in ("cd", "pushd", "popd") and redirs:  # judged in the old directory (0026 S37, R12-6)
            msg = _judge_targets(
                [e for t in redirs for v in _via_links_all(t, cwd, links) for e in _expand(v, cwd)],
                words,
                cwd,
                root,
                gates,
                locked,
                reason,
                st,
                made,
            )
            if msg:
                return msg
        if words and words[0] in ("cd", "pushd"):
            dest = next((a for a in words[1:] if not a.startswith("-")), "~")
            if len(os.fsencode(str(cwd))) + 1 + len(os.fsencode(dest)) >= PATH_BYTES:  # before the join (0025 S16)
                raise errors.ScanBounded(dest[:80], PATH_LIMIT)
            if words[0] == "pushd":
                dirstack.append(cwd)
            cwd = Path(dest).expanduser() if Path(dest).expanduser().is_absolute() else cwd / dest
            continue
        if words and words[0] == "popd":
            cwd = dirstack.pop() if dirstack else cwd
            continue
        pending_links = {}
        if words and Path(words[0]).name == "ln" and _ln_symbolic(words[1:]):
            pairs = []
            for tdir in (_target_directory(words[1:], "ln"), _main_target_directory(words[1:])):  # 0026 S32: both
                lops = [a for a in words[1:] if not a.startswith("-") and a not in tdir]
                pairs += (
                    [(src, os.path.join(tdir[0], Path(src).name)) for src in lops]
                    if tdir
                    else ([(lops[0], lops[-1] if len(lops) > 1 else Path(lops[0]).name)] if lops else [])
                )
            pairs = list(dict.fromkeys(pairs))
            relative = any(  # -r/--relative: a relative source is read from the current directory (0026 S35, R10-3)
                re.match(r"^-[a-zA-Z]*r", a) or (len(a) > 2 and "--relative".startswith(a)) for a in words[1:]
            )
            direct = {}
            for src, name in pairs:  # registered after this segment's own write checks
                link = os.path.normpath(str(cwd / name))
                src = os.path.expanduser(src)
                dests = (
                    [src]
                    if os.path.isabs(src)
                    else [os.path.join(os.path.dirname(link), src)]  # relative to the link
                    + ([os.path.join(str(cwd), src)] if relative else [])  # both: the reading only adds
                )
                direct.setdefault(link, set()).add(os.path.normpath(dests[0]))
                for dest in dests:
                    for d in _via_links_all(os.path.normpath(dest), cwd, links):  # chains: every candidate
                        pending_links.setdefault(link, set()).add(d.rstrip("/"))
            made["symlink"] = True  # 0026 S37: the command's one `ln -s` invocation, by its words
            relink = not (_target_directory(words[1:], "ln") or _main_target_directory(words[1:])) and any(
                a in ("--no-dereference", "--no-target-directory") or re.match(r"^-[a-zA-Z]*[nT]", a) for a in words[1:]
            )
            if made["ln"] in (None, tuple(words)):
                made["ln"] = tuple(words)
                made["names"] |= set(direct)
            elif not (  # `ln -sfn x q` remakes q: not a write; the name as written only (0026 S38, R13-2)
                relink
                and direct
                and set(direct) <= made["names"]
                and all(_exact_operand(a) for a in [a for a in words[1:] if not a.startswith("-")][-1:])
            ):
                note(next(iter(sorted(direct)), "ln"))
            note(next((r for r in redirs if not _device(r)), None))
            note(git_dirs[0] if git_dirs else None)
            two = next((k for k, v in direct.items() if len(v) > 1), None)
            if two:  # 0026 S33 (R8-1, R8-4): `ln` itself refuses the second link ("will not overwrite just-created")
                return _block(
                    "G-FAIL-05",
                    f"`{' '.join(words)[:80]}`: this `ln` names two destinations for one link name "
                    f"('{_rel(root, two, cwd) or two}'), so what a later path reaches can't be told.",
                    "make one link per `ln` call, with an explicit link name.",
                )
        if words and Path(words[0]).name == "git":  # a ref moved here makes a later merge's check stale
            gsub, grest, _g = _git_sub(words[1:], cwd)
            inspected = gsub in ("merge", "rebase", "cherry-pick", "pull") or (
                gsub == "stash" and grest[:1] in (["pop"], ["apply"], ["branch"])
            )
            inspected |= gsub in HEAD_MOVERS  # judged on their own, then a moved ref for later segments (0026 S2)
            head_moved = gsub in HEAD_MOVERS  # until the inspection below finds no move (0026 S15)
            if not inspected and _deletes_branches(gsub, grest, root):
                refs_deleted = True  # `git branch -D old`: a main ref still resolves as it did (0026 S15)
            elif not inspected:  # any git command outside the read-only set may move a ref a later merge relies on
                refs_moved |= (
                    gsub not in GIT_READONLY_SUBS
                    or (gsub == "fetch" and any(":" in a for a in grest))
                    or any(
                        re.match(r"^remote\.[^=]+\.fetch=", words[i + 1]) for i, a in enumerate(words[:-1]) if a == "-c"
                    )
                )
            for i, a in enumerate(words[:-1]):  # -c core.editor/pager/sequence.editor=…: run as a command
                m = GIT_RUNS_RE.match(words[i + 1]) if a == "-c" else None
                if m:
                    msg = _check_command(
                        m.group("cmd").lstrip("!"), cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made
                    )
                    if msg:
                        return msg
            run = (
                grest[1:]
                if gsub == "bisect" and grest[:1] == ["run"]
                else [w for w in grest[grest.index("foreach") + 1 :] if not w.startswith("-")]
                if gsub == "submodule" and "foreach" in grest
                else None
            )
            if run:  # foreach runs inside each submodule: judge it one level down
                msg = _check_command(
                    " ".join(run) if gsub == "submodule" else shlex.join(run),
                    Path(cwd) / "_submodule_" if gsub == "submodule" else cwd,
                    root,
                    locked,
                    reason,
                    st,
                    on_main,
                    depth + 1,
                    gates,
                    links=links,
                    made=made,
                )
                if msg:
                    return msg
                opaque = True
            for i, a in enumerate(words[:-1]):  # git -c alias.x='!cmd' x: the alias runs a shell command
                if a == "-c" and re.match(r"^alias\.[^=]+=!", words[i + 1]):
                    msg = _check_command(
                        words[i + 1].split("=!", 1)[1], cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made
                    )
                    if msg:
                        return msg
                m = re.match(r"^alias\.([^=]+)=(.+)$", words[i + 1]) if a == "-c" else None
                if m and m[1].lower() == gsub.lower() and not m[2].startswith("!"):  # -c alias.x=update-index x …:
                    msg = _check_command(  # judged as the git command it expands to, one level down (0026 R-1)
                        f"git {m[2]} {shlex.join(grest)}", _g, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made
                    )
                    if msg:
                        return msg
            if gsub == "rebase":
                for i, a in enumerate(grest):  # rebase --exec / -x '<cmd>' / -x<cmd> runs a shell command
                    script = (
                        grest[i + 1]
                        if a in ("-x", "--exec") and i + 1 < len(grest)
                        else a.split("=", 1)[1]
                        if a.startswith("--exec=")
                        else a[2:]
                        if a.startswith("-x") and len(a) > 2
                        else None
                    )
                    if script:
                        msg = _check_command(script, cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made)
                        if msg:
                            return msg
        if words and Path(words[0]).name == "find":  # -exec <shell or wrapper> …: check what it runs
            for ew in _find_exec_commands(words[1:]):
                inner_find = _nested_command(ew)
                if inner_find is None and ew:  # any other command, judged as run on its own (0027 S1, R13-4)
                    if depth >= 3:
                        return _block("G-BASH-01", "nested shells are too deep to inspect.", "run the command directly.")
                    inner_find = shlex.join(ew)
                if inner_find:
                    msg = _check_command(inner_find, cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made)
                    if msg:
                        return msg
        inner = _nested_command(words)
        if inner is not None:
            if depth >= 3:
                return _block("G-BASH-01", "nested shells are too deep to inspect.", "run the command directly.")
            msg = _judge_targets(  # the segment's own redirects (`sh -c '…' > f`), before the `continue` (0026 S37)
                [e for t in redirs for v in _via_links_all(t, cwd, links) for e in _expand(v, cwd)],
                words,
                cwd,
                root,
                gates,
                locked,
                reason,
                st,
                made,
            )
            if msg:
                return msg
            msg = _check_command(inner, cwd, root, locked, reason, st, on_main, depth + 1, gates, links=links, made=made)
            if msg:
                return msg
            opaque = True  # what it wrote isn't tracked: later reads can't trust it
            continue
        if gates and words and Path(words[0]).name == "find":
            hit = _find_hits_protected(words[1:], cwd, root)
            if hit:
                return _block(
                    "G-FILE-05",
                    f"`{' '.join(words)[:80]}` would delete the protected file '{hit}'.",
                    "narrow the find so it skips protected paths; a human removes protected files.",
                )
        if gates:
            judged = []
            for t in (
                e for t in delete_targets(words) for v in _via_links_all(t, cwd, links) for e in _expand(v, cwd)
            ):
                secret_scan._check_time(_deadline(), t)  # per target, after its walk (0025 S10)
                rel = _rel(root, t, cwd)
                if rel is not None and (_aiops_protected(rel) or _in_git_dir(rel)):
                    continue  # the .aiops / .git rules below name it more precisely
                judged.append(t)
            dir_rels = []
            for t in judged:  # the deadline per target here too (0025 S14)
                secret_scan._check_time(_deadline(), t)
                r = _dir_rel(root, t, cwd)[1]
                if r is not None:
                    dir_rels.append(r)
            tracked = _tracked_under(root, dir_rels) if len(dir_rels) > 1 else None  # one lookup per segment
            for t in judged:
                secret_scan._check_time(_deadline(), t)
                hit = _contains_protected(root, t, cwd, tracked)
                if hit and words[0] == "find" and _find_negated(words[1:]):
                    return _block(
                        "G-FILE-05",
                        f"`{' '.join(words)[:80]}`: a negated or alternative find test can't be "
                        f"judged, so the whole tree counts, and {hit}.",
                        "name the files, or use only positive -name/-path tests.",
                    )
                if hit:
                    return _block(
                        "G-FILE-05",
                        f"`{' '.join(words)[:80]}` deletes, moves or hard-links {hit}.",
                        "name the paths you mean, outside .aiops/, .git/ and protected paths; a human "
                        "removes protected files.",
                    )
        targets = [
            e
            for t in redirs + write_targets(words, cwd) + extra_targets
            for v in _via_links_all(t, cwd, links)
            for e in _expand(v, cwd)
        ]
        if gates and words and Path(words[0]).name == "find" and _find_hits_aiops(words[1:], cwd, root):
            return _block(
                "G-ART-04",
                "this `find` would delete or rewrite part of the .aiops tree.",
                "narrow it (e.g. `-not -path './.aiops/*'`), or ask the human to remove artifacts.",
            )
        if words:
            targets += [
                v for d in _extract_dirs(Path(words[0]).name, words[1:]) for v in _via_links_all(d, cwd, links)
            ]
        msg = _judge_targets(targets, words, cwd, root, gates, locked, reason, st, made)
        if msg:
            return msg
        written |= {os.path.normpath(str(t if Path(t).is_absolute() else Path(cwd) / t)) for t in targets}
        written |= set(pending_links)
        for k, v in pending_links.items():  # after this segment's own checks (review round 3); merged, never
            links.setdefault(k, set()).update(v)  # replaced, so a later link can't hide an earlier one (0026 S33)
        if words and Path(words[0]).name not in SAFE_READ_COMMANDS | {"git", "tar", "unzip"}:
            opaque = True  # an arbitrary command may have rewritten an archive or a ref
        if not words:
            continue
        name, args = Path(words[0]).name, words[1:]
        if name == "tar" and (tar_env or seg_tar_env) and _extract_dirs(name, args):
            return _block(
                "G-FILE-06" if gates else "G-TOOL-04",
                "TAR_OPTIONS changes how tar extracts, so the archive can't be inspected.",
                "unset TAR_OPTIONS and pass the options on the command line.",
            )
        if name == "tar":  # `-P` writes where its members say, in every repo (0026 S28, R4-4)
            why, abs_targets = _tar_absolute_members(args, cwd, links, prior_written, opaque)
            if why:
                return _block(
                    "G-FILE-06" if gates else "G-TOOL-04",
                    f"{why}.",
                    "extract without `-P` (tar then drops leading `/` and `..`), into a directory of your own.",
                )
            for t in abs_targets:
                secret_scan._check_time(_deadline(), t)
                msg = _write_safety_problem(t, words, cwd, root, gates)[0]
                if msg:
                    return msg
        if gates and name in ("tar", "unzip"):
            why = _incoming_archive(name, args, cwd, root, links, prior_written, opaque)
            if why:
                return _block(
                    "G-FILE-06",
                    f"{why}.",
                    "extract outside the repo and copy what you need, or ask the human to change human-owned config.",
                )
        if name == "git":  # `checkout-index --prefix` writes where its prefix says, in every repo (0026 S13, H-3)
            sub, rest, gcwd = _git_sub(args, cwd)
            if sub == "checkout-index":  # written as `<top>/<prefix><index path>` (0026 S18, N-4)
                top = _git_top(gcwd)
                ppaths, pwhole, popaque = _plumbing_targets(sub, rest, gcwd, top)
                ci_targets = [e for w in ppaths for v in _via_links_all(w, top, links) for e in _expand(v, top)]
                note(ppaths[0] if ppaths else "git checkout-index")  # 0026 S37
                if pwhole or popaque:  # nothing named: the prefix directory itself is judged (0026 S18, N-6)
                    pdir = _prefix_dir(_checkout_index_args(rest)[0])
                    for e in (e for v in _via_links_all(pdir, top, links) for e in _expand(v, top)) if pdir else ():
                        ci_targets += [e.rstrip("/") + "/*", e]  # anything under it, then the directory itself
                for t in ci_targets:
                    secret_scan._check_time(_deadline(), t)  # per target, after its walk, as the shell targets
                    msg = _write_safety_problem(t, words, top, root, gates)[0]
                    if msg:
                        return msg
        if not gates:
            if name == "git":
                sub, rest, gcwd = _git_sub(args, cwd)
                rest = _norm_git_config(rest) if sub == "config" else rest
                if (
                    sub == "config"
                    and _git_config_outside(rest, gcwd, root, config_env)
                    and _git_config_writes_signing(rest, gcwd, root)
                ):
                    return _block(
                        "G-TOOL-05",
                        "git signing, hook, monitor, filter and include settings are "
                        "human-owned (they decide who signs approvals, and what runs inside an approval).",
                        "ask the human to change git config themselves (globally).",
                    )
            continue
        why = _patch_check(args, cwd, root) if name == "patch" else None
        if why:
            return _block(
                "G-ART-06",
                "this `patch` touches .aiops/, which bypasses the gate guard."
                if why == "aiops"
                else "`patch` from a pipe can't be inspected for .aiops/ changes.",
                "edit artifacts with the Edit/Write tools, or pass the patch file by name (`-i` or `<`).",
            )
        if name == "gh" and args[:1] == ["api"] and any(re.search(r"/pulls/\d+/merge\b|/merges\b", a) for a in args):
            return _block(
                "G-MERGE-01",
                "merging through the GitHub API is the human's decision.",
                "leave the PR for a CODEOWNER to review and merge.",
            )
        if name == "git":
            sub, rest, gcwd = _git_sub(args, cwd)
            msg = _ambiguous_option(sub, rest) or _pathspec_file(sub, rest)  # before any parser reads them (S19, S22)
            if msg:
                return msg
            gdir = _git_dir_unread(args)
            if gdir is not None and sub not in GIT_READS:  # 0026 S28, review round 4 R4-4
                return _block(
                    "G-ART-08",
                    f"`git -C {gdir[:80]}` names its directory by a substitution or a variable's default, so the paths "
                    f"`git {sub or '…'}` stages or writes can't be inspected (`.aiops/` included).",
                    "name the directory literally.",
                )
            if replace_env:  # git would read other refs as replacements (0026 S20, review round 2 M-8)
                return _block(
                    "G-FILE-06",
                    "GIT_REPLACE_REF_BASE makes git read other refs as object replacements, so what a commit holds "
                    "can't be inspected.",
                    "unset GIT_REPLACE_REF_BASE; ask the human to move main; merge or fetch from the remote instead.",
                )
            if config_vars and sub != "config":  # `git config` itself is judged by its key (G-TOOL-05, S21)
                # 0026 S27, review round 4 R4-1a
                return _block(
                    "G-FILE-06",
                    f"{config_vars} hands git settings that aren't on its command line (a remote's refspecs, "
                    "a rebase's ref updates), so where this command writes refs can't be inspected.",
                    f"unset {config_vars} (and the other GIT_CONFIG_* variables); pass a setting as `git -c "
                    "key=value`, which the guard reads.",
                )
            key = next((k for k in _git_config_env_keys(args) if CONFIG_ENV_UNREAD_RE.match(k)), None)
            if key:
                # 0026 S27, review round 4 R4-1a: read as `-c`, its value unread
                return _block(
                    "G-FILE-06",
                    f"`--config-env` sets '{key}' from a variable the guard doesn't read, and that setting decides "
                    "which refs git writes or what it runs.",
                    f"pass it as `git -c {key}=<value>`, which the guard reads, or leave it out.",
                )
            if sub == "stash" and rest[:1] == ["store"]:
                # 0026 S27, review round 4 R4-3
                return _block(
                    "G-FILE-06",
                    "`git stash store` records a commit as a stash the guard can't judge: a later `git stash "
                    "branch`, `apply` or `pop` brings its trees in.",
                    "save work with `git stash` (push), which stashes your own changes; ask the human to bring in a "
                    "commit made elsewhere.",
                )
            why = _update_refs(sub, rest, args)
            if why:
                # 0026 S27, review round 4 R4-1c
                return _block(
                    "G-FILE-06",
                    f"{why}, and main is trusted by the commit its refs point to.",
                    "rebase without `--update-refs` (or with `-c rebase.updateRefs=false`); move other branches one "
                    "at a time.",
                )
            why = _main_ref_write(sub, rest, root, args)
            if why:
                return _block(
                    "G-FILE-06",
                    f"{why}.",
                    "ask the human to move main or set a remote's refspecs; merge or fetch from the remote instead.",
                )
            seg_moved = []
            earlier = refs_moved or opaque or (REFS_DELETED if refs_deleted else False)
            why = _incoming_git(sub, rest, root, on_main, args, earlier, gcwd, seg_moved)
            if sub in HEAD_MOVERS:
                head_moved = bool(seg_moved)  # a path form, a bare reset or a new branch at HEAD moves nothing
            rest = _norm_git_config(rest) if sub == "config" else rest
            if why:
                return _block(
                    "G-FILE-06",
                    f"{why}.",
                    "`git fetch`, then `git merge <ref>` (inspected) for code; a "
                    "human brings in changes to human-owned config.",
                )
            if sub == "config" and _git_config_writes_signing(rest, gcwd, root):
                return _block(
                    "G-TOOL-05",
                    "git signing, hook, monitor, filter and include settings are human-owned "
                    "(they decide who signs approvals, and what runs inside an approval).",
                    "ask the human to change git config themselves (globally).",
                )
            if sub in ("apply", "am"):  # a patch file named by `${…}` can't be read; a glob or brace list is the
                msg = _unexpanded_problem(sub, [(a, gcwd) for a in rest if UNREAD_WORD_RE.search(a)], root)
                if msg:  # shell's: its files are the patches (0026 S28, R4-4)
                    return msg
                rest = [
                    e
                    for a in rest
                    for e in (
                        _expand(a, gcwd)
                        if not a.startswith("-") and (GLOB_CHARS.search(a) or BRACE_RE.search(a))
                        else [a]
                    )
                ]
            why = _patch_check(rest, gcwd, root, git_am=sub == "am") if sub in ("apply", "am") else None
            if why:
                return _block(
                    "G-ART-07",
                    f"`git {sub}` with a patch touching .aiops/ bypasses the gate guard."
                    if why == "aiops"
                    else f"`git {sub}` from stdin can't be inspected for .aiops/ changes.",
                    "edit artifacts with the Edit/Write tools, or apply a patch file by name.",
                )
            if sub in GIT_TREE_WRITERS:
                if _rewrites_tree_from_rev(sub, rest):
                    return _block(
                        "G-FILE-02",
                        f"`git {sub}` from another revision with a whole-tree pathspec would "
                        "rewrite protected files and artifacts.",
                        "name the paths you need (outside protected paths and .aiops/).",
                    )
                rels = [r for r in (_rel(root, a, gcwd) for a in rest if not a.startswith("-")) if r]
                msg = _tree_write_problem(sub, rels, root)
                if msg:
                    return msg
                ops = _git_operands(sub, rest, PATH_WORD_VALUE_OPTS.get(sub, ()))[0]
                msg = _unexpanded_problem(sub, [(a, gcwd) for a in ops], root)  # 0026 S28, R4-4
                if msg:
                    return msg
            plumbing_rels = []
            if sub in PLUMBING:  # judged like the porcelain it bypasses (0026 R-1)
                top = _git_top(gcwd)  # paths as git reads them, from the work-tree top (0026 S18, N-4)
                ppaths, whole, popaque = _plumbing_targets(sub, rest, gcwd, top)
                if whole or popaque:
                    return _block(
                        "G-ART-08",
                        f"`git {sub}` "
                        + ("reads the paths it writes from input" if popaque else "writes the whole index or tree")
                        + ", so it writes paths it can't name (`.aiops/` included).",
                        "name the paths through porcelain: `git restore <path>` for files, `git switch <branch>` "
                        "for a tree.",
                    )
                if _substituted(sub, rest):
                    return _block(
                        "G-ART-08",
                        f"`git {sub}`: a path built by a substitution can't be inspected (`.aiops/` included).",
                        "name the path literally.",
                    )
                note(ppaths[0] if ppaths else None)  # 0026 S37
                plumbing_rels = [  # through every destination of a link made in the command (0026 S34, R9-1)
                    r for p in ppaths for v in _via_links_all(p, top, links) for r in [_rel(root, v, top)] if r
                ]
                msg = _tree_write_problem(sub, plumbing_rels, root, "stage or write") or _unexpanded_problem(
                    sub, [(p, top) for p in ppaths], root, "stage or write", links
                )  # 0026 S28, R4-4; through every destination of a same-command link (0026 S35, R10-1)
                if msg:
                    return msg
            if on_main and sub in GIT_MAIN_FORBIDDEN:
                return _block(
                    "G-MERGE-02",
                    f"`git {sub}` on {config(root)['main_branch']}: merging is the human's decision.",
                    "leave the branch for the human to review and merge (/zouj-ai-sdlc:pr).",
                )
            if sub == "commit":
                for i, a in enumerate(rest):
                    f = (
                        rest[i + 1]
                        if a in ("-F", "--file") and i + 1 < len(rest)
                        else a.split("=", 1)[1]
                        if a.startswith("--file=")
                        else None
                    )
                    path = (gcwd / f) if f and f != "-" else None
                    if path and path.is_file() and "AIOps-Approval" in path.read_text(errors="replace"):
                        return _block(
                            "G-GATE-06",
                            "approval commits are created only by a human approval.",
                            "ask the human to type the approval phrase (e.g. `Plan Approved 0001`).",
                        )
            if not locked:
                continue
            if bad := _code_paths(root, plumbing_rels):
                return _block(
                    "G-LOCK-03",
                    f"`git {sub}` would stage or write code ({', '.join(bad[:3])}): {reason}.",
                    lock_procedure(st),
                )
            checkout_paths = sub == "checkout" and _code_paths(
                root,
                [r for r in (_rel(root, a, gcwd) for a in rest if not a.startswith("-") and (gcwd / a).is_file()) if r],
            )
            moves = sub in GIT_LOCKED or (sub == "checkout" and "--" in rest) or checkout_paths
            if moves or _moves_head(sub, rest, root):
                return _block("G-LOCK-03", f"`git {sub}` changes the working tree: {reason}.", lock_procedure(st))
            if sub == "add":
                paths = [a for a in rest if not a.startswith("-")]
                if not paths or any(a in ("-A", "--all", "-u", "--update") for a in rest) or "." in paths:
                    rels = _git_changed(root, staged_only=False)
                else:
                    rels = [_rel(root, p, gcwd) for p in paths]
                if bad := _code_paths(root, rels):
                    return _block(
                        "G-LOCK-04", f"`git add` would stage code ({', '.join(bad[:3])}): {reason}.", lock_procedure(st)
                    )
            if sub == "commit":
                all_flag = any(re.match(r"^-[a-zA-Z]*a", a) or a == "--all" for a in rest)
                rels = _git_changed(root, staged_only=not all_flag) + [
                    _rel(root, p, gcwd) for p in _git_commit_pathspecs(rest)
                ]
                if bad := _code_paths(root, rels):
                    return _block(
                        "G-LOCK-05",
                        f"`git commit` would commit code ({', '.join(bad[:3])}): {reason}.",
                        lock_procedure(st),
                    )
            continue
        if not locked:
            continue
        sub = next((a for a in args if not a.startswith("-")), "")
        if name.startswith("python") and args[:2] == ["-m", "pip"]:
            name, sub = "pip", (args[2] if len(args) > 2 else "")
        if name in PKG and sub in PKG[name]:
            return _block("G-LOCK-06", f"`{name} {sub}` changes dependencies: {reason}.", lock_procedure(st))
        if name == "make" and any(a in MAKE_WRITERS for a in args):
            return _block("G-LOCK-07", f"`make {' '.join(args)}` rewrites code: {reason}.", lock_procedure(st))
        if name in ("patch", "unzip") or (name == "tar" and _extract_dirs(name, args)):
            return _block("G-LOCK-08", f"`{name}` writes files: {reason}.", lock_procedure(st))
    if depth == 0 and made["fd_in"] and made["fd_dev"]:  # last, as the symlink rule (0026 S39, R14-1)
        return _block(
            "G-FAIL-05",
            f"the command opens a descriptor from a file and writes to '{made['fd_dev']}', which reopens that file, "
            "so what it writes can't be told.",
            "write to the file by its name, or read and write the device in separate commands.",
        )
    if depth == 0 and made["symlink"] and made["writes"] is not None:  # last: a form blocked already keeps its rule
        return _block(
            "G-FAIL-05",  # 0026 S36, S37
            f"the command makes a symlink and also writes ('{str(made['writes'])[:80]}'), so what the write reaches "
            "can't be told.",
            "make the link in its own command, then write.",
        )
    return None


__all__ = ["check_edit", "check_bash", "check_artifact", "lock_procedure", "active_dir", "evaluate"]
