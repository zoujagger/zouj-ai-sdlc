"""0057: G-GATE-07 for a hook launcher's prompt event run by hand.

`Launcher` pins `human_only._runs_prompt_event` alone (spec contract 1). `LauncherDecisions` pins what the gate guard says
(contract 3), in an initialized repo, one without `.aiops/` and no repo; `LauncherRoutes` the same through each harness's
real hook entry. Every command here is only judged, never run.
"""

import time
import unittest

import test_human_only_0054 as t0054  # the modules, not their classes: unittest would run those tests twice
import test_human_only_0056 as t0056

from sdlc_engine.guards import human_only

CAP = t0054.CAP
L = ".codex/sdlc-hook.sh"
E = "user-prompt-submit"
LAUNCHER = (  # R-1: allowed on main, refused after
    f"sh {L} {E} --engine /u/python3 /l 0.8.0 < p.json", f"sh {L} {E} < p.json",  # this version's, and 0.7.x's
    f"./{L} {E}", f"bash -x {L} {E}", f". {L} {E}", f"source {L} {E}", f"busybox sh {L} {E}", f"~/x {E}",
    f"cp {L} x.sh; sh x.sh {E} < p", f"cd /other && sh {L} {E} < p", f"sh ~/a/{L} {E}", f"sh \"my dir/x.sh\" {E}",
    f"/home/me/.claude/plugins/x/codex-hook.sh {E}",
    f"sh \"$(git rev-parse --show-toplevel)/{L}\" {E} --engine '/u/p' '/l' '0' || exit 2",  # as hooks.json has it
    f"cat p.json | sh {L} {E}", f"echo x | tee p | ./x {E}", f"sh -s {E} < {L}", f"cat {L} | sh -s {E}",
    # redirects
    f"sh <p {L} {E}", f"sh {L} <p {E}", f"sh {L} 2>/dev/null {E}", f"sh {L} 2>&1 {E}", f"sh {L} &>f {E}", f"<p sh {L} {E}",
    f"sh {L} {E}<p", f"sh {L} >|f {E}", f"sh {L} {{fd}}>f {E}", f"./x <<<'' {E}", f"./x <<<\"a\" {E}",
    # nested, grouped or after a keyword, an assignment or a wrapper
    f"bash -c 'sh {L} {E} < p'", f"bash -c './x {E}'", f"(sh {L} {E} < p)", f"echo $(sh {L} {E} < p)", f"echo `sh {L} {E}`",
    f"cat <(sh {L} {E})", f"{{ sh {L} {E}; }}", f"if sh {L} {E}; then :; fi", f"true\nsh {L} {E}", f"sh {L} {E}&",
    f"env A=1 sh {L} {E}", f"A=1 ./x.sh {E}", f"timeout 5 sh {L} {E}", f"timeout 5 ./x {E}", f"sudo -u me ./x {E}",
    f"eval 'sh {L} {E}'", f"c='sh {L} {E}'; $c", f"python3 ./x.py {E}",
    # quotes, continuations, and a path the guard can't read
    f"sh {L} '{E}'", f"sh {L} user-\"prompt\"-submit", f"sh {L} user-prompt-\\\nsubmit", f"sh {L} \\\n {E}",
    f"f={L}; $f {E}", f"f={L}; sh $f {E}", f"./sdlc-hoo?.sh {E}", f"$(echo ./x) {E}",
)  # fmt: skip
LAUNCHER_MENTIONS = (  # false positives by the contract: allowed on main, refused after; the rule text names them
    f"./other-tool/hook.sh {E}", f"git commit -m 'close it\n\nsh {L} {E}'", f"git commit -m 'refuse `sh {L} {E}`'",
    f"cat > n.md <<'E'\nsh {L} {E}\nE",
)  # fmt: skip
LAUNCHER_ALLOWED = (  # allowed on main and after
    f"cat {L}", f"grep -n {E} {L}", f"grep {E} {L}", f"rg {E} lib tests", f"timeout 60 rg {E} docs/", f"echo {E}",
    f"bash -c 'grep {E} docs/x'", f"grep -rn '{E}' docs/ | head", f"git grep {E} -- '*.py'", f"sed -n '/{E}/p' {L}",
    f"git add {L}", f"git diff {L}", f"diff {L} x.sh", f"git commit -m 'close sh {L} {E}'", f"git log --grep {E}",
    f"git log -S {E} -- tests/x", f"make {E}", f"python3 -m pytest -k {E}", f"./run-tests.sh -k {E}",
    f"sh {L} stop < p", f"sh {L} pre-tool-use < p", "sh .opencode/sdlc-hook.sh tool < p", "sh .opencode/sdlc-hook.sh idle",
    "sdlc bind codex", "sdlc repair", "sdlc doctor", "jq . .codex/hooks.json", f"sh -n {L}", f"chmod +x {L}",
    f"for e in {E} stop; do echo $e; done", f"bash tests/x.sh && grep {E} docs/a", f"sh ./x.sh\ngrep {E} docs/a",
    f"printf '%s\\n' {E}", f"cat > n.md <<'E'\nthe {E} event\nE", f"./x.sh {E}s", f"./x.sh my-{E}", f"sh ./x.sh --{E}",
)  # fmt: skip
LAUNCHER_GAPS = (  # "Left open by 0057": they pass; a later change that closes one moves it
    f"e={E}; sh {L} $e", f"sh {L} user-prompt-submi?", f"find . -exec sh {L} {E} \\;", f"case a in a) sh {L} {E};; esac",
    f"PATH=.codex:$PATH sdlc-hook.sh {E}", f"\"./my dir/x.sh\" {E}", "sh ./script-that-runs-the-launcher.sh",
)  # fmt: skip
LAUNCHER_HOSTILE = (
    f"sh {E[:-1]} ", f"grep {E} ", f"{E} ", "$(", "`", f"$(a {E} ", "a=b ", "env ", "sh ", "sh -c ", "(", ")", "<", "<(", "&", "a",
    "\n", "2>f ", "{a,b}", "./x ", "$x ", f"`{E}` ", "<<<'' ",
)  # fmt: skip


