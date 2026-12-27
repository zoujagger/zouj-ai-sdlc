"""0023 S12 (R-7, R-11): hooks/lib.sh's path and pattern-list results, recorded while lib.sh still exists.

`python3 tests/record_lib_sh.py` runs lib.sh's real_path, lexical_path, glob_match, read_list, list_absent,
config_match, is_test_path and list_error on every case of the tests that compared them with the core (test_core
Paths, test_shell_hooks RealPath and PatternListErrors) and writes their status, stdout and stderr to
tests/fixtures/lib-sh-results.json; `--check` runs them again and reports every difference from the file. The tests
build the same fixtures (build()) and hold core.paths and core.lists to the recorded results (assert_core_matches()),
so the coverage outlives lib.sh (deleted in S13). A disagreement is a defect or a logged stricter case, never a reason
to re-record from the core.

Since S13 the work tree has no lib.sh: the recorded values are final, so recording refuses, and `--check` runs the
copy that `main` (else `origin/main`) still holds, only if its sha256 is the one the fixture was recorded from.

Placeholders: `{B}` is the group's directory, under a base of a fixed length (BASE_LEN), so a message cut at 200 bytes
cuts at the same place on every host; `{TOP}` the fresh directory that holds the base two levels up (where `../../..`
leads); `{PID}` the running process's id. A case's `ops` change the fixture just for
it (write, remove, chmod) and are undone after it; `needs` names what the host must offer, else the case is skipped
(the recorder refuses to record without it).
"""

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "lib-sh-results.json"
LIB = ROOT / "hooks" / "lib.sh"
BASE_LEN = 100
LISTS = ("secret-paths", "protected-paths", "toolchain-paths", "test-paths")

# lib.sh's glob_match before 0020 S2, the reference for the matching semantics (0020 S2 must not change them, except
# that a last line without a final newline now counts): the recorder checks lib.sh against it on the shipped lists.
REFERENCE_GLOB_MATCH = r"""
ref_glob_match() {
  local rel=$1 file=$2 glob rest
  [[ -f "$file" ]] || return 1
  while read -r glob rest; do
    [[ -z "$glob" || "$glob" == \#* ]] && continue
    if [[ "$rel" == $glob ]]; then
      printf '%s %s\n' "$glob" "$rest"
      return 0
    fi
  done < "$file"
  return 1
}
"""

# ---- fixtures ---------------------------------------------------------------------------------------------------


def _mk(B, *rels):
    for rel in rels:
        (B / rel).mkdir(parents=True, exist_ok=True)


def _ln(B, target, rel):
    os.symlink(target.replace("{B}", str(B)), B / rel)


def _write(B, rel, text):
    (B / rel).parent.mkdir(parents=True, exist_ok=True)
    (B / rel).write_text(text)


def _long_link(B):
    """`{B}/t`: a short link to a directory nested deep enough that its resolved path passes 1024 bytes (0020 S13)."""
    deep = B / "deep"
    for i in range(6):
        deep = deep / (f"{i}" * 200)
    deep.mkdir(parents=True)
    os.symlink(str(deep), B / "t")


