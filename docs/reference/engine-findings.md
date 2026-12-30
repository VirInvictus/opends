# Engine findings

Defects and surprises in the original `DSUN.EXE`, found by us or passed
on by other projects and then checked against our own copies. They
matter to anyone who edits the rules, writes an engine or reads a bug
report. The bugs we plan to fix are in [`known-bugs.md`](known-bugs.md).

These sections moved here from `known-bugs.md` and keep their numbers
(3.7 to 3.11), so older notes that cite "known-bugs 3.10 row 13" still
lead to the right row. Sections 1 to 3.6 are in `known-bugs.md`.

| Section | Source |
|---|---|
| [3.7](#37-engine-side-rows-verified-from-the-obsidian-relay-2026-11-17) | Obsidian Edition |
| [3.8](#38-arkana-relay-engine-rows-2026-12-19-issue-62) | Arkana Mechanika |
| [3.9](#39-oe-relay-part-2-rows-new-to-the-catalog-2026-12-19-issue-62) | Obsidian Edition, part 2 |
| [3.10](#310-preserver-relay-byte-confirmed-facts-2026-12-21-issue-66) | Preserver Engine |
| [3.11](#311-preservers-slips-table-rows-re-read-by-us-2026-12-26-and-12-27-issue-111) | Preserver Engine, slips table |

## 3.7. Engine-side rows verified from the Obsidian relay (2026-11-17)

The [Obsidian Edition](https://github.com/daaki85/darksun-obsidian-edition)'s
15-row relay (issue #24; see
[`../reports/community-crossread-2026-11-13.md`](../reports/community-crossread-2026-11-13.md)
§1 for the original claims) verified by our own disassembly passes
over the DS1 image. Engine-side bugs are EXE patches, out of
darkfix's data scope; these rows are the verified documentation, not
fixes. Segment mapping for the overlay nodes: Obsidian's runtime
segment values resolve per-module (80F5 = the spell-effects module,
file base 0x78BA0, pinned by the image's unique `cmp ax,0x4B`
landing at exactly +0x1A2D; 6698/612E/8640 calibrated the same way,
each against multiple fingerprints from Calvin's reference).

1. **Mirror Image eats the caster's side's spells: CONFIRMED.**
   The image-block test (ovr32, file 0x7A539; the d100 gate at
   0x7A5CD: RND(1,100), `cmp ax,0x4b; jg` survives on > 75) has no
   caster-allegiance or self-cast exception: any spell landing on a
   mirrored character rolls and is lost on 1-75, consuming one
   image (countdown decrement + shatter FX). Blows never roll:
   melee damage bypasses the cast engine entirely, and innate
   attacks (spell id -1) exit before the mirror test.
   Primary-source extensions (OE's own patch notes and code,
   read 2026-11-23; not independently traced): the image effect
   is effect 25; the Reflected Image variant's gate survives on
   > 50 rather than > 75; area, cone, and wall spells are exempt
   (single-creature spells only roll); OE's allegiance fix keys
   on combatant number < 4 = party; and because the game never
   blocks blows either, OE adds its own blow-block patch at
   0x58A00 (attack routine 5883Ah, miss 58A46h) as a deliberate
   change beyond the bug. Byte-level completion (re-traced
   2026-11-23): the early exit for spell id -1 is the compare at
   0x7A586 (`cmpw $0xffff,0x12(%bp)`) jumping at 0x7A58C, before
   the mirror-bit test at 0x7A5B5 and the d100 gate at 0x7A5CD;
   the psionics band 0x8A-0xAB also exits early at 0x7A5B2.
   Spell-sourced damage reaching the roll is now DOUBTFUL for
   the shipped data (corrected 2026-12-22, Preserver issue #66
   round 3 + our reads): the earlier "Melf's Acid Arrow ticks
   pass id 0x12 at 0x789C7" claim is refuted -- acid arrow's
   power record (#18, file 0x421B0) is the ONLY record with
   effect 1, its unit word is 1 (timed, at 60 per round: about a
   round per three levels), the effect-add routine writes count 0
   for non-negative durations (0x76540) and a count only for
   negative ones (0x7659F), and the count-use routine skips
   count-0 records at 0x7683E BEFORE the 5a8:0x4d call at
   0x76850 -- so the kind-1 tick at 0x789C7 (which passes real
   spell id 0x12) never runs for the only kind-1 record in the
   game. What actually burns is the turn-start site (0x781AB,
   id 0xFFFF, see §3.10(1)), which never rolls the images.
   Weapon-effect damage can still reach the roll via the
   0x598:0x89 router (0x58BF2); only the blow's own damage call,
   hardcoding id -1 at 0x58B19, never rolls. The consumed image
   effect is 0x19 = 25, matching OE's "effect 25".
2. **Protective effects burn on every landing: CONFIRMED, with
   corrected semantics.** The landing routine decrements the
   Armor-effect countdown (effect 2) for ANY spell landing on a
   protected character -- a friend's Bless included, even when the
   images then block it -- and the damage routine decrements again
   for all damage (file 0x79A3E; the relay's file offset 0x7743E
   was wrong). So a damaging spell costs 2 countdown units, a blow
   1, a non-damaging friendly spell 1. The relay's "charges" are
   active-effect timer countdowns, not item charges. OE's patch
   (primary source, read 2026-11-23) marks the landing-charge
   jump at 0x7A557 (`74 0b` -> `eb 0b`) and confirms the blow
   side: blow damage passes through the damage routine at 58B1Fh
   with spell id FFFF, which is the unit a blow costs. Their
   notes decode "charges" as the effect record's +8 word /
   timed event kind 7 at DS:2FBEh.
3. **Share Strength's end removes the wrong records: CONFIRMED
   (Arkana corroborates: their ORIGINAL_BUGS names the remover
   function sub_66F8D, exe 0x5CEBD = our file offset, independently)
   (re-traced 2026-11-23; OE's reading vindicated).** The ending
   loop (psionics module, file 0x5CEBD, loop at exactly
   0x5CEEC-0x5CF34) keys records to the caster argument (not
   per-record ownership) and bounds at the constant 192 rather
   than the live count at DS:1E24, and the per-match call at
   0x5CF22 IS a remover: segment 598 offset 0x48 (stub 8, file
   0x765E2) binary-searches the target-sorted effect array by
   (target, status byte +7), runs the per-effect undo callback
   (5a8:0x48), memmove-compacts the remainder, decrements the
   live count at DS:1E24, and returns AX = 1 when it removes.
   Our 2026-11-17 "pure getter, never removes" reading was a
   misidentification: that description fits the neighbor 598:0x20
   (has_active_effect), not this routine. The bug is the
   argument: the loop passes the caster where the remover expects
   the target, so a receiver's Share Strength record (target !=
   caster) can never match and survives the power's end, while
   any own record of the caster's carrying the same status byte
   +7 is removed in its place; and since a removal compacts the
   array while the loop only increments its index, the record
   that slid into the current slot is skipped -- the relay's
   "skips after each removal" was right after all. The
   unconditional PSST maintenance-bit clear at 0x5CEDC remains
   the only change that always happens. The correct primitive
   sits next door: 598:0x4D (stub 9, remove-all-matching) keys
   target + effect byte and re-examines the same index after
   compaction. Credit: the Obsidian Edition's implementation
   notes asserted removal and the caster-as-owner mechanism
   first; the re-trace was prompted by their primary-source
   claim in the 2026-11-23 cross-read.
4. **Thri-kreen claws are crushing: CONFIRMED.** The natural-attack
   branch (combat module, file 0x581DF: `c7 46 ec 08 00`) forces
   every weaponless blow's element word to 8 (bludgeoning) with no
   race or creature branch; crushing-immune creatures (mastyrials)
   take zero from all claws. Thri-kreen are player race 8, so their
   claws also never gain the magic bit the (level-2)/2 formula adds
   for non-player races. OE's NS_FIST notes (primary source, read
   2026-11-23) name the containing melee routine at 58019h and add
   the frame: magic weapon kinds PLUS1-3 read from `[BP-0Ch]`,
   natural attacks carry attack kind 0-2 (claws 0, bite 2), the
   race byte lives at sheet +0x18 (thri-kreen = 8), party =
   combatant < 4, and their mod's fix converts crushing to
   slashing (0x10) for party thri-kreen only, monsters kept
   crushing.
5. **A click on the Effects screen ends a spell: CONFIRMED.** Both
   relayed bytes (ovr36, files 0x7F226 `7C 51` and 0x7F236
   `7D 41`) are the spell-vs-psionics band branch in the
   click-removal path: spells (id < 0x8A) take the jump straight to
   record removal exactly like powers; only the psionics band gets
   the extra mirror-byte clear. What a stray click loses is a
   running spell's active effect (Armor, Bless, ...), not a
   memorized uncast slot. Extensions (OE primary source, read
   2026-11-23): the psionics band is 0x8A-0xAB specifically, the
   click-removal handler sits at 7F19Dh, and OE ships these same
   two bytes as its EFFECTS_KEPT switch.
6. **Scare's elf/half-elf exception never fires: CONFIRMED.** The
   situational save modifier (effects module, file 0x79FA4-0x7A01B):
   spell id 21 (Scare) gives +100 to the save roll at target level
   >= 6 and -100 below 6, and its only no-modifier escape requires
   the target's race byte to be both 3 (elf) and 4 (half-elf) --
   one byte, two different compares, unreachable. Every elf rolls
   the same -100 as everyone else below level 6. OE's notes
   (primary source, read 2026-11-23) frame the whole
   situational-modifier routine at 79D3Ch: `[BP+6]` target,
   `[BP+14h]` spell, `[BP+16h]` caster level, target level read
   via 508h:2Ah (5E85Fh), with classless creatures reading 0
   despite carrying HD at sheet +0x24.
7. **Preserver's Dispel Magic sets the no-spells bit: CONFIRMED
   (data).** Spell record 26 (SPIN 27, preserver Dispel) carries
   effect byte +0x19 = 0x32 = 50, the spell-blocking status the
   Insect Plague handler applies; the priest Dispel (SPIN 99,
   record 98) carries 0x00 there. Both are target-point records
   with the area-walk aoe, so the bit lands on every creature in
   the radius, caster's party included. Sub-part now sourced (OE
   primary source, read 2026-11-23; not independently traced):
   OE's notes assert effect 50 ("No spell use") is exactly the
   status Dispel Magic's removal matcher does not end, and their
   fix is the single byte at 0x422C9, 50 -> 0. Their spell-record
   work also fixes the record stride at 0x20 bytes with a flags
   word at +0x11 (their Cloak of Bravery fear-flag patch edits
   spells 21/43/78/132 at 0x42222+(spell-21)*0x20).
8. **Cause Serious/Critical Wounds roll d9s: CONFIRMED (data).**
   SPIN 114 damage word 0xa0091100 = 2d9 and SPIN 129 0xa0091900 =
   3d9, while the matching Cure handlers pay 2d8+1 / 3d8+3
   (corrected 2026-12-19: the earlier "3d8+1 + a text-vs-code
   discrepancy" read keyed the wrong handler -- SPIN 129's Cure
   handler at file 0x7958F pays the promised 3d8+3, push 80003h /
   dice 3d8 / add ax,3, so the game text is accurate; caught by
   the Obsidian Edition's cure note, bytes verified by us).
   Numbering note from the primary source (read 2026-11-23): OE
   numbers spells 0-based, so OE 113/128 = SPIN 114/129 here;
   their dice-word decode is +0x1C steps' dice<<5|flat bonus,
   +0x1D base dice<<3|levels-per-step, +0x1E adj<<4|sides, and
   their fix patches 0x42DAC and 0x42F8C.
9. **The elf Cilla draws the half-elf woman's figure: CONFIRMED
   (data).** Both her creature row (307) and pregen template (32003)
   carry base-figure index 7 = the half-elf female sprite while her
   character record says race 3 (elf). Corpus controls agree (elf
   female Saria carries 5, thri-kreen K'ratchek 13, human male
   Cermak 0).
10. **The acid corrosion checks: CONFIRMED, with the sites
    swapped.** The relay had the two rules at each other's
    addresses. The weapon check (file 0x7AA5A) rolls d20 against
    8 minus the item-template enchantment plus (+0x14) and destroys
    the weapon on failure; the armor check (file 0x7ABC4) tests the
    template's +0x0F spell byte, not the plus: a piece with no
    spell byte is destroyed outright with no roll, and one with a
    spell byte survives on d20 >= 10 minus that byte. (A third
    branch corrodes the lowest-+0x10 carried item on d20 <
    15 - its plus.) Primary-source additions (OE, read
    2026-11-23): their rules statement adds the data observation
    that every piece of armour carrying a power byte in the game
    makes the check always succeed (Tanelyv's Armor +2 named),
    and their item-deletion census found the single funnel every
    deletion goes through at A0:1CD6h with ten callers -- our
    7AA5Ah/7ABC4h acid pair is two of them, and 58D61h from
    7AAEBh is Detonate, which identifies our third branch
    (d20 < 15 - plus on the worn item that breaks most easily).
11. **Hold Undead holds only the undead: REFUTED.** The relayed
    claim is contradicted by the code: the whom-it-takes filter
    (a 14-spell table in the effects module) routes Hold Undead and
    Turn Undead to a predicate testing character race == 9
    (undead), and both traced application routes enforce it (the
    cast engine skips filtered targets; area-target walks remove
    them from the list). yuan-ti's own reference agrees with the
    code, not the relay. OE's docs independently refute the relay
    too (primary source, read 2026-11-23) and explain the
    misreading's origin: non-undead targets fall through to the
    generic landing path (7A359h), "which looked like Hold Undead
    holding anything. It doesn't." Their addresses: landing
    7A333h, immunity exit 7A1F0h, HD-limit site 7A345h, target
    sifting via 80F5:1CF7h and table 80F5:1DCFh.
12. **Remaining unverified (searched, not traced)**: the roster
    DELETE-when-scrolled and new-character thief-skills-0 rows.
    Neither handler is documented in any corpus; the dig targets
    are now named (the "DELETE CHARS"/"DROP THIS CHARACTER?" string
    cluster at DSUN.EXE 0x4A4C9+ and 0x48CF1+; the sheet renderer
    for thief percentages -- which has no display string in the
    image at all). The Sling +1 blank-icon row RESOLVED 2026-11-23
    (prompted by OE's name claim, which is correct as the display
    name): no literal "Sling +1" string exists anywhere in the
    install -- the name pool has Sling, Staff Sling, and unused
    Sling +2 / magic sling names -- but chest sling 2644 is pool
    name "Sling" with enchantment plus +1 (item byte +20, decoded
    in object-formats.md), so the game displays "Sling +1"; both
    sides were half right, and our catalogue name columns print
    the pool string only, which is how the original scan missed
    it. The defect stands: OJFF 2644 is absent from SEGOBJEX (as
    is 2643), so compute_icon (0x72B47) returns 0 on read failure
    and the icon renders blank.
    Postscript (OE primary source, read 2026-11-23): the two
    remaining rows now have OE's implementation facts, still
    untraced on our side. DELETE-when-scrolled: their
    `roster_delete` patch names handler 54AC1h (entry 0x54ADF),
    counts rows from the top of the list rather than the view,
    and lifts the saved-character loops' `cmp 14h` caps at
    0x53F43/0x54B59 to hold 29. Thief skills: their notes list
    the new-as-Okay jump-fix set, the equipment-penalty slot
    table at 0x44F70 (slots 6,1,10,3,13; never armour), and the
    skill formula base + race + 4/level.

## 3.8. Arkana relay: engine rows (2026-12-19, issue #62)

Arkana-Mechanika-Studios' ORIGINAL_BUGS ledger cross-checked row by
row; these rows are NEW to our catalog and carry concrete
coordinates in their oracle's systems (exe values = DSUN.EXE file
offsets; their `sub_NNNNN` names are per-overlay-module
load-relative). Sourced Arkana unless noted; byte re-verification
is the standing verify-first gate. Preserver Engine byte-verified
this section on 2026-12-21 (issue #66 follow-up): rows 1, 2, 3,
5, 6, 7, 8, 9, 10, 11, 12, 13, 15, 16, 17, 18, 19 and 20 all
AGREE at the bytes, with cites recorded in §3.10's follow-up;
row 4's coordinate is corrected below; row 14 remains unplaced.

1. **Unarmed first pass uses a stale weapon template**
   (sub_62639 / exe 0x58019): the unarmed branch reads the local
   [bp-4], residue of a party attack. OE's notes name the
   containing melee routine, not this defect.
2. **Combat-music track read uses the ids' word index**
   (3931:0263/0277/028B + sub_6CA7A): 2x stride, so every creature
   but the first plays another's track or a byte past the list.
   Our docs record the starter (0x62f2a) and mode-3 policy, not
   this defect.
3. **Archer pointer after a killing first shot** (sub_281AE /
   exe 0x1D5AE): only a count of 0 passes the "can shoot" test,
   so shots remain but the pointer says no. OE overlap (their
   row 61 made-vs-left accounting).
4. **Random-encounter count uses the next pair's weight**
   (the count routine at exe 0x80BE4; coordinate corrected
   2026-12-21, issue #66 follow-up -- our original cite 0x80DC6
   is a different function that sums party levels): the index is
   stepped at 0x80CAF before the match is tested at 0x80CB5, so
   the divide at 0x80CD8 uses the next slot's level. Byte-confirmed
   2026-12-21.
5. **Effect-handle rewrite overmatches** (exe 0x77336): the
   rename loop takes the first record whose owner is not BELOW
   the old handle without testing equality, renaming every later
   owner too.
6. **Order distance reads the target's Y twice** (DS:669F):
   cached word +11 supplies both coordinates, measuring to tile
   (Y,Y). Field documented at combat-flow.md:56; defect now here.
7. **Ring test passes x for y** (DS:669D): same position table.
8. **Area-rectangle corner-order swap** (sub_63F89 / exe
   0x59969): x1 > x2 rectangles corrupt into a column plus
   swapped edges. DORMANT per Arkana: no shipped area is handed
   over that way.
9. **Negative Plane Protection's save is made against descriptor
   0x27 whose save bit is clear** -- it always fails, never
   stops a draining blow. Consistent with OE's save-byte +1Fh
   format finding. Verify-first (runtime seg:off cite).
10. **Save adjustment sum kept in a byte compared unsigned**
    -- a -100 adjustment wraps large and the target always
    saves. Zenlor independently agrees (mining report
    2026-12-19). No coordinate cited; verify-first.
11. **Halfling to-hit race clause reads a junk weapon index**
    (sub_6362A / DS:1669): the range clause takes its weapon
    from list-6; a nonzero word there grants +1.
12. **Move cost read below the local table on direction -1**
    (sub_63726 / exe 0x59106 / DS:055C): a no-route direction
    reads the saved handle's high byte as the cost. Preserver's
    refinement (2026-12-21, byte-confirmed): the byte is the high
    byte of the caller's saved SI, which need not be the handle
    (their cite 0x59187).
13. **Free-attack striker lookup confuses index and handle**
    (sub_636D2): the routine takes a handle; callers pass
    combat-record indexes, agreeing only where equal. OE
    overlap (their "fight-list position != map number").
14. **Multi-shot cancel never commits** (sub_25A37 / exe
    0x1AE37): a power stopped after its first shot keeps the
    memorised slot. OE overlap. CONFIRMED 2026-12-22 by Preserver
    (issue #66 round 3, code + played on the GOG copy; cites
    verified by us: slot spent at 0x72258/0x722A6 only on a
    nonzero argument, gate 0x7218A; the cancel path calls with 0
    at 0x1AECA), with the sharper mechanism: only the FINAL shot
    spends the slot, so a multi-shot spell stopped early can be
    cast without limit. See §3.10 row 13.
15. **Game creatures defend without carried armour until their
    first turn with a target** (base AC opening blows). OE
    overlap ("stale creature AC in fight"); no coordinate.
16. **Kind-69 effect removal indexes the list by the kind, not
    the record** (sub_80BCF / exe 0x7872F/0x78963): may read
    past the list end. OE overlap (their Extra-HP 7872Fh row --
    same file offset, new to us).
17. **The blocked-cell exception never applies**
    (sub_2443B/sub_7DFBA): the test compares `cmp ax,1` against
    a masked bit (0/0x20), so every occupied cell stops the
    trail. OE overlap: likely the ROOT of their "area spells
    leave gaps at creature squares" symptom phrasing.
18. **Energy Containment blocks no-damage powers**: the test
    only asks that no other mask bit is set, so heals and
    blessings are stopped too. OE overlap.
19. **The 300-picture cache is given back only on region entry**
    (sub_30BA6 / exe 0x25FA6): once used up, no new picture is
    drawn. Upgrades our 2.2 census row's mechanism (below).
20. **Odd counterpart cells offer item 0 or a prior shop's
    rows** (DS:9408 / sub_8AE3A): counterpart-cell rows name
    entries of an empty owner graph. PARTIALLY REFUTED by
    Preserver (2026-12-21, byte cites 0x6C435/0x6C443): the cells
    are filled only for a counterpart of kind 2; others keep 0 or
    old values over a NEW ZEROED buffer, so they name item record
    0 and never an earlier shop's rows. Their own caveat: no shown
    script path opens the window that way. The "item 0" half
    stands; the "prior shop's rows" half does not.
21. **The party skill check always rolls actor 0** (sub_87DFD /
    exe 0x801BD): the best score starts at 0 and only a strictly
    smaller unsigned score replaces it. BYTE-CONFIRMED 2026-12-21
    (issue #66, Preserver relay + our read): chosen member and best
    both init to 0 (0x801CC/0x801D0), the update guard at ovl38
    (their ovl_05e8) +0x2CE = 0x801FE is `cmp [bp-2],dx / jbe`, so
    the update runs only when best > score unsigned -- never true
    from 0 -- and the chosen handle stays DI = 0; the roll function
    at +0x488 = 0x803B8 is `rand() % 100 < rating` (idiv 100 at
    0x803DF, success on the unsigned-less fallthrough). Note: the
    routine's `push bp` prologue sits at 0x801BE; the 0x45 at
    0x801BD is the previous instruction's tail (same routine either
    way). Also confirms OE's §3.9 "party thief roll always member
    0" wording below.

## 3.9. OE relay part 2: rows new to the catalog (2026-12-19, issue #62)

The Obsidian Edition GAME-BUGS pass's new rows, deduped against
3.8 and our existing records. OE-word runtime claims are
VERIFY-FIRST (played but untraced by us); data rows are static.

**Engine, verify-first (OE word)**: Negative Plane Protection
routes to the Vampiric Touch save type (never stops an undead
touch; AD&D wants a death save + 2d6); the "can't save" compare is
unsigned so -100 totals wrap high and always save (nat-20 fires
first); Absorb Disease reuses the Strength grant (1d6, disease or
not); Bless/Aid adjacency measures from the wrong square; AI wall
placement writes both endpoints to one tile; multi-shot cancel
re-arms after >= 1 shot (OE played both games); Extra Hit Points
renewal re-reads state from another creature (SLE via OE; Arkana
shape = row 16 above); berserk/confused side kept after it ends
(note: spell-effects.md's undo table has an allegiance-restore
case -- which end-path it covers is the open bit); quiver-dry:
a last-arrow kill counts as a made attack and forfeits the turn;
F10 ignores held/stuck state; sent-to distance takes x AND y from
the target's y (>24 cells off skips); party thief roll always
member 0 (the 0x7FFE pick compares inverted; cf. gpl-vm.md's
Skillroll; byte-confirmed 2026-12-21, issue #66 -- same routine as
§3.8 row 21: who = 0x7FFE is the trap request's pick, the update
guard runs only when best > score unsigned and so never fires);
NPC equipment worn only at first combat action
(opening blows meet AC 10; feature/bug boundary to note); floor
redraw skips a bottom-row-on-tile-boundary rectangle (dark seam);
a person on a tile corner marks one square and party follow
stops on the others; dwarf/halfling CON bonus double-added to the
paral/poison/death save (extends rules-tables' row); rest order:
the poisoned-look precedes the free Neutralize Poison.

**Engine, corroborated by our own records**: the manual's +10%
prime-requisite XP bonus is absent (AddXP has no PR step --
rules-tables.md's own AddXP record corroborates; raised from
verify-first to concrete).

**Concrete data rows (static)**: Slay Living's SPIN text promises
3-17 on a save; the record deals half of 4d8 = 2-16 (DS2 record
reads 2-16 too) -- object-formats.md 6's text-vs-data list gains
it; the Army Commander's Great Axe +3 carries material 0 (no
name, no cleric may wield); Quicksilver Glove material 0 = wood
(-3 hit, -2 damage -- pins a consumer for the IT1R +8 material
semantics); DS1 leather chest weighs 750 (75 lb) vs DS2's 96; no
DS1 dagger's IT1R +16 mask includes the air cleric; Alagorn's
stories describe wrong items (Quicksilver Glove = Detonate-on-hit,
Helm of Contemplation = Gaze Reflection); multiclass fails the
haystack test (the scried/thought lines test the whole class
word); Dagolar's slime book class list; cave guide "own size"
always true; twelve DS2 icons never glow; 19 DS2 weapon class
lists wrong (check ALL[4] masks); Double Spear range 2 (cf.
object-formats +6 range in targeting predicates); club/bow/sling
no material; Intellect devourers unharmed (check our DS2
immunity table); Bloodletter no curse; five DS2 items no
picture; Sorrows bags worthless; 32 DS1 + 75 DS2 typos (data
batch, unitemized).

**DS2 script bugs (PE/ElWardoLoco via OE, 20 rows, verify-first
group)**: yuan-ti XP, Clearing rubble, ore car, magma, the
switch, Alhena's strap, Sultan's guard, psurlon ambush, Kartang
attack, chest-and-miner, talking bird, Deathraker's injury,
parting company, three-bit state, the blind man's death, sick
halflings, Ikibod, weapon rack, the Verini children, the fallen
miner. First DS2 GPL script rows since our deadtrigger/elevator
work (2.1/3.5).

**DS2 other (OE word unless static)**: creation skips the max-HP
recompute (7/7 fighter); new-char weapon lands left-handed and
swings once/round (Terrannus ships hands-swapped); the message
box is never shown; ore vouchers overflow 16-bit signed (460 ->
-19,536); the Tyr inn never rests; Ptar's key repeatable; the
resist Fire/Cold/PfF/PfL/Fire Shield predicate is REVERSED vs DS1
(single-kind spells do full damage); nine DS2 spells deviate from
their manuals (their ravager-spells report per spell); Detonate
skipped at level-up; the ranger's warning flag mismatches;
Xarax's potions; craft clocks share the mines-cart cell; volcano
countdown runs on script passes (community: impossible at GOG
speed); Kalaobuta view limits are per-save-slot; Sunstroke holds
forever; Water of Life heals as Heal; DS2 item-off test compares
unsigned so a worn item's spell never ends (DS1 fine); figures
stick in attack pose (timer-dependent); opening party slots
pre-spent.

**Display/UI (screen-flow.md 8.8 carries the fuller set)**: VC DAM
line omits material damage; DAM lines ignore Haste/Slow; scroll
messages draw off-screen; the archer "can't shoot" text after a
made shot; the effects screen's stray "(15 CHARGES)" byte; the
CHOOSE A SPELL grid miscentres past 15; shop glow static;
"EXP:1234" lost space (reconcile with screen-flow's 0x67CD9 image
first); recent-spells panel arithmetic; talk-menu paging origin;
the effects-click ends-a-spell row is already ours (3.7(5)).

**Also**: the 300-slot graphics-vanish row (2.2) gains its
mechanism from Arkana row 19 above (upgrades the census note);
Hit-spell charge spending (2.3) gains its root (above); OE's
Trustee framing (pause corners) and our withdrawn knopath trace
meet in 3.6(8), disproven together 2026-12-28 (the switch default
covers the negative states); OE adds
two Trustee-adjacent defects we lack (the key-pick "There it
is!" loop; save-while-walking frozen on load); the Semyon loop
mechanics extend 3.2(3); the fire-elemental resistance row
extends 3.4's lesser-elemental half with the greater.

## 3.10. Preserver relay: byte-confirmed facts (2026-12-21, issue #66)

Preserver Engine (ElWardoLoco; the clean-room reimplementation
whose DS2 script rows reached §3.9 via OE and whose SAVE-chunk map
we carry from issue #33) opened issue #66 offering byte facts
against our 19 Dec open questions. Every offset below was
re-verified against our own trees before folding; the hashes they
cite are our exact installs (DS1 DSUN.EXE 611,408 bytes,
7bbd84f1…; Wake DSUN.EXE 634,416 bytes, ce02ee1f…). Their
conventions: `ovl_NNNN` names an overlay by its load segment
(ovl_0580 = ovr-map index 25, ovl_05e8 = index 38) and overlay
entries are counted 0-based.

1. **Acid Arrow burns every turn** (settles ledger
   contradiction 2, their item 1). The tick's damage branch gates
   on effect kind 1 (`cmp [bp+8],1` at 0x78999) and calls the
   damage service 5b8:0x20 at exactly our recorded 0x789C7 with
   one dword carrying id 0x12 AND damage kind 0x40 (0x00040012).
   OE's "its acid never burned again" row is refuted for DS1; our
   tick record is vindicated, and their engine additionally
   matches the original's dice draws in seeded side-by-side runs
   (their DATA). REFINE, their 2026-12-21 follow-up (all
   byte-confirmed by us same day): there are TWO acid sites. The
   every-turn burn is ovl_05a8 entry 2 at 0x781AB -- effect-1 bit
   test at 0x781CD (`testb $0x2`), 2d4 rolled at 0x781D9
   (`pushl $0x40002` into 0538:0x89), apply_damage at 0x78201
   with id 0xFFFF and kind 0x40 -- so the turn-start burn passes
   spell id -1 and never triggers the Mirror Image roll (same
   shape as §3.7(1)'s blow path). Our 0x789C7 site is the TURN
   END: entry 3 (0x78223) uses up one count at 0x782DA
   (`lcall 598:0x57`), and only a record with a nonzero count
   reaches the 0x789C7 tick (its one caller, chain verified:
   `lcall 5a8:0x4d` at 0x76850, sole in the EXE, = stub record 14
   carrying operand 0x8bb = ovr30 entry 0x8bb = 0x7897B), which
   rolls its own 2d4 at 0x78985. So an UNCOUNTED acid record
   burns at turn start only; a counted one burns at both. The
   dice answer: neither word of the (2, 8) pair is a die -- the
   caller rolls before the call, and 5b8:0x20 (13 words from
   bp+6) takes a FAR POINTER TO THE ROLLED DAMAGE at +0x0E (our
   ss:lea push); the (2, 8) words sit at +0x16/+0x18, names not
   proven. Open on both sides: whether Melf's own applied record
   carries a count (the SPIN row is 2d4, effect kind 1, fx 0x0240;
   the applied count is set at cast, not read from the catalogue).
2. **Half-blow display gate** (settles ledger contradiction 4,
   their item 2). Overlay 25 (their ovl_0580) entry 34 (0-based
   33) at 0x72AB1 prints the attacks figure only when the count is
   above 2 -- the compares at 0x72AC0 (`cmp $2,%dx`) and 0x72AC3
   (`jle`), then count/2 with the odd-string pair DS:0x1D54/0x1A89.
   Not a mislabel: screen-flow 8.5's 0x64DB9 is a second, ungated
   assembler (the sheet's DAM line), so both addresses stand.
3. **The Wake request dispatcher, arm 38 corrected** (their item
   3). Our elevator dig bound cs:0x6a0 to arm 38; the full 53-word
   table read at file 0x8C487 proves Preserver right: arm 37 =
   cs:0x657, arm 38 = cs:0x63D, arm 39 = cs:0x3E3, arm 50 =
   cs:0x6A0 (the dig's 0x14E4/0x14E3 state query, di = 0/1/2, is
   arm 50). The dispatcher bytes match their dec/cmp/jbe/shl/jmp
   sequence with the jump at 0x8BF49. The corrected arm 38's shape
   (pushes 1 plus its two dword args <<4 to service 0xb8:0x1f3)
   fits our own DS2 request table's "Move entity (speed/distance)"
   row (gpl-bytecode.md). Correction folded into
   elevator-digs-2026-11-02.md.
4. **The party skill pick** (their item 5; folded into §3.8 row 21
   and §3.9's party-thief-roll row above).
5. **Opcode 0x70 operand order** (their item 6; settles the
   darksunrus mining §3 delta 1). The handler at 143D:31E5 (file
   0xC9B5; the 0x97D0 mirror convention holds) copies P0 to obj
   slot F8, P1 to obj slot FA, P2 to entry slot F4, P3 to chunk
   slot F6, then clears the flag byte at 0x3781:FC -- objects
   first, as darksunrus and Preserver both read.
6. **The game clock** (their item 7). The count is the dword at
   DS:0x11D6, incremented at exactly one site (0x25D21 =
   2DF3:29F1; a byte scan of the whole EXE finds no second
   increment). Their rates are measurements (DATA): 96.000
   ticks/s at 7,000 cycles with no sound (2,880 ticks per 30 s),
   and the sound driver's timer runs PIT 0 at 120 Hz.
7. **Script evaluator semantics** (their item 8). 0xD5/0xD6 are
   logical AND/OR with NO short-circuit; the bitwise forms are
   0xDD-0xDF (their CODE; corroborated by our own eval mechanics,
   which always evaluate the operand before the pending operator
   applies -- gpl-vm.md now says so explicitly). A division by
   zero or 0x80000000/-1 reaches the RTL's divide handler, which
   prints and exits with code 3 (their CODE; the Borland strings
   "Divide error" / "Abnormal program termination" are in the EXE
   at 0x489A8).
8. **Draw-y: SETTLED 2026-12-21** (their item 6 tail + follow-up
   item 2). Preserver's formula -- draw y = ETAB y − OJFF word at
   +4 − OJFF signed byte at +0x0A -- is OUR recorded draw-y
   (region-formats: `y - ojff.yoffset - zpos`) in offsets rather
   than field names: object-formats 3 maps +4 = yoffset and
   +0x0A = zpos. Their site cite settles everything: darksunrus's
   "1DF3:1073" is file 0x243A3. The addressing rule, both inputs:
   runtime-immediate segments (darksunrus's cites, lcall
   operands) map as 0x5400 + seg*0x10 + offset, while Ghidra-style
   relayed cites (Preserver's 143D/2DF3/317D) subtract the 0x1000
   first, and the 0x97D0 mirror base belongs to segment 143D
   alone (our first probe at 0xA843 = 143D:1073 read the WRONG
   function; correcting our own probe here). At the true site the
   build routine (0x243A3,
   entry verified) computes x = ETAB@+0 − OJFF@+2 (0x243FB..24406)
   and y = ETAB@+2 − OJFF word@+4 − OJFF signed byte@+0x0A with a
   cbtw sign extension (0x2440D..24425), and COPIES the ETAB
   byte-4 nudge to draw record +0x0D (0x24462..24469) without
   using it in y. The nudge joins only via the recompute sites
   317D:0070/00B5 (file 0x26C40/0x26C85: y = logical y − anchor −
   drawrec+0x0D, no OJFF access), which fire for run-time
   placements (0x2388A, call at 0x23967) and region restores
   (0x68FA2) but NOT for a region's own two build paths
   (0x23203 / 0x628BE) until something steps, moves or animates
   the object. Preserver's correction to their own first wording:
   run-time placement also gets the nudge at once. Corpus
   consequence, RECONCILED 2026-12-22 (row 13 below): the
   divergence metric is placements whose ETAB byte-4 z differs
   from the object's OWN OJFF zpos byte; our independent pass
   over all 53 regions reproduces their table exactly (region 8:
   1, 14: 11, 42: 9, 45: 4 = 25 placements, 20 static), replacing
   this row's earlier 137/44/24 provisional framing (137 nonzero
   ETAB nudges remain true; 32 of the 44 nonzero-nudge statics
   have equal z in both records, and 8 zero-ETAB-z placements
   with a nonzero object z had been missed). region-render
   follows the game's build phase since 0.11.0.
9. **Region exits** (their item 9): offer accepted; delivered and
   checked, see row 12. Their count:
   52 conditional exits (45 boxes, 7 tiles) from 39 handlers,
   every one a party teleport with its destination region -- the
   cross-check for the darksunrus graph adoption candidate
   (darksunrus mining §2); table of trigger ids, regions, boxes
   and destination tiles requested.
10. **Arkana row verdicts** (their item 4): answered, see row 11.
    Offer accepted, byte
    verdicts by file offset for several §3.8 rows, plus a
    placement differing from the claim for "kept-bug entries 16 to
    18". Our two candidate counts of Arkana's page: global order
    16 = ReadBytes / 17 = Format / 18 = Pad, or Core/World order
    16 = Open / 17 = ShowsBlowCount / 18 = ShownBlows; asked which
    numbering they mean.
11. **Preserver follow-up, 2026-12-21** (two more comments on
    issue #66). Three corrections of their own, all
    byte-confirmed by us: the acid two-site split (row 1 above);
    the draw-y site (row 8 above, including the correction of
    THEIR first "animation step, a move or a restore" wording --
    run-time placement also gets the nudge at once); and their
    0x801BD skill-pick cite accepted as one byte early (our
    prologue note). The Arkana verdict table (rows 1-3, 5-13, 15-20
    AGREE, row 14 unplaced) is folded into §3.8's header note and
    rows 4/12/20 above; their row 9 carries the honest caveat that
    "effect 0x2A is this protection" is their reading, not proven,
    and row 13 holds for the two combat-index callers they checked
    while the other calls pass handles. Their claim on "kept-bug
    entries 16 to 18" (their own list's numbering; the printf
    trio): the original's custom formatter at 0x5E09 REFUTES all
    three on the script-print path -- %n consumes a near/far pointer
    at 0x6220 and prints
    no 'n', the right-pad loop loads a literal space at 0x6216,
    and the precision caps the string length at 0x60D3..0x60D8 --
    all three byte-confirmed by us same day. SETTLED 2026-12-26
    (issue #108): the second formatter, the screens' sprintf at DS1
    file 0x22932 (DS2 0x2670E), HAS all three quirks, so Arkana's
    entries are right about that path and Preserver's verdict is
    right about 0x5E09. The bytes are in
    [screen-flow.md 8.5](screen-flow.md#85-print-formats-the-screens-reuse).
    One refinement: 0x22932's %n does store the count, and then
    prints the 'n' as well. No format string in either `DSUN.EXE`
    uses %n, a left-justified field or a string precision, so none
    of this shows in the shipped games. Row 14 (multi-shot cancel, 0x1AE37 a
    switch on targeting mode DS:11B8) needs a run of the original
    per Preserver; our #18 runtime QA is the natural place.
12. **The region-exit table** (their item 9, delivered as
    ds1_conditional_region_exits.csv): 52 conditional exits with
    region, box, MAS registration address (the id they recommend
    using), handler, and destination; 48 fixed, rows 12/13/23/24
    variable (script variables). CROSS-CHECKED 2026-12-21 against
    our world dump + MAS disassembly: all headline counts exact
    (52 = 45 boxes + 7 tiles; 39 distinct handlers; the 4
    yes-rows are trigger ids 12/13/23/24); 16 sampled
    registrations across 6 regions match instruction-for-
    instruction; a programmatic sweep of all 52 rows finds every
    claimed destination verbatim in its handler chunk as a party
    tport (32766 first arg), including the LNUM[0..2] and
    GNUM[120..122] variable forms in rows 12 and 23. SCOPE NOTE:
    the table is a filtered subset of DS1's party-exit move
    registrations, not the complete set (region 8 alone has three
    registrations our dump shows that it omits -- our handler
    offsets 80@0x0171, 80@0x0185, 210@0x0125 -- and some excluded
    rows are intra-region moves); the "conditional" boundary is
    undefined in the CSV, asked. Their further offer of the 38
    unconditional exits stands. ROUND 3 (2026-12-22, their items
    4): the boundary is now defined -- move-trigger exits only;
    a handler is unconditional when the party move sits at its
    top level with no earlier conditional exit, conditional when
    every such move sits inside an if/switch/menu or follows a
    conditional exit, and neither (no table row) when there is no
    such move; a static reading, so "conditional" does not promise
    reachability. Their 210@0x0125 correction verified against
    our own GPL 210 disassembly: the registered block (0x125..
    0x1CC) contains NO party move (our first sweep had attributed
    chunk 210's 0x00CA tport to it -- an attribution error on our
    side); the tport lives in the 0x3D block, which region 8
    registers as a USE trigger on three objects (world-dump rows
    3561-3563: -30106, -30121, -30059), and 80@0x0171/80@0x0185
    are unconditional and join the new table.
13. **Preserver round 3 (2026-12-22, their items 1, 2, 3, 6),
    every cite byte-confirmed by us.**
    - **Acid Arrow's own record has NO count** (answering the open
      question from row 1): power record #18 (file 0x421B0) is the
      ONLY record of the 196 with effect 1 (effect byte +0x19,
      table stride 32 verified; uniqueness scan clean), unit word
      1 = timed (the duration routine 0x76CB3 gives roll + 20 per
      caster level at 60 to a round, about one round per three
      levels); the effect-add routine writes count 0 for
      non-negative durations (0x76540) and a count only for
      negative ones (0x7659F, count = minus duration); the
      count-use skip at 0x7683E sits before the 0x76850 call.
      Conclusion: for Acid Arrow ONLY the turn-start burn runs;
      the 0x789C7 kind-1 tick is DEAD for the shipped spell set
      (no counted kind-1 record exists), and §3.7(1)'s
      mirror-image claim is corrected above. Their caveat kept:
      read from code, not run; the #18 QA pass watches.
    - **Effect 0x2A IS Negative Plane Protection and routes to
      descriptor 0x27** (completing ledger contradiction 1's
      arbiter): record #100 (0x42BF0) is the ONLY record with
      effect 0x2A, unit word -1 = counted; the blow code tests
      the 0x2A bit at 0x7A7C8, a call flag at 0x7A7CF, and
      attacker byte +0x18 == 9 at 0x7A7D9 (call 0x7BE20); the
      count is used at 0x7A7E1; the save call at 0x7A7EE..0x7A7F3
      (routine 0x79A71, descriptor 0x27, save type 6) always
      returns 0 because bit 0 of 0x4246F is clear, so 0x7A7FB
      always jumps and the 2d6 drain from 0x7A7FD never runs.
      Resolution recorded in the ledger report.
    - **The statics reconciliation**: their 25 = placements whose
      ETAB byte-4 z differs from the object's OWN OJFF zpos byte
      (+0x0A), any priority. Our independent recomputation over
      all 53 regions reproduces their table exactly (region 8:
      1 total/0 static; 14: 11/11; 42: 9/5; 45: 4/4 = 25 total,
      20 static); of our 44 nonzero-ETAB-z statics, 32 have equal
      z and 12 differ, plus 8 statics with ETAB z = 0 but a
      nonzero object z that our filter had missed. The
      region-render divergence set is those 25 placements (the
      build y uses the object's z, the recompute uses the ETAB
      z); region-formats 3 corrected.
    - **Row 14 (multi-shot cancel) confirmed by code and in
      play** (their test on the GOG copy with a three-shot
      spell): the slot is spent at 0x72258 (wizard) / 0x722A6
      (priest) only when the routine's argument is nonzero
      (gate at 0x7218A); the confirm path calls it with 1 only
      after the last shot, and while shots remain asks for the
      next target instead (0x8462C..0x8463A branch verified);
      the targeting right-press calls with 0 (push $0 at exactly
      0x1AECA); the turn still ends because the aiming map click
      ends it (0x1B7C5). Their played result: stopping after one
      or two shots costs no slot and ends the turn; only the
      final shot spends the slot, so the spell can be cast
      without limit that way. REMOVED from the #18 QA candidate
      list; §3.8 row 14 and the ledger addendum updated.
    - **The 38-row unconditional-exit table** (their item 5,
      ds1_unconditional_region_exits.csv): VERIFIED CLEAN
      2026-12-22 against our world dump and our own GPL-80/MAS
      disassembly -- all five claimed statistics exact (38 rows,
      all boxes, 14 regions, 36 distinct handlers, every
      destination fixed); 38/38 registrations match the dump and
      38/38 destinations match our own disassembly's party tports
      (32766 first arg); the top-level/unconditional boundary
      holds for every row (the only conditional party bounce in
      GPL-80 is reachable solely from conditional-table
      handlers); zero (region, registration) overlaps between the
      two tables. Informational caveat RESOLVED 2026-12-22
      (Preserver round 4, row 14 below): the guard reads the
      combat word and only 0 passes. "Unconditional" reads as
      "no earlier conditional exit", not "no preamble guard".
14. **Preserver round 4 (2026-12-22): the exit-preamble guards,
    every claim verified by our own sweep.** The shared preamble
    is GPL 80 @0x053C with two guards: (1) the combat guard --
    `load accum GNAME[32] != 0; if` jumps past the exit at 0x0545
    when the word is 0, so 0 (no fight) is the only passing
    value; GNAME[32] IS the combat word at GSTATE:0x19 (their
    477E:0019), consistent with the exploration clock's second
    guard (GSTATE:0x19 == 0) and combat-flow's writer list (our
    three recorded setters all store 1 = "a round starts"; the
    values 2 = a combatant's turn, 3 = a creature is still
    walking, 4 = a guard's strike ended the mover's walk fold as
    their relay, CODE + emulator DATA). (2) the facing guard --
    LNUM[1] loads the party's view direction (COMPLEX(0x31, POV,
    depth 1, [95])), the `compare/ifcompare` chain tests it
    against the caller's LNUM[0] side (1 = north, 2 = east,
    3 = south, 4 = west) with four per-side facing bands, then
    clearpic + GSTR[6] + the getyn at exactly 0x05C4. Their side
    tally REPRODUCED EXACTLY by our independent sweep over both
    tables: 13 of 13 north, 8 of 8 east, 12 of 13 south, 10 of
    10 west -- the odd one is region 4's row whose box
    (1, 115, 1, 8) sits below the map's 98 rows on handler
    80@0x006E, whose LNUM[0] = 3 (south) is correct for its
    other two boxes at y = 97. The four combat-guard-only
    handlers verified: 0x04FB sets LF[0] only, 0x050F/0x051E/
    0x052D set nothing (locals are zeroed per run, gpl-vm.md's
    fresh-allocation record), so only the combat guard applies.
    Their caveat kept: the combat word's five values are seen in
    their emulator runs, and the facing guard is untested in
    play -- our #18 runtime QA exercises every exit handler in
    normal play and can watch both.

## 3.11. Preserver's slips table: rows re-read by us (2026-12-26 and 12-27, issue #111)

Preserver Engine's table lists 299 slips in DSUN.EXE. The
[review](../reports/preserver-tables-2026-12-26.md) has the counts and
method. These rows we read ourselves; none was tried in play:

1. **The clock never drops the followers' kept-up psionic powers.** Bit
   0x02 of a power byte marks a power being kept up: `0x5CB30` sets it
   when the power begins (`0x5CC6B`), and `0x76BE4` clears it when the
   effect is removed (`0x76C40`). The mover loop (`0x206BD`) has a
   once-a-minute step that clears it (`0x221EE`) for every party member
   but the leader (`0x20AE5`), and only for powers whose cost byte (+2 of
   the 8-byte row) is above 0. It subtracts the clock from the last time
   instead of the other way round (`0x206FE`..`0x20712`), so it runs only
   after the clock has gone back by more than 60. **Do not fix this as a
   refresh:** turned round, it would take the mark off followers' powers
   that are still running. The five kept-up powers that `0x7EDFA` draws a
   picture for (0x18, 0x1B, 0x1C, 0x1E, 0x21) have cost byte 0, so the
   step skips them either way. *Corrected 2026-12-26 after Preserver's
   follow-up on #66; we first read the bit as "used".*
2. **A called creature always joins the party's side.** `0x7B227`
   writes allegiance 1 for it (`0x7B3AF`) whoever called it.
3. **A cancelled question still picks a value.** In `0x86B3F` the answer
   is compared with 1, 2 and 3 (`0x86BC3`..`0x86BD0`); anything else
   falls through to `0x86BDA` and takes the first of four values.
   The dialog (`0x54F21`) returns 0 for its close button (`0x55327`),
   and for Esc while that button is on (`0x552E0`..`0x552EE`), as it is
   here.
4. **Stepping the alignment down skips the ninth.** `0x649D4` wraps
   above 9 to 1, but below 1 to 8. The class table (`0x3E552`) allows no
   class the ninth, so this only shows with Ctrl held, which turns the
   class check off (`0x64A02`..`0x64A0A`).
5. **The disk check asks the wrong DOS function.** `0x35C6B` calls 0x1C
   (drive data), not 0x36 (free space), so the second word it returns
   is not the count of free clusters.
6. **The 201st trigger is lost, or takes another one's place.** The pool
   holds 200 triggers. When none is free, `0xCFFF` returns -1 and
   `0xCFAB` leaves the list as it was, without telling its caller. The
   four routines that add a trigger (`0xCC71`, `0xCD25`, `0xCDD5`,
   `0xCEC0`) then write over the trigger at that place in the list, or,
   at the end of the list, write nothing. We do not know whether a
   region of the shipped game gets that far.
7. **A script's search over the party can miss the item in the hand.**
   `0x1F785` moves on to the next member that is there, and looks at the
   hand only if the search began behind the fourth place (`cmp si,4`).
   When the fourth place is empty it ends without the hand.
8. **Changing an object can lose it.** `0x80E4C` removes the old object
   (`0x80EE1`) before it asks for the new one. If none is free, the old
   one is gone and the script keeps its old handle.
9. **Fights can leave the music quieter.** `combat_step` (`0x57167`)
   raises the volume by 15 when a fight starts (`0x571C0`) and lowers it
   by 15 afterwards (`0x572A7`). The volume routine (`0x3B11A`) cuts at
   100, or at 90 for one driver setting (Preserver names the MT-32), and
   stores what is left. So a volume above 85, or above 75 there, comes
   back lower: 95 becomes 100, then 85.
10. **A per cent sign typed into a text field is read as a format.**
    `0x318ED` hands the typed text to the formatted print at `0x344C4`
    as the format itself (`0x31AEC`), with no values behind it. The
    print treats every `%` as the start of a code (`0x345A4`).
