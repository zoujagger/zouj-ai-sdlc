"""GitLabForge: the ForgeAdapter for GitLab CI, GitLab.com and self-managed alike (0030 R-1 to R-3), stdlib only.

It reads a merge request's approvals, its author and its versions (one per push), and the merge requests a commit
belongs to, from the REST API v4 at `CI_API_V4_URL`, with `GITLAB_TOKEN` (a project access token with `read_api`;
`CI_JOB_TOKEN` is never read). GitLab's approvals name no commit, so the head each approval was given at is derived:
the head of the latest version created strictly before `approved_at`. It fails closed as `GitHubForge` does: a
missing variable, an API URL that isn't https, a redirect, a status other than 200, a timeout (10 s per request,
60 s per audit), a body that isn't the expected JSON, more than 100 pages, or versions whose times don't say which
head an approval saw raise ForgeError, never an empty answer. The token goes only into an unredirected
`PRIVATE-TOKEN` header, and no message is built from it or from a header.
"""

import calendar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from ..core.contracts import Review
from .github import ForgeError

REQUEST_SECONDS = 10
BUDGET_SECONDS = 60
MAX_PAGES = 100
PER_PAGE = 100
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
BOT_RE = re.compile(r"^(project|group)_\d+_bot\w*$", re.IGNORECASE)  # project and group access token users
TIME_RE = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)$")
PROCEDURE = (
    "check the pipeline: GITLAB_TOKEN must be a masked CI/CD variable holding a project access token with "
    "`read_api` (Reporter role), and CI_API_V4_URL GitLab's https API; then re-run the job"
)
__all__ = ["ForgeError", "GitLabForge", "Review"]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: urllib would copy headers to the target, another host or `http://` included."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ForgeError(
            f"GitLab API answered {code} (a redirect); the audit never follows one, so the token goes to "
            "CI_API_V4_URL only",
            PROCEDURE,
        )


_OPENER = urllib.request.build_opener(_NoRedirect)


def _open(req, timeout):
    return _OPENER.open(req, timeout=timeout)


def _git_trust(root, base=None, warnings=None):
    from .. import approvals  # the git side; imported late so this module loads without the engine's config

    return approvals.trust(root, base, warnings)


def _timestamp(text):
    """An ISO 8601 time with `Z` or an offset, as GitLab writes it, in integer nanoseconds since the epoch (Python
    3.9's fromisoformat reads neither `Z` nor nine fraction digits)."""
    m = TIME_RE.match(text) if isinstance(text, str) else None
    if not m:
        raise ForgeError(f"GitLab API gave an unreadable timestamp {str(text)[:40]!r}", PROCEDURE)
    year, month, day, hour, minute, second = (int(g) for g in m.groups()[:6])
    if not (1 <= month <= 12 and 1 <= day <= calendar.monthrange(year, month)[1] and hour < 24 and minute < 60
            and second < 61):  # fmt: skip
        raise ForgeError(f"GitLab API gave an unreadable timestamp {text[:40]!r}", PROCEDURE)
    seconds = calendar.timegm((year, month, day, hour, minute, second, 0, 0, 0))
    zone = m.group(8)
    if zone != "Z":
        sign = 1 if zone[0] == "+" else -1
        seconds -= sign * (int(zone[1:3]) * 3600 + int(zone[4:6]) * 60)
    return seconds * 1_000_000_000 + int((m.group(7) or "").ljust(9, "0"))


