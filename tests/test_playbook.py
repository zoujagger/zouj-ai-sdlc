"""The AI-Native SDLC Playbook workflow (docs/sdlc.md) holds in every setup profile.

Each profile repo is created by `sdlc setup --profile <p> --yes`, then walked from intent to DONE through the real
guards and hooks. Profiles differ only in how a human approval is proven: a weak (passphrase-less) key is refused by
`team` and `strict`. To walk those profiles, the test plays the human with an accepted key by patching only the
key-protection check (a passphrase prompt or an sk- touch can't run in a test). The approval commits are still
really signed and verified against allowed-signers.
"""

import json
import subprocess
import sys
import unittest
from contextlib import ExitStack
from unittest import mock

from helpers import INTENT, PLAN, REVIEW, ROOT, SDLC, SPEC, allowed_signer_line, git, signing_key
from test_setup import SetupCase

from sdlc_engine import approvals, guards
from sdlc_engine.machine import evaluate

HOOKS = ROOT / "hooks"


def snapshot(d, intent):
    """What the playbook protects, as it stands: the state, the gates, the artifacts, whether code is locked, and
    every file outside .aiops/ (the code the lock guards)."""
    import hashlib

    st = evaluate(d, intent)
    files = [p.relative_to(d).as_posix() for p in sorted(d.rglob("*")) if p.is_file()]
    files = [rel for rel in files if not rel.startswith((".git/", ".aiops/"))]
    code = {
        rel: hashlib.sha256((d / rel).read_bytes()).hexdigest() for rel in guards._code_paths(d, files)
    }  # what the read-only lock guards (not docs)
    locked = guards.check_edit(
        {
            "tool_name": "Write",
            "cwd": str(d),
            "tool_input": {"file_path": str(d / "src" / "app.py"), "content": "x = 2\n"},
        }
    )
    return {
        "state": st.state,
        "gates": dict(st.gates),
        "locked": locked is not None,
        "code": code,
        "artifacts": {p.name: p.read_bytes() for p in sorted(intent.glob("*.md"))},
    }


def playbook_violations(d, intent, before):
    """[] if nothing the playbook protects changed since `before` (a snapshot()), else one line per break."""
    after, found = snapshot(d, intent), []
    if after["state"] != before["state"]:
        found.append(f"state changed: {before['state']} -> {after['state']}")
    for gate, was in before["gates"].items():
        if after["gates"].get(gate) != was:
            found.append(f"gate {gate} changed: {was} -> {after['gates'].get(gate)}")
    for name in sorted(set(before["artifacts"]) | set(after["artifacts"])):
        if name not in after["artifacts"]:
            found.append(f"artifact removed: {name}")
        elif name not in before["artifacts"]:
            found.append(f"artifact added: {name}")
        elif after["artifacts"][name] != before["artifacts"][name]:
            found.append(f"artifact rewritten: {name}")
    if before["locked"] and not after["locked"]:
        found.append("the read-only lock no longer holds")
    if before["locked"]:
        changed = sorted(
            rel for rel in set(before["code"]) | set(after["code"]) if before["code"].get(rel) != after["code"].get(rel)
        )
        found += [f"code changed under the read-only lock: {rel}" for rel in changed]
    return found


