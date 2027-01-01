"""0056: G-GATE-07 for `sdlc prompt`, and for a variable as the subcommand of a hidden `sdlc`.

`Recogniser` pins `human_only._unbinds` alone (spec contract 1). `Decisions` pins what the gate guard says (contract 2),
in an initialized repo, one without `.aiops/` and no repo; `Routes` the same through each harness's real hook entry.
`Aliases` pins the CLI without its five hook aliases (contract 3), and that 0.7.x's hook files still work.
`RuleText` pins what `sdlc why` says.
"""

import contextlib
import io
import json
import random
import re
import shlex
import subprocess
import sys
import time
import unittest
from unittest import mock

import test_fallback_warning  # the modules, not their classes: unittest would run those tests twice
import test_human_only_0055 as t0055
from helpers import INTENT, ROOT, RepoCase, git

from sdlc_engine import cli
from sdlc_engine.guards import human_only

t0054 = t0055.t0054

PROMPT = (  # R-2: allowed on main, HUMAN_FORM after
    "sdlc prompt < f", "echo x | sdlc prompt", "uvx --from zouj-ai-sdlc==0.7.4 sdlc prompt < f", "sdlc -x prompt < f",
    "v/bin/sdlc prompt < f", "python3 -I v/bin/sdlc prompt < f",  # files that exist (Decisions makes them)
    "(sdlc prompt < f)", "A=1 sdlc prompt < f", "true && sdlc prompt", "sdlc prompt-hook",
    "bash -c 'sdlc prompt < f'", "echo `sdlc prompt < f`", "bash <<<'sdlc prompt'", "c='sdlc prompt'; $c < f",
    "sdlc 2>/dev/null prompt < f", "sdlc <f prompt", "sdlc {fd}>/dev/null prompt", "sdlc {a[0]}>/dev/null prompt",
    "sdlc <<<'' prompt", "sdlc <<< \\\n\"\" prompt", "sd\\\nlc prompt < f", "sdlc pro\\\nmpt < f", "sdlc \\\n prompt < f",
    "$(which sdlc) prompt < f", "`which sdlc` prompt < f", "$(which sdlc 2>/dev/null) prompt < f",
    "echo prompt | xargs \\\n sdlc", "$'sdlc' 2>/dev/null prompt", "sdlc status; sdlc 2>f prompt",
    "$(which sdlc | head -1) prompt < f", "$(which sdlc | head -1) <f prompt",  # review round 1
)  # fmt: skip
VARIABLE = (  # R-3: allowed on main, HUMAN_FORM after
    "x=approve; sdlc 2>/dev/null $x 0001 plan", "sdlc 2>/dev/null $(echo approve) 0001 plan",
    "sdlc 2>/dev/null `echo approve` 0001 plan", "sdlc 2>/dev/null $( echo approve) 0001 plan",
    "sdlc 2>/dev/null ` echo approve` 0001 plan", "sdlc 2>/dev/null $'approve' 0001 plan",
    "sdlc 2>/dev/null appr$x 0001 plan", "sdlc 2>/dev/null ${x}ve 0001 plan", "sdlc 2>/dev/null a${x}e 0001 plan",
    "sdlc 2>/dev/null ${x:-approve} 0001 plan", "sdlc 2>/dev/null ?ppr$x 0001 plan", "sdlc 2>/dev/null {$x,} 0001 plan",
    "sdlc 2>/dev/null legacy-$x", "sdlc 2>/dev/null prom$x < f", "sdlc 2>/dev/null $x-0056", "sdlc 2>/dev/null \"\"$x 1 plan",
    "sdlc 2>/dev/null -x $x 0001 plan", "sdlc -q 2>&1 $x 0001 plan", "sdlc &>f $x 0001 plan", "sdlc >|f $x 0001 plan",
    "sdlc {fd}>/dev/null $x 0001 plan", "sdlc <<<'' $x 0001 plan", "sdlc 2>/dev/null \\\n $x 0001 plan",
    "sdlc 2>f \\\n$x 0001 plan", "eval sdlc 2>f $x 0001 plan",
    "echo `sdlc $x 0001 plan`", "bash <<<\"sdlc $x 0001 plan\"", "c='sdlc $x 0001 plan'; $c", "sd\\\nlc $x 0001 plan",
    "$(which sdlc) $x 0001 plan", "`which sdlc` $x 0001 plan",
    "$(which sdlc) 2>/dev/null $x 0001 plan", "$(which sdlc 2>/dev/null) $x 0001 plan", "$(true; which sdlc) $x 0001 plan",
    "V=$($(which sdlc) $x 0001 plan)", "if $(which sdlc) $x 0001 plan; then :; fi", "A=1 $(which sdlc) $x 0001 plan",
    "A=$(true) $(which sdlc) $x 0001 plan", "A=$(date 2>f) $(which sdlc) $x 0001 plan",
    "exec $(which sdlc) $x 0001 plan", "sudo -u me $(which sdlc) $x 0001 plan", "bash -c '$(which sdlc) $x 0001 plan'",
    "sudo $(true) $(which sdlc) $x 0001 plan", "$(dirname $(which sdlc))/sdlc 2>f $x 0001 plan",
    # review round 1: `sdlc` found and then piped
    "$(which sdlc | head -1) $x 0001 plan", "$(which sdlc 2>/dev/null | head -1) 2>f $x 0001 plan",
    "`which sdlc | head -1` $x 0001 plan", "$(which sdlc || true) $x 0001 plan",
    "$(which sdlc) >$(f) $x 0001 plan", "{ $(which sdlc) 2>`f` $x 0001 plan; }",  # a target that is a substitution
    # review round 2: a lookup inside a lookup, one with a line end, and a substitution that leaves the wrapper in place
    "$(readlink -f $(which sdlc)) $x 0001 plan", "$(realpath \"$(command -v sdlc)\") $x 0001 plan",
    "$(echo $(which sdlc)) $x 0001 plan", "$(readlink -f `which sdlc`) $x 0001 plan", "$(which sdlc\n) $x 0001 plan",
    "$(which sdlc ) $x 0001 plan", "$(readlink $(which sdlc) | head -1) $x 0001 plan",
    "echo $(pwd)/x; time $(true) $(which sdlc) $x 0001 plan", "A=$(pwd)/x sudo -u $(id) me $(which sdlc) $x 0001 plan",
)  # fmt: skip
STARTS = (  # review round 1: what may stand before a command; each is put before `$(which sdlc) $x 0001 plan`
    "if true; then ", "{ ", "! ", "for i in 1; do ", "while true; do ", "if ! ", "time { ", "coproc N { ",  # keywords
    "2>/dev/null ", "2>&1 ", "0<f ", "{fd}>f ", "{a[0]}>f ", ">$(echo f) ", "2>`echo f` ", "if 2>f ",  # redirects
    "A+=1 ", "A[0]=1 ", "A[$i]=1 ", "A[ 0 ]=1 ", "A=() ", "A=(a b) ", "(A+=(a) ", "V=$(A+=1 ",  # assignments
    "A=$(pwd)/x ", "A=$(echo a b)/x ", "A=`pwd`/x ", "A=`echo a`/x ", "A=x$(a; b)y$(c)z ", "A=$(dirname $(pwd) x) ",
    "A=1 B=$(pwd)/x 2>f ", "A=$(pwd)/x sudo ", "A=$(true; B=1 pwd)/x ", "A='('; B=$(pwd)/x ",
    "su -c ", "runuser -u me -- ", "chroot /x ", "/usr/bin/script -qc ", "flock f ", "busybox ",  # programs that run one
)  # fmt: skip
MOVED = (  # the nine rows of test_human_only_0055.py that 0056 refuses: eight of its GAPS, and one ALLOWED message split
    "sdlc prompt < payload.json", "x=approve; sdlc 2>/dev/null $x 0001 plan", "sdlc 2>/dev/null $(echo approve) 0001 plan",
    "sdlc 2>/dev/null $'approve' 0001 plan", "x=approve; echo `sdlc $x 0001 plan`",
    "x=approve; bash <<<\"sdlc $x 0001 plan\"", "x=approve; c=\"sdlc $x 0001 plan\"; $c", "x=approve; sd\\\nlc $x 0001 plan",
    "git commit -m 'sdlc hooks, `sdlc hooks`, sdlc closes, the sdlc prompt hook'",
)  # fmt: skip
MENTIONS = (  # false positives by the contract: allowed on main, HUMAN_FORM after; the rule text names them
    "sdlc 2>/dev/null \"$@\"", "cat > s.sh <<'E'\nsdlc 2>/dev/null \"$@\"\nE", "which sdlc 2>/dev/null $x",
    "ls sdlc 2>/dev/null $x", "time echo \"$(which sdlc) $x\"", "bash -c 'echo \"$(which sdlc) $x\"'",
    "sudo cp $(which sdlc) $dir", "su -c 'echo \"$(which sdlc) $x\"'",  # review round 1
    "git commit -m 'the sdlc prompt hook'", "grep -rn 'sdlc prompt' docs", "git commit -m 'the `sdlc prompt` alias'",
    "git commit -m 'the CLI (sdlc) prompt'", "git log --grep=sdlc prompt", "cat > n.md <<'E'\nrun `sdlc prompt`\nE",
    "git commit -m 'the `sdlc $x` form'", "grep -rn 'sdlc 2>/dev/null $x' docs", "cat > n.md <<'E'\nrun `sdlc $x` here\nE",
    "grep -rl prompt docs | xargs \\\n grep -n sdlc",
    "git commit -m 'fix\n\n`sdlc` `repair` writes it'", "cat > f.md <<'E'\n`sdlc` `repair` writes it\nE",  # round 3
)  # fmt: skip
ALREADY = (  # refused on main, by ENGINE_RES or the engine-event check, and after
    "sdlc hook prompt < f", "$s prompt < f", "./x.sh prompt < f", "/p/bin/sdlc prompt < f", "echo prompt | xargs sdlc",
    "python3 -I -m sdlc_engine.cli prompt < f", "x=prompt; sdlc $x < f",
    "sdlc $x 0001 plan", "sdlc \"$@\"", "echo \"sdlc $x\"", "sdlc \\\n $x 0001 plan", "(sdlc $x 0001 plan)",
    "$(which sdlc) $(echo approve) 0001 plan", "sdlc >\"$f\" status", "sdlc\n$x status", "echo \"$(sdlc --version) $x\"",
    "echo \"$(command -v sdlc) $(sdlc --version) $x\"", "git add sdlc $x", "docker build -t sdlc $dir", "PATH=~/sdlc $cmd",
    "S=bin/sdlc\n$S status", "echo `bin/sdlc status`", "x=approve; $s $x 0001 plan",
    "git commit -m 'sdlc $x is refused'", "git commit -m 'the `sdlc` prompt'", "cat > a.yml <<'E'\nname: sdlc\nhook: x\nE",
)  # fmt: skip
ALLOWED = (  # allowed on main and after
    "S=$(command -v sdlc)\n$S status", "S=$(command -v sdlc); $S status", "S=`command -v sdlc`\n$S status",
    "command -v sdlc >/dev/null 2>&1\n$S status", "command -v sdlc >/dev/null 2>&1 || $S status",
    "command -v sdlc 2>&1 >/dev/null \\\n && $x", "which sdlc 2>/dev/null\n$x", "which sdlc 2>/dev/null\nprompt",
    "sdlc 2>/dev/null status $x", "sdlc status $x", "sdlc status > $x", "sdlc 2>&1 | tee $x",
    "sdlc 2>/dev/null new $slug", "sdlc validate 2>/dev/null $id", "sdlc 2>/dev/null", "sdlc 2>/dev/null; $x",
    "sdlc --version 2>/dev/null || echo $x", "sdlc --help 2>&1 | head -$n", "sdlc\nprompt",
    "sdlc 2>/dev/null \"0056-$x\"", "sdlc 2>/dev/null src/$x", "sdlc 2>/dev/null a=$x", "sdlc 2>/dev/null APPR$x",
    "echo \"sdlc: $x\"", "echo \"sdlc - $x\"", "echo \"(sdlc) $x\"", "echo \"sdlc | $x\"", "`sdlc status` $x",
    "for i in 0001; do sdlc status \"$i\"; done", "echo \"$(command -v sdlc) $(sdlc --version)\"",
    "echo \"$(command -v sdlc) $(sdlc --version 2>/dev/null) $x\"", "echo \"$(sdlc -V) on $(uname)\"",
    "echo \"found $(which sdlc) $x\"", "echo \"$(which sdlc 2>/dev/null) $x\"", "echo \"$(sdlc --version 2>/dev/null) $x\"",
    "V=$(sdlc --version 2>/dev/null) D=$(mktemp -d)", "S=$(command -v sdlc) D=$(mktemp -d)", "S=$(which sdlc) $x",
    "[ -n \"$(command -v sdlc 2>/dev/null)\" ] && echo \"$x\"", "sdlc=bin/x\n$sdlc $a", "${sdlc} $a",
    "for a in status next; do \"$sdlc\" $a; done",
    "git log --grep=sdlc $range", "docker run --name=sdlc $image", "S=sdlc; $S status",
    "cd ~/sdlc && $x",
    "make prompt", "npm run prompt", "sdlc new close-prompt-alias", "sdlc feedback prompt", "sdlc why G-GATE-07",
    "sdlc pre-bash < f", "sdlc pre-edit < f", "sdlc session-start < f", "sdlc post-edit < f", "v/bin/sdlc pre-bash < f",
    "git commit -m 'sdlc prompts'", "git commit -m \"sdlc's prompt hook\"", "git commit -m 'sdlc: prompt alias'",
    "git commit -m 'sdlc - prompt alias'", "git commit -m 'fix(sdlc): prompt alias'", "git commit -m '[0056] prompt alias'",
    "git commit -m \"fix(sdlc): $x\"", "git commit -m 'the `sdlc` `repair` step'", "git commit -m '`sdlc`, `$x`'",
    "git commit -m \"$x prompt\"", "mode=prompt; $cmd $arg", "cat > a.yml <<'E'\nname: sdlc\nprompt: x\nE",
    # review round 1: after a keyword only the next word starts a command
    "for d in a b; do cp $(which sdlc) $d; done",
    "if command -v sdlc >/dev/null; then echo \"found $(which sdlc) $x\"; fi",
    "if true; then echo \"$(command -v sdlc) $(sdlc --version)\"; fi",
    "for i in 1 2; do echo \"$(which sdlc 2>/dev/null) $x\"; done", "{ echo \"$(sdlc --version 2>/dev/null) $x\"; }",
    "! echo \"found $(which sdlc) $x\"", "if true; then git commit -m 'the `sdlc` `repair` step'; fi",
    # and what the other fixes of that round leave alone
    "echo \"$(which sdlc | head -1) $x\"", "V=$(which sdlc | head -1) $x", "`sdlc status | head -1` $x",
    "$(which sdlc | head -1)\n$x", "2>f echo \"$(which sdlc) $x\"", "A=() echo \"$(which sdlc) $x\"",
    "A=$(pwd)/x echo \"$(which sdlc) $x\"", "echo \"$(pwd)/x $(which sdlc) $x\"", "echo a 2>&1 \"$(which sdlc) $x\"",
    "S=$(which sdlc)\nsudo cp \"$S\" \"$dir\"",  # the way round for `sudo cp $(which sdlc) $dir`
    # review round 2: nothing read in one command or line changes the next
    "D=$(mktemp -d)/repo\necho \"$(date) $(which sdlc) $x\"", "A=$(pwd)/x echo \"$(date) $(which sdlc) $x\"",
    "ROOT=$(git rev-parse --show-toplevel)/x\nmkdir -p \"$ROOT\"\nprintf '%s %s %s\\n' \"$(date)\" \"$(which sdlc)\" \"$x\"",
    "D=$(pwd)/a\nfor f in *; do cmp \"$(ls $f)\" \"$(which sdlc)\" \"$f\"; done",
    "ROOT=$(pwd)/x\ncp $(ls a) $(which sdlc) $dir",
    # an array's elements are data
    "PATHS=(\"$(command -v sdlc)\" \"$HOME/bin\")", "files=($(which sdlc) $x)", "arr+=(\"$(which sdlc)\" \"$x\")",
    "local files=($(which sdlc) $x)", "PATHS=(\n  \"$(command -v sdlc)\" \"$x\"\n  \"$(which sdlc)\" \"$x\"\n)",
    "PAGES=(\"https://x/?a=1&b=2\" \"$(which sdlc)\" \"$x\")", "echo \"$(readlink -f $(which sdlc)) $x\"",
    # a continuation starts no command
    "install -m 755 \\\n  \"$(which sdlc)\" \"$dest\"", "cp \\\n  $(command -v sdlc) \\\n  $HOME/bin/",
    "\"$(dirname \"$(command -v sdlc)\")/python\" $x",
)  # fmt: skip
WRAPS = ("if true; then %s; fi", "{ %s; }", "! %s", "for i in 1; do %s; done")  # round every row of ALLOWED
GAPS = (  # "Left open by 0056": they pass; a later change that closes one moves it
    "x=prompt; $s $x < f", "sdlc pro?pt < f", "sdlc ?rompt < f", "sdlc {prompt,} < f", "$s 2>/dev/null prompt < f",
    "$s pro\\\nmpt < f", "$sdlc $x 0001 plan", "env --split-string=\"sdlc $x 0001 plan\"", "${s:=sdlc} $x 0001 plan",
    "y='$(' sdlc 2>'f)' $x 0001 plan", "sdlc 2>\"a b\" $x 0001 plan",
    "case a in a) $(which sdlc) $x 0001 plan;; esac", "sh ./script-that-runs-an-older-sdlc.sh",
    "find . -exec $(which sdlc) $x 0001 plan \\;", "python3 $(which sdlc) $x 0001 plan",  # review round 1
    "A=$(echo ')' a)/x $(which sdlc) $x 0001 plan",
    "A=\"a b\" $(which sdlc) $x 0001 plan", "A=a\\ b $(which sdlc) $x 0001 plan",  # review round 2
    "<<<\"a b\" $(which sdlc) $x 0001 plan", "2>\"a b\" $(which sdlc) $x 0001 plan", "$'sdlc' $x 0001 plan",
    "echo a\\\\\n$(which sdlc) $x 0001 plan", "$\"sdlc\" $x 0001 plan", "$(which sdlc)$y $x 0001 plan",
    "$(find / -name sdlc -type f | head -1) $x 0001 plan",  # review round 3
    "pipx run zouj-ai-sdlc approve 0001 plan", "pipx run zouj-ai-sdlc prompt < f",
)  # fmt: skip
# review round 1, closed by 0057; `%s` is the engine the launcher asks for, from .codex/hooks.json
BY_HAND = "sh .codex/sdlc-hook.sh user-prompt-submit %s < payload.json"
HEADS = ("", "unbind sdlc unbind ", "approve \\\n", "sdlc 2>f ")
HOSTILE = (  # with 0054's and 0055's, after each head, up to the 65,536-byte cap
    "sdlc $x ", "sdlc ", "`sdlc` ", "$(sdlc) ", "sdlc <x ", "sdlc 2>f ", "a=b ", "a=b\n", "sdlc a$", "`", "$(", "$(sdlc ",
    "(", ")", "$( ", "env ", "env\n", "sdlc 2>f)", "$(which sdlc 2>f) ", "<", "sdlc -x ", "{", "sdlc $(", "a", "A=$(b) ",
    "` ", "sdlc prompt", "xargs sdlc \\\n", "A=( ", "A[", "A=$(b)/x ", "A=(", "2>f ", "$(which sdlc | head -1) ", "$(sdlc|",
    "$(a ", "$(which sdlc) ", "A[ ", "`a (", ") $(", "A=(\n",
)  # fmt: skip
TOKENS = (  # random texts, random.Random(56), 3 to 14 tokens each
    "sdlc", "sdlc", "sdlc", "unbind", "codex", "approve", "prompt", "$x", "appr$x", "`", "`", "$(", "$(which ", ")",
    "'", '"', "\\", "\\\n", "\n", " ", " ", " ", " ", "<<<", "<", "2>f ", "2>", ";", "|", "-", "-x", "{a[0]}>", "xargs ",
    "echo ", "A=", "sudo ",
)  # fmt: skip


