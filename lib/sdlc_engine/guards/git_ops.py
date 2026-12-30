"""Git: subcommands and options, refs and main, pathspecs, plumbing, incoming changes, config and GIT_* variables.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import fnmatch
import os
import posixpath
import re
import subprocess
from pathlib import Path

from .. import secret_scan
from ..core import errors
from ..machine import GIT, config, current_branch, git, glob_hit_ci, globs
from .bounds import _block, _deadline, LS_FILES_BYTES, _short_flags
from .paths import _aiops_protected, _rel, GLOB_CHARS, _secret_template, _toolchain_path, _dir_rel, ICASE, _index_path
from .paths import _realpath


def _in_git_dir(rel):
    """`.git` or a path in it, compared casefolded (0026 R-4): `.GIT/config` is `.git/config` on macOS/Windows."""
    folded = rel.casefold()
    return folded == ".git" or folded.startswith(".git/")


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


def _git_changed(root, staged_only):
    out = git(root, "diff", "--cached", "--name-only") if staged_only else git(root, "status", "--porcelain")
    if not out:
        return []
    return [ln if staged_only else ln[3:].split(" -> ")[-1] for ln in out.splitlines()]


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


PATHSPEC_MAGIC_RE = re.compile(r"[*?\[]|^:")
LS_FILES_CHUNK = secret_scan.SCAN_ENTRIES  # one glob's expansion fits in one lookup (0025 S4)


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


def _git_top(gcwd):
    """The work-tree top git finds from `gcwd`: the nearest directory, lexically upward, holding `.git` (a directory
    or a worktree's file); `gcwd` itself when there is none (0026 S18)."""
    d = Path(os.path.normpath(str(gcwd)))
    for c in (d, *d.parents):
        if (c / ".git").exists():
            return c
    return d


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


MACHINE_LOCAL_FILES = (  # lifecycle.LOCAL_PATHS and their ledger (0053): a binding's files, which never enter git
    ".codex/sdlc-hook.sh",
    ".codex/hooks.json",
    ".opencode/sdlc-hook.sh",
    ".opencode/plugins/sdlc-zouj.ts",
    ".aiops/state/local-projections.json",
)


def _clean_flags(words):
    """(mode, dry run) of `git clean`: mode "x", "X" or "" (untracked files only). The value of `-e` isn't an option,
    and `--no-dry-run` undoes `-n`."""
    mode, dry, skip = "", False, False
    for w in words:
        if skip:
            skip = False
        elif w.startswith("--"):
            dry = dry or re.match(r"--dr?y?(-|$)", w) is not None
            dry = dry and not w.startswith("--no-d")
            skip = "--exclude".startswith(w) and len(w) > 2
        elif w.startswith("-"):
            flags, exclude, value = w[1:].partition("e")
            dry = dry or "n" in flags
            mode = "x" if "x" in flags else "X" if "X" in flags else mode
            skip = bool(exclude) and not value
    return mode, dry


def _machine_file_queries(sub, rest, root):
    """The git listings that name what `git stash`, `clean` or `add` would take, or () when it takes nothing."""
    untracked, unignored = ("ls-files", "-o"), ("ls-files", "-o", "--exclude-standard")
    words = rest[: rest.index("--")] if "--" in rest else rest
    # staged, or committed by 0.7.4 and rewritten by `sdlc repair`: git puts HEAD's state back (0053 review round 6)
    differs = ("diff", "--name-only", _head_or_empty(root))
    if sub == "stash":
        if rest and rest[0] not in ("push", "save") and not rest[0].startswith("-"):
            return ()
        if any(re.match(r"--al?l?$|-[^-mU]*a", w) for w in words):
            return (differs, untracked)
        if any(re.match(r"--inc|-[^-mU]*u", w) for w in words):
            return (differs, unignored)
        return (differs,)
    if sub in ("restore", "checkout", "switch", "reset"):
        index_only = sub == "restore" and any(re.match(r"--stag|-[a-zA-Z]*S", w) for w in words) and not any(
            re.match(r"--work|-[a-zA-Z]*W", w) for w in words
        )
        return () if index_only else (differs,)
    if sub == "clean":
        mode, dry = _clean_flags(words)
        ignored = ("ls-files", "-o", "-i", "--exclude-standard")
        return () if dry else ({"x": untracked, "X": ignored}.get(mode, unignored),)
    if not os.path.lexists(os.path.join(root, MACHINE_LOCAL_FILES[-1])):  # nothing was bound: the repo's own files
        return ()
    if _is_dry(words, r"-[a-zA-Z]*n"):
        return ()
    changed = ("ls-files", "-m")  # committed by 0.7.4, then rewritten by `sdlc repair` (review round 4)
    if any(re.match(r"--upd|-[a-zA-Z]*u", w) for w in words):
        return (changed,)
    return (changed, untracked if any(re.match(r"--fo?r?c?e?$|-[a-zA-Z]*f", w) for w in words) else unignored)


def _is_dry(words, short=None):
    """Whether the last word that says so asks for a dry run: `--no-dry-run` undoes an earlier one (0053 round 5)."""
    dry = False
    for w in words:
        if re.match(r"--no-dr?y?(-|$)", w):
            dry = False
        elif re.match(r"--dr?y?(-|$)", w) or short and re.match(short, w):
            dry = True
    return dry


def _head_or_empty(root):
    """"HEAD", or the empty tree before the first commit."""
    return "HEAD" if _git_bounded(root, "rev-parse", "-q", "--verify", "HEAD^{commit}") else EMPTY_TREE


def _main_takes_machine_files(sub, rest, root, gcwd):
    """The block for a move to main (`_incoming_git` trusts it) that would delete a hook file which HEAD tracks and
    main doesn't any more, or overwrite an ignored one with the copy main still tracks (0053 review round 5). A pull
    can't be inspected: `docs/architecture.md`, "Left open by 0053"."""
    if sub not in ("switch", "checkout", "reset", "merge", "rebase", "cherry-pick") or not _machine_files_here(root, gcwd):
        return None
    if sub in ("merge", "rebase", "cherry-pick"):
        if any(a in ("--abort", "--continue", "--skip", "--quit") for a in rest):
            return None
        ops, vals = _git_operands(sub, rest)
        targets = ops + ([vals["--onto"]] if "--onto" in vals else []) or ["@{u}"]
        if sub == "cherry-pick":
            targets = _listed_commits(ops, lambda *a: _git_bounded(root, *a)) or []  # ranges too
    else:
        targets = [_head_target(sub, rest, root, gcwd)[3]]
    bound = os.path.lexists(os.path.join(root, MACHINE_LOCAL_FILES[-1]))
    for ref in filter(None, targets):
        sha = _git_bounded(root, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", word=ref)
        if sha is None:
            continue
        # a merge changes what main changed since the branches parted; the others put main's own files in place
        span = {"merge": (f"HEAD...{sha}",), "cherry-pick": (f"{sha}^", sha)}.get(sub, ("HEAD", sha))
        for kept, query in ((False, "--diff-filter=D"), (True, "--diff-filter=d")):
            if kept and not bound:
                continue  # both sides are the repo's own committed binding
            listing = ("diff", "--name-only", "--no-renames", query, *span)
            found = _listed(root, (listing,), MACHINE_LOCAL_FILES)
            if found:
                return _block(
                    "G-FILE-05",
                    f"`git {sub}` would {'overwrite' if kept else 'delete'} {', '.join(sorted(found))}, without which "
                    "Codex or OpenCode runs no guard here, or an older one.",
                    f"ask the human to run this `git {sub}` in their own terminal, then `sdlc repair`, which writes "
                    "this machine's files again.",
                )
    return None


def _commits_machine_files(rest, root, gcwd, expand):
    """The block for a `git commit` that would commit one of this machine's hook files: one already staged, or a
    changed tracked one named on the line or taken by `-a` (0053 review round 4). A staged removal passes."""
    if not _machine_files_here(root, gcwd) or not os.path.lexists(os.path.join(root, MACHINE_LOCAL_FILES[-1])):
        return None
    words = []
    for i, w in enumerate(rest):  # the options, without their values: `-m -a` is a message
        if w == "--":
            break
        before = rest[i - 1] if i else ""
        if before not in GIT_COMMIT_VALUE_OPTS and not re.match(r"-[a-zA-Z]*[mFCct]$", before):
            words.append(w)
    if _is_dry(words):  # `-n` is --no-verify here
        return None
    staged = ("diff", "--cached", "--name-only", "--diff-filter=d", _head_or_empty(root))
    found = _listed(root, (staged,), MACHINE_LOCAL_FILES)
    if any(re.match(r"--al?l?$|-[^-mFCctuS]*a", w) for w in words):
        found |= _listed(root, (("ls-files", "-m"),), MACHINE_LOCAL_FILES)
    named = _named_machine_files([e for a in _git_commit_pathspecs(rest) for e in expand(a)], root, gcwd)
    found |= _listed(root, (("ls-files", "-m"),), named)
    return _never_in_git("commit", found) if found else None


def _machine_files_here(root, gcwd):
    """Whether `root` has a machine-local hook file or ledger, and the git command acts on that repository.
    `.codex/hooks.json` alone is Codex's own file, which a repo may have without a binding (0053 review round 6)."""
    ours = (p for p in MACHINE_LOCAL_FILES if p != ".codex/hooks.json")
    return any(os.path.lexists(os.path.join(root, p)) for p in ours) and _realpath(
        str(_git_top(gcwd))
    ) == _realpath(str(root))


def _named_machine_files(ops, root, gcwd):
    """The machine-local files that the pathspecs `ops` cover: by name, by a directory above them, or by a glob that
    matches either. A magic pathspec counts as the whole tree, which `:!src` is."""
    rels = [None if a.startswith(":") else _rel(root, a, gcwd) or "" for a in ops]
    covers = lambda p, r: any(q == r or fnmatch.fnmatch(q, r) for q in (p, *map(str, Path(p).parents)) if q != ".")  # noqa: E731
    return [p for p in MACHINE_LOCAL_FILES if any(r in (None, ".") or r and covers(p, r) for r in rels)]


def _listed(root, queries, named):
    """The existing files among `named` that git lists for any of `queries`."""
    found = set()
    for query in queries if named else ():
        found.update((_git_bounded(root, *query, "--", *named, strict=True) or "").splitlines())
    return {p for p in found if os.path.lexists(os.path.join(root, p))}


def _never_in_git(sub, found):
    return _block(
        "G-FILE-03",
        f"`git {sub}` would {'commit' if sub == 'commit' else 'stage'} {', '.join(sorted(found))}, which hold this "
        "machine's paths and never enter git.",
        "name the paths you mean, without -f or -a. The human takes them out of git in their own terminal: `git rm "
        "--cached` for a file git still tracks, and `sdlc bind codex` (or `opencode`) again for missing .gitignore "
        "lines.",
    )


def _added_trees(sub, rest):
    """The directories where `git worktree add|move` or `git submodule add` puts a tree, as `git clone` does."""
    if sub == "worktree":
        ops = _git_operands(sub, rest)[0]
        return ops[1:2] if ops[:1] == ["add"] else ops[2:3] if ops[:1] == ["move"] else []
    if sub == "submodule":
        ops = _git_operands(sub, rest, ("-b", "--branch", "--name", "--reference", "--depth"))[0]
        return ops[2:3] if ops[:1] == ["add"] else []
    return []


def _takes_machine_files(sub, rest, ops, root, gcwd, expand):
    """The block for a `git stash`, `git clean` or `git add` that would remove or stage one of this machine's hook
    files, else None. Git doesn't keep them, so once removed the next Codex or OpenCode session runs no guard, and
    once committed they publish this machine's paths (0053 review rounds 2 and 3, M-B)."""
    if not _machine_files_here(root, gcwd):
        return None
    if sub == "sparse-checkout":  # it deletes the ignored files of a directory it takes out of the work tree
        found = [p for p in MACHINE_LOCAL_FILES if os.path.lexists(os.path.join(root, p))]
        return None if rest[:1] in ([], ["list"], ["disable"]) else _block(
            "G-FILE-05",
            f"`git sparse-checkout {rest[0]}` can delete {', '.join(found)}, which git doesn't keep and without which "
            "Codex or OpenCode runs no guard here.",
            "ask the human to run it in their own terminal, then `sdlc repair`, which writes this machine's files again.",
        )  # fmt: skip
    if sub in ("checkout", "switch", "reset"):
        if any(re.match(r"--har?d?$|--me" if sub == "reset" else r"--fo?r?c?e?$|--disc|-[a-zA-Z]*f", w) for w in rest):
            ops = [":/"]  # every local change
        elif sub != "checkout":
            return None  # it keeps them
    if sub == "stash" and rest[:1] in (["push"], ["save"]):
        ops = ops[1:] if rest[0] == "push" else []  # `save`'s operands are its message
    if not ops:
        if sub not in ("stash", "clean") and not any(re.match(r"--al?l?$|--upd|-[a-zA-Z]*[Au]", w) for w in rest):
            return None  # `git add` with no path
        ops = ["."] if sub == "clean" else [":/"]
    ops = [e for a in ops for e in expand(a)]
    found = _listed(root, _machine_file_queries(sub, rest, root), _named_machine_files(ops, root, gcwd))
    if not found:
        return None
    if sub in ("add", "stage"):
        return _never_in_git(sub, found)
    return _block(
        "G-FILE-05",
        f"`git {sub}` would remove {', '.join(sorted(found))}, or put an old copy back. Git doesn't keep this machine's "
        "copy, and without it Codex or OpenCode runs no guard here, or an older one.",
        f"name the paths you mean (`git {sub} {'push ' if sub == 'stash' else ''}-- <path>`), outside .codex/, "
        ".opencode/ and .aiops/.",
    )


UNREAD_WORD_RE = re.compile(r"\$\{|\$\(|`|\$$")  # `${x:-…}`, a substitution, a word the tokenizer cut at `$(`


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
