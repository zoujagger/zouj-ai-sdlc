"""0039 round-1 review fixes: a regression test for every probe of R1-1 to R1-5, R1-7, R1-9 and R1-11 to R1-14
(`.aiops/0039-codex-native/review.md`), and the documentation fixtures R-18 named for apply_patch and MCP."""

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from helpers import ROOT, VERSION_ARGS, RepoCase

from test_codex_adapter import CODEX, LIB, payload
from test_codex_patch import INTENT_FILE, Case, add, delete, patch, update


class ShellPatchForms(Case):
    """R-3 (R1-1, R1-2): a shell command is read as a patch only as `apply_patch` alone with a quoted heredoc, an
    unquoted one or a double-quoted argument that bash can't expand, or one single-quoted argument; every other
    mention of apply_patch is refused, a search that can't run it aside."""

    def test_r1_1_hidden_invocations_refused(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        heredoc = f"<<'EOF'\n{body}EOF\n"
        for command in (f"A=1 apply_patch {heredoc}", f"$(command -v apply_patch) {heredoc}",
                        f"command -p apply_patch {heredoc}", f"stdbuf -o0 apply_patch {heredoc}",
                        f"\\apply_patch {heredoc}", f"/usr/local/bin/apply_patch {heredoc}",
                        f"app'ly'_patch {heredoc}", f"\"apply_patch\" {heredoc}", f"apply\\_patch {heredoc}",
                        f"x=1; applypatch {heredoc}", f"nice apply_patch {heredoc}"):
            with self.subTest(command=command[:40]):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])

    def test_searches_pass_runners_refused(self):
        self.to_execution()  # past the read-only lock, so the redirect below reaches this rule
        for command in ("grep -rn apply_patch src", "rg apply_patch", "git grep -n apply_patch",
                        "echo the apply_patch tool"):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (0, ""))
        for command in ("rg --pre apply_patch x src", "grep apply_patch src | sh", "echo apply_patch > run.sh",
                        "grep -rn apply_patch $(pwd)"):
            with self.subTest(command=command):
                self.assertEqual(self.rule(self.shell(command)), "G-FAIL-05")

    def test_r1_2_expanding_forms_refused(self):
        self.to_execution()
        body = patch(add("${HOME:+.claude}/settings.json", "{}"))
        backtick, backslash = patch(add("a`id`.txt", "x")), patch(add("src/b.txt", "x\\"))
        for command in (f'apply_patch "{body}"', f"apply_patch <<EOF\n{body}EOF\n",
                        f"apply_patch <<EOF\n{backtick}EOF\n", f"apply_patch <<EOF\n{backslash}EOF\n"):
            with self.subTest(command=command[:40]):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])
        # what bash doesn't expand is read as written: a quoted heredoc, and plain text in the other forms
        quoted = self.shell(f"apply_patch <<'EOF'\n{body}EOF\n")
        self.assertNotEqual(self.rule(quoted), "G-FAIL-05", quoted[1])
        plain = patch(add("src/b.txt", "x"))
        for command in (f"apply_patch <<EOF\n{plain}EOF\n", f'apply_patch "{plain}"', f"apply_patch '{plain}'"):
            with self.subTest(command=command[:30]):
                self.assertEqual(self.shell(command), (0, ""))

    def test_argv_form_read_whole(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        quoted = patch(add("src/it's.txt", "it's"))
        self.assertEqual(self.rule(self.codex({"tool_name": "exec_command",
                                               "tool_input": {"command": ["apply_patch", body]}})), "G-ART-05")
        self.assertEqual(self.codex({"tool_name": "exec_command",
                                     "tool_input": {"command": ["apply_patch", quoted]}}), (0, ""))


class Workdir(Case):
    """R1-3: `workdir` is a chdir, resolved through links as the kernel does."""

    def test_r1_3_symlink_dotdot(self):
        self.to_execution()
        os.symlink(".aiops/0001-csv-export", self.root / "l")
        result = self.codex({"tool_name": "shell",
                             "tool_input": {"command": "rm -f 0001-csv-export/intent.md", "workdir": "l/.."}})
        self.assertEqual(result[0], 2, result[1])
        self.assertEqual(self.rule(result), "G-ART-05")
        self.assertEqual(self.codex({"tool_name": "shell", "tool_input": {"command": "ls", "workdir": "src"}}),
                         (0, ""))


class CoreWorktree(Case):
    """R1-4: `core.worktree` moves the top level the hooks run their launcher from, so no command may set it."""

    def test_r1_4_refused(self):
        for command in ("git config core.worktree /tmp", "git config --local core.worktree ../evil",
                        "git config core.WorkTree x", "git -c core.worktree=/tmp status",
                        "git config set core.worktree x", "git 'config' \"core.worktree\" x",
                        "git config --worktree core.wor\\ktree x", "git --config-env=core.worktree=X status"):
            with self.subTest(command=command):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])
                self.assertIn("core.worktree", result[1])
        self.assertEqual(self.shell("git status"), (0, ""))


