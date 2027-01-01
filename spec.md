# OpenDS Design Spec

This document captures the design invariants and architectural
decisions for OpenDS. It is the source of truth for "what we are
building"; [`roadmap.md`](roadmap.md) tracks "in what order."

## 1. Scope

OpenDS is a **community toolkit** for SSI's Dark Sun CRPGs:

- *Dark Sun: Shattered Lands* (1993, GOG-shipped 1.10)
- *Dark Sun: Wake of the Ravager* (1994, GOG-shipped 1.10)

Three product surfaces, each shippable on its own. Tools and
documentation have priority; darkfix patches build on them:

1. **Modding toolkit (Goal 1)**: public, MIT-licensed tools
   under [`tools/`](tools/) that let anyone read, inspect,
   edit, and repack the game's files: GFF reader/writer
   (`gff-edit`), GPL disassembler/assembler, region viewer,
   dialog extractor, save inspector, install verifier. The
   toolkit is the primary deliverable. It serves any mod
   author, not just our own patch work.
2. **darkfix patches (Goal 2)**: unofficial bugfix patches
   per game, under [`ds1-patch/`](ds1-patch/) and
   [`ds2-patch/`](ds2-patch/). Applied to the player's GOG
   install; the game still runs in DOSBox under the original
   engine. These are our application of the toolkit, not the
   reason for it. A community mod author with different goals
   uses the same tools.
3. **Documentation**: every reverse-engineering finding is
   written into [`docs/`](docs/) so the next person doesn't
   have to redo the work. Cross-cutting; supports both Goal 1
   and Goal 2.

What OpenDS is **not**:

- Not a from-scratch engine reimplementation. The historical
  Godot experiment is out of scope for active development. See §12.
- Not a content mod (no new quests, no new items, no new
  regions).
- Not a re-balance.
- Not a port (still DOSBox; still DOS).

## 1a. Why a toolkit, not an engine

Multiple public engine reimplementation attempts going back to
2004 have stalled before producing a playable game (Dark Sun
World, the 2010s DSO emulator, soloscuro-archive at ~567 commits,
several other dsoageofheroes prototypes, the Beamdog Infinity
Engine port). The blocker each time is the GPL bytecode VM:
no public spec, lots of game logic, hard to verify against the
original.

OpenDS reframes the problem. Instead of "build the whole engine
in one push," we ship the artifacts you accumulate *on the way*
to an engine (disassemblers, chunk editors, format
documentation, bug patches) as standalone, useful tools. Each
one is valuable on its own. Each one chips at the GPL VM
problem. Each one is something a future engine project can pick
up and use rather than reinvent.

## 1b. Tools-first ordering

A consequence of §1a, reinforced by the Goal 1 / Goal 2 split
in §1: **anything that makes the digging easier is priority
over any specific patch.** Tools that help anyone read, locate,
edit, and verify the game's internals ship before the patches
that consume them. The patch phases of the
[roadmap](roadmap.md) (Phase 6 onward) start when the toolkit
is sharp enough that authoring fixes is plumbing rather than
archaeology.

This ordering also reflects who the toolkit serves: mod
authors first, our own patch authoring second. We are one
consumer of the toolkit among many. Tools first means each
new tool benefits every later one, and the eventual darkfix
patches inherit the leverage of the whole toolkit instead of
being authored against ad-hoc one-off code.

## 2. Target platform

- **Player platform**: anywhere the GOG release runs, primarily
  Windows, Linux, macOS. The patch is applied to the installed game
  files, then the user launches via the GOG/DOSBox launcher as usual.
- **Authoring platform**: Linux x86_64, Fedora 43+. All tooling
  (DOSBox-Staging, radare2/Ghidra, hash utilities) is
  available natively.

The patch artifact is platform-agnostic: a zip with a Python applier
and one small script per fix that lists the bytes to change (§4). It
contains no game files.

## 3. Two patch surfaces

Every fix lives on one of two surfaces:

