// Choosing a race time: type it, step it or slide it, and see at once what the app thinks of it.
import * as f from "../format.js";
import { $, html, icon } from "../ui.js";

// what the chances of the time aimed at mean, in words
export const reach = c => c === null || c === undefined ? null : c >= 0.75 ? ["up", "à ta portée"] : c >= 0.4 ? ["", "jouable"] : c >= 0.15 ? ["warn", "ambitieux"] : ["down", "hors de portée d'ici là"];
export const chance = (odds, t) => {
  if (!odds?.length) return null;
  const i = odds.findIndex(o => o[0] >= t);
  if (i < 0) return 1;
  if (!i) return odds[0][1];
  const [a, pa] = odds[i - 1], [b, pb] = odds[i];
  return pa + (pb - pa) * (t - a) / (b - a);
};
const step = m => m > 30000 ? 60 : m > 12000 ? 30 : m > 7000 ? 15 : 5;
// the time proposed when the athlete has none: the projection, or today's level, on a round number
export const proposed = d => { const t = d.projection?.projected || d.estimate, s = d.meters > 12000 ? 60 : 10; return t ? Math.ceil(t / s) * s : null; };

// `d`: { meters, estimate, projection, odds, value }; `change(seconds or null, valid)` after each move. Returns get().
export function aimBox(box, d, change) {
  const s = step(d.meters), base = d.projection?.projected || d.estimate, lo = base ? Math.round(base * 0.92 / s) * s : 0, hi = base ? Math.round(Math.max(d.estimate || 0, base) * 1.09 / s) * s : 0;
  let t = d.value || null;
  const at = x => Math.min(98, Math.max(2, (x - lo) / (hi - lo) * 100)), close = d.projection && Math.abs(at(d.estimate) - at(d.projection.projected)) < 24;
  box.innerHTML = html`<div class="aim"><div class="aimrow"><button type="button" class="ib" data-k="-1" aria-label="Plus rapide">${icon("minus")}</button><input name="aim" inputmode="text" autocomplete="off" aria-label="Temps visé" placeholder="${f.dur(proposed(d) || d.meters * 0.3)}"><button type="button" class="ib" data-k="1" aria-label="Plus lent">${icon("plus")}</button></div>
    ${base ? html`<div class="scale"><input type="range" min="${lo}" max="${hi}" step="${s}" aria-label="Régler le temps visé">${d.projection ? html`<span style="left:${at(d.projection.projected)}%${close ? ";transform:translateX(-92%)" : ""}">le jour J <b>${f.dur(d.projection.projected)}</b></span>` : ""}<span style="left:${at(d.estimate)}%${close ? ";transform:translateX(-8%)" : ""}">aujourd'hui <b>${f.dur(d.estimate)}</b></span></div>` : ""}<p class="odds" aria-live="polite"></p></div>`;
  const inp = $("[name=aim]", box), range = $("[type=range]", box), say = $(".odds", box);
  const show = from => {
    if (from !== "text") inp.value = t ? f.dur(t) : "";
    if (range && from !== "range") range.value = t || proposed(d);
    const p = chance(d.odds, t), r = reach(p), pace = t && f.pacek(t / d.meters * 1000);
    say.innerHTML = t !== t ? html`<span class="err">${f.AIM_HELP}</span>` : !t ? html`Sans temps visé, l'app suit simplement ton niveau.` : r ? html`<b class="${r[0]}">${r[1][0].toUpperCase() + r[1].slice(1)}</b> : environ ${f.pct(Math.min(0.95, Math.max(0.05, p)))} de chances si tu suis ta préparation. Il faudra tenir <b>${pace}</b>.` : d.estimate ? html`<b>${pace}</b>, ${Math.abs(t - d.estimate) < s ? "ton niveau d'aujourd'hui" : `${f.dur(Math.abs(t - d.estimate))} ${t < d.estimate ? "plus vite" : "plus lent"} que ton niveau d'aujourd'hui`}.` : html`<b>${pace}</b>`;
    change?.(t, t === t);
  };
  inp.oninput = () => { t = f.aim(inp.value, d.meters); show("text"); };
  inp.onblur = () => { if (t === t) show(); };
  if (range) range.oninput = () => { t = +range.value; show("range"); };
  box.querySelectorAll("[data-k]").forEach(b => { b.onclick = () => { t = (t === t && t || proposed(d) || d.meters * 0.3) + b.dataset.k * s; show(); }; });
  show();
  return () => t;
}
