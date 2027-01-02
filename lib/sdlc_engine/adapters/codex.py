"""The OpenAI Codex adapter (0039): Codex hook JSON on stdin → the calls Claude Code's hooks would judge → exit 0
(allow) or 2 (block, the message on stderr).

Run by `.codex/sdlc-hook.sh` (`sdlc bind codex`) as `python3 -I -m sdlc_engine.adapters.codex <event>`, for
`pre-tool-use`, `user-prompt-submit` and `stop`. It decides nothing itself: each Codex tool call is translated into the
payload Claude Code would send (a `Bash` command, a `Write` per file an `apply_patch` changes) and judged by the same
code Claude Code's hooks run, in their order: the governance core (`claude_code.to_call`, `core.port.decide`) for
guard-bash, guard-deploy, guard-files and guard-tests, then the gate guard (`cli_hooks.dispatch`, as `sdlc hook
pre-bash|pre-edit` runs it). The first block is the answer. Rule ids, messages and procedures are the engine's own.

Codex has no `CLAUDE_PROJECT_DIR`: the project root is the git work tree's top found from the payload's `cwd`, and it
is set in this process's environment for the code that reads it. Every failure of a `pre-tool-use` call blocks
(spec R-7); a prompt or a stop never fails closed on an error of the adapter's own (R-6, R-7).
"""

import io
import json
import os
import re
import shlex
import sys
import tempfile
import time
from pathlib import Path

from .. import compat
from ..core import errors, port
from ..core.model import Decision, ToolCall
from ..engine_roots import SYSTEM_PYTHON, VERSION, fallback_warning
from . import claude_code as cc
from .codex_patch import PatchError, apply_hunks, parse

HOOKS = {"pre-tool-use": "zouj-ai-sdlc", "user-prompt-submit": "prompt", "stop": "stop-verify"}
# Codex waits for a PreToolUse hook's result before it runs the tool, and blocks it on exit 2 (its documentation).
# Prompt submission and end of turn aren't guards: they follow claude_code.py's prompt and stop-verify semantics.
CAPABILITIES = {"pre-tool-use": "blocking"}
HOOK = HOOKS["pre-tool-use"]
SHELL_TOOLS = ("Bash", "shell", "local_shell", "exec_command")
PATCH_TOOLS = ("apply_patch", "Edit", "Write")  # Codex matches apply_patch as any of the three
SHELLS = ("sh", "bash", "zsh")
MAX_FILE = 16 << 20  # bytes of a file an Update reads, to compute its new text
DEADLINE_SECONDS = 25  # per pre-tool-use call, well within Codex's 60 s hook timeout (round 1, R1-5)
_AP = r"(?:apply_patch|applypatch)"
# The shell forms read as a patch (R-3; round 1, R1-1, R1-2): `apply_patch` alone with a heredoc, or with one quoted
# argument, nothing before or after. bash expands an unquoted heredoc and a double-quoted argument, so those are read
# only when they hold none of `$`, a backquote or a backslash.
_HEREDOC_RE = re.compile(rf"\A\s*{_AP}[ \t]+<<[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[ \t]*\n(.*?\n)?\2[ \t]*\n?\s*\Z",
                         re.S)
