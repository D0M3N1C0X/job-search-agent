"""The drawings of the country guides: one poster for each country, all in the colours of the board.

Every drawing is an SVG of 300 by 380, made of flat shapes in the same few colours, with a subject and a
composition of its own: a railway, a village, a field, a street. `tools/build_site.py` writes them in
docs/img/countries, where the guides, the pages of jobs and the home page show them.

On a phone the guide shows a part of the drawing alone, as wide and about 260 tall: FOCUS says which.
"""
from __future__ import annotations

import math

NIGHT, DUSK, SLATE, MIST = "#1C2026", "#2B3038", "#5E6670", "#AEB5BD"
CREAM, WHITE, BLUSH, LAMP = "#F4F4F1", "#FFFFFF", "#FFD9D3", "#FFE9B8"
RED, CORAL, BRICK, WINE, PORT = "#D7261E", "#FF7D6B", "#A82019", "#8F1E18", "#5C1512"
EMBER, STONE, SHADE, CLOUD = "#E5432F", "#7F8893", "#4A525C", "#C6CBD0"
HAZE_1, HAZE_2, HAZE_3 = "#E4E6E8", "#E9EBEB", "#EEEFEE"
WIDTH, HEIGHT = 300, 380


def box(x: float, y: float, w: float, h: float, fill: str, rx: float = 0) -> str:
    round_ = f' rx="{rx:g}"' if rx else ""
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"{round_} fill="{fill}"/>'


def shape(d: str, fill: str) -> str:
    return f'<path d="{d}" fill="{fill}"/>'


def line(d: str, colour: str, width: float, cap: str = "round") -> str:
    return (f'<path d="{d}" fill="none" stroke="{colour}" stroke-width="{width:g}" stroke-linecap="{cap}" '
            f'stroke-linejoin="round"/>')


def disc(x: float, y: float, r: float, fill: str) -> str:
    return f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{fill}"/>'


def panes(x: float, y: float, across: int, down: int, dx: float, dy: float, w: float, h: float, fill: str,
          skip: tuple[int, ...] = ()) -> str:
    """A grid of windows in one path, without those whose number is in `skip`."""
    return shape("".join(f"M{x + c * dx:g} {y + r * dy:g}h{w:g}v{h:g}h-{w:g}z"
                         for r in range(down) for c in range(across) if r * across + c not in skip), fill)


def ripples(colour: str, *at: tuple[float, float, float]) -> str:
    """Light on water: short round strokes, each from x, y, as long as said."""
    return line("".join(f"M{x:g} {y:g}h{w:g}" for x, y, w in at), colour, 4.5)


def pines(colour: str, *at: tuple[float, float, float]) -> str:
    """Fir trees, each standing at x, y, as tall as said."""
    return shape("".join(f"M{x - h * .3:g} {y:g}L{x:g} {y - h:g} {x + h * .3:g} {y:g}z" for x, y, h in at), colour)


def austria() -> str:
    """A village church with an onion dome, between the Alps and a lake."""
    return (f'<rect width="300" height="380" fill="{CREAM}"/><circle cx="205" cy="105" r="52" fill="{RED}"/>'
            f'<path d="M0 205 55 130 90 170 140 95 190 165 235 120 300 190V300H0z" fill="{MIST}"/>'
            f'<path d="M140 95 116 131 130 126 140 138 152 124 166 131z" fill="{WHITE}"/>'
            f'<path d="M55 130 39 152 52 148 60 156 73 151zM235 120 217 138 232 137 240 146 254 141z" fill="{WHITE}"/>'
            f'<path d="M0 250 70 185 120 225 190 168 300 245V320H0z" fill="{SLATE}"/>'
            f'<path d="M190 168 166 188 184 186 193 196 215 185z" fill="{WHITE}"/>'
            f'<path d="M0 280Q80 248 160 270T300 262V330H0z" fill="{DUSK}"/>'
            f'<g fill="{NIGHT}"><path d="M30 292l14-44 14 44zM52 296l11-34 11 34zM232 288l13-42 13 42zM256 294l12-36 12 36z"/>'
            f'</g>'
            f'<g><rect x="138" y="218" width="24" height="78" fill="{CREAM}"/>'
            f'<path d="M138 218c-6-10 4-16 7-22 2-4 3-8 5-14 2 6 3 10 5 14 3 6 13 12 7 22z" fill="{RED}"/>'
            f'<path d="M150 182v-14M145 173h10" stroke="{NIGHT}" stroke-width="2.5"/>'
            f'<circle cx="150" cy="234" r="6" fill="{NIGHT}"/><path d="M162 256h46l12 18v22h-58z" fill="{WHITE}"/>'
            f'<path d="M158 258l8-14h40l16 32z" fill="{BRICK}"/><rect x="176" y="280" width="8" height="16" fill="{NIGHT}"/>'
            f'<rect x="196" y="280" width="8" height="9" fill="{NIGHT}"/></g>'
            f'<rect y="296" width="300" height="84" fill="{NIGHT}"/><g fill="{SLATE}">'
            f'<rect x="20" y="312" width="70" height="4" rx="2"/><rect x="190" y="318" width="86" height="4" rx="2"/>'
            f'<rect x="60" y="334" width="50" height="4" rx="2"/></g><g fill="{RED}">'
            f'<rect x="128" y="308" width="44" height="5" rx="2"/><rect x="134" y="322" width="32" height="5" rx="2"/>'
            f'<rect x="140" y="336" width="20" height="5" rx="2"/></g>')


def belgio() -> str:
    """Stepped gables along a canal, and the belfry over them."""
    return (f'<rect width="300" height="380" fill="{CORAL}"/><circle cx="66" cy="92" r="34" fill="{CREAM}"/>'
            f'<g fill="{NIGHT}"><rect x="196" y="70" width="44" height="230"/>'
            f'<path d="M192 70h52l-8-16h-36zM206 54h24V28h-24zM210 28l8-22 8 22zM190 70l3-20 5 20zM238 70l5-20 3 20z"/></g>'
            f'<circle cx="218" cy="98" r="12" fill="{CREAM}"/>'
            f'<path d="M218 90v9l6 4" stroke="{NIGHT}" stroke-width="2.5" fill="none"/><g fill="{CORAL}">'
            f'<rect x="206" y="124" width="8" height="24" rx="4"/><rect x="222" y="124" width="8" height="24" rx="4"/></g>'
            f'<path d="M14 300V190h8v-12h8v-12h8v-12h16v12h8v12h8v12h8v110z" fill="{RED}"/>'
            f'<path d="M78 300V210h8v-14h8v-14h8v-12h14v12h8v14h8v14h8v90z" fill="{CREAM}"/>'
            f'<path d="M140 300V178h8v-12h8v-12h7v-12h14v12h7v12h8v12h8v122z" fill="{WINE}"/>'
            f'<path d="M200 300V216h9v-13h9v-13h9v-11h14v11h9v13h9v13h9v84z" fill="{CREAM}"/>'
            f'<path d="M268 300V196h9v-12h9v-12h14v128z" fill="{RED}"/>'
            f'<g fill="{CREAM}"><rect x="26" y="204" width="10" height="16"/><rect x="42" y="204" width="10" height="16"/>'
            f'<rect x="58" y="204" width="10" height="16"/><rect x="26" y="234" width="10" height="16"/>'
            f'<rect x="42" y="234" width="10" height="16"/><rect x="58" y="234" width="10" height="16"/>'
            f'<rect x="152" y="192" width="10" height="16"/><rect x="178" y="192" width="10" height="16"/>'
            f'<rect x="152" y="224" width="10" height="16"/><rect x="178" y="224" width="10" height="16"/>'
            f'<rect x="280" y="212" width="10" height="16"/><rect x="280" y="242" width="10" height="16"/></g>'
            f'<g fill="{NIGHT}"><rect x="90" y="222" width="10" height="16"/><rect x="104" y="222" width="10" height="16"/>'
            f'<rect x="118" y="222" width="10" height="16"/><rect x="90" y="250" width="10" height="16"/>'
            f'<rect x="118" y="250" width="10" height="16"/><rect x="42" y="272" width="12" height="28"/>'
            f'<rect x="103" y="274" width="12" height="26"/><rect x="164" y="270" width="12" height="30"/>'
            f'<rect x="214" y="228" width="10" height="16"/><rect x="230" y="228" width="10" height="16"/>'
            f'<rect x="246" y="228" width="10" height="16"/><rect x="228" y="272" width="12" height="28"/></g>'
            f'<rect y="300" width="300" height="80" fill="{NIGHT}"/><g fill="{RED}">'
            f'<rect x="22" y="310" width="50" height="5" rx="2"/><rect x="30" y="324" width="34" height="5" rx="2"/>'
            f'<rect x="150" y="310" width="44" height="5" rx="2"/></g><g fill="{CREAM}">'
            f'<rect x="88" y="314" width="40" height="5" rx="2"/><rect x="212" y="316" width="46" height="5" rx="2"/>'
            f'<rect x="222" y="330" width="28" height="5" rx="2"/></g>')


