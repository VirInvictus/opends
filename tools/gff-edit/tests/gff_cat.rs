//! The `gff-cat` program on a small synthetic GFF.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use gff_edit::{FourCC, Gff, GffBuilder};

const TEXT: FourCC = FourCC(*b"TEXT");
const GPL: FourCC = FourCC(*b"GPL ");

fn scratch(name: &str) -> (PathBuf, PathBuf) {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(format!("gff-cat-{name}"));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let mut builder = GffBuilder::new();
    builder.add_chunk(TEXT, 1, b"Hello\r\n".to_vec());
    builder.add_chunk(TEXT, 2, b"World\r\n".to_vec());
    builder.add_chunk(GPL, 7, vec![0x67, 0x31]);
    let gff = dir.join("game.gff");
    fs::write(&gff, builder.build().unwrap()).unwrap();
    (dir, gff)
}

fn gff_cat(args: &[&str]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_gff-cat"))
        .args(args)
        .output()
        .unwrap()
}

fn ok(args: &[&str]) -> String {
    let run = gff_cat(args);
    let err = String::from_utf8_lossy(&run.stderr);
    assert!(run.status.success(), "{args:?}: {err}");
    String::from_utf8(run.stdout).unwrap()
}

fn chunk(gff: &Path, kind: FourCC, id: i32) -> Vec<u8> {
    Gff::open(gff).unwrap().read(kind, id).unwrap().to_vec()
}

fn text(path: &Path) -> &str {
    path.to_str().unwrap()
}

#[test]
fn info_list_and_what_describe_the_file() {
    let (_dir, gff) = scratch("describe");
    let gff = text(&gff);
    let info: serde_json::Value = serde_json::from_str(&ok(&["info", gff, "--json"])).unwrap();
    assert_eq!(info["size"], fs::metadata(gff).unwrap().len());
    assert_eq!(info["types"].as_array().unwrap().len(), 2);
    assert!(ok(&["info", gff]).contains("TEXT"));

    let list: serde_json::Value = serde_json::from_str(&ok(&["list", gff, "--json"])).unwrap();
    let rows: Vec<_> = list
        .as_array()
        .unwrap()
        .iter()
        .map(|c| (c["kind"].as_str().unwrap(), c["id"].as_i64().unwrap()))
        .collect();
    assert_eq!(rows, [("TEXT", 1), ("TEXT", 2), ("GPL ", 7)]);
    // opcode-fuzz reads this table: quoted kind, then the id.
    let table = ok(&["list", gff]);
    let row = table.lines().find(|l| l.contains("'GPL '")).unwrap();
    let columns: Vec<_> = row.split_whitespace().collect();
    assert_eq!((columns[2], *columns.last().unwrap()), ("7", "2"));

    let what = ok(&["what", gff, "TEXT", "2"]);
    assert!(
        what.contains("TEXT id=2  (7 bytes)") && what.contains("World"),
        "{what}"
    );
    assert!(ok(&["what", gff, "GPL", "7"]).contains("gpl-disasm"));
    assert!(!gff_cat(&["what", gff, "GPL", "8"]).status.success());
}

#[test]
fn extract_and_replace_one_chunk() {
    let (dir, gff) = scratch("replace");
    let (one, out) = (dir.join("one.bin"), dir.join("out.gff"));
    ok(&["extract", text(&gff), "GPL", "7", "-o", text(&one)]);
    assert_eq!(fs::read(&one).unwrap(), [0x67, 0x31]);

    let before = fs::read(&gff).unwrap();
    let replace = [
        "replace",
        text(&gff),
        "GPL",
        "7",
        text(&one),
        "-o",
        text(&out),
    ];
    ok(&replace);
    assert_eq!(fs::read(&out).unwrap(), before, "same bytes, same file");
    for size in [1usize, 500] {
        fs::write(&one, vec![0x67; size]).unwrap();
        ok(&replace);
        assert_eq!(chunk(&out, GPL, 7), vec![0x67; size]);
        assert_eq!(chunk(&out, TEXT, 2), b"World\r\n");
    }
    assert_eq!(
        fs::read(&gff).unwrap(),
        before,
        "the input is never written"
    );

    fs::remove_file(&out).unwrap();
    let missing = [
        "replace",
        text(&gff),
        "GPL",
        "8",
        text(&one),
        "-o",
        text(&out),
    ];
    assert!(!gff_cat(&missing).status.success());
    assert!(!out.exists());
}

#[test]
fn text_dumps_pack_back() {
    let (dir, gff) = scratch("text");
    let (dump, out) = (dir.join("dump"), dir.join("out.gff"));
    ok(&["dump-text", text(&gff), "-o", text(&dump)]);
    let mut names: Vec<_> = fs::read_dir(&dump)
        .unwrap()
        .map(|e| e.unwrap().file_name().into_string().unwrap())
        .collect();
    names.sort();
    assert_eq!(names, ["TEXT-1.txt", "TEXT-2.txt"]);

    let pack = ["pack-text", text(&gff), text(&dump), "-o", text(&out)];
    ok(&pack);
    assert_eq!(fs::read(&out).unwrap(), fs::read(&gff).unwrap());
    fs::write(dump.join("TEXT-1.txt"), b"A much longer greeting\r\n").unwrap();
    fs::write(dump.join("TEXT-2.txt"), b"Moon\r\n").unwrap();
    ok(&pack);
    assert_eq!(chunk(&out, TEXT, 1), b"A much longer greeting\r\n");
    assert_eq!(chunk(&out, TEXT, 2), b"Moon\r\n");
    assert_eq!(chunk(&out, GPL, 7), [0x67, 0x31]);
}
