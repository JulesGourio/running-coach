import { api, run } from "../api.js";
import { refreshState } from "../app.js";
import { PACE_STEPS, plot } from "../charts.js";
import * as f from "../format.js";
import { map } from "../map.js";
import { $, card, html, on, table, tabs, top } from "../ui.js";
import { kept } from "./editor.js";
import { TABS } from "./goal.js";

export default async function (el, { put }) {
  const [set, acts] = await Promise.all([api("goals"), api("activities?days=730")]), today = f.today();
  const races = set.goals.filter(g => g.is_race && !g.past), g = races.find(x => x.main) || races[0], long = acts.rows.filter(a => a.track.length > 5 && a.distance_km > 3).slice(0, 60);
  const aim = g?.target_s || (g?.main && set.goal?.estimate && 5 * Math.round(set.goal.estimate / 5)) || null;
  let gpx = null;
  el.innerHTML = html`${top("Objectif", "", tabs(TABS, "objectif/course"))}<div class="grid free">
    <form class="card s4" id="q"><div class="ch"><h2>${g ? g.label : "Ma course"}</h2></div><div class="f two"><label>Distance (km)<input name="km" type="number" step="any" min="0.4" max="400" value="${(g?.distance_m || 10000) / 1000}"></label><label>Temps visé<input name="time" value="${aim ? f.dur(aim) : ""}" placeholder="45:00"></label><label>Date<input name="date" type="date" value="${g?.date || today}"></label><label>Heure de départ<input name="hour" type="number" min="0" max="23" value="10"></label>
      <label class="w">Parcours<select name="source"><option value="flat">Plat</option><option value="gpx">Fichier GPX de la course</option>${long.length ? html`<option value="activity">Une de mes sorties</option>` : ""}</select></label><label class="w" id="fg" hidden>Fichier GPX<input type="file" accept=".gpx" name="file"></label><label class="w" id="fa" hidden>Sortie<select name="label">${long.map(a => html`<option value="${a.label_id}">${f.day(a.date)} · ${f.km(a.distance_km)} · ${a.name || ""}</option>`)}</select></label>
      <label class="w">Météo<select name="wx"><option value="none">Conditions neutres</option><option value="auto">Prévision ou moyenne du lieu (Open-Meteo)</option><option value="hand">Je la saisis</option></select></label></div>
      <div class="f two" id="fw" hidden><label>Température (°C)<input name="temp" type="number" value="15"></label><label>Humidité (%)<input name="humidity" type="number" min="0" max="100" value="60"></label><label>Vent (m/s)<input name="wind" type="number" min="0" step="0.5" value="0"></label><label>Vent venant de<select name="dir"><option value="">variable</option>${["N", "NE", "E", "SE", "S", "SO", "O", "NO"].map((d, i) => html`<option value="${i * 45}">${d}</option>`)}</select></label></div>
      <label class="fl">Si les conditions sont mauvaises<select name="strategy"><option value="adjust">Adapter le temps visé</option><option value="hold">Garder le temps visé</option></select></label></form>
    <div class="stack s8" id="out"><section class="card"><p class="lead">Indique un temps visé pour voir ton plan de passage kilomètre par kilomètre.</p></section></div></div>`;
  const q = $("#q", el);
  const params = () => { const t = f.aim(q.time.value, +q.km.value * 1000); if (!t) throw new Error(f.AIM_HELP); if (q.source.value === "gpx" && !gpx) throw new Error("Choisis le fichier GPX du parcours."); return { distance_m: +q.km.value * 1000, target_s: t, date: q.date.value, hour: +q.hour.value, source: q.source.value, gpx, label_id: q.label.value, strategy: q.strategy.value, auto_weather: q.wx.value === "auto", weather: q.wx.value === "hand" ? { temp: +q.temp.value, humidity: +q.humidity.value, wind: +q.wind.value, wind_dir: q.dir.value } : null }; };
  let t, n = 0;
  const look = () => { clearTimeout(t); t = setTimeout(async () => {
    const k = ++n, out = $("#out", el);
    $("#fg", el).hidden = q.source.value !== "gpx"; $("#fa", el).hidden = q.source.value !== "activity"; $("#fw", el).hidden = q.wx.value !== "hand";
    try {
      const r = await api("race", { body: params() }), rows = r.rows, hill = r.climb > 20, wind = rows.some(x => x.wind);
      if (k !== n) return;
      out.innerHTML = html`<section class="hero"><div class="heroTop"><div><div class="eyebrow">Temps prévu dans ces conditions</div><div class="big">${f.dur(r.total)}</div></div>${r.can_queue ? html`<button class="btn pri" data-act="queue">Ajouter à mon plan</button>` : ""}</div><div class="trio"><div><span>Allure moyenne</span><b>${f.pace(r.total / r.distance_m * 1000)}</b><em>/km</em></div><div><span>Dénivelé</span><b>${r.climb >= 1 ? `+${f.num(r.climb)} m` : "plat"}</b><em>${r.descent >= 1 ? `−${f.num(r.descent)} m` : ""}</em></div><div><span>Météo</span><b>${r.weather ? f.num(r.weather.temp) + " °C" : "neutre"}</b><em>${r.weather ? `${r.weather.source}${r.heat > 0.001 ? ` · chaleur +${f.num(r.heat * 100, 1)} %` : ""}` : ""}</em></div></div>${r.note ? html`<p class="warn">${r.note}</p>` : ""}</section>
        ${card("Allure de chaque kilomètre", "", html`<div id="r1"></div>`)}${r.track.length > 5 ? html`<div id="rm"></div>` : ""}${r.profile.length > 5 ? card("Profil", "altitude en m", html`<div id="r2"></div>`) : ""}
        ${card("Temps de passage", "", table(["km", { r: "Allure" }, { r: "Passage" }, ...(hill ? [{ r: "Pente" }] : []), ...(wind ? [{ r: "Vent" }] : [])], rows.map(x => [x.length < 950 ? `${x.km} (${f.num(x.length)} m)` : x.km, html`<b>${f.pace(x.pace)}</b>`, f.dur(x.split), ...(hill ? [`${f.signed(x.grade * 100, 1)} %`] : []), ...(wind ? [x.wind || ""] : [])])))}`;
      plot($("#r1", el), { x: rows.map(x => String(x.km)), cat: true, height: 200, invert: true, yfmt: f.pace, steps: PACE_STEPS, table: false, tipx: x => "km " + x, refs: [{ y: r.base_pace, label: "moyenne visée" }], min: Math.min(...rows.map(x => x.pace), r.base_pace) - 12, max: Math.max(...rows.map(x => x.pace), r.base_pace) + 12, series: [{ name: "Allure", type: "line", color: "var(--c1)", y: rows.map(x => x.pace), fmt: f.pacek }], tip: i => "passage " + f.dur(rows[i].split) });
      if (r.track.length > 5) map($("#rm", el), [{ pts: r.track, color: "var(--c5)" }], { height: 300 });
      if (r.profile.length > 5) plot($("#r2", el), { x: r.profile.map(x => x[0]), height: 150, table: false, xfmt: x => f.num(x) + " km", series: [{ name: "Altitude", type: "area", color: "var(--c6)", opacity: 0.25, end: false, y: r.profile.map(x => x[1]), fmt: x => f.num(x) + " m" }] });
    } catch (e) { if (k === n && q.time.value) out.innerHTML = html`<section class="card"><p class="err">${e.message}</p></section>`; }
  }, 300); };
  q.oninput = look; q.onsubmit = e => e.preventDefault();
  q.file.onchange = async () => { gpx = q.file.files[0] ? await q.file.files[0].text() : null; look(); };
  on(el, { queue: (x, b) => run(b, async () => { await kept(await api("race/queue", { body: params() }), "Allures de course ajoutées à ton plan.", refreshState); }) });
  put(); look();
}
