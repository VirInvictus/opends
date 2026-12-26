# Ledger cross-check, 2026-12-19 (issue #62)

Row-by-row cross-check of the two community original-engine bug
ledgers against our catalog, the follow-up the 2026-12-19 mining
audit scoped out (see
[upstream-mining-2026-12-19.md](upstream-mining-2026-12-19.md)
§Coverage limits). Method: two parallel read-only research agents --
one per ledger -- with a shared scratch ledger, matching on engine
behavior against ALL of known-bugs plus the relevant reference
docs; the coordinator deduped overlaps and folded the catalog.
Address-level re-verification was deliberately out of scope: rows
resting on the source's word alone carry the verify-first mark, not
a trace.

## Ledgers and counts

| Ledger | Rows | covered | new | verify-first | contradicts | divergence |
|---|---:|---:|---:|---:|---:|---:|
| Obsidian Edition GAME-BUGS.md (`853ae470`, 334 lines -- 170 rows, larger than the audit's ~90 estimate; coordinates live in their linked DEVELOPMENT-*.md docs, not inline) | 170 | 46 | 88 | 33 | 2 | 1 |
| Arkana ORIGINAL_BUGS.md (v0.9.7.7 `1ce0ea8`; 71 kept rows verified 2+3+2+5+4+3+48+4; the 47 "Fixed" ids map 1:1 onto kept rows -- the Fixed-mode documentation is the ledger's own tail, no separate page) | 71 | 19 | 42 | 8 | 2 | 0 |
| **Combined (before overlap dedupe)** | **241** | **65** | **130** | **41** | **4** | **1** |

Deduped: OE credits nine of its rows to Arkana's kept-bugs list
(Extra-HP renewals, area-spell gaps, free-attack lookup, halfling
sling, thri-kreen bite race, sent-to distance, the "EXP:" line,
recent-spells panel, talk-menu paging) and thirteen more rows
overlap across the two ledgers (shop stack sell/buy, multi-shot
cancel, Energy Containment, XOR 166B5/16B58, 300 picture slots,
stale creature AC = npc-gear-unworn, Extra-HP 7872Fh = Arkana's
BeforeRemove at the same file offset, occupied-exception-never =
area-spell gaps, save-byte format rows, DELETE-scroll + thief-0
already ours). The catalog folds below are deduped on those flags.

## Contradictions (recorded open, with arbiters)

1. **Scare's save is never rolled (Arkana) vs our situational
   modifier framing (known-bugs §3.7(6)).** Arkana: Scare's record
   has the save bit clear, so no creature saves and the level-6
   immunity never comes into play. Ours: framed as executed rolls
   (+100 at level >= 6, -100 below). Both cannot describe the same
   execution path (spell-effects.md gates the save on the savable
   bit before the situational modifier). **Arbiter**: one read of
   Scare's spell-record save byte (the +1Fh bit 0 per OE's record
   format -- object-formats already holds their Scare trace: record
   A0h, bit clear). Arkana's NPP row (descriptor 0x27, bit clear,
   always fails) uses the same mechanism and sides with OE.
2. **Acid Arrow (OE) vs our tick record (known-bugs 3.7(1)
   area).** OE: "after the hit its acid never burned again -- its
   time was a timer that only ended it, nothing spent it a round at
   a time". Ours: "Melf's Acid Arrow ticks pass id 0x12 at 0x789C7"
   -- implying per-round tick damage occurs. Not resolvable from
   docs alone; one handler read settles it.