_SINGLE_RE = re.compile(rf"\A\s*{_AP}[ \t]+'([^']*)'[ \t]*\n?\s*\Z")
_DOUBLE_RE = re.compile(rf"\A\s*{_AP}[ \t]+\"([^\"]*)\"[ \t]*\n?\s*\Z")
_EXPANDS_RE = re.compile(r"[$`\\]")
# A word that can run apply_patch: with the shell's quotes and backslashes removed, a word (split at blanks, operators,
# substitutions, `=` and braces) whose last path component is the name, in any case (APFS and NTFS find it so). A path
# that only contains the name (`tests/test_apply_patch.py`) can't run it (round 2, R2-4). Any such word outside the
# forms read above is refused, except in searches that can't run it (round 1, R1-1, R1-2).
_WORD_SPLIT_RE = re.compile(r"[\s;&|()<>`$={},]+")
_AP_WORD_RE = re.compile(r"(?:-[A-Za-z]*)?(?:.*/)?apply_?patch", re.I)  # `-Oapply_patch`: a short option's value
# The searches: each command of the line (split at `;`, `&&`, `||`, `&`, `|`, newlines) one grep, rg, git grep or log,
# echo or printf; none fed to another program by a pipe into it; no redirect, substitution or brace; and no option
# that runs a program (`--pre`, `--hostname-bin`, git grep's `-O`/`--open-files-in-pager`, `--ext-diff`,
# `--textconv`; round 2, R2-3).
_SEGMENT_SPLIT_RE = re.compile(r"&&|\|\||[;&\n]")
_SEARCH_RE = re.compile(r"\A\s*(?:e?grep|fgrep|rg|echo|printf|git[ \t]+(?:grep|log))(?:[ \t]|\Z)")
_SEARCH_META_RE = re.compile(r"[<>()`$\\{}]")
_RUNS_SHORT_RE = re.compile(r"(?:\A|\s)-[A-Za-z]*O")
# git grep and git log take any unambiguous prefix of a long option (round 3, R3-3), so a prefix of one of these, two
# letters or more (`--op`), counts as it; `--text` is git grep's own option, not a prefix of `--textconv`.
_RUNS_LONG = ("pre", "hostname-bin", "open-files-in-pager", "ext-diff", "textconv")
_LONG_OPTION_RE = re.compile(r"(?:\A|\s)--([A-Za-z][\w-]*)")
_OWN_OPTIONS = ("text",)
# core.worktree moves the top level `git rev-parse --show-toplevel` prints, which the hooks run their launcher from
# (round 1, R1-4): a command naming it is refused, but a read of it (`git config [--get] core.worktree`, round 2,
# R2-4), and so is a git command whose config key the shell builds around `core.` or `worktree` (a variable, `$'…'`,
# a substitution, braces, a glob; round 2, R2-2). A key assembled from words elsewhere (`k=core.work; git config
# ${k}tree`) isn't seen: the dynamic-word class of the threat model.
_WORKTREE_RE = re.compile(r"core\.worktree", re.I)
_GIT_RE = re.compile(r"(?:\A|[^\w.-])(?:git|GIT_CONFIG\w*)(?![\w.-])")
_KEY_SPLIT_RE = re.compile(r"[\s;&|]+")
_BUILT_RE = re.compile(r"[$`{}*?\[(]")
_KEY_PART_RE = re.compile(r"core\.|worktree", re.I)
_CONFIG_READ_RE = re.compile(
    r"\A\s*git[ \t]+config(?:[ \t]+get)?(?:[ \t]+(?:--local|--global|--system|--worktree|--show-origin|--show-scope"
    r"|--get|--get-all|-z|--null))*[ \t]+core\.worktree\s*\Z", re.I)


class PayloadError(ValueError):
    """A Codex payload whose shape the adapter can't read (G-FAIL-02)."""


class Blocked(Exception):
    """A decision reached while translating: carries the block's (status, message). `logged`: a guard decided it, and
    is in the audit log already; otherwise it is the adapter's own refusal."""

    def __init__(self, message, logged=False):
        super().__init__(message)
        self.message = message
        self.logged = logged


actor = ["codex"]  # the harness the audit log names (0048); OpenCode's adapter sets its own, as it uses these helpers


def _log_refusal(data, message):
    """The adapter's own refusal in the audit log: the tool's name and the rule id, nothing else of either argument."""
    found = re.search(r"BLOCKED \[(G-[A-Z]+-\d\d)\]", message)
    tool = data.get("tool_name", data.get("tool")) if isinstance(data, dict) else None
    call = ToolCall("other", (), "", ".", ".", "", "", (), actor[0], tool if isinstance(tool, str) else "")
    decision = Decision(False, found.group(1) if found else "unknown", actor[0])
    cc.log_decision(actor[0], ".", actor[0], call, decision, os.environ)


def _unreadable(e):
    return Decision.block(
        "G-FAIL-02",
        HOOK,
        f"the Codex hook input can't be read ({e}), so the guardrail cannot inspect this call.",
        "tell the human; check that the hook input is the documented Codex JSON (`.codex/hooks.json` runs "
        "`.codex/sdlc-hook.sh <event>`).",
    )


def _refused(reason, procedure):
    return Decision.block("G-FAIL-05", HOOK, reason, procedure)


def shell_command(command):
    """The shell text of a Codex command: a string as is; `[sh|bash|zsh, -c|-lc, script]` as the script; any other
    list of strings joined with shell quoting (spec R-3)."""
    if isinstance(command, str):
        return command
    if not isinstance(command, list) or not command or not all(isinstance(w, str) for w in command):
        raise PayloadError(f"tool_input.command is a {type(command).__name__}, not a string or a list of strings")
    if len(command) == 3 and os.path.basename(command[0]) in SHELLS and command[1] in ("-c", "-lc"):
        return command[2]
    return shlex.join(command)


def _string(data, key, where="the payload"):
    v = data.get(key)
    if not isinstance(v, str):
        raise PayloadError(f"{key} in {where} is a {type(v).__name__}, not a string")
    return v


def _root(cwd):
    from ..machine import project_root

    return str(project_root(cwd))


_deadline = [None]


def _check_deadline():
    """Block when the call has run DEADLINE_SECONDS (round 1, R1-5); read before each judgment and in hunk seeks."""
    if _deadline[0] is not None and time.monotonic() > _deadline[0]:
        raise PatchError("G-FAIL-03", f"the call ran past its {DEADLINE_SECONDS} s deadline")


