# opcode-fuzz

Puts an edited script into a copy of the game, runs it in DOSBox and
shows what changed in the world state. `gpl-disasm` and `gpl-asm` tell
you what a script says; this tool shows what it does.

- **Language**: Python (stdlib only), 3.11+.
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

| Command | Purpose |
|---|---|
| `extract <gff> <kind> <id> -o <work-dir>` | Stage a chunk for editing |
| `pack <work-dir> -o <gff>` | Encode the edited chunk into a patched GFF |
| `run <work-dir>` | Pack, start DOSBox through `repro`, and print what changed in `DARKRUN.GFF` |
| `roundtrip <gff>` | Check that every GPL/MAS chunk survives extract, reassemble and replace byte for byte |
| `boot-chunks <gff>` | List the chunks no other script calls (below) |

## Edit and run a chunk

```sh
python3 tools/opcode-fuzz/opcode-fuzz.py extract \
    .games/ds1/GPLDATA.GFF "GPL " 199 -o /tmp/chunk-199

# Edit /tmp/chunk-199/chunk.json or chunk.asm, not both: the tool encodes
# the one you changed and refuses if both did. chunk.asm is the full
# gpl-disasm listing, offsets included.

python3 tools/opcode-fuzz/opcode-fuzz.py run /tmp/chunk-199
```

`pack` instead of `run` only writes the patched GFF. `gpl-asm` checks the
chunk first, and an error stops the run; to check by hand, use
`gpl-asm <file> --validate-only`.

The install is never written. Options:

| Option | Command | Meaning |
|---|---|---|
| `--session <name>` | `run` | Which saved session to continue (default `opcode-fuzz-<work-dir-name>`). `repro.py --list-sessions` lists them |
| `--reset-session` | `run` | Delete that session first, saves included, and start from the factory install |
| `--target-game ds1\|ds2` | `run` | Set the game when the path does not show it |
| `--source-gff <gff>` | `pack` | Use another source file than the one `extract` recorded |

`--selftest` checks every command against small stand-ins, with no game
files, Rust build or DOSBox needed.

## What a run can show

`run` compares `DARKRUN.GFF`, the world state, before and after. Script
variables are not in that file. In the first full run (2026-10-07), a
chunk that only changed a variable ran cleanly and showed no difference.
A test chunk therefore has to do something visible in the world, or you
save in the game and compare the saves with `save-inspect save-diff`.

## `boot-chunks`

Lists the chunks with no inbound `gpl global sub` call. Something other
than a script call has to start them: the engine, or a trigger. That
makes them good candidates to swap, but it does not promise that a chunk
runs at boot.

| Game | Chunks | Candidates | Calls | Most called |
|------|-------:|-----------:|------:|:-----------|
| DS1  |    250 |        144 |   587 | GPL 74 (169 times) |
| DS2  |    350 |        206 |   797 | GPL 27 (218 times) |

## Status

`extract`, `pack`, `run`, `roundtrip` and `boot-chunks` work. Not built
yet: ready-made recipes that test one opcode each
([`recipes/`](recipes/README.md)).

## Requirements

- `gff-cat`, `gpl-disasm` and `gpl-asm`: the newer of `target/release/`
  and `target/debug/`, then `$PATH`. Run `cargo build` from the repo root
  if they are missing.
- For `run`: DOSBox-Staging and a graphical session, as for
  [`repro`](../repro/README.md).
