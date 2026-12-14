// Frame of the app: navigation, athlete, synchronisation.
import { api, athlete, follow, run } from "./api.js";
import { $, dialog, empty, html, icon, on, toast } from "./ui.js";

const TABS = [["", "Aujourd'hui", "today"], ["activites", "Activités", "list"], ["forme", "Forme", "form"], ["progres", "Progrès", "up"], ["plan", "Plan", "plan"]];
const VIEWS = {
  "": "today", activites: "activities", "activites/*": "activity", forme: "load", "forme/recuperation": "recovery", "forme/sommeil": "sleep",
  progres: "progress", "progres/volume": "volume", plan: "plan", "plan/seances": "library", "plan/nouveau": "generator", "plan/course": "raceday", reglages: "settings",
};
const main = $("#main"), tools = $("#tools");
let state = null, visit = 0;

export async function refreshState() {
  state = await api("state");
  bar();
  return state;
}

function bar() {
  const root = location.hash.replace(/^#\/?/, "").split("/")[0];
  $("#nav").innerHTML = html`${TABS.map(([h, l, i]) => html`<a href="#/${h}" ${h === root ? html`aria-current="page"` : ""}>${icon(i)}<span>${l}</span></a>`)}`;
  if (!state) return;
  const who = state.athletes.length > 1;
  tools.innerHTML = html`${who ? html`<select class="who" aria-label="Athlète">${state.athletes.map(a => html`<option value="${a.slug}" ${a.slug === athlete.get() ? html`selected` : ""}>${a.name || "Moi"}</option>`)}</select>` : ""}
    ${state.coros ? html`<button class="ib" data-act="sync" title="Synchroniser avec COROS" aria-label="Synchroniser avec COROS">${icon("sync")}</button>` : ""}
    <a class="ib" href="#/reglages" title="Réglages" aria-label="Réglages">${icon("gear")}</a>`;
  if (who) $(".who").onchange = e => { athlete.set(e.target.value); if (/^#\/activites\/./.test(location.hash)) location.hash = "#/activites"; else location.reload(); if (location.hash === "#/activites") location.reload(); };
}

// Runs a long operation started by `start()`; keeps the user informed, then draws the screen again.
export async function job(start, done = "Terminé.") {
  const t = toast("En cours…", false, 0);
  $("[data-act=sync]")?.classList.add("busy");
  try {
    const j = await follow((await start()).job, j => { t.textContent = `${j.name} : ${j.log.at(-1) || "en cours…"}`; });
    toast(done);
    await refreshState();
    show();
    return j;
  } catch (e) {
    if (e.login) loginBox(); else toast(e.message, true);
  } finally { t.remove(); $("[data-act=sync]")?.classList.remove("busy"); }
}
export const loginBox = () => dialog("Connexion à COROS", html`<p class="lead">La page de connexion de COROS va s'ouvrir dans ton navigateur. Ton mot de passe reste chez COROS : l'app ne garde qu'une autorisation, sur cet ordinateur.</p>
  <footer><button class="btn" data-close>Plus tard</button><button class="btn pri" data-go>Se connecter</button></footer>`, (box, close) => {
  $("[data-go]", box).onclick = () => { close(); job(() => api("jobs/login", { method: "POST" }), "Compte COROS connecté."); };
});

on(tools, { sync: () => job(() => api("jobs/sync?days=21", { method: "POST" }), "Données à jour.") });

export async function show() {
  const parts = decodeURIComponent(location.hash.replace(/^#\/?/, "")).split("?")[0].split("/"), key = parts.join("/"), n = ++visit;
  const name = VIEWS[key] ?? (parts.length === 2 && VIEWS[parts[0] + "/*"]) ?? null;
  bar();
  if (!name) { location.hash = "#/"; return; }
  const el = document.createElement("div");
  el.innerHTML = '<div class="top"></div><div class="grid"><div class="sk s8"></div><div class="sk s4"></div></div>';
  // the old screen stays until the new one is ready, unless that takes long
  const later = setTimeout(() => n === visit && main.replaceChildren(el), 250);
  try {
    if (!state) await refreshState();
    const view = (await import(`./views/${name}.js`)).default;
    const put = () => { clearTimeout(later); if (n === visit && el.parentNode !== main) { main.replaceChildren(el); window.scrollTo(0, 0); } };
    await view(el, { arg: parts[1], state, put });
    put();
  } catch (e) {
    clearTimeout(later);
    if (n !== visit) return;
    console.error(e);
    el.innerHTML = empty("Cet écran n'a pas pu s'afficher", e.message, html`<button class="btn pri" data-act="again">Réessayer</button>`);
    on(el, { again: show });
    main.replaceChildren(el);
  }
}

export const nodata = () => empty("Pas encore de séance", "Connecte ton compte COROS ou importe des fichiers FIT : toutes les montres savent les exporter (Garmin, Suunto, Polar, Wahoo, Coros…).",
  html`<a class="btn pri" href="#/reglages">Ajouter mes séances</a>`);

window.addEventListener("hashchange", () => { $("#dialog").close(); show(); });


// "?" buttons: their explanation, next to them, until the next click.
document.addEventListener("click", e => {
  const b = e.target.closest?.("[data-help]"), old = $("#help"), same = old?.owner === b;
  old?.remove();
  if (!b || same) return;
  const t = document.createElement("div"), r = b.getBoundingClientRect();
  t.id = "help"; t.className = "tip"; t.role = "status"; t.owner = b; t.textContent = b.dataset.help;
  document.body.append(t);
  t.style.left = Math.max(8, Math.min(innerWidth - t.offsetWidth - 8, r.left - 20)) + "px";
  t.style.top = r.bottom + scrollY + 8 + "px";
});
show();
