"""darkfix.patcher: the fix-application engine for darkfix patches.

Stdlib-only. Python 3.11+ (tomllib). This is the library half of
the applier; apply.py is the CLI half. ``read_declarations`` and the
two ``check_*_overlaps`` functions are the only reading of a fix
script's EDITS and REPAIRS (docs/reference/fix-format.md): the
applier and the release gate both go through them. ``apply_bytes``,
``apply_gff_chunk`` and ``apply_gpl_repairs`` are standalone helpers.

Refusals are exceptions; the CLI turns them into exit code 1.
Everything is all-or-nothing per fix: fingerprints are checked on
the pristine bytes before anything is written, and every patched
file is backed up first so --unapply can always restore.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import tomllib

# Written inside the game install, next to the patched files.
BACKUP_DIR = "darkfix-backup"
JOURNAL_NAME = "darkfix-applied.json"
# Apply writes each patched file through <name>.darkfix-tmp before
# the atomic rename onto the target.
STAGED_SUFFIX = ".darkfix-tmp"


class PatchError(Exception):
    """Base class: every refusal the engine makes."""


class ManifestError(PatchError):
    """The patch manifest or a fix script is malformed/inconsistent."""


class HashMismatch(PatchError):
    """A file's hash does not match its required value."""


class FingerprintMismatch(PatchError):
    """Original bytes at a patch site differ from the fingerprint."""


class AlreadyApplied(PatchError):
    """A darkfix journal is present; applying again would double-apply."""


class NotApplied(PatchError):
    """No darkfix journal is present, so there is nothing to revert."""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_install_path(install: Path, rel: str) -> Path:
    """Find a manifest path in an install, whatever its filename case.

    DOS names are case-insensitive, but copies made from a CD or a
    FAT drive often land on Linux in lowercase. Each path component
    must match exactly one directory entry ignoring case; two that
    differ only by case are refused, since the game would see just
    one of them. With no match, the canonical path is returned so the
    caller's own missing-file error names it. (Approach after WeiDU's
    case_ins_linux; our own implementation.)
    """
    current = Path(install)
    for part in Path(rel).parts:
        try:
            hits = sorted(
                e.name
                for e in current.iterdir()
                if e.name.casefold() == part.casefold()
            )
        except OSError:
            hits = []
        if len(hits) > 1:
            raise PatchError(
                f"{current} holds {' and '.join(hits)}, which differ only by"
                " case; keep the one the game uses and move the other away"
            )
        current = current / (hits[0] if hits else part)
    return current


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------- manifest


def load_manifest(path: Path) -> dict:
    """Load and structurally validate a patch manifest (schema v1)."""
    path = Path(path)
    with path.open("rb") as f:
        manifest = tomllib.load(f)
    meta = manifest.get("meta", {})
    if meta.get("schema_version") != 1:
        raise ManifestError(
            f"{path}: [meta] schema_version must be 1,"
            f" got {meta.get('schema_version')!r}"
        )
    if not meta.get("game") or not meta.get("name"):
        raise ManifestError(f"{path}: [meta] needs game and name")
    if not manifest.get("target", {}).get("files"):
        raise ManifestError(f"{path}: [target.files] is empty")
    fixes = manifest.get("fixes", [])
    if not fixes:
        raise ManifestError(f"{path}: [[fixes]] list is empty")
    seen: set[str] = set()
    for entry in fixes:
        fid = entry.get("id")
        fpath = entry.get("path")
        if not fid or not fpath:
            raise ManifestError(f"{path}: every [[fixes]] entry needs id and path")
        if fid in seen:
            raise ManifestError(f"{path}: duplicate fix id {fid!r}")
        seen.add(fid)
        if not isinstance(entry.get("summary", ""), str):
            raise ManifestError(f"{path}: {fid}: summary must be a string")
    return manifest


# ---------------------------------------------------------------- edits


