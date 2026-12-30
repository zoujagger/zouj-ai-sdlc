"""0055: G-GATE-07 for the hidden forms of the five human-only subcommands, and four leftover spellings of `unbind`.

`Recogniser` pins `human_only._unbinds` alone (spec contract 1). `Decisions` pins what the gate guard says (contract 2),
in an initialized repo, one without `.aiops/` and no repo; `Routes` the same through each harness's real hook entry;
`RuleText` what `sdlc why` says.
"""

import random
import re
import subprocess
import sys
import time
import unittest

import test_human_only_0054 as t0054  # the module, not its classes: unittest would run 0054's tests twice
from helpers import SDLC

from sdlc_engine.guards import human_only

SUBS = ("approve 0001 plan", "close 0001", "unlock 0001", "hook prompt", "legacy-approvals")
INTENT_FORMS = (  # the intent's five
    "echo `sdlc %s`", "bash <<<'sdlc %s'", "c='sdlc %s'; $c", "sdlc 2>/dev/null %s", "sd\\\nlc %s",
)  # fmt: skip
FORMS = INTENT_FORMS + (  # R-2: HUMAN_FORM, or refused before 0055 already
    "sdlc \\\n %s", "sdlc <<<'' %s", "sdlc {fd}>/dev/null %s", "sdlc {a[0]}>/dev/null %s",
    "echo %s | xargs \\\n sdlc", "sdlc <<< \\\n\"\" %s", "sdlc <<<\"\\\n\" %s", "bash -c 'sdlc <<<'\\'\\'' %s'",
    "$(which sdlc) 2>/dev/null %s", "`which sdlc` 2>/dev/null %s", "/p/bin/sdlc >&2 -x %s", "bash <<<' sdlc 2>&1 %s'",
    "sdlc %s", "(sdlc %s)", "cp lib/sdlc_engine/a lib/sdlc_engine/b && echo `sdlc %s`", "$'sdlc' 2>/dev/null %s",
    "echo a\\\\\nsdlc >f %s", "true && `sdlc &>/dev/null %s`",
)  # fmt: skip
SPLIT = (  # the continuation inside the subcommand
    "sdlc appr\\\nove 0001 plan", "sdlc clo\\\nse 1", "sdlc un\\\nlock 1", "sdlc ho\\\nok prompt",
    "sdlc legacy-\\\napprovals",
)  # fmt: skip
UNBIND = (  # R-4: `%s` is codex or opencode, which is also the answer
    "sdlc unbind <<< \\\n\"\" %s", "sdlc unbind <<<\"\\\n\" %s", "bash -c 'sdlc unbind <<<'\\'\\'' %s'",
    "sdlc {a[0]}>/dev/null unbind %s",
)  # fmt: skip
UNBIND_STAYS = (  # refused before 0055 with 0054's message, and still
    ("codex", "sdlc - unbind codex"), ("<harness>", "sdlc unbind {a[0]}>/dev/null claude"),
    ("codex", "echo `sdlc approve 0001 plan`; sdlc unbind codex"),
)  # fmt: skip
MENTIONS = (  # R-5: false positives by the contract, new in 0055
    "grep -rn '`sdlc close`' docs", "git commit -m 'the `sdlc close` text'", "cat > n.md <<'E'\nrun `sdlc close 1`\nE",
    "git commit -m 'the CLI (sdlc) hook'", "which sdlc 2>/dev/null\nclose",
    "grep -rl approve docs | xargs \\\n grep -n sdlc",
    "git commit -m '**sdlc close** is human-only'", "git commit -m 'see [sdlc hook]'", "git commit -m '@sdlc close it'",
    "git log --grep=sdlc hook", "cat > c.yml <<'E'\nimage: repo:sdlc\nhook: x\nE",  # `=sdlc`, as in `c='sdlc …'`
)  # fmt: skip
STILL_REFUSED = (  # by ENGINE_RES, before and after
    "$x hook", "[0055] close the gap", "git commit -m 'fix `x` hook'", "grep -rn 'sdlc approve' docs",
    "grep -rn sdlc approve docs", "git commit -m 'sdlc close is human-only'", "git commit -m 'sdlc -- close it'",
    "git commit -m 'the `sdlc` hook'", "grep -rl approve docs | xargs grep -n sdlc", "sdlc $x 0001 plan",
    "$s 2>/dev/null approve 0001 plan", "x=approve; $s $x 0001 plan",
)  # fmt: skip
ALLOWED = (  # before and after
    "git commit -m '[0055] close the gap'", "git commit -m \"$x hook\"", "git commit -m 'sdlc: [0055] close the gap'",
    "git commit -m 'fix(sdlc): close the gap'",
    "git commit -m 'sdlc hooks, `sdlc hooks`, sdlc closes, the sdlc prompt hook'",
    "git commit -m 'sdlc - close the gap'", "grep -rn 'sdlc.approve' docs", "grep -rn approve docs",
    "sdlc why G-GATE-07", "sdlc draft 0055 spec", "sdlc {a[0]}>/dev/null unbind claude",
    "sdlc unbind <<< \\\n\"\" claude", "echo x <<<\"$(sdlc status)\"", "bin/sdlc --version > v.txt; echo closed",
)  # fmt: skip
GAPS = (  # "Left open by 0055": they pass; a later change that closes one moves it to FORMS
    "sdlc appro?e 0001 plan", "sdlc ?pprove 0001 plan", "sdlc {approve,} 0001 plan", "sdlc ~", "$s appr\\\nove 0001 plan",
    "cat f | xargs \\\n sdlc", "sdlc >\"a b\" approve 0001 plan", "sdlc 2>'a;b' approve 0001 plan",
    "sdlc < <(echo x) approve 0001 plan", "$'sdlc' $'approve' 0001 plan", "{sdlc,approve,0001,plan}",
    "sdlc${IFS}approve${IFS}0001${IFS}plan", "${s:-sdlc } approve 0001 plan", "$(f \"$(g)\" y) approve 0001 plan",
    "hash -p /p/sdlc x; x approve 0001 plan", "SDLC approve 0001 plan", "sh ./script-that-approves.sh",
    "sdlc -C /x approve 0001 plan",  # harmless: `sdlc` knows no option there, and exits 1
    # review round 1: `sdlc $x` is refused, but not once it is hidden (R-3 keeps the older rule)
    "x=approve; sdlc 2>/dev/null $x 0001 plan", "sdlc 2>/dev/null $(echo approve) 0001 plan",
    "sdlc 2>/dev/null $'approve' 0001 plan", "x=approve; echo `sdlc $x 0001 plan`",
    "x=approve; bash <<<\"sdlc $x 0001 plan\"", "x=approve; c=\"sdlc $x 0001 plan\"; $c",
    "x=approve; sd\\\nlc $x 0001 plan",
    "echo approve 0001 plan | xargs 2>&1 sdlc", "printf 'approve;0001;plan' | xargs -d ';' sdlc",
    "c=sdlc; c+=' approve 0001 plan'; $c", "bash <<<$'sdlc\\tapprove 0001 plan'", "env -S'sdlc approve 0001 plan'",
    "$s $x 0001 plan", "parallel sdlc ::: approve", "printf 'sdlc %s\\n' approve | sh",
    "python3 -c \"import subprocess as s; s.run(['sdlc', 'approve', '0001', 'plan'])\"",
    "echo a\\\\\nsdlc appr\\\nove 0001 plan", "echo approve 0001 plan | xargs -d '|' sdlc",
    "echo `sdlc uninstall --yes`", "bash <<<'sdlc uninstall --yes'", "c='sdlc uninstall --yes'; $c",
    "sdlc 2>/dev/null uninstall --yes", "sd\\\nlc uninstall --yes",  # `uninstall` keeps its older pattern
    "sdlc prompt < payload.json",  # a deprecated alias of `sdlc hook prompt`: the next intent closes it
)  # fmt: skip
HEADS = ("unbind sdlc unbind ", "approve sdlc ", "approve sdlc <<<", "approve \\\n{a[")
HOSTILE = t0054.HOSTILE + (  # repeated after each head, up to the 65,536-byte cap
    "sdlc approve ", "sdlc - ", "sdlc {a[", "{a[0]}>", "<<<\"", "<<\t\t\t", "<<<'\\", "]", "sdlc <x ", "`sdlc ",
)  # fmt: skip
TOKENS = (  # random texts, random.Random(55), 3 to 14 tokens each
    "sdlc", "sdlc", "unbind", "unbind", "codex", "claude", "approve", "$x", "`", "$(", ")", "'", "'", '"', '"', "\\",
    "\\\n", "\n", " ", " ", " ", " ", "<<<", "<<", "<", ">", "2>", ";", "|", "-", "-x", "{fd}>", "{a[0]}>", "{a[0]}",
    "~", "xargs ", "f",
)  # fmt: skip


