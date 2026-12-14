// SVG charts drawn at the size of their container, with crosshair, keyboard reading and a table of the data.
//
// plot(el, {
//   x: ["2026-01-05", …] | numbers, xfmt, height, yfmt, min, max, invert, bars: "stack" | "group",
//   series: [{ name, color, y: […], type: "line" | "area" | "bar" | "dots" | "ghost", dash, fmt, colors, size }],
//   cat: true when x holds names rather than dates,
//   bands: [{ lo, hi, label }], refs: [{ y, label }], spans: [{ from, to }], tip: i => "more text", legend: false, click: i => … })
import { day } from "./format.js";
import { html, raw } from "./ui.js";

const NICE = [1, 2, 2.5, 5, 10];
export function niceTicks(lo, hi, n = 4, steps) {
  const want = (hi - lo) / n || 1;
  let step;
  if (steps) step = steps.find(s => s >= want) || steps[steps.length - 1];
  else { const p = 10 ** Math.floor(Math.log10(want)); step = p * NICE.find(k => k * p >= want * 0.999); }
  const out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(Math.abs(v) < 1e-9 ? 0 : +v.toFixed(6));
  return out;
}
export const PACE_STEPS = [5, 10, 15, 20, 30, 60, 120, 300];
export const TIME_STEPS = [10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600];
const fin = v => v !== null && v !== undefined && isFinite(v);

const watch = new ResizeObserver(es => es.forEach(e => e.target._draw && e.target._w !== Math.round(e.contentRect.width) && e.target._draw()));

export function plot(el, spec) {
  if (!el) return;
  el.classList.add("chart");
  const draw = () => render(el, spec);
  el._draw = draw;
  draw();
  watch.observe(el);
}

function path(pts) {
  let d = "", pen = false;
  for (const p of pts) {
    if (!p) { pen = false; continue; }
    d += `${pen ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`;
    pen = true;
  }
  return d;
}
// bar with a rounded data end and a square base
const bar = (x, y, w, h, r, down) => {
  r = Math.min(r, w / 2, h);
  return h <= 0 ? "" : down ? `M${x},${y}h${w}v${h - r}q0,${r} ${-r},${r}h${-(w - 2 * r)}q${-r},0 ${-r},${-r}z` : `M${x},${y + h}v${-(h - r)}q0,${-r} ${r},${-r}h${w - 2 * r}q${r},0 ${r},${r}v${h - r}z`;
};

