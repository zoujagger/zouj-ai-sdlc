"""0039 S4 (spec R-4, R-3): Codex's `apply_patch`, parsed strictly, every written, moved or deleted path judged by
the rules Claude Code's hooks run for a Write (guard-files, guard-tests, the gate's pre-edit) or an `rm` (the shell
hooks). Also as a shell command whose first word is `apply_patch`."""

import json
import subprocess
import sys
import unittest

from helpers import VERSION_ARGS, RepoCase

import guard_corpus
from test_codex_adapter import CODEX, LIB

INTENT_FILE = ".aiops/0001-csv-export/intent.md"


def patch(*ops):
    return "*** Begin Patch\n" + "".join(ops) + "*** End Patch\n"


def add(path, *lines):
    return f"*** Add File: {path}\n" + "".join(f"+{ln}\n" for ln in lines)


def delete(path):
    return f"*** Delete File: {path}\n"


def update(path, *hunk_lines, move=None):
    head = f"*** Update File: {path}\n" + (f"*** Move to: {move}\n" if move else "")
    return head + "".join(ln + "\n" for ln in hunk_lines)


class Grammar(unittest.TestCase):
    def setUp(self):
        from sdlc_engine.adapters import codex_patch

        self.cp = codex_patch

    def assertError(self, text, rule, needle):
        with self.assertRaises(self.cp.PatchError) as e:
            self.cp.parse(text)
        self.assertEqual(e.exception.rule, rule)
        self.assertIn(needle, e.exception.reason)

    def test_well_formed(self):
        ops = self.cp.parse(patch(add("a.txt", "one", "two"), delete("b.txt"),
                                  update("c.txt", "@@", " keep", "-old", "+new"),
                                  update("d.txt", "@@ def f():", "-x", "+y", "*** End of File", move="e.txt")))
        self.assertEqual([(o.kind, o.path, o.move_to) for o in ops],
                         [("add", "a.txt", None), ("delete", "b.txt", None), ("update", "c.txt", None),
                          ("update", "d.txt", "e.txt")])
        self.assertEqual(ops[0].content, "one\ntwo\n")
        self.assertEqual(ops[2].hunks[0].old, ["keep", "old"])
        self.assertEqual(ops[2].hunks[0].new, ["keep", "new"])
        self.assertEqual(ops[3].hunks[0].context, "def f():")
        self.assertTrue(ops[3].hunks[0].end_of_file)
        # The first hunk of an Update may omit its @@ line, as Codex accepts; CRLF line ends are read as LF.
        self.assertEqual(self.cp.parse(patch(update("c.txt", "-a", "+b")))[0].hunks[0].new, ["b"])
        self.assertEqual(len(self.cp.parse(patch(add("a", "x")).replace("\n", "\r\n"))), 1)

    def test_malformed(self):
        for text, needle in (
            ("", "*** Begin Patch"),
            (add("a", "x"), "*** Begin Patch"),
            ("*** Begin Patch\n" + add("a", "x"), "*** End Patch"),
            (patch("*** Rename File: a\n"), "unknown"),
            (patch(add("a", "x"), "stray line\n"), "unknown"),
            (patch(), "no file operation"),
            (patch(update("a")), "no hunk"),
            (patch(update("a", "@@ k", "@@", "-x")), "empty hunk"),
            (patch(update("a", "@@", "?bad")), "hunk line"),
            (patch(add("a", "x"), add("a", "y")), "more than once"),
            (patch(add("a", "x"), update("b", "-q", "+r", move="a")), "more than once"),
            (patch(add("", "x")), "empty path"),
            (patch(add("a", "x")) + "trailing\n", "after *** End Patch"),
        ):
            with self.subTest(text=text):
                self.assertError(text, "G-FAIL-02", needle)

    def test_bounds(self):
        self.assertError(patch(add("a" * 4096, "x")), "G-FAIL-03", "4,096 bytes")
        self.assertError(patch(add("a", "x" * (1 << 20))), "G-FAIL-03", "1 MiB")


