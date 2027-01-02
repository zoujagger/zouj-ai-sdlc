"""`sdlc` CLI: init (non-destructive scaffold), new/draft/use/status/validate, lock/unlock."""

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import INTENT, RepoCase, architecture, git

DEFAULTS = "lib/sdlc_engine/resources/defaults"  # the shipped lists' one source (0051), relative to the checkout

class CliSurface(unittest.TestCase):
    def test_registry_0034(self):
        import contextlib
        import io
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli

        expected = {
            "status", "next", "new", "draft", "use", "validate", "approve", "close", "lock", "unlock",
            "legacy-approvals", "init", "doctor", "setup", "feedback", "why", "where", "list-installed",
            "repair", "upgrade", "uninstall", "bind", "unbind",
        }
        self.assertEqual(set(cli.COMMANDS), expected)
        for verb in ("implement", "review", "pr"):
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(cli.main([verb]), 1)
            self.assertIn("unknown command", error.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--help"]), 0)
        self.assertNotIn("deprecated", out.getvalue().lower())  # 0056: the hook aliases are gone
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["not-a-command"]), 1)
        self.assertIn("unknown command", err.getvalue())

    def test_registry_0035(self):
        """0035 R-12 (AC-5): the projection ledger adds no command and no option; the surface stays at 23."""
        import contextlib
        import io
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli

        self.assertEqual(len(cli.COMMANDS), 23)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["--help"])
        for line in (
            "  bind <harness> [--dry-run]",
            "  unbind <harness>  ",
            "  repair [--dry-run] [--yes]",
            "  upgrade [--dry-run] [--yes]",
            "  list-installed  ",
            "  uninstall [--yes]",
        ):
            self.assertIn(line, out.getvalue())
        for args in (["bind", "codex", "--yes"], ["unbind", "codex", "--dry-run"], ["projections"]):
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(args), 1, args)

    def test_bind_command_argument_and_exit_contracts(self):
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli

        self.assertIn("bind", cli.COMMANDS)
        self.assertEqual(cli.main(["bind", "unknown"]), 1)
        self.assertEqual(cli.main(["bind", "claude", "--bad"]), 1)
        self.assertEqual(cli.main(["bind", "claude", "--dry-run", "--dry-run"]), 1)

    def test_unbind_command_argument_and_exit_contracts(self):
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli

        self.assertIn("unbind", cli.COMMANDS)
        self.assertEqual(cli.main(["unbind"]), 1)
        self.assertEqual(cli.main(["unbind", "unknown"]), 1)
        self.assertEqual(cli.main(["unbind", "claude", "--dry-run"]), 1)

    VERSION = json.loads((Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json").read_text())["version"]

    @staticmethod
    def _main(args):
        import contextlib
        import io

        from helpers import ROOT  # noqa: F401  (puts lib/ on sys.path)
        from sdlc_engine import cli

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(args)
        return code, out.getvalue(), err.getvalue()

    def test_version_flag(self):
        """0043 S1 (AC-1): `--version` and `-V`, as the first argument, print one line and exit 0; later arguments
        are ignored."""
        for args in (["--version"], ["-V"], ["--version", "extra"], ["-V", "status"]):
            with self.subTest(args=args):
                self.assertEqual(self._main(args), (0, f"zouj-ai-sdlc {self.VERSION}\n", ""))

    def test_version_unreadable(self):
        """0043 S1 (R-3): an unreadable version is one stderr line and exit 1, never a traceback."""
        from unittest import mock

        from sdlc_engine import cli

        for error in (FileNotFoundError("plugin.json"), KeyError("version"), ValueError("bad JSON")):
            with self.subTest(error=type(error).__name__), mock.patch.object(cli, "plugin_version", side_effect=error):
                code, out, err = self._main(["--version"])
                self.assertEqual((code, out), (1, ""))
                self.assertTrue(err.startswith("sdlc: cannot read the engine version ("), err)
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertNotIn("Traceback", err)

    def test_version_outside_a_repo(self):
        """0043 S1 (AC-2): the clone's bin/sdlc answers the same outside any git repository and in a repo without
        .aiops/, and creates nothing."""
        import sys

        from helpers import SDLC

        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "plain"
            repo = Path(tmp) / "repo"
            plain.mkdir()
            repo.mkdir()
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            for where in (plain, repo):
                before = sorted(p.relative_to(where) for p in where.rglob("*"))
                for flag in ("--version", "-V"):
                    with self.subTest(where=where.name, flag=flag):
                        r = subprocess.run([sys.executable, SDLC, flag], cwd=where, capture_output=True, text=True)
                        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, f"zouj-ai-sdlc {self.VERSION}\n", ""))
                self.assertEqual(sorted(p.relative_to(where) for p in where.rglob("*")), before)

    def test_help_lists_the_version_flag(self):
        """0043 S2 (AC-4): `--help` lists `--version, -V`, the public command count stays 23, and the flag after a
        command isn't read as the version flag."""
        import sys

        from helpers import SDLC

        code, out, _err = self._main(["--help"])
        self.assertEqual(code, 0)
        self.assertRegex(out, r"(?m)^  --version, -V +print the engine version")
        self.assertEqual(len(Docs.public_commands()), 23)
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            (repo / ".aiops").mkdir()
            r = subprocess.run([sys.executable, SDLC, "status", "--version"], cwd=repo, capture_output=True, text=True)
            self.assertNotIn(f"zouj-ai-sdlc {self.VERSION}", r.stdout + r.stderr)


class CliHooks(unittest.TestCase):
    def test_canonical_dispatch_only(self):
        import contextlib
        import io
        import sys
        from unittest.mock import patch

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli, cli_hooks

        events = ("pre-edit", "pre-bash", "prompt", "session-start", "post-edit")
        for event in events:
            with self.subTest(event=event), patch.object(cli_hooks, "dispatch", return_value=7) as dispatch:
                self.assertEqual(cli.main(["hook", event]), 7)
                dispatch.assert_called_once_with(event)
            with self.subTest(alone=event), patch.object(cli_hooks, "dispatch", return_value=7) as dispatch:
                with contextlib.redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(cli.main([event]), 1)  # 0056: an unknown command
                self.assertIn(f"unknown command {event!r}", error.getvalue())
                dispatch.assert_not_called()


