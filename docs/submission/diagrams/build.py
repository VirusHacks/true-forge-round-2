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
        '<div class="abs kick">Architecture 1 of 2 &middot; the review, end to end</div>',
        '<h1 style="font-size:45px">From a case folder to an approved, traceable answer</h1>',
        '<div class="abs sub">The model reads the evidence. Code computes every rupee. A person approves every action.</div>',
        keys(KEYS),
        f'<div class="abs card" style="left:1330px;top:150px;width:530px;height:72px;padding:12px 16px 12px 96px;'
        f'border-left:5px solid {VIOLET}"><div style="font-weight:800;font-size:16px">Any model, through TrueForge</div>'
        '<div style="font-size:13.5px;color:#5A5876;margin-top:3px;white-space:nowrap">TrueFoundry AI Gateway &middot; DeepSeek V4.1 Flash &middot; '
        '10 models compared</div></div>',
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
        '<div class="abs" style="left:60px;top:890px;right:60px;display:grid;grid-template-columns:repeat(3,1fr);gap:18px">'
        + "".join(f'<div class="card" style="padding:17px 22px;border-left:5px solid {col}"><div style="font-size:29px;font-weight:800;'
                  f'letter-spacing:-.02em;color:{dark(col, .2)}">{big}</div><p style="margin-top:3px">{small}</p></div>'
                  for col, big, small in (
                      (GREEN, "600 of 600", "invoices right on the hard case, in 105 s for $0.075"),
                      (VIOLET, "0 silent errors", "on the default model: 51 of 51 runs exact, every figure cited"),
                      (BLUE, "6 of 50", "suppliers needed the model on the base case; the rest settle by rule")))
        + "</div>",
        '<div class="abs foot"><span>Numbers give the order of one review &middot; solid arrows: the review &middot; '
        'dotted: the case files</span><span>Figures from live runs (docs/RUNS.md)</span></div>',
    ]
    return page("MSME review: architecture 1 of 2", "".join(body), "".join(svg), "".join(over))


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


