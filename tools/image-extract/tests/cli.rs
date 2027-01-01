//! The two binaries end to end on a synthetic GFF.

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use gff_edit::{FourCC, GffBuilder};
use image_extract::{Bitmap, Frame, FrameType, RowOrder, encode_bitmap_rle_in};

const BMP: FourCC = FourCC(*b"BMP ");

fn scratch(name: &str) -> PathBuf {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("image-extract-{name}"));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

/// Frames that differ by content, with distinct top and bottom rows.
fn frames(count: u8) -> Vec<Frame> {
    (0..count)
        .map(|i| Frame {
            width: 4,
            height: 2,
            frame_type: FrameType::Ds1Rle,
            indices: vec![i + 1, i + 1, i + 1, i + 1, 100, 101, 102, 103],
        })
        .collect()
}

fn write_gff(path: &Path, count: u8) {
    let chunk = encode_bitmap_rle_in(&frames(count), RowOrder::TopDown).unwrap();
    let mut builder = GffBuilder::new();
    builder.add_chunk(BMP, 1, chunk);
    builder.add_chunk(FourCC(*b"PAL "), 1, vec![7u8; 768]);
    std::fs::write(path, builder.build().unwrap()).unwrap();
}

fn run(bin: &str, args: &[&str]) -> Output {
    Command::new(bin).args(args).output().unwrap()
}

fn extract(args: &[&str]) -> Output {
    run(env!("CARGO_BIN_EXE_image-extract"), args)
}

fn pack(args: &[&str]) -> Output {
    run(env!("CARGO_BIN_EXE_image-pack"), args)
}

#[test]
fn twelve_frames_round_trip_in_order_and_old_frames_go() {
    let dir = scratch("frames-round-trip");
    let gff = dir.join("a.gff");
    let out = dir.join("frames");
    let (gff_s, out_s) = (gff.to_str().unwrap(), out.to_str().unwrap());
    let chunk = dir.join("chunk.bin");
    // The second, shorter run must not keep the first one's frames.
    for count in [12, 11, 3] {
        write_gff(&gff, count);
        let ran = extract(&[gff_s, "--id", "1", "--frames-all", "-o", out_s]);
        assert!(ran.status.success(), "{ran:?}");
        let ran = pack(&["--frames-dir", out_s, "-o", chunk.to_str().unwrap()]);
        assert!(ran.status.success(), "{ran:?}");
        let bytes = std::fs::read(&chunk).unwrap();
        let bmp = Bitmap::from_bytes(&bytes).unwrap();
        let got: Vec<Vec<u8>> = (0..bmp.frame_count as usize)
            .map(|i| bmp.decode_frame_in(i, RowOrder::TopDown).unwrap().indices)
            .collect();
        let want: Vec<Vec<u8>> = frames(count).into_iter().map(|f| f.indices).collect();
        assert_eq!(got, want, "{count} frames");
    }
}

#[test]
fn pack_kind_is_normalised_or_refused() {
    let dir = scratch("pack-kind");
    let gff = dir.join("a.gff");
    write_gff(&gff, 1);
    let png = dir.join("a.png");
    let png_s = png.to_str().unwrap();
    assert!(
        extract(&[gff.to_str().unwrap(), "--id", "1", "-o", png_s])
            .status
            .success()
    );
    let reference = pack(&[png_s, "--kind", "BMP"]);
    assert!(reference.status.success());
    for kind in ["bmp", "icon", "Port", "BMP "] {
        let ran = pack(&[png_s, "--kind", kind]);
        assert_eq!(ran.stdout, reference.stdout, "--kind {kind} is top-down");
    }
    assert_ne!(pack(&[png_s, "--kind", "tile"]).stdout, reference.stdout);
    for kind in ["GPL", "XXXX", "B", "BITMAP", ""] {
        let ran = pack(&[png_s, "--kind", kind]);
        assert!(!ran.status.success() && ran.stdout.is_empty(), "{kind:?}");
    }
}

