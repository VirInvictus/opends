# Upstream Projects

The reverse-engineering work we are building on. Coordinating with
these projects is preferable to duplicating their work.

## 1. dsoageofheroes (paulofthewest)

A major public RE effort -- now dormant: every one of the
organization's seven repos is frozen at the commits our pins record
(libgff's tip, 2026-05-04, IS our pin), verified repo-by-repo in the
2026-12-19 mining audit ([../reports/upstream-mining-2026-12-19.md](../reports/upstream-mining-2026-12-19.md);
the live engine lanes are Zenlor, daaki85 and Arkana). The umbrella
organization is on GitHub as [dsoageofheroes](https://github.com/dsoageofheroes).
Lead: **Paul West**. Discord: https://discord.gg/W942xHN72S.

### `libgff`

- URL: https://github.com/dsoageofheroes/libgff
- Language: C, with optional Zig
- License: MIT
- Status: actively maintained as of May 2025

The reference GFF reader. Full chunk-type catalog in
`include/gff/gfftypes.h`. Provides:

- `gffmod`: library with image, palette, animation, map, window, GPL,
  character, region, item, text, audio readers
- `gfftool`: CLI for listing and extracting chunks
- Bundled `xmi2mid` for XMI → standard MIDI conversion
- Build via CMake, Zig, Make, or Premake5

**darkfix strategy**: use `libgff`'s `gfftool` as a read-side reference
and validation tool. We don't reimplement the reader for v1; we either
shell out to `gfftool` or read just enough of the format to extract
`GPL ` chunks for our disassembler.

### `soloscuro-archive`

- URL: https://github.com/dsoageofheroes/soloscuro-archive
- Language: C, Lua scripting layer
- License: MIT
- Status: stalled 2023, ~567 commits

The most mature engine reimplementation attempt. Stack:

- SDL2, SDL2_mixer, SDL2_image, SDL2_ttf, SDL2_net
- libsndfile, libadlmidi (OPL synthesis)
- Lua 5.3 (scripting bridge)
- GitHub Actions CI for Linux + MSYS2/Windows (Windows build is
  currently broken)

DS1 ("Shattered Lands") is the primary target; DS2 and DSO are stated
goals but unimplemented. Runs as a GFF browser plus a Lua script test
runner: no playable end-to-end yet.

Includes `code-generation/powers/` directory pulling DS1, DS2, and DSO
power tables: useful for validating our `opends-rules` data.

**darkfix strategy**: read the source for two things ;
(1) the partial GPL parser in `src/gpl/`, which is our starting point
for `gpl-disasm`, and (2) the chunk-reading logic, useful for
validating what we extract.

### `soloscuro` (the Zig rewrite)

- URL: https://github.com/dsoageofheroes/soloscuro
- Language: Zig (66%) + C (33%)
- License: MIT
- Status: very early; ~7 commits, README is "TBW"

The presumed successor to `soloscuro-archive`. Worth watching but not
relying on.

### `libsoloscuro`

- URL: https://github.com/dsoageofheroes/libsoloscuro
- Language: C + Zig + Lua
- License: none shipped (corrected 2026-09-05; the clone carries no
  LICENSE file: treat as all-rights-reserved until upstream adds
  one; code must not be copied, only cited)
- Status: early

Internal name "nucleo": "core rules to work with libgff and soloscuro."
A game-rules layer (AD&D 2e Dark Sun) intended to sit above libgff.

### `soloscuro-orx`

- URL: https://github.com/dsoageofheroes/soloscuro-orx
- Language: C
- Status: experimental

Alternate engine attempt using the Orx 2D engine. Looks dormant.

### `soloscuro-oldgo`

- URL: https://github.com/dsoageofheroes/soloscuro-oldgo
- Language: Go + C
- Status: archived

An older Go-based DSO server/client experiment.

### `the-dark-lens`

- URL: https://github.com/dsoageofheroes/the-dark-lens
- Status: documentation-only

Tiny but useful: `DSO Players e-mails.txt`, `PacketFormatDSO.txt`,
`xmi-tracks.txt`. The XMI tracks file names DSO tracks (Slave Pens,
Arena, Sewers, ...), not DS1 tracks: the two games share the XMI
format but not the soundtrack. Still useful as a format reference.
Note: `DSO Players e-mails.txt` contains personal information; never
quote or absorb its contents.

## 2. dsun_music (John Glassmyer)

- URL: https://github.com/JohnGlassmyer/dsun_music
- Language: Java (Maven)
- License: MIT
- Status: stable, niche; frozen upstream (last push 2021-12; newest
  push anywhere in the account 2023-05, checked 2026-12-19)

An independent, earlier reverse-engineering effort. Four CLI tools:

- `gff-tool`: extract and **replace** GFF contents (write support
  exists here, unlike libgff)
- `xmi-tool`: describe and modify PSEQ/LSEQ/GSEQ XMI sequences
- `image-tool`: render bitmap chunks to TIFF
- `region-tool`: render terrain to TIFF

**Historical role**: `gff-tool`'s **write support** was the
original keystone of the data-patch path, back when it was the
only public GFF writer. Superseded by our own `gff-edit`
(spec §3.1): its in-place-or-append `replaceResource` policy is
what `gff-edit` ports (credited in [`../../CREDITS.md`](../../CREDITS.md)),
and every GPL fix now flows through `gff-edit` + `gpl-asm`, no
JVM required. `gff-tool` remains the reference implementation of
the writer policy.

## 3. DarkSunOnline (Greg Kennedy)

- URL: https://github.com/greg-kennedy/DarkSunOnline
- Language: Python + C + Perl
- License: AGPL-3.0
- Status: last upstream push 2025-05-27; repo and wiki quiet since
  (an earlier "actively maintained as of February 2026" line here
  was publicly unverifiable and corrected 2026-12-19 in the mining
  audit -- confirm by correspondence if it reflects private
  contact). Greg's 2026 activity is upstream ScummVM work (MADE/KYRA,
  PR #8008 merged 2026-11-20).

DSO-specific (Crimson Sands). Ships:

- A Python 3 server (`DSOServer/server.py`, listens TCP/14902, SQLite
  credentials)
- A Win16 launcher utility for connecting the original 1.0 client
- Wiki with reverse-engineering notes

**Crucial detail**: Greg's notes report that **the DSO v1.0 client
shipped with debug symbols including function and variable names.**
DSO inherited the WotR codebase, so those symbols are the single
best public source of named functions for the Dark Sun engine
internals at large. We should reference them when stuck on opcode
identification or function purpose.

The DSO project also documents prior revival attempts: Dark Sun World
(2004–2008), and a 2010s emulator shut down by Wizards of the Coast.

**darkfix strategy**: out of scope as a project to integrate
with (multiplayer rather than single-player), but the v1.0 debug
symbols are a research goldmine for naming functions in WotR's
`DSUN.EXE` when binary patching. Greg's repo extracts the
symbol table to `tools/symbols.txt`: 3,530 named functions and
2,247 named globals/labels. Locally checked out at
`.dso-online/` (research mirror; AGPL-3.0, never redistributed).
We curate hand-verified DSO-to-DS2 mappings in
[`dso-symbols.md`](dso-symbols.md); the symbol file itself is
the load-bearing reference for `gpl-disasm v0.4.0+` symbol
import and any future binary patching. Coordinate with Greg
before exploring publication of derived work; he has done the
homework on what's safe to publish.

## 4. yuan-ti (Calvin Rodo)

- URL: https://github.com/CalvinRodo/yuan-ti
- Language: C# (Godot 4.7 / .NET 10 engine) + Python (toolkit and Flask viewer)
- License: MIT (dual copyright: yuan-ti contributors 2026 + John
  Glassmyer 2018, reflecting the toolkit's descent from `dsun_music`)
- Status: dormant since 2026-11-07 (pushed_at 2026-11-07, main
  `f61c5bd`, all branches pre-freeze, no releases after v0.1.65;
  checked 2026-12-19 in the mining audit). Calvin's last public
  Dark Sun activity is the 2026-11-24 opends #13 comment. The
  active public continuation is
  [artnavsegda/darksunrus](https://github.com/artnavsegda/darksunrus)
  (2026-11-28, MIT, C#): a yuan-ti derivative carrying the Godot 4
  engine plus a Russian AI translation pipeline and a Region Node
  Map viewer (static MAS analysis producing a party TELEPORT graph
  -- RE value if mined).
- Came to us via opends issue #13 (2026-11-13). Workspace clone at
  `~/.gitrepos/yuan-ti/` (read-only reference; catalog row in
  `~/.gitrepos/AGENTS.md`).

A DS1 engine rewrite plus the toolkit it grew out of, with DS2
partial and Al-Qadim partial (the toolkit's stated support). The
engine runs the full DS1 loop: chargen, every region, GPL scripts,
conversations, turn-based combat with psionics and the original
monster AI, items, saves, and a mod system replacing loose-file
resources. The toolkit side is a GFF parser, image decoder, GPL
disassembler, structured record parsers, and a web viewer; the RE
notes in `.github/instructions/` include a 2,548-line
`dsun-exe-reference.md` (derived with Ghidra 12.1.4 via REA, the
same tooling lane as ours) with the GPL interpreter's segment map,
expression grammar, and a combat/AI chapter.

**Where the work meets ours:**

- `engine/src/DarkSun.Game/Scripting/GplRepairs.cs` ports our
  darkfix-ds1 fixes byte-for-byte (verified against GOG 1.10 on
  2026-11-13: 23/23 fingerprints clean), implements three of our
  triage candidates, and adds 17 script-bug discoveries
  of Calvin's own. Ours shipped as darkfix-ds1 0.2.0-beta.1's
  serf-follow / mindhome-award / messenger-trigger; Calvin's
  findings shipped through the gate as the beta.1 halfling-race /
  tracking / grate-hack fixes and beta.3's legcrusher-gone. The
  full classification and adoption gate:
  [`detour-repairs.md`](detour-repairs.md); the catalog rows:
  [`known-bugs.md`](known-bugs.md) §3.6.
- The detour mechanism (length-changing script repairs without
  moving any address) is adopted and implemented: the applier's
  REPAIRS path (darkfix-ds1 0.2.0-beta.1) plus gpl-asm 0.10.0's
  `assemble_movable`; credited in
  [`../../CREDITS.md`](../../CREDITS.md).
- Exchange briefs prepared 2026-11-13 (DS2 decode, the DS1
  region-change question, symbol exchange, runtime QA):
  [`../reports/exchange-yuan-ti-2026-11-13.md`](../reports/exchange-yuan-ti-2026-11-13.md).
- Knowledge-mining pass complete 2026-11-13: the GPLX field map
  ([`gplx-field-map.md`](gplx-field-map.md)), the Obsidian
  engine-bug catalog relay, the combat/rules cross-check, the
  REQUEST-name catalog, Al-Qadim LIB pointers, and harness
  patterns ([`../reports/community-crossread-2026-11-13.md`](../reports/community-crossread-2026-11-13.md)).
  Still open on both sides: the 0x8000 keyword-object identities,
  resistances/immunities beyond the fire elemental, OP_28.

Their engine README credits OpenDS for the shipped-script bug
catalog that its repairs option implements; the reuse pattern we
hoped for when darkfix published.

## 5. DarkSunTools (TimQuester)

- URL: https://github.com/TimQuester/DarkSunTools
- Language: C# / .NET 9 (WPF resource editor + codec class library)
- License: **Apache-2.0**, added 2026-11-14 (commit `1a5fe61`,
  answering our 2026-11-13 ask in opends issue #14). Code adoption
  is licensed and credited; the 2026-11-13 facts-only era (and its
  revert-on-failure plan) is closed.
- Status: workspace clone at `~/.gitrepos/DarkSunTools/`, current
  to master. 13 releases Nov 1..Dec 14 2026 (v1.10.0..v1.16.5: BMA +
  PNG + text JSON export, WIND/BUTN editors, the DSUN.EXE strings
  editor, CINE BMP stills, a DS2 project, GPL shortening, OJFF/RDFF
  name import/export, project-wide JSON string search). Their NAME
  parser now asserts the 25-byte stride -- our file-formats critique
  was adopted upstream, closing that loop. Al-Quadim disassembly is
  announced only (zero files at HEAD, checked 2026-12-19). No
  kind-2 (uncompressed) string support: their codec rejects the
  subtype outright.

A Dark Sun resource-editing toolkit whose center of gravity is a
Russian fan-translation workflow: FONT glyph replacement (a
round-trip-tested font codec), fixed-length GPL string editing
(same character count => same byte count, no padding after the
0x03 terminator), and a transliteration layer mapping Cyrillic
back onto the Latin glyph codes the 7-bit font actually stores.

**What we have adopted** (Apache-2.0, credited in
[`../../CREDITS.md`](../../CREDITS.md)): the string codec as the
reference for our independent cross-check implementation
(`tools/gpl-disasm/src/darksun_tools_codec.rs`, gpl-disasm 0.9.0;
44,851 corpus candidates agree), the FONT codec +
transliteration + the Cyrillic mapping data as a straight port
(`tools/font-extract/`, font-extract 0.1.0, corpus round-trip
pinning both shipped FONT 100 chunks), and the `GPLDocument`
fixed-length editing layer as `tools/gpl-text/` (gpl-text 0.1.0,
the survey's top PORT-later item, built once its gating text
tool existed). The portability survey (2026-11-17) verdicts for
the rest of the repo:

- **PORT later**: the `NAME` record decode (additive;
  our verified DS1 shape is in
  [`file-formats.md`](file-formats.md) §NAME), the TEXT/MSG batch
  export JSON schema (prior art for a translation batch format),
  and their EXE-size version table (reconcile against
  [`source-hashes/`](../source-hashes) and
  [`install-variants.md`](install-variants.md) before trusting).
- **SKIP**: their GFF reader and GPL chunk parser/opcode table
  (the table is 129/129 identical to our PARAM_COUNTS and the
  parser cites our walker as its source), their image module for
  stills (image-extract covers all three encodings and also
  encodes; the 2026-11-23 animation and import/export work below
  is outside this verdict), `BitChomper`/`Options`, `GFFtool`.
- **Do not mine as reference: `TextTools/`** (the legacy
  prototype). Its encoder pads edited strings with spaces/zero
  bytes to the original block size, which is exactly what the
  fixed-length invariant forbids: post-terminator bytes execute as
  opcodes. It also string-scans raw 0x05 markers (the
  false-positive mode the chunk parser exists to replace). It is
  superseded by their own `GplStringCodec`; nothing from it
  belongs in a port.
- **Cross-check nuggets already folded in**: the 0x02
  uncompressed-string shape note (their "2-bit rotation, 0xC0
  terminator" independently corroborates our 2026-09-19 decode,
  [`gpl-vm.md`](gpl-vm.md)), and the FONT/name-pool facts behind
  [`file-formats.md`](file-formats.md) §FONT/§NAME.

2026-11-23: upstream moved into the animation lane Tim flagged in
issue #14: BMA animation decode and frame playback, per-frame
palettes lifted from ACF animation scripts, and PNG export/import
for the frames (his caveat: the palette comes from the animation
scripts, so a changed palette can misdisplay). That is the same
BMA/ACF ground [`cinematics-ds1.md`](cinematics-ds1.md) documents
for DS1 cinematics, and the portability survey's image-module
verdict above predates it.

Their upstream CI drifts (a dotnet 8 pin against net9.0 targets)
and the WPF project is Windows-bound; the portable surface is
`Common/` plus three files in `DarkSunRE/Models/`, and its tests
(`ToolsTests/`, xunit) run on Linux.

## 6. daaki85 (Obsidian Edition + darksun-recompiled)

One author, two projects: the mod whose findings reached us
through yuan-ti's relay, and the recompilation that is the
community's live engine lane. The mod's README credits OpenDS by
link (our notes and script fixes). This section records the
provenance and licensing scope of each project. Both are
actively released: Obsidian 2.21.6 (2026-12-18, 12 releases since
our last cross-read, both base games playable from the Loader
with a choice of GOG DOSBox / DOSBox-X / Recompiled as the
engine) and Recompiled v0.2.6-alpha (2026-12-18, ten releases in
the 2026-12-02..18 window audited in the 2026-12-19 mining pass,
[../reports/upstream-mining-2026-12-19.md](../reports/upstream-mining-2026-12-19.md)).
The Obsidian Edition also keeps `reports/community/` notes
addressed to OpenDS (marked "not posted"): a Cure Critical /
Alhena correction note and a static review of our darkfix-ds1
0.2.0-beta.4 packet -- the latter caught the malformed tracking
encoding we re-encoded in 0.2.0-beta.5 (credited in
[`../../CREDITS.md`](../../CREDITS.md) and the fix doc).

### `darksun-obsidian-edition`

- URL: https://github.com/daaki85/darksun-obsidian-edition
- Language: Python (the loader) plus patched game resources
- License: GPL-3.0 for the mod's own code and documentation (the
  game's own art is excluded)
- Status: actively released as of 2026-11-23 (2.19.2)
- Workspace clone at `.darksun-obsidian-edition/` (read-only
  research; GPL-3.0)

A mod for DS1 (the GOG release, still in DOSBox): rules closer to
AD&D 2e, kits, new spells, items, and people, the party's gear
drawn on the map, and every roll shown live in a combat log. A
loader launches it and keeps the full dice log per session.

**Where the work meets ours:** the findings relay (15 engine-bug
rows with `DSUN.EXE` addresses, the acid-check rules, and the
dice-log test oracle) reached us through yuan-ti's
`.github/instructions/ref_notes_from_obsidian.md` before we knew
the primary source. Ours verified the catalog into
[`known-bugs.md`](known-bugs.md) §3.7 (the Trustee stall shipped
as `fix.ds1.trustee-rounds` after our own trace; withdrawn in
darkfix-ds1 0.2.0-beta.8 on 2026-12-28 when Arkana Mechanika's
cross-check disproved the stall, see known-bugs 3.6 row 8), credited the
rows in [`../../CREDITS.md`](../../CREDITS.md), and recorded the
oracle in [`re-tooling.md`](re-tooling.md). Now that the primary
repo is identified, future relays can go direct.

### `darksun-recompiled`

- Project: [daaki85/darksun-recompiled](https://github.com/daaki85/darksun-recompiled)
- Language: C generated from the original executables, with a Python
  lifting toolchain and a native runtime for Windows and Linux.
- License: MIT for the project's own code, tools, and documentation.
  Players generate the translated code and game-derived files from their
  own GOG copies. Third-party components retain their existing licenses.
  [LICENSE](https://github.com/daaki85/darksun-recompiled/blob/816ab9ffe326a0c75200b32e883581c2eefe1c20/LICENSE), [upstream licensing scope](https://github.com/daaki85/darksun-recompiled/blob/816ab9ffe326a0c75200b32e883581c2eefe1c20/README.md#license)
- Workspace clone: `.darksun-recompiled/`, read-only for cross-reference.

Pin note (2026-12-19 mining audit): OpenDS pins `816ab9f`, which
is dated 2026-12-02 ("Honour the Loader's patch switches in both
games"), not Nov 23 as earlier prose said. The audited window ran
to `6df8690` (2026-12-18): 680 commits, ten releases
v0.1.1-alpha..v0.2.6-alpha, docs restructured into
`docs/releases/*` plus a `docs/research/` index. The research
docs' widescreen/day-night work (DS2 redraw entry points, the SL
520-entry combatant table, midnight-lighting DAC tables) is
profiled in the mining report. Upstream's November 30 alpha
reports that both base games and both
Obsidian Edition variants build, launch, and pass the documented
smoke suite. The base game checkpoints include the arena and its
scripted fight in *Shattered Lands*, and the opening cinematic and
first conversation in Tyr in *Wake of the Ravager*. The modded
playthrough checks extend to the Tari warren and Kalaobuta's fight,
respectively. Verified December 2 against
[`816ab9f` status](https://github.com/daaki85/darksun-recompiled/blob/816ab9ffe326a0c75200b32e883581c2eefe1c20/docs/STATUS.md).

The executable translation uses a small emulated PC for DOS, BIOS,
VGA, timer, mouse, and XMS behavior. The overlay loader, audio
drivers, and save startup behavior are useful cross-checks for
OpenDS. The [November 23 cross-read](../reports/daaki85-crossread-2026-11-23.md)
records the earlier prototype and its licensing status at that date.

## 7. Other tools

| Project / Tool                  | Purpose                                                 |
|---------------------------------|---------------------------------------------------------|
| **FearLess Cheat Engine tables**| Memory editing tables for DS1 and DS2                   |
| **DREAD +10 Trainer**           | Classic DOS-era trainer                                 |
| **TarrasqueOfTyR/dark-sun-online-port** | HLE Windows/SDL2 port of the DSO Crimson Sands v2.8 client (2026-11-15, v0.6.4 same day; hooks on clib/Win16/DOS/VGA boundaries; experimental offline single-player). NO source published (binaries + a restrictive license prohibiting port decompilation): facts-only citation, nothing portable. https://github.com/TarrasqueOfTyR/dark-sun-online-port |
| **Preserver Engine**            | Community DS1 research. Tables read from the bytes of `DSUN.EXE` (slips, limits, region exits, routines) are public at https://github.com/preserverengine/preserver-facts under CC0 since 2026-12-27; [our review](../reports/preserver-tables-2026-12-26.md). Earlier findings came through issues: the SAVE chunk map + clock guard + shop arithmetic credited in save-inspect 0.9.9 and object-formats 4.1, and the SCMD 0x20 sprite-swap reading on yuan-ti issue #164 (unresolved against Zenlor's sound-slot reading). Watch: added as a collaborator on BOTH daaki85 repos 2026-12-18, so first code may land upstream |

URLs:

- DS1 CE table: https://fearlessrevolution.com/viewtopic.php?t=23768
- DS2 CE table: https://fearlessrevolution.com/viewtopic.php?t=23944
- DREAD trainer: https://archive.org/details/D-SUNTRNsoftware

These are reverse-engineering aides, not assets. Useful for
identifying memory layouts and verifying our rules-engine math
against the original binary.

## 8. Inactive / dormant

- **Beamdog forums Shattered Lands → Infinity Engine port** ;
  https://forums.beamdog.com/discussion/72931: modders
  recreating DS1 inside BG2:EE. Not a reimplementation; a port.
  Useful as an asset-conversion reference if we want a sanity-check
  on how someone else extracted regions.
- **Rex St. John's SSI RE lane** (watch, 2026-12-19): his
  "Reverse Engineering Spelljammer at Claude for Games" writeup
  (2026-10-12) names Shattered Lands as his next target -- an
  AI-assisted Ghidra/DOSBox-Staging workflow much like ours. No
  Dark Sun repo exists yet (checked rexsaurus); speculation
  flag: not started as of the audit.

## 9. ScummVM

**No support, no pending engine.** Dark Sun has not been adopted by
ScummVM. The project broadened scope to RPGs (Xeen, EOB I/II are in)
but no Dark Sun engine has been merged or proposed. This is the
project's gap to fill. Re-verified 2026-12-19 (152 engines, zero
Dark Sun commits or news mentions; nearest RPG precedents: Dungeon
Master and Harvester in 2026.4.0) -- and a web-search claim that
Dark Sun was "added to ScummVM support in 2023" is refuted by all
primary evidence; do not let it into these docs.

## 10. Coordination strategy

Before duplicating any non-trivial RE work:

1. Check libgff's chunk catalog and source.
2. Cross-check `dsun_music`'s implementation if a chunk seems
   ambiguous.
3. Ask in the dsoageofheroes Discord.
4. For DSO-related questions, ask Greg Kennedy.

The point is that this is a small enough community that we should
ship code, not duplicate effort.
