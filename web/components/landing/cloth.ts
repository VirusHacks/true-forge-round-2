// The cover: red cotton with the headline printed on it, stitched along the spine, that folds back over its top edge.
// The weave, the stitches and the print are drawn once into textures. After that a frame is one mesh and two lookups, so the
// fold keeps up with the scroll. Nothing is drawn while nothing changes.

const BAKE = `#version 300 es
precision highp float; in vec2 v; layout(location=0) out vec4 oColor; layout(location=1) out vec4 oSlope;
uniform vec2 uSize; uniform float uPitch, uDpr, uTop, uRows; uniform sampler2D uPrint; uniform vec3 uRed, uDeep;
float h1(float n){ return fract(sin(n * 127.1) * 43758.5453); } float h2(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f); return mix(mix(h2(i), h2(i+vec2(1,0)), f.x), mix(h2(i+vec2(0,1)), h2(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ return .55*vn(p) + .28*vn(p*2.1+7.) + .17*vn(p*4.3+13.); }
vec2 wob(vec2 p){ return vec2(vn(p*.011) + .4*vn(p*.05), vn(p*.011 + 31.) + .4*vn(p*.05 + 9.)) * .9; }
// plain weave: warp and weft yarns pass over and under each other
float weave(vec2 q, out float tint){ vec2 c = floor(q), f = fract(q) - .5; float o = mod(c.x + c.y, 2.) * 2. - 1.;
  float tx = .44 + .09*(h1(c.x)-.5), ty = .44 + .11*(h1(c.y + 91.)-.5);
  float a = sqrt(max(0., 1. - (f.x*f.x)/(tx*tx))) * (.56 + .44*cos(f.y*3.14159)*o), b = sqrt(max(0., 1. - (f.y*f.y)/(ty*ty))) * (.56 - .44*cos(f.x*3.14159)*o);
  tint = a > b ? h1(c.x*1.7 + 3.) : h1(c.y*1.3 + 57.); return max(a, b); }
float row(float i){ return uTop - 26. - i*15.; }
float pucker(vec2 p){ float z = 0.; for (float i = 0.; i < uRows; i++) { float d = p.y - row(i); z += -2.6*exp(-d*d/26.)*(1. + .35*cos(p.x*6.28318/27. + i*1.9)); } return z; }
float drape(vec2 p){ return 30.*fbm(p*.0021 + 4.) + 5.*fbm(p*vec2(.013,.006)) + 9.*sin(p.x*.0031 + fbm(p*.0016)*5.); }
void main(){
  vec2 p = v * uSize; vec2 q = p / uPitch + wob(p); float tint, t2; float h = weave(q, tint); const float e = .16;
  float px = uPitch * uDpr, fine = smoothstep(2.2, 5.0, px);       // yarns thinner than the screen can draw fade to a flat tone
  vec2 g = vec2(weave(q + vec2(e,0), t2) - h, weave(q + vec2(0,e), t2) - h) / e * .62 * fine;
  float m0 = drape(p) + pucker(p); vec2 gm = vec2(drape(p + vec2(3,0)) + pucker(p + vec2(1.5,0)), drape(p + vec2(0,3)) + pucker(p + vec2(0,1.5))) - m0;
  g += gm / 3.;
  vec3 base = mix(uDeep, uRed, .22 + .78*smoothstep(.1, .95, mix(.62, h, fine))); base *= .90 + .20*mix(.5, tint, fine); base *= .86 + .28*fbm(p*.004 + 2.);
  float ink = texture(uPrint, v).r; base = mix(base, vec3(1., .955, .87) * (.80 + .20*mix(.8,h,fine)), ink * (.90 + .10*smoothstep(.2,.8,h)));
  float shade = 1., gloss = 0.;
  for (float i = 0.; i < uRows; i++) {                              // stitches: twisted strands lying on the cloth
    float u = p.x + 9.*i + 2.*h1(i+5.), k = floor(u/27.), x = fract(u/27.)*27. - 13.5, y = p.y - row(i) - (h1(k + i*37.) - .5)*1.3 - x*(h1(k*1.7 + i*11.) - .5)*.05, l = 8.2 + (h1(k*2.3+i)-.5)*1.2;
    shade *= 1. - .42*smoothstep(4., .6, length(vec2(max(abs(x - 1.2) - l, 0.), y + 1.5)));
    const float r = 1.75; float cov = smoothstep(r + .5/uDpr, r - .5/uDpr, length(vec2(max(abs(x) - l, 0.), y)));
    if (cov > 0.) { float ny = clamp(y/r, -1., 1.), tw = .5 + .5*sin(x*1.55 + y*1.9); base = mix(base, vec3(.965,.60,.085)*(.74 + .26*tw), cov); g = mix(g, -vec2(.35*(tw-.5) + clamp(x/l,-1.,1.)*.25, ny) / (.35 + sqrt(max(0., 1. - ny*ny))), cov); shade = mix(shade, 1., cov); gloss = max(gloss, cov); }
  }
  oColor = vec4(sqrt(clamp(base, 0., 1.)), mix(.6, h, fine)); oSlope = vec4(clamp(g / 8. + .5, 0., 1.), shade, gloss);
}`;
const FLAT_V = `#version 300 es
in vec2 a; out vec2 v; void main(){ v = a; gl_Position = vec4(a*2.-1., .99, 1.); }`;
const FOLD_V = `#version 300 es
precision highp float; in vec2 a; uniform vec2 uSize; uniform float uFold, uR, uTilt, uTime, uFlut; out vec2 vP; out vec3 vN; out float vA, vT;
void main(){
  vec2 p = a * uSize, d = normalize(vec2(uTilt, 1.)); float t = dot(p, d), s = uFold - t, along = t, z = 0., ang = 0.;      // px, origin bottom left
  if (s > 0.) { ang = min(s / uR, 3.14159265); along = uFold - uR * sin(ang); z = uR - uR * cos(ang); if (s > 3.14159265 * uR) along = uFold + s - 3.14159265 * uR; }
  vec2 q = p + d * (along - t); float loose = smoothstep(0., uR * 4., s);
  z += loose * uFlut * (sin(p.x * .0052 + uTime * 1.3 + s * .004) * 9. + sin(p.x * .013 - uTime * .9) * 3.);
  vN = vec3(-d * sin(ang), cos(ang)); vP = p; vA = ang; vT = t; float D = uSize.y * 2.4; vec2 c = uSize * .5, scr = (q - c) * (D / (D - z)) + c;
  gl_Position = vec4(scr / uSize * 2. - 1., -z / (uSize.y * 4.), 1.);
}`;
const FOLD_F = `#version 300 es
precision highp float; in vec2 vP; in vec3 vN; in float vA, vT; out vec4 o; uniform vec2 uSize, uLight; uniform float uFold, uR; uniform sampler2D uColor, uSlope; uniform vec3 uLining;
void main(){
  bool back = !gl_FrontFacing; vec2 uv = vP / uSize; vec4 c = texture(uColor, uv), n = texture(uSlope, uv); vec2 g = (n.xy - .5) * 8.; if (back) g *= .8;
  vec3 N = normalize(vN); if (back) N = -N; N = normalize(N + vec3(-g, 0.)); vec3 L = normalize(vec3(uLight, .62));
  float wrap = max((dot(N, L) + .35) / 1.35, 0.), fall = 1. - .44 * smoothstep(0., 1.25, distance(uv, vec2(.12, .95)));
  vec3 base = back ? uLining * (.80 + .20 * c.a) : c.rgb * c.rgb * n.z;
  vec3 col = base * (.30 + 1.02 * wrap * fall) + base * pow(max(dot(N, L), 0.), 3.) * .10 + vec3(1., .8, .4) * n.w * pow(max(dot(N, L), 0.), 8.) * .14;
  float edge = uFold > 3.14159 * uR ? 2. * uFold - 3.14159 * uR : uFold;                                                       // where the folded part ends
  if (!back && uFold > 1.) col *= 1. - .52 * exp(-max(vT - edge, 0.) / (uR * .5)) * smoothstep(0., uR, uFold);
  if (back) col *= 1. - .30 * smoothstep(0., .35, vA) * smoothstep(3.1, 1.6, vA);
  o = vec4(pow(col, vec3(1. / 2.2)), 1.);
}`;
const SHADE_F = `#version 300 es
precision highp float; in vec2 v; out vec4 o; uniform vec2 uSize; uniform float uFold, uR, uTilt;
void main(){ float t = dot(v * uSize, normalize(vec2(uTilt, 1.))), s = uFold - uR * .92 - t; float a = .24 * exp(-max(s, 0.) / (uR * .7)) + .05 * exp(-max(s, 0.) / (uR * 2.));
  a *= smoothstep(-uR * 1.2, 0., uFold - 1.); if (t > uFold) a = 0.; o = vec4(vec3(.05, .05, .1) * a, a); }`;

