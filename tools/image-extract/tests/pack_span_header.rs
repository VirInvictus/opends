//! Span-header pixel counts and split limits (2026-12-19, issue
//! #51): the DS1 RLE span header's third byte is the span's
//! decoded pixel count (the engine's clipping loop reads it, so a
//! zero there renders as coloured noise in the original game), and
//! spans must split before exceeding 255 decoded pixels as well as
//! the 255-byte payload cap. Also the row-order fix from the same
//! runtime session: UI chunk classes (`BMP `/`PORT`/`ICON`) store
//! `row_num` as a top-down screen offset, world classes
//! (`TILE`/`OMAP`/`BMAP`) bottom-up.

use image_extract::{Bitmap, Frame, FrameType, RowOrder, encode_bitmap_rle, encode_bitmap_rle_in};

fn frame(width: u16, height: u16) -> Frame {
    Frame {
        width,
        height,
        frame_type: FrameType::Ds1Rle,
        indices: vec![0u8; width as usize * height as usize],
    }
}

struct Span {
    startx: usize,
    last: bool,
    pixel_count: u8,
    payload: Vec<u8>,
}

/// Walk the first frame's stored rows out of an encoded bitmap
/// chunk: `u32 chunk_size + u16 frame_count + u32 frame offset`
/// header, then `u16 w + u16 h`, then per row a row-number byte
/// and its span stream, terminated by the `0xFF` row marker.
fn first_frame_rows(chunk: &[u8]) -> Vec<(usize, Vec<Span>)> {
    let body = &chunk[10..];
    let mut i = 4; // skip w/h
    let mut rows = Vec::new();
    loop {
        let row_num = body[i] as usize;
        i += 1;
        if row_num == 0xFF {
            break;
        }
        let mut spans = Vec::new();
        loop {
            let startx = body[i] as usize;
            let flags = body[i + 1];
            let pixel_count = body[i + 2];
            let payload_len = body[i + 3] as usize;
            let payload = body[i + 4..i + 4 + payload_len].to_vec();
            i += 4 + payload_len;
            spans.push(Span {
                startx: if flags & 0x01 != 0 {
                    startx + 256
                } else {
                    startx
                },
                last: flags & 0x80 != 0,
                pixel_count,
                payload,
            });
            if flags & 0x80 != 0 {
                break;
            }
        }
        rows.push((row_num, spans));
    }
    rows
}

#[test]
fn span_header_carries_decoded_pixel_count() {
    // One live row of four distinct pixels: a single direct code
    // covering 4 pixels, so the header count must read 4 (it was
    // written as 0 before #51).
    let mut f = frame(4, 2);
    for (x, p) in f.indices.iter_mut().take(4).enumerate() {
        *p = x as u8 + 1;
    }
    let chunk = encode_bitmap_rle(&[f]).expect("encode");
    let rows = first_frame_rows(&chunk);
    assert_eq!(rows.len(), 1, "only the live row is stored");
    let spans = &rows[0].1;
    assert_eq!(spans.len(), 1);
    assert_eq!(spans[0].pixel_count, 4);
    assert_eq!(spans[0].payload[0] & 0x01, 0, "direct code form");
    assert_eq!(spans[0].payload.len(), 5, "code byte + 4 indices");
    assert_eq!(spans[0].payload[3 + 1] as usize, 4, "compressed_length");
    assert!(spans[0].last);
}

#[test]
fn splits_before_exceeding_255_decoded_pixels() {
    // 300 identical pixels encode as three run codes (128+128+44),
    // 6 payload bytes in total, so the byte cap cannot explain a
    // split; the pixel cap must, or the one-byte count field would
    // hold 300 truncated to 44.
    let mut f = frame(300, 1);
    f.indices.iter_mut().for_each(|p| *p = 7);
    let chunk = encode_bitmap_rle(&[f]).expect("encode");
    let rows = first_frame_rows(&chunk);
    let spans = &rows[0].1;
    assert_eq!(spans.len(), 2);
    assert_eq!(spans[0].pixel_count, 128);
    assert_eq!(spans[0].startx, 0);
    assert_eq!(spans[1].pixel_count, 172);
    assert_eq!(spans[1].startx, 128);
    assert!(spans[1].last);
    assert!(spans.iter().all(|s| s.payload.len() <= 255));
}

