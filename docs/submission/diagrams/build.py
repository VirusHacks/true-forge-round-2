"""Build the two architecture diagrams (HTML + 2x PNG) from one design system.

  uv run python docs/submission/diagrams/build.py      # writes out/workflow.{html,png}, out/graph.{html,png}

Colour means the same thing in both: violet = TrueForge, blue = our harness, amber = case evidence,
pink = a person decides, green = verified output. Every number is from docs/RUNS.md or a saved run.
"""

import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

INK, MUTED, LINE, BG = "#17143A", "#5A5876", "#E4E1F2", "#F7F6FC"
VIOLET, BLUE, AMBER, PINK, GREEN = "#6C5CE7", "#3D7BF0", "#F2B33D", "#E2508F", "#1FA97A"


# ---------- colour helpers ----------
def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def mix(h: str, other: str, t: float) -> str:
    a, b = _rgb(h), _rgb(other)
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b, strict=True))


def light(h: str, t: float = 0.35) -> str:
    return mix(h, "#ffffff", t)


def dark(h: str, t: float = 0.18) -> str:
    return mix(h, "#1a1640", t)


# ---------- isometric primitives ----------
class Iso:
    """Isometric drawing around a screen origin (ox, oy) with unit size s. x runs down-right, y down-left, z up."""

    def __init__(self, ox: float, oy: float, s: float = 26):
        self.ox, self.oy, self.s, self.parts = ox, oy, s, []
        self.xs: list[float] = []
        self.ys: list[float] = []

    def p(self, x: float, y: float, z: float) -> tuple[float, float]:
        pt = (self.ox + (x - y) * 0.866 * self.s, self.oy + (x + y) * 0.5 * self.s - z * self.s)
        self.xs.append(pt[0])
        self.ys.append(pt[1])
        return pt

    def fit(self, cx: float, base: float, extra: str = "") -> tuple[str, tuple[float, float, float, float]]:
        """Translate the drawing so it is centred on cx with its lowest point on base; return svg and bbox."""
        dx = cx - (min(self.xs) + max(self.xs)) / 2
        dy = base - max(self.ys)
        box = (min(self.xs) + dx, min(self.ys) + dy, max(self.xs) + dx, base)
        return f'<g transform="translate({dx:.1f},{dy:.1f})">{"".join(self.parts)}</g>{extra}', box

    def poly(self, pts, fill, stroke="none", sw=0, extra=""):
        d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        self.parts.append(f'<polygon points="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
                          f'stroke-linejoin="round" {extra}/>')

    def box(self, x, y, z, w, d, h, col, top=None, edge=None):
        p = self.p
        self.poly([p(x, y + d, z), p(x + w, y + d, z), p(x + w, y + d, z + h), p(x, y + d, z + h)], col)
        self.poly([p(x + w, y, z), p(x + w, y + d, z), p(x + w, y + d, z + h), p(x + w, y, z + h)], dark(col))
        self.poly([p(x, y, z + h), p(x + w, y, z + h), p(x + w, y + d, z + h), p(x, y + d, z + h)],
                  top or light(col), edge or "none", 1.2 if edge else 0)

    def plate(self, x, y, w, d, h=0.18):
        self.box(x, y, 0, w, d, h, "#E6E2F6", top="#FFFFFF", edge="#ECE9F9")

    def sheets(self, x, y, z, n, col, w=1.7, d=1.25):
        for i in range(n):
            c = col if i < n - 1 else "#FFFFFF"
            self.box(x - i * 0.06, y - i * 0.06, z + i * 0.2, w, d, 0.1, c, top=light(c, 0.2) if i < n - 1 else "#FFFFFF",
                     edge=None if i < n - 1 else "#EDEAF8")
        zt = z + (n - 1) * 0.2 + 0.1
        x0, y0 = x - (n - 1) * 0.06, y - (n - 1) * 0.06
        for k, (frac, c) in enumerate([(0.75, VIOLET), (0.55, PINK), (0.65, BLUE)]):
            a, b = self.p(x0 + 0.25, y0 + 0.3 + k * 0.28, zt), self.p(x0 + 0.25 + w * frac * 0.8, y0 + 0.3 + k * 0.28, zt)
            self.parts.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                              f'stroke="{c}" stroke-width="4" stroke-linecap="round" opacity=".85"/>')

    def sphere(self, x, y, z, r, col):
        cx, cy = self.p(x, y, z)
        gid = f"g{abs(hash((cx, cy, col))) % 10**8}"
        self.parts.append(
            f'<defs><radialGradient id="{gid}" cx="35%" cy="30%" r="75%"><stop offset="0" stop-color="{light(col, .55)}"/>'
            f'<stop offset="1" stop-color="{dark(col, .1)}"/></radialGradient></defs>'
            f'<ellipse cx="{cx:.1f}" cy="{cy + r * 0.9:.1f}" rx="{r * 0.9:.1f}" ry="{r * 0.35:.1f}" fill="#1a1640" opacity=".10"/>'
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r}" fill="url(#{gid})"/>')

    def link(self, a, b, col="#B9B2E8", w=3):
        (x1, y1), (x2, y2) = self.p(*a), self.p(*b)
        self.parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" '
                          f'stroke-width="{w}" stroke-linecap="round"/>')

    def cylinder(self, x, y, z, r, h, col):
        cx, cy = self.p(x, y, z)
        rx, ry, hh = r * self.s, r * self.s * 0.5, h * self.s
        self.parts.append(
            f'<path d="M{cx - rx:.1f},{cy:.1f} L{cx - rx:.1f},{cy - hh:.1f} A{rx:.1f},{ry:.1f} 0 0 1 {cx + rx:.1f},{cy - hh:.1f} '
            f'L{cx + rx:.1f},{cy:.1f} A{rx:.1f},{ry:.1f} 0 0 1 {cx - rx:.1f},{cy:.1f} Z" fill="{col}"/>'
            f'<ellipse cx="{cx:.1f}" cy="{cy - hh:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{light(col, .4)}"/>')

    def svg(self) -> str:
        return "".join(self.parts)


def badge(x, y, col, glyph) -> str:
    """A round white badge with a small glyph (check, lock, rupee) floating beside an icon."""
    g = {
        "check": f'<path d="M{x - 9},{y} l6,6 l12,-13" fill="none" stroke="{col}" stroke-width="4.5" '
                 f'stroke-linecap="round" stroke-linejoin="round"/>',
        "lock": f'<rect x="{x - 10}" y="{y - 3}" width="20" height="15" rx="3" fill="{col}"/>'
                f'<path d="M{x - 6},{y - 3} v-5 a6,6 0 0 1 12,0 v5" fill="none" stroke="{col}" stroke-width="3.5"/>',
        "rupee": f'<text x="{x}" y="{y + 8}" text-anchor="middle" font-family="Inter" font-weight="800" '
                 f'font-size="23" fill="{col}">₹</text>',
        "hash": f'<text x="{x}" y="{y + 8}" text-anchor="middle" font-family="Inter" font-weight="800" '
                f'font-size="23" fill="{col}">#</text>',
    }[glyph]
    return (f'<circle cx="{x}" cy="{y}" r="22" fill="#fff" stroke="{light(col, .55)}" stroke-width="2" '
            f'filter="url(#sh)"/>{g}')


