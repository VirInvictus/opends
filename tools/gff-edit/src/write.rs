//! Helpers shared by the command line tools: replacing a file safely,
//! and ending quietly when the reader of a pipe goes away.

use std::ffi::OsString;
use std::fs::{self, OpenOptions};
use std::io::{self, ErrorKind, Write};
use std::path::{Path, PathBuf};

/// Write `bytes` to `path` through a temporary file beside it, so a
/// failed or interrupted write leaves the old file whole. A symlink's
/// target is replaced, not the link; an existing file keeps its
/// permissions, and one that may not be written is refused. Anything
/// that is not a regular file is written directly, and so is a path
/// for an open stream, such as `/dev/stdout`, also when the shell has
/// redirected it to a file.
pub fn write_atomic(path: &Path, bytes: &[u8]) -> io::Result<()> {
    let target = link_target(path)?;
    if let Some(fd) = stream_fd(&target) {
        return write_stream(&fd, &target, bytes);
    }
    let existing = match fs::metadata(path) {
        Ok(meta) if !meta.is_file() => return fs::write(path, bytes),
        Ok(meta) => {
            // A rename would replace a read-only file without asking.
            OpenOptions::new().write(true).open(path)?;
            Some(meta)
        }
        Err(e) if e.kind() == ErrorKind::NotFound => None,
        Err(e) => return Err(e),
    };
    let (temp, mut file) = create_beside(&target)?;
    let result = (|| {
        if let Some(meta) = existing {
            file.set_permissions(meta.permissions())?;
        }
        file.write_all(bytes)?;
        file.sync_all()?;
        fs::rename(&temp, &target)
    })();
    if result.is_err() {
        let _ = fs::remove_file(&temp);
    }
    result
}

/// The name of the descriptor that `/dev/stdout`, `/dev/fd/N` or
/// `/proc/self/fd/N` stands for.
fn stream_fd(path: &Path) -> Option<String> {
    match path.to_str()? {
        "/dev/stdout" => Some("1".into()),
        "/dev/stderr" => Some("2".into()),
        other => ["/dev/fd/", "/proc/self/fd/"]
            .iter()
            .find_map(|dir| other.strip_prefix(dir))
            .map(String::from),
    }
}

/// Write to a stream that is already open. Opening its path again would
/// start at the beginning of a redirected file, so stdout and stderr are
/// used as they are and any other one is appended to.
fn write_stream(fd: &str, path: &Path, bytes: &[u8]) -> io::Result<()> {
    match fd {
        "1" => {
            let mut out = io::stdout().lock();
            out.write_all(bytes)?;
            out.flush()
        }
        "2" => io::stderr().write_all(bytes),
        _ => OpenOptions::new().append(true).open(path)?.write_all(bytes),
    }
}

/// Follow symlinks to the file to write, which need not exist yet. An
/// open stream's path is where it ends: its own link is the kernel's.
fn link_target(path: &Path) -> io::Result<PathBuf> {
    let mut target = path.to_path_buf();
    for _ in 0..40 {
        if stream_fd(&target).is_some() {
            return Ok(target);
        }
        match fs::symlink_metadata(&target) {
            Ok(meta) if meta.is_symlink() => {
                let next = fs::read_link(&target)?;
                target = target.parent().unwrap_or(Path::new("")).join(next);
            }
            _ => return Ok(target),
        }
    }
    Err(io::Error::other("too many symbolic links"))
}

/// Create a new, empty `.NAME.PID.N.tmp` next to `target`. A leftover
/// from a killed run may hold a name, so try the next one.
fn create_beside(target: &Path) -> io::Result<(PathBuf, fs::File)> {
    let name = target
        .file_name()
        .ok_or_else(|| io::Error::new(ErrorKind::InvalidInput, "not a file path"))?;
    for n in 0..1000 {
        let mut temp_name = OsString::from(".");
        temp_name.push(name);
        temp_name.push(format!(".{}.{n}.tmp", std::process::id()));
        let temp = target.with_file_name(temp_name);
        match OpenOptions::new().write(true).create_new(true).open(&temp) {
            Ok(file) => return Ok((temp, file)),
            Err(e) if e.kind() == ErrorKind::AlreadyExists => {}
            Err(e) => return Err(e),
        }
    }
    Err(io::Error::new(
        ErrorKind::AlreadyExists,
        "no free temporary file name",
    ))
}

/// Make a closed stdout pipe (`| head`) end the program quietly
/// instead of with a panic message. Call it first thing in `main`.
pub fn install_pipe_exit_hook() {
    let prev = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        let message = info
            .payload()
            .downcast_ref::<String>()
            .map(String::as_str)
            .or_else(|| info.payload().downcast_ref::<&str>().copied())
            .unwrap_or("");
        if message.contains("Broken pipe") {
            std::process::exit(0);
        }
        prev(info);
    }));
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;
    use std::os::unix::fs::{PermissionsExt, symlink};

    fn scratch(name: &str) -> PathBuf {
        let dir = std::env::temp_dir().join(format!("gff-edit-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&dir);
        fs::create_dir(&dir).unwrap();
        dir
    }

    fn names(dir: &Path) -> Vec<String> {
        let mut names: Vec<_> = fs::read_dir(dir)
            .unwrap()
            .map(|e| e.unwrap().file_name().into_string().unwrap())
            .collect();
        names.sort();
        names
    }

    #[test]
    fn a_leftover_temporary_file_is_stepped_over() {
        let dir = scratch("leftover");
        let stale = format!(".a.{}.0.tmp", std::process::id());
        fs::write(dir.join(&stale), "stale").unwrap();
        write_atomic(&dir.join("a"), b"new").unwrap();
        assert_eq!(fs::read(dir.join("a")).unwrap(), b"new");
        assert_eq!(fs::read(dir.join(&stale)).unwrap(), b"stale");
        assert_eq!(names(&dir), [stale.as_str(), "a"]);
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn links_survive_also_when_their_target_is_missing() {
        let dir = scratch("links");
        fs::create_dir(dir.join("sub")).unwrap();
        symlink("sub/b", dir.join("a")).unwrap();
        symlink("real", dir.join("sub/b")).unwrap();
        for bytes in [b"one", b"two"] {
            write_atomic(&dir.join("a"), bytes).unwrap();
            assert!(dir.join("a").is_symlink() && dir.join("sub/b").is_symlink());
            assert_eq!(fs::read(dir.join("sub/real")).unwrap(), bytes);
        }
        symlink("loop", dir.join("loop")).unwrap();
        assert!(write_atomic(&dir.join("loop"), b"x").is_err());
        fs::remove_dir_all(dir).unwrap();
    }

    #[test]
    fn permissions_are_kept_and_respected() {
        let dir = scratch("modes");
        let path = dir.join("a");
        fs::write(&path, "old").unwrap();
        fs::set_permissions(&path, fs::Permissions::from_mode(0o640)).unwrap();
        write_atomic(&path, b"new").unwrap();
        let mode = fs::metadata(&path).unwrap().permissions().mode();
        assert_eq!(mode & 0o777, 0o640);

        fs::set_permissions(&path, fs::Permissions::from_mode(0o440)).unwrap();
        // Root may write anything.
        if OpenOptions::new().write(true).open(&path).is_err() {
            assert!(write_atomic(&path, b"no").is_err());
            assert_eq!(fs::read(&path).unwrap(), b"new");
        }
        assert_eq!(names(&dir), ["a"]);
        write_atomic(Path::new("/dev/null"), b"x").unwrap();
        assert!(!fs::metadata("/dev/null").unwrap().is_file());
        fs::remove_dir_all(dir).unwrap();
    }
}
