import { api, run } from "../api.js";
import { refreshState } from "../app.js";
import * as f from "../format.js";
import { $, card, dialog, html, on, tabs, tiles, toast, top } from "../ui.js";
import { kept } from "./editor.js";
import { TABS } from "./plan.js";

const keep = { cat: "", vma: null, walk: false };
const amount = p => p.unit === "s" ? (p.value >= 60 && p.value % 60 === 0 ? p.value / 60 + " min" : f.num(p.value) + " s") : p.value >= 1000 ? f.num(p.value / 1000, p.value % 1000 ? 1 : 0) + " km" : f.num(p.value) + " m";

function use(w, days, vma) {
  const p = w.params;
  dialog(w.name, html`<p class="lead">${w.objective}</p>${tiles([["Allure", w.fast ? (w.slow && Math.round(w.slow) !== Math.round(w.fast) ? `${f.pace(w.fast)}–${f.pace(w.slow)}` : f.pace(w.fast)) : "au ressenti", w.fast ? "/km" : ""], ["Par répétition", (w.per_rep || "—").replace(" par répétition", "")], ["Récupération", (w.recovery || "—").replace(/^récup /, "")], ["Total", f.km(w.km), "environ " + f.hm(w.time_s / 60)]])}
    ${w.editable ? html`<form class="f two"><label>Répétitions<input name="reps" type="number" min="1" max="20" value="${p.reps}"></label><label>Séries<input name="sets" type="number" min="1" max="5" value="${p.sets}"></label><label>${p.unit === "s" ? "Durée (s)" : "Longueur (m)"}<input name="value" type="number" min="10" max="15000" value="${p.value}"></label><label>Récupération (${p.rec_unit || "s"})<input name="rec" type="number" min="0" max="900" value="${p.rec}"></label></form>` : ""}
    ${days.length ? html`<label class="fl">Placer dans mon plan<select id="day">${days.map(d => html`<option value="${d.date}">${f.dayw(d.date)} : ${d.what ? `à la place de ${d.what}` : "jour libre"}</option>`)}</select></label><div class="prev" id="prev"></div><footer><button class="btn" data-close>Fermer</button><button class="btn pri" id="ok">Mettre dans mon plan</button></footer>` : html`<p class="note">Sans plan en cours, cette séance sert de modèle : crée un plan pour la placer dans ton calendrier.</p>`}`, (box, close) => {
    if (!days.length) return;
    const ok = $("#ok", box), q = $("form", box), op = () => ({ type: "workout", params: { key: w.key, walk: keep.walk, ...(q ? Object.fromEntries([...new FormData(q)].filter(x => x[1] !== "").map(([k, v]) => [k, +v])) : {}) } });
    const look = async () => { try { const r = await api("plan/change", { body: { day: $("#day", box).value, op: op() } }); $("#prev", box).innerHTML = html`${r.changes[0].after.map(x => html`<b>${x.name}</b><span>${x.text} · ${f.km(x.km)}</span>`)}`; ok.disabled = false; } catch (e) { $("#prev", box).innerHTML = html`<span class="err">${e.message}</span>`; ok.disabled = true; } };
    box.addEventListener("change", look); look();
    ok.onclick = () => run(ok, async () => { const r = await api("plan/change", { body: { day: $("#day", box).value, op: op(), keep: true } }); close(); await kept(r, "Séance placée dans ton plan.", refreshState); });
  });
}

// "récup 1:00 trottée (~135 m)" -> "1:00 trottée"
const rest = r => (r || "—").replace(/^récup /, "").replace(/ \(~.*/, "").replace(/ (trottée|marchée).*/, "").replace("effort continu", "aucune");

export default async function (el, { put }) {
  let d;
  const draw = async () => {
    d = await api(`library?walk=${keep.walk}${keep.vma ? "&vma=" + keep.vma : ""}`);
    const items = d.items.filter(w => !keep.cat || w.category === keep.cat);
    el.innerHTML = html`${top("Plan", "", tabs(TABS, "plan/seances"))}
      <div class="top"><div class="chips"><button class="chip" data-act="cat" data-v="" aria-pressed="${String(!keep.cat)}">Toutes</button>${d.categories.map(c => html`<button class="chip" data-act="cat" data-v="${c}" aria-pressed="${String(keep.cat === c)}">${c}</button>`)}</div>
        <div class="line"><label class="line note">Allures pour une VMA de <input id="vma" type="number" step="0.1" min="6" max="26" value="${Math.round(d.vma_kmh * 10) / 10}" style="width:84px;background:var(--card)"> km/h</label></div></div>
      <div class="grid even">${items.map(w => html`<button type="button" class="card s4" data-act="use" data-k="${w.key}" style="text-align:left;gap:10px"><div class="ch"><h3>${w.name}</h3></div><p class="note" style="flex:1">${w.objective}</p><div class="trio"><div><span>Allure</span><b style="font-size:16px">${w.fast ? f.pace(w.fast) + (w.slow && Math.round(w.slow) !== Math.round(w.fast) ? "–" + f.pace(w.slow) : "") : "ressenti"}</b></div><div><span>Récup.</span><b style="font-size:16px">${rest(w.recovery)}</b></div><div><span>Total</span><b style="font-size:16px">${f.km(w.km)}</b></div></div></button>`)}</div>`;
    $("#vma", el).onchange = e => { keep.vma = e.target.value; draw().catch(x => { toast(x.message, true); keep.vma = null; draw(); }); };
  };
  on(el, { cat: q => { keep.cat = q.v; draw(); }, use: q => use(d.items.find(w => w.key === q.k), d.days) });
  await draw();
  put();
}