def cechia() -> str:
    """The castle of Prague over the bridge, against a low sun."""
    return (f'<rect width="300" height="380" fill="{RED}"/><circle cx="150" cy="120" r="66" fill="{CORAL}"/>'
            f'<path d="M60 220v-60h10v-34l8-22 8 22v34h24v-20h10v-46l9-34 9 34v46h8v-46l9-34 9 34v46h14v20h30v-26l8-18 8 '
            f'18v26h16v60z" fill="{WINE}"/>'
            f'<path d="M0 236q60-26 120-10t180-8v60H0z" fill="{PORT}"/>'
            f'<path d="M0 262h300v26H0z" fill="{CREAM}"/>'
            f'<path d="M0 288h300v36h-18a30 26 0 0 0-60 0h-24a30 26 0 0 0-60 0h-24a30 26 0 0 0-60 0H30a24 26 0 0 0-30 0z" '
            f'fill="{CREAM}"/>'
            f'<g fill="{NIGHT}"><rect x="26" y="166" width="46" height="122"/><path d="M22 166 49 104 76 166z"/>'
            f'<path d="M22 166l5-24 5 24zM66 166l5-24 5 24z"/><path d="M36 288v-26a13 15 0 0 1 26 0v26z" fill="{CREAM}"/>'
            f'<rect x="42" y="186" width="6" height="18" fill="{CORAL}"/>'
            f'<rect x="52" y="186" width="6" height="18" fill="{CORAL}"/></g>'
            f'<g fill="{NIGHT}">'
            f'<path d="M118 262v-16l4-8 4 8v16zM168 262v-16l4-8 4 8v16zM218 262v-16l4-8 4 8v16zM262 262v-16l4-8 4 8v16z"/></g>'
            f'<rect y="322" width="300" height="58" fill="{NIGHT}"/><g fill="{SLATE}">'
            f'<rect x="20" y="338" width="60" height="4" rx="2"/><rect x="210" y="344" width="70" height="4" rx="2"/>'
            f'<rect x="100" y="360" width="50" height="4" rx="2"/></g><g fill="{CORAL}">'
            f'<rect x="126" y="334" width="48" height="5" rx="2"/><rect x="134" y="348" width="32" height="5" rx="2"/></g>')


def irlanda() -> str:
    """A lighthouse on the cliffs, at night."""
    return (f'<rect width="300" height="380" fill="{DUSK}"/><circle cx="92" cy="110" r="44" fill="{CORAL}"/>'
            f'<path d="M0 175h300v205H0z" fill="{NIGHT}"/>'
            f'<g fill="{CREAM}"><rect x="0" y="200" width="60" height="4" rx="2"/>'
            f'<rect x="40" y="226" width="80" height="4" rx="2"/><rect x="10" y="256" width="46" height="4" rx="2"/>'
            f'<rect x="60" y="292" width="70" height="4" rx="2"/><rect x="20" y="324" width="56" height="4" rx="2"/>'
            f'<rect x="90" y="350" width="80" height="4" rx="2"/></g><g fill="{CORAL}">'
            f'<rect x="66" y="186" width="54" height="5" rx="2"/><rect x="76" y="210" width="34" height="5" rx="2"/></g>'
            f'<path d="M300 150H214l-12 18 6 30-16 26 8 44-18 30 10 50-14 32h122z" fill="{SLATE}"/>'
            f'<path d="M300 150H214l-8 12 94 6z" fill="{RED}"/>'
            f'<path d="M300 210H232l-10 24 8 40-20 34 6 72h84z" fill="{STONE}"/>'
            f'<path d="M300 210H232l-7 14 75 8z" fill="{EMBER}"/>'
            f'<g stroke="{SHADE}" stroke-width="3" fill="none"><path d="M236 262h64M228 296h72M220 330h80"/></g>'
            f'<path d="M250 150 255 74h22l5 76z" fill="{CREAM}"/><path d="M253 104h26l1.5 18h-29z" fill="{RED}"/>'
            f'<rect x="252" y="60" width="28" height="14" fill="{NIGHT}"/>'
            f'<rect x="257" y="62" width="18" height="11" fill="{LAMP}"/><path d="M250 60l16-14 16 14z" fill="{RED}"/>'
            f'<path d="M252 66 120 40v44z" fill="{CREAM}" opacity=".16"/>'
            f'<g fill="none" stroke="{CREAM}" stroke-width="3" stroke-linecap="round">'
            f'<path d="M150 120q8-8 14 0q6-8 14 0M176 146q6-6 10 0q5-6 10 0M34 60q7-7 12 0q5-7 12 0"/></g>')


