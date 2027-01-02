"""0054: G-GATE-07 for the agent's own unbind of a harness whose hooks call the guards (codex, opencode).

`Recogniser` pins `human_only._unbinds` alone (spec contract 1): what it recognises, the mentions it can't tell from a
run, what passes, and the documented gaps. `Decisions` and `Routes` pin the refusal, in the gate guard and through each
harness's real hook entry; `Human` that the human's own unbind still works; `Message` the text and the
command it prints; `RuleText` what `sdlc why` says.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, SDLC, VERSION_ARGS, PlacedEngine, RepoCase, git

from sdlc_engine import engine_record, engine_roots, guards, lifecycle
from sdlc_engine.guards import human_only

CORPUS = Path(__file__).resolve().parent / "fixtures" / "guard-corpus.json"
CAP = 65536  # the command size cap of every pre-bash call
RUN = f"-I -c '{engine_record.USER_SITE_ENTRY}' {shlex.quote(str(ROOT / 'lib'))}"  # this checkout's engine (0055)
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
    ("codex", "sdlc unbind {fd}>/dev/null codex"), ("codex", "sdlc {fd}>/dev/null unbind codex"),
    ("codex", "sdlc unbind codex --dry-run"),
    # not in the plan's list (S1 deviations): a target or a harness word that reads as `sdlc`, and a command that starts
    # right after a redirect operator (a process substitution, a here-string)
    ("codex", "sdlc unbind > sdlc codex"), ("codex", "$s unbind 2>/p/sdlc codex"), ("<harness>", "sdlc unbind $sdlc"),
    ("codex", "sdlc unbind > $f codex"), ("codex", "sdlc > $f unbind codex"),
    ("codex", "cat <($s unbind codex)"), ("codex", "tee >($s -x unbind codex)"),
    ("codex", "bash <<<\"$s unbind codex\""),
    ("codex", "sdlc unbind <(sdlc -x unbind codex)"), ("codex", "sdlc unbind <($s unbind codex)"),
    # review round 1: an empty here-string or heredoc delimiter (without its quotes the next word looks like the
    # target), a `~` as the name, `unbind` and the name in one word, and `xargs` before a line continuation
    ("codex", "sdlc unbind <<<\"\" codex"), ("codex", "sdlc unbind <<'' codex"), ("codex", "sdlc unbind <<<x codex"),
    ("codex", "sdlc <<<unbind unbind codex"), ("codex", "sdlc <<unbind unbind codex\nunbind"),
    ("codex", "bash -c \"sdlc unbind <<<\\\"\\\" codex\""), ("codex", "sdlc unbi\\\nnd <<-'' codex"),
    ("codex", "sdlc <<<\"\" unbind codex"), ("codex", "$s unbind <<<\"\" codex"),
    ("<harness>", "OLDPWD=codex; sdlc unbind ~-"), ("<harness>", "HOME=codex; sdlc unbind ~"),
    ("<harness>", "$s unbind${IFS}codex"), ("<harness>", "$(which sdlc) unbind$IFS$h"),
    ("<harness>", "echo codex | xargs \\\n sdlc unbind"), ("<harness>", "echo unbind codex | xargs -n2 \\\n  sdlc"),
)  # fmt: skip
MENTIONS = (  # false positives, by the contract: refused, and named in the rule text
    ("codex", "grep -rn \"sdlc unbind codex\" docs"),
    ("codex", "git commit -m \"docs: `sdlc unbind codex` is refused\""),
    ("codex", "cat > n.md <<'E'\nrun sdlc unbind codex\nE"),
    ("<harness>", "grep -n \"sdlc unbind\" $f"), ("<harness>", "grep -n \"sdlc unbind\" *"),
    ("codex", "grep -n \"sdlc unbind\" codex.md"), ("codex", "sdlc unbind\ncodex exec hi"),
    ("codex", "git commit -m \"sdlc unbind <harness>: codex is refused\""),
    ("codex", "git commit -m \"[0054] unbind codex is refused\""), ("codex", "git commit -m \"x\n\n* unbind codex\""),
    ("codex", "echo $x unbind codex"), ("<harness>", "grep -rl unbind docs | xargs \\\n grep -n sdlc"),
)  # fmt: skip
EARLIER = (  # (the `ENGINE_RES` index that already refuses it, the command)
    (3, "sdlc $x codex"), (5, "alias u='sdlc unbind'; u codex"), (6, "echo codex | xargs sdlc unbind"),
    (4, "f() { sdlc unbind; }; f"), (9, "python3 -m sdlc_engine.cli unbind codex"),
    (3, "grep -n \"sdlc unbind$\" docs"),  # a mention, refused before 0054 too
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
    # review round 1: a number is skipped only as a redirect's descriptor
    "git commit -m \"sdlc 0054 unbind codex\"", "grep -n \"sdlc unbind\" ~/notes.md",
    "grep -c \"sdlc unbind\" <<<\"$out\"", "$TMUX_BIN unbind$x", "git commit -m \"docs: `sdlc unbind`, reworded\"",
)  # fmt: skip
GAPS = (  # "Left open by 0054": they pass; a later change that closes one moves it to REFUSED
    "sdlc {unbind,} codex", "sdlc unbin? codex", "sdlc ?nbind codex", "parallel sdlc unbind ::: codex",
    "echo codex | xargs $s unbind", "$s unbind $h", "$s 2>/dev/null unbind codex", "x=unbind; $s $x codex",
    "$s ${x:-unbind} codex",
    "$(f \"$(g)\" y) unbind codex", "sdlc unbind < <(echo x) codex", "sh ./script-that-unbinds.sh",
    "sdlc unbind >\"a b\" codex", "$'\\x73dlc' $'\\x75nbind' codex", "$s $'\\x75nbind' codex",
    "python3 -c \"import subprocess as s; s.run(['sdlc', 'unbind', 'codex'])\"",
    "$s unbind`printf ' codex'`", "sdlc unbind 2>'a;b' codex", "$'sdlc' $'unbind' codex", "echo a\\\\\nsdlc unb\\\nind codex",
    # the name apart from the command
    "c='sdlc unbind'; $c codex", "$(echo sdlc unbind) codex", "s=(sdlc unbind); \"${s[@]}\" codex",
    "printf 'sdlc unbind %s\\n' codex | sh", "{ printf 'sdlc unbind '; echo codex; } | sh",
    # the command in one word, or `sdlc` under another name
    "{sdlc,unbind,codex}", "{sdlc,unbind} codex", "sdlc${IFS}unbind${IFS}codex", "${s:-sdlc } unbind codex",
    "hash -p /p/sdlc x; x unbind codex", "SDLC unbind codex",
    "sdlc -C /x unbind codex",  # harmless: `sdlc` knows no option there, and exits 1
)  # fmt: skip
HOSTILE = (  # repeated up to the 65,536-byte cap, after `unbind sdlc unbind `
    "-/sdlc ", "sdlc unbind ", "unbind ", "$(", "$(a ", "` ", "*", "sdlc unbind *a", "<", "< ", "&", "1", "sdlc",
    "sdlc)", "\\\n","-", "\t", "<\t\t\t\t", "a?", "$x ", "xargs \\\n", "xargs;",
)  # fmt: skip


def plain_of(cmd):
    """The text G-GATE-07's checks read, built as `guards/bash.py` `_check_bash` builds it."""
    return guards.SPACE_RUN_RE.sub(guards._fold_newline_run, re.sub(r"[\\'\"]", "", cmd))


