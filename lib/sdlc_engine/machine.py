"""Derive the lifecycle state of each intent from its artifacts and git. State is computed, never stored.

1 BRAINSTORMING  intent.md missing, Draft, or changed since approval
2 SPECIFICATION  spec.md  missing, Draft, or changed since approval
3 PLAN           plan.md  missing, Draft, or changed since approval   (read-only: no code edits)
4 EXECUTION      plan approved, Steps still open                       (autonomous TDD loop)
5 PRE-REVIEW     all Steps done; review.md missing, failing, stale, or PASS awaiting the human merge
6 DONE           review.md (PASS) is on the main branch
0 CLOSED         intent closed by a human
"""

import json
import os
import re
import shutil
import stat
import subprocess
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path

from . import artifacts as A
from . import asset_resources
from .core.errors import ListUnusable

ASSETS = Path(__file__).resolve().parent / "resources"  # the engine's own assets, the only source read by path (0051)
_SOURCE_ROOT = Path(__file__).resolve().parents[2]
# The protection identity (the running plugin's tree, G-TOOL-01, G-GATE-07) and the command hints: never an asset path.
# A source checkout is marked by its plugin manifest (0051 S4); a wheel protects its own resources/.
_MARKER = _SOURCE_ROOT / ".claude-plugin" / "plugin.json"  # a regular file, never a link (0051 review round 1)
PLUGIN_ROOT = Path(os.environ["CLAUDE_PLUGIN_ROOT"]) if os.environ.get("CLAUDE_PLUGIN_ROOT") else (
    _SOURCE_ROOT if _MARKER.is_file() and not _MARKER.is_symlink() else ASSETS
)
KINDS = ("intent", "spec", "plan", "review")
SCHEMAS = {k: json.loads(asset_resources.read_text(f"schemas/{k}.json")) for k in KINDS}
STATE_NAMES = {
    0: "CLOSED",
    1: "BRAINSTORMING",
    2: "SPECIFICATION",
    3: "PLAN",
    4: "EXECUTION",
    5: "PRE-REVIEW",
    6: "DONE",
}
LOCKED_STATES = (1, 2, 3)
DIR_RE = re.compile(r"^(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*$")
BRANCH_RE = re.compile(r"(?:^|/)(\d{4})-")
DEFAULT_CONFIG = {
    "lock_when_idle": True,
    "commit_approvals": True,
    "main_branch": "main",
    "profile": "team",
}


# git by absolute path: a `git` planted earlier on PATH must not run inside the engine (approvals included).
GIT = "/usr/bin/git" if Path("/usr/bin/git").is_file() else (shutil.which("git") or "git")