def _readings(command):
    """The command's words as the shell may join them, quotes and backslashes removed (enough to find a name): once
    with each backslash-newline joined (bash reads `apply_\\⏎patch` as one word; round 3, R3-1), once as written
    (an escaped backslash, `echo a\\\\⏎`, or one ending a comment, `#x\\⏎`, joins nothing; round 4, R4-1). A check
    refuses when either reading names its target."""
    def strip(text):
        return text.replace("'", "").replace('"', "").replace("\\", "")

    return strip(command.replace("\\\n", "")), strip(command)


def _runs_apply_patch(command):
    """Whether a word of the command, in either reading, can run apply_patch (round 2, R2-4; round 4, R4-1)."""
    return any(_AP_WORD_RE.fullmatch(w) for unq in _readings(command) for w in _WORD_SPLIT_RE.split(unq) if w)


def _pure_search(command):
    """Whether every command of the line is a search or print that can't run what it names (round 2, R2-3, R2-4)."""
    if _SEARCH_META_RE.search(command) or re.search(r"(?<!\|)\|(?!\|)", command):
        return False
    segments = [seg for seg in _SEGMENT_SPLIT_RE.split(command) if seg.strip()]
    return bool(segments) and all(_SEARCH_RE.match(seg) and not _runs_program(seg) for seg in segments)


def _runs_program(segment):
    """Whether a search's options run a program: a short `-O` (in a bundle too), or a long option or a prefix of one
    (round 2, R2-3; round 3, R3-3)."""
    if _RUNS_SHORT_RE.search(segment):
        return True
    for name in _LONG_OPTION_RE.findall(segment):
        if name in _OWN_OPTIONS:
            continue
        if any(opt == name or (len(name) >= 2 and opt.startswith(name)) for opt in _RUNS_LONG):
            return True
    return False


def _worktree_refusal(command):
    """A reason to refuse a command that sets core.worktree or may (round 1, R1-4; round 2, R2-2; round 4, R4-1),
    else None."""
    for unq in _readings(command):
        why = _worktree_reading(command, unq)
        if why:
            return why
    return None


def _worktree_reading(command, unq):
    if _WORKTREE_RE.search(unq):
        return None if _CONFIG_READ_RE.match(command) else "names core.worktree"
    if _GIT_RE.search(unq):
        for word in _KEY_SPLIT_RE.split(unq):
            if word.startswith("--config-env="):
                word = word[len("--config-env="):]
            elif re.match(r"GIT_CONFIG_KEY_\w*=", word):
                word = word.split("=", 1)[1]  # the key is the variable's value
            key = word.split("=", 1)[0]
            if _BUILT_RE.search(key) and _KEY_PART_RE.search(key):
                return f"builds a git config key around core. or worktree ('{word[:80]}')"
    return None


# R4-2: a repository made inside the session repository (not at its root) is the top level of hooks run from inside
# it, where the agent can write the launcher. `git init`/`init-db`/`clone` in command position are read for their
# target; one the adapter can't place (after `cd`, with `-C`, `--git-dir`, `--work-tree`, or an expansion) is refused.
_COMMAND_SPLIT_RE = re.compile(r"[;&|()\n`]|\$\(")
_WRAPPERS = ("env", "nice", "nohup", "time", "command", "exec", "builtin", "sudo", "timeout", "stdbuf", "ionice",
             "chrt", "setsid", "xargs", "sh", "bash", "zsh", "dash", "eval")
_GIT_VALUE_OPTIONS = ("-c", "--namespace", "--super-prefix", "--config-env")
_INIT_VALUE_OPTIONS = ("-b", "--initial-branch", "--template", "--separate-git-dir", "--object-format",
                       "--ref-format")
_CLONE_VALUE_OPTIONS = ("-o", "--origin", "-b", "--branch", "-u", "--upload-pack", "--reference",
                        "--reference-if-able", "--separate-git-dir", "--depth", "--shallow-since", "--shallow-exclude",
                        "-c", "--config", "--template", "-j", "--jobs", "--filter", "--server-option", "--bundle-uri",
                        "--revision", "--ref-format")
_UNKNOWN = object()