def bulgaria() -> str:
    """The striped arches of the monastery of Rila, with the church and the mountains through them."""
    def arch(x: float, y: float, r: float, thick: float, stones: int) -> str:
        out = []
        for i in range(stones):
            a, b = math.pi * (1 + i / stones), math.pi * (1 + (i + 1) / stones)
            far = r + thick
            points = [(x + r * math.cos(a), y + r * math.sin(a)), (x + far * math.cos(a), y + far * math.sin(a)),
                      (x + far * math.cos(b), y + far * math.sin(b)), (x + r * math.cos(b), y + r * math.sin(b))]
            out.append((i % 2, "M" + "L".join(f"{px:.1f} {py:.1f}" for px, py in points) + "z"))
        return "".join(shape("".join(d for odd, d in out if odd == k), fill) for k, fill in ((0, NIGHT), (1, CREAM)))

    def opening(x: float, y: float, r: float, foot: float) -> str:
        return f"M{x - r:g} {foot:g}V{y:g}A{r:g} {r:g} 0 0 1 {x + r:g} {y:g}V{foot:g}z"

    holes = opening(150, 196, 74, 330) + opening(-2, 212, 52, 330) + opening(302, 212, 52, 330)
    small = "".join(opening(x, 66, 16, 88) for x in (30, 78, 126, 174, 222, 270))
    return (box(0, 0, 300, 380, CORAL) + disc(196, 160, 26, CREAM)
            + shape("M60 250 112 176 134 200 158 160 240 262V330H60z", SLATE)
            + shape("M158 160 143 185 156 181 165 190 176 183z", WHITE)
            + shape("M-10 262 30 214 62 250V330H-10zM300 206 246 262V330H300z", SLATE)
            + box(106, 262, 88, 68, CREAM) + panes(112, 276, 7, 1, 12, 0, 5, 22, WINE)
            + box(136, 232, 28, 32, CREAM) + panes(141, 240, 3, 1, 8, 0, 4, 16, NIGHT)
            + shape("M130 234a20 20 0 0 1 40 0z", RED) + line("M150 214v-14M145 205h10", NIGHT, 2.5)
            + shape("M102 264a13 13 0 0 1 26 0zM172 264a13 13 0 0 1 26 0z", RED)
            + shape("M142 330v-22a8 8 0 0 1 16 0v22z", NIGHT)
            + f'<path fill-rule="evenodd" d="M0 0H300V330H0z{holes}{small}" fill="{WHITE}"/>'
            + shape(small, DUSK) + line("".join(f"M{x - 18} 88V66a18 18 0 0 1 36 0V88" for x in (30, 78, 126, 174, 222, 270)),
                                        RED, 5, "butt")
            + box(0, 88, 300, 8, NIGHT) + box(0, 96, 300, 5, RED)
            + arch(150, 196, 74, 18, 19) + arch(-2, 212, 52, 15, 17) + arch(302, 212, 52, 15, 17)
            + "".join(box(x, y, 22, 10, RED if n % 2 else CREAM) for x in (52, 226) for n, y in enumerate(range(212, 322, 10)))
            + box(48, 204, 30, 9, NIGHT) + box(222, 204, 30, 9, NIGHT)
            + box(48, 321, 30, 9, NIGHT) + box(222, 321, 30, 9, NIGHT)
            + box(0, 330, 300, 50, NIGHT) + panes(-14, 340, 9, 2, 38, 16, 30, 8, DUSK))


def svizzera() -> str:
    """A cable car climbing to a lone peak, over snowed firs."""
    snow = "".join(f"M{x} {y}l{s * .3:g} {s * .42:g}h-{s * .6:g}z" for x, y, s in
                   ((26, 262, 60), (66, 284, 46), (238, 272, 56), (276, 250, 70), (204, 292, 38)))
    return (box(0, 0, 300, 380, RED)
            + shape("M0 250 60 196 96 222 128 150 170 62 192 58 202 84 214 146 262 214 300 190V380H0z", MIST)
            + shape("M128 150 170 62 176 96 160 130 170 160 146 206 96 222z", WHITE)
            + shape("M170 62 192 58 202 84 190 104 198 128 184 150 176 96z", CREAM)
            + shape("M202 84 214 146 262 214 226 236 206 190 198 128 190 104z", SLATE)
            + shape("M0 250 60 196 80 212 40 262z", WHITE) + shape("M262 214 300 190V240z", WHITE)
            + shape("M0 276Q90 236 170 268T300 252V380H0z", CREAM)
            + shape("M0 330Q120 286 300 320V380H0z", WHITE)
            + line("M-6 236 306 92", NIGHT, 2.5) + line("M-6 230 306 86", NIGHT, 1.5)
            + line("M118 176 114 204", NIGHT, 4)
            + box(74, 202, 80, 48, NIGHT, 10) + box(74, 230, 80, 7, RED)
            + panes(82, 210, 3, 1, 23, 0, 18, 16, LAMP) + box(106, 196, 16, 8, NIGHT, 2)
            + pines(NIGHT, (26, 330, 68), (66, 338, 54), (238, 334, 62), (276, 326, 76), (204, 340, 48))
            + shape(snow, WHITE)
            + pines(DUSK, (6, 352, 44), (112, 352, 32), (150, 348, 26), (296, 356, 46)))


def germania() -> str:
    """The television tower of Berlin over the blocks, and a train on the viaduct."""
    rings = "".join(f'<circle cx="176" cy="142" r="{r}" fill="none" stroke="{colour}" stroke-width="13"/>'
                    for r, colour in ((58, HAZE_1), (92, HAZE_2), (128, HAZE_3)))
    return (box(0, 0, 300, 380, CREAM) + rings
            + box(8, 204, 58, 100, MIST) + panes(15, 212, 5, 6, 10, 13, 6, 8, CREAM)
            + box(228, 190, 54, 110, MIST) + panes(235, 198, 5, 7, 9.5, 13, 5.5, 8, CREAM)
            + box(66, 226, 46, 80, SLATE) + panes(73, 234, 4, 5, 9.5, 13, 5.5, 7, LAMP, (1, 6, 7, 12))
            + shape("M168 300 172 60H180L184 300z", NIGHT) + shape("M174 60 175.500 8h1L178 60z", NIGHT)
            + "".join(box(173, y, 6, 8, RED) for y in (26, 42, 58, 74, 90))
            + disc(176, 142, 29, RED) + shape("M147.200 138h57.600v9h-57.600z", NIGHT)
            + panes(150, 140, 9, 1, 6, 0, 3.5, 5, LAMP)
            + shape("M156 121a29 29 0 0 1 14-7.500l-4 16h-16z", CORAL)
            + box(168, 170, 16, 6, NIGHT)
            + box(112, 246, 44, 60, DUSK) + panes(118, 253, 4, 4, 9.5, 12, 5.5, 7, LAMP, (0, 5, 10, 11))
            + box(196, 236, 40, 70, SLATE) + panes(202, 244, 3, 5, 11, 12, 6, 7, LAMP, (2, 4, 9))
            + shape("M0 300H300V380H270a28 32 0 0 0-56 0h-18a28 32 0 0 0-56 0h-18a28 32 0 0 0-56 0H48a28 32 0 0 0-48-22z",
                    BRICK)
            + box(0, 296, 300, 7, NIGHT)
            + shape("M-4 296V262H196q16 0 22 16l6 18z", RED) + box(-4, 284, 226, 5, CREAM)
            + panes(4, 268, 7, 1, 26, 0, 19, 12, NIGHT) + shape("M190 268h7q9 0 13 12h-20z", LAMP))


