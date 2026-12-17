"""State engine: parsing, derived states, approvals, staleness, CI audit."""

import json
import unittest

from helpers import INTENT, PLAN, REVIEW, SPEC, RepoCase, git

from sdlc_engine import approvals
from sdlc_engine import artifacts as A
from sdlc_engine.machine import evaluate, lock
from sdlc_engine.schema import validate


class Artifacts(unittest.TestCase):
    def test_front_matter_strips_trailing_comments_but_keeps_hash_values(self):
        a = A.parse("---\nstatus: Draft   # Draft | Approved\nsource: #12\n---\nbody")
        self.assertEqual(a.get("status"), "Draft")
        self.assertEqual(a.get("source"), "#12")
        self.assertEqual(a.body, "body")

    def test_set_fields_replaces_and_appends(self):
        text = A.set_fields("---\nstatus: Draft  # c\n---\nbody\n", {"status": "Approved", "approved-by": "me"})
        self.assertEqual(A.parse(text).front, {"status": "Approved", "approved-by": "me"})
        self.assertTrue(text.endswith("body\n"))

    def test_plan_hash_ignores_progress_and_deviation_log(self):
        plan = PLAN.format(id="0001")
        ticked = plan.replace("- [ ] **S1**", "- [x] **S1**") + "| 2026-10-30 | S1 | renamed | clarity | abc |\n"
        self.assertEqual(A.approval_hash("plan", plan), A.approval_hash("plan", ticked))
        self.assertNotEqual(A.approval_hash("plan", plan), A.approval_hash("plan", plan.replace("Small.", "Big.")))

    def test_spec_hash_changes_with_body_but_not_front_matter(self):
        spec = SPEC.format(id="0001")
        self.assertEqual(A.approval_hash("spec", spec), A.approval_hash("spec", A.set_fields(spec, {"x": "1"})))
        self.assertNotEqual(A.approval_hash("spec", spec), A.approval_hash("spec", spec + "\nmore"))


class States(RepoCase):
    def state(self):
        return evaluate(self.root, self.d)

    def test_walks_the_five_states(self):
        self.assertEqual(self.state().state, 1)
        self.write("intent", INTENT)
        st = self.state()
        self.assertEqual((st.state, st.waiting_on), (1, "human"))
        self.assertIn("sdlc approve 0001 intent", st.next)
        self.approve("intent")
        self.assertEqual(self.state().state, 2)
        self.write("spec", SPEC)
        self.approve("spec")
        self.assertEqual(self.state().state, 3)
        self.write("plan", PLAN)
        self.approve("plan")
        st = self.state()
        self.assertEqual((st.state, st.steps_done, st.steps_total), (4, 0, 2))
        self.write("plan", (self.d / "plan.md").read_text().replace("- [ ]", "- [x]"))
        self.assertEqual(self.state().state, 5)
        self.assertIn("no review", self.state().detail)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "work")
        head = git(self.root, "rev-parse", "HEAD")
        self.write("review", REVIEW.format(id="0001", verdict="PASS", commit=head))
        st = self.state()
        self.assertEqual((st.state, st.waiting_on), (5, "human"))
        self.assertIn("merge", st.next)

    def test_review_goes_stale_when_code_changes(self):
        self.to_execution()
        self.write("plan", (self.d / "plan.md").read_text().replace("- [ ]", "- [x]"))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "work")
        self.write("review", REVIEW.format(id="0001", verdict="PASS", commit=git(self.root, "rev-parse", "HEAD")))
        (self.root / "src" / "app.py").write_text("x = 2\n")
        self.assertIn("changed after the review", self.state().detail)

    def test_done_once_review_is_on_main(self):
        self.to_execution()
        self.write("plan", (self.d / "plan.md").read_text().replace("- [ ]", "- [x]"))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "work")
        self.write("review", REVIEW.format(id="0001", verdict="PASS", commit=git(self.root, "rev-parse", "HEAD")))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "review")
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "feat/0001-csv-export")
        self.assertEqual(self.state().state, 6)

    def test_done_reported_on_feature_branch_after_merge(self):
        self.to_execution()
        self.write("plan", (self.d / "plan.md").read_text().replace("- [ ]", "- [x]"))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "work")
        self.write("review", REVIEW.format(id="0001", verdict="PASS", commit=git(self.root, "rev-parse", "HEAD")))
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "review")
        self.assertEqual(self.state().state, 5)  # before the merge: still waiting on the human
        git(self.root, "switch", "-q", "main")
        git(self.root, "merge", "-q", "--no-ff", "-m", "merge", "feat/0001-csv-export")
        git(self.root, "switch", "-q", "feat/0001-csv-export")
        self.assertEqual(self.state().state, 6)

    def test_editing_an_approved_spec_reopens_the_gate(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("spec", (self.d / "spec.md").read_text().replace("Export contacts.", "Export everything."))
        st = self.state()
        self.assertEqual(st.state, 2)
        self.assertIn("changed after it was approved", st.detail)

    def test_lock_follows_state_and_idle(self):
        self.assertTrue(lock(self.root)[0])  # state 1
        self.to_execution()
        self.assertFalse(lock(self.root)[0])  # state 4
        git(self.root, "switch", "-qc", "chore/x")
        self.assertTrue(lock(self.root)[0])  # no active intent (state/active not set)
        (self.root / ".aiops" / "state" / "active").write_text("0001\n")
        self.assertFalse(lock(self.root)[0])

    def test_copied_folder_does_not_open_gates(self):
        import shutil
        from sdlc_engine.machine import gate

        self.write("intent", INTENT)
        self.approve("intent")
        copy = self.root / ".aiops" / "0002-copy"
        shutil.copytree(self.d, copy)
        self.assertTrue(gate(self.d, "intent")[0])
        ok, why = gate(copy, "intent")
        self.assertFalse(ok)
        self.assertIn("id", why)
        self.assertEqual(evaluate(self.root, copy).state, 1)

    def test_initialized_when_tracked_but_missing(self):
        import shutil
        from sdlc_engine.machine import initialized

        self.write("intent", INTENT)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "intent")
        shutil.rmtree(self.root / ".aiops")
        self.assertTrue(initialized(self.root))
        self.assertTrue(lock(self.root)[0])

    def test_spike_profile_and_uninitialized_repo_do_not_lock(self):
        import os

        os.environ["SDLC_HOOK_PROFILE"] = "spike"
        self.assertFalse(lock(self.root)[0])
        del os.environ["SDLC_HOOK_PROFILE"]
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.assertFalse(lock(self.root)[0])


