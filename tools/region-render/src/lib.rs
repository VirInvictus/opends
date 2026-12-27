//! region-render: composite a Dark Sun region GFF's background
//! tile layer (and optionally its wall layer) into a single
//! palette-indexed PNG.
//!
//! The grid is 128 x 98 tiles, each 16 x 16 pixels, so a region
//! is exactly 2048 x 1568 pixels. The `RMAP` (DS1) or `MAP `
//! (DS2) chunk supplies a row-major byte array of tile resource
//! ids; each id resolves to a `TILE` chunk in the same GFF,
//! whose frame 0 is the 16x16 bitmap.
//!
//! v0.2.0 adds the wall layer. The `GMAP` chunk's low 5 bits per
//! tile-byte are a wall sprite index; each non-zero index looks
//! up a `WALL` chunk at id `region_number * 100 + wall_index -
//! 1` (per `RegionTool.java:274`). The wall is composited on
//! top of the tile layer, bottom-aligned and horizontally
//! centered inside its containing tile. Wall bitmaps' palette-
//! index-0 pixels are treated as transparent, so they don't
//! overwrite the tile underneath.
//!
//! For DS1, WALL chunks live in `GPLDATA.GFF`; the CLI default
//! is to look there. DS2's WALL story is TBD (no `WALL` chunks
//! observed in any DS2 GFF as of the GOG 1.10 corpus), so the
//! wall pass is currently a no-op on DS2 regions.
//!
//! Out of scope for v0.2 were entities (`ETAB` + `OJFF` + `BMP `)
//! and animated palette colors; both shipped later (v0.6.0 and
//! v0.8.0). Still out of scope: DS2 wall discovery and DS2's
//! palette-cycle registration site (only DS1's is decoded).
//!
//! See `docs/reference/file-formats.md` "Maps and world > Region geometry"
//! for the layout this implements, ported from
//! `dsun_music/region-tool/RegionTool.java` (MIT, attributed).

use std::collections::{BTreeMap, BTreeSet};
use std::path::Path;

use gff_edit::{FourCC, Gff};
use image_extract::{Bitmap, ImageError, Palette, RowOrder};
use thiserror::Error;

pub mod overlay;

/// Tiles across the region grid (`RegionTool.java:167`).
pub const REGION_TILE_WIDTH: usize = 128;
/// Tiles tall (`RegionTool.java:168`).
pub const REGION_TILE_HEIGHT: usize = 98;
/// Each tile is 16 x 16 pixels (`RegionTool.java:169`).
pub const TILE_PIXEL_SIZE: usize = 16;
/// Region rendered width in pixels: 2048.
pub const REGION_PIXEL_WIDTH: usize = REGION_TILE_WIDTH * TILE_PIXEL_SIZE;
/// Region rendered height in pixels: 1568.
pub const REGION_PIXEL_HEIGHT: usize = REGION_TILE_HEIGHT * TILE_PIXEL_SIZE;
/// Total bytes in an `RMAP` / `MAP ` chunk: 12,544.
pub const REGION_MAP_BYTES: usize = REGION_TILE_WIDTH * REGION_TILE_HEIGHT;

const RMAP_KIND: FourCC = FourCC(*b"RMAP");
const MAP_KIND: FourCC = FourCC(*b"MAP ");
const TILE_KIND: FourCC = FourCC(*b"TILE");
const GMAP_KIND: FourCC = FourCC(*b"GMAP");
const WALL_KIND: FourCC = FourCC(*b"WALL");
const ETAB_KIND: FourCC = FourCC(*b"ETAB");
const OJFF_KIND: FourCC = FourCC(*b"OJFF");
const BMP_KIND: FourCC = FourCC(*b"BMP ");
const PAL_KIND: FourCC = FourCC(*b"PAL ");
const CPAL_KIND: FourCC = FourCC(*b"CPAL");

/// Low 5 bits of each `GMAP` byte = wall sprite index. The
/// upper 3 bits are flags (passability / height / interaction).
/// `RegionTool.java:172`.
pub const GMAP_WALL_INDEX_MASK: u8 = 0x1F;

