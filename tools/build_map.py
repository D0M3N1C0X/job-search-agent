#!/usr/bin/env python3
"""Draw the app's map of Europe: country outlines as SVG paths, small enough to travel with the page.

    npm pack world-atlas@2.0.2 && tar -xzf world-atlas-2.0.2.tgz
    python3 tools/build_map.py package/countries-50m.json

The outlines are Natural Earth's (public domain), as world-atlas packs them. They are projected with an
equal-area projection centred on Europe, so that a country's colour covers what the country covers, clipped to
the frame, and simplified border by border: two neighbours share the same simplified line, with no gap between
them. Where Natural Earth draws who controls a place today, the map follows what the UN recognises: Crimea is
drawn with Ukraine and the north of Cyprus with Cyprus. Writes docs/app/map.js. Run it again only to change the drawing: the result is committed.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "app" / "map.js"

# ISO 3166 numeric to the two letters the feed uses, and the names of the shapes that carry no number.
NAMED = {"Kosovo": "XK", "N. Cyprus": "CY"}
CODES = {"008": "AL", "020": "AD", "040": "AT", "056": "BE", "070": "BA", "100": "BG", "112": "BY", "191": "HR", "196": "CY",
         "203": "CZ", "208": "DK", "233": "EE", "246": "FI", "250": "FR", "276": "DE", "300": "GR", "348": "HU", "352": "IS",
         "372": "IE", "380": "IT", "428": "LV", "438": "LI", "440": "LT", "442": "LU", "470": "MT", "492": "MC", "498": "MD",
         "499": "ME", "528": "NL", "578": "NO", "616": "PL", "620": "PT", "642": "RO", "674": "SM", "688": "RS", "703": "SK",
         "705": "SI", "724": "ES", "752": "SE", "756": "CH", "804": "UA", "807": "MK", "826": "GB"}
# Drawn as land, never filled: what a map of Europe needs around it to be recognised.
AROUND = {"643", "792", "504", "012", "788", "434", "818", "760", "422", "376", "400", "368", "268", "051", "031", "234", "831", "832", "833", "248"}

LON, LAT = math.radians(12), math.radians(52)
WIDTH = 1000.0
WEST, EAST, SOUTH, NORTH = -0.340, 0.330, -0.302, 0.355      # the frame, in units of the Earth's radius
SCALE = WIDTH / (EAST - WEST)
HEIGHT = (NORTH - SOUTH) * SCALE
MARGIN = 12.0
TOLERANCE = 1.5                                             # how far a simplified border may stray
SPECK = 9.0                                                 # islands smaller than this are left out

Point = tuple[float, float]


def project(lon: float, lat: float) -> Point:
    """Lambert's azimuthal equal-area projection, in the map's own units."""
    lam, phi = math.radians(lon) - LON, math.radians(lat)
    k = 1 + math.sin(LAT) * math.sin(phi) + math.cos(LAT) * math.cos(phi) * math.cos(lam)
    k = math.sqrt(2 / max(k, 1e-6))
    x = k * math.cos(phi) * math.sin(lam)
    y = k * (math.cos(LAT) * math.sin(phi) - math.sin(LAT) * math.cos(phi) * math.cos(lam))
    return (x - WEST) * SCALE, (NORTH - y) * SCALE


CRIMEA = project(34.3, 45.3)


def simplify(points: list[Point], tolerance: float) -> list[Point]:
    """Douglas and Peucker: the fewest points whose line stays within `tolerance` of the original."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)

    def far(p: Point) -> float:
        if not length:
            return math.hypot(p[0] - ax, p[1] - ay)
        return abs(dy * (p[0] - ax) - dx * (p[1] - ay)) / length

    best = max(range(1, len(points) - 1), key=lambda i: far(points[i]))
    if far(points[best]) <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:best + 1], tolerance)[:-1] + simplify(points[best:], tolerance)


def clip(ring: list[Point]) -> list[Point]:
    """Sutherland and Hodgman: the part of a ring inside the frame and its margin."""
    edges = [(0, -MARGIN, 1), (0, WIDTH + MARGIN, -1), (1, -MARGIN, 1), (1, HEIGHT + MARGIN, -1)]
    for axis, limit, sign in edges:
        out: list[Point] = []
        for i, here in enumerate(ring):
            before = ring[i - 1]
            inside, was = sign * (here[axis] - limit) >= 0, sign * (before[axis] - limit) >= 0
            if inside != was:
                t = (limit - before[axis]) / (here[axis] - before[axis])
                out.append((before[0] + t * (here[0] - before[0]), before[1] + t * (here[1] - before[1])))
            if inside:
                out.append(here)
        ring = out
        if not ring:
            break
    return ring


