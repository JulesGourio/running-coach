import { api, run } from "../api.js";
import { job, refreshState } from "../app.js";
import { plot } from "../charts.js";
import * as f from "../format.js";
import { $, $$, card, confirmBox, dialog, empty, html, icon, on, seg, tabs, tiles, toast, top } from "../ui.js";
import { activityRow, session } from "./today.js";

export const TABS = [["plan", "Semaine"], ["plan/seances", "Séances types"], ["plan/nouveau", "Nouveau plan"], ["plan/course", "Jour de course"]];
const DONE = { faite: ["up", "✓ faite"], manquée: ["down", "manquée"], libre: ["", "hors plan"] };

// fields of each template: [name, label, default, step]
const FIELDS = {
  footing: [["km", "Distance (km)", 8, 0.5]], footing_acc: [["km", "Distance (km)", 8, 0.5], ["strides", "Accélérations", 6, 1]],
  longue: [["km", "Distance (km)", 14, 0.5]], longue_allure: [["km", "Distance totale (km)", 14, 0.5], ["fast_km", "dont à allure (km)", 4, 0.5]],
  vma: [["reps", "Répétitions", 8, 1], ["rep_m", "Longueur (m)", 400, 50], ["rec", "Récupération (s)", 75, 5]],
  seuil: [["blocks", "Blocs", 3, 1], ["block_min", "Durée d'un bloc (min)", 10, 1], ["rec", "Récupération (s)", 120, 10]],
  allure: [["reps", "Répétitions", 5, 1], ["rep_m", "Longueur (m)", 1000, 100], ["rec", "Récupération (s)", 90, 5]], test_vma: [], repos: [],
};
const val = q => q.value === "" ? null : +q.value;

// Form of a template: `read()` gives the operation to send.
export function templateForm(box, templates, change) {
  let cur = "footing";
  const draw = () => {
    box.innerHTML = html`<div class="chips">${Object.entries(templates).map(([k, n]) => html`<button type="button" class="chip" data-t="${k}" aria-pressed="${String(k === cur)}">${n}</button>`)}</div>
      ${FIELDS[cur].length ? html`<div class="f two">${FIELDS[cur].map(([k, l, v, st]) => html`<label>${l}<input name="${k}" type="number" min="0" step="${st}" value="${v}"></label>`)}${/vma|seuil|allure/.test(cur) ? html`<label class="w">Allure visée (min/km), facultatif<input name="pace" placeholder="par exemple 4:10-4:20"><small>Vide : ton allure du moment pour ce type de séance.</small></label>` : ""}</div>` : ""}`;
    $$("[data-t]", box).forEach(b => { b.onclick = () => { cur = b.dataset.t; draw(); change(); }; });
    $$("input", box).forEach(i => { i.oninput = change; });
  };
  draw();
  return () => {
    const params = {};
    for (const i of $$("input", box)) {
      if (i.name !== "pace") { if (i.value !== "") params[i.name] = +i.value; }
      else if (i.value.trim()) { const p = i.value.split(/[-–àa]/).map(f.secs); if (p.some(x => x === null || x !== x)) throw new Error("Écris l'allure comme 4:10 ou 4:10-4:20."); params.pace = p.length === 1 ? [p[0] - 3, p[0] + 3] : p; }
    }
    return { type: "template", template: cur, params };
  };
}
const later = (fn, ms = 350) => { let t; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; };

