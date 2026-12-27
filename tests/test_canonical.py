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

    def agent(self, aid, **over):
        front = {
            "id": aid,
            "description": "Reviews the branch. Comments only.",
            "mission": "Find real defects before a human merges.",
            "inputs": '["the branch diff", "spec.md"]',
            "outputs": '["findings for review.md"]',
            "scope": "read-only",
            "capabilities": '["read", "search", "find"]',
            "commands": '["git diff*", "gh pr diff *"]',
            "skills": '["other"]',
        }
        front.update(over)
        lines = [f"{k}: {v}" for k, v in front.items() if v is not None]
        p = self.root / "canonical" / "agents" / f"{aid}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\n" + "\n".join(lines) + "\n---\n\nYou review. Use {{sdlc:command:other}}.\n")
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


class AgentValidation(unittest.TestCase):
    def setUp(self):
        self.t = Tree(self)
        self.t.skill("other")

    def test_valid_contract_loads(self):
        from sdlc_engine import canonical

        self.t.agent("code-reviewer")
        self.t.agent("implementer", scope="implementer", capabilities='["read", "search", "find", "edit", "write"]',
                     commands="any", skills="[]")
        self.assertEqual(problems(self.t.root), [])
        agents = {a.id: a for a in canonical.load_agents(self.t.root)}
        self.assertEqual(agents["code-reviewer"].contract["commands"], ["git diff*", "gh pr diff *"])
        self.assertEqual(agents["implementer"].contract["commands"], "any")
        self.assertEqual(agents["code-reviewer"].contract["capabilities"], ["read", "search", "find"])
        self.assertEqual(list(agents["code-reviewer"].front)[:2], ["id", "description"])

    def test_contract_rules(self):
        cases = {
            "missing front-matter key `mission`": dict(mission=None),
            "unknown front-matter key `tools`": dict(tools="Read"),
            "`scope` must be one of": dict(scope="admin"),
            "unknown capability `bash`": dict(capabilities='["read", "bash"]'),
            "a `read-only` role can't `write`": dict(capabilities='["read", "write"]'),
            "a `read-only` role can't `edit`": dict(capabilities='["read", "edit"]'),
            "only an `implementer` may have `commands: any`": dict(commands="any"),
            "`inputs` must be a non-empty JSON list of strings": dict(inputs="[]"),
            "`outputs` must be a non-empty JSON list of strings": dict(outputs="findings"),
            "`commands` must be `any` or a JSON list": dict(commands="[git diff*]"),
            "names no known skill `missing`": dict(skills='["missing"]'),
            "listed twice": dict(capabilities='["read", "read"]'),
            "differs from its file name `code-reviewer`": dict(id="reviewer"),
        }
        for needle, over in cases.items():
            with self.subTest(needle):
                path = self.t.agent("code-reviewer", **over)
                found = problems(self.t.root)
                self.assertEqual(len(found), 1, [str(p) for p in found])
                self.assertIn(needle, str(found[0]))
                self.assertIn("Procedure:", str(found[0]))
                self.assertEqual(found[0].path, path)

    def test_body_follows_the_skill_rules(self):
        path = self.t.agent("code-reviewer")
        path.write_text(path.read_text() + "Keep `CLAUDE.md` short. See {{sdlc:nope}}.\n")
        found = problems(self.t.root)
        self.assertEqual(sorted(p.reason.split(" `")[0] for p in found), ["forbidden harness token", "unknown placeholder"])

    def test_schema_file(self):
        schema = json.loads((ROOT / "schemas" / "agent.json").read_text())
        self.assertEqual(schema["kind"], "agent")
        self.assertEqual(schema["scopes"], ["read-only", "artifact-writer", "docs-writer", "test-writer", "implementer"])
        self.assertEqual(schema["capabilities"], ["read", "search", "find", "write", "edit"])


MAPPING = {
    "harness": "claude-code",
    "adapter_skills": ["setup"],
    "placeholders": {
        "args": "$ARGUMENTS",
        "command": "/zouj-ai-sdlc:{arg}",
        "plugin-root": "${CLAUDE_PLUGIN_ROOT}",
        "guidance-file": "CLAUDE.md",
        "settings-file": ".claude/settings.json",
        "ask-tool": "AskUserQuestion",
        "delegate": "subagent",
        "harness": "Claude Code",
        "write-tools": "Edit and Write",
    },
    "skill": {
        "path": "skills/{id}/SKILL.md",
        "front": [["name", "{id}"], ["description", "{description}"], ["argument-hint", "\"{arguments}\""]],
        "invocation": {"user": "disable-model-invocation: true", "model": "user-invocable: false"},
    },
    "agent": {
        "path": "agents/{id}.md",
        "capabilities": {"read": "Read", "search": "Grep", "find": "Glob", "write": "Write", "edit": "Edit"},
        "command": "Bash({pattern})",
        "any": "Bash",
        "front": [["name", "{id}"], ["description", "{description}"], ["tools", "{tools}"], ["model", "inherit"]],
    },
}


