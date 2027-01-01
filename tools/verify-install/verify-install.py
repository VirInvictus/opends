#!/usr/bin/env python3
"""verify-install: check a Dark Sun install against a canonical hash manifest.

Stdlib-only. Python 3.11+ for tomllib.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path, PureWindowsPath
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()
REPO_ROOT = HERE.parents[1]
DEFAULT_MANIFEST_DIR = REPO_ROOT / "docs" / "source-hashes"

GOG_FOLDERS = {"ds1": "Dark Sun", "ds2": "Dark Sun 2"}

BACKUP_DIR = "__verify-install-backup"
# Inside BACKUP_DIR: what a repair added, for --rollback to take away.
CREATED_NAME = ".created-by-repair.json"
TMP_SUFFIX = ".verify-install-tmp"


def default_paths(game: str) -> list[Path]:
    """Where an install is looked for without --path, in this order."""
    wine = Path(os.environ.get("WINEPREFIX") or Path.home() / ".wine")
    paths = [wine / "drive_c" / "GOG Games" / GOG_FOLDERS[game]]
    if os.name == "nt":
        paths.insert(0, Path("C:/GOG Games") / GOG_FOLDERS[game])
    # The unpacked copy the other tools and tests read.
    paths.append(REPO_ROOT / ".games" / game)
    return paths


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def walk_files(root: Path) -> Iterable[Path]:
    for p in sorted(root.rglob("*")):
        if p.is_file():
            yield p


def relpath(p: Path, root: Path) -> str:
    return p.relative_to(root).as_posix()


def resolve_install_path(install: Path, rel: str) -> Path:
    """Find a manifest path in an install, whatever its filename case.

    The same rule as the darkfix applier (ds1-patch/scripts/darkfix/
    patcher.py): each component must match one directory entry ignoring
    case, two that differ only by case raise ValueError, and no match
    returns the canonical path. A path that leaves the install, by `..`,
    as an absolute path or through a link, or that names no file below
    it, raises ValueError.
    """
    # Windows rules refuse the most: drives and both kinds of slash.
    shape = PureWindowsPath(rel)
    if shape.drive or shape.root or ".." in shape.parts:
        raise ValueError(f"path {rel!r} does not stay inside {install}")
    if not shape.parts or "\\" in rel:
        raise ValueError(f"path {rel!r} is not a file name with forward slashes")
    current = install
    for part in shape.parts:
        try:
            hits = sorted(
                e.name
                for e in current.iterdir()
                if e.name.casefold() == part.casefold()
            )
        except OSError:
            hits = []
        if len(hits) > 1:
            raise ValueError(
                f"{current} holds {' and '.join(hits)}, which differ only by"
                " case; keep the one the game uses and move the other away"
            )
        current = current / (hits[0] if hits else part)
    if not current.resolve().is_relative_to(install.resolve()):
        raise ValueError(f"{current} is a link that leads out of {install}")
    return current


def refuse_links(backup_root: Path, path: Path) -> None:
    """Backups are plain files and folders: through a link below
    `backup_root`, or at it, they would be read or written elsewhere."""
    for p in (path, *path.parents):
        if p.is_symlink():
            raise ValueError(f"{p} is a link; backups must be plain files and folders")
        if p == backup_root:
            return


def _replace_atomic(dst: Path, fill: Callable[[Path], object]) -> None:
    """Let fill() write a file beside dst, then rename it over dst, so
    dst is always the old file or the new one."""
    dst = dst.resolve()  # an inner link stays a link
    tmp = dst.with_name(dst.name + TMP_SUFFIX)
    # A link left under this name would send the bytes elsewhere.
    tmp.unlink(missing_ok=True)
    try:
        fill(tmp)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def copy_atomic(src: Path, dst: Path) -> None:
    _replace_atomic(dst, lambda tmp: shutil.copy2(src, tmp))


def write_atomic(dst: Path, text: str) -> None:
    _replace_atomic(dst, lambda tmp: tmp.write_text(text, encoding="utf-8"))


def matches_any(rel: str, patterns: list[str]) -> bool:
    """Ignoring case, as DOS does and as the [files] entries do."""
    name = rel.casefold()
    return any(fnmatch.fnmatchcase(name, pat.casefold()) for pat in patterns)


def toml_string(text: str) -> str:
    """A TOML basic string. JSON's escapes are the same, but for DEL."""
    return json.dumps(text, ensure_ascii=False).replace("\x7f", "\\u007f")


def cmd_capture(args: argparse.Namespace) -> int:
    install = args.path.resolve()
    if not install.is_dir():
        print(f"error: not a directory: {install}", file=sys.stderr)
        return 2

    ignore_patterns: list[str] = args.ignore or []
    entries: list[tuple[str, str]] = []
    try:
        for p in walk_files(install):
            rel = relpath(p, install)
            if matches_any(rel, ignore_patterns):
                continue
            entries.append((rel, sha256_file(p)))
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    lines = [
        "# Canonical source-hash manifest. Schema version 1.",
        f"# Captured by tools/verify-install v{VERSION} (capture mode).",
        f"# Source path: {install}",
        "# Hand-edit only the [runtime_state] block; the [files] block is",
        "# regenerated each capture and should not be hand-edited.",
        "",
        "[meta]",
        f"game = {toml_string(args.game)}",
        f"source = {toml_string(args.source)}",
        f"engine_version = {toml_string(args.engine_version)}",
        "schema_version = 1",
    ]
    if args.captured_from:
        lines.append(f"captured_from = {toml_string(args.captured_from)}")
    lines += ["", "[files]"]
    lines += [f'{toml_string(rel)} = "{h}"' for rel, h in entries]
    lines += [
        "",
        "[runtime_state]",
        "# Paths the verifier expects may exist in a deployed install",
        "# but whose contents are user-mutable (saves, configs, GOG client",
        "# state, DOSBox tuning, etc.). Glob patterns, matched ignoring case.",
        "patterns = [",
        "]",
        "",
    ]
    text = "\n".join(lines)
    if args.output in (None, "-"):
        sys.stdout.write(text)
        return 0
    output = Path(args.output)
    try:
        if output.exists() and not output.is_file():
            output.write_text(text, encoding="utf-8")  # /dev/stdout and the like
        else:
            write_atomic(output, text)
    except (OSError, UnicodeEncodeError) as e:
        print(f"error: cannot write {output}: {e}", file=sys.stderr)
        return 2
    return 0


