"""Edit/Write/MultiEdit: check_edit, simulate, check_artifact.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import re
from pathlib import Path

from .. import artifacts as A
from .. import engine_roots
from ..core import errors
from ..core.port import LIST_PROCEDURE
from ..machine import SCHEMAS, gate, glob_hit, globs, initialized, lock, phrase, project_root
from .bounds import _block
from .paths import GUARDED_RE, INTENT_TREE_RE, INTENT_DIR_RE, _rel
from .commands import lock_procedure, _in_engine, _engine_refusal, _location_refusal, _record_refusal


ARTIFACT_RE = re.compile(r"^\.aiops/(\d{4}-[a-z0-9-]+)/(intent|spec|plan|review)\.md$")


# ---------------------------------------------------------------- Edit / Write / MultiEdit


def simulate(tool, ti, path):
    """The file content after the tool runs, or None if it can't be predicted (the tool will fail anyway)."""
    if tool == "Write":
        return ti.get("content", "")
    current = path.read_text() if path.is_file() else ""
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    for e in edits or []:
        old, new = e.get("old_string", ""), e.get("new_string", "")
        if old not in current:
            return None
        current = current.replace(old, new) if e.get("replace_all") else current.replace(old, new, 1)
    return current


def check_edit(data):
    ti = data.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("notebook_path")
    if not path:
        return None
    cwd = data.get("cwd") or "."
    root = project_root(cwd)
    if not initialized(root):
        return None
    try:  # the engine roots, once per call (0052 S5, contract 4); dormant without `.aiops/`, as the rest is
        roots = engine_roots.roots(str(Path.home()))
    except errors.EngineRecordUnusable as e:
        return _record_refusal(e)
    located = _location_refusal(cwd)
    if located:  # an engine the agent can change judges nothing (0053 S5, contract 7)
        return located
    hit = _in_engine(path, cwd, roots)
    if hit and hit[0] == "plugin":
        return _block(
            "G-TOOL-01",
            f"'{path}' is inside the installed plugin, which the human runs to approve.",
            "change the plugin through its own repo.",
        )
    if hit:
        return _engine_refusal("G-TOOL-01", f"'{path}'", *hit)
    rel = _rel(root, path, cwd)
    if rel is None:
        return None
    folded = rel.casefold()
    if GUARDED_RE.match(rel) or GUARDED_RE.match(folded):
        return _block(
            "G-ART-01",
            f"'{rel}' is engine state or human-owned configuration.",
            "propose the change in chat; a human edits .aiops/config. State changes go through `sdlc`.",
        )
    if INTENT_TREE_RE.match(folded) and not rel.startswith(".aiops/"):  # 0026 R-4: the literal exemption below
        return _block(
            "G-ART-01",
            f"'{rel}' is a case variant of .aiops/ (an intent folder or its artifacts): on a case-insensitive "
            "filesystem it is the same file, outside the artifact checks.",
            "edit the lower-case path (.aiops/…), so the artifact checks see the change.",
        )
    folded_dir, literal_dir = INTENT_DIR_RE.match(folded), INTENT_DIR_RE.match(rel)
    if (ARTIFACT_RE.match(folded) and not ARTIFACT_RE.match(rel)) or (  # 0026 S12 (H-2): PLAN.md, 0001-CSV-EXPORT/
        folded_dir and (not literal_dir or literal_dir.group(1) != folded_dir.group(1))
    ):
        return _block(
            "G-ART-01",
            f"'{rel}' is a case variant of an intent folder or artifact under .aiops/: on a case-insensitive "
            "filesystem it is the same file, outside the artifact checks.",
            "edit the lower-case path (.aiops/NNNN-slug/intent.md, spec.md, plan.md, review.md), so the artifact "
            "checks see the change.",
        )
    m = ARTIFACT_RE.match(rel)
    if m:
        new = simulate(data.get("tool_name", ""), ti, root / rel)
        return None if new is None else check_artifact(root / ".aiops" / m.group(1), m.group(2), new)
    if rel.startswith(".aiops/"):
        return None
    try:  # the shipped list fails closed (0052 contract 7), with core's wording; check_edit's only list read
        exempt = globs(root, "readonly-exempt")
    except errors.ListUnusable as e:
        return _block(
            "G-FAIL-06", f"the pattern list '{e.name}' can't be used, so the guard fails closed.",
            LIST_PROCEDURE.format(name=e.name),
        )  # fmt: skip
    if glob_hit(rel, exempt):
        return None
    locked, reason, st = lock(root)
    if locked:
        return _block("G-LOCK-01", f"cannot edit '{rel}': {reason}.", lock_procedure(st))
    return None


def check_artifact(d, kind, new_text):
    schema = SCHEMAS[kind]
    ident = d.name[:4]
    path = d / f"{kind}.md"
    new = A.parse(new_text)
    gate_value = schema["gate"]
    if new.get("id") and new.get("id") != ident:
        return _block(
            "G-ART-02",
            f"`id: {new.get('id')}` in {kind}.md must match its folder ({ident}).",
            "keep `id` equal to the folder number; artifacts can't be moved between intents.",
        )
    if not path.is_file():
        if schema["requires"]:
            ok, why = gate(d, schema["requires"])
            if not ok:
                req = schema["requires"]
                return _block(
                    "G-GATE-01",
                    f"{kind}.md needs an approved {req}.md first ({req}.md: {why}).",
                    f"finish {req}.md and ask the human to type `{phrase(req, ident)}`.",
                )
        if gate_value and new.get("status") not in ("", "Draft"):
            return _block(
                "G-GATE-02",
                f"a new {kind}.md must start as `status: Draft`.",
                "write it as Draft; the human approves it by typing the approval phrase.",
            )
        if any(new.get(f) for f in A.APPROVAL_FIELDS):
            return _block(
                "G-GATE-03",
                "approved-* fields are written only by a human approval.",
                "leave them out; they are stamped when the human approves.",
            )
        return None
    old = A.parse(path.read_text())
    if old.get("id") != new.get("id"):
        return _block("G-ART-03", f"`id` in {kind}.md can't be changed.", "keep `id` equal to the folder number.")
    for f in A.APPROVAL_FIELDS:
        if old.get(f) != new.get(f):
            return _block(
                "G-GATE-04",
                f"`{f}` in {kind}.md can only be written by a human approval.",
                f"leave approval fields untouched. The human types `{phrase(kind, ident)}`."
                if gate_value
                else "leave approval fields untouched.",
            )
    if gate_value and new.get("status") != old.get("status") and new.get("status") != "Draft":
        return _block(
            "G-GATE-05",
            f"setting {kind}.md to `status: {new.get('status')}` is a human decision.",
            f"stop and ask the human to type `{phrase(kind, ident)}` in the prompt."
            if new.get("status") == gate_value
            else "only `Draft` may be set by the agent.",
        )
    return None