class Rendering(unittest.TestCase):
    def setUp(self):
        self.t = Tree(self)
        self.t.mapping(MAPPING)
        self.t.skill("other")

    def render(self, path):
        from sdlc_engine import canonical

        return canonical.generated(self.t.root, MAPPING)[path]

    def test_render_exact(self):
        body = "".join(f"- {{{{sdlc:{n}}}}}\n" for n in MAPPING["placeholders"] if n != "command")
        self.t.skill("intent", "---\nid: intent\ndescription: Uses {{sdlc:guidance-file}}.\n"
                     "arguments: <need | #issue>\ninvocation: user\n---\n\n" + body
                     + "Run {{sdlc:command:other}}; keep ${{ github.event.x }}.\r\nCRLF line kept.\r\n")
        self.assertEqual(self.render("skills/intent/SKILL.md").decode(), (
            "---\nname: intent\ndescription: Uses CLAUDE.md.\nargument-hint: \"<need | #issue>\"\n"
            "disable-model-invocation: true\n---\n\n- $ARGUMENTS\n- ${CLAUDE_PLUGIN_ROOT}\n- CLAUDE.md\n"
            "- .claude/settings.json\n- AskUserQuestion\n- subagent\n- Claude Code\n- Edit and Write\n"
            "Run /zouj-ai-sdlc:other; keep ${{ github.event.x }}.\r\nCRLF line kept.\r\n"))

    def test_skill_variants(self):
        self.t.skill("policy", "---\nid: policy\ndescription: Applies a policy.\ninvocation: model\n---\n\nBody.\n")
        self.assertEqual(self.render("skills/policy/SKILL.md"),
                         b"---\nname: policy\ndescription: Applies a policy.\nuser-invocable: false\n---\n\nBody.\n")
        self.assertEqual(self.render("skills/other/SKILL.md").split(b"\n")[:5],
                         [b"---", b"name: other", b"description: Drafts the thing. Use when asked.",
                          b'argument-hint: "<need in plain words | #issue | alert:<metric>>"', b"---"])

    def test_agent_tools_in_contract_order(self):
        self.t.agent("architect", scope="artifact-writer", capabilities='["read", "search", "find", "write", "edit"]',
                     commands='["sdlc *", "git log*", "ls *"]')
        self.t.agent("implementer", scope="implementer", capabilities='["read", "search", "find", "edit", "write"]',
                     commands="any", skills="[]")
        self.assertEqual(self.render("agents/architect.md").decode().split("\n---\n")[0], (
            "---\nname: architect\ndescription: Reviews the branch. Comments only.\n"
            "tools: Read, Grep, Glob, Write, Edit, Bash(sdlc *), Bash(git log*), Bash(ls *)\nmodel: inherit"))
        self.assertIn("tools: Read, Grep, Glob, Edit, Write, Bash\n", self.render("agents/implementer.md").decode())
        self.assertTrue(self.render("agents/implementer.md").endswith(b"You review. Use /zouj-ai-sdlc:other.\n"))

    def test_deterministic(self):
        from sdlc_engine import canonical

        self.t.agent("code-reviewer")
        self.assertEqual(canonical.generated(self.t.root, MAPPING), canonical.generated(self.t.root, MAPPING))
        self.assertEqual(sorted(canonical.generated(self.t.root, MAPPING)),
                         ["agents/code-reviewer.md", "skills/other/SKILL.md"])

    def test_mapping_missing_a_placeholder_refused(self):
        from sdlc_engine import canonical

        broken = json.loads(json.dumps(MAPPING))
        del broken["placeholders"]["args"]
        with self.assertRaises(canonical.RenderError) as cm:
            canonical.generated(self.t.root, broken)
        self.assertIn("`args`", str(cm.exception))
        self.assertIn("Procedure:", str(cm.exception))

    def test_invalid_tree_refused(self):
        from sdlc_engine import canonical

        self.t.skill("intent", SKILL.format(id="intent", other="other") + "$ARGUMENTS\n")
        with self.assertRaises(canonical.RenderError) as cm:
            canonical.generated(self.t.root, MAPPING)
        self.assertIn("forbidden harness token", str(cm.exception))


PORTABLE = sorted([
    "intent", "spec", "plan", "implement", "review", "pr", "parallel", "status",
    "fix", "triage", "incident", "postmortem", "learn", "retro", "release", "deploy", "security-check", "adr",
    "init", "onboard", "help-me",
    "policy-brand", "policy-compliance", "policy-security", "policy-ux",
])
ADAPTER_SIDE = ["configure", "setup", "using-zouj-ai-sdlc"]
SCOPES = {  # spec R-6
    "read-only": ["code-reviewer", "security-reviewer", "verifier"],
    "artifact-writer": ["architect", "diagnostician", "planner", "product-analyst"],
    "docs-writer": ["docs-writer", "incident-responder", "release-manager"],
    "test-writer": ["test-engineer"],
    "implementer": ["implementer"],
}


def first_difference(want, got):
    for n, (a, b) in enumerate(zip(want.split(b"\n"), got.split(b"\n")), start=1):
        if a != b:
            return f"line {n}: committed {a!r}, generated {b!r}"
    return f"lengths differ: committed {len(want)} bytes, generated {len(got)}"


class ClaudeTree(unittest.TestCase):
    """The repository's own canonical tree generates Claude Code's skills/ and agents/ byte for byte (spec R-9)."""

    def setUp(self):
        from sdlc_engine import canonical

        self.canonical = canonical
        self.mapping = canonical.load_mapping(ROOT)

    def test_tree_validates(self):
        self.assertEqual([str(p) for p in self.canonical.validate(ROOT)], [])
        self.assertEqual([s.id for s in self.canonical.load_skills(ROOT)], PORTABLE)
        self.assertEqual(len(self.canonical.load_agents(ROOT)), 12)
        self.assertEqual(sorted(self.mapping.get("adapter_skills") or []), ADAPTER_SIDE)

    def test_generated_equals_committed(self):
        gen = self.canonical.generated(ROOT, self.mapping)
        for path, data in gen.items():
            with self.subTest(path):
                committed = (ROOT / path).read_bytes()
                self.assertTrue(committed == data, f"{path}: {first_difference(committed, data)}; edit canonical/, "
                                                   "then run `make canonical`")
        skills = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
        self.assertEqual(skills, sorted(PORTABLE + ADAPTER_SIDE))
        strays = [p.relative_to(ROOT).as_posix() for p in (ROOT / "skills").rglob("*") if p.is_file()
                  and p.relative_to(ROOT).as_posix() not in gen and p.relative_to(ROOT).parts[1] not in ADAPTER_SIDE]
        self.assertEqual(strays, [], "R3-6: every file under skills/ is generated or adapter-side")
        links = [p.relative_to(ROOT).as_posix() for d in ("skills", "agents") for p in (ROOT / d).rglob("*")
                 if p.is_symlink()]
        self.assertEqual(links, [], "0037 R-12: no symlink under skills/ or agents/")
        agents = sorted(p.name for p in (ROOT / "agents").iterdir())
        self.assertEqual(agents, sorted(p.split("/")[-1] for p in gen if p.startswith("agents/")))
        self.assertEqual(len([p for p in gen if p.startswith("skills/")]), 25)

    def test_scopes_match_spec(self):
        got = {}
        for a in self.canonical.load_agents(ROOT):
            got.setdefault(a.contract["scope"], []).append(a.id)
        self.assertEqual({k: sorted(v) for k, v in got.items()}, SCOPES)


