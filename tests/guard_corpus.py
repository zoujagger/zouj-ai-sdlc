"""0022 S1: a parity corpus for guard-read and guard-files.

Each case is a hook payload run in a fixture repo. `--record` runs every case through today's scripts and writes the
exit status, the rule id and the stderr (paths turned back into placeholders) to tests/fixtures/guard-corpus.json;
tests/test_core_parity.py runs them again and compares. Placeholders in payloads: {root} (the project), {home},
{plugin} (the plugin root, this repo), {pathdir} (a user-writable directory on PATH), {outside} (a directory outside
the repo, home and PATH).
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "guard-corpus.json"
FAKE_AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"  # assembled at runtime so secret scanners don't flag this file
FAKE_GH = "ghp_" + "A" * 36
PEM = "-----BEGIN RSA " + "PRIVATE KEY-----"
ADAPTER = (
    "import sys; sys.path.insert(0, sys.argv[1])\n"
    "from sdlc_engine.adapters.claude_code import main\n"
    "sys.exit(main(sys.argv[2:]))"
)
RULE_RE = re.compile(r"BLOCKED \[([A-Z]+-[A-Z]+-\d+)\]")


def _w(p, text="x\n"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


class Fixture:
    """A temporary world: a git repo (initialized with .aiops/ or plain), a home, a PATH directory, an outside dir."""

    def __init__(self, setup, lists=None):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(os.path.realpath(self._tmp.name))
        self.root, self.home, self.pathdir, self.outside = (base / n for n in ("repo", "home", "pathdir", "outside"))
        for d in (self.root, self.home, self.pathdir, self.outside):
            d.mkdir()
        env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "PATH": os.environ.get("PATH", "")}
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True, env=env)
        r, h = self.root, self.home
        if setup == "init":
            _w(r / ".aiops" / "README.md")
            _w(r / ".aiops" / "config" / "protected-paths", "legacy/* frozen module\n")
        for rel in (".env", "secrets/x", "deploy/x.key", "id.pem", "config/.env.production", "src/app.py", "README.md"):
            _w(r / rel)
        _w(r / ".env.example", "X=\n")
        (r / "docs").mkdir()
        os.symlink(r / ".env", r / "docs" / "x.md")  # a link to a secret
        os.symlink(ROOT / "lib", r / "pluginlib")  # a link into the plugin
        os.symlink(h / "bin", r / "homebin")  # a link into ~/bin
        os.symlink("loop2", r / "loop1")
        os.symlink("loop1", r / "loop2")
        for rel in (".ssh/id_ed25519", ".ssh/id_ed25519.pub", ".aws/credentials", ".netrc", "notes/a.txt"):
            _w(h / rel)
        (h / "bin").mkdir()
        _w(h / ".bashrc")
        _w(self.outside / "data.txt")
        for name, content in (lists or {}).items():
            p = r / ".aiops" / "config" / name
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.is_file():
                p.unlink()  # the init setup's own protected-paths
            if content == "<dir>":
                p.mkdir()
            else:
                p.write_text(content)
        self.subs = {
            "{root}": str(self.root),
            "{home}": str(self.home),
            "{plugin}": str(ROOT),
            "{pathdir}": str(self.pathdir),
            "{outside}": str(self.outside),
        }

    def fill(self, obj):
        if isinstance(obj, str):
            for k, v in self.subs.items():
                obj = obj.replace(k, v)
            return obj
        if isinstance(obj, dict):
            return {k: self.fill(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.fill(v) for v in obj]
        return obj

    def unfill(self, text):
        """Paths back to placeholders in one pass, longest first, so a replaced path is never matched again (the plugin
        root can be a substring of another path: /src inside {root}/src/app.py)."""
        values = sorted(self.subs.items(), key=lambda kv: -len(kv[1]))
        back = {v: k for k, v in values}
        alt = "|".join(re.escape(v) for _, v in values)
        return re.sub(rf"(?<![\w.~-])(?:{alt})", lambda m: back[m.group(0)], text)  # only where a path starts

    def run(self, hook, payload, raw=None, via="script"):
        env = {
            "PATH": f"{self.pathdir}:/usr/local/bin:/usr/bin:/bin",
            "HOME": str(self.home),
            "CLAUDE_PROJECT_DIR": str(self.root),
            "CLAUDE_PLUGIN_ROOT": str(ROOT),
            "LANG": "C.UTF-8",
        }
        stdin = raw if raw is not None else json.dumps(self.fill(payload))
        if via == "adapter":  # the Python adapter alone, as the shell adapters run it (0022 S7)
            cmd = [sys.executable, "-I", "-c", ADAPTER, str(ROOT / "lib"), hook.split("-", 1)[1]]
        else:
            cmd = ["bash", str(ROOT / "hooks" / f"{hook}.sh")]
        r = subprocess.run(
            cmd,
            input=stdin, capture_output=True, text=True, env=env, cwd=self.root, timeout=60,
        )  # fmt: skip
        m = RULE_RE.search(r.stderr)
        return r.returncode, (m.group(1) if m else None), self.unfill(r.stderr)

    def close(self):
        self._tmp.cleanup()


def _read(tool, **ti):
    return {"hook": "guard-read", "payload": {"tool_name": tool, "tool_input": ti}}


def _write(path, content="x", tool="Write", **more):
    return {"hook": "guard-files", "payload": {"tool_name": tool, "tool_input": {"file_path": path, "content": content, **more}}}


def cases():
    """Every case runs in both setups unless it names one."""
    out = []
    # guard-read: Read
    for p in (
        ".env", "{root}/.env", "{root}/secrets/x", "id.pem", "deploy/x.key", "config/.env.production", "sub/secrets/x",
        "pkg/.npmrc", "{root}/docs/x.md", "docs/../.env", "./.env", "{root}//.env", "src/../secrets/x",
        "/home/someone/.ssh/id_ed25519", "~/.ssh/id_ecdsa", "~/.ssh/id_ed25519", "~/.aws/credentials", "~/.netrc",
        ".env.example", "src/app.py", "README.md", "/home/someone/.ssh/id_ed25519.pub", "~/.ssh/id_ed25519.pub",
        "{home}/notes/a.txt", "{outside}/data.txt", "secrets", "{home}/.ssh",
    ):  # fmt: skip
        out.append(_read("Read", file_path=p))
    # guard-read: Grep / Glob
    for ti in (
        {"pattern": "API", "path": ".env"},
        {"pattern": "API", "glob": ".env*"},
        {"pattern": ".", "path": "~/.ssh"},
        {"pattern": ".", "path": "/home/someone/.aws"},
        {"pattern": ".", "path": "secrets"},
        {"pattern": ".", "path": "sub/secrets"},
        {"pattern": ".", "path": "src"},
        {"pattern": r"\.env", "path": "src"},
        {"pattern": "KEY", "path": "{home}", "glob": ".aws/**"},
        {"pattern": "KEY", "path": "{home}"},
        {"pattern": "KEY", "path": "{root}"},
        {"pattern": "KEY"},
        {"pattern": "KEY", "path": "{root}/secrets"},
        {"pattern": "KEY", "path": "{root}/src"},
        {"pattern": "KEY", "path": "{home}/notes"},
        {"pattern": "KEY", "path": "src", "glob": "*.py"},
    ):
        out.append(_read("Grep", **ti))
    for ti in (
        {"pattern": "**/*.pem"},
        {"pattern": "*.py", "path": "src"},
        {"pattern": "**/.env"},
        {"pattern": "src/**/*.py"},
        {"pattern": "*", "path": "{home}"},
        {"pattern": ".ssh/*", "path": "{home}"},
    ):
        out.append(_read("Glob", **ti))
    # guard-files
    for p in (
        ".env", "secrets/token", ".env.example", "src/a.ts", "package-lock.json", ".aiops/config/readonly-exempt",
        "legacy/old.py", "{root}/.env", "docs/../.env", "id.pem", "id.pub", "{root}/src/app.py",
        "{plugin}/lib/sdlc_engine/approvals.py", "{plugin}/hooks/lib.sh", "pluginlib/sdlc_engine/x.py",
        "{home}/bin/tool", "homebin/tool", "{home}/.bashrc", "{home}/.gitconfig", "{home}/.claude/plugins/x/y.sh",
        "{pathdir}/git", "{outside}/data.txt", "{home}/notes/b.txt", ".github/workflows/ci.yml", ".claude/settings.json",
        ".aiops/install-state.json", "src/../src/app.py",
    ):  # fmt: skip
        out.append(_write(p))
    out.append(_write("src/a.ts", f'const k="{FAKE_AWS_KEY}"'))
    out.append(_write("src/a.ts", f"t = '{FAKE_GH}'"))
    out.append(_write("src/key.txt", PEM + "\nabc\n"))
    out.append(_write("src/a.ts", "const x = 1"))
    out.append(_write("src/a.ts", "x", tool="Edit", old_string="a", new_string=f"k={FAKE_AWS_KEY}"))
    out.append({"hook": "guard-files", "payload": {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "n.ipynb", "new_source": "x"}}})
    out.append({"hook": "guard-files", "payload": {"tool_name": "MultiEdit", "tool_input": {"file_path": "src/a.ts", "edits": [{"old_string": "a", "new_string": "sk-ant-" + "a" * 24}]}}})
    # fail closed: paths that can't be resolved, bad input, unusable lists
    for hook, mk in (("guard-read", lambda p: _read("Read", file_path=p)), ("guard-files", _write)):
        for p in ("a\nb", "loop1/x", "x" * 5000, "src/app.py/x", "/proc/self/root/etc/hostname"):
            out.append(mk(p))
        out.append({"hook": hook, "raw": "not json"})
        out.append({**mk("src/app.py"), "lists": {"secret-paths": "<dir>"}})
        out.append({**mk("src/app.py"), "lists": {"secret-paths": "?(a|b) x\n"}})
        out.append({**mk("src/app.py"), "lists": {"secret-paths": "*a*b*c x\n"}})
        out.append({**mk("src/app.py"), "lists": {"secret-paths": "src/* custom secrets\n"}})
        out.append({**mk("src/app.py"), "lists": {"secret-paths": "src/[!b]pp.py bracket\n"}})
    out.append({**_write("src/app.py"), "lists": {"protected-paths": "<dir>"}, "setup": "init"})
    out.append({**_write("{outside}/data.txt"), "lists": {"toolchain-paths": "<dir>"}})
    out.append({**_write("{outside}/data.txt"), "lists": {"toolchain-paths": "{outside}/* outside tool\n"}})
    out.append({**_read("Grep", pattern="KEY"), "lists": {"secret-paths": "<dir>"}})
    return out


def expand():
    """(id, case) for every case and setup."""
    for i, c in enumerate(cases()):
        for setup in (c["setup"],) if "setup" in c else ("init", "plain"):
            yield f"{i:03d}-{setup}", {**c, "setup": setup}


def run_case(case, via="script"):
    fx = Fixture(case["setup"], case.get("lists"))
    try:
        for name, content in (case.get("lists") or {}).items():  # placeholders in list content, from this fixture
            if content != "<dir>":
                (fx.root / ".aiops" / "config" / name).write_text(fx.fill(content))
        return fx.run(case["hook"], case.get("payload"), case.get("raw"), via)
    finally:
        fx.close()


def record():
    entries = []
    for cid, case in expand():
        rc, rule, err = run_case(case)
        entries.append({"id": cid, **case, "rc": rc, "rule": rule, "stderr": err})
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(entries, indent=1, ensure_ascii=False) + "\n")
    print(f"recorded {len(entries)} entries to {FIXTURE.relative_to(ROOT)}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--record"]:
        record()
    else:
        sys.exit("usage: python3 tests/guard_corpus.py --record")
