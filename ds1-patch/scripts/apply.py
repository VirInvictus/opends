#!/usr/bin/env python3
r"""apply.py: the darkfix applier.

ds1-patch/scripts/ and ds2-patch/scripts/ hold byte-identical copies
(CI compares them); everything specific to one game comes from the
manifest.toml beside this script. Change both together.

Verifies the install against the patch manifest, backs up every
touched file to darkfix-backup/ next to it, applies each enabled
fix, and records the result in darkfix-applied.json. --unapply
restores the pre-patch state from those backups.

Usage:
    python3 apply.py /path/to/GOG/Dark\ Sun\ Shattered\ Lands
    python3 apply.py /path/to/install --dry-run
    python3 apply.py /path/to/install --enable fix.ds1.tracking
    python3 apply.py /path/to/install --reapply
    python3 apply.py /path/to/install --unapply
    python3 apply.py /path/to/install --verify
    python3 apply.py /path/to/install --status
    python3 apply.py /path/to/install --check-all
    python3 apply.py --selftest

Stdlib-only. Python 3.11+ (tomllib). Distribution format and
applier contract: spec.md §4; per-fix script contract:
docs/reference/fix-format.md.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import importlib.util
import io
import os
import shutil
import struct
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import tomllib

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from darkfix import patcher as P  # noqa: E402 (after the sys.path setup)


def _default_patch_root() -> Path:
    """Patch root for direct CLI runs, in either shipped shape.

    Repo layout: apply.py lives in <patch>/scripts/, so the root is
    the parent directory. Release zips flatten per spec.md section 4:
    apply.py sits beside manifest.toml, so the root is the script's
    own directory.
    """
    for candidate in (SCRIPTS_DIR.parent, SCRIPTS_DIR):
        if (candidate / "manifest.toml").is_file():
            return candidate
    # Neither shape found: keep the repo-layout default so the
    # manifest error is the one the player sees.
    return SCRIPTS_DIR.parent


DEFAULT_PATCH_ROOT = _default_patch_root()


@dataclass
class Layout:
    """Where the patch's pieces live for one invocation."""

    patch_root: Path

    @property
    def manifest_path(self) -> Path:
        return self.patch_root / "manifest.toml"

    @property
    def version(self) -> str:
        try:
            return (self.patch_root / "VERSION").read_text().strip()
        except OSError:
            raise P.PatchError(
                f"missing VERSION file next to the manifest:"
                f" {self.patch_root / 'VERSION'}"
            ) from None

    @property
    def repo_root(self) -> Path:
        return self.patch_root.parent