def _verify_install(
    install: Path,
    manifest_path: Path,
) -> tuple[dict, dict]:
    """Verify `install` against `manifest_path`.

    Returns `(manifest_meta, report)` where `report` is the
    machine-readable summary used by both the human-print path
    and the `--json` output.
    """
    with manifest_path.open("rb") as f:
        manifest = tomllib.load(f)

    expected: dict[str, str] = manifest.get("files", {})
    runtime_patterns: list[str] = manifest.get("runtime_state", {}).get("patterns", [])

    matched: list[str] = []
    mismatched: list[dict] = []
    missing: list[str] = []
    extras: list[str] = []
    skipped: list[str] = []

    # All paths first, so a bad one is refused before anything is read.
    targets = {rel: resolve_install_path(install, rel) for rel in expected}
    seen: set[str] = set()
    for rel, want_hash in expected.items():
        target = targets[rel]
        seen.add(relpath(target, install))
        # runtime_state patterns override [files] entries: an
        # entry that appears in both is treated as runtime_state
        # (not verified). Lets us record pristine-install hashes
        # in [files] for completeness while still skipping files
        # the game or installer rewrites at runtime.
        if matches_any(rel, runtime_patterns):
            skipped.append(rel)
            continue
        if not target.is_file():
            missing.append(rel)
            continue
        got = sha256_file(target)
        if got == want_hash:
            matched.append(rel)
        else:
            mismatched.append({"path": rel, "expected": want_hash, "actual": got})

    for p in walk_files(install):
        rel = relpath(p, install)
        if rel in seen:
            continue
        if matches_any(rel, runtime_patterns):
            skipped.append(rel)
        else:
            extras.append(rel)

    report = {
        "install": str(install),
        "manifest": str(manifest_path),
        "expected": expected,
        "matched": matched,
        "mismatched": mismatched,
        "missing": missing,
        "extras": extras,
        "skipped": skipped,
        "ok": not mismatched and not missing,
    }
    return manifest.get("meta", {}), report


def _print_report(meta: dict, report: dict, args: argparse.Namespace) -> None:
    """Human-text rendering of the verify report (the v0.1 path)."""
    print(f"install:  {report['install']}")
    print(f"manifest: {report['manifest']}")
    print(
        f"  game: {meta.get('game', '?')}  "
        f"source: {meta.get('source', '?')}  "
        f"engine: {meta.get('engine_version', '?')}"
    )
    print(
        f"matched: {len(report['matched'])}  "
        f"mismatched: {len(report['mismatched'])}  "
        f"missing: {len(report['missing'])}  "
        f"extras: {len(report['extras'])}  "
        f"skipped: {len(report['skipped'])}"
    )

    if report["mismatched"]:
        print("\nMISMATCHED (file present but hash differs):")
        for m in report["mismatched"]:
            print(f"  {m['path']}")
            print(f"    expected: {m['expected']}")
            print(f"    actual:   {m['actual']}")
    if report["missing"]:
        print("\nMISSING (manifested file not found):")
        for rel in report["missing"]:
            print(f"  {rel}")
    if report["extras"]:
        if args.show_extras:
            print("\nEXTRAS (present but not in manifest or runtime_state):")
            for rel in report["extras"]:
                print(f"  {rel}")
        else:
            print(f"\n({len(report['extras'])} extras; pass --show-extras to list)")
    if report["skipped"] and args.show_skipped:
        print("\nSKIPPED (matched runtime_state pattern):")
        for rel in report["skipped"]:
            print(f"  {rel}")

    print("\nOK" if report["ok"] else "\nFAIL")


