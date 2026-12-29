use std::path::{Path, PathBuf};
use std::rc::Rc;

use anyhow::{Context, Result, anyhow};
use clap::Parser;
use gff_edit::{FourCC, Gff};
use image_extract::gif::{assemble_gif, find_ffmpeg, remove_stale_frames};
use image_extract::{PALETTE_CHUNK_LEN, Palette};
use region_render::{PaletteCycle, RegionMap, ds1_region_palette, inline_palette, overlay};

#[derive(Parser)]
#[command(
    name = "region-render",
    version,
    about = "Render a Dark Sun region GFF's background-tile layer as a PNG."
)]
struct Cli {
    /// Path to a region GFF (e.g. `RGN02.GFF` for DS1 or
    /// `RGN001.GFF` for DS2).
    file: PathBuf,
    /// Output PNG path.
    #[arg(short = 'o', long = "output", required = true)]
    output: PathBuf,
    /// Explicit palette source from a GFF, formatted as
    /// `<path>:<KIND>:<id>` (e.g. `RESOURCE.GFF:PAL:1000`). KIND
    /// is 3 or 4 chars; 3-char forms are padded with trailing space.
    /// Takes precedence over inline-palette discovery. At most one of
    /// `--palette`, `--palette-preset` and `--palette-file` may be
    /// given.
    #[arg(long = "palette", group = "palette_source")]
    palette: Option<String>,
    /// Curated DS1 palette presets. Equivalent to `--palette
    /// <RESOURCE.GFF>:<kind>:<id>` with the matching values.
    /// Available: `ds1-pink` (PAL:1000, the v0.1.0 default,
    /// renders off-camera void as pink), `ds1-rust` (CPAL:200,
    /// uniformly rusty-red Athasian look), `ds1-deep-red`
    /// (CPAL:300, darker variant). Resolves a sibling
    /// RESOURCE.GFF.
    #[arg(long = "palette-preset", group = "palette_source", value_parser = ["ds1-pink", "ds1-rust", "ds1-deep-red"])]
    palette_preset: Option<String>,
    /// Explicit palette from a raw 768-byte PAL/CPAL file.
    #[arg(long = "palette-file", group = "palette_source")]
    palette_file: Option<PathBuf>,
    /// GFF to read `WALL` chunks from for the wall layer. DS1
    /// stores walls in `GPLDATA.GFF` (664 chunks). DS2 has no
    /// known WALL chunks in the GOG 1.10 corpus. Default:
    /// auto-detect sibling `GPLDATA.GFF` next to the region GFF.
    /// Pass `--no-walls` to disable the wall pass entirely.
    #[arg(long = "walls-from")]
    walls_from: Option<PathBuf>,
    /// Skip the wall layer. Useful for diffing against v0.1.0
    /// output or for regions where walls aren't desired.
    #[arg(long = "no-walls", conflicts_with = "walls_from")]
    no_walls: bool,
    /// GFF to read `OJFF` + `BMP ` chunks from for the entity
    /// layer. DS1 stores entities in `SEGOBJEX.GFF` (2,775 OJFF +
    /// 2,419 BMP). DS2 stores them in `OBJEX.GFF` (4,479 OJFF +
    /// 3,727 BMP). Default: auto-detect sibling `SEGOBJEX.GFF`
    /// or `OBJEX.GFF` next to the region GFF. Pass
    /// `--no-entities` to disable the entity pass.
    #[arg(long = "entities-from")]
    entities_from: Option<PathBuf>,
    /// Skip the entity layer.
    #[arg(long = "no-entities", conflicts_with = "entities_from")]
    no_entities: bool,
    /// Draw an index marker at every entity's anchor pixel
    /// (requires the entity layer). Labels are the ETAB order
    /// number in a tiny embedded digit font (black outline, white
    /// fill); entity names are not yet statically resolvable (the
    /// OBJEX name chain is undecoded), so labels reference the
    /// ETAB order. Composes with the single-frame PNG path only
    /// (conflicts with --gif / --animate-*).
    #[arg(long = "annotate", conflicts_with_all = &["gif", "animate_entities", "animate_palette", "no_entities"])]
    annotate: bool,
    /// Shade the cells with GMAP flags: blue where movement is
    /// blocked, green where sight is, red where something stands,
    /// mixed for several flags. Writes an RGB PNG.
    #[arg(long = "overlay-gmap", conflicts_with_all = &["gif", "animate_entities", "animate_palette"])]
    overlay_gmap: bool,
    /// Outline the move triggers (green) and door triggers (orange)
    /// that the region's script in this GPLDATA.GFF and the scripts
    /// it calls register, labelled with the handler as
    /// `chunk@offset` (offset in hex), and list them on stderr.
    /// Conditions are not evaluated. Writes an RGB PNG.
    #[arg(long = "overlay-triggers", value_name = "GPLDATA.GFF", conflicts_with_all = &["gif", "animate_entities", "animate_palette"])]
    overlay_triggers: Option<PathBuf>,
    /// Animate the entity layer: decode every frame of each
    /// ETAB-referenced BMP and emit a numbered PNG sequence
    /// stepping through the cycles. `-o` becomes a directory;
    /// each frame writes as `<output>/<input_stem>-frame-<N>.png`,
    /// named after the region GFF. Single-frame rendering (the
    /// default) is unchanged.
    #[arg(long = "animate-entities", conflicts_with = "no_entities")]
    animate_entities: bool,
    /// Animate the VGA colour-cycle palette: emit the frame
    /// sequence with the palette rotated per the decoded engine
    /// cycle mechanism (docs/reference/dsun-exe-re.md 4.5.5-4.5.6: DS1
    /// arms four boot-time ranges, colours 1-5 / 6-10 / 11-15 /
    /// 240-248, delay 2). One rendered frame is one pump pass,
    /// so a delay-2 range rotates every 2 frames; `--gif-fps`
    /// controls playback speed. The decoded registration set is
    /// DS1's (DS2's init site is not yet decoded), so on a DS2
    /// region this approximates with the DS1 ranges. Composes
    /// with `--animate-entities`; implies the frame-sequence
    /// output path like `--animate-entities` does.
    #[arg(long = "animate-palette")]
    animate_palette: bool,
    /// Number of frames to render in an animated mode. Default:
    /// with `--animate-entities`, the max frame_count across all
    /// entity sprites; with `--animate-palette`, the slowest
    /// range's full-rotation period; with both, the larger.
    #[arg(long = "frame-count")]
    frame_count: Option<usize>,
    /// With an animated mode: bundle the PNG sequence into a
    /// single animated GIF via `ffmpeg`. The output path passed
    /// to `-o` becomes the GIF file (the per-frame PNGs land in
    /// a sibling `<output>-frames/` directory you can keep or
    /// delete). Requires `ffmpeg` on `$PATH`.
    #[arg(long = "gif")]
    gif: bool,
    /// With --gif: target frame rate in frames per second.
    /// Default: 8 (slow enough to read; fast enough that wallpaper
    /// flicker tiles look animated).
    #[arg(long = "gif-fps", requires = "gif", default_value_t = 8, value_parser = clap::value_parser!(u32).range(1..))]
    gif_fps: u32,
}

