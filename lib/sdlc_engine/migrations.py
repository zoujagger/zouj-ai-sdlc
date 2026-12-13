"""Migrations `sdlc upgrade` lists when a repo moves to a new plugin version.

Each migration says whether it is still pending (`applies`, idempotent detection) and whether only the human may run
it. `upgrade` never runs a human-only migration: it prints the command. A migration is recorded in install-state
as applied once `applies` turns false.
"""

from typing import Callable, NamedTuple


class Migration(NamedTuple):
    id: str
    applies: Callable
    human_only: bool
    command: str
    why: str


def obsolete(root):
    """What v0.4.4's signing left that 0.5.0 no longer reads: the config's `strict` profile and signing keys, and
    the signer and legacy lists. Human-owned, so only listed (`sdlc doctor`, `sdlc upgrade`), never removed."""
    import json

    from .machine import OBSOLETE_FILES, OBSOLETE_KEYS, REMOVED_PROFILE_AS

    found = []
    try:
        data = json.loads((root / ".aiops" / "config.json").read_text())
    except (OSError, ValueError):
        data = None
    if isinstance(data, dict):
        if data.get("profile") in REMOVED_PROFILE_AS:
            found.append(f"`profile: {data['profile']}` (set `{REMOVED_PROFILE_AS[data['profile']]}`)")
        found += [f"`{k}`" for k in OBSOLETE_KEYS if k in data]
    found += [rel for rel in OBSOLETE_FILES if (root / rel).exists() or (root / rel).is_symlink()]
    return found


MIGRATIONS = [
    Migration(
        "0.5.0",
        lambda root: bool(obsolete(root)),
        True,
        "edit .aiops/config.json and delete the listed files, in a reviewed change",
        "approvals are no longer signed (0.5.0): remove `strict`, `require_signed_approvals`, `approval_key_policy`, "
        ".aiops/config/allowed-signers and .aiops/config/legacy-approvals where present",
    ),
]