#[test]
fn splits_before_exceeding_255_encoded_bytes() {
    // 255 alternating pixels encode as two direct codes
    // (128 + 127 pixels, 129 + 128 payload bytes = 257 > 255), so
    // the byte cap splits while the decoded total (255) stays
    // within the pixel cap. Header counts must stay exact.
    let mut f = frame(255, 1);
    for (x, p) in f.indices.iter_mut().enumerate() {
        *p = (x % 2) as u8 + 1;
    }
    let chunk = encode_bitmap_rle(&[f]).expect("encode");
    let rows = first_frame_rows(&chunk);
    let spans = &rows[0].1;
    assert_eq!(spans.len(), 2);
    assert_eq!(spans[0].pixel_count, 128);
    assert_eq!(spans[1].pixel_count, 127);
    assert_eq!(spans[0].payload.len(), 129);
    assert_eq!(spans[1].payload.len(), 128);
    assert_eq!(spans[0].startx, 0);
    assert_eq!(spans[1].startx, 128);
    assert!(spans[1].last);
}

#[test]
fn multi_span_rows_round_trip_pixel_identically() {
    // Both split shapes must decode back to their inputs through
    // the shipped decoder, which now skips a real count instead of
    // a placeholder zero.
    let mut runs = frame(300, 1);
    runs.indices.iter_mut().for_each(|p| *p = 7);
    let mut alternating = frame(255, 1);
    for (x, p) in alternating.indices.iter_mut().enumerate() {
        *p = (x % 2) as u8 + 1;
    }
    let chunk = encode_bitmap_rle(&[runs.clone(), alternating.clone()]).expect("encode");
    let bitmap = image_extract::Bitmap::from_bytes(&chunk).expect("parse own chunk");
    let decoded_runs = bitmap.decode_frame(0).expect("decode runs frame");
    let decoded_alternating = bitmap.decode_frame(1).expect("decode alternating frame");
    assert_eq!(decoded_runs.indices, runs.indices);
    assert_eq!(decoded_alternating.indices, alternating.indices);
}

/// A 4x2 frame with only its TOP content row live (distinct pixels),
/// so a single stored row identifies the row numbering: top-down
/// stores it as row_num 0, bottom-up as row_num 1.
fn top_row_live() -> Frame {
    let mut f = frame(4, 2);
    for (x, p) in f.indices.iter_mut().take(4).enumerate() {
        *p = x as u8 + 1;
    }
    f
}

#[test]
fn ui_class_rows_number_top_down() {
    // BMP/PORT/ICON draws place row_num at that screen offset from
    // the top (2026-12-19 DOSBox marker test, opends #51): the live
    // top content row must store as row_num 0.
    let chunk = encode_bitmap_rle_in(&[top_row_live()], RowOrder::TopDown).expect("encode");
    let rows = first_frame_rows(&chunk);
    assert_eq!(rows.len(), 1, "only the live row is stored");
    assert_eq!(rows[0].0, 0, "top content row stores as row_num 0");
}

#[test]
fn world_class_rows_number_bottom_up() {
    // TILE/OMAP/BMAP draws keep the libgff bottom-up numbering: the
    // top content row of a 2-row frame stores as row_num 1. This is
    // also the encode_bitmap_rle default, unchanged for world
    // consumers.
    let chunk = encode_bitmap_rle(&[top_row_live()]).expect("encode");
    let rows = first_frame_rows(&chunk);
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0].0, 1, "top content row stores as row_num 1");
    let chunk = encode_bitmap_rle_in(&[top_row_live()], RowOrder::BottomUp).expect("encode");
    assert_eq!(first_frame_rows(&chunk)[0].0, 1);
}