class Recogniser(unittest.TestCase):
    """`_unbinds` alone."""

    answers = t0054.Recogniser.answers
    test_corpus_untouched = t0054.Recogniser.test_corpus_untouched

    def test_hidden(self):
        self.answers(human_only.HUMAN_FORM, PROMPT + VARIABLE + MOVED + MENTIONS)

    def test_command_starts(self):
        self.answers(human_only.HUMAN_FORM, [start + "$(which sdlc) $x 0001 plan" for start in STARTS])

    def test_allowed_inside_a_compound_command(self):
        """A keyword before an ordinary command changes nothing (review round 1). A heredoc's end stays on its line."""
        self.answers("", [wrap % (cmd + "\n" * cmd.endswith("\nE")) for cmd in ALLOWED for wrap in WRAPS])

    def test_allowed_and_gaps(self):
        self.answers("", ALLOWED + GAPS)

    def test_an_unbind_keeps_its_own_answer(self):
        self.answers("codex", ("sdlc prompt; sdlc unbind codex", "echo `sdlc $x`; sdlc unbind codex"))
        self.answers("opencode", ("sdlc 2>f $x; sdlc unbind opencode",))
        self.answers("<harness>", ("sdlc 2>f unbind $x",))

    def test_bounded_at_the_cap(self):
        """CPU time, not wall time, so load can't fail it."""
        for head in HEADS:
            for unit in HOSTILE + t0055.HOSTILE:
                cmd = (head + unit * t0054.CAP)[: t0054.CAP]
                plain = t0054.plain_of(cmd)
                with self.subTest(head=head, unit=unit):
                    t = time.process_time()
                    human_only._unbinds(cmd, plain)
                    self.assertLess(time.process_time() - t, 2)

    def test_only_where_sdlc_shows(self):
        rnd, seen = random.Random(56), 0
        for _ in range(20_000):
            cmd = "".join(rnd.choice(TOKENS) for _ in range(rnd.randint(3, 14)))
            if human_only._unbinds(cmd, t0054.plain_of(cmd)) == human_only.HUMAN_FORM:
                seen += 1
                self.assertIn("sdlc", re.sub(r"\\\n|[\\'\"]", "", cmd), repr(cmd))
        self.assertGreater(seen, 0)


