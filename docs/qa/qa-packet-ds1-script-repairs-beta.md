# QA packet: darkfix-ds1 beta script repairs (v0.2.0-beta.1 through beta.11)

How to test the beta fixes and report what you see. Every check
below is a local scene: a save anywhere near the site, one or two
actions, one observable. Each site is a two-minute check once the
setup is done. You can test one site or all of them; every report
helps.

## Setup (five minutes, once)

1. **Back up your install folder.** The applier also keeps a
   `darkfix-backup/` copy inside the game folder and can revert
   everything, but an out-of-band copy is free insurance.
2. **DOSBox with an overlay mount.** The game must never write to
   the real install folder (the original engine zeroes
   `DARKRUN.GFF` on boot if it can write there). In your DOSBox
   config or on the command line, mount the install read-only and
   an empty folder as an overlay:

   ```
   mount c /path/to/install -readonly
   mount c /path/to/writable-overlay -t overlay
   ```

   (`tools/repro/` in this repo does this automatically with
   `python3 tools/repro/repro.py ds1-smoke --play`.)
3. **Sound on.** The game's MEL DSP detect fails without sound and
   some scenes misbehave.
4. **Get the beta zip** from the
   [release page](https://github.com/VirInvictus/opends/releases/tag/darkfix-ds1-v0.2.0-beta.11)
   or newer (the zip is the release). Older betas do not work for this:
   beta.2 to beta.9 stop with "gff-cat not found" unless you have built
   our tools, and tracking had wrong bytes up to beta.4. All you need is
   Python 3.11 or newer. Unzip it, and apply with the default set
   (001 + 002):

   ```
   python3 apply.py /path/to/your-install-copy
   ```

5. **Enable the beta fixes you want to test** by name, repeating
   `--enable` for each. If you already applied a set, or an older
   beta, add `--reapply`. Then verify:

   ```
   python3 apply.py /path/to/your-install-copy --reapply --enable fix.ds1.tracking
   python3 apply.py /path/to/your-install-copy --verify
   ```

   Add `--dry-run` to see what would be patched without writing.

Run the game, make a save near each site (the game's own save
menu), and work through the checks.

## The checks

Shipped fixes (001 + 002, enabled by default in this beta):

- **D1. Darkhold wyvern (regions 30/31)**: approach the wyvern
  scene's creature and LOOK at it. Pass: the look text appears
  (unpatched: silence, the trigger is dead).
- **D2. Darkhold portcullis guard**: attack the portcullis guard
  (-255). Pass: it fights back (unpatched: it never registers an
  attack trigger).
- **D3. Darkhold queen's chamber**: look at the chamber creatures
  (-2263, -1209). Pass: look text for each.
- **D4. Lava Rifts ranger**: approach the ranger, leave, return,
  twice. Pass: the ranger's own scene plays once, no endless
  loop, no duplicate Iron Necklace in your inventory.
- **D5. Gedron, Linara**: deliver the extract, then talk to
  Linara again. Pass: her menu opens (unpatched: a one-line dead
  end), and Jasmine's spellbook topic is discussable.

Beta fixes (turn on with `--enable`):

- **T. Tracking (fix.ds1.tracking)**: with a ranger (levels 13-16
  class code) in the party, go to the bodies on region 8's
  outskirts and use the tracking interaction. Pass: the roll can
  succeed and reads as a roll (roughly score-minus-chance);
  unpatched: it never succeeds no matter what.
- **G. Sewer grate (fix.ds1.grate-hack)**: in the slave pens,
  with a weapon in hand: (a) the grate's use menu offers "hack
  the lock off"; (b) a successful hack prints "<name>
  successfully hacks the lock off with his/her <weapon>. The
  grate opens." and the grate opens; (c) attacking the grate
  breaks the lock on a Strength-sized roll (sometimes fails),
  not always. Unpatched: (a) never offered, (b) never opens, (c)
  always breaks. Known original-script text faults at this site
  (Obsidian Edition runtime review, relayed 2026-12-19, check
  during the QA run): the weapon-name search loop names the wrong
  weapon, and string 0xB9B is missing a space. Both are faults in
  the ORIGINAL script's text, not in the fix; text repairs are a
  separate decision.
- **W. Rebel Mindhome (fix.ds1.mindhome-award)**: complete the
  spider task, then talk to the leader twice more. Pass: the
  +5000 XP award appears exactly once. Unpatched: every re-talk
  awards it again.
- **M. Region 9 messenger (fix.ds1.messenger-trigger)**: enter
  region 9, stay through the elves' departure (do NOT leave the
  region). Pass: the messenger arrives and his scene plays
  without a region re-entry. Unpatched: he only ever arrives if
  you re-enter the region after the elves leave.
- **S. Draj serf (fix.ds1.serf-follow, balance-class)**: during
  the Fields of Draj escort, walk far ahead (> 14 cells) before
  the region-10 exit and exit. Pass: the serf comes along and
  the obelisk gem is awarded once. Unpatched: he stays behind
  and a later re-talk can yield a second gem.
