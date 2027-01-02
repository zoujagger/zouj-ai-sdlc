"""`sdlc`: the zouj-ai-sdlc state engine. Run `sdlc help` for commands.

Exit codes: 0 ok · 1 error or validation failure · 2 hook block (PreToolUse/PostToolUse feed stderr to Claude).
"""

import datetime
import json
import os
import pwd
import re
import shutil
import stat
import sys
from pathlib import Path

from . import asset_resources
from . import approvals, guards
from . import artifacts as A
from .machine import (
    KINDS,
    ASSETS,
    SCHEMAS,
    active_dir,
    config,
    evaluate,
    find_dir,
    git,
    glob_hit_ci,
    globs,
    initialized,
    intent_dirs,
    project_root,
)
from .schema import validate

TEMPLATES = ASSETS / "templates"
APPROVE_RE = re.compile(r"^\s*(intent|spec|plan)\s+approved(?:\s+(\d{1,4}))?\s*[.!]?\s*$", re.I)
# The human's whole prompt `/zouj-ai-sdlc:setup solo|team` sets a repo's first profile (setup.set_first_profile).
# Claude Code hands UserPromptSubmit a typed skill command as typed. Qualified only: a bare `/setup` may be another
# plugin's skill. The name is matched in any case; the command exactly. Only spaces around it, as the engine.sh
# pre-filter sees them (a newline or a tab arrives there JSON-escaped), so a fresh repo and an initialized one agree.
PROFILE_RE = re.compile(r"^ */zouj-ai-sdlc:setup +([A-Za-z0-9_-]+) *\Z")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HUMAN_ONLY = (
    "refusing: this is a human gate and it is running inside Claude Code. Run it in your own terminal, "
    "or type the approval phrase (e.g. `Plan Approved 0001`) in the Claude prompt."
)
HUMAN_ONLY_OPENCODE = (  # 0040 R-7: OpenCode accepts no typed approval phrase
    "refusing: this is a human gate and it is running inside an OpenCode session (OPENCODE=1). Run it in your own "
    "terminal; approvals typed in OpenCode are not accepted."
)


def human_only():
    """The refusal for the agent marker that is set: OpenCode's when only `OPENCODE=1` is."""
    return HUMAN_ONLY_OPENCODE if approvals.agent_marker() == "opencode" else HUMAN_ONLY


USAGE = """usage: sdlc <command> [args]
  --version, -V              print the engine version (zouj-ai-sdlc X.Y.Z)

Lifecycle (any user or agent)
  status [id] [--json]       state card for an intent (default: active), or a table of all intents
  next [id]                  the exact next step
  new <slug> [--title T]     state 1: create .aiops/NNNN-slug/intent.md (Draft) and make it active
  draft <id> spec|plan|review  create the next artifact from its template (only when its input is approved)
  use <id>                   make an intent the active one (branch names feat/NNNN-* win over this)
  validate [id] [--all] [--ci] [--base REF]  check artifacts against schemas/; --ci also audits approval
                             commits (profile, roles and config read from REF when given)
  lock                       /fix: lock test files after the human approved the failing test
  init [--stack python|node|go] [--with PARTS] [--force]   scaffold this repo: the core files (.aiops/, Makefile
                             contract, CI audit, REVIEW.md), plus opt-in PARTS (review, maintain, deploy,
                             governance, issues, dsl, gitlab; comma-separated, or all: every part but dsl and gitlab)
  setup [--profile solo|team] [--stack S] [--with PARTS] [--dry-run] [--yes]   guided, rerunnable setup
  feedback                   issue links and a doctor summary to paste (sends nothing)
  list-installed             what the plugin installed here: current, stale, modified, missing, unmanaged
  repair [--dry-run] [--yes] restore missing managed files (never a modified one)
  upgrade [--dry-run] [--yes]  bring the scaffold to this plugin version: stale files replaced (diff shown),
                             modified ones kept except the CI ref, every ref pinned to a full sha, migrations listed
  why <id>                   explain a block (e.g. `sdlc why G-ENV-03`): reason, stage, safe alternative
  where                      print the sdlc command for your own terminal (absolute paths, no PATH lookup)
  doctor                     check tools and wiring
  bind <harness> [--dry-run]  add or refresh harness guidance (claude|codex|gemini|opencode)
  unbind <harness>           remove only this engine-managed harness guidance
  hook <event>               internal harness hook dispatch (called by the plugins and launchers)

Human only (refused inside Claude Code, and under `OPENCODE=1`)
  uninstall [--yes]          remove the plugin's unmodified scaffold files (never .aiops/NNNN-*); --dry-run: anyone
  approve <id> intent|spec|plan   open a gate (same as typing `Plan Approved NNNN` in the prompt)
  close <id>                 close an intent without implementing it
  unlock                     release the /fix test lock
"""


def out(msg, stream=None):
    print(msg, file=stream or sys.stdout)  # looked up at call time, so redirect_stdout can capture it


def _root():
    return project_root()


def _arm_backstop(seconds):
    """Compatibility wrapper for callers of the legacy hook helper."""
    from .cli_hooks import _arm_backstop as arm_backstop

    return arm_backstop(seconds)


def _need_init(root):
    if not initialized(root):
        out(f"{root} is not initialized for zouj-ai-sdlc. Run: sdlc init", sys.stderr)
        sys.exit(1)


def _resolve(root, ident):
    d = find_dir(root, ident) if ident else active_dir(root)
    if d is None:
        out(
            f"no intent {ident!r} in .aiops/"
            if ident
            else "no active intent. Run sdlc status, then sdlc use <id> to select an intent.",
            sys.stderr,
        )
        sys.exit(1)
    return d


def card(root, st):
    gates = " · ".join(f"{k} {'✓' if v else '…'}" for k, v in st.gates.items())
    branch = git(root, "branch", "--show-current") or "detached"
    mode = {1: " (read-only)", 2: " (read-only)", 3: " (read-only)", 4: " (autonomous)", 5: " (final human gate)"}
    return "\n".join(
        [
            f"## zouj-ai-sdlc · intent {st.dir.name} · branch {branch}",
            f"- State: {st.state} {st.name}{mode.get(st.state, '')}: {st.detail}",
            f"- Gates: {gates} · Steps: {st.steps_done}/{st.steps_total} · Deviations: {st.deviations}"
            f" · Open questions: {st.open_questions}",
            f"- Waiting on: {st.waiting_on} · Next: {st.next}",
            *terminal_lines(root, st),
        ]
    )


