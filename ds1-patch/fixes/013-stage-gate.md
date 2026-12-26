# fix.ds1.stage-gate

An option, not a repair: it skips the wait between the stages of the
final battle.

**What the original does**: when a stage is cleared, the script records
the clock and arms `noorderstrigger 4345, 62, -1297` (`GPL-62@0x10f1`).
Entry 4345 exits while the stage's time window (clock/20) is still open.
The script stays registered, so the engine runs it again on the
object's next idle pass; once the window has elapsed it arms handler
239, and the next stage starts. Clearing a stage quickly therefore
means waiting for the next one, which is why players advised dragging
the fights out. The game clock only advances with the walk cursor, out
of combat, so the wait can feel like a dead battle.

**What this changes**: the armed entry becomes 239, so the next stage
starts at once. Two bytes, same length.

**Default**: off. This edit shipped enabled inside
`fix.ds1.script-repairs` from 0.1.3 to 0.2.0-beta.6, on the wrong
reading that the early exit ended the battle for good. The engine trace
that settled it is in `docs/reference/exploration-flow.md` 6.1 (issue
#109; Arkana first described the retry). To turn it on:

```sh
python3 apply.py "/path/to/Dark Sun" --enable fix.ds1.stage-gate
```

**Surface**: GPL (`GPLDATA.GFF`)

**Verified on**: GOG 1.10 (DS1), by its bytes. The wait has not been
timed in play. This fix alone patches to
`3a132efe41b9f347bb1877a163ad624b5cf8237a8e115f62ef1c4cab9be95c32`.
