# fix.ds1.script-repairs

**Bug**: two script-level defects from the 2026-10-07 DS1 sweep
triage (docs/reports/ds1-sweep-triage-2026-10-07.md): a trigger re-arm in
the Lava Rifts occludes the ranger's own handler with the hermit's
(the endless-dialog-loop and duplicate Iron Necklace bug); a
Linara conversation route dead-ends with no menu after the extract
delivery (the Jasmine spellbook topic never becomes discussable).

A third edit, for the final battle's stage gate, was part of this fix
until 0.2.0-beta.6. It is now the separate, disabled
[`fix.ds1.stage-gate`](013-stage-gate.md).

**Repro**: the static proofs are in the triage doc (byte-level
readings of the sites plus the flag/registration censuses
behind them); the in-game scene confirmations ride the Phase 10
playthrough, as with 001.

**Cause and fix**, one edit each (all same-length: only the 2-byte
entry/operand immediate changes, opcode and chunk bytes ride in
the fingerprint):

1. **Hermit/ranger occlusion** (`GPL-100@0x684`): the ranger-leave
   re-arm executes `inlostrigger 86, 100, NAME(-21), 7`, arming
   entry 86, which is written entirely for the HERMIT (hermit
   lines, the Iron Necklace give at 0x195). The region master
   (MAS-27) already registers the ranger -21 to 100@445; the
   re-arm occludes it, so every approach replays the hermit scene
   and the drop fallback spawns a duplicate necklace. Fix: entry
   86 -> 445. Safety: identical to the `fix.ds1.deadtriggers`
   design: under keep-first registration semantics the edit is a
   no-op (the correct registration stands), under keep-last it is
   a restoration.

2. **Linara dead-end** (`GPL-68@0xaa`): the router sends
   `GNUM[55]==2` (extract delivered) to `local sub 4942`, a single
   thank-you line with `local ret`: no menu, no exit branch. A
   player who delivered the extract before rescuing Jasmine is
   locked out of the spellbook topic. Fix: sub 4942 -> 209, the
   general menu every other branch of the same conversation uses;
   LFLAG recomputation at entry keeps the already-delivered
   entries hidden. Safety: if the bug theory were wrong, the
   observable delta is the full menu appearing where a dead end
   stood; the thank-you line is the only content lost.

**Surface**: GPL (`GPLDATA.GFF`)

**Verified on**: GOG 1.10 (DS1)

**Default**: on

## Composition (2026-10-07, same day as the disabled ship)

v0.1.2 shipped this fix disabled because spec 5 then refused any
second enabled fix on one target file. The rule was amended the
same day (Brandon's call): disjoint same-file fixes now compose.
The applier merges every enabled fix's edits into one write per
file (re-checking each fingerprint in sequence), journals the
merged patched hash, and still refuses overlapping ranges at
check time with the offsets named. v0.1.3 ships this fix ENABLED
beside `fix.ds1.deadtriggers`: the default enabled set applies
both. The applier selftest pins the composed `GPLDATA.GFF` hash
(`03524211766e950f67272ca3bc0009b46047e82ae6fe0be1b79a06134eb4ae46`
since 0.2.0-beta.7, `2c851dee...` before), and purists can still
disable either fix in `manifest.toml`.

## Details

Authoring ran the standard data-surface pipeline: every edit's
`expect` bytes were verified against the canonical install; the
patched file re-disassembles 250/250 chunks aligned and both sites
decode as intended. This fix alone patches to
`14f2060e2c1f925e6551536fcc4de1a6b7e99e5fdbbb18f7e314d5757862d41b`.
