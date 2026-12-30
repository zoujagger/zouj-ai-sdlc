"""Shell commands: check_bash and the per-segment walk, _check_command.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import os
import re
import shlex
from pathlib import Path

from .. import engine_roots, secret_scan
from ..core import errors
from ..core.model import short as _short
from ..core.port import LIST_PROCEDURE
from ..shell import RESET, flatten_substitutions, join_tokens, proc_cwd_text, scoped_segments, tokenize
from ..machine import config, current_branch, initialized, lock, project_root
from .bounds import (
    _block,
    PATH_BYTES,
    PATH_LIMIT,
    MAX_COMMAND_BYTES,
    _DEADLINE,
    _deadline,
    WatchdogExpired,
    _watchdog_message,
    _arm_watchdog,
    _disarm_watchdog,
    _SUBSTITUTED,
    SUBSTITUTED_CALL_BYTES,
    SUBSTITUTED_CALL_LIMIT,
    _PATH_DIRS,
    _ENGINE_ROOTS,
    SUBSTITUTED_LIMIT,
    _substituted,
)
from .paths import (
    _aiops_protected,
    _rel,
    _target_directory,
    _code_paths,
    PWD_RE,
    GLOB_CHARS,
    BRACE_RE,
    _expand,
    _find_negated,
    _dir_rel,
    _prefix_dir,
    PATH_WORD_VALUE_OPTS,
    _device,
    _session_root,
)
from .git_ops import (
    _in_git_dir,
    GIT_LOCKED,
    GIT_MAIN_FORBIDDEN,
    GIT_TREE_WRITERS,
    GIT_CONFIG_VARS_RE,
    _norm_git_config,
    _git_config_outside,
    _main_target_directory,
    _git_commit_pathspecs,
    _git_sub,
    _git_config_env_keys,
    _pathspec_file,
    _git_changed,
    _git_operands,
    GIT_RUNS_RE,
    GIT_READONLY_SUBS,
    HEAD_MOVERS,
    REFS_DELETED,
    CONFIG_ENV_UNREAD_RE,
    _update_refs,
    _main_ref_write,
    _deletes_branches,
    _moves_head,
    _incoming_git,
    _git_config_writes_signing,
    _rewrites_tree_from_rev,
    _via_links_all,
    _tracked_under,
    _contains_protected,
    PLUMBING,
    _git_top,
    _checkout_index_args,
    _plumbing_targets,
    _tree_write_problem,
    _added_trees,
    _commits_machine_files,
    _main_takes_machine_files,
    _takes_machine_files,
    UNREAD_WORD_RE,
    GIT_READS,
    _git_dir_unread,
)
from .commands import (
    lock_procedure,
    PKG,
    MAKE_WRITERS,
    _nested_command,
    _strip_prefix,
    write_targets,
    _ambiguous_option,
    SCAFFOLD_RE,
    RELOCATE_RE,
    SPACE_RUN_RE,
    ASSIGN_RE,
    VAR_RE,
    DECLARERS,
    _find_hits_aiops,
    _patch_check,
    _extract_dirs,
    _tar_absolute_members,
    _incoming_archive,
    SAFE_READ_COMMANDS,
    _write_safety_problem,
    _location_refusal,
    _record_refusal,
    delete_targets,
    _find_exec_commands,
    _find_hits_protected,
    _unexpanded_problem,
    _opens_fd_from_file,
    _exact_operand,
    _ln_symbolic,
    _segment_write,
    _judge_targets,
)
from .human_only import (
    _engine_hits,
    _plugin_engine_sh,
    _dynamic_engine_call,
    _copy_in_project,
    GIT_CONFIG_ENV_RE,
    _fold_newline_run,
    _human_only,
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
    try:  # the engine roots, once per call and in every repo, before any target is judged (0052 S5, contract 4)
        roots = engine_roots.roots(str(Path.home()))
    except errors.EngineRecordUnusable as e:
        return _record_refusal(e)
    located = _location_refusal(data.get("cwd") or ".")
    if located:  # an engine the agent can change judges nothing (0053 S5, contract 7)
        return located
    token = _DEADLINE.set(secret_scan._now() + secret_scan.SCAN_SECONDS)  # pre-bash's own 5 s (0025 R-1)
    dirs_token = _PATH_DIRS.set({})
    subst_token = _SUBSTITUTED.set([0])
    roots_token = _ENGINE_ROOTS.set(roots)
    try:
        return _check_bash(data, cmd)
    except errors.ScanBounded as e:
        return _block(
            "G-FAIL-03",
            f"the gate guard stopped at '{_short(e.word)}' after {e.limit} (its brace and glob expansion, "
            "protected-file listings, git lookups and patch reading are bounded), so it fails closed.",
            secret_scan.BOUNDED_PROCEDURE,
        )
    except errors.ListUnusable as e:  # a shipped list machine.globs can't use (0052 contract 7), with core's wording
        return _block(
            "G-FAIL-06", f"the pattern list '{e.name}' can't be used, so the guard fails closed.",
            LIST_PROCEDURE.format(name=e.name),
        )  # fmt: skip
    finally:
        _ENGINE_ROOTS.reset(roots_token)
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
    hits = _engine_hits(plain)
    dynamic = _dynamic_engine_call(cmd, plain)
    # 0052 S10 (contract 9): a command only the copy patterns match passes when every engine path stays inside the
    # session project; the import pattern (9) and every other check are never lifted
    copy_only = bool(hits) and set(hits) <= {7, 8, 9} and not hook_sh and not dynamic
    lifted = copy_only and 9 not in hits and _copy_in_project(cmd, plain, cwd, _session_root(cwd))
    human_only = hook_sh or (bool(hits) and not lifted) or dynamic
    initialized_ = initialized(root)
    blocked = _human_only(cmd, plain, hook_sh, human_only, initialized_, copy=copy_only)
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
        if name == "git":  # a worktree or a submodule put where the toolchain lives, in every repo (0053 review round 4)
            sub, rest, gcwd = _git_sub(args, cwd)
            for t in (e for a in _added_trees(sub, rest) for e in _expand(a, gcwd)):
                msg = _write_safety_problem(t, words, gcwd, root, gates)[0]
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
            msg = _main_takes_machine_files(sub, rest, root, gcwd)
            if msg:
                return msg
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
            if sub in ("stash", "clean", "add", "stage", "commit", "restore", "checkout", "switch", "reset",
                       "sparse-checkout"):  # fmt: skip  # 0053
                expand = lambda a: [a, *(() if a.startswith(":") else _expand(a, gcwd))]  # noqa: B023, E731
                if sub == "commit":
                    msg = _commits_machine_files(rest, root, gcwd, expand)
                else:
                    ops = _git_operands(sub, rest, PATH_WORD_VALUE_OPTS.get(sub, ()))[0]
                    msg = _takes_machine_files(sub, rest, ops, root, gcwd, expand)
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
