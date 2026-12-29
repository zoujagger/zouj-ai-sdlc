"""Command semantics on tokens: wrappers, nested shells, find, tar, patch, ln, write and delete targets.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import os
import posixpath
import re
import shlex
from pathlib import Path

from .. import engine_roots, secret_scan
from ..core import errors
from ..core.port import LOCATION_PROCEDURE, RECORD_PROCEDURE, RECORD_REASON, location_reason
from ..core.rules.files import ENGINE_TEXT
from ..shell import tokenize
from ..machine import PLUGIN_ROOT, glob_hit_ci, globs, phrase
from .bounds import (
    _block,
    _ENGINE_ROOTS,
    PATH_BYTES,
    PATH_LIMIT,
    _deadline,
    FIND_TESTS,
    FIND_TESTS_LIMIT,
    PATCH_BYTES,
    PATCH_LIMIT,
    PATCH_PATH_LIMIT,
    PATCH_VALUES,
    PATCH_VALUES_LIMIT,
)
from .paths import (
    _aiops_protected,
    _realpath,
    _resolved,
    _rel,
    _holds_toolchain,
    _no_project,
    _session_root,
    _target_directory,
    _code_paths,
    GLOB_CHARS,
    BRACE_RE,
    _braces,
    HOME_VAR_RE,
    _fnmatch,
    PATCH_PATH_RE,
    _secret_template,
    _toolchain_path,
    _find_roots,
    _find_negated,
    _find_name_filters,
    GLOB_STAR,
    GLOB_ANY,
    ARTIFACT_PROBES,
    _glob_tokens,
    _glob_states,
    _device,
    _dev_proc_target,
)
from .git_ops import (
    _in_git_dir,
    _main_target_directory,
    _long_opts,
    _incoming_problem,
    _archive_file,
    _archive_members,
    TAR_REWRITE_RE,
    _strip_count,
    _dest_guarded,
    _git_bounded,
    _protected_files_under,
    _via_links_all,
    PLUMBING,
    _tree_write_problem,
    UNREAD_WORD_RE,
    _pathspec_magic,
)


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
MAKE_WRITERS = {"format", "fmt", "fix", "generate", "gen", "migrate", "codegen"}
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
SHELL_PREFIX = rf"(\S*/)?((busybox|su)\s+)?{SHELLS_RE}\s+(-o\s+\S+\s+|[-+]\S+\s+)*|(source|\.)\s+"
CD_OPTION_RE = re.compile(r"^-[LPe@]+$")
SHELL_RUN_RE = re.compile(  # 0007 r13: a shell or source and the rest of its simple command, whatever its options
    rf"{CMD_POS}(?P<sh>(\S*/)?((busybox|su)\s+)?{SHELLS_RE}|source|\.)(?P<rest>(\s+[^;&|\n]*)?)"
)
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "ash", "mksh", "yash", "csh", "tcsh"}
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


# `sdlc init|setup` anywhere on the line: fed to a shell (`echo … | sh`, `<<<`), behind a runner the guard doesn't know
# (`setarch`, `uv run`) or after `find -execdir`, it still runs. A line that only mentions it is matched too.
SCAFFOLD_RE = re.compile(r"(^|[^\w-])sdlc\s+(-\S+\s+)*(init|setup|upgrade|repair|uninstall)\b")
RELOCATE_RE = re.compile(
    r"(^|[\s;&|(])(cd|pushd|popd)(\s|$)"
    r"|\b(GIT_[A-Z_]+|CLAUDE_PROJECT_DIR|HOME|SDLC_HOOK_PROFILE|AIOPS_INTENT)="
    r"|(^|\s)(-C\S*|--chdir\S*|-execdir|-okdir)(\s|$)"
)
SPACE_RUN_RE = re.compile(r"\s+")  # greedy from each start, no backtracking: linear
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
VAR_RE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
DECLARERS = {"export", "declare", "typeset", "local", "readonly"}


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


def _within(p, d):
    return p == d or d in p.parents


def _in_engine(target, cwd, roots=None):
    """(kind, root) for a write into the installed plugin (kind 'plugin'; not when the project *is* the plugin
    checkout) or into one of the call's engine roots (0052 spec contract 4: 'engine', 'interpreter', 'recorded'),
    else None. A root equal to the project root or inside it is project code; one that holds the project doesn't
    judge the project's own files (contract 3). The project is the session root (`_session_root(cwd)`, 0052 S6,
    flag 1), not the cwd's repo: a `cd` into an engine checkout doesn't make it project code. The roots are
    `roots`, else the call's (`_ENGINE_ROOTS`), else computed here (a caller outside a call)."""
    p = Path(target).expanduser()
    p = _resolved((Path(cwd) / p) if not p.is_absolute() else p)
    root_r, plugin_r = _resolved(_session_root(cwd)), _resolved(PLUGIN_ROOT)
    if plugin_r != root_r and _within(p, plugin_r):
        return "plugin", str(plugin_r)
    if roots is None:
        roots = _ENGINE_ROOTS.get()
    if roots is None:
        roots = engine_roots.roots(str(Path.home()))
    project = None if _no_project(root_r) else root_r  # `/`, home or above: no project (review round 1, F-2)
    in_project = project is not None and _within(p, project)
    for kind, r in roots:
        r = _resolved(r)
        if (project is not None and _within(r, project)) or in_project:
            continue
        if _within(p, r):
            return kind, str(r)
    return None


