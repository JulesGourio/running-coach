// The catalogue of typical sessions: paces and % of VMA for this athlete, then on the calendar, in the plan or on COROS.
import { api, run } from "../api.js";
import { refreshState } from "../app.js";
import * as f from "../format.js";
import { $, dialog, famColor, html, on, profile, seg, tabs, toast, top } from "../ui.js";
import { kept, later } from "./editor.js";
import { NOTE_COROS, toCoros } from "./free.js";
import { TABS } from "./plan.js";
import { facts, pctText, steps } from "./today.js";

const keep = { cat: "", vma: null, walk: false };

// "récup 1:00 trottée (~135 m)" -> "1:00 trottée"
const rest = r => (r || "—").replace(/^récup /, "").replace(/ \(~.*/, "").replace(/ (trottée|marchée).*/, "").replace("effort continu", "aucune");
const paceText = w => w.fast ? f.pace(w.fast) + (w.slow && Math.round(w.slow) !== Math.round(w.fast) ? "–" + f.pace(w.slow) : "") : "ressenti";

// What the VMA used here is, and why a ramp test gives more.
function vmaNote(d) {
  const t = f.num(d.training_kmh, 1);
  if (d.typed) return html`Allures calculées pour <b>${f.num(d.vma_kmh, 1)} km/h</b>, la VMA que tu as saisie : seul cet écran change, ton plan garde ta VMA d'entraînement (${t} km/h).`;
  return html`Allures calculées pour ta <b>VMA d'entraînement : ${t} km/h</b>${d.source ? ` (d'après ${d.source})` : ""}. ${d.ramp_kmh && d.ramp_kmh > d.training_kmh + 0.2 ? `Ta vitesse maximale atteinte en test progressif est plus haute (${f.num(d.ramp_kmh, 1)} km/h) : ` : "Une VMA de test progressif (VAMEVAL, Léger) est souvent plus haute : "}elle mesure une vitesse tenue une minute en fin de test, alors qu'une répétition de 3 à 5 min se court plutôt vers 95 % de cette valeur. Les séances s'appuient donc sur ce que tu tiens vraiment.`;
}

function use(w, d, coros) {
  const p = w.params, plan = d.days.length > 0, st = { level: 0 };
  const params = box => {
    const q = $("form", box);
    return { key: w.key, walk: keep.walk, level: st.level, ...(keep.vma ? { vma_kmh: +keep.vma } : {}),
      ...(q ? Object.fromEntries([...new FormData(q)].filter(x => x[1] !== "").map(([k, v]) => [k, +v])) : {}) };
  };
  const minDay = f.today(), maxDay = f.addDays(minDay, 366);
  dialog(w.name, html`<div><div class="line" style="margin-bottom:5px"><span class="tag"><i style="background:${famColor(w.name)}"></i>${w.category}</span>${w.pct ? html`<span class="pill">${pctText(w.pct)}</span>` : ""}</div><p class="lead">${w.objective}</p></div>
    <div style="display:flex;flex-direction:column;gap:6px;align-items:flex-start"><span class="note">Difficulté</span>${seg("lvl", ["-1", "0", "1"].map(k => [k, d.levels[k]]), "0")}</div>
    ${w.editable ? html`<form class="f two"><label>Répétitions<input name="reps" type="number" min="1" max="20" value="${p.reps}"></label><label>Séries<input name="sets" type="number" min="1" max="5" value="${p.sets}"></label><label>${p.unit === "s" ? "Durée (s)" : "Longueur (m)"}<input name="value" type="number" min="10" max="15000" value="${p.value}"></label><label>Récupération (${p.rec_unit || "s"})<input name="rec" type="number" min="0" max="900" value="${p.rec}"></label></form>` : ""}
    <div id="look" aria-live="polite"></div>
    <h3 style="font-size:15px;margin:6px 0 -4px">Où la mettre</h3>
    <div class="f two"><label>Jour<input type="date" id="day" value="${f.addDays(minDay, 1)}" min="${minDay}" max="${maxDay}"></label>
      ${plan ? html`<label>Dans mon plan<select id="pday">${d.days.map(x => html`<option value="${x.date}">${f.dayw(x.date)} : ${x.what ? `à la place de ${x.what}` : "jour libre"}</option>`)}</select></label>` : ""}</div>
    <div class="acts wrap"><button class="btn pri" id="cal">Mettre dans mon calendrier</button>${plan ? html`<button class="btn" id="inplan">Mettre dans mon plan</button>` : ""}</div>
    <div class="acts wrap"><button class="btn" id="cd">Programmer sur COROS</button><button class="btn" id="cl">Garder dans ma bibliothèque COROS</button></div>
    <p class="note">« Mon calendrier » : la séance s'affiche dans Aujourd'hui et Plan, hors plan, sans rien changer au plan${plan ? " ; « Mon plan » la met à la place de ce qui était prévu ce jour-là" : ""}. Sur COROS, « Programmer » la met à la date choisie (90 jours au plus), « Bibliothèque » la garde sans date. ${NOTE_COROS}</p>
    <footer><button class="btn" data-close>Fermer</button></footer>`, (box, close) => {
    const look = async () => {
      try {
        const r = await api("free/preview", { body: { params: params(box) } }), c = r.course;
        $("#look", box).innerHTML = html`<div class="prev-course">${facts(c)}${profile(c, 70)}${steps(c)}</div>`;
      } catch (e) { $("#look", box).innerHTML = html`<p class="err">${e.message}</p>`; }
    };
    const soon = later(look);
    on(box, { lvl: q => { st.level = +q.v; box.querySelectorAll('[data-act="lvl"]').forEach(b => b.setAttribute("aria-pressed", String(b.dataset.v === q.v))); look(); } });
    box.querySelector("form")?.addEventListener("input", soon);
    look();
    const day = () => $("#day", box).value;
    $("#cal", box).onclick = e => run(e.target, async () => {
      if (!day()) throw new Error("Choisis un jour.");
      await api("free", { body: { day: day(), params: params(box) } });
      close(); toast(`Séance ajoutée à ton calendrier : ${f.dayw(day())}`); await refreshState();
    });
    $("#cd", box).onclick = () => { if (!day()) return toast("Choisis un jour.", true); const x = params(box), dd = day(); close(); toCoros({ params: x }, "date", dd, coros); };
    $("#cl", box).onclick = () => { const x = params(box); close(); toCoros({ params: x }, "library", null, coros); };
    if (plan) $("#inplan", box).onclick = e => run(e.target, async () => {
      const pd = $("#pday", box).value, op = { type: "workout", params: params(box) };
      const r = await api("plan/change", { body: { day: pd, op, keep: true } });
      close(); await kept(r, "Séance placée dans ton plan.", refreshState);
    });
  });
}

export default async function (el, { put }) {
  let d, coros = false;
  const draw = async () => {
    const [lib, fr] = await Promise.all([api(`library?walk=${keep.walk}${keep.vma ? "&vma=" + keep.vma : ""}`), api("free").catch(() => ({ coros: false }))]);
    d = lib; coros = fr.coros;
    const items = d.items.filter(w => !keep.cat || w.category === keep.cat);
    el.innerHTML = html`${top("Plan", "", tabs(TABS, "plan/seances"))}
      <section class="card s12 vma-note"><div class="line" style="justify-content:space-between;gap:12px;flex-wrap:wrap"><p class="note" style="flex:1 1 320px;margin:0">${vmaNote(d)}</p>
        <label class="line note" style="gap:8px">VMA<input id="vma" type="number" step="0.1" min="6" max="26" value="${Math.round(d.vma_kmh * 10) / 10}" style="width:84px;background:var(--card)"> km/h${d.typed ? html`<button type="button" class="btn sm" id="reset">Revenir à ${f.num(d.training_kmh, 1)}</button>` : ""}</label></div></section>
      <div class="top"><div class="chips"><button class="chip" data-act="cat" data-v="" aria-pressed="${String(!keep.cat)}">Toutes</button>${d.categories.map(c => html`<button class="chip" data-act="cat" data-v="${c}" aria-pressed="${String(keep.cat === c)}">${c}</button>`)}</div></div>
      <div class="grid even">${items.map(w => html`<button type="button" class="card s4" data-act="use" data-k="${w.key}" style="text-align:left;gap:10px"><div><h3>${w.name}</h3><div class="line" style="margin-top:7px;min-height:24px"><span class="tag"><i style="background:${famColor(w.name)}"></i>${w.category}</span>${w.pct ? html`<span class="pill">${pctText(w.pct)}</span>` : ""}</div></div><p class="note" style="flex:1">${w.objective}</p><div class="trio"><div><span>Allure</span><b style="font-size:16px">${paceText(w)}</b></div><div><span>Récup.</span><b style="font-size:16px">${rest(w.recovery)}</b></div><div><span>Total</span><b style="font-size:16px">${f.km(w.km)}</b></div></div></button>`)}</div>`;
    $("#vma", el).onchange = e => { const old = keep.vma; keep.vma = e.target.value && Math.abs(+e.target.value - d.training_kmh) > 0.05 ? e.target.value : null; draw().catch(x => { toast(x.message, true); keep.vma = old; draw(); }); };
    const r = $("#reset", el); if (r) r.onclick = () => { keep.vma = null; draw(); };
  };
  on(el, { cat: q => { keep.cat = q.v; draw(); }, use: q => use(d.items.find(w => w.key === q.k), d, coros) });
  await draw();
  put();
}
