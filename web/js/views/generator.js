// A new plan, in one page: what for, in what time, on which days. The calendar on the right follows each choice.
import { api, run } from "../api.js";
import { job, refreshState } from "../app.js";
import * as f from "../format.js";
import { $, card, confirmBox, dragDays, html, on, tabs, toast, top } from "../ui.js";
import { aimBox } from "./aim.js";
import { editor, later, move } from "./editor.js";
import { cell, road, TABS } from "./plan.js";

const PROGRAMS = { course: "Une course", trail: "Un trail", foncier: "Mon endurance", vma: "Ma vitesse", maintien: "Garder la forme", reprise: "Reprendre" };
const HELP = { foncier: "Surtout des footings et une sortie longue, pour une base solide.", vma: "Deux séances rapides par semaine sur fond de footings.", maintien: "Un volume stable, sans pression.", reprise: "Alternance marche et course, puis footings de plus en plus longs." };
const DIST = [[5000, "5 km"], [10000, "10 km"], [21097, "Semi"], [42195, "Marathon"]];

const shape = v => v.weeks.map((w, i) => ({ ...w, no: i + 1, end: f.addDays(w.start, 6), planned_km: w.days.flatMap(d => d.courses).filter(c => !c.race).reduce((s, c) => s + c.km, 0), days: w.days.map(d => ({ date: d.date, planned: d.courses, done: [], status: "", editable: true })) }));
const calendar = (v, edit) => { const ws = shape(v); return html`${road(ws, -1)}<div class="weeks mini"><div class="week dayrow" aria-hidden="true"><span></span>${f.DAYS.map(x => html`<span>${x}</span>`)}</div>${ws.map(w => html`<section class="week" data-week="${w.start}"><div class="wh"><b>S${w.no}</b><span>${f.dm(w.start)}</span><em>${f.km(w.planned_km, 0)}</em></div>${w.days.map(x => cell(x, { edit, mini: true }))}</section>`)}</div>`; };

// A saved draft, as the panel of a session sees it.
function draftSource(id, v) {
  const all = v.weeks.flatMap(w => w.days), race = d => d.courses.some(c => c.race);
  return {
    kept: (r, text, done) => { toast(text); return done(); }, send: (day, op, keep) => api(`drafts/${id}/days/${day}`, { method: "PUT", body: { op, keep } }),
    load: async day => ({ courses: all.find(d => d.date === day).courses, templates: v.templates, swaps: all.filter(d => d.date !== day && !race(d) && Math.abs(f.D(d.date) - f.D(day)) <= 7.5 * 864e5).map(d => ({ date: d.date, free: !d.courses.length, what: d.courses.map(c => c.name).join(" + ") })) }),
  };
}