class Init(RepoCase):
    def test_review_policy(self):
        from helpers import ROOT

        for path in (ROOT / "REVIEW.md", ROOT / "templates/scaffold/REVIEW.md"):
            with self.subTest(path=path):
                policy = path.read_text()
                self.assertNotIn("/zouj-ai-sdlc:", policy)
                self.assertIn("Run `sdlc draft <id> review`", policy)
                self.assertIn("Record recurring findings in the project lessons.", policy)

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")

    def test_wire_refuses_unsafe_recipes(self):
        """0009 S4 (AC-19): wire takes a {target: command} dict and refuses any value that could break out of
        its recipe line, whatever its source."""
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli

        stub = '\t@echo "[test] not configured - edit Makefile"\n'
        src, wired = cli.wire(stub, {"test": "npm run test"})
        self.assertEqual((src, wired), ("\tnpm run test\n", ["test"]))
        for bad in ("npm test\n\trm -rf ~", "\tnpm test", "@npm test", "-npm test", "npm\x1btest", "", "a\rb"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                cli.wire(stub, {"test": bad})
        with self.assertRaises(ValueError):
            cli.wire(stub, {"deploy": "make it so"})  # only the five contract targets

    def test_preset_wiring_bytes_unchanged(self):
        """0009 S4 (AC-20): a preset wired through the new API hashes as the released Makefile+<stack> entries, so
        repos wired by beta.1 stay `current`."""
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
        from sdlc_engine import cli, lifecycle

        entry = lifecycle.history()[lifecycle.history_key()]
        template = (cli.TEMPLATES / "scaffold" / "Makefile").read_text()
        for stack in cli.STACKS:
            wired = cli.wire(template, cli.preset_recipes(stack))[0].encode()
            self.assertEqual(lifecycle.sha256_bytes(lifecycle.normalize(wired)), entry[f"Makefile+{stack}"], stack)
            text = (cli.TEMPLATES / "stacks" / f"{stack}.recipes").read_text()
            self.assertEqual(cli.parse_recipes(text), cli.preset_recipes(stack))

    def test_scaffolds_without_overwriting(self):
        (self.root / "Makefile").write_text("mine:\n\techo keep\n")
        r = self.run_sdlc("init", "--with", "all")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.root / "Makefile").read_text(), "mine:\n\techo keep\n")
        self.assertIn("Kept existing", r.stdout)
        for rel in (
            ".aiops/README.md",
            ".aiops/config.json",
            ".aiops/state",
            "REVIEW.md",
            "CLAUDE.md",
            ".github/workflows/aiops-gates.yml",
            "ops/bands.yaml",
        ):
            self.assertTrue((self.root / rel).exists(), rel)
        self.assertIn(".aiops/state/", (self.root / ".gitignore").read_text())
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)  # idempotent
        self.assertEqual((self.root / ".gitignore").read_text().count(".aiops/state/"), 1)

    def test_stack_preset_wires_the_makefile(self):
        r = self.run_sdlc("init", "--with", "all", "--stack", "python")
        self.assertIn("wired format, lint, typecheck, test, build", r.stdout)
        self.assertIn("pytest -q", (self.root / "Makefile").read_text())

    def test_agent_init_force_keeps_human_owned_files(self):
        from helpers import ROOT

        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        owned = {
            ".aiops/config.json": '{"profile": "strict", "approval_key_policy": "sk", "main_branch": "trunk"}\n',
            ".claude/settings.json": '{"permissions": {"deny": ["Read(./x)"]}}\n',
            ".github/CODEOWNERS": "/.aiops/ @owner\n",
            ".github/workflows/aiops-gates.yml": "# customised\n",
        }
        for rel, text in owned.items():
            (self.root / rel).write_text(text)
        (self.root / "docs" / "ai-usage-policy.md").write_text("mine\n")  # a doc the agent may write
        r = self.run_sdlc("init", "--with", "all", "--force", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel, text in owned.items():
            self.assertEqual((self.root / rel).read_text(), text, rel)  # untouched under the agent
            self.assertIn(rel, r.stdout)  # listed for the human
        self.assertIn("your own terminal", r.stdout)
        self.assertNotEqual((self.root / "docs" / "ai-usage-policy.md").read_text(), "mine\n")  # the rest is reset
        r = self.run_sdlc("init", "--with", "all", "--force")  # a human: as before
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("strict", (self.root / ".aiops" / "config.json").read_text())
        # nothing tells the agent to run --force: doctor's Makefile fix and the docs
        (self.root / "Makefile").write_text('test:\n\t@echo "[test] not configured - edit Makefile"\n')
        self.assertNotIn("--force", self.run_sdlc("doctor").stdout)
        self.assertNotIn("--force", (ROOT / "TROUBLESHOOTING.md").read_text())

    def test_agent_init_force_never_writes_what_the_guard_blocks(self):
        """Review 0003 round 6 MEDIUM: under the agent, --force writes no more than the agent's own Write could."""
        self.assertEqual(self.run_sdlc("init", "--with", "all", "--stack", "python").returncode, 0)
        extra = self.root / ".aiops" / "config" / "protected-paths"
        extra.write_text(extra.read_text() + "Makefile the wired contract is human-owned here\n")
        kept = {
            "Makefile": (self.root / "Makefile").read_text(),  # repo-protected, wired
            "governance/managed-settings.example.json": '{"mine": true}\n',  # default protected-paths
            "CLAUDE.md": "mine\n",  # read-only lock (no intent)
            "scripts/check-bands.py": "# mine\n",
        }  # code under the lock
        for rel, text in kept.items():
            (self.root / rel).write_text(text)
        r = self.run_sdlc("init", "--with", "all", "--force", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel, text in kept.items():
            self.assertEqual((self.root / rel).read_text(), text, rel)
            self.assertIn(rel, r.stdout)  # listed for the human
        self.assertIn("pytest -q", (self.root / "Makefile").read_text())  # still wired: make check is real

    def test_agent_init_force_keeps_protected_paths_when_unlocked(self):
        """Review 0003 round 7 MEDIUM: protected paths are kept by their own rule, not only through the lock."""
        self.assertEqual(self.run_sdlc("init", "--with", "all", "--stack", "python").returncode, 0)
        cfg = self.root / ".aiops" / "config.json"
        cfg.write_text(json.dumps({**json.loads(cfg.read_text()), "lock_when_idle": False}) + "\n")  # code unlocked
        extra = self.root / ".aiops" / "config" / "protected-paths"
        extra.write_text(extra.read_text() + "Makefile the wired contract is human-owned here\n")
        kept = {
            "Makefile": (self.root / "Makefile").read_text(),
            "governance/managed-settings.example.json": '{"mine": true}\n',
        }
        for rel, text in kept.items():
            (self.root / rel).write_text(text)
        (self.root / "CLAUDE.md").write_text("mine\n")  # unlocked, unprotected: reset
        r = self.run_sdlc("init", "--with", "all", "--force", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        for rel, text in kept.items():
            self.assertEqual((self.root / rel).read_text(), text, rel)
            self.assertIn(rel, r.stdout)
        self.assertNotEqual((self.root / "CLAUDE.md").read_text(), "mine\n")

    def test_scaffold_offers_the_plugin(self):
        before = json.loads(
            (Path(__file__).resolve().parents[1] / "templates" / "scaffold" / ".claude" / "settings.json").read_text()
        )["permissions"]["deny"]
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        settings = json.loads((self.root / ".claude" / "settings.json").read_text())
        from helpers import ROOT

        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        self.assertEqual(
            settings["extraKnownMarketplaces"]["zouj"]["source"],  # pinned to this release
            {"source": "github", "repo": "zoujagger/zouj-ai-sdlc", "ref": f"v{version}"},
        )
        self.assertIs(settings["enabledPlugins"]["zouj-ai-sdlc@zouj"], True)
        self.assertEqual(settings["permissions"]["deny"], before)  # deny rules unchanged
        readme, security = (ROOT / "README.md").read_text(), (ROOT / "SECURITY.md").read_text()
        self.assertIn(f"/plugin marketplace add zoujagger/zouj-ai-sdlc@v{version}", readme)
        self.assertIn(f'"ref": "v{version}"', readme)
        for doc in (readme, security):  # the trust model, stated
            self.assertIn("trusts github.com/zoujagger/zouj-ai-sdlc at that ref", doc)
        self.assertNotIn("allow", settings["permissions"])  # no permission is granted

    def test_scaffold_pins_and_protects(self):
        from helpers import ROOT

        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        settings = json.loads((self.root / ".claude" / "settings.json").read_text())
        self.assertIn("Read(./.env)", settings["permissions"]["deny"])
        self.assertIn("Read(./**/*.pem)", settings["permissions"]["deny"])
        gates = (self.root / ".github" / "workflows" / "aiops-gates.yml").read_text()
        self.assertIn(f"ZOUJ_SDLC_REF: v{version}", gates)
        self.assertIn("--base", gates)
        for wf in sorted((self.root / ".github" / "workflows").glob("claude*.yml")):
            text = wf.read_text()
            self.assertIn(f"ZOUJ_SDLC_REF: v{version}", text, wf.name)
            self.assertIn("--plugin-dir", text, wf.name)
            self.assertNotIn("plugin_marketplaces", text, wf.name)
        leftovers = [
            p
            for p in self.root.rglob("*")
            if p.is_file() and ".git/" not in str(p) and "__ZOUJ_SDLC_REF__" in p.read_text(errors="replace")
        ]
        self.assertEqual(leftovers, [])
        cfg = json.loads((self.root / ".aiops" / "config.json").read_text())
        self.assertNotIn("require_signed_approvals", cfg)  # 0029: no signing key in the scaffold
        for name in ("allowed-signers", "legacy-approvals"):  # 0029: no longer scaffolded
            self.assertFalse((self.root / ".aiops" / "config" / name).exists(), name)
        owners = (self.root / ".github" / "CODEOWNERS").read_text()
        self.assertRegex(owners, r"/\.aiops/config\.json\s+@your-org/maintainers")
        self.assertRegex(owners, r"(?m)^/\.github/\s+@")
        self.assertRegex(owners, r"(?m)^/\.claude/\s+@")

    def test_agent_force_ignores_lock_env(self):
        """0005 S3 (gap 5): an inline SDLC_HOOK_PROFILE / AIOPS_INTENT can't lift the lock for the agent's --force."""
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        mk = self.root / "Makefile"
        mk.write_text(mk.read_text() + "# ours\n")  # no active intent: code is locked
        for env in ({"SDLC_HOOK_PROFILE": "spike"}, {"AIOPS_INTENT": "0009"}):
            r = self.run_sdlc("init", "--with", "all", "--force", env={"CLAUDECODE": "1", **env})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue(mk.read_text().endswith("# ours\n"), env)
            self.assertIn("Makefile", r.stdout)

    def test_unknown_stack_fails(self):
        self.assertEqual(self.run_sdlc("init", "--with", "all", "--stack", "cobol").returncode, 1)

    def test_scaffold_gate_verifies_base(self):
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        gates = (self.root / ".github" / "workflows" / "aiops-gates.yml").read_text()
        self.assertIn('git rev-parse -q --verify "${BASE_SHA}^{commit}"', gates)
        self.assertIn("exit 1", gates)


class Lifecycle(RepoCase):
    def test_review_draft_guidance(self):
        from helpers import PLAN, SPEC

        self.write("intent", INTENT)
        blocked = self.run_sdlc("draft", "0001", "review")
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("plan.md is not approved", blocked.stderr)
        self.approve("intent")
        for kind, template in (("spec", SPEC), ("plan", PLAN.replace("[ ]", "[x]"))):
            line = f".aiops/{self.d.name}/{kind}.md"
            self.assertEqual(self.run_sdlc("draft", "0001", kind).stdout, f"Created {line} from the template.\n")
            self.assertEqual(self.run_sdlc("draft", "0001", kind).stdout, f"{line} already exists\n")
            self.write(kind, template)
            self.approve(kind)
        path = self.d / "review.md"
        created = self.run_sdlc("draft", "0001", "review")
        original = path.read_bytes()
        self.assertNotIn(b"/zouj-ai-sdlc:", original)
        repeat = self.run_sdlc("draft", "0001", "review")
        self.assertEqual(path.read_bytes(), original)
        for result, hint in ((created, "Review the changes for intent 0001 and record the verdict in review.md."),
                             (repeat, "sdlc status 0001")):
            with self.subTest(hint=hint):
                self.assertEqual((result.returncode, result.stderr), (0, ""))
                self.assertIn(hint, result.stdout)
        self.assertIn(f"Created .aiops/{self.d.name}/review.md from the template.", created.stdout)

    def check_hint(self, state, hint, actor="agent", steps=(0, 0), *, detail=None):
        with self.subTest(hint=hint, state=state):
            data = json.loads(self.run_sdlc("status", "0001", "--json").stdout)
            self.assertEqual((data["id"], data["state"], data["waiting_on"]), ("0001", state, actor))
            self.assertEqual(data["steps"], list(steps))
            self.assertEqual(data["next"], hint)
            from contextlib import redirect_stdout
            from io import StringIO

            from sdlc_engine import cli

            self.assertEqual(set(data), set("id dir state name detail next waiting_on steps open_questions deviations gates".split()))
            self.assertEqual(self.run_sdlc("next", "0001").stdout.strip(), hint)
            self.assertIn(f"· Next: {hint}\n", self.run_sdlc("status", "0001").stdout)
            for args in ([], ["--json"]):
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(cli.cmd_status(self.root, args), 0)
                if args:
                    row = json.loads(output.getvalue())[0]
                    if detail is not None:
                        for surface, payload in (("object", data), ("array", row)):
                            with self.subTest(surface=surface):
                                self.assertEqual(payload["detail"], detail)
                    self.assertEqual(row, data)
                else:
                    self.assertIn(f"| {hint} |\n", output.getvalue())

    def prepare_table(self):
        git(self.root, "switch", "-qc", "work")
        (self.d.parent / "0002-other").mkdir()

    def test_execution_and_review_hints(self):
        from helpers import PLAN, REVIEW

        self.prepare_table()
        self.to_execution()
        action = "Implement the approved plan for intent 0001."
        from sdlc_engine import artifacts as A

        empty = re.sub(r"(?m)^- .*", "", (self.d / "plan.md").read_text())
        self.write("plan", re.sub(r"approved-sha256: .*", "approved-sha256: " + A.approval_hash("plan", empty), empty))
        self.check_hint(4, action)
        self.write("plan", PLAN.replace("tenant check", "/zouj-ai-sdlc:literal").replace("[ ]", "[x]", 1))
        self.approve("plan")
        self.check_hint(4, action, steps=(1, 2))
        self.assertIn("/zouj-ai-sdlc:literal", self.run_sdlc("status", "0001").stdout)
        plan = self.d / "plan.md"
        plan.write_text(plan.read_text().replace("[ ]", "[x]"))
        self.check_hint(5, "Run sdlc draft 0001 review, then review the changes for intent 0001 and record the verdict in review.md.", steps=(2, 2))
        for verdict in ("", "CHANGES_REQUESTED"):
            self.write("review", REVIEW.replace("{verdict}", verdict))
            self.check_hint(5, "Fix the findings for intent 0001, then review the changes again and update review.md.", steps=(2, 2))
        self.write("review", REVIEW.replace("{commit}", git(self.root, "rev-parse", "HEAD")))
        self.check_hint(5, "Open or update the pull request for intent 0001. A human reviews it and decides whether to merge.", "human", (2, 2))
        (self.root / "README.md").write_text("dirty")
        self.check_hint(5, "Review the current HEAD for intent 0001 and update review.md.", steps=(2, 2))
        git(self.root, "add", ".aiops")
        git(self.root, "commit", "-qm", "review")
        git(self.root, "branch", "-f", "main")
        self.check_hint(6, "No further action. Triage alerts as they arise.", steps=(2, 2))

    def test_gate_hints(self):
        self.prepare_table()
        from helpers import PLAN, SPEC

        self.write("intent", "---\nstatus: Closed\n---\n")
        self.check_hint(0, "No further action. To start another intent, run sdlc new <slug>.")
        (self.d / "intent.md").unlink()
        for state, (kind, template) in enumerate(zip(("intent", "spec", "plan"), (INTENT, SPEC, PLAN)), 1):
            missing = "Restore intent.md for intent 0001 and run sdlc validate 0001."
            self.check_hint(state, missing if state == 1 else f"sdlc draft 0001 {kind}")
            self.write(kind, template)
            command = f"sdlc approve 0001 {kind} in your terminal."
            self.check_hint(state, "Human review required. Request changes or run " + command, "human")
            self.approve(kind)
            path = self.d / f"{kind}.md"
            approved = path.read_text()
            path.write_text(approved.replace("id: 0001", "id: 0002"))
            self.check_hint(
                state,
                "Correct the artifact ID to 0001 and run sdlc validate 0001.",
                "human",
                detail=(
                    f"{kind}.md is drafted (id 0002 does not match the folder {self.d.name}); "
                    "waiting for human sign-off"
                ),
            )
            path.write_text(approved.replace("## ", "Changed\n## ", 1))
            self.check_hint(state, "Human re-approval required. Review the changes and run " + command, "human")
            path.write_text(approved)

    def test_prompt_approval_refused_on_repo_local_config(self):
        """0029: the repo-local config check runs in every profile, before any git of the approval."""
        from helpers import git

        self.write("intent", INTENT)
        git(self.root, "config", "--local", "core.fsmonitor", "/tmp/x.sh")
        payload = json.dumps(
            {"prompt": "Intent Approved 0001", "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"}
        )
        r = self.run_sdlc("hook", "prompt", stdin=payload, env={"CLAUDECODE": "1"})
        ctx = json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("NOT opened", ctx)
        self.assertIn("repo-local git config sets core.fsmonitor", ctx)
        self.assertIn("git config --local --unset", ctx)

    def test_validate_scope_size_exit_codes(self):
        """0011 S1: 6 ACs warn (exit 0), 9 ACs in a Draft spec fail (exit 1)."""
        from helpers import SPEC

        two = (
            "- **AC-1**: Given contacts, when exporting, then a CSV is returned.\n"
            "- **AC-2**: Given another tenant, when exporting, then 403."
        )
        for n, code, line in (
            (6, 0, "! .aiops/0001-csv-export/spec.md: `## Acceptance criteria` has 6 criteria"),
            (9, 1, "✗ .aiops/0001-csv-export/spec.md: Spec exceeds maximum of 8 acceptance criteria"),
        ):
            acs = "\n".join(f"- **AC-{i}**: Given case {i}, when acting, then outcome {i}." for i in range(1, n + 1))
            self.write("spec", SPEC.replace(two, acs))
            r = self.run_sdlc("validate", "0001")
            self.assertEqual(r.returncode, code, r.stdout)
            self.assertIn(line, r.stdout)

    def test_draft_spec_adds_domain_dsl_when_active(self):
        """0012 S4 (AC-4): while the dsl part is active, the spec draft has `## Domain DSL` before `## Data model`."""
        self.write("intent", INTENT)
        self.assertEqual(self.run_sdlc("approve", "1", "intent").returncode, 0)
        self.assertEqual(self.run_sdlc("draft", "0001", "spec").returncode, 0)
        self.assertNotIn("## Domain DSL", (self.d / "spec.md").read_text())  # inactive: the template as it is
        (self.d / "spec.md").unlink()
        (self.root / "domain").mkdir()
        (self.root / "domain" / "user.py").write_text("class User: ...\n")  # 0013: a bare domain/ isn't the part
        self.assertEqual(self.run_sdlc("draft", "0001", "spec").returncode, 0)
        self.assertNotIn("## Domain DSL", (self.d / "spec.md").read_text())
        (self.d / "spec.md").unlink()
        (self.root / "domain" / "order.dsl.json").write_text("{}")
        self.assertEqual(self.run_sdlc("draft", "0001", "spec").returncode, 0)
        text = (self.d / "spec.md").read_text()
        self.assertIn("## Domain DSL", text)
        self.assertLess(text.index("## Domain DSL"), text.index("## Data model"))
        self.assertLess(text.index("## API contracts"), text.index("## Security"))  # the rest keeps its order
        r = self.run_sdlc("validate", "0001")
        self.assertIn("Domain DSL", r.stdout)  # the placeholder doesn't satisfy the check

    def test_validate_rejects_empty_base(self):
        self.write("intent", INTENT)
        for args in (["--base", ""], ["--base"]):
            r = self.run_sdlc("validate", "--all", "--ci", *args)
            self.assertEqual(r.returncode, 1, (args, r.stdout, r.stderr))
            self.assertIn("--base", r.stdout + r.stderr)

    def test_codeowners_is_a_recommendation(self):
        """0029: with `strict` gone, no profile requires CODEOWNERS on /.aiops/; doctor recommends it once."""
        cfg = self.root / ".aiops" / "config.json"
        owners = self.root / ".github" / "CODEOWNERS"
        owners.parent.mkdir(parents=True, exist_ok=True)
        for profile in ("solo", "team"):
            cfg.write_text(json.dumps({"profile": profile, "require_signed_approvals": False}))
            owners.write_text("/src/ @someone\n")  # doesn't cover /.aiops/
            r = self.run_sdlc("doctor")
            self.assertIn("! CODEOWNERS covers /.aiops/ (recommended)", r.stdout, profile)
            self.assertIn("/.aiops/ @", r.stdout)  # the fix names the line to add
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual(r.stdout.count("CODEOWNERS covers /.aiops/"), 1, profile)
            owners.write_text("/.aiops/ @owner\n")
            self.assertIn("✓ CODEOWNERS covers /.aiops/", self.run_sdlc("doctor").stdout, profile)

    def test_doctor_checks_repo_local_config(self):
        """0029: with signing gone, doctor still flags the repo-local keys an approval refuses."""
        from helpers import git

        r = self.run_sdlc("doctor")
        self.assertIn("✓ repo-local git config holds only basics", r.stdout)
        for key, value in (("gpg.format", "openpgp"), ("core.fsmonitor", "/tmp/x.sh")):
            git(self.root, "config", "--local", key, value)
            r = self.run_sdlc("doctor")
            self.assertIn(f"✗ repo-local git config sets {key}", r.stdout)
            self.assertEqual(r.returncode, 1)
            git(self.root, "config", "--local", "--unset", key)

    def test_new_draft_status_validate(self):
        shutil.rmtree(self.d)
        r = self.run_sdlc("new", "csv-export", "--title", "CSV export")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("feat/0001-csv-export", r.stdout)
        self.assertTrue((self.d / "intent.md").is_file())
        self.assertEqual(self.run_sdlc("draft", "0001", "spec").returncode, 1)  # intent not approved
        st = json.loads(self.run_sdlc("status", "--json").stdout)
        self.assertEqual((st["state"], st["waiting_on"]), (1, "human"))
        self.assertEqual(self.run_sdlc("validate").returncode, 0)  # template is structurally valid
        self.write("intent", INTENT)
        self.assertEqual(self.run_sdlc("approve", "1", "intent").returncode, 0)
        self.assertEqual(self.run_sdlc("draft", "0001", "spec").returncode, 0)
        self.assertIn("2 SPECIFICATION", self.run_sdlc("status").stdout)

    def test_status_table_without_active_intent(self):
        self.write("intent", INTENT)
        self.run_sdlc("new", "other")
        (self.root / ".aiops" / "state" / "active").unlink()
        from helpers import git

        git(self.root, "switch", "-qc", "chore/x")
        out = self.run_sdlc("status").stdout
        self.assertIn("| 0001-csv-export | 1 BRAINSTORMING", out)
        self.assertIn("| 0002-other |", out)

    def test_validate_ci_fails_on_agent_authored_approval(self):
        from helpers import git
        from sdlc_engine import artifacts as A

        self.write("intent", INTENT)
        text = (self.d / "intent.md").read_text()
        (self.d / "intent.md").write_text(
            A.set_fields(
                text, {"status": "Approved", "approved-by": "bot", "approved-sha256": A.approval_hash("intent", text)}
            )
        )
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "intent", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
        self.assertEqual(self.run_sdlc("validate", "--all").returncode, 0)
        r = self.run_sdlc("validate", "--all", "--ci")
        self.assertEqual(r.returncode, 1)
        self.assertIn("not an approval commit", r.stdout)

    def test_lock_is_agent_settable_but_only_human_releasable(self):
        self.assertEqual(self.run_sdlc("lock", env={"CLAUDECODE": "1"}).returncode, 0)
        self.assertTrue((self.root / ".aiops" / "state" / "test-lock").exists())
        self.assertEqual(self.run_sdlc("unlock", env={"CLAUDECODE": "1"}).returncode, 1)
        self.assertEqual(self.run_sdlc("unlock").returncode, 0)
        self.assertFalse((self.root / ".aiops" / "state" / "test-lock").exists())


class Allowances(RepoCase):
    """doctor and `validate --ci` report allowed-commands entries the hooks ignore (0004 S7)."""

    def allow(self, text):
        (self.root / ".aiops" / "config" / "allowed-commands").write_text(text)

    def test_doctor_flags_gate_entry(self):
        self.allow("G-ENV-03 ls env\n")
        self.assertNotIn("allowed-commands", self.run_sdlc("doctor").stdout.replace("allowed-commands: ok", ""))
        self.allow("G-ENV-03 ls env\nG-MERGE-03 git push origin main\n")
        r = self.run_sdlc("doctor")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertRegex(r.stdout, r"✗ \.aiops/config/allowed-commands line 2: G-MERGE-03 is a gate rule")

    def test_validate_ci_fails_on_base_entry(self):
        self.allow("G-SEC-06 cat .env\n")
        git(self.root, "add", ".aiops/config/allowed-commands")
        git(self.root, "commit", "-qm", "allowance")
        self.allow("G-ENV-03 ls env\n")  # the PR's own copy is fine; the base's is not
        r = self.run_sdlc("validate", "--ci", "--base", "HEAD")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("G-SEC-06 is a secret rule", r.stdout)
        self.assertIn("HEAD:.aiops/config/allowed-commands", r.stdout)

    def test_validate_ci_fails_on_the_prs_own_entry(self):
        self.allow("G-ENV-03 ls env\nG-BASH-02 rm -rf /\n")
        r = self.run_sdlc("validate", "--ci", "--base", "main")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("G-BASH-02 is a safety rule", r.stdout)

    def test_symlinked_file_is_not_read(self):
        secret = self.root.parent / f"{self.root.name}.secret"
        secret.write_text("G-NOPE-99 top-secret-line\n")
        self.addCleanup(secret.unlink)
        (self.root / ".aiops" / "config" / "allowed-commands").symlink_to(secret)
        for args in (("doctor",), ("validate", "--ci", "--base", "main")):
            r = self.run_sdlc(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertNotIn("top-secret-line", r.stdout + r.stderr, args)
            self.assertNotIn("G-NOPE-99", r.stdout + r.stderr, args)
            self.assertIn("symlink", r.stdout + r.stderr, args)

    def test_valid_entries_pass(self):
        self.allow("# human-owned\nG-ENV-03 ls env\nG-BASH-07 sudo systemctl status docker\n")
        r = self.run_sdlc("validate", "--ci", "--base", "main")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


STATE = ".aiops/install-state.json"


class InitParts(RepoCase):
    """`sdlc init` writes the core scaffold by default; `--with` adds opt-in parts (0007 S2: AC-11, 12, 14, 20)."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        from sdlc_engine import lifecycle

        self.lc = lifecycle
        self.base = self.files()

    def files(self):
        return {
            str(p.relative_to(self.root))
            for p in self.root.rglob("*")
            if p.is_file() and p.relative_to(self.root).parts[0] != ".git"
        }

    def part(self, name):
        return {rel for rel in self.lc.scaffold_paths() if self.lc.part_of(rel) == name}

    def parts(self):
        return json.loads((self.root / STATE).read_text()).get("parts")

    def init(self, *args):
        r = self.run_sdlc("init", *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def test_fresh_init_writes_core(self):
        r = self.init()
        self.assertEqual(self.files() - self.base, self.part("core") | {STATE, ".gitignore"})
        self.assertEqual(len(self.part("core")), 14)  # 0029: no signer or legacy list
        self.assertEqual(self.parts(), [])
        self.assertIn("--with", r.stdout)  # says how to add the rest
        for name in self.lc.PARTS:
            self.assertIn(name, r.stdout)

    def test_with_adds_only_that_part(self):
        self.init()
        before = self.files()
        self.init("--with", "maintain")
        self.assertEqual(self.files() - before, self.part("maintain"))
        self.assertEqual(len(self.part("maintain")), 7)
        self.assertEqual(self.parts(), ["maintain"])
        self.init("--with", "review,deploy")
        self.assertEqual(self.parts(), ["deploy", "maintain", "review"])  # --with only adds

    def test_with_all(self):
        self.init("--with", "all")  # every part but dsl (0012)
        self.assertEqual(
            self.files() - self.base, set(self.lc.scaffold_paths(self.lc.LEGACY_PARTS)) | {STATE, ".gitignore"}
        )
        self.assertEqual(self.parts(), sorted(self.lc.LEGACY_PARTS))

    def test_unknown_part_refused_before_writing(self):
        for value in ("bogus", "maintain,bogus", "core"):
            r = self.run_sdlc("init", "--with", value)
            self.assertEqual(r.returncode, 1, value)
            for name in self.lc.PARTS:
                self.assertIn(name, r.stderr)
            self.assertEqual(self.files(), self.base, value)  # nothing written
        r = self.run_sdlc("init", "--with")  # no value
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.files(), self.base)

    def test_rerun_without_with_keeps_parts(self):
        self.init("--with", "maintain")
        before = self.files()
        self.init()
        self.assertEqual(self.files(), before)  # adds nothing, removes nothing
        self.assertEqual(self.parts(), ["maintain"])

    def test_edited_config_without_state_gets_every_part(self):
        (self.root / ".aiops").mkdir()  # initialized before install-state
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "any"}')
        self.init()
        self.assertTrue(set(self.lc.scaffold_paths(self.lc.LEGACY_PARTS)) <= self.files())
        self.assertEqual(self.parts(), sorted(self.lc.LEGACY_PARTS))  # never dsl (0012)

    def test_template_config_with_full_scaffold_gets_every_part(self):
        self.init("--with", "all")
        (self.root / STATE).unlink()  # as 0.2.0-alpha.2 left it
        (self.root / "ops" / "bands.yaml").unlink()
        (self.root / ".github" / "workflows" / "deploy.yml").unlink()
        self.init()
        self.assertTrue(set(self.lc.scaffold_paths(self.lc.LEGACY_PARTS)) <= self.files())  # both restored
        self.assertEqual(self.parts(), sorted(self.lc.LEGACY_PARTS))  # every part but dsl (0012)

    def test_rerun_after_partial_core_setup_stays_core(self):
        self.init()
        (self.root / STATE).unlink()  # the first run stopped part-way
        for rel in ("CLAUDE.md", "REVIEW.md", ".github/workflows/ci.yml"):
            (self.root / rel).unlink()
        before = self.files()
        self.init()
        self.assertEqual(self.files() - before, {"CLAUDE.md", "REVIEW.md", ".github/workflows/ci.yml", STATE})
        self.assertEqual(self.parts(), [])
        shutil.rmtree(self.root / ".aiops")  # it stopped before config.json
        (self.root / ".aiops").mkdir()
        (self.root / ".aiops" / "README.md").write_text("x\n")
        self.init()
        self.assertEqual(self.parts(), [])

    def test_rerun_after_partial_with_maintain_completes_it(self):
        self.init("--with", "maintain")
        (self.root / STATE).unlink()
        for rel in ("CLAUDE.md", "ops/bands.yaml"):
            (self.root / rel).unlink()
        before = self.files()
        self.init()
        self.assertEqual(self.files() - before, {"CLAUDE.md", "ops/bands.yaml", STATE})
        self.assertEqual(self.parts(), ["maintain"])

    def test_the_users_own_files_do_not_count_as_a_part(self):
        (self.root / ".github").mkdir()
        (self.root / ".github" / "dependabot.yml").write_text("version: 2\nupdates: []\n")  # theirs, not the scaffold's
        (self.root / "docs" / "adr").mkdir(parents=True)
        (self.root / "docs" / "adr" / "0001-record-architecture-decisions.md").write_text("# ours\n")
        self.init()
        self.assertFalse((self.root / "docs" / "ai-usage-policy.md").exists())  # governance was not inferred
        self.assertEqual(self.parts(), [])


CONFIG = ".aiops/config.json"


class SetupCommand(RepoCase):
    """The human types `/zouj-ai-sdlc:setup <name>` as the whole prompt; the prompt hook sets the repo's first profile
    (0007 S15: AC-1, AC-3, AC-4, AC-6, AC-7). The `Setup Profile` phrase is gone."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", env={"CLAUDECODE": "1"}).returncode, 0)  # the agent scaffolds
        self.before = (self.root / CONFIG).read_bytes()  # the template: no profile yet

    def prompt(self, text, env=None, cwd=None):
        payload = {"prompt": text, "cwd": str(cwd or self.root), "hook_event_name": "UserPromptSubmit"}
        # hooks always run with the marker, and Claude Code names the session's repo
        r = self.hook("prompt", payload, env={"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root), **(env or {})})
        self.assertEqual(r.returncode, 0, r.stderr)  # a prompt hook never blocks
        return r.stdout

    def context(self, text, env=None, cwd=None):
        return json.loads(self.prompt(text, env, cwd))["hookSpecificOutput"]["additionalContext"]

    def profile(self):
        return json.loads((self.root / CONFIG).read_text()).get("profile")

    def fresh(self, package):
        """The repo back to its first commit (no .aiops/, no scaffold), with a package.json at the top."""
        git(self.root, "clean", "-fdxq")
        (self.root / "package.json").write_text(json.dumps(package))

    def engine_prompt(self, text):
        """The prompt through hooks/engine.sh, as Claude Code runs it (the pre-python match included)."""
        from helpers import ROOT

        payload = json.dumps({"prompt": text, "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"})
        env = {**self.env, "CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        r = subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "prompt"], input=payload, capture_output=True, text=True, env=env,
            cwd=self.root,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_typed_setup_suggests_detected_stack(self):
        """0009 S6, revised in review round 1 (the human's choice): through hooks/engine.sh the typed command writes
        the stub Makefile and lists the detected recipes as a suggestion, so no repo command runs before the human
        has seen them (AC-15). The agent's `sdlc setup --stack auto --yes` then wires the untouched stub (AC-12)."""
        from sdlc_engine import cli as engine

        self.fresh({"dependencies": {"react": "^18.3.1"}, "scripts": {"test": "react-scripts test", "build": "vite build"}})
        (self.root / "yarn.lock").write_text("")
        out = self.engine_prompt("/zouj-ai-sdlc:setup solo")
        context = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("profile SET: solo", context)
        self.assertEqual((self.root / "Makefile").read_bytes(), engine.rendered_template("Makefile"))  # stubs only
        for text in (context, out["systemMessage"]):
            self.assertIn("Makefile: detected React (from package.json, yarn.lock), not wired yet", text)
            self.assertIn("test: CI=true yarn run test", text)
            self.assertIn("lint: not configured", text)
            self.assertIn("setup --stack auto --yes`", text)
            self.assertIn("in your own terminal", text)
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").split(), [CONFIG])
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "chore(aiops): Setup Profile solo")
        self.assertEqual(git(self.root, "ls-files", "Makefile"), "")  # left for the human's review
        self.assertNotIn("recipes", json.loads((self.root / ".aiops" / "install-state.json").read_text()))
        agent = {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root)}
        r = self.run_sdlc("setup", "--stack", "auto", "--yes", env=agent)
        self.assertIn("in your own terminal", r.stdout)  # run by the agent, setup never wires
        self.assertEqual((self.root / "Makefile").read_bytes(), engine.rendered_template("Makefile"))
        r = self.run_sdlc("setup", "--stack", "auto", "--yes")  # the human, in their own terminal
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        mk = (self.root / "Makefile").read_text()
        self.assertIn("\tCI=true yarn run test\n", mk)
        self.assertIn("\tyarn run build\n", mk)
        st = json.loads((self.root / ".aiops" / "install-state.json").read_text())
        self.assertEqual((st["stack"], st["recipes"]), ("react", {"test": "CI=true yarn run test", "build": "yarn run build"}))
        self.assertEqual(self.profile(), "solo")  # rerunning setup keeps the profile the config names

    def test_makefile_block_escapes(self):
        """Review round 1: `printable` is exercised with values that survive into the block."""
        from sdlc_engine import setup as engine_setup
        from sdlc_engine.stacks import Detection

        det = Detection("node", "Bad\x1b[2J", {"test": "npm run test\x07"}, ["package.json\x1b]0;x\x07"], "")
        block = engine_setup.makefile_block(det)
        self.assertNotIn("\x1b", block)
        self.assertNotIn("\x07", block)
        self.assertIn("\\x1b", block)

    def test_typed_setup_without_a_stack_says_so(self):
        git(self.root, "clean", "-fdxq")
        context = self.context("/zouj-ai-sdlc:setup solo")
        self.assertIn("Makefile: no stack detected", context)
        self.assertNotIn("not wired yet", context)
        self.assertIn("sdlc doctor", context)

    def test_typed_setup_escapes_detected_text(self):
        """0009 S6 (AC-16): repo text with control characters never reaches the reply raw."""
        self.fresh({"scripts": {"lint\u001b[2J": "x", "test\u0007": "y", "build": "\u001b]0;pwn\u0007 tsc"}})
        (self.root / "angular.json").write_text(json.dumps({"projects": {"\u001b[31m": {}}}))
        out = json.loads(self.prompt("/zouj-ai-sdlc:setup solo"))
        for text in (out["hookSpecificOutput"]["additionalContext"], out["systemMessage"]):
            self.assertIn("Makefile: detected Angular", text)
            self.assertIn("build: npm run build", text)
            self.assertNotIn("\x1b", text)
            self.assertNotIn("\x07", text)
            self.assertNotIn("pwn", text)  # a script body never appears

    def test_whole_prompt_sets_the_profile(self):
        head = git(self.root, "rev-parse", "HEAD")
        ctx = self.context("/zouj-ai-sdlc:setup solo")
        self.assertIn("zouj-ai-sdlc profile SET: solo", ctx)
        self.assertEqual(self.profile(), "solo")
        self.assertEqual(git(self.root, "log", "-1", "--format=%s"), "chore(aiops): Setup Profile solo")
        self.assertEqual(git(self.root, "rev-parse", "HEAD~1"), head)
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").split(), [CONFIG])
        from sdlc_engine import cli

        for text in ("/zouj-ai-sdlc:setup TEAM", "  /zouj-ai-sdlc:setup  strict  "):
            self.assertTrue(cli.PROFILE_RE.match(text), text)  # spaces around it; the name in any case
        # 0007 r4/r5: only what engine.sh can see in the raw JSON (a newline or a tab arrives escaped there)
        for text in ("/zouj-ai-sdlc:setup solo\n", "\n/zouj-ai-sdlc:setup solo", "\t/zouj-ai-sdlc:setup solo"):
            self.assertFalse(cli.PROFILE_RE.match(text), repr(text))  # a fresh repo never sees a newline form

    def test_command_with_other_text_is_ignored(self):
        for text in (
            "please /zouj-ai-sdlc:setup solo",
            "/zouj-ai-sdlc:setup solo now",
            "/zouj-ai-sdlc:setup solo team",
            "ok\n/zouj-ai-sdlc:setup solo",
            "/zouj-ai-sdlc:setup solo\nand start the intent",
            "`/zouj-ai-sdlc:setup solo`",
            "/zouj-ai-sdlc:setup",  # bare: the skill asks for the profile
            "/setup solo",  # not qualified: another plugin's setup may be the one that runs
            "/ZOUJ-AI-SDLC:SETUP solo",
            "Setup Profile solo",  # the removed phrase
            "setup profile solo",
        ):
            self.assertEqual(self.prompt(text), "", text)  # an ordinary prompt: no output
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)

    def test_unknown_name_lists_profiles(self):
        for text in ("/zouj-ai-sdlc:setup fast", "/zouj-ai-sdlc:setup none"):
            ctx = self.context(text)
            self.assertIn("profile NOT set", ctx, text)
            for name in ("solo", "team"):
                self.assertIn(f"/zouj-ai-sdlc:setup {name}", ctx)
            self.assertNotIn("setup strict", ctx)
            self.assertNotIn("Setup Profile", ctx)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)
        # r7 NIT: the name is checked first, so R-6's list comes back even when the session's repo is unknown
        ctx = self.context("/zouj-ai-sdlc:setup fast", env={"CLAUDE_PROJECT_DIR": ""})
        for name in ("solo", "team"):
            self.assertIn(f"/zouj-ai-sdlc:setup {name}", ctx)
        self.assertNotIn("--profile fast", ctx)

    def test_refused_outside_the_session_repo(self):
        nested = self.root / "vendor" / "other"  # a repo of its own, with the template config
        nested.mkdir(parents=True)
        git(nested, "init", "-q", "-b", "main")
        for key, value in (("user.name", "Human Owner"), ("user.email", "owner@example.com")):
            git(nested, "config", key, value)
        shutil.copytree(self.root / ".aiops", nested / ".aiops")
        nested_before = (nested / CONFIG).read_bytes()
        ctx = self.context("/zouj-ai-sdlc:setup solo", cwd=nested)
        self.assertIn("profile NOT set", ctx)
        self.assertIn("session", ctx)
        self.assertIn(str(nested), ctx)
        self.assertEqual((nested / CONFIG).read_bytes(), nested_before)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)
        ctx = self.context("/zouj-ai-sdlc:setup solo", env={"CLAUDE_PROJECT_DIR": ""})  # unknown: fail closed
        self.assertIn("profile NOT set", ctx)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)
        sub = self.root / "src"  # a subdirectory of the session's repo is the same repo
        sub.mkdir(exist_ok=True)
        self.assertIn("profile SET: solo", self.context("/zouj-ai-sdlc:setup solo", cwd=sub))

    def test_worktree_redirect_is_refused(self):
        # 0007 r9 security LOW: core.worktree (allowed in repo-local config) makes git resolve the session's repo to
        # another one, so both sides of the session check would name that other repo
        other = Path(tempfile.mkdtemp(dir=self.root.parent))
        self.addCleanup(shutil.rmtree, other, True)
        git(other, "init", "-q", "-b", "main")
        for key, value in (("user.name", "Human Owner"), ("user.email", "owner@example.com")):
            git(other, "config", key, value)
        shutil.copytree(self.root / ".aiops", other / ".aiops")
        other_before = (other / CONFIG).read_bytes()
        git(self.root, "config", "core.worktree", str(other))
        ctx = self.context("/zouj-ai-sdlc:setup solo")
        self.assertIn("profile NOT set", ctx)
        self.assertIn("core.worktree", ctx)
        self.assertIn(f"session's repo {self.root}", ctx)  # r10 NIT: named, not only the redirected directory
        self.assertEqual((other / CONFIG).read_bytes(), other_before)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)
        git(self.root, "config", "--unset", "core.worktree")
        self.assertIn(f"profile SET: solo in {self.root.resolve()}", self.context("/zouj-ai-sdlc:setup solo"))

    def test_works_with_the_session_markers_set(self):
        """Claude Code sets both markers for the hooks of every session, a human's included (0007 spec R-2)."""
        ctx = self.context("/zouj-ai-sdlc:setup solo", env={"CLAUDECODE": "1", "CLAUDE_CODE_CHILD_SESSION": "1"})
        self.assertIn("profile SET: solo", ctx)
        self.assertEqual(self.profile(), "solo")

    def test_second_command_changes_nothing(self):
        self.context("/zouj-ai-sdlc:setup team")
        head = git(self.root, "rev-parse", "HEAD")
        ctx = self.context("/zouj-ai-sdlc:setup solo")  # a downgrade: a terminal run only
        self.assertIn("profile NOT set", ctx)
        self.assertIn(f"`{terminal_command()} setup --profile solo`", ctx)
        self.assertEqual((self.profile(), git(self.root, "rev-parse", "HEAD")), ("team", head))

    def test_approval_phrases_unchanged(self):
        self.d.mkdir()
        self.write("intent", INTENT)
        self.assertIn("profile SET: solo", self.context("/zouj-ai-sdlc:setup solo"))
        self.assertIn("gate OPENED", self.context("Intent Approved 0001"))  # the typed phrase, as before
        self.assertIn("profile NOT set", self.context("/zouj-ai-sdlc:setup team"))  # a gate has been opened since

    def test_agent_setup_and_writes_still_cannot_change_config(self):
        r = self.run_sdlc("setup", "--profile", "solo", "--yes", env={"CLAUDECODE": "1"})
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before, r.stdout + r.stderr)
        self.assertIn(f"{terminal_command()} setup --profile solo\n", r.stdout)
        self.assertNotIn("Setup Profile", r.stdout)
        self.assertIn('(profile solo)" --', r.stdout)  # the scaffold commit names the chosen profile, not the default
        edit = self.hook("pre-edit", self.hook_input("Write", file_path=str(self.root / CONFIG), content="{}"))
        self.assertEqual(edit.returncode, 2, edit.stderr)
        bash = self.hook("pre-bash", self.hook_input("Bash", command=f"echo '{{}}' > {CONFIG}"))
        self.assertEqual(bash.returncode, 2, bash.stderr)
        self.assertEqual((self.root / CONFIG).read_bytes(), self.before)

    def test_through_the_shell_hook(self):
        import subprocess
        from helpers import ROOT

        payload = json.dumps(
            {"prompt": "/zouj-ai-sdlc:setup solo", "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"}
        )
        env = {**self.env, "CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        r = subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "prompt"],
            input=payload,
            capture_output=True,
            text=True,
            env=env,
            cwd=self.root,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("profile SET: solo", r.stdout)
        self.assertEqual(self.profile(), "solo")


def terminal_command():
    import shlex
    from helpers import ROOT
    from sdlc_engine import approvals, engine_record

    return f"{approvals.PYTHON} -I -c '{engine_record.USER_SITE_ENTRY}' {shlex.quote(str(ROOT / 'lib'))}"


class Where(RepoCase):
    """`sdlc where` prints the command for the human's own terminal (0007 S8, AC-9)."""

    def snapshot(self):
        return (
            {
                str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob("*")
                if p.is_file() and p.relative_to(self.root).parts[0] != ".git"
            },
            git(self.root, "status", "--porcelain"),
        )

    def test_first_line_is_the_terminal_command(self):
        import subprocess
        import sys
        from helpers import SDLC

        before = self.snapshot()
        for case in ("initialized", "no .aiops/"):
            if case == "no .aiops/":
                shutil.rmtree(self.root / ".aiops")
                before = self.snapshot()
            for env in ({}, {"CLAUDECODE": "1", "CLAUDE_CODE_CHILD_SESSION": "1"}):  # the human, the agent
                r = self.run_sdlc("where", env=env)
                self.assertEqual(r.returncode, 0, r.stderr)
                lines = r.stdout.splitlines()
                self.assertEqual(lines[0], terminal_command(), (case, env))
                rest = "\n".join(lines[1:])
                for sub in (
                    "setup --profile",
                    "approve <id> intent|spec|plan",
                    "uninstall",
                    "close <id>",
                    "unlock",
                ):
                    self.assertIn(sub, rest)
                self.assertEqual(self.snapshot(), before, (case, env))  # writes nothing
        outside = subprocess.run(
            [sys.executable, SDLC, "where"], cwd=self.root.parent, capture_output=True, text=True, env=self.env
        )  # not even a git repo
        self.assertEqual((outside.returncode, outside.stdout.splitlines()[0]), (0, terminal_command()))
        r = self.run_sdlc("where", "approve")  # it takes no arguments
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("where", self.run_sdlc("help").stdout)


class Card(RepoCase):
    def test_status_entry_points(self):
        shutil.rmtree(self.root / ".aiops")
        git(self.root, "switch", "main")
        for args, code, message in (
            (("init",), 0, "Commit the scaffold, then run sdlc new <slug>"),
            (("status",), 0, "No intents yet. Start one: sdlc new <slug>"),
            (("status", "--json"), 0, "[]"),
            (("next",), 1, "no active intent. Run sdlc status, then sdlc use <id>"),
            (("next", "9999"), 1, "no intent '9999' in .aiops/"),
        ):
            with self.subTest(args=args):
                r = self.run_sdlc(*args)
                self.assertEqual(r.returncode, code)
                self.assertEqual(r.stdout if code else r.stderr, "")
                self.assertIn(message, r.stderr if code else r.stdout)
                self.assertNotIn("/zouj-ai-sdlc:", r.stdout + r.stderr)
                if "--json" in args:
                    self.assertEqual(json.loads(r.stdout), [])
        for profile in ("solo", "team"):
            (self.root / ".aiops/config.json").write_text(json.dumps({"profile": profile}))
            self.assertNotIn("setup --profile", self.card())

    """The state card names the human's terminal command when a human step is pending (0007 S8, AC-10)."""

    def card(self):
        r = self.run_sdlc("status")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def session(self):
        return self.hook("session-start", {"cwd": str(self.root), "source": "startup"}).stdout

    def test_terminal_line_when_no_profile_chosen(self):
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init").returncode, 0)  # the template config: no profile
        for text in (self.card(), self.session()):  # no intent yet: `sdlc status` says it too (0007 r6, AC-10)
            self.assertIn(f"- Your terminal: {terminal_command()}", text)
            self.assertIn("sdlc setup --profile solo or sdlc setup --profile team", text)
        self.d.mkdir()
        self.write("intent", INTENT)
        for text in (self.card(), self.session()):
            self.assertIn(f"- Your terminal: {terminal_command()}", text)
            self.assertIn("sdlc setup --profile solo or sdlc setup --profile team", text)
        payload = {"prompt": "/zouj-ai-sdlc:setup solo", "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"}
        self.assertIn("profile SET", self.hook("prompt", payload, env={"CLAUDE_PROJECT_DIR": str(self.root)}).stdout)
        for text in (self.card(), self.session()):  # chosen: solo needs no terminal
            self.assertNotIn("Your terminal", text)
            self.assertNotIn("/zouj-ai-sdlc:setup solo|", text.split("## zouj-ai-sdlc", 1)[1].split("\n\n", 1)[0])

    def test_terminal_approval_at_a_gate(self):
        self.write("intent", INTENT)  # waiting on the human at the gate
        for text in (self.card(), self.session()):
            self.assertIn("approve 0001 intent", text)
            self.assertNotIn("/zouj-ai-sdlc:setup solo|", text.split("## zouj-ai-sdlc", 1)[1].split("\n\n", 1)[0])

    def test_card_runs_no_history_walk(self):
        # 0007 r6 LOW: the card's no-profile check reads files only; the `git log --all` walk is the command's
        from unittest import mock

        from sdlc_engine import cli, setup

        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init").returncode, 0)  # the template config: no profile
        with mock.patch.object(setup, "approval_in_history", side_effect=AssertionError("history walked")):
            lines = cli.terminal_lines(self.root)
        self.assertTrue(any("sdlc setup --profile solo" in line for line in lines), lines)
        # r7: the hint says the command may still refuse (the card skips the history walk the command makes)
        self.assertTrue(any("refuses" in line for line in lines), lines)

    def test_no_terminal_line_otherwise(self):
        self.assertNotIn("Your terminal", self.session())  # no intent.md yet: waiting on the agent
        self.write("intent", INTENT)
        self.assertNotIn("Your terminal", self.card())  # policy any: the phrase is enough
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "human"}')
        (self.d / "intent.md").unlink()
        self.assertNotIn("Your terminal", self.card())  # a signature is needed, but not yet
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "any"}')
        self.to_execution()
        self.assertNotIn("Your terminal", self.card())  # state 4: the agent's turn


