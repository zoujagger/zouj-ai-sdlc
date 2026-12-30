"""0053 S6 (AC-4, R-10, contract 8): G-ENV-06. The agent's command can't set or clear ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV,
which choose the engine that judges it, in any repo or in none (ADR 0004). Reads and mentions pass."""

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helpers import SDLC, RepoCase

from sdlc_engine import guards
from sdlc_engine.core import errors
from sdlc_engine.guards import human_only

NAMES = ("ZOUJ_SDLC_LIB", "ZOUJ_SDLC_DEV")
TEXT = (
    "BLOCKED [G-ENV-06] by zouj-ai-sdlc: the command sets or clears ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV, which would change "
    "which engine judges the agent's calls.\n"
    "Procedure: leave them alone; the human sets ZOUJ_SDLC_LIB in their own terminal before starting the harness, or "
    "runs sdlc bind or sdlc repair from the engine they want (ZOUJ_SDLC_DEV is set only by make dev). (details: `sdlc "
    "why G-ENV-06`)"
)
REFUSED = (
    "NAME=/x sdlc status", "NAME=/x", "NAME+=:/y", "a=1 NAME=/x make check",
    "export NAME=/x", "export NAME", "declare -x NAME=/x", "typeset -x NAME", "readonly NAME", "local NAME=/x",
    "env NAME=/x make", "env -S 'NAME=/x make'", "env -u NAME make", "env --unset=NAME make", "unset NAME",
    "printf -v NAME %s /x", "read -r NAME <<<'/x'",
    ': "${NAME:=/x}"', "echo ${NAME=/x}", "for NAME in /x; do make; done", "for NAME; do make; done",
    "bash -c 'NAME=/x sdlc status'", "bash -c 'export NAME=/x; make'", "cd /tmp && NAME=/x make", "cd /tmp && unset NAME",
    'export "NAME"=/x', "exp\\ort NAME''=/x", "ZOUJ\\_SDLC''_LIB=/x make","make check\nexport NAME=/x",
    "for NAME do make; done", "NAME[0]=/x make", "NAME[0]+=/x", "mapfile -t NAME <<<'/x'", "readarray NAME < f", "getopts a NAME",
)  # fmt: skip
COMPUTED = (
    "export ${n}=/x", 'declare -x "Z${s}"=/x', "export `echo NAME`=/x", "export $(echo NAME)=/x", "typeset -x Z*=/x",
    "readonly {ZOUJ_SDLC_LI,}B=/x", "local $n", "bash -c 'export ${n}=/x'", 'bash -lc "export \\${n}=/x; make"',
    "cd /tmp && export ${n}=/x", "command export $n=/x", "eval 'export ${n}=/x'", "a=1 export $n=1",
    "export A=$(f $(g)) ${n}=/x", 'export A="a b" ${n}=/x', "export \\\n  ${n}=/x", "if true; then export $n=1; fi",
    "env -S 'bash -c \"export ${n}=/x\"'", "(export $n=1)", "! declare -gx $n=1",
    "export A=`date` ${n}=/x", "export A=${B:-c d} ${n}=/x", 'export A="$(echo "a b")" ${n}=/x', "export A#b ${n}=/x",
    """export A="${B:-'}" ${n}=/x""", "export A=`echo '` ${n}=/x'`; export ${n}=/x",
    '"export" ${n}=/x', "e\\xport ${n}=/x", "ex''port $n", "make\nexport ${n}=/x",
    'export "A=$x" "${n}=/x"', 'export "A=$x" ${n}=/x', "export 'A=$x' $n=1", 'declare -x "Z$s=/x"', "export -f $n",
    # 0053 review round 5: text a shell reads, wherever it stands
    "bash <<'E'\nexport ${n}=/x\nE", "cat <<'E' | sh\nexport $n=1\nE", "cat <<E\n$(export ${n}=/x; make)\nE",
    "f() { export $n=1; }; f", "x=$(true) export $n=1", 'bash -c "x $(date); export ${n}=/x"',
    'bash -c "export $(echo NAME)=/x"', "# don't\nexport ${n}=/x", "cat <<'E'\nit's\nE\nexport ${n}=/x",
    "trap 'export $n=1' EXIT", 'echo "$(export $n=1)"', "cat > a.js <<'E'\nexport * from 'a'\nE\nexport $n=1",
    "env -S 'export $n=1'", 'eval "a=1; export $n=1"',
)  # fmt: skip
READS = (
    'echo "$NAME"', "echo ${NAME:-unset}", '[ -n "$NAME" ] && echo y', 'test -z "$NAME"', "grep -rn NAME docs",
    "rg NAME lib", "cat docs/NAME.md", "[ $NAME = /x ]", "printenv NAME",
)  # fmt: skip
ORDINARY = (  # an export or a local whose *name* is literal, or the word in another place
    'export CFLAGS="-O2 $CFLAGS"', "export PATH=$HOME/bin:$PATH", "export A=1 B=$A", "export MSG='a $b' C=`date`",
    "export A=$(echo $x | tr a b)", "ls /usr/local/bin $HOME", "git grep export *.js", "npm run export -- $x",
    'echo "export $x"', "echo local $x", "local x=${1:-a} y=$2", "declare -A m=([a]=$x)", "declare -p PATH",
    "readonly N=5 && echo $N", "export -p | grep $x", "grep -n 'export ' *.sh", "ls local/ $x",
    # 0053 review C-5: a value's backquotes, ${ } and nested quotes, and a comment
    "export NOW=`date +%s`", "export V=`echo $x`", "export A=${B:-x $y}", "export A=1 # costs $5",
    'export A="$(echo "$x $y")"', 'export A="${B:-"x $y"}" C=1', "export A=$(echo `date` ${x:-$y z})", "export A=$((1 + $x))",
    # 0053 review round 4: the `=` inside the quotes ends the name, and options that only print
    'export "PATH=$HOME/bin:$PATH"', "export 'A=$x'", 'declare -x "V=$(date)"', 'local "a=$1"', 'export FOO"=$x"',
    'export "A=$x" "B=${y}"', "export A\\=$x", "declare -f $fn", "declare -F $fn", "typeset -fp $fn", "declare -p $x",
    # 0053 review round 5: another language's `export` in a heredoc, a search or a message
    *(f"cat > src/index.js <<'EOT'\n{line}\nEOT" for line in (
        "export * from './a'", "export { a, b } from './a'", "export class Foo {\n}", "export interface Foo {\n}",
        "export default {\n}", "declare module '*.svg' {\n}", "const s = `it's`\nexport { s }")),
    "cat > a.ts <<EOT\nexport { a } from './a'\nEOT", "cat > a.js <<-'EOT'\n\texport { a }\n\tEOT",
    "cat > a.js <<'EOT'\nxs.reduce((a, b) => a)\nexport { xs }\nEOT\ncat > b.js <<'EOT'\nexport * from './a'\nEOT",
    "export A=1; cat > a.js <<'EOT'\nexport { a }\nEOT", "grep -c 'export *' src/x.js", "grep -rnc 'export {' src",
    "rg -c 'declare *' src", "rg -S 'export *' src", "git commit -m 'add\nexport * from b'",
    "export A=1 && git commit -m \"add\nexport * from b\"",
    "git commit -m \"$(cat <<'EOF'\nadd\n\nexport * from b\nit's {a}\nEOF\n)\"",
    "export PATH=$(brew --prefix)/bin:$PATH", 'export A="$(date) $x" B=1',
)  # fmt: skip