class Hunks(unittest.TestCase):
    def setUp(self):
        from sdlc_engine.adapters import codex_patch

        self.cp = codex_patch

    def apply(self, old, *hunk_lines):
        op = self.cp.parse(patch(update("f", *hunk_lines)))[0]
        return self.cp.apply_hunks(old, op.hunks, "f")

    def test_matching(self):
        self.assertEqual(self.apply("a\nb\nc\n", "@@", " a", "-b", "+B"), "a\nB\nc\n")
        # Trailing, then surrounding whitespace ignored to match; the matched lines become the patch's own lines.
        self.assertEqual(self.apply("a  \nb\n", "@@", " a", "-b", "+B"), "a\nB\n")
        self.assertEqual(self.apply("  a\n b\n", "@@", " a", "-b", "+B"), "a\nB\n")
        self.assertEqual(self.apply("x\ny\nx\ny\n", "@@", "-x", "+X", "@@", "-x", "+Z"), "X\ny\nZ\ny\n")
        self.assertEqual(self.apply("a\nb\n", "@@", "+c"), "a\nb\nc\n")  # no old lines: appended
        self.assertEqual(self.apply("k\nv\nk\nv\n", "@@", "-v", "+V", "*** End of File"), "k\nv\nk\nV\n")
        self.assertEqual(self.apply("def f():\n  x\ndef g():\n  x\n", "@@ def g():", "-  x", "+  y"),
                         "def f():\n  x\ndef g():\n  y\n")
        self.assertEqual(self.apply("no newline", "@@", "-no newline", "+done"), "done\n")

    def test_context_not_found(self):
        with self.assertRaises(self.cp.PatchError) as e:
            self.apply("a\nb\n", "@@", " a", "-zzz", "+B")
        self.assertEqual(e.exception.rule, "G-FAIL-02")
        self.assertIn("f", e.exception.reason)
        with self.assertRaises(self.cp.PatchError):
            self.apply("a\n", "@@ missing header", "-a", "+b")


class Case(RepoCase):
    """Codex's adapter in the fixture repo, compared with Claude Code's hooks on the same change."""

    def codex(self, data):
        r = subprocess.run([sys.executable, "-I", "-c", CODEX, str(LIB), "pre-tool-use", *VERSION_ARGS],
                           input=json.dumps({"hook_event_name": "PreToolUse", "cwd": str(self.root), **data}),
                           capture_output=True, text=True, cwd=self.root, env=self.env, timeout=60)
        return r.returncode, r.stderr

    def apply_patch(self, text, tool="apply_patch", key="command"):
        return self.codex({"tool_name": tool, "tool_input": {key: text}})

    def shell(self, command):
        return self.codex({"tool_name": "shell", "tool_input": {"command": command}})

    def rule(self, result):
        m = guard_corpus.RULE_RE.search(result[1])
        return m.group(1) if m else None

    def claude_edit(self, rel, content):
        """The first block of Claude Code's Write hooks: guard-files, guard-tests, then the gate's pre-edit."""
        data = self.hook_input("Write", file_path=str(self.root / rel), content=content)
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.root)}
        for adapter in ("files", "tests"):
            r = subprocess.run([sys.executable, "-I", "-c", guard_corpus.ADAPTER, str(LIB), adapter],
                               input=json.dumps(data), capture_output=True, text=True, env=env, cwd=self.root)
            if r.returncode:
                return r.returncode, r.stderr
        r = self.hook("pre-edit", data, env={"CLAUDE_PROJECT_DIR": str(self.root)})
        return r.returncode, r.stderr

    def claude_bash(self, command):
        r = self.hook("pre-bash", self.hook_input("Bash", command=command),
                      env={"CLAUDE_PROJECT_DIR": str(self.root)})
        return r.returncode, r.stderr