# ---------- page shell ----------
CSS = f"""
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1920px;height:1080px;overflow:hidden;font-family:Inter,system-ui,sans-serif;color:{INK};
  background:radial-gradient(1300px 760px at 55% 45%,#FFFFFF,{BG})}}
#root{{position:relative;width:1920px;height:1080px}}
svg.layer{{position:absolute;inset:0}}
.abs{{position:absolute}}
.kick{{left:64px;top:46px;font-weight:700;font-size:17px;color:{VIOLET};letter-spacing:.01em}}
h1{{position:absolute;left:62px;top:70px;font-size:48px;font-weight:800;letter-spacing:-.022em;line-height:1.08}}
.sub{{left:64px;top:132px;font-size:20px;color:{MUTED};line-height:1.45;max-width:1300px;white-space:nowrap}}
.keys{{left:64px;top:178px;display:flex;gap:22px;font-size:15px;color:#3E3C5C;font-weight:600}}
.keys span{{display:flex;align-items:center;gap:8px}} .keys i{{width:13px;height:13px;border-radius:4px;display:inline-block}}
.lane{{border-radius:22px}}
.lt{{font-weight:800;font-size:19px}} .ls{{font-size:14.5px;color:{MUTED};margin-top:3px}}
.card{{background:#fff;border:1px solid {LINE};border-radius:16px;padding:14px 16px 14px 16px;
  box-shadow:0 6px 20px rgba(70,56,190,.07)}}
.ch{{display:flex;align-items:center;gap:10px;font-weight:800;font-size:18.5px;letter-spacing:-.01em}}
.n{{width:30px;height:30px;border-radius:50%;color:#fff;font-size:15px;font-weight:800;display:grid;place-items:center;flex:none}}
.card p{{font-size:14.5px;line-height:1.42;color:{MUTED};margin-top:7px}}
.pill{{background:#fff;border:1.5px solid;border-radius:999px;padding:4px 11px;font-size:13px;font-weight:700;
  white-space:nowrap;box-shadow:0 3px 10px rgba(70,56,190,.08)}}
.mono{{font-family:"JetBrains Mono",ui-monospace,Menlo,monospace;font-size:.92em}}
.foot{{left:64px;right:64px;bottom:30px;display:flex;justify-content:space-between;font-size:13.5px;color:#7A7896}}
"""


def page(title: str, body: str, svg: str, overlay: str = "") -> str:
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>'
            '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&'
            'family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">'
            f'<style>{CSS}</style></head><body><div id="root">'
            '<svg class="layer" viewBox="0 0 1920 1080" width="1920" height="1080">'
            '<defs><filter id="sh" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="3" '
            'stdDeviation="4" flood-color="#4b3fc4" flood-opacity=".14"/></filter>'
            + "".join(f'<marker id="ar{c[1:]}" viewBox="0 0 10 10" refX="7.5" refY="5" markerWidth="7" markerHeight="7" '
                      f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
                      for c in (VIOLET, BLUE, AMBER, PINK, GREEN, "#9C97C2"))
            + f'</defs>{svg}</svg>{body}'
            + (f'<svg class="layer" viewBox="0 0 1920 1080" width="1920" height="1080" style="pointer-events:none">'
               f'<defs><filter id="sh2" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="3" '
               f'stdDeviation="4" flood-color="#4b3fc4" flood-opacity=".14"/></filter></defs>'
               f'{overlay.replace("url(#sh)", "url(#sh2)")}</svg>' if overlay else "")
            + '</div></body></html>')


def arrow(points, col, dotted=False, w=4.5) -> str:
    """An orthogonal arrow through the given points with rounded corners."""
    pts = [points[0]] + [q for i, q in enumerate(points[1:], 1) if q != points[i - 1]]
    pts = [q for i, q in enumerate(pts) if i in (0, len(pts) - 1)
           or not ((pts[i - 1][0] == q[0] == pts[i + 1][0]) or (pts[i - 1][1] == q[1] == pts[i + 1][1]))]
    points = pts
    d, r = f"M{points[0][0]},{points[0][1]}", 14
    for i in range(1, len(points) - 1):
        (x0, y0), (x1, y1), (x2, y2) = points[i - 1], points[i], points[i + 1]
        dx0, dy0 = (x1 - x0), (y1 - y0)
        dx1, dy1 = (x2 - x1), (y2 - y1)
        l0, l1 = max(abs(dx0), abs(dy0)), max(abs(dx1), abs(dy1))
        a = (x1 - dx0 / l0 * min(r, l0 / 2), y1 - dy0 / l0 * min(r, l0 / 2))
        b = (x1 + dx1 / l1 * min(r, l1 / 2), y1 + dy1 / l1 * min(r, l1 / 2))
        d += f" L{a[0]:.1f},{a[1]:.1f} Q{x1},{y1} {b[0]:.1f},{b[1]:.1f}"
    d += f" L{points[-1][0]},{points[-1][1]}"
    dash = 'stroke-dasharray="1 11"' if dotted else ""
    return (f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="round" '
            f'stroke-linejoin="round" {dash} marker-end="url(#ar{col[1:]})"/>')


def card(x, y, w, h, n, col, title, text, extra="") -> str:
    num = f'<span class="n" style="background:{col}">{n}</span>' if n else ""
    return (f'<div class="abs card" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;'
            f'border-top:4px solid {col};{extra}"><div class="ch">{num}{title}</div><p>{text}</p></div>')


def pill(x, y, col, text, center=True) -> str:
    tf = "transform:translate(-50%,-50%);" if center else ""
    return f'<div class="abs pill" style="left:{x}px;top:{y}px;{tf}border-color:{light(col, .45)};color:{dark(col, .25)}">{text}</div>'


def keys(items) -> str:
    return '<div class="abs keys">' + "".join(f'<span><i style="background:{c}"></i>{t}</span>' for c, t in items) + "</div>"


KEYS = [(VIOLET, "TrueForge"), (BLUE, "Our harness (MCP server)"), (AMBER, "Case evidence"),
        (PINK, "A person decides"), (GREEN, "Verified output")]


