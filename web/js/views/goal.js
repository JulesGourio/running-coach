import { api, run } from "../api.js";
import { refreshState, show } from "../app.js";
import { plot, TIME_STEPS } from "../charts.js";
import * as f from "../format.js";
import { $, card, confirmBox, dialog, html, icon, on, tabs, toast, top } from "../ui.js";
import { aimBox, proposed } from "./aim.js";
import { targetBox } from "./editor.js";

export const TABS = [["objectif", "Mon objectif"], ["objectif/course", "Allures du jour J"]];
const opt = (v, l, cur) => html`<option value="${v}" ${String(v) === String(cur ?? "") ? html`selected` : ""}>${l}</option>`;
const HELP = { course: "", trail: "100 m de montée comptent comme 1 km de plat dans les estimations.", volume: "Moyenne des quatre dernières semaines complètes.", regularite: "Nombre de sorties par semaine.", vma: "VMA d'entraînement, en km/h." };

export function goalBox(d, g, done) {
  let kind = g?.kind || "course", t, n = 0, aim = g?.target_s || null, ok = true;
  dialog(g ? "Modifier l'objectif" : "Nouvel objectif", html`<form class="stack"><label class="fl">Type<select name="kind">${Object.entries(d.kinds).map(([k, l]) => opt(k, l, kind))}</select><small id="gh"></small></label><div class="f two" id="gf"></div><div class="step" id="say" hidden><h3>Temps visé (facultatif)</h3><div id="ga"></div></div><label class="check fl" ${d.goals.some(x => x.id !== g?.id && !x.past) ? "" : html`hidden`}><input type="checkbox" name="primary" ${!g || g.primary ? html`checked` : ""}>Objectif principal : c'est lui que suivent les prédictions et le plan</label><p class="err" id="ge"></p><footer>${g ? html`<button type="button" class="btn dan" id="del" style="margin-right:auto">Supprimer</button>` : ""}<button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Enregistrer</button></footer></form>`, (box, close) => {
    const q = $("form", box), race = () => kind === "course" || kind === "trail";
    // the athlete sees what the app thinks while choosing a time
    const say = () => { clearTimeout(t); t = setTimeout(async () => {
      const k = ++n, p = $("#say", box), m = race() ? +q.km.value * 1000 : 0;
      p.hidden = !(m >= 400) || g?.past;
      if (p.hidden) return;
      const r = await api(`estimate?distance_m=${m}&ascent_m=${+(q.ascent?.value || 0)}${q.date.value ? "&day=" + q.date.value : ""}`).catch(() => ({}));
      if (k === n) aimBox($("#ga", box), { ...r, meters: m, value: aim }, (v, valid) => { ok = valid; if (valid) aim = v; });
    }, 250); };
    const draw = () => {
      kind = q.kind.value;
      $("#gh", box).textContent = HELP[kind];
      $("#gf", box).innerHTML = html`${race() ? html`<label>Distance (km)<input name="km" type="number" step="any" min="0.4" max="400" required list="kms" value="${g?.distance_m ? g.distance_m / 1000 : ""}"><datalist id="kms"><option value="5">5 km</option><option value="10">10 km</option><option value="21.097">Semi</option><option value="42.195">Marathon</option></datalist></label><label>Date<input name="date" type="date" required value="${g?.date || ""}"></label>${kind === "trail" ? html`<label class="w">Dénivelé positif (m)<input name="ascent" type="number" min="0" max="30000" value="${g?.ascent_m || ""}"></label>` : ""}<label class="w">Nom<input name="label" maxlength="80" value="${g?.label || ""}" placeholder="Semi de ma ville"></label>${g?.past ? html`<label class="w">Résultat officiel<input name="result" value="${g.result_s ? f.dur(g.result_s) : ""}"></label>` : ""}`
        : html`<label>Objectif (${d.units[kind]})<input name="value" type="number" step="any" required value="${g?.value ?? ""}"></label><label>Nom<input name="label" maxlength="80" value="${g?.label || ""}" placeholder="${d.kinds[kind]}"></label>`}`;
      say();
    };
    draw(); q.kind.onchange = draw; q.addEventListener("input", e => { if (["km", "ascent", "date"].includes(e.target.name)) say(); });
    q.onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => {
      try {
        if (race() && !ok) throw new Error(f.AIM_HELP);
        const m = race() ? Math.round(+q.km.value * 1000) : 0, res = q.result ? f.aim(q.result.value, m) : g?.result_s ?? null;
        if (res !== res) throw new Error(f.AIM_HELP);
        const b = { kind, label: q.label.value, primary: q.primary.checked, ...(g ? { id: g.id } : {}) };
        await api("goals", { body: race() ? { ...b, date: q.date.value, distance_m: m, ascent_m: +(q.ascent?.value || 0), target_s: aim, result_s: res } : { ...b, value: +q.value.value } });
        close(); toast("Objectif enregistré."); done();
      } catch (x) { $("#ge", box).textContent = x.message; }
    }); };
    if (g) $("#del", box).onclick = async () => { close(); if (await confirmBox("Supprimer cet objectif ?", g.label, "Supprimer")) { await api("goals/" + g.id, { method: "DELETE" }); done(); } };
  });
}

