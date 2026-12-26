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
- **New, and re-read by us**: five defects, in known-bugs §3.11.
- **Contradictions found**: none in the rows above.
- **The rest are Preserver's word** until someone reads them. By the
  table's own account many cannot show in the shipped game, because no
  script or data file reaches them.

Worth reading next, because a player could meet them: a trigger lost
without a word when all 200 are taken (`0xCC71`..`0xCEC0`), the item in
the hand left out of a script's party search (`0x1F785`), a script losing
an object when none is free (`0x80E4C`), the music staying quieter after
a fight (`0x3B11A`), and a per cent sign typed into a text field
(`0x318ED`).
