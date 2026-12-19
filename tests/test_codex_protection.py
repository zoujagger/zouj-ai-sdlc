"""0039 S2 (spec R-13): `.codex/hooks.json` and `.codex/sdlc-hook.sh` decide what Codex enforces, so the agent can't
write them: they are in `defaults/protected-paths` (both copies) and `cli.HUMAN_OWNED_RE`."""

import json
import unittest

from helpers import ROOT, RepoCase

import guard_corpus

TARGETS = (".codex/hooks.json", ".codex/sdlc-hook.sh")


class Lists(unittest.TestCase):
    def test_both_copies_list_the_targets(self):
        source = (ROOT / "defaults" / "protected-paths").read_bytes()
        packaged = (ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "protected-paths").read_bytes()
        self.assertEqual(packaged, source)
        lines = source.decode().splitlines()
        for target in TARGETS:
            self.assertIn(f"{target} guardrails are human-owned; propose the change in chat", lines)
        self.assertLess(lines.index(".claude/settings.json guardrails are human-owned; propose the change in chat"),
                        lines.index(".codex/hooks.json guardrails are human-owned; propose the change in chat"))
        self.assertFalse(any(ln.startswith(".codex/config.toml") for ln in lines))

    def test_human_owned(self):
        from sdlc_engine import cli

        for target in TARGETS:
            self.assertTrue(cli.HUMAN_OWNED_RE.match(target), target)
        for other in (".codex/config.toml", ".codex/agents/x.toml", ".codex/hooks.json.bak", "x/.codex/hooks.json"):
            self.assertFalse(cli.HUMAN_OWNED_RE.match(other), other)


class Guards(unittest.TestCase):
    """Through the Claude Code adapter's own guards, in an initialized repository (the corpus's fixture world)."""

    def run_files(self, path, setup="init"):
        return guard_corpus.run_case({"setup": setup, "hook": "guard-files",
                                      "payload": {"tool_name": "Write",
                                                  "tool_input": {"file_path": "{root}/" + path, "content": "x"}}})

    def test_edit_write_refused(self):
        for target in TARGETS:
            with self.subTest(target=target):
                rc, rule, err = self.run_files(target)
                self.assertEqual((rc, rule), (2, "G-FILE-04"), err)
                self.assertIn("guardrails are human-owned", err)
        rc, rule, _ = self.run_files(".codex/config.toml")
        self.assertEqual((rc, rule), (0, None))  # not in R-13


class Shell(RepoCase):
    """The gate guard (`sdlc hook pre-bash`) refuses shell writes to the two targets."""

    def test_shell_writes_refused(self):
        self.to_execution()  # code is writable: only the protection refuses
        self.assertFalse(self.hook("pre-bash", self.hook_input("Bash", command="echo x > src/app.py")).returncode)
        (self.root / ".codex").mkdir()
        for target in TARGETS:
            (self.root / target).write_text("{}\n")
        for cmd in ("echo x > .codex/sdlc-hook.sh", "sed -i s/a/b/ .codex/hooks.json", "rm .codex/sdlc-hook.sh",
                    "cp /dev/null .codex/hooks.json"):
            with self.subTest(cmd=cmd):
                r = self.hook("pre-bash", self.hook_input("Bash", command=cmd))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [G-FILE-0", r.stderr)

    def test_lifecycle_refuses_the_agent(self):
        from sdlc_engine import lifecycle

        self.to_execution()
        self.assertTrue(lifecycle.agent_may_write(self.root, "src/app.py"))
        for target in TARGETS:
            self.assertFalse(lifecycle.agent_may_write(self.root, target), target)


class Corpus(unittest.TestCase):
    def test_corpus_has_no_codex_path(self):
        """The 911-entry corpus is unchanged by R-13: none of its entries names `.codex`."""
        self.assertNotIn(".codex", json.dumps(json.loads(guard_corpus.FIXTURE.read_text())))


if __name__ == "__main__":
    unittest.main()