fn main() -> Result<()> {
    let cli = Cli::parse();
    let mut files = GffFiles::default();
    let gff = files.open(&cli.file, "")?;
    let palette = resolve_palette(
        &mut files,
        &gff,
        cli.file.as_path(),
        cli.palette.as_deref(),
        cli.palette_file.as_deref(),
        cli.palette_preset.as_deref(),
    )?;

    let mut region = RegionMap::from_gff(&gff, palette)
        .with_context(|| format!("building RegionMap from {}", cli.file.display()))?;
    if !cli.no_walls
        && let Some(walls_path) =
            resolve_walls_gff_path(cli.walls_from.as_deref(), cli.file.as_path())?
    {
        let walls_gff = files.open(&walls_path, "walls source ")?;
        region
            .with_walls_from(&walls_gff)
            .with_context(|| format!("indexing WALL chunks from {}", walls_path.display()))?;
    }
    if !cli.no_entities
        && let Some(entities_path) =
            resolve_entities_gff_path(cli.entities_from.as_deref(), cli.file.as_path())?
    {
        let entities_gff = files.open(&entities_path, "entities source ")?;
        if cli.animate_entities {
            region
                .with_animated_entities_from(&entities_gff)
                .with_context(|| {
                    format!(
                        "indexing OJFF/BMP (animated) from {}",
                        entities_path.display()
                    )
                })?;
        } else {
            region
                .with_entities_from(&entities_gff)
                .with_context(|| format!("indexing OJFF/BMP from {}", entities_path.display()))?;
        }
    }

    if cli.frame_count.is_some() && !(cli.animate_entities || cli.animate_palette) {
        return Err(anyhow!(
            "--frame-count requires --animate-entities or --animate-palette"
        ));
    }
    if cli.gif && !(cli.animate_entities || cli.animate_palette) {
        return Err(anyhow!(
            "--gif requires --animate-entities or --animate-palette"
        ));
    }

    if cli.animate_entities || cli.animate_palette {
        let mut cycle = cli.animate_palette.then(PaletteCycle::ds1_boot_defaults);
        let palette_period = cycle.as_ref().map_or(1, |c| c.period());
        let n_frames = cli.frame_count.unwrap_or_else(|| {
            if cli.animate_entities {
                region.max_entity_frame_count().max(palette_period)
            } else {
                palette_period
            }
        });
        if n_frames == 0 {
            return Err(anyhow!("--frame-count must be at least 1"));
        }
        if cli.gif {
            find_ffmpeg()?;
        }
        // Working palette for the frame sequence: frame 0 is the
        // unrotated (boot) palette; each palette-cycled frame is
        // one pump pass later.
        let mut palette = region.palette.clone();
        // GIF mode: output path is the .gif file; PNG frames
        // land in a sibling `<gif-path>-frames/` directory so
        // the user can keep or delete them. Non-GIF mode keeps
        // the v0.6.0 behaviour where -o is the PNG directory.
        let frames_dir = if cli.gif {
            let mut d = cli.output.clone();
            let stem = d
                .file_stem()
                .and_then(|s| s.to_str())
                .unwrap_or("region")
                .to_string();
            let parent = d.parent().map(|p| p.to_path_buf()).unwrap_or_default();
            d = parent.join(format!("{stem}-frames"));
            d
        } else {
            cli.output.clone()
        };
        std::fs::create_dir_all(&frames_dir)
            .with_context(|| format!("creating frames dir {}", frames_dir.display()))?;
        let stem = cli
            .file
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("region");
        remove_stale_frames(&frames_dir, stem)
            .with_context(|| format!("clearing old frames in {}", frames_dir.display()))?;
        for frame_idx in 0..n_frames {
            let frame_path = frames_dir.join(format!("{stem}-frame-{frame_idx}.png"));
            region
                .write_png_frame_with_palette(&frame_path, frame_idx, &palette)
                .with_context(|| {
                    format!("writing frame {} to {}", frame_idx, frame_path.display())
                })?;
            if let Some(c) = cycle.as_mut() {
                c.tick(&mut palette);
            }
        }
        eprintln!(
            "wrote {n_frames} frame(s) ({}x{}, source map: {}) into {}",
            region_render::REGION_PIXEL_WIDTH,
            region_render::REGION_PIXEL_HEIGHT,
            if region.used_map_kind { "MAP " } else { "RMAP" },
            frames_dir.display(),
        );
        eprintln!(
            "  entities: {} ETAB records; {} animated sprite ids loaded; \
             max entity frame_count {}; {} missing-entity ids; {} entity decode failures",
            region.entities.len(),
            region.entity_sprite_frames_count(),
            region.max_entity_frame_count(),
            region.missing_entity_ids.len(),
            region.entity_decode_failures.len(),
        );
        if let Some(ref c) = cycle {
            let ranges = c
                .records
                .iter()
                .enumerate()
                .filter(|(_, r)| r.is_active())
                .map(|(i, r)| {
                    format!(
                        "slot {} colours {}-{} delay {}",
                        i,
                        r.first,
                        r.first as u16 + r.count as u16 - 1,
                        r.reload
                    )
                })
                .collect::<Vec<_>>()
                .join("; ");
            eprintln!(
                "  palette cycles: rotation period {} frame ticks; {ranges}",
                c.period()
            );
        }
        if cli.gif {
            let size = assemble_gif(&frames_dir, stem, &cli.output, cli.gif_fps)?;
            eprintln!(
                "wrote animated GIF to {} ({size} bytes, {} fps)",
                cli.output.display(),
                cli.gif_fps
            );
        }
        return Ok(());
    }

    if cli.annotate || cli.overlay_gmap || cli.overlay_triggers.is_some() {
        let mut rgb = region.render_rgb();
        if cli.overlay_gmap {
            let gmap = region.gmap.as_deref().ok_or_else(|| {
                anyhow!("--overlay-gmap: {} has no GMAP chunk", cli.file.display())
            })?;
            overlay::draw_gmap(&mut rgb, gmap);
        }
        if let Some(path) = cli.overlay_triggers.as_deref() {
            let scripts = files.open(path, "")?;
            let number = overlay::region_number(&gff)
                .ok_or_else(|| anyhow!("{} has no map chunk", cli.file.display()))?;
            let scan = overlay::find_triggers(&scripts, number);
            overlay::draw_triggers(&mut rgb, &scan.triggers);
            print_triggers(number, &scan);
        }
        if cli.annotate {
            rgb = annotate::draw_entity_labels(
                rgb,
                region_render::REGION_PIXEL_WIDTH as u32,
                region_render::REGION_PIXEL_HEIGHT as u32,
                &region.entities,
            );
        }
        annotate::write_rgb_png(
            &cli.output,
            &rgb,
            region_render::REGION_PIXEL_WIDTH as u32,
            region_render::REGION_PIXEL_HEIGHT as u32,
        )
        .with_context(|| format!("writing annotated PNG to {}", cli.output.display()))?;
    } else {
        region
            .write_png(&cli.output)
            .with_context(|| format!("writing PNG to {}", cli.output.display()))?;
    }

    eprintln!(
        "wrote {} ({}x{}, source map: {})",
        cli.output.display(),
        region_render::REGION_PIXEL_WIDTH,
        region_render::REGION_PIXEL_HEIGHT,
        if region.used_map_kind { "MAP " } else { "RMAP" },
    );
    eprintln!(
        "  missing-tile cells: {} bytes across {} distinct ids",
        region.missing_tile_byte_count,
        region.missing_tile_ids.len()
    );
    if !cli.no_walls {
        let walls_present = region.gmap.is_some();
        let wall_count: usize = region
            .gmap
            .as_ref()
            .map(|g| {
                g.iter()
                    .filter(|&&b| (b & region_render::GMAP_WALL_INDEX_MASK) != 0)
                    .count()
            })
            .unwrap_or(0);
        eprintln!(
            "  walls: {} sprite ids loaded; {} GMAP cells reference a wall; \
             {} missing-wall ids; gmap present: {}",
            region.wall_sprite_count(),
            wall_count,
            region.missing_wall_ids.len(),
            walls_present,
        );
        if !region.wall_decode_failures.is_empty() {
            eprintln!(
                "  WALL chunks that failed to decode: {}",
                region.wall_decode_failures.len()
            );
        }
    }
    if !cli.no_entities {
        eprintln!(
            "  entities: {} ETAB records; {} sprite ids loaded; \
             {} missing-entity ids; {} entity decode failures",
            region.entities.len(),
            region.entity_sprite_count(),
            region.missing_entity_ids.len(),
            region.entity_decode_failures.len(),
        );
    }
    if !region.tile_decode_failures.is_empty() {
        eprintln!(
            "  TILE chunks that failed to decode: {}",
            region.tile_decode_failures.len()
        );
        for f in region.tile_decode_failures.iter().take(5) {
            eprintln!("    id {}: {}", f.tile_id, f.reason);
        }
        if region.tile_decode_failures.len() > 5 {
            eprintln!("    ... and {} more", region.tile_decode_failures.len() - 5);
        }
    }
    Ok(())
}

