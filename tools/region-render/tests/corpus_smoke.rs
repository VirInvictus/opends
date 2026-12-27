//! Corpus smoke test: render every `RGN*.GFF` in DS1 and DS2
//! into a palette-indexed buffer. Asserts no panic, that the
//! buffer length is exactly `REGION_PIXEL_WIDTH *
//! REGION_PIXEL_HEIGHT`, and reports aggregate missing-tile and
//! decode-failure counts.
//!
//! Skipped silently when the `.games/` corpus isn't on disk
//! (CI / fresh clone) — same shape as the image-extract corpus
//! smoke test.

use std::path::{Path, PathBuf};

use gff_edit::{FourCC, Gff};
use image_extract::Palette;
use region_render::{
    REGION_PIXEL_HEIGHT, REGION_PIXEL_WIDTH, RegionMap, ds1_region_palette, inline_palette,
};

fn corpus_roots() -> Vec<PathBuf> {
    ["ds1", "ds2"]
        .iter()
        .map(|g| {
            Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../../.games")
                .join(g)
        })
        .collect()
}

fn collect_region_gffs(dir: &Path) -> Vec<PathBuf> {
    let Ok(read_dir) = std::fs::read_dir(dir) else {
        return Vec::new();
    };
    let mut out: Vec<PathBuf> = Vec::new();
    for entry in read_dir.flatten() {
        let p = entry.path();
        let name = p
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("")
            .to_ascii_uppercase();
        if name.starts_with("RGN") && name.ends_with(".GFF") {
            out.push(p);
        }
    }
    out.sort();
    out
}

fn fallback_palette(region_path: &Path) -> Option<Palette> {
    let mut sibling = region_path.to_path_buf();
    sibling.set_file_name("RESOURCE.GFF");
    if !sibling.is_file() {
        return None;
    }
    let gff = Gff::open(&sibling).ok()?;
    let bytes = gff.read(FourCC(*b"PAL "), 1000)?;
    Palette::from_bytes(bytes).ok()
}

#[test]
fn every_region_renders_clean() {
    let mut total_regions = 0usize;
    let mut total_missing_bytes: u64 = 0;
    let mut total_decode_failures = 0usize;
    let mut regions_with_misses = 0usize;
    let mut regions_with_decode_fails = 0usize;
    let mut skipped_no_palette = 0usize;
    let mut total_wall_sprites = 0usize;
    let mut total_missing_walls = 0usize;
    let mut total_wall_decode_failures = 0usize;
    let mut total_etab_records = 0usize;
    let mut total_entity_sprites = 0usize;
    let mut total_missing_entities = 0usize;
    let mut total_entity_decode_failures = 0usize;

    // Skip when the corpus is absent (CI / fresh clone), matching the gpl-asm
    // corpus tests.
    if corpus_roots()
        .iter()
        .all(|r| collect_region_gffs(r).is_empty())
    {
        eprintln!("skipping region corpus: no region GFFs found (.games absent)");
        return;
    }

    for root in corpus_roots() {
        let root_path = root.as_path();
        if !root_path.is_dir() {
            continue;
        }
        for region_path in collect_region_gffs(root_path) {
            let gff = Gff::open(&region_path)
                .unwrap_or_else(|e| panic!("opening {}: {e}", region_path.display()));

            let palette = match inline_palette(&gff) {
                Ok(Some(p)) => p,
                Ok(None) => match fallback_palette(&region_path) {
                    Some(p) => p,
                    None => {
                        skipped_no_palette += 1;
                        continue;
                    }
                },
                Err(e) => panic!("scanning palette in {}: {e}", region_path.display()),
            };

            let mut region = RegionMap::from_gff(&gff, palette)
                .unwrap_or_else(|e| panic!("RegionMap::from_gff({}): {e}", region_path.display()));
            // Walls: load from sibling GPLDATA.GFF when present
            // (DS1 convention; DS2 has no WALL chunks anywhere
            // in the corpus, so the call is a no-op there).
            let mut walls_path = region_path.clone();
            walls_path.set_file_name("GPLDATA.GFF");
            if walls_path.is_file()
                && let Ok(walls_gff) = Gff::open(&walls_path)
            {
                region
                    .with_walls_from(&walls_gff)
                    .unwrap_or_else(|e| panic!("with_walls_from({}): {e}", walls_path.display()));
            }
            // Entities: DS1 = SEGOBJEX.GFF, DS2 = OBJEX.GFF.
            for name in ["SEGOBJEX.GFF", "OBJEX.GFF"] {
                let mut p = region_path.clone();
                p.set_file_name(name);
                if p.is_file() {
                    if let Ok(ent_gff) = Gff::open(&p) {
                        region
                            .with_entities_from(&ent_gff)
                            .unwrap_or_else(|e| panic!("with_entities_from({}): {e}", p.display()));
                    }
                    break;
                }
            }
            let pixels = region.render_indexed();
            assert_eq!(
                pixels.len(),
                REGION_PIXEL_WIDTH * REGION_PIXEL_HEIGHT,
                "{} has wrong rendered pixel count",
                region_path.display()
            );

            total_regions += 1;
            total_missing_bytes += region.missing_tile_byte_count as u64;
            total_decode_failures += region.tile_decode_failures.len();
            total_wall_sprites += region.wall_sprite_count();
            total_missing_walls += region.missing_wall_ids.len();
            total_wall_decode_failures += region.wall_decode_failures.len();
            total_etab_records += region.entities.len();
            total_entity_sprites += region.entity_sprite_count();
            total_missing_entities += region.missing_entity_ids.len();
            total_entity_decode_failures += region.entity_decode_failures.len();
            if region.missing_tile_byte_count > 0 {
                regions_with_misses += 1;
            }
            if !region.tile_decode_failures.is_empty() {
                regions_with_decode_fails += 1;
            }
        }
    }

    eprintln!(
        "region-render corpus: {total_regions} regions rendered, \
         {total_missing_bytes} missing-tile bytes \
         ({regions_with_misses} regions affected), \
         {total_decode_failures} TILE decode failures \
         ({regions_with_decode_fails} regions affected), \
         {skipped_no_palette} regions skipped (no palette source); \
         walls: {total_wall_sprites} sprites loaded, \
         {total_missing_walls} missing-wall ids, \
         {total_wall_decode_failures} WALL decode failures; \
         entities: {total_etab_records} ETAB records, \
         {total_entity_sprites} sprites loaded, \
         {total_missing_entities} missing-entity ids, \
         {total_entity_decode_failures} OJFF/BMP decode failures"
    );
    // We expect the in-tree corpus to give us non-zero rendered
    // regions when .games/ exists. CI without .games/ skips here.
    if corpus_roots()[0].is_dir() {
        assert!(total_regions > 0, "no regions rendered from on-disk corpus");
    }
}

#[test]
fn every_ds1_region_but_the_last_has_its_own_palette() {
    let regions = collect_region_gffs(&corpus_roots()[0]);
    if regions.is_empty() {
        eprintln!("skipping DS1 palettes: .games/ds1 absent");
        return;
    }
    let gpldata = Gff::open(corpus_roots()[0].join("GPLDATA.GFF")).unwrap();
    let without: Vec<_> = regions
        .iter()
        .filter(|p| {
            let region = Gff::open(p).unwrap();
            ds1_region_palette(&region, &gpldata).unwrap().is_none()
        })
        .map(|p| p.file_name().unwrap().to_string_lossy().into_owned())
        .collect();
    assert_eq!(without, ["RGNFF.GFF"]);
}
