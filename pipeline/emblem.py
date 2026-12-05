"""The emblem of a country with a `page` (DECISIONS A461): a hexagon in the gold and blue of usaciv's round emblem, with
the country's silhouette in it instead of usaciv's star. The United States keeps the star (web/index.html).

The silhouette is the outline of the country's largest group of touching hexes in world.json (mainland Spain, without
the islands, Ceuta and Melilla), simplified by Douglas-Peucker: the map's own geometry, so a new grid or border redraws
it. It is drawn as SVG (the favicon, the top bar's emblem and the share image's) and on core.raster's canvas (the PNG
icons and the social card, pipeline/card.py), from the same shapes.

Site files (pipeline/site.py `generated_files`): emblem.svg; favicon-32.png, with transparency, for browsers without
SVG favicons; apple-touch-icon.png, 180 px and opaque, as iOS asks. icon_links() is the head's links to them.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .core.geo import simplify
from .core.hexgrid import HexGrid, components
from .core.png import encode
from .core.raster import Canvas, hex_rgb

SVG, FAVICON, TOUCH_ICON = "emblem.svg", "favicon-32.png", "apple-touch-icon.png"
INK, GOLD, BLUE, CREAM = "#120d06", "#c9a45c", "#2a4d8f", "#f8f0d8"  # usaciv's emblem (web/index.html, card.py)
TOUCH_BACKGROUND = "#131e2a"  # the pages' theme-color
SIMPLIFY_KM = 12.0  # about a hex (10 km across): the coast keeps its capes and bays, not the steps of the hexes
# Each layer's radius against the outer hexagon's (pointy-top, like the map's hexes): the dark edge, the gold, the blue.
RINGS = ((INK, 1.0), (GOLD, 0.92), (BLUE, 0.78))
FIT_W, FIT_H = 1.46, 1.2  # the silhouette's box, in radii of the blue hexagon: inside it, clear of its sides
SVG_SIZE = 64


def outline(world: dict) -> list[tuple[float, float]]:
    """The simplified outer ring (map km, y down) of the country's largest group of touching hexes."""
    g = world["grid"]
    grid = HexGrid(g["radius"], g["cols"], g["rows"])
    land = [i for i, o in enumerate(world["owner"]) if o >= 0]
    group = set(max(components(land, grid.neighbours), key=len))
    corner = lambda x, y, k: (round(x + grid.radius * math.cos(math.radians(60 * k - 30)), 6),
                              round(y + grid.radius * math.sin(math.radians(60 * k - 30)), 6))
    # Each edge facing outside the group, from corner d to d + 1 of its hex (direction d, HexGrid.neighbour): clockwise
    # around the group on screen, so the edges chain into rings.
    after = {}
    for i in group:
        x, y = grid.center(*grid.col_row(i))
        for d in range(6):
            if grid.neighbour(i, d) not in group:
                after[corner(x, y, d)] = corner(x, y, d + 1)
    rings = []
    while after:
        start, ring = next(iter(after)), []
        p = start
        while p in after:
            ring.append(p)
            p = after.pop(p)
        rings.append(ring)
    ring = max(rings, key=lambda r: abs(_area(r)))
    return simplify(ring + ring[:1], SIMPLIFY_KM)[:-1]


def _area(ring) -> float:
    return sum(xa * yb - xb * ya for (xa, ya), (xb, yb) in zip(ring, ring[1:] + ring[:1])) / 2


def hexagon(cx: float, cy: float, r: float) -> list[tuple[float, float]]:
    """A pointy-top hexagon of circumradius r."""
    return [(cx + r * math.cos(math.radians(60 * k - 30)), cy + r * math.sin(math.radians(60 * k - 30))) for k in range(6)]


def shapes(ring: list[tuple[float, float]], cx: float, cy: float, r: float) -> list[tuple[str, list[tuple[float, float]]]]:
    """The emblem centred on (cx, cy), r the outer hexagon's circumradius, as (colour, polygon) from the bottom up."""
    layers = [(colour, hexagon(cx, cy, r * k)) for colour, k in RINGS]
    xs, ys = [x for x, _ in ring], [y for _, y in ring]
    blue = r * RINGS[-1][1]
    s = min(FIT_W * blue / (max(xs) - min(xs)), FIT_H * blue / (max(ys) - min(ys)))
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    return layers + [(CREAM, [(cx + (x - mx) * s, cy + (y - my) * s) for x, y in ring])]


def svg(ring: list[tuple[float, float]]) -> str:
    """The emblem as an SVG image, SVG_SIZE units square, with a size of its own: Firefox draws an SVG on a canvas (the
    share image, web/js/app/share.js) only when it has one."""
    h = SVG_SIZE / 2
    paths = "".join(f'<path fill="{colour}" d="M{"L".join(f"{x:.2f} {y:.2f}" for x, y in poly)}Z"/>'
                    for colour, poly in shapes(ring, h, h, h - 0.5))
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_SIZE}" height="{SVG_SIZE}" viewBox="0 0 {SVG_SIZE} {SVG_SIZE}">{paths}</svg>\n'


def draw(canvas: Canvas, ring, cx: float, cy: float, r: float) -> None:
    """The emblem on a canvas (pixels), centred on (cx, cy)."""
    for colour, poly in shapes(ring, cx, cy, r):
        canvas.fill([poly], hex_rgb(colour))


def png(ring, size: int, background: str | None = None) -> bytes:
    """The emblem as a size × size PNG: on `background`, or transparent around the hexagon without one. Transparency
    comes from drawing it on black and on white: where the two differ, the background shows through."""
    def drawn(colour) -> Canvas:
        canvas = Canvas(size, size, colour)
        draw(canvas, ring, size / 2, size / 2, size / 2 - 0.5 if background is None else size * 0.42)
        return canvas
    if background is not None:
        return drawn(hex_rgb(background)).png()
    black, white = drawn((0, 0, 0)).px, drawn((255, 255, 255)).px
    rgba = bytearray()
    for i in range(0, len(black), 3):
        a = 255 - (white[i] - black[i])
        rgba += bytes(min(255, round(black[i + k] * 255 / a)) if a else 0 for k in range(3)) + bytes([a])
    return encode(size, size, bytes(rgba), channels=4)


def ring_of(data_dir: Path) -> list[tuple[float, float]]:
    """The outline of the world.json in `data_dir`."""
    return outline(json.loads((data_dir / "world.json").read_text(encoding="utf-8")))


def files(data_dir: Path) -> dict:
    """The emblem's site files, by path, each made from the world.json in `data_dir` when asked for."""
    return {SVG: lambda: svg(ring_of(data_dir)).encode("utf-8"),
            FAVICON: lambda: png(ring_of(data_dir), 32),
            TOUCH_ICON: lambda: png(ring_of(data_dir), 180, TOUCH_BACKGROUND)}


def icon_links(prefix: str = "") -> str:
    """The head's links to the emblem's files, from a page `prefix` away from the site's root ("../")."""
    return (f'<link rel="icon" type="image/png" sizes="32x32" href="{prefix}{FAVICON}">\n'
            f'  <link rel="icon" type="image/svg+xml" href="{prefix}{SVG}">\n'
            f'  <link rel="apple-touch-icon" href="{prefix}{TOUCH_ICON}">')
