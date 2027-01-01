#!/usr/bin/env python3
"""OpenDS opcode-fuzz harness.

The chunk-patchwork pipeline: extract a GPL chunk into a work
directory, edit its disassembly, repack it back into the GFF.
Plus a corpus-level round-trip self-test that verifies every chunk in
a GFF survives extract -> disasm -> reasm -> replace
byte-identical.

`run` boots the game under DOSBox with a swapped chunk; `probe` does
the same with a few instructions from the command line;
`boot-chunks` lists the chunks no other script calls (candidates to
swap). What remains of the Phase 5 vision (DOSBox debugger IPC,
per-tick state capture, the recipe-driven discovery loop) is
deferred, gated on the DOSBox session calendar per the roadmap's
ratified reframe.

Shells out to:

- `gff-cat` (gff-edit's CLI) for GFF I/O.
- `gpl-disasm` for byte -> JSON / text.
- `gpl-asm` for JSON / text -> byte.

Each one is the newer of `target/release` and `target/debug`, or
the one on `$PATH` when the workspace is not built.

Stdlib-only; no third-party Python deps.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()

# Set by `require_built`.
GFF_CAT = GPL_DISASM = GPL_ASM = ""
REPRO_DIR = REPO_ROOT / "tools" / "repro"
REPRO_PY = REPRO_DIR / "repro.py"

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_HARNESS_ERROR = 2


class HarnessError(Exception):
    """Something other than the script under test went wrong (exit 2)."""


def locate_binary(name: str) -> str | None:
    """The newer workspace build, else $PATH."""
    built = [REPO_ROOT / "target" / p / name for p in ("release", "debug")]
    built = [p for p in built if p.is_file()]
    if built:
        return str(max(built, key=lambda p: p.stat().st_mtime))
    return shutil.which(name)


def require_built() -> None:
    """Find the Rust binaries we depend on, or bail."""
    global GFF_CAT, GPL_DISASM, GPL_ASM
    names = ("gff-cat", "gpl-disasm", "gpl-asm")
    found = [locate_binary(n) for n in names]
    missing = [n for n, p in zip(names, found) if p is None]
    if missing:
        raise HarnessError(
            f"{', '.join(missing)} not found in target/release, "
            "target/debug or $PATH. Run `cargo build` from the repo root."
        )
    GFF_CAT, GPL_DISASM, GPL_ASM = (str(p) for p in found)


def is_script_chunk(kind: str) -> bool:
    """Returns True for chunk kinds that hold GPL bytecode.

    `GPL ` and `MAS ` are the two; both have trailing-space
    FOURCCs. gpl-disasm handles them identically.
    """
    return kind in ("GPL ", "MAS ")


@dataclass
class ChunkRef:
    kind: str
    id: int

    def safe_name(self) -> str:
        """Filename-safe rendering of `<kind>-<id>`."""
        clean_kind = self.kind.strip().replace(" ", "_")
        return f"{clean_kind}-{self.id}"


def list_chunks(gff: Path) -> list[ChunkRef]:
    """Run `gff-cat list <gff>` and parse the output.

    Output looks like:
        kind            id      offset      length
        'GFFI'           0     1370114          12
        'GPL '           1     1363280        6834
        'MAS '           2      877556         371

    Kind is wrapped in single quotes and may carry a trailing
    space inside the quotes (4 chars total). Subsequent
    columns are space-separated.
    """
    result = subprocess.run(
        [GFF_CAT, "list", "--", str(gff)],
        capture_output=True,
        text=True,
        check=True,
    )
    out: list[ChunkRef] = []
    for raw in result.stdout.splitlines():
        line = raw.lstrip()
        if not line.startswith("'"):
            continue
        # Find the matching close-quote 5 bytes after the open
        # (4-char FOURCC + the close-quote).
        if len(line) < 6 or line[5] != "'":
            continue
        kind = line[1:5]
        rest = line[6:].strip()
        parts = rest.split()
        if not parts:
            continue
        try:
            chunk_id = int(parts[0], 16) if parts[0].startswith("0x") else int(parts[0])
        except ValueError:
            continue
        out.append(ChunkRef(kind=kind, id=chunk_id))
    return out


def extract_chunk(gff: Path, ref: ChunkRef, out_path: Path) -> None:
    """Extract a single chunk's bytes to `out_path`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            GFF_CAT,
            "extract",
            f"--output={out_path}",
            "--",
            str(gff),
            ref.kind,
            str(ref.id),
        ],
        check=True,
    )


def disasm_to_json(gff: Path, ref: ChunkRef, out_path: Path) -> None:
    """Disassemble a single chunk from a GFF to JSON."""
    subprocess.run(
        [
            GPL_DISASM,
            f"--kind={ref.kind.strip()}",
            f"--id={ref.id}",
            "--json",
            f"--output={out_path}",
            "--",
            str(gff),
        ],
        check=True,
    )


def disasm_to_text(gff: Path, ref: ChunkRef, out_path: Path) -> None:
    """Disassemble a single chunk from a GFF to text listing."""
    subprocess.run(
        [
            GPL_DISASM,
            f"--kind={ref.kind.strip()}",
            f"--id={ref.id}",
            f"--output={out_path}",
            "--",
            str(gff),
        ],
        check=True,
    )


def assemble(source: Path, out_path: Path, *options: str) -> None:
    """Encode a `.json` or `.asm` chunk; gpl-asm goes by the suffix."""
    subprocess.run(
        [GPL_ASM, *options, f"--output={out_path}", "--", str(source)],
        check=True,
    )


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_meta(work_dir: Path) -> dict:
    """The meta.json `extract` wrote, with the fields we rely on checked."""
    path = work_dir / "meta.json"
    if not path.is_file():
        raise HarnessError(f"no meta.json at {path}")
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        raise HarnessError(f"{path}: {e}") from None
    if (
        not isinstance(meta, dict)
        or not isinstance(meta.get("gff"), str)
        or not isinstance(meta.get("kind"), str)
        or type(meta.get("id")) is not int
        or not isinstance(meta.get("sha256", {}), dict)
    ):
        raise HarnessError(f"{path} is not one that `extract` wrote")
    return meta


def edited_source(work_dir: Path, meta: dict) -> Path | None:
    """The file to encode: whichever of chunk.json and chunk.asm was
    edited since `extract` (chunk.json when neither was). Prints the
    reason and returns None when there is no single answer."""
    present = [
        p for p in (work_dir / "chunk.json", work_dir / "chunk.asm") if p.is_file()
    ]
    if not present:
        print(f"opcode-fuzz: no chunk.json or chunk.asm in {work_dir}", file=sys.stderr)
        return None
    # Work directories from before v0.3.2 carry no hashes; those
    # always packed chunk.json.
    hashes = meta.get("sha256")
    if hashes is None:
        return present[0]
    edited = [p for p in present if file_hash(p) != hashes.get(p.name)]
    if len(edited) > 1:
        print(
            f"opcode-fuzz: chunk.json and chunk.asm in {work_dir} were both "
            "edited; delete the one you do not want",
            file=sys.stderr,
        )
        return None
    return (edited or present)[0]