def forms(templates):
    return [form.replace("%s", sub) for form in templates for sub in SUBS]


class Recogniser(unittest.TestCase):
    """`_unbinds` alone."""

    answers = t0054.Recogniser.answers
    test_corpus_untouched = t0054.Recogniser.test_corpus_untouched

    def test_unbind_spellings(self):
        for name in ("codex", "opencode"):
            self.answers(name, [form.replace("%s", name) for form in UNBIND])

    def test_unbind_stays(self):
        for name, cmd in UNBIND_STAYS:
            self.answers(name, (cmd,))

    def test_hidden(self):
        self.answers(human_only.HUMAN_FORM, [*SPLIT, *MENTIONS, *forms(INTENT_FORMS)])

    def test_allowed_and_gaps(self):
        self.answers("", ALLOWED + GAPS)

    def test_bounded_at_the_cap(self):
        """CPU time, not wall time, so load can't fail it."""
        for head in HEADS:
            for unit in HOSTILE:
                cmd = (head + unit * t0054.CAP)[: t0054.CAP]
                plain = t0054.plain_of(cmd)
                with self.subTest(head=head, unit=unit):
                    t = time.process_time()
                    human_only._unbinds(cmd, plain)
                    self.assertLess(time.process_time() - t, 2)

    def test_only_where_sdlc_shows(self):
        rnd, seen = random.Random(55), 0
        for _ in range(20_000):
            cmd = "".join(rnd.choice(TOKENS) for _ in range(rnd.randint(3, 14)))
            if human_only._unbinds(cmd, t0054.plain_of(cmd)) == human_only.HUMAN_FORM:
                seen += 1
                self.assertIn("sdlc", re.sub(r"\\\n|[\\'\"]", "", cmd), repr(cmd))
        self.assertGreater(seen, 0)
        # `sdlc` in the text isn't enough: it must be the command word right before the subcommand (other rules may
        # still refuse these)
        self.answers("", (
            "sdlc status; $x approve 0001 plan", "$x approve sdlc", "sdlc status close", "sdlc.txt approve",
            "my-sdlc close", "echo `sdlc status` close",
        ))  # fmt: skip


