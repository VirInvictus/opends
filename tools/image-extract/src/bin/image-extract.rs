use std::path::PathBuf;

use anyhow::{Context, Result, anyhow};
use clap::Parser;
use gff_edit::{FourCC, Gff};
use image_extract::gif::{assemble_gif, find_ffmpeg, remove_stale_frames};
use image_extract::{
    Bitmap, Frame, Palette, RowOrder, composite_horizontal_strip, is_bitmap_kind, write_png,
};

#[derive(Parser)]
#[command(
    name = "image-extract",
    version,
    about = "Extract Dark Sun bitmap chunks (BMP / PORT / ICON) as PNG."
)]
struct Cli {
    /// Path to a GFF file containing bitmap and palette chunks.
    file: PathBuf,
    /// FOURCC of the bitmap chunk to extract. Defaults to `BMP `.
    /// Accepts 3- or 4-character forms; 3-char inputs are padded
    /// with a trailing space (DOS convention).
    #[arg(long, default_value = "BMP")]
    kind: String,
    /// Resource id of the chunk. Required unless `--all` is set.
    #[arg(long)]
    id: Option<i32>,
    /// Frame number within the chunk (default 0 = first frame).
    /// Ignored when `--frames-all` or `--spritesheet` is set.
    #[arg(long, default_value_t = 0)]
    frame: usize,
    /// Emit every frame instead of just `--frame N`. Single-chunk
    /// mode: writes `<name>-frame-<N>.png` per frame into `-o
    /// <dir>`, which it requires. Conflicts with `--spritesheet`.
    #[arg(
        long = "frames-all",
        requires = "output",
        conflicts_with = "spritesheet"
    )]
    frames_all: bool,
    /// With `--frames-all`: bundle the written frame PNGs into a
    /// single animated GIF (`<kind>-<id>.gif` inside the output
    /// directory) by shelling out to `ffmpeg`. The frame PNGs
    /// stay (delete them if you only want the GIF). Requires
    /// `ffmpeg` on `$PATH`; a missing binary is a clear error,
    /// not a silent skip.
    #[arg(long = "gif", requires = "frames_all")]
    gif: bool,
    /// With `--gif`: target frame rate in frames per second.
    /// Default: 8.
    #[arg(long = "gif-fps", requires = "gif", default_value_t = 8, value_parser = clap::value_parser!(u32).range(1..))]
    gif_fps: u32,
    /// Composite every frame into a single horizontal-strip
    /// PNG and emit `<name>-spritesheet.png`. Single-chunk
    /// mode only (each chunk in `--all` mode gets its own
    /// spritesheet). Conflicts with `--frames-all`.
    #[arg(long, conflicts_with = "frames_all")]
    spritesheet: bool,
    /// Resource id of the palette chunk to apply: that `PAL ` chunk,
    /// or the `CPAL` chunk if no `PAL ` has the id. Defaults to the
    /// lowest-id `PAL ` chunk in the same GFF, or the lowest-id
    /// `CPAL` chunk if no `PAL ` is present.
    #[arg(long)]
    palette: Option<i32>,
    /// FOURCC of the palette chunk (`PAL` or `CPAL`). With
    /// `--palette`, only this kind is used; without it, this kind is
    /// tried before `CPAL`.
    #[arg(long)]
    palette_kind: Option<String>,
    /// Extract every `BMP `, `PORT`, and `ICON` chunk; write
    /// each frame as `<kind>-<id>-<frame>.png` under `<output>`.
    /// With `--spritesheet`, writes one `<kind>-<id>-spritesheet
    /// .png` per chunk instead. Requires `-o <dir>`. Conflicts with
    /// the flags that pick or animate a single chunk.
    #[arg(long, requires = "output", conflicts_with_all = ["id", "frame", "frames_all", "gif"])]
    all: bool,
    /// Output path. Single-frame mode: a file. `--all`,
    /// `--frames-all`, or `--spritesheet --all` modes: a
    /// directory.
    #[arg(short = 'o', long = "output")]
    output: Option<PathBuf>,
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    let gff = Gff::open(&cli.file).with_context(|| format!("opening {}", cli.file.display()))?;

    let palette = load_palette(&gff, cli.palette_kind.as_deref(), cli.palette)?;

    if cli.all {
        let out_dir = cli
            .output
            .as_ref()
            .ok_or_else(|| anyhow!("--all requires -o <dir>"))?;
        std::fs::create_dir_all(out_dir)
            .with_context(|| format!("creating {}", out_dir.display()))?;
        let mut frames_written = 0usize;
        let mut frames_skipped = 0usize;
        let mut sheets_written = 0usize;
        for c in gff.chunks() {
            if !is_bitmap_kind(c.kind.as_bytes()) {
                continue;
            }
            let bytes = gff.read_chunk(c);
            let bmp = match Bitmap::from_bytes(bytes) {
                Ok(b) => b,
                Err(e) => {
                    eprintln!("warn: {} {} header parse failed: {}", c.kind, c.id, e);
                    frames_skipped += 1;
                    continue;
                }
            };
            if cli.spritesheet {
                let (frames, per_chunk_skipped) = decode_all_or_warn(&bmp, c.kind, c.id);
                frames_skipped += per_chunk_skipped;
                if frames.is_empty() {
                    continue;
                }
                let strip = match composite_horizontal_strip(&frames) {
                    Some(s) => s,
                    None => {
                        eprintln!(
                            "warn: {} {} spritesheet composite returned empty",
                            c.kind, c.id
                        );
                        continue;
                    }
                };
                let name = format!("{}-{}-spritesheet.png", c.kind.filename_stem(), c.id);
                let path = out_dir.join(&name);
                if let Err(e) = write_png(&path, &strip, &palette) {
                    eprintln!("warn: {} write failed: {}", path.display(), e);
                    frames_skipped += 1;
                } else {
                    sheets_written += 1;
                    frames_written += frames.len();
                }
                continue;
            }
            for frame_id in 0..bmp.frame_count as usize {
                let order = RowOrder::for_chunk_kind(c.kind.as_bytes());
                match bmp.decode_frame_in(frame_id, order) {
                    Ok(frame) => {
                        let name = format!("{}-{}-{}.png", c.kind.filename_stem(), c.id, frame_id);
                        let path = out_dir.join(&name);
                        if let Err(e) = write_png(&path, &frame, &palette) {
                            eprintln!("warn: {} write failed: {}", path.display(), e);
                            frames_skipped += 1;
                        } else {
                            frames_written += 1;
                        }
                    }
                    Err(e) => {
                        eprintln!(
                            "warn: {} {} frame {} decode failed: {}",
                            c.kind, c.id, frame_id, e
                        );
                        frames_skipped += 1;
                    }
                }
            }
        }
        if cli.spritesheet {
            eprintln!(
                "wrote {sheets_written} spritesheets ({frames_written} frames composited, {frames_skipped} skipped) into {}",
                out_dir.display()
            );
        } else {
            eprintln!(
                "wrote {frames_written} frames ({frames_skipped} skipped) into {}",
                out_dir.display()
            );
        }
        return Ok(());
    }

    let id = cli
        .id
        .ok_or_else(|| anyhow!("--id is required (or pass --all)"))?;
    let kind = FourCC::parse_padded(&cli.kind)?;
    let bytes = gff
        .read(kind, id)
        .ok_or_else(|| anyhow!("no chunk '{}' id={} in {}", kind, id, cli.file.display()))?;
    let bmp = Bitmap::from_bytes(bytes)
        .with_context(|| format!("parsing bitmap header for {} {}", kind, id))?;

    if cli.spritesheet {
        let (frames, skipped) = decode_all_or_warn(&bmp, kind, id);
        if frames.is_empty() {
            return Err(anyhow!(
                "no decodable frames in {} {} ({} skipped)",
                kind,
                id,
                skipped
            ));
        }
        let strip = composite_horizontal_strip(&frames)
            .ok_or_else(|| anyhow!("spritesheet composite returned empty"))?;
        let out = cli.output.unwrap_or_else(|| {
            PathBuf::from(format!("{}-{}-spritesheet.png", kind.filename_stem(), id))
        });
        write_png(&out, &strip, &palette).with_context(|| format!("writing {}", out.display()))?;
        eprintln!(
            "wrote {} ({}x{}, {} frames, {} skipped)",
            out.display(),
            strip.width,
            strip.height,
            frames.len(),
            skipped
        );
        return Ok(());
    }

    if cli.frames_all {
        let out_dir = cli
            .output
            .ok_or_else(|| anyhow!("--frames-all requires -o <dir>"))?;
        if cli.gif && bmp.frame_count > 1 {
            find_ffmpeg()?;
        }
        std::fs::create_dir_all(&out_dir)
            .with_context(|| format!("creating {}", out_dir.display()))?;
        let stem = format!("{}-{}", kind.filename_stem(), id);
        remove_stale_frames(&out_dir, &stem)
            .with_context(|| format!("clearing old frames in {}", out_dir.display()))?;
        let mut written = 0usize;
        let mut skipped = 0usize;
        let order = RowOrder::for_chunk_kind(kind.as_bytes());
        for (frame_id, result) in (0..bmp.frame_count as usize)
            .map(|i| bmp.decode_frame_in(i, order))
            .enumerate()
        {
            match result {
                Ok(frame) => {
                    let name = format!("{stem}-frame-{frame_id}.png");
                    let path = out_dir.join(&name);
                    if let Err(e) = write_png(&path, &frame, &palette) {
                        eprintln!("warn: {} write failed: {}", path.display(), e);
                        skipped += 1;
                    } else {
                        written += 1;
                    }
                }
                Err(e) => {
                    eprintln!(
                        "warn: {} {} frame {} decode failed: {}",
                        kind, id, frame_id, e
                    );
                    skipped += 1;
                }
            }
        }
        eprintln!(
            "wrote {written} frames ({skipped} skipped) into {}",
            out_dir.display()
        );
        if cli.gif {
            if written > 1 {
                let gif = out_dir.join(format!("{stem}.gif"));
                let size = assemble_gif(&out_dir, &stem, &gif, cli.gif_fps)?;
                eprintln!(
                    "wrote animated GIF to {} ({size} bytes, {} fps)",
                    gif.display(),
                    cli.gif_fps
                );
            } else {
                eprintln!("warn: --gif needs at least 2 decodable frames; skipping");
            }
        }
        return Ok(());
    }

    let frame = bmp
        .decode_frame_in(cli.frame, RowOrder::for_chunk_kind(kind.as_bytes()))
        .with_context(|| format!("decoding frame {} of {} {}", cli.frame, kind, id))?;
    let out = cli.output.unwrap_or_else(|| {
        PathBuf::from(format!("{}-{}-{}.png", kind.filename_stem(), id, cli.frame))
    });
    write_png(&out, &frame, &palette).with_context(|| format!("writing {}", out.display()))?;
    eprintln!(
        "wrote {} ({}x{}, {})",
        out.display(),
        frame.width,
        frame.height,
        frame.frame_type
    );
    Ok(())
}

