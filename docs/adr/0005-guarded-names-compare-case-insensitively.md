# ADR 0005: Guarded names compare case-insensitively, on every filesystem

- Status: Accepted
- Date: 2026-12-07
- Deciders: zoujagger (intent 0026 intent and spec gates)

## Context
The guards compare `.aiops`, `.git` and the `protected-paths` and `secret-paths` globs byte for byte. On a
case-insensitive filesystem (default macOS, Windows) `rm -rf .AIOPS`, `echo x > .Claude/settings.json` or a read of
`.ENV` reaches the real file while the guard sees another name. The intent decided to fold case always, with no
filesystem probe, and accepted that on Linux a literal `.AIOPS` (a different directory there) is refused too.

## Decision
- A guarded name matches if its **literal** form matches, **or** its `str.casefold()` form matches the casefolded
  pattern. The literal match comes first, so no decision becomes laxer: folding can only add a block (a POSIX class
  such as `[[:upper:]]`, which folding would break, still matches literally).
- It applies to `.aiops` and its contents, `.git`, and the `protected-paths` and `secret-paths` lists (the plugin's
  and the repo's), in the gate guard (`machine.glob_hit_ci`) and in the core's `ListSet.match`, so in every guard
  that matches them: `engine.sh pre-bash`, guard-bash's secret scan, guard-read (Read/Grep/Glob) and guard-files
  (Edit/Write), with no per-guard flag (spec 0026, resolved question 2).
- **Allowances stay literal**: `readonly-exempt`, the secret-template names (`.env.example|.sample|.template`) and
  `allowed-commands`. Case never widens an exemption.
- `casefold()`, not `lower()`, so the Kelvin sign and the long s fold as the filesystems fold them. Git lookups of
  tracked files use the `:(icase)` pathspec magic.

## Consequences
- A human-owned list changes meaning: a project glob `Docs/*` in `protected-paths` also protects `docs/x`. CHANGELOG
  0.4.2 says so.
- On Linux, `.AIOPS`, `.GitHub/workflows/…`, `Secrets/…` or `X.KEY` are refused like their lower-case forms.
- Filesystem folding that `casefold()` doesn't model (APFS normalization of non-ASCII names, NTFS's upcase table)
  stays a known gap; the shipped guarded names are ASCII.
- Hard to reverse: once repos rely on a case-folded `secret-paths`, returning to literal matching reopens reads and
  writes on case-insensitive filesystems.
