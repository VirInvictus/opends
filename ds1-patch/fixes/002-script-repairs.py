"""fix.ds1.script-repairs: two same-length script repairs from the
2026-10-07 DS1 sweep triage (docs/reports/ds1-sweep-triage-2026-10-07.md):
the Lava Rifts hermit/ranger occlusion and the Linara conversation
dead-end. See 002-script-repairs.md for the analysis. The final-battle
stage-gate edit it used to carry is fix.ds1.stage-gate (013).
"""

from darkfix.patcher import apply_gpl_repairs

ID = "fix.ds1.script-repairs"
TARGET = "GPLDATA.GFF"
SOURCE_SHA256 = "405fdadcf703b9ac15d05735e0a74cb41419e9178c6aced9f02538314dd6eb04"

# Chunk-relative repairs: each site changes only the 2-byte
# entry/operand immediate, with the opcode and chunk bytes carried
# in the fingerprint (the localsub carries its 3-byte form). Same
# bytes as the original absolute-offset form (migrated 2026-11-17,
# issue #22); the selftest's real-install cycle pins the merged
# patched hash, which this migration must not change.
REPAIRS = [
    {
        "kind": "GPL",
        "chunk_id": 100,
        "offset": 0x684,
        "expect": "1b00560064",
        "replace": "1b01bd0064",
    },  # GPL-100@0x684 inlostrigger -21 (the ranger) entry 86 -> 445:
    # 86 is the HERMIT's handler; the re-arm occludes the ranger's
    # own MAS-27 registration and replays the hermit scene (the
    # endless-dialog-loop and duplicate-Iron-Necklace bug).
    {
        "kind": "GPL",
        "chunk_id": 68,
        "offset": 0xAA,
        "expect": "13134e",
        "replace": "1300d1",
    },  # GPL-68@0xaa local sub 4942 -> 209: GNUM55==2 routed to a
    # one-line dead end with no menu; 209 is the general menu every
    # other branch of the conversation uses (the Jasmine spellbook
    # topic becomes discussable again).
]


def apply(source_path, dest_path):
    apply_gpl_repairs(source_path, dest_path, REPAIRS)