class Recogniser(unittest.TestCase):
    """S1: `_unbinds` alone."""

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


class Placed(PlacedEngine, RepoCase):
    """An initialized repo (self.root), one without `.aiops/` (self.bare) and a directory with no repo (self.none); the
    environment has a temporary home and no agent marker."""

    def setUp(self):
        super().setUp()
        self.to_execution()
        for name in [n for n in self.env if n.startswith(("CLAUDE", "CODEX", "OPENCODE", "ZOUJ_SDLC"))]:
            self.env.pop(name)
            os.environ.pop(name, None)
        self.env["SDLC_AUDIT_LOG"] = "off"
        self.bare = Path(tempfile.mkdtemp()).resolve()
        self.none = Path(tempfile.mkdtemp()).resolve()
        for d in (self.bare, self.none):
            self.addCleanup(shutil.rmtree, d, True)
        git(self.bare, "init", "-q")

    def where(self):
        return (("initialized repo", self.root), ("repo without .aiops", self.bare), ("no repo", self.none))

    def decide(self, cmd, cwd=None):
        return guards.check_bash({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd or self.root),
                                  "hook_event_name": "PreToolUse"}) or ""  # fmt: skip

    def bind(self, *harnesses):
        for h in harnesses:
            r = self.run_sdlc("bind", h)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def snapshot(self):
        """Every file under the three directories and the home, git's own files aside: path -> content."""
        out = {}
        for base in (self.root, self.bare, self.none, self.temp_home):
            for d, dirs, files in os.walk(base):
                if ".git" in dirs:
                    dirs.remove(".git")
                for name in files:
                    p = Path(d, name)
                    out[str(p)] = os.readlink(p) if p.is_symlink() else p.read_bytes()
        return out


