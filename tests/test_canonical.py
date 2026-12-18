"""0036: canonical, harness-neutral skills and agent role contracts (`lib/sdlc_engine/canonical.py`)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

SKILL = """---
id: {id}
description: Drafts the thing. Use when asked.
arguments: <need in plain words | #issue | alert:<metric>>
---

# The {id} skill

1. Read {{{{sdlc:args}}}}, then run {{{{sdlc:command:{other}}}}}.
2. Never interpolate `${{{{ github.event.* }}}}` in `run:` (GitHub's syntax, not a placeholder).
3. Produce a mock-up (e.g. with Claude Design).
"""


class Tree:
    """A temporary repository root holding canonical sources."""

    def __init__(self, case):
        self._tmp = tempfile.TemporaryDirectory()
        case.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()

    def skill(self, sid, text=None, other="other", folder=None):
        p = self.root / "canonical" / "skills" / (folder or sid) / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if text is not None else SKILL.format(id=sid, other=other))
        return p

    def mapping(self, data):
        p = self.root / "canonical" / "harnesses" / "claude-code.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data))
        return p


def problems(root):
    from sdlc_engine import canonical

    return canonical.validate(root)


class SkillValidation(unittest.TestCase):
    def setUp(self):
        self.t = Tree(self)
        self.t.skill("other")

    def assertOneProblem(self, needle, line=None, path=None):
        found = problems(self.t.root)
        self.assertEqual(len(found), 1, [str(p) for p in found])
        text = str(found[0])
        self.assertIn(needle, text)
        self.assertIn("Procedure:", text)
        if line is not None:
            self.assertEqual(found[0].line, line, text)
        if path is not None:
            self.assertEqual(found[0].path, path, text)
        return found[0]

    def test_valid_skill_loads_verbatim(self):
        from sdlc_engine import canonical

        self.t.skill("intent")
        self.assertEqual(problems(self.t.root), [])
        skills = {s.id: s for s in canonical.load_skills(self.t.root)}
        self.assertEqual(sorted(skills), ["intent", "other"])
        self.assertEqual(skills["intent"].front["arguments"], "<need in plain words | #issue | alert:<metric>>")
        self.assertEqual(list(skills["intent"].front), ["id", "description", "arguments"])
        self.assertTrue(skills["intent"].body.startswith("\n# The intent skill"))

    def test_forbidden_tokens_named_with_line(self):
        tokens = [
            "$ARGUMENTS",
            "/zouj-ai-sdlc:review",
            "${CLAUDE_PLUGIN_ROOT}/templates/docs/adr.md",
            "CLAUDE_PROJECT_DIR",
            "CLAUDE.md",
            ".claude/settings.json",
            "AskUserQuestion",
            "TodoWrite",
            "WebFetch",
            "WebSearch",
            "NotebookEdit",
            "Claude Code",
            "a fresh subagent",
            "Edit and Write",
        ]
        for token in tokens:
            with self.subTest(token):
                text = SKILL.format(id="intent", other="other") + f"4. Then use {token} here.\n"
                path = self.t.skill("intent", text)
                p = self.assertOneProblem("forbidden harness token", line=text.count("\n"), path=path)
                self.assertIn(token.split()[-1] if token.startswith("a fresh") else token.split("/templates")[0], str(p))

    def test_front_matter_and_placeholders(self):
        cases = {
            "unknown front-matter key `argument-hint`": SKILL.format(id="intent", other="other").replace(
                "arguments:", "argument-hint:"),
            "missing front-matter key `description`": SKILL.format(id="intent", other="other").replace(
                "description: Drafts the thing. Use when asked.\n", ""),
            "`invocation` must be": SKILL.format(id="intent", other="other").replace(
                "arguments:", "invocation: sometimes\narguments:"),
            "unknown placeholder `{{sdlc:nope}}`": SKILL.format(id="intent", other="other") + "{{sdlc:nope}}\n",
            "takes no argument": SKILL.format(id="intent", other="other") + "{{sdlc:args:x}}\n",
            "needs an argument": SKILL.format(id="intent", other="other") + "{{sdlc:command}}\n",
            "names no known skill": SKILL.format(id="intent", other="missing"),
            "malformed placeholder": SKILL.format(id="intent", other="other") + "{{sdlc:args\n",
        }
        for needle, text in cases.items():
            with self.subTest(needle):
                self.t.skill("intent", text)
                self.assertOneProblem(needle)

    def test_ids(self):
        cases = {
            "differs from its folder `intent`": dict(sid="other2", folder="intent"),
            "must not start with `sdlc-`": dict(sid="sdlc-x"),
            "kebab-case": dict(sid="Bad_Id"),
        }
        for needle, kw in cases.items():
            with self.subTest(needle):
                path = self.t.skill(**kw)
                self.assertOneProblem(needle, path=path)
                path.unlink()
                path.parent.rmdir()

    def test_adapter_skills_and_invocation(self):
        """A command may name a skill the harness mapping keeps adapter-side (`setup`); `invocation` takes `user` or
        `model`."""
        self.t.mapping({"adapter_skills": ["setup"]})
        self.t.skill("intent", SKILL.format(id="intent", other="setup").replace(
            "arguments:", "invocation: user\narguments:"))
        self.assertEqual(problems(self.t.root), [])

    def test_no_canonical_tree(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(problems(Path(d)), [])


if __name__ == "__main__":
    unittest.main()
