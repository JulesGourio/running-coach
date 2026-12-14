// Sessions outside the plan: on the calendar, moved, removed, and sent to COROS (with or without a date).
import { api, run } from "../api.js";
import { job, loginBox } from "../app.js";
import * as f from "../format.js";
import { $, confirmBox, dialog, html, profile, tag, toast } from "../ui.js";
import { facts, steps } from "./today.js";
export { pctText } from "./today.js";

export const NOTE_COROS = "COROS ne permet pas de retirer une séance depuis l'app : une séance envoyée se supprime dans l'app COROS.";

// Sends a session to COROS after showing what goes. `what`: { params } for a catalogue session, or { sid } for one of the calendar.
export async function toCoros(what, where, day, coros, done) {
  if (!coros) return loginBox();
  try {
    const r = await api("free/coros", { body: { where, day, ...what } });
    const yes = await confirmBox(where === "date" ? "Programmer sur COROS ?" : "Garder dans ta bibliothèque COROS ?",
      where === "date" ? `« ${r.name} » arrive sur ta montre pour le ${f.dayw(day)}. ${NOTE_COROS}` : `« ${r.name} » s'ajoute à tes séances COROS, sans date : tu la lances depuis la montre quand tu veux. ${NOTE_COROS}`,
      where === "date" ? "Programmer" : "Ajouter");
    if (!yes) return;
    await job(() => api("free/coros", { body: { where, day, ...what, keep: true } }), where === "date" ? "Séance programmée sur COROS." : "Séance ajoutée à ta bibliothèque COROS.");
    await done?.();
  } catch (e) { toast(e.message, true); }
}

// The panel of a session put on the calendar outside the plan.
export function freeBox(x, coros, done) {
  const sent = x.sent || [];
  dialog(`${f.DAYS_LONG[f.wday(x.date)]} ${f.day(x.date)}`, html`<div><div class="line" style="margin-bottom:5px">${tag(x.kind)}<span class="pill">Hors plan</span></div><h2 style="font-size:22px">${x.name}</h2></div>${facts(x)}${profile(x, 96)}${steps(x)}${x.description ? html`<p class="lead">${x.description}</p>` : ""}
    ${sent.length ? html`<p class="note">${sent.map(y => y.where === "date" ? `Programmée sur COROS pour le ${f.day(y.date)}.` : "Dans ta bibliothèque COROS.").join(" ")} ${NOTE_COROS}</p>` : ""}
    <div class="f two"><label>Changer de jour<input type="date" id="fd" value="${x.date}" min="${f.today()}"></label></div>
    <div class="acts wrap"><button class="btn" id="fc">Programmer sur COROS</button><button class="btn" id="fl">Garder dans ma bibliothèque COROS</button></div>
    <footer><button class="btn dan" id="rm" style="margin-right:auto">Retirer du calendrier</button><button class="btn" data-close>Fermer</button><button class="btn pri" id="mv" disabled>Déplacer</button></footer>`, (box, close) => {
    const d = $("#fd", box), mv = $("#mv", box);
    d.oninput = () => { mv.disabled = !d.value || d.value === x.date; };
    mv.onclick = () => run(mv, async () => { await api("free/" + x.id, { method: "PUT", body: { day: d.value } }); close(); toast(`Séance déplacée : ${f.dayw(d.value)}`); await done(); });
    $("#rm", box).onclick = e => run(e.target, async () => { await api("free/" + x.id, { method: "DELETE" }); close(); toast("Séance retirée de ton calendrier."); await done(); });
    $("#fc", box).onclick = () => { close(); toCoros({ sid: x.id }, "date", d.value || x.date, coros, done); };
    $("#fl", box).onclick = () => { close(); toCoros({ sid: x.id }, "library", null, coros, done); };
  });
}