export default async function (el, { state, put }) {
  const [g, pl] = await Promise.all([api("generator"), api("plan")]), drafts = pl.drafts, running = pl.plan && !pl.plan.over;
  let prog = g.program, days = [...g.run_days], meters = g.distance_m, other = !DIST.some(([m]) => Math.abs(m - meters) < 150), aim = g.goal_time || null, aimOk = true, draft = null;
  const race = () => prog === "course" || prog === "trail", touched = new Set();
  el.innerHTML = html`${top("Nouveau plan", "", tabs(TABS, "plan/nouveau"))}<div class="maker"><div class="stack" id="left"></div><div class="stack" id="right"></div></div>`;
  const left = $("#left", el), right = $("#right", el);
  let form, t, n = 0;

  const launch = async (where, b) => run(b, async () => {
    if (running && !await confirmBox("Remplacer ton plan en cours ?", `${pl.plan.name} s'arrête et celui-ci prend sa place. Tes séances courues ne changent pas.`, "Remplacer")) return;
    if (where === "coros" && !await confirmBox("Créer ce plan sur COROS ?", "Il s'ajoute à ton compte COROS et arrive sur ta montre. Tu pourras le modifier ici ensuite.", "Créer le plan")) return;
    const id = draft?.id || (await api("drafts", { body: { params: params(), keep: true } })).id;
    if (where === "coros") { await job(() => api(`drafts/${id}/start`, { body: { where } }), "Plan créé sur COROS."); location.hash = "#/plan"; return; }
    await api(`drafts/${id}/start`, { body: { where } });
    await refreshState(); toast("C'est parti. Bon entraînement !"); location.hash = "#/plan";
  });
  const head = (v, title) => html`<section class="card"><div class="ch"><h2 style="font-size:19px;letter-spacing:-.02em">${title}</h2><div class="acts">${state.coros ? html`<button class="btn" data-act="coros">Sur ma montre COROS</button>` : ""}<button class="btn pri" data-act="start">Commencer ce plan</button></div></div><p class="lead">${v.overview}</p></section>`;

  const params = () => {
    const q = k => form[k]?.value ?? "";
    if (race() && !aimOk) throw new Error(f.AIM_HELP);
    return { program: prog, date: q("date"), weeks: +q("weeks"), distance_m: race() ? meters : g.distance_m, ascent_m: prog === "trail" ? +q("ascent") : 0, goal: q("goal"), goal_time: race() ? aim : null, run_days: days, long_day: +q("long"), quality: +q("quality"), start_km: +q("start"), peak_km: +q("peak") || null, vma_kmh: +q("vma") || null, name: q("name") };
  };
  const look = () => { clearTimeout(t); t = setTimeout(async () => {
    const k = ++n;
    try {
      const v = await api("drafts", { body: { params: params() } });
      if (k !== n || draft) return;
      right.innerHTML = html`${head(v, v.name)}<section class="card"><div class="ch"><h2>Semaine par semaine</h2><button class="btn sm" data-act="edit">Changer des séances</button></div>${calendar(v, false)}</section>`;
    } catch (e) { if (k === n && !draft) right.innerHTML = html`<section class="card"><p class="err">${e.message}</p></section>`; }
  }, 350); };
  // with more days, the plan can carry more; what the athlete typed is kept
  const refit = () => {
    const weeks = +form.weeks.value || g.weeks, start = +form.start.value || g.start_km;
    if (!touched.has("peak") && form.peak) form.peak.value = Math.round(Math.min(start * Math.min(1.7, 1 + 0.045 * weeks), Math.max(start * 1.2, 14 * days.length)));
    if (!touched.has("quality")) form.quality.value = days.length >= 4 ? 2 : 1;
    form.long.innerHTML = html`${days.map(i => html`<option value="${i}">${f.DAYS_LONG[i]}</option>`)}`;
    form.long.value = days.includes(long) ? long : days.at(-1) ?? "";
  };
  let long = g.long_day, en = 0;
  // the time, with what the app thinks of it for that distance and that day
  const time = later(async () => {
    const box = $("#aim", left), k = ++en;
    if (!box || !race()) return;
    const asc = prog === "trail" ? +form.ascent?.value || 0 : 0, r = await api(`estimate?distance_m=${meters}&ascent_m=${asc}${form.date.value ? "&day=" + form.date.value : ""}`).catch(() => ({}));
    if (k !== en) return;
    aimBox(box, { ...r, meters: meters, value: aimOk ? aim : null }, (v, ok) => { const moved = v !== aim || ok !== aimOk; aim = ok ? v : aim; aimOk = ok; if (moved) look(); });
  }, 250);
  const fields = () => {
    const old = k => form?.[k]?.value, w = race(), grow = !["maintien", "reprise"].includes(prog), keep = { date: old("date") ?? g.date, weeks: old("weeks") ?? g.weeks, start: old("start") ?? g.start_km, peak: old("peak") ?? g.peak_km, quality: old("quality") ?? g.quality, vma: old("vma") ?? g.vma_kmh, goal: old("goal") ?? g.goal, ascent: old("ascent") ?? (g.ascent_m || 800), name: old("name") ?? "" };
    left.innerHTML = html`<form class="card" id="q">
      <div class="step"><h3>Ce que tu prépares</h3><div class="chips">${Object.keys(g.programs).map(k => html`<button type="button" class="chip" data-act="prog" data-v="${k}" aria-pressed="${String(k === prog)}">${PROGRAMS[k] || g.programs[k]}</button>`)}</div>${HELP[prog] ? html`<p class="note">${HELP[prog]}</p>` : ""}
        ${w ? html`<div class="chips">${DIST.map(([m, l]) => html`<button type="button" class="chip" data-act="dist" data-v="${m}" aria-pressed="${String(!other && Math.abs(m - meters) < 150)}">${l}</button>`)}<button type="button" class="chip" data-act="dist" data-v="" aria-pressed="${String(other)}">Autre</button></div>` : ""}
        <div class="f two">${w && other ? html`<label>Distance (km)<input name="km" type="number" min="0.4" max="400" step="any" value="${meters / 1000}"></label>` : ""}${prog === "trail" ? html`<label>Dénivelé + (m)<input name="ascent" type="number" min="0" max="30000" step="50" value="${keep.ascent}"></label>` : ""}<label>${w ? "Date de la course" : "Jusqu'au"}<input name="date" type="date" value="${keep.date}" min="${f.addDays(f.today(), 14)}"></label>${w ? html`<label>Nom<input name="goal" value="${keep.goal}" maxlength="60"></label>` : ""}</div></div>
      ${w ? html`<div class="step"><h3>Ton temps visé</h3><div id="aim"></div></div>` : ""}
      <div class="step"><h3>Tes jours de course</h3><div class="chips">${f.DAYS_LONG.map((d, i) => html`<button type="button" class="chip" data-act="day" data-v="${i}" aria-pressed="${String(days.includes(i))}">${d.slice(0, 3)}</button>`)}</div><label class="fl">Sortie longue le<select name="long"></select></label></div>
      <div class="step"><h3>Ton volume</h3><p class="note">${g.usual_km ? `Tu cours environ ${f.num(g.usual_km)} km par semaine en ce moment.` : "Pars de ce que tu cours vraiment en ce moment."}</p><div class="f two"><label>Au départ (km/sem.)<input name="start" type="number" min="5" max="200" value="${keep.start}"></label>${grow ? html`<label>Au plus fort (km/sem.)<input name="peak" type="number" min="5" max="250" value="${keep.peak}"></label>` : ""}</div></div>
      <details class="step" ${touched.has("weeks") || touched.has("vma") ? html`open` : ""}><summary><b>Réglages avancés</b></summary><div class="f two" style="margin-top:12px"><label>Semaines<input name="weeks" type="number" min="3" max="30" value="${keep.weeks}"></label><label>Séances rapides par semaine<select name="quality">${[0, 1, 2, 3].map(x => html`<option ${x === +keep.quality ? html`selected` : ""}>${x}</option>`)}</select></label><label>VMA (km/h)<input name="vma" type="number" min="6" max="26" step="0.1" value="${keep.vma}"></label><label>Nom du plan<input name="name" maxlength="80" value="${keep.name}"></label></div></details></form>
      ${drafts.length ? card("Plans enregistrés", "", html`<div class="list">${drafts.map(x => html`<button type="button" class="row" style="grid-template-columns:1fr auto" data-act="draft" data-id="${x.id}"><span class="nm"><b>${x.name}</b><span>${f.plural(x.weeks, "semaine")}, du ${f.day(x.start)} au ${f.day(x.end)}</span></span>${x.status === "brouillon" ? "" : html`<span class="pill">${x.status}</span>`}</button>`)}</div>`) : ""}`;
    form = $("#q", left);
    form.onsubmit = e => e.preventDefault();
    form.oninput = e => {
      const k = e.target.name;
      if (!k || k === "aim" || e.target.type === "range") return;
      touched.add(k);
      if (k === "km") { meters = +e.target.value * 1000; aim = null; }
      if (k === "long") long = +e.target.value;
      if (k === "date" && !touched.has("weeks") && e.target.value) form.weeks.value = Math.max(3, Math.min(race() ? 16 : 12, Math.round((f.D(f.monday(e.target.value)) - f.D(f.monday(f.today()))) / 6048e5) + 1));
      if (["weeks", "start", "date"].includes(k)) refit();
      if (["km", "date", "ascent"].includes(k)) time();
      look();
    };
    refit(); time();
  };

  const openDraft = async id => {
    const v = await api("drafts/" + id);
    draft = { id, v };
    left.innerHTML = html`<section class="card"><h2 style="font-size:17px">${v.name}</h2><p class="lead">Glisse une séance sur un autre jour, touche-la pour la changer, ou ajoute-en une sur un jour libre.</p><div class="list"><button class="btn" data-act="back">Revenir aux réglages</button></div><div><button class="btn dan" data-act="del">Supprimer ce plan</button></div></section>`;
    right.innerHTML = html`${head(v, v.name)}<section class="card">${calendar(v, true)}</section>`;
  };
  const again = () => openDraft(draft.id);
  on(el, {
    prog: q => { prog = q.v; fields(); look(); },
    dist: q => { other = !q.v; if (q.v && +q.v !== meters) { meters = +q.v; aim = Math.abs(meters - g.distance_m) < 150 ? g.goal_time || null : null; aimOk = true; } if (form.goal && DIST.some(([, l]) => l === form.goal.value || /^(Semi-marathon|Marathon|\d+ km)$/.test(form.goal.value))) form.goal.value = q.v ? (+q.v === 21097 ? "Semi-marathon" : DIST.find(([m]) => m === +q.v)[1]) : ""; fields(); look(); },
    day: (q, b) => { const i = +q.v; days = days.includes(i) ? days.filter(x => x !== i) : [...days, i].sort(); b.setAttribute("aria-pressed", days.includes(i)); refit(); look(); },
    start: (q, b) => launch("app", b), coros: (q, b) => launch("coros", b),
    edit: (q, b) => run(b, async () => { const r = await api("drafts", { body: { params: params(), keep: true } }); await openDraft(r.id); scrollTo(0, 0); }),
    draft: (q, b) => run(b, async () => { await openDraft(q.id); scrollTo(0, 0); }), back: () => { draft = null; fields(); look(); },
    del: async () => { if (await confirmBox("Supprimer ce plan enregistré ?", draft.v.name, "Supprimer")) { await api("drafts/" + draft.id, { method: "DELETE" }); (await import("../app.js")).show(); } },
    goto: q => $(`[data-week="${q.v}"]`, el)?.scrollIntoView({ behavior: "smooth", block: "center" }),
    open: (q, b) => run(b, () => { const v = draft?.v, c = v?.weeks.flatMap(w => w.days).find(x => x.date === q.day)?.courses[+q.i]; if (!draft) return toast("Clique d'abord sur « Changer des séances »."); return editor(draftSource(draft.id, v), q.day, +q.i, again, { view: c, locked: c?.race }); }),
    add: (q, b) => run(b, () => editor(draftSource(draft.id, draft.v), q.day, null, again)),
  });
  dragDays(right, (day, i, to) => draft && move(draftSource(draft.id, draft.v), day, i, to, again));
  fields(); put(); look();
}
