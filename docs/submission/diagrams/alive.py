"""The workflow graph in isometric 3D, animated: how the graph steers TrueForge.

  uv run python docs/submission/diagrams/alive.py           # out/alive.html (open full screen) + out/alive.png
  uv run python docs/submission/diagrams/alive.py --video   # also out/alive.mp4 (16 s loop, 1080p)

Two layers: TrueForge (agents decide when to act) floats above our MCP server's workflow graph (what is allowed
next). A token walks the seven stages; the beam of the agent making the call lights up; one record_facts call is
refused and resent; the approval gate waits for a person; the step list on the right follows along.
"""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import AMBER, BLUE, CHROME, CSS, GREEN, INK, LINE, MUTED, OUT, PINK, VIOLET, Iso, badge, dark, light  # noqa: E402

S = 32
PX = [175 + i * 162 for i in range(7)]       # screen x of the seven stage pads, left to right
TRACK_Y = 611                                 # screen y of the track's centre line
STEPS = [
    ("start_case", "Read the case, build the evidence graph, settle most suppliers by rule", "started", BLUE),
    ("get_context_pack", "Each subagent gets one supplier's evidence pack, under 12K characters", "", BLUE),
    ("record_facts", "Facts must quote their page. A wrong quote is refused; the subagent fixes it", "", BLUE),
    ("compute_review", "The rules engine computes every date and rupee, in code", "computed", AMBER),
    ("verify_findings", "Every citation re-checked; a findings hash seals the result", "verified", GREEN),
    ("release_payment_batch", "A person approves the payment in TrueForge", "released", PINK),
    ("file_return", "A person approves Form MSME-1, same findings hash", "", PINK),
]


def Q(X: float, Y: float, z: float = 0.0) -> tuple[float, float]:
    """Isometric (x, y) whose point at height z lands on screen (X, Y), for an Iso with origin (0, 0)."""
    d, m = X / (0.866 * S), (Y + z * S) / (0.5 * S)
    return (m + d) / 2, (m - d) / 2


def P(x: float, y: float, z: float) -> tuple[float, float]:
    return ((x - y) * 0.866 * S, (x + y) * 0.5 * S - z * S)


def cube(g: Iso, X: float, Y: float, size: float, h: float, col: str, z: float = 0.0) -> None:
    """A box of the given size whose base centre sits on screen (X, Y)."""
    x, y = Q(X, Y, z)
    g.box(x - size / 2, y - size / 2, z, size, size, h, col)


