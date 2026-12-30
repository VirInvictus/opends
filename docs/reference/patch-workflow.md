# Patch Workflow

The end-to-end process for authoring one fix, from "this bug
exists" to "this bug is gone in the shipped patch."

This is the doc to read before sitting down to fix a specific
bug. Skim once. Refer back as needed.

## 0. Prerequisites

- Fedora dev environment set up: see
  [`build-environment.md`](build-environment.md).
- Both games extracted to `.games/ds1/` and `.games/ds2/`.
- DOSBox-Staging configured to run them.
- A clean save before the bug-trigger point (build a save library
  per game; reuse across fixes).

## 1. Confirm the bug

Don't fix what you can't reproduce.

1. Run the game in DOSBox-Staging on a clean install.
2. Take the save state to the bug-trigger point.
3. Trigger the bug. Capture screen + audio if relevant
   (DOSBox `capture` keybind, or `obs-studio`).
4. Note exact party composition, inventory state, and recent
   actions. Some bugs only fire under specific preconditions.
5. Save the captured material to `scratch/<bug-id>/repro/`
   (`scratch/` is gitignored).

If you can't reproduce reliably, stop here. Document what you
saw in [`known-bugs.md`](known-bugs.md) as "not yet reproducible"
and move on.

## 2. Classify the surface

Quickly decide: GPL data fix or DSUN.EXE binary fix?

Heuristics:

- Quest-progression bug, dialog bug, flag bug, item-give bug,
  trigger-fires-twice bug → **GPL**, almost certainly.
- Combat AI bug, rendering bug, input bug, save/load corruption,
  audio glitch → **DSUN.EXE**, almost certainly.
- Item-state bug (charged weapon vanishing) → could be either;
  start with GPL.

If wrong, you'll know within an hour of investigation. Switch
surfaces and try again.

## 3a. GPL path

Workflow detail in [`gpl-bytecode.md`](gpl-bytecode.md).
Quick version:

1. `gpl-disasm .games/dsN/GPLDATA.GFF --all -o scratch/<bug-id>/`
2. Locate the chunk responsible (search for dialog strings,
   item names, NPC names: they tend to be embedded in or
   adjacent to the relevant chunk).
3. Read the chunk's disassembly in `nvim` or `e`.
4. Find the bug. Often a wrong jump target, missing flag clear,
   or off-by-one.
5. Compute the byte-level edit. Most fixes are 1–3 bytes.

## 3b. Binary path

Workflow detail in [`binary-patching.md`](binary-patching.md).
Quick version:

1. `r2 -A .games/dsN/DSUN.EXE`
2. `/r <symptom-string>` to find the function.
3. Read the function with `pdf` or `VV`.
4. Set a DOSBox-debugger breakpoint, trigger the bug, watch state.
5. Compute the byte-level edit. Most fixes are 1–3 bytes.

## 4. Author the fix

Two artifacts per fix:

### 4.1. Writeup: `dsN-patch/fixes/NNN-<short-id>.md`

```markdown
# fix.dsN.<short-id>

**Bug**: One-line statement of the symptom.

**Repro**: How to make the bug fire on a clean install.

**Cause**: What's wrong, mechanically.

**Fix**: What we change.

**Surface**: GPL / DSUN.EXE

**Verified on**: GOG 1.10 (DS1 / DS2)

**Default**: on / off

## Details

Long-form analysis. Include:

- The disassembly snippet (before / after) for GPL fixes
- The r2 listing (before / after) for binary fixes
- Why this fix is correct (not just "it makes the bug stop")
- Any edge cases the fix doesn't handle
```

### 4.2. Patch script: `dsN-patch/fixes/NNN-<short-id>.py`

Python 3, stdlib-only. One fix per module; idempotent by
construction (the applier's journal and `AlreadyApplied`
bookkeeping mean running twice does not double-apply).

The authoritative skeleton and contract live in
[`fix-format.md`](fix-format.md) (one canonical copy, so it
cannot drift): a fix module declares `ID`, `TARGET`,
`SOURCE_SHA256`, and its edits as `REPAIRS` (inside a GPL or MAS
script) or `EDITS` (same-length edits by file offset). The applier
reads these lists and never runs code of the fix.
`ds1-patch/fixes/001-deadtriggers.py` is a live example; the engine
behind it is `darkfix.patcher` (`ds1-patch/scripts/darkfix/`: byte
edits, GFF chunk replacement, backup, journal) and the umbrella
applier `ds1-patch/scripts/apply.py` (verify, backup, apply,
`--reapply`, `--unapply`).

