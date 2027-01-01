# opends

Umbrella CLI for the OpenDS toolkit. The "I have this file, what
is it?" entry point a new contributor reaches for before they
know the names of the underlying tools. Auto-dispatches by file
magic; never reimplements logic.

- **Language**: Rust (edition 2024).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

Shells out to the existing toolkit (`gff-cat`, `gpl-disasm`,
`save-inspect.py`, `dialog-extract.py`, `region-render`,
`image-pack`). Prefers the workspace's own builds over `$PATH`, so
a contributor lands on them automatically.

## Day 1 walkthrough

You cloned the repo. You have a GOG install. You want to look
at the game.

```sh
# Build the workspace once, and put the tools on this shell's PATH.
cargo build --release
export PATH="$PWD/target/release:$PATH"

# Which tools does opends use? Versions, where each one lives, and
# which are missing.
opends tools

# You have a file. Skip thinking about which tool reads it.
opends inspect .games/ds1/RESOURCE.GFF       # → gff-cat info
opends inspect .games/ds1/DARKRUN.GFF        # → save-inspect
opends inspect /path/to/sprite.png           # → PNG metadata + pack hint

# Bulk operations.
opends extract .games/ds1/RESOURCE.GFF -o resource-out   # → gff-cat extract --all
opends render .games/ds1/RGN02.GFF -o map.png
opends find "Magnolia" .games/ds2/GPLDATA.GFF
```

## Subcommand dispatch

| `opends inspect <file>`                | Detected as | Dispatches to            |
|----------------------------------------|-------------|--------------------------|
| Magic bytes `GFFI`                     | GFF         | `gff-cat info`           |
| Filename `DARKRUN.GFF` / `CHARSAVE.GFF` / `DARKSAVE.GFF` / `SAVE??.SAV` | Save | `save-inspect.py`     |
| PNG signature, ColorType Indexed       | indexed PNG | inline summary + `image-pack` pointer |
| PNG signature, other ColorType         | non-indexed PNG | inline summary + conversion hint |
| Anything else                          | unknown     | prints magic bytes, exits |
| A folder, whatever its name            | none        | an error |

Other subcommands are thin wrappers:

| Subcommand                       | Wrapper for                                   |
|----------------------------------|----------------------------------------------|
| `opends render <gff> -o <png>`   | `region-render --output=<png> -- <gff>`        |
| `opends find <pattern> <gff>`    | `dialog-extract.py` with a literal, case-sensitive query       |
| `opends extract <gff> -o <dir>`  | `gff-cat extract --all --output=<dir> -- <gff>` |
| `opends tools`                   | the tools below, with version and location |

A path that starts with `-` works after `--`, for example
`opends inspect -- -odd-name.gff`.

`opends tools` lists the tools that `opends` knows, not everything in
the toolkit: `gff-cat`, `gpl-disasm`, `gpl-asm`, `gpl-text`,
`image-extract`, `image-pack`, `region-render`, `save-inspect.py`,
`dialog-extract.py`, `verify-install.py`, `repro.py` and
`opcode-fuzz.py`. (`image-pack` is part of `image-extract` and shares its
version.) [`tools/README.md`](../README.md) has the full list.

## Tool discovery

`opends` looks for each underlying binary in this order:

1. The folder `opends` itself runs from, so a debug `opends` uses
   debug tools and a release one uses release tools.
2. `<workspace-root>/target/release/<name>`
3. `<workspace-root>/target/debug/<name>`
4. `$PATH`

Workspace root = nearest ancestor of the running `opends` binary
that contains both `Cargo.lock` and a `tools/` directory. If
none is found (e.g. `opends` installed via a system package),
only its own folder and `$PATH` are consulted.

Python tools (`*.py`) resolve to `<workspace-root>/tools/<crate>/<name>.py`
directly and are invoked via `python3`. For `opends find`, the
dispatcher passes the `gpl-disasm` selected by the order above to
`dialog-extract.py`. The dispatcher reports a missing tool before
starting the search.

## Limits

- Plain command line; there is no interactive mode.
- `inspect` recognizes GFF files, PNGs and saves (by file name). It does
  not look inside a GFF; use `image-extract` for its pictures and
  `gpl-disasm` for its scripts.
- `find` searches one GFF at a time.
