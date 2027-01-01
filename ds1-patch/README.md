# darkfix for Dark Sun: Shattered Lands

Bugfix patch for *Dark Sun: Shattered Lands* (1993). Targets the
GOG release (engine version 1.10).

Part of the [OpenDS](../README.md) community toolkit. The patch
ships as `darkfix-ds1` releases; the rest of OpenDS provides the
tools used to author them.

## Status

Two fixes are on by default:

- `fix.ds1.deadtriggers`: enemies in the Darkhold endgame fight back
  again, and look texts that had stopped working return.
- `fix.ds1.script-repairs`: ends the Lava Rifts ranger's dialog loop, and
  lets you talk to Linara again after the extract.

Nine more ship off. They pass every check we can make without playing,
but nobody has confirmed them in the game yet
([issue #18](https://github.com/VirInvictus/opends/issues/18)). One
option, `fix.ds1.stage-gate`, skips the wait between the stages of the
final battle. `apply.py --status` lists them all, and the
[QA packet](../docs/qa/qa-packet-ds1-script-repairs-beta.md) says how to
test them.

Two earlier fixes, `fix.ds1.trustee-rounds` and `fix.ds1.slave-follow`,
were withdrawn in 0.2.0-beta.8; their files in `fixes/` record why. The
history of each release is in
[`patchnotes.md`](../patchnotes.md), and each fix has a writeup in
`fixes/`.

## Layout

- `LICENSE`: MIT, same as the toolkit (spec 14).
- `VERSION`: patch version (docs/reference/versioning.md; read at runtime
  by the applier).
- `manifest.toml`: schema v1 (spec.md §4); target game, the
  canonical hashes of every file a fix touches, and the ordered
  fix list with on/off state and a one-line summary each.
- `fixes/`: one markdown writeup + one applier script per fix.
  Each fix has a stable identifier (`fix.ds1.<short-name>`).
- `scripts/apply.py`: the umbrella applier.
- `scripts/darkfix/`: the engine the applier and fix scripts
  share: byte edits, GFF chunk replacement, backup, journal.
  `scripts/` is byte-identical to `../ds2-patch/scripts/`; CI fails
  if they differ, so change both together.

A release zip flattens those last two to the zip root
(`apply.py`, `darkfix/`; spec.md section 4 defines the shape), so
the install steps below run from the unzipped folder itself. The
`../` links in this file point into the full repo; in an unzipped
release they resolve online at
https://github.com/VirInvictus/opends.

## Installing (players)

You need [Python](https://www.python.org/downloads/) 3.11 or newer
(the Windows Store Python or the `py` launcher both work). The patch
never touches anything but the game folder you point it at.

1. Download the `darkfix-ds1-vX.Y.Z.zip` release from the
   [releases page](https://github.com/VirInvictus/opends/releases)
   and unzip it anywhere.
2. Find your game folder (GOG's default is
   `C:\GOG Games\Dark Sun\`).
3. Open a terminal in the unzipped folder and run:

   Windows (cmd/PowerShell):

   ```bat
   py apply.py "C:\GOG Games\Dark Sun"
   ```

   Linux/macOS:

   ```sh
   python3 apply.py "/path/to/GOG Games/Dark Sun"
   ```

4. Launch the game the normal way (the GOG/DOSBox shortcut). No
   launcher changes are needed.

What it does: refuses to run unless every file it touches matches
the canonical GOG 1.10 hash, backs up originals to `darkfix-backup/`
inside the game folder, applies the enabled fixes, and writes
`darkfix-applied.json` recording what was done.

To revert: `py apply.py "C:\GOG Games\Dark Sun" --unapply` restores
the originals from the backups. To re-check a patched install:
`--verify`; to see what is applied: `--status`, which marks those fixes
as `applied`.

To choose fixes yourself, name them (repeat a flag for more than
one; `--status` lists them, with what each one does). `--dry-run` runs
every check and lists what would be patched without writing anything:

```sh
python3 apply.py "/path/to/Dark Sun" --enable fix.ds1.tracking --dry-run
python3 apply.py "/path/to/Dark Sun" --disable fix.ds1.script-repairs
```

To move to a newer release, or to a different set of fixes, add
`--reapply`. From the new release's folder:

```sh
python3 apply.py "/path/to/Dark Sun" --reapply
```

It checks everything first, then puts the originals back and applies
the new set. If a check fails, your game stays as it was. The new set is
the release's default plus the `--enable` and `--disable` you give, so
repeat the flags for fixes you had turned on; the output names any that
drop out, or that the new release no longer has. Without `--reapply` the applier refuses to layer one set over
another.

Filename case does not matter: `gpldata.gff` copied from a CD works
as well as `GPLDATA.GFF`. If a folder holds both spellings, the
applier refuses until one is moved away.

The applier never reads or writes outside the game folder. If the folder
or its `darkfix-backup/` contains a link that leads elsewhere, it says so
and stops. It also stops if `darkfix-backup/` already has a copy of a file
it is about to patch and no record of it: move that copy away first.

If the applier refuses with a hash mismatch, the folder is not the
GOG 1.10 build this patch targets (wrong engine version, already
patched, or damaged install). Nothing was changed. GOG 1.10 is
the only supported base by policy: other pressings and variants
are refused rather than patched blindly (see
[`../docs/reference/install-variants.md`](../docs/reference/install-variants.md)
section 7); `verify-install.py --summary` from the toolkit tells
you which files disagree and why.

If an apply was interrupted partway (power loss, Ctrl-C during the
write phase), the next run refuses with a pending-journal message
instead of touching anything, and `apply.py --unapply` restores
every file the interrupted run reached from `darkfix-backup/`
(files it never reached need no restore).

Platform proof: the full apply/status/unapply cycle is exercised on
every change by `--selftest`, and was proven 2026-09-06 under
Wine 11.0 with Windows Python 3.12.10 against a scratch copy of the
real install (applied, journaled, unapplied byte-identically). The
applier needs nothing but Python. (0.2.0-beta.2 to beta.9 also needed
our `gff-cat` tool and stopped without it; use a newer release.)

## Testing

```sh
python3 scripts/apply.py --selftest
```

Exercises the full apply/verify/unapply cycle in temp dirs: a
synthetic byte edit, the refusal paths (tampered target, wrong
site fingerprint, overlapping fixes, negative offsets, another
release already applied), recovery from interrupted applies and
restores, fix selection, upgrades with `--reapply`, malformed or
missing fix scripts, filename case, unreadable GFF files, and,
when `.games/ds1/` is present, a no-op fix round-tripping a copy of
the real `DSUN.EXE` plus the shipped fix set applied to copies of
every file the manifest touches (the patched `GPLDATA.GFF` hash is
pinned). `DARKFIX_GAMES_DIR` names another folder that holds `ds1/`.
Never touches the canonical install.

## Authoring a new fix

See [`../docs/reference/patch-workflow.md`](../docs/reference/patch-workflow.md)
and the cookbook skeleton
[`../docs/cookbook/author-first-darkfix.md`](../docs/cookbook/author-first-darkfix.md).
Authoring-time full-install hash check: `--check-all` (uses
`docs/source-hashes/ds1-gog-1.10.toml`; a distributed zip does not
ship docs/, so players never need it).
A fix script is a small Python file next to its writeup. It declares
`ID`, `TARGET`, `SOURCE_SHA256`, and its edits as `REPAIRS` (inside a
GPL or MAS script, also longer than the original) or `EDITS` (same
length, by file offset). The applier reads them and makes the edits. The
contract and a skeleton are in
[`../docs/reference/fix-format.md`](../docs/reference/fix-format.md);
[`fixes/001-deadtriggers.py`](fixes/001-deadtriggers.py) is a live
example. Then add the fix to `manifest.toml` under `[[fixes]]`.