def _repository_targets(words, moved):
    """The directories each `git init`/`clone` among the words makes a repository in (relative to the cwd, or
    _UNKNOWN), for a git word in command position."""
    targets = []
    for i, word in enumerate(words):
        if os.path.basename(word) != "git":
            continue
        before = words[:i]
        if not all(w in _WRAPPERS or w.startswith("-") or "=" in w or w.isdigit() for w in before):
            continue
        j, unknown = i + 1, moved
        while j < len(words) and words[j].startswith("-"):
            opt = words[j]
            if opt == "-C" or opt.startswith(("--git-dir", "--work-tree")):
                unknown = True
            j += 2 if opt in _GIT_VALUE_OPTIONS or opt == "-C" else 1
        if j >= len(words) or words[j] not in ("init", "init-db", "clone"):
            continue
        sub, values = words[j], _CLONE_VALUE_OPTIONS if words[j] == "clone" else _INIT_VALUE_OPTIONS
        args, k = [], j + 1
        while k < len(words):
            if words[k] == "--":
                args.extend(words[k + 1:])
                break
            if words[k].startswith("-"):
                k += 2 if words[k] in values else 1
                continue
            args.append(words[k])
            k += 1
        if sub == "clone":
            if len(args) >= 2:
                target = args[1]
            elif args:
                name = re.split(r"[/:]", re.sub(r"(?:/\.git)?/*$", "", args[0]))[-1]
                target = name[:-4] if name.endswith(".git") else name
            else:
                target = ""
        else:
            target = args[-1] if args else "."
        if unknown or not target or re.search(r"[$`*?\[{]", target):
            targets.append(_UNKNOWN)
        else:
            targets.append(os.path.expanduser(target))
    return targets


def _nested_repository_refusal(command, cwd, root):
    """A reason to refuse a `git init` or `git clone` into a subdirectory of the session repository (round 4, R4-2),
    else None. Its root and directories outside it are allowed."""
    real_root = os.path.realpath(root)
    for unq in _readings(command):
        moved = bool(re.search(r"(?:\A|[\s;&|(])(?:cd|pushd|popd)(?:\s|\Z)", unq))
        for segment in _COMMAND_SPLIT_RE.split(unq):
            for target in _repository_targets(segment.split(), moved):
                if target is _UNKNOWN:
                    return "runs git init or clone where the guard can't tell the new repository's directory"
                real = os.path.realpath(os.path.join(cwd, target))
                if real != real_root and real.startswith(real_root + os.sep):
                    return f"makes a repository in '{os.path.relpath(real, real_root)}', inside this one"
    return None


def _env(root, cwd):
    """The environment Claude Code's hooks read, for the Codex session: the project root as CLAUDE_PROJECT_DIR, the
    call's directory as PWD."""
    env = dict(os.environ)
    env["CLAUDE_PROJECT_DIR"] = root
    env["PWD"] = cwd
    return env


def _shell_call(data):
    """(command, cwd) of a Codex shell call: `workdir` (or `cwd`) in tool_input is a cd from the payload's cwd."""
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
    command = shell_command(ti.get("command"))
    cwd = data["cwd"]
    for key in ("workdir", "cwd"):
        if key in ti:
            workdir = _string(ti, key, "tool_input")
            cwd = os.path.realpath(os.path.join(cwd, workdir))  # a chdir: the kernel follows links (R1-3)
            break
    return command, cwd


def to_call(name, data, raw, env):
    """The core ToolCall for Claude Code guard `name` (a key of claude_code.HOOKS: `bash` or `deploy` for a shell
    call) from a Codex payload: the call Claude Code's guard reads, with the project root found from `cwd`."""
    command, cwd = _shell_call(data)
    claude = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
    env = dict(env)
    env.setdefault("CLAUDE_PROJECT_DIR", cwd)
    env["PWD"] = cwd
    return cc.to_call(name, claude, json.dumps(claude), env)


def _core(guard, claude, env):
    """Claude Code's adapter's decision for guard `guard` on the Claude-shaped payload (claude_code.main's steps), added
    to the audit log."""
    hook = cc.HOOKS[guard]
    call = None
    try:
        try:
            call = cc.to_call(guard, claude, json.dumps(claude), env)
        except cc.PayloadError as e:
            decision = cc._unreadable(hook, e)
        except errors.GuardError as e:  # the engines record unreadable (0052 contract 5), as in claude_code.main
            decision = port.from_error(e, hook)
        else:
            raw_tool = cc._subst(cc._jq(claude.get("tool_name")))
            decision = port.decide(call, rules={} if not cc._known_tool(guard, raw_tool) else None)
    except Exception as e:  # noqa: BLE001 - anything outside decide() fails closed, as in claude_code.main
        decision = port.internal(e, hook)
    cc.log_decision(actor[0], env.get("CLAUDE_PROJECT_DIR") or ".", hook, call, decision, env)
    return decision


