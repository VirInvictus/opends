# fix.ds1.slave-follow -- WITHDRAWN (0.2.0-beta.8)

The battlefield-slave follow re-issue shipped in beta.4 and is
withdrawn in beta.8: its carrier block (MAS 9 @0x9e-0xbe) is
unreachable in the original scripts, so the patch could never fire.
The root-cause row stays open pending the runtime pass (issue #18).

## Symptom (relayed from our own sweep triage)

After the player leaves region 9 (the battlefield) and returns, the
freed slave (-198) stays where he was instead of following the
party. Candidate origin: docs/reports/ds1-sweep-triage-2026-10-07.md
row 1b. Whether the symptom itself occurs is now an open runtime
question (see below); it has never been observed in play.

## Cause (unchanged, still believed)

The follow order (`follow GNAME[37], NAME(-198)`) is issued exactly
once, at GPL-132@0x38b, when the slave is first freed. Nothing in
the region's scripts re-issues it when region 9 reloads: the
region-load master script (MAS-9) re-registers the attack triggers
on the three slaves/elves (@0x46-0x5d) but carries no follow for
-198.

## The correction (2026-12-28)

The beta.4 fix appended the follow to MAS-9's post-raid ordering
block (@0x9e-0xbe), gated on the raid flag `GF[5] == 1` at 0x95,
and recorded an open question: whether `GF[5]` survives a zone
transition or is re-set mid-stay determines whether the gate ever
opens. Arkana Mechanika's script cross-check (email 2026-12-27)
answered it pessimistically and correctly: the gate never opens.
Re-verified here against the canonical GOG 1.10 chunk.

`0x5e` clears `GF[5]` (`gpl load variable 0i8, GF[5]`)
unconditionally on every MAS 9 run. Every execution path from 0x5e
to the test at 0x95 contains only comparisons and trigger
registrations -- there is no writer of `GF[5]` in between, and the
first `gpl global sub` sits at 0xcc, after the test. Triggers
registered earlier in the script fire on later game events, not
during the script's own execution. So at 0x95, `GF[5]` is always 0
in the same run that cleared it, and the @0x9e-0xbe block
(`goxy 68, 2` for the departed elves -199/-200 plus their
`noorderstrigger` calls) is dead code.

Two implications:

1. The beta.4 fix appended to a block that can never execute; the
   patch was a no-op by construction.
2. The dead block is the original game's own code: the shipped
   engine never repositions -199/-200 to their post-raid spots from
   here either. Whether the elves are positioned elsewhere or the
   ordering is an original defect is unexamined.

## Disposition

Fix withdrawn from the manifest in 0.2.0-beta.8 (module deleted,
this record kept). The root-cause row stays OPEN: the follow
re-issue needs a live carrier block, and the symptom itself needs
runtime confirmation first -- the engine may re-issue follows at
region load on its own, in which case there is no bug here at all.
QA packet check F became an observation check for exactly that:
free the slave, leave region 9, return, and record what he does
with no patch present.