class Decisions(Placed):
    """S2: what the gate guard decides, in an initialized repo, one without `.aiops/` and no repo (ADR 0004)."""

    def test_refused_everywhere(self):
        for place, cwd in self.where():
            for _, cmd in REFUSED + MENTIONS:
                with self.subTest(place, cmd=cmd):
                    out = self.decide(cmd, cwd)
                    self.assertTrue(out.startswith("BLOCKED [G-GATE-07]"), out)
                    self.assertIn("removes the files that make", out)

    def test_allowed_as_before(self):
        for place, cwd in self.where():
            for cmd in ALLOWED + GAPS:
                with self.subTest(place, cmd=cmd):
                    self.assertNotIn("G-GATE-07", self.decide(cmd, cwd))

    def test_earlier_refusals_stay(self):
        for place, cwd in self.where():
            for _, cmd in EARLIER:
                with self.subTest(place, cmd=cmd):
                    self.assertTrue(self.decide(cmd, cwd).startswith("BLOCKED [G-GATE-07]"))


class RouteCase(Placed):
    """A repo bound to codex and opencode, and a command through each harness's real hook entry (0055 uses it too)."""

    GUARDED = ("codex", "opencode")
    HARNESSES = ("claude", "codex", "opencode")

    def setUp(self):
        super().setUp()
        self.bind(*self.GUARDED)
        for name in ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "OPENCODE"):
            self.assertNotIn(name, self.env)

    def run_entry(self, argv, payload, cwd, **env):
        r = subprocess.run(argv, input=json.dumps(payload), cwd=cwd, env={**self.env, **env}, capture_output=True,
                           text=True, timeout=60)  # fmt: skip
        return r.returncode, self.shown(r.stderr)

    @staticmethod
    def shown(text):
        """`text` with the interpreter unnamed: engine.sh runs /usr/bin/python3, a launcher the one it was bound to."""
        for py in {sys.executable, "/usr/bin/python3"}:
            text = text.replace(f"{py} -I ", "<python> -I ")
        return text

    def payload(self, harness, command, cwd, **inp):
        if harness == "opencode":
            return {"v": 1, "event": "tool", "tool": "shell", "input": {"command": command, **inp}, "codemode": False,
                    "sessionID": "ses_1", "agent": "build", "cwd": str(cwd)}  # fmt: skip
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                "cwd": str(cwd), "session_id": "s"}  # fmt: skip

    def claude(self, command, cwd):
        return self.run_entry([str(ROOT / "hooks" / "engine.sh"), "pre-bash"], self.payload("claude", command, cwd),
                              cwd, CLAUDE_PROJECT_DIR=str(cwd))  # fmt: skip

    def bound(self, harness, command):
        """(status, message) of `command` through the entry the harness calls in the bound repo."""
        if harness == "claude":
            return self.claude(command, self.root)
        if harness == "codex":
            hooks = json.loads((self.root / ".codex" / "hooks.json").read_text())["hooks"]
            argv = ["sh", "-c", hooks["PreToolUse"][0]["hooks"][0]["command"]]
        else:
            plugin = (self.root / ".opencode" / "plugins" / "sdlc-zouj.ts").read_text()
            m = re.search(r'ENGINE = Object\.freeze\(\{ py: (".*?"), lib: (".*?"), version: (".*?") \}\)', plugin)
            engine = [json.loads(v) for v in m.groups()]
            argv = ["/bin/sh", str(self.root / ".opencode" / "sdlc-hook.sh"), "tool", "--engine", *engine]
        return self.run_entry(argv, self.payload(harness, command, self.root), self.root)

    def elsewhere(self, harness, command, cwd, **inp):
        """The same through engine.sh or the adapter's `main`, for a session in `cwd`, where nothing is bound."""
        if harness == "claude":
            return self.claude(command, cwd)
        code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                f"from sdlc_engine.adapters.{harness} import main\nsys.exit(main(sys.argv[2:]))")  # fmt: skip
        argv = [sys.executable, "-I", "-c", code, str(ROOT / "lib"), {"codex": "pre-tool-use"}.get(harness, "tool"),
                *VERSION_ARGS]
        return self.run_entry(argv, self.payload(harness, command, cwd, **inp), cwd)


