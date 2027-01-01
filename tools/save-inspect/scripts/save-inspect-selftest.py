#!/usr/bin/env python3
"""Save editor and semantic diff regressions, using synthetic GFFs."""

import contextlib
import importlib.util
import io
import json
import os
import struct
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


def load_script(name):
    path = SCRIPT.parent / "scripts" / name
    script_spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(script_spec)
    script_spec.loader.exec_module(module)
    return module


HEADER = {"header": {"version": 0x30000, "file_flags": 0, "data0": 0}}


def quiet(fn, *args):
    """(exit code, output) of a CLI entry point."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            rc = fn(*args)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
            out.write(str(e))
    return rc, out.getvalue()


def check_corrupt_inputs(root):
    """Negative lengths stop the walk; truncated files refuse (#85, #93)."""
    for length in (-1, -10, -20):
        for action in (1, -1):
            payload = struct.pack("<bbhhhh", action, 2, 0, 0, 0, length) + bytes(40)
            body = save_inspect.decode_char_body(payload)
            assert len(body["sub_blocks"]) == 1
            assert "_corrupt" in body["sub_blocks"][0], (action, length)
            assert body["bytes_consumed"] == 0

    path = root / "cut.gff"
    whole = save_inspect.write_gff(HEADER, [("TEST", 1, b"abcd"), ("TEST", 2, b"ef")])
    path.write_bytes(whole)
    assert len(save_inspect.parse_gff(path)["chunks"]) == 2
    past_end = bytearray(whole)
    toc = struct.unpack_from("<I", whole, 12)[0]
    struct.pack_into("<I", past_end, toc + 8 + 2 + 8 + 8, 0xFFFF)
    for bad in [whole[:n] for n in range(len(whole))] + [bytes(past_end)]:
        path.write_bytes(bad)
        try:
            save_inspect.parse_gff(path)
        except ValueError:
            continue
        raise AssertionError(f"accepted a damaged GFF of {len(bad)} bytes")


def check_short_and_unknown_chunks(root):
    """Short CHARs refuse, long unknown chunks survive an edit (#141)."""
    path = root / "short.gff"
    path.write_bytes(save_inspect.write_gff(HEADER, [("CHAR", 1, b"abc")]))
    before = path.read_bytes()
    rc, text = quiet(
        save_inspect.main, ["edit-pc", str(path), "--pc", "0", "--hp", "10"]
    )
    assert rc == 2 and "CHAR 1" in text and "sub-block" in text, text
    assert path.read_bytes() == before
    rc, text = quiet(save_inspect.main, ["find-empty-slots", str(path)])
    assert rc == 1 and "no quantity-0 slots" in text, text

    long = bytes(i % 251 for i in range(200))
    chunks = [("GMAP", 1, long), ("PSIN", 1, long), ("PSST", 1, long)]
    path.write_bytes(save_inspect.write_gff(HEADER, chunks))
    rc, text = quiet(save_inspect.main, ["roundtrip", str(path)])
    assert rc == 0, text
    decoded = [
        save_inspect.decode_chunk(c) for c in save_inspect.parse_gff(path)["chunks"]
    ]
    encode = save_inspect.encode_chunk
    assert [encode(c) for c in decoded] == [long] * 3
    gmap, psin, psst = decoded
    assert gmap["raw_hex"].endswith("(72 more bytes)"), "the preview stays short"
    gmap["raw_hex"] = "0102"
    assert encode(gmap) == b"\1\2", "an edited preview is not ignored"
    for chunk, key in ((psin, "types"), (psst, "psionics")):
        for value in (256, -1):
            chunk[key][3] = value
            try:
                encode(chunk)
            except save_inspect.EncodeError as e:
                assert f"{key}[3]" in str(e), e
            else:
                raise AssertionError(f"{key} accepted {value}")


def check_raw_hex_edits(root):
    """Opaque chunks take an edit of either hex field (#171)."""
    save, dump, out = (root / f"raw.{ext}" for ext in ("gff", "json", "out"))
    long = bytes(range(200))
    kinds = ("SAVE", "ETAB", "SPST", "CACT", "PREF", "GREQ", "GMAP")
    chunks = [(k, n, body) for k in kinds for n, body in ((1, b"abcd"), (2, long))]
    save.write_bytes(save_inspect.write_gff(HEADER, chunks))
    shown = save_inspect.summarise(save_inspect.parse_gff(save))
    for i, (kind, n, body) in enumerate(chunks):
        assert save_inspect.encode_chunk(shown["chunks"][i]) == body, (kind, n)
        full_key = "_full_raw_hex" if kind == "GMAP" else "_raw_bytes_hex"
        for key in ("raw_hex", full_key):
            edited = json.loads(json.dumps(shown))
            if key not in edited["chunks"][i]:
                continue  # a short unknown chunk has no full copy
            edited["chunks"][i][key] = "01020304"
            dump.write_text(json.dumps(edited), encoding="utf-8")
            save_inspect.save_edit(dump, save, out, take_backup=False, dry_run=False)
            got = [c["bytes"] for c in save_inspect.parse_gff(out)["chunks"]]
            want = [b for _, _, b in chunks]
            want[i] = b"\1\2\3\4"
            assert got == want, (kind, n, key)

    # The bytes after a PSIN's seven types have a full copy too.
    save.write_bytes(save_inspect.write_gff(HEADER, [("PSIN", 1, long)]))
    edited = save_inspect.summarise(save_inspect.parse_gff(save))
    edited["chunks"][0]["_full_trailing_hex"] = "0102"
    dump.write_text(json.dumps(edited), encoding="utf-8")
    save_inspect.save_edit(dump, save, out, take_backup=False, dry_run=False)
    (got,) = save_inspect.parse_gff(out)["chunks"]
    assert got["bytes"] == long[:7] + b"\1\2", got
    save.write_bytes(save_inspect.write_gff(HEADER, chunks))

    # Without the full copy the preview of a short chunk is enough.
    edited = json.loads(json.dumps(shown))
    del edited["chunks"][0]["_raw_bytes_hex"]
    assert save_inspect.encode_chunk(edited["chunks"][0]) == b"abcd"

    def refused(edit):
        dump.write_text(json.dumps(edit), encoding="utf-8")
        rc, text = quiet(
            save_inspect.main, ["save-edit", str(dump), str(save), "-o", str(out)]
        )
        assert rc == 2 and text.startswith("error: "), (edit, text)

    for bad in ([], ["chunks"], {"chunks": 1}, {"chunks": [1] * len(chunks)}):
        refused(bad)
    for key, value in (("raw_hex", 5), ("raw_hex", "xyz"), ("raw_hex", ["01"])):
        edited = json.loads(json.dumps(shown))
        edited["chunks"][0][key] = value
        refused(edited)


def check_duplicate_ids(root):
    """Two chunks with one kind and id keep their own bytes (#171)."""
    path, out = root / "twice.gff", root / "twice.out"
    chunks = [("TEST", 1, b"first"), ("TEST", 1, b"2nd"), ("TEST", 2, b"third")]
    path.write_bytes(save_inspect.write_gff(HEADER, chunks))
    got = save_inspect.parse_gff(path)["chunks"]
    assert [(c["kind"], c["id"], c["bytes"]) for c in got] == chunks, got

    def char(name):
        combat = bytearray(58)
        combat[40 : 40 + len(name)] = name
        return b"".join(
            struct.pack("<bbhhhh", action, 2, 0, 0, 0, len(body)) + body
            for action, body in ((1, bytes(combat)), (1, bytes(72)), (-1, b""))
        )

    chunks = [("CHAR", 1, char(b"Anna")), ("CHAR", 1, char(b"Bert"))]
    path.write_bytes(save_inspect.write_gff(HEADER, chunks))
    rc, text = quiet(
        save_inspect.main,
        ["edit-pc", str(path), "--pc", "1", "--hp", "9", "-o", str(out)],
    )
    assert rc == 0, text
    first, second = (c["bytes"] for c in save_inspect.parse_gff(out)["chunks"])
    assert first == chunks[0][2], "the other PC with this id was replaced"
    assert b"Bert" in second and second[10:12] == b"\x09\0"


def check_cut_items_and_bad_paths(root):
    """Cut-off items and unusable paths end in a message (#171)."""
    path = root / "cutitem.gff"
    char = b"".join(
        struct.pack("<bbhhhh", action, 3, 1, 0, 0, len(body)) + body
        for action, body in (
            (1, bytes(58)),
            (1, bytes(72)),
            (2, b"\x05"),
            (-1, b""),
        )
    )
    path.write_bytes(save_inspect.write_gff(HEADER, [("CHAR", 1, char)]))
    rc, text = quiet(save_inspect.main, ["list-items", str(path), "--pc", "0"])
    assert rc == 0 and "1 item(s)" in text and " ? " in text, text
    rc, text = quiet(save_inspect.main, ["find-empty-slots", str(path)])
    assert rc == 1 and "no quantity-0 slots" in text, text
    rc, text = quiet(
        save_inspect.main, ["edit-pc", str(path), "--pc", "0", "--hp", "1"]
    )
    assert rc == 2 and "malformed or missing field" in text, text

    good, folder, nowhere = str(path), str(root), str(root / "absent" / "x")
    semantic = load_script("save-semantic-diff.py")
    fields = root / "fields.toml"
    fields.write_text("[[field]\n")
    for fn, argv in (
        (save_inspect.main, [folder]),
        (save_inspect.main, [good, "-o", nowhere]),
        (save_inspect.main, ["diff", folder, good]),
        (save_inspect.main, ["diff", good, good, "-o", nowhere]),
        (save_inspect.main, ["save-diff", good, folder]),
        (save_inspect.main, ["save-diff", good, good, "-o", nowhere]),
        (save_inspect.main, ["roundtrip", folder]),
        (save_inspect.main, ["list-pcs", folder]),
        (save_inspect.main, ["list-items", folder, "--pc", "0"]),
        (save_inspect.main, ["find-empty-slots", folder]),
        (save_inspect.main, ["edit-pc", folder, "--pc", "0", "--hp", "1"]),
        (semantic.main, [good, good, "--fields", nowhere]),
        (semantic.main, [good, good, "--fields", str(fields)]),
    ):
        rc, text = quiet(fn, argv)
        assert rc == 2 and text.startswith("error: "), (argv, rc, text)


def check_dry_run_parity(root):
    """A dry run refuses whatever the real run would (#93)."""

    def record(action, blocknum, index, from_, body):
        head = struct.pack("<bbhhhh", action, blocknum, 1, index, from_, len(body))
        return head + body

    def item(next_index):
        # ds2 item: id, quantity, next, then the remaining 17 bytes
        return struct.pack("<hHh", 5, 1, next_index) + bytes(17)

    def save(max_index, blocknum):
        combat = bytearray(58)
        combat[40:44] = b"Hero"
        char = b"".join(
            [
                record(1, blocknum, 0, 0, bytes(combat)),
                record(1, 0, 0, 0, bytes(72)),
                record(2, 0, 1, 0, item(max_index)),
                record(4, 2, max_index, 1, item(9999)),
                record(-1, blocknum, 0, 0, b""),
            ]
        )
        path = root / "party.gff"
        path.write_bytes(save_inspect.write_gff(HEADER, [("CHAR", 1, char)]))
        return path

    def both(path, *argv):
        before = path.read_bytes()
        dry, text = quiet(save_inspect.main, [*argv, "--dry-run"])
        assert path.read_bytes() == before, "a dry run wrote the save"
        live, _ = quiet(save_inspect.main, [*argv, "-o", str(root / "live.gff")])
        assert dry == live, (argv, dry, live, text)
        return dry

    path = save(2, 4)
    pc = [str(path), "--pc", "0"]
    assert both(path, "edit-pc", *pc, "--str", "18") == 0
    assert both(path, "edit-pc", *pc, "--str", "999") == 2
    assert both(path, "edit-item", *pc, "--slot", "0", "--quantity", "3") == 0
    assert both(path, "edit-item", *pc, "--slot", "0", "--quantity", "70000") == 2
    assert both(path, "give-item", *pc, "--item-id", "7") == 0
    assert both(path, "give-item", *pc, "--item-id", "70000") == 2
    path = save(0x7FFF, 4)
    assert both(path, "give-item", *pc, "--item-id", "7") == 2


def check_atomic_write(root):
    path = root / "atomic.gff"
    path.write_bytes(b"old")
    before = sorted(p.name for p in root.iterdir())
    with patch.object(save_inspect.os, "replace", side_effect=OSError("full")):
        try:
            save_inspect.write_atomic(path, b"new")
        except OSError:
            pass
        else:
            raise AssertionError("the failed replace was swallowed")
    assert path.read_bytes() == b"old"
    assert sorted(p.name for p in root.iterdir()) == before, "a temp file was left"
    save_inspect.write_atomic(path, b"new")
    assert path.read_bytes() == b"new"


def check_multi_record_clusters():
    """Spanning clusters keep only rows a changed byte touches (#93)."""
    diff = load_script("save-semantic-diff.py")

    def row(meaning, lo, hi):
        return {
            "kind": "SAVE",
            "id": 5,
            "range": [lo, hi],
            "record_size": 32,
            "meaning": meaning,
        }

    rows = [row("tail", 28, 32), row("head", 0, 4), row("middle", 10, 20)]
    a, b = bytes(96), bytearray(96)
    b[30] = b[33] = 1
    ((start, end),) = diff.diff_clusters(a, bytes(b))
    changed = [i for i in range(start, end) if a[i] != b[i]]
    found = diff.annotate(rows, "SAVE", 5, start, end, changed)
    assert {f["meaning"]: f["records"] for f in found} == {
        "tail": [0, 0],
        "head": [1, 1],
    }
    assert diff.diff_clusters(b"abc", b"abcde") == [(3, 5)]
    assert diff.diff_clusters(b"abcde", b"abc") == [(3, 5)]


def check_party_edit(root):
    """Each file is patched by its own TOC and backups pile up (#93)."""
    party = load_script("ds1-party-edit.py")
    darkrun, save01 = root / "DARKRUN.GFF", root / "SAVE01.SAV"

    def write(path, padding, name=b"Hero", char_len=72):
        combat = bytearray(58)
        combat[40 : 40 + len(name)] = name
        chunks = [
            ("SAVE", 1, bytes(padding)),
            ("SAVE", 5, bytes(combat)),
            ("SAVE", 6, bytes(char_len)),
        ]
        path.write_bytes(save_inspect.write_gff(HEADER, chunks))

    def records(path):
        return {c["id"]: c["bytes"] for c in save_inspect.parse_gff(path)["chunks"]}

    def run(*argv):
        return quiet(party.main, ["--darkrun", str(darkrun), *argv])

    write(darkrun, 8)
    write(save01, 200)
    originals = darkrun.read_bytes(), save01.read_bytes()
    with patch.object(party.time, "time", return_value=1_700_000_000):
        for xp in range(1, 13):
            rc, text = run("edit", "hero", "--hp", "77", "--xp", str(xp))
            assert rc == 0, text
    for path in (darkrun, save01):
        chunks = records(path)
        assert struct.unpack_from("<h", chunks[5])[0] == 77
        assert struct.unpack_from("<I", chunks[6])[0] == 12
        assert not any(chunks[1]), "the edit landed outside the party chunks"
        assert len(list(root.glob(f"{path.name}.bak.ds1-party-edit.*"))) == 12
    first = root / "DARKRUN.GFF.bak.ds1-party-edit.1700000000"
    assert first.read_bytes() == originals[0], "the first backup was overwritten"
    assert run("restore")[0] == 0
    assert struct.unpack_from("<I", records(save01)[6])[0] == 11, "not the latest pair"

    def refuses(*argv):
        before = darkrun.read_bytes(), save01.read_bytes()
        rc, text = run("edit", "0", *argv)
        assert rc != 0, text
        assert (darkrun.read_bytes(), save01.read_bytes()) == before

    files = sorted(root.iterdir())
    link = root / "link.sav"
    link.symlink_to(darkrun)
    for same in (darkrun, link):
        rc, text = run("--save01", str(same), "edit", "0", "--hp", "5")
        assert rc != 0 and "same file" in text, text
    link.unlink()
    assert sorted(root.iterdir()) == files, "a refused edit left a backup"

    # A failed second file leaves neither half an edit nor half a backup.
    real_write = party.SI.write_atomic

    def no_save01(path, data):
        if path == save01:
            raise OSError("disk full")
        real_write(path, data)

    for argv in (("edit", "0", "--hp", "5"), ("restore",)):
        before = darkrun.read_bytes(), save01.read_bytes()
        with patch.object(party.SI, "write_atomic", no_save01):
            rc, text = run(*argv)
        assert rc == 2 and "disk full" in text, text
        assert "restored" not in text, text
        assert (darkrun.read_bytes(), save01.read_bytes()) == before, argv
    files = sorted(root.iterdir())
    try:
        party.backup_pair([darkrun, root / "absent.sav"])
    except OSError:
        pass
    else:
        raise AssertionError("backed up a missing file")
    assert sorted(root.iterdir()) == files, "a partial backup was left"

    refuses("--str", "999")
    refuses("--hp", "40000")
    write(save01, 8, name=b"Other")
    refuses("--hp", "5")
    write(save01, 8, char_len=40)
    refuses("--xp", "5")
    write(darkrun, 8, name=b"")
    for who in ("0", "hero"):
        rc, text = run("show", who)
        assert rc != 0 and "no party PCs" in text, text
    write(darkrun, 8)
    save01.write_bytes(save01.read_bytes()[:-20])
    refuses("--hp", "5")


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
        check_corrupt_inputs(root)
        check_short_and_unknown_chunks(root)
        check_raw_hex_edits(root)
        check_duplicate_ids(root)
        check_cut_items_and_bad_paths(root)
        check_dry_run_parity(root)
        check_atomic_write(root)
        check_multi_record_clusters()
        check_party_edit(root)
    print("save-inspect selftest passed")


if __name__ == "__main__":
    main()