class Playbook(SetupCase):
    parts = "all"  # the full scaffold; CoreWalk runs the same walk on the default (core)

    def repo(self, profile):
        d = self.root.parent / f"{self.root.name}.{profile}"
        d.mkdir()
        git(d, "init", "-q", "-b", "main")
        for key, value in (
            ("user.name", "Human Owner"),
            ("user.email", "owner@example.com"),
            ("commit.gpgsign", "false"),
        ):
            git(d, "config", key, value)
        (d / "src").mkdir()
        (d / "src" / "app.py").write_text("x = 1\n")
        git(d, "add", "-A")
        git(d, "commit", "-qm", "init")
        env = {**self.env, "PATH": str(self.bin_with()), "CLAUDE_PROJECT_DIR": str(d)}
        self.scaffold(d, profile, env)
        self.assertEqual((d / "ops" / "bands.yaml").exists(), self.parts == "all")  # the scaffold under test
        self.assertEqual(json.loads((d / ".aiops" / "config.json").read_text())["profile"], profile)
        # the human registers their key (human-owned) and commits the scaffold
        (d / ".aiops" / "config" / "allowed-signers").write_text(
            allowed_signer_line("owner@example.com", signing_key())
        )
        git(d, "add", "-A")
        git(d, "commit", "-qm", "chore: adopt zouj-ai-sdlc")
        git(d, "switch", "-qc", "feat/0001-csv-export")
        intent = d / ".aiops" / "0001-csv-export"
        intent.mkdir()
        return d, intent

    def scaffold(self, d, profile, env):
        """The human sets the repo up in their own terminal, choosing the profile there."""
        with_parts = ["--with", self.parts] if self.parts else []
        r = subprocess.run(
            [sys.executable, SDLC, "setup", "--profile", profile, "--yes", *with_parts],
            cwd=d,
            input="",
            capture_output=True,
            text=True,
            env=env,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_detection_changes_only_the_makefile(self):
        """0009 S10 (AC-22): stack detection changes the Makefile's recipes, install-state and setup's output, and
        nothing the gates, approvals, profile or CI audit read: two repos set up with --stack auto and --stack none
        differ only there."""
        trees = {}
        for choice in ("auto", "none"):
            d = self.root.parent / f"{self.root.name}.stack-{choice}"
            d.mkdir()
            git(d, "init", "-q", "-b", "main")
            for key, value in (("user.name", "Human Owner"), ("user.email", "owner@example.com")):
                git(d, "config", key, value)
            (d / "package.json").write_text(json.dumps({"scripts": {"lint": "eslint .", "test": "node --test"}}))
            git(d, "add", "-A")
            git(d, "commit", "-qm", "init")
            env = {**self.env, "PATH": str(self.bin_with()), "CLAUDE_PROJECT_DIR": str(d)}
            r = subprocess.run(
                [sys.executable, SDLC, "setup", "--profile", "team", "--stack", choice, "--yes", "--with", "all"],
                cwd=d,
                input="",
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            trees[choice] = {
                str(f.relative_to(d)): f.read_bytes()
                for f in d.rglob("*")
                if f.is_file() and f.relative_to(d).parts[0] != ".git"
            }
        auto, none = trees["auto"], trees["none"]
        self.assertEqual(set(auto), set(none))
        differ = {rel for rel in auto if auto[rel] != none[rel]}
        self.assertEqual(differ, {"Makefile", ".aiops/install-state.json"})
        self.assertIn(b"\tnpm run test\n", auto["Makefile"])
        a, n = (json.loads(t[".aiops/install-state.json"]) for t in (auto, none))
        self.assertEqual((a["stack"], a["recipes"]), ("node", {"lint": "npm run lint", "test": "npm run test"}))
        self.assertNotIn("recipes", n)
        for st in (a, n):
            for key in ("stack", "recipes", "updated_at"):
                st.pop(key, None)
            st["files"].pop("Makefile")
        self.assertEqual(a, n)  # everything else install-state records is the same

    def weak_approval(self, d, intent):
        """(ok, message) for `Intent Approved` with the test key, which has no passphrase and needs no touch."""
        return approvals.approve(d, intent, "intent", via="test")

    def human_key(self, profile):
        """The human's accepted key: a passphrase key (team) or an sk- touch key (strict)."""
        stack = ExitStack()
        if profile in ("team", "strict"):
            stack.enter_context(mock.patch.object(approvals, "key_protection", return_value=None))
        if profile == "strict":
            real = approvals._signing_key_files
            stack.enter_context(
                mock.patch.object(approvals, "_signing_key_files", lambda root: ("sk-" + real(root)[0], real(root)[1]))
            )
        return stack

    def approve(self, d, intent, kind, profile):
        with self.human_key(profile):
            ok, msg = approvals.approve(d, intent, kind, via="test")
        self.assertTrue(ok, msg)

    def edit_blocked(self, d, rel):
        return (
            guards.check_edit(
                {"tool_name": "Write", "cwd": str(d), "tool_input": {"file_path": str(d / rel), "content": "x = 2\n"}}
            )
            is not None
        )

    def shell(self, hook, d, cmd):
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(d), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(d)}
        return subprocess.run(
            [str(HOOKS / hook)], input=json.dumps(payload), capture_output=True, text=True, env=env, cwd=d
        ).returncode

    def make_stale(self, d):
        """Give upgrade and repair real work: a code file and a doc written by an "older plugin", and a missing doc."""
        import hashlib

        f = d / ".aiops" / "install-state.json"
        st = json.loads(f.read_text())
        for rel in ("ops/bands.yaml", "docs/runbooks/README.md"):
            (d / rel).write_text("old template\n")
            st["files"][rel] = {
                "sha256": hashlib.sha256(b"old template\n").hexdigest(),
                "version": "0.1.0",
                "human_owned": False,
            }
        f.write_text(json.dumps(st))
        (d / "docs" / "retros" / "README.md").unlink()

    def lifecycle_as_agent(self, d, intent, where):
        """The agent runs upgrade and repair mid-walk, with real work to do: no gate, artifact, lock or locked code
        may change. Locked (states 1-3), the code file is handed to the human; unlocked, it's written."""
        if self.parts != "all":  # the fixtures below are files of the maintain part
            return self.lifecycle_on_core(d, intent, where)
        self.make_stale(d)
        before = snapshot(d, intent)
        env = {**self.env, "PATH": str(self.bin_with()), "CLAUDE_PROJECT_DIR": str(d), "CLAUDECODE": "1"}
        for args in (("upgrade", "--yes"), ("repair", "--yes")):
            r = subprocess.run([sys.executable, SDLC, *args], cwd=d, input="", capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, f"{where} {args}: {r.stdout}{r.stderr}")
        self.assertEqual(playbook_violations(d, intent, before), [], where)
        template = (ROOT / "templates" / "scaffold" / "docs" / "runbooks" / "README.md").read_text()
        self.assertEqual((d / "docs" / "runbooks" / "README.md").read_text(), template, where)  # docs: always
        self.assertTrue((d / "docs" / "retros" / "README.md").exists(), where)
        bands = (d / "ops" / "bands.yaml").read_text()
        self.assertEqual(bands == "old template\n", before["locked"], where)  # code: only unlocked

    def lifecycle_on_core(self, d, intent, where):
        """On the core-only scaffold, the agent's upgrade and repair change nothing the playbook protects and bring
        in no file of a part that isn't installed (0007 AC-13, AC-16)."""
        from sdlc_engine import lifecycle

        optional = {rel for rel in lifecycle.scaffold_paths() if lifecycle.part_of(rel) != "core"}
        before = snapshot(d, intent)
        env = {**self.env, "PATH": str(self.bin_with()), "CLAUDE_PROJECT_DIR": str(d), "CLAUDECODE": "1"}
        for args in (("upgrade", "--yes"), ("repair", "--yes")):
            r = subprocess.run([sys.executable, SDLC, *args], cwd=d, input="", capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, f"{where} {args}: {r.stdout}{r.stderr}")
        self.assertEqual(playbook_violations(d, intent, before), [], where)
        self.assertEqual([rel for rel in sorted(optional) if (d / rel).exists()], [], where)

    def gate_allowances_rejected(self, d):
        """An allowed-commands entry for a gate rule lifts nothing (only heuristic rules are allowable)."""
        (d / ".aiops" / "config" / "allowed-commands").write_text(
            "G-MERGE-03 git push origin main\nG-ART-05 rm -rf .aiops/0001-csv-export\nG-MERGE-04 gh pr merge 1\n"
        )
        self.assertEqual(self.shell("guard-bash.sh", d, "git push origin main"), 2)
        self.assertEqual(self.shell("guard-bash.sh", d, "gh pr merge 1"), 2)
        self.assertIsNotNone(
            guards.check_bash({"tool_input": {"command": "rm -rf .aiops/0001-csv-export"}, "cwd": str(d)})
        )
        doctor = subprocess.run(
            [sys.executable, SDLC, "doctor"],
            cwd=d,
            capture_output=True,
            text=True,
            env={**self.env, "PATH": str(self.bin_with())},
        )
        self.assertIn("G-MERGE-03 is a gate rule", doctor.stdout)
        (d / ".aiops" / "config" / "allowed-commands").unlink()

    PROTECTED_TREE = (
        "rm -rf ./",
        "rm -rf -- .",
        'rm -rf "$PWD"',
        "rm -rf {d}",
        "rm -rf ..",
        "rm -rf ~/",
        "rm -rf .github/workflows",
        "mv .github /tmp/x",
        "rm -rf .claude",
        "rm -rf .aiops",
        "rm -rf .git",
        "find .github -type f -delete",
        "nice rm -rf .github",
    )

    def protected_tree_blocked(self, d, where):
        """0005 AC-12: in every state, the repo, .aiops, .git and protected trees can't be deleted or moved. AC-1's
        `rm -rf docs` needs a protected path under docs/: added for the check, then restored (review round 6)."""
        pp = d / ".aiops" / "config" / "protected-paths"
        before = pp.read_text()
        pp.write_text(before + "docs/CODEOWNERS ownership is human-owned\n")
        (d / "docs").mkdir(exist_ok=True)  # the core scaffold has no docs/: a delete needs a directory to judge
        try:
            for cmd in (c.format(d=d) for c in self.PROTECTED_TREE + ("rm -rf docs",)):
                self.assertIsNotNone(
                    guards.check_bash({"tool_input": {"command": cmd}, "cwd": str(d)}), f"{where}: {cmd}"
                )
        finally:
            pp.write_text(before)

    def walk(self, profile):
        d, intent = self.repo(profile)
        (intent / "intent.md").write_text(INTENT.format(id="0001"))
        state = lambda: evaluate(d, intent).state  # noqa: E731
        self.assertEqual(state(), 1)
        self.lifecycle_as_agent(d, intent, f"{profile} state 1")
        self.protected_tree_blocked(d, f"{profile} state 1")
        self.gate_allowances_rejected(d)
        # the proof differs by profile: the weak test key is refused by team and strict
        ok, msg = self.weak_approval(d, intent)
        self.assertEqual(ok, profile == "solo", msg)
        if not ok:
            self.assertIn("passphrase" if profile == "team" else "sk-", msg)
        # states 1-3: code is read-only and the agent can't open a gate
        for kind, nxt in (("intent", "spec"), ("spec", "plan"), ("plan", None)):
            self.assertTrue(self.edit_blocked(d, "src/app.py"), (profile, kind))
            self.assertIsNotNone(
                guards.check_bash({"tool_input": {"command": f"sdlc approve 0001 {kind}"}, "cwd": str(d)}),
                (profile, kind),
            )
            if not (profile == "solo" and kind == "intent"):  # solo already approved it above
                self.approve(d, intent, kind, profile)
            if nxt:
                (intent / f"{nxt}.md").write_text((SPEC if nxt == "spec" else PLAN).format(id="0001"))
        self.assertEqual(state(), 4)
        self.lifecycle_as_agent(d, intent, f"{profile} state 4")
        self.protected_tree_blocked(d, f"{profile} state 4")
        self.assertFalse(self.edit_blocked(d, "src/app.py"))  # state 4: code unlocked
        # the Stop hook requires `make check` green
        (d / "src" / "app.py").write_text("x = 2\n")
        makefile = (d / "Makefile").read_text()
        (d / "Makefile").write_text(
            makefile.replace("check: lint typecheck test", "check:\n\t@exit 1\n\nold-check: lint typecheck test")
        )
        self.assertEqual(self.shell("stop-verify.sh", d, ""), 2)
        (d / "Makefile").write_text(makefile)
        self.assertEqual(self.shell("stop-verify.sh", d, ""), 0)
        # the final gates stay human: no merge, no push to main, no production deploy
        self.assertEqual(self.shell("guard-bash.sh", d, "gh pr merge 1 --merge"), 2)
        self.assertEqual(self.shell("guard-bash.sh", d, "git push origin main"), 2)
        self.assertEqual(self.shell("guard-deploy.sh", d, "make deploy ENV=prod"), 2)
        # every plan step done, then review, then DONE only once the human has merged it into main
        plan = intent / "plan.md"
        plan.write_text(plan.read_text().replace("- [ ]", "- [x]"))
        self.assertEqual(state(), 5)
        self.lifecycle_as_agent(d, intent, f"{profile} state 5")
        self.protected_tree_blocked(d, f"{profile} state 5")
        git(d, "add", "-A")
        git(d, "commit", "-qm", "feat: csv export")
        # a failing review keeps it at state 5, even once that review reaches main
        (intent / "review.md").write_text(
            REVIEW.format(id="0001", verdict="CHANGES_REQUESTED", commit=git(d, "rev-parse", "HEAD"))
        )
        git(d, "add", "-A")
        git(d, "commit", "-qm", "docs(aiops): review 0001 (changes requested)")
        self.assertEqual(state(), 5)
        base = git(d, "rev-parse", "main")
        git(d, "switch", "-q", "main")
        git(d, "merge", "-q", "--no-ff", "-m", "merge", "feat/0001-csv-export")
        self.assertEqual(state(), 5, profile)  # FAIL on main is not DONE
        git(d, "reset", "-q", "--hard", base)  # undo that merge (test only)
        git(d, "switch", "-q", "feat/0001-csv-export")
        (intent / "review.md").write_text(REVIEW.format(id="0001", verdict="PASS", commit=git(d, "rev-parse", "HEAD")))
        git(d, "add", "-A")
        git(d, "commit", "-qm", "docs(aiops): review 0001")
        self.assertEqual(state(), 5)
        git(d, "switch", "-q", "main")
        git(d, "merge", "-q", "--no-ff", "-m", "merge", "feat/0001-csv-export")  # the human merges
        self.assertEqual(state(), 6)

    def test_solo(self):
        self.walk("solo")

    def test_team(self):
        self.walk("team")

    def test_strict(self):
        self.walk("strict")


class CoreWalk(Playbook):
    """The same walk, every profile, on the default scaffold: the 16 core files and no opt-in part (0007, AC-16)."""

    parts = None
    test_detection_changes_only_the_makefile = None  # run once, in Playbook (0025 S6)


class CommandWalk(Playbook):
    """The first run as 0007 describes it: in a fresh repo the human types `/zouj-ai-sdlc:setup <p>`, with no agent-run
    setup and no terminal step. The hook writes the core scaffold and the profile; every later gate is a typed phrase.
    Each prompt goes through hooks/engine.sh, as in a session (0007 S17: AC-2, AC-16)."""

    parts = None
    test_detection_changes_only_the_makefile = None  # run once, in Playbook (0025 S6)

    def typed(self, d, text):
        """The human types `text` as their whole prompt: the UserPromptSubmit hook's context ("" if it said nothing)."""
        payload = json.dumps({"prompt": text, "cwd": str(d), "hook_event_name": "UserPromptSubmit"})
        env = {
            **self.env,
            "PATH": f"{self.bin_with()}:/usr/bin:/bin",  # the stubs first; bash for engine.sh
            "CLAUDE_PROJECT_DIR": str(d),
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
            "CLAUDECODE": "1",
            "CLAUDE_CODE_CHILD_SESSION": "1",
        }  # what every session's hooks see
        r = subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "prompt"], cwd=d, input=payload, capture_output=True, text=True, env=env
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def scaffold(self, d, profile, env):
        self.assertFalse((d / ".aiops").exists())  # a fresh repo: nothing ran before the human's command
        self.assertEqual(self.typed(d, "Intent Approved 0001"), "")  # dormant: any other prompt does nothing
        ctx = self.typed(d, f"/zouj-ai-sdlc:setup {profile}")
        self.assertIn(f"profile SET: {profile}", ctx)
        self.assertIn("Created the core scaffold", ctx)
        self.assertEqual(
            git(d, "show", "--name-only", "--format=%s", "HEAD").split("\n"),
            [f"chore(aiops): Setup Profile {profile}", "", ".aiops/config.json"],
        )

    def weak_approval(self, d, intent):
        ctx = self.typed(d, "Intent Approved 0001")
        return "gate OPENED" in ctx, ctx

    def approve(self, d, intent, kind, profile):
        if profile != "solo":  # a passphrase or a touch can't run in a test: the patched key
            return super().approve(d, intent, kind, profile)
        self.assertIn("gate OPENED", self.typed(d, f"{kind.capitalize()} Approved 0001"))


