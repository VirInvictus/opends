"""darkfix.patcher: the fix-application engine for darkfix patches.

Stdlib-only. Python 3.11+ (tomllib). This is the library half of
the applier; apply.py is the CLI half. ``read_declarations`` and the
two ``check_*_overlaps`` functions are the only reading of a fix
script's EDITS and REPAIRS (docs/reference/fix-format.md): the
applier and the release gate both go through them.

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
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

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

    A path that leaves the install, by `..`, as an absolute path or
    through a link, is refused. verify-install has the same rule.
    """
    current = Path(install)
    for part in install_parts(rel):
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
    return _inside(install, current)


def install_parts(rel: str) -> tuple[str, ...]:
    """Split a manifest or journal path, refusing one that names no file
    below the install."""
    # Windows rules refuse the most: drives and both kinds of slash.
    shape = PureWindowsPath(rel)
    if shape.drive or shape.root or ".." in shape.parts:
        raise PatchError(f"path {rel!r} does not stay inside the install")
    if not shape.parts or "\\" in rel:
        raise PatchError(f"path {rel!r} is not a file name with forward slashes")
    return shape.parts


def path_key(rel: str) -> str:
    """One key per game file: DOS sees `a.dat` and `A.DAT` as one."""
    return "/".join(install_parts(rel)).casefold()


def _inside(install: Path, path: Path) -> Path:
    if not path.resolve().is_relative_to(Path(install).resolve()):
        raise PatchError(f"{path} is a link that leads out of {install}")
    return path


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


# ------------------------------------------------------------- gff chunks
#
# A port of the reader and the replacement policy in our own gff-edit
# (tools/gff-edit/src/lib.rs, MIT; the policy is dsun_music's
# GffFile.replaceResource). It lives here so that a player needs
# nothing but Python. Layout: docs/reference/file-formats.md 1.

SEGMENTED_FLAG = 0x80000000


@dataclass(frozen=True)
class GffChunk:
    """Where one chunk is, and where the file records that."""

    location: int
    length: int
    meta_offset: int  # of the chunk's (location, length) u32 pair


def _gff_unpack(fmt: str, data: bytes, offset: int, end: int, name: str) -> tuple:
    if offset + struct.calcsize(fmt) > end:
        raise PatchError(f"{name}: not a readable GFF file (cut off at {offset:#x})")
    return struct.unpack_from(fmt, data, offset)


def gff_chunks(data: bytes, *, name: str) -> dict[tuple[str, int], GffChunk]:
    """Index a GFF's chunks by (kind, id), as gff-edit lists them."""
    size = len(data)
    magic, version, _, toc, toc_length = _gff_unpack("<4s4I", data, 0, size, name)
    if magic != b"GFFI" or version >> 16 != 3:
        raise PatchError(f"{name}: not a GFF version 3 file")
    toc_end = toc + toc_length
    if toc_end > size:
        raise PatchError(f"{name}: not a readable GFF file (contents table cut off)")
    (types_offset,) = _gff_unpack("<I", data, toc, toc_end, name)
    cursor = toc + types_offset
    (num_types,) = _gff_unpack("<H", data, cursor, toc_end, name)
    cursor += 2

    # (kind, id, meta offset) in file order. The place of a segmented
    # chunk is in a second table, which a GFFI chunk points at.
    rows: list[tuple[str, int, int]] = []
    segmented: list[tuple[int, str, int, list[tuple[int, int]]]] = []
    gffi: list[int] = []
    for _ in range(num_types):
        fourcc, count = _gff_unpack("<4sI", data, cursor, toc_end, name)
        cursor += 8
        kind = fourcc.decode("latin-1").rstrip(" ")
        if count & SEGMENTED_FLAG:
            _, table, runs = _gff_unpack("<iiI", data, cursor, toc_end, name)
            cursor += 12
            entries = []
            for _ in range(runs):
                entries.append(_gff_unpack("<ii", data, cursor, toc_end, name))
                cursor += 8
            segmented.append((len(rows), kind, table, entries))
            continue
        for _ in range(count):
            cid, location, _ = _gff_unpack("<iII", data, cursor, toc_end, name)
            rows.append((kind, cid, cursor + 4))
            if kind == "GFFI":
                gffi.append(location)
            cursor += 12
    # Last first, so the earlier insertion points stay right.
    for at, kind, table, entries in reversed(segmented):
        if not 0 <= table < len(gffi):
            raise PatchError(f"{name}: the {kind} chunks have no location table")
        (listed,) = _gff_unpack("<I", data, gffi[table], size, name)
        if listed != sum(max(0, count) for _, count in entries):
            raise PatchError(f"{name}: the {kind} location table does not add up")
        if gffi[table] + 4 + 8 * listed > size:
            raise PatchError(f"{name}: the {kind} location table is cut off")
        ids = [first + k for first, count in entries for k in range(count)]
        start = gffi[table] + 4
        rows[at:at] = [(kind, cid, start + 8 * i) for i, cid in enumerate(ids)]

    chunks: dict[tuple[str, int], GffChunk] = {}
    for kind, cid, meta in rows:
        location, length = _gff_unpack("<II", data, meta, size, name)
        if location + length > size:
            raise PatchError(f"{name}: {kind} chunk {cid} lies outside the file")
        # Of two chunks with one id, gff-edit uses the first.
        chunks.setdefault((kind, cid), GffChunk(location, length, meta))
    return chunks


