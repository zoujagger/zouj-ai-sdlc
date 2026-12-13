#!/usr/bin/env python3
"""Split v0.4.3's `lib/sdlc_engine/guards.py` into the package `lib/sdlc_engine/guards/` (intent 0028, S2).

Each top-level definition moves verbatim, with its comment lines, into one of seven layered modules; nothing in a
definition is edited. A comment run right after a definition and followed by a blank line continues that definition
and moves with it; any other comment line moves with the statement after it (0028 R1-3, R2-1). The map (plan.md, Approach):
  1. seed each definition with its concern's module (`seed`, by name; `OVERRIDE` for the entry points and the few
     shared primitives whose name doesn't say their concern);
  2. sink a definition used from several modules to the lowest of their layers, as far as its own uses allow;
  3. lift a definition that uses a higher layer to that layer;
  4. repeat 2-3 until nothing moves.
A module imports what it uses of v0.4.3's imports (relative imports one level deeper) and, by name, what it uses from
lower layers. `__init__.py` keeps v0.4.3's docstring, imports and `__all__`, and imports every definition by name, so
`sdlc_engine.guards.X` is the same object as before. Also writes tests/fixtures/guards-layout.json (name → module).
Stdlib only. Run from the repo, on v0.4.3's file:

    python3 scripts/guards-split.py lib/sdlc_engine/guards.py lib/sdlc_engine/guards tests/fixtures/guards-layout.json
"""
import ast
import importlib.util
import json
import re
import sys
import textwrap
from pathlib import Path

LAYERS = ("bounds", "paths", "git_ops", "commands", "human_only", "edit", "bash")  # lowest first (spec R-1)
DOCS = {
    "bounds": "Deadlines, the watchdog, byte, entry and nesting budgets, and `_block`, the block builder every module uses.",
    "paths": "Path resolution, links, globs, braces, devices, and the protected, secret and toolchain paths.",
    "git_ops": "Git: subcommands and options, refs and main, pathspecs, plumbing, incoming changes, config and GIT_* variables.",
    "commands": "Command semantics on tokens: wrappers, nested shells, find, tar, patch, ln, write and delete targets.",
    "human_only": "The human-only text checks: G-GATE-06 (trailers), G-ENV-02 (env markers), G-GATE-07 (engine commands, engine.sh).",
    "edit": "Edit/Write/MultiEdit: check_edit, simulate, check_artifact.",
    "bash": "Shell commands: check_bash and the per-segment walk, _check_command.",
}
OVERRIDE = {
    "_block": "bounds",
    "_resolved": "paths",
    "_union": "commands",
    "_git_bounded": "git_ops",
    "_scaffold_elsewhere": "bash",
    "_check_bash_bounded": "bash",
    "ARTIFACT_RE": "edit",
    "check_edit": "edit",
    "simulate": "edit",
    "check_artifact": "edit",
    "check_bash": "bash",
    "_check_bash": "bash",
    "_check_command": "bash",
}
CONCERNS = (  # each word starts a name part (after `_` or at the start): `prefix` isn't `ref` (0028 R1-3)
    ("bounds", r"deadline|watchdog|budget|alarm|limit$|bytes$|max_|substituted$|path_dirs"),
    ("human_only", r"trailer|engine|human|env_re|marker|uninstall|hook_sh|approve|dynamic_engine|fold_newline|claude"),
    ("git_ops", r"git|ref|stash|merge|rebase|branch|worktree|config|alias|plumb|incoming|revert|reset|switch|pathspec"
                r"|checkout|tree|commit|ls_files|tracked|head|main"),
    ("paths", r"path|rel(?![a-z])|real|expand|brace|glob|fnmatch|dir|home|toolchain|protected|device|proc(?![a-z])"
              r"|secret|ancestor|contains|resolved|cwd"),
)  # fmt: skip


def seed(name):
    if name in OVERRIDE:
        return OVERRIDE[name]
    for module, pattern in CONCERNS:
        if re.search(rf"(?:^|_)(?:{pattern})", name.lower()):
            return module
    return "commands"


def bound(node):
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return (node.name,)
    if isinstance(node, ast.Assign):
        out = []
        for t in node.targets:
            out += [t.id] if isinstance(t, ast.Name) else [e.id for e in t.elts]
        return tuple(out)
    if isinstance(node, ast.AnnAssign):
        return (node.target.id,)
    return ()


