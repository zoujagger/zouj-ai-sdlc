"""0053 S11, S12 (AC-1, AC-5; contracts 1, 2): the Codex and OpenCode launchers run the interpreter and the engine
directory recorded when they were bound, and nothing else: no environment variable, no PATH, no working tree."""

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helpers import ROOT, VERSION_ARGS, HomeIsolation, put_old_launcher, render_binding, render_launcher

NODE = shutil.which("node")
FIXTURES = ROOT / "tests" / "fixtures" / "launchers"
PRE_F2 = {
    "codex": ("codex-hook-0.7.4.sh", "f4b9328d0addd12237e3b55773e566bd8d8e8e347f9b9b75cae907dc5ae6c94a"),
    "opencode": ("opencode-hook-0.7.4.sh", "04296a4e76408243880ed306f4b80d649a2e913271c2f755e6eb9cd55613cdbc"),
}
VERSION = "1.2.3"
GUARD = {"codex": "pre-tool-use", "opencode": "tool"}
OTHERS = {"codex": ("user-prompt-submit", "stop"), "opencode": ("idle",)}
NAMED_IN = {"codex": ".codex/hooks.json", "opencode": "the OpenCode plugin"}
REVIEW = {"codex": ", then review the hooks in /hooks", "opencode": ""}

FAKE = """import json, os, sys, time
def main(argv):
    with open(os.environ["FAKE_LOG"], "a") as f:
        f.write(json.dumps({"who": %r, "argv": argv, "py": sys.executable}) + "\\n")
    sys.stdin.read()
    mode = os.environ.get("FAKE_MODE", "0")
    if mode == "raise":
        raise RuntimeError("engine failure")
    if mode == "sleep":
        time.sleep(30)
    sys.stderr.write(os.environ.get("FAKE_ERR", ""))
    return int(mode)
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
"""


def fake_engine(lib, who="recorded", checks=True):
    pkg = Path(lib) / "sdlc_engine" / "adapters"
    pkg.mkdir(parents=True)
    (pkg.parent / "__init__.py").write_text("")
    if checks:  # 0059: an engine that compares versions has this module; an older one doesn't
        (pkg.parent / "_version.py").write_text(f'VERSION = "{VERSION}"\n')
    (pkg / "__init__.py").write_text("")
    for name in ("codex", "opencode"):
        (pkg / f"{name}.py").write_text(FAKE % who)
    return str(lib)


