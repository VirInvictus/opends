#!/usr/bin/env python3
"""dialog-extract: pull GPL inline strings and text-id references
from a GFF file as JSON.

v0.3.0 adds a `dialog_tree` field per chunk: a CFG-aware
structured tree that groups strings by their containing basic
block, threads observed speaker-state through the walk, and
synthesizes branches (`if` / `ifcompare`) and loops (`while`)
as nested children. Built on top of gpl-disasm v0.3.1's `cfg`
field. Use case: read the actual dialog flow, see what choices
lead where, locate a particular line within a particular branch
of the script. v0.2.0's flat `strings` list is preserved
unchanged (back-compat).

v0.2.0 consumes `gpl-disasm --json` (gpl-disasm v0.2.0+) instead
of doing a heuristic byte scan. The disassembler decodes each
instruction's parameters in full, so we no longer need to guess
where strings live; we just walk the instruction list and pluck
out string-bearing parameters.

Strings appear in two forms:

1. **Inline literals** — `Expression::ImmediateString` in the
   disassembly. Decoded directly via the 7-bit packed-string
   decoder. These were the v0.1.0 path (with a heuristic prefix
   match).
2. **Text-id references** — `Expression::Variable` with
   `var_kind == "gstring" | "lstring"`. The id resolves against
   `TEXT` chunks in a sibling GFF (typically RESOURCE.GFF for
   global strings). v0.1.0 could not see these at all. Use
   `--text-source <RESOURCE.GFF>` to resolve them.

Output per chunk: chunk metadata, the flat `strings` list, and
a `dialog_tree` list (one subtree per entry point).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()

# Opcodes that consume one or more parameters likely to be a
# string (literal or text-id). From docs/reference/gpl-opcodes.md.
STRING_OPCODES = {
    0x2C: "gpl log",  # one packed string (no param)
    0x42: "gpl input string",  # 1 param (the prompt)
    0x48: "gpl menu",  # menu name + entry text on each entry
    0x4F: "gpl print string",  # 2 params (style, text)
    0x5A: "gpl string compare",  # 2 params (one is a string)
    0x0A: "gpl string copy",  # 2 params (src, dst)
}

# var_kind values that refer to a text-id (resolvable against
# TEXT chunks in a source GFF).
TEXT_VAR_KINDS = {"gstring", "lstring"}

# GSTRING refs resolve against the `--text-source` GFF (typically
# RESOURCE.GFF). LSTRING refs are 1 of 10 runtime "local string"
# slots (`MAXLSTRINGS = 10` per libgff `include/gff/str.h`)
# populated by `gpl_string_copy` (0x0A) writes inside each chunk;
# v0.4.0 tracks those writes path-by-path and resolves reads to
# the most-recently-written source on the active path.

# A chunk file name without its suffix: "GPL-7", or "GPL--1" for a
# negative id.
CHUNK_STEM = re.compile(r"(.+?)-(-?[0-9]+)")

# Opcode that writes into an LSTR variable: `gpl_string_copy`
# (0x0A). `param[0]` is the destination (LSTR variable),
# `param[1]` is the source (inline literal in 96-97% of corpus
# occurrences, occasionally a chained variable read). Empirically
# confirmed during v0.4.0 RE; see `patchnotes.md` for the survey.
LSTR_WRITER_OPCODE = 0x0A

# Min printable characters for a decoded inline string to count.
# 7-bit packed strings shorter than this are usually garbage from
# a misaligned read; keep the same threshold as v0.1.0.
MIN_STRING_LEN = 3

# Opcodes that mutate the engine's "speaker" state. We track them
# during the dialog-tree walk so each line is annotated with the
# observed snapshot of which named-NPC slot was last set. NOT a
# claim about who's actually speaking — just the engine context
# the runtime carries forward. Expand this map as more speaker-
# mutating opcodes are identified.
SPEAKER_OPCODES = {
    0x41: "other",  # gpl setother
    0x49: "thing",  # gpl setthing
}

# Max depth of nested branches in a single dialog tree. Practical
# DS scripts nest 5-6 levels deep at most. The limit guards against
# pathological CFGs (none observed in the corpus).
MAX_TREE_DEPTH = 32


def locate_binary(name: str, hint: str | None) -> str | None:
    """The explicit path, else the newer workspace build, else $PATH.

    An explicit path that does not exist is an error, not a reason to
    run some other build.
    """
    if hint is not None:
        return shutil.which(hint)
    target = HERE.parent.parent / "target"
    built = [target / p / name for p in ("release", "debug")]
    built = [p for p in built if p.is_file()]
    if built:
        return str(max(built, key=lambda p: p.stat().st_mtime))
    return shutil.which(name)


def missing_binary(name: str, hint: str | None) -> int:
    """Report a binary `locate_binary` could not find."""
    if hint is not None:
        print(f"error: --{name} {hint}: not an executable", file=sys.stderr)
    else:
        crate = "gff-edit" if name == "gff-cat" else name
        print(
            f"error: {name} not found in target/release, target/debug or $PATH "
            f"(build it: cargo build -p {crate}, or pass --{name} <path>)",
            file=sys.stderr,
        )
    return 2


def run_gpl_disasm(file: Path, gpl_disasm: str, tmpdir: Path) -> list[dict]:
    """Shell out to `gpl-disasm --all -o tmpdir --json` and load
    every emitted JSON file. Each file describes one GPL/MAS
    chunk. Returns a list of `(chunk_kind, chunk_id, DisasmResult)`."""
    result = subprocess.run(
        [gpl_disasm, "--all", "-o", str(tmpdir), "--json", "--", str(file)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"gpl-disasm failed (exit {result.returncode}): {result.stderr.strip()}"
        )
    out: list[dict] = []
    for p in sorted(tmpdir.iterdir()):
        if p.suffix != ".json":
            continue
        named = CHUNK_STEM.fullmatch(p.stem)
        if not named:
            continue
        kind_prefix, id_str = named.groups()
        # FOURCC restore: gpl-disasm strips the trailing space.
        kind_full = (kind_prefix + " ") if len(kind_prefix) == 3 else kind_prefix
        try:
            disasm = json.loads(p.read_text(encoding="utf-8"))
        except ValueError as e:
            raise RuntimeError(f"gpl-disasm wrote bad JSON in {p.name}: {e}") from None
        out.append(
            {
                "chunk_kind": kind_full,
                "chunk_id": int(id_str),
                "disasm": disasm,
            }
        )
    return out


def load_text_chunks(resource_gff: Path, gff_cat: str) -> dict[int, str]:
    """Pre-load every TEXT chunk from `resource_gff` into a
    `{id: text}` dict. TEXT chunks are short (a single string +
    trailing `\\r\\n`); strip the CRLF for clean JSON output."""
    texts: dict[int, str] = {}
    with tempfile.TemporaryDirectory(prefix="dialog-extract-text-") as tmpdir:
        result = subprocess.run(
            [gff_cat, "extract", "--all", "-o", tmpdir, "--", str(resource_gff)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"gff-cat failed (exit {result.returncode}): {result.stderr.strip()}"
            )
        for p in sorted(Path(tmpdir).iterdir()):
            named = CHUNK_STEM.fullmatch(p.stem)
            if not named or named[1] != "TEXT":
                continue
            raw = p.read_bytes()
            # Trailing CRLF is the chunk terminator; strip and
            # normalise any internal CRLF to LF for JSON cleanliness.
            text = raw.rstrip(b"\r\n").decode("latin-1", errors="replace")
            text = text.replace("\r\n", "\n")
            texts[int(named[2])] = text
    return texts


def extract_strings_from_instruction(
    instr: dict,
    text_chunks: dict[int, str] | None,
    lstr_state: dict[int, dict] | None = None,
) -> list[dict]:
    """Walk the params of one Instruction and emit one string
    record per string-bearing parameter.

    `lstr_state` is the path-local LSTR-slot snapshot at this
    instruction. When set, LSTRING reads in string-bearing
    opcodes resolve against it; when None (e.g. flat-list mode
    that doesn't simulate a CFG walk), LSTRING reads stay
    unresolved with the v0.3.0 shape.
    """
    out: list[dict] = []
    opcode = instr.get("opcode", 0)
    if opcode not in STRING_OPCODES:
        return out
    op_name = STRING_OPCODES[opcode]
    params = instr.get("params", []) or []
    for idx, param in enumerate(params):
        # `gpl_string_copy` (0x0A) has param[0] = LSTR destination
        # (a write target, not a string-bearing read) and
        # param[1] = the source string. v0.3.0 emitted the
        # destination as an "unresolved LSTRING ref"; skip it.
        if opcode == LSTR_WRITER_OPCODE and idx == 0:
            continue
        for tok in param:
            kind = tok.get("kind")
            if kind == "immediate_string":
                value = tok.get("value", "")
                if (
                    len(value.strip()) < MIN_STRING_LEN
                    and tok.get("sub_type") == "compressed"
                ):
                    continue
                out.append(
                    {
                        "offset": instr["offset"],
                        "opcode": opcode,
                        "opcode_name": op_name,
                        "source": "inline",
                        "sub_type": tok.get("sub_type"),
                        "value": value,
                    }
                )
            elif kind == "variable" and tok.get("var_kind") in TEXT_VAR_KINDS:
                var_kind = tok["var_kind"]
                text_id = tok["id"]
                record: dict = {
                    "offset": instr["offset"],
                    "opcode": opcode,
                    "opcode_name": op_name,
                    "source": f"text:{var_kind}",
                    "text_id": text_id,
                }
                resolved_value: str | None = None
                if var_kind == "gstring":
                    if text_chunks is not None and text_id in text_chunks:
                        resolved_value = text_chunks[text_id]
                elif var_kind == "lstring":
                    resolved_value = _resolve_lstr_read(
                        text_id, lstr_state, text_chunks
                    )
                if resolved_value is not None:
                    record["value"] = resolved_value
                else:
                    record["value"] = None
                    record["unresolved"] = True
                out.append(record)
    return out


def _resolve_lstr_read(
    lstr_id: int,
    lstr_state: dict[int, dict] | None,
    text_chunks: dict[int, str] | None,
    _seen: set[int] | None = None,
) -> str | None:
    """Resolve one LSTR slot read against the path-local
    `lstr_state` snapshot. Returns the source string when it can
    be determined statically, else None.

    Handles three source kinds recorded by `_update_lstr_state`:

    - `inline`: the slot was written from an `immediate_string`.
    - `gstring`: the slot was written from a GSTRING variable;
      recurse into `text_chunks` if a text source was supplied.
    - `lstring`: the slot was written from another LSTR slot
      (chained); recurse with cycle protection.

    Anything else (computed-from-record, accumulator, etc.) is
    unresolvable today.
    """
    if lstr_state is None:
        return None
    record = lstr_state.get(lstr_id)
    if record is None:
        return None
    kind = record.get("kind")
    if kind == "inline":
        return record.get("value")
    if kind == "gstring":
        text_id = record.get("text_id")
        if text_id is None or text_chunks is None:
            return None
        return text_chunks.get(text_id)
    if kind == "lstring":
        chained_id = record.get("source_id")
        if chained_id is None:
            return None
        seen = _seen if _seen is not None else set()
        if chained_id in seen:
            return None
        seen.add(chained_id)
        return _resolve_lstr_read(chained_id, lstr_state, text_chunks, seen)
    return None


def _update_lstr_state(instr: dict, lstr_state: dict[int, dict]) -> None:
    """Mutate `lstr_state` in place when `instr` writes to an LSTR
    slot. Recognises `gpl_string_copy` (0x0A) with `param[0]` = LSTR
    variable. Sources are classified into:

    - `inline`: param[1] is an `immediate_string`. The literal value
      is captured for direct resolution.
    - `gstring`: param[1] is a `gstring` variable; the text id is
      captured for later resolution against `text_chunks`.
    - `lstring`: param[1] is another `lstring` variable; the source
      slot id is captured for chained resolution.
    - `computed`: anything else (accumulator math, complex record
      access, etc.). Recorded so the slot doesn't silently fall back
      to an older value; reads resolve to `None` (unresolved).
    """
    if instr.get("opcode") != LSTR_WRITER_OPCODE:
        return
    params = instr.get("params") or []
    if len(params) < 2:
        return
    dst = params[0]
    src = params[1]
    if len(dst) != 1:
        return
    dst_tok = dst[0]
    if dst_tok.get("kind") != "variable" or dst_tok.get("var_kind") != "lstring":
        return
    lstr_id = dst_tok.get("id")
    if lstr_id is None:
        return
    record: dict = {"kind": "computed", "src_offset": instr.get("offset")}
    if len(src) == 1:
        s0 = src[0]
        s_kind = s0.get("kind")
        if s_kind == "immediate_string":
            record = {
                "kind": "inline",
                "value": s0.get("value", ""),
                "sub_type": s0.get("sub_type"),
                "src_offset": instr.get("offset"),
            }
        elif s_kind == "variable" and s0.get("var_kind") == "gstring":
            record = {
                "kind": "gstring",
                "text_id": s0.get("id"),
                "src_offset": instr.get("offset"),
            }
        elif s_kind == "variable" and s0.get("var_kind") == "lstring":
            record = {
                "kind": "lstring",
                "source_id": s0.get("id"),
                "src_offset": instr.get("offset"),
            }
    lstr_state[lstr_id] = record


def _last_instruction_in_block(
    block: dict, instr_by_offset: dict[int, dict]
) -> dict | None:
    """Return the highest-offset instruction inside `block`'s
    [start_offset, end_offset) range, or None if the block is empty."""
    best: dict | None = None
    for off in range(block["start_offset"], block["end_offset"]):
        if off in instr_by_offset:
            best = instr_by_offset[off]
    return best


def _format_param(param: list[dict]) -> str:
    """Light-weight string rendering of a single parameter
    (list of Expression tokens) for ifcompare case values etc.
    Mirrors gpl-disasm's `write_param_tokens` for common cases."""
    out: list[str] = []
    prev_was_value = False
    for tok in param:
        kind = tok.get("kind")
        is_open = kind == "open_paren"
        is_close = kind == "close_paren"
        is_op = kind == "binary_op"
        if prev_was_value and not is_close and not is_op:
            out.append(" ")
        if kind == "immediate14":
            out.append(str(tok["value"]))
        elif kind == "immediate_byte":
            out.append(f"{tok['value']}i8")
        elif kind == "immediate_big_num":
            out.append(f"{tok['value']}i32")
        elif kind == "immediate_name":
            out.append(f"NAME({tok['value']})")
        elif kind == "immediate_string":
            sub = tok.get("sub_type")
            if sub == "introduce":
                out.append("INTRODUCE")
            elif sub == "uncompressed":
                out.append("UNCOMPRESSED")
            else:
                out.append(f'"{tok.get("value", "")}"')
        elif kind == "variable":
            short = {
                "accm": "ACCUM",
                "lstring": "LSTR",
                "lnum": "LNUM",
                "lbyte": "LBYTE",
                "lname": "LNAME",
                "lbignum": "LBIGNUM",
                "gstring": "GSTR",
                "gnum": "GNUM",
                "gbyte": "GBYTE",
                "gname": "GNAME",
                "gbignum": "GBIGNUM",
                "gflag": "GF",
                "lflag": "LF",
            }.get(tok.get("var_kind", ""), tok.get("var_kind", "?").upper())
            suffix = "+" if tok.get("extended") else ""
            out.append(f"{short}{suffix}[{tok.get('id')}]")
        elif kind == "binary_op":
            out.append(f" {tok.get('op', '?')} ")
        elif kind == "open_paren":
            out.append("(")
        elif kind == "close_paren":
            out.append(")")
        else:
            out.append(f"<{kind}?>")
        prev_was_value = not is_open and not is_op
    return "".join(out)


def _extract_gpl_ref(
    instr: dict,
    labels: dict[str, str],
) -> dict | None:
    """Return a gpl_refs entry for `local sub` (0x13) and
    `global sub` (0x14) instructions, else None."""
    opcode = instr.get("opcode", 0)
    if opcode == 0x13:
        params = instr.get("params") or []
        if not params:
            return None
        target = _literal_target(params[0])
        if target is None:
            return None
        return {
            "kind": "local_sub",
            "at": instr["offset"],
            "target": target,
            "target_label": labels.get(str(target)),
        }
    if opcode == 0x14:
        params = instr.get("params") or []
        if len(params) < 2:
            return None
        target = _literal_target(params[0])
        file_id = _literal_target(params[1])
        if target is None or file_id is None:
            return None
        return {
            "kind": "global_sub",
            "at": instr["offset"],
            "target": target,
            "file_id": file_id,
        }
    return None


def _literal_target(param: list[dict]) -> int | None:
    """Extract a literal integer from a single-token immediate
    param. Returns None for compound expressions, variables, etc."""
    if len(param) != 1:
        return None
    tok = param[0]
    if tok.get("kind") in ("immediate14", "immediate_byte", "immediate_big_num"):
        return int(tok["value"])
    return None


def _update_speaker_state(instr: dict, state: dict[str, str | None]) -> None:
    """Mutate `state` in place to reflect a speaker-setter opcode.
    For unrecognised opcodes the state is unchanged."""
    opcode = instr.get("opcode", 0)
    slot = SPEAKER_OPCODES.get(opcode)
    if slot is None:
        return
    params = instr.get("params") or []
    if not params:
        return
    state[slot] = _format_param(params[0])


def _walk_tree(
    cur: int | None,
    blocks: dict[int, dict],
    instr_by_offset: dict[int, dict],
    labels: dict[str, str],
    text_chunks: dict[int, str] | None,
    speaker_state: dict[str, str | None],
    lstr_state: dict[int, dict],
    visited: set[int],
    stop_at: int | None,
    depth: int,
    chunks_by_kind_id: dict[tuple[str, int], dict] | None = None,
    chunk_kind: str | None = None,
    chunk_id: int | None = None,
    cross_chunk_visited: set[tuple[str, int]] | None = None,
) -> list[dict]:
    """Walk forward from `cur` through CFG blocks. Stops at
    `stop_at`, terminators (Return/ExitScript), previously-visited
    blocks (emits a `revisit` marker), or off-graph offsets. The
    returned list contains one node per visited block; each block
    node may have a synthesized `if` / `ifcompare` / `loop` / `goto`
    child describing its terminator.

    `lstr_state` carries per-path LSTR slot assignments
    (`{id: {"kind": "inline"|"gstring"|"lstring"|"computed", ...}}`)
    accumulated along the walk. At branch points each path gets a
    `dict(lstr_state)` shallow copy; updates from
    `gpl_string_copy` writes are local to that path.

    If `chunks_by_kind_id` is set, `gpl global sub` call sites
    inside each block expand inline as a `cross_chunk_call`
    subtree under the block's `children`. `cross_chunk_visited`
    is the chunk-level cycle guard (set of `(kind, id)` already
    on the active call chain)."""
    if depth > MAX_TREE_DEPTH:
        return [{"kind": "depth_cut", "at": cur}]
    nodes: list[dict] = []
    while cur is not None:
        if stop_at is not None and cur == stop_at:
            break
        if cur in visited:
            nodes.append(
                {
                    "kind": "revisit",
                    "target": cur,
                    "target_label": labels.get(str(cur)),
                }
            )
            break
        if cur not in blocks:
            break
        visited.add(cur)
        block = blocks[cur]
        block_node = {
            "kind": "block",
            "offset": cur,
            "label": labels.get(str(cur)),
            "speaker_state_entry": dict(speaker_state),
            "lstr_state_entry": dict(lstr_state),
            "lines": [],
            "gpl_refs": [],
            "terminator": block["terminator"],
            "children": [],
        }
        # Walk this block's instructions: collect strings, refs,
        # and mutate speaker_state + lstr_state in order. Updates
        # are applied AFTER string extraction at each instruction
        # so a `gpl_string_copy` write inside a block doesn't
        # retroactively resolve its own destination as a "read".
        for off in range(block["start_offset"], block["end_offset"]):
            instr = instr_by_offset.get(off)
            if instr is None:
                continue
            for s in extract_strings_from_instruction(instr, text_chunks, lstr_state):
                s["speaker_state"] = dict(speaker_state)
                block_node["lines"].append(s)
            ref = _extract_gpl_ref(instr, labels)
            if ref is not None:
                block_node["gpl_refs"].append(ref)
            _update_speaker_state(instr, speaker_state)
            _update_lstr_state(instr, lstr_state)
        # Cross-chunk expansion (inter-chunk walking): for every
        # `global sub` ref in this block, inline the callee's
        # subtree under the block's children. The current path's
        # LSTR state is passed through (the engine LSTR table is
        # global; callees see what the caller has set up).
        if chunks_by_kind_id is not None:
            for ref in block_node["gpl_refs"]:
                if ref.get("kind") != "global_sub":
                    continue
                callee_subtree = _expand_cross_chunk_call(
                    ref,
                    blocks,
                    instr_by_offset,
                    labels,
                    text_chunks,
                    speaker_state,
                    lstr_state,
                    chunks_by_kind_id,
                    chunk_id,
                    cross_chunk_visited,
                    depth,
                )
                if callee_subtree is not None:
                    block_node["children"].append(callee_subtree)
        nodes.append(block_node)

        term = block["terminator"]
        succ = block.get("successors") or []
        last_instr = _last_instruction_in_block(block, instr_by_offset)
        last_at = last_instr["offset"] if last_instr else cur
        last_opcode = last_instr.get("opcode", 0) if last_instr else 0

        if term in ("Return", "ExitScript"):
            cur = None
        elif term == "Conditional":
            taken = succ[0]["target_offset"] if succ else None
            not_taken = succ[1]["target_offset"] if len(succ) > 1 else None
            if last_opcode == 0x63:  # gpl while
                body = _walk_tree(
                    taken,
                    blocks,
                    instr_by_offset,
                    labels,
                    text_chunks,
                    dict(speaker_state),
                    dict(lstr_state),
                    visited,
                    stop_at=not_taken,
                    depth=depth + 1,
                    chunks_by_kind_id=chunks_by_kind_id,
                    chunk_kind=chunk_kind,
                    chunk_id=chunk_id,
                    cross_chunk_visited=cross_chunk_visited,
                )
                block_node["children"].append(
                    {
                        "kind": "loop",
                        "at": last_at,
                        "body": body,
                        "join_offset": not_taken,
                    }
                )
                cur = not_taken
            elif last_opcode == 0x27:  # gpl ifcompare
                case_value = (
                    _format_param(last_instr["params"][0])
                    if last_instr and len(last_instr.get("params", [])) >= 1
                    else None
                )
                match_path = _walk_tree(
                    taken,
                    blocks,
                    instr_by_offset,
                    labels,
                    text_chunks,
                    dict(speaker_state),
                    dict(lstr_state),
                    visited,
                    stop_at=stop_at,
                    depth=depth + 1,
                    chunks_by_kind_id=chunks_by_kind_id,
                    chunk_kind=chunk_kind,
                    chunk_id=chunk_id,
                    cross_chunk_visited=cross_chunk_visited,
                )
                miss_path = _walk_tree(
                    not_taken,
                    blocks,
                    instr_by_offset,
                    labels,
                    text_chunks,
                    dict(speaker_state),
                    dict(lstr_state),
                    visited,
                    stop_at=stop_at,
                    depth=depth + 1,
                    chunks_by_kind_id=chunks_by_kind_id,
                    chunk_kind=chunk_kind,
                    chunk_id=chunk_id,
                    cross_chunk_visited=cross_chunk_visited,
                )
                block_node["children"].append(
                    {
                        "kind": "ifcompare",
                        "at": last_at,
                        "case_value": case_value,
                        "match": match_path,
                        "miss": miss_path,
                    }
                )
                cur = None
            else:  # gpl if (0x3E)
                then_path = _walk_tree(
                    taken,
                    blocks,
                    instr_by_offset,
                    labels,
                    text_chunks,
                    dict(speaker_state),
                    dict(lstr_state),
                    visited,
                    stop_at=not_taken,
                    depth=depth + 1,
                    chunks_by_kind_id=chunks_by_kind_id,
                    chunk_kind=chunk_kind,
                    chunk_id=chunk_id,
                    cross_chunk_visited=cross_chunk_visited,
                )
                # Detect if-with-else: the then-path's last block
                # terminator is UnconditionalElse, whose successor
                # is the matching endif (the natural join).
                join = not_taken
                else_path: list[dict] = []
                if then_path:
                    last_then = then_path[-1]
                    if (
                        isinstance(last_then, dict)
                        and last_then.get("kind") == "block"
                        and last_then.get("terminator") == "UnconditionalElse"
                    ):
                        last_block_offset = last_then["offset"]
                        last_block = blocks.get(last_block_offset)
                        if last_block and last_block.get("successors"):
                            join = last_block["successors"][0]["target_offset"]
                            else_path = _walk_tree(
                                not_taken,
                                blocks,
                                instr_by_offset,
                                labels,
                                text_chunks,
                                dict(speaker_state),
                                dict(lstr_state),
                                visited,
                                stop_at=join,
                                depth=depth + 1,
                                chunks_by_kind_id=chunks_by_kind_id,
                                chunk_kind=chunk_kind,
                                chunk_id=chunk_id,
                                cross_chunk_visited=cross_chunk_visited,
                            )
                block_node["children"].append(
                    {
                        "kind": "if",
                        "at": last_at,
                        "then": then_path,
                        "else": else_path,
                        "join_offset": join,
                    }
                )
                cur = join
        elif term == "Unconditional":
            target = succ[0]["target_offset"] if succ else None
            if last_opcode == 0x64:  # gpl wend — backward edge
                cur = None
            else:  # gpl jump
                block_node["children"].append(
                    {
                        "kind": "goto",
                        "at": last_at,
                        "target": target,
                        "target_label": labels.get(str(target))
                        if target is not None
                        else None,
                    }
                )
                cur = target
        elif term == "UnconditionalElse":
            # `gpl else`'s own goto to endif. Reached as a
            # continuation of a then-block. Stop here; the
            # post-else continuation is the caller's join.
            cur = None
        elif term == "Fallthrough":
            cur = succ[0]["target_offset"] if succ else None
        else:
            cur = None
    return nodes


def _expand_cross_chunk_call(
    ref: dict,
    caller_blocks: dict[int, dict],
    caller_instr_by_offset: dict[int, dict],
    caller_labels: dict[str, str],
    text_chunks: dict[int, str] | None,
    speaker_state: dict[str, str | None],
    lstr_state: dict[int, dict],
    chunks_by_kind_id: dict[tuple[str, int], dict],
    caller_id: int | None,
    cross_chunk_visited: set[tuple[str, int]] | None,
    depth: int,
) -> dict | None:
    """Build a `cross_chunk_call` subtree for one `global sub`
    reference. Resolves the target's chunk via `chunks_by_kind_id`
    using `(kind, file_id)`; if the callee is missing (e.g. not
    in the same GFF or not aligned), emits an unresolved marker
    instead of a recursive walk.

    The caller's `lstr_state` and `speaker_state` flow into the
    callee (shallow copies; the engine's LSTR table is global,
    and observed speaker state is engine-wide too). Modifications
    inside the callee do NOT propagate back: the call site loses
    its post-return state on purpose, since dialog-extract is not
    a runtime simulator and over-claiming would be misleading."""
    if depth > MAX_TREE_DEPTH:
        return {
            "kind": "cross_chunk_call",
            "at": ref.get("at"),
            "target_offset": ref.get("target"),
            "target_file_id": ref.get("file_id"),
            "unresolved": True,
            "reason": "depth_cut",
        }
    target_offset = ref.get("target")
    target_file_id = ref.get("file_id")
    if target_offset is None or target_file_id is None:
        return None
    # `gpl global sub` always enters a GPL chunk, also from a MAS one
    # (docs/reference/gpl-vm.md section 1).
    target_kind = "GPL "
    target_key = (target_kind, target_file_id)
    if cross_chunk_visited is not None and target_key in cross_chunk_visited:
        return {
            "kind": "cross_chunk_call",
            "at": ref.get("at"),
            "target_chunk": f"{target_kind.strip()}-{target_file_id}",
            "target_offset": target_offset,
            "target_file_id": target_file_id,
            "unresolved": True,
            "reason": "cycle",
        }
    callee_disasm = chunks_by_kind_id.get(target_key)
    if callee_disasm is None:
        return {
            "kind": "cross_chunk_call",
            "at": ref.get("at"),
            "target_chunk": f"{target_kind.strip()}-{target_file_id}",
            "target_offset": target_offset,
            "target_file_id": target_file_id,
            "unresolved": True,
            "reason": "callee_not_loaded",
        }
    callee_cfg = callee_disasm.get("cfg")
    if callee_cfg is None:
        return {
            "kind": "cross_chunk_call",
            "at": ref.get("at"),
            "target_chunk": f"{target_kind.strip()}-{target_file_id}",
            "target_offset": target_offset,
            "target_file_id": target_file_id,
            "unresolved": True,
            "reason": "callee_unaligned",
        }
    callee_blocks: dict[int, dict] = {
        b["start_offset"]: b for b in callee_cfg.get("blocks", [])
    }
    callee_instr_by_offset: dict[int, dict] = {
        i["offset"]: i for i in callee_disasm.get("instructions", [])
    }
    callee_labels_raw = callee_cfg.get("labels", {})
    callee_labels: dict[str, str] = {str(k): v for k, v in callee_labels_raw.items()}
    if target_offset not in callee_blocks:
        return {
            "kind": "cross_chunk_call",
            "at": ref.get("at"),
            "target_chunk": f"{target_kind.strip()}-{target_file_id}",
            "target_offset": target_offset,
            "target_file_id": target_file_id,
            "unresolved": True,
            "reason": "target_offset_not_a_block_leader",
        }
    new_visited: set[tuple[str, int]] = (
        set(cross_chunk_visited) if cross_chunk_visited is not None else set()
    )
    new_visited.add(target_key)
    callee_visited: set[int] = set()
    subtree = _walk_tree(
        target_offset,
        callee_blocks,
        callee_instr_by_offset,
        callee_labels,
        text_chunks,
        dict(speaker_state),
        dict(lstr_state),
        callee_visited,
        stop_at=None,
        depth=depth + 1,
        chunks_by_kind_id=chunks_by_kind_id,
        chunk_kind=target_kind,
        chunk_id=target_file_id,
        cross_chunk_visited=new_visited,
    )
    return {
        "kind": "cross_chunk_call",
        "at": ref.get("at"),
        "target_chunk": f"{target_kind.strip()}-{target_file_id}",
        "target_offset": target_offset,
        "target_file_id": target_file_id,
        "target_label": callee_labels.get(str(target_offset)),
        "subtree": subtree,
    }


def build_dialog_tree(
    disasm: dict,
    text_chunks: dict[int, str] | None,
    chunks_by_kind_id: dict[tuple[str, int], dict] | None = None,
    chunk_kind: str | None = None,
    chunk_id: int | None = None,
) -> list[dict]:
    """Build the dialog tree for one chunk's DisasmResult. Returns
    a list of subtrees, one per entry point. Empty list if the
    disassembly was not aligned (CFG absent).

    When `chunks_by_kind_id` is provided, `gpl global sub` call
    sites in this chunk expand inline as `cross_chunk_call`
    subtrees under the calling block (v0.4.0). The expansion uses
    a per-walk `cross_chunk_visited` set keyed on
    `(chunk_kind, chunk_id)` to break recursion."""
    cfg = disasm.get("cfg")
    if cfg is None:
        return []
    blocks_by_offset: dict[int, dict] = {
        b["start_offset"]: b for b in cfg.get("blocks", [])
    }
    instr_by_offset: dict[int, dict] = {
        i["offset"]: i for i in disasm.get("instructions", [])
    }
    # gpl-disasm serialises BTreeMap<usize, String> with usize
    # keys as JSON strings; normalise to int-keyed for lookups.
    labels_raw = cfg.get("labels", {})
    labels: dict[str, str] = {str(k): v for k, v in labels_raw.items()}
    trees: list[dict] = []
    visited: set[int] = set()
    # Initial cross-chunk-visited set marks the current chunk so a
    # self-call (`gpl global sub` into our own kind+id) is treated
    # as a cycle marker rather than recursive expansion.
    initial_cross_visited: set[tuple[str, int]] | None = None
    if (
        chunks_by_kind_id is not None
        and chunk_kind is not None
        and chunk_id is not None
    ):
        initial_cross_visited = {(chunk_kind, chunk_id)}
    # Walk declared entry points first (chunk start + every offset
    # observed as a `local sub` target).
    for entry_offset in cfg.get("entry_points", []):
        if entry_offset not in blocks_by_offset:
            continue
        if entry_offset in visited:
            continue
        speaker_state: dict[str, str | None] = {"other": None, "thing": None}
        lstr_state: dict[int, dict] = {}
        subtree = _walk_tree(
            entry_offset,
            blocks_by_offset,
            instr_by_offset,
            labels,
            text_chunks,
            speaker_state,
            lstr_state,
            visited,
            stop_at=None,
            depth=0,
            chunks_by_kind_id=chunks_by_kind_id,
            chunk_kind=chunk_kind,
            chunk_id=chunk_id,
            cross_chunk_visited=initial_cross_visited,
        )
        trees.append(
            {
                "entry_offset": entry_offset,
                "entry_label": labels.get(str(entry_offset)),
                "discovered": False,
                "tree": subtree,
            }
        )
    # Some block leaders are not reachable from any declared entry
    # point — typically externally-called functions invoked via
    # `gpl global sub` from another chunk. Walk those too, treating
    # each as a discovered entry. v0.4.0 inter-chunk expansion can
    # cover many of these via call-graph expansion above, but
    # locally-unreachable leaders still get a dedicated entry so
    # nothing is hidden when expansion is disabled.
    for block in cfg.get("blocks", []):
        start = block["start_offset"]
        if start in visited:
            continue
        speaker_state = {"other": None, "thing": None}
        lstr_state = {}
        subtree = _walk_tree(
            start,
            blocks_by_offset,
            instr_by_offset,
            labels,
            text_chunks,
            speaker_state,
            lstr_state,
            visited,
            stop_at=None,
            depth=0,
            chunks_by_kind_id=chunks_by_kind_id,
            chunk_kind=chunk_kind,
            chunk_id=chunk_id,
            cross_chunk_visited=initial_cross_visited,
        )
        if not subtree:
            continue
        trees.append(
            {
                "entry_offset": start,
                "entry_label": labels.get(str(start)),
                "discovered": True,
                "tree": subtree,
            }
        )
    return trees


def _chunk_lstr_state_linear(disasm: dict) -> dict[int, dict]:
    """Build a chunk-level LSTR-slot snapshot via a single forward
    pass over the chunk's instructions (no CFG awareness). Used as
    the LSTR context for the flat per-chunk `strings` list. The
    path-aware `dialog_tree` walk maintains its own per-path
    state via `_walk_tree`.

    "Last write wins" along the linear instruction order. Catches
    the dominant menu-setup pattern (write LSTR[0..N] then
    `gpl_menu`) for ~80% of corpus reads; CFG-aware resolution in
    the tree is strictly more accurate on the remaining cases."""
    state: dict[int, dict] = {}
    for instr in disasm.get("instructions", []):
        _update_lstr_state(instr, state)
    return state


def _writer_record_from_instr(
    chunk_kind: str, chunk_id: int, instr: dict
) -> tuple[int, dict] | None:
    """Inspect a gpl_string_copy (0x0A) instruction and, when it
    writes to an LSTR slot, return (slot, writer_record). Returns
    None for non-LSTR-writes."""
    if instr.get("opcode") != LSTR_WRITER_OPCODE:
        return None
    params = instr.get("params") or []
    if len(params) < 2:
        return None
    dst = params[0]
    if len(dst) != 1:
        return None
    dst_tok = dst[0]
    if dst_tok.get("kind") != "variable" or dst_tok.get("var_kind") != "lstring":
        return None
    slot = dst_tok.get("id")
    if slot is None:
        return None
    src = params[1]
    record: dict = {
        "chunk": f"{chunk_kind.strip()}-{chunk_id}",
        "kind": chunk_kind,
        "id": chunk_id,
        "offset": instr.get("offset"),
        "source": "computed",
    }
    if len(src) == 1:
        s0 = src[0]
        s_kind = s0.get("kind")
        if s_kind == "immediate_string":
            record["source"] = "inline"
            record["value"] = s0.get("value", "")
            if s0.get("sub_type") is not None:
                record["sub_type"] = s0.get("sub_type")
        elif s_kind == "variable" and s0.get("var_kind") == "gstring":
            record["source"] = "gstring"
            record["text_id"] = s0.get("id")
        elif s_kind == "variable" and s0.get("var_kind") == "lstring":
            record["source"] = "lstring"
            record["source_slot"] = s0.get("id")
    return slot, record


def build_lstr_writer_index(
    disasm_results: list[dict],
) -> dict[int, list[dict]]:
    """Pre-scan every chunk for gpl_string_copy writes to LSTR
    slots; index them by destination slot. Caller-populated
    LSTR slots (the v0.4 unresolved tail) can be resolved by
    looking up the slot in this index and presenting every
    statically-reachable writer as a `possible_writer`. The
    index is keyed by slot id; the value is a deduplicated
    list of writer records (one per chunk + offset).
    """
    index: dict[int, list[dict]] = {}
    seen: set[tuple[int, str, int, int]] = set()
    for entry in disasm_results:
        kind = entry["chunk_kind"]
        cid = int(entry["chunk_id"])
        disasm = entry["disasm"]
        for instr in disasm.get("instructions", []):
            result = _writer_record_from_instr(kind, cid, instr)
            if result is None:
                continue
            slot, record = result
            key = (slot, kind, cid, instr.get("offset", -1))
            if key in seen:
                continue
            seen.add(key)
            index.setdefault(slot, []).append(record)
    return index


def build_reachable_callers(
    disasm_results: list[dict],
) -> dict[tuple[str, int], dict[tuple[str, int], int]]:
    """For each chunk (kind, id), compute the transitive closure
    of callers that can reach it via `gpl global sub` edges,
    along with the shortest-path *distance* (in caller-hops) from
    each ancestor to the read site.

    Used by `attach_possible_writers` to narrow + order the
    global writer set for an unresolved LSTR read: writers in
    the same chunk are distance 0 (added by the caller),
    immediate `gpl global sub` callers are distance 1, their
    callers distance 2, etc.

    The forward edge `caller -> callee` comes from each chunk's
    `cross_chunk_calls` (gpl-disasm v0.4.1+). v0.6.0 replaces
    v0.5.0's set-of-ancestors return shape with a dict that
    maps each ancestor to its shortest BFS distance on the
    reverse graph.
    """
    # Forward graph: caller -> set of callees.
    forward: dict[tuple[str, int], set[tuple[str, int]]] = {}
    all_nodes: set[tuple[str, int]] = set()
    for entry in disasm_results:
        kind = entry["chunk_kind"]
        cid = int(entry["chunk_id"])
        node = (kind, cid)
        all_nodes.add(node)
        callees: set[tuple[str, int]] = set()
        for call in entry["disasm"].get("cross_chunk_calls", []) or []:
            target_id = call.get("target_file_id")
            if target_id is None:
                continue
            # Always a GPL chunk, whatever the caller is.
            callees.add(("GPL ", int(target_id)))
        forward[node] = callees

    # Build reverse map by inverting edges.
    reverse: dict[tuple[str, int], set[tuple[str, int]]] = {n: set() for n in all_nodes}
    for caller, callees in forward.items():
        for callee in callees:
            reverse.setdefault(callee, set()).add(caller)

    # BFS on the reverse graph; record the first (smallest)
    # distance to each ancestor.
    from collections import deque

    reachable: dict[tuple[str, int], dict[tuple[str, int], int]] = {}
    for node in all_nodes:
        distances: dict[tuple[str, int], int] = {}
        queue: deque[tuple[tuple[str, int], int]] = deque()
        for parent in reverse.get(node, set()):
            queue.append((parent, 1))
        while queue:
            n, dist = queue.popleft()
            if n in distances:
                continue
            distances[n] = dist
            for grand_parent in reverse.get(n, set()):
                if grand_parent not in distances:
                    queue.append((grand_parent, dist + 1))
        reachable[node] = distances
    return reachable


def attach_possible_writers(
    strings: list[dict],
    writer_index: dict[int, list[dict]],
    reachable_callers: dict[tuple[str, int], dict[tuple[str, int], int]] | None,
    chunk_kind: str,
    chunk_id: int,
    quick_resolve: bool = False,
) -> None:
    """Mutate `strings` in place: for every unresolved
    `text:lstring` record, attach a `possible_writers` array
    drawn from the global writer index, narrowed (when a
    callgraph is available) to writers in chunks that
    statically reach the read site. Same-chunk writers are
    always included (the linear flat-scan tracker may have
    missed them via a CFG quirk).

    v0.6.0: each writer record carries a `distance` field
    (0 = same chunk, 1 = direct caller, N = N hops on the
    reverse callgraph). `possible_writers` is sorted ascending
    by `(distance, kind, id, offset)` so the human-or-tool
    reader's first guess is the closest writer.

    When `quick_resolve=True`, the writer list is also filtered
    to `distance <= 1` (same-chunk + direct callers); useful for
    the common case where the LSTR is set by the immediate
    caller and the longer tail is noise.
    """
    self_node = (chunk_kind, chunk_id)
    # distances[ancestor_node] = distance from ancestor to self_node.
    # Same-chunk writers (self_node) → distance 0.
    distances: dict[tuple[str, int], int] | None = None
    if reachable_callers is not None:
        distances = dict(reachable_callers.get(self_node, {}))
        distances[self_node] = 0
    for s in strings:
        if not s.get("unresolved"):
            continue
        if s.get("source") != "text:lstring":
            continue
        slot = s.get("text_id")
        if slot is None:
            continue
        all_writers = writer_index.get(slot, [])
        if distances is None:
            filtered = [dict(w) for w in all_writers]
            filter_label = "global"
        else:
            filtered = []
            for w in all_writers:
                node = (w.get("kind"), int(w.get("id")))
                if node not in distances:
                    continue
                rec = dict(w)
                rec["distance"] = distances[node]
                filtered.append(rec)
            filter_label = "callgraph-reachable"
            # Fall back to unfiltered when the reachable set
            # leaves zero matches (better than nothing). The
            # fallback writers have no `distance` (no path
            # exists on the static graph), surfaced as None.
            if not filtered and all_writers:
                filtered = [dict(w, distance=None) for w in all_writers]
                filter_label = "global-fallback"
        # Sort ascending by (distance, kind, id, offset).
        # `None` distance sorts last (no path exists).
        filtered.sort(
            key=lambda w: (
                _DISTANCE_INFINITY if w.get("distance") is None else w["distance"],
                w.get("kind") or "",
                int(w.get("id") or 0),
                int(w.get("offset") or 0),
            )
        )
        if quick_resolve:
            filtered = [
                w
                for w in filtered
                if w.get("distance") is not None and w["distance"] <= 1
            ]
            filter_label = filter_label + "+quick-resolve"
        s["possible_writers"] = filtered
        s["possible_writers_filter"] = filter_label


_DISTANCE_INFINITY = 10**9


def build_summary(
    source: Path,
    disasm_results: list[dict],
    text_chunks: dict[int, str] | None,
    text_source: Path | None,
    grep: re.Pattern[str] | None,
    quick_resolve: bool = False,
) -> dict:
    chunks_out: list[dict] = []
    total_strings = 0
    total_unresolved = 0
    total_lstr_reads = 0
    total_lstr_exact_resolved = 0
    total_lstr_possible_resolved = 0
    total_lstr_no_writers = 0

    # Index every chunk's disasm by (kind, id) so the inter-chunk
    # walker can resolve `gpl global sub` targets.
    chunks_by_kind_id: dict[tuple[str, int], dict] = {
        (e["chunk_kind"], int(e["chunk_id"])): e["disasm"] for e in disasm_results
    }
    # v0.5.0: global LSTR-writer index + reverse callgraph.
    # Unresolved text:lstring reads in the flat-list path
    # surface a `possible_writers` array narrowed (when the
    # callgraph is available) to writers in chunks that
    # statically reach the read site.
    lstr_writer_index = build_lstr_writer_index(disasm_results)
    reachable_callers = build_reachable_callers(disasm_results)

    for entry in disasm_results:
        disasm = entry["disasm"]
        # Linear-scan LSTR snapshot, used only by the flat-list
        # path. The dialog_tree builder runs its own path-aware
        # tracker independently.
        flat_lstr_state = _chunk_lstr_state_linear(disasm)
        strings: list[dict] = []
        for instr in disasm.get("instructions", []):
            strings.extend(
                extract_strings_from_instruction(instr, text_chunks, flat_lstr_state)
            )
        if not strings:
            continue
        if grep is not None and not any(
            s.get("value") is not None and grep.search(s["value"]) for s in strings
        ):
            continue
        # v0.5.0: enrich unresolved LSTR reads with the global
        # writer index (callgraph-narrowed when possible) before
        # counting.
        attach_possible_writers(
            strings,
            lstr_writer_index,
            reachable_callers,
            entry["chunk_kind"],
            int(entry["chunk_id"]),
            quick_resolve=quick_resolve,
        )
        for s in strings:
            is_lstring = s.get("source") == "text:lstring"
            if is_lstring:
                total_lstr_reads += 1
            if s.get("unresolved"):
                total_unresolved += 1
                if is_lstring:
                    writers = s.get("possible_writers") or []
                    if writers:
                        total_lstr_possible_resolved += 1
                    else:
                        total_lstr_no_writers += 1
            elif is_lstring:
                total_lstr_exact_resolved += 1
        total_strings += len(strings)
        dialog_tree = build_dialog_tree(
            disasm,
            text_chunks,
            chunks_by_kind_id=chunks_by_kind_id,
            chunk_kind=entry["chunk_kind"],
            chunk_id=int(entry["chunk_id"]),
        )
        chunks_out.append(
            {
                "chunk": f"{entry['chunk_kind'].strip()}-{entry['chunk_id']}",
                "kind": entry["chunk_kind"],
                "id": entry["chunk_id"],
                "aligned": disasm.get("aligned", False),
                "string_count": len(strings),
                "strings": strings,
                "dialog_tree": dialog_tree,
            }
        )

    return {
        "tool": "dialog-extract",
        "version": VERSION,
        "source": str(source),
        "method": "gpl-disasm --json consumer",
        "text_source": str(text_source) if text_source is not None else None,
        "text_chunk_count": len(text_chunks) if text_chunks is not None else 0,
        "chunk_count": len(chunks_out),
        "string_count": total_strings,
        "unresolved_count": total_unresolved,
        # v0.5.0 LSTR resolution stats. `exact` = the path-aware
        # / flat-scan tracker pinned a single value; `possible`
        # = the slot was unresolved at the read site but the
        # global writer index found at least one statically
        # reachable writer (surfaced as `possible_writers`);
        # `no_writers` = no chunk in the corpus writes to that
        # slot statically (runtime-only resolution).
        "lstr_stats": {
            "total_reads": total_lstr_reads,
            "exact_resolved": total_lstr_exact_resolved,
            "possible_resolved": total_lstr_possible_resolved,
            "no_writers": total_lstr_no_writers,
        },
        "chunks": chunks_out,
    }


def load_speakers(path: Path) -> dict[int, dict[str, Any]]:
    """Load `syms/speakers.toml`: a curated chunk-id → NPC name
    catalogue. Stdlib-only via `tomllib`.

    Schema:

        [[speaker]]
        chunk_id = 1
        name     = "Iniya"
        notes    = "..."

    The ids are those of GPL chunks. The transcript and HTML
    emitters fall back to `"GPL chunk N"` when no row matches.
    Raises `OSError` or `ValueError` on a file it cannot use.
    """
    import tomllib  # stdlib in 3.11+

    try:
        rows = tomllib.loads(path.read_text(encoding="utf-8")).get("speaker", [])
    except ValueError as e:
        raise ValueError(f"{path}: {e}") from None
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError(f"{path}: `speaker` must be [[speaker]] tables")
    out: dict[int, dict[str, Any]] = {}
    for row in rows:
        if "chunk_id" not in row or "name" not in row:
            continue
        texts = (row["name"], row.get("notes", ""))
        if type(row["chunk_id"]) is not int or not all(
            isinstance(t, str) for t in texts
        ):
            raise ValueError(
                f"{path}: a speaker needs an integer chunk_id, and text for"
                f" name and notes: {row}"
            )
        out[row["chunk_id"]] = row
    return out


def speaker_of(
    chunk: dict[str, Any], speakers: dict[int, dict[str, Any]]
) -> dict[str, Any]:
    """The speakers.toml row for a chunk. GPL and MAS chunks share their
    numbers, and only GPL chunks have speakers."""
    return speakers.get(chunk["id"], {}) if chunk["kind"] == "GPL " else {}


def render_transcript(
    summary: dict[str, Any], speakers: dict[int, dict[str, Any]]
) -> str:
    """Per-NPC plain-text dialog transcript.

    One section per GPL chunk that has at least one string. Each
    section header pairs the chunk id with the curated speaker
    name (or `"GPL chunk N"` / `"MAS chunk N"` if there is none). Lines are
    emitted in source-byte order with the speaker label and the
    decoded string.

    Branch annotations from `dialog_tree` aren't expanded in
    v0.7.0; the flat string list reads well enough for most
    modder use, and the JSON output remains the right shape for
    structured consumption.
    """
    out: list[str] = []
    out.append(f"# dialog-extract transcript — {summary['source']}")
    out.append("")
    out.append(
        f"chunks: {summary.get('chunk_count', 0)}; "
        f"strings: {summary.get('string_count', 0)}; "
        f"unresolved: {summary.get('unresolved_count', 0)}"
    )
    out.append("")
    for c in summary.get("chunks", []):
        strings = c.get("strings", [])
        if not strings:
            continue
        speaker_row = speaker_of(c, speakers)
        speaker = speaker_row.get("name")
        header = f"## {c['chunk']}: {speaker}" if speaker else f"## {c['chunk']}"
        out.append(header)
        if speaker and (notes := speaker_row.get("notes")):
            out.append(f"  ({notes})")
        out.append("")
        for s in strings:
            label = speaker or f"{c['kind'].strip()} chunk {c['id']}"
            value = (s.get("value") or "").strip()
            if s.get("unresolved"):
                out.append(f"  [unresolved] {label}: ?")
            elif value:
                # Multi-line strings: indent continuation lines.
                lines = value.split("\n")
                out.append(f"  {label}: {lines[0]}")
                for line in lines[1:]:
                    out.append(f"    {line}")
            else:
                out.append(f"  {label}: (empty)")
        out.append("")
    return "\n".join(out)


def _html_escape(s: str) -> str:
    """Minimal HTML escaping (no external deps)."""
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


HTML_CSS = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
       max-width: 900px; margin: 2em auto; padding: 0 1em; line-height: 1.5;
       color: #1a1a1a; background: #fafafa; }
h1 { border-bottom: 2px solid #333; padding-bottom: 0.3em; }
h2 { margin-top: 2em; }
details { margin: 0.5em 0; border-left: 3px solid #ccc; padding-left: 0.8em; }
details > summary { cursor: pointer; font-weight: 600; }
.stat { display: inline-block; margin-right: 1.2em; color: #555; }
.stat strong { color: #1a1a1a; }
.line { margin: 0.3em 0; padding: 0.4em 0.6em;
        background: #f0f0f0; border-radius: 3px; }
.speaker { color: #2a4d6e; font-weight: 600; margin-right: 0.4em; }
.unresolved .speaker { color: #a04040; }
.unresolved { background: #fbe7e7; }
.notes { font-style: italic; color: #666; margin: 0 0 0.6em 0; }
.empty { color: #aaa; font-style: italic; }
"""


def render_html(summary: dict[str, Any], speakers: dict[int, dict[str, Any]]) -> str:
    """Single-file static HTML browser for the dialog tree.

    Embedded CSS, no JavaScript, no external assets. Opens
    directly via `file://` on any browser. Each chunk is a
    collapsible `<details>` section; speaker label highlighted;
    unresolved strings (LSTR / GSTR references without a
    matching writer) colour-coded.
    """
    parts: list[str] = []
    parts.append("<!doctype html>")
    parts.append('<html lang="en">')
    parts.append("<head>")
    parts.append('<meta charset="utf-8">')
    title = _html_escape(str(summary.get("source", "dialog-extract")))
    parts.append(f"<title>dialog-extract: {title}</title>")
    parts.append(f"<style>{HTML_CSS}</style>")
    parts.append("</head>")
    parts.append("<body>")
    parts.append(f"<h1>dialog-extract: {title}</h1>")
    parts.append("<p>")
    parts.append(
        f'<span class="stat">chunks: <strong>{summary.get("chunk_count", 0)}</strong></span>'
    )
    parts.append(
        f'<span class="stat">strings: <strong>{summary.get("string_count", 0)}</strong></span>'
    )
    parts.append(
        f'<span class="stat">unresolved: <strong>{summary.get("unresolved_count", 0)}</strong></span>'
    )
    parts.append("</p>")

    for c in summary.get("chunks", []):
        strings = c.get("strings", [])
        if not strings:
            continue
        speaker_row = speaker_of(c, speakers)
        speaker = speaker_row.get("name")
        chunk_label = _html_escape(c["chunk"])
        header = f"{chunk_label}: {_html_escape(speaker)}" if speaker else chunk_label
        parts.append(f"<details><summary>{header} ({len(strings)} lines)</summary>")
        if notes := speaker_row.get("notes"):
            parts.append(f'<p class="notes">{_html_escape(notes)}</p>')
        speaker_label = _html_escape(speaker or f"{c['kind'].strip()} chunk {c['id']}")
        for s in strings:
            unresolved = bool(s.get("unresolved"))
            cls = "line unresolved" if unresolved else "line"
            value = s.get("value", "") or ""
            if unresolved and not value:
                value_html = '<span class="empty">(unresolved reference)</span>'
            else:
                value_html = _html_escape(value)
            parts.append(
                f'<div class="{cls}"><span class="speaker">{speaker_label}:</span> {value_html}</div>'
            )
        parts.append("</details>")

    parts.append("</body></html>")
    return "\n".join(parts)


def _fixture_disasm() -> dict[str, dict]:
    """Two GPL chunks and two MAS chunks in gpl-disasm's JSON shape.
    GPL 2 and MAS 2 set LSTR[3] and call GPL 1, which prints it."""

    def text(value: str) -> list[dict]:
        return [{"kind": "immediate_string", "sub_type": "compressed", "value": value}]

    def var(kind: str, id_: int) -> list[dict]:
        return [{"kind": "variable", "var_kind": kind, "id": id_}]

    def num(value: int) -> list[dict]:
        return [{"kind": "immediate14", "value": value}]

    def op(offset: int, opcode: int, *params: list[dict]) -> dict:
        return {"offset": offset, "opcode": opcode, "params": list(params)}

    def block(start: int, end: int, terminator: str, *targets: int) -> dict:
        return {
            "start_offset": start,
            "end_offset": end,
            "terminator": terminator,
            "successors": [{"target_offset": t} for t in targets],
        }

    def chunk(instructions: list[dict], blocks: list[dict], calls=()) -> dict:
        return {
            "aligned": True,
            "instructions": instructions,
            "cross_chunk_calls": [{"target_file_id": c} for c in calls],
            "cfg": {
                "blocks": blocks,
                "entry_points": [0],
                "labels": {"0": "entry_0x0000"},
            },
        }

    kind2 = [{"kind": "immediate_string", "sub_type": "uncompressed", "value": "Hdl"}]
    return {
        "GPL-1": chunk(
            [
                op(0, 0x4F, num(0), text('<Hail> & "well met"')),
                op(10, 0x0A, var("lstring", 0), text("Stored line")),
                op(20, 0x4F, num(0), var("lstring", 0)),
                op(30, 0x4F, num(0), var("gstring", 5)),
                op(35, 0x4F, num(0), var("lstring", 3)),
                op(40, 0x3E, num(60)),
                op(50, 0x4F, num(0), text("Only if true")),
                op(60, 0x31),
            ],
            [
                block(0, 50, "Conditional", 50, 60),
                block(50, 60, "Fallthrough", 60),
                block(60, 61, "ExitScript"),
            ],
        ),
        "GPL-2": chunk(
            [
                op(0, 0x0A, var("lstring", 3), text("From the caller")),
                op(10, 0x14, num(0), num(1)),
                op(20, 0x31),
            ],
            [block(0, 21, "ExitScript")],
            calls=[1],
        ),
        "MAS-2": chunk(
            [
                op(0, 0x0A, var("lstring", 3), text("From the master")),
                op(10, 0x14, num(0), num(1)),
                op(20, 0x4F, num(0), kind2),
                op(400, 0x31),
            ],
            [block(0, 401, "ExitScript")],
            calls=[1],
        ),
        "MAS-1": chunk(
            [op(0, 0x4F, num(0), text("Magnolia"))], [block(0, 5, "Return")]
        ),
    }


def selftest() -> int:
    """Synthetic checks: no game files and no Rust build needed. Small
    Python stand-ins play gpl-disasm and gff-cat."""
    import contextlib
    import io
    import os

    global HERE
    failures: list[str] = []
    checked = 0

    def check(got: Any, want: Any, what: str) -> None:
        nonlocal checked
        checked += 1
        if got != want:
            failures.append(f"{what}: got {got!r}, want {want!r}")

    def run(*argv: Any) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main([str(a) for a in argv])
            except SystemExit as e:
                code = int(e.code or 0)
        return code, out.getvalue(), err.getvalue()

    def script(path: Path, body: str, mtime: int) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"#!{sys.executable}\nimport sys\n{body}", encoding="utf-8")
        path.chmod(0o755)
        os.utime(path, (mtime, mtime))

    real_here, real_path, cwd = HERE, os.environ.get("PATH", ""), Path.cwd()
    with tempfile.TemporaryDirectory(prefix="dialog-extract-selftest-") as tmp:
        root = Path(tmp)
        HERE = root / "tools" / "dialog-extract"
        target, on_path = root / "target", root / "bin"
        os.environ["PATH"] = str(on_path)
        try:
            big = [{"kind": "immediate_big_num", "value": 42}]
            check(
                (_format_param(big), _literal_target(big)), ("42i32", 42), "big number"
            )

            # Lookup order: explicit path, newer workspace build, $PATH.
            check(locate_binary("tool", None), None, "nothing installed")
            script(on_path / "tool", "", 1)
            check(locate_binary("tool", None), str(on_path / "tool"), "$PATH")
            for only, other in (("debug", "release"), ("release", "debug")):
                script(target / only / "tool", "", 100)
                found = locate_binary("tool", None)
                check(found, str(target / only / "tool"), f"{only}-only build")
                script(target / other / "tool", "", 200)
                found = locate_binary("tool", None)
                check(found, str(target / other / "tool"), f"newer {other} build")
                shutil.rmtree(target)
            check(locate_binary("tool", str(root / "no")), None, "bad explicit path")

            os.chdir(root)
            fixture = root / "fixture.json"
            fixture.write_text(json.dumps(_fixture_disasm()), encoding="utf-8")
            # Both stand-ins take the input file after `--`.
            script(
                target / "debug" / "gpl-disasm",
                "import json, pathlib\n"
                "dash = sys.argv.index('--')\n"
                "if sys.argv[dash + 1] == 'broken.gff': sys.exit('bad file')\n"
                "out = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])\n"
                "if sys.argv[dash + 1] == 'cut.gff':\n"
                "    sys.exit((out / 'GPL-1.json').write_text('{') - 1)\n"
                f"for k, v in json.load(open({str(fixture)!r})).items():\n"
                "    if sys.argv[dash + 1] == 'negative.gff':\n"
                "        k = k.replace('-', '--')\n"
                "    (out / (k + '.json')).write_text(json.dumps(v))\n",
                100,
            )
            script(
                target / "debug" / "gff-cat",
                "import pathlib\n"
                "assert sys.argv[-2] == '--'\n"
                "out = pathlib.Path(sys.argv[sys.argv.index('-o') + 1])\n"
                "(out / 'TEXT-5.bin').write_bytes(b'Shared\\r\\ntext\\r\\n')\n"
                "(out / 'TEXT--5.bin').write_bytes(b'Below zero')\n"
                "(out / 'GPL-5.bin').write_bytes(b'x')\n",
                100,
            )
            inputs = ("-game.gff", "text.gff", "broken.gff", "cut.gff", "negative.gff")
            for name in inputs:
                Path(name).touch()

            code, out, err = run("--text-source", "text.gff", "--", "-game.gff")
            check(code, 0, f"JSON run ({err.strip()})")
            report = json.loads(out)
            chunks = {c["chunk"]: c for c in report["chunks"]}
            check(sorted(chunks), ["GPL-1", "GPL-2", "MAS-1", "MAS-2"], "chunks")
            values = [s["value"] for s in chunks["GPL-1"]["strings"]]
            want = ['<Hail> & "well met"', "Stored line", "Stored line"]
            want += ["Shared\ntext", None, "Only if true"]
            check(values, want, "GPL-1 strings")
            stats = {"total_reads": 2, "exact_resolved": 1}
            stats |= {"possible_resolved": 1, "no_writers": 0}
            check(report["lstr_stats"], stats, "local string counts")
            unresolved = chunks["GPL-1"]["strings"][4]
            writers = unresolved["possible_writers"]
            got = [(w["chunk"], w["distance"], w["value"]) for w in writers]
            want = [("GPL-2", 1, "From the caller"), ("MAS-2", 1, "From the master")]
            check(got, want, "possible writers")

            tree = chunks["GPL-1"]["dialog_tree"][0]["tree"]
            check([n["offset"] for n in tree], [0, 60], "tree blocks")
            branch = tree[0]["children"][0]
            then = [line["value"] for line in branch["then"][0]["lines"]]
            check((branch["kind"], then), ("if", ["Only if true"]), "if branch")
            call = chunks["GPL-2"]["dialog_tree"][0]["tree"][0]["children"][0]
            check(call["target_chunk"], "GPL-1", "call into another chunk")
            lines = call["subtree"][0]["lines"]
            check(lines[4]["value"], "From the caller", "string set by the caller")
            block = chunks["MAS-2"]["dialog_tree"][0]["tree"][0]
            call = block["children"][0]
            check(call["target_chunk"], "GPL-1", "call from a master script")
            check(call.get("unresolved"), None, "resolved master script call")
            lines = call["subtree"][0]["lines"]
            check(lines[4]["value"], "From the master", "string set by the master")
            # A kind-2 string is shown as the original engine reads it.
            check(block["lines"][-1]["sub_type"], "uncompressed", "kind-2 string")

            texts = load_text_chunks(
                Path("text.gff"), str(target / "debug" / "gff-cat")
            )
            check(texts, {5: "Shared\ntext", -5: "Below zero"}, "TEXT chunks")
            code, out, _ = run("negative.gff")
            got = [(c["chunk"], c["kind"], c["id"]) for c in json.loads(out)["chunks"]]
            want = [("GPL--1", "GPL ", -1), ("GPL--2", "GPL ", -2)]
            want += [("MAS--1", "MAS ", -1), ("MAS--2", "MAS ", -2)]
            check((code, got), (0, want), "negative chunk ids")

            code, out, _ = run("text.gff", "--grep", "^Magnolia$")
            got = [c["chunk"] for c in json.loads(out)["chunks"]]
            check((code, got), (0, ["MAS-1"]), "--grep")
            check(run("text.gff", "--grep", "[")[0], 2, "bad --grep")

            Path("speakers.toml").write_text(
                '[[speaker]]\nchunk_id = 1\nname = "A <b>"\nnotes = "A & B"\n'
            )
            common = ("text.gff", "--speakers", "speakers.toml", "--format")
            code, out, _ = run(*common, "transcript")
            check(code, 0, "transcript")
            for line in (
                "## GPL-1: A <b>",
                "  (A & B)",
                "  A <b>: Stored line",
                "  [unresolved] A <b>: ?",
                "## GPL-2",
                "  GPL chunk 2: From the caller",
                # Chunk 1's speaker is GPL-1's, not MAS-1's (#168).
                "## MAS-1",
                "  MAS chunk 1: Magnolia",
            ):
                check(line in out.splitlines(), True, f"transcript line {line!r}")
            code, _, _ = run(*common, "html", "-o", "page.html")
            page = Path("page.html").read_text(encoding="utf-8")
            check(code, 0, "HTML")
            check("&lt;Hail&gt; &amp; &quot;well met&quot;" in page, True, "HTML text")
            check("A &lt;b&gt;:" in page, True, "HTML speaker")
            check("<Hail>" in page or "<b>" in page, False, "raw markup in HTML")
            check("(unresolved reference)" in page, True, "HTML unresolved line")
            check("MAS chunk 1:</span> Magnolia" in page, True, "HTML MAS label")
            check("<summary>MAS-1 (" in page, True, "HTML MAS heading")

            for name, text in (
                ("absent.toml", None),
                ("syntax.toml", "[[speaker"),
                ("table.toml", "[speaker]\nchunk_id = 1"),
                ("id.toml", '[[speaker]]\nchunk_id = "1"\nname = "A"'),
                ("name.toml", "[[speaker]]\nchunk_id = 1\nname = 2"),
            ):
                if text is not None:
                    Path(name).write_text(text)
                code, out, err = run("text.gff", "--format", "html", "--speakers", name)
                check((code, out), (2, ""), f"--speakers {name}")
                check(err.startswith("error: ") and name in err, True, f"{name}: {err}")
            check(run("text.gff", "--format", "html")[0], 0, "no default speakers")
            code, _, err = run("cut.gff")
            check((code, "GPL-1.json" in err), (2, True), f"cut JSON: {err}")
            code, _, err = run("text.gff", "-o", "absent/out.json")
            check((code, err[:7]), (2, "error: "), f"unwritable -o: {err}")

            check(run()[0], 2, "no file")
            check(run("absent.gff")[0], 2, "missing file")
            check(run("broken.gff")[0], 2, "gpl-disasm failure")
            code, _, err = run("text.gff", "--gpl-disasm", "absent")
            check((code, "--gpl-disasm absent" in err), (2, True), "bad --gpl-disasm")
        finally:
            os.chdir(cwd)
            HERE = real_here
            os.environ["PATH"] = real_path

    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    print(f"dialog-extract selftest: {checked - len(failures)}/{checked} passed")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="dialog-extract",
        description=__doc__.strip().splitlines()[0],
    )
    p.add_argument("--version", action="version", version=f"dialog-extract {VERSION}")
    p.add_argument(
        "file", type=Path, nargs="?", help="GFF file (typically GPLDATA.GFF)"
    )
    p.add_argument(
        "--selftest",
        action="store_true",
        help="run the synthetic checks (no game files needed) and exit",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="write JSON to file (default stdout)",
    )
    p.add_argument(
        "--pretty",
        action="store_true",
        help="pretty-print JSON output (2-space indent)",
    )
    p.add_argument(
        "--grep",
        default=None,
        help="filter: include only chunks with at least one string matching this regex",
    )
    p.add_argument(
        "--text-source",
        type=Path,
        default=None,
        help="sibling GFF (typically RESOURCE.GFF) whose TEXT chunks resolve "
        "GSTRING / LSTRING references; without this flag, those references "
        "are emitted as `unresolved: true`",
    )
    p.add_argument(
        "--gpl-disasm",
        default=None,
        help="path to gpl-disasm binary (default: the newer of target/release and "
        "target/debug, then $PATH)",
    )
    p.add_argument(
        "--gff-cat",
        default=None,
        help="path to gff-cat binary, used only with --text-source "
        "(default: the newer of target/release and target/debug, then $PATH)",
    )
    p.add_argument(
        "--quick-resolve",
        action="store_true",
        help="restrict `possible_writers` to distance <= 1 "
        "(same-chunk + direct callers). Useful for the common "
        "case where the LSTR is set by the immediate caller and "
        "the longer ancestor tail is noise.",
    )
    p.add_argument(
        "--format",
        choices=["json", "transcript", "html"],
        default="json",
        help="output format. json (default): full structured "
        "dialog tree for tools. transcript: per-NPC plain-text "
        "listing for humans. html: single-file static page with "
        "embedded CSS, collapsible per-chunk sections.",
    )
    p.add_argument(
        "--speakers",
        type=Path,
        default=None,
        help="curated chunk-id → NPC name TOML (default: "
        "tools/dialog-extract/syms/speakers.toml). Transcript / "
        "HTML emitters use it to label speakers.",
    )
    args = p.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.file is None:
        p.error("the following arguments are required: file")

    gpl_disasm = locate_binary("gpl-disasm", args.gpl_disasm)
    if gpl_disasm is None:
        return missing_binary("gpl-disasm", args.gpl_disasm)

    if not args.file.is_file():
        print(f"error: file not found: {args.file}", file=sys.stderr)
        return 2

    text_chunks: dict[int, str] | None = None
    if args.text_source is not None:
        if not args.text_source.is_file():
            print(
                f"error: --text-source not found: {args.text_source}", file=sys.stderr
            )
            return 2
        gff_cat = locate_binary("gff-cat", args.gff_cat)
        if gff_cat is None:
            return missing_binary("gff-cat", args.gff_cat)
        try:
            text_chunks = load_text_chunks(args.text_source, gff_cat)
        except (RuntimeError, OSError) as e:
            print(f"error: loading text source: {e}", file=sys.stderr)
            return 2

    speakers: dict[int, dict[str, Any]] = {}
    speakers_path = args.speakers
    if speakers_path is None:
        default = HERE / "syms" / "speakers.toml"
        speakers_path = default if default.is_file() else None
    if args.format != "json" and speakers_path is not None:
        try:
            speakers = load_speakers(speakers_path)
        except (OSError, ValueError) as e:
            print(f"error: loading speakers: {e}", file=sys.stderr)
            return 2

    try:
        with tempfile.TemporaryDirectory(prefix="dialog-extract-disasm-") as tmpdir:
            disasm_results = run_gpl_disasm(args.file, gpl_disasm, Path(tmpdir))
    except (RuntimeError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    grep_re: re.Pattern[str] | None = None
    if args.grep is not None:
        try:
            grep_re = re.compile(args.grep)
        except re.error as e:
            print(f"error: bad --grep regex: {e}", file=sys.stderr)
            return 2

    summary = build_summary(
        args.file,
        disasm_results,
        text_chunks,
        args.text_source,
        grep_re,
        quick_resolve=args.quick_resolve,
    )

    if args.format == "json":
        indent = 2 if args.pretty else None
        text = json.dumps(summary, indent=indent, ensure_ascii=False)
    elif args.format == "transcript":
        text = render_transcript(summary, speakers)
    else:
        text = render_html(summary, speakers)

    if args.output is None:
        sys.stdout.write(text + "\n")
    else:
        try:
            args.output.write_text(text + "\n", encoding="utf-8")
        except OSError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    # v0.5.0: print LSTR-resolution stats to stderr so a corpus
    # run shows the v0.4 -> v0.5 improvement at a glance.
    stats = summary.get("lstr_stats") or {}
    total = stats.get("total_reads", 0)
    if total > 0:
        exact = stats.get("exact_resolved", 0)
        possible = stats.get("possible_resolved", 0)
        no_writers = stats.get("no_writers", 0)
        pct = 100.0 * exact / total
        print(
            f"dialog-extract: {total} LSTR reads, "
            f"{exact} exact ({pct:.1f}%), "
            f"{possible} via possible_writers, "
            f"{no_writers} with no writers",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
