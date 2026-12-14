import { api } from "../api.js";
import { gauge, plot } from "../charts.js";
import * as f from "../format.js";
import { $, card, empty, html, on, seg, tabs, tiles, top } from "../ui.js";
import { keep, PERIODS } from "./load.js";
import { TABS } from "./progress.js";

export default async function (el, { put }) {
  const draw = async () => {
    const d = await api("recovery?days=" + keep.days), r = d.readiness, days = d.days, has = k => days.filter(x => x[k] !== null).length > 2, head = top("Progrès", "", html`${tabs(TABS, "forme/recuperation")}${seg("days", PERIODS, keep.days)}`);
    if (!has("hrv") && !has("rhr")) { el.innerHTML = html`${head}<div class="grid">${empty("Pas de données de récupération", "La variabilité cardiaque, la FC de repos et le sommeil viennent de la montre portée la nuit. Ils arrivent avec la synchronisation COROS ; les fichiers FIT d'activité ne les contiennent pas.")}</div>`; put(); return; }
    const tone = { vert: ["up", "var(--up)"], orange: ["warn", "var(--warn)"], rouge: ["down", "var(--down)"] }[r.level] || ["", "var(--c6)"], low = d.hrv.last !== null && d.hrv.lo && d.hrv.last < d.hrv.lo, dr = d.rhr.last !== null && d.rhr.base ? d.rhr.last - d.rhr.base : null;
    el.innerHTML = html`${head}<div class="grid">
      <section class="hero s4"><div class="eyebrow">Prêt à t'entraîner ?</div><div style="position:relative;width:190px;margin:0 auto">${gauge(r.score, tone[1], 190)}<div style="position:absolute;inset:auto 0 0;text-align:center" class="big">${r.score ?? "—"}</div></div><p class="lead" style="text-align:center">${r.advice}</p><ul class="bullets">${(r.reasons || []).map(x => html`<li>${x}</li>`)}</ul>
        ${tiles([["VFC cette nuit", d.hrv.last !== null ? f.num(d.hrv.last) + " ms" : "—", d.hrv.lo ? `norme ${f.num(d.hrv.lo)}–${f.num(d.hrv.hi)}` : "", { tone: low ? "down" : "", help: "Variabilité de la fréquence cardiaque. Une valeur durablement sous ta norme signale de la fatigue ou une maladie." }], ["FC de repos", d.rhr.last !== null ? f.num(d.rhr.last) + " bpm" : "—", dr !== null ? f.signed(dr) + " sur l'habitude" : "", { tone: dr > 4 ? "down" : "" }], d.recovery_pct ? ["Récupération COROS", f.num(d.recovery_pct) + " %"] : null])}</section>
      ${card("Variabilité cardiaque nocturne", d.hrv.base ? `habitude ${f.num(d.hrv.base)} ms` : "", html`<div id="h1"></div>`, "s8")}
      ${card("Fréquence cardiaque de repos", d.rhr.base ? `habitude ${f.num(d.rhr.base)} bpm` : "", html`<div id="h2"></div>`, "s6")}${card("Score de sommeil", "", html`<div id="h3"></div>`, "s6")}</div>`;
    put();
    const x = days.map(q => q.date), y = k => days.map(q => q[k]);
    plot($("#h1", el), { x, height: 300, yfmt: v => f.num(v), bands: d.hrv.lo ? [{ lo: d.hrv.lo, hi: d.hrv.hi, label: "ta norme", color: "var(--c3)" }] : [], series: [{ name: "Nuit", type: "dots", color: "var(--c6)", y: y("hrv"), fmt: v => f.num(v) + " ms", size: days.map(() => 3.2) }, { name: "Moyenne 7 jours", type: "line", color: "var(--c1)", y: y("hrv_7"), fmt: v => f.num(v) + " ms" }] });
    plot($("#h2", el), { x, height: 210, yfmt: v => f.num(v), refs: d.rhr.base ? [{ y: d.rhr.base, label: "habitude" }] : [], series: [{ name: "Jour", type: "dots", color: "var(--c6)", y: y("rhr"), fmt: v => f.num(v) + " bpm", size: days.map(() => 3.2) }, { name: "Moyenne 7 jours", type: "line", color: "var(--c1)", y: y("rhr_7"), fmt: v => f.num(v, 1) + " bpm" }] });
    plot($("#h3", el), { x, height: 210, yfmt: v => f.num(v), series: [{ name: "Score", type: "line", color: "var(--c1)", y: y("sleep_score") }] });
  };
  on(el, { days: q => { keep.days = +q.v; draw(); } });
  await draw();
}
