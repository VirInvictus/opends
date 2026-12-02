#!/usr/bin/env python3
"""Save editor and semantic diff regressions, using synthetic GFFs."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "save-inspect.py"
spec = importlib.util.spec_from_file_location("save_inspect", SCRIPT)
assert spec is not None and spec.loader is not None
save_inspect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(save_inspect)


def check_parse_count(save, dump, out, original, summary):
    for dry_run in (True, False):
        for change in (False, True):
            summary["chunks"][0]["raw_hex"] = "78" if change else "61"
            dump.write_text(json.dumps(summary), encoding="utf-8")
            with patch.object(
                save_inspect, "parse_gff", wraps=save_inspect.parse_gff
            ) as parse:
                report = save_inspect.save_edit(
                    dump, save, out, take_backup=False, dry_run=dry_run
                )
                parse.assert_called_once_with(save)
            expected = [None, None] if dry_run else [change, False]
            assert [row["changed"] for row in report["chunks"]] == expected
            if dry_run:
                assert not out.exists()
            else:
                expected_bytes = (
                    original.replace(b"ab", b"xb", 1) if change else original
                )
                assert out.read_bytes() == expected_bytes
    assert save.read_bytes() == original


def check_backup_collision(save, dump, original, summary):
    stamp = 1_700_000_000_100_000_000
    os.utime(save, ns=(stamp, stamp))
    summary["chunks"][0]["raw_hex"] = "78"
    dump.write_text(json.dumps(summary), encoding="utf-8")
    first = save_inspect.save_edit(dump, save, None, take_backup=True, dry_run=False)
    first_backup = Path(first["backup"])
    intermediate = save.read_bytes()
    assert first_backup.read_bytes() == original

    stamp += 800_000_000
    os.utime(save, ns=(stamp, stamp))
    summary["chunks"][0]["raw_hex"] = "79"
    dump.write_text(json.dumps(summary), encoding="utf-8")
    second = save_inspect.save_edit(dump, save, None, take_backup=True, dry_run=False)
    second_backup = Path(second["backup"])
    assert second_backup != first_backup, "same-second edit reused the first backup"
    assert first_backup.read_bytes() == original
    assert second_backup.read_bytes() == intermediate
    assert save.read_bytes() == original.replace(b"ab", b"yb", 1)


def check_game_specific_save_annotations(before, after):
    header = {"header": {"version": 0x30000, "file_flags": 0, "data0": 0}}
    before.write_bytes(
        save_inspect.write_gff(header, [("SAVE", n, bytes(64)) for n in (1, 7, 8)])
    )
    offsets = {1: 33, 7: 22, 8: 9}
    after_chunks = []
    for n, offset in offsets.items():
        payload = bytearray(64)
        payload[offset] = 1
        after_chunks.append(("SAVE", n, bytes(payload)))
    after.write_bytes(save_inspect.write_gff(header, after_chunks))

    def annotations(game):
        result = subprocess.check_output(
            [
                sys.executable,
                str(SCRIPT.parent / "scripts" / "save-semantic-diff.py"),
                str(before),
                str(after),
                "--game",
                game,
                "--json",
            ],
            text=True,
        )
        return {
            row["chunk"]: row["clusters"][0]["annotations"]
            for row in json.loads(result)["chunks"]
        }

    ds1 = annotations("ds1")
    assert len(ds1["SAVE-1"]) == 1 and "SAVE/8" in ds1["SAVE-1"][0]["meaning"]
    for chunk_id in (7, 8):
        (annotation,) = ds1[f"SAVE-{chunk_id}"]
        assert annotation["record"] == 1
        assert annotation["field_offset_in_record"] == 1
    assert ds1["SAVE-7"][0]["meaning"] == "item pool record"

    ds2 = annotations("ds2")
    assert len(ds2["SAVE-1"]) == 1 and "SAVE/7" in ds2["SAVE-1"][0]["meaning"]
    assert (
        len(ds2["SAVE-7"]) == 1
        and "visible-object array" in ds2["SAVE-7"][0]["meaning"]
    )
    assert ds2["SAVE-8"] == []


def main():
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        save, dump, out = (root / name for name in ("save.gff", "save.json", "out.gff"))
        original = save_inspect.write_gff(
            {"header": {"version": 0x30000, "file_flags": 0, "data0": 0}},
            [("TEST", 1, b"a"), ("TEST", 2, b"b")],
        )
        save.write_bytes(original)
        summary = save_inspect.summarise(save_inspect.parse_gff(save))
        check_backup_collision(save, dump, original, summary)
        save.write_bytes(original)
        check_parse_count(save, dump, out, original, summary)
        check_game_specific_save_annotations(save, out)
    print("save-inspect selftest passed")


if __name__ == "__main__":
    main()
