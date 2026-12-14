import { api } from "../api.js";
import { plot } from "../charts.js";
import * as f from "../format.js";
import { $, card, empty, html, on, seg, tabs, tiles, top } from "../ui.js";
import { keep, PERIODS } from "./load.js";
import { TABS } from "./progress.js";

const PH = [["deep_pct", "Profond", "var(--c5)"], ["light_pct", "Léger", "var(--c1)"], ["rem_pct", "Paradoxal", "var(--c3)"]], clock = h => { const m = Math.round(((h % 24) + 24) % 24 * 60); return `${Math.floor(m / 60) % 24}:${String(m % 60).padStart(2, "0")}`; };

export default async function (el, { put }) {
  const draw = async () => {
    const d = await api("sleep?days=" + keep.days), n = d.nights, head = top("Progrès", "", html`${tabs(TABS, "forme/sommeil")}${seg("days", PERIODS, keep.days)}`);
    if (!n.length) { el.innerHTML = html`${head}<div class="grid">${empty("Pas de données de sommeil", "Elles viennent de la montre portée la nuit, avec la synchronisation COROS. Tout le reste de l'app fonctionne sans.")}</div>`; put(); return; }
    const t = d.tonight, r = d.regularity, late = h => h + 12, wd = [...d.weekdays].sort((a, b) => a.day - b.day);
    el.innerHTML = html`${head}<div class="grid">
      <section class="hero s4"><div><div class="eyebrow">Ce soir, au lit vers</div><div class="big">${t.bedtime}</div></div><p class="lead">pour dormir ${f.hm(t.minutes)} et te lever à ${t.wake}. ${t.reasons.join(" ")}</p>
        ${tiles([["Moyenne", f.hm(d.average), `objectif ${f.hm(d.target)}`, { tone: d.average >= d.target - 15 ? "up" : "warn" }], ["Score moyen", f.num(d.score), "sur 100"], ["Dette", t.debt_min ? f.hm(t.debt_min) : "aucune", "7 derniers jours"], ["Régularité", r.bed_sd !== null ? `± ${Math.round(r.bed_sd)} min` : "—", "au coucher", { tone: r.bed_sd > 45 ? "warn" : "up", help: "Variation habituelle de ton heure de coucher. Sous 30 minutes, le sommeil est de meilleure qualité." }], ["Coucher moyen", r.bed], ["Lever moyen", r.wake]])}</section>
      ${card("Durée et phases", "", html`<div id="s1"></div>`, "s8")}
      ${card("Heures de coucher et de lever", "", html`<div id="s2"></div>`, "s6")}
      ${card("Phases", "moyenne contre repère", html`<div class="bars">${d.phases.map(p => html`<div class="br"><span class="n">${p.name} <span class="muted">repère ${p.ref[0]}–${p.ref[1]} %</span></span><span class="v ${p.value < p.ref[0] || p.value > p.ref[1] ? "warn" : ""}">${f.num(p.value)} %</span><div class="tr"><s style="left:${p.ref[0]}%;width:${p.ref[1] - p.ref[0]}%"></s><i style="width:${p.value}%;background:${(PH.find(q => q[0] === p.key) || [0, 0, "var(--c6)"])[2]}"></i></div></div>`)}</div><p class="note">La bande plus foncée est la plage habituelle chez l'adulte. Une montre estime les phases à grands traits : regarde la tendance, pas une nuit isolée.</p>`, "s6")}
      ${card("Selon le jour de la semaine", "nuit se terminant ce jour-là", html`<div id="s3"></div>`, "s6")}${d.months.length > 1 ? card("Mois par mois", "", html`<div id="s4"></div>`, "s6") : ""}</div>`;
    put();
    const x = n.map(q => q.date), ref = [{ y: d.target, label: "objectif " + f.hm(d.target) }], hh = v => f.num(v / 60) + " h", steps = [60, 120, 180, 240];
    plot($("#s1", el), { x, height: 300, bars: "stack", yfmt: hh, steps, refs: ref, tipx: f.dayw, series: PH.map(([k, name, color]) => ({ name, color, type: "bar", y: n.map(q => (q[k] || 0) / 100 * (q.main_min / (1 - (q.awake_pct || 0) / 100) || 0)), fmt: f.hm })), tip: i => `${f.hm(n[i].total_min)} au total · score ${n[i].score ?? "—"}${n[i].naps_min ? " · sieste " + Math.round(n[i].naps_min) + " min" : ""}` });
    plot($("#s2", el), { x, height: 210, yfmt: v => clock(v), steps: [1, 2, 3, 4], invert: true, series: [{ name: "Coucher", type: "line", color: "var(--c5)", y: n.map(q => q.bed_h === null ? null : late(q.bed_h) - 24), fmt: clock }, { name: "Lever", type: "line", color: "var(--c4)", y: n.map(q => q.wake_h), fmt: clock }] });
    plot($("#s3", el), { x: wd.map(q => f.DAYS[q.day]), cat: true, xfmt: q => q, height: 210, yfmt: hh, steps, refs: ref, series: [{ name: "Sommeil", type: "bar", color: "var(--c1)", y: wd.map(q => q.total), fmt: f.hm }] });
    if (d.months.length > 1) plot($("#s4", el), { x: d.months.map(q => q.month), xfmt: f.month, height: 210, yfmt: hh, steps, refs: ref, series: [{ name: "Sommeil", type: "bar", color: "var(--c1)", y: d.months.map(q => q.main + (q.naps || 0)), fmt: f.hm }] });
  };
  on(el, { days: q => { keep.days = +q.v; draw(); } });
  await draw();
}