class Case(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.tmp = Path(tempfile.mkdtemp(prefix="launcher-constants-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = self.tmp / "log"
        self.home = self.temp_home
        self.lib = fake_engine(self.home / "opt" / "lib")
        self.py = str(self.home / "opt" / "python")
        os.symlink(sys.executable, self.py)

    def launcher(self, harness, **kw):
        engine = {"py": self.py, "lib": self.lib, "version": VERSION, **kw}
        return render_launcher(harness, self.tmp / f"{harness}.sh", **engine)

    def run_it(self, harness, event=None, args=None, mode="0", cwd=None, launcher=None, **env):
        args = ("--engine", self.py, self.lib, VERSION) if args is None else args
        full = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "FAKE_LOG": str(self.log), "FAKE_MODE": mode, **env}
        return subprocess.run(["sh", str(launcher or self.launcher(harness)), event or GUARD[harness], *args], input="{}",
                              env=full, cwd=cwd or self.tmp, capture_output=True, text=True, timeout=60)  # fmt: skip

    def ran(self):
        return [json.loads(ln) for ln in self.log.read_text().splitlines()] if self.log.exists() else []


class Launchers(Case):
    """S11: the two shell launchers, with a fake engine that logs how it was run."""

    def each(self):
        for harness in GUARD:
            self.log.unlink(missing_ok=True)
            yield harness

    def test_constants_block(self):
        for harness in self.each():
            lines = Path(self.launcher(harness)).read_text().splitlines()
            self.assertEqual(lines[:5], ["#!/bin/sh", "# sdlc-launcher: 1", f"engine_py='{self.py}'",
                                         f"engine_lib='{self.lib}'", f"engine_version='{VERSION}'"])  # fmt: skip
            self.assertLessEqual(len(lines), 45)

    def test_runs_the_recorded_engine(self):
        venv = self.home / "venv"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True, capture_output=True)
        py = str(venv / "bin" / "python")
        planted_bin = self.tmp / "bin"
        planted_bin.mkdir()
        for name in ("python3", "python"):
            (planted_bin / name).write_text('#!/bin/sh\necho \'{"who": "PATH python"}\' >> "$FAKE_LOG"\n')
            (planted_bin / name).chmod(0o755)
        repo = self.tmp / "repo"
        fake_engine(repo / "lib", "working tree")
        fake_engine(repo / "top", "PYTHONPATH")
        other = fake_engine(self.tmp / "variable", "variable")
        for harness in self.each():
            r = self.run_it(harness, args=("--engine", py, self.lib, VERSION), cwd=repo,
                            launcher=self.launcher(harness, py=py), PATH=f"{planted_bin}:/usr/bin:/bin",
                            ZOUJ_SDLC_LIB=other, PYTHONPATH=str(repo / "top"))  # fmt: skip
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.ran(), [{"who": "recorded", "argv": [GUARD[harness], "--launcher-version", VERSION],
                                           "py": py}])  # fmt: skip

    def test_mismatch_blocks(self):
        good = ("--engine", self.py, self.lib, VERSION)
        wrong = {"none": (), "interpreter": (good[0], "/usr/bin/env", *good[2:]), "lib": (*good[:2], "/x", VERSION),
                 "version": (*good[:3], "1.2.4"), "a sixth argument": (*good, "x"), "flag": ("--engin", *good[1:]),
                 "a value missing": good[:3]}  # fmt: skip
        for harness in self.each():
            for name, args in wrong.items():
                with self.subTest(name):
                    r = self.run_it(harness, args=args)
                    self.assertEqual(r.returncode, 2)
                    self.assertEqual(r.stderr, (
                        f"BLOCKED [G-FAIL-04] by sdlc-hook: the engine named in {NAMED_IN[harness]} differs from the one "
                        "this launcher records, so the call is blocked.\nProcedure: tell the human; they run sdlc repair in "
                        f"their own terminal from the engine this repository should run{REVIEW[harness]}.\n"))  # fmt: skip
                    for event in OTHERS[harness]:
                        r = self.run_it(harness, event, args=args)
                        self.assertEqual((r.returncode, r.stdout), (0, ""))
                        self.assertRegex(r.stderr, r"\Azouj-ai-sdlc: the recorded engine [^\n]*\(mismatch\)[^\n]*\n\Z")
            self.assertEqual(self.ran(), [])

    def test_older_engine(self):
        """0059 S4 (R-5): an engine from before the version check can't judge a launcher that relies on it, even the one
        recorded here, moved back in place by a downgrade. Nothing of its adapter runs."""
        lib = fake_engine(self.home / "old" / "lib", "older", checks=False)
        for harness in self.each():
            launcher = self.launcher(harness, lib=lib)
            args = ("--engine", self.py, lib, VERSION)
            r = self.run_it(harness, args=args, launcher=launcher)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("No module named 'sdlc_engine._version'", r.stderr)
            self.assertIn("BLOCKED [G-FAIL-04] by sdlc-hook: the recorded zouj-ai-sdlc engine (", r.stderr)
            self.assertIn("run sdlc repair in their own terminal", r.stderr)
            for event in OTHERS[harness]:
                r = self.run_it(harness, event, args=args, launcher=launcher)
                self.assertEqual((r.returncode, r.stdout), (0, ""))
                self.assertIn(f"so its {event} hook was skipped. Run sdlc repair in your own terminal.", r.stderr)
            self.assertEqual(self.ran(), [])

    def test_missing_engine(self):
        plain = self.home / "opt" / "plain"
        plain.write_text("#!/bin/sh\n")
        plain.chmod(0o644)
        empty = self.home / "opt" / "empty"
        empty.mkdir()
        cases = {"no interpreter": {"py": str(self.home / "opt" / "gone")}, "not executable": {"py": str(plain)},
                 "no package": {"lib": str(empty)}, "no directory": {"lib": str(self.home / "opt" / "gone")}}  # fmt: skip
        for harness in self.each():
            for name, kw in cases.items():
                with self.subTest(name):
                    e = {"py": self.py, "lib": self.lib, **kw}
                    run = {"args": ("--engine", e["py"], e["lib"], VERSION), "launcher": self.launcher(harness, **kw)}
                    r = self.run_it(harness, **run)
                    what = (f"({e['lib']}, {VERSION}, run by {e['py']}) did not run (missing)").replace(str(self.home), "~")
                    self.assertEqual(r.returncode, 2)
                    self.assertEqual(r.stderr, (
                        f"BLOCKED [G-FAIL-04] by sdlc-hook: the recorded zouj-ai-sdlc engine {what}, so the call is blocked.\n"
                        "Procedure: tell the human; they reinstall that engine, or run sdlc repair in their own terminal "
                        "from the engine this repository should run.\n"))  # fmt: skip
                    for event in OTHERS[harness]:
                        r = self.run_it(harness, event, **run)
                        self.assertEqual((r.returncode, r.stderr), (0, (
                            f"zouj-ai-sdlc: the recorded engine {what}, so its {event} hook was skipped. Run sdlc repair in "
                            "your own terminal.\n")))  # fmt: skip

    def test_status_mapping(self):
        for harness in self.each():
            for mode, want in (("0", 0), ("2", 2), ("1", 2), ("3", 2), ("raise", 2)):
                with self.subTest(mode=mode):
                    r = self.run_it(harness, mode=mode)
                    self.assertEqual(r.returncode, want, r.stderr)
                    if mode in "02":
                        self.assertEqual(r.stderr, "")
                    else:
                        self.assertIn(f"did not run (status {mode if mode != 'raise' else 1}), so the call", r.stderr)
            for event in OTHERS[harness]:
                r = self.run_it(harness, event, mode="1")
                self.assertEqual(r.returncode, 0)
                self.assertIn(f"(status 1), so its {event} hook was skipped", r.stderr)
                self.assertEqual(self.run_it(harness, event, mode="2").returncode, 2)

    def test_signal_blocks(self):
        payload = self.tmp / "payload.json"
        payload.write_text("{}")
        for harness in self.each():
            env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "FAKE_LOG": str(self.log), "FAKE_MODE": "sleep"}
            with open(payload) as stdin:
                p = subprocess.Popen(["sh", str(self.launcher(harness)), GUARD[harness], "--engine", self.py, self.lib, VERSION],
                                     stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, text=True,
                                     start_new_session=True)  # fmt: skip
            deadline = time.time() + 20
            while not self.ran() and time.time() < deadline:
                time.sleep(0.05)
            os.killpg(p.pid, signal.SIGTERM)
            _, err = p.communicate(timeout=20)
            self.assertEqual(p.returncode, 2, err)
            self.assertIn("BLOCKED [G-FAIL-05]", err)

    def test_never_reads(self):
        for harness in self.each():
            text = Path(self.launcher(harness)).read_text()
            code = "\n".join(ln for ln in text.splitlines() if not ln.startswith(("#", "engine_")))
            for word in ("ZOUJ_SDLC_LIB", "PYTHONPATH", "python3", "-m sdlc_engine", "{{"):
                self.assertNotIn(word, code)

    def test_paths_are_data(self):
        """A home with a space and shell pattern characters is shown as `~` and quoted everywhere."""
        home = self.tmp / "my [home]*"
        lib = fake_engine(home / "a b" / "lib")
        for harness in self.each():
            launcher = self.launcher(harness, lib=lib)
            run = {"args": ("--engine", self.py, lib, VERSION), "launcher": launcher, "HOME": str(home)}
            self.assertEqual(self.run_it(harness, **run).returncode, 0)
            self.assertIn("(~/a b/lib, 1.2.3,", self.run_it(harness, mode="1", **run).stderr)
            run["HOME"] = ""
            self.assertIn(f"({lib}, 1.2.3,", self.run_it(harness, mode="1", **run).stderr)


