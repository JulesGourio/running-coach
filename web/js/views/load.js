import { api } from "../api.js";
import { nodata } from "../app.js";
import { plot } from "../charts.js";
import * as f from "../format.js";
import { $, card, html, on, seg, tabs, tiles, top } from "../ui.js";
import { ratioWord, tsbWord } from "./today.js";

export const TABS = [["forme", "Charge"], ["forme/recuperation", "Récupération"], ["forme/sommeil", "Sommeil"]];
export const PERIODS = [[42, "6 sem."], [90, "3 mois"], [182, "6 mois"], [365, "1 an"]];
export const keep = { days: 90 };
const ZC = ["var(--z1)", "var(--z2)", "var(--z3)", "var(--z4)", "var(--z5)"], SC = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];
const ADVICE = { "Très reposé": "Beaucoup de marge : la forme baisse si le repos se prolonge.", Frais: "Bon moment pour une course ou une séance exigeante.", "Équilibré": "Tu absorbes ce que tu fais. Tu peux continuer à construire.", "En charge": "Tu construis : surveille le sommeil et garde tes footings faciles.", "Surchargé": "Trop de fatigue accumulée : allège la semaine avant d'en rajouter." };

export default async function (el, { state, put }) {
  if (!state.has_data) { el.innerHTML = html`${top("Forme", "", tabs(TABS, "forme"))}<div class="grid">${nodata()}</div>`; return; }
  const draw = async () => {
    const d = await api("form?days=" + keep.days), n = d.now, [w, t] = tsbWord(n.tsb), [rw, rt] = ratioWord(n.ratio), days = d.days, wk = d.weeks;
    const zsum = d.zones.reduce((s, z) => s + z.hours, 0), easy = zsum ? (d.zones[0].hours + d.zones[1].hours) / zsum : null, spTot = d.sports.reduce((s, x) => s + x.load, 0);
    el.innerHTML = html`${top("Forme", "", html`${tabs(TABS, "forme")}${seg("days", PERIODS, keep.days)}`)}
    <div class="grid">
      <section class="hero s4"><div><div class="eyebrow">Aujourd'hui</div><div class="big" style="font-size:36px">${w}</div></div><p class="lead">${ADVICE[w] || "Il faut quelques semaines de séances pour juger ta charge."}</p>
        ${tiles([["Forme", f.num(n.ctl), n.ctl_change !== null ? f.signed(n.ctl_change, 1) + " en 4 sem." : "", { help: "Charge moyenne des 6 dernières semaines." }], ["Fatigue", f.num(n.atl), "7 derniers jours"], ["Fraîcheur", f.signed(n.tsb), "forme − fatigue"], ["Semaine / habitude", f.num(n.ratio, 2), rw, { tone: rt, help: `Charge récente rapportée à ton habitude (${n.ratio_source}). De 0,8 à 1,3 : bien dosé.` }], ["Hausse sur 7 jours", f.signed(n.ramp, 1), n.ramp > 6 ? "trop rapide" : "points de forme", { tone: n.ramp > 6 ? "down" : "", help: "Au-delà de 5 à 7 points par semaine, la progression devient difficile à encaisser." }], ["Monotonie", f.num(n.monotony, 1), n.monotony > 2 ? "jours trop semblables" : "jours variés", { tone: n.monotony > 2 ? "warn" : "", help: "Charge moyenne divisée par sa variation. Au-delà de 2, alterne davantage jours durs et jours faciles." }]])}</section>
      ${card("Forme et fatigue", "", html`<div id="c1"></div>`, "s8")}
      ${card("Fraîcheur", "", html`<div id="c2"></div>`, "s6")}
      ${card("Semaine rapportée à l'habitude", "", html`<div id="c3"></div>`, "s6")}
      ${card("Charge par semaine", "", html`<div id="c4"></div>`, "s6")}
      ${card("Répartition de l'intensité", easy !== null ? `${f.pct(easy)} facile · visé ${f.pct(d.easy_target)}` : "", html`<div id="c5"></div>`, "s6")}
      ${card("Temps par zone cardiaque", "course à pied", html`<div class="bars">${d.zones.map((z, i) => html`<div class="br"><span class="n"><i class="dotk" style="background:${ZC[i]}"></i>${z.name} <span class="muted">${z.hi < 900 ? `${Math.round(z.lo)}–${Math.round(z.hi)}` : `> ${Math.round(z.lo)}`} bpm</span></span><span class="v"><em>${f.hm(z.hours * 60)}</em>${f.pct(zsum ? z.hours / zsum : 0)}</span><div class="tr"><i style="width:${zsum ? z.hours / zsum * 100 : 0}%;background:${ZC[i]}"></i></div></div>`)}</div>`, "s6")}
      ${card("Charge par sport", "", html`<div class="bars">${d.sports.map((s, i) => html`<div class="br"><span class="n"><i class="dotk" style="background:${SC[Math.min(i, 5)]}"></i>${s.sport} <span class="muted">${f.plural(s.n, "séance")}</span></span><span class="v"><em>${f.hm(s.hours * 60)}</em>${f.pct(spTot ? s.load / spTot : 0)}</span><div class="tr"><i style="width:${spTot ? s.load / spTot * 100 : 0}%;background:${SC[Math.min(i, 5)]}"></i></div></div>`)}</div>`, "s6")}
    </div>`;
    put();
    const x = days.map(q => q.date), one = v => f.num(v, 1);
    plot($("#c1", el), { x, height: 300, min: 0, yfmt: v => f.num(v), series: [{ name: "Forme (6 semaines)", type: "area", color: "var(--c1)", y: days.map(q => q.ctl), fmt: one }, { name: "Fatigue (7 jours)", type: "line", color: "var(--c2)", y: days.map(q => q.atl), fmt: one }], tip: i => days[i].load ? `charge du jour ${f.num(days[i].load)}` : "repos" });
    const tsb = days.map(q => q.tsb), lo = Math.min(-32, ...tsb), hi = Math.max(12, ...tsb);
    plot($("#c2", el), { x, height: 210, min: lo - 2, max: hi + 4, yfmt: v => f.signed(v).replace("=", "0"), bands: [{ lo: 5, hi: Math.min(25, hi + 4), color: "var(--c3)", label: "frais" }, { lo: -30, hi: -10, color: "var(--c4)", label: "en charge" }, { lo: lo - 2, hi: -30, color: "var(--z5)", label: "surcharge" }].filter(b => b.hi > b.lo), series: [{ name: "Fraîcheur", type: "line", color: "var(--c1)", y: tsb, fmt: v => f.signed(v, 1) }] });
    plot($("#c3", el), { x, height: 210, min: 0, max: Math.max(2, ...days.map(q => Math.min(3, q.acwr || 0))), yfmt: v => f.num(v, 1), bands: [{ lo: 0.8, hi: 1.3, color: "var(--c3)", label: "bien dosé" }], refs: [{ y: 1.5, label: "risque 1,5" }], series: [{ name: "Rapport", type: "line", color: "var(--c1)", y: days.map(q => q.acwr), fmt: v => f.num(v, 2) }] });
    plot($("#c4", el), { x: wk.map(q => q.week), height: 210, yfmt: v => f.num(v), tipx: q => "Semaine du " + f.day(q), series: [{ name: "Charge", type: "bar", color: "var(--c1)", y: wk.map(q => q.load) }], tip: i => `${f.km(wk[i].km)} · ${f.hm(wk[i].hours * 60)} · ${f.plural(wk[i].sessions, "séance")}` });
    const h = k => wk.map(q => q[k] === null ? 0 : q[k] * 100);
    plot($("#c5", el), { x: wk.map(q => q.week), height: 210, bars: "stack", min: 0, max: 100, yfmt: v => f.num(v) + " %", tipx: q => "Semaine du " + f.day(q), refs: [{ y: d.easy_target * 100, label: "visé" }], series: [{ name: "Facile", type: "bar", color: "var(--z2)", y: h("pct_low") }, { name: "Modéré", type: "bar", color: "var(--z4)", y: h("pct_mid") }, { name: "Intense", type: "bar", color: "var(--z5)", y: h("pct_high") }] });
  };
  on(el, { days: q => { keep.days = +q.v; draw(); } });
  await draw();
}
