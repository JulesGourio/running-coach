// Small building blocks. `html` escapes everything put in it, except what is already built with `html`.
class Safe { constructor(s) { this.s = s; } toString() { return this.s; } }
export const raw = s => new Safe(s);
const esc = v => String(v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const put = v => v === null || v === undefined || v === false || v === true ? "" : v instanceof Safe ? v.s : Array.isArray(v) ? v.map(put).join("") : esc(v);
export const html = (st, ...vs) => new Safe(st.reduce((a, x, i) => a + x + (i < vs.length ? put(vs[i]) : ""), ""));
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const P = {
  today: '<path d="M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1z"/>',
  list: '<path d="M3 13h4l2.5-7 5 13 2.5-6h4"/>',
  form: '<path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.2 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10z"/>',
  up: '<path d="m4 16 5-5 4 4 7-8M15 7h5v5"/>',
  flag: '<path d="M6 21V4.5M6 5c4-2.5 7 2 12-.5v9c-5 2.5-8-2-12 .5"/>',
  plan: '<rect x="4" y="5.5" width="16" height="14.5" rx="3"/><path d="M4 10h16M8.5 3v4M15.5 3v4"/>',
  gear: '<path d="M5 8h8M17 8h2M5 16h2M11 16h8"/><circle cx="15" cy="8" r="2"/><circle cx="9" cy="16" r="2"/>',
  sync: '<path d="M19 12a7 7 0 0 1-12.3 4.6M5 12a7 7 0 0 1 12.3-4.6M17.5 3.5v4h-4M6.5 20.5v-4h4"/>',
  move: '<path d="M4 12h16M8 8l-4 4 4 4M16 8l4 4-4 4"/>', grip: '<path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/>', check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>', dots: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>', minus: '<path d="M5 12h14"/>', plus: '<path d="M12 5v14M5 12h14"/>', left: '<path d="m14.5 6-6 6 6 6"/>', right: '<path d="m9.5 6 6 6-6 6"/>', file: '<path d="M12 15V4m0 0L8 8m4-4 4 4M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"/>',
};
export const icon = n => raw(`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n]}</svg>`);

export const card = (title, aside, body, cls = "") => html`<section class="card ${cls}">${title ? html`<div class="ch"><h2>${title}</h2>${aside instanceof Safe ? aside : aside ? html`<span class="aside">${aside}</span>` : ""}</div>` : ""}${body}</section>`;
// tiles: [label, value, under, {tone, help}]
export const tiles = (items, n = 2) => html`<div class="kg ${items.filter(Boolean).length % 2 ? "odd" : ""}" style="--n:${n}">${items.filter(Boolean).map(([l, v, u, o = {}]) => html`<div class="k"><span>${l}${o.help ? html`<button class="q" type="button" data-help="${o.help}" aria-label="Explication : ${l}">?</button>` : ""}</span><b>${v}</b>${u ? html`<em class="${o.tone || ""}">${u}</em>` : ""}</div>`)}</div>`;
export const seg = (act, opts, cur) => html`<div class="seg" role="group">${opts.map(([v, l]) => html`<button type="button" data-act="${act}" data-v="${v}" aria-pressed="${String(v) === String(cur) ? "true" : "false"}">${l}</button>`)}</div>`;
export const tabs = (opts, cur) => html`<nav class="seg" aria-label="Rubrique">${opts.map(([h, l]) => html`<a href="#/${h}" ${h === cur ? raw('aria-current="page"') : ""}>${l}</a>`)}</nav>`;
export const top = (title, sub, acts) => html`<div class="top"><div><h1>${title}</h1>${sub ? html`<p>${sub}</p>` : ""}</div>${acts ? html`<div class="acts">${acts}</div>` : ""}</div>`;
export const empty = (title, text, acts) => html`<section class="card empty s12"><h2>${title}</h2><p class="lead">${text}</p>${acts ? html`<div class="acts">${acts}</div>` : ""}</section>`;
export const table = (heads, rows, cls) => html`<div class="scroll"><table><thead><tr>${heads.map((h, i) => html`<th class="${i && typeof h === "object" ? "r" : ""}">${typeof h === "object" ? h.r : h}</th>`)}</tr></thead><tbody>${rows.map((r, j) => html`<tr class="${cls?.(j) || ""}">${r.map((c, i) => html`<td class="${typeof heads[i] === "object" ? "r" : ""}">${c}</td>`)}</tr>`)}</tbody></table></div>`;

// `act`: [label, function] adds a button, and leaves the time to use it.
export function toast(text, bad = false, ms = bad ? 7000 : 3500, act) {
  const t = document.createElement("div");
  t.className = "toast" + (bad ? " bad" : "");
  t.textContent = text;
  if (act) { const b = document.createElement("button"); b.textContent = act[0]; b.onclick = () => { t.remove(); act[1](); }; t.append(b); ms = 8000; }
  document.getElementById("toasts").append(t);
  if (ms) setTimeout(() => t.remove(), ms);
  return t;
}

// Dialog: `body` is html, `onAct(action, element, form values)` handles its buttons; returns close().
// `side`: a panel on the right, for what is read next to the calendar.
export function dialog(title, body, wire, side) {
  const d = document.getElementById("dialog"), box = document.createElement("div");
  box.className = "dlg";
  d.className = side ? "side" : "";
  box.innerHTML = html`<header><h2>${title}</h2><button class="x" type="button" data-close aria-label="Fermer">×</button></header>${body}`;
  d.replaceChildren(box);
  box.addEventListener("click", e => e.target.closest("[data-close]") && d.close());
  d.onclick = e => { if (e.target === d) d.close(); };  // braces: a handler that returns false cancels the click, and with it every form inside
  wire?.(box, () => d.close());
  if (!d.open) d.showModal();
  return () => d.close();
}
export const confirmBox = (title, text, label, danger) => new Promise(res => {
  dialog(title, html`<p class="lead">${text}</p><footer><button class="btn" data-close>Annuler</button><button class="btn pri" data-yes>${label}</button></footer>`, (box, close) => {
    let yes = false;
    $("[data-yes]", box).onclick = () => { yes = true; close(); };
    document.getElementById("dialog").addEventListener("close", () => res(yes), { once: true });
  });
});

// Sessions dragged from a day to another: [data-drag="date|index"] dropped on [data-drop="date"].
export function dragDays(el, drop) {
  let from = null;
  const off = () => $$(".over", el).forEach(x => x.classList.remove("over")), target = e => { const t = e.target.closest?.("[data-drop]"); return from && t && t.dataset.drop !== from.split("|")[0] ? t : null; };
  el.addEventListener("dragstart", e => { from = e.target.closest?.("[data-drag]")?.dataset.drag || null; if (from) { e.dataTransfer.setData("text/plain", from); e.dataTransfer.effectAllowed = "move"; } });
  el.addEventListener("dragover", e => { const t = target(e); off(); if (t) { e.preventDefault(); t.classList.add("over"); } });
  el.addEventListener("drop", e => { const t = target(e); off(); if (t) { e.preventDefault(); const [day, i] = from.split("|"); from = null; drop(day, +i, t.dataset.drop); } });
  el.addEventListener("dragend", () => { from = null; off(); });
}

// Events of a view: actions by data-act, one listener per kind.
export function on(el, map) {
  el.addEventListener("click", e => {
    const t = e.target.closest("[data-act]");
    if (t && el.contains(t) && map[t.dataset.act]) { if (t.tagName !== "A") e.preventDefault(); map[t.dataset.act](t.dataset, t); }
  });
}

// Session families: the color says what kind of work it was, everywhere.
export const FAMILIES = [["easy", "Facile", "var(--c1)"], ["vma", "VMA, côtes", "var(--c2)"], ["long", "Sortie longue", "var(--c3)"], ["thr", "Seuil, tempo", "var(--c4)"], ["race", "Allure, course", "var(--c5)"], ["other", "Autre", "var(--c6)"]];
export const family = k => { k = k || ""; return /^(VMA|Côtes|Fartlek)/.test(k) ? "vma" : /^Sortie longue/.test(k) ? "long" : /^(Seuil|Tempo)/.test(k) ? "thr" : /^(Allure|Course \/|Course$)/.test(k) ? "race" : /^(Footing|Récup|Reprise)/.test(k) ? "easy" : "other"; };
export const famColor = k => FAMILIES.find(f => f[0] === family(k))[2];
export const famVar = k => html`--fc:${famColor(k)}`;
// The session drawn: one bar per step, as wide as it lasts, as high as it is hard.
export const profile = (c, h = 44) => html`<div class="prof" style="height:${h}px;--fc:${famColor(c.kind)}" aria-hidden="true">${c.steps.map(s => html`<i class="${s.k === "work" && s.e > 0.55 ? "hard" : ""}" style="flex:${Math.max(s.s, 15)};height:${Math.round(s.e * 100)}%"></i>`)}</div>`;
export const tag = k => html`<span class="tag"><i style="background:${famColor(k)}"></i>${k || "Séance"}</span>`;

// Outline of a route, as a thumbnail.
export function trace(track, size = 38) {
  if (!track || track.length < 5) return null;
  const la = track.map(p => p[0]), lo = track.map(p => p[1]), k = Math.cos((la[0] * Math.PI) / 180);
  const x0 = Math.min(...lo), x1 = Math.max(...lo), y0 = Math.min(...la), y1 = Math.max(...la), span = Math.max((x1 - x0) * k, y1 - y0) || 1e-6, s = size - 12;
  const pts = track.map(p => `${(6 + ((p[1] - x0) * k + (span - (x1 - x0) * k) / 2) / span * s).toFixed(1)},${(6 + (y1 - p[0] + (span - (y1 - y0)) / 2) / span * s).toFixed(1)}`);
  return pts.join(" ");
}
export const avatar = a => {
  const t = trace(a.track), c = a.run === false ? "var(--c6)" : famColor(a.kind_fr);
  return t ? html`<span class="av trace"><svg viewBox="0 0 38 38" aria-hidden="true"><polyline points="${t}" fill="none" stroke="${c}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg></span>`
    : html`<span class="av" style="background:${c}" aria-hidden="true">${(a.run === false ? a.type : a.kind_fr || "C").slice(0, 2)}</span>`;
};
