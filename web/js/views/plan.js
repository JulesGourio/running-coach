import { api, run } from "../api.js";
import { job, refreshState } from "../app.js";
import * as f from "../format.js";
import { $, card, confirmBox, dialog, dragDays, famVar, html, icon, on, profile, seg, tabs, toast, top } from "../ui.js";
import { daysBox, editor, kept, later, move, planSource } from "./editor.js";
import { freeBox } from "./free.js";

export const TABS = [["plan", "Mon plan"], ["plan/nouveau", "Nouveau plan"], ["plan/seances", "Séances types"]];

// The kind is a color and the distance is written below: what is left is what makes the session.
const short = n => n.replace(/^COURSE - /, "").replace(/^Sortie longue [\d,.]+ km dont /, "Longue, ").replace(/ en allure$/, " à allure course").replace(/^Sortie longue.*/, "Sortie longue").replace(/^(VMA) (courte|longue) /, "$1 ").replace(/^Allure .*?(?=\d+ ×)/, "Allure course ").replace(/^Footing [\d,.]+ km( \+ accélérations)?/, (m, a) => a ? "Footing + accélérations" : "Footing");
// One day of the calendar, for the plan and for the preview of a new one. `o`: { today, edit }
export function cell(x, o = {}) {
  const ran = (x.done || []).filter(a => a.run), other = (x.done || []).filter(a => !a.run), free = o.edit && x.editable !== false;
  const body = ran.length ? ran.map((a, i) => html`<a class="ev done" style="${famVar(a.kind_fr)}" href="#/activites/${a.label_id}" title="${x.planned[i] ? "Prévu : " + x.planned[i].name : "Hors plan"}"><b>${a.headline || a.name}</b><small>${icon("check")}${f.km(a.distance_km)}${a.avg_pace ? " · " + f.pace(a.avg_pace) : ""}</small></a>`)
    : x.planned.map((c, i) => html`<button type="button" class="ev ${c.race ? "race" : ""} ${x.status === "manquée" ? "miss" : ""}" style="${famVar(c.kind)}" data-act="open" data-day="${x.date}" data-i="${i}" ${free && !c.race ? html`draggable="true" data-drag="${x.date}|${i}"` : ""} title="${c.text}"><b>${short(c.name)}</b><small>${x.status === "manquée" ? "manquée" : f.km(c.km, c.km % 1 ? 1 : 0)}</small>${x.status === "manquée" || c.race ? "" : profile(c, 20)}</button>`);
  const out = ran.length ? [] : (x.free || []).map(c => html`<button type="button" class="ev extra" style="${famVar(c.kind)}" data-act="free" data-id="${c.id}" title="Hors plan : ${c.text}"><b>${short(c.name)}</b><small>hors plan · ${f.km(c.km, c.km % 1 ? 1 : 0)}</small>${profile(c, 20)}</button>`);
  return html`<div class="cell ${x.date === o.today ? "today" : ""}" ${free ? html`data-drop="${x.date}"` : ""}><div class="dn"><span>${o.mini ? html`<span class="dd">${f.DAYS[f.wday(x.date)]}</span>` : f.DAYS[f.wday(x.date)]} ${f.D(x.date).getDate()}</span></div>${body}${out}${other.map(a => html`<a class="ev off" href="#/activites/${a.label_id}"><b>${a.name || a.type}</b><small>${f.mins(a.duration_s / 60)}</small></a>`)}
    ${!ran.length && !x.planned.length && !other.length && !out.length ? html`<span class="restc">Repos</span>` : ""}${free ? (x.planned.length || ran.length || other.length || out.length) ? html`<button type="button" class="addc" data-act="add" data-day="${x.date}" aria-label="Ajouter une séance ${f.dayw(x.date)}" title="Ajouter une séance">${icon("plus")}</button>` : html`<button type="button" class="add-big" data-act="add" data-day="${x.date}" aria-label="Ajouter une séance ${f.dayw(x.date)}">Ajouter</button><button type="button" class="addc" data-act="add" data-day="${x.date}" tabindex="-1" aria-hidden="true">${icon("plus")}</button>` : ""}</div>`;
}
// Weeks as bars, the phases under them.
export const road = (weeks, cur) => { const max = Math.max(...weeks.map(w => Math.max(w.planned_km, w.done_km || 0)), 1), ph = []; weeks.forEach((w, i) => { if (ph.at(-1)?.name === w.phase) { ph.at(-1).n++; ph.at(-1).cur ||= i === cur; } else ph.push({ name: w.phase, n: 1, cur: i === cur }); });
  return html`<div><div class="road">${weeks.map((w, i) => html`<button type="button" class="${i === cur ? "cur" : ""}" data-act="goto" data-v="${w.start}" title="Semaine ${i + 1}, du ${f.day(w.start)} : ${f.km(w.planned_km, 0)} prévus${w.done_km ? `, ${f.km(w.done_km, 0)} courus` : ""}" aria-label="Semaine ${i + 1}"><i style="height:${Math.max(6, w.planned_km / max * 100)}%">${w.done_km ? html`<u style="height:${Math.min(100, w.done_km / (w.planned_km || 1) * 100)}%"></u>` : ""}</i></button>`)}</div><div class="phases" style="margin-top:8px">${ph.map(p => html`<span class="${p.cur ? "cur" : ""}" style="flex:${p.n}">${p.name || ""}</span>`)}</div></div>`; };