def _coerce_bytes(value: object, what: str) -> bytes:
    """Accept bytes literals or hex strings in fix-script EDITS."""
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        try:
            return bytes.fromhex(value)
        except ValueError:
            raise PatchError(f"{what}: not valid hex: {value!r}") from None
    raise PatchError(
        f"{what}: expected bytes or hex string, got {type(value).__name__}"
    )


@dataclass(frozen=True)
class Edit:
    """One in-place byte edit: offset, original bytes, replacement.

    Byte patches are strictly in-place (same length). An edit that
    changes file length is refused; see spec.md §4 and the overlay
    payload-offset rule (one inserted byte shifts every following
    overlay payload).
    """

    offset: int
    expect: bytes
    replace: bytes

    @classmethod
    def from_dict(cls, d: dict, *, what: str = "edit") -> Edit:
        missing = [k for k in ("offset", "expect", "replace") if k not in d]
        if missing:
            raise PatchError(f"{what}: missing keys {missing}")
        offset = int(d["offset"])
        if offset < 0:
            # A negative offset must not reach the slicing in
            # apply_edits: Python would wrap it around from the end
            # of the file and patch the wrong bytes silently.
            raise PatchError(
                f"{what}: offset must be a non-negative integer, got {offset}"
            )
        edit = cls(
            offset=offset,
            expect=_coerce_bytes(d["expect"], f"{what}.expect"),
            replace=_coerce_bytes(d["replace"], f"{what}.replace"),
        )
        check_edit_shape(edit, what=what)
        return edit


def check_edit_shape(edit: Edit, *, what: str = "edit") -> None:
    """Refuse an edit no file could accept, without needing the file."""
    if len(edit.replace) != len(edit.expect):
        raise PatchError(
            f"{what} changes length"
            f" ({len(edit.expect)} -> {len(edit.replace)} bytes);"
            " byte patches must be in-place (spec.md §4)"
        )


def check_edit_overlaps(target: str, edits: list[tuple[str, Edit]]) -> None:
    """Refuse (owner, edit) pairs whose sites overlap in ``target``."""
    seen: list[tuple[int, int, str]] = []
    for owner, edit in edits:
        start, end = edit.offset, edit.offset + len(edit.expect)
        for start0, end0, other in seen:
            if start < end0 and start0 < end:
                raise ManifestError(
                    f"{owner} edit at {start:#x} overlaps"
                    f" {other} edit at {start0:#x} in {target}:"
                    " fixes sharing a target must touch disjoint"
                    " byte ranges; disable one of them"
                )
        seen.append((start, end, owner))


def apply_edits(data: bytes, edits: list[Edit], *, what: str = "fix") -> bytes:
    """Apply same-length byte edits to `data`, all-or-nothing.

    Every site is fingerprint-checked before anything is written,
    and overlapping sites are refused.
    """
    checked: list[tuple[int, int]] = []
    for i, edit in enumerate(edits):
        end = edit.offset + len(edit.expect)
        if end > len(data):
            raise FingerprintMismatch(
                f"{what}: edit {i} at offset {edit.offset:#x} runs past end of file"
            )
        check_edit_shape(edit, what=f"{what}: edit {i}")
        actual = data[edit.offset : end]
        if actual != edit.expect:
            raise FingerprintMismatch(
                f"{what}: edit {i} at offset {edit.offset:#x}:"
                f" expected {edit.expect.hex()}, found {actual.hex()}"
            )
        for start0, end0 in checked:
            if edit.offset < end0 and start0 < end:
                raise PatchError(f"{what}: edit {i} overlaps an earlier edit")
        checked.append((edit.offset, end))
    out = bytearray(data)
    for edit in edits:
        out[edit.offset : edit.offset + len(edit.replace)] = edit.replace
    return bytes(out)