async function editor(day, done) {
  const d = await api("plan/editor?day=" + day);
  let mode = "adjust", read, ready = false;
  dialog(f.DAYS_LONG[f.wday(day)] + " " + f.day(day), html`<div>${d.courses.length ? d.courses.map(session) : html`<p class="lead">Repos prévu ce jour-là.</p>`}</div><div id="m"></div><div id="form" class="stack"></div><div class="prev" id="prev" aria-live="polite"></div>
    <footer><button class="btn" data-close>Annuler</button><button class="btn pri" id="ok" disabled>Garder ce changement</button></footer>`, (box, close) => {
    const prev = $("#prev", box), ok = $("#ok", box);
    let asked = 0;
    const preview = later(async () => {
      const n = ++asked;
      ok.disabled = true;
      try {
        const op = read();
        if (!op) { prev.innerHTML = html`<span>Règle un curseur ou choisis une séance pour voir le résultat.</span>`; return; }
        const r = await api("plan/change", { body: { day, op } });
        if (n !== asked) return;
        prev.innerHTML = html`${r.changes.map(c => html`<b>${r.changes.length > 1 ? f.dayw(c.date) + " : " : ""}${c.after.map(x => x.name).join(" + ") || "Repos"}</b>${c.after.map(x => html`<span>${x.text} · ${f.km(x.km)}</span>`)}`)}`;
        ok.disabled = false;
      } catch (e) { if (n === asked) prev.innerHTML = html`<span class="err">${e.message}</span>`; }
    }, 250);
    const draw = () => {
      $("#m", box).innerHTML = seg("", [d.courses.length ? ["adjust", "Ajuster"] : null, ["template", "Remplacer"], d.swaps.length ? ["swap", "Échanger"] : null].filter(Boolean), mode);
      $$("#m button", box).forEach(b => { b.onclick = () => { mode = b.dataset.v; draw(); }; });
      const form = $("#form", box);
      if (mode === "adjust") {
        form.innerHTML = html`<div class="f"><label>Volume : <b id="lv">100 %</b><input type="range" name="vol" min="50" max="150" step="5" value="100"></label><label>Allures : <b id="ls">inchangées</b><input type="range" name="sh" min="-30" max="30" step="1" value="0"></label></div><div class="chips"><button type="button" class="chip" data-q="80,0">Alléger un peu</button><button type="button" class="chip" data-q="60,10">Alléger beaucoup</button><button type="button" class="chip" data-q="100,5">5 s plus lent</button></div>`;
        const vol = $("[name=vol]", form), sh = $("[name=sh]", form), show = () => { $("#lv", form).textContent = vol.value + " %"; $("#ls", form).textContent = +sh.value ? `${Math.abs(sh.value)} s/km plus ${sh.value > 0 ? "lent" : "vite"}` : "inchangées"; preview(); };
        vol.oninput = sh.oninput = show;
        $$("[data-q]", form).forEach(b => { b.onclick = () => { [vol.value, sh.value] = b.dataset.q.split(","); show(); }; });
        read = () => +vol.value === 100 && +sh.value === 0 ? null : { type: "adjust", volume_pct: +vol.value, shift_s: +sh.value };
      } else if (mode === "template") read = templateForm(form, d.templates, preview);
      else {
        form.innerHTML = html`<label class="fl">Échanger avec<select>${d.swaps.map(s => html`<option value="${s.date}">${f.dayw(s.date)} : ${s.what}</option>`)}</select></label>`;
        $("select", form).onchange = preview;
        read = () => ({ type: "swap", with: $("select", form).value });
      }
      preview();
    };
    if (!d.courses.length) mode = "template";
    draw();
    ok.onclick = () => run(ok, async () => { await api("plan/change", { body: { day, op: read(), keep: true } }); close(); toast("Changement gardé. Envoie-le quand tu as fini."); done(); });
  });
}

function bulkBox(week, done) {
  dialog("Ajuster plusieurs séances", html`<form class="stack"><div class="f"><label class="w">Période<select name="scope"><option value="week">La semaine affichée</option><option value="rest">Tout le reste du plan</option></select></label><label>Volume (%)<input name="vol" type="number" min="50" max="150" step="5" value="85"></label><label>Allures (s/km)<input name="sh" type="number" min="-30" max="30" value="0"><small>Positif : plus lent.</small></label><label class="check w"><input type="checkbox" name="q">Seulement les séances de qualité</label></div><div class="prev" id="n"><span>…</span></div><footer><button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Garder ces changements</button></footer></form>`, (box, close) => {
    const q = $("form", box), body = keep => ({ scope: q.scope.value, week, only_quality: q.q.checked, volume_pct: +q.vol.value, shift_s: +q.sh.value, keep }), n = $("#n", box);
    const look = later(async () => { try { const r = await api("plan/bulk", { body: body(false) }); n.innerHTML = html`<b>${r.days ? f.plural(r.days, "séance") + (r.days > 1 ? " modifiées" : " modifiée") : "Aucune séance concernée"}</b><span>La course et les jours passés ne changent jamais.</span>`; $(".pri", box).disabled = !r.days; } catch (e) { n.innerHTML = html`<span class="err">${e.message}</span>`; } });
    q.oninput = look; look();
    q.onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => { const r = await api("plan/bulk", { body: body(true) }); close(); toast(f.plural(r.days, "séance") + " en attente d'envoi."); done(); }); };
  });
}

