"""Binding file parser and CLI safety contracts for intent 0033."""

import unittest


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


if __name__ == "__main__":
    unittest.main()
