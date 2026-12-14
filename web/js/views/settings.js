import { api, athlete, run } from "../api.js";
import { job, loginBox, refreshState, show } from "../app.js";
import * as f from "../format.js";
import { $, card, confirmBox, dialog, html, icon, on, seg, table, tiles, toast, top } from "../ui.js";

const opt = (v, l, cur) => html`<option value="${v}" ${String(v) === String(cur ?? "") ? html`selected` : ""}>${l}</option>`;
const GOAL_HELP = { course: "Les prédictions et le plan visent cette distance.", trail: "100 m de montée comptent comme 1 km de plat dans les estimations.", volume: "Moyenne des quatre dernières semaines.", regularite: "Nombre de sorties par semaine.", vma: "VMA d'entraînement, en km/h." };

function goalBox(d, g, done) {
  let kind = g?.kind || "course";
  dialog(g ? "Modifier l'objectif" : "Nouvel objectif", html`<form class="stack"><label class="fl">Type<select name="kind">${Object.entries(d.goal_kinds).map(([k, l]) => opt(k, l, kind))}</select><small id="gh"></small></label><div class="f two" id="gf"></div><label class="check fl"><input type="checkbox" name="primary" ${!g || g.primary ? html`checked` : ""}>Objectif principal : c'est lui que suivent les prédictions</label><p class="err" id="ge"></p><footer>${g ? html`<button type="button" class="btn dan" id="del" style="margin-right:auto">Supprimer</button>` : ""}<button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Enregistrer</button></footer></form>`, (box, close) => {
    const q = $("form", box), draw = () => {
      kind = q.kind.value;
      const race = kind === "course" || kind === "trail";
      $("#gh", box).textContent = GOAL_HELP[kind];
      $("#gf", box).innerHTML = html`<label class="w">Nom<input name="label" maxlength="80" value="${g?.label || ""}" placeholder="${race ? "Semi de ma ville" : d.goal_kinds[kind]}"></label>${race ? html`<label>Date<input name="date" type="date" required value="${g?.date || ""}"></label><label>Distance (km)<input name="km" type="number" step="any" min="0.4" max="400" required value="${g?.distance_m ? g.distance_m / 1000 : 10}"></label>${kind === "trail" ? html`<label class="w">Dénivelé positif (m)<input name="ascent" type="number" min="0" max="30000" value="${g?.ascent_m || ""}"></label>` : ""}<label>Temps ambitieux<input name="a" placeholder="1:40:00" value="${g?.target_a ? f.dur(g.target_a) : ""}"></label><label>Temps réaliste<input name="b" placeholder="1:44:00" value="${g?.target_b ? f.dur(g.target_b) : ""}"></label>${g?.past ? html`<label class="w">Résultat officiel<input name="result" value="${g.result_s ? f.dur(g.result_s) : ""}"></label>` : ""}`
        : html`<label class="w">Objectif (${d.goal_units[kind]})<input name="value" type="number" step="any" required value="${g?.value ?? ""}"></label>`}`;
    };
    draw(); q.kind.onchange = draw;
    q.onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => {
      const t = k => { const v = f.secs(q[k]?.value); if (v !== null && v !== v) throw new Error("Écris les temps comme 45:00 ou 1:42:00."); return v; };
      try {
        const race = kind === "course" || kind === "trail", b = { kind, label: q.label.value, primary: q.primary.checked, ...(g ? { id: g.id } : {}) };
        await api("goals", { body: race ? { ...b, date: q.date.value, distance_m: Math.round(+q.km.value * 1000), ascent_m: +(q.ascent?.value || 0), target_a: t("a"), target_b: t("b"), result_s: q.result ? t("result") : g?.result_s ?? null } : { ...b, value: +q.value.value } });
        close(); toast("Objectif enregistré."); done();
      } catch (x) { $("#ge", box).textContent = x.message; }
    }); };
    if (g) $("#del", box).onclick = async () => { close(); if (await confirmBox("Supprimer cet objectif ?", g.label, "Supprimer")) { await api("goals/" + g.id, { method: "DELETE" }); done(); } };
  });
}