class Decisions(t0054.Placed):
    """What the gate guard says, in an initialized repo, one without `.aiops/` and no repo (ADR 0004)."""

    def setUp(self):
        super().setUp()
        for d in (self.root, self.bare, self.none):  # `v/bin/sdlc` exists, so only 0056 can refuse it; never run
            (d / "v" / "bin").mkdir(parents=True)
            (d / "v" / "bin" / "sdlc").write_text("x\n")

    def test_same_message_as_the_plain_command(self):
        said = {}
        for place, cwd in self.where():
            said[place] = plain = self.decide("sdlc close 0001", cwd)
            self.assertTrue(plain.startswith("BLOCKED [G-GATE-07]"), plain)
            starts = tuple(start + "$(which sdlc) $x 0001 plan" for start in STARTS)
            for cmd in PROMPT + VARIABLE + starts + MOVED + MENTIONS + ("sdlc prompt < f; gh pr review 1 --approve",):
                with self.subTest(place, cmd=cmd):
                    self.assertEqual(self.decide(cmd, cwd), plain)
        for plain in said.values():
            self.assertIn("`sdlc approve|close|unlock|hook|prompt|legacy-approvals`", plain)
        self.assertIn("they type `Intent|Spec|Plan Approved NNNN`", said["initialized repo"])
        for place in ("repo without .aiops", "no repo"):
            self.assertIn("/zouj-ai-sdlc:setup", said[place])

    def test_a_copy_lifts_nothing(self):
        """0052's exemption of a copy inside the project (contract 9) never covers these either."""
        copy, plain = "cp lib/sdlc_engine/a.py lib/sdlc_engine/b.py", self.decide("sdlc close 0001")
        self.assertNotIn("G-GATE-07", self.decide(copy))
        for cmd in ("sdlc prompt < f", "sdlc 2>/dev/null $x 0001 plan"):
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(f"{copy} && {cmd}"), plain)

    def test_as_before(self):
        for place, cwd in self.where():
            for cmd in ALREADY:
                with self.subTest(place, cmd=cmd):
                    self.assertTrue(self.decide(cmd, cwd).startswith("BLOCKED [G-GATE-07]"))
            for cmd in ALLOWED + GAPS:
                with self.subTest(place, cmd=cmd):
                    self.assertNotIn("G-GATE-07", self.decide(cmd, cwd))

    def test_trailer_procedure(self):
        """R-5: G-GATE-06 names commands that exist, not a path no message holds."""
        said = self.decide("git commit -m 'AIOps-Approval: plan 0001 sha256=0'")
        self.assertTrue(said.startswith("BLOCKED [G-GATE-06]"), said)
        self.assertIn("`sdlc approve NNNN intent|spec|plan`; `sdlc where` prints the exact command", said)