def _shown_root(r):
    home = str(_resolved(Path.home()))
    return "~" + r[len(home):] if r == home or r.startswith(home + "/") else r


def _engine_refusal(rule, subject, kind, where):
    """G-TOOL-01 (an edit: `subject` the quoted path, `where` the root) or G-TOOL-02 (a shell write: `subject` the
    command, `where` the target) for a non-plugin root, with contract 3's procedure for the kind."""
    reason, procedure = ENGINE_TEXT[kind]
    if rule == "G-TOOL-01":
        return _block("G-TOOL-01", f"{subject} " + reason.format(root=_shown_root(where)), procedure)
    return _block("G-TOOL-02", f"{subject} writes into {ENGINE_NOUNS[kind]} ({where}).", procedure)


ENGINE_NOUNS = {
    "engine": "the engine these guards run",
    "interpreter": "the Python interpreter that runs the engine",
    "recorded": "an engine recorded on this machine",
}


def _record_refusal(e):
    """The engines record can't be read (0052 spec contract 5), for the gate guard."""
    return _block("G-FAIL-05", RECORD_REASON.format(reason=e.reason), RECORD_PROCEDURE)


def _location_refusal(cwd):
    """The block for an engine or interpreter inside the session's project (0053 spec contract 7), or None."""
    e = engine_roots.location_error(_session_root(cwd), str(Path.home()), os.environ)
    return _block("G-FAIL-07", location_reason(e, "the call is blocked"), LOCATION_PROCEDURE) if e else None


def _write_safety_problem(t, words, cwd, root, gates):
    """The checks a write target gets in every repo, before the gated ones: the installed plugin and the engine
    roots (G-TOOL-02) and, outside the repo or in a repo without gates, secret material (G-SEC-01) and what runs
    when the human approves (G-TOOL-04). Shared by the shell write targets and `checkout-index --prefix` (0026 S13).
    Returns (the block message or None, the target's repo-relative path or None)."""
    hit = _in_engine(t, cwd)
    if hit and hit[0] == "plugin":
        return (
            _block(
                "G-TOOL-02",
                f"`{' '.join(words)[:80]}` writes into the installed plugin ({t}).",
                "the plugin's code is what the human runs to approve; change it through its own repo.",
            ),
            None,
        )
    if hit:
        return _engine_refusal("G-TOOL-02", f"`{' '.join(words)[:80]}`", hit[0], t), None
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
    if _toolchain_path(p, root) or _holds_toolchain(p, root, _session_root(cwd)):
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


def _find_only_empty_dirs(args):
    """`find … -type d [-empty] -delete` with no -exec and no negation: -delete removes only empty directories."""
    pairs = list(zip(args, args[1:]))
    return ("-type", "d") in pairs and "-delete" in args and not _find_exec_commands(args) and not _find_negated(args)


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


AIOPS_LISTING_ENTRIES = 4096  # the `.aiops` tree's names read as probes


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