3. **ITEMS.BIN transfer (OE) vs our two-sample claim
   (object-formats 4.4).** OE's census: 20 weapons crossed as
   another material or kind (bone Long Sword vs the sequel's
   obsidian, Great Axe +3 obsidian...), Draketooth and Dag's Dagger
   lost their STR +3 / CHA +1. Ours: "material byte preserved" from
   TWO sample pairs. Their census is the stronger evidence; our
   claim should be treated as under-sampled until a full pair read.
   **RESOLVED 2026-12-26 for OE (issue #68).** The full read
   ([weapon-transfer.md](../catalogues/weapon-transfer.md)) finds 23
   of 51 weapons changing material, 11 of them to another named
   material and 12 to none. The examples OE names all check out. Our
   count is not their 20, and their list is not in our checkout, so
   the two selections could not be compared row by row. Both lost
   bonuses are confirmed and explained in object-formats 4.4.
4. **Half-blow display (Arkana) vs our formula note
   (screen-flow).** Arkana: only a count above two is told, so a
   slowed character's single half blow reads as a whole attack;
   their cite sub_7B7A1/exe 0x72AB1 + DS:1D46/1D54. Ours:
   attacks = (charrec+0x2A)/2 with ".5" if odd, assembled at
   0x64DB9. Different addresses -- possibly two display sites or a
   mislabel. One byte pass reconciles.

(C3 from the Arkana pass is coordinate-attribution only, not a
contradiction: their SetContext cite exe 0xA744 sits on our
dispatch table's LocalRet row; both sides agree the 16-depth
GlobalSub overrun is unguarded -- gpl-vm.md already records it.)

## Our-doc internal conflicts the cross-check surfaced

Fixed alongside the folds (our labels, not relay content):

- rules-tables.md mapped class ids "12/17 = thief/bard" while
  chargen-flow.md's engine enum says 12 = Psionicist / 17 = Thief;
  OE's psionicist-save row sides with chargen-flow (both route to
  rogue save group 3, which is what our array actually does).
  rules-tables labels corrected.
- rules-tables.md race note "2/6 = dwarf/mul" sides against
  chargen-flow.md's corrected 6 = HALFLING; OE's "dwarf's or
  halfling's" CON-save row corroborates the correction. Label
  corrected. NEW sub-claim flagged verify-first: the CON bonus is
  added AGAIN to the paral/poison/death save for every
  dwarf/halfling (double-add).
- screen-flow.md:391 shows the image text as 'EXP: ' (with space)
  at 0x67CD9 while OE/SLE claim the drawn line lost the space
  ("EXP:1234") -- reconcile which string the drawer uses before
  recording the display bug (verify-first, not folded).

## Catalog folds (2026-12-19, per-row source marks)

Folded into known-bugs.md:

- **New §3.8 "Arkana relay (2026-12-19)"**: the 22 concrete
  engine rows from Arkana's ledger (unarmed stale template
  0x58019; combat-music 2x stride; archer pointer 0x1D5AE;
  random-monster count next slot 0x80DC6; effect-handle rewrite
  overmatch 0x77336; target-Y-twice DS:669F; ring x-twice
  DS:669D; rectangle corner swap 0x59969 (dormant); stale race
  word gate 0x7A6D5; NPP descriptor 0x27 save-bit-clear; save-sum
  unsigned byte wrap (Zenlor independently agrees); halfling
  to-hit junk index DS:1669; move cost below table on direction
  -1 0x59106; free-attack index-vs-handle sub_636D2; multi-shot
  cancel never commits 0x1AE37; NPC gear unworn until first turn;
  kind-69 effect misread 0x7872F; occupied-cell exception never
  applies (the area-spell gap root); Energy Containment blocks
  no-damage powers; picture cache freed only on region entry
  0x25FA6; odd counterpart cells DS:9408; party skill check
  always actor 0 0x801BD).