def _gate(event, claude, root):
    """`sdlc hook pre-bash|pre-edit` on the Claude-shaped payload, run in-process through cli_hooks.dispatch (its
    backstop, crash handling and messages included), as engine.sh runs it: pre-edit only in an initialized repo.
    The gate guard judges project code by `root`, the adapter's project root (the payload's `cwd`'s repo), not by the
    repo of a directory the command `cd`s to (0052 review round 1, F-1): set for this call only, as a context
    variable, so nothing else (the environment, `G-SCAF-01`'s session check) changes. Returns (status, message)."""
    from .. import cli, cli_hooks

    if event != "pre-bash" and not cli.initialized(Path(root)):
        return 0, ""
    from ..guards.bounds import _SESSION_ROOT

    saved = sys.stdin, sys.stdout, sys.stderr
    with tempfile.TemporaryFile("w+", encoding="utf-8", errors="surrogateescape") as err:
        token = _SESSION_ROOT.set(root)
        try:
            sys.stdin, sys.stdout, sys.stderr = io.StringIO(json.dumps(claude)), io.StringIO(), err
            status = cli_hooks.dispatch(event, actor[0], root)
        finally:
            sys.stdin, sys.stdout, sys.stderr = saved
            _SESSION_ROOT.reset(token)
        err.seek(0)
        message = err.read()
    if status not in (0, 2):  # engine.sh: any other status of a pre-* event is a closed block
        return 2, (
            f"BLOCKED [G-FAIL-04] by zouj-ai-sdlc: the state engine failed to run (exit {status}), so the guard "
            "fails closed.\nProcedure: tell the human. They can fix the engine (python3 >= 3.9 required) or unbind "
            "Codex's hooks. (details: `sdlc why G-FAIL-04`)\n"
        )
    return status, message


def _judge_shell(command, cwd, root):
    """A shell command as Claude Code's Bash hooks judge it: guard-bash, guard-deploy, then the gate guard."""
    claude = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd, "hook_event_name": "PreToolUse"}
    env = _env(root, cwd)
    for guard in ("bash", "deploy"):
        d = _core(guard, claude, env)
        if not d.allowed:
            raise Blocked(d.message(), logged=True)
    status, message = _gate("pre-bash", claude, root)
    if status:
        raise Blocked(message, logged=True)


def _judge_write(path, content, cwd, root):
    """A file write as Claude Code's Write hooks judge it: guard-files, guard-tests, then the gate's pre-edit."""
    claude = {"tool_name": "Write", "tool_input": {"file_path": path, "content": content}, "cwd": cwd,
              "hook_event_name": "PreToolUse"}
    env = _env(root, cwd)
    for guard in ("files", "tests"):
        d = _core(guard, claude, env)
        if not d.allowed:
            raise Blocked(d.message(), logged=True)
    status, message = _gate("pre-edit", claude, root)
    if status:
        raise Blocked(message, logged=True)


def _patch_refused(rule, reason):
    bound = rule == "G-FAIL-03"
    return Decision.block(
        rule,
        HOOK,
        f"the apply_patch can't be judged ({reason}), so it fails closed.",
        "split the patch (1 MiB of patch, 16 MiB per updated file, paths under 4,096 bytes)." if bound else
        "write a well-formed patch (*** Begin Patch … *** End Patch) whose hunks match the current files, or "
        "make the change another way.",
    ).message()


def _read_file(path, name):
    try:
        if os.path.islink(path) or not os.path.isfile(path):
            raise PatchError("G-FAIL-02", f"'{name}' to update or delete isn't an existing regular file")
        if os.path.getsize(path) > MAX_FILE:
            raise PatchError("G-FAIL-03", f"'{name}' is over 16 MiB")
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "surrogateescape")
    except OSError as e:
        raise PatchError("G-FAIL-02", f"'{name}' can't be read: {e.strerror}") from None


def _identity(path, name, seen):
    """The file's canonical path, after checking that no earlier operation of the patch named the same file: by its
    real path (links, `..`, absolute or relative) and, for a file that exists, by device and inode (a hard link;
    round 2, R2-1)."""
    real = os.path.realpath(path)
    keys = [real]
    try:
        st = os.stat(path)
        keys.append((st.st_dev, st.st_ino))
    except OSError:
        pass
    for key in keys:
        if key in seen:
            raise PatchError("G-FAIL-02", f"'{name}' is the same file as '{seen[key]}', named earlier in the patch")
    for key in keys:
        seen[key] = name
    return real


