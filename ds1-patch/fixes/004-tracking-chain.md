# fix.ds1.tracking (BETA: UNTESTED; encoding corrected v0.2.0-beta.5)

**Status**: beta, disabled by default, untested at runtime (gate
steps 1-3 passed; the DOSBox QA packet is pending). The beta.4
class-slot encoding was malformed (an extra `8c 20` turned the
intended range test into a bitsnoop call); corrected 2026-12-19
to Calvin's exact expression bytes before any runtime QA ran with
the fix enabled -- note the beta.4 QA session DID enable all ten
fixes, so that session's site-T result is invalid for this fix.

**Bug** (new discovery, Calvin Rodo / yuan-ti): the ranger
tracking roll over region 8's bodies (GPL 210) can never succeed.
Three stacked faults: the ranger test reads the class-bits word
off the combat record instead of the sheet; the three class-slot
bonus tests bit-test class codes (13-16) against the 0x200
ranger bit, which is always false because a code is not a
bitmask; and the roll is inverted (success required the score
under the roll, so high Wisdom made it harder).

**Cause and fix**: the ranger test follows to the sheet's
class-bits field (the 0x200 bit is then the correct ranger
semantics); the three bonus tests become (code > 12) and
(code < 17), encoded with the expression grammar's own logical
and (opcode 0xD5 between two parenthesized comparisons, per
gpl-vm.md §3); the roll swap is same-length. Four detours + one
same-length edit; no address moves. CORRECTED 2026-12-19 (before
any runtime QA): the beta.4 replace blocks had inserted a stray
`8c 20` (RETVAL -> execute gpl bitsnoop) in front of the
comparison chain -- bitsnoop is a bitmask-inclusion test
(gpl-opcodes.md), not a logical AND, and with it the engine would
have evaluated bitsnoop(code > 12, <swallowed tail>) instead.
The corrected bytes are Calvin's exact `GplRepairs.cs` encoding
(ours was the deviation, not his). Caught by the Obsidian
Edition's static review of the beta.4 packet; reproduced with our
own gpl-disasm before the fix; the corrected body assembles
byte-identically through gpl-asm and disassembles as the clean
`(.71.35 > 12) and (.71.35 < 17)` tree.

| Site | Kind | Change |
|---|---|---|
| GPL-210@0x5FD | detour | ranger class read: combat record -> sheet |
| GPL-210@0x60C | detour | class slot 1: bit test -> 13-16 range |
| GPL-210@0x622 | detour | class slot 2: bit test -> 13-16 range |
| GPL-210@0x638 | detour | class slot 3: bit test -> 13-16 range |
| GPL-210@0x6CC | same-length | roll direction: RAND(20) < score |

**Expected patched chunk**: GPL 210, 1869 -> 1967 bytes (the
corrected detours are 2 bytes shorter each), sha256
`161adc1d7ad7f864ec9bb1f225dcb1e06ac0165c6c647fc93c043b84b7a747eb`
(applied to the GOG 1.10 chunk 2026-12-19).

**Credit**: Calvin Rodo, yuan-ti (`GplRepairs.cs`, MIT; the
corrected class-slot bytes are his encoding verbatim -- the
deviation was ours); field meanings and the class-bit table per
docs/reference/gplx-field-map.md. Encoding-correction catch: the
Obsidian Edition's static review
(`reports/community/2026-11-24-opends-darkfix-beta-qa.md`). QA:
the packet, docs/qa/qa-packet-ds1-script-repairs-beta.md (site T,
re-run required after the re-encode).