def graph() -> str:
    svg, body, over = [], [], []
    for args in ((60, 236, 590, 618, BLUE, 1, "Evidence graph", "what each agent reads &middot; built with no model"),
                 (670, 236, 590, 618, VIOLET, 2, "Agents and the workflow graph", "what each agent may do next"),
                 (1280, 236, 580, 618, GREEN, 3, "Lineage graph", "how every figure was made")):
        r, h = panel(*args)
        svg.append(r)
        body.append(h)
    # --- 1. evidence graph around supplier H2V09 (hard-2), drawn from the real links ---
    C = (355, 452)
    nodes = [((88, 320), AMBER, "Udyam certificate", "UDYAM_H2V09.pdf", "GSTIN, Udyam no.", False),
             ((440, 320), AMBER, "Purchase order", "PO_PO-SE-709.pdf", "PO-SE-709", False),
             ((88, 548), AMBER, "Objection email", "names only the PO", "PO-SE-709", True),
             ((440, 548), AMBER, "Removal email", "M10, from the supplier", "PO-SE-709", False)]
    for (x, y), col, t, sub, via, strong in nodes:
        ex, ey = x + 92, y + 26
        svg.append(f'<line x1="{C[0]}" y1="{C[1]}" x2="{ex}" y2="{ey}" stroke="{light(BLUE, .35)}" stroke-width="3.5" '
                   f'stroke-linecap="round"/>')
        mx, my = (C[0] + ex) / 2, (C[1] + ey) / 2
        body.append(pill(mx, my, BLUE, f'<span class="mono">{via}</span>'))
        body.append(chip(x, y, 184, col, t, sub, strong))
    svg.append(f'<line x1="{C[0]}" y1="{C[1]}" x2="{C[0]}" y2="622" stroke="{light(BLUE, .35)}" stroke-width="3.5"/>')
    body.append(pill(C[0], 590, BLUE, '<span class="mono">vendor id</span>'))
    body.append(chip(C[0] - 105, 612, 210, AMBER, "Ledger rows", "invoice CSW/2027/044, payments"))
    svg.append(f'<circle cx="{C[0]}" cy="{C[1]}" r="47" fill="{VIOLET}" filter="url(#sh)"/>'
               f'<circle cx="{C[0]}" cy="{C[1]}" r="47" fill="none" stroke="{light(VIOLET, .6)}" stroke-width="6" opacity=".6"/>')
    body.append(f'<div class="abs" style="left:{C[0] - 60}px;top:{C[1] - 20}px;width:120px;text-align:center;color:#fff">'
                '<div style="font-weight:800;font-size:17px">H2V09</div><div style="font-size:11px;opacity:.85">supplier</div></div>')
    body.append(f'<div class="abs" style="left:84px;top:688px;width:546px;font-size:14px;line-height:1.45;color:#3E3C5C">'
                f'<b style="color:{dark(AMBER, .35)}">Why it matters:</b> the objection email never names the supplier or the '
                'invoice. The graph links it through the PO number, so it reaches the right subagent.</div>')
    body.append(f'<div class="abs card" style="left:84px;top:748px;width:546px;padding:11px 14px;border-left:5px solid {BLUE}">'
                '<div style="font-weight:800;font-size:15px">Context pack for H2V09 &middot; under 12K characters</div>'
                '<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px">'
                + "".join(f'<span style="font-size:12.5px;font-weight:600;background:{light(BLUE, .9)};color:{dark(BLUE, .3)};'
                          f'border-radius:7px;padding:3px 8px">{t}</span>'
                          for t in ("supplier rows", "excerpts with page", "emails, ranked", "gaps", "draft facts",
                                    "flags", "evidence rules", "receipt"))
                + "</div></div>")
    # --- 2. agents (TrueForge) and the workflow graph (our MCP server) ---
    svg.append(arrow([(630, 800), (652, 800), (652, 635), (698, 635)], BLUE, dotted=True, w=3.5))
    over.append(icon("agent", 965, 384, 22))
    body.append(pill(965, 398, VIOLET, "msme-review &middot; orchestrates only"))
    subs = [(820, "H2V01"), (965, "H2V04"), (1110, "H2V09")]
    for x, label in subs:
        svg.append(arrow([(965, 412), (965, 426), (x, 426), (x, 446)], VIOLET, w=3))
        over.append(icon("cube", x, 500, 19))
        body.append(pill(x, 516, VIOLET, label))
    body.append(f'<div class="abs" style="left:1160px;top:470px;font-size:12.5px;color:{MUTED};font-weight:600">+5 more</div>')
    body.append(f'<div class="abs" style="left:700px;top:540px;width:530px;font-size:13.5px;color:{MUTED};text-align:center">'
                'One TrueForge subagent per flagged supplier, in parallel; each sees only its pack</div>')
    steps = [("start_case", "build the graph, triage"), ("get_context_pack", "one supplier's pack"),
             ("record_facts", "facts with quotes"), ("compute_review", "rules engine"), ("verify_findings", "findings hash"),
             ("release_payment_batch", "approval"), ("file_return", "approval")]
    y0 = 584
    svg.append(f'<line x1="712" y1="{y0 + 14}" x2="712" y2="{y0 + 14 + 6 * 37}" stroke="{light(VIOLET, .55)}" stroke-width="3"/>')
    for i, (tool, note) in enumerate(steps):
        y = y0 + i * 37
        gated = note == "approval"
        col = PINK if gated else BLUE
        svg.append(f'<circle cx="712" cy="{y + 14}" r="9" fill="#fff" stroke="{col}" stroke-width="3.5"/>')
        lock = (f'<span style="margin-left:8px;color:{PINK};font-weight:800">&#128274; person</span>' if gated else
                f'<span style="margin-left:8px;color:{MUTED}">{note}</span>')
        body.append(f'<div class="abs" style="left:732px;top:{y + 3}px;font-size:14px;white-space:nowrap">'
                    f'<span class="mono" style="font-weight:600;color:{INK}">{tool}</span>{lock}</div>')
    body.append(f'<div class="abs card" style="left:1010px;top:{y0 - 2}px;width:228px;padding:11px 13px;border-left:5px solid {BLUE}">'
                '<div style="font-weight:800;font-size:14.5px">record_facts refuses</div>'
                '<div style="font-size:12.8px;line-height:1.5;color:#3E3C5C;margin-top:5px">'
                "a quote not on its page<br>another supplier's document<br>an objection not from the buyer<br>"
                "a purchase order left out<br>injected text not quarantined</div></div>")
    body.append(f'<div class="abs" style="left:1010px;top:{y0 + 168}px;width:228px;font-size:12.8px;line-height:1.45;color:{MUTED}">'
                'Steps run in order; any new fact changes the findings hash, so approval is asked again.</div>')
    # --- 3. lineage of invoice GSC-02 (hard-2), from trace_figure ---
    ev = [("Invoice &#8377;1,50,000", "ledger row H2E16"), ("Received 15 Feb 2027", "grn row H2G10"),
          ("PO-SE-708: 60 days, signed", "PO page 1"), ("Paid &#8377;50,000 on 28 Mar,<br>&#8377;1,00,000 on 12 Apr", "ledger rows")]
    body.append(f'<div class="abs" style="left:1304px;top:312px;font-size:13px;font-weight:700;color:{dark(AMBER, .3)}">Evidence &middot; invoice GSC-02</div>')
    for i, (t, sub) in enumerate(ev):
        body.append(chip(1304 + (i % 2) * 272, 336 + (i // 2) * 74, 258, AMBER, t, sub))
    svg.append(arrow([(1570, 486), (1570, 512)], "#9C97C2", w=3.5))
    body.append(f'<div class="abs" style="left:1304px;top:512px;font-size:13px;font-weight:700;color:{dark(BLUE, .3)}">Rules, in code</div>')
    rules = [("MSMED s.2", "Small, not a trader: in scope"), ("MSMED s.15", "credit capped at 45 days: due 1 Apr 2027"),
             ("s.37(2)(g)", "the part paid after the due date and the year end is disallowed")]
    for i, (law, t) in enumerate(rules):
        body.append(f'<div class="abs" style="left:1304px;top:{536 + i * 46}px;width:530px;background:#fff;border:1px solid {LINE};'
                    f'border-radius:11px;padding:9px 12px;font-size:13.5px;box-shadow:0 3px 10px rgba(70,56,190,.06)">'
                    f'<b style="color:{dark(BLUE, .2)}">{law}</b>&nbsp; {t}</div>')
    svg.append(arrow([(1570, 676), (1570, 702)], "#9C97C2", w=3.5))
    body.append(f'<div class="abs card" style="left:1304px;top:706px;width:530px;padding:14px 18px;border-left:6px solid {GREEN}">'
                f'<div style="font-size:27px;font-weight:800;letter-spacing:-.02em;color:{dark(GREEN, .2)}">&#8377;1,00,000 disallowed</div>'
                '<div style="font-size:13.5px;color:#5A5876;margin-top:3px">&#8377;50,000 allowed &middot; s.16 interest &#8377;565 '
                '&middot; every node cites its file, page or row</div></div>')
    body.append(f'<div class="abs" style="left:1304px;top:810px;width:530px;font-size:13px;color:{MUTED}">'
                'Opens from any figure in the answer sheet (<span class="mono">trace_figure</span>).</div>')
    # --- why: the ladder on the hard case, same model ---
    rows = [("One prompt, everything pasted in", 0, "no answer"), ("TrueForge alone, plain file reader", 0,
            "no answer after 3.1M tokens"), ("TrueForge + our three graphs", 600, "600 of 600 in 105 s, $0.075")]
    ladder = "".join(
        f'<div style="display:grid;grid-template-columns:290px 1fr 220px;align-items:center;gap:14px;margin-top:7px">'
        f'<span style="font-size:14px;font-weight:600">{t}</span><span style="height:12px;border-radius:6px;background:#EEEDF6;'
        f'position:relative"><span style="position:absolute;left:0;top:0;bottom:0;width:{v / 6:.0f}%;border-radius:6px;'
        f'background:{GREEN}"></span></span><span style="font-size:13.5px;color:{dark(GREEN, .25) if v else MUTED};'
        f'font-weight:700">{note}</span></div>' for t, v, note in rows)
    body.append(f'<div class="abs card" style="left:60px;top:882px;width:1200px;height:142px;padding:14px 22px">'
                f'<div style="font-weight:800;font-size:16px">Hard case, 600 invoices, same model (DeepSeek V4.1 Flash)</div>{ladder}</div>')
    body.append(f'<div class="abs card" style="left:1280px;top:882px;width:580px;height:142px;padding:16px 20px;border-left:5px solid {VIOLET}">'
                '<div style="font-weight:800;font-size:16px">Kept simple</div><p style="margin-top:6px">SQLite links, plain text search '
                '(BM25) and one MCP server. No vector database. The model reads; code calculates; a person approves.</p></div>')
    head = ['<div class="abs kick">Architecture 2 of 2 &middot; graph engineering and the agents</div>',
            '<h1 style="font-size:45px">Three graphs keep cheap models honest</h1>',
            '<div class="abs sub">TrueForge runs the agents. Our MCP server owns the graphs that decide what they read, '
            'what they may do, and how each figure is proved.</div>', keys(KEYS)]
    return page("MSME review: architecture 2 of 2", "".join(head + body), "".join(svg), "".join(over))


def render(name: str, html: str) -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.html").write_text(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    "--window-size=1920,1080", "--virtual-time-budget=8000", f"--screenshot={OUT / (name + '.png')}",
                    (OUT / f"{name}.html").as_uri()], check=True, capture_output=True)
    print("wrote", OUT / f"{name}.png")


if __name__ == "__main__":
    import sys
    which = sys.argv[1:] or ["workflow", "graph"]
    for n in which:
        render(n, globals()[n]())
