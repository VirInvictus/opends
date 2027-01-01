# gpl-disasm

Disassembler for SSI's **GPL** (Game Programming Language)
bytecode, the embedded scripting language that powers every
quest, NPC dialog branch, and region transition in SSI's Dark Sun CRPGs. Part of the OpenDS toolkit's
modding stack: `gff-edit` exposes the GFF container, and
`gpl-disasm` exposes the bytecode inside `GPL ` and `MAS `
chunks so modders can read what a script does.

- **Language**: Rust (edition 2024).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.


## What it does

- **Full GPL/MAS disassembly** at 100% corpus alignment (all 600
  DS1+DS2 chunks): true instruction boundaries, parameter decoding,
  and the lossless 7-bit packed-inline-string decoder.
- **Recursive-descent CFG**: basic blocks, entry-point discovery,
  labeled jump targets, Graphviz DOT via `--global-cfg` (whole-file
  inter-chunk callgraph; 587 edges / 250 DS1 chunks, 797 / 350 DS2).
- **Curated symbol catalogues** under `syms/` (functions, opcodes,
  variables, per-chunk locals, REQUEST codes) decorate labels and
  mnemonics in both text and JSON output; the REQUEST catalogue
  (`syms/requests.toml`, from yuan-ti's MIT `GplRequests.cs`) adds a
  JSON-only `request_name` field to `gpl request` (0x22) instructions
  so the text listing stays assembler-parseable. Load an alternate
  set with `--syms <dir>`; skip with `--no-syms`.
- **Independent string-codec cross-check** (`darksun_tools_codec`
  module): a port of TimQuester/DarkSunTools' `GplStringCodec`
  (Apache-2.0) run against our own decoder over the whole corpus
  (`tests/string_codec_crosscheck.rs`; 44,851 candidates agree).
  A divergence in either implementation is now a corpus failure,
  not a silent disagreement.
- **JSON output** (`--json`) is the machine contract consumed by
  `gpl-asm`, `dialog-extract` and `opcode-fuzz`.
- **String locations** for `gpl-text`: `parse_string_operand_spans`
  gives the exact offset and length of every string operand, wherever
  it is in its instruction.
- **Round-trippable text rendering** via the public
  `render_text` API, which `gpl-asm`'s text path depends on.

DSO debug-symbol import proposals: see
`scripts/import-dso-symbols.py` (emits review-ready rename
proposals; never writes `syms/` directly).

Corpus sweeps over the `--all --json` dumps (both stdlib-only
scripts with `--selftest`; proposals are review input, never
commits):

- `scripts/global-state-sweep.py`: classifies every
  gflag/gnum/gbignum/gstring reference as a read or a write and
  reports DANGLING (written, never read), SELF-CONTAINED (read
  only by chunks that also write it), and READ-NEVER-WRITTEN
  bands. Found DS1's GF[395] (written 19x by 13 region masters,
  never read).
- `scripts/dead-trigger-sweep.py`: verdicts every entity-trigger
  registration's handler (MISSING / TRIVIAL / OFFSET-PAST-END /
  ALIVE). Found DS1's GPL-200@0x909 stub, where five look and
  one attack trigger fire into nothing.

## Library

```rust
use gpl_disasm::{disassemble, DisasmResult, Instruction};

let bytes = gff.read(FourCC(*b"GPL "), 1).unwrap();
let result: DisasmResult = disassemble(bytes);
for instr in &result.instructions {
    println!("{instr}");
}
eprintln!("aligned: {}", result.aligned);
```

Result types derive `serde::Serialize`; `--json` mode is a thin
wrapper around `serde_json::to_string_pretty`.

## CLI: `gpl-disasm`

```sh
gpl-disasm <file> --kind GPL --id N           # one chunk to stdout (labels on)
gpl-disasm <file> --kind MAS --id N
gpl-disasm <file> --kind GPL --id N --json    # structured JSON, incl. cfg
gpl-disasm <file> --kind GPL --id N --no-labels   # integer targets
gpl-disasm <file> --kind GPL --id N --entries     # list entry-point offsets
gpl-disasm <file> --kind GPL --id N --cfg -       # DOT to stdout
gpl-disasm <file> --kind GPL --id N --cfg out.dot # DOT to file
gpl-disasm <file> --all -o <dir>              # every GPL/MAS chunk → <kind>-<id>.asm
gpl-disasm <file> --all -o <dir> --json       # ... → <kind>-<id>.json
gpl-disasm <file> --all -o <dir> --cfg <dir>  # ... → <kind>-<id>.dot in cfg dir
gpl-disasm <file> --all -o <dir> --entries    # ... → <kind>-<id>.entries beside .asm
gpl-disasm --opcodes                          # dump the embedded opcode catalogue
```

One chunk has one output: `--entries`, `--cfg` and `--json` exclude each
other there, and with `--all` they can be combined. Single files are
replaced only once the new one is complete.

An instruction that the end of the chunk cuts off is marked
`; best-effort` and the chunk counts as not aligned (`"aligned": false`).
In strings, a backslash is written as `\\`.

`--kind` accepts `GPL` (compiled bytecode) or `MAS` (compiled
master scripts). Both are flat byte streams.

### Example (v0.3.0 labeled output)

```
$ gpl-disasm .games/ds1/GPLDATA.GFF --kind GPL --id 9 | head -12
entry_0x0000:
0000  19  gpl global ret
entry_0x0001:
0001  18  gpl load accum          (GF[34]) and (GF[36] == 0i8)
000e  3e  gpl if                  label_0x0020
label_0x0011:
0011  22  gpl request             5i8, NAME(-2002), 0i8, 0i8
001b  16  gpl load variable       1i8, GF[36]
label_0x0020:
0020  67  gpl endif
0021  18  gpl load accum          (GF[58] == 1i8) and (GF[56] == 0i8)
0031  3e  gpl if                  label_0x0062
```

Pipe `--cfg -` into Graphviz `dot` for a visual:

```sh
gpl-disasm .games/ds1/GPLDATA.GFF --kind GPL --id 9 --cfg - | dot -Tpng -o chunk9.png
```

Whole-file inter-chunk callgraph (v0.4.1+):

```sh
gpl-disasm .games/ds1/GPLDATA.GFF --global-cfg - | dot -Tpng -o ds1-callgraph.png
gpl-disasm .games/ds1/GPLDATA.GFF --global-cfg gcfg.json --json
```

## Raw chunk mode (`--raw-chunk`, v0.10.0)

Disassemble a bare GPL/MAS payload without a GFF container: pass a
file path or `-` for stdin (`--kind` selects GPL, the default, or
MAS; `--id` labels output). Built for darkfix repair verification
-- pipe a repair's emitted chunk bytes straight in and read the
listing or `--json` (opends #61). The kind-2 (uncompressed) string
decode also changed in v0.10.0: the engine's kind-2 reader shifts
instead of rotating and cannot terminate, so the engine always reads
299 bytes, and so does this tool (since v0.12.0; before, up to 1024).
Two later projects give kind 2 another meaning: Dark Sun Recompiled
(plain 8-bit text that ends with 0x03) and the STORM TEAM Russian
translation (rotated CP866). Neither is supported: their texts come out
as the garbage the original game would show, and the instructions after
them are read from where the original engine goes on (opends #54;
gpl-vm.md has the full story).

## Build

```sh
cd /path/to/opends
cargo build -p gpl-disasm --release
./target/release/gpl-disasm .games/ds1/GPLDATA.GFF --kind 'GPL ' --id 1 | head
```
