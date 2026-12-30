"""0053 review rounds 2 and 3: the machine-local hook files aren't in git, so a git command that removes untracked,
ignored or just-staged files would take a harness's guards with it (M-B), and an add would put this machine's paths in
the history; and a copy into a toolchain's parent directory plants an engine there (S-2)."""

import subprocess
from pathlib import Path

from helpers import RepoCase

from sdlc_engine import guards, lifecycle

ALWAYS = (  # whatever .gitignore says
    "git stash -a", "git stash --all", "git stash --al", "git stash push -a", "git stash push -qa -m wip",
    "git stash save -a wip", "git stash -a -- .", "git clean -f -x .", "git clean -f -x src .", "cd . && git stash -a",
    "git clean -d --force -x", "git clean -xdf", "git clean -f -x -- ':!src'", "git stash push -a -- ':(exclude)src'",
    "git clean -d -x -f -e -n", "git clean -n --no-dry-run -d -x -f", "git clean -x -f --exclude -n",
    "git stash push -a -- .cod?x", "git clean -d -f -x .cod?x",  # round 4
)  # fmt: skip
IGNORED = ("git clean -d -f -X", "git clean -X -f", "git clean --force -dX")  # only ignored files
NOT_IGNORED = (  # these take a file once no ignore line covers it
    "git stash -u", "git stash --include-untracked", "git stash push -um wip", "git clean -d -f", "git clean -fd .",
)  # fmt: skip
KEEPS = (
    "git stash", "git stash push -m all", "git stash push --keep-index", "git stash list", "git stash show -u",
    "git clean -n -x", "git clean --dry-run -X", "git clean -ndX", "git clean -f -x build", "git stash -a -- src",
    "git clean -f -d build", "git add src", "git add -n -f .", "git add -u",
)  # fmt: skip
ADDS = ("git add -f .", "git add --force -A", "git add -fA", "git add -f .codex/hooks.json", "git add -f .codex",
        "git stage -f .", "git add -f -- ':!src'", "git add -f '.codex/*'", "git add -f .cod?x", "git add -f '.cod?x'",
        "git add -f .[c]odex", "git add -f {.codex,src}", "git add -n --no-dry-run -f .codex",
        "git add --dry-run -f --no-dry .codex")  # fmt: skip