### 3.1. Data surface (GFF edits)

Most quest bugs are GPL bytecode bugs (wrong flag set on the wrong
event, missing branch, off-by-one) and some are item/region/
dialogue data bugs. These live in `GPLDATA.GFF`, `RESOURCE.GFF`,
`SEGOBJEX.GFF`/`OBJEX.GFF`, and the various `RGN*.GFF` files.

Authoring tool: our own **`gff-edit`** (`gff-cat replace` for
chunk reinsertion). When this section was first written, the only
public GFF *writer* was `gff-tool` from
[`JohnGlassmyer/dsun_music`](https://github.com/JohnGlassmyer/dsun_music);
OpenDS now ships its own writer, with `replaceResource`'s
in-place-or-append policy ported from `GffFile.java` (see
[`CREDITS.md`](CREDITS.md)). The loop is unchanged: extract a
chunk, edit, replace.

Each fix produces:

- A short markdown writeup in `dsN-patch/fixes/<id>.md`.
- A per-fix script (Python; see §7a) that declares the edits; the
  applier makes them (§4).
- A test record: hash of the original chunk, hash of the patched
  chunk.

### 3.2. Binary surface (DSUN.EXE patches)

Bugs that the GPL scripts cannot reach (combat AI loops, sprite
culling, save/exit bugs) live in `DSUN.EXE`. We patch the executable
directly.

Authoring tools: **radare2** (preferred: scriptable, on Fedora as
`r2`) or **Ghidra** for analysis; **nasm** (shelled out to by
`tools/exe-patch --asm`) for emitting patches. pwntools and
keystone-engine were evaluated and declined 2026-09-06: pwntools
rejects the i386/16 combination outright, and keystone would be a
pip dependency buying what an installed nasm already provides.

Each binary fix:

- Identified by exact byte offsets and original-byte fingerprints in
  the canonical 1.10 GOG `DSUN.EXE`.
- Refuses to apply if the fingerprint doesn't match (we will not
  overwrite an already-patched binary or a non-1.10 build).
- **In-place only.** The applier rejects any byte patch that changes
  the file length. Every Borland overlay descriptor stores its
  payload offset as an absolute file position; one inserted byte
  anywhere before the last segment shifts every following payload,
  and the game loads garbage as code. The authoring surface
  (`tools/exe-patch`, Phase 5.7) enforces the same rule one step
  earlier: every edit is a same-length replacement or the script is
  rejected before anything is written.
- Distributed as hand-rolled `(offset, original, replacement)`
  triples (resolved 2026-09-06 over `.bsdiff`: triples carry
  per-fix fingerprints, toggle per fix, and several fixes
  compose against the same pristine file).

## 4. Patch artifact format

*(Updated 2026-09-12 to the shape darkfix-ds1 0.1.0 actually
ships; the authoritative artifact specification is
[`docs/reference/fix-format.md`](docs/reference/fix-format.md), which absorbs the
earlier sketches in `binary-patching.md` and here.)*

A darkfix patch is a directory tree:

```
darkfix-ds1-vX.Y.Z.zip         # the player zip, flattened
├── manifest.toml         # target hashes and the fix list
├── VERSION               # the patch version, read by the applier
├── README.md             # how to install, choose fixes and undo
├── LICENSE               # the patch license (MIT, resolved below)
├── apply.py              # the applier
│                         #   (repo path: ds1-patch/scripts/apply.py)
├── darkfix/              # the engine the applier and fixes share
│                         #   (repo path: ds1-patch/scripts/darkfix/)
└── fixes/
    ├── 001-deadtriggers.md    # per-fix writeup: symptom, cause, fix
    ├── 001-deadtriggers.py    # the edits, as data the applier reads
    └── ...
```

In the repo the patch lives under `ds1-patch/` with `apply.py`
under `scripts/`; the release zip flattens it so the player can
run `python3 apply.py <game folder>` from the unzipped root.

