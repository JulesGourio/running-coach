// Calls to the local server, for the athlete chosen in the bar.
import { toast } from "./ui.js";

export const athlete = {
  get: () => localStorage.getItem("athlete") || "principal",
  set: s => localStorage.setItem("athlete", s),
};

export async function api(path, { method, body, raw } = {}) {
  const opt = { method: method || (body !== undefined || raw ? "POST" : "GET"), headers: { "x-athlete": athlete.get(), "x-coach": "1" } };
  if (raw) opt.body = raw;
  else if (body !== undefined) { opt.body = JSON.stringify(body); opt.headers["content-type"] = "application/json"; }
  let r;
  try { r = await fetch("/api/" + path, opt); }
  catch { throw new Error("Le serveur ne répond pas. Relance « uv run coach app »."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (data.code === "athlete" && athlete.get() !== "principal") { athlete.set("principal"); location.reload(); }
    throw new Error(typeof data.detail === "string" ? data.detail : r.status === 422 ? "Valeur manquante ou hors limites." : `Erreur ${r.status}.`);
  }
  return data;
}

// Follow a long operation until its end; resolves with the finished job, rejects with its error.
export async function follow(id, say) {
  if (!id) return null;
  for (;;) {
    await new Promise(r => setTimeout(r, 700));
    const j = await api("jobs/" + id);
    say?.(j);
    if (j.status === "done") return j;
    if (j.status === "failed") { const e = new Error(j.error || "Opération interrompue."); e.login = j.needs_login; throw e; }
  }
}

// Run an action from a button: disabled meanwhile, errors shown.
export async function run(btn, fn) {
  if (btn?.disabled) return;
  if (btn) btn.disabled = true;
  try { return await fn(); }
  catch (e) { toast(e.message, true); }
  finally { if (btn) btn.disabled = false; }
}