def _judge_patch(text, cwd, root):
    """Every operation of a Codex patch, judged in order (spec R-4): Add and Update as a Write of the file's whole new
    text, Move as a Write of the destination and an `rm` of the source, Delete as an `rm`. The whole patch is read
    first: a patch that can't be read or applied blocks before anything is judged. Each operation reads the text the
    earlier ones left, as Codex applies them in order (round 2, R2-1), and no file may be named twice."""
    calls = []
    seen = {}
    state = {}  # real path -> the text earlier operations left, or None when they removed the file

    def current(path, real, name):
        if real in state:
            if state[real] is None:
                raise PatchError("G-FAIL-02", f"'{name}' was removed earlier in the patch")
            return state[real]
        return _read_file(path, name)

    try:
        for op in parse(text):
            _check_deadline()
            path = os.path.join(cwd, op.path)
            real = _identity(path, op.path, seen)
            if op.kind == "add":
                if state.get(real) is not None or (real not in state and os.path.lexists(path)):
                    raise PatchError("G-FAIL-02", f"'{op.path}' to add exists already")
                state[real] = op.content
                calls.append(("write", path, op.content))
            elif op.kind == "delete":
                current(path, real, op.path)
                state[real] = None
                calls.append(("rm", op.path, None))
            else:
                new = apply_hunks(current(path, real, op.path), op.hunks, op.path, _check_deadline)
                if op.move_to is not None:
                    dest = os.path.join(cwd, op.move_to)
                    state[_identity(dest, op.move_to, seen)] = new
                    state[real] = None
                    calls.append(("write", dest, new))
                    calls.append(("rm", op.path, None))
                else:
                    state[real] = new
                    calls.append(("write", path, new))
    except PatchError as e:
        raise Blocked(_patch_refused(e.rule, e.reason)) from None
    for kind, path, content in calls:
        try:
            _check_deadline()
        except PatchError as e:
            raise Blocked(_patch_refused(e.rule, e.reason)) from None
        if kind == "write":
            _judge_write(path, content, cwd, root)
        else:
            _judge_shell("rm -- " + shlex.quote(path), cwd, root)


def _shell_patch(command):
    """The patch text of a shell `apply_patch` (a heredoc, or one argument), None when the command can't run
    apply_patch, else a block: an apply_patch the adapter can't read (spec R-3; round 1, R1-1, R1-2; round 2)."""
    if not _runs_apply_patch(command):
        return None
    m = _HEREDOC_RE.match(command)
    if m and (m.group(1) or not _EXPANDS_RE.search(m.group(3) or "")):
        return m.group(3) or ""
    m = _SINGLE_RE.match(command)
    if m:
        return m.group(1)
    m = _DOUBLE_RE.match(command)
    if m and not _EXPANDS_RE.search(m.group(1)):
        return m.group(1)
    if _pure_search(command):
        return None
    raise Blocked(_refused(
        "the command can run apply_patch in a form the guard can't read, so it fails closed.",
        "run apply_patch alone, as `apply_patch <<'EOF'` … `EOF` or with the patch as its one single-quoted "
        "argument, or use the apply_patch tool.",
    ).message())


def _patch_text(data):
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise PayloadError(f"tool_input is a {type(ti).__name__}, not an object")
    for key in ("command", "input"):
        if key in ti:
            return _string(ti, key, "tool_input")
    raise PayloadError("tool_input has no patch text (command or input)")


def _pre_tool_use(data):
    tool = _string(data, "tool_name")
    if tool in SHELL_TOOLS:
        command, cwd = _shell_call(data)
        root = _root(data["cwd"])
        why = _worktree_refusal(command)
        if why:
            raise Blocked(_refused(
                f"the command {why}: core.worktree would move the work tree the Codex hooks run their launcher "
                "from, so it is refused.",
                "leave core.worktree to the human; run git from the work tree it belongs to.",
            ).message())
        why = _nested_repository_refusal(command, cwd, root)
        if why:
            raise Blocked(_refused(
                f"the command {why}: a nested repository would be the top level the Codex hooks run their launcher "
                "from inside it, so it is refused.",
                "create the repository outside this one, or ask the human to.",
            ).message())
        _judge_shell(command, cwd, root)
        argv = data["tool_input"].get("command")
        if isinstance(argv, list) and len(argv) == 2 and os.path.basename(argv[0]) in ("apply_patch", "applypatch"):
            text = argv[1]  # no shell reads an argv command: the patch is the argument as given
        else:
            text = _shell_patch(command)
        if text is not None:
            _judge_patch(text, cwd, root)
        return
    if tool in PATCH_TOOLS:
        text = _patch_text(data)
        root = _root(data["cwd"])
        _judge_patch(text, data["cwd"], root)
        return
    if tool.startswith("mcp__"):  # Claude Code's `mcp__.*deploy.*` matcher runs guard-deploy; its rule allows the rest
        root = _root(data["cwd"])
        claude = {"tool_name": tool, "tool_input": data.get("tool_input"), "cwd": data["cwd"],
                  "hook_event_name": "PreToolUse"}
        d = _core("deploy", claude, _env(root, data["cwd"]))
        if not d.allowed:
            raise Blocked(d.message(), logged=True)
        return
    raise Blocked(_refused(
        f"the Codex tool '{tool}' isn't one the guards can judge, so it fails closed.",
        "tell the human; `.codex/hooks.json` sends only shell, apply_patch and MCP tools to the guards.",
    ).message())


_raw = [""]  # the payload as read, for _warn_fallback


def _read():
    stream = getattr(sys.stdin, "buffer", None)
    _raw[0] = stream.read().decode("utf-8", "surrogateescape") if stream is not None else sys.stdin.read()
    return _raw[0]


