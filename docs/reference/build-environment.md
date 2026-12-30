# Build Environment

Fedora-first dev setup for authoring darkfix patches. Other
distros and OSes work too; commands below are for Fedora.

## 1. System packages

```sh
sudo dnf install \
    innoextract \
    unrar p7zip p7zip-plugins \
    radare2 hexedit \
    python3 python3-pip \
    git just nasm \
    ffmpeg ydotool \
    flac vorbis-tools
```

- `nasm` assembles and checks patch bytes (`tools/exe-patch`).
- `just` runs the same checks as CI: `just gate`, or `just rust` and
  `just python`.
- `ffmpeg` writes GIFs and records test runs; `ydotool` presses keys in
  them. Both are optional, and `tools/repro/README.md` has the `ydotool`
  setup.

The Rust tools need a current stable Rust (edition 2024) with `rustfmt`
and `clippy`, for example from [rustup](https://rustup.rs/). `cargo build`
from the repository root builds them all.

Ghidra is NOT installed from Fedora packages here: the pinned
12.1.2 build lives in `~/.local/share/ghidra_12.1.2_PUBLIC` with a
pinned Temurin JDK 21 (Fedora ships only 25/26), and the setup is
documented in `re-tooling.md`. Historically a third-party COPR
offered ghidra; this setup installs from the direct download
instead. Optional; r2 covers most needs.

## 2. Python tooling

The applier and patch-authoring helpers are Python 3, stdlib
only. No pip packages are needed; the venv sketch that used to
live here (bsdiff4 + keystone-engine) was resolved 2026-09-06 and
neither dependency is adopted:

- The applier applies in-place `(offset, expect, replace)` byte
  edits and chunk replacements. That data needs no bsdiff; whole-
  file bsdiffs would actually break the model (per-fix site
  fingerprints, per-fix toggling, and composability of several
  fixes against the same pristine file all assume offset-keyed
  triples).
- Assembly for patch bytes goes through the system `nasm`
  (`bits 16`), the assembler half of the ndisasm toolchain the
  repo already trusts; `tools/exe-patch --asm` shells out to it
  and the selftest round-trips it against `ndisasm -b 16`.
  pwntools 4.15 cannot assemble this target at all (it rejects
  the i386/16 combination; see `re-tooling.md`). keystone would
  be a pip dependency buying what an installed nasm already
  provides.

Python 3.11+ (tomllib). Nothing else.

The Python gate (what CI runs, and what you should run before
pushing) is:

```sh
ruff check tools ds1-patch ds2-patch
ruff format --check tools ds1-patch ds2-patch
python -m compileall -q tools ds1-patch ds2-patch
```

Ruff is pinned by the root `ruff.toml` to the exact version CI
installs (0.15.20): a different ruff refuses to run rather than
silently disagreeing. If your system ruff is not 0.15.20, run
the gate through `uvx ruff@0.15.20 check ...` instead. Every
Python tool also carries a `--selftest` flag; CI runs all of
them (see `.github/workflows/ci.yml`).

## 3. DOSBox-Staging

`tools/repro/` and `tools/opcode-fuzz/` start the emulator as `dosbox`,
so [DOSBox-Staging](https://www.dosbox-staging.org/) must be on your
`PATH` under that name. On Fedora:

```sh
sudo dnf install dosbox-staging
dosbox --version          # must say "dosbox-staging"
```

The Flatpak (`io.github.dosbox_staging`) is fine for playing, but it does
not provide a `dosbox` command, so the harness cannot use it.

DOSBox-Staging is the modern fork of DOSBox; it has better
sound, better debugging, and is where the community has been
since ~2020. The original DOSBox 0.74-2 that GOG bundles is not enough
for the harness.

## 4. Game files

You provide a legitimate copy of one or both games. GOG
installers are the easiest:

- *Dark Sun: Shattered Lands*: GOG product ID 1432723859.
- *Dark Sun: Wake of the Ravager*: GOG product ID 1432903719.

Place the GOG installer EXEs in `.games/` (gitignored). Then
extract by hand (a wrapper script stays deferred; `innoextract`
is one command per game, and
[`verify-install --repair`](../../tools/verify-install/) already
shells to it for single-file restores):

```sh
innoextract -d .games/ds1 \
    .games/setup_dark_sun_shattered_lands_1.1_cs_*.exe
innoextract -d .games/ds2 \
    .games/setup_dark_sun_2_wake_of_the_ravager_1.1_*.exe
```

`.games/ds1/` and `.games/ds2/` are the paths the Rust corpus
tests read; without them those tests skip.

One install step GOG's own installer does that `innoextract` does
not: the starting saves (`DARKSAVE.GFF`, `CHARSAVE.GFF`,
`BACKSAVE.GFF`) extract into `__support/save/` and must be copied
into the game root, where the executable expects them. Without
that copy the game quits at START GAME (both games), and DS2's
CHARTRAN finds no roster to transfer:

```sh
cp -n .games/ds1/__support/save/* .games/ds1/
cp -n .games/ds2/__support/save/* .games/ds2/
```

(Gap observed and documented in daaki85's
[`darksun-recompiled`](https://github.com/daaki85/darksun-recompiled)
build notes; surfaced in our
[`../reports/daaki85-crossread-2026-11-23.md`](../reports/daaki85-crossread-2026-11-23.md).)

If you also have the GOG installers wrapped in `.rar`
(like the GOG-Games.to redistribution), unpack the rars first
into `.games/`:

```sh
unrar x .games/game-dark.sun.shattered.lands*.rar .games/
unrar x .games/game-dark.sun.wake.of.the.ravager*.rar .games/
```

## 5. Verifying your install

```sh
python3 tools/verify-install/verify-install.py --game ds1 --summary
```

The tool computes SHA256 of every manifested file and matches
against the canonical manifests in
[`../source-hashes`](../source-hashes/). Any mismatch means the
install isn't the canonical GOG 1.10; a darkfix patch may not
apply cleanly. `--repair <installer.exe>` restores damaged
files from the GOG installer (backs up first), `--rollback`
undoes a repair. See the
[tool README](../../tools/verify-install/) for the full surface.

## 6. Editor setup

No special config required. The project follows the
conventions in the repo's `AGENTS.md`:

- Python files: stdlib only, checked and formatted with the ruff
  version that the root `ruff.toml` names (section 2).
- Markdown: 80-char wrap, GFM.
- TOML for manifests.
- No emojis in source.

`emacsclient` and `nvim` both work; this is a small project
that doesn't need an IDE.

## 7. Sanity check (Day 1 task list)

After setup, run:

```sh
ls .games/ds1/DSUN.EXE   # exists, ~611KB
ls .games/ds2/DSUN.EXE   # exists, ~634KB
ls .games/ds2/MUSIC/Track02.ogg  # exists
file .games/ds1/RESOURCE.GFF     # → "data" (binary)
head -c 4 .games/ds1/RESOURCE.GFF  # → "GFFI"
```

If all of the above pass, you're ready to start fixing bugs.

## 8. Running the games for repro

Always start the games through the harness. The engine writes into its
own folder as soon as it boots (it empties `DARKRUN.GFF`), so the harness
lays an overlay over the game folder and every write goes there. Do not
point DOSBox at `.games/` directly.

```sh
python3 tools/repro/repro.py --list               # the fixtures
python3 tools/repro/repro.py ds1-smoke            # boots DS1 for 30 s and checks it
python3 tools/repro/repro.py ds2-smoke
python3 tools/repro/repro.py ds1-smoke --play     # play it yourself
python3 tools/repro/repro.py ds2-smoke --play --session main
```

`--play` keeps your saves in a session outside the repo. The
[harness README](../../tools/repro/README.md) covers sessions, scripted
key presses, video and your own fixtures; the
[capture guide](../cookbook/capture-sessions.md) covers save diffs and
the DOSBox debugger, which needs a build of DOSBox-Staging with the
debugger enabled.

## 9. Common gotchas

- **GOG cloud_saves**: GOG redirects in-DOSBox file writes
  (including saves) to a `cloud_saves/` directory next to the
  game. If a fix looks like it isn't applying, check that
  you're editing the actual game files and not the cloud-save
  shadow tree.
- **Permissions on extracted files**: `innoextract` may emit
  files owned by your user with `0644`: that's fine. Don't
  run with `sudo`.
- **NTFS mount**: permissions on an NTFS partition are advisory. If you
  keep extracted games on one, expect spurious mode/owner weirdness.
