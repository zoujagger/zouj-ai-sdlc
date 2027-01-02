"""Shared fixtures: a throwaway git repo initialized for zouj-ai-sdlc, and valid artifact bodies."""

import contextlib
import hashlib
import json
import os
import pwd
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine import _version, approvals  # noqa: E402

SDLC = str(ROOT / "bin" / "sdlc")

# 0053 R-19: the developer's own engines record (ADR 0011), from the account's home and never $HOME.
REAL_RECORD_PATH = os.path.join(pwd.getpwuid(os.getuid()).pw_dir, ".config", "zouj-ai-sdlc", "engines")


def architecture():
    """docs/architecture.md with the detailed gap notes of docs/known-gaps.md put back where it links to them."""
    page, notes = ((ROOT / "docs" / n).read_text() for n in ("architecture.md", "known-gaps.md"))
    link = "**Detailed gap notes (by intent):** [known-gaps.md](known-gaps.md).\n"
    assert page.count(link) == 1, "docs/architecture.md must link to known-gaps.md once"
    return page.replace(link, notes[notes.index("<details>\n") :])


def record_snapshot(path):
    """(lexists, st_mtime_ns, st_size, sha256) of a record: never through a link, never more than 64 KiB read."""
    try:
        st = os.lstat(path)
    except OSError:
        return (False, 0, 0, "")
    digest = ""
    if stat.S_ISREG(st.st_mode):
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            digest = "unreadable"
        else:
            with os.fdopen(fd, "rb") as f:
                digest = hashlib.sha256(f.read(65536)).hexdigest()
    return (True, st.st_mtime_ns, st.st_size, digest)


REAL_RECORD = record_snapshot(REAL_RECORD_PATH)  # taken at import, before any test runs


def real_record_changed():
    return record_snapshot(REAL_RECORD_PATH) != REAL_RECORD


def render_binding(name, dest, py, lib, version):
    """Write the binding template `name` bound to an engine (0053 S11, S12) at `dest`, and return `dest`."""
    from sdlc_engine import engine_record, projections

    text = (ROOT / "lib/sdlc_engine/resources/templates/bindings" / name).read_text(encoding="utf-8")
    engine = engine_record.Engine(str(py), str(lib), version)
    Path(dest).write_text(projections.render_engine(text, engine), encoding="utf-8")
    return dest


def render_launcher(harness, dest, py, lib, version):
    """The `codex` or `opencode` launcher bound to an engine."""
    return render_binding(f"{harness}-hook.sh", dest, py, lib, version)


@contextlib.contextmanager
def engine_placed():
    """The running engine, this checkout, counts as one that may be bound (0053 S15, S16): the real checks refuse a git
    work tree and every temporary directory. In-process only; tests/test_engine_record.py runs the real checks."""
    from unittest import mock

    from sdlc_engine import engine_record

    with mock.patch.object(engine_record, "location_problems", lambda *a: []), \
            mock.patch.object(engine_record, "placement", lambda *a: "static"):  # fmt: skip
        yield


# 0059: what a launcher bound to the engine under test passes after the event, and where a 0.7 launcher, which passes
# nothing, has to be for the engine to know it by its bytes
VERSION_ARGS = ("--launcher-version", _version.VERSION)


def put_old_launcher(root, *harnesses):
    """The launcher every 0.7 release wrote, at the path its hooks run."""
    for harness in harnesses or ("codex", "opencode"):
        path = Path(root) / f".{harness}" / "sdlc-hook.sh"
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((ROOT / "tests" / "fixtures" / "launchers" / f"{harness}-hook-0.7.4.sh").read_bytes())


class PlacedEngine:
    """Before RepoCase in a class's bases: `run_sdlc` calls `cli.main` in this process, under engine_placed(), as a
    subprocess from this checkout can't bind codex or opencode (0053 S16). Same arguments and result."""

    placed = staticmethod(engine_placed)

    def run_sdlc(self, *args, stdin="", env=None):
        import io
        from unittest import mock

        from sdlc_engine import cli

        out, err, cwd = io.StringIO(), io.StringIO(), os.getcwd()
        with mock.patch.dict(os.environ, {**self.env, **(env or {})}, clear=True), self.placed(), \
                mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):  # fmt: skip
            os.chdir(self.root)
            try:
                code = cli.main(list(args))
            finally:
                os.chdir(cwd)
        return subprocess.CompletedProcess(args, code, out.getvalue(), err.getvalue())


class HomeIsolation:
    """A mixin, before TestCase: each test gets its own empty HOME, and fails if the real engines record changed."""

    def setUp(self):
        super().setUp()
        self.temp_home = Path(tempfile.mkdtemp(suffix=".home")).resolve()  # mkdtemp makes it 0700
        self._home_before = os.environ.get("HOME")
        os.environ["HOME"] = str(self.temp_home)
        if hasattr(self, "env"):
            self.env["HOME"] = str(self.temp_home)

    def tearDown(self):
        if self._home_before is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._home_before
        shutil.rmtree(self.temp_home, ignore_errors=True)
        super().tearDown()
        if real_record_changed():
            self.fail(f"the real engines record changed during this test: {REAL_RECORD_PATH}")

