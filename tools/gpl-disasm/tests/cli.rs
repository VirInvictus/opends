//! Request names reach the CLI's JSON in every mode (#79).

use std::path::{Path, PathBuf};
use std::process::Command;

use gff_edit::{FourCC, GffBuilder};

/// `gpl request 2, 1, 1, 1` in the shape the opcode table expects.
const CHUNK: [u8; 9] = [0x22, 0, 2, 0, 1, 0, 1, 0, 1];

fn run(args: &[&str]) -> String {
    let out = Command::new(env!("CARGO_BIN_EXE_gpl-disasm"))
        .args(args)
        .output()
        .unwrap();
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    String::from_utf8(out.stdout).unwrap()
}

fn request_name(json: &str) -> Option<String> {
    let v: serde_json::Value = serde_json::from_str(json).unwrap();
    assert_eq!(v["aligned"], true);
    v["instructions"][0]["request_name"]
        .as_str()
        .map(String::from)
}

fn scratch(name: &str) -> PathBuf {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn text(path: &Path) -> &str {
    path.to_str().unwrap()
}

#[test]
fn request_names_are_applied_in_every_mode() {
    let dir = scratch("request-names");
    let raw = dir.join("chunk.bin");
    std::fs::write(&raw, CHUNK).unwrap();
    let gff = dir.join("t.gff");
    let mut builder = GffBuilder::new();
    builder.add_chunk(FourCC(*b"GPL "), 5, CHUNK.to_vec());
    std::fs::write(&gff, builder.build().unwrap()).unwrap();
    // A folder holding only requests.toml counts as a catalogue.
    let syms = dir.join("syms");
    std::fs::create_dir(&syms).unwrap();
    std::fs::write(
        syms.join("requests.toml"),
        "[[request]]\ncode = 2\nname = \"TEST_REQUEST\"\n",
    )
    .unwrap();
    let want = Some("TEST_REQUEST".to_string());

    let syms = ["--syms", text(&syms), "--json"];
    let single = run(&[&["--raw-chunk", text(&raw)][..], &syms].concat());
    assert_eq!(request_name(&single), want);
    let from_gff = run(&[&[text(&gff), "--kind", "GPL", "--id", "5"][..], &syms].concat());
    assert_eq!(request_name(&from_gff), want);
    let out = dir.join("out");
    run(&[&[text(&gff), "--all", "-o", text(&out)][..], &syms].concat());
    let all = std::fs::read_to_string(out.join("GPL-5.json")).unwrap();
    assert_eq!(request_name(&all), want);

    let plain = run(&["--raw-chunk", text(&raw), "--no-syms", "--json"]);
    assert_eq!(request_name(&plain), None);
}
