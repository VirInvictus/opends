//! The command line on a synthetic GFF, and an export/import round
//! trip over the shipped scripts when `.games/` is there.

use gff_edit::{FourCC, Gff, GffBuilder};
use gpl_disasm::{StringSubType, darksun_tools_codec::pack};
use gpl_text::batch::{export, import};
use serde_json::{Value, json};
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

/// "Hello" as the original engine reads kind-2 strings, and a Russian
/// word as Dark Sun Recompiled and as the STORM TEAM translation do
/// (opends #54). The engine reads 299 bytes of each.
const KIND2: [&[u8]; 3] = [
    &[0x12, 0x19, 0x1B, 0x1B, 0x1B],
    &[0xCF, 0xF0, 0xE8, 0xE2, 0xE5, 0xF2, 0x03],
    &[0xE3, 0x38, 0x2A, 0xA8, 0x69, 0xB8, 0xC0],
];

/// `gpl print string TEXT, 7`: the string is not the last operand.
fn print(text: &str) -> Vec<u8> {
    let mut chunk = vec![0x4F, 0x92, 0x05];
    chunk.extend(pack(text).unwrap());
    chunk.extend([0x00, 0x07]);
    chunk
}

fn gff(gpl: [&str; 2], mas: &str) -> Vec<u8> {
    let mut b = GffBuilder::new();
    b.add_chunk(FourCC(*b"GPL "), 5, [print(gpl[0]), print(gpl[1])].concat());
    b.add_chunk(FourCC(*b"MAS "), 5, print(mas));
    b.add_chunk(FourCC(*b"TEXT"), 5, b"not a script".to_vec());
    b.build().unwrap()
}

struct Dir(PathBuf);

impl Dir {
    fn new(name: &str) -> Self {
        let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(name);
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let dir = Self(dir);
        std::fs::write(dir.path("in.gff"), gff(["Hello", "World"], "Hi")).unwrap();
        dir
    }
    fn path(&self, name: &str) -> PathBuf {
        self.0.join(name)
    }
    fn run(&self, args: &[&str]) -> Output {
        Command::new(env!("CARGO_BIN_EXE_gpl-text"))
            .current_dir(&self.0)
            .args(args)
            .output()
            .unwrap()
    }
    fn ok(&self, args: &[&str]) {
        let out = self.run(args);
        let err = String::from_utf8_lossy(&out.stderr);
        assert!(out.status.success(), "{args:?}: {err}");
    }
    /// Run a command that must fail, and return its message.
    fn fails(&self, args: &[&str]) -> String {
        let out = self.run(args);
        assert_eq!(out.status.code(), Some(1), "{args:?}");
        String::from_utf8(out.stderr).unwrap()
    }
    fn names(&self) -> Vec<String> {
        let mut names: Vec<_> = std::fs::read_dir(&self.0)
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        names.sort();
        names
    }
    fn table(&self) -> Value {
        serde_json::from_slice(&std::fs::read(self.path("s.json")).unwrap()).unwrap()
    }
    fn set_table(&self, table: &Value) {
        std::fs::write(self.path("s.json"), table.to_string()).unwrap();
    }
}

#[test]
fn edit_writes_in_place_or_to_a_new_file() {
    let d = Dir::new("edit");
    let edit = ["edit", "in.gff", "--id", "5", "--index", "0", "--text"];
    d.ok(&[&edit[..], &["Howdy", "-o", "out.gff"]].concat());
    assert_eq!(
        std::fs::read(d.path("out.gff")).unwrap(),
        gff(["Howdy", "World"], "Hi")
    );
    assert_eq!(
        std::fs::read(d.path("in.gff")).unwrap(),
        gff(["Hello", "World"], "Hi")
    );
    assert!(
        d.fails(&[&edit[..], &["Too long"]].concat())
            .contains("exactly 5")
    );
    let missing = ["edit", "in.gff", "--id", "5", "--index", "2", "--text", "x"];
    assert!(d.fails(&missing).contains("out of range"));
    d.ok(&[&edit[..], &["Howdy"]].concat());
    assert_eq!(
        std::fs::read(d.path("in.gff")).unwrap(),
        gff(["Howdy", "World"], "Hi")
    );
    assert_eq!(d.names(), ["in.gff", "out.gff"], "no temporary file left");
}

#[cfg(unix)]
#[test]
fn an_edit_through_a_symlink_keeps_the_link_and_the_mode() {
    use std::os::unix::fs::PermissionsExt;
    let d = Dir::new("symlink");
    std::os::unix::fs::symlink("in.gff", d.path("link.gff")).unwrap();
    let mode = std::fs::Permissions::from_mode(0o640);
    std::fs::set_permissions(d.path("in.gff"), mode).unwrap();
    d.ok(&[
        "edit", "link.gff", "--kind", "MAS", "--id", "5", "--index", "0", "--text", "Jo",
    ]);
    assert!(d.path("link.gff").is_symlink());
    assert_eq!(
        std::fs::read(d.path("in.gff")).unwrap(),
        gff(["Hello", "World"], "Jo")
    );
    let mode = d.path("in.gff").metadata().unwrap().permissions().mode();
    assert_eq!(mode & 0o777, 0o640);
}

