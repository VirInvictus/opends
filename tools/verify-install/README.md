# verify-install

Check a Dark Sun install against the canonical pristine-source
hash manifest. Reports matched, mismatched, missing, and extra
files. Used to confirm a player install is GOG 1.10 (and
unmodified) before applying a darkfix patch, and to capture the
canonical hash baseline from a fresh innoextract of the GOG
installer.

- **Language**: Python (stdlib only).
- **Requires**: Python 3.11+ (for `tomllib`).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

## Usage

### Verify (default mode)

```sh
# With no --path, it uses the first of these that exists, and says
# which: C:\GOG Games\Dark Sun on Windows, the same folder in the Wine
# prefix ($WINEPREFIX, or ~/.wine), then this repository's .games/ds1.
# (For ds2 the folder is "Dark Sun 2".)
python3 verify-install.py --game ds1

# Verify a custom path.
python3 verify-install.py --game ds2 --path /some/install

# List the extras and the runtime_state files that were skipped.
python3 verify-install.py --game ds1 --show-extras --show-skipped

# Emit the report as JSON on stdout (CI checks, repro harness,
# downstream tooling). Lists are sorted for stable diffs. With
# --repair or --rollback it describes the install afterwards, and
# the progress messages go to stderr.
python3 verify-install.py --game ds1 --json
```

### Repair (restore canonical bytes from the GOG installer)

```sh
# Dry-run: list files that would be restored without writing.
python3 verify-install.py --game ds1 \
    --repair ~/Downloads/setup_dark_sun_shattered_lands_1.1_cs_28043.exe \
    --dry-run

# Live: restore every mismatched / missing file from the
# installer. The pre-repair contents are backed up to
# <install>/__verify-install-backup/<path> so the change is
# reversible.
python3 verify-install.py --game ds1 \
    --repair ~/Downloads/setup_dark_sun_shattered_lands_1.1_cs_28043.exe
```

Repair shells to `innoextract -e -d <tmp> <installer>` to stage
the canonical bytes in a temp dir, checks each requested file
against the manifest, backs up yours and puts the new one in its
place. A file that the installer has in another build is named and
left alone. Requires `innoextract`
on `PATH` (Fedora: `dnf install innoextract`).

A repair never overwrites an existing pre-repair backup: if
`__verify-install-backup/<path>` already exists (a previous
repair), the run refuses with an error instead of destroying the
only copy of the original bytes. `--rollback` first, or move the
backup aside deliberately. The backup folder may not be or contain a link:
repair and rollback refuse one, so nothing is read or written elsewhere.

Files and folders that were missing are noted in
`__verify-install-backup/.created-by-repair.json`, so that a rollback
can remove them.

After a live repair the install is verified again, and the exit
code reports that second result.

`--selftest` checks repair, rollback, JSON output, exit codes, paths and
filename case on synthetic files, without touching an install.

### Rollback (undo a repair)

```sh
# Restore every file in the backup dir and remove it. Pair with
# --dry-run first to preview what comes back.
python3 verify-install.py --game ds1 --rollback
```

`--rollback` is the inverse of `--repair`: it restores the
pre-repair copies from `<install>/__verify-install-backup/`, removes
the files and folders that the repair added, and then deletes the
backup dir. An added file that has changed since is kept and named, and
the exit code is 1. If a file cannot be written, the backups stay and
the rollback can be run again. It exits 0 when the restore succeeds,
even though the restored bytes are the ones the repair replaced. It
cannot be combined with `--repair`.

### Summary (one-line status)

```sh
python3 verify-install.py --game ds1 --summary
# Your Dark Sun: Shattered Lands install matches the canonical GOG hash manifest. ...
#   (57 files matched, no mismatches, no missing files.)
```

`--summary` prints a short plain-English status instead of the
full table: for the common "is my install OK?" check, including
a next-step pointer when it is not. With `--repair` or `--rollback` it
describes the install afterwards.

### Capture (regenerate the canonical manifest)

```sh
python3 verify-install.py --game ds1 --capture \
    --path ../../.games/ds1 \
    --captured-from "innoextract of game-dark.sun.shattered.lands-(28043-gog).rar" \
    --ignore '__redist/**' --ignore '__support/**' \
    --ignore 'app/**' --ignore 'commonappdata/**' \
    --ignore 'tmp/**' --ignore 'DOSBOX/**' \
    -o ../../docs/source-hashes/ds1-gog-1.10.toml
```

`--source` and `--engine-version` set the labels in the file (defaults:
`GOG` and `1.10`). `--ignore` ignores case. To check an install against a manifest of your own,
pass it with `--manifest <file>`.

The `[runtime_state]` block in the emitted file is a stub.
Hand-edit it to list the patterns covering files that exist in
a deployed install but are user-mutable (saves, configs, GOG
client state, DOSBox tuning).

## Exit codes

| Code | Meaning                                                  |
|------|----------------------------------------------------------|
| 0    | Install matches the manifest (after `--repair`, if given), or `--rollback` succeeded. |
| 1    | Mismatched or missing files remain, including after `--repair --dry-run`; or a repair or rollback did not finish, or kept a changed file. |
| 2    | Configuration error (manifest not found, path bad, file unreadable, two files differing only by case, a manifest path that leads out of the install), or a backup is in the way. |

Filenames match in any case, so `gpldata.gff` satisfies a
`GPLDATA.GFF` entry and is repaired in place under its own name.
A folder holding both spellings is refused.

## Manifest format (schema 1)

See `docs/source-hashes/<game>-gog-1.10.toml`. Three sections:

- `[meta]`: game, source, engine version, schema version.
- `[files]`: relative-path → SHA256 mapping. Verifier requires
  exact match unless overridden by `[runtime_state]`.
- `[runtime_state].patterns`: glob patterns, matched ignoring case, for
  files the verifier expects in a deployed install but whose
  contents are user-mutable. **A `[runtime_state]` pattern
  overrides a matching `[files]` entry**: an entry present in
  both is treated as runtime_state. This lets the manifest
  preserve the pristine hash of files like `SOUND.CFG` or
  `DARKRUN.GFF` while still skipping them in verify (the GOG
  installer or DOSBox writes to them post-install).

Files present in the install but in neither `[files]` nor
`[runtime_state]` are reported as **extras**. Extras are
informational and do not fail verification; pass `--show-extras`
to list them.
