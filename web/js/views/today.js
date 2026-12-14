import { api } from "../api.js";
import { gauge, plot, spark } from "../charts.js";
import * as f from "../format.js";
import { $, avatar, card, html, icon, tag, tiles, top } from "../ui.js";

const TONE = { vert: ["up", "var(--up)", "Prêt à t'entraîner"], orange: ["warn", "var(--warn)", "À ménager"], rouge: ["down", "var(--down)", "Récupération nécessaire"] };
const SIGN = { rouge: ["!", "down"], orange: ["!", "warn"], info: ["i", ""] };

export const tsbWord = v => v === null || v === undefined ? ["—", ""] : v > 25 ? ["Très reposé", "warn"] : v > 5 ? ["Frais", "up"] : v > -10 ? ["Équilibré", ""] : v > -30 ? ["En charge", "warn"] : ["Surchargé", "down"];
export const ratioWord = v => v === null || v === undefined ? ["—", ""] : v < 0.8 ? ["sous ton habitude", ""] : v <= 1.3 ? ["bien dosé", "up"] : v <= 1.5 ? ["à surveiller", "warn"] : ["trop vite", "down"];

export const session = c => html`<div class="sess">${tag(c.kind)}<b>${c.name}</b><p>${c.text}</p></div>`;
export const activityRow = a => html`<a class="row" href="#/activites/${a.label_id}">${avatar(a)}<span class="nm"><b>${a.run ? a.headline || a.name : a.name || a.type}</b><span>${f.dayw(a.date)}${a.run && a.name && a.name !== a.headline ? " · " + a.name : ""}</span></span>
  <span class="rv"><b>${a.distance_km ? f.km(a.distance_km) : f.dur(a.duration_s)}</b><span>${a.run && a.avg_pace ? f.pacek(a.avg_pace) : a.distance_km ? f.dur(a.duration_s) : a.avg_hr ? Math.round(a.avg_hr) + " bpm" : ""}</span></span></a>`;