class Routes(RouteCase):
    """S2: the agent's command through each harness's real hook entry, in a repo bound to codex and opencode."""

    def refused(self, answer, name):
        status, message = answer
        self.assertEqual(status, 2, message)
        reason = f"BLOCKED [G-GATE-07] by zouj-ai-sdlc: `sdlc unbind {name}` removes the files"
        self.assertTrue(message.startswith(reason), message)
        self.assertIn("Procedure: ask the human.", message)
        self.assertIn(f"unbind: <python> {RUN} unbind {name}. ", message)  # S3

    def test_three_harnesses(self):
        before = self.snapshot()
        for name in self.GUARDED:
            answers = {h: self.bound(h, f"sdlc unbind {name}") for h in self.HARNESSES}
            for h, answer in answers.items():
                with self.subTest(h, unbind=name):
                    self.refused(answer, name)
            self.assertEqual(len(set(answers.values())), 1, answers)
        self.assertEqual(self.snapshot(), before)

    def test_other_directories(self):
        before = self.snapshot()
        for name in self.GUARDED:
            for h in self.HARNESSES:
                for cwd in (self.bare, self.none):
                    with self.subTest(h, unbind=name, cwd=cwd):
                        self.refused(self.elsewhere(h, f"sdlc unbind {name}", cwd), name)
                    with self.subTest(h, unbind=name, cd=cwd):
                        self.refused(self.bound(h, f"cd {cwd} && sdlc unbind {name}"), name)
            with self.subTest("opencode workdir", unbind=name):  # refused for a reason of the adapter's own
                status, message = self.elsewhere("opencode", f"sdlc unbind {name}", self.root, workdir=str(self.bare))
                self.assertEqual(status, 2, message)
        self.assertEqual(self.snapshot(), before)

    def test_claude_and_gemini_pass(self):
        for name in ("claude", "gemini"):
            for h in self.HARNESSES:
                with self.subTest(h, unbind=name):
                    self.assertEqual(self.bound(h, f"sdlc unbind {name}"), (0, ""))


class Human(Placed):
    def test_unbinds_all_four(self):
        """The human's own terminal: no marker, no guard. `unbind` itself doesn't change (contract 3)."""
        launchers = [self.root / p for h in ("codex", "opencode") for p in lifecycle.LOCAL_FILES[h]]
        self.bind("claude", "codex", "gemini", "opencode")
        self.assertTrue(all(p.is_file() for p in launchers), launchers)
        for h in ("claude", "codex", "gemini", "opencode"):
            with self.subTest(h):
                r = self.run_sdlc("unbind", h)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(f"Unbound {h} guidance", r.stdout)
                owners = {o for e in lifecycle.load(self.root)["projections"].values() for o in e["owners"]}
                self.assertNotIn(h, owners)
        self.assertFalse([p for p in launchers if p.exists()])


