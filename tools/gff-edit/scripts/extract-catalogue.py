#!/usr/bin/env python3
"""Extract the full object/spell/creature catalogues from the game data.

Reads the canonical installs under .games/ and emits machine-generated
markdown catalogues (bestiary, item catalogue, spell catalogue, one of
each per game) with a verification footer. The field layouts are
docs/reference/object-formats.md; this script is their executable form.
For DS1 it also follows the scripts into a graph of which region leads
to which. Corpus-wide invariants (negated-id anchors, name joins, sprite
references) are counted into the footer, and a fixed anchor list must
pass or the run fails loudly (exit 2), so a data or layout regression
cannot ship as a quietly-wrong catalogue.

Stdlib-only. Regenerate the catalogues (docs/catalogues/) with:

    python3 tools/gff-edit/scripts/extract-catalogue.py

Exit codes: 0 ok, 1 selftest failure, 2 anchor/data failure,
3 missing game data.
"""

from __future__ import annotations

import argparse
import io
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

DS1_EXE_POWER_TABLE = 0x41F70  # 196 records x 32 bytes
DS1_EXE_LEVEL_TABLE = 0x4512C  # 138 records x 7 bytes, byte 0 = level
DS2_POWER_TABLE = 0x120E8  # RESOURCE.GFF, 320 records x 73 bytes
DS2_WIZ_LEVELS = 0x4D656  # DSUN.EXE, 11 boundary bytes
DS2_CL_LEVELS = 0x4D661  # DSUN.EXE, 11 boundary bytes

LOAD_END = -1
LA_OBJECT, LA_CONTAINER, LA_DATA, LA_NEXT = 1, 2, 3, 4
TYPE_ITEM, TYPE_COMBAT, TYPE_MINI = 1, 2, 5
NULL16 = 9999


# --------------------------------------------------------------------------
# GFF container parsing (docs/reference/file-formats.md section 1)


@dataclass
class Gff:
    data: bytes
    # type (stripped FOURCC) -> list of (id, location, length)
    indexed: dict[str, list[tuple[int, int, int]]]
    # type -> (seg_loc_id, [(first_id, num_chunks), ...])
    segmented: dict[str, tuple[int, list[tuple[int, int]]]]


def parse_gff(path: Path) -> Gff:
    """Read a GFF container; ValueError if it is damaged or cut short."""
    try:
        return parse_gff_bytes(path.read_bytes())
    except (ValueError, struct.error) as exc:
        raise ValueError(f"not a readable GFF container: {path}: {exc}") from exc


def parse_gff_bytes(data: bytes) -> Gff:
    if data[:4] != b"GFFI" or len(data) < 28:
        raise ValueError("no GFFI header")
    toc_location = struct.unpack_from("<I", data, 12)[0]
    types_offset = struct.unpack_from("<I", data, toc_location)[0]
    pos = toc_location + types_offset
    (num_types,) = struct.unpack_from("<H", data, pos)
    pos += 2
    indexed: dict[str, list[tuple[int, int, int]]] = {}
    segmented: dict[str, tuple[int, list[tuple[int, int]]]] = {}
    for _ in range(num_types):
        raw, count = struct.unpack_from("<Ii", data, pos)
        fourcc = raw.to_bytes(4, "little").decode("ascii").rstrip()
        pos += 8
        if count & 0x80000000:
            n = count & 0x7FFFFFFF
            _seg_count, seg_loc_id, num_runs = struct.unpack_from("<iiI", data, pos)
            pos += 12
            runs = []
            for _ in range(num_runs):
                first_id, num_chunks = struct.unpack_from("<ii", data, pos)
                pos += 8
                runs.append((first_id, num_chunks))
            if any(r[1] < 0 for r in runs) or n != sum(r[1] for r in runs):
                raise ValueError(f"run sum mismatch {fourcc}")
            segmented[fourcc] = (seg_loc_id, runs)
        else:
            entries = []
            for _ in range(count):
                cid, location, length = struct.unpack_from("<III", data, pos)
                if location + length > len(data):
                    raise ValueError(f"chunk {fourcc}:{cid} runs past the file")
                pos += 12
                entries.append((cid, location, length))
            indexed.setdefault(fourcc, []).extend(entries)
    return Gff(data=data, indexed=indexed, segmented=segmented)


def resolve_type(gff: Gff, fourcc: str) -> list[tuple[int, bytes]]:
    """All chunks of a type as (resource id, payload bytes)."""
    if fourcc in gff.segmented:
        seg_loc_id, runs = gff.segmented[fourcc]
        gffi_chunks = gff.indexed.get("GFFI", [])
        if not 0 <= seg_loc_id < len(gffi_chunks):
            raise ValueError(f"{fourcc}: no secondary table {seg_loc_id}")
        _cid, loc, length = gffi_chunks[seg_loc_id]
        table = gff.data[loc : loc + length]
        needed = sum(num_chunks for _first, num_chunks in runs)
        if len(table) < 4 + needed * 8:
            raise ValueError(f"{fourcc}: secondary table is cut short")
        (entry_count,) = struct.unpack_from("<I", table, 0)
        if entry_count != needed:
            raise ValueError(f"{fourcc}: secondary table size mismatch")
        chunks: list[tuple[int, bytes]] = []
        entry_index = 0
        for first_id, num_chunks in runs:
            for k in range(num_chunks):
                off, size = struct.unpack_from("<II", table, 4 + (entry_index + k) * 8)
                if off + size > len(gff.data):
                    raise ValueError(
                        f"chunk {fourcc}:{first_id + k} runs past the file"
                    )
                chunks.append((first_id + k, gff.data[off : off + size]))
            entry_index += num_chunks
        return chunks
    return [
        (cid, gff.data[loc : loc + length])
        for cid, loc, length in gff.indexed.get(fourcc, [])
    ]


def get_chunk(gff: Gff, fourcc: str, cid: int) -> bytes:
    for cid_, payload in resolve_type(gff, fourcc):
        if cid_ == cid:
            return payload
    raise KeyError(f"chunk {fourcc}:{cid} not found")


# --------------------------------------------------------------------------
# RDFF chain walking and record decoding


@dataclass
class Block:
    load_action: int
    blocknum: int
    type: int
    index: int
    source: int
    payload: bytes


def walk_rdff(payload: bytes, chunk_id: int) -> list[Block]:
    blocks = []
    off = 0
    while True:
        if off + 10 > len(payload):
            raise ValueError(f"RDFF {chunk_id}: truncated header at {off}")
        la, blocknum, btype, index, source, length = struct.unpack_from(
            "<bbhhhh", payload, off
        )
        if la == LOAD_END:
            break
        body = payload[off + 10 : off + 10 + length]
        if len(body) != length:
            raise ValueError(f"RDFF {chunk_id}: truncated payload at {off}")
        blocks.append(Block(la, blocknum, btype, index, source, body))
        off += 10 + length
    return blocks