@unittest.skipUnless(NODE or os.environ.get("CI"), "node isn't installed (CI installs it)")
class OpenCodePlugin(Case):
    """S12: the plugin names the same engine as its launcher, and passes the engine's warnings on."""

    def setUp(self):
        super().setUp()
        self.assertTrue(NODE, "CI must provide node for the OpenCode plugin tests")
        self.project = self.tmp / "project"
        (self.project / "src").mkdir(parents=True)
        (self.project / ".opencode").mkdir()
        self.hook = self.project / ".opencode" / "sdlc-hook.sh"
        self.plugin = self.tmp / "plugin.mjs"
        self.bind()

    def bind(self, **plugin):
        engine = {"py": self.py, "lib": self.lib, "version": VERSION}
        render_launcher("opencode", self.hook, **engine)
        render_binding("opencode-plugin.ts", self.plugin, **{**engine, **plugin})

    def run_plugin(self, scenario="tool", mode="0", **env):
        full = {"PATH": os.environ["PATH"], "HOME": str(self.home), "FAKE_LOG": str(self.log), "FAKE_MODE": mode, **env}
        r = subprocess.run([NODE, str(ROOT / "tests/fixtures/opencode-plugin-harness.mjs"), str(self.plugin),
                            str(self.project), scenario], capture_output=True, text=True, env=full, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_constants(self):
        self.bind(lib="/opt/é x/lib")
        lines = self.plugin.read_text().splitlines()
        code = [ln for ln in lines if not ln.startswith("//") or ln.startswith("// sdlc-")]
        self.assertEqual(code[0], "// sdlc-launcher: 1")
        m = re.fullmatch(r"const ENGINE = Object\.freeze\(\{ py: (\".*\"), lib: (\".*\"), version: (\".*\") \}\)", code[1])
        self.assertTrue(m, code[1])
        self.assertEqual([json.loads(v) for v in m.groups()], [self.py, "/opt/é x/lib", VERSION])
        self.assertTrue(code[1].isascii())
        self.assertNotIn("{{", self.plugin.read_text())

    def test_spawn_args(self):
        self.hook.write_text('#!/bin/sh\nfor a in "$0" "$@"; do echo "$a" >> "$FAKE_LOG"; done\n')
        for scenario in ("tool", "idle"):
            self.log.unlink(missing_ok=True)
            self.run_plugin(scenario, WAIT_MS="1000")
            self.assertEqual(self.log.read_text().splitlines(),
                             [str(self.hook), scenario, "--engine", self.py, self.lib, VERSION])  # fmt: skip

    def test_runs_the_recorded_engine(self):
        self.assertEqual(self.run_plugin()["outcome"], "allowed")
        self.assertEqual(self.ran(), [{"who": "recorded", "argv": ["tool", "--launcher-version", VERSION], "py": self.py}])

    def test_disagreement_refuses(self):
        self.bind(version="1.2.4")
        out = self.run_plugin()
        self.assertEqual(out["outcome"], "thrown")
        self.assertTrue(out["message"].startswith("BLOCKED [G-FAIL-04] by sdlc-hook: the engine named in the OpenCode"), out)
        out = self.run_plugin("idle", WAIT_MS="1000")
        self.assertIn("(mismatch)", "".join(out["warnings"]))
        self.assertEqual(self.ran(), [])

    def test_warning_passed_on(self):
        err = "zouj-ai-sdlc: warning: x\nother text\nzouj-ai-sdlc: warning: y\n"
        out = self.run_plugin(FAKE_ERR=err)
        self.assertEqual((out["outcome"], out["warnings"]),
                         ("allowed", ["zouj-ai-sdlc: warning: x", "zouj-ai-sdlc: warning: y"]))  # fmt: skip
        self.assertEqual(self.run_plugin(FAKE_ERR="other text\n")["warnings"], [])
        out = self.run_plugin("idle", FAKE_ERR="zouj-ai-sdlc: warning: x\n", WAIT_MS="1000")
        self.assertEqual(out["warnings"], ["zouj-ai-sdlc: warning: x", "zouj-ai-sdlc idle check: no output"])

    def test_missing_launcher_text(self):
        self.hook.unlink()
        out = self.run_plugin()
        self.assertEqual(out["outcome"], "thrown")
        self.assertTrue(out["message"].endswith("\nProcedure: tell the human; they run sdlc repair in their own terminal."))


class Render(unittest.TestCase):
    TEXT = "a='{{sdlc:engine-python}}' b='{{sdlc:engine-dir}}' c='{{sdlc:engine-version}}'"

    def test_renders_json(self):
        from sdlc_engine import engine_record, projections

        text = "[{{sdlc:engine-python-json}}, {{sdlc:engine-dir-json}}, {{sdlc:engine-version-json}}]"
        got = projections.render_engine(text, engine_record.Engine("/usr/bin/python3", "/opt/é x/lib", VERSION))
        self.assertTrue(got.isascii())
        self.assertEqual(json.loads(got), ["/usr/bin/python3", "/opt/é x/lib", "1.2.3"])

    def test_renders(self):
        from sdlc_engine import engine_record, projections

        got = projections.render_engine(self.TEXT, engine_record.Engine("/usr/bin/python3", "/opt/é x/lib", VERSION))
        self.assertEqual(got, "a='/usr/bin/python3' b='/opt/é x/lib' c='1.2.3'")

    def test_refuses_unquotable(self):
        from sdlc_engine import engine_record, projections

        good = engine_record.Engine("/usr/bin/python3", "/opt/lib", VERSION)
        for bad in (good._replace(lib="/opt/it's/lib"), good._replace(lib="/opt/$x/lib"), good._replace(py="/a\nb"),
                    good._replace(py="python3"), good._replace(version="1.0"), good._replace(version="1.0.0'")):  # fmt: skip
            with self.subTest(bad=bad), self.assertRaises(projections.ProjectionRefused) as e:
                projections.render_engine(self.TEXT, bad)
            self.assertIn("can't quote", str(e.exception))


class CodexHooks(Case):
    """S14 (contract 4): .codex/hooks.json names the engine, so binding another one changes the text Codex pins."""

    EVENTS = {"PreToolUse": "pre-tool-use", "UserPromptSubmit": "user-prompt-submit", "Stop": "stop"}
    # the core.worktree check (0039 round 3, R3-2), as 0.7.4 wrote it
    CHECK = "6ba7e881b8adf691881ce9e3cbc02ab5811af1e7301e2a1257a999732671b8eb"

    def commands(self, **kw):
        dest = self.tmp / "hooks.json"
        render_binding("codex-hooks.json", dest, **{"py": self.py, "lib": self.lib, "version": VERSION, **kw})
        hooks = json.loads(dest.read_text())["hooks"]
        return {e: hooks[e][0]["hooks"][0]["command"] for e in self.EVENTS}

    def test_commands_name_the_engine(self):
        launch = 'sh "$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh" '
        lib = "/opt/é x/lib"
        for event, command in self.commands(lib=lib).items():
            with self.subTest(event=event):
                check, _, rest = command.rpartition(launch)
                self.assertEqual(rest, f"{self.EVENTS[event]} --engine '{self.py}' '{lib}' '{VERSION}' || exit 2")
                if event == "Stop":
                    self.assertEqual(check, "")
                else:
                    self.assertEqual(hashlib.sha256(check.encode()).hexdigest(), self.CHECK)

    def test_repoint_changes_the_file(self):
        before = self.commands()
        for kw in ({"py": "/usr/bin/python3"}, {"lib": "/opt/other/lib"}, {"version": "1.2.4"}):
            with self.subTest(**kw):
                after = self.commands(**kw)
                for event in self.EVENTS:
                    self.assertNotEqual(before[event], after[event])

    def test_end_to_end(self):
        repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / ".codex").mkdir()
        (repo / "src").mkdir()
        hook = repo / ".codex" / "sdlc-hook.sh"
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "FAKE_LOG": str(self.log),
               "GIT_CEILING_DIRECTORIES": str(self.tmp)}  # fmt: skip

        def run(event):
            return subprocess.run(["sh", "-c", self.commands()[event]], cwd=repo / "src", input="{}", text=True,
                                  capture_output=True, env=env, timeout=60)  # fmt: skip

        render_launcher("codex", hook, self.py, self.lib, VERSION)
        for event, arg in self.EVENTS.items():
            with self.subTest(event=event):
                self.log.unlink(missing_ok=True)
                r = run(event)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                self.assertEqual(self.ran()[0]["argv"], [arg, "--launcher-version", VERSION])
        self.log.unlink()
        render_launcher("codex", hook, self.py, self.lib, "1.2.4")
        r = run("PreToolUse")
        self.assertEqual(r.returncode, 2)
        self.assertIn("BLOCKED [G-FAIL-04] by sdlc-hook: the engine named in .codex/hooks.json differs", r.stderr)
        self.assertIn("review the hooks in /hooks", r.stderr)
        self.assertEqual(self.ran(), [])

    def test_notes(self):
        from unittest import mock

        from sdlc_engine import engine_record, projections as P

        lib = f"{self.home}/opt/lib"
        with mock.patch.object(engine_record, "running", lambda: engine_record.Engine("/usr/bin/python3", lib, VERSION)):
            codex, opencode = P.codex_hooks_note([P.CODEX_HOOKS]), P.opencode_note([P.OPENCODE_PLUGIN])
        self.assertIn(
            "The hooks name the engine they run (~/opt/lib, 1.2.3, run by /usr/bin/python3): when you review them in /hooks, check that it is an "
            "engine you installed. .codex/hooks.json and .codex/sdlc-hook.sh are machine-local (git-ignored): each clone "
            "runs sdlc bind codex or sdlc repair once.\n", codex)  # fmt: skip
        for note in (codex, opencode):
            self.assertEqual(note.splitlines()[-1], "The launcher runs that engine with -I, never this working tree's, "
                                                    "$ZOUJ_SDLC_LIB or the first python3 on PATH.")  # fmt: skip
        self.assertIn("(~/opt/lib, 1.2.3, run by /usr/bin/python3)", opencode)