class GitLabForge:
    """ForgeAdapter for GitLab, built from the job's environment (a mapping, normally os.environ)."""

    def __init__(self, env):
        self.token = env.get("GITLAB_TOKEN") or ""
        self.api = (env.get("CI_API_V4_URL") or "").rstrip("/")
        self.project = env.get("CI_PROJECT_ID") or ""
        self.source = env.get("CI_PIPELINE_SOURCE") or ""
        self.iid = env.get("CI_MERGE_REQUEST_IID") or ""
        if not self.token:
            raise ForgeError("GITLAB_TOKEN is not set, so the merge request's approvals can't be read", PROCEDURE)
        if not self.api:
            raise ForgeError("CI_API_V4_URL is not set (GitLab CI sets it)", PROCEDURE)
        parts = urllib.parse.urlsplit(self.api)
        if parts.scheme != "https" or not parts.netloc:
            raise ForgeError(
                "CI_API_V4_URL must be an https URL; the token is never sent over anything else",
                "serve GitLab over https; for a private CA, point SSL_CERT_FILE at its bundle",
            )
        if not re.fullmatch(r"[0-9]+", self.project):
            raise ForgeError("CI_PROJECT_ID is not a numeric project id (GitLab CI sets it)", PROCEDURE)
        owner = env.get("CI_MERGE_REQUEST_PROJECT_ID") or ""
        if owner and owner != self.project:  # 0030 R1-2
            raise ForgeError(
                f"this pipeline runs in project {self.project[:20]}, but the merge request belongs to project "
                f"{owner[:20]}: a fork's pipeline, whose configuration and variables the fork controls",
                "run merge request pipelines for forks in the parent project, or don't accept fork merge requests "
                "under the team profile",
            )
        self.started = None

    # ForgeAdapter

    def trust(self, root, base=None, warnings=None):
        return _git_trust(root, base, warnings)

    def change(self):
        """The merge request iid of a merge request pipeline, or None for any other pipeline (a push)."""
        if self.source != "merge_request_event":
            return None
        return _number(self.iid)

    def reviews(self, change):
        """One Review per current approver: APPROVED, or AUTHOR (the merge request's author) or BOT (an access token
        user), neither of which the audit counts; `commit` is the head of the latest version created strictly
        before the approval, or "" when the approval is older than every version."""
        iid = _number(change)
        base = f"/projects/{self.project}/merge_requests/{iid}"
        author = self._author(self._get(base, base))
        approved = self._approvals(self._get(f"{base}/approvals", f"{base}/approvals"))
        heads = self._versions(list(self._pages(f"{base}/versions")))
        out = []
        for login, at in approved:
            commit = ""
            for created, head in heads:
                if created < at:
                    commit = head
            if BOT_RE.match(login):
                state = "BOT"
            elif login.casefold() == author.casefold():
                state = "AUTHOR"
            else:
                state = "APPROVED"
            out.append(Review(login, state, commit))
        return out

    def pulls_for(self, sha):
        if not isinstance(sha, str) or not SHA_RE.match(sha):
            raise ForgeError(f"not a full commit sha: {str(sha)[:80]!r}", "report this as an engine bug")
        out = []
        for m in self._pages(f"/projects/{self.project}/repository/commits/{sha}/merge_requests"):
            iid = m.get("iid") if isinstance(m, dict) else None
            state = m.get("state") if isinstance(m, dict) else None
            if not isinstance(iid, int) or isinstance(iid, bool) or not isinstance(state, str):
                raise ForgeError(f"GitLab API answered /commits/{sha[:10]}/merge_requests with an entry that "
                                 "isn't readable", PROCEDURE)  # fmt: skip
            out.append((iid, state == "merged"))
        return out

    # parsing

    @staticmethod
    def _author(mr):
        author = mr.get("author") if isinstance(mr, dict) else None
        name = author.get("username") if isinstance(author, dict) else None
        if not isinstance(name, str) or not name:
            raise ForgeError("GitLab API gave a merge request without its author's username", PROCEDURE)
        return name

    @staticmethod
    def _approvals(body):
        entries = body.get("approved_by") if isinstance(body, dict) else None
        if not isinstance(entries, list):
            raise ForgeError("GitLab API answered the approvals without an approved_by list", PROCEDURE)
        out = []
        for e in entries:
            user = e.get("user") if isinstance(e, dict) else None
            login = user.get("username") if isinstance(user, dict) else None
            if not isinstance(login, str) or not login:
                raise ForgeError("GitLab API answered the approvals with an approver that isn't readable", PROCEDURE)
            if "approved_at" not in e:
                raise ForgeError("GitLab API answered an approval without approved_at, so the head it saw is "
                                 "unknown", PROCEDURE)  # fmt: skip
            out.append((login, _timestamp(e["approved_at"])))
        return out

    @staticmethod
    def _versions(items):
        """(created, head) per version in push order (by id), each strictly later than the one before."""
        rows = []
        for v in items:
            vid = v.get("id") if isinstance(v, dict) else None
            head = v.get("head_commit_sha") if isinstance(v, dict) else None
            if not isinstance(vid, int) or isinstance(vid, bool):
                raise ForgeError("GitLab API answered the versions with an entry that isn't readable", PROCEDURE)
            if not isinstance(head, str) or not SHA_RE.match(head):
                raise ForgeError("GitLab API answered a version without a full head_commit_sha", PROCEDURE)
            rows.append((vid, _timestamp(v.get("created_at")), head))
        rows.sort()
        for before, after in zip(rows, rows[1:]):
            if not before[1] < after[1]:
                raise ForgeError(
                    "the merge request's versions aren't strictly increasing in time, so the head an approval saw "
                    "can't be told",
                    "report this with your GitLab version; until then the audit can't attest this merge request",
                )
        return [(created, head) for _, created, head in rows]

    # HTTP

    def _pages(self, path):
        for page in range(1, MAX_PAGES + 2):
            if page > MAX_PAGES:
                raise ForgeError(f"GitLab API {path} has more than {MAX_PAGES} pages; refusing to read further",
                                 PROCEDURE)  # fmt: skip
            items = self._get(f"{path}?per_page={PER_PAGE}&page={page}", path)
            if not isinstance(items, list):
                raise ForgeError(f"GitLab API answered {path} with JSON that isn't a list", PROCEDURE)
            yield from items
            if len(items) < PER_PAGE:
                return

    def _get(self, rel, path):
        now = time.monotonic()
        if self.started is None:
            self.started = now
        left = BUDGET_SECONDS - (now - self.started)
        if left <= 0:
            raise ForgeError(f"GitLab API reads took over {BUDGET_SECONDS} s in this audit (at {path})", PROCEDURE)
        req = urllib.request.Request(
            self.api + rel,
            headers={"Accept": "application/json", "User-Agent": "zouj-ai-sdlc-audit"},
            method="GET",
        )
        req.add_unredirected_header("PRIVATE-TOKEN", self.token)  # never copied to a redirect
        try:
            with _open(req, min(REQUEST_SECONDS, left)) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
                body = resp.read()
        except ForgeError:
            raise
        except urllib.error.HTTPError as exc:
            exc.close()
            raise ForgeError(f"GitLab API answered {exc.code} on {path}", PROCEDURE) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            kind = "timed out" if isinstance(exc, TimeoutError) or "timed out" in str(exc) else "failed"
            raise ForgeError(f"GitLab API request {kind} on {path} ({type(exc).__name__})", PROCEDURE) from None
        if status != 200:
            raise ForgeError(f"GitLab API answered {status} on {path}", PROCEDURE)
        try:
            return json.loads(body)
        except ValueError:
            raise ForgeError(f"GitLab API answered {path} with a body that isn't JSON", PROCEDURE) from None


def _number(change):
    """A merge request iid: a positive int (or its decimal string), else ForgeError before any request."""
    if isinstance(change, str) and re.fullmatch(r"[0-9]+", change):
        change = int(change)
    if not isinstance(change, int) or isinstance(change, bool) or change <= 0:
        raise ForgeError(f"not a merge request iid: {str(change)[:80]!r}", "report this as an engine bug")
    return change
