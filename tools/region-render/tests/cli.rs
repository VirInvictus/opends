//! The command line on made-up regions, so it runs without `.games/`.

use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};

use gff_edit::{FourCC, GffBuilder};
use image_extract::{Frame, FrameType, RowOrder, encode_bitmap_rle_in};
use region_render::{REGION_MAP_BYTES, REGION_PIXEL_WIDTH};

type Chunk = (&'static [u8; 4], i32, Vec<u8>);

struct Dir(PathBuf);

impl Dir {
    fn new(name: &str) -> Self {
        let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("region-render-{name}"));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        Self(dir)
    }
    fn gff(&self, name: &str, chunks: &[Chunk]) {
        let mut builder = GffBuilder::new();
        for (kind, id, bytes) in chunks {
            builder.add_chunk(FourCC(**kind), *id, bytes.clone());
        }
        fs::write(self.0.join(name), builder.build().unwrap()).unwrap();
    }
    fn command(&self, args: &str) -> Command {
        let mut command = Command::new(env!("CARGO_BIN_EXE_region-render"));
        command.current_dir(&self.0).args(args.split_whitespace());
        command
    }
    fn run(&self, args: &str) -> Output {
        self.command(args).output().unwrap()
    }
    /// Run to `o.png` and return its RGB pixels and stderr.
    fn render(&self, args: &str) -> (Image, String) {
        let out = self.run(&format!("{args} -o o.png"));
        let stderr = String::from_utf8_lossy(&out.stderr).into_owned();
        assert!(out.status.success(), "{args}: {stderr}");
        let file = std::io::BufReader::new(fs::File::open(self.0.join("o.png")).unwrap());
        let mut decoder = png::Decoder::new(file);
        decoder.set_transformations(png::Transformations::EXPAND);
        let mut reader = decoder.read_info().unwrap();
        let mut pixels = vec![0; reader.output_buffer_size().unwrap()];
        let info = reader.next_frame(&mut pixels).unwrap();
        assert_eq!(info.color_type, png::ColorType::Rgb);
        (Image(pixels), stderr)
    }
    fn names(&self) -> Vec<String> {
        let mut names: Vec<_> = fs::read_dir(&self.0)
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        names.sort();
        names
    }
}

#[derive(PartialEq)]
struct Image(Vec<u8>);

impl Image {
    fn at(&self, x: usize, y: usize) -> [u8; 3] {
        let at = (y * REGION_PIXEL_WIDTH + x) * 3;
        self.0[at..at + 3].try_into().unwrap()
    }
}

/// A 16x16 bitmap of one colour.
fn square(colour: u8, order: RowOrder) -> Vec<u8> {
    let frame = Frame {
        width: 16,
        height: 16,
        frame_type: FrameType::Ds1Rle,
        indices: vec![colour; 256],
    };
    encode_bitmap_rle_in(&[frame], order).unwrap()
}

/// Colour `i` is a grey of `i * 4 + shade`.
fn palette(shade: u8) -> Vec<u8> {
    (0..=255u8)
        .flat_map(|i| [i.wrapping_add(shade) & 63; 3])
        .collect()
}

fn grey(colour: u8, shade: u8) -> [u8; 3] {
    [(colour + shade) * 4; 3]
}

/// Region 6: ground of colour 1, a wall in the second cell, one object
/// at pixel (100, 100).
fn region(extra: &[Chunk]) -> Vec<Chunk> {
    let mut gmap = vec![0u8; REGION_MAP_BYTES];
    gmap[1] = 1;
    gmap[2] = 0x40;
    let etab = [100, 0, 100, 0, 0, 0, 5, 0].to_vec();
    let mut chunks: Vec<Chunk> = vec![
        (b"RMAP", 6, vec![0; REGION_MAP_BYTES]),
        (b"TILE", 0, square(1, RowOrder::BottomUp)),
        (b"GMAP", 6, gmap),
        (b"ETAB", 6, etab),
    ];
    chunks.extend_from_slice(extra);
    chunks
}

