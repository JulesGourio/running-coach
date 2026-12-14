// Everything that changes a plan by hand: a session, its day, the days of the week, the time aimed at.
import { api, run } from "../api.js";
import * as f from "../format.js";
import { $, $$, dialog, html, profile, seg, tag, toast } from "../ui.js";
import { facts, steps } from "./today.js";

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
export const later = (fn, ms = 350) => { let t; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; };


// What happens once a change is kept: at once and undoable in a plan followed in the app, waiting to be sent for COROS.
export async function kept(r, text, done) {
  if (r.applied) toast(text, false, 0, ["Annuler", async () => { try { await api("plan/undo", { method: "POST" }); await done(); } catch (e) { toast(e.message, true); } }]);
  else toast(r.pending ? text + " À envoyer à COROS quand tu as fini." : "Rien n'a changé.");
  await done();
}

// The plan in progress, as the editor sees it. A draft gives the same three functions (see generator.js).
export const planSource = { load: day => api("plan/editor?day=" + day), send: (day, op, keep) => api("plan/change", { body: { day, op, keep } }), kept };

export async function move(src, day, index, to, done) {
  try { await src.kept(await src.send(day, { type: "swap", index, with: to }, true), "Séance déplacée.", done); } catch (e) { toast(e.message, true); }
}

// The panel of a session: what it is, then what can be done with it. `index`: its place in the day; null to add one.
// `o.view`: the session as the calendar shows it, `o.locked`: nothing can change (race, past day).
export async function editor(src, day, index, done, o = {}) {
  const d = o.locked ? { courses: { [index]: o.view }, swaps: [], templates: {} } : await src.load(day), adding = index === null, cur = d.courses[index], swaps = d.swaps;
  let mode = adding ? "template" : "view", read = () => null;
  dialog(`${f.DAYS_LONG[f.wday(day)]} ${f.day(day)}${adding ? " : ajouter une séance" : ""}`, html`${cur ? html`<div><div class="line" style="margin-bottom:5px">${tag(cur.kind)}</div><h2 style="font-size:22px">${cur.name}</h2></div>${facts(cur)}` : ""}<div id="m"></div><div id="form" class="stack"></div><div class="prev" id="prev" aria-live="polite"></div>
    <footer>${adding || o.locked ? "" : html`<button class="btn dan" id="rm" style="margin-right:auto">Retirer la séance</button>`}<button class="btn" id="no">Fermer</button><button class="btn pri" id="ok" disabled>${adding ? "Ajouter" : "Enregistrer"}</button></footer>`, (box, close) => {
    const prev = $("#prev", box), ok = $("#ok", box), shut = () => { close(); src.back?.(); };
    let asked = 0;
    const save = (b, op, text) => run(b, async () => { const r = await src.send(day, op, true); close(); await src.kept(r, text, done); });
    const preview = later(async () => {
      const n = ++asked;
      ok.disabled = true;
      try {
        const op = read();
        if (!op) { prev.innerHTML = html`<span>Règle un curseur pour voir le résultat.</span>`; return; }
        const r = await src.send(day, op, false), x = r.changes[0].after[adding ? r.changes[0].after.length - 1 : Math.min(index, r.changes[0].after.length - 1)];
        if (n !== asked) return;
        prev.innerHTML = html`<b>${x?.name || "Repos"}</b>${x ? html`<span>${x.text} · ${f.km(x.km)}</span>` : ""}`;
        ok.disabled = false;
      } catch (e) { if (n === asked) prev.innerHTML = html`<span class="err">${e.message}</span>`; }
    }, 250);
    const draw = () => {
      $("#m", box).innerHTML = adding || o.locked ? "" : seg("", [["view", "Détail"], ["move", "Déplacer"], ["adjust", "Ajuster"], ["template", "Remplacer"]], mode);
      $$("#m button", box).forEach(b => { b.onclick = () => { mode = b.dataset.v; draw(); }; });
      const form = $("#form", box);
      ok.hidden = prev.hidden = mode === "move" || mode === "view";
      if (mode === "view") {
        form.innerHTML = html`${profile(cur, 96)}${steps(cur)}${cur.description ? html`<p class="lead">${cur.description}</p>` : ""}${cur.race ? html`<p class="note">Le temps visé et la date se changent dans <a class="link" href="#/objectif">Objectif</a>.</p>` : ""}`;
        return;
      }
      if (mode === "move") {
        form.innerHTML = html`<p class="note">Choisis le jour. S'il est déjà pris, les deux séances échangent leur place.</p><div class="list pick">${swaps.map(s => html`<button type="button" class="row" style="grid-template-columns:96px 1fr" data-to="${s.date}"><b>${f.dayw(s.date)}</b><span class="${s.free ? "muted" : ""}">${s.free ? "libre" : s.what}</span></button>`)}</div>`;
        $$("[data-to]", form).forEach(b => { b.onclick = () => save(b, { type: "swap", index, with: b.dataset.to }, "Séance déplacée."); });
        return;
      }
      if (mode === "adjust") {
        form.innerHTML = html`<div class="f"><label>Volume : <b id="lv">100 %</b><input type="range" name="vol" min="50" max="150" step="5" value="100"></label><label>Allures : <b id="ls">inchangées</b><input type="range" name="sh" min="-30" max="30" step="1" value="0"></label></div><div class="chips"><button type="button" class="chip" data-q="80,0">Alléger un peu</button><button type="button" class="chip" data-q="60,10">Alléger beaucoup</button><button type="button" class="chip" data-q="120,0">Rallonger</button></div>`;
        const vol = $("[name=vol]", form), sh = $("[name=sh]", form), show = () => { $("#lv", form).textContent = vol.value + " %"; $("#ls", form).textContent = +sh.value ? `${Math.abs(sh.value)} s/km plus ${sh.value > 0 ? "lent" : "vite"}` : "inchangées"; preview(); };
        vol.oninput = sh.oninput = show;
        $$("[data-q]", form).forEach(b => { b.onclick = () => { [vol.value, sh.value] = b.dataset.q.split(","); show(); }; });
        read = () => +vol.value === 100 && +sh.value === 0 ? null : { type: "adjust", index, volume_pct: +vol.value, shift_s: +sh.value };
      } else {
        const one = templateForm(form, Object.fromEntries(Object.entries(d.templates).filter(([k]) => k !== "repos")), preview);
        read = () => adding ? { ...one(), type: "add" } : { ...one(), index };
      }
      preview();
    };
    draw();
    $("#no", box).onclick = shut;
    if (!adding && !o.locked) $("#rm", box).onclick = e => save(e.target, { type: "remove", index }, "Séance retirée.");
    ok.onclick = () => save(ok, read(), adding ? "Séance ajoutée." : "Séance modifiée.");
  }, true);
}

