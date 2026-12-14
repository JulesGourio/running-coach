import { api } from "../api.js";
import { nodata } from "../app.js";
import { PACE_STEPS, plot, TIME_STEPS } from "../charts.js";
import * as f from "../format.js";
import { $, card, html, on, seg, table, tabs, tiles, top } from "../ui.js";

export const TABS = [["progres", "Niveau"], ["progres/volume", "Volume et records"]];
const keep = { reps: "" };
// centred rolling mean without the extremes: the trend under scattered runs
const trend = (ys, k = 13) => ys.map((_, i) => { const w = ys.slice(Math.max(0, i - (k >> 1)), i + (k >> 1) + 1).sort((a, b) => a - b), c = Math.floor(w.length / 5), m = w.slice(c, w.length - c); return w.length < 4 ? null : m.reduce((s, v) => s + v, 0) / m.length; });

export default async function (el, { state, put }) {
  const head = top("Progrès", "", tabs(TABS, "progres"));
  if (!state.has_data) { el.innerHTML = html`${head}<div class="grid">${nodata()}</div>`; return; }
  const d = await api("progress"), v = d.vma, g = d.goal, p = d.projection, fit = d.fitness.filter(x => x.vo2max), lastFit = fit.at(-1), first = fit.find(x => x.date >= f.addDays(f.today(), -90)), thr = d.paces.find(x => x.name === "Seuil");
  const cats = [...new Set(d.reps.map(r => r.category))].filter(c => d.reps.filter(r => r.category === c).length >= 3);
  if (!cats.includes(keep.reps)) keep.reps = cats.sort((a, b) => d.reps.filter(r => r.category === b).length - d.reps.filter(r => r.category === a).length)[0] || "";
  const t0 = d.series[0], gain = t0 && d.estimate ? d.estimate - t0.time : null, SRC = { test: "test de terrain", cardio: "relation FC-vitesse", fractionnes: "fractionnés courus", seuil: "allure seuil" };
  const cad = d.cadence.slice(-60), eff = d.efficiency, dur = d.durability, km = d.distance_m / 1000;
  el.innerHTML = html`${head}<div class="grid">
    <section class="hero s12"><div class="heroTop"><div><div class="eyebrow">Niveau estimé sur ${f.distance(d.distance_m)}</div><div class="big">${f.dur(d.estimate)}</div><div class="line" style="margin-top:8px">${d.estimate ? html`<span class="eyebrow">${f.pacek(d.estimate / km)}</span>` : ""}${gain !== null && Math.abs(gain) >= 1 ? html`<span class="pill ${gain < 0 ? "up" : "down"}">${gain < 0 ? "▲" : "▼"} ${f.dur(Math.abs(gain))} depuis ${f.day(t0.date)}</span>` : ""}</div></div>
      <div class="trio" style="min-width:min(100%,430px)"><div><span>VMA d'entraînement</span><b>${f.num(v.retenue * 3.6, 1)}</b><em>km/h · ${SRC[v.source] || v.source || ""}</em></div><div><span>Allure seuil</span><b>${thr ? f.pace((thr.fast + thr.slow) / 2) : "—"}</b><em>/km</em></div>${lastFit ? html`<div><span>VO₂max</span><b>${f.num(lastFit.vo2max)}</b><em>${first && first !== lastFit ? f.signed(lastFit.vo2max - first.vo2max) + " en 3 mois" : ""}</em></div>` : ""}</div></div>
      <div id="p1"></div></section>
    ${card("Temps possibles aujourd'hui", "", html`${table(["Distance", { r: "Estimation" }, { r: "Allure" }, { r: "Ton meilleur" }], d.predictions.map(x => [html`<b>${x.distance}</b>`, html`<b>${f.dur(x.estimate)}</b>`, f.pacek(x.pace), x.real ? html`${f.dur(x.real.time)}<br><span class="muted">${f.day(x.real.date)}</span>` : "—"]))}<p class="note">« Ton meilleur » est le meilleur temps retrouvé dans tes sorties, pas forcément couru à fond. Plus la distance est longue par rapport à ton entraînement, plus l'estimation est optimiste.</p>`, "s7")}
    ${card("Mes allures", "calculées sur ton niveau", html`<div class="list">${d.paces.map(x => html`<div class="row" style="grid-template-columns:1fr auto"><span class="nm wrap"><b>${x.name}</b><span>${x.hint}</span></span><span class="rv"><b>${x.slow ? `${f.pace(x.fast)}–${f.pace(x.slow)}` : f.pace(x.fast)}</b><span>/km</span></span></div>`)}</div>`, "s5")}
    ${d.curve.length > 1 ? card("Meilleurs efforts par distance", "allure tenue", html`<div id="p2"></div>`, "s7") : ""}
    ${card("D'où vient l'estimation", "", html`<div class="bars">${Object.entries(d.methods).map(([k, t]) => html`<div class="br"><span class="n">${k}</span><span class="v">${f.dur(t)}</span></div>`)}</div>${g && p ? html`<p class="lead">Le ${f.day(g.date)}, au rythme actuel : <b>${f.dur(p.projected)}</b>, entre ${f.dur(p.low)} et ${f.dur(p.high)}. ${p.basis === "tendance" ? "Calculé d'après ta progression récente" : "Calculé d'après une progression habituelle"} (${f.num(p.gain_per_week * 100, 1)} % par semaine), qui ralentit en général avec le temps.</p>` : ""}
      <p class="note">La valeur retenue est la médiane des méthodes disponibles. Un test de 6 minutes la rend plus fiable. <a class="link" href="#/reglages">Saisir un test</a></p>`, "s5")}
    ${cats.length ? card("Allure des répétitions", seg("reps", cats.map(c => [c, c]), keep.reps), html`<div id="p3"></div>`, "s6") : ""}
    ${eff.length > 3 ? card(`Allure à ${f.num(d.ref_hr)} bpm`, "endurance", html`<div id="p4"></div><p class="note">À fréquence cardiaque égale, plus tu vas vite, plus ton moteur est efficace. La chaleur et la fatigue font remonter les points.</p>`, "s6") : ""}
    ${dur.length > 3 ? card("Dérive cardiaque en endurance", "sorties longues et footings longs", html`<div id="p5"></div><p class="note">Sous 5 %, tu tiens l'allure sans que le cœur s'emballe. C'est le meilleur signe pour allonger les distances.</p>`, "s6") : ""}
    ${cad.length > 3 ? card("Cadence", "pas par minute", html`<div id="p6"></div><p class="note">Elle monte naturellement avec la vitesse. Compare des séances de même allure.</p>`, "s6") : ""}
  </div>`;
  put();
  if (d.series.length > 1) plot($("#p1", el), { x: d.series.map(x => x.date), height: 190, invert: true, yfmt: f.dur, steps: TIME_STEPS, refs: g ? [g.target_a && { y: g.target_a, label: "ambitieux " + f.dur(g.target_a) }, g.target_b && { y: g.target_b, label: "réaliste " + f.dur(g.target_b) }].filter(Boolean) : [], series: [{ name: "Estimation", type: "area", color: "var(--c1)", y: d.series.map(x => x.time) }], tip: i => f.pacek(d.series[i].time / km) });
  if (d.curve.length > 1) { const c = d.curve, y = k => c.map(x => x[k] ? x[k].time / x.meters * 1000 : null), tm = k => (v, i) => `${f.dur(c[i][k].time)} · ${f.pacek(v)}`, ly = c.some(x => x.last_year); plot($("#p2", el), { x: c.map(x => x.name), cat: true, xfmt: x => x, height: 280, invert: true, yfmt: f.pace, steps: PACE_STEPS, series: [{ name: "Depuis toujours", type: "line", width: 5, color: "var(--c1)", y: y("ever"), fmt: tm("ever") }, { name: "90 derniers jours", type: "line", color: "var(--c2)", y: y("recent"), fmt: tm("recent") }, ly && { name: "Même période l'an dernier", type: "line", dash: true, color: "var(--c6)", y: y("last_year"), fmt: tm("last_year") }].filter(Boolean), tip: i => "record du " + f.day(c[i].ever.date), click: i => { location.hash = "#/activites/" + c[i].ever.label_id; } }); }
  const reps = () => { const r = d.reps.filter(x => x.category === keep.reps); if (r.length) plot($("#p3", el), { x: r.map(x => x.date), height: 230, invert: true, yfmt: f.pace, steps: PACE_STEPS, series: [{ name: "Moyenne", type: "line", color: "var(--c1)", y: r.map(x => x.pace), fmt: f.pacek }, { name: "Plus rapide", type: "dots", color: "var(--c2)", y: r.map(x => x.best), fmt: f.pacek }], tip: i => r[i].structure }); };
  reps();
  if (eff.length > 3) { const y = eff.map(x => x.pace); plot($("#p4", el), { x: eff.map(x => x.date), height: 230, invert: true, yfmt: f.pace, steps: PACE_STEPS, series: [{ name: "Séance", type: "dots", color: "var(--c6)", y, fmt: f.pacek, size: y.map(() => 3.4) }, { name: "Tendance", type: "line", color: "var(--c1)", y: trend(y), fmt: f.pacek }] }); }
  if (dur.length > 3) { const y = dur.map(x => x.pct); plot($("#p5", el), { x: dur.map(x => x.date), height: 230, yfmt: q => f.num(q) + " %", refs: [{ y: 5, label: "repère 5 %" }], series: [{ name: "Séance", type: "dots", color: "var(--c6)", y, fmt: q => f.num(q, 1) + " %", size: y.map(() => 3.6) }, { name: "Tendance", type: "line", color: "var(--c1)", y: trend(y, 9), fmt: q => f.num(q, 1) + " %" }], tip: i => f.hm(dur[i].minutes), click: i => { location.hash = "#/activites/" + dur[i].label_id; } }); }
  if (cad.length > 3) { const y = cad.map(x => x.cadence); plot($("#p6", el), { x: cad.map(x => x.date), height: 230, yfmt: q => f.num(q), series: [{ name: "Séance", type: "dots", color: "var(--c6)", y, size: y.map(() => 3.4) }, { name: "Tendance", type: "line", color: "var(--c1)", y: trend(y) }], tip: i => `${f.pacek(cad[i].pace)} · foulée ${f.num(cad[i].stride, 2)} m` }); }
  on(el, { reps: (q, b) => { keep.reps = q.v; b.parentNode.querySelectorAll("button").forEach(o => o.setAttribute("aria-pressed", o === b)); reps(); } });
}
