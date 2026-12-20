"""Human gates. An approval stamps the artifact (status + approved-* fields) and, by default, commits it alone
with an `AIOps-Approval:` trailer so CI can audit who opened each gate. Only two callers exist: the
UserPromptSubmit hook (the human typed `Plan Approved`) and `sdlc approve` run by a human in a terminal.
"""

import datetime
import json
import os
import re
import shlex
import subprocess
import tempfile
from pathlib import Path

from . import artifacts as A
from .machine import DEFAULT_CONFIG, GIT, PLUGIN_ROOT, SCHEMAS, config, evaluate, gate, git, read
from .schema import validate

TRAILER = "AIOps-Approval"
CLAUDE_TRAILER_RE = re.compile(r"^Co-Authored-By:.*\bClaude\b", re.I | re.M)


def agent_marker():
    """The coding agent whose session marker is set: "claude" (CLAUDECODE, CLAUDE_CODE_CHILD_SESSION), "opencode"
    (OPENCODE=1, which OpenCode v2.6.6 sets in its shell tool's environment: 0040 R-7), else None."""
    if os.environ.get("CLAUDECODE") == "1" or os.environ.get("CLAUDE_CODE_CHILD_SESSION") == "1":
        return "claude"
    if os.environ.get("OPENCODE") == "1":
        return "opencode"
    return None


def running_under_agent():
    return agent_marker() is not None


def approver(root):
    """`Name <email>` from git config, on one printable line: a multi-line or control-character user.name (settable
    repo-local while the gates are dormant) can't add trailer lines to a commit or rewrite a front-matter field
    (0007 r11). Non-printable characters are escaped (`\\x0a`)."""
    name = git(root, "config", "user.name") or os.environ.get("USER") or "unknown"
    email = git(root, "config", "user.email")
    who = f"{name} <{email}>" if email else name
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" for c in who)


PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").is_file() else "python3"


def approve_command(ident="NNNN", kind="intent|spec|plan"):
    """The terminal command that approves: the plugin's absolute path (consumer repos have no bin/sdlc), run by an
    absolute, isolated python so nothing earlier on PATH or in the user site runs inside the approval."""
    return f"{PYTHON} -I {shlex.quote(str(PLUGIN_ROOT / 'bin' / 'sdlc'))} approve {ident} {kind}"


# The approval commit is built without hooks, whatever the repo's config says: anything an agent can write (repo git
# config, .git/hooks) must not run inside the human's approval. It is never signed (0029: no local signing).
PINNED = (
    "-c",
    "core.hooksPath=/dev/null",
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.attributesFile=/dev/null",
)
# Repo-local (and worktree) config may only hold keys that can't run code or redirect signing; read with includes.
LOCAL_ALLOWED_RE = re.compile(
    r"^(core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|symlinks|"
    r"autocrlf|eol|safecrlf|quotepath|sparsecheckout|worktree)|extensions\..+|remote\..+|branch\..+|"
    r"user\.(name|email)|commit\.gpgsign|tag\.gpgsign|pull\.\w+|push\.\w+|fetch\.\w+|init\.defaultbranch|"
    r"submodule\.[^.]+\.(url|active|branch)|gc\.\w+|maintenance\..+)$",
    re.I,
)


def local_config_keys(root):
    """Repo-local or worktree config keys (includes followed) outside the allow-list."""
    listing = git(root, "config", "--list", "--show-scope", "--includes") or ""
    keys = set()
    for line in listing.splitlines():
        scope, _, entry = line.partition("\t")
        key = entry.split("=", 1)[0]
        if scope in ("local", "worktree") and not LOCAL_ALLOWED_RE.match(key):
            keys.add(key)
    return sorted(keys)


EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"


