# Playthrough + runtime-QA guide: darkfix run, 2026-11-20

The full walkthrough for Brandon's QA playthrough: DS1 on darkfix-ds1
0.2.0-beta.9 with every fix enabled (the run IS the issue-#18 runtime
QA), then DS2 on darkfix-ds2 0.3.0 with the mines-elevator capture. The
rig is described in [`QA_REPORT.md`](QA_REPORT.md) beside this file; this
file owns the play plan itself.

**Before the first session, refresh the rig.** It was set up on
2026-11-20 with darkfix-ds1 0.2.0-beta.4, whose tracking fix had wrong
bytes, and darkfix-ds2 0.1.2. Section 0 has the commands.

Sources: the repo's own data docs (chargen-flow, rules-tables, both spell
catalogues, both item catalogues, container contents, known-bugs, the QA
packet) plus gibberishh's completionist walkthroughs on sorcerers.net for
route order and community-known behavior. Engine facts carry repo
section refs; community facts say "walkthrough".

---

## 0. Operating the rig

```sh
darksun          # picker; prints each install's patch identity
darksun ds1      # Shattered Lands, straight in
darksun ds2      # Wake of the Ravager, straight in
```

- Installs: `.testing_facility/ds1-patched/` (12 fixes) and
  `.testing_facility/ds2-patched/` (1 fix), after the refresh below.
- Saves: `.testing_facility/<game>-saves/` (the C: overlay). The install
  is mounted read-only under an overlay mount; DSUN.EXE can never touch
  it. Backup a save set by copying `Save*.sav` **plus `DARKRUN.GFF`**;
  DS2 restores them together or the party lands outside map bounds.