# ---------- icons ----------
def icon(kind: str, cx: float, base: float, s: float = 27) -> str:
    """An isometric icon centred on cx, resting on base (its lowest point)."""
    g = Iso(0, 0, s)
    badges: list[tuple[str, str, str]] = []                   # (corner, colour, glyph)
    if kind == "files":
        g.sheets(-0.85, -0.62, 0, 5, AMBER)
    elif kind == "agent":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.35, VIOLET)
        g.box(-0.35, -0.35, 1.53, 0.7, 0.7, 0.45, light(VIOLET, .25))
    elif kind == "graph":
        g.plate(-1.6, -1.6, 3.2, 3.2)
        nodes = [(-0.1, -0.1, VIOLET), (-1.0, -0.9, AMBER), (0.9, -0.9, AMBER), (-0.9, 0.9, BLUE), (0.9, 0.8, AMBER)]
        for x, y, _ in nodes[1:]:
            g.link((nodes[0][0], nodes[0][1], 0.55), (x, y, 0.45))
        g.link((-1.0, -0.9, 0.45), (-0.9, 0.9, 0.45), "#D6D1F3", 2.5)
        for x, y, c in sorted(nodes, key=lambda n: n[0] + n[1]):
            g.sphere(x, y, 0.5 if c != VIOLET else 0.62, 11 if c != VIOLET else 15, c)
    elif kind == "triage":
        g.plate(-1.6, -1.6, 3.2, 3.2)
        cells = [(i, j) for i in range(3) for j in range(3)]
        for i, j in sorted(cells, key=lambda c: c[0] + c[1]):
            flagged = (i, j) in ((0, 2), (2, 1))
            g.box(-1.25 + i * 0.95, -1.25 + j * 0.95, 0.18 + (0.55 if flagged else 0), 0.6, 0.6, 0.6,
                  PINK if flagged else GREEN)
    elif kind == "subagents":
        g.plate(-1.9, -1.2, 3.8, 2.4)
        for x in (-1.55, -0.35, 0.85):
            g.box(x, -0.45, 0.18, 0.85, 0.85, 0.95, VIOLET)
            g.box(x + 0.12, -0.33, 1.13, 0.6, 0.6, 0.08, "#FFFFFF", top="#FFFFFF", edge="#E6E2F6")
    elif kind == "check":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.3, BLUE)
        badges = [("left", BLUE, "rupee"), ("right", GREEN, "check")]
    elif kind == "approve":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.3, PINK)
        badges = [("right", PINK, "lock")]
    elif kind == "output":
        g.sheets(-0.85, -0.62, 0, 4, GREEN)
        badges = [("right", GREEN, "check")]
    elif kind == "cube":
        g.plate(-1.2, -1.2, 2.4, 2.4)
        g.box(-0.6, -0.6, 0.18, 1.2, 1.2, 1.1, VIOLET)
        g.box(-0.42, -0.42, 1.28, 0.84, 0.84, 0.07, "#FFFFFF", top="#FFFFFF", edge="#E6E2F6")
    elif kind == "monitor":
        g.box(-0.5, -0.5, 0, 1.0, 1.0, 0.12, "#C9C3EE", top="#E9E6FA")
        g.box(-0.12, -0.12, 0.12, 0.24, 0.24, 0.55, "#8F87C9")
        g.box(-1.3, -0.1, 0.67, 2.6, 0.2, 1.65, "#2B2660", top="#4A4390")
        for k, (frac, c) in enumerate([(0.8, VIOLET), (0.55, PINK), (0.7, GREEN), (0.45, AMBER), (0.65, BLUE)]):
            a, b = g.p(-1.1, 0.12, 2.1 - k * 0.27), g.p(-1.1 + 2.2 * frac, 0.12, 2.1 - k * 0.27)
            g.parts.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="{c}" '
                           f'stroke-width="5" stroke-linecap="round"/>')
    elif kind == "pack":
        g.sheets(-0.85, -0.62, 0, 4, BLUE)
    elif kind == "rules":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.3, AMBER)
        badges = [("right", dark(AMBER, .3), "rupee")]
    elif kind == "guard":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.3, BLUE)
        badges = [("right", GREEN, "check")]
    elif kind == "verify":
        g.plate(-1.35, -1.35, 2.7, 2.7)
        g.box(-0.7, -0.7, 0.18, 1.4, 1.4, 1.3, GREEN)
        badges = [("right", dark(GREEN, .2), "hash")]
    elif kind == "lineage":
        g.plate(-1.7, -1.7, 3.4, 3.4)
        chain = [(-1.0, 1.0, AMBER), (-0.35, 0.35, VIOLET), (0.35, -0.35, BLUE), (1.0, -1.0, GREEN)]
        for (x0, y0, _), (x1, y1, _) in zip(chain, chain[1:], strict=False):
            g.link((x0, y0, 0.5), (x1, y1, 0.5), "#B9B2E8", 3.5)
        for x, y, c in sorted(chain, key=lambda n: n[0] + n[1]):
            g.sphere(x, y, 0.5, 11, c)
    elif kind == "models":
        for i, c in enumerate((VIOLET, PINK, GREEN)):
            g.cylinder(-0.9 + i * 0.9, 0.9 - i * 0.9, 0, 0.42, 1.1 + i * 0.12, c)
    svg, (x0, y0, x1, _) = g.fit(cx, base)
    for corner, col, glyph in badges:
        svg += badge(x1 - 6 if corner == "right" else x0 + 6, y0 + 14, col, glyph)
    return svg


# ---------- diagram 1: the review, end to end ----------
def lane_tab(x, y, h, col, title, sub) -> str:
    """A vertical tab on the left of a swimlane, reading bottom to top, text at the top end."""
    return (f'<div class="abs" style="left:{x + 34 - h / 2}px;top:{y + h / 2 - 34}px;width:{h}px;height:68px;'
            f'transform:rotate(-90deg);display:flex;flex-direction:column;justify-content:center;align-items:flex-end;'
            f'padding-right:18px"><div class="lt" style="color:{col};font-size:18px">{title}</div>'
            f'<div class="ls" style="font-size:13px">{sub}</div></div>')