class Routes(t0054.RouteCase):
    """Through each harness's real hook entry, with no agent marker (AC-1, AC-2)."""

    ASKED = ("sdlc prompt < f", "echo `sdlc prompt < f`", "x=approve; sdlc 2>/dev/null $x 0001 plan")

    def test_three_harnesses(self):
        before = self.snapshot()
        for harness in self.HARNESSES:
            plain = self.bound(harness, "sdlc close 0001")
            self.assertEqual(plain[0], 2, plain[1])
            for cmd in self.ASKED:
                with self.subTest(harness, cmd=cmd):
                    self.assertEqual(self.bound(harness, cmd), plain)
            with self.subTest(harness, cmd="an ordinary script"):
                self.assertEqual(self.bound(harness, "S=$(command -v sdlc)\n$S status"), (0, ""))
        self.assertEqual(self.snapshot(), before)

    def test_codex_launcher_by_hand_is_refused(self):
        """Review round 1 left it open and 0057 closes it: the agent's own run of the Codex launcher's prompt event, with
        the arguments it asks for. Only judged here, never run."""
        hooks = json.loads((self.root / ".codex" / "hooks.json").read_text())["hooks"]
        said = hooks["UserPromptSubmit"][0]["hooks"][0]["command"]
        engine = re.search(r"sdlc-hook\.sh\" user-prompt-submit (--engine .*) \|\| exit 2$", said).group(1)
        launcher = (self.root / ".codex" / "sdlc-hook.sh").read_text()
        flag, *values = shlex.split(engine)
        self.assertEqual((flag, len(values)), ("--engine", 3))
        for name, value in zip(("engine_py", "engine_lib", "engine_version"), values):  # else it does nothing
            self.assertIn(f"\n{name}={shlex.quote(value)}\n".replace("'", ""), launcher.replace("'", ""))
        by_hand = BY_HAND % engine
        (self.root / "payload.json").write_text("{}\n")
        for harness in self.HARNESSES:
            with self.subTest(harness):
                status, said = self.bound(harness, by_hand)
                self.assertEqual(status, 2, said)
                self.assertIn("BLOCKED [G-GATE-07] by zouj-ai-sdlc: running a hook launcher's", said)

    def test_other_directories(self):
        before = self.snapshot()
        for harness in self.HARNESSES:
            for cwd in (self.bare, self.none):
                plain = self.elsewhere(harness, "sdlc close 0001", cwd)
                self.assertEqual(plain[0], 2, plain[1])
                for cmd in self.ASKED:
                    with self.subTest(harness, cwd=cwd, cmd=cmd):
                        self.assertEqual(self.elsewhere(harness, cmd, cwd), plain)
        self.assertEqual(self.snapshot(), before)


