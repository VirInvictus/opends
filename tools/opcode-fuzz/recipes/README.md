# opcode-fuzz recipes

A recipe is a small `.asm` chunk that runs one opcode by itself, so that
its effect can be seen. None works yet; `byte-inc.asm` is a sketch of the
form.

Recipes are plain `.asm` files (decided 2026-12-30). Two things are
missing:

1. **Short lines and raw bytes in `gpl-asm`.** It reads the full listing
   that `gpl-disasm` prints, with offset and opcode byte on every line. A
   recipe should need neither, and should be able to place a raw byte
   (`db 0x05`). `opcode-fuzz probe --asm-file` already reads short lines,
   but no raw bytes between them.
2. **A visible effect.** Script variables are not in `DARKRUN.GFF`, so a
   recipe has to end with something the world state records, such as
   `gpl request 5`, which switches an object's state.

The 15 opcode bytes without a name (0x26, 0x4a, 0x4c to 0x4e, 0x53, 0x55
to 0x57, 0x60, 0x71 to 0x75) need no recipe: the
[dispatch tables](../../../docs/reference/dispatch-table-ds2.md) show that
the engine does not implement them. Recipes are for checking what the
named opcodes really do.

Until then, use `probe` or edit a chunk by hand: see the
[opcode-fuzz README](../README.md).