- DOSBox: dosbox-staging 0.82.2, per-game confs in
  `.testing_facility/dosbox/`. SB IRQ 7 (the staged SOUND.CFG records
  IRQ 7; pairing it with GOG's IRQ 5 self-exits the game in ~2.4 s),
  `mididevice = none`, `mpu401 = intelligent`, cycles fixed 30000,
  machine svga_s3, windowed, aspect on. Ctrl+F5 screenshots.
- Sound must stay ON: MEL aborts without a working audio stack.
- DS2's 40 CD tracks load from GOG's OGGs automatically (verified in the
  launch log); DS1 music rides the primary conf.

**The enabled-fix inventory (the regression-vs-untested reference).**
DS1, in manifest order: two fixes that are on by default,
`fix.ds1.deadtriggers` and `fix.ds1.script-repairs`; nine untested ones,
`fix.ds1.halfling-race`, `fix.ds1.tracking`, `fix.ds1.grate-hack`,
`fix.ds1.serf-follow`, `fix.ds1.messenger-trigger`,
`fix.ds1.mindhome-award`, `fix.ds1.legcrusher-gone`,
`fix.ds1.alhena-campfire`, `fix.ds1.mindhome-reask`; and one option,
`fix.ds1.stage-gate`, which skips the wait between the stages of the
final battle (check D6). DS2 has `fix.ds2.deadtriggers`.

Refresh the rig from the two release zips, in the repo root. The untested fixes change
script lengths, so `gff-cat` must be on the `PATH` or named:

```sh
unzip -d darkfix-ds1-v0.2.0-beta.9 darkfix-ds1-v0.2.0-beta.9.zip
unzip -d darkfix-ds2-v0.3.0 darkfix-ds2-v0.3.0.zip
export DARKFIX_GFF_CAT="$PWD/target/release/gff-cat"
python3 darkfix-ds1-v0.2.0-beta.9/apply.py .testing_facility/ds1-patched --reapply \
    --enable fix.ds1.halfling-race --enable fix.ds1.tracking \
    --enable fix.ds1.grate-hack --enable fix.ds1.serf-follow \
    --enable fix.ds1.messenger-trigger --enable fix.ds1.mindhome-award \
    --enable fix.ds1.legcrusher-gone --enable fix.ds1.alhena-campfire \
    --enable fix.ds1.mindhome-reask --enable fix.ds1.stage-gate
python3 darkfix-ds2-v0.3.0/apply.py .testing_facility/ds2-patched --reapply
```

Cross-check before playing:

```sh
jq -r '.version, .fixes[].id' .testing_facility/ds1-patched/darkfix-applied.json   # 12 ids
python3 darkfix-ds1-v0.2.0-beta.9/apply.py .testing_facility/ds1-patched --verify
```

Failure triage under this inventory: a checkpoint failing where its
letter's fix is enabled is either a fix bug (report the site) or a
genuine regression/new bug (report it); a failure at a site with no
enabled fix behind it is the unpatched baseline behaving as documented.
If the journal and this list ever disagree, the install and the guide
have drifted and must be reconciled before the run counts.

---

## 1. The party

### 1.1 Requirements (all enumerated first)

| # | Requirement | Source |
|---|---|---|
| R1 | A ranger (engine class band 13-16) in the party | QA site T (fix.ds1.tracking reads those codes) |
| R2 | Divine healing incl. Raise Dead: a druid leg (walkthrough: druids get full Cosmos, clerics cap at Cosmos 3; community-sourced, the decoded catalogue has no sphere column) | walkthrough + rules-tables.md |
| R3 | Preserver arcane coverage (Enlarge, Strength, Haste, Blink, Fireball, 2x Wall of Fire for the War); the L3+ half is delivered by slot 4, since slot 1's Preserver leg freezes at level 3 and tops out at L1/L2 slots | walkthrough + spell-catalogue-ds1 |
| R4 | One dedicated thief leg (traps/locks; matters again in the DS2 import) | walkthrough |
| R5 | Gladiator frontline (-1 AC at level 5 per the walkthrough; XP row identical to fighter's) | walkthrough + chargen-flow §1 |
| R6 | A psionicist leg (Cell Adjustment self-heal, Biofeedback) | walkthrough |
| R7 | Every race/class combo legal per the decoded masks; dual gates met (current class prime >= 15, new class prime >= 17, human-only duals) | chargen-flow §2-3 |
| R8 | Level-9 cap discipline: the last class of each dual chain is the one pushed to 9; earlier classes stay <= 8 so they reactivate | chargen-flow §3 + walkthrough |
| R9 | Party of four (creation copies into 4 slots) | chargen-flow §2 |
| R10 | Halfling: NOT satisfiable; DS1 chargen creates seven races and skips halfling entirely. QA site H will be reported `not testable: no halfling creatable in DS1` | chargen-flow §2 (corrected 2026-11-17) |

### 1.2 The build

| Slot | Race/class | Sphere | Covers |
|---|---|---|---|
| 1 | Human **Preserver -> dual Thief -> Gladiator** | Metabolics | R3 (L1/L2 ceiling only), R4 backup, R5 |
| 2 | Half-elf **Cleric/Psionicist/Thief** (multiclass 2/2/2 start) | Fire | R4 primary, R6, partial R2 |
| 3 | Human **Ranger -> dual Gladiator -> Water Druid** | Water | **R1**, R2, R5 |
| 4 | Human **Thief -> dual Gladiator -> Preserver** | Metabolics | R3 (the L3+ half: Haste, Fireball, Blink, both Walls of Fire), R5 |

All four True Neutral (walkthrough convention; keeps druid and sphere
choices clean). Legality (chargen-flow §2 masks, decoded): human 0xFF =
all classes; half-elf 0xFF = all; Ranger is legal for humans; the
Cleric/Psionicist/Thief triple is the walkthrough-confirmed half-elf
combo; Gladiator/Thief multiclass is NOT legal (why the dual chains run
Thief first, Gladiator later).

### 1.3 Exact stat targets (reroll spam; best-of-4 of 4d4+4+racial mod)

A rerolled stat that is the selected class's prime stat is engine-forced
to >= 17 (chargen-flow §2), so the 17s below are partly automatic. The
rest come from rerolling until they land. Everything else: push toward
19/20.

| Slot | Creation class (prime forced 17+) | Dual-gate stats needed |
|---|---|---|
| 1 | Preserver (INT 17+) | DEX 17+ (Thief gate), STR 17+ (Gladiator gate) |
| 2 | Cleric/Psionicist/Thief (WIS 17+ forced as max prime) | none (multiclass, no gates) |
| 3 | Ranger (WIS 17+ forced) | STR 17+ (Gladiator gate); WIS already 17+ = Druid gate |
| 4 | Thief (DEX 17+ forced) | STR 17+ (Gladiator gate), INT 17+ (Preserver gate) |

### 1.4 Dual order and XP discipline (DS1 XP table, x100; level cap 9)

Thresholds from chargen-flow §1 (entry k = minimum XP for level k+1):

| Class row | L2 | L3 | L4 | L5 | L6 | L7 | L8 | L9 |
|---|---|---|---|---|---|---|---|---|
| Cleric | 1,500 | 3,000 | 6,000 | 13,000 | 27,500 | 55,000 | 110,000 | 225,000 |
| Druid | 2,000 | 4,000 | 7,500 | 12,500 | 20,000 | 35,000 | 60,000 | 90,000 |
| Fighter/Gladiator | 2,000 | 4,000 | 8,000 | 16,000 | 32,000 | 64,000 | 125,000 | 250,000 |
| Preserver | 2,500 | 5,000 | 10,000 | 20,000 | 40,000 | 60,000 | 90,000 | 135,000 |
| Psionicist | 2,200 | 4,400 | 8,800 | 16,500 | 30,000 | 55,000 | 100,000 | 200,000 |
| Ranger | 2,200 | 4,500 | 9,000 | 18,000 | 36,000 | 75,000 | 150,000 | 300,000 |
| Thief | 1,200 | 2,500 | 5,000 | 10,000 | 20,000 | 40,000 | 70,000 | 110,000 |

- Creation: single-class starts at level 3 (XP = row entry 2 x100);
  the multiclass slot starts 2/2/2.
- Duals fire from the level-up window (human-only; gates in R7:
  current prime >= 15, new prime >= 17, level >= 2). Creation level 3
  already satisfies level >= 2, so the first dual fires at the FIRST
  level-up prompt after creation. The exact chain:
  - Slot 1: Preserver 3 -> Thief at the first prompt; Thief to 2
    (1,200 XP on row 8); -> Gladiator; Gladiator to 9. Endgame =
    Preserver 3 / Thief 2 / Gladiator 9 (the walkthrough's Arcturus
    exactly).
  - Slot 3: Ranger 3 -> Gladiator at the first prompt; Gladiator to 5
    (16,000 XP, the -1 AC point); -> Druid; Druid to 9 (Raise Dead
    lands at Druid 5, 12,500 XP, the cheapest L5 among the casting
    rows).
  - Slot 4: Thief 3 -> Gladiator at the first prompt; Gladiator to 5;
    -> Preserver; Preserver to 9.
  - Slot 2 never duals: multiclass legs advance from the shared pool.
- Every dual action lands in the first arena session; after that each
  character carries exactly one XP bar for the rest of the run.
- Reactivation: a dual's prior classes come back online as the active
  class's level exceeds theirs (slot 1 fully online at Gladiator 4;
  slots 3-4 when Druid/Preserver pass 5). That is the AD&D dual rule
  as the walkthrough describes it; the engine's exact reactivation
  trigger is not separately decoded. Ranger's class code sits in
  real_class slot 0 permanently, so the T check sees a ranger whenever
  region 8 is reached regardless of dual progress.
- 8-8-9 discipline: the LAST class of each chain is the one pushed to
  9; earlier classes stop at 8 so the final class can exceed and
  reactivate them (walkthrough; chargen-flow §3: humans advance slot
  0 only until duals open the later slots).
- XP is party-split (chargen-flow §1: AddXP splits across the party;
  multiclass legs split again, rounding down).

### 1.5 Level-up spell picks (spell ids = SPIN ids, spell-catalogue-ds1)

Slot 4 (Preserver, the progression caster; Thief 3 -> Gladiator 5 ->
Preserver 9):

- L1: MAGIC MISSILE (9); ENLARGE (6) only if the scroll (item 1413) is
  not yet found; ARMOR comes from the scroll (1400), do not spend a slot.
- L2: STRENGTH (24); MIRROR IMAGE (20, or scroll 1409).
- L3: HASTE (30), FIREBALL (28), BLINK (26); LIGHTNING BOLT (33) is
  scroll 1408.
- L4: WALL OF FIRE (55) x2; STONESKIN via the scroll (1414, priced 400
  ceramic: grab on sight), MINOR GLOBE via scroll (1407).
- L5: reserve whatever the circle offers; the War plan's two Walls of
  Fire are both slot 4's casts (the walkthrough's Dubhe runs exactly
  this: two level-4 slots to two Walls of Fire).

Slot 1 (Preserver FROZEN at level 3: the Preserver -> Thief dual fires
at the first prompt, this leg never gains another level, and its
ceiling is L1/L2 slots forever):

- L1: MAGIC MISSILE (9), ENLARGE (6).
- L2: STRENGTH (24) or MIRROR IMAGE (20, or scroll 1409); ARMOR from
  the scroll (1400).
- Nothing above L2 is learnable on this leg, ever. The walkthrough's
  Arcturus still casts exactly these in WotR (Magic Missile, Color
  Spray via the scroll, Enlarge, Mirror Image), so the frozen leg
  remains a small casting resource after the Gladiator leg reactivates.

Division of labor for the War (phase 21): slot 4 owns both Walls of
Fire, Haste, Fireball and Blink; slot 1 contributes Enlarge, Strength
and Mirror Image pre-battle and fights as Gladiator 9. Do not count
slot 1 as a second high-level Preserver.

Slot 2 (Cleric leg, Fire sphere): the Cosmos band only, levels 1-3.
The walkthrough's rule is that clerics cap at Cosmos 3 (no Cure
Serious/Raise Dead); the decoded catalogue carries no sphere column,
so sphere access is community-sourced, not engine-decoded: BLESS (70),
REMOVE FEAR (78), CURE LIGHT WOUNDS (72); L2 AID (81); L3 PRAYER (102),
HOLD PERSON (87). **No L4+ picks on this leg: CURE SERIOUS WOUNDS
(113) and RAISE DEAD (136) are Cosmos 4/5 and the druid slot owns all
L4+ healing.** Fire-sphere flavor picks (PRODUCE FIRE (121) and kin)
come from the sphere list if the study window offers them; RESIST FIRE
(88) rides the druid. The Thief leg does the traps; the Psionicist leg
trains: CELL ADJUSTMENT (152), BIOFEEDBACK (150), ENHANCED STRENGTH
(154), ID INSINUATION (165), SYNAPTIC STATIC (171), EGO WHIP (164).
MIND BLANK is universal at zero cost (walkthrough).