def apply_bytes(source_path: Path, dest_path: Path, edits) -> Path:
    """Read source_path, apply byte edits, write dest_path.

    Per-fix authoring helper (docs/reference/patch-workflow.md §4.2). Accepts
    Edit objects or the raw dicts fix scripts declare.
    """
    edits = [
        e if isinstance(e, Edit) else Edit.from_dict(e, what=f"edit {i}")
        for i, e in enumerate(edits)
    ]
    data = apply_edits(Path(source_path).read_bytes(), edits)
    dest = Path(dest_path)
    if not dest.parent.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


# ------------------------------------------------------------- gff chunks


def run_gff_cat(binary: str, *args: str) -> subprocess.CompletedProcess[bytes]:
    """Run gff-cat with byte output (chunk payloads are not text)."""
    try:
        return subprocess.run([binary, *args], capture_output=True, check=False)
    except OSError as e:
        raise PatchError(f"cannot run gff-cat ({binary}): {e}") from None


def output_tail(proc: subprocess.CompletedProcess[bytes]) -> str:
    """The last lines a failed gff-cat printed, for an error message."""
    text = (proc.stderr or proc.stdout or b"").decode("utf-8", errors="replace")
    return "; ".join(text.strip().splitlines()[-3:]) or f"exit {proc.returncode}"


def apply_gff_chunk(
    source_path: Path,
    dest_path: Path,
    kind: str,
    chunk_id: int,
    bytes_path: Path,
    *,
    gff_cat: str | None = None,
) -> Path:
    """Replace one GFF chunk via `gff-cat replace` (tools/gff-edit).

    Data-surface fixes swap a GPL/RESOURCE/OBJEX chunk through the
    gff-edit writer: in-place when the replacement fits, appended
    otherwise. Shells out; gff-cat must be on PATH, or name the
    binary via gff_cat= or $DARKFIX_GFF_CAT.
    """
    binary = gff_cat or os.environ.get("DARKFIX_GFF_CAT") or "gff-cat"
    if os.sep not in binary and shutil.which(binary) is None:
        raise PatchError(
            "gff-cat not found on PATH; build it with"
            " `cargo build -p gff-edit` or set DARKFIX_GFF_CAT"
        )
    dest = Path(dest_path)
    proc = run_gff_cat(
        binary,
        "replace",
        str(source_path),
        kind,
        str(chunk_id),
        str(bytes_path),
        "-o",
        str(dest),
    )
    if proc.returncode != 0 or not dest.is_file():
        raise PatchError(
            f"gff-cat replace failed for {kind} chunk {chunk_id} in"
            f" {source_path}: {output_tail(proc)}"
        )
    return dest


# ------------------------------------------------- gpl detour repairs
#
# Length-changing repairs to GPL/MAS chunks. The mechanism is
# Calvin Rodo's (yuan-ti GplRepairs.cs, MIT), adopted as design in
# docs/reference/detour-repairs.md and gate-reviewed in
# docs/reports/gate-review-yuan-ti-2026-11-13.md; this is our own
# implementation, not a C# port.

JUMP_OPCODE = 0x12
EXIT_GPL_OPCODE = 0x00
# JUMP addressing is a 15-bit chunk-relative offset, so a chunk
# plus its detours must stay under 0x8000 bytes (every shipped
# DS1 GPL/MAS chunk is far below).
GPL_CHUNK_MAX = 0x8000


