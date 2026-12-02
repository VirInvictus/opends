#!/usr/bin/env python3
"""Regression checks for the save-edit write path, using a synthetic GFF."""

import importlib.util
import json
import os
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
    print("save-edit selftest passed")


if __name__ == "__main__":
    main()