def _extract_from_installer(installer: Path) -> Path:
    """Run innoextract on the GOG installer; return the
    extracted-files root inside a temp dir. Caller owns the
    cleanup (returned path lives under a TemporaryDirectory).
    """
    if shutil.which("innoextract") is None:
        raise RuntimeError(
            "--repair needs `innoextract` on PATH; "
            "install it via `dnf install innoextract`."
        )
    tmp = Path(tempfile.mkdtemp(prefix="verify-install-repair-"))
    # `innoextract -e <installer> -d <dir>` extracts the app/
    # tree under <dir>/app. Quiet output unless something fails.
    result = subprocess.run(
        ["innoextract", "-e", "-d", str(tmp), "--", str(installer)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(
            f"innoextract failed (rc={result.returncode}):\n{result.stderr}"
        )
    # GOG Inno installers extract the install tree directly at the
    # output root (DSUN.EXE, MIDITSR.EXE, *.GFF, etc.). The `app/`
    # subdir present in the extract holds GOG launcher artifacts
    # (goggame-*.ico, webcache.zip) and is itself part of the
    # install, not a wrapper around it. Do not drill into it.
    return tmp


def read_created(backup_root: Path) -> dict:
    """What repairs added: `files` (path -> digest) and `folders`."""
    path = backup_root / CREATED_NAME
    refuse_links(backup_root, path)
    if not path.is_file():
        return {"files": {}, "folders": []}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        created = {"files": dict(record["files"]), "folders": list(record["folders"])}
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"{path} is damaged: {e}") from e
    names = [*created["files"], *created["files"].values(), *created["folders"]]
    if not all(isinstance(name, str) for name in names):
        raise ValueError(f"{path} is damaged: it holds something else than names")
    return created


def record_created(install: Path, backup_root: Path, dst: Path, digest: str) -> None:
    """Note that `dst`, and any folder missing above it, is about to be
    added. Written first, so a repair that is cut off can be undone."""
    record = read_created(backup_root)
    record["files"][relpath(dst, install)] = digest
    for folder in dst.parents:
        if folder.exists():
            break
        if relpath(folder, install) not in record["folders"]:
            record["folders"].append(relpath(folder, install))
    backup_root.mkdir(exist_ok=True)
    write_atomic(backup_root / CREATED_NAME, json.dumps(record, indent=2) + "\n")


def _repair_file(
    rel: str, want: str, src: Path, install: Path, backup_root: Path
) -> str:
    """Put `<src>/<rel>` at `<install>/<rel>` if its digest is `want`.

    The bytes it replaces go to `<backup_root>/<rel>` first; a file that
    was not there is recorded for --rollback. Returns "restored", or
    "absent" (not in the installer) or "rejected" (other bytes in the
    installer), and in those two cases touches nothing. Raises
    FileExistsError when a pre-repair backup already exists: a second
    repair run against changed bytes would overwrite the only copy of
    the originals (the darkfix applier's never-clobber policy).
    """
    src_file = src / rel
    if not src_file.is_file():
        return "absent"
    if sha256_file(src_file) != want:
        return "rejected"
    dst = resolve_install_path(install, rel)
    backup_dst = backup_root / rel
    refuse_links(backup_root, backup_dst)
    if dst.is_symlink() and not dst.exists():
        raise ValueError(
            f"{dst} is a link to {os.readlink(dst)}, which does not exist;"
            " remove the link and repair again"
        )
    if not dst.exists():
        record_created(install, backup_root, dst, want)
        dst.parent.mkdir(parents=True, exist_ok=True)
        copy_atomic(src_file, dst)
        return "restored"
    if backup_dst.exists():
        raise FileExistsError(
            f"refusing to repair {rel}: {backup_dst} already holds a"
            f" pre-repair backup; repairing again would overwrite the"
            f" only copy of the original bytes. Run --rollback first"
            f" (restores that backup), or move it aside if you are sure."
        )
    backup_dst.parent.mkdir(parents=True, exist_ok=True)
    copy_atomic(dst, backup_dst)
    try:
        copy_atomic(src_file, dst)
    except BaseException:
        backup_dst.unlink()  # dst still has these bytes
        raise
    return "restored"


def cmd_repair(args: argparse.Namespace, install: Path, report: dict) -> int:
    """Restore mismatched / missing files from the GOG installer.

    Stages a backup of any overwritten file at
    `<install>/__verify-install-backup/<path>`, and a record of
    added files beside them, so the change is reversible.
    `--dry-run` reports what would be repaired without writing.
    """
    installer = args.repair
    if not installer.is_file():
        print(
            f"verify-install: --repair installer {installer} not found",
            file=sys.stderr,
        )
        return 2
    targets = [m["path"] for m in report["mismatched"]] + list(report["missing"])
    if not targets:
        print("repair: nothing to do (no mismatched or missing files)")
        return 0

    if args.dry_run:
        print(f"repair --dry-run: would restore {len(targets)} file(s):")
        for t in targets:
            print(f"  {t}")
        return 0

    backup_root = install / BACKUP_DIR
    try:
        refuse_links(backup_root, backup_root)
        extracted_root = _extract_from_installer(installer)
    except (RuntimeError, ValueError) as e:
        print(f"verify-install: {e}", file=sys.stderr)
        return 1
    try:
        done: dict[str, list[str]] = {"restored": [], "absent": [], "rejected": []}
        for rel in targets:
            try:
                state = _repair_file(
                    rel, report["expected"][rel], extracted_root, install, backup_root
                )
            except (OSError, ValueError) as e:
                print(f"error: {rel}: {e}", file=sys.stderr)
                print(
                    "  files restored before this error are backed up"
                    " and reversible via --rollback",
                    file=sys.stderr,
                )
                return 2 if isinstance(e, FileExistsError) else 1
            done[state].append(rel)
            if state == "restored":
                print(f"  restored {rel}")
        print(
            f"repair: restored {len(done['restored'])}/{len(targets)} file(s); "
            f"{len(done['absent'])} not found in installer"
        )
        if done["absent"]:
            print("  not in installer:")
            for rel in done["absent"]:
                print(f"    {rel}")
        if done["rejected"]:
            print("  not restored, the installer has another build of:")
            for rel in done["rejected"]:
                print(f"    {rel}")
        if done["restored"]:
            print(f"  backups in {backup_root}")
        return 0 if len(done["restored"]) == len(targets) else 1
    finally:
        shutil.rmtree(extracted_root, ignore_errors=True)


def cmd_rollback(args: argparse.Namespace, install: Path) -> int:
    """Undo `--repair`: put back every file under
    `<install>/__verify-install-backup/`, and remove the files and
    folders the repair added. An added file that has changed since is
    kept. Then the backup dir is removed (with `--dry-run` it just
    lists what would happen).
    """
    backup_root = install / BACKUP_DIR
    if not backup_root.is_dir():
        print(
            f"verify-install: no backup directory at {backup_root}; "
            "nothing to roll back.",
            file=sys.stderr,
        )
        return 0
    try:
        # Everything is looked up before the first write.
        refuse_links(backup_root, backup_root)
        for p in backup_root.rglob("*"):
            refuse_links(backup_root, p)
        backups = {
            relpath(p, backup_root): p
            for p in walk_files(backup_root)
            if p.name != CREATED_NAME and not p.name.endswith(TMP_SUFFIX)
        }
        restore = {rel: resolve_install_path(install, rel) for rel in backups}
        record = read_created(backup_root)
        remove, changed = [], []
        for rel, digest in record["files"].items():
            path = resolve_install_path(install, rel)
            if path in restore.values() or not path.is_file():
                continue
            (remove if sha256_file(path) == digest else changed).append((rel, path))
        folders = [resolve_install_path(install, rel) for rel in record["folders"]]
    except (OSError, ValueError) as e:
        print(f"error: {e}; nothing was rolled back", file=sys.stderr)
        return 2
    if not backups and not record["files"]:
        print(
            f"verify-install: backup directory {backup_root} is empty.", file=sys.stderr
        )
        return 0
    if args.dry_run:
        print(f"rollback --dry-run: would restore {len(restore)} file(s):")
        for rel in restore:
            print(f"  {rel}")
        if remove:
            print(f"would remove {len(remove)} file(s) that the repair added:")
            for rel, _ in remove:
                print(f"  {rel}")
    else:
        try:
            for rel, dst in restore.items():
                dst.parent.mkdir(parents=True, exist_ok=True)
                copy_atomic(backups[rel], dst)
                print(f"  restored {rel}")
            for rel, path in remove:
                path.unlink()
                print(f"  removed {rel}")
        except OSError as e:
            print(
                f"error: {e}\n  the backups are still in {backup_root};"
                " run --rollback again once this is solved",
                file=sys.stderr,
            )
            return 1
        for folder in sorted(folders, key=lambda p: len(p.parts), reverse=True):
            with contextlib.suppress(OSError):  # in use, or gone
                folder.rmdir()
        print(
            f"rollback: restored {len(restore)} file(s) from {backup_root}, "
            f"removed {len(remove)} added file(s); removing backup directory."
        )
        shutil.rmtree(backup_root, ignore_errors=True)
    for rel, _ in changed:
        print(
            f"  kept {rel}: the repair added it, but it has changed since",
            file=sys.stderr,
        )
    return 1 if changed else 0


def _print_summary(meta: dict, report: dict) -> None:
    """One-line plain-English status for the common case.

    The full table (`_print_report`) is still useful but
    dense; `--summary` is for the modder running `verify-install`
    out of habit who just wants to know whether their install is
    in shape. Frame the line by the dominant failure category
    (mismatched > missing > extras-only > clean), and surface the
    single most actionable next step.
    """
    m = len(report["mismatched"])
    miss = len(report["missing"])
    extras = len(report["extras"])
    skipped = len(report["skipped"])
    matched = len(report["matched"])
    game_label = {
        "ds1": "Dark Sun: Shattered Lands",
        "ds2": "Dark Sun: Wake of the Ravager",
    }.get(meta.get("game"), meta.get("game", "?"))
    src_label = meta.get("source", "?")

    def plural(n: int, singular: str, plural_form: str | None = None) -> str:
        word = plural_form or (singular + "s")
        return f"{n} {singular if n == 1 else word}"

    if report["ok"]:
        bits = [
            f"Your {game_label} install matches the canonical {src_label} hash manifest."
        ]
        if extras > 0:
            bits.append(
                f"{plural(extras, 'extra')} (probably saves / DOSBox config / DSUN.LOG)."
            )
        if skipped > 0:
            bits.append(f"{plural(skipped, 'runtime-state file')} skipped by policy.")
        print(" ".join(bits))
        print(
            f"  ({plural(matched, 'file')} matched, no mismatches, no missing files.)"
        )
        return
    bits: list[str] = []
    if m > 0:
        bits.append(plural(m, "mismatched file"))
    if miss > 0:
        bits.append(plural(miss, "missing file"))
    issue_summary = " + ".join(bits) if bits else "an issue"
    print(f"Your {game_label} install has {issue_summary}.")
    if m + miss > 0:
        print("  Run with --repair <GOG-installer.exe> to restore canonical bytes.")
        print("  --rollback restores a previous --repair from the backup dir.")
    if extras > 0:
        print(
            f"  Also: {plural(extras, 'extra')} (saves / config); use --show-extras to list."
        )


def cmd_verify(args: argparse.Namespace) -> int:
    install = args.path.resolve()
    if not install.is_dir():
        print(f"error: not a directory: {install}", file=sys.stderr)
        return 2

    manifest_path = (
        Path(args.manifest)
        if args.manifest
        else DEFAULT_MANIFEST_DIR / f"{args.game}-gog-1.10.toml"
    )
    if not manifest_path.is_file():
        print(f"error: manifest not found: {manifest_path}", file=sys.stderr)
        return 2

    try:
        meta, report = _verify_install(install, manifest_path)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    report["meta"] = meta

    acts = args.rollback or args.repair is not None
    last = args.json or (args.summary and acts and not args.dry_run)
    if last:
        pass  # printed last, so that it describes what an action left
    elif args.summary:
        _print_summary(meta, report)
    else:
        _print_report(meta, report, args)

    rc = 0
    # stdout has one JSON document or the text, never both.
    with contextlib.redirect_stdout(sys.stderr if args.json else sys.stdout):
        if args.rollback:
            rc = cmd_rollback(args, install)
        elif args.repair is not None:
            rc = cmd_repair(args, install, report)
    if acts and not args.dry_run:
        try:
            _, report = _verify_install(install, manifest_path)
        except (OSError, ValueError) as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        if args.repair is not None and rc == 0:
            state = "matches" if report["ok"] else "still does not match"
            print(f"after repair: install {state} the manifest", file=sys.stderr)

    if args.json:
        # Sort lists so identical inputs produce identical JSON
        # (useful in CI diff comparisons).
        report_json = {
            "tool": "verify-install",
            "version": VERSION,
            "install": report["install"],
            "manifest": report["manifest"],
            "meta": meta,
            "summary": {
                "matched": len(report["matched"]),
                "mismatched": len(report["mismatched"]),
                "missing": len(report["missing"]),
                "extras": len(report["extras"]),
                "skipped": len(report["skipped"]),
            },
            "mismatched": report["mismatched"],
            "missing": sorted(report["missing"]),
            "extras": sorted(report["extras"]),
            "skipped": sorted(report["skipped"]),
            "ok": report["ok"],
        }
        print(json.dumps(report_json, indent=2))
    elif last:
        _print_summary(meta, report)

    # The bytes a rollback restores are the pre-repair ones, so they are
    # not expected to match the manifest: success is the rollback's.
    if rc != 0 or (args.rollback and not args.dry_run):
        return rc
    return 0 if report["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="verify-install",
        description="Verify a Dark Sun install against a canonical hash manifest.",
    )
    p.add_argument("--version", action="version", version=f"verify-install {VERSION}")
    p.add_argument(
        "--game",
        choices=["ds1", "ds2"],
        required=True,
        help="which game (ds1 = Shattered Lands, ds2 = Wake of the Ravager)",
    )
    p.add_argument(
        "--path",
        type=Path,
        default=None,
        help=(
            "path to install (default: the GOG folder under C: or the Wine "
            "prefix, then this repository's .games/<game>)"
        ),
    )
    p.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="manifest file (default: docs/source-hashes/<game>-gog-1.10.toml)",
    )
    p.add_argument(
        "--capture",
        action="store_true",
        help="capture mode: emit a new manifest from --path instead of verifying",
    )
    p.add_argument(
        "-o",
        "--output",
        default=None,
        help="capture-mode output file (default: stdout)",
    )
    p.add_argument(
        "--source",
        default="GOG",
        help="capture-mode: source label (default: GOG)",
    )
    p.add_argument(
        "--engine-version",
        default="1.10",
        help="capture-mode: engine version label (default: 1.10)",
    )
    p.add_argument(
        "--captured-from",
        default=None,
        help="capture-mode: free-form description of the capture origin",
    )
    p.add_argument(
        "--ignore",
        action="append",
        default=None,
        metavar="GLOB",
        help="capture-mode: glob pattern to skip; repeatable",
    )
    p.add_argument(
        "--show-extras",
        action="store_true",
        help="verify-mode: list each extra file",
    )
    p.add_argument(
        "--show-skipped",
        action="store_true",
        help="verify-mode: list each skipped (runtime_state) file",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help=(
            "verify-mode: emit the report as JSON on stdout instead of "
            "the human-readable summary. Useful for CI checks, the "
            "repro harness's pre-run sanity check, or downstream "
            "tooling. Lists are sorted for stable output. With --repair "
            "or --rollback it describes the install afterwards."
        ),
    )
    undo = p.add_mutually_exclusive_group()
    undo.add_argument(
        "--repair",
        type=Path,
        default=None,
        metavar="INSTALLER.EXE",
        help=(
            "verify-mode: for every mismatched / missing file, "
            "re-extract the canonical bytes from the GOG installer "
            "via `innoextract` and write them back. Stages a backup "
            "at <install>/__verify-install-backup/<path> so the "
            "change is reversible. A file that the installer has in "
            "another build is left alone. Requires `innoextract` on PATH."
        ),
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "with --repair / --rollback: report what would be "
            "restored without writing anything."
        ),
    )
    undo.add_argument(
        "--rollback",
        action="store_true",
        help=(
            "verify-mode: restore every file under "
            "<install>/__verify-install-backup/ to its original "
            "location, remove the files that --repair added, and "
            "remove the backup directory. Pair with --dry-run to preview."
        ),
    )
    p.add_argument(
        "--summary",
        action="store_true",
        help=(
            "verify-mode: emit a one-line plain-English status "
            "instead of the full hash-by-hash table. Useful for "
            'the common-case modder check: "is my install in '
            "shape, yes / no, what's wrong.\""
        ),
    )
    return p