Slot 3 (Druid leg): BLESS (70), CURE LIGHT WOUNDS (72); L2 AID (81),
BARKSKIN (82), RESIST FIRE (88); L3 REMOVE PARALYSIS (106), CURE
BLINDNESS OR DEAFNESS (95); L4 FREE ACTION (118), PROTECTION FROM EVIL
10' RADIUS (122), CURE SERIOUS WOUNDS (113); L5 RAISE DEAD (136), CURE
CRITICAL WOUNDS (128).

Spell behavior warnings that shape these picks (known-bugs §3.7):
Mirror Image eats ANY spell landing on a mirrored character (1-75 lost,
burns an image); the preserver's DISPEL MAGIC (27) sets the no-spells
bit on everything in radius, party included (the priest's Dispel, 99,
is clean); PSIONIC BLAST (170) removes real HP; CAUSE SERIOUS/CRITICAL
roll d9s (2d9/3d9); Hold Undead/Turn Undead are undead-only and work.

### 1.6 One-each scrolls and bracelets (item ids, item-catalogue-ds1)

Exactly one of each scroll exists: 1400 ARMOR, 1401 DISPEL MAGIC,
1402 FIRE SHIELD, 1403 FLAME ARROW, 1404 COLOR SPRAY, 1405 HOLD
MONSTER, 1406 HOLD UNDEAD, 1407 MINOR GLOBE, 1408 LIGHTNING BOLT,
1409 MIRROR IMAGE, 1410 MONSTER SUMMONING III, 1411 RAINBOW PATTERN,
1412 SPIRIT ARMOR, 1413 ENLARGE, 1414 STONESKIN, 1415 SUMMON SHADOW,
1416 TURN PEBBLE TO BOULDER, 1418 WEB (1417 is the Wildwynd Wand).
Check this list before spending level-up slots.

Bracelets (psionic-power carriers, ids 1419-1430): Animal Affinity,
Graft Weapon, Life Draining, Mind Bar, Share Strength, Hero's Body and
kin. Keep them all.

Known chest contents (container-contents-ds1, exact):

| Chest/container | Contents |
|---|---|
| 1066 (Nazca) | A'poss's Heart (30050) + Flame Arrow scroll (1403) |
| 1208 | Nagi's Journal (30101) + Lightning Bolt scroll (1408) + Golden Pendant (30035) |
| 1360 (Lower Castle) | Dark Flame (30000) + Gems (1506, 1504) |
| 1517 | Color Spray scroll (1404) + Long Sword (1014) + Scroll 30115 |
| 1526 | Hound Necklace (2019) + Mirror Image scroll (1409) + Wand of Missiles (31007, 50 charges) |
| 1522 | Hound Necklace (2019) + skull |
| 2262 (skeleton) | Hold Monster scroll (1405) + Bag (1505) |
| 2293 | Cahulaks (30003) + Graft Weapon bracelet (1422) |
| 1570 (bag) | Wildwynd Wand (1417) |
| 2249 | Gem (1351) + Sling (2533) |

### 1.7 The gear ledger (every major item: source, and when)

Source types: **drop** = creature kill (creature-inventories-ds1),
**carried** = on an NPC's inventory (kill loot, ally transfer, or shop
stock: the data records possession, not the transfer path),
**pool** = the RGNFF/Limbo placement block (region 255): the engine's
item pool; the item exists in the data and reaches the player through
shop or quest stock whose exact delivery path the static data does not
name (walkthrough-attested where noted), **chest** =
container-contents-ds1, **ground** = world-dump placement in a playable
region (regions are unnamed; the RGN id is given), **quest** =
walkthrough reward. Stats from item-catalogue-ds1.

Weapons:

| Item (id) | Stats | Source | When |
|---|---|---|---|
| Long Sword, metal (1014) | 1d8 | kill loot: Elven Leader, Elite Guards (the War); carried by Uskuye (ally), Weapon Merchant, Village Hero; chest 1517 | first chances from the slaver arc (P11); the War is the big metal harvest |
| Bloodwrath (1576) | 1d8 | Templar drop | Templar camps (P11) |
| Hornblade (2270) | 1d8 | pooled NPC Kalinin (RGNFF) |
| Polearm (2271) | 2d4 | pool (RGNFF) | whenever a merchant stocks it |
| Dag's Dagger (30005) | 1d4; **the +3 CON item** (known-bugs 3.3.4) | Dagolar drop | **P4** |
| Dagolar's Wand (31006) | 75 charges | Draj shop (walkthrough) + pool placements | **P6** |
| Blackmace (30006) | 1d6+1, 11 charges; Shocking Grasp effect (walkthrough) | Shadow King drop | **P20** (Korbnor) |
| Balk's Staff (30004) | 1d6+1 | Balkazar drop | **P18** (Wyrm School) |
| Draketooth (30002) | 1d8+1, 3 charges | ground (RGN0D) + pool (RGNFF) | **P18** (Wyrm School) |
| Terror Blade (2041) | 1d4 poison blade | walkthrough, Wyrm School | **P18** |
| Dark Flame (30000) | 1d8 | chest 1360, Lower Castle | **P16** |
| El's Drinker (30001) | 1d8 | pool (RGNFF) | wish-duplicate candidate |
| Swiftbite (2641) | 1d8 | pool (RGNFF) | (the Teaquetzl chest of the same name is a different object) |
| Great Axe, +3 two-handed (1018) | 1d10 | Cragg's reward; Army Commander drop | **P20**; **P21** |
| Torch (2605) | 1d8 | pool (RGNFF) | (a torch that fights) |
| Phrain's Bow (30007) | 1d8 bow | pool (RGNFF) | |
| Seeker (1604) | 1d8 bow | Kel drop | |
| Mace (2642) | 1d6+1 | weapon rack (container doc, owner 2252) | |
| Quicksilver Glove (30021) | 1d6+2, Detonate on hit (walkthrough) | genie war-aid wish | **P20** |
| Iron Necklace (31012) | 12 charges | Hermit drop | **P15** (Lava Rifts; QA D4 watches for a duplicate) |
| Wand of Missiles (31007) | 50 charges | chest 1526 + pool (RGNFF) | |
| Wildwynd Wand (1417) | | bag 1570 | |
| Wand of Metal Detection (30120) | 25 charges | pool (RGNFF) | its use is broken by bodies vanishing on map reload (known-bugs 3.4) |

Armor and accessories:

| Item (id) | Stats | Source | When |
|---|---|---|---|
| Drake Armor (30013) | AC+1 | Wyvern Master drop | **P19** (Darkhold; the D1 scene) |
| Shimmer Armor (30014) | AC+1 | Dakaren drop | |
| Grey's Scale, arm + leg (2518/2531) | AC+2 each | Arant drop | |
| Tanelyv's set (2004/1362/1363) | chest AC+4; arm/leg AC+2/AC+1 | pool (RGNFF: chest 2004 + arm/leg 1362/1363) | |
| Drake Shield (30016) | AC+2 | Templar drop | P11 arc |
| El's Shield (30015) | AC+1 | pool (RGNFF) | |
| Belt of Might (30017) | 24 charges | ground (RGN0D) | |
| Helm of Contemplation (30019) | | carried by the Warren Chief + Draj shop (walkthrough) | **P6** |
| Chameleon Gloves (30020) | 1d2 weapon | Draj merchant stock (Mikquetzl) | **P6** |
| Living Cloak (30022) | | Dagolar drop | **P4** |
| Wind Ring (30011) | | Wyvern Master drop + pool (RGNFF) | **P19** |
| El's Ring (30012) | 3 charges | ground (RGN0F; pickup row handled by GPL-129) | |
| Steadfast Ring (30009) / Ring of Insight (30010) | 3 / 2 charges | pool (RGNFF) | |
| Storm Ring (31010) | 50 charges | pool (RGNFF) + chest 1068 | |
| Light of Dawn (30008) | | ground (RGN0D) | |
| Golden Torque (30052) | | pool (RGNFF) | |
| Golden Pendant (30035) | | chest 1208 | |
| Hound Necklace (2019) | quest item, cannot be sold | chests 1522/1526; Keldar drop; kills prisoners on talk (3.2.10) | carry caution |
| Orb of Knowledge (31014) | | quest item (Korbnor area; sell for 10,000 after the War) | **P20** |

Carry rule reminder: stat-boost gear applies while merely carried;
re-equip after genie rests (known-bugs 3.3.4). Merchant note: the RGNFF
(Limbo) placement block holds most of the pooled stock above, so check
merchant inventories first for anything marked "pool"; the walkthrough
names the Draj stock (Chameleon Gloves, Dagolar's Wand, Helm of
Contemplation) and Notaku at Red Sands as the component seller.

---

## 2. DS1 route, in order

Phases follow the walkthrough's chapter order. Every 🔊 block is a QA
checkpoint: save first with the exact name, run the check, note
pass/fail, file it (section 5). Marker convention: every inline
point/marker number ("point 9", "marker 25", "chest 18") is the
sorcerers.net walkthrough's own per-area map marker, NOT this guide's
phase or route numbering; the walkthrough pages carry the maps those
numbers resolve against.

### Phase 1: Arena and Slave Pens

- Grind the arena modestly: insult the ANNOUNCER for the next wave
  (never the king), rest in the pens between groups. Kill speed affects
  spectator gold and can trigger unsolicited second waves (walkthrough).
  Targets: humans at level 4 in their final class; slot 2 at 5/5/5.
- **Semyon: give him water BEFORE freeing him** or he bugs out
  (known-bugs §3.2.3). Fill the pot at the pens' water first
  (walkthrough 02arena).
- **Do not save during scripted activity** anywhere (known-bugs §3.3.3).

> ## 🔊 QA CHECKPOINT G: Sewer grate (fix.ds1.grate-hack, GPL 137)
> **Save:** `QA-G-pre` · weapon in hand, open the grate's use menu.
> **Pass:** "hack the lock off" is offered; a successful hack prints
> `<name> successfully hacks the lock off with his/her <weapon>. The
> grate opens.` and the grate opens; attacking it breaks the lock on a
> Strength-sized roll (sometimes fails). Unpatched: none of the three.

> ## 🔊 QA CHECKPOINT H: Halfling race test (fix.ds1.halfling-race, GPL 31)
> **Blocked by R10** (no halfling creatable in DS1). File:
> `H not testable: no halfling creatable in DS1 (chargen skips halfling)`.
> Decision on record 2026-11-20: report, do not save-edit a race.

Quests (walkthrough ch 8): arena leveling; Gilal & Dinos; the haunted
house; freeing Semyon; Merzol; King of the Pens; Mirlon & Pehtucl; the
Great Escape.

### Phase 2: The Sewers

Churr and the Ratpack, the damsel, the temple. Save: `sewers-pre-temple`
at the entrance; no mid-event saves.

### Phase 3: Return to the Slave Pens (walkthrough ch 10)

The walkthrough's order is: sewers first visit -> RETURN to the pens ->
Dagolar -> escape from the sewers. The return visit is the genocide/
loot run (metal armor is the prize) and carries two QA sites:

> ## 🔊 QA CHECKPOINT L: Legcrusher gone (fix.ds1.legcrusher-gone; GPL 136/139/141)
> **Save:** `QA-L-pre` · kill Legcrusher (half-giant trainer, -326),
> then walk to the arena gate and talk to Kurzak, then to Dinos.
> **Pass:** after he is dead, Kurzak's call, his three greetings, the
> half-giant answer, and Dinos's warning all use the replacement lines
> (fixes/009-legcrusher-gone.md lists each). Before he is dead, the
> shipped lines play unchanged. The invented dialog is the designed
> behavior (2026-11-13 decision), not corruption.

> ## 🔊 QA CHECKPOINT R: Trustee rounds (observation; no fix since beta.8)
> **Save:** `QA-R-pre` · knock on the pen door and pick the fight path,
> watch the Trustee work, then talk to him.
> **Pass:** he keeps moving between his corners and his dialog is not
> stuck on "I'd love to talk more, but I have to get back to work"; he
> still opens for a bribe. Corrected 2026-12-28: the old beta.3 fix is
> withdrawn because the stall is disproven (GPL 8's rounds switch has
> an `orelse` default at 0x1020 covering states 1/5/negatives with
> corner (111,87)). This run now verifies that live, unpatched: a real
> stall here would refute the correction, so record what you see
> either way.

### Phase 4: Dagolar (walkthrough ch 11)

The inner sanctum. **Save before the Keldar fight: it can drag in
Dagolar and ten slimes** (known-bugs §3.2.11). Loot targets from the
item catalogue: **Dag's Dagger (30005: the +3 CON item excepted from
the carried-gear buff rule, known-bugs §3.3.4)**, Dagolar's Wand
(31006, 75 charges), Dagolar's Book (2021). The Big Reveal and rewards
close the chapter.

### Phase 5: Escape from the Sewers (walkthrough ch 12)

Save: `escaped-fresh` on the surface.

### Phase 6: Fields of Draj

- Shops: fruit are single-cast components: green grapes = Bless, black
  grapes = Cure Blindness/Deafness, corn = Barkskin, pear = Cure Light
  (ids 31017-31031); never eat guavas (poison). Bracelets live here.
- Old One Eye (point 7): all his dialogue patiently, ask him to
  distract the guards, **stay behind him the whole way**, kill the
  guards when they leave. Reward: Armor scroll (the qty-1 scroll, item
  1400; id derived from the qty=spell-id mapping).
- **MUST: the serf escort.** Point 9: take his proposition; he hands
  over the obelisk gem (deposit it at the obelisk, point 5; similar
  gems appear later, **never sell them**). Return to point 8 and wait
  for him to catch up before leaving through the gate.