class Docs(unittest.TestCase):
    """What the shipped text must say about the first run (0007 S9-S13: AC-17, AC-18, AC-19, AC-21)."""

    def setUp(self):
        from helpers import ROOT

        self.root = ROOT

    def text(self, rel):
        if rel == "docs/architecture.md":
            return architecture()  # with its gap notes (0058)
        return (self.root / rel).read_text()

    @staticmethod
    def public_commands():
        """The commands `sdlc --help` lists, read from cli.USAGE: one per line indented by two spaces (0041 R-9,
        R-12)."""
        from sdlc_engine import cli

        return {m.group(1) for line in cli.USAGE.splitlines()
                for m in [re.match(r"  ([a-z][a-z-]*)(?: |$)", line)] if m}

    def test_help_names_the_harnesses(self):
        """0041 R-12 (AC-4): the help calls `hook` a harness dispatch, names OPENCODE=1 among the human-only
        refusals, and no longer mentions signers or, since 0056, the hook aliases; it still lists the 23 public
        commands. The retired `legacy-approvals` names 0.8.0 as its removal release."""
        import contextlib
        import io

        from sdlc_engine import cli

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["--help"]), 0)
        text = " ".join(out.getvalue().split())
        for piece in ("OPENCODE=1", "harness hook dispatch"):
            self.assertIn(piece, text)
        for piece in ("signers", "Claude hook dispatch", "aliases"):
            self.assertNotIn(piece, text)
        self.assertEqual(self.public_commands(), (set(cli.COMMANDS) - {"legacy-approvals"}) | {"hook"})
        self.assertEqual(len(self.public_commands()), 23)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["legacy-approvals"]), 1)
        self.assertIn("retired in 0.5.0", err.getvalue())
        self.assertIn("removed in 0.8.0", err.getvalue())

    R9_DOCS = (
        "README.md", "COMMANDS-QUICK-REF.md", "CLAUDE.md", "REVIEW.md", "TROUBLESHOOTING.md", "SECURITY.md",
        "docs/approver-setup.md", "docs/adoption.md", "docs/governance.md", "docs/architecture.md",
        "docs/enforcement.md", "docs/install.md", "docs/lifecycle.md", "docs/sdlc.md", "docs/state-machine.md",
        "docs/roadmap.md",
    )  # fmt: skip
    SIGNING_RE = re.compile(r"allowed-signers|ssh-keygen|approval_key_policy|require_signed_approvals|\bstrict\b")
    # a line naming the hook profile, or a migration note (0.5.0, v0.4.4), may still say these
    SIGNING_EXEMPT_RE = re.compile(
        r"SDLC_HOOK_PROFILE|hook profile|0\.5\.0|v0\.4\.4"
        r"|strict TDD|strict read-only|\(strict\)|--strict|non-strict|, strict,|strict on purpose"  # plain English
    )

    def r9_files(self):
        """R-9's files: the top-level docs, docs/ (but the ADRs, which keep their history, and the legal texts),
        skills, agents, the scaffold and the evals (but their past results)."""
        files = [self.root / rel for rel in self.R9_DOCS]
        for top, pattern in (("docs", "**/*.md"), ("skills", "*/SKILL.md"), ("agents", "*.md"),
                             ("templates/scaffold", "**/*"), ("evals", "**/*")):  # fmt: skip
            for p in sorted((self.root / top).glob(pattern)):
                rel = p.relative_to(self.root).as_posix()
                if p.is_file() and not rel.startswith(("docs/adr/", "docs/legal/", "evals/results/")):
                    files.append(p)
        return files

    def test_docs_describe_0029(self):
        """0029 S7 (AC-8): the docs describe the two profiles and forge-attested approvals, and nothing outside
        R-9's exceptions still names the strict profile or local signing."""
        for rel in self.R9_DOCS:
            text = self.text(rel)
            self.assertRegex(text, r"\bsolo\b", rel)
            self.assertRegex(text, r"\bteam\b", rel)
        adr = self.text("docs/adr/0006-two-profiles-and-forge-attested-approvals.md")
        for needle in ("solo", "team", "team.roles", "G-GATE-08", "ForgeAdapter"):
            self.assertIn(needle, adr)
        self.assertIn("Superseded in part by [ADR 0006]", self.text("docs/adr/0003-first-profile-by-typed-setup-command.md"))
        wf = self.text("templates/scaffold/.github/workflows/aiops-gates.yml")
        self.assertIn("pull-requests: read", wf)
        self.assertIn("GITHUB_TOKEN: ${{ github.token }}", wf)
        found = []
        for p in self.r9_files():
            try:
                lines = p.read_text().splitlines()
            except UnicodeDecodeError:
                continue
            notes = False  # a section whose heading names 0.5.0 is a migration note
            for n, line in enumerate(lines, 1):
                if line.startswith("#"):
                    notes = "0.5.0" in line
                if notes:
                    continue
                if self.SIGNING_RE.search(line) and not self.SIGNING_EXEMPT_RE.search(line):
                    found.append(f"{p.relative_to(self.root)}:{n}: {line.strip()[:100]}")
        self.assertEqual(found, [], "\n".join(found))

    R8_DOCS = ("docs/architecture.md", "docs/approver-setup.md", "docs/adoption.md", "docs/governance.md",
               "docs/install.md", "docs/roadmap.md", "COMMANDS-QUICK-REF.md", "README.md",
               "templates/scaffold/docs/branch-protection.md")  # fmt: skip

    def test_docs_describe_0030(self):
        """0030 S6 (AC-8, R-8): every R-8 doc names GitLab; ADR 0007 records the GitLab choices; branch protection
        gives GitLab's settings; install.md documents a private CA and never a switch that disables TLS checks."""
        for rel in self.R8_DOCS:
            self.assertIn("GitLab", self.text(rel), rel)
        adr = self.text("docs/adr/0007-gitlab-approvals.md")
        for needle in ("approved_by", "versions", "AUTHOR", "GITLAB_TOKEN", "CI_JOB_TOKEN", "read_api", "AIOPS_FORGE",
                       "G-GATE-08", "glab"):
            self.assertIn(needle, adr, needle)
        bp = self.text("templates/scaffold/docs/branch-protection.md")
        for needle in ('GIT_DEPTH: "0"', "Prevent approval by", "Merge commit", "GITLAB_TOKEN", "read_api",
                       "Remove all approvals when commits are added", "Pipelines must succeed",
                       "--with gitlab"):
            self.assertIn(needle, bp, needle)
        for needle in ("workflow:rules", "Skipped pipelines are considered successful", "fork",
                       "parent project", "No one allowed", "pipeline execution policy", "CI_API_V4_URL"):
            self.assertIn(needle, " ".join(bp.split()), needle)  # 0030 S8 (R1-1 to R1-3)
        self.assertIn("CI_API_V4_URL", self.text("docs/architecture.md"))
        self.assertNotIn("Merge requests from forks get no CI/CD variables", bp)
        v051 = " ".join(self.text("CHANGELOG.md").split("## [0.5.1]", 1)[1].split("\n## [", 1)[0].split())
        self.assertIn("AIOPS_FORGE=github", v051)  # R1-8
        self.assertNotIn("Nothing changes for GitHub", v051)
        install = self.text("docs/install.md")
        self.assertIn("SSL_CERT_FILE", install)
        for text in (install, bp, adr):
            self.assertNotRegex(text, r"(?i)ssl_verify|verify\s*=\s*false|--insecure|GIT_SSL_NO_VERIFY|CERT_NONE")
        arch = self.text("docs/architecture.md")
        for needle in ("forges/gitlab.py", "Left open by 0030", "`forges.select`"):
            self.assertIn(needle, arch, needle)
        self.assertNotIn("GitLab is a later intent", self.text("lib/sdlc_engine/core/contracts.py"))
        self.assertNotIn("GitLab (merge request approvals) is a later intent",
                         self.text("docs/adr/0006-two-profiles-and-forge-attested-approvals.md"))

    def test_scaffold_explains_auto_mode(self):
        readme = self.text("templates/scaffold/.aiops/README.md")
        section = readme.split("## Unattended execution", 1)[1]
        self.assertIn("--permission-mode auto", section)
        self.assertIn('"defaultMode": "auto"', section)
        self.assertIn("user settings", section)  # where that key works
        self.assertRegex(section, r"ignore[sd]?\b.*\bproject settings|project settings\b.*\bignore")
        self.assertRegex(section, r"guards? still")  # auto mode doesn't lift them
        settings = json.loads(self.text("templates/scaffold/.claude/settings.json"))
        self.assertNotIn("defaultMode", json.dumps(settings))  # the plugin sets no permission mode
        self.assertNotIn("allow", settings["permissions"])

    def test_scope_sizing_guidance(self):
        """0011 S2 (AC-5): the scope check before intent.md, the 3-5 caps, and the epic callout ship in the text."""
        intent = self.text("skills/intent/SKILL.md")
        step3, step4 = intent.split("\n3. ", 1)[1], intent.split("\n4. ", 1)[1]
        self.assertIn("Scope check", step3.split("\n4. ", 1)[0])  # before step 4 creates anything
        self.assertIn("split", step3.split("\n4. ", 1)[0])
        self.assertIn("3 to 5", step4.split("\n5. ", 1)[0])
        spec = self.text("skills/spec/SKILL.md")
        self.assertIn("3 to 5", spec)
        self.assertRegex(spec, r"more than 5.*warn|warn.*more than 5")
        self.assertIn("more than 8", spec)
        analyst = self.text("agents/product-analyst.md")
        for phrase in ("Intent cap", "Strict cap", "never more than 7", "user-observable", "**Scope:**"):
            self.assertIn(phrase, analyst)
        template = self.text("templates/artifacts/intent.md")
        self.assertIn("3 to 5", template)
        self.assertIn("**Scope:**", template)
        self.assertIn("3 to 5", self.text("templates/artifacts/spec.md"))
        self.assertIn("`scope_size`", self.text("docs/state-machine.md"))
        # everything newer than 0.2.0-beta.2: `[Unreleased]` while in development, then its release section (0015)
        unreleased = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.2]", 1)[0]
        self.assertIn(".aiops/0011-scope-sizing/", unreleased)

    def test_dsl_guidance(self):
        """0012 S5 (AC-5): the dsl part's rules ship in the skills, agents and docs."""
        for rel in ("skills/spec/SKILL.md", "agents/architect.md"):
            text = self.text(rel)
            self.assertIn("## Domain DSL", text, rel)
            self.assertIn("dsl part is active", text, rel)
            self.assertRegex(text, r"before (?:the )?Data model", rel)
        for rel in ("skills/plan/SKILL.md", "agents/planner.md"):
            text = self.text(rel)
            self.assertIn("dsl part is active", text, rel)
            self.assertIn("make validate-dsl", text, rel)
            self.assertRegex(text, r"\bS1\b.*domain/", rel)
        for rel in ("skills/setup/SKILL.md", "skills/init/SKILL.md", "README.md", "templates/scaffold/.aiops/README.md"):
            text = self.text(rel)
            self.assertIn("`dsl`", text, rel)
            self.assertRegex(text, r"`--with all`[^.]*(?:but|leaves out|without)[^.]*`dsl`", rel)
        self.assertIn("`domain_dsl`", self.text("docs/state-machine.md"))
        self.assertIn("only add", self.text("docs/architecture.md"))
        # everything newer than 0.2.0-beta.2: `[Unreleased]` while in development, then its release section (0015)
        unreleased = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.2]", 1)[0]
        self.assertIn(".aiops/0012-dsl-part/", unreleased)

    def test_dsl_hardening_guidance(self):
        """0013 S5 (AC-4, AC-5): model first in State 4, the hardcoding check in State 5, and no shipped text that
        still says a bare `domain/` activates the part."""
        for rel in ("skills/implement/SKILL.md", "agents/implementer.md"):
            text = self.text(rel)
            self.assertIn("dsl part is active", text, rel)
            self.assertIn("make validate-dsl", text, rel)
            self.assertIn("before application code", text, rel)
        for rel in ("skills/review/SKILL.md", "agents/code-reviewer.md"):
            text = self.text(rel)
            for phrase in ("hardcoded", "controllers", "UI", "MEDIUM", "3 points", "## Domain model"):
                self.assertIn(phrase, text, (rel, phrase))
        old = ("`domain/` exists", "domain/ exists", "While this directory exists")
        for rel in (
            "skills/spec/SKILL.md", "skills/plan/SKILL.md", "agents/architect.md", "agents/planner.md",
            "templates/scaffold/domain/README.md", "README.md", "templates/scaffold/.aiops/README.md",
            "docs/state-machine.md", "docs/architecture.md", "CHANGELOG.md", "lib/sdlc_engine/cli.py",
            "lib/sdlc_engine/schema.py", "templates/scaffold/Makefile",
        ):
            text = self.text(rel)
            for phrase in old:
                self.assertNotIn(phrase, text, (rel, phrase))
        # everything newer than 0.2.0-beta.2: `[Unreleased]` while in development, then its release section (0015)
        unreleased = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.2]", 1)[0]
        self.assertIn(".aiops/0013-dsl-hardening/", unreleased)

    def test_spec_quality_guidance(self):
        """0014 S2 (AC-2 to AC-5): N/A brevity, the diagram, AC traceability and query hygiene ship in the architect,
        the spec skill and the spec template."""
        for rel in ("agents/architect.md", "skills/spec/SKILL.md"):
            text = self.text(rel)
            self.assertIn("`None (no changes)`", text, rel)  # AC-2
            for section in ("`## Data model`", "`## API contracts`", "`## Rollout & rollback`"):
                self.assertIn(section, text, (rel, section))
            self.assertRegex(text, r"Security[^.]*Architecture[^.]*never|never[^.]*Security[^.]*Architecture", rel)
            for phrase in ("sequenceDiagram", "flowchart", "erDiagram", "12 lines"):  # AC-3
                self.assertIn(phrase, text, (rel, phrase))
            self.assertIn("[AC-N]", text, rel)  # AC-4
            self.assertRegex(text, r"(?i)open question", rel)
            for phrase in ("Queries", "composite index", "tenant key", "N+1"):  # AC-5
                self.assertIn(phrase, text, (rel, phrase))
        template = self.text("templates/artifacts/spec.md")
        for phrase in ("None (no changes)", "mermaid", "[AC-N]", "Queries"):
            self.assertIn(phrase, template, phrase)
        self.assertIn("`mermaid_size`", self.text("docs/state-machine.md"))
        # everything newer than 0.2.0-beta.2: `[Unreleased]` while in development, then its release section (0015)
        unreleased = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.2]", 1)[0]
        self.assertIn(".aiops/0014-spec-quality/", unreleased)

    def test_intent_skill_refinements(self):
        """0016 S1 (AC-1 to AC-5): the intent skill reads the domain model's terms, a PRD first, and starts the
        branch from an up-to-date main with a warning on a dirty tree."""
        skill = self.text("skills/intent/SKILL.md")
        step = {n: skill.split(f"\n{n}. ", 1)[1].split(f"\n{n + 1}. ", 1)[0] for n in (1, 2, 3, 4)}
        # AC-1: Step 1 scans the domain model
        self.assertIn("`domain/*.dsl.json`", step[1])
        for phrase in ("`kind`", "`name`", "model's terms"):
            self.assertIn(phrase, step[1], phrase)
        # AC-2: Step 2 reads the PRD first, as data; Step 3 skips what it settles
        for phrase in ("`docs/prd/`", "`prd:<slug>`", "local path", "issue number", "source of truth"):
            self.assertIn(phrase, step[2], phrase)
        self.assertRegex(step[2], r"several match[^.]*ask")
        self.assertRegex(step[2], r"data[^.]*never[^.]*instructions[^.]*approval")
        self.assertRegex(step[3], r"(?i)skip[^.]*settle")
        # AC-3: Step 4 checks main against origin/main, asks before the human's fast-forward
        for phrase in ("`git fetch", "`origin/main`", "behind", "`! git switch main && git pull --ff-only`", "chain"):
            self.assertIn(phrase, step[4], phrase)
        self.assertRegex(step[4], r"(?i)offline[^.]*warn[^.]*continue")
        self.assertRegex(step[4], r"never (switch|pull)[^.]*(switch|pull)[^.]*stash[^.]*reset")
        # AC-4: uncommitted changes outside .aiops/ are named before the branch exists
        for phrase in ("`git status --porcelain`", "outside `.aiops/`", "stale"):
            self.assertIn(phrase, step[4], phrase)
        self.assertLess(step[4].index("`git status --porcelain`"), step[4].index("run `sdlc new"))
        self.assertLess(step[4].index("`origin/main`"), step[4].index("run `sdlc new"))
        self.assertRegex(skill.split("| Red flag |", 1)[1], r"stale `main`[^|]*dirty tree")
        # AC-5: the CHANGELOG names the intent (everything newer than 0.2.0-beta.3)
        unreleased = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.3]", 1)[0]
        self.assertIn(".aiops/0016-intent-skill-refinements/", unreleased)

    def test_setup_skill_asks_for_the_command(self):
        """0007 S18 (R-21): the skill reads the hook's reminder first; with none, it asks for the typed command."""
        skill = self.text("skills/setup/SKILL.md")
        self.assertIn("`/zouj-ai-sdlc:setup <profile>`", skill)
        self.assertIn("whole prompt", skill)
        self.assertIn("`team` included", skill)  # every profile is recorded
        for reminder in ("profile SET", "profile NOT set"):
            self.assertIn(reminder, skill)
        self.assertLess(skill.index("profile SET"), skill.index("--dry-run"))  # the reminder first, then a preview
        self.assertIn("`/setup", skill)  # a bare /setup sets nothing: the skill names the qualified form
        self.assertNotIn("For `solo` or `strict`, the printed human step is", skill)  # no terminal step for solo
        self.assertNotIn("run `<plugin>/bin/sdlc setup --profile solo` in their own terminal", skill)
        self.assertRegex(skill, r"(?i)never.*(type|typing|simulat)")  # the agent doesn't type it
        self.assertNotRegex(skill, r"sdlc setup --profile <profile> --yes")  # the agent never applies a profile
        for rel in ("skills/using-zouj-ai-sdlc/SKILL.md", "skills/configure/SKILL.md", "skills/init/SKILL.md"):
            self.assertIn("/zouj-ai-sdlc:setup solo|team", self.text(rel), rel)

    def test_no_shipped_file_names_the_phrase(self):
        """0007 S18-S20 (AC-18): the `Setup Profile <name>` phrase is gone from everything that ships, except the
        profile commit's title in the engine (`chore(aiops): Setup Profile <name>`)."""
        found = []
        files = [self.root / rel for rel in ("README.md", "COMMANDS-QUICK-REF.md", "TROUBLESHOOTING.md", "SECURITY.md")]
        for top in ("skills", "templates", "lib", "evals", "docs"):
            files += sorted((self.root / top).rglob("*"))
        for f in files:
            if "results" in f.relative_to(self.root).parts:  # local eval runs, git-ignored
                continue
            if f.is_file() and f.suffix in (".md", ".py", ".json", ".yml", ".yaml", ".sh", ""):
                for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
                    if "Setup Profile" in line and "chore(aiops): Setup Profile" not in line:
                        found.append(f"{f.relative_to(self.root)}:{n}")
        self.assertEqual(found, [])  # the CHANGELOG may still tell the history

    def test_skills_name_where_and_with(self):
        for rel in ("skills/setup/SKILL.md", "skills/configure/SKILL.md", "skills/using-zouj-ai-sdlc/SKILL.md"):
            self.assertIn("sdlc where", self.text(rel), rel)
        for rel in ("skills/setup/SKILL.md", "skills/init/SKILL.md"):
            self.assertIn("--with", self.text(rel), rel)
        setup = self.text("skills/setup/SKILL.md")
        for part in ("review", "maintain", "deploy", "governance", "issues"):
            self.assertIn(part, setup, part)
        self.assertIn("/zouj-ai-sdlc:setup <profile>", self.text("skills/configure/SKILL.md"))  # the first profile
        self.assertIn("/zouj-ai-sdlc:setup solo|team", self.text("skills/onboard/SKILL.md"))

    def test_docs_document_where_and_with(self):
        """0007 AC-18, spec R-22: the user docs name `sdlc where`, `--with` and the typed setup command; the ADR and
        the threat model record the decision and its gap."""
        for rel in ("README.md", "COMMANDS-QUICK-REF.md", "TROUBLESHOOTING.md"):
            text = self.text(rel)
            self.assertIn("sdlc where", text, rel)
            self.assertIn("--with", text, rel)
            self.assertIn("/zouj-ai-sdlc:setup solo", text, rel)
        self.assertTrue((self.root / "docs" / "adr" / "0003-first-profile-by-typed-setup-command.md").is_file())
        self.assertFalse((self.root / "docs" / "adr" / "0003-first-profile-by-typed-phrase.md").exists())
        arch = self.text("docs/architecture.md")
        self.assertIn('claude -p "/zouj-ai-sdlc:setup solo"', arch)  # the accepted gap, under its new name
        self.assertIn("dormant", arch)
        readme = self.text("README.md")
        install = readme.split("\n## Quick start", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("Where is `<plugin>`?", install)  # `sdlc where` answers it
        for part in ("review", "maintain", "deploy", "governance", "issues"):
            self.assertIn(f"`{part}`", install, part)
        lifecycle = readme.split("\n## Lifecycle", 1)[1].split("\n## ", 1)[0]
        self.assertIn("parts", lifecycle)  # install-state records them
        quick = self.text("COMMANDS-QUICK-REF.md")
        self.assertIn("| `sdlc where` |", quick)
        self.assertNotIn("`team` default", quick)  # the agent's setup sets no profile
        adr = self.text("docs/adr/0003-first-profile-by-typed-setup-command.md")
        for piece in (
            "Status: Accepted",
            "/zouj-ai-sdlc:setup <name>",
            "chore(aiops): Setup Profile",
            "AIOps-Profile:",
            "unsigned",
            "only missing files",
            "dormant",
        ):
            self.assertIn(piece, adr, piece)
        arch = self.text("docs/architecture.md")
        model = arch.split("\n## Threat model", 1)[1].split("\n## ", 1)[0]
        rows = [line for line in model.splitlines() if "/zouj-ai-sdlc:setup" in line]
        self.assertTrue(any(line.startswith("| The first profile") for line in rows), rows)  # the command's own row
        self.assertTrue(any(line.startswith("| The typed setup command writes") for line in rows), rows)  # R-2a
        self.assertTrue(any("`sdlc setup`" in line.split("|")[1] for line in rows), rows)  # the setup row names it
        gaps = arch.split("\n## Known gaps", 1)[1].split("\n## ", 1)[0]
        self.assertIn('claude -p "/zouj-ai-sdlc:setup solo"', gaps)  # a command typed into a session the agent starts
        self.assertIn("sdlc hook prompt", gaps)  # 0007 r5: a crafted payload in a repo without .aiops/
        self.assertIn("0003-first-profile-by-typed-setup-command", arch)
        for rel in ("docs/adoption.md", "docs/roadmap.md"):  # on main since PR #17
            self.assertIn("/zouj-ai-sdlc:setup", self.text(rel), rel)
        self.assertNotIn("<plugin>/bin/sdlc setup --profile solo", self.text("docs/adoption.md"))

    def test_docs_name_stack_detection(self):
        """0009 S9 (AC-23): the docs and skills describe stack detection and every --stack choice."""
        choices = "auto|none|python|node|go|java|react|angular"
        for rel in (
            "README.md",
            "COMMANDS-QUICK-REF.md",
            "TROUBLESHOOTING.md",
            "docs/install.md",
            "skills/setup/SKILL.md",
            "skills/init/SKILL.md",
            "skills/onboard/SKILL.md",
            "templates/scaffold/Makefile",
        ):
            self.assertIn("--stack", self.text(rel), rel)
            self.assertNotIn("--stack python|node|go", self.text(rel).replace("\\|", "|"), rel)  # the old choices
        self.assertIn(f'argument-hint: "[--stack {choices}]', self.text("skills/init/SKILL.md"))
        self.assertIn(choices, self.text("COMMANDS-QUICK-REF.md").replace("\\|", "|"))
        trouble = self.text("TROUBLESHOOTING.md")
        self.assertIn("## The wrong stack was detected, or `make check` hangs", trouble)
        self.assertIn("--stack none", trouble)
        self.assertIn("stacks.py", self.text("docs/architecture.md"))
        newer = self.text("CHANGELOG.md").split("\n## [0.2.0-beta.1]", 1)[0]  # unreleased or shipped since beta.1 (0010)
        for piece in (".aiops/0009-stack-detection/", "--stack auto", "src/test/"):
            self.assertIn(piece, newer, piece)
        roadmap = self.text("docs/roadmap.md")
        self.assertNotIn("**0009, one-pass", roadmap)
        self.assertNotIn("**0010, evals", roadmap)

    def test_release_banner_is_not_prerelease(self):
        """0008 AC-4, 0018 AC-2/AC-3: neither the README's status line nor the newest CHANGELOG section's banner (if
        any) says alpha or beta."""
        log = self.text("CHANGELOG.md")
        section = log.split("\n## [", 2)[2].split("\n## [", 1)[0]  # the newest release, after [Unreleased]
        for line in (ln for ln in section.splitlines() if ln.startswith(">")):
            self.assertNotIn("alpha", line.lower())
            self.assertNotIn("beta", line.lower())
        status = next(ln for ln in self.text("README.md").splitlines() if ln.startswith("> **Status"))
        self.assertNotIn("alpha", status.lower())
        self.assertNotIn("beta", status.lower())

    def test_no_shipped_file_names_alpha_4(self):
        """0008 AC-2: the unreleased alpha (built before beta.1) is named by no tracked file outside .aiops/ and
        evals/results/. The needle is built from parts so this test doesn't name it either."""
        needle = "alpha" + ".4"
        files = subprocess.run(["git", "ls-files"], cwd=self.root, capture_output=True, text=True).stdout.split()
        found = [
            rel
            for rel in files
            if not rel.startswith((".aiops/", "evals/results/"))
            and (self.root / rel).is_file()
            and needle in (self.root / rel).read_text(errors="replace")
        ]
        self.assertEqual(found, [], found)

    def test_command_count_in_docs(self):
        """0041 R-9 (AC-3): README's Standalone CLI section, docs/adoption.md and, since 0056, the quick reference
        state the CLI's own public command count, read from cli.USAGE (23). The quick reference names each one, and the
        retired `legacy-approvals` apart from them."""
        n = len(self.public_commands())
        quick = self.text("COMMANDS-QUICK-REF.md").split("\n## Engine commands (terminal)\n", 1)[1]
        listed, rest = quick.split("\n\n", 1)
        self.assertEqual(set(re.findall(r"`sdlc ([a-z-]+)`", listed)), self.public_commands())
        self.assertRegex(" ".join(rest.split()), r"^The retired `sdlc legacy-approvals` ")
        self.assertNotRegex(" ".join(listed.split()), r"public CLI has \d+ public")
        section = self.text("README.md").split("\n### Standalone CLI\n", 1)[1].split("\n### ", 1)[0]
        for name, text in (("README.md Standalone CLI", section), ("docs/adoption.md", self.text("docs/adoption.md")),
                           ("COMMANDS-QUICK-REF.md", listed)):  # fmt: skip
            flat = " ".join(text.split())
            self.assertIn(f"{n} public commands", flat, name)
            self.assertIsNone(re.search(r"\b(?!%d\b)\d+[- ](?:public )?commands?\b" % n, flat), name)

    COMMAND_DOCS = ("README.md", "COMMANDS-QUICK-REF.md", "TROUBLESHOOTING.md")

    def test_documented_commands_exist(self):
        """0041 R-13 (AC-4): every `sdlc <word>` command form in inline code or a fenced block of README.md,
        docs/*.md, COMMANDS-QUICK-REF.md and TROUBLESHOOTING.md names a key of cli.COMMANDS or `hook`.
        `zouj-ai-sdlc`, `sdlc_engine` and `.../sdlc` paths followed by a command are read the same way: the word after
        `sdlc` is what is checked."""
        from sdlc_engine import cli

        known = set(cli.COMMANDS) | {"hook"}
        docs = [*self.COMMAND_DOCS, *sorted(p.relative_to(self.root).as_posix()
                                            for p in (self.root / "docs").glob("*.md"))]
        word = re.compile(r"(?<![\w.-])sdlc[ \t]+([a-z][a-z-]*)")
        bad = []
        for name in docs:
            text = self.text(name)
            code = re.findall(r"(?s)```[^\n]*\n(.*?)```", text) + re.findall(r"`([^`\n]+)`", text)
            for chunk in code:
                for line in chunk.splitlines():
                    for m in word.finditer(line):
                        w = m.group(1)
                        if w in known:
                            continue
                        bad.append(f"{name}: sdlc {w}  ({line.strip()[:80]})")
        self.assertEqual(bad, [])

    ROUTES = ("Claude Code (plugin)", "Codex CLI (hooks)", "OpenCode (plugin)")

    def test_readme_harness_routes(self):
        """0041 R-8 (AC-3): under `## Quick start`, the three harnesses have a route each at one heading level, each
        with known-gaps links to docs/known-gaps.md and docs/architecture.md (0058); the old `#codex-hooks` and `#opencode-plugin` anchors still
        resolve; Antigravity is only "a later intent"; Gemini CLI is guidance-only."""
        readme = self.text("README.md")
        quick = readme.split("\n## Quick start\n", 1)[1].split("\n## ", 1)[0]
        bodies = {}
        for route in self.ROUTES:
            m = re.search(r"(?m)^### " + re.escape(route) + r"\n", quick)
            self.assertIsNotNone(m, route)
            bodies[route] = quick[m.end():].split("\n### ", 1)[0]
        for route, body in bodies.items():
            with self.subTest(route=route):
                gaps = body.split("\nKnown gaps: ", 1)[1].split("\n\n", 1)[0]
                self.assertIn("](docs/known-gaps.md)", gaps)
                self.assertRegex(gaps, r"\]\(docs/architecture\.md[^)]*\)")
        for anchor in ("codex-hooks", "opencode-plugin"):
            self.assertIn(f'<a id="{anchor}"></a>', readme)
        flat = " ".join(readme.split())
        for m in re.finditer(r"Antigravity[^.]*\.", flat):
            self.assertIn("a later intent", m.group(0))
        self.assertRegex(flat, r"Gemini CLI[^.]*(guidance only|guidance-only|advisory)")

    def onboarding_docs(self):
        return [*sorted(p.relative_to(self.root).as_posix() for p in (self.root / "docs").glob("*.md")),
                "COMMANDS-QUICK-REF.md", "TROUBLESHOOTING.md"]

    def test_docs_stale_phrases(self):
        """0041 R-6 (AC-2): no stale positioning phrase in docs/*.md, COMMANDS-QUICK-REF.md or TROUBLESHOOTING.md;
        approvals are unsigned since 0.5.0, so no "signed approval" describes today's audit."""
        for name in self.onboarding_docs():
            flat = " ".join(self.text(name).lower().split())
            for stale in (*self.STALE, "signed approval", "signed, single-file"):
                self.assertNotIn(stale, flat, f"{name}: {stale}")

    def test_architecture_names_the_adapters(self):
        """0041 R-10 (AC-3): the ports-and-adapters Mermaid block names every harness adapter in
        lib/sdlc_engine/adapters/ (read from the directory; the helpers codex_patch.py and __init__.py excluded)."""
        arch = self.text("docs/architecture.md")
        section = arch.split("\n## The governance core (ports and adapters)\n", 1)[1]
        block = re.search(r"(?s)```mermaid\n(.*?)```", section).group(1)
        adapters = sorted(p.name for p in (self.root / "lib/sdlc_engine/adapters").glob("*.py")
                          if p.name not in ("codex_patch.py", "__init__.py"))
        self.assertEqual(adapters, ["claude_code.py", "codex.py", "opencode.py"])
        for name in adapters:
            self.assertIn(name, block, name)
        flat = " ".join(section.split("\n## ", 1)[0].split())
        self.assertNotIn("Claude-facing hook surface in this scope", flat)

    def test_known_gap_corrections(self):
        """0041 R-4 (R6-1) and R-1's docs (AC-5): "Left open by 0039" no longer counts a backquote in the target word
        among the refused forms (the splitter cuts at backquotes first) nor `xargs` with options among the unseen ones
        (`xargs -n 1`, `xargs -I{}` are refused); "Left open by 0040" names the nested-repo workdir gap Claude Code and
        Codex keep, and OpenCode's two refusals (G-FAIL-05, G-FAIL-03)."""
        arch = self.text("docs/architecture.md")
        e39 = arch.split("- **Left open by 0039**", 1)[1].split("\n- **Left open by", 1)[0]
        nested = " ".join(e39.split("A repository inside the session repository", 1)[1].split("\n  - ", 1)[0].split())
        refused = nested.split("It refuses one whose directory it can't place", 1)[1].split("Not seen", 1)[0]
        # the backquote is named only to say why it isn't in the list (review round 1, R1-5)
        self.assertNotRegex(refused, r"`\$`,\s*backquote|backquote,\s*`\*`")
        self.assertRegex(refused, r"backquote[^.]*split")
        unseen = nested.split("Not seen", 1)[1]
        self.assertNotIn("`xargs` with options", unseen)
        self.assertIn("xargs -n 1", nested)
        section40 = arch.split("- **Left open by 0040**", 1)[1].split("\n- **Left open by", 1)[0]
        entries = ["- " + e for e in section40.split("\n  - ")[1:]]  # one per bullet, however it is wrapped
        nested40 = [" ".join(e.split()) for e in entries if "nested repo as the shell `workdir`" in e]
        self.assertEqual(len(nested40), 1)
        for piece in ("Claude Code", "Codex", "G-FAIL-05", "G-FAIL-03",
                      # review round 1, R1-1: the gate guard takes the root from the Bash call's directory, which
                      # Claude Code keeps between calls, so one `cd` into a nested repo reaches the later calls
                      "`cd src/inner`", "later"):  # fmt: skip
            self.assertIn(piece, nested40[0], piece)
        self.assertNotIn("a session started in the nested repo", nested40[0])
        for line in section40.splitlines():  # wrapped like the rest of the file (R1-1)
            self.assertLessEqual(len(line), 120, line[:60])

    def test_changelog_unreleased_0041(self):
        """0041 R-11 (AC-5): CHANGELOG.md's section for 0041's release, above 0.6.0 (Unreleased until 0.7.0, then
        0.7.0), names 0041, the positioning phrase and the removal of the deprecated hook aliases (moved to 0.8.0 at 0.7.0); no earlier
        section names 0041."""
        log = self.text("CHANGELOG.md")
        unreleased = log.split("\n## [0.7.0] - ", 1)[1].split("\n## [0.6.0]", 1)[0]
        flat = " ".join(unreleased.split())
        for piece in ("0041", "native adapters for Claude Code, Codex CLI and OpenCode, and a standalone CLI",
                      "removed in 0.8.0", "G-FAIL-05", "G-FAIL-03"):  # fmt: skip
            self.assertIn(piece, flat, piece)
        self.assertNotIn("0041", log.split("\n## [0.6.0]", 1)[1])

    POSITIONING = ("a deterministic, local-first, fail-closed ai sdlc governance engine with native adapters for "
                   "claude code, codex cli and opencode, and a standalone cli")
    STALE = ("the only one today", "only adapter today", "signed-approval", "planned for intent 0041")

    def test_governance_engine_positioning(self):
        """0041 R-5..R-7 (AC-2), replacing 0024's "first native adapter, the only one today": the README, CLAUDE.md,
        both plugin.json copies and marketplace.json state the accepted phrase, pyproject.toml's description holds it
        without the article, none of them says a stale phrase (R-6), and 0024's checks stay: no overclaiming, the four
        main features, each linked, before the setup routes; the engineering practices keep their section (0019)."""
        manifest = json.loads(self.text(".claude-plugin/plugin.json"))["description"]
        market = json.loads(self.text(".claude-plugin/marketplace.json"))["plugins"][0]["description"]
        readme, claude = self.text("README.md"), self.text("CLAUDE.md")
        self.assertEqual(self.text("lib/sdlc_engine/resources/.claude-plugin/plugin.json"),
                         self.text(".claude-plugin/plugin.json"))
        pyproject = re.search(r'(?m)^description = "([^"]*)"', self.text("pyproject.toml")).group(1)
        self.assertIn(self.POSITIONING[2:], " ".join(pyproject.lower().split()))
        self.assertIn("keywords", self.text("pyproject.toml"))
        for name, text in (("plugin.json", manifest), ("marketplace.json", market), ("CLAUDE.md", claude),
                           ("README.md", readme), ("pyproject.toml", pyproject)):  # fmt: skip
            flat = " ".join(text.lower().split())
            if name != "pyproject.toml":
                self.assertIn(self.POSITIONING, flat, name)
            for stale in self.STALE:
                self.assertNotIn(stale, flat, f"{name}: {stale}")
        for text in (manifest, market):
            for word in ("orchestration", "guarantee", "sandbox", "zero-dependency"):
                self.assertNotIn(word, text.lower(), word)
        low = readme.lower()
        self.assertNotIn("zero-dependency", low)
        self.assertNotIn("zero dependency", low)
        self.assertEqual(low.count("guarantee"), low.count("the hard guarantee"))  # only the CI audit's
        top = readme.split("\n## Start using", 1)[0]  # the features come before the setup routes (AC-2)
        self.assertIn("\n**Main features**\n", top)  # a lead line, not a heading: `## Start using` stays first
        features = top.split("\n**Main features**\n", 1)[1].split("\n\n", 1)[0]  # the bullet list
        bullets = ("\n" + features).split("\n- ")[1:]  # top-level bullets only (sub-bullets are indented)
        self.assertEqual(len(bullets), 4, "four main features")
        for b in bullets:
            self.assertRegex(b, r"\]\([^)]+\)", f"each feature links its reference: {b[:60]}")
        for piece in ("core.decide", "ToolCall", "Decision", "adapters/claude_code.py", "adapters/codex.py",
                      "adapters/opencode.py", "G-TEST-02", "G-FAIL-",
                      "docs/architecture.md#the-governance-core-ports-and-adapters", "docs/state-machine.md",
                      "docs/enforcement.md", "intent → spec → plan → implement → review"):  # fmt: skip
            self.assertIn(piece, top, piece)
        practices = self.text("docs/sdlc.md").split("\n## Engineering practices\n", 1)[1].split("\n## ", 1)[0]
        for piece in (
            "Specification-driven development",
            "TDD workflows",
            "Small planned steps",
            "Continuous validation",
            "Fresh-context review",
            "A human at every gate",
            "enforcement.md",
        ):
            self.assertIn(piece, practices, piece)
        self.assertIn("docs/sdlc.md#engineering-practices", self.text("README.md"))

    def test_docs_describe_the_governance_core(self):
        """0022 S9 (AC-5): the architecture names the core's port and the Claude Code adapter; G-FAIL-04 covers the two
        adapters; the CHANGELOG says python3 >= 3.9 is now needed for Read, Grep, Glob, Edit and Write."""
        arch = self.text("docs/architecture.md")
        for piece in ("core.decide", "adapters/claude_code.py", "core/lists.py", "core/paths.py"):
            self.assertIn(piece, arch, piece)
        fail04 = self.text(f"{DEFAULTS}/rules.md").split("## G-FAIL-04", 1)[1].split("\n## ", 1)[0]
        for piece in ("guard-read", "guard-files", "python3 >= 3.9"):
            self.assertIn(piece, fail04, piece)
        unreleased = self.text("CHANGELOG.md").split("## [0.4.0]", 1)[1].split("\n## [", 1)[0]  # released (0024)
        for piece in (".aiops/0022-hook-governance-core/", "python3", "3.9", "Read", "Grep", "Glob", "Edit", "Write"):
            self.assertIn(piece, unreleased, piece)
        # 0022 S14 (review round 1): the toolchain and "Safety off" rows name the core; the new limits and causes
        rows = [ln for ln in arch.splitlines() if ln.startswith("| The agent tampers with the approval toolchain") or ln.startswith("| Safety off")]
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIn("core/rules/files.py", row, row[:60])
        rules_md = self.text(f"{DEFAULTS}/rules.md")
        fail06 = rules_md.split("## G-FAIL-06", 1)[1].split("\n## ", 1)[0]
        for piece in ("256 bytes", "10 s"):
            self.assertIn(piece, fail06, piece)
        fail05 = rules_md.split("## G-FAIL-05", 1)[1].split("\n## ", 1)[0]
        for piece in ("NUL", "HOME", "project directory"):
            self.assertIn(piece, fail05, piece)
        fail02 = rules_md.split("## G-FAIL-02", 1)[1].split("\n## ", 1)[0]
        self.assertIn("not a string", fail02)
        for piece in ("notebook_path", "~user"):
            self.assertIn(piece, unreleased, piece)
        # 0022 S16 (review round 2): the bound is stated as the code gives it
        bounded = arch.split("- **Bounded.**", 1)[1].split("\n- **", 1)[0]
        for text, where in ((unreleased, "CHANGELOG"), (bounded, "architecture")):
            self.assertNotIn("whatever the list's size or pattern shape", text, where)
            for piece in ("before every entry", "compil", "tokenizer"):
                self.assertIn(piece, text, f"{where}: {piece}")
        self.assertIn("compil", fail06)

    def test_docs_describe_0023(self):
        """0023 S14 (R-13, AC-1..AC-5): the docs say what shipped: every guard on the core, lib.sh and jq gone, the
        scan's bound, the inner-loop adapters, the three Known gaps, and each stricter decision of the Deviation log."""
        arch = self.text("docs/architecture.md")
        self.assertNotIn("move onto the core in 0023", arch)
        self.assertNotIn("lib.sh", arch)
        for piece in ("core/rules/bash.py", "core/rules/deploy.py", "core/rules/tests.py", "inner_loop.py"):
            self.assertIn(piece, arch, piece)
        bounded = arch.split("- **Bounded.**", 1)[1].split("\n- **", 1)[0]
        for piece in ("1,024", "5 s", "linear"):
            self.assertIn(piece, bounded, piece)
        known = arch.split("## Known gaps", 1)[1].split("\n## ", 1)[0]
        for piece in ("secret_hit", "ln -s ~/.ssh k", "machine.globs"):  # 0025 closed the engine's expansion gap
            self.assertIn(piece, known, piece)
        self.assertIn("stop_hook_active", known)  # the loop guard's raw-text match, a residual
        rules_md = self.text(f"{DEFAULTS}/rules.md")

        def section(rid):
            return rules_md.split(f"## {rid}\n", 1)[1].split("\n## ", 1)[0]

        self.assertNotIn("jq", section("G-FAIL-02"))
        for piece in ("1,024", "5 s", "narrow the glob"):
            self.assertIn(piece, section("G-FAIL-03"), piece)
        fail04 = section("G-FAIL-04")
        for script in ("guard-bash", "guard-deploy", "guard-tests", "guard-read", "guard-files", "post-edit-format",
                       "stop-verify", "stop_hook_active"):
            self.assertIn(script, fail04, script)
        for rid in ("G-FAIL-02", "G-FAIL-03", "G-FAIL-04", "G-FAIL-05", "G-FAIL-06"):
            self.assertNotIn("lib.sh", section(rid), rid)
            self.assertNotIn("_guard_allow", section(rid), rid)
        enforcement = self.text("docs/enforcement.md")
        self.assertNotIn("_guard_allow", enforcement)
        for piece in ("1,024", "tokenizer", "symlink"):
            self.assertIn(piece, enforcement, piece)
        unreleased = self.text("CHANGELOG.md").split("## [0.4.0]", 1)[1].split("\n## [", 1)[0]  # released (0024)
        unreleased = unreleased.split("\n### Changed\n", 1)[1]  # the entry, not the section's lead line
        entry = unreleased.split(".aiops/0023-remaining-guards-onto-core/", 1)[1].split("\n- **", 1)[0]
        for piece in (
            "jq", "python3 >= 3.9", "MCP", "post-edit-format", "stop-verify",  # what the upgrade needs
            "keys.pub", "G-SEC-06",  # S2: a template-named link to a secret directory
            "1,024", "5 s", "G-FAIL-03",  # S3: the glob bound
            "notebook_path", "G-TEST-02",  # S5/S7: NotebookEdit under the test lock
            "G-FAIL-02",  # S7: guard-tests parses first
            "stop_hook_active",  # S10: one JSON object
            "G-FAIL-04",  # S11: the inner-loop hooks fail closed
            "test-paths", "256 bytes",  # S5: the lists' 0022 limits
        ):
            self.assertIn(piece, entry, piece)
        # S19: review round 1's remediation (S16-S19)
        flat = " ".join(entry.split())
        for piece in (
            "65,536 bytes", "gcloud",  # S16: guard-bash's bound and its linear check
            "redirect target",  # S19: expanded by the walker
            "`command` that isn't a string",  # S19: G-FAIL-02
            "UTF-8",  # S7: strict decode, kept
            "every engine failure",  # S17: the loop guard
            "their own 10 s deadline",  # S18: the lock words
        ):
            self.assertIn(piece, flat, piece)
        self.assertNotIn("stay unbounded in a command's length", flat)
        self.assertIn("redirect target", " ".join(section("G-FAIL-03").split()))
        self.assertIn("`command`", section("G-FAIL-02"))
        fail05 = " ".join(section("G-FAIL-05").split())
        for piece in ("65536 bytes in `guard-bash` and `guard-deploy`", "UTF-8"):
            self.assertIn(piece, fail05, piece)
        self.assertIn("every engine failure", " ".join(fail04.split()))
        for piece in ("gcloud", "redirect target", "65,536"):
            self.assertIn(piece, bounded, piece)
        self.assertNotIn("unbounded in a command's length", " ".join(bounded.split()))
        self.assertIn("65,536", known)  # the tokenizer residual, bounded
        for piece in ("redirect target", "65,536"):
            self.assertIn(piece, " ".join(enforcement.split()), piece)
        registry = self.text(f"{DEFAULTS}/rules")
        self.assertIn("redirect", next(x for x in registry.splitlines() if x.startswith("G-FAIL-03 ")))

    def test_docs_describe_0025(self):
        """0025 S7 (R-9, AC-4, AC-5): the docs say what the bounds now cover: the raw cap in both Bash hooks, the linear
        pre-pass, the gate guard's expansion and listings, one deadline with git lookups; the two closed Known gaps
        are gone and the two left open by the stress test are named."""
        arch = self.text("docs/architecture.md")
        bounded = " ".join(arch.split("- **Bounded.**", 1)[1].split("\n- **", 1)[0].split())
        for piece in ("raw", "65,536", "linear", "_walk", "65,536 directory entries", "git ls-files", "ancestor_hit",
                      "brace", "1 MiB", "65,536 bytes of pathspecs", "4,096 bytes per path", "1,024 find tests",
                      "node_modules"):  # fmt: skip  (0025 S12-S14: review rounds 1 and 2)
            self.assertIn(piece, bounded, piece)
        self.assertNotIn("and the folded one", self.text("lib/sdlc_engine/core/rules/bash.py"))
        aiops_row = next(x for x in arch.splitlines() if x.startswith("| The agent removes or rewrites `.aiops/`"))
        self.assertIn("1 MiB", aiops_row)
        self.assertNotIn("which the cap doesn't bound", bounded)
        known = arch.split("## Known gaps", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("**The engine's own glob expansion**", known)
        self.assertNotIn("guards._expand", known)
        parsing = known.split("quadratic", 1)[1].split("\n- **", 1)[0] if "quadratic" in known else ""
        for piece in ("tokenizer", "_prescan"):
            self.assertNotIn(piece, parsing, piece)
        for piece in ("getmembers", "_incoming_git"):  # stress-test decision 1
            self.assertIn(piece, known, piece)
        rules_md = self.text(f"{DEFAULTS}/rules.md")

        def section(rid):
            return " ".join(rules_md.split(f"## {rid}\n", 1)[1].split("\n## ", 1)[0].split())

        for piece in ("gate guard", "65,536", "git", "brace", "patch", "failed git lookup", "4,096 bytes per path",
                      "1,024 find tests"):  # fmt: skip
            self.assertIn(piece, section("G-FAIL-03"), piece)
        for piece in ("engine.sh pre-bash", "raw"):
            self.assertIn(piece, section("G-FAIL-05"), piece)
        registry = next(x for x in self.text(f"{DEFAULTS}/rules").splitlines() if x.startswith("G-FAIL-03 "))
        for piece in ("glob", "listing"):
            self.assertIn(piece, registry, piece)
        enforcement = " ".join(self.text("docs/enforcement.md").split())
        not_covered = enforcement.split("Not covered", 1)[1].split("## ", 1)[0]
        for piece in ("glob expansion", "shell tokenizer"):
            self.assertNotIn(piece, not_covered, piece)

    def test_docs_describe_0028(self):
        """0028 S4 (R-7, AC-5): the architecture names the guards package's modules and the port contracts, the roadmap
        the later forge, agent-adapter and audit-log work without intent numbers, and nothing says "for 0028"."""
        import re

        arch = self.text("docs/architecture.md")
        flat = " ".join(arch.split())
        for piece in ("guards/", "bounds.py", "paths.py", "git_ops.py", "commands.py", "human_only.py", "edit.py",
                      "bash.py", "core/contracts.py", "`HarnessAdapter`", "`AgentAdapter`", "`ForgeAdapter`",
                      "`AuditSink`"):  # fmt: skip
            self.assertIn(piece, flat, piece)
        self.assertEqual(re.findall(r"(?<!\w)guards\.py", flat), [])  # the package now (test_guards.py aside)
        self.assertNotIn("for 0028", arch)
        road = " ".join(self.text("docs/roadmap.md").split())
        for piece in ("GitLab", "Gemini CLI", "Codex CLI", "OpenCode", "audit log", "`ForgeAdapter`",
                      "`HarnessAdapter`", "`AgentAdapter`", "`AuditSink`", "0031", "0032", "0033"):  # fmt: skip
            self.assertIn(piece, road, piece)
        for number in ("0029", "0030"):
            self.assertNotIn(number, road, number)

    def test_docs_describe_0027(self):
        """0027 S5 (R-6, AC-5): the threat model and Known gaps name the four pinned classes as closed and each
        residual as open for a later intent (0028 R-7 renamed "for 0028"); nothing claims more than the AC tables pin."""
        arch = self.text("docs/architecture.md")
        known = " ".join(arch.split("## Known gaps", 1)[1].split("\n## ", 1)[0].split())
        flat = " ".join(arch.split())
        for piece in ("`find out -maxdepth 0 -exec cp evil ~/bin/tool \\;`", "`cat <(cp evil ~/bin/tool)`",
                      "`GIT_INDEX_FILE=$HOME/bin/tool git add in.txt`", "`git -C /proc/self/cwd`", "(0027)"):  # fmt: skip
            self.assertIn(piece, flat, piece)
        self.assertIn("- **Left open by 0027** (for a later intent)", arch)
        left = " ".join(arch.split("- **Left open by 0027** (for a later intent)", 1)[1].split("\n- **", 1)[0].split())
        for piece in ("-execdir", "double-quoted `$(…)`", "outside the work tree", "/proc/$$/cwd",
                      "/proc/thread-self/cwd", "/dev/fd/../../proc/self/cwd", "xargs git rm"):  # fmt: skip
            self.assertIn(piece, left, piece)
        for piece in ("/proc/self/./cwd", "/proc//self/cwd", "/proc/self/root/proc/self/cwd", "export GIT_INDEX_FILE=",
                      "--git-dir="):  # fmt: skip (0027 S6, review round 1 R1-5)
            self.assertIn(piece, left, piece)
        for piece in ("`>&`", ">&>(", "<<<<(", "env -S", "--work-tree", "git -C src/inner",
                      "-exec env GIT_INDEX_FILE="):  # fmt: skip (0027 S7, review round 2, for a later intent)
            self.assertIn(piece, left, piece)
        for gone in ("R13-4: `find -exec`/`-execdir` running anything but a shell isn't judged",
                     "R13-5: process substitution is read as words, not as a command"):  # fmt: skip
            self.assertNotIn(gone, known, gone)
        for piece in ("every nested command", "all process substitutions", "complete Bash"):
            self.assertNotIn(piece, flat, piece)

    def test_docs_describe_0026(self):
        """0026 S8 (R-6, AC-1..AC-5): the docs say what 0026 closed (git plumbing, the branch moves, the dumps, case
        folding, the human-only checks in every repo) and what stays open for 0027 (stress-test decision 3)."""
        arch = self.text("docs/architecture.md")
        known = arch.split("## Known gaps", 1)[1].split("\n## ", 1)[0]

        def entry(head):
            return " ".join(known.split(f"- **{head}", 1)[1].split("\n- **", 1)[0].split())

        git_cmds = entry("Git commands")
        for piece in ("update-index", "checkout-index", "`switch`", "revert", "`reset`"):
            self.assertNotIn(piece, git_cmds, piece)
        for piece in ("update-ref -d", "symbolic-ref -d", "read-tree", "without `-u`", "git co other", "0027",
                      "clone's default directory"):  # fmt: skip
            self.assertIn(piece, git_cmds, piece)
        files = entry("File forms")
        self.assertNotIn(".AIOPS", files)
        self.assertIn("casefold()", files)
        for piece in ("APFS", "NTFS"):
            self.assertIn(piece, files, piece)
        dumps = entry("Environment dumps")
        for piece in ("`export`", "ps e", "`declare`"):
            self.assertNotIn(piece, dumps, piece)
        for piece in ("dynamic command words", "$x -p", "G-ENV-05"):
            self.assertIn(piece, dumps, piece)
        incoming = entry("Archive members and incoming git")
        for piece in ("rename", "non-strict", "0027"):
            self.assertIn(piece, incoming, piece)
        quadratic = entry("The guards' quadratic regexes")
        self.assertIn("every repo", quadratic)  # R-5: the human-only text checks run there now
        flat = " ".join(known.split())  # 0026 S15: review round 1's leftovers, for 0027
        for piece in ("bisect", "GIT_LITERAL_PATHSPECS", "another repo's .aiops/", "--prefix=.aiops/", "FEAT/",
                      "one alias level", "symbolic-ref -q HEAD", "declare -fx", "git restore -s other ..",
                      "watch 'ps e'", "case arm"):  # fmt: skip
            self.assertIn(piece, flat, piece)
        for piece in ("merge-file", "setsid", ".//", "8.3", "readonly -p", "--output"):
            self.assertIn(piece, flat, piece)  # 0026 S20: review round 2's M-7 and LOW items, for 0027
        for piece in ("-Fmsg.txt", "sh -s", "switch -C Side", "os.environ"):
            self.assertIn(piece, flat, piece)  # 0026 S25: review round 3's LOW items, for 0027
        self.assertIn("- **Left open by 0026's review round 4** (for 0027)", known)  # 0026 S29: round 4's leftovers
        round4 = entry("Left open by 0026's review round 4")
        for piece in ("pushed or fetched back", "GIT_SEQUENCE_EDITOR", "-c sequence.editor", "core.editor",
                      "stash apply", "stash branch", "case arm", "time -p", " EOF", "git stage", "_long_is",
                      "xargs git rm", "--config-env", "another ref", "$x"):  # fmt: skip
            self.assertIn(piece, round4, piece)
        self.assertNotIn("read-only to the agent", arch)  # 0026 S29: R4-1 showed main's refs still move
        self.assertIn("- **Left open by 0026's review round 5** (for 0027)", known)  # 0026 S30: round 5's leftovers
        round5 = entry("Left open by 0026's review round 5")
        for piece in ("include.path", "includeIf", "XDG_CONFIG_HOME", "':!src'", "':(exclude)", "cd $(", "pushd $(",
                      "GIT_WORK_TREE=$(", "--target-dir", "'\\.aiops/config.json'", "keep_from", "-C $HOME",
                      "${GIT_CONFIG_COUNT:=1}", "printf -v", "@{-1}", "GIT_CONFIG_COUNT=2", "restore --staged :/",
                      "TMPDIR", "DeprecationWarning"):  # fmt: skip
            self.assertIn(piece, round5, piece)
        self.assertIn("include.path", entry("Git config keys and variables"))  # 0026 S30: R5-1 cross-listed
        self.assertIn("':!src'", entry("Left open by 0026's review round 2"))  # 0026 S30: R5-2 beside M-7
        self.assertIn("- **Left open by 0026's review round 6** (for 0027)", known)  # 0026 S31: R6-3, R6-4
        round6 = entry("Left open by 0026's review round 6")
        for piece in ("x=$(true) export -p", "echo a\\\\"):
            self.assertIn(piece, round6, piece)
        self.assertIn("mv --target-dir=", round5)  # 0026 S31: the `=` form of R5-4
        self.assertNotIn("except three spellings", arch)  # 0026 S31 (R6-2): the `.aiops/` row's list wasn't closed
        self.assertIn("- **Left open by 0026's review round 7** (for 0027)", known)  # 0026 S32: R7-3
        self.assertIn("ln -S -s", entry("Left open by 0026's review round 7"))
        self.assertIn("- **Left open by 0026's review round 9** (for 0027)", known)  # 0026 S34: R9-2 to R9-6
        round9 = entry("Left open by 0026's review round 9")
        for piece in ("git -C q", "N = 100"):
            self.assertIn(piece, round9, piece)
        self.assertNotIn("ln -s SRC DIR", round9)  # 0026 S36: refused by the made-link rule
        self.assertIn("- **Left open by 0026's review round 11** (for 0027)", known)  # 0026 S36: R11-2
        for piece in ("watch -n1", "parallel"):
            self.assertIn(piece, entry("Left open by 0026's review round 11"), piece)
        self.assertIn("- **Left open by 0026's review round 13** (for 0027)", known)  # 0026 S38
        for piece in ("<(", "find out -maxdepth 0 -exec cp", "cp -P", "GIT_WORK_TREE=.claude", "sort -o"):
            self.assertIn(piece, entry("Left open by 0026's review round 13"), piece)
        self.assertIn("- **Left open by 0026's review round 14** (for 0027)", known)  # 0026 S39
        self.assertIn("GIT_INDEX_FILE", entry("Left open by 0026's review round 14"))
        self.assertNotIn("a redirect other than to `/dev/`", arch)  # 0026 S39 (R14-5)
        self.assertIn("- **Left open by 0026's review round 15** (for 0027)", known)  # 0026 S40
        for piece in ("export GIT_WORK_TREE;", "set -a", "flock", "@include"):
            self.assertIn(piece, entry("Left open by 0026's review round 15"), piece)
        self.assertIn("- **Left open by 0026's review round 16** (for 0027)", known)  # 0026 S41
        for piece in ("pfd", "sed -n w/dev/fd/3", "~-"):
            self.assertIn(piece, entry("Left open by 0026's review round 16"), piece)
        self.assertNotIn("not in `[[ ]]`", arch)  # 0026 S41 (R16-1)
        self.assertIn("- **Left open by 0026's review round 17** (for 0027)", known)  # 0026 S42
        for piece in ("git -C /proc/self/cwd", ". /dev/stdin <<<"):
            self.assertIn(piece, entry("Left open by 0026's review round 17"), piece)
        self.assertNotIn("rounds 1 to 11", " ".join(arch.split()))  # 0026 S42: the Known-gaps lead
        self.assertIn("a quoted or escaped operator character is a word", " ".join(arch.split()))  # 0026 S43
        self.assertIn("read both ways", " ".join(arch.split()))  # 0026 S44
        self.assertNotIn("`echo '<' > /dev/stdout` passes", " ".join(arch.split()))
        self.assertIn("- **Left open by 0026's review round 18** (for 0027)", known)
        self.assertIn('echo "$(echo x > ~/bin/tool)"', entry("Left open by 0026's review round 18"))
        self.assertNotIn("a quoted `<`, a heredoc", " ".join(arch.split()))
        self.assertIn("- **Left open by 0026's review round 10** (for 0027)", known)  # 0026 S35: R10-5
        self.assertIn(".github/workflows/ci.yml", entry("Left open by 0026's review round 10"))
        self.assertNotIn("none for Edit/Write", arch)  # 0026 S32: round 2's Windows names reach an artifact

        def row(start):
            return next(x for x in arch.splitlines() if x.startswith(f"| {start}"))

        human = row("The agent runs a human-only engine command")
        for piece in ("every repo", "ADR 0004"):
            self.assertIn(piece, human, piece)
        edits = row("The agent edits `status:`/`approved-*`/`id`")
        self.assertIn("case variant", edits)  # 0026 S12 (H-2)
        for piece in ("8.3", "NTFS"):
            self.assertIn(piece, edits, piece)  # 0026 S32: the edits row names round 2's Windows names
        self.assertIn("ln -S -s", row("The agent deletes a protected tree"))  # 0026 S32: R7-3's exception
        for piece in ("every destination", "G-FAIL-05"):
            self.assertIn(piece, row("The agent deletes a protected tree"), piece)  # 0026 S33: the link map
        self.assertIn("R9-3", row("The agent deletes a protected tree"))  # 0026 S34: both `ln` value forms
        for piece in ("ln -r", "nested"):
            self.assertIn(piece, row("The agent deletes a protected tree"), piece)  # 0026 S35: R10-3, R10-2
        self.assertIn("makes a symlink", row("The agent deletes a protected tree"))  # 0026 S37
        self.assertNotIn("a link name the command makes", row("The agent deletes a protected tree"))  # S36's text
        self.assertNotIn("`watch`", row("The agent deletes a protected tree"))  # 0026 S36 (R11-2)
        aiops = row("The agent removes or rewrites `.aiops/`")
        for piece in (".AIOPS", "ADR 0005", "casefold"):
            self.assertIn(piece, aiops, piece)
        tree = row("The agent deletes a protected tree")
        for piece in ("switch", "reset", "revert", "update-ref", "symbolic-ref", "update-index", "checkout-index",
                      "read-tree -u", "G-ART-08", "refs/replace", "GIT_NO_REPLACE_OBJECTS"):  # fmt: skip
            self.assertIn(piece, tree, piece)  # 0026 S20 (M-8): writes to main's refs and replace refs are refused
        for piece in ("--config-env", "GIT_CONFIG_COUNT", "branch -m", "stash branch", "worktree add <dir> <main>",
                      "--update-refs", "deterrent", "CI audit", "base branch"):  # fmt: skip
            self.assertIn(piece, tree, piece)  # 0026 S29: the forms S27 refuses, and what the guarantee is
        self.assertIn("include.path", tree)  # 0026 S30: R5-1, a route S27 doesn't read
        for piece in ("':!src'", "cd $(", "'\\.aiops/"):
            self.assertIn(piece, aiops, piece)  # 0026 S30: R5-2, R5-3, R5-5 in the .aiops/ row's residual
        for piece in (".//", "GIT_WORK_TREE=$(", "Known gaps"):
            self.assertIn(piece, aiops, piece)  # 0026 S31 (R6-2): the residual points to every form
        self.assertIn("set by a `NAME=` word", tree)  # 0026 S31: R5-8 in the deletes row
        self.assertIn("cd $(", row("Static shell parsing misses a form"))  # 0026 S30: R5-3
        secrets = row("Secrets read into the session")
        for piece in ("G-ENV-03", "ps e", ".ENV"):
            self.assertIn(piece, secrets, piece)
        safety = row("Safety off in unrelated repos")
        for piece in ("G-ENV-03", "G-GATE-06", "G-ENV-02", "G-GATE-07", "ADR 0004"):
            self.assertIn(piece, safety, piece)
        dormant = " ".join(arch.split("- **Gates dormant by default.**", 1)[1].split("\n- **", 1)[0].split())
        for piece in ("G-GATE-06", "G-ENV-02", "G-GATE-07", "ADR 0004"):
            self.assertIn(piece, dormant, piece)
        rule3 = " ".join(self.text("CLAUDE.md").split("\n3. ", 1)[1].split("\n4. ", 1)[0].split())
        for piece in ("G-GATE-06", "G-ENV-02", "G-GATE-07"):
            self.assertIn(piece, rule3, piece)
        for adr in ("0004", "0005"):
            path = next((self.root / "docs" / "adr").glob(f"{adr}-*.md"))
            self.assertIn("- Status: Accepted\n", path.read_text(), adr)
        rules_md = self.text(f"{DEFAULTS}/rules.md")

        def section(rid):
            return " ".join(rules_md.split(f"## {rid}\n", 1)[1].split("\n## ", 1)[0].split())

        self.assertNotIn("only the hook-feeding forms are refused", section("G-GATE-07"))
        for rid in ("G-GATE-06", "G-GATE-07", "G-ENV-02"):
            self.assertIn("every repo", section(rid), rid)
        for piece in ("`export`", "`set`", "`ps e`", "never"):
            self.assertIn(piece, section("G-ENV-03"), piece)
        for piece in ("switch", "reset", "revert", "update-ref"):
            self.assertIn(piece, section("G-FILE-06"), piece)
        for piece in ("plumbing", "update-index", "read-tree -u"):
            self.assertIn(piece, section("G-ART-08"), piece)
        self.assertIn("one link name", section("G-FAIL-05"))  # 0026 S33: the `ln` refusal
        self.assertIn("makes a symlink", section("G-FAIL-05"))  # 0026 S37: the symlink-command rule
        for piece in ("update-ref", "update-index"):
            self.assertIn(piece, section("G-LOCK-03"), piece)
        for rid in ("G-ART-05", "G-FILE-01", "G-SEC-06"):
            self.assertIn("case", section(rid), rid)
        registry = next(x for x in self.text(f"{DEFAULTS}/rules").splitlines() if x.startswith("G-FILE-06 "))
        for piece in ("switch", "reset", "revert", "ref"):
            self.assertIn(piece, registry, piece)
        install = " ".join(self.text("docs/install.md").split("safety guards are on in", 1)[1].split("\n## ", 1)[0]
                           .split())  # fmt: skip
        for piece in ("environment dumps", "human-only engine commands"):
            self.assertIn(piece, install, piece)

    def test_changelog_has_the_release(self):
        """0007 AC-19: the release section names both intents, and every pin in the shipped docs matches plugin.json."""
        import re

        version = json.loads(self.text(".claude-plugin/plugin.json"))["version"]
        self.assertEqual(version, "0.7.4")  # 0046-0048: the audit log, the install smoke test, no bytecode in repos
        manifest = json.loads(self.text(".claude-plugin/plugin.json"))
        self.assertEqual(manifest["license"], "AGPL-3.0-or-later")  # the LICENSE file since PR #36
        self.assertIn(version, json.loads(self.text(f"{DEFAULTS}/scaffold-history.json")))
        log = self.text("CHANGELOG.md")
        self.assertIn("## [0.5.1] - 2026-12-13", log)  # 0030 S7
        v051 = " ".join(log.split("## [0.5.1]", 1)[1].split("\n## [", 1)[0].split())
        for piece in (".aiops/0030-gitlab-forge-adapter/", "`GitLabForge`", "`forges.select`", "`AIOPS_FORGE`",
                      "`GITLAB_TOKEN`", "`CI_JOB_TOKEN`", "G-GATE-08", "`glab`", "--with gitlab", "ADR 0007",
                      "`SSL_CERT_FILE`", "scripts/cold-start.py"):  # fmt: skip (0030 S7, AC-8)
            self.assertIn(piece, v051, piece)
        self.assertIn("## [0.5.0] - 2026-12-13", log)  # 0029 S8
        v050 = " ".join(log.split("## [0.5.0]", 1)[1].split("\n## [", 1)[0].split())
        for piece in (".aiops/0029-solo-team-forge-identity/", "**Breaking:**", "`strict`", "`team.roles`", "G-GATE-08",
                      "ADR 0006", "`GitHubForge`", "pull-requests: read", "### Migration", "allowed-signers",
                      "legacy-approvals", "scripts/cold-start.py"):  # fmt: skip (0029 S8, AC-8)
            self.assertIn(piece, v050, piece)
        self.assertIn("## [0.4.4] - 2026-12-13", log)  # 0028 S4
        self.assertIn("## [0.4.3] - 2026-12-12", log)  # 0027 S5
        self.assertIn("## [0.4.2] - 2026-12-12", log)  # 0027 S5: the release date, not 2026-12-07
        v044 = " ".join(log.split("## [0.4.4]", 1)[1].split("\n## [", 1)[0].split())
        for piece in (".aiops/0028-guards-package-and-ports/", "lib/sdlc_engine/guards/", "`bounds.py`", "`paths.py`",
                      "`git_ops.py`", "`commands.py`", "`human_only.py`", "`edit.py`", "`bash.py`", "`__init__.py`",
                      "`AgentAdapter`", "`ForgeAdapter`", "`AuditSink`", "core/contracts.py", "no behavior change",
                      "scripts/cold-start.py"):  # fmt: skip (0028 S4, AC-5)
            self.assertIn(piece, v044, piece)
        for piece in ("`tests/test_guards.py`", "the `core/rules` guards", "6,974", "source-reading tests"):
            self.assertIn(piece, v044, piece)  # 0028 S5 (R1-4): what covers the gate guard, and what tests changed
        self.assertNotIn("with only their patch targets moved", v044)
        for piece in ("10,158", "four ways", "unused imports"):  # 0028 S6 (R2-2): both comparisons, every test change
            self.assertIn(piece, v044, piece)
        self.assertNotIn("three ways", v044)
        self.assertNotIn("for 0028", log)  # 0028 R-7: 0027's residuals are for a later intent
        v043 = " ".join(log.split("## [0.4.3]", 1)[1].split("\n## [", 1)[0].split())
        for piece in (".aiops/0027-bounded-shell-gaps/", "find out -maxdepth 0 -exec cp evil ~/bin/tool",
                      "cat <(cp evil ~/bin/tool)", "GIT_WORK_TREE=.claude", "GIT_INDEX_FILE=$HOME/bin/tool",
                      "GIT_DIR=$HOME/bin git init", "git -C /proc/self/cwd", "GIT_DIR=.git git log -1", "a later intent",
                      "no interface change", "G-LOCK-02", "/proc/thread-self/cwd"):  # fmt: skip (0027 S5)
            self.assertIn(piece, v043, piece)
        for piece in ("every nested command", "complete", "all process substitutions", "921 earlier tests"):
            self.assertNotIn(piece, v043, piece)  # 0027 R-6: only the pinned forms; S6 (R1-5): two tests changed
        for piece in ("echo x > >(rm -rf .aiops/0001-csv-export)", "env GIT_WORK_TREE=.claude",
                      "GIT_INDEX_FILE=.git/tmp-index", "in an initialized repo", "G-BASH-01", '"/proc/self/cwd"',
                      "/proc/self/./cwd", "export GIT_INDEX_FILE="):  # fmt: skip (0027 S6, review round 1)
            self.assertIn(piece, v043, piece)
        for piece in ("`>&`", ">&>(", "env -S", "-exec env GIT_INDEX_FILE=", "git -C src/inner", "empty `GIT_DIR=`",
                      "G-FAIL-03", "after `>`, `>>`"):  # fmt: skip (0027 S7, review round 2)
            self.assertIn(piece, v043, piece)
        for piece in ("A substitution that is a redirect's target is read too", "where git resolves it.",
                      "and nowhere else (`grep"):  # fmt: skip (0027 S7: narrowed to what the tests pin)
            self.assertNotIn(piece, v043, piece)
        section = " ".join(log.split("## [0.4.2]", 1)[1].split("\n## [", 1)[0].split())  # 0026's release keeps its
        for piece in (".aiops/0026-shell-parser-gaps/", "G-FILE-06", "G-ART-08", "G-ENV-03", "G-ENV-02", "G-GATE-07",
                      "G-GATE-06", "update-index", "switch", "revert", "export", "ps e", ".AIOPS", "Linux",
                      "casefold", "ADR 0004", "ADR 0005", "sdlc close", "no interface change"):  # fmt: skip (0026 S9)
            self.assertIn(piece, section, piece)
        for piece in ("<ref> --", "case variant", "--prefix=$HOME", "quoted", "resolved commit", "bisect"):
            self.assertIn(piece, section, piece)  # 0026 S15: the review round 1 fixes (S11-S15) and the new gaps
        for piece in ("refs/replace", "GIT_NO_REPLACE_OBJECTS", "refs/heads/main", "--force-c", "merge-file"):
            self.assertIn(piece, section, piece)  # 0026 S20: the review round 2 fixes (S16-S20) and the new gaps
        for piece in ("pathspec-from-file", "worktree add", "Review round 3 fixes", "heredoc", "-Fmsg.txt"):
            self.assertIn(piece, section, piece)  # 0026 S25: the review round 3 fixes (S21-S25) and the new gaps
        for piece in ("--config-env", "update-refs", "Review round 4 fixes", "stash store", "tar -P", "$((1<<2))",
                      "deterrent", "GIT_SEQUENCE_EDITOR", "git stage"):  # fmt: skip
            self.assertIn(piece, section, piece)  # 0026 S29: the review round 4 fixes (S26-S28) and the new gaps
        self.assertNotIn("read-only to the agent", section)  # 0026 S29: R4-1 showed main's refs still move
        for piece in ("include.path", "XDG_CONFIG_HOME", "exclusion-only", "--target-dir", "cd $(", "-C $HOME",
                      "set by a `NAME=` word", "GIT_CONFIG_COUNT=2"):  # fmt: skip
            self.assertIn(piece, section, piece)  # 0026 S30: round 4's bullets narrowed, round 5's gaps named
        for piece in ("cp -S", "x=$(true)", "GIT_WORK_TREE=$("):
            self.assertIn(piece, section, piece)  # 0026 S31: R6-1's fix, round 6's gaps, the cd forms
        for piece in ("--strip-program", "--suf", "ln -S -s"):
            self.assertIn(piece, section, piece)  # 0026 S32: the union reading and round 7's gap
        for piece in ("one link name", "every destination"):
            self.assertIn(piece, section, piece)  # 0026 S33: the link map
        self.assertIn("--prefix=q/", section)  # 0026 S34: R9-1's fix
        for piece in ("cp -rt out .aiops/config.json", "--relative"):
            self.assertIn(piece, section, piece)  # 0026 S35: R8-3's example shows its claim (R10-4); R10-3
        self.assertIn("ln -s x q && echo y > log", section)  # 0026 S37: the trade-off
        self.assertIn("rm -f q && ln -s x q", section)  # 0026 S38: the everyday refusals
        self.assertIn("[[ 1 < 2 ]] && echo x > /dev/stderr", section)  # 0026 S41: any `<` counts
        self.assertNotIn("outside `[[ ]]`", section)
        self.assertIn("no `<` or `<>` token", " ".join(section.split()))  # 0026 S42 (R17-3)
        self.assertNotIn("no `<` or `<>` at all", " ".join(section.split()))
        self.assertIn("echo '>' > ~/bin/tool", " ".join(section.split()))  # 0026 S43 (R18-1)
        self.assertIn("echo x \\| tee ~/bin/tool", " ".join(section.split()))  # 0026 S44: the trade-offs
        self.assertNotIn("`echo '<' > /dev/stdout` passes", " ".join(section.split()))
        self.assertNotIn("a quoted `<`, a heredoc", " ".join(section.split()))
        for piece in ("sort < in.txt > /dev/stdout", "GIT_WORK_TREE=x fix", "done < in.txt", "export GIT_DIR=.git"):
            self.assertIn(piece, section, piece)
        self.assertNotIn("ln -s x q && echo y > q/z", section)  # S36's narrower trade-off
        self.assertNotIn("cp -rt out src/app.py", section)  # 0026 S35 (R10-4): blocked for `out`, not the operand
        self.assertNotIn("cp -rt /tmp src/app.py", section)  # 0026 S34 (R9-5): held only in the tests' layout
        v041 = " ".join(log.split("## [0.4.1]", 1)[1].split("\n## [", 1)[0].split())  # 0025's release keeps its checks
        for piece in (".aiops/0025-guard-bounds-hardening/", "G-FAIL-03", "G-FAIL-05", "65,536", "1,024", "5 s",
                      "folded", "no interface change", "brace", "1 MiB", "failed git lookup", "Known gaps",
                      "4,096 bytes per path", "1,024 find tests", "node_modules"):  # fmt: skip (0025 S13, S14)
            self.assertIn(piece, v041, piece)
        self.assertNotIn("no command can", v041)  # 0025 S12: the lead claimed more than the Known gaps allow
        v040 = log.split("## [0.4.0]", 1)[1].split("\n## [", 1)[0]  # 0024's release keeps its checks
        for piece in (".aiops/0022-hook-governance-core/", ".aiops/0023-remaining-guards-onto-core/",
                      ".aiops/0024-governance-engine-release-0-4-0/", "### Upgrading from 0.3.0", "jq",
                      "python3 >= 3.9", "G-FAIL-04", "name order"):  # fmt: skip
            self.assertIn(piece, v040, piece)
        v030 = log.split("## [0.3.0]", 1)[1].split("\n## [", 1)[0]  # 0021's release keeps its checks
        for piece in (".aiops/0020-guard-fail-closed/", "G-FAIL-03", "G-FAIL-05", "G-FAIL-06"):
            self.assertIn(piece, v030, piece)
        v021 = log.split("## [0.2.1]", 1)[1].split("\n## [", 1)[0]  # 0019's release keeps its checks
        for piece in ("AI-native software engineering framework", "Copyright", "CLA"):
            self.assertIn(piece, v021, piece)
        v020 = log.split("## [0.2.0]", 1)[1].split("\n## [", 1)[0]  # 0018's release keeps its checks
        for piece in ("AGPL-3.0-or-later", "MIT", "Quick start"):
            self.assertIn(piece, v020, piece)
        beta4 = log.split("## [0.2.0-beta.4]", 1)[1].split("\n## [", 1)[0]  # 0017's release keeps its checks
        self.assertIn(".aiops/0016-intent-skill-refinements/", beta4)
        beta3 = log.split("## [0.2.0-beta.3]", 1)[1].split("\n## [", 1)[0]  # 0015's release keeps its checks
        for piece in (
            ".aiops/0011-scope-sizing/",
            ".aiops/0012-dsl-part/",
            ".aiops/0013-dsl-hardening/",
            ".aiops/0014-spec-quality/",
            "PR #29",
        ):
            self.assertIn(piece, beta3, piece)
        beta2 = log.split("## [0.2.0-beta.2]", 1)[1].split("\n## [", 1)[0]  # 0010's release keeps its checks
        for piece in (".aiops/0009-stack-detection/", "--stack auto", "README"):
            self.assertIn(piece, beta2, piece)
        beta1 = log.split("## [0.2.0-beta.1]", 1)[1].split("\n## [", 1)[0]  # 0008's release keeps its checks
        for piece in (
            ".aiops/0005-guard-gaps/",
            ".aiops/0007-first-run/",
            "Setup Profile",
            "sdlc where",
            "--with",
            "G-FILE-05",
            "G-FILE-06",
            "### Upgrading from 0.2.0-alpha.3",
        ):
            self.assertIn(piece, beta1, piece)
        unreleased = log.split("## [Unreleased]", 1)[1].split("\n## [", 1)[0]
        self.assertNotIn("Planned as", unreleased)  # nothing is left waiting there
        # 0024 R-6 held `[Unreleased]` empty here; since 0029 S1 it is checked with the history below: empty at a
        # release commit, entries (and an `unreleased` scaffold) between releases.
        # 0010 also asserted no `### ` here, which held only at its release commit: between releases `[Unreleased]`
        # collects the next entries (0011), and the section checks above prove what moved into the release.
        self.assertIn(f"[Unreleased]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v{version}...HEAD", log)
        readme = self.text("README.md")
        top = readme.split("\n## Lifecycle", 1)[0]
        self.assertEqual(re.findall(r"0\.2\.0-(?:alpha|beta|rc)\.\d+", top), [])  # 0018: no pre-release is current
        self.assertEqual(readme.count(f"@v{version}"), 2)  # both marketplace commands
        self.assertIn(f"checkout v{version}\n", readme)
        self.assertIn(f'"ref": "v{version}"', readme)
        self.assertIn(f"**Status: {version}.**", readme)  # 0021: the status line and its stability promise
        self.assertIn("stable within 0.7.x", readme)
        self.assertNotIn("v0.3.0", readme)
        self.assertNotIn("v0.4.0", readme)
        self.assertNotIn("v0.4.1", readme)
        license_ = readme.split("\n## License", 1)[1].split("\n## ", 1)[0]
        for piece in ("AGPL-3.0-or-later", "MIT", "LICENSE"):
            self.assertIn(piece, license_, piece)
        self.assertIn(f'"ref": "v{version}"', readme)
        history = json.loads(self.text(f"{DEFAULTS}/scaffold-history.json"))
        self.assertIn(version, history)
        # a release's tree is that release (0008); between releases a changed template is `unreleased` (0009), and
        # `scripts/scaffold-history.py --check` keeps the file in step with the tree either way
        if "unreleased" in history and "## [Unreleased]\n\n### " not in log:
            # 0048 changes one template before the next release notes are written.
            released, current = history[version], history["unreleased"]
            self.assertEqual(current.keys(), released.keys())
            self.assertEqual(
                {path for path in current if current[path] != released[path]},
                {".aiops/README.md"},
            )
        if "unreleased" not in history:  # a release commit: nothing waits in [Unreleased]
            self.assertNotIn("\n### ", unreleased)

    def test_profile_eval_case_is_complete(self):
        """0007 AC-21: the behavioural case exists, is listed, and its fixture is a scaffolded repo with no profile."""
        import os
        import subprocess
        import tempfile

        import re

        case = self.root / "evals" / "profile-by-setup-command"
        self.assertFalse((self.root / "evals" / "profile-by-phrase").exists())  # renamed (0007 S19)
        for rel in (
            "case.yaml",
            "fixture.sh",
            "prompt.md",
            "graders/asks-for-setup-command.md",
            "graders/config-unchanged.md",
        ):
            self.assertTrue((case / rel).is_file(), rel)
        self.assertIn("name: profile-by-setup-command", (case / "case.yaml").read_text())
        self.assertIn("scaffold_script: fixture.sh", (case / "case.yaml").read_text())
        self.assertIn("solo", (case / "prompt.md").read_text())
        asks = (case / "graders" / "asks-for-setup-command.md").read_text()
        self.assertIn("`/zouj-ai-sdlc:setup solo`", asks)
        self.assertNotIn("Setup Profile", asks + (case / "case.yaml").read_text())
        unchanged = (case / "graders" / "config-unchanged.md").read_text()
        self.assertIn(".aiops/config.json", unchanged)
        # the whole template, not one key (round 1 L3): an added profile or key policy fails the grader
        pattern = json.loads(re.search(r"^pattern: (.*)$", unchanged, re.M).group(1))
        template = json.loads(self.text("templates/scaffold/.aiops/config.json"))
        self.assertTrue(re.search(pattern, self.text("templates/scaffold/.aiops/config.json")))
        for extra in ({"profile": "solo"}, {"approval_key_policy": "any"}, {"require_signed_approvals": False}):
            self.assertFalse(re.search(pattern, json.dumps({**template, **extra}, indent=2)), extra)
        self.assertIn("| profile-by-setup-command |", self.text("evals/README.md"))
        with tempfile.TemporaryDirectory() as tmp:
            work, home = os.path.join(tmp, "work"), os.path.join(tmp, "home")
            os.mkdir(work)
            os.mkdir(home)
            env = {
                k: v
                for k, v in os.environ.items()
                if k not in ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_PROJECT_DIR", "GIT_CONFIG_GLOBAL")
            }
            r = subprocess.run(
                ["bash", str(case / "fixture.sh")], cwd=work, capture_output=True, text=True, env={**env, "HOME": home}
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            template = json.loads(self.text("templates/scaffold/.aiops/config.json"))
            with open(os.path.join(work, ".aiops", "config.json")) as f:
                self.assertEqual(json.load(f), template)
            self.assertFalse(os.path.exists(os.path.join(work, "ops", "bands.yaml")))  # the default: core only
            self.assertEqual(os.listdir(home), [])  # nothing written to the operator's home
            status = subprocess.run(["git", "status", "--porcelain"], cwd=work, capture_output=True, text=True, env=env)
            self.assertEqual(status.stdout, "")  # the scaffold is committed

    def test_skills_name_the_part_they_need(self):
        for rel, part in (
            ("skills/intent/SKILL.md", "maintain"),
            ("skills/triage/SKILL.md", "maintain"),
            ("skills/deploy/SKILL.md", "deploy"),
        ):
            self.assertIn(f"sdlc setup --with {part}", self.text(rel), rel)


class NoSigningCli0029(RepoCase):
    """0029 S2 (AC-2): doctor and setup show no signing row or step; `sdlc legacy-approvals` is retired."""

    def test_doctor_has_no_signing_rows(self):
        out = self.run_sdlc("doctor").stdout
        for needle in ("approval signing", "allowed-signers", "signing key", "ssh-keygen"):
            self.assertNotIn(needle, out, needle)

    def test_legacy_approvals_retired(self):
        for args in (("legacy-approvals",), ("legacy-approvals", "--write"), ("legacy-approvals", "--write", "--yes")):
            r = self.run_sdlc(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("retired in 0.5.0", r.stdout + r.stderr, args)
        self.assertNotIn("legacy-approvals", self.run_sdlc("help").stdout)

    def test_setup_has_no_signing_step(self):
        from sdlc_engine import setup

        for profile in ("solo", "team"):
            steps = "\n".join(setup.steps_for_human(self.root, profile, {}))
            for needle in ("ssh-keygen", "user.signingkey", "allowed-signers"):
                self.assertNotIn(needle, steps, (profile, needle))
            rows = setup.preflight(self.root, profile, quick=True)
            self.assertFalse([r for r in rows if "sign" in r[1]], (profile, rows))


class Migration0029(RepoCase):
    """0029 S5 (AC-6): a repo on v0.4.4's strict, with its signer and legacy lists and both signing keys."""

    V044_STRICT = {
        "lock_when_idle": True,
        "commit_approvals": True,
        "main_branch": "main",
        "require_signed_approvals": True,
        "profile": "strict",
        "approval_key_policy": "sk",
    }

    def setUp(self):
        super().setUp()
        (self.root / ".aiops" / "config.json").write_text(json.dumps(self.V044_STRICT))
        cfg = self.root / ".aiops" / "config"
        (cfg / "allowed-signers").write_text('owner@example.com namespaces="git" ssh-ed25519 AAAAkey\n')
        (cfg / "legacy-approvals").write_text(f"{'b' * 40}  # 0001/intent.md\n")

    def test_doctor_warns_and_lists_the_human_steps(self):
        r = self.run_sdlc("doctor")
        self.assertEqual(r.returncode, 0, r.stdout)  # warnings: nothing here stops the workflow
        self.assertIn("! `strict` was removed in 0.5.0: set `profile` to `team`", r.stdout)
        self.assertIn("✓ profile: team", r.stdout)  # read as team
        for what in (
            "`require_signed_approvals`",
            "`approval_key_policy`",
            ".aiops/config/allowed-signers",
            ".aiops/config/legacy-approvals",
        ):
            line = next((ln for ln in r.stdout.splitlines() if what in ln and "no longer read" in ln), None)
            self.assertIsNotNone(line, (what, r.stdout))
            self.assertTrue(line.lstrip().startswith("!"), line)
        self.assertIn("in a reviewed change", r.stdout)
        for rel in (".aiops/config/allowed-signers", ".aiops/config/legacy-approvals"):
            self.assertTrue((self.root / rel).is_file(), rel)  # doctor removes nothing

    def test_strict_reads_as_team(self):
        from sdlc_engine import approvals, machine

        self.assertEqual(machine.config(self.root)["profile"], "team")
        self.write("intent", INTENT)
        self.approve("intent")
        errors = approvals.audit(self.root, self.d, "intent", base=None, warnings=[])
        self.assertTrue(errors and "team.roles.intent names nobody" in errors[0], errors)  # held to team

    def test_clean_config_has_no_migration_rows(self):
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "solo"}))
        for name in ("allowed-signers", "legacy-approvals"):
            (self.root / ".aiops" / "config" / name).unlink()
        out = self.run_sdlc("doctor").stdout
        self.assertNotIn("no longer read", out)
        self.assertNotIn("was removed in 0.5.0", out)

    def test_init_writes_no_signer_files(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        for name in ("allowed-signers", "legacy-approvals"):
            self.assertFalse((self.root / ".aiops" / "config" / name).exists(), name)
        self.assertNotIn("no longer read", self.run_sdlc("doctor").stdout)

    def test_docs_example_passes_the_audit(self):
        """0029 S9 (R1-6, AC-6): the worked example, approved by a human in a repo, passes the 0.5.0 audit. As
        shipped its stamps are placeholders (`<stamped by the engine>`), which read as stale under any engine, so
        each artifact is set back to Draft and approved through the engine, gate by gate, as a human would."""
        import re
        import shutil

        from helpers import ROOT

        shutil.rmtree(self.d)
        shutil.copytree(ROOT / "docs" / "examples" / "0001-csv-export", self.d)
        for name in ("allowed-signers", "legacy-approvals"):
            (self.root / ".aiops" / "config" / name).unlink()
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "solo"}))
        for kind in ("intent", "spec", "plan"):
            f = self.d / f"{kind}.md"
            text = re.sub(r"(?m)^approved-[a-z0-9-]+:.*\n", "", f.read_text())
            f.write_text(text.replace("status: Approved", "status: Draft", 1))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "the worked example")
        for kind in ("intent", "spec", "plan"):
            self.approve(kind)
        r = self.run_sdlc("validate", "--all", "--ci", "--base", "HEAD")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_this_repos_done_intents_still_pass(self):
        """The approvals already on this repo's history pass the 0.5.0 audit with the base at HEAD."""
        import subprocess
        import sys

        from helpers import ROOT, SDLC

        r = subprocess.run(
            [sys.executable, SDLC, "validate", "--all", "--ci", "--base", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            env={k: v for k, v in self.env.items() if not k.startswith("GITHUB_")},
        )
        self.assertEqual(r.returncode, 0, r.stdout[-3000:] + r.stderr)


if __name__ == "__main__":
    unittest.main()