def estonia() -> str:
    """The round towers and the wall of Tallinn under the snow."""
    def tower(x: float, y: float, w: float, roof: float, wall: str) -> str:
        middle = x + w / 2
        return (box(x, y, w, 320 - y, wall) + box(x + w * .62, y, w * .38, 320 - y, MIST)
                + shape(f"M{x - 7:g} {y:g}L{middle:g} {y - roof:g} {x + w + 7:g} {y:g}z", RED)
                + shape(f"M{middle:g} {y - roof:g} {x + w + 7:g} {y:g}H{middle + 3:g}z", BRICK)
                + line(f"M{middle:g} {y - roof:g}v-12", CREAM, 2) + box(x - 4, y, w + 8, 7, NIGHT)
                + "".join(box(middle - 4 + dx, y + dy, 7, 14, NIGHT, 3) for dx, dy in ((-9, 24), (9, 50), (-6, 78)) if y + dy < 262))

    flakes = ((22, 40, 3), (34, 88, 2.5), (92, 30, 2.5), (116, 74, 3), (196, 24, 2.5), (262, 60, 3), (282, 24, 2.5),
              (14, 134, 2.5), (122, 132, 2.5), (280, 108, 3), (184, 122, 2.5), (108, 182, 2.5), (178, 168, 2.5),
              (288, 190, 2.5), (8, 196, 2.5), (104, 226, 2.5))
    return (box(0, 0, 300, 380, NIGHT) + disc(158, 84, 27, CREAM) + disc(147, 77, 24, NIGHT)
            + box(0, 238, 300, 80, SLATE) + panes(0, 228, 13, 1, 24, 0, 14, 12, SLATE)
            + line("M6 226h2M30 226h2M54 226h2M78 226h2M102 226h2M126 226h2M150 226h2M174 226h2M198 226h2M222 226h2"
                   "M246 226h2M270 226h2M294 226h2", WHITE, 6)
            + panes(12, 262, 12, 1, 24, 0, 6, 16, NIGHT)
            + tower(36, 170, 52, 78, CREAM) + tower(120, 206, 44, 62, CREAM) + tower(196, 150, 60, 92, CREAM)
            + "".join(disc(x, y, r, WHITE) for x, y, r in flakes)
            + shape("M0 304Q70 276 150 302T300 292V380H0z", WHITE)
            + pines(DUSK, (22, 330, 56), (100, 336, 46), (180, 334, 40), (276, 330, 62))
            + shape("M22 274l5.400 18h-10.800zM276 268l6 20h-12z", WHITE)
            + shape("M0 350Q90 326 180 346T300 338V380H0z", MIST))


def spagna() -> str:
    """A white village climbing its hill in the heat, up to the bell tower."""
    houses = ((10, 250, 50, 1), (58, 262, 44, 0), (232, 250, 52, 1), (34, 214, 46, 0), (80, 224, 48, 1), (188, 222, 46, 0),
              (228, 214, 40, 1), (66, 184, 44, 1), (110, 188, 40, 0), (184, 184, 44, 1), (104, 158, 38, 0),
              (128, 230, 60, 0), (100, 262, 48, 1), (148, 268, 50, 0), (196, 262, 44, 0))
    out = []
    for x, y, w, lit in sorted(houses, key=lambda h: h[1]):
        side = w * .3
        out.append(box(x, y, w - side, 330 - y, WHITE) + box(x + w - side, y, side, 330 - y, MIST)
                   + shape(f"M{x - 3} {y}l7-10h{w - 8:g}l7 10z", BRICK)
                   + box(x + 7, y + 10, 7, 11, NIGHT) + (box(x + 20, y + 10, 7, 11, CORAL if lit else NIGHT)))
    return (box(0, 0, 300, 380, RED) + disc(74, 104, 42, CREAM)
            + shape("M0 262Q60 176 130 156T230 190T300 262V380H0z", WINE)
            + box(148, 92, 34, 120, WHITE) + box(171, 92, 11, 120, MIST) + box(144, 118, 42, 5, NIGHT)
            + shape("M156 116v-10a6 6 0 0 1 12 0v10z", NIGHT) + shape("M143 92 165 62 187 92z", BRICK)
            + line("M165 62v-14M160 53h10", NIGHT, 2.5)
            + "".join(out)
            + shape("M0 318Q80 296 150 318T300 312V380H0z", NIGHT)
            + shape("M22 322c-9-22-6-52 0-70 6 18 9 48 0 70zM42 330c-7-18-5-42 0-56 5 14 7 38 0 56z", DUSK)
            + shape("M262 330c-10-24-7-58 0-78 7 20 10 54 0 78zM284 326c-7-18-5-40 0-54 5 14 7 36 0 54z", DUSK)
            + line("M150 330Q120 344 170 356T140 384", CREAM, 9))


def francia() -> str:
    """The tower painted red, seen from the zinc roofs of Paris."""
    return (box(0, 0, 300, 380, CREAM) + disc(66, 118, 30, MIST)
            + shape("M150 24h8l5 70 12 66 22 66 28 78h-36q-6-62-37-64-31 2-37 64H82l27-78 23-66 12-66z", RED)
            + shape("M146.500 104h15l7 42h-29zM137 158h34l13 44h-60z", CREAM)
            + line("M146 104 168 146M162 104 140 146M137 158 184 202M171 158 124 202", RED, 4)
            + box(128, 148, 52, 9, BRICK) + box(108, 203, 92, 10, BRICK) + box(144, 92, 20, 6, BRICK)
            + line("M154 24V8", RED, 3) + line("M116 226 106 250M126 226 104 270M192 226 202 250M182 226 204 270", BRICK, 3)
            + shape("M-4 380V268l14-30h66l14 30v112z", SLATE) + box(-4, 266, 98, 6, NIGHT)
            + panes(14, 246, 3, 1, 23, 0, 12, 18, LAMP)
            + "".join(shape(f"M{x} 380v-94h13v94z", CREAM) for x in (6, 32, 58))
            + box(20, 216, 34, 24, BRICK) + panes(23, 206, 4, 1, 8, 0, 5, 11, CORAL)
            + shape("M206 380V250l16-34h84v164z", DUSK) + box(202, 248, 100, 6, NIGHT)
            + panes(228, 224, 3, 1, 26, 0, 13, 20, LAMP) + panes(218, 266, 3, 2, 30, 46, 14, 32, CREAM)
            + box(246, 190, 42, 28, BRICK) + panes(250, 179, 4, 1, 10, 0, 6, 12, CORAL)
            + shape("M86 380V302l12-24h96l12 24v78z", MIST) + box(82, 300, 128, 5, SLATE)
            + panes(104, 284, 4, 1, 24, 0, 11, 14, NIGHT) + panes(96, 316, 5, 1, 22, 0, 11, 30, WHITE)
            + line("M214 128q7-7 12 0q5-7 12 0M242 150q5-5 9 0q4-5 9 0", NIGHT, 2.8))


def croazia() -> str:
    """A walled town on the sea, its red roofs, and two sails going by."""
    roofs = ((70, 196, 40), (104, 186, 36), (136, 196, 34), (196, 190, 38), (228, 198, 34), (84, 210, 36), (120, 212, 40),
             (160, 208, 38), (204, 212, 40), (240, 214, 30))
    town = "".join(box(x + 3, y, w - 6, 40, WHITE) + shape(f"M{x} {y}l8-13h{w - 16}l8 13z", RED if n % 3 else BRICK)
                   + panes(x + 8, y + 6, 2, 1, 12, 0, 6, 8, NIGHT) for n, (x, y, w) in enumerate(roofs))
    return (box(0, 0, 300, 380, CORAL) + disc(252, 104, 32, CREAM)
            + shape("M0 206 44 168 92 184 150 142 206 176 250 152 300 186V240H0z", WINE)
            + shape("M0 230H300V380H0z", NIGHT)
            + box(166, 120, 26, 84, CREAM) + box(184, 120, 8, 84, MIST) + shape("M162 120l17-24 17 24z", RED)
            + shape("M173 142v-9a6 6 0 0 1 12 0v9z", NIGHT) + town
            + shape("M46 262V226h22v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8v8h8v-8h8"
                    "v8h8v-8h8v8h30v36z", CREAM)
            + box(46, 246, 238, 5, MIST) + shape("M150 262v-16a9 9 0 0 1 18 0v16z", NIGHT)
            + shape("M36 262V214h34v48zM262 262V208h34v54z", CREAM) + box(58, 214, 12, 48, MIST) + box(284, 208, 12, 54, MIST)
            + panes(36, 206, 3, 1, 13, 0, 8, 10, CREAM) + panes(262, 200, 3, 1, 13, 0, 8, 10, CREAM)
            + shape("M26 262h274v8l-18 8H50z", SLATE)
            + ripples(SLATE, (14, 292, 56), (206, 290, 70), (150, 312, 40), (232, 332, 50), (20, 352, 60), (180, 358, 44))
            + ripples(CORAL, (236, 304, 36), (244, 318, 20))
            + shape("M92 338V262q34 30 38 70z", WHITE) + shape("M88 336V274q-22 28-26 58z", CORAL)
            + line("M90 258v84", NIGHT, 3) + shape("M56 340h82l-12 16H68z", RED)
            + shape("M210 318V286q16 14 18 28zM207 317v-26q-10 14-12 24z", CREAM) + shape("M192 319h40l-6 8h-28z", CORAL))


