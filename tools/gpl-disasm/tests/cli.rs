//! Request names reach the CLI's JSON in every mode (#79), and kind-2
//! strings take the bytes the engine takes (#54).

use std::path::{Path, PathBuf};
use std::process::Command;

use gff_edit::{FourCC, GffBuilder};

/// `gpl request 2, 1, 1, 1` in the shape the opcode table expects.
const CHUNK: [u8; 9] = [0x22, 0, 2, 0, 1, 0, 1, 0, 1];

/// "Hello" as the original engine reads kind-2 strings, and a Russian
/// word as Dark Sun Recompiled and as the STORM TEAM translation do
/// (opends #54). The engine reads 299 bytes of each.
const KIND2: [&[u8]; 3] = [
    &[0x12, 0x19, 0x1B, 0x1B, 0x1B],
    &[0xCF, 0xF0, 0xE8, 0xE2, 0xE5, 0xF2, 0x03],
    &[0xE3, 0x38, 0x2A, 0xA8, 0x69, 0xB8, 0xC0],
];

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
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("gpl-disasm-{name}"));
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

#[test]
fn a_kind2_string_ends_where_the_engine_stops() {
    let dir = scratch("kind2");
    let raw = dir.join("chunk.bin");
    for start in KIND2 {
        // `gpl print string 0, KIND2`, then `gpl exit gpl`.
        let mut chunk = vec![0x4F, 0x00, 0x00, 0x92, 0x02];
        chunk.extend(start);
        chunk.resize(5 + 299, 0x67);
        chunk.push(0x31);
        std::fs::write(&raw, &chunk).unwrap();
        let json = run(&["--raw-chunk", text(&raw), "--json"]);
        let v: serde_json::Value = serde_json::from_str(&json).unwrap();
        assert_eq!(v["aligned"], true);
        assert_eq!(v["instructions"].as_array().unwrap().len(), 2);
        assert_eq!(v["instructions"][1]["offset"], 5 + 299);
        let string = &v["instructions"][0]["params"][1][0];
        assert_eq!(string["sub_type"], "uncompressed");
        let hello = string["value"].as_str().unwrap().starts_with("Hdlll");
        assert_eq!(hello, start == KIND2[0]);
    }
}

/// Run with `args` and expect exit code 2 and a message with `wanted`.
fn refused(args: &[&str], wanted: &str) {
    let out = Command::new(env!("CARGO_BIN_EXE_gpl-disasm"))
        .args(args)
        .output()
        .unwrap();
    let err = String::from_utf8(out.stderr).unwrap();
    assert_eq!(out.status.code(), Some(2), "{args:?}: {err}");
    assert!(err.contains(wanted), "{args:?}: {err}");
}

#[test]
fn options_that_would_be_ignored_are_refused() {
    let dir = scratch("conflicts");
    let gff = dir.join("t.gff");
    let mut builder = GffBuilder::new();
    builder.add_chunk(FourCC(*b"GPL "), 5, CHUNK.to_vec());
    std::fs::write(&gff, builder.build().unwrap()).unwrap();
    let (gff, out) = (text(&gff), dir.join("out"));
    let out = text(&out);
    for more in [
        &["--all", "-o", out][..],
        &["--kind", "GPL"],
        &["--id", "5"],
        &["--cfg", out],
        &["--entries"],
        &["-o", out],
    ] {
        refused(
            &[&[gff, "--global-cfg", out][..], more].concat(),
            "--global-cfg",
        );
    }
    let one = [gff, "--kind", "GPL", "--id", "5"];
    for more in [
        &["--entries", "--cfg", out][..],
        &["--entries", "--json"],
        &["--cfg", out, "--json"],
        &["--cfg", out, "-o", out],
    ] {
        refused(&[&one[..], more].concat(), "for a single chunk");
    }
    assert!(!Path::new(out).exists());
    // With --all every one of them has its own file.
    let graphs = dir.join("graphs");
    run(&[
        gff,
        "--all",
        "--json",
        "--entries",
        "--cfg",
        text(&graphs),
        "-o",
        out,
    ]);
    for file in ["out/GPL-5.json", "out/GPL-5.entries", "graphs/GPL-5.dot"] {
        assert!(dir.join(file).is_file(), "{file}");
    }
}

#[cfg(unix)]
#[test]
fn a_failed_write_keeps_the_old_file() {
    let dir = scratch("full");
    let mut builder = GffBuilder::new();
    builder.add_chunk(FourCC(*b"GPL "), 5, CHUNK.repeat(500));
    for id in 6..40 {
        builder.add_chunk(FourCC(*b"GPL "), id, CHUNK.to_vec());
    }
    std::fs::write(dir.join("t.gff"), builder.build().unwrap()).unwrap();
    for args in [
        "--kind GPL --id 5 -o old",
        "--kind GPL --id 5 --json -o old",
        "--global-cfg old",
        "--global-cfg old --json",
    ] {
        std::fs::write(dir.join("old"), "old").unwrap();
        // A file may not grow past one block; the write then fails.
        let script = format!("trap '' XFSZ; ulimit -f 1; exec \"$0\" t.gff {args}");
        let out = Command::new("sh")
            .current_dir(&dir)
            .args(["-c", &script, env!("CARGO_BIN_EXE_gpl-disasm")])
            .output()
            .unwrap();
        assert_eq!(out.status.code(), Some(1), "{args}");
        assert_eq!(std::fs::read(dir.join("old")).unwrap(), b"old", "{args}");
        assert_eq!(std::fs::read_dir(&dir).unwrap().count(), 2, "{args}");
    }
}
