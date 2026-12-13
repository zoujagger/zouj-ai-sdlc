#!/usr/bin/env python3
"""Cold-start medians of the engine's entry imports (intent 0028, spec R-6): one `python3 -I` process per run.

  (a) sdlc_engine.adapters.claude_code   the guard hooks' path (guard-*.sh)
  (b) sdlc_engine.cli                     what hooks/engine.sh runs for pre-bash and pre-edit
  (c) sdlc_engine.guards                  the gate guard alone
  (-) bare                                `python3 -I -c pass`, the floor

Each import runs once untimed first, so bytecode is warm. Prints the median wall time of N runs per import, in ms.
Timings vary by machine and load: compare two trees on the same machine, back to back. Stdlib only.

    python3 scripts/cold-start.py [--runs 20] [--lib path/to/lib]
"""
import argparse
import statistics
import subprocess
import sys
import time
from pathlib import Path

IMPORTS = (
    ("(a) adapters.claude_code", "sdlc_engine.adapters.claude_code"),
    ("(b) cli", "sdlc_engine.cli"),
    ("(c) guards", "sdlc_engine.guards"),
    ("(-) bare", None),
)


def once(lib, module):
    code = "pass" if module is None else f"import sys; sys.path.insert(0, {str(lib)!r}); import {module}"
    t = time.perf_counter()
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
    return (time.perf_counter() - t) * 1000


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--runs", type=int, default=20)
    p.add_argument("--lib", default=str(Path(__file__).resolve().parents[1] / "lib"))
    a = p.parse_args(argv)
    for label, module in IMPORTS:
        once(a.lib, module)  # warm the bytecode cache
        print(f"{label:28} {statistics.median(once(a.lib, module) for _ in range(a.runs)):7.1f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