`manifest.toml` (schema version 1) declares:

- Target game (`ds1` or `ds2`)
- Required source hashes (rejects mismatched installs): every
  file at least one enabled fix touches, hashed on the canonical
  install
- Ordered list of fixes with on/off state and an optional one-line
  summary for players
- License and homepage; the patch version lives in the
  directory's `VERSION` file and is never duplicated in the
  manifest

`apply.py`:

- Verifies source-file hashes match the manifest.
- Backs up touched files to `darkfix-backup/` next to them.
- Applies each enabled fix. `--enable` and `--disable` override the
  manifest's on/off state for one run; `--dry-run` stops after the
  checks.
- Finds target files whatever their filename case, and refuses a
  folder holding two names that differ only by case.
- Reads and writes only below the game folder. A path or a link that
  leads out of it, in `darkfix-backup/` too, is refused.
- Refuses an install patched by another release, or with another
  fix set, unless `--reapply` is given. That checks the new set
  against the verified backups first, and only then restores the
  originals and applies it; if any check fails, the install stays as
  it was. An interrupted apply must be undone with `--unapply` first.
- Writes a `darkfix-applied.json` next to the game files for
  later un-applying or upgrading. The journal is written as
  *pending* before the first write and completed after the last:
  an apply interrupted partway is refused on the next run, and
  `--unapply` restores what the interrupted run reached from
  `darkfix-backup/` instead of stranding a half-apply. Backups and
  restores are written atomically, and backups are deleted only
  after every file is restored.

Reverse step (`apply.py --unapply`) restores from `darkfix-backup/`.

`ds1-patch/scripts/` and `ds2-patch/scripts/` are byte-identical
copies of one engine. Each tree stays self-contained; CI fails if
they differ.

## 5. Fix policy

Each fix:

1. Targets a documented bug (preserved in
   [`docs/reference/known-bugs.md`](docs/reference/known-bugs.md) or a new entry).
2. Ships with a writeup explaining the symptom, the root cause,
   and the patch.
3. Has a stable identifier (`fix.ds2.mines-elevator`) that
   survives renumbering.
4. Is **on by default** if it is a clear bug.
5. Is **off by default** if it is balance-affecting (XP exploits,
   item duplication, etc.), if it is an option rather than a fix, or
   while it is a beta fix waiting for runtime QA. User can enable
   with `--enable`.
6. Has a regression test: the bug is reproducible on a clean install,
   and the bug is gone on a patched install.

Fixes are not bundled into one giant patch. Each fix is independent
and can be enabled or disabled. Several enabled fixes may target
the same file when their edit ranges are disjoint (amended
2026-10-07; the original rule refused any second same-file fix,
which forced every later GPLDATA fix to ship disabled): the applier
composes them into one write per file, re-checking every
fingerprint in sequence, and records the merged patched hash in
the journal so --verify and --unapply see one consistent file.
Overlapping ranges still refuse at check time (before any write)
with the offending offsets named: no fix script knows another's
edits, so an overlap would corrupt the first fix.

## 6. GPL bytecode

*(Updated 2026-09-15 to the shipped stack; the "no reassembler in
v1" stance this section carried since Phase 0 is obsolete:
`gpl-asm` is real, and `fix.ds1.deadtriggers` was authored with
it.)*

Quest fixes require disassembling, editing, and reassembling GPL
("Game Programming Language") bytecode chunks. The authoring
stack, as shipped:

1. **`gpl-disasm`** reads `GPL ` chunks and emits annotated
   mnemonic source or JSON (100% corpus alignment, CFG labels,
   curated symbol names). Opcodes that aren't decoded yet are
   emitted as `db` byte literals.
2. **Edit the disassembly** by hand or in a patch script.
3. **`gpl-asm`** turns the edited disassembly back into
   bytecode, byte-identically (600/600 corpus chunks
   round-trip). Its `--patch` mode applies label-anchored TOML
   patch scripts: every edit addresses `"<label> + N"` or a
   curated symbol name (never hand-counted bytes) and carries a
   mandatory `bytes_old` fingerprint; `--dry-run` validates
   without writing.