> ## 🔊 QA CHECKPOINT S: Draj serf follow (fix.ds1.serf-follow, GPL 60 @0xCD8)
> **Save:** `QA-S-pre` · during the escort, walk more than 14 cells
> ahead of him, then exit through the region gate.
> **Branch discipline:** run this check on a COPY of `QA-S-pre` (copy
> the save out of the overlay first). The test deliberately violates
> the route's wait-for-him rule and could strand the escort: the main
> route resumes from the untouched `QA-S-pre` unless the test pass
> explicitly confirms the escort and quest state remain valid.
> **Pass:** the serf comes along anyway, and the obelisk gem is awarded
> exactly once (a later re-talk must not yield a second gem). This is
> the one balance-class fix; enabled for this run by decision.
- Activate the obelisk (activated obelisks teleport between visited
  regions: this is the fast travel).
- The item-multiplying exploit exists (walkthrough); SKIP it this run:
  it mutates inventory state in ways that can mask or fake QA
  observations.

### Phase 7: White Sands

Laussa & Ssovan, the obelisk. The dead body here carries the
**Messenger's Scroll (30058)** (known-bugs calls the scroll "game
start"; the walkthrough's route reaches White Sands after Draj: either
way the rule below is what matters). Rule: in inventory from pickup
until after the final battle trigger; never drop it (known-bugs
§3.1.1, no fix exists). Save: `whitesands-scroll-in-inventory`.

### Phase 8: Teaquetzl

Chahl, the equipment merchant, the Visionary, the obelisk. **Never
store anything in the Swiftbite chest**: the alliance rewards later
spawn into it and can wipe stored items (known-bugs §3.2.8).

### Phase 9: Nazca Lines

Salt quest, the psionicist Maris. Chest 1066: **A'poss's Heart (30050,
quest item for Temple Ruins) + Flame Arrow scroll (1403)**.

### Phase 10: Red Sands Plateau

Obelisk; **Notaku, a merchant: sell spell components here, buy dye
later**; the Master of Mastyrials drops the Mastyrial Sting (1560).
Save: `redsands-post-obelisk`.

### Phase 11: Wagon Train, Sand Oasis, Elven Slavers

Wagon Train: **MUST, first allies**. Sand Oasis: Tyrian Butterfly
Wings (1558), A Dish Served Cold. Elven Slavers: the capture/release
arc, **MUST, second allies**.

### Phase 12: Elvish Caravan

Merchants, obelisk, the ambush, Drisana, Tidzio. **The caravan raid
here is the precondition for QA site A2 at the end: let it play out.**

### Phase 13: Messenger Route (region 9)