def workflow() -> str:
    W, H = 270, 124
    TOP, BOT = 404, 724                                       # card tops in the TrueForge lane and the harness lane
    c = {2: (418, TOP), 5: (900, TOP), 7: (1300, TOP), 3: (418, BOT), 4: (730, BOT), 6: (1110, BOT)}
    cx = {n: x + W // 2 for n, (x, _) in c.items()}
    my = {n: y + H // 2 for n, (_, y) in c.items()}
    svg = ['<rect x="330" y="236" width="1262" height="298" rx="22" fill="#F2EFFF" stroke="#E1DBFB" stroke-width="1.5"/>',
           '<rect x="330" y="556" width="1262" height="298" rx="22" fill="#EEF4FF" stroke="#D6E5FC" stroke-width="1.5"/>',
           '<path d="M352,236 h46 v298 h-46 a22,22 0 0 1 -22,-22 v-254 a22,22 0 0 1 22,-22z" fill="#E7E2FF"/>',
           '<path d="M352,556 h46 v298 h-46 a22,22 0 0 1 -22,-22 v-254 a22,22 0 0 1 22,-22z" fill="#E0ECFF"/>']
    svg += [
        arrow([(300, 500), (412, 500)], PINK),                                             # 1 -> 2: start review
        arrow([(300, 820), (412, 820)], AMBER, dotted=True),                               # 1 -> 3: the files
        arrow([(cx[2], TOP + H), (cx[2], 604)], BLUE),                                     # 2 -> 3
        arrow([(c[3][0] + W, my[3]), (c[4][0] - 6, my[4])], BLUE),                         # 3 -> 4
        arrow([(c[4][0] + W, my[4]), (cx[5], my[4]), (cx[5], TOP + H + 6)], VIOLET),       # 4 -> 5
        arrow([(c[5][0] + W, my[5]), (cx[6], my[5]), (cx[6], 606)], BLUE),                 # 5 -> 6
        arrow([(c[6][0] + W, my[6]), (cx[7], my[6]), (cx[7], TOP + H + 6)], PINK),         # 6 -> 7
        arrow([(c[7][0] + W, my[7]), (1616, my[7])], GREEN),                               # 7 -> 8
    ]
    over = [icon("agent", cx[2], TOP - 10), icon("subagents", cx[5], TOP - 10), icon("approve", cx[7], TOP - 10),
            icon("graph", cx[3], BOT - 10), icon("triage", cx[4], BOT - 10), icon("check", cx[6], BOT - 10),
            icon("files", 180, 700, 31), icon("output", 1740, 404, 31), icon("models", 1376, 214, 18)]
    body = [
        '<div class="abs kick">Architecture 1 of 4 &middot; the review, end to end</div>',
        '<h1 style="font-size:45px">From a case folder to an approved, traceable answer</h1>',
        '<div class="abs sub">The model reads the evidence. Code computes every rupee. A person approves every action.</div>',
        keys(KEYS),
        f'<div class="abs card" style="left:1330px;top:150px;width:530px;height:72px;padding:12px 16px 12px 96px;'
        f'border-left:5px solid {VIOLET}"><div style="font-weight:800;font-size:16px">Any model, through TrueForge</div>'
        '<div style="font-size:13.5px;color:#5A5876;margin-top:3px;white-space:nowrap">TrueFoundry AI Gateway &middot; DeepSeek V4.1 Flash &middot; '
        '10 compared</div></div>',
        lane_tab(330, 236, 298, VIOLET, "TrueForge", "runs the agents and every model call"),
        lane_tab(330, 556, 298, BLUE, "Our harness &middot; MCP server", "decides what the model sees"),
        f'<div class="abs card" style="left:60px;top:236px;width:240px;height:618px;border-top:4px solid {AMBER};padding:18px">'
        f'<div class="ch"><span class="n" style="background:{AMBER}">1</span>Case folder</div>'
        "<p>The judge's or accountant's files, uploaded as a ZIP in the MSME Close Desk.</p>"
        f'<div class="pill" style="position:absolute;left:18px;top:249px;border-color:{light(PINK, .45)};color:{dark(PINK, .25)}">'
        '&#9654;&nbsp; Start review</div>'
        '<div style="position:absolute;left:18px;right:16px;bottom:18px;font-size:14px;line-height:1.6;color:#5A5876">'
        "Udyam certificates<br>Purchase orders, amendments<br>Invoices &middot; emails<br>Ledger &middot; goods receipts</div></div>",
        f'<div class="abs card" style="left:1620px;top:236px;width:240px;height:618px;border-top:4px solid {GREEN};padding:18px">'
        f'<div class="ch"><span class="n" style="background:{GREEN}">8</span>Traceable answer</div>'
        '<div style="position:absolute;left:18px;right:14px;top:206px;font-size:14.5px;line-height:1.42;color:#3E3C5C">'
        + "".join(f'<div style="display:flex;gap:10px;margin-bottom:15px"><span style="color:{GREEN};font-weight:800">&#10003;</span>'
                  f"<span>{t}</span></div>" for t in (
                      "<b>Answer sheet</b>: every figure opens its page or row",
                      "<b>Payment batch</b> released (mock) with the tax-audit schedule",
                      "<b>Form MSME-1</b> filed",
                      "<b>Action ledger</b>: each action recorded once"))
        + f'</div><div style="position:absolute;left:18px;right:16px;bottom:18px;padding-top:14px;border-top:1px solid {LINE};'
        'font-size:13.5px;line-height:1.5;color:#5A5876">Every rupee comes from code, never from the model.</div></div>',
        card(*c[2], W, H, 2, VIOLET, "Start the review", "The <b>msme-review</b> agent. The whole run is one visible session."),
        card(*c[3], W, H, 3, BLUE, "Read and link", "Every page and row is tied to its supplier. No model."),
        card(*c[4], W, H, 4, BLUE, "Triage", "Rules draft every supplier's facts. Only unclear suppliers go to the model."),
        card(*c[5], W, H, 5, VIOLET, "Investigate", "One subagent per flagged supplier, in parallel, each with one evidence pack."),
        card(*c[6], W, H, 6, BLUE, "Check and compute", "Every quote must be on its page. Code computes every rupee."),
        card(*c[7], W, H, 7, PINK, "A person approves", "Payment and MSME-1 filing, tied to the checked findings."),
        pill(cx[2], 545, BLUE, "start_case"), pill(cx[5], 545, VIOLET, "flagged suppliers"),
        pill(cx[6], 545, BLUE, "facts with quotes"), pill(cx[7], 545, PINK, "evidence card"),
        '<div class="abs" style="left:60px;top:890px;right:60px;display:grid;grid-template-columns:repeat(4,1fr);gap:18px">'
        + "".join(f'<div class="card" style="padding:17px 22px;border-left:5px solid {col}"><div style="font-size:27px;font-weight:800;'
                  f'letter-spacing:-.02em;color:{dark(col, .2)}">{big}</div><p style="margin-top:3px">{small}</p></div>'
                  for col, big, small in (
                      (GREEN, "120 of 120", "live runs exact on DeepSeek and the Claude models; 0 silent errors"),
                      (BLUE, "600 invoices, 105 s", "hard case exact; one prompt and TrueForge alone gave no answer"),
                      (VIOLET, "$0.004 a case", "median judge-style case on DeepSeek V4.1 Flash, about 20 s"),
                      (PINK, "100% traceable", "every figure opens its page or row; a person approves every action")))
        + "</div>",
        '<div class="abs foot"><span>Numbers give the order of one review &middot; solid arrows: the review &middot; '
        'dotted: the case files</span><span>Figures from live runs (docs/RUNS.md)</span></div>',
    ]
    return page("MSME review: architecture 1 of 4", "".join(body), "".join(svg), "".join(over))


# ---------- diagram 2: graph engineering and the agents ----------
def chip(x, y, w, col, title, sub, strong=False) -> str:
    border = f"2px solid {col}" if strong else f"1px solid {LINE}"
    return (f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px;background:#fff;border:{border};border-radius:12px;'
            f'padding:8px 12px 8px 14px;box-shadow:0 4px 14px rgba(70,56,190,.07);border-left:5px solid {col}">'
            f'<div style="font-weight:700;font-size:14.5px">{title}</div>'
            f'<div style="font-size:12.5px;color:{MUTED};margin-top:2px">{sub}</div></div>')


def panel(x, y, w, h, col, n, title, sub) -> tuple[str, str]:
    rect = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{light(col, .93)}" '
            f'stroke="{light(col, .78)}" stroke-width="1.5"/>')
    head = (f'<div class="abs" style="left:{x + 22}px;top:{y + 18}px;width:{w - 44}px">'
            f'<div class="ch" style="font-size:20px"><span class="n" style="background:{col}">{n}</span>{title}</div>'
            f'<div class="ls" style="margin:4px 0 0 40px">{sub}</div></div>')
    return rect, head


def zone(x, y, w, h, fill, stroke, label, col) -> tuple[str, str]:
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>',
            f'<div class="abs" style="left:{x + 20}px;top:{y + 12}px;font-weight:800;font-size:15.5px;color:{col}">{label}</div>')


def node(x, y, w, h, n, col, title, tool, text) -> str:
    num = f'<span class="n" style="background:{col};width:26px;height:26px;font-size:13.5px">{n}</span>' if n else ""
    tl = f'<div class="mono" style="font-size:12.5px;color:{dark(col, .15)};margin-top:5px;font-weight:600">{tool}</div>' if tool else ""
    return (f'<div class="abs card" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;padding:11px 13px;'
            f'border-top:4px solid {col}"><div class="ch" style="font-size:16px;gap:8px">{num}{title}</div>{tl}'
            f'<p style="font-size:13.2px;line-height:1.38;margin-top:5px">{text}</p></div>')


