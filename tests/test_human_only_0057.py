"""0057: G-GATE-07 for a hook launcher's prompt event run by hand, and for the engine started by `pipx run`.

`Launcher` and `Pipx` pin one reading alone (spec contracts 1 and 2). `LauncherDecisions` and `PipxDecisions` pin what the
gate guard says (contracts 2 and 3), in an initialized repo, one without `.aiops/` and no repo; `LauncherRoutes` and
`PipxRoutes` the same through each harness's real hook entry. Every command here is only judged, never run.
"""

import subprocess
import sys
import time
import unittest

import test_human_only_0054 as t0054  # the modules, not their classes: unittest would run those tests twice
import test_human_only_0055 as t0055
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
    # review round 1: spaces inside brackets, nested substitutions, a shell with a name the guard can't read, `$'…'`
    f"( sh {L} {E} < p )", f"( ./x {E} )", f"echo $( sh {L} {E} < p )", f"echo ` sh {L} {E} `", f"cat <( ./x {E} )",
    f"sh \"$(dirname \"$(git rev-parse --git-dir)\")/{L}\" {E} < p", f"\"$(dirname \"$(git rev-parse --git-dir)\")/{L}\" {E}",
    f"A=$(echo $(date)) ./x {E}", f"A=(a b) ./x {E}", f"sh $(echo $(echo $(echo ./x))) {E}", f"echo `echo $(sh {L} {E})`",
    f"bash <(cat {L}) {E} < p", f". <(cat {L}) {E}", f"sh {L} < <(cat p) {E}", f"sh {L} > >(tee f) {E}",
    f"$SHELL {L} {E} < p", f"$(which sh) {L} {E}", f"$(command -v sh) -x {L} {E}", f"b=sh; $b x.sh {E}",
    f"sh {L} $'{E}'", f"f() {{ sh x.sh {E} < p; }}; f", f"function f {{ sh x.sh {E}; }}; f", f"bash -c -x './x {E}'",
    f"echo 'a ( b' ; sh {L} {E}", f"echo 'a ` b' ; `sh {L} {E}`", f"echo ') ) `' && ./x {E}",
    f"c='./{L} {E}'; $c", f"sudo -u git ./x {E}", f"flock grep ./x {E}", f"env -u rg ./x {E}", f"time flock grep ./x {E}",
    f"sudo su git -c './x {E}'", f"timeout -k 5 9 ./x {E}",
    f"A=a\\ b sh {L} {E}", f"~/My\\ Projects/{L} {E}", f"A=a\\;b ./x {E}", f". -- {L} {E}", f"source $f {E}", f"time . x.sh {E}",
    f"timeout 1e1 ./x {E}", f"timeout 0x5 ./x {E}", f"timeout .5s ./x {E}",
    f"A='a b' sh {L} {E}", f"A=\"a; b\" ./x {E}", f"\"./my dir/x.sh\" {E}", f"./x <<<'a b' {E}", f"./x >'a b' {E}",
    f"c='sh x.sh {E}'; $c", f"c='sh -x {L} {E}'; $c", f"alias h='sh {L} {E}'", f"export c='./x {E}'",
    f"sh 'a(b' {E}", f"bash -norc x.sh {E}", f"bash -rcfile /dev/null {L} {E}", f"bash -restricted x.sh {E}",  # review round 2
    f"env -vu git ./{L} {E}", f"sudo -nu git ./x {E}", f"xargs -rI cat ./x {E}",
    f"timeout $T ./x {E}", f"env -u B A=1 ./x {E}", f"sudo -- ./x {E}", f"stdbuf -oL ./x {E}", f"time . {L} {E}",
    f"command . {L} {E}", f"python3 -W ignore ./x.py {E}", f"sudo env A=1 sh x.sh {E}", f"env A=1 $SHELL x.sh {E}",
)  # fmt: skip
LAUNCHER_MENTIONS = (  # false positives by the contract: allowed on main, refused after; the rule text names them
    f"./other-tool/hook.sh {E}", f"git commit -m 'close it\n\nsh {L} {E}'", f"git commit -m 'refuse `sh {L} {E}`'",
    f"cat > n.md <<'E'\nsh {L} {E}\nE", f"/usr/bin/grep {E} docs/x", f"\"$RG\" {E} docs", f"sudo -E rg -g '*.py' {E}",
    f"cat > n.md <<'E'\n`codex.py` {E} is\nE",  # the same text as a command that runs what `codex.py` prints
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
    # review round 1: a word in backquotes before the event, in a message, a search or a note; tests; what `-c` runs
    f"git commit -m 'the `codex.py` {E} event'", f"git commit -m 'docs: `Codex` {E} is refused'",
    f"git commit -m 'the `sh` launcher runs {E}'", f"grep -rn '`prompt` {E}' docs", f"echo \"`date` {E}\"",
    f"cat > n.md <<'E'\nThe `bash` tests cover {E} too\nE", f"git commit -m '(docs) {E}'", f"echo \"$(date) {E}\"",
    f"git commit -m 'the `a` and `b/c` {E}'", f"git commit -m '- sh {L} {E}'",
    f"[ {E} = \"$e\" ]", f"[[ {E} == $e ]]", f"test {E} = $e", f"bash -c 'grep -rn foo docs/x {E}'", f"$RG foo docs {E}",
    f"time grep -rn --include='*.py' {E} lib", f"timeout 60 rg -g 'docs/*' {E}", f"timeout 60 rg --glob '*.md' {E}",
    f"nice grep -r --exclude='*.pyc' {E} .", f"xargs -n1 rg -g '*.py' {E} < f", f"env A=1 rg -g '*.sh' {E}",
    f"time grep docs/x {E}", f"time git log -- docs/a.md {E}", f"xargs -n 1 grep docs/x {E}", f"sudo nice grep docs/x {E}",
    f"git commit -m 'x\n\n* {E} is refused\n**Codex** {E} too\n[0057] {E} is\n- {E}\n'",  # review round 2: lists, tags
    f"cat > n.md <<'E'\n* {E}\n[0057] {E}\nE", f"SHELL=bash make {E}", f"export A=b; grep {E} docs/x",
    f"python3 -m pytest . -k {E}", f"python3 -m pytest -q . -k {E}", f"python3 -m unittest discover -s . -k {E}",
    f"time find . -name {E}", f"sudo find . -name {E}", f"timeout 30 find . -name {E}", f"time tree . -P {E}",
    f"sudo docker build . -t {E}", f"python3 scripts/x.py docs/a {E}", f"time ack docs/x {E}", f"python3 -m pytest docs/x {E}",
    f"echo 'a b/c' {E}", f"grep a\\ b docs/x {E}", f"jq '.[] | select(. == \"{E}\")' f",
    f"jq '.hooks | keys[] | select(. != \"{E}\")' f", f"jq 'map(. // \"{E}\")' f", f"yq '.a[] | select(. == \"{E}\")' docs/x",
    f"python3 -c \"open('docs/x', '{E}')\"", f"python3 - <<'X'\ns = s.replace('a/b', '{E}')\nX",
    f"python3 - <<'X'\np = os.path.join('tests/fixtures', '{E}')\nX", f"cat > t.py <<'X'\n    (\"tests/x.json\", \"{E}\"),\nX",
    f"cat > t.json <<'X'\n  \"docs/x\": \"{E}\",\nX", f"case \"$e\" in {E}) echo a;; esac", f"awk '$1 == \"{E}\"' docs/x",
    f"grep -rn 'a b' docs/x {E}",
)  # fmt: skip
LAUNCHER_GAPS = (  # "Left open by 0057": they pass; a later change that closes one moves it
    f"e={E}; sh {L} $e", f"sh {L} user-prompt-submi?", f"find . -exec sh {L} {E} \\;", f"case a in a) sh {L} {E};; esac",
    f"PATH=.codex:$PATH sdlc-hook.sh {E}", "sh ./script-that-runs-the-launcher.sh",
    f"sh {L} $(echo {E})", f"set -- {E}; . {L}", f"$b $f {E}", f"sh -c './x \"$@\"' _ {E}", f"A='a b' sh -c 'sh {L} {E}'",
    f"bash -c '\"$@\"' _ sh {L} {E}", f"sh {L} user-prompt-submi{{t,}}",
    f"$SHELL x {E}", f"./{L} $z {E}", f"f() {{ ./x \"$1\"; }}; f {E}", f"bash -co posix 'sh {L} {E}'",
    "eval \"$(jq -r '.hooks.UserPromptSubmit[0].hooks[0].command' .codex/hooks.json)\" < p",
    f"bash -c 'A=\"a b\" sh {L} {E}'", f"bash -c '\"./my dir/x.sh\" {E}'", f"x=\"$(A='a b' sh {L} {E})\"",
    f"A='x\ny' sh {L} {E}",
    f"echo 'sh {L} {E}' | sh", f"echo {E} | xargs ./x", f"parallel ./x ::: {E}", f"./x, {E}",
)  # fmt: skip
LAUNCHER_HOSTILE = (
    f"sh {E[:-1]} ", f"grep {E} ", f"{E} ", "$(", "`", f"$(a {E} ", "a=b ", "env ", "sh ", "sh -c ", "(", ")", "<", "<(", "&", "a",
    "\n", "2>f ", "{a,b}", "./x ", "$x ", f"`{E}` ", "<<<'' ",
    "( ", "$( ", ") ", "` ", "(`", "$(a) ", "f() { ", "$", "$(`", "(a ", "<(a) ", "{ ", "sh -c -x ", "'", '"', "'a b' ", "\\", "\"\\", "'\"", "A=sh ", "alias ", "*", "[a] ",
)  # fmt: skip

