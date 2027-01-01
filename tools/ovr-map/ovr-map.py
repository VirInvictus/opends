#!/usr/bin/env python3
"""ovr-map: map the Borland overlay structure of a Dark Sun DSUN.EXE.

Turns the engine binary from a blob you hex-search into a segmented,
addressable artifact: which overlay segment covers a file offset, where each
segment really starts, and which addresses are confirmed function entries.

Stdlib-only. Python 3.11+.

Format reference: docs/reference/dsun-exe-re.md 1 and 3.5. Both games are Borland/TLINK
(VROOM) overlaid 16-bit real-mode MZ programs, NOT DOS/4GW.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
import re
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest.mock
from collections import Counter
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()

FBOV_SIG = b"FBOV"
DESC_SIG = b"\xcd\x3f\x00\x00"
DESC_SIZE = 32
STUB_SIZE = 5
# Records are padded out to a 16-byte boundary; verified against DS1 desc[0]
# (32 + 5*5 = 57 -> 0x40) and desc[4] (32 + 5*3 = 47 -> 0x30).
DESC_ALIGN = 16
# Bounds a runaway parse without rejecting any real record (max seen: 47).
MAX_STUBS = 4096

# Curated EXE symbol catalogue confidence levels (syms/<game>.toml).
SYMS_CONFIDENCE = ("verified", "probable", "provisional")


class OvrError(Exception):
    """Raised when the binary does not look like an overlaid MZ image."""


def _align(n: int, to: int = DESC_ALIGN) -> int:
    return (n + to - 1) & ~(to - 1)


def _unpack(fmt: str, data: bytes, offset: int, what: str) -> tuple[int, ...]:
    """struct.unpack_from, with a truncated or bad offset as an OvrError."""
    size = struct.calcsize(fmt)
    if offset < 0 or offset + size > len(data):
        raise OvrError(
            f"truncated {what}: needs bytes 0x{offset:x}..0x{offset + size:x}"
            f" of a 0x{len(data):x}-byte file"
        )
    return struct.unpack_from(fmt, data, offset)


def parse_mz(data: bytes) -> dict[str, int]:
    """MZ header fields we need. The image is the program, not a stub."""
    if data[:2] != b"MZ":
        raise OvrError("not an MZ executable")
    (e_lfarlc,) = _unpack("<H", data, 0x18, "MZ header")
    e_cblp, e_cp, e_crlc, e_cparhdr = struct.unpack_from("<4H", data, 2)
    if e_cp == 0 or e_cblp > 512:
        raise OvrError(f"bad MZ page count: {e_cp} pages, {e_cblp} bytes on the last")
    # e_cblp is bytes used on the last page; 0 means the last page is full.
    image_end = (e_cp - 1) * 512 + e_cblp if e_cblp else e_cp * 512
    if image_end > len(data):
        raise OvrError(
            f"truncated MZ image: header says 0x{image_end:x} bytes,"
            f" the file has 0x{len(data):x}"
        )
    return {
        "header_size": e_cparhdr * 16,
        "image_end": image_end,
        "relocation_count": e_crlc,
        "relocation_table": e_lfarlc,
    }


def parse_fbov(data: bytes, image_end: int) -> dict[str, int]:
    """The FBOV header sits immediately after the MZ image."""
    if data[image_end : image_end + 4] != FBOV_SIG:
        raise OvrError(
            f"no FBOV signature at 0x{image_end:x} "
            f"(found {data[image_end : image_end + 4]!r}); not a Borland-overlaid image"
        )
    ovrsize, exeinfo, segnum = _unpack("<III", data, image_end + 4, "FBOV header")
    return {
        "ovrsize": ovrsize,
        "exeinfo": exeinfo,
        "segnum": segnum,  # symbol-table record count at exeinfo, NOT the overlay segment count
        "overlay_base": image_end + 16,
    }


def parse_segtab(data: bytes, exeinfo: int, segnum: int) -> list[dict[str, int]]:
    """The exeinfo segment load table (docs/reference/overlay-formats.md section 2).

    `segnum` 8-byte records: load paragraph (base-relative, absolutized by
    the MZ relocation pass), byte size, class (1 code, 0 data, 3 overlay
    stub block, 4 BSS marker), linker bookkeeping. This is the table the
    overlay manager walks and the one ovr-carve resolves module relocation
    words against.
    """
    if exeinfo + segnum * 8 > len(data):
        raise OvrError(
            f"truncated segment table: {segnum} records at 0x{exeinfo:x} run"
            f" past the end of a 0x{len(data):x}-byte file"
        )
    records = []
    for i in range(segnum):
        start_para, size, cls, x = struct.unpack_from("<4H", data, exeinfo + i * 8)
        records.append({"start_para": start_para, "size": size, "cls": cls, "x": x})
    return records


def find_table(data: bytes, exeinfo: int, image_end: int) -> int:
    """Locate the descriptor table.

    `exeinfo` does NOT point at the table. It points at a block of 8-byte
    records followed by the overlay's own filename ("darkcd.exe" in DS1); the
    descriptor table begins after that. Rather than parse a block whose record
    count is not stated anywhere, anchor on exeinfo and take the first position
    that carries the descriptor signature. This is safe because parse_table
    validates the whole chain afterwards: a wrong start derails immediately.
    """
    i = data.find(DESC_SIG, exeinfo, image_end)
    if i < 0:
        raise OvrError(f"no descriptor signature found after exeinfo 0x{exeinfo:x}")
    return i


def parse_table(
    data: bytes, start: int, image_end: int, overlay_base: int
) -> list[dict[str, Any]]:
    """Walk the descriptor chain.

    Each record is 32 bytes:
        +0x00  CD 3F 00 00      INT 3Fh signature
        +0x04  dword            payload offset, relative to the overlay area
        +0x08  word             segment size
        +0x0a  word             relocation count
        +0x0c  dword            entry-stub count

    followed by exactly `nstubs` 5-byte stubs (CD 3F <entry_offset:2> <ovr:1>),
    then padding to a 16-byte boundary.

    The explicit stub count is what makes this deterministic. A stub whose
    entry_offset is 0 is byte-identical to a descriptor prefix (DS1 has one at
    0x46fd5), so any heuristic that sniffs for the next descriptor miscounts.
    """
    segments: list[dict[str, Any]] = []
    pos = start
    while pos + DESC_SIZE <= image_end and data[pos : pos + 4] == DESC_SIG:
        payload, size, nrelocs, nstubs = struct.unpack_from("<IHHI", data, pos + 4)
        if nstubs > MAX_STUBS:
            break
        if overlay_base + payload + size > len(data):
            break

        entries = []
        for k in range(nstubs):
            s = pos + DESC_SIZE + STUB_SIZE * k
            if s + STUB_SIZE > image_end or data[s : s + 2] != b"\xcd\x3f":
                raise OvrError(
                    f"malformed stub {k} for descriptor at 0x{pos:x}: "
                    f"expected INT 3Fh at 0x{s:x}"
                )
            entry_offset, ovr = struct.unpack_from("<HB", data, s + 2)
            entries.append(
                {
                    "stub_offset": s,
                    "entry_offset": entry_offset,
                    "file_offset": overlay_base + payload + entry_offset,
                    "overlay": ovr,
                }
            )

        segments.append(
            {
                "index": len(segments),
                "descriptor_offset": pos,
                "payload_offset": payload,
                "size": size,
                "relocation_count": nrelocs,
                "file_start": overlay_base + payload,
                "file_end": overlay_base + payload + size,
                "empty": size == 0,
                "entries": entries,
            }
        )
        pos = _align(pos + DESC_SIZE + STUB_SIZE * nstubs)

    if not segments:
        raise OvrError(f"no descriptors parsed at 0x{start:x}")
    return segments


def build(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    mz = parse_mz(data)
    fbov = parse_fbov(data, mz["image_end"])
    table_start = find_table(data, fbov["exeinfo"], mz["image_end"])
    segments = parse_table(data, table_start, mz["image_end"], fbov["overlay_base"])

    live = [s for s in segments if not s["empty"]]
    covered = sum(s["size"] for s in segments)
    return {
        "tool": "ovr-map",
        "version": VERSION,
        "file": str(path),
        "file_size": len(data),
        "mz": mz,
        "fbov": fbov,
        "segtab": parse_segtab(data, fbov["exeinfo"], fbov["segnum"]),
        "table_start": table_start,
        "summary": {
            "records": len(segments),
            "segments": len(live),
            "empty_records": len(segments) - len(live),
            "entry_points": sum(len(s["entries"]) for s in segments),
            "overlaid_bytes": covered,
            "overlay_area_bytes": fbov["ovrsize"],
            "coverage_pct": round(100.0 * covered / fbov["ovrsize"], 2)
            if fbov["ovrsize"]
            else 0.0,
        },
        "segments": segments,
    }


def load_syms(
    path: Path, report: dict[str, Any] | None = None
) -> dict[tuple[Any, int], dict[str, Any]]:
    """Load a curated EXE symbol catalogue (tools/ovr-map/syms/<game>.toml).

    Returns a lookup keyed by (segment, offset): ("resident", file_offset)
    for resident-image functions, (seg_index, segment-local cs: offset) for
    overlay functions. Schema and curation rule live in the catalogue
    files' header comments; this loader enforces the same rules.

    When `report` is given, overlay rows are bound-checked against the
    parsed map so a typo'd segment index or an offset past the segment end
    fails loudly here instead of silently never matching.
    """
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except OSError as e:
        raise OvrError(f"cannot read the symbol catalogue: {e}") from e
    except ValueError as e:
        raise OvrError(f"symbol catalogue {path} is not valid TOML: {e}") from e

    rows = data.get("function", [])
    if not isinstance(rows, list):
        raise OvrError(f"{path}: function must be [[function]] tables")
    lookup: dict[tuple[Any, int], dict[str, Any]] = {}
    for i, row in enumerate(rows):
        where = f"{path}:function[{i}]"
        if not isinstance(row, dict):
            raise OvrError(f"{where}: not a table")
        name = row.get("name")
        if not isinstance(name, str) or not name:
            raise OvrError(f"{where}: name must be a non-empty string")
        seg = row.get("segment")
        off = row.get("offset")
        if seg != "resident" and not isinstance(seg, int):
            raise OvrError(
                f'{where}: segment must be "resident" or an integer overlay index'
            )
        if not isinstance(off, int) or off < 0:
            raise OvrError(f"{where}: offset must be a non-negative integer")
        conf = row.get("confidence", "provisional")
        if conf not in SYMS_CONFIDENCE:
            raise OvrError(f"{where}: confidence {conf!r} not one of {SYMS_CONFIDENCE}")
        if report is not None and isinstance(seg, int):
            segs = [s for s in report["segments"] if s["index"] == seg]
            if not segs:
                raise OvrError(f"{where}: no overlay segment {seg} in this binary")
            if not segs[0]["empty"] and off >= segs[0]["size"]:
                raise OvrError(
                    f"{where}: offset 0x{off:x} is past the end of segment {seg} "
                    f"(size 0x{segs[0]['size']:x})"
                )
        key = (seg, off)
        if key in lookup:
            raise OvrError(f"{where}: duplicate catalogue address {key}")
        lookup[key] = row
    return lookup


def verify(
    report: dict[str, Any],
    offset: int,
    syms: dict[tuple[Any, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Answer 'what is at this file offset'. The query the patch workflow needs."""
    if not 0 <= offset < report["file_size"]:
        raise OvrError(
            f"offset {offset:#x} is outside the file (0..{report['file_size']:#x})"
        )
    out: dict[str, Any] = {"file_offset": offset}
    if offset < report["mz"]["image_end"]:
        out["region"] = "resident"
        out["note"] = "inside the MZ image; not overlaid code"
        sym = syms.get(("resident", offset)) if syms else None
        if sym:
            out.update(
                {
                    "name": sym["name"],
                    "confidence": sym.get("confidence", "provisional"),
                    "evidence": sym.get("evidence", ""),
                }
            )
        return out
    if offset < report["fbov"]["overlay_base"]:
        out["region"] = "fbov_header"
        return out

    for seg in report["segments"]:
        if seg["empty"]:
            continue
        if seg["file_start"] <= offset < seg["file_end"]:
            local = offset - seg["file_start"]
            prior = [e for e in seg["entries"] if e["entry_offset"] <= local]
            nearest = max(prior, key=lambda e: e["entry_offset"]) if prior else None
            out.update(
                {
                    "region": "overlay_segment",
                    "segment": seg["index"],
                    "segment_offset": local,
                    "segment_file_range": [seg["file_start"], seg["file_end"]],
                    "nearest_entry": nearest,
                    "distance_from_entry": (local - nearest["entry_offset"])
                    if nearest
                    else None,
                    "is_entry_point": bool(
                        nearest and nearest["entry_offset"] == local
                    ),
                }
            )
            sym = syms.get((seg["index"], local)) if syms else None
            if sym:
                out.update(
                    {
                        "name": sym["name"],
                        "confidence": sym.get("confidence", "provisional"),
                        "evidence": sym.get("evidence", ""),
                    }
                )
            return out

    out["region"] = "overlay_padding"
    out["note"] = (
        "inside the overlay area but outside every segment (inter-segment padding)"
    )
    return out


