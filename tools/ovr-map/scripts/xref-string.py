#!/usr/bin/env python3
"""String cross-references for DSUN.EXE: the naming campaign's anchor tool.

Given a resident-image string (or any data offset), find the code that
references it. The reference mechanism on these Borland/Watcom binaries
is NOT the naive adjacent (off, seg) pair: strings live in DGROUP, DS
holds DGROUP's paragraph at runtime, and code references a string with
a bare 16-bit immediate (usually `push imm16`, sometimes a mov) of the
offset relative to DGROUP.

DGROUP is discovered the honest way: the MZ entry point's first
instruction is `mov dx, <DGROUP>` followed by `mov ds, dx` (verified
on both games: DS1 0x4356, DS2 0x47e0). A reference must also survive
the reachability test: 0 <= off < 0x10000 against this DGROUP.

Each hit is reported with its containing region (resident / overlay
segment), the nearest Watcom prologue (`55 8B EC`) scanning back, and,
for overlay hits, the nearest confirmed entry stub. That evidence pair
(string semantics + containing confirmed function) is what a curated
`syms/<game>.toml` row needs; nothing is written automatically.

Stdlib-only; needs ndisasm for the excerpt.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL_DIR = HERE.parent

# opcodes whose immediate operand can carry a DS-relative offset
REF_OPCODES = (0x68, 0xB8, 0xB9, 0xBA, 0xBB, 0xBE, 0xBF)


def load_ovr_map():
    spec = importlib.util.spec_from_file_location("ovr_map", TOOL_DIR / "ovr-map.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {TOOL_DIR / 'ovr-map.py'}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def discover_dgroup(data: bytes, mz: dict) -> int:
    """Read DGROUP from the entry point: `mov dx, imm16` first instruction."""
    e_ip, e_cs = struct.unpack_from("<HH", data, 0x14)
    entry = mz["header_size"] + e_cs * 16 + e_ip
    if entry + 3 > len(data) or data[entry] != 0xBA:  # mov dx, imm16
        raise SystemExit(
            f"entry point at 0x{entry:x} does not start with `mov dx, imm` "
            "(expected the Watcom startup prologue); pass --dgroup explicitly"
        )
    return struct.unpack_from("<H", data, entry + 1)[0]


def find_all(data: bytes, needle: bytes) -> list[int]:
    found = []
    at = data.find(needle)
    while at >= 0:
        found.append(at)
        at = data.find(needle, at + 1)
    return found


def excerpt(data: bytes, start: int, end: int) -> list[str]:
    proc = subprocess.run(
        ["ndisasm", "-b", "16", "-o", hex(start), "-"],
        input=data[start:end],
        capture_output=True,
    )
    return proc.stdout.decode(errors="replace").splitlines()[:6]


def selftest() -> int:
    """The search on ovr-map's synthetic EXE, without ndisasm."""
    import contextlib
    import io
    from unittest.mock import patch

    exe = bytearray(load_ovr_map().synthetic_exe())
    # DGROUP 1 starts at 0x50 (header 0x40). "abc" is in the header, twice
    # in DGROUP, and in an overlay, which is not part of DGROUP.
    for at in (0x30, 0xD0, 0xD8, 0xF4):
        exe[at : at + 4] = b"abc\0"
    exe[0xCC:0xCF] = b"\x68\x80\x00"  # push 0x80, the string at 0xD0
    with tempfile.TemporaryDirectory(prefix="xref-string-selftest-") as tmp:
        path = Path(tmp) / "DSUN.EXE"
        path.write_bytes(exe)

        def run(*needles: str) -> tuple[int, str]:
            out = io.StringIO()
            argv = [*needles, "--exe", str(path), "--dgroup", "1"]
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = main(argv)
            return rc, out.getvalue()

        with (
            patch.object(shutil, "which", return_value="ndisasm"),
            patch.dict(globals(), excerpt=lambda *_: []),
        ):
            rc, text = run("abc")
            assert rc == 0, text
            heads = [line for line in text.splitlines() if line.startswith("==")]
            assert [h.split()[4] for h in heads] == ["0xd0", "0xd8"], heads
            assert "ref at 0xcc in resident" in text, text
            rc, text = run("0xd0")
            assert rc == 0 and "ref at 0xcc" in text, text
            rc, text = run("MZ")  # only in the header
            assert rc == 0 and "at file 0x0 " in text, text
            assert "out of 16-bit reach" in text, text
            assert "not found" in run("nowhere")[1]
            for bad in (hex(len(exe)), "0xzz"):
                rc, text = run("abc", bad)
                assert rc == 2 and text.startswith(f"error: {bad}"), text
    print("xref-string selftest ok")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("strings", nargs="+", help="string literal (searched) or 0x offset")
    ap.add_argument(
        "--selftest", action="store_true", help="synthetic checks, no game files"
    )
    ap.add_argument("--exe", type=Path, default=Path(".games/ds1/DSUN.EXE"))
    ap.add_argument(
        "--dgroup", type=lambda x: int(x, 0), help="override the discovered DGROUP"
    )
    args = ap.parse_args(argv)

    if not args.exe.is_file():
        print(f"error: no EXE at {args.exe}", file=sys.stderr)
        return 2

    ovr_map = load_ovr_map()
    try:
        report = ovr_map.build(args.exe)
    except ovr_map.OvrError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if shutil.which("ndisasm") is None:
        print("error: ndisasm not found; install nasm", file=sys.stderr)
        return 2
    data = args.exe.read_bytes()
    for needle in args.strings:
        if needle.startswith("0x"):
            try:
                inside = int(needle, 0) < len(data)
            except ValueError:
                inside = False
            if not inside:
                print(
                    f"error: {needle}: not an offset in this file"
                    f" (it ends at 0x{len(data):x})",
                    file=sys.stderr,
                )
                return 2
    mz = report["mz"]
    dgroup = args.dgroup if args.dgroup is not None else discover_dgroup(data, mz)
    print(f"# {args.exe}  DGROUP=0x{dgroup:x}  header=0x{mz['header_size']:x}")

    base = mz["header_size"] + dgroup * 16
    sites: list[tuple[int, bytes]] = []
    for needle in args.strings:
        if needle.startswith("0x"):
            foff = int(needle, 0)
            text = data[foff : foff + 40]
            text = text[: text.index(b"\x00")] if b"\x00" in text else text
            sites.append((foff, text))
            continue
        found = find_all(data, needle.encode())
        if not found:
            print(f"\n== {needle!r}: string not found in binary")
            continue
        # The same bytes can also sit in the header, in code or in an
        # overlay; only a copy inside DGROUP can be referenced.
        end = min(base + 0x10000, mz["image_end"])
        inside = [at for at in found if base <= at < end]
        sites += [(at, needle.encode()) for at in inside or found[:1]]

    for foff, text in sites:
        off = foff - base
        print(f"\n== {text!r} at file 0x{foff:x} (DGROUP offset 0x{off:x})")
        if not (0 <= off < 0x10000):
            print("   offset out of 16-bit reach of this DGROUP; wrong segment class?")
            continue
        pat = struct.pack("<H", off)
        hits = [i - 1 for i in find_all(data, pat) if i and data[i - 1] in REF_OPCODES]
        if not hits:
            print("   no push/mov-immediate references found")
            continue
        for r in hits:
            seg = next(
                (
                    s
                    for s in report["segments"]
                    if not s["empty"] and s["file_start"] <= r < s["file_end"]
                ),
                None,
            )
            region = f"ovr{seg['index']:02d}" if seg else "resident"
            prologue = data.rfind(b"\x55\x8b\xec", max(0, r - 0x600), r)
            line = f"   ref at 0x{r:x} in {region}"
            if prologue >= 0:
                line += f", containing function prologue at 0x{prologue:x}"
                if seg is not None and seg["file_start"] <= prologue < seg["file_end"]:
                    local = prologue - seg["file_start"]
                    entry = next(
                        (e for e in seg["entries"] if e["file_offset"] == prologue),
                        None,
                    )
                    line += (
                        " (= confirmed entry stub cs:0x" + f"{local:04x})"
                        if entry
                        else f" (seg-local 0x{local:x})"
                    )
            print(line)
            for out_line in excerpt(data, max(0, r - 10), r + 12):
                print("     " + out_line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
