# image-extract

Extract and pack Dark Sun bitmap chunks (`BMP `, `PORT`, `ICON`,
`BMAP`, `OMAP`, `TILE`). The `image-extract` binary decodes any
frame of any bitmap chunk to a palette-indexed PNG; the
`image-pack` binary is the inverse encoder, turning an edited
PNG back into a DS1 RLE chunk you can replace into a real game
file. Together they are the sprite-modding loop.

- **Language**: Rust (edition 2024).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

Depends on `gff-edit` for GFF I/O and `png` for PNG decoding /
encoding.

## Packing (`image-pack`)

The companion binary reads a palette-indexed 8-bit PNG and
writes a DS1 RLE-encoded bitmap chunk. The chunk
format is universal across `BMP `, `PORT`, `ICON`, `BMAP`,
`OMAP`, `TILE`; the engine reads PLNR and PLAN too, so DS1 RLE
output works for any of them. Dimensions above the format's
own limits are refused with a named error before the pixels are
read, not silently corrupted: DS1 RLE row numbers are a u8 with 0xFF reserved as
the frame terminator (so height <= 255) and span columns are
9-bit (so width <= 512); the decoder likewise rejects PLNR
frames whose `bits_per_symbol` is outside 1..=8.

```sh
# Extract a sprite for editing.
image-extract RESOURCE.GFF --kind ICON --id 2000 --frame 0 \
    -o sprite.png

# Open sprite.png in your editor of choice. Save as palette-
# indexed 8-bit PNG using the *same palette* as the chunk's
# PAL / CPAL source. For example, with ImageMagick:
#   convert sprite.png -dither None -map original-palette.png \
#       PNG8:sprite-edited.png

# Pack the edited PNG and pipe straight into gff-cat replace.
# --kind must match the replace kind (it picks the DS1-RLE row
# order: top-down for BMP/PORT/ICON, bottom-up for TILE/OMAP/BMAP).
image-pack --kind ICON sprite-edited.png \
    | gff-cat replace RESOURCE.GFF ICON 2000 - -o patched.gff
```

`--frames-dir <dir>` packs every `*.png` as a multi-frame chunk,
in filename order with numbers compared as numbers (`frame-2`
before `frame-10`). Round-trips `image-extract --frames-all`
output.