class Launcher(unittest.TestCase):
    """`_runs_prompt_event` alone."""

    def answers(self, want, cmds):
        for cmd in cmds:
            with self.subTest(cmd=cmd):
                self.assertIs(human_only._runs_prompt_event(cmd), want)

    def test_refused(self):
        self.answers(True, LAUNCHER + LAUNCHER_MENTIONS)

    def test_allowed_and_gaps(self):
        self.answers(False, LAUNCHER_ALLOWED + LAUNCHER_GAPS)

    def test_allowed_inside_a_compound_command(self):
        self.answers(False, [w % (c + "\n" * c.endswith("\nE")) for c in LAUNCHER_ALLOWED for w in t0056.WRAPS])

    def test_bounded_at_the_cap(self):
        """CPU time, not wall time, so load can't fail it. The event at the end keeps the fast exit from answering."""
        for unit in LAUNCHER_HOSTILE:
            cmd = (unit * CAP)[: CAP - len(E) - 1] + " " + E
            with self.subTest(unit=unit):
                t = time.process_time()
                human_only._runs_prompt_event(cmd)
                self.assertLess(time.process_time() - t, 2)


class LauncherDecisions(t0054.Placed):
    """What the gate guard says, in an initialized repo, one without `.aiops/` and no repo (ADR 0004)."""

    def test_refused(self):
        for place, cwd in self.where():
            for cmd in LAUNCHER + LAUNCHER_MENTIONS:
                with self.subTest(place, cmd=cmd):
                    said = self.decide(cmd, cwd)
                    self.assertTrue(said.startswith("BLOCKED [G-GATE-07] by zouj-ai-sdlc: running a hook launcher's "
                                                    f"`{E}` event by hand"), said)  # fmt: skip
                    self.assertIn("leave out the script's path, or write the text with the Edit/Write tool", said)
                    asked = "`Intent|Spec|Plan Approved NNNN`" if cwd == self.root else "/zouj-ai-sdlc:setup"
                    self.assertIn(asked, said)

    def test_as_before(self):
        for place, cwd in self.where():
            for cmd in LAUNCHER_ALLOWED + LAUNCHER_GAPS:
                with self.subTest(place, cmd=cmd):
                    self.assertNotIn("G-GATE-07", self.decide(cmd, cwd))


class LauncherRoutes(t0054.RouteCase):
    """Through each harness's real hook entry, with no agent marker. test_human_only_0056.py has the launcher's real
    arguments."""

    def test_three_harnesses(self):
        before = self.snapshot()
        for harness in self.HARNESSES:
            for cwd in (None, self.bare, self.none):
                with self.subTest(harness, cwd=cwd):
                    cmd = f"sh {L} {E} < p.json"
                    status, said = self.bound(harness, cmd) if cwd is None else self.elsewhere(harness, cmd, cwd)
                    self.assertEqual(status, 2, said)
                    self.assertIn("BLOCKED [G-GATE-07] by zouj-ai-sdlc: running a hook launcher's", said)
            with self.subTest(harness, cmd="a search"):
                self.assertEqual(self.bound(harness, f"grep -n {E} {L}"), (0, ""))
        self.assertEqual(self.snapshot(), before)
