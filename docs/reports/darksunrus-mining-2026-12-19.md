# darksunrus mining, 2026-12-19 (issue #64)

First-pass mining of
[artnavsegda/darksunrus](https://github.com/artnavsegda/darksunrus)
(2026-11-28, MIT, C#), the active public yuan-ti continuation, done
as issue #64's pass with a fresh shallow reference clone at
`.darksunrus/` (read-only). Method: one read-only research agent
over the whole repo, dispositions checked against our references
(the clone's own GPL disassembler is independent of ours, which made
the convergence checks below meaningful), coordinator arithmetic
re-verified. Findings dispositioned per the audit vocabulary; the
verify-first items are NOT folded into reference docs from this
report alone.

## 1. The kind-2 dialect landscape (feeds opends #54)

The headline finding. Two shipped fan translation dialects now
exist alongside the original engine's broken latent kind-2 form
(the shift-not-rotate reader documented in gpl-vm.md 0x2C):

- **Dark Sun Recompiled's dialect** (already on record, #59):
  plain 8-bit bytes with a real 0x03 terminator, produced by NOPing
  the `shl dl,2` in the reader.
- **The STORM TEAM 90s Russian DOS translation** (new to us):
  ships kind-2 strings as CP866 with the ROTATE-LEFT-2 reading --
  14,050 strings across GPL/MAS chunks, with their DSUN.EXE
  patched in place (~8,384 bytes of edits, string pool relocated
  into a zeroed cave at 0x51E1C). For their strings to render, their
  patched EXE must decode with a rotate (our shift reading means a
  stock-engine decode of their data yields garbage): i.e. their
  patch necessarily includes a decoder-loop fix. We have not seen
  their EXE; the encoding facts are from darksunrus's MEMO
  (`MEMO.md` 711-731), and STORM TEAM's assets stay private by
  their choice -- the encoding facts are publishable, the assets
  are not.
- **darksunrus itself** reads AND writes kind-2 with the same
  ROL2 + CP866 + decoded-0x03-terminator convention, and cites the
  engine mirror "gpl_map_raw_char, 043D:396B: rotate left 2".
  Coordinator arithmetic check: darksunrus's code base 0x97d0 +
  0x396B = **0xD13B** -- exactly the helper entry our #65 trace
  identified (18 bytes before the 13-byte pattern site at 0xD14D).
  So their "rotate left 2" label points at the very bytes we
  byte-corrected to a shift: darksunrus inherited the same misread
  (as did DarkSunTools' codec comment and our own pre-#59
  decoder).
- Their own PUBLIC translation patch does not use kind-2 at all:
  kind-5 packed + Latin-glyph-to-Cyrillic remap + a replaced FONT
  100, with the public EXE patch being 647 ASCII data edits and
  zero decode-loop edits (checked programmatically per their MEMO
  412-432/484-487). No contradiction with our #59 shift reading.

**Consequence for #54's support decision**: any kind-2 support
shape now has to name its dialect. The two shipped fan dialects
disagree with each other (ROL2+CP866 vs plain-8-bit) and both
disagree with the original engine (unterminating shift). Our
current shipped position -- gpl-disasm decodes the original
engine's shift semantics with the cap behavior, gpl-asm/gpl-text
refuse to emit the form -- remains the only engine-faithful one; a
future decoder-side dialect flag (`--kind2-dialect=`) is the
natural extension if Recompiled-tooled or STORM TEAM data ever
needs reading, and encode support should stay refused until a
concrete target exists.

## 2. The Region Node Map (adoption candidate)

Their region-connectivity tool derives a TELEPORT graph entirely
from static analysis: disassemble each region's `MAS ` chunk (id ==
region id) with their own GPL disassembler, worklist-walk
calls/jumps/MENU-targets plus 13 trigger opcodes with hardcoded
operand positions, and treat `TELEPORT` (0x5E) with args[0] ==
32766 (the party selector -- matches our gpl-vm.md) as a directed
edge with x,y plus the enclosing trigger rect. Edges carry
transitions, geographic flag, and an exit side (centroid of the
largest trigger rect snapped to a cardinal), with two curated
seed lists for DS1's non-geographic pairs
{(45,11),(45,8),(45,31),(45,3),(11,43),(43,10)} and cardinal
overrides {(41,40) N, (40,41) S, (40,38) S, (38,40) N}.

Their GPL disassembler is original-engine-faithful and INDEPENDENT
of ours -- operator bytes 0xD1..0xDF identical to our gpl-vm.md
table, same expression grammar, same 7-bit packed strings, same
SETRECORD 0x8000 case. The convergence is corroboration of both
implementations, not derivation (theoretics aside, the repo
history and style are their own).

**Adoption recommendation** (not acted on this session): regenerate
the connectivity graph with OUR gpl-disasm into
`docs/catalogues/world-graph-ds1.md` -- our world dump has trigger
registrations but no derived connectivity, and this is the first
public mechanism for it. Their curated exception lists are usable
seed data. Spot-check 2-3 edges against the game before treating
the graph as authoritative (their disassembler's trigger-op
operand indices are hardcoded, a wrong index would silently bend
edges).

## 3. Verify-first deltas against our reference docs

Small divergences between their read and ours, none folded into
our docs from this report (each needs one static check or one
DSUN.EXE read first):

- **0x70 usewithtrigger operand order**: they read it as
  (obj_a, obj_b, handler, gpl) -- objects FIRST; our
  region-formats.md records "two object operands" without
  positions. One handler-code read settles it.
- **MENU entry cap**: their parser says 25; our gpl-vm.md 0x48 row
  says "up to 24 entries". One off-by-one somewhere; check the
  engine's loop bound.
- **Draw-y source**: they compute the engine's entity draw-y as
  the OJFF word at +4 plus the OJFF byte at 0x0A and state "ETAB
  byte 4 not used", citing 1DF3:1073 -- our region-formats §3
  zpos row may conflate libgff naming with the actual draw path.
  One DSUN.EXE read settles it.
- **DS2 TEXT encoding**: their analysis says DS2 TEXT chunks are
  CRLF Latin-1 LINES, not NUL-terminated records like DS1 -- our
  file-formats TEXT row doesn't distinguish. Quick static check
  against `.games/ds2`.
- **DS2 inline dialogue**: their ds2-analysis shows dialogue
  living INLINE in DS2 bytecode (PRINT_STRING runs, ENTRY(text=...),
  STRING_COPY) -- a DS2-catalog fact ours doesn't record
  (corpus-scale numbers they give: 9,726 dialogue strings /
  692,610 chars, 3,974 menu strings -- recount with our tools if
  adopted).
- **DS2 UI string range** (~0x4CD00-0x4F850 in their read of
  dsun.exe) and their open DS2 item-name mapping question (TEXT
  1000 vs RDFF index vs ITEMS.BIN pairs) -- check whether our
  item-catalogue-ds2 provenance already resolves the mapping.

## 4. Known already / corroboration

- Their DS2 container survey (RGNxxx/RGN0FF, MAP vs RMAP, RNME,
  ETME/DARKRUN, ALL 1..5, CHARSAVE, the ~2MB/533-resource
  GPLDATA) matches our region-formats and file-formats records.
- Their GPL grammar is convergent with ours (see §2).
- Their DS2 "script decoding incomplete" admission is about the
  same DS2 divergences our gpl-vm.md already records (the SEARCH
  10-forms / REQUEST notes) -- we know more there than they do.
- Their GplRepairs is our darkfix catalog (known, credited through
  the yuan-ti lineage).

## 5. Intentional divergence (one-liners)

Godot 4.7/.NET 10 engine; A* pathing with a MoveCompare guard
instead of the ported DSUN pathfinder; a GPL assembler round-trip
in their ModTool; zoom/journal/key-list/script-debugger QoL; the
Obsidian-style visual effects; AIL2.NET + NukedOPL3Sharp +
MeltySynth audio stack; a locale/corpus mod layer; DS1-only scope.

## 6. Verify-first engine facts from the translation pipeline

Their relocation tool (`ru_transform.rs`) rebuilds GPL chunks for
long strings -- recalculating jumps/menus/local calls and
redirecting cross-chunk `gpl global sub` calls via an old-to-new
offset map. That is a working GPL assembler/linker whose
existence corroborates our gpl-asm direction. Three engine
addresses it names are verify-first (not ours until read): the
0x49c00 class-name table lead, the 0x4aeae psionic name pool, and
the engine gluing the suffix "COMPUTER CONTROL IS " at 0x4a434.
(Their 0x44f90 pointer-table cite is already ours:
screen-flow.md.)

## Disposition summary

| Disposition | Items |
|---|---|
| adoption candidate | region-graph regeneration (§2) |
| update #54 context | the two-dialect landscape (§1) |
| verify first | §3's six deltas + §6's three addresses |
| known already / corroboration | §4 |
| intentional divergence | §5 |

## Filing

Landed as a comment on opends #54 (the dialect landscape) and #64's
closure note; the adoption candidate and the verify-first deltas
stay on the record here. Sources: the fresh clone
(`.darksunrus/`, files cited per finding) and our own reference
docs; coordinator arithmetic on the 043D:396B cite re-verified
(0x97d0 + 0x396B = 0xD13B).