def terminal_lines(root, st=None):
    """Show terminal setup choices until a profile is selected, and a repository from another version (0059 R-7)."""
    from . import compat, lifecycle, setup

    versions = compat.card_line(root)
    versions = [versions] if versions else []
    if setup.no_profile_yet(root, history=False)[0]:  # files only: no history walk on every status (0007 r6)
        return [
            f"- Your terminal: {lifecycle.human_command()}",
            "- No profile chosen yet. In your terminal, run sdlc setup --profile solo or sdlc setup --profile team. "
            "First-profile setup refuses if a gate was ever opened here.",
            *versions,
        ]
    return versions


def cmd_where(root, args):
    """Print the sdlc command for the human's own terminal. `sdlc` is on PATH only inside Claude Code; the commands
    only a human may run need absolute paths. Reads nothing from the repo and starts no process."""
    from . import lifecycle

    if args:
        out("usage: sdlc where   (prints the sdlc command for your own terminal; it takes no arguments)", sys.stderr)
        return 1
    cmd = lifecycle.human_command()
    out(f"""{cmd}
Run it in your own terminal for the human-only commands (they are refused inside Claude Code):
  … setup --profile solo|team           set or change how approvals are proven
  … approve <id> intent|spec|plan        open a gate (as typing `Plan Approved NNNN` does)
  … close <id>      … unlock
  … uninstall --dry-run, then … uninstall""")
    return 0


def cmd_status(root, args):
    _need_init(root)
    status = _status(root, args)
    if "--json" not in args:  # a harness bound here with no launcher runs no guard, and says nothing (0053 flag 4)
        from . import lifecycle

        for ok, msg, _fix in lifecycle.launcher_rows(root):
            if ok is False:
                out(f"! {msg}")
    return status


def _status(root, args):
    as_json = "--json" in args
    ids = [a for a in args if not a.startswith("--")]
    if ids or active_dir(root):
        st = evaluate(root, _resolve(root, ids[0] if ids else None))
        out(json.dumps(st.as_dict(), indent=2) if as_json else card(root, st))
        return 0
    rows = [evaluate(root, d) for d in intent_dirs(root)]
    if as_json:
        out(json.dumps([r.as_dict() for r in rows], indent=2))
        return 0
    pending = "\n".join(terminal_lines(root))  # a human step pending with no intent active (0007 AC-10)
    if not rows:
        out("No intents yet. Start one: sdlc new <slug>")
        if pending:
            out(pending)
        return 0
    out("| Intent | State | Detail | Next |\n|---|---|---|---|")
    for r in rows:
        out(f"| {r.dir.name} | {r.state} {r.name} | {r.detail} | {r.next} |")
    if pending:
        out(pending)
    return 0


def cmd_next(root, args):
    _need_init(root)
    out(evaluate(root, _resolve(root, args[0] if args else None)).next)
    return 0


DOMAIN_DSL_SECTION = """## Domain DSL
<!-- The dsl part is active (a domain/*.dsl.json file exists or install-state names dsl), so this section is
     required. Model first: name the domain/<name>.dsl.json files this change adds or edits and what they declare
     (state machines, rules, workflows); the Data model and API contracts below follow from them. A purely technical or UI change writes
     `No domain changes` and the reason. The format is in domain/README.md. -->
<The domain model files this change adds or edits, and what they declare>
"""


def _render(kind, ident, title):
    text = asset_resources.read_text(f"templates/artifacts/{kind}.md")
    return (
        text.replace("NNNN", ident).replace("YYYY-MM-DD", datetime.date.today().isoformat()).replace("<Title>", title)
    )


def _set_active(root, d):
    state = root / ".aiops" / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "active").write_text(d.name[:4] + "\n")


def cmd_new(root, args):
    _need_init(root)
    if not args or not SLUG_RE.match(args[0]):
        out('usage: sdlc new <kebab-slug> [--title "Title"]', sys.stderr)
        return 1
    slug = args[0]
    title = args[args.index("--title") + 1] if "--title" in args[:-1] else slug.replace("-", " ").capitalize()
    last = max((int(d.name[:4]) for d in intent_dirs(root)), default=0)
    ident = f"{last + 1:04d}"
    d = root / ".aiops" / f"{ident}-{slug}"
    d.mkdir(parents=True)
    (d / "intent.md").write_text(_render("intent", ident, title))
    _set_active(root, d)
    out(
        f"Created .aiops/{d.name}/intent.md (Draft), now the active intent.\n"
        f"Suggested branch: git switch -c feat/{ident}-{slug}"
    )
    return 0


def cmd_draft(root, args):
    _need_init(root)
    if len(args) < 2 or args[1] not in ("spec", "plan", "review"):
        out("usage: sdlc draft <id> spec|plan|review", sys.stderr)
        return 1
    d, kind = _resolve(root, args[0]), args[1]
    if (d / f"{kind}.md").exists():
        out(f".aiops/{d.name}/{kind}.md already exists")
        if kind == "review":
            out(f"Run sdlc status {d.name[:4]}.")
        return 0
    req = SCHEMAS[kind]["requires"]
    ok, why = approvals.gate(d, req)
    if not ok:
        out(f"cannot draft {kind}.md: {req}.md is not approved ({why}).", sys.stderr)
        return 1
    title = A.parse((d / "intent.md").read_text()).get("title") or d.name[5:]
    text = _render(kind, d.name[:4], title)
    from .lifecycle import dsl_active

    if kind == "spec" and dsl_active(root):  # 0012 R-7: the domain model comes before the Data model
        text = text.replace("\n## Data model\n", "\n" + DOMAIN_DSL_SECTION + "\n## Data model\n", 1)
    (d / f"{kind}.md").write_text(text)
    out(f"Created .aiops/{d.name}/{kind}.md from the template.")
    if kind == "review":
        out(f"Review the changes for intent {d.name[:4]} and record the verdict in review.md.")
    return 0


