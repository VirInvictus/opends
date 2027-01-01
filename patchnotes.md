# Patchnotes

Released versions appear here, newest first: one heading per
tagged release or dated batch. A `<tool>-vX.Y.Z` tag's message
is that release's entry here, verbatim (see `docs/reference/versioning.md`).

## atlas v0.3.0 (2027-01-01): Add the DS1 region map

- New page `regions/world-graph.html`: every DS1 region as a card with a small
  map, and its scripted exits as arrows. Solid arrows are always open, dashed
  ones can depend on the story. Cards link to the region maps and back; an arrow
  names the exits and scripts behind it (#174).
- `--games-dir ..` and `--games-dir .` name the game after its folder. With `..`
  the pages were written outside the output folder (#168).
- An output folder that cannot be written gives a clear error (#168).
- The newest build of each tool is used, as in the other Python tools. An old
  release build used to win over a newer debug build (#177).

## opcode-fuzz v0.4.0 (2027-01-01): Probe a snippet in one command

- New command `probe`: takes a few instructions as hex (`--hex`) or as text
  (`--asm`, `--asm-file`), shows what they decode to, and plays the game with
  them as a chunk of your choice. `--decode-only` needs neither the game nor
  DOSBox (#176).
- Paths that start with `-` work, and so does `run .` (#170).
- `run` stages the file that `extract` read. It was always staged as
  `GPLDATA.GFF` (#170).
- A missing tool, a failed tool and a damaged `meta.json` give a clear error and
  exit code 2 (#170).

## exe-patch v0.1.3 (2027-01-01): Write patched programs safely and refuse conflicting options

- The patched file is complete or not there at all. A failed write used to leave
  a cut-off `DSUN.EXE` (#167).
- Options that do nothing in the chosen mode, such as `-o` with `--verify`, are
  refused; they were silently ignored (#167).
- Programs whose name starts with `-` work, and missing files and malformed
  patch scripts give a clear error (#167).

## ovr-map v0.4.4 (2027-01-01): Refuse conflicting modes and test every script

- `--verify`, `--disasm`, `--callgraph`, `--ghidra` and `--ghidra-rename`
  exclude each other, and options without effect are refused. The extra ones
  were silently ignored (#167).
- `--limit 0` shows no instruction; it showed one. Java keywords are refused as
  the name of a Ghidra script (#167).
- `diff-official.py` lists the segments that only one program has. It compared a
  segment with an empty one and called that no difference (#167).
- `gpl-xref.py` finds a match in the last bytes of a segment. The index for both
  games stays the same (#167).
- `propose-exe-symbols.py --anchors` refuses offsets, segments and texts that
  would give a broken catalogue (#167).
- `diff-official.py` and `gpl-xref.py` have a `--selftest`, and CI runs both. The
  scripts share one loader (#167, #177).

## dialog-extract v0.7.4 (2027-01-01): Stop naming master scripts after characters

- Lines of a master script are labelled `MAS chunk N`. They got the label, and
  the speaker, of the GPL chunk with the same number (#168).
- Chunks with negative numbers are read correctly (#168).
- A missing or malformed `--speakers` file is an error, and so is an output that
  cannot be written (#168).

## audio-extract v0.1.4 (2027-01-01): Check old-format sound headers and keep every chunk

- Sounds with the older extended header are refused if their rate or channel
  count is impossible; they gave WAV files with 256 channels (#169).
- Two chunk lists of the same kind are both read, and two chunks with the same
  number get a file each (#169).
- Files without sound no longer leave an empty folder (#169).
- `audio-cue-sweep.py` reads chunks with negative numbers correctly (#168).
- Files that cannot be read or written give a clear error (#169).

## xmi2mid v0.1.3 (2027-01-01): Name files from the current folder correctly

- `theme.xmi` from the current folder next to `sub/theme.xmi` is named after its
  folder. It became `theme-.mid` (#169).
- Files that cannot be read or written give a clear error (#169).

## repro v0.5.3 (2027-01-01): Fail when DOSBox fails

- A run fails if DOSBox ends with an error code. Without a minimum runtime in the
  fixture, that was a pass (#170).
- Messages from ffmpeg are kept in `ffmpeg.log`. Many of them could stop the
  recording (#170).
- A fixture may not put files outside drive C:, and malformed fixtures give a
  clear error (#170).
- `--reset-session` works without DOSBox and the game. `--diff` refuses `--play`
  and `--session`, and two runs in one second no longer share a folder (#170).

## save-inspect v0.9.12 (2027-01-01): Keep raw edits and duplicate chunks

- `save-edit` uses an edited `raw_hex` of `SAVE`, `ETAB`, `SPST`, `CACT`, `PREF`
  and `GREQ` chunks. It silently kept the old bytes (#171).
- Two chunks with the same kind and number keep their own bytes. The second took
  the place of the first when the file was written (#171).
- `list-items` shows an item that is cut off, and `find-empty-slots` no longer
  offers it as an empty slot (#171).
- Malformed JSON and files that cannot be read or written give a clear error
  (#171).
- `ds1-party-edit.py restore` restores both files or none, and a failed backup
  leaves nothing behind (#171).

## image-extract v0.8.0 (2027-01-01): Refuse oversized PNGs and report failed writes

- `image-pack` refuses a PNG over 512x255, or an empty one, by its header. A
  small file could make it ask for 4 GiB first (#164).
- A full disk is an error. The last block of a PNG could get lost with exit
  code 0. With `--all` and `--frames-all`, a file that cannot be written now
  ends the run; it was only a warning (#164).
- `--frames-all` decodes before it deletes the old frames. A chunk without a
  single good frame is an error and the old frames stay (#164).
- `--kind` can be lowercase (#164).
- `--gif` replaces an old GIF only when the new one is complete (#173).
- Library: new `write_pixels`, which writes every PNG of our tools (#177).

## region-render v0.13.0 (2027-01-01): Report failed writes and check the output first

- A full disk is an error. The last block of a PNG could get lost with exit
  code 0 (#164).
- `--gif` with a folder as `-o` stops before it renders anything, and an old
  GIF is replaced only when the new one is complete (#164, #173).
- The kind in `--palette FILE:KIND:ID` can be lowercase (#164).
- Library: `write_png_frame` is gone and `overlay::draw_text` is private;
  nothing used them (#178). `RegionError::Png` holds an `ImageError`, and
  `RegionError::Io` is gone.

## font-extract v0.2.0 (2027-01-01): Check the manifest before reading glyphs

- `font-pack` checks the glyph codes and widths in `manifest.json`, and that the
  GFF has the font, before it reads 256 pictures (#173).
- Library: `translit::decode_to_display` is gone; nothing used it (#178).

## ovr-carve v0.1.5 (2027-01-01): Never overwrite the input program

- `-o` may not name the input, not even with `--force` or through a link: the
  result does not run as a game (#166).
- An existing output is refused before the slow part starts, and a link that
  leads nowhere counts as one (#166).
- With `--force`, the old output is replaced only when the new one is
  complete (#166).

## opends v0.2.1 (2027-01-01): Refuse folders with a clear message

- `opends inspect` on a folder says so. A folder called `DARKRUN.GFF` was passed
  on as a saved game (#166).

## gpl-text v0.4.0 (2027-01-01): Translate object and spell names

- New: `gpl-text names-export` and `names-import`. They put the names of
  creatures and objects (`SEGOBJEX.GFF`, `OBJEX.GFF`) and of the DS2 spells
  (`RESOURCE.GFF`) in a JSON table and write the translations back, all or
  none. Names of the wrong length, and tables from another version of the
  game, are refused (#175). The idea is from TimQuester's DarkSunTools.
- `--allow-shorter` refuses the last instruction of a script. Its jump led
  past the end, which `gpl-asm` rejects. No shipped string is affected (#165).

New names have not been tried in the running game yet.

## gpl-asm v0.12.0 (2027-01-01): Refuse malformed script text

These mistakes were assembled into something else without a word. Each is an
error now (#165):

- a comma after the last parameter, and a third part after a COMPLEX's depth;
- a second `%search-tail` for one instruction;
- a label with no instruction after it;
- a name number, object number or element count that does not fit;
- a menu item with parameters missing;
- an instruction that `gpl-disasm` marked `; best-effort`;
- an object that the listing only shows as `?` (the JSON form has it).

Other changes:

- Two labels can stand before one instruction. The first one got lost.
- A branch to a negative offset is reported as such, not as a huge number.
- An input file next to `--all-from`, and `--no-validate` next to `--patch`,
  are refused. They had no effect.
- A closed pipe (`| head`) no longer ends in a panic message.
- Library: `can_edit_opcode` and `ParseError::MissingMnemonic` are gone; nothing
  used them (#178). `BranchTargetOutOfBounds` has a signed `target`.

## gpl-disasm v0.12.2 (2027-01-01): Escape backslashes and flag cut-off scripts

- A backslash in a string is written as `\\`. Before, `gpl-asm` refused such a
  listing or read it as a different text. No shipped string has one (#165).
- A script that ends inside a variable or a menu is marked `; best-effort` and
  not aligned. It looked complete and was assembled to different bytes (#165).
- Options that had no effect are refused: a chunk or second output next to
  `--global-cfg`, and two of `--entries`, `--cfg` and `--json` for one
  chunk (#165).
- A single output file is replaced only when the new one is complete (#173).
- `dead-trigger-sweep.py` reads 32-bit numbers, reports an entry below zero as
  dead, and lists the handlers that are computed at run time. The results for
  both games are the same. `global-state-sweep.py` skips a variable without an
  id (#171).

## gff-edit v0.9.0 (2027-01-01): Repack negative chunk ids and write extracts safely

- `gff-cat pack-text` takes back every file that `dump-text` writes, also those
  of chunks with a negative id, such as `TEXT--1.txt`. It skips folders whose
  name ends in `.txt` (#166).
- `gff-cat extract -o` replaces the file only when the new one is complete (#173).
- `-o /dev/stdout` with the output sent to a file writes into that file. It used
  to put a new file in its place (#166). All our Rust tools share this code.
- `extract-catalogue.py` accepts a file name that starts with a dash, steps over
  calls that are computed at run time, and names a game file it cannot
  read (#171).
- `format-coverage.py` reads four bytes of a file that is no GFF, not all of a
  CD image (#173).
- Library: `FourCC::as_u32_le` is gone; nothing used it (#178).

## darkfix-ds1 v0.2.0-beta.11 (2027-01-01): Keep every write inside the game folder

The fixes patch exactly the same bytes as in beta.10. What changed is the
program that applies them:

- It never reads or writes outside the game folder. A link in the game
  folder or in `darkfix-backup/` that leads elsewhere stops it, and so does
  a path like `../file` in a damaged record (#160).
- `--status` marks the fixes that are applied now, names the release they
  came from, and refuses a folder that does not exist. It used to call a
  mistyped path "not applied" (#172).
- `--reapply` names fixes that the new release no longer has (#172).
- `--verify` from a newer release no longer fails just because that release
  patches differently. It checks the files by their recorded hashes (#161).
- A copy in `darkfix-backup/` that no record explains stops an apply before
  anything is written, and `--dry-run` reports it too. Before, it left the
  game in an interrupted state (#160).
- A damaged `darkfix-applied.json`, a broken fix script or a full disk gives
  a message that says what to do, not a Python error (#160).
- `--check-all` can be combined with `--reapply` and works on a patched
  game (#161).

Coming from an older release, add `--reapply`:
`python3 apply.py "/path/to/Dark Sun" --reapply`.

## darkfix-ds2 v0.3.1 (2027-01-01): Keep every write inside the game folder

The fix patches exactly the same bytes as in 0.3.0. The program that applies
it is the one of darkfix-ds1 0.2.0-beta.11:

- It never reads or writes outside the game folder, also not through a link
  in `darkfix-backup/` (#160).
- `--status` marks what is applied now and refuses a folder that does not
  exist (#172). `--reapply` names fixes that a new release no longer has.
- `--verify` from a newer release checks the files by their recorded hashes
  and no longer fails because that release patches differently (#161).
- An unexplained copy in `darkfix-backup/`, a damaged
  `darkfix-applied.json`, a broken fix script or a full disk stops it with a
  message that says what to do (#160).

Coming from an older release, add `--reapply`:
`python3 apply.py "/path/to/Dark Sun 2" --reapply`.

## verify-install v0.5.1 (2027-01-01): Keep backups inside the game folder

- `--repair` and `--rollback` refuse links inside `__verify-install-backup/`.
  A linked folder there could send backups outside the game folder, or bring
  in files from outside (#162).
- A repair no longer writes through a broken link, which created a file under
  the link's target name. It names the link and stops (#162).
- Save and settings files are recognised whatever their case. A lowercase
  `charsave.gff` was listed as an extra (#162).
- `--summary` with `--repair` or `--rollback` describes the game afterwards.
  It used to say "run with --repair" just before repairing (#172).
- `--capture` writes valid TOML for names with quotes or backslashes, and
  replaces the output file only when it is complete (#162).
- Installer names can start with a dash, and an unreadable file gives a
  message with exit code 2, not a Python error (#162).

## Release tooling (2027-01-01): Check every fix before a release

- The applier's selftest loads every fix of its own patch, those that are off
  by default too. CI and `just gate` used to miss a broken one until its zip
  was built (#163).
- The release workflow handles a pushed tag and a manual run for it one after
  the other, and names the exact zip it uploads (#163).
- `publish-release.sh` stops before it creates a release if the zip is
  missing or GitHub cannot be reached, and replaces an older zip hash in the
  notes. `build-release.sh` never leaves half a zip (#163).
- The fix scripts hold data only: the `apply()` functions that nothing called
  are gone, and so are their helpers in `darkfix.patcher` (#178).

## font-extract v0.1.3 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## gff-edit v0.8.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## gpl-asm v0.11.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## gpl-disasm v0.12.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## gpl-text v0.3.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## image-extract v0.7.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## ovr-carve v0.1.4 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## region-render v0.12.1 (2026-12-30): Refresh the thiserror dependency

- Rebuild with `thiserror` and `thiserror-impl` 2.0.27 (previously 2.0.21), a patch-level error-derive update. No tool interface or game-format changes.
- Registry checksums and the locked workspace test suite verified. Dependabot PR #179's title names 2.0.24; the merged lockfile resolves 2.0.27.

Thanks to Dependabot for the dependency update.

## Documentation (2026-12-30): opcode-fuzz does not drive the debugger

- `spec.md`, `AGENTS.md` and `docs/reference/re-tooling.md` said that
  `opcode-fuzz` controls the DOSBox debugger. It never did: it starts the
  game through `repro` and compares the world state before and after.
  Today's documentation audit missed this.

## opcode-fuzz v0.3.3 (2026-12-30): Correct the help texts

- `boot-chunks --help` no longer claims that the engine must start the
  listed chunks itself. They are the chunks no other script calls: the
  engine or a trigger starts them, and nothing promises that they run at
  boot.
- `run --help` no longer says that input automation is still to come. It
  now says what a run can show: script variables are not in the compared
  file, so a test chunk has to change something in the world.

Only the texts changed. The commands and their JSON output work as before.

## Documentation audit (2026-12-30): What we had wrong, and what is right

We checked our documentation against the game files, our tools and our own
later findings. Some of it was wrong, in places for months. If you have
used our documents as a source, please check this list. "Since" is the day
we first published the statement.

The full text of every change:
https://github.com/VirInvictus/opends/compare/f691652...documentation-audit-2026-12-30

### Wrong facts about the games

- **`CMAT` chunks (DS1)** are full-screen still images, each with its own
  `CPAL` palette. `dsun-exe-re.md` called them a colour remap table and
  built a theory of "two palette families" on that. Since 2026-05-16;
  `file-formats.md` has been right since 2026-10-06.
- **Save files are not compressed.** `dsun-exe-survey.md` said an error
  text in the program proved they were. Since 2026-08-28.
- **`GPLX` is the object field map**: it says where each field that a
  script reads is stored. `gpl-bytecode.md` called it an index from names
  to ids. Since 2026-05-03.
- **The games were built with Borland C++.** Several pages said Watcom.
  Those names come from the later Dark Sun Online client, so do not
  expect its machine code to match the games byte for byte. Since
  2026-05-14.
- **DS2's `load_resource` is at file offset `0x2e69b`.** The survey still
  gave `0x692b`. Since 2026-08-28.
- **`SAVE/7` differs between the games.** It is the visible-object array in
  DS2 and the item pool in DS1, where the visible objects are in `SAVE/8`.
  `capture-sessions.md` gave the DS2 meaning for both. Since 2026-09-06.
- **DS2 item 746 is an Arrow**, not an "Iron Sword". The name was an
  invented example in `bootstrap-items.md` that read like a fact. Since
  2026-05-18.
- **Uncompressed strings (type 0x02)**: `CREDITS.md` and
  `upstream-projects.md` still described the bit rotation that `gpl-vm.md`
  corrected on 2026-12-19. The engine shifts, and no shipped script uses
  this type.
- **DS1's animated cutscene frames (`BMA`) are decoded.**
  `presentation-formats.md` called them undecoded; `cinematics-ds1.md` has
  had the format since 2026-09-19.
- **SSI's 1.02 fix list.** Its README for version 1.1 titles the list
  "VERSION 1.02 GAME FIXES". We wrote that the README names only 1.0 and
  1.01, and a test guide called the 1.02 label a mistake. Both were wrong.
  No separate 1.02 patch has been found. Earlier today this audit itself
  relabeled the list "1.1"; that is undone.

### Wrong statements about our work and others'

- We called darkfix the first community patch for either game. daaki85's
  Obsidian Edition also patches DS1, and we no longer make the claim.
- `research.md` counted seven failed engine projects and left out newer
  ones, such as yuan-ti and darksun-recompiled.
- `known-bugs.md` said none of Calvin Rodo's script findings were adopted.
  Rows 1 to 7 are in darkfix-ds1, off by default until they are tested in
  the game; row 8 is disproven.
- `CREDITS.md` counted eight community fixes in darkfix-ds1. There are
  seven: the Trustee fix was withdrawn in beta.8. A broken table there also
  hid three credit rows, which show again.
- `detour-repairs.md` listed shipped and withdrawn fixes as future work.
- Two pages said the DS2 mines elevator needs only a script fix. The cause
  is still open, and it may be in the program itself.

### Instructions that did not work

- darkfix-ds1 beta.2 to beta.9 needed our `gff-cat` tool, and the player
  guide said Python was enough. Beta.10 needs only Python.
- The `gpl-disasm` command in two guides stopped with an error. It needs
  `--all -o <folder>`, or `--kind` and `--id`.
- The `opcode-fuzz` guide named a `gpl-asm validate` command that does not
  exist (it is `--validate-only`), and promised that a swapped script runs
  at boot. Nothing guarantees that. Its candidate counts are now 144 (DS1)
  and 206 (DS2), not 129 and 196.
- The DS1 test packet asked for a halfling in the party. DS1's character
  creation does not offer the race.
- `binary-patching.md` recommended a pwntools command that cannot handle
  16-bit code.

### New, moved and removed

- **New**: `docs/cookbook/patch-gpl-bytecode.md`, a walkthrough for
  changing one number in a game script.
- **Moved**: sections 3.7 to 3.11 of `known-bugs.md`, on how the original
  engine misbehaves, are now `docs/reference/engine-findings.md`. The text
  and numbers are the same.
- **Added**: the packages a developer needs, how betas are numbered, and
  options missing from the `opcode-fuzz`, `repro` and `verify-install`
  guides.
- **Updated**: `dialog-extract` finds 46,053 strings, 32 of them
  unresolved. Its README still showed 45,417, from version 0.2.0.
- **Removed**: finished roadmap items and old release history. Both remain
  in git.
- **Rules**: `spec.md` now says that options, and beta fixes waiting for a
  test in the game, ship off by default. That was already the practice.
  `opcode-fuzz` recipes will be plain `.asm` files, not JSON.

### What we did not check

- Nothing here was tested in the running games. The corrections come from
  the game files, the program code and our tools.
- Dated reports in `docs/reports/` and older entries in these notes keep
  their original text, mistakes included. Trust `docs/reference/` where
  they differ.
- `opcode-fuzz boot-chunks --help` still claims that the engine must start
  the listed scripts itself. We will correct it in the tool's next release.

Found another mistake? Please open an issue:
https://github.com/VirInvictus/opends/issues

## darkfix-ds1 v0.2.0-beta.10 (2026-12-30): Works with only Python

- **If beta.2 to beta.9 stopped with "gff-cat not found on PATH", use this
  release.** Those versions needed one of our developer tools, which was
  not in the zip and not mentioned. The patch now needs only Python 3.11
  or newer, as its README said.
- Coming from an older release, add `--reapply`:
  `python3 apply.py "/path/to/Dark Sun" --reapply`.
- `--verify` checks every repaired script, also without that tool.
- The release build now tests each zip the way a player runs it, with no
  other programs available, so this cannot ship again.

The fixes patch exactly the same bytes as in beta.9. darkfix-ds2 0.3.0 was
not affected and needs no new release.

## Documentation (2026-12-29): Correct setup, QA and tool guides

- The developer setup starts the games through the test harness, which
  never writes to your install. The old commands pointed at missing files
  and would have let the game change it (#124).
- The QA guide and packet match darkfix-ds1 0.2.0-beta.9 and darkfix-ds2
  0.3.0, with the commands to bring the test installs up to date (#132).
- The `opends` walkthrough works from a fresh checkout (#128).
- Corrected READMEs for image-extract, gpl-asm, gff-edit, xmi2mid,
  audio-extract, save-inspect and dialog-extract: current features,
  options that exist, and a library example that compiles (#150, #152).
- Corrected `AGENTS.md`, the roadmap and five reference pages (#151). The
  old tool inventory left the roadmap; its findings are linked from the
  mines elevator phase and the campaign ledger (#129).
- No em-dashes are left in these notes (#152).

## darkfix-ds1 v0.2.0-beta.9 (2026-12-29): Upgrade in one step

- `--reapply` moves a patched game to this release, or to another set of
  fixes, in one step:
  `python3 apply.py "/path/to/Dark Sun" --reapply`. It works from every
  older release. If any check fails, your game stays as it was (#154).
- `--status` says in one line what each fix does (#154).
- New, off by default and not yet tested in the game:
  `fix.ds1.mindhome-reask`. After a peace deal with the spiders, the Rebel
  Mindhome no longer starts its quest over. Turn it on with
  `--enable fix.ds1.mindhome-reask` (#21).
- `--verify` no longer crashes when a fix script is missing (#137).
- For fix authors: a fix only declares its edits; the unused `apply`
  function is optional (#118). The release build uses the applier's own
  checks, also on disabled fixes, and tests against the real game files
  when it can (#126, #137).

The fixes from beta.8 patch exactly the same bytes as before.

## darkfix-ds2 v0.3.0 (2026-12-29): Upgrade in one step

- `--reapply` moves a patched game to this release in one step:
  `python3 apply.py "/path/to/Dark Sun 2" --reapply`. It works from every
  older release. If any check fails, your game stays as it was (#154).
- `--status` says in one line what each fix does (#154).
- `--verify` no longer crashes when a fix script is missing (#137).

The patched game file is the same as with 0.2.0.

## Patch release tooling and documentation (2026-12-29)

- The release workflow publishes beta versions of darkfix as GitHub
  prereleases, and stops when an existing release is marked the other way
  round (#125).
- The security guide says which zips can be rebuilt byte for byte:
  darkfix-ds1 from 0.2.0-beta.8 and darkfix-ds2 from 0.3.0. Older zips
  contain Python cache files or, for darkfix-ds1 0.1.0, a later fix, and
  stay as published. A download can still be checked against the hash in
  its release notes (#127).
- The spec and the fix format page describe the zip and the fix scripts
  as they are now (#117).

## verify-install v0.5.0 (2026-12-29): Check files before copying and undo repairs fully

- `--repair` checks each file from the installer before it touches
  yours. With the installer of another version, that version's files used
  to be copied into the install (#114).
- `--rollback` also removes the files and folders that a repair added. An
  added file that you have changed since is kept and named, and the exit
  code is then 1. Backups from older versions still work (#115).
- With `--json`, stdout is only JSON, and after `--repair` or
  `--rollback` it describes the install as it is then (#113).
- A repair or rollback that fails part way leaves each file either old or
  new, never cut off, and a rollback can be run again (#145).
- Paths in a manifest that lead out of the install are refused, also
  through a link (#145).

## save-inspect v0.9.11 (2026-12-29): Handle short records and keep unknown data

- `roundtrip` and `save-edit` keep chunks of an unknown kind that are
  longer than 128 bytes, and long data after `PSIN` and `PSST`. They used
  to stop with an error (#141).
- `edit-pc` and `find-empty-slots` handle a `CHAR` record that is too
  short; they used to crash (#141).
- `PSIN` and `PSST` values outside 0 to 255 are refused. 256 used to be
  written as 0 (#141).
- `ds1-party-edit.py` refuses the same file for `--darkrun` and
  `--save01` before it makes a backup (#141).

## audio-extract v0.1.3 (2026-12-29): Report bad files and print clean JSON

- A file that is not a GFF, or is cut off, is reported and the other
  files are still extracted. It used to end the run with a crash (#138).
- A sound chunk without any audio counts as an error in the inventory
  and in the exit code (#138).
- With `--json`, stdout is only JSON; the summary goes to stderr. The
  same is true of `audio-cue-sweep.py` without `-o` (#138, #149).
- `audio-cue-sweep.py` accepts paths that start with a dash and reports a
  `gpl-disasm` failure without a crash (#149).

## exe-patch v0.1.2 (2026-12-29): Print clean JSON and refuse empty segments

- With `--json`, stdout is only JSON; the closing line of `--patch` goes
  to stderr (#131).
- `--patch` and `--verify` cannot be combined. The patch used to be left
  out without a word (#131).
- A symbol in an empty overlay segment is refused. It used to point into
  the segment that follows (#131).
- An `-o` that is the input file is refused before anything is printed
  (#131).

## repro v0.5.2 (2026-12-29): Send Enter correctly and report DOSBox failures

- `Return` and `Enter` in a fixture press Enter. They pressed the left
  Ctrl key (#135).
- Raw key codes such as `28:1 28:0` reach `ydotool` as separate
  arguments, as it needs them (#135).
- `--play` exits 2 if DOSBox ends with an error. The session is kept
  (#123).
- `--diff` checks for DOSBox and for files in the patch folder before it
  runs or creates anything (#135).
- The run time no longer includes a fixed second of waiting, unless keys
  or video are used, so a DOSBox that closes at once is reported as such
  (#135).

## ovr-map v0.4.3 (2026-12-29): Fix the string and symbol scripts

- `xref-string.py` looks at every copy of a string in the data segment,
  not only at the first one in the file. In DS2 it now finds the code
  that uses `DARKRUN`. An offset past the end of the file is an error
  (#149).
- `propose-exe-symbols.py --anchors` writes valid TOML for text with
  quotes and backslashes (#149).
- `propose-exe-symbols.py --census --json` has a new count,
  `sites_in_overlay_area`: calls whose target lies past the resident
  image (#149).
- Both scripts have a `--selftest`. `ovr-map.py` itself is unchanged.

## atlas v0.2.0 (2026-12-29): Link DS1 maps to their exits

- The DS1 regions page lists the ways out of each region, with links to
  the maps they lead to. They come from the scripts of the install on
  show, through a new `extract-catalogue.py --exits`. An exit that a flag
  or number of the game can block or redirect, or that exists only after
  something else has happened, is marked as conditional. The idea of
  linked maps comes from yuan-ti (#120).
- File names are found in any case, so an install with `dsun.exe` and
  `resource.gff` gets all its sections. Two files whose names differ only
  by case are refused, with both names (#116).
- A missing `--games-dir` gives an error message, not a crash, and paths
  that start with a dash work (#158).
- A rebuild deletes the maps of the earlier run, so none stay behind for
  a region that is gone or fails (#158).

## region-render v0.12.0 (2026-12-29): Refuse conflicting palettes and accept any filename case

- `--palette`, `--palette-file` and `--palette-preset` cannot be combined
  any more. One of them used to be ignored without a word (#139).
- `GPLDATA.GFF`, `RESOURCE.GFF`, `SEGOBJEX.GFF` and `OBJEX.GFF` next to
  the region file are found in any case. Two that differ only by case are
  refused, with both names (#116).
- `--overlay-triggers` takes the region number from the map that is
  drawn, so a region file without `GMAP` and `ETAB` works (#139).
- `--gif` checks for `ffmpeg` before it draws or writes a frame (#148).
- A GFF that serves several layers is read once (#156).
- Library: remove the unused `RegionError::MissingPalette` (#157).
- The maps of both games are unchanged.

## image-extract v0.7.0 (2026-12-29): Refuse oversized frames and honour the palette kind

- A frame of more than 16,777,216 pixels is refused. A damaged file of a
  few bytes could ask for 4 GiB of memory. The largest frames in the
  games are 320x200 (#142).
- `--palette 1 --palette-kind PAL` uses `PAL 1` or fails. It used to take
  `CPAL 1` if that came first in the file. Without `--palette-kind`,
  `PAL` is tried before `CPAL` (#142).
- `--frames-all --gif` keeps the frames after one that cannot be decoded;
  the GIF used to end there (#142).
- `--frames-all` without `-o`, and `--gif` without `ffmpeg`, stop before
  anything is written (#148).
- Library: `encode_bitmap_rle_in` returns an error for a frame whose
  pixel count is wrong, where it crashed, and for more than 65,535 frames
  (#142). New `MAX_FRAME_PIXELS` and `gif::find_ffmpeg`. Remove the
  unused `Bitmap::decode_all_frames` and `ImageError::PlnrSplitBits`
  (#157).
- The images from both games are unchanged.

## font-extract v0.1.2 (2026-12-29): Keep the original file when a write fails

- `font-pack --write` writes a temporary file and renames it. A write
  that failed part way used to destroy the GFF (#134).
- `font-pack` checks the glyph height in `manifest.json` (#134).
- `font-extract` reads `--rules` and checks `--scale` before it creates
  the output folder (#148).

## ovr-carve v0.1.3 (2026-12-29): Accept paths that start with a dash

- An executable whose name starts with a dash is passed on to `ovr-map`
  as a file, not as an option (#140).
- `--map` and `--ovr-map` cannot be combined; the second was ignored
  (#140).

## dialog-extract v0.7.3 (2026-12-29): Follow calls from master scripts

- A `gpl global sub` in a `MAS` script enters a `GPL` script. Such calls
  were looked up among the `MAS` scripts, so the called dialog and the
  caller's local strings were missing (#136).
- Large numbers (`42i32`) are shown in conditions, not as
  `<immediate_big_num?>` (#136).
- With gpl-disasm 0.12.0, a tree block that ends the script has the
  terminator `ExitScript`, not `Return`.

## gpl-asm v0.11.0 (2026-12-29): Refuse bad listings and keep files intact

- An instruction whose comment ends in a colon, such as `; TODO:`, was
  taken for a label and left out. Only `name:` and `name (note):` are
  labels now; any other line that ends in a colon is an error (#133).
- An empty parameter, as in `gpl jump ,`, is an error. It used to give a
  cut-off instruction (#133).
- Output goes to a temporary file that is then renamed, so a failed write
  leaves the old file whole. This matters most for `--patch`, which
  writes over its input (#133).
- A `--patch` address far outside the chunk gives an error message, not a
  crash (#133).
- `--dry-run` checks each edit against the result of the ones before it,
  as the real run does. Without `--patch` it is now an error; it used to
  be ignored and the output was written (#122).
- `--all-from` refuses two listings for the same output, such as `x.asm`
  and `x.json`, before it writes anything. One of them used to be lost
  (#121).
- Library: remove the unused `edit::opcode_label` (#157).

## gpl-disasm v0.12.0 (2026-12-29): Correct request names, entry points and script exits

- `gpl exit gpl` and `gpl zero` end a block with `ExitScript` in the JSON
  and `exit` in the DOT graph. They were given as `Return`, which now
  means a return to the caller only (#143).
- A request gets a name only if its code is a plain number. `5 +
  GBYTE[0]` was named after request 5 (#143).
- The target of a `gpl local sub` that is not an instruction is listed
  under `unresolved`, not as an entry point (#143).
- `--global-cfg` writes a valid DOT file for negative chunk numbers and
  for file names with quotes (#143).
- An uncompressed (kind 2) string ends after 299 characters, where the
  engine stops; the tool read up to 1024. No shipped script has one. The
  two later dialects of this form, from Dark Sun Recompiled and the STORM
  TEAM translation, are now described but not supported (#54).
- `global-state-sweep.py` counts `gpl string copy` as a write, counts
  only the first operand of `+=` and the like as written, and lists each
  reader once (#147).
- The two copies of the listing formatter are one (#156). The text
  listings of both games are unchanged.

## gpl-text v0.3.0 (2026-12-29): Allow shorter strings on request

- `edit` and `import` have a new `--allow-shorter` option. The bytes a
  shorter text frees are skipped with a jump, so nothing else in the
  script moves. Without the option, text must still have the original's
  length (#153).
- It covers `gpl print string` and `gpl string copy` in `GPL` chunks.
  Menu texts, strings inside an expression and `MAS` chunks are refused.
  The method is DarkSunTools'. It has not been tried in the running game.
- `import` replaces all scripts in one pass, not one at a time (#155).
- A read-only GFF is no longer replaced, and a leftover temporary file no
  longer blocks a write (#155).
- `list` ends quietly when its output is cut off, as with `| head`
  (#156).
- Library: `write_atomic` moved to `gff-edit`, and `batch::import` takes
  an `allow_shorter` argument.

## gff-edit v0.8.0 (2026-12-29): Write files safely and replace chunks in one pass

- `gff-cat replace` and `pack-text` write a temporary file first, then
  put it in place. A failed write used to leave a cut-off GFF, also when
  the output was the input file (#119).
- `pack-text` refuses two files for the same chunk, such as `TEXT-1.txt`
  and `TEXT-01.txt`; one of them used to win by chance. It also refuses
  an input that is not a GFF when there is nothing to pack (#144).
- `info` no longer crashes on a damaged file whose chunk count is wrong
  (#144).
- `extract-catalogue.py` checks its results before it writes: a failed
  check now leaves the old catalogues alone. `--game ds2` works without
  DS1, and `--out` may name a new folder (#146).
- Library: add `Gff::replace_chunks`, `write_atomic` and
  `install_pipe_exit_hook` (#155).

## darkfix-ds1 v0.2.0-beta.8 (2026-12-28): Withdraw two beta fixes

Arkana Mechanika cross-checked the reported script bugs against the
original scripts (email 2026-12-27); both findings re-verified here
against the canonical GOG 1.10 chunks, and both land on shipped beta
fixes. Nothing regresses for players: both fixes were disabled by
default pending the runtime QA gate (issue #18).

- Withdrawn `fix.ds1.trustee-rounds` (beta.3). The permanent stall it
  repaired cannot happen: GPL 8's rounds switch spans 0xeca-0x102d
  and ends in `gpl orelse 0x102d`, the switch default, which sets
  corner (111, 87) for every unmatched state, including the negatives
  GPL 137's knock-fight path produces. That corner is state 6's own
  valid post, so the state self-heals and the busy flag lifts. Our
  2026-11-17 trace had stopped reading at case 7 and missed the
  default. The unguarded subtract still exists but is harmless.
- Withdrawn `fix.ds1.slave-follow` (beta.4). Its carrier block (MAS 9
  @0x9e-0xbe) is unreachable: the script clears GF[5] at 0x5e on
  every region load and tests it for 1 at 0x95 with no writer in
  between, so the gate never opens. This answers the open question
  the fix doc recorded. The follow-re-issue row itself stays open:
  whether the slave actually stops following is now a runtime
  observation (the engine may re-issue follows on its own).
- Both fix files remain in `fixes/` as corrected trace records; the
  manifest drops both entries, so eight disabled fixes remain.
- QA packet checks R and F became observation checks O-R and O-F (no
  fix required; the spring run settles both); the playthrough QA
  guide's fix list and checkpoints were corrected to match;
  known-bugs 3.6 row 8 now records the disproof with the cross-check
  credited.

## atlas v0.1.3 (2026-12-27): Show DS1 maps in their own colours

- DS1 region maps now use each region's own palette, as `region-render`
  0.11.0 does by default. Before, `atlas` forced one pinkish palette for
  every region (#53).

## Documentation (2026-12-27): Map which DS1 region leads to which

- New [world graph](docs/catalogues/world-graph-ds1.md) for DS1: every way
  the party can leave a region, by which trigger, and where it arrives. It
  covers all 140 party moves in the scripts and matches the 90 exits in
  Preserver Engine's tables (#69). `extract-catalogue.py` writes it.
- Five more original-game faults re-read from the bytes, in
  [known bugs 3.11](docs/reference/known-bugs.md): lost triggers, the item
  in the hand, vanishing objects, music volume after fights, and `%` in
  text fields (#111).
- DS1's fixed limits are in
  [engine quirks 14](docs/reference/engine-quirks.md) (#111).
- Preserver Engine's tables are now public under CC0. The
  [review](docs/reports/preserver-tables-2026-12-26.md) covers the new
  routine table.
- None of this was checked in the running game. The QA packet has a check
  for the exits (P3).

## region-render v0.11.0 (2026-12-27): Use each DS1 region's own palette and start positions

- DS1 maps now come out in the game's colours. Each region has its own
  palette in `GPLDATA.GFF`, under the region's number, and the renderer
  uses it by default. Before, every map had one reddish palette that
  belongs to no region. `--palette-preset ds1-rust` gives the old look
  (#53).
- Objects stand where the game puts them when a region loads. This moves
  25 objects in regions 8, 14, 42 and 45; in animated renders those with
  several frames shift from the second frame on, as in the game (#67).
- DS2 maps are unchanged.
- Both rules are read from `DSUN.EXE`. Zenlor and Arkana found the
  palette rule and Preserver the height rule. We have not compared the
  renders with the running game; the QA packet has the checks (P1, P2).

## region-render v0.10.1 (2026-12-27): Outline the entity numbers

- `--annotate` now draws its numbers with the black outline the help
  always described, so they stay readable on light ground (#112).

## verify-install v0.4.1 (2026-12-27): Find installs outside the Wine folder

- With no `--path`, it now also looks in `C:\GOG Games` on Windows, in
  the prefix named by `$WINEPREFIX`, and in this repository's
  `.games/<game>`. It says which one it uses. The usual Wine folder still
  comes first on Linux (#112).
- If it finds none, it lists the places it looked in.

## gpl-asm v0.10.4 (2026-12-27): Leave the chunk unchanged when an edit fails

- An insert, delete or replace that fails because a jump target would no
  longer fit now leaves the `Editor` as it was. Before, some targets and
  offsets were already changed (#112).

## Release script fix (2026-12-26): Keep compiled Python files out of player zips

- `tools/build-release.sh` now removes the caches its own checks write,
  and refuses to build if any are left. On GitHub's Ubuntu machines the
  cleanup failed silently, so published darkfix zips such as
  darkfix-ds1 0.2.0-beta.6 and 0.2.0-beta.7 carry unneeded `.pyc` files.
  Their patch files are correct, and they are left as published.

## darkfix-ds1 v0.2.0-beta.7 (2026-12-26): Make the final-battle edit an option

- The final battle keeps its original wait between stages by default.
  The edit that skipped it, part of `fix.ds1.script-repairs` until now,
  is a separate fix that ships off. Turn it on with
  `--enable fix.ds1.stage-gate`. The original waits and then goes on; it
  does not break, as the old description said (#109).
- `fix.ds1.script-repairs` keeps its other two repairs unchanged: the
  hermit/ranger loop and Linara's dead end.
- To upgrade: `--unapply` with your current release, then apply this
  one.

## Reference additions (2026-12-26): Preserver's DS1 tables checked

- All 223 fixed limits Preserver listed match `DSUN.EXE`; the
  [review](docs/reports/preserver-tables-2026-12-26.md) sums them up.
- Five of their 299 slips are now in known-bugs §3.11, re-read by us.
  One is a once-a-minute step that never runs. It would take the
  "kept up" mark off followers' psionic powers, so it should not be fixed
  as a refresh, as this entry first suggested (#111, corrected by
  Preserver on #66).

## Reference corrections (2026-12-26): Weapon transfer, idle scripts and text formatting

Three open questions about the original games, settled from their bytes.
Nothing here was checked in a running game.

- New listing,
  [weapon-transfer.md](docs/catalogues/weapon-transfer.md): what each of
  the 51 weapons a DS1 party can carry becomes in DS2. 23 change
  material, 6 change damage and 5 change their plus. Draketooth's
  Strength bonus becomes Intelligence, and Dag's Dagger's Charisma bonus
  becomes movement. The item tables now name the power id and the
  material bits (#68).
- A script set with `noorderstrigger` stays registered and runs again on
  each idle pass. So clearing a final-battle stage quickly delays the
  next stage; it does not break the battle, as these docs said.
  `fix.ds1.script-repairs` removes that delay. Its bytes are unchanged
  (#109).
- The screens' text formatter does have the three quirks Arkana listed:
  `%n` prints an `n`, left-justified fields are padded with the
  conversion letter, and a string precision does not cut the string. The
  script text formatter has none of them. No format string in either
  `DSUN.EXE` triggers them (#108).

Documentation upkeep:

- The tool READMEs match the current options, including `repro --play`,
  the `save-inspect` compare commands and the `region-render` layer
  flags (#95).
- The links in the mining release guide work, three December reports are
  in the docs index, and two old records are marked historical.
  `project.done` and a stray screen recording are gone (#97).
- The old QA rig report warns that it ran beta.4, whose tracking fix had
  wrong bytes. The beta references themselves moved to beta.6 with that
  release (#99).

## opends v0.2.0 (2026-12-26): Find sibling tools and pass paths safely

- `opends` runs the tools that sit beside it first, so a debug build no
  longer picks up an old release build (#96).
- `opends tools` lists `gpl-text` (#96).
- A file name that starts with `-` reaches the wrapped tool as a file,
  not as an option (#77).
- A PNG cut off after 24 or 25 bytes no longer crashes `opends inspect`,
  which now reads only the first 32 bytes of a file (#77).

## dialog-extract v0.7.2 (2026-12-26): Find debug builds and add a selftest

- `gpl-disasm` and `gff-cat` are the newer of `target/release` and
  `target/debug`, then `$PATH`. Debug builds were never found, and an
  old copy on `$PATH` won over the workspace (#96).
- A `--gpl-disasm` or `--gff-cat` path that does not exist is an error.
  Another build used to run instead.
- File names that start with `-` work (#77).
- New `--selftest`, which needs no game files (#107).

## opcode-fuzz v0.3.2 (2026-12-26): Find debug builds and add a selftest

- Finds `gff-cat`, `gpl-disasm` and `gpl-asm` in `target/debug` and on
  `$PATH` too, not only in `target/release` (#96).
- `pack` and `run` use `chunk.asm` when that is the file you edited.
  Edits to it used to be ignored. Editing both files is refused (#107).
- `run --reset-session` exists. It was described but missing (#107).
- `repro.py` runs under the same Python as opcode-fuzz (#96).
- New `--selftest`, which needs no game files, Rust build or DOSBox
  (#107).
- Remove `opcode-fuzz.sh`, a wrapper that only called `opcode-fuzz.py`
  (#105).

## gpl-disasm v0.11.0 (2026-12-26): Locate every string and name requests

- `parse_string_operand_spans` reports where each string really is.
  It assumed the string was the last operand, so strings in `gpl print
  string`, `gpl string compare`, `gpl menu` and nested calls got wrong
  offsets, or stopped the list (#80).
- The command line applies `syms/requests.toml`: `request_name` was
  never filled in JSON output. A `--syms` folder with only that file
  counts too (#79). Text listings are unchanged.
- `--global-cfg` keeps a `GPL` and a `MAS` chunk with the same number
  apart. Calls to the `GPL` chunk were also counted for the `MAS` one
  (#94).
- Packed strings of 7, 15, 23 and so on characters decode at the very
  end of a chunk, and negative branch targets are ignored (#94).
- The library exports the string packer, the branch-target helpers and
  `Symbols::discover` / `Symbols::decorate`, which replace copies in
  the other tools (#102).

## gpl-asm v0.10.3 (2026-12-26): Fix includes and short lines

- `%search-tail` binds to the right instruction in and after an
  `@include`, and having none after it is an error (#90).
- `@include` in the main file is looked up beside that file, as the
  README said, not in the current directory (#90).
- A line without padding keeps its parameters. They used to be dropped
  without a word. A wrong number of parameters is now an error (#90).
- Non-ASCII characters no longer crash the parser or get garbled in
  include paths and macros, and a macro name in a comment line is not
  expanded (#90).
- A string containing the 0x03 end marker is refused.
- Text and JSON from all 600 shipped scripts still assemble
  byte-identical.

## gpl-text v0.2.0 (2026-12-26): Edit safely and translate in batches

- New `export` and `import` commands turn strings into a JSON table and
  back. An import checks every entry against the file and writes all
  changes or none; `--dry-run` only checks (#101).
- `edit` disassembles the edited chunk again before writing, and writes
  through a temporary file, so an interrupted write cannot damage the
  GFF. `-o` writes to another file (#89).
- Strings that are not the last operand can be edited; they used to be
  missing or mislocated (#80).
- Only `GPL` and `MAS` chunks are accepted. Warnings go to stderr.
- Library: `replace_strings` replaces `apply`, which could crash on a
  wrong length, and `collect_spans` no longer returns a `Result`.

## region-render v0.10.0 (2026-12-26): Overlay blocked tiles and triggers

- `--overlay-gmap` shades cells where movement or sight is blocked
  (#103).
- `--overlay-triggers <GPLDATA.GFF>` outlines the move and door
  triggers that the region's scripts register, labels them with the
  script they run, and lists them on stderr (#103).
- Without these flags every shipped region renders exactly as before.

## gff-edit v0.7.0 (2026-12-26): Keep extracted files inside the output folder

- `gff-cat extract --all` and `dump-text` write bytes that are unsafe
  in a file name as `%xx`. A damaged or crafted GFF with a chunk kind
  such as `../x` could write outside the output folder (#81). Names for
  the games' own chunk kinds are unchanged.
- Add `FourCC::parse_padded` and `FourCC::filename_stem` to the library,
  replacing the copies in the other tools (#102).
- `extract-catalogue.py` finds release as well as debug `gpl-disasm`
  builds, then `$PATH`, and accepts `--gpl-disasm` (#96). It refuses
  damaged GFF files with a message.
- `format-coverage.py` checks the last table entry against the end of
  the file, labels files under any search folder correctly, and has a
  `--selftest` that runs in CI (#100).

## image-extract v0.6.0 (2026-12-26): Keep frame order and share GIF assembly

- `image-pack --frames-dir` orders numbered files by value. `frame-10`
  used to come before `frame-2`, which scrambled animations of more
  than ten frames (#76).
- `image-pack --kind` accepts any case and refuses kinds that hold no
  bitmap. Lowercase `bmp` used to pack the image upside down (#92).
- `--frames-all` deletes the chunk's numbered frames from an earlier
  run first, so a shorter animation no longer ends with old frames
  (#92).
- `--gif-fps 0` is refused, and `--all` can no longer be combined with
  `--id`, `--frame`, `--frames-all` or `--gif`, which it ignored.
- GIF assembly is now one library module, `image_extract::gif`, shared
  with `region-render`. It uses a private temporary folder that is
  removed on failure too, and accepts paths containing `%` or starting
  with `-` (#92, #102).
- The DS1 RLE decoder refuses a run that reads past its own span. Every
  shipped image decodes as before (#76).

## font-extract v0.1.1 (2026-12-26): Check glyph dimensions

- `font-pack` checks each PNG's width and height. A 3x27 image has as
  many pixels as a 9x9 glyph and used to be packed as garbage (#84).
- Refuse glyph widths above 65535, which were cut to 16 bits.
- `--scale 0` is refused and an oversized `--scale` is an error; both
  used to crash.

## ovr-carve v0.1.2 (2026-12-26): Reject malformed maps

- Refuse a file shorter than its header and map offsets outside the
  file with a clear error. They used to crash or wrap around (#82).
- The "too large" error names the real limit, 33553920 bytes.
- Output for both games is unchanged.

## region-render v0.9.1 (2026-12-26): Draw DS2 entities upright

- Draw entities stored as `PLNR` or `PLAN` the right way up. They were
  flipped top to bottom, which affected 20 Wake of the Ravager regions
  (#86). Shattered Lands output is unchanged.
- Refuse a wall map of the wrong length and a region number too large
  for wall lookup. Both used to crash (#86).
- Remove numbered frames from an earlier run before writing an
  animation, and refuse `--gif-fps 0` (#92).

## repro v0.5.1 (2026-12-26): Keep the overlay on paths with spaces

- Quote every host path in the DOSBox mount commands. With a space in
  the path the overlay mount failed, DOSBox carried on with the real
  game folder mounted writable, and DS1 could erase its own
  `DARKRUN.GFF` (#72).
- Refuse, before DOSBox starts, any path containing `"`, `%`, a
  control character or a non-ASCII character. DOSBox loses the overlay
  for those even when they are quoted.
- Accept only letters, digits, `.`, `_` and `-` in session names and
  fixture ids, so scratch folders stay in the state directory. A
  session named with other characters has to be renamed.
- Exit 2 for harness errors, as documented. Some used to exit 1, which
  means "bug reproduced".
- Remove `repro.sh`, a wrapper that only called `repro.py` (#105).

## save-inspect v0.9.10 (2026-12-26): Refuse corrupt saves and write safely

- Stop reading a character record at a negative block length instead of
  looping forever (#85). Truncated or damaged GFF files are refused
  with the offset instead of being read as shorter chunks.
- `--dry-run` now does everything except the write, so it refuses the
  same out-of-range values as the real run (#93).
- `give-item` refuses an item index above 32767 or a block count above
  127, the limits of the save format.
- Write saves atomically: an interrupted write leaves the old file.
- `save-semantic-diff.py` names a field in a change spanning several
  records only if one of its bytes changed, and reports bytes added or
  removed at the end of a chunk.
- `ds1-party-edit.py` finds the party in `DARKRUN.GFF` and `SAVE01.SAV`
  separately, refuses a mismatched pair, never replaces a backup, and
  puts the first file back if the second cannot be written.
  `--darkrun` is now required, because the old default pointed at one
  machine's Wine folder.

## audio-extract v0.1.2 (2026-12-26): Bound malformed VOC blocks

- Refuse new-format sound blocks with a zero or absurd sample rate or
  a channel count other than 1 or 2 (#83).
- Replay nested repeat loops correctly, and refuse loops that expand
  past 100,000 blocks or 64 MiB. Output for every shipped sound is
  unchanged.
- Give each input its own output folder when two inputs share both
  their file name and parent folder name.
- `audio-cue-sweep.py` uses the newer of the release and debug
  `gpl-disasm` builds before `$PATH`, and refuses a `--gpl-disasm`
  path that does not exist (#96).

## ovr-map v0.4.2 (2026-12-26): Escape Ghidra scripts and check header bounds

- Escape quotes, backslashes and non-ASCII characters in generated
  Ghidra scripts, so a path or a note can no longer break the Java
  (#91). A `\n` inside a DS2 evidence note now stays as written.
- Report truncated or malformed executables, and `--verify` offsets
  outside the file, as errors instead of tracebacks.
- `xref-string.py` disassembles references in the first ten bytes of a
  file correctly, and both helper scripts say so when `ndisasm` is not
  installed.

## atlas v0.1.2 (2026-12-26): Fix dialog navigation

- Fix every link in the dialog page's navigation bar, which pointed
  one folder too high (#87).
- Link only the sections that were built, and escape file names in
  links and image paths.
- Report a failing `image-extract` on the page and on stderr, and stop
  showing the previous run's sprites in its place.
- Add `--selftest`, which builds a site and follows every link. It now
  runs in CI.

## darkfix-ds1 v0.2.0-beta.6 (2026-12-26): Recover cleanly and choose fixes by flag

- Choose fixes without editing the manifest: `--enable <fix-id>` and
  `--disable <fix-id>` apply to one run, and `--dry-run` runs every
  check and lists what would be patched without writing (#106). QA
  testers no longer need to change the release they downloaded.
- Stop touching `DSUN.EXE`. `fix.ds1.noop` was pipeline scaffolding
  that made every player back up and rewrite an unchanged file, and
  refused anyone with a modified one. It is removed; all twelve
  remaining fixes target `GPLDATA.GFF` (#104).
- Refuse to run over an install patched by a different release. The
  applier used to compare only fix ids, so a newer release reported
  "already applied" and left the old bytes in place (#75). To
  upgrade: `--unapply`, then apply.
- Recover from more interruptions. Backups and restores are written
  atomically, backups are deleted only once every file is back, a
  half-copied backup of an untouched file no longer blocks
  `--unapply`, and a restore that failed partway can be run again
  (#74).
- `--verify` refuses a pending journal instead of printing
  `VERIFY OK` (#70), and reports a missing file or a failing
  `gff-cat` as a `FAIL` line instead of crashing (#71).
- Chunk repairs are staged outside the game folder, so a refusal
  leaves nothing behind, and a negative relocate index is refused
  instead of silently changing a detour's return address (#71).
- Find target files whatever their filename case, and refuse a folder
  holding two names that differ only by case (#106).
- The patched bytes of the default fix set are unchanged from beta.5.

## darkfix-ds2 v0.2.0 (2026-12-26): Match the DS1 applier

- The DS2 applier is now byte-identical to the DS1 one, and CI fails
  if they drift again (#100). Its older copy accepted fixes written
  as `REPAIRS`, applied nothing, and recorded success (#78). No
  shipped DS2 fix used that form.
- It gains everything in darkfix-ds1 v0.2.0-beta.6: `--enable`,
  `--disable` and `--dry-run` (#106), upgrade refusal (#75), safer
  backup and restore (#74), a `--verify` that refuses interrupted
  applies (#70), and filename-case handling (#106).
- `tools/build-release.sh` refuses to build a zip whose enabled fixes
  have overlapping `REPAIRS`, for either game (#78).
- The patched `GPLDATA.GFF` is unchanged from v0.1.2.

## verify-install v0.4.0 (2026-12-26): Report repairs truthfully and accept any filename case

- `--repair` verifies the install again afterwards and exits 0 when it
  matches; it used to return the result from before the repair (#73).
  `--rollback` exits 0 when the restore succeeds, and can no longer be
  combined with `--repair`.
- Match filenames in any case. A lowercase copy verifies, is not also
  listed as an extra, and is repaired in place instead of gaining an
  uppercase twin. Two names that differ only by case are refused
  (#106).

## xmi2mid v0.1.2 (2026-12-23)

- Raise `XmiError` with the offset for truncated `TIMB`, `RBRN`, meta,
  SysEx, and channel events instead of a raw `struct.error`, an
  `IndexError`, or a corrupt SMF track whose meta length exceeds its
  data (#88). Remove the unreachable running-status branch in
  `decode_evnt`.
- Credit: @Beehtrix, for the fix and the truncation fixtures, the
  repo's first outside contribution (#110). Maintainer pass on the
  release commit: TIMB/RBRN error offsets are CAT-body coordinates
  (matching the FORM XMID overrun message), plus the count-mismatch
  and bare-0xFF fixtures.

## Preserver round 4: the exit-preamble guards pinned (2026-12-22)

- Preserver answered the last open point (the exit-preamble's
  GNAME[32] guard) from their script listings; every claim was
  re-verified by an independent sweep of our own before folding.
- The shared preamble is GPL 80 @0x053C with two guards: the
  combat guard exits at 0x0545 unless the combat word (GNAME[32]
  = GSTATE:0x19, their 477E:0019) is 0, and the facing guard
  reads the party's view direction (COMPLEX(0x31, POV, [95]) into
  LNUM[1]) and tests it against the caller's LNUM[0] side
  (1/2/3/4 = north/east/south/west) across four per-side facing
  bands; clearpic + GSTR[6] + the getyn sit at 0x05C4.
- Their side tally reproduced exactly by our sweep over both
  exit tables: 13 of 13 north, 8 of 8 east, 12 of 13 south, 10
  of 10 west. The odd one is region 4's row whose box (1, 115,
  1, 8) sits below the map's 98 rows on handler 80@0x006E, whose
  LNUM[0] = 3 (south) is correct for its other two boxes.
- The four combat-guard-only handlers verified (0x04FB sets
  LF[0] only; 0x050F/0x051E/0x052D set nothing -- locals are
  zeroed per run). The combat word's five-value enumeration (0
  no fight, 1 a round starts, 2 a combatant's turn, 3 a creature
  walking, 4 a guard's strike ended the mover's walk) folds as
  their relay: our writer list covers the value-1 setters, and
  their emulator runs have seen all five. The facing guard is
  untested in play per their caveat; the #18 QA pass exercises
  every exit handler and can watch it.
- With this, every open point across all four rounds of issue
  #66 is settled except the two parked on our side: the ITEMS.BIN
  transfer census (ledger contradiction 3) and the Melf's count
  watch in the runtime QA pass.

## Preserver round 3: the record verdicts and the settled statics (2026-12-22)

- Preserver answered every open point from our second reply; all
  cites byte-verified against our DS1 install before folding.
- **Acid Arrow's record has no count** (record #18 at 0x421B0 is
  the only one of 196 with effect 1; unit word 1, timed at 60 per
  round; counts exist only for negative-duration records, writes
  at 0x76540/0x7659F; the count-use skip at 0x7683E precedes the
  0x76850 call): so only the turn-start burn runs for Acid Arrow,
  and the 0x789C7 kind-1 tick is dead for the shipped spell set.
  known-bugs §3.7(1)'s mirror-image sentence is corrected
  accordingly -- spell-sourced damage reaching the image roll is
  now doubtful for shipped data; the turn-start burn passes
  spell id -1 and never rolls.
- **Effect 0x2A is Negative Plane Protection and routes to
  descriptor 0x27** (record #100 at 0x42BF0, the only 0x2A
  record, unit -1 = counted; blow path 0x7A7C8/0x7A7CF/0x7A7D9,
  count use 0x7A7E1, save call 0x79A71 with descriptor 0x27 at
  0x7A7EE..0x7A7F3, always-false save so the 2d6 drain from
  0x7A7FD never runs): with OE's own Scare record trace this
  closes ledger contradiction 1 toward Arkana/OE. Only the
  ITEMS.BIN census (contradiction 3) remains open.
- **The statics reconciliation**: Preserver's 25 counts
  placements whose ETAB byte-4 z differs from the object's own
  OJFF zpos byte; our independent pass over all 53 regions
  reproduces the table exactly (1/11/9/4 across regions
  8/14/42/45 = 25, of which 20 static). region-formats 3's
  divergence note is rewritten on the settled metric (our earlier
  44-static framing was the wrong filter: 32 of those have equal
  z, and 8 zero-ETAB-z placements with a nonzero object z had
  been missed).
- **The conditional-exit boundary is defined** (move-trigger
  exits only; top-level move with no earlier conditional exit =
  unconditional; inside an if/switch/menu or after a conditional
  exit = conditional; static reading). His correction of our
  210@0x0125 scope note is verified against our own GPL 210
  disassembly: that registered block has no party move (our
  first sweep's attribution error); the 0x00CA tport lives in the
  0x3D block, which region 8 registers as a use trigger on three
  objects, and 80@0x0171/80@0x0185 join the new unconditional
  table.
- **Row 14 (multi-shot cancel) is confirmed by code and played**
  on the GOG copy: the slot spends only on the final shot (gate
  0x7218A, spends at 0x72258/0x722A6; cancel calls with 0 at
  0x1AECA; the aiming click ends the turn at 0x1B7C5), so a
  multi-shot spell stopped early can be cast without limit.
  Removed from the #18 QA candidate list; §3.8 row 14 upgraded to
  confirmed.
- The 38-row unconditional-exit table verified clean against our
  world dump and our own GPL-80/MAS disassembly: all five claimed
  statistics exact (38 boxes, 14 regions, 36 handlers, fixed
  destinations), 38/38 registrations and destinations matched,
  the unconditional boundary holds for every row, and the two
  tables share no registrations. Informational caveat recorded:
  both tables' handlers share a preamble guard on GNAME[32] (the
  GSTATE mode cell per gpl-vm.md; which mode values block the
  exits is the open bit).

## The Preserver follow-up: acid split, draw-y settled, Arkana verdicts (2026-12-21)

- Preserver Engine answered on issue #66 with three corrections,
  the region-exit table, and a byte verdict table for the §3.8
  Arkana rows; every cite was re-verified against our own DS1
  install the same day (thirty-plus byte reads, all agreeing).
- Acid: there are TWO sites. The every-turn burn (ovl_05a8 entry
  2, 0x781AB) tests the effect-1 bit, rolls 2d4 and calls
  apply_damage with spell id 0xFFFF (so it never triggers the
  Mirror Image roll); our recorded 0x789C7 site is the TURN END,
  reached only by acid records with a nonzero count, whose one
  caller chain (5a8:0x4d at 0x76850 -> stub operand 0x8bb ->
  ovr30 0x7897B) is verified. The dice answer: the caller rolls
  (pushl 0x40002 = 2d4 into 0538:0x89) and apply_damage takes a
  far pointer to the rolled damage at +0x0E; the (2, 8) word pair
  is not dice. Whether Melf's own record carries a count is open
  on both sides.
- Draw-y settled: darksunrus's 1DF3:1073 is file 0x243A3 under
  the per-segment mapping (our first probe at 0xA843 read the
  wrong function; corrected). The build routine there computes
  x and y exactly as our region-formats formula records, copies
  the ETAB byte-4 nudge to draw record +0x0D unused, and the
  nudge joins only via the 317D recompute sites -- which fire for
  run-time placements and restores but not for a region's own
  build paths until the object moves. Corpus scan: 137 nonzero
  nudges in 15 regions; 44 static-priority, 24 of them in
  Preserver's four regions (their table: 25). region-render's
  unconditional nudge diverges from the game for those statics.
- §3.8 row 4's coordinate corrected (the count routine is
  0x80BE4; index steps at 0x80CAF before the test, divide at
  0x80CD8 uses the next slot; 0x80DC6 is a different function
  that sums party levels); row 12 refined (the stray byte is the
  caller's saved SI high byte); row 20 partially refuted (a new
  zeroed buffer means item 0, never a prior shop's rows); rows
  1-3, 5-13, 15-20 all confirmed with Preserver's cites. Row 14
  stays unplaced and is queued as an #18 runtime QA candidate.
- The printf trio (Arkana's %n / padding / precision entries) is
  REFUTED at the original's formatter 0x5E09 with our byte
  confirmation; the ledger's verify-first trio closes as
  refuted. The Scare contradiction (1) moves one step from
  closed: descriptor 0x27's save bit is byte-confirmed clear and
  the save routine's early return is byte-confirmed; what remains
  is pinning effect 0x2A as NPP's save route.
- The 52-row conditional region-exit table (48 fixed + 4
  variable-destination rows) arrived as a CSV and verified clean
  against our world dump and MAS disassembly: headline counts
  exact, sixteen sampled registrations instruction-for-instruction,
  all 52 destinations swept as party tports in the handler
  chunks. Scope note recorded: a filtered subset of DS1's
  party-exit registrations (the "conditional" boundary undefined,
  asked back).

## The Preserver relay and the settled contradictions (2026-12-21)

- Preserver Engine (ElWardoLoco) opened issue #66 offering byte
  facts against the 19 Dec open questions; every offset was
  re-verified against our own GOG 1.10 installs first (their
  hashes are our exact builds), then folded with per-row
  verification marks as known-bugs §3.10. CREDITS.md gains the
  #66 row.
- Ledger contradictions settled: **acid** -- Melf's Acid Arrow
  burns every turn (the tick gates on effect kind 1 at 0x78999;
  the 0x789C7 damage call carries id 0x12 and kind 0x40 in one
  dword), refuting the Obsidian Edition's "its acid never burned
  again" for DS1 (contradiction 2, our side vindicated);
  **half-blow** -- the gated display at 0x72AB1 (compares at
  0x72AC0/0x72AC3, prints only above 2) and screen-flow's 0x64DB9
  sheet assembler are two real sites, not a mislabel
  (contradiction 4, both sides).
- One correction accepted: the Wake request dispatcher's arm 38
  is cs:0x63D (move/scroll to tile coordinates, matching
  engine-quirks 11 and our request table's "Move entity" row) and
  the 0x14E4/0x14E3 elevator-state query is arm 50, not arm 38 as
  the 2026-11-02 elevator dig recorded. The dig carries a dated
  correction; gpl-vm.md's 0x22 row gains both arms.
- The party skill pick's mechanism is byte-confirmed at all three
  cited sites (best and chosen init to 0; the unsigned
  best > score guard never fires; the roll is rand() % 100 <
  rating), upgrading §3.8 row 21 and §3.9's party-thief-roll row.
- Opcode 0x70's operand positions are confirmed: objects first,
  then the handler entry and chunk (handler 143D:31E5 = file
  0xC9B5; slots F8/FA/F4/F6 plus the FC flag byte), settling the
  darksunrus mining delta; region-formats records them.
- The clock's [0x11D6] increment is the sole one in the EXE (byte
  scan), and Preserver's rates are recorded as measurements
  (96.000 ticks/s at 7,000 cycles with no sound; the sound
  driver's PIT 0 at 120 Hz). gpl-vm.md records the evaluator's
  no-short-circuit logical AND/OR (bitwise at 0xDD-0xDF) and the
  divide-fault exit (RTL handler, exit code 3, strings at
  0x489A8).
- Draw-y reconciled: Preserver's formula is ours expressed in
  offsets rather than field names (OJFF +4 = yoffset,
  +0x0A = zpos); the open bits are their ETAB-nudge timing claim
  (verify-first; region-render applies the nudge unconditionally)
  and darksunrus's 1DF3:1073 note, with the draw-site offset
  asked in the issue.
- Still asked of Preserver: the acid dice words (our static pair
  reads (2, 8) where they read 2d4), the region-exit table (52
  conditional exits from 39 handlers, all party teleports), byte
  verdicts on the Arkana rows, and the numbering behind "kept-bug
  entries 16 to 18".

## Reference corrections (2026-12-19)

- Refresh the upstream project index from the 2026-12-19 mining
  audit (#58): the dsoageofheroes/dsun_music/DarkSunOnline
  statuses corrected to their frozen-or-stale reality (the
  unverifiable "actively maintained February 2026" line included),
  yuan-ti marked dormant since November 7 with
  artnavsegda/darksunrus recorded as the active continuation, the
  DarkSunTools release train (v1.10.0..v1.16.5, the NAME-stride
  loop closed upstream, Al-Quadim announced only), the daaki85
  section refreshed through 2.21.6 / v0.2.6-alpha with the
  816ab9f pin-date correction and the Obsidian relay channel,
  Arkana's census methodology, two new project rows
  (darksunrus; the facts-only dark-sun-online-port), a Preserver
  Engine row, the Rex St. John watch item, and the ScummVM
  section re-verified with the "added in 2023" web claim
  explicitly refuted.
- Credit the Obsidian Edition's beta.4 packet review and cure
  corrections in CREDITS.md: their static review caught the
  malformed tracking encoding fixed in darkfix-ds1 0.2.0-beta.5,
  and their notes settled Cure Critical's 3d8+3 and the Alhena
  scope.
- Complete CREDITS.md for the rest of the day's evidence
  adoptions: Arkana-Mechanika-Studios rows for the sprite
  span-header/transparency findings (image-extract 0.5.2/0.5.3),
  Zenlor rows for the setrecord/0x3A corrections, the row-order
  live-capture claim, and the region-palette byte decode, a Dark
  Sun Recompiled relay row for the kind-2 fork and the codec-tag
  corroboration, and the TimQuester report credit on the kind-2
  row. Facts-only relays carry their sources' license cells
  (GPL-3.0 / MIT / undeclared-research-only as applicable).
## gpl-disasm v0.10.0 (2026-12-19)

- Correct the kind-2 (uncompressed) string decode to the engine's
  actual semantics: the reader computes `(stored << 2) & 0xFF` -- a
  shift that drops the carried bits, not the rotate the 2026-09-19
  interpreter read recorded -- so no stored byte can decode to the
  0x03 terminator and the form cannot terminate (it runs to the
  299-char cap). Verified against the reader pattern in both
  binaries (DS1 file 0xD14D, DS2 0xF726); Arkana's ORIGINAL_BUGS
  entry is byte-correct on all of this (#59).
- Add `--raw-chunk`, which disassembles a bare GPL/MAS payload from
  a file or stdin instead of a chunk inside a GFF file, so a
  darkfix repair's emitted bytes can be checked without building a
  container (#61). `--kind` selects GPL (default) or MAS; the same
  `--json`/`--cfg`/`--entries`/`--output` options apply.

## gpl-asm v0.10.2 (2026-12-19)

- Refuse to encode uncompressed (0x02) strings. The original
  engine's kind-2 reader cannot terminate (it shifts instead of
  rotating; gpl-vm.md), so the rotate-right encoding this tool
  emitted -- wrong on the same count as gpl-disasm's pre-0.10.0
  decoder -- would read as garbage under the game. Whether to ship
  a Recompiled-dialect encoder is the open #54 decision. No
  shipped chunk carries the form.

## gpl-text v0.1.1 (2026-12-19)

- Refuse edits to uncompressed (0x02) string spans on the same
  grounds as gpl-asm 0.10.2: the engine's kind-2 form cannot
  terminate, so the rotate-right repack could not have produced
  bytes that decode back as the replacement (#59).
## Reference corrections (2026-12-19, ledger cross-check)

- Cross-check the two community bug ledgers row by row (issue
  #62; the report is docs/reports/ledger-crosscheck-2026-12-19.md):
  OE GAME-BUGS (170 rows: 46 covered, 88 new, 33 verify-first, 2
  contradicts) and Arkana ORIGINAL_BUGS (71 rows: 19 covered, 42
  new, 8 verify-first, 2 contradicts). known-bugs gains a 3.8
  Arkana relay (21 concrete engine rows with coordinates), a 3.9
  OE relay part 2 (verify-first engine set, concrete data rows,
  the 20-row DS2 PE script group, DS2 other, display/UI), the
  2.3 charged-weapon root, the 3.7(3) Arkana corroboration mark,
  and the 3.6(1) family broadening to DS2's 17 sites.
- Reference additions: audio-routing (balance-as-volume-7
  clobber, the never-running voice/sequence paths, the music
  ratchet, DS2 half volume), presentation-formats (frame-removal
  sbb bug, single-byte move no-op, XOR read-map quirk,
  wrapped-text overrun, the 300-picture cache freed only on
  region entry), screen-flow 8.8 (label terminator, window-list
  rows, action-menu reopen, paging never reset, quick-spell
  index), gpl-opcodes (Give past-catalog junk kind), gpl-vm
  (empty-menu infinite poll), exploration-flow (pool-full insert
  overwrite, use-with head-node key), combat-flow (target-Y
  twice, ring x-twice, fight-music 2x stride).
- Fix two internal label conflicts the cross-check surfaced:
  rules-tables' class ids 12/17 relabelled psionicist/thief per
  chargen-flow's engine enum, and race 6 relabelled halfling
  (OE's rows corroborate both corrections); the CON
  double-add extension recorded verify-first.
- Four contradictions recorded open with arbiters (Scare's save
  bit; Acid Arrow per-round burn; ITEMS.BIN transfer census vs
  our two-sample claim; half-blow display) -- none folded as
  fact; each names the byte read that settles it.
## darkfix-ds1 v0.2.0-beta.5 (2026-12-19)

- Re-encode fix.ds1.tracking's three class-slot detours with
  Calvin Rodo's exact expression bytes. The beta.4 replace blocks
  inserted a stray `8c 20` (RETVAL -> execute gpl bitsnoop) in
  front of the intended `(code > 12) && (code < 17)` chain;
  bitsnoop is a bitmask-inclusion test (gpl-opcodes.md), not a
  logical AND, so the engine would have evaluated
  bitsnoop(code > 12, <swallowed tail>). The corrected bodies are
  the expression grammar's own shape -- 0xD5 logical-and between
  two parenthesized comparisons -- assembles byte-identically
  through gpl-asm, and disassembles as the clean range test.
  Caught by the Obsidian Edition's static review of the beta.4
  packet (#60); reproduced with our own gpl-disasm before the
  fix; the expected patched chunk is now 1967 bytes,
  sha256 161adc1d...a747eb. The beta.4 QA session enabled all ten
  fixes, so its site-T result is invalid for this fix and the
  site-T check re-runs under the beta.5 packet (#18).
- Correct the Cure Critical Wounds record: SPIN 129's handler
  (file 0x7958F) pays the promised 3d8+3, so the 2026-11-17
  "data-vs-text gap" note keyed the wrong handler; the game text
  is accurate (spell-effects.md + known-bugs 3.7 row 8).
- Correct the halfling-greeting attribution: GPL 31's talk
  trigger is region 26's -206 object at the Elven Caravan, not
  the Slave Pens (region 41 holds Legcrusher and Trustee);
  known-bugs, the QA packet, and the fix doc now agree with the
  world dump, and GPL 28's second registration at 0x3B3 is on
  record.
- Record the Obsidian Edition's Alhena scope finding: GF123's
  single write fires only from the caravan-hostility scripts, so
  fix.ds1.alhena-campfire changes only the hostile-caravan case
  (known-bugs 2; verify-first before the row moves again). Note
  the two original-script text faults their site-G runtime pass
  observed (wrong weapon from the search loop; missing space at
  string 0xB9B) in the QA packet.
## image-extract v0.5.3 (2026-12-19)

- Leave index-0 runs uncovered by emitted spans so they render
  transparent, matching the original engine's rule that pixels
  no span touches stay background while index 0 inside a span
  is an ordinary solid colour (transparency semantics per the
  Arkana-Mechanika-Studios sprite report). The old packer
  encoded mixed rows from column 0, so originally transparent
  borders and gaps became opaque (#52). A sprite with a
  transparent border and an interior gap round-trips
  pixel-identically with spans starting at each opaque run's
  own column, and the title-screen panel packed with the new
  rule renders with transparent corner recesses in DOSBox,
  matching the untouched asset.
## image-extract v0.5.2 (2026-12-19)

- Write the DS1 RLE span header's decoded pixel count (byte 2 of
  each span header, previously zero) and split spans before they
  exceed 255 decoded pixels as well as 255 encoded bytes, so the
  one-byte count always fits. The engine's span loop
  (`sub_1FF2A`, around exe 0x154F7) reads the count to compute
  each span's last column when clipping: a zero renders the
  packed image as coloured noise in the original game. Reported
  by Arkana-Mechanika-Studios against the title-screen stone
  panel (#51); regression tests assert the emitted header
  counts under both split limits, and a repacked edited panel
  renders correctly in DOSBox.
- Number DS1 RLE rows per engine draw context: UI bitmap draws
  (`BMP `/`PORT`/`ICON`) read `row_num` as a top-down screen
  offset, world tile/map draws (`TILE`/`OMAP`/`BMAP`) keep the
  libgff bottom-up convention. The single bottom-up ordering
  rendered repacked UI bitmaps vertically flipped in the
  original engine; the same DOSBox session found it (a marker
  packed at the source's top-left rendered at the panel's
  bottom-left) and verified the fix (marker upright afterwards).
  `image-pack` gains `--kind` (default `BMP `; must match the
  `gff-cat replace` kind), and the library gains `RowOrder` with
  `encode_bitmap_rle_in` and `Bitmap::decode_frame_in`; the old
  entry points keep the world behavior. Corroborated by Zenlor's
  live-capture notes and the Shattered Lands Enhanced decoder.
- Known scope limit, recorded rather than guessed: the world
  class ordering is the one prior DOSBox QC of region renders
  confirmed, not a fresh runtime proof of this session; and
  PORT/ICON inherit the UI ordering from the proven BMP case by
  draw context, not from a direct marker test.

## Reference corrections (2026-12-02)

- Update the darksun-recompiled profile with its MIT license scope,
  pinned status page, and reported early play in both games (#36).
- Distinguish DSO function records from distinct names, and document
  the DS1 and DS2 catalogue naming provenance (#37).

## save-inspect v0.9.9 (2026-12-02)

- Document all 60 DS1 SAVE chunks using the executable's pointer
  and size tables. Correct DS1 semantic diff annotations for the
  actor draw records, item pool, and indexed list. Give DS2 its
  own SAVE/7 annotation.
- Record the DS1 exploration clock's third guard and the shop
  buy and sell arithmetic. Credit Preserver Engine for the
  research and runtime observations (#33).

## xmi2mid v0.1.1 (2026-12-02)

- Assign unique output names before converting a batch. Repeated
  parent names or collisions with natural stems get a numeric
  suffix, keeping each MIDI file paired with its own sidecar (#39).
- Write the required payload length for SysEx events. Emit one final
  End of Track after the last scheduled event while preserving any
  trailing time from the source (#40).

## opends v0.1.2 (2026-12-02)

- Make `opends find` match literal, case-sensitive substrings,
  including punctuation and backslashes. Direct
  `dialog-extract --grep` searches still accept regular expressions (#41).
- Pass the `gpl-disasm` path selected by `opends tools` to the dialog
  extractor. A default debug build now works without adding its
  target directory to PATH (#42).

## save-inspect v0.9.8 (2026-12-02)

- Preserve every previous save when edits share a modification
  timestamp. All four editor commands create backups exclusively and
  report the chosen path, with a numeric suffix when needed (#38).
- Parse the original GFF once in `save-edit` and reuse the parsed
  chunks and header for reporting and encoding (#44).
- Walk through DS2 HP and item edits on one disposable save copy,
  with Python-only prerequisites and rollback from the reported
  backup path (#43).

## ovr-map v0.4.1 (2026-11-23)

- **`ovr-map` v0.4.1**: the DS1 syms correction plus the DS2 rows
  that landed after v0.4.0's tag. `gpl_opcode_dispatch`
  0x99c5 -> 0x9998: the old offset sat 44 bytes into the
  function, past its `inc bp; push bp; mov bp,sp; cmp [0x9C],sp`
  far frame at 0x9998, which carries the two near callers
  (0x98a7, 0xd24c). Found by the 291-row byte audit of both
  catalogues prompted by @daaki85's `frame_kind` critique in
  [`darksun-recompiled`](https://github.com/daaki85/darksun-recompiled)
  -- his shift fires on zero of our rows (every stack-check
  anchor is a correct frameless entry and all 106 gpl_handler
  rows are byte-exact dispatch-table targets), but the audit it
  prompted surfaced this one real error. Credit: @daaki85, for
  the cross-check that found it. Also shipping, deferred from
  the 11-01/02 digs (they landed hours after v0.4.0 was cut):
  six new DS2 rows (`region_presentation_orchestrator`,
  `npc_record_despawn`, `npc_record_sweep_helper`,
  `gpl_request_dispatcher`, `elevator_ride_service`,
  `npc_despawn_marker`), the `gpl_disk_change_region` row
  upgraded probable -> verified, and the `load_game_from_disk`
  evidence rewritten (the 2026-09-05 "WRITES" annotation
  reversed: the routine is the reader/loader). Selftest green:
  935 DS1 / 854 DS2 entries.

## Documentation audit and the daaki85 worklist (2026-11-23)

- **Docs audit pass**: 24 drift findings plus a repo-wide link
  sweep, all fixed (the 2026-11-22 reorg's missed path mentions,
  AGENTS.md's pwntools row, the 16-vs-10 disabled-fix count,
  phase-7's ships-version, and the rest). The standing patchnotes
  policy set the same day: paths inside old entries get fixed;
  tag messages stay as cut.
- **Community linkage**: upstream-projects.md §6 catalogs
  @daaki85's [`darksun-recompiled`](https://github.com/daaki85/darksun-recompiled)
  and [`darksun-obsidian-edition`](https://github.com/daaki85/darksun-obsidian-edition)
  (both cloned as reference checkouts), every Obsidian Edition
  mention gains its primary URL, and README's "every attempt has
  stalled" claim is corrected.
- **The cross-read and worklist**: two repos mined (report:
  `docs/reports/daaki85-crossread-2026-11-23.md`) and all eight
  follow-up items executed the same day. @daaki85's work drove the
  substance: the Obsidian Edition's primary source vindicated the
  Share Strength re-trace (remover, caster-as-target bug),
  supplied the PSP recompute address that exposed our 0x875a8
  mislabel (the CON HP additive), named the Sling +1 that decoded
  the item enchantment byte, and the recompiled repo's syms
  critique prompted the catalogue audit that fixed
  gpl_opcode_dispatch. The verdicts live in the known-bugs,
  rules-tables, combat-flow, and object-formats corrections of
  the same date.

## darkfix-ds1 v0.2.0-beta.4 (2026-11-17)

- **`darkfix-ds1` v0.2.0-beta.4**: two more disabled fixes, our
  own sweep-triage candidates authored through the movable
  pipeline (detour-repairs §7's re-opened rows). **`fix.ds1
  .slave-follow`** (triage 1b): the battlefield slave's follow
  order is issued exactly once (GPL-132@0x38b) and nothing
  re-issues it after a zone transition; the fix appends the
  follow to MAS-9's post-raid ordering block (@0x9e), the
  triage's named carrier, so the slave re-follows at region
  load. **`fix.ds1.alhena-campfire`** (triage 2): the
  caravan-arrival script exits when GF[123] == 1 (raided, never
  cleared) before Alhena's post-war spawn branch; the fix guards
  the exit with GF[138] so a post-war arrival falls through to
  her registration and spawn. Both expect fingerprints verified
  against the canonical chunk bytes; both patched chunks
  disassemble aligned and reassemble byte-identically; both ship
  disabled pending runtime QA (#18), which the QA packet covers
  with new letters. One triage row re-examined and downgraded:
  **1c (dagger event)** -- the band-1 dagger trigger registers
  unconditionally at MAS-9@0x3c and the GF[245] gate at 0x63 is
  the messenger block our shipped messenger fix already covers;
  the triage's mechanism does not match the current
  disassembly, so nothing was authored and the row waits on a
  runtime capture.

## darkfix-ds1 v0.2.0-beta.3 (2026-11-17)

- **`darkfix-ds1` v0.2.0-beta.3**: two new script fixes, both
  disabled pending runtime QA (#18). **`fix.ds1.legcrusher-gone`**
  (#20): the slave pens' six Legcrusher lines (Kurzak's call,
  three greetings, the half-giant answer, Dinos's warning) gain
  detour guards on `RANGE(GNAME[37], NAME(-326)) < 999`, playing
  Calvin Rodo's replacement lines once the party has killed him
  (discovery: yuan-ti, MIT; invented dialog by the recorded
  2026-11-13 decision). Notation note: yuan-ti's `gname[5]` and our
  `GNAME[37]` are the same register (raw gname index 0x25, POV;
  yuan-ti displays gname indices minus 0x20, we keep the raw byte;
  the identity table is `docs/reference/gff-data-reference.md`). Authored
  with gpl-asm 0.10.0's movable
  assembly; every expect fingerprint verified against the
  canonical chunk bytes, every label word read back from the
  encoded bytes, all three patched chunks reassemble
  byte-identically. **`fix.ds1.trustee-rounds`** (#23): the
  relayed Trustee stall, verified by our own trace. GPL 137's
  knock-fight path subtracts 2 from the rounds state GNUM[20]
  unguarded; a negative state matches no corner arm in GPL 8's
  rounds switch, so on a fresh load the Trustee walks toward tile
  (0,0), never arrives, and the busy flag never lifts ("I'd love
  to talk more, but I have to get back to work", forever). The fix
  guards the writer: below 2, the knock clamps the state to 0.
  Also landed here: `apply_gpl_repairs` now coerces dict repairs
  through `GplRepair.from_dict`, fixing the standalone-apply path
  of every REPAIRS-form fix module (003-008 shipped with the same
  latent break; the applier's compose flow was unaffected, which
  is why the selftest never saw it).

## darkfix-ds1 v0.2.0-beta.2 (2026-11-17)

- **`darkfix-ds1` v0.2.0-beta.2**: the shipped GPLDATA.GFF fixes
  move to chunk-relative addressing (#22). `fix.ds1.deadtriggers`
  and `fix.ds1.script-repairs` declare chunk-relative REPAIRS now
  (kind, chunk id, in-chunk offset at GPL 41 @0x1D, 195 @0x2B,
  203 @0x3FE/0x406, 100 @0x684, 68 @0xAA, 62 @0x10F1) instead of
  absolute file offsets, riding the same `apply_gpl_repairs` path
  the beta's detour fixes use. The bytes are identical: the
  selftest's real-install cycle pins the merged patched hash
  (`2c851de...`), which the migration must not and does not
  change: same bytes, new addressing, and that hash is the
  migration's regression net. Two consequences land with it. The
  last doc constraint in `patch-workflow.md` 4.2 shrinks: no
  shipped absolute-offset fix targets GPLDATA.GFF anymore, so
  only a future one would conflict with the standalone repairs
  path. And the real-install cycle now needs `gff-cat` on PATH
  (the REPAIRS path drives it): the selftest skips the cycle with
  a message when it is missing rather than failing. No new fixes,
  no enable changes: the beta QA gate (#18) still holds.

## gpl-asm v0.10.0 (2026-11-17)

- **`gpl-asm` v0.10.0**: movable assembly mode for detour repairs
  (#19). `assemble_movable(source, base)` parses a detour body
  authored against base 0 with every declared label rebased by
  `base`, so a source-authored detour fix emits its branch words at
  `detour_start + label_offset` without hand-relocation: the shape
  Calvin Rodo's yuan-ti `AssembleMovable` proves, following our own
  assembler's parse/encode idiom. Numeric operands are literals and
  are not rebased; determinism (same source and base = same bytes)
  and the 15-bit reach guard (a rebased label past 0x7FFF is the
  encoder's loud `Immediate14OutOfRange`, riding the 0.9.3 hard
  error) are pinned by tests, and emitted detour bodies round-trip
  byte-identically through gpl-disasm. Landed ahead of its first
  consumer: the Legcrusher dialog guards (#20) are the first
  source-authored detour fixes this enables. Design record in
  `docs/reference/detour-repairs.md` section 3.

## region-render v0.9.0 (2026-11-17)

- **`region-render` v0.9.0**: `--annotate` lands, closing the
  oldest backlog box's unblock (entity-name overlays, deferred
  2026-09-12 for lack of an in-tree font -- the DarkSunTools
  adoption shipped the codec family the escape hatch wanted).
  The flag draws an ETAB-order index marker at every entity's
  anchor pixel on the single-frame PNG (white, tiny embedded
  3x5 digit font, on a 2x2 anchor), rendered through the new
  `render_rgb` path. Scope note: markers reference the ETAB
  order, not names -- SEGOBJEX carries no NAME chunks and the
  OBJEX name chain is undecoded, so name overlays wait on that
  RE. Composes with the single-frame PNG path only; `--gif` /
  `--animate-*` conflict at the CLI. Verified on RGN02 (558
  ETAB records): labels render across the region and the base
  PNG path is byte-identical without the flag.

## gpl-disasm v0.9.1 / gpl-asm v0.10.1 / gpl-text v0.1.0 (2026-11-17)

- **`gpl-disasm` v0.9.1**: the uncompressed (0x02) string form now
  decodes. gpl-vm.md documented the shape from the 2026-09-19
  interpreter read (each payload byte stores the character rotated
  right 2, terminator = stored 0xC0), and DarkSunTools' codec
  comment independently corroborated it, but neither project
  implemented it. The decoder fails soft past the cap or the chunk
  end, and the release also adds
  `parse_string_operand_spans`: the string-span walker the new
  gpl-text tool consumes, reporting each operand's packed payload
  offset and length with a per-span self-check, stopping at the
  first best-effort instruction (whose tail would mislocate
  edits). No shipped chunk carries a 0x02 string (verified across
  both games), so the decode path is unit-test-covered only.
- **`gpl-asm` v0.10.1**: the matching 0x02 pack (char rotated
  right 2 + 0xC0 terminator), cross-checked in a test that runs
  gpl-disasm's own decoder over the packed bytes. Also fixes two
  `EncodeError` field names in the RETVAL encoding paths that a
  refactor had left wrong (unreachable sites; caught by the new
  arm's compile).
- **`gpl-text` v0.1.0**: new tool, the fixed-length GPL string
  editor: the port of TimQuester's DarkSunTools `GPLDocument`
  validate/apply layer (Apache-2.0, credited), the survey's top
  PORT-later item, built now that the text tool it was gated on
  exists (we built it). `list` reports every editable string
  operand with its exact packed span; `edit` validates a
  replacement (same character count -> same packed byte count,
  7-bit only, no terminator), splices it in place, and writes the
  GFF. Verified end to end on GPL 141: a one-character edit
  changed exactly one byte at 0x888b5 with the file size intact
  and the disassembler reading the new text back. Length changes
  are refused by design (those are gpl-asm detour territory).
  Spans stop at the first best-effort instruction (menus), whose
  tail is reported as a warning rather than silently mislocated.

## font-extract v0.1.0 (2026-11-17)

- **`font-extract` v0.1.0**: new tool, the FONT chunk codec, the
  second DarkSunTools adoption under the Apache-2.0 lane (issue
  #14's roadmap port). `font-extract` pulls a FONT chunk into
  editable glyph PNGs (one per glyph plus a manifest of widths and
  a preview grid of all 256 glyphs), renders translated text
  through a transliteration rules file, and `font-pack` rebuilds
  the chunk byte-exactly from edited glyphs: glyph edits must
  keep each glyph's width, so the chunk lands in place and the
  header (carried opaquely, exactly as upstream treats it) is
  never touched. The codec is a port of TimQuester's
  `FontResourceCodec` with its validation and round-trip tests
  brought along; the transliteration module ports
  `GplTransliteration`, and the bundled Cyrillic rules are
  upstream's committed mapping, all Apache-2.0 and credited in
  `CREDITS.md`. The corpus test pins both shipped FONT 100 chunks
  (DS1 and DS2, 8,299 bytes each) through parse -> build
  byte-identical. The batch also landed two cross-checks: the DS1
  name-pool record shape verified and documented
  (file-formats.md: 322 x 25-byte records, NUL-terminated name +
  path-suffix, u16 index @22, flag @24. Upstream's variable-length
  parser miscounts that fixed stride, so the doc says which reading
  the shipped data supports, plus a convergence note on the 0x02
  uncompressed-string format (their codec comment matches our
  2026-09-19 decode).

## gpl-disasm v0.9.0 (2026-11-17)

- **`gpl-disasm` v0.9.0**: the community symbol decoration release
  (#25 and the DarkSunTools port lane from #14). Three additions.
  (1) The first licensed code port: `darksun_tools_codec` ports
  TimQuester's DarkSunTools `GplStringCodec` (Apache-2.0; credited
  in `CREDITS.md`, whose DarkSunTools section flips from
  facts-only to licensed adoption) as an independent string-codec
  implementation, and a corpus cross-check runs both decoders over
  every candidate packed string in both games: 44,851 candidates
  agree on decode, so a bug in either implementation is now a
  corpus failure instead of a silent divergence. The one
  documented divergence is the safety cap (ours 1024 chars, the
  port 300, matching upstream), and the corpus carries 455
  false-positive scan hits past that cap. (2) `syms/requests.toml`
  imports yuan-ti's `GplRequests.cs` REQUEST-code catalogue
  (Calvin Rodo, MIT): 20 named codes; `Symbols::apply` decorates
  `gpl request` (0x22) instructions with a JSON-only
  `request_name` field, leaving the text listing
  assembler-parseable. Correction on the record: the 2026-11-13
  knowledge pass called this catalogue "117 named REQUEST codes";
  the current yuan-ti tree names exactly 20, and `CREDITS.md` now
  says so. (3) The BITSNOOP question is closed with handler
  evidence: DS1's 0x20 handler (file `0xa5a3`) pops two operands
  and stores the boolean `(a & b) == b` (a bitmask-inclusion
  test) into the DGROUP result slot `0x31b`; the neighbouring
  `gpl award` handler corroborates the operand and result slots.
  The libgff mnemonic stands (two independent lineages agree, and
  with the semantics documented the name reads accurately);
  recorded in `docs/reference/gpl-opcodes.md` "Verified semantics".

## image-extract v0.5.1 (2026-11-17)

- **`image-extract` v0.5.1**: two corruption-refusal fixes from the
  November codebase audit (#27, #28). The PLNR decoder bounds
  `bits_per_symbol` to 1..=8 before the `1usize << bits_per_symbol`
  dictionary math, parity with the PLAN decoder's existing guard: a
  corrupted frame declaring 64-bit symbols panicked on the shift
  before any bounds check could reject it (the corpus only ships
  4..=7, measured 1974/1245/496/175 across both games). The DS1 RLE
  encoder validates frame dimensions before encoding: heights above
  255 emit row 255 as the reserved 0xFF frame terminator (silently
  truncating the frame) and wrap modulo 256 beyond that, and widths
  above 512 wrap the 9-bit span columns onto earlier ones; both now
  return `UnsupportedFrameType` naming the offending dimension.
  Round-trip tests prove the bounds are exactly the format's
  limits: 512x255 with live pixels still encodes and decodes
  pixel-identically.

## gpl-asm v0.9.3 (2026-11-17)

- **`gpl-asm` v0.9.3**: Immediate14 is enforced as 15 bits at every
  layer (#30). The validator documented 0..=32767 as the bare
  immediate's hard ceiling (a high byte with bit 7 set decodes as
  an opcode in the engine and the disassembler), but the parser
  accepted literals up to 65535, the branch retargeter bounded
  targets by `u16::MAX`, and the encoder only carried a
  `debug_assert!` that release builds strip: a retarget pushed past
  32767 or a hand-written `gpl jump 40000` would have panicked in
  debug and silently corrupted the bytecode in release. All three
  layers now reject out-of-range values with named errors
  (`Immediate14OutOfRange` from the encoder, `BranchOverflow` at
  0x7FFF from the retargeter, a parse error naming the range), and
  tests pin the ceiling: 32767 still encodes, 32768 refuses. The
  600/600 corpus round-trip is untouched.

## ovr-carve v0.1.1 (2026-11-17)

- **`ovr-carve` v0.1.1**: relocation entries must leave room for
  the word they patch (#29). The boundary check accepted an entry
  at `module.size - 1`, whose 2-byte fixup then writes its high
  byte into the module's own relocation table, which directly
  follows the payload (or panics at the file end). The check now
  requires `entry + 2 <= module.size` and reports the boundary case
  as `RelocEntryOutOfRange`. A fixture test drives the exact shape:
  an entry at size - 1 previously slipped through and corrupted a
  segtab record downstream before anything complained.

## save-inspect v0.9.7 (2026-11-17)

- **`save-inspect` v0.9.7**: `write_gff` emits a spec-compliant
  empty free list (#31). The free-list offset was written as a
  literal 0 with no sentinel, so a compliant reader chasing
  `toc_location + free_list_offset` landed on the TOC header
  itself, where the `types_offset` bytes read back as
  `free_count = 8` and the next 64 bytes as eight phantom freed
  blocks. The TOC now ends with the 2-byte `free_count = 0`
  sentinel and `free_list_offset` points at it, exactly the shape
  gff-edit's builder writes (docs/reference/file-formats.md). Our own reader
  ignores the field, which is why self-reads never caught it; the
  written file now parses clean through `gff-cat info`, and a
  write-reparse-write cycle on DARKRUN.GFF is byte-stable.

## audio-extract v0.1.1 (2026-11-17)

- **`audio-extract` v0.1.1**: stereo VOCs decode at the right rate
  (#32). The type-8 extended block's time constant clocks the DAC
  at `channels * rate` for stereo, so the channel count belongs in
  the divisor: `256000000 // ((65536 - tc) * channels)` instead of
  `256000000 // (65536 - tc)`, which computed exactly double the
  true sample rate. The one-line fix alone would have been dead
  code, though: the following type-1 block's handler recomputed
  rate and channels from its own (mono) SR byte and flushed the
  extended-opened part, so the type-1 now defers to an open
  extended block's rate and channel count (its SR byte is stale in
  that case; width still comes from the pack byte). No shipped
  BVOC uses type 8 (corpus tally: block types 0/1/6/7 only), so
  this is a latent-correctness fix proven by a new selftest case: a
  stereo 6250-count tc decodes as 20480 Hz, previously 40960.

## darkfix-ds1 v0.2.0-beta.1 (2026-11-13)

- **`darkfix-ds1` v0.2.0-beta.1**: the community beta. **Every
  fix in this release is UNTESTED at runtime and ships disabled**:
  the six new script repairs below passed the adoption gate's
  static steps (byte fingerprints verified against the canonical
  GOG 1.10 install, per-site semantic review against our own
  disassembly with zero disagreements, and a 250/250
  reassembly-through-gpl-asm byte check; all recorded in
  `docs/reports/gate-review-yuan-ti-2026-11-13.md`), but nobody has seen
  them run in the game. We are publishing them as an opt-in beta
  in the hope that someone else will test them: enable any of the
  six in `manifest.toml` (flip `enabled = false` to `true`), point
  the applier at a copy of your install, and follow the QA
  packet, `docs/qa/qa-packet-ds1-script-repairs-beta.md`, which
  lists a two-minute check per site. Report results as issues;
  fixes that pass QA graduate to enabled-by-default in the next
  release. The six (source: Calvin Rodo's
  [yuan-ti](https://github.com/CalvinRodo/yuan-ti) `GplRepairs.cs`,
  MIT, adopted through the gate; findings and sites credited per
  fix in `fixes/`):
  `fix.ds1.halfling-race` (the slave pens' halfling reads the
  speaker's race from a record that has none), `fix.ds1.tracking`
  (the ranger tracking roll over region 8's bodies could never
  succeed: wrong record, codes tested as bitmasks, inverted roll),
  `fix.ds1.grate-hack` (the sewer grate's "hack the lock off" is
  unreachable and a hack never opens it; attacks always break the
  lock), `fix.ds1.messenger-trigger` (region 9's messenger never
  arrives without a re-entry; site ours, implementation Calvin's),
  `fix.ds1.mindhome-award` (the 5000 XP re-awards on every
  re-talk; finding ours, fix Calvin's), and `fix.ds1.serf-follow`
  (the Draj serf follows at any distance; balance-class, stays
  toggle-only after QA too). The applier learned chunk repairs
  for this release (`GplRepair`/detours: length-changing script
  fixes that move no address, the mechanism Calvin published and
  we adopted in `docs/reference/detour-repairs.md`); same-length fixes and
  detour fixes now compose on one file, and `--verify` re-derives
  every repaired chunk from the pristine backup. NOT in this
  beta: the six Legcrusher dialog guards (runtime-assembled
  upstream; they need our gpl-asm movable assembly mode first,
  issue filed) and the re-ask half of the Mindhome bug. The
  default-enabled set (001 deadtriggers, 002 script-repairs) is
  unchanged by this release.

## darkfix-ds1 v0.1.4 (2026-11-13)

- **`darkfix-ds1` v0.1.4**: the community-cycle release; no fix
  content changes (the darkfix-ds2 v0.1.2 precedent: a PATCH bump
  that carries none). This is the release that puts OpenDS's first
  external contributors on the record. Calvin Rodo's
  [yuan-ti](https://github.com/CalvinRodo/yuan-ti) (MIT, arrived
  via opends#13) ports all seven published darkfix-ds1 fixes
  byte-for-byte into its engine's `GplRepairs.cs` and adds 22 more
  repairs on top: five implement three of our own unshipped triage
  candidates (the serf follow range, the three messenger trigger
  re-arms at the sites the 2026-10-07 triage named, the Mindhome
  XP award gate), and seventeen are Calvin's own discoveries (the
  halfling race test, the ranger tracking chain, the sewer grate
  logic, the Legcrusher-gone dialog guards). All 23 distinct
  fingerprints verified clean against the canonical GOG 1.10
  GPLDATA.GFF the day the issue landed. None of it is canon yet:
  every borrowed repair passes the five-step adoption gate now
  specified in `docs/reference/detour-repairs.md` (fingerprint, semantic
  review, assemble check, runtime QA, credit) before it becomes a
  darkfix-ds1 fix, and the borrowed classes are cataloged with
  evidence in `docs/reference/known-bugs.md` §3.6. The release also adopts
  Calvin's detour mechanism (length-changing repairs that append a
  JUMP-to-detour block so no address moves) as the design for the
  applier work that re-opens the triage's chunk-growth rows.
  Credits: **Calvin Rodo** (yuan-ti) for the repair corpus, the
  detour design, and the 17 new bug discoveries;
  **TimQuester** ([DarkSunTools](https://github.com/TimQuester/DarkSunTools),
  arrived via opends#14) for the FONT format facts verified into
  `docs/reference/file-formats.md` the same week (license pending upstream;
  facts-only landing in the revertable commit 1ca4094). Both names
  ride the darkfix-ds1 patchnotes entries of every future release
  that ships their work, per the gate's credit step.

## ovr-carve v0.1.0 (2026-11-01)

- **`ovr-carve` v0.1.0**: the REA bridge. New Rust tool that
  flattens a Borland VROOM executable (DS1/DS2 `DSUN.EXE`) into
  an *analysis* MZ whose initialized module spans the whole file,
  so overlay code decompiles in REA/Ghidra beside the resident
  image (REA's MZ lane maps only the initialized module, which
  excludes the overlay area where ~93% of the overlaid code
  lives). The transform keeps every byte at its original file
  offset (all published offsets stay valid), applies each
  module's per-module relocation table in place (stored segtab
  byte-offsets rewritten to absolute segments under the fixed
  load segment 0x1000, the value the runtime applier would
  leave), refuses overlay-marker words (bit0; the runtime slow
  path has no static equivalent), odd table sizes, out-of-range
  entries/records, and already-carved inputs, and extends the
  header page fields. The module map comes from `ovr-map --json`
  (one descriptor-walk implementation, the exe-patch contract);
  `carve` and `verify` subcommands, `--json` machine report with
  the module/entry mapping in both coordinate systems. Validated
  live: rea attests both carved games (dos-mz verified,
  overlay_bytes 0) and decompiles overlay functions with
  cross-segment calls and DGROUP data resolving (DS2
  `save_record_writer` at its syms offset, DS1 `awaken_game`);
  the Rust output is byte-identical to the validating Python
  scratch. Corpus tests pin the documented totals (DS1 8,232 /
  DS2 8,262 entries); fixture tests cover the round-trip and
  every refusal.

## ovr-map v0.4.0 (2026-11-01)

- **`ovr-map` v0.4.0**: the segtab emission. `--json` now
  carries the exeinfo segment load table (`segtab`: `start_para`,
  `size`, `cls`, `x` per record) that `ovr-carve` resolves
  module relocation words against, per docs/reference/overlay-formats.md
  section 2, keeping one implementation of the FBOV-adjacent
  structures. `--selftest` grew the documented invariant as a
  corpus assertion: every segtab record's word0 is the target of
  exactly one MZ relocation (all at field offset 0), and the
  exeinfo block carries no other relocation targets. Verified on
  both games (220/220 DS1, 229/229 DS2).

## darkfix-ds1 v0.1.3 (2026-10-07)

- **`darkfix-ds1` v0.1.3**: the spec 5 composition amendment
  (Brandon's call, same day 0.1.2 shipped): several enabled fixes
  may now share one target file when their edit ranges are
  disjoint. The applier composes them into a single write per
  file, re-checking every fingerprint in sequence (a drifted
  `expect` still fails the whole apply before any write), journals
  the merged patched hash so `--verify` and `--unapply` see one
  consistent file (the restore path deduplicates same-file
  entries), and still refuses overlapping ranges at check time
  with the offending offsets named. Consequence: the three
  script repairs of `fix.ds1.script-repairs` (0.1.2 shipped them
  disabled) are now **enabled by default** beside
  `fix.ds1.deadtriggers`; the default apply composes both onto
  `GPLDATA.GFF` (seven edit sites; the selftest pins the merged
  patched hash
  `2c851deeaafcde86d5eba118e1d62f5d7320a3c6f47cffdb719b2590a9fa315f`
  as the regression gate). New selftest cases: disjoint same-file
  fixes apply/verify/unapply as one; overlapping ranges refuse
  untouched. `tools/build-release.sh` gate 1 is overlap-aware to
  match (its selftest proves overlap refuses and disjoint
  composes). Players upgrading from 0.1.2-with-002-hand-enabled:
  the applier targets the canonical install, so unapply first.

## darkfix-ds2 v0.1.2 (2026-10-07)

- **`darkfix-ds2` v0.1.2**: the same applier composition update
  as darkfix-ds1 0.1.3 (the two `scripts/` trees are deliberate
  copies; this PATCH bump carries no fix content change). The
  selftest grows the disjoint-compose and overlap-refuse cases,
  and `--unapply` deduplicates same-file journal entries so a
  composed install restores byte-identically. `fix.ds2.dead-
  triggers` remains the only fix and the pinned patched hash is
  unchanged.

## opcode-fuzz v0.3.1 (2026-10-07)

- **`opcode-fuzz` v0.3.1**: the recipe loop's first real drive.
  The full extract -> author -> pack -> run -> DARKRUN-diff loop
  works end to end: the swap-and-run synthesised its repro
  fixture, booted DS1 through the repro harness, and computed the
  world-state diff. The drive caught two latent tool bugs, both
  fixed: the synthesised fixture's TOML refused the DOS redirect
  path (`DSUN.EXE > d:\dsun.log` emitted as an unescaped basic
  string; now a single-quoted literal), and the factory
  DARKRUN.GFF pre-snapshot still looked under the retired
  `__support/save/` layout (now the canonical install file). The
  first probe (two `gpl byte inc GBYTE[100]` sentinels around a
  `gpl global ret`, swapped into boot candidate GPL-9) booted
  clean and returned an identical-file diff, which settles the
  probe design: VM-state sentinels do not surface in the
  world-state file, so recipes need a world-visible epilogue
  (a `gpl request 5` toggle whose visible-object record the world
  file carries) or a save-based diff. The recipe-format decision
  is settled on that evidence: the 15 unnamed gap opcodes are
  Custom-param and best-effort-refused by gpl-asm, so probes wait
  on one encoder feature (raw `db <hex>` emission), after which
  recipes are plain `.asm` files and `fuzz <opcode>` is a thin
  driver. recipes/README.md carries the drive record and the
  decision.

## darkfix-ds1 v0.1.2 (2026-10-07)

- **`darkfix-ds1` v0.1.2**: the Phase 9 sweep triage lands, and
  with it the first script repairs beyond the deadtrigger family.
  Every catalogued DS1 bug (known-bugs.md 3, ~25 entries) now
  carries a verdict with evidence (docs/reports/ds1-sweep-triage-2026-10-07.md):
  three FIXED, nine fix-candidates gated on chunk growth, a
  runtime capture, or a content decision, and the rest closed as
  engine-side or no-static-site with the proof. The new
  `fix.ds1.script-repairs` carries three same-length repairs with
  the deadtrigger safety design: the Lava Rifts hermit/ranger
  loop (the ranger-leave re-arm arms the HERMIT's entry 86,
  occluding the ranger's own registration; fixed by repointing to
  445; the duplicate Iron Necklace is the hermit give's drop
  fallback), the Linara conversation dead-end (GNUM55==2 routed
  to a one-line sub with no menu; repointed to the general menu
  209), and the final-battle stage-gate strand (the headline
  family's one proven faulty datum: the stage gate exits without
  re-arming when a stage is cleared inside its window, killing
  the chain; the fix arms the driver 239 directly, at the cost of
  the intended inter-stage pause). The fix ships DISABLED: spec 5
  allows one enabled fix per target file and 001-deadtriggers
  owns GPLDATA.GFF, so the manifest toggles (enable 002, disable
  001); the toggle path is proven to apply and unapply
  byte-identically and the 002-only patched hash is pinned in the
  fix doc. All bytes fingerprint-verified against the canonical
  install; the patched file re-disassembles 250/250 chunks
  aligned. The per-file composition question is flagged for
  Brandon: it needs a spec amendment, not an applier flag.

## ovr-map v0.3.6 (2026-10-07)

- **`ovr-map` v0.3.6**: the Mel-name adoption batch. Eleven new
  verified rows in `syms/ds2.toml` name the embedded Mel audio
  library end to end: `mel_error` (the fatal-error reporter, whose
  version string pins DS2's library at "Mel Real Mode Version
  2.2.7"), `mel_register_graphic_shutdown`, `mel_open_animation`,
  `mel_animation_manager` (the game-visible branch consumer: XMIDI
  callback values 1..0x22 switch the music branch, the RBRN
  follower), the branch pair `mel_break_loop_and_branch_to` /
  `mel_branch_to` (BreakLoop has zero static callers in the
  shipped image: retained API, unused, consistent with DS2
  carrying no RBRN), the wait pair `mel_measure_wait` /
  `mel_beat_wait`, and three data cells:
  `gmel_indirect_control_array` (ICA[0] = desired branch, ICA[0x7f]
  = the loop-break flag the NEXT events consume),
  `gmel_current_branch`, `gmel_branch_taken`. Ground truth: the
  DSO v1.0 client's own intact Mel layer, disassembled from
  `.dso-online/tools/mdark.bin` at the symbols.txt offsets (only
  AIL proper is stubbed there); all eleven carry `dso_source`.
  The catalogue now names 143 DS2 locations (135 verified, 14
  DSO-sourced). Evidence: docs/reports/port-digs-2026-10-07.md 1.

## darkfix-ds2 v0.1.1 (2026-10-07)

- **`darkfix-ds2` v0.1.1**: `fix.ds2.deadtriggers` grows from 27
  to 37 repointed rows. The 2026-10-07 correlation dig
  (docs/reports/port-digs-2026-10-07.md 2) closed ten of the twelve rows
  v0.1.0 left: the VA Headquarters tapestry look (-1922) to
  `GPL-163@1800`, attested by MAS-51 and the same target the
  sibling -1923 row already uses; two more shared-prop use rows to
  their regions' attested handlers (`GPL-30` to `GPL-45@1556` per
  GPL-40; `GPL-64` to `GPL-64@1` per GPL-74, the self-rearming
  shape the first round restored seven times); and the seven
  wizard-lab use-with rows in GPL-98 to `GPL-98@1`, whose entry
  immediate was already correct on every dead row (their alive
  twins in GPL-114 register the identical seven pairs, pair for
  pair in order, to exactly that entry; use-with edits are 4
  bytes, entry + chunk). The two remaining rows are closed with a
  proof, not a shrug: the -900 pickup rows (Tyr thief chase) have
  no handler candidate corpus-wide, so a pickup handler for that
  object is not in the shipped data. The dead-trigger sweep drops
  from 39 to exactly those 2; the patched file re-disassembles
  350/350 chunks aligned. The applier selftest pins the new
  patched `GPLDATA.GFF` hash and round-trips byte-identically.
  Upgrade note: the applier targets the canonical install, so a
  v0.1.0-patched install must `--unapply` (or reinstall from GOG)
  before applying v0.1.1.

## Mining completion (2026-10-06)

The static-mining campaign's data phase is complete: the
format-coverage gap list is empty, every chunk kind the corpus
carries is documented with offset-level evidence, and every named
RE hole from the mining prompt is resolved or closed as a written
negative. Ten GFF kinds left the gap list this batch; the
twenty-one kinds the corpus never ships are closed by a full
census. The dig record is docs/reports/port-digs-2026-10-06.md; the
highlights:

- **The DS2 spell system is a file** (`DATA`): 320 uniform 73-byte
  spell records (descriptor + 32-char long name + 9-char short
  name, ARMOR through the MONS summon placeholders) plus three
  auxiliary tables, shipped byte-identical from floppy 1.0 to GOG
  1.10 except exactly five bytes: the official patch's own data
  edit (PRAYER's descriptor byte 1 becomes 20; a broken XP
  progression repaired). A port can generate its spell table from
  the file.
- **DS1's music is adaptive at runtime** (`RBRN`): 63 branch-point
  tables (one per sequence kind for every track except the two
  short cues 7 and 17), driven by XMIDI controller 0x78 and
  followed by the Mel library embedded in DSUN.EXE ("Mel Real Mode
  Version 2.0.9b"). Every branched song is a FOR/NEXT loop the
  engine re-enters at the selected branch point. DS2 ships none:
  its music went redbook.
- **The music now converts to MIDI**: `tools/xmi2mid` turns every
  sequence chunk into standard MIDI plus a JSON sidecar carrying
  the branch tables and loop spans the classic public-domain
  xmi2mid flattens away. All 83 DS1 sequences and all 36
  floppy-tree DS2 sequences convert.
- **The digital-sfx frontier is enumerated**: 815 BVOC samples
  (499 at 8000 Hz, 316 at 10989 Hz, 1386.9 seconds, zero decode
  failures) extract to WAV through `tools/audio-extract`, and the
  cue sweep found 684 script call sites (251 DS1 / 433 DS2) naming
  which sound each script requests, with inline-string context.
- **Three named holes closed, one by disproving itself**: the
  steal/talk/give "permission lists" are the engine's GPL trigger
  registrations, reproducible as data; DS1 has no armour overlays
  at all (the paperdoll figure never changes on equip; gear lives
  in the 14 cells, so gear-on-figure rendering would be an
  invention); the bestiary's special-attack bytes are decoded
  engine enums on both sides (FIREBALL, breath weapons, the
  Mindflayer's mind blast, per-enum fire gates below half HP); and
  the combat block's "+8/+10/+12 derived stats" do not exist: the
  words are vestigial item-index slots the engine only ever clears,
  and the family once called "not statically reachable" is overlay
  46, now named function by function.
- **Saves and dead data are mapped**: GREQ is per-slot camera
  state, PREF's real byte layouts replace a wrong 14-byte claim,
  PLYL is a dead pre-CD playlist frozen into the resources (its
  nine songs are a subset of DJ.DAT's ten-song combat pool), and
  ALL is five engine-unreferenced digest tables whose creature
  summaries join our bestiary 352/352.
- **Twenty-one chunk kinds never shipped**: the census swept every
  container, archive tree, and zip member; FVOC/STXT/CMAP survive
  only as code constants inside DSUN.EXE, and the other eighteen
  leave no trace at all.

Documents in this release: docs/reports/port-digs-2026-10-06.md (the dig
record), docs/reference/audio-cues.md (the cue tables), docs/reference/format-coverage.md
(the zeroed gap list), and the extended docs/reference/file-formats.md,
docs/reference/object-formats.md, docs/reference/rules-tables.md, docs/catalogues/bestiary-ds1.md,
docs/catalogues/bestiary-ds2.md, docs/reference/spell-effects.md, docs/reference/combat-flow.md,
docs/reference/screen-flow.md, docs/reference/exploration-flow.md,
docs/reference/audio-routing.md, docs/reference/dso-symbols.md.

Every headline claim above was independently re-verified before
release: four claim-verifier passes re-ran the corpus counts,
re-decoded the cited bytes and tables, and re-executed the tools.
Nine secondary details they caught (a converter bug that failed 41
payloads, a sample-rate generalization, a pool off-by-one, two
miscounts, three offset slips, and a version bump that never
reached Cargo.toml) are corrected in this batch.
docs/reports/mining-complete.md, the final campaign record, follows in a
later batch together with the ear pass. The release post for this
batch (a per-document guide that tags and explains every mined
document above) is the GitHub Release for the tag
mining-completion-2026-10-06; its text also lives in the repo as
docs/reports/mining-release-post-2026-10-06.md.

## audio-extract v0.1.0 (2026-10-06)

- **audio-extract 0.1.0**: the audio frontier opens (mineout Phase
  A deliverable 1, the first new tool of the mining-completion
  push). It parses a GFF container's TOC (indexed and segmented
  chunk lists, mirroring gff-edit's parser) and dumps the audio
  chunk kinds: BVOC/FVOC decode to WAV through a Creative Voice
  block decoder, the *SEQ family dumps verbatim, and an inventory
  JSON records ids, offsets, sizes, sample rates, and durations.
  Its synthetic-GFF selftest needs no game files;
  `--selftest-corpus` asserts the measured DS1 invariants (skips
  without `.games/`). Its first full run reconciled every
  2026-09-04 coverage number exactly (815 BVOC, 63 GSEQ, 27 LSEQ,
  27 PSEQ, 6 CSEQ, 34 FSEQ across 120 containers) and added new
  facts: every sequence payload is a `FORM/XDIR` XMI directory;
  DS2's floppy release carries its music as 18 of GSEQ 1..20 plus
  17 of FSEQ 1..19 in RESFLOP.GFF while the GOG CD build replaced
  both with redbook OGGs; and the corpus holds 1386.9 seconds of
  digital audio across 815 samples, every one decoding cleanly
  (499 at 8000 Hz, 316 at 10989 Hz; all 8-bit mono). Alongside it,
  `scripts/audio-cue-sweep.py` sweeps `gpl-disasm --json` output
  for every `gpl sound` / `gpl music` instruction with its operand
  and the calling script's inline strings: the cue evidence
  docs/reference/audio-cues.md is written from (251 DS1 and 433 DS2 script
  call sites; `gpl music` confirmed never emitted). Both selftests
  are wired into the CI selftest block.

## xmi2mid v0.1.0 (2026-10-06)

- **xmi2mid 0.1.0**: the XMI-to-MIDI converter (mineout Phase A
  deliverable 2), branch-aware where the classic public-domain
  xmi2mid flattens. Each sequence payload becomes a format-0 SMF
  at 120 Hz (ticks map 1:1, note-ons resolved to real note-offs)
  plus a JSON sidecar carrying the RBRN branch table, FOR/NEXT
  loop spans, branch-select events, and TIMB patch lists, so a
  port's music director can reproduce the adaptive behaviour the
  Mel library runs (file-formats.md 5). All 83 DS1 sequences and
  all 36 floppy-tree DS2 sequences convert; branch counts match
  the dig's independent table (byte check corrected its track-8
  LSEQ/PSEQ entries to 6), and the floppy set is branch-free,
  matching the no-RBRN-in-DS2 finding. The conversion pinned two
  container quirks: shipped XDIRs declare their FORM size as
  covering only INFO, with CAT following as a sibling past the
  declared extent, and EVNT chunks may carry trailing pad bytes
  after the EOT meta (the decoder stops at EOT). Synthetic-payload
  selftest covering both quirks is wired into CI.

## gff-edit v0.6.3 (2026-10-06)

- **gff-edit 0.6.3** (catch-up: 0.6.1 and 0.6.2 shipped the same
  day, untagged; this entry covers all three): the chunk-kind
  catalogue grew by ten corpus kinds as their docs landed, and the
  format-coverage gap list reached zero. 0.6.1: `DATA` (the DS2
  spell-system data file) and `RNME` (region name), plus the `RDAT`
  description corrected to match the docs (per-region binary
  config, not names). 0.6.2: `MAP ` (the DS2 background tile grid,
  byte-verified across all 60 shipped chunks), `VECT` (the
  256-direction unit circle, decoded), `CMAT` (BMA-codec still
  containers), and `CPAL` (their per-still palettes). 0.6.3:
  `PLYL` (the dead DS2 combat playlist, unreferenced by any
  binary), `ALL ` (object-database digest tables in OBJEX.GFF,
  engine-unreferenced, bestiary-joining), `GREQ` (per-save-slot
  view state, id = slot + 1), and `PREF` (preferences state, 11 B
  DS1 / 9 B DS2, correcting the old 14-byte claim). No parsing
  changes in any of the three; the suite passes and the shipped
  binary self-reports 0.6.3.

## ovr-map v0.3.5 (2026-10-06)

- **ovr-map 0.3.5**: the symbol catalogue grows by twelve
  verified DS1 rows from the capability/trigger digs (the
  capability mask builder and walker, evidence in
  docs/reports/port-digs-2026-09-21.md 2; the GPL script entry, executor,
  opcode dispatcher, and the seven trigger-table plumbing
  functions: sorted inserts, link-in, allocator, remove-head, and
  both flush stages, evidence in docs/reports/port-digs-2026-10-06.md 3).
  All twelve are resident and verified; DS1 takes no DSO names
  (wrong codebase heritage), so the rows are descriptive with the
  digs as their evidence chain. The release also carries the
  September corrections the catalogue had been waiting on: five
  existing rows move to corrected addresses (DS1 load_resource to
  0x29ea4 via the segtab byte-offset reading, DS1 overlay_manager
  to 0x3be27, DS2 load_resource to 0x2e69b, DS2 overlay_manager to
  0x40544, DS2 save_record_writer to 0x08e3) and the README's
  overlay-descriptor notes are corrected (relocation count is in
  bytes; the stub's fifth byte is reserved). Names render in
  `--disasm`, `--verify`, and `--callgraph` with `--syms`.

## release packaging (2026-09-15)

- **release packaging**: `tools/build-release.sh` ships: the zip
  builder promised in `docs/reference/patch-workflow.md` §7 since Phase 6.
  It stages the flattened tree spec.md §4 defines (manifest.toml,
  VERSION, apply.py, darkfix/, fixes/, the player README), gates
  the stage through the real fix-contract checks, a compile pass,
  the staged applier's `--selftest`, and a direct-CLI manifest
  discovery check, then writes a deterministic
  `darkfix-dsN-v<version>.zip` (fixed entry timestamps, so
  rebuilding an unchanged tree is byte-identical). Building it
  caught a real ship-blocker: the v0.1.0 tag's `apply.py` resolved
  its patch root one directory above the zip layout, so the
  release zip could never find its own manifest. The
  `darkfix-ds1-v0.1.0` GitHub Release now carries its zip asset,
  built with the script: the tagged tree plus that one
  manifest-discovery fix in `apply.py`, verified end to end from
  the extracted zip (selftest, apply, verify, status, unapply
  byte-identical against copies of the real install files). A
  `release zip` workflow builds and attaches the zip
  automatically on every future `darkfix-ds*-v*` tag (manual
  dispatch with a tag input covers a release that already
  exists), kept outside the push/PR CI path.


## darkfix-ds1 v0.1.1 (2026-09-15)

- **`darkfix-ds1` v0.1.1**: the hardened applier ships to players
  (PATCH bump; no fix content changes). Interrupted applies are
  recoverable: the journal is written pending before the first
  write and completed after the last, so a crash mid-write no
  longer strands a half-apply: the next apply refuses with a
  pending-journal message, `--unapply` restores every file the
  interrupted run reached from `darkfix-backup/` (leaving files
  it never reached and clearing stray staged `.darkfix-tmp`
  files), and the mismatch errors name the backup directory as
  the manual route. Two enabled fixes sharing one target are
  refused at check time with an explicit error. On top of that
  batch, this release adds the 2026-09-15 hardening: journal
  writes go through the same staged tmp + atomic rename as
  targets (a torn journal that blocks both apply and unapply is
  no longer writable), a torn-journal error names the
  delete-the-journal remedy when no backup exists, an
  all-disabled manifest is refused instead of writing an empty
  journal `--unapply` could never consume, and `--status`
  reports INTERRUPTED for a pending journal instead of
  "applied". `apply.py --selftest` runs 46 checks, all green.
  The same applier, copied, boots `darkfix-ds2` v0.1.0.

## gpl-disasm v0.8.1 (2026-09-15)

- **`gpl-disasm` v0.8.1**: the dead-trigger sweep's census was
  undercounting both games, and had been since it shipped. The
  sweep's trigger table keyed `gpl pickupitemtrigger`, but the
  catalogue's real mnemonic for opcode 0x6C is `gpl pickup
  itemtrigger` (with the space), so every pickup trigger went
  unswept; and the use-with row's handler entry offset was read
  from parameter 0 (a NAME operand) instead of parameter 2, so
  every use-with row was skipped as unresolvable. The corrected
  census: DS2 1,915 registrations / 39 dead (was 1,741 / 30),
  DS1 1,539 / 6 (the dead count unchanged: the six rows
  `fix.ds1.deadtriggers` repaired remain the complete DS1 set).
  Selftest covers both shapes.

## gpl-asm v0.9.2 (2026-09-15)

- **`gpl-asm` v0.9.2**: `pack_compressed_string` refuses non-ASCII
  string payloads instead of silently mangling them. The 7-bit
  packed-string format cannot carry bytes >= 0x80 (its decoder can
  never produce one), but the packer pushed `value.bytes()` through
  a `& 0x7F` mask, so one accented character in a hand-authored
  string would have emitted wrong symbols with no error. A
  non-ASCII payload is now a loud `NonAsciiString` error that
  writes nothing, and the text parser's length estimator counts
  bytes to match the packer exactly. The module headers and error
  strings also stop stamping long-dead versions (`v0.1.0 encoder
  foundation`, `not supported in v0.1.1`): they describe what the
  crate ships today. Two new unit tests; 600/600 corpus round-trip
  unchanged.

## verify-install v0.3.1 (2026-09-15)

- **`verify-install` v0.3.1**: `--repair` never overwrites its own
  backup. A second repair run against changed bytes used to
  `shutil.copy2` straight over `__verify-install-backup/<path>`,
  destroying the only copy of the pre-repair originals; it now
  refuses with an error naming `--rollback` as the way out
  (files restored before the refusal stay reversible). The tool
  grows a `--selftest` flag (the repo's Python test idiom)
  covering the clobber guard and the skipped-file path.

## exe-patch v0.1.1 (2026-09-15)

- **`exe-patch` v0.1.1**: resident-region edits get the straddle
  check the overlay format requires. An edit anchored below the
  resident image's end whose length crossed into the FBOV overlay
  header was classified `resident` with no error; it is now flagged
  and refused (`off < image_end < off + n`), like the segment
  straddle refusal always did. Selftest case added on the
  synthetic fixture.

## opends v0.1.1 (2026-09-15)

- **`opends` v0.1.1**: `opends extract` works. It dispatched to
  `gff-cat bulk-extract`, a subcommand gff-cat has never had, so
  every invocation failed; it now dispatches the real surface,
  `gff-cat extract <file> --all -o <dir>`, with a unit test
  pinning the argument shape.

## darkfix-ds2 v0.1.0 (2026-09-15)

- **`darkfix-ds2` v0.1.0**: **the first Wake of the Ravager fix
  ships.** `fix.ds2.deadtriggers` repoints 27 of the 39 dead
  trigger registrations the corrected sweep counts in DS2's
  `GPLDATA.GFF`. All 39 pointed at entry 1 of `GPL-24`, the
  shared NPC-chatter library's deliberate no-op: 37 trigger
  registrations across the corpus target exactly that entry, and
  the repointed 27 are later or interleaved no-op
  re-registrations sitting beside alive handlers for the same
  objects (the occlusion shape `fix.ds1.deadtriggers` repaired in
  Shattered Lands). Each row returns to its object's own working
  handler: 24 repoint within their own chunk (18 of them the
  shared prop object -2975 across 13 region scripts; the rest,
  the Tyr/Silt Giants attack trio -418/-209/-406 and the VA
  Headquarters, Crypt, and forest look rows -1923/-2994/-445,
  land on that region's own alive handler for the object), and 3
  repoint across chunks to the handler the region's own
  registrations attest (Jann's talk pair to `GPL-69@1` per
  MAS-59; the forest attack row -146 to `GPL-29@1229` per
  MAS-1). Under either registration semantics the fix is a no-op
  or a restoration; it cannot regress. 12 of the 39 rows stay: no
  statically provable handler (two pickup rows on -900, one look
  on -1922, two use rows on -2975, seven use-with rows in
  GPL-98). Proof: the patched file re-disassembles 350/350
  chunks aligned with the sweep dropping 39 dead to exactly the
  12 left; the applier selftest's real-install cycle pins the
  patched `GPLDATA.GFF` hash and round-trips byte-identically
  (46 checks); the `repro --diff` capture
  (`bugs/ds2-deadtriggers/`) passes both legs with identical
  DARKRUN world-state fingerprints, and the scene-level
  behavioral proof rides the played-save sessions (roadmap
  gate). This release also bootstraps `ds2-patch/scripts/` with
  the proven DS1 applier, copied per patch (2026-09-15 decision)
  and carrying every applier hardening from the 09-13 batch and
  this blitz from day one.

## gpl-asm v0.9.1 (2026-09-13)

- **`gpl-asm` v0.9.1**: `--patch` no longer silently corrupts hex
  byte strings that carry a stray `0x`. The parser stripped the
  prefix anywhere in the string, so `bytes_old = "120x34"` parsed
  as `1234` and fingerprint-checked against the wrong bytes. A
  `0x` prefix is now accepted only at the start of a
  whitespace-separated group (`0xDE 0xAD` still parses; a
  mid-string `0x` fails loudly as bad hex). Regression-tested in
  the assembler's unit suite.

## darkfix-ds1 v0.1.0, ovr-map v0.3.4, region-render v0.8.0 (2026-09-10/11)

- **`darkfix-ds1` v0.1.0**: **the first real fix ships.**
  `fix.ds1.deadtriggers` repoints the four static dead-trigger
  registrations in `GPLDATA.GFF` from the emptied
  `GPL-200@0x909` handler (a single orphan `gpl exit gpl` byte)
  to each object's own working handler: the portcullis guard's
  combat registration (-255) returns to `GPL-200@0x33b`, the
  queen's-chamber creatures' look registrations (-2263, -1209)
  return to `GPL-203@0x389`, and the wyvern-scene creature's
  look registration (-2248) returns to `GPL-41` entry 1. Each
  occluding re-registration now re-registers the same working
  handler, so the fix restores the pre-registration behavior if
  the engine keeps last registrations and changes nothing if it
  keeps first: it cannot regress either semantics. This is the
  concrete DS1 instance of the community's "enemies refuse to
  engage" class (Darkhold endgame, regions 30/31). Eleven bytes
  change across three chunks; chunk lengths are untouched. The
  two further dead registrations that name their object through
  the runtime variable `GNAME[39]` are deliberately left: no
  static analysis can pin their object, and their stub is
  already inert. Authoring ran the full data-surface pipeline
  (extract via `gff-edit`, label-anchored `gpl-asm --patch`,
  reinsert via `gff-cat replace`); the shipped EDITS are the
  verified bytes at absolute offsets, fingerprint-checked by
  the applier. Proof: re-disassembly of the patched file keeps
  all 250 chunks aligned with only the two GNAME[39] rows left
  on the dead-trigger sweep (down from six); `apply.py
  --selftest` gains a real-install cycle that pins the patched
  GPLDATA.GFF hash and round-trips byte-identically; the
  `repro --diff` capture (`bugs/ds1-deadtriggers/`) passes both
  legs with identical DARKRUN world-state fingerprints. The
  in-game scene confirmation rides the played-save sessions
  (roadmap gate).

- **`ovr-map` v0.3.4**: the Ghidra pipeline runs end to end for
  the first time, and the run fixed the three bugs that were
  hiding behind the OSGi outage. (1) `--ghidra-rename`'s
  generated Java never compiled: the emitted
  `space.getAddress(linear >> 4, linear & 0xf)` passed longs to
  the `(int, int)` overload; the generator now emits an int
  cast. (2) The same generated row loop split the ROWS pool on
  `|` instead of `;`, so the first real execution died with
  `ArrayIndexOutOfBounds` at f[3]; it now splits on the row
  joiner, and a new rename-script selftest locks both the
  joiner and the six-fields-per-row invariant. (3) The
  checked-in `ghidra/OvrExport.java` had an unclosed header
  comment and has never compiled; fixed. With those in, the
  full documented recipe (import + analysis + OvrMap +
  OvrRename + OvrExport) ran clean on both games: DS1 52
  overlay blocks / 935 labelled entry stubs / 130 of 130
  catalogue rows applied / 1,670 functions exported to TSV;
  DS2 49 / 854 / 132 rows in the same session. re-tooling.md
  records the OSGi layer's recovery (root cause never pinned;
  the manual-javac syntax check stays, and is what caught all
  three bugs) and adds the copy-OvrExport-to-a-dot-free-dir
  step the recipe was missing.

- **`tools/region-render/` v0.8.0**: **the animated palette
  ships.** `--animate-palette` emits the frame sequence with the
  palette rotated per the cycle pump decoded from `DSUN.EXE`
  (docs/reference/dsun-exe-re.md 4.5.5-4.5.6): a `PaletteCycle` of 16
  8-byte records (flags, reload, counter, first, count), one
  rendered frame = one pump pass, active ranges rotating toward
  higher indices with the range's last colour wrapping to its
  first slot. Default registration is DS1's decoded boot-time
  set (four `StartCycle` calls: colours 1-5, 6-10, 11-15,
  240-248, all delay 2; a full rotation of the slowest range is
  the default 18-frame sequence). The flag composes with
  `--animate-entities` and `--gif`; `--frame-count` now works in
  either animated mode. DS2's cycle-registration init site is
  still undecoded, so DS2 regions approximate with the DS1
  ranges (documented). Library additions: `PaletteCycle`,
  `CycleRecord`, `rotate_palette_range`,
  `RegionMap::write_png_frame_with_palette`; regression tests
  cover the rotate semantics, the delay-counter firing
  schedule, the DS1 default set, and per-frame PLTE output.
  Also repairs the README palette-precedence table (it predated
  the v0.5.0 preset flag and the CPAL:200-first fallback).

## 2026-09-06 hardening batch: save-inspect v0.9.6, ovr-map v0.3.1-0.3.3, gpl-disasm v0.7.0/0.8.0, image-extract v0.5.0, repro v0.5.0, exe-patch v0.1.0

- **`tools/save-inspect/` v0.9.6**: **SAVE/1 decoded**, and
  the semantic differ gains game-scoped hypothesis rows.
  SAVE/1 is the party/NPC actor record array dumped whole:
  DS1 320 records x 32 bytes, DS2 320 x 37 (the exact 0x25
  stride of the DGROUP:0x67bb array from the region-change
  dossier); populated slots = the current party, unfilled
  slots 0xFF; the word at record +1 is the actor's index into
  the visible-object array. That array is **SAVE/7**:
  1050 x 8 bytes in both games. The decode arbitrates the
  dossier's competing readings: the region-change sweep's
  di=5..319 walks actor slots, not region ids (retraction
  recorded in engine-quirks entry 12). The differ's rows may
  now carry `game = "ds1"|"ds2"` (a `--game` flag scopes
  them), so DS1's 32-byte rows can never mis-annotate DS2
  diffs. New rows: SAVE/1 both games (probable), SAVE/7
  (probable). Remaining inside an actor record (position,
  facing, sprite, HP...): the card-A play-session pairs fill
  the map.

- **`ovr-map` v0.3.3**: the colour-cycle registration is
  found and catalogued. `vga_start_cycle` (DS1 `0x28707` /
  DS2 `0x2cee7`) and `vga_stop_cycle` (DS1 `0x2873f` /
  DS2 `0x2cf1f`) sit in the pump's own segment (base file
  `0x28380` DS1 / `0x2cb60` DS2, segment `0x22f8` / `0x2796`
  pre-relocation), bodies byte-identical across games.
  `StartCycle(slot, first, count, delay)` fills a cycle-table
  record and arms it (flags=3); `StopCycle` disarms. Exactly
  four far-calls to `StartCycle` exist in DS1, all in one
  boot-time init sequence, registering ranges 1-5, 6-10,
  11-15 and 240-248 with delay 2: **DS1 colour cycling is
  four fixed global ranges active from boot; there is no
  per-region cycle configuration**. That closes the
  region-render animated-palette question (docs/reference/dsun-exe-re.md
  4.5.6) and completes the "first named consumers" box.
  Catalogue: 130 DS1 / 132 DS2 rows.

- **`tools/gpl-disasm/` v0.8.0** ships
  **`scripts/dead-trigger-sweep.py`**: the dead-trigger sweep.
  Entity trigger registrations decode as (entry_offset,
  handler_chunk_id, NAME(-object)); the sweep checks every
  handler: MISSING (no such chunk), TRIVIAL (the entry offset
  holds only exit/ret: the handler was stubbed out),
  OFFSET-PAST-END, or ALIVE, with the noorderstrigger -> chunk
  0 sentinel counted separately as intentional. DS1: 1449
  registrations, 6 dead, and the dead ones cluster: five
  looktriggers plus one attacktrigger (objects NAME(-255),
  -2263, -1209, -2248; registered by GPL-195/203/41) all
  target GPL-200 entry 0x909, which holds only `gpl exit gpl`
  -> a stubbed actor handler, the concrete instance of the
  community's "enemies refuse to engage" class. DS2: 30 dead
  (GPL-24@0x1 looktriggers and siblings). `--selftest` covers
  the verdicts on a synthetic corpus.

- **`tools/gpl-disasm/` v0.7.0** ships
  **`scripts/global-state-sweep.py`**: the dangling-state
  sweep. It consumes `gpl-disasm --all --json` dumps and
  classifies every global-variable reference (gflag/gnum/
  gbignum/gstring) as a read or a write (`gpl load variable`
  writes its destination; compound-assign mnemonics count as
  read+write; everything else reads), then reports three
  bands: DANGLING (written, never read), SELF-CONTAINED (read
  only by chunks that also write it: the measured form of the
  DS2 railhead-switch class), and READ-NEVER-WRITTEN (dead
  checks). Validated on DS2: the railhead family shows up
  self-contained, and the measurement sharpened the dossier's
  claim (the flags ARE read for the UP/DOWN status print, just
  never outside their own chunk). DS1 yields 35 dangling
  globals; the standout is GF[395], written 19 times by 13
  region masters and never read anywhere. `--selftest` covers
  the classifier on synthetic instructions plus an end-to-end
  synthetic dump.

- **`tools/image-extract/` v0.5.0** ships **animated GIF
  export**: `--gif` (with `--frames-all`) bundles a chunk's
  decoded frames into `<KIND>-<ID>.gif` inside the output
  directory by shelling out to `ffmpeg`, using the same
  two-pass palettegen/paletteuse pipeline as `region-render
  --gif` (`dither=none`, so pixel-art colours stay exact);
  `--gif-fps` sets the frame rate (default 8). No new crates:
  the encoder decision went to the ffmpeg shell-out, the same
  route the backlog box predicted, so the stdlib/Rust dep
  rules stay untouched. The frame PNGs are kept alongside the
  GIF. Regression test drives the identical two-pass encode
  over lib-written frames and asserts the GIF signature,
  skipped when ffmpeg is absent (the corpus-test pattern).
  Proven end to end on RESOURCE.GFF ICON 100 (2 frames ->
  valid GIF89a). APNG stays deferred; ffmpeg's `-f apng`
  muxer is the named route if wanted.

- **`ovr-map` v0.3.2**: the symbol catalogue gains the VGA
  colour-cycle family, located and decoded 2026-09-06
  (docs/reference/dsun-exe-re.md 4.5.5): `vga_color_cycle_pump` (DS1
  `0x287fc` / DS2 `0x2cfdc`, instruction streams identical),
  `vga_write_palette_range` (DS1 `0x28894` / DS2 `0x2d074`,
  bodies byte-identical; the entry was previously quoted as
  `0x288a4` in prose, corrected by the pump's own near-call),
  and `vga_read_palette_range` (DS1 `0x288c4` / DS2
  `0x2d0a4`), all verified on port-IO + call-target evidence.
  Catalogue now 128 DS1 / 130 DS2 rows. The decode itself: the
  pump walks 16 records of 8 bytes (flags, reload, counter,
  first colour, count), reads each range back from the DAC,
  rotates it by one toward higher indices, and writes it
  back; the registration source that fills the records per
  region is the named next unit.

- **`ds1-patch/` + `docs/cookbook/`: Phase 6 prep** (docs, no
  version bump). The `ds1-patch` README gains a real
  player-facing install section: Windows-first steps with the
  `py` launcher, Linux/macOS equivalent, what gets backed up,
  `--unapply`/`--verify`/`--status`, and the hash-mismatch
  refusal explained. Platform proof recorded: the full
  apply -> status -> unapply cycle ran under Wine 11.0 with
  Windows CPython 3.12.10 (embeddable) against a scratch copy
  of the real DS1 `DSUN.EXE` on 2026-09-06; unapply restored
  byte-identically, zero applier changes needed. Real-Windows
  run and the dependency stance (§5.20) stay Brandon's.
  `docs/cookbook/author-first-darkfix.md` is new as the
  eight-step skeleton (pick, fixture, characterize, locate,
  author, prove with `repro --diff`, package, release), worked
  examples pending the first real fix.

- **`tools/repro/` v0.5.0** ships **`--diff` differential
  capture**, promoted from the backlog because it is the
  Phase 6 fix's proof. One invocation runs the fixture twice
  against the same budget: baseline (fixture as-is) and
  patched (a patch directory staged over the C: overlay after
  the fixture's own setup, same relative paths, install never
  written), both video-recorded, then writes
  `diff-report.json`: per-run verdict + reasons, video path,
  the overlay `DARKRUN.GFF` sha256 (world state at end of
  run), and the D: sentinel listing, plus a delta block
  (verdict change, DARKRUN differs, sentinels unique to
  either side). Exit codes are verdict-shaped: 0 only for FIX
  CONFIRMED (baseline FAIL, patched PASS); 1 for
  REGRESSION-SHAPED and NO VERDICT DELTA; 2 harness errors.
  Both scratch trees are retained under the state root for
  post-mortem. The DOSBox-free parts (patch staging, report
  shape, delta semantics, fixture loading) have a new
  `--selftest`.

- **`tools/exe-patch/` v0.1.0** is new: the Phase 5.7 EXE
  patch authoring surface, the EXE half of what `gpl-asm
  --patch` does for bytecode. Patch scripts address sites as
  `ovr:SEG+OFF`, a curated symbol name (+ N), or a raw file
  offset, resolved against the real segment map by consuming
  `ovr-map --json` (one FBOV descriptor-walk implementation;
  the schema stays shape-shared with the bytecode patch
  format). Every edit carries a mandatory `bytes_old`
  fingerprint; `--verify` fails a site that drifts, straddles
  a segment payload boundary, or lands in the inter-segment
  padding (or the FBOV header, or past EOF), and overlapping
  edits are refused. The in-place-only rule is now
  enforceable: a length-changing `bytes_new` is a hard error
  quoting the one-inserted-byte-shifts-every-payload reason,
  and the output length is re-asserted before write. The
  round-trip proof ships as `--selftest`: on a synthetic
  Borland-overlaid fixture (parsed by the real ovr-map) and
  the real binaries when present, a no-op applies
  byte-identically, an edit plus its inverse restores exactly,
  and an off-by-one past a payload end is rejected. `--asm`
  assembles 16-bit x86 via `nasm -f bin`, because the
  documented `pwn asm` fallback was confirmed first and fails
  on pwntools 4.15 (`Invalid arch/bits combination: i386/16`);
  the selftest round-trips it against `ndisasm -b 16`, and
  docs/reference/re-tooling.md carries the correction. Scripts may
  declare `game = "ds1"|"ds2"` to hash-gate the target
  against the canonical GOG 1.10 manifest.

- **`ovr-map` v0.3.1**: corrects the DS2 symbol catalogue's
  `overlay_manager` row from file `0x4aff0` to `0x404c4`,
  confidence raised probable -> verified. The 2026-09-05
  decode proved `0x4aff0` holds a null descriptor (`CD 3F 00
  00` + zero payload) plus manager data (the 'VDISK FAKE'
  string, the segment-translation table at `0x4b088`), while
  the real INT 3Fh handler at `0x404c4` reads the trap
  frame's entry offset and dispatches into the stub region
  (iret at `0x405a9`). Docs were corrected on 2026-09-05;
  the catalogue row is what `--disasm` / `--callgraph` /
  `--verify` render, so every DS2 session now reports the
  handler at the address that actually runs. `--selftest`
  green on both games; the old address resolves to no name.

## The first per-tool tags: ovr-map v0.3.0, save-inspect v0.9.5 (2026-09-04)

- **`save-inspect` v0.9.5**: the DARKRUN SAVE semantic
  differ. `scripts/save-semantic-diff.py` diffs two
  DARKRUN-shape GFFs, clusters the byte differences per SAVE
  chunk, and annotates each cluster from the new
  `syms/save-fields.toml` field-hypotheses catalogue (kind +
  id + byte range, record-array aware): a cluster reads as
  "record 2 field+0x22: combat stats[6] [verified]" instead
  of raw offsets. Uncovered clusters print as UNKNOWN (the
  next RE target); confirmed findings become TOML rows, so
  play-session diffs accumulate understanding in the
  catalogue. Seed rows carry only existing knowledge (the
  verified SAVE/5 + SAVE/6 layouts from ds1-party-edit and
  the README's one-save speculation rows).

- **`ovr-map` v0.3.0**: the Phase 5.6.0 investigatory-tooling
  release. The curated **EXE symbol catalogue**
  (`syms/<game>.toml`: name, segment, offset, evidence,
  confidence, optional `dso_source`; curation rule in the
  header) gives discovered names a home for the first time,
  seeded with the two verified `load_resource` rows (DS1
  `0x58b4`, DS2 `0x692b`) and the probable overlay-manager
  bodies (`0x466e0` / `0x4aff0`). The new `--syms` loader
  renders those names in `--verify`, `--disasm` and
  `--callgraph`, validates loudly (bad segment, bad
  confidence, offset past segment end), and `--selftest`
  now checks the catalogues too. `--ghidra-rename` generates
  the catalogue-driven bulk-rename script, pairing with the
  checked-in `ghidra/OvrExport.java` TSV export; the
  headless recipe in `docs/reference/dsun-exe-re.md` 7 is corrected
  (dot-free script paths) and the import + persistence half
  is re-proven with the analyzed DS1 project kept under
  `scratch/ghidra_project/` (script execution is blocked by
  a host-side Ghidra OSGi breakage, documented with evidence
  and a manual-javac workaround check). New
  `scripts/propose-exe-symbols.py` (the DSO-import stub,
  replaced and renamed; the old same-filename-in-two-tools
  collision is gone): `--census` resolves overlay far-calls
  to exact `seg:off` targets (DS1 4,953 sites / 760
  candidates; DS2 5,111 / 746; 36 / 35 prologue-confirmed),
  breaking out survey 3.3's segment-base keying as the
  coarser count and carrying the overlay-relocation caveat;
  `--strings` finds the `gpldisk.c` anchor and reproduces
  the corrected DSO prefix census (Save 12, Combat 6,
  Region 0); `--anchors` renders curated rows into
  catalogue format. Proposals are review input; the script
  never writes `syms/`. `scripts/diff-official.py` is
  promoted to the cluster-annotated official-patch differ:
  signature-checked segment pairing (19 of 44 changed
  segments verified), per-cluster file offsets in both
  binaries, nearest-stub anchoring, before/after ndisasm
  excerpts; first read found SSI repointing an overlaid
  `load_resource` call in segment 16 (`0128:04a1` to
  `0128:04ab`). Riders: the nine hardcoded `/home/bdkl`
  corpus-test paths are portable now (`CARGO_MANIFEST_DIR`
  roots, `$HOME` for the Wine installs), and `ds2-patch/`
  has its `VERSION` (0.0.1) and `manifest.toml` (canonical
  GOG 1.10 `DSUN.EXE` hash, empty fix list).

## 2026-08: the binary side opens (ovr-map v0.1.0/0.2.0, gpl-asm v0.9.0, darkfix-ds1 v0.0.1)

- **`docs/reference/dsun-exe-survey.md`** is new: a whole-binary measured
  survey of both engines, the exploration half of Phase 5.6.
  Method: `ovr-map` as a library plus byte-pattern scans over
  both `DSUN.EXE`s and the archive's floppy-1.0 comparison
  binary. Findings: (1) overlay code makes zero DOS/BIOS
  calls (92,948 / 94,837 disassembled instructions; the only
  exceptions are three decode-suspect DS2 sites), so the
  resident image is the OS-service layer entire; (2) overlays
  reach resident code through only ~340 distinct functions
  (4,865 / 5,067 direct far-call sites) - naming that set is
  the highest-value next RE pass and the right first target
  for DSO symbol shape-matching; (3) the Borland overlay
  manager body is located (DS1 `0x466e0`, DS2 `0x4aff0`, the
  only `INT 3Fh` outside the stub region); (4) the FOURCC
  push census weights the chunk vocabulary by runtime load
  frequency (`BMP` 47+38 pushes; `APFM`, `RDFF`, the
  button/edit-box GUI families next) and surfaces three types
  absent from `file-formats.md` (`RGTP`, `PREF`, `GREQ`); (5) source-file
  breadcrumbs survive: `gpldisk.c` (the save/region module),
  "Failed Uncompress in Loadgamefromdisk" (saves are stored
  compressed), and a DS1 string cluster anchoring the
  region-change code Phase 7 needs; (6) the official-patch
  delta is measured after all: the CD 1.0 base (hash-matched
  against the `install-variants.md` record and staged
  dev-side) diffs against GOG 1.10 as 5 identical overlay
  segments, 44 changed, 117,566 differing bytes, with
  fix-sized localized clusters in segments 0, 5, 8, 9, 16,
  36 - SSI's own bug sites, enumerable; (7) DS2's MZ header
  size is `0x5200` (previously unrecorded). Two same-day
  corrections are recorded in the survey: an earlier "diff
  blocked" verdict compared only against the floppy line
  (a different product build), and an earlier "20 undocumented
  chunk types" claim was checked against `file-formats.md` and
  reduced to three. `dsun-exe-re.md` §5 carries an item-by-item
  pointer; the Phase 5.6 official-patch-diffing checkbox is
  updated with the measurement.

- **`ds1-patch/` (darkfix-ds1) v0.0.1** is new: the darkfix
  distribution format and applier, the first Phase 6 deliverable.
  `manifest.toml` (schema v1, spec.md §4) declares the target
  game, the canonical GOG 1.10 hashes of every file a fix
  touches, and the ordered fix list with on/off state.
  `scripts/apply.py` verifies those hashes before touching
  anything (refusing an already-patched or non-1.10 install),
  backs up originals to `darkfix-backup/`, applies each enabled
  fix, writes a `darkfix-applied.json` journal, and `--unapply`
  restores byte-identically from backup after re-verifying every
  backup hash. `scripts/darkfix/patcher.py` is the engine:
  fingerprint-checked same-length byte edits (in-place only; a
  length change shifts every following overlay payload), GFF
  chunk replacement via `gff-cat replace`, backup, and journal.
  `fix.ds1.noop` proves the shape per the roadmap: it applies,
  verifies, and unapplies a copy of the real `DSUN.EXE`
  byte-identically. `apply.py --selftest` runs the whole cycle
  in temp dirs plus the refusal paths (tampered target, wrong
  site fingerprint, overlapping edits). Validated end-to-end on a
  throwaway copy of the DS1 install and against the canonical
  hash manifest via `--check-all` (57 matched, 0 mismatched);
  the pristine install was never written. Still open from the
  same roadmap checkbox: proving the applier under Wine and a
  real fix to ship.

- **`tools/ovr-map/` v0.2.0** closes Phase 5.5 with `--ghidra`: emits a
  self-contained Ghidra script that creates one overlay memory block per
  segment at its correct base, fills it from the file, and labels all
  935 (DS1) / 854 (DS2) entry stubs, plus the matching stub in the
  resident image so a caller's far call reads as a name. Ghidra's MZ
  loader maps only the resident image, so without this the overlay area
  is simply absent from the program.

  Verified headless against Ghidra 12.1.2, not just generated: 52 blocks,
  935 labels, and `ovr04_042e` reads `55 8b ec 83 ec 0e`, the dispatcher
  prologue documented in `docs/reference/dsun-exe-re.md` §3.1.

  Four things the headless runs taught, all now in the tool README.
  The script is **Java**, because Ghidra 12 dropped Jython and Python
  scripts now require a PyGhidra/jpype install, which is a poor ask for a
  public toolkit. Ghidra's MZ loader **already** selects
  `x86:LE:16:Real Mode`, so the earlier "set the language manually"
  guidance only applies to raw-binary imports. ⚠ An overlay block lives in
  its **own address space**, so addresses inside it must derive from
  `block.getStart()`; labelling through the default space silently lands
  in `ram:` on unrelated bytes instead of erroring, which is exactly how
  the first working-looking run was wrong. ⚠ Segment bases are allocated
  **consecutively rather than on a fixed stride**, because a
  0x1000-paragraph stride overflows the 16-bit segment range at segment
  57; the layout is validated and errors if it will not fit.

- **`tools/ovr-map/` v0.1.0** is new: the executable's overlay map
  (Phase 5.5). Parses the MZ header, the `FBOV` header, the 32-byte
  Borland overlay descriptors and their 5-byte `INT 3Fh` entry stubs,
  and turns `DSUN.EXE` from a blob you hex-search into a segmented,
  addressable artifact. Stdlib-only single-file Python, matching the
  other Python tools. Modes: default summary, `--json` full map,
  `--verify <offset>` (segment, segment-local offset, nearest preceding
  entry), `--disasm <seg>` (shells to `ndisasm -b 16` at the segment's
  real base, entry stubs labelled), `--callgraph`, and `--selftest`.

  Two things make a naive parse wrong, and both cost a pass during
  development. `exeinfo` does **not** point at the descriptor table; it
  points at a block of 8-byte records followed by the overlay's own
  filename (`darkcd.exe` in DS1), and the table starts after that. And a
  stub whose `entry_offset` is 0 is byte-identical to a descriptor
  prefix (DS1 has one at `0x46fd5`, inside the palette dispatcher's own
  segment), so any heuristic that sniffs for the next descriptor
  miscounts. The explicit stub count at descriptor `+0x0c` is what makes
  the walk deterministic. Zero-size descriptors are legitimate empty
  overlay slots (DS1 has 6) and must not terminate the chain.

  `--callgraph` filters far-call candidates against the MZ relocation
  table, since a real `9A off:2 seg:2` has its segment word fixed up at
  load time. It reports coverage rather than implying completeness: only
  12.3% (DS1) and 14.2% (DS2) of stubs have a direct caller, and a stub
  absent from the edge list is not evidence it is unreachable.

  ⚠ **Corrects the Phase 5.5 measurements.** The roadmap's figures came
  from a throwaway parser that is one segment short in each binary. The
  shipped parser finds **DS1 52 segments / 935 entry stubs / 93.13%** and
  **DS2 49 / 854 / 93.39%**, against the recorded 51 / 934 / 92.5% and
  48 / 852 / 92.8%. Three independent checks say the tool is right: it
  reproduces the §3.5 worked example exactly (segment range
  `0x56490..0x56be0`, stub `0x46fd0`, `cs:0x042e`, flagged an entry
  point); the descriptor chain terminates precisely where the
  `Borland C++` copyright string begins; and `--callgraph` reproduces all
  four recorded edge figures unchanged (DS1 210 edges / 115 stubs with a
  direct caller, DS2 216 / 121), which is consistent because the extra
  segment carries a single stub that has no direct caller. The roadmap
  table is corrected in the same commit.

- **`tools/gpl-asm/` v0.9.0** ships label-relative `--patch`
  addressing: `at = "label_0x0042 + 3"` and `at = "<name> + N"`
  (names resolved from `syms/functions.toml`, with `--syms` /
  `--no-syms` mirroring the gpl-disasm CLI). The resolver
  disassembles the target chunk and requires the base to be a
  real block leader there, so a patch cannot silently address
  into the wrong chunk; ambiguous names are a hard error, and
  the `bytes_old` fingerprint stays mandatory for both
  addressing forms. Exactly one of `at` / `at_offset` per edit;
  v0.8.0 absolute-offset scripts keep working unchanged. New
  synthetic-chunk integration suite (8 tests, no `.games/`
  dependency) plus 9 parser/resolver unit tests; corpus
  round-trip stays 600 / 600. This removes hand-counted byte
  offsets from darkfix authoring, the Phase 6 soft-blocker.

## 2026-06-10: dialog-extract v0.7.1, gpl-asm v0.8.1

- **`tools/dialog-extract/` v0.7.1** adds the missing
  `from typing import Any` (six annotation sites used `Any`
  unimported; harmless under deferred annotation evaluation
  until something introspects those annotations at runtime,
  then a `NameError`).

- **`tools/gpl-asm/` v0.8.1** fixes the text parser's byte-length
  accounting, which made `cargo test` fail in debug builds (the
  "known-flaky debug_assert_eq in lib.rs:91" caveat; it was a real
  bug, not flakiness). Three estimate-vs-encoder mismatches in
  `parse.rs`, none of which affected encoded bytes (the corpus
  round-trip was byte-identical throughout), only the
  reconstructed `DisasmResult.total_bytes`:
  - **RetVal + nested `gpl_search`**: `expression_byte_len`
    dropped `inner_raw_tail` and counted params past `[0]` that
    the encoder never writes.
  - **Top-level `gpl_search`**: `instruction_length` counted
    params past `[0]` whose bytes already live inside `raw_tail`
    (double-count).
  - **`gpl_setrecord`**: the encoder writes the access_complex
    body with no leading dispatch byte, but the estimate charged
    one per `ComplexAccess` token.
  - **Test hardening**: `text_roundtrip` now asserts
    `parsed.total_bytes == src.len()` per chunk, so estimate
    drift fails in release builds too (encoded-bytes equality
    cannot catch it, and the `encode()` check is debug-only).
  - Also collapses a nested `if` in `bin/gpl-asm.rs` (clippy).


  helper script). Modder-driven experimentation surface for
  DS1 party edits. Operates directly on
  `~/.wine/.../Dark Sun/DARKRUN.GFF` AND `SAVE01.SAV` together
  (engine loads from SAVE01; both need the same edits to
  survive a reload). Subcommands: `list`, `show <pc>`,
  `edit <pc> --hp / --max-hp / --psp / --max-psp / --xp /
  --str / --dex / --con / --int / --wis / --cha /
  --weapon-dice / --weapon-sides / --weapon-bonus`,
  `restore`. PC resolution by index (0..3) or name substring
  ("Gerakis"). Auto-backup to
  `<file>.bak.ds1-party-edit.<unix_ts>` on every edit.
  `--dry-run` to preview.

## 2026-05-18: Phase 5 tools mature (save editing, the assembler, atlas, fuzz)

- **SAVE-chunk decode discoveries** (v0.7.0 follow-on):
  - **DARKRUN.GFF SAVE-5** = array of DS1 combat sub-blocks
    (58 bytes each), one per party PC in display order.
    Format matches libgff's `ds1_combat_t` exactly: stats at
    record offset 34..39, name at 40..57.
  - **DARKRUN.GFF SAVE-6** = array of DS1 character sub-blocks
    (71-72 bytes each), same order as SAVE-5. Holds the
    engine-authoritative copy of stats, plus the weapon
    damage fields (`num_dice` / `num_sides` / `num_bonuses`)
    the engine uses for combat. Editing stats in SAVE-5 only
    updates the display; the engine's combat math reads
    SAVE-6.
  - **SAVE01.SAV** is byte-identical to DARKRUN.GFF at save
    time. Engine reads SAVE01 on load; DARKRUN tracks live
    state during play. Edits must hit both files to survive
    a reload (the `ds1-party-edit.py` script does this
    automatically).
  - **Stats above the 2e exceptional-strength table**
    (anything > 25 roughly) hit out-of-range in the engine's
    damage-bonus lookup → returns +0 damage bonus. Setting
    STR 99 with cached weapon `1d1` = 1 damage per hit.
    Better godmode path: bump `num_dice` / `num_sides` /
    `num_bonuses` in the character sub-block instead.

- **`tools/save-inspect/` v0.9.4** fixes a DS1 bug in
  `give-item`: chain-continuation items use `from = 1` in DS1
  but `from = 2` in DS2. v0.9.3 hardcoded `from = 2`. Caught
  on smoking against Brandon's actual played DS1 save
  (`~/.wine/.../Dark Sun/CHARSAVE.GFF`; 8 PCs starting with
  T'kir'taap).
  - **Fix**: `give-item` now copies the `from` value from an
    existing chain-continuation item in the same PC, so the
    correct convention falls out per-save. If the PC has NO
    chain-continuation items (every chain is a single head),
    refuses with a clear message (use a PC with multi-item
    chains instead).
  - **Smoke**: Aticus (PC 1) had 5 items; gave him a 6th
    (id -1023 cloned from Lanthazar's loadout); round-trip
    `all_chunks_ok=True, file_bytes_equal=True`; list-items
    shows the new item at slot 5.
  - This makes DS1 the right test bed for `give-item`'s
    real-DOSBox verification. Brandon's
    `~/.wine/.../Dark Sun 2/CHARSAVE.GFF` isn't connected to
    a working DS2 install (his DS2 playthrough used
    `repro.py --play` sessions instead).

- **`tools/save-inspect/` v0.9.3** ships **`give-item`** with
  chain-invariant validation. The append path I deferred in
  v0.9.2 now lands, after empirical RE of the item linked-list
  conventions inside CHAR records. **The save's round-trip
  identity stays intact after the edit** (`roundtrip
  all_chunks_ok=True, file_bytes_equal=True`), which is the
  strongest pre-DOSBox correctness signal we have. Brandon's
  actual test is loading the patched save and confirming the
  new item is visible.
  - **Conventions RE'd from comparing CHAR-29 (5 items) and
    CHAR-30 (27 items) in the DS2 factory CHARSAVE.GFF**:
    - Items form a linked list via
      `rdff_header.index <-> decoded.next`
    - **Chain HEAD**: `load_action = 2`, `blocknum = 0`,
      `from = 16/17/4` (variable; relates to chain semantics
      we haven't isolated)
    - **Chain CONTINUATION**: `load_action = 4`, `from = 2`,
      `type = 1`, `blocknum = sub_block_index - 1`
    - `decoded.next = 9999` terminates a chain
    - `combat.blocknum = total_sub_blocks - 1` (excludes
      terminator)
    - `terminator.blocknum = combat.blocknum`
  - **`give-item <save> --pc N --item-id X --quantity Q
    [--charges C]`** extends the PC's LAST chain by one item:
    1. Allocates a fresh `rdff_header.index` (= max existing
       + 1)
    2. Patches the previous tail's `next` from 9999 to the
       new index
    3. Inserts a new chain-continuation item with `next =
       9999` (becoming the new tail)
    4. Bumps `combat.blocknum` and `terminator.blocknum`
    5. Validates chain invariants (no duplicate indexes,
       every `next` resolves, heads == tails) BEFORE writing
  - **Refuses to apply** when:
    - The PC has no items (no template to copy)
    - The last item's chain isn't terminated at 9999 (chain
      already broken; refuse to make it worse)
    - The index space is exhausted (max = 0xFFFF)
    - Chain validation fails post-edit (invariant-violating
      edit never lands on disk)
  - **`--dry-run`** previews the planned edit + validation.
  - **Smoke**: factory DS2 CHARSAVE → give Anathea
    (PC 1, 27 items) a `--item-id -99 --quantity 5` →
    chain validates, file written, round-trip
    `all_chunks_ok=True, file_bytes_equal=True`, list-items
    shows 28 items with the new one at slot 27.
  - **Bootstrap loop now has two paths**: `edit-item` for
    safe in-place edits (preferred when an empty slot exists)
    and `give-item` for chunk-growth append (when a PC
    genuinely runs out of slots, or for testing the chain-
    append path).

- **`tools/save-inspect/` v0.9.2** ships **`find-empty-slots`**
  + the bootstrap-items cookbook entry. Closes the modder-
  altitude loop for items without needing the riskier
  `give-item` (chunk-growth) path.
  - **`find-empty-slots <save>`**: scans every PC's inventory,
    reports slots with `quantity = 0`. Those are safe `edit-
    item` swap targets: modifying them doesn't displace any
    item the player is actually carrying. Brandon's DS2 played
    save: 87 empty slots across the 19 records, plenty for the
    bootstrap loop.
  - **`docs/cookbook/bootstrap-items.md`** is the second
    cookbook entry. Walks through the full loop: find empty
    slot → set candidate id → load DOSBox → observe → record
    in `items.toml`. Real DS2 commands; real id (`-746`); real
    rollback via the `.bak.<mtime>` snapshot.
  - **Brief on `give-item`'s deferral**: empirically inspecting
    Anathea's 27-item inventory in factory vs played (turns out
    identical; she's a starter NPC) shows items are a
    **linked list** via `rdff_header.index ↔ decoded.next`:

    ```
    Slot 0: header.index=331, next=33
    Slot 1: header.index=33,  next=281    ← chain step
    Slot 2: header.index=281, next=54     ← chain step
    ...
    Slot 7: ..., next=9999                ← terminator
    Slot 8: header.index=313, next=...    ← NEW chain head
    ```

    Multiple chains per PC, probably per slot-kind or per-pack
    (`pack_index` field, mostly `9999` but one Anathea slot
    has `518`). Safe `give-item` requires:
    1. Identify which chain to extend
    2. Allocate a fresh `rdff_header.index` (currently unused)
    3. Patch the chain's previous tail's `next` from 9999 to
       our new index
    4. Insert the new item with `next = 9999`

    Doable but more RE than I want without a corruption
    canary. `find-empty-slots + edit-item` covers the
    bootstrap loop without it. Promoting `give-item` when a
    PC genuinely runs out of empty slots becomes the forcing
    function.

- **`tools/save-inspect/` v0.9.1** adds the **edit half** of the
  modder-altitude surface: `edit-pc` and `edit-item`. Pairs
  with v0.9.0's `list-pcs` / `list-items` discovery commands.
  Brandon: "we have a saved game; if we can add items by a
  reference we have four character inventories we can fill."
  - **`edit-pc <save> --pc N`** with short flags for the
    high-leverage fields:

        --hp N --psp N --max-hp N --max-psp N --xp N
        --str N --dex N --con N --int N --wis N --cha N

    Each flag writes the right sub-block (combat for current
    hp/psp/stats; character for max-* and xp). Stats write to
    BOTH combat.stats and character.stats so the values stay
    consistent (the engine reads from both at different times).
    `--dry-run` previews; backup-before-write to
    `<file>.bak.<mtime>`; `--no-backup` opts out.
  - **`edit-item <save> --pc N --slot K`** with short flags:

        --item-id X --quantity Q --charges C --value V

    Overwrites an existing inventory slot in place (no chunk
    growth; safe). Same backup + dry-run conventions. Opens
    the bootstrap loop for `syms/items.toml`: pick a spare
    slot, set --item-id to a candidate, load in DOSBox, see
    what shows up, tag it.
  - **`docs/cookbook/edit-pc-hp.md`** is the first cookbook
    entry I've actually written instead of promised. Real
    commands against Brandon's DS2 played save (Ar'Anda PC 15
    at 34/57 HP); real before/after; documented caveats
    (derived fields, class changes, DS1 vs DS2). The
    walkthrough takes about 60 seconds end-to-end.
  - **Smoke**: copied factory DS2 CHARSAVE.GFF; edited Caron
    (PC 0) HP 21 → 999, max-HP 21 → 999, STR/CON 17 → 18,
    verified via list-pcs that the values stuck.
  - **What still doesn't ship**: `give-item` (append a new
    inventory slot): needs RE of the `rdff_header.index` and
    `item.next` chaining conventions; deferred to v0.9.2+.
    `edit-item` covers the bootstrap-catalogue use case
    without the chunk-growth complexity.
  - **No new external deps**.

- **`tools/save-inspect/` v0.9.0** opens the modder-altitude
  discovery surface: `list-pcs` and `list-items`. First piece
  of the "no more JSON-edit-by-hand" pivot Brandon called out;
  the high-level fields above the v0.8.0 raw-JSON write path.
  - **`list-pcs <save>`** enumerates every CHAR record in the
    save with PC index, CHAR id, name, current/max HP, current/
    max PSP, current XP, and inventory count. Sorted by record
    order; the PC index is the `--pc N` handle every other
    PC-targeted command consumes.

    ```
    $ list-pcs CHARSAVE.GFF
    19 PC(s):
      PC  CHAR  Name             HP/Max  PSP/Max     XP  Items
      15    50  Ar'Anda          34/57  162/202  1400000  11
      18    53  Terrannus        88/113  11/91   2475000  10
      ...
    ```

  - **`list-items <save> --pc N`** lists one PC's inventory.
    Each row shows item slot index, raw `id`, quantity, charges,
    slot kind (`ARM`/`AMMO`/`HAND0`/etc.), and a name lookup
    from a new `syms/items.toml` catalogue. The catalogue ships
    empty by design; the bootstrap is Brandon's idea
    (2026-05-18):
    1. Run `list-items` to see the raw ids in your save
    2. Load the save in DOSBox; observe what each slot actually
       contains in the inventory screen
    3. Add rows to `syms/items.toml` (`id = -746, name = "Iron
       Sword"`)
    4. Re-run `list-items`; the name column populates
  - **`syms/items.toml`** scaffold + curation rule header.
    Per-game-agnostic by default; an `applies_to = ["ds2"]`
    field handles game-specific clashes when they surface.
  - Both subcommands `--json` for tooling.
  - Verified against both Brandon's played saves:
    - DS1 `~/.wine/.../Dark Sun/CHARSAVE.GFF`: 8 PCs
      (T'kir'taap, Aticus, Lanthazar, Garn, etc.)
    - DS2 `~/.wine/.../Dark Sun 2/CHARSAVE.GFF`: 19 records
      including the high-XP played party (Ar'Anda 1.4M XP,
      Terrannus 2.4M XP) with full 27-item inventories.
  - No new external deps (stdlib `tomllib` for the catalogue).
  - Next: `edit-pc` (high-leverage hp/psp/stat/xp edits via
    short flags) + `give-item` (open the bootstrap loop) +
    `docs/cookbook/edit-pc-hp.md` walkthrough.

- **`tools/region-render/` v0.7.1** fixes entity-sprite vertical
  orientation. Brandon caught it visually on both DS1 outdoor
  RGN02 and DS2 dungeon RGN033: NPCs and creatures rendered
  upside-down while tiles, walls, and furniture stayed correct.
  - **Root cause**: `image-extract`'s `decode_frame` produces
    sprites with the orientation that's right for ICON / WALL /
    TILE chunks (libgff's `create_ds1_rgba` flip is correct for
    those), but entity sprites in BOTH SEGOBJEX (DS1) and OBJEX
    (DS2) need the inverse orientation.
  - **Fix**: new `WallSprite::flip_vertical()` helper; applied
    once at each entity-load site (non-animated + animated
    paths). Walls and tiles unchanged.
  - Verified by direct ASCII-dump comparison of one SEGOBJEX
    entity decoded both ways (`head at top` only matches when
    the libgff flip is undone for entity sprites).
  - All 6 lib tests + corpus tests still pass.
  - Atlas rebuild on the corpus succeeds (DS1 33 regions, DS2
    20 regions); ready for Brandon to eyeball.

- **`tools/region-render/` v0.7.0** ships **animated GIF
  output**. Closes the B-tier sprint. `--animate-entities`
  already emits a numbered PNG sequence (v0.6.0); v0.7.0 adds
  `--gif` to bundle that sequence into a single shareable GIF
  via `ffmpeg`.

  ```sh
  region-render RGN02.GFF --palette-preset ds1-pink \
      --animate-entities --frame-count 8 \
      --gif --gif-fps 8 -o rgn02.gif
  # wrote rgn02.gif (1438763 bytes, 8 fps); frames stay in
  # rgn02-frames/ alongside
  ```

  Two-pass ffmpeg pipeline (palettegen + paletteuse with
  `dither=none`) so pixel-art colour fidelity stays clean.
  Default 8 fps; `--gif-fps N` overrides. Palette intermediate
  parks in `$TMPDIR` and is cleaned up after encode. Stderr
  from ffmpeg captured (surfaced only on encode failure) so the
  image2 demuxer's harmless sequence-pattern warning doesn't
  clutter the output.

  Per-frame PNGs land in a sibling `<output-stem>-frames/`
  directory so the user can keep them around (for sprite
  editing) or delete after.

  Text annotations (`--annotate` entity-name overlays + region-
  id labels) skipped from v0.7.0: no in-tree Rust font
  available without a new dep. Land in v0.7.1 once we pick
  between embedding a bitmap font const, a small font crate, or
  the SVG-sidecar route.

  ffmpeg detected via a stdlib-only `$PATH` lookup (no `which`
  crate dep; reused the umbrella `opends` crate's pattern).
  Missing ffmpeg surfaces as a clear error message pointing
  to the install command.

- **`tools/gpl-asm/` v0.8.0** ships **declarative patch-script
  mode** (`gpl-asm --patch fix.patch chunk.bin -o new.bin`).
  B-tier item; the authoring surface darkfix patches will use
  once Phase 6 starts. Offset-based MVP; label-relative
  addressing (`at = "label_0x42 + 3"`) lands in v0.8.1.
  - **Patch TOML schema**:

    ```toml
    [[edit]]
    at_offset = 0x000B
    bytes_old = "54"
    bytes_new = "55"
    reason = "off-by-one in flag check"
    ```

    Hex strings accept `"01"`, `"0x01"`, `"01 02 03"` (spaces
    allowed). `at_offset` accepts decimal or TOML's hex form.
    `bytes_old` and `bytes_new` must be the same length
    (offset edits don't grow or shrink the chunk).
  - **bytes_old fingerprint verification**: the patcher refuses
    to apply if the original bytes at `at_offset` don't match.
    Protects against applying the wrong patch to the wrong
    chunk:

    ```
    Error: edit[0]: bytes_old fingerprint mismatch at offset 0x17
      expected: 99
      actual:   4f
      (refusing to apply; bytes_old verifies the patch targets the right chunk)
    ```
  - **`--dry-run`** reports what would change without writing.
  - **End-to-end smoke**: extracted DS1 GPLDATA GPL/1, wrote a
    two-edit patch (one no-op fingerprint check + one
    deliberate byte flip), ran dry-run + real apply, verified
    the byte changed.
  - **What v0.8.0 doesn't ship**: label-relative addressing
    (`at = "label_0x42 + 3"`) needs the disassembly context to
    resolve; v0.8.1 will pull that in. Snippet library
    (`%include`-able common idioms) is v0.8.x+ once the patch
    workflow has more shape.
  - **No new test failures**; existing 48 lib + 2 corpus tests
    pass at release.
  - **Toml dep added** to gpl-asm's `Cargo.toml` (workspace
    `toml = "0.8"`, already pre-approved for format I/O per
    spec §7a; same dep gpl-disasm uses for `syms/*.toml`).

- **`tools/gff-edit/` v0.6.0** ships **`gff-cat what <kind>
  <id>`**: per-chunk describer that combines the kind purpose
  (from KIND_CATALOGUE), chunk size, chunk-specific facts
  (bitmap dimensions, text preview), and a next-step pointer to
  the right tool. The "I have this chunk, what do I do with it?"
  answer in one command.

  ```
  $ gff-cat what RESOURCE.GFF BMP 3007
  BMP  id=3007  (9998 bytes)
    purpose: Bitmap, one or more frames.
    bitmap: 1 frame(s)
    frame 0 size: 320 x 200
    next step: `image-extract RESOURCE.GFF --kind BMP --id 3007 -o sprite.png`
  ```

  Dispatch by FOURCC family: bitmap kinds point at
  `image-extract`; `GPL `/`MAS ` at `gpl-disasm`;
  `TEXT`/`ETME`/`MERR`/`NAME`/`SPIN` show a text preview and
  point at `gff-cat dump-text`; save-record kinds
  (`CHAR`/`SAVE`/`STXT`/`PSIN`/`PSST`/`SPST`/`CACT`/`PREF`/
  `GREQ`/`ETAB`) point at `save-inspect`; `RMAP`/`GMAP` point
  at `region-render`. Kinds without a tool match still get the
  KIND_CATALOGUE purpose line.

  Pure-Rust facts only (no pulling tool-specific decoders as
  deps); the previews are best-effort from the chunk's header
  bytes.

  **Segmented-type GffBuilder** (deferred from v0.5.0) stays
  deferred to v0.6.1+. The use case (modders building GFFs from
  scratch with segmented chunks) is rare; sprite mods and save
  edits all work on existing GFFs which the v0.3.0 replace
  path covers. Promoting the segmented build only when a
  consumer needs it.

- **`tools/verify-install/` v0.3.0** ships **`--rollback`** and
  **`--summary`**. First of the B-tier ships from the human-
  friendliness sprint plan; small but useful both ways.
  - **`--rollback`** restores every file under
    `<install>/__verify-install-backup/` to its original
    location and removes the backup dir. The inverse of
    v0.2.0's `--repair`. Pairs with `--dry-run` to preview
    what would be restored. No-op (with a clear message) if
    no backup dir exists.
  - **`--summary`** emits a one-line plain-English status
    instead of the full hash-by-hash table. For the
    common-case modder running `verify-install` out of habit:
    "is my install in shape; yes / no; what to do." Pluralises
    properly ("1 mismatched file" not "1 mismatched files").
    Frames the next-step advice (`--repair`, `--rollback`,
    `--show-extras`) so the user doesn't have to remember which
    flag does what.

    ```
    $ verify-install --game ds1 --summary
    Your Dark Sun: Shattered Lands install matches the canonical
    GOG hash manifest. 111 extras (probably saves / DOSBox
    config / DSUN.LOG). 17 runtime-state files skipped by policy.
      (57 files matched, no mismatches, no missing files.)
    ```

- **`tools/opcode-fuzz/` v0.3.0** ships **`boot-chunks`** (the
  discovery half of the long-promised fuzz loop) plus a
  forward-looking **`recipes/`** scaffold. Item #9 of the
  human-friendliness sprint; the inherited S10 from yesterday
  with three of its four dependencies now landed
  (`save-inspect v0.7.0` + `v0.8.0`, `repro v0.4.0`,
  `gff-edit v0.5.0` builder).
  - **`opcode-fuzz boot-chunks <gff>`**: drives `gpl-disasm
    --global-cfg --json` and reports per-chunk
    `inbound_calls` counts. Chunks with **zero inbound
    `gpl global sub` edges** are entry points the engine
    must dispatch directly (since nobody else does), so
    they're the safest swap target for fuzz runs. Output is
    JSON with `boot_candidates` + `most_called` arrays plus a
    stderr summary line.
    - DS1 GPLDATA: 129 boot candidates out of 250 chunks
      (587 edges).
    - DS2 GPLDATA: 196 boot candidates out of 350 chunks
      (797 edges).
    - DS1's most-called chunk is GPL/74 (169 inbound calls);
      DS2's is GPL/27 (218 inbound calls). Those are engine
      utility / helper functions the toolkit can curate names
      for once the role is RE'd.
  - **`recipes/` scaffold** with a README documenting the
    intended recipe format and the reasons it's not active
    yet. The `fuzz <opcode>` subcommand needs either a
    short-form preprocessor in opcode-fuzz or a `gpl-asm
    v0.8.0` extension that accepts mnemonic-only input
    (today's gpl-asm requires the full `<offset> <byte>
    <mnemonic>` listing format). Recipe-driven `fuzz` ships
    in v0.3.1+ once that format settles.
  - **Existing v0.2.0 subcommands** (`extract`, `pack`,
    `roundtrip`, `run`) unchanged. Corpus round-trip stays at
    250 / 250 byte-identical on DS1 GPLDATA.
  - **No `fuzz` subcommand in v0.3.0**. Scope-cut for honesty:
    a half-functional fuzz would mislead more than it'd help.
    The discovery half (boot-chunks) ships now; the recipe-
    execution half waits.

- **`tools/repro/` v0.4.0** ships **scheduled keystrokes**
  (ydotool) and **video capture** (ffmpeg). Item #8 of the
  human-friendliness sprint; the deferred S9 from yesterday's
  plan with Brandon's deps approved 2026-05-17. Unblocks the
  deterministic-execution half of `opcode-fuzz v0.3.0`'s
  automated discovery loop and any future "click through this
  menu, then trigger the bug" fixture.
  - **`[[trigger.keystrokes]]` schema** in `bug.toml`:

    ```toml
    [[trigger.keystrokes]]
    at_seconds = 8
    send = "Return"            # KEY_ENTER

    [[trigger.keystrokes]]
    at_seconds = 12
    send = "type:dsun"         # type a string

    [[trigger.keystrokes]]
    at_seconds = 15
    send = "16:1 16:0"          # raw scancode pairs
    ```

    Friendly aliases for `Return` / `Enter` / `space` /
    `Escape` / `Esc` / `Tab`; `type:<string>` for arbitrary
    typed input; raw `<code>:<state> <code>:<state>` pairs
    for arbitrary scancodes. The scheduler runs as a daemon
    thread; keystrokes that miss their window log to
    `<scratch>/automation.log` but never abort the run.
  - **`[expected].record_video`** flag enables `ffmpeg -f
    x11grab` capture to `<scratch>/repro.mp4`. Picks up
    `$DISPLAY` automatically; XWayland surfaces (which
    DOSBox-Staging produces by default on GNOME-Wayland) are
    visible to x11grab, so no Wayland-native screencast
    portal is needed. Encoded as libx264 yuv420p 24fps mute
    with the `veryfast` preset. ffmpeg gets `SIGINT` at
    DOSBox-exit so the MP4 finalises cleanly.
  - **Graceful degradation**. The harness probes `ydotool`
    and `ffmpeg` on `$PATH`. Missing dependency logs a
    warning to `automation.log` and skips that automation
    surface; the bug run still completes. Modders without
    ydotool installed still get the v0.3.0 functionality.
  - **`automation.log`** captures every keystroke's
    `+<elapsed>s <args> -> <result>` line and the recorder's
    lifecycle. Useful for debugging timing issues
    independently of `dosbox.log`.
  - **`BugFixture.keystrokes` + `BugFixture.record_video`**
    dataclass fields default to `[]` and `False`
    respectively, so existing fixtures (`ds1-smoke`,
    `ds2-smoke`) keep their v0.3.0 behaviour without
    modification.
  - **README walkthrough** for the one-time `dnf install
    ydotool` + `systemctl --user enable --now ydotoold`
    setup. Notes that group / udev rules may require a
    logout + back-in to take effect.

- **`tools/atlas/` v0.1.1** fixes DS1 region rendering. v0.1.0
  inherited `region-render`'s default `--palette-preset
  ds1-rust` (CPAL:200), which flattens every DS1 region into
  one rusty-red colour family and loses vegetation / sand /
  water distinctions (the engine's per-region palette routine
  isn't fully RE'd yet; see `docs/reference/dsun-exe-re.md` §4.5). v0.1.1
  detects DS1 regions by stem length (`RGN??` = DS1, `RGN???`
  = DS2) and passes `--palette-preset ds1-pink` (PAL :1000)
  for DS1 only. Terrain types are now visually distinct. DS2
  unchanged (uses inline per-region palettes correctly).
  Pink off-camera void is a known cosmetic quirk pending the
  per-region palette RE.

- **`tools/atlas/` v0.1.0** (new crate). Item #7 of the
  human-friendliness sprint: the static-HTML site generator.
  Drives the existing tools as subprocesses and produces a
  browsable directory of HTML pages. The first "open the whole
  game and look around" surface on the toolkit.
  - **One subcommand**: `atlas build --games-dir DIR -o OUT`.
    Auto-detects game installs by presence of `DSUN.EXE` (one
    subdir per game, or a single game install).
  - **Three sections per game**:
    - **Sprite gallery**: `image-extract --all` drives every
      BMP / PORT / ICON / BMAP / OMAP / TILE chunk in
      `RESOURCE.GFF` into PNG; one paginated grid page per
      game (`sprites-RESOURCE.html`).
    - **Region maps**: `region-render` drives every `RGN*.GFF`
      into a PNG; one inline-image page per game
      (`regions.html`).
    - **Dialog browser**: drives `dialog-extract --format
      html` against `GPLDATA.GFF` and threads the cross-
      section nav bar into the output.
  - **Cross-section nav** carried through every page; root
    `index.html` links to per-game indexes; per-game indexes
    link to each section. Static; opens via `file://`; no
    JavaScript.
  - **Tool discovery** mirrors the umbrella `opends` crate:
    `target/release/` > `target/debug/` > `$PATH`; Python
    tools resolve to `tools/<crate>/<script>.py` and invoke
    via `python3`. Missing tools print a warning and skip
    that section gracefully.
  - **Smoke against the corpus**: 1685 sprites (DS1 649 +
    DS2 1036), 53 region maps (DS1 33 + DS2 20), 2 dialog
    browsers. Full site ~92 MB on disk.
  - **Stdlib-only Python**; no template engine, no third-
    party deps. CSS is a single embedded string injected
    into every page. Templating uses Python f-strings.
  - **No tests**. v0.1.0 is mostly subprocess plumbing; the
    smoke is the corpus-build above. Failed builds surface
    per-section warnings instead of crashing.
  - **Out of v0.1.0 scope**: cross-references between
    sections, search, save inspector, GPL chunk index,
    per-frame sprite animation. Each is a v0.2.0 candidate.

- **`tools/dialog-extract/` v0.7.0** ships **`--format
  transcript`** (per-NPC plain-text dialog listing) and
  **`--format html`** (single-file static HTML browser).
  Item #6 of the human-friendliness sprint. v0.1.0 - v0.6.0
  shipped the structured JSON dialog tree; v0.7.0 closes the
  loop with human-readable surfaces a player or writer-curious
  modder can actually read.
  - **`--format transcript`** emits a markdown-style per-chunk
    listing: header naming the chunk + speaker, indented body
    of every dialog string in source order. DS1 GPLDATA
    produces an 18349-line transcript covering 215 chunks /
    17699 strings.

    ```
    ## GPL-1: Iniya
      (DS1 starting cell-block; the imprisoned mage NPC.)

      Iniya: Free! Finally free! I will destroy you all! Ha ha ha!
      Iniya: Please help me. I was betrayed and locked in my own dungeon.
      ...
    ```

  - **`--format html`** emits a single static HTML page with
    embedded CSS, collapsible `<details>` per chunk, colour-
    coded unresolved strings. Works opened directly via
    `file://`; no JavaScript, no external assets. The on-ramp
    to the `atlas` tool's dialog browser. DS1 GPLDATA full
    output: 1.9 MB.
  - **`syms/speakers.toml`** curated catalogue: maps GPL
    chunk id to NPC name. Loaded by the transcript / HTML
    emitters; missing rows fall back to `"GPL chunk N"`.
    v0.7.0 ships with one verified entry (Iniya, DS1 GPL
    chunk 1; sourced from gpl-disasm's curated function entry)
    and grows organically.
  - **`--format json`** (default) stays unchanged for back-
    compat with v0.6.0 consumers (`opends find`,
    `opcode-fuzz`).
  - **Bug fix**: render_transcript previously crashed on a
    null `value` from unresolved strings (`'NoneType' has no
    attribute 'strip'`). Handled gracefully.

- **`tools/save-inspect/` v0.8.0** ships the **write path**:
  `save-edit` takes a JSON edit, re-encodes every chunk, and
  writes a patched GFF. Item #5 of the human-friendliness
  sprint and the first true end-to-end mod workflow on the
  toolkit (decode → edit field → encode → game-compatible
  output).
  - **`save-edit` subcommand**:

    ```sh
    save-inspect.py CHARSAVE.GFF -o save.json
    # ... edit save.json (e.g. bump combat.hp from 54 to 999) ...
    save-inspect.py save-edit save.json CHARSAVE.GFF -o patched.gff
    ```

    Backup-before-write (`<output>.bak.<mtime>`), `--dry-run`
    mode, `--no-backup` opt-out. Refuses to add or remove
    chunks (count must match the original).
  - **`roundtrip` subcommand**: built-in regression check.
    Decodes every chunk, re-encodes, asserts byte-identical;
    exit 0 if every chunk round-trips, exit 1 if any fail.
    Corpus result: **27 / 27** chunks for DS1 CHARSAVE,
    **98 / 98** for DS2 CHARSAVE, **1 / 1** for the factory
    DARKSAVE, **63 / 63** for Brandon's played DS1
    DARKRUN.GFF. **100% chunk-level byte-identity across
    every save in the corpus.**
  - **Encoders for every existing decoder branch**:
    `_encode_combat` / `_encode_combat_ds2` (combat
    sub-block, 58 / 49 bytes), `_encode_character` /
    `_encode_character_ds2` (71-72 / 66 bytes),
    `_encode_item` (21 / 23 bytes), `_encode_stats`,
    `_encode_saving_throw`, plus chunk-level paths for
    CHAR / PSIN / PSST / TEXT / STXT / SAVE / ETME / ETAB.
    Mechanical inverse of each `_decode_X`; same field
    ordering and pack format.
  - **Pure-Python GFF writer** (`write_gff`). Inverse of
    `parse_gff` for indexed-only files: 28-byte header,
    contiguous chunk-data area starting at offset 28,
    TOC at the end with type list and per-chunk
    `(id, offset, length)`. File-level output is smaller
    than the original (the original carries 1.6 KB of
    pre-allocated gap space between chunks; the writer
    packs contiguously). Engine-equivalent; gaps are
    layout-only.
  - **Round-trip fidelity fixes**:
    - **Combat name field**: real saves leave non-zero
      garbage in the name field's trailing padding bytes
      (the engine doesn't always zero the buffer between
      writes). The decoder now captures `_name_raw_hex`
      alongside `name`; the encoder prefers the raw hex
      so round-trip stays byte-identical. When the user
      edits `name` and deletes `_name_raw_hex`, the
      encoder falls back to null-padded encoding (clean,
      not byte-identical-with-original, still
      engine-valid).
    - **Item decoder truncation**: DS1's 21-byte items
      truncate at the 2-byte `priority` field (1 byte
      left at pos 20). The decoder now captures that
      trailing byte in `_trailing_hex` so the encoder
      can re-emit it. Same fix shape for any future
      decoder that returns early on truncation.
    - **Opaque-chunk full-bytes capture**: `SAVE`,
      `ETAB`, `SPST`, `CACT`, `PREF`, `GREQ` decoders
      now also emit `_raw_bytes_hex` (full bytes)
      alongside the truncated `raw_hex` preview. The
      preview stays for human readability; the full
      hex is what the encoder uses so chunks bigger
      than the 128-byte preview cap round-trip
      correctly. Necessary because DARKRUN SAVE chunks
      hit 10 KB.
  - **End-to-end smoke**: edit CHAR-36 combat.hp from 54
    to 999 via the JSON, run save-edit, re-decode the
    patched GFF: hp = 999 in the output. The first true
    mod workflow on the toolkit.

- **`tools/save-inspect/` v0.7.0** ships SAVE-chunk
  structural decoding plus a `save-diff` subcommand for
  empirical world-state RE. Item #4 of the human-friendliness
  sprint; inherits S8's scope (DARKRUN-side decode) from
  yesterday's plan with the realistic ceiling: schema is
  empirically incomplete, so v0.7.0 surfaces what's locked
  (chunk-id-keyed shape; u16 scalars in the 2-byte family)
  and leaves the body as opaque hex with the per-game tag
  `_format: ds1_save_chunk`. DS2's wire format probably
  matches but we have no played DS2 sample to verify; the
  tag is updated once that data exists.
  - **Four new decoder branches in `decode_chunk`**: `SAVE`
    (per-region world state inside DARKRUN.GFF; ~60 per
    save), `STXT` (the save name, e.g. the "FUCK" save;
    null-terminated ASCII padded to chunk length), `ETAB`
    (the engine entity table; 10 KB allocation, mostly zero
    in fresh saves; opaque hex + leading-zero-byte
    fingerprint), `ETME` (engine-template-metadata text
    block present in both factory DARKSAVE and played
    DARKRUN; surfaced as text).
  - **`save-diff` subcommand**: new sibling to the existing
    `diff` (which compares CHARSAVE summaries). `save-diff`
    operates at the chunk-byte level: for each chunk that
    exists in both files, reports `byte_diff_count` and
    `first_diff_offset` plus 64-byte hex previews of both
    sides. Defaults to SAVE-chunks-only; `--all-chunks`
    extends to ETAB / STXT / ETME / etc.
    The intent is empirical SAVE-chunk RE: do an action
    in-game, save, compare against the pre-action save, see
    exactly which bytes changed in which chunk. Drops the
    diff size from "all changed fields per chunk" (the
    existing `diff`) to "byte-counts per chunk."
  - **Inventory captured from the one Brandon-played DS1
    save** (the "FUCK" save at
    `~/.wine/drive_c/GOG Games/Dark Sun/DARKRUN.GFF`):
    60 SAVE chunks ranging from 2 bytes to 10240 bytes.
    Notable patterns:
    - Chunk id 1 (10240 bytes): the largest; almost
      certainly the party / PC data.
    - Chunk ids 10-17: each exactly 2 bytes (u16 LE).
      v0.7.0 decodes them as `u16_value`.
    - Chunk id 18 (51 bytes, all 0x01 in the sample save):
      51 boolean flags; speculation is region-visited or
      party-known flags.
    - All other ids: opaque hex, schema TBD.
  - **No tests** for the new decoders (the existing CHAR/
    PSIN/etc. decoders also ship test-free in the script).
    Smoke covers all four branches on the played DARKRUN +
    the regression on the v0.6.0 CHARSAVE inspect / diff
    paths.

- **`tools/opends/` v0.1.0** (new crate). Item #3 of the
  human-friendliness sprint: the umbrella CLI that auto-
  dispatches by file magic. New contributors who don't yet
  know which tool reads which file have a single entry point:
  `opends inspect <file>`.
  - **Subcommands**: `inspect`, `render`, `find`, `extract`,
    `tools`. All thin shells over the existing toolkit; no
    logic reimplemented.
  - **`opends inspect <file>`**: GFF magic (`GFFI`) →
    `gff-cat info`; save filenames (`DARKRUN.GFF`,
    `CHARSAVE.GFF`, `DARKSAVE.GFF`, `SAVE??.SAV`) →
    `save-inspect`; PNG signature → inline summary +
    `image-pack` pointer (for indexed) or conversion hint
    (for non-indexed); anything else → magic-byte readout.
  - **`opends tools`**: reads every wrapped tool's `VERSION`
    file and prints a table with the resolved binary path,
    so contributors see at a glance what's built and where.
  - **Tool discovery**: prefers in-tree
    `<workspace-root>/target/release/<name>` over
    `target/debug/<name>` over `$PATH`. Workspace root is
    found by walking up from the running binary's directory
    looking for `Cargo.lock` and a sibling `tools/` dir.
    Python tools (`*.py`) resolve to
    `<workspace-root>/tools/<crate>/<name>.py` and invoke via
    `python3`.
  - **Workspace registration**: added `tools/opends` to the
    workspace `Cargo.toml` members list.
  - **No tests yet**; v0.1.0 is mostly subprocess plumbing and
    file-magic detection. End-to-end smoke covers all three
    dispatch paths (GFF / save / PNG) on real game files.

- **`tools/image-extract/` v0.4.0** ships the inverse of the
  v0.1.0 decoder: a companion `image-pack` binary that encodes
  palette-indexed PNGs back into DS1 RLE bitmap chunks. Item
  #2 of the human-friendliness sprint; the single feature that
  takes sprite modding from "look at the sprite" to "ship a
  sprite mod." Also catches up the lapsed `VERSION` file (it
  was stuck at `0.2.1` after the v0.3.0 ship; v0.4.0 corrects
  it).
  - **Library**: new public `encode_bitmap_rle(frames: &[Frame])
    -> Result<Vec<u8>>`. Emits the full chunk shape (u32
    chunk_size + u16 frame_count + u32 × N frame_offsets +
    per-frame DS1 RLE bodies). Every frame encodes as DS1 RLE
    regardless of the input `frame_type`; the engine reads
    PLNR and PLAN transparently from chunks of any kind, so
    RLE output is universally compatible. Frames whose
    `frame_type` is the composited `STRP` marker are rejected
    (those aren't real game frames).
  - **Greedy RLE encoder**: a repeated run of N >= 2 identical
    pixels emits as one byte saved over the direct form;
    otherwise extends a direct run until the next repeated
    pair or the 128-pixel cap. Multi-span row emission handles
    wide rows (e.g. 320-pixel DS sprite rows whose RLE payload
    exceeds the 255-byte single-span `compressed_length`
    field): the encoder splits cleanly on code boundaries and
    tracks per-span `startx` precisely, including the 9-bit
    extended startx flag for `startx >= 256`.
  - **Binary**: new `image-pack` CLI. Reads a palette-indexed
    8-bit PNG and writes the encoded chunk to `-o <file>` or
    stdout (default). `--frames-dir <dir>` packs every `*.png`
    in sorted-filename order as a multi-frame chunk (round-
    trips the v0.3.0 `image-extract --frames-all` output).
    Pipe the stdout into `gff-cat replace <gff> <kind> <id> -`
    to slot the new bitmap into a real game file.
  - **Round-trip property test**: 883 / 883 DS1 RLE frames
    across the DS1 + DS2 corpus (GPLDATA + RESOURCE in both
    games) pack → re-parse → decode pixel-identical to the
    original. 855 PLNR + 237 PLAN frames are skipped per
    design (no encoder for those formats; the engine reads
    all three so it's fine). The one known malformed frame
    from v0.2.1 (DS1 `RESOURCE.GFF:ICON/0x7f9` frame 2) stays
    known-broken; it errored at decode and never reached the
    encoder.
  - **End-to-end smoke**: extract ICON 2000 from DS1
    `RESOURCE.GFF` as a PNG, run `image-pack` on it, replace
    the chunk via `gff-cat replace`, re-extract: the two PNGs
    are byte-identical. The full modder workflow works on a
    real chunk.
  - **Tests**: 9 new lib tests covering the RLE encoder
    (single-pixel, repeated-pair, mixed runs, 128-pixel cap
    on both forms, multi-row with zero rows, all-zero frame,
    multi-frame chunk, empty / STRP rejection) plus the
    `pack_corpus.rs` property test above. 17 / 17 lib tests
    pass; corpus test passes with 883 frames round-tripped.

- **`tools/gpl-disasm/` v0.6.0** is the first ship of the
  human-friendliness sprint (planned in `docs/next-versions.md`,
  retired 2026-06-10 once the sprint shipped; in git history). Two
  modder-facing wins, plus the latent variables-bug fix the
  v0.5.0 ship missed.
  - **Per-chunk local-variable overlays**. New
    `syms/locals.toml` schema with per-kind tables (`[[lbyte]]`
    / `[[lnum]]` / `[[lbignum]]` / `[[lflag]]` / `[[lname]]`
    / `[[lstring]]`) keyed by `(file, kind, chunk_id, id,
    name, doc?)`. Decoration renders as `LBYTE[7
    (loop_counter)]` in text output and as a `name` field on
    `Expression::Variable` in JSON, exactly mirroring v0.5.0's
    global pass. Library: `Symbols::local_name` lookup +
    `Symbols::apply_to_locals(result, file, kind, chunk_id)`
    walker; the CLI wires it in at every disassembly site
    (single-chunk, `--all`, `--global-cfg`). v0.6.0 ships
    `syms/locals.toml` empty by design; the catalogue grows
    organically per the curation rule in the file's header.
  - **DSO-symbol importer script** at
    `tools/gpl-disasm/scripts/import-dso-symbols.py` (stdlib-
    only Python). Parses `.dso-online/tools/symbols.txt`
    (3,527 functions + 2,246 globals from the DSO v1.0
    Crimson Sands client) and emits review-ready proposals:
    - `--opcodes-proposed`: 100 TOML opcode-byte rename
      proposals where libgff's mnemonic matches DSO's
      `Decode*` handler family by PascalCase equivalence.
      Cherry-pick into `syms/opcodes.toml`; the existing
      curation rule (don't relax) still applies; v0.6.0
      itself commits zero rows (the script is the review
      surface, not the writer).
    - `--unmatched-decoders`: 15 DSO `Decode*` names with no
      obvious libgff slot. Most are libgff's `*trigger`
      family under DSO's `*check` naming (e.g.
      `DecodeAttackcheck` against libgff's
      `gpl attacktrigger` at 0x65); `DecodeDefault` is real
      (libgff's `gpl default` at 0x26 names a real handler,
      not a placeholder). These are research candidates for
      a follow-up curation pass.
    - `--functions-summary` / `--globals-summary`: markdown
      tables of GPL/GFF-related engine intrinsics suitable
      for pasting into `docs/reference/dso-symbols.md`'s "Highest-value
      symbols" tier.
    The script never writes to `syms/` directly. Per the
    curation rule, every row commit is hand-reviewed.
  - **Bug fix (latent from v0.5.0)**: the single-chunk
    disassembly path (`gpl-disasm --kind GPL --id N`) didn't
    call `apply_to_variables`, so globals went undecorated
    even when `variables.toml` had entries. The `--all` and
    `--global-cfg` paths got it right. Both paths now also
    call the new `apply_to_locals`.
  - **Bug fix (latent from v0.5.0)**: the CLI's `load_symbols`
    early-out only checked `opcodes.is_empty() &&
    functions.is_empty()`, so a `syms/` dir with *only*
    variables (or, now, locals) was treated as empty and
    discarded. The check now covers all four catalogues.
  - **Tests**: three new lib tests
    (`symbols_load_locals_from_toml`,
    `apply_to_locals_decorates_matching_chunk_only`,
    `apply_to_locals_skips_non_matching_chunk`) plus the
    existing 600/600 corpus round-trip stays clean.

## 2026-05-16/17: the harness and rendering phases (repro, region-render, image-extract, dialog-extract, opcode-fuzz, exe-re)

- **`tools/gpl-asm/` v0.7.0** adds two real authoring
  features on top of v0.6.0's directive infrastructure. Pure
  preprocessor work; the encoder is unchanged, and the
  corpus round-trip stays at 600 / 600.
  - **Parameterised macros**: `%define <name>(<params>)
    <body>`. A call `<name>(actual1, actual2)` at identifier
    positions expands to `<body>` with `<params>` bound to
    the actuals. Arguments are pre-expanded against the
    outer `%define` table before binding so plain defines
    flow naturally into macro args (e.g. `%define SLOT 9` +
    `%define wrap(id) GBYTE[id]` + `wrap(SLOT)` → `GBYTE
    [9]`). Wrong-arity calls surface as
    `MacroParamCount`; duplicate param names as
    `DuplicateMacroParam`. Macro names share the namespace
    with plain `%define` (declaring both is a
    `DuplicateDefine`).
  - **`@include "path/file.asm"`** for textual include
    relative to the current file. Used to split common
    macro / define libraries out of an instruction file.
    Canonical-path circular-include guard
    (`CircularInclude`); `INCLUDE_DEPTH_LIMIT = 16` cap
    (`IncludeDepthExceeded`). Errors land as
    `BadIncludeSyntax`, `IncludeIo`, etc.
  - **`apply_defines` signature change**: now also takes a
    `macros` table and `line_no` so macro-expansion errors
    can be reported with line attribution. Existing
    consumers update mechanically; the preprocessor is the
    only intra-crate caller.
  - **Library API surfaces**: `INCLUDE_DEPTH_LIMIT`
    constant; private `preprocess_with_root(input, root)`
    for tests / future programmatic-include use. The public
    `parse(input)` continues to resolve `@include` relative
    to `"."` (the process cwd).
  - **Tests**: 6 new lib tests cover macro expansion,
    wrong-arity, duplicate params, plain-define-flows-into-
    macro, `@include` happy path, circular detection, and
    missing-file. 600 / 600 release-mode corpus round-trip
    unchanged.

- **`tools/gpl-disasm/` v0.5.0** + **`tools/gpl-asm/`
  decorated-form parser**: variable-naming infrastructure.
  Currently the disassembler emits `GBYTE[42]`, `GNUM[3]`,
  etc. as raw indices; v0.5.0 lets a curated
  `syms/variables.toml` attach names to specific slots,
  decorating output across the toolkit. Every consumer
  (gpl-asm, dialog-extract, opcode-fuzz) sees the names
  automatically because the disasm output is the universal
  input format.
  - **`syms/variables.toml`** schema: one `[[gbyte]]` /
    `[[gnum]]` / `[[gbignum]]` / `[[gflag]]` / `[[gname]]` /
    `[[gstring]]` per-kind array. Each entry has `id`
    (u16), `name` (string), and optional `doc`. Locals
    (LSTR / LNUM / etc.) are intentionally out of scope
    (per-chunk override surface queued for v0.6.0+).
  - **`Expression::Variable.name`** optional field
    (`Option<Cow<'static, str>>`), serde-skipped when None
    so the v0.4.6 JSON shape is unchanged for callers that
    don't ship a catalogue.
  - **Text rendering**: `KIND[id]` when no name, `KIND[id
    (NAME)]` when curated. Decorated form survives a
    `gpl-asm` parse round-trip: the parser accepts both
    plain and decorated forms, discards the annotation
    (it's documentation, not encoding), and rebuilds the
    dispatch byte from `var_kind + id + extended`.
  - **`Symbols::apply_to_variables`** walks every
    instruction's params (including nested `Expression::
    RetVal::inner_params`) and decorates matching
    `(VarKind, id)` pairs. The `gpl-disasm` binary now
    calls it alongside `apply_to_labels` / `apply_to_
    mnemonics` on every disasm pass.
  - **Empty catalogue ships in v0.5.0**: `syms/variables
    .toml` carries the schema commentary and zero entries.
    The catalogue grows organically as the toolkit
    surfaces meaningful slots; adding an entry has no
    effect on bytecode encoding (display only).
  - **Corpus**: 600 / 600 gpl-asm corpus round-trip
    unchanged (the decoration affects display, not the
    encoded byte stream). New unit tests:
    `symbols_load_variables_from_toml`,
    `apply_to_variables_decorates_matching_expressions`.

- **`tools/dialog-extract/` v0.6.0** orders the v0.5.0
  `possible_writers` array by graph distance, so the closest
  writer surfaces first. The reverse-CFG BFS now records
  shortest-path distance per ancestor (BFS instead of v0.5's
  visited-set DFS); each writer record carries a `distance`
  field (0 = same chunk, 1 = direct caller, N = N hops);
  `possible_writers` sorts ascending by
  `(distance, kind, id, offset)`. `null` distances (the
  global-fallback case where no static path connects writer
  to reader) sort last.
  - **`--quick-resolve`** flag restricts the list to
    `distance <= 1` (same-chunk + direct callers). Useful
    for the common case where the LSTR is set by the
    immediate caller and the longer ancestor tail is noise.
    Filter label becomes
    `callgraph-reachable+quick-resolve` (or the matching
    fallback variant). Slots whose only candidates were
    further-away callers move from `possible_resolved` to
    `no_writers` in `lstr_stats` under this mode.
  - **Corpus signal (DS1 GPLDATA)**: 255 LSTR reads, 230
    exact (90.2%), 25 via `possible_writers`. Writer
    distance histogram is bimodal: 31 at distance 0
    (same-chunk writes the flat-scan tracker missed) and
    68 at distance `null` (global-fallback). The "caller
    writes then callee reads" idiom is dominated by exact
    resolution (the v0.4.0 path-aware tracker catches it),
    so distance 1+ is uncommon in the unresolved tail.
    `--quick-resolve` drops to 23 reads with writers; the
    2 global-fallback cases become `no_writers` since
    `null > 1`.
  - **No regression**: exact resolution count is unchanged
    (still 230 / 255 on DS1 GPLDATA). The only change is
    the *order* of the writer list and the new `distance`
    field; v0.5.0 consumers that ignored the order keep
    working.

- **`tools/region-render/` v0.6.0** pivots past the
  palette-cycle wall (`docs/reference/dsun-exe-re.md` §4.5 documents
  why the DSUN.EXE byte-pattern search has run its course on
  that surface) and animates the **entity layer** instead.
  Uses `image-extract v0.3.0`'s multi-frame decoder to walk
  every ETAB-referenced BMP's full `frame_count` and emit a
  numbered PNG sequence with each entity stepping through
  its cycle.
  - **`--animate-entities`** flag. Loads every frame of each
    referenced BMP via the new library helper
    `with_animated_entities_from`. Emits
    `<output>/<stem>-frame-<N>.png` per frame.
  - **`--frame-count N`** override. Default: the max
    `frame_count` across all loaded sprites (DS1 RGN02 max
    is 15 frames; every entity cycles through at least
    once); `--frame-count` can cap or extend the sequence.
    Each entity loops independently within the span via
    `entity.frames[global_frame % entity.frames.len()]`.
  - **No regression**. Frame 0 of an `--animate-entities`
    render is byte-identical to v0.5.0's single-frame
    output (verified on DS1 RGN02: same SHA-256). The
    frame-0-only path keeps the v0.5.0 `with_entities_from`
    API; the new path populates a separate multi-frame map
    (`entity_sprite_frames`).
  - **Library**: `with_animated_entities_from`,
    `render_indexed_frame(N)`, `write_png_frame(path, N)`,
    `max_entity_frame_count()`,
    `entity_sprite_frames_count()`. Frame decode failures
    are silently dropped at the per-frame level (the cycle
    wraps without that frame); whole-BMP failures land in
    `entity_decode_failures` as before.
  - Palette animation stays parked behind the cycle-table
    wall; per-entity timing (each sprite has its own
    animation rate in the engine) and GIF / single-file
    output remain v0.7.0+ work.

- **`tools/image-extract/` v0.3.0** ships multi-frame sprite
  export. v0.2.x decoded every frame of every multi-frame
  chunk under `--all`, but the single-chunk path only emitted
  `--frame N`. v0.3.0 closes that gap with two explicit
  entry points plus a new library helper that
  `region-render v0.6.0` (animated entities) will call.
  - **Library**: `Bitmap::decode_all_frames(&self) ->
    Vec<Result<Frame>>` returns one `Result` per frame index
    so callers keep the good frames when one is malformed
    (the DS1 `RESOURCE.GFF:ICON/0x7f9` frame-2 case).
    `composite_horizontal_strip(frames) -> Option<Frame>`
    lays frames out left-to-right, top-aligned, padded with
    palette index 0; the composite is itself a `Frame` with
    `frame_type = Unknown("STRP")` so callers can
    distinguish a spritesheet from a game-encoded frame.
  - **CLI**: `--frames-all` (single chunk; emits
    `<KIND>-<ID>-frame-<N>.png` per frame to `-o <dir>`).
    `--spritesheet` (single chunk; composites every frame
    into one horizontal-strip PNG). Both flags are mutually
    exclusive on a single chunk. With `--all`,
    `--spritesheet` switches the bulk emitter from per-frame
    PNGs to one spritesheet per multi-frame chunk.
  - **Verified** on a known multi-frame chunk (DS1 ICON
    2000, 4 frames of 59x18 → 236x18 strip).
  - Corpus stats unchanged from v0.2.1: 1,975 / 1,976 frames
    decode across the DS1 + DS2 corpus. The single
    `EXPECTED_FAILURES` entry (ICON `0x7f9` frame 2) stays
    pinned.

- **`tools/gff-edit/` v0.5.0** adds construction-from-scratch
  via a new `GffBuilder` library type. Phase 1 was already
  the foundation library for read / write / extract / replace
  / bulk-dump / text-codec / JSON / catalogue; v0.5.0 closes
  the last common gap by letting downstream tools synthesise
  a new GFF without having to start from an existing one.
  - **`GffBuilder` API**. `new()` starts empty; `add_chunk
    (kind, id, payload)` appends; `with_data0(v)` and
    `with_file_flags(v)` override the header sentinels;
    `build()` returns `Vec<u8>` ready for `Gff::from_bytes`.
    Types appear in first-seen-kind order; chunks within a
    type stay in insertion order. Free list emits a single
    zero-count entry (matches the dominant corpus shape).
  - **`builder_from_gff(&Gff) -> Option<GffBuilder>`** for
    round-tripping a parsed GFF back through the builder.
    Returns `None` if the input has any segmented types.
  - **Indexed-only**. Segmented build (the `0x80000000` flag
    plus the secondary-table + `GFFI` cross-reference dance)
    is deferred to v0.6.0. The builder rejects segmented
    inputs via `builder_from_gff` returning `None`; the
    standalone `add_chunk` path can only express indexed
    chunks.
  - **Corpus round-trip test**
    (`tests/builder_corpus.rs`): parse → builder → rebuild →
    re-parse on every GFF under `.games/` and the Wine
    install. **50 indexed-only GFFs** verified structurally
    equivalent (same chunks: kind, id, payload bytes). **78
    segmented-type GFFs skipped** awaiting v0.6.0.
    Byte-identical rebuild is *not* the property tested:
    existing GFFs are not in a single canonical layout
    (types-list ordering, dead space from prior edits, and
    free-list shape all vary), so the test asserts chunk-
    level equivalence instead.
  - **No CLI surface**. v0.5.0 is library-only; `gff-cat`
    subcommands don't gain a builder entry point in this
    release. The first CLI consumer of the builder will be
    `opcode-fuzz v0.3.0` (recipe synthesis).
  - Unit tests: minimal two-chunk GFF, first-seen kind
    ordering, `data0` / `file_flags` round-trip, empty
    builder, and `builder_from_gff` re-parse equivalence.

- **`tools/verify-install/` v0.2.0** turns the verifier into a
  fix-it-yourself tool and gives downstream tooling (the repro
  harness, CI, the planned opcode-fuzz pre-run check) a stable
  machine-readable surface.
  - **`--json`** emits the full verify report on stdout as
    `{tool, version, install, manifest, meta, summary,
    mismatched, missing, extras, skipped, ok}`. Lists are
    sorted for stable diffs across runs. The human-text path
    is unchanged.
  - **`--repair <installer.exe>`** restores the canonical bytes
    of every mismatched / missing file from the GOG installer.
    Shells to `innoextract -e -d <tmp> <installer>` to stage
    the pristine tree, then copies each requested file into
    place over a same-path backup at
    `<install>/__verify-install-backup/<path>` (always created
    before overwriting). The backup directory is automatically
    skipped by the runtime_state patterns in both manifests,
    so a repaired install still verifies clean.
  - **`--dry-run`** with `--repair` reports the plan (what
    would be restored) without writing anything; useful before
    pointing repair at a real install.
  - **Sandbox-tested**: corrupted DS1 `MIDITSR.EXE` in a copy
    of `.games/ds1`, ran `--repair`, got matched 56 -> 57,
    backup file present, ok=True on re-verify.
  - Requires `innoextract` on PATH (Fedora:
    `dnf install innoextract`). The verifier remains
    stdlib-only; the dependency is on the user's system, not
    Python.

- **`docs/reference/dsun-exe-re.md` §4.5** deepening: a third time-boxed
  pass at the palette-cycle routine produced bounded findings
  but not a feature. Same pre-committed shape as the prior
  two passes; `region-render` stays at v0.5.0.
  - **§4.5.1 segment-selector hunt** against `0x288a4`. The
    zero-run boundary places the segment base near
    `0x28700`, making `0x288a4`'s segment-local offset
    `0x01a4` (`a4 01`). Pattern-search of the binary for
    `a4 01 <sel-lo> <sel-hi>` returns 17 total hits across
    at least 14 distinct candidate selectors; no selector
    dominates the distribution the way `0x3a98` did for the
    §3 dispatcher, so the trick doesn't disambiguate here.
  - **§4.5.2 DPMI / timer-ISR hunt**. Bytes `b8 05 02`
    (`mov ax, 0x205`, Set-Protected-Mode-Vector) **don't
    occur in DSUN.EXE**. The two `cd 31` (`int 31h`) hits
    are false positives (the bytes appear inside
    `mov ax, 0x31cd` immediates). Implication: the engine
    does not install timer ISRs via DPMI; the DOS/4GW
    extender's runtime must be doing it on the engine's
    behalf. Following the tick-handler chain requires
    understanding the DOS/4GW ABI; queued as a separate RE
    thread.
  - **§4.5.3 no additional palette-I/O sites**. The six
    sites catalogued in §4.2 / §4.3 are the complete
    inventory. The cycle routine MUST call one of them;
    it doesn't write to the DAC directly.
  - **§4.5.4 what's left to try**. Five concrete directions
    documented (better segment-base candidate, DOS/4GW
    runtime cross-reference, data-segment patterns to find
    the cycle table itself, dynamic analysis via
    opcode-fuzz, DS2 shape-match if a DSO function-table
    dump ever surfaces).
  - `region-render` stays at v0.5.0 per the pre-committed
    docs-only fallback.

- **`tools/opcode-fuzz/` v0.2.0** adds the `run` subcommand:
  the **run + observe** half of the Phase 5 discovery loop.
  v0.1.0 shipped the chunk-patchwork pipeline (extract / pack
  / roundtrip); v0.2.0 wires it into `repro v0.3.0`'s
  resumable `--play --session` mode so a patched chunk can be
  loaded into DOSBox and the resulting state diff captured.
  - **`opcode-fuzz run <work-dir>`**. Encodes `chunk.json`
    via `gpl-asm` (validator runs), replaces the chunk in
    the source GFF, synthesises a temporary repro fixture
    under `<tmpdir>/bugs/opcode-fuzz/` whose
    `[setup].copy_files` stages the patched `GPLDATA.GFF`
    plus the matching `ds[12]-smoke` `SOUND.CFG` into the
    C: overlay. Then invokes `repro.py opcode-fuzz --play
    --session opcode-fuzz-<work-dir-name> --bugs-dir <tmp>`.
  - **State diff**. Snapshots the session's
    `c-overlay/DARKRUN.GFF` before launch (factory if the
    session was fresh; the prior end-state if resumed) and
    after launch. Emits a JSON byte-level diff
    (`{status, pre_bytes, post_bytes, bytes_same,
    bytes_different, first_diff_offsets, session_dir,
    target_game, chunk, repro_rc}`) on the run's tail.
    For structural diff, the post snapshot persists in the
    session dir; users can shell to `save-inspect diff
    pre.gff post.gff` for SAVE-chunk granularity.
  - **Session continuity inherited from repro v0.3.0**. The
    same session dir is reused across `opcode-fuzz run`
    invocations, so iterative fuzzing on the same chunk
    accumulates state. `repro --list-sessions` finds these
    sessions alongside regular play sessions.
  - **Honest scope statement** in the README. The full
    discovery loop (write single-opcode test chunk, observe
    its side effect, iterate to fill `docs/reference/gpl-opcodes.md`)
    needs two things v0.2.0 doesn't yet have: input
    automation to drive the engine to the state where the
    chunk fires without manual keystroke wrangling (`repro
    v0.3.x` ydotool integration, dep-approval pending), and
    identification of which chunks the engine invokes on
    boot (`DSUN.EXE` RE). v0.2.0 ships the run + observe
    scaffolding the discovery loop sits on; the smoke test
    is "swap a chunk with itself, run, observe minimal
    diff."
  - **Roadmap Phase 5 §opcode-fuzz**: harness-and-state-
    delta rows transition from `[ ]` to `[~]` (partial); the
    "discover one previously-unknown opcode" `[ ]` is the
    Phase 5 "done when" bar, still ahead of us.
  - **VERSION**: 0.1.0 -> 0.2.0.

- **`tools/repro/` v0.3.0** makes `--play` resumable. v0.2.1
  invented the play mode but every invocation created a fresh
  `/tmp/repro-XXXX/` scratch dir, so in-game saves vanished
  between runs. v0.3.0 adds session continuity via a stable
  scratch path under `$XDG_STATE_HOME`. Input automation +
  video capture remain v0.3.x / v0.4.0+ (need dep approvals).
  - **`--session <name>` + persistent overlays**. Each
    `--play --session foo` uses `$XDG_STATE_HOME/opends-repro/
    play-<game>-<session>/` (defaults to
    `~/.local/state/opends-repro/`). The `c-overlay/` inside
    that path holds the C: drive state from every previous
    run; factory-save staging skips when the overlay already
    has the file, so player saves are never overwritten.
    Default session name on `--play` is the bug id itself, so
    `repro.py ds1-smoke --play` keeps its own saves
    automatically.
  - **`--list-sessions`** enumerates every session under the
    state root with the last-played mtime of `c-overlay/
    DARKRUN.GFF` (tracks actual in-game activity rather than
    dir-creation time).
  - **`--reset-session <name>`** prompts for explicit `yes`
    then deletes the named session dir. Requires a `bug_id`
    positional so the target game is known.
  - **Resume / fresh marker** in the run header: the scratch
    line says `(fresh)` or `(resumed)` depending on whether
    the session dir was just created.
  - **Regression mode unchanged**. Test runs (`--play`
    omitted) still use `tempfile.mkdtemp` so they don't
    accumulate stale state.
  - **Out of scope (v0.3.x / v0.4.0+)**: input automation
    (ydotool); video capture (GNOME-Wayland-compatible
    recorder); differential capture.
  - **`roadmap.md` Phase 2 §save-state library**: session-
    continuity note added; row stays partial pending real
    bug-triggering save curation.
  - **VERSION**: 0.2.1 -> 0.3.0.

- **`tools/dialog-extract/` v0.5.0** closes the LSTR tail. The
  32 LSTR reads v0.4 couldn't pin to a single writer
  (caller-populated slots: the engine writes to LSTR slot N
  in one chunk, then reads it back in a different chunk
  reached via `gpl global sub`) now each carry a callgraph-
  narrowed `possible_writers` array. Zero reads in the corpus
  lack a statically-reachable writer.
  - **Global LSTR-writer index**. Pre-scan every chunk for
    `gpl_string_copy` (0x0A) writes into LSTR slots; index
    by destination slot. Each writer record captures
    `(chunk, kind, id, offset, source)` plus the value /
    `text_id` / `source_slot` per the original instruction's
    payload kind (`inline` / `gstring` / `lstring` /
    `computed`).
  - **Callgraph-narrowed filtering**. The reverse closure of
    each chunk's `cross_chunk_calls` (gpl-disasm v0.4.1+
    inter-chunk graph) gives the set of chunks that can
    statically reach a given read site. Writers in unreachable
    chunks are filtered out. Same-chunk writers always stay.
    When the callgraph leaves zero matches, fall back to the
    global writer set so the user always sees at least one
    candidate.
  - **Output shape**: every unresolved `text:lstring` record
    gains `possible_writers: [...]` and a
    `possible_writers_filter` label
    (`callgraph-reachable` / `global-fallback` / `global`).
  - **Corpus numbers**: DS1 = 255 LSTR reads, 230 exact-
    resolved (90.2%), 25 via possible_writers (avg 4.0
    candidates each, max 34). DS2 = 99 reads, 92 exact
    (92.9%), 7 via possible_writers (avg 6.7, max 21). Zero
    reads in either game lack a writer.
  - **New top-level field** `lstr_stats` and a stderr stats
    line at end of run so a corpus run shows the resolution
    breakdown at a glance.
  - **Out of scope (v0.6.0+)**: CFG-distance-ordered
    `possible_writers` lists, proper symbolic call-path
    tracing, resolution through `gpl_search` raw_tail
    rewrites.
  - **`roadmap.md` Phase 4 §dialog-extract**: LSTR tail row
    ticked.
  - **VERSION**: 0.4.0 -> 0.5.0.

- **`tools/gpl-asm/` v0.6.0** adds the preprocessor: two
  directives that make hand-authored GPL listings more
  ergonomic without changing the bytecode the encoder
  produces. The v0.5.0 validator pass + caret-style errors
  remain in place.
  - **`%define <name> <replacement>`**: token substitution
    applied to every subsequent non-directive line. Names
    are identifier-shaped only (letters / digits / underscore,
    leading letter or `_`) and cannot shadow reserved tokens:
    operator words (`and`, `or`), variable shorts (`GNUM`,
    `GBYTE`, `LSTR`, ...), keyword tokens (`RETVAL`,
    `INTRODUCE`, `ACCUM`, ...), or mnemonic words (`gpl`,
    `jump`, `endif`, `else`, `while`, ...). Substitution
    skips quoted string regions and the per-line
    `  ; trailer` comment portion.
  - **`%search-tail <hex-bytes>`**: ergonomic alternative to
    the `; raw_tail=HEX` trailer comment, with space-separated
    hex bytes. Attaches to the next instruction line; errors
    if a trailer comment is also present.
  - **Directive lines blank-replace**, not remove, so caret
    error line numbers still match the user's source. A
    `%define` on line 7 of an authored listing still surfaces
    a parse error on line 9 as `line 9`.
  - **New `ParseError` variants**: `BadDefineSyntax`,
    `BadDefineName`, `DuplicateDefine`, `BadSearchTailSyntax`,
    `DuplicateSearchTail`. All flow through
    `format_with_caret` and underline the offending
    directive line end-to-end.
  - **Corpus stays at 600 / 600 byte-identical**. The
    disassembler doesn't emit directives, so the round-trip
    path is unchanged.
  - **Out of scope (v0.7.0+)**: parameterised macros
    (`%define foo(arg1, arg2)`), `@include` directives, a
    separate `.const` keyword distinct from `%define`.
  - **`roadmap.md` Phase 5 §gpl-asm**: authoring-conveniences
    row ticked; v0.7.0 carries the parameterised-macro
    follow-on.
  - **VERSION**: 0.5.0 -> 0.6.0.

- **`tools/opcode-fuzz/` v0.1.0** lands the Phase 5 second
  tool's scaffold and chunk-patchwork pipeline. Same shape as
  `repro` v0.1.0: ship the foundation, defer the discovery
  loop. The eventual goal (run swapped GPL chunks under DOSBox
  and watch what each opcode does to engine state) needs the
  GPL VM state addresses in DSUN.EXE and a deterministic
  DOSBox-launch path through repro, neither of which exist
  yet; v0.1.0 ships the chunk-handling layer those depend on.
  - **`opcode-fuzz extract <gff> <kind> <id> -o <work-dir>`**.
    Stages a single GPL / MAS chunk into a work-dir as
    `original.bin` (raw bytes, reference for diff),
    `chunk.json` (gpl-disasm JSON, editable), `chunk.asm`
    (gpl-disasm text listing, also editable), and `meta.json`
    (source GFF + chunk coordinate so `pack` doesn't need
    them re-specified).
  - **`opcode-fuzz pack <work-dir> -o <new.gff>`**. Reads
    `meta.json`, encodes the (possibly edited) `chunk.json`
    via `gpl-asm` (which runs validate by default and aborts
    on any branch-bound / Immediate14-overflow / RetVal-depth
    error), replaces the chunk in the source GFF via
    `gff-cat replace`, writes the result to `--output`.
  - **`opcode-fuzz roundtrip <gff>`**. Corpus self-test:
    `extract -> disasm -> reasm -> replace -> compare GFF`
    for every GPL / MAS chunk. DS1 (250 / 250) and DS2
    (350 / 350) round-trip byte-identical; the combined
    600 / 600 matches `gpl-asm`'s per-chunk corpus test
    exactly. The new value over gpl-asm's test is the full
    GFF-level path: any `gff-cat replace` regression or
    chunk-relocation bug surfaces here, not just per-chunk
    encode mismatches.
  - **Out of scope (v0.2.0+)**. The `run` subcommand that
    swaps a chunk, launches DOSBox via repro, and diffs
    pre/post `DARKRUN.GFF`. Per-opcode test-chunk generation
    (the prologue / opcode-under-test / epilogue authoring
    pattern). Identifying which chunks run on game boot
    (depends on `dialog-extract`'s CFG and a DSUN.EXE main-
    loop trace).
  - **Open dependencies**. GPL VM state addresses in
    DSUN.EXE; the 0x230e5 GMAP / entity-render finding in
    dsun-exe-re.md §4.4 hints at where some engine state
    lives, more work needed. Deterministic DOSBox-launch
    through repro (queued for repro v0.3.0 alongside input
    automation).
  - **`roadmap.md` Phase 5 §opcode-fuzz**: chunk-pipeline
    row ticked, tagged-v0.1.0 row ticked; the harness +
    state-delta rows remain open and now reference the
    concrete blockers (state addresses + deterministic
    launch).
  - **VERSION**: 0.1.0 (new tool).

- **`tools/save-inspect/` v0.6.0** validates the DS2 item
  sub-block schema and finishes the DS2 save-state decode arc.
  Plus a bonus structural discovery: `SAVE0N.SAV` files are
  byte-identical snapshots of `DARKRUN.GFF`.
  - **DS2 item validation**. libgff's `ds1_item_t` (23 bytes
    on the wire, "Not confirmed at all" per the upstream
    comment) **is** the DS2 wire format byte-for-byte. v0.6.0
    confirms against 151 items across two CHARSAVE corpora
    (played: a `ds2-smoke --play` capture; factory: the
    pristine GOG 1.10 ship). Zero truncations on DS2; every
    item reads through the trailing `priority` + `data0` pair.
  - **`_format` tags**. `_decode_item` now emits
    `_format: ds1_item` for 21-byte records and
    `_format: ds2_item` for 23-byte records. Consistent with
    how v0.4 (combat) and v0.5 (character) surface the
    per-game shape; downstream tooling can feature-detect on
    the tag.
  - **`SAVE0N.SAV` == `DARKRUN.GFF` discovery**. While
    capturing the played-save fixtures, the save-slot
    mechanism became visible: the engine writes a `SAVE0N.SAV`
    file that is byte-for-byte the current `DARKRUN.GFF`
    (sha256 match confirmed on both games). Both are standard
    GFF containers; save-inspect reads `SAVE0N.SAV` directly
    with no changes. Inside is ~60 `SAVE` chunks (per-region
    world state), an `STXT` save-name chunk, an `ETME`
    event-table-metadata chunk, plus DS1's `ETAB` entity
    table. The `SAVE` chunk decode is the next un-cracked
    surface; queued without a version target.
  - **`roadmap.md` Phase 4 §save-inspect**: DS2 item row
    ticked; `SAVE` chunk decode is the new tail.
  - **Memory** `dsun_install_paths` updated with the
    save-slot semantics.
  - **VERSION**: 0.5.0 -> 0.6.0.

- **`tools/repro/` v0.2.1** adds `--play` mode: the same setup
  recipe the regression test uses (overlay-mounted C:, factory
  saves staged at C:\\ root, sound_ds-generated `SOUND.CFG`,
  the harness's `configs/ds[12].conf`), but with no wall-clock
  budget and no pass/fail evaluation. Lets the user actually
  *play* the game with the harness's setup instead of just
  proving the engine survives 30 seconds.
  - **Why it exists**. A bare `dosbox DSUN.EXE` against the
    GOG install hits two engine-side gotchas: `DARKSAVE.GFF`
    is not at C:\\ root (so the engine fails the
    `DARKSAVE -> DARKRUN` copy and exits), and the factory
    `SOUND.CFG` fails MEL DSP detect (same bug family as
    `docs/reference/known-bugs.md` §2.6, exits inside a second). The
    harness already had to solve both for the regression test
    to function; `--play` exposes that workaround as a
    user-facing mode.
  - **Usage**. `repro.py ds1-smoke --play` /
    `repro.py ds2-smoke --play`. DOSBox opens, user plays,
    quits the game in-engine; the harness keeps `--exit` in
    the command line so DOSBox closes cleanly on its own.
  - **In-game saves land in `<scratch>/c-overlay/`**. The
    harness always retains the scratch dir in `--play` mode
    (the user almost certainly wants to keep their saves) and
    prints the path at the end of the run so they can copy
    CHARSAVE.GFF / DARKSAVE.GFF / BACKSAVE.GFF / DARKRUN.GFF
    out to a stable location.
  - **Resume across sessions** is **not** automatic in v0.2.1.
    Each `--play` invocation creates a fresh scratch dir under
    `/tmp`; to continue an existing playthrough, copy the
    saved GFFs into the bug fixture's directory and add them
    to `[setup].copy_files`. A `--scratch-dir` for stable
    session paths is queued for v0.3.0.
  - **VERSION**: 0.2.0 -> 0.2.1.

- **`tools/save-inspect/` v0.5.0** locks the DS2 character
  sub-block schema (66 bytes). v0.4.0 fully decoded DS2 combat
  but still emitted the character sub-block as opaque hex;
  v0.5.0 closes that. Every CHAR record in DS2 GOG 1.10's
  `CHARSAVE.GFF` (all 19) now decodes with full XP / HP / PSP
  / id / alignment / stats / real_class / level / AC / move /
  magic_resistance / num_blows / num_attacks / num_dice /
  num_sides / num_bonuses / saving_throw / allegiance / size /
  spell_group / high_level / sound_fx / attack_sound /
  psi_group / palette fields.
  - **Layout**. DS2 is DS1's 72-byte `ds_character_t` minus 6
    bytes: drops `_data2` (4) and two of
    `(race, gender, alignment)` (2). The single remaining
    pre-stats byte at offset 20 pattern-matches DS1's
    `alignment` (last pre-stats field; all observed values
    inside the documented 0..8 alignment range and decode
    through `ALIGNMENT_NAMES`). The trailing 17 bytes after
    `num_bonuses` match DS1's layout one-for-one
    (saving_throw[5], allegiance, size, spell_group,
    high_level[3], sound_fx, attack_sound, psi_group,
    palette).
  - **Validation**. All 19 DS2 CHAR records decode with stats
    in the 3..25 D&D 2e range, HP/PSP matching the combat
    sub-block, XP non-negative, alignment enum-resolvable. The
    existing DS1 path is untouched (the dispatch only triggers
    for `len == 66`).
  - **Output**. `_format` is `ds2_character`. Fields use the
    same names as the DS1 decoder where the layout matches,
    so consumers can program against both decoders with the
    same shape (just check `_format` or feature-detect on the
    missing `race` / `gender` / `_data2`).
  - **Out of scope (queued for v0.6.0)**: DS2 **item**
    sub-blocks. The DS1 schema in `_decode_item` is libgff's
    `ds1_item_t`; DS2 item ships at 23 bytes (DS1 at 21) and
    libgff's struct computes to 23, so DS2 items may already
    be fully decoded by the existing path; needs corpus
    validation.
  - **`roadmap.md` Phase 4 §save-inspect**: DS2 character row
    ticked; DS2 item row is the new tail.
  - **VERSION**: 0.4.0 -> 0.5.0.

- **`docs/reference/dsun-exe-re.md` §4.4 / §4.5 correction**. The cycle-
  table identification in the prior §4 commit was wrong; the
  loop at `0x23067` is the region GMAP / entity-render walker,
  not the palette cycle routine. The byte signature that drove
  the misidentification (`66 ee` interpreted as a 32-bit
  `out dx, eax`) parses as `f7 66 ee` = `mul word ptr
  [bp-0x12]` in 16-bit mode, which is what the surrounding
  segment actually is.
  - **§4.4 retracted**. The loop walks a far-pointer table at
    `[0x6690]` with 8-byte records, counted by `[0x57c8]`,
    filtered against `[0x5746]` / `[0x574a]`. The work block
    at `0x23095` reads a 128-wide tile grid, masks 5 bits per
    cell as an entity-index, looks up a 4-byte
    `(x_offset, y_offset, sprite_id)` record at
    `[0x574c + 4 * (idx-1)]`, and far-calls a draw routine.
    That's the region entity-render path, not palette cycling.
  - **§4.5 (new)**. Lists the three productive next directions
    for finding the actual cycle routine: caller search
    against `write_palette_range` (`0x288a4`), tick-handler
    trace through the engine main loop, or shape-matching DS2
    against DSO's `VGAColorCycle` if a function-table dump
    surfaces.
  - **§4.6**: DSO symbol table preserved (the names remain
    valid anchors); the wrong "this maps to `0x23067`" claim
    is removed.
  - **§5 (open items)**: row 3 (animated palette colours)
    revised to point at §4.5's next-step list instead of the
    retracted decode path.
  - **`region-render` stays at v0.5.0**. No `--animate` flag
    in v0.6.0; would need the actual cycle routine.

- **`tools/image-extract/` v0.2.1** root-causes the single
  remaining `FrameOutOfBounds` failure from v0.2.0's 99.95%
  decode rate and pins it in the corpus regression test. The
  decoder is unchanged.
  - **The chunk**: DS1 `RESOURCE.GFF` `ICON / 0x7f9`. 734
    bytes, header declares 3 frames at offsets
    `0x12 / 0x17 / 0x2d9` (18, 23, 729). Frames 0 + 1 decode
    cleanly as 90 x 7 Ds1Rle. Frame 2's declared offset (729)
    leaves only 5 bytes for the 9-byte frame header. **The
    chunk is malformed in the GOG ship** (3 frames declared,
    space for ~2.5). The engine almost certainly never
    references frame 2, or it would crash; the dead frame
    survived into the 1.10 build.
  - **Decoder behaviour**: correct as-is. Frames 0 and 1
    decode; frame 2 returns `ImageError::FrameOutOfBounds`.
    No panic, no silent garbage.
  - **`tests/corpus_smoke.rs` strengthening**: the test now
    carries an `EXPECTED_FAILURES` list of exactly one entry
    (`ds1/RESOURCE.GFF/ICON/0x7f9/frame 2`). New decoder
    regressions that introduce additional failures break the
    test; a future decoder improvement that decodes this
    chunk also breaks the test (forcing the patchnote to
    demote the limitation). Either way it's a load-bearing
    invariant now, not a silently-tolerated count.
  - **README** has a new "Known limitation" subsection
    explaining the malformed chunk; first place to look if
    someone wonders why the v0.2.x corpus stat reads 1,975 /
    1,976 instead of 1,976 / 1,976.
  - **VERSION**: 0.2.0 -> 0.2.1.

- **`tools/repro/` v0.2.0** adds the DS2 path and quality-of-life
  on top of the v0.1.0 harness pattern. No new shape (input
  automation, video, differential capture all still v0.3.0+);
  v0.2.0 is the breadth-and-polish release.
  - **`ds2-smoke` fixture** mirroring `ds1-smoke`: factory
    saves auto-staged into the C: overlay, a `sound_ds`-
    generated `SOUND.CFG` (DS2 ships MEL 2.2.7 with the same
    DSP Detect Fail story as DS1's MEL 2.0.9b; the captured
    file gets the engine through detect), `DSUN -W0 -L`
    trigger per RAVAGER.BAT. PASS end-to-end against a clean
    `.games/ds2/` GOG 1.10 install.
  - **DOSBox stderr captured to `<scratch>/dosbox.log`**. Every
    run now has a DOSBox-side log artifact (CONFIG / SDL /
    MOUNT / MAPPER / RENDER / CAPTURE lines etc.); first
    place to look when a fixture fails for non-MEL reasons.
  - **`repro.py --list`** enumerates fixtures with target
    game + one-line description.
  - **DSUN.LOG preview on early-exit FAIL**. When DOSBox quits
    on its own before the budget, the harness prints the first
    three lines of `<scratch>/d/DSUN.LOG`. MEL Fatal Errors
    land in your face instead of behind a `--keep-scratch`.
  - **`tools/repro/bugs/README.md`** catalogue indexing
    fixtures (cross-links to `docs/reference/known-bugs.md` open until
    real-bug fixtures ship).
  - **Clearer FAIL line**: "DOSBox quit on its own (game
    exited or never launched)" vs "SIGTERM after timeout
    (game was still running)" instead of the old neutral
    "exit on its own" / "SIGTERM after timeout".
  - **`roadmap.md` Phase 2**: DOSBox-configured row already
    ticked; save-state library row remains partial (smoke
    fixtures only; real-bug fixtures need input automation in
    v0.3.0). Recording-wrapper row stays unticked; queued for
    v0.3.0 alongside input automation, since both solve the
    same "non-interactive bug repros" problem.
  - **VERSION**: 0.1.0 -> 0.2.0.

- **`tools/save-inspect/` v0.4.0** locks the full DS2 combat
  sub-block layout. v0.3.0 had a `_likely_stats` /
  `_likely_name` heuristic that worked but advertised
  itself as unverified; v0.4.0 ships first-class `stats` +
  `name` fields backed by a layout that's empirically
  consistent across every CHAR record in DS2 GOG 1.10's
  `CHARSAVE.GFF`.
  - **Schema**. The 49-byte DS2 combat sub-block is the DS1
    24-byte shared prefix (hp / psp / char_index / id /
    ready_item_index / weapon_index / pack_index /
    data_block[8] / special_attack / special_defense), then
    `_reserved_0` (1 byte, always 0x00), `stats` (6 bytes),
    `_slot_31` (1 byte, low range 0..6), `_reserved_1` (1
    byte, always 0x00), and `name[16]` (NUL-padded). DS2
    saves 9 bytes vs DS1 by dropping `icon` (2), `ac` (1),
    3-of-4 of `move/status/allegiance/data`, and trimming
    `name` from 18 to 16 characters.
  - **JSON output**. `_format` flips from
    `ds2_partial_combat` to `ds2_combat`; the heuristic
    `_likely_stats` and `_likely_name` keys are gone,
    replaced by structured `stats` + `name` fields. Three
    positions (24, 31, 32) still ship with placeholder names
    (`_reserved_0`, `_slot_31`, `_reserved_1`) because their
    semantics aren't pinned to DSUN.EXE source yet; surfacing
    them as raw bytes is more honest than guessing.
  - **Out of scope (queued for v0.5.0)**: DS2 character
    sub-block (66 bytes). Still emitted as opaque hex. The
    DSO symbol table names the writer (`SaveCharRec` at DSO
    offset `0x0002C45F`); locating the DS2 DSUN.EXE
    counterpart by call-graph shape against the CHARSAVE.GFF
    string is the next step.
  - **`roadmap.md` Phase 4 §save-inspect**: DS2 combat full
    schema row ticked; full DS2 schemas (character + item
    sub-blocks) remain queued.
  - **VERSION**: 0.3.0 -> 0.4.0.

- **`docs/reference/dsun-exe-re.md`** gains a new §4 catalogueing the DS1
  palette I/O surface and partially decoding the animated-
  palette cycle routine. Pre-committed scope correction: with
  the cycle table's field-level semantics still open, this
  ships as docs-only; `region-render --animate` is not in this
  pass.
  - **Palette helper cluster at `0x1168c..0x116f3`**: four
    adjacent 16-bit far-call routines (`set_color`,
    `read_color_far`, `read_color_near`, plus a brightness /
    fade lookup at `0x116f4`). The lookup at `0x116f4` reads
    an 8-row × 256-word table in `cs:0x4..0xfff`; not a
    palette write directly but tied to colour state.
  - **Bulk routines**: `0x144dc` is `load_full_palette(buf)`
    with the canonical `>> 2` shift converting 8-bit to 6-bit
    DAC values. `0x288a4` is `write_palette_range(start,
    count, *buf)`, no shift, tight `lodsb / out` loop. `0x288c4`
    is the inverse `read_palette_range`. These are the obvious
    consumers of CMAT/CPAL (§3) and of the per-tick cycle
    update (§4.4).
  - **Cycle-table walker at `0x23075`** (partial decode).
    Identified the lone 32-bit `out dx, eax` site as part of a
    walker over an 8-byte-record table. Table base lives at
    `es:[0x6690]`, count at `[0x57c8]`, filter window
    `[0x5746]` / `[0x574a]`. The walker's match-handler at
    `0x23095` is the next pass: it's where palette rotation
    actually happens. Six of the eight bytes per record are
    still unidentified.
  - **DSO symbol cross-reference**: the cycle path maps onto
    five DSO symbols (`VGASetCycle`, `VGAResetCycle`,
    `VGAColorCycle`, `cycleshow`, `gCycleColor`). Table 4.6
    aligns them with the DSUN.EXE counterparts the §4.4
    findings expose.
  - **Why docs-only**. §4.4 surfaces the table shape but stops
    short of the record-field layout. Shipping a
    `region-render --animate` that guesses at the record
    fields would render plausibly wrong animations (correct
    palette indices, wrong period); shipping the doc with the
    honest "next step" pointer is the more useful artifact
    for now. `region-render v0.6.0` is reserved for when the
    record layout is fully decoded.
  - **`roadmap.md` Phase 4 §region-render animated colours**:
    still unchecked. The doc now points at the concrete next
    step rather than the open-ended "needs DSUN.EXE RE".

- **`tools/gpl-asm/` v0.5.0** ships the **author safety net**:
  better diagnostics when an authored listing is wrong, plus a
  static validator that catches whole classes of mistakes
  before the encoder bites. Default mode runs the validator
  before every encode; a failed validation aborts the run
  without writing output, so broken bytecode never reaches
  disk.
  - **Caret-style parse errors**. New public helpers in
    `gpl_asm::parse`: `format_with_caret(err, source)`,
    `error_line(err)`, `error_span(err, source)`. The binary
    wires `format_with_caret` into its text-mode parse path so
    a typo lands with a rustc-shaped pointer:
    ```
    parse error: line 12: bad opcode "ZZ"
      --> input:12:7
      |
    12 | 0024  ZZ  gpl_immed
      |       ^^
    ```
    `BadExpression` (the most common authoring failure) finds
    the offending token in the line and underlines it.
  - **Static `validate()` pass**. New module
    `gpl_asm::validate`. Three checks for v0.5.0:
    - **Branch target bounds**: `gpl jump` / `gpl local sub` /
      `gpl if` / `gpl while` / `gpl else` / `gpl wend` /
      `gpl ifcompare` whose literal target falls outside
      `[0, total_bytes)`. `gpl global sub` is skipped
      (cross-chunk by design).
    - **`Immediate14` overflow**. The on-the-wire encoding is
      actually 15 bits (`(cop & 0x7F) << 8 | b`), ceiling
      32767; the v0.5.0 work confirmed this against the corpus
      (real chunks carry values up to 32767). Anything beyond
      that is flagged.
    - **`RetVal` nesting depth**. Capped at
      `gpl_disasm::MAX_RETVAL_DEPTH` (= 4); deeper hand-built
      trees are guaranteed unencodable.
    `ValidationReport` returns all errors in one pass so the
    author sees the full picture, not the first-encountered
    issue.
  - **CLI surface**. Two new flags on the existing binary:
    `--validate-only` (parse + validate + exit, no encoding)
    and `--no-validate` (skip the default pre-encode check).
    Default mode validates first; on failure prints each error
    and aborts before writing output.
  - **Corpus**: 600 / 600 chunks across DS1+DS2 GPLDATA
    validate clean with zero false positives. The round-trip
    test still passes 600 / 600 byte-identical. New
    `tests/validate_smoke.rs` makes the no-false-positive
    invariant a regression test.
  - **`roadmap.md` Phase 5 §gpl-asm**: author-conveniences
    box ticked for the diagnostic + validator half; the
    macro / forward-reference / search-composition row rolls
    to v0.6.0+.
  - **VERSION**: 0.4.0 -> 0.5.0.

- **`tools/repro/` v0.1.0** ships the Phase 2 DOSBox-Staging
  repro harness, the prerequisite for every darkfix patch
  authoring + validation cycle from Phase 6 onward. The bar for
  v0.1.0 is **the harness pattern, not coverage**: one fixture,
  one game, plumbing other versions extend.
  - **Schema**. `bugs/<id>/bug.toml` holds the per-bug
    contract: `target_game`, optional `[setup].copy_files`,
    `[trigger].commands` (DOSBox `-c` lines), and `[expected]`
    pass criteria (`timeout_seconds`, `min_runtime_seconds`,
    `require_files`, `forbid_files`). Stdlib `tomllib` parses
    it; no third-party deps.
  - **Overlay discipline**. The harness mounts the game install
    as C: read-fall-through, then layers a per-run scratch
    `c-overlay/` on top. Every engine write (DSUN.EXE truncates
    `DARKRUN.GFF` on boot; the overlay catches it) lands in
    `/tmp/repro-<id>-XXXX/c-overlay/` and the `.games/` tree
    stays byte-identical. `verify-install` is the canary.
  - **Factory saves staged automatically**. DSUN.EXE expects
    `DARKSAVE.GFF` / `CHARSAVE.GFF` / `BACKSAVE.GFF` at C:\\;
    GOG ships them under `__support/save/`. The driver copies
    them into the overlay before launch so every fixture
    inherits a clean baseline; per-fixture `copy_files`
    overrides shadow factory copies on name collision.
  - **DOSBox driver**. `repro.py` builds the dosbox-staging
    command line (mounts, optional `imgmount` for DS2 CD audio,
    one `-c` per trigger command, `--exit`), enforces the
    wall-clock budget with `subprocess.wait(timeout=N)` and a
    SIGTERM-then-SIGKILL fallback, and evaluates pass criteria
    against globs under the D: scratch drive only.
  - **MEL audio gotcha documented**. With the factory
    `SOUND.CFG`, MEL aborts on `MIDI Detect Fail` / `DSP Detect
    Fail` and DSUN.EXE exits in <1 s (the same error family as
    `docs/reference/known-bugs.md` §2.6). Running `sound_ds.exe` once
    writes a `SOUND.CFG` that gets MEL through detect; the
    `ds1-smoke` fixture ships that file as a 59-byte asset (no
    game IP, just driver-id + integer settings) and stages it
    via `[setup].copy_files`. The README has the recipe for
    cribbing it into new fixtures.
  - **Local-first**. DOSBox-Staging probes OpenGL at init, so
    `SDL_VIDEODRIVER=dummy` is unsupported; the harness is a
    real interactive tool that opens a window on the user's
    Wayland / X session. No CI / headless mode; not in scope
    for v0.1.0.
  - **`ds1-smoke` fixture**. DS1 boots into the main menu and
    survives 25+ s without DOSBox crashing on its own; the
    harness SIGTERMs at the 30 s budget. **PASS** end-to-end
    against a clean `.games/ds1/` GOG 1.10 install.
  - **DS2 path wired but not yet validated**. `configs/ds2.conf`
    issues `imgmount e <game-dir>/game.ins -t iso` for the CD
    cue sheet. No `ds2-smoke` fixture in v0.1.0 (needs a
    captured DS2 `SOUND.CFG`); queued for v0.2.0.
  - **Out of scope (intentional)**. Input automation, video
    capture (`scratch/<bug-id>/repro.mp4`), differential capture
    (run-with-patch vs without), CI / headless mode, DOSBox-X
    support, cross-platform. The roadmap's Phase 2 tickboxes
    are updated to reflect this: harness done, bug-trigger
    automation rolls into v0.2.0+.
  - **`roadmap.md` Phase 2**: 1 box ticked (DOSBox configured),
    1 partial (`save-state library` ships the schema +
    `ds1-smoke`), 2 remaining (recording wrapper, differential
    capture).
  - **Unlocks**. With the harness in place, future darkfix
    patch fixes get a one-command regression test from day one.

- **`tools/region-render/` v0.5.0** lands the DSUN.EXE RE pass
  for DS1 per-region palette selection and adjusts the default
  fallback to match what the engine actually does. The full
  write-up lives in [`docs/reference/dsun-exe-re.md`](docs/reference/dsun-exe-re.md).
  - **DSUN.EXE finding (DS1)**: located the per-region palette
    routine at file offset `0x56ad3..0x56b00`. The engine calls
    a single `load_resource(fourcc, id, far *buf)` helper twice
    in sequence: `CMAT[id]` first (a colour remap delta), then
    `CPAL[id]` as a fallback (a full 768-byte palette). The
    same `si` register supplies the id to both calls; `si` is
    a region-derived family id that resolves to 200 or 300 in
    `RESOURCE.GFF`. `PAL :1000` (the v0.4.x default) is not in
    the engine's region-render path; it's the menu / title
    palette.
  - **DSUN.EXE finding (DS2)**: zero CMAT or CPAL FOURCC
    pushes anywhere in DS2's `DSUN.EXE`. DS2 reverted to plain
    `PAL` lookups for region work; the engine uses a different
    `load_resource` entry point (`0128:04ab` vs. DS1's
    `0001:04a4`).
  - **Default-fallback change**: when no palette flag is set
    and the region GFF has no inline palette (i.e. the DS1
    case), v0.4.x fell back to `RESOURCE.GFF:PAL :1000` (which
    renders off-camera void as pink). v0.5.0 tries
    `RESOURCE.GFF:CPAL:200` first, falling back to `PAL :1000`
    only if `CPAL:200` isn't present. The CLI emits a one-line
    stderr note explaining which fallback resolved and how to
    override (`--palette-preset ds1-pink` brings back the
    v0.4.x look). DS2 regions are unaffected; their inline
    palette still wins before the fallback ladder runs.
  - **What's still open**: tracing the caller of the CMAT/CPAL
    load site back to where `si` is set would give us the
    per-region (not per-family) palette map. Animated palette
    colours (`VGAColorCycle` in the DSO symbol table) still
    need a separate RE pass. Both queued for a future release;
    docs/reference/dsun-exe-re.md §4 lists the open items in priority
    order.
  - **New doc**: `docs/reference/dsun-exe-re.md`, the maintainer's index
    into the engine binary. Covers binary layout, the shared
    `load_resource` calling convention, the CMAT/CPAL routine,
    and a reproducible recipe for the byte-pattern search that
    yielded the findings.
  - **VERSION**: 0.4.0 -> 0.5.0.

- **`tools/region-render/` v0.4.0** adds a `--palette-preset`
  flag for one-knob DS1 palette switching and documents the
  per-region-palette + animated-palette gaps honestly.
  - **New CLI flag** `--palette-preset <name>` resolves to a
    sibling `RESOURCE.GFF` chunk:
    - `ds1-pink` -> `PAL :1000` (v0.1.0 default, bright pink
      off-camera void)
    - `ds1-rust` -> `CPAL:200` (rusty-red Athasian look)
    - `ds1-deep-red` -> `CPAL:300` (darker variant)
    The preset takes precedence over `--palette` /
    `--palette-file` so modders reaching for "make my DS1
    region look right" have the obvious knob.
  - **Negative-result survey for per-region DS1 palette
    selection**: checked `RESOURCE.GFF`'s 2 `CMAT` chunks
    (undocumented in libgff; sizes 41,368 + 21,643 bytes,
    suggest substantial remap tables but no consumer code),
    `DARKRUN.GFF` (credits only), region GFFs themselves (no
    palette chunks), `dsun_music/region-tool` (expects
    explicit `--pal`), and `dso-online`'s symbol table (no
    obvious selection routine). Conclusion: per-region DS1
    palette selection needs `DSUN.EXE` reverse-engineering
    that's beyond v0.4.0; queued. README v0.4.0 section
    documents the trail.
  - **Animated palette colours** also need DSUN.EXE RE (the
    `dsun_music/region-tool` Java source carries a TODO at
    line 180); queued for v0.5.0+.
  - **VERSION**: 0.3.0 -> 0.4.0.

- **`tools/region-render/` v0.3.0** adds the **entity sprite
  layer**. ETAB records (8 bytes each) place sprites at
  `(x - ojff.x_offset, y - ojff.y_offset - y_offset)` with
  optional horizontal mirroring; each record's `ojff_number`
  resolves through `OJFF` to a `BMP ` chunk. Entities
  composite on top of walls + tiles; palette-index-0 pixels
  stay transparent.
  - **Per-game source files**: DS1 entity art lives in
    `SEGOBJEX.GFF` (2,775 OJFF + 2,419 BMP). DS2 entity art
    lives in `OBJEX.GFF` (4,479 OJFF + 3,727 BMP). CLI auto-
    detects the sibling file by name.
  - **New CLI flags**: `--entities-from <path>` (explicit
    source), `--no-entities` (skip the entity pass).
  - **New API**: `RegionMap::with_entities_from(&mut self,
    &Gff)`, `RegionMap::entity_sprite_count()`. New public
    fields: `entities: Vec<EntityRecord>`, `missing_entity_ids`,
    `entity_decode_failures`. New struct `EntityRecord { x, y,
    y_offset, mirrored, ojff_number }`.
  - **WallSprite gains `x_offset` / `y_offset` fields** to
    carry OJFF anchor metadata (walls leave both at 0; entity
    sprites use them to position correctly).
  - **`overlay_sprite_mirrored`** helper: flips the sprite
    horizontally during compositing for `byte5 & 0x80` records,
    per `RegionTool.java:346`.
  - **Corpus result** (GOG 1.10): 53 regions render with the
    full entity layer; **26,587 ETAB records, 8,223 distinct
    entity sprites loaded, 0 missing-entity ids, 0 OJFF/BMP
    decode failures**. With image-extract v0.2.0 at 99.95%
    bitmap coverage, region screenshots now match what a
    player sees in-game.
  - **Visual spot-check**: DS2 RGN001 renders the starting
    village with trees, mushrooms, stone arches, ruined
    castle, vegetable garden, hut interiors, all in correct
    position. DS1 RGN02 renders a desert biome with cacti,
    plants, NPC silhouettes, and a campfire structure.
  - **Out of scope**: animated palette colours (v0.4.0);
    per-region DS1 palette discovery (needs DSUN.EXE RE).
  - **VERSION**: 0.2.0 -> 0.3.0.

- **`tools/save-inspect/` v0.3.0** ships DS2 combat partial-
  decode upgrades and a new `diff` subcommand for comparing two
  CHARSAVE.GFFs. Full DS2 schema RE rolls to v0.4.0.
  - **DS2 combat partial decode**: v0.2.0 surfaced only the
    character name + raw hex. v0.3.0 decodes the DS1-shared
    prefix (the first 24 bytes: HP, PSP, char_index, id,
    ready/weapon/pack item indices, data_block,
    special_attack, special_defense) since hex inspection
    confirms those fields match DS1 byte-for-byte on the GOG
    1.10 corpus. The 6-byte stats block is heuristically
    located 8 bytes before the character-name field; the
    candidate is accepted only when all six bytes fall in the
    1..30 D&D 2e stat range. Empirical: this anchor matches
    every DS2 CHARSAVE record tested (HP 81, PSP 144, stats
    20/21/19/20/20/17 for Anathea, etc.).
  - **New `diff` subcommand**: `save-inspect.py diff a.GFF
    b.GFF` produces a structured JSON diff. Each change record
    carries a `path` (list of keys / indices through the
    summary), a `kind` (`value_changed`, `chunk_added`,
    `chunk_removed`, `type_changed`, `list_length_changed`,
    `added`, `removed`), and the before/after values. Goes
    through the existing `summarise` pipeline so DS1's full
    decoded fields show field-level diffs and DS2's partial-
    decode fields show the same partial surface.
  - **CLI restructure**: the binary still defaults to the
    v0.1.x `inspect` behaviour when called with a single file
    argument. The `diff` subcommand is dispatched explicitly
    by manual argv inspection (argparse subparsers couldn't
    coexist with the positional `file` argument cleanly).
    Both flows take `-o <path>` for file output and `--pretty`
    for indented JSON.
  - **New helpers**: `_diff_dict`, `_short`, `diff_summaries`,
    `_build_inspect_parser`, `_build_diff_parser`. Stdlib-only
    Python; no dependencies added.
  - **Out of scope**: full DS2 schema RE for the 66-byte
    character record + the remaining 7-byte tail on the
    49-byte combat record. Needs cross-reference saves.
    Tracked for v0.4.0.
  - **VERSION**: 0.2.0 -> 0.3.0.

- **`tools/region-render/` v0.2.0** ships the **wall layer**.
  `GMAP`'s low 5 bits per tile-byte are a wall-sprite index;
  each non-zero index looks up a `WALL` chunk at id
  `region_number * 100 + wall_index - 1` (per
  `RegionTool.java:274`). Walls composite on top of the
  background tile layer, bottom-aligned and horizontally
  centered, with palette-index-0 treated as transparent.
  - **WALL chunks live in `GPLDATA.GFF` on DS1** (664 chunks
    at ids 100..4509; corpus confirmed). The CLI default
    auto-detects the sibling `GPLDATA.GFF` next to the input
    region GFF and reads walls from there. `--walls-from
    <path>` overrides; `--no-walls` skips the layer entirely.
  - **DS2 wall story is TBD**: no `WALL` chunks observed in
    any DS2 GFF as of the GOG 1.10 corpus. The decoder runs as
    a no-op there; v0.2.x will revisit when the storage
    location surfaces.
  - **New API**: `RegionMap::with_walls_from(&mut self, &Gff)`
    indexes the WALL chunks referenced by this region's GMAP.
    `RegionMap::wall_sprite_count()` reports the count. New
    public fields: `gmap`, `region_number`, `missing_wall_ids`,
    `wall_decode_failures`. New const `GMAP_WALL_INDEX_MASK =
    0x1F`.
  - **Corpus**: 53 regions render with walls (35 DS1 + 18 DS2);
    350 distinct DS1 wall sprites loaded; 3 missing-wall ids
    (edge cases, harmless); 0 WALL decode failures.
  - **Out of scope for v0.2.0**: `ETAB` entity sprites,
    animated palette colours, per-region DS1 palette
    discovery, DS2 wall discovery.
  - **VERSION**: 0.1.0 -> 0.2.0.

- **`tools/image-extract/` v0.2.0** adds PLAN frame support and
  fixes PLNR's cross-byte bit-chomp. Corpus coverage jumps from
  67% (1,328 / 1,976 frames) to **99.95% (1,975 / 1,976)**;
  the lone non-decoded frame is a malformed chunk that fails
  header parsing.
  - **PLAN decoder**: bit-packed dictionary, no RLE.
    `bits_per_symbol`-bit symbols read big-endian from the
    post-dictionary stream; each symbol indexes the dictionary;
    dictionary value 0 means "transparent" (palette index 0
    in the output buffer). Format spec ported from
    `dsun_music`'s `ImageReading.readPlanarImageFrame`
    (MIT, attributed in code), originally RE'd from DSUN.EXE
    file offset 0x1A1B0.
  - **PLNR fix**: v0.1.0 used libgff's 4-bit-rotated chomp
    (`bit_offset = 4 - (bits_read % 8)`) which silently rejects
    boundary-crossing reads. 410 of 855 corpus PLNR frames hit
    this case; v0.1.0 reported them as `PlnrSplitBits` errors.
    v0.2.0 routes PLNR through the same standard big-endian
    bit chomper PLAN uses; every previously-skipped frame
    decodes cleanly. The RLE-state machine on top of the
    chomper is unchanged.
  - **New private helper**: `BigEndianBitChomper` reads `n`
    bits MSB-first across byte boundaries. Mirrors
    `dsun_music.BitChomper` with `ByteOrder.BIG_ENDIAN`.
    Reusable for any future bit-stream decode (e.g. when a
    different frame format shows up that doesn't bake in the
    libgff rotation).
  - **No CLI changes**. Existing `image-extract --kind ... --id
    ... -o frame.png` and `--all --output dir` invocations
    behave identically; they just decode more frames.
  - **Tests**: 5 unit + 1 corpus smoke (unchanged in shape);
    the corpus smoke's stat-printing now breaks down errors
    by kind so future regressions are visible. Decoded-frame
    count asserted in the new headline: 1,975 / 1,976.
  - **VERSION**: 0.1.0 -> 0.2.0.

- **`tools/gpl-asm/` v0.4.0** ships the label-relative `Editor`
  API and arbitrary user-chosen label names in the text parser.
  Together they make `gpl-asm` author-friendly: modders can
  reason about positions by name rather than raw byte offset.
  - **Editor extensions**:
    - `Editor::from_result` seeds a `name -> offset` map from
      `result.cfg.labels` (with the v0.4.6
      function-name decoration stripped). Persists through
      edits.
    - New methods: `label_offset(name)`, `labels()`,
      `add_label(name, at_offset)`,
      `insert_before_label(name, instr)`,
      `delete_at_label(name)`,
      `replace_at_label(name, with)`.
    - `EditError::NoLabel { name }` is the new error variant
      for missing labels.
    - Every edit operation shifts the label map by the same
      delta it applies to instruction offsets and branch
      targets; labels at the deleted offset are removed.
  - **Parser extensions**:
    - `collect_labels` accepts any ASCII identifier (letter or
      underscore head + alphanumerics / underscores) as a
      label declaration. User-chosen labels resolve to the
      offset of the instruction line that follows them.
    - `try_parse_label_ref` resolves any identifier present in
      the labels map, not just the `label_0x` / `entry_0x`
      prefixes. Variable parsing (`SHORT[id]`) runs first so a
      `GNUM[1]` token can never be confused with a label
      called `GNUM`.
    - `is_valid_label_ident` rejects names colliding with
      operator words (`and`, `or`), keyword tokens (`NAME`,
      `RETVAL`, `COMPLEX`, `INTRODUCE`, etc.), and variable
      shorts (`GNUM`, `LSTR`, ...). These would shadow real
      tokens during param parsing.
  - **Tests**: 3 new editor unit tests
    (`editor_seeds_labels_from_cfg`,
    `insert_before_label_shifts_label_offsets`,
    `user_chosen_label_resolves_via_add_label`) and 3 new
    parser unit tests (`user_chosen_label_in_branch_param`,
    `user_label_with_underscore_and_digits`,
    `parser_rejects_label_named_after_variable_short`).
    gpl-asm tests: 23 unit (was 17) + 2 corpus integration.
    Workspace total: 97 -> 103.
  - **Out of scope for v0.4.0**: macros / forward-reference
    syntax beyond `label:`; `gpl_search` raw_tail composition
    sugar in user-authored text. Queued for v0.5.0.
  - **VERSION**: 0.3.0 -> 0.4.0.

- **`tools/gpl-asm/` v0.3.0** ships **structural edits**. New
  `Editor` API wraps a `DisasmResult` and exposes
  `insert_instruction(before_offset, instr)`,
  `delete_instruction(at_offset)`, and
  `replace_instruction(at_offset, with)`. Branch targets and
  subsequent instruction offsets shift automatically.
  - **Module**: `tools/gpl-asm/src/edit.rs`. Exported as
    `gpl_asm::edit::{Editor, EditError, retarget_branches,
    can_edit_opcode}`.
  - **Branch retargeting**: works on the seven branch opcodes
    (`gpl jump` 0x12, `gpl local sub` 0x13, `gpl ifcompare`
    0x27 (param[1] only), `gpl if` 0x3E, `gpl else` 0x3F,
    `gpl while` 0x63, `gpl wend` 0x64). Targets `>=
    cutoff_offset` shift by `delta`; targets below are left
    alone. `gpl global sub` (0x14) intentionally not retargeted
    (its target offset is in a different chunk).
  - **Length recompute via the encoder**: `Editor` calls
    `encode_instruction` on the newly-built instruction to count
    its bytes, so the user doesn't manually compute lengths.
  - **`Editor::make_instruction(opcode, params, raw_tail)`**
    and **`make_simple(opcode)`** are convenience builders that
    set `mnemonic` / `offset` / `length` correctly.
  - **Order-of-operations**: replace swaps the new instruction
    in BEFORE retargeting, so the new instruction's own branch
    params participate in the shift (matters when a patch
    inserts a forward-jump whose target shifts with the insert).
  - **Tests**: 6 new unit tests
    (`insert_endif_at_start_shifts_following`,
    `insert_shifts_branch_target_after_insertion_point`,
    `delete_shifts_branch_target_down`,
    `replace_with_same_length_keeps_offsets`,
    `replace_with_longer_shifts_following_and_branches`,
    `missing_offset_errors`). gpl-asm tests: 17 unit (was 11)
    + 2 corpus integration. Workspace total: 91 -> 97.
  - **Out of scope**: label-relative inserts; constructing
    Search-shaped instructions with raw_tail bytes. Both queued
    for v0.4.0.
  - **VERSION**: 0.2.1 -> 0.3.0.

- **`tools/gpl-asm/` v0.2.1 + `tools/gpl-disasm/` v0.4.6** close
  the labelled-text round-trip to **600 / 600 byte-identical**.
  v0.2.0 hit 456/456 of the `--no-labels` form; v0.2.1 handles
  the default (labelled) form including Search chunks.
  - **`gpl-disasm v0.4.6` changes**:
    - `render_text(&DisasmResult, labels_on: bool) -> String`
      moves into the library (was in the binary).
    - Branch params strip the `" (function_name)"` decoration
      from label names. Declaration lines keep the full
      decorated form. Modders still see the function name on
      the label declaration; the param stays a clean
      identifier the parser can round-trip.
    - `target_aliases`-redirected branches (pointing at a
      `gpl else` opcode) render as raw integers in the param.
      The labelled form was lossy for those cases; the
      integer is the round-trippable byte-level source of
      truth. The label declaration still appears at the post-
      else continuation offset.
    - `Instruction::Display` and `render_text` emit a
      `; raw_tail=HEX` trailer when the instruction has a
      `raw_tail` (top-level `gpl_search`).
    - `Expression::RetVal::Display` emits a `raw_tail=HEX`
      sentinel inside `RETVAL(...)` when `inner_raw_tail` is
      set (nested-Search case).
  - **`gpl-asm v0.2.1` changes**:
    - Pre-scan pass for `label_0xNNNN:` /
      `entry_0xNNNN[ (function_name)]:` declarations, building
      a `name -> offset` map. Function-name decoration is
      stripped (matching the v0.4.6 renderer).
    - Branch params that name a label resolve to
      `Immediate14 { value: offset }` via the map.
    - `; raw_tail=HEX` trailers parse into
      `Instruction.raw_tail`.
    - `raw_tail=HEX` sentinels inside `RETVAL(...)` parse
      into `Expression::RetVal::inner_raw_tail`.
    - Sign-vs-operator heuristic for `-` is now state-aware:
      `-DIGIT` is a sign on a signed integer literal only at
      the start of an expression sequence (or after an
      open-paren / operator). After a value-producing token
      (close-bracket, close-paren, end of a variable
      identifier, end of an integer literal), `-DIGIT` is an
      op followed by a positive value. This is needed for the
      unspaced RetVal rendering: `GNAME[33]-2i8` is three
      tokens (`Variable`, `Op::Minus`, `ImmediateByte`), not
      a `Variable` followed by a signed literal.
  - **Corpus test**: `tests/text_roundtrip.rs` no longer skips
    Search-containing chunks and uses the labelled form
    (`render_text(&result, true)`). **600 / 600** byte-identical
    round-trip. The existing JSON-mode corpus test
    (`tests/corpus_roundtrip.rs`) still passes 600/600.
  - VERSIONs: `gpl-disasm` 0.4.5 -> 0.4.6; `gpl-asm` 0.2.0 ->
    0.2.1. Workspace tests: 91 (unchanged).

- **`tools/gpl-asm/` v0.2.0** adds a **text-listing parser**.
  Modders can edit `gpl-disasm`'s human-readable output and
  reassemble. Same encoder, new front-end.
  - **`gpl_asm::parse(&str) -> Result<DisasmResult, ParseError>`**
    is the new entry point. Accepts the exact format
    `Instruction::Display` produces with `--no-labels`:
    `OOOO  HH  MNEMONIC               <params>  ; trailer`,
    one instruction per line. Comments (`;`-prefixed) and label
    declaration lines (`label_0x...:`, `entry_0x...:`) are
    ignored; v0.2.x will resolve labels.
  - **Expression parser**: every Display form is invertible.
    Integer literals (`5`, `5i8`, `5i32`, `-5i8`), strings
    (`"escaped"` / `INTRODUCE` / `UNCOMPRESSED`), variables
    (`GNUM[1]`, `GNUM+[300]`, ...), `NAME(-5)`, `RETVAL(mnem
    args)`, `COMPLEX(0xtag, ctx, depth=N, [elements])`, parens,
    and the 15 binary operators (longest-match: `&~` beats `&`,
    `>=` beats `>`, etc.). Sign vs operator on `-`: `-DIGIT` is
    a sign (no surrounding spaces); ` - ` is the op (the
    renderer always wraps top-level ops in spaces). `+` is
    always an operator (i8/i32 literals never render with an
    explicit `+`).
  - **CLI**: input format is auto-detected from the file
    extension (`.json` -> JSON, anything else -> text);
    `--json` / `--text` force a mode. `--all-from <dir>` reads
    both `.json` and `.asm`/`.txt` files per-entry, encoding
    each to a matching `.bin`.
  - **Text-roundtrip corpus** (GOG 1.10 DS1+DS2 GPLDATA, 600
    aligned chunks): `bytes -> disassemble -> render text ->
    parse -> encode` is byte-identical for **456 / 456**
    non-Search chunks. The 144 Search-containing chunks are
    skipped, for the same reason as v0.1.0 had to skip them in JSON
    mode before v0.1.1: their `raw_tail` side bytes aren't in
    the text format. v0.2.x adds a `; raw_tail=hex...` trailer
    annotation to close that gap.
  - **Encoder relaxation**: dropped a `LengthMismatch`
    sanity-check in `encode`. The parser can only estimate
    `DisasmResult.total_bytes` by re-doing the encoder's work;
    the corpus round-trip already catches real encoder bugs by
    comparing against the source bytes, so the redundant check
    was making the encoder over-strict on parsed input. A
    `debug_assert_eq!` still fires in debug builds when the
    field disagrees with the encoded length.
  - **Tests**: new `tests/text_roundtrip.rs` (1 test, 456
    chunks asserted byte-identical). Existing JSON-mode corpus
    round-trip (`tests/corpus_roundtrip.rs`) still passes
    600/600.
  - **VERSION**: 0.1.1 -> 0.2.0.

- **`tools/gpl-asm/` v0.1.1 + `tools/gpl-disasm/` v0.4.5** close
  the corpus round-trip to **600 / 600 byte-identical**. v0.1.0
  shipped at 456/600 because `gpl_search` (0x33) has side bytes
  (a 2-byte range argument plus per-iteration field / type / 0x53
  markers) that the disasm IR didn't capture. v0.4.5 adds two
  optional preservation fields and v0.1.1 consumes them.
  - **New `gpl-disasm` fields** (both `#[serde(default,
    skip_serializing_if = "Option::is_none")]` so JSON for
    non-Search instructions is byte-identical to v0.4.4):
    - `Instruction.raw_tail: Option<Vec<u8>>`: top-level Search.
    - `Expression::RetVal::inner_raw_tail: Option<Vec<u8>>`:
      Search nested inside `GPL_RETVAL` (143 of 144 cases).
    Captured by `read_instruction_params_with_depth` from the
    bytes consumed past the first expression. `params[1..]`
    still gets the trailing expressions populated for
    downstream text/dialog consumers; the reassembler uses
    `params[0] + raw_tail` exclusively.
  - **Encoder logic** in `gpl-asm`: when handling
    `ParamSpec::Search` (either top-level or via the `RetVal`
    branch's inner-Search case), write `opcode +
    encode(params[0]) + raw_tail`. If `raw_tail` is None (i.e.
    the JSON came from a pre-v0.4.5 disassembler), the encoder
    errors with a clear "needs gpl-disasm v0.4.5+" message
    rather than silently emitting wrong bytes.
  - **Corpus test** in `tests/corpus_roundtrip.rs`: no more
    Search skip-list. Asserts every aligned GPL/MAS chunk in
    DS1+DS2 GPLDATA round-trips byte-identical. **600 / 600.**
  - **Breaking API change** (additive on data, additive on
    pattern surface): `Expression::RetVal` pattern matches need
    a `..` rest pattern or to name `inner_raw_tail`. Internal
    `gpl-disasm` Display impl and tests updated; external
    consumers in this workspace (`dialog-extract`,
    `region-render`, `image-extract`) don't pattern-match
    `RetVal` so they're unaffected.
  - VERSIONs: `gpl-disasm` 0.4.4 -> 0.4.5; `gpl-asm` 0.1.0 ->
    0.1.1.

- **`tools/gpl-asm/` v0.1.0** ships (new Rust crate; Phase 5
  first deliverable). Round-trip reassembler that takes the
  `gpl-disasm --json` output and emits byte-identical bytecode.
  The other half of the GPL loop with `gpl-disasm`.
  - **Corpus** (GOG 1.10 DS1+DS2 GPLDATA, 600 GPL/MAS chunks):
    **456 chunks round-trip byte-identical**; 144 are skipped
    because they contain `gpl_search` (0x33), whose side bytes
    aren't captured in `gpl-disasm`'s v0.4.4 IR. 0 mismatches,
    0 encode failures on the non-skipped set.
  - **`encode(&DisasmResult) -> Vec<u8>`** is the load-bearing
    API. `encode_instruction` and `encode_expression` cover
    piecewise use; `pack_compressed_string` packs the 7-bit
    bitstream that complements gpl-disasm v0.4.3's lossless
    decoder. `EncodeError` enumerates the rejection cases
    (`BestEffortInstruction`, `UnsupportedOpcode`,
    `BadParamShape`, `UnknownToken`, `LengthMismatch`).
  - **Special-shape opcode handlers**:
    - `gpl_load_variable` (0x16, 27,394 occurrences across
      DS1+DS2): re-emit the datatype byte from
      `Variable.var_kind`/`extended` or from `ComplexAccess.tag`.
    - `gpl_menu` (0x48, 1,314 occurrences): emit the name
      expression + 3-expression entries + the 0x4A terminator.
    - `gpl_setrecord` (0x40, 139 occurrences): emit the
      access-complex body raw + one trailing expression.
    - `gpl_log` (0x2C, 0 occurrences): emit one packed-string
      payload. Encoder present for completeness.
    - `gpl_search` (0x33, 2 top-level + 143 RETVAL-nested):
      rejected. v0.1.x adds preservation.
  - **CLI**: `gpl-asm chunk.json -o chunk.bin` for single
    chunks; `gpl-asm --all-from disasm/ -o asm/` for bulk
    re-encoding of every `*.json` in a directory. Matches the
    `--all` shape used by `gpl-disasm` and `image-extract`.
  - **Tests**: 11 unit (per-Expression-variant round-trips,
    7-bit packed-string round-trip including a `\t`-preserving
    case, `Op::to_byte` and `VarKind::to_tag` inverses) + 1
    corpus round-trip (`tests/corpus_roundtrip.rs`). The
    corpus test runs through every aligned GPL/MAS chunk in
    `.games/ds1/GPLDATA.GFF` and `.games/ds2/GPLDATA.GFF`,
    skips `gpl_search`-containing chunks, and asserts
    byte-identical against the source on the rest.
  - **VERSION**: 0.1.0. Workspace test count: 78 + 11 + 1 =
    **90**.

- **`tools/gpl-disasm/` v0.4.4** adds `Deserialize` impls on
  every public Serialize-able type so the new `gpl-asm` crate
  can consume the same JSON output. Mechanical addition across
  `DisasmResult`, `Instruction`, `Expression`, `Cfg`,
  `BasicBlock`, `Edge`, `TerminatorKind`, `EdgeKind`,
  `CrossChunkCall`, `UnresolvedEdge`, `GlobalCfg`, `ChunkNode`,
  `CrossEdge`, plus leaf enums `VarKind`, `Op`, `StringSubType`.
  - **Two side-effect type changes** (both for
    deserialisability of the static-string fields):
    - `Expression::RetVal::inner_mnemonic`:
      `Option<&'static str>` -> `Option<Cow<'static, str>>`.
      Mirrors the v0.4.2 outer-mnemonic change. JSON output is
      unchanged.
    - `UnresolvedEdge.reason`: `&'static str` ->
      `Cow<'static, str>`. Internal constructors use
      `Cow::Borrowed`. JSON output unchanged.
  - **Public API additions**: `VarKind::from_tag` and
    `Op::from_byte` are now `pub` (were crate-private). New
    `VarKind::to_tag(self) -> u8` and `Op::to_byte(self) -> u8`
    methods round out the inverse pair, used by `gpl-asm`'s
    encoder.
  - **VERSION**: 0.4.3 -> 0.4.4.

- **`tools/gpl-disasm/` v0.4.3** makes the 7-bit packed-string
  decoder lossless. Prerequisite for `gpl-asm` v0.1.0's
  byte-identical round-trip reassembler.
  - **Behaviour change**: `decode_compressed` used to map every
    7-bit value outside `0x20..=0x7E` to `0x20` (space) for
    display safety. v0.4.3 emits every byte verbatim. The
    original chunks ship real formatting codes (TAB, line feed)
    inside packed-string payloads; the lossy mapping made
    byte-identical re-encoding impossible.
  - **Corpus impact**: 19 strings across DS1+DS2 GPLDATA (0.05%)
    now decode to their original byte sequence rather than to
    a sequence of spaces. The visible glyph for a TAB or LF
    when rendered as text is still close to a space, so
    consumers may not notice the difference; JSON consumers see
    `\u00XX` escapes for those bytes.
  - **Spike methodology**: a standalone Python encoder
    prototype (see commit's pre-implementation work for
    gpl-asm v0.1.0) round-tripped 36,700 / 36,719 (99.95%) of
    corpus `ImmediateString` payloads byte-identical before this
    change; the 19 misses were exactly the lossy-decode cases.
    After v0.4.3 the encoder algorithm has the correct byte
    sequence to reproduce on every string; the formal corpus
    round-trip test lands with gpl-asm v0.1.0's
    `tests/corpus_roundtrip.rs`.
  - **Tests**: 1 new unit test
    (`read_text_compressed_preserves_non_printable_bytes`)
    pinning the lossless contract on a payload that encodes
    `\x09` (TAB). gpl-disasm test count: 45 unit + 2
    integration (was 44 + 2).
  - **VERSION**: 0.4.2 -> 0.4.3. Cargo.toml synced.

- **`tools/dialog-extract/` v0.4.0** resolves LSTRING references
  and expands `gpl global sub` calls inline. Combined effect on
  the corpus: **893 unresolved LSTRING refs (v0.3.0) drop to 32
  unresolved (v0.4.0), a 96.4% reduction**. DS1: 475 -> 25
  (94.7%); DS2: 418 -> 7 (98.3%).
  - **LSTR-slot resolution (path-aware)**: scripts populate one
    of 10 runtime `LSTR` slots (`MAXLSTRINGS = 10` per libgff
    `include/gff/str.h`) via `gpl_string_copy` (0x0A) writes;
    `gpl_menu` / `gpl_print_string` reads then pull the slot's
    contents. v0.4.0 tracks slot writes path-by-path inside
    `_walk_tree` alongside the existing `speaker_state`. Each
    block node gains a `lstr_state_entry` snapshot. Source
    kinds recorded:
    - `inline`: param[1] was an immediate literal. Direct
      resolution.
    - `gstring`: param[1] was a `GSTRING[id]` variable; recurses
      through `--text-source`.
    - `lstring`: param[1] was another LSTR slot; chained
      resolution with cycle protection.
    - `computed`: anything else (accumulator math, complex
      record access). Read resolves to `None` so the slot
      doesn't silently fall back to a stale value.
  - **Linear-scan baseline** for the flat `strings` list: a
    single forward pass over each chunk's instructions builds a
    chunk-level snapshot. Less accurate than path-aware (~80%
    vs ~96%) but needs no CFG context, so it works for non-tree
    consumers.
  - **LSTR over-count bug fix**: v0.3.0 emitted the `LSTR`
    *destination* of every `gpl_string_copy` as a bogus
    "unresolved LSTRING ref". v0.4.0 skips param[0] for that
    opcode. Flat-list size shrinks by exactly the LSTR-write
    count (220 DS1, 319 DS2).
  - **Inter-chunk dialog tree walking**: `gpl global sub`
    (0x14) call sites now expand inline as `cross_chunk_call`
    subtrees under the calling block's `children`. v0.4.0
    builds an in-memory chunks index keyed on `(kind, id)`,
    walks the callee from `target_offset` with the caller's
    `speaker_state` and `lstr_state` flowed through (shallow
    copies), and recurses with a `cross_chunk_visited` set to
    break cycles. Modifications inside the callee do NOT
    propagate back to the caller's continuation: dialog-extract
    is not a runtime simulator.
    - Resolved expansions: 666 (DS1) + 806 (DS2) inlined call
      trees.
    - Cycle markers: 223 (DS1) + 192 (DS2) recursive references
      properly halted.
    - Other unresolved: 4 + 14 `target_offset_not_a_block_leader`
      (mid-function calls), 2 `callee_not_loaded` (cross-GFF
      calls), 0 `depth_cut` on the corpus.
  - **New types in the JSON output**:
    - Per `block` node: `lstr_state_entry: dict[int, dict]`
      snapshot.
    - Per `block` node `children`: optional
      `{kind: "cross_chunk_call", at, target_chunk,
      target_offset, target_file_id, target_label, subtree, ...}`
      with `unresolved: true` + `reason` when the callee can't
      be expanded.
  - **Headline corpus** (GOG 1.10): 600 / 600 chunks build a
    tree; DS1 17,699 string records (was 17,926); DS2 28,354
    (was 28,685). The drop is the v0.4.0 over-count fix
    removing 220 + 319 = 539 phantom unresolved entries.
  - Stdlib-only Python; no new dependencies. Reuses gpl-disasm's
    per-chunk `cross_chunk_calls` metadata (indexed since
    gpl-disasm v0.3.0) for the inter-chunk walker.
  - Roadmap Phase 4 dialog-extract v0.4.0 box ticked.

- **`tools/region-render/` v0.1.0** ships (new Rust crate; closes
  Phase 4). Renders a region GFF's background tile layer
  (`RMAP` for DS1 or `MAP ` for DS2) as a 2048 x 1568
  palette-indexed PNG. Walls (`GMAP` lower 5 bits + `WALL`
  chunks), entities (`ETAB` + `OJFF`), animated colours, and
  GMAP flag visualisation are all v0.2+ work.
  - **Ports from `JohnGlassmyer/dsun_music`** (MIT,
    `region-tool/RegionTool.java`):
    - Region geometry constants (128 x 98 tiles, 16 x 16 px).
    - `RMAP` / `MAP ` layout (row-major byte grid, each byte =
      TILE resource id).
    - Palette discovery rule (inline first, explicit `--pal`
      override second).
  - **Reuses `image-extract`**: `Palette::from_bytes` for the
    768-byte `PAL `/`CPAL` chunks; `Bitmap::from_bytes` +
    `decode_frame(0)` for each `TILE`. v0.1 expects 16 x 16
    frames and treats anything else as a soft decode failure.
  - **Soft-decode of malformed TILEs**: DS2 region GFFs ship a
    15-byte sentinel `TILE` id `0` that can't be parsed as a
    bitmap. v0.1 records these as `TileDecodeFailure` rows
    rather than hard-failing; the sentinel isn't referenced by
    `MAP ` so it has no visible effect.
  - **CLI**: `region-render <RGN.GFF> -o out.png` with optional
    `--palette <gff>:<KIND>:<id>` or `--palette-file <raw>`. The
    DS1 default fallback is `RESOURCE.GFF:PAL :1000` in the same
    directory as the input.
  - **Library**: `RegionMap::from_gff(&Gff, Palette)`,
    `RegionMap::render_indexed() -> Vec<u8>`,
    `RegionMap::write_png(path)`, plus `inline_palette(&Gff) ->
    Option<Palette>` for callers building their own resolution.
  - **Tests**: 6 unit + 1 corpus smoke. The corpus test renders
    every `RGN*.GFF` in DS1+DS2 and asserts the rendered buffer
    is exactly `REGION_PIXEL_WIDTH * REGION_PIXEL_HEIGHT` bytes;
    no panics required.
  - **Corpus results** (GOG 1.10): 53 regions rendered (35 DS1 +
    18 DS2). **0 missing-tile bytes** across the whole corpus
    (every RMAP / MAP byte resolved to a present TILE chunk in
    the same GFF). 18 soft TILE decode failures, one per DS2
    region (the sentinel id 0 case).
  - **DS1 palette caveat surfaced**: DS1 stores only four
    palettes in `RESOURCE.GFF` and none are keyed on region
    number. v0.1 defaults to `PAL :1000`; the rendered output is
    structurally correct but the "off-camera" tile cells use the
    palette's high-index colours (visibly pink/magenta). The
    interior playable area renders with plausible terrain
    colours. Per-region palette discovery is queued for v0.2+.
  - **Docs**: `docs/reference/file-formats.md` expanded with a "Region
    geometry" subsection covering RMAP/MAP/GMAP/TILE/PAL/ETAB
    layouts (deferred sections are flagged for v0.2+).
  - Roadmap Phase 4 region-render bullet ticked; Phase 4 is now
    done.

- **`tools/gpl-disasm/` v0.4.2** wires opcode-mnemonic overrides
  through to text and JSON output. The `syms/opcodes.toml`
  catalogue loaded since v0.4.0 is now applied: a row of the form
  `[opcodes."0xNN"] name = "..."` replaces the libgff default
  mnemonic for that opcode byte everywhere the disassembler
  emits a mnemonic. Defaults remain for any byte without an
  entry. No new CLI flags; existing `--syms` / `--no-syms` still
  control catalogue loading.
  - **Internal change**: `Instruction.mnemonic` is now
    `Option<Cow<'static, str>>` (was `Option<&'static str>`).
    Default path is zero-allocation (`Cow::Borrowed` from the
    static `OPCODES` table); `Cow::Owned` after an override
    applies. JSON shape is unchanged (serde serializes Cow as a
    string). The inner-mnemonic field inside `Expression::RetVal`
    stays `&'static str` for v0.4.2; extending overrides there
    is a follow-up if curation needs it.
  - **New API**: `Symbols::apply_to_mnemonics(&mut DisasmResult)`
    iterates instructions, looks up `format!("0x{:02x}", opcode)`
    in `self.opcodes`, and rewrites the mnemonic on hit. The
    binary calls it right after `apply_to_labels` in all three
    paths (`single-chunk`, `--all`, `--global-cfg`).
  - **`syms/opcodes.toml` ships empty by design.** The file
    header now documents the curation rule explicitly: a row
    lands only when the libgff mnemonic is unambiguously wrong
    (cross-checked against in-game behavior or DSO debug-symbol
    context), or when the alternate name is materially clearer
    and still accurate. Cosmetic aliases (e.g. `gpl tport` →
    `gpl teleport`) do not meet the bar. Honest finding from
    this release: libgff's `gpl_commands` and soloscuro-archive's
    `gpl_lua_operations[]` are character-identical, and the DSO
    v1.0 symbol table names callbacks (`ExecuteGpl`,
    `GplTileCheck`), not opcode-byte handlers. The plumbing
    lands without seed rows; the unit tests prove the override
    pipe works.
  - **Tests**: 4 new unit tests
    (`symbols_apply_to_mnemonics_overrides_known_opcode`,
    `_leaves_unrelated_alone`,
    `_preserves_none_for_unknown_byte`,
    `symbols_load_opcodes_from_toml`). gpl-disasm test count: 44
    unit + 2 integration (was 40 + 2).
  - **VERSION file**: bumped from `0.2.1` to `0.4.2`. The
    `VERSION` file silently fell behind `Cargo.toml` between
    v0.3.0 and v0.4.1; per `docs/reference/versioning.md` it is the single
    source of truth, so this release catches it back up. No
    behavioural change.
  - Roadmap Phase 3 opcode-mnemonic-override bullet ticked.

## 2026-05-14/15: project formation, the GFF foundation, the first tools

- **`tools/gpl-disasm/` v0.4.1** adds inter-chunk control-flow
  analysis. New `--global-cfg <path>` flag emits a whole-file
  callgraph where nodes are GPL/MAS chunks and edges are the
  `gpl global sub` (0x14) cross-chunk call sites we've been
  indexing since v0.3.0. Output is DOT by default or JSON with
  `--json`; `-` writes to stdout. Mutually exclusive with the
  single-chunk path.
  - **New types** (`lib.rs`): `GlobalCfg` (source, nodes, edges),
    `ChunkNode` (kind, chunk_id, entry/block/in/out counts),
    `CrossEdge` (from_kind, from_chunk, from_offset, to_chunk,
    to_offset, optional from/to function names), `ChunkSummary`
    (per-chunk input to the builder).
  - **Symbol propagation**: when the caller's `from_offset`
    falls inside an entry-point range whose `functions.toml`
    row exists, that name is set as `from_function_name`. When
    the callee's `to_offset` matches an entry point in the
    destination chunk and a symbol exists, `to_function_name`
    is set. JSON consumers see the resolved names directly.
  - **Corpus** (GOG 1.10):
    - DS1 GPLDATA: 250 chunks, 587 inter-chunk edges.
    - DS2 GPLDATA: 350 chunks, 797 inter-chunk edges.
    - Combined: 1,384 edges, exactly the figure the v0.3.0
      corpus soundness test has been reporting since the cross-
      chunk indexing landed.
  - **Most-called chunk in DS1**: GPL-74 with 169 inbound
    calls and 2 outbound. The shape suggests it's a heavily-
    shared utility worth naming first in the curation backlog.
  - **Tests**: 2 new unit tests
    (`global_cfg_aggregates_inbound_outbound_counts`,
    `global_cfg_annotates_edges_with_symbols`). gpl-disasm
    test count: 40 unit + 2 integration.
  - **DOT renderer**: self-loops (a chunk calling itself via
    `global sub`; we observe a few of these, e.g. GPL-106 /
    GPL-107 in DS1) get a dashed-gray style to distinguish them
    from inter-chunk edges. Each chunk node carries inbound /
    outbound counts in its label.
  - Roadmap Phase 3 inter-chunk-CFG bullet ticked.

- **`tools/gpl-disasm/` v0.4.0** ships symbol-import plumbing.
  Hand-curated TOML catalogues at `tools/gpl-disasm/syms/`
  decorate function-entry labels in both text and JSON output.
  When a `functions.toml` row matches a chunk's entry point,
  the rendered label becomes `entry_0xNNNN (function_name)`.
  Downstream consumers (`dialog-extract` in particular) inherit
  the enriched labels through the JSON without code changes.
  - **Schema**: `syms/functions.toml` is a list of `[[function]]`
    tables with `file` (GFF basename, case-insensitive),
    `kind` (4-char FOURCC), `chunk_id`, `offset`, `name`, and
    optional `notes`. `syms/opcodes.toml` reserves the opcode-
    override slot for v0.4.1+; the loader reads it but the
    renderer does not yet rewrite mnemonics.
  - **CLI**: new `--syms <dir>` flag (explicit catalogue path)
    and `--no-syms` flag (disable lookup entirely). Default
    resolves `tools/gpl-disasm/syms/` next to the binary by
    walking up the workspace tree.
  - **Starter catalogue**: 2 verified entries for DS1 GPLDATA
    chunk 1 (`iniya_first_meeting` at 0x0001 and
    `iniya_dialog_menu` at 0x0095), seeded from the
    unambiguous "Free! Finally free!" cross-reference. The
    catalogue grows over time as more function purposes are
    cross-checked.
  - **New types** (`lib.rs`): `Symbols`, `OpcodeSymbol`,
    `FunctionSymbol`, `SymbolsLoadError`, plus
    `Symbols::load_from_dir`, `Symbols::function_name`, and
    `Symbols::apply_to_labels` for mutating a `Cfg` in place.
  - **Tests**: 2 new unit tests
    (`symbols_apply_to_entry_labels_only`,
    `symbols_case_insensitive_file_match`); gpl-disasm test
    count: 38 unit + 2 integration.
  - **Workspace**: adds `toml = "0.8"` as a workspace dep
    (pre-approved per spec §7a as format I/O).
  - Roadmap Phase 3 v0.4.0 symbol-import bullet ticked.

- **`tools/dialog-extract/` v0.3.0** adds a CFG-aware
  `dialog_tree` field per chunk alongside the existing flat
  `strings` list. Built on top of `gpl-disasm v0.3.1`'s CFG. The
  tree is a recursive structure of `block`, `if`, `ifcompare`,
  `loop`, `goto`, `revisit`, and `depth_cut` nodes mirroring the
  chunk's control flow.
  - **Block nodes** carry `lines` (the same string records v0.2.0
    emits, now also tagged with a `speaker_state` snapshot),
    `gpl_refs` (`local sub` / `global sub` call sites with
    `at` / `target` / `target_label` / `file_id`), a
    `speaker_state_entry` snapshot, and `children` for the
    block's terminator.
  - **If detection** picks up the if-with-else case by checking
    whether the then-path ends in a `gpl else` terminator;
    when it does, the matching endif (the else's own param
    target) becomes the join offset for an `else` subtree
    walked from the if's not-taken edge.
  - **Ifcompare nodes** surface `gpl ifcompare`'s case-value
    pattern (the comparison literal as a rendered param). The
    chained switch dispatch in DS scripts (e.g. DS1 GPL-199)
    now reads as nested `ifcompare` nodes with `match` and
    `miss` subtrees.
  - **Loop nodes** wrap `gpl while` bodies; the implicit
    backward `gpl wend` edge is not modelled as a child (just
    stops the recursive walk).
  - **Discovered entries**: each chunk's `cfg.entry_points`
    only includes the chunk start and locally-observed
    `gpl local sub` targets. Most block leaders are reached
    instead by `gpl global sub` from another chunk; the v0.3.0
    walker discovers these as additional top-level entries
    after the declared walks finish, so every block leader's
    dialog is visible. (Full inter-chunk CFG walking is
    `gpl-disasm v0.4.1` work.)
  - **Speaker-state tracking** is deliberately heuristic:
    only `gpl setother` (0x41) and `gpl setthing` (0x49) are
    tracked. We do NOT claim a line is spoken by anyone; the
    snapshot just surfaces the engine context (which NPC was
    last set) at the time of each line.
  - **Corpus** (GOG 1.10): 600 / 600 chunks build a tree.
    46,611 lines total across 4,229 declared + 15,027
    discovered entry-point walks (exact match to v0.2.0's
    flat-strings count, confirming the tree captures every
    line). 7,438 `revisit` cuts (shared sub-paths between
    entries). 0 invariant violations (every line / gpl_ref
    offset resolves to a chunk instruction).
  - **Back-compat**: the existing `strings` per-chunk field
    stays byte-identical. v0.2.0 consumers parse the new JSON
    unchanged; the `dialog_tree` field is additive.
  - Stdlib-only Python; no new dependencies. The walker is in
    `tools/dialog-extract/dialog-extract.py` as `build_dialog_tree`
    and `_walk_tree`. Tested via inline corpus validation
    (run-once script in the README's empirical-results notes;
    no formal test framework; matches the other Python tools
    in this repo).
  - Roadmap Phase 4 dialog-extract v0.3.0 box ticked.

- **`tools/gpl-disasm/` v0.3.1** fixes the `gpl else` (0x3F)
  control-flow edge. v0.3.0's CFG treated the else opcode's
  offset as a first-class block leader and routed `gpl if` /
  `gpl ifcompare` / `gpl while` not-taken edges directly to it.
  In the real runtime the else opcode is dual-mode: when reached
  by jump (the if-false path), it behaves as a no-op and
  control continues past the opcode bytes into the else-body;
  when reached by fall-through (from the matching then-block),
  it executes an unconditional jump to its param (the matching
  endif). v0.3.0's model missed the entire else-body on the
  false path.
  - **Scope of impact**: 5,471 of 20,281 conditional branches
    in the DS1+DS2 corpus (27%) landed on a `gpl else` opcode
    and were affected. dialog-extract v0.2.0's flat-string
    output was unaffected (no CFG dependency yet);
    dialog-extract v0.3.0+ depends on this fix.
  - **CFG model**: a new `redirect_past_else` helper rewrites
    any branch target whose offset equals a `gpl else` opcode
    to `else_offset + else_length`. The else opcode is no
    longer a block leader; it becomes the terminator
    instruction of its preceding block (with
    `TerminatorKind::UnconditionalElse` → param). Applied to
    leader collection AND to `successors_for` edge wiring so
    both views stay consistent.
  - **Rendering**: a new `Cfg.target_aliases` map preserves the
    "raw branch param → labeled name" lookup. `gpl if 80` (when
    80 is the offset of a `gpl else`) renders as
    `gpl if label_0x0053` (the else-body offset). The else
    opcode itself does NOT get a spurious `label_*:` line
    prepended; only true block leaders do.
  - **Corpus**: 600 / 600 chunks remain aligned; 66,028
    successor edges now resolve to instruction boundaries (was
    71,403; the difference is the ~5,400 Fallthrough edges that
    formerly entered the else-as-its-own-block and are now
    absorbed into the preceding block's terminator). Still 0
    computed-target edges and 1,384 cross-chunk `global sub`
    call sites recorded.
  - **Tests**: 1 new unit test
    (`cfg_redirects_if_target_past_else_opcode`) covers the
    redirect, the suppressed leader, and the `target_aliases`
    population. Total gpl-disasm test count: 36 unit + 2
    integration.

- **`tools/gpl-disasm/` v0.3.0** ships control-flow analysis.
  Each disassembled chunk now carries a `Cfg` of basic blocks,
  entry points, and labeled successors. The text listing
  renders `gpl if label_0x0020` instead of `gpl if 32`, with
  `label_*:` / `entry_*:` lines preceding every block leader.
  - **Pre-implementation spike** verified the load-bearing
    assumption against three independent sources
    (soloscuro-archive's Lua emitter, libgff's parser, and a
    hand-trace of two DS1 GPLDATA chunks): the first parameter
    of every branch opcode is the absolute byte offset of the
    target instruction within the same chunk. The semantics
    table and the trace evidence land in
    [`docs/reference/gpl-bytecode.md` §5a](docs/reference/gpl-bytecode.md). The
    spike caught one wrinkle worth surfacing: `gpl ifcompare`
    (0x27) takes 2 parameters where the *second* param is the
    target offset (param[0] is the comparison value); this is
    different from the single-param branches (`if`, `else`,
    `while`, `wend`, `jump`, `local sub`).
  - **Branch classification** for the CFG covers `gpl jump`
    (0x12), `gpl local sub` (0x13), `gpl global sub` (0x14),
    `gpl local ret` (0x15), `gpl global ret` (0x19), `gpl
    ifcompare` (0x27), `gpl exit gpl` (0x31), `gpl if` (0x3E),
    `gpl else` (0x3F), `gpl while` (0x63), `gpl wend` (0x64),
    plus `gpl zero` / EXIT_GPL (0x00) and the
    `endif`/`cmpend` markers (0x67/0x61).
  - **Entry points** = chunk start (offset 0), offset 1 when a
    real instruction lives there (every chunk we have begins
    with the `gpl global ret` epilogue placeholder at offset 0),
    plus every observed `gpl local sub` target inside the same
    chunk. `gpl global sub` cross-chunk targets are recorded in
    a new `cross_chunk_calls` list for v0.4.0+ inter-chunk work
    but are not added as CFG edges in v0.3.0.
  - **New CLI flags**: `--entries` (list discovered entry
    points, one offset per line), `--cfg <path>` (Graphviz DOT
    of the per-chunk CFG; supports `-` for stdout in
    single-chunk mode; writes `<kind>-<id>.dot` files in
    `--all` mode), `--no-labels` (revert to integer targets in
    the text listing for diff-friendly output).
  - **JSON output** gains an additive `cfg` field
    (entry_points, blocks, labels, unresolved) plus a top-level
    `cross_chunk_calls` list. Existing consumers
    (`dialog-extract` v0.2.0) parse the new shape without
    modification.
  - **Corpus verification**: 600 / 600 DS1+DS2 GPL/MAS chunks
    build a CFG where every one of the 71,403 successor edges
    resolves to a known instruction boundary. 0 computed-target
    edges, 1,384 `global sub` cross-chunk call sites recorded.
    A new integration test
    (`every_cfg_successor_resolves_to_instruction_boundary` in
    `tests/corpus_smoke.rs`) enforces this invariant.
  - **Tests**: 10 new unit tests in `src/lib.rs` cover each
    branch classification, entry-point promotion via `local
    sub`, cross-chunk call recording, label formatting, and the
    `cfg = None` fallback for misaligned disassembly. Total
    gpl-disasm test count: 35 unit + 2 integration.
  - Ported from `.dsoageofheroes/soloscuro-archive/src/gpl/gpl-lua.c`
    (MIT, attributed) and `.dsoageofheroes/libgff/src/gpl/parse.c`
    (MIT, attributed). No new third-party crate deps; the DOT
    writer uses `std::io::Write` only.
  - Roadmap Phase 3 "Identify entry points and basic-block
    boundaries" box ticked.

- **`tools/image-extract/` v0.1.0** ships (new Rust crate;
  Phase 4 Goal-1 deliverable, the first **visual** modder tool
  in the toolkit). Extracts Dark Sun bitmap chunks (`BMP `,
  `PORT`, `ICON`, `BMAP`, `OMAP`, `TILE`) as palette-indexed
  PNG.
  - **Ports from `dsoageofheroes/libgff` (MIT, attributed)**:
    - **Palette** (`PAL ` / `CPAL` chunks): 768 bytes = 256 × RGB
      6-bit, scaled to 8-bit by libgff's `intensity_multiplier = 4`.
    - **Bitmap header**: 6-byte preamble + u16 `frame_count` at
      +4 + u32 per-frame offset table at +6; per-frame `u16 width`
      + `u16 height` + 1 unknown byte + 4-byte frame_type tag
      ("PLNR" / "PLAN" / DS1 RLE).
    - **DS1 RLE pixel decoder**: per-row spans with even/odd
      code split (even = direct palette indices, odd =
      repeat-single). Image stored bottom-up; rows flipped to
      PNG top-down on output.
    - **PLNR bit-packed dictionary decoder**: per-symbol
      bit-packed indices into a chunk-local dictionary; 4-bit
      rotated bit-extraction order.
  - **PNG output** via the `png` crate (MIT/Apache 2.0; new
    workspace dep `png = "0.17"`, pre-approved per spec §7a as
    format I/O). PNGs are 8-bit palette-indexed, preserving the
    source format's compact representation.
  - **CLI**: `image-extract <file> --kind PORT --id N -o out.png`
    for single-frame; `--frame N` for multi-frame chunks;
    `--all -o <dir>` for bulk dump; `--palette N --palette-kind
    PAL` for explicit palette selection (default: lowest-id
    `PAL `, falling back to lowest-id `CPAL`).
  - **Library**: `Palette::from_bytes`, `Bitmap::from_bytes`,
    `Bitmap::decode_frame -> Frame`, `write_png(path, frame,
    palette)`.
  - **Empirical** (GOG 1.10): DS1 GPLDATA.GFF's 112 `PORT`
    frames extract cleanly (100%). Combined DS1+DS2 corpus:
    1,334 bitmap chunks, 1,976 frames, **1,328 decoded (67%)**:
    883 DS1 RLE + 445 PLNR. The 648 skipped frames are mostly
    PLAN (libgff itself doesn't implement it) and other
    variants pending RE.
  - **Tests**: 5 unit tests covering palette scaling, bitmap
    header parsing, DS1 RLE direct + repeat. Corpus smoke test
    iterates all bitmap chunks across DS1+DS2 GPLDATA.GFF and
    RESOURCE.GFF without panicking, verifies pixel counts match
    width × height, and reports decoded percentages per type.
  - Roadmap Phase 4 image-extract v0.1.0 added and ticked.
- **`tools/save-inspect/` v0.2.0** ships CHAR record body
  decoding. v0.1.0 emitted an opaque hex preview of every
  CHAR's data; v0.2.0 walks the RDFF sub-blocks and decodes
  combat / character / item records to structured JSON.
  - **CHAR body shape** (per libsoloscuro `src/entity.c`
    `sol_entity_load_from_gff`, MIT): a sequence of
    RDFF-headed sub-blocks in positional order: `sub[0]` is
    combat, `sub[1]` is the character record, `sub[2..N-1]` are
    item slots, optionally followed by an `RDFF_END` terminator
    (`load_action == -1`, `len == 0`). The first sub-block's
    `blocknum` field gives the total count.
  - **DS1 schemas**: `ds1_combat_t` (58 bytes; hp / psp / AC /
    THAC0 / stats / 18-char name), `ds_character_t` (71 bytes;
    XP / HP / PSP / race / gender / alignment / stats / class /
    level / saves / sound IDs), `ds1_item_t` (21 bytes; slot /
    item_index / quantity / value / charges / bonus). Ported
    from `libgff` `include/gff/object.h` + `item.h` (MIT;
    annotated `Not confirmed at all` for the item struct by
    upstream).
  - **DS2 schemas differ** (combat 49 bytes, character 66 bytes,
    item 23 bytes). v0.2.0 decodes DS2 items fully and surfaces
    DS2 character names via an ASCII-run heuristic
    (`_likely_name`), but emits combat and character bodies as
    raw hex with `_format: "ds2_or_unknown_..._layout"` rather
    than producing wrong-looking field values. Full DS2 schemas
    are v0.3.0 work.
  - **Enum lookups** added: `gff_race_e` (MONSTER / HUMAN /
    DWARF / ELF / HALFELF / HALFGIANT / HALFLING / MUL /
    THRIKREEN), gender, alignment (9-cell D&D 2e), item slot
    (ARM / AMMO / MISSILE / HAND0..HAND1 / FINGER0..FINGER1 /
    WAIST / LEGS / HEAD / NECK / CHEST / CLOAK / FOOT). Each
    field renders as `{ "value": N, "name": "ENUM" }`.
  - **Back-compat**: the existing `rdff_header`,
    `body_length`, `body_hex_preview` keys still appear on
    every CHAR chunk. The new `body` key is additive.
  - **Empirical** (GOG 1.10): DS1 CHARSAVE.GFF decodes 5/5
    CHARs cleanly (Garn, Aticus, Seneca, Deestan, plus PC).
    DS2 CHARSAVE.GFF decodes 19 CHARs with full item slots;
    DS2 character names surface ("Caron the Unsur", "Anathea",
    "Cermak", "Frin'kal", ...) via the heuristic.
  - Stdlib-only Python; no new dependencies.
  - Roadmap Phase 4 save-inspect v0.2.0 box ticked.
- **`tools/gpl-disasm/` v0.2.1** closes every case v0.2.0
  deferred. The 600 DS1+DS2 GPL/MAS chunks now disassemble at
  **100% alignment** (was 10.7% in v0.2.0).
  - **`gpl_access_complex` ported** (libgff `parse.c` 235-288):
    word `obj_name` + byte `depth` + `depth` bytes of element
    data. `obj_name >= 0x8000` keyword set (POV / ACTIVE /
    PASSIVE / OTHER / OTHER1 / THING) rendered by name.
  - **`GPL_COMPLEX_*` range (`0xB0..=0xBF`)** decodes as
    `Expression::ComplexAccess { tag, obj_name, depth,
    elements }`. The `0xb3` special case is now just one entry
    in that range.
  - **`GPL_RETVAL | 0x80` (`0x8C`)** recursively dispatches the
    inner opcode's parameter shape, using a 21-entry safe-subset
    matching libgff's `gpl_retval` switch
    (`parse.c` 1791-1826). Inner params land in
    `Expression::RetVal { inner_opcode, inner_mnemonic,
    inner_params }`. Recursion bounded by `MAX_RETVAL_DEPTH = 4`.
  - **`gpl_setrecord` (0x40)** promoted from `ParamSpec::Custom`
    to `ParamSpec::SetRecord`: `access_complex + read_number`
    per all three branches of libgff's handler.
  - **`gpl_load_variable` (0x16)** complex-write path now
    decodes via `access_complex` instead of bailing.
  - **Display impl**: ComplexAccess renders as
    `COMPLEX(0x31, POV, depth=2, [4,7])`; RetVal as
    `RETVAL(gpl rand 5)`.
  - **Tests**: 25 unit tests (4 new in v0.2.1 for the new
    cases). Corpus smoke test reports `600/600 aligned`.
  - **Downstream**: `dialog-extract` v0.2.0 picks up 1,194 more
    strings (DS1 17,560 → 17,926; DS2 27,857 → 28,685;
    combined 45,417 → **46,611**). Every dialog-bearing chunk
    now reports `aligned: true`.
  - The factoring also extracted `read_instruction_params_with_depth`
    as a helper shared between the top-level `disassemble()` and
    the RETVAL recursion path.
- **`tools/dialog-extract/` v0.2.0** ships an instruction-aware
  rewrite that consumes `gpl-disasm --json` (gpl-disasm v0.2.0+).
  The heuristic byte-scan from v0.1.0 is retired; byte boundaries
  are now real, eliminating false positives, and text-id
  references resolve via a new `--text-source <RESOURCE.GFF>`
  flag.
  - **New surface**: `GSTRING[id]` references in
    `gpl print string`, `gpl menu`, etc. now resolve to the
    corresponding TEXT chunk in the sibling GFF. NPC names
    ("Garn", "Dag", "Halton", "Sarthana") and dialog snippets
    that lived in `RESOURCE.GFF` rather than inline now surface
    in the JSON.
  - **Surfaced opcodes**: `0x2C gpl log`, `0x42 gpl input string`,
    `0x48 gpl menu`, `0x4F gpl print string`,
    `0x5A gpl string compare`, `0x0A gpl string copy`.
  - **`LSTRING[id]` refs** are captured with `text_id` but
    emitted as `unresolved: true`; resolving them needs a
    per-region / per-script text source that v0.3.0+ will add.
  - **Output shape** gains `source` (`"inline"` /
    `"text:gstring"` / `"text:lstring"`), `text_id` (for refs),
    `unresolved` (true when a ref couldn't be resolved),
    `opcode` and `opcode_name` (the consuming opcode), and
    per-chunk `aligned` (mirrors gpl-disasm's `aligned` flag so
    consumers can filter on best-effort chunks).
  - **Empirical**: DS1 GPLDATA = 17,560 strings (up from
    13,938); DS2 GPLDATA = 27,857 (up from 22,431). Combined
    **45,417** (up from 36,369). The v0.1 inline count was
    slightly higher than v0.2's inline count because v0.1's
    heuristic accepted misaligned-byte garbage decodes; v0.2
    drops those while picking up far more legitimate strings
    via GSTRING resolution.
  - Stdlib-only Python. Shells out to `gpl-disasm --all -o
    <tmpdir> --json` to produce per-chunk JSON files, and to
    `gff-cat extract --all` (only when `--text-source` is used)
    to load the TEXT chunks.
  - CLI: `dialog-extract <file> [--pretty] [-o <out>]
    [--grep <regex>] [--text-source <gff>] [--gpl-disasm <path>]
    [--gff-cat <path>]`. Renamed `--gff-cat` semantics: it's now
    a fallback locator for the text-source workflow, no longer
    the primary extractor.
  - Roadmap Phase 4 dialog-extract v0.2.0 box ticked.
- **`.dso-online/` reference checkout** lands.
  [`greg-kennedy/DarkSunOnline`](https://github.com/greg-kennedy/DarkSunOnline)
  cloned at depth 1 (~2.3 MB) to `.dso-online/` (gitignored).
  License is AGPL-3.0, so this is a research-only mirror; we
  cite individual symbol names from
  `tools/symbols.txt` (3,530 functions, 2,247 globals/labels;
  extracted by Greg from the DSO v1.0 client's Watcom debug
  symbols) as facts, not source code we port. The symbols
  cover most of the engine internals shared between DSO and
  WotR: `ExecuteGpl`, the `Gpl{Tile,Talk,Door,Pickup,Attack,
  Look,Use,UseWith}Check` trigger family, `GplChangeRegion`
  (relevant to the DS2 mines-elevator bug),
  `GplUpdatePsionics`, and the `Gff*` API. **[`docs/reference/dso-symbols.md`](docs/reference/dso-symbols.md)**
  lands as the curation surface: how the symbols were
  extracted, the format, the highest-value candidates for
  `gpl-disasm v0.4.0+` symbol import, and a hand-verified
  catalogue table that grows as we cross-check each name
  against `DSUN.EXE`. Memory note `dso_online_reference` saved.
  Cited from `CREDITS.md` and `docs/reference/upstream-projects.md` §3.
- **`tools/gpl-disasm/` v0.2.0** ships parameter decoding.
  Output is now **one row per instruction** (was one row per
  byte) with formatted parameters: `gpl print string  115,
  "Free! Finally free! I will destroy you all!..."`,
  `gpl load accum  GNUM[1] == 0i8`, `gpl tport  NAME(-22), 255,
  99i8, 99i8, 0i8`. Decoded inline strings now surface
  directly in the disassembly without the v0.1.0 ASCII-run
  heuristic.
  - **Ports** from `dsoageofheroes/libgff` (MIT, attributed
    inline and in `CREDITS.md`):
    - `gpl_read_number` (the variable-length expression
      decoder): 14-bit immediates, `GPL_IMMED_BYTE` / `BIGNUM` /
      `NAME` / `STRING`, variable references with
      `EXTENDED_VAR`, infix operators (`0xD1..=0xDF`), and
      parens. Mirrors libgff's `do_next` operator-loop semantics.
    - `gpl_read_simple_num_var` (variable reference id, 1 or 2
      bytes per `EXTENDED_VAR`).
    - Per-opcode parameter-count table `PARAM_COUNTS[0x81]`,
      derived by reading every handler body in
      `parse.c`.
  - **Port** from `dsoageofheroes/soloscuro-archive` (MIT,
    same author): the 7-bit packed string decoder
    (`read_compressed`) so `GPL_IMMED_STRING` payloads decode
    directly. Same algorithm as the existing Python port in
    `tools/dialog-extract/`.
  - **Structural handlers**: `gpl_load_variable` (0x16, simple
    path; complex-write deferred), `gpl_menu` (0x48, three-
    expression entries terminated by 0x4A), `gpl_search` (0x33,
    SEARCH_QUAL loop), `gpl_log` (0x2C, packed-string only).
  - **Deferred to v0.2.1** (decoded as opaque, marked
    `best_effort`): nested `GPL_RETVAL | 0x80`,
    `GPL_COMPLEX_*` (`0xB0..0xBF`), `gpl_setrecord` (uses
    `access_complex`), and the `0xb3` "passive flag" special
    case. The decoder records the dispatch byte and continues
    best-effort; subsequent instructions inside the same chunk
    may misalign past the deferred case.
  - **New types** (all `serde::Serialize`-derived):
    `DisasmResult` (`{ instructions, bytes_consumed, total_bytes,
    aligned }`), `Instruction` (`{ offset, length, opcode,
    mnemonic, params, best_effort, string_run }`), `Expression`
    (a token in one `gpl_read_number` result), plus `VarKind`,
    `Op`, `StringSubType`, `ParamSpec`.
  - **CLI `--json` flag** emits structured output for downstream
    tools (`dialog-extract` v0.2.0 will consume it).
  - **Workspace**: `serde` and `serde_json` added to
    `tools/gpl-disasm/Cargo.toml` (both already in
    `workspace.dependencies` per spec §7a).
  - **Tests**: 21 unit tests (each Expression case, helpers,
    end-to-end small programs). Corpus integration test now
    tracks two metrics: `bytes_consumed` (every byte must be
    accounted for; asserted equal to `chunk_bytes.len()`) and
    `aligned` percentage (fraction of chunks where no
    `best_effort` was hit and the whole chunk parses cleanly).
    Current corpus: **600 GPL/MAS chunks**, 2.37 M input bytes
    decode into **198,744 instructions** (vs. v0.1.0's 2.37 M
    annotation rows). 10.7% of chunks parse fully aligned;
    the rest hit at least one deferred case (mostly nested
    RETVAL on `gpl_search` / `gpl_clone` / `gpl_request`, or
    a `GPL_COMPLEX_*` record-field access). v0.2.1 closes the
    gap.
  - `docs/reference/gpl-opcodes.md` adds a per-opcode `Params` column
    backed by the new `PARAM_COUNTS` table.
  - `docs/reference/gpl-bytecode.md` §5: v0.2.0 description updated
    (parameter decoding shipped); v0.2.1 carries the deferred
    cases.
  - Roadmap Phase 3 v0.2.0 box ticked.
  - `pick-it-up.md` retired (transient handoff primer).
- **[`CREDITS.md`](CREDITS.md)** lands as a per-feature
  attribution manifest. Each OpenDS feature (FileHeader, TOC
  layout, segmented chunk resolution, writer policy, chunk-type
  catalogue, GPL opcode catalogue, GPL_* constants, 7-bit
  packed-string decoder, RDFF header, PSIN/PSST structs)
  maps to the specific upstream file or function it was
  ported from in `dsoageofheroes/libgff`,
  `dsoageofheroes/soloscuro-archive`, or
  `JohnGlassmyer/dsun_music`. README.md Credits section
  expanded to point at CREDITS.md. Inline citations added
  alongside save-inspect's PSIN / PSST / RDFF-header
  decoders. Existing inline citations in gff-edit, gpl-disasm,
  and dialog-extract verified.
- **`tools/dialog-extract/` v0.1.0** ships (new Python tool;
  Phase 4 Goal-1 deliverable). Pulls inline NPC dialog strings
  from `GPL ` and `MAS ` chunks as JSON.
  - **The headline find from the dsoageofheroes research**:
    GPL inline strings are *not* plain ASCII; they use a
    1-byte type marker (`0x01` INTRODUCE / `0x02` UNCOMPRESSED
    / `0x05` COMPRESSED) followed by a 7-bit packed payload
    terminated by `0x03`. Decoder ported from
    `dsoageofheroes/soloscuro-archive`
    `src/gpl/gpl-string.c` `read_compressed`
    (MIT, Paul E. West et al.; attributed in the script's
    comments). That's why v0.1 byte-mode ASCII-run detection
    didn't surface the dialog text on its own.
  - **v0.1.0 is heuristic**: scans GPL/MAS chunk bytes for
    `GPL_IMMED_STRING | 0x80` (`0x92`) followed by a known
    type byte, then decodes. False positives possible (param
    byte that happens to equal `0x92`); false negatives
    possible (strings referenced via `gpl_get_gstr(id)` from
    external `TEXT` chunks are not yet resolved). README
    documents the limitations.
  - **v0.2.0 plan**: replace the heuristic with
    `gpl-disasm --json` consumption once gpl-disasm v0.2.0
    ships proper instruction-boundary decoding; the 7-bit
    string decoder itself stays.
  - Stdlib-only Python. Shells out to `gff-cat extract --all`
    to handle segmented GPL/MAS chunks rather than
    re-implementing segmented chunk resolution.
  - CLI: `dialog-extract <file> [--pretty] [-o <out>]
    [--grep <regex>] [--gff-cat <path>]`.
  - **Empirical results**: DS1 `GPLDATA.GFF` yields 215
    chunks / **13,938 dialog strings**; DS2 `GPLDATA.GFF`
    yields 316 chunks / **22,431 strings**. Total across both
    games: **36,369 NPC dialog strings**, fully readable
    today. Sample DS1 strings: "Free! Finally free! I will
    destroy you all!", "By the lost gods of Athas, set me
    free!", "I am A'Poss, master of this temple."
- **`.dsoageofheroes/` reference checkout** lands. All 7 repos
  from the dsoageofheroes GitHub org cloned at depth 1
  (~8.7 MB total): `libgff`, `libsoloscuro`, `soloscuro`,
  `soloscuro-archive`, `soloscuro-oldgo`, `soloscuro-orx`,
  `the-dark-lens`. Mostly MIT-licensed. The 7-bit packed
  string format was discovered in soloscuro-archive's
  `gpl-string.c` during this research pass. Memory note
  `dsoageofheroes_reference` saved for future sessions.
  `.gitignore` updated.
- Roadmap Phase 4: dialog-extract v0.1.0 boxes ticked
  (inline strings + `--grep`); text-id reference resolution
  and structured dialog trees roll forward to v0.2.0 and
  v0.3.0.
- **`tools/save-inspect/` v0.1.0** ships (new Python tool;
  Phase 4 Goal-1 deliverable). Dumps a `CHARSAVE.GFF` as JSON
  with per-chunk decoding:
  - `PSIN` chunks decode as a 7-element `types[]` array
    (psionic discipline byte codes; per libgff
    `include/gff/psionic.h` `gff_psin_t`).
  - `PSST` chunks decode as a 34-element `psionics[]` array
    (psionic mastery; per `gff_psionic_list_t`).
  - `TEXT` chunks decode as plain text (CRLF normalised to
    `\n` in JSON output).
  - `CHAR` chunks decode the leading 10-byte
    `gff_rdff_header_t` (load_action, blocknum, type, index,
    from, len) and emit the remaining body as an opaque hex
    preview. Full record schema decoding is per-game (DS1 vs
    DS2 byte layouts differ per `docs/reference/file-formats.md` §2)
    and lands in save-inspect v0.2.0.
  - `SPST`, `CACT`, `PREF`, `GREQ` (DS2-only) chunks emit
    hex previews until their layouts are documented.
  - Stdlib-only Python (no dependency on `gff-cat`
    subprocess). Embedded GFF parser handles indexed chunks
    only; `CHARSAVE.GFF` never uses segmented types, so the
    simplification is sound for this tool.
  - CLI: `save-inspect <file> [-o out.json] [--pretty]`.
    JSON to stdout by default.
  - Verified against DS1 (4.4 KB, 42 chunks, 8 character
    slots) and DS2 (11.7 KB, 98 chunks, 19 character slots);
    "Caron the Unsur..." surfaces as plain bytes in the first
    DS2 CHAR body, confirming the underlying record format is
    a mix of fixed fields and ASCII names.
- Roadmap Phase 4: save-inspect v0.1.0 box ticked; the
  per-game CHAR decoding work and save diffing roll forward
  to v0.2.0 and v0.3.0.
- **`tools/gpl-disasm/` v0.1.0** ships (new Rust crate, the
  Phase 3 keystone). Byte-annotation pass: each byte of a GPL
  or MAS chunk gets a row tagged with libgff's opcode name.
  Parameter decoding is deferred to v0.2.0 (the v0.1.0 output
  treats every byte as a potential opcode, so instruction
  boundaries are not yet aligned with the real program flow).
  CLI subcommands: single-chunk to stdout/file, `--all` bulk
  dump to a directory as `<kind>-<id>.asm`, and `--opcodes` to
  print the embedded catalogue.
  - Opcode catalogue: 129 entries covering bytes `0x00`..`0x80`,
    sourced verbatim from libgff's `gpl_commands` table
    (`dsoageofheroes/libgff` `src/gpl/parse.c` lines
    1554-1684, MIT-licensed, attributed in code).
  - Inline ASCII detection: runs of ≥4 printable bytes get
    a `; "..."` comment annotation on the row that starts them.
  - SIGPIPE-safe (`gpl-disasm ... | head` exits cleanly).
  - 6 unit tests; new corpus integration test
    `tests/corpus_smoke.rs` disassembles every `GPL ` and
    `MAS ` chunk in DS1+DS2 `GPLDATA.GFF` (600 chunks; 2.37M
    input bytes -> 2.37M annotation rows) without panics.
- **`docs/reference/gpl-opcodes.md`** lands: the catalogue table with
  source citation. "Safe in RETVAL context" annotations
  preserved from libgff `gpl_retval` switch (parse.c lines
  1791-1826).
- **`docs/reference/gpl-bytecode.md`** refreshed: Rust (was Python),
  depends on `gff-edit` library (was `gff-tool` JVM jar),
  per-version scope documented (v0.1 byte-annotation → v0.2
  parameter decoding → v0.3 control flow → v0.4 symbols).
- Workspace gains `tools/gpl-disasm` as a member crate;
  depends on `gff-edit` via local path. tools/README.md
  "Shipped" table extended; "Planned" entry for gpl-disasm
  removed.
- Roadmap Phase 3: v0.1.0 boxes ticked (GFF integration,
  annotation, string detection, opcode catalogue, README).
  Parameter decoding and control flow annotated as v0.2.0 /
  v0.3.0 followups.
- **`tools/gff-edit/` v0.4.0**: modder readability layer.
  - `gff-cat extract --all -o <dir>` bulk-dumps every chunk as
    `<kind>-<id>.bin` under a directory.
  - `gff-cat info --json` / `list --json` emit machine-readable
    output. `FourCC`, `FileHeader`, `ChunkRef`, `TypeInfo`,
    `SegmentedInfo`, and `SegEntry` derive (or implement)
    `serde::Serialize`. `ChunkRef::meta_offset` is excluded
    from the JSON surface via `#[serde(skip)]`.
  - `gff-cat dump-text <file> -o <dir>` writes each
    TEXT/ETME/MERR/NAME/SPIN chunk as `<kind>-<id>.txt`. Bytes
    are verbatim (DOS CRLF preserved on disk; modders can edit
    in any editor that handles CRLF, which is most).
  - `gff-cat pack-text <file> <dir> -o <out>` reads every
    `<kind>-<id>.txt` in `<dir>` and re-injects matching chunks
    into the source GFF via `Gff::replace_chunk`.
    Demonstrated end-to-end: dump-text on RESOURCE.GFF
    produces 271 .txt files; pack-text on those files produces
    a GFF byte-identical to the original. Across the full
    corpus, 17/17 text-bearing GFFs round-trip byte-identical.
  - `gff-cat kind <FOURCC>` looks up an embedded catalogue
    sourced from [`docs/reference/file-formats.md`](docs/reference/file-formats.md).
    `gff-cat kind --list` dumps the whole catalogue.
  - Workspace gains `serde` and `serde_json` as pre-approved
    deps per [`spec.md`](spec.md) §7a (format I/O).
  - 16 unit tests (2 new for JSON shape). All Phase 1 tests
    (incl. the byte-identical no-op replace corpus integration
    test) continue to pass.
- **Project priority pivot**: the modding toolkit is now
  framed explicitly as Goal 1, with darkfix patches as Goal 2.
  [`spec.md`](spec.md) §1 reordered to put the toolkit first;
  §1b's tools-first paragraph reframed to say the toolkit
  serves *any* mod author and that our own patch authoring is
  one consumer among many. Memory updated to match. The
  underlying tools-first ordering of the roadmap is unchanged;
  this is a framing pass, not a re-plan.
- **`tools/gff-edit/` v0.3.0**: writer lands. `Gff::replace_chunk`
  in the library; `gff-cat replace <file> <kind> <id>
  <bytes-file> -o <out>` in the CLI. Replacement policy matches
  dsun_music's `GffFile.replaceResource`: in-place if the new
  bytes fit, append at end-of-file otherwise. The chunk's
  `(location, length)` record is rewritten wherever it lives,
  TOC for indexed chunks or the secondary table inside the
  `GFFI` chunk for segmented chunks. `ChunkRef` carries a new
  `meta_offset` field tracking that location during parse. New
  error variants: `ChunkNotFound`, `ChunkTooLarge`. 14 unit
  tests passing (up from 8): in-place same-size, in-place
  shrink, append-grow, segmented replace, no-op-is-identity,
  not-found error. Corpus integration test
  (`tests/corpus_roundtrip.rs`) verifies no-op replace is
  byte-identical on all 128 GFFs in DS1+DS2 (pristine
  innoextract + deployed Wine installs).
- [`docs/reference/file-formats.md`](docs/reference/file-formats.md) §1: documents
  the writer policy (in-place vs append) and how the writer
  uses each chunk's metadata file offset.
- **Phase 1 closed**: the GFF foundation is read-and-write
  complete. Toolkit gains `verify-install` (Python) and
  `gff-edit` (Rust); patches start at Phase 6 or are deferred
  in favour of Phase 4's modder-facing tools per Goal 1.
- **`tools/gff-edit/` v0.2.0**: segmented chunks fully resolved.
  The parser now reads each segmented type's secondary table
  inside the GFFI chunk, reconstructs resource ids from the
  type's segment runs, and appends the resolved `ChunkRef`s to
  `Gff::chunks()` in TOC declaration order. `Gff::find()` and
  `Gff::read()` work for both indexed and segmented chunks
  with no API change. New CLI subcommand: `gff-cat extract
  <file> <kind> <id> [-o <out>]` writes chunk bytes to stdout
  or a file. v0.1's "segmented not listed" caveat removed from
  `gff-cat list`. SIGPIPE-safe (`gff-cat list | head` no
  longer panics). Smoke-tested against 128 GFFs in DS1 and DS2
  with 63,080 chunks resolved; integrity spot-checked against
  manual `dd` slices. New error variants: `MissingGffiType`,
  `SegLocIdOutOfRange`, `SecondaryTableOutOfBounds`,
  `SecondaryTableMismatch`. `dsun_music` and `libgff` cited as
  the format references for segmented resolution.
- `docs/reference/file-formats.md` §1 expanded: documents segmented chunk
  resolution (primary GFFI table, secondary table layout,
  resource-id reconstruction from segment runs). §5 open
  question on segmented chunk layout struck through; resolved.
- **Reference checkout**: `JohnGlassmyer/dsun_music` cloned to
  `.dsun_music/` (gitignored). MIT-licensed Java/Maven project
  with four CLI tools (gff/image/region/xmi) and a shared
  `common` library. Its `GffFile.replaceResource` is the
  source-of-truth reference for our writer's in-place-or-append
  policy; its `PrimaryGffiTable` + `SecondaryGffiTable` confirm
  the segmented chunk resolution layout. Future reference for
  Phase 4 region-view and image extraction work too.
- **`tools/gff-edit/` v0.1.0** ships (Rust crate + `gff-cat`
  binary). Read-only first pass: parses the 28-byte GFF file
  header and the full TOC, including both indexed and segmented
  chunk lists. Library exposes `Gff::open`, `Gff::types`,
  `Gff::chunks`, `Gff::find`, `Gff::read`. CLI subcommands:
  `gff-cat info <file>` (header + TOC summary), `gff-cat list
  <file>` (indexed chunks). Smoke-tested clean against every
  GFF in both pristine innoextract trees (61/61) and both
  deployed Wine installs including save files (67/67).
  Resolving segmented-chunk locations (requires `GFFI`
  cross-reference) and the writer roll forward to v0.2.0 and
  v0.3.0; see [`tools/gff-edit/README.md`](tools/gff-edit/README.md)
  for the crate-level roadmap.
- **Cargo workspace** lands at the repo root. `Cargo.toml`
  declares `tools/gff-edit` as the first member, plus shared
  edition / license / repo metadata and a minimal
  `[workspace.dependencies]` block (clap, anyhow, thiserror).
  Per [`docs/reference/versioning.md`](docs/reference/versioning.md), tools version
  independently; the workspace does **not** carry a shared
  `version.workspace`.
- [`docs/reference/file-formats.md`](docs/reference/file-formats.md) §1 fills in the
  authoritative GFF layout: 7-field file header, TOC header,
  num_types + chunk_list_header + (indexed entry | segmented
  entry) pattern, segmented-flag mask `0x80000000` on
  `chunk_count` (not `chunk_type`). Cross-checked against
  libgff's `gff_open()` loader. §5 open questions updated to
  carry only the genuinely-unresolved items (segmented chunk
  resolution, non-empty free-list layout, `file_flags`/`data0`
  semantics, internal compression).
- **`tools/verify-install/` v0.1.0** ships. Stdlib-only Python.
  Default mode verifies an install against the canonical
  per-game hash manifest; `--capture` mode regenerates the
  manifest from a pristine source.
- Canonical source-hash manifests captured at
  `docs/source-hashes/ds1-gog-1.10.toml` (60 files) and
  `docs/source-hashes/ds2-gog-1.10.toml` (238 files). Captured
  from innoextract of the GOG 1.10 installer RARs in `.games/`.
  Each manifest's `[runtime_state]` block covers saves, audio
  config, DOSBox redistributable, GOG client artifacts, and the
  cloud-saves directory. `[runtime_state]` patterns can override
  `[files]` entries so runtime-mutated files (e.g.
  `DARKRUN.GFF`, `SOUND.CFG`) carry pristine hashes for
  reference without failing verification on a played install.
- [`docs/reference/versioning.md`](docs/reference/versioning.md) lands. Each tool
  and patch carries its own `VERSION` file; tag format
  `<item>-vMAJOR.MINOR.PATCH`. Build descriptors
  (`Cargo.toml` / `pyproject.toml` / `manifest.toml`) read from
  `VERSION`; nothing duplicates it. Items start at 0.1.0; 1.0.0
  is a back-compat commitment, not an automatic milestone.
- [`tools/README.md`](tools/README.md) lands as the toolkit
  index. One line per tool: language, version, purpose.
- Implementation-language policy formalised in
  [`spec.md`](spec.md) §7a: Rust for foundation libraries and
  heavy-lifting tools (`gff-edit`, `gpl-disasm`, `gpl-asm`,
  `region-view`); Python for CLI utilities, patch authoring
  scripts, and the applier. Single-language alternatives were
  considered and rejected. Python target 3.11+, Rust edition
  2024.
- Roadmap annotated per-tool with implementation language and
  full-semver tag format (`v0.1.0`, not `v0.1`).
- Spec §10 and §4 zip / directory examples normalised to
  full-semver tag format.
- `tools/extract.sh` deferred out of Phase 0: developers who
  run the GOG installer already produce the same extracted file
  tree, so the script is not blocking. Reinstated if a
  contributor needs from-installer extraction without running
  the installer.
- Spec §13 / §14 numbering bug fixed (two §13 sections; "Open
  questions" renumbered to §14).
- Initial project skeleton: README, spec, roadmap, docs, per-game
  patch folders (`ds1-patch/`, `ds2-patch/`), logo.
- Project framed as **OpenDS, a community toolkit**: tools,
  patches, and documentation as three first-class deliverables.
  Patches ship as **darkfix-ds1** and **darkfix-ds2**. The full
  engine reimplementation remains the aspiration encoded in the
  project name; not a roadmap commitment ([`spec.md`](spec.md)
  §12).
- Tools-first ordering established
  ([`spec.md`](spec.md) §1b, [`roadmap.md`](roadmap.md)): every
  digging-tool ships before the patches that depend on it.
  Patches start at Phase 6.
- Engine research dossier compiled from public reverse-engineering work.
- GFF file-format catalog documented.
- GPL bytecode editing strategy documented
  ([`docs/reference/gpl-bytecode.md`](docs/reference/gpl-bytecode.md)).
- DSUN.EXE binary patching strategy documented
  ([`docs/reference/binary-patching.md`](docs/reference/binary-patching.md)).
- End-to-end fix authoring workflow documented
  ([`docs/reference/patch-workflow.md`](docs/reference/patch-workflow.md)).
- GOG installer extraction verified locally on Fedora 43.