class Decisions(t0054.Placed):
    """What the gate guard says, in an initialized repo, one without `.aiops/` and no repo (ADR 0004)."""

    def test_same_message_as_the_plain_command(self):
        said = {}
        for place, cwd in self.where():
            said[place] = plain = self.decide("sdlc close 0001", cwd)
            self.assertTrue(plain.startswith("BLOCKED [G-GATE-07]"), plain)
            for cmd in [*forms(FORMS), *SPLIT, *MENTIONS]:
                with self.subTest(place, cmd=cmd):
                    self.assertEqual(self.decide(cmd, cwd), plain)
        self.assertIn("they type `Intent|Spec|Plan Approved NNNN`", said["initialized repo"])
        for place in ("repo without .aiops", "no repo"):
            self.assertIn("/zouj-ai-sdlc:setup", said[place])

    def test_unbind_spellings(self):
        cmds = [form.replace("%s", name) for form in UNBIND for name in ("codex", "opencode")]
        for place, cwd in self.where():
            for cmd in cmds + [cmd for _, cmd in UNBIND_STAYS]:
                with self.subTest(place, cmd=cmd):
                    out = self.decide(cmd, cwd)
                    self.assertTrue(out.startswith("BLOCKED [G-GATE-07]"), out)
                    self.assertIn("removes the files that make", out)

    def test_a_copy_lifts_nothing(self):
        """0052's exemption of a copy inside the project (contract 9) never covers a hidden form."""
        copy, hidden = "cp lib/sdlc_engine/a.py lib/sdlc_engine/b.py", "echo `sdlc approve 0001 plan`"
        self.assertNotIn("G-GATE-07", self.decide(copy))
        plain = self.decide("sdlc close 0001")
        for cmd in (f"{copy} && {hidden}", f"cp lib/sdlc_engine/a.py /tmp/b.py && {hidden}"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), plain)

    def test_as_before(self):
        for place, cwd in self.where():
            for cmd in STILL_REFUSED:
                with self.subTest(place, cmd=cmd):
                    self.assertTrue(self.decide(cmd, cwd).startswith("BLOCKED [G-GATE-07]"))
            for cmd in ALLOWED + GAPS:
                with self.subTest(place, cmd=cmd):
                    self.assertNotIn("G-GATE-07", self.decide(cmd, cwd))


