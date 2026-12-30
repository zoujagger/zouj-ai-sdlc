"""0054: G-GATE-07 for the agent's own unbind of a harness whose hooks call the guards (codex, opencode).

`Recogniser` pins `human_only._unbinds` alone (spec contract 1): what it recognises, the mentions it can't tell from a
run, what passes, and the documented gaps.
"""

import json
import re
import time
import unittest
from pathlib import Path

import helpers  # noqa: F401 - puts lib/ on sys.path

from sdlc_engine import guards
from sdlc_engine.guards import human_only

CORPUS = Path(__file__).resolve().parent / "fixtures" / "guard-corpus.json"
CAP = 65536  # the command size cap of every pre-bash call
REFUSED = (  # (the answer of `_unbinds`, the command)
    ("codex", "sdlc unbind codex"), ("opencode", "sdlc unbind opencode"),
    # a path, options, quotes, a line continuation
    ("codex", "/opt/x/bin/sdlc -x unbind codex"), ("opencode", "/p/bin/sdlc -x unbind opencode"),
    ("codex", "\"sdl\\c\" 'unbind' \"codex\""), ("codex", "$'sdlc' unbind codex"),
    ("codex", "python3 bin/sdlc unbind codex"), ("codex", "uvx --from zouj-ai-sdlc sdlc unbind codex"),
    ("codex", "sdlc unbind \\\n  codex"), ("codex", "sdlc unbi\\\nnd co\\\ndex"), ("codex", "$s \\\n unbind codex"),
    ("codex", "echo a\\\\\nsdlc unbind codex"),
    # any position in the line, nested or piped
    ("codex", "cd /other && sdlc unbind codex"), ("codex", "sudo -u me sdlc unbind codex"),
    ("codex", "sdlc unbind claude && sdlc unbind codex"), ("codex", "(sdlc unbind codex)"),
    ("codex", "if $s unbind codex; then :; fi"), ("codex", "bash -c 'sdlc unbind codex'"),
    ("codex", "echo 'sdlc unbind codex' | sh"), ("codex", "bash <<<'sdlc unbind codex'"),
    ("codex", "bash <<'E'\nsdlc unbind codex\nE"), ("codex", "echo `sdlc unbind codex`"),
    ("codex", "echo $(sdlc unbind codex)"), ("codex", "c='sdlc unbind codex'; $c"),
    # a command word the guard can't read
    ("codex", "$s unbind codex"), ("codex", "${s}lc unbind codex"), ("opencode", "$s --x unbind opencode"),
    ("codex", "$(which sdlc) unbind codex"), ("codex", "\"$(command -v sdlc)\" unbind codex"),
    ("codex", "$(which sdlc | head -1) unbind codex"), ("codex", "`which sdlc` unbind codex"),
    ("codex", "$(f $(g)) unbind codex"), ("codex", "bin/sdl? unbind codex"), ("codex", "{sdlc,} unbind codex"),
    # a harness name the guard can't read
    ("<harness>", "s=sdlc; h=codex; $s unbind $h"), ("<harness>", "sdlc unbind $h"), ("<harness>", "sdlc unbind ${h}"),
    ("<harness>", "sdlc unbind \"$(echo codex)\""), ("<harness>", "sdlc unbind $'codex'"),
    ("<harness>", "sdlc unbind {codex,}"), ("<harness>", "sdlc unbind {claude,gemini}"),
    ("<harness>", "sdlc unbind [c]odex"), ("<harness>", "sdlc unbind co*"), ("<harness>", "sdlc unbind ???ex"),
    ("<harness>", "sdlc unbind o?encode"), ("<harness>", "sdlc unbind @(codex|x)"),
    ("<harness>", "$(which sdlc | head -1) unbind $h"), ("<harness>", "$(cat p) unbind $(echo codex)"),
    # redirects
    ("codex", "sdlc unbind 2>/dev/null codex"), ("codex", "sdlc unbind >/dev/null 2>&1 codex"),
    ("codex", "sdlc unbind &>/dev/null codex"), ("codex", "sdlc unbind>/dev/null codex"),
    ("codex", "sdlc unbind < /dev/null codex"), ("codex", "sdlc unbind >| f codex"),
    ("codex", "sdlc unbind <&- codex"),
    ("codex", "sdlc 2>/dev/null unbind codex"), ("codex", "$s unbind 2>/dev/null codex"),
    ("<harness>", "sdlc unbind {fd}>/dev/null codex"),
    ("codex", "sdlc unbind codex --dry-run"),
    # not in the plan's list (S1 deviations): a target or a harness word that reads as `sdlc`, and a command that starts
    # right after a redirect operator (a process substitution, a here-string)
    ("codex", "sdlc unbind > sdlc codex"), ("codex", "$s unbind 2>/p/sdlc codex"), ("<harness>", "sdlc unbind $sdlc"),
    ("codex", "sdlc unbind > $f codex"), ("codex", "sdlc > $f unbind codex"),
    ("codex", "cat <($s unbind codex)"), ("codex", "tee >($s -x unbind codex)"),
    ("codex", "bash <<<\"$s unbind codex\""),
    ("codex", "sdlc unbind <(sdlc -x unbind codex)"), ("codex", "sdlc unbind <($s unbind codex)"),
)  # fmt: skip
MENTIONS = (  # false positives, by the contract: refused, and named in the rule text
    ("codex", "grep -rn \"sdlc unbind codex\" docs"),
    ("codex", "git commit -m \"docs: `sdlc unbind codex` is refused\""),
    ("codex", "cat > n.md <<'E'\nrun sdlc unbind codex\nE"),
    ("<harness>", "grep -n \"sdlc unbind\" $f"), ("<harness>", "grep -n \"sdlc unbind\" *"),
    ("codex", "grep -n \"sdlc unbind\" codex.md"), ("codex", "sdlc unbind\ncodex exec hi"),
    ("codex", "git commit -m \"sdlc unbind <harness>: codex is refused\""),
    ("codex", "git commit -m \"[0054] unbind codex is refused\""), ("codex", "git commit -m \"x\n\n* unbind codex\""),
    ("codex", "echo $x unbind codex"),
)  # fmt: skip
EARLIER = (  # (the `ENGINE_RES` index that already refuses it, the command)
    (3, "sdlc $x codex"), (5, "alias u='sdlc unbind'; u codex"), (6, "echo codex | xargs sdlc unbind"),
    (4, "f() { sdlc unbind; }; f"), (9, "python3 -m sdlc_engine.cli unbind codex"),
)  # fmt: skip
ALLOWED = (
    "sdlc unbind claude", "sdlc unbind gemini", "sdlc unbind", "sdlc unbind; codex exec hi", "sdlc unbind | grep codex",
    "sdlc unbind > codex", "sdlc unbind --help", "sdlc unbind --x codex", "sdlc unbind -- codex", "sdlc unbind g*",
    "sdlc unbind claude codex", "sdlc help", "sdlc why G-GATE-07", "sdlc bind codex", "sdlc bind opencode --dry-run",
    "grep -rn unbind .", "grep -rn \"sdlc unbind\" docs", "grep -rn \"sdlc unbind\" docs/*.md *.md",
    "git commit -m \"unbind codex is refused\"", "git commit -m \"docs: \\`unbind codex\\` is refused\"",
    "git commit -m \"docs: sdlc unbind claude and gemini stay\"", "git commit -m \"sdlc bind/unbind codex\"",
    "git commit -m \"$(cat <<'EOF'\nunbind codex is human-only (0054)\nEOF\n)\"",
    "git commit -m \"$(cat <<'EOF'\ndocs: x (0054)\n\nunbind codex is human-only\nEOF\n)\"",
    "cat > notes.txt <<'E'\nusage: sdlc unbind <claude|codex|gemini|opencode>\nE",
    "tmux unbind $key", "$TMUX_BIN unbind $key", "$x unbind-key codex", "sdlc status && echo unbind codex",
)  # fmt: skip
GAPS = (  # "Left open by 0054": they pass; a later change that closes one moves it to REFUSED
    "sdlc {unbind,} codex", "sdlc unbin? codex", "parallel sdlc unbind ::: codex", "echo codex | xargs $s unbind",
    "$s unbind $h", "$s 2>/dev/null unbind codex", "x=unbind; $s $x codex", "$s ${x:-unbind} codex",
    "$(f \"$(g)\" y) unbind codex", "sdlc unbind < <(echo x) codex", "sh ./script-that-unbinds.sh",
)  # fmt: skip
HOSTILE = (  # repeated up to the 65,536-byte cap, after `unbind sdlc unbind `
    "-/sdlc ", "sdlc unbind ", "unbind ", "$(", "$(a ", "` ", "*", "sdlc unbind *a", "<", "< ", "&", "1", "sdlc",
    "sdlc)", "\\\n","-", "\t", "<\t\t\t\t", "a?", "$x ",
)  # fmt: skip