// Days, sessions: the paces matter when only they change.
const sample = (r, paces) => html`<div class="list">${r.sample.map(x => html`<div class="row" style="grid-template-columns:86px 1fr"><b>${f.dayw(x.date)}</b><span class="nm wrap"><b>${x.after}</b><span>${paces ? x.detail : `au lieu de : ${x.before}`}</span></span></div>`)}</div>${r.days > r.sample.length ? html`<p class="note">Et ${f.plural(r.days - r.sample.length, "autre jour", "autres jours")}.</p>` : ""}`;

// Days of the week to run on, for the rest of the plan.
export function daysBox(run0, long0, done) {
  let days = [...run0], long = long0;
  dialog("Mes jours de course", html`<p class="lead">Le reste du plan est réparti sur ces jours, dès la semaine prochaine. La semaine de la course ne bouge pas.</p><div class="chips" id="dd"></div><label class="fl">Sortie longue le<select id="dl"></select></label><div id="dv" aria-live="polite"></div><footer><button class="btn" data-close>Annuler</button><button class="btn pri" id="ok" disabled>Changer mes jours</button></footer>`, (box, close) => {
    const body = keep => ({ run_days: days, long_day: long, keep }), ok = $("#ok", box), view = $("#dv", box);
    const look = later(async () => { ok.disabled = true; try { view.innerHTML = sample(await api("plan/days", { body: body(false) })); ok.disabled = false; } catch (e) { view.innerHTML = html`<p class="note">${e.message}</p>`; } });
    const draw = () => {
      if (!days.includes(long)) long = days.at(-1) ?? 6;
      $("#dd", box).innerHTML = html`${f.DAYS_LONG.map((d, i) => html`<button type="button" class="chip" data-d="${i}" aria-pressed="${String(days.includes(i))}">${d}</button>`)}`;
      $("#dl", box).innerHTML = html`${days.map(i => html`<option value="${i}" ${i === long ? html`selected` : ""}>${f.DAYS_LONG[i]}</option>`)}`;
      $$("[data-d]", box).forEach(b => { b.onclick = () => { const i = +b.dataset.d; days = days.includes(i) ? days.filter(x => x !== i) : [...days, i].sort(); draw(); }; });
      look();
    };
    $("#dl", box).onchange = e => { long = +e.target.value; look(); };
    draw();
    ok.onclick = () => run(ok, async () => { const r = await api("plan/days", { body: body(true) }); close(); await kept(r, "Jours de course changés.", done); });
  });
}

// The paces of the plan for another race time.
export async function targetBox(time_s, done) {
  const r = await api("plan/target", { body: { time_s } });
  if (!r.days) return toast("Le plan est déjà écrit pour ce temps.");
  dialog("Adapter le plan à ce temps ?", html`<p class="lead">Ton plan est écrit pour ${f.dur(r.from_s)}. Pour viser ${f.dur(time_s)}, la course et les séances à allure course changent. Les footings, le seuil et la VMA suivent ton niveau, pas ton objectif : ils restent.</p>${sample(r, true)}<footer><button class="btn" data-close>Laisser le plan</button><button class="btn pri" id="ok">Adapter ${f.plural(r.days, "séance")}</button></footer>`, (box, close) => {
    $("#ok", box).onclick = e => run(e.target, async () => { const k = await api("plan/target", { body: { time_s, keep: true } }); close(); await kept(k, "Allures du plan adaptées.", done); });
  });
}
