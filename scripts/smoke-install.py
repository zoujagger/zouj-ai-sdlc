#!/usr/bin/env python3
"""Install a built wheel with pip, `uv tool install` and `uvx`, and check that each installed `sdlc` starts.

Usage: python3 scripts/smoke-install.py dist/zouj_ai_sdlc-X.Y.Z-py3-none-any.whl

Each method works in a temporary directory of its own, with its own HOME, and offline, so it can only install the
wheel it's given. Every method runs, even after one fails; the exit status is 1 if any failed (intent 0047).
It needs git, make, uv, and a Python with venv and ensurepip. It proves that the command installs and starts; that the
package holds every file is tests/test_packaging.py's job.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT = 180  # seconds per command
# The only commands on PATH: uvx runs whatever `sdlc` it finds there when the wheel provides none. uv's launcher
# scripts call the last two.
TOOLS = ("git", "make", "uv", "uvx")
HELPERS = ("realpath", "dirname")
# What could point an install, or the engine, at the checkout or at the user's own setup.
DROPPED = ("PYTHON", "PIP_", "UV_", "GIT_", "VIRTUAL_ENV", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "ZOUJ_SDLC_LIB")


class Failure(Exception):
    def __init__(self, command, output):
        super().__init__(command)
        self.command, self.output = command, output


def environment(work):
    env = {k: v for k, v in os.environ.items() if not k.startswith(DROPPED)}
    home, tools = work / "home", work / "tools"
    home.mkdir()
    tools.mkdir()
    for name in TOOLS + HELPERS:
        found = shutil.which(name)
        if found:
            (tools / name).symlink_to(Path(found).absolute())
    env.update(HOME=str(home), PATH=str(tools), GIT_CONFIG_NOSYSTEM="1", PIP_CONFIG_FILE=os.devnull,
               PIP_DISABLE_PIP_VERSION_CHECK="1",
               UV_TOOL_DIR=str(work / "uv-tools"), UV_TOOL_BIN_DIR=str(work / "uv-bin"),
               UV_CACHE_DIR=str(work / "uv-cache"), UV_NO_CONFIG="1", UV_PYTHON_DOWNLOADS="never")
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_BIN_HOME"):
        env.pop(name, None)
    return env


def run(command, env, cwd, name=None):
    """The command's (stdout, stderr), apart because uvx reports its progress on stderr; Failure, under `name` or the
    command itself, when it can't run or doesn't exit 0."""
    command = [str(word) for word in command]
    name = name or " ".join(command)
    try:
        done = subprocess.run(command, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failure(name, str(e)) from e
    if done.returncode != 0:
        raise Failure(name, f"exit {done.returncode}\n{done.stdout}{done.stderr}")
    return done.stdout, done.stderr


# Each method installs the wheel under `work` and returns the command that runs its sdlc.
def pip(wheel, work, env):
    run([sys.executable, "-m", "venv", work / "venv"], env, work)
    run([work / "venv" / "bin" / "python", "-m", "pip", "install", "--no-index", wheel], env, work)
    return [work / "venv" / "bin" / "sdlc"]


def uv_tool(wheel, work, env):
    run(["uv", "tool", "install", "--offline", "--python", sys.executable, wheel], env, work)
    return [work / "uv-bin" / "sdlc"]


def uvx(wheel, work, env):
    return ["uvx", "--offline", "--python", sys.executable, "--from", wheel, "sdlc"]


METHODS = {"pip": pip, "uv tool install": uv_tool, "uvx": uvx}


def check(command, version, work, env):
    """Run the three sdlc commands in a new git repository with one empty commit."""
    repo = work / "repo"
    repo.mkdir()
    run(["git", "init", "-q", "."], env, repo)
    run(["git", "-c", "user.name=smoke", "-c", "user.email=smoke@example.invalid", "-c", "commit.gpgsign=false",
         "commit", "-q", "--allow-empty", "-m", "init"], env, repo)
    run([*command, "--help"], env, repo, "sdlc --help")
    said, errors = run([*command, "--version"], env, repo, "sdlc --version")
    if said != f"zouj-ai-sdlc {version}\n":
        raise Failure("sdlc --version", f"expected zouj-ai-sdlc {version}, got:\n{said}{errors}")
    preview = "sdlc setup --dry-run"
    said, errors = run([*command, "setup", "--dry-run"], env, repo, preview)
    if "dry run: nothing was written." not in said:
        raise Failure(preview, f"no 'dry run: nothing was written.' in:\n{said}{errors}")
    changed, _ = run(["git", "status", "--porcelain", "--ignored"], env, repo)
    if changed:
        raise Failure(preview, f"it wrote files:\n{changed}")


def main(args):
    if len(args) != 1:
        print("usage: python3 scripts/smoke-install.py <one built wheel>", file=sys.stderr)
        return 1
    wheel = Path(args[0]).resolve()
    if wheel.suffix != ".whl" or wheel.name.count("-") < 4 or not wheel.is_file():  # name-version-python-abi-platform
        print(f"smoke-install: {wheel} is not a wheel file", file=sys.stderr)
        return 1
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        print(f"smoke-install: not on PATH: {', '.join(missing)}", file=sys.stderr)
        return 1
    version = wheel.name.split("-")[1]
    failed = 0
    for name, install in METHODS.items():
        with tempfile.TemporaryDirectory(prefix="sdlc-smoke-") as tmp:
            work = Path(tmp).resolve()
            env = environment(work)
            try:
                check(install(wheel, work, env), version, work, env)
                print(f"ok {name}", flush=True)
            except Failure as e:
                failed += 1
                print(f"FAIL {name}: {e.command}")
                print("\n".join(f"  {line}" for line in e.output.splitlines()))
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    print(f"::error::install method {name} failed: {e.command}")
                sys.stdout.flush()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