def architecture() -> str:
    svg, body, over = [], [], []
    for z in (zone(60, 200, 370, 270, "#FFF4F8", "#F8D9E6", "You", dark(PINK, .1)),
              zone(60, 500, 370, 380, "#FFF8EA", "#F6E3B8", "Case files", dark(AMBER, .3)),
              zone(460, 200, 1400, 270, "#F2EFFF", "#E1DBFB", "", VIOLET),
              zone(460, 500, 1400, 380, "#EEF4FF", "#D6E5FC", "", BLUE)):
        svg.append(z[0])
        body.append(z[1])
    svg += ['<path d="M482,200 h28 v270 h-28 a22,22 0 0 1 -22,-22 v-226 a22,22 0 0 1 22,-22z" fill="#E7E2FF"/>',
            '<path d="M482,500 h28 v380 h-28 a22,22 0 0 1 -22,-22 v-336 a22,22 0 0 1 22,-22z" fill="#E0ECFF"/>']
    body += [lane_tab(452, 200, 270, VIOLET, "TrueForge", "agents and model calls"),
             lane_tab(452, 500, 380, BLUE, "Our harness &middot; MCP server", "graphs, rules and checks")]
    TB, HB = 330, 640                                     # icon bases in the TrueForge and harness zones
    over += [icon("monitor", 245, TB - 6, 24), icon("files", 245, HB - 8, 28),
             icon("agent", 640, TB, 22), icon("subagents", 960, TB, 22), icon("models", 1240, TB - 4, 17),
             icon("approve", 1500, TB, 22),
             icon("graph", 640, HB, 22), icon("pack", 860, HB - 4, 24), icon("guard", 1080, HB, 22),
             icon("rules", 1290, HB, 22), icon("verify", 1500, HB, 22), icon("lineage", 1720, HB, 21)]
    svg += [
        arrow([(410, 396), (519, 396)], PINK),
        arrow([(410, 752), (534, 752)], AMBER, dotted=True),
        arrow([(640, 452), (640, 538)], BLUE),
        arrow([(712, 598), (808, 598)], BLUE),
        arrow([(860, 552), (860, 485), (930, 485), (930, 458)], VIOLET),
        arrow([(990, 452), (990, 485), (1080, 485), (1080, 538)], BLUE),
        arrow([(1150, 598), (1218, 598)], BLUE),
        arrow([(1360, 598), (1428, 598)], GREEN),
        arrow([(1500, 538), (1500, 458)], PINK),
        arrow([(1615, 396), (1720, 396), (1720, 538)], PINK),
        arrow([(1075, 396), (1129, 396)], "#9C97C2", dotted=True, w=3.5),
    ]
    TH, HH = 340, 650
    body += [
        node(80, TH, 330, 112, 1, PINK, "MSME Close Desk", "", "Upload the case as a ZIP and press Start review. "
             "The answer sheet comes back here."),
        node(80, HH, 330, 112, "", AMBER, "Case folder", "", "Udyam certificates, POs, invoices, emails, ledger and "
             "goods receipts. Synthetic or the judge's own."),
        f'<div class="abs" style="left:80px;top:782px;width:330px;font-size:13.5px;line-height:1.45;color:#3E3C5C">'
        f'<b style="color:{dark(GREEN, .2)}">Unseen inputs:</b> 12 of 12 random judge-style cases exact, plus a held-out '
        'case written outside our generator.</div>',
        node(525, TH, 230, 112, 2, VIOLET, "Main agent", "msme-review", "Orchestrates only. One visible session."),
        node(845, TH, 230, 112, 5, VIOLET, "Subagents", "one per flagged supplier", "In parallel, each with a fresh context."),
        node(1135, TH, 210, 112, "", "#9C97C2", "Any model", "TrueFoundry AI Gateway", "DeepSeek V4.1 Flash by default."),
        node(1385, TH, 230, 112, 9, PINK, "A person approves", "release_payment_batch, file_return",
             "Tied to the findings hash."),
        node(540, HH, 200, 112, 3, BLUE, "Evidence graph", "start_case", "Every page and row linked to its supplier."),
        node(760, HH, 200, 112, 4, BLUE, "Context pack", "get_context_pack", "One supplier's evidence, under 12K."),
        node(980, HH, 200, 112, 6, BLUE, "Guards", "record_facts", "Refuse any fact not quoted from its page."),
        node(1190, HH, 200, 112, 7, AMBER, "Rules engine", "compute_review", "Every date and rupee, in code."),
        node(1400, HH, 200, 112, 8, GREEN, "Verify", "verify_findings", "Re-checks every citation; findings hash."),
        node(1620, HH, 220, 112, 10, GREEN, "Ledger, lineage", "trace_figure", "Each action once; every figure traced."),
    ]
    steps = ["start_case", "get_context_pack", "record_facts", "compute_review", "verify_findings",
             "release_payment_batch", "file_return"]
    chips = ('<span style="color:#9C97C2;font-weight:800">&rarr;</span>').join(
        f'<span class="mono" style="background:#fff;border:1.5px solid {light(PINK if i > 4 else BLUE, .45)};border-radius:8px;'
        f'padding:4px 9px;font-size:12.5px;font-weight:600;color:{dark(PINK if i > 4 else BLUE, .25)}">'
        f'{"&#128274; " if i > 4 else ""}{t}</span>' for i, t in enumerate(steps))
    body.append(f'<div class="abs" style="left:484px;top:786px;width:1356px"><div style="font-size:13.5px;font-weight:700;'
                f'color:{dark(BLUE, .25)}">Workflow graph: the server accepts these calls only in this order; '
                'any new fact changes the findings hash and approval is asked again</div>'
                f'<div style="display:flex;align-items:center;gap:8px;margin-top:9px;flex-wrap:nowrap">{chips}</div></div>')
    body.append('<div class="abs" style="left:484px;top:852px;font-size:12.5px;color:#7A7896">Stages: new &rarr; started '
                '&rarr; computed &rarr; verified &rarr; released &middot; checkpointed after each call, so a restart loses nothing</div>')
    body += ['<div class="abs kick">Architecture 2 of 4 &middot; where each stage runs</div>',
             '<h1 style="font-size:44px">TrueForge agents on our graph harness</h1>',
             '<div class="abs sub">TrueForge runs the agents and every model call. Our MCP server holds the graphs, the rules '
             'and the checks. Numbers follow one review.</div>']
    body.append('<div class="abs" style="left:60px;top:900px;right:60px;display:grid;grid-template-columns:repeat(4,1fr);gap:16px">'
                + "".join(f'<div class="card" style="padding:13px 17px;border-left:5px solid {col}"><div style="font-weight:800;'
                          f'font-size:16.5px">{t}</div><p style="font-size:13.2px;margin-top:4px">{d}</p></div>'
                          for col, t, d in (
                              (AMBER, "The model never computes a rupee", "Rules in code, checked by an independent "
                               "oracle that caught 10 of 10 planted bugs."),
                              (BLUE, "No fact without its quote", "Quotes must be on the cited page; another supplier's "
                               "papers and injected text are refused."),
                              (PINK, "No action without a person", "TrueForge approval on the payment and the MSME-1 "
                               "filing, tied to the checked findings."),
                              (GREEN, "Every figure traceable", "Evidence, fact, rule, figure: each with its file, page "
                               "or row, opened from the answer sheet.")))
                + "</div>")
    return page("MSME review: architecture 2 of 4", "".join(body), "".join(svg), "".join(over))