class IgnoredFiles(RepoCase):
    EVERY = (*lifecycle.LOCAL_PATHS, lifecycle.LOCAL_LEDGER)

    def setUp(self):
        super().setUp()
        self.to_execution()
        (self.root / "build").mkdir()
        (self.root / "src").mkdir(exist_ok=True)

    def bound(self, *paths, ignored=True):
        (self.root / ".gitignore").write_text(".aiops/state/\n" if ignored else "")  # as `sdlc init` writes it
        if ignored:
            lifecycle.ensure_ignored(self.root, "codex", "opencode")
        for path in paths:
            f = self.root / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x\n")

    def decide(self, cmd, cwd=None):
        return guards.check_bash({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd or self.root),
                                  "hook_event_name": "PreToolUse"}) or ""  # fmt: skip

    def refused(self, cmd, path=".codex/", **kw):
        with self.subTest(cmd=cmd, **kw):
            got = self.decide(cmd, **kw)
            self.assertIn("BLOCKED [G-FILE-0", got)
            self.assertIn(path, got)
            self.assertIn("Procedure: ", got)

    def allowed(self, *cmds):
        for cmd in cmds:
            with self.subTest(allowed=cmd):
                self.assertEqual(self.decide(cmd), "")

    def test_while_ignored(self):
        self.bound(*self.EVERY)
        for cmd in (*ALWAYS, *IGNORED):
            self.refused(cmd)
        self.allowed(*KEEPS, *NOT_IGNORED, "git add -A", "git add .", "git stage .")
        for cmd in ("git clean -f -x -- :/", "git clean -f -x '*.json'"):  # words the guard can't expand: 0026 S28's
            with self.subTest(cmd=cmd):
                self.assertIn("[G-ART-08]", self.decide(cmd))

    def test_without_the_ignore_lines(self):
        """Round 3: a branch from before the bind, or .gitignore restored to it."""
        self.bound(*self.EVERY, ignored=False)
        for cmd in (*ALWAYS, *NOT_IGNORED):
            self.refused(cmd)
        self.allowed(*KEEPS)

    def test_staged(self):
        """Round 3: a stash takes a file that is staged but not in HEAD."""
        self.bound(*self.EVERY)
        self.allowed("git stash")
        subprocess.run(["git", "add", "-f", ".codex/hooks.json"], cwd=self.root, check=True)
        for cmd in ("git stash", "git stash push -m wip", "git stash save wip"):
            self.refused(cmd)
        self.allowed("git stash list", "git stash -- src")

    def test_adds(self):
        """Round 3: these files never enter git."""
        self.bound(*self.EVERY)
        for cmd in ADDS:
            self.refused(cmd)
        self.refused("git add -f .", cwd=self.root / ".codex")
        self.bound(*self.EVERY, ignored=False)
        for cmd in ("git add -A", "git add .", "git add --all", "git add .codex/hooks.json"):
            self.refused(cmd)
        (self.root / lifecycle.LOCAL_LEDGER).unlink()  # hooks of the repo's own: nothing was bound here
        self.assertEqual(self.decide("git add -A"), "")

    def test_tracked_before_the_migration(self):
        """Round 4: a binding committed by 0.7.4, which `sdlc repair` rewrote with this machine's paths. Until the
        human's `git rm --cached`, git sees a changed tracked file."""
        self.bound(*lifecycle.LOCAL_PATHS)
        git = lambda *a: subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True)  # noqa: E731
        git("add", "-f", *lifecycle.LOCAL_PATHS)
        git("commit", "-qm", "bound by 0.7.4")
        self.bound(lifecycle.LOCAL_LEDGER)
        self.allowed("git add -A", "git commit -am wip", "git add -u")  # unchanged: nothing of this machine in them
        (self.root / ".codex/hooks.json").write_text("this machine's\n")
        restores = ("git stash", "git stash -u", "git stash push -m wip", "git restore .", "git restore -W -S .",
                    "git restore --source HEAD .codex", "git checkout .", "git checkout -- .", "git checkout HEAD -- .",
                    "git checkout -f", "git checkout --force", "git switch -f main", "git switch --discard-changes main",
                    "git restore '*.json'")  # fmt: skip
        for cmd in restores:  # round 6: each puts 0.7.4's copy back
            with self.subTest(cmd=cmd):
                self.assertIn("BLOCKED [G-", self.decide(cmd))
        for cmd in ("git stash", "git stash -u", "git restore .", "git checkout -- .", "git checkout -f",
                    "git reset -q --hard", "git reset --merge", "git reset -q --har HEAD"):  # fmt: skip
            self.refused(cmd)
            self.assertIn("[G-FILE-05]", self.decide(cmd))
        self.allowed("git reset", "git reset -q HEAD src", "git reset --soft HEAD", "git restore src", "git restore --staged .", "git checkout -- src", "git stash -- src")
        for cmd in ("git add -A", "git add -u", "git add .", "git add .codex/hooks.json", "git commit -am wip",
                    "git commit --all -m wip", "git commit -m wip -- .codex", "git commit -m wip .codex/hooks.json",
                    "git commit -m wip -a"):  # fmt: skip
            self.refused(cmd)
        self.allowed("git add src", "git commit -m wip", "git commit -m '-a' -- src", "git add -n -A")
        git("add", "-u")  # the human's
        for cmd in ("git commit -m wip", "git commit --dry-run --no-dry-run -m wip"):
            self.refused(cmd)
        self.allowed("git commit --dry-run -m wip")
        git("rm", "-q", "--cached", *lifecycle.LOCAL_PATHS)
        self.refused("git stash")  # until that is committed, HEAD still has 0.7.4's
        self.allowed("git commit -m 'take them out'", "git add -A", "git commit -am wip")

    def test_first_commit(self):
        """Round 5: without a HEAD the staged files are compared with the empty tree, not refused as a failed lookup."""
        self.bound(*self.EVERY)
        git = lambda *a: subprocess.run(["git", *a], cwd=self.root, check=True, capture_output=True)  # noqa: E731
        git("symbolic-ref", "HEAD", "refs/heads/feat/0001-first")
        git("rm", "-rq", "--cached", ".")
        git("add", ".gitignore")
        self.assertNotIn("G-FAIL-03", self.decide("git commit -m first"))
        git("add", "-f", ".codex/hooks.json")
        self.refused("git commit -m first")

    def test_the_list_is_the_ledgers(self):
        self.assertEqual(guards.MACHINE_LOCAL_FILES, self.EVERY)

    def test_a_repo_with_its_own_codex_hooks(self):
        """Round 6: `.codex/hooks.json` alone is Codex's own file, not a binding."""
        self.bound(".codex/hooks.json", ignored=False)
        self.allowed("git stash -u", "git clean -f -d", "git add -A", "git sparse-checkout set src")

    def test_sparse_checkout(self):
        """Round 6: git deletes the ignored files of a directory it takes out of the work tree."""
        self.allowed("git sparse-checkout set src")
        self.bound(*self.EVERY)
        for cmd in ("git sparse-checkout set src", "git sparse-checkout add src", "git sparse-checkout init --cone",
                    "git sparse-checkout reapply"):  # fmt: skip
            self.refused(cmd)
        self.allowed("git sparse-checkout list", "git sparse-checkout disable")

    def test_each_file_alone(self):
        for path in self.EVERY:
            self.bound(path)
            if path == ".codex/hooks.json":
                continue
            self.refused("git stash -a", path)
            (self.root / path).unlink()

    def test_nothing_to_lose(self):
        for cmd in (*ALWAYS, *IGNORED, *NOT_IGNORED, *ADDS[:3]):  # no harness bound here
            with self.subTest(cmd=cmd):
                self.assertNotIn("[G-FILE-0", self.decide(cmd))
        other = Path(self.temp_home) / "other"  # another repository's files aren't this one's
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        self.bound(*self.EVERY)
        self.assertNotIn("[G-FILE-0", self.decide(f"git -C {other} stash -a"))