def cstr(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("ascii", errors="replace")


def i8(data: bytes, off: int) -> int:
    return struct.unpack_from("<b", data, off)[0]


def u8(data: bytes, off: int) -> int:
    return data[off]


def i16(data: bytes, off: int) -> int:
    return struct.unpack_from("<h", data, off)[0]


def u16(data: bytes, off: int) -> int:
    return struct.unpack_from("<H", data, off)[0]


def u32(data: bytes, off: int) -> int:
    return struct.unpack_from("<I", data, off)[0]


@dataclass
class Creature:
    game: str
    obj_id: int
    name: str
    hp: int
    psp: int
    ac: int
    move: int
    thac0: int | None
    allegiance: int
    stats: tuple[int, ...]
    level: tuple[int, ...]
    real_class: tuple[int, ...]
    attacks: tuple[int, ...]  # half-rounds
    damage: tuple[tuple[int, int, int], ...]  # (dice, sides, bonus) x3
    saves: tuple[int, ...]
    magic_res: int
    xp: int
    base_ac: int
    base_move: int
    sprite_bmp: int
    special_attack: int
    special_defense: int
    flags: int
    alignment: int
    sp_alt: int  # DS2 cb+14 unresolved candidate


# Alignment enum (docs/reference/object-formats.md 2.3, confirmed wave 2:
# book-anchored; 0 = none/unlisted).
ALIGNMENT_NAMES = ("-", "LG", "LN", "LE", "NG", "N", "NE", "CG", "CN", "CE")


def decode_creature(
    game: str, obj_id: int, combat: bytes, charrec: bytes, sprite: int
) -> Creature:
    if game == "ds1":
        name = cstr(combat[40:56])
        thac0: int | None = i8(combat, 31)
        sp_atk, sp_def, sp_alt = u8(combat, 22), u8(combat, 23), 0
        ac_off, move_off, alleg_off, stats_off = 26, 27, 29, 34
        lvl_off, cls_off, atk_off, dmg_off, save_off = 36, 33, 43, 46, 55
        mr_off, bac_off, bmv_off, align_off = 41, 39, 40, 26
    else:
        name = cstr(combat[33:49])
        thac0 = i8(combat, 22)
        sp_atk, sp_def, sp_alt = 0, 0, u16(combat, 14)
        ac_off, move_off, alleg_off, stats_off = 18, 19, 21, 25
        lvl_off, cls_off, atk_off, dmg_off, save_off = 30, 27, 37, 40, 49
        mr_off, bac_off, bmv_off, align_off = 35, 33, 34, 20
    return Creature(
        game=game,
        obj_id=obj_id,
        name=name,
        hp=i16(combat, 0),
        psp=i16(combat, 2),
        ac=i8(combat, ac_off),
        move=u8(combat, move_off),
        thac0=thac0,
        allegiance=u8(combat, alleg_off),
        stats=tuple(u8(combat, stats_off + k) for k in range(6)),
        level=tuple(u8(charrec, lvl_off + k) for k in range(3)),
        real_class=tuple(u8(charrec, cls_off + k) for k in range(3)),
        attacks=tuple(u8(charrec, atk_off + k) for k in range(3)),
        damage=tuple(
            (
                u8(charrec, dmg_off + k),
                u8(charrec, dmg_off + 3 + k),
                u8(charrec, dmg_off + 6 + k),
            )
            for k in range(3)
        ),
        saves=tuple(u8(charrec, save_off + k) for k in range(5)),
        magic_res=u8(charrec, mr_off),
        xp=u32(charrec, 0),
        base_ac=i8(charrec, bac_off),
        base_move=u8(charrec, bmv_off),
        sprite_bmp=sprite,
        special_attack=sp_atk,
        special_defense=sp_def,
        flags=u8(combat, 24) if game == "ds2" else u8(combat, 33),
        alignment=u8(charrec, align_off),
        sp_alt=sp_alt,
    )


@dataclass
class ItemStats:
    wclass: int
    dmg_type: int
    weight: int
    material: int
    slot: int
    attacks: int
    sides: int
    dice: int
    mod: int
    flags: int
    legal_class: int
    base_ac: int


@dataclass
class Item:
    game: str
    obj_id: int
    quantity: int
    value: int
    charges: int
    special: int
    slot: int
    name_idx: int
    stats_index: int
    sprite_bmp: int
    load_action: int
    stats: ItemStats | None = None
    power: int = 0  # 1-based power id; DS2 320..327 = stat/move bonuses
    plus: int = 0


def decode_item(
    game: str, obj_id: int, payload: bytes, sprite: int, load_action: int
) -> Item:
    if game == "ds1":
        return Item(
            game=game,
            obj_id=obj_id,
            quantity=u16(payload, 2),
            value=u16(payload, 6),
            charges=u8(payload, 14),
            special=u8(payload, 16),
            slot=u8(payload, 17),
            name_idx=u8(payload, 18),
            stats_index=i16(payload, 10),
            sprite_bmp=sprite,
            load_action=load_action,
            power=u8(payload, 15),
            plus=u8(payload, 20),
        )
    return Item(
        game=game,
        obj_id=obj_id,
        quantity=u16(payload, 2),
        value=u16(payload, 6),
        charges=u16(payload, 14),
        special=u8(payload, 18),
        slot=u8(payload, 19),
        name_idx=u8(payload, 20),
        stats_index=i16(payload, 10),
        sprite_bmp=sprite,
        load_action=load_action,
        power=u16(payload, 16),
        plus=u8(payload, 22),
    )


def decode_ds1_it1r(data: bytes, k: int) -> ItemStats:
    row = data[k * 20 : (k + 1) * 20]
    return ItemStats(
        wclass=u8(row, 0),
        dmg_type=u16(row, 2),
        weight=u8(row, 4),
        material=u8(row, 8),
        slot=u8(row, 9),
        attacks=u8(row, 11),
        sides=u8(row, 12),
        dice=u8(row, 13),
        mod=i8(row, 14),
        flags=u8(row, 15),
        legal_class=u16(row, 16),
        base_ac=i8(row, 18),
    )


def decode_ds2_template(data: bytes) -> ItemStats:
    return ItemStats(
        wclass=u8(data, 0),
        dmg_type=u8(data, 1),
        weight=u8(data, 2),
        material=u8(data, 4),
        slot=u8(data, 5),
        attacks=u8(data, 7),
        sides=u8(data, 8),
        dice=u8(data, 9),
        mod=i8(data, 10),
        flags=u8(data, 11),
        legal_class=u16(data, 12),
        base_ac=i8(data, 14),
    )


@dataclass
class Mini:
    obj_id: int
    name: str
    priority: int
    flags: int


@dataclass
class InvEntry:
    item_id: int
    quantity: int
    value: int
    charges: int
    name_idx: int
    stats_index: int


@dataclass
class Inventory:
    owner_id: int
    owner_kind: str  # "creature" or "container"
    lists: list  # of [from_value, [InvEntry]]


@dataclass
class RegionDump:
    game: str
    region_id: int
    name: str
    file: str
    tile_count: int
    placements: list  # of dict
    grid: dict
    triggers: list  # of dict
    trigger_source: str


# --------------------------------------------------------------------------
# Corpus extraction


@dataclass
class GameData:
    game: str
    creatures: list[Creature] = field(default_factory=list)
    items: dict[int, Item] = field(default_factory=dict)
    item_names: dict[int, str] = field(default_factory=dict)
    minis: list[Mini] = field(default_factory=list)
    spells: list[dict] = field(default_factory=list)
    monr: list[tuple[int, list[tuple[int, int]]]] = field(default_factory=list)
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    stats: dict[str, object] = field(default_factory=dict)
    inventories: dict[int, Inventory] = field(default_factory=dict)
    name_pool: list[str] = field(default_factory=list)
    regions: list[RegionDump] = field(default_factory=list)


def extract_objects(
    game: str, objdb: Path
) -> tuple[
    list[Creature],
    dict[int, Item],
    list[Mini],
    dict[int, bytes],
    dict[str, int],
    dict[int, Inventory],
]:
    """Walk the object database. Returns creatures, items, minis, the
    DS2 15-byte template blocks keyed by header index, invariant
    counts, and the container/creature inventory chains."""
    gff = parse_gff(objdb)
    bmp_ids = {cid for cid, _ in resolve_type(gff, "BMP")}
    stats = {
        "total": 0,
        "combat": 0,
        "combat_total": 0,
        "item_la1": 0,
        "id_ok": 0,
        "sprite_ok": 0,
    }
    creatures: list[Creature] = []
    items: dict[int, Item] = {}
    minis: list[Mini] = []
    templates: dict[int, bytes] = {}
    inventories: dict[int, Inventory] = {}

    def entry_of(payload: bytes) -> InvEntry:
        if game == "ds1":
            return InvEntry(
                -i16(payload, 0),
                u16(payload, 2),
                u16(payload, 6),
                u8(payload, 14),
                u8(payload, 18),
                i16(payload, 10),
            )
        return InvEntry(
            -i16(payload, 0),
            u16(payload, 2),
            u16(payload, 6),
            u16(payload, 14),
            u8(payload, 20),
            i16(payload, 10),
        )

    for cid, payload in resolve_type(gff, "RDFF"):
        stats["total"] += 1
        try:
            blocks = walk_rdff(payload, cid)
        except ValueError as exc:
            print(f"warning: {exc}", file=sys.stderr)
            continue
        for b in blocks:
            if b.load_action == LA_DATA and b.type == 4 and len(b.payload) == 15:
                templates[b.index] = b.payload
        combat = next(
            (b for b in blocks if b.load_action == LA_OBJECT and b.type == TYPE_COMBAT),
            None,
        )
        if combat is not None:
            stats["combat_total"] += 1
            charrec = next(
                (
                    b
                    for b in blocks
                    if b.load_action == LA_DATA
                    and b.type in (3, 4)
                    and len(b.payload) > 40
                ),
                None,
            )
            if charrec is None:
                print(
                    f"warning: RDFF {cid}: combat without charrec",
                    file=sys.stderr,
                )
                continue
            stats["combat"] += 1
            stats["id_ok"] += i16(combat.payload, 6) == -cid
            stats["sprite_ok"] += combat.index in bmp_ids
            creatures.append(
                decode_creature(
                    game, cid, combat.payload, charrec.payload, combat.index
                )
            )
        else:
            item_block = next(
                (
                    b
                    for b in blocks
                    if b.type == TYPE_ITEM and b.load_action in (1, 2, 4)
                ),
                None,
            )
            if item_block is not None:
                iid = -i16(item_block.payload, 0)
                if item_block.load_action == LA_OBJECT:
                    stats["id_ok"] += i16(item_block.payload, 0) == -cid
                stats["sprite_ok"] += item_block.index in bmp_ids
                item = decode_item(
                    game,
                    iid,
                    item_block.payload,
                    item_block.index,
                    item_block.load_action,
                )
                if iid not in items or items[iid].load_action != LA_OBJECT:
                    items[iid] = item
                if item_block.load_action == LA_OBJECT:
                    stats["item_la1"] += 1
            mini = next(
                (b for b in blocks if b.type == TYPE_MINI and len(b.payload) >= 23),
                None,
            )
            if mini is not None:
                minis.append(
                    Mini(
                        obj_id=cid,
                        name=cstr(mini.payload[5:21]),
                        priority=u8(mini.payload, 4),
                        flags=u8(mini.payload, 21),
                    )
                )
        # Inventory chains: la=2 starts a list (and carries its first
        # item); la=4 appends one item to the current list. The owner
        # is the chunk itself (creature-headed or item-headed).
        lists: list = []
        current = None
        for b in blocks:
            if b.type != TYPE_ITEM or b.load_action not in (LA_CONTAINER, LA_NEXT):
                continue
            if len(b.payload) < 21:
                continue
            if b.load_action == LA_CONTAINER:
                current = [b.source, []]
                lists.append(current)
            elif current is None:
                # measured: DS1 chunk 1378 only; writer residue
                current = [b.source, []]
                lists.append(current)
            current[1].append(entry_of(b.payload))
        if lists:
            kind = "creature" if combat is not None else "container"
            inventories[cid] = Inventory(cid, kind, lists)
    return creatures, items, minis, templates, stats, inventories


def attach_ds1_item_stats(out: GameData, gpldata: Path) -> None:
    gff = parse_gff(gpldata)
    it1r = get_chunk(gff, "IT1R", 1)
    rows = len(it1r) // 20
    name_raw = get_chunk(gff, "NAME", 1)
    pool = [cstr(name_raw[k * 25 : (k + 1) * 25]) for k in range(len(name_raw) // 25)]
    out.name_pool = pool
    joined = stats_ok = sentinels = out_of_range = 0
    for iid, item in out.items.items():
        if item.stats_index == NULL16:
            sentinels += 1  # measured: "no base-stats row" marker
        elif 0 <= item.stats_index < rows:
            item.stats = decode_ds1_it1r(it1r, item.stats_index)
            stats_ok += 1
        else:
            out_of_range += 1
        if 0 <= item.name_idx < len(pool):
            out.item_names[iid] = pool[item.name_idx]
            joined += 1
    out.checks.append(
        (
            "DS1 item IT1R joins",
            stats_ok + sentinels == len(out.items) and out_of_range == 0,
            f"{stats_ok} rows + {sentinels} null-sentinels, "
            f"{out_of_range} out of range",
        )
    )
    out.checks.append(
        ("DS1 item name joins", joined == len(out.items), f"{joined}/{len(out.items)}")
    )


def attach_ds2_item_stats(out: GameData, templates: dict[int, bytes]) -> None:
    stats_ok = 0
    for iid, item in out.items.items():
        if item.stats_index in templates:
            item.stats = decode_ds2_template(templates[item.stats_index])
            stats_ok += 1
    out.checks.append(
        (
            "DS2 item template joins",
            stats_ok == len(out.items),
            f"{stats_ok}/{len(out.items)}",
        )
    )
    out.stats["template_rows"] = len(templates)


def attach_ds2_item_names(out: GameData, resource: Path) -> None:
    gff = parse_gff(resource)
    text_raw = get_chunk(gff, "TEXT", 1000)
    pool = text_raw.split(b"\r\n")
    out.name_pool = [cstr(s) for s in pool]
    joined = unnamed = 0
    for iid, item in out.items.items():
        if item.name_idx == 0:
            unnamed += 1  # measured: 0 = no name (scenery/containers)
        elif item.name_idx <= len(pool):
            out.item_names[iid] = cstr(pool[item.name_idx - 1])
            joined += 1
    out.checks.append(
        (
            "DS2 item name joins",
            joined + unnamed == len(out.items),
            f"{joined} named + {unnamed} nameless of {len(out.items)}",
        )
    )


def _find_creature(creatures: list[Creature], cid: int, **want: int) -> bool:
    c = next((c for c in creatures if c.obj_id == cid), None)
    if c is None:
        return False
    got = {
        "hp": c.hp,
        "ac": c.ac,
        "thac0": c.thac0,
        "psp": c.psp,
        "hd": c.level[0],
        "mr": c.magic_res,
    }
    return all(got[k] == v for k, v in want.items())


def _name_has(out: GameData, iid: int, needle: str) -> bool:
    return needle in out.item_names.get(iid, "").lower().replace("'", "")


def _name_get(out: GameData, iid: int) -> str:
    return out.item_names.get(iid, "<no name>")


def _spell_name(spells: list[dict], idx: int) -> str:
    return next((s["name"] for s in spells if s["index"] == idx), "<none>")


def inventory_stats(out: GameData) -> tuple[int, list[int]]:
    """Entry count and dangling item ids across all inventory chains."""
    entries = 0
    dangling = set()
    for inv in out.inventories.values():
        for _frm, es in inv.lists:
            for e in es:
                entries += 1
                if e.item_id not in out.items:
                    dangling.add(e.item_id)
    return entries, sorted(dangling)


def extract_ds1(games_dir: Path) -> GameData:
    out = GameData("ds1")
    creatures, items, minis, _templates, stats, inventories = extract_objects(
        "ds1", games_dir / "ds1" / "SEGOBJEX.GFF"
    )
    out.creatures, out.items, out.minis = creatures, items, minis
    out.inventories = inventories
    attach_ds1_item_stats(out, games_dir / "ds1" / "GPLDATA.GFF")

    resource = parse_gff(games_dir / "ds1" / "RESOURCE.GFF")
    spin = dict(resolve_type(resource, "SPIN"))
    exe = (games_dir / "ds1" / "DSUN.EXE").read_bytes()
    out.spells = decode_spells_ds1(spin, exe)
    out.monr = decode_monr(get_chunk(resource, "MONR", 1))

    wyvern = next((c.name for c in creatures if c.obj_id == 5), "")
    inv_entries, dangling = inventory_stats(out)
    out.checks.extend(
        [
            ("DS1 RDFF chunks", stats["total"] == 1046, str(stats["total"])),
            (
                "DS1 creatures == 291 records (290 decoded + 1 stub)",
                stats["combat"] == 290 and stats["combat_total"] == 291,
                f"{stats['combat']} decoded + {stats['combat_total']} total",
            ),
            (
                "DS1 negated-id anchors",
                stats["id_ok"] == stats["combat"] + stats["item_la1"],
                f"{stats['id_ok']}/{stats['combat'] + stats['item_la1']}",
            ),
            (
                "DS1 inventory entries == 595",
                inv_entries == 595,
                str(inv_entries),
            ),
            (
                "DS1 dangling inventory ids == [2643, 2644]",
                dangling == [2643, 2644],
                str(dangling),
            ),
            (
                "Silt Runner 291 (hp 8, thac0 19)",
                _find_creature(creatures, 291, hp=8, thac0=19),
                "hp/thac0",
            ),
            (
                "obj 1010 ~ Chatkcha",
                _name_has(out, 1010, "chatkcha"),
                _name_get(out, 1010),
            ),
            ("creature 5 ~ Wyvern", "wyvern" in wyvern.lower(), wyvern),
            (
                "spell 35 ~ Monster Summoning I",
                "monster summoning i" in _spell_name(out.spells, 35).lower(),
                _spell_name(out.spells, 35),
            ),
            (
                "spell 69 ~ Bless (level C1)",
                "bless" in _spell_name(out.spells, 69).lower()
                and out.spells[69]["level"] == "1",
                _spell_name(out.spells, 69),
            ),
        ]
    )
    return out


def extract_ds2(games_dir: Path) -> GameData:
    out = GameData("ds2")
    creatures, items, minis, templates, stats, inventories = extract_objects(
        "ds2", games_dir / "ds2" / "OBJEX.GFF"
    )
    out.creatures, out.items, out.minis = creatures, items, minis
    out.inventories = inventories
    attach_ds2_item_stats(out, templates)
    attach_ds2_item_names(out, games_dir / "ds2" / "RESOURCE.GFF")

    resource_path = games_dir / "ds2" / "RESOURCE.GFF"
    resource = parse_gff(resource_path)
    out.spells = decode_spells_ds2(
        resource_path.read_bytes(), games_dir / "ds2" / "DSUN.EXE"
    )
    out.monr = decode_monr(get_chunk(resource, "MONR", 1))

    n = len(creatures)
    item5807 = out.items.get(5807)
    inv_entries, dangling = inventory_stats(out)
    out.checks.extend(
        [
            ("DS2 RDFF chunks", stats["total"] == 1643, str(stats["total"])),
            ("DS2 creatures == 352", n == 352, str(n)),
            (
                "DS2 inventory entries == 698",
                inv_entries == 698,
                str(inv_entries),
            ),
            ("DS2 dangling inventory ids == none", dangling == [], str(dangling)),
            (
                "DS2 negated-id anchors",
                stats["id_ok"] == stats["combat"] + stats["item_la1"],
                f"{stats['id_ok']}/{stats['combat'] + stats['item_la1']}",
            ),
            (
                "Umber Hulk 405 (hp 50, ac 2, hd 8, thac0 11)",
                _find_creature(creatures, 405, hp=50, ac=2, hd=8, thac0=11),
                "ok",
            ),
            (
                "Umber Hulk 405 alignment CE (9)",
                any(c.alignment == 9 for c in creatures if c.obj_id == 405),
                "align",
            ),
            (
                "Mindflayer 416 (MR 90, psp 300)",
                _find_creature(creatures, 416, mr=90, psp=300),
                "ok",
            ),
            (
                "obj 603 ~ Longsword",
                _name_has(out, 603, "longsword") or _name_has(out, 603, "long sword"),
                _name_get(out, 603),
            ),
            (
                "spell 0 ~ Armor",
                "armor" in _spell_name(out.spells, 0).lower(),
                _spell_name(out.spells, 0),
            ),
            (
                "elevator 5807 sprite == BMP 951",
                item5807 is not None and item5807.sprite_bmp == 951,
                str(item5807.sprite_bmp if item5807 else None),
            ),
        ]
    )
    return out


def decode_monr(data: bytes) -> list[tuple[int, list[tuple[int, int]]]]:
    rows = []
    for k in range(len(data) // 42):
        off = k * 42
        region = i16(data, off)
        entries = [
            (i16(data, off + 2 + j * 4), i16(data, off + 4 + j * 4)) for j in range(10)
        ]
        rows.append((region, entries))
    return rows


# --------------------------------------------------------------------------
# World dump (regions: placements, grids, triggers)


TRIGGER_OPS = {
    27: "inlostrigger",
    28: "notinlostrigger",
    101: "attacktrigger",
    102: "looktrigger",
    104: "move tiletrigger",
    105: "door tiletrigger",
    106: "move boxtrigger",
    107: "door boxtrigger",
    108: "pickup itemtrigger",
    109: "usetrigger",
    110: "talktotrigger",
    111: "noorderstrigger",
    112: "usewithtrigger",
}


def locate_gpl_disasm(hint: str | None) -> Path | None:
    """--gpl-disasm, then the newer workspace build, then PATH."""
    if hint:
        found = shutil.which(hint)
        if found:
            return Path(found)
        print(f"error: --gpl-disasm {hint}: not an executable", file=sys.stderr)
        raise SystemExit(2)
    built = [REPO_ROOT / "target" / p / "gpl-disasm" for p in ("release", "debug")]
    built = [p for p in built if p.is_file()]
    if built:
        return max(built, key=lambda p: p.stat().st_mtime)
    found = shutil.which("gpl-disasm")
    return Path(found) if found else None


def extract_triggers(
    disasm: Path | None, gpldata: Path, rid: int
) -> tuple[list[dict], str]:
    """Trigger registrations from the region's MAS chunk, via the
    gpl-disasm --json contract (the same one gpl-asm and
    dialog-extract consume). Absent binary = documented skip."""
    if disasm is None or not disasm.is_file():
        return [], "skipped (gpl-disasm binary not built)"
    proc = subprocess.run(
        [str(disasm), "--kind", "MAS", f"--id={rid}", "--json", "--", str(gpldata)],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return [], f"failed: {proc.stderr.strip()[:80]}"
    data = json.loads(proc.stdout)
    rows = []
    for ins in data.get("instructions", []):
        op = ins.get("opcode")
        if op not in TRIGGER_OPS:
            continue
        params = ins.get("params", [])
        flat = [p[0].get("value") if p else None for p in params]
        objects = [
            p[0].get("value")
            for p in params
            if p and p[0].get("kind") == "immediate_name"
        ]
        target = [
            p[0].get("value") for p in params if p and p[0].get("kind") == "immediate14"
        ]
        rows.append(
            {
                "kind": TRIGGER_OPS[op],
                "objects": objects,
                "target": target,
                "values": flat,
            }
        )
    return rows, f"MAS {rid}"


def extract_world(
    game: str, games_dir: Path, out: GameData, disasm: Path | None
) -> list[RegionDump]:
    """Per-region geography: placements (ETAB), passability grids
    (GMAP), tile counts, and trigger registrations (MAS chunks). The
    record layouts are docs/reference/region-formats.md."""
    objdb = games_dir / game / ("SEGOBJEX.GFF" if game == "ds1" else "OBJEX.GFF")
    gff = parse_gff(objdb)
    ojff_bmp = {cid: u16(p, 12) for cid, p in resolve_type(gff, "OJFF")}
    creature_names = {c.obj_id: c.name for c in out.creatures}
    mini_names = {m.obj_id: m.name for m in out.minis}
    gpldata = games_dir / game / "GPLDATA.GFF"
    gp = parse_gff(gpldata)
    mas_ids = {cid for cid, _ in resolve_type(gp, "MAS")}
    mapkind = "RMAP" if game == "ds1" else "MAP"
    regions = []
    for path in sorted((games_dir / game).glob("RGN*.GFF")):
        rg = parse_gff(path)
        maps = resolve_type(rg, mapkind)
        if not maps:
            continue
        rid = maps[0][0]
        etab = get_chunk(rg, "ETAB", rid)
        gmap = get_chunk(rg, "GMAP", rid)
        tiles = len(resolve_type(rg, "TILE"))
        name = ""
        if game == "ds2":
            rn = [p for cid, p in resolve_type(rg, "RNME") if cid == rid]
            if rn:
                name = cstr(rn[0]).rstrip(".")
        placements = []
        for k in range(len(etab) // 8):
            off = k * 8
            x = i16(etab, off)
            y = i16(etab, off + 2)
            zpos = struct.unpack_from("<b", etab, off + 4)[0]
            flags = u8(etab, off + 5)
            oid = abs(i16(etab, off + 6))
            if oid in creature_names:
                kind, pname = "creature", creature_names[oid]
            elif oid in mini_names:
                kind, pname = "mini", mini_names[oid]
            elif oid in out.items:
                kind, pname = "item", out.item_names.get(oid, "")
            else:
                kind = "sprite"
                bmp = ojff_bmp.get(oid, 0)
                pname = f"BMP {bmp}" if bmp else ""
            placements.append(
                {
                    "x": x,
                    "y": y,
                    "tile": (x // 16, y // 16),
                    "zpos": zpos,
                    "flags": flags,
                    "oid": oid,
                    "kind": kind,
                    "name": pname,
                    "mirrored": bool(flags & 0x80),
                    "prio": flags & 7,
                }
            )
        blocked = sum(1 for b in gmap if b & 0x40)
        los_only = sum(1 for b in gmap if b & 0x80 and not b & 0x40)
        walls = sum(1 for b in gmap if b & 0x1F) if game == "ds1" else 0
        triggers, tsrc = [], "no MAS chunk for this region"
        if rid in mas_ids:
            triggers, tsrc = extract_triggers(disasm, gpldata, rid)
        regions.append(
            RegionDump(
                game=game,
                region_id=rid,
                name=name,
                file=path.name,
                tile_count=tiles,
                placements=placements,
                grid={
                    "tiles": len(gmap),
                    "blocked": blocked,
                    "los_only": los_only,
                    "wall_indexed": walls,
                    "walkable": len(gmap) - blocked,
                },
                triggers=triggers,
                trigger_source=tsrc,
            )
        )
    total = sum(len(r.placements) for r in regions)
    expect_placements, expect_regions = (13028, 33) if game == "ds1" else (13559, 20)
    out.checks.append(
        (
            f"{game} placements == {expect_placements}",
            total == expect_placements,
            str(total),
        )
    )
    out.checks.append(
        (
            f"{game} region count == {expect_regions}",
            len(regions) == expect_regions,
            str(len(regions)),
        )
    )
    region_ids = {r.region_id for r in regions}
    out.checks.append(
        (
            f"{game} MAS ids == region ids minus Limbo, plus 99",
            mas_ids == (region_ids - {255}) | {99},
            f"extra {sorted(mas_ids - region_ids)},"
            f" missing {sorted(region_ids - mas_ids)}",
        )
    )
    return regions


# --------------------------------------------------------------------------
# Spells


def spell_level_ds1(exe: bytes, index: int) -> str:
    if index <= 137:
        return str(exe[DS1_EXE_LEVEL_TABLE + index * 7])
    if index <= 171:
        return "P"
    if index <= 178:
        return "S"
    return "I"


def spell_level_ds2(wiz: bytes, cl: bytes, index: int) -> str:
    if index < wiz[-1]:
        for lvl in range(10):
            if wiz[lvl] <= index < wiz[lvl + 1]:
                return str(lvl + 1)
    if index < cl[-1]:
        for lvl in range(10):
            if cl[lvl] <= index < cl[lvl + 1]:
                return str(lvl + 1)
    if index < 269:
        return "P"
    return "I"


def decode_spell_record(
    rec: bytes, index: int, sid: int | None, name: str, level: str
) -> dict:
    return {
        "index": index,
        "id": sid,
        "name": name,
        "level": level,
        "range": i16(rec, 1),
        "dur_n": rec[4] & 0xF,
        "dur_s": rec[4] >> 4,
        "dur_pl": u16(rec, 5),
        "dur_mult": i16(rec, 7),
        "area": u16(rec, 9),
        "area_pl": u8(rec, 11),
        "target": u8(rec, 12),
        "special": u16(rec, 17),
        "effect": i8(rec, 25),
        "effect_type": u16(rec, 26),
        "dmg": u32(rec, 28),
    }


def decode_spells_ds1(spin: dict[int, bytes], exe: bytes) -> list[dict]:
    spells = []
    for index in range(196):
        base = DS1_EXE_POWER_TABLE + index * 32
        rec = exe[base : base + 32]
        if index < 172:
            sid: int | None = index + 1
            name = cstr(spin.get(sid, b"?")).split(":")[0].strip()
        elif index < 179:
            sid = 249 + index - 172
            name = cstr(spin.get(sid, b"?")).split(":")[0].strip()
        else:
            sid = None
            name = f"(innate power {index - 178})"
        spells.append(
            decode_spell_record(rec, index, sid, name, spell_level_ds1(exe, index))
        )
    return spells


def decode_spells_ds2(resource: bytes, exe_path: Path) -> list[dict]:
    exe = exe_path.read_bytes()
    wiz = exe[DS2_WIZ_LEVELS : DS2_WIZ_LEVELS + 11]
    cl = exe[DS2_CL_LEVELS : DS2_CL_LEVELS + 11]
    spells = []
    for index in range(320):
        base = DS2_POWER_TABLE + index * 73
        rec = resource[base : base + 73]
        name = cstr(rec[32:64])
        sid = index + 1 if index < 269 else None
        spells.append(
            decode_spell_record(rec, index, sid, name, spell_level_ds2(wiz, cl, index))
        )
    return spells


# --------------------------------------------------------------------------
# Markdown emission


def fmt_duration(s: dict) -> str:
    """Duration = (NdS + per-level count) units of dur_multiplier; the
    unit map is the wave-2 corpus read (60 round, 600 turn, 3600 hour,
    -1 event-based expiry, 1 handler tick)."""
    mult = s["dur_mult"]
    tag = {
        0: "instant",
        -9999: "indefinite",
        -1: "event",
        1: "ticks",
    }.get(mult)
    if tag:
        return tag
    base = f"{s['dur_n']}d{s['dur_s']}"
    if s["dur_pl"]:
        base += f"+{s['dur_pl']}/lvl"
    unit = {60: "rounds", 600: "turns", 3600: "hours"}.get(mult)
    return f"{base} {unit}" if unit else f"{base} (m{mult})"


def unpack_damage(d: int) -> tuple[int, int, int, int, int, int, int, int, int]:
    """The packed damage word, byte-wise, low-bits-first per byte
    (docs/reference/object-formats.md section 6). Returns (plus, dice_plus, div,
    dice, sides, scale, savable, save_mod, save_type)."""
    b0 = d & 0xFF
    b1 = (d >> 8) & 0xFF
    b2 = (d >> 16) & 0xFF
    b3 = (d >> 24) & 0xFF
    save_mod = (b3 >> 1) & 0xF
    if save_mod >= 8:
        save_mod -= 16
    return (
        b0 & 0x1F,
        b0 >> 5,
        b1 & 7,
        b1 >> 3,
        b2 & 0xF,
        b2 >> 4,
        b3 & 1,
        save_mod,
        b3 >> 5,
    )


def fmt_damage(s: dict) -> str:
    """The packed damage word under the wave-2 corpus-confirmed
    semantics: div 0 = flat dice and flat plus; div 1 = count is
    dice_plus*lvl (+dice) and plus is per-level; div > 1 = grouped
    ((lvl+dice_plus)/div) dice when the scale flag is set, else flat
    dice_plus dice (FLAME ARROW). The raw hex is always appended
    (docs/reference/object-formats.md section 6)."""
    d = s["dmg"]
    plus, dice_plus, div, dice, sides, scale, _sav, _sm, _st = unpack_damage(d)
    if not sides:
        return f"- [0x{d:08x}]"
    notes = []
    if div == 0:
        core = f"{dice}d{sides}"
        if plus:
            core += f"+{plus}"
    elif div == 1:
        if dice_plus:
            count = f"({dice_plus}*lvl" + (f"+{dice}" if dice else "") + ")"
        else:
            count = f"{dice}"
        core = f"{count}d{sides}"
        if plus:
            core += f"+{plus}/lvl"
    else:
        if scale and dice_plus:
            core = f"((lvl+{dice_plus})/{div})d{sides}"
        else:
            core = f"{dice_plus or dice}d{sides}"
            notes.append(f"div{div}")
        if plus:
            core += f"+{plus}"
    if scale and div <= 1:
        notes.append("sc1")
    if notes:
        core += " (" + ", ".join(notes) + ")"
    return f"{core} [0x{d:08x}]"


def fmt_saves(s: dict) -> str:
    _p, _dp, _dv, _dc, _sd, _sc, savable, save_mod, save_type = unpack_damage(s["dmg"])
    if not savable:
        return "-"
    names = {
        1: "poison",
        2: "wands",
        3: "petr",
        4: "breath",
        5: "spells",
        6: "paral",
        7: "death/magic",
    }
    base = names.get(save_type, str(save_type))
    return f"{base}{save_mod:+d}" if save_mod else base


def emit_spells(out: GameData, lines: list[str]) -> None:
    label = "Shattered Lands" if out.game == "ds1" else "Wake of the Ravager"
    lines.append(f"# Spell catalogue: Dark Sun: {label}")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    lines.append(
        "Levels: number = spell level; P = psionic; S = stat power;"
        " I = innate monster power. Ids are SPIN ids (record index + 1)"
        " where one exists. The damage column is a partial derivation of"
        " the packed engine word; the raw hex is authoritative"
        " (docs/reference/object-formats.md section 6). DS1 names come from SPIN;"
        " DS2 names from the engine power table."
    )
    lines.append("")
    lines.append(
        "| id | lvl | name | range | duration | area | target"
        " | damage (packed) | save | fx | eff |"
    )
    lines.append("|---:|---|---|---:|---|---:|---:|---|---|---|---:|")
    for s in out.spells:
        sid = s["id"] if s["id"] is not None else "-"
        area = str(s["area"])
        if s["area_pl"]:
            area += f"+{s['area_pl']}/lvl"
        lines.append(
            f"| {sid} | {s['level']} | {s['name']} | {s['range']} "
            f"| {fmt_duration(s)} | {area} | {s['target']} "
            f"| {fmt_damage(s)} | {fmt_saves(s)} "
            f"| 0x{s['effect_type']:04x} | {s['effect']} |"
        )
    lines.append("")


def fmt_attack(c: Creature) -> str:
    slots = []
    for k in range(3):
        halves = c.attacks[k]
        dice, sides, bonus = c.damage[k]
        if not halves or not dice or not sides:
            continue
        text = f"{halves // 2}x{dice}d{sides}"
        if bonus:
            text += f"{bonus:+d}"
        slots.append(text)
    return " + ".join(slots) if slots else "-"


def emit_bestiary(out: GameData, lines: list[str]) -> None:
    label = "Shattered Lands" if out.game == "ds1" else "Wake of the Ravager"
    lines.append(f"# Bestiary: Dark Sun: {label}")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    lines.append(
        "Every creature record in the game's object database"
        " (combat + character blocks, docs/reference/object-formats.md section 2)."
        " Attacks are the half-round slots (value/2 per round) with"
        " their damage dice. THAC0 is a stored byte in both games"
        " (DS1 combat+31, DS2 combat+22; DS2's was located by the"
        " wave-2 engine read). Alignment uses the confirmed enum"
        " (1 LG .. 9 CE, 0 unlisted). special attacks are decoded"
        " engine enums (port-digs-2026-10-06.md 7): DS1 combat+22 is"
        " the low byte of a word indexing DSUN.EXE's"
        " capability-bitmask table (11 probe specials at 25% per"
        " round, named via the power table; +23 is that word's high"
        " byte, never read separately); DS2 combat+14 low selects"
        " through ovr29's phase tables with per-enum fire gates and"
        " +15 is a resistance/immunity profile index; per-field"
        " detail and allegiance enums live in object-formats.md. XP is the"
        " charrec value; several DS1 rows carry filler values."
    )
    lines.append("")
    lines.append(
        "| id | name | hp | psp | AC | MV | HD | THAC0 | attacks x damage"
        " | MR% | XP | align | saves | stats |"
    )
    lines.append("|---:|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|---|---|")
    for c in sorted(out.creatures, key=lambda c: c.obj_id):
        thac0 = str(c.thac0) if c.thac0 is not None else "-"
        align = (
            ALIGNMENT_NAMES[c.alignment]
            if c.alignment < len(ALIGNMENT_NAMES)
            else str(c.alignment)
        )
        lines.append(
            f"| {c.obj_id} | {c.name} | {c.hp} | {c.psp} | {c.ac} | {c.move}"
            f" | {c.level[0]} | {thac0} | {fmt_attack(c)} | {c.magic_res}"
            f" | {c.xp} | {align} | {'/'.join(str(v) for v in c.saves)}"
            f" | {'/'.join(str(v) for v in c.stats)} |"
        )
    lines.append("")
    if out.minis:
        lines.append("## Named non-combat entities (mini records)")
        lines.append("")
        lines.append("| id | name | priority |")
        lines.append("|---:|---|---:|")
        for m in sorted(out.minis, key=lambda m: m.obj_id):
            lines.append(f"| {m.obj_id} | {m.name} | {m.priority} |")
        lines.append("")
    if out.monr:
        lines.append("## MONR random-encounter table (RESOURCE id 1)")
        lines.append("")
        if out.game == "ds2":
            lines.append(
                "DS2's MONR is stale DS1 carryover"
                " (docs/reference/object-formats.md section 7); rows reference DS1"
                " region and creature ids."
            )
            lines.append("")
        lines.append("| region | creature id (weight) |")
        lines.append("|---:|---|")
        for region, entries in out.monr:
            cells = ", ".join(f"{cid} ({w})" for cid, w in entries if cid)
            lines.append(f"| {region} | {cells} |")
        lines.append("")


def emit_items(out: GameData, lines: list[str]) -> None:
    label = "Shattered Lands" if out.game == "ds1" else "Wake of the Ravager"
    lines.append(f"# Item catalogue: Dark Sun: {label}")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    lines.append(
        "Every type-1 object in the game's object database. Value is"
        " ceramic (9999/65000 = quest/priceless sentinels). Dice and"
        " to-hit come from the base-stat tables (DS1 IT1R; DS2 15-byte"
        " templates); doors and containers appear alongside gear by"
        " design (they are item records)."
    )
    lines.append("")
    lines.append(
        "| id | name | qty | value | dmg | AC | wgt | mat | slot"
        " | legal | charges | BMP |"
    )
    lines.append("|---:|---|---:|---:|---|---:|---:|---|---|---|---:|---:|")
    for iid in sorted(out.items):
        item = out.items[iid]
        st = item.stats
        if st and st.sides:
            dmg = f"{st.dice}d{st.sides}{st.mod:+d}"
            ac = f"{st.base_ac:+d}" if st.base_ac else "-"
        elif st and st.base_ac:
            dmg = f"AC {st.base_ac:+d}"
            ac = "-"
        else:
            dmg = "-"
            ac = "-"
        weight = str(st.weight) if st else "-"
        material = str(st.material) if st else "-"
        slot = str(st.slot) if st else "-"
        legal = f"0x{st.legal_class:04x}" if st else "-"
        value = (
            f"{item.value} (special)"
            if item.value in (NULL16, 65000)
            else str(item.value)
        )
        charges = str(item.charges) if item.charges else "-"
        lines.append(
            f"| {iid} | {out.item_names.get(iid, '')} | {item.quantity}"
            f" | {value} | {dmg} | {ac} | {weight} | {material} | {slot}"
            f" | {legal} | {charges} | {item.sprite_bmp} |"
        )
    lines.append("")


# Both engines mask the material byte with 0x0F and skip the name when 0x40
# is set (DS1 DSUN.EXE file 0x6E22A..0x6E276).
MATERIAL_NAMES = ("wooden", "bone", "stone", "obsidian", "metal", "leather")


def material_name(byte: int) -> str:
    low = byte & 0x0F
    if byte & 0x40 or low >= len(MATERIAL_NAMES):
        return "none"
    return MATERIAL_NAMES[low]


def parse_transfer(data: bytes) -> list[tuple[int, int]]:
    if len(data) % 4:
        raise ValueError(f"ITEMS.BIN: {len(data)} bytes is not a list of u16 pairs")
    return list(struct.iter_unpack("<HH", data))


def _dice(st: ItemStats) -> str:
    return f"{st.dice}d{st.sides}{st.mod:+d}"


def _transfer_changes(a: Item, b: Item | None) -> list[str]:
    if b is None or a.stats is None or b.stats is None:
        return ["no DS2 record"]
    changes = []
    if material_name(a.stats.material) != material_name(b.stats.material):
        changes.append("material")
    if (_dice(a.stats), a.stats.dmg_type) != (_dice(b.stats), b.stats.dmg_type):
        changes.append("damage")
    if a.plus != b.plus:
        changes.append("plus")
    return changes


def emit_transfer(
    ds1: GameData, ds2: GameData, pairs: list[tuple[int, int]], lines: list[str]
) -> None:
    rows = []
    counts = {"material": 0, "damage": 0, "plus": 0, "no DS2 record": 0}
    to_other = 0
    for old_id, new_id in pairs:
        a = ds1.items.get(old_id)
        if a is None or a.stats is None or not a.stats.sides:
            continue
        b = ds2.items.get(new_id)
        changes = _transfer_changes(a, b)
        for change in changes:
            counts[change] += 1
        left = (
            f"| {old_id} | {ds1.item_names.get(old_id, '')} | {a.stats.material}"
            f" {material_name(a.stats.material)} | {_dice(a.stats)}"
            f" 0x{a.stats.dmg_type:02x} | {a.plus} | {a.power or '-'}"
        )
        if b is None or b.stats is None:
            right = f" | {new_id} | - | - | - | - | -"
        else:
            if "material" in changes and material_name(b.stats.material) != "none":
                to_other += 1
            right = (
                f" | {new_id} | {ds2.item_names.get(new_id, '')}"
                f" | {b.stats.material} {material_name(b.stats.material)}"
                f" | {_dice(b.stats)} 0x{b.stats.dmg_type:02x} | {b.plus}"
                f" | {b.power or '-'}"
            )
        rows.append(f"{left}{right} | {', '.join(changes) or '-'} |")
    lines += [
        "# Weapon transfer: Shattered Lands to Wake of the Ravager",
        "",
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->",
        "",
        f"`ITEMS.BIN` holds {len(pairs)} pairs of item ids. This lists every pair"
        " whose DS1 item deals damage, with both records side by side.",
        "",
        "- **material**: the raw byte, then the name the engines show. The low"
        " four bits pick the name; 0x40 means none. The other bits differ"
        " between the games, so compare names, not bytes.",
        "- **damage**: dice, then the damage-type byte.",
        "- **plus**: the enchantment on the item record.",
        "- **power**: the item's power id. The two games number powers"
        " differently. In DS2, 320 to 325 add to STR, DEX, CON, INT, WIS or"
        " CHA, and 327 to the move"
        " ([details](../reference/object-formats.md#44-ds1-to-ds2-import-table)).",
        "- **changed**: material name, damage or plus differs. Item names and"
        " powers are not compared.",
        "",
        f"{len(rows)} weapons: {counts['material']} change material"
        f" ({to_other} to another named material,"
        f" {counts['material'] - to_other} to none), {counts['damage']} change"
        f" damage, {counts['plus']} change plus, and"
        f" {counts['no DS2 record']} point at an id with no DS2 item record.",
        "",
        "| DS1 | name | material | damage | plus | power"
        " | DS2 | name | material | damage | plus | power | changed |",
        "|---:|---|---|---|---:|---:|---:|---|---|---|---:|---:|---|",
        *rows,
        "",
    ]


# --------------------------------------------------------------------------
# Inventory and world-dump emission


def _entry_name(out: GameData, e: InvEntry) -> str:
    if out.game == "ds1":
        if 0 <= e.name_idx < len(out.name_pool):
            return out.name_pool[e.name_idx]
    else:
        if 1 <= e.name_idx <= len(out.name_pool):
            return out.name_pool[e.name_idx - 1]
    return ""


def _list_label(game: str, frm: int) -> str:
    if game == "ds2":
        return {17: "readied", 16: "worn", 4: "pack/stock"}.get(frm, f"list{frm}")
    return "inventory"


def _emit_inventory_doc(out: GameData, lines: list[str], kind: str) -> None:
    label = "Shattered Lands" if out.game == "ds1" else "Wake of the Ravager"
    title = "Container contents" if kind == "container" else "Creature inventories"
    lines.append(f"# {title}: Dark Sun: {label}")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    if out.game == "ds2":
        lines.append(
            "List kinds (the la=2 block's from value): readied ="
            " weapons and ammo, worn = armor slots in template order,"
            " pack/stock = everything else; shop stock is a shopkeeper"
            " creature's pack list. DS1 ships one undifferentiated list"
            " per owner. Encoding: docs/reference/object-formats.md section 1."
        )
    else:
        lines.append(
            "DS1 ships one undifferentiated inventory list per owner"
            " (the la=2 block starts it and carries the first item;"
            " la=4 blocks chain the rest). Encoding:"
            " docs/reference/object-formats.md section 1."
        )
    lines.append("")
    lines.append(
        "| owner | name | list | item id | item name | qty | value | charges |"
    )
    lines.append("|---:|---|---|---:|---|---:|---:|---:|")
    creature_names = {c.obj_id: c.name for c in out.creatures}
    for oid in sorted(out.inventories):
        inv = out.inventories[oid]
        if inv.owner_kind != kind:
            continue
        owner = (
            creature_names.get(oid, "")
            if kind == "creature"
            else out.item_names.get(oid, "")
        )
        for frm, entries in inv.lists:
            lab = _list_label(out.game, frm)
            for e in entries:
                qty = e.quantity if e.quantity else 1
                lines.append(
                    f"| {oid} | {owner} | {lab} | {e.item_id} "
                    f"| {_entry_name(out, e)} | {qty} | {e.value} "
                    f"| {e.charges or '-'} |"
                )
    lines.append("")


def emit_containers(out: GameData, lines: list[str]) -> None:
    _emit_inventory_doc(out, lines, "container")


def emit_creature_inventories(out: GameData, lines: list[str]) -> None:
    _emit_inventory_doc(out, lines, "creature")


def emit_world(out: GameData, lines: list[str]) -> None:
    label = "Shattered Lands" if out.game == "ds1" else "Wake of the Ravager"
    lines.append(f"# World dump: Dark Sun: {label}")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    lines.append(
        "Every region's entity placements (ETAB), passability summary"
        "(GMAP), and trigger registrations (the region's MAS chunk,"
        " decoded via gpl-disasm --json). Record layouts and the full"
        " grid byte semantics: docs/reference/region-formats.md; the grids"
        " themselves regenerate from the game files via this script."
        " Coordinates are pixels on the 2048x1568 grid; tile = px // 16."
        " Sprites are OJFF-only decorations labelled by their BMP."
    )
    lines.append("")
    for r in out.regions:
        kinds = [p["kind"] for p in r.placements]
        lines.append(f"## Region {r.region_id}: {r.name or '(unnamed)'} ({r.file})")
        lines.append("")
        g = r.grid
        lines.append(
            f"{len(r.placements)} placements"
            f" ({kinds.count('creature')} creatures,"
            f" {kinds.count('item')} items/props,"
            f" {kinds.count('mini')} minis,"
            f" {kinds.count('sprite')} sprites);"
            f" {r.tile_count} tiles;"
            f" walkable {g['walkable']}/{g['tiles']}"
            f" (blocked {g['blocked']}, los-only {g['los_only']}"
            f", wall-indexed {g['wall_indexed']});"
            f" {len(r.triggers)} triggers ({r.trigger_source})."
        )
        lines.append("")
        lines.append("### placements")
        lines.append("")
        lines.append("| x | y | tile | id | kind | name | prio | flags |")
        lines.append("|---:|---:|---|---:|---|---|---:|---:|")
        for p in r.placements:
            lines.append(
                f"| {p['x']} | {p['y']} | {p['tile'][0]},{p['tile'][1]} "
                f"| {p['oid']} | {p['kind']} | {p['name']} "
                f"| {p['prio']} | 0x{p['flags']:02x} |"
            )
        lines.append("")
        if r.triggers:
            lines.append("### triggers")
            lines.append("")
            lines.append("| kind | objects | target chunk@offset | raw operands |")
            lines.append("|---|---|---|---|")
            for t in r.triggers:
                tgt = ", ".join(
                    f"{t['target'][i + 1]}@{t['target'][i]}"
                    for i in range(0, len(t["target"]) - 1, 2)
                )
                objs = ", ".join(str(v) for v in t["objects"])
                raw = ", ".join(str(v) for v in t["values"])
                lines.append(f"| {t['kind']} | {objs} | {tgt} | {raw} |")
            lines.append("")


# --------------------------------------------------------------------------
# DS1 world graph: which trigger moves the party to which region

PARTY = 32766  # the "whole party" selector of `gpl tport` (docs/reference/gpl-vm.md)
MAP_W, MAP_H = 128, 98
# opcode -> (label, operand index of the handler offset; the file follows it)
HANDLERS = {
    27: ("in sight", 0),
    28: ("out of sight", 0),
    101: ("attack", 0),
    102: ("look", 0),
    104: ("walk", 2),
    105: ("door", 2),
    106: ("walk", 4),
    107: ("door", 4),
    108: ("pick up", 0),
    109: ("use", 0),
    110: ("talk", 0),
    111: ("no orders", 0),
    112: ("use with", 2),
}


GAME_KINDS = ("gflag", "gnum", "gbignum")  # what the game remembers
# opcodes that write a variable -> which operand it is
ASSIGNS = {0x16: 1, 0x03: 0, 0x06: 0} | dict.fromkeys(range(0x7A, 0x80), 0)


def variables(node: object) -> set[tuple[str, int]]:
    """Every variable inside an operand."""
    if isinstance(node, dict):
        found = {(node["var_kind"], node["id"])} if "var_kind" in node else set()
        return found.union(*map(variables, node.values()))
    return set().union(*map(variables, node)) if isinstance(node, list) else set()


@dataclass
class Script:
    """One GPL or MAS chunk: instructions in order, and by offset."""

    code: dict[int, dict]
    # offsets of the tests that the game's flags and numbers decide
    story: set[int] = field(init=False, default_factory=set)

    def __post_init__(self) -> None:
        reads: dict[int, set] = {}  # test -> the variables it looks at
        ends: dict[int, int] = {}  # test -> the end of the code it guards
        writes: list[tuple[int, tuple, set]] = []  # offset, variable, its sources
        tested: set = set()
        compared: list[set] = []
        for at, ins in self.code.items():
            op, params = ins["opcode"], ins["params"]
            if op == 0x18:  # load accum, for the next `gpl if`
                tested = variables(params)
            elif op == 0x17:  # compare, for each `gpl ifcompare` up to
                compared.append(variables(params))
            elif op == 0x61 and compared:  # its cmpend
                compared.pop()
            elif op in (0x3E, 0x27):
                reads[at] = tested | variables(params)
                if op == 0x27 and compared:
                    reads[at] = compared[-1] | variables(params)
                to = literal(params[-1]) or 0
                skip = self.code.get(to, ins)
                past_else = skip["opcode"] == 0x3F and literal(skip["params"][0])
                ends[at] = past_else or to
            elif op in ASSIGNS and variable(params[ASSIGNS[op]]):
                to = variable(params[ASSIGNS[op]])
                writes.append((at, to, variables(params) - {to}))
        # A script variable counts too once such a flag is copied into it
        # or decides whether it is set.
        decided: set = set()
        grown = True
        while grown:
            self.story = {
                at
                for at, seen in reads.items()
                if seen & decided or any(kind in GAME_KINDS for kind, _ in seen)
            }
            more = {
                to
                for at, to, sources in writes
                if sources & decided
                or any(kind in GAME_KINDS for kind, _ in sources)
                or any(test < at < ends[test] for test in self.story)
            }
            grown = not more <= decided
            decided |= more

    def after_else(self, offset: int) -> int:
        """A false test lands on the `gpl else`; its body starts behind it."""
        ins = self.code.get(offset)
        if ins and ins["opcode"] == 0x3F:
            return offset + ins["length"]
        return offset


@dataclass(frozen=True)
class Exit:
    region: int
    how: str
    where: tuple  # operands of the trigger that name its place or object
    registered: str
    handler: str
    dests: tuple[tuple, ...]  # (region, x, y); None where not a fixed number
    certain: frozenset  # the dests that no test on the way can prevent


def read_scripts(disasm: Path, gpldata: Path) -> dict[str, Script]:
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [str(disasm), "--all", "--json", "-o", tmp, "--", str(gpldata)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise ValueError(f"gpl-disasm: {proc.stderr.strip()[:200]}")
        return {
            path.stem: Script(
                {i["offset"]: i for i in json.loads(path.read_text())["instructions"]}
            )
            for path in Path(tmp).glob("*.json")
        }


def literal(param: list[dict]) -> int | None:
    if len(param) == 1 and param[0]["kind"].startswith("immediate"):
        return param[0].get("value")
    return None


def variable(param: list[dict]) -> tuple[str, int] | None:
    if len(param) == 1 and param[0]["kind"] == "variable":
        return param[0]["var_kind"], param[0]["id"]
    return None


def is_party_move(ins: dict) -> bool:
    return ins["opcode"] == 0x5E and literal(ins["params"][0]) == PARTY


def walk_script(
    scripts: dict[str, Script], chunk: str, offset: int, tracked: set
) -> tuple[set, set, set]:
    """Follow every path from `chunk`@`offset`, through calls and both
    sides of each test. Returns the party moves met, as (chunk, offset,
    (region, x, y)), the triggers registered on the way, and which of
    those destinations and triggers no game flag or number can prevent.
    Numbers loaded into the `tracked` variables are carried along each
    path."""
    moves: set = set()
    triggers: set = set()
    start = (chunk, offset, (), ())
    after: dict[tuple, list[tuple]] = {}  # state -> the next ones, if any
    met: dict[tuple, tuple] = {}  # state -> its destination or trigger
    todo = [start]
    while todo:
        state = todo.pop()
        if state in after:
            continue
        after[state] = []
        if len(after) > 1_000_000:
            raise ValueError(f"{chunk}@0x{offset:04X}: too many paths")
        name, at, calls, env = state
        script = scripts.get(name)
        ins = script.code.get(at) if script else None
        if ins is None:
            raise ValueError(f"no instruction at {name}@{at}")
        op, params, nxt = ins["opcode"], ins["params"], at + ins["length"]
        if op in (0x15, 0x19):  # local ret, global ret
            if calls:
                after[state] = [(*calls[-1], calls[:-1], env)]
                todo += after[state]
            continue
        if op == 0x31:  # exit gpl
            continue
        if op in (0x13, 0x14):  # local sub, global sub
            entry = literal(params[0])
            other = literal(params[1]) if op == 0x14 else None
            to = (name if op == 0x13 else f"GPL-{other}", entry)
            known = entry is not None and (op == 0x13 or other is not None)
            # Skip a call computed at run time, and one we are inside of.
            if known and (name, nxt) not in calls:
                after[state] = [(*to, (*calls, (name, nxt)), env)]
                todo += after[state]
                continue
        targets = [nxt]
        if op in (0x12, 0x3F, 0x64):  # jump, else, wend
            targets = [literal(params[0])]
        elif op in (0x3E, 0x63):  # if, while
            targets.append(script.after_else(literal(params[0])))
        elif op == 0x27:  # ifcompare
            targets.append(script.after_else(literal(params[1])))
        elif op == 0x48:  # menu: title, then text, target, flag per choice
            targets += [literal(p) for p in params[2::3]]
        elif op == 0x16 and variable(params[1]) in tracked:
            known = dict(env)
            known[variable(params[1])] = literal(params[0])
            env = tuple(sorted(known.items()))
        elif is_party_move(ins):
            known = dict(env)
            dest = tuple(
                literal(p) if variable(p) is None else known.get(variable(p))
                for p in params[1:4]
            )
            moves.add((name, at, dest))
            met[state] = dest
        elif op in HANDLERS:
            triggers.add((name, at))
            met[state] = (name, at)
        after[state] = [(name, t, calls, env) for t in targets if t is not None]
        todo += after[state]

    before: dict[tuple, list[tuple]] = {}
    for state, following in after.items():
        for nxt in following:
            before.setdefault(nxt, []).append(state)

    def certain(thing: tuple) -> bool:
        """Both sides of a story test have to lead to `thing`. At any other
        branch, one does: the player can take it."""
        todo = [state for state, what in met.items() if what == thing]
        good = set(todo)
        while todo:
            for state in before.get(todo.pop(), ()):
                need = all if state[1] in scripts[state[0]].story else any
                if state not in good and need(to in good for to in after[state]):
                    good.add(state)
                    todo.append(state)
        return start in good

    return moves, triggers, {thing for thing in set(met.values()) if certain(thing)}


def world_graph(scripts: dict[str, Script]) -> tuple[list[Exit], int, int]:
    """Every way out of each region: start at its MAS script and follow
    each trigger it registers, and each one those handlers register.
    Also returns how many party moves exist and how many were reached.

    A destination is certain if no flag or number of the game can keep
    the MAS script from registering the trigger, or the handler from
    going there. A trigger that only another handler registers needs
    something to happen first, so its destinations are not certain."""
    party = {
        (name, ins["offset"]): ins
        for name, script in scripts.items()
        for ins in script.code.values()
        if is_party_move(ins)
    }
    tracked = {variable(p) for i in party.values() for p in i["params"][1:4]} - {None}
    walked: dict[tuple, tuple[set, set, set]] = {}
    exits = []
    reached = set()
    for region in sorted(int(n[4:]) for n in scripts if n.startswith("MAS-")):
        entry = (f"MAS-{region}", 0)
        walked[entry] = walk_script(scripts, *entry, tracked)
        _, triggers, certain = walked[entry]
        armed = {f"{name}@0x{at:04X}" for name, at in triggers & certain}
        armed.add(f"MAS-{region}@0x0000")
        todo = [("on entry", (), f"MAS-{region}@0x0000", *entry)]
        done = set()
        while todo:
            entry = todo.pop()
            if entry in done:
                continue
            done.add(entry)
            how, where, registered, chunk, offset = entry
            if (chunk, offset) not in walked:
                walked[chunk, offset] = walk_script(scripts, chunk, offset, tracked)
            moves, triggers, certain = walked[chunk, offset]
            reached |= {m[:2] for m in moves}
            dests = {m[2] for m in moves}
            if any(d[0] != region for d in dests):
                handler = f"{chunk}@0x{offset:04X}"
                order = tuple(sorted(dests, key=lambda d: [v or 0 for v in d]))
                sure = frozenset(dests & certain if registered in armed else ())
                exits.append(Exit(region, how, where, registered, handler, order, sure))
            for name, at in triggers:
                ins = scripts[name].code[at]
                label, slot = HANDLERS[ins["opcode"]]
                values = [literal(p) for p in ins["params"]]
                start, file = values[slot], values[slot + 1]
                if not file or start is None:
                    continue  # file 0 clears the trigger
                place = tuple(values[:slot]) if slot else tuple(values[2:3])
                todo.append((label, place, f"{name}@0x{at:04X}", f"GPL-{file}", start))
    exits.sort(key=lambda e: (e.region, e.how != "walk", e.registered, e.handler))
    return exits, len(party), len(reached)


def exits_json(exits: list[Exit]) -> str:
    """The graph for other tools (atlas): one record per way out. A
    destination is conditional if it can depend on the story."""
    return json.dumps(
        [
            {
                "region": e.region,
                "how": e.how,
                "where": e.where,
                "side": exit_side(e.where) if e.how == "walk" else None,
                "registered": e.registered,
                "handler": e.handler,
                "destinations": [
                    {"region": r, "x": x, "y": y, "conditional": d not in e.certain}
                    for d in e.dests
                    for r, x, y in [d]
                ],
            }
            for e in exits
        ],
        indent=1,
    )


def exit_side(box: tuple) -> str:
    """The map edge a walk trigger lies nearest to."""
    x, y, w, h = (*box, 1, 1)[:4]
    gaps = {"W": x, "N": y, "E": MAP_W - x - w, "S": MAP_H - y - h}
    return min(gaps, key=lambda side: gaps[side])


def emit_world_graph(
    out: GameData, exits: list[Exit], found: int, reached: int, lines: list[str]
) -> None:
    walks = [e for e in exits if e.how == "walk"]
    others = [e for e in exits if e.how != "walk"]
    lines.append("# World graph: Dark Sun: Shattered Lands")
    lines.append("")
    lines.append(
        "<!-- machine-generated by tools/gff-edit/scripts/"
        "extract-catalogue.py; do not edit -->"
    )
    lines.append("")
    lines += [
        "Which region leads to which, and what the player does to get there.",
        "It is read from the scripts: from each region's `MAS` chunk we follow",
        "every trigger it registers, every call and both sides of every test, and",
        "note each `gpl tport` that moves the whole party (first operand 32766).",
        "",
        "- A way out can depend on the story. The graph says that a script can take",
        "  it, not when.",
        "- **Not checked in the running game.**",
        "- Boxes are `x,y wxh` in tiles; destinations are `region:x,y`. The side is",
        "  the map edge the box lies nearest to.",
        "- Region 99 stands for `MAS 99`, the script that runs in every region.",
        "",
    ]

    def name(oid: int | None) -> str:
        if oid is None:
            return "(set by the script)"
        known = next((c.name for c in out.creatures if c.obj_id == -oid), "")
        known = known or out.item_names.get(-oid, "")
        return f"{oid} {known}".rstrip()

    def tiles(e: Exit) -> str:
        return "; ".join(
            f"{r}:{x},{y}"
            if None not in (r, x, y)
            else f"{r or '?'}:(set by the script)"
            for r, x, y in e.dests
        )

    links: dict[tuple[int, int], set[str]] = {}
    for e in exits:
        for region, _, _ in e.dests:
            if region not in (None, e.region):
                how = f"walk {exit_side(e.where)}" if e.how == "walk" else e.how
                links.setdefault((e.region, region), set()).add(how)
    lines += ["## Connections", ""]
    lines += ["| From | To | How | Way back |", "|---:|---:|---|---|"]
    for (a, b), hows in sorted(links.items()):
        back = "yes" if (b, a) in links else "no"
        lines.append(f"| {a} | {b} | {', '.join(sorted(hows))} | {back} |")
    lines += ["", "## Walking out", ""]
    lines += [
        "| Region | Box | Side | Registered at | Handler | Leads to |",
        "|---:|---|---|---|---|---|",
    ]
    for e in walks:
        x, y, w, h = (*e.where, 1, 1)[:4]
        lines.append(
            f"| {e.region} | {x},{y} {w}x{h} | {exit_side(e.where)} "
            f"| {e.registered} | {e.handler} | {tiles(e)} |"
        )
    lines += ["", "## Other ways out", ""]
    lines += [
        "| Region | How | Object | Registered at | Handler | Leads to |",
        "|---:|---|---|---|---|---|",
    ]
    for e in others:
        what = ", ".join(name(v) for v in e.where)
        lines.append(
            f"| {e.region} | {e.how} | {what} | {e.registered} "
            f"| {e.handler} | {tiles(e)} |"
        )
    lines.append("")
    # The walk count is Preserver Engine's two tables, 52 + 38 rows.
    n = len({(e.region, e.registered) for e in walks})
    out.checks.append(
        ("party moves reached", found == reached == 140, f"{reached}/{found}")
    )
    out.checks.append(("walking exits", n == 90, f"{n}/90"))


def graph_failures() -> list[tuple[str, bool, str]]:
    """A made-up region script: a walk exit whose handler branches, calls a
    routine that takes the destination from variables, and arms a second
    trigger."""

    def num(v: int) -> list[dict]:
        return [{"kind": "immediate14", "value": v}]

    def var(i: int) -> list[dict]:
        return [{"kind": "variable", "var_kind": "lnum", "id": i}]

    def script(*rows: tuple) -> Script:
        return Script(
            {
                at: {"offset": at, "length": 1, "opcode": op, "params": list(params)}
                for at, (op, *params) in enumerate(rows)
            }
        )

    scripts = {
        "MAS-2": script(
            (0x6A, num(1), num(90), num(1), num(3), num(0), num(80), num(0)), (0x31,)
        ),
        "GPL-80": script(
            (0x3E, num(4)),
            (0x16, num(7), var(0)),
            (0x13, num(8)),
            (0x3F, num(6)),
            (0x3F, num(6)),
            (0x6D, num(11), num(80), num(-5)),
            (0x31,),
            (0x31,),
            (0x5E, num(PARTY), var(0), num(3), num(4), num(0)),
            (0x5E, num(PARTY), num(2), num(9), num(9), num(0)),
            (0x15,),
            (0x5E, num(PARTY), num(6), num(1), var(1), num(0)),
            (0x31,),
        ),
    }
    exits, found, reached = world_graph(scripts)
    want = [
        Exit(
            2,
            "walk",
            (1, 90, 1, 3),
            "MAS-2@0x0000",
            "GPL-80@0x0000",
            ((2, 9, 9), (7, 3, 4)),
            frozenset({(2, 9, 9), (7, 3, 4)}),
        ),
        Exit(
            2,
            "use",
            (-5,),
            "GPL-80@0x0005",
            "GPL-80@0x000B",
            ((6, 1, None),),
            frozenset(),
        ),
    ]
    # Region 4 walks out three ways: past a question to the player, past a
    # script variable that a game flag decides, and by a trigger that is only
    # registered past a test of that flag. MAS 99 always leads to region 4. The
    # flag is tested once by `gpl if` and once by `gpl ifcompare`.
    flag = [{"kind": "variable", "var_kind": "gflag", "id": 9}]
    answer = [{"kind": "ret_val", "inner": {"params": [var(2)]}}]
    way_out = {
        "MAS-4": script(
            (0x6A, num(1), num(2), num(3), num(4), num(0), num(70), num(0)),
            (0x6A, num(5), num(2), num(3), num(4), num(4), num(70), num(0)),
            (0x17, flag),
            (0x27, num(1), num(5)),
            (0x6A, num(9), num(2), num(3), num(4), num(0), num(70), num(0)),
            (0x61,),
            (0x31,),
        ),
        "MAS-99": script((0x5E, num(PARTY), num(4), num(1), num(1), num(0)), (0x31,)),
        "GPL-70": script(
            (0x18, answer),
            (0x3E, num(3)),
            (0x5E, num(PARTY), num(5), num(8), num(9), num(0)),
            (0x31,),
            (0x18, flag),
            (0x3E, num(7)),
            (0x16, num(1), var(1)),
            (0x18, var(1)),
            (0x3E, num(10)),
            (0x5E, num(PARTY), num(6), num(8), num(9), num(0)),
            (0x31,),
        ),
    }
    told = [
        (e["region"], e["how"], e["side"], e["registered"][-6:])
        + tuple(tuple(d.values()) for d in e["destinations"])
        for e in json.loads(exits_json(world_graph(way_out)[0]))
    ]
    want_told = [
        (4, "walk", "W", "0x0000", (5, 8, 9, False)),
        (4, "walk", "N", "0x0001", (6, 8, 9, True)),
        (4, "walk", "N", "0x0004", (5, 8, 9, True)),
        (99, "on entry", None, "0x0000", (4, 1, 1, False)),
    ]
    # Calls whose chunk or entry is computed at run time are stepped over.
    called = {
        "GPL-1": script(
            (0x13, var(1)),
            (0x14, var(1), num(2)),
            (0x14, num(0), var(1)),
            (0x14, num(0), num(2)),
            (0x31,),
        ),
        "GPL-2": script((0x5E, num(PARTY), num(5), num(8), num(9), num(0)), (0x19,)),
    }
    moves = [move[:2] for move in walk_script(called, "GPL-1", 0, set())[0]]
    sides = [
        exit_side(b) for b in ((1, 90, 1, 3), (46, 1, 6, 1), (126, 80), (9, 95, 9, 1))
    ]
    return [
        ("world graph", exits == want and found == reached == 3, f"{exits}"),
        ("conditional exits", told == want_told, f"{told}"),
        ("computed calls", moves == [("GPL-2", 0)], f"{moves}"),
        ("exit sides", sides == ["W", "N", "E", "S"], f"{sides}"),
    ]


# --------------------------------------------------------------------------
# Selftest (synthetic fixtures; live anchors run inside the extractors)


def gff_failures() -> list[tuple[str, bool, str]]:
    """A damaged container is refused with a ValueError, wherever it is cut."""
    # One plain chunk (NAME:5) and one segmented one (TEXT:3), both "hi".
    table = struct.pack("<III", 1, 28, 2)
    toc = struct.pack("<IIH", 8, 0, 3)
    toc += b"NAME" + struct.pack("<iIII", 1, 5, 28, 2)
    toc += b"GFFI" + struct.pack("<iIII", 1, 1, 30, len(table))
    toc += b"TEXT" + struct.pack("<IiiIii", 0x80000001, 1, 0, 1, 3, 1)
    head = struct.pack("<4sIIIIII", b"GFFI", 0x30000, 28, 42, len(toc), 0, 1)
    whole = head + b"hi" + table + toc

    def read(data: bytes) -> list:
        gff = parse_gff_bytes(data)
        return resolve_type(gff, "NAME") + resolve_type(gff, "TEXT")

    chunks = read(whole)
    failures = [("GFF chunks", chunks == [(5, b"hi"), (3, b"hi")], f"{chunks}")]
    damaged = [whole[:n] for n in range(len(whole))]
    # The segmented chunk's offset, the table's count, and the table index.
    for at, value in (
        (34, 1 << 30),
        (30, 9),
        (len(whole) - 16, -1),
        (len(whole) - 4, -1),
    ):
        damaged.append(whole[:at] + struct.pack("<i", value) + whole[at + 4 :])
    accepted = []
    for i, data in enumerate(damaged):
        try:
            read(data)
        except (ValueError, struct.error):
            continue
        accepted.append(i)
    detail = f"{len(damaged)} damaged containers, accepted: {accepted}"
    failures.append(("GFF damage", not accepted, detail))
    return failures


def main_failures() -> list[tuple[str, bool, str]]:
    """What `main` writes, and when it refuses, with stand-in extractors."""
    calls: dict[str, bool] = {}

    def extract(game: str):
        def run(_games: Path) -> GameData:
            data = GameData(game)
            data.checks.append(("made up", calls["anchor"], "stand-in"))
            return data

        return run

    stand_ins = {
        "extract_ds1": extract("ds1"),
        "extract_ds2": extract("ds2"),
        "extract_world": lambda *_: [],
        "locate_gpl_disasm": lambda _: None,
    }
    real = {name: globals()[name] for name in stand_ins}
    results = []
    globals().update(stand_ins)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for game, other, marker in (
                ("ds1", "ds2", "SEGOBJEX.GFF"),
                ("ds2", "ds1", "OBJEX.GFF"),
            ):
                games = Path(tmp, f"only-{game}")
                (games / game).mkdir(parents=True)
                (games / game / marker).touch()
                out = Path(tmp, f"out-{game}", "new")
                for anchor, selected, want, written in (
                    (True, other, 3, False),
                    (True, "both", 3, False),
                    (False, game, 2, False),
                    (True, game, 0, True),
                ):
                    calls["anchor"] = anchor
                    argv = ["--games", str(games), "--out", str(out)]
                    said = io.StringIO()
                    with redirect_stdout(said), redirect_stderr(said):
                        rc = main([*argv, "--game", selected])
                    ok = rc == want and out.exists() == written
                    label = f"main {selected}, only {game}, anchor {anchor}"
                    results.append((label, ok, f"exit {rc}"))

            def unreadable(_games: Path) -> GameData:
                raise FileNotFoundError(2, "not there", "RESOURCE.GFF")

            globals()["extract_ds1"] = unreadable
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
                games = str(Path(tmp, "only-ds1"))
                rc = main(["--games", games, "--game", "ds1", "--stdout"])
            said = err.getvalue()
            ok = rc == 2 and "RESOURCE.GFF" in said
            results.append(("main, a second file is missing", ok, said.strip()))

            globals()["extract_ds1"] = stand_ins["extract_ds1"]
            program = Path(tmp, "disasm")
            program.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >&2\nexit 1\n')
            program.chmod(0o755)
            try:
                read_scripts(program, Path("-dash.gff"))
                said = ""
            except ValueError as exc:
                said = str(exc)
            ok = said.endswith("--\n-dash.gff")
            results.append(("a file name with a dash", ok, repr(said)))
    finally:
        globals().update(real)
    return results


def selftest() -> int:
    failures = gff_failures() + graph_failures() + main_failures()

    combat = bytearray(58)
    struct.pack_into("<h", combat, 0, 50)
    struct.pack_into("<h", combat, 4, 95)
    struct.pack_into("<h", combat, 6, -405)
    combat[26] = 2
    combat[31] = 11
    combat[34:40] = bytes([10] * 6)
    combat[40:51] = b"Umber Hulk\x00"
    charrec = bytearray(71)
    struct.pack_into("<I", charrec, 0, 4000)
    struct.pack_into("<H", charrec, 8, 50)
    charrec[36] = 8
    header = struct.pack("<bbhhhh", 1, 0, 2, 325, 71, 58)
    header2 = struct.pack("<bbhhhh", 3, 0, 4, 95, 15, 71)
    end = struct.pack("<bbhhhh", -1, 0, 0, 0, 0, 0)
    chain = header + bytes(combat) + header2 + bytes(charrec) + end
    blocks = walk_rdff(chain, 405)
    failures.append(
        (
            "rdff walk",
            len(blocks) == 2 and blocks[-1].load_action == LA_DATA,
            f"{len(blocks)} blocks (END terminates, not returned)",
        )
    )
    c = decode_creature("ds1", 405, blocks[0].payload, blocks[1].payload, 325)
    failures.append(
        (
            "creature decode",
            c.name == "Umber Hulk"
            and c.hp == 50
            and c.ac == 2
            and c.level[0] == 8
            and c.thac0 == 11,
            f"{c.name} hp={c.hp} ac={c.ac} hd={c.level[0]}",
        )
    )

    s = {"dmg": (3 << 11) | (10 << 16)}
    failures.append(("damage 3d10", "3d10" in fmt_damage(s), fmt_damage(s)))
    s2 = {"dmg": 1 | (8 << 8) | (4 << 16)}
    failures.append(("damage 1d4+1", "1d4+1" in fmt_damage(s2), fmt_damage(s2)))
    s3 = {"dmg": 0x00140221}  # Magic Missile: div 2, scale 1, dp 1
    failures.append(
        (
            "damage magic missile",
            "((lvl+1)/2)d4+1" in fmt_damage(s3),
            fmt_damage(s3),
        )
    )
    s4 = {"dmg": 0xA1060120}  # Fireball: div 1, dp 1
    failures.append(("damage fireball", "(1*lvl)d6" in fmt_damage(s4), fmt_damage(s4)))
    s5 = {"dmg": 0xA1030902}  # Burning Hands: div 1, plus 2 (per-level)
    failures.append(
        ("damage burning hands", "1d3+2/lvl" in fmt_damage(s5), fmt_damage(s5))
    )
    s6 = {"dmg": (5 << 5) | (5 << 8) | (6 << 16)}  # Flame Arrow: div 5, dp 5, scale 0
    failures.append(("damage flame arrow", "5d6" in fmt_damage(s6), fmt_damage(s6)))

    def item(game: str, iid: int, mat: int, sides: int, plus: int) -> Item:
        payload = bytearray(23)
        payload[20 if game == "ds1" else 22] = plus
        payload[15 if game == "ds1" else 16] = 7
        out = decode_item(game, iid, bytes(payload), 0, 1)
        out.stats = ItemStats(1, 48, 0, mat, 5, 1, sides, 1 if sides else 0, 0, 0, 0, 0)
        return out

    old = GameData("ds1")
    new = GameData("ds2")
    old.items = {
        1: item("ds1", 1, 0x83, 8, 1),  # obsidian either way: no change
        2: item("ds1", 2, 1, 8, 2),  # bone to obsidian, plus lost
        3: item("ds1", 3, 0x80, 8, 0),  # wooden to none
        4: item("ds1", 4, 1, 8, 0),  # successor missing
        5: item("ds1", 5, 1, 0, 0),  # deals no damage: not listed
    }
    new.items = {
        11: item("ds2", 11, 3, 8, 1),
        12: item("ds2", 12, 3, 6, 0),
        13: item("ds2", 13, 0x40, 8, 0),
    }
    pairs = parse_transfer(struct.pack("<10H", 1, 11, 2, 12, 3, 13, 4, 14, 5, 11))
    listing: list[str] = []
    emit_transfer(old, new, pairs, listing)
    tails = [row.split(" | ")[-1] for row in listing if row[:3] in ("| 1", "| 2")]
    tails += [row.split(" | ")[-1] for row in listing if row[:3] in ("| 3", "| 4")]
    want = ["- |", "material, damage, plus |", "material |", "no DS2 record |"]
    summary = next(row for row in listing if " weapons: " in row)
    failures.append(("weapon transfer rows", tails == want, str(tails)))
    failures.append(
        (
            "weapon transfer counts",
            summary.startswith(
                "4 weapons: 2 change material (1 to another named material, 1 to none),"
                " 1 change damage, 1 change plus, and 1 "
            ),
            summary,
        )
    )
    first = next(row for row in listing if row.startswith("| 1 |"))
    failures.append(("weapon transfer power", first.count("| 7 |") == 2, first))
    try:
        parse_transfer(b"\0" * 6)
        refused = False
    except ValueError:
        refused = True
    failures.append(("weapon transfer length", refused, "a partial pair is refused"))

    for label, ok, detail in failures:
        print(f"{'ok' if ok else 'FAIL'}  {label}: {detail}")
    return 0 if all(ok for _l, ok, _d in failures) else 1


# --------------------------------------------------------------------------


def add_footer(lines: list[str], out: GameData) -> None:
    lines.append("## Extraction verification")
    lines.append("")
    for label, ok, detail in out.checks:
        state = "PASS" if ok else "FAIL"
        lines.append(f"- {state}: {label} ({detail})")
    lines.append("")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--games",
        type=Path,
        default=REPO_ROOT / ".games",
        help="games root (default: .games)",
    )
    ap.add_argument(
        "--out",
        type=Path,
        default=REPO_ROOT / "docs" / "catalogues",
        help="output directory (default: docs/catalogues)",
    )
    ap.add_argument("--game", choices=("ds1", "ds2", "both"), default="both")
    ap.add_argument(
        "--stdout",
        action="store_true",
        help="print catalogues instead of writing files",
    )
    ap.add_argument(
        "--gpl-disasm",
        help="gpl-disasm binary (default: the newer workspace build, then PATH)",
    )
    ap.add_argument(
        "--exits",
        type=Path,
        metavar="GPLDATA.GFF",
        help="print the scripted exits in this DS1 file as JSON, and nothing else",
    )
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.exits:
        disasm = locate_gpl_disasm(args.gpl_disasm)
        if disasm is None:
            print("error: gpl-disasm not found; build it first", file=sys.stderr)
            return 3
        try:
            print(exits_json(world_graph(read_scripts(disasm, args.exits))[0]))
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0

    for game, marker in (("ds1", "SEGOBJEX.GFF"), ("ds2", "OBJEX.GFF")):
        needed = args.games / game / marker
        if args.game in (game, "both") and not needed.is_file():
            print(f"error: game data not found: no {needed}", file=sys.stderr)
            return 3

    games: list[GameData] = []
    games_checked: list[GameData] = []
    docs: dict[str, list[str]] = {}
    disasm = locate_gpl_disasm(args.gpl_disasm)
    for game, extractor in (("ds1", extract_ds1), ("ds2", extract_ds2)):
        if args.game not in (game, "both"):
            continue
        try:
            g = extractor(args.games)
            g.regions = extract_world(game, args.games, g, disasm)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        games.append(g)
        for kind, emitter in (
            ("bestiary", emit_bestiary),
            ("item-catalogue", emit_items),
            ("spell-catalogue", emit_spells),
            ("container-contents", emit_containers),
            ("creature-inventories", emit_creature_inventories),
            ("world-dump", emit_world),
        ):
            lines: list[str] = []
            emitter(g, lines)
            add_footer(lines, g)
            docs[f"{kind}-ds{game[-1]}.md"] = lines
        if game == "ds1" and disasm is not None:
            graph = GameData(
                "ds1", creatures=g.creatures, items=g.items, item_names=g.item_names
            )
            try:
                scripts = read_scripts(disasm, args.games / "ds1" / "GPLDATA.GFF")
                found = world_graph(scripts)
            except (OSError, ValueError) as exc:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            lines = []
            emit_world_graph(graph, *found, lines)
            add_footer(lines, graph)
            docs["world-graph-ds1.md"] = lines
            games_checked.append(graph)

    if len(games) == 2:
        try:
            pairs = parse_transfer((args.games / "ds2" / "ITEMS.BIN").read_bytes())
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        docs["weapon-transfer.md"] = []
        emit_transfer(games[0], games[1], pairs, docs["weapon-transfer.md"])

    failed = False
    for g in games + games_checked:
        for label, ok, detail in g.checks:
            print(f"{'ok' if ok else 'FAIL'}  {g.game} anchor {label}: {detail}")
            failed = failed or not ok
    if failed and not args.stdout:
        print("error: an anchor failed; nothing was written", file=sys.stderr)
        return 2

    if not args.stdout:
        args.out.mkdir(parents=True, exist_ok=True)
    for name, lines in docs.items():
        text = "\n".join(lines) + "\n"
        if args.stdout:
            print(f"===== {name} =====")
            print(text)
        else:
            (args.out / name).write_text(text)
            print(f"wrote {args.out / name}")
    return 2 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