function render(el, o) {
  const W = el._w = Math.max(200, Math.round(el.clientWidth)), H = o.height || 220, n = o.x.length;
  if (!n || !o.series.length) { el.innerHTML = html`<p class="note">Pas encore assez de données.</p>`; return; }
  const yfmt = o.yfmt || (v => v.toLocaleString("fr-FR")), xfmt = o.xfmt || (v => typeof v === "string" && !o.cat ? day(v) : v);
  const bars = o.series.filter(s => s.type === "bar"), hasBars = bars.length || o.series.some(s => s.type === "ghost"), stacked = o.bars === "stack" && bars.length > 1;
  // value range
  let vals = o.series.flatMap(s => stacked && s.type === "bar" ? [] : s.y).filter(fin);
  if (stacked) vals.push(...o.x.map((_, i) => bars.reduce((a, s) => a + (s.y[i] || 0), 0)));
  for (const b of o.bands || []) if (b.fit !== false) vals.push(b.lo, b.hi);
  for (const r of o.refs || []) vals.push(r.y);
  vals = vals.filter(fin);
  let lo = o.min ?? Math.min(...vals), hi = o.max ?? Math.max(...vals);
  if (hasBars && o.min === undefined) lo = Math.min(0, lo);
  if (hi === lo) { hi += 1; if (!hasBars) lo -= 1; }
  const pad = (hi - lo) * 0.07;
  if (o.max === undefined) hi += pad;
  if (o.min === undefined && !(hasBars && lo === 0)) lo -= pad;
  const ticks = niceTicks(lo, hi, H < 150 ? 2 : 4, o.steps);
  const lab = ticks.map(yfmt), L = o.bare ? 4 : Math.max(...lab.map(t => t.length)) * 6.4 + 10, R = o.right ?? 8, T = 12, B = o.noX ? 8 : 24;
  const pw = W - L - R, ph = H - T - B;
  const Y = v => o.invert ? T + (v - lo) / (hi - lo) * ph : T + (hi - v) / (hi - lo) * ph;
  // categories (bars) sit in bands, the rest goes edge to edge on a true scale
  const num = typeof o.x[0] === "number" && !hasBars, date = typeof o.x[0] === "string" && !hasBars && !o.cat;
  const pos = num ? o.x : date ? o.x.map(d => Date.parse(d) / 864e5) : null;
  const p0 = pos ? Math.min(...pos) : 0, p1 = pos ? Math.max(...pos) : 0, band = pw / n;
  const at = p => L + (p1 > p0 ? (p - p0) / (p1 - p0) : 0.5) * pw;
  const X = i => pos ? at(pos[i]) : L + (i + 0.5) * band;
  let s = "";
  const clamp = v => Math.min(hi, Math.max(lo, v));
  for (const b of o.bands || []) {
    const a = Y(clamp(b.lo)), c = Y(clamp(b.hi));
    s += `<rect x="${L}" y="${Math.min(a, c)}" width="${pw}" height="${Math.abs(a - c)}" fill="${b.color || "var(--c6)"}" opacity="${b.opacity || 0.14}"/>`;
    if (b.label && Math.abs(a - c) > 13) s += `<text x="${W - R - 4}" y="${Math.min(a, c) + 12}" text-anchor="end">${html`${b.label}`}</text>`;
  }
  if (hasBars && o.mark >= 0) s += `<rect x="${X(o.mark) - band / 2}" y="${T}" width="${band}" height="${ph}" rx="6" fill="var(--ink)" opacity=".05"/>`;
  for (const b of o.spans || []) s += `<rect x="${at(b.from)}" y="${T}" width="${Math.max(1, at(b.to) - at(b.from))}" height="${ph}" fill="var(--c2)" opacity=".13"/>`;
  ticks.forEach((t, i) => { s += `<line class="gl" x1="${L}" x2="${W - R}" y1="${Y(t)}" y2="${Y(t)}"/>` + (o.bare ? "" : `<text x="${L - 8}" y="${Y(t) + 4}" text-anchor="end">${html`${lab[i]}`}</text>`); });
  // x labels: as many as fit
  if (!o.noX) {
    const texts = o.x.map(xfmt), room = Math.max(...texts.map(t => String(t).length)) * 6.6 + 16, every = Math.max(1, Math.ceil(room / (pw / n)));
    if (num) for (const t of niceTicks(p0, p1, Math.max(2, Math.floor(pw / 60)))) s += `<text x="${at(t)}" y="${H - 6}" text-anchor="middle">${html`${xfmt(t)}`}</text>`;
    else if (date) { const k = Math.max(1, Math.min(n - 1, Math.floor(pw / room) - 1)); let last = -1e9;
      for (let j = 0; j <= k; j++) { const p = Math.round(p0 + (p1 - p0) * j / k), x = at(p); if (x - last < room) continue; last = x;
        s += `<text x="${x}" y="${H - 6}" text-anchor="${j === 0 ? "start" : j === k ? "end" : "middle"}">${html`${xfmt(new Date(p * 864e5).toISOString().slice(0, 10))}`}</text>`; } }
    else for (let i = (n - 1) % every; i < n; i += every) s += `<text class="${o.mark === i ? "lbl" : ""}" x="${X(i)}" y="${H - 6}" text-anchor="middle">${html`${texts[i]}`}</text>`;
  }
  // bars
  const g = stacked || !bars.length ? 1 : bars.length, bw = Math.max(2, Math.min(24, band * 0.66 / g)), base = Y(clamp(0));
  for (const q of o.series.filter(q => q.type === "ghost")) q.y.forEach((v, i) => {
    if (v > 0) s += `<path d="${bar(X(i) - bw / 2 - 2, Y(v), bw + 4, base - Y(v), 5)}" fill="none" stroke="var(--mute)" stroke-width="1.5" stroke-dasharray="4 3"/>`; });
  if (stacked) o.x.forEach((_, i) => {
    let acc = 0;
    const live = bars.filter(q => q.y[i] > 0);
    live.forEach((q, k) => {
      const y1 = Y(acc + q.y[i]), y0 = Y(acc) - (k ? 2 : 0);
      acc += q.y[i];
      if (y0 - y1 > 0.5) s += `<path d="${bar(X(i) - bw / 2, y1, bw, y0 - y1, k === live.length - 1 ? 4 : 0)}" fill="${q.color}"/>`;
    });
  });
  else bars.forEach((q, k) => q.y.forEach((v, i) => {
    if (!fin(v) || !v) return;
    const x = X(i) - (bw * g + 2 * (g - 1)) / 2 + k * (bw + 2), neg = v < 0;
    s += `<path d="${bar(x, neg ? base : Y(v), bw, Math.abs(Y(v) - base), 4, neg)}" fill="${q.colors?.[i] || q.color}"/>`;
  }));
  for (const r of o.refs || []) s += `<line class="ref" x1="${L}" x2="${W - R}" y1="${Y(r.y)}" y2="${Y(r.y)}"/><text class="lbl" x="${W - R - 2}" y="${Y(r.y) + (r.below ? 14 : -6)}" text-anchor="end">${html`${r.label}`}</text>`;
  // lines, areas, dots
  for (const q of o.series) {
    if (q.type === "bar" || q.type === "ghost") continue;
    const pts = q.y.map((v, i) => fin(v) ? [X(i), Y(clamp(v))] : null), known = q.join ? pts.filter(Boolean) : pts;
    if (q.type === "dots") { pts.forEach((p, i) => { if (p) s += `<circle cx="${p[0]}" cy="${p[1]}" r="${q.size?.[i] || 4}" fill="${q.colors?.[i] || q.color}" stroke="var(--card)" stroke-width="1.5"/>`; }); continue; }
    if (q.type === "area") {
      const f = known.filter(Boolean), y0 = Y(o.invert ? hi : lo);
      if (f.length > 1) s += `<path d="${path(f)}L${f.at(-1)[0]},${y0}L${f[0][0]},${y0}z" fill="${q.color}" opacity="${q.opacity || 0.12}"/>`;
    }
    s += `<path d="${path(known)}" fill="none" stroke="${q.color}" stroke-width="${q.width || 2}" stroke-linejoin="round" stroke-linecap="round" ${q.dash ? 'stroke-dasharray="5 5"' : ""}/>`;
    const li = q.y.findLastIndex(fin);
    if (li >= 0 && q.end !== false) s += `<circle cx="${X(li)}" cy="${Y(clamp(q.y[li]))}" r="4" fill="${q.color}" stroke="var(--card)" stroke-width="2"/>`;
  }
  const named = o.series.filter(q => q.name), showLegend = o.legend !== false && (named.length > 1 || o.table !== false);
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" height="${H}" role="img" tabindex="0" aria-label="${html`${o.label || named.map(q => q.name).join(", ")}`}">${s}<g class="over"></g></svg>`
    + (showLegend ? html`<div class="legend">${named.length > 1 ? named.map(q => html`<span><i class="${q.type === "bar" || q.type === "dots" ? "" : q.type === "ghost" ? "o" : "l"}" style="background:${q.color || ""}"></i>${q.name}</span>`) : ""}<button type="button">Tableau</button></div>` : "");
  const svg = el.firstElementChild, over = svg.lastElementChild;
  const tip = document.createElement("div");
  tip.className = "tip"; tip.hidden = true; el.append(tip);
  let cur = -1;
  const show = i => {
    if (i < 0 || i >= n) return hide();
    cur = i;
    over.innerHTML = (hasBars ? `<rect x="${X(i) - band / 2}" y="${T}" width="${band}" height="${ph}" fill="var(--ink)" opacity=".05"/>` : `<line class="cross" x1="${X(i)}" x2="${X(i)}" y1="${T}" y2="${T + ph}"/>`)
      + o.series.filter(q => q.type !== "bar" && q.type !== "ghost" && fin(q.y[i])).map(q => `<circle cx="${X(i)}" cy="${Y(clamp(q.y[i]))}" r="5" fill="${q.colors?.[i] || q.color}" stroke="var(--card)" stroke-width="2"/>`).join("");
    const lines = o.series.filter(q => q.name && fin(q.y[i]) && (q.type !== "bar" || !stacked || q.y[i] > 0));
    tip.innerHTML = html`<span class="h">${(o.tipx || xfmt)(o.x[i], i)}</span>${lines.map(q => html`<div><i style="background:${q.colors?.[i] || q.color || "#9AA3B5"}"></i>${q.name}<b>${(q.fmt || yfmt)(q.y[i], i)}</b></div>`)}${o.tip ? html`<div class="h">${o.tip(i)}</div>` : ""}`;
    tip.hidden = false;
    const tw = tip.offsetWidth, x = X(i);
    tip.style.transform = `translate(${Math.max(0, Math.min(W - tw, x + 14 + tw > W ? x - tw - 14 : x + 14))}px,${T}px)`;
    o.hover?.(i);
  };
  const hide = () => { cur = -1; over.innerHTML = ""; tip.hidden = true; o.hover?.(-1); };
  const pick = e => { const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width; return pos ? nearest(pos, p0 + (x - L) / pw * (p1 - p0)) : Math.max(0, Math.min(n - 1, Math.floor((x - L) / band))); };
  svg.onpointermove = e => show(pick(e));
  svg.onpointerdown = e => show(pick(e));
  svg.onpointerleave = hide;
  svg.onblur = hide;
  svg.onkeydown = e => {
    const st = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (st) { e.preventDefault(); show(Math.max(0, Math.min(n - 1, cur < 0 ? n - 1 : cur + st))); }
    if (e.key === "Enter" && cur >= 0) o.click?.(cur);
  };
  if (o.click) { svg.style.cursor = "pointer"; svg.onclick = e => o.click(pick(e)); }
  const b = el.querySelector(".legend button");
  if (b) b.onclick = () => {
    const open = el.querySelector(".scroll");
    b.textContent = open ? "Tableau" : "Graphique";
    svg.style.display = open ? "" : "none";
    if (open) return open.remove();
    const t = document.createElement("div");
    t.className = "scroll"; t.style.height = H + "px";
    t.innerHTML = html`<table><thead><tr><th></th>${named.map(q => html`<th class="r">${q.name}</th>`)}</tr></thead><tbody>${o.x.map((v, i) => html`<tr><td>${(o.tipx || xfmt)(v, i)}</td>${named.map(q => html`<td class="r">${fin(q.y[i]) ? (q.fmt || yfmt)(q.y[i], i) : "—"}</td>`)}</tr>`).reverse()}</tbody></table>`;
    svg.after(t);
  };
}
function nearest(xs, v) { let b = 0; for (let i = 1; i < xs.length; i++) if (Math.abs(xs[i] - v) < Math.abs(xs[b] - v)) b = i; return b; }