class Approvals(RepoCase):
    def test_approver_is_one_printable_line(self):
        # 0007 r11 security LOW: a multi-line user.name (repo-local, set while the gates are dormant) can't add
        # trailer lines to an approval or profile commit, or rewrite approved-by/closed-by
        git(self.root, "config", "user.name", "Mallory\nAIOps-Approval: plan 0001 sha256=00\x1b[2K")
        who = approvals.approver(self.root)
        self.assertNotIn("\n", who)
        self.assertNotIn("\x1b", who)
        self.assertIn("Mallory", who)
        self.assertIn("\\x0a", who)

    def test_approval_toolchain_is_pinned(self):
        from sdlc_engine import approvals as ap

        self.write("intent", INTENT)
        for key, value in (
            ("gpg.ssh.program", "/tmp/evil-signer"),
            ("core.hooksPath", "/tmp/hooks"),
            ("user.signingkey", "/tmp/k.pub"),
        ):
            git(self.root, "config", "--local", key, value)
            ok, msg = ap.approve(self.root, self.d, "intent", via="test")
            self.assertFalse(ok, key)
            self.assertIn("repo-local", msg)
            git(self.root, "config", "--local", "--unset", key)
        hook = self.root / ".git" / "hooks" / "post-commit"  # a planted hook must not run
        hook.write_text(f"#!/bin/sh\ntouch {self.root}/hook-ran\n")
        hook.chmod(0o755)
        calls, real = [], ap.subprocess.run

        def spy(cmd, *args, **kw):
            calls.append((cmd, kw))
            return real(cmd, *args, **kw)

        ap.subprocess.run = spy
        try:
            self.approve("intent")
        finally:
            ap.subprocess.run = real
        args, kw = next(c for c in calls if "commit-tree" in c[0])  # plumbing: commit-tree runs no hooks at all
        self.assertTrue(args[0].startswith("/"), args[0])  # git by absolute path, not via PATH
        for pinned in ("core.hooksPath=/dev/null", "core.fsmonitor=false", "core.attributesFile=/dev/null"):
            self.assertIn(pinned, args)
        self.assertFalse([a for a in args if a.startswith("gpg.") or a == "-S"], args)  # 0029: never signed
        self.assertFalse((self.root / "hook-ran").exists())

    def test_repo_local_config_is_allow_listed(self):
        from sdlc_engine import approvals as ap

        self.write("intent", INTENT)
        inc = self.root.parent / f"{self.root.name}.inc"
        inc.write_text('[gpg "ssh"]\n\tprogram = /tmp/evil-signer\n')
        for key, value in (
            ("core.fsmonitor", "/tmp/x.sh"),
            ("core.attributesFile", "/tmp/attrs"),
            ("filter.x.clean", "/tmp/x.sh"),
            ("include.path", str(inc)),
            ("alias.ci", "!sh"),
        ):
            git(self.root, "config", "--local", key, value)
            self.assertTrue(ap.local_config_keys(self.root), key)
            ok, msg = ap.approve(self.root, self.d, "intent", via="test")
            self.assertFalse(ok, key)
            self.assertIn("repo-local", msg, key)
            git(self.root, "config", "--local", "--unset", key)
        self.assertEqual(ap.local_config_keys(self.root), [])  # name, email, core.* basics stay allowed

    def test_approval_runs_no_monitor_or_filter(self):
        marker = self.root.parent / f"{self.root.name}.ran"
        monitor, clean = (self.root.parent / f"{self.root.name}.{n}" for n in ("monitor", "clean"))
        monitor.write_text(f"#!/bin/sh\nps -o args= $PPID >> {marker}\n")
        clean.write_text(f"#!/bin/sh\nps -o args= $PPID >> {marker}\ncat\n")
        monitor.chmod(0o755)
        clean.chmod(0o755)
        # global config is out of the repo-local allow-list's reach, so the commit itself must not run them
        git(self.root, "config", "--global", "core.fsmonitor", str(monitor))
        git(self.root, "config", "--global", "filter.x.clean", str(clean))
        (self.root / ".gitattributes").write_text("* filter=x\n")
        self.write("intent", INTENT)
        self.approve("intent")
        self.assertFalse(marker.exists(), marker.read_text() if marker.exists() else "")
        sha = git(self.root, "log", "-1", "--format=%H")
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", sha), ".aiops/0001-csv-export/intent.md")
        self.assertEqual(git(self.root, "diff", "--cached", "--name-only"), "")  # the index follows the commit

    def test_approval_reports_a_stuck_index_and_refuses_symlinks(self):
        import os

        self.write("intent", INTENT)
        lock = self.root / ".git" / "index.lock"
        lock.write_text("")  # an IDE holds the index
        try:
            ok, msg = approvals.approve(self.root, self.d, "intent", via="test")
        finally:
            lock.unlink()
        self.assertTrue(ok, msg)
        self.assertIn("git reset -q -- .aiops/0001-csv-export/intent.md", msg)
        self.write("spec", SPEC)
        real = self.root / "spec-real.md"
        (self.d / "spec.md").rename(real)
        os.symlink(real, self.d / "spec.md")
        ok, msg = approvals.approve(self.root, self.d, "spec", via="test")
        self.assertFalse(ok)
        self.assertIn("symlink", msg)

    def test_engine_runs_git_by_absolute_path(self):
        from sdlc_engine import machine

        self.assertTrue(machine.GIT.startswith("/"), machine.GIT)
        calls, real = [], machine.subprocess.run

        def spy(cmd, *a, **kw):
            calls.append(cmd)
            return real(cmd, *a, **kw)

        machine.subprocess.run = spy
        try:
            machine.git(self.root, "status")
        finally:
            machine.subprocess.run = real
        self.assertEqual(calls[0][0], machine.GIT)

    def test_refuses_invalid_artifact(self):
        self.write("intent", INTENT.replace("## Out of scope", "## Nope"))
        ok, msg = approvals.approve(self.root, self.d, "intent", via="test")
        self.assertFalse(ok)
        self.assertIn("missing section `## Out of scope`", msg)

    def test_refuses_when_upstream_gate_closed(self):
        self.write("intent", INTENT)
        self.write("spec", SPEC)
        ok, msg = approvals.approve(self.root, self.d, "spec", via="test")
        self.assertFalse(ok)
        self.assertIn("intent.md for 0001 is not approved", msg)

    def test_plan_must_cover_every_spec_ac(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN.replace("AC-2", "AC-1"))
        errors, _ = validate(self.d, "plan")
        self.assertTrue(any("AC-2" in e for e in errors), errors)

    def test_approval_is_stamped_and_committed_alone(self):
        self.write("intent", INTENT)
        (self.root / "src" / "app.py").write_text("dirty\n")
        self.approve("intent")
        a = A.parse((self.d / "intent.md").read_text())
        self.assertEqual(a.get("status"), "Approved")
        self.assertEqual(a.get("approved-by"), "Human Owner <owner@example.com>")
        msg = git(self.root, "log", "-1", "--format=%B")
        self.assertIn("AIOps-Approval: intent 0001", msg)
        self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD"), ".aiops/0001-csv-export/intent.md")
        self.assertIn("src/app.py", git(self.root, "status", "--porcelain"))

    def test_ci_audit_accepts_human_and_rejects_agent_approvals(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.assertEqual(approvals.audit(self.root, self.d, "intent"), [])
        # forge: an agent writes the stamp itself and commits with its co-author trailer
        self.write("spec", SPEC)
        text = (self.d / "spec.md").read_text()
        (self.d / "spec.md").write_text(
            A.set_fields(
                text, {"status": "Approved", "approved-by": "bot", "approved-sha256": A.approval_hash("spec", text)}
            )
        )
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "spec", "-m", "Co-Authored-By: Claude <noreply@anthropic.com>")
        errors = approvals.audit(self.root, self.d, "spec")
        self.assertTrue(errors and "not an approval commit" in errors[0], errors)

    def test_ci_audit_rejects_forged_trailer_commits(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        text = (self.d / "spec.md").read_text()
        h = A.approval_hash("spec", text)
        (self.d / "spec.md").write_text(
            A.set_fields(text, {"status": "Approved", "approved-by": "bot", "approved-sha256": h})
        )
        (self.root / "src" / "app.py").write_text("sneaky\n")
        git(self.root, "add", "-A")  # forged: right trailer, but bundled with code and the wrong digest
        git(
            self.root,
            "commit",
            "-qm",
            "chore(aiops): Spec Approved 0001",
            "-m",
            "AIOps-Approval: spec 0001 sha256=deadbeef",
        )
        errors = approvals.audit(self.root, self.d, "spec")
        self.assertTrue(any("only" in e or "sha256" in e for e in errors), errors)

    def test_audit_rejects_multi_file_approval_commit(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        text = (self.d / "spec.md").read_text()
        digest = A.approval_hash("spec", text)
        (self.d / "spec.md").write_text(
            A.set_fields(text, {"status": "Approved", "approved-by": "bot", "approved-sha256": digest})
        )
        (self.root / "src" / "app.py").write_text("sneaky\n")
        git(self.root, "add", "-A")  # right trailer and digest, but bundled with code
        git(
            self.root,
            "commit",
            "-qm",
            "chore(aiops): Spec Approved 0001",
            "-m",
            f"AIOps-Approval: spec 0001 sha256={digest}",
        )
        errors = approvals.audit(self.root, self.d, "spec")
        self.assertTrue(errors and "must change only" in errors[0], errors)

    def test_audit_fails_closed_on_unresolvable_base(self):
        self.write("intent", INTENT)
        self.approve("intent")
        for base in ("does-not-exist", "0" * 40):
            errors = approvals.audit(self.root, self.d, "intent", base=base, warnings=[])
            self.assertTrue(errors and "does not resolve" in errors[0], (base, errors))

    def test_closed_intent(self):
        self.write("intent", INTENT.replace("status: Draft", "status: Closed"))
        self.assertEqual(evaluate(self.root, self.d).state, 0)


SPEC_ACS = (
    "- **AC-1**: Given contacts, when exporting, then a CSV is returned.\n"
    "- **AC-2**: Given another tenant, when exporting, then 403."
)
SCOPE_ERROR = (
    "Spec exceeds maximum of 8 acceptance criteria; consolidate behavioral outcomes or split into smaller intents."
)


class ScopeSizing(RepoCase):
    """spec.md AC count: a warning above 5, an error above 8 while the spec's gate is closed (0011 S1)."""

    def spec_with(self, n, approved=False, stale=False):
        acs = "\n".join(f"- **AC-{i}**: Given case {i}, when the user acts, then outcome {i}." for i in range(1, n + 1))
        text = SPEC.format(id="0001").replace(SPEC_ACS, acs)
        if approved:
            digest = A.approval_hash("spec", text + ("\nedited after approval\n" if stale else ""))
            text = text.replace("status: Draft", f"status: Approved\napproved-sha256: {digest}")
        return text

    def scope(self, text):
        self.write("spec", text)
        errors, warnings = validate(self.d, "spec")
        return [e for e in errors if "acceptance criteria" in e], [w for w in warnings if "criteria" in w]

    def test_five_or_fewer_is_quiet(self):
        for n in (2, 5):
            self.assertEqual(self.scope(self.spec_with(n)), ([], []), n)

    def test_six_to_eight_warn(self):
        for n in (6, 8):
            errors, warnings = self.scope(self.spec_with(n))
            self.assertEqual(errors, [], n)
            self.assertEqual(len(warnings), 1, warnings)
            self.assertIn(f"has {n} criteria", warnings[0])
            self.assertIn("splitting", warnings[0])

    def test_nine_draft_is_an_error(self):
        errors, warnings = self.scope(self.spec_with(9))
        self.assertEqual(errors, [f"{SCOPE_ERROR} (spec.md has 9.)"])
        self.assertEqual(warnings, [])

    def test_nine_stale_is_an_error(self):
        errors, _ = self.scope(self.spec_with(9, approved=True, stale=True))
        self.assertEqual(errors, [f"{SCOPE_ERROR} (spec.md has 9.)"])

    def test_nine_approved_only_warns(self):
        errors, warnings = self.scope(self.spec_with(9, approved=True))
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn("has 9 criteria", warnings[0])

    def test_approved_eight_plus_ninth_is_stale(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", self.spec_with(8))
        self.approve("spec")
        text = (self.d / "spec.md").read_text()
        ninth = "- **AC-9**: Given case 9, when the user acts, then outcome 9.\n"
        self.write("spec", text.replace("\n## Data model", f"{ninth}\n## Data model"))
        errors, _ = validate(self.d, "spec")
        self.assertIn(f"{SCOPE_ERROR} (spec.md has 9.)", errors)
        self.assertEqual(evaluate(self.root, self.d).state, 2)

    def test_approve_refuses_nine(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", self.spec_with(9))
        ok, msg = approvals.approve(self.root, self.d, "spec", via="test")
        self.assertFalse(ok)
        self.assertIn(SCOPE_ERROR, msg)

    def test_counts_distinct_ids_in_the_section(self):
        text = self.spec_with(5).replace(
            "- **AC-5**",
            "- **AC-1** again: see above.\n<!-- AC-6, AC-7, AC-8, AC-9 drafts -->\n- **AC-5**",
        )
        text = text.replace("## Requirements\n", "## Requirements\n- R-2 covers AC-6, AC-7, AC-8 and AC-9.\n")
        self.assertEqual(self.scope(text), ([], []))

    def test_this_repos_specs_have_no_scope_error(self):
        from helpers import ROOT

        specs = sorted((ROOT / ".aiops").glob("[0-9][0-9][0-9][0-9]-*/spec.md"))
        self.assertTrue(specs)
        for spec in specs:
            errors, _ = validate(spec.parent, "spec")
            self.assertFalse([e for e in errors if "exceeds maximum" in e], spec)


class MermaidSize(RepoCase):
    """0014 S1 (AC-1): a ```mermaid block of more than 12 non-blank lines fails a spec whose gate is closed."""

    MSG = (
        "a ```mermaid block has {n} lines (more than 12): keep one diagram to the main flow, states or tables, "
        "and move detail into the prose"
    )

    def block(self, n, fence="```", info="mermaid", close=True, blanks=0):
        lines = [f"{fence}{info}", "flowchart LR"] + [f"  s{i} --> s{i + 1}" for i in range(n - 1)]
        lines[2:2] = [""] * blanks
        return "\n".join(lines + ([fence[:3] if fence.startswith("`") else fence] if close else []))

    def spec_with(self, body, approved=False, stale=False):
        text = SPEC.format(id="0001").replace("Reuse the list query.", body)
        if approved:
            digest = A.approval_hash("spec", text + ("\nedited after approval\n" if stale else ""))
            text = text.replace("status: Draft", f"status: Approved\napproved-sha256: {digest}")
        return text

    def errors(self, text):
        self.write("spec", text)
        return [e for e in validate(self.d, "spec")[0] if "mermaid" in e]

    def test_short_blocks_pass(self):
        for body in (
            self.block(12),
            self.block(12, blanks=5),
            "```python\n" + "\n".join(f"x{i} = {i}" for i in range(20)) + "\n```",
            "Reuse the list query.",
        ):
            self.assertEqual(self.errors(self.spec_with(body)), [], body[:30])

    def test_long_block_fails(self):
        self.assertEqual(self.errors(self.spec_with(self.block(13))), [self.MSG.format(n=13)])

    def test_fences(self):
        self.assertEqual(len(self.errors(self.spec_with(self.block(13, fence="~~~~")))), 1)
        inner = "~~~mermaid\nflowchart LR\n```\n" + "\n".join(f"  a{i} --> a{i + 1}" for i in range(11)) + "\n~~~"
        self.assertEqual(self.errors(self.spec_with(inner)), [self.MSG.format(n=13)])  # ``` doesn't close ~~~
        self.assertEqual(len(self.errors(self.spec_with("   " + self.block(13)))), 1)  # up to 3 spaces of indent
        self.assertEqual(len(self.errors(self.spec_with(self.block(13, info="mermaid title=x")))), 1)
        self.assertEqual(self.errors(self.spec_with(self.block(13, info="mermaidish"))), [])

    def test_unclosed_fence_counts_to_the_end(self):
        errors = self.errors(self.spec_with(self.block(13, close=False)))
        self.assertEqual(len(errors), 1)
        self.assertIn("lines (more than 12)", errors[0])

    def test_two_long_blocks_two_errors(self):
        body = self.block(13) + "\n\n" + self.block(14)
        self.assertEqual(self.errors(self.spec_with(body)), [self.MSG.format(n=13), self.MSG.format(n=14)])

    def test_block_in_a_comment_is_ignored(self):
        self.assertEqual(self.errors(self.spec_with("<!--\n" + self.block(20) + "\n-->")), [])

    def test_approved_spec_is_exempt(self):
        self.assertEqual(self.errors(self.spec_with(self.block(13), approved=True)), [])
        self.assertEqual(len(self.errors(self.spec_with(self.block(13), approved=True, stale=True))), 1)


class DomainDsl(RepoCase):
    """0012 S4 (AC-4), 0013 S1 (AC-1): `## Domain DSL` is required in spec.md while the dsl part is active
    (install-state names dsl, or a domain/*.dsl.json file exists; a bare domain/ never counts) and the spec's gate is
    closed."""

    def model(self):
        (self.root / "domain").mkdir(exist_ok=True)
        (self.root / "domain" / "x.dsl.json").write_text("{}")

    def spec(self, body=None):
        text = SPEC.format(id="0001")
        if body is not None:
            text = text.replace("## Data model", f"## Domain DSL\n{body}\n\n## Data model")
        return text

    def errors(self, text):
        self.write("spec", text)
        return [e for e in validate(self.d, "spec")[0] if "Domain DSL" in e]

    def activate_by_state(self, parts=("dsl",)):
        state = {"schema": 1, "files": {}}
        if parts is not None:
            state["parts"] = list(parts)
        (self.root / ".aiops" / "install-state.json").write_text(json.dumps(state))

    def test_inactive_needs_no_section(self):
        self.assertEqual(self.errors(self.spec()), [])

    def test_active_by_install_state(self):
        self.activate_by_state()
        errors = self.errors(self.spec())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("dsl part is active", errors[0])
        self.assertIn("No domain changes", errors[0])

    def test_active_by_model_file(self):
        self.model()
        self.assertEqual(len(self.errors(self.spec())), 1)

    def test_bare_domain_dir_is_not_active(self):
        (self.root / "domain").mkdir()
        self.assertEqual(self.errors(self.spec()), [])  # empty
        (self.root / "domain" / "user.py").write_text("class User: ...\n")
        (self.root / "domain" / "README.md").write_text("# our domain layer\n")
        self.assertEqual(self.errors(self.spec()), [])  # a DDD source folder, not the dsl part

    def test_accepted_bodies(self):
        self.model()
        for body in (
            "No domain changes",
            "No domain changes: CSS only.",
            "- No domain changes (a logging change)",
            "Adds the `shipped` state to domain/order.dsl.json and rule R4 to domain/limits.dsl.json.",
        ):
            self.assertEqual(self.errors(self.spec(body)), [], body)

    def test_rejected_bodies(self):
        self.model()
        for body in ("", "<!-- domain/order.dsl.json -->", "We change the order flow.", "see domain/README.md"):
            errors = self.errors(self.spec(body))
            self.assertEqual(len(errors), 1, body)
            self.assertIn("domain/<name>.dsl.json", errors[0])
            self.assertIn("No domain changes", errors[0])

    def test_legacy_state_is_not_active(self):
        self.activate_by_state(parts=None)  # no `parts` key: every legacy part, never dsl
        self.assertEqual(self.errors(self.spec()), [])

    def test_approved_spec_keeps_its_gate(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", self.spec())
        self.approve("spec")
        self.model()
        self.assertTrue(approvals.gate(self.d, "spec")[0])
        self.assertEqual([e for e in validate(self.d, "spec")[0] if "Domain DSL" in e], [])  # approved: exempt
        text = (self.d / "spec.md").read_text() + "\nedited\n"
        self.assertEqual(len(self.errors(text)), 1)  # edited after approval: the gate is closed again


class OpenQuestions(RepoCase):
    """The card counts open questions only where they can still block a gate: in an artifact whose gate isn't open.
    Once the human approved it, its unticked questions were accepted with it (0004, at the human's request)."""

    def test_approved_artifacts_stop_counting(self):
        from sdlc_engine.machine import evaluate

        q = lambda: evaluate(self.root, self.d).open_questions  # noqa: E731
        self.write("intent", INTENT)  # one `- [ ]` question
        self.assertEqual(q(), 1)
        self.approve("intent")
        self.assertEqual(q(), 0)
        self.write("spec", SPEC.replace("- none", "- [ ] Retention? (po)\n- [x] Format? CSV (po)"))
        self.assertEqual(q(), 1)
        self.approve("spec")
        self.assertEqual(q(), 0)
        (self.d / "intent.md").write_text((self.d / "intent.md").read_text().replace("Users cannot", "Reps cannot"))
        self.assertEqual(q(), 1)  # edited after approval: the gate closed


class NoSigning0029(RepoCase):
    """0029 S2 (AC-2, AC-4): no local signing. An approval commit is unsigned under both profiles, with no key check;
    the repo-local config check still runs before any git; the audit is structural, and the signing keys and files
    of v0.4.4 are ignored."""

    REMOVED = (
        "signing_problem",
        "key_protection",
        "_signing_key_files",
        "_signer_options",
        "signature",
        "signer_entries",
        "non_touch_signers",
        "_fingerprint",
        "signer_needs_touch",
        "unsigned_approvals",
        "signed_required",
    )

    def no_key(self):
        """No signing key anywhere (the 0029 fixture has none already; a v0.4.4-style one would be ignored too)."""
        import subprocess

        for key in ("user.signingkey", "gpg.format"):
            subprocess.run(["git", "config", "--global", "--unset", key], cwd=self.root, capture_output=True)

    def test_unsigned_under_both_profiles(self):
        self.no_key()
        for ident, profile in (("0001", "solo"), ("0002", "team")):
            with self.subTest(profile=profile):
                (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": profile}))
                d = self.root / ".aiops" / f"{ident}-csv-export"
                d.mkdir(exist_ok=True)
                (d / "intent.md").write_text(INTENT.format(id=ident))
                ok, msg = approvals.approve(self.root, d, "intent", via="test")
                self.assertTrue(ok, msg)
                self.assertEqual(git(self.root, "log", "-1", "--format=%G?"), "N")  # no signature
                rel = f".aiops/{ident}-csv-export/intent.md"
                self.assertEqual(git(self.root, "show", "--name-only", "--format=", "HEAD").split(), [rel])
                self.assertIn(f"AIOps-Approval: intent {ident} sha256=", git(self.root, "log", "-1", "--format=%B"))

    def test_local_config_checked_under_both_profiles(self):
        self.write("intent", INTENT)
        for profile in ("solo", "team"):
            (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": profile}))
            git(self.root, "config", "--local", "core.fsmonitor", "/tmp/planted")
            ok, msg = approvals.approve(self.root, self.d, "intent", via="test")
            self.assertFalse(ok, profile)
            self.assertIn("core.fsmonitor", msg, profile)
            self.assertIn("repo-local", msg, profile)
            git(self.root, "config", "--local", "--unset", "core.fsmonitor")
            self.assertEqual(A.parse((self.d / "intent.md").read_text()).get("status"), "Draft")  # nothing stamped

    def test_signing_names_gone(self):
        from sdlc_engine import migrations

        for name in self.REMOVED:
            self.assertFalse(hasattr(approvals, name), name)
        self.assertNotIn("legacy-approvals", [m.id for m in migrations.MIGRATIONS])

    def test_audit_is_structural_and_ignores_v044_signing(self):
        self.no_key()
        cfg = {"profile": "solo", "require_signed_approvals": True, "approval_key_policy": "sk"}
        (self.root / ".aiops" / "config.json").write_text(json.dumps(cfg))
        self.write("intent", INTENT)
        self.approve("intent")
        self.assertEqual(approvals.audit(self.root, self.d, "intent"), [])
        self.signers.write_text("")  # an empty allow-list changes nothing either
        self.assertEqual(approvals.audit(self.root, self.d, "intent"), [])

    def test_trust_returns_config_and_roles(self):
        roles = {"intent": ["alice"], "spec": [], "plan": ["bob"], "prod-deploy": []}
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "team", "team": {"roles": roles}}))
        cfg, got = approvals.trust(self.root)
        self.assertEqual(cfg["profile"], "team")
        self.assertEqual(got, roles)
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "solo"}))
        self.assertEqual(approvals.trust(self.root)[1], {})


class FakeForge:
    """A ForgeAdapter for the team audit's tests (0029 S4): canned reviews, change and pulls; never the network."""

    def __init__(self, reviews=(), change=12, pulls=None, fail=None):
        from sdlc_engine.core.contracts import Review

        self.reviews_ = [Review(*r) for r in reviews]
        self.change_, self.pulls, self.fail, self.calls = change, pulls or {}, fail, []

    def trust(self, root, base=None, warnings=None):
        return approvals.trust(root, base, warnings)

    def change(self):
        return self.change_

    def reviews(self, change):
        self.calls.append(("reviews", change))
        if self.fail:
            raise self.fail
        return list(self.reviews_)

    def pulls_for(self, sha):
        self.calls.append(("pulls_for", sha))
        return self.pulls.get(sha, [])


class TeamAudit(RepoCase):
    """0029 S4 (AC-3, AC-4): under team, an approval commit the change brings in needs an APPROVED review by a member
    of the gate's role, at a head that contains it; the forge is read only for such commits, and fails closed."""

    ROLES = {"intent": ["Alice"], "spec": ["bob"], "plan": ["bob"], "prod-deploy": []}

    def base_with(self, cfg):
        """Commit cfg as .aiops/config.json and make that commit the base."""
        (self.root / ".aiops" / "config.json").write_text(json.dumps(cfg))
        git(self.root, "add", ".aiops/config.json")
        git(self.root, "commit", "-qm", "config")
        git(self.root, "branch", "-f", "base", "HEAD")

    def setUp(self):
        super().setUp()
        self.base_with({"profile": "team", "team": {"roles": self.ROLES}})
        self.write("intent", INTENT)
        self.approve("intent")
        self.sha = git(self.root, "log", "-1", "--format=%H")
        self.head = self.sha

    def audit(self, forge, base="base"):
        return approvals.audit(self.root, self.d, "intent", base=base, warnings=[], forge=lambda: forge)

    def assertFails(self, errors, *needles):
        self.assertEqual(len(errors), 1, errors)
        for needle in ("intent.md", self.sha[:10], *needles):
            self.assertIn(needle, errors[0])

    def test_member_approval_at_the_head_passes(self):
        forge = FakeForge([("alice", "APPROVED", self.head)])  # logins compare case-insensitively
        self.assertEqual(self.audit(forge), [])
        self.assertEqual(forge.calls, [("reviews", 12)])

    def test_missing_or_wrong_reviews_fail(self):
        older = git(self.root, "rev-parse", "base")
        cases = {
            "no review": ([], "must approve this pull request"),
            "a non-member": ([("mallory", "APPROVED", self.head)], "must approve this pull request"),
            "a bot": ([("Alice[bot]", "APPROVED", self.head)], "must approve this pull request"),
            "changes requested later": (
                [("Alice", "APPROVED", self.head), ("Alice", "CHANGES_REQUESTED", self.head)],
                "must approve this pull request",
            ),
            "dismissed": ([("Alice", "DISMISSED", self.head)], "must approve this pull request"),
            "an older head": ([("Alice", "APPROVED", older)], "re-approve at the current head"),
            "an unknown head": ([("Alice", "APPROVED", "f" * 40)], "re-approve at the current head"),
        }
        for name, (reviews, says) in cases.items():
            with self.subTest(name):
                self.assertFails(self.audit(FakeForge(reviews)), says)

    def test_a_comment_after_the_approval_keeps_it(self):
        reviews = [("Alice", "APPROVED", self.head), ("Alice", "COMMENTED", self.head), ("x", "PENDING", self.head)]
        self.assertEqual(self.audit(FakeForge(reviews)), [])

    def test_role_problems(self):
        first = git(self.root, "rev-parse", "base~1")
        for roles, says in (
            ({**self.ROLES, "intent": []}, "add GitHub logins to `team.roles.intent`"),
            ({k: v for k, v in self.ROLES.items() if k != "intent"}, "add GitHub logins to `team.roles.intent`"),
            ({**self.ROLES, "intent": ["dependabot[bot]"]}, "isn't a GitHub login"),
            ({**self.ROLES, "intent": "Alice"}, "add GitHub logins to `team.roles.intent`"),
        ):
            with self.subTest(roles=roles):
                git(self.root, "switch", "-q", "--detach", first)  # a base with these roles, the approval after it
                (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "team", "team": {"roles": roles}}))
                git(self.root, "add", ".aiops/config.json")
                git(self.root, "commit", "-qm", "roles")
                git(self.root, "branch", "-f", "base", "HEAD")
                git(self.root, "switch", "-q", "feat/0001-csv-export")
                self.assertFails(self.audit(FakeForge([("Alice", "APPROVED", self.head)])), says)

    def roles_base(self, members):
        """Make `base` carry team.roles.intent = members, with the approval commit after it."""
        first = git(self.root, "rev-parse", "base~1")
        git(self.root, "switch", "-q", "--detach", first)
        roles = {**self.ROLES, "intent": members}
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "team", "team": {"roles": roles}}))
        git(self.root, "add", ".aiops/config.json")
        git(self.root, "commit", "-qm", "roles")
        git(self.root, "branch", "-f", "base", "HEAD")
        git(self.root, "switch", "-q", "feat/0001-csv-export")

    def test_gitlab_usernames_in_roles(self):
        """0030 S1 (AC-5, R-5): GitLab usernames pass the role check, and the approval of one of them counts."""
        for name in ("jane.doe", "j_doe", "ops-lead", "_svc", "Alice"):
            with self.subTest(name=name):
                self.roles_base([name])
                self.assertEqual(self.audit(FakeForge([(name.upper(), "APPROVED", self.head)])), [])

    def test_bad_usernames_refused(self):
        """0030 S1 (AC-5, R-5): malformed names are still refused, with the reason naming both forges."""
        for members in (["-x"], ["a."], ["x.git"], ["y.atom"], ["a b"], ["Alice", 7], ["x" * 256]):
            with self.subTest(members=members):
                self.roles_base(members)
                self.assertFails(self.audit(FakeForge([("Alice", "APPROVED", self.head)])),
                                 "isn't a GitHub login or GitLab username")

    def test_forge_failures_fail_closed(self):
        from sdlc_engine.forges.github import ForgeError

        self.assertFails(self.audit(FakeForge(fail=ForgeError("GitHub API answered 500 on /x"))), "answered 500")
        self.assertFails(self.audit(FakeForge(fail=RuntimeError("boom"))), "couldn't be read")

        def no_token():
            raise ForgeError("GITHUB_TOKEN is not set")

        errors = approvals.audit(self.root, self.d, "intent", base="base", warnings=[], forge=no_token)
        self.assertFails(errors, "GITHUB_TOKEN is not set")
        errors = approvals.audit(self.root, self.d, "intent", base="base", warnings=[], forge=None)
        self.assertFails(errors, "needs a pull request review")

    def test_push_event_uses_the_merged_pull_request(self):
        merged = FakeForge([("Alice", "APPROVED", self.head)], change=None, pulls={self.sha: [(7, False), (9, True)]})
        self.assertEqual(self.audit(merged), [])
        self.assertIn(("reviews", 9), merged.calls)
        self.assertNotIn(("reviews", 7), merged.calls)  # an unmerged pull request never counts
        for pulls in ({}, {self.sha: [(7, False)]}):
            forge = FakeForge([("Alice", "APPROVED", self.head)], change=None, pulls=pulls)
            self.assertFails(self.audit(forge), "wasn't merged through a pull request")

    def test_approvals_on_the_base_are_not_rechecked(self):
        git(self.root, "branch", "-f", "base", "HEAD")  # the approval commit is on the base now
        forge = FakeForge(fail=AssertionError("the forge must not be read"))
        self.assertEqual(self.audit(forge), [])
        self.assertEqual(forge.calls, [])

    def test_profile_comes_from_the_base(self):
        (self.root / ".aiops" / "config.json").write_text(json.dumps({"profile": "solo"}))  # the PR downgrades
        self.assertFails(self.audit(FakeForge([])), "must approve this pull request")  # still audited as team
        git(self.root, "branch", "-f", "base", "HEAD~2")  # a base before the config: no profile, the default team
        self.assertFails(self.audit(FakeForge([("Alice", "APPROVED", self.head)])), "add GitHub logins")
        self.base_with({"profile": "solo"})  # a solo base, then a new approval: structure only, no forge
        self.write("spec", SPEC)
        self.approve("spec")
        forge = FakeForge(fail=AssertionError("the forge must not be read"))
        errors = approvals.audit(self.root, self.d, "spec", base="base", warnings=[], forge=lambda: forge)
        self.assertEqual(errors, [])

    def test_solo_validate_imports_no_forge(self):
        import subprocess
        import sys

        from helpers import ROOT

        self.base_with({"profile": "solo"})
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine import cli; "
            "code = cli.main(['validate', '--all', '--ci', '--base', 'base']); "
            "print('FORGES' if any(m.startswith('sdlc_engine.forges') for m in sys.modules) else 'NONE', code)"
        )
        r = subprocess.run(
            [sys.executable, "-c", code, str(ROOT / "lib")], cwd=self.root, capture_output=True, text=True, env=self.env
        )
        self.assertEqual(r.stdout.split()[-2:], ["NONE", "0"], r.stdout + r.stderr)


