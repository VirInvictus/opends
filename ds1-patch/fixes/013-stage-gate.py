"""fix.ds1.stage-gate: skip the wait between the final battle's stages.

An option, not a repair: the original waits on purpose, then starts the
next stage. See 013-stage-gate.md.
"""

from darkfix.patcher import apply_gpl_repairs

ID = "fix.ds1.stage-gate"
TARGET = "GPLDATA.GFF"
SOURCE_SHA256 = "405fdadcf703b9ac15d05735e0a74cb41419e9178c6aced9f02538314dd6eb04"

REPAIRS = [
    {
        "kind": "GPL",
        "chunk_id": 62,
        "offset": 0x10F1,
        "expect": "10f9",
        "replace": "00ef",
    },  # GPL-62@0x10f1 noorderstrigger entry 4345 -> 239: 4345 exits
    # and retries until the stage's time window has elapsed, then arms
    # 239 itself; this arms 239 at once.
]


def apply(source_path, dest_path):
    apply_gpl_repairs(source_path, dest_path, REPAIRS)
