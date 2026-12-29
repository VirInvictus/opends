# darkfix for Dark Sun: Shattered Lands

Bugfix patch for *Dark Sun: Shattered Lands* (1993). Targets the
GOG release (engine version 1.10).

Part of the [OpenDS](../README.md) community toolkit. The patch
ships as `darkfix-ds1` releases; the rest of OpenDS provides the
tools used to author them.

Status: v0.1.1 ships `fix.ds1.deadtriggers` (the Darkhold
dead-trigger family: enemies in the endgame that refuse to engage
and look text that stops working). v0.1.2 adds
`fix.ds1.script-repairs` (the Lava Rifts hermit/ranger loop, the
Linara conversation dead-end, and an edit that skips the wait
between final-battle stages), shipped disabled for one day under the old
one-enabled-fix-per-file rule, then enabled by default when spec 5
was amended to compose disjoint same-file fixes (v0.1.3;
[`fixes/002-script-repairs.md`](fixes/002-script-repairs.md)).
The distribution format and applier were proven in `v0.0.1`.
v0.1.4 shipped the community-cycle release; v0.2.0-beta.1 added
six script repairs adopted from Calvin Rodo's yuan-ti
(`GplRepairs.cs`, MIT) through the static adoption gate, shipped
disabled and explicitly untested at runtime (runtime QA, issue
#18, gates the 0.2.0 final); beta.2 migrated the two shipped
GPLDATA.GFF fixes to chunk-relative addressing, byte-identical
output; beta.3 added `fix.ds1.legcrusher-gone` (dialog guards
playing Calvin's replacement lines once the Legcrusher is dead)
and `fix.ds1.trustee-rounds` (the slave-pens Trustee stall,
verified from the Obsidian relay); beta.4 added two own-authored
detour fixes (`fix.ds1.slave-follow`, `fix.ds1.alhena-campfire`);
beta.5 corrected the bytes of `fix.ds1.tracking`; beta.6 hardened the applier (recovery, upgrades,
lowercase installs), added `--enable`, `--disable` and `--dry-run`,
and stopped touching `DSUN.EXE`. Beta.7 turns
the final-battle edit into its own option, `fix.ds1.stage-gate`, off
by default. Beta.8 withdraws two beta fixes after Arkana Mechanika's
2026-12-27 script cross-check (re-verified by us): `fix.ds1.trustee-rounds`
repaired a stall the original cannot hit (GPL 8's rounds switch ends
in an `orelse` default covering states 1/5/negatives with corner
(111,87)), and `fix.ds1.slave-follow` appended to a MAS 9 block that
is unreachable dead code. Eight more fixes shipped disabled pending the
runtime QA run; the withdrawn fixes' files stay in `fixes/` as
corrected trace records. Beta.9 upgrades a patched game in one step
(`--reapply`), describes each fix in `--status`, and adds
`fix.ds1.mindhome-reask`, off by default like the other untested fixes.
See [`../roadmap.md`](../roadmap.md) and `fixes/`
for per-fix writeups.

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
`--verify`; to see what is applied: `--status`.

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
drop out. Without `--reapply` the applier refuses to layer one set over
another.

Filename case does not matter: `gpldata.gff` copied from a CD works
as well as `GPLDATA.GFF`. If a folder holds both spellings, the
applier refuses until one is moved away.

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
applier is pure stdlib; no dependencies to install.

## Testing

```sh
python3 scripts/apply.py --selftest
```

Exercises the full apply/verify/unapply cycle in temp dirs: a
synthetic byte edit, the refusal paths (tampered target, wrong
site fingerprint, overlapping fixes, negative offsets, another
release already applied), recovery from interrupted applies and
restores, fix selection, upgrades with `--reapply`, malformed or
missing fix scripts, filename case, a failing `gff-cat`, and,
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
