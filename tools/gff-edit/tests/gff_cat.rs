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

/// Run gff-cat where no file may grow past a kilobyte.
#[cfg(unix)]
fn gff_cat_small_files(args: &[&str]) -> Output {
    Command::new("sh")
        .args(["-c", "trap '' XFSZ; ulimit -f 1; exec \"$0\" \"$@\""])
        .arg(env!("CARGO_BIN_EXE_gff-cat"))
        .args(args)
        .output()
        .unwrap()
}

#[cfg(unix)]
#[test]
fn a_failed_write_leaves_the_old_file() {
    let (dir, gff) = scratch("failed-write");
    let (dump, big) = (dir.join("dump"), dir.join("big.bin"));
    fs::create_dir(&dump).unwrap();
    fs::write(dump.join("TEXT-1.txt"), [b'x'; 5000]).unwrap();
    fs::write(&big, [0x67; 5000]).unwrap();
    let before = fs::read(&gff).unwrap();
    let (gff, big, dump) = (text(&gff), text(&big), text(&dump));
    let new = dir.join("new.gff");
    let (big_dir, padded) = scratch("failed-write-big");
    ok(&["replace", gff, "GPL", "7", big, "-o", text(&padded)]);
    assert!(big_dir.is_dir());
    let padded = text(&padded);
    for output in [gff, text(&new)] {
        for args in [
            &["replace", gff, "GPL", "7", big, "-o", output][..],
            &["pack-text", gff, dump, "-o", output],
            &["extract", padded, "GPL", "7", "-o", output],
        ] {
            let run = gff_cat_small_files(args);
            let err = String::from_utf8_lossy(&run.stderr).into_owned();
            assert!(!run.status.success() && err.contains("writing"), "{err}");
            assert_eq!(fs::read(gff).unwrap(), before);
            assert_eq!(fs::read_dir(&dir).unwrap().count(), 3, "nothing left over");
        }
    }
    ok(&["replace", gff, "GPL", "7", big, "-o", gff]);
    assert_eq!(chunk(Path::new(gff), GPL, 7), [0x67; 5000]);
}

#[test]
fn pack_text_refuses_two_files_for_one_chunk() {
    for (one, two) in [("TEXT-1.txt", "TEXT-01.txt"), ("GPL-7.txt", "GPL -7.txt")] {
        let (dir, gff) = scratch("collide");
        let (dump, out) = (dir.join("dump"), dir.join("out.gff"));
        fs::create_dir(&dump).unwrap();
        fs::write(dump.join(one), "a").unwrap();
        fs::write(dump.join(two), "b").unwrap();
        let run = gff_cat(&["pack-text", text(&gff), text(&dump), "-o", text(&out)]);
        let err = String::from_utf8(run.stderr).unwrap();
        assert!(!run.status.success() && !out.exists());
        assert!(err.contains(one) && err.contains(two), "{err}");
    }
}

#[test]
fn pack_text_reads_the_gff_also_with_nothing_to_pack() {
    let (dir, gff) = scratch("empty");
    let (empty, out) = (dir.join("empty"), dir.join("out.gff"));
    fs::create_dir(&empty).unwrap();
    ok(&["pack-text", text(&gff), text(&empty), "-o", text(&out)]);
    assert_eq!(fs::read(&out).unwrap(), fs::read(&gff).unwrap());
    fs::remove_file(&out).unwrap();
    fs::write(&gff, "NOT_A_GFF").unwrap();
    let pack = ["pack-text", text(&gff), text(&empty), "-o", text(&out)];
    assert!(!gff_cat(&pack).status.success());
    assert!(!out.exists());
}

