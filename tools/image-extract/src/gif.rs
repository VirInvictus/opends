//! Animated GIFs from a `<stem>-frame-<N>.png` sequence, by way of
//! `ffmpeg`. Shared by `image-extract --gif` and `region-render --gif`.

use std::ffi::OsString;
use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicU32, Ordering};

use gff_edit::write_atomic;
use thiserror::Error;

#[derive(Debug, Error)]
pub enum GifError {
    #[error("--gif requires `ffmpeg` on $PATH. Install via `dnf install ffmpeg`.")]
    FfmpegMissing,
    #[error("the GIF frame rate must be at least 1")]
    ZeroFps,
    #[error("running {program}: {source}")]
    Spawn { program: String, source: io::Error },
    #[error("ffmpeg {pass} failed ({status}): {stderr}")]
    Ffmpeg {
        pass: &'static str,
        status: std::process::ExitStatus,
        stderr: String,
    },
    #[error("creating a temporary folder in {dir}: {source}")]
    TempDir { dir: String, source: io::Error },
    #[error("collecting the frames in {dir}: {source}")]
    Frames { dir: String, source: io::Error },
    #[error("writing {path}: {source}")]
    Write { path: String, source: io::Error },
}

/// The `<stem>-frame-<number>.png` files in `dir`, with their numbers.
fn numbered_frames(dir: &Path, stem: &str) -> io::Result<Vec<(String, PathBuf)>> {
    let prefix = format!("{stem}-frame-");
    let mut frames = Vec::new();
    for entry in std::fs::read_dir(dir)? {
        let entry = entry?;
        let name = entry.file_name();
        let number = name
            .to_str()
            .and_then(|name| name.strip_prefix(&prefix)?.strip_suffix(".png"))
            .filter(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_digit()));
        if let Some(number) = number {
            frames.push((number.to_string(), entry.path()));
        }
    }
    Ok(frames)
}

/// Delete `<stem>-frame-<number>.png` files left by an earlier run, so
/// a shorter animation does not pick up the old one's last frames.
pub fn remove_stale_frames(dir: &Path, stem: &str) -> io::Result<()> {
    for (_, path) in numbered_frames(dir, stem)? {
        std::fs::remove_file(path)?;
    }
    Ok(())
}

/// The `ffmpeg` that [`assemble_gif`] will run. Ask before writing any
/// frames, so that a missing one leaves nothing behind.
pub fn find_ffmpeg() -> Result<PathBuf, GifError> {
    find_on_path("ffmpeg").ok_or(GifError::FfmpegMissing)
}

/// Bundle the `<stem>-frame-<N>.png` sequence in `frames_dir` into an
/// animated GIF at `output`, and return the GIF's size in bytes. The
/// palette pre-pass gives noticeably better colour on pixel art than
/// ffmpeg's single-pass default.
pub fn assemble_gif(
    frames_dir: &Path,
    stem: &str,
    output: &Path,
    fps: u32,
) -> Result<u64, GifError> {
    let ffmpeg = find_ffmpeg()?;
    assemble_with(
        &ffmpeg,
        &std::env::temp_dir(),
        frames_dir,
        stem,
        output,
        fps,
    )
}

fn assemble_with(
    ffmpeg: &Path,
    temp_root: &Path,
    frames_dir: &Path,
    stem: &str,
    output: &Path,
    fps: u32,
) -> Result<u64, GifError> {
    if fps == 0 {
        return Err(GifError::ZeroFps);
    }
    // The palette lives outside frames_dir: ffmpeg's image2 demuxer
    // would otherwise complain that it does not match the sequence.
    let temp = PrivateDir::create(temp_root)?;
    let palette = temp.0.join("palette.png");
    // ffmpeg would leave a broken file at `output` if it failed.
    let finished = temp.0.join("out.gif");
    let pattern = sequence(&temp.0, frames_dir, stem).map_err(|source| GifError::Frames {
        dir: frames_dir.display().to_string(),
        source,
    })?;

    let run = |pass, args: &[OsString]| {
        let out = Command::new(ffmpeg)
            .args(["-y", "-loglevel", "error", "-framerate"])
            .arg(fps.to_string())
            .arg("-i")
            .arg(&pattern)
            .args(args)
            .output()
            .map_err(|source| GifError::Spawn {
                program: ffmpeg.display().to_string(),
                source,
            })?;
        if !out.status.success() {
            return Err(GifError::Ffmpeg {
                pass,
                status: out.status,
                stderr: String::from_utf8_lossy(&out.stderr).trim().to_string(),
            });
        }
        Ok(())
    };
    run(
        "palettegen",
        &[
            "-vf".into(),
            "palettegen=stats_mode=diff".into(),
            palette.clone().into(),
        ],
    )?;
    run(
        "paletteuse",
        &[
            "-i".into(),
            palette.into(),
            "-filter_complex".into(),
            "[0:v][1:v]paletteuse=dither=none".into(),
            finished.clone().into(),
        ],
    )?;
    let write = || {
        let gif = std::fs::read(&finished)?;
        write_atomic(output, &gif)?;
        Ok(gif.len() as u64)
    };
    write().map_err(|source| GifError::Write {
        path: output.display().to_string(),
        source,
    })
}

