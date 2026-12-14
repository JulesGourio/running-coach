"""Race-day screen: gathers the course, the weather and the target time, then asks coach.raceplan for the pacing."""
from __future__ import annotations

from datetime import date

from coach import goals as gl
from coach import plan_edit as pe
from coach import plan_ops, service
from coach import profile as pf
from coach import raceplan as rp
from coach.config import Settings
from coach.db import DB


def _course(db: DB, prm: dict, distance_m: float):
    src = prm.get("source") or "flat"
    if src == "gpx":
        try:
            course = rp.course_from_gpx(str(prm.get("gpx") or "").encode())
        except Exception as e:  # noqa: BLE001 - any malformed file
            raise ValueError(f"Fichier GPX illisible ({e}).") from None
    elif src == "activity":
        d = service.session_detail(db, str(prm.get("label_id")), with_records=True)
        if not d or d.get("records") is None or not len(d["records"]):
            raise ValueError("Cette sortie n'a pas de tracé détaillé.")
        course = rp.course_from_records(d["records"])
    else:
        course = rp.flat_course(distance_m)
    if len(course) < 2 or course["dist"].iloc[-1] <= 0:
        raise ValueError("Parcours vide.")
    return course


def compute(db: DB, s: Settings, prm: dict) -> dict:
    """What the screen shows."""
    out, _ = _plan(db, s, prm)
    return out


def _plan(db: DB, s: Settings, prm: dict) -> tuple[dict, dict]:
    goal = gl.race(db, s)
    distance_m = float(prm.get("distance_m") or (goal.distance_m if goal else pf.load(db).ref_distance_m))
    if not 400 <= distance_m <= 400000:
        raise ValueError("Distance entre 400 m et 400 km.")
    day = date.fromisoformat(str(prm["date"])) if prm.get("date") else goal.day if goal else date.today()
    target = float(prm.get("target_s") or 0)
    if not 90 <= target / (distance_m / 1000) <= 1800:
        raise ValueError("Temps visé incohérent avec la distance.")
    course = _course(db, prm, distance_m)
    prof = rp.km_profile(course, distance_m)
    home = pf.load(db)
    has_gps = course["lat"].notna().any()
    lat = course["lat"].dropna().iloc[0] if has_gps else home.home_lat
    lon = course["lon"].dropna().iloc[0] if has_gps else home.home_lon
    wx, note = prm.get("weather"), None
    if wx:
        wx = {"source": "saisie", **{k: float(wx.get(k) or 0) for k in ("temp", "humidity", "wind")},
              "wind_dir": float(wx["wind_dir"]) if wx.get("wind_dir") not in (None, "") else None}
    elif prm.get("auto_weather") and lat is not None and lon is not None:
        try:
            # rounded to about 1 km: the forecast doesn't need the exact start line
            wx = rp.weather(round(float(lat), 2), round(float(lon), 2), day, min(23, max(0, int(prm.get("hour") or 10))))
        except Exception as e:  # noqa: BLE001 - no network, or the service is down
            note = f"Météo indisponible ({type(e).__name__}) : saisis-la à la main."
    elif prm.get("auto_weather"):
        note = "Charge un parcours, ou renseigne ta ville dans Réglages, pour la météo automatique."
    res = rp.plan(prof, target, wx or None, start_conservative=True, weather_adjusted=prm.get("strategy") != "hold")
    rows = []
    for _, r in res["rows"].iterrows():
        f = rp.wind_factor((wx or {}).get("wind", 0), (wx or {}).get("wind_dir"), r["bearing"] if r["bearing"] == r["bearing"] else None)
        rows.append({"km": int(r["km"]), "length": r["length"], "pace": r["pace"], "split": r["split"], "grade": r["grade"], "climb": r["climb"],
                     "wind": "face" if f > 1.01 else "dos" if f < 0.995 else None})
    step = max(1, len(course) // 400)
    c = course.iloc[::step]
    row = next(iter(db.plan_days(day.isoformat(), day.isoformat())), None)
    return {"label": goal.label if goal else gl.distance_label(distance_m), "date": day.isoformat(), "distance_m": distance_m, "target_s": target,
            "total": res["total"], "base_pace": res["base_pace"], "heat": res["heat"], "wind_effect": res["wind_effect"], "weather": wx, "note": note,
            "rows": rows, "climb": float(prof["climb"].clip(lower=0).sum()), "descent": float(-prof["climb"].clip(upper=0).sum()),
            "track": [[a, b] for a, b in zip(c["lat"], c["lon"])] if has_gps else [],
            "profile": [[round(d / 1000, 3), round(float(al), 1)] for d, al in zip(c["dist"], c["alt"])] if course["alt"].notna().any() and prm.get("source") in ("gpx", "activity") else [],
            "can_queue": bool(row) and not pe.day_is_done(row) and day >= date.today()}, res


def queue(db: DB, s: Settings, prm: dict) -> dict:
    r, res = _plan(db, s, prm)
    row = plan_ops.day_row(db, r["date"])
    return plan_ops.keep(db, s, [pe.make_change(row, [rp.watch_course(res, r["label"])], "Plan de course km par km")])