def _selftest_fixture(tmp: Path) -> tuple[Path, Path, dict[str, bytes]]:
    """(install, manifest, good bytes) for a three-file game."""
    good = {"A.DAT": b"alpha", "B.DAT": b"beta", "SUB/C.DAT": b"gamma"}
    install = tmp / "install"
    for rel, data in good.items():
        path = install / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest = tmp / "manifest.toml"
    rows = "".join(
        f'"{rel}" = "{hashlib.sha256(data).hexdigest()}"\n'
        for rel, data in good.items()
    )
    manifest.write_text(f'[meta]\ngame = "ds1"\n\n[files]\n{rows}')
    return install, manifest, good


def _run_quiet(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    return _run_split(*argv, out=out, err=out), out.getvalue()


def _run_split(*argv: str, out: io.StringIO, err: io.StringIO) -> int:
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = main(["--game", "ds1", *argv])
        except SystemExit as e:
            rc = int(e.code or 0)
    return rc


def _tree(root: Path) -> dict[str, bytes | None]:
    """Every file (its bytes) and folder (None) below root."""
    return {
        relpath(p, root): p.read_bytes() if p.is_file() else None
        for p in root.rglob("*")
    }


@contextlib.contextmanager
def _fake_installer(tmp: Path, contents: dict[str, bytes]):
    """Let --repair find `contents`; yields the installer's path."""

    def extract(_installer: Path) -> Path:
        # cmd_repair deletes the tree it is given, so build a new one.
        tree = Path(tempfile.mkdtemp(dir=tmp))
        for rel, data in contents.items():
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes(data)
        return tree

    global _extract_from_installer
    real = _extract_from_installer
    _extract_from_installer = extract
    installer = tmp / "setup.exe"
    installer.write_bytes(b"")
    try:
        yield installer
    finally:
        _extract_from_installer = real


def _selftest_exit_codes(tmp: Path, ok) -> None:
    """The exit code describes the install as the run left it (#73)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest)]
    contents = dict(good)
    with _fake_installer(tmp, contents) as installer:
        ok("clean install exits 0", _run_quiet(*base)[0] == 0)
        (install / "A.DAT").write_bytes(b"damaged")
        (install / "B.DAT").unlink()
        repair = [*base, "--repair", str(installer)]
        ok("damaged install exits 1", _run_quiet(*base)[0] == 1)
        ok("repair --dry-run exits 1", _run_quiet(*repair, "--dry-run")[0] == 1)
        ok("dry run repaired nothing", not (install / "B.DAT").exists())
        ok("successful repair exits 0", _run_quiet(*repair)[0] == 0)
        ok("repaired install verifies", _run_quiet(*base)[0] == 0)
        ok("rollback exits 0", _run_quiet(*base, "--rollback")[0] == 0)
        ok(
            "rollback restored the pre-repair bytes",
            (install / "A.DAT").read_bytes() == b"damaged",
        )
        ok(
            "--rollback with --repair refuses",
            _run_quiet(*repair, "--rollback")[0] == 2,
        )
        # An installer of some other build repairs nothing.
        contents["A.DAT"] = b"other build"
        (install / "B.DAT").unlink(missing_ok=True)
        rc, text = _run_quiet(*repair)
        ok("repair that leaves a mismatch exits 1", rc == 1)
        ok("the rejected file is named", "another build of:\n    A.DAT" in text)
        ok(
            "a wrong build is not copied, a right file still is",
            (install / "A.DAT").read_bytes() == b"damaged"
            and not (install / BACKUP_DIR / "A.DAT").exists()
            and (install / "B.DAT").read_bytes() == good["B.DAT"],
        )
        contents["B.DAT"] = b"other build"
        (install / "B.DAT").unlink()
        _run_quiet(*repair)
        ok("a wrong build does not add a file", not (install / "B.DAT").exists())


def _selftest_undo(tmp: Path, ok) -> None:
    """Rollback returns the install to what it was (#115, #145)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest)]
    rollback = [*base, "--rollback"]
    with _fake_installer(tmp, good) as installer:
        repair = [*base, "--repair", str(installer)]
        (install / "A.DAT").write_bytes(b"damaged")
        (install / "B.DAT").unlink()
        shutil.rmtree(install / "SUB")
        before = _tree(install)
        ok("repair adds files and a folder", _run_quiet(*repair)[0] == 0)
        repaired = _tree(install)
        rc, text = _run_quiet(*rollback, "--dry-run")
        ok("the preview lists added files", "added:\n  B.DAT\n  SUB/C.DAT" in text)
        ok("the preview changes nothing", _tree(install) == repaired)
        rc, _ = _run_quiet(*rollback)
        ok("rollback gives the old tree back", rc == 0 and _tree(install) == before)

        (install / "A.DAT").write_bytes(good["A.DAT"])
        _run_quiet(*repair)
        (install / "B.DAT").write_bytes(b"mine")
        rc, text = _run_quiet(*rollback)
        ok(
            "an added file that changed is kept and named",
            rc == 1
            and "kept B.DAT" in text
            and (install / "B.DAT").read_bytes() == b"mine"
            and not (install / "SUB").exists(),
        )

        # A backup from before 0.5.0 has no record of added files.
        old = install / BACKUP_DIR
        old.mkdir()
        (old / "A.DAT").write_bytes(b"older")
        rc, _ = _run_quiet(*rollback)
        ok(
            "an old backup is restored",
            rc == 0 and (install / "A.DAT").read_bytes() == b"older",
        )

        _run_quiet(*repair)
        repaired = _tree(install)
        real_copy = shutil.copy2

        def full_disk(src: Path, dst: Path) -> None:
            Path(dst).write_bytes(b"cut")
            raise OSError("no space left")

        shutil.copy2 = full_disk
        try:
            rc, text = _run_quiet(*rollback)
        finally:
            shutil.copy2 = real_copy
        ok("a failed rollback is an error message", rc == 1 and "no space" in text)
        ok("it keeps the files and backups", _tree(install) == repaired)
        rc, _ = _run_quiet(*rollback)
        ok("and works the next time", (install / "A.DAT").read_bytes() == b"older")


def _selftest_json(tmp: Path, ok) -> None:
    """--json prints one document, about the install afterwards (#113)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest), "--json"]

    def run(*argv: str) -> tuple[int, dict]:
        out = io.StringIO()
        rc = _run_split(*base, *argv, out=out, err=io.StringIO())
        try:
            return rc, json.loads(out.getvalue())
        except ValueError:
            return rc, {}

    def wrong(report: dict) -> list[str]:
        changed = [m["path"] for m in report.get("mismatched", ["no JSON"])]
        return changed + report["missing"]

    contents = dict(good)
    with _fake_installer(tmp, contents) as installer:
        repair = ("--repair", str(installer))
        (install / "A.DAT").write_bytes(b"damaged")
        (install / "B.DAT").unlink()
        both = ["A.DAT", "B.DAT"]
        for name, argv, want_rc, want in (
            ("verify", (), 1, both),
            ("preview", (*repair, "--dry-run"), 1, both),
            ("repair", repair, 0, []),
            ("rollback preview", ("--rollback", "--dry-run"), 0, []),
            ("rollback", ("--rollback",), 0, both),
        ):
            rc, report = run(*argv)
            ok(
                f"--json {name} describes the install",
                rc == want_rc and wrong(report) == want and report["ok"] == (not want),
            )
        contents["A.DAT"] = b"other build"
        rc, report = run(*repair)
        ok("--json partial repair", rc == 1 and wrong(report) == ["A.DAT"])


def _selftest_containment(tmp: Path, ok) -> None:
    """Paths that lead out of the install are refused (#145)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest)]
    outside = tmp / "outside"
    outside.mkdir()
    (outside / "X.DAT").write_bytes(b"secret")
    rows = manifest.read_text()
    with _fake_installer(tmp, good) as installer:
        repair = [*base, "--repair", str(installer)]
        (install / "A.DAT").write_bytes(b"damaged")
        before = _tree(tmp)
        for rel in ("../outside/X.DAT", str(outside / "X.DAT"), "C:/X.DAT"):
            manifest.write_text(f'{rows}"{rel}" = "00"\n')
            rc, text = _run_quiet(*repair)
            manifest.write_text(rows)
            ok(
                f"{Path(rel).name} outside is refused",
                rc == 2 and "does not stay inside" in text and _tree(tmp) == before,
            )
        try:
            (install / "LINK").symlink_to(outside, target_is_directory=True)
        except OSError:
            print("  SKIP: no symbolic links here")
            return
        manifest.write_text(f'{rows}"LINK/X.DAT" = "00"\n')
        rc, text = _run_quiet(*repair)
        ok("a link that leads out is refused", rc == 2 and "is a link" in text)
        manifest.write_text(rows)
        (install / "LINK").unlink()

        # Links further down in the backup folder (#162).
        (install / "SUB" / "C.DAT").write_bytes(b"damaged")
        backup = install / BACKUP_DIR
        clean = _tree(outside)
        backup.mkdir()
        (backup / "SUB").symlink_to(outside, target_is_directory=True)
        rc, text = _run_quiet(*repair)
        ok(
            "repair does not back up through a linked folder",
            rc == 1 and "is a link" in text and _tree(outside) == clean,
        )
        shutil.rmtree(backup)
        (install / "A.DAT").write_bytes(b"damaged")
        for name, to in (("SUB", outside), ("A.DAT", outside / "X.DAT")):
            backup.mkdir()
            (backup / "B.DAT").write_bytes(b"older")
            (backup / name).symlink_to(to)
            rc, text = _run_quiet(*base, "--rollback")
            ok(
                f"rollback refuses a linked {name} before any write",
                rc == 2
                and "is a link" in text
                and (install / "A.DAT").read_bytes() == b"damaged"
                and (install / "B.DAT").read_bytes() == good["B.DAT"],
            )
            shutil.rmtree(backup)

        # A broken link among the game files must not redirect a repair.
        (install / "A.DAT").unlink()
        (install / "A.DAT").symlink_to("NEW.DAT")
        rc, text = _run_quiet(*repair)
        ok(
            "repair does not write through a broken link",
            rc == 1 and "NEW.DAT" in text and not (install / "NEW.DAT").exists(),
        )
        (install / "A.DAT").unlink()
        (install / "A.DAT").write_bytes(b"damaged")
        shutil.rmtree(backup, ignore_errors=True)
        (install / BACKUP_DIR).symlink_to(outside, target_is_directory=True)
        rc, _ = _run_quiet(*repair)
        ok(
            "so is a backup folder that is such a link",
            rc == 1 and [p.name for p in outside.iterdir()] == ["X.DAT"],
        )


def _selftest_paths(tmp: Path, ok) -> None:
    """What counts as a path, a record and a pattern (#162)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest)]
    for rel in ("", ".", "SUB\\C.DAT"):
        try:
            resolve_install_path(install, rel)
            ok(f"path {rel!r} is refused", False)
        except ValueError:
            ok(f"path {rel!r} is refused", True)

    backup = install / BACKUP_DIR
    backup.mkdir()
    for label, text in (
        ("a folder that is a number", '{"files": {}, "folders": [5]}'),
        ("the install as a folder", '{"files": {}, "folders": ["."]}'),
    ):
        (backup / CREATED_NAME).write_text(text)
        rc, out = _run_quiet(*base, "--rollback")
        ok(f"a record with {label} is refused", rc == 2 and "nothing was" in out)
    shutil.rmtree(backup)

    rows = manifest.read_text()
    patterns = '["CHARSAVE.GFF", "DOSBOX/*"]'
    manifest.write_text(f"{rows}\n[runtime_state]\npatterns = {patterns}\n")
    (install / "dosbox").mkdir()
    (install / "charsave.gff").write_bytes(b"save")
    (install / "dosbox" / "dosbox.exe").write_bytes(b"exe")
    rc, out = _run_quiet(*base)
    ok(
        "lowercase runtime files are skipped, not extras",
        rc == 0 and "extras: 0  skipped: 2" in out,
    )
    manifest.write_text(rows)

    global sha256_file
    real = sha256_file

    def unreadable(path: Path) -> str:
        raise PermissionError(f"cannot read {path.name}")

    sha256_file = unreadable
    try:
        codes = [_run_quiet(*base), _run_quiet(*base, "--capture")]
    finally:
        sha256_file = real
    ok(
        "an unreadable file is an error message",
        all(rc == 2 and "error: cannot read" in out for rc, out in codes),
    )

    label = 'a "quoted" back\\slash'
    if os.name != "nt":
        (install / 'Q"\\.DAT').write_bytes(b"odd")
    output = tmp / "captured.toml"
    argv = ("--capture", "--captured-from", label, "-o", str(output))
    rc, _ = _run_quiet(*base, *argv)
    captured = tomllib.loads(output.read_text(encoding="utf-8"))
    ok(
        "capture writes valid TOML for any name",
        rc == 0
        and captured["meta"]["captured_from"] == label
        and set(captured["files"]) == set(_tree_files(install)),
    )
    rc, _ = _run_quiet(*base, "--capture", "-o", str(tmp / "none" / "x.toml"))
    ok("capture into a missing folder is an error message", rc == 2)

    seen: list[list[str]] = []
    real_run, real_which = subprocess.run, shutil.which

    def record(argv: list[str], **_kw: object) -> subprocess.CompletedProcess:
        seen.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    subprocess.run, shutil.which = record, lambda _name: "innoextract"
    try:
        shutil.rmtree(_extract_from_installer(Path("-setup.exe")))
    finally:
        subprocess.run, shutil.which = real_run, real_which
    ok("an installer name can start with a dash", seen[0][-2:] == ["--", "-setup.exe"])


def _tree_files(root: Path) -> list[str]:
    return [relpath(p, root) for p in walk_files(root)]


def _selftest_summary(tmp: Path, ok) -> None:
    """--summary describes what an action left, like --json (#172)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest), "--summary"]
    with _fake_installer(tmp, good) as installer:
        repair = [*base, "--repair", str(installer)]
        (install / "A.DAT").write_bytes(b"damaged")
        rc, out = _run_quiet(*repair, "--dry-run")
        ok("a previewed repair shows today's state", "1 mismatched file" in out)
        rc, out = _run_quiet(*repair)
        ok(
            "a repair shows the repaired state only",
            rc == 0 and "mismatched file" not in out and "matches the canonical" in out,
        )
        rc, out = _run_quiet(*base, "--rollback")
        ok("a rollback shows the restored state", rc == 0 and "1 mismatched" in out)


def _selftest_filename_case(tmp: Path, ok) -> None:
    """Lowercase installs verify and repair in place (#106)."""
    install, manifest, good = _selftest_fixture(tmp)
    base = ["--path", str(install), "--manifest", str(manifest)]
    (install / "A.DAT").rename(install / "a.dat")
    (install / "SUB").rename(install / "sub")
    rc, text = _run_quiet(*base)
    ok("lowercase names verify", rc == 0)
    ok("a lowercase match is not also an extra", "extras: 0" in text)
    (install / "a.dat").write_bytes(b"damaged")
    tree = tmp / "tree"
    tree.mkdir()
    (tree / "A.DAT").write_bytes(good["A.DAT"])
    want = hashlib.sha256(good["A.DAT"]).hexdigest()
    _repair_file("A.DAT", want, tree, install, install / BACKUP_DIR)
    names = {e.name for e in install.iterdir()}
    ok(
        "repair writes the existing lowercase file",
        (install / "a.dat").read_bytes() == good["A.DAT"] and "A.DAT" not in names,
    )
    if (install / "A.dat").exists():
        print("  SKIP: case-insensitive filesystem; collision not testable")
        return
    (install / "A.DAT").write_bytes(good["A.DAT"])
    rc, text = _run_quiet(*base)
    ok("names differing only by case refuse", rc == 2 and "a.dat" in text)


def _selftest_default_paths(tmp: Path, ok) -> None:
    """Without --path the known places are tried in order (#112)."""
    install, manifest, _ = _selftest_fixture(tmp)
    missing = tmp / "missing"
    global default_paths
    real_paths = default_paths
    try:
        default_paths = lambda _game: [missing, install]  # noqa: E731
        rc, text = _run_quiet("--manifest", str(manifest))
        ok("the first existing place is used", rc == 0 and str(install) in text)
        default_paths = lambda _game: [missing]  # noqa: E731
        rc, text = _run_quiet("--manifest", str(manifest))
        ok("no install names the places tried", rc == 2 and str(missing) in text)
    finally:
        default_paths = real_paths
    old = os.environ.get("WINEPREFIX")
    os.environ["WINEPREFIX"] = str(tmp)
    try:
        ok(
            "WINEPREFIX is honoured",
            any(tmp in p.parents for p in default_paths("ds1")),
        )
    finally:
        if old is None:
            del os.environ["WINEPREFIX"]
        else:
            os.environ["WINEPREFIX"] = old


def selftest() -> int:
    """Checks that need no installer or game files."""
    failures = 0

    def ok(label: str, cond: bool) -> None:
        nonlocal failures
        print(f"  {'PASS' if cond else 'FAIL'}: {label}")
        if not cond:
            failures += 1

    print("verify-install selftest")
    with tempfile.TemporaryDirectory(prefix="verify-install-selftest-") as td:
        tmp = Path(td)
        install = tmp / "install"
        install.mkdir()
        target = install / "TEST.DAT"
        target.write_bytes(b"ORIGINAL")
        extracted = tmp / "installer-tree"
        extracted.mkdir()
        (extracted / "TEST.DAT").write_bytes(b"PATCHED")
        backup_root = install / BACKUP_DIR

        def repair(rel: str) -> str:
            want = hashlib.sha256((extracted / "TEST.DAT").read_bytes()).hexdigest()
            return _repair_file(rel, want, extracted, install, backup_root)

        ok("first repair succeeds", repair("TEST.DAT") == "restored")
        ok(
            "backup holds the pristine bytes",
            (backup_root / "TEST.DAT").read_bytes() == b"ORIGINAL",
        )
        ok("target holds the repaired bytes", target.read_bytes() == b"PATCHED")

        (extracted / "TEST.DAT").write_bytes(b"PATCHED-2")
        refused = False
        try:
            repair("TEST.DAT")
        except FileExistsError:
            refused = True
        ok("second repair refuses to clobber its own backup", refused)
        ok(
            "backup still holds the only pristine copy",
            (backup_root / "TEST.DAT").read_bytes() == b"ORIGINAL",
        )
        ok(
            "target untouched by the refusal",
            target.read_bytes() == b"PATCHED",
        )

        ok("missing installer file reports as skipped", repair("NOPE.DAT") == "absent")

    for part in (
        _selftest_exit_codes,
        _selftest_undo,
        _selftest_json,
        _selftest_containment,
        _selftest_paths,
        _selftest_summary,
        _selftest_filename_case,
        _selftest_default_paths,
    ):
        with tempfile.TemporaryDirectory(prefix="verify-install-selftest-") as td:
            part(Path(td), ok)

    print()
    if failures:
        print(f"SELFTEST FAIL ({failures} failure(s))")
        return 1
    print("SELFTEST OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        return selftest()
    args = build_parser().parse_args(argv)
    if args.path is None:
        places = default_paths(args.game)
        args.path = next((p for p in places if p.is_dir()), None)
        if args.path is None:
            print(
                "error: no install found; give its folder with --path", file=sys.stderr
            )
            for place in places:
                print(f"  looked in {place}", file=sys.stderr)
            return 2
        # stderr: --json promises one document on stdout.
        print(f"using the install at {args.path}", file=sys.stderr)
    if args.capture:
        return cmd_capture(args)
    return cmd_verify(args)


if __name__ == "__main__":
    sys.exit(main())