class Judgment(Case):
    def test_front_matter_edit(self):
        self.to_execution()
        old = (self.root / INTENT_FILE).read_text()
        line = next(ln for ln in old.splitlines() if ln.startswith("approved-by:"))
        text = patch(update(INTENT_FILE, "@@", f"-{line}", "+approved-by: Someone Else <x@example.com>"))
        result = self.apply_patch(text)
        self.assertEqual(result[0], 2, result[1])
        self.assertEqual(self.rule(result), "G-GATE-04")  # approved-* is written only by a human approval
        claude = self.claude_edit(INTENT_FILE, old.replace(line, "approved-by: Someone Else <x@example.com>"))
        self.assertEqual(result, claude)
        for tool, key in (("Edit", "command"), ("Write", "input")):  # Codex's aliases for apply_patch
            self.assertEqual(self.apply_patch(text, tool, key), claude)

    def test_locked_code(self):
        result = self.apply_patch(patch(update("src/app.py", "@@", "-x = 1", "+x = 2")))
        self.assertEqual(result, self.claude_edit("src/app.py", "x = 2\n"))
        self.assertEqual(self.rule(result), "G-LOCK-01")
        self.to_execution()
        self.assertEqual(self.apply_patch(patch(update("src/app.py", "@@", "-x = 1", "+x = 2"))), (0, ""))

    def test_delete_is_rm(self):
        self.to_execution()
        result = self.apply_patch(patch(delete(INTENT_FILE)))
        self.assertEqual(self.rule(result), "G-ART-05")
        self.assertEqual(result, self.claude_bash(f"rm -- {INTENT_FILE}"))
        self.assertEqual(self.apply_patch(patch(delete("README.md"))), (0, ""))

    def test_move(self):
        self.to_execution()
        result = self.apply_patch(patch(update("src/app.py", "@@", "-x = 1", "+x = 2", move=".claude/settings.json")))
        self.assertEqual(self.rule(result), "G-FILE-04")
        result = self.apply_patch(patch(update(INTENT_FILE, "@@", " id: 0001", move="docs/intent.md")))
        self.assertEqual(self.rule(result), "G-ART-05")  # the source's removal
        self.assertEqual(self.apply_patch(patch(update("src/app.py", "@@", "-x = 1", "+x = 2", move="src/b.py"))),
                         (0, ""))

    def test_every_operation_judged(self):
        self.to_execution()
        result = self.apply_patch(patch(add("src/ok.py", "x"), add(".env", "X=1")))
        self.assertEqual(result[0], 2)
        self.assertIn("'.env'", result[1])
        self.assertEqual(result, self.claude_edit(".env", "X=1\n"))

    def test_unreadable(self):
        self.to_execution()
        for text, rule in ((patch(update("src/missing.py", "-a", "+b")), "G-FAIL-02"),
                           (patch(delete("src/missing.py")), "G-FAIL-02"),
                           (patch(add("src/app.py", "x")), "G-FAIL-02"),
                           (patch(update("src/app.py", "@@", "-nope", "+b")), "G-FAIL-02"),
                           ("not a patch", "G-FAIL-02"),
                           (patch(add("a", "x" * (1 << 20))), "G-FAIL-03")):
            with self.subTest(text=text[:60]):
                result = self.apply_patch(text)
                self.assertEqual((result[0], self.rule(result)), (2, rule), result[1])
                self.assertIn("Procedure:", result[1])
        self.assertEqual(self.rule(self.codex({"tool_name": "apply_patch", "tool_input": {"command": 3}})),
                         "G-FAIL-02")


class ShellPatch(Case):
    def test_heredoc_and_argument(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        self.assertEqual(self.rule(self.shell(f"apply_patch <<'EOF'\n{body}EOF\n")), "G-ART-05")
        self.assertEqual(self.rule(self.shell(f"applypatch <<EOF\n{body}EOF")), "G-ART-05")
        self.assertEqual(self.rule(self.shell(["apply_patch", body])), "G-ART-05")
        ok = patch(update("src/app.py", "@@", "-x = 1", "+x = 2"))
        self.assertEqual(self.shell(f"apply_patch <<'EOF'\n{ok}EOF\n"), (0, ""))

    def test_unread_forms_refused(self):
        self.to_execution()
        body = patch(update("src/app.py", "@@", "-x = 1", "+x = 2"))
        for command in (f"echo hi; apply_patch <<'EOF'\n{body}EOF\n", f"true && applypatch '{body}'",
                        f"bash -c \"apply_patch '{body}'\"", f"apply_patch <<'EOF'\n{body}EOF\nrm -rf src\n",
                        "apply_patch", "cat p | apply_patch", f"(apply_patch '{body}')"):
            with self.subTest(command=command[:40]):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertIn(self.rule(result), ("G-FAIL-05", "G-FAIL-02"))
        for command in ("grep -rn apply_patch src", "echo the apply_patch tool"):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (0, ""))


if __name__ == "__main__":
    unittest.main()