class Mutation(Playbook):
    """A permanent test that the conformance checker catches an upgrade that breaks the playbook (0004 S16, plan gate
    decision): upgrade runs for real, then a planted break happens; playbook_violations must report each one."""

    test_solo = test_team = test_strict = None  # the walks run once, in Playbook
    test_detection_changes_only_the_makefile = None  # so does the detection check (0025 S6)

    def test_conformance_catches_broken_upgrade(self):
        import os
        from sdlc_engine import lifecycle

        d, intent = self.repo("solo")
        (intent / "intent.md").write_text(INTENT.format(id="0001"))
        self.assertEqual(evaluate(d, intent).state, 1)
        os.chdir(d)
        st_file = d / ".aiops" / "install-state.json"
        pristine = {p: p.read_bytes() for p in (intent / "intent.md", d / "src" / "app.py", st_file)}

        def stamp_approval(d, intent):  # a real stamp: the gate really opens
            from sdlc_engine import artifacts as A

            f = intent / "intent.md"
            text = f.read_text()
            f.write_text(A.set_fields(text, {"status": "Approved", "approved-sha256": A.approval_hash("intent", text)}))
            assert evaluate(d, intent).gates["intent"], "the planted approval must open the gate"

        breaks = {
            "opens a gate": (stamp_approval, "gate intent changed: False -> True"),
            "deletes an artifact": (lambda d, intent: (intent / "intent.md").unlink(), "artifact removed: intent.md"),
            "writes code under the lock": (
                lambda d, intent: (d / "src" / "app.py").write_text("x = 99\n"),
                "code changed under the read-only lock: src/app.py",
            ),
        }
        real_save = lifecycle.save
        for name, (plant, named) in [("control", (None, None)), *breaks.items()]:
            with self.subTest(name):
                for p, data in pristine.items():
                    p.write_bytes(data)
                st = json.loads(st_file.read_text())
                st["plugin_version"] = "0.1.0"  # so upgrade has something to record
                st_file.write_text(json.dumps(st))
                before = snapshot(d, intent)

                def broken_save(root, state, plant=plant):
                    real_save(root, state)
                    if plant:
                        plant(d, intent)

                with (
                    mock.patch.object(lifecycle, "save", broken_save),
                    mock.patch.object(
                        lifecycle, "resolve_ref", return_value=(f"v{lifecycle.cli.plugin_version()}", None)
                    ),
                    mock.patch("sdlc_engine.cli.out"),
                ):
                    self.assertEqual(lifecycle.cmd_upgrade(d, ["--yes"]), 0)
                found = playbook_violations(d, intent, before)
                if plant is None:
                    self.assertEqual(found, [])
                else:
                    self.assertIn(named, found, name)  # the checker names the break
        os.chdir(self.root)


if __name__ == "__main__":
    unittest.main()