class EngineVars(RepoCase):
    def setUp(self):
        super().setUp()
        self.to_execution()
        self.bare = Path(tempfile.mkdtemp()).resolve()  # a repo without .aiops/
        self.none = Path(tempfile.mkdtemp()).resolve()  # no repo
        for d in (self.bare, self.none):
            self.addCleanup(shutil.rmtree, d, True)
        subprocess.run(["git", "init", "-q", str(self.bare)], check=True)

    def decide(self, cmd, cwd):
        return guards.check_bash({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd),
                                  "hook_event_name": "PreToolUse"})  # fmt: skip

    def where(self):
        return (("initialized repo", self.root), ("repo without .aiops", self.bare), ("no repo", self.none))

    def test_refused(self):
        for place, cwd in self.where():
            for form in REFUSED:
                for name in NAMES:
                    cmd = form.replace("NAME", name)
                    with self.subTest(place, cmd=cmd):
                        self.assertEqual((self.decide(cmd, cwd) or "").strip(), TEXT)

    def test_computed_names_refused(self):
        for place, cwd in self.where():
            for form in COMPUTED:
                cmd = form.replace("NAME", NAMES[0])
                with self.subTest(place, cmd=cmd):
                    self.assertIn("[G-ENV-06]", self.decide(cmd, cwd) or "")

    def test_reads_pass(self):
        for place, cwd in self.where():
            for form in READS:
                for name in NAMES:
                    cmd = form.replace("NAME", name)
                    with self.subTest(place, cmd=cmd):
                        self.assertIsNone(self.decide(cmd, cwd))

    def test_a_value_read_in_a_declaration_passes(self):
        """0053 review round 3: `export X=$NAME` only reads NAME; a brace list still names it."""
        for name in NAMES:
            for form in ('export FOO="$NAME"', "export FOO=${NAME}", "local x=$NAME", "declare -x FOO=$NAME/bin"):
                with self.subTest(form, name=name):
                    self.assertNotIn("G-ENV-06", self.decide(form.replace("NAME", name), self.root) or "")
            for form in ("export FOO=$NAME NAME=x", "export {NAME,FOO}=x", "export FOO=${NAME:=x}", "export $NAME=x"):
                with self.subTest(form, name=name):
                    self.assertIn("G-ENV-06", self.decide(form.replace("NAME", name), self.root) or "")

    def test_ordinary_declarations_pass(self):
        for cmd in ORDINARY:
            with self.subTest(cmd=cmd):
                self.assertNotIn("G-ENV-06", self.decide(cmd, self.root) or "")

    def test_after_env_02(self):
        for cmd in ("CLAUDECODE= ZOUJ_SDLC_LIB=/x x", "env -i -S 'ZOUJ_SDLC_LIB=/x make'"):
            with self.subTest(cmd=cmd):
                self.assertIn("[G-ENV-02]", self.decide(cmd, self.root) or "")

    def test_registry(self):
        r = subprocess.run([sys.executable, "-I", SDLC, "why", "G-ENV-06"], capture_output=True, text=True,
                           env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]})  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("setting or clearing ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV, which choose the engine that judges the agent",
                      " ".join(r.stdout.split()))  # fmt: skip

    def test_scan_is_bounded(self):
        """The computed-name scan of a command at the size cap: CPU time, far under the call's 5 s deadline."""
        for unit in ("export a ", ";export a=1", "export $(", "'export ", '"', "\n", "export 'a", "`export ", 'bash -c "', "bash <<E\nexport a\n",
                     "cat <<'E'\n((\nE\nexport a=$b\n"):  # fmt: skip
            cmd = (unit * (65000 // len(unit)))[:65000]
            with self.subTest(unit=unit):
                t = time.process_time()
                try:
                    human_only._computed_declaration(cmd)
                except errors.ScanBounded:
                    pass
                self.assertLess(time.process_time() - t, 2)


if __name__ == "__main__":
    unittest.main()