/// An install of region 6 under these file names.
fn install(dir: &Dir, names: [&str; 4]) {
    let [rgn, gpldata, segobjex, resource] = names;
    dir.gff(rgn, &region(&[]));
    dir.gff(
        gpldata,
        &[
            (b"PAL ", 6, palette(0)),
            (b"WALL", 600, square(2, RowOrder::BottomUp)),
        ],
    );
    let mut ojff = vec![0u8; 14];
    ojff[12] = 9;
    dir.gff(
        segobjex,
        &[
            (b"OJFF", 5, ojff),
            (b"BMP ", 9, square(3, RowOrder::TopDown)),
        ],
    );
    dir.gff(resource, &[(b"CPAL", 200, palette(20))]);
}

const UPPER: [&str; 4] = ["RGN06.GFF", "GPLDATA.GFF", "SEGOBJEX.GFF", "RESOURCE.GFF"];

/// opends #116: the files next to the region are found in any case.
#[test]
fn siblings_are_found_in_any_case() {
    let upper = Dir::new("render-upper");
    install(&upper, UPPER);
    let (want, _) = upper.render("RGN06.GFF");
    assert_eq!(want.at(0, 0), grey(1, 0), "ground, region palette");
    let wall = |image: &Image| (0..16).any(|x| image.at(16 + x, 8) == grey(2, 0));
    assert!(wall(&want), "wall");
    assert_eq!(want.at(108, 108), grey(3, 0), "object");
    let (preset, _) = upper.render("RGN06.GFF --palette-preset ds1-rust");
    assert_eq!(preset.at(0, 0), grey(1, 20));

    for (name, names) in [
        (
            "render-lower",
            ["rgn06.gff", "gpldata.gff", "segobjex.gff", "resource.gff"],
        ),
        (
            "render-mixed",
            ["Rgn06.Gff", "GplData.gff", "SegObjEx.GFF", "resource.GFF"],
        ),
    ] {
        let dir = Dir::new(name);
        install(&dir, names);
        let (got, _) = dir.render(names[0]);
        assert!(got == want, "{name}: differs from the uppercase install");
        let (got, _) = dir.render(&format!("{} --palette-preset ds1-rust", names[0]));
        assert!(got == preset, "{name}: preset");
        // By full path as well as from inside the folder.
        let full = dir.0.join(names[0]);
        let elsewhere = Dir::new(&format!("{name}-elsewhere"));
        assert!(elsewhere.render(full.to_str().unwrap()).0 == want, "{name}");
    }
}

#[test]
fn two_names_for_one_sibling_are_refused() {
    let dir = Dir::new("render-collision");
    install(&dir, UPPER);
    fs::write(dir.0.join("gpldata.gff"), b"").unwrap();
    if dir.names().len() < 5 {
        eprintln!("skip: this file system ignores case");
        return;
    }
    let out = dir.run("RGN06.GFF -o o.png");
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert_eq!(out.status.code(), Some(1));
    assert!(
        stderr.contains("GPLDATA.GFF and gpldata.gff, which differ only by case"),
        "{stderr}"
    );
    assert!(!dir.0.join("o.png").exists());
    // An explicit source needs no lookup.
    dir.render("RGN06.GFF --palette RESOURCE.GFF:CPAL:200 --walls-from GPLDATA.GFF");
}

/// opends #139.
#[test]
fn one_palette_source_at_a_time() {
    let dir = Dir::new("render-palettes");
    install(&dir, UPPER);
    let sources = [
        "--palette RESOURCE.GFF:CPAL:200",
        "--palette-preset ds1-rust",
        "--palette-file missing.pal",
    ];
    for (i, a) in sources.iter().enumerate() {
        for b in &sources[i + 1..] {
            let out = dir.run(&format!("RGN06.GFF -o o.png {a} {b}"));
            assert_eq!(out.status.code(), Some(2), "{a} {b}");
            assert!(String::from_utf8_lossy(&out.stderr).contains("cannot be used with"));
        }
    }
    assert!(!dir.0.join("o.png").exists());
    fs::write(dir.0.join("raw.pal"), palette(7)).unwrap();
    let (image, _) = dir.render("RGN06.GFF --palette-file raw.pal");
    assert_eq!(image.at(0, 0), grey(1, 7));
    for kind in ["CPAL", "cpal"] {
        let (image, _) = dir.render(&format!("RGN06.GFF --palette RESOURCE.GFF:{kind}:200"));
        assert_eq!(image.at(0, 0), grey(1, 20));
    }
}