#[derive(Debug, Error)]
pub enum RegionError {
    #[error("no RMAP or MAP chunk in region GFF")]
    MissingMap,
    #[error("RMAP/MAP chunk has wrong length: expected {expected}, got {actual}")]
    BadMapLength { expected: usize, actual: usize },
    #[error("GMAP chunk has wrong length: expected {expected}, got {actual}")]
    BadGmapLength { expected: usize, actual: usize },
    #[error("map chunk id {0} is too large to be a region number")]
    RegionNumber(i32),
    #[error("no inline PAL/CPAL chunk in region GFF; supply one via --palette")]
    MissingPalette,
    #[error("decoding inline palette: {0}")]
    Palette(#[from] ImageError),
    #[error("png write: {0}")]
    Png(#[from] png::EncodingError),
    #[error("io: {0}")]
    Io(#[from] std::io::Error),
}

pub type Result<T> = std::result::Result<T, RegionError>;

/// One 16x16 tile worth of palette indices, row-major top-down.
#[derive(Debug, Clone)]
struct Tile {
    pixels: [u8; TILE_PIXEL_SIZE * TILE_PIXEL_SIZE],
}

/// A region's background-tile state: the grid, the palette, and the
/// decoded tile bitmaps keyed by their `TILE` resource id.
pub struct RegionMap {
    /// Row-major grid; each byte is a `TILE` resource id. Length is
    /// always [`REGION_MAP_BYTES`].
    pub map: Vec<u8>,
    /// Whether the source chunk was `MAP ` (`true`, DS2) or `RMAP`
    /// (`false`, DS1). Cosmetic; both layouts are identical.
    pub used_map_kind: bool,
    /// Palette resolved by the caller (`from_gff` accepts an
    /// optional inline-preferred `Palette`, or the caller can pass
    /// `None` and let `region-render` try the GFF first).
    pub palette: Palette,
    /// Tile bitmaps keyed by resource id. Missing ids in this map
    /// are rendered as palette-index-0 cells.
    tiles: BTreeMap<i32, Tile>,
    /// How many bytes in `map` referenced an id with no usable
    /// `TILE` chunk in the GFF (either no chunk with that id, or
    /// the chunk failed to decode). Cosmetic; reported by the CLI.
    pub missing_tile_byte_count: u32,
    /// Distinct tile ids that `map` references but `tiles` does not
    /// have. Includes both "no chunk" and "decode failed" cases.
    pub missing_tile_ids: Vec<i32>,
    /// Decode failures recorded during `from_gff`. These TILE
    /// chunks exist in the GFF but couldn't be turned into a 16x16
    /// indexed bitmap. The corresponding ids are also in
    /// `missing_tile_ids` when referenced by the RMAP.
    pub tile_decode_failures: Vec<TileDecodeFailure>,
    /// Optional wall grid (the `GMAP` chunk). Per-tile byte; low
    /// 5 bits are the wall sprite index, upper 3 bits are flags.
    /// `None` when the region GFF had no `GMAP` chunk.
    pub gmap: Option<Vec<u8>>,
    /// The region's number (from `RMAP`/`MAP `/`GMAP`'s shared
    /// resource id). Used for `WALL` chunk lookup:
    /// `wall_id = region_number * 100 + wall_index - 1`.
    pub region_number: i32,
    /// Decoded wall sprites keyed by their `WALL` resource id.
    /// Variable dimensions (not 16x16 like tiles). Populated by
    /// `with_walls_from(...)`.
    walls: BTreeMap<i32, WallSprite>,
    /// Distinct wall ids referenced by GMAP that couldn't be
    /// resolved against the walls source GFF.
    pub missing_wall_ids: Vec<i32>,
    /// Per-WALL decode failures, same idea as
    /// `tile_decode_failures`.
    pub wall_decode_failures: Vec<TileDecodeFailure>,
    /// Parsed ETAB records (8 bytes each). Each places a
    /// sprite at `(x, y)` resolved through the `OJFF` table.
    /// Populated when the region GFF has an `ETAB` chunk.
    pub entities: Vec<EntityRecord>,
    /// Decoded entity sprites keyed by OJFF id. Populated by
    /// `with_entities_from(...)`. Sprites use whatever palette
    /// the region's tile layer is using; palette-index-0
    /// pixels render as transparent.
    entity_sprites: BTreeMap<i32, WallSprite>,
    /// All entity-sprite frames keyed by OJFF id. Populated by
    /// `with_animated_entities_from(...)` (v0.6.0+). The
    /// non-animated `entity_sprites` map stays alongside this
    /// one so `render_indexed()` (frame-0-only) is unchanged
    /// against v0.5.0; `render_indexed_frame(N)` checks
    /// `entity_sprite_frames` first and falls back to the
    /// single-frame map.
    entity_sprite_frames: BTreeMap<i32, Vec<WallSprite>>,
    /// OJFF ids referenced by ETAB but not found in the
    /// entities-source GFF.
    pub missing_entity_ids: Vec<i32>,
    /// Per-OJFF / per-BMP decode failures.
    pub entity_decode_failures: Vec<TileDecodeFailure>,
}

/// One entry from a region's `ETAB` chunk (8 bytes). Resolved
/// through OJFF to a sprite placed at `(x - ojff.x_offset,
/// y - ojff.y_offset - z)`, where `z` is the object's own height
/// until it moves or animates, and `y_offset` after that
/// (docs/reference/region-formats.md 3).
#[derive(Debug, Clone)]
pub struct EntityRecord {
    pub x: i16,
    pub y: i16,
    pub y_offset: i8,
    pub mirrored: bool,
    pub ojff_number: i16,
}

impl EntityRecord {
    /// The `OJFF` id: the sign of `ojff_number` is not part of it
    /// (`RegionTool.java`: `ojffNumber < 0 ? -ojffNumber : ojffNumber`).
    pub fn ojff_id(&self) -> i32 {
        i32::from(self.ojff_number).abs()
    }
}

/// Slot count of the engine's VGA colour-cycle table
/// (`docs/reference/dsun-exe-re.md` 4.5.5: 16 records of 8 bytes at the
/// pump's `cs:0x6`).
pub const CYCLE_SLOTS: usize = 16;

/// One 8-byte VGA colour-cycle record, layout decoded from the
/// cycle pump (`docs/reference/dsun-exe-re.md` 4.5.5). `flags` bit0 AND
/// bit1 both set = the record cycles; `reload` is the value
/// reloaded into `counter` each time it fires; `first`/`count`
/// bound the rotating colour range.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct CycleRecord {
    pub flags: u16,
    pub reload: u16,
    pub counter: u16,
    pub first: u8,
    pub count: u8,
}

impl CycleRecord {
    /// The pump cycles a record only while both flag bits are set.
    pub fn is_active(&self) -> bool {
        self.flags & 0b11 == 0b11
    }
}

/// The engine's VGA colour-cycle state: [`CYCLE_SLOTS`] records
/// walked once per pump pass. Modelled on the pump at DS1 file
/// `0x287fc` / DS2 `0x2cfdc` and its `StartCycle`/`StopCycle`
/// registration API (`docs/reference/dsun-exe-re.md` 4.5.5-4.5.6).
///
/// Each [`tick`](PaletteCycle::tick) is one pump pass: every
/// active record's counter decrements, and at zero the record's
/// colour range rotates toward higher indices by one step
/// (`colour[first]` receives the old `colour[last]`, every other
/// colour its predecessor's value).
#[derive(Debug, Clone)]
pub struct PaletteCycle {
    pub records: [CycleRecord; CYCLE_SLOTS],
}

impl PaletteCycle {
    /// DS1's decoded boot-time registration: `StartCycle` is
    /// called exactly four times at init, arming slots 0-3 with
    /// the ranges 1-5, 6-10, 11-15 and 240-248, all at delay 2
    /// (`docs/reference/dsun-exe-re.md` 4.5.6). Active from boot; DS1 has
    /// no per-region cycle configuration. `counter` is armed
    /// with the delay so the first rotation lands `delay` ticks
    /// in: the decode pins `reload`; the initial counter value is
    /// not statically observable, and reload is the only
    /// game-accurate choice.
    pub fn ds1_boot_defaults() -> Self {
        let mut records = [CycleRecord {
            flags: 0,
            reload: 0,
            counter: 0,
            first: 0,
            count: 0,
        }; CYCLE_SLOTS];
        for (slot, first, count) in [(0u16, 1u8, 5u8), (1, 6, 5), (2, 11, 5), (3, 240, 9)] {
            records[slot as usize] = CycleRecord {
                flags: 0b11,
                reload: 2,
                counter: 2,
                first,
                count,
            };
        }
        Self { records }
    }

    /// One pump pass over every active record.
    pub fn tick(&mut self, palette: &mut Palette) {
        for rec in &mut self.records {
            if !rec.is_active() {
                continue;
            }
            rec.counter = rec.counter.wrapping_sub(1);
            if rec.counter == 0 {
                rec.counter = rec.reload;
                rotate_palette_range(palette, rec.first, rec.count);
            }
        }
    }

    /// Ticks needed for the slowest active range to complete one
    /// full rotation (`reload * count`: each rotation takes
    /// `reload` ticks and a range returns to its start after
    /// `count` rotations). 1 when nothing is active; the natural
    /// default frame count for a palette-only animation.
    pub fn period(&self) -> usize {
        self.records
            .iter()
            .filter(|r| r.is_active())
            .map(|r| r.reload as usize * r.count as usize)
            .max()
            .unwrap_or(1)
            .max(1)
    }
}

/// Rotate the `count`-entry palette range starting at `first`
/// toward higher indices by one step: the range's last colour
/// moves to `first`, every other colour shifts one slot up. This
/// is the pump's firing sequence (`docs/reference/dsun-exe-re.md` 4.5.5).
/// `count < 2` is the identity.
pub fn rotate_palette_range(palette: &mut Palette, first: u8, count: u8) {
    let first = first as usize;
    let count = count as usize;
    if count < 2 {
        return;
    }
    let last = (first + count - 1).min(image_extract::PALETTE_SIZE - 1);
    let wrapped = palette.colors[last];
    for i in (first + 1..=last).rev() {
        palette.colors[i] = palette.colors[i - 1];
    }
    palette.colors[first] = wrapped;
}

/// One decoded sprite, used for both walls and entities.
/// Variable dimensions, palette-index-0 pixels are
/// transparent. For entity sprites `x_offset` / `y_offset`
/// come from the OJFF chunk's anchor metadata (subtracted from
/// the ETAB record's position to find the top-left of the
/// sprite), and `z_offset` is that object's own height; walls
/// leave all three at 0.
#[derive(Debug, Clone)]
struct WallSprite {
    width: u16,
    height: u16,
    pixels: Vec<u8>,
    x_offset: i16,
    y_offset: i16,
    z_offset: i8,
}

/// An `OJFF` chunk's anchor metadata.
#[derive(Debug, Clone, Copy)]
struct Anchor {
    bmp_number: u16,
    x: i16,
    y: i16,
    z: i8,
}

/// Reason a `TILE` chunk couldn't be turned into a 16x16 tile.
#[derive(Debug, Clone)]
pub struct TileDecodeFailure {
    pub tile_id: i32,
    pub reason: String,
}

impl RegionMap {
    /// Read a region's tile grid + tile bitmaps from `gff`. The
    /// caller supplies the palette explicitly. Resolving the
    /// palette (inline `PAL ` vs external `RESOURCE.GFF`) is the
    /// CLI's job; the library stays pure.
    pub fn from_gff(gff: &Gff, palette: Palette) -> Result<Self> {
        // Pick whichever map chunk is present. Some DS2 regions
        // carry both kinds; in that case DS2-style `MAP ` wins
        // because that's what the engine actually reads on DS2.
        let (map_bytes, used_map_kind, region_number) =
            if let Some((b, id)) = read_first_with_id(gff, MAP_KIND) {
                (b, true, id)
            } else if let Some((b, id)) = read_first_with_id(gff, RMAP_KIND) {
                (b, false, id)
            } else {
                return Err(RegionError::MissingMap);
            };
        if map_bytes.len() != REGION_MAP_BYTES {
            return Err(RegionError::BadMapLength {
                expected: REGION_MAP_BYTES,
                actual: map_bytes.len(),
            });
        }
        let gmap = read_first(gff, GMAP_KIND).map(|b| b.to_vec());
        if let Some(actual) = gmap.as_ref().map(Vec::len)
            && actual != REGION_MAP_BYTES
        {
            return Err(RegionError::BadGmapLength {
                expected: REGION_MAP_BYTES,
                actual,
            });
        }
        // Checked once here so the wall id math below cannot overflow.
        if region_number
            .checked_mul(100)
            .and_then(|base| base.checked_add(GMAP_WALL_INDEX_MASK as i32))
            .is_none()
        {
            return Err(RegionError::RegionNumber(region_number));
        }
        let entities: Vec<EntityRecord> = read_first(gff, ETAB_KIND)
            .map(parse_etab)
            .unwrap_or_default();

        // Index every TILE chunk in the GFF. Decode frame 0 once
        // per id (tiles in the corpus only have one frame anyway).
        // Per-tile decode failures are recorded but don't fail the
        // whole region: real corpus chunks include short sentinel
        // TILE entries (e.g. DS2 RGN001 TILE id=0 is 15 bytes) that
        // aren't actually referenced by the RMAP grid.
        let mut tiles: BTreeMap<i32, Tile> = BTreeMap::new();
        let mut tile_decode_failures: Vec<TileDecodeFailure> = Vec::new();
        for c in gff.chunks() {
            if c.kind != TILE_KIND {
                continue;
            }
            let bytes = gff.read_chunk(c);
            match decode_tile(c.id, bytes) {
                Ok(tile) => {
                    tiles.insert(c.id, tile);
                }
                Err(failure) => {
                    tile_decode_failures.push(failure);
                }
            }
        }

        // Summarise misses up front so the caller can report them.
        let mut missing_set: BTreeSet<i32> = BTreeSet::new();
        let mut missing_bytes = 0u32;
        for &b in map_bytes.iter() {
            let id = b as i32;
            if !tiles.contains_key(&id) {
                missing_bytes += 1;
                missing_set.insert(id);
            }
        }

        Ok(RegionMap {
            map: map_bytes.to_vec(),
            used_map_kind,
            palette,
            tiles,
            missing_tile_byte_count: missing_bytes,
            missing_tile_ids: missing_set.into_iter().collect(),
            tile_decode_failures,
            gmap,
            region_number,
            walls: BTreeMap::new(),
            missing_wall_ids: Vec::new(),
            wall_decode_failures: Vec::new(),
            entities,
            entity_sprites: BTreeMap::new(),
            entity_sprite_frames: BTreeMap::new(),
            missing_entity_ids: Vec::new(),
            entity_decode_failures: Vec::new(),
        })
    }

    /// Count of decoded wall sprites available for rendering.
    pub fn wall_sprite_count(&self) -> usize {
        self.walls.len()
    }

    /// Count of decoded entity sprites available for rendering.
    pub fn entity_sprite_count(&self) -> usize {
        self.entity_sprites.len()
    }

    /// Count of distinct OJFF ids with multi-frame sprites
    /// loaded via [`with_animated_entities_from`].
    ///
    /// [`with_animated_entities_from`]: RegionMap::with_animated_entities_from
    pub fn entity_sprite_frames_count(&self) -> usize {
        self.entity_sprite_frames.len()
    }

    /// Index `OJFF` + `BMP ` chunks from `entities_gff` for the
    /// OJFF ids referenced by this region's `ETAB`. Each
    /// `EntityRecord.ojff_number` resolves through `OJFF` to a
    /// `bmp_number` + sprite x/y offsets; the matching `BMP `
    /// chunk supplies the bitmap. `render_indexed` then
    /// composites those sprites on top of the wall layer.
    ///
    /// DS1 entity art lives in `SEGOBJEX.GFF` (2,775 OJFF +
    /// 2,419 BMP). DS2 entity art lives in `OBJEX.GFF` (4,479
    /// OJFF + 3,727 BMP).
    pub fn with_entities_from(&mut self, entities_gff: &Gff) -> Result<()> {
        self.load_entities(entities_gff, |region, id, bytes, anchor| {
            let mut sprite = decode_sprite(id, bytes, ENTITY_ROWS)?;
            sprite.x_offset = anchor.x;
            sprite.y_offset = anchor.y;
            sprite.z_offset = anchor.z;
            region.entity_sprites.insert(id, sprite);
            Ok(())
        });
        Ok(())
    }

    /// Resolve every `OJFF` id in `ETAB` to its bitmap chunk and hand
    /// `(id, bitmap bytes, anchor)` to `store`. Whatever
    /// does not resolve or decode is recorded, not fatal.
    fn load_entities(
        &mut self,
        entities_gff: &Gff,
        mut store: impl FnMut(
            &mut Self,
            i32,
            &[u8],
            Anchor,
        ) -> std::result::Result<(), TileDecodeFailure>,
    ) {
        if self.entities.is_empty() {
            return;
        }
        let needed: BTreeSet<i32> = self.entities.iter().map(EntityRecord::ojff_id).collect();
        let mut missing = Vec::new();
        for ojff_id in needed {
            let Some(ojff_bytes) = entities_gff.read(OJFF_KIND, ojff_id) else {
                missing.push(ojff_id);
                continue;
            };
            let result = match parse_ojff(ojff_bytes) {
                None => Err(format!("OJFF too short ({} bytes)", ojff_bytes.len())),
                Some(anchor) => {
                    let bmp_number = anchor.bmp_number;
                    match entities_gff.read(BMP_KIND, bmp_number as i32) {
                        None => Err(format!("BMP id {bmp_number} not in entities GFF")),
                        Some(bytes) => store(self, ojff_id, bytes, anchor)
                            .map_err(|f| format!("BMP id {bmp_number}: {}", f.reason)),
                    }
                }
            };
            if let Err(reason) = result {
                self.entity_decode_failures.push(TileDecodeFailure {
                    tile_id: ojff_id,
                    reason,
                });
                missing.push(ojff_id);
            }
        }
        self.missing_entity_ids = missing;
    }

    /// Like [`with_entities_from`] but decodes *every* frame of
    /// each referenced BMP, not just frame 0. v0.6.0+ entry
    /// point: `render_indexed_frame(N)` then composites frame
    /// `N % entity.frames.len()` for each entity, producing
    /// the animated NPC walk-cycle / object-flicker frames.
    ///
    /// Populates [`entity_sprite_frames`]; leaves
    /// [`entity_sprites`] (the single-frame v0.5.0 map) empty.
    /// `render_indexed()` therefore behaves as if no entity art
    /// were loaded; call [`render_indexed_frame`] or use
    /// [`with_entities_from`] for a frame-0 render.
    ///
    /// Sprites that fail to decode are recorded in
    /// `entity_decode_failures`; their OJFF ids land in
    /// `missing_entity_ids`. A partial-decode (frame 0 OK,
    /// frame 5 fails) keeps the frames it did get; the
    /// `render_indexed_frame` cycle wraps at `frames.len()`.
    ///
    /// [`with_entities_from`]: RegionMap::with_entities_from
    /// [`entity_sprite_frames`]: RegionMap::entity_sprite_frames
    /// [`entity_sprites`]: RegionMap::entity_sprites
    /// [`render_indexed_frame`]: RegionMap::render_indexed_frame
    pub fn with_animated_entities_from(&mut self, entities_gff: &Gff) -> Result<()> {
        self.load_entities(entities_gff, |region, id, bytes, anchor| {
            let frames = decode_all_sprite_frames(id, bytes, anchor)?;
            region.entity_sprite_frames.insert(id, frames);
            Ok(())
        });
        Ok(())
    }

    /// Maximum frame count across every entity sprite loaded by
    /// [`with_animated_entities_from`]. The natural choice for
    /// `--frame-count` when the caller doesn't override it:
    /// renders enough frames to show every entity through at
    /// least one full cycle (entities with shorter cycles
    /// loop within the span).
    ///
    /// Returns 1 when no animated entities are loaded (the
    /// degenerate "still" case).
    ///
    /// [`with_animated_entities_from`]: RegionMap::with_animated_entities_from
    pub fn max_entity_frame_count(&self) -> usize {
        self.entity_sprite_frames
            .values()
            .map(|v| v.len())
            .max()
            .unwrap_or(1)
            .max(1)
    }

    /// Index `WALL` chunks from `walls_gff` for the wall sprite
    /// ids referenced by this region's `GMAP`. Each non-zero
    /// wall_index `w` in `gmap` resolves to
    /// `WALL[region_number * 100 + w - 1]`.
    ///
    /// On DS1 the canonical `walls_gff` is the sibling
    /// `GPLDATA.GFF` (664 WALL chunks at ids 100..4509). On DS2
    /// no WALL chunks have been observed in the GOG 1.10 corpus;
    /// passing any GFF without matching ids is harmless and
    /// leaves `walls` empty / `missing_wall_ids` filled.
    pub fn with_walls_from(&mut self, walls_gff: &Gff) -> Result<()> {
        let Some(ref gmap) = self.gmap else {
            return Ok(()); // no GMAP -> no walls to draw
        };
        let mut needed: BTreeSet<u8> = BTreeSet::new();
        for &b in gmap.iter() {
            let idx = b & GMAP_WALL_INDEX_MASK;
            if idx != 0 {
                needed.insert(idx);
            }
        }
        let mut missing: BTreeSet<i32> = BTreeSet::new();
        for wall_index in needed {
            let wall_id = self.region_number * 100 + wall_index as i32 - 1;
            let Some(chunk) = walls_gff.find(WALL_KIND, wall_id) else {
                missing.insert(wall_id);
                continue;
            };
            let bytes = walls_gff.read_chunk(chunk);
            match decode_sprite(wall_id, bytes, RowOrder::BottomUp) {
                Ok(sprite) => {
                    self.walls.insert(wall_id, sprite);
                }
                Err(failure) => {
                    self.wall_decode_failures.push(failure);
                    missing.insert(wall_id);
                }
            }
        }
        self.missing_wall_ids = missing.into_iter().collect();
        Ok(())
    }

    /// Render the background-tile layer (and wall layer, if
    /// `with_walls_from` populated any sprites) into a fresh
    /// palette-indexed buffer of size `REGION_PIXEL_WIDTH *
    /// REGION_PIXEL_HEIGHT`. Tiles referenced by id that don't
    /// exist in the GFF are drawn as palette index 0; walls are
    /// composited on top, with palette-index-0 wall pixels
    /// treated as transparent.
    ///
    /// Entities use the single-frame `entity_sprites` map
    /// populated by `with_entities_from`; the multi-frame map
    /// populated by `with_animated_entities_from` is ignored
    /// here so v0.5.0's frame-0 output remains byte-identical.
    /// Use [`render_indexed_frame`] to render an animated
    /// frame from the multi-frame map.
    ///
    /// [`render_indexed_frame`]: RegionMap::render_indexed_frame
    pub fn render_indexed(&self) -> Vec<u8> {
        self.render_layered(/* animated_frame */ None)
    }

    /// Render frame `frame_idx` of an animated region. Per-entity
    /// frame selected as `frame_idx %
    /// entity.frames.len()`; entities with only one frame are
    /// "still" at every frame.
    ///
    /// Requires [`with_animated_entities_from`] to have been
    /// called; an entity for which no frames were loaded is
    /// silently skipped (matches `render_indexed` behaviour
    /// when an OJFF didn't resolve).
    ///
    /// [`with_animated_entities_from`]: RegionMap::with_animated_entities_from
    pub fn render_indexed_frame(&self, frame_idx: usize) -> Vec<u8> {
        self.render_layered(Some(frame_idx))
    }

    /// Shared body for the single-frame and animated render
    /// paths. `animated_frame = None` matches v0.5.0 byte-for-
    /// byte; `animated_frame = Some(N)` picks per-entity frame
    /// `N % frames.len()` from `entity_sprite_frames` and
    /// falls back to `entity_sprites` for entities not present
    /// in the multi-frame map.
    fn render_layered(&self, animated_frame: Option<usize>) -> Vec<u8> {
        let mut out = vec![0u8; REGION_PIXEL_WIDTH * REGION_PIXEL_HEIGHT];
        // 1. Background tiles.
        for map_y in 0..REGION_TILE_HEIGHT {
            for map_x in 0..REGION_TILE_WIDTH {
                let tile_id = self.map[map_y * REGION_TILE_WIDTH + map_x] as i32;
                let Some(tile) = self.tiles.get(&tile_id) else {
                    continue;
                };
                let dst_x0 = map_x * TILE_PIXEL_SIZE;
                let dst_y0 = map_y * TILE_PIXEL_SIZE;
                for ty in 0..TILE_PIXEL_SIZE {
                    let src_row = ty * TILE_PIXEL_SIZE;
                    let dst_row = (dst_y0 + ty) * REGION_PIXEL_WIDTH + dst_x0;
                    out[dst_row..dst_row + TILE_PIXEL_SIZE]
                        .copy_from_slice(&tile.pixels[src_row..src_row + TILE_PIXEL_SIZE]);
                }
            }
        }
        // 2. Wall sprites (overlay; transparent at palette 0).
        if let Some(ref gmap) = self.gmap {
            for map_y in 0..REGION_TILE_HEIGHT {
                for map_x in 0..REGION_TILE_WIDTH {
                    let wall_index = gmap[map_y * REGION_TILE_WIDTH + map_x] & GMAP_WALL_INDEX_MASK;
                    if wall_index == 0 {
                        continue;
                    }
                    let wall_id = self.region_number * 100 + wall_index as i32 - 1;
                    let Some(sprite) = self.walls.get(&wall_id) else {
                        continue;
                    };
                    // Position: centered horizontally in the
                    // tile, bottom-aligned (the sprite's bottom
                    // edge sits at the tile's bottom edge).
                    // Per RegionTool.java:289-290.
                    let sprite_x = (map_x * TILE_PIXEL_SIZE) as i32 + 8 - (sprite.width as i32 / 2);
                    let sprite_y = (map_y * TILE_PIXEL_SIZE) as i32 + 16 - sprite.height as i32;
                    overlay_sprite(&mut out, sprite, sprite_x, sprite_y);
                }
            }
        }
        // 3. Entity sprites (top of stack; ETAB-defined NPCs,
        // props, trees, etc.). The game places a loaded region with
        // the object's own height and switches to the ETAB record's
        // once it animates (region-formats.md 3):
        //   x = etab.x - ojff.x_offset
        //   y = etab.y - ojff.y_offset - (ojff.z or etab.y_offset)
        for ent in &self.entities {
            let id = ent.ojff_id();
            let mut animated = false;
            let sprite = match animated_frame {
                Some(f) => self
                    .entity_sprite_frames
                    .get(&id)
                    .filter(|v| !v.is_empty())
                    .map(|frames| {
                        animated = f > 0 && frames.len() > 1;
                        &frames[f % frames.len()]
                    })
                    .or_else(|| self.entity_sprites.get(&id)),
                None => self.entity_sprites.get(&id),
            };
            let Some(sprite) = sprite else {
                continue;
            };
            let z = if animated {
                ent.y_offset
            } else {
                sprite.z_offset
            };
            let dst_x = ent.x as i32 - sprite.x_offset as i32;
            let dst_y = ent.y as i32 - sprite.y_offset as i32 - z as i32;
            if ent.mirrored {
                overlay_sprite_mirrored(&mut out, sprite, dst_x, dst_y);
            } else {
                overlay_sprite(&mut out, sprite, dst_x, dst_y);
            }
        }
        out
    }

    /// Write the rendered animation frame `frame_idx` to `path`,
    /// same encoder as `write_png` but using
    /// `render_indexed_frame(frame_idx)`.
    pub fn write_png_frame(&self, path: &Path, frame_idx: usize) -> Result<()> {
        self.write_png_frame_with_palette(path, frame_idx, &self.palette)
    }

    /// Like [`write_png_frame`], but encodes with an explicit
    /// palette instead of the region's own. The animated-palette
    /// path steps a [`PaletteCycle`] between frames and writes
    /// each frame with its rotated palette; the indexed pixel
    /// data is unchanged (palette cycling recolours, it does not
    /// re-index).
    ///
    /// [`write_png_frame`]: RegionMap::write_png_frame
    pub fn write_png_frame_with_palette(
        &self,
        path: &Path,
        frame_idx: usize,
        palette: &Palette,
    ) -> Result<()> {
        write_indexed_png(path, &self.render_indexed_frame(frame_idx), palette)
    }

    /// The composited region as RGB bytes (indexed render mapped
    /// through the region palette). The `--annotate` pass draws on
    /// this buffer in the binary.
    pub fn render_rgb(&self) -> Vec<u8> {
        let indexed = self.render_indexed();
        let rgb = self.palette.as_rgb_bytes();
        let mut out = Vec::with_capacity(indexed.len() * 3);
        for idx in indexed {
            let at = idx as usize * 3;
            out.extend_from_slice(&rgb[at..at + 3]);
        }
        out
    }

    /// Write the rendered region to a PNG file at `path`. Output is
    /// 8-bit palette-indexed, matching `image-extract`'s policy for
    /// the per-tile bitmaps.
    pub fn write_png(&self, path: &Path) -> Result<()> {
        write_indexed_png(path, &self.render_indexed(), &self.palette)
    }
}

/// Write a region-sized buffer of palette indices as an indexed PNG.
fn write_indexed_png(path: &Path, pixels: &[u8], palette: &Palette) -> Result<()> {
    let file = std::fs::File::create(path)?;
    let w = std::io::BufWriter::new(file);
    let mut encoder = png::Encoder::new(w, REGION_PIXEL_WIDTH as u32, REGION_PIXEL_HEIGHT as u32);
    encoder.set_color(png::ColorType::Indexed);
    encoder.set_depth(png::BitDepth::Eight);
    encoder.set_palette(palette.as_rgb_bytes().to_vec());
    let mut writer = encoder.write_header()?;
    writer.write_image_data(pixels)?;
    Ok(())
}

/// The palette DS1 loads for a region: the `PAL ` chunk in
/// `GPLDATA.GFF` whose id is the region number (DSUN.EXE file
/// 0x26EDB; docs/reference/dsun-exe-re.md 3.3). `None` when `region` is
/// not a DS1 region or has no such chunk.
pub fn ds1_region_palette(region: &Gff, gpldata: &Gff) -> Result<Option<Palette>> {
    let Some((_, number)) = read_first_with_id(region, RMAP_KIND) else {
        return Ok(None);
    };
    let Some(bytes) = gpldata.read(FourCC(*b"PAL "), number) else {
        return Ok(None);
    };
    Ok(Some(Palette::from_bytes(bytes)?))
}

/// Try to pull a `PAL ` / `CPAL` palette out of `gff` directly.
/// Mirrors `image-extract`'s default rule: prefer the lowest-id
/// `PAL `, then the lowest-id `CPAL`. Returns `None` if neither
/// chunk type appears.
pub fn inline_palette(gff: &Gff) -> Result<Option<Palette>> {
    let pal = lowest_id_chunk(gff, PAL_KIND).or_else(|| lowest_id_chunk(gff, CPAL_KIND));
    let Some(bytes) = pal else {
        return Ok(None);
    };
    let palette = Palette::from_bytes(bytes)?;
    Ok(Some(palette))
}

fn lowest_id_chunk(gff: &Gff, kind: FourCC) -> Option<&[u8]> {
    gff.chunks()
        .iter()
        .filter(|c| c.kind == kind)
        .min_by_key(|c| c.id)
        .map(|c| gff.read_chunk(c))
}

fn read_first(gff: &Gff, kind: FourCC) -> Option<&[u8]> {
    gff.chunks()
        .iter()
        .find(|c| c.kind == kind)
        .map(|c| gff.read_chunk(c))
}

fn read_first_with_id(gff: &Gff, kind: FourCC) -> Option<(&[u8], i32)> {
    gff.chunks()
        .iter()
        .find(|c| c.kind == kind)
        .map(|c| (gff.read_chunk(c), c.id))
}

/// Entity bitmaps are `BMP ` chunks, whose DS1-RLE rows are stored
/// top-down. `PLNR` and `PLAN` frames decode top-down either way.
const ENTITY_ROWS: RowOrder = RowOrder::TopDown;

/// Decode frame 0 of a wall or entity bitmap. Same format as `TILE`s,
/// but with variable dimensions: mirrors `decode_tile` without the
/// 16x16 size check.
fn decode_sprite(
    wall_id: i32,
    bytes: &[u8],
    rows: RowOrder,
) -> std::result::Result<WallSprite, TileDecodeFailure> {
    let fail = |reason: String| TileDecodeFailure {
        tile_id: wall_id,
        reason,
    };
    let bmp = Bitmap::from_bytes(bytes).map_err(|e| fail(format!("header: {e}")))?;
    if bmp.frame_count == 0 {
        return Err(fail("frame_count = 0".to_string()));
    }
    let frame = bmp
        .decode_frame_in(0, rows)
        .map_err(|e| fail(format!("frame 0: {e}")))?;
    Ok(WallSprite {
        width: frame.width,
        height: frame.height,
        pixels: frame.indices,
        x_offset: 0,
        y_offset: 0,
        z_offset: 0,
    })
}

/// Decode every frame of an entity's `BMP ` chunk into the
/// `WallSprite` shape, threading the OJFF anchor offsets onto
/// each frame. Per-frame decode failures are silently dropped:
/// returned vector contains only the successfully-decoded
/// frames. Returns the same hard error as `decode_sprite` if the
/// header itself fails (no bitmap at all) or no frame decodes.
fn decode_all_sprite_frames(
    wall_id: i32,
    bytes: &[u8],
    anchor: Anchor,
) -> std::result::Result<Vec<WallSprite>, TileDecodeFailure> {
    let fail = |reason: String| TileDecodeFailure {
        tile_id: wall_id,
        reason,
    };
    let bmp = Bitmap::from_bytes(bytes).map_err(|e| fail(format!("header: {e}")))?;
    if bmp.frame_count == 0 {
        return Err(fail("frame_count = 0".to_string()));
    }
    let mut frames = Vec::with_capacity(bmp.frame_count as usize);
    for frame_idx in 0..bmp.frame_count as usize {
        match bmp.decode_frame_in(frame_idx, ENTITY_ROWS) {
            Ok(frame) => frames.push(WallSprite {
                width: frame.width,
                height: frame.height,
                pixels: frame.indices,
                x_offset: anchor.x,
                y_offset: anchor.y,
                z_offset: anchor.z,
            }),
            Err(_) => {
                // Skip the bad frame; the cycle wraps without it.
            }
        }
    }
    if frames.is_empty() {
        return Err(fail("zero usable frames".to_string()));
    }
    Ok(frames)
}

/// Parse one region's `ETAB` chunk into a list of records. Each
/// record is 8 bytes (`RegionTool.java:300`-`317`):
///
/// | offset | type | field           |
/// |--------|------|-----------------|
/// | 0      | s16  | x               |
/// | 2      | s16  | y               |
/// | 4      | s8   | y_offset        |
/// | 5      | u8   | byte5 (bit 7 = mirrored) |
/// | 6      | s16  | ojff_number     |
fn parse_etab(bytes: &[u8]) -> Vec<EntityRecord> {
    let mut out = Vec::with_capacity(bytes.len() / 8);
    for chunk in bytes.as_chunks::<8>().0 {
        let x = i16::from_le_bytes([chunk[0], chunk[1]]);
        let y = i16::from_le_bytes([chunk[2], chunk[3]]);
        let y_offset = chunk[4] as i8;
        let mirrored = (chunk[5] & 0x80) != 0;
        let ojff_number = i16::from_le_bytes([chunk[6], chunk[7]]);
        out.push(EntityRecord {
            x,
            y,
            y_offset,
            mirrored,
            ojff_number,
        });
    }
    out
}

/// Parse an `OJFF` chunk's anchor metadata, per
/// `RegionTool.java:319`-`331`, and the height the game adds
/// (region-formats.md 3):
///
/// | offset | type | field    |
/// |--------|------|----------|
/// | 0x02   | s16  | x_offset |
/// | 0x04   | s16  | y_offset |
/// | 0x0A   | s8   | z_offset |
/// | 0x0C   | u16  | bmp_number |
fn parse_ojff(bytes: &[u8]) -> Option<Anchor> {
    if bytes.len() < 0x0E {
        return None;
    }
    Some(Anchor {
        bmp_number: u16::from_le_bytes([bytes[0x0C], bytes[0x0D]]),
        x: i16::from_le_bytes([bytes[0x02], bytes[0x03]]),
        y: i16::from_le_bytes([bytes[0x04], bytes[0x05]]),
        z: bytes[0x0A] as i8,
    })
}

/// Composite a sprite onto the rendered buffer at
/// `(dst_x, dst_y)`. Palette-index-0 pixels are skipped
/// (transparent). Coordinates can be negative or extend past the
/// image; out-of-bounds pixels are clipped.
fn overlay_sprite(buf: &mut [u8], sprite: &WallSprite, dst_x: i32, dst_y: i32) {
    let w = sprite.width as i32;
    let h = sprite.height as i32;
    for sy in 0..h {
        let dy = dst_y + sy;
        if dy < 0 || dy >= REGION_PIXEL_HEIGHT as i32 {
            continue;
        }
        for sx in 0..w {
            let dx = dst_x + sx;
            if dx < 0 || dx >= REGION_PIXEL_WIDTH as i32 {
                continue;
            }
            let value = sprite.pixels[(sy * w + sx) as usize];
            if value == 0 {
                continue; // transparent
            }
            buf[dy as usize * REGION_PIXEL_WIDTH + dx as usize] = value;
        }
    }
}

/// Like [`overlay_sprite`] but flips the sprite horizontally
/// during compositing. Per `RegionTool.java:346`: when
/// `etab.byte5 & 0x80` is set, the sprite is drawn mirrored.
fn overlay_sprite_mirrored(buf: &mut [u8], sprite: &WallSprite, dst_x: i32, dst_y: i32) {
    let w = sprite.width as i32;
    let h = sprite.height as i32;
    for sy in 0..h {
        let dy = dst_y + sy;
        if dy < 0 || dy >= REGION_PIXEL_HEIGHT as i32 {
            continue;
        }
        for sx in 0..w {
            let dx = dst_x + (w - 1 - sx);
            if dx < 0 || dx >= REGION_PIXEL_WIDTH as i32 {
                continue;
            }
            let value = sprite.pixels[(sy * w + sx) as usize];
            if value == 0 {
                continue;
            }
            buf[dy as usize * REGION_PIXEL_WIDTH + dx as usize] = value;
        }
    }
}

/// Decode one TILE chunk. Validates dimensions are 16x16 and that
/// the frame body fits. Any failure becomes a soft
/// [`TileDecodeFailure`] rather than an error: sentinel chunks
/// (e.g. DS2 RGN001's 15-byte TILE id=0) are normal corpus state.
fn decode_tile(tile_id: i32, bytes: &[u8]) -> std::result::Result<Tile, TileDecodeFailure> {
    let fail = |reason: String| TileDecodeFailure { tile_id, reason };
    let bmp = Bitmap::from_bytes(bytes).map_err(|e| fail(format!("header: {e}")))?;
    if bmp.frame_count == 0 {
        return Err(fail("frame_count = 0".to_string()));
    }
    let frame = bmp
        .decode_frame(0)
        .map_err(|e| fail(format!("frame 0: {e}")))?;
    if frame.width as usize != TILE_PIXEL_SIZE || frame.height as usize != TILE_PIXEL_SIZE {
        return Err(fail(format!(
            "expected 16x16, got {}x{}",
            frame.width, frame.height
        )));
    }
    let mut pixels = [0u8; TILE_PIXEL_SIZE * TILE_PIXEL_SIZE];
    pixels.copy_from_slice(&frame.indices);
    Ok(Tile { pixels })
}

#[cfg(test)]
mod tests {
    use super::*;
    use image_extract::Color;

    fn tiny_palette() -> Palette {
        // 256 distinct colors so test assertions can recognise
        // palette indices unambiguously. Channels are 8-bit here
        // since Palette stores post-multiplier values.
        let mut colors = [Color { r: 0, g: 0, b: 0 }; image_extract::PALETTE_SIZE];
        for (i, color) in colors.iter_mut().enumerate() {
            *color = Color {
                r: i as u8,
                g: i as u8,
                b: i as u8,
            };
        }
        Palette { colors }
    }

    fn solid_tile(idx: u8) -> Tile {
        Tile {
            pixels: [idx; TILE_PIXEL_SIZE * TILE_PIXEL_SIZE],
        }
    }

    fn empty_region(palette: Palette) -> RegionMap {
        RegionMap {
            map: vec![0u8; REGION_MAP_BYTES],
            used_map_kind: false,
            palette,
            tiles: BTreeMap::new(),
            missing_tile_byte_count: REGION_MAP_BYTES as u32,
            missing_tile_ids: vec![0],
            tile_decode_failures: vec![],
            gmap: None,
            region_number: 0,
            walls: BTreeMap::new(),
            missing_wall_ids: vec![],
            wall_decode_failures: vec![],
            entities: vec![],
            entity_sprites: BTreeMap::new(),
            entity_sprite_frames: BTreeMap::new(),
            missing_entity_ids: vec![],
            entity_decode_failures: vec![],
        }
    }

    /// A region GFF with a valid empty map, plus `extra` chunks.
    fn region_gff(map_id: i32, extra: &[(&[u8; 4], i32, Vec<u8>)]) -> Gff {
        let mut builder = gff_edit::GffBuilder::new();
        builder.add_chunk(RMAP_KIND, map_id, vec![0u8; REGION_MAP_BYTES]);
        for (kind, id, bytes) in extra {
            builder.add_chunk(FourCC(**kind), *id, bytes.clone());
        }
        Gff::from_bytes(builder.build().unwrap()).unwrap()
    }

    #[test]
    fn a_gmap_of_the_wrong_length_is_refused() {
        for len in [0, 10, REGION_MAP_BYTES - 1, REGION_MAP_BYTES + 1] {
            let gff = region_gff(2, &[(b"GMAP", 2, vec![1u8; len])]);
            match RegionMap::from_gff(&gff, tiny_palette()) {
                Err(RegionError::BadGmapLength { actual, .. }) => assert_eq!(actual, len),
                other => panic!("GMAP of {len} bytes: {:?}", other.err()),
            }
        }
        let gff = region_gff(2, &[(b"GMAP", 2, vec![1u8; REGION_MAP_BYTES])]);
        assert!(RegionMap::from_gff(&gff, tiny_palette()).is_ok());
    }

    #[test]
    fn a_region_number_past_the_wall_id_range_is_refused() {
        for id in [21_474_837, i32::MAX, i32::MIN] {
            let got = RegionMap::from_gff(&region_gff(id, &[]), tiny_palette());
            assert!(matches!(got, Err(RegionError::RegionNumber(n)) if n == id));
        }
        assert!(RegionMap::from_gff(&region_gff(21_474_836, &[]), tiny_palette()).is_ok());
    }

    /// One 8x2 frame, top row all 1 and bottom row all 2.
    fn entity_bitmap(encoding: &[u8; 4]) -> Vec<u8> {
        let mut frame = vec![8, 0, 2, 0];
        match encoding {
            // Two bits per pixel, high bits first, index a dictionary
            // of four. (Symbol 0 would start a run.)
            b"PLNR" => {
                frame.extend_from_slice(b"\0PLNR\x02\0\x01\x02\0\x55\x55\xaa\xaa");
            }
            _ => {
                let rows = image_extract::Frame {
                    width: 8,
                    height: 2,
                    frame_type: image_extract::FrameType::Ds1Rle,
                    indices: [[1u8; 8], [2u8; 8]].concat(),
                };
                return image_extract::encode_bitmap_rle_in(&[rows], RowOrder::TopDown).unwrap();
            }
        }
        let mut chunk = Vec::new();
        chunk.extend_from_slice(&(10 + frame.len() as u32).to_le_bytes());
        chunk.extend_from_slice(&1u16.to_le_bytes());
        chunk.extend_from_slice(&10u32.to_le_bytes());
        chunk.extend_from_slice(&frame);
        chunk
    }

    #[test]
    fn entities_draw_upright_in_every_encoding() {
        for encoding in [b"RLE ", b"PLNR"] {
            // ETAB: x=100, y=50, no flags, OJFF -7 (the sign is ignored).
            let mut etab = Vec::new();
            for v in [100i16, 50, 0, -7] {
                etab.extend_from_slice(&v.to_le_bytes());
            }
            let mut ojff = vec![0u8; 0x0E];
            ojff[0x0C] = 9; // BMP 9
            let gff = region_gff(
                2,
                &[
                    (b"ETAB", 2, etab),
                    (b"OJFF", 7, ojff),
                    (b"BMP ", 9, entity_bitmap(encoding)),
                ],
            );
            let mut still = RegionMap::from_gff(&gff, tiny_palette()).unwrap();
            still.with_entities_from(&gff).unwrap();
            let mut moving = RegionMap::from_gff(&gff, tiny_palette()).unwrap();
            moving.with_animated_entities_from(&gff).unwrap();
            for (name, image) in [
                ("still", still.render_indexed()),
                ("animated", moving.render_indexed_frame(0)),
            ] {
                let row = |y: usize| &image[y * REGION_PIXEL_WIDTH + 100..][..8];
                assert_eq!((row(50), row(51)), (&[1; 8][..], &[2; 8][..]), "{name}");
            }
            assert!(still.entity_decode_failures.is_empty());
        }
    }

    #[test]
    fn walls_sit_on_their_cell_and_keep_gaps_transparent() {
        // Region 2: GMAP wall index 5 is WALL 204; index 6 has no chunk
        // and index 7 a broken one. The high bits are not part of it.
        let mut gmap = vec![0u8; REGION_MAP_BYTES];
        gmap[3 * REGION_TILE_WIDTH + 4] = 0xE5;
        gmap[3 * REGION_TILE_WIDTH + 6] = 6;
        gmap[3 * REGION_TILE_WIDTH + 8] = 7;
        let wall = image_extract::Frame {
            width: 4,
            height: 2,
            frame_type: image_extract::FrameType::Ds1Rle,
            indices: vec![1, 0, 1, 1, 2, 2, 0, 2],
        };
        let wall = image_extract::encode_bitmap_rle_in(&[wall], RowOrder::BottomUp).unwrap();
        let gff = region_gff(
            2,
            &[
                (b"GMAP", 2, gmap),
                (b"WALL", 204, wall),
                (b"WALL", 206, vec![0; 6]),
            ],
        );
        let mut region = RegionMap::from_gff(&gff, tiny_palette()).unwrap();
        region.tiles.insert(0, solid_tile(9));
        region.with_walls_from(&gff).unwrap();
        assert_eq!(region.missing_wall_ids, [205, 206]);
        assert_eq!(region.wall_decode_failures.len(), 1);

        // Centred in cell (4, 3), bottom rows of the cell; index 0 lets
        // the tile through.
        let image = region.render_indexed();
        let mut want = vec![9u8; image.len()];
        let at = |y: usize| y * REGION_PIXEL_WIDTH + 4 * 16 + 8 - 2;
        want[at(62)..][..4].copy_from_slice(&[1, 9, 1, 1]);
        want[at(63)..][..4].copy_from_slice(&[2, 2, 9, 2]);
        assert!(image == want, "wall pixels are misplaced");
    }

    #[test]
    fn mirrored_and_animated_entities_composite_in_place() {
        // x=100, y=50, y_offset=3, flags 0x80 (mirrored), OJFF 7, whose
        // own offsets are (2, 1) and height 5. The height holds until
        // the entity animates; then the ETAB record's 3 replaces it.
        let mut etab = Vec::new();
        etab.extend_from_slice(&100i16.to_le_bytes());
        etab.extend_from_slice(&50i16.to_le_bytes());
        etab.extend_from_slice(&[3, 0x80]);
        etab.extend_from_slice(&7i16.to_le_bytes());
        let frame = |indices: [u8; 4]| image_extract::Frame {
            width: 4,
            height: 1,
            frame_type: image_extract::FrameType::Ds1Rle,
            indices: indices.to_vec(),
        };
        let bitmap = image_extract::encode_bitmap_rle_in(
            &[frame([1, 2, 0, 3]), frame([4, 5, 0, 6])],
            RowOrder::TopDown,
        )
        .unwrap();
        let mut ojff = vec![0u8; 0x0E];
        ojff[2] = 2; // x offset
        ojff[4] = 1; // y offset
        ojff[0x0A] = 5; // height
        ojff[0x0C] = 9;
        let gff = region_gff(
            2,
            &[(b"ETAB", 2, etab), (b"OJFF", 7, ojff), (b"BMP ", 9, bitmap)],
        );
        let mut region = RegionMap::from_gff(&gff, tiny_palette()).unwrap();
        region.tiles.insert(0, solid_tile(9));
        region.with_animated_entities_from(&gff).unwrap();
        for (index, (want, z)) in [([3, 9, 2, 1], 5), ([6, 9, 5, 4], 3), ([3, 9, 2, 1], 3)]
            .iter()
            .enumerate()
        {
            let image = region.render_indexed_frame(index);
            let start = (50 - 1 - z) * REGION_PIXEL_WIDTH + 100 - 2;
            assert_eq!(image[start..][..4], *want, "frame {index}");
            assert_eq!(image.iter().filter(|&&p| p != 9).count(), 3);
        }
        // A still render shows the region as loaded.
        region.with_entities_from(&gff).unwrap();
        let image = region.render_indexed();
        let start = (50 - 1 - 5) * REGION_PIXEL_WIDTH + 100 - 2;
        assert_eq!(image[start..][..4], [3, 9, 2, 1]);
    }

    #[test]
    fn ds1_regions_use_the_palette_with_their_number() {
        let pal = |v: u8| vec![v; image_extract::PALETTE_CHUNK_LEN];
        let mut b = gff_edit::GffBuilder::new();
        b.add_chunk(FourCC(*b"PAL "), 2, pal(1));
        b.add_chunk(FourCC(*b"PAL "), 42, pal(2));
        let gpldata = Gff::from_bytes(b.build().unwrap()).unwrap();
        let want = Palette::from_bytes(&pal(2)).unwrap();
        let got = ds1_region_palette(&region_gff(42, &[]), &gpldata).unwrap();
        assert_eq!(got.unwrap().colors, want.colors);
        let none = ds1_region_palette(&region_gff(255, &[]), &gpldata).unwrap();
        assert!(none.is_none());
    }

    #[test]
    fn unresolved_entities_are_recorded_not_fatal() {
        let mut etab = Vec::new();
        for id in [1i16, 2, 3, 4] {
            for v in [0i16, 0, 0, id] {
                etab.extend_from_slice(&v.to_le_bytes());
            }
        }
        let mut no_bitmap = vec![0u8; 0x0E];
        no_bitmap[0x0C] = 50;
        let mut bad_bitmap = no_bitmap.clone();
        bad_bitmap[0x0C] = 51;
        let gff = region_gff(
            2,
            &[
                (b"ETAB", 2, etab),
                (b"OJFF", 2, vec![0; 3]),
                (b"OJFF", 3, no_bitmap),
                (b"OJFF", 4, bad_bitmap),
                (b"BMP ", 51, vec![0; 6]),
            ],
        );
        let mut region = RegionMap::from_gff(&gff, tiny_palette()).unwrap();
        region.with_entities_from(&gff).unwrap();
        assert_eq!(region.missing_entity_ids, [1, 2, 3, 4]);
        let failed: Vec<i32> = region
            .entity_decode_failures
            .iter()
            .map(|f| f.tile_id)
            .collect();
        assert_eq!(failed, [2, 3, 4]);
        assert_eq!(region.entity_sprite_count(), 0);
    }

    #[test]
    fn region_dims_match_regiontool_constants() {
        assert_eq!(REGION_TILE_WIDTH, 128);
        assert_eq!(REGION_TILE_HEIGHT, 98);
        assert_eq!(TILE_PIXEL_SIZE, 16);
        assert_eq!(REGION_PIXEL_WIDTH, 2048);
        assert_eq!(REGION_PIXEL_HEIGHT, 1568);
        assert_eq!(REGION_MAP_BYTES, 12_544);
    }

    #[test]
    fn render_indexed_returns_full_image() {
        let r = empty_region(tiny_palette());
        let buf = r.render_indexed();
        assert_eq!(buf.len(), REGION_PIXEL_WIDTH * REGION_PIXEL_HEIGHT);
        // No tiles available, so every pixel stays at palette 0.
        assert!(buf.iter().all(|&b| b == 0));
    }

    #[test]
    fn missing_tile_cells_stay_at_palette_zero() {
        let mut r = empty_region(tiny_palette());
        // Plant a non-zero tile id at (0, 0) that doesn't exist.
        r.map[0] = 42;
        let buf = r.render_indexed();
        // Top-left 16x16 should still be zeros.
        for ty in 0..TILE_PIXEL_SIZE {
            for tx in 0..TILE_PIXEL_SIZE {
                assert_eq!(buf[ty * REGION_PIXEL_WIDTH + tx], 0, "({tx},{ty})");
            }
        }
    }

    #[test]
    fn present_tile_paints_its_cell_only() {
        let mut r = empty_region(tiny_palette());
        r.tiles.insert(7, solid_tile(99));
        r.map[0] = 7; // top-left cell now points at tile 7
        let buf = r.render_indexed();
        // Cell (0, 0) is solid palette 99.
        for ty in 0..TILE_PIXEL_SIZE {
            for tx in 0..TILE_PIXEL_SIZE {
                assert_eq!(buf[ty * REGION_PIXEL_WIDTH + tx], 99);
            }
        }
        // Cell (1, 0) is untouched (palette 0).
        assert_eq!(buf[TILE_PIXEL_SIZE], 0);
        // Cell (0, 1) is untouched.
        assert_eq!(buf[TILE_PIXEL_SIZE * REGION_PIXEL_WIDTH], 0);
    }

    #[test]
    fn decode_tile_rejects_short_chunk_softly() {
        // 5 bytes is well below the 6-byte header threshold; the
        // helper should yield a TileDecodeFailure, not panic.
        let result = decode_tile(99, &[0, 0, 0, 0, 0]);
        assert!(result.is_err());
        let failure = result.unwrap_err();
        assert_eq!(failure.tile_id, 99);
        assert!(failure.reason.starts_with("header:"));
    }

    #[test]
    fn tile_rows_align_top_down() {
        // Build a tile whose 16 rows are 0, 1, 2, ..., 15. Placing
        // it at map cell (0, 0) should produce rows of 0..=15 in
        // pixel y = 0..=15 of the rendered image.
        let mut pixels = [0u8; TILE_PIXEL_SIZE * TILE_PIXEL_SIZE];
        for ty in 0..TILE_PIXEL_SIZE {
            for tx in 0..TILE_PIXEL_SIZE {
                pixels[ty * TILE_PIXEL_SIZE + tx] = ty as u8;
            }
        }
        let mut r = empty_region(tiny_palette());
        r.tiles.insert(3, Tile { pixels });
        r.map[0] = 3;
        let buf = r.render_indexed();
        for ty in 0..TILE_PIXEL_SIZE {
            assert_eq!(buf[ty * REGION_PIXEL_WIDTH], ty as u8, "row {ty}");
        }
    }

    // ---- VGA colour-cycle mechanism (docs/reference/dsun-exe-re.md 4.5.5-4.5.6)

    fn greyscale_palette() -> Palette {
        let mut colors = [Color { r: 0, g: 0, b: 0 }; image_extract::PALETTE_SIZE];
        for (i, color) in colors.iter_mut().enumerate() {
            *color = Color {
                r: i as u8,
                g: i as u8,
                b: i as u8,
            };
        }
        Palette { colors }
    }

    fn one_record_cycle(first: u8, count: u8, delay: u16) -> PaletteCycle {
        let mut records = [CycleRecord {
            flags: 0,
            reload: 0,
            counter: 0,
            first: 0,
            count: 0,
        }; CYCLE_SLOTS];
        records[0] = CycleRecord {
            flags: 0b11,
            reload: delay,
            counter: delay,
            first,
            count,
        };
        PaletteCycle { records }
    }

    #[test]
    fn ds1_boot_defaults_match_the_decoded_registration() {
        let cycle = PaletteCycle::ds1_boot_defaults();
        for (slot, first, count) in [(0usize, 1u8, 5u8), (1, 6, 5), (2, 11, 5), (3, 240, 9)] {
            let rec = cycle.records[slot];
            assert!(rec.is_active(), "slot {slot} should be armed");
            assert_eq!(rec.reload, 2, "slot {slot} delay");
            assert_eq!(rec.counter, 2, "slot {slot} initial counter");
            assert_eq!(rec.first, first, "slot {slot} first");
            assert_eq!(rec.count, count, "slot {slot} count");
        }
        for (slot, rec) in cycle.records.iter().enumerate().skip(4) {
            assert!(!rec.is_active(), "slot {slot} unarmed");
        }
        // Slowest range: 9 colours x delay 2 = 18 ticks per rotation.
        assert_eq!(cycle.period(), 18);
    }

    #[test]
    fn rotate_range_shifts_toward_higher_indices() {
        let mut pal = greyscale_palette();
        let original = pal.clone();
        rotate_palette_range(&mut pal, 1, 5);
        // colours[1] receives the old colours[5]; the rest shift up.
        assert_eq!(pal.colors[1], original.colors[5]);
        assert_eq!(pal.colors[2], original.colors[1]);
        assert_eq!(pal.colors[3], original.colors[2]);
        assert_eq!(pal.colors[4], original.colors[3]);
        assert_eq!(pal.colors[5], original.colors[4]);
        // Outside the range: untouched.
        assert_eq!(pal.colors[0], original.colors[0]);
        assert_eq!(pal.colors[6], original.colors[6]);
    }

    #[test]
    fn rotate_range_is_identity_below_two_colours() {
        let mut pal = greyscale_palette();
        let original = pal.clone();
        rotate_palette_range(&mut pal, 10, 1);
        rotate_palette_range(&mut pal, 10, 0);
        assert_eq!(pal.colors, original.colors);
    }

    #[test]
    fn tick_fires_every_delay_ticks_until_full_rotation() {
        let mut pal = greyscale_palette();
        let original = pal.clone();
        let mut cycle = one_record_cycle(1, 3, 2);
        cycle.tick(&mut pal); // counter 2 -> 1: no fire yet
        assert_eq!(pal.colors[1], original.colors[1]);
        cycle.tick(&mut pal); // counter 1 -> 0: fire, reload to 2
        assert_eq!(pal.colors[1], original.colors[3]);
        assert_eq!(pal.colors[2], original.colors[1]);
        assert_eq!(pal.colors[3], original.colors[2]);
        assert_eq!(cycle.records[0].counter, 2);
        // Two more rotations (4 ticks) bring the range back around.
        for _ in 0..4 {
            cycle.tick(&mut pal);
        }
        assert_eq!(pal.colors, original.colors);
    }

    #[test]
    fn inactive_records_never_fire() {
        let mut pal = greyscale_palette();
        let original = pal.clone();
        let mut cycle = one_record_cycle(1, 3, 2);
        for half_armed in [0b01u16, 0b10, 0b00] {
            cycle.records[0].flags = half_armed;
            for _ in 0..4 {
                cycle.tick(&mut pal);
            }
        }
        assert_eq!(pal.colors, original.colors);
    }

    #[test]
    fn period_matches_slowest_active_range() {
        // 5-colour ranges at delay 2 -> 10; the 9-colour range -> 18.
        assert_eq!(PaletteCycle::ds1_boot_defaults().period(), 18);
        assert_eq!(one_record_cycle(1, 5, 2).period(), 10);
        // Nothing active: degenerate 1.
        assert_eq!(
            PaletteCycle {
                records: [CycleRecord {
                    flags: 0,
                    reload: 0,
                    counter: 0,
                    first: 0,
                    count: 0,
                }; CYCLE_SLOTS]
            }
            .period(),
            1
        );
    }

    #[test]
    fn png_frame_encodes_the_given_palette() {
        // The animated-palette path relies on per-frame palettes
        // landing in the PNG PLTE chunk, not the region's own.
        let region = empty_region(greyscale_palette());
        let mut rotated = greyscale_palette();
        rotate_palette_range(&mut rotated, 1, 5);
        let dir =
            std::env::temp_dir().join(format!("region-render-paltest-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        for (name, palette) in [("plain", greyscale_palette()), ("rotated", rotated)] {
            let path = dir.join(format!("{name}.png"));
            region
                .write_png_frame_with_palette(&path, 0, &palette)
                .unwrap();
            let file = std::io::BufReader::new(std::fs::File::open(&path).unwrap());
            let reader = png::Decoder::new(file).read_info().unwrap();
            assert_eq!(
                reader.info().palette.as_deref(),
                Some(palette.as_rgb_bytes().as_slice())
            );
        }
        std::fs::remove_dir_all(&dir).ok();
    }
}