/// The pattern of a sequence without gaps. ffmpeg stops at the first
/// missing number, so when a frame was skipped the others are copied to
/// `temp` and numbered in a row (opends #142).
fn sequence(temp: &Path, frames_dir: &Path, stem: &str) -> io::Result<OsString> {
    let mut frames = numbered_frames(frames_dir, stem)?;
    frames.sort_by(|(a, _), (b, _)| (a.len(), a).cmp(&(b.len(), b)));
    if (0..)
        .zip(&frames)
        .all(|(i, (number, _))| *number == i.to_string())
    {
        return Ok(frame_pattern(frames_dir, stem));
    }
    for (i, (_, path)) in frames.iter().enumerate() {
        std::fs::copy(path, temp.join(format!("f-frame-{i}.png")))?;
    }
    Ok(frame_pattern(temp, "f"))
}

/// The `%d` sequence pattern, with any `%` of the path's own escaped.
fn frame_pattern(frames_dir: &Path, stem: &str) -> OsString {
    let dir = plain_path(frames_dir);
    let text = dir.join(stem);
    match text.to_str() {
        Some(text) => format!("{}-frame-%d.png", text.replace('%', "%%")).into(),
        // Not UTF-8: pass it through as it is.
        None => {
            let mut raw = text.into_os_string();
            raw.push("-frame-%d.png");
            raw
        }
    }
}

/// A path ffmpeg reads as a file: a relative `-out.gif` would be taken
/// for an option, and `a:b.gif` for a protocol.
fn plain_path(path: &Path) -> PathBuf {
    if path.is_absolute() {
        path.to_path_buf()
    } else {
        Path::new(".").join(path)
    }
}

/// A new folder only this user can enter, removed on drop. Creating it
/// fails if the name exists, so nobody can plant a file or link in it.
struct PrivateDir(PathBuf);

impl PrivateDir {
    fn create(root: &Path) -> Result<Self, GifError> {
        static NEXT: AtomicU32 = AtomicU32::new(0);
        let mut builder = std::fs::DirBuilder::new();
        #[cfg(unix)]
        std::os::unix::fs::DirBuilderExt::mode(&mut builder, 0o700);
        loop {
            let n = NEXT.fetch_add(1, Ordering::Relaxed);
            let path = root.join(format!("opends-gif-{}-{n}", std::process::id()));
            match builder.create(&path) {
                Ok(()) => return Ok(Self(path)),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => continue,
                Err(source) => {
                    return Err(GifError::TempDir {
                        dir: root.display().to_string(),
                        source,
                    });
                }
            }
        }
    }
}