def _find_chunk(data: bytes, kind: str, chunk_id: int, name: str) -> GffChunk:
    chunk = gff_chunks(data, name=name).get((kind, chunk_id))
    if chunk is None:
        raise PatchError(f"{name}: no {kind} chunk {chunk_id}")
    return chunk


def read_gff_chunk(data: bytes, kind: str, chunk_id: int, *, name: str) -> bytes:
    chunk = _find_chunk(data, kind, chunk_id, name)
    return bytes(data[chunk.location : chunk.location + chunk.length])


def replace_gff_chunk(
    data: bytes, kind: str, chunk_id: int, new: bytes, *, name: str
) -> bytes:
    """Return ``data`` with one chunk replaced, as gff-edit does it.

    In place when the new bytes fit in the old slot, else appended to
    the file; then the chunk's (location, length) record is updated.
    """
    chunk = _find_chunk(data, kind, chunk_id, name)
    out = bytearray(data)
    location = chunk.location if len(new) <= chunk.length else len(out)
    out[location : location + len(new)] = new
    struct.pack_into("<II", out, chunk.meta_offset, location, len(new))
    return bytes(out)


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
        relocate = d.get("relocate", ())
        if not isinstance(relocate, (list, tuple)) or any(
            type(i) is not int for i in relocate
        ):
            raise PatchError(f"{what}: relocate must be a list of integers")
        repair = cls(
            kind=kind,
            chunk_id=int(d["chunk_id"]),
            offset=offset,
            expect=_coerce_bytes(d["expect"], f"{what}.expect"),
            replace=_coerce_bytes(d["replace"], f"{what}.replace"),
            relocate=tuple(relocate),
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
    release gate can run it where the corpus is absent.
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
    if not detours:
        return bytes(out)
    if len(code) + len(appended) >= GPL_CHUNK_MAX:
        raise PatchError(
            f"{what}: patched chunk would reach {len(code) + len(appended)}"
            f" bytes (JUMP addressing stops at {GPL_CHUNK_MAX:#x})"
        )
    return bytes(out) + bytes(appended)


def group_repairs(
    repairs: list[GplRepair],
) -> dict[tuple[str, int], list[GplRepair]]:
    grouped: dict[tuple[str, int], list[GplRepair]] = {}
    for repair in repairs:
        grouped.setdefault((repair.kind, repair.chunk_id), []).append(repair)
    return grouped


def repair_gff_bytes(data: bytes, repairs: list[GplRepair], *, name: str) -> bytes:
    """Return ``data`` (a GFF) with every repair applied to its chunk.

    ``name`` is the file name that error messages show.
    """
    for (kind, chunk_id), chunk_repairs in sorted(group_repairs(repairs).items()):
        code = read_gff_chunk(data, kind, chunk_id, name=name)
        patched = compute_patched_chunk(
            code, chunk_repairs, what=f"{name} {kind} {chunk_id}"
        )
        data = replace_gff_chunk(data, kind, chunk_id, patched, name=name)
    return data


# ------------------------------------------------------- backup + journal


def backup_root(install: Path) -> Path:
    return install / BACKUP_DIR


def backup_path(install: Path, rel: str) -> Path:
    """Where the original of one game file is kept."""
    return _inside(install, backup_root(install).joinpath(*install_parts(rel)))


def check_no_backup(install: Path, rel: str) -> Path:
    """Refuse when a backup of the file exists; return its path."""
    dst = backup_path(install, rel)
    if dst.exists() or dst.is_symlink():
        raise PatchError(
            f"refusing to overwrite existing backup: {dst}\n"
            f"  (no {JOURNAL_NAME} explains it; if you do not need that copy,"
            f" move it out of {BACKUP_DIR}/ and try again)"
        )
    return dst


def backup_file(install: Path, rel: str) -> Path:
    """Copy the pristine file into darkfix-backup/ before first write.

    Never overwrites an existing backup: the only pristine copy
    must not be clobberable by a re-apply.
    """
    src = resolve_install_path(install, rel)
    dst = check_no_backup(install, rel)
    dst.parent.mkdir(parents=True, exist_ok=True)
    copy_atomic(src, dst)
    return dst


def staged_path(path: Path) -> Path:
    return path.with_name(path.name + STAGED_SUFFIX)


def _replace_atomic(dst: Path, fill) -> None:
    """Let fill() write a file beside dst, then rename it over dst, so
    dst is always the old file or the new one."""
    tmp = staged_path(dst)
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


def write_atomic(dst: Path, data: bytes) -> None:
    _replace_atomic(dst, lambda tmp: tmp.write_bytes(data))


def journal_path(install: Path) -> Path:
    return install / JOURNAL_NAME


def write_journal(install: Path, journal: dict) -> Path:
    path = journal_path(install)
    # Atomic: a crash mid-write must never leave torn JSON that
    # blocks both apply and unapply.
    write_atomic(path, (json.dumps(journal, indent=2) + "\n").encode())
    return path


def _journal_problem(journal: object) -> str | None:
    """What keeps a decoded journal from being one, if anything."""
    if not isinstance(journal, dict):
        return "it is not a JSON object"
    fixes = journal.get("fixes")
    if not isinstance(fixes, list) or not all(isinstance(f, dict) for f in fixes):
        return "it has no list of fixes"
    for fix in fixes:
        files = fix.get("files", [])
        if not isinstance(files, list) or not all(
            isinstance(f, dict)
            and isinstance(f.get("path"), str)
            and isinstance(f.get("original_sha256"), str)
            for f in files
        ):
            return f"the files of {fix.get('id', '?')} are not readable"
    return None


def read_journal(install: Path) -> dict | None:
    path = journal_path(install)
    if not path.is_file():
        return None
    try:
        journal = json.loads(path.read_bytes().decode())
        problem = _journal_problem(journal)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        problem = f"not valid JSON: {e}"
    if problem is None:
        return journal
    message = f"{path} is damaged ({problem}); restore manually from {BACKUP_DIR}/"
    if not backup_root(install).is_dir():
        message += (
            f"; no {BACKUP_DIR}/ exists, so nothing was ever"
            f" written: delete {JOURNAL_NAME} to clear it"
        )
    raise PatchError(message)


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
        backup = backup_path(install, rel)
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
    no restore; their damaged backups are removed. Leftover staged
    <name>.darkfix-tmp files always are.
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
        backup = backup_path(install, rel)
        backup.unlink(missing_ok=True)
        staged_path(backup).unlink(missing_ok=True)
        staged_path(resolve_install_path(install, rel)).unlink(missing_ok=True)
    staged_path(journal_path(install)).unlink(missing_ok=True)
    # Bottom-up, so a folder is empty by the time it is its turn.
    for dirpath, _, _ in os.walk(backup_root(install), topdown=False):
        try:
            os.rmdir(dirpath)
        except OSError:
            pass  # not empty; leave it
    return sorted(found)