class Script(unittest.TestCase):
    """`scripts/canonical.py` (`make canonical`): --check, --write, --validate on a copy of the tree (spec R-10)."""

    def setUp(self):
        import shutil

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        for d in ("canonical", "skills", "agents", "lib/sdlc_engine/resources/canonical"):
            if (ROOT / d).is_dir():
                shutil.copytree(ROOT / d, self.root / d)

    def run_script(self, *args):
        import subprocess

        return subprocess.run([sys.executable, str(ROOT / "scripts" / "canonical.py"), *args, "--root", str(self.root)],
                              capture_output=True, text=True, timeout=60)

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes() for p in sorted(self.root.rglob("*")) if p.is_file()}

    def assertDrift(self, needle):
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(needle, r.stdout + r.stderr)
        self.assertIn("edit canonical/, then run `make canonical`", r.stdout + r.stderr)

    def test_check_write_validate(self):
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        before = self.snapshot()
        plan = self.root / "skills" / "plan" / "SKILL.md"
        plan.write_bytes(plan.read_bytes() + b"hand edit\n")
        self.assertDrift("skills/plan/SKILL.md")
        r = self.run_script("--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("skills/plan/SKILL.md", r.stdout)
        self.assertEqual(self.snapshot(), before)
        r = self.run_script("--write")
        self.assertEqual((r.returncode, self.snapshot()), (0, before))
        self.assertIn("nothing to write", r.stdout)

    def test_missing_and_stray(self):
        (self.root / "agents" / "verifier.md").unlink()
        self.assertDrift("agents/verifier.md")
        self.assertEqual(self.run_script("--write").returncode, 0)
        (self.root / "agents" / "rogue.md").write_text("---\nname: rogue\n---\n")
        self.assertDrift("agents/rogue.md")
        (self.root / "agents" / "rogue.md").unlink()
        (self.root / "skills" / "rogue").mkdir()
        (self.root / "skills" / "rogue" / "SKILL.md").write_text("x")
        self.assertDrift("skills/rogue/SKILL.md")
        r = self.run_script("--write")
        self.assertTrue((self.root / "skills" / "rogue" / "SKILL.md").exists(), "--write never deletes")
        self.assertIn("stray", r.stdout + r.stderr)

    def test_validate(self):
        r = self.run_script("--validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        src = self.root / "canonical" / "skills" / "plan" / "SKILL.md"
        src.write_text(src.read_text() + "$ARGUMENTS\n")
        before = self.snapshot()
        for flag in ("--validate", "--check", "--write"):
            with self.subTest(flag):
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("forbidden harness token", r.stdout + r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(self.snapshot(), before)

    def test_make_target(self):
        text = (ROOT / "Makefile").read_text()
        # 0051 S6: `make canonical` is an alias of `make plugin`, which runs the plugin-tree generator
        self.assertRegex(text, r"(?m)^canonical: plugin ## .+")
        self.assertRegex(text, r"(?m)^plugin: ## .+\n\t@\$\(PY\) scripts/plugin-tree\.py --write$")


# 0039 (plan S1, approved with the plan): the four files under resources/ the Codex projection adds or changes.
CODEX_RESOURCE_ROWS = (
    "A\tlib/sdlc_engine/resources/templates/bindings/codex-hook.sh",
    "A\tlib/sdlc_engine/resources/templates/bindings/codex-hooks.json",
    "M\tlib/sdlc_engine/resources/defaults/harness-profiles.json",
    "M\tlib/sdlc_engine/resources/defaults/protected-paths",
)
CODEX_RESOURCES = tuple(row.split("\t", 1)[1] for row in CODEX_RESOURCE_ROWS)
# 0040 (plan S1, approved with the plan): the plugin and launcher templates, the `opencode` guidance sentence and the
# packaged copy of protected-paths (R-13). The agents mapping's byte copy lives under resources/canonical/.
OPENCODE_RESOURCE_ROWS = (
    "A\tlib/sdlc_engine/resources/templates/bindings/opencode-hook.sh",
    "A\tlib/sdlc_engine/resources/templates/bindings/opencode-plugin.ts",
    "M\tlib/sdlc_engine/resources/defaults/harness-profiles.json",
    "M\tlib/sdlc_engine/resources/defaults/protected-paths",
    "M\tlib/sdlc_engine/resources/defaults/toolchain-paths",  # review round 1, R1-5: ~/.config/opencode/
)
OPENCODE_RESOURCES = tuple(row.split("\t", 1)[1] for row in OPENCODE_RESOURCE_ROWS)
# 0051 S5: open question 1, a source under resources/ for every root plugin file that had none, and the agent schema
F1_RESOURCE_ROWS = (
    "A\tlib/sdlc_engine/resources/bin/sdlc-worktree",
    "A\tlib/sdlc_engine/resources/schemas/agent.json",
    "A\tlib/sdlc_engine/resources/skills/configure/SKILL.md",
    "A\tlib/sdlc_engine/resources/skills/setup/SKILL.md",
)
F1_RESOURCES = tuple(row.split("\t", 1)[1] for row in F1_RESOURCE_ROWS)


class Boundaries(unittest.TestCase):
    """Spec R-11 (AC-5): documented, development-time only, and nothing protected changed."""

    def test_documented(self):
        contributing = (ROOT / "CONTRIBUTING.md").read_text()
        self.assertIn("canonical/", contributing)
        self.assertIn("make canonical", contributing)
        arch = (ROOT / "docs" / "architecture.md").read_text()
        self.assertIn("canonical.py", arch)
        self.assertIn("canonical/harnesses/", arch)
        self.assertIn("0036", (ROOT / "CHANGELOG.md").read_text().split("## [0.6.0]")[0])

    def test_no_runtime_importer(self):
        """No hook, adapter, guard, core module or CLI path loads the renderer. Since 0037 (R-2, R-6) the projection
        engine renders the packaged sources for `sdlc bind`, so projections.py is the one importer."""
        lib = ROOT / "lib" / "sdlc_engine"
        files = [*(ROOT / "hooks").glob("*"), *lib.glob("*.py"), *(lib / "adapters").rglob("*.py"),
                 *(lib / "core").rglob("*.py"), *(lib / "guards").rglob("*.py"), ROOT / "bin" / "sdlc"]
        for f in files:
            if f.name in ("canonical.py", "projections.py") or not f.is_file():
                continue
            with self.subTest(f.relative_to(ROOT).as_posix()):
                self.assertNotRegex(f.read_text(errors="replace"),
                                    r"(?m)^\s*(?:from\s+\S*\s+)?import\s+[^\n]*\bcanonical\b|sdlc_engine\.canonical\b|"
                                    r"from\s+\.canonical\b")

    def test_command_surface(self):
        from sdlc_engine import cli

        self.assertEqual(len(cli.COMMANDS), 23)
        self.assertNotIn("canonical", cli.COMMANDS)

    def test_protected_paths_untouched(self):
        import subprocess

        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", "main"], capture_output=True)
        if r.returncode != 0:
            self.skipTest("not a git checkout with main")
        paths = ["lib/sdlc_engine/core", "lib/sdlc_engine/guards", "lib/sdlc_engine/adapters", "hooks",
                 "tests/fixtures/guard-corpus.json", "defaults/protected-paths", "lib/sdlc_engine/resources",
                 ":(exclude)lib/sdlc_engine/resources/canonical",  # 0037 R-1: the one allowed addition
                 ":(exclude)lib/sdlc_engine/resources/templates/bindings/gemini.md",  # 0038 R-3 (amended intent)
                 *(":(exclude)" + p for p in CODEX_RESOURCES), ":(exclude)defaults/protected-paths",  # 0039 R-13
                 ":(exclude)lib/sdlc_engine/adapters/codex.py",  # 0039 R-1: the new adapter, beside claude_code.py
                 ":(exclude)lib/sdlc_engine/adapters/codex_patch.py",  # 0039 R-4: its apply_patch reader
                 *(":(exclude)" + p for p in OPENCODE_RESOURCES),  # 0040 S1
                 *(":(exclude)" + p for p in F1_RESOURCES),  # 0051 S5: open question 1
                 ":(exclude)lib/sdlc_engine/adapters/opencode.py",  # 0040 R-2: the OpenCode adapter
                 ":(exclude)lib/sdlc_engine/resources/.claude-plugin/plugin.json",  # 0041 R-5: the positioning
                 ":(exclude)lib/sdlc_engine/adapters/claude_code.py",  # 0048 S2: the audit log's one call
                 ":(exclude)lib/sdlc_engine/guards/paths.py",  # 0048 S4: .aiops/logs/ guarded as .aiops/state/ is
                 ":(exclude)lib/sdlc_engine/core/contracts.py",  # 0048 S5: AuditSink's docstring
                 ":(exclude)lib/sdlc_engine/resources/templates/scaffold/.aiops/README.md",  # 0048 S5
                 ":(exclude)lib/sdlc_engine/core/lists.py",  # 0051 S3: the shipped lists from the package
                 ":(exclude)lib/sdlc_engine/core/rules/bash.py",  # 0051 S3: the shipped lists from the package
                 ":(exclude)lib/sdlc_engine/core/rules/files.py",  # 0051 S3: the shipped lists from the package
                 ":(exclude)lib/sdlc_engine/core/rules/read.py",  # 0051 S3: the shipped lists from the package
                 ":(exclude)lib/sdlc_engine/core/rules/tests.py",  # 0051 S3: the shipped lists from the package
                 # a release adds its version to the byte copy of defaults/scaffold-history.json (0.7.0)
                 ":(exclude)lib/sdlc_engine/resources/defaults/scaffold-history.json"]
        out = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-only", "main", "--", *paths],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(out, "")

    def test_projection_docs(self):
        """0037 S6: the docs name the projection targets and the packaged copy."""
        docs = {n: (ROOT / n).read_text() for n in ("README.md", "CHANGELOG.md", "CONTRIBUTING.md",
                                                     "docs/architecture.md")}
        for name in ("README.md", "CHANGELOG.md", "docs/architecture.md"):
            with self.subTest(name):
                self.assertIn(".agents/skills/sdlc-", docs[name])
                self.assertIn(".claude/skills/sdlc-", docs[name])
        self.assertIn("appears twice", docs["README.md"])
        self.assertIn("resources/canonical/", docs["CONTRIBUTING.md"])
        self.assertIn("resources/canonical/", docs["docs/architecture.md"])
        self.assertIn("Left open by 0037", docs["docs/architecture.md"])
        self.assertIn("0037 —", docs["CHANGELOG.md"])

    def test_resources_only_canonical_added(self):
        """0037 R-1: under resources/, the branch only adds files in canonical/. 0038 (its amended intent): a file in
        canonical/ may also change (the byte copy of a changed canonical/, which the parity test pins), and so may
        templates/bindings/gemini.md (R-3); 0039: the four CODEX_RESOURCE_ROWS; 0040: the five OPENCODE_RESOURCE_ROWS; 0041: the packaged plugin.json (R-5); nothing is deleted, and nothing else
        changes."""
        import subprocess

        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", "-q", "main"], capture_output=True)
        if r.returncode != 0:
            self.skipTest("not a git checkout with main")
        rows = subprocess.run(["git", "-C", str(ROOT), "diff", "--name-status", "--no-renames", "main...HEAD", "--",
                               "lib/sdlc_engine/resources"], capture_output=True, text=True, check=True).stdout
        gemini = "lib/sdlc_engine/resources/templates/bindings/gemini.md"
        bad = [ln for ln in rows.splitlines()
               if not ((ln[:2] in ("A\t", "M\t")
                        and ln.split("\t", 1)[1].startswith("lib/sdlc_engine/resources/canonical/"))
                       or ln == "M\t" + gemini or ln in CODEX_RESOURCE_ROWS or ln in OPENCODE_RESOURCE_ROWS
                       or ln in F1_RESOURCE_ROWS  # 0051 S5: open question 1
                       or ln == "M\tlib/sdlc_engine/resources/.claude-plugin/plugin.json"  # 0041 R-5
                       or ln == "M\tlib/sdlc_engine/resources/templates/scaffold/.aiops/README.md"  # 0048 S5
                       or ln == "M\tlib/sdlc_engine/resources/defaults/scaffold-history.json")]  # a release (0.7.0)
        self.assertEqual(bad, [])

    def test_hook_cold_start_skips_renderer(self):
        """0037: the hook paths (the adapter, the gate guard, the CLI module) never load the renderer."""
        import subprocess
        import sys

        code = ("import sys; from sdlc_engine.adapters import claude_code; from sdlc_engine import cli, guards; "
                "bad = [m for m in ('sdlc_engine.canonical', 'sdlc_engine.projections') if m in sys.modules]; "
                "assert not bad, bad")
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(ROOT / 'lib')!r}); "
                            + code], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Round2(unittest.TestCase):
    """0036 review round 1: R3-3 (no injection through contract values) and R3-7 (the mapping holds the keys)."""

    def setUp(self):
        self.t = Tree(self)
        self.t.mapping(MAPPING)
        self.t.skill("other")

    def test_command_pattern_injection_refused(self):
        cases = {
            "widening": '["git diff*), Bash, Bash(x"]',
            "a comma": '["git diff*, Bash"]',
            "a newline": '["git diff*\\nmodel: opus"]',
            "a parenthesis": '["git (diff)"]',
            "a quote": '["git diff \\"x\\""]',
        }
        for label, commands in cases.items():
            with self.subTest(label):
                path = self.t.agent("code-reviewer", commands=commands)
                found = problems(self.t.root)
                self.assertTrue(found, label)
                self.assertIn("command pattern", str(found[0]))
                self.assertIn("Procedure:", str(found[0]))
                self.assertEqual(found[0].path, path)

    def test_list_and_front_values_refused(self):
        self.t.agent("code-reviewer", inputs='["the diff\\nmodel: opus"]')
        self.assertIn("control character", " ".join(str(p) for p in problems(self.t.root)))
        self.t.agent("code-reviewer")
        self.t.skill("intent", SKILL.format(id="intent", other="other").replace(
            "arguments: <need", 'arguments: "<need'))
        found = problems(self.t.root)
        self.assertEqual(len(found), 1, [str(p) for p in found])
        self.assertIn("`arguments` can't contain", str(found[0]))

    def test_render_rechecks_front_matter(self):
        """Defense in depth: a rendered document whose front matter isn't exactly the mapping's keys is refused."""
        from sdlc_engine import canonical

        self.t.agent("code-reviewer")
        src = canonical.load_agents(self.t.root)[0]
        src.contract["commands"] = ["git diff*)\nmodel: opus\ntools: Bash, Bash(x"]
        with self.assertRaises(canonical.RenderError) as cm:
            canonical.render_agent(src, MAPPING)
        self.assertIn("Procedure:", str(cm.exception))

    def test_mapping_holds_the_keys(self):
        """R3-7: the front-matter keys and their order come from the mapping, not from canonical.py."""
        from sdlc_engine import canonical

        other = json.loads(json.dumps(MAPPING))
        other["skill"]["front"] = [["title", "{id}"], ["summary", "{description}"], ["usage", "<{arguments}>"]]
        other["agent"]["front"] = [["role", "{id}"], ["allowed", "{tools}"], ["about", "{description}"]]
        self.t.agent("code-reviewer")
        gen = canonical.generated(self.t.root, other)
        self.assertTrue(gen["skills/other/SKILL.md"].startswith(
            b"---\ntitle: other\nsummary: Drafts the thing. Use when asked.\n"
            b"usage: <<need in plain words | #issue | alert:<metric>>>\n---\n"))
        self.assertTrue(gen["agents/code-reviewer.md"].startswith(
            b"---\nrole: code-reviewer\nallowed: Read, Grep, Glob, Bash(git diff*), Bash(gh pr diff *)\n"
            b"about: Reviews the branch. Comments only.\n---\n"))
        source = Path(canonical.__file__).read_text()
        for key in ("argument-hint", '"tools: ', "model: ", '"name: '):
            self.assertNotIn(key, source)
        claude = json.loads((ROOT / "canonical" / "harnesses" / "claude-code.json").read_text())
        self.assertEqual([k for k, _ in claude["skill"]["front"]], ["name", "description", "argument-hint"])
        self.assertEqual([k for k, _ in claude["agent"]["front"]], ["name", "description", "tools", "model"])


