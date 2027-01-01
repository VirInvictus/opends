#!/usr/bin/env python3
"""ds1-party-edit: experiment with editing DS1 party members in DARKRUN.GFF.

Operates on BOTH DARKRUN.GFF and SAVE01.SAV (they're byte-identical
at save time per save-inspect v0.6.0; the engine reads SAVE01 on
load and writes DARKRUN during play). Edits go to both so changes
survive a reload.

Layout (RE'd 2026-05-18 by editing Brandon's actual played save):

  SAVE-5 chunk = array of DS1 combat sub-blocks (58 bytes each),
                 one per party PC, in display order. The name is
                 at offset 40..57 of each record (NULL-terminated,
                 padded). Stats[6] at offset 34..39 (STR DEX CON
                 INT WIS CHR), but the engine reads these for HP
                 / display only; combat damage is computed from
                 the SAVE-6 character sub-block.

  SAVE-6 chunk = array of DS1 character sub-blocks (71-72 bytes
                 each), same order as SAVE-5. THIS is where the
                 engine reads damage dice / damage bonus / level
                 / etc. Editing stats here AND in SAVE-5 keeps
                 the display consistent.

Editing notes:

  Stats above 25 break the engine's 2e bonus tables and produce
  +0 damage bonus. Setting STR 99 with a 1d1 cached weapon =
  1 damage per hit. For godmode try setting num_dice/num_sides/
  num_bonuses to large values instead (e.g. 5d20+50).

Usage examples:

  # List PCs in this save
  ds1-party-edit.py list

  # See one PC's full combat + character record
  ds1-party-edit.py show Gerakis

  # Edit stats (combat AND character, kept in sync)
  ds1-party-edit.py edit Gerakis --str 24 --dex 18 --con 22

  # Edit weapon damage (5d20+50 makes him hit like a truck)
  ds1-party-edit.py edit Gerakis --weapon-dice 5 --weapon-sides 20 --weapon-bonus 50

  # Edit current/max HP and PSP
  ds1-party-edit.py edit Gerakis --hp 999 --max-hp 999 --psp 200 --max-psp 200

  # Edit XP (instant level-up effect on next reload)
  ds1-party-edit.py edit Gerakis --xp 50000

  # Restore from backup
  ds1-party-edit.py restore

--darkrun is required; --save01 defaults to SAVE01.SAV beside it.
The examples above leave --darkrun out for brevity.

The script auto-backs up to <file>.bak.ds1-party-edit.<timestamp>
on every edit and never replaces an existing backup. `restore`
rolls back to the most recent backup pair.
"""

from __future__ import annotations

import argparse
import importlib.util
import struct
import sys
import time
from pathlib import Path

BACKUP_TAG = ".bak.ds1-party-edit."

# Offsets within the relevant SAVE chunks (relative to chunk start).
# SAVE-5 (combat sub-blocks; 58 bytes per record):
COMBAT_RECORD_SIZE = 58
COMBAT_HP_OFF = 0  # i16
COMBAT_PSP_OFF = 2  # i16
COMBAT_STATS_OFF = 34  # u8[6]
COMBAT_NAME_OFF = 40  # char[18]

# SAVE-6 (character sub-blocks; 71-72 bytes per record):
CHAR_RECORD_SIZE = 72  # ds1_character_t with palette byte
CHAR_CURRENT_XP_OFF = 0  # u32
CHAR_HIGH_XP_OFF = 4  # u32
CHAR_BASE_HP_OFF = 8  # u16
CHAR_HIGH_HP_OFF = 10  # u16
CHAR_BASE_PSP_OFF = 12  # u16
CHAR_STATS_OFF = 27  # u8[6] (after the 21-byte preamble)
CHAR_NUM_DICE_OFF = 46  # u8[3]
CHAR_NUM_SIDES_OFF = 49  # u8[3]
CHAR_NUM_BONUSES_OFF = 52  # u8[3]