/// The GFFs read so far. `GPLDATA.GFF` can serve the palette, the walls
/// and the triggers of one render, and is parsed once.
#[derive(Default)]
struct GffFiles(Vec<(PathBuf, Rc<Gff>)>);

impl GffFiles {
    /// `what` describes the file in an error, with a trailing space.
    fn open(&mut self, path: &Path, what: &str) -> Result<Rc<Gff>> {
        let context = || format!("opening {what}{}", path.display());
        let real = path.canonicalize().with_context(context)?;
        if let Some((_, gff)) = self.0.iter().find(|(known, _)| *known == real) {
            return Ok(Rc::clone(gff));
        }
        let gff = Rc::new(Gff::open(path).with_context(context)?);
        self.0.push((real, Rc::clone(&gff)));
        Ok(gff)
    }
}

/// The file called `name` in DOS next to the region GFF, in whatever
/// case it has on disk. Two names that differ only by case are refused,
/// as in `verify-install`: the game would see one of them.
fn sibling(region_path: &Path, name: &str) -> Result<Option<PathBuf>> {
    let dir = region_path.parent().unwrap_or(Path::new(""));
    let listed = if dir.as_os_str().is_empty() {
        Path::new(".")
    } else {
        dir
    };
    let mut found = Vec::new();
    for entry in
        std::fs::read_dir(listed).with_context(|| format!("listing {}", listed.display()))?
    {
        let entry = entry?.file_name();
        if entry.eq_ignore_ascii_case(name) && dir.join(&entry).is_file() {
            found.push(entry);
        }
    }
    found.sort();
    if found.len() > 1 {
        let names: Vec<_> = found.iter().map(|n| n.to_string_lossy()).collect();
        return Err(anyhow!(
            "{} holds {}, which differ only by case; keep the one the game uses \
             and move the other away",
            listed.display(),
            names.join(" and ")
        ));
    }
    Ok(found.pop().map(|name| dir.join(name)))
}

