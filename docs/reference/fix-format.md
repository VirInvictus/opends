# Fix Format

The one specification of a darkfix patch artifact: what a fix
consists of, what the applier actually runs, and which authoring
formats feed it. This document absorbs the earlier competing
sketches (`binary-patching.md` §3.4's TOML applier, which never had
an implementation, and the `gff-tool` routing in
[`patch-workflow.md`](patch-workflow.md) §4.2, which predates the
toolkit).

## Two layers

**Authoring layer** (per surface, tool-supported):

- *GPL data fixes*: `gpl-asm --patch` applies a TOML script of
  `[[edit]]` records to one chunk (see below), addressing by
  disassembler label or curated name instead of hand-counted
  offsets.
- *EXE fixes*: `exe-patch` (Phase 5.7, shipped) applies a TOML
  script of the same `[[edit]]` shape, addressing by
  `ovr:seg+off`, catalogued symbol name, or raw offset, with a
  mandatory `bytes_old` fingerprint and a `--verify` gate (drift,
  segment straddle, padding, and any length change are hard
  failures).

**Distribution layer** (one format, the only one `apply.py` runs):
the **darkfix fix script**, below.

## The darkfix fix script (canonical)

One Python file per fix, at `dsN-patch/fixes/NNN-<short-id>.py`,
plus a markdown writeup beside it (`NNN-<short-id>.md`: symptom,
root cause, the fix, evidence). Python 3, stdlib-only. Live
example: [`../../ds1-patch/fixes/001-deadtriggers.py`](../../ds1-patch/fixes/001-deadtriggers.py).

```python
"""fix.ds1.<short-id>: one-line summary"""

ID = "fix.ds1.<short-id>"
TARGET = "GPLDATA.GFF"           # or "DSUN.EXE", "RESOURCE.GFF", ...
SOURCE_SHA256 = "<canonical install hash of TARGET>"

# Edits inside one GPL or MAS script, addressed from its first byte.
REPAIRS = [
    {
        "kind": "GPL",
        "chunk_id": 68,
        "offset": 0xAA,
        "expect": "13134e",
        "replace": "1300d1",
    },
]

# And/or: same-length edits anywhere in the file, by file offset.
EDITS = [
    {"offset": 0x1234, "expect": "740a", "replace": "750a"},
]
```

The script is data. The applier (`apply.py`) reads the declarations,
checks them, and makes the edits itself; it never calls a function of
the script.

Contract:

- `ID` matches `fix.dsN.<short-id>` and the `[[fixes]]` entry in
  the package's `manifest.toml` (spec.md §4).
- `SOURCE_SHA256` is the canonical hash of `TARGET`. The applier
  compares it with the manifest and with the player's file before it
  writes anything. The fingerprints of the single edits are the second,
  byte-level gate.
- At least one of `EDITS` and `REPAIRS` must be declared, each a list
  of dicts. Byte values are hex strings or `bytes`.
- `EDITS` entries are `{"offset", "expect", "replace"}`: the bytes at
  `offset` must equal `expect`, and `replace` must have the same length.
  **EXE edits are in-place only**; an inserted byte shifts every
  later overlay payload into garbage.
- `REPAIRS` entries are for `GPL` and `MAS` chunks. `replace` may be
  longer than `expect`; the applier then puts the new code behind the
  script and jumps to it, and `relocate` lists the jump targets to
  adjust. See [`detour-repairs.md`](detour-repairs.md). A script whose
  chunk may also be changed by another fix should use `REPAIRS`, not
  file offsets. They need `gff-cat` at apply time.
- Enabled fixes may share a file, but not bytes. `tools/build-release.sh`
  runs the same checks (`check_package` in `apply.py`) on every fix,
  disabled ones too.
- A script may define `apply(source_path, dest_path)` for use on its
  own, with the helpers `apply_bytes`, `apply_gpl_repairs` or
  `apply_gff_chunk` from `darkfix.patcher`. Older fixes do. Nothing in
  the package needs it.
- The applier's journal (`darkfix-applied.json`) records what was
  applied, with the hashes before and after. `--verify`, `--unapply`
  and `--reapply` work from it, so a player never needs the old zip.
- The `darkfix.patcher` exception taxonomy a fix author codes
  against: `PatchError`, `HashMismatch`, `FingerprintMismatch`,
  `AlreadyApplied`, `NotApplied` (plus `ManifestError` at the
  umbrella layer).
- A player on a non-canonical install (any variant other than
  the targeted GOG 1.10 base) gets the hash-mismatch refusal;
  that is the documented policy, not a bug
  ([`install-variants.md`](install-variants.md) section 7).

## The manifest entry

```toml
[[fixes]]
id = "fix.ds1.<short-id>"
path = "fixes/NNN-<short-id>.py"
summary = "What the player notices, in one line."
enabled = true
```

`summary` is optional and shown by `apply.py --status`. Start it with
"Untested:" until the fix has been seen working in the game. `enabled`
defaults to true; spec.md §5 says which fixes ship off.

## The authoring TOML (`gpl-asm --patch`)

Chunk-scoped, authoring-time; its output is what you paste into a
fix script's `EDITS` (offsets resolved to numbers, fingerprints
carried over):

```toml
[[edit]]
at = "label_0x0042 + 3"      # or: at = "iniya_first_meeting + 3"
bytes_old = "3a"             # fingerprint check, mandatory
bytes_new = "3b"
reason = "retarget the immediate after the label"
```

- `at` takes `"<base>"` or `"<base> + N"`; the base is a
  `label_0xNNNN` / `entry_0xNNNN` block leader or a name from
  `gpl-disasm`'s `syms/functions.toml`. The resolver requires the
  base to be a real block leader in the target chunk, so a patch
  cannot silently address the wrong chunk.
- `at_offset` (chunk-relative absolute) is the non-symbolic form;
  exactly one of `at` / `at_offset` per edit.
- `--dry-run` previews; `bytes_old` mismatch refuses the edit.

## Superseded formats

- `binary-patching.md` §3.4's TOML (`[[patch]]` with
  `offset`/`expect`/`replace` and a per-file `target_sha256`)
  described an applier that was never written; its *semantics*
  (fingerprint-gated in-place edits) are preserved exactly in the
  fix-script `EDITS` above. That section now points here.
- [`patch-workflow.md`](patch-workflow.md) §4.2 points here; its older prose about routing GPL fixes through
  `gff-tool` (the dsun_music Java tool) is historical: GPL fixes
  use `gff-edit` + `gpl-asm`, per spec §7a.
