//! Debug overlays on the RGB render: GMAP flags, and the move and door
//! triggers a region's scripts register.
//!
//! The idea and the trigger operand layouts follow
//! `CalvinRodo/yuan-ti` `src/region_debug.py` (MIT). The GMAP flag
//! meanings are in docs/reference/exploration-flow.md §2 and §4.

use crate::{
    ETAB_KIND, GMAP_KIND, MAP_KIND, REGION_PIXEL_HEIGHT, REGION_PIXEL_WIDTH, REGION_TILE_WIDTH,
    RMAP_KIND, TILE_PIXEL_SIZE as TILE,
};
use gff_edit::{FourCC, Gff};
use gpl_disasm::{Expression, disassemble, literal_target};
use std::collections::BTreeSet;

/// GMAP bit: something stands here.
pub const GMAP_OCCUPIED: u8 = 0x20;
/// GMAP bit: movement is blocked.
pub const GMAP_BLOCKED: u8 = 0x40;
/// GMAP bit: line of sight is blocked.
pub const GMAP_BLOCKS_SIGHT: u8 = 0x80;

const W: i32 = REGION_PIXEL_WIDTH as i32;
const H: i32 = REGION_PIXEL_HEIGHT as i32;

/// Shade the flagged cells of `gmap` on a region-sized RGB image: blue
/// for blocked, green for blocked sight, red for occupied, mixed when a
/// cell has several flags. Blue and green show best on the games' red
/// and brown ground.
pub fn draw_gmap(image: &mut [u8], gmap: &[u8]) {
    for (cell, &flags) in gmap.iter().enumerate() {
        let tint = [GMAP_OCCUPIED, GMAP_BLOCKS_SIGHT, GMAP_BLOCKED]
            .map(|bit| if flags & bit != 0 { 255u16 } else { 0 });
        if tint == [0; 3] {
            continue;
        }
        let (x, y) = (
            cell % REGION_TILE_WIDTH * TILE,
            cell / REGION_TILE_WIDTH * TILE,
        );
        for row in y..y + TILE {
            let at = (row * REGION_PIXEL_WIDTH + x) * 3;
            for pixel in image[at..at + TILE * 3].as_chunks_mut::<3>().0 {
                for (channel, tint) in pixel.iter_mut().zip(tint) {
                    *channel = ((*channel as u16 * 3 + tint * 2) / 5) as u8;
                }
            }
        }
    }
}

/// A move or door trigger, in map cells.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Trigger {
    /// Set off by a door there, not by walking there.
    pub door: bool,
    pub x: i64,
    pub y: i64,
    pub width: i64,
    pub height: i64,
    /// The `GPL ` chunk and offset it runs.
    pub handler_chunk: i64,
    pub handler_offset: i64,
    /// The chunk and offset that register it.
    pub source: (FourCC, i32, usize),
}

/// What [`find_triggers`] found.
#[derive(Debug, Default)]
pub struct TriggerScan {
    pub triggers: Vec<Trigger>,
    /// Triggers and calls that are not on the map, and why.
    pub skipped: Vec<String>,
}

/// The region number of a region file, which is also the number of its
/// `MAS ` script. Taken from the map chunk that
/// [`RegionMap`](crate::RegionMap) draws; `GMAP` and `ETAB` carry the
/// same number and are asked only without one.
pub fn region_number(region: &Gff) -> Option<i32> {
    [MAP_KIND, RMAP_KIND, GMAP_KIND, ETAB_KIND]
        .into_iter()
        .find_map(|kind| region.chunks().iter().find(|c| c.kind == kind))
        .map(|c| c.id)
}

