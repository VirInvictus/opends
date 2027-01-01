# gpl-text

Fixed-length GPL string editing for *Dark Sun: Shattered Lands* and
*Wake of the Ravager*: list the string operands inside a GPL/MAS
chunk, replace one with a text of the same length, or export every
string to JSON, translate, and import them all at once. The names of
creatures, objects and DS2 spells can be exported and imported the same
way.

Part of the [OpenDS](../../README.md) community toolkit. The
editing rules are a port of TimQuester's DarkSunTools
`GPLDocument` validate/apply layer (Apache-2.0; credited in
[`../../CREDITS.md`](../../CREDITS.md)): same character count
implies the same packed byte count, only 7-bit symbols are
representable, and the 0x03 terminator may never appear in text.
Shorter text needs `--allow-shorter` ([below](#shorter-text)). Longer
text is a `gpl-asm` detour job (see
[`../../docs/reference/detour-repairs.md`](../../docs/reference/detour-repairs.md)),
not a string edit.

Uncompressed (0x02) string spans are refused since 0.1.1: the
engine's kind-2 form cannot terminate (gpl-vm.md; opends #54/#59).

## Usage

List the strings of a chunk:

```sh
gpl-text list /path/to/GPLDATA.GFF --kind GPL --id 141
#0    offset 0x0201 packed  55B chars 61 Compressed "Give us a good show -- draw the battle out enough to make it "
...
```

Edit one string (exactly the original's character count):

```sh
gpl-text edit /path/to/GPLDATA.GFF --kind GPL --id 141 \
  --index 4 --text "I see you made it. Well, back to the 'pens until the next bout!"
```

`edit` checks the text (character count, 7-bit, no terminator), then
disassembles the edited chunk again and refuses to write unless every
instruction is where it was and every string reads as intended. It
writes the GFF in place, or to another file with `-o`. If a chunk has
an instruction that cannot be decoded, only the strings before it are
listed, with a warning.

### Translate many strings

```sh
gpl-text export GPLDATA.GFF --all -o strings.json
# fill in "replacement" for the strings to change
gpl-text import GPLDATA.GFF strings.json --dry-run
gpl-text import GPLDATA.GFF strings.json -o GPLDATA-new.GFF
```

`export` takes one chunk with `--kind` and `--id`, or every script with
`--all`, and never overwrites an existing file. Each string looks like
this:

```json
{
  "kind": "GPL",
  "id": 141,
  "index": 4,
  "payload_offset": 750,
  "packed_len": 57,
  "sub_type": "compressed",
  "original": "I see you made it. Well, back to the 'pens until the next fight.",
  "replacement": null
}
```

Only `replacement` is for editing; null leaves a string alone. The
other fields identify the string, and `import` refuses the table if any
of them does not match the GFF, for example because it is from another
version of the game. An import is all or nothing: one bad entry and no
file is written. The file starts with `"schema_version": 1`.

A write goes to a temporary file first and then replaces the target, so
an interrupted one leaves the old file whole.

### Shorter text

By default a replacement has exactly as many characters as the original;
pad it with spaces. With `--allow-shorter`, `edit` and `import` also take
shorter text. The freed bytes are skipped with a `gpl jump` to the next
instruction, so nothing else in the script moves.

```sh
gpl-text edit GPLDATA.GFF --id 141 --index 4 --text "Well fought!" \
  --allow-shorter -o GPLDATA-new.GFF
```

- It has not been tried in the running game yet. Keep the original file:
  a shortened string cannot get its old length back.
- It works for strings of `gpl print string` and `gpl string copy` in
  `GPL` chunks. Menu texts, strings inside an expression and `MAS` chunks
  are refused.
- The last instruction of a script is refused: there is nothing after it
  to jump to. Every shipped script ends in `gpl exit gpl`.
- The jump needs three bytes. If the new text frees only one or two, the
  tool says so: pad it to the full length or shorten it further.

### Names

Some names are not in the scripts. Creatures and other named objects are
in `SEGOBJEX.GFF` (DS1) and `OBJEX.GFF` (DS2), the DS2 spells in
`RESOURCE.GFF` (`RESFLOP.GFF` on floppy).

```sh
gpl-text names-export OBJEX.GFF -o names.json
# fill in "replacement" for the names to change
gpl-text names-import OBJEX.GFF names.json --dry-run
gpl-text names-import OBJEX.GFF names.json -o OBJEX-new.GFF
```

```json
{
  "kind": "RDFF",
  "id": 403,
  "field": "creature",
  "offset": 43,
  "max_len": 15,
  "original": "Umber Hulk",
  "replacement": null
}
```

- `field` is `creature`, `object`, `spell` or `spell_short`.
- A name may be shorter than the original, and as long as `max_len`: 15
  characters for creatures and objects, 31 for a spell and 8 for its short
  form. It needs printable 7-bit characters and cannot be empty.
- As with strings, one bad entry stops the import, and a table from
  another version of the game is refused. Nothing but the changed names
  differs in the new file.
- New names have not been tried in the running game yet.
- Item names are text chunks: use `gff-cat dump-text` and `pack-text` with
  `GPLDATA.GFF` (DS1) or `RESOURCE.GFF` (DS2).

## Tests

```sh
cargo test -p gpl-text
```

They cover the refusals, single and batch edits on a small synthetic
GFF, and, when the games are in `.games/`, an export and import of
every shipped string and name that ends byte-identical, and shorter text
for strings all over the shipped scripts.