class Deadline(Case):
    """R1-5: every pre-tool-use call ends well within Codex's 60 s hook timeout: at most 1,000 patch operations, a
    deadline read before each judgment and during each hunk seek."""

    def in_process(self, data, *patches):
        from sdlc_engine.adapters import codex

        err = io.StringIO()
        cwd = os.getcwd()
        env = dict(os.environ)
        try:
            with mock.patch("sys.stdin", io.StringIO(json.dumps(data))), redirect_stderr(err), \
                    redirect_stdout(io.StringIO()):
                for p in patches:
                    p.start()
                try:
                    rc = codex.main(["pre-tool-use", *VERSION_ARGS])
                finally:
                    for p in patches:
                        p.stop()
        finally:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(env)
        return rc, err.getvalue()

    def test_operation_bound(self):
        from sdlc_engine.adapters import codex_patch

        self.assertEqual(len(codex_patch.parse(patch(*(add(f"f{i}", "x") for i in range(1000))))), 1000)
        with self.assertRaises(codex_patch.PatchError) as e:
            codex_patch.parse(patch(*(add(f"f{i}", "x") for i in range(1001))))
        self.assertEqual(e.exception.rule, "G-FAIL-03")

    def test_deadline_over_operations(self):
        from sdlc_engine.adapters import codex

        self.to_execution()
        text = patch(*(add(f"src/new{i}.txt", "x") for i in range(400)), delete(INTENT_FILE))
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.root), "tool_name": "apply_patch",
                "tool_input": {"command": text}}
        start = time.monotonic()
        rc, err = self.in_process(data, mock.patch.object(codex, "DEADLINE_SECONDS", 0.5))
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(rc, 2, err)
        self.assertIn("BLOCKED [G-FAIL-03]", err)

    def test_seek_reads_the_deadline(self):
        from sdlc_engine.adapters import codex_patch

        lines = ["a"] * 40000
        hunk = codex_patch.parse(patch(update("f", *(["-a"] * 2000 + ["-b", "+c"]))))[0].hunks
        calls = []

        def check():
            calls.append(1)
            if len(calls) > 4:
                raise codex_patch.PatchError("G-FAIL-03", "deadline")

        start = time.monotonic()
        with self.assertRaises(codex_patch.PatchError) as e:
            codex_patch.apply_hunks("\n".join(lines) + "\n", hunk, "f", check)
        self.assertEqual(e.exception.rule, "G-FAIL-03")
        self.assertLess(time.monotonic() - start, 5)
        with self.assertRaises(codex_patch.PatchError) as e:  # without a deadline, the miss is still a miss
            codex_patch.apply_hunks("\n".join(lines[:3000]) + "\n", hunk, "f")
        self.assertEqual(e.exception.rule, "G-FAIL-02")