def parse_relocations(data: bytes, mz: dict[str, int]) -> set[int]:
    """File offsets that the loader fixes up.

    Used to filter far-call candidates: a real `9A off:2 seg:2` has its segment
    word relocated at load time, so that word's location appears here. Without
    this filter a raw 0x9A scan is mostly false positives.
    """
    out: set[int] = set()
    pos = mz["relocation_table"]
    for _ in range(mz["relocation_count"]):
        if pos + 4 > len(data):
            break
        off, seg = struct.unpack_from("<HH", data, pos)
        out.add(mz["header_size"] + seg * 16 + off)
        pos += 4
    return out


def callgraph(
    data: bytes,
    report: dict[str, Any],
    syms: dict[tuple[Any, int], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Far-call edges whose target is an overlay entry stub.

    An overlaid routine is never called at its own address (docs/reference/dsun-exe-re.md
    §3.5). The caller far-calls the 5-byte INT 3Fh stub in the resident image,
    and the overlay manager pages the segment in. So the edge points at the
    stub, and that is what this resolves.

    Coverage is reported, not implied: most stubs are reached indirectly (via
    `FF 1E` indirect far calls or table dispatch) and will show no direct
    caller. A stub with no edge here is not evidence that it is unreachable.
    """
    mz = report["mz"]
    header_size = mz["header_size"]
    image_end = mz["image_end"]
    relocated = parse_relocations(data, mz)

    stub_by_linear: dict[int, tuple[int, dict[str, Any]]] = {}
    for seg in report["segments"]:
        for entry in seg["entries"]:
            stub_by_linear[entry["stub_offset"] - header_size] = (seg["index"], entry)

    edges = []
    i = 0
    while i < image_end - 5:
        if data[i] != 0x9A:
            i += 1
            continue
        # The relocated word is the segment part, at +3.
        if (i + 3) not in relocated:
            i += 1
            continue
        off, seg_word = struct.unpack_from("<HH", data, i + 1)
        hit = stub_by_linear.get(seg_word * 16 + off)
        if hit is not None:
            seg_index, entry = hit
            sym = syms.get((seg_index, entry["entry_offset"])) if syms else None
            edges.append(
                {
                    "call_site": i,
                    "target_stub": entry["stub_offset"],
                    "callee_segment": seg_index,
                    "callee_entry_offset": entry["entry_offset"],
                    "callee_file_offset": entry["file_offset"],
                    "callee_name": sym["name"] if sym else None,
                }
            )
        i += 1

    total_stubs = report["summary"]["entry_points"]
    with_caller = len({e["target_stub"] for e in edges})
    indirect = data.count(b"\xff\x1e", 0, image_end)
    named = len({e["callee_name"] for e in edges if e["callee_name"]})
    return {
        "edges": edges,
        "coverage": {
            "edges_found": len(edges),
            "stubs_total": total_stubs,
            "stubs_with_direct_caller": with_caller,
            "stubs_with_direct_caller_pct": (
                round(100.0 * with_caller / total_stubs, 1) if total_stubs else 0.0
            ),
            "indirect_far_call_sites": indirect,
            "named_callees_hit": named,
            "note": (
                "Most stubs are reached indirectly (FF 1E) or by table dispatch. "
                "A stub absent from these edges is NOT evidence it is unreachable; "
                "this graph is deliberately incomplete."
            ),
        },
    }


def disasm(
    data: bytes,
    report: dict[str, Any],
    index: int,
    limit: int | None,
    syms: dict[tuple[Any, int], dict[str, Any]] | None = None,
) -> str:
    """Disassemble one segment at its correct base, in 16-bit mode.

    Shells out to ndisasm (nasm), matching docs/reference/dsun-exe-re.md's own
    recommendation and the shell-out precedent in verify-install and repro.
    ⚠ 16-bit is not optional: decoding this binary as 32-bit does not error,
    it produces convincing garbage.
    """
    segs = [s for s in report["segments"] if s["index"] == index]
    if not segs:
        raise OvrError(f"no segment with index {index}")
    seg = segs[0]
    if seg["empty"]:
        raise OvrError(f"segment {index} is an empty overlay slot (size 0)")

    body = data[seg["file_start"] : seg["file_end"]]
    try:
        proc = subprocess.run(
            ["ndisasm", "-b", "16", "-o", "0", "-"],
            input=body,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise OvrError("ndisasm not found; install nasm for --disasm") from exc
    if proc.returncode != 0:
        raise OvrError(
            f"ndisasm failed: {proc.stderr.decode(errors='replace').strip()}"
        )

    labels = {e["entry_offset"]: n for n, e in enumerate(seg["entries"])}
    header = [
        f"; segment {index}  file 0x{seg['file_start']:x}..0x{seg['file_end']:x}"
        f"  size 0x{seg['size']:x}  entries {len(seg['entries'])}",
        "; offsets below are segment-local (cs:), matching the entry stubs",
        "",
    ]
    out = list(header)
    count = 0
    for line in proc.stdout.decode(errors="replace").splitlines():
        if limit is not None and count >= limit:
            out.append(f"; ... truncated at {limit} lines (--limit)")
            break
        local = None
        head = line.split(None, 1)[0] if line.strip() else ""
        try:
            local = int(head, 16)
        except ValueError:
            local = None
        if local is not None and local in labels:
            sym = syms.get((index, local)) if syms else None
            out.append("")
            out.append(
                f"; ---- entry[{labels[local]}]  cs:0x{local:04x}"
                f"  file 0x{seg['file_start'] + local:x}"
                + (f"  <{sym['name']}>" if sym else "")
            )
        out.append(line)
        count += 1
    return "\n".join(out)


JAVA_RESERVED = frozenset(
    """
    _ abstract assert boolean break byte case catch char class const continue
    default do double else enum extends false final finally float for goto if
    implements import instanceof int interface long native new null package
    private protected public return short static strictfp super switch
    synchronized this throw throws transient true try void volatile while
    """.split()
)


def java_class_name(output: Path | None, default: str) -> str:
    """Ghidra runs a script only if its class has the name of its file."""
    name = output.stem if output else default
    if not re.fullmatch(r"[A-Za-z_$][\w$]*", name, re.ASCII) or name in JAVA_RESERVED:
        raise OvrError(f"{name!r} is not a valid Java class name")
    return name


def emit_script(script: str, output: Path | None, note: str) -> int:
    """Print a generated Ghidra script, or write it to `output`."""
    if output is None:
        print(script)
        return 0
    try:
        output.write_text(script, encoding="utf-8")
    except OSError as e:
        print(f"ovr-map: {e}", file=sys.stderr)
        return 1
    print(f"wrote {output} ({len(script)} bytes, {note})")
    return 0


def java_string(text: str) -> str:
    """Text as a Java string literal, on one line and all ASCII."""
    out = []
    for c in text.replace("\r", " ").replace("\n", " "):
        if c in '\\"':
            out.append("\\" + c)
        elif " " <= c <= "~":
            out.append(c)
        else:
            units = c.encode("utf-16-be")
            out += [f"\\u{units[i : i + 2].hex()}" for i in range(0, len(units), 2)]
    return '"' + "".join(out) + '"'


GHIDRA_TEMPLATE = """\
// Generated by ovr-map %(version)s. Do not edit by hand; regenerate instead:
//   python3 tools/ovr-map/ovr-map.py <DSUN.EXE> --ghidra -o OvrMap.java
//
// Creates one Ghidra overlay memory block per Borland overlay segment of
// DSUN.EXE, at its correct base, and labels every INT 3Fh entry stub as a
// confirmed function entry.
//
// Why this is needed: Ghidra's MZ loader maps only the resident image (as
// CODE_n blocks). Everything past the FBOV header, which is where the
// overlaid code lives, is not mapped at all. Without this the overlay area
// is simply absent from the program.
//
// Java rather than Python on purpose: Ghidra 12 dropped Jython, and Python
// scripts now require a PyGhidra install (jpype). Java scripts run with no
// extra setup.
//
//@category OpenDS
import java.io.ByteArrayInputStream;
import java.io.File;
import java.nio.file.Files;

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.SegmentedAddressSpace;
import ghidra.program.model.mem.MemoryBlock;

public class %(classname)s extends GhidraScript {

    // segIndex:basePara:size:fileStart   (basePara assigned by ovr-map so the
    // whole overlay area fits inside the 16-bit segment range)
    private static final String SEGMENTS = %(segments)s;

    // segIndex:entryOffset:fileOffset:stubOffset
    private static final String ENTRIES = %(entries)s;

    private static final String SOURCE_EXE = %(source)s;
    private static final int HEADER_SIZE = 0x%(header_size)x;
    // Synthetic base paragraph for the first overlay block. Overlay segments
    // have no fixed load address in the file (the manager pages them in), so
    // any distinct base works as long as segment-local cs: offsets line up,
    // which they do because each block starts at offset 0 of its segment.
    @Override
    public void run() throws Exception {
        // toAddr(String) does not parse seg:off here; go through the segmented
        // space directly, which is what the MZ loader gives us.
        SegmentedAddressSpace space =
            (SegmentedAddressSpace) currentProgram.getAddressFactory().getDefaultAddressSpace();

        byte[] image = loadImage();
        if (image == null) {
            println("ovr-map: no image; aborting");
            return;
        }

        // An overlay block lives in its OWN address space, so addresses inside it
        // must be derived from the block's start, not from the default space.
        // Labelling via space.getAddress(...) silently lands in ram: instead.
        java.util.Map<Integer, Address> startOf = new java.util.HashMap<>();
        int blocks = 0;
        int labels = 0;
        for (String line : SEGMENTS.split(";")) {
            if (line.isEmpty()) {
                continue;
            }
            String[] f = line.split(":");
            int index = Integer.parseInt(f[0]);
            int para = Integer.parseInt(f[1]);
            int size = Integer.parseInt(f[2]);
            int fileStart = Integer.parseInt(f[3]);
            if (size == 0) {
                continue;
            }
            Address at = space.getAddress(para, 0);
            String name = String.format("ovr_%%02d", index);
            byte[] body = new byte[size];
            System.arraycopy(image, fileStart, body, 0, size);
            MemoryBlock blk = currentProgram.getMemory().createInitializedBlock(
                name, at, new ByteArrayInputStream(body), size, monitor, true);
            blk.setComment(String.format(
                "OpenDS overlay segment %%d: file 0x%%x..0x%%x (ovr-map)",
                index, fileStart, fileStart + size));
            startOf.put(index, blk.getStart());
            blocks++;
        }

        for (String line : ENTRIES.split(";")) {
            if (line.isEmpty()) {
                continue;
            }
            String[] f = line.split(":");
            int index = Integer.parseInt(f[0]);
            int entryOffset = Integer.parseInt(f[1]);
            int fileOffset = Integer.parseInt(f[2]);
            int stubOffset = Integer.parseInt(f[3]);

            Address segStart = startOf.get(index);
            if (segStart == null) {
                continue;
            }
            Address entry = segStart.add(entryOffset);
            String label = String.format("ovr%%02d_%%04x", index, entryOffset);
            disassemble(entry);
            createLabel(entry, label, true);
            setEOLComment(entry, String.format(
                "overlay entry: file 0x%%x, stub 0x%%x (ovr-map)", fileOffset, stubOffset));
            labels++;

            // The stub itself lives in the resident image, which the MZ loader
            // did map. Label it too so a caller's far call reads as a name.
            int linear = stubOffset - HEADER_SIZE;
            if (linear > 0) {
                try {
                    Address stub = space.getAddress(linear >> 4, linear & 0xf);
                    createLabel(stub, "stub_" + label, true);
                } catch (Exception e) {
                    // A stub outside any mapped block is not fatal; skip it.
                }
            }
        }

        println(String.format(
            "ovr-map: created %%d overlay blocks, labelled %%d entry points", blocks, labels));
    }

    private byte[] loadImage() throws Exception {
        File f = new File(SOURCE_EXE);
        if (!f.isFile()) {
            f = askFile("Select the DSUN.EXE this map was generated from", "Open");
        }
        if (f == null || !f.isFile()) {
            return null;
        }
        return Files.readAllBytes(f.toPath());
    }
}
"""


def ghidra_script(report: dict[str, Any], classname: str = "OvrMap") -> str:
    """Emit a self-contained Ghidra script that replays the segment map.

    The data is baked in as delimited strings rather than generated statements:
    935 label calls inline would risk Java's 64 KB per-method bytecode limit,
    while a string constant lives in the constant pool.
    """
    # Overlay segments have no fixed load address (the manager pages them in),
    # so assign synthetic bases. They must be consecutive, not a fixed stride:
    # a 0x1000-paragraph stride overflows the 16-bit segment range by segment 57.
    # Start clear of the resident image, then advance by each segment's own size.
    para = _align(report["mz"]["image_end"], 16) // 16 + 0x100
    segs = []
    entries = []
    for seg in report["segments"]:
        base = para
        if not seg["empty"]:
            para += (seg["size"] + 15) // 16
            if para > 0xFFFF:
                raise OvrError(
                    f"overlay layout does not fit the 16-bit segment range "
                    f"(segment {seg['index']} would end at paragraph 0x{para:x})"
                )
        segs.append(f"{seg['index']}:{base}:{seg['size']}:{seg['file_start']}")
        for entry in seg["entries"]:
            entries.append(
                f"{seg['index']}:{entry['entry_offset']}:"
                f"{entry['file_offset']}:{entry['stub_offset']}"
            )

    return GHIDRA_TEMPLATE % {
        "version": report["version"],
        "classname": classname,
        "segments": java_string(";".join(segs)),
        "entries": java_string(";".join(entries)),
        # Absolute: Ghidra runs the script from its own working directory, so a
        # relative path here would not resolve. askFile() is the fallback if the
        # binary has since moved.
        "source": java_string(str(Path(report["file"]).resolve())),
        "header_size": report["mz"]["header_size"],
    }


GHIDRA_RENAME_TEMPLATE = """\
// Generated by ovr-map %(version)s. Do not edit by hand; regenerate instead:
//   python3 tools/ovr-map/ovr-map.py <DSUN.EXE> --ghidra-rename %(syms)s -o OvrRename.java
//
// Applies the curated EXE symbol catalogue (tools/ovr-map/syms/<game>.toml)
// to an imported DSUN.EXE program: creates a function and primary label at
// each catalogue row, with the row's confidence and evidence as an end-of-
// line comment. Run AFTER OvrMap.java in the same session, so the overlay
// blocks (ovr_00, ovr_01, ...) already exist for overlay rows.
//
//@category OpenDS
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.SegmentedAddressSpace;
import ghidra.program.model.listing.Function;
import ghidra.program.model.mem.MemoryBlock;

public class %(classname)s extends GhidraScript {

    // type|a|b|name|confidence|evidence  rows joined by ';'
    // type R: a = file offset (resident image)
    // type O: a = overlay segment index, b = segment-local cs: offset
    private static final String ROWS = %(rows)s;

    private static final int HEADER_SIZE = 0x%(header_size)x;

    @Override
    public void run() throws Exception {
        SegmentedAddressSpace space =
            (SegmentedAddressSpace) currentProgram.getAddressFactory().getDefaultAddressSpace();

        int applied = 0;
        int failed = 0;
        for (String row : ROWS.split(";")) {
            if (row.isEmpty()) {
                continue;
            }
            String[] f = row.split("\\\\|", 6);
            String name = f[3];
            String confidence = f[4];
            String evidence = f[5];
            Address addr;
            try {
                if (f[0].equals("R")) {
                    long off = Long.parseLong(f[1]);
                    int linear = (int) (off - HEADER_SIZE);
                    addr = space.getAddress(linear >> 4, linear & 0xf);
                } else {
                    MemoryBlock blk = currentProgram.getMemory().getBlock(
                        String.format("ovr_%%02d", Integer.parseInt(f[1])));
                    if (blk == null) {
                        println("ovr-rename: no overlay block " + f[1]
                            + "; run OvrMap.java first");
                        return;
                    }
                    addr = blk.getStart().add(Long.parseLong(f[2]));
                }
                disassemble(addr);
                Function fn = createFunction(addr, name);
                if (fn == null) {
                    // An existing conflicting function is not fatal; still label it.
                    createLabel(addr, name, true);
                }
                setEOLComment(addr, String.format(
                    "%%s [%%s] %%s (ovr-map catalogue)", name, confidence, evidence));
                applied++;
            } catch (Exception e) {
                println("ovr-rename: row failed: " + row + " (" + e.getMessage() + ")");
                failed++;
            }
        }
        println(String.format(
            "ovr-rename: applied %%d catalogue rows, %%d failed", applied, failed));
    }
}
"""


def ghidra_rename_script(
    syms: dict[tuple[Any, int], dict[str, Any]],
    header_size: int,
    classname: str,
    syms_name: str,
) -> str:
    """Emit a Ghidra script applying a syms catalogue to the imported program.

    Same bake-data-as-strings pattern as ghidra_script(): the catalogue is
    a constant pool string, not generated statements, and no Java-side TOML
    parsing is needed.
    """

    def clean(text: str) -> str:
        # Field separators must not appear inside a field.
        return str(text).replace("|", "/").replace(";", ",")

    rows = []
    for (seg, off), row in sorted(
        syms.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])
    ):
        kind = "R" if seg == "resident" else "O"
        a = off if seg == "resident" else seg
        b = 0 if seg == "resident" else off
        rows.append(
            f"{kind}|{a}|{b}|{clean(row['name'])}|"
            f"{clean(row.get('confidence', 'provisional'))}|"
            f"{clean(row.get('evidence', ''))}"
        )

    return GHIDRA_RENAME_TEMPLATE % {
        "version": VERSION,
        "classname": classname,
        # This one sits in a comment, where Java still expands \\uXXXX.
        "syms": java_string(syms_name)[1:-1].replace("\\", "/"),
        "rows": java_string(";".join(rows)),
        "header_size": header_size,
    }


def selftest(paths: list[Path]) -> int:
    """Assert the structural invariants against the shipped binaries.

    Corpus-style: skips cleanly when .games/ is absent, matching the Rust
    corpus tests. Lives in the tool rather than a separate suite because the
    Python tools here are single-file and the repo has no Python test harness.
    """
    checked = 0
    failures: list[str] = []
    try:
        selftest_rename_script()
        checked += 1
        print("OK   rename-script generation (row joiner and field count)")
        selftest_bad_headers()
        checked += 1
        print("OK   truncated and malformed headers raise OvrError")
        selftest_synthetic_exe()
        checked += 1
        print("OK   synthetic overlaid EXE maps end to end")
        selftest_command_line()
        checked += 1
        print("OK   command line: one mode, and no flag without effect")
    except AssertionError as e:
        failures.append(str(e))
    for path in paths:
        if not path.is_file():
            print(f"SKIP {path} (not present)")
            continue
        checked += 1
        data = path.read_bytes()
        rep = build(path)
        segs = rep["segments"]
        live = [s for s in segs if not s["empty"]]
        name = path.parent.name

        def check(cond: bool, msg: str) -> None:
            if not cond:
                failures.append(f"{name}: {msg}")

        check(
            data[rep["mz"]["image_end"] : rep["mz"]["image_end"] + 4] == FBOV_SIG,
            "FBOV signature not at the MZ image end",
        )
        check(bool(live), "no non-empty segments parsed")
        check(
            all(s["file_end"] <= len(data) for s in segs),
            "a descriptor's range runs past EOF",
        )
        check(
            all(s["file_start"] >= rep["fbov"]["overlay_base"] for s in segs),
            "a segment starts before the overlay area",
        )
        check(
            all(e["entry_offset"] < s["size"] for s in live for e in s["entries"]),
            "an entry stub points outside its own segment",
        )
        check(
            all(rep["mz"]["image_end"] <= s["file_start"] for s in live),
            "a segment overlaps the resident image",
        )
        ranges = sorted((s["file_start"], s["file_end"]) for s in live)
        check(
            all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])),
            "two segments overlap",
        )
        cov = rep["summary"]["coverage_pct"]
        check(cov > 92.0, f"overlay coverage {cov}% is below the 92% floor")
        # exeinfo segtab: every record's word0 is the target of exactly one
        # MZ relocation at field offset 0, and the exeinfo block carries no
        # other relocation targets (docs/reference/overlay-formats.md section 2).
        segtab = rep["segtab"]
        relocated = parse_relocations(data, rep["mz"])
        exeinfo, segnum = rep["fbov"]["exeinfo"], rep["fbov"]["segnum"]
        word0 = Counter(p for p in relocated if exeinfo <= p < exeinfo + 8 * segnum)
        check(
            len(segtab) == segnum,
            "segtab record count does not match segnum",
        )
        check(
            all(word0[exeinfo + i * 8] == 1 for i in range(segnum)),
            "a segtab record's word0 is not the target of exactly one MZ relocation",
        )
        check(
            sum(word0.values()) == segnum,
            "an MZ relocation targets the exeinfo block outside the word0 fields",
        )
        syms_path = HERE / "syms" / f"{name}.toml"
        if syms_path.is_file():
            try:
                named = load_syms(syms_path, report=rep)
                check(bool(named), f"{syms_path.name} parsed to zero rows")
            except OvrError as e:
                check(False, str(e))
        print(
            f"OK   {path}  segments={len(live)} entries={rep['summary']['entry_points']} "
            f"coverage={cov}%"
        )

    if not checked:
        print("no binaries present; nothing verified")
        return 0
    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    return 1 if failures else 0


def selftest_rename_script() -> None:
    """Regression for the 2026-09-10 pipeline run: the generated rename
    loop must split ROWS on ';' (the row joiner; splitting on '|' crashed
    with ArrayIndexOutOfBounds at f[3]), and every emitted row must carry
    all six fields so f[5] always exists."""

    def check(cond: bool, msg: str) -> None:
        if not cond:
            raise AssertionError(msg)

    sample = {
        ("resident", 0x100): {
            "name": "load_resource",
            "confidence": "verified",
            "evidence": "self-naming string",
        },
        (3, 0x287): {
            "name": "vga_start_cycle",
            "confidence": "verified",
            "evidence": "call-far init site",
        },
    }
    script = ghidra_rename_script(sample, 0x200, "OvrRenameSelftest", "selftest.toml")
    check('ROWS.split(";")' in script, "rename loop must split rows on ';'")
    rows_str = script.split('private static final String ROWS = "', 1)[1].split(
        '";', 1
    )[0]
    check(bool(rows_str), "rename-script ROWS pool is empty")
    for row in rows_str.split(";"):
        check(
            row.count("|") == 5,
            f"rename row lacks six fields: {row!r}",
        )

    # Quotes and backslashes must survive the Java literal intact (#91).
    # The literal grammar used here is also Python's, so read it back.
    evidence = 'calls "foo\\bar"\r\nC:\\users caf\u00e9'
    sample[(3, 0x287)]["evidence"] = evidence
    script = ghidra_rename_script(sample, 0x200, "X", 'C:\\users "x".toml')
    check(script.isascii(), "generated Java must be ASCII")
    check("\\u" not in script.split("*/")[0].split("import")[0], "\\u in a comment")
    literal = script.split("String ROWS = ", 1)[1].split(";\n", 1)[0]
    row = next(r for r in ast.literal_eval(literal).split(";") if r.startswith("O"))
    check(
        row.split("|", 5)[5] == evidence.replace("\r", " ").replace("\n", " "),
        f"evidence changed inside the Java literal: {row!r}",
    )
    source = java_string('C:\\games\\"ds1"\\DSUN.EXE')
    check(
        ast.literal_eval(source) == 'C:\\games\\"ds1"\\DSUN.EXE',
        f"path changed inside the Java literal: {source}",
    )


def selftest_bad_headers() -> None:
    """Truncated or nonsensical inputs raise OvrError, never struct.error."""

    def refuses(what: str, fn, *args) -> None:
        try:
            fn(*args)
        except OvrError:
            return
        raise AssertionError(f"accepted: {what}")

    def mz(cblp: int, cp: int, body: bytes = b"") -> bytes:
        head = b"MZ" + struct.pack("<4H", cblp, cp, 0, 2)
        return head.ljust(0x20, b"\0") + body

    refuses("a bare MZ signature", parse_mz, b"MZ")
    refuses("zero pages", parse_mz, mz(5, 0))
    refuses("a last page over 512 bytes", parse_mz, mz(600, 1, bytes(600)))
    refuses("an image past the end of the file", parse_mz, mz(0, 9))
    if parse_mz(mz(512, 1, bytes(0x1E0)))["image_end"] != 512:
        raise AssertionError("a full last page may be written as 512")
    good = mz(0x20, 1)
    if parse_mz(good)["image_end"] != 0x20:
        raise AssertionError("a well-formed MZ header must still parse")
    refuses("a cut-off FBOV header", parse_fbov, good + b"FBOV\0\0", 0x20)
    refuses("a segment table past the end", parse_segtab, bytes(64), 0x20, 0xFFFFFFFF)
    report = {"file_size": 0x100, "mz": {"image_end": 0x80}}
    refuses("a negative offset", verify, report, -1)
    refuses("an offset past the end", verify, report, 0x100)


def synthetic_exe() -> bytes:
    """A 0x118-byte overlaid MZ: two live segments and an empty one.

    Segment 0's second stub has entry offset 0, which makes it
    byte-identical to a descriptor prefix (see parse_table).
    """
    b = bytearray(0x118)
    b[0:2] = b"MZ"
    struct.pack_into("<4H", b, 2, 0xE0, 1, 3, 4)  # image ends 0xE0, header 0x40
    struct.pack_into("<H", b, 0x18, 0x1C)
    # Relocated words: both segment-table paragraphs and one far call.
    for i, target in enumerate((0x40, 0x48, 0x55)):
        struct.pack_into("<HH", b, 0x1C + 4 * i, target - 0x40, 0)
    struct.pack_into("<8H", b, 0x40, 0x10, 0x100, 1, 0, 0x11, 0x80, 3, 0)
    # A far call to the first stub, and the same bytes unrelocated.
    b[0x52:0x57] = b[0x58:0x5D] = b"\x9a" + struct.pack("<HH", 0x80 - 0x40, 0)
    for pos, payload, size, relocs, stubs in (
        (0x60, 0x00, 0x10, 4, (4, 0)),
        (0x90, 0x20, 0x08, 0, (0,)),
        (0xC0, 0x28, 0x00, 0, ()),
    ):
        struct.pack_into("<4sIHHI", b, pos, DESC_SIG, payload, size, relocs, len(stubs))
        for k, entry in enumerate(stubs):
            at = pos + DESC_SIZE + STUB_SIZE * k
            struct.pack_into("<2sHB", b, at, b"\xcd\x3f", entry, 0)
    struct.pack_into("<4sIII", b, 0xE0, FBOV_SIG, 0x28, 0x40, 2)
    return bytes(b)


def selftest_synthetic_exe() -> None:
    """The whole parse on synthetic_exe(), so CI covers it without games."""

    def check(got: Any, want: Any, what: str) -> None:
        if got != want:
            raise AssertionError(f"synthetic EXE, {what}: got {got!r}, want {want!r}")

    data = synthetic_exe()
    with tempfile.TemporaryDirectory(prefix="ovr-map-selftest-") as tmp:
        exe = Path(tmp) / "DSUN.EXE"
        exe.write_bytes(data)
        rep = build(exe)
        broken = bytearray(data)
        broken[0x85] = 0x90  # the second stub's INT 3Fh
        exe.write_bytes(broken)
        try:
            build(exe)
        except OvrError as e:
            check("malformed stub 1" in str(e), True, "malformed stub message")
        else:
            raise AssertionError("synthetic EXE: a malformed stub was accepted")

    check(rep["mz"]["image_end"], 0xE0, "image end")
    check(rep["fbov"]["overlay_base"], 0xF0, "overlay base")
    check(
        [tuple(r.values()) for r in rep["segtab"]],
        [(0x10, 0x100, 1, 0), (0x11, 0x80, 3, 0)],
        "segment table",
    )
    check(
        [
            (s["file_start"], s["file_end"], s["relocation_count"], s["empty"])
            for s in rep["segments"]
        ],
        [(0xF0, 0x100, 4, False), (0x110, 0x118, 0, False), (0x118, 0x118, 0, True)],
        "segments",
    )
    check(
        [[e["file_offset"] for e in s["entries"]] for s in rep["segments"]],
        [[0xF4, 0xF0], [0x110], []],
        "entry points",
    )
    check(rep["summary"]["segments"], 2, "live segment count")
    check(rep["summary"]["coverage_pct"], 60.0, "coverage")

    for offset, region in (
        (0x50, "resident"),
        (0xE4, "fbov_header"),
        (0xF6, "overlay_segment"),
        (0x108, "overlay_padding"),
    ):
        check(verify(rep, offset)["region"], region, f"region of 0x{offset:x}")
    syms = {(0, 4): {"name": "draw_map", "confidence": "verified"}}
    hit = verify(rep, 0xF4, syms)
    check((hit["is_entry_point"], hit["name"]), (True, "draw_map"), "named entry")
    check(verify(rep, 0xF6)["distance_from_entry"], 2, "distance from the entry")

    graph = callgraph(data, rep, syms)
    check(
        [(e["call_site"], e["target_stub"], e["callee_name"]) for e in graph["edges"]],
        [(0x52, 0x80, "draw_map")],
        "far calls (only the relocated one counts)",
    )


def selftest_command_line() -> None:
    """Flags that do not go together, --limit and the written scripts (#167)."""

    def check(cond: bool, msg: str) -> None:
        if not cond:
            raise AssertionError(f"command line, {msg}")

    with tempfile.TemporaryDirectory(prefix="ovr-map-selftest-") as tmp:
        exe = Path(tmp) / "DSUN.EXE"
        exe.write_bytes(synthetic_exe())
        syms = Path(tmp) / "syms.toml"
        syms.write_text('[[function]]\nname = "f"\nsegment = 0\noffset = 4\n')

        def run(*argv: object) -> tuple[int, str, str]:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    rc = main([str(exe), *map(str, argv)])
                except SystemExit as e:
                    rc = int(e.code or 0)
            return rc, out.getvalue(), err.getvalue()

        rename = ("--ghidra-rename", syms)
        for argv in (
            ("--disasm", 0, "--callgraph"),
            ("--verify", "0xF4", "--ghidra"),
            ("--ghidra", *rename),
            ("--ghidra", "--json"),
            (*rename, "--json"),
            ("--disasm", 0, "--json"),
            ("--callgraph", "--limit", 3),
            ("--json", "-o", Path(tmp) / "map.json"),
            ("--ghidra", "--syms", syms),
            ("--disasm", 0, "--limit", -1),
        ):
            rc, out, _ = run(*argv)
            check(rc == 2 and not out, f"{argv} must be refused: {rc}")
        for argv in (
            ("--json",),
            ("--callgraph", "--json", "--syms", syms),
            ("--verify", "0xF4", "--json", "--syms", syms),
        ):
            rc, out, err = run(*argv)
            check(rc == 0 and bool(json.loads(out)), f"{argv}: {rc} {err}")

        listing = b"00000000  90  nop\n00000001  90  nop\n00000002  90  nop\n"
        done = subprocess.CompletedProcess([], 0, listing, b"")
        with unittest.mock.patch.object(subprocess, "run", return_value=done):
            for limit in range(5):
                _, out, _ = run("--disasm", 0, "--limit", limit)
                check(out.count("nop") == min(limit, 3), f"--limit {limit}: {out}")
                check(("truncated" in out) == (limit < 3), f"--limit {limit}: {out}")

        for mode in (("--ghidra",), rename):
            for bad in (
                "class.java",
                "null.java",
                "_.java",
                "1x.java",
                "Caf\u00e9.java",
            ):
                path = Path(tmp) / bad
                rc, _, err = run(*mode, "-o", path)
                check(rc == 2 and "Java class name" in err, f"{mode} {bad}: {rc}")
                check(not path.exists(), f"{bad} was written")
            rc, _, err = run(*mode, "-o", Path(tmp) / "no" / "Map.java")
            check(rc == 1 and err.startswith("ovr-map: "), f"{mode}: {rc} {err}")
            path = Path(tmp) / "Map1.java"
            rc, out, _ = run(*mode, "-o", path)
            check(rc == 0 and "class Map1" in path.read_text(), f"{mode}: {out}")


def human(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        f"{report['file']}  ({report['file_size']} bytes)",
        (
            f"  MZ image ends   0x{report['mz']['image_end']:x}"
            f"   header 0x{report['mz']['header_size']:x}"
            f"   relocations {report['mz']['relocation_count']}"
        ),
        f"  overlay base    0x{report['fbov']['overlay_base']:x}   ovrsize {report['fbov']['ovrsize']}",
        f"  descriptor tbl  0x{report['table_start']:x}",
        "",
        f"  segments        {s['segments']}  ({s['empty_records']} empty records skipped)",
        f"  entry points    {s['entry_points']}",
        f"  overlaid        {s['overlaid_bytes']} bytes ({s['overlaid_bytes'] / 1024:.0f} KB)",
        f"  area covered    {s['coverage_pct']}%",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="ovr-map",
        description="Map the Borland overlay structure of a Dark Sun DSUN.EXE.",
    )
    ap.add_argument("exe", type=Path, nargs="?", help="path to DSUN.EXE")
    ap.add_argument("--json", action="store_true", help="emit the full map as JSON")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--verify",
        metavar="OFFSET",
        help="report what lives at a file offset (accepts 0x hex)",
    )
    mode.add_argument(
        "--disasm",
        metavar="SEG",
        type=int,
        help="disassemble segment SEG at its correct base, 16-bit, entries labelled",
    )
    ap.add_argument(
        "--limit", metavar="N", type=int, help="cap --disasm output at N lines"
    )
    mode.add_argument(
        "--callgraph",
        action="store_true",
        help="far-call edges targeting entry stubs (deliberately incomplete; reports coverage)",
    )
    ap.add_argument(
        "--syms",
        metavar="FILE",
        type=Path,
        help="curated symbol catalogue (tools/ovr-map/syms/<game>.toml); "
        "names render in --disasm, --callgraph and --verify",
    )
    mode.add_argument(
        "--ghidra-rename",
        metavar="SYMS",
        type=Path,
        help="emit a Ghidra script applying catalogue SYMS to the imported "
        "program (run after the --ghidra script in the same session)",
    )
    mode.add_argument(
        "--selftest",
        action="store_true",
        help="assert structural invariants against .games/ds1 and .games/ds2, skipping if absent",
    )
    mode.add_argument(
        "--ghidra",
        action="store_true",
        help="emit a Ghidra script that recreates the overlay blocks and labels entries",
    )
    ap.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        type=Path,
        help="write --ghidra or --ghidra-rename output to FILE (class name "
        "follows the stem)",
    )
    ap.add_argument("--version", action="version", version=f"ovr-map {VERSION}")
    args = ap.parse_args(argv)

    if args.selftest:
        repo = HERE.parents[1]
        return selftest([repo / ".games" / g / "DSUN.EXE" for g in ("ds1", "ds2")])

    if args.exe is None:
        ap.error("exe is required unless --selftest is given")

    offset_mode, disasm_mode = args.verify is not None, args.disasm is not None
    rename_mode = args.ghidra_rename is not None
    for flag, given, useful in (
        ("--limit", args.limit is not None, disasm_mode),
        ("--output", args.output is not None, args.ghidra or rename_mode),
        (
            "--syms",
            args.syms is not None,
            offset_mode or disasm_mode or args.callgraph,
        ),
        ("--json", args.json, not (disasm_mode or args.ghidra or rename_mode)),
    ):
        if given and not useful:
            ap.error(f"{flag} has no effect here; see --help")
    if args.limit is not None and args.limit < 0:
        ap.error("--limit must be at least 0")

    if not args.exe.is_file():
        print(f"ovr-map: no such file: {args.exe}", file=sys.stderr)
        return 2

    try:
        report = build(args.exe)
    except (OvrError, OSError) as e:
        print(f"ovr-map: {e}", file=sys.stderr)
        return 1

    syms: dict[tuple[Any, int], dict[str, Any]] | None = None
    if args.syms is not None:
        if not args.syms.is_file():
            print(f"ovr-map: no such symbol catalogue: {args.syms}", file=sys.stderr)
            return 2
        try:
            # Load against the parsed map so catalogue typos fail loudly.
            syms = load_syms(args.syms, report=report)
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 1

    if args.verify is not None:
        try:
            offset = int(args.verify, 0)
        except ValueError:
            print(f"ovr-map: bad offset: {args.verify}", file=sys.stderr)
            return 2
        try:
            print(json.dumps(verify(report, offset, syms), indent=2))
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 1
        return 0

    if args.disasm is not None:
        try:
            print(disasm(args.exe.read_bytes(), report, args.disasm, args.limit, syms))
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 1
        return 0

    if args.ghidra:
        try:
            classname = java_class_name(args.output, "OvrMap")
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 2
        script = ghidra_script(report, classname)
        return emit_script(script, args.output, f"class {classname}")

    if args.ghidra_rename is not None:
        if not args.ghidra_rename.is_file():
            print(
                f"ovr-map: no such symbol catalogue: {args.ghidra_rename}",
                file=sys.stderr,
            )
            return 2
        try:
            classname = java_class_name(args.output, "OvrRename")
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 2
        try:
            catalogue = load_syms(args.ghidra_rename, report=report)
        except OvrError as e:
            print(f"ovr-map: {e}", file=sys.stderr)
            return 1
        script = ghidra_rename_script(
            catalogue,
            report["mz"]["header_size"],
            classname,
            args.ghidra_rename.name,
        )
        note = f"class {classname}, {len(catalogue)} rows"
        return emit_script(script, args.output, note)

    if args.callgraph:
        graph = callgraph(args.exe.read_bytes(), report, syms)
        if args.json:
            print(json.dumps(graph, indent=2))
        else:
            cov = graph["coverage"]
            print(f"far-call edges targeting entry stubs: {cov['edges_found']}")
            print(
                f"stubs with a direct caller: {cov['stubs_with_direct_caller']}"
                f" / {cov['stubs_total']} ({cov['stubs_with_direct_caller_pct']}%)"
            )
            print(f"indirect far-call sites (FF 1E): {cov['indirect_far_call_sites']}")
            if syms:
                print(f"named callees hit: {cov['named_callees_hit']}")
            print(f"\n{cov['note']}")
        return 0

    print(json.dumps(report, indent=2) if args.json else human(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
