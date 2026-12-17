import { api } from "../api.js";
import * as f from "../format.js";
import { card, html, table, top } from "../ui.js";

const FROM = { coros: ["var(--c4)", "COROS"], app: ["var(--c1)", "Calcul de l'app"], you: ["var(--c3)", "Toi"], claude: ["var(--c5)", "Claude"] };
export const from = k => html`<span class="tag"><i style="background:${FROM[k][0]}"></i>${FROM[k][1]}</span>`;
const what = p => p.kind === "reps" ? `${p.n} × ${f.num(p.meters)} m à ${f.pacek(p.pace)}` : `${f.km(p.meters / 1000)} sans pause à ${f.pacek(p.pace)}`;

// The sessions behind the training VMA.
export const proofs = v => html`<div class="list">${v.preuves.map(p => html`<a class="row" style="grid-template-columns:1fr auto" href="#/activites/${p.label_id}"><span class="nm"><b>${what(p)}</b><span>${f.dayw(p.date)}${p.raw - p.vma > 0.005 ? " · compte un peu moins, car ancienne" : ""}</span></span><span class="rv"><b>${f.num(p.vma * 3.6, 1)} km/h</b>${p.used && v.source === "allures" ? html`<span class="pill up">retenue</span>` : ""}</span></a>`)}</div>`;

export default async function (el, { state, put }) {
  const d = state.has_data ? await api("progress") : null, v = d?.vma, kmh = x => x ? f.num(x * 3.6, 1) + " km/h" : "—";
  const rows = [
    ["Séances, distances, allures, FC, sommeil, VFC", "coros", "Mesurés par ta montre, ou lus dans les fichiers FIT que tu importes."],
    ["VO₂max, allure au seuil, ratio de charge, récupération", "coros", "Calculés par COROS avec sa propre méthode. L'app les affiche sans les changer. L'allure au seuil peut être saisie dans les réglages."],
    ["VMA d'entraînement", "coros", "Celle de COROS (son VO₂max divisé par 3,5), sauf si tu as saisi ta propre VMA ou fait un test récent : ils passent avant. Sans COROS, l'app la déduit de tes meilleures séances, de ta fréquence cardiaque ou de ton allure au seuil."],
    ["Temps de course estimés", "app", "Milieu de trois valeurs : le calcul sur ta VMA, le calcul sur ton allure au seuil et la prédiction de COROS. Au-delà de 45 minutes d'effort, les deux calculs sont rallongés si ton volume hebdomadaire est court pour la distance."],
    ["Projection le jour J et chances", "app", "Niveau d'aujourd'hui, amélioré au rythme de tes dernières semaines ou de 0,4 % par semaine, avec une marge d'erreur."],
    ["Allures d'entraînement et plans", "app", "Pourcentages de ta VMA et de ton allure au seuil, selon des règles d'entraînement courantes."],
    ["Type de séance, constats, note sur 10", "app", "Reconnus d'après ce que tu as couru (tours de la montre, vitesse). La note compare la séance au plan."],
    ["Forme, fatigue, fraîcheur", "app", "Charge moyenne de 6 semaines et de 7 jours, calculée sur l'allure et la fréquence cardiaque."],
    ["Forme du jour, alertes, bilan de semaine", "app", "Règles sur ton sommeil, ta VFC, ta FC de repos et ta charge, comparés à tes valeurs habituelles."],
    ["Records", "app", "Meilleur temps sur la distance n'importe où dans une sortie, sur les séances lues en détail. Pour les autres, seule l'allure moyenne est connue : le record est marqué « au moins »."],
    ["Objectif, temps visé, profil, tests", "you", "Ce que tu saisis passe toujours avant un calcul."],
    ["Mot du coach", "claude", "Le seul texte écrit par une IA, et seulement quand tu demandes à Claude de commenter une séance."],
  ];
  el.innerHTML = html`${top("D'où viennent les chiffres", "", html`<a class="btn" href="#/progres">Retour à Progrès</a>`)}<div class="grid">
    <section class="hero s12"><p class="lead">L'app calcule tout sur cet ordinateur, avec des règles fixes : les mêmes séances donnent toujours le même résultat. Aucune IA n'intervient dans les chiffres.</p></section>
    ${v?.retenue ? card("Ta VMA d'entraînement, pas à pas", kmh(v.retenue), html`${v.source === "allures" && v.preuves.length ? proofs(v) : ["coros", "saisie", "test"].includes(v.source) ? html`<p class="lead">${v.source === "coros" ? "C'est la VMA de COROS (son VO₂max divisé par 3,5)." : v.source === "saisie" ? "C'est la VMA que tu as saisie." : "C'est ton dernier test."} Tes séances de fractionné ne servent pas à la fixer : elles sont rarement courues à fond.</p>` : html`<p class="lead">Pas encore de séance rapide récente : la valeur vient ${v.source === "coros" ? "de COROS" : v.source === "saisie" ? "de la valeur que tu as saisie" : v.source === "seuil" ? "de ton allure au seuil" : v.source === "cardio" ? "de la relation entre ta vitesse et ta fréquence cardiaque" : "de ton test"}.</p>`}`, "s7") : ""}
    ${v?.retenue ? card("Ce que disent les autres méthodes", "pour comparer", html`<div class="bars">${[["Ton test", v.test?.vma, "you"], ["Allure au seuil", v.seuil, "coros"], ["VO₂max", v.vo2max, "coros"], ["Vitesse et fréquence cardiaque", v.cardio, "app"], ["Test progressif (VAMEVAL)", v.peak?.vma, "you"]].filter(x => x[1]).map(([n, x, k]) => html`<div class="br"><span class="n">${n} ${from(k)}</span><span class="v">${kmh(x)}</span></div>`)}</div><p class="note">La méthode par fréquence cardiaque ne sert que s'il n'y a aucune séance rapide : le capteur au poignet se trompe souvent sur les efforts courts.</p>`, "s5") : ""}
    ${card("Chaque chiffre et son origine", "", table(["Chiffre", "Origine", "Comment"], rows.map(([n, k, t]) => [html`<b>${n}</b>`, from(k), html`<span class="wraptxt">${t}</span>`])), "s12")}</div>`;
  put();
}