/// Collect the move and door triggers registered by `region`'s `MAS `
/// script and the `GPL ` chunks it calls, directly or not. The scan is
/// static: conditions around a trigger are not evaluated.
pub fn find_triggers(gpldata: &Gff, region: i32) -> TriggerScan {
    let mut scan = TriggerScan::default();
    let mut pending = vec![(FourCC(*b"MAS "), region)];
    let mut seen = BTreeSet::new();
    while let Some((kind, id)) = pending.pop() {
        if !seen.insert((kind.0, id)) {
            continue;
        }
        let Some(chunk) = gpldata.read(kind, id) else {
            scan.skipped.push(format!("{kind}{id}: no such script"));
            continue;
        };
        let script = disassemble(chunk);
        for instr in &script.instructions {
            let here = format!("{kind}{id} @{:#06x}", instr.offset);
            if instr.best_effort {
                scan.skipped.push(format!(
                    "{here}: not decoded, nor is the rest of the script"
                ));
                break;
            }
            let number = |i: usize| {
                instr
                    .params
                    .get(i)
                    .and_then(|p: &Vec<Expression>| literal_target(p))
            };
            let (door, is_box) = match instr.opcode {
                0x68 => (false, false),
                0x69 => (true, false),
                0x6A => (false, true),
                0x6B => (true, true),
                0x14 => {
                    match number(1).and_then(|id| i32::try_from(id).ok()) {
                        Some(id) => pending.push((FourCC(*b"GPL "), id)),
                        None => scan
                            .skipped
                            .push(format!("{here}: calls a computed script")),
                    }
                    continue;
                }
                _ => continue,
            };
            let trigger = (|| {
                let (width, height, handler) = if is_box {
                    (number(2)?, number(3)?, 4)
                } else {
                    (1, 1, 2)
                };
                Some(Trigger {
                    door,
                    x: number(0)?,
                    y: number(1)?,
                    width,
                    height,
                    handler_offset: number(handler)?,
                    handler_chunk: number(handler + 1)?,
                    source: (kind, id, instr.offset),
                })
            })();
            match trigger {
                Some(t) => scan.triggers.push(t),
                None => scan.skipped.push(format!(
                    "{here}: trigger with a computed position or handler"
                )),
            }
        }
    }
    scan
}

/// Outline each trigger (green for move, orange for door) and label it
/// with its handler as `chunk@offset`, the offset in hex.
pub fn draw_triggers(image: &mut [u8], triggers: &[Trigger]) {
    let tile = TILE as i64;
    for t in triggers {
        let colour = if t.door { [255, 160, 0] } else { [0, 255, 0] };
        // Clamped to just off the map, so a wild size costs nothing.
        let edge = |cells: i64, max: i32| cells.saturating_mul(tile).clamp(-2, max as i64 + 2);
        let (x0, y0) = (edge(t.x, W), edge(t.y, H));
        let (x1, y1) = (
            edge(t.x.saturating_add(t.width), W),
            edge(t.y.saturating_add(t.height), H),
        );
        for y in y0..y1 {
            for x in x0..x1 {
                if x < x0 + 2 || y < y0 + 2 || x >= x1 - 2 || y >= y1 - 2 {
                    put(image, x as i32, y as i32, colour);
                }
            }
        }
    }
    // Labels after every outline, and never on top of each other: some
    // boxes are registered several times with different handlers.
    let mut used: Vec<(i32, i32, i32)> = Vec::new();
    for t in triggers {
        let text = format!("{}@{:04X}", t.handler_chunk, t.handler_offset);
        let width = text.len() as i32 * 4 + 1;
        let place = |cell: i64, max: i32| {
            (cell.saturating_mul(tile).saturating_add(2)).clamp(0, max as i64) as i32
        };
        let x = place(t.x, W - width);
        let y = place(t.y, H - 7);
        let free = |y: &i32| {
            used.iter()
                .all(|&(ux, uy, uw)| x >= ux + uw || ux >= x + width || (y - uy).abs() >= 7)
        };
        let down = (y..=H - 7).step_by(7);
        let up = (0..=y).rev().step_by(7);
        let y = down.chain(up).find(free).unwrap_or(y);
        used.push((x, y, width));
        for dy in 0..7 {
            for dx in 0..width {
                put(image, x + dx, y + dy, [0, 0, 0]);
            }
        }
        draw_text(image, x + 1, y + 1, &text);
    }
}

fn put(image: &mut [u8], x: i32, y: i32, colour: [u8; 3]) {
    if (0..W).contains(&x) && (0..H).contains(&y) {
        let at = (y * W + x) as usize * 3;
        image[at..at + 3].copy_from_slice(&colour);
    }
}

/// The 3x5 glyph of a hex digit, `@` or `-`: rows from the top, the
/// left pixel in the high bit of each.
fn glyph(c: char) -> u16 {
    match c {
        '0' => 0b010_101_101_101_010,
        '1' => 0b010_110_010_010_111,
        '2' => 0b111_001_010_100_111,
        '3' => 0b111_001_010_001_111,
        '4' => 0b101_101_111_001_001,
        '5' => 0b111_100_111_001_111,
        '6' => 0b111_100_111_101_111,
        '7' => 0b111_001_010_010_010,
        '8' => 0b111_101_010_101_111,
        '9' => 0b111_101_111_001_111,
        'A' => 0b010_101_111_101_101,
        'B' => 0b110_101_110_101_110,
        'C' => 0b011_100_100_100_011,
        'D' => 0b110_101_101_101_110,
        'E' => 0b111_100_110_100_111,
        'F' => 0b111_100_110_100_100,
        '@' => 0b010_101_111_100_011,
        '-' => 0b000_000_111_000_000,
        _ => 0,
    }
}