/// Resolve a palette. Precedence:
/// 1. `--palette-preset`, `--palette-file` or `--palette`; clap allows
///    one of them.
/// 2. Inline `PAL ` / `CPAL` in the region GFF (DS2 case).
/// 3. DS1: `PAL ` with the region's number in the sibling
///    `GPLDATA.GFF`, as the game does (`docs/reference/dsun-exe-re.md` 3.3).
/// 4. Sibling `RESOURCE.GFF`: `CPAL:200`, then `PAL :1000`. Neither
///    belongs to a region; for files without a palette of their own.
/// 5. Error with a discoverability hint.
fn resolve_palette(
    files: &mut GffFiles,
    region_gff: &Gff,
    region_path: &Path,
    palette_spec: Option<&str>,
    palette_file: Option<&Path>,
    palette_preset: Option<&str>,
) -> Result<Palette> {
    // 1. The explicit sources.
    if let Some(name) = palette_preset {
        let resource = sibling(region_path, "RESOURCE.GFF")?.ok_or_else(|| {
            anyhow!(
                "--palette-preset {name} expects a sibling RESOURCE.GFF next to {}",
                region_path.display()
            )
        })?;
        let (kind, id) = match name {
            "ds1-pink" => (FourCC(*b"PAL "), 1000),
            "ds1-rust" => (FourCC(*b"CPAL"), 200),
            "ds1-deep-red" => (FourCC(*b"CPAL"), 300),
            other => {
                return Err(anyhow!("unknown --palette-preset: {other:?}"));
            }
        };
        let gff = files.open(&resource, "preset source ")?;
        let bytes = gff.read(kind, id).ok_or_else(|| {
            anyhow!(
                "preset {name}: no {} {} in {}",
                kind,
                id,
                resource.display()
            )
        })?;
        return Palette::from_bytes(bytes).map_err(Into::into);
    }
    if let Some(p) = palette_file {
        let bytes =
            std::fs::read(p).with_context(|| format!("reading palette file {}", p.display()))?;
        if bytes.len() != PALETTE_CHUNK_LEN {
            return Err(anyhow!(
                "{}: expected {} bytes, got {}",
                p.display(),
                PALETTE_CHUNK_LEN,
                bytes.len()
            ));
        }
        return Palette::from_bytes(&bytes).map_err(Into::into);
    }
    if let Some(spec) = palette_spec {
        return load_palette_spec(files, spec);
    }

    // 2. Inline.
    if let Some(p) =
        inline_palette(region_gff).context("scanning region GFF for inline PAL/CPAL")?
    {
        return Ok(p);
    }

    // 3. DS1: the sibling GPLDATA.GFF has one palette per region.
    if let Some(gpldata) = sibling(region_path, "GPLDATA.GFF")? {
        let scripts = files.open(&gpldata, "palette source ")?;
        if let Some(p) = ds1_region_palette(region_gff, &scripts)
            .with_context(|| format!("reading the region palette in {}", gpldata.display()))?
        {
            return Ok(p);
        }
    }

    // 4. Last resort: sibling RESOURCE.GFF, CPAL:200 and then PAL :1000.
    //    Neither belongs to a region.
    if let Some(resource) = sibling(region_path, "RESOURCE.GFF")? {
        let resource_gff = files.open(&resource, "fallback palette source ")?;
        if let Some(bytes) = resource_gff.read(FourCC(*b"CPAL"), 200) {
            eprintln!(
                "  palette: fallback to {}:CPAL:200 (no palette \
                 for this region in GPLDATA.GFF)",
                resource.display()
            );
            return Ok(Palette::from_bytes(bytes)?);
        }
        if let Some(bytes) = resource_gff.read(FourCC(*b"PAL "), 1000) {
            eprintln!(
                "  palette: fallback to {}:PAL :1000 (CPAL:200 not present \
                 in this install)",
                resource.display()
            );
            return Ok(Palette::from_bytes(bytes)?);
        }
    }

    Err(anyhow!(
        "no palette source: the region GFF has no inline PAL/CPAL chunk \
         and neither RESOURCE.GFF:CPAL:200 nor RESOURCE.GFF:PAL:1000 was \
         found. Pass --palette <gff>:PAL:<id> or --palette-file \
         <raw-768-byte-file>."
    ))
}