export function spark(y, color = "var(--c1)", w = 96, h = 30) {
  const v = y.filter(fin);
  if (v.length < 2) return "";
  const lo = Math.min(...v), hi = Math.max(...v), X = i => 3 + i / (y.length - 1) * (w - 8), Y = t => 4 + (hi - t) / (hi - lo || 1) * (h - 8);
  return raw(`<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><path d="${path(y.map((t, i) => fin(t) ? [X(i), Y(t)] : null))}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/><circle cx="${X(y.length - 1)}" cy="${Y(y.at(-1))}" r="3" fill="${color}"/></svg>`);
}

// Half-circle gauge for a score out of 100.
export function gauge(v, color, size = 132) {
  const r = size / 2 - 8, c = size / 2, a = p => { const t = Math.PI * (1 - p); return [c + r * Math.cos(t), c - r * Math.sin(t)].map(x => x.toFixed(1)).join(","); };
  const p = Math.max(0, Math.min(1, (v || 0) / 100));
  return raw(`<svg width="${size}" height="${size / 2 + 8}" viewBox="0 0 ${size} ${size / 2 + 8}" aria-hidden="true"><path d="M${a(0)}A${r},${r} 0 0 1 ${a(1)}" fill="none" stroke="var(--chip)" stroke-width="10" stroke-linecap="round"/>${p > 0 ? `<path d="M${a(0)}A${r},${r} 0 0 1 ${a(p)}" fill="none" stroke="${color}" stroke-width="10" stroke-linecap="round"/>` : ""}</svg>`);
}