def ungheria() -> str:
    """The parliament of Budapest and its double in the Danube."""
    spires = "".join(f"M{x} 200v-{h}l3-12 3 12v{h}z" for x, h in
                     ((8, 20), (24, 14), (39, 14), (54, 14), (69, 14), (84, 14), (99, 20), (195, 20), (210, 14), (225, 14), (240, 14), (255, 14), (270, 14), (286, 20)))
    house = (box(8, 192, 284, 44, CREAM) + shape("M8 192l10-14h84l6 14zM192 192l6-14h84l10 14z", RED)
             + shape(spires, CREAM)
             + box(110, 160, 80, 76, CREAM) + shape("M106 160v-38l5-16 5 16v38zM184 160v-38l5-16 5 16v38z", CREAM)
             + shape("M122 162v-14q2-44 28-52q26 8 28 52v14z", RED)
             + line("M136 160q0-42 14-60q14 18 14 60M150 98v62", BRICK, 2.5)
             + box(118, 156, 64, 6, NIGHT) + shape("M146 98V84l4-30 4 30v14z", CREAM)
             + panes(14, 202, 6, 1, 15, 0, 7, 26, NIGHT) + panes(197, 202, 6, 1, 15, 0, 7, 26, NIGHT)
             + panes(119, 172, 5, 1, 14, 0, 7, 20, WINE) + panes(119, 202, 5, 1, 14, 0, 7, 28, NIGHT))
    return (box(0, 0, 300, 380, PORT) + disc(150, 128, 74, WINE) + house + box(0, 234, 300, 6, NIGHT)
            + box(0, 240, 300, 140, NIGHT)
            + f'<g transform="matrix(1 0 0 -.72 0 412)" opacity=".34">{house}</g>'
            + line("M0 262h34M66 262h60M180 262h26M250 262h50M20 282h70M126 282h52M214 282h40M0 304h28M70 304h44"
                   "M160 304h70M276 304h24M40 326h60M140 326h30M206 326h60M10 350h40M96 350h70M220 350h44", NIGHT, 4)
            + ripples(CORAL, (128, 272, 44), (136, 294, 28), (142, 316, 16)))


def lituania() -> str:
    """Balloons over Vilnius, and the tower on its hill."""
    def balloon(x: float, y: float, r: float, one: str, two: str) -> str:
        foot = y + r * 1.38
        skin = f"M{x - r:g} {y:g}a{r:g} {r:g} 0 0 1 {2 * r:g} 0c0 {r * .62:g}-{r * .62:g} {r * .9:g}-{r * .78:g} {r * 1.38:g}h-{r * .44:g}C{x - r * .38:g} {y + r * .9:g} {x - r:g} {y + r * .62:g} {x - r:g} {y:g}z"
        gores = "".join(shape(f"M{x:g} {y - r:g}C{x + k * r * 1.32:g} {y - r:g} {x + k * r * 1.32:g} {y + r * .5:g} {x + k * r * .2:g} {foot:g}"
                              f"H{x - k * r * .2:g}C{x - k * r * 1.32:g} {y + r * .5:g} {x - k * r * 1.32:g} {y - r:g} {x:g} {y - r:g}z", fill)
                        for k, fill in ((.68, two), (.3, one)))
        basket = foot + r * .2
        return (shape(skin, one) + gores
                + line(f"M{x - r * .2:g} {foot:g}L{x - r * .13:g} {basket:g}M{x + r * .2:g} {foot:g}L{x + r * .13:g} {basket:g}", NIGHT, 1.6)
                + box(x - r * .16, basket, r * .32, r * .24, NIGHT, 2))

    return (box(0, 0, 300, 380, MIST) + line("M-10 104H42M18 116H70M214 44H270M240 56H310M150 190H196", CLOUD, 12)
            + balloon(108, 128, 60, RED, CREAM) + balloon(236, 92, 31, NIGHT, CORAL) + balloon(262, 206, 15, CREAM, RED)
            + balloon(30, 62, 15, CORAL, CREAM) + balloon(174, 62, 13, CREAM, NIGHT)
            + shape("M0 308Q50 268 100 292T190 262Q230 236 300 286V380H0z", SLATE)
            + shape("M120 330Q176 246 214 244T300 318V380H120z", DUSK)
            + shape("M192 250V198h44v52z", BRICK) + box(222, 198, 14, 52, WINE)
            + panes(190, 190, 5, 1, 10.5, 0, 6.5, 10, BRICK) + box(188, 214, 52, 5, WINE)
            + panes(200, 224, 2, 1, 14, 0, 6, 12, LAMP) + line("M214 190v-28", NIGHT, 2.5)
            + shape("M215 162h22l-5 6 5 6h-22z", RED)
            + shape("M0 330Q70 300 150 326T300 316V380H0z", NIGHT)
            + pines(NIGHT, (16, 330, 34), (40, 328, 42), (66, 326, 30), (252, 326, 36), (278, 326, 46), (150, 332, 30))
            + "".join(box(x, y, w, 40, CREAM) + shape(f"M{x - 3} {y}l{w / 2 + 3:g}-13 {w / 2 + 3:g} 13z", RED)
                      + panes(x + 5, y + 7, 2, 1, 10, 0, 5, 7, NIGHT) for x, y, w in ((86, 322, 26), (118, 330, 24), (188, 326, 26)))
            + box(0, 346, 300, 34, NIGHT))


def lussemburgo() -> str:
    """The great arch of the bridge over the gorge, in autumn."""
    trees = ((24, 322, 20, RED), (58, 338, 17, CORAL), (246, 326, 19, CORAL), (280, 310, 22, RED), (86, 352, 15, BRICK),
             (212, 346, 16, BRICK), (4, 344, 16, BRICK), (262, 350, 15, RED), (126, 358, 12, CORAL), (178, 360, 12, RED))
    small = "".join(f"M{x} {foot}V223a5 5 0 0 1 10 0V{foot}z" for left, foot in ((52, 270), (68, 249), (84, 234))
                    for x in (left, 290 - left))
    return (box(0, 0, 300, 380, SLATE) + disc(222, 92, 28, CREAM)
            + shape("M0 188V150h20v-18h22v18h14V96l9-38 9 38v26h12V88l8-32 8 32v62h24v-14h34v14h20v-24h30v24h22v-12h26v12h42v38z",
                    DUSK)
            + panes(8, 158, 24, 1, 12.500, 0, 5, 9, LAMP, (1, 4, 5, 9, 12, 13, 17, 20, 22))
            + shape("M0 206H60Q66 280 40 380H0zM300 206H240Q234 280 262 380H300z", NIGHT)
            + shape("M60 206q8 40-4 84L20 380H0V330zM240 206q-8 40 6 84l34 90h20v-50z", DUSK)
            + shape("M0 186H300V206H0z", CREAM) + box(0, 180, 300, 5, WHITE) + box(0, 206, 300, 4, MIST)
            + f'<path fill-rule="evenodd" d="M44 330V206H256V330H240a90 104 0 0 0-180 0z{small}" fill="{CREAM}"/>'
            + line("M52 330a98 112 0 0 1 196 0", MIST, 3)
            + shape("M124 380q10-60 20-92h12q14 34 30 92z", MIST)
            + line("M136 342h18M146 316h12M140 362h34", WHITE, 3)
            + "".join(box(x - 1.5, y, 3, r * 1.6, NIGHT) + disc(x, y, r, fill) for x, y, r, fill in trees))