/// opends #139: the region number is that of the map that is drawn.
#[test]
fn triggers_follow_the_map_chunk() {
    let dir = Dir::new("render-triggers");
    // `gpl move tile trigger` at 3,4, handler 0x30 in GPL 7.
    let trigger = |x| vec![0x68, 0, x, 0, 4, 0, 0x30, 0, 7, 0, 0];
    dir.gff(
        "gpl.gff",
        &[(b"MAS ", 6, trigger(3)), (b"MAS ", 9, trigger(5))],
    );
    let map: Chunk = (b"RMAP", 6, vec![0; REGION_MAP_BYTES]);
    let pal: Chunk = (b"PAL ", 1, palette(0));
    let gmap: Chunk = (b"GMAP", 9, vec![0; REGION_MAP_BYTES]);
    dir.gff("bare.gff", &[map.clone(), pal.clone()]);
    dir.gff("odd.gff", &[gmap, map, pal]);
    for name in ["bare.gff", "odd.gff"] {
        let (image, stderr) = dir.render(&format!("{name} --overlay-triggers gpl.gff"));
        assert!(
            stderr.contains("triggers of region 6: 1 drawn, 0 skipped"),
            "{name}: {stderr}"
        );
        assert_eq!(image.at(3 * 16, 4 * 16), [0, 255, 0], "{name}");
    }
}

#[test]
fn gmap_flags_and_labels_are_drawn() {
    let dir = Dir::new("render-overlays");
    install(&dir, UPPER);
    let (plain, _) = dir.render("RGN06.GFF");
    let (image, _) = dir.render("RGN06.GFF --overlay-gmap");
    // The third cell blocks movement: blue. The first has no flags.
    let [r, g, b] = image.at(40, 8);
    assert!(b > r && b > g, "{r} {g} {b}");
    assert_eq!(image.at(0, 0), plain.at(0, 0));
    let (image, _) = dir.render("RGN06.GFF --annotate");
    assert_eq!(image.at(100, 100), [255; 3]);
    assert_eq!(image.at(40, 8), plain.at(40, 8));
}

/// opends #148.
#[test]
fn a_missing_ffmpeg_stops_before_the_first_frame() {
    let dir = Dir::new("render-no-ffmpeg");
    install(&dir, UPPER);
    let before = dir.names();
    let out = dir
        .command("RGN06.GFF --animate-palette --gif -o out.gif")
        .env("PATH", "")
        .output()
        .unwrap();
    assert_eq!(out.status.code(), Some(1));
    assert!(String::from_utf8_lossy(&out.stderr).contains("ffmpeg"));
    assert_eq!(dir.names(), before);
}

/// opends #164: no ffmpeg needed, the check comes first.
#[test]
fn a_gif_over_a_folder_stops_before_the_first_frame() {
    let dir = Dir::new("render-gif-folder");
    install(&dir, UPPER);
    fs::create_dir(dir.0.join("out")).unwrap();
    let before = dir.names();
    let out = dir.run("RGN06.GFF --animate-palette --gif -o out");
    assert_eq!(out.status.code(), Some(1));
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(stderr.contains("out is a folder"), "{stderr}");
    assert_eq!(dir.names(), before);
}

/// opends #164.
#[cfg(target_os = "linux")]
#[test]
fn a_full_disk_is_an_error() {
    let dir = Dir::new("render-full");
    install(&dir, UPPER);
    for mode in ["", "--annotate"] {
        let out = dir.run(&format!("RGN06.GFF {mode} -o /dev/full"));
        let stderr = String::from_utf8_lossy(&out.stderr);
        assert_eq!(out.status.code(), Some(1), "{mode}: {stderr}");
        assert!(stderr.contains("No space left"), "{mode}: {stderr}");
    }
}