Script repairs (`REPAIRS`) address bytes inside a chunk and may be longer
than what they replace. The applier then appends the new code after the
end of the chunk and puts a jump at the old place (a detour). How that
works, what `relocate` means and what a repair must prove is in
[`detour-repairs.md`](detour-repairs.md).

Fixes of both kinds can share a file. `EDITS` go in first, by file
offset; repaired chunks are then taken from the result. A module that
calls `apply_gpl_repairs` directly, outside the applier, must not share
its file with a later `EDITS` fix: a chunk that grew moves the bytes
after it.

The applier reads and writes GFF files itself, with a Python port of
`gff-edit`'s reader and replacement policy, so a player needs only
Python. A change to the policy in `gff-edit` must be made in
`darkfix/patcher.py` too.

## 5. Test the fix

Three layers:

### 5.1. Hash test

The hash gate is the applier's selftest: its real-install cycle
applies the shipped fix set to copies of every `[target.files]`
entry, asserts the patched-file hash recorded in the fix writeup
(any EDITS drift fails the run), verifies, and unapplies
byte-identically:

```sh
python3 ds1-patch/scripts/apply.py --selftest
```

(The fix scripts are data for the applier, so they are not run
directly.) The recorded value lives in the fix's writeup under `fixes/`; add it there
when you author the fix.

### 5.2. In-game test

1. Apply the patch to a fresh DOSBox install.
2. Load the bug-trigger save.
3. Run through the trigger. The bug should not fire.
4. Run through any nearby triggers (the same NPC, the same
   region, the same item) to verify nothing else broke.

### 5.3. Playthrough test

Periodically: at minor-version boundaries: do a longer
playthrough with all enabled fixes on. Log anything unusual.
This is the catch-net for "fix A interacts badly with fix B."

## 6. Land the fix

1. Add the writeup and script to `dsN-patch/fixes/`.
2. Update `dsN-patch/manifest.toml` with the new fix entry.
3. Update [`known-bugs.md`](known-bugs.md): mark the bug
   "fixed in vN.M".
4. Commit. Suggested message:
   `dsN: fix.dsN.<short-id>: one-line summary`.

## 7. Ship

When the next minor version is ready:

1. Bump `dsN-patch/VERSION` (the single source of truth;
   `manifest.toml` never carries the version, per spec.md §4).
2. Add the release's entry at the top of
   [`../../patchnotes.md`](../../patchnotes.md).
3. Build the distribution zip:
   `tools/build-release.sh dsN`. The script assembles
   the flattened zip spec.md §4 defines (manifest.toml, VERSION,
   apply.py, darkfix/, fixes/, the player README), gates it
   through the fix-contract checks, a compile pass, and the
   staged applier's `--selftest` (on copies of the real game files
   when `.games/` is there, and with an empty `PATH`, so the zip cannot
   depend on a tool players lack), then writes
   `darkfix-dsN-v<version>.zip` (default output
   `scratch/releases/`, override with `--out`; rebuilding an
   unchanged tree is byte-identical).
4. Tag the release commit (annotated; the message is that
   release's full patchnotes entry, not a summary): extract the
   entry verbatim into a file, then
   `git tag -a darkfix-dsN-vMAJOR.MINOR.PATCH --cleanup=verbatim -F <file> <release-commit>`.
5. Push the tag. The `release zip` workflow builds the zip, creates the
   GitHub release and attaches it. GitHub sometimes drops the event:
   check `gh run list --workflow release.yml`, and if no run appears
   within a few minutes, start it with
   `gh workflow run release.yml -f tag=<tag>`. A version with a
   prerelease part, such as `0.2.0-beta.8`, becomes a GitHub
   prerelease; if a release already exists and is marked the other way
   round, the workflow stops and says how to correct it.

## 8. When stuck

- **Ask in the dsoageofheroes Discord**:
  https://discord.gg/W942xHN72S
- **Re-read** [`upstream-projects.md`](upstream-projects.md) ;
  the answer is often already in libgff or soloscuro-archive's
  source.
- **Sleep on it.** Half of the genuinely-hard bugs in projects
  like this resolve overnight, in the shower, on a walk.