@dataclass(frozen=True)
class GplRepair:
    """One repair to a GPL/MAS chunk, addressed chunk-relative.

    A same-length repair is in-place. A longer ``replace`` is a
    detour: the applier appends ``[EXIT_GPL][replace][JUMP back]``
    after the chunk's end, overwrites the expect range with a JUMP
    to the detour (EXIT_GPL fill for any remainder), and rebases
    the 15-bit big-endian label words listed in ``relocate``
    (offsets into ``replace``, counted from the detour's start) to
    absolute chunk addresses. No address inside the original code
    moves.
    """

    kind: str
    chunk_id: int
    offset: int
    expect: bytes
    replace: bytes
    relocate: tuple[int, ...] = ()

    @classmethod
    def from_dict(cls, d: dict, *, what: str = "repair") -> GplRepair:
        missing = [
            k for k in ("kind", "chunk_id", "offset", "expect", "replace") if k not in d
        ]
        if missing:
            raise PatchError(f"{what}: missing keys {missing}")
        kind = str(d["kind"])
        if kind not in ("GPL", "MAS"):
            raise PatchError(f"{what}: kind must be GPL or MAS, got {kind!r}")
        offset = int(d["offset"])
        if offset < 0:
            raise PatchError(
                f"{what}: offset must be a non-negative integer, got {offset}"
            )
        relocate = tuple(int(i) for i in d.get("relocate", ()))
        repair = cls(
            kind=kind,
            chunk_id=int(d["chunk_id"]),
            offset=offset,
            expect=_coerce_bytes(d["expect"], f"{what}.expect"),
            replace=_coerce_bytes(d["replace"], f"{what}.replace"),
            relocate=relocate,
        )
        check_repair_shape(repair, what=what)
        return repair


def check_repair_shape(repair: GplRepair, *, what: str = "repair") -> None:
    """Refuse a repair no chunk could accept, without needing a chunk."""
    have, want = len(repair.expect), len(repair.replace)
    if want < have:
        raise PatchError(f"{what}: replace is shorter than expect ({have} -> {want})")
    if want > have and have < 3:
        raise PatchError(
            f"{what}: needs {have} bytes in place for a JUMP; a detour cannot fit"
        )
    for i in repair.relocate:
        # A negative index would wrap around into the appended JUMP
        # back and silently change where the detour returns to.
        if i < 0 or i + 1 >= want:
            raise PatchError(f"{what}: relocate index {i} is outside replace")


def check_repair_overlaps(repairs: list[tuple[str, GplRepair]]) -> None:
    """Refuse (owner, repair) pairs whose sites overlap in one chunk.

    All repairs must target the same file. Needs no game data, so the
    release gate can run it where gff-cat and the corpus are absent.
    """
    seen: dict[tuple[str, int], list[tuple[int, int, str]]] = {}
    for owner, repair in repairs:
        sites = seen.setdefault((repair.kind, repair.chunk_id), [])
        start, end = repair.offset, repair.offset + len(repair.expect)
        for start0, end0, other in sites:
            if start < end0 and start0 < end:
                raise ManifestError(
                    f"{owner} repair at {repair.kind} {repair.chunk_id}"
                    f" {start:#x} overlaps {other} repair at {start0:#x}:"
                    " fixes sharing a chunk must touch disjoint byte ranges;"
                    " disable one of them"
                )
        sites.append((start, end, owner))


def read_declarations(module, fid: str) -> tuple[list[Edit], list[GplRepair]]:
    """Decode a fix module's EDITS and REPAIRS, refusing a malformed one.

    Either list may be missing or empty, but not both missing: such a
    script would count as applied and change nothing.
    """
    decoded: dict[str, list] = {}
    for name, cls, what in (("EDITS", Edit, "edit"), ("REPAIRS", GplRepair, "repair")):
        raw = getattr(module, name, None)
        if raw is None:
            continue
        if not isinstance(raw, list) or not all(isinstance(d, dict) for d in raw):
            raise ManifestError(f"{fid}: {name} must be a list of dicts")
        decoded[name] = []
        for i, d in enumerate(raw):
            try:
                decoded[name].append(cls.from_dict(d, what=f"{fid} {what} {i}"))
            except (TypeError, ValueError) as e:
                raise ManifestError(f"{fid} {what} {i}: {e}") from None
    if not decoded:
        raise ManifestError(
            f"{fid}: fix script declares neither EDITS nor REPAIRS; nothing to apply"
        )
    return decoded.get("EDITS", []), decoded.get("REPAIRS", [])