def _commit_alone(root, rel, title, body, data=None):
    """Commit `rel` as it is in the working tree, alone, with plumbing: the blob is hashed without filters, the
    tree is built in a throwaway index, and `commit-tree` records it. Attributes come from the empty tree, so no hook,
    fsmonitor, filter or worktree scan runs in the human's approval. With `data` (bytes), the blob is exactly those
    bytes, not whatever is on disk by then (0007 r7: a process racing the writer can't swap the content). Returns
    (sha, fix) where fix is a command the human must run when the real index couldn't follow, or None if the commit
    failed."""
    base_env = {**os.environ, "GIT_ATTR_SOURCE": EMPTY_TREE}

    def run(*args, index=None):
        env = {**base_env, "GIT_INDEX_FILE": index} if index else base_env
        r = subprocess.run([GIT, *PINNED, *args], cwd=root, env=env, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    if data is None:
        blob = run("hash-object", "-w", "--no-filters", "--", rel)
    else:
        r = subprocess.run(
            [GIT, *PINNED, "hash-object", "-w", "--stdin"], cwd=root, env=base_env, input=data, capture_output=True
        )
        blob = r.stdout.decode().strip() if r.returncode == 0 else None
    head = run("rev-parse", "-q", "--verify", "HEAD^{commit}")
    if not blob:
        return None
    entry = f"{'100755' if os.access(root / rel, os.X_OK) else '100644'},{blob},{rel}"
    with tempfile.TemporaryDirectory() as tmp:
        index = str(Path(tmp) / "index")
        if (head and run("read-tree", head, index=index) is None) or run(
            "update-index", "--add", "--cacheinfo", entry, index=index
        ) is None:
            return None
        tree = run("write-tree", index=index)
    if not tree:
        return None
    sha = run("commit-tree", tree, *(["-p", head] if head else []), "-m", title, "-m", body)
    if not sha or run("update-ref", "-m", title, "HEAD", sha, *([head] if head else [])) is None:
        return None
    if run("update-index", "--add", "--cacheinfo", entry) is None:  # the real index follows the commit
        return sha, f"git reset -q -- {rel}"
    return sha, None


def approve(root, d, kind, via, who=None):
    """(ok, message). Refuses unless the artifact validates and the upstream gate is open."""
    schema = SCHEMAS[kind]
    if not schema["gate"]:
        return False, f"{kind}.md is not a human gate; the human's final decision is the merge."
    ident = d.name[:4]
    text = read(d, kind)
    if text is None:
        return False, f"{kind}.md does not exist for {d.name}; nothing to approve."
    if schema["requires"]:
        ok, why = gate(d, schema["requires"])
        if not ok:
            return False, f"{schema['requires']}.md for {ident} is not approved ({why}); approve it first."
    if (d / f"{kind}.md").is_symlink():
        return False, f"{kind}.md for {ident} is a symlink; approvals are committed only for regular files."
    errors, _ = validate(d, kind)
    if errors:
        return False, f"{kind}.md for {ident} does not validate, so it was NOT approved:\n- " + "\n- ".join(errors)
    if gate(d, kind)[0]:
        return True, f"{kind}.md for {ident} was already approved and is unchanged."
    keys = local_config_keys(root)  # before any git that could run one of them (0029 R-2: in every profile)
    if keys:
        return False, (
            f"{kind}.md for {ident} was NOT approved: this repo's repo-local git config sets {', '.join(keys)}, "
            "which can run code or change how git behaves inside the approval. Remove them "
            "(`git config --local --unset <key>`) and approve again; the repo's own config may only hold basics "
            "(user.name/email, remote.*, branch.*, core file settings)."
        )
    who = who or approver(root)
    digest = A.approval_hash(kind, text)
    stamped = A.set_fields(
        text,
        {
            "status": schema["gate"],
            "approved-by": who,
            "approved-at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "approved-via": via,
            "approved-sha256": digest,
        },
    )
    path = d / f"{kind}.md"
    path.write_text(stamped)
    note = ""
    if config(root)["commit_approvals"] and git(root, "rev-parse", "--git-dir") is not None:
        rel = str(path.relative_to(root))
        title = f"chore(aiops): {schema['approval_phrase']} {ident}"
        body = f"{TRAILER}: {kind} {ident} sha256={digest}\nApproved-By: {who}"
        sha, fix = _commit_alone(root, rel, title, body) or (None, None)
        if sha is None:
            note = "\n(The approval is in the working tree, but committing it failed. Commit it yourself.)"
        else:
            note = f"\nCommitted as `{title}`." + (
                f" The index was busy and still holds the old {kind}.md: run `{fix}` before your next commit."
                if fix
                else ""
            )
    st = evaluate(root, d)
    return True, (
        f"{schema['approval_phrase']}: {kind}.md for {ident} approved by {who}.{note}\n"
        f"Intent {ident} is now in state {st.state} {st.name}. Next: {st.next}"
    )


def close(root, d, who=None):
    path = d / "intent.md"
    if not path.is_file():
        return False, "intent.md does not exist"
    path.write_text(A.set_fields(path.read_text(), {"status": "Closed", "closed-by": who or approver(root)}))
    return True, f"Intent {d.name[:4]} closed."


SIGNERS, LEGACY, CONFIG = ".aiops/config/allowed-signers", ".aiops/config/legacy-approvals", ".aiops/config.json"


class BaseRefError(Exception):
    """The trust anchor (`--base`) doesn't resolve: fail closed rather than trusting the change itself."""


def trust(root, base=None, warnings=None):
    """(config, roles): the config, and its `team.roles` ({} when absent), from `base` when given, else the working
    tree. A PR must not be able to vouch for itself, so CI passes the target branch as `base` (0029: no signer list
    and no legacy list any more; `warnings` is kept for the callers)."""

    def tree(rel):
        f = root / rel
        return f.read_text() if f.is_file() else None

    src = tree
    if base is not None:
        if not base.strip() or git(root, "rev-parse", "-q", "--verify", f"{base}^{{commit}}") is None:
            raise BaseRefError(
                f"base ref {base!r} does not resolve to a commit; refusing to audit against the change "
                "itself (fetch the target branch, e.g. actions/checkout with fetch-depth: 0)"
            )

        def src(rel):
            return git(root, "show", f"{base}:{rel}")

    cfg = dict(DEFAULT_CONFIG)
    try:
        loaded = json.loads(src(CONFIG) or "{}")
        cfg.update(loaded if isinstance(loaded, dict) else {})
    except ValueError:
        pass
    team = cfg.get("team")
    roles = team.get("roles") if isinstance(team, dict) else None
    return cfg, (roles if isinstance(roles, dict) else {})


def approval_commit(root, d, kind, digest):
    """(sha, message) of the oldest commit that introduced `approved-sha256: digest`, or None."""
    rel = str((d / f"{kind}.md").relative_to(root))
    log = git(root, "log", "--format=%H%x00%B%x1e", "-S", f"approved-sha256: {digest}", "--", rel)
    if not log:
        return None
    oldest = [e for e in log.split("\x1e") if e.strip()][-1]  # git log is newest first
    sha, _, msg = oldest.strip().partition("\x00")
    return sha, msg


FULL_SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


def commit_problems(root, d, kind):
    """(approval sha or None, [problems]) for an open gate: every audit check except the signature."""
    text = read(d, kind)
    a = A.parse(text or "")
    if a.get("status") != SCHEMAS[kind]["gate"]:
        return None, []
    ok, why = gate(d, kind)
    if not ok:
        return None, [f"{kind}.md is marked {a.get('status')} but {why}"]
    if not a.get("approved-by"):
        return None, [f"{kind}.md is approved without approved-by"]
    rel = str((d / f"{kind}.md").relative_to(root))
    found = approval_commit(root, d, kind, a.get("approved-sha256"))
    if not found:
        return None, [f"{kind}.md approval is not committed (expected a commit with an `{TRAILER}:` trailer)"]
    sha, msg = found
    if f"{TRAILER}: {kind} {d.name[:4]}" not in msg:
        return sha, [f"{kind}.md approval was introduced by {sha[:10]}, which is not an approval commit"]
    if CLAUDE_TRAILER_RE.search(msg):
        return sha, [f"{kind}.md approval commit {sha[:10]} is co-authored by Claude: agents cannot approve gates"]
    if f"sha256={a.get('approved-sha256')}" not in msg:
        return sha, [f"{kind}.md approval commit {sha[:10]} has a trailer whose sha256 doesn't match the stamp"]
    touched = (git(root, "show", "--name-only", "--format=", sha) or "").split()
    if touched != [rel]:
        return sha, [
            f"{kind}.md approval commit {sha[:10]} must change only {rel} (it also touches "
            f"{', '.join(t for t in touched if t != rel)[:120]})"
        ]
    return sha, []


# A GitHub login or a GitLab username (0030 R-5): letters, digits, `_`, `.`, `-`, not led by `.` or `-`, at most 255,
# and not ending in `.`, `.git` or `.atom` (GitLab's rule). Every GitHub login matches.
LOGIN_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,254}$")
LOGIN_ENDINGS = (".", ".git", ".atom")


