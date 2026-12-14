import { api, run } from "../api.js";
import { job, refreshState } from "../app.js";
import { plot } from "../charts.js";
import * as f from "../format.js";
import { $, $$, card, confirmBox, dialog, famColor, html, on, tabs, tiles, toast, top } from "../ui.js";
import { session } from "./today.js";
import { TABS, templateForm } from "./plan.js";

const HELP = { course: "Du 1500 m au marathon et au-delà, avec un affûtage avant le jour J.", trail: "Côtes, sorties longues vallonnées et renforcement selon le dénivelé.", foncier: "Surtout de l'endurance, pour construire une base solide.", vma: "Deux séances rapides par semaine sur fond de footings.", maintien: "Un volume stable, sans pression.", reprise: "Alternance marche et course, puis footings de plus en plus longs." };
const TEMPLATES = { footing: "Footing", footing_acc: "Footing + accélérations", vma: "VMA", seuil: "Seuil", allure: "Allure objectif", longue: "Sortie longue", longue_allure: "Longue avec allure", repos: "Repos" };
const DIST = [[5000, "5 km"], [10000, "10 km"], [21097, "Semi"], [42195, "Marathon"]];

const weeksGrid = (v, edit) => html`<div class="pwkw"><div class="pwk"><div class="h"></div>${f.DAYS.map(d => html`<div class="h">${d}</div>`)}<div class="h">km</div>${v.weeks.map((w, i) => html`<div class="n">S${i + 1}<br><span class="muted">${(w.phase || "").split(" ")[0].replace("Développement", "Dévelop.")}</span></div>${w.days.map(d => { const c = d.courses[0]; return html`<${edit ? "button" : "div"} ${edit ? html`type="button" data-day="${d.date}"` : ""} class="${c ? "" : "e"}" title="${f.dayw(d.date)}${c ? " : " + c.text : ""}">${c ? html`<i style="background:${famColor(c.kind)}"></i>${c.name.replace("accélérations", "accél.")}` : ""}</${edit ? "button" : "div"}>`; })}<div class="n">${f.num(w.km)}</div>`)}</div></div>`;

async function openDraft(id, coros, done) {
  const v = await api("drafts/" + id);
  dialog(v.name, html`<p class="lead">${v.overview}</p>${weeksGrid(v, true)}<p class="note">Touche un jour pour changer sa séance.</p><footer><button class="btn dan" id="del">Supprimer</button>${coros ? html`<button class="btn" id="coros">Créer dans COROS</button>` : ""}<button class="btn pri" id="app">Suivre dans l'app</button></footer>`, (box, close) => {
    document.getElementById("dialog").style.width = "min(1080px,calc(100vw - 24px))";
    document.getElementById("dialog").addEventListener("close", e => { e.target.style.width = ""; }, { once: true });
    $("#app", box).onclick = e => run(e.target, async () => { await api(`drafts/${id}/start`, { body: { where: "app" } }); close(); await refreshState(); toast("Plan en place. Bon entraînement !"); location.hash = "#/plan"; });
    const c = $("#coros", box);
    if (c) c.onclick = async () => { close(); if (await confirmBox("Créer ce plan dans COROS ?", "Un nouveau plan sera ajouté à ton compte COROS. Cette création ne se fait qu'une fois : ensuite, tu modifies le plan depuis l'app.", "Créer le plan")) job(() => api(`drafts/${id}/start`, { body: { where: "coros" } }), "Plan créé dans COROS."); };
    $("#del", box).onclick = async () => { close(); if (await confirmBox("Supprimer ce brouillon ?", v.name, "Supprimer")) { await api("drafts/" + id, { method: "DELETE" }); done(); } };
    $$("[data-day]", box).forEach(b => { b.onclick = () => dayBox(id, b.dataset.day, v, () => openDraft(id, coros, done)); });
  });
}
function dayBox(id, day, v, back) {
  const c = v.weeks.flatMap(w => w.days).find(d => d.date === day).courses;
  dialog(f.DAYS_LONG[f.wday(day)] + " " + f.day(day), html`${c.map(session)}<div id="form" class="stack"></div><footer><button class="btn" id="no">Retour</button><button class="btn pri" id="ok">Remplacer</button></footer>`, box => {
    const read = templateForm($("#form", box), TEMPLATES, () => {});
    $("#no", box).onclick = back;
    $("#ok", box).onclick = e => run(e.target, async () => { await api(`drafts/${id}/days/${day}`, { method: "PUT", body: { op: read() } }); await back(); });
  });
}