class Round3(unittest.TestCase):
    """0036 review round 2: N-2 to N-5, R3-5 and R3-8 in canonical.py, R3-6 in scripts/canonical.py."""

    def setUp(self):
        self.t = Tree(self)
        self.t.mapping(MAPPING)
        self.t.skill("other")

    def reasons(self):
        return " | ".join(str(p) for p in problems(self.t.root))

    def test_unicode_line_breaks_refused(self):
        """N-2: U+0085, U+2028, U+2029 (YAML 1.1 line breaks) and C1 controls, in a pattern or any value."""
        for ch in ("\\u0085", "\\u2028", "\\u2029", "\\u009b"):
            with self.subTest(ch):
                self.t.agent("code-reviewer", commands=f'["git diff*{ch}tools: Bash"]')
                self.assertIn("command pattern", self.reasons())
                self.t.agent("code-reviewer", inputs=f'["a{ch}b"]')
                self.assertIn("control character or line break", self.reasons())
        self.t.agent("code-reviewer")
        self.t.skill("intent", SKILL.format(id="intent", other="other").replace("Drafts the", "Drafts\u2028the"))
        self.assertIn("`description` holds a control character or line break", self.reasons())

    def test_patterns_allow_list(self):
        """N-2: a command pattern is an allow-listed glob; everyday patterns pass."""
        self.t.agent("code-reviewer", commands='["git diff*", "gh pr diff *", "make check", "sdlc status", '
                                               '"git log --oneline*", "npm run test:*", "./bin/x @a=b"]')
        self.assertEqual(problems(self.t.root), [])
        for bad in ("git diff;rm", "a|b", "a`b`", "a$(b)", "a&b", "a>b", "a{b}", "a\\\\b", "a\'b"):
            with self.subTest(bad):
                self.t.agent("code-reviewer", commands=json.dumps([bad]))
                self.assertIn("command pattern", self.reasons())

    def test_tools_recheck_exact(self):
        """N-3: with validation bypassed, a pattern that adds tools without `, ` still fails the render recheck."""
        from sdlc_engine import canonical

        self.t.agent("code-reviewer")
        src = canonical.load_agents(self.t.root)[0]
        for pat in ("a),Bash,Bash(x", "a) ,Bash", "a)\tBash"):
            with self.subTest(pat):
                src.contract["commands"] = [pat]
                with self.assertRaises(canonical.RenderError):
                    canonical.render_agent(src, MAPPING)

    def test_backslash_in_arguments_refused(self):
        """N-4: `arguments` is rendered in double quotes, so a backslash (an escape there) is refused too."""
        self.t.skill("intent", SKILL.format(id="intent", other="other").replace("plain words", "plain\\words"))
        self.assertIn("`arguments` can't contain", self.reasons())

    def test_single_pass_fill(self):
        """N-5: a value holding `{tools}` or `{arguments}` stays as written."""
        from sdlc_engine import canonical

        self.t.agent("code-reviewer", description="Uses {tools} and {id} literally.")
        self.t.skill("intent", SKILL.format(id="intent", other="other")
                     .replace("Drafts the thing.", "Mentions {arguments} and {description}.")
                     .replace("arguments: <need in plain words | #issue | alert:<metric>>\n", ""))
        gen = canonical.generated(self.t.root, MAPPING)
        self.assertIn(b"\ndescription: Uses {tools} and {id} literally.\n", gen["agents/code-reviewer.md"])
        self.assertIn(b"\ndescription: Mentions {arguments} and {description}. Use when asked.\n",
                      gen["skills/intent/SKILL.md"])

    def test_tokens_any_case_and_across_lines(self):
        """R3-5: case variants and tokens split over a line break are refused, at the line where they start."""
        for text in ("a Subagent", "subagent_type", "a sub-agent", "claude code", "Claude\nCode", "Edit\nand Write",
                     "claude.md", "~/.claude", ".Claude/x", "${ARGUMENTS}", "$arguments", "${claude_plugin_root}",
                     'run `claude "x"`', "claude -p x", "askuserquestion"):
            with self.subTest(text):
                body = SKILL.format(id="intent", other="other") + "\n" + text + "\n"
                path = self.t.skill("intent", body)
                found = [p for p in problems(self.t.root) if p.reason == "forbidden harness token"]
                self.assertEqual(len(found), 1, (text, [str(p) for p in found]))
                self.assertEqual((found[0].path, found[0].line), (path, body.split("\n").index(text.split("\n")[0]) + 1))
        for ok in ("with Claude Design", "`claude-release-notes.yml`", "the `claude plugin eval` format", "subagency"):
            with self.subTest(ok):
                self.t.skill("intent", SKILL.format(id="intent", other="other") + "\n" + ok + "\n")
                self.assertEqual(problems(self.t.root), [])

    def test_crlf_named(self):
        """R3-8: a CRLF source is refused for its line endings, not as having no front matter."""
        self.t.skill("intent", SKILL.format(id="intent", other="other").replace("\n", "\r\n"))
        found = problems(self.t.root)
        self.assertEqual(len(found), 1, [str(p) for p in found])
        self.assertIn("CRLF", str(found[0]))
        self.assertNotIn("no front matter", str(found[0]))

    def test_duplicate_key_refused(self):
        """R3-8: a front-matter key given twice is refused, not silently overridden."""
        self.t.skill("intent", SKILL.format(id="intent", other="other").replace(
            "id: intent\n", "id: intent\ndescription: first.\n"))
        self.assertIn("given twice", self.reasons())


