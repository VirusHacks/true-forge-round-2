// The marigold thread that runs through the story. Drawn as a real twisted cord: a dark edge, then short diagonal strands.
export type Pt = readonly [number, number];

/** A smooth path through the points, as evenly spaced samples [x0, y0, x1, y1, …]. */
export function spline(pts: readonly Pt[], step = 3): Float32Array {
  const out: number[] = [pts[0][0], pts[0][1]]; let [lx, ly] = pts[0], carry = 0;
  for (let i = 0; i < pts.length - 1; i++) {
    const a = pts[i - 1] ?? pts[i], b = pts[i], c = pts[i + 1], d = pts[i + 2] ?? c, n = Math.max(8, Math.ceil(Math.hypot(c[0] - b[0], c[1] - b[1]) / 4));
    for (let j = 1; j <= n; j++) {
      const t = j / n, u = t * t, w = u * t;
      const x = 0.5 * (2 * b[0] + (c[0] - a[0]) * t + (2 * a[0] - 5 * b[0] + 4 * c[0] - d[0]) * u + (3 * b[0] - a[0] - 3 * c[0] + d[0]) * w);
      const y = 0.5 * (2 * b[1] + (c[1] - a[1]) * t + (2 * a[1] - 5 * b[1] + 4 * c[1] - d[1]) * u + (3 * b[1] - a[1] - 3 * c[1] + d[1]) * w);
      let seg = Math.hypot(x - lx, y - ly);
      while (carry + seg >= step) { const k = (step - carry) / seg; lx += (x - lx) * k; ly += (y - ly) * k; out.push(lx, ly); seg = Math.hypot(x - lx, y - ly); carry = 0; }
      carry += seg; lx = x; ly = y;
    }
  }
  return Float32Array.from(out);
}

const TONE = { gold: ["#7d4703", "#e8930f", "#ffcf70"], pale: ["#8f9aa8", "#dfe5ea", "#ffffff"], faint: ["#3a4863", "#586784", "#7f8ca5"] } as const;
export type Tone = keyof typeof TONE;

/** Draw the part of a path between `from` and `to` (0 to 1) as cord of radius `r`. */
export function cord(x: CanvasRenderingContext2D, path: Float32Array, { r = 3, from = 0, to = 1, tone = "gold" as Tone, shadow = 0.3, alpha = 1 } = {}) {
  const n = path.length / 2, a = Math.max(0, Math.floor(from * (n - 1))), b = Math.min(n - 1, Math.ceil(to * (n - 1)));
  if (b - a < 1 || alpha <= 0) return;
  const [edge, body, light] = TONE[tone], line = (dx = 0, dy = 0) => { x.beginPath(); x.moveTo(path[a * 2] + dx, path[a * 2 + 1] + dy); for (let i = a + 1; i <= b; i++) x.lineTo(path[i * 2] + dx, path[i * 2 + 1] + dy); };
  x.save(); x.globalAlpha = alpha; x.lineCap = "round"; x.lineJoin = "round";
  if (shadow) { x.strokeStyle = `rgb(30 8 8 / ${shadow * 0.45})`; line(r * 0.5, r * 1.1); x.lineWidth = r * 3.4; x.stroke(); x.strokeStyle = `rgb(30 8 8 / ${shadow})`; line(r * 0.3, r * 0.7); x.lineWidth = r * 2.3; x.stroke(); }
  x.strokeStyle = edge; x.lineWidth = r * 2; line(); x.stroke();
  if (r < 1.1) { x.strokeStyle = body; x.lineWidth = r * 1.5; x.stroke(); x.restore(); return; }
  const every = Math.max(1, Math.round((r * 1.15) / Math.max(1, Math.hypot(path[a * 2 + 2] - path[a * 2], path[a * 2 + 3] - path[a * 2 + 1]) || 3)));
  const strands = (k: number, shift: number) => {
    x.beginPath();
    for (let i = Math.ceil(a / every) * every; i < b; i += every) {
      const px = path[i * 2], py = path[i * 2 + 1], tx = path[i * 2 + 2] - px, ty = path[i * 2 + 3] - py, l = Math.hypot(tx, ty) || 1, ux = tx / l, uy = ty / l;
      x.moveTo(px - uy * r * (k + shift) - ux * r * 0.52, py + ux * r * (k + shift) - uy * r * 0.52); x.lineTo(px + uy * r * (k - shift) + ux * r * 0.52, py - ux * r * (k - shift) + uy * r * 0.52);
    }
    x.stroke();
  };
  x.strokeStyle = body; x.lineWidth = r * 0.86; strands(0.6, 0); x.strokeStyle = light; x.lineWidth = r * 0.3; strands(0.34, -0.22);
  x.restore();
}

/** Size a canvas to its box and scale its drawing to CSS pixels. */
export function fit(c: HTMLCanvasElement, w: number, h: number, max = 2) {
  const d = Math.min(window.devicePixelRatio || 1, max); c.width = Math.round(w * d); c.height = Math.round(h * d);
  const x = c.getContext("2d")!; x.setTransform(d, 0, 0, d, 0, 0); return x;
}