def context() -> str:
    svg, body, over = [], [], []
    body += ['<div class="abs kick">Architecture 4 of 4 &middot; context engineering</div>',
             '<h1 style="font-size:44px">Each agent reads only what it needs</h1>',
             '<div class="abs sub">The hard case is about 167K characters. A subagent reads one supplier\'s pack of about '
             '12K, with a receipt for anything left out.</div>']
    for z in (zone(60, 200, 400, 620, "#FFF8EA", "#F6E3B8", "The whole case", dark(AMBER, .3)),
              zone(500, 200, 760, 620, "#EEF4FF", "#D6E5FC", "Context pack for one supplier &middot; built by our harness", BLUE),
              zone(1300, 200, 560, 620, "#F2EFFF", "#E1DBFB", "What each agent keeps &middot; TrueForge", VIOLET)):
        svg.append(z[0])
        body.append(z[1])
    over.append(icon("files", 260, 400, 40))
    body.append('<div class="abs" style="left:88px;top:430px;width:350px">'
                + "".join(f'<div style="display:flex;justify-content:space-between;border-bottom:1px solid {LINE};padding:9px 0;'
                          f'font-size:15px"><span style="color:{MUTED}">{k}</span><b>{v}</b></div>'
                          for k, v in (("Documents and emails", "203"), ("Suppliers", "30"), ("Invoices", "600"),
                                       ("Text", "&asymp; 167K characters")))
                + f'<div style="margin-top:18px;font-size:14px;line-height:1.5;color:#3E3C5C"><b style="color:{dark(PINK, .1)}">'
                'Pasted into one prompt:</b> no answer, 0 of 600. <b style="color:{0}">With a plain file reader:</b> '
                'no answer after 3.1M tokens.</div></div>'.format(dark(PINK, .1)))
    bars = [("Whole case", 100, AMBER, "167K"), ("One pack", 7.1, BLUE, "11.8K")]
    body.append('<div class="abs" style="left:88px;top:700px;width:350px">'
                f'<div style="font-size:13px;font-weight:700;color:{MUTED};margin-bottom:6px">What one subagent reads</div>'
                + "".join(f'<div style="display:grid;grid-template-columns:86px 1fr 52px;align-items:center;gap:8px;margin-top:7px;'
                          f'font-size:13.5px"><span>{t}</span><span style="height:14px;border-radius:7px;background:#F1E7CF;'
                          f'position:relative"><span style="position:absolute;inset:0 auto 0 0;width:{v}%;border-radius:7px;'
                          f'background:{c}"></span></span><b style="text-align:right">{n}</b></div>' for t, v, c, n in bars)
                + "</div>")
    svg.append(arrow([(460, 495), (520, 495)], BLUE, w=5))
    body.append(pill(490, 470, BLUE, "graph"))
    rows = [("Supplier master row", "who the supplier is; always kept", BLUE),
            ("Ledger and receipt rows", "its invoices and payments in the year", BLUE),
            ("Document excerpts, with pages", "a long page keeps its start and end, so signatures survive", AMBER),
            ("Emails, ranked", "linked by the graph, inside the 15-day window, then text search (BM25)", AMBER),
            ("Gaps", "evidence that should exist but was not found", PINK),
            ("Draft facts and flags", "the rule pass's answer, for the model to check and correct", GREEN),
            ("Evidence rules", "subagents get no instructions in TrueForge, so the rules travel in the pack", VIOLET),
            ("Receipt and document list", "what was included, what was cut, what it may expand", "#9C97C2")]
    body.append(f'<div class="abs" style="left:524px;top:244px;width:712px">'
                f'<div style="display:flex;align-items:center;gap:12px;font-size:13.5px;color:{MUTED}">'
                f'<span style="flex:1;height:12px;border-radius:6px;background:#E4E9F8;position:relative">'
                f'<span style="position:absolute;left:0;top:0;bottom:0;width:98%;border-radius:6px;background:{BLUE}"></span></span>'
                '<b style="color:#17143A">11.8K of 12K characters</b> median, hard case</div>'
                + "".join(f'<div style="display:grid;grid-template-columns:30px 238px 1fr;align-items:center;gap:10px;background:#fff;'
                          f'border:1px solid {LINE};border-left:5px solid {c};border-radius:11px;padding:9px 12px;margin-top:9px;'
                          f'box-shadow:0 3px 10px rgba(70,56,190,.05)"><span class="n" style="background:{c};width:24px;height:24px;'
                          f'font-size:12.5px">{i + 1}</span><b style="font-size:15px">{t}</b>'
                          f'<span style="font-size:13.5px;color:{MUTED}">{d}</span></div>'
                          for i, (t, d, c) in enumerate(rows))
                + '<div style="margin-top:14px;font-size:13.5px;line-height:1.5;color:#3E3C5C"><b>How 12K is shared:</b> the '
                'master row and gaps always fit; rows, documents and emails share the rest. Anything cut is named in the '
                'receipt and can be fetched with <span class="mono">expand(doc, page)</span>.</div></div>')
    svg.append(arrow([(1260, 495), (1320, 495)], VIOLET, w=5))
    over += [icon("cube", 1420, 330, 20), icon("agent", 1420, 590, 20)]
    side = [(250, "Subagent, fresh context", "Reads one pack. Calls <span class='mono'>expand(doc, page)</span> only when "
             "it needs more: 57 page reads on the hard case."),
            (510, "Main agent", "Sees facts and results, never documents. TrueForge compacts its context past 80K tokens.")]
    for y, t, d in side:
        body.append(f'<div class="abs" style="left:1500px;top:{y}px;width:340px"><div style="font-weight:800;font-size:16.5px">{t}</div>'
                    f'<p style="font-size:14px;line-height:1.45;color:{MUTED};margin-top:5px">{d}</p></div>')
    svg.append(arrow([(1420, 352), (1420, 470)], BLUE))
    body.append(pill(1420, 410, BLUE, '<span class="mono">record_facts</span> &middot; quoted facts only'))
    body.append(f'<div class="abs card" style="left:1324px;top:690px;width:512px;padding:12px 16px;border-left:5px solid {BLUE}">'
                '<div style="font-weight:800;font-size:15.5px">State lives in the harness, not the chat</div>'
                '<p style="font-size:13.5px;margin-top:4px">Recorded facts are checkpointed by the server, so compaction or a '
                'restart loses nothing.</p></div>')
    body.append('<div class="abs" style="left:60px;top:850px;right:60px;display:grid;grid-template-columns:repeat(4,1fr);gap:16px">'
                + "".join(f'<div class="card" style="padding:18px 22px;border-left:5px solid {col}"><div style="font-size:28px;'
                          f'font-weight:800;letter-spacing:-.02em;color:{dark(col, .2)}">{big}</div><p style="margin-top:3px">{small}</p></div>'
                          for col, big, small in (
                              (BLUE, "&asymp; 7% of the case", "is what one subagent reads: 11.8K of 167K characters"),
                              (VIOLET, "30 in parallel", "packs on the hard case: 600 invoices exact in 105 s"),
                              (GREEN, "0.88M tokens, exact", "against 3.1M tokens and no answer for TrueForge alone"),
                              (AMBER, "78&ndash;92% cached", "of input tokens, served from the prompt cache")))
                + "</div>")
    body.append('<div class="abs foot"><span>Pack built by <span class="mono">harness/context/pack.py</span> from the evidence '
                'graph; numbers from live runs on the hard case</span><span>docs/RUNS.md</span></div>')
    return page("MSME review: architecture 4 of 4", "".join(body), "".join(svg), "".join(over))