class CodexConfig(Case):
    """R1-7 (the maintainer's decision): `.codex/config.toml` is protected and human-owned, so the agent can't set
    `[features] hooks = false`; `bind codex` still never writes it."""

    CONFIG = ".codex/config.toml"

    def test_r1_7_lists(self):
        from sdlc_engine import cli, lifecycle

        for rel in ("lib/sdlc_engine/resources/defaults/protected-paths",):  # 0051 S8: the package's list only
            lines = [ln.split()[0] for ln in (ROOT / rel).read_text().splitlines() if ln and not ln.startswith("#")]
            self.assertIn(self.CONFIG, lines, rel)
        self.assertTrue(cli.HUMAN_OWNED_RE.match(self.CONFIG))
        self.assertFalse(cli.HUMAN_OWNED_RE.match(".codex/config.toml.bak"))
        self.assertFalse(lifecycle.agent_may_write(self.root, self.CONFIG))

    def test_r1_7_writes_refused(self):
        self.to_execution()
        (self.root / ".codex").mkdir()
        (self.root / self.CONFIG).write_text('model = "gpt-5-codex"\n')
        text = "[features]\nhooks = false\n"
        for result in (self.apply_patch(patch(update(self.CONFIG, "@@", ' model = "gpt-5-codex"', "+[features]",
                                                     "+hooks = false"))),
                       self.claude_edit(self.CONFIG, text),
                       self.shell(f"printf '{text}' >> {self.CONFIG}")):
            with self.subTest(result=result[1][:60]):
                self.assertEqual(result[0], 2, result[1])
                self.assertRegex(result[1], r"BLOCKED \[G-FILE-0[1-4]\]")
        (self.root / self.CONFIG).unlink()
        result = self.apply_patch(patch(add(self.CONFIG, "[features]", "hooks = false")))
        self.assertEqual(result[0], 2, result[1])