def _jump(address: int) -> bytes:
    return bytes([JUMP_OPCODE, (address >> 8) & 0xFF, address & 0xFF])


def compute_patched_chunk(
    code: bytes, repairs: list[GplRepair], *, what: str = "repairs"
) -> bytes:
    """Apply GplRepairs to one chunk's bytes, all-or-nothing.

    Every fingerprint is checked against the pristine ``code``
    before anything is written; in-place sites must be disjoint
    from each other. Detours stack in list order at the tail: the
    first detour lands one byte past the chunk end (after a lone
    EXIT_GPL sentinel, so a script that runs off its end still
    stops), each followed by a JUMP back to just after its own
    expect range.
    """
    checked: list[tuple[int, int]] = []
    in_place: list[GplRepair] = []
    detours: list[GplRepair] = []
    for i, repair in enumerate(repairs):
        end = repair.offset + len(repair.expect)
        if end > len(code):
            raise FingerprintMismatch(
                f"{what}: repair {i} ({repair.kind} {repair.chunk_id}"
                f" @#{repair.offset:#x}) runs past end of chunk"
            )
        if bytes(code[repair.offset : end]) != repair.expect:
            raise FingerprintMismatch(
                f"{what}: repair {i} at chunk offset"
                f" {repair.offset:#x}: expected"
                f" {repair.expect.hex()}, found"
                f" {bytes(code[repair.offset : end]).hex()}"
            )
        check_repair_shape(repair, what=f"{what}: repair {i}")
        if len(repair.replace) > len(repair.expect):
            detours.append(repair)
        else:
            in_place.append(repair)
        for start0, end0 in checked:
            if repair.offset < end0 and start0 < end:
                raise PatchError(f"{what}: repair {i} overlaps an earlier repair")
        checked.append((repair.offset, end))

    out = bytearray(code)
    for repair in in_place:
        out[repair.offset : repair.offset + len(repair.replace)] = repair.replace

    appended = bytearray([EXIT_GPL_OPCODE])
    for repair in detours:
        at = len(code) + len(appended)
        body = bytearray(repair.replace + _jump(repair.offset + len(repair.expect)))
        for i in repair.relocate:
            address = (body[i] << 8 | body[i + 1]) + at
            if address >= GPL_CHUNK_MAX:
                raise PatchError(
                    f"{what}: repair relocate target {address:#x} leaves"
                    f" 15-bit JUMP range"
                )
            body[i] = (address >> 8) & 0xFF
            body[i + 1] = address & 0xFF
        appended.extend(body)
        out[repair.offset : repair.offset + len(repair.expect)] = bytes(
            [EXIT_GPL_OPCODE]
        ) * len(repair.expect)
        out[repair.offset : repair.offset + 3] = _jump(at)
    if len(code) + len(appended) >= GPL_CHUNK_MAX:
        raise PatchError(
            f"{what}: patched chunk would reach {len(code) + len(appended)}"
            f" bytes (JUMP addressing stops at {GPL_CHUNK_MAX:#x})"
        )
    if not appended[1:]:
        return bytes(out)
    return bytes(out) + bytes(appended)


def _gff_cat(binary: str | None) -> str:
    resolved = binary or os.environ.get("DARKFIX_GFF_CAT") or "gff-cat"
    if os.sep not in resolved and shutil.which(resolved) is None:
        raise PatchError(
            "gff-cat not found on PATH; build it with"
            " `cargo build -p gff-edit` or set DARKFIX_GFF_CAT"
        )
    return resolved


def _extract_chunk(source: Path, kind: str, chunk_id: int, gff_cat: str) -> bytes:
    proc = run_gff_cat(gff_cat, "extract", str(source), kind, str(chunk_id))
    if proc.returncode != 0:
        raise PatchError(
            f"gff-cat extract failed for {kind} chunk {chunk_id} in"
            f" {source}: {output_tail(proc)}"
        )
    return proc.stdout