- **New §3.9 "OE relay part 2 (2026-12-19)"**: the OE-new rows
  not Arkana-deduped -- the verify-first engine set (berserk side
  not restored, quiver turn-end, F10, rest poison pre-cure,
  Absorb Disease +STR, Bless/Aid origin, monster walls,
  Negative Plane Protection save routing, Bestow Curse 0 rounds /
  Remove Curse, party thief roll always member 0, sent-to
  distance, combat-music starter, music -15/fight, floor redraw
  seam, member-inside-person, NPC dress timing, PR-requisite XP
  bonus missing (corroborated by our own AddXP record -- raised
  to covered-by-us)), the concrete data rows (Slay Living 2-16
  vs text 3-17; Great Axe +3 material 0; Quicksilver Glove wood
  -3/-2; leather chest 750; no air-cleric dagger; Alagorn's
  wrong-item stories; Detonate-on-hit), the DS2 set (the 20-row
  PE script group, creation max-HP, message box, voucher
  overflow, inn, Ptar's key, Bloodletter, devourer immunity,
  class lists, Double Spear range, materials, Sunstroke,
  Water of Life, the nine-spells-vs-manual pointer, DEBUG
  strings, icons), the display/UI set (VC DAM material, DAM vs
  Haste/Slow, scroll off-screen, archer pointer text, charges
  byte, CHOOSE grid, shop glow), and the race/sex broadening
  (DS2's 17 sites fold into 3.6(1)).
- **§2.3 upgraded** from OE row 160: hit-spell weapon-charge
  spending now carries its root cause (the use-spending pass runs
  for a hit-carried spell) plus OE's extended item list.
- **§3.7(3) corroboration mark**: Arkana's function name for the
  Share Strength remover (sub_66F8D / exe 0x5CEBD -- our file
  offset, independently named).

Folded into the other references (concrete-coordinate rows):

- **audio-routing.md**: balance sent as controller 7 overwrites
  the volume just set (sub_42393 / exe 0x37793); the FM opener's
  same-word conjunction means voice/sequence start paths never
  run (sub_41C93 / exe 0x37093 + sub_421F9); DS2 sound volume
  defaults half; music volume -15/fight ratchet (OE/PE).
- **presentation-formats.md**: frame-removal size `sbb` low-word
  bug (sub_5E2AD); single-byte move no-op (sub_20B8F /
  0x15F8F); XOR line/pixel read-map quirk (0x166B5/0x16B58);
  wrapped-text justify overrun (sub_1FB9B); the 300-picture
  cache freed only on region entry (sub_30BA6 / 0x25FA6).
- **screen-flow.md**: creation-sheet label terminator one byte
  early (3931:004B/004A; their 4,080-case differential oracle);
  window-list redraw/lookup rows (sub_36F13 / 0x2C313,
  sub_36AF6 / 0x2BEF6); action-menu reopen (DS:9CDC); menu
  paging never reset (DS:1F0B / sub_85A5A / DS:5502); quick-spell
  permission index (sub_5FFBC, their fix names sub_6088F).
- **gpl-vm.md**: the 0x48 Menu row gains the empty-menu infinite
  poll (exe 0xB265/0xCB5B; their recorded stages
  cr16-gpl069/072-e1-fatal); the 0x39 Give row gains the
  past-catalog junk-kind read (GPL 62:5749 gives to 32766 with no
  giver; original Give returns 0 there).
- **exploration-flow.md**: trigger-pool-full insert overwrites
  the node the walk stopped at (exe 0xCD25); use-with second key
  tested only on the list head (sub_14320 / exe 0x9720 -- the
  walker address is already ours from port-digs-2026-09-21).
- **combat-flow.md**: order distance reads the target's Y twice
  (DS:669F) and the ring test passes x for y (DS:669D); the
  fight-music track read uses the ids' word index (2x stride,
  3931:0263/0277/028B).

Not folded (verify-first lists, carried here): OE-word runtime
rows awaiting our read (berserk side, quiver turn-end, F10, rest
poison, Absorb Disease, Bless/Aid origin, monster walls, NPP
routing, Bestow/Remove Curse handler half, party thief roll,
sent-to distance, music starter, floor seam, member-inside-person,
dress timing) and Arkana-word rows without coordinates (sheet DAM
material penalty; printf %n / pad / precision; quiver-empty
turn-end; berserk side; Absorb Disease; rest poison). DS2's
own-volume default and the PE script 20-row group are marked
OE/PE-sourced relay.

## The fold's own corrections

Our rules-tables label fixes (class ids, race 6) are recorded above.
No relay row was folded that contradicts our record: the four
contradictions stay open with arbiters, and the ITEMS.BIN section
gained an under-sampled flag instead of a correction.

## Filing

Landed as the §3.8/§3.9 folds + the reference additions above and
issue #62's closure note. The raw per-row verdict tables (both
agents' full matrices, including every covered-row citation) live
in the session ledger /tmp/zcode-research/opends-depth-ledgers.md
-- /tmp is ephemeral, so the durable record is this report plus the
folded catalog rows themselves.

## Resolutions (2026-12-21 addendum)

Preserver Engine opened issue #66 the day after this report,
offering byte facts keyed to the open contradictions; every offset
re-verified against our own binaries before folding (details in
known-bugs.md §3.10). Two of the four contradictions are settled:

- **Contradiction 2 (acid) -- our side.** The acid tick's damage
  branch (gate at 0x78999, apply_damage call at our recorded
  0x789C7, dword id 0x12 + kind 0x40) confirms Melf's Acid Arrow
  burns every turn; OE's "never burned again" row is refuted for
  DS1. The arbiter read Preserver's relay enabled happened at the
  byte level; the dice word pair (2, 8) vs their "2d4" stays the
  one open detail (callee signature).