def cmd_use(root, args):
    _need_init(root)
    d = _resolve(root, args[0] if args else None)
    _set_active(root, d)
    out(f"Active intent: {d.name}")
    return 0


def cmd_validate(root, args):
    _need_init(root)
    ci = "--ci" in args
    base = None
    if "--base" in args:
        i = args.index("--base")
        base = args[i + 1] if i + 1 < len(args) else ""
        if not base.strip():
            out("--base needs a commit or branch (the target branch: the trust anchor for signers)", sys.stderr)
            return 1
    ids = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--base")]
    trust_warnings = []
    made = []

    def forge():
        """The CI's forge (0030 R-4: AIOPS_FORGE, else GITLAB_CI / GITHUB_ACTIONS), built once and only when a team
        audit needs a review (0029: no import otherwise)."""
        if not made:
            from .forges import select

            made.append(select(os.environ))
        return made[0]

    dirs = (
        intent_dirs(root)
        if "--all" in args or not ids and not active_dir(root)
        else [_resolve(root, ids[0] if ids else None)]
    )
    failed = 0
    for d in dirs:
        for kind in KINDS:
            if not (d / f"{kind}.md").exists():
                continue
            errors, warnings = validate(d, kind)
            if ci and kind != "review":
                errors += approvals.audit(root, d, kind, base=base, warnings=trust_warnings, forge=forge)
            for e in errors:
                out(f"✗ .aiops/{d.name}/{kind}.md: {e}")
            for w in warnings:
                out(f"! .aiops/{d.name}/{kind}.md: {w}")
            failed += bool(errors)
    for w in dict.fromkeys(trust_warnings):
        out(f"! {w}")
    if ci:
        failed += _allowance_errors(root, base)
    out(f"validate: {len(dirs)} intent(s), {failed} artifact(s) with errors")
    return 1 if failed else 0


def _allowance_errors(root, base):
    """CI: refused allowed-commands entries (rules.allowance_problems), in the change itself and, with --base, on
    the target branch. The hooks ignore such entries; CI makes them visible before and after the merge."""
    from . import rules

    f = root / rules.ALLOWANCES
    if f.is_symlink():
        out(f"✗ {rules.ALLOWANCES} is a symlink; it must be a regular file (the hooks ignore it)")
        return 1
    sources = [(rules.ALLOWANCES, f.read_text() if f.is_file() else None)]
    if base:
        sources.append((f"{base}:{rules.ALLOWANCES}", git(root, "show", f"{base}:{rules.ALLOWANCES}")))
    n = 0
    for where, text in sources:
        for p in rules.allowance_problems(text or ""):
            out(f"✗ {where}: {p}")
            n += 1
    return n


def _confirm(question):
    print(question, end="", flush=True)
    try:
        return input().strip().lower() in ("y", "yes")
    except EOFError:
        print()
        return False


def cmd_legacy_approvals(root, args):
    """Retired in 0.5.0 (0029): approvals are no longer signed, so there is no legacy list to keep."""
    out(
        "`sdlc legacy-approvals` was retired in 0.5.0: approvals are no longer signed, so CI keeps no legacy list. "
        "Delete .aiops/config/legacy-approvals in a reviewed change (`sdlc doctor` lists it). "
        "This notice is removed in 0.8.0.",
        sys.stderr,
    )
    return 1


def cmd_approve(root, args):
    if approvals.running_under_agent():
        out(human_only(), sys.stderr)
        return 1
    _need_init(root)
    if len(args) < 2 or args[1] not in ("intent", "spec", "plan"):
        out("usage: sdlc approve <id> intent|spec|plan", sys.stderr)
        return 1
    ok, msg = approvals.approve(root, _resolve(root, args[0]), args[1], via="cli")
    out(msg, sys.stdout if ok else sys.stderr)
    _say_versions(root)
    return 0 if ok else 1


def _say_versions(root):
    """Every version mismatch and an unrecorded engine, on stderr: this is the human's terminal, so nothing is refused
    for them, and nothing here changes the result (0059 R-11, R-12)."""
    from . import compat, lifecycle

    versions = compat.repository(root)
    if versions.level != "ok":
        out(compat.warning(versions, calls=False).rstrip("\n"), sys.stderr)
    try:
        missing = compat.unrecorded(os.environ.get("HOME", ""))
        lines = lifecycle.version_rows(root) + ([f"{missing[0]}. Fix: {missing[1]}."] if missing else [])
    except Exception as e:  # noqa: BLE001 - the gate's result is already decided
        lines = [f"the engines' versions can't be compared ({type(e).__name__}: {e})"]
    for line in lines:
        out(f"zouj-ai-sdlc: warning: {line}", sys.stderr)


def cmd_close(root, args):
    if approvals.running_under_agent():
        out(human_only(), sys.stderr)
        return 1
    _need_init(root)
    ok, msg = approvals.close(root, _resolve(root, args[0] if args else None))
    out(msg)
    return 0 if ok else 1


def cmd_lock(root, args):
    _need_init(root)
    state = root / ".aiops" / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "test-lock").write_text(datetime.datetime.now().isoformat() + "\n")
    out("Test lock set: test files are read-only until `make check` is green (the Stop hook releases it).")
    return 0


def cmd_unlock(root, args):
    if approvals.running_under_agent():
        out(human_only(), sys.stderr)
        return 1
    (root / ".aiops" / "state" / "test-lock").unlink(missing_ok=True)
    out("Test lock released.")
    return 0


CONTRACT_TARGETS = ("format", "lint", "typecheck", "test", "build")
UNSAFE_RECIPE_RE = re.compile(r"[\x00-\x1f\x7f]")


def safe_recipe(target, cmd):
    """cmd, checked to stay one recipe line of a contract target, else ValueError (0009 R-8): no control character
    (a newline would start a new recipe or rule), not empty, and not led by a tab, `-` or `@` (make prefixes)."""
    if target not in CONTRACT_TARGETS:
        raise ValueError(f"{target!r} is not a contract target ({', '.join(CONTRACT_TARGETS)})")
    if not isinstance(cmd, str) or not cmd.strip() or UNSAFE_RECIPE_RE.search(cmd) or cmd[0] in "\t -@":
        raise ValueError(f"unsafe recipe for {target}: {cmd!r}")
    return cmd


