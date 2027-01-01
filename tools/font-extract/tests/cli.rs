//! The two binaries on a synthetic font (no game files needed).

use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use font_extract::{FontGlyph, FontResource, GLYPH_COUNT, GLYPH_DATA_START, GLYPH_HEIGHT, build};
use gff_edit::{FourCC, GffBuilder};

fn setup(name: &str) -> (PathBuf, PathBuf) {
    let root = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("font-extract-{name}"));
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
    assert!(!out.exists());
}

/// opends #148.
#[test]
fn bad_rules_stop_before_anything_is_written() {
    let (root, gff) = setup("font-rules");
    let out = root.join("out");
    let bad = root.join("bad.txt");
    std::fs::write(&bad, "no separator here\n").unwrap();
    let missing = root.join("missing.txt");
    for rules in [&missing, &bad] {
        let rules = rules.to_str().unwrap();
        let run = extract(&gff, &out, &["--render-text", "hi", "--rules", rules]);
        assert_eq!(run.status.code(), Some(1), "{rules}");
        assert!(!out.exists(), "{rules}");
    }
    assert!(
        extract(&gff, &out, &["--render-text", "hi"])
            .status
            .success()
    );
    assert!(out.join("text.png").is_file() && out.join("preview.png").is_file());
}

/// opends #134.
#[cfg(unix)]
#[test]
fn a_failed_write_keeps_the_gff() {
    let (root, gff) = setup("font-write");
    let out = root.join("out");
    assert!(extract(&gff, &out, &[]).status.success());
    let before = std::fs::read(&gff).unwrap();
    write_png(
        &out.join("glyphs/glyph-065.png"),
        9,
        9,
        png::ColorType::Grayscale,
    );
    let write = |limit: &str| {
        // A file may not grow past one block; the write then fails.
        let script = format!("{limit} exec \"$0\" out font.gff --write");
        Command::new("sh")
            .current_dir(&root)
            .args(["-c", &script, env!("CARGO_BIN_EXE_font-pack")])
            .output()
            .unwrap()
    };
    assert_eq!(
        write("trap '' XFSZ; ulimit -f 1;").status.code(),
        Some(1),
        "the write must fail"
    );
    assert_eq!(std::fs::read(&gff).unwrap(), before);
    assert_eq!(std::fs::read_dir(&root).unwrap().count(), 2, "gff and out");

    assert!(write("").status.success());
    let after = std::fs::read(&gff).unwrap();
    assert_eq!(after.len(), before.len());
    assert_ne!(after, before);
    assert!(pack(&out, &gff).status.success(), "reads back as packed");
}

#[test]
fn pack_checks_the_manifest_height() {
    let (root, gff) = setup("font-height");
    let out = root.join("out");
    assert!(extract(&gff, &out, &[]).status.success());
    let path = out.join("manifest.json");
    let text = std::fs::read_to_string(&path).unwrap();
    let changed = text.replace("\"glyph_height\": 9", "\"glyph_height\": 8");
    assert_ne!(changed, text);
    std::fs::write(&path, changed).unwrap();
    let run = pack(&out, &gff);
    assert!(!run.status.success());
    assert!(String::from_utf8_lossy(&run.stderr).contains("glyph height of 8"));
}

/// opends #173: what can be known without the glyph PNGs comes first.
#[test]
fn pack_checks_the_manifest_and_the_font_before_the_glyphs() {
    let (root, gff) = setup("font-manifest");
    let out = root.join("out");
    assert!(extract(&gff, &out, &[]).status.success());
    // Reading any glyph would now fail.
    std::fs::remove_dir_all(out.join("glyphs")).unwrap();
    let path = out.join("manifest.json");
    let manifest: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
    for (key, value, want) in [
        ("code", 256, "manifest lists glyph 256"),
        ("code", 4, "manifest lists glyph 4"),
        ("width", 65536, "manifest gives glyph 3 a width of 65536"),
    ] {
        let mut changed = manifest.clone();
        changed["glyphs"][3][key] = value.into();
        std::fs::write(&path, changed.to_string()).unwrap();
        let run = pack(&out, &gff);
        let stderr = String::from_utf8_lossy(&run.stderr);
        assert_eq!(run.status.code(), Some(1));
        assert!(stderr.contains(want), "{stderr}");
    }
    std::fs::write(&path, manifest.to_string()).unwrap();
    let run = Command::new(env!("CARGO_BIN_EXE_font-pack"))
        .args([&out, &gff])
        .args(["--id", "101"])
        .output()
        .unwrap();
    assert!(String::from_utf8_lossy(&run.stderr).contains("no FONT chunk with id 101"));
}
