//! The two binaries on a synthetic font (no game files needed).

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use font_extract::{FontGlyph, FontResource, GLYPH_COUNT, GLYPH_DATA_START, GLYPH_HEIGHT, build};
use gff_edit::{FourCC, GffBuilder};

fn setup(name: &str) -> (PathBuf, PathBuf) {
    let root = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();
    let mut header = vec![0u8; GLYPH_DATA_START];
    header[2] = GLYPH_HEIGHT as u8;
    let glyphs = (0..GLYPH_COUNT)
        .map(|code| FontGlyph {
            code,
            width: 9,
            pixels: (0..9 * GLYPH_HEIGHT).map(|i| (code + i) as u8).collect(),
        })
        .collect();
    let font = build(&FontResource { header, glyphs }).unwrap();
    let gff = root.join("font.gff");
    let mut builder = GffBuilder::new();
    builder.add_chunk(FourCC(*b"FONT"), 100, font);
    std::fs::write(&gff, builder.build().unwrap()).unwrap();
    (root, gff)
}

fn extract(gff: &Path, out: &Path, extra: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_font-extract"))
        .arg(gff)
        .arg("-o")
        .arg(out)
        .args(extra)
        .output()
        .unwrap()
}

fn pack(out: &Path, gff: &Path) -> Output {
    Command::new(env!("CARGO_BIN_EXE_font-pack"))
        .arg(out)
        .arg(gff)
        .output()
        .unwrap()
}

fn write_png(path: &Path, w: u32, h: u32, color: png::ColorType) {
    let file = std::fs::File::create(path).unwrap();
    let mut encoder = png::Encoder::new(file, w, h);
    encoder.set_color(color);
    encoder.set_depth(png::BitDepth::Eight);
    let mut writer = encoder.write_header().unwrap();
    writer
        .write_image_data(&vec![0; w as usize * h as usize * color.samples()])
        .unwrap();
}

#[test]
fn pack_checks_shape_not_just_byte_count() {
    let (root, gff) = setup("font-pack-shape");
    let out = root.join("out");
    assert!(extract(&gff, &out, &[]).status.success());
    assert!(pack(&out, &gff).status.success(), "clean round trip");

    let glyph = out.join("glyphs").join("glyph-065.png");
    for (w, h) in [(3, 27), (27, 3), (81, 1)] {
        write_png(&glyph, w, h, png::ColorType::Grayscale);
        let run = pack(&out, &gff);
        let stderr = String::from_utf8_lossy(&run.stderr);
        assert!(!run.status.success());
        assert!(
            stderr.contains(&format!("expected 9x9 pixels, got {w}x{h}")),
            "{stderr}"
        );
    }
    write_png(&glyph, 9, 9, png::ColorType::Rgb);
    let run = pack(&out, &gff);
    assert!(String::from_utf8_lossy(&run.stderr).contains("expected 8-bit grayscale"));
}

#[test]
fn scale_is_checked_before_anything_is_drawn() {
    let (root, gff) = setup("font-scale");
    let out = root.join("out");
    let run = extract(&gff, &out, &["--scale", "0"]);
    assert_eq!(run.status.code(), Some(2));
    assert!(!out.exists(), "--scale 0 must stop before writing");

    let run = extract(&gff, &out, &["--scale", "4294967295"]);
    assert_eq!(run.status.code(), Some(1), "an error, not a panic");
    assert!(!out.join("preview.png").exists());
}