def area(ring: list[Point]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1], strict=True)) / 2


def centre(ring: list[Point]) -> Point:
    whole = area(ring) * 6
    pairs = list(zip(ring, ring[1:] + ring[:1], strict=True))
    return (sum((a[0] + b[0]) * (a[0] * b[1] - b[0] * a[1]) for a, b in pairs) / whole,
            sum((a[1] + b[1]) * (a[0] * b[1] - b[0] * a[1]) for a, b in pairs) / whole)


def path(rings: list[list[Point]]) -> str:
    """Whole numbers, each point as the step from the one before: about a third of the size."""
    out = []
    for ring in rings:
        whole = [(round(x), round(y)) for x, y in ring]
        whole = [p for i, p in enumerate(whole) if p != whole[i - 1]]
        if len(whole) < 3:
            continue
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(whole, whole[1:], strict=False)]
        line = "".join(f"{x}{y}" if y < 0 else f"{x} {y}" for x, y in [steps[0]])
        for x, y in steps[1:]:
            line += (f"{x}" if x < 0 else f" {x}") + (f"{y}" if y < 0 else f" {y}")
        out.append(f"M{whole[0][0]} {whole[0][1]}l{line}z")
    return "".join(out)


def build(topology: dict) -> dict:
    scale, move = topology["transform"]["scale"], topology["transform"]["translate"]
    arcs, whole = [], []
    for arc in topology["arcs"]:
        x = y = 0
        points = []
        for dx, dy in arc:
            x, y = x + dx, y + dy
            points.append(project(x * scale[0] + move[0], y * scale[1] + move[1]))
        whole.append(points)
        closed = points[0] == points[-1] and len(points) > 3
        if closed:      # an island: split it in two, or its line would collapse on its one end
            far = max(range(len(points)), key=lambda i: math.dist(points[0], points[i]))
            arcs.append(simplify(points[:far + 1], TOLERANCE)[:-1] + simplify(points[far:], TOLERANCE))
        else:
            arcs.append(simplify(points, TOLERANCE))

    def ring_of(refs: list[int], lines: list[list[Point]]) -> list[Point]:
        ring: list[Point] = []
        for ref in refs:
            ring += (lines[ref] if ref >= 0 else lines[~ref][::-1])[:-1]
        return ring

    drawn: dict[str, list[list[Point]]] = {}
    around: list[list[Point]] = []
    for g in topology["objects"]["countries"]["geometries"]:
        code = CODES.get(str(g.get("id"))) or NAMED.get(g["properties"]["name"], "")
        if not code and str(g.get("id")) not in AROUND:
            continue
        polygons = g["arcs"] if g["type"] == "MultiPolygon" else [g["arcs"]]
        rings = [r for polygon in polygons for r in (clip(ring_of(refs, arcs)) for refs in polygon) if len(r) > 2]
        if code and not rings:      # Monaco: smaller than what simplifying may move, so as it is
            rings = [r for polygon in polygons for r in (clip(ring_of(refs, whole)) for refs in polygon) if len(r) > 2]
        for ring in rings:
            if code:
                drawn.setdefault(code, []).append(ring)
            elif math.dist(centre(ring), CRIMEA) < 15:
                drawn.setdefault("UA", []).append(ring)
            elif abs(area(ring)) >= SPECK:
                around.append(ring)
    shapes = {}
    for code, rings in sorted(drawn.items()):
        rings.sort(key=lambda r: -abs(area(r)))
        kept = [r for i, r in enumerate(rings) if i == 0 or abs(area(r)) >= SPECK]
        x, y = centre(kept[0])
        shapes[code] = {"d": path(kept), "x": round(x), "y": round(y), "size": round(math.sqrt(abs(area(kept[0]))))}
    return {"width": round(WIDTH), "height": round(HEIGHT), "around": path(around), "countries": shapes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("topology", type=Path, help="countries-50m.json from the world-atlas package")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    drawing = build(json.loads(args.topology.read_text(encoding="utf-8")))
    args.out.write_text("/* The map of Europe, drawn by tools/build_map.py from Natural Earth's outlines (public domain).\n"
                        "   Not written by hand: run the tool again to change it. */\n"
                        f"window.JSA_MAP = {json.dumps(drawing, separators=(',', ':'))};\n", encoding="utf-8")
    print(f"{args.out}: {len(drawing['countries'])} countries, {args.out.stat().st_size:,} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