const pace = (t, m) => Math.round(t / m * 1000);
// Does the plan in progress still lead to this race, in this time?
function planNote(d, g) {
  const p = d.plan_race;
  if (!p) return d.plan ? "" : html`<section class="card"><div class="ch"><div><h2>Pas encore de plan pour cette course</h2><p class="note">Il partira de ton volume actuel, de tes jours et de ce temps visé.</p></div><a class="btn pri" href="#/plan/nouveau">Créer mon plan</a></div></section>`;
  if (p.date !== g.date || Math.abs(p.distance_m / g.distance_m - 1) > 0.03) return html`<section class="card"><div class="ch"><div><h2>Ton plan mène à une autre course</h2><p class="note">${f.distance(p.distance_m)} le ${f.day(p.date)}.</p></div><a class="btn" href="#/plan/nouveau">Refaire le plan</a></div></section>`;
  return g.target_s && pace(g.target_s, g.distance_m) !== Math.round(p.pace) ? html`<section class="card" style="border-color:var(--accent)"><div class="ch"><div><h2>Ton plan est écrit pour ${f.dur(p.time_s)}</h2><p class="note">Adapte les séances à allure course à ton nouveau temps.</p></div><button class="btn pri" data-act="adapt">Adapter à ${f.dur(g.target_s)}</button></div></section>` : "";
}