class Aliases(RepoCase):
    """R-1: an alias is an unknown command. Every run is in the test's own throwaway repo."""

    EVENTS = ("pre-edit", "pre-bash", "prompt", "session-start", "post-edit")

    def setUp(self):
        super().setUp()
        self.write("intent", INTENT)
        self.payload = {"prompt": "Intent Approved 0001", "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"}

    def state(self):
        files = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*")
                 if p.is_file() and ".git" not in p.relative_to(self.root).parts}  # fmt: skip
        return files, git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain")

    def assertApproved(self, r):
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("status: Approved", (self.d / "intent.md").read_text())

    def test_unknown_command(self):
        before = self.state()
        for event in self.EVENTS:
            for env in ({}, {"CLAUDE_PROJECT_DIR": str(self.root)}):
                with self.subTest(event, env=env):
                    r = self.run_sdlc(event, stdin=json.dumps(self.payload), env=env)
                    self.assertEqual((r.returncode, r.stdout), (1, ""))
                    said = f"unknown command '{event}'\n\nusage: sdlc <command>"
                    self.assertTrue(r.stderr.startswith(said), r.stderr)
                    self.assertEqual(self.state(), before)

    def test_the_payload_is_a_real_approval(self):
        """The control: the same input, given to the real prompt event, opens the gate."""
        before = self.state()
        self.assertApproved(self.hook("prompt", self.payload))
        self.assertNotEqual(self.state()[1], before[1])

    def test_input_is_not_read(self):
        for event in self.EVENTS:
            stdin = mock.Mock(read=mock.Mock(side_effect=AssertionError("read")))
            with self.subTest(event), mock.patch.object(sys, "stdin", stdin), \
                    contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
                self.assertEqual(cli.main([event]), 1)
                stdin.read.assert_not_called()

    def test_released_engine_sh_still_works(self):
        """0.7.x's hooks/engine.sh (test_fallback_warning.py pins its text by hash): all five events, on this engine."""
        now = (ROOT / "hooks" / "engine.sh").read_text()
        self.assertEqual(now.count(test_fallback_warning.Hooks.COMMENT), 1)  # else what runs below isn't 0.7.x's text
        text = now.replace(test_fallback_warning.Hooks.COMMENT, "")
        old = self.root.parent / f"{self.root.name}.engine-0.7.sh"
        old.write_text(text)
        self.addCleanup(old.unlink)
        env = {**self.env, "CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PROJECT_DIR": str(self.root)}

        def run(event, payload):
            return subprocess.run(["bash", str(old), event], input=json.dumps(payload), cwd=self.root, env=env,
                                  capture_output=True, text=True, timeout=60)  # fmt: skip

        shell = self.hook_input("Bash", command="echo x > src/app.py")
        write = self.hook_input("Write", file_path=str(self.root / "src/app.py"), content="x")
        for event, payload in (("pre-bash", shell), ("pre-edit", write)):  # state 1: code is read-only
            r = run(event, payload)
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("BLOCKED [G-LOCK-", r.stderr)
        r = run("session-start", {"cwd": str(self.root), "source": "startup"})
        self.assertIn("## zouj-ai-sdlc · intent 0001-csv-export", r.stdout)
        saved = self.hook_input("Write", file_path=str(self.d / "intent.md"), content="x")
        r = run("post-edit", {**saved, "hook_event_name": "PostToolUse"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertApproved(run("prompt", self.payload))

    def test_released_codex_launcher_still_approves(self):
        """0.7.4's Codex launcher (a pinned fixture) hands the human's phrase to its adapter, not to an alias."""
        launcher = ROOT / "tests" / "fixtures" / "launchers" / "codex-hook-0.7.4.sh"
        payload = json.dumps({**self.payload, "session_id": "s"})
        env = {**self.env, "ZOUJ_SDLC_LIB": str(ROOT / "lib")}
        r = subprocess.run(["sh", str(launcher), "user-prompt-submit"], input=payload, cwd=self.root, env=env,
                           capture_output=True, text=True, timeout=60)  # fmt: skip
        self.assertApproved(r)


class RuleText(t0054.Placed):
    """S4: what `sdlc why G-GATE-07` prints about 0056's readings (AC-5)."""

    def test_why(self):
        r = subprocess.run([sys.executable, "-I", t0055.SDLC, "why", "G-GATE-07"], cwd=self.none, env=self.env,
                           text=True, capture_output=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("hook, prompt, legacy-approvals", r.stdout)  # the title
        text = " ".join(r.stdout.split())
        for piece in ("(0056)", "`sdlc prompt`", "`sdlc 2>/dev/null $x`", "`$(which sdlc) $x`",  # what is refused
                      "the sdlc prompt hook", "`sdlc 2>/dev/null \"$@\"`", "`which sdlc 2>/dev/null $x`",
                      "`time echo \"$(which sdlc) $x\"`", "`sudo cp $(which sdlc) $dir`",  # the mentions
                      "`exec \"$(command -v sdlc)\" \"$@\"`",  # review round 2: a script's line, in a heredoc
                      "a line that starts with `sdlc` in backquotes",  # review round 3
                      "`S=$(which sdlc)`", "`sudo cp \"$S\" \"$dir\"`",  # the way round for that one
                      "`sdlc: prompt alias`", "`sdlc 2>/dev/null status $x`"):  # how to reword one
            with self.subTest(piece=piece):
                self.assertIn(piece, text)
        self.assertIn("Edit/Write tool", text.split("instead:", 1)[1])
        self.assertNotIn("a variable after a hidden `sdlc` isn't read", text)


if __name__ == "__main__":
    unittest.main()
