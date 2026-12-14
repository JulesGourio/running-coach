import { api, run } from "../api.js";
import { PACE_STEPS, plot } from "../charts.js";
import * as f from "../format.js";
import { map, ramp } from "../map.js";
import { $, card, famColor, html, on, table, tag, tiles, toast, top } from "../ui.js";

const ZC = ["var(--z1)", "var(--z2)", "var(--z3)", "var(--z4)", "var(--z5)"];
const STATUS = { "dans la cible": ["up", "✓ dans la cible"], "trop rapide": ["warn", "↑ trop rapide"], "trop lente": ["down", "↓ trop lente"], "non trouvée": ["", "non trouvée"] };
const smooth = v => v.filter(x => x).sort((a, b) => a - b);

export default async function (el, { arg, put }) {
  const d = await api("activities/" + encodeURIComponent(arg)), a = d.activity, m = d.metrics || {}, v = d.verdict || {}, s = d.streams, u = d.usual;
  const dist = a.distance_km || (m.distance_m || 0) / 1000, time = a.duration_s || m.moving_s, pace = a.avg_pace || m.avg_pace, hr = a.avg_hr || m.avg_hr, cv = d.coach_verdict;
  const latlon = s?.latlon || (d.track.length ? d.track.map(p => [p[0], p[1]]) : null), hilly = dist && (m.ascent_m || 0) / dist > 15;
  const score = cv?.score ?? v.score, dec = m.decoupling?.decoupling_pct, z = m.zones_hr || {}, zt = d.hr_zones.filter(x => z[x.name] !== undefined);
  const vs = (now, usual, fmt, better) => now && usual ? (() => { const x = now - usual; return [fmt(x), Math.abs(x) < Math.abs(usual) * 0.01 ? "" : better === 0 ? "" : x * better > 0 ? "up" : "down"]; })() : ["", ""];
  const sec = x => `${f.signed(x)} s/km`, reps = v.reps?.reps || [], segs = v.segments || [], autolap = d.laps.length && d.laps.slice(0, -1).every(l => Math.abs((l.distance_m || 0) - 1000) < 40 || Math.abs((l.distance_m || 0) - 1609) < 60);
  const splits = m.splits || [], pmax = Math.max(...splits.map(x => x.pace), 1), pmin = Math.min(...splits.map(x => x.pace));
  el.innerHTML = html`<div class="top"><div><a class="link" href="#/activites">‹ Séances</a><h1>${d.run ? v.headline || a.name : a.name || a.type}</h1><p>${f.dayw(a.date)}${a.name && a.name !== v.headline ? " · " + a.name : ""}${v.planned?.name ? html` · comparée à : <b>${v.planned.name}</b>` : d.plan_off ? ` · ${d.plan_off[0].toUpperCase() + d.plan_off.slice(1)}` : ""}</p></div>${d.run && v.type_fr ? html`<span class="pill">${tag(v.type_fr)}</span>` : ""}</div>
  <div class="grid free">
    <section class="hero ${latlon ? "s5" : "s12"}"><div class="heroTop"><div><div class="eyebrow">${dist ? "Distance" : "Durée"}</div><div class="big">${dist ? html`${f.num(dist, 2)}<small>km</small>` : f.hm(time / 60)}</div></div>
        ${score !== null && score !== undefined ? html`<div style="text-align:right"><div class="eyebrow">Respect du plan</div><div class="big" style="font-size:34px">${f.num(score, score % 1 ? 1 : 0)}<small>/ 10</small></div></div>` : ""}</div>
      <div class="trio"><div><span>Temps</span><b>${f.dur(time)}</b><em>${m.elapsed_s - time > 60 ? f.dur(m.elapsed_s - time) + " d'arrêt" : ""}</em></div>${pace ? html`<div><span>${d.run ? "Allure" : "Vitesse"}</span><b>${d.run ? f.pace(pace) : a.avg_speed_kmh ? f.num(a.avg_speed_kmh, 1) : f.num(3600 / pace, 1)}</b><em>${d.run ? "/km" : "km/h"}</em></div>` : ""}${hr ? html`<div><span>FC moyenne</span><b>${Math.round(hr)}</b><em>${m.max_hr ? "max " + Math.round(m.max_hr) : "bpm"}</em></div>` : ""}</div>
      ${d.metrics ? tiles([["Charge", f.num(m.load), "", { help: "Effort total : durée × intensité. 100 ≈ une heure à ton allure seuil." }], ["Intensité", f.pct(m.intensity_factor), "du seuil"], hilly ? ["Allure d'effort", f.pacek(m.effort_pace), "équivalent plat", { help: "L'allure que tu aurais tenue sur le plat pour le même effort." }] : ["Cadence", m.cadence ? f.num(m.cadence) : "—", "pas/min"], ["Dénivelé", m.ascent_m !== null && m.ascent_m !== undefined ? `+${f.num(m.ascent_m)} m` : "—", m.descent_m ? `−${f.num(m.descent_m)} m` : ""], ["Foulée", m.stride_m ? f.num(m.stride_m, 2) + " m" : "—"], !["footing", "longue"].includes(v.type) ? ["Temps en Z4-Z5", m.zones_hr ? f.dur(((z["Z4 seuil"] || 0) + (z["Z5 VO2max"] || 0)) * m.moving_s) : "—", "effort intense"] : ["Dérive cardiaque", dec !== null && dec !== undefined ? f.num(dec, 1) + " %" : "—", dec !== null && dec !== undefined ? (dec <= 5 ? "endurance solide" : "au-dessus de 5 %") : "", { tone: dec > 5 ? "warn" : "up", help: "Hausse de la FC à allure égale entre la première et la seconde moitié. Sous 5 %, l'endurance tient." }]], latlon ? 2 : 6) : ""}</section>
    ${latlon ? html`<section class="s7"><div id="map"></div></section>` : ""}
    ${v.findings?.length ? card("Analyse", "", html`<ul class="bullets">${v.findings.map(x => html`<li>${x}</li>`)}</ul>`, "s7") : ""}
    <section class="card ${v.findings?.length ? "s5" : "s12"}"><div class="ch"><h2>Mot du coach</h2><button class="link" data-act="edit">${cv?.text ? "Modifier" : "Écrire"}</button></div><div id="coach">${cv?.text ? html`<p class="lead" style="white-space:pre-line">${cv.text}</p>` : html`<p class="note">Pas encore de commentaire. Claude peut l'écrire en analysant la séance, ou tu peux noter tes sensations.</p>`}</div></section>
    ${s ? html`<section class="card s12"><div class="ch"><h2>Déroulé</h2><span class="aside">${d.segments.length ? "fonds colorés : parties rapides" : "survole pour lire chaque point"}</span></div>
      ${s.speed ? html`<div><p class="note">Allure (min/km)</p><div id="c-pace"></div></div>` : ""}${s.hr ? html`<div><p class="note">Fréquence cardiaque (bpm)</p><div id="c-hr"></div></div>` : ""}${s.alt ? html`<div><p class="note">Altitude (m)</p><div id="c-alt"></div></div>` : ""}</section>` : ""}
    <div class="stack ${zt.length || u ? "s7" : "s12"}">
      ${reps.length ? card("Répétitions contre la cible", html`<span class="aside">${v.reps.n_on_target} sur ${v.reps.n_planned} dans la cible</span>`, html`<div id="c-reps"></div>${table(["#", { r: "Cible" }, { r: "Réalisé" }, { r: "Écart" }, { r: "FC" }, { r: "" }], reps.map((r, i) => [i + 1, `${f.pace(r.step.pace_lo)}–${f.pace(r.step.pace_hi)}`, html`<b>${f.pace(r.done?.pace)}</b>`, r.delta_s === null ? "" : r.delta_s ? f.signed(r.delta_s) + " s" : "=", r.done?.avg_hr ? Math.round(r.done.avg_hr) : "", html`<span class="${STATUS[r.status]?.[0]}">${STATUS[r.status]?.[1] || r.status}</span>`]))}`) : ""}
      ${segs.length ? card("Parties rapides", "", table(["#", { r: "Distance" }, { r: "Temps" }, { r: "Allure" }, { r: "FC" }], segs.map(x => [x.n, f.num(x.distance_m) + " m", f.dur(x.duration_s), html`<b>${f.pacek(x.pace)}</b>`, x.avg_hr ? Math.round(x.avg_hr) : ""]))) : ""}
      ${splits.length > 1 ? card("Kilomètre par kilomètre", hilly ? "allure d'effort entre parenthèses" : "", html`<div class="scroll" style="max-height:420px"><table><tbody>${splits.map(x => html`<tr><td style="width:34px">${x.length < 950 ? f.num(x.length / 1000, 1) : x.km}</td><td style="width:100%"><div class="tr" style="height:14px;border-radius:4px;background:none"><i style="width:${30 + 70 * (pmax === pmin ? 1 : (pmax - x.pace) / (pmax - pmin))}%;background:var(--c1);border-radius:0 4px 4px 0"></i></div></td><td class="r"><b>${f.pace(x.pace)}</b>${hilly ? html` <span class="muted">(${f.pace(x.effort_pace)})</span>` : ""}</td><td class="r muted">${x.up || x.down ? `+${Math.round(x.up)} −${Math.round(x.down)}` : ""}</td><td class="r">${x.hr ? Math.round(x.hr) : ""}</td></tr>`)}</tbody></table></div>`) : ""}
      ${d.laps.length > 1 && !autolap ? card("Tours de la montre", f.plural(d.laps.length, "tour"), table(["#", { r: "Distance" }, { r: "Temps" }, { r: "Allure" }, { r: "FC" }], d.laps.map((l, i) => [i + 1, f.num(l.distance_m) + " m", f.dur(l.time_s), l.distance_m > 20 ? f.pacek(l.time_s / l.distance_m * 1000) : "—", l.avg_hr ? Math.round(l.avg_hr) : ""]))) : ""}
    </div>
    <div class="stack s5">
      ${zt.length ? card("Zones de fréquence cardiaque", "", html`<div class="bars">${zt.map((x, i) => html`<div class="br"><span class="n"><i class="dotk" style="background:${ZC[i]}"></i>${x.name} <span class="muted">${x.hi < 900 ? `${Math.round(x.lo)}–${Math.round(x.hi)}` : `> ${Math.round(x.lo)}`}</span></span><span class="v"><em>${f.dur((z[x.name] || 0) * m.moving_s)}</em>${f.pct(z[x.name])}</span><div class="tr"><i style="width:${(z[x.name] || 0) * 100}%;background:${ZC[i]}"></i></div></div>`)}</div>`) : ""}
      ${u ? card("Par rapport à d'habitude", `${u.n} séances du même type`, tiles([["Allure", f.pacek(pace), ...(x => [x[0], { tone: x[1] }])(vs(pace, u.pace, sec, ["footing", "longue"].includes(v.type) ? 0 : -1))], ["FC", hr ? Math.round(hr) + " bpm" : "—", ...(x => [x[0], { tone: x[1] }])(vs(hr, u.hr, x => Math.abs(x) < 0.5 ? "identique" : f.signed(x) + " bpm", 0))], ["Distance", f.km(dist), vs(dist, u.km, x => f.signed(x, 1) + " km", 0)[0]], ["Efficacité", f.num(m.ef, 2), ...(x => [x[0], { tone: x[1], help: "Vitesse corrigée du relief, divisée par la FC. Plus c'est haut, plus tu vas vite pour le même effort." }])(vs(m.ef, u.ef, x => f.signed(x / u.ef * 100, 1) + " %", 1))]])) : ""}
      ${d.same.filter(x => x.reps || x.pace).length >= 4 ? card(`Tes séances « ${v.type_fr} »`, d.same.some(x => x.reps) ? "allure des parties rapides" : "allure moyenne", html`<div id="c-same"></div>`) : ""}
      ${hilly && m.grade_bins?.length ? card("Selon la pente", "", table(["Pente", { r: "Part" }, { r: "Allure" }, { r: "m/h" }], m.grade_bins.map(g => [g.name, f.pct(g.share), f.pace(1000 / g.speed), Math.abs(g.vert_m_h) > 50 ? f.signed(g.vert_m_h) : ""]))) : ""}
      ${d.planned?.length && v.planned ? card("Ce qui était prévu", "", html`<p><b style="font-weight:600">${d.planned.map(x => x.name).join(" + ")}</b></p>${d.planned.map(x => html`<p class="note">${x.summary}</p>`)}`) : ""}
    </div>
  </div>`;
  put();
  let here = () => {};
  if (latlon) {
    const col = s?.speed && s.latlon, sp = col ? smooth(s.speed) : [];
    here = map($("#map", el), [{ pts: latlon, color: famColor(v.type_fr), values: col ? s.speed : null }], { height: Math.max(300, $(".hero", el).offsetHeight), scale: col ? ramp(sp[Math.floor(sp.length * 0.05)], sp[Math.floor(sp.length * 0.95)]) : null });
  }
  if (s) {
    const hover = i => here(i >= 0 ? s.latlon?.[i] : null), base = { x: s.km, xfmt: x => f.num(x, x % 1 && s.km.at(-1) < 4 ? 1 : 0) + " km", tipx: (x, i) => `${f.num(x, 2)} km · ${f.dur(s.t[i])}`, left: 42, spans: d.segments, hover, legend: false };
    if (s.speed) { const p = s.speed.map(x => x ? 1000 / x : null), o = smooth(p); plot($("#c-pace", el), { ...base, height: 190, noX: !!(s.hr || s.alt), invert: true, yfmt: f.pace, steps: PACE_STEPS, min: o[Math.floor(o.length * 0.01)] - 10, max: o[Math.floor(o.length * 0.97)] + 10, series: [{ name: "Allure", type: "area", color: "var(--c1)", y: p, end: false, fmt: f.pacek }], refs: [{ y: d.threshold_pace, label: `seuil ${f.pace(d.threshold_pace)}` }].filter(r => r.y > o[0] && r.y < o[Math.floor(o.length * 0.97)]) }); }
    if (s.hr) plot($("#c-hr", el), { ...base, height: 160, noX: !!s.alt, series: [{ name: "FC", type: "line", color: "var(--c2)", y: s.hr, end: false, fmt: x => Math.round(x) + " bpm" }], bands: d.hr_zones.map((b, i) => ({ lo: b.lo, hi: Math.min(b.hi, 230), color: ZC[i], opacity: 0.1, fit: false })) });
    if (s.alt) plot($("#c-alt", el), { ...base, height: 120, series: [{ name: "Altitude", type: "area", color: "var(--c6)", opacity: 0.25, y: s.alt, end: false, fmt: x => Math.round(x) + " m" }] });
  }
  if (reps.length > 1) { const ok = reps.filter(r => r.done?.pace); if (ok.length) plot($("#c-reps", el), { x: reps.map((_, i) => String(i + 1)), cat: true, height: 150, invert: true, yfmt: f.pace, steps: PACE_STEPS, table: false, tipx: x => "Répétition " + x, bands: new Set(reps.map(r => r.step.pace_lo)).size === 1 ? [{ lo: reps[0].step.pace_lo, hi: reps[0].step.pace_hi, label: "cible", color: "var(--c3)", opacity: 0.18 }] : [], series: [{ name: "Allure", type: "line", color: "var(--c1)", y: reps.map(r => r.done?.pace ?? null), fmt: f.pacek }] }); }
  const same = d.same.filter(x => x.reps || x.pace);
  if (same.length >= 4) { const k = same.some(x => x.reps) ? "reps" : "pace", xs = same.filter(x => x[k]).slice(-40); plot($("#c-same", el), { x: xs.map(x => x.date), height: 190, invert: true, yfmt: f.pace, steps: PACE_STEPS, table: false, series: [{ name: "Allure", type: "dots", color: "var(--c1)", y: xs.map(x => x[k]), fmt: f.pacek, colors: xs.map(x => x.label_id === a.label_id ? "var(--c2)" : "var(--c1)"), size: xs.map(x => x.label_id === a.label_id ? 6.5 : 4) }], tip: i => xs[i].structure || f.km(xs[i].km), click: i => { location.hash = "#/activites/" + xs[i].label_id; } }); }
  on(el, {
    edit: () => {
      $("#coach", el).innerHTML = html`<form class="stack"><textarea rows="5" name="text" maxlength="5000" placeholder="Sensations, météo, ce qui a marché…">${cv?.text || ""}</textarea><div class="line"><label class="fl" style="flex-direction:row;align-items:center">Note sur 10 <input name="score" type="number" min="0" max="10" step="0.5" style="width:84px" value="${cv?.score ?? ""}"></label><button class="btn pri" style="margin-left:auto">Enregistrer</button></div></form>`;
      $("#coach form", el).onsubmit = e => {
        e.preventDefault();
        const q = e.target;
        run(q.querySelector(".pri"), async () => { await api(`activities/${encodeURIComponent(arg)}/verdict`, { method: "PUT", body: { text: q.text.value, score: q.score.value === "" ? null : +q.score.value } }); toast("Commentaire enregistré."); window.dispatchEvent(new Event("hashchange")); });
      };
    },
  });
}