4. **`gff-cat replace`** (gff-edit) reinserts the patched chunk
   into the GFF, in place when it fits, appended otherwise.

The shipped EDITS in a darkfix are the verified bytes at absolute
file offsets (§4), so the player-side applier needs none of these
tools at apply time; the stack above is the authoring side.

`soloscuro-archive`'s partial GPL parser was the closest public
prior art and the starting point. The DSO v1.0 client (per
greg-kennedy's wiki) shipped with debug symbols including GPL
function names: the highest-value cross-reference we have, now
curated into `tools/gpl-disasm/syms/`.

See [`docs/reference/gpl-bytecode.md`](docs/reference/gpl-bytecode.md) and
[`docs/reference/fix-format.md`](docs/reference/fix-format.md).

## 7. Tooling stack

| Tool                  | Purpose                                  |
|-----------------------|------------------------------------------|
| `innoextract`         | Unpack GOG installer EXE                 |
| `gff-edit` / `gff-cat`| Read/write GFF chunks (our own writer)   |
| `libgff gfftool`      | Reference reader, extraction sanity      |
| `dosbox-staging`      | Run the original game for repro/testing  |
| `radare2` / `r2`      | Disassemble & patch DSUN.EXE             |
| `ghidra`              | Heavier static analysis on DSUN.EXE      |
| `nasm`                | Assemble 16-bit patch bytes (`exe-patch --asm`) |
| `python3`             | Applier script and authoring helpers    |
| `flac`/`vorbis-tools` | Inspect DS2 redbook OGG tracks (rarely)  |

`bsdiff`/`bspatch` were dropped 2026-09-06: fixes are in-place
offset-keyed byte edits, so no diff format is needed.

All available on Fedora via `dnf`. See
[`docs/reference/build-environment.md`](docs/reference/build-environment.md).

## 7a. Implementation languages

OpenDS tools we author are written in **Rust or Python**, split
by role:

| Role                                                          | Language | Why                                                                              |
|---------------------------------------------------------------|----------|----------------------------------------------------------------------------------|
| Foundation libraries (other tools depend on them)             | Rust     | Correctness and perf matter; engine-inheritable.                                 |
| Heavy-lifting tools (disassembler, assembler, region renderer)| Rust     | Throughput-bound; benefit from strict types; single-binary distribution.         |
| CLI utilities (verify, inspect, extract-as-JSON)              | Python   | Iteration-bound; stdlib-preferred; no build step for contributors.               |
| Patch authoring scripts and applier                           | Python   | User-runnable; readable by anyone reviewing a fix.                               |

Tool-by-tool assignment:

| Tool                                  | Language                                          |
|---------------------------------------|---------------------------------------------------|
| `verify-install`                      | Python                                            |
| `gff-edit` (library) + `gff-cat` (CLI)| Rust                                              |
| `repro/` (DOSBox harness)             | Python                                            |
| `gpl-disasm`                          | Rust                                              |
| `dialog-extract`                      | Python                                            |
| `save-inspect`                        | Python                                            |
| `region-render` (maps, script overlays) | Rust                                            |
| `gpl-asm`                             | Rust                                              |
| `gpl-text` (GPL strings and names, JSON tables)    | Rust                                 |
| `font-extract` (FONT codec)           | Rust                                              |
| `image-extract`                       | Rust                                              |
| `audio-extract`                       | Python                                            |
| `xmi2mid`                             | Python                                            |
| `opends` (umbrella CLI)               | Rust                                              |
| `atlas` (static-HTML site)            | Python                                            |
| `ovr-map` (overlay mapper)            | Python                                            |
| `ovr-carve` (analysis MZ flattener)   | Rust                                              |
| `opcode-fuzz`                         | Python (runs the game through `repro`)            |
| Per-fix patch scripts                 | Python                                            |
| `apply.py` (applier)                  | Python                                            |
| `exe-patch` (EXE patch authoring)     | Python                                            |

**Language defaults**

- Python target: **3.11 or newer** (we rely on `tomllib` in
  stdlib).
- Python tools are **stdlib-only**. (This used to carry a
  pre-approved `bsdiff4` exception for the applier; resolved
  2026-09-06: the darkfix model is in-place offset-keyed byte
  edits, which need no diff library, so the applier ships with
  zero dependencies and the exception is retired. Patch-byte
  assembly uses the system `nasm`, not a Python library.)
- Rust target: **stable channel, edition 2024**. A minimal
  dependency tree is acceptable from the start: `clap` for CLI
  parsing, `anyhow` / `thiserror` for errors, `serde` plus
  `toml` / `serde_json` where format I/O is needed. Anything
  beyond requires per-tool justification.

**Why both languages, not one**

A single-language toolkit was considered. Python-only loses the
engine-inheritable foundation Rust gives (`gff-edit`,
`gpl-disasm`, `gpl-asm`, `region-render`): those crates are
exactly the artifacts a future engine project would want to
absorb without rewriting. Rust-only adds build complexity to
tools that don't need it (verify-install, per-fix scripts, the
applier) and slows reverse-engineering iteration on small
exploratory tools. The split-by-role tax is one extra toolchain
on the contributor's machine; the gain is each tool fits its
workload, and the artifacts that matter long-term are written
in the language that benefits.

