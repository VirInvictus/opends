# Cookbook: Patch a number in a game script

Change one value in the DS1 scripts, on a copy of the game file, and
check the result. The example is a real fix: the serf escort in the
Fields of Draj follows only within 14 cells, and we raise that to 127.
darkfix-ds1 ships the same change as `fix.ds1.serf-follow`.

**Time**: five minutes.
**Risk**: none. You work on a copy.

## Prerequisites

- The Rust tools, built with `cargo build --release`.
- The game files in `.games/ds1`
  ([build environment](../reference/build-environment.md) 4).

From the repository root:

```sh
PATH="$PWD/target/release:$PATH"
work_dir=$(mktemp -d)
gff="$work_dir/GPLDATA.GFF"
cp .games/ds1/GPLDATA.GFF "$gff"
```

## 1. Find the line

```sh
$ gpl-disasm "$gff" --kind 'GPL ' --id 60 | grep -A1 'label_0x0cd8:'
label_0x0cd8:
0cd8  18  gpl load accum          (RETVAL(gpl get range GNAME[37], NAME(-259))) < 14i8
```

The first column is the offset in the script, and `label_0x0cd8` is a
place other code can jump to. The instruction is 13 bytes long, and the
14 (`0e`) is its last byte: `label_0x0cd8 + 12`. To see the bytes:

```sh
$ gff-cat extract "$gff" 'GPL ' 60 -o "$work_dir/gpl60.bin"
$ xxd -s 0xcd8 -l 13 "$work_dir/gpl60.bin"
00000cd8: 18e2 8c80 8925 9101 03e1 da8f 0e         .....%.......
```

## 2. Write the patch

Save this as `range.toml` in the work folder:

```toml
[[edit]]
at = "label_0x0cd8 + 12"
bytes_old = "0e"
bytes_new = "7f"
reason = "serf escort: follow from any distance (14 -> 127 cells)"
```

`bytes_old` is a safety check: if the byte there is not `0e`, nothing is
written. The largest number that fits in this form is 127.

## 3. Preview, then apply

```sh
$ gpl-asm --patch "$work_dir/range.toml" "$work_dir/gpl60.bin" --dry-run
would apply edit[0] at 0xce4: 1 bytes -> 7f  (serf escort: follow from any distance (14 -> 127 cells))
dry-run: 1 edit(s) would apply cleanly. No output written.

$ gpl-asm --patch "$work_dir/range.toml" "$work_dir/gpl60.bin" \
    -o "$work_dir/gpl60.new.bin"
$ gff-cat replace "$gff" 'GPL ' 60 "$work_dir/gpl60.new.bin" \
    -o "$work_dir/GPLDATA.patched.GFF"
```

## 4. Check it

```sh
$ gpl-disasm "$work_dir/GPLDATA.patched.GFF" --kind 'GPL ' --id 60 | grep '^0cd8'
0cd8  18  gpl load accum          (RETVAL(gpl get range GNAME[37], NAME(-259))) < 127i8

$ sha256sum "$work_dir/gpl60.new.bin"
7bcc4185d07d3eb96ef5268cde4e42005c7608ea23545811f6979c88db162f6c  ...
```

That is the hash in the
[fix's writeup](../../ds1-patch/fixes/006-serf-follow.md), so your patched
script is the same as ours.

To try it in the game, stage the patched file with
[`repro --diff`](../../tools/repro/README.md); it never writes to your
install.

## 5. Roll back

Delete the work folder. Your game files were not touched.

## Next

- Code that gets longer needs a detour: move it with `gpl-asm`, or let the
  applier do it ([`detour-repairs.md`](../reference/detour-repairs.md)).
- To ship a change as a fix, follow
  [`author-first-darkfix.md`](author-first-darkfix.md).