> ## 🔊 QA CHECKPOINT M: Region 9 messenger (fix.ds1.messenger-trigger, GPL 58 + MAS 9)
> **Save:** `QA-M-pre` · enter region 9 and stay through the elves'
> departure; do NOT leave the region.
> **Pass:** the messenger (-1297) arrives and his scene plays without a
> region re-entry. Unpatched he only ever arrives after a re-entry
> (the walkthrough's "return east and come back" is that workaround).

The messenger fight: kill him first (he summons a Blue Slaad next
round); his body holds the **Fire Shield scroll (1402)** and Pehtucl's
note (1,000 XP each for reading it once).

> ## 🔊 QA CHECKPOINT F: Battlefield slave (observation; no fix since beta.8)
> **Save:** `QA-F-pre` · Hototo mistakes the party for Dagger (do not
> correct him; a female leader poses as the deputy); take custody of
> the slave, let Hototo walk off (killing the gang freezes the slave:
> let him leave), fight Dagger's gang, free Nirveli (3,000 XP each).
> Then leave region 9 entirely and come back.
> **Pass:** record what he does, unpatched -- resumes following, or
> stays where he was. Corrected 2026-12-28: the old beta.4 fix is
> withdrawn because its carrier block (MAS 9 @0x9e) is unreachable
> dead code; whether the symptom itself exists is exactly what this
> observation settles. Either answer closes the open row.

Elven Slavers Redux (Metiklt): clifftop slavers are reachable only by
summons/missiles/Hold Person (walkthrough). Sell components to Notaku
before teleporting to the caravan.

### Phase 14: Region 8 outskirts: the tracking bodies (QA site T)

The walkthrough never names region 8; the region dump pins the sites
(looktriggers -1561/-1562 -> GPL 210, the tracking chain, with attack
rows -71/-92/-94/-95 around them). Route position is unconfirmed: run
this check the first time the route crosses an outskirts area with
bodies, and treat the ranger requirement as the real gate.

> ## 🔊 QA CHECKPOINT T: Ranger tracking chain (fix.ds1.tracking, GPL 210)
> **Save:** `QA-T-pre` · with a ranger (class code 13-16) in the party
> (slot 3 qualifies from creation), use the tracking interaction at the
> bodies on region 8's outskirts.
> **Pass:** the roll can succeed and reads as a roll (roughly
> score-minus-chance). Unpatched: it never succeeds no matter what
> (three stacked faults: the item-class read, the class-code bitmask
> test, and the inverted roll).

### Phase 15: Hot Springs, then Gedron

Hot Springs: copper mining (Metiklt's trick), patrol duty.

Gedron: deliver the extract, then:

> ## 🔊 QA CHECKPOINT D5: Linara (fix.ds1.script-repairs, GPL-68 @0xaa)
> **Save:** `QA-D5-pre` · deliver the extract, then talk to Linara
> again.
> **Pass:** her menu opens (unpatched: a one-line dead end at sub 4942)
> and Jasmine's spellbook topic is discussable.

> ## 🔊 QA CHECKPOINT D4: Lava Rifts ranger (fix.ds1.script-repairs, GPL-100 @0x684)
> **Save:** `QA-D4-pre` · approach the ranger, leave, return, twice.
> **Pass:** the ranger's own scene plays once, no endless hermit
> dialog (escape is clicking west), and **no duplicate Iron Necklace
> (31012)** lands in inventory. The Iron Necklace itself (12 charges)
> is the must-grab here.
- **Statue Wyrmias in Gedron: kill him outright or let him flee
  cleanly.** Half-striking him (neither kill nor clean escape) breaks
  the final battle; letting him flee properly adds him to it
  (known-bugs §3.1.3).

### Phase 16: Salt Oasis, Cedrilte, Undermountain, Castles

- Salt Oasis; Cedrilte (obelisk, Terror Bloom extract 1554, Uskuye:
  third-alliance material).
- **Undermountain: SAVE IMMEDIATELY FIRST** (`undermountain-pre-prince`):
  the prince can body-block the exit and asking him to move may not
  work; soft-lock (known-bugs §3.2.7). The Outcast, the Entity, the
  Queen, the Pact.

> ## 🔊 QA CHECKPOINT W: Rebel Mindhome XP loop (fix.ds1.mindhome-award, GPL 204)
> **Save:** `QA-W-pre` · complete the spider task, then talk to the
> leader twice more.
> **Pass:** the +5000 XP award appears exactly once. Unpatched: every
> re-talk re-awards (the triage doc's bonus finding: sub 830 adds
> GNUM16 += 5000 per re-talk once the spiders are dead). The re-ask
> half of this bug (the router never consulting GF695) is fixed by
> `fix.ds1.mindhome-reask` from 0.2.0-beta.9 on (packet site W2). On an
> older beta, NPCs re-asking the spider quest after completion is
> expected.
> Placement note: kibbitz 3.21 covers the Mindhome together with the
> Undermountain arc; run this check during the Undermountain visit.

- Lower Castle: Serpent Boots; chest 1360 = **Dark Flame (30000)** +
  gems.
- Upper Castle: **MUST, third allies**, the Tara arc, return to
  Cedrilte.

### Phase 17: Temple Ruins, Lava Rift, Gem Fields

- Temple Ruins: Tynan's Heart (30030), Tristram-heart (30031), A'Poss
  (Heart from Nazca), The Lovers.
- Gem Fields: the labor chain, Ylakez & Ketzia, Makhlad, Hesutu, the
  lava domes. **An area item limit eats drops: inspect domes directly
  for the gem** (§3.3.1); six domes may yield only three gems.
- Charm re-entry caution (§3.2.13): a charmed enemy that triggered a
  battle script can re-trigger it by talking again.

### Phase 18: Silt Sea South/North, Ssurran Ruins, Wyrm chain, Wyrm School

- Silt Sea: Jasmine (she joins the War). Silt Sea North guards pull
  one-by-one vs going hostile as a group (cosmetic, §3.4).
- Ssurran Ruins: **MUST, the ssurran alliance. Let the quest-giver
  finish walking off-screen before leaving the region**, or the final
  battle locks (§3.1.2, no fix exists).
- Wyrm Belly, Wyrm Temple (expect the out-of-context slave Magera
  spawner quirk, §3.2.9; Hound Necklaces kill prisoners when talked
  to, §3.2.10: do not talk to prisoners while carrying one).
- Wyrm School: **Draketooth (30002, 1d8+1, 3 charges)**, Balkazar,
  **Terror Blade (2041, poison blade)**, Balk's Staff (30004).

### Phase 19: The Darkhold (regions 30/31, the endgame dungeon)

The QA packet's D1-D3 sites live here, grounded in the region dump
(RGN1E carries the 2263/1209/2248 placements and the
`looktrigger -2248 -> GPL 41@1` row). The walkthrough's chapter names
for this crawl differ, so find the sites by content:

> ## 🔊 QA CHECKPOINT D1: Darkhold wyvern look (fix.ds1.deadtriggers, GPL-41 entry 1)
> **Save:** `QA-D1-pre` · approach the wyvern scene's creature (-2248)
> and LOOK at it.
> **Pass:** the look text appears. Unpatched: silence (the trigger is
> dead).

> ## 🔊 QA CHECKPOINT D2: Darkhold portcullis guard (fix.ds1.deadtriggers, GPL-200 @0x33b)
> **Save:** `QA-D2-pre` · attack the portcullis guard (-255).
> **Pass:** it fights back. Unpatched: it never registers an attack
> trigger.

> ## 🔊 QA CHECKPOINT D3: Darkhold queen's chamber (fix.ds1.deadtriggers, GPL-203 @0x389)
> **Save:** `QA-D3-pre` · LOOK at the chamber creatures (-2263, -1209).
> **Pass:** look text for each.

Expected residual: the two runtime-variable GNAME[39] rows stay as
shipped (known-bugs §3.5): if one of those looks still does nothing,
that is the documented remainder, not a regression. With D1, D2 and D3
passing, fix.ds1.deadtriggers is runtime-confirmed: those four static
rows are the entire repair, and the loot on the Wyvern Master (Drake
Armor 30013, Wind Ring 30011) is the area's must-grab.

### Phase 20: Captured Gladiators, Korbnor

War preparations. Korbnor: Cragg's body (reward: the +3 two-handed
Great Axe, 4,000 XP), the **Genie Bottle (30029)** and its **three
wishes**, the Orb of Knowledge (31014; save it, sell for 10,000 after
the War), the Shadow King's chain chest armor and +1 Blackmace. **No
resting in Korbnor** (walkthrough). Wish guidance: *genie's aid in the
war* is the standard pick (grants the Quicksilver Glove, 30021, and
shadows fight wave 1; it also sidesteps final-battle variant 4 by
skipping wave 1). Duplicate-a-weapon second (El's Drinker 30001 or
Dark Flame 30000; heavy weapons cannot be dual-wielded). Wealth is the
worst. The bottle dies after the War. Save: `korbnor-pre-wishes`.

### Phase 21: THE WAR (final battle)

Pre-trigger checklist (all MUST): Messenger's Scroll (30058) in
inventory; all three alliances formed; the ssurran quest-giver's exit
played out; Wyrmias handled correctly.

Pre-trigger evidence (the blame baseline): screenshot the party
inventory showing the scroll, record the alliance state in writing,
note the Wyrmias disposition and the ssurran exit, and keep `QA-D6-pre`
plus a `save-inspect.py` dump of it alongside the screenshots. If the
battle ever fails, this separates an earlier quest-state problem from
the stage-gate fix.

Pre-battle (walkthrough): Strength/Enlarge up (slot 1's frozen leg and
the scrolls cover these), Blink + Haste from slot 4 (the only leg with
L3+ slots), Resist Fire on everyone (your own walls), fruit consumed
to conserve slots, **both Walls of Fire pre-cast by slot 4 before
entering combat** (furthest wall first; allies will walk into them,
leave maneuvering room).

> ## 🔊 QA CHECKPOINT D6: Final battle stage gate (fix.ds1.stage-gate since beta.7, off by default, GPL-62 @4323)
> **Save:** `QA-D6-pre` immediately before the War triggers · clear a
> stage quickly, inside the inter-stage time window.
> **Pass:** the next stage still starts. Unpatched: it starts only
> after a pause (the stage gate retries until its window has
> elapsed). The old workaround,
> dragging out every fight, is what this fix retired.
> Variant 4 (empty arena): start any combat, use the genie bottle's
> "help me defeat an army" mid-combat; with the war-aid wish wave 1 is
> skipped entirely.

Victory: **Dragon's Bane (+4 long sword)** drops on the ground; the
commander's body has the +3 Great Axe and full metal armor. **Loot
everything before leaving: bodies vanish on map reload** (ground items
persist). 20,000 XP to the party.

### Phase 22: Epilogue

> ## 🔊 QA CHECKPOINT A2: Alhena at the campfire (fix.ds1.alhena-campfire)
> **Save:** `QA-A2-pre` · with the caravan raided earlier in the run,
> after winning the final battle, arrive at the Elvish Caravan
> campfire.
> **Pass:** Alhena spawns and greets. Unpatched: she never
> materializes (the walkthrough author records the same bug
> independently).

Then the Teaquetzl war council (Chahl died; accept the chief offer,
1,000 XP each).

---

## 3. DS2 route, in order

Import the finished four (CharTran from DOSBox, both game dirs mounted;
forces Hideous difficulty; back up CharSave.gff first) or roll fresh
with Telepathy for everyone. Import notes: Helm of Contemplation and
Belt of Might become chest armor, leave equipped; cloaks/necklaces/
rings need re-equipping; bags of ceramics from conversion: do not
touch; extra heavy weapons enable dual-wielding. Outside the mines,
create `DS2-TRANSFER-pre` saves across a few ordinary region
transitions (1.1 README item 10: transfer lockups).

1. **Tyr**: first battle; Notaku (merchant: dye, drake hides); Boric
   later (1,000 cp mine fee, haggles to 600). Create `DS2-TYR-guard-talk-pre`
   before speaking to the Tyrian guard (1.1 README item 9: the old crash
   report). **Expected dead: the two
   Tyr thief-chase pickup rows on object -900** (no pickup handler
   exists in the shipped data; documented remainder, do not report).
   Attack row -418 is one of the 37 fixed rows: if fought, note the
   response.
2. **The Sorrows**: Shandel & Ladle, umber hulks, the temple region,
   the captured villager, feyr teeth, the barrier. Create
   `DS2-SORROWS-chest-pre` before the trapped chest and
   `DS2-UMB-HULK-combat-pre` before an Umber Hulk fight. The
   chest-transform trap is on the SSI 1.1 README fix list: a character
   turning into a chest is a REGRESSION report.
3. **Heist**: Arslan, Fayina, Acar, Boric, templars, Kalaobuta.
4. **Tapestry Puzzle 1**: the mosaic-region trap is 1.1-README-fixed.
   Create `DS2-TAPESTRY-transition-pre` here: enter, leave, and make
   the return trip through a mosaic region (1.1 README item 7).
5. **Magnolia**: ranger boots, rescue options.
6. **Jann Tribe**: Sultan's tent, the traitor. **Fixed row: the Jann
   talk pair -> GPL-69@1; talk to the Jann and note the scene plays.**
7. **Humbleton Forest**: Dariya, food run, pool of heroism, snake eggs.
   **Fixed rows: forest attack -146 -> GPL-29@1229 and forest look
   -445.** The pendant/Dariya freeze is a 1.1-README-fixed item: create
   `DS2-PENDANT-DARIYA-pre` before the delivery. Charged-weapon caution starts here: **a Beast Club or Life
   Stealer whose charges run out VANISHES instead of reverting
   (known-bugs §2.3, unfixed): treat charge exhaustion as disposal.**
8. **Yuan-ti Temple**: Surrakina, Jestris, captives, Tantris, Solurnis.
   Party-disappearing-in-caves is a 1.1-README-fixed item: create
   `DS2-YUANTI-party-pre` before the cave transition.
9. **The Veiled Alliance**: Matthias, Aleka, Nnamdi; Tapestry puzzles
   2-3.
10. **Kalak's Pyramid**: Kovar's mansion, Abelard, Raenika. Resting
    here locking up is a 1.1-README-fixed item: create `DS2-PYR-rest-pre`
    at the entry and test rest + reload.
11. **VA HQ Assault**: the archives, four artifacts, Tapestry Puzzle 4.
    **Fixed rows: look -1923 and the tapestry look -1922 -> GPL-163@1800:
    LOOK at both.** Must-grabs: **Zorani's tunic (you are stuck and
    cannot finish the game without it; keep until the tapestry repair
    is done)**, the Ring of Strength (drain cover at 14, pushes STR to
    25), Coal Ember (brazier 16 -> opens Ringing Mountains), Feather
    Fan + Dye (chest 18), the torn tapestry (17). Cup of Life from
    Sylvain (ask anytime). Mine entrance: pay Boric in Tyr (marker 13
    on the walkthrough's Tyr map, not a route number here); the mines
    sit northwest of Humbleton Forest, deliberately delayed until
    Notaku's drake-hide quest is done (walkthrough).
12. **Silt Sea Islands**: missions, Keign and Drisha, Generoe.
    **Fixed rows: the Silt Giants attack trio -418/-209/-406.**
13. **Cloud Tops**: half a flute, air drakes, **Lyre of the Winds**.
14. **Upper Mines**: Foreman Melody, the sick miner, **Blick (25,000
    XP; his note is the elevator key: read once, then droppable)**, the
    ore cars (wheel alignment: match the wheel's top-left corner to the
    axle), stone picks (campfire 3, sites 11/22/24), Winchester's
    whistle (keep), three ore veins at 18.

> ## 🔊 THE ELEVATOR CAPTURE (Card B route 1, cookbook/capture-sessions.md)
> The headline bug is UNFIXED in 0.3.0. Regions 56/57/58; the shaft is
> object 5807 (usetrigger 3753, 287 in MAS-57); the ride chain is
> GPL-287; the ride service (ovr35 + 0x1d2e) does
> `load_resource("PAL ", region)` inside the transition window, which
> is the freeze lead (elevator-digs-2026-11-02.md).
> **Save:** `elevator-pre-ride` to slot 1 immediately before using the
> switch; copy `before.SAV` out of the overlay. **Do:** ride. The two
> outcomes collect DIFFERENT evidence; only the success branch produces
> a save pair.
> **If it succeeds:** save to slot 2, copy `after.SAV` out of the
> overlay, then run
> `save-inspect.py save-diff before.SAV after.SAV` +
> `save-semantic-diff.py` on the pair.
> **If it freezes:** quit IMMEDIATELY and copy the overlay's
> `DARKRUN.GFF` out untouched BEFORE relaunching the game (the engine
> rewrites DARKRUN from DARKSAVE at every boot: one careless relaunch
> erases the freeze evidence). There is NO after.SAV in this branch and
> no pair comparison: the primary artifact is the frozen `DARKRUN.GFF`
> itself (its half-committed bytes at the freeze point are the
> evidence, Card B route 1), preserved together with `before.SAV` as
> the known-good baseline state. Run the single-save inspection
> (`save-inspect.py before.SAV`) for context if useful; the differ
> needs a pair that does not exist here.
> **Workaround to keep playing:** dismiss all party members except
> one, ride solo, re-hire below. The walkthrough's alternate (drop
> enough items; the bug may be party weight) matches the engine's
> "Too heavy a load to carry" prompt on arm 37: worth one try, and
> whichever workaround works is itself a report datum.

