# region-render

Render a Dark Sun region GFF's full visual stack: background
tiles, walls, and entity sprites: to a single palette-indexed
PNG, optionally animated and bundled as a GIF. See what an
in-game region actually looks like without firing up the engine.

- **Language**: Rust (edition 2024).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

Depends on `gff-edit` for GFF I/O, `image-extract` for the
`Palette` + `Bitmap` decoders, and `gpl-disasm` to read triggers
from the scripts. PNG output uses the `png` crate.

## What it renders

- **Tiles** (`RMAP`/`MAP ` + `TILE`): the background terrain.
- **Walls** (`GMAP` lower 5 bits + `WALL` chunks): the
  occluding wall sprites, composited per row. `--walls-from <gff>`
  picks the source file, `--no-walls` skips the layer.
- **Entities** (`ETAB` + `OJFF`/`BMP `): the region's placed
  objects and monsters at their coordinates. `--entities-from <gff>`
  picks the source file, `--no-entities` skips the layer.
- **Animation** (`--animate-entities`, `--frame-count N`):
  renders the entity layer as a frame sequence; `--gif` bundles
  it into a single animated GIF via `ffmpeg` (default 8 fps,
  `--gif-fps N` overrides). Frames stay in a sibling
  `<stem>-frames/` directory for editing reuse; the next run
  replaces its numbered frames, so edit copies.
