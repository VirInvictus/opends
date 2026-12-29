# darkfix for Dark Sun: Wake of the Ravager

Bugfix patch for *Dark Sun: Wake of the Ravager* (1994). Targets
the GOG release (engine version 1.10).

Part of the [OpenDS](../README.md) community toolkit. The patch
ships as `darkfix-ds2` releases; the rest of OpenDS provides the
tools used to author them.

This is the headline patch: *Wake of the Ravager* shipped with
game-breaking bugs that even SSI's 1.02 and 1.10 patches did not
fully resolve. There has never been a public unofficial patch.
This will be the first.

Status: v0.3.0 ships `fix.ds2.deadtriggers`
(37 dead-trigger registrations repointed to their objects' working
handlers; the 2 provably handlerless pickup rows are documented as
left; see [`fixes/001-deadtriggers.md`](fixes/001-deadtriggers.md)).
The headline target remains **the mines elevator freeze**
([`../docs/reference/known-bugs.md`](../docs/reference/known-bugs.md) section 2.1);
see [`../roadmap.md`](../roadmap.md).

The applier machinery is proven on the DS1 side
([`../ds1-patch/`](../ds1-patch/): the distribution format and
no-op round-trip landed in v0.0.1, and v0.1.0 shipped the first
real fix, `fix.ds1.deadtriggers`, 2026-09-11). `scripts/` is a
byte-identical copy of the DS1 applier: each patch tree and zip
stays self-contained, everything specific to a game comes from its
`manifest.toml`, and CI fails if the two copies differ
(2026-12-26, after the DS2 copy fell behind and silently ignored
`REPAIRS` fixes).

## Layout

- `LICENSE`: MIT, same as the toolkit (spec 14).
- `VERSION`: patch version (docs/reference/versioning.md; single source
  for the release tooling).
- `manifest.toml`: schema v1 (spec.md §4); target game and the
  canonical hashes of every file an enabled fix touches. The
  applier refuses any other engine build.
- `fixes/`: one markdown writeup + one applier script per fix.
  Each fix has a stable identifier (`fix.ds2.<short-name>`).
- `scripts/apply.py`: the umbrella applier.

## Player install

The mechanics are identical to
[`darkfix-ds1`](../ds1-patch/README.md); read its full
player-facing install walkthrough (Windows-first `py` steps,
what gets backed up, how to revert and verify). Summary: unzip
the release, run `py apply.py "C:\GOG Games\Dark Sun 2"` from
the unzipped folder, and launch the game normally. The applier
verifies your install hash, backs up touched files to
`darkfix-backup/`, applies the enabled fixes, and journals;
`--unapply` reverts, `--reapply` upgrades a patched game to this
release in one step, `--dry-run` previews, `--status` says what each
fix does, and `--enable` / `--disable` pick fixes for one run. GOG 1.10 is the only supported base by
policy; a non-canonical install gets a hard refusal
([`../docs/reference/install-variants.md`](../docs/reference/install-variants.md)
section 7).

## Notes specific to DS2

- The GOG release ships music as `MUSIC/Track02.ogg` ... `Track41.ogg`.
  We do not touch these.
- The CD image at `game.gog` is a Mode 2/2352 data track. We do
  not touch this either; the original game files we patch live
  outside it in the installer's filesystem.
- `*.FLI` cinematics are Autodesk Animator FLIC. We do not touch
  these.
- The bugfix surfaces are: `DSUN.EXE`, `GPLDATA.GFF`,
  `RESOURCE.GFF`, `OBJEX.GFF`, and the `RGN*.GFF` family.

## Authoring a new fix

See [`../docs/reference/patch-workflow.md`](../docs/reference/patch-workflow.md),
the cookbook
([`../docs/cookbook/author-first-darkfix.md`](../docs/cookbook/author-first-darkfix.md)),
and `tools/exe-patch` for the EXE-surface authoring gate.
