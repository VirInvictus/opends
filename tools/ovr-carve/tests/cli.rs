//! The `ovr-carve` program on the synthetic EXE, with ovr-map.py
//! producing the map as it does for a real one.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use ovr_carve::{DEFAULT_LOAD_SEGMENT, carve, fixture, fixture_map};

fn ovr_carve(args: &[&str], paths: &[&Path]) -> Output {
    Command::new(env!("CARGO_BIN_EXE_ovr-carve"))
        .env_remove("OVR_MAP_PY")
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .args(args)
        .args(paths)
        .output()
        .unwrap()
}

#[test]
fn carve_then_verify() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("ovr-carve-cli");
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let exe = dir.join("DSUN.EXE");
    fs::write(&exe, fixture()).unwrap();
    let flat = dir.join("DSUN.ovrflat.exe");
    let want = carve(&fixture(), &fixture_map(), DEFAULT_LOAD_SEGMENT).unwrap();

    // The default name is beside the input.
    let run = ovr_carve(&["carve", "--json"], &[&exe]);
    let err = String::from_utf8_lossy(&run.stderr);
    assert!(run.status.success(), "{err}");
    assert_eq!(fs::read(&flat).unwrap(), want.output);
    assert_eq!(fs::read(&exe).unwrap(), fixture());
    let report: serde_json::Value = serde_json::from_slice(&run.stdout).unwrap();
    assert_eq!(report["stats"]["applied"], 2);
    assert_eq!(report["load_segment"], DEFAULT_LOAD_SEGMENT);
    assert_eq!(report["output"], flat.to_str().unwrap());

    assert!(ovr_carve(&["verify"], &[&exe, &flat]).status.success());

    // An existing file is kept unless --force is given.
    fs::write(&flat, b"mine").unwrap();
    let run = ovr_carve(&["carve"], &[&exe]);
    assert!(!run.status.success());
    assert!(String::from_utf8_lossy(&run.stderr).contains("--force"));
    assert_eq!(fs::read(&flat).unwrap(), b"mine");
    assert!(!ovr_carve(&["verify"], &[&exe, &flat]).status.success());
    assert!(ovr_carve(&["carve", "--force"], &[&exe]).status.success());
    assert_eq!(fs::read(&flat).unwrap(), want.output);

    // Not an overlaid EXE: an error, and nothing is written.
    let plain = dir.join("PLAIN.EXE");
    fs::write(&plain, b"MZ").unwrap();
    assert!(!ovr_carve(&["carve"], &[&plain]).status.success());
    assert!(!dir.join("PLAIN.ovrflat.exe").exists());
}

/// opends #140.
#[test]
fn a_leading_dash_is_a_path_and_two_maps_are_refused() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("ovr-carve-dash");
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    fs::write(dir.join("-DSUN.EXE"), fixture()).unwrap();
    let run = |args: &[&str]| {
        Command::new(env!("CARGO_BIN_EXE_ovr-carve"))
            .env_remove("OVR_MAP_PY")
            .env("PYTHONDONTWRITEBYTECODE", "1")
            .current_dir(&dir)
            .args(args)
            .output()
            .unwrap()
    };
    let out = run(&["carve", "-o", "out.exe", "--", "-DSUN.EXE"]);
    assert!(
        out.status.success(),
        "{}",
        String::from_utf8_lossy(&out.stderr)
    );
    let out = run(&["verify", "--", "-DSUN.EXE", "out.exe"]);
    assert!(out.status.success());

    let both = ["--map", "m.json", "--ovr-map", "ovr-map.py"];
    for command in [
        &["carve", "x.exe", "-o", "no.exe"][..],
        &["verify", "x.exe", "out.exe"],
    ] {
        let out = run(&[command, &both].concat());
        assert_eq!(out.status.code(), Some(2), "{command:?}");
        assert!(String::from_utf8_lossy(&out.stderr).contains("cannot be used with"));
    }
    assert!(!dir.join("no.exe").exists());
}

/// opends #166.
#[test]
fn a_bad_output_is_refused_before_ovr_map_runs() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("ovr-carve-output");
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let exe = dir.join("DSUN.EXE");
    fs::write(&exe, fixture()).unwrap();
    let same = dir.join("sub/../DSUN.EXE");
    fs::create_dir(dir.join("sub")).unwrap();
    let mut cases = vec![(exe.clone(), "is the input"), (same, "is the input")];
    #[cfg(unix)]
    for (name, target, want) in [
        ("link.exe", "DSUN.EXE", "is the input"),
        ("dangling.exe", "missing", "--force"),
    ] {
        std::os::unix::fs::symlink(target, dir.join(name)).unwrap();
        cases.push((dir.join(name), want));
    }
    for (out, want) in &cases {
        for force in [&[][..], &["--force"]] {
            if force.len() == 1 && *want == "--force" {
                continue;
            }
            let args = [&["carve", "--ovr-map", "missing.py"][..], force, &["-o"]].concat();
            let run = ovr_carve(&args, &[out, &exe]);
            let err = String::from_utf8_lossy(&run.stderr);
            assert_eq!(run.status.code(), Some(1), "{}", out.display());
            assert!(err.contains(want), "{}: {err}", out.display());
        }
    }
    assert_eq!(fs::read(&exe).unwrap(), fixture());
    assert!(!dir.join("missing").exists());
}

/// opends #166: a new file takes the old one's place, so a failed write
/// leaves the old one whole. The second name keeps the old file.
#[test]
fn the_old_output_is_replaced_not_written_over() {
    let dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join("ovr-carve-replace");
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir).unwrap();
    let (exe, out) = (dir.join("DSUN.EXE"), dir.join("out.exe"));
    fs::write(&exe, fixture()).unwrap();
    fs::write(&out, b"old").unwrap();
    fs::hard_link(&out, dir.join("kept.exe")).unwrap();
    let run = ovr_carve(&["carve", "--force", "-o"], &[&out, &exe]);
    assert!(run.status.success());
    let want = carve(&fixture(), &fixture_map(), DEFAULT_LOAD_SEGMENT).unwrap();
    assert_eq!(fs::read(&out).unwrap(), want.output);
    assert_eq!(fs::read(dir.join("kept.exe")).unwrap(), b"old");
    assert_eq!(fs::read_dir(&dir).unwrap().count(), 3, "no leftovers");
}