#[test]
fn text_after_a_kind2_string_can_be_edited() {
    let d = Dir::new("kind2");
    for start in KIND2 {
        let mut kind2 = vec![0x4F, 0x92, 0x02];
        kind2.extend(start);
        kind2.resize(3 + 299, 0x67);
        kind2.extend([0x00, 0x07]);
        let with = |text| {
            let mut b = GffBuilder::new();
            let chunk = [kind2.clone(), print(text)].concat();
            b.add_chunk(FourCC(*b"GPL "), 5, chunk);
            b.build().unwrap()
        };
        std::fs::write(d.path("in.gff"), with("World")).unwrap();
        let edit = ["edit", "in.gff", "--id", "5", "--text", "Howdy", "--index"];
        let refused = d.fails(&[&edit[..], &["0"]].concat());
        assert!(refused.contains("not editable"), "{refused}");
        d.ok(&[&edit[..], &["1"]].concat());
        assert_eq!(std::fs::read(d.path("in.gff")).unwrap(), with("Howdy"));
    }
}

#[test]
fn export_translate_import() {
    let d = Dir::new("batch");
    d.ok(&["export", "in.gff", "--all", "-o", "s.json"]);
    let mut table = d.table();
    assert_eq!(table["schema_version"], 1);
    assert_eq!(
        table["strings"][1],
        json!({
            "kind": "GPL", "id": 5, "index": 1, "payload_offset": 14, "packed_len": 6,
            "sub_type": table["strings"][1]["sub_type"], "original": "World", "replacement": null,
        })
    );
    assert_eq!(table["strings"].as_array().unwrap().len(), 3);
    // A table with translations in it is not overwritten.
    let again = d.fails(&["export", "in.gff", "--all", "-o", "s.json"]);
    assert!(again.contains("s.json"));

    table["strings"][1]["replacement"] = json!("Monde");
    table["strings"][2]["replacement"] = json!("Yo");
    d.set_table(&table);
    d.ok(&["import", "in.gff", "s.json", "--dry-run", "-o", "out.gff"]);
    assert!(!d.path("out.gff").exists());
    d.ok(&["import", "in.gff", "s.json", "-o", "out.gff"]);
    assert_eq!(
        std::fs::read(d.path("out.gff")).unwrap(),
        gff(["Hello", "Monde"], "Yo")
    );
}

#[test]
fn a_bad_entry_stops_the_whole_import() {
    let d = Dir::new("batch-bad");
    d.ok(&["export", "in.gff", "--id", "5", "-o", "s.json"]);
    let mut good = d.table();
    assert_eq!(good["strings"].as_array().unwrap().len(), 2);
    good["strings"][0]["replacement"] = json!("Howdy");
    let import = ["import", "in.gff", "s.json", "-o", "out.gff"];
    for (field, value, message) in [
        ("replacement", json!("Too long"), "exactly 5"),
        ("replacement", json!("Mond\u{e9}"), "non-7-bit"),
        ("original", json!("Other"), "as it was exported"),
        ("payload_offset", json!(2), "as it was exported"),
        ("index", json!(9), "as it was exported"),
        ("kind", json!("TEXT"), "not a script chunk"),
        ("id", json!(6), "6"),
        ("typo", json!(1), "typo"),
    ] {
        let mut table = good.clone();
        table["strings"][1][field] = value;
        d.set_table(&table);
        let error = d.fails(&import);
        assert!(error.contains(message), "{field}: {error}");
    }
    let mut twice = good.clone();
    twice["strings"][1] = good["strings"][0].clone();
    d.set_table(&twice);
    assert!(d.fails(&import).contains("twice"));
    let mut newer = good.clone();
    newer["schema_version"] = json!(2);
    d.set_table(&newer);
    assert!(d.fails(&import).contains("schema_version 2"));
    assert_eq!(d.names(), ["in.gff", "s.json"]);
}

