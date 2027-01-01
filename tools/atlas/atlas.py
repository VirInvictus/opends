#!/usr/bin/env python3
"""atlas: static-HTML site generator for an OpenDS toolkit run.

Ingests the toolkit's per-tool outputs (sprites from image-extract,
region maps from region-render, dialog from dialog-extract) and
produces a browsable directory of HTML pages. Drops on disk; opens
directly via `file://`; no JavaScript, no external assets.

Usage:

    python3 atlas.py build --games-dir <dir> -o <site-dir>

Finds each install by its DSUN.EXE and the files beside it by their DOS
names, in any case. Drives the underlying tools as subprocesses; falls
back to skipping a section if the tool isn't available or fails.

Stdlib-only; no third-party deps.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote

HERE = Path(__file__).resolve().parent
VERSION = (HERE / "VERSION").read_text().strip()
WORKSPACE_ROOT = HERE.parent.parent

# ----- shared HTML chrome -----

CSS = """
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
       max-width: 1200px; margin: 2em auto; padding: 0 1em; line-height: 1.5;
       color: #1a1a1a; background: #fafafa; }
h1 { border-bottom: 2px solid #333; padding-bottom: 0.3em; }
h2 { margin-top: 2em; border-bottom: 1px solid #ccc; padding-bottom: 0.2em; }
nav { background: #2a4d6e; color: #fafafa; padding: 0.8em 1em; border-radius: 4px;
      margin-bottom: 1em; }
nav a { color: #fafafa; margin-right: 1em; text-decoration: none; font-weight: 600; }
nav a:hover { text-decoration: underline; }
.stat { display: inline-block; margin-right: 1.2em; color: #555; }
.stat strong { color: #1a1a1a; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
        gap: 0.5em; margin: 1em 0; }
.thumb { background: #fff; border: 1px solid #ccc; border-radius: 3px; padding: 0.3em;
         text-align: center; }
.thumb img { max-width: 100%; image-rendering: pixelated; display: block; margin: 0 auto; }
.thumb .label { font-size: 0.75em; color: #555; margin-top: 0.2em;
                font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; }
.region { margin: 1em 0; padding: 1em; background: #fff; border: 1px solid #ddd; }
.region img { max-width: 100%; image-rendering: pixelated; border: 1px solid #bbb; }
.region h3 { margin: 0 0 0.5em 0; }
.note { color: #555; font-style: italic; }
.warn { color: #a04040; background: #fbe7e7; padding: 0.4em 0.6em; border-radius: 3px; }
"""


def chrome_open(title: str, sections: list[tuple[str, str]]) -> str:
    """Page <head> + opening <body> + nav bar. `sections` is
    `[(label, relative_url), ...]` for the top-level nav.
    """
    return (
        f"<!doctype html>\n"
        f'<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f"<title>{escape(title)}</title>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n"
        f"{nav_bar(sections)}\n"
    )


def nav_bar(sections: list[tuple[str, str]]) -> str:
    links = "".join(
        f'<a href="{href(url)}">{escape(label)}</a>' for label, url in sections
    )
    return f"<nav>{links}</nav>"


def href(rel: str) -> str:
    """A relative file path as an attribute-safe URL."""
    return escape(quote(rel))


def chrome_close() -> str:
    return "</body></html>\n"


def escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# ----- tool discovery (mirrors the umbrella opends crate's pattern) -----


def find_binary(name: str) -> Path | None:
    """The newer workspace build, else $PATH."""
    built = [WORKSPACE_ROOT / "target" / p / name for p in ("release", "debug")]
    built = [p for p in built if p.is_file()]
    if built:
        return max(built, key=lambda p: p.stat().st_mtime)
    path = shutil.which(name)
    return Path(path) if path else None


def find_python_tool(crate_dir: str, script: str) -> Path | None:
    p = WORKSPACE_ROOT / "tools" / crate_dir / script
    return p if p.is_file() else None


# ----- game discovery -----


def dos_names(directory: Path) -> dict[str, list[Path]]:
    """The files in a folder by DOS name: upper case, whatever the disk
    says."""
    found: dict[str, list[Path]] = {}
    for path in sorted(directory.iterdir()):
        if path.is_file():
            found.setdefault(path.name.upper(), []).append(path)
    return found


def only(paths: list[Path]) -> Path | None:
    """The one file with a DOS name. Two that differ only by case raise
    ValueError, as in verify-install: the game would see one of them."""
    if len(paths) > 1:
        names = " and ".join(p.name for p in paths)
        raise ValueError(
            f"{paths[0].parent} holds {names}, which differ only by case;"
            " keep the one the game uses and move the other away"
        )
    return paths[0] if paths else None


class Install:
    """A game folder and the files in it that atlas reads."""

    def __init__(self, label: str, path: Path, names: dict[str, list[Path]]) -> None:
        self.label = label
        self.path = path
        self.resource = only(names.get("RESOURCE.GFF", []))
        self.gpldata = only(names.get("GPLDATA.GFF", []))
        # The marker extract-catalogue.py uses too; DS2 has OBJEX.GFF.
        self.is_ds1 = only(names.get("SEGOBJEX.GFF", [])) is not None
        only(names.get("OBJEX.GFF", []))  # read by region-render
        self.regions = {
            name.removesuffix(".GFF"): only(paths)
            for name, paths in names.items()
            if name.startswith("RGN") and name.endswith(".GFF")
        }


def discover_games(games_dir: Path) -> list[Install]:
    """Look for game install directories, by their DSUN.EXE. Common
    layouts: `<games_dir>/ds1/`, `<games_dir>/ds2/`, or the games_dir
    itself if it's a single install.
    """
    out = []
    for path in [games_dir, *sorted(p for p in games_dir.iterdir() if p.is_dir())]:
        try:
            names = dos_names(path)
        except PermissionError:
            continue  # some other folder; games_dir itself was just listed
        if only(names.get("DSUN.EXE", [])):
            # The label is a folder below -o: never "..", nor empty for ".".
            name = path.name if path.name not in ("", "..") else path.resolve().name
            out.append(Install(name or "game", path, names))
    return out


# ----- sprite gallery -----


def build_sprite_gallery(
    out_dir: Path,
    game_label: str,
    gff: Path,
    image_extract: Path,
    sections: list[tuple[str, str]],
) -> tuple[Path, int, int, str | None]:
    """Run `image-extract --all` against `gff` to produce a flat
    PNG directory, then render one HTML page indexing every
    successfully-decoded sprite. Returns
    `(html_path, sprite_count, skipped_count, error)`.
    """
    stem = gff.stem.upper()
    pngs_dir = out_dir / game_label / "sprites" / stem
    pngs_dir.mkdir(parents=True, exist_ok=True)
    # A failed run must not pass off the previous run's sprites.
    for stale in pngs_dir.glob("*.png"):
        stale.unlink()
    res = subprocess.run(
        [str(image_extract), "--all", f"--output={pngs_dir}", "--", str(gff)],
        capture_output=True,
        text=True,
    )
    error = None
    if res.returncode != 0:
        detail = (res.stderr.strip() or res.stdout.strip())[-400:]
        error = f"image-extract exited {res.returncode}: {detail}"
    written = sorted(p.name for p in pngs_dir.glob("*.png"))
    skipped = 0
    # image-extract prints per-failure warnings to stderr; count
    # them as "skipped" without parsing the message text.
    for line in res.stderr.splitlines():
        if "warn" in line.lower() or "skipped" in line.lower():
            skipped += 1

    html_path = out_dir / game_label / f"sprites-{stem}.html"
    parts = [chrome_open(f"sprites: {game_label} / {gff.name}", sections)]
    parts.append(f"<h1>Sprites: {escape(game_label)} / {escape(gff.name)}</h1>")
    parts.append(
        f'<p><span class="stat">decoded sprites: <strong>{len(written)}</strong></span>'
        f'<span class="stat">skipped: <strong>{skipped}</strong></span></p>'
    )
    if error:
        parts.append(f'<p class="warn">{escape(error)}</p>')
    if not written:
        parts.append(
            '<p class="warn">No sprites decoded; check that image-extract ran cleanly.</p>'
        )
    else:
        parts.append('<div class="grid">')
        for name in written:
            rel = href(f"sprites/{stem}/{name}")
            parts.append(
                f'<div class="thumb">'
                f'<a href="{rel}"><img src="{rel}" alt="{escape(name)}"></a>'
                f'<div class="label">{escape(name)}</div>'
                f"</div>"
            )
        parts.append("</div>")
    parts.append(chrome_close())
    html_path.write_text("".join(parts), encoding="utf-8")
    return html_path, len(written), skipped, error


# ----- region gallery -----


def region_number(stem: str) -> int | None:
    """DS1 names a region file after the region's number in hex."""
    try:
        return int(stem[3:], 16)
    except ValueError:
        return None


def read_exits(gpldata: Path) -> list[dict]:
    """The scripted exits of a DS1 install, from the script that also
    writes docs/catalogues/world-graph-ds1.md. ValueError says why not."""
    script = find_python_tool("gff-edit", "scripts/extract-catalogue.py")
    disasm = find_binary("gpl-disasm")
    if script is None or disasm is None:
        missing = "extract-catalogue.py" if script is None else "gpl-disasm"
        raise ValueError(f"{missing} not found")
    res = subprocess.run(
        [sys.executable, str(script), f"--gpl-disasm={disasm}", f"--exits={gpldata}"],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise ValueError(
            f"extract-catalogue.py exited {res.returncode}: {res.stderr.strip()[-400:]}"
        )
    return json.loads(res.stdout)


def exit_how(e: dict) -> str:
    """What the party does to take an exit, and where."""
    where = ",".join("?" if v is None else str(v) for v in e["where"][:2])
    if e["how"] == "walk":
        size = "x".join(str(v) for v in e["where"][2:]) or "1x1"
        return f"walk {e['side']} at {where} ({size})"
    return f"{e['how']} object {where}" if where else e["how"]


def exit_list(exits: list[dict], anchors: dict[int, str]) -> str:
    """One region's exits. A destination links to its map on this page, or
    is plain text when there is none."""
    items = []
    for e in exits:
        how = exit_how(e)
        for d in e["destinations"]:
            if d["region"] == e["region"]:
                continue
            number = "?" if d["region"] is None else d["region"]
            to = f"region {number}"
            if d["region"] in anchors:
                name = escape(anchors[d["region"]])
                to = f'<a href="#region-{number}">region {number} ({name})</a>'
            if d["x"] is not None and d["y"] is not None:
                to += f" at {d['x']},{d['y']}"
            if d["conditional"]:
                to += ' <span class="note">(conditional)</span>'
            items.append(f"<li>{escape(how)}: {to}</li>")
    return f"<ul>{''.join(dict.fromkeys(items))}</ul>"


EXITS_NOTE = (
    "Exits are read from the game's scripts and have not been checked in the "
    "running game. Places are in map cells. A conditional exit can depend on "
    "the story: a flag or number that the game keeps can block it or send the "
    "party elsewhere, or it exists only after something else has happened."
)


# ----- world graph (DS1) -----

SIDES = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "E": (1, 0)}
# One grid step, and the card in it: a 64:49 map with a line of text below.
STEP_X, STEP_Y = 200, 170
CARD_W, MAP_H, CARD_H = 128, 98, 118

GRAPH_CSS = """
body { max-width: none; }
.graph { overflow: auto; background: #fff; border: 1px solid #ddd; }
.graph svg { display: block; margin: 0 auto; }
.graph text { font: 12px system-ui, sans-serif; text-anchor: middle; fill: #1a1a1a; }
.card rect { fill: #fff; stroke: #888; }
.card.nomap rect { fill: #f2f2f2; }
a.card:hover rect, a.card:focus rect, .card:target rect { stroke: #2a4d6e; stroke-width: 3; }
.way path { fill: none; stroke: #2a4d6e; stroke-width: 2; }
.way.maybe path { stroke: #a8560f; stroke-dasharray: 7 4; }
.way path.hit { stroke: transparent; stroke-width: 14; stroke-dasharray: none;
                pointer-events: stroke; }
.way:hover path { stroke-width: 4; }
.way:hover path.hit { stroke-width: 14; }
.legend svg { vertical-align: middle; }
"""

MARKERS = "".join(
    f'<marker id="{name}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="11"'
    f' markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">'
    f'<path d="M0 0L10 5L0 10z" fill="{colour}"/></marker>'
    for name, colour in (("sure-tip", "#2a4d6e"), ("maybe-tip", "#a8560f"))
)


def region_ways(exits: list[dict]) -> dict[tuple[int, int], list[tuple[dict, dict]]]:
    """Every `(from, to)` pair of two known regions, with the exits and
    destinations behind it. MAS 99 is not a place, so it is left out."""
    ways: dict[tuple[int, int], list[tuple[dict, dict]]] = {}
    for e in exits:
        for d in e["destinations"]:
            if e["region"] != 99 and d["region"] not in (None, e["region"]):
                ways.setdefault((e["region"], d["region"]), []).append((e, d))
    return ways


def _turn(p: tuple, q: tuple, r: tuple) -> float:
    """Which side of the line p-q the point r is on, by sign."""
    return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])


def arrange(ways: dict) -> dict[int, tuple[int, int]]:
    """A grid cell for every region in `ways`: linked regions close
    together, a walk south leading down the page, few lines that cross or
    run behind a card. Simulated annealing with a fixed seed, so the same
    exits always give the same map; seed 2 gives the clearest one for 1.10."""
    links: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for (a, b), found in sorted(ways.items()):
        sign = 1 if a < b else -1
        sides = links.setdefault((min(a, b), max(a, b)), [])
        for side in sorted({e["side"] for e, _ in found if e["side"] in SIDES}):
            step = (sign * SIDES[side][0], sign * SIDES[side][1])
            if step not in sides:
                sides.append(step)
    nodes = sorted({n for link in links for n in link})
    width = math.ceil(math.sqrt(2 * len(nodes)))
    cells = [(x, y) for y in range(width) for x in range(width)]
    at = dict(zip(nodes, cells))
    who = {cell: n for n, cell in at.items()}
    near = {n: {link for link in links if n in link} for n in nodes}
    apart = {a: [b for b in links if not set(a) & set(b)] for a in links}

    def behind(a: tuple, b: tuple, p: tuple) -> int:
        """The cost of a line a-b that runs behind a card at p. Along a row
        or column it can bend around the card, elsewhere it mostly cannot."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        along = (p[0] - a[0]) * dx + (p[1] - a[1]) * dy
        square = dx * dx + dy * dy
        if not 0 < along < square or _turn(a, b, p) ** 2 >= 0.36 * square:
            return 0
        return 12 if dx and dy else 5

    def cost(moved: list[int]) -> float:
        """The part of the cost that depends on these regions."""
        mine = set().union(*(near[n] for n in moved))
        total = 0.0
        for link, sides in links.items():
            a, b = at[link[0]], at[link[1]]
            if link not in mine:
                total += sum(behind(a, b, at[n]) for n in moved)
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            total += length
            if sides:
                total += min(3 - 3 * (dx * x + dy * y) / length for x, y in sides)
            for other in apart[link]:
                if other in mine and other < link:
                    continue
                p, q = at[other[0]], at[other[1]]
                if (
                    _turn(a, b, p) * _turn(a, b, q) < 0
                    and _turn(p, q, a) * _turn(p, q, b) < 0
                ):
                    total += 3
            total += sum(behind(a, b, p) for n, p in at.items() if n not in link)
        return total

    def put(n: int, other: int | None, new: tuple, old: tuple) -> None:
        at[n], who[new] = new, n
        if other is None:
            del who[old]
        else:
            at[other], who[old] = old, other

    rng = random.Random(2)
    rounds = min(1000 * len(nodes), 30000)
    for i in range(rounds):
        heat = 3 * (1 - i / rounds) ** 2 + 0.02
        n = nodes[int(rng.random() * len(nodes))]
        new, old = cells[int(rng.random() * len(cells))], at[n]
        if new == old:
            continue
        other = who.get(new)
        moved = [n] if other is None else [n, other]
        before = cost(moved)
        put(n, other, new, old)
        worse = cost(moved) - before
        if worse > 0 and rng.random() >= math.exp(-worse / heat):
            at[n], who[old] = old, n
            if other is None:
                del who[new]
            else:
                at[other], who[new] = new, other

    # Close up the rows and columns nobody is in.
    columns = {x: i for i, x in enumerate(sorted({x for x, _ in at.values()}))}
    rows = {y: i for i, y in enumerate(sorted({y for _, y in at.values()}))}
    return {n: (columns[x], rows[y]) for n, (x, y) in at.items()}


def on_card(point: tuple, cell: tuple, margin: float) -> bool:
    return (
        abs(point[0] - (cell[0] + 0.5) * STEP_X) < CARD_W / 2 + margin
        and abs(point[1] - (cell[1] + 0.5) * STEP_Y) < CARD_H / 2 + margin
    )


def graph_line(a: tuple, b: tuple, cells: list[tuple]) -> list[tuple]:
    """Points from the edge of card a to the edge of card b: a straight line,
    or the flattest curve that keeps clear of the other cards."""
    (ax, ay), (bx, by) = (((x + 0.5) * STEP_X, (y + 0.5) * STEP_Y) for x, y in (a, b))
    length = math.hypot(bx - ax, by - ay)
    others = [c for c in cells if c not in (a, b)]
    straight = []
    for bend in (0, 60, -60, 90, -90, 120, -120, 180, -180):
        # The control point of a quadratic curve, beside the middle.
        cx = (ax + bx) / 2 - (by - ay) / length * 2 * bend
        cy = (ay + by) / 2 + (bx - ax) / length * 2 * bend
        points = []
        for i in range(201):
            t = i / 200
            p, q, r = (1 - t) ** 2, 2 * t * (1 - t), t * t
            points.append((p * ax + q * cx + r * bx, p * ay + q * cy + r * by))
        points = [p for p in points if not on_card(p, a, 3) and not on_card(p, b, 3)]
        straight = straight or points
        if not any(on_card(p, c, 4) for p in points for c in others):
            return points
    return straight


def line_path(points: list[tuple]) -> str:
    """SVG path data, with every eighth point and the last."""
    kept = [*points[:-4:8], points[-1]]
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in kept)


def build_world_graph(
    html_path: Path,
    game_label: str,
    ways: dict,
    everywhere: list[int],
    anchors: dict[int, str],
    sections: list[tuple[str, str]],
) -> set[int]:
    """One page with every region as a card and every scripted exit as an
    arrow. `html_path` is beside the maps, one folder below regions.html.
    Returns the regions that have a card."""
    at = arrange(ways)
    columns = 1 + max(x for x, _ in at.values())
    alone = sorted(set(anchors) - set(at))
    bottom = 1 + max(y for _, y in at.values())
    for i, n in enumerate(alone):
        at[n] = (i % columns, bottom + i // columns)
    width = columns * STEP_X
    height = (1 + max(y for _, y in at.values())) * STEP_Y

    parts = [
        chrome_open(
            f"world graph: {game_label}", [(t, f"../{u}") for t, u in sections]
        ).replace("</style>", f"{GRAPH_CSS}</style>", 1)
    ]
    parts.append(f"<h1>World graph: {escape(game_label)}</h1>")
    parts.append(
        '<p class="note">How the regions connect, according to the scripts. Not '
        "checked in the running game. Where a region stands follows the side of "
        "the map its exits are on, as far as the lines allow; it is not a map of "
        "the land. Click a region for its map, or point at an arrow for the exits "
        "behind it.</p>"
    )
    sample = (
        '<svg width="60" height="14"><g class="way{0}"><path d="M2 7L56 7" '
        'marker-end="url(#{1}-tip)"/></g></svg>'
    )
    parts.append(
        f'<p class="legend">{sample.format("", "sure")} always open &nbsp; '
        f"{sample.format(' maybe', 'maybe')} conditional: can depend on the story</p>"
    )
    if everywhere:
        names = []
        for n in everywhere:
            link = href("../regions.html") + f"#region-{n}"
            names.append(f'<a href="{link}">{n}</a>' if n in anchors else str(n))
        parts.append(
            f"<p>Not drawn: the script that runs in every region (MAS 99) can also "
            f"send the party to region {', '.join(names)}.</p>"
        )
    parts.append(
        f'<div class="graph"><svg width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"><defs>{MARKERS}</defs>'
    )
    for (a, b), found in sorted(ways.items()):
        sure = any(not d["conditional"] for _, d in found)
        lines = [f"Region {a} to region {b}"]
        for e, d in found:
            maybe = " (conditional)" if d["conditional"] else ""
            by = f", {e['handler']}" if e["handler"] else ""
            lines.append(f"{exit_how(e)}{by}{maybe}")
        title = escape("\n".join(dict.fromkeys(lines)))
        # With a way back, each direction draws the half at its own end.
        points = graph_line(at[min(a, b)], at[max(a, b)], list(at.values()))
        if a > b:
            points.reverse()
        if (b, a) in ways:
            points = points[(len(points) - 1) // 2 :]
        line = line_path(points)
        kind, tip = ("way", "sure") if sure else ("way maybe", "maybe")
        parts.append(
            f'<g class="{kind}"><title>{title}</title><path class="hit" d="{line}"/>'
            f'<path d="{line}" marker-end="url(#{tip}-tip)"/></g>'
        )
    for n, (x, y) in sorted(at.items()):
        left = x * STEP_X + (STEP_X - CARD_W) / 2
        top = y * STEP_Y + (STEP_Y - CARD_H) / 2
        box = f'<rect x="{left}" y="{top}" width="{CARD_W}" height="{CARD_H}"/>'
        text = f'<text x="{left + CARD_W / 2}" y="{top + CARD_H - 6}">'
        if n in anchors:
            parts.append(
                f'<a class="card" id="region-{n}" '
                f'href="{href("../regions.html")}#region-{n}">{box}'
                f'<image href="{href(anchors[n] + ".png")}" x="{left}" y="{top}" '
                f'width="{CARD_W}" height="{MAP_H}"/>'
                f"{text}region {n} ({escape(anchors[n])})</text></a>"
            )
        else:
            parts.append(
                f'<g class="card nomap" id="region-{n}">{box}'
                f"{text}region {n} (no map)</text></g>"
            )
    parts.append("</svg></div>")
    if alone:
        parts.append(
            '<p class="note">Regions without an arrow: no script was found that '
            "leads in or out.</p>"
        )
    parts.append(chrome_close())
    html_path.write_text("".join(parts), encoding="utf-8")
    return set(at)


def build_region_gallery(
    out_dir: Path,
    game_label: str,
    regions: dict[str, Path],
    region_render: Path,
    sections: list[tuple[str, str]],
    exits: list[dict] | None = None,
    exits_error: str | None = None,
) -> tuple[Path, int, int]:
    """Render each RGN*.GFF into a PNG and build an index page. `exits`
    (DS1 only) adds the ways out of each region and the world graph."""
    pngs_dir = out_dir / game_label / "regions"
    pngs_dir.mkdir(parents=True, exist_ok=True)
    # Maps of an earlier run: the region may be gone or fail now.
    for stale in pngs_dir.glob("*.png"):
        stale.unlink()
    graph = pngs_dir / "world-graph.html"
    graph.unlink(missing_ok=True)
    rendered: list[str] = []
    failed: list[tuple[str, str]] = []
    for stem, rgn in sorted(regions.items()):
        out_png = pngs_dir / f"{stem}.png"
        cmd = [str(region_render), f"--output={out_png}", "--", str(rgn)]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0 and out_png.is_file():
            rendered.append(stem)
        else:
            failed.append((rgn.name, (res.stderr.strip() or res.stdout.strip())[:200]))

    leaving: dict[int, list[dict]] = {}
    for e in exits or []:
        if any(d["region"] != e["region"] for d in e["destinations"]):
            leaving.setdefault(e["region"], []).append(e)
    numbers = {stem: region_number(stem) for stem in rendered} if exits else {}
    anchors = {n: stem for stem, n in numbers.items() if n is not None}
    on_graph: set[int] = set()
    if ways := region_ways(exits or []):
        from_99 = [d["region"] for e in leaving.get(99, []) for d in e["destinations"]]
        everywhere = sorted({n for n in from_99 if n not in (None, 99)})
        on_graph = build_world_graph(
            graph, game_label, ways, everywhere, anchors, sections
        )

    html_path = out_dir / game_label / "regions.html"
    parts = [chrome_open(f"regions: {game_label}", sections)]
    parts.append(f"<h1>Regions: {escape(game_label)}</h1>")
    parts.append(
        f'<p><span class="stat">rendered: <strong>{len(rendered)}</strong></span>'
        f'<span class="stat">failed: <strong>{len(failed)}</strong></span></p>'
    )
    if exits_error:
        parts.append(f'<p class="warn">No exits: {escape(exits_error)}</p>')
    if on_graph:
        parts.append(
            '<p><a href="regions/world-graph.html">World graph</a>: every region '
            "and the exits between them on one page.</p>"
        )
    if leaving:
        parts.append(f'<p class="note">{escape(EXITS_NOTE)}</p>')
    if 99 in leaving:
        # MAS 99 runs in every region (docs/catalogues/world-graph-ds1.md).
        parts.append(
            f'<div class="region"><h3>Exits from every region</h3>'
            f"{exit_list(leaving.pop(99), anchors)}</div>"
        )
    for stem in rendered:
        rel = href(f"regions/{stem}.png")
        number = numbers.get(stem)
        anchor, title, ways = "", escape(stem), ""
        if number is not None and anchors[number] == stem:
            anchor = f' id="region-{number}"'
            title += f" (region {number})"
            if number in leaving:
                ways = f"<h4>Exits</h4>{exit_list(leaving.pop(number), anchors)}"
            if number in on_graph:
                link = f"regions/world-graph.html#region-{number}"
                ways += f'<p><a href="{link}">On the world graph</a></p>'
        parts.append(
            f'<div class="region"{anchor}><h3>{title}</h3>'
            f'<a href="{rel}"><img src="{rel}" alt="{escape(stem)}"></a>'
            f"{ways}</div>"
        )
    for number, ways in sorted(leaving.items()):
        parts.append(
            f'<div class="region"><h3>Region {number} (no map)</h3>'
            f"<h4>Exits</h4>{exit_list(ways, anchors)}</div>"
        )
    for name, err in failed:
        parts.append(
            f'<div class="warn">region-render failed on {escape(name)}: <code>{escape(err)}</code></div>'
        )
    parts.append(chrome_close())
    html_path.write_text("".join(parts), encoding="utf-8")
    return html_path, len(rendered), len(failed)


# ----- dialog -----


def build_dialog_page(
    out_dir: Path,
    game_label: str,
    gpldata: Path,
    text_source: Path,
    dialog_extract: Path,
    sections: list[tuple[str, str]],
) -> tuple[Path, bool]:
    """Drive `dialog-extract --format html` and stash the result.
    Wraps in our nav chrome by sandwiching its <body> into ours.
    """
    raw_html_path = out_dir / game_label / "dialog-raw.html"
    raw_html_path.parent.mkdir(parents=True, exist_ok=True)
    raw_html_path.unlink(missing_ok=True)
    res = subprocess.run(
        [
            sys.executable,
            str(dialog_extract),
            f"--text-source={text_source}",
            "--format=html",
            f"--output={raw_html_path}",
            "--",
            str(gpldata),
        ],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not raw_html_path.is_file():
        # A stub explaining the failure, at the name every nav bar links.
        parts = [chrome_open(f"dialog: {game_label} (FAILED)", sections)]
        parts.append(f"<h1>Dialog: {escape(game_label)}</h1>")
        parts.append(
            f'<p class="warn">dialog-extract failed: <code>{escape((res.stderr or res.stdout)[:400])}</code></p>'
        )
        parts.append(chrome_close())
        raw_html_path.write_text("".join(parts), encoding="utf-8")
        return raw_html_path, False

    # The raw HTML is already a complete page; we leave it alone
    # and link to it directly from the index. The nav-chrome
    # wrapping pass adds the cross-section nav bar by
    # post-editing the <body> tag.
    body = raw_html_path.read_text(encoding="utf-8")
    body = body.replace("<body>", f"<body>\n{nav_bar(sections)}\n", 1)
    # Inject our shared CSS (after the existing one).
    body = body.replace("</style>", f"</style>\n<style>{CSS}</style>", 1)
    raw_html_path.write_text(body, encoding="utf-8")
    return raw_html_path, True


# ----- index -----


def build_index(
    out_dir: Path,
    game_label: str,
    summary: dict,
    sections: list[tuple[str, str]],
) -> Path:
    """Per-game landing page summarising the sections."""
    html_path = out_dir / game_label / "index.html"
    parts = [chrome_open(f"atlas: {game_label}", sections)]
    parts.append(f"<h1>OpenDS atlas: {escape(game_label)}</h1>")
    parts.append(
        f'<p class="note">Generated by tools/atlas/ v{VERSION}. '
        f"Static HTML; opens via file://; no JavaScript.</p>"
    )
    parts.append("<h2>Sections</h2><ul>")
    if summary.get("sprite_html"):
        s = summary["sprite_html"]
        parts.append(
            f'<li><a href="{href(Path(s["path"]).name)}">Sprites</a>: '
            f"{s['count']} decoded, {s['skipped']} skipped (per source GFF).</li>"
        )
    if summary.get("regions"):
        r = summary["regions"]
        parts.append(
            f'<li><a href="regions.html">Regions</a>: {r["count"]} rendered, '
            f"{r['failed']} failed.</li>"
        )
    if summary.get("dialog"):
        d = summary["dialog"]
        if d["ok"]:
            parts.append(
                f'<li><a href="{href(Path(d["path"]).name)}">Dialog</a>: '
                f"every NPC line as a single browsable page.</li>"
            )
        else:
            parts.append(
                f'<li><a href="{href(Path(d["path"]).name)}">Dialog (failed)</a></li>'
            )
    parts.append("</ul>")
    parts.append(chrome_close())
    html_path.write_text("".join(parts), encoding="utf-8")
    return html_path


def build_root_index(out_dir: Path, games: list[Install]) -> Path:
    """The single entry-point page linking to every per-game index."""
    nav_sections = [("Home", "index.html")]
    html_path = out_dir / "index.html"
    parts = [chrome_open("OpenDS atlas", nav_sections)]
    parts.append("<h1>OpenDS atlas</h1>")
    parts.append(
        f'<p class="note">Generated by tools/atlas/ v{VERSION}. '
        f"Run <code>atlas build --games-dir DIR -o OUT</code> to rebuild.</p>"
    )
    parts.append("<h2>Games</h2><ul>")
    for game in games:
        link = href(f"{game.label}/index.html")
        parts.append(f'<li><a href="{link}">{escape(game.label)}</a></li>')
    parts.append("</ul>")
    parts.append("<h2>About</h2>")
    parts.append(
        "<p>This static site is the umbrella browser for an OpenDS toolkit run. "
        "Sprites come from <code>image-extract --all</code>; regions from "
        "<code>region-render</code>; dialog from "
        "<code>dialog-extract --format html</code>. Every link is local; no network needed.</p>"
    )
    parts.append(chrome_close())
    html_path.write_text("".join(parts), encoding="utf-8")
    return html_path


# ----- driver -----


def cmd_build(args: argparse.Namespace) -> int:
    out_dir: Path = args.output
    games_dir: Path = args.games_dir

    image_extract = find_binary("image-extract")
    region_render = find_binary("region-render")
    dialog_extract = find_python_tool("dialog-extract", "dialog-extract.py")

    try:
        games = discover_games(games_dir)
    except (OSError, ValueError) as exc:
        print(f"error: --games-dir: {exc}", file=sys.stderr)
        return 2
    if not games:
        print(
            f"error: no game installs found under {games_dir} (looking for DSUN.EXE)",
            file=sys.stderr,
        )
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"atlas: building site at {out_dir}")
    print(f"atlas: found {len(games)} game(s): {', '.join(g.label for g in games)}")
    if image_extract is None:
        print("atlas: WARN image-extract not found; sprites skipped", file=sys.stderr)
    if region_render is None:
        print("atlas: WARN region-render not found; regions skipped", file=sys.stderr)
    if dialog_extract is None:
        print(
            "atlas: WARN dialog-extract.py not found; dialog skipped", file=sys.stderr
        )

    for game in games:
        label = game.label
        print(f"atlas: --- {label} ({game.path}) ---")
        resource, gpldata, rgns = game.resource, game.gpldata, game.regions
        # Link only the sections this run builds.
        sections = [("Home", "../index.html"), ("Game", "index.html")]
        if image_extract and resource:
            sections.append(("Sprites", "sprites-RESOURCE.html"))
        if region_render and rgns:
            sections.append(("Regions", "regions.html"))
        if dialog_extract and gpldata and resource:
            sections.append(("Dialog", "dialog-raw.html"))
        summary: dict = {}
        (out_dir / label).mkdir(parents=True, exist_ok=True)

        # Sprites from RESOURCE.GFF (the densest source).
        if image_extract and resource:
            print(f"  sprites: extracting {resource.name}...")
            html, count, skipped, error = build_sprite_gallery(
                out_dir,
                label,
                resource,
                image_extract,
                sections,
            )
            summary["sprite_html"] = {
                "path": str(html),
                "count": count,
                "skipped": skipped,
            }
            print(f"    -> {count} sprites, {skipped} skipped")
            if error:
                print(f"atlas: WARN {error}", file=sys.stderr)

        # Regions: every RGN*.GFF.
        if region_render and rgns:
            print(f"  regions: rendering {len(rgns)} regions...")
            exits, exits_error = None, None
            if game.is_ds1 and gpldata:
                try:
                    exits = read_exits(gpldata)
                except ValueError as exc:
                    exits_error = str(exc)
                    print(f"atlas: WARN no exits: {exc}", file=sys.stderr)
            html, count, failed = build_region_gallery(
                out_dir,
                label,
                rgns,
                region_render,
                sections,
                exits,
                exits_error,
            )
            summary["regions"] = {"count": count, "failed": failed}
            print(f"    -> {count} rendered, {failed} failed")

        # Dialog: drive dialog-extract on GPLDATA.GFF.
        if dialog_extract and gpldata and resource:
            print(f"  dialog: extracting {gpldata.name}...")
            html, ok = build_dialog_page(
                out_dir,
                label,
                gpldata,
                resource,
                dialog_extract,
                sections,
            )
            summary["dialog"] = {"path": str(html), "ok": ok}
            print(f"    -> {'ok' if ok else 'FAILED'}")

        build_index(out_dir, label, summary, sections)

    build_root_index(out_dir, games)
    print(f"atlas: site ready. open {out_dir / 'index.html'}")
    return 0


class _Links(HTMLParser):
    """Collect every href, src and id on a page."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        self.links += [v or "" for k, v in attrs if k in ("href", "src")]
        self.ids += [v or "" for k, v in attrs if k == "id"]


# Stand-ins for the wrapped tools. FAIL in the environment makes them fail
# the way a real tool does; FAIL_REGION names one region that fails.
_STUB_ARGS = """import argparse, json, os, pathlib, sys
p = argparse.ArgumentParser()
p.add_argument("--output", type=pathlib.Path)
for flag in ("--text-source", "--format", "--exits", "--gpl-disasm"):
    p.add_argument(flag)
p.add_argument("--all", action="store_true")
p.add_argument("game_file", nargs="?")
a = p.parse_args()
for name in (a.game_file, a.text_source, a.exits):
    if name and not pathlib.Path(name).is_file(): sys.exit(f"no file {name}")
"""
_STUB_SPRITES = """
if os.environ.get("FAIL"): sys.exit("bad <chunk>")
(a.output / 'a "b" #1.png').write_bytes(b"png")
"""
_STUB_REGION = """
if a.game_file.endswith(os.environ.get("FAIL_REGION", "?")): sys.exit("bad map")
a.output.write_bytes(b"png")
"""
_STUB_DIALOG = """
if os.environ.get("FAIL"): sys.exit("bad dialog")
a.output.write_text("<style></style><body>hi</body>")
"""
_STUB_EXITS = """
if os.environ.get("FAIL"): sys.exit("bad script")
def way(region, how, side, where, *to):
    return {"region": region, "how": how, "side": side, "where": where,
            "registered": "", "handler": "GPL-9@0x0001" if side else "", "destinations": [
                dict(zip(("region", "x", "y", "conditional"), d)) for d in to]}
print(json.dumps([
    way(1, "walk", "W", [2, 3, 4, 5], [42, 8, 9, False], [1, 6, 6, True]),
    way(42, "use", None, [-7], [1, None, None, True], [77, 1, 1, False]),
    way(50, "talk", None, [-8], [1, 5, 5, True]),
    way(99, "use", None, [-9], [42, 3, 3, True]),
]))
"""


def selftest() -> int:
    """Build whole sites from stub tools and follow every link (#87)."""
    global WORKSPACE_ROOT, find_binary, find_python_tool
    real = WORKSPACE_ROOT, find_binary, find_python_tool
    start = Path.cwd()
    failures = []

    def ok(label: str, cond: bool) -> None:
        print(f"  {'PASS' if cond else 'FAIL'}: {label}")
        if not cond:
            failures.append(label)

    def install(path: Path, *names: str) -> None:
        path.mkdir(parents=True)
        for name in names:
            (path / name).write_bytes(b"")

    def run(games: Path, out: Path) -> tuple[int, str]:
        log = io.StringIO()
        with contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            rc = main(["build", f"--games-dir={games}", f"--output={out}"])
        return rc, log.getvalue()

    def parsed(page: Path) -> _Links:
        parser = _Links()
        parser.feed(page.read_text(encoding="utf-8"))
        return parser

    def broken_links(out: Path) -> list[str]:
        bad = []
        for page in out.rglob("*.html"):
            for link in parsed(page).links:
                name, _, anchor = link.partition("#")
                target = page.parent / unquote(name) if name else page
                if not target.is_file() or (
                    anchor and anchor not in parsed(target).ids
                ):
                    bad.append(f"{page.name}: {link}")
        return bad

    def nav_targets(page: Path) -> list[str]:
        parser = _Links()
        nav = page.read_text(encoding="utf-8").split("<nav>")[1].split("</nav>")[0]
        parser.feed(nav)
        return parser.links

    five = [
        "../index.html",
        "index.html",
        "sprites-RESOURCE.html",
        "regions.html",
        "dialog-raw.html",
    ]

    with tempfile.TemporaryDirectory(prefix="atlas-selftest-") as td:
        tmp = Path(td)
        label = 'd"s & <1>'
        upper = ("DSUN.EXE", "RESOURCE.GFF", "GPLDATA.GFF", 'RGN"01.GFF', "RGN2A.GFF")
        install(tmp / "games" / label, *upper)
        tools = {}
        for name, body in (
            ("image-extract", _STUB_SPRITES),
            ("region-render", _STUB_REGION),
            ("dialog-extract.py", _STUB_DIALOG),
            ("scripts/extract-catalogue.py", _STUB_EXITS),
            ("gpl-disasm", ""),
        ):
            tools[name] = tmp / Path(name).name
            tools[name].write_text(f"#!{sys.executable}\n{_STUB_ARGS}{body}")
            tools[name].chmod(0o755)

        try:
            # opends #177: a stale release build must not win.
            WORKSPACE_ROOT = tmp / "workspace"
            for newer, older in (("debug", "release"), ("release", "debug")):
                for age, profile in enumerate((newer, older)):
                    built = WORKSPACE_ROOT / "target" / profile / "tool"
                    built.parent.mkdir(parents=True, exist_ok=True)
                    built.write_bytes(b"")
                    os.utime(built, (200 - age, 200 - age))
                ok(
                    f"a newer {newer} build is used",
                    find_binary("tool") == WORKSPACE_ROOT / "target" / newer / "tool",
                )

            find_binary = tools.get
            find_python_tool = lambda _dir, script: tools.get(script)  # noqa: E731
            out = tmp / "site"
            rc, _ = run(tmp / "games", out)
            ok("build exits 0", rc == 0)
            ok(f"every link resolves {broken_links(out)}", not broken_links(out))
            ok(
                "region-render picks the palette",
                (out / label / "regions" / "RGN2A.png").is_file(),
            )
            ok(
                "the dialog page links all five sections",
                nav_targets(out / label / "dialog-raw.html") == five,
            )
            ok(
                "no exits outside DS1",
                "Exits" not in (out / label / "regions.html").read_text(),
            )

            os.environ["FAIL"] = "1"
            rc, text = run(tmp / "games", out)
            page = (out / label / "sprites-RESOURCE.html").read_text()
            ok(
                "a failed image-extract is reported",
                rc == 0 and "image-extract exited 1" in text,
            )
            ok(
                "its page says so and shows no stale sprites",
                "bad &lt;chunk&gt;" in page and "<img" not in page,
            )
            ok(
                "a failed dialog-extract leaves a linked stub",
                "bad dialog" in (out / label / "dialog-raw.html").read_text()
                and not broken_links(out),
            )
            del os.environ["FAIL"]

            # opends #116: names in any case, as a single install and below
            # the root; two files for one name are refused.
            lower = ("dsun.exe", "resource.gff", "gpldata.gff", "rgn01.gff")
            install(tmp / "low", *lower, "segobjex.gff")
            install(tmp / "mix" / "g", "Dsun.exe", "Resource.GFF", *lower[2:], "x.txt")
            for root, name in (("low", "low"), ("mix", "g")):
                out = tmp / f"site-{root}"
                rc, text = run(tmp / root, out)
                ok(
                    f"{root}: all sections of an install in other case",
                    rc == 0
                    and nav_targets(out / name / "index.html") == five
                    and (out / name / "regions" / "RGN01.png").is_file()
                    and not broken_links(out),
                )
            (tmp / "low" / "RGN01.GFF").write_bytes(b"")
            if len(list((tmp / "low").iterdir())) == 6:  # else: case is ignored
                rc, text = run(tmp / "low", tmp / "refused")
                ok(
                    "two files for one DOS name are refused",
                    rc == 2
                    and "RGN01.GFF and rgn01.gff" in text
                    and not (tmp / "refused").exists(),
                )

            # opends #158
            rc, text = run(tmp / "nowhere", tmp / "refused")
            ok(
                "a missing games folder is an error",
                rc == 2 and "nowhere" in text and not (tmp / "refused").exists(),
            )

            # opends #168
            install(tmp / "up" / "game", "DSUN.EXE", "RESOURCE.GFF", "GPLDATA.GFF")
            (tmp / "up" / "game" / "sub").mkdir()
            (tmp / "link").symlink_to(tmp / "up" / "game")
            for where, games, label in (
                (tmp / "up" / "game" / "sub", "..", "game"),
                (tmp / "up" / "game", ".", "game"),
                (tmp, "link", "link"),
            ):
                os.chdir(where)
                out = tmp / f"up-{label}{len(games)}" / "site"
                rc, _ = run(Path(games), out)
                ok(
                    f"--games-dir {games} stays inside the output folder",
                    rc == 0
                    and {p.name for p in out.iterdir()} == {"index.html", label}
                    and [p.name for p in out.parent.iterdir()] == ["site"]
                    and not broken_links(out),
                )
            os.chdir(start)
            for name in ("a-file", "a-file/below"):
                (tmp / "a-file").write_bytes(b"mine")
                rc, text = run(tmp / "up", tmp / name)
                ok(
                    f"-o {name}: an error, not a traceback",
                    rc == 2
                    and "error: " in text
                    and (tmp / "a-file").read_bytes() == b"mine",
                )

            names = ("DSUN.EXE", "SEGOBJEX.GFF", "RESOURCE.GFF", "GPLDATA.GFF")
            install(tmp / "-games", *names, "RGN01.GFF", "RGN2A.GFF", "RGN02.GFF")
            os.chdir(tmp)
            out = Path("-site")
            rc, _ = run(Path("-games"), out)
            maps = out / "-games" / "regions"
            ok(
                "paths may start with a dash",
                rc == 0
                and len(list(maps.glob("*.png"))) == 3
                and not broken_links(out),
            )

            # opends #120
            page = (out / "-games" / "regions.html").read_text()
            to_42 = '<a href="#region-42">region 42 (RGN2A)</a>'
            to_1 = '<a href="#region-1">region 1 (RGN01)</a>'
            note = ' <span class="note">(conditional)</span>'
            wanted = {
                "an exit links to the map it leads to": f"<ul><li>walk W at 2,3 (4x5):"
                f" {to_42} at 8,9</li></ul>",
                "a conditional one says so": f"<ul><li>use object -7: {to_1}{note}</li>",
                "one without a map is plain text": "<li>use object -7: region 77 at 1,1"
                "</li></ul>",
                "MAS 99 counts for every region": "<h3>Exits from every region</h3><ul>"
                f"<li>use object -9: {to_42} at 3,3{note}</li></ul>",
                "a region without a map keeps its exits": "<h3>Region 50 (no map)</h3>",
            }
            for what, html in wanted.items():
                ok(what, html in page)

            # opends #174
            graph = (maps / "world-graph.html").read_text()
            sure = '<g class="way"><title>'
            maybe = '<g class="way maybe"><title>'
            wanted = {
                "a certain exit is a solid arrow": f"{sure}Region 1 to region 42\n"
                "walk W at 2,3 (4x5), GPL-9@0x0001</title>",
                "a conditional one is dashed": f"{maybe}Region 42 to region 1\nuse"
                " object -7 (conditional)</title>",
                "a card links to its map": '<a class="card" id="region-42" '
                'href="../regions.html#region-42">',
                "and shows it": '<image href="RGN2A.png"',
                "a region without a map has a plain card": '<g class="card nomap" '
                'id="region-77">',
                "one without exits has a card too": 'id="region-2"',
                "MAS 99 is named, not drawn": "(MAS 99) can also send the party to"
                ' region <a href="../regions.html#region-42">42</a>.',
            }
            for what, html in wanted.items():
                ok(f"world graph: {what}", html in graph)
            ok("world graph: no card for MAS 99", 'id="region-99"' not in graph)
            ok("world graph: one arrow per direction", graph.count("<title>R") == 4)
            ok(
                "world graph: the region page links to it",
                '<a href="regions/world-graph.html">' in page
                and page.count('href="regions/world-graph.html#region-') == 3,
            )
            ok(
                "world graph: its navigation goes one folder up",
                nav_targets(maps / "world-graph.html") == [f"../{t}" for t in five],
            )
            ok(
                "world graph: the same every time",
                run(Path("-games"), out)[0] == 0
                and (maps / "world-graph.html").read_text() == graph,
            )

            os.environ["FAIL_REGION"] = "RGN2A.GFF"
            (tmp / "-games" / "RGN02.GFF").unlink()
            run(Path("-games"), out)
            ok(
                "maps of an earlier run are removed",
                [p.name for p in maps.glob("*.png")] == ["RGN01.png"]
                and 'href="#region-42"'
                not in (maps.parent / "regions.html").read_text()
                and not broken_links(out),
            )
            os.environ["FAIL"] = "1"
            rc, text = run(Path("-games"), out)
            ok(
                "a failed exit scan is reported and the maps stay",
                rc == 0
                and "WARN no exits: extract-catalogue.py exited 1: bad script" in text
                and "bad script" in (maps.parent / "regions.html").read_text()
                and (maps / "RGN01.png").is_file()
                and not (maps / "world-graph.html").exists()
                and not broken_links(out),
            )
            del os.environ["FAIL"]

            # The layout: a cross of five regions, with exits on every side.
            around = {"N": 2, "S": 3, "W": 4, "E": 5}
            ways = {
                (1, n): [({"side": side}, {})] for side, n in sorted(around.items())
            }
            at = arrange(ways)
            x, y = at[1]
            ok(
                f"regions stand on the side their exit is on {at}",
                all(
                    at[n] == (x + SIDES[side][0], y + SIDES[side][1])
                    for side, n in around.items()
                ),
            )
            row = [(0, 0), (1, 0), (2, 0)]
            free, blocked = (graph_line(row[0], row[2], c) for c in (row[::2], row))
            ok(
                "a line with nothing in the way is straight",
                len({round(y, 6) for _, y in free}) == 1,
            )
            ok(
                "a line bends around a card in its way",
                any(on_card(p, row[1], 0) for p in free)
                and not any(on_card(p, row[1], 4) for p in blocked),
            )

            tools.clear()
            out = tmp / "bare"
            run(tmp / "games", out)
            ok("no tools: nothing links a missing page", not broken_links(out))
        finally:
            os.chdir(start)
            for name in ("FAIL", "FAIL_REGION"):
                os.environ.pop(name, None)
            WORKSPACE_ROOT, find_binary, find_python_tool = real

    print("SELFTEST FAIL" if failures else "SELFTEST OK")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    if (sys.argv[1:] if argv is None else argv) == ["--selftest"]:
        return selftest()
    p = argparse.ArgumentParser(prog="atlas", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=f"atlas {VERSION}")
    p.add_argument(
        "--selftest",
        action="store_true",
        help="build a synthetic site and check every link, then exit",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    pb = sub.add_parser("build", help="generate the static site")
    pb.add_argument(
        "--games-dir",
        type=Path,
        required=True,
        help="directory containing one or more game installs (DSUN.EXE marker)",
    )
    pb.add_argument(
        "-o",
        "--output",
        type=Path,
        required=True,
        help="output site directory (created if missing)",
    )
    args = p.parse_args(argv)
    if args.cmd == "build":
        try:
            return cmd_build(args)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