def lettonia() -> str:
    """The spires of Riga through the cables of the bridge."""
    top, deck = (206, 66), 286
    cables = "".join(f"M{top[0]} {top[1] + n * 9:g}L{206 - 26 * (n2 + 1):g} {deck}" for n, n2 in
                     zip(range(8), range(7, -1, -1), strict=True))
    back = "".join(f"M{top[0]} {top[1] + n * 9:g}L{206 + 15 * (8 - n):g} {deck}" for n in range(8))

    def spire(x: float, foot: float, w: float, tall: float, steps: int, fill: str) -> str:
        out, y = [box(x - w / 2, foot - tall * .45, w, tall * .45, fill)], foot - tall * .45
        for n in range(steps):
            wide = w * (1 - n / (steps + .6))
            out.append(shape(f"M{x - wide * .56:g} {y:g}q{wide * .16:g}-9 {wide * .2:g}-15h{wide * .72:g}q0 6 {wide * .2:g} 15z", NIGHT))
            y -= 15
            out.append(box(x - wide * .3, y - 9, wide * .6, 10, fill))
            y -= 9
        return "".join(out) + shape(f"M{x - 5:g} {y:g}L{x:g} {foot - tall:g} {x + 5:g} {y:g}z", NIGHT)

    return (box(0, 0, 300, 380, WINE) + disc(82, 214, 74, CORAL)
            + spire(44, 268, 26, 170, 2, CREAM) + spire(104, 268, 30, 222, 3, CREAM) + spire(158, 268, 24, 140, 2, CREAM)
            + panes(39, 208, 2, 2, 7, 22, 4, 12, WINE) + panes(97, 188, 2, 3, 9, 24, 5, 13, WINE)
            + panes(153, 222, 2, 1, 7, 0, 4, 12, WINE)
            + "".join(box(x, y, w, 270 - y, fill) + shape(f"M{x - 2} {y}l{w / 2 + 2:g}-14 {w / 2 + 2:g} 14z", RED) for x, y, w, fill in
                      ((0, 246, 28, CREAM), (60, 244, 26, MIST), (122, 246, 24, CREAM), (176, 250, 24, MIST), (222, 244, 30, CREAM),
                       (256, 250, 26, MIST), (284, 246, 24, CREAM)))
            + box(0, 264, 300, 30, PORT) + line(cables + back, CREAM, 1.6)
            + shape("M198 380 203 56h6L214 380z", CREAM) + shape("M207 56h2L214 380h-6z", MIST)
            + box(0, 284, 300, 9, CREAM) + box(0, 293, 300, 4, SLATE) + box(0, 297, 300, 83, NIGHT)
            + "".join(box(x, 277, 13, 7, fill, 2) for x, fill in ((26, RED), (70, NIGHT), (128, CORAL), (246, RED)))
            + ripples(CORAL, (44, 312, 76), (56, 328, 52), (66, 344, 32))
            + ripples(SLATE, (150, 318, 34), (232, 322, 50), (8, 356, 40), (140, 352, 44), (244, 354, 40)))


def paesi_bassi() -> str:
    """Rows of tulips running to a windmill."""
    colours = (RED, NIGHT, CORAL, NIGHT, WHITE, NIGHT, RED, NIGHT, BRICK, NIGHT, CORAL, NIGHT, WHITE, NIGHT, RED)
    edge = [-330 + 660 / len(colours) * n + 0 for n in range(len(colours) + 1)]
    rows = "".join(shape(f"M118 232L{150 + a * 1.9:g} 380H{150 + b * 1.9:g}z", c)
                   for a, b, c in zip(edge, edge[1:], colours, strict=False))
    sail = ("M-3 0V-84H3V0z", "M3-82H21V-22H3z")
    sails = "".join(f'<g transform="translate(204 128) rotate({a})">{shape(sail[0], NIGHT)}{shape(sail[1], CREAM)}'
                    f'{line("M3-67H21M3-52H21M3-37H21M12-82V-22", NIGHT, 1.6)}</g>' for a in (24, 114, 204, 294))
    return (box(0, 0, 300, 380, BLUSH) + disc(70, 128, 40, RED)
            + shape("M0 226V216q18-15 34-2t36-1 34 1 40 2 60-3 50 2 46-2V226z", SLATE) + box(0, 224, 300, 10, SLATE)
            + box(0, 232, 300, 148, NIGHT) + rows
            + shape("M178 262 186 138h36l8 124z", BRICK) + shape("M208 138h14l8 124h-18z", WINE)
            + box(166, 208, 76, 7, NIGHT) + line("M170 208v-10M182 208v-10M226 208v-10M238 208v-10M168 198h72", NIGHT, 2)
            + shape("M182 138q2-26 22-28 20 2 22 28z", NIGHT)
            + shape("M197 262v-20a7 7 0 0 1 14 0v20z", NIGHT) + panes(194, 162, 2, 2, 14, 24, 7, 11, LAMP)
            + sails + disc(204, 128, 5, RED)
            + "".join(shape(f"M{x} {y}v-{s}q{s * .28:g} {s * .3:g} {s * .4:g} 0q{s * .12:g} {s * .3:g} {s * .4:g} 0v{s}q-{s * .4:g} {s * .5:g}-{s * .8:g} 0z", c)
                      + line(f"M{x + s * .4:g} {y + s * .2:g}V384", SLATE, 3) for x, y, s, c in
                      ((14, 330, 22, CORAL), (52, 348, 24, WHITE), (112, 340, 22, RED), (168, 350, 24, CORAL), (226, 336, 22, WHITE), (264, 350, 24, RED))))


