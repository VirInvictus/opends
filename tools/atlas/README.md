# atlas

Static-HTML site generator for an OpenDS toolkit run. Drives the
existing tools as subprocesses and produces a browsable directory
of HTML pages: every game's sprites, region maps, and dialog
behind one file:// URL. The closest thing the toolkit has to
"open the whole game and look around."

- **Language**: Python (stdlib only).
- **Requires**: Python 3.11+; `image-extract`, `region-render`,
  `gpl-disasm` (Rust binaries; built via `cargo build --release`);
  `dialog-extract.py` and `extract-catalogue.py` (Python).
- **Version**: see [`VERSION`](VERSION).
- **License**: MIT.

## Usage

```sh
cargo build --release            # build the Rust tools
python3 atlas.py build \
    --games-dir ../../.games \
    -o /tmp/opends-atlas
xdg-open /tmp/opends-atlas/index.html
```

`--games-dir` can be a directory containing multiple installs
(one subdir per game; auto-detected by presence of `DSUN.EXE`)
or a single game install. Each detected game gets its own
section. File names are found in any case; if two names differ only by
case, atlas stops and names both. It only reads the install.

`build` has no other options. It renders regions with
`region-render`'s own choice of palette and reads dialog with
`dialog-extract --text-source`; run those tools yourself for other
settings.

## What it builds

**Three sections per game**: sprite gallery, region maps, and
dialog browser. Cross-section nav bar threaded through every
page; static HTML; no JavaScript.

```
<output>/
├── index.html              # root: links to each game
├── ds1/
│   ├── index.html          # ds1 landing
│   ├── sprites-RESOURCE.html  # gallery of every BMP/PORT/ICON
│   ├── sprites/RESOURCE/*.png # the actual sprite files
│   ├── regions.html        # all rendered regions inline; DS1: exits
│   ├── regions/*.png       # per-region rendered map
│   ├── regions/world-graph.html  # DS1: every region and its exits
│   └── dialog-raw.html     # dialog-extract --format html output
└── ds2/
    └── (same layout)
```

Smoke against the corpus: 1685 sprites (DS1 649 + DS2 1036), 53
region maps (DS1 33 + DS2 20), 2 dialog browsers; full site
~92 MB.

### DS1 exits

Below each DS1 map are the ways out of the region: how the party leaves
(walking to an edge, using an object, talking), where, and the region and
cell it arrives at, with a link to that map. Exits in `MAS 99`, the
script that runs in every region, have their own box at the top. A
destination without a map is plain text.

The exits are read from the scripts of the install on show, by the code
that writes the [world graph](../../docs/catalogues/world-graph-ds1.md)
(`tools/gff-edit/scripts/extract-catalogue.py --exits`). They have not
been checked in the running game.

An exit is marked **conditional** if it can depend on the story:

- a flag or number that the game keeps (`GF`, `GNUM`, `GBN`) can block it
  or send the party elsewhere, also by way of a script variable; or
- its trigger is only set by another trigger, so something has to happen
  first.

Tests of anything else do not count: the player's answer to "leave this
area?", the direction walked, a fight in progress, the distance to an
object. In the 1.10 release, 85 of 155 destinations are open and 70
conditional.

There are no exits for DS2: its scripts have not been mapped this way.

### DS1 world graph

`regions/world-graph.html` shows the whole game on one page: a card with
a small map for every region, and an arrow for every exit. A solid blue
arrow is always open, a dashed orange one is conditional (above). Click a
card for the region's map and exits; point at an arrow for the exits
behind it and the scripts that handle them. Each region links back to its
card.

- Exits in `MAS 99` are listed above the graph, not drawn.
- Regions that no script leads to or from are in a row of their own at
  the bottom.
- A region stands on the side its exits are on, as far as the lines
  allow. It is not a map of the land.

The page is one inline SVG without JavaScript. The same install always
gives the same page; placing the regions takes a few seconds.

### Cross-section nav

Every page carries a top nav bar linking back to the root index,
the game index, and the three section pages. The dialog page is
the existing `dialog-extract --format html` output post-edited to
add the nav bar without rewriting its body.

### Tool discovery

Uses the newer of `<workspace-root>/target/release/<binary>` and
`target/debug/<binary>`, then `$PATH`. Debug builds are much slower.
Python tools resolve to
`<workspace-root>/tools/<crate>/<name>.py` and run under the
Python that runs atlas. A missing tool prints a warning, and its
section is left out of the navigation. A tool that fails is
reported on stderr and on that section's page. If the site cannot be
written, atlas stops with exit code 2.

`atlas.py --selftest` builds a site from stub tools and follows
every link.

## What it does not do yet

- **Other cross-references** (a sprite's page
  linking to which regions use it, a dialog NPC linking to
  their portrait). The per-section pages are independent.
  Cross-references need the entity-table / OJFF /
  speaker catalogues to align first.
- **Search**. The site is static, with no JavaScript.
- **Save-state inspector**. Will consume `save-inspect`
  output once a played-save corpus exists for both games.
- **GPL chunk index**. Will consume `gpl-disasm --json` plus
  the curated symbol catalogues from `tools/gpl-disasm/syms/`.
- **GitHub Pages publish**. Generates locally; CI publishing
  comes later.
- **Per-frame animated sprites**. Each chunk currently shows
  only its first frame; `image-extract --frames-all` output
  is the next obvious enrichment.

## Why this exists

Before atlas, "look at all the sprites" meant a one-shot
`image-extract --all` + `xdg-open` per file. "Read all the
dialog" meant running dialog-extract with the right flags and
grep'ing the JSON. atlas drops the whole game on disk as
browsable HTML in one command. The modder workflow becomes
"open `index.html`, click around, find the thing, then drop
to the underlying tool to edit." The mod author's "what is
already here?" question gets a visual answer.
