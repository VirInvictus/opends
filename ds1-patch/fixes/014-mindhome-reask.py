"""fix.ds1.mindhome-reask: after the peace deal with the spiders, the
Rebel Mindhome's leader starts the spider quest over on every talk.
The router (GPL 204) only checks gflag[683], the party's word to stay
out of it, and never gflag[695], the finished quest. With this fix
either flag gets the shipped "Leave us in peace!". The other half of
the same row is fix.ds1.mindhome-award. Beta: UNTESTED at runtime;
disabled by default (issue #18). Our own fix; triage 3.2(4), issue #21.
"""

ID = "fix.ds1.mindhome-reask"
TARGET = "GPLDATA.GFF"
SOURCE_SHA256 = "405fdadcf703b9ac15d05735e0a74cb41419e9178c6aced9f02538314dd6eb04"

# Chunk-relative repair (GPL 204): `load accum gflag[683]` + `if 0xcf`
# becomes `load accum gflag[683] or gflag[695]` + the same `if`. Its
# target lies in the original code, so there is nothing to relocate.
REPAIRS = [
    {
        "kind": "GPL",
        "chunk_id": 204,
        "offset": 0xB2,
        "expect": "18cd02ab" + "3e00cf",
        "replace": "18cd02abd6cd02b7" + "3e00cf",
    },
]