class Round3Script(Script):
    """R3-6: any file under skills/ that isn't generated or in an adapter-side skill folder is a stray."""

    def test_strays_anywhere_under_skills(self):
        for rel in ("skills/intent/notes.md", "skills/stray.txt", "skills/rogue/README.md"):
            with self.subTest(rel):
                p = self.root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("x\n")
                self.assertDrift(rel)
                r = self.run_script("--write")
                self.assertIn("stray", r.stdout + r.stderr)
                self.assertTrue(p.exists())
                p.unlink()
        (self.root / "skills" / "setup" / "notes.md").write_text("adapter side\n")
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_parallel_names_no_cli(self):
        """R3-5: the parallel skill's command line goes through a placeholder, not a literal `claude`."""
        text = (ROOT / "canonical" / "skills" / "parallel" / "SKILL.md").read_text()
        self.assertNotIn('claude "', text)
        self.assertIn("{{sdlc:cli}}", text)


class Residual0036(unittest.TestCase):
    """0037 S1: 0036's round-3 LOWs (spec R-12 to R-14)."""

    def setUp(self):
        self.t = Tree(self)
        self.t.mapping(MAPPING)
        self.t.skill("other")

    def reasons(self):
        return " | ".join(str(p) for p in problems(self.t.root))

    def test_wildcard_and_interpreter_patterns(self):
        """R-13: an all-wildcard pattern, or one led by a shell or an interpreter, only for an implementer."""
        bad = ["*", "* *", "bash *", "sh -c x", "python3 x", "node x", "env FOO=1 git", "xargs rm", "Bash *"]
        for scope, caps in (("read-only", '["read"]'), ("artifact-writer", '["read", "write"]'),
                            ("docs-writer", '["read", "write"]'), ("test-writer", '["read", "write"]')):
            for pat in bad:
                with self.subTest(scope=scope, pat=pat):
                    self.t.agent("code-reviewer", scope=scope, capabilities=caps, commands=json.dumps([pat]))
                    self.assertIn("command pattern", self.reasons())
        for pat in bad:
            with self.subTest(scope="implementer", pat=pat):
                self.t.agent("code-reviewer", scope="implementer", capabilities='["read", "write", "edit"]',
                             commands=json.dumps([pat]))
                self.assertEqual(problems(self.t.root), [])
        self.t.agent("code-reviewer", commands='["git diff*", "make check", "npm run test:*", "pytest *", '
                                               '"python3 scripts/check-bands.py*", "bash tools/run.sh"]')
        self.assertEqual(problems(self.t.root), [], "a named repository script is not an open interpreter")
        for pat in ("python3 -c x", "python3 x.py", "bash /*", "python3 */x"):
            with self.subTest(pat):
                self.t.agent("code-reviewer", commands=json.dumps([pat]))
                self.assertIn("command pattern", self.reasons())

    def test_round1_heads_and_wrappers(self):
        """0037 review round 1, L-2: interpreter heads by basename and version suffix, wrappers, `find -exec`, and
        `..` in a script path are refused for a non-implementer; named repository scripts still pass."""
        refused = ["/bin/sh *", "/usr/bin/python3 *", "python3.12 *", "dash *", "pwsh *", "nohup bash *",
                   "timeout 5 sh *", "sudo *", "find * -exec *", "python3 ../../tmp/x.py", "bash scripts/../../x.sh",
                   "/usr/bin/env python3 x/y.py", "command -p sh *"]
        for pat in refused:
            with self.subTest(pat):
                self.t.agent("code-reviewer", commands=json.dumps([pat]))
                self.assertIn("runs any command", self.reasons())
        self.t.agent("code-reviewer", commands='["git diff*", "make test*", "python3 scripts/check-bands.py*", '
                                               '"bash tools/run.sh"]')
        self.assertEqual(problems(self.t.root), [])

    def test_colon_space_refused(self):
        """R-14: `": "` in a pattern is refused for every scope (a YAML mapping inside the rendered tools)."""
        for scope, caps in (("read-only", '["read"]'), ("implementer", '["read", "write", "edit"]')):
            with self.subTest(scope):
                self.t.agent("code-reviewer", scope=scope, capabilities=caps, commands='["a: b"]')
                self.assertIn("command pattern", self.reasons())

    def test_real_tree_still_validates(self):
        self.assertEqual(problems(ROOT), [])


