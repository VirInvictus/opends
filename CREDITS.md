# CREDITS

OpenDS stands on the shoulders of several public reverse-engineering
projects. This file maps each OpenDS feature to the specific
upstream file or function that informed it.

[`docs/reference/upstream-projects.md`](docs/reference/upstream-projects.md) carries
the broader project context. [`README.md`](README.md) §Credits
keeps the top-level acknowledgements short. This file is the
canonical, per-feature attribution manifest. We follow the
convention of also citing each port in the source file's
comments next to the relevant code.

## GFF container format

| Feature | Upstream | License |
|---------|----------|---------|
| File header (7-field, 28-byte struct: identity / version / data_location / toc_location / toc_length / file_flags / data0) | `dsoageofheroes/libgff` `include/gff/common.h` `gff_file_header_s` | MIT |
| TOC layout (toc_header → num_types → per-type chunk_list_header → indexed entries or segmented metadata) | `dsoageofheroes/libgff` `include/gff/common.h` + `src/gff.c` `gff_read_headers` | MIT |
| Segmented-flag mask (`0x80000000`) on `chunk_count` (not `chunk_type`) | `dsoageofheroes/libgff` `include/gff/common.h` `GFFSEGFLAGMASK` / `GFFMAXCHUNKMASK` + `src/gff.c` line 293 | MIT |
| Segmented chunk resolution (GFFI primary table at TOC level, secondary table at GFFI chunk's data offset, resource ids reconstructed from segment runs); ported again for the darkfix applier in `darkfix/patcher.py` | `dsoageofheroes/libgff` `src/gff.c` `gff_find_chunk_header` + `JohnGlassmyer/dsun_music` `common/src/main/java/net/johnglassmyer/dsun/common/gff/GffFile.java` `createTables` + `SecondaryGffiTable.java` | MIT (both) |
| Writer policy (in-place if `new_size <= old_size`, append at end-of-file otherwise; update `(location, length)` in the TOC for indexed chunks or in the secondary table for segmented chunks); ported again for the darkfix applier in `darkfix/patcher.py` | `JohnGlassmyer/dsun_music` `common/src/main/java/net/johnglassmyer/dsun/common/gff/GffFile.java` `replaceResource` | MIT |
| Chunk-type FOURCC catalogue (~70 entries: GFFI, FORM, GFRE, GTOC, PAL, BMP, BMAP, PORT, WALL, ICON, TILE, RMAP, GMAP, ETAB, RDFF, etc.) | `dsoageofheroes/libgff` `include/gff/gfftypes.h` | MIT |

**OpenDS code that consumes the above:**
- `tools/gff-edit/src/lib.rs`: `FileHeader`, `parse_toc`, `resolve_segmented_type`, `Gff::replace_chunk`
- `tools/gff-edit/src/bin/gff-cat.rs`: `KIND_CATALOGUE`
- `docs/reference/file-formats.md` §1 and §1's "Segmented chunk resolution"

## GPL bytecode

| Feature | Upstream | License |
|---------|----------|---------|
| Opcode catalogue (129 entries 0x00–0x80 with mnemonic names) | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_commands` table (lines 1554–1684) | MIT |
| GPL_* constants (operator offsets, parens, variable types, IMMED_* markers, `EXTENDED_VAR`, `OPERATOR_OFFSET`, `OPERATOR_LAST`) | `dsoageofheroes/libgff` `include/gpl/var.h` | MIT |
| "Safe in RETVAL context" opcode annotations | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_retval` switch (lines 1791–1826) | MIT |
| Variable-length expression decoder (`gpl_read_number`, lines 369-635): 14-bit immediate, IMMED_BYTE / BIGNUM / NAME / STRING, variable references with `EXTENDED_VAR`, operator loop, parens. Deferred-but-detected: `GPL_RETVAL`, `GPL_COMPLEX_*`, `0xb3`. | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_read_number` | MIT |
| Variable-reference helper (`gpl_read_simple_num_var`, lines 134-233): 1 or 2 byte vid, per-type dispatch (GFLAG/LFLAG/GNUM/LNUM/GBIGNUM/LBIGNUM/GSTRING/LSTRING/GNAME). | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_read_simple_num_var` | MIT |
| Per-opcode parameter-count table (`PARAM_COUNTS`): 129 entries 0x00..0x80, derived from each handler body's `gpl_get_parameters(gpl, N)` / `gpl_read_number(gpl)` calls. Wrappers (`gpl_template`, `gpl_type_op_equal`) expanded inline. | `dsoageofheroes/libgff` `src/gpl/parse.c` per-handler bodies (lines 660-1552) | MIT |
| `0x5F music` parameter count (1 expression): libgff treats as `gpl_unknown`; soloscuro-archive reads 1 `read_number`. | `dsoageofheroes/soloscuro-archive` `src/gpl/gpl-lua.c` `gpl_lua_music` | MIT |
| Structural handler ports (gpl-disasm v0.2.0): `gpl_load_variable` (0x16, simple-variable path), `gpl_menu` (0x48, three-expression entries terminated by 0x4A), `gpl_search` (0x33, do-while loop with SEARCH_QUAL 0x53 marker), `gpl_log` (0x2C, packed string only). | `dsoageofheroes/libgff` `src/gpl/parse.c` lines 1339, 1052, 901, 812 | MIT |
| `gpl_access_complex` (gpl-disasm v0.2.1): word obj_name + byte depth + depth bytes of element data. Decodes record-field access for the `GPL_COMPLEX_*` (`0xB0..=0xBF`) range, the `0xb3` special case, `gpl_setrecord` (0x40), and the complex-write path of `gpl_load_variable` (0x16). `obj_name >= 0x8000` keyword set (POV, ACTIVE, PASSIVE, OTHER, OTHER1, THING) preserved. | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_access_complex` lines 235-288 | MIT |
| `gpl_retval` safe-subset dispatch (gpl-disasm v0.2.1): the 21 opcodes libgff permits inside a `GPL_RETVAL` nested call. Recursive port reuses `read_instruction_params_with_depth` and the same `PARAM_COUNTS` table; bounded by `MAX_RETVAL_DEPTH = 4`. | `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_retval` lines 1791-1826 | MIT |
| 7-bit packed inline-string decoder (sub-type markers `0x01` INTRODUCE / `0x02` UNCOMPRESSED / `0x05` COMPRESSED; 7-bit packed stream terminated by `0x03`; non-printable bytes replaced with space) | `dsoageofheroes/soloscuro-archive` `src/gpl/gpl-string.c` `sol_gpl_read_text` + `read_compressed` | MIT |
| Kind-2 (uncompressed) string semantics correction (gpl-disasm 0.10.0, 2026-12-19): the engine's reader computes `(stored << 2) & 0xFF` -- a shift dropping the carried bits -- and compares the DECODED byte to 0x03, which no stored byte can reach, so the original form cannot terminate (the 2026-09-19 rotate/0xC0 reading in gpl-vm.md and our decoders was wrong). Report credit TimQuester (opends #13, Dec 10); the fork implementation is Dark Sun Recompiled's (commit `2a92a11`, PR #60, `tools/build_image.py` GPL_KIND2: NOPs the `shl dl,2` for plain 8-bit with a real 0x03 terminator); Arkana-Mechanika-Studios' ORIGINAL_BUGS ReadBytes entry is byte-correct on the shift; the final byte reads are ours | [daaki85/darksun-recompiled](https://github.com/daaki85/darksun-recompiled) `tools/build_image.py` `script_text_8bit` + [Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced](https://github.com/Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced) `docs/ORIGINAL_BUGS.md` ReadBytes entry | Recompiled: MIT (their patch, not ported -- our decode mirrors the engine bytes we verified ourselves); Arkana: GPL-3.0 (facts relayed with attribution); recorded in [`docs/reference/gpl-vm.md`](docs/reference/gpl-vm.md) 0x2C row, opends #54/#59 |
| Zenlor relay (gpl-opcodes.md, 2026-12-19): the 0x40 setrecord complex chain is `{u16 object, u8 depth, depth x field-id bytes}` with no type byte at any depth (the prior type-byte reading mis-wrote 66 shipped blocks; corrected counts 36 depth-1 / 7 depth-2), and `gpl go` (0x3A) param1 is a destination OBJECT id, not packed coords (all 21 shipped sites; 0x3C goxy is the tile form) | Zenlor's darksun (canonical `git.sr.ht/~zenlor/opends`, mirror [moolite/darksun](https://github.com/moolite/darksun)) commit `931fe4e` "gpl: setrecord fields are all FIELD IDs" | Facts relayed with attribution (no license declared in-repo; research-only per our reference-checkout policy); folded into [`docs/reference/gpl-opcodes.md`](docs/reference/gpl-opcodes.md), verified against our corpus in the mining audit |
| Dark Sun Recompiled relay (presentation-formats.md, 2026-12-19): the bitmap frame codec tag sits at +5 behind an unnamed byte at +4 (engine-side corroboration of our container layout from their `runtime/ravager_blit.c` WOTR decode), plus the widescreen/day-night research docs relay (DS2 redraw entry points, the SL 520-entry combatant table, midnight-lighting DAC tables -- profiled in the mining report) | [daaki85/darksun-recompiled](https://github.com/daaki85/darksun-recompiled) `runtime/ravager_blit.c` (commits `aef86bd`/`e648e9f`) + `docs/research/RAVAGER-WIDE-REDRAW.md` (`83d6455`) / `SL-WIDE-REDRAW-WRITES.md` (`0783f0d`) | MIT (facts cited; [`docs/reference/presentation-formats.md`](docs/reference/presentation-formats.md) §1, verify-first marks where we did not re-trace) |
| Branch-opcode semantics for the CFG (gpl-disasm v0.3.0): the first param of every branch opcode (`gpl jump` 0x12, `gpl local sub` 0x13, `gpl global sub` 0x14 first param, `gpl if` 0x3E, `gpl else` 0x3F, `gpl while` 0x63, `gpl wend` 0x64) and the **second** param of `gpl ifcompare` 0x27 is the absolute byte offset of the target instruction within the same GPL chunk. Verified via soloscuro-archive's `print_label` / `lua_goto` (label = `data_ptr - chunk_start_ptr`), libgff's `gpl_call_global` printf labeling `(ADDR, FILE)`, and a hand-trace of DS1 GPLDATA chunks 3 + 9 + 199 (11 / 11 jumps land on instruction boundaries, plus the corpus-wide soundness test). | `dsoageofheroes/soloscuro-archive` `src/gpl/gpl-lua.c` (lines 218 `lua_goto`, 265 `print_label`, 1111 `gpl_lua_if`, 1119 `gpl_lua_else`, 1524 `gpl_lua_jump`, 1528 `gpl_lua_local_sub`, 1534 `gpl_lua_global_sub`); `dsoageofheroes/libgff` `src/gpl/parse.c` `gpl_jump` 1305, `gpl_call_local` 1312, `gpl_call_global` 1319, `gpl_if` 670, `gpl_else` 682, `gpl_while` 1417, `gpl_wend` 1425, `gpl_ifcompare` 784 | MIT |

**OpenDS code that consumes the above:**
- `tools/gpl-disasm/src/lib.rs`: `OPCODES`, `build_cfg`,
  `classify_branch`, `successors_for`, `write_dot`
- `docs/reference/gpl-opcodes.md`
- `docs/reference/gpl-bytecode.md` §5a (branch-opcode semantics)
- `tools/gpl-disasm/src/lib.rs`: `read_text` (the packed-string
  decoder; dialog-extract v0.2.0+ consumes it via
  `gpl-disasm --json` rather than porting its own copy)
- `tools/gpl-asm/src/lib.rs`: encoder-side constants (14-bit
  immediate under `cop < 0x80`, BIGNUM `cval = (hi << 16) | lo`)
  mirroring the libgff decoder semantics cited above
- `tools/opcode-fuzz`: opcode universe and generator shape from
  the same 129-entry catalogue

## Character data (CHARSAVE.GFF)

| Feature | Upstream | License |
|---------|----------|---------|
| `gff_rdff_header_t` (10-byte header: load_action, blocknum, type, index, from, len) | `dsoageofheroes/libgff` `include/gff/rdff.h` | MIT |
| `gff_char_entry_t` (RDFF header + opaque `data[]`) | `dsoageofheroes/libgff` `include/gff/char.h` | MIT |
| `gff_psin_t` (`uint8_t types[7]`, psionic discipline byte codes) | `dsoageofheroes/libgff` `include/gff/psionic.h` | MIT |
| `gff_psionic_list_t` / `gff_psst_t` (`uint8_t psionics[34]`, psionic mastery array) | `dsoageofheroes/libgff` `include/gff/psionic.h` | MIT |
| `ds_character_t` (72-byte computed; DS1 on-disk is 71 bytes per actual save files): current_xp / high_xp / base_hp / high_hp / base_psp / id / legal_class / race / gender / alignment / stats (str/dex/con/intel/wis/cha) / real_class[3] / level[3] / base_ac / base_move / magic_resistance / num_blows / num_attacks[3] / num_dice[3] / num_sides[3] / num_bonuses[3] / saving_throw[5] / allegiance / size / spell_group / high_level[3] / sound_fx / attack_sound / psi_group / palette | `dsoageofheroes/libgff` `include/gff/object.h` `ds_character_s` | MIT |
| `ds1_combat_t` (58 bytes): hp / psp / char_index / id / ready_item_index / weapon_index / pack_index / data_block[8] / special_attack / special_defense / icon / ac / move / status / allegiance / data / thac0 / priority / flags / stats / name[18] | `dsoageofheroes/libgff` `include/gff/object.h` `_ds_combat_t` | MIT |
| `ds1_item_t` (~23 bytes computed; DS1 on-disk is 21): id / quantity / next / value / pack_index / item_index / icon / charges / special / slot / name_idx / bonus / priority / data0 | `dsoageofheroes/libgff` `include/gff/item.h` `ds1_item_s` | MIT (annotated "Not confirmed at all" by upstream) |
| Positional sub-block reader for CHAR bodies (combat → character → item × N, terminated by RDFF_END): the engine reads sub-blocks by position, not by `rdff.type`. The first sub-block's `blocknum` gives the total count. | `dsoageofheroes/libsoloscuro` `src/entity.c` `sol_entity_load_from_gff` | MIT |
| PSP cost table (3-byte stride, `mdark.bin` 0x10AA59): located via the upstream symbol label, consumed as data facts in `docs/reference/object-formats.md` §"PSP costs" | `greg-kennedy/DarkSunOnline` `tools/symbols.txt` line 2223 `psionicDefs` | AGPL-3.0 (symbol-name fact citation; no source ported) |
| `gff_race_e` (MONSTER / HUMAN / DWARF / ELF / HALFELF / HALFGIANT / HALFLING / MUL / THRIKREEN) | `dsoageofheroes/libgff` `include/gff/object.h` `enum gff_race_e` | MIT |
| Item slot enum (ARM / AMMO / MISSILE / HAND0 / FINGER0 / WAIST / LEGS / HEAD / NECK / CHEST / HAND1 / FINGER1 / CLOAK / FOOT) | `dsoageofheroes/libgff` `include/gff/item.h` slot enum | MIT |

**OpenDS code that consumes the above:**
- `tools/save-inspect/save-inspect.py`: `decode_rdff_header`, PSIN / PSST branches in `decode_chunk`

## Bitmap and palette (image-extract)

| Feature | Upstream | License |
|---------|----------|---------|
| Palette parser (`PAL ` / `CPAL` chunk = 768 bytes = 256 × RGB 6-bit; scaled to 8-bit by `intensity_multiplier = 4`) | `dsoageofheroes/libgff` `src/gpl/image.c` `gff_palettes_read_type` | MIT |
| Bitmap chunk header (6-byte preamble + `u16 frame_count` at +4 + `u32` per-frame offset table at +6; each frame at its offset is `u16 width + u16 height + 1 unknown byte + 4-byte frame_type tag`) | `dsoageofheroes/libgff` `src/gpl/image.c` `gff_get_frame_rgba_palette_img` + `gff_frame_info` | MIT |
| DS1 RLE pixel decoder (per-row spans: `byte row_num` (0xFF terminates) + sub-spans of `startx / flags / unknown / compressed_length / RLE codes`; even RLE codes are direct palette indices, odd codes are repeat-single; image is stored bottom-up so rows go at `height - row_num - 1`) | `dsoageofheroes/libgff` `src/gpl/image.c` `create_ds1_rgba` | MIT |
| PLNR bit-packed dictionary decoder (`bits_per_symbol` byte + `(1 << bits) byte dictionary` + bit-packed symbol stream via `plnr_get_next` / `plnr_get_bits`), a state machine | `dsoageofheroes/libgff` `src/gpl/image.c` `plnr_get_next` + `plnr_get_bits` + `plnr_get_mask` | MIT |
| PLNR bit-extraction order (big-endian chomp; replaced libgff's 4-bit-rotated extraction in image-extract v0.2.0) | `JohnGlassmyer/dsun_music` `common/src/main/java/net/johnglassmyer/dsun/common/gff/image/BitChomper.java` (BIG_ENDIAN path) + `ImageReading.java` `PlnrSymbolSource` | MIT |
| PLAN planar frame decoder (`readPlanarImageFrame`, RE'd by upstream at DSUN.EXE 0x1A1B0; planar row plan + per-plane bit chomping) | `JohnGlassmyer/dsun_music` `common/src/main/java/net/johnglassmyer/dsun/common/gff/image/ImageReading.java` lines 244-291 + `BitChomper.java` lines 41-78 | MIT |
| DS1 RLE span-header pixel count + transparency semantics (image-extract 0.5.2/0.5.3, 2026-12-19): the span header's third byte is the span's decoded pixel count (the engine's `sub_1FF2A` span loop, around exe 0x154F7, clips on it; a zero renders coloured noise) with the split rule "255 decoded pixels or 255 encoded bytes", and transparency is the ABSENCE of span coverage (index 0 inside a span is an ordinary solid colour) -- both proven by their zeroing/repack experiments on the title-screen stone panel | [Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced](https://github.com/Arkana-Mechanika-Studios/dark-sun-shattered-lands-enhanced) issue #2 sprite-comparison report (Dec 9) + `src/DarkSun.Content/Graphics/BitmapFrame.cs` | GPL-3.0 (facts relayed with attribution; our encoder fixes cite them and [`docs/reference/presentation-formats.md`](docs/reference/presentation-formats.md) §1; opends #51/#52) |
| DS1-RLE row order is per draw context (image-extract 0.5.2, 2026-12-19): UI bitmap draws (`BMP `/`PORT`/`ICON`) read `row_num` as a top-down screen offset -- their decoder maps the row byte straight to image y with no flip path -- while world tile/map draws keep the libgff bottom-up convention our region renders were QC'd against; settled by our DOSBox marker test (a marker packed top-left rendered bottom-left under the old numbering) | Zenlor's darksun wiki `formats/graphics.md` (rows top-down, pixel-exact vs a live screen, BMP 4002) + Arkana's decoder implementation (above) | Facts relayed with attribution (Zenlor: no license declared in-repo; Arkana: GPL-3.0); the decisive runtime proof and the per-class fix are ours (opends #51, [`docs/reference/presentation-formats.md`](docs/reference/presentation-formats.md) §1) |

**OpenDS code that consumes the above:**
- `tools/image-extract/src/lib.rs`: `Palette`, `Bitmap`,
  `decode_ds1_rle`, `decode_plnr`, `plnr_get_next`,
  `plnr_get_bits`, `BigEndianBitChomper`, `decode_plan`

## Region rendering (region-render)

| Feature | Upstream | License |
|---------|----------|---------|
| Region geometry (128x98 cells, 16px tiles) and the GMAP wall mask (bits 0-4 wall index) | `JohnGlassmyer/dsun_music` `region-tool/RegionTool.java` lines 167-172 | MIT |
| Wall id rule (`region * 100 + wall_idx - 1`) and wall placement (+8 - w/2, +16 - h) | `JohnGlassmyer/dsun_music` `region-tool/RegionTool.java` lines 275, 289-290 | MIT |
| ETAB entity records (8-byte layout incl. the mirrored bit 0x80 and negative-OJFF encoding) | `JohnGlassmyer/dsun_music` `region-tool/RegionTool.java` lines 300-317 | MIT |
| OJFF entity anchor (+0x2 / +0x4 / +0xC fields) | `JohnGlassmyer/dsun_music` `region-tool/RegionTool.java` lines 319-331 | MIT |
| Mirror compositing (west-wall mirror pass) | `JohnGlassmyer/dsun_music` `region-tool/RegionTool.java` line 346 | MIT |
| DS1 region-palette rule (dsun-exe-re.md §3.3 update, 2026-12-19): the region loader (`fn_31ADB`, file 0x26EDB) reads `PAL `/region from GPLDATA.GFF (ids 1..45) using the region number itself as the id -- no indirection table; the 46-byte table at file 0x4CA20 is unreferenced; corrections vs older capture mappings 0x1A -> PAL 26, 0x1C -> PAL 28, 0x2A -> PAL 42 | Zenlor's darksun commit `fcd457c` (byte decode, "the region number IS the PAL id") + Arkana's Dec 10 capture comment in [opends #49](https://github.com/VirInvictus/opends/issues/49#issuecomment-7575857670) (loader reconstruction `sub_31ADB`, capture-verified regions 2 and 0x2A) | Facts relayed with attribution (Zenlor: no license declared in-repo; Arkana: GPL-3.0); two independent confirmations folded into [`docs/reference/dsun-exe-re.md`](docs/reference/dsun-exe-re.md) §3.3; the loader and both its callers re-read by us 2026-12-27 and used by region-render 0.11.0 (`ds1_region_palette`) |
| `--overlay-triggers` / `--overlay-gmap`: the idea of a region debug layer, the scan of the `MAS ` script and the `GPL ` chunks it calls, and the tile/box trigger operand layouts (`tools/region-render/src/overlay.rs`, region-render 0.10.0) | `CalvinRodo/yuan-ti` `src/region_debug.py` | MIT |
| atlas 0.2.0: the idea of linking region maps by their scripted exits, as possible transitions. The exits come from our own [world graph](docs/catalogues/world-graph-ds1.md) code; no code was taken | `CalvinRodo/yuan-ti` `src/routes/maps.py`, `src/region_connections.py` (commit `fc321e5`) | MIT |
| atlas 0.3.0: the idea of one page that shows every region as a node with a small map, and its exits as arrows, with uncertain ones dashed. Layout and drawing are our own; no code was taken | `CalvinRodo/yuan-ti` `README.md` "Region Node Map", `src/region_connections.py` (commit `fc321e5`) | MIT |
| opcode-fuzz 0.4.0 `probe`: the idea of trying a few bytes or instructions in a scratch copy with one command; no code was taken | `moolite/darksun` `tools/gplh.md` (commit `a34f7fe`) | Idea only |

**OpenDS code that consumes the above:**
- `tools/region-render/src/lib.rs`: geometry constants, wall
  placement, ETAB decode, mirror compositing (per-line citations
  in code)

## XMI sequence format (file-formats.md 5, audio-extract)

| Feature | Upstream | License |
|---------|----------|---------|
| XMI container hierarchy (FORM XDIR { INFO } CAT XMID { FORM XMID { TIMB, RBRN, EVNT } }) and chunk walking | `JohnGlassmyer/dsun_music` `xmi-tool/src/main/java/net/johnglassmyer/dsun/xmi_tool/XmiTool.java` | MIT |
| XMIDI controller semantics (0x73 IndirectControl, 0x74 FOR, 0x75 NEXT, 0x77 Callback, 0x78 Sequence Branch Index) | `XmiTool.java` lines 106-127 (controller enum) | MIT |
| RBRN count is little-endian | `XmiTool.java` lines 230-231 ("RBRN Sequence Branch count") | MIT |
| XMI delta-time encoding (runs of < 0x80 bytes summed; note-on VLQ duration after velocity) | `dsoageofheroes/libgff` `ext/xmi2mid.c` `GetVLQ2` (line 599) + `ConvertFiletoList` (line 783) | MIT |
| xmi2mid skips every non-EVNT chunk (branch tables are invisible to a straight conversion) | `ext/xmi2mid.c` `ExtractTracksFromXmi` (line 950) | MIT |
| 120 Hz tick mapping in the OpenDS converter (SMF division 60 + tempo 500000) and the delta/note-duration decoding approach | `ext/xmi2mid.c` `GetVLQ2` / `ConvertFiletoList` (the classic public-domain xmi2mid lineage) | MIT |

**OpenDS work that extends the above (not ported, ours):**
- The RBRN (LE u16 id, LE u32 tick) entry decode and the DS1
  adaptive-music usage picture (controller 0x78 counts matching RBRN
  entries, Mel library as the follower), docs/reports/port-digs-2026-10-06.md 2
- `tools/xmi2mid/`: the branch-aware converter (sidecar JSON instead
  of flattening) and the XDIR FORM-size quirk (declared extent
  covers only INFO; CAT follows as a sibling)

## Community contributions (yuan-ti, Calvin Rodo, MIT)

Adoption status: the gate has run and the adoption has shipped.
The 2026-11-13 gate review
([`docs/reports/gate-review-yuan-ti-2026-11-13.md`](docs/reports/gate-review-yuan-ti-2026-11-13.md))
verified the byte fingerprints against the canonical GOG 1.10
install (23/23 clean), reviewed every site against our own
disassembly with zero disagreements, and reassembled all 250
corpus chunks through gpl-asm byte-identically. Seven
community-sourced fixes ship in darkfix-ds1: six yuan-ti repairs since
0.2.0-beta.1, and since 0.2.0-beta.3 the Legcrusher guards carrying
Calvin's replacement lines. (An eighth, the relayed Trustee rounds
guard, was withdrawn in 0.2.0-beta.8.) Every one is off pending runtime
QA (issue #18); the patchnotes entries (and therefore the release
tags) name yuan-ti / Calvin Rodo. The detour mechanism is
implemented, not just adopted: gpl-asm 0.10.0's `assemble_movable`
plus the applier's `repair_gff_bytes` REPAIRS path, per the
design record in [`docs/reference/detour-repairs.md`](docs/reference/detour-repairs.md).

| Feature | Upstream | License |
|---------|----------|---------|
| Detour repair mechanism: length-changing script repairs that move no address. Append `[EXIT_GPL sentinel][detour body][JUMP back]` after the script's end, overwrite the expect range with a JUMP to the detour (EXIT_GPL fill for any remainder), and rebase the big-endian label words listed in `Relocate` (labels counted from the detour's start, rebased to the detour's absolute address) | `CalvinRodo/yuan-ti` `engine/src/DarkSun.Game/Scripting/GplRepairs.cs` `GplRepair` record + `GplRepairs.Apply` + `GplAssembler.AssembleMovable` | MIT (design adopted and implemented, not C#-ported: the applier's `apply_gpl_repairs` REPAIRS path shipped in darkfix-ds1 0.2.0-beta.1 and gpl-asm 0.10.0's `assemble_movable` is the label-rebasing half; the source-authored detour fixes riding it are `legcrusher-gone` (0.2.0-beta.3) and our own `slave-follow` (0.2.0-beta.4, withdrawn 0.2.0-beta.8) / `alhena-campfire` (0.2.0-beta.4); design record [`docs/reference/detour-repairs.md`](docs/reference/detour-repairs.md) §3) |
| Repair authoring discipline: every repair carries expect-byte fingerprints and is skipped when the bytes differ (another release or a mod leaves the script alone); per-repair default on/off; same-length edits applied in place, detours only when the replacement is longer | `CalvinRodo/yuan-ti` `GplRepairs.cs` `Apply` guard rails | MIT |
| Repairs of our own triage findings, shipped as darkfix-ds1 0.2.0-beta.1's disabled fixes: the serf follow range (GPL 60 @0xCD8, immediate 14 -> 127 -> `fix.ds1.serf-follow`), the Mindhome XP award-once gate (GPL 204 @0x5C9, `gflag[695] == 0` around the +5000 -> `fix.ds1.mindhome-award`), the messenger trigger re-arms x3 (GPL 58 @0x1A/0x99/0xCC: register MAS 9's sight trigger on -1297 once `gflag[245]` flips, while `gflag[339] == 0` -> `fix.ds1.messenger-trigger`) | `CalvinRodo/yuan-ti` `GplRepairs.cs` (findings 3.2(1a)/(1c)/(4) are ours, [`docs/reports/ds1-sweep-triage-2026-10-07.md`](docs/reports/ds1-sweep-triage-2026-10-07.md); byte encodings are his) | MIT |
| Script-bug discoveries, 17 repairs in 4 families: the halfling greeting/insult race test (GPL 31 @0x3B/0x254: combat-record race byte 0 -> sheet `.71.20`), the ranger tracking chain (GPL 210 @0x5FD/0x60C/0x622/0x638/0x6CC: `.71.17` class read, level 13-16 range checks, roll direction), the sewer grate logic (GPL 137 @0x9E0/0xA14/0xA65/0xB5C: offer gate, hack opens, Strength roll, his/her line), the Legcrusher-gone dialog guards (GPL 136 @0x130, 139 @0x218, 141 @0x6B4/0x70B/0x766/0xF29: `RANGE(gname[5], name(-326)) < 999` gates with replacement lines) | `CalvinRodo/yuan-ti` `GplRepairs.cs` (catalog rows with evidence: [`docs/reference/known-bugs.md`](docs/reference/known-bugs.md) §3.6; shipped as `fix.ds1.halfling-race` / `fix.ds1.tracking` / `fix.ds1.grate-hack` in 0.2.0-beta.1 and `fix.ds1.legcrusher-gone` in 0.2.0-beta.3, the guards detour-authored with gpl-asm 0.10.0 and playing Calvin's replacement lines per the recorded 2026-11-13 dialog decision) | MIT |
| Knowledge mining, 2026-11-13 pass: the GPLX 1 field map (99 fields x 5 record groups, type bytes, record sizes 21/58/25/71/20) and the field meanings behind every repair path (race/sex/alignment at character +0x18..0x1A, class codes 35-37, most-HP field 43 reading 0 on items, class bits at character +0x12 with the 0x200 ranger bit), the difficulty-scaling trace (`((difficulty - 1) x 50 + 100) / 100` on non-party creatures at load), the 20 named REQUEST codes (`GplRequests.cs`; an earlier draft of this row said 117, which the current tree does not carry), the IT1R class-bit and starting-gear tables; the REQUEST catalogue shipped as `tools/gpl-disasm/syms/requests.toml` in gpl-disasm 0.9.0 (`Symbols::apply` decorates `gpl request` (0x22) with a JSON-only `request_name`) | `CalvinRodo/yuan-ti` `engine/src/DarkSun.Game/Scripting/GplFieldMap.cs` + `.github/instructions/dsun-exe-reference.md` + `GplRequests.cs` | MIT (facts cited: [`docs/reference/gplx-field-map.md`](docs/reference/gplx-field-map.md), [`docs/reports/community-crossread-2026-11-13.md`](docs/reports/community-crossread-2026-11-13.md)) |
| Engine-bug catalog relay (15 original-engine bugs with DSUN.EXE addresses: Mirror Image friendly-fire, double-charge armor, Share Strength's end, preserver Dispel, thri-kreen claws, Scare's impossible elf exception, the Trustee's GPL rounds, and more), the acid-check rules, and the dice-log test oracle | [daaki85/darksun-obsidian-edition](https://github.com/daaki85/darksun-obsidian-edition)'s findings, relayed through `CalvinRodo/yuan-ti` `.github/instructions/ref_notes_from_obsidian.md` | MIT (yuan-ti's writeup; the mod itself is GPL-3.0; the relay verified 2026-11-17 and recorded as [`docs/reference/engine-findings.md`](docs/reference/engine-findings.md) §3.7, with the Trustee stall shipped as `fix.ds1.trustee-rounds` in 0.2.0-beta.3 after our own trace confirmed it (withdrawn 0.2.0-beta.8, 2026-12-28: Arkana Mechanika's cross-check disproved the stall -- GPL 8's switch default covers the negative states -- and our re-verification agreed; known-bugs 3.6 row 8 corrected); the primary-source extensions were folded into the §3.7 rows 2026-11-23 from the cloned repo, each marked OE-sourced where we did not independently trace it) |
| Beta.4 packet review + cure corrections (2026-12-19 adoption): their static review caught the malformed fix.ds1.tracking encoding (a stray `8c 20` bitsnoop in front of the intended range-AND chain -- re-encoded in darkfix-ds1 0.2.0-beta.5 with their finding credited in the fix doc), raised the site-H mis-attribution and the site-G text faults (QA packet notes), and their cure note settled Cure Critical's handler at 3d8+3 (spell-effects.md + engine-findings 3.7 row 8 corrected; bytes re-verified by us) plus the Alhena/GF123 hostile-caravan scope (known-bugs 2) | [daaki85/darksun-obsidian-edition](https://github.com/daaki85/darksun-obsidian-edition) `reports/community/2026-11-24-opends-darkfix-beta-qa.md` + `reports/community/2026-11-24-opends-cure-and-alhena.md` (unposted community notes, relayed read-only in the 2026-12-19 mining audit) | GPL-3.0 (facts and review findings; our corrections cite them per the audit's attribution rules, [`docs/reports/upstream-mining-2026-12-19.md`](docs/reports/upstream-mining-2026-12-19.md)) |

**OpenDS code this now feeds:**
- `tools/gpl-disasm/syms/requests.toml` + `Symbols::apply`
  (gpl-disasm 0.9.0): the imported REQUEST catalogue decorating
  `gpl request` (0x22) with a JSON-only `request_name`
- `ds1-patch/fixes/` 003-009: the seven community-sourced fixes, off by
  default (010, the Trustee guard, is withdrawn)
- `tools/gpl-asm` 0.10.0 + the applier's REPAIRS path: the detour
  implementation; our own re-opened sweep-triage rows 1b/2
  authored through it in 0.2.0-beta.4 (`fix.ds1.slave-follow`,
  withdrawn 0.2.0-beta.8: its carrier block is dead code;
  `fix.ds1.alhena-campfire`; 1c downgraded, since the
  disassembly shows the GF[245] gate is the shipped messenger
  fix's block)
- `docs/reference/known-bugs.md` §3.6 (Calvin's findings) and
  `docs/reference/engine-findings.md` §3.7 (the verified Obsidian relay)
- `docs/reports/exchange-yuan-ti-2026-11-13.md`: the give-back briefs
  (DS2 decode, region change, symbols, runtime QA)

## Community adoption (DarkSunTools, TimQuester, Apache-2.0)

TimQuester added the Apache-2.0 license on 2026-11-14 (commit
`1a5fe61`, answering the 2026-11-13 ask in opends issue #14),
which graduated this section from facts-only to credited code
adoption through the standard gate. The earlier facts-only
constraint ("nothing may be ported until the repo carries an OSI
license") is resolved and no longer applies. The verified format
facts below were landed 2026-11-13 in one revertable commit
(message marked "DarkSunTools facts, revertable"); that commit
stays in history as the record of the facts-only era. The ports
have since shipped: the string-codec cross-check (gpl-disasm
0.9.0), the FONT codec and the GPL transliteration (font-extract
0.1.0), and the `GPLDocument` editing layer as gpl-text 0.1.0;
region-render 0.9.0's `--annotate` backlog unblock rode the same
adoption wave.

| What | Source | License |
|------|--------|---------|
| FONT chunk layout: 264-byte header with the glyph height at byte +2 (9 on the shipped DS1 font); 256 u16 LE glyph offsets at 264 (glyph data starts at 776); each glyph is a u16 LE width followed by width x height pixel bytes; the offset table is strictly increasing; the last glyph runs to chunk end | `TimQuester/DarkSunTools` `Common/Font/FontResourceCodec.cs` `Parse`/`Build` (round-trip tested upstream) | Apache-2.0; verified as fact against DS1 `RESOURCE.GFF` FONT 100 (8,299 bytes): all 256 glyphs satisfy every rule, checked 2026-11-13 |
| GPL 7-bit packed strings, fixed-length invariant: same character count => same encoded byte count (packed length = ((n+1)*7+7)/8), and no padding may follow the 0x03 terminator because the next instruction starts immediately after it | `TimQuester/DarkSunTools` `Common/Gpl/GplStringCodec.cs` (documented as a translation invariant) | Apache-2.0; the invariant framing for fixed-length translation editing is the borrowed insight |
| String codec cross-check implementation: `tools/gpl-disasm/src/darksun_tools_codec.rs` ports `GplStringCodec`'s decode/pack as an independent implementation, and `tools/gpl-disasm/tests/string_codec_crosscheck.rs` runs both decoders over every candidate packed string in both games (44,851 candidates agree as of gpl-disasm 0.9.0) | `TimQuester/DarkSunTools` `Common/Gpl/GplStringCodec.cs` | Apache-2.0; first ported code (2026-11-17, gpl-disasm 0.9.0) |
| FONT codec: `tools/font-extract/src/lib.rs` ports `FontResourceCodec`'s Parse/Build (validation and the opaque-header rule included), with the corpus round-trip test pinning both shipped FONT 100 chunks byte-identical | `TimQuester/DarkSunTools` `Common/Font/FontResourceCodec.cs` | Apache-2.0 (2026-11-17, font-extract 0.1.0) |
| GPL transliteration: `tools/font-extract/src/translit.rs` ports `GplTransliteration`'s display-to-game-charset encode/decode, and `tools/font-extract/data/cyrillic_rules.txt` redistributes the committed Cyrillic mapping (`FontTool/CyrillicOutput/cyrillic_rules.txt`) | `TimQuester/DarkSunTools` `Common/Gpl/GplTransliteration.cs` + `FontTool/CyrillicOutput/` | Apache-2.0 (2026-11-17, font-extract 0.1.0) |
| Uncompressed (0x02) string form corroboration: their codec's comment named the form. Its reading (each character rotated by two bits, terminator 0xC0) matched ours at first, and both were wrong: the engine shifts each stored byte left by two bits and drops what falls out (corrected 2026-12-19, `docs/reference/gpl-vm.md`). No shipped chunk carries one | `TimQuester/DarkSunTools` `Common/Gpl/GplStringCodec.cs` (comment) | Apache-2.0; credit for the pointer, the decode is ours |
| GPL string editing: `tools/gpl-text/src/lib.rs` ports the `GPLDocument` validate/apply layer (every string operand's packed span tracked as payload offset + length with a per-span self-check; a replacement validated to the fixed-length invariant, 7-bit only, no terminator; spliced in place; length changes refused, since that is a gpl-asm detour job) | `TimQuester/DarkSunTools` `DarkSunRE/Models/GPLDocument.cs` | Apache-2.0 (2026-11-17, gpl-text 0.1.0) |
| Shorter GPL strings: `replace_strings_shorter` in `tools/gpl-text/src/lib.rs` rebuilds the instruction in place, then writes a `gpl jump` over the freed bytes and `gpl exit gpl` as filler; ours refuses menus and strings it cannot shorten | `TimQuester/DarkSunTools` `DarkSunRE/Models/GPLDocument.cs` `ApplyStringChangesToBytes` | Apache-2.0 (2026-12-29, gpl-text 0.3.0) |
| JSON translation workflow (export, translate, import) in `tools/gpl-text/src/batch.rs`; the format and code are ours (gpl-text 0.2.0) | `TimQuester/DarkSunTools` | Apache-2.0 |
| The idea of translating object and spell names through a JSON table (`ObjectNameViewModel`, `DataRecordViewModel`), in `tools/gpl-text/src/names.rs`; the format and code are ours (gpl-text 0.4.0) | `TimQuester/DarkSunTools` | Apache-2.0 |

## Community findings (Preserver Engine)

| OpenDS feature | Source |
|---|---|
| DS1 SAVE table and corrections for the draw records, item pool, and indexed list | [Preserver Engine, issue #33](https://github.com/VirInvictus/opends/issues/33). Corroborated against the canonical DS1 executable and documented in [file formats §3](docs/reference/file-formats.md#3-save-files-ds1-specifics) and the save field catalogue. |
| Exploration clock's third guard and timing observations | [Preserver Engine, issue #33](https://github.com/VirInvictus/opends/issues/33). Static guard checked in OpenDS and documented alongside the credited runtime measurements in [exploration flow](docs/reference/exploration-flow.md#8-viewport-and-frame-loop). |
| DS1 shop offer, payout, and purchase arithmetic | [Preserver Engine, issue #33](https://github.com/VirInvictus/opends/issues/33). Static paths checked in OpenDS and documented with the reported arrow sale in [object formats §4.1](docs/reference/object-formats.md#41-ds1-item-instance-type-1-payload-21-bytes). |
| DS1 fixed limits (223 places) and original-engine slips (299 rows) | [Preserver Engine, issue #66](https://github.com/VirInvictus/opends/issues/66). Now also in [preserver-facts](https://github.com/preserverengine/preserver-facts) (CC0). Every limit checked against the canonical EXE; ten new slips re-read and documented in [engine findings §3.11](docs/reference/engine-findings.md), the rest recorded as their word in the [review](docs/reports/preserver-tables-2026-12-26.md). |
| Check of the [DS1 world graph](docs/catalogues/world-graph-ds1.md) against 90 region exits | [preserver-facts](https://github.com/preserverengine/preserver-facts) (CC0). The graph is built from our own disassembly. The idea of deriving it from the scripts is [darksunrus](docs/reports/darksunrus-mining-2026-12-19.md)'s. |
| Byte facts against the 19 Dec open questions: acid tick verdict, half-blow display gate, the Wake request dispatcher's arm-38/50 correction, the party skill pick mechanism, opcode 0x70 operand order, clock increment uniqueness and rates, script evaluator AND/OR semantics, divide-fault exit path; the follow-up (2026-12-21): the acid two-site split with the caller-rolls dice answer, the draw-y build site and ETAB-nudge timing, the §3.8 Arkana row verdict table with the row-4 coordinate fix and the printf-trio refutation, and the 52-row region-exit table; round 3 (2026-12-22): Acid Arrow's record has no count (correcting our mirror-image claim), the effect 0x2A route to descriptor 0x27 that closes the Scare ledger contradiction, the ETAB-z-vs-OJFF-z divergence metric (25 placements, reproduced exactly by our corpus pass), the conditional-exit boundary with our 210@0x0125 attribution corrected, the 38-row unconditional-exit table, and row 14 confirmed by code and play; and round 4 (2026-12-22): the exit-preamble's two guards with the five-value combat-word enumeration and the side tally our own sweep reproduced to the digit | [Preserver Engine, issue #66](https://github.com/VirInvictus/opends/issues/66). Every offset re-verified against our own GOG 1.10 binaries before folding; documented in [known bugs §3.10](docs/reference/known-bugs.md), the ledger cross-check resolutions, the elevator dig correction, the draw-y settlement in [region formats §3](docs/reference/region-formats.md), the combat-word enumeration in [combat flow](docs/reference/combat-flow.md), and the exploration flow clock notes. |

## Influences (read but not yet ported)

- **`dsoageofheroes/libsoloscuro`**: DS-specific rules engine
  (class.c, race.c, stats.c, dude.c, item.h, combat.h, powers.h,
  psionic.h). save-inspect already decoded the CHAR record body
  per game (v0.8.0 onward, writable since the same release); a
  rules-aware consumer of the structs themselves is still future
  work.
- **`greg-kennedy/DarkSunOnline`**: DSO server reimplementation
  + wiki. The DSO v1.0 client shipped with Watcom debug symbols
  including function and variable names; Greg's repo extracts
  them to `tools/symbols.txt` (3,530 functions + 2,247 globals).
  WotR shares this codebase, so those names are the single best
  public source for naming functions inside `DSUN.EXE`.
  AGPL-3.0; the names are facts we cite individually in
  [`docs/reference/dso-symbols.md`](docs/reference/dso-symbols.md), not source code
  we port. Future reference for `gpl-disasm` symbol curation
  (v0.4.0+) and any binary patching work.
- **Crimson Sands postmortem** (Gamasutra / Game Developer
  Magazine): the only first-person account that names "GPL"
  as the in-engine scripting language. Cited in
  [`docs/reference/gpl-bytecode.md`](docs/reference/gpl-bytecode.md) §2.
- **Beamdog forums Shattered Lands → Infinity Engine port**:
  community attempt to recreate DS1 inside BG2:EE. Useful as a
  reference for asset extraction patterns.
- **FearLess Cheat Engine tables** (DS1 + DS2) and the
  **DREAD +10 Trainer**: memory-layout references for any
  future binary patching work.

## Reference checkouts

For fast iteration during research, the following are cloned
locally and gitignored:

- `.dsun_music/`: shallow clone of
  [`JohnGlassmyer/dsun_music`](https://github.com/JohnGlassmyer/dsun_music)
  (MIT).
- `.dsoageofheroes/`: shallow clones of all 7 repos at
  [`github.com/dsoageofheroes`](https://github.com/dsoageofheroes):
  `libgff`, `libsoloscuro`, `soloscuro`, `soloscuro-archive`,
  `soloscuro-oldgo`, `soloscuro-orx`, `the-dark-lens` (mostly
  MIT).
- `.dso-online/`: shallow clone of
  [`greg-kennedy/DarkSunOnline`](https://github.com/greg-kennedy/DarkSunOnline)
  (AGPL-3.0). Research mirror; we do not port source code from
  it. We cite individual symbol names from its
  `tools/symbols.txt` in [`docs/reference/dso-symbols.md`](docs/reference/dso-symbols.md).

These are not redistributed by OpenDS; they are research
mirrors for the maintainer's machine.

## Licensing

OpenDS itself is MIT-licensed. The upstream ports listed in
this file come from MIT-licensed sources (`libgff`,
`soloscuro-archive`, `dsun_music`, yuan-ti) and one Apache-2.0
source (DarkSunTools). Re-implementation in idiomatic Rust /
Python with attribution is permitted by both licenses; we
preserve the copyright notice and license intent by:

1. Naming the upstream file and function in a comment next to
   each ported piece of code.
2. Maintaining this CREDITS.md as the canonical per-feature
   manifest.
3. Linking each upstream project in
   [`docs/reference/upstream-projects.md`](docs/reference/upstream-projects.md).

If you've worked on Dark Sun reverse-engineering and your work
is reflected in OpenDS without a credit here, open an issue.
We'd rather over-credit than under-credit.