def _login_ok(name):
    return isinstance(name, str) and bool(LOGIN_RE.match(name)) and not name.lower().endswith(LOGIN_ENDINGS)


ROLE_FIX = "add GitHub logins to `team.roles.{kind}` (GitLab usernames on GitLab) in .aiops/config.json on {base}, in a change that brings no approval"


def audit(root, d, kind, base=None, warnings=None, forge=None):
    """CI check for an open gate. Under every profile: a single-file approval commit with the right digest and
    trailer, never agent-authored (commit_problems). Under `team` (the base's profile; anything but `solo`, so an
    unknown or removed one is held to team), an approval commit the change brings in (not an ancestor of the base)
    also needs a pull request review (team_problems). `forge` is a zero-argument callable returning the
    ForgeAdapter, called only when such a commit exists, so a solo audit or one with nothing new reads no forge."""
    sha, problems = commit_problems(root, d, kind)
    if problems or sha is None:
        return problems
    try:
        cfg, roles = trust(root, base, warnings)
    except BaseRefError as exc:
        return [str(exc)]
    if cfg.get("profile") == "solo":
        return []
    anchor = base or cfg.get("main_branch") or "main"
    if git(root, "merge-base", "--is-ancestor", sha, anchor) is not None:
        return []  # already on the target branch: audited when it got there
    return [f"{kind}.md approval commit {sha[:10]}: {p}" for p in team_problems(root, kind, sha, roles, base, forge)]