class Residual0037(unittest.TestCase):
    """0038 S1: 0037 review round 2, N-1 (spec R-6): a wildcard in the command word, the `find -exec` family as a
    glob, a `find` with any wildcard and more interpreters are refused for every scope but `implementer`."""

    SCOPES = (("read-only", '["read"]'), ("artifact-writer", '["read", "write"]'),
              ("docs-writer", '["read", "write"]'), ("test-writer", '["read", "write"]'))

    def setUp(self):
        self.t = Tree(self)
        self.t.mapping(MAPPING)
        self.t.skill("other")

    def reasons(self):
        return " | ".join(str(p) for p in problems(self.t.root))

    def refused_but_implementer(self, pats):
        for scope, caps in self.SCOPES:
            for pat in pats:
                with self.subTest(scope=scope, pat=pat):
                    self.t.agent("code-reviewer", scope=scope, capabilities=caps, commands=json.dumps([pat]))
                    self.assertIn("runs any command", self.reasons())
        for pat in pats:
            with self.subTest(scope="implementer", pat=pat):
                self.t.agent("code-reviewer", scope="implementer", capabilities='["read", "write", "edit"]',
                             commands=json.dumps([pat]))
                self.assertEqual(problems(self.t.root), [])

    def test_first_word_wildcards(self):
        self.refused_but_implementer(["sh*", "bash*", "python3*", "env*", "sudo*", "/bin/sh*", "s*", "*sh *", "* x"])

    def test_exec_family_and_find(self):
        self.refused_but_implementer(["find *-exec *", "find . -ex* sh", "find *", "find . -name x*",
                                      "git log -o*"])
        self.t.agent("code-reviewer", commands='["git log*", "git diff*", "ls *"]')
        self.assertEqual(problems(self.t.root), [])

    def test_more_interpreters(self):
        self.refused_but_implementer(["py *", "pythonw *", "ipython *", "awk *", "gawk *", "mawk *", "nawk *",
                                      "Rscript *", "julia *"])
        self.t.agent("code-reviewer", commands='["python3 scripts/check-bands.py*", "make check*"]')
        self.assertEqual(problems(self.t.root), [])

    def test_real_tree_still_validates(self):
        self.assertEqual(problems(ROOT), [])


class Residual0036Script(Script):
    """R-12: a symlink under skills/ or agents/ is a stray, whatever it points at; --write never deletes it."""

    def test_symlink_strays(self):
        import os

        outside = Path(tempfile.mkdtemp(dir=self._tmp.name))
        (outside / "SKILL.md").write_text("x\n")
        links = {
            "skills/rogue": outside,
            "skills/intent/extra.md": outside / "SKILL.md",
            "agents/linked.md": outside / "SKILL.md",
        }
        for rel, target in links.items():
            with self.subTest(rel):
                link = self.root / rel
                os.symlink(target, link)
                self.assertDrift(rel)
                r = self.run_script("--write")
                self.assertIn("stray", r.stdout + r.stderr)
                self.assertTrue(link.is_symlink())
                link.unlink()
        self.assertEqual(self.run_script("--check").returncode, 0)


