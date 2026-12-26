# fix.ds1.script-repairs

**Bug**: three script-level defects from the 2026-10-07 DS1 sweep
triage (docs/reports/ds1-sweep-triage-2026-10-07.md): a trigger re-arm in
the Lava Rifts occludes the ranger's own handler with the hermit's
(the endless-dialog-loop and duplicate Iron Necklace bug); a
Linara conversation route dead-ends with no menu after the extract
delivery (the Jasmine spellbook topic never becomes discussable);
and the final battle's inter-stage time gate holds the next stage back
when a stage is cleared too quickly.

**Repro**: the static proofs are in the triage doc (byte-level
readings of the three sites plus the flag/registration censuses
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

3. **Final-battle stage gate** (`GPL-62@0x10f1`): each
   stage-advance handler records the clock and arms `noorder-
   strigger 4345, 62, -1297`; entry 4345 checks whether a full
   window (clock/20) has elapsed and, if not, executes
   `gpl exit gpl`. The script stays registered, so the engine runs
   4345 again on the object's next idle pass until the window has
   elapsed, and only then does the next stage spawn. This matches
   the community report ("dragging out each fight works around it":
   a slow clear leaves no window to wait for). Fix: the arm's entry
   4345 -> 239, the driver handler the gate would eventually arm, so
   the chain advances immediately. What changes in play is the loss
   of the intended inter-stage pause. *(Corrected 2026-12-26, issue
   #109: this file said the early exit killed the chain for good.
   The engine trace in `docs/reference/exploration-flow.md` 6.1
   shows it retries. The patched bytes are unchanged.)* This repair is the
   one member of the final-battle family with a proven faulty
   datum; the other five variants are triaged in the sweep doc
   (two no-static-site negatives, one engine-side, one text-only,
   one documented-not-patched).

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
both (the composed patched `GPLDATA.GFF` hash
`2c851deeaafcde86d5eba118e1d62f5d7320a3c6f47cffdb719b2590a9fa315f`
is the applier selftest's regression pin), and purists can still
disable either fix in `manifest.toml`.

## Details

Authoring ran the standard data-surface pipeline: every edit's
`expect` bytes were verified against the canonical install; the
patched file re-disassembles 250/250 chunks aligned and the three
sites decode as intended (the orphaned gate body at GPL-62@0x10f9
is never called). The applier selftest pins the composed patched `GPLDATA.GFF`
hash for the default enabled set (001 + 002 together,
`2c851dee...` above); this fix alone patches to
`482796e3da9f27b1feee5dce5cc8db59ecfaf2b5e75b8ff760180f7578111a95`.