- **H. Halfling party member (fix.ds1.halfling-race)**: skip this one
  unless you have a halfling in the party. DS1's character creation does
  not offer the race, so we know no normal way to test it; if you have a
  save with one, we would like to hear. With a halfling in the party, talk to the caravan's halfling at the
  Elven Caravan (GPL 31; the trigger is region 26's -206 talk
  object -- the old "slave pens" attribution was corrected
  2026-12-19 against the world dump; the pens hold Legcrusher and
  Trustee). Pass: the greeting addresses a halfling as one, and
  the insult names the race. Unpatched: generic greeting, the
  insult names nothing.

- **W2. Rebel Mindhome after peace (fix.ds1.mindhome-reask, beta.9)**:
  bring the spider prince to the leader and make peace, without killing
  the spiders. Leave the prince elsewhere, then talk to the leader
  again. Pass: "Leave us in peace!". Unpatched: the quest starts over
  ("Do you come in peace, or are you killers like the spiders?"). Also
  check that a first visit, before any deal, still starts the quest.

- **L. Legcrusher gone (fix.ds1.legcrusher-gone, beta.3)**: in
  the slave pens, kill Legcrusher (the half-giant monster
  trainer, -326), then walk to the arena gate and talk to Kurzak,
  and talk to Dinos. Pass: after he is dead, Kurzak's call, his
  three greetings, the half-giant answer, and Dinos's warning all
  use the replacement lines (fixes/009-legcrusher-gone.md lists
  each); before he is dead, the shipped lines play unchanged.
- **O-R. Trustee rounds (observation, no fix; corrected
  2026-12-28)**: knock on the pen door and pick the fight path,
  then watch the Trustee work and talk to him afterwards. This
  used to be the beta.3 fix check; the fix is withdrawn (beta.8)
  because the stall is disproven: GPL 8's rounds switch has an
  `orelse` default at 0x1020 that covers states 1, 5 and negatives
  with corner (111, 87), so the negative state self-heals
  (fixes/010-trustee-rounds.md). Expect, with no fix present: he
  keeps moving between his corners and his dialog is not stuck on
  "I'd love to talk more, but I have to get back to work"; he
  still opens for a bribe. A stall here would refute the
  correction; report it either way.

- **O-F. Battlefield slave (observation, no fix; corrected
  2026-12-28)**: free the battlefield slave, leave region 9, and
  return. This used to be the beta.4 fix check; the fix is
  withdrawn (beta.8) because its carrier block (MAS 9 @0x9e) is
  unreachable dead code (fixes/011-slave-follow.md). Record what
  the slave does after the return, with no fix present: resumes
  following, or stays put. Either answer settles whether the
  open row's symptom exists at all.
- **A2. Alhena (fix.ds1.alhena-campfire, beta.4)**: reach the
  endgame with the caravan raided earlier in the run, win the
  final battle, then arrive at the campfire. Pass: Alhena spawns
  and greets (unpatched: she never materializes).

Option (turn on with `--enable`):

- **D6. Final battle stages (fix.ds1.stage-gate, beta.7)**: clear a
  stage of the final battle quickly. Pass: the next stage starts at
  once. Without the option it starts after a wait; tell us roughly how
  long, with the walk cursor active.

## Checks of our reading

These need no fix. They test what we read in the program against the
game. Take a screenshot (Ctrl+F5) at the place and compare it with a
render of the same region:
`region-render <install>/RGN2A.GFF -o rgn2a.png`.

- **P1. Region colours**: the arena (region 0x2A), region 2, the Elven
  Caravan (0x1A) and region 0x1C. Pass: the ground, walls and objects
  have the same colours as the render (#53).
- **P2. Object heights**: right after entering the region, without
  touching anything. Region 14 at tiles 98,18 and 121,24; region 42 at
  tile 59,18; region 45 at tiles 108,55 and 105,57. Pass: the object
  stands where the render puts it, not 20 to 64 pixels off (#67).
- **P3. Region exits**: walk out of a region and note where you arrive.
  Region 2 at its west edge (row 90 to 92) should lead to region 4 at
  tile 122,96; region 45 at tile 120,80 to region 8 at 33,29; region 30 at
  its south edge (column 61 to 63) to region 31 at 25,8. The full list is
  the [world graph](../catalogues/world-graph-ds1.md) (#69).

## Reporting

Open an issue at
[github.com/VirInvictus/opends/issues](https://github.com/VirInvictus/opends/issues)
titled `beta QA: <site letter(s)> <pass/fail>` with:

```
site(s):      D1..D6, T, G, W, W2, M, S, H, L, O-R, O-F, A2, P1, P2, P3
result:       pass / fail per site
game version: GOG 1.10
fixes enabled: (paste from --status)
what happened: one or two sentences per site, screenshots welcome
                 (DOSBox Ctrl+F5)
```

A FAIL is as useful as a PASS: say what you saw instead. Anything
unexpected (a crash, a wrong line, a scene that misbehaves
nowhere near a fix) is worth reporting even without a site
letter. Thanks: every report moves these fixes from beta to
default-on.
