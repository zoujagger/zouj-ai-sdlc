"""Documentation assertions for the harness boundary and its approved migration sequence."""

import re
import unittest
from pathlib import Path

import test_human_only_0056 as t0056  # the modules, not their classes: unittest would run those tests twice
import test_human_only_0057 as t0057
from helpers import architecture

from sdlc_engine import cli
from sdlc_engine.engine_record import USER_SITE_ENTRY

ROOT = Path(__file__).resolve().parents[1]


class HarnessAdapterDocs(unittest.TestCase):
    def test_harness_adapter_boundary_and_sequence(self):
        architecture = (ROOT / "docs" / "architecture.md").read_text()
        roadmap = (ROOT / "docs" / "roadmap.md").read_text()

        self.assertIn("HarnessAdapter", architecture)
        self.assertIn("AgentAdapter", architecture)
        self.assertIn("persona", architecture.lower())
        self.assertIn("provider", architecture.lower())
        self.assertIn("cli.py", architecture)
        # 0041 R-10: the hook surface is no longer "Claude-facing"; each harness's use of it is named
        self.assertIn("OpenCode's plugin calls only the stop check", " ".join(architecture.split()))

        self.assertIn("0031", roadmap)
        self.assertIn("0032", roadmap)
        self.assertIn("0033", roadmap)
        self.assertIn("standalone distribution", roadmap.lower())
        self.assertIn("AGENTS.md", roadmap)
        self.assertIn("bind", roadmap)
        self.assertIn("unbind", roadmap)

    def test_approved_plan_test_targets_are_traceable(self):
        plan = (ROOT / ".aiops" / "0031-harness-adapter-contract-multi-agent-readiness" / "plan.md").read_text()
        targets = (
            ("tests/test_core.py", "test_harness_adapter_alias_and_conformance"),
            ("tests/test_core.py", "test_hook_path_imports"),
            ("tests/test_core.py", "test_tool_mapping_and_unknown_tool"),
            ("tests/test_core.py", "test_capability_modes_fail_closed"),
            ("tests/test_core.py", "test_corpus_through_the_adapter"),
            ("tests/test_core_parity.py", "test_corpus_matches"),
            ("tests/test_docs.py", "test_harness_adapter_boundary_and_sequence"),
        )
        for path, name in targets:
            with self.subTest(path=path, test=name):
                # The approved plan names the parity file without a method; all other proof tests are named directly.
                self.assertIn(path if path.endswith("test_core_parity.py") else f"{path}::", plan)
                source = (ROOT / path).read_text()
                self.assertRegex(source, rf"(?m)^\s+def {name}\(")