impl Drop for PrivateDir {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// Stdlib-only `$PATH` lookup.
fn find_on_path(name: &str) -> Option<PathBuf> {
    let path = std::env::var_os("PATH")?;
    std::env::split_paths(&path)
        .map(|dir| dir.join(name))
        .find(|candidate| candidate.is_file())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{Color, Frame, FrameType, Palette, write_png};

    fn scratch(name: &str) -> PathBuf {
        let dir =
            std::env::temp_dir().join(format!("opends-gif-test-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(dir.join("tmp")).unwrap();
        dir
    }

    fn write_frames(dir: &Path, stem: &str, count: usize) {
        let mut colors = [Color { r: 0, g: 0, b: 0 }; 256];
        colors[1] = Color { r: 255, g: 0, b: 0 };
        colors[2] = Color { r: 0, g: 255, b: 0 };
        for i in 0..count {
            let frame = Frame {
                width: 4,
                height: 4,
                frame_type: FrameType::Plnr,
                indices: vec![1 + (i % 2) as u8; 16],
            };
            let path = dir.join(format!("{stem}-frame-{i}.png"));
            write_png(&path, &frame, &Palette { colors }).unwrap();
        }
    }

    fn is_empty(dir: &Path) -> bool {
        std::fs::read_dir(dir).unwrap().next().is_none()
    }

    #[test]
    fn zero_fps_is_refused() {
        let dir = scratch("fps");
        let got = assemble_with(
            Path::new("unused"),
            &dir.join("tmp"),
            &dir,
            "a",
            &dir.join("a.gif"),
            0,
        );
        assert!(matches!(got, Err(GifError::ZeroFps)));
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[cfg(unix)]
    #[test]
    fn a_failing_ffmpeg_leaves_no_temporary_files() {
        use std::os::unix::fs::PermissionsExt;
        let dir = scratch("fail");
        // Writes its last argument, then fails: a half-written palette.
        let stub = dir.join("ffmpeg");
        let gif = dir.join("a.gif");
        std::fs::write(&gif, b"the old GIF").unwrap();
        // In the second pass it is a half-written GIF (opends #173).
        for (fails, want) in [("*", "palettegen"), ("*.gif", "paletteuse")] {
            let script = format!(
                "#!/bin/sh\nfor a; do :; done\n: > \"$a\"\n\
                 case $a in {fails}) echo no >&2; exit 3;; esac\n"
            );
            std::fs::write(&stub, script).unwrap();
            std::fs::set_permissions(&stub, std::fs::Permissions::from_mode(0o755)).unwrap();
            match assemble_with(&stub, &dir.join("tmp"), &dir, "a", &gif, 8) {
                Err(GifError::Ffmpeg { pass, stderr, .. }) => {
                    assert_eq!((pass, stderr.as_str()), (want, "no"));
                }
                other => panic!("expected an ffmpeg failure, got {other:?}"),
            }
            assert!(is_empty(&dir.join("tmp")));
            assert_eq!(std::fs::read(&gif).unwrap(), b"the old GIF");
        }
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn only_numbered_frames_of_the_same_stem_are_stale() {
        let dir = scratch("stale");
        write_frames(&dir, "BMP-1", 3);
        let keep = [
            "BMP-1-frame-x.png",
            "BMP-1-frame-.png",
            "BMP-10-frame-0.png",
            "BMP-1.gif",
        ];
        for name in keep {
            std::fs::write(dir.join(name), b"").unwrap();
        }
        remove_stale_frames(&dir, "BMP-1").unwrap();
        let mut left: Vec<String> = std::fs::read_dir(&dir)
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .filter(|n| n != "tmp")
            .collect();
        left.sort();
        let mut want = keep.to_vec();
        want.sort_unstable();
        assert_eq!(left, want);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn a_gap_is_closed_in_number_order() {
        let dir = scratch("gap");
        let temp = dir.join("tmp");
        write_frames(&dir, "a", 12);
        assert_eq!(
            sequence(&temp, &dir, "a").unwrap(),
            frame_pattern(&dir, "a")
        );
        assert!(is_empty(&temp));
        std::fs::remove_file(dir.join("a-frame-1.png")).unwrap();
        for i in [0, 2, 10, 11] {
            std::fs::write(dir.join(format!("a-frame-{i}.png")), i.to_string()).unwrap();
        }
        assert_eq!(
            sequence(&temp, &dir, "a").unwrap(),
            frame_pattern(&temp, "f")
        );
        let read = |i: u32| std::fs::read(temp.join(format!("f-frame-{i}.png"))).unwrap();
        assert_eq!(
            [read(0), read(1), read(9), read(10)],
            [&b"0"[..], b"2", b"10", b"11"]
        );
        assert_eq!(std::fs::read_dir(&temp).unwrap().count(), 11);
        std::fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn relative_paths_cannot_look_like_options() {
        assert_eq!(plain_path(Path::new("-out.gif")), Path::new("./-out.gif"));
        assert_eq!(plain_path(Path::new("a:b.gif")), Path::new("./a:b.gif"));
        assert_eq!(plain_path(Path::new("/x/a.gif")), Path::new("/x/a.gif"));
        assert_eq!(
            frame_pattern(Path::new("/x/50%"), "a%d"),
            "/x/50%%/a%%d-frame-%d.png"
        );
    }

    /// Skips when ffmpeg is not installed, as in CI.
    #[test]
    fn a_sequence_becomes_a_gif() {
        let Some(ffmpeg) = find_on_path("ffmpeg") else {
            eprintln!("skip: ffmpeg not installed");
            return;
        };
        let root = scratch("real");
        let dir = root.join("50%d frames");
        std::fs::create_dir(&dir).unwrap();
        write_frames(&dir, "a%b", 3);
        let out = dir.join("a:b.gif");
        let assemble = || {
            let size = assemble_with(&ffmpeg, &root.join("tmp"), &dir, "a%b", &out, 8).unwrap();
            let bytes = std::fs::read(&out).unwrap();
            assert_eq!(size, bytes.len() as u64);
            assert!(bytes.starts_with(b"GIF89a"));
            // One graphic control extension per frame.
            bytes.windows(3).filter(|w| w == b"\x21\xf9\x04").count()
        };
        assert_eq!(assemble(), 3);
        // A skipped frame does not end the GIF there.
        write_frames(&dir, "a%b", 4);
        std::fs::remove_file(dir.join("a%b-frame-1.png")).unwrap();
        assert_eq!(assemble(), 3);
        assert!(is_empty(&root.join("tmp")));
        std::fs::remove_dir_all(root).unwrap();
    }
}
