#!/usr/bin/env python3
"""Build sdist and wheel artifacts with stable archive timestamps."""

import argparse
import gzip
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path


SOURCE_DATE_EPOCH = 1700000000


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdist", action="store_true")
    parser.add_argument("--wheel", action="store_true")
    parser.add_argument("--outdir", required=True)
    parser.add_argument("source", nargs="?", default=".")
    args = parser.parse_args(argv)
    if not (args.sdist or args.wheel):
        parser.error("select --sdist and/or --wheel")

    env = dict(os.environ, SOURCE_DATE_EPOCH=str(SOURCE_DATE_EPOCH), PYTHONHASHSEED="0", TZ="UTC")
    command = [sys.executable, "-m", "build"]
    if args.sdist:
        command.append("--sdist")
    if args.wheel:
        command.append("--wheel")
    command.extend(("--outdir", args.outdir, args.source))
    subprocess.run(command, env=env, check=True)

    # setuptools currently stamps sdist members and the gzip wrapper with wall
    # clock time. Normalize archive metadata while preserving each member body.
    for artifact in Path(args.outdir).glob("*.tar.gz"):
        normalized = io.BytesIO()
        with tarfile.open(artifact, "r:gz") as source, tarfile.open(fileobj=normalized, mode="w", format=tarfile.PAX_FORMAT) as target:
            for member in source.getmembers():
                member.mtime = SOURCE_DATE_EPOCH
                member.uid = member.gid = 0
                member.uname = member.gname = ""
                member.pax_headers = {}
                body = source.extractfile(member) if member.isfile() else None
                target.addfile(member, body)
        artifact.write_bytes(gzip.compress(normalized.getvalue(), compresslevel=9, mtime=SOURCE_DATE_EPOCH))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