export default async function (el, { put }) {
  const d = await api("goals"), g = d.goal, again = async () => { await refreshState(); show(); }, main = d.goals.find(x => x.main);
  const others = d.goals.filter(x => !x.main && !x.past), past = d.goals.filter(x => x.past).sort((a, b) => b.date.localeCompare(a.date)), tr = d.track.filter(t => t.estimate);
  const line = x => html`<button type="button" class="row" style="grid-template-columns:1fr auto" data-act="edit" data-id="${x.id}"><span class="nm"><b>${x.label}</b><span>${x.kind_fr}${x.is_race ? ` · ${f.distance(x.distance_m)} · ${f.day(x.date)}` : ""}</span></span><span class="rv">${x.past ? html`<b>${f.dur(x.time_s)}</b>${x.target_s ? html`<span>${x.time_s && x.time_s <= x.target_s ? "objectif atteint" : `visé ${f.dur(x.target_s)}`}</span>` : ""}` : x.progress ? html`<b>${f.num(x.progress.now, 1)} / ${f.num(x.progress.target, x.progress.target % 1 ? 1 : 0)}</b><span>${x.progress.unit}</span>` : x.target_s ? html`<b>${f.dur(x.target_s)}</b><span>visé</span>` : ""}</span></button>`;
  const add = html`<button class="btn" data-act="add">${icon("plus")}Nouvel objectif</button>`, lists = html`${others.length ? card("Autres objectifs", "", html`<div class="list">${others.map(line)}</div>`) : ""}${past.length ? card("Courses passées", "", html`<div class="list">${past.map(line)}</div>`) : ""}`;
  const how = { "VMA d'entraînement": "Ta vitesse à l'entraînement", "Allure seuil": "Ton allure au seuil", COROS: "La prédiction de COROS" };
  el.innerHTML = html`${top("Objectif", "", html`${g?.is_race ? tabs(TABS, "objectif") : ""}${g ? add : ""}`)}
    ${!g ? html`<div class="stack"><section class="card empty"><h2>Qu'est-ce que tu prépares ?</h2><p class="lead">Donne une course et sa date. L'app calcule ce que tu peux viser, puis écrit le plan qui y mène.</p><div class="acts"><button class="btn pri" data-act="add">Choisir un objectif</button></div></section>${lists}</div>`
      : !g.is_race ? html`<div class="stack"><section class="card"><div class="ch"><h2>${g.label}</h2><button class="btn" data-act="edit" data-id="${g.id}">Modifier</button></div><div class="big">${f.num(g.progress?.now, g.kind === "volume" ? 0 : 1)}<small>/ ${f.num(g.progress?.target, g.progress?.target % 1 ? 1 : 0)} ${g.progress?.unit}</small></div><div class="bar2"><i style="width:${Math.min(100, (g.progress?.ratio || 0) * 100)}%"></i></div></section>${lists}</div>`
      : html`<div class="two-col"><div class="stack"><section class="card" style="gap:22px"><div class="ch"><div><h2 style="font-size:22px;letter-spacing:-.025em">${g.label}</h2><p class="lead">${f.distance(g.distance_m)}${g.ascent_m ? ` · ${f.num(g.ascent_m)} m D+` : ""} · ${f.dayw(g.date)} · dans ${f.plural(g.days_left, "jour")}</p></div><button class="btn" data-act="edit" data-id="${g.id}">Changer la course</button></div>
            <div class="step" style="border-top:1px solid var(--line);padding-top:18px"><h3>Ton temps visé</h3><div id="aim"></div><div class="acts"><button class="btn pri" data-act="save" id="save"></button>${g.target_s ? html`<button class="btn" data-act="none">Sans temps visé</button>` : ""}</div></div></section>
          ${planNote(d, g)}
          ${tr.length > 1 ? card("Semaine après semaine", "", html`<div id="g1"></div>`) : ""}${lists}</div>
        <div class="stack">${card("D'où vient l'estimation", "", html`<div class="pairs">${Object.entries(d.methods).map(([k, t]) => html`<div><span>${how[k] || k}</span><b>${f.dur(t)}</b></div>`)}</div><p class="note">L'app retient la valeur du milieu. ${d.correction > 0.003 ? `Elle ajoute ${f.num(d.correction * 100, 1)} % à ses calculs car ton volume est encore court pour cette distance.` : ""} <a class="link" href="#/sources">Comprendre les chiffres</a></p>`)}
          ${card("Ce qui te fera progresser", "", html`<div class="pairs"><div><span>Volume par semaine</span><b>${f.km(d.week_km, 0)}</b></div>${d.longest ? html`<div><span>Plus longue sortie (2 mois)</span><b>${f.km(d.longest.km, 0)}</b></div>` : ""}</div><p class="note">Pour ${g.distance_m > 15000 ? "tenir la distance" : "gagner du temps"}, ce sont les deux chiffres à faire monter en premier, doucement.</p>`)}</div></div>`}`;
  let get = () => null;
  if (g?.is_race) {
    const b = $("#save", el);
    get = aimBox($("#aim", el), { meters: g.distance_m, estimate: g.estimate, projection: g.projection, odds: g.odds, value: g.target_s || proposed({ meters: g.distance_m, estimate: g.estimate, projection: g.projection }) }, (t, ok) => { b.disabled = !ok || !t || t === g.target_s; b.textContent = !t || !ok ? "Enregistrer" : t === g.target_s ? "C'est ton objectif" : `Viser ${f.dur(t)}`; });
  }
  put();
  if (g?.is_race && tr.length > 1) plot($("#g1", el), { x: tr.map(t => t.week), height: 200, invert: true, yfmt: f.dur, steps: TIME_STEPS, tipx: x => "Semaine du " + f.day(x), refs: g.target_s ? [{ y: g.target_s, label: "visé " + f.dur(g.target_s) }] : [], series: [{ name: "Ton niveau", type: "area", color: "var(--c1)", y: tr.map(t => t.estimate) }, { name: "Projection au jour J", type: "line", dash: true, color: "var(--c2)", y: tr.map(t => t.projected) }] });
  const adapt = t => targetBox(t, again).catch(e => toast(e.message, true));
  const save = (b, t) => run(b, async () => {
    await api("goals", { body: { id: g.id, kind: g.kind, label: g.label, primary: g.primary, date: g.date, distance_m: g.distance_m, ascent_m: g.ascent_m || 0, target_s: t } });
    toast(t ? `Objectif : ${f.dur(t)}.` : "Temps visé retiré.");
    await again();
    if (t && d.plan_race?.date === g.date && pace(t, g.distance_m) !== Math.round(d.plan_race.pace)) await adapt(t);
  });
  on(el, { adapt: () => adapt(g.target_s), save: (x, b) => save(b, get()), none: (x, b) => save(b, null), add: () => goalBox(d, null, again), edit: x => goalBox(d, d.goals.find(q => q.id === x.id) || main, again) });
  if (location.hash.includes("?nouveau")) goalBox(d, null, async () => { location.hash = "#/objectif"; await refreshState(); });
}