export function goalHero(d) {
  const g = d.goal;
  if (!g) return html`<section class="hero s8"><div class="eyebrow">Objectif</div><div class="mid">Qu'est-ce que tu prépares ?</div>
    <p class="lead">Une course, un trail, un volume par semaine, une VMA ou simplement de la régularité. Les prédictions et le plan s'adaptent à ton choix.</p><div class="acts"><a class="btn pri" href="#/reglages?objectif">Fixer un objectif</a></div></section>`;
  if (!g.is_race) {
    const p = g.progress || {}, dec = g.kind === "regularite" || g.kind === "vma" ? 1 : 0;
    return html`<section class="hero s8"><div class="heroTop"><div><div class="eyebrow">${g.label}</div><div class="big">${f.num(p.now, dec)}<small>${p.unit}</small></div></div>${p.ratio ? html`<span class="pill ${p.ratio >= 1 ? "up" : ""}">${f.pct(p.ratio)} de l'objectif</span>` : ""}</div>
      <div class="tr" style="height:10px;border-radius:5px"><i style="width:${Math.min(100, (p.ratio || 0) * 100)}%;background:var(--up)"></i></div>
      <p class="lead">${g.kind === "vma" ? "VMA d'entraînement actuelle" : "Moyenne des 4 dernières semaines complètes"}, pour un objectif de ${f.num(p.target, p.target % 1 ? 1 : 0)} ${p.unit}.</p></section>`;
  }
  const pr = g.probabilities || {}, p = g.projection, ref = g.target_b || g.target_a, gap = g.estimate && ref ? g.estimate - ref : null;
  return html`<section class="hero s8"><div class="heroTop"><div><div class="eyebrow">${g.label} · ${f.distance(g.distance_m)}${g.ascent_m ? ` · ${f.num(g.ascent_m)} m D+` : ""}</div>
      <div class="big">${g.estimate ? f.dur(g.estimate) : "—"}</div><div class="line" style="margin-top:8px"><span class="eyebrow">si la course avait lieu aujourd'hui</span>${gap !== null ? html`<span class="pill ${gap <= 0 ? "up" : "warn"}">${gap <= 0 ? f.dur(-gap) + " d'avance" : f.dur(gap) + " à gagner"}</span>` : ""}</div></div>
      <div class="end" style="text-align:right"><div class="big" style="font-size:34px">${g.days_left}<small>${g.days_left > 1 ? "jours" : "jour"}</small></div><div class="eyebrow">${f.dayw(g.date)}</div></div></div>
    <div class="trio">${g.target_a ? html`<div><span>Ambitieux</span><b>${f.dur(g.target_a)}</b><em>${pr.A !== undefined && pr.A !== null ? f.pct(pr.A) + " de chances" : f.pacek(g.target_a / g.distance_m * 1000)}</em></div>` : ""}
      ${g.target_b ? html`<div><span>Réaliste</span><b>${f.dur(g.target_b)}</b><em>${pr.B !== undefined && pr.B !== null ? f.pct(pr.B) + " de chances" : f.pacek(g.target_b / g.distance_m * 1000)}</em></div>` : ""}
      ${p ? html`<div><span>Projection le jour J</span><b>${f.dur(p.projected)}</b><em>de ${f.dur(p.low)} à ${f.dur(p.high)}</em></div>` : ""}</div></section>`;
}

export default async function (el, { state, put }) {
  const d = await api("today");
  const title = state.athlete.name ? `Bonjour ${state.athlete.name}` : "Aujourd'hui", long = new Date().toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  if (!state.has_data) { el.innerHTML = html`${top(title, long[0].toUpperCase() + long.slice(1))}<div class="grid">
    ${[["1", "Ajoute tes séances", "Importe les fichiers FIT de ta montre, quelle que soit la marque, ou connecte ton compte COROS.", "reglages", "Ajouter mes séances"], ["2", "Dis ce que tu prépares", "Une course, un trail, un volume par semaine, une VMA ou simplement de la régularité.", "reglages?objectif", d.goal ? "Modifier mes objectifs" : "Fixer un objectif"], ["3", "Construis ton plan", "Il part de ton volume actuel et de tes jours disponibles, et se modifie à tout moment.", "plan/nouveau", "Créer un plan"]].map(([n, t, x, h, b], i) => html`<section class="${i ? "card" : "hero"} s4"><div class="mid">${n}</div><div class="ch"><h2>${t}</h2></div><p class="lead" style="flex:1">${x}</p><div><a class="btn ${i ? "" : "pri"}" href="#/${h}">${b}</a></div></section>`)}</div>`; return; }
  const r = d.readiness, t = TONE[r.level] || ["", "var(--c6)", "Forme du jour"], w = d.week, l = d.load, [tw, tt] = tsbWord(l.tsb), [rw, rt] = ratioWord(l.ratio), res = d.race_result;
  const courses = d.today.courses, done = d.today.done;
  const todayCard = html`<section class="card s4">
    <div class="ch"><h2>${done.length ? "Fait aujourd'hui" : courses.length ? "Séance du jour" : d.today.in_plan ? "Repos aujourd'hui" : "Aujourd'hui"}</h2>${courses.length && !done.length ? html`<span class="aside">${f.km(courses.reduce((a, c) => a + c.km, 0), 0)}</span>` : ""}</div>
    ${done.length ? html`<div class="list">${done.map(activityRow)}</div>` : courses.length ? courses.map(session) : d.next ? html`<div><p class="note">Prochaine séance, ${f.ago(d.next.date) === "demain" ? "demain" : f.dayw(d.next.date)}</p></div>${d.next.courses.map(session)}` : html`<p class="lead">Aucune séance prévue. <a class="link" href="#/plan/nouveau">Créer un plan</a></p>`}
    ${r.score !== null && r.score !== undefined ? html`<div style="display:grid;grid-template-columns:104px 1fr;gap:14px;align-items:center;border-top:1px solid var(--line);padding-top:16px"><div style="position:relative">${gauge(r.score, t[1], 104)}<div style="position:absolute;inset:auto 0 0;text-align:center" class="mid">${r.score}</div></div>
      <div><b style="font-weight:600">${t[2]}</b><p class="note">${r.reasons?.[0] || r.advice || ""}</p></div></div>` : ""}</section>`;
  el.innerHTML = html`${top(title, long[0].toUpperCase() + long.slice(1), state.pending ? html`<a class="btn pri" href="#/plan">${f.plural(state.pending, "changement")} à envoyer</a>` : "")}
  <div class="grid even">
    ${res ? html`<section class="card s12"><div class="ch"><h2>${res.goal.label} : résultat</h2><span class="aside">${f.dayw(res.goal.date)}</span></div>${tiles([["Temps", f.dur(res.time_s), res.measured ? "mesuré sur ta course" : "saisi"], ["Allure", f.pacek(res.pace)], ["Objectif", res.reached ? (res.reached === "A" ? "Ambitieux atteint" : "Réaliste atteint") : "Non atteint", "", {}], ["Et maintenant ?", html`<a class="link" href="#/reglages">Nouvel objectif</a>`]], 4)}</section>` : ""}
    ${goalHero(d)}${todayCard}
    <section class="card s8"><div class="ch"><h2>Ma semaine</h2><a class="link" href="#/plan">Voir le plan</a></div><div id="wk"></div>
      ${tiles([["Kilomètres", f.num(w.done_km, 1), w.planned_km ? `sur ${f.num(w.planned_km)} prévus` : ""], ["Séances", `${w.n_done}${w.n_planned ? " / " + w.n_planned : ""}`, w.n_quality ? `dont ${w.n_quality} de qualité` : ""], ["Temps", f.hm(w.hours * 60), "tous sports"], ["Charge", f.num(w.load), l.usual_week ? `habitude ${f.num(l.usual_week)}` : ""]], 4)}</section>
    <section class="card s4"><div class="ch"><h2>Charge d'entraînement</h2><a class="link" href="#/forme">Détails</a></div>
      <div class="line" style="justify-content:space-between"><div><div class="mid">${tw}</div><p class="note">fraîcheur ${f.signed(l.tsb)}</p></div>${spark(l.spark?.ctl || [], "var(--c1)", 110, 40)}</div>
      ${tiles([["Forme", f.num(l.ctl), l.ctl_change !== null ? f.signed(l.ctl_change, 1) + " en 4 sem." : "", { help: "Charge moyenne des 6 dernières semaines : ce que ton corps a l'habitude d'encaisser." }], ["Fatigue", f.num(l.atl), "7 derniers jours", { help: "Charge moyenne de la dernière semaine. Fraîcheur = forme moins fatigue." }], ["Semaine / habitude", f.num(l.ratio, 2), rw, { tone: rt, help: "Charge récente rapportée à ton habitude. Entre 0,8 et 1,3 la progression est sûre ; au-delà de 1,5 le risque de blessure monte." }], ["Semaine", f.num(l.week), l.usual_week ? f.signed((l.week / l.usual_week - 1) * 100) + " %" : ""]])}</section>
    ${card("Dernières séances", html`<a class="link" href="#/activites">Toutes</a>`, html`<div class="list">${d.recent.map(activityRow)}</div>`, "s6")}
    <div class="stack s6">
      ${d.alerts.length ? card("À savoir", "", html`<div>${d.alerts.map(a => { const [s, c] = SIGN[a.level] || ["i", ""]; return html`<div class="say"><i class="${c}">${s}</i><div><b>${a.title}</b><p>${a.detail}</p>${a.advice ? html`<p>→ ${a.advice}</p>` : ""}</div></div>`; })}</div>`) : ""}
      ${d.report ? card("Bilan de la semaine passée", `${f.day(d.report.week)} – ${f.day(d.report.end)}`, html`<ul class="bullets">${[...d.report.summary, ...d.report.proposals].map(x => html`<li>${x}</li>`)}</ul>`) : ""}
      ${d.other_goals.length ? card("Autres objectifs", html`<a class="link" href="#/reglages">Gérer</a>`, html`<div class="bars">${d.other_goals.map(g => g.progress ? html`<div class="br"><span class="n">${g.label}</span><span class="v"><em>${f.num(g.progress.now, 1)} / ${f.num(g.progress.target)}</em>${f.pct(g.progress.ratio)}</span><div class="tr"><i style="width:${Math.min(100, (g.progress.ratio || 0) * 100)}%;background:var(--c1)"></i></div></div>`
        : html`<div class="br"><span class="n">${g.label}</span><span class="v"><em>${f.distance(g.distance_m)}</em>${f.day(g.date)}</span></div>`)}</div>`) : ""}
    </div>
  </div>`;
  put();
  plot($("#wk", el), {
    x: w.days.map(x => x.date), height: 170, yfmt: v => f.num(v), min: 0, max: w.planned_km || w.done_km ? undefined : 10, xfmt: x => f.DAYS[f.wday(x)], tipx: f.dayw, mark: f.wday(d.date), label: "Kilomètres prévus et courus, jour par jour", table: false,
    series: [{ name: "Prévu", type: "ghost", y: w.days.map(x => x.planned_km), fmt: v => f.km(v) }, { name: "Couru", type: "bar", color: "var(--c1)", y: w.days.map(x => x.done_km), fmt: v => f.km(v) }],
    tip: i => w.days[i].planned.map(p => p.name).join(" + ") || (w.days[i].done_km ? "" : "Repos"),
  });
}