function testBox(d, done) {
  dialog("Ajouter un test de VMA", html`<form class="stack"><label class="fl">Test<select name="kind">${Object.entries(d.test_kinds).map(([k, l]) => opt(k, l, "6min"))}</select></label><div class="f two"><label>Date<input name="day" type="date" max="${f.today()}" value="${f.today()}"></label><label data-k="6min effort">Distance (m)<input name="dist" type="number" min="100"></label><label data-k="effort">Temps<input name="time" placeholder="5:10"></label><label data-k="manuel">VMA (km/h)<input name="kmh" type="number" step="0.1"></label></div><footer><button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Enregistrer</button></footer></form>`, (box, close) => {
    const q = $("form", box), draw = () => box.querySelectorAll("[data-k]").forEach(l => { l.hidden = !l.dataset.k.split(" ").includes(q.kind.value); });
    draw(); q.kind.onchange = draw;
    q.onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => { const k = q.kind.value, t = k === "effort" ? f.secs(q.time.value) : null; if (t !== t) throw new Error("Écris le temps comme 5:10."); const r = await api("vma-tests", { body: { kind: k, day: q.day.value, distance_m: k !== "manuel" ? +q.dist.value || null : null, time_s: t, kmh: k === "manuel" ? +q.kmh.value || null : null } }); close(); toast(`Test enregistré : ${f.num(r.vma_kmh, 1)} km/h.`); done(); }); };
  });
}

async function send(files) {
  let n = 0, known = 0;
  const bad = [], t = toast("Import…", false, 0);
  for (const [i, x] of files.entries()) {
    t.textContent = `Import ${i + 1} / ${files.length} : ${x.name}`;
    try { const r = await api("import?name=" + encodeURIComponent(x.name), { raw: x }); n += r.imported.length; known += r.known; bad.push(...r.errors); }
    catch (e) { bad.push(`${x.name} : ${e.message}`); }
  }
  t.remove();
  if (bad.length) dialog("Fichiers non importés", html`<ul class="bullets">${bad.slice(0, 12).map(b => html`<li>${b}</li>`)}</ul>`);
  if (n) await job(() => api("jobs/analyze", { method: "POST" }), `${f.plural(n, "séance")} ajoutée${n > 1 ? "s" : ""}.`);
  else if (!bad.length) toast(known ? "Ces séances étaient déjà là." : "Aucune séance dans ces fichiers.");
}