class Routes(t0054.RouteCase):
    """The hidden forms through each harness's real hook entry, with no agent marker (AC-1, AC-2)."""

    def test_three_harnesses(self):
        before = self.snapshot()
        pairs = [(form.replace("%s", sub), "sdlc close 0001") for form, sub in zip(INTENT_FORMS, SUBS)]
        pairs.append((UNBIND[0].replace("%s", "codex"), "sdlc unbind codex"))
        for harness in self.HARNESSES:
            for cmd, plain in pairs:
                with self.subTest(harness, cmd=cmd):
                    status, message = self.bound(harness, cmd)
                    self.assertEqual(status, 2, message)
                    self.assertTrue(message.startswith("BLOCKED [G-GATE-07]"), message)
                    self.assertEqual((status, message), self.bound(harness, plain))
        self.assertEqual(self.snapshot(), before)

    def test_other_directories(self):
        before = self.snapshot()
        hidden = INTENT_FORMS[0].replace("%s", SUBS[0])
        for harness in self.HARNESSES:
            for cwd in (self.bare, self.none):
                with self.subTest(harness, cwd=cwd):
                    status, message = self.elsewhere(harness, hidden, cwd)
                    self.assertEqual(status, 2, message)
                    self.assertTrue(message.startswith("BLOCKED [G-GATE-07]"), message)
                    self.assertEqual((status, message), self.elsewhere(harness, "sdlc close 0001", cwd))
        self.assertEqual(self.snapshot(), before)


class RuleText(t0054.Placed):
    """S3: what `sdlc why G-GATE-07` prints about the hidden forms (AC-5)."""

    def test_why(self):
        r = subprocess.run([sys.executable, "-I", SDLC, "why", "G-GATE-07"], cwd=self.none, env=self.env, text=True,
                           capture_output=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        text = " ".join(r.stdout.split())
        for piece in ("(0055)", "in backquotes", "in a here-string", "in a variable", "behind a redirect",
                      "a line continuation",  # the forms
                      "`sdlc close` in backquotes in a search, a commit message or a heredoc", "`(sdlc) hook`",
                      "even on the next line", "`xargs` before a line continuation",  # the mentions
                      "`git log --grep=sdlc hook`", "`**sdlc close**`", "a variable after a hidden `sdlc`",
                      "If a command only mentions one of the five, leave out `sdlc`", "Edit/Write tool",
                      "can't be complete"):  # fmt: skip
            with self.subTest(piece=piece):
                self.assertIn(piece, text)


if __name__ == "__main__":
    unittest.main()