class Message(Placed):
    """S3 (contract 2): the reason, and the exact command of the engine that judged the call."""

    CHECKOUT = f"{shlex.quote(sys.executable)} {RUN}"

    def printed(self, message):
        """The command the message gives the human."""
        m = re.search(r"in the repository to unbind: (.+)\. If the command only mentions it, ", message)
        self.assertTrue(m, message)
        return m.group(1)

    def paste(self, message):
        """The printed command, run as it is by the human's shell in self.root."""
        return subprocess.run(["sh", "-c", self.printed(message)], cwd=self.root, env=self.env, text=True,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=60)  # fmt: skip

    def test_text(self):
        for name, harness in (("codex", "Codex"), ("opencode", "OpenCode")):
            with self.subTest(name):
                self.assertEqual(
                    self.decide(f"sdlc unbind {name}").strip(),
                    f"BLOCKED [G-GATE-07] by zouj-ai-sdlc: `sdlc unbind {name}` removes the files that make {harness} "
                    "call these guards, so later sessions there would run unguarded; it is human-only.\n"
                    "Procedure: ask the human. If they want it, they run this in their own terminal, in the repository "
                    f"to unbind: {self.CHECKOUT} unbind {name}. If the command only mentions it, leave out `sdlc` or "
                    "the harness name, or write the text with the Edit/Write tool. (details: `sdlc why G-GATE-07`)",
                )

    def test_only_the_running_engine_is_named(self):
        """Spec flag 3: nothing from the agent's command, the repository, the environment or PATH."""
        planted = self.root / "bin" / "sdlc"
        planted.parent.mkdir()
        planted.write_text("#!/bin/sh\n")
        planted.chmod(0o755)
        want = f"{self.CHECKOUT} unbind codex"
        elsewhere = {
            "PATH": f"{planted.parent}:{os.environ['PATH']}",
            "ZOUJ_SDLC_LIB": str(self.none),
            "CLAUDE_PLUGIN_ROOT": str(self.root),
        }
        with mock.patch.dict(os.environ, elsewhere):
            for cmd in ("bin/sdlc unbind codex", f"{planted} unbind codex", f"cd {self.bare} && sdlc unbind codex"):
                with self.subTest(cmd=cmd):
                    message = self.decide(cmd)
                    self.assertEqual(self.printed(message), want)
                    for path in (self.root, self.bare, self.none):
                        self.assertNotIn(str(path), message)

    def test_unreadable_name(self):
        message = self.decide("h=codex; sdlc unbind $h")
        self.assertEqual(self.printed(message), f"{self.CHECKOUT} unbind '<harness>'")
        self.assertIn("The harness name can't be read here, so it counts as codex or opencode.", message)
        self.assertIn("for claude or gemini, write the name out.", message)
        self.bind("codex")
        before = self.snapshot()
        r = self.paste(message)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("<harness>", r.stderr)
        self.assertEqual(self.snapshot(), before)

    def test_installed_without_bin(self):
        lib = self.temp_home / "opt" / "site-packages"
        lib.mkdir(parents=True)
        entry = f"-c '{engine_record.USER_SITE_ENTRY}' {shlex.quote(str(lib))}"
        for own, run in (([], entry), ([str(lib)], "-m sdlc_engine.cli")):  # the interpreter's own site directory or not
            with self.subTest(run=run), mock.patch("site.getsitepackages", lambda own=own: own):
                with mock.patch.object(engine_roots, "engine_dir", lambda: str(lib)):
                    message = self.decide("sdlc unbind codex")
                self.assertEqual(self.printed(message), f"{shlex.quote(sys.executable)} -I {run} unbind codex")

    def test_printed_command_unbinds(self):
        """The procedure works: pasted into a terminal in the bound repo, it unbinds."""
        self.bind("codex", "opencode")
        for name in ("codex", "opencode"):
            with self.subTest(name):
                r = self.paste(self.decide(f"sdlc unbind {name}"))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertIn(f"Unbound {name} guidance", r.stdout)
                self.assertFalse([p for p in lifecycle.LOCAL_FILES[name] if (self.root / p).exists()])

    def test_fallback(self):
        """A command that can't be built never lifts the refusal."""
        broken = mock.patch.object(engine_record, "engine_command", mock.Mock(side_effect=OSError("no")))
        for label, patch in (("raises", broken), ("no interpreter", mock.patch.object(sys, "executable", ""))):
            for cmd, run in (("sdlc unbind codex", "sdlc unbind codex"), ("sdlc unbind $h", "sdlc unbind '<harness>'")):
                with self.subTest(label, cmd=cmd), patch:
                    message = self.decide(cmd)
                    self.assertTrue(message.startswith("BLOCKED [G-GATE-07]"), message)
                    self.assertEqual(self.printed(message), run)

    def test_loaded_only_to_refuse(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            "from sdlc_engine import guards\n"
            "for cmd in ('ls', 'sdlc unbind claude', 'sdlc unbind codex'):\n"
            "    out = guards.check_bash({'tool_name': 'Bash', 'tool_input': {'command': cmd}, 'cwd': '.'})\n"
            "    print(bool(out), 'sdlc_engine.engine_record' in sys.modules)"
        )
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib")], cwd=self.root, env=self.env,
                           capture_output=True, text=True, timeout=60)  # fmt: skip
        self.assertEqual(r.stdout, "False False\nFalse False\nTrue True\n", r.stderr)


class RuleText(Placed):
    """S4: what `sdlc why G-GATE-07` prints about the refused unbind."""

    def test_why(self):
        r = subprocess.run([sys.executable, "-I", SDLC, "why", "G-GATE-07"], cwd=self.none, env=self.env, text=True,
                           capture_output=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        text = " ".join(r.stdout.split())
        for piece in ("uninstall, unbind codex, unbind opencode)",  # the title
                      "`sdlc unbind codex`", "`sdlc unbind opencode`", "call the guards", "`unbind claude`",
                      "a name the guard can't read", "commit message", "`[0054] unbind codex`", "leave out",
                      "Edit/Write"):  # fmt: skip
            with self.subTest(piece=piece):
                self.assertIn(piece, text)


if __name__ == "__main__":
    unittest.main()