let week = null;
export default async function (el, { state, put }) {
  let d;
  const draw = async () => {
    d = await api("plan" + (week ? "?week=" + week : ""));
    const p = d.plan, w = d.week, head = top("Plan", "", tabs(TABS, "plan")), act = d.drafts;
    if (!p && !w.days.some(x => x.done.length) && !d.weeks.some(x => x.done)) week = null;
    const wi = d.weeks.findIndex(x => x.start === w.start), total = p ? Math.round((f.D(f.monday(p.end)) - f.D(f.monday(p.start))) / 6048e5) + 1 : 0, no = p ? Math.round((f.D(w.start) - f.D(f.monday(p.start))) / 6048e5) + 1 : 0, ph = p?.phases.find(x => x.start <= w.end && (!x.end || x.end >= w.start));
    el.innerHTML = html`${head}<div class="grid">
      ${d.pending.length ? html`<section class="hero s12"><div class="heroTop"><div><div class="mid">${f.plural(d.pending.length, "changement")} en attente</div><p class="lead">Rien n'est modifié ${p?.local ? "" : "sur ta montre "}tant que tu n'as pas validé.</p></div><div class="acts"><button class="btn" data-act="drop">Tout annuler</button><button class="btn pri" data-act="push">${p?.local ? "Valider" : "Envoyer à COROS"}</button></div></div>
        <div class="list">${d.pending.map(c => html`<div class="row" style="grid-template-columns:86px 1fr auto"><b>${f.dayw(c.date)}</b><span class="nm wrap"><b>${c.after}</b><span>au lieu de : ${c.before}</span></span><button class="btn sm" data-act="undo" data-day="${c.date}">Retirer</button></div>`)}</div></section>` : ""}
      ${p ? html`<section class="card s12"><div class="ch"><div><h2>${p.name}</h2><p class="note">${f.day(p.start)} – ${f.day(p.end)} · ${p.local ? "suivi dans l'app" : "synchronisé avec COROS"}</p></div><div class="acts">${d.coros && !p.local ? html`<button class="btn sm" data-act="reread">Relire COROS</button>` : ""}${p.local ? html`<button class="btn sm" data-act="leave">Quitter ce plan</button>` : ""}</div></div><div id="wks"></div><p class="note">Clique sur une semaine pour l'afficher.</p></section>`
        : html`<section class="card s12"><div class="ch"><h2>Pas de plan en cours</h2><div class="acts">${d.coros ? html`<button class="btn" data-act="reread">Lire mon plan COROS</button>` : ""}<a class="btn pri" href="#/plan/nouveau">Créer un plan</a></div></div><p class="lead">Course sur route, trail, endurance, VMA, maintien ou reprise : le plan part de ton volume actuel et de tes jours disponibles.</p><div id="wks"></div></section>`}
      <section class="card ${p && (d.suggestions?.length || d.history.length) ? "s8" : "s12"}"><div class="ch"><div class="line"><button class="ib" style="background:var(--chip)" data-act="go" data-v="${d.weeks[wi - 1]?.start || ""}" ${wi > 0 ? "" : html`disabled`} aria-label="Semaine précédente">${icon("left")}</button><div><h2>${f.day(w.start)} – ${f.day(w.end)}</h2><p class="note">${p && no > 0 && no <= total ? `Semaine ${no} sur ${total}${ph ? " · " + ph.name : ""}` : w.start === f.monday(d.today) ? "Cette semaine" : ""}</p></div><button class="ib" style="background:var(--chip)" data-act="go" data-v="${d.weeks[wi + 1]?.start || ""}" ${wi >= 0 && wi < d.weeks.length - 1 ? "" : html`disabled`} aria-label="Semaine suivante">${icon("right")}</button></div>
          <div class="acts">${w.start !== f.monday(d.today) ? html`<button class="btn sm" data-act="go" data-v="${f.monday(d.today)}">Cette semaine</button>` : ""}${p && w.end >= d.today ? html`<button class="btn sm" data-act="bulk">Ajuster</button>` : ""}</div></div>
        ${tiles([["Kilomètres", f.num(w.done_km, 1), w.planned_km ? `sur ${f.num(w.planned_km)} prévus` : ""], ["Séances", `${w.n_done}${w.n_planned ? " / " + w.n_planned : ""}`], ["Qualité", w.n_quality, w.n_quality > 1 ? "séances prévues" : "séance prévue"], ["Temps", f.hm(w.hours * 60), "tous sports"]], 4)}
        <div>${!p && !w.days.some(x => x.done.length) ? html`<p class="note">Aucune séance cette semaine.</p>` : ""}${w.days.filter(x => p || x.done.length).map(x => html`<div class="day ${x.date === d.today ? "now" : ""}"><div class="d"><b>${f.DAYS[f.wday(x.date)]}</b><span>${f.day(x.date)}</span></div><div class="${x.done.length ? "" : "wide"}">${x.planned.length ? x.planned.map(session) : html`<span class="muted">${x.in_plan ? "Repos" : "—"}</span>`}</div>${x.done.length ? html`<div class="dn">${x.done.map(activityRow)}</div>` : ""}<div class="act">${x.pending ? html`<span class="pill warn">modifié</span>` : DONE[x.status] && x.in_plan ? html`<span class="pill ${DONE[x.status][0]}">${DONE[x.status][1]}</span>` : ""}${x.editable ? html`<button class="btn sm" data-act="edit" data-day="${x.date}">Modifier</button>` : ""}</div></div>`)}</div></section>
      ${p ? html`<div class="stack s4">${d.suggestions?.length ? card("Suggestions", "", html`<div class="list">${d.suggestions.map(s => html`<div class="row" style="grid-template-columns:1fr"><span class="nm wrap"><b>${s.title}</b><span>${s.why}</span></span><button class="btn sm" style="justify-self:start" data-act="sug" data-title="${s.title}">Préparer ce changement</button></div>`)}</div>`) : ""}
        ${d.history.length ? card("Historique des changements", "", html`<div class="list">${d.history.slice(0, 8).map(h => html`<div class="row" style="grid-template-columns:1fr"><span class="nm wrap"><b>${f.dayw(h.date)} : ${h.after}</b><span>au lieu de ${h.before} · ${h.reason}</span></span></div>`)}</div>`) : ""}</div>` : ""}
    </div>`;
    put();
    const ws = d.weeks;
    if (ws.some(x => x.done || x.planned)) plot($("#wks", el), { x: ws.map(x => x.start), height: 190, yfmt: v => f.num(v), mark: ws.findIndex(x => x.start === w.start), tipx: x => "Semaine du " + f.day(x), series: [{ name: "Prévu", type: "ghost", y: ws.map(x => x.planned), fmt: v => f.km(v, 0) }, { name: "Couru", type: "bar", color: "var(--c1)", y: ws.map(x => x.done), colors: ws.map(x => x.start === w.start ? "var(--c2)" : "var(--c1)"), fmt: v => f.km(v) }], tip: i => ws[i].phase || "", click: i => { week = ws[i].start; draw(); } });
  };
  const changed = async () => { await refreshState(); await draw(); };
  on(el, {
    go: q => { week = q.v; draw(); }, edit: (q, b) => run(b, () => editor(q.day, changed)), bulk: () => bulkBox(d.week.start, changed),
    undo: (q, b) => run(b, async () => { await api("plan/pending?day=" + q.day, { method: "DELETE" }); await changed(); }), drop: (q, b) => run(b, async () => { await api("plan/pending", { method: "DELETE" }); await changed(); }),
    push: async () => { if (d.plan?.local || await confirmBox("Envoyer à COROS ?", `${f.plural(d.pending.length, "jour")} de ton plan COROS ${d.pending.length > 1 ? "seront modifiés" : "sera modifié"}. Ta montre les recevra à sa prochaine synchronisation.`, "Envoyer")) job(() => api("plan/push", { method: "POST" }), d.plan?.local ? "Plan mis à jour." : "Plan COROS mis à jour."); },
    sug: (q, b) => run(b, async () => { await api("plan/suggestion", { body: { title: q.title } }); toast("Changement préparé : relis-le, puis valide."); await changed(); window.scrollTo(0, 0); }),
    reread: () => job(() => api("jobs/plan", { method: "POST" }), "Plan COROS relu."),
    leave: async () => { if (await confirmBox("Quitter ce plan ?", "Les séances à venir disparaîtront du calendrier. Le plan reste dans tes brouillons et tes séances courues ne changent pas.", "Quitter le plan")) { await api("plan/leave", { method: "POST" }); week = null; await changed(); } },
  });
  await draw();
}
