# audio-extract

Dump the audio chunks of a Dark Sun GFF container: BVOC/FVOC digital
samples decoded to WAV, GSEQ/LSEQ/PSEQ/CSEQ/MSEQ sequence payloads
dumped verbatim, and an inventory JSON (ids, sizes, sample rates,
durations, magic sniff per sequence).

- **Language**: Python (stdlib only).
- **Requires**: Python 3.11+ (matches the rest of the toolkit).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

## Usage

```sh
# from the repo root
python3 tools/audio-extract/audio-extract.py .games/ds1/RESOURCE.GFF .games/ds1/CINE.GFF \
    --out audio-out/ds1
python3 tools/audio-extract/audio-extract.py .games/ds2/RESOURCE.GFF --out audio-out/ds2
python3 tools/audio-extract/audio-extract.py --selftest          # synthetic container, no games needed
python3 tools/audio-extract/audio-extract.py --selftest-corpus   # measured DS1 invariants (skips if absent)
```

Output layout under `--out`:

```
<out>/RESOURCE/<KIND>-<id>.wav        # decoded BVOC/FVOC (one WAV per format run)
<out>/RESOURCE/<KIND>-<id>.xmi        # verbatim sequence payloads (FORM/CAT magic)
<out>/RESOURCE/<KIND>-<id>.bin        # sequence payloads without FORM magic
<out>/audio-inventory.json            # every chunk: id, offset, length, rate, duration
```

If a file has the same kind and id twice, the second one is named
`<KIND>-<id>-copy2`.

`--no-wav` and `--no-payloads` produce an inventory-only run;
`--kinds BVOC,GSEQ` narrows the extraction. `--json` prints the
inventory on stdout and moves the summary to stderr. A file or chunk
that cannot be read is listed under `errors`; the rest is still
extracted, and the exit code is 1. If the output cannot be written,
the run ends with exit code 2.

## What it verifies

`--selftest` builds a synthetic GFF in memory (indexed plus segmented
chunk lists, a full Creative Voice File, a bare VOC block stream) and
asserts the TOC walk and the VOC decoder against it; it needs no game
files, so CI runs it. `--selftest-corpus` asserts the measured DS1
inventory (RESOURCE.GFF: GSEQ/LSEQ 1..23, CSEQ 1000, 111 BVOC in
1..130, no MSEQ/FSEQ; CINE.GFF: tracks 26..29) and skips when
`.games/ds1` is absent.

## Format references

Chunk ids and container layout follow `docs/reference/file-formats.md`; the TOC
walker mirrors the in-repo authority `tools/gff-edit/src/lib.rs`
(`parse_toc`, `resolve_segmented_type`). What the engine *plays* when
is routing, not format: see `docs/reference/audio-routing.md`. VOC block
semantics are the standard Creative Voice File layout; repeat blocks
expand with a bounded cap recorded in the inventory. The type-8
extended block sets the following type-1's rate and channel count
(its time constant clocks `channels * rate` for stereo, so the
channel count divides out of the sample rate); no shipped BVOC
carries one, so that path is covered by the selftest only.

## Scripts

- `scripts/audio-cue-sweep.py`: sweeps `gpl-disasm --json` output for
  every `gpl sound` (0x5D) and `gpl music` (0x5F) instruction with
  its operand and inline-string context, as JSON on stdout or in the
  `-o` file. Produces the cue evidence
  `docs/reference/audio-cues.md` is written from. Requires a built gpl-disasm
  (`cargo build -p gpl-disasm`).

Sequence-to-MIDI conversion lives in the sibling tool
`tools/xmi2mid`, which consumes this one's `*.xmi` dumps and emits
standard MIDI plus a branch/loop sidecar; this tool only opens the
boxes. Every
sequence payload observed in the corpus is a `FORM/XDIR` directory
(the XMI directory form wrapping `CAT/XMID` song forms); the
inventory records the magic rather than assuming it.
