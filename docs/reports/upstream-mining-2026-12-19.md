# Upstream mining, 2026-12-19 (issue #57 audit)

Repo-by-repo research audit of the Dark Sun ecosystem against OpenDS's
documentation, run as issue #57's first full pass. Method: 11 read-only
research agents in three waves (4 + 4 + 3), each with a baseline, a
distinct subject, and a shared scratch ledger; a coordinator dedupe
pass; and a claim-verification pass over every claim filed publicly.
Fences held throughout: no upstream comments or outreach, no edits to
reference clones beyond `git fetch` (remote refs only), no code or doc
action on findings this session (filed as issues per Brandon's
2026-12-19 call; the action lanes are for another day).

The two image-pack fixes (#51/#52) landed alongside this audit as
image-extract v0.5.2/v0.5.3; the runtime gate that verified them also
settled the DS1-RLE row-order question the mining surfaced (see
Conflicts).

## Tracker

| Source | Baseline | Reviewed through | License / scope | Surfaces covered | Gaps |
|---|---|---|---|---|---|
| daaki85/darksun-recompiled | pin `816ab9f` (= 2026-12-02, not Nov 23; pin correction below) | `6df8690` (Dec 18), 680 commits, 10 releases v0.1.1..v0.2.6-alpha | MIT (their code; game-derived lifts excluded) | engine/code deltas, GPL strings, releases/PRs, docs/STATUS | per-commit line coverage of the 680-commit window is arc-level |
| daaki85/darksun-obsidian-edition | cross-read pin `0f5b7ee6` (Nov 20) | `853ae470` (Dec 18), 3,286 commits, 12 releases v2.20.0..v2.21.6 | GPL-3.0 mod; original-behavior findings separated by upstream discipline | GAME-BUGS, DEVELOPMENT-GRAPHICS, spell/item/save records, audio, ecosystem | mod-churn commits summarized as one-line class, not itemized |
| Zenlor darksun (mirror moolite/darksun; canonical git.sr.ht/~zenlor/opends) | issue #49 (Dec 8) + Dec 10 reply | mirror master `a34f7fe` (Dec 10/11); sr.ht tip verified identical via log RSS | research repo (license not declared in-repo) | named commits, gplh.md, wiki pages, canonical-vs-mirror | branch-by-branch tree diffs not done (sr.ht API limits); Zenlor's private "oracle" rebuild is provenance-limited |
| Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced | sprite-comparison comment (Dec 9) + Dec 10 palette exchange | v0.9.7.7 / `1ce0ea8` (Dec 17), all 15 issues | GPL-3.0 port; original-vs-port separated by TRACEABILITY rule | issue #2 thread, releases, ORIGINAL_BUGS.md, TEXT_WINDOW.md, decoder sources | dev-tree history is private (squashed main); YouTube videos not consulted |
| TimQuester/DarkSunTools | issue #14 + Dec 10 update | v1.16.5 (Dec 14), 52 commits reviewed | Apache-2.0 | format commits (OJFF/RDFF, BMA/ACF, DATA, NAME), string codec, releases | resource-text coverage spot-checked, not exhaustive |
| CalvinRodo/yuan-ti | f61c5bd / v0.1.65 (Nov 7) | pushed_at 2026-11-07 (frozen) | their own license; approximation vs original separated | tracker (branches, PRs, issues) | private-fork activity unknowable; Calvin's Reddit chats out of scope |
| Preserver Engine | issue #33 + Dec 11 exchange | Dec 18 | published evidence only (no public repo) | #33 thread, adoption accuracy audit, account/repo hunt | runtime measurements remain Preserver's word (correctly attributed); ElWardoLoco association uncorroborated |
| dsoageofheroes (7 repos) | cross-read pins | tips: all pins == tips (libgff `839b11d` May 2025) | MIT/varied | fetch + metadata for all 7 | none — frozen |
| JohnGlassmyer/dsun_music | prior adoption baselines | `79b6927` (2021-12-09) == tip | MIT | fetch + account sweep | none — frozen |
| greg-kennedy/DarkSunOnline (.dso-online) | symbols.txt mining (3,530/3,527) | `675aa86` (2025-05-27) == tip | AGPL-3.0 research-only | symbols re-count, wiki, issues, account | "actively maintained Feb 2026" claim in our profile is publicly unverifiable |
| ScummVM + ecosystem sweep | upstream-projects §9 | Dec 19 | - | scummvm.org news, engines dir, commit search, GitHub project search | wiki behind Anubis (site-search only); forums thread not read in depth |

## Finding matrix

Dispositions: **update docs** (verified change to fold into a named
OpenDS doc), **verify first** (evidence pending our own re-check),
**known already** (covered, kept as corroboration), **intentional
divergence** (upstream's own choice, not engine evidence), **no delta**.

### daaki85/darksun-recompiled

- **Pin correction**: OpenDS pins `816ab9f`, which is dated 2026-12-02
  ("Honour the Loader's patch switches"), not Nov 23. Effective audit
  window: Dec 2-18, 680 commits, head `6df8690`. The cross-read's
  "pinned Nov 23" prose predates the pin. **update docs** (§6 profile
  + cross-read follow-up row).
- **Unpackaged GPL strings (feeds #54)**: Recompiled commit
  `2a92a11` (PR #60, Dec 2, release 0.1.3-alpha) redefines the
  ORIGINAL engine's latent kind-2 string type. The reader routine
  (pattern `8ADA80E303C0E202C0EB060AD3`, exactly once per binary:
  DS1 file 0xD14D, DS2 0xF726) computes `(x << 2) & 0xFF` — a SHIFT
  that drops the carried bits (`and bl,3` before `shr bl,6` zeroes
  the or), so stored `0xC0` decodes to `0x00` and NO input byte
  decodes to `0x03`: the original kind-2 form cannot terminate,
  which is presumably why no shipped script uses it (re-verified).
  Upstream NOPs the `shl dl,2`, making kind-2 plain 8-bit
  pass-through with a real 0x03 terminator. CORRECTION from claim
  verification: the mining agents first read the routine as a
  rotate-left-2, and OpenDS's gpl-vm.md:325 plus the gpl-disasm/
  gpl-asm decoders encode that rotate reading — which differs from
  the engine for 192 of 256 stored values. Arkana's ORIGINAL_BUGS
  entry (shift, unterminating) is byte-correct. The correction is
  now TWO items: fix our own latent-kind-2 semantics/doc (no
  shipped data uses the kind, so the change is safe), and the
  dialect-fork caveat for when Recompiled-tooled data lands
  (TimQuester's Russian translations, announced for January).
  **verify first** (our byte-read vs the engine's runtime behavior
  cannot be exercised — kind 2 is unused), then update gpl-vm.md
  string sub-types, the decoders, and gpl-bytecode.md.
- **Widescreen/day-night RE research docs** (`83d6455` Dec 6, SL doc
  corrected `0783f0d` Dec 8): DS2 redraw entry points (centre camera
  248E3, terrain 2E71C, objects 29CAE, scroll-state map DS:29EBh+,
  Mode X pixel formula), SL 520-entry combatant table at
  (load+3972h):0C36h, midnight-lighting DAC tables. **update docs**
  (§6 + dispatch-table-ds2/engine-quirks verify-first candidates).
- **WOTR sprite decode** (`aef86bd`/`e648e9f`, ravager_blit.c):
  independent engine-side corroboration of our PLAN/PLNR decode;
  one micro-delta — the codec tag sits at frame +5 (one unnamed byte
  at +4), where presentation-formats.md §1's phrasing implies +4.
  **known already** + one-line verify-first on the doc.
- **Release train + docs restructure**: 10 alpha releases, docs/
  releases/* + docs/research/* index, STATUS-HISTORY split.
  **update docs** (§6 profile refresh).
- **No delta**: GPL opcodes/VM semantics (zero new findings in the
  window), save/format discoveries, systematic DS1-vs-DS2 studies,
  licensing (MIT LICENSE predates the pin; our profile already links
  it).

### daaki85/darksun-obsidian-edition

- **Profiles stale**: our §6 says "2.19.2, DS1 mod, still in DOSBox";
  reality is 2.21.6 (Dec 18), both games playable from the Loader,
  engine choice of GOG DOSBox / DOSBox-X / Recompiled. **update docs**.
- **New relay channel toward us**: OE keeps
  `reports/community/` notes addressed to OpenDS ("not posted"),
  including a darkfix-ds1 0.2.0-beta.4 runtime QA with two
  original-script faults it carries (the pack's search loop names
  the wrong weapon; a missing space at string 0xB9B), a doubt about
  our `fix.ds1.tracking` encoding (bitsnoop operand imbalance,
  claim 5 of the verifier pass), Alhena/GF123 scope (the darkfix
  changes only the hostile-caravan case), and a QA-packet site H
  doubt (the "slave pens' halfling" looks like the caravan's
  halfling, region 26). Also cites our #33 and our handler tables as
  their opcode-naming source. **verify first** (all four), then fold
  into the QA packet (#18 lane) and CREDITS row 158.
- **Cure Critical Wounds contradiction**: their
  cure-and-alhena note gives exact bytes (ovr32 0x78BA0, spell 127 →
  file 0x7958F: `push 80003h`, 3d8, `add ax,3` = 3d8+3) and says our
  "data-vs-text gap confirmed 2026-11-17" (spell-effects.md ~:144)
  is wrong — they traced the handler we recorded as untraced.
  **verify first** (re-trace in our clone), then update
  spell-effects.md + known-bugs §3.7 row 8.
- **Original-game bug ledger extensions** (their GAME-BUGS.md at
  `853ae470`): saves stop improving (PH best row cap), psionicist
  saves use the thief group, dwarf/halfling CON save bonus is
  by-class and double-added on para/poison/death, Hold Person mask
  covers human→mul only, free-attack striker lookup reads another
  creature's turn when fight-list position ≠ map number, halfling
  sling +1 unreachable (with patch sites 7C4DD/7C4F3/7C527, DS2
  85B2B/85B41), weapons swing in acquisition order, stale creature
  AC in fight, area spells leave gaps at creature squares, Extra-HP
  renewals read the wrong record (7872Fh), Bestow Curse 0 rounds +
  Remove Curse only restores STR, multi-shot cancel spends nothing,
  Energy Containment blocks no-damage spells, Bless/Aid double push
  (7B03Dh), shop stack sold at unit price, stack buy wrap at
  65,535/32,767, fight music volume ratchets −15, talk menu paging
  never resets, recent-spells panel greys by power+icon arithmetic,
  floor redraw one row short every 16th row. **update docs** (§3.7
  fold, OE-sourced marks).
- **DS2 engine catalog**: same-engine notes with DS2 specifics
  (300 picture slots, saves at last table row, worn item spell never
  ends, resist-fire/cold test inverted, 71/102 item types weigh 0,
  19 weapon class lists differ, CHARTRAN mismaterials 20 weapons,
  ore vouchers >327 go negative, DEBUG strings on screen, SSI's own
  preserver-Dispel mend). **update docs** (new DS2 subsections).
- **Format/record findings**: spell save byte at +1Fh (bit 0 = save
  allowed), fear tag +11h bit 0x100 (Cloak of Bravery consumer),
  item type record +0Ah = range (darts 4 … bow 17; melee reach is
  NOT this byte), item record layout (+0/+4/+0Ch/+0Fh/+10h/+11h/
  +12h/+14h), creature sheet 47h bytes at DS:1661h with all field
  offsets, DSUN.EXE doc addresses are file offsets not linear,
  overlay segment immediates are fixed up at load (**patches may
  never move a segment word** — a patch-authoring safety rule for
  our own lane), cast-per-slot = spell byte +0 bits 2-7, off-sphere
  cast = caster level 0, GPL opcode usage census per game (SL
  250 scripts/67,566 commands, DS2 350/108,215), encumbrance/Move
  routine is dead code. **update docs** (object-formats, gpl-vm,
  overlay-formats, engine-quirks).
- **Graphics (feeds #51/#52/#53 context)**: DEVELOPMENT-GRAPHICS.md
  (573 lines): picture store = 300 slots + 741,376-byte XMS paged
  store, DS2 evicts on demand, area palettes PAL 1-45 with private
  entries 80-127/223-239 and per-area 224-239, cycled colours SL
  0-15+240-248 vs DS2 1-31 with cycler runs (SL table 16×8 at CS:6,
  set by region load 1CECFh, driven every 8 ticks; DS2 2CFDCh) —
  #53-adjacent; XOR line/point draw reads plane 0 with the read map
  never set (166B5h/16B58h, DS2 18BE5h/19088h). **update docs /
  flag into #53**.
- **Audio**: sound table at load+3A98h offset 08A2h, descriptor +6
  priority, +0Ah is not a volume, volume bytes DS:232Eh-2330h
  persisted in roster PREF 100; DS2 music is CD audio with fight
  music routines absent; DS2 title-menu track number discrepancy
  (track 2 vs the cross-read's 37) left **verify first**.
- **known already**: sling +1 resolution and Share Strength remover
  stand unchanged; dice-log oracle machinery unchanged in-window;
  Hold Undead living-drop confirmed independently.

### Zenlor darksun

- **Region palette rule (feeds #53)**: commit `fcd457c` (Dec 10): the
  region number IS the PAL id — fn_31ADB (file 0x26EDB) reads
  `PAL `/region from GPLDATA.GFF and writes all 256 DAC entries;
  GPLDATA carries PAL ids 1..45; the 46-byte table at DSUN.EXE file
  0x4CA20 is unreferenced by the loader (byte-confirmed rule: the
  function at 0x26EDB pushes 'PAL ' with the sign-extended region id
  and no lookup). CORRECTION from claim verification: Zenlor's
  commit frames the table as sitting in an "all-zero block", but
  that framing mixes coordinate systems — the block bounds are
  load-module-relative while the table address is a file offset, and
  at its actual file offset the bytes are flanked by non-zero data.
  Dead-ness rests on the loader not referencing it, which holds.
  Corrections vs older capture-derived mappings: 0x1A→PAL 26,
  0x1C→PAL 28, 0x2A→PAL 42; regions 2..8→PAL 2..8. DS1 GPLDATA has
  no GMAP/RMAP chunks. **update docs**: dsun-exe-re.md §3.3 ALREADY
  records "Resolved 2026-08-08: there is no such map" (another
  agent mischaracterization corrected); the remaining doc work is
  adding the positive loader rule and the 26/28/42 corrections.
  Cross-links #53.
- **setrecord grammar**: commit `931fe4e` (Dec 9): the 0x40 complex
  operand chain is `{u16 object, u8 depth, depth × field-id bytes}`,
  every byte a field id, no type byte at any depth; the LAST field
  is the one written; corrected counts 36 blocks depth 1, 7 depth 2.
  The prior type-byte reading mis-wrote 66 shipped blocks; our
  gpl-opcodes.md never states the chain grammar. **update docs**.
- **Combat dispatch**: commit `474c25b` (20 × u16 table at file
  0x800ab behind the dispatcher at 0x80276) plus the SAME-NIGHT
  correction `a34f7fe` (final commit of the repo): the dispatch is
  ICON-DRIVEN (sub_7ff30 turns the mouse pixel into an icon cell;
  compass actions come from a different switch at 0x812d6; the
  action word is 37bd:0x229). Universal overlay switch-table idiom
  (`b9 <count> bb <table> … 2e ff 67 <rel>`, keys descending u16)
  is a RE-method note for dsun-exe-re.md. **verify first, then
  update** (if dispatch-table-ds1.md inherits the retracted reading).
- **DS1-RLE row order**: their wiki claims rows top-down,
  pixel-exact vs a live screen (BMP 4002). RESOLVED by our runtime
  gate: confirmed for UI bitmap draws (shipped in image-extract
  0.5.2), world classes keep the libgff bottom-up order. **known
  already** (ours now), doc updated in the same release.
- **SCMD 0x20**: commit `95a9a4c` (Dec 8) reads flag 0x20 as a
  sound-slot trigger — CONFLICTS with Preserver Engine's sprite-swap
  reading (yuan-ti issue #164). OpenDS has no SCMD flag table in any
  reference doc. **verify first** (our own byte pass) before adding
  the flags row to object-formats.md.
- **Smaller leads**: 0x3A go param1 = destination OBJECT id, not
  packed coords (all 21 shipped sites; 0x3C goxy is the tile form) —
  **update docs** (gpl-opcodes 0x3A Notes); corpus-survey hazard
  (pre-fix gpldis re-decoded setrecord chain bytes as instructions,
  so any corpus statistic taken pre-fix is unreliable — relevant to
  #54's survey counts) — **verify first**; saving-throw decode
  (adjusted d20 must REACH the value; record byte 31 bit 0 enables,
  bits 5..7 category; word +17 bit 0x8000 = save-for-half vs
  cancel) — **verify first** vs spell record docs; spell effect
  dispatch is fully indirect (no compare chain; status byte
  [actor+0x3c] via computed pointer) — **verify first**; sprite
  draw records at ds:0x57d0 (10-byte, zkey = object index; the
  active per-frame table is 0x57d0, not the 0x8e94 display list) —
  **verify first**; their prior-art page's two pull-backs
  (segmented TOC runs begin at seg header +12; an open 0x5D sound
  param-count ambiguity 4-vs-1) — **verify first** on gpl-bytecode.md.
- **Known already (corroboration)**: 0x25 clone = 6 params; GPL
  evaluation order (strict left-to-right, no precedence — gplh.md
  was retracting Zenlor's own earlier claim, ours was right); DAC
  expand `(v << 2) | (v >> 4)`.
- **Canonical vs mirror**: sr.ht public, same six branches, tips
  identical (log/master RSS; api.sr.ht 404s, GraphQL needs auth —
  deeper tree diffs not done). gplh.md and the Ghidra/FBOV tooling
  live on side branches, not master. Zenlor's "oracle" rebuild is
  private/LLM-assisted per his #49 comment: DSUN.EXE file offsets
  are the checkable form; code.bin cites are provenance-limited.

### Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced

- **Span header completed (feeds #51)**: BitmapFrame.cs gives the
  full header — "an x word (high bit: the last span of the row), the
  decoded pixel count, the encoded byte count and the encoded
  bytes"; byte+2 = decoded pixel count, byte+3 = encoded byte count;
  the flags byte is the x word's high byte (0x8000 last-span, 0x01
  +256 column). Engine coordinates: gfx_draw_bitmap sub_1FF2A exe
  0x1532A, span stream 0x15452, run controls 0x15535. **update docs**
  (presentation-formats §1 wording) — #51 shipped in v0.5.2.
- **Transparency semantics (feeds #52)**: "rows are packed from
  column 0 with index-0 pixels as solid pixels, so areas that were
  transparent in the original sprite become opaque"; "leave index 0
  (or a chosen key colour) uncovered so it stays transparent";
  "Pixels no span covers are transparent" (decoder doc). **update
  docs** — #52 shipped in v0.5.3.
- **Row order**: their decoder maps the row byte straight to image y
  with no flip path (implementation evidence, marked asserted per
  their TRACEABILITY rule, no UNCERTAIN flag). Independent third
  confirmation of the top-down UI reading. **known already** (our
  runtime proof + shipped fix).
- **Region palettes (feeds #53)**: Dec 10 comment: loader
  reconstruction `sub_31ADB` (file 0x26EDB, code.bin 0x21ADB) reads
  PAL/region and writes all 256 DAC entries; capture-verified for
  regions 2 and 0x2A only ("matches on all 256 entries in every
  frame; palettes 39/41 differ in about 70 entries, mostly 80-127");
  guesses Zenlor's 0x1A capture came from outside the pens. Nothing
  newer refines the rule. **#53 evidence** (second independent
  confirmation; runtime verification on our side stays the gate).
- **Kind-2 decoder entry CONFIRMED against bytes** (correction from
  claim verification — the mining agents' first read had it
  backwards): their ORIGINAL_BUGS.md ReadBytes entry says the helper
  "means to rotate each byte left by two but masks the carried bits
  away, so it shifts instead; no byte decodes to 3 and every such
  text runs to 299 characters." The bytes agree: `and bl,3` before
  `shr bl,6` zeroes the carry-or, so the routine computes
  `(x << 2) & 0xFF` and stored 0xC0 decodes to 0x00. Arkana's entry
  is byte-correct, and OUR rotate reading (gpl-vm.md:325, gpl-disasm
  `rotate_left(2)` + 0xC0 terminator) is what needs correcting.
  See the daaki85 section bullet and Conflicts 3.
- **ORIGINAL_BUGS.md as a source**: 71 kept original bugs with
  DSUN.EXE coordinates + 47 Fixed-mode corrections (Dec 17
  snapshot). Highlights: Lava Rifts ranger sight re-arms GPL 100
  entry 86 instead of 445 (GPL data bug; update candidate for
  known-bugs), empty-menu infinite poll (0xB265/0xCB5B), SetContext
  16-context overrun → vm_fatal (0xA744), trigger pool full
  overwrites (0xCD25), save-sum byte unsigned (agrees Zenlor),
  Armor double charge loss, Mirror Image never stops blows, Dispel
  Magic sets condition 50 barring everyone, combat-music 2× stride,
  unarmed first pass reads stale [bp-4] (0x58019). Per-bug
  cross-check vs known-bugs §3.7 = **follow-up sweep** (not done
  this session; too large to fold here).
- **TEXT_WINDOW.md**: text-window routine sub_84F23 (overlay 185)
  with all GPL call sites; geometry (text panel BMP 3007 at (0,0);
  text box BMP 4002 at (58,6) — independently agrees with Zenlor's
  capture; portrait ICON 0x82A; 5 lines × 9 high, wrap 228 px);
  FONT/100 glyph pixels 0 = transparent, 0xFE body, 0x14 shadow
  ("all 1,422 narration shadow pixels of a GPL 175 menu are 0x11");
  DAC expand; "text printed but never shown survives a script's
  return: vm_run_gpl clears nothing" (gpl-vm fact). **update docs**
  (presentation-formats fonts/geometry, gpl-opcodes wrappers,
  gpl-vm residual text) + verify first.
- **Issue #5 note (Dec 12)**: attacking an OBJECT makes the engine
  read a creature record using the object's number (past the end of
  the creature table); original result hedged as "almost certainly
  no blow is struck". **verify first** (speculative on the branch).
- **Methodology/census**: 1,861 gameplay functions (1,556 ported,
  305 replaced, 0 remaining), 348 published oracle contract files
  with SHA-256 function fingerprints, "99.9% replay cases recorded
  from the original"; content census claims (250 scripts, 33
  regions, 55 fights, 27 windows, 13 scenes, 181 sounds, 31 music);
  credits OpenDS for file formats, the script machine, the
  executable catalogue, and the function table. **update docs** (§7
  profile).
- **Container census delta**: chunk types BMP/ICON/TILE/WALL + PORT
  + "BMA " — PORT and BMA are candidate presentation-formats deltas
  (Zenlor listed only four types). **verify first**.

### TimQuester/DarkSunTools

- **OJFF/RDFF names** (`51023a29`, v1.16.4): RDFF sub-record walk
  `{i8 loadAction @0, i16 type @2, i16 len @8, payload @10}`;
  combat name (1,2,49)→payload+33; mini (1,5,23)→payload+5; 410
  named records. **known already** — object-formats.md documents all
  of it (and our 352 DS2 creatures + 58 minis = his 410 exactly).
- **GFFI absence**: CINE.GFF carries no second GFFI marker (one hit
  at byte 0 vs GPLDATA.GFF's two); DarkSunRE's GffFile.cs states
  GFFI is only needed for segmented chunk lists. **update docs**
  (file-formats segmented-chunk section: GFFI is not mandatory in
  shipped files).
- **BMA/ACF animation + palette behavior**: container chain, delta
  canvas persistence, record grammar, op-01/14/15/16/3C semantics.
  **known already** — cinematics-ds1.md documents every one; their
  BmaReader.cs literally cites that file.
- **DATA 73-byte table**: `[params 32][name 32][short 8][flag 1]`;
  our 32+32+9 reading is compatible (byte 72 = 0 on all 320
  records). One provisional wrinkle: the same table as DATA chunks
  in DS2 RESFLOP.GFF (floppy line) — OpenDS documents only the GOG
  copy. **verify first** (needs a floppy-line install).
- **NAME records**: his new parser adopts OUR 25-byte stride
  critique (index@22, flag@24) — the critique loop closed. His new
  engine claims (records addressed as NAME+index*25; second/path
  string unread by the game) **verify first**.
- **No kind-2 support**: GplStringCodec.cs at HEAD rejects subtype
  0x02 outright; the Cyrillic pipeline is transliteration + FONT
  override + fixed-length kind-5 edits with a shortening mode
  (in-place trim + GPL jump opcode 0x12 + 0x31 filler). Division of
  labor consistent: DarkSunTools authors in the original dialect;
  Recompiled renders the fork. **known already** for #54 context.
- **Releases**: 13 tags Nov 1..Dec 14 (v1.10.0 → v1.16.5); Al-Quadim
  announced only (zero files/branches at HEAD). DSUN.EXE printable
  string census (2,552 strings, 290 pointer-referenced) — OpenDS has
  none, **verify-first candidate** for a future lane.

### CalvinRodo/yuan-ti

- **Repo frozen**: pushed_at 2026-11-07; main f61c5bd; all 69
  branches pre-freeze; zero releases after v0.1.65. The delta since
  our Nov passes is tracker-only. **update docs** (soften the §4
  active flag to dormant-since-Nov-7; #13 thread status note).
- **Preserver Engine's yuan-ti#164** (Nov 20, 0 comments): SCMD 0x20
  = sprite swap (see the conflict above) + shop money measurements
  ("no known DS1 item reaches the wrap"). The SCMD half conflicts
  with Zenlor; the shop half is **known already** (object-formats
  §4.1). Calvin never replied; **intentional divergence** items
  (#163 chargen level-2 start, #165 UI localization, #166 save
  object names, #146 defiler class) — no doc action beyond optional
  #163 notes.
- **New actors**: `preserverengine` (see Preserver section);
  `artnavsegda` = TimQuester on #13 Dec 10 = the darksunrus author
  (wave 3, below).

### Preserver Engine

- **Adoption accuracy verified**: all three #33 claims are
  represented accurately with credit — save map (file-formats §3.2
  credits Preserver at :703; we independently read both tables back
  and filled in chunks 24/26/27/28 sizes 252/1,700/850/4),
  clock third condition (exploration-flow.md §8 credit, guard at
  0x25D56), shop arithmetic (object-formats §4.1, all file ranges
  match). Still Preserver-word-only: the runtime measurements
  (11/700 ticks, arrow sale numbers, chunks 1-22 live byte-match) —
  all correctly attributed. **known already / no delta**.
- **No public repo** (verified Dec 19): preserverengine has 0 public
  repos; entire public history = the #33/#164 issue opens + Dec 18
  collaborator adds on BOTH daaki85 repos (new since Dec 11 — a
  watch item: their first code appearances may land upstream).
  ElWardoLoco: 0 repos, 0 events; the OE-notes association stays
  uncorroborated. **no delta** + watch.
- **Naming caveat for the report**: known-bugs.md:640 "Preserver's
  Dispel Magic" is the DS1 class spell, not the project.
- **upstream-projects.md has zero Preserver mention**: candidate
  short row (private status, two published issues). **update docs**
  candidate.

### dsoageofheroes (7 repos)

**No delta.** All 7 clones already at their origin tips (libgff
`839b11d` 2025-05-04 is the latest upstream commit; soloscuro
`e9dfdb7` 2025-04-02; the-dark-lens `8e66f31` 2024-03-08); the org
has exactly the 7 known repos; CREDITS rows citing libgff paths
remain valid at tip. One prose note: upstream-projects §1's "the
most active and serious public RE effort" is outdated (dormant since
May 2025; the live lanes are Zenlor/daaki85/Arkana). **update docs**
(one line).

### JohnGlassmyer/dsun_music

**No delta.** Frozen at 79b6927 (2021-12-09); newest push anywhere
in the account is 2023-05-21; all CREDITS rows cite the frozen tree.
Optional one-liner: "last upstream push 2021-12" in the §2 profile.

### greg-kennedy/DarkSunOnline

**No delta on repo/symbols.** Tip 675aa86 (2025-05-27); symbols.txt
re-counted exactly (5,777 records: 3,530 functions, 3,527 distinct
names, 2,247 labels — matches dso-symbols.md). One **verify first**:
our §3 "actively maintained as of February 2026" is publicly
unverifiable (no push after 2025-05-27, no wiki edit after
2025-03-22) — confirm by correspondence or correct to "last push
2025-05". Greg's 2026 activity is upstream ScummVM MADE/KYRA work
(PR #8008 merged Nov 20) — context only if we ever pitch an engine.

### ScummVM + new projects

- **ScummVM**: 152 engines, no Dark Sun engine, no Dark Sun commits,
  zero news mentions (2026.4.0 "Never-slop" added Dungeon Master and
  Harvester as the nearest RPG precedents); a forums wishlist thread
  is the only demand signal. §9's "No support, no pending engine"
  stands. One refuted secondary claim logged so it never enters our
  docs: a web-search summary asserting Dark Sun "was added to
  ScummVM support in 2023" is contradicted by all primary evidence.
  **no delta**.
- **NEW: artnavsegda/darksunrus** (created 2026-11-28, MIT, C#):
  public yuan-ti derivative with the Godot 4 engine, the Russian AI
  translation pipeline, a Region Node Map viewer (static MAS-script
  analysis → party TELEPORT graph — RE value if mined), and
  docs/ds2-analysis.md. Corroborates the wave-2 artnavsegda lead.
  **update docs** (new §4 row; the region-connectivity analysis is
  verify-first if mined).
- **NEW: TarrasqueOfTyR/dark-sun-online-port** (created 2026-11-15,
  v0.6.4 same day): HLE Windows/SDL2 port of the DSO Crimson Sands
  v2.8 client (mdark.exe hashes published; hooks on
  clib/Win16/DOS/VGA boundaries; experimental offline single-player).
  NO source published (binaries + restrictive license; port
  decompilation prohibited) → facts-only citation at most.
  **update docs** (short row near §3; nothing portable).
- **WATCH**: Rex St. John ("Reverse Engineering Spelljammer at
  Claude for Games", 2026-10-12) — AI-assisted SSI RE workflow
  (Ghidra/DOSBox Staging/overlay merge), names Shattered Lands as
  his NEXT target; no Dark Sun repo exists yet (checked rexsaurus).
  Speculation-flagged: not started as of today.
- **Dead ends logged**: tinygiant98/darksun-sot + darksun-server
  (NWN persistent-world, not RE), cory-johannsen/darksun-pf2e
  (tabletop compendium), DarkSunB0t/finance/personal accounts
  (noise), VirInvictus/project-void (our own org's original-CRPG
  project, not upstream).

## Conflicts and resolutions

1. **DS1-RLE row order** — Zenlor (top-down, live-capture) vs our
   docs and libgff port (bottom-up) vs Arkana decoder (top-down, no
   flip). RESOLVED by the runtime gate: a marker packed at the
   source's top-left rendered at the panel's bottom-left under the
   old bottom-up numbering and renders upright after the per-class
   fix; shipped in image-extract 0.5.2 with world classes unchanged
   (their order is prior-QC-confirmed, not re-proven this session —
   recorded as a known scope limit in the patchnotes).
2. **SCMD 0x20** — Zenlor "sound-slot trigger" vs Preserver "sprite
   swap"; both cite plausible addresses (DS:0x6690 vs DS:0x6694).
   UNRESOLVED — needs our own byte pass before any flags row is
   written. Neither source is doubted lightly: they may describe
   DIFFERENT handlers both reachable from the flag (sprite swap +
   sound both), which only our own trace can settle.
3. **Kind-2 decoder behavior** — Arkana's ORIGINAL_BUGS entry
   (shift, unterminating) vs our docs/decoders (rotate-left-2,
   0xC0-terminating). RESOLVED against the binary by the claim
   verification pass: the engine computes `(x << 2) & 0xFF` (the
   `and bl,3` before `shr bl,6` zeroes the carry-or), stored 0xC0
   decodes to 0x00, and no input byte decodes to 0x03 — Arkana's
   entry is byte-correct, and the FIRST mining agents' rotate
   reading (which this report originally repeated) was wrong. The
   open item moves to our side: gpl-vm.md:325 and the gpl-disasm/
   gpl-asm kind-2 decode encode a rotate that differs from the
   engine for 192/256 stored values. No shipped data uses kind 2,
   so there is no shipped-data impact, but the doc and decoders
   should be corrected to the engine's actual semantics. One
   residual unknown: the helper's CALLER was not located (no call
   reference found; MZ relocation count 0), so whether the original
   engine terminates kind-2 strings at all — and Arkana's "runs to
   299 characters" — rests on the cap in the compare loop, not on a
   traced call path.
4. **Cure Critical Wounds** — our spell-effects.md:144 "data-vs-text
   gap confirmed 2026-11-17" vs OE's exact-byte counter-trace
   (3d8+3). The claim-verification pass independently checked the
   static bytes (key 127 → push 80003h, dice 3d8, add ax,3) and they
   agree with OE: our doc's "gap" framing is wrong and the handler
   was traceable all along. Remaining: fold the correction into
   spell-effects.md + known-bugs §3.7 row 8 (doc-only; the byte work
   is done).
5. **fix.ds1.tracking encoding** — OE's static read says the three
   class-slot detours (@0x60C/0x622/0x638) encode a malformed bitsnoop
   expression whose second operand swallows the closing bracket and
   the `field < 17` comparison. CONFIRMED in our own tree: the fix
   source (ds1-patch/fixes/004-tracking-chain.py:34-51) matches OE's
   description byte for byte, and our own gpl-disasm reproduces the
   misparse on the patched bytes (`load accum [(bitsnoop(field > 12,
   <...and... field < 17)]`). Two corrections to OE's wording: the
   bitsnoop opcode is 0x20 (their note's `8c 20` phrasing conflated
   the encoding), and the misparse keeps the instruction stream
   aligned, so the script does not derail — the intended expression
   simply did not encode. Status at HEAD: `enabled = false` (and
   marked BETA: UNTESTED), but our QA session enabled all ten beta
   fixes (docs/qa/QA_REPORT.md:100), so the QA ran with the
   malformed repair active. Belongs in the #18 lane: re-author the
   expression without bitsnoop before 0.2.0 final.

## Coverage limits

- Recompiled's 680-commit window and Obsidian's 3,286-commit window
  are arc-clustered, not line-audited; deep per-commit coverage was
  out of budget and both repos remain active.
- Zenlor's sr.ht canonical: tip identity verified; branch-by-branch
  tree diffs not possible without auth. His private "oracle" rebuild
  means code.bin-offset claims stay provenance-limited until we
  re-derive them from DSUN.EXE file offsets.
- Arkana's development history is private (squash commits); their
  YouTube videos were not consulted.
- yuan-ti private-fork activity unknowable; Preserver's repo (if any)
  is private; the Dec 18 collaborator adds mean first code may
  appear in the daaki85 repos.
- The two NEW projects (darksunrus, dark-sun-online-port) got
  first-pass rows only; darksunrus's region-node analysis deserves
  its own mining pass if we act on it.
- The OE/Arkana per-bug ledgers (GAME-BUGS ~90 rows, ORIGINAL_BUGS
  71+47 entries) were listed, not cross-checked row-by-row against
  known-bugs §3.7 — that cross-check is the follow-up sweep this
  report deliberately scopes out.

## Disposition summary

| Disposition | Count (approx) | Lane |
|---|---|---|
| update docs | ~25 clusters | upstream index refresh; reference-doc waves (object-formats, gpl-opcodes, presentation-formats, file-formats, engine-quirks, gpl-vm, audio-routing, dsun-exe-re §3.3) |
| verify first | ~15 | SCMD 0x20 conflict, Cure Critical re-trace, fix.ds1.tracking encoding, Alhena scope, site H, site G faults, darkfix QA packet corrections, saving-throw decode, spell dispatch, sprite draw records, TOC +12, 0x5D params, codec-tag +5, DATA-in-RESFLOP, DarkSunOnline "Feb 2026" |
| known already / corroboration | ~12 | OJFF/RDFF, BMA/ACF, WOTR sprite decode, evaluation order, 0x25 clone, Preserver adoptions, sling+1, dice-log, ScummVM status |
| intentional divergence | ~5 | yuan-ti #163/#165/#166/#146, OE port-only work |
| no delta | 6 lanes | dsoageofheroes, dsun_music, DSO repo, licensing, Calvin's tracker, ScummVM |

## Filed issues and comments

All filed 2026-12-19 after the claim-verification pass; the issue and
comment texts carry the corrected wording, and the three refuted or
reversed claims in the first mining reports (kind-2 rotate reading,
dead-table "all-zero block" framing, dsun-exe-re §3.3 mischaracterization)
never reached the public tracker.

- **#58** "Update the upstream project index for the 2026-12-19
  mining audit" (documentation) — the profile refreshes, the two new
  project rows, the Preserver short row, and the watch items.
- **#59** "Fold the 2026-12-19 mining findings into the reference
  docs (incl. the kind-2 semantics correction)" (documentation) —
  the per-doc update waves, including the newly-corrected gpl-vm/
  decoder kind-2 item (our rotate reading vs the engine's shift) and
  the dsun-exe-re §3.3 positive-rule addition.
- **#60** "darkfix QA-packet corrections from the Obsidian community
  review (tracking encoding confirmed malformed)" (bug,
  priority: high) — the tracking-fix confirmation (reproduced with
  our own disassembler; enabled=false at HEAD but active during the
  QA session), the Alhena scope note, the site-H mis-attribution
  (corroborated by our own world dump), and the two site-G faults.
- **#53 comment**: evidence consolidation (the two independent
  confirmations, provenance caveats, unchanged runtime acceptance).
- **#54 comment**: the research half (pinned commit, the shift-not-
  rotate semantics, the broken-latent-form judgment, our own
  doc/decoder correction step, the remaining compatibility decision).

The kind-2 correction also fired one tooling idea during verification:
`gpl-disasm` has no raw-chunk stdin mode, so verifying a darkfix
repair required a hand-built one-chunk GFF container in memory. Filed
separately as a low-priority enhancement.