def parse_recipes(text):
    """{target: command} from a templates/stacks/*.recipes text: stacks.parse_recipes, the one parser."""
    from . import stacks

    return stacks.parse_recipes(text)


def preset_recipes(stack):
    """The recipes of the running plugin's templates/stacks/<stack>.recipes."""
    from . import stacks

    return stacks.preset(stack)


def wire(src, recipes):
    """(src, wired targets): the Makefile text with recipes ({target: command}) in place of the "not configured"
    stubs. Every command is checked first (safe_recipe): one bad value refuses the whole call."""
    for target, cmd in recipes.items():
        safe_recipe(target, cmd)
    wired = []
    for target, cmd in recipes.items():
        src, n = re.subn(
            rf'^\t@echo "\[{target}\] not configured - edit Makefile"$',
            "\t" + cmd.replace("\\", "\\\\"),
            src,
            flags=re.M,
        )
        if n:
            wired.append(target)
    return src, wired


def detect_stack(root, choice=None):
    """The stacks.Detection for a --stack choice (None or "auto": detect; a kind: forced), or None for "none"."""
    from . import stacks

    if choice == "none":
        return None
    return stacks.detect(root, None if choice in (None, "auto") else choice)


def wire_mode(root, makefile_created, stub):
    """How setup/init treat the Makefile (review round 2, the human's choice): "wire" when the human runs them and
    the Makefile is new or still the untouched stub; "agent" when the agent runs them on such a Makefile (never
    wired: the Stop hook would run the repo's own scripts before the human has read them); "kept" otherwise."""
    if not (makefile_created or stub):
        return "kept"
    return "agent" if approvals.running_under_agent() else "wire"


def human_wire_command(choice=None):
    """The human's terminal command that wires the stub Makefile, repeating a forced --stack (round 3: `auto` would
    refuse a repo with two stacks at its top)."""
    from . import lifecycle

    stack = choice if choice and choice not in ("auto", "none") else "auto"
    return lifecycle.human_command("setup", "--stack", stack, "--yes")


def stack_lines(det, mode="wire", choice=None):
    """The `Stack` block's lines: what was detected and each contract target's command (0009 R-13)."""
    if det is None:
        return ["  --stack none: the Makefile keeps its 'not configured' stubs"]
    if det.kind is None:
        return [f"  {det.note}"]
    head = f"  detected {det.label} (from {', '.join(det.evidence) or 'the preset'})"
    if mode == "kept":
        head += ": your Makefile is kept; copy what you want into it"
    elif mode == "agent":
        head += ", not wired (run by Claude, setup and init never wire)"
    lines = [head] + [f"    {t:<10} {det.recipes.get(t, 'not configured')}" for t in CONTRACT_TARGETS]
    if det.note:
        lines.append(f"  note: {det.note}")
    if mode == "agent" and det.recipes:
        lines.append(
            "  These run the repo's own scripts: review them, then wire them by running in your own terminal: "
            f"{human_wire_command(choice)}"
        )
    return lines


def stub_makefile(root):
    """True when root's Makefile is still the plugin's untouched stub template (a regular file, byte for byte what
    init writes): setup may wire it, as it wires one it creates (review round 1). Any edit makes it the human's."""
    p = root / "Makefile"
    try:
        return not p.is_symlink() and p.is_file() and p.read_bytes() == rendered_template("Makefile")
    except OSError:
        return False


def _wire(root, recipes):
    src, wired = wire((root / "Makefile").read_text(), recipes)
    write_file(root, "Makefile", src.encode())
    return wired


REF_PLACEHOLDER = "__ZOUJ_SDLC_REF__"


def rendered_template(rel):
    """The bytes init writes for scaffold file `rel`: the template with the plugin's ref filled in."""
    data = asset_resources.read_bytes(f"templates/scaffold/{rel}")
    return data.replace(REF_PLACEHOLDER.encode(), f"v{plugin_version()}".encode())
PROFILES = ("solo", "team")
# Removed in 0.5.0 (intent 0029): refused by name, with the procedure, wherever a profile is accepted.
REMOVED_PROFILES = {"strict": "`strict` was removed in 0.5.0: use `team`"}
STACKS = ("python", "node", "go")  # the presets in templates/stacks/; --stack takes only these names


def plugin_version():
    """The engine's version, from `pyproject.toml` only (0051): its owning distribution's metadata, else the
    checkout's `pyproject.toml`; never `plugin.json`. Imported lazily, so no hook loads `importlib.metadata`."""
    from .version import engine_version

    return engine_version()


# Scaffold files that, once they exist, belong to the human: the approval proof, the signer and guard lists, Claude
# Code settings, code ownership and CI. `--force` never overwrites them when the agent runs it.
# 0039 R-13: the Codex hook registration and its launcher decide what Codex enforces; so does Codex's project config,
# which can turn hooks off (`[features] hooks = false`, round 1, R1-7).
HUMAN_OWNED_RE = re.compile(
    r"^(\.aiops/config(\.json$|/)|\.claude/|(\.github/|docs/)?CODEOWNERS$|\.github/workflows/|\.gitlab/"
    r"|\.codex/hooks\.json$|\.codex/sdlc-hook\.sh$|\.codex/config\.toml$"
    r"|\.opencode/sdlc-hook\.sh$|(.*/)?\.opencode/(plugins?|agents?|modes?)/|(.*/)?opencode\.jsonc?$)"
)


GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")  # each can fake a repo top