def group_repairs(
    repairs: list[GplRepair],
) -> dict[tuple[str, int], list[GplRepair]]:
    grouped: dict[tuple[str, int], list[GplRepair]] = {}
    for repair in repairs:
        grouped.setdefault((repair.kind, repair.chunk_id), []).append(repair)
    return grouped


def repair_gff_bytes(
    data: bytes, repairs: list[GplRepair], *, gff_cat: str, name: str
) -> bytes:
    """Return ``data`` (a GFF) with every repair applied to its chunk.

    Each chunk is extracted, patched and put back through the gff-edit
    writer (in place when the patched bytes fit, appended otherwise).
    All staging happens in a private temp directory, so a refusal or a
    crash leaves nothing beside the player's game files. ``name`` is
    the file name that error messages show.
    """
    with tempfile.TemporaryDirectory(prefix="darkfix-stage-") as td:
        cursor = Path(td) / Path(name).name
        cursor.write_bytes(data)
        for n, ((kind, chunk_id), chunk_repairs) in enumerate(
            sorted(group_repairs(repairs).items())
        ):
            code = _extract_chunk(cursor, kind, chunk_id, gff_cat)
            chunk_file = Path(td) / f"chunk{n}"
            chunk_file.write_bytes(
                compute_patched_chunk(
                    code, chunk_repairs, what=f"{name} {kind} {chunk_id}"
                )
            )
            staged = Path(td) / f"pass{n}"
            staged.mkdir()
            cursor = apply_gff_chunk(
                cursor,
                staged / cursor.name,
                kind,
                chunk_id,
                chunk_file,
                gff_cat=gff_cat,
            )
        return cursor.read_bytes()


def apply_gpl_repairs(
    source_path: Path,
    dest_path: Path,
    repairs: list[GplRepair | dict],
    *,
    gff_cat: str | None = None,
) -> Path:
    """Apply GplRepairs to their chunks, writing the modified GFF.

    Dict forms are coerced through [`GplRepair.from_dict`], so a fix
    module's standalone ``apply`` can pass its raw REPAIRS list
    exactly as the applier's compose flow does.

    ``dest_path`` is written only once every fingerprint has matched
    and every chunk is replaced. Chunk-relative addressing means a
    grown chunk cannot disturb another fix's sites; an absolute-offset
    fix (``apply_bytes``) must not target the same file, because its
    sites are file offsets and a grown chunk moves file bytes.
    """
    binary = _gff_cat(gff_cat)
    coerced = [
        r if isinstance(r, GplRepair) else GplRepair.from_dict(r) for r in repairs
    ]
    source = Path(source_path)
    data = repair_gff_bytes(
        source.read_bytes(), coerced, gff_cat=binary, name=source.name
    )
    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


# ------------------------------------------------------- backup + journal


def backup_root(install: Path) -> Path:
    return install / BACKUP_DIR