def team_problems(root, kind, sha, roles, base, forge):
    """Why approval commit `sha` of gate `kind` isn't attested under team, as a list (empty: attested). Fails
    closed: a role that isn't a list of logins, no forge, or any failure to read it is a problem."""
    where = base or "the target branch"
    members = roles.get(kind) if isinstance(roles, dict) else None
    if not isinstance(members, list) or not members:
        return [f"team.roles.{kind} names nobody; " + ROLE_FIX.format(kind=kind, base=where)]
    bad = [m for m in members if not _login_ok(m)]
    if bad:
        return [f"team.roles.{kind} holds {str(bad[0])[:60]!r}, which isn't a GitHub login or GitLab username; " + ROLE_FIX.format(kind=kind, base=where)]
    if forge is None:
        return ["under the team profile it needs a pull request review, read in CI (`sdlc validate --ci` in aiops-gates.yml)"]
    try:
        f = forge()
        change = f.change()
        if change is None:  # a push: the merged pull request(s) the commit came through
            changes = [n for n, merged in f.pulls_for(sha) if merged]
            if not changes:
                return ["it wasn't merged through a pull request (merge request on GitLab), so no review attests it; merge approvals by pull request"]
        else:
            changes = [change]
        verdicts = [_review_verdict(root, sha, members, f.reviews(n)) for n in changes]
    except Exception as exc:  # fail closed: a forge that can't be read never passes (ForgeError says why)
        reason = getattr(exc, "reason", None)
        if reason:
            return [f"{reason}; {getattr(exc, 'procedure', '')}".rstrip("; ")]
        return [f"the forge couldn't be read ({type(exc).__name__}); re-run the job, and check the audit job's token (aiops-gates.yml on GitHub, .gitlab/aiops-gates.gitlab-ci.yml on GitLab)"]
    if "ok" in verdicts:
        return []
    who = ", ".join(members)
    if "stale" in verdicts:
        return [f"{kind}'s role ({who}) approved an earlier head only: re-approve at the current head"]
    return [f"a member of {kind}'s role ({who}) must approve this pull request (merge request on GitLab) after {sha[:10]}"]


def _review_verdict(root, sha, members, reviews):
    """'ok' if a role member's deciding review is APPROVED at a head containing `sha`, 'stale' if one is APPROVED
    at a head that doesn't (or that this checkout doesn't have), else 'none'. A login's deciding review is its latest
    one that isn't COMMENTED or PENDING; bots never count; logins compare case-insensitively (as GitHub's do)."""
    allowed = {m.lower() for m in members}
    deciding = {}
    for r in reviews:
        if r.state in ("COMMENTED", "PENDING"):
            continue
        deciding[r.login.lower()] = r
    verdict = "none"
    for login, r in deciding.items():
        if r.state != "APPROVED" or login.endswith("[bot]") or login not in allowed:
            continue
        if r.commit and git(root, "merge-base", "--is-ancestor", sha, r.commit) is not None:
            return "ok"
        verdict = "stale"
    return verdict