export default async function (el, { state, put }) {
  const d = await api("settings"), p = d.profile, v = d.values, s = d.sources, theme = localStorage.getItem("theme") || "auto";
  const src = k => html`<small>${p[k] ? "Saisi par toi." : v[k] ? `Vide : ${k === "threshold_pace" ? f.pacek(v[k]) : Math.round(v[k]) + " bpm"} (${s[k]}).` : ""}</small>`;
  const again = async () => { await refreshState(); show(); }, goals = [...d.goals].sort((a, b) => b.primary - a.primary || a.past - b.past);
  el.innerHTML = html`${top("Réglages", state.athlete.name)}<div class="grid free">
    <div class="stack s7">
      ${card("Objectifs", html`<button class="btn sm" data-act="goal">${icon("plus")}Ajouter</button>`, goals.length ? html`<div class="list">${goals.map(g => html`<button type="button" class="row" style="grid-template-columns:1fr auto" data-act="goal" data-id="${g.id}"><span class="nm"><b>${g.label}</b><span>${g.kind_fr}${g.is_race ? ` · ${f.distance(g.distance_m)} · ${f.day(g.date)}` : ` · ${f.num(g.value)} ${d.goal_units[g.kind]}`}</span></span><span class="rv">${g.primary ? html`<span class="pill up">principal</span>` : g.past ? html`<span class="pill">passé</span>` : ""}${g.is_race && (g.target_b || g.target_a) ? html`<span>${f.dur(g.target_a || g.target_b)}</span>` : ""}</span></button>`)}</div>` : html`<p class="lead">Course, trail, volume, régularité ou VMA : ajoute ce que tu prépares.</p>`)}
      <form class="card" id="prof"><div class="ch"><h2>Profil</h2></div><div class="f two">
        <label>Prénom<input name="name" maxlength="60" value="${p.name}"></label><label>Année de naissance<input name="birth_year" type="number" min="1920" max="2020" value="${p.birth_year ?? ""}"></label>
        <label>Sexe<select name="sex">${opt("", "Non précisé", p.sex)}${opt("F", "Femme", p.sex)}${opt("M", "Homme", p.sex)}${opt("X", "Autre", p.sex)}</select><small>Sert uniquement au calcul de charge cardiaque.</small></label><label>Distance de référence (km)<input name="ref_distance_m" type="number" step="any" min="0.4" max="400" value="${p.ref_distance_m / 1000}"><small>Utilisée sans course en vue.</small></label>
        <label>FC max (bpm)<input name="hr_max" type="number" value="${p.hr_max ?? ""}">${src("hr_max")}</label><label>FC de repos (bpm)<input name="hr_rest" type="number" value="${p.hr_rest ?? ""}">${src("hr_rest")}</label>
        <label>FC au seuil (bpm)<input name="lthr" type="number" value="${p.lthr ?? ""}">${src("lthr")}</label><label>Allure au seuil (min/km)<input name="threshold_pace" placeholder="4:40" value="${p.threshold_pace ? f.pace(p.threshold_pace) : ""}">${src("threshold_pace")}</label>
        <label class="w">Zones cardiaques calculées sur<select name="zone_method">${Object.entries(d.zone_methods).map(([k, l]) => opt(k, l, p.zone_method))}</select></label><label class="w" id="ze" ${p.zone_method === "perso" ? "" : html`hidden`}>Limites des zones (4 valeurs en bpm)<input name="zone_edges" placeholder="135, 150, 165, 178" value="${p.zone_edges.join(", ")}"></label>
        <label>Objectif de sommeil<input name="sleep_target_min" placeholder="8:00" value="${Math.floor(p.sleep_target_min / 60)}:${String(p.sleep_target_min % 60).padStart(2, "0")}"></label><label>Sortie longue à partir de (min)<input name="long_run_min" type="number" min="30" max="240" value="${p.long_run_min}"></label>
        <label>Part facile visée (%)<input name="easy_target" type="number" min="50" max="100" value="${Math.round(p.easy_target * 100)}"></label><label>Jour de sortie longue<select name="long_day">${f.DAYS_LONG.map((x, i) => opt(i, x, p.long_day))}</select></label>
        <div class="fl w">Jours où tu peux courir<div class="chips" id="rd">${f.DAYS_LONG.map((x, i) => html`<button type="button" class="chip" data-act="rd" data-v="${i}" aria-pressed="${String(p.run_days.includes(i))}">${x.slice(0, 3)}</button>`)}</div></div></div>
        <p class="err" id="pe"></p><div><button class="btn pri">Enregistrer le profil</button></div></form></div>
    <div class="stack s5">
      ${card("Mes séances", "", html`${tiles([["Activités", f.num(d.counts.activities)], ["Avec détail", f.num(d.counts.detailed)], ["Nuits", f.num(d.counts.nights)]], 3)}
        <div class="line"><label class="btn pri" tabindex="0">${icon("file")}Importer des fichiers<input type="file" id="files" accept=".fit,.gz,.zip" multiple hidden></label></div><p class="note">Fichiers .fit, .fit.gz ou .zip de n'importe quelle montre, y compris l'export complet de Garmin ou de Strava. Ils restent sur cet ordinateur.</p>`)}
      ${card("COROS", html`<span class="pill ${d.coros.connected ? "up" : ""}">${d.coros.connected ? "connecté" : "non connecté"}</span>`, html`${d.coros.connected ? html`<div class="acts"><button class="btn" data-act="sync">Synchroniser</button><button class="btn" data-act="history">Importer mon historique</button><button class="btn" data-act="login">Reconnecter</button></div>` : html`<label class="fl">Région du compte<select id="region">${opt("eu", "Europe", d.coros.region)}${opt("us", "Amérique et reste du monde", d.coros.region)}${opt("cn", "Chine", d.coros.region)}</select></label><div><button class="btn" data-act="login">Connecter mon compte</button></div><p class="note">Apporte les séances, le sommeil, la récupération, et permet d'envoyer le plan sur la montre. Facultatif.</p>`}`)}
      ${card("Tests de VMA", html`<button class="btn sm" data-act="test">${icon("plus")}Ajouter</button>`, d.tests.length ? html`<div class="list">${d.tests.map(t => html`<div class="row" style="grid-template-columns:1fr auto auto"><span class="nm"><b>${f.num(t.vma * 3.6, 1)} km/h</b><span>${f.day(t.date)} · ${t.detail || ""}</span></span><button class="btn sm" data-act="untest" data-v="${t.date}">Supprimer</button></div>`)}</div>` : html`<p class="note">Un test de 6 minutes à fond donne des allures plus justes que l'estimation automatique.</p>`)}
      ${card("Mes zones", d.zone_methods[p.zone_method], table(["Zone", { r: "FC" }, { r: "Allure" }], d.zones.map(z => [html`<b>${z.name}</b>`, z.hr_hi < 900 ? `${Math.round(z.hr_lo)}–${Math.round(z.hr_hi)}` : `> ${Math.round(z.hr_lo)}`, z.fast > 60 && z.slow ? `${f.pace(z.fast)}–${f.pace(z.slow)}` : z.fast > 60 ? "> " + f.pace(z.fast) : "< " + f.pace(z.slow)])))}
      ${card("Athlètes", html`<button class="btn sm" data-act="ath">${icon("plus")}Ajouter</button>`, html`<div class="list">${state.athletes.map(a => html`<div class="row" style="grid-template-columns:1fr auto"><span class="nm"><b>${a.name || "Moi"}</b></span>${a.slug === athlete.get() ? html`<span class="pill up">affiché</span>` : html`<button class="btn sm" data-act="switch" data-v="${a.slug}">Afficher</button>`}</div>`)}</div><p class="note">Chaque athlète a ses propres données, réglages et compte COROS. L'app n'a pas de mot de passe : toute personne qui utilise cet ordinateur voit tous les profils.</p>`)}
      ${card("Affichage", "", seg("theme", [["auto", "Automatique"], ["light", "Clair"], ["dark", "Sombre"]], theme))}
    </div></div>`;
  put();
  const q = $("#prof", el);
  let rd = [...p.run_days];
  q.zone_method.onchange = () => { $("#ze", el).hidden = q.zone_method.value !== "perso"; };
  q.onsubmit = e => { e.preventDefault(); run($(".pri", q), async () => {
    const n = k => q[k].value === "" ? null : +q[k].value, thr = f.secs(q.threshold_pace.value), sl = q.sleep_target_min.value.split(/[:h]/).map(Number);
    $("#pe", el).textContent = "";
    try {
      if (thr !== thr) throw new Error("Écris l'allure au seuil comme 4:40.");
      const r = await api("profile", { method: "PUT", body: { name: q.name.value, sex: q.sex.value || null, birth_year: n("birth_year"), hr_max: n("hr_max"), hr_rest: n("hr_rest"), lthr: n("lthr"), threshold_pace: thr, zone_method: q.zone_method.value, zone_edges: q.zone_edges.value.split(/[ ,;]+/).filter(Boolean).map(Number), sleep_target_min: sl[0] * 60 + (sl[1] || 0), long_run_min: n("long_run_min"), easy_target: n("easy_target") / 100, run_days: rd, long_day: n("long_day"), ref_distance_m: +q.ref_distance_m.value * 1000 } });
      if (r.job) await job(async () => r, "Profil enregistré, analyses recalculées."); else { toast("Profil enregistré."); await again(); }
    } catch (x) { $("#pe", el).textContent = x.message; }
  }); };
  $("#files", el).onchange = e => send([...e.target.files]);
  on(el, {
    goal: x => goalBox(d, d.goals.find(g => g.id === x.id), again), test: () => testBox(d, again), untest: (x, b) => run(b, async () => { await api("vma-tests/" + x.v, { method: "DELETE" }); again(); }),
    rd: (x, b) => { const i = +x.v; rd = rd.includes(i) ? rd.filter(k => k !== i) : [...rd, i].sort(); b.setAttribute("aria-pressed", rd.includes(i)); },
    sync: () => job(() => api("jobs/sync?days=21", { method: "POST" }), "Données à jour."), history: () => job(() => api("jobs/history?days=5000", { method: "POST" }), "Historique importé."),
    login: async () => { const r = $("#region", el); if (r && r.value !== d.coros.region) await api("profile", { method: "PUT", body: { coros_region: r.value } }); loginBox(); },
    theme: x => { if (x.v === "auto") { localStorage.removeItem("theme"); delete document.documentElement.dataset.theme; } else { localStorage.setItem("theme", x.v); document.documentElement.dataset.theme = x.v; } show(); },
    switch: x => { athlete.set(x.v); location.hash = "#/"; location.reload(); },
    ath: () => dialog("Nouvel athlète", html`<form class="stack"><label class="fl">Prénom<input name="name" required maxlength="60"></label><footer><button type="button" class="btn" data-close>Annuler</button><button class="btn pri">Créer</button></footer></form>`, box => { $("form", box).onsubmit = e => { e.preventDefault(); run($(".pri", box), async () => { const r = await api("athletes", { body: { name: e.target.elements.name.value } }); athlete.set(r.slug); location.hash = "#/reglages"; location.reload(); }); }; }),
  });
  if (location.hash.includes("?objectif")) goalBox(d, null, async () => { location.hash = "#/reglages"; await again(); });
}
