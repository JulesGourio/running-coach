import { api } from "../api.js";
import { nodata } from "../app.js";
import * as f from "../format.js";
import { $, avatar, empty, FAMILIES, family, html, on, seg, top } from "../ui.js";

const row = a => html`<a class="row" href="#/activites/${a.label_id}">${avatar(a)}<span class="nm"><b>${a.run ? a.headline || a.name : a.name || a.type}</b><span>${f.dayw(a.date)}${a.run && a.name && a.name !== a.headline ? " · " + a.name : ""}</span></span>
  <span>${a.distance_km ? f.km(a.distance_km) : f.dur(a.duration_s)}</span><span>${a.run && a.avg_pace ? f.pacek(a.avg_pace) : a.distance_km ? f.dur(a.duration_s) : ""}</span><span>${a.avg_hr ? Math.round(a.avg_hr) + " bpm" : ""}</span><span>${a.score !== null && a.score !== undefined ? html`<span class="pill ${a.score >= 7 ? "up" : a.score >= 5 ? "warn" : "down"}" title="Respect du plan, sur 10">${f.num(a.score, 1)}</span>` : ""}</span></a>`;

const keep = { days: 91, sport: "run", fam: "", q: "", n: 40 };
const PERIODS = [[30, "1 mois"], [91, "3 mois"], [182, "6 mois"], [365, "1 an"], [20000, "Tout"]];

export default async function (el, { state, put }) {
  if (!state.has_data) { el.innerHTML = html`${top("Séances")}<div class="grid">${nodata()}</div>`; return; }
  let rows = [];
  const shown = () => rows.filter(a => (!keep.fam || (a.run ? family(a.kind_fr) : "other") === keep.fam) && (!keep.q || `${a.name} ${a.headline} ${a.type}`.toLowerCase().includes(keep.q.toLowerCase())));
  const list = () => {
    const xs = shown(), km = xs.reduce((s, a) => s + (a.distance_km || 0), 0), sec = xs.reduce((s, a) => s + (a.duration_s || 0), 0), runs = xs.filter(a => a.run && a.avg_pace), scored = xs.filter(a => a.score !== null && a.score !== undefined);
    const rk = runs.reduce((s, a) => s + a.distance_km, 0), rs = runs.reduce((s, a) => s + a.distance_km * a.avg_pace, 0);
    const groups = new Map();
    for (const a of xs.slice(0, keep.n)) { const k = f.monday(a.date); groups.has(k) ? groups.get(k).push(a) : groups.set(k, [a]); }
    $("#sum", el).innerHTML = html`<div class="krow"><div><span>Séances</span><b>${f.num(xs.length)}</b></div><div><span>Distance</span><b>${f.km(km, 0)}</b></div><div><span>Temps</span><b>${f.hm(sec / 60)}</b></div>${rk ? html`<div><span>Allure moyenne</span><b>${f.pacek(rs / rk)}</b></div>` : ""}${scored.length ? html`<div><span>Respect du plan</span><b>${f.num(scored.reduce((s, a) => s + a.score, 0) / scored.length, 1)}<small style="font-size:14px;color:var(--mute)"> / 10</small></b></div>` : ""}</div>`;
    $("#list", el).innerHTML = xs.length ? html`${[...groups].map(([k, g]) => html`<section class="card s12"><div class="ch"><h3>Semaine du ${f.day(k)}</h3><span class="aside">${f.km(g.reduce((s, a) => s + (a.distance_km || 0), 0))} · ${f.hm(g.reduce((s, a) => s + (a.duration_s || 0), 0) / 60)}</span></div><div class="list slist">${g.map(row)}</div></section>`)}
      ${xs.length > keep.n ? html`<button class="btn s12" data-act="more">Afficher plus (${xs.length - keep.n})</button>` : ""}` : empty("Aucune séance ici", "Élargis la période ou retire un filtre.");
  };
  const load = async () => { rows = (await api(`activities?days=${keep.days}&sport=${keep.sport}`)).rows; };
  const draw = () => {
    el.innerHTML = html`${top("Séances", "", html`${seg("days", PERIODS, keep.days)}`)}
      <div class="top"><div class="chips">${seg("sport", [["run", "Course"], ["all", "Tous les sports"]], keep.sport)}${keep.sport === "run" ? html`<button class="chip" data-act="fam" data-v="" aria-pressed="${String(!keep.fam)}">Toutes</button>${FAMILIES.filter(x => rows.some(a => family(a.kind_fr) === x[0])).map(([k, n, c]) => html`<button class="chip" data-act="fam" data-v="${k}" aria-pressed="${String(keep.fam === k)}"><i class="dotk" style="background:${c}"></i>${n}</button>`)}` : ""}</div>
        <input type="search" id="q" placeholder="Chercher une séance" aria-label="Chercher une séance" value="${keep.q}" style="max-width:240px;background:var(--card)"></div>
      <div class="grid"><section class="card s12" id="sum"></section><div class="grid s12" id="list"></div></div>`;
    $("#q", el).oninput = e => { keep.q = e.target.value; list(); };
    list();
  };
  const again = async () => { keep.n = 40; await load(); draw(); };
  on(el, { days: d => { keep.days = +d.v; again(); }, sport: d => { keep.sport = d.v; keep.fam = ""; again(); }, fam: d => { keep.fam = d.v; draw(); }, more: () => { keep.n += 60; list(); } });
  await again();
  put();
}