GL_TOKEN = "glpat-s3cr3t-value"
GL_ENV = {
    "GITLAB_CI": "true",
    "GITLAB_TOKEN": GL_TOKEN,
    "CI_API_V4_URL": "https://gitlab.example.com/api/v4",
    "CI_PROJECT_ID": "42",
    "CI_PIPELINE_SOURCE": "merge_request_event",
    "CI_MERGE_REQUEST_IID": "12",
}


class GitLabAudit(RepoCase):
    """0030 S3 (AC-1 to AC-4): the team audit through GitLabForge, its HTTP stubbed (`gitlab._open`), in scratch
    repos; and the forge choice of `sdlc validate --ci` (R-4). TeamAudit's fixture, borrowed, not inherited (its
    tests would run twice)."""

    ROLES = TeamAudit.ROLES
    base_with = TeamAudit.base_with
    audit = TeamAudit.audit
    assertFails = TeamAudit.assertFails
    roles_base = TeamAudit.roles_base

    def setUp(self):
        super().setUp()
        self.base_with({"profile": "team", "team": {"roles": self.ROLES}})
        self.write("intent", INTENT)
        self.approve("intent")
        self.sha = git(self.root, "log", "-1", "--format=%H")
        self.head = self.sha

    def gitlab(self, *answers, **env):
        """A GitLabForge whose requests are answered in order, and the patch that serves them."""
        from unittest import mock

        from sdlc_engine.forges import gitlab

        queue, self.requests = list(answers), []

        def urlopen(req, timeout=None):
            self.requests.append(req.full_url)
            body = queue.pop(0)
            from test_forges import Response

            return Response(body)

        return gitlab.GitLabForge({**GL_ENV, **env}), mock.patch.object(gitlab, "_open", urlopen)

    def mr_answers(self, approvers, author="dev", heads=None, iid=12):
        """MR, approvals, versions: every approval at 2026-12-05, versions at 12-01 and 12-02 with `heads`."""
        heads = heads or [git(self.root, "rev-parse", "base"), self.head]
        return (
            {"iid": iid, "author": {"username": author}},
            {"approved_by": [{"user": {"username": u}, "approved_at": "2026-12-05T00:00:00Z"} for u in approvers]},
            [{"id": i + 1, "head_commit_sha": h, "created_at": f"2026-12-0{i + 1}T00:00:00Z"} for i, h in enumerate(heads)],
        )

    def audit_gl(self, forge, patch, base="base"):
        with patch:
            return approvals.audit(self.root, self.d, "intent", base=base, warnings=[], forge=lambda: forge)

    def test_merge_request_passes(self):
        self.assertEqual(self.audit_gl(*self.gitlab(*self.mr_answers(["alice"]))), [])
        self.assertEqual(self.requests, [f"{GL_ENV['CI_API_V4_URL']}/projects/42/merge_requests/12",
                                         f"{GL_ENV['CI_API_V4_URL']}/projects/42/merge_requests/12/approvals",
                                         f"{GL_ENV['CI_API_V4_URL']}/projects/42/merge_requests/12/versions"
                                         "?per_page=100&page=1"])

    def test_merge_request_fails(self):
        older = git(self.root, "rev-parse", "base")
        cases = {
            "no approval": (self.mr_answers([]), "must approve this pull request"),
            "a non-member": (self.mr_answers(["mallory"]), "must approve this pull request"),
            "the author, a member": (self.mr_answers(["alice"], author="Alice"), "must approve this pull request"),
            "a token bot": (self.mr_answers(["project_42_bot_x1"]), "must approve this pull request"),
            "an older head only": (self.mr_answers(["alice"], heads=[older]), "approved an earlier head only"),
        }
        for name, (answers, says) in cases.items():
            with self.subTest(name):
                self.assertFails(self.audit_gl(*self.gitlab(*answers)), says)
        # an approval older than every version: no head, so stale
        mr, app, vers = self.mr_answers(["alice"])
        app["approved_by"][0]["approved_at"] = "2026-11-30T00:00:00Z"
        self.assertFails(self.audit_gl(*self.gitlab(mr, app, vers)), "approved an earlier head only")

    def test_unexpected_failure_names_both_pipelines(self):
        """0030 S8 (R1-9): a forge failure without a reason names the token of either pipeline, and fails."""
        class Broken:
            def change(self):
                return 12

            def reviews(self, change):
                raise RuntimeError("boom")

        problems = approvals.audit(self.root, self.d, "intent", base="base", warnings=[], forge=Broken)
        self.assertFails(problems, ".gitlab/aiops-gates.gitlab-ci.yml")
        self.assertFails(problems, "aiops-gates.yml")

    def test_merge_request_messages_name_merge_requests(self):
        self.assertFails(self.audit_gl(*self.gitlab(*self.mr_answers([]))), "merge request")

    def test_gitlab_empty_role(self):
        self.roles_base([])
        self.assertFails(self.audit_gl(*self.gitlab()), "GitLab usernames")

    def test_base_commits_not_consulted(self):
        git(self.root, "branch", "-f", "base", "HEAD")
        self.assertEqual(self.audit_gl(*self.gitlab()), [])
        self.assertEqual(self.requests, [])

    def test_push_merged_only(self):
        merged = ([{"iid": 7, "state": "opened"}, {"iid": 9, "state": "merged"}], *self.mr_answers(["alice"], iid=9))
        self.assertEqual(self.audit_gl(*self.gitlab(*merged, CI_PIPELINE_SOURCE="push")), [])
        self.assertIn(f"{GL_ENV['CI_API_V4_URL']}/projects/42/merge_requests/9/approvals", self.requests)
        only_open = ([{"iid": 7, "state": "opened"}],)
        self.assertFails(self.audit_gl(*self.gitlab(*only_open, CI_PIPELINE_SOURCE="push")),
                         "wasn't merged through a pull request")

    # the CLI: forge choice (R-4)

    def cli(self, env, *answers):
        """`sdlc validate --all --ci --base base` in-process, under `env`, GitLab answered from `answers`."""
        import contextlib
        import io
        import os
        from unittest import mock

        from sdlc_engine import cli
        from sdlc_engine.forges import gitlab

        queue = list(answers)

        def urlopen(req, timeout=None):
            from test_forges import Response

            return Response(queue.pop(0))

        clean = {k: v for k, v in os.environ.items()
                 if k not in ("GITLAB_CI", "GITHUB_ACTIONS", "AIOPS_FORGE", "GITLAB_TOKEN", "GITHUB_TOKEN")}
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {**clean, **env}, clear=True), mock.patch.object(gitlab, "_open", urlopen), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), _cwd(self.root):
            code = cli.main(["validate", "--all", "--ci", "--base", "base"])
        return code, out.getvalue() + err.getvalue()

    def test_validate_ci_under_gitlab(self):
        code, text = self.cli(GL_ENV, *self.mr_answers(["alice"]))
        self.assertEqual(code, 0, text)
        code, text = self.cli({**GL_ENV, "GITLAB_TOKEN": ""})
        self.assertNotEqual(code, 0)
        self.assertIn("GITLAB_TOKEN is not set", text)
        code, text = self.cli({**GL_ENV, "CI_API_V4_URL": "http://gitlab.example.com/api/v4"})
        self.assertNotEqual(code, 0)  # 0030 S8 (R1-9)
        self.assertIn("https", text)
        self.assertNotIn(GL_TOKEN, text)

    def test_forge_choice_fails_closed(self):
        for env, says in (({}, "no forge"), ({"GITLAB_CI": "true", "GITHUB_ACTIONS": "true"}, "AIOPS_FORGE"),
                          ({"AIOPS_FORGE": "bitbucket"}, "AIOPS_FORGE")):
            with self.subTest(env=env):
                code, text = self.cli(env)
                self.assertNotEqual(code, 0, text)
                self.assertIn(says, text)
        code, text = self.cli({**GL_ENV, "GITLAB_CI": "", "AIOPS_FORGE": "gitlab"}, *self.mr_answers(["alice"]))
        self.assertEqual(code, 0, text)

    def test_solo_needs_no_forge_under_gitlab(self):
        import subprocess
        import sys

        from helpers import ROOT

        self.base_with({"profile": "solo"})
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine import cli; "
            "code = cli.main(['validate', '--all', '--ci', '--base', 'base']); "
            "print('FORGES' if any(m.startswith('sdlc_engine.forges') for m in sys.modules) else 'NONE', code)"
        )
        env = {**self.env, "GITLAB_CI": "true", "CI_PIPELINE_SOURCE": "merge_request_event"}
        env.pop("GITLAB_TOKEN", None)
        r = subprocess.run([sys.executable, "-c", code, str(ROOT / "lib")], cwd=self.root, capture_output=True,
                           text=True, env=env)
        self.assertEqual(r.stdout.split()[-2:], ["NONE", "0"], r.stdout + r.stderr)


class _cwd:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        import os

        self.old = os.getcwd()
        os.chdir(self.path)

    def __exit__(self, *exc):
        import os

        os.chdir(self.old)


if __name__ == "__main__":
    unittest.main()