class AdapterArgs(Case):
    """S13 (contract 3): `[event]` (a pre-F2 launcher) or `[event, "--launcher-version", v]`, and nothing else. Since 0059
    the version decides: one that can't be read, or another minor one, is G-VER-01."""

    BAD = (("--x", "1"), ("--launcher-version", "0.7.4", "y"), ("",))
    UNREADABLE = (("--launcher-version",), ("--launcher-version", "1.0"), ("--launcher-version", "0.7.4\n"))

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        put_old_launcher(self.repo)

    def adapter(self, harness, event, args=(), command="ls"):
        """(status, stdout, stderr, integration_version) of the real adapter's main, in its own process."""
        payload = {"codex": {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                             "cwd": str(self.repo), "session_id": "no marker", "prompt": "hello"},
                   "opencode": {"v": 1, "event": event, "tool": "shell", "input": {"command": command}, "codemode": False,
                                "sessionID": "no marker", "agent": "build", "cwd": str(self.repo)}}[harness]  # fmt: skip
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters import codex, opencode\n"
                "rc = getattr(sys.modules['sdlc_engine.adapters.' + sys.argv[2]], 'main')(sys.argv[3:])\n"
                "sys.stdout.flush()\nsys.stderr.write('\\nVERSION %r' % (codex.integration_version[0],)); sys.exit(rc)")  # fmt: skip
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib"), harness, event, *args],
                           input=json.dumps(payload), text=True, capture_output=True, cwd=self.repo, timeout=60,
                           env={"PATH": "/usr/bin:/bin", "HOME": str(self.home), "SDLC_AUDIT_LOG": "off"})  # fmt: skip
        err, _, version = r.stderr.rpartition("\nVERSION ")
        return r.returncode, r.stdout, err, version

    def test_accepted(self):
        for harness, event in GUARD.items():
            with self.subTest(harness=harness):
                rc, out, err, version = self.adapter(harness, event)
                self.assertEqual((rc, out, version), (0, "", "None"))
                self.assertRegex(err, r"\A(zouj-ai-sdlc: warning: the Codex launcher was written by a 0\.7 release[^\n]*\n)?\Z")
                self.assertEqual(self.adapter(harness, event, VERSION_ARGS), (0, "", "", repr(VERSION_ARGS[1])))

    def test_refused_on_guard_events(self):
        for harness, event in GUARD.items():
            for args in self.BAD:
                with self.subTest(harness=harness, args=args):
                    rc, _, err, version = self.adapter(harness, event, args)
                    self.assertEqual((rc, version), (2, "None"))
                    self.assertIn("BLOCKED [G-FAIL-05] by ", err)
                    self.assertIn("the launcher passed arguments this engine doesn't know", err)
                    self.assertIn("Procedure: run sdlc repair in your own terminal", err)

    def test_unreadable_version_is_a_mismatch(self):
        for harness, event in GUARD.items():
            for args in self.UNREADABLE:
                with self.subTest(harness=harness, args=args):
                    rc, _, err, version = self.adapter(harness, event, args)
                    self.assertEqual((rc, version), (2, "None"))
                    self.assertTrue(err.startswith("BLOCKED [G-VER-01] by "), err)
                    self.assertIn("has no version this engine can read", err)

    def test_warn_on_other_events(self):
        for harness, events in OTHERS.items():
            for event in events:
                plain = self.adapter(harness, event, VERSION_ARGS)
                for args in self.BAD:
                    with self.subTest(harness=harness, event=event, args=args):
                        rc, out, err, version = self.adapter(harness, event, args)
                        self.assertEqual((rc, out, version), (plain[0], plain[1], "None"))
                        self.assertEqual(err.replace(plain[2], "", 1).strip(),
                                         "zouj-ai-sdlc: warning: the launcher passed arguments this engine doesn't know; "
                                         "run sdlc repair in your own terminal.")  # fmt: skip

    def test_decides(self):
        """0059: turned round. The same version changes no decision; another minor one blocks both commands."""
        for harness, event in GUARD.items():
            for command in ("ls", "git push --force origin main"):
                with self.subTest(harness=harness, command=command):
                    a = self.adapter(harness, event, (), command)
                    b = self.adapter(harness, event, VERSION_ARGS, command)
                    self.assertEqual(a[0], 0 if command == "ls" else 2)
                    self.assertEqual(a[:2], b[:2])
                    self.assertEqual(a[2].partition("zouj-ai-sdlc: warning:")[0], b[2])
                    c = self.adapter(harness, event, ("--launcher-version", "9.9.9"), command)
                    self.assertEqual(c[0], 2)
                    self.assertTrue(c[2].startswith("BLOCKED [G-VER-01] by "), c[2])