15. **Lower Mines**: Black Furrow, Rattlenook, Hourglass, Spiderleg,
    the Chase, Old Digs.
16. **The Underdark**: soup kitchen, **the laboratory: the seven
    wizard-lab use-with pairs (-4413..-4419 with -4407 -> GPL-98@1) are
    fixed rows: use each pair and note the response.** Arena, Elder
    Brain, **Promere's Hammer**, interrogation.
17. **Ringing Mountains**: Draxans, Verini; the Fire Ruby (via the
    Coal Ember tapestry).
18. **Verini Temple**: the murder mystery, crafting.
19. **Volcano**: Galinix, Jumpin' Jack, the Seal. **Fixed row: attack
    -209.** Note: the walkthrough flags Volcano content as
    Easy-difficulty-only, and importing forces Hideous: if Volcano
    content is missing, that is one observation line, not a bug hunt.
20. **Cup of Life** -> **The Crypt**: grates, Kovar, Jumah, Hall of
    Heroes. **Fixed row: look -2994: LOOK at it.**
21. **Temple of the Cosmos**: Cosmic Scepter, the elemental gates, the
    Lord Warrior finale. Create `DS2-LW-finale-pre` immediately before
    the finale: "The Lord Warrior will give his speech and
    combat will begin" is a 1.1-README-fixed item; if he stands silent,
    that is a REGRESSION report.