export default async function (el, { state, put }) {
  const g = await api("generator"), drafts = (await api("plan")).drafts;
  let prog = g.program, days = [...g.run_days];
  const race = () => prog === "course" || prog === "trail";
  el.innerHTML = html`${top("Plan", "", tabs(TABS, "plan/nouveau"))}<div class="grid free">
    <form class="card s5" id="q"><div class="ch"><h2>Que veux-tu faire ?</h2></div><div class="chips" id="progs"></div><p class="note" id="help"></p><div class="f two" id="race"></div><div class="f two" id="rest"></div>
      <div class="fl">Jours disponibles<div class="chips" id="days"></div></div><label class="fl">Nom du plan (facultatif)<input name="name" maxlength="80"></label></form>
    <div class="stack s7"><section class="card"><div class="ch"><h2>Aperçu</h2><button class="btn pri" data-act="save" disabled>Enregistrer le brouillon</button></div><div id="view"><p class="note">Calcul en cours…</p></div></section>
      ${drafts.length ? card("Mes brouillons", "", html`<div class="list">${drafts.map(x => html`<button type="button" class="row" style="grid-template-columns:1fr auto" data-act="open" data-id="${x.id}"><span class="nm"><b>${x.name}</b><span>${x.program} · ${x.weeks} semaines, du ${f.day(x.start)} au ${f.day(x.end)}</span></span><span class="pill">${x.status}</span></button>`)}</div>`) : ""}</div></div>`;
  const form = $("#q", el);
  const params = () => {
    const v = k => form[k]?.value ?? "", time = f.secs(v("time"));
    if (time !== null && time !== time) throw new Error("Écris le temps visé comme 45:00 ou 1:42:00.");
    return { program: prog, date: v("date"), weeks: +v("weeks"), distance_m: race() ? +v("km") * 1000 : g.distance_m, ascent_m: prog === "trail" ? +v("ascent") : 0, goal: v("goal"), goal_time: time, run_days: days, long_day: +v("long"), quality: +v("quality"), start_km: +v("start"), peak_km: +v("peak") || null, vma_kmh: +v("vma") || null, name: v("name") };
  };
  let t, n = 0;
  const look = () => { clearTimeout(t); t = setTimeout(async () => {
    const k = ++n, box = $("#view", el), save = $("[data-act=save]", el);
    save.disabled = true;
    try {
      const v = await api("drafts", { body: { params: params() } });
      if (k !== n) return;
      box.innerHTML = html`<p class="lead" style="margin-bottom:12px">${v.overview}</p>${tiles([["Début", f.day(v.start)], ["Semaines", v.weeks.length], ["Total", f.km(v.weeks.reduce((s, w) => s + w.km, 0), 0)], ["Semaine la plus longue", f.km(Math.max(...v.weeks.map(w => w.km)), 0)]], 4)}<div id="vc" style="margin:14px 0"></div>${weeksGrid(v)}`;
      plot($("#vc", el), { x: v.weeks.map((_, i) => "S" + (i + 1)), xfmt: x => x, height: 150, yfmt: q => f.num(q), table: false, series: [{ name: "Kilomètres", type: "bar", color: "var(--c1)", y: v.weeks.map(w => w.km), fmt: q => f.km(q, 0) }], tip: i => v.weeks[i].phase });
      save.disabled = false;
    } catch (e) { if (k === n) box.innerHTML = html`<p class="err">${e.message}</p>`; }
  }, 350); };
  const fields = () => {
    const w = race(), old = k => form[k]?.value;
    $("#progs", el).innerHTML = html`${Object.entries(g.programs).map(([k, l]) => html`<button type="button" class="chip" data-act="prog" data-v="${k}" aria-pressed="${String(k === prog)}">${l}</button>`)}`;
    $("#help", el).textContent = HELP[prog] || "";
    const km = old("km") ?? g.distance_m / 1000;
    $("#race", el).innerHTML = html`${w ? html`<label class="w">Nom de la course<input name="goal" value="${old("goal") ?? g.goal}" maxlength="60"></label><label>Distance (km)<input name="km" type="number" min="0.4" max="400" step="any" value="${km}" list="dist"><datalist id="dist">${DIST.map(([m, l]) => html`<option value="${m / 1000}">${l}</option>`)}</datalist></label>${prog === "trail" ? html`<label>Dénivelé + (m)<input name="ascent" type="number" min="0" max="30000" step="50" value="${old("ascent") ?? (g.ascent_m || 800)}"></label>` : ""}<label>Temps visé<input name="time" placeholder="1:42:00" value="${old("time") ?? (g.goal_time ? f.dur(g.goal_time) : "")}"><small>Vide : ton niveau actuel.</small></label>` : ""}
      <label>${w ? "Date de la course" : "Date de fin"}<input name="date" type="date" value="${old("date") ?? g.date}" min="${f.addDays(f.today(), 14)}"></label><label>Semaines<input name="weeks" type="number" min="3" max="30" value="${old("weeks") ?? g.weeks}"></label>`;
    const grow = !["maintien", "reprise"].includes(prog);
    $("#rest", el).innerHTML = html`<label>Volume de départ (km/sem.)<input name="start" type="number" min="5" max="200" value="${old("start") ?? g.start_km}"><small>${g.usual_km ? `Tu cours environ ${f.num(g.usual_km)} km par semaine.` : ""}</small></label>${grow ? html`<label>Volume maximal (km/sem.)<input name="peak" type="number" min="5" max="250" value="${old("peak") ?? g.peak_km}"></label>` : ""}<label>Séances de qualité par semaine<select name="quality">${[0, 1, 2, 3].map(q => html`<option ${q === +(old("quality") ?? g.quality) ? html`selected` : ""}>${q}</option>`)}</select></label><label>Sortie longue le<select name="long">${g.weekdays.map((d, i) => html`<option value="${i}" ${i === +(old("long") ?? g.long_day) ? html`selected` : ""}>${d}</option>`)}</select></label><label>VMA (km/h)<input name="vma" type="number" min="6" max="26" step="0.1" value="${old("vma") ?? g.vma_kmh}"></label>`;
    $("#days", el).innerHTML = html`${g.weekdays.map((d, i) => html`<button type="button" class="chip" data-act="day" data-v="${i}" aria-pressed="${String(days.includes(i))}">${d.slice(0, 3)}</button>`)}`;
  };
  fields();
  form.oninput = look;
  form.onsubmit = e => e.preventDefault();
  const reload = async () => { (await import("../app.js")).show(); };
  on(el, {
    prog: q => { prog = q.v; fields(); look(); }, day: q => { const i = +q.v; days = days.includes(i) ? days.filter(x => x !== i) : [...days, i].sort(); fields(); look(); },
    save: (q, b) => run(b, async () => { const r = await api("drafts", { body: { params: params(), keep: true } }); await reload(); await openDraft(r.id, state.coros, reload); }),
    open: (q, b) => run(b, () => openDraft(q.id, state.coros, reload)),
  });
  put(); look();
}