def replace_chunk(gff: Path, ref: ChunkRef, bytes_path: Path, out_gff: Path) -> None:
    subprocess.run(
        [
            GFF_CAT,
            "replace",
            f"--output={out_gff}",
            "--",
            str(gff),
            ref.kind,
            str(ref.id),
            str(bytes_path),
        ],
        check=True,
    )


def cmd_extract(args: argparse.Namespace) -> int:
    """Stage a chunk for editing.

    Output directory layout (created at `--output`):
        original.bin   exact chunk bytes; reference for diff
        chunk.json     gpl-disasm JSON; edit this for surgical changes
        chunk.asm      gpl-disasm text listing; edit for hand-written work
        meta.json      {"gff": "...", "kind": "...", "id": N, "sha256": {...}}

    `pack` and `run` encode whichever of chunk.json and chunk.asm
    changed since; editing both is refused.
    """
    require_built()
    ref = ChunkRef(kind=args.kind, id=args.id)
    work_dir = args.output
    work_dir.mkdir(parents=True, exist_ok=True)
    chunk_bin = work_dir / "original.bin"
    extract_chunk(args.gff, ref, chunk_bin)
    disasm_to_json(args.gff, ref, work_dir / "chunk.json")
    disasm_to_text(args.gff, ref, work_dir / "chunk.asm")
    meta = {
        "gff": str(args.gff.resolve()),
        "kind": ref.kind,
        "id": ref.id,
        "sha256": {
            name: file_hash(work_dir / name) for name in ("chunk.json", "chunk.asm")
        },
    }
    (work_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(
        f"extracted {ref.kind!r}/{ref.id} from {args.gff}\n"
        f"  work-dir: {work_dir}\n"
        f"  edit chunk.json or chunk.asm; then `opcode-fuzz pack {work_dir} -o <new.gff>`"
    )
    return EXIT_OK


def cmd_pack(args: argparse.Namespace) -> int:
    """Rebuild a GFF from an edited work-dir.

    Reads `meta.json` to find the source GFF and the chunk
    coordinate, encodes the edited `chunk.json` or `chunk.asm` via
    gpl-asm, and writes the resulting GFF to `--output`. The
    original chunk's bytes are left in `original.bin` for diff.
    """
    require_built()
    meta = read_meta(args.work_dir)
    ref = ChunkRef(kind=meta["kind"], id=meta["id"])
    source_gff = args.source_gff or Path(meta["gff"])
    if not source_gff.is_file():
        print(
            f"opcode-fuzz: source GFF {source_gff} not found "
            f"(meta.json points at {meta['gff']!r}; pass --source-gff to override)",
            file=sys.stderr,
        )
        return EXIT_HARNESS_ERROR
    chunk_source = edited_source(args.work_dir, meta)
    if chunk_source is None:
        return EXIT_HARNESS_ERROR
    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-pack-") as tmp:
        new_bin = Path(tmp) / "chunk.bin"
        assemble(chunk_source, new_bin)
        replace_chunk(source_gff, ref, new_bin, args.output)
    print(f"packed {chunk_source.name} -> {args.output}")
    return EXIT_OK


def repro_session_dir(target_game: str, session_name: str) -> Path:
    """Mirror of `repro.session_dir`. Keeps opcode-fuzz independent
    of how repro is packaged while honouring the same XDG state
    layout so `--list-sessions` finds these too.
    """
    base = os.environ.get("XDG_STATE_HOME")
    if base:
        root = Path(base) / "opends-repro"
    else:
        root = Path.home() / ".local" / "state" / "opends-repro"
    # The names repro accepts.
    if not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", session_name):
        raise HarnessError(
            f"session {session_name!r} may only use letters, digits, '.', '_'"
            " and '-', and may not start with '.'"
        )
    return root / f"play-{target_game}-{session_name}"


def infer_target_game(gff_path: Path) -> str | None:
    """Best-effort: pull `ds1` / `ds2` out of the GFF path. The
    standard layout is `.games/ds1/GPLDATA.GFF` /
    `.games/ds2/GPLDATA.GFF`, so this is usually unambiguous.
    """
    parts = gff_path.resolve().parts
    for p in parts:
        if p in ("ds1", "ds2"):
            return p
    return None


def synthesise_fixture(
    origin: str,
    target_game: str,
    patched_gff: Path,
    gff_name: str,
    fixture_root: Path,
) -> str:
    """Build a temporary repro bug fixture rooted at
    `fixture_root / opcode-fuzz`. The fixture stages the patched
    GFF as `gff_name` on top of the factory install via the standard
    `[setup].copy_files` path. SOUND.CFG is cribbed from the
    matching `ds[12]-smoke` fixture (the sound_ds-derived file
    that gets MEL through detect).

    Returns the fixture id so the caller can
    pass `--bugs-dir <fixture_root> <fixture_id>` to repro.py.
    """
    smoke_dir = REPRO_DIR / "bugs" / f"{target_game}-smoke"
    sound_cfg_src = smoke_dir / "SOUND.CFG"
    if not sound_cfg_src.is_file():
        raise HarnessError(
            f"no SOUND.CFG at {sound_cfg_src}; "
            f"opcode-fuzz needs the {target_game}-smoke fixture to "
            "crib audio config from."
        )

    fixture_id = "opcode-fuzz"
    fdir = fixture_root / fixture_id
    fdir.mkdir(parents=True, exist_ok=True)

    # Copy the patched GFF + SOUND.CFG into the fixture dir so
    # [setup].copy_files can stage them.
    fixture_gff = fdir / gff_name
    fixture_sound = fdir / "SOUND.CFG"
    shutil.copy2(patched_gff, fixture_gff)
    shutil.copy2(sound_cfg_src, fixture_sound)

    trigger_cmd = (
        "DSUN -W0 -L > d:\\dsun.log"
        if target_game == "ds2"
        else "DSUN.EXE > d:\\dsun.log"
    )
    # Single-quoted TOML literal string: the DOS redirect path
    # carries a backslash that an basic-string would have to
    # escape (v0.3.0 emitted it unescaped and tomllib refused
    # the fixture; found on the first real drive of the loop).
    # A JSON string is a valid TOML basic string.
    quoted = json.dumps(gff_name, ensure_ascii=False)
    bug_toml = f"""# Synthesised by opcode-fuzz from {origin!r}
# This fixture replaces one GFF with a patched version
# carrying the modified chunk; the harness mounts it via the
# standard `[setup].copy_files` path, so the original install
# stays untouched.

id          = "{fixture_id}"
target_game = "{target_game}"
description = "opcode-fuzz synthesised fixture (one patched chunk)"

[setup]
copy_files = [
  {{ src = {quoted}, dst = {quoted} }},
  {{ src = "SOUND.CFG",   dst = "SOUND.CFG" }},
]

[trigger]
commands = [
  '{trigger_cmd}',
]

[expected]
# Generous budget; `--play` ignores it anyway. Used only if the
# user invokes the fixture without --play (regression mode).
timeout_seconds     = 120
min_runtime_seconds = 0
require_files       = []
forbid_files        = []
"""
    (fdir / "bug.toml").write_text(bug_toml, encoding="utf-8")
    return fixture_id


def snapshot_darkrun(path: Path) -> bytes | None:
    """Read DARKRUN.GFF bytes if present, else None."""
    if not path.is_file():
        return None
    return path.read_bytes()


def diff_darkrun(pre: bytes | None, post: bytes | None) -> dict:
    """Byte-level summary of pre/post DARKRUN.GFF. Counts bytes
    that differ + lists the offsets of the first 10 differing
    bytes. For richer structural diff users can shell to
    `save-inspect diff` against the snapshotted files.
    """
    if pre is None and post is None:
        return {"status": "no_pre_no_post"}
    if pre is None:
        return {"status": "no_pre_only_post", "post_bytes": len(post)}
    if post is None:
        return {"status": "no_post_only_pre", "pre_bytes": len(pre)}
    if pre == post:
        return {"status": "identical", "bytes": len(pre)}
    n = max(len(pre), len(post))
    diff_offsets: list[int] = []
    same = 0
    for i in range(n):
        a = pre[i] if i < len(pre) else None
        b = post[i] if i < len(post) else None
        if a == b:
            same += 1
        else:
            if len(diff_offsets) < 10:
                diff_offsets.append(i)
    return {
        "status": "changed",
        "pre_bytes": len(pre),
        "post_bytes": len(post),
        "bytes_same": same,
        "bytes_different": n - same,
        "first_diff_offsets": diff_offsets,
    }


def target_game_of(args: argparse.Namespace, source_gff: Path) -> str:
    game = args.target_game or infer_target_game(source_gff)
    if game not in ("ds1", "ds2"):
        raise HarnessError(
            f"couldn't infer target_game from {source_gff}; pass --target-game ds1|ds2"
        )
    return game


def cmd_run(args: argparse.Namespace) -> int:
    """Pack a work-dir and play the game with it: see `play_patched`."""
    require_built()
    meta = read_meta(args.work_dir)
    chunk_source = edited_source(args.work_dir, meta)
    if chunk_source is None:
        return EXIT_HARNESS_ERROR

    source_gff = Path(meta["gff"])
    if not source_gff.is_file():
        raise HarnessError(f"source GFF {source_gff} not found")
    target_game_of(args, source_gff)
    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-run-") as tmp:
        # gpl-asm validates the chunk.
        new_bin = Path(tmp) / "chunk.bin"
        assemble(chunk_source, new_bin)
        # repro takes only these characters in a session name.
        name = re.sub(r"[^A-Za-z0-9._-]", "_", args.work_dir.resolve().name)
        return play_patched(
            args,
            source_gff,
            ChunkRef(kind=meta["kind"], id=meta["id"]),
            new_bin,
            args.session or f"opcode-fuzz-{name}",
            f"{args.work_dir} ({chunk_source.name})",
        )


def play_patched(
    args: argparse.Namespace,
    source_gff: Path,
    ref: ChunkRef,
    new_bin: Path,
    session_name: str,
    origin: str,
    extra: dict | None = None,
) -> int:
    """Put `new_bin` in a copy of the GFF, stage it as a synthesised
    repro fixture, launch DOSBox via `repro.py --play --session`, snapshot
    DARKRUN.GFF before and after, emit a JSON state diff with `extra` in it.

    The session continuity inherited from repro v0.3.0 means the
    session dir persists between invocations. `--reset-session`
    forces a fresh-from-factory start; without it, each run
    builds on the prior run's state (useful for iterative
    fuzzing of an already-running playthrough).
    """
    if not REPRO_PY.is_file():
        raise HarnessError(f"missing {REPRO_PY}")
    target_game = target_game_of(args, source_gff)

    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-play-") as tmp:
        tmp_root = Path(tmp)
        # 1. Replace in a copy of the source GFF.
        patched = tmp_root / "patched.gff"
        replace_chunk(source_gff, ref, new_bin, patched)
        # 2. Synthesise a repro fixture.
        bugs_root = tmp_root / "bugs"
        bugs_root.mkdir(parents=True, exist_ok=True)
        fixture_id = synthesise_fixture(
            origin, target_game, patched, source_gff.name, bugs_root
        )

        # 3. Pre-snapshot of DARKRUN.GFF: take from the existing
        # session dir if present, else from the factory location.
        # We compute the session path the same way repro v0.3.0
        # does (XDG-aware) so `repro --list-sessions` finds the
        # session we create.
        sdir = repro_session_dir(target_game, session_name)
        repro_base = [sys.executable, str(REPRO_PY), fixture_id]
        repro_base += [f"--bugs-dir={bugs_root}"]
        if args.reset_session and sdir.is_dir():
            reset = subprocess.run([*repro_base, f"--reset-session={session_name}"])
            if reset.returncode != 0:
                raise HarnessError(f"repro could not reset session {session_name!r}")
        overlay_darkrun = sdir / "c-overlay" / "DARKRUN.GFF"
        factory_darkrun = source_gff.parent / "DARKRUN.GFF"
        if overlay_darkrun.is_file():
            pre_bytes = snapshot_darkrun(overlay_darkrun)
            pre_source = str(overlay_darkrun)
        elif factory_darkrun.is_file():
            pre_bytes = snapshot_darkrun(factory_darkrun)
            pre_source = str(factory_darkrun)
        else:
            pre_bytes = None
            pre_source = None

        # 4. Invoke repro.py --play --session.
        repro_argv = [*repro_base, "--play", f"--session={session_name}"]
        print("opcode-fuzz: launching repro with synthesised fixture")
        print(f"  source GFF     : {source_gff}")
        print(f"  patched chunk  : {ref.kind!r}/{ref.id} from {origin}")
        print(f"  target_game    : {target_game}")
        print(f"  session        : {session_name}")
        if pre_source is not None:
            print(f"  pre-snapshot   : {pre_source} ({len(pre_bytes)} bytes)")
        else:
            print("  pre-snapshot   : (no factory or session DARKRUN.GFF)")
        print(flush=True)
        rc = subprocess.run(repro_argv).returncode
        print()

        # 5. Post-snapshot of DARKRUN.GFF from the session dir.
        post_bytes = snapshot_darkrun(overlay_darkrun)
        diff = diff_darkrun(pre_bytes, post_bytes)
        diff["session_dir"] = str(sdir)
        diff["target_game"] = target_game
        diff["chunk"] = {"kind": ref.kind, "id": ref.id}
        diff.update(extra or {})
        diff["repro_rc"] = rc

        print("opcode-fuzz: DARKRUN.GFF diff:")
        print(json.dumps(diff, indent=2))
        return EXIT_OK if rc == 0 else EXIT_FAIL


# A line of the full gpl-disasm listing, and a label above one.
LISTING_LINE = re.compile(r"[0-9a-fA-F]{4}  [0-9a-fA-F]{2}  ")
LABEL_LINE = re.compile(r"(label|entry)_0x[0-9a-fA-F]+\b.*:")
# exit gpl, global ret, local ret and jump: nothing runs on after these.
ENDINGS = (0x31, 0x19, 0x15, 0x12)
GLOBAL_RET = 0x19


def probe_listing(lines: list[str]) -> str:
    """gpl-asm input from short lines such as `gpl exit gpl`: it wants an
    offset and the opcode in front, and does not use the offset."""
    out = subprocess.run(
        [GPL_DISASM, "--opcodes"], capture_output=True, text=True, check=True
    ).stdout
    rows = [line.split(None, 1) for line in out.splitlines() if line.startswith("0x")]
    # Opcodes without a name of their own are all called `gpl default`.
    opcodes = {name.strip(): int(op, 16) for op, name in rows}
    opcodes.pop("gpl default", None)
    listing = []
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if (
            not line
            or line.startswith(";")
            or LISTING_LINE.match(line)
            or LABEL_LINE.fullmatch(line)
        ):
            listing.append(line)
            continue
        names = [n for n in opcodes if line == n or line.startswith(n + " ")]
        if not names:
            raise HarnessError(
                f"probe line {number}: no instruction starts {line!r}"
                " (`gpl-disasm --opcodes` lists them; use --hex for raw bytes)"
            )
        name = max(names, key=len)
        rest = line[len(name) :].strip()
        listing.append(f"0000  {opcodes[name]:02x}  {name:<22}  {rest}".rstrip())
    return "\n".join(listing) + "\n"


def probe_bytes(args: argparse.Namespace, tmp: Path) -> bytes:
    """The bytes the user gave, as hex or as instructions."""
    if args.hex is not None:
        try:
            code = bytes.fromhex(re.sub(r"\b0[xX]|,", " ", args.hex))
        except ValueError as e:
            raise HarnessError(f"--hex: {e}") from None
    else:
        if args.asm_file is not None:
            lines = args.asm_file.read_text(encoding="utf-8").splitlines()
        else:
            lines = "\n".join(args.asm).splitlines()
        listing, out = tmp / "probe.asm", tmp / "probe.bin"
        listing.write_text(probe_listing(lines), encoding="utf-8")
        # Checked later, when every instruction has its real offset.
        assemble(listing, out, "--no-validate")
        code = out.read_bytes()
    if not code:
        raise HarnessError("the probe is empty")
    return code


def cmd_probe(args: argparse.Namespace) -> int:
    """Try a few instructions in one go: show what they decode to and, with
    `--into`, make them the whole of that chunk in a copy of the GFF.
    Without `--decode-only` the game is then played with it, as in `run`."""
    require_built()
    source_gff, ref = None, ChunkRef(kind="GPL ", id=0)
    if args.into is not None:
        source_gff = Path(args.into[0])
        try:
            ref = ChunkRef(kind=args.into[1].ljust(4), id=int(args.into[2]))
        except ValueError:
            raise HarnessError(f"--into: bad chunk id {args.into[2]!r}") from None
        if not is_script_chunk(ref.kind):
            raise HarnessError(f"--into: {args.into[1]!r} is not GPL or MAS")
        if not source_gff.is_file():
            raise HarnessError(f"source GFF {source_gff} not found")
        if not args.decode_only:
            target_game_of(args, source_gff)

    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-probe-") as tmp_name:
        tmp = Path(tmp_name)
        code = probe_bytes(args, tmp)
        new_bin = tmp / "chunk.bin"
        new_bin.write_bytes(code)
        raw = [GPL_DISASM, f"--raw-chunk={new_bin}", f"--kind={ref.kind.strip()}"]
        raw += [f"--id={ref.id}"]
        print(f"probe: {len(code)} bytes: {code.hex(' ')}", flush=True)
        subprocess.run(raw, check=True)
        decoded = tmp / "chunk.json"
        subprocess.run([*raw, "--json", f"--output={decoded}"], check=True)
        result = json.loads(decoded.read_text(encoding="utf-8"))

        notes = []
        if not result["aligned"]:
            notes.append("these bytes do not decode cleanly as instructions")
        else:
            try:
                assemble(decoded, tmp / "again.bin")
            except subprocess.CalledProcessError:
                # Wrong bytes may be the point of --hex, but not of a listing.
                if args.hex is None:
                    raise
                notes.append("gpl-asm would refuse this chunk (above)")
            if result["instructions"][-1]["opcode"] not in ENDINGS:
                notes.append(
                    "the last instruction does not end the script: the engine "
                    "runs on past it (end with `gpl exit gpl`, 31)"
                )
        if ref.kind == "GPL " and code[0] != GLOBAL_RET:
            notes.append(
                "every GPL chunk in both games starts with `gpl global ret` (19) "
                "and most are entered at offset 1, so the first byte may not run"
            )
        for note in notes:
            print(f"opcode-fuzz: note: {note}", file=sys.stderr)

        if source_gff is None:
            return EXIT_OK
        if args.decode_only:
            patched, back = tmp / "patched.gff", tmp / "back.bin"
            replace_chunk(source_gff, ref, new_bin, patched)
            extract_chunk(patched, ref, back)
            if back.read_bytes() != code:
                raise HarnessError(f"{ref.kind!r}/{ref.id} reads back differently")
            print(f"probe: fits {ref.kind!r}/{ref.id} of {source_gff} (not written)")
            return EXIT_OK
        return play_patched(
            args,
            source_gff,
            ref,
            new_bin,
            args.session or "opcode-fuzz-probe",
            "probe",
            {"probe": code.hex(" ")},
        )


def cmd_roundtrip(args: argparse.Namespace) -> int:
    """End-to-end self-test on a GFF.

    For every GPL / MAS chunk in the input GFF:
      1. Extract bytes (gff-cat extract).
      2. Disassemble to JSON (gpl-disasm).
      3. Reassemble to bytes (gpl-asm).
      4. Replace the chunk in the GFF (gff-cat replace).
      5. Verify the resulting GFF byte-equals the input.

    Three things this catches:
      - gpl-disasm / gpl-asm round-trip regressions on a real
        GFF (the gpl-asm corpus test already covers this against
        chunks-in-isolation; this exercises the full GFF path).
      - gff-cat replace regressions (chunk relocation, TOC
        rewrite, etc).
      - Any non-aligned / unencodable chunk that the per-chunk
        tests skip but would surface here as a mismatch.
    """
    require_built()
    src = args.gff
    if not src.is_file():
        print(f"opcode-fuzz: {src} not found", file=sys.stderr)
        return EXIT_HARNESS_ERROR

    chunks = [c for c in list_chunks(src) if is_script_chunk(c.kind)]
    if not chunks:
        print(f"no GPL / MAS chunks in {src}", file=sys.stderr)
        return EXIT_OK

    src_bytes = src.read_bytes()
    print(f"roundtrip: {len(chunks)} chunks in {src}")

    mismatched: list[str] = []
    skipped: list[str] = []
    encode_failures: list[str] = []
    tested = 0

    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-rt-") as tmp:
        tmp_root = Path(tmp)
        for ref in chunks:
            slot = tmp_root / ref.safe_name()
            slot.mkdir(parents=True, exist_ok=True)
            chunk_json = slot / "chunk.json"
            new_bin = slot / "rebuilt.bin"
            new_gff = slot / "patched.gff"
            try:
                disasm_to_json(src, ref, chunk_json)
            except subprocess.CalledProcessError:
                skipped.append(ref.safe_name())
                continue
            # gpl-asm refuses to encode non-aligned chunks
            # (the disassembler couldn't reach instruction
            # boundaries). Skip those explicitly so they don't
            # show up as encode failures.
            try:
                meta = json.loads(chunk_json.read_text())
            except json.JSONDecodeError:
                skipped.append(ref.safe_name())
                continue
            if not meta.get("aligned", True):
                skipped.append(ref.safe_name() + " (non-aligned)")
                continue
            try:
                assemble(chunk_json, new_bin)
            except subprocess.CalledProcessError:
                encode_failures.append(ref.safe_name())
                continue
            try:
                replace_chunk(src, ref, new_bin, new_gff)
            except subprocess.CalledProcessError:
                encode_failures.append(ref.safe_name() + " (replace)")
                continue
            tested += 1
            if new_gff.read_bytes() != src_bytes:
                mismatched.append(ref.safe_name())

    print(
        f"  tested={tested}  matched={tested - len(mismatched)}  "
        f"mismatched={len(mismatched)}  encode_failures={len(encode_failures)}  "
        f"skipped={len(skipped)}"
    )
    if mismatched:
        print("  first 5 mismatches:")
        for s in mismatched[:5]:
            print(f"    {s}")
    if encode_failures:
        print("  first 5 encode failures:")
        for s in encode_failures[:5]:
            print(f"    {s}")
    if skipped:
        print(f"  ({len(skipped)} non-aligned / non-encodable chunks skipped)")

    return EXIT_OK if not mismatched and not encode_failures else EXIT_FAIL


def cmd_boot_chunks(args: argparse.Namespace) -> int:
    """List the GPL chunks that no other script calls.

    A chunk is a candidate iff nothing else in the GFF calls it via
    `gpl global sub` (0x14). Something other than a script call has
    to start it: the engine, or a trigger. That makes it a good
    chunk to swap, but it does not promise that the chunk runs at
    boot, or at all.

    Drives `gpl-disasm --global-cfg --json` against the input
    GFF, parses the resulting CFG, and reports the inbound-edge
    count for every chunk. Output is JSON for downstream
    consumption (the future `fuzz --auto-pick` path) plus a
    summary line on stderr.
    """
    require_built()
    gff: Path = args.gff
    if not gff.is_file():
        print(f"opcode-fuzz: {gff} not found", file=sys.stderr)
        return EXIT_HARNESS_ERROR

    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-cfg-") as tmp:
        out_path = Path(tmp) / "gcfg.json"
        subprocess.run(
            [GPL_DISASM, f"--global-cfg={out_path}", "--json", "--", str(gff)],
            check=True,
            capture_output=True,
            text=True,
        )
        gcfg = json.loads(out_path.read_text())

    # gpl-disasm --global-cfg already counts inbound / outbound
    # per node, so we just read those directly.
    boot_candidates: list[dict] = []
    callable_chunks: list[dict] = []
    for node in gcfg.get("nodes", []):
        row = {
            "kind": node["kind"],
            "chunk_id": node["chunk_id"],
            "inbound_calls": int(node.get("inbound_calls", 0)),
            "outbound_calls": int(node.get("outbound_calls", 0)),
            "entry_count": int(node.get("entry_count", 0)),
            "block_count": int(node.get("block_count", 0)),
        }
        if row["inbound_calls"] == 0:
            boot_candidates.append(row)
        else:
            callable_chunks.append(row)

    boot_candidates.sort(key=lambda r: (r["kind"], r["chunk_id"]))
    callable_chunks.sort(key=lambda r: (-r["inbound_calls"], r["kind"], r["chunk_id"]))

    report = {
        "tool": "opcode-fuzz",
        "version": VERSION,
        "mode": "boot-chunks",
        "gff": str(gff),
        "summary": {
            "node_count": len(gcfg.get("nodes", [])),
            "edge_count": len(gcfg.get("edges", [])),
            "boot_candidate_count": len(boot_candidates),
        },
        "boot_candidates": boot_candidates,
        "most_called": callable_chunks[:20],
    }
    print(json.dumps(report, indent=2))
    print(
        f"opcode-fuzz boot-chunks: {len(boot_candidates)} entry-point "
        f"candidates out of {len(gcfg.get('nodes', []))} chunks "
        f"({len(gcfg.get('edges', []))} edges in the global CFG)",
        file=sys.stderr,
    )
    return EXIT_OK


# Stand-ins for the Rust tools and repro.py. Their "GFF" is a JSON
# object of `"<kind>/<id>": "<hex>"`, one script byte per instruction.
# Paths come after `--`, as the real tools need for one that starts with a dash.
FAKE_TOOLS = {
    "gff-cat": """
import json, pathlib
cut = sys.argv.index("--")
cmd, options = sys.argv[1], dict(o.split("=", 1) for o in sys.argv[2:cut])
gff, rest = pathlib.Path(sys.argv[cut + 1]), sys.argv[cut + 2:]
chunks = json.loads(gff.read_text())
if cmd == "list":
    print("kind            id      offset      length")
    for key, body in chunks.items():
        kind, id_ = key.split("/")
        print(f"{kind!r:<10}{id_:>8}{0:>12}{len(body) // 2:>12}")
    sys.exit()
key, out = f"{rest[0]}/{rest[1]}", pathlib.Path(options["--output"])
if key not in chunks: sys.exit(f"no chunk {key}")
if cmd == "extract":
    out.write_bytes(bytes.fromhex(chunks[key]))
else:
    chunks[key] = pathlib.Path(rest[2]).read_bytes().hex()
    out.write_text(json.dumps(chunks))
""",
    "gpl-disasm": """
import json, pathlib
if sys.argv[1] == "--opcodes":
    sys.exit(print("0x12  gpl jump\\n0x19  gpl global ret\\n0x26  gpl default\\n"
                   "0x31  gpl exit gpl\\n0x32  gpl exit gpl now"))
cut = (sys.argv + ["--"]).index("--")
options = dict((o + "=").split("=", 1) for o in sys.argv[1:cut])
options = {k: v.removesuffix("=") for k, v in options.items()}
def emit(body):
    if "--json" in options:
        body = json.dumps({"aligned": "ff" not in body, "hex": body, "instructions":
                           [{"opcode": b} for b in bytes.fromhex(body)]})
    if "--output" in options: pathlib.Path(options["--output"]).write_text(body)
    else: print("decoded", options["--kind"], options["--id"], body)
    sys.exit()
if "--raw-chunk" in options:
    emit(pathlib.Path(options["--raw-chunk"]).read_bytes().hex())
source = pathlib.Path(sys.argv[cut + 1])
if not source.exists(): sys.exit(f"cannot read {source}")
chunks = json.loads(source.read_text())
if "--global-cfg" in options:
    nodes = [("GPL ", 1, 0), ("GPL ", 2, 3), ("MAS ", 1, 0)]
    nodes = [{"kind": k, "chunk_id": i, "inbound_calls": n} for k, i, n in nodes]
    text = json.dumps({"nodes": nodes, "edges": [1, 2, 3]})
    pathlib.Path(options["--global-cfg"]).write_text(text)
    sys.exit()
emit(chunks[options["--kind"].ljust(4) + "/" + options["--id"]])
""",
    "gpl-asm": """
import json, pathlib, re
cut = sys.argv.index("--")
src, out_path = pathlib.Path(sys.argv[cut + 1]), sys.argv[cut - 1].split("=", 1)[1]
text = src.read_text()
text = json.loads(text)["hex"] if src.suffix == ".json" else text
if src.name == "probe.asm":
    text = "".join(re.findall("^[0-9a-f]{4}  ([0-9a-f]{2})  ", text, re.M))
# "12" stands for an instruction the validator refuses.
if text == "bad0" or ("12" in text and "--no-validate" not in sys.argv):
    sys.exit(1)
# "0b" stands for an encoder bug: it comes back as another byte.
out = bytes.fromhex(text.replace("0b", "0c"))
pathlib.Path(out_path).write_bytes(out)
""",
    "repro.py": """
import json, os, pathlib, shutil, tomllib
options = dict((o + "=").split("=", 1) for o in sys.argv[2:])
options = {k: v.removesuffix("=") for k, v in options.items()}
bug = pathlib.Path(options["--bugs-dir"]) / sys.argv[1]
toml = tomllib.loads((bug / "bug.toml").read_text())
game = toml["target_game"]
root = pathlib.Path(os.environ["XDG_STATE_HOME"]) / "opends-repro"
if "--reset-session" in options:
    if os.environ.get("FAKE_REPRO_RC"): sys.exit(1)
    shutil.rmtree(root / f"play-{game}-{options['--reset-session']}")
    sys.exit()
over = root / f"play-{game}-{options['--session']}" / "c-overlay"
over.mkdir(parents=True, exist_ok=True)
save = over / "DARKRUN.GFF"
save.write_bytes((save.read_bytes() if save.exists() else b"world") + b"!")
for entry in toml["setup"]["copy_files"]:
    shutil.copy(bug / entry["src"], over / entry["dst"])
sys.exit(int(os.environ.get("FAKE_REPRO_RC", 0)))
""",
}


def selftest() -> int:
    """Synthetic checks of every command: no game files, no Rust build
    and no DOSBox. The Rust tools have their own tests."""
    import contextlib
    import io

    global REPO_ROOT, REPRO_PY
    failures: list[str] = []
    checked = 0

    def check(got: object, want: object, what: str) -> None:
        nonlocal checked
        checked += 1
        if got != want:
            failures.append(f"{what}: got {got!r}, want {want!r}")

    def run(*argv: object) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main([str(a) for a in argv])
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else EXIT_FAIL
                err.write(str(e.code))
        return code, out.getvalue(), err.getvalue()

    def script(path: Path, body: str, mtime: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!{sys.executable}\nimport sys\n{body}")
        path.chmod(0o755)
        os.utime(path, (mtime, mtime))

    real_root, real_repro, real_env = REPO_ROOT, REPRO_PY, dict(os.environ)
    start = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="opcode-fuzz-selftest-") as tmp:
        root = Path(tmp)
        REPO_ROOT, REPRO_PY = root, root / "repro.py"
        os.environ["PATH"] = str(root / "bin")
        os.environ["XDG_STATE_HOME"] = str(root / "state")
        try:
            game = root / "ds1"
            game.mkdir()
            gff = game / "GPLDATA.GFF"
            chunks = {"GFFI/0": "00", "GPL /1": "0102", "MAS /1": "03", "GPL /9": "ff"}
            gff.write_text(json.dumps(chunks))
            code, _, err = run("roundtrip", gff)
            check((code, "gpl-asm" in err), (EXIT_HARNESS_ERROR, True), "nothing built")

            # Lookup order: the newer workspace build, then $PATH.
            target = root / "target"
            script(root / "bin" / "tool", "", 1)
            check(locate_binary("tool"), str(root / "bin" / "tool"), "$PATH")
            for only, other in (("debug", "release"), ("release", "debug")):
                script(target / only / "tool", "", 100)
                found = locate_binary("tool")
                check(found, str(target / only / "tool"), f"{only}-only build")
                script(target / other / "tool", "", 200)
                found = locate_binary("tool")
                check(found, str(target / other / "tool"), f"newer {other} build")
                shutil.rmtree(target)

            for name, body in FAKE_TOOLS.items():
                home = root if name == "repro.py" else target / "debug"
                script(home / name, body, 100)

            code, out, _ = run("roundtrip", gff)
            tally = "tested=2  matched=2  mismatched=0  encode_failures=0  skipped=1"
            check((code, tally in out), (EXIT_OK, True), "roundtrip")
            bad = root / "bad.gff"
            bad.write_text(json.dumps({"GPL /1": "0b", "GPL /2": "bad0"}))
            code, out, _ = run("roundtrip", bad)
            tally = "tested=1  matched=0  mismatched=1  encode_failures=1  skipped=0"
            check((code, tally in out), (EXIT_FAIL, True), "roundtrip failures")

            code, out, _ = run("boot-chunks", gff)
            report = json.loads(out)
            got = [(r["kind"], r["chunk_id"]) for r in report["boot_candidates"]]
            check((code, got), (0, [("GPL ", 1), ("MAS ", 1)]), "boot-chunks")
            check(report["most_called"][0]["chunk_id"], 2, "most called chunk")

            # extract, edit, pack.
            work, packed = root / "work", root / "packed.gff"

            def stage() -> tuple[Path, Path]:
                check(run("extract", gff, "GPL ", 1, "-o", work)[0], 0, "extract")
                return work / "chunk.json", work / "chunk.asm"

            def pack() -> str | int:
                packed.unlink(missing_ok=True)
                code = run("pack", work, "-o", packed)[0]
                return json.loads(packed.read_text())["GPL /1"] if code == 0 else code

            as_json, as_text = stage()
            check((work / "original.bin").read_bytes(), b"\1\2", "original.bin")
            check(pack(), "0102", "pack without edits")
            as_text.write_text("0a")
            check(pack(), "0a", "pack an edited chunk.asm")
            as_json.write_text('{"hex": "0d"}')
            check(pack(), EXIT_HARNESS_ERROR, "both files edited")
            as_text.unlink()
            check(pack(), "0d", "pack an edited chunk.json")
            as_json.unlink()
            check(pack(), EXIT_HARNESS_ERROR, "nothing to pack")
            _, as_text = stage()
            as_text.write_text("0a")
            meta = json.loads((work / "meta.json").read_text())
            del meta["sha256"]
            (work / "meta.json").write_text(json.dumps(meta))
            check(pack(), "0102", "work directory from an older version")

            # run: the state diff, a continued session, a reset one.
            _, as_text = stage()
            as_text.write_text("0a")
            (game / "DARKRUN.GFF").write_bytes(b"world")
            before = gff.read_bytes()

            def play(*extra: str) -> tuple[int, int, int]:
                code, out, err = run("run", work, "--session", "s", *extra)
                check(code, 0, f"run {extra} ({err.strip()})")
                diff = json.loads(out.split("DARKRUN.GFF diff:\n", 1)[1])
                return diff["pre_bytes"], diff["post_bytes"], diff["bytes_different"]

            check(play(), (5, 6, 1), "first run")
            check(play(), (6, 7, 1), "continued session")
            check(play("--reset-session"), (5, 6, 1), "reset session")
            over = repro_session_dir("ds1", "s") / "c-overlay"
            staged = json.loads((over / "GPLDATA.GFF").read_text())
            check(staged["GPL /1"], "0a", "chunk staged for the run")
            check(gff.read_bytes(), before, "source GFF unchanged")
            check((game / "DARKRUN.GFF").read_bytes(), b"world", "factory DARKRUN.GFF")

            os.environ["FAKE_REPRO_RC"] = "2"
            code, out, _ = run("run", work, "--session", "s")
            rc = json.loads(out.split("DARKRUN.GFF diff:\n", 1)[1])["repro_rc"]
            check((code, rc), (EXIT_FAIL, 2), "a failed repro run is reported")

            code, _, err = run("run", work, "--session", "s", "--reset-session")
            got = (code, "could not reset" in err)
            check(got, (EXIT_HARNESS_ERROR, True), "a failed reset")
            del os.environ["FAKE_REPRO_RC"]

            # opends #170: paths that start with a dash, `.` as the work
            # directory, another container than GPLDATA.GFF.
            (root / "-ds1" / "ds1").mkdir(parents=True)
            os.chdir(root / "-ds1")
            Path("-my.gff").write_bytes(before)
            check(run("roundtrip", "--", "-my.gff")[0], 0, "roundtrip -my.gff")
            check(run("boot-chunks", "--", "-my.gff")[0], 0, "boot-chunks -my.gff")
            got = run("extract", "--output=-w k", "--", "-my.gff", "GPL ", "1")[0]
            check(got, 0, "extract -my.gff")
            check(run("pack", "--output=-new", "--", "-w k")[0], 0, "pack -my.gff")
            check(Path("-new").read_bytes(), before, "packed -my.gff")
            os.chdir("-w k")
            code, out, err = run("run", ".", "--target-game", "ds1")
            check((code, err), (0, ""), "run .")
            over = repro_session_dir("ds1", "opcode-fuzz--w_k") / "c-overlay"
            staged = (over / "-my.gff").read_bytes(), (over / "GPLDATA.GFF").exists()
            check(staged, (before, False), "the container that was staged")

            def refused(what: str, says: str, *argv: object) -> None:
                code, _, err = run(*argv)
                check((code, says in err), (EXIT_HARNESS_ERROR, True), f"{what}: {err}")

            ds1 = "--target-game=ds1"
            refused("session name", "'a/b'", "run", ".", ds1, "--session=a/b")
            refused("no game", "--target-game", "run", ".")
            os.chdir(start)
            refused("no chunk", "gff-cat failed", "extract", gff, "GPL ", 7, "-o", work)
            bad.write_text("not a gff")
            refused("bad gff", "gff-cat failed", "roundtrip", bad)
            refused("bad gff", "JSONDecodeError", "boot-chunks", bad)
            refused("file as output", "", "extract", gff, "GPL ", 1, "-o", gff)
            stage()
            as_json.write_text('{"hex": "bad0"}')
            refused("encoder", "gpl-asm failed", "pack", work, "-o", packed)
            metas = {
                "{": "meta.json: ",
                "[]": "not one that",
                '{"gff": 1}': "not one that",
            }
            for text, says in metas.items():
                (work / "meta.json").write_text(text)
                refused(f"meta.json {text}", says, "pack", work, "-o", packed)
                refused(f"meta.json {text}", says, "run", work)
            refused("no meta.json", "no meta.json", "run", root)

            # opends #176: probe.
            decode = ("probe", "--decode-only")
            code, out, err = run(*decode, "--hex", "0x19,31")
            check((code, err), (0, ""), "probe --hex")
            check(out, "probe: 2 bytes: 19 31\n", "probe --hex output")
            code, out, _ = run(*decode, "--asm", "gpl global ret", "--asm=gpl exit gpl")
            check((code, "19 31\n" in out), (0, True), "probe --asm")
            lines = root / "probe.txt"
            lines.write_text(
                "; a comment\n\nentry_0x0000 (name):\n0000  19  gpl global ret\n"
                "  gpl exit gpl now  1i8\ngpl exit gpl\n"
            )
            code, out, _ = run(*decode, "--asm-file", lines)
            check((code, "19 32 31\n" in out), (0, True), "probe --asm-file")
            into = ("--into", gff, "GPL", 1)
            code, out, _ = run(*decode, "--hex=19 31", *into)
            check((code, "fits 'GPL '/1" in out), (0, True), "probe --into")
            check(gff.read_bytes(), before, "source GFF unchanged by a probe")
            notes = {
                "19 ff": "do not decode cleanly",
                "19 12": "would refuse",
                "19 32": "does not end",
                "31": "offset 1",
            }
            for text, says in notes.items():
                code, _, err = run(*decode, "--hex", text)
                check((code, says in err), (0, True), f"note on {text}")
                check(err.count("note:"), 1, f"only that note on {text}")
            code, _, err = run(*decode, "--hex=31", "--into", gff, "MAS", 1)
            check((code, err), (0, ""), "a MAS chunk is entered at 0")
            refused("not hex", "--hex", *decode, "--hex=3")
            refused("empty", "empty", *decode, "--hex=")
            refused("unnamed opcode", "line 1", *decode, "--asm=gpl default")
            refused("half a name", "line 1", *decode, "--asm=gpl exit gplx")
            refused("validator", "gpl-asm failed", *decode, "--asm=gpl jump 9")
            refused("no file", "nowhere", *decode, "--asm-file", root / "nowhere")
            refused("no target", "--into", "probe", "--hex=31")
            refused("kind", "'TEXT'", *decode, "--hex=31", "--into", gff, "TEXT", 1)
            refused("id", "'x'", *decode, "--hex=31", "--into", gff, "GPL", "x")
            refused(
                "missing",
                "gff-cat failed",
                *decode,
                "--hex=31",
                "--into",
                gff,
                "GPL",
                7,
            )
            code, out, _ = run("probe", "--hex=19 31", *into)
            diff = json.loads(out.split("DARKRUN.GFF diff:\n", 1)[1])
            got = code, diff["status"], diff["probe"], diff["chunk"]["id"]
            check(got, (0, "changed", "19 31", 1), "probe runs the game")
            over = repro_session_dir("ds1", "opcode-fuzz-probe") / "c-overlay"
            staged = json.loads((over / "GPLDATA.GFF").read_text())
            check(staged, {**chunks, "GPL /1": "1931"}, "chunk staged for a probe")
            check(gff.read_bytes(), before, "source GFF unchanged by a run")

            check(run()[0], EXIT_HARNESS_ERROR, "no command")
        finally:
            os.chdir(start)
            REPO_ROOT, REPRO_PY = real_root, real_repro
            os.environ.clear()
            os.environ.update(real_env)

    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    print(f"opcode-fuzz selftest: {checked - len(failures)}/{checked} passed")
    return EXIT_FAIL if failures else EXIT_OK


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="opcode-fuzz",
        description=f"OpenDS opcode-fuzz harness v{VERSION}.",
    )
    ap.add_argument(
        "--selftest",
        action="store_true",
        help="run the synthetic checks (no game files needed) and exit",
    )
    sub = ap.add_subparsers(dest="cmd")

    p_ext = sub.add_parser(
        "extract",
        help="Stage a chunk for editing.",
        description=(
            "Extract a single GPL / MAS chunk into a work "
            "directory ready for surgical edits. Produces "
            "original.bin + chunk.json + chunk.asm + meta.json."
        ),
    )
    p_ext.add_argument("gff", type=Path, help="source GFF file")
    p_ext.add_argument(
        "kind", help="chunk kind (e.g. 'GPL ' with trailing space, or 'MAS ')"
    )
    p_ext.add_argument("id", type=int, help="chunk id (decimal)")
    p_ext.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="work directory to populate",
    )
    p_ext.set_defaults(handler=cmd_extract)

    p_pack = sub.add_parser(
        "pack",
        help="Re-encode an edited work-dir and write the patched GFF.",
        description=(
            "Reads meta.json from the work-dir, encodes whichever of "
            "chunk.json and chunk.asm was edited via gpl-asm, replaces the chunk in the source GFF, "
            "writes the result to --output."
        ),
    )
    p_pack.add_argument("work_dir", type=Path, help="work directory from `extract`")
    p_pack.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="output GFF path",
    )
    p_pack.add_argument(
        "--source-gff",
        type=Path,
        default=None,
        help="override the source GFF (defaults to meta.json's `gff`)",
    )
    p_pack.set_defaults(handler=cmd_pack)

    p_rt = sub.add_parser(
        "roundtrip",
        help="Corpus self-test: every GPL/MAS chunk extracts + reassembles + replaces back byte-identical.",
    )
    p_rt.add_argument("gff", type=Path, help="GFF to round-trip")
    p_rt.set_defaults(handler=cmd_roundtrip)

    p_run = sub.add_parser(
        "run",
        help="Pack a work-dir, stage it as a synthesised repro fixture, launch DOSBox via repro.py --play --session, snapshot DARKRUN.GFF pre/post, emit a state diff.",
        description=(
            "Pack the edited chunk in <work-dir> back into the "
            "source GFF, synthesise a temporary repro fixture "
            "that stages it on top of the factory install, and "
            "launch DOSBox via `repro.py --play --session`. The "
            "session dir is reused across invocations (resumable) "
            "so in-game state accumulates; the harness snapshots "
            "c-overlay/DARKRUN.GFF before and after and emits a "
            "byte-level diff at the end of the run. Script "
            "variables are not in that file, so the edited chunk "
            "has to change something in the world to show up."
        ),
    )
    p_run.add_argument("work_dir", type=Path, help="work directory from `extract`")
    p_run.add_argument(
        "--session",
        default=None,
        help=(
            "session name (defaults to `opcode-fuzz-<work-dir-name>`). "
            "Sessions live in the same XDG state root as repro --play, "
            "so `repro.py --list-sessions` finds them."
        ),
    )
    p_run.add_argument(
        "--reset-session",
        action="store_true",
        help=(
            "delete the session directory first (saves included), so "
            "the run starts from the factory install"
        ),
    )
    p_run.add_argument(
        "--target-game",
        choices=["ds1", "ds2"],
        default=None,
        help="override target_game inference from the source GFF path",
    )
    p_run.set_defaults(handler=cmd_run)

    p_probe = sub.add_parser(
        "probe",
        help="Try a few instructions: decode them, or play the game with them as a chunk.",
        description=(
            "Takes a few instructions as hex or as gpl-disasm mnemonics, "
            "shows what they decode to and, with --into, makes them the "
            "whole of that chunk in a temporary copy of the GFF. Without "
            "--decode-only, DOSBox then starts as in `run`, and the "
            "changes to DARKRUN.GFF are shown."
        ),
    )
    snippet = p_probe.add_mutually_exclusive_group(required=True)
    snippet.add_argument("--hex", help="the bytes, e.g. '19 2a 31'")
    snippet.add_argument(
        "--asm",
        action="append",
        metavar="LINE",
        help="one instruction, e.g. 'gpl exit gpl'; repeat for more",
    )
    snippet.add_argument(
        "--asm-file",
        type=Path,
        metavar="FILE",
        help="a file with one instruction per line",
    )
    p_probe.add_argument(
        "--into",
        nargs=3,
        metavar=("GFF", "KIND", "ID"),
        help="the chunk to replace, e.g. .games/ds1/GPLDATA.GFF GPL 199",
    )
    p_probe.add_argument(
        "--decode-only",
        action="store_true",
        help="show and check the probe without starting DOSBox",
    )
    p_probe.add_argument(
        "--session",
        default=None,
        help="session name (default opcode-fuzz-probe), as for `run`",
    )
    p_probe.add_argument(
        "--reset-session",
        action="store_true",
        help="delete the session first (saves included), as for `run`",
    )
    p_probe.add_argument(
        "--target-game",
        choices=["ds1", "ds2"],
        default=None,
        help="override target_game inference from the GFF path",
    )
    p_probe.set_defaults(handler=cmd_probe)

    p_boot = sub.add_parser(
        "boot-chunks",
        help="List the GPL chunks no other script calls (no inbound gpl global sub calls).",
        description=(
            "Drives `gpl-disasm --global-cfg --json` against the "
            "input GFF and reports per-chunk inbound-edge counts. "
            "Something other than a script call has to start a "
            "chunk with zero inbound edges: the engine, or a "
            "trigger. That makes it a good candidate to swap, but "
            "does not promise that it runs at boot, or at all."
        ),
    )
    p_boot.add_argument("gff", type=Path, help="GFF to analyse (typically GPLDATA.GFF)")
    p_boot.set_defaults(handler=cmd_boot_chunks)

    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.cmd is None:
        ap.error("the following arguments are required: cmd")
    if args.cmd == "probe" and args.into is None and not args.decode_only:
        p_probe.error("a run needs --into GFF KIND ID (or pass --decode-only)")
    try:
        return args.handler(args)
    except subprocess.CalledProcessError as e:
        # A tool whose output we did not capture has already said why.
        detail = f": {e.stderr.strip()}" if e.stderr else ""
        message = f"{Path(e.cmd[0]).name} failed (exit {e.returncode}){detail}"
    except (HarnessError, OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
        message = str(e)
    print(f"opcode-fuzz: {message}", file=sys.stderr)
    return EXIT_HARNESS_ERROR


if __name__ == "__main__":
    sys.exit(main())