#[test]
fn decode_in_places_ui_rows_upright() {
    // TopDown encode + TopDown decode round-trips upright; the
    // BottomUp default mirrors it. A content pixel at (x=2, y=0)
    // moves to (x=2, y=1) under the mirror.
    let original = top_row_live();
    let chunk =
        encode_bitmap_rle_in(std::slice::from_ref(&original), RowOrder::TopDown).expect("encode");
    let bitmap = Bitmap::from_bytes(&chunk).expect("parse own chunk");
    let upright = bitmap
        .decode_frame_in(0, RowOrder::TopDown)
        .expect("decode");
    assert_eq!(upright.indices, original.indices);
    let mirrored = bitmap.decode_frame(0).expect("decode");
    let w = original.width as usize;
    let mut flipped = vec![0u8; original.indices.len()];
    flipped[w..2 * w].copy_from_slice(&original.indices[..w]);
    assert_eq!(mirrored.indices, flipped);
}

#[test]
fn for_chunk_kind_splits_ui_and_world() {
    // UI classes read top-down; world classes and unknown kinds keep
    // the bottom-up convention. 3-char forms pad with a space.
    for kind in ["BMP ", "BMP", "PORT", "ICON"] {
        assert_eq!(
            RowOrder::for_chunk_kind(kind.as_bytes()),
            RowOrder::TopDown,
            "{kind} is a UI class",
        );
    }
    for kind in ["TILE", "OMAP", "BMAP", "TIL", "BOGUS"] {
        assert_eq!(
            RowOrder::for_chunk_kind(kind.as_bytes()),
            RowOrder::BottomUp,
            "{kind} stays a world class",
        );
    }
}

// ---------- transparency (issue #52, v0.5.3) ----------

#[test]
fn transparent_gaps_stay_uncovered() {
    // Index-0 runs must not be covered by spans: the engine treats
    // uncovered pixels as transparent, and packing them as solid
    // index 0 made originally transparent areas opaque. Three
    // opaque runs at columns 2..5, 6..8 and 10..11 emit three
    // spans starting at their own columns.
    let mut f = frame(12, 1);
    for (x, p) in f.indices.iter_mut().enumerate() {
        *p = match x {
            2..=4 => 5,
            6..=7 => 8,
            10 => 10,
            _ => 0,
        };
    }
    let chunk = encode_bitmap_rle(&[f]).expect("encode");
    let rows = first_frame_rows(&chunk);
    assert_eq!(rows.len(), 1);
    let spans = &rows[0].1;
    assert_eq!(spans.len(), 3);
    assert_eq!(spans[0].startx, 2);
    assert_eq!(spans[0].pixel_count, 3);
    assert_eq!(spans[1].startx, 6);
    assert_eq!(spans[1].pixel_count, 2);
    assert_eq!(spans[2].startx, 10);
    assert_eq!(spans[2].pixel_count, 1);
    assert!(spans[2].last);
}

#[test]
fn transparent_border_and_interior_gap_round_trip() {
    // The issue's fixture shape: a sprite with a fully transparent
    // border and a transparent gap inside the body. The packed
    // chunk must decode back pixel-identically, with the gaps
    // default-filled to index 0 instead of span-covered.
    let mut f = frame(8, 4);
    let art = [
        [0u8, 0, 0, 0, 0, 0, 0, 0],
        [0, 3, 3, 3, 0, 3, 3, 0],
        [0, 3, 3, 0, 0, 3, 3, 0], // interior gap at cols 3-4
        [0u8, 0, 0, 0, 0, 0, 0, 0],
    ];
    for (y, row) in art.iter().enumerate() {
        f.indices[y * 8..(y + 1) * 8].copy_from_slice(row);
    }
    let chunk = encode_bitmap_rle(&[f.clone()]).expect("encode");
    let decoded = Bitmap::from_bytes(&chunk)
        .expect("parse own chunk")
        .decode_frame(0)
        .expect("decode own chunk");
    assert_eq!(decoded.indices, f.indices);

    // Only the two live rows are stored, and the middle row's
    // spans start at the opaque runs (column 1 and column 5),
    // never at the gap.
    let rows = first_frame_rows(&chunk);
    assert_eq!(rows.len(), 2);
    assert_eq!(rows[0].1.len(), 2);
    assert_eq!(rows[0].1[0].startx, 1);
    assert_eq!(rows[0].1[1].startx, 5);
}