const linear = (hex: string) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2) as [number, number, number];
const TILT = 0.05;

export type Cloth = {
  resize: (w: number, h: number, dpr: number) => void;
  /** Print a picture of the words on the cloth: white on black, the size of the canvas. */
  print: (words: HTMLCanvasElement) => void;
  /** 0 lies flat, 1 is folded away over the top edge. */
  draw: (fold: number, o?: { time?: number; flutter?: number; light?: [number, number] }) => void;
  /** The height (px from the top, at the left and right edges) above which the cloth is still flat and uncovered. */
  clear: (fold: number) => [left: number, right: number];
  dispose: () => void;
};

/** `rows` of stitches, the first one `top` + 26 px below the edge. */
export function createCloth(canvas: HTMLCanvasElement, { rows = 3, top = 52 } = {}): Cloth | null {
  const gl = canvas.getContext("webgl2", { alpha: true, premultipliedAlpha: true, antialias: true, powerPreference: "high-performance" });
  if (!gl) return null;
  const program = (vs: string, fs: string) => {
    const p = gl.createProgram()!;
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]] as const) {
      const s = gl.createShader(type)!; gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s) ?? "shader");
    }
    gl.bindAttribLocation(p, 0, "a"); gl.linkProgram(p);
    const at = new Map<string, WebGLUniformLocation | null>();
    return { p, u: (n: string) => { if (!at.has(n)) at.set(n, gl.getUniformLocation(p, n)); return at.get(n)!; } };
  };
  const bake = program(FLAT_V, BAKE), fold = program(FOLD_V, FOLD_F), under = program(FLAT_V, SHADE_F);
  const NX = 40, NY = 150, grid: number[] = [], index: number[] = [];
  for (let y = 0; y <= NY; y++) for (let x = 0; x <= NX; x++) grid.push(x / NX, y / NY);
  for (let y = 0; y < NY; y++) for (let x = 0; x < NX; x++) { const a = y * (NX + 1) + x; index.push(a, a + 1, a + NX + 2, a, a + NX + 2, a + NX + 1); }
  const buffer = (target: number, data: AllowSharedBufferSource) => { const b = gl.createBuffer(); gl.bindBuffer(target, b); gl.bufferData(target, data, gl.STATIC_DRAW); return b; };
  const mesh = gl.createVertexArray(); gl.bindVertexArray(mesh);
  buffer(gl.ARRAY_BUFFER, new Float32Array(grid)); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); buffer(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(index));
  const quad = gl.createVertexArray(); gl.bindVertexArray(quad);
  buffer(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 0, 1, 1, 0, 1, 1])); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const texture = (mips: boolean) => {
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, mips ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    const a = gl.getExtension("EXT_texture_filter_anisotropic"); if (mips && a) gl.texParameterf(gl.TEXTURE_2D, a.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    return t;
  };
  const words = texture(false); gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 1, 1, 0, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array([0]));
  const color = texture(true), slope = texture(true), frame = gl.createFramebuffer();
  let w = 1, h = 1, dpr = 1, stale = true;
  const radius = () => Math.min(0.12 * h, 110), reach = (f: number) => f * (h * 1.06 + radius() * 1.4);

  function rebake() {
    stale = false;
    gl!.bindFramebuffer(gl!.FRAMEBUFFER, frame); gl!.viewport(0, 0, canvas.width, canvas.height); gl!.disable(gl!.DEPTH_TEST); gl!.disable(gl!.BLEND);
    gl!.drawBuffers([gl!.COLOR_ATTACHMENT0, gl!.COLOR_ATTACHMENT1]); gl!.useProgram(bake.p); gl!.bindVertexArray(quad);
    gl!.activeTexture(gl!.TEXTURE0); gl!.bindTexture(gl!.TEXTURE_2D, words); gl!.uniform1i(bake.u("uPrint"), 0);
    gl!.uniform2f(bake.u("uSize"), w, h); gl!.uniform1f(bake.u("uPitch"), 3.6); gl!.uniform1f(bake.u("uDpr"), dpr); gl!.uniform1f(bake.u("uTop"), h - top); gl!.uniform1f(bake.u("uRows"), rows);
    gl!.uniform3f(bake.u("uRed"), ...linear("#BE2A1E")); gl!.uniform3f(bake.u("uDeep"), ...linear("#5E0C0C"));
    gl!.drawArrays(gl!.TRIANGLES, 0, 6); gl!.bindFramebuffer(gl!.FRAMEBUFFER, null);
    for (const t of [color, slope]) { gl!.bindTexture(gl!.TEXTURE_2D, t); gl!.generateMipmap(gl!.TEXTURE_2D); }
  }
  return {
    resize(nw, nh, nd) {
      w = nw; h = nh; dpr = Math.min(nd, 2, 3000 / nw); canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr); stale = true;
      const levels = Math.floor(Math.log2(Math.max(canvas.width, canvas.height))) + 1; gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      [color, slope].forEach((t, i) => {
        gl.bindTexture(gl.TEXTURE_2D, t); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAX_LEVEL, levels - 1);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, canvas.width, canvas.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
        gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, t, 0);
      });
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    },
    print(src) {
      gl.bindTexture(gl.TEXTURE_2D, words); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, src); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false); stale = true;
    },
    draw(f, { time = 0, flutter = 0, light = [-0.62, 0.55] as [number, number] } = {}) {
      if (gl.isContextLost()) return;
      if (stale) rebake();
      const R = radius(), F = reach(f);
      gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      if (f > 0) { gl.disable(gl.DEPTH_TEST); gl.useProgram(under.p); gl.bindVertexArray(quad); gl.uniform2f(under.u("uSize"), w, h); gl.uniform1f(under.u("uFold"), F); gl.uniform1f(under.u("uR"), R); gl.uniform1f(under.u("uTilt"), TILT); gl.drawArrays(gl.TRIANGLES, 0, 6); }
      gl.enable(gl.DEPTH_TEST); gl.useProgram(fold.p); gl.bindVertexArray(mesh);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, color); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, slope);
      gl.uniform1i(fold.u("uColor"), 0); gl.uniform1i(fold.u("uSlope"), 1); gl.uniform2f(fold.u("uSize"), w, h); gl.uniform2f(fold.u("uLight"), ...light); gl.uniform3f(fold.u("uLining"), ...linear("#E7EAE6"));
      for (const [n, x] of [["uFold", F], ["uR", R], ["uTilt", TILT], ["uTime", time], ["uFlut", flutter]] as const) gl.uniform1f(fold.u(n), x);
      gl.drawElements(gl.TRIANGLES, index.length, gl.UNSIGNED_SHORT, 0);
    },
    clear(f) {
      const R = radius(), F = reach(f), edge = F > Math.PI * R ? 2 * F - Math.PI * R : F, z = F > 0 ? 2 * R : 0, k = (h * 2.4) / (h * 2.4 - z), len = Math.hypot(TILT, 1);
      const at = (x: number) => { const y = edge * len - x * TILT; return h - ((y - h / 2) * k + h / 2); };
      return F <= 0 ? [h + 40, h + 40] : [at(0), at(w)];
    },
    dispose() { gl.getExtension("WEBGL_lose_context")?.loseContext(); canvas.width = canvas.height = 1; },
  };
}