INTENT = """---
id: {id}
title: CSV export
status: Draft
owner: po
created: 2026-10-30
---
# Intent: CSV export

## Problem
Users cannot export contacts.

## Desired outcome
A CSV download exists.

## Users & systems affected
- Users: sales reps

## Constraints
- none

## Out of scope
- XLSX

## Open questions
- [ ] Max rows? (po)
"""

SPEC = """---
id: {id}
title: CSV export
status: Draft
risk: low
---
# Spec

## Summary
Export contacts.

## Requirements
- R-1 export

## Acceptance criteria
- **AC-1**: Given contacts, when exporting, then a CSV is returned.
- **AC-2**: Given another tenant, when exporting, then 403.

## Data model
No change.

## API contracts
GET /contacts.csv

## Security & data-leak flags
- tenant isolation

## Architecture
Reuse the list query.

## Rollout & rollback
Flag `csv_export`.

## Open questions
- none
"""

PLAN = """---
id: {id}
title: CSV export
status: Draft
---
# Plan

## Approach
Small.

## Steps
- [ ] **S1**: add the endpoint (AC-1)
- [ ] **S2**: tenant check (AC-2)

## Risks
| Risk | L | I | M |
|---|---|---|---|

## Test definitions
| AC | Test |
|---|---|
| AC-1 | tests/test_csv.py::test_export |
| AC-2 | tests/test_csv.py::test_tenant |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
"""

REVIEW = """---
id: {id}
verdict: {verdict}
commit: {commit}
score: 90/100
---
# Review

## Summary
ok

## Spec conformance
| AC-1 | met | | AC-2 | met |

## Security
None found.

## Plan conformance
ok

## Test-first evidence
ok

## Score
90
"""


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()


_KEYS = tempfile.TemporaryDirectory()  # throwaway SSH signing keys, generated once per test run


def signing_key(name="owner", passphrase=""):
    """Path of an ed25519 private key (its .pub sits next to it), created on first use."""
    key = Path(_KEYS.name) / name
    if not key.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", passphrase, "-C", name, "-f", str(key)], check=True)
    return key


def allowed_signer_line(email, key):
    return f'{email} namespaces="git" {Path(f"{key}.pub").read_text().strip()}\n'


