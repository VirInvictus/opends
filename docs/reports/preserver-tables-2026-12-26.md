# Preserver's DS1 tables, 2026-12-26 (issue #111)

Review of the two tables Preserver Engine attached to
[issue #66](https://github.com/VirInvictus/opends/issues/66) on
2026-12-24. Both describe `DSUN.EXE` from the GOG 1.10 release, the file
our manifest pins (SHA-256 `7bbd84f1...`). The tables stay on the issue;
this page records what we checked.

## Limits (223 rows)

**All 223 rows match our file**: the bytes at every listed offset are the
ones in the table, and they equal the stated value.

| Limit | Size | Places that rest on it |
|---|---:|---:|
| Things on the map (handles) | 320 | 56 |
| Map | 128 by 98 tiles | 55 |
| Figures (creatures and party) | 48 | 32 |
| Creature records | 42 | 13 |
| Map numbers | (several) | 11 |
| Objects of a region | 1,250 | 9 |
| Handles for lists | 200 | 9 |
| First spells of a preserver | (several) | 8 |
| Kept outside the view | 64 pixels | 8 |
| Pictures in use | 300 | 6 |
| Effects, areas | 192, 84 | 5 |
| Character sheets | 17 | 4 |
| Timed events | 100 and 50 | 4 |
| Script store | 10,000 bytes | 3 |

Raising a limit means changing every place that rests on it.

## Slips (299 rows)

| Kind | Rows |
|---|---:|
| Logic | 181 |
| A bound that is not held | 49 |
| A value used before it is set | 31 |
| A null, zero or failed read not tested | 31 |
| A loop that cannot end | 7 |

- **Script opcodes**: of the 14 named, 12 give the same handler address
  as our [dispatch table](../reference/dispatch-table-ds1.md). The other
  two (`0x33` at `0xA0C8`, `0x48` at `0xCB5B`) are routines those
  handlers call.
- **Already in [known-bugs](../reference/known-bugs.md)**: the three
  formatter rows (`0x22932`, §3.10 row 11), the party skill pick
  (`0x801BD`, §3.8 row 21), the order distance (`0x206BD`, §3.8 row 6),
  and the blocked-cell test (`0x1983B` and `0x7586A`, §3.8 row 17).
- **New, and re-read by us**: ten defects, in known-bugs §3.11 (five on
  December 26, five more, covering eight rows, on December 27).
- **Contradictions found**: none in the rows above.
- **The rest are Preserver's word** until someone reads them. By the
  table's own account many cannot show in the shipped game, because no
  script or data file reaches them.

## The public repository (2026-12-27)

Preserver now publishes the tables at
[preserver-facts](https://github.com/preserverengine/preserver-facts)
under CC0, with two more: the region exits and a routine table. The limits
are the ones reviewed above. Four slip rows are reworded (`0x2F5D3`,
`0x2F9F6`, `0x221EE`, `0x2FDCA`).

### Region exits (90 rows)

Our [world graph](../catalogues/world-graph-ds1.md) is built from our own
disassembly and gives the same 90 exits: every box, registration and
handler is equal, and 83 rows have the same destinations. The other seven:

- Three exits of region 3 can also turn the party back to `3:70,70`
  ("You are going nowhere!"). The tables leave that out.
- Four rows name variables. We followed the values: region 11 also leads
  to `45:120,7` (the well) and `10:38,3`, and region 30 to `29:50,93` and
  `31:25,8`.

We also compared darksunrus's hand-set list
([mining report §2](darksunrus-mining-2026-12-19.md)). Its six pairs that
do not follow the map are all in the graph. Of its four set directions, 40
to 41 (south) agrees. The boxes say otherwise for 38 to 40 (south, not
north), 40 to 38 (north, not south) and 41 to 40 (west, not north).

### Routines (2,291 rows)

All 935 overlay entries our `ovr-map` finds are in the table, with no
address that differs. Of the 142 DS1 names in `ovr-map/syms/ds1.toml`, 139
agree. The others:

| Address | Ours | Theirs | Verdict |
|---|---|---|---|
| `0x9998` | `gpl_opcode_dispatch` | `0x99C5` | The routine runs from `0x9998` to `0x99D4`. `0x99C5` is inside it, and is an old mistake of ours. |
| `0x29EA4` | `load_resource` | `gff_read` | Same routine, two names. |
| `0x68000` | `gpldisk_ictrl_check` (probable) | `obj_deserialize_from_gff` | Open. It is a loader of 0x397 bytes, so our name is doubtful. |