class PreF2(Case):
    """R-16: a launcher written by 0.7.4 keeps running the current engine, which it calls with the event alone."""

    def test_fixtures_pinned(self):
        for harness, (name, sha) in PRE_F2.items():
            with self.subTest(harness=harness):
                self.assertEqual(hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest(), sha)

    def test_old_launchers_run(self):
        repo = self.tmp / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        put_old_launcher(repo)
        lib = str(ROOT / "lib")
        calls = {
            "codex": lambda c: {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": c},
                                "cwd": str(repo), "session_id": "no marker"},
            "opencode": lambda c: {"v": 1, "event": "tool", "tool": "shell", "input": {"command": c}, "codemode": False,
                                   "sessionID": "no marker", "agent": "build", "cwd": str(repo)},
        }  # fmt: skip
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "SDLC_AUDIT_LOG": "off"}
        for harness, (name, _) in PRE_F2.items():
            new = self.launcher(harness, py=sys.executable, lib=lib, version=VERSION_ARGS[1])
            for command, want in (("ls", 0), ("git push --force origin main", 2)):
                with self.subTest(harness=harness, command=command):
                    stdin = json.dumps(calls[harness](command))
                    old = subprocess.run(["sh", str(FIXTURES / name), GUARD[harness]], input=stdin, cwd=repo, text=True,
                                         capture_output=True, env=dict(env, ZOUJ_SDLC_LIB=lib), timeout=60)  # fmt: skip
                    now = subprocess.run(["sh", str(new), GUARD[harness], "--engine", sys.executable, lib, VERSION_ARGS[1]],
                                         input=stdin, cwd=repo, text=True, capture_output=True, env=env, timeout=60)  # fmt: skip
                    ids = [re.findall(r"BLOCKED \[(G-[A-Z]+-\d+)\]", r.stderr) for r in (old, now)]
                    self.assertEqual((old.returncode, now.returncode), (want, want), old.stderr + now.stderr)
                    self.assertEqual(ids[0], ids[1])


if __name__ == "__main__":
    unittest.main()