## 8. Repository layout

```
opends/
├── README.md
├── spec.md                 # this file
├── roadmap.md
├── patchnotes.md
├── CREDITS.md              # per-feature upstream attribution
├── AGENTS.md               # guidance for coding agents
├── CONTRIBUTING.md
├── Cargo.toml              # the Rust workspace
├── justfile                # the same gates CI runs
├── ruff.toml               # the pinned Python linter
├── .github/                # CI, release workflow, issue templates
├── LICENSE
├── logo.svg
├── .gitignore              # .games/, scratch/
├── docs/
│   ├── README.md           # the documentation index
│   ├── reference/          # evergreen reference (formats, flows, GPL, RE, patching)
│   ├── catalogues/         # machine-generated data dumps (regenerated, never hand-edited)
│   ├── reports/            # dated campaign dig records
│   ├── qa/                 # runtime-QA plans and rig notes
│   ├── cookbook/           # tested walkthroughs
│   └── source-hashes/      # canonical SHA256 install manifests
├── ds1-patch/              # darkfix patch for Shattered Lands
│   ├── README.md
│   ├── manifest.toml
│   ├── fixes/              # one .md + script per fix
│   └── scripts/            # apply.py and helpers
├── ds2-patch/              # darkfix patch for Wake of the Ravager
│   ├── README.md
│   ├── manifest.toml
│   ├── fixes/
│   └── scripts/
├── tools/                  # the public toolkit
│   ├── verify-install/     # hash a player's install
│   ├── gpl-disasm/         # GPL bytecode disassembler
│   ├── gff-edit/           # GFF chunk editor (Rust)
│   └── ...                 # one folder per tool
├── port-spike/             # the closed Godot spike (section 12)
└── .games/     (gitignored) # GOG installers + unpacked
                             # game files (.games/ds1, ds2)
```

The repo name `opends` is the umbrella project. The patches
shipped from inside it are referred to as **darkfix patches**
(`darkfix-ds1`, `darkfix-ds2`); that is the name players and
release artifacts see. Tools are referred to by their own names
(`gpl-disasm`, etc.). OpenDS names the toolkit, patches, and
reference material.

## 9. Versioning

- Each game's patch versions independently:
  `darkfix-ds1-vMAJOR.MINOR.PATCH`, `darkfix-ds2-vMAJOR.MINOR.PATCH`.
