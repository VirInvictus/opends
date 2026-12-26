//! `gff-cat extract --all` keeps every file inside `-o <dir>`, even
//! when a damaged or crafted GFF names a chunk kind like a path (#81).

use std::path::{Path, PathBuf};
use std::process::Command;

use gff_edit::{FourCC, GffBuilder};

fn files_under(dir: &Path, out: &mut Vec<PathBuf>) {
    for entry in std::fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        if path.is_dir() {
            files_under(&path, out);
        } else {
            out.push(path);
        }
    }
}

#[test]
fn crafted_kinds_stay_inside_the_output_folder() {
    let root = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("gff-cat-extract");
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(&root).unwrap();

    let mut builder = GffBuilder::new();
    for kind in [b"../x", b"/tmp", b"a/b ", b"a\\b ", b"GPL "] {
        builder.add_chunk(FourCC(*kind), 1, kind.to_vec());
    }
    let gff = root.join("crafted.gff");
    std::fs::write(&gff, builder.build().unwrap()).unwrap();

    let out_dir = root.join("nested").join("out");
    let run = Command::new(env!("CARGO_BIN_EXE_gff-cat"))
        .args(["extract", "--all"])
        .arg(&gff)
        .arg("-o")
        .arg(&out_dir)
        .output()
        .unwrap();
    assert!(
        run.status.success(),
        "{}",
        String::from_utf8_lossy(&run.stderr)
    );

    let mut found = Vec::new();
    files_under(&root, &mut found);
    found.retain(|p| p != &gff);
    found.sort();
    let mut want: Vec<PathBuf> = [
        "%2ftmp-1.bin",
        "..%2fx-1.bin",
        "GPL-1.bin",
        "a%2fb-1.bin",
        "a%5cb-1.bin",
    ]
    .iter()
    .map(|name| out_dir.join(name))
    .collect();
    want.sort();
    assert_eq!(found, want);
}
