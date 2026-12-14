// Route map. The shape is drawn here, without asking anyone; the OpenStreetMap background is loaded only on request,
// since fetching its tiles tells their server where the run was.
import { html, raw } from "./ui.js";

const TILE = 256, world = z => TILE * 2 ** z;
const px = (lon, z) => (lon + 180) / 360 * world(z);
const py = (lat, z) => { const s = Math.sin(lat * Math.PI / 180); return (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * world(z); };
const watch = new ResizeObserver(es => es.forEach(e => e.target._map && e.target._mw !== Math.round(e.contentRect.width) && e.target._map()));

// lines: [{ pts: [[lat, lon], …], color, opacity, values: […] }]; `scale(v)` gives the color of a value
export function map(el, lines, { scale, height = 320, ends = true } = {}) {
  el.classList.add("map");
  el.style.setProperty("--h", height + "px");
  let tiles = localStorage.getItem("osm") === "1";
  const marker = raw('<circle class="here" r="6" fill="#fff" stroke="#0E1320" stroke-width="3" hidden/>');
  let place = () => null;
  const draw = () => {
    const W = el._mw = Math.round(el.clientWidth) || 300, H = height, all = lines.flatMap(l => l.pts.filter(Boolean));
    if (!all.length) return;
    // centred on where most routes are: one trip abroad must not shrink everything
    const sort = k => all.map(p => p[k]).sort((a, b) => a - b), la = sort(0), lo = sort(1), q = (a, f) => a[Math.floor(f * (a.length - 1))], f = lines.length > 3 ? 0.04 : 0;
    const b = [q(la, f), q(lo, f), q(la, 1 - f), q(lo, 1 - f)];
    let z = 17;
    while (z > 2 && (px(b[3], z) - px(b[1], z) > W - 48 || py(b[0], z) - py(b[2], z) > H - 48)) z -= 0.25;
    if (tiles) z = Math.floor(z);
    const ox = (px(b[1], z) + px(b[3], z)) / 2 - W / 2, oy = (py(b[0], z) + py(b[2], z)) / 2 - H / 2;
    const P = p => [px(p[1], z) - ox, py(p[0], z) - oy];
    let t = "";
    if (tiles) for (let x = Math.floor(ox / TILE); x * TILE < ox + W; x++) for (let y = Math.floor(oy / TILE); y * TILE < oy + H; y++)
      if (y >= 0 && y < 2 ** z) t += `<img alt="" src="https://tile.openstreetmap.org/${z}/${((x % 2 ** z) + 2 ** z) % 2 ** z}/${y}.png" style="left:${x * TILE - ox}px;top:${y * TILE - oy}px">`;
    let s = "";
    for (const l of lines) {
      const pts = l.pts.filter(Boolean).map(P);
      if (l.values && scale) {
        s += `<polyline points="${pts.map(p => p.map(v => v.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="var(--card)" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"/>`;
        const vs = l.values.filter((_, i) => l.pts[i]);
        for (let i = 1; i < pts.length; i++) s += `<line x1="${pts[i - 1][0].toFixed(1)}" y1="${pts[i - 1][1].toFixed(1)}" x2="${pts[i][0].toFixed(1)}" y2="${pts[i][1].toFixed(1)}" stroke="${scale(vs[i])}" stroke-width="4" stroke-linecap="round"/>`;
      } else s += `<polyline points="${pts.map(p => p.map(v => v.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="${l.color}" stroke-width="${l.width || 4}" opacity="${l.opacity || 1}" stroke-linejoin="round" stroke-linecap="round"/>`;
      if (ends && lines.length === 1) s += [[pts[0], "var(--c3)"], [pts.at(-1), "var(--c2)"]].map(([p, c]) => `<circle cx="${p[0]}" cy="${p[1]}" r="6" fill="${c}" stroke="var(--card)" stroke-width="2.5"/>`).join("");
    }
    el.innerHTML = t + `<svg role="img" aria-label="Tracé GPS">${s}${marker}</svg>` + html`<button type="button" class="btn sm osm" title="Charge les images depuis openstreetmap.org">${tiles ? "Sans fond" : "Fond de carte"}</button>` + (tiles ? "<small>© OpenStreetMap</small>" : "");
    el.querySelector(".osm").onclick = () => { tiles = !tiles; localStorage.setItem("osm", tiles ? "1" : "0"); draw(); };
    const here = el.querySelector(".here");
    place = p => { here.toggleAttribute("hidden", !p); if (p) { const [x, y] = P(p); here.setAttribute("cx", x); here.setAttribute("cy", y); } };
  };
  el._map = draw;
  draw();
  watch.observe(el);
  return p => place(p);
}

// slow (blue) to fast (red), through grey
export const ramp = (lo, hi) => v => {
  if (v === null || v === undefined) return "var(--c6)";
  const t = Math.max(0, Math.min(1, (v - lo) / (hi - lo || 1))), A = [42, 120, 214], M = [164, 170, 184], Z = [214, 69, 61], [a, b, k] = t < 0.5 ? [A, M, t * 2] : [M, Z, t * 2 - 1];
  return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(",")})`;
};