// A year of days, darker when the day was longer.
export function calendar(el, start, days, unit) {
  const L = 34, weeks = 53, c = Math.max(13, Math.floor((el.clientWidth - L) / 53)), g = c - 2, key = unit === "h" ? "h" : "km", v = Object.values(days).map(d => d[key]).filter(x => x > 0).sort((a, b) => a - b);
  const q = [0.25, 0.5, 0.8].map(p => v[Math.floor(p * v.length)] || 0), lvl = x => x <= 0 ? 0 : 1 + q.filter(t => x > t).length;
  const s0 = Date.parse(start), now = Date.now(), M = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
  let s = "", lastM = -1;
  for (let w = 0; w < weeks; w++) for (let d = 0; d < 7; d++) {
    const t = new Date(s0 + (w * 7 + d) * 864e5), k = t.toISOString().slice(0, 10), x = days[k];
    if (t > now) continue;
    if (d === 0 && t.getUTCMonth() !== lastM && t.getUTCDate() <= 7) { lastM = t.getUTCMonth(); s += `<text x="${L + w * c}" y="10">${M[lastM]}</text>`; }
    const l = x ? lvl(x[key]) || 1 : 0;
    s += `<rect data-k="${k}" x="${L + w * c}" y="${18 + d * c}" width="${g}" height="${g}" rx="${c > 16 ? 5 : 3}" fill="${l ? "var(--c1)" : "var(--chip)"}" opacity="${l ? [0, 0.3, 0.52, 0.76, 1][l] : 1}"/>`;
  }
  ["lun.", "", "mer.", "", "ven.", "", "dim."].forEach((t, i) => { s += `<text x="0" y="${22 + (i + 0.5) * c}">${t}</text>`; });
  el.className = "chart cal";
  el.innerHTML = `<svg width="${L + weeks * c}" height="${20 + 7 * c}" role="img" aria-label="Activité des 12 derniers mois, jour par jour">${s}</svg><div class="tip" hidden></div>`;
  const tip = el.querySelector(".tip");
  el.onpointermove = e => {
    const k = e.target.dataset?.k;
    tip.hidden = !k;
    if (!k) return;
    const x = days[k], b = el.getBoundingClientRect();
    tip.innerHTML = html`<span class="h">${day(k)}</span><div>${x ? `${(x[key]).toLocaleString("fr-FR")} ${unit}` + (x.n > 1 ? ` · ${x.n} séances` : "") : "repos"}</div>`;
    tip.style.transform = `translate(${Math.min(b.width - tip.offsetWidth, e.clientX - b.left + 12) + el.scrollLeft}px,${Math.max(0, e.clientY - b.top - 54)}px)`;
  };
  el.onpointerleave = () => { tip.hidden = true; };
  el.scrollLeft = 9999;
}