### The deadtrigger check tables (fix.ds2.deadtriggers: all 37 rows)

Run these as you pass. A FAIL row is a fix bug: file it. The two -900
rows are expected dead, not findings.

| Object(s) | Area | Interaction | Handler repointed to | Fixed in | Rows |
|---|---|---|---|---|---|
| Shared prop -2975 | 13 region scripts (the Limbo-placed prop) | use | each region's own alive handler; the two v0.1.1 rows are GPL-30 -> GPL-45@1556 (GPL-40 attested) and GPL-64 -> GPL-64@1 (the self-rearming shape, GPL-74 attested), already counted here | 18 rows v0.1.0 + 2 rows v0.1.1 | 20 |
| -418 | one row; the object is placed in both Tyr and the Silt Giant lands | attack | own region's handler | v0.1.0 | 1 |
| -406, -209 | Silt Giants; Volcano | attack | own region's handler | v0.1.0 | 2 |
| -1923, -445, -2994 | VA HQ; forest; Crypt | look | own region's handler | v0.1.0 | 3 |
| -1922 (the tapestry) | VA HQ | look | GPL-163 @1800 (MAS-51 attested) | v0.1.1 | 1 |
| -146 | forest | attack | GPL-29 @1229 (MAS-1 attested) | v0.1.0 | 1 |
| Jann talk pair (-106) | Jann tribe | talk | GPL-69 @1 (MAS-59 attested) | v0.1.0 | 2 |
| -4413..-4419 with -4407 (7 pairs) | Underdark wizard laboratory | use-with | GPL-98 @1 (alive twins GPL-114 register the same pairs) | v0.1.1 | 7 |
| **Total repointed** | | | | | **37** |
| -900 (2 rows) | Tyr thief chase | pickup | LEFT: no pickup handler exists anywhere in the shipped data | not fixed, by proof | 0 |

Rows column reconciles to the fix doc's census: 27 rows in v0.1.0 (18
shared-prop + the attack trio and three looks = 24 within-chunk, plus
the Jann pair and the forest attack = 3 cross-chunk) + 10 rows in
v0.1.1 (the tapestry look, the two shared-prop rows above, and the
seven wizard-lab pairs).

DS2 gear worth knowing (drops from creature-inventories-ds2): **Lotulis
(652, 35,000 ceramic)** on a body in the Heist arc; **Longsword 645
(35,000)** drops from Surrakina, Firegazer, Donno and Romila; Boric
readies a 15,000 Lotulis; the map-owner stock block carries a Great
Axe (608), Gythka (630, 20,800) and Axes (635, 20,000).

Audio residuals that close with this run: one ear test of the OGG
music under the GOG conf (known-bugs §2.5; staging loads all 40 tracks,
so it can ride this rig), one clean-MEL launch confirm (§2.6, already
evidenced by every boot). One line each in the report.

---

## 4. Save discipline

- 10 slots; exceed via file copies (`Save*.sav` + `DARKRUN.GFF`; DS2
  restores DARKRUN with its saves, always).
- Titles, when the game takes them, follow `<game>-<area>-<why>`;
  keep a slot ledger in a scratch note regardless.
- Danger saves (irreversible or soft-lockable): `undermountain-pre-prince`,
  `pens-pre-trustee-fight`, pre-Dagolar before the Keldar fight,
  `korbnor-pre-wishes`, `QA-D6-pre`, `elevator-pre-ride`.
- QA saves: `QA-<letter>-pre` exactly as each banner says.
- Structural: at every region entry after a transition
  (`<area>-arrived`), and after every obelisk activation.
- Never save during scripted activity (dialog trees running, escorts
  in motion, events playing).
- Roster caution (unverified engine rows, §3.7.12): pause before any
  DELETE in the roster while scrolled; check thief skills on any newly
  created character (may spawn at 0).
- Bug-capture saves: the companion suite
  ([qa-save-suite-2026-11-20.md](qa-save-suite-2026-11-20.md)) defines
  the three-tier save campaign beyond the QA checkpoints above (the
  full SSI 1.1 README regression set, community-bug investigation branches,
  and the evidence/metadata templates). Tier 1 rides this run at sites
  the route already visits: `DS2-PYR-rest-pre`,
  `DS2-SNAGGLE-potion-pre`, `DS2-MAGNOLIA-second-pre`,
  `DS2-CHAND-quest-pre`, `DS2-PRAYER-cast-pre` + `DS2-CHARM-clear-pre`,
  `DS2-UMB-HULK-combat-pre`, `DS1-MINDHOME-reask-pre`,
  `DS1-GEMFIELDS-domes-pre`, `DS1-KELDAR-encounter-pre`,
  `DS1-WYRMTEMPLE-spawner-pre`. Tier 2/3 are dedicated branches fired
  on copied saves, never on the playthrough state.

## 5. Reporting

Report results in two separate classes: **fix validation** (does the
enabled repair behave: the QA checkpoints) and **game regression
testing** (does unrelated original behavior still hold: the save
suite's 1.1 README set and community cards). A passing checkpoint
establishes the first only: passing the Darkhold dead-trigger checks
confirms those repaired registrations, not that the whole Darkhold
sequence is sound.

File issues at VirInvictus/opends titled `beta QA: <site letter(s)>
<pass/fail>` with:

```
site(s):       D1..D6, T, G, W, W2, M, S, H, L, O-R, O-F, A2, P1, P2, P3
result:        pass / fail per site
game version:  GOG 1.10
fixes enabled: the section-0 inventory (darkfix-ds1 0.2.0-beta.9,
               12 entries); see
               .testing_facility/ds1-patched/darkfix-applied.json
environment:   docs/qa/QA_REPORT.md (Fedora 45,
               dosbox-staging 0.82.2, SB IRQ 7 rig)
what happened: one or two sentences per site; Ctrl+F5 screenshots
```

A FAIL is as useful as a PASS. Anything unexpected (a crash, a wrong
line, a scene misbehaving nowhere near a fix) is worth reporting even
without a site letter. DS2 deadtrigger confirmations go in as their own
note (the fix doc's in-game scene proof rides these played sessions).
Issue #18 tracks the beta runtime QA.

## 6. Sources

Repo: known-bugs.md, qa-packet-ds1-script-repairs-beta.md,
chargen-flow.md, rules-tables.md, spell-catalogue-ds1.md,
spell-catalogue-ds2.md, item-catalogue-ds1.md,
container-contents-ds1.md, container-contents-ds2.md,
cookbook/capture-sessions.md, cookbook/edit-ds1-party.md,
elevator-digs-2026-11-02.md, docs/qa/QA_REPORT.md.

Community: gibberishh's completionist walkthroughs,
classicgames.sorcerers.net/darksun1/ (01gameinfo, 07fields,
16messenger, 34korbnor, 35war) and /darksun2/ (02party, 13vahq,
16minesup).
