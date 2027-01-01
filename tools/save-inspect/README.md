# save-inspect

Dump a Dark Sun `CHARSAVE.GFF` save file as JSON. Modder-facing
tool for inspecting what's in a save without firing up the game.

- **Language**: Python (stdlib only).
- **Requires**: Python 3.11+ (matches the rest of the toolkit).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

## Usage

```sh
python3 save-inspect.py /path/to/CHARSAVE.GFF
python3 save-inspect.py /path/to/CHARSAVE.GFF --pretty
python3 save-inspect.py /path/to/CHARSAVE.GFF -o save.json
```

JSON is emitted to stdout by default; `-o <file>` writes to a
file instead.

## Subcommands

Comparing saves and writing a whole edited dump back:

| Subcommand | Purpose |
|---|---|
| `diff <a> <b>` | What changed between two `CHARSAVE.GFF` files, as JSON |
| `save-diff <a> <b>` | The same for `DARKRUN.GFF` / `SAVE0N.SAV`: byte differences per SAVE chunk (`--all-chunks` for the rest) |
| `save-edit <json> <original>` | Write an edited `--pretty` dump back to the save. Keeps a `.bak.<timestamp>` copy unless `--no-backup`; `--dry-run` writes nothing |

The high-leverage common cases, without hand-editing the JSON
tree of a full `save-edit`:

| Subcommand                                | Purpose                                         |
|-------------------------------------------|-------------------------------------------------|
| `list-pcs <save>`                         | Enumerate PCs with HP/PSP/XP/item count         |
| `list-items <save> --pc N`                | One PC's inventory with `syms/items.toml` names |
| `find-empty-slots <save>`                 | Safe `edit-item` targets (qty=0 slots)          |
| `edit-pc <save> --pc N ...`               | HP/PSP/stats/XP edits with combat ↔ character sync |
| `edit-item <save> --pc N --slot K ...`    | One slot's id/qty/charges (no chunk growth)     |
| `give-item <save> --pc N ...`             | Append a new item to a PC's chain (chain-invariant validated) |

These work for **DS2 active party** (CHARSAVE-based) and for
**DS1 inactive char templates**. They do **not** work for the
DS1 active party, which lives in `DARKRUN.GFF` (see next).

### `scripts/ds1-party-edit.py`: the DS1 active-party tool

DS1's active party (the PCs Brandon plays as) is stored in
`DARKRUN.GFF` SAVE/5 (combat sub-blocks) and SAVE/6 (character
sub-blocks), not in `CHARSAVE.GFF`. The
`scripts/ds1-party-edit.py` script edits party PCs directly
in those chunks, writing both `DARKRUN.GFF` and `SAVE01.SAV`
together so edits survive a reload.

```sh
ds1-party-edit.py --darkrun DARKRUN.GFF list                                      # 4 party PCs
ds1-party-edit.py --darkrun DARKRUN.GFF show Gerakis                              # full record
ds1-party-edit.py --darkrun DARKRUN.GFF edit Gerakis --hp 999 --max-hp 999        # stat-bypass damage
ds1-party-edit.py --darkrun DARKRUN.GFF edit Gerakis --weapon-dice 5 --weapon-sides 20 --weapon-bonus 50
ds1-party-edit.py --darkrun DARKRUN.GFF restore                                   # roll back
```

Full walkthrough: [`docs/cookbook/edit-ds1-party.md`](
../../docs/cookbook/edit-ds1-party.md). The save-file layout
this rests on: [`docs/reference/file-formats.md`](
../../docs/reference/file-formats.md) §3. Engine quirks bystanders
should know about: [`docs/reference/engine-quirks.md`](
../../docs/reference/engine-quirks.md).

---

## Semantic diffs

`scripts/save-semantic-diff.py` diffs two DARKRUN-shape saves and
annotates each changed byte range with field meaning from
`syms/save-fields.toml` (confidence + evidence per row). Pass
`--game ds1` or `--game ds2` to select that game's rows. Uncovered
ranges print as UNKNOWN. Do an action in-game, save, diff against
the pre-action save, and confirmed findings become new catalogue
rows.

## What's known about SAVE-chunk structure

The [DS1 SAVE chunk map](../../docs/reference/file-formats.md#32-darkrungff-save-chunks)
lists all 60 entries from the executable's address and size tables.
`SAVE/1` contains actor draw records. DS1 `SAVE/7` is the item
pool, and the draw records index `SAVE/8`. DS2's actor records
instead index the visible-object array in `SAVE/7`.

SAVE/5 (58-byte combat records: stats at 34..39, name at 40..57)
and SAVE/6 (character sub-blocks) are verified via
`scripts/ds1-party-edit.py`. For the DS2 active party layout, see
[file formats §3.5](../../docs/reference/file-formats.md#35-ds2-contrast).

## Roundtrip

```sh
python3 save-inspect.py roundtrip <file>   # decode -> re-encode -> verify byte-identical
```

A chunk without decoded fields (`SAVE`, `ETAB`, `SPST`, `CACT`, `PREF`,
`GREQ` and unknown kinds) is shown as `raw_hex`. If it is longer than 128
bytes, that is a preview; all of it is in `_raw_bytes_hex`, or in
`_full_raw_hex` for an unknown kind. To change such a chunk, replace
`raw_hex` with the full new bytes.

## Smoke test

```sh
python3 save-inspect.py /path/to/CHARSAVE.GFF --pretty | head -40
```

`python3 scripts/save-inspect-selftest.py` runs the tool's own checks.

## Implementation note

`save-inspect` parses GFF directly in Python rather than shelling
out to `gff-cat`. `CHARSAVE.GFF` only ever uses indexed chunks
(no `GFFI` segmented cross-reference), so a small embedded parser
is sufficient and avoids subprocess overhead. If we ever need to
inspect a save type that uses segmented chunks, the embedded
parser can be replaced with `gff-cat info --json` and `gff-cat list --json` calls or a Python
binding to the `gff-edit` Rust crate.