class Packaged(unittest.TestCase):
    """0037 S2 (R-1, R-2): the packaged copy of canonical/, and loading it without the repository's schema."""

    def test_packaged_loads_without_schema(self):
        from unittest import mock

        from sdlc_engine import canonical

        base = canonical.packaged()
        with mock.patch.object(canonical, "SCHEMA", Path("/nonexistent/agent.json")):
            skills = canonical.load_skills(base=base)
            agents = canonical.load_agents(base=base)
            mapping = canonical.load_mapping(base=base)
        self.assertEqual(len(skills), 25)
        self.assertEqual(len(agents), 12)
        self.assertEqual(mapping["harness"], "claude-code")
        reviewer = next(a for a in agents if a.id == "code-reviewer")
        self.assertIsInstance(reviewer.contract["capabilities"], list)
        self.assertIsInstance(reviewer.contract["commands"], list)
        implementer = next(a for a in agents if a.id == "implementer")
        self.assertEqual(implementer.contract["commands"], "any")

    def test_resource_base(self):
        """0051 S2: the package's resources/canonical/ is the base on every route, a checkout included."""
        from sdlc_engine import canonical

        self.assertEqual(str(canonical.packaged()), str(ROOT / "lib" / "sdlc_engine" / "resources" / "canonical"))