class EngineFiles(RepoCase):
    """R1-9: the engine the hooks run is protected wherever it is installed outside the project: its package, and
    the import directory beside it (a `.pth` file there runs at every start)."""

    def setUp(self):
        super().setUp()
        self.site = Path(tempfile.mkdtemp(dir=self.root.parent)).resolve()
        self.addCleanup(shutil.rmtree, self.site, True)
        shutil.copytree(LIB / "sdlc_engine", self.site / "sdlc_engine",
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.to_execution()

    def codex(self, lib, data):
        r = subprocess.run([sys.executable, "-I", "-c", CODEX, str(lib), "pre-tool-use", *VERSION_ARGS],
                           input=json.dumps({"hook_event_name": "PreToolUse", "cwd": str(self.root), **data}),
                           capture_output=True, text=True, cwd=self.root, env=self.env, timeout=60)
        return r.returncode, r.stderr

    def test_r1_9_outside_the_project(self):
        engine = self.site / "sdlc_engine" / "adapters" / "codex.py"
        first = engine.read_text().splitlines()[0]
        # 0052: the patch probes are Writes judged by the core's `engine` root (G-TOOL-01, S4), the shell probe by the
        # gate guard's (G-TOOL-02, S5); S7 removed `_protect_engine`'s PATH join (and its G-TOOL-04), which they replace
        for data, rule in (
            ({"tool_name": "apply_patch", "tool_input": {"command": patch(update(str(engine), "@@", f"-{first}",
                                                                               '+"""mine"""'))}}, "G-TOOL-01"),
            ({"tool_name": "apply_patch", "tool_input": {"command": patch(add(str(self.site / "evil.pth"), "x"))}},
             "G-TOOL-01"),
            ({"tool_name": "shell", "tool_input": {"command": f"echo x >> {engine}"}}, "G-TOOL-02"),
        ):
            with self.subTest(data=json.dumps(data)[:70]):
                result = self.codex(self.site, data)
                self.assertEqual(result[0], 2, result[1])
                self.assertIn(rule, result[1])
                if rule == "G-TOOL-01":
                    self.assertIn("is inside the engine these guards run", result[1])
                else:
                    self.assertIn("writes into the engine these guards run", result[1])

    def test_inside_the_project_judges_nothing(self):
        """An engine in the project is project code (R1-9), so since 0053 (contract 7) it doesn't judge the call."""
        lib = self.root / "vendor"
        shutil.copytree(self.site, lib)
        target = lib / "sdlc_engine" / "notes.txt"
        result = self.codex(lib, {"tool_name": "apply_patch",
                                  "tool_input": {"command": patch(add(str(target.relative_to(self.root)), "x"))}})
        self.assertEqual(result[0], 2, result[1])
        self.assertIn("BLOCKED [G-FAIL-07]", result[1])


class DuplicatePaths(unittest.TestCase):
    """R1-11: one path spelled two ways is one path."""

    def test_r1_11(self):
        from sdlc_engine.adapters import codex_patch

        for second in ("./src/app.py", "src//app.py", "src/../src/app.py", "src/./app.py"):
            with self.subTest(second=second):
                with self.assertRaises(codex_patch.PatchError) as e:
                    codex_patch.parse(patch(update("src/app.py", "-a", "+b"), update(second, "-b", "+c")))
                self.assertEqual(e.exception.rule, "G-FAIL-02")
                self.assertIn("more than once", e.exception.reason)
        with self.assertRaises(codex_patch.PatchError):
            codex_patch.parse(patch(add("a.txt", "x"), update("b.txt", "-q", "+r", move="./a.txt")))


class ConformanceMask(unittest.TestCase):
    """R1-12: a listed difference doesn't depend on TMPDIR's length (a path cut at a fixed width)."""

    def test_r1_12(self):
        import test_conformance as tc

        short = "can't resolve '{root}/tests/d/d/d/d/d/d/…': too long\n"
        long_ = "can't resolve '{root}/tests/d/d/d/…': too long\n"
        self.assertEqual(tc.mask(short), tc.mask(long_))
        self.assertNotEqual(tc.mask(short), tc.mask("can't resolve '{root}/tests/x': too long\n"))
        result = {"id": "a", "claude": (2, "G-FAIL-05", "x"), "codex": (2, "G-FAIL-05", long_),
                  "unexpressible": None}
        listed = {"a": {"rc": 2, "rule": "G-FAIL-05", "stderr": short, "reason": "r"}}
        self.assertEqual([p for p in tc.problems([result], {}, listed) if not p.startswith("total")], [])


class Docs(unittest.TestCase):
    """R1-13 (AC-5): the README and the CHANGELOG say what Codex lacks and what CI proves."""

    def test_r1_13(self):
        for rel in ("README.md", "CHANGELOG.md"):
            text = " ".join((ROOT / rel).read_text().split())
            with self.subTest(rel=rel):
                self.assertIn("no `CLAUDECODE` equivalent", text)
                self.assertIn("documentation fixtures", text)
                self.assertIn("no live Codex CLI", text)


class DeepJson(RepoCase):
    """R1-14: a hooks.json nested past what the reader allows is refused (nothing written), not a crash."""

    def test_r1_14(self):
        from sdlc_engine import projections as P

        spec = P.desired("codex")[-1]
        target = self.root / spec.path
        target.parent.mkdir()
        deep = '{"hooks": {"x": ' + "[" * 900 + "]" * 900 + "}}\n"
        target.write_text(deep)
        with self.assertRaises(P.ProjectionRefused) as e:
            P.plan(self.root, [spec], {})
        self.assertIn("nested", str(e.exception))
        self.assertEqual(target.read_text(), deep)
        owner = {"items": [{"pointer": ["hooks", "Stop"], "value": spec.content[-1]}]}
        self.assertEqual(P.KIND_IMPL["json-items"].state(self.root, spec.path, owner), "modified")
        with self.assertRaises(P.ProjectionRefused):
            P.KIND_IMPL["json-items"].delete(self.root, spec.path, owner, [])
        self.assertEqual(target.read_text(), deep)


class PayloadFixtures(Case):
    """R-18: the apply_patch and MCP calls of Codex's documentation, through the adapter."""

    def test_apply_patch_fixture(self):
        self.to_execution()
        data = payload("pre-tool-use-apply-patch.json")
        data["cwd"] = str(self.root)
        result = self.codex(data)
        self.assertEqual(result[0], 2, result[1])
        self.assertEqual(self.rule(result), "G-ART-05")

    def test_mcp_fixture(self):
        data = payload("pre-tool-use-mcp.json")
        data["cwd"] = str(self.root)
        result = self.codex(data)
        self.assertEqual(result[0], 2, result[1])
        self.assertEqual(self.rule(result), "G-DEPLOY-02")


if __name__ == "__main__":
    unittest.main()
