"""Binding file parser and CLI safety contracts for intent 0033."""

import unittest

from helpers import HomeIsolation, engine_placed


class ManagedRegion(unittest.TestCase):
    BEGIN = "<!-- zouj-ai-sdlc:begin v1 -->"
    END = "<!-- zouj-ai-sdlc:end v1 -->"

    def test_parse_one_valid_region_and_sorted_harness_sections(self):
        from sdlc_engine.bindings import parse_region

        text = (
            "User intro\n\n" + self.BEGIN + "\n<!-- harnesses: claude,codex -->\n"
            "### Harness: claude\nClaude rules\n### Harness: codex\nCodex rules\n" + self.END + "\n\nUser tail\n"
        )
        region = parse_region(text)
        self.assertEqual(region.prefix, "User intro\n\n")
        self.assertEqual(region.harnesses, ("claude", "codex"))
        self.assertEqual(region.sections["claude"], "Claude rules\n")
        self.assertEqual(region.sections["codex"], "Codex rules\n")
        self.assertEqual(region.suffix, "\nUser tail\n")

    def test_rejects_malformed_unmatched_reversed_duplicate_nested_and_unknown_reserved_markers(self):
        from sdlc_engine.bindings import BindingFormatError, parse_region

        valid = self.BEGIN + "\n<!-- harnesses: claude -->\n### Harness: claude\nRules\n" + self.END
        malformed = (
            self.BEGIN,
            self.END,
            self.END + "\n" + self.BEGIN,
            valid + "\n" + self.BEGIN + "\n<!-- harnesses: claude -->\n### Harness: claude\nRules\n" + self.END,
            self.BEGIN + "\n<!-- harnesses: claude -->\n" + self.BEGIN + "\n### Harness: claude\nx\n" + self.END + "\n" + self.END,
            valid.replace("begin v1", "begin v2"),
            valid.replace("begin v1", "start v1"),
            "User text <!-- zouj-ai-sdlc:unknown v1 -->\n" + valid,
            "User text\n<!-- harnesses: claude -->\n",
        )
        for text in malformed:
            with self.subTest(text=text), self.assertRaises(BindingFormatError):
                parse_region(text)

    def test_rejects_metadata_section_and_unknown_harness_mismatches(self):
        from sdlc_engine.bindings import BindingFormatError, parse_region

        cases = (
            "<!-- harnesses: codex,claude -->\n### Harness: claude\na\n### Harness: codex\nb\n",
            "<!-- harnesses: claude,claude -->\n### Harness: claude\na\n",
            "<!-- harnesses: claude -->\n### Harness: claude\na\n### Harness: claude\nb\n",
            "<!-- harnesses: claude -->\n### Harness: codex\na\n",
            "<!-- harnesses: unknown -->\n### Harness: unknown\na\n",
            "<!-- harnesses: claude -->\n### Harness: claude\na\n### Harness: codex\nb\n",
        )
        for body in cases:
            text = self.BEGIN + "\n" + body + self.END
            with self.subTest(body=body), self.assertRaises(BindingFormatError):
                parse_region(text)

    def test_render_preserves_unmanaged_prefix_and_suffix(self):
        from sdlc_engine.bindings import parse_region, render_region

        prefix, suffix = "User text\n\n", "\nTail\n"
        text = prefix + self.BEGIN + "\n<!-- harnesses: claude -->\n### Harness: claude\nOld\n" + self.END + suffix
        region = parse_region(text)
        rendered = render_region(region, {"claude": "New\n"})
        self.assertTrue(rendered.startswith(prefix))
        self.assertTrue(rendered.endswith(suffix))
        self.assertIn("### Harness: claude\nNew\n", rendered)