def _warn_fallback(route, say=cc._emit):
    """After the event's own output: a launcher written before 0.8, which names no version, may have run the first
    python3 on PATH (0053 contract 13). A recorded launcher never does. OpenCode's adapter uses it too."""
    if integration_version[0] is not None or os.access(SYSTEM_PYTHON, os.X_OK):
        return
    try:
        data = json.loads(_raw[0])
        root = _root(data["cwd"])
    except Exception:  # noqa: BLE001 - an unreadable payload names no session: the warning shows
        data = root = None
    warning = fallback_warning(route, root, data)
    if warning:
        say(warning + "\n")


def _version_warning(verdict, place):
    """compat.once() for the session the payload names: "" when the versions are equal. OpenCode's adapter uses it too."""
    if verdict.level == "ok":
        return ""
    try:
        data = json.loads(_raw[0])
        session = data.get("session_id", data.get("sessionID"))
    except Exception:  # noqa: BLE001 - an unreadable payload names no session: the warning shows
        session = None
    return compat.once(verdict, actor[0], place, session)


def _parse(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as e:
        raise PayloadError(f"not JSON: {e}") from None
    if not isinstance(data, dict):
        raise PayloadError(f"expected a JSON object, got {type(data).__name__}")
    return data


def _mismatched(verdict):
    """(2, message) of a guarded call whose launcher and engine don't match (0059 R-3). Before any other rule, a payload
    that can't be read included: an engine of another version may misread the call. OpenCode's adapter uses it too."""
    try:
        data = _parse(_read())
    except Exception:  # noqa: BLE001 - only the tool's name for the log is lost
        data = None
    message = compat.blocked(verdict, HOOK).message()
    _log_refusal(data, message)
    return 2, message


def _guard_main():
    data = None
    try:
        try:
            data = _parse(_read())
            cwd = _string(data, "cwd")
            if not os.path.isabs(cwd):
                raise PayloadError("cwd is not an absolute path")
            os.chdir(cwd)
            _deadline[0] = time.monotonic() + DEADLINE_SECONDS
            _pre_tool_use(data)
            return 0, ""
        except PayloadError as e:
            message = _unreadable(e).message()
    except Blocked as b:
        message = b.message
        if b.logged:
            return 2, message
    except Exception as e:  # noqa: BLE001 - anything else fails closed
        message = port.internal(e, HOOK).message()
    _log_refusal(data, message)
    return 2, message


MARKED = {"claude": "Claude Code", "opencode": "OpenCode"}  # approvals.agent_marker()'s answers


def _marked(marker, match):
    """What the human reads when a phrase arrives under another harness's marker (0057 contract 4)."""
    kind, ident = match.group(1).lower(), match.group(2) or "NNNN"
    return (
        f"zouj-ai-sdlc gate NOT opened. This Codex session carries the marker of {MARKED[marker]}, so the engine can't "
        "tell your phrase from an agent's, and nothing was approved. "
        f"Run `sdlc approve {ident} {kind}` in a terminal of your own, or start Codex from one."
    )


def _say(text):
    """A UserPromptSubmit response: `text` for the model and, as systemMessage, for the human."""
    inner = {"hookEventName": "UserPromptSubmit", "additionalContext": text}
    return json.dumps({"hookSpecificOutput": inner, "systemMessage": text})


def _prompt_main(verdict):
    """(stdout, stderr) of user-prompt-submit: an `Intent|Spec|Plan Approved [NNNN]` typed as the whole prompt is
    approved by cli_hooks.hook_prompt's approval branch (approvals.approve, via="prompt"); its message is shown to the
    human as systemMessage too. `/zouj-ai-sdlc:setup` and every other prompt pass untouched, as does an error: it
    approves nothing and never blocks the prompt (spec R-6, R-7). Under Claude Code's or OpenCode's marker nothing is
    approved (0057 R-3): one of their agents may have started this Codex, or run the launcher by hand. Nor is anything
    when the launcher comes from another version (0059 R-3)."""
    try:
        from .. import cli, cli_hooks

        data = _parse(_read())
        prompt = data.get("prompt")
        match = cli.APPROVE_RE.match(prompt) if isinstance(prompt, str) else None
        if not match:
            return "", ""
        cwd = _string(data, "cwd")
        if not os.path.isabs(cwd) or not os.path.isdir(cwd):
            raise PayloadError(f"cwd {cwd!r} is not an existing absolute directory")
        root = _root(cwd)
        warning = cc.location_warning(root, os.environ)
        if warning:  # an approval is never made by an engine the agent can change (0053 contract 7)
            return "", warning
        marker = cli.approvals.agent_marker()
        if marker and cli.initialized(Path(root)):
            return _say(_marked(marker, match)), ""
        if verdict.level == "block" and cli.initialized(Path(root)):
            return _say(compat.refused(verdict, match.group(1).lower(), match.group(2))), ""
        os.environ["CLAUDE_PROJECT_DIR"] = root
        os.chdir(root)
        saved = sys.stdout
        try:
            sys.stdout = io.StringIO()
            cli_hooks.hook_prompt({"prompt": prompt, "cwd": cwd})
            out = sys.stdout.getvalue()
        finally:
            sys.stdout = saved
        if not out.strip():
            return "", ""
        response = json.loads(out)
        response["systemMessage"] = response["hookSpecificOutput"]["additionalContext"]
        return json.dumps(response), ""
    except Exception as e:  # noqa: BLE001 - an approval that fails approves nothing; the prompt goes on
        return "", f"zouj-ai-sdlc user-prompt-submit hook error: {e}; nothing was approved.\n"


def _stop_main():
    """(status, message) of stop: stop-verify as Claude Code runs it (claude_code._inner_main), from the project root
    found from the payload's cwd. A second consecutive stop (`stop_hook_active`) passes before anything else."""
    try:
        raw = _read()
        if cc._second_stop(raw):
            return 0, ""
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError):
            data = None
        cwd = data.get("cwd") if isinstance(data, dict) else None
        if isinstance(cwd, str) and os.path.isabs(cwd):
            os.chdir(_root(cwd))
        warning = cc.location_warning(os.getcwd(), os.environ)
        if warning:
            return 0, warning
        return cc._inner("stop-verify", os.environ)
    except Exception as e:  # noqa: BLE001 - a crash blocks once, with the reason
        return 2, cc._inner_failed(e, "stop-verify").message()