def polonia() -> str:
    """Warsaw at dusk: the palace among the new towers."""
    def lit(x: float, y: float, w: float, foot: float, wall: str, light: str, skip: int) -> str:
        across, down = int((w - 6) // 8), int((foot - y - 8) // 11)
        dark = tuple(n for n in range(across * down) if (n * 7 + skip) % 5 < 2)
        return box(x, y, w, foot - y, wall) + panes(x + 5, y + 8, across, down, 8, 11, 4.5, 6, light, dark)

    palace = (box(108, 206, 84, 94, CREAM) + box(122, 146, 56, 60, CREAM) + box(130, 112, 40, 40, CREAM) + box(138, 92, 24, 24, CREAM)
              + shape("M142 92 150 22 158 92z", CREAM) + shape("M150 22 158 92h-8z", MIST)
              + shape("M122 146v-12h4v12zM174 146v-12h4v12zM108 206v-14h5v14zM187 206v-14h5v14zM130 112v-9h4v9zM166 112v-9h4v9z", CREAM)
              + box(162, 146, 16, 60, MIST) + box(172, 206, 20, 94, MIST) + box(160, 112, 10, 34, MIST)
              + panes(127, 154, 4, 5, 9, 10, 4, 6, NIGHT) + panes(114, 214, 6, 7, 10, 12, 4.5, 7, NIGHT)
              + panes(135, 120, 3, 2, 9, 11, 4, 6, NIGHT) + disc(150, 104, 7, RED) + line("M150 100v4l3 2", CREAM, 1.8))
    return (box(0, 0, 300, 380, DUSK) + disc(214, 136, 56, RED)
            + lit(8, 176, 40, 300, SLATE, LAMP, 1) + lit(256, 168, 44, 300, SLATE, LAMP, 3)
            + shape("M48 300V112l34-26V300z", NIGHT) + panes(54, 122, 3, 15, 9, 11.5, 5, 6, LAMP, (0, 4, 7, 11, 13, 18, 20, 25, 27, 32, 35, 38, 41))
            + shape("M212 300V134q22-8 38 10V300z", NIGHT)
            + panes(218, 148, 3, 13, 10, 11.5, 5, 6, LAMP, (1, 3, 8, 9, 14, 17, 19, 24, 28, 30, 34, 37))
            + palace + lit(82, 226, 26, 300, WINE, CORAL, 2) + lit(192, 234, 26, 300, WINE, CORAL, 4)
            + lit(20, 244, 34, 300, NIGHT, CORAL, 0) + lit(244, 240, 34, 300, NIGHT, CORAL, 2)
            + box(0, 298, 300, 82, NIGHT) + ripples(CREAM, (126, 310, 48), (134, 324, 32), (140, 338, 20))
            + ripples(RED, (198, 314, 40), (206, 328, 24)) + ripples(LAMP, (52, 312, 22), (58, 326, 14), (262, 318, 20))
            + ripples(SLATE, (10, 340, 44), (92, 350, 30), (232, 346, 50)))


def portogallo() -> str:
    """A tram coming down between two walls of tiles."""
    tile = ("M12 2q5 5 0 10q-5-5 0-10M12 22q5-5 0-10q-5 5 0 10M2 12q5-5 10 0q-5 5-10 0M22 12q-5-5-10 0q5 5 10 0",
            "M0 0h6l-6 6zM24 0v6l-6-6zM0 24v-6l6 6zM24 24h-6l6-6z")
    tiles = (f'<pattern id="tile" width="24" height="24" patternUnits="userSpaceOnUse">{shape(tile[0], SLATE)}'
             f'{shape(tile[1], CORAL)}</pattern>')

    def window(x: float, y: float) -> str:
        return (box(x - 5, y - 5, 42, 66, CREAM) + shape(f"M{x} {y + 56}V{y + 14}a16 14 0 0 1 32 0V{y + 56}z", NIGHT)
                + line(f"M{x + 16} {y + 2}v54M{x} {y + 30}h32", CREAM, 2.5) + box(x - 9, y + 56, 50, 5, NIGHT)
                + line(f"M{x - 6} {y + 56}v-18M{x + 2} {y + 56}v-18M{x + 10} {y + 56}v-18M{x + 22} {y + 56}v-18M{x + 30} {y + 56}v-18M{x + 38} {y + 56}v-18M{x - 8} {y + 38}h48", NIGHT, 2))

    return (box(0, 0, 300, 380, CREAM) + disc(150, 92, 30, RED)
            + tiles + shape("M96 0V300H0V0zM204 0V300H300V0z", WHITE)
            + shape("M96 0V300H0V0z", "url(#tile)") + shape("M204 0V300H300V0z", "url(#tile)")
            + shape("M96 0h6V300h-6zM198 0h6V300h-6z", MIST)
            + window(30, 66) + window(238, 66) + window(30, 180) + window(238, 180)
            + shape("M102 210l24-16 18 10 24-18 30 22v94h-96z", MIST)
            + shape("M0 296H300V380H0z", DUSK) + shape("M102 262h96L300 380H0z", SLATE)
            + line("M134 300 104 384M166 300 196 384", NIGHT, 4) + line("M86 60 150 112M214 60 150 112M150 112v44", NIGHT, 2)
            + box(98, 160, 104, 10, NIGHT, 5) + shape("M102 168h96v64h-96z", CREAM) + box(130, 146, 40, 16, NIGHT, 3)
            + f'<text x="150" y="159" text-anchor="middle" font-family="Archivo,Arial,sans-serif" font-weight="800" font-size="13" fill="{LAMP}">28</text>'
            + box(108, 178, 24, 46, NIGHT, 3) + box(136, 178, 28, 46, NIGHT, 3) + box(168, 178, 24, 46, NIGHT, 3)
            + shape("M112 182h8l-8 20zM140 182h10l-10 24zM172 182h8l-8 20z", SLATE)
            + shape("M98 230h104v62q0 12-12 12h-80q-12 0-12-12z", RED) + box(98, 230, 104, 6, WHITE)
            + disc(150, 262, 13, NIGHT) + disc(150, 262, 9, LAMP) + shape("M108 246h20v5h-20zM172 246h20v5h-20z", BRICK)
            + box(92, 296, 116, 9, NIGHT, 3) + shape("M112 305h76l-8 12h-60z", NIGHT))


def romania() -> str:
    """The road that climbs the Carpathians, bend after bend."""
    bends = ((( 196, 384), (60, 352), 21), ((60, 352), (246, 318), 17), ((246, 318), (84, 288), 14), ((84, 288), (228, 262), 11.5),
             ((228, 262), (112, 240), 9), ((112, 240), (204, 221), 7), ((204, 221), (138, 205), 5.5), ((138, 205), (180, 192), 4.5))

    def road(colour: str, more: float) -> str:
        return "".join(line(f"M{a[0]} {a[1]}L{b[0]} {b[1]}", colour, w + more) for a, b, w in bends)

    return (box(0, 0, 300, 380, BLUSH) + disc(78, 112, 34, RED)
            + shape("M0 176 40 128 66 150 118 84 156 132 184 104 232 150 262 122 300 160V380H0z", MIST)
            + shape("M118 84 94 114 108 111 118 124 128 112 143 116zM262 122 246 137 258 136 266 143 277 137z", WHITE)
            + shape("M0 232 52 182 98 212 150 160 176 184 198 172 250 214 300 186V380H0z", SLATE)
            + shape("M150 160 128 182 142 180 152 190 166 176z", CREAM)
            + shape("M0 280Q60 214 120 222T220 206T300 250V380H0z", DUSK)
            + shape("M0 340Q40 292 100 304T220 286T300 300V380H0z", NIGHT)
            + road(NIGHT, 5) + road(CREAM, 0)
            + "".join(line(f"M{a[0]} {a[1]}L{b[0]} {b[1]}", MIST, max(1, w * .1), "butt").replace("/>", ' stroke-dasharray="9 8"/>')
                      for a, b, w in bends[:4])
            + '<g transform="translate(150 331) rotate(-10)">' + box(-18, -13, 36, 12, RED, 4) + shape("M-11-12l5-8H6l7 8z", BRICK)
            + shape("M-7-13l3-5h4v5zM2-13v-5h3l4 5z", LAMP) + disc(-10, -1, 4, NIGHT) + disc(10, -1, 4, NIGHT) + "</g>"
            + pines(NIGHT, (18, 268, 34), (36, 262, 26), (274, 262, 34), (256, 256, 24), (26, 320, 44), (286, 330, 48), (268, 344, 36))
            + pines(SLATE, (8, 350, 40), (288, 372, 42)))


def slovenia() -> str:
    """The island of Bled from above, in the middle of its lake."""
    seeds = [(n * 47 % 316 - 8, n * 83 % 396 - 8) for n in range(170)]
    shore = [(x, y) for x, y in seeds if ((x - 150) / 124) ** 2 + ((y - 196) / 136) ** 2 > 1.12]
    firs = "".join(disc(x, y, 9 + n % 4 * 2.5, (DUSK, SLATE, DUSK, BRICK, DUSK, DUSK, SLATE)[n % 7]) for n, (x, y) in enumerate(shore))
    lake = "M150 58C214 52 272 96 274 176S236 338 154 334 28 284 26 196 84 64 150 58z"

    def boat(x: float, y: float, turn: float) -> str:
        return (f'<g transform="translate({x} {y}) rotate({turn})">' + line("M-6 12Q-10 34-20 52M6 12Q10 34 20 52", CORAL, 2.5)
                + shape("M0-20q11 14 7 34H-7q-4-20 7-34z", CREAM) + box(-5.5, -4, 11, 14, NIGHT, 2) + "</g>")

    return (box(0, 0, 300, 380, NIGHT) + firs + f'<path d="{lake}" fill="{RED}" stroke="{CREAM}" stroke-width="7"/>'
            + line("M150 108C196 104 230 132 230 182S204 284 152 282 72 246 70 192 104 112 150 108z", EMBER, 5)
            + line("M150 84C206 78 252 116 252 178S220 312 152 308 48 268 48 194 94 90 150 84z", EMBER, 3)
            + f'<path d="M106 206c-4-26 16-44 44-44s50 16 46 42-22 40-48 40-38-14-42-38z" fill="{SLATE}" stroke="{CREAM}" '
              f'stroke-width="6"/>'
            + "".join(disc(x, y, r, fill) for x, y, r, fill in
                      ((118, 200, 9, DUSK), (122, 216, 9, NIGHT), (134, 228, 9, DUSK), (184, 188, 8, DUSK), (186, 204, 8, NIGHT),
                       (180, 220, 9, DUSK), (166, 230, 9, NIGHT), (124, 184, 8, NIGHT), (172, 176, 7, NIGHT)))
            + box(148, 188, 30, 28, WHITE) + shape("M144 190l6-14h24l7 14z", NIGHT) + panes(154, 197, 3, 1, 8, 0, 4, 10, NIGHT)
            + box(132, 156, 18, 60, WHITE) + shape("M128 157 141 118 154 157z", NIGHT) + box(137.5, 166, 7, 12, NIGHT, 3)
            + line("M141 118v-9M137 112h8", NIGHT, 2) + line("M150 220v18", CREAM, 5, "butt")
            + boat(92, 268, 38) + boat(214, 122, 214) + boat(226, 262, -30))


def slovacchia() -> str:
    """The castle of Bratislava, four towers over the rows of vines."""
    towers = "".join(box(x, 126, 26, 84, CREAM) + box(x + 17, 126, 9, 84, MIST) + shape(f"M{x - 4} 126l5-12h24l5 12z", RED)
                     + shape(f"M{x + 6} 114l7-20 7 20z", RED) + panes(x + 5, 136, 1, 3, 0, 22, 6, 11, NIGHT) for x in (74, 200))
    return (box(0, 0, 300, 380, CORAL) + disc(150, 128, 62, CREAM)
            + "".join(box(x, 112, 18, 40, MIST) + shape(f"M{x - 3} 112l12-26 12 26z", BRICK) for x in (108, 174))
            + box(90, 150, 120, 62, WHITE) + shape("M88 150l10-20h104l10 20z", BRICK)
            + panes(106, 160, 7, 2, 14, 24, 6.5, 12, NIGHT) + towers
            + shape("M142 212v-14a8 8 0 0 1 16 0v14z", RED)
            + shape("M0 300Q56 210 100 206H200Q246 210 300 300V380H0z", DUSK)
            + shape("M66 226q40-20 84-14t86 14v8q-46-16-86-14t-84 14z", SLATE)
            + '<clipPath id="hill"><path d="M0 312Q70 250 150 250T300 312V380H0z"/></clipPath>'
            + shape("M0 312Q70 250 150 250T300 312V380H0z", NIGHT)
            + '<g clip-path="url(#hill)">'
            + "".join(line(f"M{150 + k * 9} 246Q{150 + k * 20} 300 {150 + k * 46} 390", RED if k % 2 else WINE, 4 + abs(k) * .5)
                      for k in range(-6, 7)) + "</g>"
            + line("M40 116q8-8 14 0q6-8 14 0M22 144q6-6 10 0q4-6 10 0M246 92q6-6 10 0q4-6 10 0", NIGHT, 2.8))


DRAWINGS = {"AT": austria, "BE": belgio, "BG": bulgaria, "CH": svizzera, "CZ": cechia, "DE": germania, "EE": estonia,
            "ES": spagna, "FR": francia, "HR": croazia, "HU": ungheria, "IE": irlanda, "LT": lituania, "LU": lussemburgo,
            "LV": lettonia, "NL": paesi_bassi, "PL": polonia, "PT": portogallo, "RO": romania, "SI": slovenia,
            "SK": slovacchia}


# What each drawing shows, for who hears the guide read aloud.
SAYS = {
    "AT": "Disegno: un campanile a cipolla in riva a un lago, tra le Alpi.",
    "BE": "Disegno: le case a gradoni lungo un canale e, dietro, la torre civica.",
    "BG": "Disegno: gli archi a strisce del monastero di Rila, con la chiesa e i monti.",
    "CH": "Disegno: una funivia che sale verso una cima innevata.",
    "CZ": "Disegno: il castello di Praga sopra il ponte, al tramonto.",
    "DE": "Disegno: la torre della televisione di Berlino e un treno sul viadotto.",
    "EE": "Disegno: le torri rotonde di Tallinn sotto la neve.",
    "ES": "Disegno: un paese bianco arrampicato sulla collina, attorno al campanile.",
    "FR": "Disegno: la torre Eiffel vista dai tetti di Parigi.",
    "HR": "Disegno: una città murata sul mare e due barche a vela.",
    "HU": "Disegno: il parlamento di Budapest che si specchia nel Danubio.",
    "IE": "Disegno: un faro sulle scogliere, di notte.",
    "LT": "Disegno: le mongolfiere sopra Vilnius e la torre sulla collina.",
    "LU": "Disegno: il grande arco del ponte sulla valle, in autunno.",
    "LV": "Disegno: le guglie di Riga dietro i cavi del ponte.",
    "NL": "Disegno: i campi di tulipani e un mulino a vento.",
    "PL": "Disegno: Varsavia di sera, con il palazzo della cultura tra i grattacieli.",
    "PT": "Disegno: un tram di Lisbona tra due facciate di piastrelle.",
    "RO": "Disegno: la strada a tornanti che sale sui Carpazi.",
    "SI": "Disegno: l’isola di Bled vista dall’alto, in mezzo al lago.",
    "SK": "Disegno: il castello di Bratislava sopra i filari di vite.",
}


# How far down the part shown on a phone stands, from 0 (the top) to 100. In the middle where it is not said.
FOCUS = {"BE": 12, "CH": 30, "CZ": 42, "DE": 16, "EE": 24, "ES": 34, "FR": 14, "HR": 78, "HU": 34, "IE": 28, "LT": 42,
         "LU": 62, "LV": 32, "NL": 62, "PL": 14, "RO": 72, "SK": 58}


def drawing(code: str) -> str:
    """The whole file for a country."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" height="{HEIGHT}">'
            f"{DRAWINGS[code]()}</svg>\n")