/// Decode every frame with the chunk kind's row order; emit a warn
/// line for any per-frame decode failure and return the
/// successfully-decoded ones plus a skipped count. Used by both
/// `--spritesheet` paths.
fn decode_all_or_warn(bmp: &Bitmap<'_>, kind: FourCC, id: i32) -> (Vec<Frame>, usize) {
    let order = RowOrder::for_chunk_kind(kind.as_bytes());
    let mut frames = Vec::with_capacity(bmp.frame_count as usize);
    let mut skipped = 0usize;
    for (frame_id, result) in (0..bmp.frame_count as usize)
        .map(|i| bmp.decode_frame_in(i, order))
        .enumerate()
    {
        match result {
            Ok(f) => frames.push(f),
            Err(e) => {
                eprintln!(
                    "warn: {} {} frame {} decode failed: {}",
                    kind, id, frame_id, e
                );
                skipped += 1;
            }
        }
    }
    (frames, skipped)
}

fn load_palette(gff: &Gff, kind: Option<&str>, id: Option<i32>) -> Result<Palette> {
    let primary = FourCC::parse_padded(&kind.unwrap_or("PAL").to_ascii_uppercase())?;
    let cpal = FourCC::new(*b"CPAL");
    let candidates: Vec<&gff_edit::ChunkRef> = gff
        .chunks()
        .iter()
        .filter(|c| c.kind == primary || c.kind == cpal)
        .collect();
    if candidates.is_empty() {
        return Err(anyhow!(
            "no palette chunks found in this GFF (looked for '{}' and 'CPAL')",
            primary
        ));
    }
    let chosen = if let Some(want) = id {
        let find = |kind| candidates.iter().find(|c| c.kind == kind && c.id == want);
        find(primary)
            .or_else(|| find(cpal).filter(|_| kind.is_none()))
            .copied()
            .ok_or_else(|| match kind {
                Some(_) => anyhow!("no palette chunk '{primary}' id={want} in this GFF"),
                None => anyhow!("no palette chunk '{primary}' or '{cpal}' id={want} in this GFF"),
            })?
    } else {
        // Prefer 'PAL ' over 'CPAL'; within each kind, pick lowest id.
        let mut sorted = candidates.clone();
        sorted.sort_by_key(|c| (c.kind != primary, c.id));
        sorted[0]
    };
    let bytes = gff.read_chunk(chosen);
    Palette::from_bytes(bytes)
        .with_context(|| format!("parsing palette {} {}", chosen.kind, chosen.id))
}
