//! The command line on made-up chunks: what is refused, and that a
//! refusal or a failed write leaves the files alone.

use std::fs;
use std::path::PathBuf;
use std::process::{Command, Output};

use gpl_disasm::disassemble;

const ENDIF: &str = "0000  67  gpl endif\n";

struct Dir(PathBuf);

impl Dir {
    fn new(name: &str) -> Self {
        let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("gpl-asm-{name}"));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir_all(&dir).unwrap();
        Self(dir)
    }
    fn write(&self, name: &str, bytes: impl AsRef<[u8]>) {
        fs::write(self.0.join(name), bytes).unwrap();
    }
    fn read(&self, name: &str) -> Vec<u8> {
        fs::read(self.0.join(name)).unwrap()
    }
    /// Write a listing of `chunk`, as `gpl-disasm --json` does.
    fn write_json(&self, name: &str, chunk: &[u8]) {
        self.write(name, serde_json::to_vec(&disassemble(chunk)).unwrap());
    }
    fn run(&self, args: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_gpl-asm"))
            .current_dir(&self.0)
            .args(args)
            .output()
            .unwrap()
    }
    fn ok(&self, args: &[&str]) -> String {
        let out = self.run(args);
        let err = String::from_utf8(out.stderr).unwrap();
        assert!(out.status.success(), "{args:?}: {err}");
        err
    }
    /// Run a command that must fail with `code`; return its message.
    fn fails(&self, code: i32, args: &[&str]) -> String {
        let out = self.run(args);
        let err = String::from_utf8(out.stderr).unwrap();
        assert_eq!(out.status.code(), Some(code), "{args:?}: {err}");
        err
    }
    fn names(&self, sub: &str) -> Vec<String> {
        let mut names: Vec<_> = fs::read_dir(self.0.join(sub))
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        names.sort();
        names
    }
}

fn edit(at: &str, old: &str, new: &str) -> String {
    format!("[[edit]]\n{at}\nbytes_old = \"{old}\"\nbytes_new = \"{new}\"\n")
}

#[test]
fn all_from_refuses_two_listings_for_one_chunk() {
    let d = Dir::new("collide");
    for sub in ["in", "out"] {
        fs::create_dir(d.0.join(sub)).unwrap();
    }
    d.write("in/a.asm", ENDIF);
    d.write("in/chunk.asm", ENDIF);
    d.write_json("in/chunk.json", &[0x67, 0x67]);
    d.write("out/chunk.bin", b"old");
    let err = d.fails(1, &["--all-from", "in", "-o", "out"]);
    let want = "Error: in/chunk.asm and in/chunk.json would both be written to \
                out/chunk.bin; nothing was written\n";
    assert_eq!(err, want);
    assert_eq!(d.names("out"), ["chunk.bin"]);
    assert_eq!(d.read("out/chunk.bin"), b"old");

    fs::rename(d.0.join("in/chunk.json"), d.0.join("in/b.json")).unwrap();
    let report = d.ok(&["--all-from", "in", "-o", "out"]);
    assert!(report.contains("encoded 3 chunks"), "{report}");
    assert_eq!(d.names("out"), ["a.bin", "b.bin", "chunk.bin"]);
    assert_eq!(d.read("out/b.bin"), [0x67, 0x67]);
    assert_eq!(d.read("out/chunk.bin"), [0x67]);
}

#[test]
fn a_dry_run_agrees_with_the_real_run() {
    let d = Dir::new("dry-run");
    let args = ["c.bin", "--patch", "p.toml"];
    // The second edit sees what the first one wrote.
    for (second, works) in [("67", false), ("00", true)] {
        d.write("c.bin", [0x67, 0x67]);
        let at = "at_offset = 0";
        d.write("p.toml", edit(at, "67", "00") + &edit(at, second, "01"));
        for dry in [true, false] {
            let mut args = args.to_vec();
            args.extend(dry.then_some("--dry-run"));
            if works {
                d.ok(&args);
            } else {
                assert!(d.fails(1, &args).contains("edit[1]: bytes_old fingerprint"));
            }
            let changed = works && !dry;
            let want = if changed { [0x01, 0x67] } else { [0x67, 0x67] };
            assert_eq!(d.read("c.bin"), want);
        }
    }
}

