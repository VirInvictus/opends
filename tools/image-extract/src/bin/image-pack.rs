use std::fs::File;
use std::io::{BufReader, Write};
use std::path::{Path, PathBuf};

use anyhow::{Context, Result, anyhow};
use clap::Parser;
use gff_edit::FourCC;
use image_extract::{
    Frame, FrameType, MAX_RLE_HEIGHT, MAX_RLE_WIDTH, RowOrder, encode_bitmap_rle_in, is_bitmap_kind,
};

/// Encode palette-indexed PNGs as a Dark Sun bitmap chunk
/// (`BMP `, `PORT`, `ICON`, `BMAP`, `OMAP`, or `TILE` shape; the
/// chunk-type FOURCC isn't part of the byte payload, so a single
/// encoder serves all six). Pipe the output into
/// `gff-cat replace <gff> <kind> <id> -` to slot the new bitmap
/// into a real game file.
///
/// The `--kind` you pass here must match the `<kind>` you pass to
/// `gff-cat replace`: the engine reads DS1-RLE row numbers top-down
/// for UI chunk classes (`BMP `/`PORT`/`ICON`) and bottom-up for
/// world chunk classes (`TILE`/`OMAP`/`BMAP`), so the kind picks
/// the stored row order.
///
/// v0.4.0 emits DS1 RLE for every frame. The game engine reads
/// PLNR and PLAN too, so RLE output is universally compatible.
#[derive(Parser)]
#[command(
    name = "image-pack",
    version,
    about = "Pack palette-indexed PNGs as a Dark Sun bitmap chunk."
)]
struct Cli {
    /// Input PNG path. Must be palette-indexed (PNG ColorType
    /// `Indexed`, bit depth 8). For multi-frame mode, pass a
    /// directory via `--frames-dir` instead and omit this.
    input: Option<PathBuf>,
    /// Pack every `*.png` file in this directory as a frame, in
    /// filename order with numbers compared as numbers (`frame-2`
    /// before `frame-10`). Useful for the round-trip with
    /// `image-extract --frames-all`.
    #[arg(long = "frames-dir", conflicts_with = "input")]
    frames_dir: Option<PathBuf>,
    /// Output path. `-` (the default) writes to stdout so the
    /// result can be piped directly into `gff-cat replace`.
    #[arg(short = 'o', long = "output", default_value = "-")]
    output: PathBuf,
    /// Bitmap chunk kind the output is destined for (`BMP `,
    /// `PORT`, `ICON`, `BMAP`, `OMAP`, `TILE`; 3- or 4-character
    /// forms, any case). Defaults to `BMP `. Must match the `<kind>` passed
    /// to `gff-cat replace`: UI chunk classes store rows top-down,
    /// world chunk classes bottom-up.
    #[arg(short = 'k', long = "kind", default_value = "BMP")]
    kind: String,
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    // Checked, because an unknown kind would silently mean bottom-up.
    let kind = FourCC::parse_padded(&cli.kind.to_ascii_uppercase())?;
    if !is_bitmap_kind(kind.as_bytes()) {
        return Err(anyhow!(
            "--kind {:?} is not a bitmap kind (BMP, PORT, ICON, BMAP, OMAP or TILE)",
            cli.kind
        ));
    }
    let frames = if let Some(ref dir) = cli.frames_dir {
        read_frames_dir(dir)?
    } else if let Some(ref input) = cli.input {
        vec![read_png_indexed(input)?]
    } else {
        return Err(anyhow!(
            "either an input PNG path or --frames-dir <dir> is required"
        ));
    };

    let row_order = RowOrder::for_chunk_kind(kind.as_bytes());
    let chunk = encode_bitmap_rle_in(&frames, row_order)
        .with_context(|| format!("encoding {} frame(s) as DS1 RLE", frames.len()))?;

    write_output(&cli.output, &chunk)?;
    eprintln!(
        "packed {} frame(s) into {} bytes (kind {}, {} rows)",
        frames.len(),
        chunk.len(),
        kind.filename_stem(),
        match row_order {
            RowOrder::TopDown => "top-down",
            RowOrder::BottomUp => "bottom-up",
        },
    );
    Ok(())
}