#[test]
fn info_counts_what_the_table_holds() {
    // TEXT/3 is segmented; its type claims 99 chunks, the table has one.
    let words = |words: &[u32]| -> Vec<u8> { words.iter().flat_map(|w| w.to_le_bytes()).collect() };
    let toc = [
        &words(&[8, 0])[..],
        &2u16.to_le_bytes(),
        b"GFFI",
        &words(&[1, 1, 30, 12]),
        b"TEXT",
        &words(&[99 | gff_edit::SEGMENTED_FLAG, 1, 0, 1, 3, 1]),
    ]
    .concat();
    let head = words(&[0x30000, 28, 42, toc.len() as u32, 0, 1]);
    let file = [b"GFFI", &head[..], b"hi", &words(&[1, 28, 2]), &toc].concat();
    let (_dir, gff) = scratch("counts");
    fs::write(&gff, file).unwrap();
    let info = ok(&["info", text(&gff)]);
    assert!(
        info.contains("2 total (1 indexed, 1 resolved segmented)"),
        "{info}"
    );
}

#[test]
fn negative_ids_survive_dump_and_pack() {
    let (dir, gff) = scratch("negative");
    let name = FourCC(*b"NAME");
    let mut builder = GffBuilder::new();
    builder.add_chunk(TEXT, -1, b"minus one".to_vec());
    builder.add_chunk(TEXT, 1, b"one".to_vec());
    builder.add_chunk(name, i32::MIN, b"least".to_vec());
    builder.add_chunk(GPL, -7, vec![0x67]);
    fs::write(&gff, builder.build().unwrap()).unwrap();
    let (dump, out) = (dir.join("dump"), dir.join("out.gff"));
    ok(&["dump-text", text(&gff), "-o", text(&dump)]);
    assert!(dump.join("TEXT--1.txt").is_file());
    // A folder is no chunk, whatever its name.
    fs::create_dir(dump.join("notes.txt")).unwrap();
    let pack = ["pack-text", text(&gff), text(&dump), "-o", text(&out)];
    ok(&pack);
    assert_eq!(fs::read(&out).unwrap(), fs::read(&gff).unwrap());

    fs::write(dump.join("TEXT--1.txt"), "MINUS ONE").unwrap();
    fs::write(dump.join("NAME--2147483648.txt"), "LEAST").unwrap();
    fs::write(dump.join("GPL--7.txt"), [0x31]).unwrap();
    ok(&pack);
    assert_eq!(chunk(&out, TEXT, -1), b"MINUS ONE");
    assert_eq!(chunk(&out, TEXT, 1), b"one");
    assert_eq!(chunk(&out, name, i32::MIN), b"LEAST");
    assert_eq!(chunk(&out, GPL, -7), [0x31]);

    for bad in ["TEXT.txt", "TEXT-.txt", "TEXT---1.txt"] {
        fs::write(dump.join(bad), "x").unwrap();
        assert!(!gff_cat(&pack).status.success(), "{bad}");
        fs::remove_file(dump.join(bad)).unwrap();
    }
}

/// `-o /dev/stdout` with stdout sent to a file: the file is written
/// through the open stream, not replaced behind the shell's back.
#[cfg(target_os = "linux")]
#[test]
fn an_open_stream_is_written_not_replaced() {
    let (dir, gff) = scratch("stream");
    std::os::unix::fs::symlink("/dev/stdout", dir.join("link")).unwrap();
    let to = dir.join("to.bin");
    for output in [
        "/dev/stdout",
        "/dev/fd/1",
        "/proc/self/fd/1",
        "link",
        "/dev/fd/3",
    ] {
        let fd = if output.ends_with('3') { "3" } else { "1" };
        let script = format!(
            "{{ printf 'a '; \"$0\" extract game.gff TEXT 1 -o {output}; printf ' b'; }} 1>to.bin {}",
            if fd == "3" { "3>>to.bin" } else { "" }
        );
        let run = Command::new("sh")
            .current_dir(&dir)
            .args(["-c", &script, env!("CARGO_BIN_EXE_gff-cat")])
            .output()
            .unwrap();
        let err = String::from_utf8_lossy(&run.stderr);
        assert!(run.status.success() && err.is_empty(), "{output}: {err}");
        let got = fs::read(&to).unwrap();
        if fd == "1" {
            assert_eq!(got, b"a Hello\r\n b", "{output}");
        } else {
            assert!(got.starts_with(b"a "), "{output}");
        }
    }
    assert!(gff.is_file() && dir.join("link").is_symlink());
    assert_eq!(fs::read_dir(&dir).unwrap().count(), 3, "nothing left over");
}