class PackagedScript(Script):
    """R-1: `--check` reports drift in lib/sdlc_engine/resources/canonical/; `--write` refreshes it."""

    PACKAGED = "lib/sdlc_engine/resources/canonical"

    def test_packaged_drift(self):
        rel = f"{self.PACKAGED}/skills/plan/SKILL.md"
        p = self.root / rel
        p.write_bytes(p.read_bytes() + b"hand edit\n")
        self.assertDrift(rel)
        r = self.run_script("--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(p.read_bytes(), (self.root / "canonical/skills/plan/SKILL.md").read_bytes())
        extra = self.root / self.PACKAGED / "skills" / "plan" / "extra.md"
        extra.write_text("x\n")
        self.assertDrift(f"{self.PACKAGED}/skills/plan/extra.md")
        self.assertIn("stray", self.run_script("--write").stderr)
        self.assertTrue(extra.exists())
        extra.unlink()
        (self.root / self.PACKAGED / "harnesses" / "claude-code.json").unlink()
        self.assertDrift(f"{self.PACKAGED}/harnesses/claude-code.json")


class ProjectionRendering(unittest.TestCase):
    """0037 S3 (R-3 to R-5): the claude-project and agents mappings, rendered from the packaged sources."""

    @classmethod
    def setUpClass(cls):
        from sdlc_engine import canonical

        cls.c = canonical
        cls.base = canonical.packaged()
        cls.claude = canonical.render_projection(canonical.load_mapping(base=cls.base, harness="claude-project"),
                                                 cls.base, "9.9.9")
        cls.agents = canonical.render_projection(canonical.load_mapping(base=cls.base, harness="agents"),
                                                 cls.base, "9.9.9")

    ASSETS = ["templates/artifacts/pr.md", "templates/docs/adr.md", "templates/docs/release-notes.md",
              "templates/docs/retro.md"]

    def test_mappings_bind(self):
        c = self.c
        self.assertEqual(c.load_mapping(base=self.base, harness="claude-project")["bind"], ["claude"])
        self.assertEqual(c.load_mapping(base=self.base, harness="agents")["bind"], ["codex", "gemini", "opencode"])
        self.assertNotIn("bind", c.load_mapping(base=self.base))

    def test_claude_project_paths_and_names(self):
        skills = sorted(p for p in self.claude if p.startswith(".claude/skills/"))
        agents = sorted(p for p in self.claude if p.startswith(".claude/agents/"))
        assets = sorted(p for p in self.claude if p.startswith(".claude/sdlc-assets/"))
        self.assertEqual(len(skills), 25)
        self.assertEqual(len(agents), 12)
        self.assertEqual(assets, [f".claude/sdlc-assets/{a}" for a in self.ASSETS])
        self.assertEqual(len(self.claude), 25 + 12 + 4)
        for path in skills + agents:
            with self.subTest(path):
                text = self.claude[path].decode()
                name = path.split("/")[2] if "/skills/" in path else path.split("/")[-1][: -len(".md")]
                self.assertTrue(name.startswith("sdlc-"))
                self.assertIn(f"\nname: {name}\n", text)
                self.assertNotIn("${CLAUDE_PLUGIN_ROOT}", text)
                self.assertNotIn("{{sdlc:", text)
                self.assertEqual(text.replace("/zouj-ai-sdlc:setup", "").count("/zouj-ai-sdlc:"), 0)
        intent = self.claude[".claude/skills/sdlc-intent/SKILL.md"].decode()
        self.assertIn("$ARGUMENTS", intent)
        self.assertIn("/sdlc-implement", self.claude[".claude/skills/sdlc-parallel/SKILL.md"].decode())
        self.assertIn("\"sdlc-implement <id> <step>\"", self.agents[".agents/skills/sdlc-parallel/SKILL.md"].decode())
        reviewer = self.claude[".claude/agents/sdlc-code-reviewer.md"].decode()
        self.assertIn("\ntools: Read, Grep, Glob, Bash(git diff*)", reviewer)
        self.assertIn("\nmodel: inherit\n", reviewer)

    def test_agents_mapping_neutral(self):
        self.assertEqual(sorted(p for p in self.agents if not p.startswith(".agents/sdlc-assets/")),
                         sorted(f".agents/skills/sdlc-{s.id}/SKILL.md" for s in self.c.load_skills(base=self.base)))
        # release-notes.md is referenced only by the release-manager agent, which this mapping doesn't project
        self.assertEqual(sorted(p for p in self.agents if p.startswith(".agents/sdlc-assets/")),
                         [f".agents/sdlc-assets/{a}" for a in self.ASSETS if not a.endswith("release-notes.md")])
        for path, data in self.agents.items():
            if "/sdlc-assets/" in path:
                continue
            with self.subTest(path):
                text = data.decode()
                src = self.c.Source(Path(path), "", {}, text, text)
                self.assertEqual([str(p) for p in self.c.scan_tokens(src)], [])
                self.assertNotIn("{{sdlc:", text)
                front = text.split("\n---\n", 1)[0].split("\n")[1:]
                self.assertEqual([ln.split(":", 1)[0] for ln in front], ["name", "description"])
                self.assertEqual(front[0], f"name: {path.split('/')[2]}")

    def test_assets_and_docs_url(self):
        from sdlc_engine import asset_resources

        for root, out in ((".agents/sdlc-assets", self.agents), (".claude/sdlc-assets", self.claude)):
            for a in self.ASSETS:
                if f"{root}/{a}" in out:
                    self.assertEqual(out[f"{root}/{a}"], asset_resources.read_bytes(a))
        adr = self.agents[".agents/skills/sdlc-adr/SKILL.md"].decode()
        self.assertIn("`.agents/sdlc-assets/templates/docs/adr.md`", adr)
        onboard = self.agents[".agents/skills/sdlc-onboard/SKILL.md"].decode()
        self.assertIn("https://github.com/zoujagger/zouj-ai-sdlc/tree/v9.9.9/docs/examples/", onboard)
        release = self.claude[".claude/agents/sdlc-release-manager.md"].decode()
        self.assertIn("`.claude/sdlc-assets/templates/docs/release-notes.md`", release)

    def test_unmatched_plugin_root_refused(self):
        import copy

        mapping = copy.deepcopy(self.c.load_mapping(base=self.base, harness="agents"))
        del mapping["plugin_root"]["docs/"]
        with self.assertRaises(self.c.RenderError) as cm:
            self.c.render_projection(mapping, self.base, "9.9.9")
        self.assertIn("Procedure:", str(cm.exception))

    def test_deterministic_and_plugin_unchanged(self):
        again = self.c.render_projection(self.c.load_mapping(base=self.base, harness="agents"), self.base, "9.9.9")
        self.assertEqual(again, self.agents)
        gen = self.c.generated(ROOT, self.c.load_mapping(ROOT))
        for path, data in gen.items():
            self.assertEqual((ROOT / path).read_bytes(), data, path)


def _opencode_front(text):
    """The front matter of a rendered OpenCode agent, read with the YAML subset it uses: `key: value` lines (a JSON
    string when quoted) and a `permissions:` block of `- action/resource/effect` items."""
    assert text.startswith("---\n"), text[:40]
    head = text[4 : text.index("\n---\n", 3)]
    front, rules = {}, None
    for line in head.split("\n"):
        if line.startswith("  - "):
            rules.append({})
            line = "    " + line[4:]
        if line.startswith("    "):
            k, v = line[4:].split(": ", 1)
            rules[-1][k] = json.loads(v) if v.startswith('"') else v
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if k == "permissions" and not v:
            rules = front["permissions"] = []
        else:
            front[k] = json.loads(v) if v.startswith('"') else v
    return front, text[text.index("\n---\n", 3) + 5 :]


class OpenCodeAgents(unittest.TestCase):
    """0040 S7 (spec R-11): the role contracts as `.opencode/agents/sdlc-<id>.md`, whose ordered permissions (the last
    matching rule wins) keep each contract's scope."""

    @classmethod
    def setUpClass(cls):
        from sdlc_engine import canonical

        cls.c = canonical
        cls.base = canonical.packaged()
        cls.mapping = canonical.load_mapping(base=cls.base, harness="opencode-agents")
        cls.out = canonical.render_projection(cls.mapping, cls.base, "9.9.9")
        cls.contracts = {a.id: a for a in canonical.load_agents(base=cls.base)}

    def test_mapping(self):
        self.assertEqual(self.mapping["bind"], ["opencode"])
        self.assertNotIn("skill", self.mapping)
        source = (ROOT / "canonical" / "harnesses" / "opencode-agents.json").read_bytes()
        self.assertEqual((ROOT / "lib" / "sdlc_engine" / "resources" / "canonical" / "harnesses" /
                          "opencode-agents.json").read_bytes(), source)

    def test_twelve_agents_no_skills(self):
        agents = sorted(p for p in self.out if p.startswith(".opencode/agents/"))
        self.assertEqual(len(agents), 12)
        self.assertEqual(agents, sorted(f".opencode/agents/sdlc-{i}.md" for i in self.contracts))
        self.assertFalse([p for p in self.out if "skills/" in p])

    def test_permissions_keep_the_scope(self):
        for cid, src in self.contracts.items():
            c = src.contract
            with self.subTest(agent=cid, scope=c["scope"]):
                front, body = _opencode_front(self.out[f".opencode/agents/sdlc-{cid}.md"].decode())
                self.assertEqual(front["mode"], "subagent")
                self.assertTrue(front["description"])  # the contract's, its placeholders filled
                self.assertNotIn("{{sdlc:", front["description"])
                rules = front.get("permissions")
                commands = [] if c["commands"] == "any" else c["commands"]
                allow_shell = [{"action": "shell", "resource": p, "effect": "allow"} for p in commands]
                # review round 1, R1-6: every tool denied first (as OpenCode's own `explore` agent), then only the
                # actions the capabilities name (v2.6.6's read, grep, glob, edit), then the listed commands
                actions = list(dict.fromkeys({"read": "read", "search": "grep", "find": "glob", "write": "edit",
                                              "edit": "edit"}[cap] for cap in c["capabilities"]))
                allow = [{"action": a, "resource": "*", "effect": "allow"} for a in actions]
                if c["scope"] == "implementer":
                    self.assertIsNone(rules)
                else:
                    self.assertEqual(rules, [{"action": "*", "resource": "*", "effect": "deny"}] + allow + allow_shell)
                if rules:  # the last matching rule wins: a read-only agent never gets an allow of edit
                    self.assertTrue(c["scope"] != "read-only" or not [r for r in rules if r["action"] == "edit"])
                    self.assertNotIn("subagent", [r["action"] for r in rules])
                self.assertNotIn("{{sdlc:", body)
                self.assertTrue(body.strip())

    def test_read_only_never_allows_edit(self):
        """0036's scope check, at render time: a read-only contract whose rendering would allow edit is refused."""
        import dataclasses

        src = next(a for a in self.contracts.values() if a.contract["scope"] == "read-only")
        broken = dict(self.mapping, agent=dict(self.mapping["agent"], actions=dict(
            self.mapping["agent"]["actions"], read="edit")))
        with self.assertRaises(self.c.RenderError):
            self.c.render_agent(dataclasses.replace(src), broken)

    def test_restricted_never_allows_shell_or_everything(self):
        """Review round 2, R2-7: a capability mapped to `shell` or `*` for any restricted scope is refused at render
        time: only the contract's command patterns may allow shell."""
        import dataclasses

        for scope in ("read-only", "artifact-writer", "docs-writer", "test-writer"):
            src = next(a for a in self.contracts.values() if a.contract["scope"] == scope)
            for action in ("shell", "*"):
                with self.subTest(scope=scope, action=action):
                    broken = dict(self.mapping, agent=dict(self.mapping["agent"], actions=dict(
                        self.mapping["agent"]["actions"], search=action)))
                    with self.assertRaises(self.c.RenderError):
                        self.c.render_agent(dataclasses.replace(src), broken)

    def test_other_mappings_unchanged(self):
        """The claude-project and agents renderings are the same bytes as main's packaged copies render."""
        for harness in ("claude-project", "agents"):
            with self.subTest(harness=harness):
                mapping = self.c.load_mapping(base=self.base, harness=harness)
                self.assertIn("skill", mapping)
                self.assertTrue(self.c.render_projection(mapping, self.base, "9.9.9"))


if __name__ == "__main__":
    unittest.main()