/// Decode a palette-indexed PNG (ColorType::Indexed, 8-bit depth)
/// into a `Frame` whose `indices` are the raw palette bytes. The
/// PNG's embedded palette is ignored; the modder's responsibility
/// is to use a PNG whose indices match the chunk's intended PAL /
/// CPAL chunk in the GFF.
fn read_png_indexed(path: &Path) -> Result<Frame> {
    let file =
        BufReader::new(File::open(path).with_context(|| format!("opening {}", path.display()))?);
    let decoder = png::Decoder::new(file);
    let mut reader = decoder
        .read_info()
        .with_context(|| format!("reading PNG header of {}", path.display()))?;
    let info = reader.info();
    if info.color_type != png::ColorType::Indexed {
        return Err(anyhow!(
            "{}: expected palette-indexed PNG (ColorType::Indexed); got {:?}. \
             Convert with e.g. `convert input.png -dither None -map palette.png \
             PNG8:indexed.png`.",
            path.display(),
            info.color_type,
        ));
    }
    if info.bit_depth != png::BitDepth::Eight {
        return Err(anyhow!(
            "{}: expected 8-bit indexed PNG; got {:?}",
            path.display(),
            info.bit_depth,
        ));
    }
    // Before the pixels are read: the header alone can ask for 4 GiB.
    let side = |n: u32, max: u16| u16::try_from(n).ok().filter(|n| (1..=max).contains(n));
    let (Some(width), Some(height)) = (
        side(info.width, MAX_RLE_WIDTH),
        side(info.height, MAX_RLE_HEIGHT),
    ) else {
        return Err(anyhow!(
            "{}: {}x{} pixels; a frame can be at most {MAX_RLE_WIDTH}x{MAX_RLE_HEIGHT}",
            path.display(),
            info.width,
            info.height
        ));
    };

    // png 0.18: output_buffer_size is Option (None only when the output
    // format is still ambiguous); an already-validated indexed 8-bit PNG
    // always has a known size.
    let mut buf = vec![
        0u8;
        reader.output_buffer_size().with_context(|| format!(
            "sizing output buffer for {}",
            path.display()
        ))?
    ];
    let out_info = reader
        .next_frame(&mut buf)
        .with_context(|| format!("reading PNG pixels of {}", path.display()))?;
    buf.truncate(out_info.buffer_size());

    let expected = width as usize * height as usize;
    if buf.len() != expected {
        return Err(anyhow!(
            "{}: PNG pixel buffer is {} bytes, expected {} ({}x{})",
            path.display(),
            buf.len(),
            expected,
            width,
            height,
        ));
    }
    Ok(Frame {
        width,
        height,
        frame_type: FrameType::Ds1Rle,
        indices: buf,
    })
}

/// Walk `dir`, collect every `*.png` file in natural order, and
/// decode each as one frame. Empty directory is an error (an empty
/// frame list would otherwise hit a downstream rejection with a
/// less obvious message).
fn read_frames_dir(dir: &Path) -> Result<Vec<Frame>> {
    if !dir.is_dir() {
        return Err(anyhow!("--frames-dir {} is not a directory", dir.display()));
    }
    let mut png_paths: Vec<PathBuf> = std::fs::read_dir(dir)
        .with_context(|| format!("reading {}", dir.display()))?
        .filter_map(|entry| entry.ok())
        .map(|entry| entry.path())
        .filter(|p| {
            p.extension()
                .and_then(|e| e.to_str())
                .map(|e| e.eq_ignore_ascii_case("png"))
                .unwrap_or(false)
        })
        .collect();
    png_paths.sort_by_cached_key(|p| (natural_key(p), p.clone()));
    if png_paths.is_empty() {
        return Err(anyhow!("no .png files in {}", dir.display()));
    }
    let mut frames = Vec::with_capacity(png_paths.len());
    for p in &png_paths {
        frames.push(read_png_indexed(p)?);
    }
    Ok(frames)
}

/// Sort key that compares the numbers in a file name by value:
/// `(text, digit count, digits)` runs, without leading zeros.
fn natural_key(path: &Path) -> Vec<(String, usize, String)> {
    let stem = path.file_stem().unwrap_or_default().to_string_lossy();
    let mut rest = stem.as_ref();
    let mut key = Vec::new();
    while !rest.is_empty() {
        let digits_at = rest.find(|c: char| c.is_ascii_digit());
        let (text, tail) = rest.split_at(digits_at.unwrap_or(rest.len()));
        let end = tail.find(|c: char| !c.is_ascii_digit());
        let (digits, tail) = tail.split_at(end.unwrap_or(tail.len()));
        let digits = digits.trim_start_matches('0');
        key.push((text.to_string(), digits.len(), digits.to_string()));
        rest = tail;
    }
    key
}

fn write_output(path: &Path, bytes: &[u8]) -> Result<()> {
    if path.as_os_str() == "-" {
        std::io::stdout()
            .write_all(bytes)
            .context("writing chunk to stdout")?;
    } else {
        std::fs::write(path, bytes).with_context(|| format!("writing {}", path.display()))?;
    }
    Ok(())
}