#[test]
fn a_dry_run_needs_a_patch() {
    let d = Dir::new("dry-run-alone");
    fs::create_dir(d.0.join("in")).unwrap();
    d.write("in/a.asm", ENDIF);
    d.write("out.bin", b"old");
    d.fails(2, &["in/a.asm", "--dry-run", "-o", "out.bin"]);
    d.fails(2, &["in/a.asm", "--text", "--dry-run", "-o", "out.bin"]);
    d.fails(2, &["--all-from", "in", "--dry-run", "-o", "out"]);
    assert_eq!(d.read("out.bin"), b"old");
    assert_eq!(d.names(""), ["in", "out.bin"]);
}

#[test]
fn an_offset_far_outside_the_chunk_is_an_error() {
    let d = Dir::new("far");
    d.write("c.bin", [0x67, 0x67]);
    for at in [
        "at = \"entry_0x0000 + 0xffffffffffffffff\"",
        "at = \"entry_0x0001 + 0xffffffffffffffff\"",
        "at_offset = 0x7fffffffffffffff",
        "at_offset = 2",
    ] {
        d.write("p.toml", edit(at, "67", "00"));
        d.fails(1, &["c.bin", "--patch", "p.toml"]);
    }
    assert_eq!(d.read("c.bin"), [0x67, 0x67]);
}

#[cfg(unix)]
#[test]
fn a_failed_write_keeps_the_old_file() {
    let d = Dir::new("full");
    fs::create_dir(d.0.join("in")).unwrap();
    fs::create_dir(d.0.join("out")).unwrap();
    let chunk = [0x67; 2000];
    d.write("c.bin", chunk);
    d.write("p.toml", edit("at_offset = 0", "67", "00"));
    d.write_json("in/l.json", &chunk);
    d.write("l.bin", b"old");
    d.write("out/l.bin", b"old");
    for args in [
        "c.bin --patch p.toml",
        "in/l.json -o l.bin",
        "--all-from in -o out",
    ] {
        // A file may not grow past one block; the write then fails.
        let script = format!("trap '' XFSZ; ulimit -f 1; exec \"$0\" {args}");
        let out = Command::new("sh")
            .current_dir(&d.0)
            .args(["-c", &script, env!("CARGO_BIN_EXE_gpl-asm")])
            .output()
            .unwrap();
        assert_eq!(out.status.code(), Some(1), "{args}");
    }
    assert_eq!(d.read("c.bin"), chunk);
    assert_eq!(d.read("l.bin"), b"old");
    assert_eq!(d.read("out/l.bin"), b"old");
    assert_eq!(d.names(""), ["c.bin", "in", "l.bin", "out", "p.toml"]);
    assert_eq!(d.names("out"), ["l.bin"], "no temporary file left");
}

/// opends #54: nothing the encoder could write would read back as the
/// text under the original engine.
#[test]
fn a_kind2_string_is_refused() {
    let d = Dir::new("kind2");
    let mut chunk = vec![0x4F, 0x00, 0x00, 0x92, 0x02];
    chunk.resize(5 + 299, 0x12);
    chunk.push(0x31);
    let result = disassemble(&chunk);
    assert!(result.aligned);
    d.write("l.asm", gpl_disasm::render_text(&result, true));
    d.write_json("l.json", &chunk);
    for listing in ["l.asm", "l.json"] {
        let err = d.fails(1, &[listing, "-o", "o.bin"]);
        assert!(err.contains("uncompressed (0x02) string"), "{err}");
    }
    assert_eq!(d.names(""), ["l.asm", "l.json"]);
}

#[test]
fn options_that_would_be_ignored_are_refused() {
    let d = Dir::new("conflicts");
    fs::create_dir(d.0.join("in")).unwrap();
    d.write("in/a.asm", ENDIF);
    d.write("c.bin", [0x67]);
    d.write("p.toml", edit("at_offset = 0", "67", "00"));
    d.fails(2, &["in/a.asm", "--all-from", "in", "-o", "out"]);
    d.fails(2, &["c.bin", "--patch", "p.toml", "--no-validate"]);
    assert_eq!(d.read("c.bin"), [0x67]);
    assert_eq!(d.names(""), ["c.bin", "in", "p.toml"]);
}

#[test]
fn a_closed_pipe_ends_it_quietly() {
    let d = Dir::new("pipe");
    d.write("a.asm", ENDIF);
    let (reader, writer) = std::io::pipe().unwrap();
    drop(reader);
    let out = Command::new(env!("CARGO_BIN_EXE_gpl-asm"))
        .current_dir(&d.0)
        .args(["a.asm", "--validate-only"])
        .stdout(writer)
        .stderr(std::process::Stdio::piped())
        .output()
        .unwrap();
    assert_eq!(String::from_utf8(out.stderr).unwrap(), "");
    assert!(out.status.success());
}
