#![cfg(unix)]

use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;
use std::process::{Command, Output};
use std::{env, fs};

struct Workspace(PathBuf);

impl Workspace {
    fn new(profile: &str) -> Self {
        let root =
            std::env::temp_dir().join(format!("opends-find-{}-{profile}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let workspace = Self(root);
        let root = &workspace.0;
        let python = env::split_paths(&env::var_os("PATH").unwrap())
            .map(|dir| dir.join("python3"))
            .find(|path| path.is_file())
            .unwrap()
            .canonicalize()
            .unwrap();
        let path_bin = root.join("bin");
        fs::create_dir(&path_bin).unwrap();
        symlink(python, path_bin.join("python3")).unwrap();
        let debug = root.join("target/debug");
        let tools = root.join("tools/dialog-extract");
        fs::create_dir_all(&debug).unwrap();
        fs::create_dir_all(&tools).unwrap();
        fs::write(root.join("Cargo.lock"), "").unwrap();
        fs::write(root.join("fixture.gff"), "").unwrap();
        fs::write(tools.join("VERSION"), "0.0.0\n").unwrap();
        fs::copy(env!("CARGO_BIN_EXE_opends"), debug.join("opends")).unwrap();
        fs::copy(
            concat!(
                env!("CARGO_MANIFEST_DIR"),
                "/../dialog-extract/dialog-extract.py"
            ),
            tools.join("dialog-extract.py"),
        )
        .unwrap();
        let bin_dir = root.join("target").join(profile);
        fs::create_dir_all(&bin_dir).unwrap();
        let disasm = bin_dir.join("gpl-disasm");
        fs::write(
            &disasm,
            r#"#!/usr/bin/env python3
import json
from pathlib import Path
import sys

for i, value in enumerate(("[Magnolia", "Magnolia.", "Field", "magnolia", r"back\slash", "-option"), 1):
    instruction = {"offset": 0, "opcode": 0x4F, "params": [[{"kind": "immediate_string", "value": value}]]}
    (Path(sys.argv[4]) / f"GPL-{i}.json").write_text(json.dumps({"instructions": [instruction]}))
"#,
        )
        .unwrap();
        fs::set_permissions(disasm, fs::Permissions::from_mode(0o755)).unwrap();
        workspace
    }

    fn opends(&self, args: &[&str]) -> Output {
        Command::new(self.0.join("target/debug/opends"))
            .current_dir(&self.0)
            .env("PATH", self.0.join("bin"))
            .args(args)
            .output()
            .unwrap()
    }

    fn assert_matches(&self, query: &str, ids: &[u8]) {
        let result = self.opends(&["find", "--", query, "fixture.gff"]);
        assert!(
            result.status.success(),
            "{}",
            String::from_utf8_lossy(&result.stderr)
        );
        let json = String::from_utf8(result.stdout).unwrap();
        for id in 1..=6u8 {
            assert_eq!(
                json.contains(&format!(r#""chunk":"GPL-{id}""#))
                    || json.contains(&format!(r#""chunk": "GPL-{id}""#)),
                ids.contains(&id),
                "query {query:?}, chunk {id}",
            );
        }
    }
}

impl Drop for Workspace {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn find_matches_literal_punctuation_and_case() {
    let workspace = Workspace::new("release");
    workspace.assert_matches("[", &[1]);
    workspace.assert_matches(".", &[2]);
    workspace.assert_matches("\\", &[5]);
    workspace.assert_matches("Magnolia", &[1, 2]);
    workspace.assert_matches("-option", &[6]);
}

#[test]
fn find_uses_the_debug_disassembler_listed_by_tools() {
    let workspace = Workspace::new("debug");
    let tools = workspace.opends(&["tools"]);
    assert!(tools.status.success());
    let stdout = String::from_utf8(tools.stdout).unwrap();
    assert!(
        stdout.contains(
            &*workspace
                .0
                .join("target/debug/gpl-disasm")
                .to_string_lossy()
        )
    );
    workspace.assert_matches("Field", &[3]);
}
