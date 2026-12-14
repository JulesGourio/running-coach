// Numbers, times and dates as a French runner writes them.
export const DAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];
export const DAYS_LONG = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"];
export const MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const ok = v => v !== null && v !== undefined && v === v;

export const num = (v, dec = 0) => ok(v) ? v.toLocaleString("fr-FR", { minimumFractionDigits: dec, maximumFractionDigits: dec }) : "—";
export const signed = (v, dec = 0) => !ok(v) ? "—" : (Math.abs(v) < 0.5 / 10 ** dec ? "=" : (v > 0 ? "+" : "−") + num(Math.abs(v), dec));
export const pct = (v, dec = 0) => ok(v) ? num(v * 100, dec) + " %" : "—";
export const km = (v, dec = 1) => ok(v) ? num(v, dec) + " km" : "—";
export const pace = v => { if (!ok(v) || !isFinite(v)) return "—"; const s = Math.round(v); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
export const pacek = v => ok(v) ? pace(v) + "/km" : "—";
export const dur = v => {
  if (!ok(v)) return "—";
  const s = Math.round(v), h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), x = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${x}` : `${m}:${x}`;
};
export const hm = minutes => { if (!ok(minutes)) return "—"; const m = Math.round(minutes); return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}`; };
export const kmh = v => ok(v) ? num(v * 3.6, 1) + " km/h" : "—";

export const D = iso => { const [y, m, d] = iso.slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
export const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDays = (s, n) => { const d = D(s); d.setDate(d.getDate() + n); return iso(d); };
export const today = () => iso(new Date());
export const monday = s => addDays(s, -((D(s).getDay() + 6) % 7));
export const wday = s => (D(s).getDay() + 6) % 7;
const yr = d => d.getFullYear() === new Date().getFullYear() ? "" : ` ${d.getFullYear()}`;
export const day = s => { if (!s) return "—"; const d = D(s); return `${d.getDate()} ${MONTHS[d.getMonth()]}${yr(d)}`; };
export const dayw = s => s ? `${DAYS[wday(s)]} ${day(s)}` : "—";
export const month = s => { const d = D(s); return `${MONTHS[d.getMonth()]} ${String(d.getFullYear()).slice(2)}`; };
export const ago = s => {
  const n = Math.round((D(today()) - D(s)) / 864e5);
  return n === 0 ? "aujourd'hui" : n === 1 ? "hier" : n === -1 ? "demain" : n > 1 && n < 7 ? `il y a ${n} jours` : day(s);
};
// "1:29:00", "41:30" -> seconds; "" -> null; unreadable -> NaN
export const secs = t => {
  t = String(t ?? "").trim().replace(/[h'’]/g, ":").replace(/:$/, "");
  if (!t) return null;
  if (!/^\d+(:\d{1,2}){1,2}$/.test(t)) return NaN;
  return t.split(":").reduce((a, x) => a * 60 + Number(x), 0);
};
export const distance = m => Math.abs(m - 21097) < 150 ? "semi-marathon" : Math.abs(m - 42195) < 150 ? "marathon" : num(m / 1000, m % 1000 ? 1 : 0) + " km";
export const plural = (n, one, many) => `${num(n)} ${n > 1 ? many || one + "s" : one}`;