integration_version = [None]  # the version the launcher was written by, or None (a pre-F2 one)
ARGS_PROBLEM = "the launcher passed arguments this engine doesn't know"
ARGS_FIX = "run sdlc repair in your own terminal"
ARGS_WARNING = f"zouj-ai-sdlc: warning: {ARGS_PROBLEM}; {ARGS_FIX}.\n"


def _launcher_args(argv):
    """(event, known, verdict) of a launcher's arguments (0053 contract 3): `[event]`, or `[event, "--launcher-version",
    v]`, whose version is kept in `integration_version`; `known` false for anything else. The verdict (0059) is on the
    version, one that is missing or can't be read included. OpenCode's adapter uses it too."""
    integration_version[0] = None
    rest = list(argv[1:])
    known = not rest or (len(rest) <= 2 and rest[0] == "--launcher-version")
    readable = not rest or (len(rest) == 2 and bool(re.fullmatch(VERSION, rest[1])))
    if known and rest and readable:
        integration_version[0] = rest[1]
    verdict = compat.launcher(actor[0], integration_version[0], readable) if known else compat.Verdict("ok")
    return (argv[0] if argv else ""), known, verdict


def main(argv):
    actor[0], _raw[0] = "codex", ""
    event, known, verdict = _launcher_args(argv)
    status = _main(event, known, verdict)
    if event == "stop" or (event == "pre-tool-use" and verdict.level == "warn"):  # a block has said it already
        cc._emit(_version_warning(verdict, "call"))
    _warn_fallback("codex")
    return status


def _main(event, known, verdict):
    if not known and event in ("user-prompt-submit", "stop"):
        cc._emit(ARGS_WARNING)
    if event == "user-prompt-submit":
        out, err = _prompt_main(verdict)
        warning = "" if compat.RULE in out else _version_warning(verdict, "prompt").strip()
        if warning:  # where Codex shows the human a hook's message; a refused approval has said it already
            response = json.loads(out) if out else {}
            said = response.get("systemMessage")
            response["systemMessage"] = f"{said}\n{warning}" if said else warning
            out = json.dumps(response)
        if out:
            print(out)
        if err:
            cc._emit(err)
        return 0
    if event == "stop":
        status, message = _stop_main()
        cc._emit_bytes(message)
        return status
    if event == "pre-tool-use":
        from . import blocking_capable

        if not blocking_capable(CAPABILITIES, event):  # never false as declared; kept as claude_code.main does
            status, message = cc.encode_decision(_refused(
                f"the Codex event '{event}' does not declare native synchronous blocking, so the guard fails closed.",
                "tell the human; use an event whose harness can apply a block before the requested tool runs."))
        elif not known:
            status, message = cc.encode_decision(_refused(f"{ARGS_PROBLEM}, so the guard fails closed.", f"{ARGS_FIX}."))
            _log_refusal(None, message)
        elif verdict.level == "block":
            status, message = _mismatched(verdict)
        else:
            status, message = _guard_main()
    else:
        status, message = cc.encode_decision(_unreadable(f"unknown event {event!r}"))
        _log_refusal(None, message)
    if message:
        cc._emit(message if message.endswith("\n") else message + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