- **Contradiction 4 (half-blow) -- both sides.** Overlay 25's
  gated display at 0x72AB1 (compares 0x72AC0/0x72AC3) is real and
  so is screen-flow's 0x64DB9 assembler: two sites, not a mislabel.
  Arkana's cite and our formula note were describing different
  routines.

Contradictions 1 (Scare save bit) and 3 (ITEMS.BIN transfer
census) remain open; §3.10 notes Preserver holds byte verdicts for
several Arkana rows, which may bear on 1.

## Second addendum (2026-12-21, Preserver's follow-up on issue #66)

- **Scare (contradiction 1) -- materially strengthened toward
  OE/Arkana.** Preserver's row 9 verdict, byte-confirmed by us:
  descriptor 0x27's byte +0x4F is 0xA0 (bit 0 clear, file
  0x4246F) and the save routine returns 0 at once when bit 0 is
  clear (0x79A89..0x79A97). That is Arkana's "save bit clear"
  mechanism verified at the bytes; their own caveat is that
  "effect 0x2A is this protection" is their reading, not proven.
  The contradiction is one short step from closed: pin that
  effect 0x2A routes NPP's save to descriptor 0x27.
- **RESOLVED same round (2026-12-21 late, Preserver round 3,
  every cite byte-confirmed by us): contradiction 1 closes toward
  Arkana/OE.** Record #100 (file 0x42BF0) is the ONLY power
  record with effect 0x2A and its unit word is -1 (counted); the
  blow path tests the 0x2A bit at 0x7A7C8, spends a count at
  0x7A7E1, and calls the save routine (0x79A71) with descriptor
  0x27 at 0x7A7EE..0x7A7F3; the save always returns 0, so 0x7A7FB
  always jumps and the 2d6 drain from 0x7A7FD never runs. With
  OE's own Scare record trace (record A0h, save bit clear,
  object-formats) the "never rolled" mechanism is verified end to
  end: Arkana's framing describes the executed path, our
  situational-modifier framing describes the code the gate
  shields. Contradiction 3 (ITEMS.BIN census) stayed open until
  2026-12-26; its row above has the result.
- **The Arkana verify-first rows without coordinates are now
  settled.** Preserver delivered byte verdicts for §3.8 rows 1-3,
  5-13, 15-20 (all AGREE; details in known-bugs §3.8's header
  note and §3.10 row 11). The three printf rows (%n printed as
  text, conversion-letter padding, precision ignored) are
  REFUTED at the original's formatter (0x5E09: %n consumes a
  pointer at 0x6220, pads load a literal space at 0x6216, the
  precision caps length at 0x60D3..0x60D8; all byte-confirmed by
  us). They had been carried as never-folded verify-first; they
  now close as refuted. *(Corrected 2026-12-26, issue #108: refuted
  for the script-print path only. The screens' formatter at 0x22932
  has all three; see screen-flow 8.5.)*
- **Row 14 (multi-shot cancel) -- CONFIRMED 2026-12-21 late and
  removed from the QA list.** Preserver round 3 verified it by
  code and played it on the GOG copy: the slot spends only on the
  final shot (gate 0x7218A, spends at 0x72258/0x722A6), the
  cancel calls with 0 at 0x1AECA, and the turn still ends because
  the aiming click ends it (0x1B7C5) -- so a multi-shot spell
  stopped early can be recast without limit. Details: known-bugs
  §3.10 row 13.
- **Region-exit tables received and verified (both of them,
  2026-12-22).** The 52-row conditional table verified the same
  day it arrived (headline counts exact, sixteen sampled
  registrations instruction-for-instruction, all 52 destinations
  as party tports); round 3 then defined the "conditional"
  boundary (move-trigger exits; top-level move with no earlier
  conditional exit = unconditional; inside an if/switch/menu or
  after a conditional exit = conditional; static reading) and
  corrected our one attribution error (210@0x0125's block has no
  party move -- the 0x00CA tport lives in the 0x3D use-trigger
  block). The 38-row unconditional table then verified clean:
  38/38 rows match the world dump, 38/38 destinations match our
  own disassembly, the boundary holds for every row, and the two
  tables share zero registrations. Combined, the two tables
  cover 90 move-trigger party exits; the darksunrus
  graph-adoption candidate (regenerating the graph with our
  gpl-disasm into docs/catalogues/world-graph-ds1.md) now has its
  independent cross-check complete and remains open roadmap work.
  Details: known-bugs §3.10 rows 12-13.