def scene() -> tuple[str, str]:
    svg, html = [], []
    # the two decks: TrueForge above, our MCP server's board below (flat slabs, seen from the front)
    svg.append('<rect x="60" y="292" width="1160" height="104" rx="16" fill="#F4F1FF" stroke="#E3DDFB" stroke-width="1.5"/>'
               '<path d="M76,396 h1128 a16,16 0 0 0 16,-10 v12 a16,16 0 0 1 -16,12 h-1128 a16,16 0 0 1 -16,-12 v-12 a16,16 0 0 0 16,10z" fill="#DCD5FA"/>')
    svg.append('<rect x="60" y="552" width="1160" height="290" rx="18" fill="#F1F6FF" stroke="#DCE7FB" stroke-width="1.5"/>'
               '<path d="M78,842 h1124 a18,18 0 0 0 18,-12 v12 a18,18 0 0 1 -18,14 h-1124 a18,18 0 0 1 -18,-14 v-12 a18,18 0 0 0 18,12z" fill="#CFDDF7"/>')
    svg.append(f'<rect x="120" y="{TRACK_Y - 16}" width="1080" height="32" rx="16" fill="#E2EBFC"/>'
               f'<line x1="140" y1="{TRACK_Y}" x2="1180" y2="{TRACK_Y}" stroke="#A9BDE8" stroke-width="3" stroke-dasharray="2 12" '
               'stroke-linecap="round"/>')
    # beams from each TrueForge agent down to the stages it calls
    agents = {"main": 300, "subs": 620, "gate": 1060}
    calls = {0: "main", 3: "main", 4: "main", 1: "subs", 2: "subs", 5: "gate", 6: "gate"}
    for i, who in calls.items():
        col = PINK if who == "gate" else VIOLET
        svg.append(f'<line id="beam{i}" x1="{agents[who]}" y1="378" x2="{PX[i]}" y2="{TRACK_Y - 62}" stroke="{col}" '
                   'stroke-width="3" stroke-dasharray="4 8" stroke-linecap="round" opacity=".28"/>')
    # TrueForge agents
    ag = Iso(0, 0, S)
    cube(ag, agents["main"], 362, 1.5, 1.35, VIOLET)
    cube(ag, agents["main"], 362 - 1.35 * S, 0.75, 0.45, light(VIOLET, .25), z=0)
    for X in (agents["subs"] - 62, agents["subs"], agents["subs"] + 62):
        cube(ag, X, 362, 0.95, 1.0, VIOLET)
    cube(ag, agents["gate"], 362, 1.5, 1.35, PINK)
    for k, c in enumerate((VIOLET, PINK, GREEN)):
        x, y = Q(1150 + k * 24, 352 + k * 8)
        ag.cylinder(x, y, 0, 0.36, 1.0 + k * 0.12, c)
    svg.append(ag.svg())
    svg.append(f'<g id="lock">{badge(agents["gate"] + 46, 302, PINK, "lock")}</g>')
    # evidence graph (under the first stages) and lineage graph (under the last)
    e = Iso(0, 0, S)
    ev = [(250, 742, VIOLET, 15), (190, 722, AMBER, 10), (312, 720, AMBER, 10), (200, 770, BLUE, 10), (305, 772, AMBER, 10)]
    for X, Y, _, _ in ev[1:]:
        e.link((*Q(250, 742, 0.5), 0.5), (*Q(X, Y, 0.5), 0.5), "#9DB4E6", 3)
    for X, Y, c, r in sorted(ev, key=lambda n: n[1]):
        e.sphere(*Q(X, Y, 0.5), 0.5, r, c)
    svg.append(f'<g id="evidence">{e.svg()}</g>')
    li = Iso(0, 0, S)
    chain = [(930, 742, AMBER), (995, 742, VIOLET), (1060, 742, BLUE), (1125, 742, GREEN)]
    for (X0, Y0, _), (X1, Y1, _) in zip(chain, chain[1:], strict=False):
        li.link((*Q(X0, Y0, 0.5), 0.5), (*Q(X1, Y1, 0.5), 0.5), "#9DB4E6", 3.5)
    for X, Y, c in chain:
        li.sphere(*Q(X, Y, 0.5), 0.5, 12, c)
    svg.append(f'<g id="lineage">{li.svg()}</g>')
    for (x0, y0, x1, y1) in ((250, 726, PX[0], TRACK_Y + 40), (290, 726, PX[1], TRACK_Y + 40),
                             (PX[3], TRACK_Y + 40, 940, 726), (PX[4], TRACK_Y + 40, 1000, 726)):
        svg.append(f'<line x1="{x0}" y1="{y0}" x2="{x1}" y2="{y1}" stroke="#8FA8E0" stroke-width="2.5" stroke-dasharray="3 7" '
                   'stroke-linecap="round"/>')
    # the seven stage pads and their objects
    for i, X in enumerate(PX):
        col = STEPS[i][3]
        g = Iso(0, 0, S)
        x, y = Q(X, TRACK_Y)
        g.box(x - 1.1, y - 1.1, 0, 2.2, 2.2, 0.26, light(col, .35), top="#FFFFFF", edge=light(col, .45))
        svg.append(g.svg())
        cx, cy = P(x, y, 0.26)
        svg.append(f'<ellipse id="glow{i}" cx="{cx:.1f}" cy="{cy:.1f}" rx="{1.8 * S * 0.866:.1f}" ry="{1.8 * S * 0.5:.1f}" '
                   f'fill="{light(col, .5)}" opacity="0"/>')
        o = Iso(0, 0, S)
        if i == 0:
            pts = [((-0.55, -0.35), AMBER), ((0.5, -0.4), AMBER), ((-0.1, 0.55), BLUE), ((0, 0), VIOLET)]
            for (dx, dy), _ in pts[:3]:
                o.link((x, y, 0.85), (x + dx, y + dy, 0.7), "#9DB4E6", 2.5)
            for (dx, dy), c in sorted(pts, key=lambda n: n[0][0] + n[0][1]):
                o.sphere(x + dx, y + dy, 0.85 if c == VIOLET else 0.7, 12 if c == VIOLET else 8, c)
        elif i in (1, 6):
            o.sheets(x - 0.8, y - 0.58, 0.26, 4, BLUE if i == 1 else GREEN, w=1.6, d=1.15)
        else:
            o.box(x - 0.55, y - 0.55, 0.26, 1.1, 1.1, 1.0, col)
        svg.append(o.svg())
        glyph = {2: "check", 3: "rupee", 4: "hash", 5: "lock", 6: "lock"}.get(i)
        if glyph:
            svg.append(badge(X + 42, TRACK_Y - 66, dark(col, .2) if i == 3 else (GREEN if i == 2 else col), glyph))
        html.append(f'<div class="abs" style="left:{X}px;top:{TRACK_Y + (46 if i % 2 == 0 else 80)}px;transform:translateX(-50%);display:flex;gap:6px;'
                    f'align-items:center"><span style="width:22px;height:22px;border-radius:50%;background:{INK};color:#fff;'
                    f'font-size:12px;font-weight:800;display:grid;place-items:center">{i + 1}</span>'
                    f'<span class="mono" id="tool{i}" style="background:#fff;border:1.5px solid {light(col, .45)};border-radius:7px;'
                    f'padding:2px 7px;font-size:11.5px;font-weight:600;color:{dark(col, .3)};white-space:nowrap;transition:all .3s">'
                    f'{STEPS[i][0]}</span></div>')
    # refusal loop above (record_facts back through the subagent) and the hash reset below
    svg.append(f'<path id="refuse" d="M{PX[2] - 10},{TRACK_Y - 70} Q{(PX[1] + PX[2]) / 2},{TRACK_Y - 150} {PX[1] + 14},{TRACK_Y - 66}" '
               'fill="none" stroke="#C2405F" stroke-width="3" stroke-dasharray="7 6" opacity=".25" marker-end="url(#arC2405F)"/>')
    html.append(f'<div class="abs" id="refusebubble" style="left:{(PX[1] + PX[2]) / 2}px;top:{TRACK_Y - 112}px;'
                'transform:translate(-50%,-100%);background:#fff;border:2px solid #C2405F;border-radius:12px;padding:6px 11px;'
                'font-size:12.5px;color:#7A1F36;font-weight:600;white-space:nowrap;opacity:0;box-shadow:0 6px 18px rgba(194,64,95,.2)">'
                'Refused: quote not on its page &rarr; fix and resend</div>')
    svg.append(f'<path d="M{PX[4] - 20},{TRACK_Y + 72} Q{(PX[2] + PX[4]) / 2},{TRACK_Y + 170} {PX[2] + 20},{TRACK_Y + 74}" fill="none" '
               'stroke="#9C97C2" stroke-width="2.5" stroke-dasharray="6 6" opacity=".7" marker-end="url(#ar9C97C2)"/>')
    html.append(f'<div class="abs" style="left:{(PX[2] + PX[4]) / 2}px;top:{TRACK_Y + 132}px;transform:translate(-50%,-50%);'
                f'font-size:11.5px;color:#6E6A93;font-weight:600;background:#fff;border:1px solid {LINE};border-radius:999px;'
                'padding:2px 9px;white-space:nowrap">a new fact clears the hash; verify again</div>')
    # labels
    html += [
        f'<div class="abs" style="left:82px;top:306px;width:150px;line-height:1.3"><div style="font-weight:800;font-size:16px;'
        f'color:{VIOLET}">TrueForge</div><div style="font-size:12.5px;color:{MUTED}">agents decide <i>when</i> to act</div></div>',
        f'<div class="abs" style="left:82px;top:790px;width:330px;line-height:1.3"><div style="font-weight:800;font-size:16px;'
        f'color:{BLUE}">Our MCP server &middot; workflow graph</div><div style="font-size:12.5px;color:{MUTED}">decides '
        '<i>what</i> is allowed next; out-of-order calls are refused</div></div>',
    ]
    for X, text, col in ((agents["main"], "Main agent", VIOLET), (agents["subs"], "Subagents, one per flagged supplier", VIOLET),
                         (agents["gate"], "Approval gate", PINK), (1178, "Any model", "#7C77A8")):
        html.append(f'<div class="abs" style="left:{X}px;top:414px;transform:translateX(-50%);font-size:12.5px;font-weight:700;'
                    f'color:{dark(col, .2)};background:#fff;border:1px solid {LINE};border-radius:999px;padding:2px 10px;'
                    f'white-space:nowrap">{text}</div>')
    for X, Y, text, col, nid in ((346, 756, "Evidence graph", BLUE, "evl"),
                                 (1028, 768, "Lineage graph &middot; <span class='mono'>trace_figure</span>", GREEN, "lil")):
        tf = "translateY(-50%)" if nid == "evl" else "translateX(-50%)"
        html.append(f'<div class="abs" id="{nid}" style="left:{X}px;top:{Y}px;transform:{tf};background:#fff;'
                    f'border:1.5px solid {light(col, .45)};color:{dark(col, .25)};border-radius:999px;padding:3px 11px;'
                    f'font-size:12.5px;font-weight:700;white-space:nowrap">{text}</div>')
    return "".join(svg), "".join(html)