# ---------- diagram 3: graph engineering, every node and edge ----------
KIND = {"supplier": VIOLET, "doc": AMBER, "email": AMBER, "row": "#8C88AE", "evidence": AMBER, "fact": VIOLET,
        "figure": BLUE, "result": GREEN, "state": BLUE, "refused": "#8C88AE", "action": PINK}


class G:
    """A small graph on the page: HTML nodes with anchors, SVG edges with label pills."""

    def __init__(self):
        self.nodes: dict[str, tuple[float, float, float, float]] = {}
        self.svg: list[str] = []
        self.html: list[str] = []

    def node(self, nid, x, y, w, h, kind, title, sub="", glyph=""):
        col = KIND[kind]
        self.nodes[nid] = (x, y, w, h)
        g = (f'<span style="font-size:10.5px;font-weight:800;color:#fff;background:{col};border-radius:5px;padding:1px 5px;'
             f'margin-right:6px">{glyph}</span>') if glyph else ""
        self.html.append(
            f'<div class="abs" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:#fff;border:1.5px solid '
            f'{light(col, .5)};border-left:5px solid {col};border-radius:11px;padding:6px 10px;box-shadow:0 4px 12px '
            f'rgba(70,56,190,.08);display:flex;flex-direction:column;justify-content:center">'
            f'<div style="font-weight:700;font-size:13.5px;white-space:nowrap">{g}{title}</div>'
            + (f'<div style="font-size:11.5px;color:{MUTED};margin-top:1px;white-space:nowrap">{sub}</div>' if sub else "")
            + "</div>")

    def circle(self, nid, cx, cy, r, col, title, sub=""):
        self.nodes[nid] = (cx - r, cy - r, 2 * r, 2 * r)
        self.svg.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{col}" filter="url(#sh)"/>'
                        f'<circle cx="{cx}" cy="{cy}" r="{r + 5}" fill="none" stroke="{light(col, .6)}" stroke-width="3"/>')
        self.html.append(f'<div class="abs" style="left:{cx - 70}px;top:{cy - (16 if sub else 9)}px;width:140px;text-align:center;'
                         f'color:#fff"><div style="font-weight:800;font-size:14px">{title}</div>'
                         + (f'<div style="font-size:10.5px;opacity:.9">{sub}</div>' if sub else "") + "</div>")

    def anchor(self, nid, side):
        x, y, w, h = self.nodes[nid]
        return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y), "b": (x + w / 2, y + h),
                "c": (x + w / 2, y + h / 2)}[side]

    def edge(self, a, sa, b, sb, col, label="", dashed=False, bend=0.0, lpos=0.5, arrow_=True, w=2.6, mono=True):
        (x1, y1), (x2, y2) = self.anchor(a, sa), self.anchor(b, sb)
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        nx, ny = -(y2 - y1), (x2 - x1)
        ln = max((nx * nx + ny * ny) ** 0.5, 1)
        cx, cy = mx + nx / ln * bend, my + ny / ln * bend
        dash = 'stroke-dasharray="7 6"' if dashed else ""
        mk = f'marker-end="url(#ar{col[1:]})"' if arrow_ else ""
        self.svg.append(f'<path d="M{x1:.1f},{y1:.1f} Q{cx:.1f},{cy:.1f} {x2:.1f},{y2:.1f}" fill="none" stroke="{col}" '
                        f'stroke-width="{w}" stroke-linecap="round" {dash} {mk}/>')
        if label:
            t = lpos
            lx = (1 - t) ** 2 * x1 + 2 * (1 - t) * t * cx + t * t * x2
            ly = (1 - t) ** 2 * y1 + 2 * (1 - t) * t * cy + t * t * y2
            txt = f'<span class="mono">{label}</span>' if mono else label
            self.html.append(f'<div class="abs" style="left:{lx:.0f}px;top:{ly:.0f}px;transform:translate(-50%,-50%);'
                             f'background:#fff;border:1.5px solid {light(col, .5)};border-radius:999px;padding:2px 9px;'
                             f'font-size:11.5px;font-weight:600;color:{dark(col, .3)};white-space:nowrap">{txt}</div>')

    def loop(self, nid, col, label, up=True, dx=0.0):
        x, y, w, h = self.nodes[nid]
        cx = x + w / 2
        y0 = y if up else y + h
        dy = -70 if up else 70
        self.svg.append(f'<path d="M{cx - 18},{y0 + (4 if up else -4)} C{cx - 60},{y0 + dy} {cx + 60},{y0 + dy} '
                        f'{cx + 18},{y0 + (4 if up else -4)}" fill="none" stroke="{col}" stroke-width="2.6" '
                        f'marker-end="url(#ar{col[1:]})"/>')
        self.html.append(f'<div class="abs" style="left:{cx + dx:.0f}px;top:{y0 + dy * 0.92:.0f}px;transform:translate(-50%,-50%);'
                         f'background:#fff;border:1.5px solid {light(col, .5)};border-radius:999px;padding:2px 9px;font-size:11.5px;'
                         f'font-weight:600;color:{dark(col, .3)};white-space:nowrap">{label}</div>')


