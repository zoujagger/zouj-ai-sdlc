"""0029 S3 (AC-3, AC-7): `forges/github.py`, the GitHub ForgeAdapter the CI audit reads reviews through.

Every request goes through a patched `urllib.request.urlopen`: no test reaches the network. Each failure is a
ForgeError that names the reason and the procedure, and no message carries the token.
"""

import io
import json
import socket
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine.forges import github  # noqa: E402

TOKEN = "s3cr3t-t0ken-value"


class Response(io.BytesIO):
    """What urlopen returns: a readable body with a status, usable as a context manager."""

    def __init__(self, body, status=200):
        super().__init__(body if isinstance(body, bytes) else json.dumps(body).encode())
        self.status = status

    def getcode(self):
        return self.status


class Forge(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.event = Path(self._tmp.name) / "event.json"
        self.event.write_text(json.dumps({"pull_request": {"number": 12}}))
        self.env = {
            "GITHUB_TOKEN": TOKEN,
            "GITHUB_REPOSITORY": "octo/repo",
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_EVENT_PATH": str(self.event),
        }
        self.requests = []

    def serve(self, *bodies):
        """Patch urlopen to answer each request with the next body (an exception is raised instead)."""
        answers = list(bodies)

        def urlopen(req, timeout=None):
            self.requests.append((req, timeout))
            answer = answers.pop(0)
            if isinstance(answer, BaseException):
                raise answer
            return answer if isinstance(answer, Response) else Response(answer)

        return mock.patch.object(github, "_open", urlopen)  # 0029 S9: the no-redirect opener (R1-2)

    def forge(self, **env):
        return github.GitHubForge({**self.env, **env})

    def failure(self, *bodies, call=lambda f: f.reviews(12), **env):
        """The ForgeError raised for these answers; asserts the token never appears in it."""
        with self.serve(*bodies), self.assertRaises(github.ForgeError) as cm:
            call(self.forge(**env))
        err = cm.exception
        for text in (str(err), err.reason, err.procedure):
            self.assertNotIn(TOKEN, text)
        self.assertTrue(err.reason and err.procedure, err)
        return err

    # success

    def test_reviews_parsed_and_paginated(self):
        page1 = [{"user": {"login": f"u{i}"}, "state": "COMMENTED", "commit_id": "a" * 40} for i in range(100)]
        page2 = [{"user": {"login": "Alice"}, "state": "APPROVED", "commit_id": "b" * 40}]
        with self.serve(page1, page2):
            reviews = self.forge().reviews(12)
        self.assertEqual(len(reviews), 101)
        self.assertEqual(reviews[-1], github.Review("Alice", "APPROVED", "b" * 40))
        self.assertEqual(reviews[-1].login, "Alice")
        urls = [req.full_url for req, _ in self.requests]
        self.assertEqual(
            urls,
            [
                "https://api.github.com/repos/octo/repo/pulls/12/reviews?per_page=100&page=1",
                "https://api.github.com/repos/octo/repo/pulls/12/reviews?per_page=100&page=2",
            ],
        )
        req, timeout = self.requests[0]
        self.assertEqual(req.get_header("Authorization"), f"Bearer {TOKEN}")
        self.assertEqual(req.get_header("Accept"), "application/vnd.github+json")
        self.assertEqual(req.get_header("X-github-api-version"), "2022-11-28")
        self.assertEqual(req.get_method(), "GET")
        self.assertLessEqual(timeout, 10)

    def test_review_of_a_deleted_user(self):
        with self.serve([{"user": None, "state": "APPROVED", "commit_id": "c" * 40}]):
            self.assertEqual(self.forge().reviews(3), [github.Review("", "APPROVED", "c" * 40)])

    def test_pulls_for(self):
        body = [{"number": 5, "merged_at": "2026-12-13T10:00:00Z"}, {"number": 6, "merged_at": None}]
        with self.serve(body):
            self.assertEqual(self.forge().pulls_for("d" * 40), [(5, True), (6, False)])
        self.assertTrue(self.requests[0][0].full_url.startswith(
            f"https://api.github.com/repos/octo/repo/commits/{'d' * 40}/pulls?"))  # fmt: skip

    def test_change_from_the_event(self):
        self.assertEqual(self.forge().change(), 12)
        self.assertIsNone(self.forge(GITHUB_EVENT_NAME="push").change())

    def test_pull_request_target_is_not_a_change(self):
        """0029 S9 (R1-5): R-3(a) names `pull_request` only; any other event reads as a push (merged PRs only)."""
        self.assertIsNone(self.forge(GITHUB_EVENT_NAME="pull_request_target").change())

    def test_redirect_refused(self):
        """0029 S9 (R1-2): a redirect is never followed, so the token goes to the first URL only, never to another
        host or over http; and the Authorization header is one urllib never copies to a redirect."""
        self.assertTrue(any(isinstance(h, github._NoRedirect) for h in github._OPENER.handlers))
        req = github.urllib.request.Request("https://api.github.com/repos/octo/repo/pulls/12/reviews")
        for target in ("https://evil.example/x", "http://api.github.com/x", "https://api.github.com/other"):
            with self.assertRaises(github.ForgeError) as cm:
                github._NoRedirect().redirect_request(req, None, 302, "Found", {}, target)
            self.assertIn("redirect", cm.exception.reason)
            self.assertNotIn(TOKEN, str(cm.exception))
        with self.serve([]):
            self.forge().reviews(12)
        sent = self.requests[0][0]
        self.assertEqual(sent.unredirected_hdrs.get("Authorization"), f"Bearer {TOKEN}")
        self.assertNotIn("Authorization", sent.headers)

    def test_enterprise_api_url(self):
        with self.serve([]):
            self.forge(GITHUB_API_URL="https://ghe.example.com/api/v3/").reviews(1)
        self.assertTrue(self.requests[0][0].full_url.startswith("https://ghe.example.com/api/v3/repos/octo/repo/"))

    def test_trust_reads_the_base(self):
        """trust() is the git side (approvals.trust): the config and roles, from the base when given."""
        with mock.patch.object(github, "_git_trust", return_value=({"profile": "team"}, {"intent": ["a"]})) as t:
            self.assertEqual(self.forge().trust("/r", "base"), ({"profile": "team"}, {"intent": ["a"]}))
        t.assert_called_once_with("/r", "base", None)

    def test_redirect_through_the_opener(self):
        """0029 S10: R1-2 end to end: a 302 served through `_open` (the real opener) raises ForgeError, and the
        redirect target is never requested."""
        import http.server
        import threading

        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path == "/start":
                    self.send_response(302)
                    self.send_header("Location", "/target")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"[]")

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        req = github.urllib.request.Request(f"http://127.0.0.1:{server.server_port}/start")
        req.add_unredirected_header("Authorization", f"Bearer {TOKEN}")
        with self.assertRaises(github.ForgeError) as cm:
            github._open(req, 5)
        self.assertIn("302", cm.exception.reason)
        self.assertEqual(hits, ["/start"])

    # failures: each a ForgeError, never a pass

    def test_http_errors(self):
        for status in (403, 404, 500):
            err = self.failure(urllib.error.HTTPError("https://x", status, "nope", {}, io.BytesIO(b"")))
            self.assertIn(str(status), err.reason)
            self.assertIn("/pulls/12/reviews", err.reason)

    def test_non_200_success(self):
        self.assertIn("204", self.failure(Response(b"", status=204)).reason)

    def test_timeout_and_network(self):
        for exc in (socket.timeout("timed out"), TimeoutError(), urllib.error.URLError("no route")):
            self.failure(exc)

    def test_bad_json(self):
        self.failure(Response(b"<html>"))
        self.failure({"message": "not a list"})
        self.failure([{"user": {"login": "a"}, "state": 3, "commit_id": "x"}])  # a state that isn't a string

    def test_too_many_pages(self):
        page = [{"user": {"login": "a"}, "state": "COMMENTED", "commit_id": "a" * 40}] * 100
        err = self.failure(*([page] * 101))
        self.assertIn("100 pages", err.reason)

    def test_budget(self):
        clock = iter([0.0, 0.0, 61.0, 61.0])
        page = [{"user": {"login": "a"}, "state": "COMMENTED", "commit_id": "a" * 40}] * 100
        with mock.patch.object(github.time, "monotonic", lambda: next(clock)):
            err = self.failure(page, page)
        self.assertIn("60 s", err.reason)

    def test_missing_environment(self):
        for name in ("GITHUB_TOKEN", "GITHUB_REPOSITORY"):
            env = {k: v for k, v in self.env.items() if k != name}
            with self.assertRaises(github.ForgeError) as cm:
                github.GitHubForge(env)
            self.assertIn(name, cm.exception.reason)
            self.assertNotIn(TOKEN, str(cm.exception))
        self.event.unlink()
        with self.assertRaises(github.ForgeError) as cm:
            self.forge().change()
        self.assertIn("GITHUB_EVENT_PATH", cm.exception.reason)

    def test_https_only(self):
        for url in ("http://api.github.com", "file:///etc/passwd", "ftp://x"):
            with self.assertRaises(github.ForgeError) as cm:
                self.forge(GITHUB_API_URL=url)
            self.assertIn("https", cm.exception.reason)

    def test_bad_inputs_refused_before_any_request(self):
        with self.serve():  # no answer queued: a request would fail the test with IndexError
            for bad in ("12/../../x", -1, "1 2"):
                with self.assertRaises(github.ForgeError):
                    self.forge().reviews(bad)
            with self.assertRaises(github.ForgeError):
                self.forge().pulls_for("not-a-sha")
        self.assertEqual(self.requests, [])


if __name__ == "__main__":
    unittest.main()
