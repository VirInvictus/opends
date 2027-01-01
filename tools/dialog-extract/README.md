# dialog-extract

Pull GPL strings out of a GFF file as JSON. Modder-facing tool
for browsing NPC dialog, prompts, NPC names, and other strings
that appear in `GPL ` and `MAS ` bytecode chunks.

- **Language**: Python (stdlib only).
- **Requires**: Python 3.11+ and `gpl-disasm`; `gff-cat` (from
  `gff-edit`) only when `--text-source` is passed. The newer of
  `target/release/` and `target/debug/` is used, then `$PATH`. Pin
  either one with `--gpl-disasm <path>` / `--gff-cat <path>`.
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

## Output formats

`--format` selects the output surface: `json` (default, for
tools), or two human-readable forms.

### `--format transcript`

Per-NPC plain-text listing of every dialog string in source
order. Speaker labels resolved from
`syms/speakers.toml` (curated chunk-id → NPC name; v0.7.0
ships with one verified entry, grows organically).

```sh
python3 dialog-extract.py GPLDATA.GFF --text-source RESOURCE.GFF \
    --format transcript -o ds1-dialog.txt
```

Output:

```
## GPL-1: Iniya
  (DS1 starting cell-block; the imprisoned mage NPC.)

  Iniya: Free! Finally free! I will destroy you all! Ha ha ha!
  Iniya: Please help me. I was betrayed and locked in my own dungeon.
  ...
```

DS1 GPLDATA full transcript: 18349 lines covering 215 chunks /
17699 strings.

### `--format html`

Single-file static HTML browser. Embedded CSS, collapsible
`<details>` per chunk, colour-coded unresolved strings. Drops
on disk; opens directly via `file://` on any browser; no
JavaScript, no external assets.

```sh
python3 dialog-extract.py GPLDATA.GFF --text-source RESOURCE.GFF \
    --format html -o ds1-dialog.html
```

DS1 GPLDATA full output: ~1.9 MB single file. The on-ramp to
the `atlas` tool's dialog browser.

### `syms/speakers.toml`

```toml
[[speaker]]
chunk_id = 1
name = "Iniya"
notes = "DS1 starting cell-block; the imprisoned mage NPC."
```

Curated. `chunk_id` is the number of a GPL chunk; master scripts
(MAS chunks) have no speaker. Missing rows fall back to
`"GPL chunk N"` or `"MAS chunk N"` as the speaker label; the
renderer doesn't invent attribution. Add
rows only after confirming the speaker from the chunk's
dialog content.

### `--format json` (default)

Stays exactly as v0.6.0 for back-compat with downstream
consumers (`opends find`, `opcode-fuzz`). The transcript and
HTML formats are pure read-only derivations of the same
summary tree.

---

## Usage

```sh
# All inline strings, no text-id resolution:
python3 dialog-extract.py /path/to/GPLDATA.GFF

# With text-id resolution against RESOURCE.GFF (recommended):
python3 dialog-extract.py /path/to/GPLDATA.GFF \
    --text-source /path/to/RESOURCE.GFF -o dialog.json --pretty

# Find all chunks that reference an NPC by name:
python3 dialog-extract.py /path/to/GPLDATA.GFF \
    --text-source /path/to/RESOURCE.GFF --grep '^Garn$'
```

Other options:

- `--quick-resolve` lists as possible writers of a string variable only
  the same chunk and its direct callers.
- `--speakers <file>` uses another speaker list than
  `syms/speakers.toml`. A file that is missing or malformed is an
  error.
- `--selftest` checks the tool itself; it needs no game files.

`--grep <regex>` filters output to chunks whose strings match
the pattern. Useful for finding chunks by NPC name or dialog
snippet.

## Output shape

```json
{
  "tool": "dialog-extract",
  "version": "0.7.3",
  "source": "/path/to/GPLDATA.GFF",
  "method": "gpl-disasm --json consumer",
  "text_source": "/path/to/RESOURCE.GFF",
  "text_chunk_count": 60,
  "chunk_count": 215,
  "string_count": 17699,
  "unresolved_count": 25,
  "chunks": [
    {
      "chunk": "GPL-1",
      "kind": "GPL ",
      "id": 1,
      "aligned": true,
      "string_count": 109,
      "strings": [
        {
          "offset": 23,
          "opcode": 79,
          "opcode_name": "gpl print string",
          "source": "inline",
          "sub_type": "compressed",
          "value": "Free! Finally free! I will destroy you all! Ha ha ha! "
        },
        {
          "offset": 138,
          "opcode": 79,
          "opcode_name": "gpl print string",
          "source": "text:gstring",
          "text_id": 2,
          "value": "Dag"
        },
        {
          "offset": 143,
          "opcode": 79,
          "opcode_name": "gpl print string",
          "source": "text:gstring",
          "text_id": 3,
          "value": "Halton"
        }
      ]
    }
  ]
}
```

Shortened: each chunk also has a `dialog_tree`, and the top level has
`lstr_stats`. A string the tool cannot resolve has `"value": null`,
`"unresolved": true` and `possible_writers`, the places that may set it.

## Results

Version 0.7.3 on the GOG 1.10 files, with `--text-source`:

| Game | Strings | Unresolved | Chunks |
|------|--------:|-----------:|-------:|
| DS1  |  17,699 |         25 |    215 |
| DS2  |  28,354 |          7 |    316 |
| Both |  46,053 |         32 |    531 |

Every chunk decodes completely (`aligned`).

## Implementation note

The script shells out to `gpl-disasm --all -o tmpdir --json` to
produce a per-chunk JSON file for every `GPL ` and `MAS ` chunk
in the input. We then load each JSON file and walk the
`instructions` array. With `--text-source` we additionally shell
out to `gff-cat extract --all` against the sibling GFF to load
its `TEXT` chunks for resolution. Both subprocess hops are
cheaper than reimplementing the GFF parser or the GPL decoder
in Python.

## Limitations and deferred

- **32 unresolved strings** (25 in DS1, 7 in DS2). The game sets
  these texts while a script runs, most of them computed, so the file
  does not say which one appears. Each lists its `possible_writers`.
- **gpl-disasm best-effort handling**: when the disassembler
  marks an instruction `best_effort` (RetVal, Complex, etc.),
  its params may be incomplete. The extractor reports the chunk
  as `aligned: false` in the per-chunk JSON; consumers can
  filter on that field. Aligned chunks always get a
  `dialog_tree`; non-aligned chunks get an empty one.
- **Resolved speaker attribution**: v0.3.0+ surfaces engine
  context (which NPC was last set as "other" / "thing") but does
  NOT claim who's speaking. Resolving "X says Y" needs a richer
  engine state model.
- **Cross-GFF call resolution**: a `gpl global sub` whose
  `file_id` references a chunk not present in the input GFF
  (e.g. calls between separate `*.GFF` files) emits
  `unresolved: "callee_not_loaded"`. The tool reads one GFF at a time.