function bulkBox(week, done) {
  dialog("Ajuster plusieurs séances", html`<form class="stack"><div class="f"><label class="w">Période<select name="scope"><option value="week">Cette semaine</option><option value="rest">Tout le reste du plan</option></select></label><label>Volume (%)<input name="vol" type="number" min="50" max="150" step="5" value="85"></label><label>Allures (s/km)<input name="sh" type="number" min="-30" max="30" value="0"><small>Positif : plus lent.</small></label><label class="check w"><input type="checkbox" name="q">Seulement les séances rapides</label></div><div class="prev" id="n"><span>…</span></div><footer><button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Appliquer</button></footer></form>`, (box, close) => {
    const q = $("form", box), body = keep => ({ scope: q.scope.value, week, only_quality: q.q.checked, volume_pct: +q.vol.value, shift_s: +q.sh.value, keep }), n = $("#n", box);
    const look = later(async () => { try { const r = await api("plan/bulk", { body: body(false) }); n.innerHTML = html`<b>${r.days ? f.plural(r.days, "séance") + (r.days > 1 ? " modifiées" : " modifiée") : "Aucune séance concernée"}</b><span>La course et les jours passés ne changent jamais.</span>`; $(".pri", box).disabled = !r.days; } catch (e) { n.innerHTML = html`<span class="err">${e.message}</span>`; } });
    q.oninput = look; look();
    q.onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => { const r = await api("plan/bulk", { body: body(true) }); close(); await kept(r, "Séances ajustées.", done); }); };
  });
}

// Every plan, and whether runs are compared to it. Turning it off or abandoning it removes marks, missed sessions and alerts.
export const RULE = "Une séance n'est notée que si elle ressemble à la séance prévue ce jour-là : même famille (footing ou sortie longue d'un côté, séance avec partie rapide de l'autre), une distance entre 60 et 160 % de celle prévue (150 % pour une séance rapide) et, pour une séance rapide, des répétitions proches de la cible. Sinon, pas de note : l'analyse porte sur ce que tu as couru.";
export function plansBox(list, done) {
  const state = p => p.abandoned ? `abandonné le ${f.day(p.abandoned)}` : p.state;
  const rate = p => p.rate === null || p.rate === undefined ? "" : ` · ${f.pct(p.rate)} des séances courues comme prévu`;
  const counted = p => p.counted ? html`<span class="pill up">Séances notées</span>` : html`<span class="pill">Pas de note</span>`;
  dialog("Mes plans", html`<p class="note">${RULE}</p><div class="list" id="pl">${list.map(p => html`<div class="row plan-row" data-ref="${p.ref}"><span class="nm wrap"><b>${p.name}</b><span>${f.day(p.start)} – ${f.day(p.end)} · ${state(p)}${rate(p)}</span></span>${counted(p)}
      <div class="plan-acts"><span class="note">Comparer mes séances à ce plan</span>${seg("follow", [["auto", "Auto"], ["on", "Oui"], ["off", "Non"]], p.follow === null || p.follow === undefined ? "auto" : p.follow ? "on" : "off")}
        ${p.abandoned ? html`<button type="button" class="btn sm" data-act="resume">Reprendre le plan</button>` : p.state === "à venir" ? "" : html`<label class="line note" style="gap:6px">Abandonné depuis le<input type="date" name="ab" value="${f.today() < p.end ? f.today() : p.end}" min="${p.start}" max="${p.end}"></label><button type="button" class="btn sm" data-act="abandon">Abandonner</button>`}</div></div>`)}</div>
    <p class="note">« Auto » : un plan terminé dont moins de 40 % des séances ont été courues comme prévu n'est plus noté. Les séances concernées sont analysées à nouveau.</p><footer><button class="btn" data-close>Fermer</button></footer>`, (box, close) => {
    const send = (b, ref, what, value, text) => run(b, async () => {
      const r = await api("plans/" + ref, { body: { what, value } });
      close(); if (r.job) await job(() => Promise.resolve(r), text); else toast(text); await done();
    });
    box.addEventListener("click", e => {
      const b = e.target.closest("[data-act]"), row = e.target.closest("[data-ref]");
      if (!b || !row) return;
      const ref = row.dataset.ref, a = b.dataset.act;
      if (a === "follow") send(b, ref, "follow", { auto: null, on: true, off: false }[b.dataset.v], b.dataset.v === "off" ? "Ce plan ne note plus tes séances." : b.dataset.v === "on" ? "Tes séances sont comparées à ce plan." : "L'app décide selon le suivi du plan.");
      if (a === "resume") send(b, ref, "resume", null, "Plan repris : tes séances y sont à nouveau comparées.");
      if (a === "abandon") send(b, ref, "abandon", $("[name=ab]", row).value, "Plan marqué comme abandonné.");
    });
  });
}