#[test]
fn every_shipped_string_survives_a_round_trip() {
    let games = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../.games");
    for game in ["ds1", "ds2"] {
        let Ok(bytes) = std::fs::read(games.join(game).join("GPLDATA.GFF")) else {
            eprintln!("skipping {game}: no game files");
            continue;
        };
        let gff = Gff::from_bytes(bytes.clone()).unwrap();
        let chunks: Vec<_> = gff
            .chunks()
            .iter()
            .filter(|c| matches!(&c.kind.0, b"GPL " | b"MAS "))
            .map(|c| (c.kind, c.id))
            .collect();
        let (mut table, _) = export(&gff, &chunks).unwrap();
        assert!(table.strings.len() > 10_000);
        for entry in &mut table.strings {
            entry.replacement = Some(entry.original.clone());
        }
        let (same, changed) = import(&gff, &table, false).unwrap();
        assert!(same == bytes && changed == 0, "{game}");
        // Change every packed string with an e, then change it back.
        for entry in &mut table.strings {
            if entry.sub_type != StringSubType::Compressed {
                continue;
            }
            entry.replacement = Some(entry.original.replace('e', "3"));
        }
        let (new, changed) = import(&gff, &table, false).unwrap();
        assert!(changed > 1000 && new.len() == bytes.len());
        let (mut back, _) = export(&Gff::from_bytes(new.clone()).unwrap(), &chunks).unwrap();
        for (entry, old) in back.strings.iter_mut().zip(&table.strings) {
            entry.replacement = Some(old.original.clone());
        }
        let (restored, _) = import(&Gff::from_bytes(new).unwrap(), &back, false).unwrap();
        assert!(restored == bytes, "{game}");
    }
}

#[test]
fn shorter_text_needs_the_flag() {
    let d = Dir::new("shorter");
    std::fs::write(
        d.path("in.gff"),
        gff(["Hello there", "World"], "Hello there"),
    )
    .unwrap();
    let edit = [
        "edit", "in.gff", "--id", "5", "--index", "0", "--text", "Hi",
    ];
    assert!(d.fails(&edit).contains("exactly 11"));
    d.ok(&[&edit[..], &["--allow-shorter", "-o", "edited.gff"]].concat());

    d.ok(&["export", "in.gff", "--all", "-o", "s.json"]);
    let mut table = d.table();
    table["strings"][0]["replacement"] = json!("Hi");
    d.set_table(&table);
    let import = ["import", "in.gff", "s.json", "-o", "out.gff"];
    assert!(d.fails(&import).contains("exactly 11"));
    d.ok(&[&import[..], &["--allow-shorter"]].concat());
    let out = std::fs::read(d.path("out.gff")).unwrap();
    assert_eq!(out, std::fs::read(d.path("edited.gff")).unwrap());
    assert_eq!(
        out.len(),
        std::fs::metadata(d.path("in.gff")).unwrap().len() as usize
    );

    table["strings"][2]["replacement"] = json!("Hi");
    d.set_table(&table);
    let error = d.fails(&[&import[..], &["--allow-shorter"]].concat());
    assert!(
        error.contains("MAS 5") && error.contains("only GPL chunks"),
        "{error}"
    );
}

#[test]
fn list_ends_quietly_when_the_pipe_closes() {
    let d = Dir::new("pipe");
    let mut b = GffBuilder::new();
    b.add_chunk(FourCC(*b"GPL "), 5, print("Hello").repeat(5000));
    std::fs::write(d.path("in.gff"), b.build().unwrap()).unwrap();
    let mut child = Command::new(env!("CARGO_BIN_EXE_gpl-text"))
        .current_dir(&d.0)
        .args(["list", "in.gff", "--id", "5"])
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped())
        .spawn()
        .unwrap();
    drop(child.stdout.take());
    let out = child.wait_with_output().unwrap();
    assert!(out.status.success());
    assert_eq!(String::from_utf8(out.stderr).unwrap(), "");
}

/// Shorten every string that qualifies in the shipped scripts.
#[test]
fn shipped_strings_can_be_shortened() {
    let games = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../.games");
    for game in ["ds1", "ds2"] {
        let Ok(gff) = Gff::open(games.join(game).join("GPLDATA.GFF")) else {
            eprintln!("skipping {game}: no game files");
            continue;
        };
        let (mut done, mut refused) = (0, 0);
        for chunk in gff.chunks().iter().filter(|c| c.kind.0 == *b"GPL ") {
            let bytes = gff.read_chunk(chunk);
            let (spans, _) = gpl_text::collect_spans(bytes);
            let short: Vec<_> = spans
                .iter()
                .filter(|s| s.sub_type == StringSubType::Compressed && s.text.len() > 12)
                .map(|s| (s.index, s.text.chars().take(5).collect::<String>()))
                .collect();
            let shorten = |edits: &[(usize, &str)]| {
                gpl_text::replace_strings_shorter(chunk.kind, bytes, edits)
            };
            let all: Vec<_> = short.iter().map(|(i, t)| (*i, t.as_str())).collect();
            // All at once where a chunk has no menu, else a few by themselves.
            if shorten(&all).is_ok() {
                done += all.len();
            } else {
                for edit in all.iter().take(8) {
                    match shorten(&[*edit]) {
                        Ok(_) => done += 1,
                        Err(gpl_text::TextEditError::CannotShorten { .. }) => refused += 1,
                        Err(e) => panic!("{game} GPL {} {edit:?}: {e}", chunk.id),
                    }
                }
            }
        }
        assert!(done > 500 && refused > 100, "{game}: {done} / {refused}");
    }
}