class RepoCase(HomeIsolation, unittest.TestCase):
    """Each test gets a fresh repo at self.root with `.aiops/` and intent 0001 on branch feat/0001-csv-export."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in (
                "CLAUDECODE",
                "CLAUDE_CODE_CHILD_SESSION",
                "OPENCODE",  # 0040 R-7: an agent marker, as the two above
                "AIOPS_INTENT",
                "SDLC_HOOK_PROFILE",
                "CLAUDE_PROJECT_DIR",
                "SSH_AUTH_SOCK",
                "SSH_AGENT_PID",
            )
        }
        # Each test gets its own throwaway global git config (repo-local keys outside an allow-list are refused).
        self.gitconfig = self.root.parent / f"{self.root.name}.gitconfig"
        self.gitconfig.write_text("")
        self.env.update({"GIT_CONFIG_GLOBAL": str(self.gitconfig), "GIT_CONFIG_NOSYSTEM": "1"})
        self._saved_env = dict(os.environ)
        os.environ.clear()
        os.environ.update(self.env)
        super().setUp()  # HOME, before the first git or engine call
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.name", "Human Owner")
        git(self.root, "config", "user.email", "owner@example.com")
        git(self.root, "config", "commit.gpgsign", "false")
        (self.root / "README.md").write_text("x\n")
        (self.root / "src").mkdir()
        (self.root / "src" / "app.py").write_text("x = 1\n")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "init")
        (self.root / ".aiops" / "state").mkdir(parents=True)
        (self.root / ".aiops" / "config").mkdir()
        # 0029: no signing. The fixture is a solo repo; a v0.4.4 signer list stays only as an ignored file.
        self.signers = self.root / ".aiops" / "config" / "allowed-signers"
        (self.root / ".aiops" / "config.json").write_text('{"profile": "solo"}')
        self.d = self.root / ".aiops" / "0001-csv-export"
        self.d.mkdir()
        git(self.root, "switch", "-qc", "feat/0001-csv-export")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self._saved_env)
        self._tmp.cleanup()
        self.gitconfig.unlink(missing_ok=True)
        super().tearDown()

    # artifact helpers
    def write(self, kind, text):
        (self.d / f"{kind}.md").write_text(
            text.format(id="0001", verdict="PASS", commit="0" * 40) if "{id}" in text else text
        )

    def approve(self, kind):
        ok, msg = approvals.approve(self.root, self.d, kind, via="test")
        self.assertTrue(ok, msg)
        return msg

    def to_execution(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        self.approve("plan")

    def hook_input(self, tool, **ti):
        return {"tool_name": tool, "tool_input": ti, "cwd": str(self.root), "hook_event_name": "PreToolUse"}

    def run_sdlc(self, *args, stdin="", env=None):
        return subprocess.run(
            [sys.executable, SDLC, *args],
            cwd=self.root,
            input=stdin,
            capture_output=True,
            text=True,
            env={**self.env, **(env or {})},
        )

    def hook(self, event, payload, env=None):
        return self.run_sdlc("hook", event, stdin=json.dumps(payload), env=env)


class LockWork:
    """0023 S9/S18 (R-10, AC-5): the work the bash rule does in-process under the test lock, counted with no clock.
    A test case mixes it in and defines `work_call(content)`, the locked `ToolCall` to decide."""

    @staticmethod
    def fake_clock(start=0.0):
        """A clock that moves only when a test moves it: `[now]`, and the patches that put it under the lists'
        deadline and the secret scan's (`lists.time.monotonic`, `secret_scan._now`)."""
        import types
        from contextlib import ExitStack
        from unittest import mock

        from sdlc_engine import secret_scan
        from sdlc_engine.core import lists

        now = [start]
        stack = ExitStack()
        stack.enter_context(mock.patch.object(lists, "time", types.SimpleNamespace(monotonic=lambda: now[0])))
        stack.enter_context(mock.patch.object(secret_scan, "_now", lambda: now[0]))
        return now, stack

    def lock_work(self, tokens, lexical=None):
        """The work the bash rule does, in-process and under the lock, on `cat <tokens> > out.txt`: its list matches
        (by list), `paths.lexical_path` and `paths.real_path` calls and subprocesses started (each refused), on a clock
        that never moves (a slow host can't reach a deadline). `lexical` replaces `paths.lexical_path` (the mutant
        check). Returns (counts, decision or exception)."""
        from unittest import mock

        from sdlc_engine.core import paths
        from sdlc_engine.core.lists import ListSet
        from sdlc_engine.core.rules import bash

        counts = {"test-paths": 0, "secret-paths": 0, "lexical_path": 0, "real_path": 0, "subprocess": 0}
        match, lexical_path, real_path = ListSet.match, lexical or paths.lexical_path, paths.real_path

        def counted(key, fn):
            def wrapper(*a, **kw):
                counts[key] += 1
                return fn(*a, **kw)

            return wrapper

        def listed(lists, name, rel):
            counts[name] = counts.get(name, 0) + 1
            return match(lists, name, rel)

        def spawn(*a, **kw):
            counts["subprocess"] += 1
            raise OSError("the lock's word loop starts no subprocess")

        call = self.work_call("cat " + " ".join(tokens) + " > out.txt")
        _, clock = self.fake_clock()
        with clock, mock.patch.object(ListSet, "match", listed), mock.patch.object(subprocess, "Popen", spawn), \
                mock.patch.object(os, "system", spawn), mock.patch.object(paths, "real_path", counted("real_path", real_path)), \
                mock.patch.object(paths, "lexical_path", counted("lexical_path", lexical_path)):  # fmt: skip
            try:
                result = bash.decide(call)
            except Exception as e:  # noqa: BLE001 - reported by assertLinearWork after the counts
                result = e
        return counts, result

    def assertLinearWork(self, tokens, lexical=None):
        """0023 S9 (R-10): per word (the tokens, `cat` and `out.txt`) at most 2 test-paths matches (as written, and once
        more for a `..`/`.`/`//` form from the root; each match covers the plugin's and the project's list) and at
        most 2 secret-paths matches (the scan's), at most 1 `lexical_path` per token, and for the whole call no
        `real_path` and no subprocess. The rule must allow the command. Returns the counts."""
        n, words = len(tokens), len(tokens) + 2
        counts, result = self.lock_work(tokens, lexical)
        self.assertEqual(counts["subprocess"], 0, f"subprocesses started: {counts}")
        self.assertEqual(counts["real_path"], 0, f"paths resolved: {counts}")
        self.assertLessEqual(counts["lexical_path"], n, f"lexical_path calls: {counts}")
        self.assertLessEqual(counts["test-paths"], 2 * words, f"test-paths matches: {counts}")
        self.assertLessEqual(counts["secret-paths"], 2 * words, f"secret-paths matches: {counts}")
        self.assertNotIsInstance(result, Exception, f"the rule raised: {result!r}")
        self.assertTrue(result.allowed, result.message() if not result.allowed else "")
        return counts

    @staticmethod
    def per_token_mutants():
        """S9's committed mutants, the 0020 S41 regression: a `paths.lexical_path` that also resolves the path, or
        starts a subprocess, per `..` token. The work count must fail on both, so it can't go vacuous."""
        from sdlc_engine.core import paths

        orig = paths.lexical_path

        def resolves(path, cwd):
            try:
                paths.real_path(path, cwd)
            except Exception:  # noqa: BLE001 - only the call is counted
                pass
            return orig(path, cwd)

        def spawns(path, cwd):
            subprocess.run(["true"], check=False)
            return orig(path, cwd)

        return (("real_path per token", resolves), ("a subprocess per token", spawns))