#[test]
fn bad_flag_combinations_stop_before_writing() {
    let dir = scratch("flags");
    let gff = dir.join("a.gff");
    write_gff(&gff, 2);
    let out = dir.join("out");
    let base = [gff.to_str().unwrap(), "-o", out.to_str().unwrap()];
    for extra in [
        &["--id", "1", "--frames-all", "--gif", "--gif-fps", "0"][..],
        &["--all", "--frames-all"],
        &["--all", "--frames-all", "--gif"],
        &["--all", "--id", "1"],
        &["--all", "--frame", "1"],
    ] {
        let ran = extract(&[&base[..], extra].concat());
        assert_eq!(ran.status.code(), Some(2), "{extra:?}");
        assert!(!out.exists(), "{extra:?} wrote something");
    }
    let ran = extract(&["missing.gff", "--id", "1", "--frames-all"]);
    assert_eq!(ran.status.code(), Some(2), "--frames-all needs -o: {ran:?}");
}

#[test]
fn a_missing_ffmpeg_stops_before_writing() {
    let dir = scratch("no-ffmpeg");
    let gff = dir.join("a.gff");
    write_gff(&gff, 2);
    let out = dir.join("out");
    let ran = Command::new(env!("CARGO_BIN_EXE_image-extract"))
        .env("PATH", "")
        .arg(&gff)
        .args(["--id", "1", "--frames-all", "--gif", "-o"])
        .arg(&out)
        .output()
        .unwrap();
    assert_eq!(ran.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&ran.stderr).contains("ffmpeg"));
    assert!(!out.exists());
}

/// opends #142: the kind decides, not the order in the file.
#[test]
fn palette_kind_is_honoured() {
    let dir = scratch("palette-kind");
    let gff = dir.join("a.gff");
    let mut builder = GffBuilder::new();
    let chunk = encode_bitmap_rle_in(&frames(1), RowOrder::TopDown).unwrap();
    builder.add_chunk(BMP, 1, chunk);
    // Chunk types keep the order they are added in.
    for (kind, id, shade) in [(b"CPAL", 1, 1), (b"CPAL", 2, 2), (b"PAL ", 1, 3)] {
        builder.add_chunk(FourCC(*kind), id, vec![shade; 768]);
    }
    std::fs::write(&gff, builder.build().unwrap()).unwrap();
    let out = dir.join("a.png");
    let shade = |args: &[&str]| {
        let _ = std::fs::remove_file(&out);
        let base = [
            gff.to_str().unwrap(),
            "--id",
            "1",
            "-o",
            out.to_str().unwrap(),
        ];
        if !extract(&[&base[..], args].concat()).status.success() {
            assert!(!out.exists());
            return None;
        }
        let decoder =
            png::Decoder::new(std::io::BufReader::new(std::fs::File::open(&out).unwrap()));
        let reader = decoder.read_info().unwrap();
        Some(reader.info().palette.as_ref().unwrap()[0] / 4)
    };
    assert_eq!(shade(&[]), Some(3));
    assert_eq!(shade(&["--palette-kind", "CPAL"]), Some(1));
    assert_eq!(shade(&["--palette", "1"]), Some(3));
    assert_eq!(shade(&["--palette", "2"]), Some(2), "no PAL 2: CPAL 2");
    assert_eq!(shade(&["--palette", "1", "--palette-kind", "PAL"]), Some(3));
    assert_eq!(
        shade(&["--palette", "1", "--palette-kind", "cpal"]),
        Some(1)
    );
    assert_eq!(shade(&["--palette", "2", "--palette-kind", "PAL"]), None);
    assert_eq!(shade(&["--palette", "1", "--palette-kind", "XXXX"]), None);
}