fn load_palette_spec(files: &mut GffFiles, spec: &str) -> Result<Palette> {
    let mut parts = spec.rsplitn(3, ':');
    let id_str = parts.next().ok_or_else(|| spec_error(spec))?;
    let kind_str = parts.next().ok_or_else(|| spec_error(spec))?;
    let path_str = parts.next().ok_or_else(|| spec_error(spec))?;
    let id: i32 = id_str
        .parse()
        .with_context(|| format!("parsing palette id in {spec:?}"))?;
    let kind = FourCC::parse_padded(kind_str)?;
    let path = PathBuf::from(path_str);
    let gff = files.open(&path, "palette GFF ")?;
    let bytes = gff
        .read(kind, id)
        .ok_or_else(|| anyhow!("no chunk '{}' id={} in {}", kind, id, path.display()))?;
    Palette::from_bytes(bytes).map_err(Into::into)
}

fn spec_error(spec: &str) -> anyhow::Error {
    anyhow!("--palette must be '<gff>:<kind>:<id>' (e.g. RESOURCE.GFF:PAL:1000); got {spec:?}")
}

/// Resolve where to read WALL chunks from. Precedence:
/// 1. Explicit `--walls-from <path>`.
/// 2. Sibling `GPLDATA.GFF` next to the region GFF (DS1
///    convention; 664 WALL chunks live there on GOG 1.10).
/// 3. None (no walls drawn).
fn resolve_walls_gff_path(explicit: Option<&Path>, region_path: &Path) -> Result<Option<PathBuf>> {
    match explicit {
        Some(p) => Ok(Some(p.to_path_buf())),
        None => sibling(region_path, "GPLDATA.GFF"),
    }
}