def _names():
    """scripts/guards-names.py, whose `uses` both scripts and the package's tests share."""
    spec = importlib.util.spec_from_file_location("guards_names", Path(__file__).with_name("guards-names.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def split(src):
    lines = src.splitlines()
    tree = ast.parse(src)
    doc, imports, units = None, [], []
    prev_end = 0
    for node in tree.body:
        start = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        if isinstance(node, ast.Expr) and doc is None and not units and not imports:
            doc = "\n".join(lines[start - 1 : node.end_lineno])
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            imports.append(node)
        else:
            # Comment lines between two statements (0028 R1-3, R2-1): a run right after a definition, with no blank line
            # between, continues it only when a blank line follows the run (TAR_ABSOLUTE_RE's second line); a run the
            # next statement follows directly heads that statement, as do section headers and other comments.
            gap = list(range(prev_end + 1, start))
            trailing = []
            while gap and lines[gap[0] - 1].lstrip().startswith("#"):
                trailing.append(gap.pop(0))
            if trailing and gap and not lines[gap[0] - 1].strip() and units and units[-1]["node"].end_lineno == prev_end:
                units[-1]["text"] += "\n" + "\n".join(lines[i - 1] for i in trailing)
            elif trailing:
                gap = trailing + gap
            comments = [i for i in gap if lines[i - 1].lstrip().startswith("#")]
            head = comments[0] if comments else start
            units.append({"names": bound(node), "node": node, "text": "\n".join(lines[head - 1 : node.end_lineno])})
        prev_end = node.end_lineno
    imported = {(a.asname or a.name).split(".")[0] for n in imports for a in n.names}
    owner = {n: i for i, u in enumerate(units) for n in u["names"]}
    for u in units:
        used = _names().uses(u["text"])
        u["deps"] = sorted({owner[n] for n in used if n in owner} - {units.index(u)})
        u["imports"] = used & imported
    return doc, imports, units


def assign(units):
    L = {m: i for i, m in enumerate(LAYERS)}
    where = []
    for u in units:
        where.append("__init__" if u["names"] == ("__all__",) else seed(u["names"][0]))
    users = {i: set() for i in range(len(units))}
    for i, u in enumerate(units):
        for d in u["deps"]:
            users[d].add(i)
    layered = [i for i in range(len(units)) if where[i] != "__init__"]

    def lift():
        changed = True
        while changed:
            changed = False
            for i in layered:
                need = max([L[where[d]] for d in units[i]["deps"]] + [L[where[i]]])
                if need > L[where[i]]:
                    where[i], changed = LAYERS[need], True

    for _ in range(len(units)):
        moved = False
        for i in layered:
            if units[i]["names"][0] in OVERRIDE or not users[i]:
                continue
            low = min(L[where[u]] for u in users[i])
            floor = max([L[where[d]] for d in units[i]["deps"]] + [0])
            if max(low, floor) < L[where[i]]:
                where[i], moved = LAYERS[max(low, floor)], True
        lift()
        if not moved:
            break
    for i in layered:  # the invariant the package's imports rely on
        assert all(L[where[d]] <= L[where[i]] for d in units[i]["deps"]), units[i]["names"]
    return where


def relative(node):
    """An import statement's text, a relative one made one level deeper (it now sits in a subpackage)."""
    if isinstance(node, ast.ImportFrom) and node.level:
        node = ast.ImportFrom(module=node.module, names=node.names, level=node.level + 1)
    return node


def import_text(node, keep):
    names = [a for a in node.names if (a.asname or a.name).split(".")[0] in keep]
    if not names:
        return None
    node = relative(node)
    if isinstance(node, ast.Import):
        return "\n".join(ast.unparse(ast.Import(names=[a])) for a in names)
    return from_text("." * node.level + (node.module or ""), [ast.unparse(a) for a in names])


def from_text(module, names):
    one = f"from {module} import {', '.join(names)}"
    if len(one) <= 120:
        return one
    return f"from {module} import (\n" + "".join(f"    {n},\n" for n in names) + ")"


def grouped(texts):
    """The import lines, a blank line between the absolute and the relative ones, as in v0.4.3."""
    absolute = [t for t in texts if not t.startswith("from .")]
    rel = [t for t in texts if t.startswith("from .")]
    return absolute + ([""] if absolute and rel else []) + rel


def render(module, doc, imports, units, where):
    mine = [i for i, w in enumerate(where) if w == module]
    keep = set().union(*(units[i]["imports"] for i in mine)) if mine else set()
    lower = {}
    for i in mine:
        for d in units[i]["deps"]:
            if where[d] != module:
                lower.setdefault(where[d], set()).update(units[d]["names"])
    head = textwrap.fill(DOCS[module], 117, initial_indent='"""', subsequent_indent="").removeprefix('"""')
    out = ['"""' + head, "", "Moved verbatim from v0.4.3's guards.py (intent 0028).", '"""', ""]
    texts = [t for t in (import_text(n, keep) for n in imports) if t]
    for m in LAYERS:
        if m in lower:
            texts.append(from_text(f".{m}", [n for u in units for n in u["names"] if n in lower[m]]))
    out += grouped(texts)
    text, prev = "\n".join(out), None
    for i in mine:
        block = isinstance(units[i]["node"], (ast.FunctionDef, ast.ClassDef))
        sep = "\n\n\n" if prev is None or block or prev else "\n"  # two blank lines around a def or class
        text += sep + units[i]["text"]
        prev = block
    return text


def render_init(doc, imports, units, where):
    out = [doc.rstrip('"').rstrip() + "\n\nA package since intent 0028: this facade keeps every v0.4.3 name; each is"
           " defined in one module, lowest layer first:\nbounds, paths, git_ops, commands, human_only, edit, bash. A function reads its"
           " globals in its own module, so a\nmodule-level value (`WATCHDOG_SECONDS`, …) is read, and must be set or"
           " patched, in each module that imports it,\nthis facade included for callers such as cli.py.\n\"\"\"",
           "", "# ruff: noqa: F401  (the facade re-exports)"]  # fmt: skip
    out += grouped([t for t in (import_text(n, {(a.asname or a.name).split(".")[0] for a in n.names}) for n in imports) if t])
    out += [from_text(f".{m}", [n for i, u in enumerate(units) if where[i] == m for n in u["names"]]) for m in LAYERS]
    out += ["", ""] + [u["text"] for i, u in enumerate(units) if where[i] == "__init__"]
    return "\n".join(out) + "\n"


def main(argv):
    src_path, out_dir, layout_path = (Path(a) for a in argv)
    doc, imports, units = split(src_path.read_text())
    where = assign(units)
    out_dir.mkdir(exist_ok=True)
    for m in LAYERS:
        (out_dir / f"{m}.py").write_text(render(m, doc, imports, units, where) + "\n")
    (out_dir / "__init__.py").write_text(render_init(doc, imports, units, where))
    layout = {n: where[i] for i, u in enumerate(units) for n in u["names"]}
    layout_path.write_text(json.dumps(layout, indent=1, sort_keys=True) + "\n")
    for m in LAYERS:
        print(f"{m:11} {sum(1 for w in where if w == m):4} definitions")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
