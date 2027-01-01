#![cfg(unix)]

use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;
use std::process::{Command, Output, Stdio};
use std::sync::{PoisonError, RwLock};
use std::{env, fs};

/// Held shared to start a program and exclusively to write one. A child
/// started by another test inherits every open file until its exec, and
/// Linux refuses to run a program that is open for writing (ETXTBSY).
static EXECUTABLES: RwLock<()> = RwLock::new(());

fn write_executable(write: impl FnOnce()) {
    let _guard = EXECUTABLES.write().unwrap_or_else(PoisonError::into_inner);
    write();
}

/// `Command::output`, with the lock held until the program has started.
fn output(command: &mut Command) -> Output {
    let child = {
        let _guard = EXECUTABLES.read().unwrap_or_else(PoisonError::into_inner);
        command
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .unwrap()
    };
    child.wait_with_output().unwrap()
}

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
        write_executable(|| {
            fs::copy(env!("CARGO_BIN_EXE_opends"), debug.join("opends")).unwrap();
        });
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
        write_executable(|| {
            fs::write(
            &disasm,
            r#"#!/usr/bin/env python3
import json
from pathlib import Path
import sys

for i, value in enumerate(("[Magnolia", "Magnolia.", "Field", "magnolia", r"back\slash", "-option"), 1):
    instruction = {"offset": 0, "opcode": 0x4F, "params": [[{"kind": "immediate_string", "value": value}]]}
    (Path(sys.argv[sys.argv.index("-o") + 1]) / f"GPL-{i}.json").write_text(json.dumps({"instructions": [instruction]}))
"#,
        )
        .unwrap();
        });
        fs::set_permissions(disasm, fs::Permissions::from_mode(0o755)).unwrap();
        workspace
    }

    fn opends(&self, args: &[&str]) -> Output {
        output(
            Command::new(self.0.join("target/debug/opends"))
                .current_dir(&self.0)
                .env("PATH", self.0.join("bin"))
                .args(args),
        )
    }

    /// A stand-in tool that prints its own path and arguments.
    fn echo_tool(&self, dir: &str, name: &str) {
        let path = self.0.join(dir).join(name);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        write_executable(|| {
            fs::write(
                &path,
                "#!/usr/bin/env python3\nimport sys\nprint(*sys.argv, sep='|')\n",
            )
            .unwrap();
        });
        fs::set_permissions(path, fs::Permissions::from_mode(0o755)).unwrap();
    }

    /// Runs opends and returns the echoed arguments.
    fn echoed(&self, args: &[&str]) -> Vec<String> {
        let result = self.opends(args);
        assert!(
            result.status.success(),
            "{args:?}: {}",
            String::from_utf8_lossy(&result.stderr)
        );
        let stdout = String::from_utf8(result.stdout).unwrap();
        stdout.trim_end().split('|').map(String::from).collect()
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
fn paths_starting_with_a_dash_stay_paths() {
    let workspace = Workspace::new("dash");
    workspace.echo_tool("target/debug", "gff-cat");
    workspace.echo_tool("target/debug", "region-render");
    workspace.echo_tool("tools/save-inspect", "save-inspect.py");
    fs::write(workspace.0.join("--json"), "GFFI").unwrap();
    fs::create_dir(workspace.0.join("-saves")).unwrap();
    fs::write(workspace.0.join("-saves/DARKRUN.GFF"), "GFFI").unwrap();
    for (args, want) in [
        (
            &["inspect", "--", "--json"][..],
            &["info", "--", "--json"][..],
        ),
        (
            &["inspect", "--", "-saves/DARKRUN.GFF"],
            &["--", "-saves/DARKRUN.GFF"],
        ),
        (
            &["render", "-o=-map.png", "--", "--json"],
            &["--output=-map.png", "--", "--json"],
        ),
        (
            &["extract", "--", "-x.gff"],
            &["extract", "--all", "--output=-x-extracted", "--", "-x.gff"],
        ),
    ] {
        assert_eq!(workspace.echoed(args)[1..], *want, "{args:?}");
    }

    // The real dialog-extract, down to the disassembler.
    let workspace = Workspace::new("debug-dash");
    let disasm = workspace.0.join("target/debug-dash/gpl-disasm");
    fs::rename(disasm, workspace.0.join("target/debug/gpl-disasm")).unwrap();
    fs::write(workspace.0.join("--json"), "").unwrap();
    let result = workspace.opends(&["find", "Field", "--", "--json"]);
    assert!(
        result.status.success(),
        "{}",
        String::from_utf8_lossy(&result.stderr)
    );
    assert!(String::from_utf8_lossy(&result.stdout).contains("GPL-3"));
}

/// opends #166.
#[test]
fn inspect_refuses_folders_whatever_their_name() {
    let workspace = Workspace::new("folder");
    for name in ["DARKRUN.GFF", "SAVE01.SAV", "plain"] {
        fs::create_dir(workspace.0.join(name)).unwrap();
        let result = workspace.opends(&["inspect", name]);
        let stderr = String::from_utf8_lossy(&result.stderr);
        assert_eq!(result.status.code(), Some(1));
        assert!(stderr.contains(&format!("{name} is a folder")), "{stderr}");
        assert!(!stderr.contains("dispatching"), "{stderr}");
    }
}

#[test]
fn truncated_png_headers_are_not_a_crash() {
    let workspace = Workspace::new("png");
    let mut png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR\0\0\0\x07\0\0\0\x05\x08\x03".to_vec();
    assert_eq!(png.len(), 26);
    for len in [23, 24, 25] {
        fs::write(workspace.0.join("cut.png"), &png[..len]).unwrap();
        let result = workspace.opends(&["inspect", "cut.png"]);
        let stdout = String::from_utf8_lossy(&result.stdout).into_owned();
        assert!(result.status.success(), "{len} bytes");
        assert!(stdout.contains("unrecognised magic bytes: 89 50 4e 47"));
    }
    png.extend([0u8; 100]);
    fs::write(workspace.0.join("ok.png"), &png).unwrap();
    let result = workspace.opends(&["inspect", "ok.png"]);
    assert!(String::from_utf8_lossy(&result.stdout).contains("PNG: 7x5, ColorType::Indexed"));
}

#[test]
fn tools_beside_opends_win_over_the_other_build() {
    let workspace = Workspace::new("both");
    workspace.echo_tool("target/debug", "gff-cat");
    workspace.echo_tool("target/release", "gff-cat");
    write_executable(|| {
        fs::copy(
            workspace.0.join("target/debug/opends"),
            workspace.0.join("target/release/opends"),
        )
        .unwrap();
    });
    for profile in ["debug", "release"] {
        let opends = workspace.0.join("target").join(profile).join("opends");
        let result = output(Command::new(opends).args(["extract", "x.gff"]));
        let stdout = String::from_utf8(result.stdout).unwrap();
        let want = workspace.0.join("target").join(profile).join("gff-cat");
        assert_eq!(stdout.split('|').next().unwrap(), want.to_string_lossy());
    }
    // Only the other build has it.
    workspace.echo_tool("target/release", "gpl-text");
    let stdout = String::from_utf8(workspace.opends(&["tools"]).stdout).unwrap();
    let row = stdout.lines().find(|l| l.starts_with("gpl-text")).unwrap();
    assert!(row.ends_with("target/release/gpl-text"), "{row}");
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