/// Write `text` in white with its top-left pixel at (`x`, `y`), in a
/// 3x5 font that has hex digits, `@` and `-`.
pub fn draw_text(image: &mut [u8], x: i32, y: i32, text: &str) {
    for (c, x) in text.chars().zip((x..).step_by(4)) {
        for bit in 0..15 {
            if glyph(c) & (1 << (14 - bit)) != 0 {
                put(image, x + bit % 3, y + bit / 3, [255; 3]);
            }
        }
    }
}

/// [`draw_text`] with a one-pixel black outline, for text that has no
/// box behind it.
pub fn draw_outlined_text(image: &mut [u8], x: i32, y: i32, text: &str) {
    for (c, x) in text.chars().zip((x..).step_by(4)) {
        for bit in 0..15 {
            if glyph(c) & (1 << (14 - bit)) != 0 {
                for (dx, dy) in (-1..=1).flat_map(|dy| (-1..=1).map(move |dx| (dx, dy))) {
                    put(image, x + bit % 3 + dx, y + bit / 3 + dy, [0; 3]);
                }
            }
        }
    }
    draw_text(image, x, y, text);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::REGION_TILE_HEIGHT;
    use gff_edit::GffBuilder;
    use gpl_disasm::GPL_GNUM;

    fn blank() -> Vec<u8> {
        vec![100; REGION_PIXEL_WIDTH * REGION_PIXEL_HEIGHT * 3]
    }

    fn pixel(image: &[u8], x: usize, y: usize) -> [u8; 3] {
        let at = (y * REGION_PIXEL_WIDTH + x) * 3;
        image[at..at + 3].try_into().unwrap()
    }

    #[test]
    fn gmap_flags_tint_their_own_cell() {
        let mut gmap = vec![0u8; REGION_TILE_WIDTH * REGION_TILE_HEIGHT];
        gmap[0] = 0x1F; // a wall index is not a flag
        gmap[1] = GMAP_BLOCKED;
        gmap[REGION_TILE_WIDTH] = GMAP_OCCUPIED | 3;
        *gmap.last_mut().unwrap() = GMAP_BLOCKED | GMAP_BLOCKS_SIGHT;
        let mut image = blank();
        draw_gmap(&mut image, &gmap);
        assert_eq!(pixel(&image, 15, 0), [100; 3]);
        assert_eq!(pixel(&image, 16, 0), [60, 60, 162]);
        assert_eq!(pixel(&image, 31, 15), [60, 60, 162]);
        assert_eq!(pixel(&image, 32, 0), [100; 3]);
        assert_eq!(pixel(&image, 0, 16), [162, 60, 60]);
        let (w, h) = (REGION_PIXEL_WIDTH, REGION_PIXEL_HEIGHT);
        assert_eq!(pixel(&image, w - 1, h - 1), [60, 162, 162]);
    }

    /// One byte operand per value.
    fn op(opcode: u8, args: &[u8]) -> Vec<u8> {
        let mut out = vec![opcode];
        out.extend(args.iter().flat_map(|&a| [0, a]));
        out
    }

    #[test]
    fn triggers_come_from_the_region_script_and_the_scripts_it_calls() {
        let mut b = GffBuilder::new();
        let mas = [
            op(0x6A, &[2, 3, 4, 5, 0x21, 7, 0]),
            op(0x14, &[0, 9]),
            op(0x14, &[0, 8]),
        ];
        b.add_chunk(FourCC(*b"MAS "), 6, mas.concat());
        // Calls itself, and registers one of each other kind, the last
        // at a place read from a variable.
        let gpl = [
            op(0x14, &[0, 9]),
            op(0x68, &[1, 2, 0x30, 7, 0]),
            op(0x69, &[3, 4, 0x31, 7, 0]),
            op(0x6B, &[5, 6, 7, 8, 0x32, 7, 0]),
            vec![0x68, GPL_GNUM | 0x80, 1, 0, 1, 0, 2, 0, 3, 0, 4],
        ];
        b.add_chunk(FourCC(*b"GPL "), 9, gpl.concat());
        // Not called, so not part of this region.
        b.add_chunk(FourCC(*b"GPL "), 10, op(0x68, &[1, 2, 3, 4, 0]));
        let gff = Gff::from_bytes(b.build().unwrap()).unwrap();
        let mut scan = find_triggers(&gff, 6);
        scan.triggers.sort_by_key(|t| t.x);
        let got: Vec<_> = scan
            .triggers
            .iter()
            .map(|t| {
                (
                    (t.door, t.x, t.y, t.width, t.height),
                    (t.handler_chunk, t.handler_offset, t.source.1),
                )
            })
            .collect();
        assert_eq!(
            got,
            [
                ((false, 1, 2, 1, 1), (7, 0x30, 9)),
                ((false, 2, 3, 4, 5), (7, 0x21, 6)),
                ((true, 3, 4, 1, 1), (7, 0x31, 9)),
                ((true, 5, 6, 7, 8), (7, 0x32, 9)),
            ]
        );
        assert_eq!(scan.skipped.len(), 2, "{:?}", scan.skipped);
        assert!(scan.skipped.iter().any(|s| s.contains("computed")));
        assert!(scan.skipped.iter().any(|s| s == "GPL 8: no such script"));
        assert_eq!(find_triggers(&gff, 5).skipped, ["MAS 5: no such script"]);
    }

    fn trigger(door: bool, [x, y, width, height]: [i64; 4]) -> Trigger {
        Trigger {
            door,
            x,
            y,
            width,
            height,
            handler_chunk: 7,
            handler_offset: 0x1F,
            source: (FourCC(*b"MAS "), 6, 0),
        }
    }

    #[test]
    fn triggers_are_outlined_and_labelled() {
        let mut image = blank();
        draw_triggers(
            &mut image,
            &[
                trigger(false, [2, 3, 4, 5]),
                trigger(false, [2, 3, 4, 5]),
                trigger(true, [20, 20, 1, 1]),
            ],
        );
        assert_eq!(pixel(&image, 32, 48), [0, 255, 0]);
        assert_eq!(pixel(&image, 95, 127), [0, 255, 0]);
        assert_eq!(pixel(&image, 96, 127), [100; 3]);
        assert_eq!(pixel(&image, 31, 48), [100; 3]);
        assert_eq!(pixel(&image, 60, 100), [100; 3], "the inside stays visible");
        assert_eq!(pixel(&image, 320, 335), [255, 160, 0]);
        // `7@001F`, and the second one under the first. The 7 has a
        // full top row.
        for y in [51, 58] {
            assert_eq!(pixel(&image, 34, y), [0; 3]);
            assert_eq!(pixel(&image, 35, y), [255; 3]);
            assert_eq!(pixel(&image, 37, y), [255; 3]);
        }
    }

    #[test]
    fn outlined_text_has_a_black_edge() {
        let mut image = blank();
        draw_outlined_text(&mut image, 10, 10, "11");
        // The top of a 1 is `.X.`, its bottom row `XXX`.
        assert_eq!(pixel(&image, 11, 10), [255; 3]);
        assert_eq!(pixel(&image, 11, 9), [0; 3]);
        assert_eq!(pixel(&image, 13, 14), [0; 3], "between the digits");
        assert_eq!(pixel(&image, 14, 14), [255; 3], "over the first one's edge");
        assert_eq!(pixel(&image, 11, 8), [100; 3]);
        draw_outlined_text(&mut image, -2, -2, "8");
        draw_outlined_text(&mut image, W - 1, H - 1, "8");
    }

    #[test]
    fn a_trigger_off_the_map_is_clipped() {
        let mut image = blank();
        let far = i64::from(i32::MAX);
        let boxes = [
            [-3, -3, 2, 2],
            [-1, 40, 2, 1],
            [127, 97, 9, 9],
            [far, far, far, far],
            [-far, 5, far, 1],
            [5, 5, 0, -4],
        ];
        draw_triggers(&mut image, &boxes.map(|b| trigger(false, b)));
        let (w, h) = (REGION_PIXEL_WIDTH, REGION_PIXEL_HEIGHT);
        assert_eq!(pixel(&image, w - 16, h - 16), [0, 255, 0]);
        assert_eq!(pixel(&image, 15, 640), [0, 255, 0]);
        assert_eq!(
            pixel(&image, w - 1, 640),
            [100; 3],
            "no wrap to the row above"
        );
    }
}