The encoder cap test: 883 / 883 DS1 RLE frames across the
DS1 + DS2 corpus pack → re-parse → decode pixel-identical to
the original. PLNR (855) and PLAN (237) frames are skipped at
the encoder; v0.4.0 doesn't ship encoders for those formats
(and doesn't need to: the engine reads all three).

### Library API

```rust
use image_extract::{encode_bitmap_rle, Frame, FrameType};

let frame = Frame {
    width: 32,
    height: 32,
    frame_type: FrameType::Ds1Rle,
    indices: my_palette_indices, // 32 * 32 bytes
};
let chunk_bytes: Vec<u8> = encode_bitmap_rle(&[frame])?;
```

### Caveats

- **Palette responsibility is the modder's.** The chunk
  doesn't store palette information; it stores indices into a
  separate `PAL ` / `CPAL` chunk. An edited PNG with the wrong
  palette will render in-game with wrong colours even when the
  indices are correct. Use ImageMagick's `-map` or your
  editor's "remap to palette X" to align before packing.
- **Composited spritesheets are rejected**. A frame with
  `frame_type == FrameType::Unknown(b"STRP")` is the
  v0.3.0 `composite_horizontal_strip` output; that's a
  rendered artefact, not a real game frame, and packing it
  would silently corrupt animation timing. Slice the
  spritesheet back into per-frame PNGs first, then use
  `--frames-dir`.
- **Index 0 is the transparency index.** The engine leaves
  pixels no span covers transparent, and index 0 inside a span
  is an ordinary solid colour, so `image-pack` keeps index-0
  runs uncovered: a PNG whose transparent areas are index 0
  packs back with its transparency intact (v0.5.3). Any other
  palette index is always span-covered.
- **`--kind` must match the insert.** Pass the same kind to
  `image-pack --kind` and `gff-cat replace`: UI chunk classes
  (`BMP `/`PORT`/`ICON`) store DS1-RLE rows top-down and world
  chunk classes (`TILE`/`OMAP`/`BMAP`) bottom-up, so the kind
  picks the row order (see the v0.5.2 patchnotes entry). Any case
  works; a kind that holds no bitmap is refused.

## Limitations

- **Frames are limited to 16,777,216 pixels** (4096x4096). The games'
  largest are 320x200; a larger one means a damaged file.

- **Wide rows split into multiple spans.** Rows are split on
  code boundaries before a span would exceed either of the two
  one-byte span-header limits, 255 encoded payload bytes or 255
  decoded pixels; each span header carries its decoded pixel
  count, which the engine's clipping loop reads. The engine's
  decoder reads the multi-span rows transparently. Mentioned
  only for completeness; not something a modder ever sees.

## Empirical results

Running against the GOG 1.10 release:

| Source | bitmap chunks | total frames | decoded |
|--------|--------------:|-------------:|--------:|
| DS1 GPLDATA.GFF | 112 PORT chunks | 112 | 112 (100%) |
| DS1+DS2 combined corpus | 1,334 | 1,976 | 1,975 (99.95%) |

By format: 883 DS1 RLE, 855 PLNR and 237 PLAN frames. The one that does
not decode is damaged in the shipped file: DS1 `RESOURCE.GFF` ICON 2041,
frame 2, whose offset lies outside the chunk.

## Usage

```sh
# Extract one frame:
image-extract <file> --kind PORT --id 1 -o port-1.png

# Extract a specific frame from a multi-frame chunk:
image-extract <file> --kind BMP --id 200 --frame 3 -o frame-3.png

# Pick a specific palette:
image-extract <file> --kind PORT --id 1 \
    --palette 200 --palette-kind PAL -o port-1.png

# Bulk extract every bitmap chunk under a directory:
image-extract <file> --all -o out-dir/

# Animate a multi-frame chunk: frame PNGs plus an animated GIF
# (via ffmpeg; --gif-fps sets the frame rate, default 8):
image-extract RESOURCE.GFF --kind ICON --id 100 \
    --frames-all --gif -o out-dir/

# Put every frame side by side in one PNG strip:
image-extract RESOURCE.GFF --kind ICON --id 100 \
    --spritesheet -o strip.png
```

CLI defaults:

- `--kind BMP` (FOURCC in any case; pads `BMP` → `"BMP "`).
- `--palette <id>` takes the `PAL ` chunk with that id, or the
  `CPAL` chunk if there is no such `PAL `; with `--palette-kind`
  (also pads) it takes only that kind. If `--palette` isn't given,
  picks the lowest-id `PAL ` chunk in the same GFF, falling back
  to the lowest-id `CPAL` chunk.
- `--frame 0` (the first frame).

Single-frame mode: `-o` is a file path (defaults to
`<KIND>-<ID>-<FRAME>.png` in the cwd if omitted).

`--all` mode: `-o` is a directory; each frame writes as
`<KIND>-<ID>-<FRAME>.png` under it. A frame that cannot be decoded
is logged to stderr and the run continues; a file that cannot be
written ends it with an error. It cannot be combined with
`--id`, `--frame`, `--frames-all` or `--gif`.

`--frames-all --gif`: after writing the frame PNGs, bundles
them into `<KIND>-<ID>.gif` inside the output directory by
shelling out to `ffmpeg` (two-pass palettegen/paletteuse,
`dither=none`: the same pipeline `region-render --gif` uses, so
pixel-art colours stay exact). `--gif-fps` sets the frame rate
(default 8, at least 1). The frame PNGs are kept; delete them if
you only want the GIF. Before writing, `--frames-all` deletes that
chunk's `<KIND>-<ID>-frame-<N>.png` files from an earlier run, so
keep edited frames somewhere else. If no frame can be decoded, that is
an error and the old files stay. An old GIF is replaced only once the
new one is complete. A missing `ffmpeg` is an error
before anything is written. Needs at least 2 decodable frames; frames
that cannot be decoded are left out of the GIF. APNG output stays
deferred; ffmpeg's `-f apng` muxer is the obvious route if it is
ever wanted.

## Library

```rust
use image_extract::{Bitmap, Palette, write_png};

let chunk = gff.read(FourCC(*b"PORT"), 1).unwrap();
let pal_bytes = gff.read(FourCC(*b"PAL "), 200).unwrap();
let palette = Palette::from_bytes(pal_bytes)?;
let bmp = Bitmap::from_bytes(chunk)?;
let frame = bmp.decode_frame(0)?;
write_png("port-1.png".as_ref(), &frame, &palette)?;
```

## Build

```sh
cd /path/to/opends
cargo build -p image-extract --release
./target/release/image-extract .games/ds1/GPLDATA.GFF \
    --kind PORT --id 1 -o /tmp/port-1.png
```
