# ADR 0011: The user-level engines record

- Status: Accepted (the human, at intent 0052's spec gate, 2026-12-28)
- Date: 2026-12-28
- Deciders: zoujagger (intent 0052 spec gate)
- Builds on: [ADR 0010](0010-unified-distribution-model.md) (Contract 1, *Protection*: "every engine recorded on the
  machine", the record proposed at `~/.config/zouj-ai-sdlc/engines`)

## Context
ADR 0010 makes every guarded call protect every engine bound on the machine, whichever harness it is bound to, and
keeps those engines in one user-level record. Three follow-ups touch that record: F2a (intent 0052) reads it on every
call, F2b writes and prunes it (`bind`, `repair`, `unbind`, an `upgrade` that drops an engine directory), and F3's
`sdlc doctor` lists it. They need one format, one path and one definition of "unreadable" that outlives any one of
them, and an old engine has to fail closed on a record a newer one writes.

## Decision
- **Path.** `<home>/.config/zouj-ai-sdlc/engines`, with `<home>` the call's home directory. `$XDG_CONFIG_HOME` is not
  read: a hook and the human's terminal can see different values, and a record written in one place and read from
  another would silently protect nothing. The path and its directory are `defaults/toolchain-paths` entries.
- **Format, version 1.** UTF-8 text, at most 64 KiB. The first line is exactly `zouj-ai-sdlc-engines 1`. Each later
  line is blank, a comment starting with `#`, or one engine directory: the directory that holds the `sdlc_engine`
  package (its import directory), as an absolute, lexically normal path (`os.path.normpath(p) == p`, no `.` or `..`
  component, no trailing `/`) of at most 4,095 bytes with no control character. At most 256 entries. An entry needn't
  exist (a removed engine is pruned by F2b, not refused here).
- **Absent** (nothing at the path, not even a dangling link, and its nearest existing ancestor a searchable
  directory): no engine is recorded, and calls proceed.
- **Unreadable**, and every guarded call blocks with `G-FAIL-05` naming the record and how to fix it: a link; not a
  regular file; owned by another user than the one running the engine (root excepted); group- or world-writable; over
  64 KiB; not UTF-8; a first line other than the header (an unknown version included); a bad entry line; over 256
  entries; an entry that is `/`, the home directory or a directory above it; an ancestor that isn't a directory.
- **Writers.** Only the engine's own commands, in F2b, run by the human where the agent markers exist; the agent's
  Edit/Write and shell writes are refused by `toolchain-paths`. Readers never write it.
- **A new version** changes the header. An engine that doesn't know the version reads the record as unreadable and
  blocks: fail closed, so a newer writer can't make an older reader protect less.

## Consequences
- One small file read per guarded call, no process, no network (ADR 0010's budget).
- A record broken by hand blocks every guarded call, Reads included, until the human fixes or removes it.
- Anything running as the user can still rewrite the record (an interpreter write): emptying it removes only the
  cross-harness protection; each call still protects its own engine and interpreter.