class BindingCLI(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        import tempfile
        from pathlib import Path

        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        # 0035: these tests are a human's runs. Under the agent's markers, a bind into a repo with .aiops/ and the
        # read-only lock is refused (0035 R-11), so the markers are cleared here as RepoCase clears them.
        import os
        from unittest.mock import patch

        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION")}
        self._env = patch.dict(os.environ, env, clear=True)
        self._env.start()
        placed = engine_placed()  # 0053 S16: this checkout can't be bound for real
        placed.__enter__()
        self.addCleanup(placed.__exit__, None, None, None)

    def tearDown(self):
        self._env.stop()
        self.tmp.cleanup()
        super().tearDown()

    def run_cli(self, command, *args):
        import contextlib
        import io
        from unittest.mock import patch

        from sdlc_engine import cli

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(cli, "project_root", return_value=self.root), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = cli.main([command, *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_bind_targets_native_guidance_file_and_renders_all_profiles(self):
        for harness, target in (("claude", "AGENTS.md"), ("codex", "AGENTS.md"),
                                ("opencode", "AGENTS.md"), ("gemini", "GEMINI.md")):
            with self.subTest(harness=harness):
                code, _, err = self.run_cli("bind", harness)
                self.assertEqual((code, err), (0, ""))
                text = (self.root / target).read_text()
                self.assertIn(f"### Harness: {harness}", text)
                if harness == "claude":
                    self.assertIn("installed and enabled", text)
                else:
                    self.assertIn("advisory", text)

    def test_bind_appends_unmanaged_file_and_is_idempotent(self):
        path = self.root / "AGENTS.md"
        path.write_text("User-owned guidance\n\n")
        self.assertEqual(self.run_cli("bind", "codex")[0], 0)
        once = path.read_bytes()
        self.assertTrue(once.startswith(b"User-owned guidance\n\n"))
        self.assertEqual(self.run_cli("bind", "codex")[0], 0)
        self.assertEqual(path.read_bytes(), once)

    def test_bind_updates_only_requested_co_bound_section(self):
        self.assertEqual(self.run_cli("bind", "claude")[0], 0)
        path = self.root / "AGENTS.md"
        path.write_text(path.read_text().replace("Follow the repository's approved SDLC workflow.", "Edited guidance."))
        before_codex = "### Harness: codex\nCodex custom text\n"
        # A co-bound section remains byte-identical while another harness is refreshed.
        from sdlc_engine.bindings import parse_region, render_region

        parsed = parse_region(path.read_text())
        sections = dict(parsed.sections, codex=before_codex.split("### Harness: codex\n", 1)[1])
        path.write_text(render_region(parsed, sections))
        self.assertEqual(self.run_cli("bind", "claude")[0], 0)
        self.assertIn(before_codex, path.read_text())

    def test_bind_dry_run_prints_diff_without_write_or_directory_creation(self):
        code, stdout, stderr = self.run_cli("bind", "gemini", "--dry-run")
        self.assertEqual((code, stderr), (0, ""))
        self.assertIn("GEMINI.md", stdout)
        self.assertFalse((self.root / "GEMINI.md").exists())

    def test_bind_rejects_symlink_outside_root_and_non_regular_target_without_write(self):
        outside = self.root.parent / (self.root.name + "-outside")
        outside.write_text("outside\n")
        try:
            (self.root / "AGENTS.md").symlink_to(outside)
            code, _, err = self.run_cli("bind", "claude")
            self.assertNotEqual(code, 0)
            self.assertTrue(err)
            self.assertEqual(outside.read_text(), "outside\n")
        finally:
            outside.unlink(missing_ok=True)

    def test_bind_malformed_marker_failure_keeps_target_bytes(self):
        path = self.root / "AGENTS.md"
        original = b"<!-- zouj-ai-sdlc:begin v1 -->\ntruncated\n"
        path.write_bytes(original)
        code, _, err = self.run_cli("bind", "claude")
        self.assertNotEqual(code, 0)
        self.assertTrue(err)
        self.assertEqual(path.read_bytes(), original)

    def test_bind_preserves_crlf_user_prefix_and_dry_run_is_read_only(self):
        path = self.root / "AGENTS.md"
        original = b"User prefix one\r\nUser prefix two\r\n"
        path.write_bytes(original)
        code, _, err = self.run_cli("bind", "codex")
        self.assertEqual((code, err), (0, ""))
        bound = path.read_bytes()
        self.assertTrue(bound.startswith(original))

        code, stdout, err = self.run_cli("bind", "claude", "--dry-run")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Harness: claude", stdout)
        self.assertEqual(path.read_bytes(), bound)

    def test_unbind_preserves_crlf_user_prefix_and_suffix_bytes(self):
        path = self.root / "AGENTS.md"
        prefix = b"User prefix one\r\nUser prefix two\r\n"
        suffix = b"User suffix one\r\nUser suffix two\r\n"
        path.write_bytes(prefix)
        self.assertEqual(self.run_cli("bind", "claude")[0], 0)
        path.write_bytes(path.read_bytes() + suffix)

        code, _, err = self.run_cli("unbind", "claude")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(path.read_bytes(), prefix + suffix)

    def test_bind_and_unbind_reject_non_regular_target_without_write(self):
        target = self.root / "AGENTS.md"
        target.mkdir()
        for command in ("bind", "unbind"):
            with self.subTest(command=command):
                code, _, err = self.run_cli(command, "claude")
                self.assertNotEqual(code, 0)
                self.assertTrue(err)
                self.assertEqual(list(target.iterdir()), [])

    def test_unbind_removes_only_requested_harness_and_preserves_user_text(self):
        path = self.root / "AGENTS.md"
        (self.root / ".aiops").mkdir()
        approval_history = self.root / ".aiops" / "history"
        approval_history.write_bytes(b"approval history\n")
        path.write_text("User start\n")
        self.assertEqual(self.run_cli("bind", "claude")[0], 0)
        self.assertEqual(self.run_cli("bind", "codex")[0], 0)
        path.write_text(path.read_text() + "User tail\n")
        self.assertEqual(self.run_cli("unbind", "claude")[0], 0)
        text = path.read_text()
        self.assertIn("User start\n", text)
        self.assertIn("User tail\n", text)
        self.assertNotIn("### Harness: claude", text)
        self.assertIn("### Harness: codex", text)
        self.assertEqual(approval_history.read_bytes(), b"approval history\n")

    def test_unbind_preserves_other_co_bound_harness_sections(self):
        self.assertEqual(self.run_cli("bind", "claude")[0], 0)
        self.assertEqual(self.run_cli("bind", "opencode")[0], 0)
        self.assertEqual(self.run_cli("unbind", "opencode")[0], 0)
        text = (self.root / "AGENTS.md").read_text()
        self.assertIn("### Harness: claude", text)
        self.assertNotIn("### Harness: opencode", text)

    def test_unbind_removes_wrapper_and_only_deletes_empty_file(self):
        path = self.root / "AGENTS.md"
        self.assertEqual(self.run_cli("bind", "codex")[0], 0)
        self.assertEqual(self.run_cli("unbind", "codex")[0], 0)
        self.assertFalse(path.exists())
        path.write_text("User text\n")
        self.assertEqual(self.run_cli("bind", "codex")[0], 0)
        self.assertEqual(self.run_cli("unbind", "codex")[0], 0)
        self.assertEqual(path.read_text(), "User text\n")

    def test_unbind_missing_or_unbound_harness_is_exit_zero_noop(self):
        path = self.root / "AGENTS.md"
        self.assertEqual(self.run_cli("unbind", "codex")[0], 0)
        path.write_bytes(b"User content\n")
        before = path.read_bytes()
        self.assertEqual(self.run_cli("unbind", "codex")[0], 0)
        self.assertEqual(path.read_bytes(), before)

    def test_unbind_malformed_markers_fails_without_modifying_file(self):
        path = self.root / "AGENTS.md"
        original = b"<!-- zouj-ai-sdlc:begin v1 -->\ninvalid\n"
        path.write_bytes(original)
        code, _, err = self.run_cli("unbind", "claude")
        self.assertNotEqual(code, 0)
        self.assertTrue(err)
        self.assertEqual(path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()


class GeminiPointer(unittest.TestCase):
    """0038 S5 (spec R-3): the GEMINI.md guidance region says that the shared .agents/ skills' `AGENTS.md` means
    `GEMINI.md` for Gemini CLI; the other harnesses' sections don't carry it."""

    POINTER = "For Gemini CLI, that file is this one, `GEMINI.md`."

    def test_region_names_agents_md(self):
        from sdlc_engine import bindings

        _profile, section = bindings._profile_section("gemini")
        self.assertIn(".agents/skills/sdlc-*/", section)
        self.assertIn("`AGENTS.md`", section)
        self.assertIn(self.POINTER, section)
        self.assertLess(section.index(self.POINTER), section.index("Enforcement is advisory only."))

    def test_agents_template_unchanged(self):
        from sdlc_engine import bindings

        for harness in ("claude", "codex", "opencode"):
            with self.subTest(harness):
                _profile, section = bindings._profile_section(harness)
                self.assertNotIn("GEMINI.md", section)
                self.assertNotIn(".agents/skills/", section)
