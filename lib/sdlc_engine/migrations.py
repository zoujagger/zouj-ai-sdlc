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


# 0029 S2: the `legacy-approvals` migration is gone with signing; S5 adds the 0.5.0 one.
MIGRATIONS = []
