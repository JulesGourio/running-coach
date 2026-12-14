import { api } from "../api.js";
import { nodata } from "../app.js";
import { calendar, plot } from "../charts.js";
import * as f from "../format.js";
import { map } from "../map.js";
import { $, card, FAMILIES, family, html, on, seg, table, tabs, top } from "../ui.js";
import { TABS } from "./progress.js";

const keep = { period: "6m", sport: "run" }, SC = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"];
const PERIODS = [["1m", "1 mois"], ["3m", "3 mois"], ["6m", "6 mois"], ["1a", "1 an"], ["2a", "2 ans"], ["tout", "Tout"]];

const rec = p => html`<a class="plain" href="#/activites/${p.label_id}"><b>${p.approx ? "≤ " : ""}${f.dur(p.time)}</b><br><span class="muted">${f.pacek(p.time / p.meters * 1000)} · ${f.day(p.date)}</span></a>`;

export default async function (el, { state, put }) {
  if (!state.has_data) { el.innerHTML = html`${top("Progrès", "", tabs(TABS, "progres/volume"))}<div class="grid">${nodata()}</div>`; return; }
  const draw = async () => {
    const d = await api(`volume?period=${keep.period}&sport=${keep.sport}`), head = top("Progrès", "", html`${tabs(TABS, "progres/volume")}${seg("period", PERIODS, keep.period)}`);
    if (d.empty) { el.innerHTML = html`${head}<div class="grid">${nodata()}</div>`; put(); return; }
    const run = keep.sport === "run", n = d.now, pv = d.previous, main = run ? "km" : "hours", unit = run ? "km" : "h", delta = pv && pv[main] ? n[main] / pv[main] - 1 : null, per = d.freq === "W" ? "semaine" : "mois", R = d.records;
    const names = [...new Set(d.bars.flatMap(b => Object.keys(b.values)))], sum = (b, t) => Object.entries(b.values).reduce((s, [k, v]) => s + (t(k) ? v : 0), 0);
    const series = run ? FAMILIES.map(([k, name, color]) => ({ name, color, type: "bar", y: d.bars.map(b => sum(b, q => family(q) === k)) })) : names.sort((a, b) => d.bars.reduce((s, x) => s + (x.values[b] || 0) - (x.values[a] || 0), 0)).slice(0, 5).map((k, i) => ({ name: k, color: SC[i], type: "bar", y: d.bars.map(b => b.values[k] || 0) })).concat(names.length > 5 ? [{ name: "Autres", color: SC[5], type: "bar", y: d.bars.map(b => sum(b, q => names.indexOf(q) >= 5)) }] : []);
    const years = Object.entries(d.years), len = Math.max(...years.map(([, y]) => y.length));
    el.innerHTML = html`${head}<div class="grid">
      <section class="hero s12"><div class="heroTop"><div><div class="eyebrow">${PERIODS.find(q => q[0] === keep.period)[1]} · depuis le ${f.day(d.start)}</div><div class="big">${f.num(n[main])}<small>${unit}</small></div><div class="line" style="margin-top:8px">${delta !== null ? html`<span class="pill ${delta >= 0 ? "up" : "down"}">${delta >= 0 ? "▲" : "▼"} ${f.num(Math.abs(delta) * 100)} %</span><span class="eyebrow">que la période d'avant</span>` : ""}</div></div>${seg("sport", [["run", "Course"], ["all", "Tous les sports"]], keep.sport)}</div>
        <div class="trio"><div><span>Séances</span><b>${f.num(n.sessions)}</b><em>${f.num(n.sessions_week, 1)} par semaine</em></div><div><span>Par semaine</span><b>${run ? f.num(n.km_week, 1) : f.num(n.hours / Math.max(1, (Date.now() - f.D(d.start)) / 6048e5), 1)}</b><em>${unit}</em></div><div><span>${run ? "Allure moyenne" : "Distance"}</span><b>${run ? f.pace(n.pace) : f.num(n.km)}</b><em>${run ? "/km" : "km"}</em></div><div class="hideS"><span>Régularité</span><b>${d.streak}</b><em>${d.streak > 1 ? "semaines d'affilée" : "semaine"}</em></div></div></section>
      ${card(run ? `Kilomètres par ${per}` : `Heures par ${per}`, "selon le type de séance".slice(0, run ? 99 : 0), html`<div id="v1"></div>`, "s12")}
      ${card("12 derniers mois", "plus foncé : plus long", html`<div id="v2"></div>`, "s12")}
      ${run ? card("Records personnels", "dans une sortie", html`${table(["Distance", { r: "Record" }, { r: "Cette année" }], d.prs.map(p => [html`<b>${p.distance}</b>`, rec(p), p.year ? rec(p.year) : "—"]))}<p class="note">${d.coverage.detailed < d.coverage.runs ? `${d.coverage.detailed} sorties sur ${d.coverage.runs} sont lues seconde par seconde. Pour les autres, seule l'allure moyenne est connue : « ≤ » veut dire au moins aussi bon. COROS donne 50 fichiers par jour, la suite arrive à chaque synchronisation.` : "Meilleur passage sur la distance, n'importe où dans une sortie. Les trails ne comptent pas."}</p>`, "s6") : ""}
      <div class="stack s6">${card("Cumul de l'année", "km", html`<div id="v3"></div>`)}
        ${card("Plus grosses doses", "", html`<div class="list">${[["Plus longue sortie", R.longest], ["Meilleure semaine", R.best_week], ["Meilleur mois", R.best_month]].map(([l, x]) => html`<div class="row" style="grid-template-columns:1fr auto"><span class="nm"><b>${l}</b><span>${l === "Meilleur mois" ? f.month(x.date) : f.day(x.date)}</span></span><span class="rv"><b>${f.km(x.km)}</b></span></div>`)}</div>`)}
        ${d.per_year.length > 1 || !run ? card("Année par année", "", table(["Année", { r: "Distance" }, { r: "Séances" }, { r: "Temps" }, { r: "Plus longue" }], d.per_year.map(y => [html`<b>${y.year}</b>`, f.km(y.km, 0), f.num(y.sessions), f.hm(y.hours * 60), f.km(y.longest)]))) : ""}</div>
      ${d.by_sport ? card("Par sport", "", table(["Sport", { r: "Séances" }, { r: "Temps" }, { r: "Distance" }], d.by_sport.sort((a, b) => b.hours - a.hours).map(s => [html`<b>${s.sport}</b>`, f.num(s.n), f.hm(s.hours * 60), s.km ? f.km(s.km, 0) : "—"])), "s6") : ""}
      ${d.tracks.length > 2 ? card("Où tu cours", f.plural(d.tracks.length, "tracé"), html`<div id="v4"></div>`, "s12") : ""}</div>`;
    put();
    plot($("#v1", el), { x: d.bars.map(b => b.period), height: 260, bars: "stack", yfmt: q => f.num(q), xfmt: d.freq === "W" ? f.day : f.month, tipx: q => d.freq === "W" ? "Semaine du " + f.day(q) : f.month(q), series: series.filter(s => s.y.some(q => q > 0)).map(s => ({ ...s, fmt: q => `${f.num(q, 1)} ${unit}` })), tip: i => `total ${f.num(sum(d.bars[i], () => true), 1)} ${unit}` });
    calendar($("#v2", el), d.calendar.start, d.calendar.days, unit);
    const now = new Date().getFullYear();
    plot($("#v3", el), { x: Array.from({ length: len }, (_, i) => f.iso(new Date(2023, 0, 1 + i * 7))), xfmt: q => f.MONTHS[f.D(q).getMonth()], tipx: q => `au ${f.D(q).getDate()} ${f.MONTHS[f.D(q).getMonth()]}`, height: 210, min: 0, yfmt: q => f.num(q), series: years.map(([y, v], i) => ({ name: y, type: "line", color: +y === now ? "var(--c1)" : ["var(--c6)", "var(--c5)", "var(--c3)"][(years.length - 2 - i + 3) % 3], y: Array.from({ length: len }, (_, j) => v[j] ?? null), fmt: q => f.km(q, 0) })) });
    if (d.tracks.length > 2) map($("#v4", el), d.tracks.map(t => ({ pts: t, color: "var(--c1)", opacity: 0.35, width: 2.5 })), { height: 420 });
  };
  on(el, { period: q => { keep.period = q.v; draw(); }, sport: q => { keep.sport = q.v; draw(); } });
  await draw();
}