def _link_chain(B, n, size, name):
    """A chain of `n` links in `{B}/<name>`: L1 -> "L2/" + about `size` bytes of "x/../", ..., the last -> the filler
    and "."; `x` is a real directory, so `L1/x` resolves to `<dir>/x` (0020 S27)."""
    d = B / name
    (d / "x").mkdir(parents=True)
    fill = "x/../" * (size // 5)
    for i in range(1, n + 1):
        os.symlink((f"L{i + 1}/" if i < n else "") + fill + ("." if i == n else ""), d / f"L{i}")


def _build_agrees(B, lists):
    _mk(B, "d/sub", "d/a b*", "closed")
    _write(B, "d/f", "x")
    for target, rel in (
        ("d", "ld"), ("{B}/d/f", "lf"), ("c2", "c1"), ("d", "c2"), ("{B}/nowhere", "dang"), ("../target-missing", "d/rdang"),
        ("{B}/nope/deeper/t", "dang2"), ("{B}/d/sub", "ldeep"), ("loop2", "loop1"), ("loop1", "loop2"),
        ("/proc/self/cwd", "procself"), ("/dev/fd/0", "devfd"), ("a\nb", "nl"), ("x" * 3000, "long1"),
        ("long1/" + "y" * 3000, "long2"), ("long2/" + "z" * 3000, "long3"),
    ):  # fmt: skip
        _ln(B, target, rel)
    prev = "d"
    for k in range(41):  # a chain of 41 links
        _ln(B, prev, f"ch{k}")
        prev = f"ch{k}"


def _build_real_path_table(B, lists):
    _mk(B, "d/sub", "d/a b*")
    _write(B, "d/f", "x")
    for target, rel in (
        ("d", "ld"), ("{B}/d/f", "lf"), ("c2", "c1"), ("d", "c2"), ("{B}/nowhere", "dang"), ("../target-missing", "d/rdang"),
        ("{B}/nope/deeper/t", "dang2"), ("{B}/d/sub", "ldeep"),
    ):  # fmt: skip
        _ln(B, target, rel)


def _build_lexical_path_table(B, lists):
    _mk(B, "d/sub")
    _ln(B, "{B}/d/sub", "ld")


def _build_real_path_failures(B, lists):
    _mk(B, "d", "locked")
    _write(B, "d/f", "x")
    _ln(B, "loop", "loop")
    _ln(B, "x\ny", "nl")
    _long_link(B)


def _build_long_link(B, lists):
    _long_link(B)


def _build_walk_budget(B, lists):
    _link_chain(B, 3, 4000, "chain")
    _link_chain(B, 3, 2000, "short-chain")


def _build_lists(B, lists):
    """A plugin copy holding the recorded shipped lists, a repo with .aiops/config/, and `fx/` for the lib-level
    cases, with every file the PatternListErrors cases read."""
    for name, text in lists.items():
        _write(B, f"plugin/defaults/{name}", text)
    _mk(B, "repo/.aiops/config", "repo/src", "repo/tests", "fx/conf", "fx/sub", "fx/adir", "fx/a-dir")
    _write(B, "repo/src/app.py", "x\n")
    _write(B, "repo/tests/test_a.py", "x\n")
    _write(B, "fx/list", "# comment\n\n.env secrets\n*.pem keys\n")
    _write(B, "fx/empty", "")
    _write(B, "fx/secret-paths", ".env secrets\n")
    _write(B, "fx/.aiops/config/secret-paths", ".env secrets\n")
    _write(B, "fx/afile", "x\n")
    _ln(B, "{B}/fx/nowhere", "fx/dangling")
    _ln(B, "{B}/fx/loop", "fx/loop")
    os.mkfifo(B / "fx" / "fifo-list")
    for target, rel in (("/dev/zero", "fx/a-link-to-devzero"), ("/dev/null", "fx/a-link-to-devnull")):
        if os.path.exists(target):
            _ln(B, target, rel)
    with open(B / "fx" / "sparse-list", "wb") as f:
        os.truncate(f.fileno(), 2 * 1024**3)  # 2 GB apparent size, no disk used
    limit = 1024 * 1024
    head = b".env secrets\n"
    body = head + (b"#" * 1023 + b"\n") * ((limit - len(head)) // 1024)
    exact = body + b"#" * (limit - len(body) - 1) + b"\n"
    (B / "fx" / "exact-list").write_bytes(exact)
    (B / "fx" / "over-list").write_bytes(exact + b"\n")
    _write(B, "fx/ok", "*.pem keys\n[ab]?.key x\n# plain (comment) * ? [x]\n")
    _write(B, "fx/nonl", ".env secrets\n*.pem keys")


# ---- cases ------------------------------------------------------------------------------------------------------


def _case(label, fn, *args, cwd="{B}", ops=(), needs=()):
    c = {"label": label, "fn": fn, "args": list(args), "cwd": cwd}
    if ops:
        c["ops"] = [list(o) for o in ops]
    if needs:
        c["needs"] = list(needs)
    return c


def _blen(s, blen):
    """The byte length of `s` once `{B}` is expanded."""
    return len(s.replace("{B}", "x" * blen).encode())


def _cases_agrees(B, blen):
    cases = [
        f"{B}/nope/../lf", f"{B}/nope/../ld/x", f"{B}/m1/../m2/../c1/new", f"{B}/d", f"{B}/d/f", f"{B}/d/new",
        f"{B}/d/x/y/new", f"{B}/d/../d/f", f"{B}/d/missing/../f", f"{B}/ld/f", f"{B}/lf", f"{B}/c1/new",
        f"{B}/dang", f"{B}/d/rdang", f"{B}/dang2", f"{B}/ldeep/../x", "d/f", f"{B}/d/a b*/new", "./d//f/", "..",
        "/", "/..", "../../..", f"{B}/loop1", f"{B}/loop1/x", f"{B}/d/f/x", f"{B}/closed/x", f"{B}/procself/x",
        f"{B}/devfd", "a\nb", f"{B}/nl", f"{B}/nl/x", "x" * 4097, "x/" * 2048, f"{B}/" + "q" * 1100,
        f"{B}/missing/" + "q/" * 600, f"{B}/long1", f"{B}/long3", f"{B}/ch40/f", f"{B}/ch39/f", "/proc/{PID}/cwd",
        f"{B}/d/é/ü", f"{B}/" + "é" * 600, f"{B}/missing/" + "q" * 1100 + "/*.pem",
    ]  # fmt: skip
    out = []
    for fn, mode in (("real_path", None), ("real_path", "pattern"), ("lexical_path", None)):
        for path in cases:
            closed = path == f"{B}/closed/x"
            out.append(
                _case(
                    f"{fn} {mode or ''} {path[:60]!r}", fn, path, *([mode] if mode else []),
                    ops=[("chmod", "closed", 0)] if closed else (), needs=("nonroot",) if closed else (),
                )
            )  # fmt: skip
    return out


def _cases_real_path_table(B, blen):
    return [
        _case(label, "real_path", path)
        for label, path in (
            ("missing/../<link to a file>", f"{B}/nope/../lf"),
            ("missing/../<linkdir>/x", f"{B}/nope/../ld/x"),
            ("a chain after two missing parts", f"{B}/m1/../m2/../c1/new"),
            ("existing directory", f"{B}/d"),
            ("existing file", f"{B}/d/f"),
            ("missing file", f"{B}/d/new"),
            ("missing nested directories", f"{B}/d/x/y/new"),
            (".. through existing components", f"{B}/d/../d/f"),
            (".. through a missing component", f"{B}/d/missing/../f"),
            ("symlinked directory mid-path", f"{B}/ld/f"),
            ("symlink to a file (absolute target)", f"{B}/lf"),
            ("chain c1 -> c2 -> d", f"{B}/c1/new"),
            ("dangling symlink, absolute target", f"{B}/dang"),
            ("dangling symlink, relative target", f"{B}/d/rdang"),
            ("dangling symlink with missing parents", f"{B}/dang2"),
            (".. after a symlink is physical", f"{B}/ldeep/../x"),
            ("relative input", "d/f"),
            ("spaces and * in a name", f"{B}/d/a b*/new"),
        )
    ]


def _cases_lexical_path_table(B, blen):
    return [
        _case(label, "lexical_path", path, cwd=cwd)
        for label, path, cwd in (
            ("a dot", "a/./b", B),
            ("a double slash", "a//b", B),
            ("a dot-dot", "a/x/../b", B),
            ("a trailing slash", "a/b/", B),
            ("../x from a deep cwd", "../x", f"{B}/d/sub"),
            ("/..", "/..", B),
            ("above the root", "/a/b/../../..", B),
            ("an absolute mix", "/x/./y//z/..", B),
            ("a link is not followed", "ld/../x", B),
        )
    ]


def _cases_real_path_failures(B, blen):
    cases = [
        _case("a symlink loop", "real_path", f"{B}/loop"),
        _case("a regular-file parent", "real_path", f"{B}/d/f/x"),
        _case("a newline in the path", "real_path", f"{B}/d/a\nb"),
        _case("a newline in a symlink target", "real_path", f"{B}/nl"),
        _case("an unsearchable parent", "real_path", f"{B}/locked/x", ops=[("chmod", "locked", 0)], needs=["nonroot"]),
        # 0020 S13: links under /proc resolve in the reading process: they fail closed
        _case("/proc/self/root", "real_path", f"/proc/self/root{B}/x", needs=["proc"]),
        _case("/proc/self/cwd", "real_path", "/proc/self/cwd/x", needs=["proc"]),
        _case("/proc/thread-self", "real_path", f"/proc/thread-self/root{B}/x", needs=["proc"]),
        _case("/dev/fd (a link into /proc/self/fd)", "real_path", "/dev/fd/x", needs=["proc", "devfd"]),
        _case("a resolved path of 1024 bytes or more", "real_path", f"{B}/t/x"),
        # 0020 S17 (review round 3): the limit covers missing parts too
        _case("1500 bytes of missing components", "real_path", f"{B}/missing/" + "/".join(["a" * 200] * 7) + "/x"),
    ]
    return cases


def _cases_real_path_counts_bytes(B, blen):
    # 0020 S17/S21: the 1024-byte limit counts bytes, not characters; recorded in a UTF-8 locale, where bash counts
    # characters (80 x '€' = 240 bytes, 80 characters)
    mb = f"{B}/missing/" + "/".join(["€" * 80] * 5) + "/x"
    assert len(mb.replace("{B}", "x" * blen)) < 1024 <= _blen(mb, blen)
    return [_case("over 1024 bytes in fewer characters", "real_path", mb)]


def _cases_path_walk_is_bounded(B, blen):
    over = "x/../" * 1000  # 5000 bytes
    out = [
        _case("real_path", "real_path", over),
        _case("real_path pattern", "real_path", over, "pattern"),
        _case("lexical_path", "lexical_path", over),
    ]
    at = f"{B}/missing/"
    while _blen(at, blen) + 201 < 4096:
        at += "a" * 200 + "/"
    at += "b" * (4096 - _blen(at, blen))
    assert _blen(at, blen) == 4096
    lex_at = "/" + "a/" * 2047 + "b"
    mb = "/" + "/".join(["€" * 80] * 18)  # 4338 bytes, 1458 characters
    return out + [
        _case("exactly 4096 bytes, pattern mode", "real_path", at, "pattern"),
        _case("4097 bytes, pattern mode", "real_path", at + "b", "pattern"),
        _case("lexical_path, exactly 4096 bytes", "lexical_path", lex_at),
        _case("lexical_path, 4097 bytes", "lexical_path", lex_at + "b"),
        _case("lexical_path, over 4096 bytes in fewer characters", "lexical_path", mb),
    ]


def _cases_real_path_walk_budget(B, blen):
    return [
        _case("three 4000-byte targets", "real_path", f"{B}/chain/L1/x"),
        _case("three 2000-byte targets", "real_path", f"{B}/short-chain/L1/x"),
    ]


def _cases_real_path_pattern_mode(B, blen):
    tail = f"{B}/missing/" + "/".join(["a" * 200] * 7) + "/x"
    return [
        _case("a pattern's missing tail, pattern mode", "real_path", tail, "pattern"),
        _case("a pattern's missing tail, default mode", "real_path", tail),
        _case("a lookup of 1024 bytes or more, pattern mode", "real_path", f"{B}/t/x", "pattern"),
    ]


def _cases_glob_match_match_no_match_absent_empty(B, blen):
    return [
        _case(label, "glob_match", rel, path)
        for label, rel, path in (
            ("match", ".env", f"{B}/fx/list"),
            ("match with glob", "a/b.pem", f"{B}/fx/list"),
            ("no match", "src/app.py", f"{B}/fx/list"),
            ("empty file", ".env", f"{B}/fx/empty"),
            ("absent file in an existing directory", ".env", f"{B}/fx/conf/secret-paths"),
            ("absent: no .aiops/config/", ".env", f"{B}/fx/repo/.aiops/config/secret-paths"),
            ("absent: no .aiops/", ".env", f"{B}/fx/bare/.aiops/config/secret-paths"),
        )
    ]


def _cases_glob_match_unreadable_list_is_an_error(B, blen):
    f = f"{B}/fx/secret-paths"
    return [
        _case("control: readable, it matches", "glob_match", ".env", f),
        _case("unreadable", "glob_match", ".env", f, ops=[("chmod", "fx/secret-paths", 0)], needs=["nonroot"]),
    ]


def _cases_glob_match_inaccessible_parent_is_an_error(B, blen):
    f = f"{B}/fx/.aiops/config/secret-paths"
    return [
        _case("control", "glob_match", ".env", f),
        _case("inaccessible parent", "glob_match", ".env", f, ops=[("chmod", "fx/.aiops", 0)], needs=["nonroot"]),
    ]


def _cases_glob_match_path_errors(B, blen):
    return [
        _case(label, "glob_match", ".env", path)
        for label, path in (
            ("a directory at the list's path (read fails after the open)", f"{B}/fx/adir"),
            ("a regular file as an ancestor", f"{B}/fx/afile/config/secret-paths"),
            ("a dangling symlink", f"{B}/fx/dangling"),
            ("a symlink loop", f"{B}/fx/loop"),
        )
    ]


def _cases_list_absent_relative_path(B, blen):
    return [
        _case(label, "list_absent", path, cwd=f"{B}/fx")
        for label, path in (("missing first component", "nope/list"), ("missing file", "sub/list"), ("existing", "sub"))
    ]


def _cases_glob_match_non_regular_list(B, blen):
    return [
        _case("a FIFO", "glob_match", ".env", f"{B}/fx/fifo-list"),
        _case("a directory", "glob_match", ".env", f"{B}/fx/a-dir"),
        _case("a link to /dev/zero", "glob_match", ".env", f"{B}/fx/a-link-to-devzero", needs=["dev"]),
        _case("a link to /dev/null", "glob_match", ".env", f"{B}/fx/a-link-to-devnull", needs=["dev"]),
    ]


def _cases_glob_match_oversized_list(B, blen):
    return [
        _case("a sparse 2 GB list", "glob_match", ".env", f"{B}/fx/sparse-list"),
        _case("one byte over 1 MiB", "glob_match", ".env", f"{B}/fx/over-list"),
        _case("exactly 1 MiB", "glob_match", ".env", f"{B}/fx/exact-list"),
    ]


def _cases_read_list_refuses_extglob_operators(B, blen):
    out = [_case("control: plain globs and a bare paren", "read_list", f"{B}/fx/ok")]
    for op in ("?(", "*(", "+(", "@(", "!("):
        for where, text in (("glob", f".env secrets\na{op}b) x\n"), ("comment", f".env secrets\n# a{op}b)\n")):
            ops = [("write", "fx/eg", text)]
            out.append(_case(f"{op} in a {where}, read_list", "read_list", f"{B}/fx/eg", ops=ops))
            out.append(_case(f"{op} in a {where}, glob_match", "glob_match", ".env", f"{B}/fx/eg", ops=ops))
    return out


def _cases_read_list_refuses_more_than_two_stars(B, blen):
    return [
        _case(repr(text), "read_list", f"{B}/fx/stars", ops=[("write", "fx/stars", text)])
        for text in ("*/.aws/* x\n*.pem y\n", "# ***** a comment\n.env x\n", "*a*a*b x\n", ".env x\n*/*/*.key y\n",
                     "  *a*b*c  spaced\n")  # fmt: skip
    ]


def _cases_list_error_names_every_cause(B, blen):
    return [_case("guard-x secret-paths", "list_error", "guard-x", "secret-paths")]


def _cases_last_line_without_newline_matches(B, blen):
    return [_case("no final newline", "glob_match", "k.pem", f"{B}/fx/nonl")]


SHIPPED_PATHS = (
    ".env", ".env.local", "a/.env", ".env.example", "secrets/x", "id_rsa", "x.pem", "k.pub", ".git/config",
    "package-lock.json", ".aiops/config.json", ".aiops/state/active", ".claude/settings.json", "governance/x",
    ".github/workflows/deploy.yml", "/home/u/.bashrc", "/home/u/.local/bin/x", "/home/u/.claude/plugins/p",
    "/home/u/.gitconfig", "tests/test_a.py", "src/a.test.ts", "a_test.go", "spec/x_spec.rb", "src/main.py",
    "README.md", "docs/a b.md",
)  # fmt: skip


def _cases_matching_equivalent_on_shipped_lists(B, blen):
    return [
        _case(f"{name} {p}", "glob_match", p, f"{B}/plugin/defaults/{name}") for name in LISTS for p in SHIPPED_PATHS
    ]


def _cases_config_match_does_not_fall_through(B, blen):
    project = ("write", "repo/.aiops/config/secret-paths", "src/* project-secret\n")
    plugin_closed = ("chmod", "plugin/defaults/secret-paths", 0)
    root = f"{B}/repo"
    return [
        _case("control", "config_match", "src/app.py", root, "secret-paths", ops=[project]),
        _case("plugin list unreadable, project would match", "config_match", "src/app.py", root, "secret-paths",
              ops=[project, plugin_closed], needs=["nonroot"]),
        _case("plugin list unreadable, no match", "config_match", "README.md", root, "secret-paths",
              ops=[project, plugin_closed], needs=["nonroot"]),
    ]  # fmt: skip


def _cases_config_match_project_list_error(B, blen):
    ops = [("write", "repo/.aiops/config/secret-paths", "src/* project-secret\n"),
           ("chmod", "repo/.aiops/config/secret-paths", 0)]  # fmt: skip
    return [_case("project list unreadable", "config_match", "README.md", f"{B}/repo", "secret-paths", ops=ops,
                  needs=["nonroot"])]  # fmt: skip


def _cases_config_match_absent_project_list(B, blen):
    return [
        _case("shipped match", "config_match", ".env", f"{B}/repo", "secret-paths"),
        _case("no match", "config_match", "README.md", f"{B}/repo", "secret-paths"),
    ]


def _cases_missing_shipped_list_fails_closed(B, blen):
    gone = [("remove", "plugin/defaults/secret-paths")]
    return [
        _case("control", "config_match", "README.md", f"{B}/repo", "secret-paths"),
        _case("shipped list missing, no match", "config_match", "README.md", f"{B}/repo", "secret-paths", ops=gone),
        _case("shipped list missing, a match", "config_match", ".env", f"{B}/repo", "secret-paths", ops=gone),
    ]


def _cases_is_test_path_propagates(B, blen):
    root = f"{B}/repo"
    return [
        _case("a test path", "is_test_path", f"{root}/tests/test_a.py", root),
        _case("not a test path", "is_test_path", f"{root}/src/app.py", root),
        _case("plugin list unreadable", "is_test_path", f"{root}/src/app.py", root,
              ops=[("chmod", "plugin/defaults/test-paths", 0)], needs=["nonroot"]),
        _case("project list unreadable", "is_test_path", f"{root}/src/app.py", root,
              ops=[("write", "repo/.aiops/config/test-paths", "qa/* tests\n"), ("chmod", "repo/.aiops/config/test-paths", 0)],
              needs=["nonroot"]),
    ]  # fmt: skip


# group -> (fixture builder, cases); the group is the converted test's name without `test_`
GROUPS = {
    "agrees_with_lib_sh": (_build_agrees, _cases_agrees),
    "real_path_table": (_build_real_path_table, _cases_real_path_table),
    "lexical_path_table": (_build_lexical_path_table, _cases_lexical_path_table),
    "real_path_failures": (_build_real_path_failures, _cases_real_path_failures),
    "real_path_counts_bytes": (lambda B, lists: None, _cases_real_path_counts_bytes),
    "path_walk_is_bounded": (lambda B, lists: None, _cases_path_walk_is_bounded),
    "real_path_walk_budget": (_build_walk_budget, _cases_real_path_walk_budget),
    "real_path_pattern_mode": (_build_long_link, _cases_real_path_pattern_mode),
    "glob_match_match_no_match_absent_empty": (_build_lists, _cases_glob_match_match_no_match_absent_empty),
    "glob_match_unreadable_list_is_an_error": (_build_lists, _cases_glob_match_unreadable_list_is_an_error),
    "glob_match_inaccessible_parent_is_an_error": (_build_lists, _cases_glob_match_inaccessible_parent_is_an_error),
    "glob_match_path_errors": (_build_lists, _cases_glob_match_path_errors),
    "list_absent_relative_path": (_build_lists, _cases_list_absent_relative_path),
    "glob_match_non_regular_list": (_build_lists, _cases_glob_match_non_regular_list),
    "glob_match_oversized_list": (_build_lists, _cases_glob_match_oversized_list),
    "read_list_refuses_extglob_operators": (_build_lists, _cases_read_list_refuses_extglob_operators),
    "read_list_refuses_more_than_two_stars": (_build_lists, _cases_read_list_refuses_more_than_two_stars),
    "list_error_names_every_cause": (_build_lists, _cases_list_error_names_every_cause),
    "last_line_without_newline_matches": (_build_lists, _cases_last_line_without_newline_matches),
    "matching_equivalent_on_shipped_lists": (_build_lists, _cases_matching_equivalent_on_shipped_lists),
    "config_match_does_not_fall_through": (_build_lists, _cases_config_match_does_not_fall_through),
    "config_match_project_list_error": (_build_lists, _cases_config_match_project_list_error),
    "config_match_absent_project_list": (_build_lists, _cases_config_match_absent_project_list),
    "missing_shipped_list_fails_closed": (_build_lists, _cases_missing_shipped_list_fails_closed),
    "is_test_path_propagates": (_build_lists, _cases_is_test_path_propagates),
}

# ---- running a case ---------------------------------------------------------------------------------------------


def make_base():
    """(top, base): a fresh directory and, inside it, a base whose path is exactly BASE_LEN bytes."""
    for parent in (tempfile.gettempdir(), "/tmp", "/var/tmp"):
        try:
            top = os.path.realpath(tempfile.mkdtemp(dir=parent))
        except OSError:
            continue
        pad = BASE_LEN - len(os.fsencode(top)) - 5
        if pad >= 1:  # two levels between top and base, so `../../..` from a group's directory stays under top
            base = Path(top) / "w" / "x" / ("b" * pad)
            base.mkdir(parents=True)
            return top, base
        shutil.rmtree(top)
    raise RuntimeError(f"no temporary directory short enough for a {BASE_LEN}-byte base")


def remove_tree(top):
    """shutil.rmtree, after giving back the search permission a case's chmod might have left."""
    for d, dirs, _ in os.walk(top):
        for name in dirs:
            p = os.path.join(d, name)
            if not os.path.islink(p):
                os.chmod(p, 0o755)
    shutil.rmtree(top, ignore_errors=True)


def host_has(need):
    if need == "nonroot":
        return os.geteuid() != 0
    if need == "proc":
        return os.path.exists("/proc/self/root")
    if need == "devfd":
        return os.path.islink("/dev/fd")
    if need == "dev":
        return os.path.exists("/dev/zero") and os.path.exists("/dev/null")
    raise ValueError(need)


def _top(B):
    return str(B.parents[3])  # top/w/x/<base>/<group>


def expand(s, B):
    return s.replace("{B}", str(B)).replace("{TOP}", _top(B)).replace("{PID}", str(os.getpid()))


def templatize(s, B):
    return s.replace(str(B), "{B}").replace(_top(B), "{TOP}").replace(f"/proc/{os.getpid()}/", "/proc/{PID}/")


def apply_ops(B, ops):
    """Apply a case's ops; returns the undo function (reverse order)."""
    undo = []
    for op in ops:
        kind, rel = op[0], B / op[1]
        if kind == "write":
            old = rel.read_bytes() if rel.exists() else None
            rel.write_text(op[2])
            undo.append(lambda rel=rel, old=old: rel.write_bytes(old) if old is not None else rel.unlink())
        elif kind == "remove":
            old = rel.read_bytes()
            rel.unlink()
            undo.append(lambda rel=rel, old=old: rel.write_bytes(old))
        elif kind == "chmod":
            mode = rel.stat().st_mode & 0o7777
            os.chmod(rel, op[2])
            undo.append(lambda rel=rel, mode=mode: os.chmod(rel, mode))
        else:
            raise ValueError(kind)

    def run_undo():
        for u in reversed(undo):
            u()

    return run_undo


def utf8_locale():
    """A locale in which bash counts '€' as one character (lib.sh's byte counts must hold there), or None."""
    for loc in ("C.UTF-8", "C.utf8", "en_US.UTF-8", "en_US.utf8"):
        r = subprocess.run(["bash", "-c", 'x=$1; printf %s "${#x}"', "_", "€"], capture_output=True, text=True,
                           env={**os.environ, "LC_ALL": loc, "LANG": loc})  # fmt: skip
        if r.stdout == "1":
            return loc
    return None


def _bash(script, args, cwd, env, timeout=20):
    proc = subprocess.Popen(
        ["bash", "-c", script, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, env=env,
        start_new_session=True,
    )  # fmt: skip
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        raise RuntimeError(f"lib.sh still running after {timeout} s: {args[:2]}") from None
    if proc.returncode != 0:
        raise RuntimeError(f"harness error ({proc.returncode}): {err.decode(errors='replace')}")
    return out.decode("utf-8", "surrogateescape"), err.decode("utf-8", "surrogateescape")


def run_lib(case, B, env):
    """(status, stdout, stderr) of the lib.sh function, captured with `|| rc=$?` as the guards did (safe under set -e);
    list_error exits, so it runs in a subshell with stderr into its output."""
    call = '("$0" "$@") 2>&1' if case["fn"] == "list_error" else '"$0" "$@"'
    script = f'set -euo pipefail\nsource "$LIB"\nrc=0; out=$({call}) || rc=$?\nprintf "%s\\n%s" "$rc" "$out"'
    args = [case["fn"]] + [expand(a, B) for a in case["args"]]
    out, err = _bash(script, args, expand(case["cwd"], B), env)
    rc, _, text = out.partition("\n")
    return int(rc), text, err.strip()


def run_core(case, B):
    """(status, stdout, stderr) of the core's counterpart of the lib.sh function, in lib.sh's terms."""
    if str(ROOT / "lib") not in sys.path:
        sys.path.insert(0, str(ROOT / "lib"))
    from sdlc_engine.core import errors, lists, paths, port
    from sdlc_engine.core.model import short
    from sdlc_engine.core.rules.common import rel_path, test_path_hit

    fn, cwd = case["fn"], expand(case["cwd"], B)
    args = [expand(a, B) for a in case["args"]]
    plugin = str(B / "plugin")

    def absolute(p):
        return p if p.startswith("/") else f"{cwd}/{p}"

    if fn in ("real_path", "lexical_path"):
        try:
            if fn == "real_path":
                return 0, paths.real_path(args[0], cwd, pattern=args[1:] == ["pattern"]), ""
            return 0, paths.lexical_path(args[0], cwd), ""
        except errors.PathUnresolvable as e:
            return 1, "", f"zouj-ai-sdlc: can't resolve '{short(e.path)}': {e.reason}"
    if fn == "list_absent":
        return (0 if lists._absent(absolute(args[0])) else 1), "", ""
    if fn == "list_error":
        return 2, port.from_error(errors.ListUnusable(args[1]), args[0]).message().rstrip("\n"), ""
    try:
        if fn == "read_list":
            return (1 if lists.read_list(absolute(args[0]), "list") is None else 0), "", ""
        if fn == "glob_match":
            entries = lists.read_list(absolute(args[1]), "list")
            if entries is None:
                return 1, "", ""
            hit = next(((g, r) for g, r in entries if lists.Glob(g).match(args[0])), None)
        elif fn == "config_match":
            hit = lists.ListSet(os.path.join(plugin, "defaults"), args[1]).match(args[2], args[0])
        elif fn == "is_test_path":
            return (1 if test_path_hit(lists.ListSet(os.path.join(plugin, "defaults"), args[1]), rel_path(args[0], args[1])) is None else 0), "", ""
        else:
            raise ValueError(fn)
    except errors.ListUnusable:
        return 2, "", ""
    return (1, "", "") if hit is None else (0, f"{hit[0]} {hit[1]}", "")


# what the core is held to, per function: read_list's stdout is the list's raw text and the list functions' stderr is
# whatever `cat` or `head` printed, so only the status (and glob_match's matching line) are compared there
COMPARED = {
    "real_path": ("rc", "out", "err"),
    "lexical_path": ("rc", "out", "err"),
    "glob_match": ("rc", "out"),
    "config_match": ("rc", "out"),
    "read_list": ("rc",),
    "list_absent": ("rc",),
    "is_test_path": ("rc",),
    "list_error": ("rc", "out"),
}


def load():
    if not FIXTURE.exists():
        raise FileNotFoundError(f"{FIXTURE.relative_to(ROOT)} is missing: record it with python3 tests/record_lib_sh.py")
    return json.loads(FIXTURE.read_text())


def _each(group, lists, body):
    """Build the group's fixture in a fresh fixed-length base and call body(case, B) for each case the host can run,
    with the case's ops applied; returns the skipped cases' labels."""
    build, _ = GROUPS[group]
    top, base = make_base()
    skipped = []
    try:
        B = base / group
        B.mkdir()
        build(B, lists)
        for case in body.cases:
            if not all(host_has(n) for n in case.get("needs", ())):
                skipped.append(case["label"])
                continue
            undo = apply_ops(B, case.get("ops", ()))
            try:
                body(case, B)
            finally:
                undo()
    finally:
        remove_tree(top)
    return skipped


def assert_core_matches(tc, group, extra=None):
    """unittest helper: the core gives lib.sh's recorded result for every case of `group` (a subTest each).
    `extra(case, B)` runs further checks of the test's own on each case (a reference such as GNU realpath)."""
    data = load()
    cases = data["groups"][group]
    tc.assertTrue(cases, group)

    def body(case, B):
        with tc.subTest(case["label"][:80]):
            got = dict(zip(("rc", "out", "err"), run_core(case, B)))
            want = {k: expand(case[k], B) if isinstance(case[k], str) else case[k] for k in ("rc", "out", "err")}
            for k in COMPARED[case["fn"]]:
                tc.assertEqual(got[k], want[k], f"{k} of {case['fn']} {case['args']!r}"[:300])
            if extra:
                extra(case, B)

    body.cases = cases
    return _each(group, data["lists"], body)


def lib_copy(want_sha, tmp):
    """The lib.sh to run: the work tree's while it exists, else main's (or origin/main's) written to `tmp`, provided
    its sha256 is `want_sha` (any, if None); SystemExit with the reason when there is none."""
    if LIB.exists():
        return LIB
    for ref in ("main", "origin/main"):
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:hooks/lib.sh"], capture_output=True, check=False)
        if r.returncode == 0 and (want_sha is None or hashlib.sha256(r.stdout).hexdigest() == want_sha):
            copy = Path(tmp) / "lib.sh"
            copy.write_bytes(r.stdout)
            return copy
    raise SystemExit(
        "hooks/lib.sh was deleted in 0023 S13 and neither main nor origin/main holds the copy the fixture was recorded "
        "from: the recorded values are final and can no longer be checked; the tests replay them against the core"
    )


def record(lists, lib=LIB):
    loc = utf8_locale()
    if loc is None:
        raise SystemExit("no locale in which bash counts '€' as one character: lib.sh's byte counts can't be recorded")
    stubs = Path(tempfile.mkdtemp())
    try:
        (stubs / "realpath").write_text("#!/bin/sh\nexit 1\n")  # lib.sh never needs GNU realpath (0020 S6)
        (stubs / "realpath").chmod(0o755)
        out = {}
        blen_base = BASE_LEN
        for group, (_, cases_fn) in GROUPS.items():
            cases = cases_fn("{B}", blen_base + 1 + len(group))
            results = []

            def body(case, B, results=results, group=group):
                env = {**os.environ, "LIB": str(lib), "CLAUDE_PLUGIN_ROOT": str(B / "plugin"), "LC_ALL": loc,
                       "LANG": loc, "PATH": f"{stubs}:{os.environ.get('PATH', '/usr/bin:/bin')}"}  # fmt: skip
                rc, text, err = run_lib(case, B, env)
                if group == "matching_equivalent_on_shipped_lists":
                    ref, _ = _bash(
                        f'set -euo pipefail\nsource "$LIB"\n{REFERENCE_GLOB_MATCH}\nrc=0; out=$(ref_glob_match "$@") '
                        '|| rc=$?\nprintf "%s\\n%s" "$rc" "$out"', ["ref", *[expand(a, B) for a in case["args"]]],
                        str(B), env,
                    )  # fmt: skip
                    if ref != f"{rc}\n{text}":
                        raise SystemExit(f"lib.sh's glob_match and the reference differ on {case['label']}: {ref!r}")
                results.append({**case, "rc": rc, "out": templatize(text, B), "err": templatize(err, B)})

            body.cases = cases
            skipped = _each(group, lists, body)
            if skipped:
                raise SystemExit(f"{group}: this host can't run {skipped}; record where it can")
            out[group] = results
        return out
    finally:
        shutil.rmtree(stubs)


def main(argv):
    check = argv[1:] == ["--check"]
    if argv[1:] not in ([], ["--check"]):
        print("usage: python3 tests/record_lib_sh.py [--check]", file=sys.stderr)
        return 2
    if os.geteuid() == 0:
        print("run as a non-root user: root ignores the mode-000 cases", file=sys.stderr)
        return 2
    if check:
        data = load()
        with tempfile.TemporaryDirectory() as tmp:
            lib = lib_copy(data.get("recorded_from", {}).get("hooks/lib.sh sha256"), tmp)
            groups = record(data["lists"], lib)
        if lib != LIB:  # bash names the sourced file in its errors: the copy's path reads as the recorded one
            for cases in groups.values():
                for c in cases:
                    c["err"] = c["err"].replace(str(lib), str(LIB))
        diffs = [
            (g, old["label"], k, old[k], new[k])
            for g in data["groups"]
            for old, new in zip(data["groups"][g], groups.get(g, []))
            for k in ("rc", "out", "err")
            if old[k] != new[k]
        ]
        diffs += [(g, "", "cases", len(data["groups"][g]), len(groups.get(g, []))) for g in data["groups"]
                  if len(data["groups"][g]) != len(groups.get(g, []))]  # fmt: skip
        for d in diffs:
            print("DIFF", *d)
        n = sum(len(v) for v in data["groups"].values())
        where = "today's hooks/lib.sh" if lib == LIB else "hooks/lib.sh as main holds it"
        print(f"{n} recorded cases in {len(data['groups'])} groups; {len(diffs)} differ from {where}")
        return 1 if diffs else 0
    if not LIB.exists():
        print(
            "hooks/lib.sh was deleted in 0023 S13: the recorded values are final and are never re-recorded (from the "
            "core or a copy); `--check` compares them with main's copy while main holds it",
            file=sys.stderr,
        )
        return 2
    lib = LIB
    lists = {name: (ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / name).read_text() for name in LISTS}
    data = {
        "recorded_from": {"hooks/lib.sh sha256": hashlib.sha256(lib.read_bytes()).hexdigest()},
        "lists": lists,
        "groups": record(lists),
    }
    FIXTURE.write_text(json.dumps(data, indent=1, ensure_ascii=True) + "\n")
    n = sum(len(v) for v in data["groups"].values())
    print(f"recorded {n} cases in {len(data['groups'])} groups to {FIXTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