- MAJOR for breaking format / target changes.
- MINOR for new fixes.
- PATCH for fixes-to-fixes.
- There is no umbrella version and nothing ships from the repo root;
  the only tags are per-tool / per-patch (`<item>-vX.Y.Z`), per
  `docs/reference/versioning.md`. *(This section previously described an
  umbrella `vYYYY.MM.X` scheme that was never the policy.)*

## 10. Distribution

Per-tool and per-patch releases under `github.com/VirInvictus/opends`.

- **Patches**: each release has one player zip,
  `darkfix-ds1-vX.Y.Z.zip` or `darkfix-ds2-vX.Y.Z.zip`. The user
  downloads it, unzips it and runs `python3 apply.py /path/to/game`.
  Versions with a prerelease part, such as `0.2.0-beta.8`, are published
  as GitHub prereleases.
- **Tools**: a release is a tag with its notes. Nothing is attached;
  tools are built or run from the source tree.

A future Flatpak helper can wrap this for Linux desktop users; not
in v1 scope.

## 11. Testing

Three levels:

1. **Unit**: patch script applies cleanly to a known-hash source
   and produces a known-hash output.
2. **In-game**: DOSBox-Staging runs the patched game; a recorded
   playthrough trace reproduces the bug-trigger and the bug doesn't
   fire.
3. **Manual**: Brandon plays the game.

CI runs the first level plus the static checks: `cargo fmt`, `clippy`
and `cargo test`; `ruff`, `compileall` and every Python tool's
`--selftest` on Python 3.11 and 3.14. It has no game files, so the
corpus tests skip there and run locally, as do the in-game and manual
levels.

## 12. Engine scope and the historical spike

As of 2026-12-11, OpenDS has no engine or port on its roadmap.
[`port-spike/`](port-spike/) preserves an early Godot experiment and its
comparison artifacts for reference. Its old completion gates are not
deliverables or instructions to resume the experiment.

The toolkit and reference material are the deliverables. Keep findings
traceable to evidence, file-format readers and writers backed by
regressions, and independently useful tools documented. Independent
engine projects can use them without sharing an implementation or a
roadmap with OpenDS. See [upstream projects](docs/reference/upstream-projects.md)
and the [documentation index](docs/README.md).

## 13. Tool publication policy

Every utility built in service of a fix is a candidate for
public release as a standalone tool, even tools we initially
build "just for our own use." If a tool would help anyone else
working on Dark Sun (or any other GFF-based SSI title), it
ships:

- Its own README, with examples and known limitations.
- MIT license unless there's a specific reason otherwise.
- An entry in `tools/README.md` (an index of the toolkit).
- Versioned releases when meaningful (a parser that gets
  better over time deserves tags).

If a tool turns out to have wider applicability than Dark Sun
specifically (e.g., a generic GFF inspector), we factor it into
its own repo and link from the toolkit index, but we don't do
this prematurely. One repo until friction proves we need two.

## 14. Open questions

- ~~One repo or two~~ RESOLVED: one umbrella repo with subfolders.
- ~~License~~ RESOLVED 2026-09-15 (Brandon): the patches are
  MIT, same as the tooling; each `dsN-patch/` carries a LICENSE
  and `build-release.sh` stages it into the player zip. (The
  patches include no game data, but they are derived works of
  reverse-engineering; Public Domain was the alternative and was
  declined to keep one license across the repo.)
- How to handle the GOG-Linux-DOSBox `cloud_saves/` directory in
  the applier: back it up too, or leave it alone?
- Should we publish the GPL disassembly itself, or treat it as
  internal-only (for risk-reducing the project's relationship with
  WotC's IP)? PARTIALLY RESOLVED: the resolved dispatch tables for
  both games shipped as reference docs
  (`docs/reference/dispatch-table-ds1.md`, `dispatch-table-ds2.md`)
  and the opcode semantics are published in
  `docs/reference/gpl-opcodes.md`; a full annotated disassembly
  listing remains unpublished.