/** White words on black, exactly where the page has them, for `print`. */
export function typeset(el: HTMLElement, box: DOMRect, dpr: number): HTMLCanvasElement {
  const c = document.createElement("canvas"); c.width = Math.round(box.width * dpr); c.height = Math.round(box.height * dpr);
  const x = c.getContext("2d")!, s = getComputedStyle(el); x.scale(dpr, dpr); x.fillStyle = "#000"; x.fillRect(0, 0, box.width, box.height);
  const lines: { text: string; left: number; right: number; mid: number }[] = [], range = document.createRange(), walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode() as Text | null; n; n = walk.nextNode() as Text | null) for (let i = 0; i < n.length; i++) {
    range.setStart(n, i); range.setEnd(n, i + 1); const b = range.getBoundingClientRect(), last = lines.at(-1), mid = (b.top + b.bottom) / 2;
    if (!b.width) continue;
    if (!last || Math.abs(last.mid - mid) > b.height / 2) lines.push({ text: n.data[i], left: b.left, right: b.right, mid }); else { last.text += n.data[i]; last.right = b.right; }
  }
  x.fillStyle = "#fff"; x.font = `${s.fontWeight} ${s.fontSize} ${s.fontFamily}`; x.textBaseline = "alphabetic";
  if ("fontStretch" in x) x.fontStretch = "semi-expanded"; if ("letterSpacing" in x) x.letterSpacing = s.letterSpacing;
  const m = x.measureText("H");
  for (const l of lines) {
    const text = l.text.trimEnd(), want = l.right - l.left - (l.text.length > text.length ? x.measureText(" ").width : 0), k = want / x.measureText(text).width;
    x.save(); x.translate(l.left - box.left, l.mid - box.top + (m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2); if (Math.abs(k - 1) > 0.02) x.scale(k, 1); x.fillText(text, 0, 0); x.restore();
  }
  return c;
}