class StandaloneDistribution(unittest.TestCase):
    def test_cli_and_hook_surface_documented(self):
        quick = (ROOT / "COMMANDS-QUICK-REF.md").read_text()
        public = (
            "status", "next", "new", "draft", "use", "validate", "approve", "close", "lock", "unlock",
            "legacy-approvals", "init", "doctor", "setup", "feedback", "why", "where", "list-installed",
            "repair", "upgrade", "uninstall",
        )
        for command in public:
            with self.subTest(command=command):
                self.assertIn(f"`sdlc {command}`", quick)
        self.assertIn("sdlc hook <event>", quick)
        self.assertIn("deprecated", quick.lower())

    def test_standalone_install_methods(self):
        """0047 S3 (AC-3, AC-4): the standalone CLI installs with uv (recommended) or pip in a virtualenv, the methods
        CI's install-smoke job tests, each pinned; the harness routes are still there."""
        pages = {name: (ROOT / name).read_text() for name in
                 ("README.md", "docs/install.md", "docs/adoption.md", "docs/sdlc.md")}
        for name, text in pages.items():
            with self.subTest(page=name):
                if name == "docs/install.md":  # 0053 S21: named once, as a directory `sdlc bind` accepts, not a method
                    self.assertNotIn("pipx install", text)
                    before, _, rest = text.partition("\n### Bind Codex or OpenCode to an engine\n")
                    text = before + "\n> **Official sources only" + rest.partition("\n> **Official sources only")[2]
                self.assertNotIn("pipx", text)
                self.assertRegex(text, r"\buv\b")
        readme = pages["README.md"].split("\n### Standalone CLI\n", 1)[1].split("\n### ", 1)[0]
        install = pages["docs/install.md"].split("\n## Standalone CLI installation\n", 1)[1].split("\n### ", 1)[0]
        for name, text in (("README.md", readme), ("docs/install.md", install), ("docs/adoption.md", pages["docs/adoption.md"])):
            with self.subTest(section=name):
                order = [text.find(piece) for piece in ("uv tool install zouj-ai-sdlc==", "uvx --from zouj-ai-sdlc==",
                                                        "pip install zouj-ai-sdlc==")]
                self.assertNotIn(-1, order)
                self.assertEqual(order, sorted(order), "uv comes first")
                self.assertIn("virtualenv", text)
                for command in re.findall(r"(?:uv tool install|uvx --from|pip install) zouj-ai-sdlc\S*", text):
                    self.assertRegex(command, r"==(\d+\.\d+\.\d+|X\.Y\.Z)", command)  # always an exact pin
        for name, text in (("README.md", readme), ("docs/install.md", install)):
            self.assertIn("python3 -m venv", text, name)
            self.assertIn("recommended", text, name)
        version = re.search(r'(?m)^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text()).group(1)
        self.assertEqual(set(re.findall(r"zouj-ai-sdlc==(\d+\.\d+\.\d+)", readme)), {version})
        for piece in ("### Claude Code (plugin)", "### Codex CLI (hooks)", "### OpenCode",
                      f"/plugin marketplace add zoujagger/zouj-ai-sdlc@v{version}", "git clone https://github.com/"):
            self.assertIn(piece, pages["README.md"], piece)
        for name in ("README.md", "docs/install.md", "docs/adoption.md"):
            self.assertIn("native claude code plugin", pages[name].lower(), name)
        self.assertIn("python3 scripts/smoke-install.py", (ROOT / "CONTRIBUTING.md").read_text())


class HarnessBindingDocs(unittest.TestCase):
    def test_bind_unbind_targets_and_capability_claims_documented(self):
        docs = (
            ROOT / "README.md",
            ROOT / "COMMANDS-QUICK-REF.md",
            ROOT / "docs" / "install.md",
            ROOT / "docs" / "adoption.md",
        )
        for path in docs:
            text = " ".join(path.read_text().lower().split())
            with self.subTest(path=path.name):
                self.assertIn("sdlc bind <harness>", text)
                self.assertIn("sdlc unbind <harness>", text)
                self.assertIn("--dry-run", text)
                self.assertIn("agents.md", text)
                self.assertIn("gemini.md", text)
                self.assertIn("claude", text)
                self.assertIn("codex", text)
                self.assertIn("gemini", text)
                self.assertIn("opencode", text)
                self.assertIn("advisory", text)
                self.assertIn("installed and enabled", text)


class ReleaseDocs(unittest.TestCase):
    def test_release_build_needs_no_cache_cleaning(self):
        """0042 S4 (AC-4): CONTRIBUTING.md says how a release is built, right after `make check`, with no step that
        cleans bytecode first. The CHANGELOG entry comes with the 0.7.x release: `[Unreleased]` stays empty while no
        scaffold template changed (test_cli's test_changelog_has_the_release)."""
        contributing = (ROOT / "CONTRIBUTING.md").read_text()
        section = contributing.split("\n## Building a release\n", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(section.split())
        self.assertIn("scripts/build-package.py --sdist --wheel", flat)
        self.assertIn("make check", flat)
        self.assertIn("no cache cleaning", flat.lower())
        self.assertIn("zouj_ai_sdlc.egg-info", flat)
        for cleaning in (r"find\b[^`]*__pycache__", r"rm\s+-\S*r\S*[^`]*__pycache__", r"-name\s+['\"]?\*\.pyc"):
            self.assertIsNone(re.search(cleaning, section), cleaning)

    def test_release_route_is_documented(self):
        """0044 S5 (AC-5): CONTRIBUTING.md's "Building a release" gives the tag route through release.yml, the
        one-time PyPI and GitHub setup, what a failed run means, and the twine fallback; the stale "not part of this
        implementation" sentence is gone and the roadmap item names 0044."""
        contributing = (ROOT / "CONTRIBUTING.md").read_text()
        section = contributing.split("\n## Building a release\n", 1)[1].split("\n## ", 1)[0]
        flat = " ".join(section.split())
        for piece in (".github/workflows/release.yml", "vX.Y.Z", "`pypi`", "trusted publisher",
                      "scripts/release.py check-version", "twine", "required reviewer", "id-token: write",
                      "Nothing is published unless the `publish` job succeeded",
                      "Re-running the `github-release` job is safe"):
            self.assertIn(piece, flat, piece)
        self.assertNotIn("PYPI_API_TOKEN", flat)
        # review 0044: re-tag safely, check the run before approving, and say what isn't enforced
        for piece in ("reject the pending `pypi` deployment", "confirm that the run's commit is on `main`",
                      "tag ruleset", "CODEOWNERS"):
            self.assertIn(piece, flat, piece)
        # 0045 S3 (AC-4): where the notes come from, what an unreadable CHANGELOG does, and how to bump a pin
        for piece in ("extracts the release notes", "An unreadable CHANGELOG.md fails `verify`, before anything is published",
                      "runs no repository code", "update the sha and its version comment together"):
            self.assertIn(piece, flat, piece)
        install = " ".join((ROOT / "docs" / "install.md").read_text().split())
        self.assertNotIn("not part of this implementation", install)
        self.assertIn("release.yml", install)
        readme = " ".join((ROOT / "README.md").read_text().split())
        self.assertIn("PyPI publication happens on a release tag, through Trusted Publishing", readme)
        roadmap = (ROOT / "docs" / "roadmap.md").read_text()
        item = next(line for line in roadmap.splitlines() if line.startswith("- **PyPI Trusted Publishing.**"))
        self.assertIn("0044", item)


class VersionFlagDocs(unittest.TestCase):
    def test_docs_name_the_version_flag(self):
        """0043 S3 (AC-1, AC-4): README's Standalone CLI section, the adoption guide and the quick reference name
        `sdlc --version`; the roadmap no longer gives the importlib.metadata workaround."""
        readme = (ROOT / "README.md").read_text()
        standalone = readme.split("\n### Standalone CLI\n", 1)[1].split("\n### ", 1)[0]
        for name, text in (
            ("README.md Standalone CLI", standalone),
            ("docs/adoption.md", (ROOT / "docs" / "adoption.md").read_text()),
            ("COMMANDS-QUICK-REF.md", (ROOT / "COMMANDS-QUICK-REF.md").read_text()),
        ):
            with self.subTest(doc=name):
                self.assertIn("sdlc --version", text)
        quick = (ROOT / "COMMANDS-QUICK-REF.md").read_text()
        self.assertRegex(quick, r"(?m)^\| `sdlc --version` · `sdlc -V` \|")
        roadmap = (ROOT / "docs" / "roadmap.md").read_text()
        self.assertNotIn("importlib.metadata.version('zouj-ai-sdlc')", roadmap)
        self.assertRegex(roadmap, r"`sdlc --version`[^\n]*0043")


class Layout0051(unittest.TestCase):
    """0051 S11 (AC-1, AC-5): the docs name the one source of the engine's assets, `lib/sdlc_engine/resources/`, and
    the generated plugin tree; ADR 0009 gains only its backlink; no Markdown link points at a removed file."""

    ADR = "docs/adr/0009-canonical-sources-and-harness-mappings.md"
    BACKLINK = ("- Location amended by: [ADR 0010](0010-unified-distribution-model.md) (F1, intent 0051): the sources "
                "live in lib/sdlc_engine/resources/canonical/; the rules here are unchanged.")

    def test_claude_md_layout(self):
        text = (ROOT / "CLAUDE.md").read_text()
        layout = text.split("\n## Layout\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("lib/sdlc_engine/resources/", layout)
        self.assertIn("make plugin", layout)
        for removed in ("schemas/", "defaults/"):
            with self.subTest(removed=removed):
                # a root entry is a `schemas/` or `defaults/` code span (or one led by them), not a resources/ name
                self.assertNotRegex(layout, rf"`{removed}")
        commands = text.split("\n## Commands\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("make plugin", commands)

    def test_state_machine_names_the_package_schemas(self):
        text = (ROOT / "docs" / "state-machine.md").read_text()
        self.assertIn("resources/schemas/", text)
        self.assertNotRegex(text, r"(?<![/\w])`schemas/")

    # sha256 of ADR 0009 before 0051 (main at a62f32d): accepted ADRs change only by backlinks (ADR 0001), so the
    # file minus 0051's backlink must be those bytes, on this branch and on main after the merge alike.
    ADR_SHA256_BEFORE = "90ce3b94be2174e8ab000574486234a7122d14eeb1ea7369bf0fd67005718b7d"

    def test_adr_0009_backlink_only(self):
        import hashlib

        data = (ROOT / self.ADR).read_bytes()
        text = data.decode()
        header = text.split("\n## ", 1)[0]
        self.assertIn(self.BACKLINK, header.splitlines())
        # nothing else changed: the file is the pre-0051 one with the one line added to the header
        before = text.replace(self.BACKLINK + "\n", "", 1).encode()
        self.assertEqual(hashlib.sha256(before).hexdigest(), self.ADR_SHA256_BEFORE)

    def test_markdown_links_resolve(self):
        pages = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "CLAUDE.md",
                 *sorted((ROOT / "docs").rglob("*.md"))]
        link = re.compile(r"\[[^\]\n]*\]\(([^)\s]+)\)")
        broken = []
        for page in pages:
            text = re.sub(r"(?s)```.*?```", "", page.read_text())  # fenced code is not a link
            for target in link.findall(text):
                if re.match(r"[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                    continue  # a URL, a mailto: or an anchor in the same page
                path = target.split("#", 1)[0]
                if not (page.parent / path).exists():
                    broken.append(f"{page.relative_to(ROOT)}: {target}")
        self.assertEqual(broken, [])


class Docs0052(unittest.TestCase):
    """0052 S12 (AC-1 to AC-5): the docs describe F2a as built: the engine roots on every route, the engines record,
    the narrowed G-GATE-07 and what is left open; ADR 0010 gains only its split note."""

    ADR = "docs/adr/0010-unified-distribution-model.md"
    SPLIT = ("**F2 was split** on 2026-12-28: F2a, the per-call protection, is intent 0052; F2b, the launcher "
             "resolution and the record's writer, follows.")
    # sha256 of ADR 0010's `## Decision` section before 0052 S12 (this branch at 2770afa): the ADR is `Proposed`, and
    # S12 adds one note to its header only, so the decision itself is pinned by bytes, never compared with main.
    # 0053 S21 updates the pin: Contract 1's *Run* names G-FAIL-07, and the bound launchers are machine-local, git-ignored.
    # 0059 S9 updates it: Contract 2 as F3 built it, and the sentences that repeat it.
    DECISION_SHA256 = "63a9e369bb6a2bc8272326f950419d298dbc841ac03bad305925906cf6ac8364"

    @staticmethod
    def arch():
        return architecture()

    def test_module_map_names_engine_roots(self):
        modules = self.arch().split("## Module map", 1)[1].split("\n## ", 1)[0]
        self.assertRegex(modules, r"\| `engine_roots\.py` \|")

    def test_protection_row_says_f2a_done(self):
        rows = [r for r in self.arch().splitlines() if r.startswith("| ") and "every recorded engine" in r
                and r.rstrip().endswith("|") and "ToolCall" in r]
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("F2a, done in 0052", rows[0])
        self.assertNotIn("_protect_engine", rows[0].split("|")[2])  # the target column

    def test_no_path_join_as_todays_state(self):
        text = self.arch()
        for line in text.splitlines():
            if "_protect_engine" in line or "PATH` join" in line:
                with self.subTest(line=line[:80]):
                    self.assertIn("0052", line)  # only as what 0052 removed
        self.assertNotIn("is a toolchain path for every call (G-TOOL-04, R1-9)", text)

    def test_left_open_by_0052(self):
        text = self.arch()
        self.assertRegex(text, r"(?m)^\| Left open by 0052 \|")
        entry = text.split("- **Left open by 0052**", 1)[1].split("\n- **", 1)[0].split("</details>", 1)[0]
        entry = " ".join(entry.split())  # wrapped at 120
        for residual in (
            "in-repo virtualenv",            # flag 3
            "python -c",                     # flag 4: an interpreter rewrites the record
            "parent directories",            # flag 4: not checked for links
            "$XDG_CONFIG_HOME",              # flag 5
            "sysconfig",                     # flag 2: a too-wide prefix narrowed
            "bin/x approve",                 # flag 7: an in-project copy of bin/sdlc under another name
            "ENGINE_RES[9]",                 # flag 8
            "bin/sdlc --version; X=$Y",      # S1: ENGINE_RES[3] reads across `;` (decision 9)
            "`_SESSION_ROOT`",               # flag 1, review round 1 F-1: Codex and OpenCode, the adapter's root
            "RepoCase",                      # Risks: the suite reads the real home's record
            "python3`-on-`PATH` fallback",   # until F2b
            "lexically",                     # S10: the in-project test reads paths as written
            "python3 - <<'EOF'",             # review round 1, F-4: an interpreter given a heredoc
            "--log-file=",                   # review round 1, F-5: copy options that write elsewhere (R13-9)
            "cp -r lib/x /tmp/y",            # review round 1: the two-step copy-out
        ):
            with self.subTest(residual=residual):
                self.assertIn(residual, entry)
        self.assertNotIn("from the payload's `cwd`, as before", entry)  # review round 1, F-1 changed it

    def test_adr_0010_split_note_only(self):
        import hashlib

        text = (ROOT / self.ADR).read_text()
        header = text.split("\n## ", 1)[0]
        self.assertIn("- Status: Proposed", header.splitlines())
        # one block-quote note of its own, wrapped at 120
        notes = [" ".join(line[2:] for line in p.splitlines()) for p in header.split("\n\n") if p.startswith("> ")]
        self.assertIn(self.SPLIT, notes)
        decision = text.split("\n## Decision\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(hashlib.sha256(decision.encode()).hexdigest(), self.DECISION_SHA256)

    def test_roadmap_f2_item(self):
        roadmap = (ROOT / "docs" / "roadmap.md").read_text()
        item = roadmap.split("2. **F2 ", 1)[1].split("\n3. **F3 ", 1)[0]
        self.assertIn("0052", item)
        self.assertIn("F2b", item)

    def test_changelog_unreleased(self):
        changelog = (ROOT / "CHANGELOG.md").read_text()
        unreleased = changelog.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        self.assertIn("0052", unreleased)
        self.assertIn("~/.config/zouj-ai-sdlc/engines", unreleased)


class Docs0053(unittest.TestCase):
    """0053 S21 (AC-1 to AC-5): the docs describe F2b as built: launchers that run the engine they were bound with,
    machine-local files, the record's writer, the refusals, the fallback's warning and what is left open."""

    @staticmethod
    def text(name):
        raw = architecture() if name == "docs/architecture.md" else (ROOT / name).read_text()
        return " ".join(raw.split())  # wrapped at 120

    def test_architecture(self):
        arch = self.text("docs/architecture.md")
        for name in ("G-FAIL-07", "G-ENV-06", "--launcher-version", "local-projections.json"):
            with self.subTest(name=name):
                self.assertIn(name, arch)
        modules = arch.split("## Module map", 1)[1].split("## Enforcement details", 1)[0]
        for name in ("engine_record.py", "fallback.py"):
            with self.subTest(module=name):
                self.assertIn(f"| `{name}` |", modules)
        note = arch.split("**The fail-closed contract.**", 1)[1].split("## Distribution model", 1)[0]
        self.assertNotIn("from `$ZOUJ_SDLC_LIB` or the installed package", note)
        self.assertNotIn("F2b deprecates it", note)
        self.assertIn("`--engine <python> <lib> <version>`", note)
        self.assertNotIn("nothing writes or prunes the record yet", arch)
        self.assertNotIn("the launcher half is F2b", arch)

    def test_left_open_by_0053(self):
        raw = architecture()
        self.assertRegex(raw, r"(?m)^\| Left open by 0053 \|")
        entry = raw.split("- **Left open by 0053**", 1)[1].split("\n- **", 1)[0].split("</details>", 1)[0]
        entry = " ".join(entry.split())
        for residual in (
            "`write_stdin`",                # flag 1: the agent answers its own terminal
            "`uv tool install --force",     # flag 1: a package manager writes the same path
            "Homebrew",                     # flag 3
            "a fresh clone",                # flag 4
            "`make dev`",                   # flag 5
            "typed `record` unread",        # flag 6
            "`/tmp`",                       # flag 7
            "commit message",               # flag 12
            "in-process patches",           # the test seam
            "older engine",                 # the local ledger and rollback
        ):  # fmt: skip
            with self.subTest(residual=residual):
                self.assertIn(residual, entry)

    def test_adr_0010(self):
        text = (ROOT / Docs0052.ADR).read_text()
        self.assertIn("- Status: Proposed", text.split("\n## ", 1)[0].splitlines())
        run = text.split("\n- *Run:*", 1)[1].split("\n- *", 1)[0]
        self.assertIn("G-FAIL-07", run)
        self.assertNotIn("G-FAIL-05", run)
        rows = [r for r in text.splitlines() if r.startswith("| Repos bound for Codex or OpenCode |")]
        self.assertEqual(len(rows), 1)
        self.assertIn("machine-local, git-ignored", rows[0])

    def test_install_and_roadmap(self):
        install = self.text("docs/install.md")
        for name in ("uv tool install", "pipx", "type `record`", "engines.bak", "git rm --cached", "sdlc repair"):
            with self.subTest(name=name):
                self.assertIn(name, install)
        self.assertNotIn("so a `uv` install or one in a virtualenv doesn't count", install)
        self.assertRegex(self.text("docs/roadmap.md"), r"\*\*F2b, [^*]*: done in 0053\.\*\*")

    def test_readme(self):
        readme = self.text("README.md")
        self.assertNotIn("It starts `/usr/bin/python3 -I` (else `python3`)", readme)
        self.assertNotIn("a `uv` install or one in a virtualenv doesn't count", readme)
        self.assertIn("runs the engine that bound it", readme)

    def test_changelog_unreleased(self):
        raw = (ROOT / "CHANGELOG.md").read_text().split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        self.assertNotIn("\n###", raw)
        unreleased = " ".join(raw.split())
        for name in ("0053", "G-FAIL-07", "G-ENV-06", "git-ignored", "git rm --cached", "engines.bak", "Homebrew",
                     "first `python3` on `PATH`", "before you move to an older release"):  # fmt: skip
            with self.subTest(name=name):
                self.assertIn(name, unreleased)


class Docs0054(unittest.TestCase):
    """0054 S5 (AC-4): the docs say which unbind the agent may not run, and which routes stay open."""

    BOTH = ("`sdlc unbind codex`", "`sdlc unbind opencode`")

    def holds(self, text, *pieces):
        for piece in pieces:
            with self.subTest(piece=piece):
                self.assertIn(piece, text)

    def row(self, start):
        rows = [r for r in Docs0052.arch().splitlines() if r.startswith(f"| {start}")]
        self.assertEqual(len(rows), 1, start)
        return rows[0]

    def test_threat_rows(self):
        for start in ("The agent turns Codex's guards off (0039)", "The agent turns OpenCode's guards off (0040)"):
            _, mitigation, residual = self.row(start).split(" | ")
            self.holds(mitigation, *self.BOTH, "`G-GATE-07`", "0054")
            self.holds(residual, "a script the agent writes", "Left open by 0054")

    def test_command_lists(self):
        dormant = Docs0052.arch().split("- **Gates dormant by default.**", 1)[1].split("\n- **", 1)[0]
        self.holds(" ".join(dormant.split()), *self.BOTH)
        self.holds(self.row("The agent runs a human-only engine command"), "`unbind codex`", "`unbind opencode`")

    def test_module_map(self):
        row = self.row("State & CLI | `engine_record.py`")
        self.holds(row, "only to word a refusal")
        self.assertNotIn("never by a hook", row)

    def test_left_open_by_0054(self):
        self.row("Left open by 0054 |")
        parts = Docs0052.arch().split("- **Left open by 0054**", 1)
        self.assertEqual(len(parts), 2)
        entry = " ".join(parts[1].split("\n- **", 1)[0].split("</details>", 1)[0].split())
        self.holds(
            entry, "A script the agent writes", "interpreter", "`write_stdin`",
            "`sdlc ?nbind codex`", "`parallel sdlc unbind ::: codex`", "`$s 2>/dev/null unbind codex`",
            "`$s $x codex`", "`$s unbind $h`", "`$'sdlc' $'unbind' codex`", "`sdlc unbind >\"a b\" codex`", "`sdlc -C /x unbind codex`",
            "`c='sdlc unbind'; $c codex`", "`{sdlc,unbind,codex}`", "Gemini CLI", "`cd`",  # review round 1
            "commit message", "`[0054] unbind codex`",  # the false positives
            "`unbind claude`", "F5",
            "`<engine>/bin/sdlc`", "`pip install --target ~/x/lib`", "plain `sdlc unbind codex`", "0.7.4",
            "without this change", "No live Codex or OpenCode session",
        )  # fmt: skip

    def test_readme(self):
        text = (ROOT / "README.md").read_text()
        codex, opencode = (" ".join(b.split("\n- **", 1)[0].split()) for b in text.split("- **Yours to change.**")[1:])
        self.holds(codex, *self.BOTH, "Claude Code, Codex and OpenCode", "wherever their hooks run", "A script the agent writes can still run them")
        self.holds(opencode, "`sdlc unbind opencode`", "refused")

    def test_changelog(self):
        raw = (ROOT / "CHANGELOG.md").read_text()
        entry = raw.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0].split("\n- **0054", 1)
        self.assertEqual(len(entry), 2)
        self.holds(" ".join(entry[1].split("\n- **", 1)[0].split()), "`G-GATE-07`", *self.BOTH, "0039",
                   "\"its `unbind codex` is refused\"", "only under an agent marker, which Codex doesn't set",
                   "upgrade the engine", "`sdlc repair`")  # fmt: skip
        released = " ".join(raw.split("\n## [0.", 1)[1].split())
        self.assertIn("leaves them to you, and its `unbind codex` is refused.", released)


class Docs0055(unittest.TestCase):
    """0055 S3 (AC-5): the docs say that hidden forms are refused, which mentions are, and which routes stay open."""

    holds, row = Docs0054.holds, Docs0054.row

    def entry(self, name):
        parts = Docs0052.arch().split(f"- **Left open by {name}**", 1)
        self.assertEqual(len(parts), 2, name)
        return " ".join(parts[1].split("\n- **", 1)[0].split("</details>", 1)[0].split())

    def test_threat_row(self):
        _, mitigation, residual = self.row("The agent runs a human-only engine command").split(" | ")
        self.holds(mitigation, "since 0055 their hidden forms", "backquotes", "a here-string", "a variable",
                   "a redirect", "a line continuation")  # fmt: skip
        self.holds(residual, "a script the agent writes", "nothing backs the check up under Codex", "Left open by 0055",
                   "Closed by 0056: the alias `prompt`", "a variable after a hidden `sdlc`")  # fmt: skip

    def test_left_open_by_0055(self):
        self.row("Left open by 0055 |")
        self.holds(
            self.entry("0055"), "script the agent writes", "interpreter", "`write_stdin`", "under Codex nothing does",
            # human_only's gaps (test_human_only_0055.GAPS)
            "`sdlc ?pprove 0001 plan`", "`sdlc {approve,} 0001 plan`", "`sdlc ~`", "`$s appr\\⏎ove 0001 plan`",
            "`cat f | xargs \\⏎ sdlc`", "`sdlc >\"a b\" approve 0001 plan`", "`sdlc 2>'a;b' approve 0001 plan`",
            "`sdlc < <(echo x) approve 0001 plan`", "`$'sdlc' $'approve' 0001 plan`", "`{sdlc,approve,0001,plan}`",
            "`sdlc${IFS}approve${IFS}0001${IFS}plan`", "`${s:-sdlc } approve 0001 plan`",
            "`$(f \"$(g)\" y) approve 0001 plan`", "`hash -p <path> x; x approve 0001 plan`", "`SDLC`",
            "`sdlc -C /x approve 0001 plan`", "`sdlc 2>/dev/null $x 0001 plan`", "`xargs 2>&1 sdlc`",
            "`xargs -d ';' sdlc`", "`c=sdlc; c+=' approve 0001 plan'; $c`", "`bash <<<$'sdlc\\tapprove 0001 plan'`",
            "`env -S'sdlc approve 0001 plan'`", "deprecated aliases of the `hook` command",
            "`git log --grep=sdlc hook`", "`**sdlc close**`", "splits `sdlc` itself",
            "`init`", "`setup`", "`upgrade`", "`repair`", "`uninstall`",  # their hidden forms
            "commit message", "`(sdlc) hook`", "`sdlc why G-GATE-07`",  # the refused mentions
            "`approve_command`", "`human_command`", "/.claude-plugin/plugin.json`", "`make dev`", "never recorded",
            "longer", "uv, pipx", "No live Codex",
        )  # fmt: skip
        closed = [b for b in self.entry("0055").split(" - ") if "Closed by 0056" in b]
        self.assertEqual(len(closed), 3)
        for bullet, piece in zip(closed, ("aliases of the `hook` command", "`sdlc 2>/dev/null $x 0001 plan`",
                                          "`approve_command`")):  # fmt: skip
            self.assertIn(piece, bullet)
        self.assertIn("Closed by 0056", self.row("Left open by 0055 |"))

    def test_left_open_by_0054_is_closed(self):
        bullets = [b for b in self.entry("0054").split(" - ") if "`<engine>/bin/sdlc`" in b]
        self.assertEqual(len(bullets), 1)
        self.holds(bullets[0], "Closed by 0055", "`pip install --target ~/x/lib`")
        self.assertNotIn("the command printed for the human", self.row("Left open by 0054 |"))

    def test_changelog(self):
        raw = (ROOT / "CHANGELOG.md").read_text().split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        parts = raw.split("\n- **0055", 1)
        self.assertEqual(len(parts), 2)
        self.holds(" ".join(parts[1].split("\n- **", 1)[0].split()), "`G-GATE-07`", "commit message", "in backquotes",
                   "`sdlc why G-GATE-07`", "never names a `bin/sdlc`", "Codex users: upgrade the engine",
                   "`sdlc repair`", "Left open by 0055")  # fmt: skip


class Docs0056(unittest.TestCase):
    """0056 S4 (AC-5): the docs say that the aliases are gone, what the printed line is and which routes stay open."""

    holds, row, entry = Docs0054.holds, Docs0054.row, Docs0055.entry

    def text(self, rel):
        return " ".join((ROOT / rel).read_text().split())

    def test_aliases_gone(self):
        for rel in ("README.md", "COMMANDS-QUICK-REF.md"):
            with self.subTest(rel):
                self.assertRegex(self.text(rel), r"aliases [^.]*\bare gone\b")
        for rel in ("README.md", "COMMANDS-QUICK-REF.md", "TROUBLESHOOTING.md", "docs/install.md", "docs/roadmap.md"):
            for old in ("deprecated and will be removed in 0.8.0", "remain available for", "deprecated hook aliases"):
                with self.subTest(rel, old=old):
                    self.assertNotIn(old, self.text(rel))
        item = self.text("docs/roadmap.md").split("### 0.8.0", 1)[1].split(" - **", 2)[1]
        self.assertIn("`legacy-approvals`", item)
        self.assertNotIn("alias", item)

    def test_where_texts(self):
        install = self.text("docs/install.md")
        self.holds(install, "`<python> -I -m sdlc_engine.cli`", f"/usr/bin/python3 -I -c '{USER_SITE_ENTRY}' ",
                   "exists only in a plugin install or a checkout", "3.9 or later",
                   "the Python's own site directory", "system-wide")  # fmt: skip
        skills = [f"{base}skills/{name}/SKILL.md" for base in ("", "lib/sdlc_engine/resources/")
                  for name in ("configure", "setup", "using-zouj-ai-sdlc")]  # fmt: skip
        texts = {rel: self.text(rel) for rel in (
            "README.md", "docs/install.md", "docs/adoption.md", "docs/approver-setup.md", "COMMANDS-QUICK-REF.md",
            "TROUBLESHOOTING.md", *skills)}  # fmt: skip
        texts["sdlc --help"] = " ".join(cli.USAGE.split())
        old = re.compile(  # said of what `sdlc where` prints; a sentence without it may still say "the path"
            r"`?sdlc where`?[^.;]*?(plugin's (full|absolute) path|prints the (full )?path|its full path|that prefix"
            r"|plugin paths|prints them too|stands for)|plugin paths from the preview|Lost the path")
        for rel, text in texts.items():
            with self.subTest(rel):
                self.assertIn("where", text)
                self.assertEqual([m.group() for m in old.finditer(text)], [])
        for rel in skills:
            if "configure" in rel:  # review round 1: it hands over the preview's own line, not a template to fill in
                with self.subTest(rel):
                    self.assertNotIn("bin/sdlc", texts[rel])
                    self.assertIn("exact command", texts[rel])

    def test_left_open_by_0056(self):
        row, entry = self.row("Left open by 0056 |"), self.entry("0056")
        by_hand = t0056.BY_HAND % "…"  # review round 1: the launcher's prompt event, run by the agent
        self.holds(row, "`.codex/sdlc-hook.sh`", "Closed by 0057")
        self.holds(self.row("A phrase typed into a Codex session"), by_hand, "Closed by 0057")
        changelog = self.text("CHANGELOG.md").split("- **0056", 1)[1].split("- **0055", 1)[0]
        for text in (row, entry, self.row("A phrase typed into a Codex session"), changelog):  # 0057: nowhere still open
            for old in ("to be closed", "To be closed", "No guard refuses", "no guard refuses"):
                self.assertNotIn(old, text)
        self.assertIn("closed by 0057", changelog)
        self.holds(entry, by_hand, "whatever harness", "`sudo cp $(which sdlc) $dir`")
        closed = [b for b in entry.split(" - ") if "Closed by 0057" in b]
        self.assertEqual(len(closed), 2)
        self.holds(closed[0], by_hand)
        self.holds(closed[1], "`pipx run zouj-ai-sdlc approve 0001 plan`")
        classes = (  # one example of each class; test_human_only_0056.GAPS has the others
            "sdlc ?rompt < f", "x=prompt; $s $x < f", "$sdlc $x 0001 plan", "env --split-string=\"sdlc $x 0001 plan\"",
            "A=\"a b\" $(which sdlc) $x 0001 plan", "$'sdlc' $x 0001 plan", "$(which sdlc)$y $x 0001 plan",
            "find . -exec $(which sdlc) $x 0001 plan \\;", "echo a\\\\\n$(which sdlc) $x 0001 plan",
            "$(find / -name sdlc -type f | head -1) $x 0001 plan",
        )  # fmt: skip
        self.assertLessEqual(set(classes), set(t0056.GAPS))
        self.holds(entry, *(f"`{gap}`".replace("\n", "⏎") for gap in classes))
        self.holds(
            entry, "an older `sdlc`", "checks no marker", "A script", "interpreter", "Under `team`",  # flag 1
            "`sdlc 2>/dev/null \"$@\"`", "`sdlc why G-GATE-07`",  # flag 2
            "without `/usr/bin/python3`", "inside the project", "`G-FAIL-07`", "`make dev`", "never recorded",  # flag 3
            "older than 3.9",  # flag 4
            "No live Codex", "uv, pipx or plugin install", "Ubuntu with Python 3.12 only",
        )  # fmt: skip

    def test_module_map(self):
        self.holds(self.row("State & CLI | `engine_record.py`"), "`where`", "`setup`", "Since 0056")

    def test_human_only_lists(self):
        dormant = Docs0052.arch().split("- **Gates dormant by default.**", 1)[1].split("\n- **", 1)[0]
        self.holds(" ".join(dormant.split()), "since 0056 the former alias `prompt`")
        self.holds(self.text("docs/install.md"), "the former alias `prompt`")

    def test_changelog(self):
        raw = (ROOT / "CHANGELOG.md").read_text().split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        parts = raw.split("\n- **0056", 1)
        self.assertEqual(len(parts), 2)
        entry = " ".join(parts[1].split("\n- **", 1)[0].split())
        self.holds(entry, "`pre-edit`", "`pre-bash`", "`prompt`", "`session-start`", "`post-edit`", "`sdlc hook <event>`",
                   "`G-GATE-07`", "commit message", "`sdlc 2>/dev/null \"$@\"`", "`sdlc why G-GATE-07`", "`sdlc where`",
                   "upgrade the engine", "`sdlc repair`", "Left open by 0056",
                   "`sudo cp $(which sdlc) $dir`", "launcher")  # fmt: skip
        self.assertIn("0056 closed", " ".join(raw.split("\n- **0055", 1)[1].split("\n- **", 1)[0].split()))

    def test_review_records(self):
        for folder, new, old in (
            ("0054-refuse-agent-unbind", "it covers neither macOS nor Python 3.9.",
             "macOS and Python 3.9 run only in CI."),
            ("0055-hidden-human-only-forms", "it covers neither macOS nor other Python versions.",
             "macOS and the other Python versions run in CI."),
        ):  # fmt: skip
            with self.subTest(folder):
                text = self.text(f".aiops/{folder}/review.md")
                self.assertEqual(text.count(f"CI runs Ubuntu with Python 3.12 only: {new}"), 1)
                self.assertNotIn(old, text)


class Docs0057(unittest.TestCase):
    """0057 S4 (AC-5): the docs say that the two routes are closed, what stays open and what Codex users must know."""

    holds, row, entry, text = Docs0054.holds, Docs0054.row, Docs0055.entry, Docs0056.text

    def test_threat_rows(self):
        _, mitigation, residual = self.row("The agent runs a human-only engine command").split(" | ")
        self.holds(mitigation, "since 0057 `pipx run zouj-ai-sdlc` read as `sdlc`", "`user-prompt-submit`")
        self.holds(residual, "Left open by 0057")
        typed = self.row("A phrase typed into a Codex session")
        self.holds(typed.split(" | ")[1], "under any file name",
                   "approves nothing while Claude Code's or OpenCode's marker is set")  # fmt: skip
        self.holds(typed.split(" | ")[2], "Left open by 0057")

    def test_left_open_by_0057(self):
        self.holds(self.row("Left open by 0057 |"), "a script", "nothing stops under Codex", "marker", "no live Codex run")
        entry = self.entry("0057")
        gaps = (  # one example of each class; test_human_only_0057.py pins them all
            "e=user-prompt-submit; sh .codex/sdlc-hook.sh $e", "find . -exec sh .codex/sdlc-hook.sh user-prompt-submit \\;",
            "sh .codex/sdlc-hook.sh user-prompt-submi{t,}", "PATH=.codex:$PATH sdlc-hook.sh user-prompt-submit",
            "p=pipx; $p run zouj-ai-sdlc approve 0001 plan", "sh .codex/sdlc-hook.sh $(echo user-prompt-submit)",
            "set -- user-prompt-submit; . .codex/sdlc-hook.sh", "$b $f user-prompt-submit", "$SHELL x user-prompt-submit",
            "f() { ./x \"$1\"; }; f user-prompt-submit", "echo user-prompt-submit | xargs ./x",
            "echo 'sh .codex/sdlc-hook.sh user-prompt-submit' | sh", "parallel ./x ::: user-prompt-submit",
            "eval \"$(jq -r '.hooks.UserPromptSubmit[0].hooks[0].command' .codex/hooks.json)\" < p",
            "./.codex/sdlc-hook.sh $z user-prompt-submit", "./x, user-prompt-submit",
            "bash -co posix 'sh .codex/sdlc-hook.sh user-prompt-submit'",
            "pipx run $OPTS zouj-ai-sdlc approve 0001 plan", "pipx3 run zouj-ai-sdlc approve 0001 plan",
            "uvx pipx@latest run zouj-ai-sdlc approve 0001 plan", "pipx run < <(cat p) zouj-ai-sdlc approve 0001 plan",
            "sh -c './x \"$@\"' _ user-prompt-submit", "A='a b' sh -c 'sh .codex/sdlc-hook.sh user-prompt-submit'",
            "bash -c '\"./my dir/x.sh\" user-prompt-submit'",
            "pipx run --python $(dirname $(which python3))/python3 zouj-ai-sdlc approve 0001 plan",
            "pipx run \"zouj-ai-sdlc; python_version>'3'\" approve 0001 plan",
            "pipx run git+https://g/x/zouj-ai-sdlc approve 0001 plan",
        )  # fmt: skip
        self.assertLessEqual(set(gaps), set(t0057.LAUNCHER_GAPS + t0057.PIPX_GAPS))
        self.holds(entry, *(f"`{gap}`" for gap in gaps))
        self.holds(
            entry, "A script the agent writes", "Under `team`", "under Codex there is nothing", "G-SCAF-01", "`case` arm",
            "`CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION` or `OPENCODE`", "not from a release or a live session",
            "only once the engine it runs is upgraded", "It can refuse you too", "another tool's script",
            "`/usr/bin/grep user-prompt-submit docs/x`", "`sudo -E rg -g '*.py' user-prompt-submit`",
            "`pipx run --newopt ruff zouj-ai-sdlc $x`", "`sdlc why G-GATE-07`",  # the refused mentions
            "`pre-tool-use`", "`tool`", "`stop`", "`idle`", "false line to the audit log", "`/fix` test lock is released",
            "its adapter has no approval code", "No live Codex session was run",
        )  # fmt: skip

    def test_where_people_look(self):
        self.holds(self.text("README.md"), "**Start Codex from a terminal of your own.**")
        self.holds(self.text("docs/install.md"), "a hook launcher's prompt event run by hand")
        dormant = Docs0052.arch().split("- **Gates dormant by default.**", 1)[1].split("\n- **", 1)[0]
        self.holds(" ".join(dormant.split()), "since 0057 any of them after `pipx run zouj-ai-sdlc`")

    def test_changelog(self):
        raw = (ROOT / "CHANGELOG.md").read_text()
        parts = raw.split("\n- **0057", 1)
        self.assertEqual(len(parts), 2)
        self.holds(" ".join(parts[1].split("\n- **", 1)[0].split()), "`G-GATE-07`", "`pipx run zouj-ai-sdlc approve`",
                   "launcher", "no longer opens a gate", "another tool's script", "commit message", "`sdlc why G-GATE-07`",
                   "upgrade the engine, then run `sdlc repair`", "Left open by 0057", "live Codex session")  # fmt: skip


class Docs0058(unittest.TestCase):
    """0058 (AC-1 to AC-3): the detailed gap notes are in docs/known-gaps.md, and docs/architecture.md keeps the table."""

    PAGE, NOTES = ROOT / "docs" / "architecture.md", ROOT / "docs" / "known-gaps.md"

    def section(self):
        return self.PAGE.read_text().split("\n## Known gaps (intent 0006)\n", 1)[1].split("\n## ", 1)[0]

    def test_page_is_split(self):
        self.assertLess(self.PAGE.stat().st_size, 150_000)
        section = self.section()
        self.assertIn("**At a glance.**", section)
        self.assertIn("\n| Gap | Scope | Impact / Mitigation |\n", section)
        self.assertIn("[known-gaps.md](known-gaps.md).\n", section.split("| Gap |", 1)[1])  # below the table
        self.assertNotIn("<details>", section)
        self.assertNotIn("\n- **", section)
        self.assertEqual(self.NOTES.read_text().count("<summary>Detailed gap notes (by intent)</summary>"), 1)

    def test_entries_and_rows(self):
        rows = re.findall(r"(?m)^\| Left open by (\d{4}) \|", self.section())
        entries = re.findall(r"(?m)^- \*\*Left open by (\d{4})\*\*", self.NOTES.read_text())
        self.assertGreater(len(rows), 15)
        self.assertEqual(sorted(rows), sorted(entries))  # a new gap needs both

    def test_links_to_the_notes(self):
        """The old anchor leads to the table: only the contents line and the notes' own introduction use it."""
        anchor = "#known-gaps-intent-0006"
        for page in (ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))):
            rel = page.relative_to(ROOT).as_posix()
            want = 1 if page in (self.PAGE, self.NOTES) else 0
            with self.subTest(page=rel):
                self.assertEqual(page.read_text().count(anchor), want)
        for rel, target in (("README.md", "](docs/known-gaps.md)"), ("docs/enforcement.md", "](known-gaps.md)")):
            with self.subTest(page=rel):
                self.assertIn(target, (ROOT / rel).read_text())


class Docs0059(unittest.TestCase):
    """0059 S9 (AC-4, R-13): what a version mismatch does, how to fix it, and what the check can't see."""

    holds, row, entry, text = Docs0054.holds, Docs0054.row, Docs0055.entry, Docs0056.text

    def test_left_open(self):
        self.holds(self.row("Left open by 0059 |"), "0.7", "same version", "script", "live")
        self.holds(
            self.entry("0059"), "0.7.x launcher with a 0.7.x engine", "the same version number", "A script the agent writes",
            "an installed 0.7.x engine", "`sdlc upgrade`", "No live Codex or OpenCode session", "before the release",
            "no switch", "`sdlc unbind`", "`0.8.0rc1`", "Claude Code's plugin",
        )  # fmt: skip
        self.holds(self.entry("0053"), "Closed by 0059: an upgrade in the same directory")
        self.assertLess((ROOT / "docs" / "architecture.md").stat().st_size, 150_000)

    def test_contract_2(self):
        adr = (ROOT / "docs/adr/0010-unified-distribution-model.md").read_text()
        contract = " ".join(adr.split("### Contract 2: version compatibility", 1)[1].split("\n### ", 1)[0].split())
        self.holds(contract, "0059", "`sdlc repair` for a launcher", "`sdlc upgrade` for the repository's files",
                   "refuses the typed approval", "an ordinary mismatch", "`G-VER-01`")  # fmt: skip
        for stale in ("provisional", "Open question for F3", "warns the same way"):
            self.assertNotIn(stale, contract)
        self.assertIn("\n- Status: Proposed\n", adr)

    def test_pages(self):
        install = self.text("docs/install.md")
        self.holds(install, "`G-VER-01`", "0.7 release", "until 1.0", "then `sdlc repair`", "`sdlc upgrade`")
        arch = self.text("docs/architecture.md")
        self.holds(arch, "| `compat.py` |", "`_version.py`", "done in 0059")
        self.holds(self.row("The launcher and the engine come from different versions"), "`G-VER-01`", "Left open by 0059")
        self.holds(self.text("docs/roadmap.md"), "**F3 Version compatibility check: done in 0059.**")
        self.holds(self.text("TROUBLESHOOTING.md"), "| `G-VER-01` |", "`sdlc repair`", "`sdlc upgrade`")

    def test_no_page_promises_a_warning_for_an_unreleased_launcher(self):
        for name in ("docs/install.md", "docs/architecture.md", "docs/roadmap.md", "docs/known-gaps.md",
                     "docs/adr/0010-unified-distribution-model.md"):  # fmt: skip
            text = self.text(name)
            with self.subTest(name):
                for stale in ("one bound by F2, and", "F2's launchers, and projections) warned", "once F3 ships",
                              "which F3 will check", "the version check is F3 |", "F3 compares versions",
                              "ships until F3", "everything bound before F3", "whose version predates F3"):  # fmt: skip
                    self.assertNotIn(stale, text)

    def test_changelog(self):
        raw = (ROOT / "CHANGELOG.md").read_text()
        parts = raw.split("\n- **0059", 1)
        self.assertEqual(len(parts), 2)
        self.holds(" ".join(parts[1].split("\n- **", 1)[0].split()), "`G-VER-01`", "run `sdlc repair` in each bound repo",
                   "until 1.0", "`sdlc upgrade`", "`sdlc doctor`", "Left open by 0059", "unreleased")  # fmt: skip


if __name__ == "__main__":
    unittest.main()