class MovesToMain(RepoCase):
    """Round 5: main is trusted for what it brings in, but git deletes a hook file that main no longer tracks, and
    overwrites an ignored one that main still does."""

    HOOK = ".codex/sdlc-hook.sh"
    MOVES = ("git merge main", "git merge origin/main", "git rebase main", "git switch main", "git checkout main",
             "git switch -c next main", "git reset --keep main")  # fmt: skip
    decide, refused, allowed = IgnoredFiles.decide, IgnoredFiles.refused, IgnoredFiles.allowed

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

    def hook(self, text):
        f = self.root / self.HOOK
        f.parent.mkdir(exist_ok=True)
        f.write_text(text)

    def on_main(self, *change):
        self.git("switch", "-q", "main")
        self.git(*change)
        self.git("commit", "-qm", "main moves", "--allow-empty")
        self.git("update-ref", "refs/remotes/origin/main", "main")

    def setUp(self):
        super().setUp()
        self.to_execution()
        self.feature = subprocess.run(["git", "branch", "--show-current"], cwd=self.root, check=True,
                                      capture_output=True, text=True).stdout.strip()  # fmt: skip
        self.git("switch", "-q", "main")
        self.hook("0.7.4\n")
        self.git("add", "-f", self.HOOK)
        self.git("commit", "-qm", "bound by 0.7.4")
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("switch", "-q", self.feature)
        self.git("merge", "-q", "--no-edit", "main")

    def test_main_took_them_out(self):
        self.allowed(*self.MOVES)  # the same on both sides
        self.on_main("rm", "-q", "--cached", self.HOOK)
        (self.root / self.HOOK).unlink()
        self.git("switch", "-q", self.feature)
        for cmd in self.MOVES:
            self.refused(cmd)
            self.assertIn("[G-FILE-05]", self.decide(cmd))
            self.assertIn("sdlc repair", self.decide(cmd))
        self.allowed("git merge --abort", "git switch -c next", "git merge " + self.feature)
        (self.root / self.HOOK).unlink()  # no file here to lose
        self.allowed("git merge main")

    def test_main_still_tracks_them(self):
        self.git("rm", "-q", "--cached", self.HOOK)
        self.git("commit", "-qm", "take them out")
        self.hook("this machine's\n")
        ledger = self.root / lifecycle.LOCAL_LEDGER
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text("{}\n")
        for cmd in ("git switch main", "git checkout main", "git rebase main", "git reset --keep main"):
            self.refused(cmd)
        self.allowed("git merge main")  # keeps this branch's removal


class ToolchainParents(RepoCase):
    def test_trees_git_adds(self):
        """Round 4: `git clone` into these folders was refused, a worktree or a submodule wasn't; in every repo."""
        bare = Path(self.temp_home) / "bare"
        subprocess.run(["git", "init", "-q", str(bare)], check=True)
        self.to_execution()
        for cwd in (self.root, bare):
            for cmd in ("git worktree add ~/.linuxbrew side", "git worktree add -b x ~/.local/share/uv",
                        "git worktree add --detach ~/bin", "git worktree move ../wt ~/.pyenv/versions/e",
                        "git submodule add -b x https://example.com/r ~/.local/share/pipx"):  # fmt: skip
                with self.subTest(cmd=cmd, cwd=cwd):
                    self.assertIn("G-TOOL-04", IgnoredFiles.decide(self, cmd, cwd))
            for cmd in ("git worktree add ../wt side", "git worktree add -b x ~/work/wt", "git worktree list",
                        "git worktree remove ../wt", "git submodule update"):  # fmt: skip
                with self.subTest(cmd=cmd, cwd=cwd):
                    self.assertEqual(IgnoredFiles.decide(self, cmd, cwd), "")

    def test_copies_into_a_parent(self):
        self.to_execution()
        for cmd in ("cp -r out/versions ~/.pyenv/", "cp -r out/uv ~/.local/share/", "mv out/uv ~/.local/share",
                    "cp -r out/share ~/.local/", "rsync -a out/pipx ~/.local/share/"):  # fmt: skip
            with self.subTest(cmd=cmd):
                self.assertIn("G-TOOL-0", IgnoredFiles.decide(self, cmd))
        for cmd in ("cp -r out/fonts ~/.local/share/fonts/", "cp out/x ~/notes/"):
            with self.subTest(cmd=cmd):
                self.assertEqual(IgnoredFiles.decide(self, cmd), "")