const keep = { past: false };
export default async function (el, { state, put }) {
  let d;
  const draw = async () => {
    d = await api("plan");
    const p = d.plan, head = top("Plan", "", tabs(TABS, "plan"));
    if (!p || p.over) {
      el.innerHTML = html`${head}<div class="stack"><section class="card empty"><h2>${p ? "Ton dernier plan est terminé" : "Pas encore de plan"}</h2><p class="lead">${p ? `${p.name} (jusqu'au ${f.day(p.end)}). Place au suivant : il partira de ce que tu cours vraiment en ce moment.` : "Dis ce que tu prépares et quels jours tu cours : l'app écrit toutes les séances, et tu les changes comme tu veux."}</p><div class="acts"><a class="btn pri" href="#/plan/nouveau">Créer mon plan</a><a class="btn" href="#/plan/seances">Choisir une séance type</a>${d.coros ? html`<button class="btn" data-act="reread">Lire mon plan COROS</button>` : ""}${d.plans?.length ? html`<button class="btn" data-act="plans">Mes plans précédents</button>` : ""}</div></section>
        ${d.free?.length ? html`<section class="card"><div class="ch"><h2>Séances hors plan à venir</h2><a class="link" href="#/plan/seances">Ajouter</a></div><div class="list">${d.free.map(c => html`<button type="button" class="row" style="grid-template-columns:auto 1fr auto;${famVar(c.kind)}" data-act="free" data-id="${c.id}"><span class="fdot"></span><span class="nm wrap"><b>${c.name}</b><span>${f.dayw(c.date)} · ${f.km(c.km, c.km % 1 ? 1 : 0)} · environ ${f.mins(c.minutes)}${c.sent?.length ? " · sur COROS" : ""}</span></span>${icon("right")}</button>`)}</div></section>` : ""}
        ${d.week.days.some(x => x.done.length || x.free?.length) ? html`<section><div class="ch" style="margin-bottom:10px"><h2>Cette semaine</h2><span class="aside">${f.km(d.week.done_km)}</span></div><div class="weeks">${weekRow({ ...d.week, no: "", current: true }, d, false)}</div></section>` : ""}</div>`;
      put(); return;
    }
    const cal = d.calendar, ci = cal.findIndex(w => w.current), now = cal[ci], fo = d.follow, left = Math.max(0, Math.round((f.D(p.end) - f.D(d.today)) / 864e5)), past = cal.filter(w => w.past), next = cal.filter(w => !w.past);
    el.innerHTML = html`${head}<div class="stack">
      ${d.pending.length ? html`<section class="card" style="border-color:var(--accent)"><div class="ch"><div><h2>${f.plural(d.pending.length, "changement")} à envoyer</h2><p class="note">Ta montre garde l'ancien plan tant que tu n'as pas envoyé.</p></div><div class="acts"><button class="btn" data-act="drop">Tout annuler</button><button class="btn pri" data-act="push">Envoyer à COROS</button></div></div><div class="list">${d.pending.map(c => html`<div class="row" style="grid-template-columns:90px 1fr auto"><b>${f.dayw(c.date)}</b><span class="nm wrap"><b>${c.after}</b><span>au lieu de : ${c.before}</span></span><button class="btn sm" data-act="undo" data-day="${c.date}">Annuler</button></div>`)}</div></section>` : ""}
      <section class="card"><div class="ch"><div><h2 style="font-size:19px;letter-spacing:-.02em">${p.name}</h2><p class="note">${now ? `Semaine ${now.no} sur ${cal.length}` : `Commence le ${f.day(p.start)}`} · ${left ? `encore ${f.plural(left, "jour")}` : "dernier jour"} · ${p.local ? "suivi dans l'app" : "synchronisé avec COROS"}${p.counted ? "" : html` · <button class="link" data-act="plans">séances non notées</button>`}</p></div><div class="acts"><button class="btn" data-act="days">Mes séances</button><button class="btn" data-act="bulk">Alléger ou charger</button><button class="btn" data-act="more" aria-label="Autres actions">${icon("dots")}</button></div></div>
        ${road(cal, ci)}
        <div class="trio"><div><span>Séances faites</span><b>${fo.due ? `${fo.done} / ${fo.due}` : `0 / ${fo.sessions}`}</b><em>${fo.due ? (fo.done >= fo.due * 0.9 ? "tu suis le plan" : fo.done >= fo.due * 0.6 ? "quelques manques" : "plan peu suivi") : "le plan commence"}</em></div>${now ? html`<div><span>Cette semaine</span><b>${f.num(now.done_km, now.done_km % 1 ? 1 : 0)} / ${f.num(now.planned_km)} km</b><em>${now.n_done} séance${now.n_done > 1 ? "s" : ""} sur ${now.n_planned}</em></div>` : html`<div><span>Première semaine</span><b>${f.km(cal[0].planned_km, 0)}</b><em>${f.plural(cal[0].n_planned, "séance")}</em></div>`}<div><span>Depuis le début</span><b>${f.km(fo.km, 0)}</b><em>${fo.km_due ? `pour ${f.km(fo.km_due, 0)} prévus` : ""}</em></div></div></section>
      ${d.suggestions?.length ? card("Suggestions", "", html`<div class="list">${d.suggestions.slice(0, 2).map(s => html`<div class="row" style="grid-template-columns:1fr auto"><span class="nm wrap"><b>${s.title}</b><span>${s.why}</span></span><button class="btn sm" data-act="sug" data-title="${s.title}">${p.local ? "Appliquer" : "Préparer"}</button></div>`)}</div>`) : ""}
      <div class="weeks">${past.length ? html`<button class="btn" style="align-self:flex-start" data-act="past">${keep.past ? "Masquer" : "Voir"} ${past.length > 1 ? `les ${past.length} semaines passées` : "la semaine passée"}</button>` : ""}${keep.past ? past.map(w => weekRow(w, d, true)) : ""}${next.map(w => weekRow(w, d, true))}</div></div>`;
    put();
  };
  const changed = async () => { const y = scrollY; await refreshState(); await draw(); scrollTo(0, y); };
  const at = day => d.calendar.flatMap(w => w.days).find(x => x.date === day);
  on(el, {
    plans: () => plansBox(d.plans, changed),
    free: q => { const x = (d.free || []).find(y => y.id === q.id) || (d.calendar || [d.week]).flatMap(w => w.days).flatMap(y => y.free || []).find(y => y.id === q.id); if (x) freeBox(x, d.coros, changed); },
    open: (q, b) => run(b, () => { const x = at(q.day), c = x?.planned[+q.i]; return editor(planSource, q.day, +q.i, changed, { view: c, locked: !x?.editable || c?.race }); }),
    add: (q, b) => run(b, () => editor(planSource, q.day, null, changed)), days: () => daysBox(d, changed), bulk: () => bulkBox((d.calendar.find(w => w.current) || d.calendar[0]).start, changed),
    past: () => { keep.past = !keep.past; draw(); },
    goto: async q => { if (d.calendar.find(w => w.start === q.v)?.past && !keep.past) { keep.past = true; await draw(); } $(`[data-week="${q.v}"]`, el)?.scrollIntoView({ behavior: "smooth", block: "start" }); },
    undo: (q, b) => run(b, async () => { await api("plan/pending?day=" + q.day, { method: "DELETE" }); await changed(); }), drop: (q, b) => run(b, async () => { await api("plan/pending", { method: "DELETE" }); await changed(); }),
    push: async () => { if (await confirmBox("Envoyer à COROS ?", `${f.plural(d.pending.length, "jour")} de ton plan COROS ${d.pending.length > 1 ? "seront modifiés" : "sera modifié"}. Ta montre les recevra à sa prochaine synchronisation.`, "Envoyer")) job(() => api("plan/push", { method: "POST" }), "Plan COROS mis à jour."); },
    sug: (q, b) => run(b, async () => kept(await api("plan/suggestion", { body: { title: q.title } }), "Changement fait.", changed)),
    reread: () => job(() => api("jobs/plan", { method: "POST" }), "Plan COROS relu."),
    more: () => dialog("Autres actions", html`<div class="list">${d.history.length ? html`<button class="row" style="grid-template-columns:1fr" data-k="hist"><span class="nm"><b>Historique des changements</b><span>${f.plural(d.history.length, "changement")}</span></span></button>` : ""}${d.coros && !d.plan.local ? html`<button class="row" style="grid-template-columns:1fr" data-k="reread"><span class="nm"><b>Relire le plan COROS</b><span>Si tu l'as modifié ailleurs</span></span></button>` : ""}<button class="row" style="grid-template-columns:1fr" data-k="plans"><span class="nm"><b>Mes plans et respect du plan</b><span>${d.plan.counted ? "Tes séances sont notées par rapport à ce plan" : "Ce plan ne note pas tes séances"}</span></span></button><a class="row" style="grid-template-columns:1fr" href="#/plan/nouveau"><span class="nm"><b>Remplacer par un nouveau plan</b><span>Autre course, autre date</span></span></a>${d.plan.local ? html`<button class="row" style="grid-template-columns:1fr" data-k="leave"><span class="nm"><b class="down">Arrêter ce plan</b><span>Tes séances courues restent</span></span></button>` : ""}</div>`, (box, close) => box.addEventListener("click", async e => {
      const k = e.target.closest("[data-k]")?.dataset.k;
      if (k === "plans") { close(); plansBox(d.plans, changed); }
      if (k === "reread") { close(); job(() => api("jobs/plan", { method: "POST" }), "Plan COROS relu."); }
      if (k === "hist") dialog("Historique des changements", html`<div class="list">${d.history.slice(0, 30).map(h => html`<div class="row" style="grid-template-columns:1fr"><span class="nm wrap"><b>${f.dayw(h.date)} : ${h.after}</b><span>au lieu de ${h.before} · ${h.reason}</span></span></div>`)}</div>`);
      if (k === "leave") { close(); if (await confirmBox("Arrêter ce plan ?", "Les séances à venir disparaissent du calendrier. Tes séances courues ne changent pas, et tu peux reprendre ce plan plus tard.", "Arrêter le plan")) { await api("plan/leave", { method: "POST" }); await changed(); } }
    })),
  });
  dragDays(el, (day, i, to) => move(planSource, day, i, to, changed));
  await draw();
}

const span = s => { const a = f.D(s), b = f.D(f.addDays(s, 6)); return a.getMonth() === b.getMonth() ? `${a.getDate()} – ${f.dm(f.iso(b))}` : `${f.dm(s)} – ${f.dm(f.iso(b))}`; };
// two hard days in a row, usually after a session was moved
const hard = x => x.planned.some(c => !c.race && !/^(Footing|Récup|Reprise)/.test(c.kind));
const tight = w => w.days.some((x, i) => i && hard(x) && hard(w.days[i - 1])) ? "2 jours durs d'affilée" : "";
export const weekRow = (w, d, edit) => html`<section class="week ${w.current ? "cur" : ""}" data-week="${w.start}"><div class="wh"><b>${w.no ? `Semaine ${w.no}` : "En cours"}</b><span>${span(w.start)}</span><em>${w.done_km ? `${f.num(w.done_km, w.done_km % 1 ? 1 : 0)}${w.planned_km ? " / " + f.num(w.planned_km) : ""} km` : f.km(w.planned_km, 0)}</em>${w.phase ? html`<span>${w.phase}</span>` : ""}${!w.past && tight(w) ? html`<span class="warn" title="Garde un footing ou du repos entre deux séances dures.">${tight(w)}</span>` : ""}${w.planned_km && (w.done_km || w.current) ? html`<div class="bar2"><i style="width:${Math.min(100, w.done_km / w.planned_km * 100)}%"></i></div>` : ""}</div>${w.days.map(x => cell(x, { today: d.today, edit }))}</section>`;