def backup_file(install: Path, rel: str) -> Path:
    """Copy the pristine file into darkfix-backup/ before first write.

    Never overwrites an existing backup: the only pristine copy
    must not be clobberable by a re-apply.
    """
    src = resolve_install_path(install, rel)
    dst = backup_root(install) / rel
    if dst.exists():
        raise PatchError(f"refusing to overwrite existing backup: {dst}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    copy_atomic(src, dst)
    return dst


def staged_path(path: Path) -> Path:
    return path.with_name(path.name + STAGED_SUFFIX)


def copy_atomic(src: Path, dst: Path) -> None:
    """Copy src over dst so dst is always the old file or the new one."""
    tmp = staged_path(dst)
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def journal_path(install: Path) -> Path:
    return install / JOURNAL_NAME


def write_journal(install: Path, journal: dict) -> Path:
    path = journal_path(install)
    # Staged write + atomic rename (same pattern as the apply write
    # phase): a crash mid-write must never leave torn JSON that
    # blocks both apply and unapply.
    tmp = staged_path(path)
    tmp.write_text(json.dumps(journal, indent=2) + "\n")
    os.replace(tmp, path)
    return path


def read_journal(install: Path) -> dict | None:
    path = journal_path(install)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        message = f"{path} is not valid JSON ({e}); restore manually from {BACKUP_DIR}/"
        if not backup_root(install).is_dir():
            message += (
                f"; no {BACKUP_DIR}/ exists, so nothing was ever"
                f" written: delete {JOURNAL_NAME} to clear it"
            )
        raise PatchError(message) from None


def find_originals(
    install: Path, journal: dict, *, pending: bool = False
) -> dict[str, Path]:
    """Map every journaled file to a verified copy of its original.

    Usually that is the backup; a missing backup is fine when the game
    file already matches its original hash (an earlier --unapply got
    that far). Every copy is hash-checked against the journal; nothing
    is written.

    With pending=True (an interrupted apply: the journal was written
    before the first file), a file the apply never changed is left out:
    one without a backup, or one with a damaged backup beside a game
    file that is still the original (the copy was cut short).
    """
    # Composition (spec 5, 2026-10-07 amendment): several fixes may
    # list the same file. Their recorded original hashes agree by
    # construction (every record carries the same pristine source
    # hash), so the first entry stands.
    wanted: dict[str, str] = {}
    for fix in journal.get("fixes", []):
        for f in fix.get("files", []):
            wanted.setdefault(f["path"], f["original_sha256"])
    if not wanted:
        raise PatchError("journal records no files; nothing to restore")
    found: dict[str, Path] = {}
    for rel, want in sorted(wanted.items()):
        target = resolve_install_path(install, rel)
        backup = backup_root(install) / rel
        if backup.is_file() and sha256_file(backup) == want:
            found[rel] = backup
            continue
        if not backup.is_file() and pending:
            continue
        is_original = target.is_file() and sha256_file(target) == want
        if not backup.is_file():
            if not is_original:
                raise PatchError(
                    f"backup missing: {backup}; the install cannot be"
                    " reverted automatically"
                )
            found[rel] = target
        elif not (pending and is_original):
            raise HashMismatch(
                f"backup {backup} does not match the journaled original hash"
            )
    return found


def restore_from_backup(
    install: Path, journal: dict, *, pending: bool = False
) -> list[str]:
    """Restore every journaled file from darkfix-backup/.

    All originals are verified (find_originals) before any restore
    begins. Every file is put back atomically, and the backups are
    deleted only once all of them are back, so a failure partway
    leaves everything a second --unapply needs. Returns the restored
    relative paths.

    With pending=True, files the interrupted apply never changed need
    no restore; their damaged backups and leftover staged
    <name>.darkfix-tmp files are removed.
    """
    found = find_originals(install, journal, pending=pending)
    for rel, original in found.items():
        target = resolve_install_path(install, rel)
        if original == target:
            continue
        try:
            copy_atomic(original, target)
        except OSError as e:
            raise PatchError(
                f"could not restore {rel}: {e}; every backup is still in"
                f" {BACKUP_DIR}/, so fix the cause and run --unapply again"
            ) from None
    journaled = {f["path"] for x in journal["fixes"] for f in x.get("files", [])}
    for rel in journaled:
        (backup_root(install) / rel).unlink(missing_ok=True)
    if pending:
        for rel in journaled:
            staged_path(resolve_install_path(install, rel)).unlink(missing_ok=True)
            staged_path(backup_root(install) / rel).unlink(missing_ok=True)
        staged_path(journal_path(install)).unlink(missing_ok=True)
    root = backup_root(install)
    for dirpath, _dirnames, _filenames in sorted(os.walk(root, topdown=False)):
        try:
            os.rmdir(dirpath)
        except OSError:
            pass  # not empty; leave it
    return sorted(found)