/// opends #164: the header alone must not decide how much is allocated.
#[test]
fn a_png_the_format_cannot_hold_is_refused_by_its_header() {
    let dir = scratch("pack-size");
    let png = dir.join("a.png");
    let write = |width, height| {
        let mut encoder = png::Encoder::new(std::fs::File::create(&png).unwrap(), width, height);
        encoder.set_color(png::ColorType::Indexed);
        encoder.set_palette(vec![0; 768]);
        let mut writer = encoder.write_header().unwrap();
        // Not the pixels the header promises.
        writer.write_chunk(png::chunk::IDAT, &[0x78, 1]).unwrap();
    };
    for (width, height) in [(65535, 65535), (513, 1), (1, 256), (70000, 1)] {
        write(width, height);
        let ran = pack(&[png.to_str().unwrap()]);
        let stderr = String::from_utf8_lossy(&ran.stderr);
        assert!(!ran.status.success() && ran.stdout.is_empty());
        let want = format!("{width}x{height} pixels; a frame can be at most 512x255");
        assert!(stderr.contains(&want), "{stderr}");
    }
    write(512, 255);
    let ran = pack(&[png.to_str().unwrap()]);
    let stderr = String::from_utf8_lossy(&ran.stderr);
    assert!(stderr.contains("reading PNG pixels"), "{stderr}");
}

/// opends #164.
#[cfg(target_os = "linux")]
#[test]
fn a_full_disk_is_an_error() {
    let dir = scratch("full");
    let gff = dir.join("a.gff");
    write_gff(&gff, 2);
    let gff_s = gff.to_str().unwrap();
    for extra in [&["--id", "1"][..], &["--id", "1", "--spritesheet"]] {
        let ran = extract(&[&[gff_s, "-o", "/dev/full"][..], extra].concat());
        let stderr = String::from_utf8_lossy(&ran.stderr);
        assert_eq!(ran.status.code(), Some(1), "{extra:?}: {stderr}");
        assert!(stderr.contains("writing /dev/full"), "{stderr}");
    }
    // One of several files.
    for (args, name) in [
        (&["--all"][..], "BMP-1-1.png"),
        (&["--all", "--spritesheet"], "BMP-1-spritesheet.png"),
    ] {
        let out = dir.join(args.concat());
        std::fs::create_dir(&out).unwrap();
        let in_the_way = out.join(name);
        std::fs::create_dir(&in_the_way).unwrap();
        let ran = extract(&[&[gff_s, "-o", out.to_str().unwrap()][..], args].concat());
        let stderr = String::from_utf8_lossy(&ran.stderr);
        assert_eq!(ran.status.code(), Some(1), "{args:?}: {stderr}");
        assert!(stderr.contains(name), "{args:?}: {stderr}");
    }
}

/// opends #164.
#[test]
fn a_damaged_chunk_keeps_the_frames_of_the_last_run() {
    let dir = scratch("damaged");
    let gff = dir.join("a.gff");
    write_gff(&gff, 2);
    let out = dir.join("out");
    let args = [
        gff.to_str().unwrap(),
        "--id",
        "1",
        "--frames-all",
        "-o",
        out.to_str().unwrap(),
    ];
    assert!(extract(&args).status.success());
    // Two frames that lie outside the chunk, then none at all.
    let outside = [&[14, 0, 0, 0, 2, 0][..], &[0xFF; 8]].concat();
    for chunk in [outside, vec![6, 0, 0, 0, 0, 0]] {
        let mut builder = GffBuilder::new();
        builder.add_chunk(BMP, 1, chunk);
        builder.add_chunk(FourCC(*b"PAL "), 1, vec![7u8; 768]);
        std::fs::write(&gff, builder.build().unwrap()).unwrap();
        let ran = extract(&args);
        assert_eq!(ran.status.code(), Some(1));
        assert!(String::from_utf8_lossy(&ran.stderr).contains("no decodable frames"));
        assert_eq!(std::fs::read_dir(&out).unwrap().count(), 2);
    }
}

#[test]
fn the_kind_may_be_lowercase() {
    let dir = scratch("lowercase");
    let gff = dir.join("a.gff");
    write_gff(&gff, 1);
    let out = dir.join("a.png");
    let args = [gff.to_str().unwrap(), "--kind", "bmp", "--id", "1", "-o"];
    let ran = extract(&[&args[..], &[out.to_str().unwrap()]].concat());
    assert!(ran.status.success() && out.is_file(), "{ran:?}");
}