/// Resolve where to read OJFF + BMP chunks from. Precedence:
/// 1. Explicit `--entities-from <path>`.
/// 2. Sibling `SEGOBJEX.GFF` (DS1; 2,775 OJFF + 2,419 BMP).
/// 3. Sibling `OBJEX.GFF` (DS2; 4,479 OJFF + 3,727 BMP).
/// 4. None (no entities drawn).
fn resolve_entities_gff_path(
    explicit: Option<&Path>,
    region_path: &Path,
) -> Result<Option<PathBuf>> {
    if let Some(p) = explicit {
        return Ok(Some(p.to_path_buf()));
    }
    for name in ["SEGOBJEX.GFF", "OBJEX.GFF"] {
        if let Some(path) = sibling(region_path, name)? {
            return Ok(Some(path));
        }
    }
    Ok(None)
}

fn print_triggers(region: i32, scan: &overlay::TriggerScan) {
    eprintln!(
        "triggers of region {region}: {} drawn, {} skipped",
        scan.triggers.len(),
        scan.skipped.len()
    );
    for t in &scan.triggers {
        let (kind, id, offset) = t.source;
        eprintln!(
            "  {} {},{} {}x{} runs GPL {} @{:#06x} (set by {kind}{id} @{offset:#06x})",
            if t.door { "door" } else { "move" },
            t.x,
            t.y,
            t.width,
            t.height,
            t.handler_chunk,
            t.handler_offset,
        );
    }
    for skipped in &scan.skipped {
        eprintln!("  skipped {skipped}");
    }
}

