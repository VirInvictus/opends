# fix.ds1.mindhome-reask (BETA: UNTESTED)

**Status**: beta, disabled by default, untested at runtime (issue #18).

**Bug** (our triage 3.2(4), issue #21): bring the spider prince to the
Rebel Mindhome and make peace, and the quest is done. Talk to the
leader again and they start it over: "Do you come in peace, or are you
killers like the spiders?", or, if you had taken the quest earlier,
"Have you killed the spiders yet?". This never stops.

**Cause**: finishing the quest sets `gflag[695]` (GPL-204@0x5D6), but
the router at the top of the same script does not read it. Its last
test before the quest dialog is `gflag[683]`, set when the party gives
its word to leave the Mindhome alone. With peace the spiders are alive,
so the "you killed them" branch is not taken either, and the script
reaches the quest dialog.

**Fix**: the test becomes `gflag[683] or gflag[695]`, so a party that
made peace gets the line the script already has there, "Leave us in
peace!". No new dialogue. (Changing 683 to 695 would have fitted in
place, but would restart the quest for a party that gave its word.)

| Site | Kind | Change |
|---|---|---|
| GPL-204@0xB2 | detour | `if gflag[683]` -> `if gflag[683] or gflag[695]` |

**Expected patched chunk**: GPL 204, 6699 -> 6714 bytes, sha256
`1732bb2be8cf196e3225f6ba691b21564450f50086d48db34867e7866cbe407f`.
Together with `fix.ds1.mindhome-award`: 6738 bytes, sha256
`13d73075e53b1c12c21a3e65cfc06011ac838131afd768b51ae013e23a7f4d00`.

**Checked so far**: both patched chunks disassemble cleanly
(`gpl-disasm --raw-chunk`), and against the original only this test and,
in the second, the award change. **QA**: the packet,
docs/qa/qa-packet-ds1-script-repairs-beta.md (site W2).