def plain_of(cmd):
    """The text G-GATE-07's checks read, built as `guards/bash.py` `_check_bash` builds it."""
    return guards.SPACE_RUN_RE.sub(guards._fold_newline_run, re.sub(r"[\\'\"]", "", cmd))


class Recogniser(unittest.TestCase):
    """`_unbinds` alone, called by nothing yet (S1)."""

    def answers(self, expected, cmds):
        for cmd in cmds:
            with self.subTest(cmd=cmd):
                self.assertEqual(human_only._unbinds(cmd, plain_of(cmd)), expected)

    def test_refused(self):
        for name, cmd in REFUSED:
            self.answers(name, (cmd,))

    def test_mentions(self):
        for name, cmd in MENTIONS:
            self.answers(name, (cmd,))

    def test_allowed(self):
        self.answers("", ALLOWED)

    def test_gaps(self):
        self.answers("", GAPS)

    def test_earlier(self):
        for index, cmd in EARLIER:
            with self.subTest(cmd=cmd):
                self.assertIn(index, human_only._engine_hits(plain_of(cmd)))

    def test_corpus_untouched(self):
        payloads = [e.get("payload") for e in json.loads(CORPUS.read_text())]  # none where the entry is raw text
        inputs = [p.get("tool_input") for p in payloads if isinstance(p, dict)]
        cmds = {i["command"] for i in inputs if isinstance(i, dict) and isinstance(i.get("command"), str)}
        self.assertGreater(len(cmds), 100)
        self.answers("", sorted(cmds))

    def test_bounded_at_the_cap(self):
        """CPU time, not wall time, so load can't fail it while a quadratic pass over 10,000 words does."""
        for unit in HOSTILE:
            cmd = ("unbind sdlc unbind " + unit * CAP)[:CAP]
            plain = plain_of(cmd)
            with self.subTest(unit=unit):
                t = time.process_time()
                human_only._unbinds(cmd, plain)
                self.assertLess(time.process_time() - t, 2)


if __name__ == "__main__":
    unittest.main()