def load_save_inspect():
    """Import save-inspect.py (hyphenated filename) for its GFF plumbing."""
    path = Path(__file__).resolve().parents[1] / "save-inspect.py"
    spec = importlib.util.spec_from_file_location("save_inspect", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SI = load_save_inspect()


def find_party_records(path: Path) -> list[dict]:
    """Walk SAVE-5 and return per-PC records: name, combat-abs-offset,
    char-abs-offset. Pairs combat (SAVE-5 record N) with character
    (SAVE-6 record N).
    """
    data = path.read_bytes()
    chunks = {(c["kind"], c["id"]): c for c in SI.parse_gff(path)["chunks"]}
    if ("SAVE", 5) not in chunks:
        raise SystemExit(f"{path}: no SAVE-5 chunk; not a played DS1 save")
    s5_off, s5_len = (chunks["SAVE", 5][k] for k in ("offset", "length"))
    s6 = chunks.get(("SAVE", 6), {"offset": 0, "length": 0})
    s6_off, s6_len = s6["offset"], s6["length"]
    # Walk combat records (58 bytes each); stop at first record
    # whose name is empty (= unused slot).
    pcs: list[dict] = []
    for i in range(8):  # DS1 supports up to 4-8 party
        record_off = s5_off + i * COMBAT_RECORD_SIZE
        if record_off + COMBAT_RECORD_SIZE > s5_off + s5_len:
            break
        name_field = data[
            record_off + COMBAT_NAME_OFF : record_off + COMBAT_NAME_OFF + 18
        ]
        # Strip at first null. Empty -> end of party.
        name = name_field.split(b"\x00", 1)[0].decode("latin-1", errors="replace")
        if not name:
            break
        char_record_off = s6_off + i * CHAR_RECORD_SIZE
        if char_record_off + CHAR_RECORD_SIZE > s6_off + s6_len:
            char_record_off = -1
        pcs.append(
            {
                "index": i,
                "name": name,
                "combat_abs": record_off,
                "char_abs": char_record_off,
            }
        )
    return pcs


def find_pc(pcs: list[dict], who: str) -> dict:
    """Resolve --pc by index (numeric) or by name (case-insensitive
    substring match)."""
    if not pcs:
        raise SystemExit("this save has no party PCs")
    if who.isdigit():
        idx = int(who)
        if 0 <= idx < len(pcs):
            return pcs[idx]
        raise SystemExit(f"PC index {idx} out of range (0..{len(pcs) - 1})")
    matches = [p for p in pcs if who.lower() in p["name"].lower()]
    if not matches:
        raise SystemExit(
            f"no PC name matching {who!r}; available: "
            + ", ".join(p["name"] for p in pcs)
        )
    if len(matches) > 1:
        raise SystemExit(
            f"multiple PCs matching {who!r}: " + ", ".join(p["name"] for p in matches)
        )
    return matches[0]


def show(args: argparse.Namespace) -> int:
    data = args.darkrun.read_bytes()
    pc = find_pc(find_party_records(args.darkrun), args.pc)
    print(f"PC {pc['index']}: {pc['name']}")
    print(f"  combat record at abs offset {pc['combat_abs']}")
    print(f"  char record   at abs offset {pc['char_abs']}")
    co = pc["combat_abs"]
    hp = struct.unpack_from("<h", data, co + COMBAT_HP_OFF)[0]
    psp = struct.unpack_from("<h", data, co + COMBAT_PSP_OFF)[0]
    stats = list(data[co + COMBAT_STATS_OFF : co + COMBAT_STATS_OFF + 6])
    print(f"  combat HP={hp} PSP={psp} stats={stats} (STR DEX CON INT WIS CHR)")
    if pc["char_abs"] >= 0:
        ho = pc["char_abs"]
        xp = struct.unpack_from("<I", data, ho + CHAR_CURRENT_XP_OFF)[0]
        max_hp = struct.unpack_from("<H", data, ho + CHAR_BASE_HP_OFF)[0]
        max_psp = struct.unpack_from("<H", data, ho + CHAR_BASE_PSP_OFF)[0]
        cstats = list(data[ho + CHAR_STATS_OFF : ho + CHAR_STATS_OFF + 6])
        nd = list(data[ho + CHAR_NUM_DICE_OFF : ho + CHAR_NUM_DICE_OFF + 3])
        ns = list(data[ho + CHAR_NUM_SIDES_OFF : ho + CHAR_NUM_SIDES_OFF + 3])
        nb = list(data[ho + CHAR_NUM_BONUSES_OFF : ho + CHAR_NUM_BONUSES_OFF + 3])
        print(f"  char   XP={xp} max_hp={max_hp} max_psp={max_psp}")
        print(f"  char   stats={cstats}")
        print(
            f"  char   weapon: {nd[0]}d{ns[0]}+{nb[0]} (num_dice/sides/bonuses [0..2] = {nd} / {ns} / {nb})"
        )
    return 0


def list_pcs(args: argparse.Namespace) -> int:
    data = args.darkrun.read_bytes()
    pcs = find_party_records(args.darkrun)
    print(f"{len(pcs)} party PC(s) in {args.darkrun}:")
    for p in pcs:
        co = p["combat_abs"]
        hp = struct.unpack_from("<h", data, co + COMBAT_HP_OFF)[0]
        stats = list(data[co + COMBAT_STATS_OFF : co + COMBAT_STATS_OFF + 6])
        print(f"  {p['index']}  {p['name']:14}  HP={hp:>4}  stats={stats}")
    return 0


def collect_edits(args: argparse.Namespace) -> list[tuple[str, int, bytes, str]]:
    """(record, offset in record, bytes, label) for every flag given."""
    edits: list[tuple[str, int, bytes, str]] = []

    def add(value: int | None, record: str, off: int, pack, field: str) -> None:
        if value is not None:
            label = f"{record}.{field} -> {value}"
            edits.append((record, off, pack(value, f"{record}.{field}"), label))

    add(args.hp, "combat", COMBAT_HP_OFF, SI._pack_i16, "hp")
    add(args.psp, "combat", COMBAT_PSP_OFF, SI._pack_i16, "psp")
    for i, stat in enumerate(("str", "dex", "con", "int", "wis", "cha")):
        v = getattr(args, stat)
        add(v, "combat", COMBAT_STATS_OFF + i, SI._pack_u8, f"stats.{stat}")
        add(v, "char", CHAR_STATS_OFF + i, SI._pack_u8, f"stats.{stat}")
    add(args.max_hp, "char", CHAR_BASE_HP_OFF, SI._pack_u16, "base_hp")
    add(args.max_psp, "char", CHAR_BASE_PSP_OFF, SI._pack_u16, "base_psp")
    add(args.xp, "char", CHAR_CURRENT_XP_OFF, SI._pack_u32, "current_xp")
    add(args.weapon_dice, "char", CHAR_NUM_DICE_OFF, SI._pack_u8, "num_dice[0]")
    add(args.weapon_sides, "char", CHAR_NUM_SIDES_OFF, SI._pack_u8, "num_sides[0]")
    add(args.weapon_bonus, "char", CHAR_NUM_BONUSES_OFF, SI._pack_u8, "num_bonuses[0]")
    return edits


def edit(args: argparse.Namespace) -> int:
    edits = collect_edits(args)
    if not edits:
        print(
            "error: no edit flags given. See --help for available fields.",
            file=sys.stderr,
        )
        return 2

    if args.darkrun.samefile(args.save01):
        raise SystemExit(
            f"--darkrun and --save01 are the same file ({args.save01});"
            " give both files of the save. Nothing written."
        )
    pc = find_pc(find_party_records(args.darkrun), args.pc)
    # Each file is patched at the offsets its own TOC gives: the two
    # drift apart as soon as the engine writes one without the other.
    outputs: list[tuple[Path, bytes]] = []
    print(f"PC {pc['index']}: {pc['name']}")
    for path in (args.darkrun, args.save01):
        records = find_party_records(path)
        i = pc["index"]
        if i >= len(records) or records[i]["name"] != pc["name"]:
            found = records[i]["name"] if i < len(records) else "nobody"
            raise SystemExit(
                f"{path} has {found} in party slot {i}, not {pc['name']};"
                " the two files are from different saves. Nothing written."
            )
        buf = bytearray(path.read_bytes())
        print(f"{path.name}:")
        for record, off, new, label in edits:
            base = records[i][f"{record}_abs"]
            if base < 0:
                raise SystemExit(
                    f"{path}: no complete SAVE-6 record for {pc['name']};"
                    f" cannot set {label}. Nothing written."
                )
            at = base + off
            print(f"  {label}: {buf[at : at + len(new)].hex(' ')} -> {new.hex(' ')}")
            buf[at : at + len(new)] = new
        outputs.append((path, bytes(buf)))

    if args.dry_run:
        print("\ndry-run: no file written.")
        return 0

    backups = [] if args.no_backup else backup_pair([p for p, _ in outputs])
    write_pair(outputs)
    print()
    for path, _ in outputs:
        print(f"wrote {path}")
    for backup in backups:
        print(f"backup: {backup}")
    return 0


def write_pair(outputs: list[tuple[Path, bytes]]) -> None:
    """Replace every file or none.

    One new file and one old is the state a reload undoes.
    """
    done: list[tuple[Path, bytes | None]] = []
    try:
        for path, new in outputs:
            original = path.read_bytes() if path.exists() else None
            SI.write_atomic(path, new)
            done.append((path, original))
    except OSError:
        for path, original in done:
            if original is None:
                path.unlink()
            else:
                SI.write_atomic(path, original)
        raise


def backup_pair(paths: list[Path]) -> list[Path]:
    """Copy every path to <name>.bak.ds1-party-edit.<stamp>[.<n>].

    All copies share one stamp, and no existing backup is replaced.
    If one copy fails, none is left behind.
    """
    base = str(int(time.time()))
    stamp, n = base, 0
    while True:
        targets = [p.with_name(f"{p.name}{BACKUP_TAG}{stamp}") for p in paths]
        if not any(t.exists() for t in targets):
            break
        n += 1
        stamp = f"{base}.{n}"
    made: list[Path] = []
    try:
        for path, target in zip(paths, targets, strict=True):
            with target.open("xb") as out:
                made.append(target)
                out.write(path.read_bytes())
    except OSError:
        for target in made:
            target.unlink()
        raise
    return targets


def backup_stamps(path: Path) -> dict[tuple[int, ...], Path]:
    """Every backup of path, keyed so that later ones sort last."""
    out = {}
    prefix = path.name + BACKUP_TAG
    for candidate in path.parent.iterdir():
        parts = candidate.name.removeprefix(prefix).split(".")
        if candidate.name.startswith(prefix) and all(p.isdigit() for p in parts):
            out[tuple(int(p) for p in parts)] = candidate
    return out


def restore(args: argparse.Namespace) -> int:
    # The most recent stamp both files have, so the pair stays a pair.
    darkrun, save01 = backup_stamps(args.darkrun), backup_stamps(args.save01)
    shared = darkrun.keys() & save01.keys()
    if not shared:
        print(
            f"no ds1-party-edit backups found alongside {args.darkrun}", file=sys.stderr
        )
        return 1
    latest = max(shared)
    backups = darkrun[latest], save01[latest]
    paths = args.darkrun, args.save01
    write_pair([(p, b.read_bytes()) for p, b in zip(paths, backups, strict=True)])
    print("restored from:")
    for backup in backups:
        print(f"  {backup}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="ds1-party-edit", description=__doc__.splitlines()[0]
    )
    p.add_argument("--darkrun", type=Path, required=True, help="path to DARKRUN.GFF")
    p.add_argument(
        "--save01",
        type=Path,
        default=None,
        help="path to SAVE01.SAV, which the engine reads on load"
        " (default: beside DARKRUN.GFF)",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="list party PCs")
    p_list.set_defaults(handler=list_pcs)

    p_show = sub.add_parser("show", help="show one PC's full record")
    p_show.add_argument("pc", help="PC index (0-based) or name substring")
    p_show.set_defaults(handler=show)

    p_edit = sub.add_parser("edit", help="edit one PC's fields")
    p_edit.add_argument("pc", help="PC index or name substring")
    p_edit.add_argument("--hp", type=int)
    p_edit.add_argument("--psp", type=int)
    p_edit.add_argument("--max-hp", type=int)
    p_edit.add_argument("--max-psp", type=int)
    p_edit.add_argument("--xp", type=int)
    for stat in ("str", "dex", "con", "int", "wis", "cha"):
        p_edit.add_argument(f"--{stat}", type=int)
    p_edit.add_argument(
        "--weapon-dice", type=int, help="num_dice[0] (number of damage dice)"
    )
    p_edit.add_argument(
        "--weapon-sides", type=int, help="num_sides[0] (die size, e.g. 6 = 1d6)"
    )
    p_edit.add_argument(
        "--weapon-bonus", type=int, help="num_bonuses[0] (flat damage bonus)"
    )
    p_edit.add_argument("--dry-run", action="store_true")
    p_edit.add_argument("--no-backup", action="store_true")
    p_edit.set_defaults(handler=edit)

    p_restore = sub.add_parser(
        "restore", help="restore from the most recent .bak.ds1-party-edit.* pair"
    )
    p_restore.set_defaults(handler=restore)

    args = p.parse_args(argv)
    if args.save01 is None:
        args.save01 = args.darkrun.with_name("SAVE01.SAV")
    try:
        return args.handler(args)
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