def load_fix_module(path: Path):
    """Import a per-fix script by file path."""
    path = Path(path)
    spec = importlib.util.spec_from_file_location(f"darkfix_fix_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise P.PatchError(f"cannot load fix script: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as e:  # the script is code: anything can come out
        raise P.ManifestError(f"cannot load fix script: {path}: {e}") from None
    return module


@dataclass
class Fix:
    """What one fix script declares, decoded and shape-checked."""

    id: str
    target: str
    source_sha256: str
    edits: list[P.Edit]
    repairs: list[P.GplRepair]

    @property
    def key(self) -> str:
        return P.path_key(self.target)


def load_fix(patch_root: Path, entry: dict, target_files: dict[str, str]) -> Fix:
    """Load one manifest entry's fix script and check its contract."""
    module = load_fix_module(patch_root / entry["path"])
    fid = entry["id"]
    if getattr(module, "ID", None) != fid:
        raise P.ManifestError(
            f"{entry['path']}: module ID {getattr(module, 'ID', None)!r}"
            f" != manifest id {fid!r}"
        )
    target = getattr(module, "TARGET", None)
    if not isinstance(target, str) or not target:
        raise P.ManifestError(
            f"{fid}: TARGET must name a file relative to the install root"
        )
    source_hash = getattr(module, "SOURCE_SHA256", None)
    if not isinstance(source_hash, str) or len(source_hash) != 64:
        raise P.ManifestError(f"{fid}: SOURCE_SHA256 must be a 64-hex-char sha256")
    hashes = {P.path_key(rel): want for rel, want in target_files.items()}
    manifest_hash = hashes.get(P.path_key(target))
    if manifest_hash is not None and manifest_hash != source_hash:
        raise P.ManifestError(
            f"{fid}: SOURCE_SHA256 disagrees with the manifest"
            f" [target.files] entry for {target}"
        )
    edits, repairs = P.read_declarations(module, fid)
    return Fix(fid, target, source_hash, edits, repairs)


def check_fix_overlaps(fixes: list[Fix]) -> None:
    """Refuse a fix set whose sites overlap (spec.md §5).

    EDITS are compared per file, REPAIRS per chunk. Needs no game data.
    """
    for key in dict.fromkeys(f.key for f in fixes):
        here = [f for f in fixes if f.key == key]
        P.check_edit_overlaps(
            here[0].target, [(f.id, e) for f in here for e in f.edits]
        )
        P.check_repair_overlaps([(f.id, r) for f in here for r in f.repairs])


def check_package(patch_root: Path) -> list[Fix]:
    """The release gate (tools/build-release.sh): every fix must load,
    disabled ones too, since a player can turn any of them on, and the
    default set must not overlap.
    """
    manifest = P.load_manifest(patch_root / "manifest.toml")
    target_files = manifest["target"]["files"]
    fixes = [load_fix(patch_root, e, target_files) for e in manifest["fixes"]]
    enabled, _ = select_fixes(manifest, [], [])
    on = {e["id"] for e in enabled}
    check_fix_overlaps([f for f in fixes if f.id in on])
    return fixes


def select_fixes(
    manifest: dict, enable: list[str], disable: list[str]
) -> tuple[list[dict], list[dict]]:
    """Split the fix list into (enabled, disabled), in manifest order.

    --enable/--disable override the manifest for this run only, so
    nobody has to edit the shipped manifest to try a fix. The journal
    records the set that was actually applied.
    """
    known = [e["id"] for e in manifest["fixes"]]
    unknown = [fid for fid in [*enable, *disable] if fid not in known]
    if unknown:
        raise P.PatchError(
            f"unknown fix id {', '.join(unknown)}; this patch has: {', '.join(known)}"
        )
    both = sorted(set(enable) & set(disable))
    if both:
        raise P.PatchError(f"{', '.join(both)}: both enabled and disabled")
    enabled, disabled = [], []
    for entry in manifest["fixes"]:
        on = entry["id"] in enable or (
            entry.get("enabled", True) and entry["id"] not in disable
        )
        (enabled if on else disabled).append(entry)
    return enabled, disabled


def cmd_apply(
    layout: Layout,
    install: Path,
    *,
    check_all: bool = False,
    enable: list[str] | None = None,
    disable: list[str] | None = None,
    dry_run: bool = False,
    reapply: bool = False,
) -> int:
    if not install.is_dir():
        raise P.PatchError(f"not a directory: {install}")
    manifest = P.load_manifest(layout.manifest_path)
    meta = manifest["meta"]
    name, version = meta["name"], layout.version
    target_files = manifest["target"]["files"]
    enabled, disabled = select_fixes(manifest, enable or [], disable or [])
    if not enabled:
        # Refusing (instead of "applying" zero fixes) avoids writing
        # an empty journal that --unapply could never consume.
        raise P.PatchError(
            "no enabled fixes: the manifest's fix list is empty or"
            " every fix is disabled; nothing to apply (--enable <fix-id>"
            " turns one on)"
        )
    journal = P.read_journal(install)
    # --reapply: where the original of every file patched now is. The
    # new set is checked against those before the install is touched.
    originals: dict[str, Path] = {}
    kept: dict[str, Path] = {}
    applied_ids: list[str | None] = []
    if journal is not None:
        if journal.get("status", "applied") == "pending":
            raise P.PatchError(
                f"an interrupted apply left a pending {P.JOURNAL_NAME} in"
                f" {install}; darkfix-backup/ holds the pristine copies of"
                f" the files it reached; run --unapply to restore them"
            )
        have = _release_of(journal)
        if reapply or check_all:
            found = P.find_originals(install, journal)
            kept = {P.path_key(rel): path for rel, path in found.items()}
        if reapply:
            originals = kept
        elif have != f"{name} {version}":
            # The same fix ids can carry different bytes in another
            # release, so matching ids alone prove nothing.
            raise P.AlreadyApplied(
                f"{have} is applied to this install and this is"
                f" {name} {version}; add --reapply to replace it, or"
                f" run --unapply to remove it"
            )
        applied_ids = [f.get("id") for f in journal["fixes"]]
        if not reapply:
            if applied_ids == [e["id"] for e in enabled]:
                if check_all:
                    _check_all(layout, install, manifest, kept)
                print(
                    f"{name} {version}: already applied"
                    f" ({len(enabled)} fix(es)); nothing to do"
                )
                print("Revert with: apply.py --unapply")
                return 0
            raise P.AlreadyApplied(
                f"{install / P.JOURNAL_NAME} records {applied_ids}, which does"
                f" not match the enabled set"
                f" {[e['id'] for e in enabled]}; add --reapply to replace it, or"
                f" run --unapply to remove it"
            )

    # Check phase: verify everything before touching anything.
    if check_all:
        _check_all(layout, install, manifest, kept)
    print(f"darkfix: {name} {version}")
    print(f"install: {install}")
    if originals:
        print(f"replaces: {have}")
    # spec 5 composition (2026-10-07 amendment): enabled fixes may
    # share a target file when their edit ranges are disjoint; the
    # write phase composes them into one write per file. Overlapping
    # ranges refuse here, before any write, with the offending
    # offsets named.
    fixes = [load_fix(layout.patch_root, e, target_files) for e in enabled]
    check_fix_overlaps(fixes)
    pristine: dict[str, bytes] = {}
    for fix in fixes:
        if fix.key not in pristine:
            target = originals.get(fix.key) or P.resolve_install_path(
                install, fix.target
            )
            if not target.is_file():
                raise P.PatchError(f"{fix.id}: target file not found: {target}")
            pristine[fix.key] = target.read_bytes()
        current = P.sha256_bytes(pristine[fix.key])
        if current != fix.source_sha256:
            raise P.HashMismatch(
                f"{fix.id}: {fix.target} does not match the canonical"
                f" GOG 1.10 hash.\n  expected: {fix.source_sha256}\n"
                f"  actual:   {current}\n"
                f"  (already patched? wrong build? damaged install?)\n"
                f"  (an apply that was interrupted before it finished"
                f" leaves the originals in {P.BACKUP_DIR}/ inside the"
                f" game folder)"
            )
    for key in pristine:
        if key not in originals:
            P.check_no_backup(install, next(f.target for f in fixes if f.key == key))
    for entry in disabled:
        why = "by --disable" if entry["id"] in (disable or []) else "in manifest"
        if originals and entry["id"] in applied_ids:
            why += "; it is applied now, --enable keeps it"
        print(f"  skipped {entry['id']} (disabled {why})")
    if originals:
        known = {e["id"] for e in manifest["fixes"]}
        for fid in applied_ids:
            if fid not in known:
                print(f"  removed {fid} (no longer in this release)")

    # Compose per target: each enabled fix contributes its
    # (disjoint, fingerprint-checked) edits to one merged result;
    # every fix's fingerprints are re-checked in sequence, so a
    # drifted expect still fails the whole apply before any write.
    # Chunk repairs (GplRepair) compose after the byte edits: the
    # repaired chunks are extracted from the edit-composed bytes, so
    # an absolute edit inside a repaired chunk is already in place
    # when the repair's fingerprints are checked, and the chunk
    # replacement carries both. All of it happens in memory, before
    # the journal, so every refusal is pre-write and leaves no trace.
    composed: dict[str, dict] = {}
    for fix in fixes:
        entry_c = composed.setdefault(
            fix.key,
            {
                "path": fix.target,
                "source_hash": fix.source_sha256,
                "patched": pristine[fix.key],
                "ids": [],
                "repairs": [],
            },
        )
        entry_c["patched"] = P.apply_edits(entry_c["patched"], fix.edits, what=fix.id)
        entry_c["repairs"].extend(fix.repairs)
        entry_c["ids"].append(fix.id)
    for entry_c in composed.values():
        if entry_c["repairs"]:
            entry_c["patched"] = P.repair_gff_bytes(
                entry_c["patched"],
                entry_c["repairs"],
                name=entry_c["path"],
            )

    records = []
    for fix in fixes:
        records.append(
            {
                "id": fix.id,
                "files": [
                    {
                        "path": composed[fix.key]["path"],
                        "original_sha256": fix.source_sha256,
                        "patched_sha256": P.sha256_bytes(composed[fix.key]["patched"]),
                    }
                ],
            }
        )
        n_sites = len(fix.edits) + len(fix.repairs)
        print(f"  checked {fix.id} ({fix.target}, {n_sites} site(s))")

    if dry_run:
        for entry_c in composed.values():
            print(f"  would patch {entry_c['path']}: {', '.join(entry_c['ids'])}")
        print(f"\nDRY RUN: {len(records)} fix(es) would apply; nothing was written.")
        return 0

    if originals:
        # Every check passed. Killed in here, the install still carries
        # the old journal with all its backups, or is the original.
        restored = P.restore_from_backup(install, journal)
        P.journal_path(install).unlink()
        print(f"  restored the originals ({', '.join(restored)})")

    # Pending journal first: if the write phase dies between the
    # first write and the last, what is on disk says so, and
    # --unapply can recover from darkfix-backup/ instead of leaving
    # a half-apply nothing will talk about.
    journal = {
        "tool": name,
        "version": version,
        "applied_at": P.utc_now_iso(),
        "status": "pending",
        "fixes": records,
    }
    P.write_journal(install, journal)

    # Write phase: one backup and one atomic write per target file,
    # carrying every fix composed onto it.
    for entry_c in composed.values():
        rel = entry_c["path"]
        target = P.resolve_install_path(install, rel)
        if P.sha256_file(target) != entry_c["source_hash"]:
            raise P.HashMismatch(f"{rel} changed during apply; aborting")
        try:
            P.backup_file(install, rel)
            P.write_atomic(target, entry_c["patched"])
        except OSError as e:
            raise P.PatchError(
                f"could not patch {rel}: {e}; fix the cause, then run --unapply"
                f" to restore what was already changed"
            ) from None
        print(f"  applied {', '.join(entry_c['ids'])} -> {rel}")

    journal["status"] = "applied"
    P.write_journal(install, journal)
    print(f"\nOK: {len(records)} fix(es) applied.")
    print(f"Journal: {install / P.JOURNAL_NAME}")
    print("Revert with: apply.py --unapply")
    return 0


def cmd_unapply(layout: Layout, install: Path) -> int:
    if not install.is_dir():
        raise P.PatchError(f"not a directory: {install}")
    manifest = P.load_manifest(layout.manifest_path)
    name = manifest["meta"]["name"]
    journal = P.read_journal(install)
    if journal is None:
        message = f"no {P.JOURNAL_NAME} in {install}; nothing to unapply"
        if P.backup_root(install).is_dir():
            message += (
                f"\n  {P.BACKUP_DIR}/ exists without a journal; if an"
                f" apply was interrupted before it wrote anything,"
                f" restore manually by copying those files back over"
                f" the game files"
            )
        raise P.NotApplied(message)
    pending = journal.get("status", "applied") == "pending"
    restored = P.restore_from_backup(install, journal, pending=pending)
    skipped = []
    if pending:
        journaled = [
            f["path"] for fix in journal["fixes"] for f in fix.get("files", [])
        ]
        skipped = [rel for rel in journaled if rel not in restored]
    (install / P.JOURNAL_NAME).unlink()
    if pending:
        print(f"{name} {layout.version}: recovered from an interrupted apply")
    else:
        print(f"{name} {layout.version}: unapplied")
    for rel in restored:
        print(f"  restored {rel}")
    for rel in skipped:
        print(
            f"  untouched {rel} (no backup: the interrupted apply never"
            f" reached this file)"
        )
    print("\nOK: install restored to its pre-patch state.")
    return 0


def cmd_verify(layout: Layout, install: Path) -> int:
    """Check a patched install still matches its journal.

    Hash check on every journaled file, plus a byte check at every
    EDITS site (catches partial reverts the file hash would hide
    only if the file drifted back to a different patch state; the
    hash is the primary gate, the site check is the explanation).
    """
    if not install.is_dir():
        raise P.PatchError(f"not a directory: {install}")
    manifest = P.load_manifest(layout.manifest_path)
    journal = P.read_journal(install)
    if journal is None:
        raise P.NotApplied(f"no {P.JOURNAL_NAME} in {install}; nothing to verify")
    if journal.get("status", "applied") == "pending":
        # The files may all match (a crash after the last write), but
        # apply and --status both call this state interrupted.
        raise P.PatchError(
            f"an apply was interrupted and left a pending {P.JOURNAL_NAME} in"
            f" {install}; run --unapply to restore the originals, then apply"
            " again"
        )
    fixes_by_id: dict[str, Fix] = {}
    have = _release_of(journal)
    ours = f"{manifest['meta']['name']} {layout.version}"
    same_release = have == ours
    if not same_release:
        # Another release may patch the same sites with other bytes.
        print(f"  note: {have} is applied and this is {ours}; checking by hash only")
    for entry in manifest["fixes"] if same_release else []:
        try:
            fixes_by_id[entry["id"]] = load_fix(
                layout.patch_root, entry, manifest["target"]["files"]
            )
        except P.PatchError:
            pass  # verify works from the journal alone if scripts moved
    failures: list[str] = []
    for fix in journal.get("fixes", []):
        fid = fix.get("id", "?")
        for f in fix.get("files", []):
            rel = f["path"]
            target = P.resolve_install_path(install, rel)
            if not target.is_file():
                failures.append(f"{fid}: {rel} is missing")
                continue
            current = P.sha256_file(target)
            if current != f.get("patched_sha256"):
                failures.append(
                    f"{fid}: {rel} hash drifted from the journaled patched hash"
                )
            declared = fixes_by_id.get(fid)
            if not same_release:
                pass
            elif declared is None:
                print(f"  note: {fid}: no usable fix script; checked by hash only")
            elif declared.key == P.path_key(rel):
                data = target.read_bytes()
                for e in declared.edits:
                    seg = data[e.offset : e.offset + len(e.replace)]
                    if seg != e.replace:
                        failures.append(
                            f"{fid}: bytes at {e.offset:#x} are"
                            f" {seg.hex()}, expected {e.replace.hex()}"
                        )

    # Repair site check, composed across every journaled fix on the
    # file: a repaired chunk must carry its repairs AND any absolute
    # edit whose site falls inside it (the beta composition). The
    # pristine bytes come from the backup; without the backup the
    # journaled file hash is the only gate.
    # That needs every fix on the file: with one script missing, the
    # chunk its repairs share with others would look wrong.
    files_all: dict[str, list[Fix | None]] = {}
    for fix in journal.get("fixes", []):
        for f in fix.get("files", []):
            files_all.setdefault(f["path"], []).append(
                fixes_by_id.get(fix.get("id", "?"))
            )
    for rel, items in sorted(files_all.items()):
        if None in items or not any(f.repairs for f in items):
            continue
        target = P.resolve_install_path(install, rel)
        if not target.is_file():
            continue  # already reported missing above
        backup = P.backup_path(install, rel)
        if not backup.is_file():
            print(
                f"  note: {rel}: repair sites checked by hash only (no pristine backup)"
            )
            continue
        pristine, patched = backup.read_bytes(), target.read_bytes()
        try:
            chunks = P.gff_chunks(pristine, name=f"{P.BACKUP_DIR}/{rel}")
        except P.PatchError as e:
            failures.append(f"{e}; repair sites not checked")
            continue
        chunk_repairs: dict[tuple[str, int], list[P.GplRepair]] = {}
        chunk_edits: dict[tuple[str, int], list[tuple[int, P.Edit]]] = {}
        for f in items:
            for e in f.edits:
                for (kind, cid), chunk in chunks.items():
                    off, length = chunk.location, chunk.length
                    if off <= e.offset and e.offset + len(e.replace) <= off + length:
                        chunk_edits.setdefault((kind, cid), []).append(
                            (e.offset - off, e)
                        )
            for r in f.repairs:
                chunk_repairs.setdefault((r.kind, r.chunk_id), []).append(r)
        for (kind, cid), repairs_for_chunk in sorted(chunk_repairs.items()):
            try:
                base = bytearray(P.read_gff_chunk(pristine, kind, cid, name=rel))
                edits_here = chunk_edits.get((kind, cid), [])
                for chunk_off, e in sorted(edits_here, key=lambda x: x[0]):
                    base[chunk_off : chunk_off + len(e.replace)] = e.replace
                expected = P.compute_patched_chunk(
                    bytes(base),
                    repairs_for_chunk,
                    what=f"{rel} {kind} {cid}",
                )
                current = P.read_gff_chunk(patched, kind, cid, name=rel)
            except P.PatchError as e:
                failures.append(f"{rel}: {kind} {cid}: {e}")
                continue
            if current != expected:
                failures.append(
                    f"{rel}: {kind} {cid} does not match the composed"
                    f" repaired bytes (drifted or partial)"
                )
    if failures:
        for f in failures:
            print(f"FAIL: {f}")
        print(f"\nVERIFY FAILED ({len(failures)} problem(s))")
        return 1
    ids = ", ".join(f.get("id", "?") for f in journal.get("fixes", []))
    print(f"{have}: applied [{ids}]")
    print("\nVERIFY OK")
    return 0


def _release_of(journal: dict) -> str:
    return f"{journal.get('tool', 'darkfix')} {journal.get('version', '?')}"


def cmd_status(layout: Layout, install: Path) -> int:
    if not install.is_dir():
        raise P.PatchError(f"not a directory: {install}")
    manifest = P.load_manifest(layout.manifest_path)
    meta = manifest["meta"]
    print(
        f"patch:    {meta['name']} {layout.version} (schema {meta['schema_version']})"
    )
    print(
        f"target:   {meta['game']} GOG {manifest['target'].get('engine_version', '?')}"
    )
    print(f"install:  {install}")
    journal = P.read_journal(install)
    applied: set[str | None] = set()
    if journal and journal.get("status", "applied") == "pending":
        print(
            f"state:    INTERRUPTED (pending {P.JOURNAL_NAME} from a"
            f" crashed apply; {_release_of(journal)})"
        )
        for fix in journal.get("fixes", []):
            print(f"          {fix.get('id')}")
        print(
            "          recover: --unapply restores what the interrupted"
            " run reached from darkfix-backup/"
        )
    elif journal:
        print(
            f"state:    applied {journal.get('applied_at', '?')}"
            f" ({_release_of(journal)})"
        )
        applied = {fix.get("id") for fix in journal["fixes"]}
        for fix in journal["fixes"]:
            print(f"          {fix.get('id')}")
    else:
        print("state:    not applied")
    print("fixes:")
    for entry in manifest["fixes"]:
        state = "enabled" if entry.get("enabled", True) else "disabled"
        if applied:
            state += ", applied" if entry["id"] in applied else ""
            state = f"{state:<17}"
        print(f"  [{state:<8}] {entry['id']}")
        if entry.get("summary"):
            print(f"             {entry['summary']}")
    return 0


def _check_all(
    layout: Layout, install: Path, manifest: dict, originals: dict[str, Path]
) -> None:
    """Full-install check against the canonical hash manifest.

    Authoring-time gate: catches a wrong engine build even in
    files no fix touches. Player zips do not ship docs/, so this
    is skipped by default and errors only when asked for. A file that
    is patched now is checked by its copy in ``originals``.
    """
    ref_rel = manifest["target"].get("reference_manifest")
    if not ref_rel:
        raise P.PatchError("manifest declares no [target] reference_manifest")
    ref = layout.repo_root / ref_rel
    if not ref.is_file():
        raise P.PatchError(
            f"reference manifest not found: {ref} (authoring check"
            " only; a distributed zip does not ship docs/)"
        )
    with ref.open("rb") as f:
        reference = tomllib.load(f)
    expected = reference.get("files", {})
    patterns = reference.get("runtime_state", {}).get("patterns", [])
    missing: list[str] = []
    mismatched: list[str] = []
    matched = 0
    for rel, want in expected.items():
        if any(fnmatch.fnmatchcase(rel, pat) for pat in patterns):
            continue
        target = originals.get(P.path_key(rel)) or P.resolve_install_path(install, rel)
        if not target.is_file():
            missing.append(rel)
        elif P.sha256_file(target) != want:
            mismatched.append(rel)
        else:
            matched += 1
    print(
        f"  full-install check vs {ref_rel}: {matched} matched,"
        f" {len(mismatched)} mismatched, {len(missing)} missing"
    )
    if mismatched or missing:
        detail = ", ".join((mismatched + missing)[:5])
        raise P.HashMismatch(
            f"install does not match the canonical manifest ({detail}...)"
        )


# --------------------------------------------------------------- selftest


# GPLDATA.GFF after each patch's default enabled set. Update it in the
# commit that changes a default-on fix, never to quiet a failure.
SHIPPED_GPLDATA_SHA256 = {
    "ds1": "03524211766e950f67272ca3bc0009b46047e82ae6fe0be1b79a06134eb4ae46",
    "ds2": "316bbe66b5a0cee9ab7b5451a59b9295115e925369e4a02bf12aaaa11f7a393a",
}


def _synth_bytes(n: int) -> bytes:
    return bytes(((i * 7 + 13) & 0xFF) for i in range(n))


def _minimal_gff(chunks: list[tuple[str, int, bytes]]) -> bytes:
    """Build a minimal valid GFF holding the given (kind, id, bytes)
    chunks, one type per kind. Layout per docs/reference/file-formats.md §1:
    28-byte header, chunk data from 28, TOC with one type list and an
    empty free list. Selftest-only; the applier itself never writes
    GFFs from scratch.
    """
    kinds: dict[str, list[tuple[int, bytes]]] = {}
    for kind, cid, data in chunks:
        kinds.setdefault(kind, []).append((cid, data))
    data_area = bytearray()
    entries: list[tuple[str, list[tuple[int, int, int]]]] = []
    for kind, items in kinds.items():
        rows = []
        for cid, data in items:
            off = 28 + len(data_area)
            data_area.extend(data)
            rows.append((cid, off, len(data)))
        entries.append((kind, rows))
    toc_location = 28 + len(data_area)
    types_offset = 8
    body = bytearray()
    body += struct.pack("<H", len(entries))
    for kind, rows in entries:
        body += kind.encode("ascii").ljust(4)
        body += struct.pack("<I", len(rows))
        for cid, off, length in rows:
            body += struct.pack("<iII", cid, off, length)
    free_list_offset = types_offset + len(body)
    body += struct.pack("<H", 0)
    toc = struct.pack("<II", types_offset, free_list_offset) + bytes(body)
    toc_length = len(toc)
    header = b"GFFI" + struct.pack(
        "<IIIIII",
        0x00030000,
        28,
        toc_location,
        toc_length,
        0,
        1,
    )
    assert len(header) == 28
    return bytes(header) + bytes(data_area) + toc


def _make_patch(
    tmp: Path,
    name: str,
    target: str,
    target_hash: str,
    edits: list[P.Edit],
) -> tuple[Path, str]:
    """Single-target form of _make_multi_patch."""
    root = _make_multi_patch(tmp, name, [(target, target_hash, edits)])
    return root, f"fix.selftest.{name}.0"


def _make_multi_patch(
    tmp: Path,
    name: str,
    targets: list[tuple[str, str, list[P.Edit]]],
) -> Path:
    """Generate a self-contained patch tree in tmp with one fix per
    (target, hash, edits) entry. The same target may appear twice:
    that is how the composition refusal is exercised. The generated
    fix scripts go through the real load path, not a shortcut.
    """
    root = tmp / name
    (root / "fixes").mkdir(parents=True)
    entries = []
    for i, entry_spec in enumerate(targets):
        target, target_hash, edits = entry_spec[0], entry_spec[1], entry_spec[2]
        repairs = entry_spec[3] if len(entry_spec) > 3 else []
        fid = f"fix.selftest.{name}.{i}"
        lines = [
            '"""Selftest fix: generated by apply.py --selftest."""',
            "",
            f'ID = "{fid}"',
            f'TARGET = "{target}"',
            f'SOURCE_SHA256 = "{target_hash}"',
        ]
        if edits:
            lines.append("EDITS = [")
            for e in edits:
                lines.append(
                    f'    {{"offset": {e.offset},'
                    f' "expect": "{e.expect.hex()}",'
                    f' "replace": "{e.replace.hex()}"}},'
                )
            lines.append("]")
        else:
            lines.append("EDITS = []")
        if repairs:
            lines.append("REPAIRS = [")
            for r in repairs:
                rel = ", ".join(str(x) for x in r.relocate)
                lines.append(
                    f'    {{"kind": "{r.kind}", "chunk_id": {r.chunk_id},'
                    f' "offset": {r.offset},'
                    f' "expect": "{r.expect.hex()}",'
                    f' "replace": "{r.replace.hex()}",'
                    f' "relocate": [{rel}]}},'
                )
            lines.append("]")
        script = f"{i:03d}-selftest.py"
        (root / "fixes" / script).write_text("\n".join(lines) + "\n")
        entries.append((fid, script, target, target_hash))
    (root / "VERSION").write_text("0.0.1\n")
    file_hashes: dict[str, str] = {}
    for _fid, _script, target, target_hash in entries:
        file_hashes[target] = target_hash
    manifest = (
        "[meta]\n"
        "schema_version = 1\n"
        'game = "ds1"\n'
        f'name = "{name}"\n'
        'license = "MIT"\n'
        "\n"
        "[target]\n"
        'source = "GOG"\n'
        'engine_version = "1.10"\n'
        "\n"
        "[target.files]\n"
        + "".join(f'"{t}" = "{h}"\n' for t, h in file_hashes.items())
        + "\n"
        + "".join(
            f'[[fixes]]\nid = "{fid}"\npath = "fixes/{script}"\nenabled = true\n\n'
            for fid, script, _t, _h in entries
        )
    )
    (root / "manifest.toml").write_text(manifest)
    return root


def _quiet(argv: list[str], root: Path) -> tuple[int, str]:
    """run() with its output captured: (exit code, stdout + stderr)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = run(argv, patch_root=root)
    return rc, out.getvalue()


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _two_file_patch(tmp: Path, name: str) -> tuple[Path, Path, dict[str, bytes]]:
    """A two-target patch plus a pristine install for it."""
    pristine = {"A.DAT": _synth_bytes(1024), "B.DAT": _synth_bytes(2048)}
    install = tmp / f"inst-{name}"
    install.mkdir()
    targets = []
    for rel, data in pristine.items():
        (install / rel).write_bytes(data)
        edit = P.Edit(offset=4, expect=data[4:6], replace=b"\x55\x66")
        targets.append((rel, P.sha256_bytes(data), [edit]))
    return _make_multi_patch(tmp, name, targets), install, pristine


def _selftest_recovery(ok) -> None:
    """Backups and restores survive being cut short (issue #74)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-recovery-") as td:
        tmp = Path(td)

        # A backup copy cut short before the game file was touched,
        # as an older applier could leave it, plus a stray staged copy.
        root, install, pristine = _two_file_patch(tmp, "cutbackup")
        _quiet([str(install)], root)
        journal = P.read_journal(install)
        _quiet([str(install), "--unapply"], root)
        journal["status"] = "pending"
        P.write_journal(install, journal)
        backups = P.backup_root(install)
        backups.mkdir()
        (backups / "A.DAT").write_bytes(pristine["A.DAT"][:100])
        P.staged_path(backups / "B.DAT").write_bytes(b"half")
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("a truncated backup does not block recovery", rc == 0)
        ok("recovery leaves only the pristine files", _tree(install) == pristine)

        # The same truncated backup must still refuse when the game
        # file is NOT the original: nothing good is left to keep.
        P.write_journal(install, journal)
        backups.mkdir()
        (backups / "A.DAT").write_bytes(pristine["A.DAT"][:100])
        (install / "A.DAT").write_bytes(b"patched")
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("a truncated backup of a patched file refuses", rc == 1)
        ok("that refusal keeps the backup", (backups / "A.DAT").is_file())

        # A restore that fails on the second file keeps every backup,
        # and a second --unapply finishes the job.
        root, install, pristine = _two_file_patch(tmp, "midrestore")
        _quiet([str(install)], root)
        (install / "B.DAT").unlink()
        (install / "B.DAT").mkdir()
        rc, text = _quiet([str(install), "--unapply"], root)
        backups = P.backup_root(install)
        ok(
            "a failed restore refuses and keeps every backup",
            rc == 1
            and "could not restore B.DAT" in text
            and (backups / "A.DAT").is_file()
            and (backups / "B.DAT").is_file(),
        )
        (install / "B.DAT").rmdir()
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("a second unapply completes it", rc == 0 and _tree(install) == pristine)

        # Killed between deleting backups and deleting the journal.
        _quiet([str(install)], root)
        (install / "A.DAT").write_bytes(pristine["A.DAT"])
        (backups / "A.DAT").unlink()
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("an already restored file counts as restored", rc == 0)
        ok("nothing is left over", _tree(install) == pristine)


def _selftest_selection(ok) -> None:
    """--enable, --disable and --dry-run (issue #106)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-select-") as td:
        root, install, pristine = _two_file_patch(Path(td), "select")
        manifest = root / "manifest.toml"
        text = manifest.read_text()
        head, _, tail = text.rpartition("enabled = true")
        manifest.write_text(head + "enabled = false" + tail)
        before = manifest.read_bytes()
        first, second = "fix.selftest.select.0", "fix.selftest.select.1"

        rc, out = _quiet([str(install), "--enable", second, "--dry-run"], root)
        ok(
            "dry run lists both files",
            rc == 0 and "would patch A.DAT" in out and "would patch B.DAT" in out,
        )
        ok("dry run writes nothing", _tree(install) == pristine)

        rc, _ = _quiet([str(install), "--enable", second, "--disable", first], root)
        ids = [f["id"] for f in P.read_journal(install)["fixes"]]
        ok("flags choose the applied set", rc == 0 and ids == [second])
        ok(
            "the unselected file is untouched",
            _tree(install)["A.DAT"] == pristine["A.DAT"],
        )
        rc, _ = _quiet([str(install), "--verify"], root)
        ok("verify follows the journal, not the manifest", rc == 0)
        rc, _ = _quiet([str(install)], root)
        ok("a different set over that journal refuses", rc == 1)
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("a flag-selected apply reverts", rc == 0 and _tree(install) == pristine)
        ok("the manifest was never edited", manifest.read_bytes() == before)

        rc, out = _quiet([str(install), "--enable", "fix.selftest.nope"], root)
        ok(
            "an unknown fix id refuses and lists the known ones",
            rc == 1 and first in out,
        )
        rc, _ = _quiet([str(install), "--enable", first, "--disable", first], root)
        ok("enabling and disabling one fix refuses", rc == 1)

        # A dry run is only worth something if it fails where a real
        # run would.
        (install / "A.DAT").write_bytes(b"wrong")
        rc, _ = _quiet([str(install), "--dry-run"], root)
        ok("dry run still refuses a wrong file", rc == 1)


def _selftest_reapply(ok) -> None:
    """--reapply replaces an applied set in one step (issue #154)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-reapply-") as td:
        tmp = Path(td)
        old, install, pristine = _two_file_patch(tmp, "old")
        one = P.Edit(offset=8, expect=pristine["A.DAT"][8:10], replace=b"\x77\x88")
        new = _make_multi_patch(
            tmp, "new", [("A.DAT", P.sha256_bytes(pristine["A.DAT"]), [one])]
        )
        (new / "VERSION").write_text("0.0.2\n")
        want = {**pristine, "A.DAT": P.apply_edits(pristine["A.DAT"], [one])}

        def game_files() -> dict[str, bytes]:
            return {k: v for k, v in _tree(install).items() if k in pristine}

        rc, _ = _quiet([str(install), "--reapply"], old)
        ok("--reapply on an unpatched install just applies", rc == 0)
        before = _tree(install)
        rc, out = _quiet([str(install)], new)
        ok("a plain apply over it names --reapply", rc == 1 and "--reapply" in out)
        rc, _ = _quiet([str(install), "--reapply", "--dry-run"], new)
        ok("a dry run passes and writes nothing", rc == 0 and _tree(install) == before)

        # A new release that fails any check leaves the old one alone.
        script = new / "fixes" / "000-selftest.py"
        good = script.read_text()
        # Another length, so no cached bytecode of the good one is used.
        script.write_text(good.replace(one.expect.hex(), "0000") + "# bad\n")
        rc, _ = _quiet([str(install), "--reapply"], new)
        ok("a failed check changes nothing", rc == 1 and _tree(install) == before)
        script.write_text(good)
        backup = P.backup_root(install) / "B.DAT"
        backup.write_bytes(b"damaged")
        rc, _ = _quiet([str(install), "--reapply"], new)
        ok(
            "a damaged backup changes nothing, even for a file the new"
            " release leaves alone",
            rc == 1 and game_files() == {k: before[k] for k in pristine},
        )
        backup.write_bytes(pristine["B.DAT"])

        rc, _ = _quiet([str(install), "--reapply"], new)
        journal = P.read_journal(install)
        ok(
            "one step replaces the old release",
            rc == 0 and game_files() == want and journal["version"] == "0.0.2",
        )
        rc, _ = _quiet([str(install), "--verify"], new)
        ok("the result verifies", rc == 0)
        rc, _ = _quiet([str(install), "--unapply"], new)
        ok("and reverts to the originals", rc == 0 and _tree(install) == pristine)

        # Another set of the same release.
        second = "fix.selftest.old.1"
        _quiet([str(install)], old)
        rc, out = _quiet([str(install), "--reapply", "--disable", second], old)
        ok(
            "--reapply takes --disable",
            rc == 0 and _tree(install)["B.DAT"] == pristine["B.DAT"],
        )
        manifest = old / "manifest.toml"
        head, _, tail = manifest.read_text().rpartition("enabled = true")
        manifest.write_text(head + "enabled = false" + tail)
        rc, _ = _quiet([str(install), "--reapply", "--enable", second], old)
        ok(
            "--reapply takes --enable",
            rc == 0 and _tree(install)["B.DAT"] != pristine["B.DAT"],
        )
        rc, out = _quiet([str(install), "--reapply"], old)
        ok("a fix that drops out is named", rc == 0 and "--enable keeps it" in out)

        # An interrupted apply is recovered first, by the player.
        journal = P.read_journal(install)
        P.write_journal(install, {**journal, "status": "pending"})
        before = _tree(install)
        rc, out = _quiet([str(install), "--reapply"], new)
        ok(
            "--reapply refuses a pending journal",
            rc == 1 and "--unapply" in out and _tree(install) == before,
        )
        P.write_journal(install, journal)

        # Killed after the originals were back, before the journal went.
        real = P.restore_from_backup

        def cut_short(*args) -> None:
            real(*args)
            raise KeyboardInterrupt

        try:
            P.restore_from_backup = cut_short
            _quiet([str(install), "--reapply"], new)
        except KeyboardInterrupt:
            pass
        finally:
            P.restore_from_backup = real
        ok(
            "a cut-short --reapply leaves the originals and the old journal",
            game_files() == pristine and P.read_journal(install) == journal,
        )
        rc, _ = _quiet([str(install), "--reapply"], new)
        ok("and a second one completes", rc == 0 and game_files() == want)


def _selftest_declarations(ok) -> None:
    """What a fix script must declare (issues #118, #126, #137)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-declare-") as td:
        root, install, pristine = _two_file_patch(Path(td), "declare")
        script = root / "fixes" / "001-selftest.py"
        good = script.read_text()
        head = good[: good.index("EDITS")]
        first, second = "fix.selftest.declare.0", "fix.selftest.declare.1"
        ok("a fix needs no apply function", "def apply" not in good)
        script.write_text(good + "\n\ndef apply(source_path, dest_path):\n    pass\n")
        rc, _ = _quiet([str(install), "--dry-run"], root)
        ok("a fix may still define one", rc == 0)

        for label, text in [
            (
                "no declarations",
                head + "def apply(source_path, dest_path):\n    pass\n",
            ),
            ("EDITS that is not a list", head + "EDITS = 5\n"),
            ("an edit without a replacement", head + 'EDITS = [{"offset": 1}]\n'),
            (
                "an edit with a bad offset",
                head + 'EDITS = [{"offset": "x", "expect": "00", "replace": "01"}]\n',
            ),
            (
                "an edit that changes length",
                head + 'EDITS = [{"offset": 1, "expect": "00", "replace": "0102"}]\n',
            ),
            ("REPAIRS that is not a list", head + 'REPAIRS = "00"\n'),
        ]:
            script.write_text(text)
            rc, out = _quiet([str(install)], root)
            ok(f"{label}: refused by name", rc == 1 and f"error: {second}" in out)
            manifest = (root / "manifest.toml").read_text()
            front, _, back = manifest.rpartition("enabled = true")
            (root / "manifest.toml").write_text(front + "enabled = false" + back)
            try:
                check_package(root)
                ok(f"{label}: refused by the release gate when disabled", False)
            except P.PatchError:
                ok(f"{label}: refused by the release gate when disabled", True)
            (root / "manifest.toml").write_text(manifest)
        script.write_text(good)
        ok("the release gate accepts the good set", len(check_package(root)) == 2)

        manifest = root / "manifest.toml"
        text = manifest.read_text()
        manifest.write_text(
            text.replace(
                f'id = "{first}"\n', f'id = "{first}"\nsummary = "Say hello."\n'
            )
        )
        rc, out = _quiet([str(install), "--status"], root)
        ok(
            "status shows a summary where there is one",
            rc == 0 and out.count("Say hello.") == 1 and second in out,
        )
        manifest.write_text(text)

        script.unlink()
        rc, out = _quiet([str(install)], root)
        ok(
            "a missing fix script refuses cleanly",
            rc == 1 and "cannot load fix script" in out and _tree(install) == pristine,
        )
        script.write_text(good)
        _quiet([str(install)], root)
        script.unlink()
        rc, out = _quiet([str(install), "--verify"], root)
        ok(
            "verify works from the journal without it",
            rc == 0 and f"{second}: no usable fix script" in out,
        )
        (install / "B.DAT").write_bytes(pristine["B.DAT"])
        rc, _ = _quiet([str(install), "--verify"], root)
        ok("and still catches a changed file", rc == 1)


def _selftest_filename_case(ok) -> None:
    """Lowercase installs work; ambiguous ones refuse (issue #106)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-case-") as td:
        root, install, pristine = _two_file_patch(Path(td), "case")
        (install / "A.DAT").rename(install / "a.dat")
        lower = {"a.dat": pristine["A.DAT"], "B.DAT": pristine["B.DAT"]}
        rc, _ = _quiet([str(install)], root)
        ok("a lowercase target applies", rc == 0)
        ok(
            "the patch lands on the existing file",
            (install / "a.dat").read_bytes() != pristine["A.DAT"]
            and "A.DAT" not in {e.name for e in install.iterdir()},
        )
        rc, _ = _quiet([str(install), "--verify"], root)
        ok("verify finds a lowercase target", rc == 0)
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("unapply restores under the same name", rc == 0 and _tree(install) == lower)

        if (install / "A.dat").exists():
            print("  SKIP: case-insensitive filesystem; collision not testable")
            return
        (install / "A.DAT").write_bytes(pristine["A.DAT"])
        rc, out = _quiet([str(install)], root)
        ok("two names differing only by case refuse", rc == 1 and "a.dat" in out)


def _selftest_containment(ok) -> None:
    """Nothing is read or written outside the game folder (issue #160)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-inside-") as td:
        tmp = Path(td)
        data = _synth_bytes(64)
        edit = P.Edit(offset=4, expect=data[4:6], replace=b"\x55\x66")
        outside = tmp / "outside"
        outside.mkdir()
        (outside / "FILE.DAT").write_bytes(data)

        def game(name: str, target: str) -> tuple[Path, Path]:
            root, _ = _make_patch(tmp, name, target, P.sha256_bytes(data), [edit])
            install = tmp / f"inst-{name}"
            (install / "SUB").mkdir(parents=True)
            (install / "SUB" / "FILE.DAT").write_bytes(data)
            return root, install

        root, install = game("bad", "SUB/FILE.DAT")
        for rel in ("", ".", "../outside/FILE.DAT", "/FILE.DAT", "C:FILE.DAT"):
            for find in (P.resolve_install_path, P.backup_path):
                try:
                    find(install, rel)
                    ok(f"{find.__name__} refuses {rel!r}", False)
                except P.PatchError:
                    ok(f"{find.__name__} refuses {rel!r}", True)
        try:
            P.resolve_install_path(install, "SUB\\FILE.DAT")
            ok("a backslash path is refused", False)
        except P.PatchError:
            ok("a backslash path is refused", True)

        rc, _ = _quiet([str(install)], root)
        ok("a file in a folder is patched", rc == 0)
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok(
            "unapply leaves no backup folder behind",
            rc == 0 and not P.backup_root(install).exists(),
        )

        # A backup nobody recorded stops the apply before it starts.
        stray = P.backup_path(install, "SUB/FILE.DAT")
        stray.parent.mkdir(parents=True)
        stray.write_bytes(data)
        before = _tree(install)
        for argv in ([str(install)], [str(install), "--dry-run"]):
            rc, out = _quiet(argv, root)
            ok(
                f"a stray backup refuses before any write ({len(argv)} args)",
                rc == 1 and "existing backup" in out and _tree(install) == before,
            )
        shutil.rmtree(P.backup_root(install))

        try:
            (tmp / "link").symlink_to(outside)
        except OSError:
            print("  SKIP: no symlinks here; link escapes not testable")
            return
        clean = _tree(outside)

        root, install = game("leaf", "SUB/FILE.DAT")
        (install / "SUB" / "FILE.DAT").unlink()
        (install / "SUB" / "FILE.DAT").symlink_to(outside / "FILE.DAT")
        rc, out = _quiet([str(install)], root)
        ok("a game file that links outside refuses", rc == 1 and "leads out" in out)

        for label, at in [("folder", ""), ("subfolder", "SUB")]:
            root, install = game(f"backup-{label}", "SUB/FILE.DAT")
            link = P.backup_root(install) / at if at else P.backup_root(install)
            link.parent.mkdir(exist_ok=True)
            link.symlink_to(outside)
            rc, out = _quiet([str(install)], root)
            ok(
                f"a backup {label} that links outside refuses",
                rc == 1
                and "leads out" in out
                and P.read_journal(install) is None
                and _tree(outside) == clean,
            )
            # The same link under an existing journal.
            digest = P.sha256_bytes(data)
            entry = {"path": "SUB/FILE.DAT", "original_sha256": digest}
            P.write_journal(install, {"fixes": [{"id": "x", "files": [entry]}]})
            rc, out = _quiet([str(install), "--unapply"], root)
            ok(
                f"and unapply does not follow it ({label})",
                rc == 1 and "leads out" in out and _tree(outside) == clean,
            )

        root, install = game("staged", "SUB/FILE.DAT")
        staged = P.staged_path(install / "SUB" / "FILE.DAT")
        staged.symlink_to(outside / "FILE.DAT")
        rc, _ = _quiet([str(install)], root)
        ok("a link in the staging place is not followed", _tree(outside) == clean)


def _selftest_damage(ok) -> None:
    """Damaged journals, scripts and disks give a message (issue #160)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-damage-") as td:
        root, install, pristine = _two_file_patch(Path(td), "damage")
        journal = P.journal_path(install)
        for label, raw in [
            ("bytes that are no text", b"\xff\xfe"),
            ("a list", b"[]"),
            ("a number", b"123"),
            ("an empty object", b"{}"),
            ("fixes that are no list", b'{"fixes": 5}'),
            ("files without a path", b'{"fixes": [{"files": [{}]}]}'),
        ]:
            journal.write_bytes(raw)
            codes = []
            for flag in ("--status", "--unapply", "--verify", "--reapply"):
                rc, out = _quiet([str(install), flag], root)
                codes.append(rc == 1 and "is damaged" in out)
            ok(f"a journal holding {label} is reported", all(codes))
        journal.unlink()

        script = root / "fixes" / "001-selftest.py"
        good = script.read_text()
        for label, text in [("a syntax error", "x ="), ("an exception", "1 / 0")]:
            script.write_text(good + text + "\n")
            rc, out = _quiet([str(install)], root)
            ok(
                f"{label} in a fix script is reported",
                rc == 1 and "cannot load fix script" in out,
            )
        script.write_text(good)

        # The disk fills up on the second file.
        real = P.write_atomic

        def full(dst: Path, payload: bytes) -> None:
            if dst.name == "B.DAT":
                raise OSError("No space left on device")
            real(dst, payload)

        P.write_atomic = full
        try:
            rc, out = _quiet([str(install)], root)
        finally:
            P.write_atomic = real
        ok(
            "a failed write names --unapply and leaves no staged file",
            rc == 1
            and "run --unapply" in out
            and not list(install.rglob(f"*{P.STAGED_SUFFIX}")),
        )
        rc, _ = _quiet([str(install), "--unapply"], root)
        ok("which restores the originals", rc == 0 and _tree(install) == pristine)


def _selftest_releases(ok) -> None:
    """Two releases of one patch on one install (issues #161, #172)."""
    with tempfile.TemporaryDirectory(prefix="darkfix-releases-") as td:
        tmp = Path(td)
        old, install, pristine = _two_file_patch(tmp, "release")
        first, second = "fix.selftest.release.0", "fix.selftest.release.1"
        (tmp / "ref.toml").write_text(
            "[files]\n"
            + "".join(f'"{r}" = "{P.sha256_bytes(d)}"\n' for r, d in pristine.items())
        )

        def add_reference(root: Path) -> None:
            manifest = root / "manifest.toml"
            text = manifest.read_text()
            manifest.write_text(
                text.replace(
                    "[target]\n", '[target]\nreference_manifest = "ref.toml"\n'
                )
            )

        # The new release: other bytes for A.DAT, its name spelled in
        # another case, and no fix for B.DAT.
        (tmp / "two").mkdir()
        one = P.Edit(offset=4, expect=pristine["A.DAT"][4:6], replace=b"\x77\x88")
        new = _make_multi_patch(
            tmp / "two",
            "release",
            [("a.dat", P.sha256_bytes(pristine["A.DAT"]), [one])],
        )
        (new / "VERSION").write_text("0.0.2\n")
        (tmp / "two" / "ref.toml").write_text((tmp / "ref.toml").read_text())
        for root in (old, new):
            add_reference(root)

        rc, out = _quiet([str(install), "--status"], old)
        ok("status of a clean install marks nothing", ", applied" not in out)
        rc, out = _quiet([str(install) + "-typo", "--status"], old)
        ok("status of a missing folder refuses", rc == 1 and "not a directory" in out)

        rc, _ = _quiet([str(install), "--check-all"], old)
        ok("--check-all passes on the originals", rc == 0)
        rc, out = _quiet([str(install), "--status"], old)
        ok(
            "status marks what is applied and names the release",
            f"[enabled, applied ] {first}" in out and "(release 0.0.1)" in out,
        )
        rc, _ = _quiet([str(install), "--check-all"], old)
        ok("--check-all passes on a patched install", rc == 0)

        rc, out = _quiet([str(install), "--verify"], new)
        ok(
            "another release verifies by hash",
            rc == 0 and "checking by hash only" in out,
        )
        patched = (install / "A.DAT").read_bytes()
        (install / "A.DAT").write_bytes(pristine["A.DAT"])
        rc, _ = _quiet([str(install), "--verify"], new)
        ok("and still catches a changed file", rc == 1)
        (install / "A.DAT").write_bytes(patched)

        staged = P.staged_path(install / "A.DAT")
        staged.write_bytes(b"half")
        rc, out = _quiet([str(install), "--reapply", "--check-all"], new)
        ok(
            "--reapply --check-all replaces a patched install, whatever the"
            " case of the name",
            rc == 0
            and (install / "A.DAT").read_bytes()
            == P.apply_edits(pristine["A.DAT"], [one]),
        )
        ok("a fix the new release dropped is named", f"removed {second}" in out)
        ok("a leftover staged file is gone", not staged.exists())
        rc, _ = _quiet([str(install), "--unapply"], new)
        ok("and it reverts", rc == 0 and _tree(install) == pristine)

        # Two spellings of one file in one release are one file.
        want = P.sha256_bytes(pristine["A.DAT"])
        other = P.Edit(offset=8, expect=pristine["A.DAT"][8:9], replace=b"\x01")
        both = _make_multi_patch(
            tmp, "spelling", [("A.DAT", want, [one]), ("a.dat", want, [other])]
        )
        rc, _ = _quiet([str(install)], both)
        ok(
            "two spellings of one file compose",
            rc == 0
            and (install / "A.DAT").read_bytes()
            == P.apply_edits(pristine["A.DAT"], [one, other]),
        )
        rc, _ = _quiet([str(install), "--verify"], both)
        ok("and verify", rc == 0)


def _segmented_gff(chunks: list[tuple[int, bytes]]) -> bytes:
    """A GFF whose GPL chunks are listed in a GFFI table, one run each."""
    body, records = bytearray(), []
    for _, chunk in chunks:
        records.append((28 + len(body), len(chunk)))
        body += chunk
    table_at = 28 + len(body)
    table = struct.pack("<I", len(records))
    table += b"".join(struct.pack("<II", *record) for record in records)
    body += table
    types = struct.pack("<H", 2)
    types += b"GPL " + struct.pack("<IiiI", 0x80000000 | len(chunks), 0, 0, len(chunks))
    types += b"".join(struct.pack("<ii", cid, 1) for cid, _ in chunks)
    types += b"GFFI" + struct.pack("<IiII", 1, 1, table_at, len(table))
    toc = struct.pack("<II", 8, 8 + len(types)) + types + struct.pack("<H", 0)
    head = struct.pack("<6I", 0x00030000, 28, 28 + len(body), len(toc), 0, 1)
    return b"GFFI" + head + bytes(body) + toc


def _selftest_gff_chunks(ok) -> None:
    """Chunk replacement in both kinds of chunk list."""
    one, two = _synth_bytes(40), _synth_bytes(24)
    for label, data in [
        ("indexed", _minimal_gff([("GPL", 7, one), ("GPL", 300, two)])),
        ("segmented", _segmented_gff([(7, one), (300, two)])),
    ]:

        def read(gff: bytes, cid: int) -> bytes:
            return P.read_gff_chunk(gff, "GPL", cid, name=label)

        short, grown = one[:-1], one + b"\x55" * 9
        out = P.replace_gff_chunk(data, "GPL", 7, short, name=label)
        ok(
            f"{label} chunk: a shorter one is written in place",
            read(out, 7) == short and read(out, 300) == two and len(out) == len(data),
        )
        out = P.replace_gff_chunk(data, "GPL", 7, grown, name=label)
        ok(
            f"{label} chunk: a longer one is appended",
            read(out, 7) == grown and read(out, 300) == two and out.endswith(grown),
        )


def _selftest_repair_failures(ok) -> None:
    """REPAIRS refuse cleanly on a GFF they cannot read (issue #71)."""
    good = _minimal_gff([("GPL", 1, _synth_bytes(64))])
    toc = struct.unpack_from("<I", good, 12)[0]
    for label, bad in [
        ("an empty file", b""),
        ("a file that is no GFF", b"MZ" + good[2:]),
        ("a cut-off GFF", good[:-9]),
        ("a chunk outside the file", good[: toc + 22] + b"\xff" * 4 + good[toc + 26 :]),
        ("a missing chunk", _minimal_gff([("GPL", 2, b"abc")])),
    ]:
        try:
            P.read_gff_chunk(bad, "GPL", 1, name="T.GFF")
            ok(f"{label} refuses", False)
        except P.PatchError as e:
            ok(f"{label} refuses, naming the file", "T.GFF" in str(e))

    base = {"kind": "GPL", "chunk_id": 1, "offset": 0, "expect": "102030"}
    for label, bad in [
        ("negative relocate index", {"replace": "99999999", "relocate": [-2]}),
        ("relocate index past the end", {"replace": "99999999", "relocate": [3]}),
        ("shorter replace", {"replace": "9999"}),
        ("detour over fewer than 3 bytes", {"expect": "10", "replace": "9999"}),
        ("relocate given as text", {"replace": "9" * 32, "relocate": "14"}),
        ("relocate holding a bool", {"replace": "9" * 32, "relocate": [True]}),
    ]:
        try:
            P.GplRepair.from_dict({**base, **bad})
            ok(f"{label} refused before any chunk is read", False)
        except P.PatchError:
            ok(f"{label} refused before any chunk is read", True)
    try:
        repair = P.GplRepair("GPL", 1, 0, b"\x10\x20\x30", b"\x99" * 4, (-2,))
        P.compute_patched_chunk(b"\x10\x20\x30\x40", [repair])
        ok("negative relocate refused by the chunk math too", False)
    except P.PatchError:
        ok("negative relocate refused by the chunk math too", True)

    with tempfile.TemporaryDirectory(prefix="darkfix-badgff-") as td:
        tmp = Path(td)
        chunk = _synth_bytes(64)
        # The right hash, but the chunk list is cut off.
        data = _minimal_gff([("GPL", 1, chunk)])[:-9]
        want = P.sha256_bytes(data)
        one = P.GplRepair("GPL", 1, 0, chunk[:3], b"\xaa\xbb\xcc")
        two = P.GplRepair("GPL", 1, 2, chunk[2:5], b"\x01\x02\x03")
        install = tmp / "inst"
        install.mkdir()
        (install / "T.GFF").write_bytes(data)
        clean = _tree(install)

        root = _make_multi_patch(tmp, "badgff", [("T.GFF", want, [], [one])])
        rc, _ = _quiet([str(install)], root)
        ok(
            "a failed repair leaves nothing in the game folder",
            rc == 1 and _tree(install) == clean,
        )

        both = _make_multi_patch(
            tmp, "clash", [("T.GFF", want, [], [one]), ("T.GFF", want, [], [two])]
        )
        rc, out = _quiet([str(install)], both)
        ok("overlapping repairs refuse by name", rc == 1 and "overlaps" in out)

        # An applied install whose repair sites cannot be read.
        P.backup_file(install, "T.GFF")
        files = [{"path": "T.GFF", "original_sha256": want, "patched_sha256": want}]
        fixes = [{"id": "fix.selftest.badgff.0", "files": files}]
        P.write_journal(install, {"tool": "badgff", "version": "0.0.1", "fixes": fixes})
        rc, out = _quiet([str(install), "--verify"], root)
        ok(
            "verify reports an unreadable backup",
            rc == 1 and "FAIL: darkfix-backup/T.GFF: not a readable GFF" in out,
        )
        (install / "T.GFF").unlink()
        rc, out = _quiet([str(install), "--verify"], root)
        ok(
            "verify reports a missing repaired file",
            rc == 1 and "T.GFF is missing" in out,
        )


def selftest() -> int:
    """Exercise the full apply/verify/unapply cycle in temp dirs.

    Synthetic-file cycle plus refusal paths, the roadmap's no-op
    proof (an empty-EDITS fix applied to a copy of the real DSUN.EXE
    round-trips byte-identically), and a real-install cycle for the
    shipped fixes against install copies. Never touches the
    canonical install or the repo patch tree.
    """
    failures = 0

    def ok(label: str, cond: bool) -> None:
        nonlocal failures
        print(f"  {'PASS' if cond else 'FAIL'}: {label}")
        if not cond:
            failures += 1

    print("darkfix applier selftest")
    with tempfile.TemporaryDirectory(prefix="darkfix-selftest-") as td:
        tmp = Path(td)
        install = tmp / "install"
        install.mkdir()
        data = _synth_bytes(4096)
        target = install / "TEST.DAT"
        target.write_bytes(data)
        want_hash = P.sha256_bytes(data)
        edit = P.Edit(offset=0x10, expect=data[0x10:0x12], replace=b"\xaa\xbb")
        patched_expect = P.apply_edits(data, [edit])
        root, _fid = _make_patch(tmp, "editfix", "TEST.DAT", want_hash, [edit])

        rc = run([str(install)], patch_root=root)
        ok("apply succeeds", rc == 0)
        ok("target patched as expected", target.read_bytes() == patched_expect)
        journal = P.read_journal(install)
        ok(
            "journal records original hash",
            journal is not None
            and journal["fixes"][0]["files"][0]["original_sha256"] == want_hash,
        )
        backup = P.backup_root(install) / "TEST.DAT"
        ok(
            "backup holds the pristine copy",
            backup.is_file() and P.sha256_file(backup) == want_hash,
        )

        rc = run([str(install)], patch_root=root)
        ok(
            "re-apply reports already-applied, changes nothing",
            rc == 0 and target.read_bytes() == patched_expect,
        )
        rc = run([str(install), "--verify"], patch_root=root)
        ok("verify passes on the patched install", rc == 0)

        # Same fix ids, newer release: the bytes may differ, so this
        # must refuse and name both versions instead of claiming the
        # new version is applied.
        (root / "VERSION").write_text("0.0.2\n")
        err_out = io.StringIO()
        with contextlib.redirect_stderr(err_out):
            rc = run([str(install)], patch_root=root)
        ok(
            "a newer version over an old journal refuses, naming both",
            rc == 1
            and "0.0.1" in err_out.getvalue()
            and "0.0.2" in err_out.getvalue()
            and "--unapply" in err_out.getvalue(),
        )
        (root / "VERSION").write_text("0.0.1\n")

        rc = run([str(install), "--unapply"], patch_root=root)
        ok("unapply succeeds", rc == 0)
        ok("target restored byte-identically", target.read_bytes() == data)
        ok("journal removed", P.read_journal(install) is None)
        ok("backup consumed", not backup.exists())

        # spec 5 composition: two enabled fixes on ONE target with
        # disjoint ranges compose into a single correct write; the
        # journal carries the merged patched hash so --verify and
        # --unapply see one consistent file.
        data2 = _synth_bytes(128)
        t2 = install / "COMPOSE.DAT"
        t2.write_bytes(data2)
        h2 = P.sha256_bytes(data2)
        e_a = P.Edit(offset=0x10, expect=data2[0x10:0x12], replace=b"\xaa\xbb")
        e_b = P.Edit(offset=0x30, expect=data2[0x30:0x32], replace=b"\xcc\xdd")
        merged_expect = P.apply_edits(data2, [e_a, e_b])
        root2 = _make_multi_patch(
            tmp,
            "composefix",
            [
                ("COMPOSE.DAT", h2, [e_a]),
                ("COMPOSE.DAT", h2, [e_b]),
            ],
        )
        rc = run([str(install)], patch_root=root2)
        ok("disjoint same-file fixes apply", rc == 0)
        ok(
            "composed file matches both fixes merged",
            t2.read_bytes() == merged_expect,
        )
        rc = run([str(install), "--verify"], patch_root=root2)
        ok("verify passes on the composed install", rc == 0)
        rc = run([str(install), "--unapply"], patch_root=root2)
        ok("composed install unapplies", rc == 0)
        ok(
            "composed target restored byte-identically",
            t2.read_bytes() == data2,
        )

        # Overlapping ranges still refuse at check time, before any
        # write, with the offending offsets named.
        e_c = P.Edit(offset=0x11, expect=data2[0x11:0x13], replace=b"\xee\xff")
        root3 = _make_multi_patch(
            tmp,
            "overlapfix",
            [
                ("COMPOSE.DAT", h2, [e_a]),
                ("COMPOSE.DAT", h2, [e_c]),
            ],
        )
        rc = run([str(install)], patch_root=root3)
        ok("overlapping same-file fixes refuse", rc == 1)

        tampered = bytearray(data)
        tampered[0x20] ^= 0xFF
        tampered = bytes(tampered)
        target.write_bytes(tampered)
        rc = run([str(install)], patch_root=root)
        ok("apply refuses a tampered target", rc == 1)
        ok("tampered target left untouched", target.read_bytes() == tampered)

        bad_root, _ = _make_patch(
            tmp,
            "badsite",
            "TEST.DAT",
            P.sha256_bytes(tampered),
            [P.Edit(offset=0x4000, expect=b"\x00\x00", replace=b"\xff\xff")],
        )
        rc = run([str(install)], patch_root=bad_root)
        ok("apply refuses a wrong fingerprint", rc == 1)
        ok("wrong-fingerprint site left untouched", target.read_bytes() == tampered)

        # Interrupted-write recovery: a crash between the first file
        # write and the completed journal leaves a patched file, a
        # pristine backup, and a pending journal. Stage exactly that
        # by hand, then prove the refusal and the --unapply recovery.
        inst2 = tmp / "inst2"
        inst2.mkdir()
        data2 = _synth_bytes(2048)
        t2 = inst2 / "TEST.DAT"
        t2.write_bytes(data2)
        h2 = P.sha256_bytes(data2)
        e2 = P.Edit(offset=0x8, expect=data2[0x8:0xA], replace=b"\x11\x22")
        p2 = P.apply_edits(data2, [e2])
        root2, _ = _make_patch(tmp, "interrupted", "TEST.DAT", h2, [e2])
        P.backup_file(inst2, "TEST.DAT")
        t2.write_bytes(p2)
        P.write_journal(
            inst2,
            {
                "tool": "interrupted",
                "version": "0.0.1",
                "applied_at": P.utc_now_iso(),
                "status": "pending",
                "fixes": [
                    {
                        "id": "fix.selftest.interrupted.0",
                        "files": [
                            {
                                "path": "TEST.DAT",
                                "original_sha256": h2,
                                "patched_sha256": P.sha256_bytes(p2),
                            }
                        ],
                    }
                ],
            },
        )
        status_out = io.StringIO()
        with contextlib.redirect_stdout(status_out):
            run([str(inst2), "--status"], patch_root=root2)
        ok(
            "--status reports the interrupted state, not applied",
            "INTERRUPTED" in status_out.getvalue()
            and "state:    applied" not in status_out.getvalue(),
        )
        rc = run([str(inst2)], patch_root=root2)
        ok("apply refuses while a pending journal is present", rc == 1)
        ok(
            "pending-journal install left untouched by the refusal",
            t2.read_bytes() == p2,
        )
        out, err_out = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err_out):
            rc = run([str(inst2), "--verify"], patch_root=root2)
        ok(
            "verify refuses a pending journal even when the bytes match",
            rc == 1
            and "VERIFY OK" not in out.getvalue()
            and "--unapply" in err_out.getvalue(),
        )
        rc = run([str(inst2), "--unapply"], patch_root=root2)
        ok("unapply recovers a pending-journal install", rc == 0)
        ok("recovered install is byte-identical", t2.read_bytes() == data2)
        ok("pending journal consumed", P.read_journal(inst2) is None)
        status_out = io.StringIO()
        with contextlib.redirect_stdout(status_out):
            run([str(inst2), "--status"], patch_root=root2)
        ok(
            "--status reports not applied after recovery",
            "not applied" in status_out.getvalue(),
        )
        ok(
            "recovery consumed the backup",
            not (P.backup_root(inst2) / "TEST.DAT").exists(),
        )

        # Partial state: two fixes on two targets, only the first
        # written before the crash. --unapply restores the written
        # file, leaves the never-reached file alone, and clears the
        # stray staged tmp from the interrupted rename.
        inst3 = tmp / "inst3"
        inst3.mkdir()
        data_a = _synth_bytes(1024)
        data_b = _synth_bytes(1024)
        t_a = inst3 / "A.DAT"
        t_b = inst3 / "B.DAT"
        t_a.write_bytes(data_a)
        t_b.write_bytes(data_b)
        h_a = P.sha256_bytes(data_a)
        h_b = P.sha256_bytes(data_b)
        e_a = P.Edit(offset=0x4, expect=data_a[0x4:0x6], replace=b"\x55\x66")
        e_b = P.Edit(offset=0x10, expect=data_b[0x10:0x12], replace=b"\x33\x44")
        p_a = P.apply_edits(data_a, [e_a])
        p_b = P.apply_edits(data_b, [e_b])
        root3 = _make_multi_patch(
            tmp, "partial", [("A.DAT", h_a, [e_a]), ("B.DAT", h_b, [e_b])]
        )
        P.backup_file(inst3, "A.DAT")
        t_a.write_bytes(p_a)
        (inst3 / "B.DAT.darkfix-tmp").write_bytes(p_b)
        P.write_journal(
            inst3,
            {
                "tool": "partial",
                "version": "0.0.1",
                "applied_at": P.utc_now_iso(),
                "status": "pending",
                "fixes": [
                    {
                        "id": "fix.selftest.partial.0",
                        "files": [
                            {
                                "path": "A.DAT",
                                "original_sha256": h_a,
                                "patched_sha256": P.sha256_bytes(p_a),
                            }
                        ],
                    },
                    {
                        "id": "fix.selftest.partial.1",
                        "files": [
                            {
                                "path": "B.DAT",
                                "original_sha256": h_b,
                                "patched_sha256": P.sha256_bytes(p_b),
                            }
                        ],
                    },
                ],
            },
        )
        rc = run([str(inst3)], patch_root=root3)
        ok("apply refuses the partial interrupted state", rc == 1)
        rc = run([str(inst3), "--unapply"], patch_root=root3)
        ok("unapply recovers the partial interrupted state", rc == 0)
        ok("written file restored", t_a.read_bytes() == data_a)
        ok("unreached file untouched", t_b.read_bytes() == data_b)
        ok("stray staged tmp removed", not (inst3 / "B.DAT.darkfix-tmp").exists())
        ok("partial journal removed", P.read_journal(inst3) is None)
        ok(
            "partial A backup consumed",
            not (P.backup_root(inst3) / "A.DAT").exists(),
        )

        # Two enabled fixes sharing one target refuse at check time
        # when their ranges OVERLAP (disjoint same-file fixes compose
        # since the 2026-10-07 spec 5 amendment; the compose block
        # covers that side). Before anything is written or journaled.
        inst4 = tmp / "inst4"
        inst4.mkdir()
        data4 = _synth_bytes(2048)
        t4 = inst4 / "TEST.DAT"
        t4.write_bytes(data4)
        h4 = P.sha256_bytes(data4)
        e4a = P.Edit(offset=0x8, expect=data4[0x8:0xA], replace=b"\x11\x22")
        e4b = P.Edit(offset=0x9, expect=data4[0x9:0xB], replace=b"\x33\x44")
        root4 = _make_multi_patch(
            tmp, "overlap", [("TEST.DAT", h4, [e4a]), ("TEST.DAT", h4, [e4b])]
        )
        rc = run([str(inst4)], patch_root=root4)
        ok("apply refuses overlapping same-file fixes", rc == 1)
        ok("overlap refusal left the target untouched", t4.read_bytes() == data4)
        ok("overlap refusal wrote no journal", P.read_journal(inst4) is None)

        # A negative edit offset is refused instead of wrapping
        # around Python's slice semantics into the wrong bytes.
        try:
            P.Edit.from_dict(
                {"offset": -4, "expect": "aa", "replace": "bb"}, what="guard"
            )
            ok("negative edit offset refused", False)
        except P.PatchError:
            ok("negative edit offset refused", True)

        # Torn journal with no backup directory: the error must name
        # the delete-the-journal remedy (nothing was ever written),
        # not only the restore-from-backup route.
        inst5 = tmp / "inst5"
        inst5.mkdir()
        (inst5 / "TEST.DAT").write_bytes(_synth_bytes(128))
        (inst5 / P.JOURNAL_NAME).write_text("{ torn")
        err_out = io.StringIO()
        with contextlib.redirect_stderr(err_out):
            rc = run([str(inst5)], patch_root=root)
        ok("torn journal blocks apply", rc == 1)
        ok(
            "torn-journal error names the no-backup remedy",
            f"delete {P.JOURNAL_NAME}" in err_out.getvalue(),
        )

        # An all-disabled manifest is refused instead of "applied"
        # into an empty journal that --unapply could never consume.
        root6 = _make_multi_patch(tmp, "alldisabled", [("TEST.DAT", h4, [e4a])])
        m6 = root6 / "manifest.toml"
        m6.write_text(m6.read_text().replace("enabled = true", "enabled = false"))
        inst6 = tmp / "inst6"
        inst6.mkdir()
        t6 = inst6 / "TEST.DAT"
        t6.write_bytes(data4)
        err_out = io.StringIO()
        with contextlib.redirect_stderr(err_out):
            rc = run([str(inst6)], patch_root=root6)
        ok("all-disabled manifest refused", rc == 1)
        ok("all-disabled refusal wrote no journal", P.read_journal(inst6) is None)
        ok("all-disabled refusal left the target untouched", t6.read_bytes() == data4)

    _selftest_recovery(ok)
    _selftest_selection(ok)
    _selftest_reapply(ok)
    _selftest_declarations(ok)
    _selftest_filename_case(ok)
    _selftest_containment(ok)
    _selftest_damage(ok)
    _selftest_releases(ok)
    _selftest_gff_chunks(ok)
    _selftest_repair_failures(ok)

    # Detour repairs (docs/reference/detour-repairs.md): the pure chunk math
    # first, then end-to-end on a synthetic GFF. Mechanism and gate review are the yuan-ti adoption
    # (docs/reports/gate-review-yuan-ti-2026-11-13.md).
    code = bytes(range(256))
    r_inplace = P.GplRepair(
        kind="GPL",
        chunk_id=1,
        offset=0x10,
        expect=code[0x10:0x13],
        replace=b"\xaa\xbb\xcc",
    )
    r_detour = P.GplRepair(
        kind="GPL",
        chunk_id=1,
        offset=0x40,
        expect=code[0x40:0x44],
        # 7-byte replace whose detour-relative label word sits at
        # bytes 2..3: 0x0010 = 16 bytes into the detour.
        replace=b"\x18\x00\x00\x10\x40\x99\x67",
        relocate=(2,),
    )
    got = P.compute_patched_chunk(code, [r_inplace, r_detour])
    detour_at = len(code) + 1  # after the EXIT_GPL sentinel
    # Expected bytes constructed by hand (never via the code under
    # test): JUMP opcode 0x12, 15-bit big-endian target; the label
    # rebases to detour_at + 16 = 273 = 0x0111.
    tail = (
        b"\x00"
        + b"\x18\x00"
        + struct.pack(">H", detour_at + 16)
        + b"\x40\x99\x67"
        + b"\x12\x00\x44"
    )
    want = bytearray(code)
    want[0x10:0x13] = b"\xaa\xbb\xcc"
    want[0x40:0x44] = b"\x12" + struct.pack(">H", detour_at) + b"\x00"
    want = bytes(want) + tail
    ok("detour: same-length edit in place", got[0x10:0x13] == b"\xaa\xbb\xcc")
    ok(
        "detour: site is JUMP to the detour + EXIT fill",
        got[0x40:0x44] == b"\x12" + struct.pack(">H", detour_at) + b"\x00",
    )
    ok(
        "detour: whole chunk byte-exact (relocated label, JUMP back)",
        got == want,
    )
    ok(
        "detour: label rebased to absolute chunk address",
        got[detour_at + 2 : detour_at + 4] == struct.pack(">H", detour_at + 16),
    )
    try:
        P.compute_patched_chunk(
            code,
            [P.GplRepair("GPL", 1, 0x10, code[0x10:0x13], b"\xaa\xbb")],
        )
        ok("detour: shorter replace refused", False)
    except P.PatchError:
        ok("detour: shorter replace refused", True)
    try:
        P.compute_patched_chunk(
            code,
            [P.GplRepair("GPL", 1, 0x50, code[0x50:0x52], b"\x01\x02\x03")],
        )
        ok("detour: expect shorter than a JUMP refused", False)
    except P.PatchError:
        ok("detour: expect shorter than a JUMP refused", True)
    try:
        P.compute_patched_chunk(
            code,
            [
                P.GplRepair("GPL", 1, 0x10, code[0x10:0x13], b"\xaa\xbb\xcc"),
                P.GplRepair("GPL", 1, 0x11, code[0x11:0x14], b"\x01\x02\x03"),
            ],
        )
        ok("detour: overlapping sites refused", False)
    except P.PatchError:
        ok("detour: overlapping sites refused", True)
    big = bytes(0x7FFF)
    try:
        P.compute_patched_chunk(
            big,
            [
                P.GplRepair(
                    "GPL",
                    1,
                    0x10,
                    big[0x10:0x15],
                    big[0x10:0x15] + b"\x18\x00\x50\x00\x99\x67\x00\x00",
                    relocate=(4,),
                )
            ],
        )
        ok("detour: chunk past 15-bit JUMP range refused", False)
    except P.PatchError:
        ok("detour: chunk past 15-bit JUMP range refused", True)
    out = P.compute_patched_chunk(big, [P.GplRepair("GPL", 1, 0, b"\0", b"\1")])
    ok("a full-size chunk takes an in-place repair", out == b"\1" + big[1:])

    with tempfile.TemporaryDirectory(prefix="darkfix-detour-") as td2:
        tmp2 = Path(td2)
        chunk1 = bytes(((i * 11 + 3) & 0xFF) for i in range(64))
        chunk2 = bytes(((i * 5 + 9) & 0xFF) for i in range(32))
        gff = _minimal_gff([("GPL", 1, chunk1), ("GPL", 2, chunk2)])
        want1 = P.compute_patched_chunk(
            chunk1,
            [
                P.GplRepair(
                    kind="GPL",
                    chunk_id=1,
                    offset=0x10,
                    expect=chunk1[0x10:0x13],
                    replace=b"\xaa\xbb\xcc",
                )
            ],
        )
        repairs2 = [
            P.GplRepair(
                kind="GPL",
                chunk_id=2,
                offset=0x8,
                expect=chunk2[0x8:0xC],
                # Label word at bytes 2..3 = 0x0014 = 20 bytes
                # into the detour.
                replace=b"\x18\x00\x00\x14\x99\x18\xcd\x01\x67",
                relocate=(2,),
            )
        ]
        # Hand-built expectation (never via the code under test):
        # detour starts at 32 + 1 = 33; the label rebases to
        # 20 + 33 = 53; the site becomes JUMP 33 + one EXIT fill.
        detour2_at = len(chunk2) + 1
        body2 = (
            b"\x18\x00"
            + struct.pack(">H", 20 + detour2_at)
            + b"\x99\x18\xcd\x01\x67"
            + b"\x12\x00\x0c"
        )
        want2 = (
            chunk2[:0x8]
            + b"\x12"
            + struct.pack(">H", detour2_at)
            + b"\x00"
            + chunk2[0xC:]
            + b"\x00"
            + body2
        )
        out = P.repair_gff_bytes(gff, repairs2, name="T")
        got1 = P.read_gff_chunk(out, "GPL", 1, name="T")
        got2 = P.read_gff_chunk(out, "GPL", 2, name="T")
        ok("detour end-to-end: untouched chunk byte-identical", got1 == chunk1)
        ok("detour end-to-end: patched chunk matches compute", got2 == want2)
        ok(
            "detour end-to-end: site JUMP + EXIT fill as computed",
            got2[0x8:0xC] == b"\x12" + struct.pack(">H", len(chunk2) + 1) + b"\x00",
        )
        # Two chunks repaired in one call exercises the
        # sequential replacements.
        out2 = P.repair_gff_bytes(
            gff,
            [
                P.GplRepair(
                    kind="GPL",
                    chunk_id=1,
                    offset=0x10,
                    expect=chunk1[0x10:0x13],
                    replace=b"\xaa\xbb\xcc",
                ),
                *repairs2,
            ],
            name="T",
        )
        ok(
            "detour end-to-end: two chunks patched in one call",
            P.read_gff_chunk(out2, "GPL", 1, name="T") == want1
            and P.read_gff_chunk(out2, "GPL", 2, name="T") == want2,
        )

        # The mixed path: an absolute-offset EDITS fix and a
        # REPAIRS fix share one GFF target (the beta scenario).
        # EDITS compose in file space first; the repaired chunks
        # are extracted from the composed bytes, so both land.
        gff3 = _minimal_gff([("GPL", 1, chunk1), ("GPL", 2, chunk2)])
        gff3_file = tmp2 / "MIXED.GFF"
        gff3_file.write_bytes(gff3)
        chunk2_file_off = 28 + len(chunk1)
        abs_edit = P.Edit(
            offset=chunk2_file_off + 0x14,
            expect=chunk2[0x14:0x16],
            replace=b"\x77\x88",
        )
        mixed_repairs = [
            P.GplRepair(
                kind="GPL",
                chunk_id=1,
                offset=0x10,
                expect=chunk1[0x10:0x13],
                replace=b"\xaa\xbb\xcc",
            ),
            P.GplRepair(
                kind="GPL",
                chunk_id=2,
                offset=0x8,
                expect=chunk2[0x8:0xC],
                replace=b"\x18\x00\x00\x14\x99\x18\xcd\x01\x67",
                relocate=(2,),
            ),
        ]
        root_m = _make_multi_patch(
            tmp2,
            "mixedfix",
            [
                ("MIXED.GFF", P.sha256_bytes(gff3), [abs_edit]),
                ("MIXED.GFF", P.sha256_bytes(gff3), [], mixed_repairs),
            ],
        )
        inst_m = tmp2 / "inst-mixed"
        inst_m.mkdir()
        (inst_m / "MIXED.GFF").write_bytes(gff3)
        rc = run([str(inst_m)], patch_root=root_m)
        ok("detour mixed path: apply succeeds", rc == 0)
        target_m = inst_m / "MIXED.GFF"
        got_c1 = P.read_gff_chunk(target_m.read_bytes(), "GPL", 1, name="T")
        got_c2 = P.read_gff_chunk(target_m.read_bytes(), "GPL", 2, name="T")
        want_c1 = P.compute_patched_chunk(chunk1, [mixed_repairs[0]])
        want_c2 = bytearray(chunk2)
        want_c2[0x14:0x16] = b"\x77\x88"
        want_c2 = bytes(want_c2)
        detour2_at = len(chunk2) + 1
        body2 = (
            b"\x18\x00"
            + struct.pack(">H", 20 + detour2_at)
            + b"\x99\x18\xcd\x01\x67"
            + b"\x12\x00\x0c"
        )
        want_c2 = (
            want_c2[:0x8]
            + b"\x12"
            + struct.pack(">H", detour2_at)
            + b"\x00"
            + want_c2[0xC:]
            + b"\x00"
            + body2
        )
        ok("detour mixed path: in-place chunk patched", got_c1 == want_c1)
        ok(
            "detour mixed path: chunk carries both the edit and the detour",
            got_c2 == want_c2,
        )
        rc = run([str(inst_m), "--verify"], patch_root=root_m)
        ok("detour mixed path: verify passes", rc == 0)
        rc = run([str(inst_m), "--unapply"], patch_root=root_m)
        ok("detour mixed path: unapply restores", rc == 0)
        ok(
            "detour mixed path: file byte-identical after unapply",
            (inst_m / "MIXED.GFF").read_bytes() == gff3,
        )

    # The release gate, on this patch's own fixes: a broken one fails
    # here and in CI, not first when its zip is built.
    try:
        shipped = check_package(DEFAULT_PATCH_ROOT)
        ok(f"all {len(shipped)} shipped fixes load, disabled ones too", True)
    except P.PatchError as e:
        ok(f"all shipped fixes load ({e})", False)

    own = P.load_manifest(DEFAULT_PATCH_ROOT / "manifest.toml")
    game = own["meta"]["game"]
    games = os.environ.get("DARKFIX_GAMES_DIR") or DEFAULT_PATCH_ROOT.parent / ".games"
    gamedir = Path(games) / game
    exe = gamedir / "DSUN.EXE"
    if exe.is_file():
        with tempfile.TemporaryDirectory(prefix="darkfix-noop-") as td:
            tmp = Path(td)
            install = tmp / game
            install.mkdir()
            shutil.copy2(exe, install / "DSUN.EXE")
            original = P.sha256_file(install / "DSUN.EXE")
            root, _ = _make_patch(tmp, "noop", "DSUN.EXE", original, [])
            rc = run([str(install)], patch_root=root)
            ok(
                "no-op fix applies to real DSUN.EXE copy byte-identically",
                rc == 0 and P.sha256_file(install / "DSUN.EXE") == original,
            )
            rc = run([str(install), "--verify"], patch_root=root)
            ok("no-op verify passes", rc == 0)
            rc = run([str(install), "--unapply"], patch_root=root)
            ok(
                "no-op unapply restores byte-identically",
                rc == 0 and P.sha256_file(install / "DSUN.EXE") == original,
            )
    else:
        print(f"  SKIP: {exe} not present; real-binary no-op cycle not run")

    # Real-install cycle for the shipped fixes: apply the actual
    # repo patch tree (its default enabled set) to a temp install
    # holding copies of every [target.files] entry, then verify and
    # unapply byte-identically. SHIPPED_GPLDATA_SHA256 pins the
    # result, so any accidental change to a shipped edit fails here.
    real_files = set(own["target"]["files"])
    if all((gamedir / f).is_file() for f in real_files):
        with tempfile.TemporaryDirectory(prefix="darkfix-real-") as td:
            tmp = Path(td)
            install = tmp / game
            install.mkdir()
            for f in real_files:
                shutil.copy2(gamedir / f, install / f)
            rc = run([str(install)], patch_root=DEFAULT_PATCH_ROOT)
            ok("real patch tree applies to install copies", rc == 0)
            patched = P.sha256_file(install / "GPLDATA.GFF")
            ok(
                "patched GPLDATA.GFF matches the recorded hash",
                patched == SHIPPED_GPLDATA_SHA256[game],
            )
            rc = run([str(install), "--verify"], patch_root=DEFAULT_PATCH_ROOT)
            ok("verify passes on the real patched install", rc == 0)
            rc = run([str(install), "--unapply"], patch_root=DEFAULT_PATCH_ROOT)
            ok("real patch tree unapplies", rc == 0)
            ok(
                "real install restored byte-identically",
                all(
                    P.sha256_file(install / f) == P.sha256_file(gamedir / f)
                    for f in real_files
                ),
            )
    else:
        print(f"  SKIP: {gamedir} install files not present; shipped-fix cycle not run")

    print()
    if failures:
        print(f"SELFTEST FAIL ({failures} failure(s))")
        return 1
    print("SELFTEST OK")
    return 0


# ------------------------------------------------------------------- CLI


def run(argv: list[str] | None, patch_root: Path = DEFAULT_PATCH_ROOT) -> int:
    layout = Layout(patch_root=patch_root)
    ap = argparse.ArgumentParser(
        prog="apply.py",
        description="darkfix applier (spec.md §4)",
    )
    g = ap.add_mutually_exclusive_group()
    g.add_argument(
        "--reapply",
        action="store_true",
        help="replace what is applied now, also from another release, with"
        " this release's fixes; changes nothing unless every check passes",
    )
    g.add_argument("--unapply", action="store_true", help="restore the pre-patch state")
    g.add_argument(
        "--verify",
        action="store_true",
        help="check a patched install against its journal",
    )
    g.add_argument("--status", action="store_true", help="show patch and install state")
    g.add_argument(
        "--selftest",
        action="store_true",
        help="run the self-test cycle in temp dirs; installs nothing",
    )
    ap.add_argument(
        "--check-all",
        action="store_true",
        help="also verify the whole install against the canonical hash"
        " manifest (authoring-time; needs the repo checkout)",
    )
    ap.add_argument(
        "--enable",
        action="append",
        default=[],
        metavar="FIX-ID",
        help="apply this fix even if the manifest disables it; repeatable"
        " (--status lists the ids)",
    )
    ap.add_argument(
        "--disable",
        action="append",
        default=[],
        metavar="FIX-ID",
        help="leave this fix out even if the manifest enables it; repeatable",
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="run every check and list what would be patched; write nothing",
    )
    ap.add_argument(
        "install",
        nargs="?",
        help="path to the game install directory",
    )
    args = ap.parse_args(argv)
    try:
        if args.selftest:
            return selftest()
        if not args.install:
            ap.error("an install directory is required")
        if (args.enable or args.disable or args.dry_run or args.check_all) and (
            args.unapply or args.verify or args.status
        ):
            ap.error(
                "--enable, --disable, --dry-run and --check-all only go with applying"
            )
        install = Path(args.install).resolve()
        if args.unapply:
            return cmd_unapply(layout, install)
        if args.verify:
            return cmd_verify(layout, install)
        if args.status:
            return cmd_status(layout, install)
        return cmd_apply(
            layout,
            install,
            check_all=args.check_all,
            enable=args.enable,
            disable=args.disable,
            dry_run=args.dry_run,
            reapply=args.reapply,
        )
    except (P.PatchError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def main() -> int:
    return run(None)


if __name__ == "__main__":
    sys.exit(main())
