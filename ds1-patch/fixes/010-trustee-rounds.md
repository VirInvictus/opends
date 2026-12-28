# fix.ds1.trustee-rounds -- WITHDRAWN (0.2.0-beta.8)

The Trustee-stall repair shipped in beta.3 and is withdrawn in
beta.8: the permanent stall it repaired cannot happen in the
original scripts. This file stays as the corrected trace record.

## What we believed (2026-11-17, issue #23)

Relayed from the [Obsidian Edition](https://github.com/daaki85/darksun-obsidian-edition)'s
findings via yuan-ti (known-bugs.md 3.6 row 8), then confirmed by
our own trace: the Trustee's rounds state counter `GNUM[20]` is
driven negative by GPL 137's knock-fight path (@0x1740, an
unguarded `word minus equal GNUM[20], 2`), a negative state matches
no corner arm in GPL 8's rounds switch, and on a fresh load the
uninitialized corner pair (0, 0) sends him to a tile he can never
reach, so the +-1 arrival check never succeeds, the state never
advances, the busy flag `GF[51]` (cleared only by GPL 8's state-0
arm @0xedc) never lifts, and his dialog sticks at "I'd love to talk
more, but I have to get back to work". The beta.3 fix guarded the
writer: below 2, the knock clamps the state to 0.

## The correction (2026-12-28)

Arkana Mechanika cross-checked the reported script bugs against the
original scripts (email 2026-12-27) and read the switch differently:
the corner picker ends in a default case at 0x1020 that sets the
corner to (111, 87), so states 1, 5 and the negative ones all get a
real corner instead of the stale (0, 0) pair. Re-verified here
against the canonical GOG 1.10 chunk; the correction holds.

Our 2026-11-17 trace stopped reading at 0xf3a (case 7's arm) and
never walked the rest of the construct. The switch actually spans
0xeca-0x102d: `compare GNUM[20]`, the seven `ifcompare` arms (states
0, 2, 3, 4, 6, 7, 8), and then `gpl orelse 0x102d` at 0x1020 -- the
switch default. Case 8's arm (the gate-open scene) falls through
into the orelse, which is why it was easy to miss. `orelse`
semantics: if a previous arm matched, jump to the operand (here the
`cmpend` at 0x102d); if nothing matched, fall through into the
following block, which sets `LNUM[2] = 111`, `LNUM[3] = 87`. The
semantics are confirmed empirically: 49 orelse sites across 34 DS1
chunks, every operand landing exactly on the following block's
`cmpend`, all in authored-dialog default positions (a plain jump
would dead-code dozens of designer lines), plus the engine's own
`DecodeOrelse` symbol in the DSO research table.

So from a negative state the Trustee walks to (111, 87) -- state 6's
own valid post corner -- arrives, and the walk loop's advance logic
walks the state back into range: the `GF[52] == 0` path increments
and clamps `> 5` to 0; the other path sends `< 2` to 5 and otherwise
increments. Within a round or two the state reaches 0 again, the
state-0 arm clears `GF[51]`, and the busy line lifts. The knock
path's unguarded subtract is real and still drives the state
negative, but the excursion is a harmless transient that self-heals;
there is no permanent stall to repair.

## Disposition

Fix withdrawn from the manifest in 0.2.0-beta.8 (module deleted,
this record kept). QA packet check R became an observation check:
the spring runtime pass (#18) can confirm the recovery live -- the
Trustee should keep working his rounds with no patch present. A
stall there would refute this correction; report it.