P = "pipx run zouj-ai-sdlc"
SUBS = (  # R-2: after P, allowed on main and refused after, with what `sdlc` and the same words say
    "approve 0001 plan", "close 0001", "unlock", "hook prompt < f", "prompt < f", "legacy-approvals", "uninstall",
    "unbind codex", "unbind opencode", "unbind $h", "$x 0001 plan", "$(echo approve) 0001 plan", "\"$@\"",
    "2>/dev/null approve 0001 plan", "2>/dev/null $x 0001 plan", "<f prompt", "-x approve 0001 plan", "'approve' 0001 plan",
    "\\\n approve 0001 plan", "appr\\\nove 0001 plan", "<<<'' approve 0001 plan",
)  # fmt: skip
PIPX = (  # every one runs `close 0001`, and answers as `sdlc close 0001`
    "pipx run zouj-ai-sdlc==0.7.4 close 0001", "pipx run 'zouj-ai-sdlc[x]==0.7.4' close 0001",
    "pipx run 'zouj-ai-sdlc>=0.7' close 0001", "pipx run 'zouj-ai-sdlc >= 0.7, < 1' close 0001",
    "pipx run zouj-ai-sdlc==$V close 0001", "pipx run zouj-ai-sdlc==${V} close 0001",
    "pipx run \"zouj-ai-sdlc==$(cat v)\" close 0001", "pipx run Zouj_AI_SDLC close 0001",
    # options before the name, some with a value
    "pipx run --no-cache zouj-ai-sdlc close 0001", "pipx run --python 3.12 zouj-ai-sdlc close 0001",
    "pipx run --spec zouj-ai-sdlc==0.7.4 zouj-ai-sdlc close 0001", "pipx run --spec=. zouj-ai-sdlc close 0001",
    "pipx run --spec git+https://g/x/zouj-ai-sdlc zouj-ai-sdlc close 0001", "pipx run --spec zouj-ai-sdlc $app close 0001",
    "pipx run --spec 'zouj-ai-sdlc @ git+https://g/x' zouj-ai-sdlc close 0001", "pipx run -- zouj-ai-sdlc close 0001",
    "pipx run --pip-args '--pre -q' zouj-ai-sdlc close 0001",
    "pipx run --pip-args='--index-url https://x' zouj-ai-sdlc close 0001", "pipx --quiet run zouj-ai-sdlc close 0001",
    "pipx run --newopt value zouj-ai-sdlc close 0001",  # stress test 2: an option the guard doesn't know
    # review round 1: redirects before the name, or after it to a path in a variable; a value the shell computes
    "pipx 2>/dev/null run zouj-ai-sdlc close 0001", "pipx run 2>/dev/null zouj-ai-sdlc close 0001",
    "pipx run <p zouj-ai-sdlc close 0001", "pipx run --no-cache 2> f zouj-ai-sdlc close 0001",
    "pipx run &>f zouj-ai-sdlc close 0001", "pipx run 2>&1 zouj-ai-sdlc close 0001",
    "pipx run zouj-ai-sdlc >$HOME/log close 0001", "pipx run zouj-ai-sdlc <$TMPDIR/p.json close 0001",
    "pipx run zouj-ai-sdlc > $d/f close 0001", "pipx run zouj-ai-sdlc >$LOG close 0001", "pipx run zouj-ai-sdlc >1.log close 0001",
    "pipx run --python $(which python3) zouj-ai-sdlc close 0001", "pipx run --python `which python3` zouj-ai-sdlc close 0001",
    "pipx run $'zouj-ai-sdlc' close 0001",
    # review round 2: any version, an address, a version in brackets
    "pipx run --pip-args -q\\ x zouj-ai-sdlc close 0001", "pipx run --spec '/my dir/x' zouj-ai-sdlc close 0001", "pipx run --pip-args 'a b' zouj-ai-sdlc close 0001",
    "python3 pipx.pyz run zouj-ai-sdlc close 0001", "pipx run zouj-ai-sdlc==v0.7.4 close 0001", "pipx run 'zouj-ai-sdlc!=0-1' close 0001", "pipx run zouj-ai-sdlc===x-y+z close 0001",
    "pipx run 'zouj-ai-sdlc (==0.7.4)' close 0001", "pipx run 'zouj-ai-sdlc @ git+https://g/x' close 0001",
    "pipx run 'zouj-ai-sdlc[x]@git+https://g/x' close 0001", "pipx run zouj-ai-sdlc==${V:-0.7.4} close 0001",
    "pipx run 'zouj-ai-sdlc>v0.7,<1' close 0001", "pipx run zouj-ai-sdlc >~/log close 0001", "pipx run zouj-ai-sdlc<f close 0001",
    # pipx itself
    "python3 -m pipx run zouj-ai-sdlc close 0001", "/usr/bin/pipx run zouj-ai-sdlc close 0001",
    "$(which pipx) run zouj-ai-sdlc close 0001", "`which pipx` run zouj-ai-sdlc close 0001",
    "uvx pipx run zouj-ai-sdlc close 0001",
    # hidden as 0055 and 0056 read it
    "echo f | pipx run zouj-ai-sdlc close 0001", "bash -c 'pipx run zouj-ai-sdlc close 0001'",
    "c='pipx run zouj-ai-sdlc close 0001'; $c", "echo `pipx run zouj-ai-sdlc close 0001`",
    "pipx \\\n run zouj-ai-sdlc close 0001", "pi\\\npx run zouj-ai-sdlc close 0001",
    "pipx run --no-cache \\\n  zouj-ai-sdlc \\\n  close 0001", "cd /o && pipx run zouj-ai-sdlc close 0001",
    "pipx run black x; pipx run zouj-ai-sdlc close 0001", "alias p='pipx run zouj-ai-sdlc'",
    "f() { pipx run zouj-ai-sdlc \"$@\"; }",
)  # fmt: skip
PIPX_MENTIONS = (  # false positives by the contract: allowed on main, refused after
    "git commit -m 'refuse pipx run zouj-ai-sdlc close'", "grep -rn 'pipx run zouj-ai-sdlc hook' docs",
    "cat > n.md <<'E'\npipx run zouj-ai-sdlc close 0001\nE", "pipx run --newopt ruff zouj-ai-sdlc $x",  # stress test 2
)  # fmt: skip
PIPX_ALREADY = ("echo approve | xargs pipx run zouj-ai-sdlc", "pipx run zouj-ai-\\\nsdlc approve 0001 plan")
PIPX_ALLOWED = (  # allowed on main and after
    P, f"{P} status", f"{P} --version", f"{P} validate", f"{P} why G-GATE-07", f"{P} new x", f"{P} uninstall --dry-run",
    f"{P} unbind claude", f"{P} status $x", f"{P} doctor", f"{P} repair --yes", f"{P} 2>/dev/null status $x",
    "pipx run zouj-ai-sdlc==0.7.4 status", "pipx run zouj-ai-sdlc==v0.7.4 status",
    "pipx run 'zouj-ai-sdlc @ git+https://g/x' status", "pipx run zouj-ai-sdlc==$V status", "pipx run \"zouj-ai-sdlc==$(cat v)\" status",
    "pipx install zouj-ai-sdlc", "pipx install zouj-ai-sdlc $x", "pipx upgrade zouj-ai-sdlc $x", "pipx uninstall zouj-ai-sdlc",
    "pipx install --force zouj-ai-sdlc==0.7.4 $x", "pipx runpip zouj-ai-sdlc list $x", "pipx list; echo zouj-ai-sdlc hook",
    "pipx run ruff check zouj-ai-sdlc $x", "pipx run black ~/programs/zouj-ai-sdlc $x",
    "pipx run --python 3.12 ruff check zouj-ai-sdlc $x", "pipx run --no-cache ruff zouj-ai-sdlc $x",
    "pipx run --python=3.12 ruff zouj-ai-sdlc $x", "pipx run zouj-ai-sdlc-extra approve", f"{P}; pipx run ruff approve",
    "pipx run\nzouj-ai-sdlc hook", f"{P} status\npipx run ruff $x",
    f"{P} >/tmp/log status", "pipx run 2>f ruff check zouj-ai-sdlc $x",
    "pipx run --pip-args='-q' black zouj-ai-sdlc $x", "pipx list > zouj-ai-sdlc $x",
    "cd ~/programs/zouj-ai-sdlc $x", "cp -r ~/programs/zouj-ai-sdlc $dest", "git clone https://github.com/x/zouj-ai-sdlc $dir",
    "git clone https://github.com/x/zouj-ai-sdlc.git $dir", "gh pr view 85 -R x/zouj-ai-sdlc $flags",
    "git commit -m 'zouj-ai-sdlc hook: say why'", "pip install zouj-ai-sdlc $x", "uv tool install zouj-ai-sdlc $x",
    "docker run zouj-ai-sdlc $x", "grep -rn 'pipx run zouj-ai-sdlc' docs", "git commit -m 'refuse pipx run zouj-ai-sdlc'",
)  # fmt: skip
PIPX_GAPS = (  # "Left open by 0057": they pass
    "p=pipx; $p run zouj-ai-sdlc approve 0001 plan", "n=zouj-ai-sdlc; pipx run $n approve 0001 plan",
    "pipx run {zouj-ai-sdlc,} approve 0001 plan", f"{P} ?pprove 0001 plan",
    "pipx run git+https://g/x/zouj-ai-sdlc approve 0001 plan",
    "pipx run \"zouj-ai-sdlc; python_version>'3'\" approve 0001 plan",
    "pipx run --python $(dirname $(which python3))/python3 zouj-ai-sdlc approve 0001 plan",
    "pipx run $OPTS zouj-ai-sdlc approve 0001 plan", "pipx $OPTS run zouj-ai-sdlc approve 0001 plan",
    "uvx pipx@latest run zouj-ai-sdlc approve 0001 plan", "pipx3 run zouj-ai-sdlc approve 0001 plan",
    "pipx.exe run zouj-ai-sdlc approve 0001 plan", "pipx run < <(cat p) zouj-ai-sdlc approve 0001 plan",
)  # fmt: skip
PIPX_HOSTILE = (
    "pipx ", "pipx run ", "pipx -a ", "pipx run -a ", "pipx run --a b ", P + " ", P + " $x ", P + "[", P + "==1,", P + "==$(",
    P + "==`", "pipx run @ ", "pipx\n", "pipx run --a pipx ", "pipx)", "zouj-ai-sdlc==", " ", "pipx run --a\t",
    "-=pipx ", "--a=pipx ", "--pip-args=pipx run ", "pipx run --a `", "pipx run --a $(", "pipx run --a <f ", P + " >$x", "pipx run <", "==", "@", "zouj-ai-sdlc", "zouj-ai-sdlc(", "zouj-ai-sdlc==a", P + " status\n", "\n",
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


class Pipx(unittest.TestCase):
    """`_pipx_readings` alone: what each `pipx run` of the engine is read as."""

    def test_reads_as_sdlc(self):
        for cmd, want in (
            (f"{P} close 1", "sdlc close 1"), ("/usr/bin/pipx run zouj-ai-sdlc==0.7.4 status", "/usr/bin/sdlc status"),
            ("$(which pipx) run zouj-ai-sdlc $x", "$(which sdlc) $x"), (f"true; {P}; {P} x", "true; sdlc; sdlc x"),
            ("pipx run --spec 'zouj-ai-sdlc @ git+https://g' zouj-ai-sdlc x", "sdlc x"),
        ):  # fmt: skip
            with self.subTest(cmd=cmd):
                self.assertEqual([" ".join(t.replace(" ;", ";").split()) for t in human_only._pipx_readings(cmd)], [want])

    def test_nothing_to_read(self):
        for cmd in ("pipx run ruff check zouj-ai-sdlc $x", "pipx install zouj-ai-sdlc $x", "cd ~/zouj-ai-sdlc $x", "sdlc close 1",
                    "pipx run zouj-ai-sdlc-extra approve", "pipx run\nzouj-ai-sdlc hook"):  # fmt: skip
            with self.subTest(cmd=cmd):
                self.assertEqual(human_only._pipx_readings(cmd), [])

    def test_bounded_at_the_cap(self):
        """CPU time of the reading and of the scan that runs on it."""
        for unit in PIPX_HOSTILE:
            cmd = ("pipx run " if unit.strip() else P + " x") + (unit * CAP)[: CAP - 2 * len(P) - 10] + " " + P
            with self.subTest(unit=unit):
                t = time.process_time()
                for text in human_only._pipx_readings(cmd + "\nx"):
                    human_only._unbinds(text, text)
                    if not unit.strip():  # the older patterns are bounded on blank lines only (0025 S2)
                        for r in (human_only.UNINSTALL_RE, *human_only.ENGINE_RES[:7]):
                            r.search(text)
                self.assertLess(time.process_time() - t, 2)


class PipxDecisions(t0054.Placed):
    """What the gate guard says, against `sdlc` and the same words (contract 2)."""

    def test_same_message_as_sdlc(self):
        for place, cwd in self.where():
            for sub in SUBS:
                with self.subTest(place, sub=sub):
                    plain = self.decide(f"sdlc {sub}", cwd)
                    self.assertTrue(plain.startswith("BLOCKED [G-GATE-07]"), plain)
                    self.assertEqual(self.decide(f"{P} {sub}", cwd), plain)

    def test_every_spelling(self):
        for place, cwd in self.where():
            plain = self.decide("sdlc close 0001", cwd)
            for cmd in PIPX + PIPX_MENTIONS + PIPX_ALREADY:
                with self.subTest(place, cmd=cmd):
                    self.assertEqual(self.decide(cmd, cwd), plain)

    def test_a_copy_lifts_nothing(self):
        copy = "cp lib/sdlc_engine/a.py lib/sdlc_engine/b.py"
        self.assertNotIn("G-GATE-07", self.decide(copy))
        self.assertEqual(self.decide(f"{copy} && {P} close 0001"), self.decide("sdlc close 0001"))

    def test_as_before(self):
        for place, cwd in self.where():
            for cmd in PIPX_ALLOWED + PIPX_GAPS:
                with self.subTest(place, cmd=cmd):
                    self.assertNotIn("G-GATE-07", self.decide(cmd, cwd))


class PipxRoutes(t0054.RouteCase):
    def test_three_harnesses(self):
        before = self.snapshot()
        for harness in self.HARNESSES:
            plain = self.bound(harness, "sdlc close 0001")
            self.assertEqual(plain[0], 2, plain[1])
            for cmd in (f"{P} close 0001", "pipx run --no-cache zouj-ai-sdlc==0.7.4 prompt < f"):
                with self.subTest(harness, cmd=cmd):
                    self.assertEqual(self.bound(harness, cmd), plain)
            with self.subTest(harness, cmd="status"):
                self.assertEqual(self.bound(harness, f"{P} status"), (0, ""))
        self.assertEqual(self.snapshot(), before)


class RuleText(t0054.Placed):
    """S4: what `sdlc why G-GATE-07` prints about 0057's readings (AC-5)."""

    def test_why(self):
        r = subprocess.run([sys.executable, "-I", t0055.SDLC, "why", "G-GATE-07"], cwd=self.none, env=self.env,
                           text=True, capture_output=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("a hook launcher's prompt event", r.stdout)  # the title
        text = " ".join(r.stdout.split())
        for piece in ("(0057)", f"`sh {L} {E} < f`", "whatever the file's name", f"`bash run.sh -k {E}`", "another tool's hook script",
                      f"`grep {E} docs/x` and the launchers' other events pass", "`pipx run zouj-ai-sdlc` is read as `sdlc`",
                      "`zouj-ai-sdlc==0.7.4`", "`pipx run --newopt ruff zouj-ai-sdlc $x` is refused", "`pipx install`",
                      "leave out the script's path", "leave out `run` or the subcommand",
                      f"`/usr/bin/grep {E} docs/x`", "a line that starts with a word in backquotes and then the event",
                      "by its bare name", "drop the wrapper or put the event before the path or glob"):  # fmt: skip
            with self.subTest(piece=piece):
                self.assertIn(piece, text)
        self.assertIn("leave out the script's path", text.split("nstead:", 1)[1])