def scaffold_root_problem(root):
    """Why init/setup must not scaffold root, else None. Only the top of a git work tree is scaffolded (no fallback to
    the current directory), and never the home directory, ~/.claude or a toolchain path (shell startup, PATH,
    installed plugins): files there run, or load, in every session of the human's. git's location variables are
    refused: they would make any directory look like the top of a repo."""
    pointed = [v for v in GIT_LOCATION_VARS if os.environ.get(v)]
    if pointed:
        return (
            f"{', '.join(pointed)} {'is' if len(pointed) == 1 else 'are'} set, which points git at another "
            "repository or work tree; unset it and run from the repo itself"
        )
    top = git(root, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != root.resolve():
        return f"{root} is not the top of a git repository; run `git init` there first (init and setup write only inside a repo)"
    here = git(Path.cwd(), "rev-parse", "--show-toplevel")
    if not here or Path(here).resolve() != root.resolve():  # CLAUDE_PROJECT_DIR named another repo
        return (
            f"CLAUDE_PROJECT_DIR points at {root}, not at the repo you're in ({here or Path.cwd()}); init and "
            "setup scaffold only the repo they run in: cd there, or unset CLAUDE_PROJECT_DIR"
        )
    session = os.environ.get("CLAUDE_PROJECT_DIR")
    if session and project_root(session) != root.resolve():
        return (
            f"CLAUDE_PROJECT_DIR points at {project_root(session)}, not at the repo you're in ({root}); init and "
            "setup scaffold only the repo they run in: cd there, or unset CLAUDE_PROJECT_DIR"
        )
    real, homes = root.resolve(), {Path.home().resolve()}  # $HOME can be set, so the account record too
    try:
        homes.add(Path(pwd.getpwuid(os.getuid()).pw_dir).resolve())
    except KeyError:  # a uid with no passwd entry (containers)
        pass
    for home in homes:
        if real == home:
            return f"{real} is your home directory; scaffold a project repo instead"
        if real == home / ".claude" or home / ".claude" in real.parents:
            return (
                f"{real} is inside ~/.claude (Claude Code's own settings and plugins); scaffold a project repo instead"
            )
    if guards._toolchain_path(real, real):
        return f"{real} is a toolchain path (PATH, shell startup or installed plugins); scaffold a project repo instead"
    return None


def symlink_on_path(root, rel):
    """The first of rel's path components below root that is a symlink (as a relative path), else None."""
    p = root
    for part in Path(rel).parts:
        p = p / part
        if p.is_symlink():
            return str(p.relative_to(root))
        if not p.exists():
            return None
    return None


def write_file(root, rel, data, mode=0o644):
    """Write data to root/rel without following a link: each directory is opened relative to its parent with
    O_NOFOLLOW, and the file is removed and created anew (O_EXCL), so neither a symlink (anywhere on the path) nor a
    hard link is written through. Raises OSError instead."""
    *dirs, name = Path(rel).parts
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in dirs:
            try:
                os.mkdir(part, 0o755, dir_fd=fd)
            except FileExistsError:
                pass
            sub = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = sub
        try:
            if stat.S_ISLNK(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                raise OSError(f"{rel} is a symlink; refusing to write through it")
            os.unlink(name, dir_fd=fd)
        except FileNotFoundError:
            pass
        with os.fdopen(os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=fd), "wb") as f:
            f.write(data)
    finally:
        os.close(fd)


def _agent_blocked(root, rel):
    """True if the guards would block the agent's own Write of root/rel: `init --force` run by the agent may not reset
    more than the agent could write itself. That is two hooks' rules: check_edit (engine paths, artifacts, the
    read-only lock) and guard-files.sh (protected-paths, default and the repo's, and secret-paths)."""
    if glob_hit_ci(rel, globs(root, "protected-paths")):  # casefolded too, as the guards compare (0026 R-4)
        return True
    if not guards._secret_template(rel) and glob_hit_ci(rel, globs(root, "secret-paths")):
        return True
    return (
        guards.check_edit(
            {"tool_name": "Write", "cwd": str(root), "tool_input": {"file_path": str(root / rel), "content": ""}}
        )
        is not None
    )


def _agent_blocked_now(root, rel):
    """_agent_blocked, judged without the lock env the agent's own command could set (0005, gap 5)."""
    from .machine import lock_env_stripped

    with lock_env_stripped():
        return _agent_blocked(root, rel)


def init_actions(root, force=False, agent=False, parts=None):
    """[(action, rel)] for every scaffold file (with `parts`, only core and those opt-in parts): "create" (missing,
    or --force) or "keep" (exists). Under the agent, --force keeps existing human-owned files, and any file the guard
    won't let the agent write ("owned"). A file with a symlink on its path is "symlink" (init refuses to run). Writes
    nothing, so `sdlc setup` can preview exactly what `init` will do."""
    from . import lifecycle

    out = []
    for rel in lifecycle.scaffold_paths(parts):
        if symlink_on_path(root, rel):
            out.append(("symlink", rel))
        elif not (root / rel).exists():
            out.append(("create", rel))
        elif force and agent and (HUMAN_OWNED_RE.match(rel) or _agent_blocked_now(root, rel)):
            out.append(("owned", rel))
        else:
            out.append(("create" if force else "keep", rel))
    if symlink_on_path(root, ".gitignore"):
        out.append(("symlink", ".gitignore"))
    return out


def symlink_refusal(root, actions):
    """The refusal message when init would write through a symlink, else None."""
    links = [f"{rel} ({symlink_on_path(root, rel)} is a symlink)" for act, rel in actions if act == "symlink"]
    return (
        (
            "refusing to write through symlinks; init writes only regular files inside this repo. Remove these links "
            "and run again. Nothing was written:\n  " + "\n  ".join(links)
        )
        if links
        else None
    )


def write_failure(exc, written):
    """The message for a write that failed part-way: what failed, and what had already been written."""
    return (
        f"✗ {exc}. Files written before the error: {', '.join(written) or 'none'}. Nothing else was written; fix "
        "the cause and run again."
    )


def apply_init(root, actions, written=None):
    """Copy the "create" files of init_actions() into root, pinning consumer CI to this plugin's release. Each file
    written is appended to `written`, so a caller can report them if a later write fails."""
    written = [] if written is None else written
    scaffold = TEMPLATES / "scaffold"
    for act, rel in actions:
        if act != "create":
            continue
        data = rendered_template(rel)
        write_file(root, rel, data, (scaffold / rel).stat().st_mode & 0o777)
        written.append(rel)
    if symlink_on_path(root, ".aiops/state"):
        raise OSError(".aiops/state is behind a symlink; refusing to create it")
    (root / ".aiops" / "state").mkdir(parents=True, exist_ok=True)
    gi = root / ".gitignore"
    lines = gi.read_text().splitlines() if gi.is_file() and not gi.is_symlink() else []
    wanted = list(lines)
    if ".aiops/state/" not in wanted:
        wanted += ["", "# zouj-ai-sdlc engine state (active intent, test lock)", ".aiops/state/"]
    if ".aiops/logs/" not in wanted:  # the audit log (0048), under the line it goes with
        wanted.insert(wanted.index(".aiops/state/") + 1, ".aiops/logs/")
    if wanted != lines:
        write_file(root, ".gitignore", ("\n".join(wanted).lstrip("\n") + "\n").encode())
        written.append(".gitignore")


def cmd_init(root, args):
    from . import stacks

    stack = args[args.index("--stack") + 1] if "--stack" in args[:-1] else None
    force = "--force" in args
    if stack and stack not in stacks.CHOICES:
        out(f"unknown stack {stack!r} ({', '.join(stacks.CHOICES)}). Nothing was written.", sys.stderr)
        return 1
    from . import lifecycle

    requested = []
    if "--with" in args:
        i = args.index("--with")
        requested, why = lifecycle.parse_parts(args[i + 1] if i + 1 < len(args) else "")
        if why:
            out(f"{why}. Nothing was written.", sys.stderr)
            return 1
    problem = scaffold_root_problem(root)
    if problem:
        out(f"refusing: {problem}. Nothing was written.", sys.stderr)
        return 1
    parts = lifecycle.installed_parts(root, lifecycle.load(root), requested)
    actions = init_actions(root, force, agent=approvals.running_under_agent(), parts=parts)
    refusal = symlink_refusal(root, actions)
    if refusal:
        out(refusal, sys.stderr)
        return 1
    det = detect_stack(root, stack)  # reads only, before anything is written (review round 1)
    stub = stub_makefile(root)  # judged before init writes anything
    written = []
    try:
        apply_init(root, actions, written)
    except OSError as exc:
        out(write_failure(exc, written), sys.stderr)
        return 1
    created = [rel for act, rel in actions if act == "create"]
    skipped = [rel for act, rel in actions if act == "keep"]
    owned = [rel for act, rel in actions if act == "owned"]
    if owned:
        out(
            "Human-owned or locked, not reset (init --force was run by the agent). To reset them, the human runs "
            "`sdlc init --force` in your own terminal:\n  " + "\n  ".join(owned)
        )
    mode = wire_mode(root, "Makefile" in created, stub)
    recipes = None
    if det is not None and det.kind and mode == "wire":
        wired = _wire(root, det.recipes)
        recipes = {t: det.recipes[t] for t in wired}
        if "Makefile" not in written:  # the untouched stub, wired now: install-state records its new bytes
            written.append("Makefile")
        out(f"Makefile: wired {', '.join(wired) or 'nothing'} from the detected {det.label}")
    if recipes is None and "Makefile" in written:  # written unwired: forget recipes an earlier run recorded (round 3)
        recipes, unwired = None, True
    else:
        unwired = False
    out("Stack\n" + "\n".join(stack_lines(det, mode, stack)))
    try:
        lifecycle.record(
            root,
            written,
            stack=det.kind if recipes is not None else None,
            parts=parts,
            recipes=recipes,
            makefile_unwired=unwired,
        )
    except OSError as exc:
        out(write_failure(exc, written), sys.stderr)
        return 1
    out("Created:\n  " + ("\n  ".join(created) or "(nothing)"))
    if skipped:
        out("Kept existing (compare them with the plugin's templates/scaffold/):\n  " + "\n  ".join(skipped))
    left_out = lifecycle.parts_line(parts, "init")
    if left_out:
        out(left_out)
    out("""
zouj-ai-sdlc is now active in this repo. Next:
  1. Check the Makefile contract (format/lint/typecheck/test/build) against the Stack block above, and wire
     what is still "not configured" (or rerun with --stack <name>).
  2. Optional, for an unattended state 4: add the allow-rules from .aiops/README.md to .claude/settings.json.
  3. Commit the scaffold, then run sdlc new <slug>.""")
    return 0


CODEOWNERS_FILES = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")  # GitHub's lookup order
AIOPS_PATTERNS = {
    "*",
    "**",
    "/**",
    ".aiops",
    ".aiops/",
    ".aiops/*",
    ".aiops/**",
    "/.aiops",
    "/.aiops/",
    "/.aiops/*",
    "/.aiops/**",
}


def codeowners_cover_aiops(root):
    """True if the first CODEOWNERS file GitHub would read gives /.aiops/ an owner. The last matching rule wins, as on
    GitHub, so a later `/.aiops/` line without owners removes the coverage."""
    f = next((root / rel for rel in CODEOWNERS_FILES if (root / rel).is_file()), None)
    owned = False
    for line in f.read_text(errors="replace").splitlines() if f else []:
        words = line.split("#", 1)[0].split()
        if words and words[0] in AIOPS_PATTERNS:
            owned = any(not w.startswith("@your-org/") for w in words[1:])  # the scaffold's placeholder isn't an owner
    return owned


ISSUES = "https://github.com/zoujagger/zouj-ai-sdlc/issues/new"


def cmd_feedback(root, args):
    """Where to report a problem or an idea, plus a doctor summary to paste. Prints only: nothing is sent anywhere."""
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_doctor(root, [])
    summary = buf.getvalue().replace(str(root), root.name).replace(str(Path.home()), "~")
    out(f"""zouj-ai-sdlc {plugin_version()}: feedback

  Install or runtime problem:  {ISSUES}?template=install-problem.yml
  Quick feedback (20 seconds): {ISSUES}?template=quick-feedback.yml
  Anything else:               {ISSUES}/choose

Paste this doctor summary into the issue (paths are reduced to the repo name):

{summary.rstrip()}

Nothing was sent: zouj-ai-sdlc never uploads diagnostics.""")
    return 0


def cmd_repair(root, args):
    from . import lifecycle

    return lifecycle.cmd_repair(root, args)


def cmd_upgrade(root, args):
    from . import lifecycle

    return lifecycle.cmd_upgrade(root, args)


def cmd_uninstall(root, args):
    from . import lifecycle

    return lifecycle.cmd_uninstall(root, args)


def cmd_list_installed(root, args):
    from . import lifecycle

    return lifecycle.cmd_list_installed(root, args)


def cmd_why(root, args):
    from . import rules

    if not args:
        out("usage: sdlc why <rule id>   (the id is in the block message, e.g. BLOCKED [G-ENV-03])", sys.stderr)
        return 1
    rc, text = rules.why(args[0])
    out(text, sys.stderr if rc else None)
    return rc


def cmd_setup(root, args):
    from . import setup  # imported here: setup builds on init_actions/apply_init in this module

    return setup.main(root, args)


def cmd_doctor(root, args):
    fail = 0

    def row(ok, msg, fix=""):
        nonlocal fail
        out(f"  {'✓' if ok else '✗'} {msg}" + ("" if ok or not fix else f"\n      fix: {fix}"))
        fail |= not ok

    for b in ("git", "make", "python3"):
        row(shutil.which(b) is not None, b, "see README → Prerequisites")
    row(sys.version_info >= (3, 9), f"python {sys.version.split()[0]} (>= 3.9)", "upgrade python3")
    from . import engine_roots

    if os.access(engine_roots.SYSTEM_PYTHON, os.X_OK):
        out(f"  ✓ {engine_roots.SYSTEM_PYTHON} (the hooks run it)")
    else:  # 0053 contract 13
        from . import fallback

        said, _, fix = fallback.text("claude-plugin").partition("warning: ")[2].partition(" Fix: ")
        out(f"  ! {said}\n      fix: {fix}")
    from . import compat

    for ok, msg, fix in compat.engines(root, os.environ.get("HOME", "")):  # 0059 R-12
        if ok is None:
            out(f"  ! {msg}" + (f"\n      fix: {fix}" if fix else ""))
        else:
            row(ok, msg, fix)
    row(initialized(root), f"{root} initialized (.aiops/)", "sdlc init")
    if initialized(root) and (root / "Makefile").exists():
        mk = (root / "Makefile").read_text()
        unwired = [t for t in ("format", "lint", "typecheck", "test", "build") if f'"[{t}] not configured' in mk]
        hint = "edit the Makefile's recipes"
        det = detect_stack(root) if unwired else None
        if det is not None and det.kind and any(t in det.recipes for t in unwired):
            hint += f"; detected {det.label}: " + "; ".join(
                f"{t}: {det.recipes[t]}" for t in unwired if t in det.recipes
            )
            if not stub_makefile(root):
                hint += "; copy what you want into your Makefile"
            elif approvals.running_under_agent():
                hint += f"; review them, then wire them by running in your own terminal: {human_wire_command()}"
            else:
                hint += "; run `sdlc setup --stack auto --yes` to wire them (your Makefile is still the untouched stub)"
        row(not unwired, "Makefile contract wired" + (f" (not: {', '.join(unwired)})" if unwired else ""), hint)
    for b in ("gh", "jq"):
        out(f"  {'✓' if shutil.which(b) else '!'} {b} (optional)")
    if initialized(root):
        from . import setup

        cfg = config(root)
        if cfg.get("configured_profile") in REMOVED_PROFILES:
            out(f"  ! `{cfg['configured_profile']}` was removed in 0.5.0: set `profile` to `team` in .aiops/config.json "
                "(human-owned, in a reviewed change); until then it reads as team")
        from .migrations import obsolete

        for what in obsolete(root):
            if what.startswith("`profile"):
                continue  # the row above
            out(f"  ! {what} is no longer read (0.5.0 has no local signing): remove it in a reviewed change "
                "(human-owned)")
        row(
            cfg["profile"] in PROFILES,
            f"profile: {cfg['profile']}" + (f" (approvals: {setup.PROOF[cfg['profile']]})" if cfg["profile"] in PROFILES else ""),
            'set "profile" in .aiops/config.json to solo or team (human-owned), or run '
            "`sdlc setup --profile <p>` in your own terminal",
        )
        covered, msg = codeowners_cover_aiops(root), "CODEOWNERS covers /.aiops/"
        fix = "add `/.aiops/ @<approver>` to .github/CODEOWNERS (human-owned) and require CODEOWNER review on main"
        out(f"  {'✓' if covered else '!'} {msg}" + ("" if covered else f" (recommended)\n      fix: {fix}"))
    if initialized(root):  # what `approve` refuses before any git (0029: in every profile, no signing row any more)
        keys = approvals.local_config_keys(root)
        row(
            not keys,
            f"repo-local git config sets {', '.join(keys)}" if keys else "repo-local git config holds only basics",
            "remove them (`git config --local --unset <key>`): approvals refuse keys that can run code or change "
            "how git behaves",
        )
    if initialized(root) and os.path.lexists(root / ".aiops" / "install-state.json"):  # 0059 R-7
        versions = compat.repository(root)
        if versions.level == "ok":
            out(f"  ✓ this repository's recorded files match the engine ({plugin_version()})")
        else:
            out(f"  ! {versions.reason}\n      fix: {versions.you}" + (f": {versions.command}" if versions.command else ""))
    if initialized(root):  # which engine this machine's launchers run (0053 contracts 13, 15)
        from . import lifecycle

        for ok, msg, fix in lifecycle.launcher_rows(root):
            if ok is None:
                out(f"  ! {msg}")
            else:
                row(ok, msg, fix)
    if initialized(root):  # the guards say nothing when they can't log (0048), so this is where it shows
        from . import audit

        path, why = audit.setting(root, os.environ)
        why = why or (audit.problem(root, path) if path else None)
        name = setup.printable(audit.shown(root, path)) if path else "off"  # a clone brings the setting: escape it
        if why:
            out(f"  ! audit log: nothing is logged: {setup.printable(why)}\n      fix: correct `audit_log` in "
                f".aiops/config.json (human-owned), ${audit.ENV}, or the folder; guards decide the same without it")
        elif path and audit.seen_by_git(root, path):
            rule = os.path.dirname(name) + "/" if name == audit.DEFAULT else name + "*"
            out(f"  ! audit log: {name}, and git doesn't ignore it: a commit would share the paths in it\n      fix: add "
                f"`{rule}` to .gitignore, and `git rm --cached` the file if it is tracked")
        elif path and audit.blocked_rotation(path):
            taken = setup.printable(audit.blocked_rotation(path))
            out(f"  ! audit log: {name}, until it is full: {taken} is a folder, so it can't rotate\n      fix: move that "
                "folder away")
        else:
            out(f"  ✓ audit log: {name}")
    if initialized(root) and not (root / ".github" / "workflows" / "aiops-gates.yml").is_file():
        out(
            "  ! .github/workflows/aiops-gates.yml missing: CI doesn't audit the approvals (the hard guarantee)\n"
            "      fix: `sdlc upgrade` offers it back, or copy it from the plugin's templates/scaffold/"
        )
    if initialized(root) and (root / ".aiops" / "config" / "allowed-commands").is_symlink():
        row(
            False,
            ".aiops/config/allowed-commands is a symlink (the hooks ignore it)",
            "replace it with a regular file (human-owned)",
        )
    elif initialized(root) and (root / ".aiops" / "config" / "allowed-commands").is_file():
        from . import rules

        probs = rules.allowance_problems((root / rules.ALLOWANCES).read_text(errors="replace"))
        for p in probs:
            row(
                False,
                f"{rules.ALLOWANCES} {p}",
                "remove or fix that line (human-owned); `sdlc why <id>` shows whether a rule can be allowed",
            )
        if not probs:
            out(f"  ✓ {rules.ALLOWANCES}: ok")
    if initialized(root):
        for d in intent_dirs(root):
            for kind in KINDS:
                if (d / f"{kind}.md").exists():
                    errs, _ = validate(d, kind)
                    row(not errs, f".aiops/{d.name}/{kind}.md valid", "; ".join(errs[:2]))
    out("doctor: " + ("problems found (✗)" if fail else "ready"))
    return 1 if fail else 0


def hook(event):
    """Compatibility wrapper for callers importing the old dispatcher function."""
    from . import cli_hooks

    return cli_hooks.dispatch(event)


def cmd_bind(root, args):
    from . import bindings

    if len(args) not in (1, 2) or (len(args) == 2 and args[1] != "--dry-run"):
        out("usage: sdlc bind <claude|codex|gemini|opencode> [--dry-run]", sys.stderr)
        return 1
    from . import engine_record, projections

    try:  # 0035: with .aiops/, bind records its projections in install-state (ADR 0008)
        code = projections.run_bind(root, args[0], "--dry-run" in args, out, lambda m: out(m, sys.stderr))
        if code is not None:
            return code
        path, old, result, changed = bindings.bind(root, args[0], dry_run="--dry-run" in args)
    except engine_record.Refused as exc:  # 0053 S16: the engine's own refusal, already worded
        out(str(exc), sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        out(f"bind refused: {exc}", sys.stderr)
        return 1
    if "--dry-run" in args:
        out(result or "No changes.")
        return 0
    if changed:
        out(f"Bound {args[0]} guidance in {path.name}.")
    else:
        out(f"{args[0]} guidance is already current in {path.name}.")
    hint = projections.no_ledger_hint(args[0])  # 0037 review round 1, L-5: only after the guidance bind succeeded
    if hint:
        out(hint)
    return 0


def cmd_unbind(root, args):
    from . import bindings

    if len(args) != 1:
        out("usage: sdlc unbind <claude|codex|gemini|opencode>", sys.stderr)
        return 1
    from . import projections

    try:  # 0035: with .aiops/, unbind removes exactly what install-state records for the harness
        code = projections.run_unbind(root, args[0], out, lambda m: out(m, sys.stderr))
        if code is not None:
            return code
        path, changed = bindings.unbind(root, args[0])
    except (OSError, ValueError, KeyError) as exc:
        out(f"unbind refused: {exc}", sys.stderr)
        return 1
    out(f"Unbound {args[0]} guidance from {path.name}." if changed else "No matching managed binding; no changes.")
    return 0

COMMANDS = {
    "status": cmd_status,
    "next": cmd_next,
    "new": cmd_new,
    "draft": cmd_draft,
    "use": cmd_use,
    "validate": cmd_validate,
    "approve": cmd_approve,
    "close": cmd_close,
    "lock": cmd_lock,
    "unlock": cmd_unlock,
    "legacy-approvals": cmd_legacy_approvals,
    "init": cmd_init,
    "doctor": cmd_doctor,
    "setup": cmd_setup,
    "feedback": cmd_feedback,
    "why": cmd_why,
    "where": cmd_where,
    "list-installed": cmd_list_installed,
    "repair": cmd_repair,
    "upgrade": cmd_upgrade,
    "uninstall": cmd_uninstall,
    "bind": cmd_bind,
    "unbind": cmd_unbind,
}


def _print_version():
    """`sdlc --version` / `-V` (0043): the engine's version (`version.engine_version`, 0051: `pyproject.toml`'s,
    through the owning distribution's metadata when installed), the same on every install route. Needs no repo and
    writes nothing; an unreadable version is one stderr line and exit 1."""
    try:
        version = plugin_version()
    except (OSError, ValueError, KeyError, TypeError) as e:
        out(f"sdlc: cannot read the engine version ({type(e).__name__}: {e})", sys.stderr)
        return 1
    out(f"zouj-ai-sdlc {version}")
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("help", "-h", "--help"):
        out(USAGE)
        return 0
    if argv[0] in ("--version", "-V"):  # the first argument only (0043): commands read their own arguments
        return _print_version()
    if argv[0] == "hook":
        return hook(argv[1] if len(argv) > 1 else "")
    if argv[0] == "where":  # needs no repo: not even the lookup of its root
        return cmd_where(None, argv[1:])
    if argv[0] not in COMMANDS:
        out(f"unknown command {argv[0]!r}\n\n{USAGE}", sys.stderr)
        return 1
    from .core.errors import ListUnusable

    try:
        return COMMANDS[argv[0]](_root(), argv[1:])
    except ListUnusable as exc:  # a shipped list machine.globs can't use (0052 contract 7): stop, writing nothing
        out(f"sdlc: {exc}. Procedure: reinstall or repair the engine.", sys.stderr)
        return 1


if __name__ == "__main__":  # `python -I -m` with this module: an installed engine (0053 contract 9)
    sys.exit(main())