def page() -> str:
    svg, html = scene()
    pads = [(X, TRACK_Y - 96) for X in PX]
    rows = "".join(
        f'<div class="row" id="row{i}"><span class="n" style="background:{c}">{i + 1}</span><div><div class="mono t">{t}'
        f'{" &#128274;" if i >= 5 else ""}</div><div class="d">{d}</div></div>'
        + (f'<span class="st" style="color:{dark(c, .25)};border-color:{light(c, .5)}">{s}</span>' if s else "") + "</div>"
        for i, (t, d, s, c) in enumerate(STEPS))
    rows += (f'<div class="row" id="row7"><span class="n" style="background:{GREEN}">&#10003;</span><div><div class="t">Every figure '
             'traceable</div><div class="d">The lineage graph opens the page or row behind any rupee</div></div></div>')
    extra_css = f"""
.panel{{left:1300px;top:206px;width:560px}}
.panel h3{{font-size:17px;font-weight:800;margin-bottom:10px}}
.row{{display:grid;grid-template-columns:30px 1fr auto;gap:12px;align-items:center;background:#fff;border:1px solid {LINE};
  border-left:5px solid #DAD6EE;border-radius:12px;padding:9px 12px;margin-bottom:8px;transition:all .35s}}
.row .n{{width:26px;height:26px;font-size:13px}} .row .t{{font-weight:700;font-size:14px}}
.row .d{{font-size:12.8px;color:{MUTED};margin-top:2px;line-height:1.35}}
.row .st{{font-size:11.5px;font-weight:700;border:1.5px solid;border-radius:999px;padding:2px 8px}}
.row.on{{border-left-color:{VIOLET};background:#F6F3FF;box-shadow:0 8px 22px rgba(108,92,231,.18);transform:translateX(-6px)}}
.row.done{{opacity:.62}}
.why{{left:60px;top:884px;width:1160px;background:#fff;border:1px solid {LINE};border-left:5px solid {VIOLET};border-radius:14px;
  padding:13px 16px;font-size:13.5px;line-height:1.5;color:#3E3C5C;box-shadow:0 6px 20px rgba(70,56,190,.07)}}
#state{{left:560px;top:790px;background:#fff;border:1px solid {LINE};border-radius:12px;padding:8px 14px;font-size:13.5px;
  box-shadow:0 4px 14px rgba(70,56,190,.07)}}
"""
    js = f"""
const T=16, PADS={json.dumps([[round(a, 1), round(b, 1)] for a, b in pads])};
const STATES=['started','started','started','computed','verified','released','released','released'];
const q=new URLSearchParams(location.search), still=q.has('t');
function ease(u){{return u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2}}
function frame(t){{
  t=((t%T)+T)%T; const w=Math.floor(t/2), u=t-2*w;
  let i=Math.min(w,6), x=PADS[i][0], y=PADS[i][1];
  if(w>=1&&w<=6&&u<0.6){{const k=ease(u/0.6),a=PADS[w-1],b=PADS[w];x=a[0]+(b[0]-a[0])*k;y=a[1]+(b[1]-a[1])*k-Math.sin(k*Math.PI)*26;}}
  const refused = w==2 && u>0.6 && u<1.35;
  if(refused){{const k=(u-0.6)/0.75; y-=Math.sin(k*Math.PI)*14; }}
  const tok=document.getElementById('token'); tok.setAttribute('transform',`translate(${{x}},${{y}})`);
  tok.querySelector('circle.core').setAttribute('fill', refused?'#C2405F':'#fff');
  for(let k=0;k<7;k++){{
    const on = (k==i && w<7) || (w==7 && k==6);
    document.getElementById('glow'+k).setAttribute('opacity', on? (0.55+0.35*Math.sin(t*6)) : (k<i?0.18:0));
    const b=document.getElementById('beam'+k); if(b){{b.setAttribute('opacity', on&&w<7?1:.28); b.setAttribute('stroke-width', on&&w<7?4.5:3);
      b.setAttribute('stroke-dashoffset', -t*40);}}
    const tl=document.getElementById('tool'+k); tl.style.transform = 'scale('+(on&&w<7?1.12:1)+')'; tl.style.display='inline-block';
  }}
  for(let k=0;k<8;k++){{const r=document.getElementById('row'+k); r.classList.toggle('on', k==w); r.classList.toggle('done', k<w);}}
  document.getElementById('refuse').setAttribute('opacity', refused?1:.25);
  document.getElementById('refusebubble').style.opacity = refused?1:0;
  const lock=document.getElementById('lock'); const lw=(w==5||w==6);
  lock.setAttribute('transform', lw? `translate(${{LOCK[0]}},${{LOCK[1]}}) scale(${{1+0.12*Math.sin(t*8)}}) translate(${{-LOCK[0]}},${{-LOCK[1]}})`:'');
  document.getElementById('evidence').setAttribute('opacity', (w<=1)?1:.75);
  document.getElementById('lineage').setAttribute('opacity', (w==7||w==3||w==4)?1:.7);
  document.getElementById('statev').textContent = STATES[w];
}}
const LOCK=[1106,302];
if(still){{frame(parseFloat(q.get('t')));}}
else{{const t0=performance.now(); (function loop(now){{frame((now-t0)/1000); requestAnimationFrame(loop);}})(t0);}}
"""
    return (
        '<!doctype html><html><head><meta charset="utf-8"><title>How the graph steers TrueForge</title>'
        '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&'
        'family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet">'
        f'<style>{CSS}{extra_css}</style></head><body><div id="root">'
        '<svg class="layer" viewBox="0 0 1920 1080" width="1920" height="1080"><defs>'
        '<filter id="sh" x="-20%" y="-20%" width="140%" height="160%"><feDropShadow dx="0" dy="3" stdDeviation="4" '
        'flood-color="#4b3fc4" flood-opacity=".14"/></filter>'
        '<filter id="glowf" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="6"/></filter>'
        + "".join(f'<marker id="ar{c[1:]}" viewBox="0 0 10 10" refX="7.5" refY="5" markerWidth="7" markerHeight="7" '
                  f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
                  for c in ("#C2405F", "#9C97C2"))
        + f'</defs>{svg}'
        f'<g id="token"><circle r="22" fill="{VIOLET}" opacity=".45" filter="url(#glowf)"/>'
        f'<circle class="core" r="11" fill="#fff" stroke="{VIOLET}" stroke-width="4"/></g></svg>'
        f'{html}'
        '<div class="abs kick">The workflow graph, live</div>'
        '<h1 style="font-size:44px">How the graph steers TrueForge</h1>'
        '<div class="abs sub">TrueForge decides <i>when</i> an agent acts. Our workflow graph decides <i>what</i> is allowed '
        'next, so even a cheap model cannot skip a step.</div>'
        f'<div class="abs" id="state">State: <b id="statev" class="mono" style="color:{VIOLET}">started</b></div>'
        f'<div class="abs panel"><h3>Follow one review</h3>{rows}</div>'
        '<div class="abs why"><b>Why the graph matters:</b> TrueForge alone, with a plain file reader, read 3.1M tokens on the '
        '600-invoice case and gave no answer. On our graph the same model is exact in 105 s for $0.075: each agent gets only its '
        'supplier, every fact is checked on arrival, and nothing happens out of order.</div>'
        f'<div class="abs" style="left:1300px;top:900px;width:560px;font-size:12.5px;line-height:1.6;color:{MUTED}">'
        f'<span style="color:{VIOLET};font-weight:800">- - -</span> beam: an agent calls a stage &nbsp;'
        '<span style="color:#C2405F;font-weight:800">- - -</span> refused, resend &nbsp;'
        '<span style="color:#9C97C2;font-weight:800">- - -</span> new fact, verify again &nbsp; &#128274; a person approves</div>'
        f'</div><script>{js}</script></body></html>')


def shot(t: float | None, out: Path, scale: int = 2) -> None:
    url = (OUT / "alive.html").as_uri() + (f"?t={t:.3f}" if t is not None else "")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--force-device-scale-factor={scale}",
                    "--window-size=1920,1080", "--virtual-time-budget=4000", f"--screenshot={out}", url],
                   check=True, capture_output=True)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    (OUT / "alive.html").write_text(page())
    shot(4.95, OUT / "alive.png")
    print("wrote", OUT / "alive.html", "and", OUT / "alive.png")
    if "--video" in sys.argv:
        frames = OUT / "alive_frames"
        frames.mkdir(exist_ok=True)
        fps, T = 25, 16
        jobs = [(n / fps, frames / f"f{n:04d}.png") for n in range(fps * T)]
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(lambda j: shot(j[0], j[1], 1), jobs))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames / "f%04d.png"),
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(OUT / "alive.mp4")], check=True)
        for f in frames.glob("*.png"):
            f.unlink()
        frames.rmdir()
        print("wrote", OUT / "alive.mp4")


if __name__ == "__main__":
    main()