def graphs() -> str:
    svg, body = [], []
    for args in ((60, 200, 880, 500, BLUE, 1, "Evidence graph", "what each agent reads &middot; built by "
                  "<span class='mono'>start_case</span>, no model &middot; supplier H2V09 from hard-2"),
                 (970, 200, 890, 500, VIOLET, 2, "Workflow graph", "what an agent may do next &middot; states are nodes, "
                  "tool calls are edges"),
                 (60, 722, 1800, 330, GREEN, 3, "Lineage graph", "how one figure was made &middot; invoice GSC-02 from "
                  "hard-2, exactly as <span class='mono'>trace_figure</span> returns it")):
        r, h = panel(*args)
        svg.append(r)
        body.append(h)
    # 1. evidence graph: the real links of supplier H2V09
    e = G()
    e.circle("s", 470, 452, 46, VIOLET, "H2V09", "supplier")
    e.node("udyam", 92, 300, 214, 50, "doc", "UDYAM_H2V09.pdf", "Udyam certificate &middot; page 1", "PDF")
    e.node("m09", 92, 432, 214, 50, "email", "M09 objection email", "names only the PO", "EMAIL")
    e.node("m10", 92, 564, 214, 50, "email", "M10 removal email", "from the supplier", "EMAIL")
    e.node("po", 644, 300, 214, 50, "doc", "PO_PO-SE-709.pdf", "purchase order &middot; page 1", "PDF")
    e.node("inv", 644, 432, 214, 50, "row", "Invoice CSW/2027/044", "ledger.csv row", "ROW")
    e.node("grn", 600, 572, 156, 50, "row", "Goods receipt", "grn.csv row", "ROW")
    e.node("pay", 776, 572, 150, 50, "row", "Payments", "ledger.csv rows", "ROW")
    e.edge("udyam", "r", "s", "l", BLUE, "gstin, udyam no., name", bend=-10, arrow_=False)
    e.edge("m09", "r", "s", "l", BLUE, "PO-SE-709", arrow_=False)
    e.edge("m10", "r", "s", "l", BLUE, "PO-SE-709, name", bend=10, arrow_=False)
    e.edge("po", "l", "s", "r", BLUE, "PO-SE-709, name", bend=10, arrow_=False)
    e.edge("inv", "l", "s", "r", "#8C88AE", "vendor id", arrow_=False)
    e.edge("inv", "b", "grn", "t", "#8C88AE", "invoice no.", arrow_=False)
    e.edge("inv", "b", "pay", "t", "#8C88AE", "reference", arrow_=False)
    svg += e.svg
    body += e.html
    body.append(f'<div class="abs" style="left:88px;top:630px;width:830px;font-size:12.8px;line-height:1.5;color:#3E3C5C">'
                f'<b style="color:{dark(BLUE, .2)}">Blue edge</b>: an identifier found on a page, stored with the page and the '
                f'identifier. <b style="color:#5E5A86">Grey edge</b>: a table join. Hard case: 1,117 links in 66 ms; a trigram '
                'prefilter skips 259,807 regex checks and finds the same links as a full scan.</div>')
    # 2. workflow graph: the server's state machine
    w = G()
    Y = 452
    for nid, cx, t, col in (("new", 1040, "new", "#8C88AE"), ("started", 1215, "started", BLUE),
                            ("computed", 1410, "computed", BLUE), ("verified", 1605, "verified", GREEN),
                            ("released", 1790, "released", PINK)):
        w.circle(nid, cx, Y, 46, col, t)
    w.edge("new", "r", "started", "l", BLUE, "start_case")
    w.edge("started", "r", "computed", "l", BLUE, "compute_review")
    w.edge("computed", "r", "verified", "l", GREEN, "verify_findings")
    w.edge("verified", "r", "released", "l", PINK, "&#128274; release")
    w.loop("started", BLUE, '<span class="mono">get_context_pack, record_facts &#10003;</span>', dx=-100)
    w.edge("verified", "t", "started", "t", "#8C88AE", "a new fact clears the hash", dashed=True, bend=120,
           lpos=0.5, mono=False)
    w.node("refused", 1208, 600, 210, 50, "refused", "Refused, reason named", "nothing recorded; fix and resend", "NO")
    w.edge("started", "b", "refused", "t", "#8C88AE", "record_facts &#10007;", dashed=True, bend=-12, lpos=0.3)
    w.edge("computed", "b", "refused", "t", "#8C88AE", "verify_findings &#10007;", dashed=True, bend=12, lpos=0.3)
    w.node("msme1", 1620, 600, 220, 50, "action", "Form MSME-1 filed", "same findings hash", "ACTION")
    w.edge("verified", "b", "msme1", "t", PINK, "&#128274; file_return", lpos=0.45)
    svg += w.svg
    body += w.html
    body.append('<div class="abs" style="left:996px;top:660px;width:840px;font-size:12.8px;line-height:1.5;color:#3E3C5C">'
                '&#128274; = TrueForge asks a person. A call out of order gets &ldquo;Not yet: call &hellip; first&rdquo;. '
                'After release the review is closed. Every transition is checkpointed.</div>')
    # 3. lineage graph of GSC-02
    L = G()
    c1, c2, c3, c4, c5 = 92, 448, 800, 1120, 1478
    L.node("scope", c1, 818, 232, 46, "fact", "Udyam: Small, NIC 25920", "certificate page 1")
    L.node("recv", c1, 888, 232, 46, "evidence", "Goods received 15 Feb 2027", "grn.csv row H2G10")
    L.node("terms", c1, 958, 232, 46, "fact", "PO-SE-708: 60 days, signed", "purchase order page 1")
    L.node("inv", c2, 818, 232, 46, "evidence", "Invoice GSC-02: &#8377;1,50,000", "ledger.csv row H2E16")
    L.node("acc", c2, 888, 232, 46, "figure", "Accepted 15 Feb 2027", "computed")
    L.node("days", c2, 958, 232, 46, "figure", "45 credit days", "computed")
    L.node("due", c3, 922, 200, 46, "figure", "Due 1 Apr 2027", "accepted + credit days")
    L.node("p0", c4, 872, 250, 46, "evidence", "Paid &#8377;50,000 on 28 Mar", "ledger row H2E18 &middot; on time")
    L.node("p1", c4, 972, 250, 46, "evidence", "Paid &#8377;1,00,000 on 12 Apr", "ledger row H2E19 &middot; late")
    L.node("res", c5, 910, 362, 70, "result", "&#8377;1,00,000 disallowed", "&#8377;50,000 allowed &middot; MSMED s.16 interest &#8377;565")
    lg = "#9C97C2"
    L.edge("scope", "r", "inv", "l", lg, "s.2 in scope", mono=False)
    L.edge("recv", "r", "acc", "l", lg, "no objection", mono=False)
    L.edge("terms", "r", "days", "l", lg, "s.15: &le; 45 days", mono=False)
    L.edge("acc", "r", "due", "l", lg, "")
    L.edge("days", "r", "due", "l", lg, "")
    L.edge("due", "r", "p0", "l", lg, "by the due date?", mono=False, lpos=0.42)
    L.edge("due", "r", "p1", "l", lg, "")
    L.edge("p0", "r", "res", "l", lg, "")
    L.edge("p1", "r", "res", "l", lg, "s.37(2)(g)", mono=False, lpos=0.45)
    svg += L.svg
    body += L.html
    body.append('<div class="abs" style="left:1420px;top:740px;display:flex;gap:14px;font-size:12.5px;color:#3E3C5C">'
                + "".join(f'<span style="display:flex;align-items:center;gap:6px"><i style="width:12px;height:12px;border-radius:3px;'
                          f'background:{c};display:inline-block"></i>{t}</span>' for c, t in
                          ((AMBER, "evidence"), (VIOLET, "fact, quoted"), (BLUE, "figure, by code"), (GREEN, "result")))
                + "</div>")
    head = ['<div class="abs kick">Architecture 3 of 4 &middot; graph engineering</div>',
            '<h1 style="font-size:44px">Three graphs, every node and edge</h1>',
            '<div class="abs sub">Our MCP server builds and enforces them. The model never edits a graph; it can only add '
            'quoted facts, which the graphs check.</div>']
    return page("MSME review: architecture 3 of 4", "".join(head + body), "".join(svg))


def render(name: str, html: str) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.html").write_text(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    "--window-size=1920,1080", "--virtual-time-budget=8000", f"--screenshot={OUT / (name + '.png')}",
                    (OUT / f"{name}.html").as_uri()], check=True, capture_output=True)
    print("wrote", OUT / f"{name}.png")


if __name__ == "__main__":
    import sys
    which = sys.argv[1:] or ["workflow", "architecture", "graphs", "context"]
    for n in which:
        render(n, globals()[n]())