def git(root, *args, timeout=10):
    """stdout of `git args` in root, or None on failure. timeout=None waits for a human (passphrase, touch)."""
    try:
        r = subprocess.run([GIT, *args], cwd=root, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def project_root(start=None):
    """Git top level of an explicit hook path or the caller's cwd; otherwise that starting directory."""
    start = Path(start or os.getcwd())
    top = git(start, "rev-parse", "--show-toplevel") if start.is_dir() else None
    return Path(top or start).resolve()


def initialized(root):
    """`.aiops/` on disk, or tracked in git (so deleting the folder can't switch the gates off)."""
    return (root / ".aiops").is_dir() or bool(git(root, "ls-files", "--", ".aiops"))


REMOVED_PROFILE_AS = {"strict": "team"}  # a removed profile, read as the one that replaces it (0029)
OBSOLETE_KEYS = ("require_signed_approvals", "approval_key_policy")  # v0.4.4 signing keys, no longer read (0029)
OBSOLETE_FILES = (".aiops/config/allowed-signers", ".aiops/config/legacy-approvals")


def config(root):
    cfg = dict(DEFAULT_CONFIG)
    f = root / ".aiops" / "config.json"
    if f.is_file():
        try:
            data = json.loads(f.read_text())
        except ValueError:
            data = None
        if isinstance(data, dict):  # invalid JSON, or JSON that isn't an object, reads as the defaults
            cfg.update(data)
    if cfg.get("profile") in REMOVED_PROFILE_AS:  # 0029: v0.4.4's strict reads as team (doctor warns)
        cfg["configured_profile"] = cfg["profile"]
        cfg["profile"] = REMOVED_PROFILE_AS[cfg["profile"]]
    return cfg


def globs(root, name):
    """[(glob, reason)] from the package's shipped defaults (0051) plus the project's .aiops/config/<name>.
    The shipped list fails closed (0052 contract 7): missing, a link, not a regular file or unreadable raises
    core.errors.ListUnusable. A project list that isn't a regular file holds no entries, as before."""
    shipped = ASSETS / "defaults" / name
    try:
        mode = os.lstat(shipped).st_mode
    except FileNotFoundError:
        raise ListUnusable(name, "missing") from None
    except OSError as exc:
        raise ListUnusable(name, exc.strerror or type(exc).__name__) from None
    if stat.S_ISLNK(mode):
        raise ListUnusable(name, "a symbolic link")
    if not stat.S_ISREG(mode):
        raise ListUnusable(name, "not a regular file")
    try:
        texts = [shipped.read_text()]
    except OSError as exc:
        raise ListUnusable(name, exc.strerror or type(exc).__name__) from None
    project = root / ".aiops" / "config" / name
    if project.is_file():
        texts.append(project.read_text())
    out = []
    for text in texts:
        for line in text.splitlines():
            glob, _, reason = line.strip().partition(" ")
            if glob and not glob.startswith("#"):
                out.append((glob, reason.strip()))
    return out


def glob_hit(rel, patterns):
    """Bash-style glob match (`*` crosses `/`), mirroring the shell guards' glob_match (0020)."""
    return next(((g, r) for g, r in patterns if fnmatchcase(rel, g)), None)


def glob_hit_ci(rel, patterns):
    """glob_hit, literal first, then casefolded on both sides (0026 R-4, ADR 0005): folding only adds a match.
    For the protected-paths and secret-paths lists only; allowances (readonly-exempt) stay literal."""
    folded = rel.casefold()
    return next(((g, r) for g, r in patterns if fnmatchcase(rel, g) or fnmatchcase(folded, g.casefold())), None)


def intent_dirs(root):
    base = root / ".aiops"
    return sorted(d for d in base.iterdir() if d.is_dir() and DIR_RE.match(d.name)) if base.is_dir() else []


def find_dir(root, ident):
    ident = str(ident).strip()
    for d in intent_dirs(root):
        if d.name == ident or d.name[:4] == ident.zfill(4)[:4]:
            return d
    return None


def current_branch(root):
    return git(root, "branch", "--show-current") or ""


def active_dir(root):
    """The intent this session works on: $AIOPS_INTENT, else the branch's NNNN, else .aiops/state/active."""
    if os.environ.get("AIOPS_INTENT"):
        return find_dir(root, os.environ["AIOPS_INTENT"])
    m = BRANCH_RE.search(current_branch(root))
    if m and (d := find_dir(root, m.group(1))):
        return d
    f = root / ".aiops" / "state" / "active"
    if f.is_file():
        return find_dir(root, f.read_text().strip())
    return None


def read(d, kind):
    p = d / f"{kind}.md"
    return p.read_text() if p.is_file() else None


def gate(d, kind):
    """(open, why) for a human gate: status is the gate value and the body is unchanged since approval."""
    text = read(d, kind)
    if text is None:
        return False, "missing"
    a = A.parse(text)
    want = SCHEMAS[kind]["gate"]
    if a.get("status") != want:
        return False, f"status is {a.get('status') or 'unset'}"
    if a.get("id") != d.name[:4]:
        return False, f"id {a.get('id') or 'unset'} does not match the folder {d.name}"
    if a.get("approved-sha256") != A.approval_hash(kind, text):
        return False, "changed since approval"
    return True, ""


def phrase(kind, ident):
    return f"{SCHEMAS[kind]['approval_phrase']} {ident}"


@dataclass
class Status:
    id: str
    dir: Path
    state: int
    detail: str
    next: str
    waiting_on: str = "agent"  # agent | human
    steps_done: int = 0
    steps_total: int = 0
    open_questions: int = 0
    deviations: int = 0
    gates: dict = field(default_factory=dict)

    @property
    def name(self):
        return STATE_NAMES[self.state]

    def as_dict(self):
        return {
            "id": self.id,
            "dir": str(self.dir),
            "state": self.state,
            "name": self.name,
            "detail": self.detail,
            "next": self.next,
            "waiting_on": self.waiting_on,
            "steps": [self.steps_done, self.steps_total],
            "open_questions": self.open_questions,
            "deviations": self.deviations,
            "gates": self.gates,
        }


def _pending_gate(ident, d, kind, state, why):
    if why == "missing":
        hint = f"sdlc draft {ident} {kind}"
        if kind == "intent":
            hint = f"Restore intent.md for intent {ident} and run sdlc validate {ident}."
        return Status(ident, d, state, f"{kind}.md not written yet", hint)
    command = f"sdlc approve {ident} {kind} in your terminal."
    hint = "Human review required. Request changes or run " + command
    if why.startswith("id "):
        hint = f"Correct the artifact ID to {ident} and run sdlc validate {ident}."
    if why == "changed since approval":
        return Status(
            ident,
            d,
            state,
            f"{kind}.md changed after it was approved; the approval no longer holds",
            "Human re-approval required. Review the changes and run " + command,
            "human",
        )
    return Status(
        ident,
        d,
        state,
        f"{kind}.md is drafted ({why}); waiting for human sign-off",
        hint,
        "human",
    )


def review_stale(root, commit):
    """True if code outside .aiops changed after the reviewed commit (committed or not)."""
    if not commit or git(root, "cat-file", "-e", f"{commit}^{{commit}}") is None:
        return True
    changed = git(root, "diff", "--name-only", commit, "--", ".", ":(exclude).aiops")
    dirty = git(root, "status", "--porcelain", "--", ".", ":(exclude).aiops")
    return bool(changed) or bool(dirty)


def evaluate(root, d):
    ident = d.name[:4]
    st = _evaluate(root, d, ident)
    st.gates = {k: gate(d, k)[0] for k in ("intent", "spec", "plan")}
    for kind in ("intent", "spec"):  # only where a question can still block a gate: once approved, accepted
        text = read(d, kind)
        if text and not st.gates[kind]:
            st.open_questions += len(
                [1 for s, _ in A.checkboxes(A.sections(A.parse(text).body).get("Open questions", "")) if s != "x"]
            )
    plan = read(d, "plan")
    if plan:
        log = A.sections(A.parse(plan).body).get("Deviation log", "")
        st.deviations = len(
            [
                ln
                for ln in log.splitlines()
                if ln.startswith("|") and not re.match(r"^\|[\s|:-]*\|?$", ln) and not ln.lower().startswith("| date")
            ]
        )
    return st


def _evaluate(root, d, ident):
    intent = read(d, "intent")
    if intent and A.parse(intent).get("status") == "Closed":
        return Status(ident, d, 0, "closed by a human", "No further action. To start another intent, run sdlc new <slug>.")
    for state, kind in enumerate(("intent", "spec", "plan"), 1):
        ok, why = gate(d, kind)
        if not ok:
            return _pending_gate(ident, d, kind, state, why)
    steps = A.checkboxes(A.sections(A.parse(read(d, "plan")).body).get("Steps", ""))
    done = sum(1 for s, _ in steps if s == "x")
    if done < len(steps) or not steps:
        nxt = next((t for s, t in steps if s != "x"), "")
        st = Status(ident, d, 4, f"executing: next step {nxt[:80]}", f"Implement the approved plan for intent {ident}.")
    else:
        st = _review_state(root, d, ident)
    st.steps_done, st.steps_total = done, len(steps)
    return st


def _review_state(root, d, ident):
    text = read(d, "review")
    if text is None:
        return Status(ident, d, 5, "all steps done; no review yet", f"Run sdlc draft {ident} review, then review the changes for intent {ident} and record the verdict in review.md.")
    a = A.parse(text)
    main = config(root)["main_branch"]
    rel = f".aiops/{d.name}/review.md"
    on_main = git(root, "show", f"{main}:{rel}")
    if on_main and A.parse(on_main).get("verdict") == "PASS":  # merged: DONE whichever branch you're on
        return Status(ident, d, 6, f"merged into {main}", "No further action. Triage alerts as they arise.")
    if a.get("verdict") != "PASS":
        return Status(
            ident,
            d,
            5,
            f"review verdict {a.get('verdict') or 'unset'}: fix the findings",
            f"Fix the findings for intent {ident}, then review the changes again and update review.md.",
        )
    if review_stale(root, a.get("commit")):
        return Status(
            ident, d, 5, "code changed after the review; it no longer covers HEAD", f"Review the current HEAD for intent {ident} and update review.md."
        )
    return Status(
        ident,
        d,
        5,
        f"review PASS (score {a.get('score')}); waiting for the human merge decision",
        f"Open or update the pull request for intent {ident}. A human reviews it and decides whether to merge.",
        "human",
    )


def profile():
    p = os.environ.get("SDLC_HOOK_PROFILE", "standard")
    return p if p in ("strict", "spike") else "standard"


def lock(root):
    """(locked, reason, Status|None): is editing code outside .aiops/ forbidden right now?"""
    if not initialized(root):
        return False, "repo not initialized", None
    if profile() == "spike":
        return False, "spike profile", None
    d = active_dir(root)
    idle = config(root)["lock_when_idle"]
    if d is None:
        if idle:
            return True, "no active intent: code changes start from an intent", None
        return False, "no active intent", None
    st = evaluate(root, d)
    if st.state in LOCKED_STATES:
        return True, f"intent {st.id} is in state {st.state} {st.name} (read-only until `Plan Approved`)", st
    if st.state in (0, 6) and idle:
        return True, f"intent {st.id} is {st.name}; start a new intent for further changes", st
    return False, f"intent {st.id} is in state {st.state} {st.name}", st


LOCK_ENV = ("SDLC_HOOK_PROFILE", "AIOPS_INTENT")  # the agent can set these in its own command line


class lock_env_stripped:
    """Judge the read-only lock without SDLC_HOOK_PROFILE / AIOPS_INTENT: what the agent's own command sets can't
    lift the lock for a write the engine does on its behalf (init --force, upgrade, repair). Restores them after."""

    def __enter__(self):
        self.saved = {k: os.environ.pop(k) for k in LOCK_ENV if k in os.environ}
        return self

    def __exit__(self, *exc):
        os.environ.update(self.saved)
        return False
