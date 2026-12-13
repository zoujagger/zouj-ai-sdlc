"""GitHubForge: the ForgeAdapter for GitHub Actions (0029 R-3, R-6), stdlib `urllib` only.

It reads a pull request's reviews and the pull requests a commit belongs to, from the REST API, with the workflow's
`GITHUB_TOKEN` (`pull-requests: read`). It fails closed: a missing variable, an HTTP status other than 200, a timeout
(10 s per request, 60 s per audit), a body that isn't the expected JSON, or more than 100 pages raises ForgeError,
never an empty answer. The token goes only into the request's Authorization header, only to the `https` API URL, and
no message is built from it or from a header.
"""

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from ..core.contracts import Review

API = "https://api.github.com"
VERSION = "2022-11-28"
REQUEST_SECONDS = 10
BUDGET_SECONDS = 60
MAX_PAGES = 100
PER_PAGE = 100
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
PROCEDURE = (
    "check the workflow: aiops-gates.yml needs `permissions: pull-requests: read` and "
    "`GITHUB_TOKEN: ${{ github.token }}` in its env, then re-run the job"
)
__all__ = ["ForgeError", "GitHubForge", "Review"]


class ForgeError(Exception):
    """The forge couldn't be read: the audit fails with the reason and the procedure."""

    def __init__(self, reason, procedure=PROCEDURE):
        super().__init__(f"{reason}; {procedure}")
        self.reason = reason
        self.procedure = procedure


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect (0029 S9, R1-2): urllib copies a request's headers to the redirect target, another
    host or `http://` included, so a 3xx fails the read instead (fail closed)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ForgeError(
            f"GitHub API answered {code} (a redirect); the audit never follows one, so the token goes to "
            "GITHUB_API_URL only"
        )


_OPENER = urllib.request.build_opener(_NoRedirect)


def _open(req, timeout):
    return _OPENER.open(req, timeout=timeout)


def _git_trust(root, base=None, warnings=None):
    from .. import approvals  # the git side; imported late so this module loads without the engine's config

    return approvals.trust(root, base, warnings)


class GitHubForge:
    """ForgeAdapter for GitHub, built from the workflow's environment (a mapping, normally os.environ)."""

    def __init__(self, env):
        self.token = env.get("GITHUB_TOKEN") or ""
        self.repo = env.get("GITHUB_REPOSITORY") or ""
        self.api = (env.get("GITHUB_API_URL") or API).rstrip("/")
        self.event_name = env.get("GITHUB_EVENT_NAME") or ""
        self.event_path = env.get("GITHUB_EVENT_PATH") or ""
        if not self.token:
            raise ForgeError("GITHUB_TOKEN is not set, so the pull request's reviews can't be read")
        if not REPO_RE.match(self.repo):
            raise ForgeError("GITHUB_REPOSITORY is not set to owner/name")
        if urllib.parse.urlsplit(self.api).scheme != "https" or not urllib.parse.urlsplit(self.api).netloc:
            raise ForgeError(
                "GITHUB_API_URL must be an https URL; the token is never sent over anything else",
                "unset GITHUB_API_URL (GitHub sets it), or point it at your GitHub Enterprise https API",
            )
        self.started = None

    # ForgeAdapter

    def trust(self, root, base=None, warnings=None):
        return _git_trust(root, base, warnings)

    def reviews(self, change):
        number = _number(change)
        out = []
        for r in self._pages(f"/repos/{self.repo}/pulls/{number}/reviews"):
            user = r.get("user") if isinstance(r, dict) else None
            login = (user or {}).get("login", "") if isinstance(user, (dict, type(None))) else None
            state, commit = (r.get("state"), r.get("commit_id")) if isinstance(r, dict) else (None, None)
            if not isinstance(login, str) or not isinstance(state, str) or not isinstance(commit, (str, type(None))):
                raise ForgeError(f"GitHub API answered /pulls/{number}/reviews with a review that isn't readable")
            out.append(Review(login, state, commit or ""))
        return out

    def pulls_for(self, sha):
        if not isinstance(sha, str) or not SHA_RE.match(sha):
            raise ForgeError(f"not a full commit sha: {str(sha)[:80]!r}", "report this as an engine bug")
        out = []
        for p in self._pages(f"/repos/{self.repo}/commits/{sha}/pulls"):
            number = p.get("number") if isinstance(p, dict) else None
            if not isinstance(number, int) or isinstance(number, bool):
                raise ForgeError(f"GitHub API answered /commits/{sha[:10]}/pulls with an entry that isn't readable")
            out.append((number, p.get("merged_at") is not None))
        return out

    # the change being audited

    def change(self):
        """The pull request number of a pull_request event, or None for any other event (a push)."""
        if self.event_name != "pull_request":  # R-3(a); anything else reads as a push (merged PRs only)
            return None
        try:
            with open(self.event_path, encoding="utf-8") as f:
                event = json.load(f)
        except (OSError, ValueError):
            raise ForgeError("GITHUB_EVENT_PATH doesn't name a readable event file") from None
        number = (event.get("pull_request") or {}).get("number") if isinstance(event, dict) else None
        return _number(number)

    # HTTP

    def _pages(self, path):
        for page in range(1, MAX_PAGES + 2):
            if page > MAX_PAGES:
                raise ForgeError(f"GitHub API {path} has more than {MAX_PAGES} pages; refusing to read further")
            items = self._get(f"{path}?per_page={PER_PAGE}&page={page}", path)
            yield from items
            if len(items) < PER_PAGE:
                return

    def _get(self, rel, path):
        now = time.monotonic()
        if self.started is None:
            self.started = now
        left = BUDGET_SECONDS - (now - self.started)
        if left <= 0:
            raise ForgeError(f"GitHub API reads took over {BUDGET_SECONDS} s in this audit (at {path})")
        req = urllib.request.Request(
            self.api + rel,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": VERSION,
                "User-Agent": "zouj-ai-sdlc-audit",
            },
            method="GET",
        )
        req.add_unredirected_header("Authorization", f"Bearer {self.token}")  # never copied to a redirect (R1-2)
        try:
            with _open(req, min(REQUEST_SECONDS, left)) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
                body = resp.read()
        except ForgeError:
            raise
        except urllib.error.HTTPError as exc:
            exc.close()
            raise ForgeError(f"GitHub API answered {exc.code} on {path}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            kind = "timed out" if isinstance(exc, TimeoutError) or "timed out" in str(exc) else "failed"
            raise ForgeError(f"GitHub API request {kind} on {path} ({type(exc).__name__})") from None
        if status != 200:
            raise ForgeError(f"GitHub API answered {status} on {path}")
        try:
            data = json.loads(body)
        except ValueError:
            raise ForgeError(f"GitHub API answered {path} with a body that isn't JSON") from None
        if not isinstance(data, list):
            raise ForgeError(f"GitHub API answered {path} with JSON that isn't a list")
        return data


def _number(change):
    """A pull request number: a positive int (or its decimal string), else ForgeError before any request."""
    if isinstance(change, str) and change.isdigit():
        change = int(change)
    if not isinstance(change, int) or isinstance(change, bool) or change <= 0:
        raise ForgeError(f"not a pull request number: {str(change)[:80]!r}", "report this as an engine bug")
    return change