/// The --annotate pass: entity index markers drawn on the RGB
/// render in the overlay module's 3x5 font. Entity names stay out until the OBJEX name
/// chain is decoded; markers reference the ETAB order.
mod annotate {
    use region_render::{EntityRecord, overlay::draw_outlined_text};

    /// Draw `#idx` at each entity's anchor pixel. Returns the image.
    pub fn draw_entity_labels(
        mut image: Vec<u8>,
        w: u32,
        h: u32,
        entities: &[EntityRecord],
    ) -> Vec<u8> {
        for (i, ent) in entities.iter().enumerate() {
            let x = ent.x.clamp(0, w as i16 - 1) as i32;
            let y = ent.y.clamp(0, h as i16 - 1) as i32;
            // Marker: a 2x2 white cross-anchor.
            for (dx, dy) in [(0i32, 0i32), (1, 0), (0, 1), (1, 1)] {
                let px = x + dx;
                let py = y + dy;
                if px < w as i32 && py < h as i32 {
                    let at = ((py as u32 * w + px as u32) * 3) as usize;
                    image[at] = 255;
                    image[at + 1] = 255;
                    image[at + 2] = 255;
                }
            }
            draw_outlined_text(&mut image, x + 3, y - 6, &i.to_string());
        }
        image
    }

    pub fn write_rgb_png(
        path: &std::path::Path,
        pixels: &[u8],
        width: u32,
        height: u32,
    ) -> anyhow::Result<()> {
        use std::io::BufWriter;
        let file = std::fs::File::create(path)?;
        let writer = BufWriter::new(file);
        let mut encoder = png::Encoder::new(writer, width, height);
        encoder.set_color(png::ColorType::Rgb);
        encoder.set_depth(png::BitDepth::Eight);
        let mut writer = encoder.write_header()?;
        writer.write_image_data(pixels)?;
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_file_is_parsed_once_however_it_is_named() {
        let dir = std::env::temp_dir().join(format!("opends-render-test-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("sub")).unwrap();
        let mut builder = gff_edit::GffBuilder::new();
        builder.add_chunk(FourCC(*b"RMAP"), 1, vec![0]);
        std::fs::write(dir.join("a.gff"), builder.build().unwrap()).unwrap();
        let mut files = GffFiles::default();
        let first = files.open(&dir.join("a.gff"), "").unwrap();
        let second = files.open(&dir.join("sub/../a.gff"), "").unwrap();
        assert!(Rc::ptr_eq(&first, &second));
        std::fs::remove_dir_all(dir).unwrap();
    }
}