- **Animated palette** (`--animate-palette`): the engine's VGA
  colour cycling, decoded from `DSUN.EXE` (see
  `docs/reference/dsun-exe-re.md` 4.5.5-4.5.6). One rendered frame is one
  pump pass; every active cycle record's counter ticks down and
  at zero its colour range rotates toward higher indices by one
  step (the range's last colour wraps to its first slot).
  Composes with `--animate-entities`; `--gif` still bundles.

## Usage

```sh
# Render a DS2 region (palette comes from the inline `PAL ` chunk):
region-render .games/ds2/RGN001.GFF -o rgn001.png

# Render a DS1 region (palette comes from the sibling GPLDATA.GFF):
region-render .games/ds1/RGN02.GFF -o rgn02.png

# Pick a different palette explicitly:
region-render .games/ds1/RGN02.GFF -o rgn02.png \
    --palette .games/ds1/RESOURCE.GFF:CPAL:200

# Load a raw 768-byte palette file:
region-render .games/ds1/RGN02.GFF -o rgn02.png \
    --palette-file scratch/custom.pal

# Animate the DS1 colour cycle (four boot-time ranges) as a GIF:
region-render .games/ds1/RGN02.GFF -o rgn02.gif --animate-palette --gif

# Animate entities AND the palette together:
region-render .games/ds1/RGN02.GFF -o rgn02.gif \
    --animate-entities --animate-palette --gif
```

The files next to the region GFF (`GPLDATA.GFF` for walls and DS1
palettes, `SEGOBJEX.GFF` or `OBJEX.GFF` for entities, `RESOURCE.GFF`) are
found in any filename case. If two names differ only by case, the tool
stops and names both.

The CLI prints a summary on stderr: rendered dimensions, source
map chunk kind (`RMAP` or `MAP `), how many `RMAP` bytes
referenced a missing `TILE` id, and how many `TILE` chunks failed
to decode. In `--animate-palette` mode it also prints the armed
cycle records (slot, colour range, delay) and the full-rotation
period in frame ticks.

## Palette source rules

| Precedence | Source                                              |
|------------|-----------------------------------------------------|
| 1          | One of `--palette-preset <name>` (curated DS1 lookups), `--palette-file <path>` (raw 768 bytes) or `--palette <gff>:<KIND>:<id>` |
| 2          | Inline `PAL ` (lowest id) in the region GFF         |
| 3          | Inline `CPAL` (lowest id) in the region GFF         |
| 4          | DS1: `PAL ` with the region's number in the sibling `GPLDATA.GFF` |
| 5          | Sibling `RESOURCE.GFF:CPAL:200`, then `PAL :1000`   |
| 6          | Error with a discoverability hint                   |

The three options cannot be combined.

DS2 region GFFs ship an inline `PAL ` (typically id `1`). DS1 region
GFFs ship none: the game loads the `PAL ` chunk of `GPLDATA.GFF` whose
id is the region number (`docs/reference/dsun-exe-re.md` §3.3), and so
does this tool since 0.11.0. The rule is read from `DSUN.EXE`, and
Arkana's DOSBox-X captures match it for regions 2 and 0x2A. We have not
compared it with the running game ourselves.

For the look of older versions, pass `--palette-preset ds1-rust`.

## Animated palette: what is game-accurate

The cycle mechanism (16 record slots, flag-gated, delay counters,
rotate-toward-higher-indices) is byte-decoded from both engines.
The **registration set** is decoded for DS1 only: exactly four
boot-time `StartCycle` calls arming colours 1-5, 6-10, 11-15 and
240-248, all at delay 2, with no per-region configuration. DS2
ships identical `StartCycle`/`StopCycle` bodies but its init site
is not yet decoded, so `--animate-palette` on a DS2 region
applies the DS1 ranges as an approximation. One frame = one pump
pass; the wall-clock rate of the in-game pump is not pinned, so
use `--gif-fps` to taste.

## Empirical results

GOG 1.10 corpus (53 region GFFs total):

| Game | Regions | Default palette source             | Notes                                            |
|------|--------:|------------------------------------|--------------------------------------------------|
| DS1  | 33      | `GPLDATA.GFF:PAL :<region>`        | `RGNFF` has none and falls back to `CPAL:200`.   |
| DS2  | 20      | Inline `PAL ` (id `1`)             | Renders cleanly with recognisable terrain.       |

The corpus smoke test ran `RegionMap::from_gff` + `render_indexed`
on every region: 0 missing-tile bytes across the full corpus
(every `RMAP` / `MAP ` byte resolved to a present `TILE` chunk),
18 soft `TILE` decode failures across 18 DS2 regions (sentinel
`TILE` id `0` of 15 bytes; not referenced by `MAP `, so harmless).

## Where entities stand

The game places a region's objects with each object's own height (the
`OJFF` record) and switches to the height in the placement (`ETAB`) once
an object animates or moves. A still render shows the region as it
loads. In an animated render, objects with several frames use the
placement's height from the second frame on.

The two heights differ for 25 of DS1's placements, in regions 8, 14, 42
and 45, and for none of DS2's
([region formats §3](../../docs/reference/region-formats.md)). This is
read from the program and not compared with the running game.

## Library

```rust
use gff_edit::Gff;
use region_render::{RegionMap, inline_palette};

let gff = Gff::open("RGN001.GFF")?;
let palette = inline_palette(&gff)?
    .expect("DS2 regions ship an inline PAL chunk");
let region = RegionMap::from_gff(&gff, palette)?;
region.write_png(std::path::Path::new("rgn001.png"))?;
```

`RegionMap::render_indexed()` returns a `Vec<u8>` of length
`2048 * 1568` (palette indices) if you want to composite further
before encoding.

## Build

Workspace member of the OpenDS toolkit:

```sh
cargo build --release -p region-render
```

Run `cargo test --release -p region-render` for unit tests, command-line
tests on made-up regions, and the corpus smoke test (the last no-ops if
`.games/` is absent).

## Credits

`RegionTool.java` from `JohnGlassmyer/dsun_music` (MIT) is the
authoritative reference for region geometry and chunk roles;
constants (`128`, `98`, `16`) come straight from there. See
[`../../CREDITS.md`](../../CREDITS.md) for per-feature attribution.


## `--annotate`

Draws an index marker (ETAB order number, tiny embedded digit
font, white with a black outline, next to a 2x2 white anchor) at every entity's anchor pixel on the
single-frame PNG. The marker references the ETAB order that
listing tools use; entity *names* stay out until the OBJEX name
chain is decoded (no NAME chunks exist in SEGOBJEX; the engine's
name tables are undecoded). Composes with the single-frame PNG
path only; it conflicts with `--gif`, `--animate-*` and
`--no-entities`.

## `--overlay-gmap` and `--overlay-triggers`

Show where the party can walk and which script a step sets off,
without starting the game:

```sh
region-render .games/ds1/RGN02.GFF -o rgn02.png \
    --overlay-gmap --overlay-triggers .games/ds1/GPLDATA.GFF
```

- `--overlay-gmap` shades cells by their `GMAP` flags: blue where
  movement is blocked (0x40), green where line of sight is (0x80), red
  where something stands (0x20). Colours mix: a cell that blocks both is
  cyan.
- `--overlay-triggers <GPLDATA.GFF>` outlines move triggers in green
  and door triggers in orange. The label is the script that runs, as
  `chunk@offset` with the offset in hex. The same list goes to stderr,
  with the script that registers each trigger.

The triggers are those registered by the region's own `MAS ` script and
the `GPL ` scripts it calls. Conditions around them are not evaluated,
so a trigger that is only set later in the story is drawn too. Triggers
whose position is computed at run time are listed as skipped.

Both work with `--annotate`, not with `--gif` or `--animate-*`. Without
these flags the output is the same indexed PNG as before.
